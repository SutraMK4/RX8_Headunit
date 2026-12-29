"""
core/external_app.py
--------------------
Runs a full-screen program (Android Auto, Organic Maps) in front of the head
unit and gets the user back: a small tab on the left screen edge stays on top
and brings the head unit forward. The program keeps running behind it, so
music and guidance continue.

Window order is changed with `wlrctl` (labwc is the Pi's window manager).
"""

import logging
import os
import shutil
import signal
import subprocess

from PyQt5.QtCore import QObject, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPolygonF
from PyQt5.QtCore import QPointF
from PyQt5.QtWidgets import QWidget

log = logging.getLogger("rx8.external")


def focus_window(match):
    """Bring a window forward. match: "app_id:..." or "title:..."."""
    if shutil.which("wlrctl") is None:
        return False
    try:
        return subprocess.run(["wlrctl", "toplevel", "focus", match],
                              capture_output=True, timeout=2).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class EdgeTab(QWidget):
    """Always-on-top tab at the left screen edge. Tap = back to the head unit."""
    tapped = pyqtSignal()
    W, H = 40, 150              # at 600 px screen height

    def __init__(self):
        # Bypassing the window manager is what keeps it above full-screen programs
        super().__init__(None, Qt.X11BypassWindowManagerHint | Qt.FramelessWindowHint
                         | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAccessibleName("Back to the head unit")

    def show_on(self, screen):
        g = screen.geometry()
        s = g.height() / 600
        w, h = round(self.W * s), round(self.H * s)
        self.setGeometry(g.x(), g.y() + (g.height() - h) // 2, w, h)
        self.show()
        self.raise_()

    def mouseReleaseEvent(self, _event):
        self.tapped.emit()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.width() / self.W, self.height() / self.H)
        p.fillRect(QRectF(0, 0, self.W, self.H), QColor("#000000"))
        p.fillRect(QRectF(0, 3, self.W - 3, self.H - 6), QColor("#ff9a1f"))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#000000"))
        y = self.H / 2
        p.drawPolygon(QPolygonF([QPointF(27, y - 17), QPointF(9, y), QPointF(27, y + 17)]))


class ExternalApp(QObject):
    """One program. find() returns its command list, or None if not installed."""
    changed = pyqtSignal()

    def __init__(self, name, app_id, find, kill=None, parent=None):
        super().__init__(parent)
        self.name, self.app_id, self._find, self._kill = name, app_id, find, kill
        self.command = find()
        self._proc = None
        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._poll)

    @property
    def installed(self):
        return self.command is not None

    @property
    def running(self):
        return self._proc is not None and self._proc.poll() is None

    def look_again(self):
        self.command = self._find()
        self.changed.emit()

    def start(self):
        """True when it was started now; it comes to the front by itself."""
        if self.running or not self.installed:
            return False
        env = dict(os.environ)
        env.pop("QT_QPA_PLATFORM", None)        # that choice is for the head unit only
        try:
            self._proc = subprocess.Popen(self.command, env=env, start_new_session=True,
                                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL)
        except OSError as e:
            log.error("%s did not start: %s", self.name, e)
            self.look_again()
            return False
        self._timer.start()
        self.changed.emit()
        return True

    def stop(self):
        if self._kill:
            try:
                subprocess.run(self._kill, capture_output=True, timeout=4)
            except (OSError, subprocess.TimeoutExpired):
                pass
        if self.running:
            try:
                os.killpg(self._proc.pid, signal.SIGTERM)
                self._proc.wait(3)
            except subprocess.TimeoutExpired:
                os.killpg(self._proc.pid, signal.SIGKILL)
                self._proc.wait(2)
            except ProcessLookupError:
                pass
        self._poll()

    def _poll(self):
        if not self.running:
            self._timer.stop()
            self._proc = None
            self.changed.emit()


class ExternalApps(QObject):
    """Switches between the head unit and the programs."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.apps = []
        self.front = None
        self.tab = EdgeTab()
        self.tab.tapped.connect(self.back)

    def add(self, app):
        app.changed.connect(self._check)
        self.apps.append(app)
        return app

    def open(self, app):
        if app.running:
            focus_window(f"app_id:{app.app_id}")
        elif not app.start():
            return
        self.front = app
        self.tab.show_on(self.window.screen())

    def back(self):
        self.front = None
        self.tab.hide()
        if not focus_window(f"title:{self.window.windowTitle()}"):
            self.window.raise_()
            self.window.activateWindow()

    def _check(self):
        if self.front is not None and not self.front.running:
            self.back()                         # closed itself, or crashed

    def shutdown(self):
        self.tab.hide()
        for app in self.apps:
            if app.running:
                app.stop()
