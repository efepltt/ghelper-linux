"""X11 display refresh-rate, color temperature (Kelvin), and flicker-free dimming via xrandr."""

from __future__ import annotations

import math
import re
import subprocess
from dataclasses import dataclass


@dataclass
class DisplayInfo:
    output: str
    resolution: str
    current_rate: float
    available_rates: list[float]


def get_internal_display() -> DisplayInfo | None:
    """Inspect xrandr and return the connected internal display info.

    Selection priority:
      1. Connected eDP output (prefer primary if multiple)
      2. Primary connected output (handles NVIDIA Ultimate MUX where panel is DP-2)
      3. First connected output with an active mode
    """
    try:
        out = subprocess.check_output(
            ["xrandr", "--query"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
    except Exception:
        return None

    candidates: list[tuple[str, bool, str, float, dict[str, list[float]]]] = []
    cur_name: str | None = None
    cur_primary = False
    cur_res = ""
    cur_rate = 0.0
    cur_rates: dict[str, list[float]] = {}

    def flush() -> None:
        if cur_name and cur_res:
            candidates.append((cur_name, cur_primary, cur_res, cur_rate, cur_rates))

    for line in out.splitlines():
        if not line.startswith(" "):
            flush()
            cur_name = None
            cur_primary = False
            cur_res = ""
            cur_rate = 0.0
            cur_rates = {}
            m = re.match(r"^(\S+)\s+connected\b(.*)$", line)
            if m:
                cur_name = m.group(1)
                cur_primary = "primary" in m.group(2).split()
        elif cur_name is not None:
            m = re.match(r"^\s+(\d+x\d+)\s+(.*)$", line)
            if not m:
                continue
            res = m.group(1)
            tokens = m.group(2).split()
            parsed_rates: list[float] = []
            for tok in tokens:
                is_cur = "*" in tok
                clean = tok.replace("*", "").replace("+", "")
                try:
                    val = float(clean)
                    parsed_rates.append(val)
                    if is_cur:
                        cur_res = res
                        cur_rate = val
                except ValueError:
                    continue
            if parsed_rates:
                cur_rates.setdefault(res, []).extend(parsed_rates)
    flush()

    if not candidates:
        return None

    # Sort: eDP first, then primary, then original xrandr order
    def rank(item: tuple[int, tuple[str, bool, str, float, dict[str, list[float]]]]) -> tuple[int, int, int]:
        idx, (name, is_primary, _res, _rate, _rmap) = item
        is_edp = "edp" in name.lower()
        return (0 if is_edp else 1, 0 if is_primary else 1, idx)

    _, (output_name, _, current_res, current_rate, rates_for_res) = min(enumerate(candidates), key=rank)
    rates = sorted({round(r, 2) for r in rates_for_res.get(current_res, [])})
    return DisplayInfo(
        output=output_name,
        resolution=current_res,
        current_rate=round(current_rate, 2),
        available_rates=rates,
    )


def set_refresh_rate(
    target_hz: float,
    restore_visual: tuple[int, int] | None = None,
) -> tuple[bool, str]:
    """Switch the internal panel to the closest matching refresh rate.

    If restore_visual=(kelvin, brightness_pct) is provided and customized, re-applies
    gamma/brightness right after the mode switch because xrandr --rate resets gamma on X11.
    """
    info = get_internal_display()
    if not info:
        return False, "Dahili ekran xrandr üzerinden okunamadı."
    if not info.available_rates:
        return False, "Kullanılabilir yenileme hızı bulunamadı."

    chosen = min(info.available_rates, key=lambda r: abs(r - target_hz))
    try:
        subprocess.run(
            [
                "xrandr",
                "--output",
                info.output,
                "--mode",
                info.resolution,
                "--rate",
                f"{chosen:.2f}",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            timeout=5,
        )
        if restore_visual is not None:
            k, br = restore_visual
            if k != 6500 or br != 100:
                apply_screen_visual(k, br)
        return True, f"Ekran {int(round(chosen))} Hz olarak ayarlandı."
    except subprocess.CalledProcessError as e:
        return False, f"xrandr hatası: {e.stderr.strip()}"
    except Exception as e:
        return False, str(e)


def kelvin_to_gamma(kelvin: int) -> tuple[float, float, float]:
    """Convert color temperature (2500K..6500K) to normalized (R, G, B) gamma multipliers."""
    k = max(2500, min(6500, int(kelvin)))
    if k >= 6500:
        return (1.0, 1.0, 1.0)
    temp = k / 100.0
    # Tanner Helland blackbody approximation normalized to 6500K = (1, 1, 1)
    r = 255.0
    g = 99.4708025861 * math.log(temp) - 161.1195681661
    b = 138.5177312231 * math.log(temp - 10.0) - 305.0447927307 if temp > 19.0 else 0.0
    # Normalize against 6500K reference
    ref_g = 99.4708025861 * math.log(65.0) - 161.1195681661
    ref_b = 138.5177312231 * math.log(55.0) - 305.0447927307
    rn = max(0.2, min(1.0, r / 255.0))
    gn = max(0.2, min(1.0, g / ref_g))
    bn = max(0.2, min(1.0, b / ref_b))
    return (round(rn, 3), round(gn, 3), round(bn, 3))


def apply_screen_visual(kelvin: int, brightness_pct: int = 100) -> tuple[bool, str]:
    """Apply screen color temperature (Night Light) and flicker-free software dimming via xrandr."""
    info = get_internal_display()
    if not info:
        return False, "Dahili ekran xrandr üzerinden okunamadı."
    r, g, b = kelvin_to_gamma(kelvin)
    br = max(0.35, min(1.0, int(brightness_pct) / 100.0))
    try:
        subprocess.run(
            [
                "xrandr",
                "--output",
                info.output,
                "--gamma",
                f"{r:.3f}:{g:.3f}:{b:.3f}",
                "--brightness",
                f"{br:.2f}",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            timeout=5,
        )
        return True, f"Ekran tonu: {int(kelvin)}K · Parlaklık %{int(round(br * 100))}"
    except subprocess.CalledProcessError as e:
        return False, f"xrandr görsel hatası: {e.stderr.strip()}"
    except Exception as e:
        return False, str(e)
