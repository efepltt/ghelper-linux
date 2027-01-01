"""Persistent JSON configuration manager for G-Helper Linux v2.0."""

from __future__ import annotations

import copy
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "ghelper-linux"
CONFIG_FILE = CONFIG_DIR / "config.json"
_SAVE_LOCK = threading.Lock()

DEFAULT_CONFIG: dict[str, Any] = {
    "profile": "balanced",
    "cpu_boost": False,
    "battery_limit": 80,
    "panel_od": 1,
    "auto_refresh_on_battery": True,
    "auto_silent_on_battery": False,
    "auto_od_on_battery": True,
    "auto_dim_kbd_on_battery": False,
    "ac_kbd_brightness": 3,
    "battery_kbd_brightness": 1,
    "ac_refresh_rate": 144,
    "battery_refresh_rate": 60,
    "osd_notifications": True,
    "visual": {
        "color_temp_k": 6500,       # 3000K (warm night) .. 6500K (neutral daylight)
        "brightness_pct": 100,      # 50% .. 100% flicker-free software dimming
    },
    "kbd": {
        "brightness": 3,
        "mode": 0,                  # 0=Static, 1=Breathing, 2=Color Cycle, 10=Strobe
        "red": 245,
        "green": 158,
        "blue": 11,
        "speed": 1,                 # 0=Slow, 1=Medium, 2=Fast
        "boot": 1,
        "awake": 1,
        "sleep": 0,
        "shutdown": 0,
    },
    "profile_settings": {
        "quiet": {
            "cpu_boost": False,
            "apply_power": False,
            "pl1_spl": 25,
            "pl2_sppt": 35,
            "fppt": 45,
            "nv_dynamic_boost": 5,
            "nv_temp_target": 75,
        },
        "balanced": {
            "cpu_boost": False,
            "apply_power": False,
            "pl1_spl": 45,
            "pl2_sppt": 65,
            "fppt": 75,
            "nv_dynamic_boost": 15,
            "nv_temp_target": 80,
        },
        "performance": {
            "cpu_boost": True,
            "apply_power": False,
            "pl1_spl": 65,
            "pl2_sppt": 80,
            "fppt": 80,
            "nv_dynamic_boost": 25,
            "nv_temp_target": 87,
        },
    },
    "fan_curves": {
        "quiet": {"enabled": False, "cpu": [], "gpu": []},
        "balanced": {"enabled": False, "cpu": [], "gpu": []},
        "performance": {"enabled": False, "cpu": [], "gpu": []},
    },
    "start_minimized": False,
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = copy.deepcopy(v)
    return result


def load_config() -> dict[str, Any]:
    if not CONFIG_FILE.exists():
        return copy.deepcopy(DEFAULT_CONFIG)
    try:
        with CONFIG_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return copy.deepcopy(DEFAULT_CONFIG)
        merged = _deep_merge(DEFAULT_CONFIG, data)
        # Migrate legacy global cpu_boost / power_limits into active profile once if profile_settings missing
        if "profile_settings" not in data:
            active = merged.get("profile", "balanced")
            if active in merged["profile_settings"] and isinstance(data.get("cpu_boost"), bool):
                merged["profile_settings"][active]["cpu_boost"] = data["cpu_boost"]
        # Drop obsolete v1 top-level power_limits block once profile_settings exists
        merged.pop("power_limits", None)
        return merged
    except Exception:
        return copy.deepcopy(DEFAULT_CONFIG)


def save_config(cfg: dict[str, Any]) -> None:
    snapshot = copy.deepcopy(cfg)
    snapshot.pop("power_limits", None)
    with _SAVE_LOCK:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".config.", suffix=".tmp", dir=str(CONFIG_DIR))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(snapshot, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_name, CONFIG_FILE)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
