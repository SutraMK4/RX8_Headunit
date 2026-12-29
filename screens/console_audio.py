"""
screens/console_audio.py
------------------------
Layout v3 audio screen: source and volume.

Like the v1 screen, both only store your choice: nothing is connected to
the amplifier yet, and the screen says so. When audio output exists, hook
it into _apply() and set CONNECTED = True. Play / skip buttons come back
together with a player that can use them.
"""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QWidget

from screens.console_widgets import (AMBER, GREEN, GREY, WHITE, Button, Choice, ConsolePage,
                                     LevelBar, fill, frame, header, text)

CONNECTED = False
SOURCES = [("aux", "AUX"), ("usb", "USB"), ("bluetooth", "BLUETOOTH"),
           ("fm radio", "FM RADIO"), ("android auto", "ANDROID AUTO")]


class ConsoleAudioScreen(ConsolePage, QWidget):
    def __init__(self, state, main_window):
        super().__init__()
        self.state = state
        self.source = self.place(
            Choice(SOURCES, state.get("audio", "source", default="aux").lower(), px=42, columns=1),
            32, 124, 432, 378)
        self.source.changed.connect(self._set_source)

        self.level = self.place(LevelBar(state.get("audio", "default_volume", default=50)),
                                514, 290, 478, 90)
        self.level.changed.connect(self._set_volume)
        self.level.released.connect(state.save_config)
        for label, x, step in (("−", 514, -5), ("+", 758, 5)):
            b = self.place(Button(label, px=70), x, 400, 234, 100)
            b.setAutoRepeat(True)
            b.setAccessibleName("Volume down" if step < 0 else "Volume up")
            b.triggered.connect(lambda s=step: self.level.setValue(self.level.value() + s))
            b.released.connect(state.save_config)

    def _set_source(self, source):
        self.state.set("audio", "source", source)
        self.state.save_config()
        self._apply()

    def _set_volume(self, value):
        self.state.set("audio", "default_volume", value)
        self._apply()

    def _apply(self):
        # TODO: switch the source / set the volume on the real audio output
        self.update()

    def draw(self, p):
        header(p, "AUDIO", "BOSE", "CONNECTED" if CONNECTED else "NO OUTPUT CONNECTED",
               GREEN if CONNECTED else GREY)
        frame(p, 12, 68, 472, 452, AMBER)
        text(p, (32, 76, 300, 40), "SOURCE", 32, AMBER)
        frame(p, 494, 68, 518, 452, AMBER)
        text(p, (514, 76, 300, 40), "VOLUME", 32, AMBER)
        text(p, (512, 116, 400, 160), str(self.level.value()), 190, WHITE, bold=True)
        text(p, (832, 224, 160, 50), "%", 44, AMBER, Qt.AlignRight)
