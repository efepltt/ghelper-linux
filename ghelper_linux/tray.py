"""Native Linux Mint Cinnamon tray icon via XApp.StatusIcon with Ayatana fallback."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402


class TrayController:
    """Manages the system tray icon and right-click quick action menu."""

    def __init__(
        self,
        icon_path: Path,
        on_toggle_window: Callable[[], None],
        on_select_profile: Callable[[str], None],
        on_select_battery_limit: Callable[[int], None],
        on_select_refresh: Callable[[int], None],
        on_quit: Callable[[], None],
        on_select_cpu_boost: Callable[[bool], None] | None = None,
        on_select_night_light: Callable[[int], None] | None = None,
        on_toggle_caffeine: Callable[[], None] | None = None,
        on_open_gpu_apps: Callable[[], None] | None = None,
    ) -> None:
        self.icon_path = str(icon_path)
        self.on_toggle_window = on_toggle_window
        self.on_select_profile = on_select_profile
        self.on_select_battery_limit = on_select_battery_limit
        self.on_select_refresh = on_select_refresh
        self.on_select_cpu_boost = on_select_cpu_boost
        self.on_select_night_light = on_select_night_light
        self.on_toggle_caffeine = on_toggle_caffeine
        self.on_open_gpu_apps = on_open_gpu_apps
        self.on_quit = on_quit

        self._caffeine_item: Gtk.MenuItem | None = None
        self._menu = self._build_menu()
        self._xapp_icon = None
        self._ayatana = None
        self._init_tray()

    def _build_menu(self) -> Gtk.Menu:
        menu = Gtk.Menu()

        item_show = Gtk.MenuItem(label="G-Helper Penceresini Aç / Gizle")
        item_show.connect("activate", lambda *_: self.on_toggle_window())
        menu.append(item_show)
        menu.append(Gtk.SeparatorMenuItem())

        # Quick profile switch
        for label, key in (("Sessiz (Silent)", "quiet"), ("Dengeli (Balanced)", "balanced"), ("Turbo", "performance")):
            item = Gtk.MenuItem(label=f"Profil: {label}")
            item.connect("activate", lambda _w, k=key: self.on_select_profile(k))
            menu.append(item)

        menu.append(Gtk.SeparatorMenuItem())

        # Quick CPU Boost
        if self.on_select_cpu_boost is not None:
            boost_item = Gtk.MenuItem(label="CPU Boost (Aktif Profil)")
            boost_sub = Gtk.Menu()
            b_off = Gtk.MenuItem(label="Kapalı (Serin)")
            b_off.connect("activate", lambda *_: self.on_select_cpu_boost(False))
            b_on = Gtk.MenuItem(label="Açık (Maksimum Hız)")
            b_on.connect("activate", lambda *_: self.on_select_cpu_boost(True))
            boost_sub.append(b_off)
            boost_sub.append(b_on)
            boost_item.set_submenu(boost_sub)
            menu.append(boost_item)

        # Quick battery limit
        bat_item = Gtk.MenuItem(label="Batarya Şarj Sınırı")
        bat_sub = Gtk.Menu()
        for pct in (60, 80, 100):
            sub_it = Gtk.MenuItem(label=f"%{pct}")
            sub_it.connect("activate", lambda _w, v=pct: self.on_select_battery_limit(v))
            bat_sub.append(sub_it)
        bat_item.set_submenu(bat_sub)
        menu.append(bat_item)

        # Quick screen controls
        scr_item = Gtk.MenuItem(label="Ekran (Hz & Gece Işığı)")
        scr_sub = Gtk.Menu()
        for hz in (60, 144):
            sub_it = Gtk.MenuItem(label=f"{hz} Hz")
            sub_it.connect("activate", lambda _w, v=hz: self.on_select_refresh(v))
            scr_sub.append(sub_it)
        if self.on_select_night_light is not None:
            scr_sub.append(Gtk.SeparatorMenuItem())
            for lbl, k in (("Normal (6500K)", 6500), ("Gece Işığı (4500K)", 4500), ("Sıcak Okuma (3500K)", 3500)):
                sub_it = Gtk.MenuItem(label=lbl)
                sub_it.connect("activate", lambda _w, val=k: self.on_select_night_light(val))
                scr_sub.append(sub_it)
        scr_item.set_submenu(scr_sub)
        menu.append(scr_item)

        # Caffeine & GPU Apps
        if self.on_toggle_caffeine is not None:
            self._caffeine_item = Gtk.MenuItem(label="Uyanık Tut: Kapalı")
            self._caffeine_item.connect("activate", lambda *_: self.on_toggle_caffeine())
            menu.append(self._caffeine_item)

        if self.on_open_gpu_apps is not None:
            gpu_apps_item = Gtk.MenuItem(label="NVIDIA GPU Uygulamaları...")
            gpu_apps_item.connect("activate", lambda *_: self.on_open_gpu_apps())
            menu.append(gpu_apps_item)

        menu.append(Gtk.SeparatorMenuItem())

        item_quit = Gtk.MenuItem(label="Çıkış")
        item_quit.connect("activate", lambda *_: self.on_quit())
        menu.append(item_quit)

        menu.show_all()
        return menu

    def set_caffeine_label(self, active: bool) -> None:
        if self._caffeine_item is not None:
            self._caffeine_item.set_label(f"Uyanık Tut: {'Açık' if active else 'Kapalı'}")

    def _init_tray(self) -> None:
        try:
            gi.require_version("XApp", "1.0")
            from gi.repository import XApp

            icon = XApp.StatusIcon()
            icon.set_name("ghelper-linux")
            icon.set_icon_name(self.icon_path)
            icon.set_tooltip_text("G-Helper Linux — ASUS Kontrol Merkezi")
            icon.set_secondary_menu(self._menu)
            icon.connect("activate", lambda *_: self.on_toggle_window())
            self._xapp_icon = icon
            return
        except Exception:
            pass

        try:
            gi.require_version("AyatanaAppIndicator3", "0.1")
            from gi.repository import AyatanaAppIndicator3

            ind = AyatanaAppIndicator3.Indicator.new(
                "ghelper-linux",
                self.icon_path,
                AyatanaAppIndicator3.IndicatorCategory.HARDWARE,
            )
            ind.set_status(AyatanaAppIndicator3.IndicatorStatus.ACTIVE)
            ind.set_menu(self._menu)
            self._ayatana = ind
        except Exception:
            pass

    def set_tooltip(self, text: str) -> None:
        if self._xapp_icon is not None:
            try:
                self._xapp_icon.set_tooltip_text(text)
            except Exception:
                pass
