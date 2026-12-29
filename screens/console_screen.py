"""
screens/console_screen.py
-------------------------
Layout v3 "Ops console" (style B): gauge screen and navigation bar.

Design size is 1024 x 600: 532 px gauge screen + 68 px navigation bar.
Everything is flat rectangles and text, so it is cheap to draw on the Pi.

Limits come from GAUGE_CONFIGS in screens/gauge_screen.py (one place for
both layouts). Oil pressure has no alarm limit yet, so its block says
"NO ALARM SET" and never claims to be normal.
"""

from datetime import datetime

from PyQt5.QtCore import Qt, QRectF, QSize
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import QAbstractButton, QHBoxLayout, QWidget

from core import fonts
from core.diagnostics import timed
from screens.gauge_screen import GAUGE_CONFIGS

BLACK, AMBER, WHITE = "#000000", "#ff9a1f", "#ffffff"
GREEN, RED, GREY = "#5fe08a", "#ff5a4a", "#a8a29c"
SEG_OFF, SEG_RED_OFF = "#3a2408", "#5a1812"

W, H = 1024, 532
NAV_H = 68
SEGMENTS = 18                       # 500 rpm each on the 0-9000 scale


def cfont(px, bold=False):
    # Both weights share one family name, so the weight picks the file
    return fonts.font("console_bold" if bold else "console", px,
                      QFont.ExtraBold if bold else QFont.DemiBold)


CFG = {c["key"]: c for c in GAUGE_CONFIGS}
CHANNELS = (("OIL_PRESSURE", "Oil pressure"),
            ("OIL_TEMP", "Oil temp"),
            ("COOLANT_TEMP", "Coolant"))
NO_LIMIT = {"OIL_PRESSURE"}         # remove once a low-pressure limit exists


def channel_state(key, value):
    """(text, colour, alarm level 0-2) for one status block."""
    if value is None:
        return "NO SIGNAL", GREY, 0
    if key in NO_LIMIT:
        return "NO ALARM SET", AMBER, 0
    cfg = CFG[key]
    if value >= cfg["danger"]:
        return "TOO HOT", RED, 2
    if value >= cfg["warn"]:
        return "HIGH", AMBER, 1
    return "NORMAL", GREEN, 0


class ConsoleGaugeScreen(QWidget):
    def __init__(self, state, main_window):
        super().__init__()
        self.state = state
        self._values = {}
        self._kind, self._status = "", "idle"
        # Channels fed by their own senders stay valid when OBD drops out
        self._own_keys = set(getattr(state.data, "_oil_keys", ()) or ())
        if state.data is not None:
            state.data.values_updated.connect(self.on_values)
            state.data.status_changed.connect(self.on_status)

    # ── data ───────────────────────────────────────────────────────
    def on_values(self, values):
        self._values = values
        self.update()

    def on_status(self, kind, status, _detail):
        self._kind, self._status = kind, status
        self.update()

    def value(self, key):
        """None unless the reading is current: a frozen number is worse than none."""
        if self._status != "running" and key not in self._own_keys:
            return None
        return self._values.get(key)

    # ── drawing helpers ────────────────────────────────────────────
    @staticmethod
    def _text(p, rect, text, px, colour, align=Qt.AlignLeft, bold=False):
        p.setFont(cfont(px, bold))
        p.setPen(QColor(colour))
        p.drawText(QRectF(*rect), int(align | Qt.AlignVCenter | Qt.TextDontClip), text)

    @staticmethod
    def _frame(p, x, y, w, h, colour):
        pen = QPen(QColor(colour), 2)
        pen.setJoinStyle(Qt.MiterJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(x + 1, y + 1, w - 2, h - 2))

    def _number(self, p, right, y, h, text, unit, px, colour=WHITE, unit_colour=WHITE):
        """Right-aligned number with a small unit on the same baseline."""
        p.setFont(cfont(30))
        uw = p.fontMetrics().horizontalAdvance(unit) + 8
        p.setFont(cfont(px, True))
        fm = p.fontMetrics()
        base = y + (h + fm.capHeight()) / 2
        p.setPen(QColor(colour))
        p.drawText(int(right - uw - fm.horizontalAdvance(text)), int(base), text)
        p.setFont(cfont(30))
        p.setPen(QColor(unit_colour))
        p.drawText(int(right - uw + 8), int(base), unit)

    # ── paint ──────────────────────────────────────────────────────
    def paintEvent(self, _event):
        with timed("ui.console_paint", slow_ms=50):
            p = QPainter(self)
            p.setRenderHint(QPainter.TextAntialiasing)
            p.fillRect(self.rect(), QColor(BLACK))
            p.scale(self.width() / W, self.height() / H)
            states = [(k, n, self.value(k), *channel_state(k, self.value(k)))
                      for k, n in CHANNELS]
            self._paint_header(p, states)
            self._paint_engine(p)
            for i, s in enumerate(states):
                self._paint_channel(p, i, *s)

    def _paint_header(self, p, states):
        worst = max(states, key=lambda s: s[5])
        if worst[5]:
            msg, colour = f"{worst[1]} {worst[3]}".upper(), worst[4]
        elif self._status == "running":
            msg = f"DATA {self._kind}".upper()
            colour = GREEN if self._kind == "live" else AMBER
        else:
            msg, colour = f"DATA {self._status}".upper(), RED if self._status == "error" else GREY
        p.fillRect(QRectF(12, 12, 230, 46), QColor(AMBER))
        self._text(p, (28, 12, 210, 46), "ENGINE MONITOR", 32, BLACK, bold=True)
        if worst[5] == 2:
            p.fillRect(QRectF(252, 12, 760, 46), QColor(RED))
            self._text(p, (252, 12, 760, 46), msg, 34, BLACK, Qt.AlignHCenter, True)
            return
        self._frame(p, 252, 12, 760, 46, AMBER)
        self._text(p, (268, 12, 160, 46), "13B-MSP", 30, AMBER)
        self._text(p, (252, 12, 760, 46), msg, 30, colour, Qt.AlignHCenter)
        self._text(p, (840, 12, 156, 46), datetime.now().strftime("%H:%M"), 30, AMBER, Qt.AlignRight)

    def _paint_engine(self, p):
        self._frame(p, 12, 68, 472, 452, AMBER)
        cfg, rpm = CFG["RPM"], self.value("RPM")
        danger = rpm is not None and rpm >= cfg["danger"]
        self._text(p, (32, 78, 300, 36), "ENGINE SPEED", 32, AMBER)
        self._text(p, (304, 78, 160, 36), "RPM", 32, AMBER, Qt.AlignRight)
        # Rounded to 10 so the last digit does not flicker
        text = "----" if rpm is None else f"{round(rpm, -1):.0f}"
        self._text(p, (30, 118, 440, 150), text, 190, RED if danger else WHITE, bold=True)
        # rev bar
        x0, width, gap = 32, 432, 4
        seg = (width - gap * (SEGMENTS - 1)) / SEGMENTS
        per = cfg["max"] / SEGMENTS
        for i in range(SEGMENTS):
            red = (i + 1) * per > cfg["danger"]
            on = rpm is not None and rpm >= (i + 0.5) * per
            colour = (RED if red else AMBER) if on else (SEG_RED_OFF if red else SEG_OFF)
            p.fillRect(QRectF(x0 + i * (seg + gap), 284, seg, 60), QColor(colour))
        for t in range(0, 10):
            align, tx = Qt.AlignHCenter, x0 + width * t / 9 - 20
            if t == 0:
                align, tx = Qt.AlignLeft, x0
            elif t == 9:
                align, tx = Qt.AlignRight, x0 + width - 40
            self._text(p, (tx, 346, 40, 30), str(t), 26, AMBER, align)
        p.fillRect(QRectF(32, 392, 432, 2), QColor(AMBER))
        self._text(p, (32, 404, 200, 108), "ROAD SPEED", 32, AMBER)
        v = self.value("SPEED")
        self._number(p, 464, 404, 108, "--" if v is None else f"{v:.0f}", "KM/H", 100,
                     unit_colour=AMBER)

    def _paint_channel(self, p, i, key, name, value, text, colour, level):
        h = 144
        x, y, w = 494, 68 + i * (h + 10), 518
        if level == 2:                       # whole block turns solid
            p.fillRect(QRectF(x, y, w, h), QColor(colour))
        else:
            self._frame(p, x, y, w, h, colour)
            p.fillRect(QRectF(x, y, 64, h), QColor(colour))
        on_block = BLACK if level == 2 else WHITE
        self._text(p, (x, y, 64, h), str(i + 1), 56, BLACK, Qt.AlignHCenter, True)
        self._text(p, (x + 82, y + 26, 220, 42), name.upper(), 38, on_block)
        self._text(p, (x + 82, y + 70, 220, 36), text, 30, BLACK if level == 2 else colour)
        number = "--" if value is None else CFG[key]["fmt"](value)
        self._number(p, x + w - 18, y, h, number, CFG[key]["unit"], 120, on_block, on_block)


class _Tab(QAbstractButton):
    def __init__(self, label, parent):
        super().__init__(parent)
        self.setText(label)
        self.active = False

    def sizeHint(self):
        return QSize(190, NAV_H - 10)

    def paintEvent(self, _event):
        p = QPainter(self)
        solid = self.active or self.isDown()
        p.fillRect(self.rect(), QColor(AMBER if solid else BLACK))
        if not solid:
            ConsoleGaugeScreen._frame(p, 0, 0, self.width(), self.height(), AMBER)
        p.setFont(cfont(34, solid))
        p.setPen(QColor(BLACK if solid else AMBER))
        p.drawText(self.rect(), Qt.AlignCenter, self.text())


class ConsoleNavBar(QWidget):
    ITEMS = (("home", "HOME"), ("gauges", "GAUGES"), ("navigation", "MAP"),
             ("audio", "AUDIO"), ("settings", "SETTINGS"))

    def __init__(self, main_window):
        super().__init__(main_window)
        self.main_window = main_window
        self.setFixedHeight(NAV_H)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 12, 10)
        row.setSpacing(10)
        self._tabs = {}
        for name, label in self.ITEMS:
            tab = _Tab(label, self)
            tab.setMinimumHeight(NAV_H - 10)
            tab.clicked.connect(lambda _=False, s=name: main_window.switch_screen(s))
            row.addWidget(tab, 1)
            self._tabs[name] = tab

    def paintEvent(self, _event):
        QPainter(self).fillRect(self.rect(), QColor(BLACK))

    def set_active(self, name):
        for key, tab in self._tabs.items():
            tab.active = key == name
            tab.update()

    def update_clock(self):
        gauges = self.main_window.screens.get("gauges")
        if gauges is not None:
            gauges.update()              # the clock sits in the gauge header
