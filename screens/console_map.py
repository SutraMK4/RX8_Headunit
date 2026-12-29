"""
screens/console_map.py
----------------------
Layout v3 map screen. All behaviour (finding, starting and stopping Organic
Maps, the gpsd poller) comes from screens/navigation_screen.py; this file
only draws it. Controls that never did anything (search, RECALC, NORTH)
are left out until they have a function.
"""

import subprocess

from PyQt5.QtCore import Qt

from screens.console_widgets import (AMBER, BLACK, GREEN, GREY, WHITE, Button, ConsolePage,
                                     design_painter, fill, frame, header, text)
from screens.navigation_screen import MapPlaceholder, NavigationScreen

FLATPAK_ID = "app.organicmaps.desktop"

class MapPanel(MapPlaceholder):
    """The Organic Maps control with its three states drawn console style."""

    def __init__(self):
        self.mode = "launch"
        self.design = (518, 452)
        self.button = None
        super().__init__()
        self.button = Button("START MAP", GREEN, solid=True, px=48)
        self.button.setParent(self)
        self.button.triggered.connect(self._press)
        self._set("launch")

    def _set(self, mode):
        self.mode = mode
        if self.button is not None:
            label, colour = {"launch": ("START MAP", GREEN),
                             "active": ("CLOSE MAP", AMBER),
                             "missing": ("CHECK AGAIN", AMBER)}[mode]
            self.button.setText(label)
            self.button.colour = colour
            self.button.update()
        self.update()

    def _show_launch(self):
        self._set("launch")

    def _show_active(self):
        self._set("active")

    def _show_not_found(self):
        self._set("missing")

    def _press(self):
        {"launch": self.launch_navigation, "active": self.return_to_head_unit,
         "missing": self._retry_find}[self.mode]()

    def return_to_head_unit(self):
        # Ending the "flatpak run" wrapper may leave the app itself open
        if self._proc is not None and self._cmd and self._cmd[0] == "flatpak":
            try:
                subprocess.run(["flatpak", "kill", FLATPAK_ID], timeout=3)
            except Exception:
                pass
        super().return_to_head_unit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.button is not None:
            sx, sy = self.width() / 518, self.height() / 452
            self.button.design = (478, 100)
            self.button.setGeometry(round(20 * sx), round(332 * sy), round(478 * sx), round(100 * sy))

    def paintEvent(self, _event):
        p, w, h = design_painter(self)
        fill(p, 0, 0, w, h, BLACK)
        frame(p, 0, 0, w, h, AMBER)
        text(p, (20, 12, 300, 40), "ORGANIC MAPS", 32, AMBER)
        title, colour, note = {
            "launch": ("READY", WHITE, "Offline maps. Opens in front of the head unit."),
            "active": ("RUNNING", GREEN, "The map is open in front of this screen."),
            "missing": ("NOT INSTALLED", AMBER, ""),
        }[self.mode]
        text(p, (18, 54, w - 36, 100), title, 96, colour, bold=True)
        if self.mode == "missing":
            text(p, (20, 166, w - 40, 40), "In a terminal on the Pi, run once:", 30, WHITE)
            text(p, (20, 212, w - 40, 40), "cd ~/RX8_Headunit", 32, AMBER)
            text(p, (20, 254, w - 40, 40), "bash setup/install_maps.sh", 32, AMBER)
        else:
            text(p, (20, 170, w - 40, 40), note, 30, AMBER)


class GpsState:
    """Stands in for the old TopBar: receives the GpsPoller signal."""

    def __init__(self, on_change):
        self.fix, self.mode, self.speed = False, 0, None
        self._on_change = on_change

    def set_gps(self, fix, mode=0, speed_kmh=None):
        self.fix, self.mode, self.speed = fix, mode, speed_kmh
        self._on_change()


class ConsoleMapScreen(ConsolePage, NavigationScreen):
    def _build_ui(self):
        self._top_bar = GpsState(self.update)
        self._map_area = self.place(MapPanel(), 494, 68, 518, 452)

    def showEvent(self, event):
        super().showEvent(event)
        self.update()

    def gps_summary(self):
        g = self._top_bar
        if g.fix:
            return ("GPS 3D FIX" if g.mode >= 3 else "GPS 2D FIX"), GREEN
        return "GPS NO FIX", GREY

    def draw(self, p):
        g = self._top_bar
        status, colour = self.gps_summary()
        header(p, "MAP", "", status, colour)
        frame(p, 12, 68, 472, 452, AMBER)
        text(p, (32, 80, 300, 40), "GPS SIGNAL", 32, AMBER)
        text(p, (30, 122, 440, 100), status[4:], 96, colour, bold=True)
        # Three blocks: no fix / 2D (position) / 3D (position and height)
        level = 0 if not g.fix else (3 if g.mode >= 3 else 2)
        for i in range(3):
            fill(p, 32 + i * 146, 240, 140, 40, GREEN if i < level else "#1f3a29")
        fill(p, 32, 306, 432, 2, AMBER)
        text(p, (32, 318, 300, 40), "GPS SPEED", 32, AMBER)
        speed = "--" if not g.fix or g.speed is None else f"{g.speed:.0f}"
        text(p, (30, 366, 300, 140), speed, 170, WHITE, bold=True)
        text(p, (304, 446, 160, 50), "KM/H", 38, AMBER, Qt.AlignRight)
