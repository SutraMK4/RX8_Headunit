"""
screens/console_map.py
----------------------
Layout v3 map screen: GPS on the left, Android Auto and Organic Maps on the
right. Starting them and coming back: core/external_app.py. The gpsd poller
comes from screens/navigation_screen.py.
"""

import os

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from core.external_app import ExternalApp, ExternalApps
from screens.console_widgets import (AMBER, GREEN, GREY, WHITE, Button, ConsolePage, fill, frame,
                                     header, text)
from screens.navigation_screen import NavigationScreen, _find_organic_maps

LIVI = os.path.expanduser("~/LIVI/LIVI.AppImage")
OM_ID = "app.organicmaps.desktop"


def _find_livi():
    return [LIVI] if os.access(LIVI, os.X_OK) else None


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
        self.external = ExternalApps(self.main_window)
        self.rows = []
        for i, (title, note, script, app) in enumerate((
                ("ANDROID AUTO", "Plug in your phone", "install_android_auto.sh",
                 ExternalApp("Android Auto", "dev.f-io.livi", _find_livi)),
                ("ORGANIC MAPS", "Works without internet", "install_maps.sh",
                 ExternalApp("Organic Maps", OM_ID, _find_organic_maps,
                             kill=["flatpak", "kill", OM_ID])))):
            self.external.add(app)
            y = 68 + i * 231
            opener = self.place(Button("OPEN", GREEN, solid=True, px=46), 514, y + 126, 310, 78)
            closer = self.place(Button("CLOSE", px=36), 834, y + 126, 158, 78)
            opener.triggered.connect(lambda a=app: self._open(a))
            closer.triggered.connect(app.stop)
            app.changed.connect(self._arrange)
            self.rows.append((title, note, script, app, y, opener, closer))
        QApplication.instance().aboutToQuit.connect(self.external.shutdown)
        self._arrange()

    def _open(self, app):
        if app.installed:
            self.external.open(app)
        else:
            app.look_again()

    def _arrange(self):
        for _, _, _, app, y, opener, closer in self.rows:
            opener.setText("OPEN" if app.installed else "CHECK AGAIN")
            opener.colour, opener.solid = (GREEN, True) if app.installed else (AMBER, False)
            closer.setVisible(app.running)
            opener.update()
        self.update()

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

        for title, note, script, app, y, _, _ in self.rows:
            frame(p, 494, y, 518, 221, AMBER)
            text(p, (514, y + 10, 340, 58), title, 52, WHITE, bold=True)
            if app.running:
                text(p, (792, y + 14, 200, 50), "RUNNING", 32, GREEN, Qt.AlignRight)
            text(p, (514, y + 74, 478, 40),
                 note if app.installed else f"To install: bash setup/{script}", 30, AMBER)
