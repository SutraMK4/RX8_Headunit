"""
core/bt_audio.py
----------------
Phone audio on the Pi: the phone plays over Bluetooth to the Pi, and the Pi
plays it on its current output (HDMI, then the display's headphone jack).

PipeWire moves the sound by itself. This module only reads and controls it:
  - BlueZ over D-Bus through `busctl`  -> phones, song, play / pause / skip
  - WirePlumber through `wpctl`        -> volume and mute
  - `bluetoothctl` in a pseudo terminal -> pairing a new phone

Everything slow runs in a background thread. The UI gets `changed` with a
plain dict (see EMPTY). On a PC without these tools, available is False.
"""

import json
import logging
import re
import shutil
import subprocess
import threading
import time

from PyQt5.QtCore import QObject, pyqtSignal

from core.diagnostics import record_error

log = logging.getLogger("rx8.bt_audio")

AUDIO_SOURCE_UUID = "0000110a"      # a device that can send music: a phone
SINK = "@DEFAULT_AUDIO_SINK@"
PAIRING_SECONDS = 120
RECONNECT_SECONDS = 120             # after start, look for a known phone this long
RECONNECT_EVERY = 15

EMPTY = {"available": False, "bluetooth": False, "name": "", "phones": [], "player": None,
         "volume": None, "muted": False, "pairing": 0, "code": "", "busy": "", "message": ""}


def run(args, timeout=4):
    """stdout, or None when the command failed."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def unwrap(value):
    """busctl's JSON wraps every variant as {"type": .., "data": ..}."""
    if isinstance(value, dict):
        if set(value) == {"type", "data"}:
            return unwrap(value["data"])
        return {k: unwrap(v) for k, v in value.items()}
    if isinstance(value, list):
        return [unwrap(v) for v in value]
    return value


def parse_objects(text):
    """GetManagedObjects reply -> (adapter or None, phones, player or None)."""
    try:
        objects = unwrap(json.loads(text)["data"][0])
    except (ValueError, KeyError, IndexError, TypeError):
        return None, [], None
    adapter, phones, players = None, [], []
    for path, interfaces in sorted(objects.items()):
        a = interfaces.get("org.bluez.Adapter1")
        if a is not None and adapter is None:
            adapter = {"path": path, "name": a.get("Alias", ""), "powered": a.get("Powered", False)}
        d = interfaces.get("org.bluez.Device1")
        if d is not None and d.get("Paired") and any(
                u.lower().startswith(AUDIO_SOURCE_UUID) for u in d.get("UUIDs", [])):
            phones.append({"path": path, "name": d.get("Alias") or d.get("Address", ""),
                           "connected": d.get("Connected", False),
                           "trusted": d.get("Trusted", False)})
        m = interfaces.get("org.bluez.MediaPlayer1")
        if m is not None:
            t = m.get("Track") or {}
            players.append({"path": path, "status": m.get("Status", "stopped"),
                            "title": t.get("Title", ""), "artist": t.get("Artist", ""),
                            "album": t.get("Album", ""), "duration": t.get("Duration", 0),
                            "position": m.get("Position", 0)})
    players.sort(key=lambda p: p["status"] != "playing")        # a playing one first
    phones.sort(key=lambda p: (not p["connected"], p["name"].lower()))
    return adapter, phones, players[0] if players else None


class Pairing:
    """bluetoothctl as pairing agent. Only alive while the user asked to pair,
    and a phone is accepted only after a tap on CONFIRM."""

    CODE = re.compile(r"Confirm passkey (\d+) \(yes/no\)")
    ACCEPT = re.compile(r"Accept pairing \(yes/no\)")
    SERVICE = re.compile(r"Authorize service [^\r\n]*\(yes/no\)")
    ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|[\x01\x02]")

    def __init__(self, on_change):
        import os
        import pty
        self._os, self._on_change = os, on_change
        self.code, self._confirmed = "", False      # code: digits, or "?" without one
        self.until = time.monotonic() + PAIRING_SECONDS
        self._fd, child = pty.openpty()
        self._proc = subprocess.Popen(["bluetoothctl", "--agent", "DisplayYesNo"],
                                      stdin=child, stdout=child, stderr=child, close_fds=True)
        os.close(child)
        threading.Thread(target=self._read, daemon=True).start()
        for line in ("default-agent", "pairable on", "discoverable on"):
            time.sleep(0.3)
            self._send(line)

    def _send(self, line):
        try:
            self._os.write(self._fd, (line + "\n").encode())
        except OSError:
            pass

    def _read(self):
        buffer = ""
        while True:
            try:
                data = self._os.read(self._fd, 4096)
            except OSError:
                return
            if not data:
                return
            buffer = (buffer + self.ANSI.sub("", data.decode(errors="replace")))[-2000:]
            code = self.CODE.search(buffer)
            if code or self.ACCEPT.search(buffer):
                self.code, buffer = (code.group(1) if code else "?"), ""
                self._on_change()
            elif self.SERVICE.search(buffer):
                buffer = ""
                self._send("yes" if self._confirmed else "no")

    def confirm(self):
        if self.code:
            self.code, self._confirmed = "", True
            self._send("yes")
            self.until = min(self.until, time.monotonic() + 30)

    @property
    def left(self):
        return max(0, int(self.until - time.monotonic()))

    def close(self):
        if self.code:
            self._send("no")
        self._send("discoverable off")
        time.sleep(0.3)
        self._proc.terminate()
        try:
            self._proc.wait(2)
        except subprocess.TimeoutExpired:
            self._proc.kill()
        self._os.close(self._fd)


class BluetoothAudio(QObject):
    changed = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = dict(EMPTY)
        self.available = all(shutil.which(t) for t in ("busctl", "wpctl", "bluetoothctl"))
        self._jobs, self._lock = [], threading.Lock()
        self._volume = None                 # newest wish; older ones are skipped
        self._wake, self._stop = threading.Event(), False
        self._fast = False
        self._pairing, self._known = None, set()
        self._link, self._link_name, self._link_quiet = None, "", False
        self._message, self._message_until = "", 0
        self._reconnect_until = self._next_try = 0
        self._thread = None

    # ── called from the UI ─────────────────────────────────────────
    def start(self):
        if self.available and self._thread is None:
            self._reconnect_until = time.monotonic() + RECONNECT_SECONDS
            self._thread = threading.Thread(target=self._loop, name="bt-audio", daemon=True)
            self._thread.start()

    def shutdown(self):
        self._stop = True
        self._wake.set()
        if self._thread is not None:
            self._thread.join(4)

    def set_active(self, on):
        """Refresh every second while the audio screen is open, else every 5 s."""
        self._fast = on
        self._wake.set()

    def _do(self, job, *args):
        with self._lock:
            self._jobs.append((job, args))
        self._wake.set()

    def play_pause(self):
        p = self.state["player"]
        if p:
            self._do(self._player, p["path"], "Pause" if p["status"] == "playing" else "Play")

    def next(self):
        if self.state["player"]:
            self._do(self._player, self.state["player"]["path"], "Next")

    def previous(self):
        if self.state["player"]:
            self._do(self._player, self.state["player"]["path"], "Previous")

    def set_volume(self, percent):
        self._volume = max(0, min(100, int(percent)))
        self._wake.set()

    def toggle_mute(self):
        self._do(run, ["wpctl", "set-mute", SINK, "toggle"])

    def connect_phone(self, path, name):
        self._reconnect_until = 0
        self._do(self._connect, path, name, False)

    def disconnect_phone(self, path):
        self._reconnect_until = 0
        self._do(self._device, path, "Disconnect")

    def start_pairing(self):
        self._reconnect_until = 0
        self._do(self._open_pairing)

    def confirm_pairing(self):
        if self._pairing is not None:
            self._pairing.confirm()
            self._wake.set()

    def cancel_pairing(self):
        self._do(self._close_pairing)

    # ── background thread ──────────────────────────────────────────
    def _loop(self):
        while not self._stop:
            self._wake.clear()
            try:
                self._work()
            except Exception as e:                      # never let the thread die
                record_error("bt_audio.loop", e)
            if not self._jobs and self._volume is None:
                busy = self._fast or self._pairing or self._link
                self._wake.wait(1 if busy else 5)
        self._close_pairing()
        if self._link is not None:
            self._link.terminate()

    def _work(self):
        with self._lock:
            jobs, self._jobs = self._jobs, []
        for job, args in jobs:
            job(*args)
        wish, self._volume = self._volume, None
        if wish is not None:
            run(["wpctl", "set-volume", SINK, f"{wish}%"])
        self._refresh()

    def _refresh(self):
        reply = run(["busctl", "--system", "--json=short", "call", "org.bluez", "/",
                     "org.freedesktop.DBus.ObjectManager", "GetManagedObjects"])
        adapter, phones, player = parse_objects(reply) if reply else (None, [], None)
        connected = any(p["connected"] for p in phones)
        self._check_link()
        self._check_pairing(phones)
        self._auto_reconnect(phones, connected)

        volume, muted = None, False
        m = re.search(r"Volume:\s*([\d.]+)(.*)", run(["wpctl", "get-volume", SINK]) or "")
        if m:
            volume, muted = round(float(m.group(1)) * 100), "MUTED" in m.group(2)
        if volume is not None and self._volume is not None:
            volume = self._volume           # a newer tap is waiting: do not jump back
        if self._message and time.monotonic() > self._message_until:
            self._message = ""
        pairing = self._pairing
        self.state = {
            "available": True, "bluetooth": bool(adapter and adapter["powered"]),
            "name": adapter["name"] if adapter else "", "phones": phones,
            "player": player if connected else None, "volume": volume, "muted": muted,
            "pairing": pairing.left if pairing else 0, "code": pairing.code if pairing else "",
            "busy": self._link_name if self._link and not self._link_quiet else "",
            "message": self._message}
        self.changed.emit(self.state)

    def _say(self, message):
        self._message, self._message_until = message, time.monotonic() + 6

    def _player(self, path, method):
        if run(["busctl", "--system", "call", "org.bluez", path,
                "org.bluez.MediaPlayer1", method]) is None:
            self._say("PHONE DID NOT ANSWER")
        time.sleep(0.15)                    # the phone needs a moment to report back

    @staticmethod
    def _device(path, method):
        run(["busctl", "--system", "call", "org.bluez", path, "org.bluez.Device1", method], 8)

    def _connect(self, path, name, quiet):
        """Runs beside the loop: an absent phone takes many seconds to time out."""
        if self._link is None:
            self._link = subprocess.Popen(
                ["busctl", "--system", "--timeout=20", "call", "org.bluez", path,
                 "org.bluez.Device1", "Connect"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._link_name, self._link_quiet = name, quiet

    def _check_link(self):
        if self._link is not None and self._link.poll() is not None:
            if self._link.returncode and not self._link_quiet:
                self._say(f"{self._link_name}: NOT REACHABLE")
            self._link = None

    def _auto_reconnect(self, phones, connected):
        now = time.monotonic()
        if connected:
            self._reconnect_until = 0
        elif phones and now < self._reconnect_until and now >= self._next_try and not self._link:
            phone = phones[int(now // RECONNECT_EVERY) % len(phones)]
            self._next_try = now + RECONNECT_EVERY
            self._connect(phone["path"], phone["name"], True)

    # ── pairing ────────────────────────────────────────────────────
    def _open_pairing(self):
        if self._pairing is None:
            _, phones, _ = parse_objects(run(
                ["busctl", "--system", "--json=short", "call", "org.bluez", "/",
                 "org.freedesktop.DBus.ObjectManager", "GetManagedObjects"]) or "")
            self._known = {p["path"] for p in phones}
            self._message = ""
            self._pairing = Pairing(self._wake.set)

    def _close_pairing(self):
        if self._pairing is not None:
            pairing, self._pairing = self._pairing, None
            pairing.close()

    def _check_pairing(self, phones):
        if self._pairing is None:
            return
        for p in phones:
            if p["path"] not in self._known:
                # Trusted = may reconnect later without asking
                run(["busctl", "--system", "set-property", "org.bluez", p["path"],
                     "org.bluez.Device1", "Trusted", "b", "true"])
                log.info("paired a new phone")
                self._say(f"{p['name']}: PAIRED")
                self._close_pairing()
                return
        if self._pairing.left == 0:
            self._close_pairing()
