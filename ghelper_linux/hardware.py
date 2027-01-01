"""Hardware discovery (asus-armoury primary + asus-nb-wmi fallback), telemetry, GPU apps, and helper bridge."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path

ASUS_ARMOURY_DIR = Path("/sys/class/firmware-attributes/asus-armoury/attributes")
ASUS_WMI_DIR = Path("/sys/devices/platform/asus-nb-wmi")
KBD_LED_DIR = Path("/sys/class/leds/asus::kbd_backlight")
PLATFORM_PROFILE = Path("/sys/firmware/acpi/platform_profile")
POWER_SUPPLY_DIR = Path("/sys/class/power_supply")
HWMON_DIR = Path("/sys/class/hwmon")
CPU_BOOST_GLOBAL = Path("/sys/devices/system/cpu/cpufreq/boost")
CPU0_MAX_FREQ = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq")

INSTALLED_HELPER = Path("/usr/local/libexec/ghelper-helper")
LOCAL_HELPER = Path(__file__).resolve().parent.parent / "helper" / "ghelper-helper"

PROFILE_TO_PPD = {
    "quiet": "power-saver",
    "balanced": "balanced",
    "performance": "performance",
}

TUF_RGB_MODES = [
    (0, "Statik"),
    (1, "Nefes (Breathing)"),
    (2, "Renk Döngüsü"),
    (10, "Strobe"),
]

PROTECTED_GPU_PROCS = {
    "xorg",
    "xwayland",
    "cinnamon",
    "muffin",
    "gnome-shell",
    "kwin_x11",
    "kwin_wayland",
    "lightdm",
    "sddm",
    "gdm",
    "ghelper-linux",
}


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except Exception:
        return None


def _read_int(path: Path) -> int | None:
    txt = _read_text(path)
    if txt is None:
        return None
    try:
        return int(txt)
    except ValueError:
        return None


def read_asus_attr(armoury_name: str, wmi_name: str) -> int | None:
    """Read an ASUS hardware attribute preferring Linux 7.0+ asus-armoury over legacy asus-nb-wmi."""
    armoury_val = _read_int(ASUS_ARMOURY_DIR / armoury_name / "current_value")
    if armoury_val is not None:
        return armoury_val
    return _read_int(ASUS_WMI_DIR / wmi_name)


def read_asus_bounds(armoury_name: str, default_lo: int, default_hi: int) -> tuple[int, int]:
    """Return hardware-reported (min_value, max_value) from asus-armoury when available."""
    lo = _read_int(ASUS_ARMOURY_DIR / armoury_name / "min_value")
    hi = _read_int(ASUS_ARMOURY_DIR / armoury_name / "max_value")
    return (lo if lo is not None else default_lo, hi if hi is not None else default_hi)


def find_hwmon(target_name: str) -> Path | None:
    if not HWMON_DIR.exists():
        return None
    for entry in sorted(HWMON_DIR.glob("hwmon*")):
        if _read_text(entry / "name") == target_name:
            return entry
    return None


def find_battery() -> Path | None:
    if not POWER_SUPPLY_DIR.exists():
        return None
    for entry in sorted(POWER_SUPPLY_DIR.glob("BAT*")):
        if (entry / "capacity").exists():
            return entry
    return None


def is_on_ac() -> bool:
    for name in ("ACAD", "AC", "AC0", "ADP0", "ADP1"):
        p = POWER_SUPPLY_DIR / name / "online"
        val = _read_int(p)
        if val is not None:
            return val == 1
    bat = find_battery()
    if bat:
        status = _read_text(bat / "status") or ""
        return status.lower() != "discharging"
    return True


@dataclass
class GpuProcess:
    pid: int
    name: str
    proc_type: str
    sm_pct: str
    mem_pct: str
    protected: bool


_NVIDIA_PCI_CACHE: Path | None = None


def _find_nvidia_pci_dir() -> Path | None:
    """Dynamically locate the NVIDIA GPU PCI sysfs directory (vendor 0x10de, class 0x03xxxx)."""
    global _NVIDIA_PCI_CACHE
    if _NVIDIA_PCI_CACHE is not None and _NVIDIA_PCI_CACHE.exists():
        return _NVIDIA_PCI_CACHE
    _NVIDIA_PCI_CACHE = None
    pci_root = Path("/sys/bus/pci/devices")
    if not pci_root.exists():
        return None
    for dev in sorted(pci_root.iterdir()):
        vendor = _read_text(dev / "vendor")
        if vendor != "0x10de":
            continue
        cls = _read_text(dev / "class") or ""
        if cls.startswith("0x03"):
            _NVIDIA_PCI_CACHE = dev
            return dev
    return None


def get_gpu_processes() -> list[GpuProcess]:
    """List processes currently using the NVIDIA dGPU via nvidia-smi pmon."""
    if not shutil.which("nvidia-smi"):
        return []
    if read_asus_attr("dgpu_disable", "dgpu_disable") == 1:
        return []
    pci_dir = _find_nvidia_pci_dir()
    if pci_dir is None:
        return []
    runtime_status = _read_text(pci_dir / "power/runtime_status")
    if runtime_status == "suspended":
        return []
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "pmon", "-c", "1"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2.0,
        )
    except Exception:
        return []

    procs: list[GpuProcess] = []
    seen_pids: set[int] = set()
    for line in out.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split()
        if len(parts) < 10:
            continue
        if parts[1] == "-":
            continue
        try:
            pid = int(parts[1])
        except ValueError:
            continue
        if pid in seen_pids:
            continue
        seen_pids.add(pid)
        ptype = parts[2]
        sm = f"%{parts[3]}" if parts[3] != "-" else "-"
        mem = f"%{parts[4]}" if parts[4] != "-" else "-"
        cmd = " ".join(parts[9:])
        # Try reading cleaner process comm name from /proc/<pid>/comm
        comm = _read_text(Path(f"/proc/{pid}/comm")) or cmd.split()[0]
        base = os.path.basename(comm).lower()
        protected = base in PROTECTED_GPU_PROCS or pid == os.getpid()
        procs.append(
            GpuProcess(
                pid=pid,
                name=comm,
                proc_type=ptype,
                sm_pct=sm,
                mem_pct=mem,
                protected=protected,
            )
        )
    return procs


def terminate_gpu_process(pid: int) -> tuple[bool, str]:
    """Gracefully terminate a user-owned GPU process (refuses protected desktop/system procs)."""
    comm = _read_text(Path(f"/proc/{pid}/comm")) or ""
    if os.path.basename(comm).lower() in PROTECTED_GPU_PROCS or pid == os.getpid():
        return False, f"Korunan sistem işlemi kapatılamaz: {comm or pid}"
    try:
        os.kill(pid, signal.SIGTERM)
        return True, f"İşlem sonlandırıldı: {comm or pid} (PID {pid})"
    except PermissionError:
        return False, f"Yetki yok (sistem işlemi): {comm or pid}"
    except ProcessLookupError:
        return True, "İşlem zaten kapanmış."
    except Exception as e:
        return False, str(e)


@dataclass
class Telemetry:
    model_name: str
    cpu_temp: float | None
    cpu_power_w: float | None
    gpu_temp: float | None
    gpu_power_w: float | None
    cpu_fan_rpm: int | None
    gpu_fan_rpm: int | None
    battery_pct: int | None
    battery_status: str
    battery_power_w: float | None
    battery_limit: int | None
    battery_health_pct: float | None
    battery_full_wh: float | None
    battery_design_wh: float | None
    battery_full_mah: int | None
    battery_design_mah: int | None
    battery_voltage_v: float | None
    battery_cycle_count: int | None
    battery_tech: str
    on_ac: bool
    profile: str
    cpu_boost: bool | None
    cpu_max_ghz: float | None
    gpu_mux_mode: int | None      # 0 = Ultimate (dGPU), 1 = Standard (Hybrid)
    dgpu_disable: int | None      # 1 = Eco (dGPU off), 0 = Enabled
    panel_od: int | None
    kbd_brightness: int | None
    ppt_pl1_spl: int | None
    ppt_pl2_sppt: int | None
    ppt_fppt: int | None
    nv_dynamic_boost: int | None
    nv_temp_target: int | None
    using_asus_armoury: bool


def _read_nvidia_metrics(dgpu_disabled: bool = False) -> tuple[float | None, float | None]:
    if dgpu_disabled or not shutil.which("nvidia-smi"):
        return None, 0.0 if dgpu_disabled else None
    pci_dir = _find_nvidia_pci_dir()
    if pci_dir is None:
        return None, 0.0
    runtime_status = _read_text(pci_dir / "power/runtime_status")
    if runtime_status == "suspended":
        return None, 0.0
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=temperature.gpu,power.draw",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=1.5,
        ).strip()
        if not out:
            return None, None
        parts = [p.strip() for p in out.splitlines()[0].split(",")]
        temp = float(parts[0]) if parts[0] not in ("", "N/A", "[N/A]") else None
        pwr = float(parts[1]) if len(parts) > 1 and parts[1] not in ("", "N/A", "[N/A]") else None
        return temp, pwr
    except Exception:
        return None, None


def get_telemetry() -> Telemetry:
    model = _read_text(Path("/sys/class/dmi/id/product_name")) or "ASUS Laptop"

    # CPU temp (k10temp -> fallback acpitz)
    cpu_temp = None
    k10 = find_hwmon("k10temp")
    if k10:
        raw = _read_int(k10 / "temp1_input")
        if raw is not None:
            cpu_temp = raw / 1000.0
    if cpu_temp is None:
        acpitz = find_hwmon("acpitz")
        if acpitz:
            raw = _read_int(acpitz / "temp1_input")
            if raw is not None:
                cpu_temp = raw / 1000.0

    # APU / CPU package power (PPT in microwatts via amdgpu hwmon)
    cpu_power_w = None
    amd = find_hwmon("amdgpu")
    if amd:
        raw_pwr = _read_int(amd / "power1_input")
        if raw_pwr is not None:
            cpu_power_w = raw_pwr / 1_000_000.0

    gpu_mux_mode = read_asus_attr("gpu_mux_mode", "gpu_mux_mode")
    dgpu_disable = read_asus_attr("dgpu_disable", "dgpu_disable")

    # GPU temp & power (NVIDIA -> fallback amdgpu; skip nvidia-smi in Eco mode)
    gpu_temp, gpu_power_w = _read_nvidia_metrics(dgpu_disabled=(dgpu_disable == 1))
    if gpu_temp is None and amd:
        raw = _read_int(amd / "temp1_input")
        if raw is not None:
            gpu_temp = raw / 1000.0

    # Fans
    cpu_fan = None
    gpu_fan = None
    asus_hwmon = find_hwmon("asus")
    if asus_hwmon:
        cpu_fan = _read_int(asus_hwmon / "fan1_input")
        gpu_fan = _read_int(asus_hwmon / "fan2_input")

    # Battery & health
    bat = find_battery()
    bat_pct = None
    bat_status = "Bilinmiyor"
    bat_limit = None
    bat_power_w = None
    bat_health_pct = None
    bat_full_wh = None
    bat_design_wh = None
    bat_full_mah = None
    bat_design_mah = None
    bat_voltage_v = None
    bat_cycle_count = None
    bat_tech = "Li-ion"
    if bat:
        bat_pct = _read_int(bat / "capacity")
        bat_status = _read_text(bat / "status") or "Bilinmiyor"
        bat_limit = _read_int(bat / "charge_control_end_threshold")
        bat_tech = _read_text(bat / "technology") or "Li-ion"
        bat_cycle_count = _read_int(bat / "cycle_count")

        v_now = _read_int(bat / "voltage_now")
        v_design = _read_int(bat / "voltage_min_design")
        if v_now is not None:
            bat_voltage_v = v_now / 1_000_000.0

        p_now = _read_int(bat / "power_now")
        if p_now is not None:
            bat_power_w = abs(p_now) / 1_000_000.0
        else:
            c_now = _read_int(bat / "current_now")
            if c_now is not None and v_now is not None:
                bat_power_w = abs(c_now * v_now) / 1e12

        e_full = _read_int(bat / "energy_full")
        e_design = _read_int(bat / "energy_full_design")
        c_full = _read_int(bat / "charge_full")
        c_design = _read_int(bat / "charge_full_design")
        if e_full and e_design:
            bat_full_wh = e_full / 1_000_000.0
            bat_design_wh = e_design / 1_000_000.0
            bat_health_pct = min(100.0, (e_full / e_design) * 100.0)
        elif c_full and c_design:
            bat_full_mah = round(c_full / 1000)
            bat_design_mah = round(c_design / 1000)
            bat_health_pct = min(100.0, (c_full / c_design) * 100.0)
            if v_design:
                bat_full_wh = (c_full * v_design) / 1e12
                bat_design_wh = (c_design * v_design) / 1e12

    profile = _read_text(PLATFORM_PROFILE) or "balanced"
    boost_raw = _read_int(CPU_BOOST_GLOBAL)
    cpu_boost = (boost_raw == 1) if boost_raw is not None else None
    max_freq_khz = _read_int(CPU0_MAX_FREQ)
    cpu_max_ghz = (max_freq_khz / 1_000_000.0) if max_freq_khz is not None else None

    return Telemetry(
        model_name=model,
        cpu_temp=cpu_temp,
        cpu_power_w=cpu_power_w,
        gpu_temp=gpu_temp,
        gpu_power_w=gpu_power_w,
        cpu_fan_rpm=cpu_fan,
        gpu_fan_rpm=gpu_fan,
        battery_pct=bat_pct,
        battery_status=bat_status,
        battery_power_w=bat_power_w,
        battery_limit=bat_limit,
        battery_health_pct=bat_health_pct,
        battery_full_wh=bat_full_wh,
        battery_design_wh=bat_design_wh,
        battery_full_mah=bat_full_mah,
        battery_design_mah=bat_design_mah,
        battery_voltage_v=bat_voltage_v,
        battery_cycle_count=bat_cycle_count,
        battery_tech=bat_tech,
        on_ac=is_on_ac(),
        profile=profile,
        cpu_boost=cpu_boost,
        cpu_max_ghz=cpu_max_ghz,
        gpu_mux_mode=gpu_mux_mode,
        dgpu_disable=dgpu_disable,
        panel_od=read_asus_attr("panel_overdrive", "panel_od"),
        kbd_brightness=_read_int(KBD_LED_DIR / "brightness"),
        ppt_pl1_spl=read_asus_attr("ppt_pl1_spl", "ppt_pl1_spl"),
        ppt_pl2_sppt=read_asus_attr("ppt_pl2_sppt", "ppt_pl2_sppt"),
        ppt_fppt=read_asus_attr("ppt_pl3_fppt", "ppt_fppt"),
        nv_dynamic_boost=read_asus_attr("nv_dynamic_boost", "nv_dynamic_boost"),
        nv_temp_target=read_asus_attr("nv_temp_target", "nv_temp_target"),
        using_asus_armoury=ASUS_ARMOURY_DIR.exists(),
    )


def read_fan_curve(fan: str) -> tuple[bool, list[tuple[int, int]]]:
    hwmon = find_hwmon("asus_custom_fan_curve")
    if not hwmon:
        return False, []
    idx = "1" if fan == "cpu" else "2"
    enable = _read_int(hwmon / f"pwm{idx}_enable")
    points: list[tuple[int, int]] = []
    for pt in range(1, 9):
        t = _read_int(hwmon / f"pwm{idx}_auto_point{pt}_temp")
        pwm = _read_int(hwmon / f"pwm{idx}_auto_point{pt}_pwm")
        if t is not None and pwm is not None:
            pct = max(0, min(100, round(pwm * 100 / 255)))
            points.append((t, pct))
    return (enable == 1), points


def _get_helper_path() -> Path:
    if INSTALLED_HELPER.exists():
        return INSTALLED_HELPER
    return LOCAL_HELPER


def run_helper(*args: str) -> tuple[bool, str]:
    helper = _get_helper_path()
    cmd = ["pkexec", str(helper), *args]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
        if res.returncode == 0:
            return True, (res.stdout.strip() or "Uygulandı.")
        err = res.stderr.strip() or res.stdout.strip() or f"Hata kodu: {res.returncode}"
        return False, err
    except Exception as e:
        return False, str(e)


def set_profile(profile: str) -> tuple[bool, str]:
    if profile not in PROFILE_TO_PPD:
        return False, f"Geçersiz profil: {profile}"
    if shutil.which("powerprofilesctl"):
        try:
            subprocess.run(
                ["powerprofilesctl", "set", PROFILE_TO_PPD[profile]],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                timeout=5,
            )
            return True, f"Profil '{profile}' olarak ayarlandı."
        except Exception:
            pass
    return run_helper("set-profile", profile)


def set_battery_limit(limit: int) -> tuple[bool, str]:
    return run_helper("set-battery-limit", str(int(limit)))


def set_panel_od(enabled: bool) -> tuple[bool, str]:
    return run_helper("set-panel-od", "1" if enabled else "0")


def set_cpu_boost(enabled: bool) -> tuple[bool, str]:
    return run_helper("set-cpu-boost", "1" if enabled else "0")


def set_kbd_brightness(level: int) -> tuple[bool, str]:
    return run_helper("set-kbd-brightness", str(max(0, min(3, int(level)))))


def set_kbd_rgb(mode: int, r: int, g: int, b: int, speed: int, save: bool = True) -> tuple[bool, str]:
    return run_helper(
        "set-kbd-rgb",
        "1" if save else "0",
        str(int(mode)),
        str(int(r)),
        str(int(g)),
        str(int(b)),
        str(int(speed)),
    )


def set_kbd_state(boot: int, awake: int, sleep: int, shutdown: int) -> tuple[bool, str]:
    return run_helper(
        "set-kbd-state",
        "1",
        str(int(boot)),
        str(int(awake)),
        str(int(sleep)),
        str(int(shutdown)),
    )


def set_power_limits(pl1: int, pl2: int, fppt: int, nv_boost: int, nv_temp: int) -> tuple[bool, str]:
    ok1, msg1 = run_helper("set-ppt", str(int(pl1)), str(int(pl2)), str(int(fppt)))
    ok2, msg2 = run_helper("set-nvidia-limits", str(int(nv_boost)), str(int(nv_temp)))
    if ok1 and ok2:
        return True, "Güç limitleri uygulandı."
    return False, f"{msg1} | {msg2}"


def set_fan_curve(fan: str, enabled: bool, points: list[tuple[int, int]]) -> tuple[bool, str]:
    if not enabled:
        return run_helper("set-fan-curve", fan, "2")
    encoded = [f"{int(t)}:{max(0, min(255, round(p * 255 / 100)))}" for t, p in points]
    return run_helper("set-fan-curve", fan, "1", *encoded)


def set_gpu_mode(mode: str) -> tuple[bool, str]:
    return run_helper("set-gpu-mode", mode)


def request_reboot() -> None:
    subprocess.Popen(["systemctl", "reboot"])
