"""Main GTK3 application faithfully replicating Windows G-Helper v2.0 for ASUS TUF/ROG on Linux."""

from __future__ import annotations

import argparse
import os
import signal
import sys
import threading
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

from . import APP_ID, APP_NAME, __version__
from .config import load_config, save_config
from .display import DisplayInfo, apply_screen_visual, get_internal_display, set_refresh_rate
from .fan_curve_widget import FanCurveWidget
from .hardware import (
    TUF_RGB_MODES,
    Telemetry,
    get_gpu_processes,
    get_telemetry,
    read_asus_bounds,
    read_fan_curve,
    request_reboot,
    set_battery_limit,
    set_cpu_boost,
    set_fan_curve,
    set_gpu_mode,
    set_kbd_brightness,
    set_kbd_rgb,
    set_kbd_state,
    set_panel_od,
    set_power_limits,
    set_profile,
    terminate_gpu_process,
)
from .tray import TrayController

PROJECT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_DIR / "assets"
ICONS_DIR = ASSETS_DIR / "icons"
ICON_PATH = ASSETS_DIR / "ghelper-linux.svg"
AUTOSTART_FILE = Path.home() / ".config" / "autostart" / "ghelper-linux.desktop"

PROFILE_LABELS = {
    "quiet": "Sessiz (Silent)",
    "balanced": "Dengeli (Balanced)",
    "performance": "Turbo",
}

CSS = b"""
window, dialog {
    background-color: #1C1C1C;
    color: #F0F0F0;
    font-family: "Segoe UI", "Ubuntu", "Noto Sans", "Sans", sans-serif;
    font-size: 12px;
}

.gh-section-hdr {
    font-size: 12.5px;
    font-weight: 600;
    color: #F0F0F0;
}

.gh-telemetry {
    font-size: 11.5px;
    color: #A8A8A8;
}

.gh-tip {
    font-size: 11px;
    color: #A8A8A8;
}

button.gh-tile {
    background-image: none;
    background-color: #2E2E2E;
    color: #F0F0F0;
    border: 2px solid #373737;
    border-radius: 6px;
    padding: 8px 6px;
    min-height: 50px;
    box-shadow: none;
    transition: background-color 120ms ease, border-color 120ms ease;
}

button.gh-tile:hover {
    background-color: #383838;
    border-color: #4A4A4A;
}

button.gh-tile:disabled {
    opacity: 0.38;
}

.gh-tile-label {
    font-size: 11.5px;
    font-weight: 500;
    color: #F0F0F0;
}

button.gh-sec {
    background-image: none;
    background-color: #242424;
    color: #F0F0F0;
    border: 1.5px solid #2A2A2A;
    border-radius: 6px;
    padding: 6px 10px;
    box-shadow: none;
}

button.gh-sec:hover {
    background-color: #2E2E2E;
    border-color: #3E3E3E;
}

button.gh-sec:disabled {
    opacity: 0.42;
}

button.gh-sec-tile {
    background-image: none;
    background-color: #242424;
    color: #F0F0F0;
    border: 2px solid #2E2E2E;
    border-radius: 6px;
    padding: 8px 6px;
    min-height: 50px;
    box-shadow: none;
}

button.gh-sec-tile:hover {
    background-color: #2E2E2E;
    border-color: #424242;
}

button.gh-row-btn {
    background-image: none;
    background-color: #2E2E2E;
    color: #F0F0F0;
    border: 2px solid #373737;
    border-radius: 6px;
    padding: 6px 8px;
    min-height: 34px;
    font-size: 11.5px;
    font-weight: 500;
    box-shadow: none;
}

button.gh-row-btn:hover {
    background-color: #383838;
}

button.gh-active-eco {
    background-image: linear-gradient(to bottom, rgba(6, 180, 138, 0.22), rgba(46, 46, 46, 1) 42%);
    background-color: #2E2E2E;
    border: 2px solid #06B48A;
}

button.gh-active-standard {
    background-image: linear-gradient(to bottom, rgba(58, 174, 239, 0.22), rgba(46, 46, 46, 1) 42%);
    background-color: #2E2E2E;
    border: 2px solid #3AAEEF;
}

button.gh-active-turbo {
    background-image: linear-gradient(to bottom, rgba(255, 32, 32, 0.22), rgba(46, 46, 46, 1) 42%);
    background-color: #2E2E2E;
    border: 2px solid #FF2020;
}

button.gh-active-custom {
    background-image: linear-gradient(to bottom, rgba(255, 128, 0, 0.22), rgba(46, 46, 46, 1) 42%);
    background-color: #2E2E2E;
    border: 2px solid #FF8000;
}

button.gh-quit:hover, button.gh-danger:hover {
    border-color: #FF2020;
    background-color: #362222;
}

combobox button.combo {
    background-image: none;
    background-color: #2E2E2E;
    color: #F0F0F0;
    border: 2px solid #373737;
    border-radius: 6px;
    padding: 5px 8px;
    min-height: 34px;
}

combobox button.combo:hover {
    background-color: #383838;
    border-color: #4A4A4A;
}

menu, .menu, .context-menu {
    background-color: #242424;
    color: #F0F0F0;
    border: 1px solid #373737;
    padding: 4px 0;
}

menu menuitem, .menu menuitem {
    background-color: transparent;
    color: #F0F0F0;
    padding: 6px 12px;
}

menu menuitem:hover, .menu menuitem:hover {
    background-color: #383838;
    color: #FFFFFF;
}

menu menuitem label, .menu menuitem label {
    color: #F0F0F0;
}

dialog button:not(.gh-tile):not(.gh-sec):not(.gh-sec-tile):not(.gh-row-btn):not(.combo):not(.gh-bat-badge) {
    background-image: none;
    background-color: #2E2E2E;
    color: #F0F0F0;
    border: 1.5px solid #373737;
    border-radius: 6px;
    padding: 5px 12px;
    box-shadow: none;
}

dialog button:not(.gh-tile):not(.gh-sec):not(.gh-sec-tile):not(.gh-row-btn):not(.combo):not(.gh-bat-badge):hover {
    background-color: #383838;
    border-color: #4A4A4A;
}

tooltip, tooltip.background {
    background-color: #242424;
    color: #F0F0F0;
    border: 1px solid #3E3E3E;
    border-radius: 6px;
}

tooltip box {
    padding: 6px 8px;
}

button.gh-bat-badge {
    background-image: none;
    background-color: #242424;
    border: 1.5px solid #353535;
    border-radius: 5px;
    padding: 2px 7px;
    min-height: 0;
    box-shadow: none;
}

button.gh-bat-badge:hover {
    background-color: #2E2E2E;
    border-color: #06B48A;
}

popover.gh-health-pop,
popover.gh-health-pop.background {
    background-color: #242424;
    color: #F0F0F0;
    border: 1.5px solid #06B48A;
    border-radius: 8px;
    padding: 10px 12px;
    box-shadow: 0 6px 18px rgba(0, 0, 0, 0.55);
}

scale.gh-bat-scale trough {
    background-color: #373737;
    min-height: 6px;
    border-radius: 3px;
}

scale.gh-bat-scale highlight {
    background-color: #06B48A;
    border-radius: 3px;
}

scale.gh-bat-scale slider {
    background-color: #F0F0F0;
    border: 2px solid #06B48A;
    min-width: 14px;
    min-height: 14px;
    border-radius: 50%;
}

scale.gh-power-scale trough {
    background-color: #373737;
    min-height: 5px;
    border-radius: 3px;
}

scale.gh-power-scale highlight {
    background-color: #3AAEEF;
    border-radius: 3px;
}

scale.gh-power-scale slider {
    background-color: #F0F0F0;
    border: 2px solid #3AAEEF;
    min-width: 13px;
    min-height: 13px;
    border-radius: 50%;
}

scale.gh-warm-scale trough {
    background-color: #373737;
    min-height: 5px;
    border-radius: 3px;
}

scale.gh-warm-scale highlight {
    background-color: #FF8000;
    border-radius: 3px;
}

scale.gh-warm-scale slider {
    background-color: #F0F0F0;
    border: 2px solid #FF8000;
    min-width: 13px;
    min-height: 13px;
    border-radius: 50%;
}

.gh-sep {
    background-color: #2A2A2A;
    min-height: 1px;
}

.gh-proc-row {
    background-color: #242424;
    border: 1px solid #323232;
    border-radius: 6px;
    padding: 6px 10px;
}

.gh-reboot-bar {
    background-color: #2E2418;
    border: 1.5px solid #FF8000;
    border-radius: 6px;
    padding: 6px 10px;
    color: #F0F0F0;
    font-size: 11px;
}

checkbutton {
    color: #E0E0E0;
    font-size: 11.5px;
}

checkbutton check {
    background-color: #2E2E2E;
    border: 1.5px solid #525252;
    border-radius: 3px;
}

checkbutton check:checked {
    background-color: #3AAEEF;
    border-color: #3AAEEF;
    color: #FFFFFF;
}

notebook,
notebook.frame {
    background-color: #1C1C1C;
    border: none;
    box-shadow: none;
}

notebook > stack,
notebook > stack:not(:only-child) {
    background-color: #1C1C1C;
    color: #F0F0F0;
    border: none;
    box-shadow: none;
}

notebook > header,
notebook > header.top {
    background-color: #1C1C1C;
    border: none;
    border-bottom: 1px solid #373737;
    box-shadow: none;
    padding: 0;
}

notebook > header > tabs > tab {
    background-image: none;
    background-color: #1C1C1C;
    color: #A8A8A8;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 7px 12px;
    margin: 0;
    box-shadow: none;
}

notebook > header > tabs > tab:hover {
    background-color: #242424;
    color: #E0E0E0;
    border: none;
    border-bottom: 2px solid #464646;
}

notebook > header > tabs > tab:checked {
    background-image: none;
    background-color: #1C1C1C;
    color: #F0F0F0;
    border: none;
    border-bottom: 2px solid #3AAEEF;
    box-shadow: none;
}

scrolledwindow, viewport {
    background-color: #1C1C1C;
    border: none;
}
"""


def _set_active_style(btn: Gtk.Button, state: str | None) -> None:
    ctx = btn.get_style_context()
    for cls in ("gh-active-eco", "gh-active-standard", "gh-active-turbo", "gh-active-custom"):
        ctx.remove_class(cls)
    if state:
        ctx.add_class(f"gh-active-{state}")


def _make_tile_button(icon_name: str, label_text: str, secondary: bool = False) -> Gtk.Button:
    btn = Gtk.Button()
    btn.get_style_context().add_class("gh-sec-tile" if secondary else "gh-tile")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    box.set_valign(Gtk.Align.CENTER)
    svg_path = ICONS_DIR / f"{icon_name}.svg"
    if svg_path.exists():
        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(svg_path), 20, 20, True)
        img = Gtk.Image.new_from_pixbuf(pixbuf)
        box.pack_start(img, False, False, 0)
    lbl_txt = Gtk.Label(label=label_text)
    lbl_txt.get_style_context().add_class("gh-tile-label")
    box.pack_start(lbl_txt, False, False, 0)
    btn.add(box)
    return btn


class KeyboardExtraDialog(Gtk.Dialog):
    """Windows G-Helper 'Extra' dialog for keyboard brightness, speed, presets, and states."""

    def __init__(self, parent: "GHelperWindow") -> None:
        super().__init__(title="Klavye — Ekstra Ayarlar", transient_for=parent, modal=True)
        self.parent_win = parent
        self._closed = False
        self.set_default_size(370, -1)
        self.set_resizable(False)
        self.connect("response", lambda d, *_: d.destroy())
        self.connect("delete-event", lambda d, *_: (d.destroy(), False)[1])
        self.connect("destroy", self._on_destroyed)

        content = self.get_content_area()
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(14)
        content.set_margin_end(14)
        content.set_spacing(10)

        l_br = Gtk.Label(label="Klavye Parlaklığı")
        l_br.get_style_context().add_class("gh-section-hdr")
        l_br.set_xalign(0)
        content.pack_start(l_br, False, False, 0)

        br_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        br_row.set_homogeneous(True)
        self.br_btns: dict[int, Gtk.Button] = {}
        cur_br = parent.last_telemetry.kbd_brightness if parent.last_telemetry else parent.cfg["kbd"]["brightness"]
        for lvl, lbl in ((0, "Kapalı"), (1, "%33"), (2, "%66"), (3, "%100")):
            b = Gtk.Button(label=lbl)
            b.get_style_context().add_class("gh-row-btn")
            _set_active_style(b, "standard" if cur_br == lvl else None)
            b.connect("clicked", self._on_br, lvl)
            br_row.pack_start(b, True, True, 0)
            self.br_btns[lvl] = b
        content.pack_start(br_row, False, False, 0)

        l_sp = Gtk.Label(label="Animasyon Hızı")
        l_sp.get_style_context().add_class("gh-section-hdr")
        l_sp.set_xalign(0)
        content.pack_start(l_sp, False, False, 0)

        sp_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        sp_row.set_homogeneous(True)
        self.sp_btns: dict[int, Gtk.Button] = {}
        cur_sp = parent.cfg["kbd"]["speed"]
        for sp, lbl in ((0, "Yavaş"), (1, "Orta"), (2, "Hızlı")):
            b = Gtk.Button(label=lbl)
            b.get_style_context().add_class("gh-row-btn")
            _set_active_style(b, "standard" if cur_sp == sp else None)
            b.connect("clicked", self._on_speed, sp)
            sp_row.pack_start(b, True, True, 0)
            self.sp_btns[sp] = b
        content.pack_start(sp_row, False, False, 0)

        l_pr = Gtk.Label(label="Hızlı Renkler")
        l_pr.get_style_context().add_class("gh-section-hdr")
        l_pr.set_xalign(0)
        content.pack_start(l_pr, False, False, 0)

        pr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        pr_row.set_homogeneous(True)
        for name, rgb in (
            ("Amber", (255, 140, 0)),
            ("Mavi", (58, 174, 239)),
            ("Yeşil", (6, 180, 138)),
            ("Kırmızı", (255, 32, 32)),
            ("Beyaz", (255, 255, 255)),
        ):
            b = Gtk.Button(label=name)
            b.get_style_context().add_class("gh-sec")
            b.connect("clicked", lambda _w, c=rgb: parent.set_kbd_color_rgb(c))
            pr_row.pack_start(b, True, True, 0)
        content.pack_start(pr_row, False, False, 0)

        l_st = Gtk.Label(label="Klavye Işığı Güç Durumları")
        l_st.get_style_context().add_class("gh-section-hdr")
        l_st.set_xalign(0)
        content.pack_start(l_st, False, False, 0)

        st_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.chks: dict[str, Gtk.CheckButton] = {}
        for key, label in (("boot", "Açılış"), ("awake", "Uyanık"), ("sleep", "Uyku"), ("shutdown", "Kapanış")):
            chk = Gtk.CheckButton(label=label)
            chk.set_active(bool(parent.cfg["kbd"].get(key, 1)))
            chk.connect("toggled", self._on_state_toggled)
            st_row.pack_start(chk, False, False, 0)
            self.chks[key] = chk
        content.pack_start(st_row, False, False, 0)

        self.show_all()
        action_area = self.get_action_area()
        if action_area is not None:
            action_area.hide()

    def _on_br(self, _btn, lvl: int) -> None:
        for k, b in self.br_btns.items():
            _set_active_style(b, "standard" if k == lvl else None)
        self.parent_win._trigger_kbd_brightness(lvl, manual=True)

    def _on_speed(self, _btn, sp: int) -> None:
        for k, b in self.sp_btns.items():
            _set_active_style(b, "standard" if k == sp else None)
        self.parent_win.cfg["kbd"]["speed"] = sp
        save_config(self.parent_win.cfg)
        self.parent_win._apply_kbd_rgb()

    def _on_state_toggled(self, _chk) -> None:
        vals = {k: (1 if c.get_active() else 0) for k, c in self.chks.items()}
        self.parent_win.cfg["kbd"].update(vals)
        save_config(self.parent_win.cfg)

        def worker():
            ok, msg = set_kbd_state(vals["boot"], vals["awake"], vals["sleep"], vals["shutdown"])
            GLib.idle_add(self.parent_win.set_tip, msg if ok else f"Hata: {msg}")

        threading.Thread(target=worker, daemon=True).start()

    def _on_destroyed(self, *_args) -> None:
        self._closed = True
        if self.parent_win._kbd_dialog is self:
            self.parent_win._kbd_dialog = None


class FansPowerDialog(Gtk.Dialog):
    """Windows G-Helper 'Fans + Power' window: Fan Curves, Per-Profile Boost/TDP, GPU Apps, Screen & Automation."""

    def __init__(self, parent: "GHelperWindow", initial_tab: int = 0) -> None:
        super().__init__(title="Fanlar + Güç — G-Helper Linux", transient_for=parent, modal=True)
        self.parent_win = parent
        self._closed = False
        self._timer_ids: list[int] = []
        self._profile = (
            parent.last_telemetry.profile
            if parent.last_telemetry
            else parent.cfg.get("profile", "balanced")
        )
        self.set_default_size(540, 580)
        self.set_resizable(False)
        self.connect("response", lambda d, *_: d.destroy())
        self.connect("delete-event", lambda d, *_: (d.destroy(), False)[1])
        self.connect("destroy", self._on_destroyed)

        content = self.get_content_area()
        content.set_margin_top(8)
        content.set_margin_bottom(10)
        content.set_margin_start(12)
        content.set_margin_end(12)

        self.notebook = Gtk.Notebook()
        content.pack_start(self.notebook, True, True, 0)

        self.notebook.append_page(self._build_fan_tab(), Gtk.Label(label="Fan Eğrileri"))
        self.notebook.append_page(self._build_power_tab(), Gtk.Label(label="CPU + GPU Güç"))
        self.notebook.append_page(self._build_gpu_apps_tab(), Gtk.Label(label="GPU Uygulamaları"))
        self.notebook.append_page(self._build_screen_auto_tab(), Gtk.Label(label="Ekran & Otomasyon"))

        self.show_all()
        action_area = self.get_action_area()
        if action_area is not None:
            action_area.hide()
        if 0 <= initial_tab < self.notebook.get_n_pages():
            self.notebook.set_current_page(initial_tab)

    def _on_destroyed(self, *_args) -> None:
        self._closed = True
        for tid in self._timer_ids:
            try:
                GLib.source_remove(tid)
            except Exception:
                pass
        self._timer_ids.clear()
        if self.parent_win._fans_dialog is self:
            self.parent_win._fans_dialog = None

    def select_tab(self, tab_index: int) -> None:
        if not self._closed and 0 <= tab_index < self.notebook.get_n_pages():
            self.notebook.set_current_page(tab_index)

    def update_live_temps(self, cpu_temp: float | None, gpu_temp: float | None) -> None:
        if self._closed:
            return
        self.cpu_curve.set_current_temp(cpu_temp)
        self.gpu_curve.set_current_temp(gpu_temp)

    # --- Tab 0: Fan Curves ---
    def _build_fan_tab(self) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(10)
        box.set_margin_bottom(6)
        box.set_margin_start(4)
        box.set_margin_end(4)

        cur_prof = self._profile

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl = Gtk.Label(label=f"Aktif Mod: {PROFILE_LABELS.get(cur_prof, cur_prof)}")
        lbl.get_style_context().add_class("gh-section-hdr")
        lbl.set_xalign(0)
        top.pack_start(lbl, True, True, 0)

        self.chk_custom_fan = Gtk.CheckButton(label="Özel Fan Eğrisi Uygula")
        cpu_en, cpu_pts = read_fan_curve("cpu")
        gpu_en, gpu_pts = read_fan_curve("gpu")
        saved_curve = self.parent_win.cfg["fan_curves"].get(cur_prof, {})
        self.chk_custom_fan.set_active(bool(cpu_en or gpu_en or saved_curve.get("enabled")))
        top.pack_end(self.chk_custom_fan, False, False, 0)
        box.pack_start(top, False, False, 0)

        self.cpu_curve = FanCurveWidget("CPU Fan", accent_rgb=(1.0, 0.50, 0.0))
        self.gpu_curve = FanCurveWidget("GPU Fan", accent_rgb=(58 / 255.0, 174 / 255.0, 239 / 255.0))

        if len(saved_curve.get("cpu", [])) == 8:
            self.cpu_curve.set_points([tuple(p) for p in saved_curve["cpu"]])
        elif len(cpu_pts) == 8:
            self.cpu_curve.set_points(cpu_pts)

        if len(saved_curve.get("gpu", [])) == 8:
            self.gpu_curve.set_points([tuple(p) for p in saved_curve["gpu"]])
        elif len(gpu_pts) == 8:
            self.gpu_curve.set_points(gpu_pts)

        if self.parent_win.last_telemetry:
            self.cpu_curve.set_current_temp(self.parent_win.last_telemetry.cpu_temp)
            self.gpu_curve.set_current_temp(self.parent_win.last_telemetry.gpu_temp)

        box.pack_start(self.cpu_curve, True, True, 0)
        box.pack_start(self.gpu_curve, True, True, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_apply = Gtk.Button(label="Uygula ve Kaydet")
        btn_apply.get_style_context().add_class("gh-row-btn")
        _set_active_style(btn_apply, "custom")
        btn_apply.connect("clicked", self._on_apply_curves)

        btn_reset = Gtk.Button(label="Fabrika Varsayılanı (EC)")
        btn_reset.get_style_context().add_class("gh-sec")
        btn_reset.connect("clicked", self._on_reset_curves)

        btn_row.pack_start(btn_apply, True, True, 0)
        btn_row.pack_start(btn_reset, True, True, 0)
        box.pack_start(btn_row, False, False, 0)
        return box

    def _on_apply_curves(self, _btn) -> None:
        prof = self._profile
        enabled = self.chk_custom_fan.get_active()
        c_pts = self.cpu_curve.get_points()
        g_pts = self.gpu_curve.get_points()

        self.parent_win.cfg["fan_curves"][prof] = {
            "enabled": enabled,
            "cpu": [list(p) for p in c_pts],
            "gpu": [list(p) for p in g_pts],
        }
        save_config(self.parent_win.cfg)

        def worker():
            ok1, m1 = set_fan_curve("cpu", enabled, c_pts)
            ok2, m2 = set_fan_curve("gpu", enabled, g_pts)
            msg = "Özel fan eğrisi uygulandı." if (ok1 and ok2) else f"{m1} | {m2}"
            GLib.idle_add(self.parent_win.set_tip, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_reset_curves(self, _btn) -> None:
        self.chk_custom_fan.set_active(False)
        prof = self._profile
        self.parent_win.cfg["fan_curves"][prof]["enabled"] = False
        save_config(self.parent_win.cfg)

        def worker():
            set_fan_curve("cpu", False, [])
            set_fan_curve("gpu", False, [])
            _, c_pts = read_fan_curve("cpu")
            _, g_pts = read_fan_curve("gpu")

            def update_ui() -> bool:
                if not self._closed:
                    if len(c_pts) == 8:
                        self.cpu_curve.set_points(c_pts)
                    if len(g_pts) == 8:
                        self.gpu_curve.set_points(g_pts)
                self.parent_win.set_tip("Fanlar fabrika otomatik EC eğrisine döndürüldü.")
                return False

            GLib.idle_add(update_ui)

        threading.Thread(target=worker, daemon=True).start()

    # --- Tab 1: Per-Profile CPU Boost + TDP + NVIDIA Limits ---
    def _build_power_tab(self) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        box.set_margin_top(10)
        box.set_margin_bottom(6)
        box.set_margin_start(6)
        box.set_margin_end(6)

        t = self.parent_win.last_telemetry
        cur_prof = self._profile
        prof_cfg = self.parent_win.cfg["profile_settings"].setdefault(
            cur_prof, dict(self.parent_win.cfg["profile_settings"]["balanced"])
        )

        # Active profile banner
        prof_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        l_prof = Gtk.Label(label=f"Aktif Profil Ayarları: {PROFILE_LABELS.get(cur_prof, cur_prof)}")
        l_prof.get_style_context().add_class("gh-section-hdr")
        l_prof.set_xalign(0)
        drv_txt = "asus-armoury" if (t and t.using_asus_armoury) else "asus-nb-wmi"
        l_drv = Gtk.Label(label=f"Sürücü: {drv_txt}")
        l_drv.get_style_context().add_class("gh-telemetry")
        prof_hdr.pack_start(l_prof, True, True, 0)
        prof_hdr.pack_end(l_drv, False, False, 0)
        box.pack_start(prof_hdr, False, False, 0)

        # CPU Boost per-profile toggle
        boost_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        l_boost = Gtk.Label(label="CPU Boost (Bu profil için otomatik kaydedilir)")
        l_boost.get_style_context().add_class("gh-section-hdr")
        l_boost.set_xalign(0)
        cur_boost = t.cpu_boost if (t and t.cpu_boost is not None) else bool(prof_cfg.get("cpu_boost", True))
        freq_txt = f"{t.cpu_max_ghz:.2f} GHz" if (t and t.cpu_max_ghz) else ""
        self.lbl_boost_state = Gtk.Label(
            label=f"{'Açık' if cur_boost else 'Kapalı (Serin)'}{(' · ' + freq_txt) if freq_txt else ''}"
        )
        self.lbl_boost_state.get_style_context().add_class("gh-telemetry")
        boost_hdr.pack_start(l_boost, True, True, 0)
        boost_hdr.pack_end(self.lbl_boost_state, False, False, 0)
        box.pack_start(boost_hdr, False, False, 0)

        boost_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        boost_row.set_homogeneous(True)
        self.btn_boost_off = Gtk.Button(label="Kapalı (Serin)")
        self.btn_boost_on = Gtk.Button(label="Açık (Maks. Hız)")
        for b in (self.btn_boost_off, self.btn_boost_on):
            b.get_style_context().add_class("gh-row-btn")
            boost_row.pack_start(b, True, True, 0)
        _set_active_style(self.btn_boost_off, "eco" if not cur_boost else None)
        _set_active_style(self.btn_boost_on, "standard" if cur_boost else None)
        self.btn_boost_off.connect("clicked", lambda *_: self._on_set_boost(False))
        self.btn_boost_on.connect("clicked", lambda *_: self._on_set_boost(True))
        box.pack_start(boost_row, False, False, 0)

        sep_top = Gtk.Box()
        sep_top.get_style_context().add_class("gh-sep")
        box.pack_start(sep_top, False, False, 3)

        self.chk_apply_pwr = Gtk.CheckButton(
            label="Bu profile geçildiğinde aşağıdaki özel güç limitlerini otomatik uygula"
        )
        self.chk_apply_pwr.set_active(bool(prof_cfg.get("apply_power", False)))
        box.pack_start(self.chk_apply_pwr, False, False, 0)

        # Read real hardware bounds from asus-armoury
        pl1_lo, pl1_hi = read_asus_bounds("ppt_pl1_spl", 15, 80)
        pl2_lo, pl2_hi = read_asus_bounds("ppt_pl2_sppt", 35, 80)
        fppt_lo, fppt_hi = read_asus_bounds("ppt_pl3_fppt", 35, 80)
        nvb_lo, nvb_hi = read_asus_bounds("nv_dynamic_boost", 5, 25)
        nvt_lo, nvt_hi = read_asus_bounds("nv_temp_target", 75, 87)

        def make_slider(title: str, lo: int, hi: int, val: int, unit: str) -> Gtk.Scale:
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
            l_title = Gtk.Label(label=title)
            l_title.get_style_context().add_class("gh-section-hdr")
            l_title.set_xalign(0)
            locked = lo >= hi
            if locked:
                clamped = lo
                l_val = Gtk.Label(label=f"{lo} {unit} (Kilitli)")
                scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, lo + 1, 1)
                scale.set_sensitive(False)
            else:
                clamped = max(lo, min(hi, val))
                l_val = Gtk.Label(label=f"{clamped} {unit}")
                scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, 1)
                scale.connect("value-changed", lambda s, lbl=l_val, u=unit: lbl.set_text(f"{int(s.get_value())} {u}"))
            l_val.get_style_context().add_class("gh-telemetry")
            hdr.pack_start(l_title, True, True, 0)
            hdr.pack_end(l_val, False, False, 0)

            scale.get_style_context().add_class("gh-power-scale")
            scale.set_draw_value(False)
            scale.set_value(clamped)

            row.pack_start(hdr, False, False, 0)
            row.pack_start(scale, False, False, 0)
            box.pack_start(row, False, False, 0)
            return scale

        cur_pl1 = t.ppt_pl1_spl if (t and t.ppt_pl1_spl and t.ppt_pl1_spl >= pl1_lo) else prof_cfg["pl1_spl"]
        cur_pl2 = t.ppt_pl2_sppt if (t and t.ppt_pl2_sppt and t.ppt_pl2_sppt >= pl2_lo) else prof_cfg["pl2_sppt"]
        cur_fppt = t.ppt_fppt if (t and t.ppt_fppt and t.ppt_fppt >= fppt_lo) else prof_cfg["fppt"]
        cur_nvb = t.nv_dynamic_boost if (t and t.nv_dynamic_boost is not None) else prof_cfg["nv_dynamic_boost"]
        cur_nvt = t.nv_temp_target if (t and t.nv_temp_target is not None) else prof_cfg["nv_temp_target"]

        self.s_pl1 = make_slider(f"CPU Sustained (SPL / PL1) [{pl1_lo}–{pl1_hi}W]", pl1_lo, pl1_hi, cur_pl1, "W")
        self.s_pl2 = make_slider(f"CPU Short Boost (sPPT / PL2) [{pl2_lo}–{pl2_hi}W]", pl2_lo, pl2_hi, cur_pl2, "W")
        self.s_fppt = make_slider(f"CPU Peak (fPPT) [{fppt_lo}–{fppt_hi}W]", fppt_lo, fppt_hi, cur_fppt, "W")

        sep_pwr = Gtk.Box()
        sep_pwr.get_style_context().add_class("gh-sep")
        box.pack_start(sep_pwr, False, False, 3)

        nvb_lbl = (
            "NVIDIA Dynamic Boost (Pilde devre dışı)"
            if nvb_lo >= nvb_hi
            else f"NVIDIA Dynamic Boost [{nvb_lo}–{nvb_hi}W]"
        )
        self.s_nv_boost = make_slider(nvb_lbl, nvb_lo, nvb_hi, cur_nvb, "W")
        self.s_nv_temp = make_slider(f"NVIDIA Sıcaklık Hedefi [{nvt_lo}–{nvt_hi}°C]", nvt_lo, nvt_hi, cur_nvt, "°C")

        btn = Gtk.Button(label="Bu Profil İçin Güç Limitlerini Uygula ve Kaydet")
        btn.get_style_context().add_class("gh-row-btn")
        _set_active_style(btn, "standard")
        btn.connect("clicked", self._on_apply_power)
        box.pack_end(btn, False, False, 0)
        return box

    def _on_set_boost(self, enabled: bool) -> None:
        _set_active_style(self.btn_boost_off, "eco" if not enabled else None)
        _set_active_style(self.btn_boost_on, "standard" if enabled else None)
        self.lbl_boost_state.set_text("Uygulanıyor...")

        def schedule_freq_read() -> bool:
            if self._closed:
                return False

            def bg_read() -> None:
                t = get_telemetry()

                def apply_lbl() -> bool:
                    if self._closed:
                        return False
                    freq_txt = f" · {t.cpu_max_ghz:.2f} GHz" if t.cpu_max_ghz else ""
                    self.lbl_boost_state.set_text(f"{'Açık' if enabled else 'Kapalı (Serin)'}{freq_txt}")
                    return False

                GLib.idle_add(apply_lbl)

            threading.Thread(target=bg_read, daemon=True).start()
            return False

        self.parent_win._trigger_cpu_boost(enabled, profile_override=self._profile)
        self._timer_ids.append(GLib.timeout_add(400, schedule_freq_read))

    def _on_apply_power(self, _btn) -> None:
        cur_prof = self._profile
        prof_cfg = self.parent_win.cfg["profile_settings"].setdefault(
            cur_prof, dict(self.parent_win.cfg["profile_settings"]["balanced"])
        )
        # Preserve existing AC config values for any slider currently locked by firmware (e.g. on battery)
        pl1 = int(self.s_pl1.get_value()) if self.s_pl1.get_sensitive() else int(prof_cfg["pl1_spl"])
        pl2 = (
            max(pl1, int(self.s_pl2.get_value()))
            if self.s_pl2.get_sensitive()
            else int(prof_cfg["pl2_sppt"])
        )
        fppt = (
            max(pl2, int(self.s_fppt.get_value()))
            if self.s_fppt.get_sensitive()
            else int(prof_cfg["fppt"])
        )
        boost = (
            int(self.s_nv_boost.get_value())
            if self.s_nv_boost.get_sensitive()
            else int(prof_cfg["nv_dynamic_boost"])
        )
        ntemp = (
            int(self.s_nv_temp.get_value())
            if self.s_nv_temp.get_sensitive()
            else int(prof_cfg["nv_temp_target"])
        )
        auto_apply = self.chk_apply_pwr.get_active()

        prof_cfg.update(
            {
                "apply_power": auto_apply,
                "pl1_spl": pl1,
                "pl2_sppt": pl2,
                "fppt": fppt,
                "nv_dynamic_boost": boost,
                "nv_temp_target": ntemp,
            }
        )
        save_config(self.parent_win.cfg)

        def worker():
            ok, msg = set_power_limits(pl1, pl2, fppt, boost, ntemp)
            GLib.idle_add(self.parent_win.set_tip, msg if ok else f"Hata: {msg}")

        threading.Thread(target=worker, daemon=True).start()

    # --- Tab 2: NVIDIA GPU Apps Viewer / Stopper ---
    def _build_gpu_apps_tab(self) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(10)
        box.set_margin_bottom(6)
        box.set_margin_start(6)
        box.set_margin_end(6)

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl = Gtk.Label(label="RTX 4060 Kullanan Uygulamalar")
        lbl.get_style_context().add_class("gh-section-hdr")
        lbl.set_xalign(0)
        btn_ref = Gtk.Button(label="Yenile")
        btn_ref.get_style_context().add_class("gh-sec")
        btn_ref.connect("clicked", lambda *_: self._refresh_gpu_apps())
        hdr.pack_start(lbl, True, True, 0)
        hdr.pack_end(btn_ref, False, False, 0)
        box.pack_start(hdr, False, False, 0)

        tip = Gtk.Label(
            label="Standard (Hibrit) modda RTX 4060'ı uyanık tutan uygulamaları buradan görüp kapatabilirsiniz. "
            "Masaüstü ve sistem işlemleri (Xorg, Cinnamon vb.) güvenlik için korunur."
        )
        tip.get_style_context().add_class("gh-tip")
        tip.set_xalign(0)
        tip.set_line_wrap(True)
        tip.set_max_width_chars(62)
        box.pack_start(tip, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.gpu_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        scroll.add(self.gpu_list_box)
        box.pack_start(scroll, True, True, 0)

        self._refresh_gpu_apps()
        return box

    def _refresh_gpu_apps(self) -> None:
        if self._closed:
            return
        for child in self.gpu_list_box.get_children():
            self.gpu_list_box.remove(child)
        loading = Gtk.Label(label="GPU işlemleri sorgulanıyor...")
        loading.get_style_context().add_class("gh-telemetry")
        loading.set_margin_top(24)
        self.gpu_list_box.pack_start(loading, False, False, 0)
        self.gpu_list_box.show_all()

        def worker() -> None:
            procs = get_gpu_processes()
            GLib.idle_add(self._render_gpu_apps, procs)

        threading.Thread(target=worker, daemon=True).start()

    def _render_gpu_apps(self, procs: list) -> bool:
        if self._closed:
            return False
        for child in self.gpu_list_box.get_children():
            self.gpu_list_box.remove(child)

        if not procs:
            empty = Gtk.Label(label="Şu an NVIDIA GPU üzerinde aktif uygulama yok (GPU uykuda veya boşta).")
            empty.get_style_context().add_class("gh-telemetry")
            empty.set_margin_top(24)
            self.gpu_list_box.pack_start(empty, False, False, 0)
            self.gpu_list_box.show_all()
            return False

        for p in procs:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.get_style_context().add_class("gh-proc-row")

            info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            l_name = Gtk.Label(label=f"{p.name}  (PID {p.pid})")
            l_name.get_style_context().add_class("gh-section-hdr")
            l_name.set_xalign(0)
            l_meta = Gtk.Label(label=f"Tip: {p.proc_type} · GPU: {p.sm_pct} · VRAM: {p.mem_pct}")
            l_meta.get_style_context().add_class("gh-telemetry")
            l_meta.set_xalign(0)
            info.pack_start(l_name, False, False, 0)
            info.pack_start(l_meta, False, False, 0)
            row.pack_start(info, True, True, 0)

            btn_kill = Gtk.Button(label="Sistem" if p.protected else "Durdur")
            btn_kill.get_style_context().add_class("gh-sec")
            if p.protected:
                btn_kill.set_sensitive(False)
                btn_kill.set_tooltip_text("Masaüstü/sistem işlemi güvenlik için korunur.")
            else:
                btn_kill.get_style_context().add_class("gh-danger")
                btn_kill.connect("clicked", self._on_kill_gpu_proc, p.pid)
            row.pack_end(btn_kill, False, False, 0)
            self.gpu_list_box.pack_start(row, False, False, 0)

        self.gpu_list_box.show_all()
        return False

    def _on_kill_gpu_proc(self, _btn, pid: int) -> None:
        ok, msg = terminate_gpu_process(pid)
        self.parent_win.set_tip(msg)

        def after_kill() -> bool:
            if not self._closed:
                self._refresh_gpu_apps()
            return False

        self._timer_ids.append(GLib.timeout_add(350, after_kill))

    # --- Tab 3: Screen Visuals (Kelvin + Dimming), Caffeine, and Manual-Priority Automation ---
    def _build_screen_auto_tab(self) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(10)
        box.set_margin_bottom(6)
        box.set_margin_start(6)
        box.set_margin_end(6)

        cfg = self.parent_win.cfg
        vis = cfg["visual"]

        # 1. Color Temperature (Night Light)
        ct_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        l_ct = Gtk.Label(label="Ekran Renk Sıcaklığı (Gece Işığı)")
        l_ct.get_style_context().add_class("gh-section-hdr")
        l_ct.set_xalign(0)
        self.lbl_kelvin = Gtk.Label(label=f"{vis['color_temp_k']} K")
        self.lbl_kelvin.get_style_context().add_class("gh-telemetry")
        ct_hdr.pack_start(l_ct, True, True, 0)
        ct_hdr.pack_end(self.lbl_kelvin, False, False, 0)
        box.pack_start(ct_hdr, False, False, 0)

        self.scale_kelvin = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 3000, 6500, 100)
        self.scale_kelvin.get_style_context().add_class("gh-warm-scale")
        self.scale_kelvin.set_draw_value(False)
        self.scale_kelvin.set_value(vis["color_temp_k"])
        self.scale_kelvin.connect("value-changed", self._on_visual_slider_changed)
        box.pack_start(self.scale_kelvin, False, False, 0)

        ct_presets = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ct_presets.set_homogeneous(True)
        for lbl, k_val in (("Sıcak (3500K)", 3500), ("Gece (4500K)", 4500), ("Ilık (5500K)", 5500), ("Normal (6500K)", 6500)):
            b = Gtk.Button(label=lbl)
            b.get_style_context().add_class("gh-sec")
            b.connect("clicked", lambda _w, kv=k_val: self.scale_kelvin.set_value(kv))
            ct_presets.pack_start(b, True, True, 0)
        box.pack_start(ct_presets, False, False, 0)

        # 2. Flicker-free software brightness dimming
        br_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        l_br = Gtk.Label(label="Ekstra Yazılımsal Karartma (Flicker-Free)")
        l_br.get_style_context().add_class("gh-section-hdr")
        l_br.set_xalign(0)
        self.lbl_vis_br = Gtk.Label(label=f"%{vis['brightness_pct']}")
        self.lbl_vis_br.get_style_context().add_class("gh-telemetry")
        br_hdr.pack_start(l_br, True, True, 0)
        br_hdr.pack_end(self.lbl_vis_br, False, False, 0)
        box.pack_start(br_hdr, False, False, 0)

        self.scale_vis_br = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 50, 100, 5)
        self.scale_vis_br.get_style_context().add_class("gh-power-scale")
        self.scale_vis_br.set_draw_value(False)
        self.scale_vis_br.set_value(vis["brightness_pct"])
        self.scale_vis_br.connect("value-changed", self._on_visual_slider_changed)
        box.pack_start(self.scale_vis_br, False, False, 0)

        sep1 = Gtk.Box()
        sep1.get_style_context().add_class("gh-sep")
        box.pack_start(sep1, False, False, 3)

        # 3. Caffeine (Keep Screen Awake)
        caf_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        l_caf = Gtk.Label(label="Uyanık Tut (Ekran Kararmasını Engelle)")
        l_caf.get_style_context().add_class("gh-section-hdr")
        l_caf.set_xalign(0)
        self.btn_caffeine = Gtk.Button(label="Açık" if self.parent_win.caffeine_active else "Kapalı")
        self.btn_caffeine.get_style_context().add_class("gh-row-btn")
        _set_active_style(self.btn_caffeine, "custom" if self.parent_win.caffeine_active else None)
        self.btn_caffeine.connect("clicked", self._on_caffeine_clicked)
        caf_row.pack_start(l_caf, True, True, 0)
        caf_row.pack_end(self.btn_caffeine, False, False, 0)
        box.pack_start(caf_row, False, False, 0)

        sep2 = Gtk.Box()
        sep2.get_style_context().add_class("gh-sep")
        box.pack_start(sep2, False, False, 3)

        # 4. Smart AC <-> Battery Automations (Manual Override Always Wins)
        l_auto = Gtk.Label(label="Priz ↔ Pil Otomasyonları (Manuel Seçimin Önceliklidir)")
        l_auto.get_style_context().add_class("gh-section-hdr")
        l_auto.set_xalign(0)
        box.pack_start(l_auto, False, False, 0)

        for key, label in (
            ("auto_refresh_on_battery", "Pilde otomatik 60Hz, prizde 144Hz (manuel 144Hz seçersen öyle kalır)"),
            ("auto_od_on_battery", "Pilde Panel Overdrive kapat, prizde aç"),
            ("auto_silent_on_battery", "Pilde Sessiz (Silent), prizde Dengeli (Balanced) moda geç"),
            ("auto_dim_kbd_on_battery", "Pilde klavye ışığını %33'e kıs, prizde eski parlaklığa dön"),
            ("osd_notifications", "Fn+F5 ve mod/güç değişimlerinde masaüstü bildirimi göster"),
        ):
            chk = Gtk.CheckButton(label=label)
            chk.set_active(bool(cfg.get(key, False)))
            chk.connect("toggled", lambda w, k=key: self.parent_win.save_bool_flag(k, w.get_active()))
            box.pack_start(chk, False, False, 0)

        return box

    def _on_visual_slider_changed(self, _scale) -> None:
        k = int(round(self.scale_kelvin.get_value()))
        br = int(round(self.scale_vis_br.get_value()))
        self.lbl_kelvin.set_text(f"{k} K")
        self.lbl_vis_br.set_text(f"%{br}")
        self.parent_win.apply_visual_settings(k, br)

    def _on_caffeine_clicked(self, _btn) -> None:
        active = self.parent_win.toggle_caffeine()
        self.btn_caffeine.set_label("Açık" if active else "Kapalı")
        _set_active_style(self.btn_caffeine, "custom" if active else None)


class GHelperWindow(Gtk.ApplicationWindow):
    """Exact Windows G-Helper layout & aesthetic for ASUS TUF/ROG on Linux (v2.0)."""

    def __init__(self, app: Gtk.Application, start_minimized: bool = False) -> None:
        super().__init__(application=app, title=f"{APP_NAME} — ASUS TUF Gaming")
        self.app = app
        self.cfg = load_config()
        self.last_telemetry: Telemetry | None = None
        self.last_display: DisplayInfo | None = None
        self._last_on_ac: bool | None = None
        self._last_hw_profile: str | None = None
        self._ui_profile_until: float = 0.0
        self._updating_ui = False
        self._dragging_bat = False
        self._reboot_pending = False
        self._custom_tip: str | None = None
        self._bat_pop_hide_id: int | None = None
        self._visual_timer_id: int | None = None
        self._inhibit_cookie: int | None = None
        self._osd_notif_id: int = 0
        self._fans_dialog: FansPowerDialog | None = None
        self._kbd_dialog: KeyboardExtraDialog | None = None
        self._poll_busy: bool = False
        self._quitting: bool = False
        self._auto_dimmed_kbd: bool = False

        self._apply_css()
        self.set_default_size(436, -1)
        self.set_resizable(False)
        if ICON_PATH.exists():
            self.set_icon_from_file(str(ICON_PATH))

        self.connect("delete-event", self._on_delete_event)
        self.connect("key-press-event", self._on_key_press)

        self._build_ui()
        self.tray = TrayController(
            icon_path=ICON_PATH,
            on_toggle_window=self.toggle_visibility,
            on_select_profile=self._trigger_profile,
            on_select_battery_limit=self._trigger_battery_limit,
            on_select_refresh=lambda hz: self._trigger_refresh_rate(hz, manual=True),
            on_select_cpu_boost=self._trigger_cpu_boost,
            on_select_night_light=self._tray_set_night_light,
            on_toggle_caffeine=self.toggle_caffeine,
            on_open_gpu_apps=lambda: self._open_fans_power(initial_tab=2),
            on_quit=self._quit_app,
        )

        # Restore saved screen visual (Night Light / dimming) if customized
        vis = self.cfg.get("visual", {})
        if vis.get("color_temp_k", 6500) != 6500 or vis.get("brightness_pct", 100) != 100:
            apply_screen_visual(vis.get("color_temp_k", 6500), vis.get("brightness_pct", 100))

        self._refresh_all()
        if self.last_telemetry:
            self._last_hw_profile = self.last_telemetry.profile
            self._last_on_ac = self.last_telemetry.on_ac

        GLib.timeout_add(1500, self._on_timer_tick)

        if not (start_minimized or self.cfg.get("start_minimized")):
            self._show_positioned()

    @property
    def caffeine_active(self) -> bool:
        return self._inhibit_cookie is not None

    def _send_osd(self, title: str, body: str) -> None:
        if not self.cfg.get("osd_notifications", True):
            return
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            icon = str(ICON_PATH) if ICON_PATH.exists() else "preferences-system"
            res = bus.call_sync(
                "org.freedesktop.Notifications",
                "/org/freedesktop/Notifications",
                "org.freedesktop.Notifications",
                "Notify",
                GLib.Variant(
                    "(susssasa{sv}i)",
                    (APP_NAME, self._osd_notif_id, icon, title, body, [], {"transient": GLib.Variant("b", True)}, 2500),
                ),
                GLib.VariantType("(u)"),
                Gio.DBusCallFlags.NONE,
                1500,
                None,
            )
            self._osd_notif_id = int(res.unpack()[0])
        except Exception:
            pass

    def toggle_caffeine(self) -> bool:
        """Toggle Cinnamon screen-blank/idle inhibition via org.gnome.SessionManager D-Bus."""
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            if self._inhibit_cookie is None:
                res = bus.call_sync(
                    "org.gnome.SessionManager",
                    "/org/gnome/SessionManager",
                    "org.gnome.SessionManager",
                    "Inhibit",
                    GLib.Variant("(susu)", (APP_ID, 0, "G-Helper Linux Uyanık Tut aktif", 8)),
                    GLib.VariantType("(u)"),
                    Gio.DBusCallFlags.NONE,
                    2000,
                    None,
                )
                self._inhibit_cookie = int(res.unpack()[0])
                self.tray.set_caffeine_label(True)
                self.set_tip("Uyanık Tut açıldı (ekran kararması engellendi).")
                self._send_osd("G-Helper — Uyanık Tut Açık", "Ekran kararması ve boşta uyku geçici olarak engellendi.")
            else:
                bus.call_sync(
                    "org.gnome.SessionManager",
                    "/org/gnome/SessionManager",
                    "org.gnome.SessionManager",
                    "Uninhibit",
                    GLib.Variant("(u)", (self._inhibit_cookie,)),
                    None,
                    Gio.DBusCallFlags.NONE,
                    2000,
                    None,
                )
                self._inhibit_cookie = None
                self.tray.set_caffeine_label(False)
                self.set_tip("Uyanık Tut kapatıldı.")
                self._send_osd("G-Helper — Uyanık Tut Kapalı", "Normal ekran güç yönetimi geri döndü.")
        except Exception as e:
            self.set_tip(f"Uyanık Tut hatası: {e}")
        return self.caffeine_active

    def _release_caffeine(self) -> None:
        if self._inhibit_cookie is not None:
            try:
                bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
                bus.call_sync(
                    "org.gnome.SessionManager",
                    "/org/gnome/SessionManager",
                    "org.gnome.SessionManager",
                    "Uninhibit",
                    GLib.Variant("(u)", (self._inhibit_cookie,)),
                    None,
                    Gio.DBusCallFlags.NONE,
                    1500,
                    None,
                )
            except Exception:
                pass
            self._inhibit_cookie = None

    def apply_visual_settings(self, kelvin: int, brightness_pct: int) -> None:
        self.cfg["visual"]["color_temp_k"] = kelvin
        self.cfg["visual"]["brightness_pct"] = brightness_pct
        save_config(self.cfg)
        if self._visual_timer_id is not None:
            GLib.source_remove(self._visual_timer_id)

        def do_apply() -> bool:
            self._visual_timer_id = None
            ok, msg = apply_screen_visual(kelvin, brightness_pct)
            self.set_tip(msg if ok else f"Hata: {msg}")
            return False

        self._visual_timer_id = GLib.timeout_add(60, do_apply)

    def _tray_set_night_light(self, kelvin: int) -> None:
        br = self.cfg.get("visual", {}).get("brightness_pct", 100)
        self.apply_visual_settings(kelvin, br)
        self._send_osd("G-Helper — Ekran Tonu", f"Renk sıcaklığı {kelvin}K olarak ayarlandı.")

    def _visual_tuple(self) -> tuple[int, int]:
        vis = self.cfg.get("visual", {})
        return (int(vis.get("color_temp_k", 6500)), int(vis.get("brightness_pct", 100)))

    def _open_fans_power(self, initial_tab: int = 0) -> None:
        if not self.is_visible():
            self._show_positioned()
            self._refresh_all()
        if self._fans_dialog is not None and not self._fans_dialog._closed:
            self._fans_dialog.select_tab(initial_tab)
            self._fans_dialog.present()
            return
        self._fans_dialog = FansPowerDialog(self, initial_tab=initial_tab)

    def _open_kbd_extra(self) -> None:
        if self._kbd_dialog is not None and not self._kbd_dialog._closed:
            self._kbd_dialog.present()
            return
        self._kbd_dialog = KeyboardExtraDialog(self)

    def _apply_css(self) -> None:
        settings = Gtk.Settings.get_default()
        if settings is not None:
            settings.set_property("gtk-application-prefer-dark-theme", True)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_USER,
        )

    def _position_bottom_right(self) -> None:
        display = Gdk.Display.get_default()
        if not display:
            return
        mon = display.get_primary_monitor() or display.get_monitor(0)
        if not mon:
            return
        wa = mon.get_workarea()
        alloc = self.get_allocation()
        win_w = max(alloc.width, 436)
        win_h = max(alloc.height, 490)
        margin = 12
        x = wa.x + wa.width - win_w - margin
        y = wa.y + wa.height - win_h - margin
        self.move(max(wa.x, x), max(wa.y, y))

    def _show_positioned(self) -> None:
        self.show_all()
        self.reboot_banner.set_visible(self._reboot_pending)
        GLib.idle_add(self._position_bottom_right)
        self.present()

    def _build_ui(self) -> None:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.set_margin_top(12)
        root.set_margin_bottom(12)
        root.set_margin_start(14)
        root.set_margin_end(14)
        self.add(root)

        # --- 1. Performance Mode ---
        self.lbl_cpu_tel = self._add_section_header(root, "Performans Modu", "CPU: --°C · Fan: -- RPM")
        perf_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        perf_row.set_homogeneous(True)
        self.btn_prof: dict[str, Gtk.Button] = {
            "quiet": _make_tile_button("silent", "Sessiz"),
            "balanced": _make_tile_button("balanced", "Dengeli"),
            "performance": _make_tile_button("turbo", "Turbo"),
        }
        for key, btn in self.btn_prof.items():
            btn.connect("clicked", lambda _w, k=key: self._trigger_profile(k))
            perf_row.pack_start(btn, True, True, 0)

        self.btn_fans_power = _make_tile_button("fans", "Fan + Güç", secondary=True)
        self.btn_fans_power.connect("clicked", lambda *_: self._open_fans_power(0))
        perf_row.pack_start(self.btn_fans_power, True, True, 0)
        root.pack_start(perf_row, False, False, 0)

        # --- 2. GPU Mode ---
        self.lbl_gpu_tel = self._add_section_header(root, "GPU Modu", "GPU: --°C · Fan: -- RPM")
        gpu_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        gpu_row.set_homogeneous(True)
        self.btn_gpu: dict[str, Gtk.Button] = {
            "eco": _make_tile_button("eco", "Eco"),
            "standard": _make_tile_button("standard", "Standard"),
            "ultimate": _make_tile_button("ultimate", "Ultimate"),
        }
        for key, btn in self.btn_gpu.items():
            btn.connect("clicked", lambda _w, k=key: self._trigger_gpu_mode(k))
            gpu_row.pack_start(btn, True, True, 0)
        root.pack_start(gpu_row, False, False, 0)

        self.lbl_gpu_tip = Gtk.Label(label="")
        self.lbl_gpu_tip.get_style_context().add_class("gh-tip")
        self.lbl_gpu_tip.set_xalign(0)
        self.lbl_gpu_tip.set_line_wrap(True)
        root.pack_start(self.lbl_gpu_tip, False, False, 0)

        self.reboot_banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.reboot_banner.get_style_context().add_class("gh-reboot-bar")
        lbl_rb = Gtk.Label(label="GPU modu değişikliği yeniden başlatma gerektirir.")
        lbl_rb.set_xalign(0)
        btn_rb = Gtk.Button(label="Yeniden Başlat")
        btn_rb.get_style_context().add_class("gh-sec")
        btn_rb.connect("clicked", self._on_reboot_clicked)
        self.reboot_banner.pack_start(lbl_rb, True, True, 0)
        self.reboot_banner.pack_end(btn_rb, False, False, 0)
        root.pack_start(self.reboot_banner, False, False, 0)

        # --- 3. Laptop Screen ---
        self.lbl_screen_tel = self._add_section_header(root, "Laptop Ekranı", "1920×1080 · 144Hz")
        scr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        scr_row.set_homogeneous(True)
        self.btn_auto_hz = Gtk.Button(label="Oto")
        self.btn_hz_60 = Gtk.Button(label="60Hz")
        self.btn_hz_144 = Gtk.Button(label="144Hz")
        self.btn_od = Gtk.Button(label="Overdrive")
        for b in (self.btn_auto_hz, self.btn_hz_60, self.btn_hz_144, self.btn_od):
            b.get_style_context().add_class("gh-row-btn")
            scr_row.pack_start(b, True, True, 0)
        self.btn_auto_hz.set_tooltip_text("Pilde otomatik 60Hz, prizde 144Hz (manuel seçimin her zaman önceliklidir)")
        self.btn_auto_hz.connect("clicked", self._on_toggle_auto_hz)
        self.btn_hz_60.connect("clicked", lambda *_: self._trigger_refresh_rate(60, manual=True))
        self.btn_hz_144.connect("clicked", lambda *_: self._trigger_refresh_rate(144, manual=True))
        self.btn_od.connect("clicked", self._on_toggle_od)
        root.pack_start(scr_row, False, False, 0)

        # --- 4. Laptop Keyboard ---
        self.lbl_kbd_tel = self._add_section_header(root, "Laptop Klavyesi", "Parlaklık: %100")
        kbd_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        self.cmb_rgb_mode = Gtk.ComboBoxText()
        for m_id, m_label in TUF_RGB_MODES:
            self.cmb_rgb_mode.append(str(m_id), m_label)
        self.cmb_rgb_mode.set_active_id(str(self.cfg["kbd"]["mode"]))
        self.cmb_rgb_mode.connect("changed", lambda *_: self._apply_kbd_rgb())
        kbd_row.pack_start(self.cmb_rgb_mode, True, True, 0)

        self.btn_kbd_color = Gtk.Button()
        self.btn_kbd_color.get_style_context().add_class("gh-row-btn")
        c_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        c_box.set_halign(Gtk.Align.CENTER)
        c_box.set_valign(Gtk.Align.CENTER)
        self.color_swatch = Gtk.DrawingArea()
        self.color_swatch.set_size_request(14, 14)
        self.color_swatch.set_valign(Gtk.Align.CENTER)
        self.color_swatch.set_halign(Gtk.Align.CENTER)
        self.color_swatch.connect("draw", self._on_draw_swatch)
        c_box.pack_start(self.color_swatch, False, False, 0)
        c_box.pack_start(Gtk.Label(label="Renk"), False, False, 0)
        self.btn_kbd_color.add(c_box)
        self.btn_kbd_color.connect("clicked", self._on_pick_color_dialog)
        kbd_row.pack_start(self.btn_kbd_color, False, False, 0)

        btn_kbd_extra = Gtk.Button(label="Ekstra")
        btn_kbd_extra.get_style_context().add_class("gh-sec")
        btn_kbd_extra.connect("clicked", lambda *_: self._open_kbd_extra())
        kbd_row.pack_start(btn_kbd_extra, False, False, 0)
        root.pack_start(kbd_row, False, False, 0)

        # --- 5. Battery Charge Limit + Instant Health Popover ---
        self.lbl_bat_hdr_left = Gtk.Label(label="Batarya Şarj Sınırı: %80")
        self.lbl_bat_hdr_left.get_style_context().add_class("gh-section-hdr")
        self.lbl_bat_hdr_left.set_xalign(0)

        self.bat_health_btn = Gtk.Button()
        self.bat_health_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.bat_health_btn.get_style_context().add_class("gh-bat-badge")
        self.bat_health_btn.add_events(
            Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
        )
        bat_badge = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        bat_svg = ICONS_DIR / "battery_health.svg"
        if bat_svg.exists():
            pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(bat_svg), 16, 16, True)
            img_bat = Gtk.Image.new_from_pixbuf(pb)
            bat_badge.pack_start(img_bat, False, False, 0)
        self.lbl_bat_tel = Gtk.Label(label="--")
        self.lbl_bat_tel.get_style_context().add_class("gh-telemetry")
        self.lbl_bat_tel.set_xalign(1)
        bat_badge.pack_start(self.lbl_bat_tel, False, False, 0)
        self.bat_health_btn.add(bat_badge)

        self.bat_popover = Gtk.Popover.new(self.bat_health_btn)
        self.bat_popover.set_modal(False)
        self.bat_popover.set_position(Gtk.PositionType.TOP)
        self.bat_popover.get_style_context().add_class("gh-health-pop")
        self.lbl_bat_health_pop = Gtk.Label()
        self.lbl_bat_health_pop.set_use_markup(True)
        self.lbl_bat_health_pop.set_xalign(0)
        self.lbl_bat_health_pop.set_margin_top(2)
        self.lbl_bat_health_pop.set_margin_bottom(2)
        self.lbl_bat_health_pop.set_margin_start(4)
        self.lbl_bat_health_pop.set_margin_end(4)
        self.bat_popover.add(self.lbl_bat_health_pop)
        self.lbl_bat_health_pop.show()

        self.bat_health_btn.connect("enter-notify-event", self._on_bat_hover_enter)
        self.bat_health_btn.connect("leave-notify-event", self._on_bat_hover_leave)
        self.bat_health_btn.connect("clicked", self._on_bat_clicked)

        bat_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bat_hdr.pack_start(self.lbl_bat_hdr_left, True, True, 0)
        bat_hdr.pack_end(self.bat_health_btn, False, False, 0)
        root.pack_start(bat_hdr, False, False, 0)

        bat_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.scale_bat = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 40, 100, 5)
        self.scale_bat.get_style_context().add_class("gh-bat-scale")
        self.scale_bat.set_draw_value(False)
        self.scale_bat.set_value(self.cfg.get("battery_limit", 80))
        self.scale_bat.connect("button-press-event", self._on_bat_slider_pressed)
        self.scale_bat.connect("button-release-event", self._on_bat_slider_released)
        self.scale_bat.connect("value-changed", self._on_bat_slider_moved)

        btn_bat_100 = Gtk.Button(label="100%")
        btn_bat_100.get_style_context().add_class("gh-sec")
        btn_bat_100.set_tooltip_text("Tek tıkla %100 tam şarj sınırına al")
        btn_bat_100.connect("clicked", lambda *_: self._trigger_battery_limit(100))

        bat_row.pack_start(self.scale_bat, True, True, 0)
        bat_row.pack_end(btn_bat_100, False, False, 0)
        root.pack_start(bat_row, False, False, 0)

        # --- 6. Run on Startup & Status Line ---
        sep = Gtk.Box()
        sep.get_style_context().add_class("gh-sep")
        root.pack_start(sep, False, False, 2)

        startup_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.chk_startup = Gtk.CheckButton(label="Başlangıçta Çalıştır")
        self.chk_startup.set_active(AUTOSTART_FILE.exists())
        self.chk_startup.connect("toggled", self._on_toggle_startup)
        self.lbl_charge_info = Gtk.Label(label=f"v{__version__}")
        self.lbl_charge_info.get_style_context().add_class("gh-telemetry")
        self.lbl_charge_info.set_xalign(1)
        self.lbl_charge_info.set_ellipsize(3)
        startup_row.pack_start(self.chk_startup, False, False, 0)
        startup_row.pack_end(self.lbl_charge_info, True, True, 0)
        root.pack_start(startup_row, False, False, 0)

        # --- 7. Footer Row ---
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        footer.set_homogeneous(True)

        btn_f_fan = Gtk.Button(label="Fan + Güç")
        btn_f_fan.get_style_context().add_class("gh-sec")
        btn_f_fan.connect("clicked", lambda *_: self._open_fans_power(0))

        btn_f_gpu = Gtk.Button(label="GPU & Ekran")
        btn_f_gpu.get_style_context().add_class("gh-sec")
        btn_f_gpu.connect("clicked", lambda *_: self._open_fans_power(3))

        btn_f_hide = Gtk.Button(label="Gizle")
        btn_f_hide.get_style_context().add_class("gh-sec")
        btn_f_hide.connect("clicked", lambda *_: self.hide())

        btn_f_quit = Gtk.Button(label="Çıkış")
        btn_f_quit.get_style_context().add_class("gh-sec")
        btn_f_quit.get_style_context().add_class("gh-quit")
        btn_f_quit.connect("clicked", lambda *_: self._quit_app())

        for b in (btn_f_fan, btn_f_gpu, btn_f_hide, btn_f_quit):
            footer.pack_start(b, True, True, 0)
        root.pack_start(footer, False, False, 0)

    def _add_section_header(self, parent: Gtk.Box, title: str, right_default: str) -> Gtk.Label:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        l_left = Gtk.Label(label=title)
        l_left.get_style_context().add_class("gh-section-hdr")
        l_left.set_xalign(0)
        l_right = Gtk.Label(label=right_default)
        l_right.get_style_context().add_class("gh-telemetry")
        l_right.set_xalign(1)
        row.pack_start(l_left, True, True, 0)
        row.pack_end(l_right, False, False, 0)
        parent.pack_start(row, False, False, 0)
        return l_right

    def _on_draw_swatch(self, _widget, cr) -> bool:
        kbd = self.cfg["kbd"]
        cr.set_source_rgb(kbd["red"] / 255.0, kbd["green"] / 255.0, kbd["blue"] / 255.0)
        cr.rectangle(0, 0, 14, 14)
        cr.fill()
        cr.set_source_rgb(0.35, 0.35, 0.35)
        cr.set_line_width(1.0)
        cr.rectangle(0.5, 0.5, 13, 13)
        cr.stroke()
        return False

    def set_tip(self, message: str) -> None:
        self._custom_tip = message
        self.lbl_charge_info.set_text(message)
        GLib.timeout_add_seconds(5, self._clear_custom_tip, message)

    def _clear_custom_tip(self, expected: str) -> bool:
        if self._custom_tip == expected:
            self._custom_tip = None
            self._refresh_all()
        return False

    def save_bool_flag(self, key: str, value: bool) -> None:
        self.cfg[key] = value
        save_config(self.cfg)
        if key == "auto_refresh_on_battery":
            _set_active_style(self.btn_auto_hz, "eco" if value else None)
        self.set_tip("Ayar kaydedildi.")

    def toggle_visibility(self) -> None:
        if self.is_visible():
            if self.bat_popover.get_visible():
                self.bat_popover.popdown()
            self.hide()
        else:
            self._refresh_all()
            self._show_positioned()

    def _on_delete_event(self, _widget, _event) -> bool:
        if self.bat_popover.get_visible():
            self.bat_popover.popdown()
        self.hide()
        return True

    def _on_key_press(self, _widget, event) -> bool:
        if event.keyval == Gdk.KEY_Escape:
            if self.bat_popover.get_visible():
                self.bat_popover.popdown()
            self.hide()
            return True
        if (event.state & Gdk.ModifierType.CONTROL_MASK) and event.keyval in (Gdk.KEY_q, Gdk.KEY_Q):
            self._quit_app()
            return True
        return False

    def _quit_app(self) -> None:
        self._quitting = True
        self._release_caffeine()
        self.app.release()
        self.app.quit()

    def _start_poll(self, include_display: bool) -> None:
        if self._poll_busy or self._quitting:
            return
        self._poll_busy = True

        def worker() -> None:
            t: Telemetry | None = None
            disp: DisplayInfo | None = None
            try:
                t = get_telemetry()
                if include_display:
                    disp = get_internal_display()
            finally:
                GLib.idle_add(self._on_poll_result, t, disp, include_display)

        threading.Thread(target=worker, daemon=True).start()

    def _on_poll_result(
        self,
        t: Telemetry | None,
        disp: DisplayInfo | None,
        include_display: bool,
    ) -> bool:
        self._poll_busy = False
        if self._quitting or t is None:
            return False
        self._handle_ac_transition(t.on_ac)
        self._handle_external_profile_change(t.profile)
        if self.is_visible() or include_display:
            self._apply_telemetry_to_ui(t, disp if disp is not None else self.last_display)
        else:
            self.last_telemetry = t
            self._update_tray_tooltip(t)
        if self._fans_dialog is not None and not self._fans_dialog._closed:
            self._fans_dialog.update_live_temps(t.cpu_temp, t.gpu_temp)
        return False

    def _on_timer_tick(self) -> bool:
        if self._quitting:
            return False
        self._start_poll(include_display=self.is_visible())
        return True

    def _refresh_all(self) -> None:
        if self.last_telemetry is None:
            # First-time bootstrap so initial AC/profile state is immediately known
            t = get_telemetry()
            disp = get_internal_display()
            self._apply_telemetry_to_ui(t, disp)
            return
        self._start_poll(include_display=True)

    def _apply_profile_extras_async(self, profile: str, show_osd: bool = False) -> None:
        """Apply saved per-profile CPU Boost, optional TDP limits, and optional custom fan curves."""
        prof_cfg = self.cfg["profile_settings"].get(profile, {})
        boost_val = bool(prof_cfg.get("cpu_boost", False))
        apply_pwr = bool(prof_cfg.get("apply_power", False))
        curves = self.cfg["fan_curves"].get(profile, {})

        def worker():
            set_cpu_boost(boost_val)
            if apply_pwr:
                set_power_limits(
                    prof_cfg["pl1_spl"],
                    prof_cfg["pl2_sppt"],
                    prof_cfg["fppt"],
                    prof_cfg["nv_dynamic_boost"],
                    prof_cfg["nv_temp_target"],
                )
            if curves.get("enabled"):
                for fan_key in ("cpu", "gpu"):
                    pts = curves.get(fan_key, [])
                    if len(pts) == 8:
                        set_fan_curve(fan_key, True, [tuple(p) for p in pts])
            if show_osd:
                b_txt = "Açık" if boost_val else "Kapalı (Serin)"
                GLib.idle_add(
                    self._send_osd,
                    f"G-Helper — {PROFILE_LABELS.get(profile, profile)}",
                    f"CPU Boost: {b_txt}" + (" · Özel Fan Eğrisi Aktif" if curves.get("enabled") else ""),
                )

        threading.Thread(target=worker, daemon=True).start()

    def _handle_external_profile_change(self, hw_profile: str) -> None:
        """Detect hardware Fn+F5 or Cinnamon power-mode changes and sync per-profile Boost/curves + OSD."""
        if self._last_hw_profile is None:
            self._last_hw_profile = hw_profile
            return
        if hw_profile == self._last_hw_profile:
            return
        self._last_hw_profile = hw_profile
        if time.monotonic() < self._ui_profile_until:
            return
        self.cfg["profile"] = hw_profile
        save_config(self.cfg)
        self._apply_profile_extras_async(hw_profile, show_osd=True)

    def _handle_ac_transition(self, on_ac: bool) -> None:
        """
        Smart AC <-> Battery automation.
        ONLY runs on an actual plug/unplug transition — manual changes (like switching to 144Hz on battery)
        always keep priority until the next physical AC/Battery state change!
        """
        if self._last_on_ac is None:
            self._last_on_ac = on_ac
            return
        if on_ac == self._last_on_ac:
            return
        self._last_on_ac = on_ac

        auto_hz = bool(self.cfg.get("auto_refresh_on_battery", True))
        target_hz = int(self.cfg.get("ac_refresh_rate", 144) if on_ac else self.cfg.get("battery_refresh_rate", 60))
        vis_tuple = self._visual_tuple()

        auto_od = bool(self.cfg.get("auto_od_on_battery", True))
        if auto_od:
            self.cfg["panel_od"] = 1 if on_ac else 0

        auto_dim = bool(self.cfg.get("auto_dim_kbd_on_battery", False))
        kbd_target: int | None = None
        if auto_dim:
            cur_br = self.last_telemetry.kbd_brightness if self.last_telemetry else self.cfg["kbd"]["brightness"]
            if not on_ac:
                target_br = int(self.cfg.get("battery_kbd_brightness", 1))
                # Never auto-turn-ON a keyboard backlight that the user deliberately turned off (0)
                if cur_br is None or cur_br > target_br:
                    if cur_br is not None and cur_br > target_br:
                        self.cfg["ac_kbd_brightness"] = cur_br
                    self.cfg["kbd"]["brightness"] = target_br
                    self._auto_dimmed_kbd = True
                    kbd_target = target_br
                else:
                    self._auto_dimmed_kbd = False
            elif self._auto_dimmed_kbd:
                target_br = int(self.cfg.get("ac_kbd_brightness", 3))
                self.cfg["kbd"]["brightness"] = target_br
                self._auto_dimmed_kbd = False
                kbd_target = target_br

        auto_silent = bool(self.cfg.get("auto_silent_on_battery", False))
        target_prof = ("balanced" if on_ac else "quiet") if auto_silent else None
        if target_prof is not None:
            self.cfg["profile"] = target_prof
            self._ui_profile_until = time.monotonic() + 4.0
            self._last_hw_profile = target_prof

        save_config(self.cfg)

        def worker() -> None:
            changes: list[str] = []
            if auto_hz:
                ok, _ = set_refresh_rate(target_hz, restore_visual=vis_tuple)
                if ok:
                    changes.append(f"{target_hz}Hz")
            if auto_od:
                ok, _ = set_panel_od(on_ac)
                if ok:
                    changes.append(f"OD {'Açık' if on_ac else 'Kapalı'}")
            if kbd_target is not None:
                ok, _ = set_kbd_brightness(kbd_target)
                if ok:
                    changes.append(f"Klavye {kbd_target}/3")
            if target_prof is not None:
                ok, _ = set_profile(target_prof)
                if ok:
                    self._apply_profile_extras_async(target_prof, show_osd=False)
                    changes.append(PROFILE_LABELS[target_prof].split(" ")[0])

            def finish() -> bool:
                if changes and not self._quitting:
                    src_lbl = "Prize Takıldı" if on_ac else "Pil Moduna Geçildi"
                    summary = " · ".join(changes)
                    self.set_tip(f"{src_lbl} → {summary}")
                    self._send_osd(f"G-Helper — {src_lbl}", summary)
                self._refresh_all()
                return False

            GLib.idle_add(finish)

        threading.Thread(target=worker, daemon=True).start()

    def _update_tray_tooltip(self, t: Telemetry) -> None:
        c = f"{t.cpu_temp:.0f}°C" if t.cpu_temp is not None else "--"
        if t.cpu_power_w is not None:
            c += f" ({t.cpu_power_w:.1f}W)"
        g = f"{t.gpu_temp:.0f}°C" if t.gpu_temp is not None else "Uyku"
        if t.gpu_power_w is not None:
            g += f" ({t.gpu_power_w:.1f}W)"
        b = f"%{t.battery_pct}" if t.battery_pct is not None else "--"
        f_rpm = f"{t.cpu_fan_rpm or 0}/{t.gpu_fan_rpm or 0} RPM"
        caf = " | Uyanık Tut" if self.caffeine_active else ""
        self.tray.set_tooltip(f"G-Helper Linux | CPU {c} | GPU {g} | Fan {f_rpm} | Pil {b}{caf}")

    def _apply_telemetry_to_ui(self, t: Telemetry, disp: DisplayInfo | None) -> None:
        self._updating_ui = True
        self.last_telemetry = t
        self.last_display = disp

        short_model = t.model_name.split("_")[0]
        self.set_title(f"{APP_NAME} — {short_model}")
        self._update_tray_tooltip(t)

        # CPU header telemetry
        c_temp = f"{t.cpu_temp:.0f}°C" if t.cpu_temp is not None else "--°C"
        c_pwr = (
            f" · {t.cpu_power_w:.1f}W"
            if (t.cpu_power_w is not None and t.cpu_power_w < 10.0)
            else (f" · {t.cpu_power_w:.0f}W" if t.cpu_power_w is not None else "")
        )
        c_rpm = f"{t.cpu_fan_rpm} RPM" if t.cpu_fan_rpm is not None else "-- RPM"
        self.lbl_cpu_tel.set_text(f"CPU: {c_temp}{c_pwr} · Fan: {c_rpm}")

        # GPU header telemetry
        if t.gpu_temp is not None:
            g_part = f"GPU: {t.gpu_temp:.0f}°C"
            if t.gpu_power_w is not None:
                g_w = f"{t.gpu_power_w:.1f}W" if t.gpu_power_w < 10.0 else f"{t.gpu_power_w:.0f}W"
                g_part += f" · {g_w}"
        else:
            g_part = "GPU: Uyku (0W)"
        g_rpm = f"{t.gpu_fan_rpm} RPM" if t.gpu_fan_rpm is not None else "-- RPM"
        self.lbl_gpu_tel.set_text(f"{g_part} · Fan: {g_rpm}")

        for key, btn in self.btn_prof.items():
            state = {"quiet": "eco", "balanced": "standard", "performance": "turbo"}[key]
            _set_active_style(btn, state if t.profile == key else None)

        cur_curve = self.cfg["fan_curves"].get(t.profile, {})
        cur_p_cfg = self.cfg["profile_settings"].get(t.profile, {})
        _set_active_style(
            self.btn_fans_power,
            "custom" if (cur_curve.get("enabled") or cur_p_cfg.get("apply_power")) else None,
        )

        # GPU mode buttons + tip
        if t.dgpu_disable == 1:
            active_gpu = "eco"
            tip = "Eco Modu: Sadece dahili AMD 680M aktif (RTX 4060 kapalı)."
        elif t.gpu_mux_mode == 0:
            active_gpu = "ultimate"
            tip = "Ultimate MUX: Ekran doğrudan RTX 4060'a bağlı (Eco için önce Standard + Yeniden Başlat)."
        else:
            active_gpu = "standard"
            tip = "Standard (Hibrit): Masaüstü AMD 680M, oyunlar RTX 4060."

        for key, btn in self.btn_gpu.items():
            state = {"eco": "eco", "standard": "standard", "ultimate": "turbo"}[key]
            _set_active_style(btn, state if active_gpu == key else None)
        self.btn_gpu["eco"].set_sensitive(t.gpu_mux_mode != 0)
        self.lbl_gpu_tip.set_text(tip)

        # Screen header & buttons
        vis_k = self.cfg.get("visual", {}).get("color_temp_k", 6500)
        k_tag = f" · {vis_k}K" if vis_k < 6500 else ""
        if disp:
            max_hz = max(disp.available_rates) if disp.available_rates else 144.0
            min_hz = min(disp.available_rates) if disp.available_rates else 60.0
            self.lbl_screen_tel.set_text(f"{disp.resolution} · {int(round(disp.current_rate))}Hz{k_tag}")
            self.btn_hz_60.set_label(f"{int(round(min_hz))}Hz")
            self.btn_hz_144.set_label(f"{int(round(max_hz))}Hz")
            _set_active_style(self.btn_hz_60, "standard" if abs(disp.current_rate - min_hz) < 5 else None)
            _set_active_style(self.btn_hz_144, "turbo" if abs(disp.current_rate - max_hz) < 5 else None)
        _set_active_style(self.btn_auto_hz, "eco" if self.cfg.get("auto_refresh_on_battery") else None)
        _set_active_style(self.btn_od, "standard" if t.panel_od == 1 else None)

        br_map = {0: "Kapalı", 1: "%33", 2: "%66", 3: "%100"}
        self.lbl_kbd_tel.set_text(f"Parlaklık: {br_map.get(t.kbd_brightness, '--')}")

        if t.battery_limit is not None and not self._dragging_bat:
            self.lbl_bat_hdr_left.set_text(f"Batarya Şarj Sınırı: %{t.battery_limit}")
            self.scale_bat.set_value(t.battery_limit)

        b_pct = f"%{t.battery_pct}" if t.battery_pct is not None else "--"
        b_src = "Prizde" if t.on_ac else "Pilde"
        if t.battery_power_w is not None and t.battery_power_w > 0.2:
            sign = "+" if t.battery_status == "Charging" else "-"
            b_w = f" · {sign}{t.battery_power_w:.1f}W"
        elif t.battery_status == "Not charging" and t.on_ac:
            b_w = " · Sınırda"
        else:
            b_w = ""
        self.lbl_bat_tel.set_text(f"{b_pct} ({b_src}{b_w})")
        self._update_battery_health_tooltip(t)

        if not self._custom_tip:
            status_tr = {
                "Charging": "Şarj oluyor",
                "Discharging": "Pilde çalışıyor",
                "Not charging": "Sınırda tutuyor",
                "Full": "Dolu",
            }.get(t.battery_status, t.battery_status)
            caf_prefix = "Uyanık Tut · " if self.caffeine_active else ""
            self.lbl_charge_info.set_text(f"{caf_prefix}{status_tr} · v{__version__}")

        self._updating_ui = False

    def _update_battery_health_tooltip(self, t: Telemetry) -> None:
        lines: list[str] = []
        if t.battery_health_pct is not None:
            hp = t.battery_health_pct
            if hp >= 80.0:
                grade, color = "İyi", "#06B48A"
            elif hp >= 65.0:
                grade, color = "Orta", "#FF8000"
            else:
                grade, color = "Düşük", "#FF2020"
            lines.append(
                f"<b>Batarya Sağlığı: <span foreground='{color}'>%{hp:.1f}</span> ({grade})</b>"
            )
            wear = max(0.0, 100.0 - hp)
            lines.append(f"Yıpranma: %{wear:.1f}")
        else:
            lines.append("<b>Batarya Sağlığı:</b> Okunamadı")

        if t.battery_full_wh is not None and t.battery_design_wh is not None:
            mah_cur = f" ({t.battery_full_mah} mAh)" if t.battery_full_mah else ""
            mah_des = f" ({t.battery_design_mah} mAh)" if t.battery_design_mah else ""
            lines.append(f"Mevcut Kapasite: {t.battery_full_wh:.1f} Wh{mah_cur}")
            lines.append(f"Fabrika Kapasitesi: {t.battery_design_wh:.1f} Wh{mah_des}")
        elif t.battery_full_mah and t.battery_design_mah:
            lines.append(f"Kapasite: {t.battery_full_mah} / {t.battery_design_mah} mAh")

        extra: list[str] = []
        if t.battery_voltage_v is not None:
            extra.append(f"Voltaj: {t.battery_voltage_v:.2f} V")
        if t.battery_tech:
            extra.append(t.battery_tech)
        if t.battery_cycle_count and t.battery_cycle_count > 0:
            extra.append(f"Döngü: {t.battery_cycle_count}")
        if extra:
            lines.append(" · ".join(extra))

        if t.battery_limit is not None:
            lines.append(f"Aktif Şarj Sınırı: %{t.battery_limit}")

        self.lbl_bat_health_pop.set_markup("\n".join(lines))

    def _on_bat_hover_enter(self, _widget, _event) -> bool:
        if self._bat_pop_hide_id is not None:
            GLib.source_remove(self._bat_pop_hide_id)
            self._bat_pop_hide_id = None
        if not self.bat_popover.get_visible():
            self.bat_popover.popup()
        return False

    def _on_bat_hover_leave(self, _widget, event) -> bool:
        if event.detail == Gdk.NotifyType.INFERIOR:
            return False
        if self._bat_pop_hide_id is not None:
            GLib.source_remove(self._bat_pop_hide_id)
        self._bat_pop_hide_id = GLib.timeout_add(140, self._hide_bat_popover)
        return False

    def _hide_bat_popover(self) -> bool:
        self._bat_pop_hide_id = None
        self.bat_popover.popdown()
        return False

    def _on_bat_clicked(self, _btn) -> None:
        if self.bat_popover.get_visible():
            self.bat_popover.popdown()
        else:
            self.bat_popover.popup()

    # --- Actions ---
    def _trigger_profile(self, profile: str, osd: bool = True) -> None:
        self.cfg["profile"] = profile
        save_config(self.cfg)
        self._ui_profile_until = time.monotonic() + 3.0
        self._last_hw_profile = profile
        self.set_tip(f"Profil değiştiriliyor: {PROFILE_LABELS.get(profile, profile)}...")

        def worker():
            ok, msg = set_profile(profile)
            if ok:
                self._apply_profile_extras_async(profile, show_osd=osd)
            GLib.idle_add(self._after_action, ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _trigger_gpu_mode(self, mode: str) -> None:
        if mode == "eco" and self.last_telemetry and self.last_telemetry.gpu_mux_mode == 0:
            self.set_tip("Önce Standard moda geçip yeniden başlatın.")
            return
        self.set_tip(f"GPU modu uygulanıyor ({mode})...")

        def worker():
            ok, msg = set_gpu_mode(mode)

            def done():
                self._after_action(ok, msg)
                if ok:
                    self._reboot_pending = True
                    self.reboot_banner.set_visible(True)

            GLib.idle_add(done)

        threading.Thread(target=worker, daemon=True).start()

    def _trigger_refresh_rate(self, target_hz: int, manual: bool = False) -> None:
        vis_tuple = self._visual_tuple()

        def worker() -> None:
            ok, msg = set_refresh_rate(target_hz, restore_visual=vis_tuple)

            def done() -> bool:
                if ok and manual:
                    self.set_tip(f"{msg} (Manuel seçim korunur)")
                else:
                    self.set_tip(msg)
                self._refresh_all()
                return False

            GLib.idle_add(done)

        threading.Thread(target=worker, daemon=True).start()

    def _on_toggle_auto_hz(self, _btn) -> None:
        new_val = not self.cfg.get("auto_refresh_on_battery", True)
        self.cfg["auto_refresh_on_battery"] = new_val
        save_config(self.cfg)
        _set_active_style(self.btn_auto_hz, "eco" if new_val else None)
        self.set_tip(f"Oto 60Hz/144Hz (manuel öncelikli): {'Açık' if new_val else 'Kapalı'}")
        self._refresh_all()

    def _trigger_cpu_boost(self, enabled: bool, profile_override: str | None = None) -> None:
        cur_prof = (
            profile_override
            or (self.last_telemetry.profile if self.last_telemetry else self.cfg.get("profile", "balanced"))
        )
        self.cfg["cpu_boost"] = enabled
        self.cfg["profile_settings"].setdefault(
            cur_prof, dict(self.cfg["profile_settings"]["balanced"])
        )["cpu_boost"] = enabled
        save_config(self.cfg)

        def worker():
            ok, msg = set_cpu_boost(enabled)
            GLib.idle_add(self._after_action, ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_toggle_od(self, _btn) -> None:
        cur = self.last_telemetry.panel_od if self.last_telemetry else 1
        new_val = not bool(cur)
        self.cfg["panel_od"] = 1 if new_val else 0
        save_config(self.cfg)

        def worker():
            ok, msg = set_panel_od(new_val)
            GLib.idle_add(self._after_action, ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _trigger_kbd_brightness(self, level: int, manual: bool = False) -> None:
        self.cfg["kbd"]["brightness"] = level
        if manual and self.last_telemetry and self.last_telemetry.on_ac:
            self.cfg["ac_kbd_brightness"] = level
        save_config(self.cfg)

        def worker():
            ok, msg = set_kbd_brightness(level)
            GLib.idle_add(self._after_action, ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_pick_color_dialog(self, _btn) -> None:
        dialog = Gtk.ColorChooserDialog(title="Klavye RGB Rengi Seç (Canlı Önizleme)", transient_for=self)
        kbd = self.cfg["kbd"]
        orig_rgb = (kbd["red"], kbd["green"], kbd["blue"])
        mode = int(self.cmb_rgb_mode.get_active_id() or kbd["mode"])
        speed = int(kbd["speed"])

        dialog.set_rgba(Gdk.RGBA(orig_rgb[0] / 255.0, orig_rgb[1] / 255.0, orig_rgb[2] / 255.0, 1.0))

        preview_lock = threading.Lock()
        preview_state: dict[str, object] = {
            "timer_id": None,
            "last_sent": orig_rgb,
            "pending": None,
            "busy": False,
            "cancelled": False,
        }

        def send_preview_loop() -> None:
            while True:
                with preview_lock:
                    if preview_state["cancelled"]:
                        preview_state["pending"] = None
                        preview_state["busy"] = False
                        return
                    rgb = preview_state["pending"]
                    preview_state["pending"] = None
                    if rgb is None:
                        preview_state["busy"] = False
                        return
                r, g, b = rgb
                set_kbd_rgb(mode, r, g, b, speed, save=False)
                with preview_lock:
                    preview_state["last_sent"] = rgb

        def flush_preview() -> bool:
            preview_state["timer_id"] = None
            rgba = dialog.get_rgba()
            rgb = (int(round(rgba.red * 255)), int(round(rgba.green * 255)), int(round(rgba.blue * 255)))
            with preview_lock:
                if preview_state["cancelled"]:
                    return False
                if rgb == preview_state["last_sent"] and preview_state["pending"] is None:
                    return False
                kbd["red"], kbd["green"], kbd["blue"] = rgb
                self.color_swatch.queue_draw()
                preview_state["pending"] = rgb
                should_start = not preview_state["busy"]
                if should_start:
                    preview_state["busy"] = True
            if should_start:
                threading.Thread(target=send_preview_loop, daemon=True).start()
            return False

        def on_rgba_changed(_dlg, _pspec) -> None:
            tid = preview_state["timer_id"]
            if tid is not None:
                GLib.source_remove(tid)
            preview_state["timer_id"] = GLib.timeout_add(50, flush_preview)

        dialog.connect("notify::rgba", on_rgba_changed)

        resp = dialog.run()
        tid = preview_state["timer_id"]
        if tid is not None:
            GLib.source_remove(tid)
            preview_state["timer_id"] = None
        with preview_lock:
            preview_state["cancelled"] = True
            preview_state["pending"] = None
            needs_revert = preview_state["last_sent"] != orig_rgb

        if resp == Gtk.ResponseType.OK:
            rgba = dialog.get_rgba()
            final_rgb = (int(round(rgba.red * 255)), int(round(rgba.green * 255)), int(round(rgba.blue * 255)))
            self.set_kbd_color_rgb(final_rgb)
        else:
            kbd["red"], kbd["green"], kbd["blue"] = orig_rgb
            self.color_swatch.queue_draw()
            if needs_revert:
                threading.Thread(
                    target=lambda: set_kbd_rgb(mode, orig_rgb[0], orig_rgb[1], orig_rgb[2], speed, save=False),
                    daemon=True,
                ).start()
        dialog.destroy()

    def set_kbd_color_rgb(self, rgb: tuple[int, int, int]) -> None:
        r, g, b = rgb
        self.cfg["kbd"].update({"red": r, "green": g, "blue": b})
        save_config(self.cfg)
        self.color_swatch.queue_draw()
        self._apply_kbd_rgb()

    def _apply_kbd_rgb(self) -> None:
        if self._updating_ui:
            return
        mode = int(self.cmb_rgb_mode.get_active_id() or 0)
        kbd = self.cfg["kbd"]
        kbd["mode"] = mode
        save_config(self.cfg)

        def worker():
            ok, msg = set_kbd_rgb(mode, kbd["red"], kbd["green"], kbd["blue"], kbd["speed"], save=True)
            GLib.idle_add(self._after_action, ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_bat_slider_pressed(self, _scale: Gtk.Scale, _event) -> bool:
        self._dragging_bat = True
        return False

    def _on_bat_slider_moved(self, scale: Gtk.Scale) -> None:
        if not self._updating_ui:
            self.lbl_bat_hdr_left.set_text(f"Batarya Şarj Sınırı: %{int(scale.get_value())}")

    def _on_bat_slider_released(self, scale: Gtk.Scale, _event) -> bool:
        self._dragging_bat = False
        self._trigger_battery_limit(int(scale.get_value()))
        return False

    def _trigger_battery_limit(self, limit: int) -> None:
        limit = max(40, min(100, int(limit)))
        self.cfg["battery_limit"] = limit
        save_config(self.cfg)

        def worker():
            ok, msg = set_battery_limit(limit)
            GLib.idle_add(self._after_action, ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_toggle_startup(self, chk: Gtk.CheckButton) -> None:
        if chk.get_active():
            AUTOSTART_FILE.parent.mkdir(parents=True, exist_ok=True)
            AUTOSTART_FILE.write_text(
                f"[Desktop Entry]\n"
                f"Type=Application\n"
                f"Name=G-Helper Linux\n"
                f"Comment=ASUS TUF/ROG Kontrol Merkezi (Sistem Çekmecesi)\n"
                f"Exec={PROJECT_DIR}/ghelper-linux --minimized\n"
                f"Icon={ICON_PATH}\n"
                f"Terminal=false\n"
                f"X-GNOME-Autostart-enabled=true\n",
                encoding="utf-8",
            )
            os.chmod(AUTOSTART_FILE, 0o755)
            self.set_tip("Başlangıçta otomatik başlatma açıldı.")
        else:
            if AUTOSTART_FILE.exists():
                AUTOSTART_FILE.unlink()
            self.set_tip("Başlangıçta otomatik başlatma kapatıldı.")

    def _on_reboot_clicked(self, _btn) -> None:
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text="Bilgisayarı şimdi yeniden başlatmak istiyor musunuz?",
        )
        dialog.format_secondary_text("Açık çalışmalarınızı kaydettiğinizden emin olun.")
        resp = dialog.run()
        dialog.destroy()
        if resp == Gtk.ResponseType.YES:
            request_reboot()

    def _after_action(self, ok: bool, msg: str) -> None:
        self.set_tip(msg if ok else f"Hata: {msg}")
        self._refresh_all()


class GHelperApplication(Gtk.Application):
    """Single-instance GTK Application; supports --minimized and --toggle over D-Bus."""

    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self.win: GHelperWindow | None = None

    def do_command_line(self, command_line: Gio.ApplicationCommandLine) -> int:
        argv = command_line.get_arguments()[1:]
        minimized = "--minimized" in argv
        toggle = "--toggle" in argv

        settings = Gtk.Settings.get_default()
        if settings is not None:
            settings.set_property("gtk-application-prefer-dark-theme", True)

        if self.win is None:
            self.hold()
            self.win = GHelperWindow(self, start_minimized=minimized)
        elif toggle:
            self.win.toggle_visibility()
        elif not minimized:
            self.win._refresh_all()
            self.win._show_positioned()
        return 0

    def do_activate(self) -> None:
        settings = Gtk.Settings.get_default()
        if settings is not None:
            settings.set_property("gtk-application-prefer-dark-theme", True)
        if self.win is None:
            self.hold()
            self.win = GHelperWindow(self, start_minimized=False)
        else:
            self.win._refresh_all()
            self.win._show_positioned()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="G-Helper Linux — ASUS TUF/ROG Kontrol Merkezi")
    parser.add_argument("--minimized", action="store_true", help="Sistem çekmecesinde gizli başlat")
    parser.add_argument("--toggle", action="store_true", help="Pencereyi aç / gizle (kısayol tuşu için)")
    args = parser.parse_args(argv)

    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app = GHelperApplication()
    pass_args = ["ghelper-linux"]
    if args.minimized:
        pass_args.append("--minimized")
    if args.toggle:
        pass_args.append("--toggle")
    return app.run(pass_args)


if __name__ == "__main__":
    sys.exit(main())
