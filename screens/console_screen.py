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

from PyQt5.QtCore import Qt, QRectF, QSize, QTimer
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import QAbstractButton, QHBoxLayout, QSizePolicy, QWidget

from core.diagnostics import timed
from screens.console_widgets import (AMBER, BLACK, GREEN, GREY, H, NAV_H, RED, SEG_OFF,
                                     SEG_RED_OFF, W, WHITE, cfont, frame, header, text)
from screens.gauge_screen import GAUGE_CONFIGS

SEGMENTS = 18                       # 500 rpm each on the 0-9000 scale

CFG = {c["key"]: c for c in GAUGE_CONFIGS}
CHANNELS = (("OIL_PRESSURE", "Oil pressure"),
            ("OIL_TEMP", "Oil temp"),
            ("COOLANT_TEMP", "Coolant"))
CONSOLE_KEYS = ("RPM", "SPEED", *(k for k, _ in CHANNELS))      # all this layout shows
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
        # OBD delivers a new rpm only every 0.5-1 s: glide there, do not jump
        self._rpm = None
        self._glide = QTimer(self)
        self._glide.setInterval(40)
        self._glide.timeout.connect(self._glide_step)
        # Channels fed by their own senders stay valid when OBD drops out
        self._own_keys = set(getattr(state.data, "_oil_keys", ()) or ())
        if state.data is not None:
            state.data.values_updated.connect(self.on_values)
            state.data.status_changed.connect(self.on_status)

    # ── data ───────────────────────────────────────────────────────
    def on_values(self, values):
        self._values = values
        target = values.get("RPM")
        if target is None or self._rpm is None:
            self._rpm = target
        elif target != self._rpm and self.isVisible():
            self._glide.start()
        self.update()

    def _glide_step(self):
        target = self._values.get("RPM")
        if target is None or not self.isVisible() or abs(target - self._rpm) < 8:
            self._rpm = target
            self._glide.stop()
        else:
            self._rpm += (target - self._rpm) * 0.25
        self.update()

    def on_status(self, kind, status, _detail):
        self._kind, self._status = kind, status
        self.update()

    def value(self, key):
        """None unless the reading is current: a frozen number is worse than none."""
        if self._status != "running" and key not in self._own_keys:
            return None
        return self._values.get(key)

    # ── drawing ────────────────────────────────────────────────────
    def _number(self, p, right, y, h, value, unit, px, colour=WHITE, unit_colour=WHITE):
        """Right-aligned number with a small unit on the same baseline."""
        p.setFont(cfont(30))
        uw = p.fontMetrics().horizontalAdvance(unit) + 8
        p.setFont(cfont(px, True))
        fm = p.fontMetrics()
        base = y + (h + fm.capHeight()) / 2
        p.setPen(QColor(colour))
        p.drawText(int(right - uw - fm.horizontalAdvance(value)), int(base), value)
        p.setFont(cfont(30))
        p.setPen(QColor(unit_colour))
        p.drawText(int(right - uw + 8), int(base), unit)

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
        header(p, "ENGINE MONITOR", "13B-MSP", msg, colour, solid=worst[5] == 2)

    def _paint_engine(self, p):
        frame(p, 12, 68, 472, 452, AMBER)
        cfg, rpm = CFG["RPM"], self.value("RPM")
        danger = rpm is not None and rpm >= cfg["danger"]      # the real value, not the glide
        if rpm is not None and self._rpm is not None:
            rpm = self._rpm
        text(p, (32, 78, 300, 36), "ENGINE SPEED", 32, AMBER)
        text(p, (304, 78, 160, 36), "RPM", 32, AMBER, Qt.AlignRight)
        # Rounded to 10 so the last digit does not flicker
        shown = "----" if rpm is None else f"{round(rpm, -1):.0f}"
        text(p, (30, 118, 440, 150), shown, 190, RED if danger else WHITE, bold=True)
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
            text(p, (tx, 346, 40, 30), str(t), 26, AMBER, align)
        p.fillRect(QRectF(32, 392, 432, 2), QColor(AMBER))
        text(p, (32, 404, 200, 108), "ROAD SPEED", 32, AMBER)
        v = self.value("SPEED")
        self._number(p, 464, 404, 108, "--" if v is None else f"{v:.0f}", "KM/H", 100,
                     unit_colour=AMBER)

    def _paint_channel(self, p, i, key, name, value, note, colour, level):
        h = 144
        x, y, w = 494, 68 + i * (h + 10), 518
        if level == 2:                       # whole block turns solid
            p.fillRect(QRectF(x, y, w, h), QColor(colour))
        else:
            frame(p, x, y, w, h, colour)
            p.fillRect(QRectF(x, y, 64, h), QColor(colour))
        on_block = BLACK if level == 2 else WHITE
        text(p, (x, y, 64, h), str(i + 1), 56, BLACK, Qt.AlignHCenter, True)
        text(p, (x + 82, y + 26, 220, 42), name.upper(), 38, on_block)
        text(p, (x + 82, y + 70, 220, 36), note, 30, BLACK if level == 2 else colour)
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
            frame(p, 0, 0, self.width(), self.height(), AMBER)
        p.setFont(cfont(34 * self.window().width() / W, solid))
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
            tab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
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
        page = self.main_window.stack.currentWidget()     # the clock sits in its header
        if hasattr(page, "refresh"):
            page.refresh()
        elif page is not None:
            page.update()

    def resizeEvent(self, _event):
        # Same proportions on a bigger monitor
        scale = self.width() / W
        self.setFixedHeight(round(NAV_H * scale))
        m = round(12 * scale)
        self.layout().setContentsMargins(m, 0, m, round(10 * scale))
        self.layout().setSpacing(round(10 * scale))
