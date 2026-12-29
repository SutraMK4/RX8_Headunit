"""
screens/console_widgets.py
--------------------------
Building blocks for layout v3 "Ops console".

ConsolePage   base for the v3 screens. Children are placed at design
              coordinates (1024 x 532) and scale with the window, so the
              UI also fits a normal monitor.
Button, Choice, Stepper bar: flat, large touch targets, painted in code.

Colour roles: amber = structure and controls, white = values,
green = confirmed good, red = act now, grey = no data / inactive.
"""

import os
from datetime import datetime

from PyQt5.QtCore import Qt, QRectF, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import (QAbstractButton, QComboBox, QLineEdit,
                             QStyledItemDelegate, QWidget)

from core import fonts

BLACK, AMBER, WHITE = "#000000", "#ff9a1f", "#ffffff"
GREEN, RED, GREY = "#5fe08a", "#ff5a4a", "#a8a29c"
SEG_OFF, SEG_RED_OFF = "#3a2408", "#5a1812"

ARROW = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "assets", "console", "arrow_down.svg").replace("\\", "/")

W, H = 1024, 532            # page area; the navigation bar takes the other 68
NAV_H = 68


def cfont(px, bold=False):
    # Both weights share one family name, so the weight picks the file
    return fonts.font("console_bold" if bold else "console", px,
                      QFont.ExtraBold if bold else QFont.DemiBold)


def text(p, rect, s, px, colour, align=Qt.AlignLeft, bold=False, elide=False):
    p.setFont(cfont(px, bold))
    p.setPen(QColor(colour))
    r = QRectF(*rect)
    if elide:
        s = p.fontMetrics().elidedText(s, Qt.ElideRight, int(r.width()))
    p.drawText(r, int(align | Qt.AlignVCenter | Qt.TextDontClip), s)


def wrapped(p, rect, s, px, colour):
    p.setFont(cfont(px))
    p.setPen(QColor(colour))
    p.drawText(QRectF(*rect), int(Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap), s)


def frame(p, x, y, w, h, colour):
    pen = QPen(QColor(colour), 2)
    pen.setJoinStyle(Qt.MiterJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawRect(QRectF(x + 1, y + 1, w - 2, h - 2))


def fill(p, x, y, w, h, colour):
    p.fillRect(QRectF(x, y, w, h), QColor(colour))


def clock():
    return datetime.now().strftime("%H:%M")


def header(p, tag, left="", middle="", colour=AMBER, solid=False):
    """Title tag, left note, centred status, clock. solid = full red alarm bar."""
    fill(p, 12, 12, 230, 46, AMBER)
    text(p, (28, 12, 210, 46), tag, 32, BLACK, bold=True)
    if solid:
        fill(p, 252, 12, 760, 46, colour)
        text(p, (252, 12, 760, 46), middle, 34, BLACK, Qt.AlignHCenter, True)
        return
    frame(p, 252, 12, 760, 46, AMBER)
    text(p, (268, 12, 160, 46), left, 30, AMBER)
    text(p, (252, 12, 760, 46), middle, 30, colour, Qt.AlignHCenter)
    text(p, (840, 12, 156, 46), clock(), 30, AMBER, Qt.AlignRight)


# ──────────────────────────────────────────────────────────────────
class ConsolePage:
    """Mixin for QWidget screens. Subclasses implement draw(painter)."""

    def place(self, widget, x, y, w, h):
        if not hasattr(self, "_placed"):
            self._placed = {}
        widget.setParent(self)
        widget.design = (w, h)
        self._placed[widget] = (x, y, w, h)
        return widget

    def resizeEvent(self, event):
        super().resizeEvent(event)
        sx, sy = self.width() / W, self.height() / H
        for widget, (x, y, w, h) in getattr(self, "_placed", {}).items():
            widget.setGeometry(round(x * sx), round(y * sy), round(w * sx), round(h * sy))
            if isinstance(widget, (QComboBox, QLineEdit)):
                style_field(widget, min(sx, sy))

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHints(QPainter.TextAntialiasing | QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(BLACK))
        p.scale(self.width() / W, self.height() / H)
        self.draw(p)


def design_painter(widget):
    """Painter in the widget's design size, whatever its real size."""
    p = QPainter(widget)
    p.setRenderHints(QPainter.TextAntialiasing | QPainter.Antialiasing)
    w, h = widget.design
    p.scale(widget.width() / w, widget.height() / h)
    return p, w, h


class Button(QAbstractButton):
    """Outlined button; solid while pressed, or always with solid=True.
    With confirm="..." the first tap only arms it for 3 seconds."""
    triggered = pyqtSignal()

    def __init__(self, label, colour=AMBER, solid=False, px=34, confirm=None):
        super().__init__()
        self.setText(label)
        self.colour, self.solid, self.px, self.confirm = colour, solid, px, confirm
        self.armed = False
        self.design = (200, 60)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._disarm)
        self.clicked.connect(self._tap)

    def _tap(self):
        if self.confirm and not self.armed:
            self.armed = True
            self._timer.start(3000)
            self.update()
            return
        self._disarm()
        self.triggered.emit()

    def _disarm(self):
        self._timer.stop()
        self.armed = False
        self.update()

    def hideEvent(self, event):
        self._disarm()
        super().hideEvent(event)

    def paintEvent(self, _event):
        p, w, h = design_painter(self)
        solid = self.solid != self.isDown() or self.armed
        colour = self.colour
        if solid:
            fill(p, 0, 0, w, h, colour)
        else:
            fill(p, 0, 0, w, h, BLACK)
            frame(p, 0, 0, w, h, colour)
        text(p, (0, 0, w, h), self.confirm if self.armed else self.text(), self.px,
             BLACK if solid else colour, Qt.AlignHCenter, solid)


class Choice(QWidget):
    """Row of segments, one selected. Same text API as QComboBox, so the
    settings logic works with either. options: value, or (value, label)."""
    changed = pyqtSignal(str)

    def __init__(self, options, current=None, px=30, columns=None):
        super().__init__()
        self.options = [(o, o.upper()) if isinstance(o, str) else o for o in options]
        self.px, self.columns = px, columns or len(self.options)
        self.design = (560, 60)
        self._value = self.options[0][0]
        if current is not None:
            self.setCurrentText(current)

    def currentText(self):
        return self._value

    def setCurrentText(self, value):
        if value != self._value and any(value == v for v, _ in self.options):
            self._value = value
            self.update()
            self.changed.emit(value)

    def _cells(self, w, h):
        gap, rows = 6, -(-len(self.options) // self.columns)
        cw = (w - gap * (self.columns - 1)) / self.columns
        ch = (h - gap * (rows - 1)) / rows
        for i, (value, label) in enumerate(self.options):
            yield (value, label, (i % self.columns) * (cw + gap),
                   (i // self.columns) * (ch + gap), cw, ch)

    def mousePressEvent(self, event):
        w, h = self.design
        x, y = event.x() * w / self.width(), event.y() * h / self.height()
        for value, _, cx, cy, cw, ch in self._cells(w, h):
            if cx <= x <= cx + cw and cy <= y <= cy + ch:
                self.setCurrentText(value)

    def paintEvent(self, _event):
        p, w, h = design_painter(self)
        fill(p, 0, 0, w, h, BLACK)
        for value, label, x, y, cw, ch in self._cells(w, h):
            on = value == self._value
            if on:
                fill(p, x, y, cw, ch, AMBER)
            else:
                frame(p, x, y, cw, ch, AMBER)
            text(p, (x, y, cw, ch), label, self.px, BLACK if on else AMBER,
                 Qt.AlignHCenter, on)


class Toggle(Choice):
    """ON / OFF with the QCheckBox API the settings logic expects."""
    toggled = pyqtSignal(bool)

    def __init__(self, checked=False):
        super().__init__(["on", "off"], "on" if checked else "off")
        self.changed.connect(lambda v: self.toggled.emit(v == "on"))

    def isChecked(self):
        return self.currentText() == "on"

    def setChecked(self, checked):
        self.setCurrentText("on" if checked else "off")


class LevelBar(QWidget):
    """Segmented 0-100 bar. Tap or drag."""
    changed = pyqtSignal(int)
    released = pyqtSignal()
    SEGMENTS = 20

    def __init__(self, value=0):
        super().__init__()
        self.design = (400, 100)
        self._held = False
        self._value = int(value)

    def value(self):
        return self._value

    def setValue(self, value):
        value = max(0, min(100, int(value)))
        if value != self._value:
            self._value = value
            self.update()
            self.changed.emit(value)

    def held(self):
        """True while a finger is on the bar: do not move it from outside."""
        return self._held

    def _from_event(self, event):
        # steps of 5: one segment
        self.setValue(round(event.x() / max(1, self.width()) * self.SEGMENTS) * 5)

    def mousePressEvent(self, event):
        self._held = True
        self._from_event(event)

    def mouseMoveEvent(self, event):
        self._from_event(event)

    def mouseReleaseEvent(self, _event):
        self._held = False
        self.released.emit()

    def paintEvent(self, _event):
        p, w, h = design_painter(self)
        fill(p, 0, 0, w, h, BLACK)
        gap = 4
        seg = (w - gap * (self.SEGMENTS - 1)) / self.SEGMENTS
        for i in range(self.SEGMENTS):
            on = self._value >= (i + 1) * 5 - 2
            fill(p, i * (seg + gap), 0, seg, h, AMBER if on else SEG_OFF)


# ── standard Qt fields in console style ───────────────────────────
def combo(editable=False):
    c = QComboBox()
    c.setEditable(editable)
    c.setItemDelegate(QStyledItemDelegate(c))     # needed for tall list rows
    return c


def style_field(widget, scale=1.0):
    px, pad, row = round(26 * scale), round(12 * scale), round(48 * scale)
    kind = "QComboBox" if isinstance(widget, QComboBox) else "QLineEdit"
    family = fonts.family("console")
    widget.setStyleSheet(f"""
        {kind} {{ background: {BLACK}; color: {WHITE}; border: 2px solid {AMBER};
                 border-radius: 0; padding: 0 {pad}px; font-family: '{family}';
                 font-size: {px}px; font-weight: 600;
                 selection-background-color: {AMBER}; selection-color: {BLACK}; }}
        QComboBox QLineEdit {{ border: none; padding: 0; background: {BLACK}; color: {WHITE};
                 font-family: '{family}'; font-size: {px}px; font-weight: 600; }}
        QComboBox::drop-down {{ width: {row}px; border: none; background: {AMBER}; }}
        QComboBox::down-arrow {{ image: url("{ARROW}"); width: {row // 2}px; height: {row // 2}px; }}
        QComboBox QAbstractItemView {{ background: {BLACK}; color: {AMBER};
                 border: 2px solid {AMBER}; outline: none; font-size: {px}px;
                 selection-background-color: {AMBER}; selection-color: {BLACK}; }}
        QComboBox QAbstractItemView::item {{ min-height: {row}px; }}
    """)
