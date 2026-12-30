"""
core/key_off.py
---------------
Black screen as soon as the key is off. The factory screen closes when the key
is taken out, while the Pi still needs about 25 s to wait and shut down.

The service rx8-ignition writes "on" or "off" to STATE_FILE. It never writes
"off" before it has seen "on", and without the service the file does not
exist, so on the desk nothing goes dark.
"""

import logging
import shutil
import subprocess

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import QApplication, QWidget

log = logging.getLogger("rx8.key_off")
STATE_FILE = "/run/rx8-ignition/state"
OFF_READS = 4               # x 0.5 s: engine cranking drops the signal briefly


class KeyOffCover(QWidget):
    def __init__(self, state_file=STATE_FILE):
        # Like the edge tab: bypassing the window manager keeps it above everything
        super().__init__(None, Qt.X11BypassWindowManagerHint | Qt.FramelessWindowHint
                         | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._file, self._off = state_file, 0
        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._check)
        self._timer.start()

    def _key_is_off(self):
        try:
            with open(self._file) as f:
                return f.read().strip() == "off"
        except OSError:
            return False

    def _check(self):
        self._off = self._off + 1 if self._key_is_off() else 0
        if self._off >= OFF_READS and not self.isVisible():
            log.info("key off: screen dark")
            self.setGeometry(QApplication.primaryScreen().geometry())
            self.show()
            self.raise_()
            self._backlight(False)
        elif self._off == 0 and self.isVisible():
            log.info("key on: screen back")
            self._backlight(True)
            self.hide()

    @staticmethod
    def _backlight(on):
        """Also ends the picture signal, so the display can switch its light off."""
        if shutil.which("wlopm"):
            try:
                subprocess.Popen(["wlopm", "--on" if on else "--off", "*"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass

    def paintEvent(self, _event):
        QPainter(self).fillRect(self.rect(), QColor("#000000"))
