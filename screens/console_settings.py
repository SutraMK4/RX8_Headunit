"""
screens/console_settings.py
---------------------------
Layout v3 settings. The logic (ports, replay file, apply, scan, save) is
inherited from screens/settings_screen.py; this file lays the same controls
out as three pages with large touch targets.

Left out, because no code reads them yet: brightness, screen timeout, maps
path, GPS device, units, hostname. Saved values stay in config.json. Volume
is on the audio screen.
"""

import logging
import os
import shutil
import subprocess

from PyQt5.QtCore import QProcess, QTimer
from PyQt5.QtWidgets import QApplication, QLineEdit

from core import diagnostics as diag
from core.data_sources import SOURCE_KINDS
from screens.console_widgets import (AMBER, GREEN, GREY, RED, WHITE, Button, Choice, ConsolePage,
                                     Toggle, combo, fill, frame, header, text, wrapped)
from screens.settings_screen import SettingsScreen

log = logging.getLogger("rx8.settings")
SETUP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "setup")
LEFT, CTRL, CTRL_W = 270, 450, 542          # label x, control x, control width


def pi_temperature():
    """°C, or None when not on a Pi."""
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            return int(f.read().strip()) / 1000
    except (OSError, ValueError):
        return None


class StatusText:
    """setText() target for the inherited logic; the page paints the text."""

    def __init__(self, changed):
        self.text, self._changed = "", changed

    def setText(self, value):
        self.text = value
        self._changed()


class ConsoleSettingsScreen(ConsolePage, SettingsScreen):
    PAGES = (("data", "DATA"), ("display", "DISPLAY"), ("system", "SYSTEM"))

    def _build_ui(self):
        self._members = {name: [] for name, _ in self.PAGES}
        self._labels = {name: [] for name, _ in self.PAGES}
        self._obd_status_lbl = StatusText(self.update)
        self._cpu_lbl = StatusText(self.update)
        self._note = ""
        self._tabs = self.place(Choice(list(self.PAGES), px=42, columns=1), 12, 68, 230, 330)
        save = self.place(Button("SAVE", GREEN, solid=True, px=44), 12, 420, 230, 100)
        save.triggered.connect(self._save_pressed)

        self._build_data()
        self._build_display()
        self._build_system()
        self._tabs.changed.connect(lambda _: self._show_page())
        self._data_source.changed.connect(lambda _: self._show_page())
        self._show_page()

    def _row(self, page, y, label, widget, w=CTRL_W, x=CTRL, h=58, source=None):
        """source: only visible while that data source is selected."""
        self.place(widget, x, y, w, h)
        self._members[page].append((widget, source))
        if label:
            self._labels[page].append((y, h, label, source))
        return widget

    def _build_data(self):
        get = self.state.get
        self._data_source = self._row("data", 86, "SOURCE", Choice(
            list(SOURCE_KINDS), get("data", "source", default="simulated")))

        self._obd_port = self._row("data", 158, "OBD PORT", combo(editable=True), 390, source="live")
        b = self._row("data", 158, "", Button("REFRESH", px=30), 142, 850, source="live")
        b.triggered.connect(self._refresh_ports)
        self._refresh_ports()
        self._obd_baud = self._row("data", 230, "OBD BAUD", Choice(
            ["auto", "38400", "9600", "115200", "230400", "500000"],
            str(get("obd", "baud", default="auto"))), source="live")

        self._emu_port = self._row("data", 158, "ADDRESS", QLineEdit(
            get("data", "emulator_port", default="socket://localhost:35000")), source="emulator")

        self._replay_file = self._row("data", 158, "CSV FILE", QLineEdit(
            get("data", "replay_file", default="")), 390, source="replay")
        b = self._row("data", 158, "", Button("BROWSE", px=30), 142, 850, source="replay")
        b.triggered.connect(self._browse_replay)
        self._replay_speed = self._row("data", 230, "SPEED", Choice(
            [(v, f"{v}×") for v in ("0.5", "1", "2", "4", "10")],
            f"{float(get('data', 'replay_speed', default=1.0)):g}"), 330, source="replay")
        self._replay_loop = self._row("data", 230, "", Toggle(
            get("data", "replay_loop", default=True)), 132, 860, source="replay")
        self._replay_loop.options = [("on", "LOOP"), ("off", "ONCE")]

        for label, colour, solid, x, slot in (
                ("APPLY", GREEN, True, 270, self._data_apply),
                ("STOP", RED, False, 514, self._data_stop),
                ("SCAN PIDS", AMBER, False, 758, self._obd_scan)):
            b = self._row("data", 432, "", Button(label, colour, solid, 38), 234, x, 70)
            b.triggered.connect(slot)
        if self.state.data is not None:
            self.state.data.status_changed.connect(self._on_data_status)

    def _build_display(self):
        get = self.state.get
        self._layout = self._row("display", 86, "LAYOUT", Choice(
            [("v1", "V1 ORIGINAL"), ("v2", "V2 NIGHT DRIVE"), ("v3", "V3 CONSOLE")],
            get("display", "layout", default="v3")))
        self._default_screen = self._row("display", 176, "START WITH", Choice(
            [("home", "HOME"), ("gauges", "GAUGES"), ("navigation", "MAP"), ("audio", "AUDIO")],
            get("startup", "default_screen", default="home")))
        self._boot_fullscreen = self._row("display", 266, "FULL AT START",
                                          Toggle(get("startup", "fullscreen", default=False)), 268)
        self._fullscreen_cb = self._row("display", 356, "FULL NOW",
                                        Toggle(self.window().isFullScreen()), 268)
        self._fullscreen_cb.toggled.connect(
            lambda on: self.main_window.showFullScreen() if on else self.main_window.showNormal())

    def _build_system(self):
        self._verbose_cb = self._row("system", 176, "DETAILED LOG",
                                     Toggle(self.state.get("debug", "verbose", default=False)), 268)
        self._verbose_cb.toggled.connect(diag.set_verbose)
        b = self._row("system", 266, "DIAGNOSTICS", Button("OPEN DEBUG PANEL", px=32), 268)
        b.triggered.connect(self.main_window.open_debug_panel)
        self._update_btn = self._row("system", 176, "", Button("UPDATE", GREEN, px=36,
                                                               confirm="TAP AGAIN"), 254, 738)
        self._update_btn.triggered.connect(self._update_app)
        self._updater = None
        # A second tap is needed, so a bump in the road cannot shut it down
        for label, colour, x, slot in (("REBOOT", AMBER, 270, self._reboot),
                                       ("SHUT DOWN", RED, 636, self._shutdown)):
            b = self._row("system", 432, "", Button(label, colour, px=40, confirm="TAP AGAIN"),
                          356, x, 70)
            b.triggered.connect(slot)

    # ── pages ──────────────────────────────────────────────────────
    def _show_page(self):
        page, source = self._tabs.currentText(), self._data_source.currentText()
        for name, members in self._members.items():
            for widget, only in members:
                widget.setVisible(name == page and only in (None, source))
        self._note = ""
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self._fullscreen_cb.blockSignals(True)       # show the real window state
        self._fullscreen_cb.setChecked(self.window().isFullScreen())
        self._fullscreen_cb.blockSignals(False)

    def draw(self, p):
        header(p, "SETTINGS", "", self._note or "", GREEN)
        frame(p, 252, 68, 760, 452, AMBER)
        page, source = self._tabs.currentText(), self._data_source.currentText()
        for y, h, label, only in self._labels[page]:
            if only in (None, source):
                text(p, (LEFT, y, 170, h), label, 32, AMBER)
        if page == "data":
            fill(p, 270, 308, 722, 2, AMBER)
            text(p, (LEFT, 318, 170, 40), "STATUS", 32, AMBER)
            wrapped(p, (CTRL, 322, CTRL_W, 100), self._obd_status_lbl.text or "—", 28, WHITE)
        elif page == "display":
            text(p, (LEFT, 444, 700, 40), "Save, then restart the app to change the layout.", 28, GREY)
        else:
            text(p, (LEFT, 86, 170, 58), "PI TEMP", 32, AMBER)
            t = pi_temperature()
            text(p, (CTRL, 86, 400, 58), "N/A" if t is None else f"{t:.0f} °C", 60, WHITE, bold=True)
            text(p, (LEFT, 356, 170, 44), "LOG FILE", 32, AMBER)
            text(p, (CTRL, 356, CTRL_W, 44), diag.LOG_FILE, 26, WHITE, elide=True)

    # ── actions ────────────────────────────────────────────────────
    def _save_pressed(self):
        self._save_all()
        self._note = "SETTINGS SAVED"
        self.update()

    def _save_all(self):
        self._store_data_settings()
        self.state.set("debug",   "verbose",        self._verbose_cb.isChecked())
        self.state.set("display", "layout",         self._layout.currentText())
        self.state.set("display", "fullscreen",     self._fullscreen_cb.isChecked())
        self.state.set("startup", "default_screen", self._default_screen.currentText())
        self.state.set("startup", "fullscreen",     self._boot_fullscreen.isChecked())
        self.state.save_config()

    def _obd_scan(self):
        super()._obd_scan()
        names = self.state.data.supported_command_names() if self.state.data else []
        if names:
            log.info("supported commands: %s", ", ".join(names))
            self._obd_status_lbl.setText(f"SCAN: {len(names)} commands supported. "
                                         "The list is in the log file (System page).")

    # Update: setup/update.sh fetches the new version from GitHub and prints
    # one result line. When something changed, the app restarts itself.
    def _update_app(self):
        if shutil.which("systemctl") is None:
            return self._show_note("ONLY WORKS ON THE PI")
        if self._updater is not None:
            return
        self._show_note("LOOKING FOR AN UPDATE")
        self._updater = QProcess(self)
        self._updater.finished.connect(self._update_done)
        self._updater.start("bash", [os.path.join(SETUP, "update.sh")])

    def _update_done(self, *_):
        out = bytes(self._updater.readAllStandardOutput()).decode(errors="replace").strip()
        err = bytes(self._updater.readAllStandardError()).decode(errors="replace").strip()
        self._updater.deleteLater()
        self._updater = None
        result = out.splitlines()[-1] if out else "UPDATE FAILED"
        log.info("update: %s %s", result, err)
        self._show_note(result)
        if result.startswith("UPDATED"):
            QTimer.singleShot(1500, self._restart_app)

    def _restart_app(self):
        QProcess.startDetached("bash", [os.path.join(SETUP, "restart.sh"), str(os.getpid())])
        QApplication.quit()

    def _show_note(self, note):
        self._note = note
        self.update()

    def _power(self, action):
        self._save_all()
        if shutil.which("systemctl") is None:
            self._note = "ONLY WORKS ON THE PI"
            self.update()
            return
        subprocess.Popen(["systemctl", action])      # returns at once, no password prompt

    def _reboot(self):
        self._power("reboot")

    def _shutdown(self):
        self._power("poweroff")
