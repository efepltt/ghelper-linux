"""Interactive 8-point Cairo fan curve editor styled after Windows G-Helper."""

from __future__ import annotations

import math
from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402


class FanCurveWidget(Gtk.DrawingArea):
    """Draggable 8-point (temp °C, fan %) curve editor using G-Helper chart colors."""

    TEMP_MIN = 30
    TEMP_MAX = 105
    PCT_MIN = 0
    PCT_MAX = 100

    PAD_LEFT = 42
    PAD_RIGHT = 16
    PAD_TOP = 18
    PAD_BOTTOM = 26

    def __init__(
        self,
        title: str,
        accent_rgb: tuple[float, float, float] = (0.227, 0.682, 0.937),  # #3AAEEF
        on_change: Callable[[list[tuple[int, int]]], None] | None = None,
    ) -> None:
        super().__init__()
        self.title = title
        self.accent_rgb = accent_rgb
        self.on_change = on_change
        self.points: list[tuple[int, int]] = [
            (40, 10),
            (50, 20),
            (60, 35),
            (68, 48),
            (74, 60),
            (80, 75),
            (86, 90),
            (92, 100),
        ]
        self.current_temp: float | None = None
        self.drag_index: int | None = None
        self.hover_index: int | None = None

        self.set_size_request(420, 185)
        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.LEAVE_NOTIFY_MASK
        )
        self.connect("draw", self._on_draw)
        self.connect("button-press-event", self._on_press)
        self.connect("button-release-event", self._on_release)
        self.connect("motion-notify-event", self._on_motion)
        self.connect("leave-notify-event", self._on_leave)

    def set_points(self, points: list[tuple[int, int]]) -> None:
        if len(points) == 8:
            self.points = [
                (
                    max(self.TEMP_MIN, min(self.TEMP_MAX, int(t))),
                    max(self.PCT_MIN, min(self.PCT_MAX, int(p))),
                )
                for t, p in points
            ]
            self.queue_draw()

    def get_points(self) -> list[tuple[int, int]]:
        return list(self.points)

    def set_current_temp(self, temp: float | None) -> None:
        self.current_temp = temp
        self.queue_draw()

    def _plot_rect(self) -> tuple[float, float, float, float]:
        alloc = self.get_allocation()
        x = float(self.PAD_LEFT)
        y = float(self.PAD_TOP)
        w = max(50.0, alloc.width - self.PAD_LEFT - self.PAD_RIGHT)
        h = max(50.0, alloc.height - self.PAD_TOP - self.PAD_BOTTOM)
        return x, y, w, h

    def _data_to_px(self, temp: float, pct: float) -> tuple[float, float]:
        x, y, w, h = self._plot_rect()
        nx = (temp - self.TEMP_MIN) / (self.TEMP_MAX - self.TEMP_MIN)
        ny = (pct - self.PCT_MIN) / (self.PCT_MAX - self.PCT_MIN)
        return x + nx * w, y + (1.0 - ny) * h

    def _px_to_data(self, px: float, py: float) -> tuple[int, int]:
        x, y, w, h = self._plot_rect()
        nx = max(0.0, min(1.0, (px - x) / w))
        ny = max(0.0, min(1.0, 1.0 - (py - y) / h))
        temp = round(self.TEMP_MIN + nx * (self.TEMP_MAX - self.TEMP_MIN))
        pct = round(self.PCT_MIN + ny * (self.PCT_MAX - self.PCT_MIN))
        return int(temp), int(pct)

    def _hit_test(self, px: float, py: float) -> int | None:
        best_idx = None
        best_dist = 14.0
        for idx, (t, p) in enumerate(self.points):
            cx, cy = self._data_to_px(t, p)
            dist = math.hypot(px - cx, py - cy)
            if dist < best_dist:
                best_dist = dist
                best_idx = idx
        return best_idx

    def _on_press(self, _widget, event) -> bool:
        if event.button == 1:
            self.drag_index = self._hit_test(event.x, event.y)
            self.queue_draw()
        return True

    def _on_release(self, _widget, _event) -> bool:
        if self.drag_index is not None:
            self.drag_index = None
            self.queue_draw()
            if self.on_change:
                self.on_change(self.get_points())
        return True

    def _on_leave(self, _widget, _event) -> bool:
        if self.drag_index is None and self.hover_index is not None:
            self.hover_index = None
            self.queue_draw()
        return True

    def _on_motion(self, _widget, event) -> bool:
        if self.drag_index is not None:
            idx = self.drag_index
            temp, pct = self._px_to_data(event.x, event.y)
            min_t = self.points[idx - 1][0] if idx > 0 else self.TEMP_MIN
            max_t = self.points[idx + 1][0] if idx < len(self.points) - 1 else self.TEMP_MAX
            min_p = self.points[idx - 1][1] if idx > 0 else self.PCT_MIN
            max_p = self.points[idx + 1][1] if idx < len(self.points) - 1 else self.PCT_MAX
            temp = max(min_t, min(max_t, temp))
            pct = max(min_p, min(max_p, pct))
            self.points[idx] = (temp, pct)
            self.queue_draw()
        else:
            hit = self._hit_test(event.x, event.y)
            if hit != self.hover_index:
                self.hover_index = hit
                self.queue_draw()
        return True

    def _on_draw(self, _widget, cr) -> bool:
        alloc = self.get_allocation()
        x, y, w, h = self._plot_rect()
        r, g, b = self.accent_rgb

        # Official G-Helper chart colors: formBack (#1C1C1C), chartMain (#232323), chartGrid (#464646)
        cr.set_source_rgb(28 / 255.0, 28 / 255.0, 28 / 255.0)
        cr.rectangle(0, 0, alloc.width, alloc.height)
        cr.fill()

        cr.set_source_rgb(35 / 255.0, 35 / 255.0, 35 / 255.0)
        cr.rectangle(x, y, w, h)
        cr.fill()

        cr.set_line_width(1.0)
        cr.select_font_face("Sans", 0, 0)
        cr.set_font_size(9.5)

        for pct in range(0, 101, 25):
            _, py = self._data_to_px(self.TEMP_MIN, pct)
            cr.set_source_rgb(70 / 255.0, 70 / 255.0, 70 / 255.0)
            cr.move_to(x, py)
            cr.line_to(x + w, py)
            cr.stroke()
            cr.set_source_rgb(168 / 255.0, 168 / 255.0, 168 / 255.0)
            cr.move_to(6, py + 3)
            cr.show_text(f"{pct}%")

        for temp in range(30, 101, 10):
            px, _ = self._data_to_px(temp, 0)
            cr.set_source_rgb(70 / 255.0, 70 / 255.0, 70 / 255.0)
            cr.move_to(px, y)
            cr.line_to(px, y + h)
            cr.stroke()
            cr.set_source_rgb(168 / 255.0, 168 / 255.0, 168 / 255.0)
            cr.move_to(px - 10, y + h + 15)
            cr.show_text(f"{temp}°")

        # Live temperature vertical line
        if self.current_temp is not None and self.TEMP_MIN <= self.current_temp <= self.TEMP_MAX:
            tx, _ = self._data_to_px(self.current_temp, 0)
            cr.set_dash([4.0, 3.0])
            cr.set_source_rgba(1.0, 32 / 255.0, 32 / 255.0, 0.85)
            cr.set_line_width(1.5)
            cr.move_to(tx, y)
            cr.line_to(tx, y + h)
            cr.stroke()
            cr.set_dash([])

        if not self.points:
            return False

        coords = [self._data_to_px(t, p) for t, p in self.points]
        cr.move_to(coords[0][0], y + h)
        for cx, cy in coords:
            cr.line_to(cx, cy)
        cr.line_to(coords[-1][0], y + h)
        cr.close_path()
        cr.set_source_rgba(r, g, b, 0.14)
        cr.fill()

        cr.set_source_rgba(r, g, b, 0.95)
        cr.set_line_width(2.0)
        cr.move_to(*coords[0])
        for cx, cy in coords[1:]:
            cr.line_to(cx, cy)
        cr.stroke()

        active_idx = self.drag_index if self.drag_index is not None else self.hover_index
        for idx, (cx, cy) in enumerate(coords):
            radius = 5.8 if idx == active_idx else 4.0
            cr.set_source_rgb(35 / 255.0, 35 / 255.0, 35 / 255.0)
            cr.arc(cx, cy, radius + 1.5, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgba(r, g, b, 1.0)
            cr.arc(cx, cy, radius, 0, 2 * math.pi)
            cr.fill()

        if active_idx is not None:
            t, p = self.points[active_idx]
            label = f"{self.title} · Nokta {active_idx + 1}: {t}°C → %{p}"
        else:
            label = f"{self.title} (Sürükleyerek düzenleyin)"
        cr.set_source_rgb(240 / 255.0, 240 / 255.0, 240 / 255.0)
        cr.set_font_size(10.0)
        cr.move_to(x + 8, y + 14)
        cr.show_text(label)

        cr.set_source_rgb(70 / 255.0, 70 / 255.0, 70 / 255.0)
        cr.set_line_width(1.0)
        cr.rectangle(x, y, w, h)
        cr.stroke()
        return False
