"""
screens/main_window.py
-----------------------
Root window. Contains the bottom navigation bar and a QStackedWidget
that holds all screens. This is the only window — screens swap in/out.
"""

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QStackedWidget, QLabel
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont

from core import theme
from core.diagnostics import timed
from screens.home_screen import HomeScreen
from screens.gauge_screen import GaugeScreen
from screens.navigation_screen import NavigationScreen
from screens.audio_screen import AudioScreen
from screens.settings_screen import SettingsScreen


def timed_switch(fn):
    def wrapper(self, name):
        with timed(f"ui.switch_screen.{name}"):
            return fn(self, name)
    return wrapper


class MainWindow(QMainWindow):
    def __init__(self, state):
        super().__init__()
        self.state = state
        self.setWindowTitle("RX-8 Head Unit")
        self.setStyleSheet(theme.GLOBAL_STYLESHEET)

        # ── Root layout ────────────────────────────────────────────
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ── Screen stack ───────────────────────────────────────────
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, stretch=1)

        # ── Bottom nav bar ─────────────────────────────────────────
        # Layout v1 (original), v2 ("Night drive", from Figma), v3 ("Ops console")
        self.layout_version = state.get("display", "layout", default="v1")
        if self.layout_version == "v2":
            from screens.v2_widgets import NavBarV2
            self.nav_bar = NavBarV2(self)
        elif self.layout_version == "v3":
            from screens.console_screen import ConsoleNavBar
            self.nav_bar = ConsoleNavBar(self)
        else:
            self.nav_bar = NavBar(self)
        layout.addWidget(self.nav_bar)

        # ── Screens ────────────────────────────────────────────────
        self.screens = {}
        if self.layout_version == "v2":
            from screens.home_screen_v2 import HomeScreenV2 as home_cls
        else:
            home_cls = HomeScreen
        gauge_cls, map_cls = GaugeScreen, NavigationScreen
        audio_cls, settings_cls = AudioScreen, SettingsScreen
        if self.layout_version == "v3":
            from screens.console_audio import ConsoleAudioScreen as audio_cls
            from screens.console_home import ConsoleHomeScreen as home_cls
            from screens.console_map import ConsoleMapScreen as map_cls
            from screens.console_screen import ConsoleGaugeScreen as gauge_cls
            from screens.console_settings import ConsoleSettingsScreen as settings_cls
        for name, cls in (("home",       home_cls),
                          ("gauges",     gauge_cls),
                          ("navigation", map_cls),
                          ("audio",      audio_cls),
                          ("settings",   settings_cls)):
            with timed(f"startup.screen.{name}", slow_ms=None):
                self._add_screen(name, cls(state, self))
        self._debug_panel = None
        from core.key_off import KeyOffCover
        self.key_off = KeyOffCover()

        # ── Boot to configured default screen ──────────────────────
        start = state.config.get("startup", {}).get("default_screen", "home")
        self.switch_screen(start)

        # ── Clock timer (used by nav bar) ──────────────────────────
        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self.nav_bar.update_clock)
        self._clock_timer.start()

    def _add_screen(self, name, widget):
        self.screens[name] = widget
        self.stack.addWidget(widget)

    def open_debug_panel(self):
        from screens.debug_panel import DebugPanel
        if self._debug_panel is None:
            self._debug_panel = DebugPanel(self)
        self._debug_panel.show()
        self._debug_panel.raise_()
        self._debug_panel.activateWindow()

    @timed_switch
    def switch_screen(self, name):
        if name in self.screens:
            self.stack.setCurrentWidget(self.screens[name])
            self.state.current_screen = name
            self.nav_bar.set_active(name)

    # ── Keyboard shortcuts ─────────────────────────────────────────
    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Escape:
            self.switch_screen("home")
        elif key == Qt.Key_F:
            self.showNormal() if self.isFullScreen() else self.showFullScreen()
        elif key == Qt.Key_1:
            self.switch_screen("home")
        elif key == Qt.Key_2:
            self.switch_screen("gauges")
        elif key == Qt.Key_3:
            self.switch_screen("navigation")
        elif key == Qt.Key_4:
            self.switch_screen("audio")
        elif key == Qt.Key_5:
            self.switch_screen("settings")
        elif key == Qt.Key_D:
            self.open_debug_panel()
        super().keyPressEvent(event)


# ──────────────────────────────────────────────────────────────────
#  Navigation bar
# ──────────────────────────────────────────────────────────────────
class NavBar(QWidget):
    NAV_ITEMS = [
        ("home",       "⌂  HOME"),
        ("gauges",     "◎  GAUGES"),
        ("navigation", "⊕  NAV"),
        ("audio",      "♪  AUDIO"),
        ("settings",   "⚙  SETTINGS"),
    ]

    def __init__(self, main_window):
        super().__init__(main_window)
        self.main_window = main_window
        self.setFixedHeight(theme.NAV_BAR_HEIGHT)
        self.setStyleSheet(f"background-color: {theme.BG_SECONDARY}; border-top: 1px solid {theme.BORDER};")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(4)

        self._buttons = {}
        for screen_name, label in self.NAV_ITEMS:
            btn = QPushButton(label)
            btn.setFixedHeight(theme.NAV_BAR_HEIGHT - 12)
            btn.setStyleSheet(theme.nav_button_style(active=False))
            btn.clicked.connect(lambda _, s=screen_name: main_window.switch_screen(s))
            layout.addWidget(btn)
            self._buttons[screen_name] = btn

        # Clock on the right
        layout.addStretch()
        self._clock_label = QLabel("")
        self._clock_label.setStyleSheet(f"color: {theme.TEXT_SECONDARY}; font-size: {theme.FONT_SIZE_SM}pt;")
        layout.addWidget(self._clock_label)
        self.update_clock()

    def set_active(self, screen_name):
        for name, btn in self._buttons.items():
            btn.setStyleSheet(theme.nav_button_style(active=(name == screen_name)))

    def update_clock(self):
        from datetime import datetime
        self._clock_label.setText(datetime.now().strftime("%H:%M"))
