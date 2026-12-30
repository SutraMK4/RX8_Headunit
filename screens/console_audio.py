"""
screens/console_audio.py
------------------------
Layout v3 audio screen: what the phone is playing, playback buttons, pairing of
phones and of the car radio's Bluetooth adapter, and the Pi's own volume.
Logic: core/bt_audio.py.

The factory radio keeps its own sources (FM, CD). This screen is only about
the sound that the Pi sends to it.
"""

from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QColor, QPolygonF
from PyQt5.QtWidgets import QApplication, QWidget

from core.bt_audio import BluetoothAudio
from screens.console_widgets import (AMBER, BLACK, GREEN, GREY, RED, SEG_OFF, WHITE, Button,
                                     ConsolePage, LevelBar, design_painter, fill, frame, header,
                                     text, wrapped)

ROWS = 3                            # known phones shown on the phone page


def clock_text(ms):
    s = max(0, int(ms)) // 1000
    return f"{s // 60}:{s % 60:02d}"


class IconButton(Button):
    """previous / play / pause / next, drawn instead of written."""

    def paintEvent(self, _event):
        p, w, h = design_painter(self)
        solid = self.solid != self.isDown()
        fill(p, 0, 0, w, h, self.colour if solid else BLACK)
        if not solid:
            frame(p, 0, 0, w, h, self.colour)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(BLACK if solid else self.colour))
        cx, cy, r, icon = w / 2, h / 2, 24, self.text()

        def triangle(x, d):
            p.drawPolygon(QPolygonF([QPointF(x - d * r * 0.7, cy - r), QPointF(x + d * r * 0.7, cy),
                                     QPointF(x - d * r * 0.7, cy + r)]))
        if icon == "play":
            triangle(cx + 3, 1)
        elif icon == "pause":
            p.drawRect(int(cx - 20), int(cy - r), 14, 2 * r)
            p.drawRect(int(cx + 6), int(cy - r), 14, 2 * r)
        else:
            d = 1 if icon == "next" else -1
            triangle(cx - d * 18, d)
            triangle(cx + d * 14, d)
            p.drawRect(int(cx + d * 34 - 3), int(cy - r), 6, 2 * r)


class ConsoleAudioScreen(ConsolePage, QWidget):
    def __init__(self, state, main_window):
        super().__init__()
        self.audio = BluetoothAudio(self)
        self.s = self.audio.state
        self._phone_page = self._radio_page = False
        self._phones = []                   # what the rows show: phones or radios

        # playing page
        self.prev = self.place(IconButton("previous"), 32, 400, 180, 100)
        self.play = self.place(IconButton("play", GREEN, solid=True), 222, 400, 200, 100)
        self.next = self.place(IconButton("next"), 432, 400, 180, 100)
        for b, name, slot in ((self.prev, "Previous song", self.audio.previous),
                              (self.play, "Play or pause", self.audio.play_pause),
                              (self.next, "Next song", self.audio.next)):
            b.setAccessibleName(name)
            b.triggered.connect(slot)
        self.switch = self.place(Button("PHONES", px=30), 452, 82, 160, 54)
        self.switch.triggered.connect(self._switch_page)

        # phone page
        self.rows = []
        for i in range(ROWS):
            b = self.place(Button("CONNECT", px=30), 432, 150 + i * 76, 180, 64)
            b.triggered.connect(lambda n=i: self._row_pressed(n))
            self.rows.append(b)
        self.pair = self.place(Button("PAIR NEW PHONE", GREEN, solid=True, px=36), 32, 400, 285, 100)
        self.pair.triggered.connect(self.audio.start_pairing)
        self.radio = self.place(Button("CAR RADIO", px=36), 327, 400, 285, 100)
        self.radio.triggered.connect(self._open_radio_page)
        self.search = self.place(Button("SEARCH", GREEN, solid=True, px=38), 32, 400, 580, 100)
        self.search.triggered.connect(self.audio.start_search)
        self.confirm = self.place(Button("CODE MATCHES", GREEN, solid=True, px=38), 32, 400, 380, 100)
        self.confirm.triggered.connect(self.audio.confirm_pairing)
        self.cancel = self.place(Button("CANCEL", RED, px=38), 422, 400, 190, 100)
        self.cancel.triggered.connect(self.audio.cancel_pairing)

        # volume
        self.level = self.place(LevelBar(0), 662, 252, 330, 60)
        self.level.changed.connect(self._volume_moved)
        self._from_system = False
        self.steps = []
        for label, x, step in (("−", 662, -5), ("+", 832, 5)):
            b = self.place(Button(label, px=70), x, 324, 160, 86)
            b.setAutoRepeat(True)
            b.setAccessibleName("Volume down" if step < 0 else "Volume up")
            b.triggered.connect(lambda s=step: self.level.setValue(self.level.value() + s))
            self.steps.append(b)
        self.mute = self.place(Button("MUTE", px=38), 662, 422, 330, 78)
        self.mute.triggered.connect(self.audio.toggle_mute)

        self.audio.changed.connect(self._on_changed)
        QApplication.instance().aboutToQuit.connect(self.audio.shutdown)
        self.audio.start()
        self._arrange()

    # ── state ──────────────────────────────────────────────────────
    def showEvent(self, event):
        super().showEvent(event)
        self.audio.set_active(True)

    def hideEvent(self, event):
        self.audio.set_active(False)
        super().hideEvent(event)

    def _on_changed(self, state):
        was_pairing, self.s = self.s["pairing"], state
        if was_pairing and not state["pairing"] and any(p["connected"] for p in state["phones"]):
            self._phone_page = False                 # paired and connected: show the music
        if state["volume"] is not None and not self.level.held():
            self._from_system = True
            self.level.setValue(state["volume"])
            self._from_system = False
        self._arrange()

    def _volume_moved(self, value):
        if not self._from_system:
            self.audio.set_volume(value)
        self.update()

    def _open_radio_page(self):
        self._radio_page = True
        if not any(r["paired"] for r in self.s["radios"]):
            self.audio.start_search()
        self._arrange()

    def _switch_page(self):
        if self._radio_page:                         # BACK: to the phones
            self._radio_page = False
            self.audio.stop_search()
        else:
            self._phone_page = not self._phone_page
        self._arrange()

    def _row_pressed(self, i):
        if i < len(self._phones):
            p = self._phones[i]
            if p["connected"]:
                self.audio.disconnect_phone(p["path"])
            elif self._radio_page:
                self.audio.connect_radio(p)
            else:
                self.audio.connect_phone(p["path"], p["name"])

    def connected_phone(self):
        return next((p["name"] for p in self.s["phones"] if p["connected"]), None)

    def summary(self):
        """Status for the home screen: (text, colour)."""
        name = self.connected_phone()
        if not self.s["available"] or name is None:
            return "NO PHONE", GREY
        player = self.s["player"]
        return ("PLAYING", GREEN) if player and player["status"] == "playing" else ("PHONE CONNECTED", AMBER)

    def _arrange(self):
        """Show the buttons that make sense in this state."""
        s, name = self.s, self.connected_phone()
        pairing, code = s["pairing"] > 0, bool(s["code"])
        phones_view = self._phone_page or name is None or self._radio_page
        radio = self._radio_page
        self._phones = s["radios" if radio else "phones"][:ROWS]
        for b in (self.prev, self.play, self.next):
            b.setVisible(not phones_view and s["player"] is not None)
        playing = s["player"] is not None and s["player"]["status"] == "playing"
        self.play.setText("pause" if playing else "play")
        self.switch.setVisible((name is not None and not pairing) or radio)
        self.switch.setText("BACK" if phones_view else "PHONES")
        for i, b in enumerate(self.rows):
            b.setVisible(phones_view and not pairing and i < len(self._phones))
            if i < len(self._phones):
                on = self._phones[i]["connected"]
                b.setText("DISCONNECT" if on else "CONNECT")
        for b in (self.pair, self.radio):
            b.setVisible(phones_view and not radio and not pairing and s["bluetooth"])
        self.search.setVisible(radio and s["bluetooth"] and not s["busy"])
        self.search.setText(f"SEARCHING {s['searching']} S" if s["searching"] else "SEARCH")
        self.confirm.setVisible(phones_view and not radio and code)
        self.cancel.setVisible(phones_view and not radio and pairing)
        for w in (self.level, self.mute, *self.steps):
            w.setVisible(s["volume"] is not None)
        self.mute.colour = RED if s["muted"] else AMBER
        self.mute.solid = s["muted"]
        self.mute.setText("MUTED" if s["muted"] else "MUTE")
        self.update()

    # ── drawing ────────────────────────────────────────────────────
    def draw(self, p):
        s, name = self.s, self.connected_phone()
        if s["message"]:
            status, colour = s["message"], AMBER
        elif s["busy"]:
            status, colour = f"CONNECTING {s['busy']}", AMBER
        elif name:
            status, colour = name, GREEN
        else:
            status, colour = "NO PHONE", GREY
        header(p, "AUDIO", "", status.upper()[:34], colour)
        frame(p, 12, 68, 620, 452, AMBER)
        frame(p, 642, 68, 370, 452, AMBER)
        if self._radio_page:
            self._draw_radios(p)
        elif self._phone_page or name is None:
            self._draw_phones(p)
        else:
            self._draw_song(p)
        text(p, (662, 76, 130, 40), "VOLUME", 32, AMBER)
        text(p, (792, 76, 200, 40), "TO CAR RADIO" if s["radio"] else "TO DISPLAY", 26,
             GREEN if s["radio"] else GREY, Qt.AlignRight)
        if s["volume"] is None:
            wrapped(p, (662, 130, 330, 200), "No sound output found.", 30, GREY)
        else:
            text(p, (660, 114, 260, 130), str(self.level.value()), 150,
                 GREY if s["muted"] else WHITE, bold=True)
            text(p, (892, 184, 100, 50), "%", 44, AMBER, Qt.AlignRight)

    def _draw_song(self, p):
        song = self.s["player"]
        text(p, (32, 88, 300, 40), "NOW PLAYING", 32, AMBER)
        if song is None:
            wrapped(p, (32, 170, 580, 150), "Connected. Start music on your phone.", 40, WHITE)
            return
        text(p, (30, 150, 582, 84), song["title"] or "UNKNOWN TITLE", 72, WHITE, bold=True, elide=True)
        text(p, (32, 238, 580, 48), song["artist"], 42, AMBER, elide=True)
        text(p, (32, 286, 580, 36), song["album"], 30, GREY, elide=True)
        if song["duration"]:
            done = max(0.0, min(1.0, song["position"] / song["duration"]))
            text(p, (32, 330, 200, 30), clock_text(song["position"]), 26, AMBER)
            text(p, (412, 330, 200, 30), clock_text(song["duration"]), 26, AMBER, Qt.AlignRight)
            fill(p, 32, 366, 580, 12, SEG_OFF)
            fill(p, 32, 366, 580 * done, 12, AMBER)

    def _draw_phones(self, p):
        s = self.s
        text(p, (32, 88, 300, 40), "PAIR PHONE" if s["pairing"] else "PHONES", 32, AMBER)
        if not s["available"]:
            wrapped(p, (32, 170, 580, 150), "Phone audio only works on the Pi.", 40, WHITE)
        elif not s["bluetooth"]:
            wrapped(p, (32, 170, 580, 150), "Bluetooth is off.", 40, WHITE)
        elif s["code"]:
            text(p, (32, 150, 580, 44), "Same code on your phone?" if s["code"] != "?"
                 else "A phone wants to pair.", 36, WHITE)
            text(p, (30, 210, 580, 140), s["code"] if s["code"] != "?" else "", 150, AMBER, bold=True)
        elif s["pairing"]:
            text(p, (32, 150, 580, 44), "On your phone, open Bluetooth and choose", 34, WHITE)
            text(p, (30, 204, 580, 90), s["name"], 76, AMBER, bold=True, elide=True)
            text(p, (32, 310, 580, 40), f"Visible for {s['pairing']} s", 32, GREY)
        elif not self._phones:
            wrapped(p, (32, 170, 580, 150), "No phone paired yet.", 40, WHITE)
        self._draw_rows(p)

    def _draw_radios(self, p):
        text(p, (32, 88, 300, 40), "CAR RADIO", 32, AMBER)
        if not self._phones:
            wrapped(p, (32, 150, 580, 230), "Set the car radio to its Bluetooth input. Turn Bluetooth "
                    "off on phones that know the radio. Then tap SEARCH.", 36, WHITE)
        self._draw_rows(p)

    def _draw_rows(self, p):
        for i, phone in enumerate(self._phones):
            if self._radio_page or not self.s["pairing"]:
                text(p, (32, 150 + i * 76, 385, 64), phone["name"], 40,
                     GREEN if phone["connected"] else WHITE, elide=True)
