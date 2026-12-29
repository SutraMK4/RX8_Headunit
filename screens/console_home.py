"""
screens/console_home.py
-----------------------
Layout v3 home: the car on the left, four modules with live status on the
right (same numbered blocks as the gauge screen).
"""

import math

from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QColor, QPainterPath, QPen
from PyQt5.QtWidgets import QAbstractButton, QWidget

from screens.console_widgets import (AMBER, BLACK, GREEN, GREY, RED, WHITE, ConsolePage,
                                     design_painter, fill, frame, header, text)
from screens.console_settings import pi_temperature

SPECS = (("MODEL", "2004"), ("ENGINE", "6-PORT"), ("POWER", "238 HP"), ("GEARBOX", "6MT"))


class Module(QAbstractButton):
    def __init__(self, number, title):
        super().__init__()
        self.number, self.title = number, title
        self.status, self.colour = "", GREY
        self.design = (518, 105.5)

    def set_status(self, status, colour):
        if (status, colour) != (self.status, self.colour):
            self.status, self.colour = status, colour
            self.update()

    def paintEvent(self, _event):
        p, w, h = design_painter(self)
        down = self.isDown()
        fill(p, 0, 0, w, h, AMBER if down else BLACK)
        frame(p, 0, 0, w, h, AMBER)
        fill(p, 0, 0, 64, h, AMBER)
        text(p, (0, 0, 64, h), str(self.number), 56, BLACK, Qt.AlignHCenter, True)
        text(p, (82, 0, 220, h), self.title, 52, BLACK if down else WHITE, bold=True)
        text(p, (270, 0, w - 290, h), self.status, 30, BLACK if down else self.colour,
             Qt.AlignRight)


class ConsoleHomeScreen(ConsolePage, QWidget):
    def __init__(self, state, main_window):
        super().__init__()
        self.state, self.main_window = state, main_window
        self._data = ("", "idle")
        self.modules = {}
        for i, (name, title) in enumerate((("gauges", "GAUGES"), ("navigation", "MAP"),
                                           ("audio", "AUDIO"), ("settings", "SETTINGS"))):
            m = self.place(Module(i + 1, title), 494, 68 + i * 115.5, 518, 105.5)
            m.clicked.connect(lambda _=False, s=name: main_window.switch_screen(s))
            self.modules[name] = m
        if state.data is not None:
            state.data.status_changed.connect(self.on_status)

    def on_status(self, kind, status, _detail):
        self._data = (kind, status)
        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        """Called on data status changes and once a second by the clock."""
        kind, status = self._data
        if status == "running":
            self.modules["gauges"].set_status(f"DATA {kind}".upper(),
                                              GREEN if kind == "live" else AMBER)
        else:
            self.modules["gauges"].set_status(f"DATA {status}".upper(),
                                              RED if status == "error" else GREY)
        nav = self.main_window.screens.get("navigation")
        if nav is not None:
            self.modules["navigation"].set_status(*nav.gps_summary())
        audio = self.main_window.screens.get("audio")
        if audio is not None:
            self.modules["audio"].set_status(*audio.summary())
        temp = pi_temperature()
        self.modules["settings"].set_status(
            "PI TEMP N/A" if temp is None else f"PI {temp:.0f} °C", GREY if temp is None else AMBER)
        self.update()

    def draw(self, p):
        name = self.state.get("system", "driver_name", default="Roger")
        header(p, "RX-8", "13B-MSP", f"CIAO {name}".upper())
        frame(p, 12, 68, 472, 452, AMBER)
        self._draw_engine(p, 248, 250, 112)
        fill(p, 32, 424, 432, 2, AMBER)
        for i, (key, value) in enumerate(SPECS):
            x = 32 + i * 110
            text(p, (x, 434, 110, 30), key, 26, AMBER)
            text(p, (x, 464, 110, 44), value, 38, WHITE, bold=True)

    @staticmethod
    def _draw_engine(p, cx, cy, r):
        """Rotor and housing from the real geometry: radius 105, eccentricity 15."""
        e, turn = r * 15 / 105, math.radians(-12)
        # The housing is wider than tall: long axis horizontal
        housing = QPainterPath()
        for i in range(181):
            a = math.radians(i * 2)
            pt = QPointF(cx + r * 1.42 * (e / r * math.cos(3 * a) + math.cos(a)),
                         cy + r * 1.42 * (e / r * math.sin(3 * a) + math.sin(a)))
            housing.moveTo(pt) if i == 0 else housing.lineTo(pt)
        R, E = r * 1.42, e * 1.42
        ox, oy = cx + E * math.cos(3 * turn), cy + E * math.sin(3 * turn)
        apex = [turn + k * 2 * math.pi / 3 for k in range(3)]
        rotor = QPainterPath(QPointF(ox + R * math.cos(apex[0]), oy + R * math.sin(apex[0])))
        for k in range(3):
            mid, end = apex[k] + math.pi / 3, apex[(k + 1) % 3]
            rotor.quadTo(QPointF(ox + R * 0.80 * math.cos(mid), oy + R * 0.80 * math.sin(mid)),
                         QPointF(ox + R * math.cos(end), oy + R * math.sin(end)))
        p.setPen(QPen(QColor(AMBER), 3))
        p.setBrush(Qt.NoBrush)
        p.drawPath(housing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(AMBER))
        p.drawPath(rotor)
        p.setBrush(QColor(BLACK))
        p.drawEllipse(QPointF(ox, oy), R * 0.40, R * 0.40)
        p.setBrush(QColor(AMBER))
        p.drawEllipse(QPointF(cx, cy), R * 0.16, R * 0.16)
