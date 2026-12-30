#!/usr/bin/env python3
"""
setup/ignition.py
-----------------
Shuts the Pi down cleanly when the ignition is switched off. Runs as the
system service rx8-ignition, separate from the head unit, so it still works
when the head unit has crashed. Wiring and timing: docs/POWER_PLAN.md

Signal: an optocoupler pulls GPIO17 (pin 11) to GND while the ignition is on.
A broken wire therefore reads as "off".

Power: GPIO27 (pin 13) stays high for as long as the Pi runs and keeps the
hold relay closed. Once the Pi is fully off the pin drops, the relays open and
the power is cut. config.txt sets the pin early in the boot; this service sets
it again. Nothing here ever switches it off: the finished shutdown does.

    python3 setup/ignition.py --test      only show the signal, never shut down
"""

import argparse
import os
import subprocess
import time

PIN = 17
HOLD_PIN = 27
GRACE = 10          # s "off" before shutting down: bridges engine cranking
BOOT_GRACE = 300    # s when it was off since boot: leaves time to fix a wiring fault
WAKE_AFTER = 40     # s; must be longer than the shutdown takes (~15 s)
WAKEALARM = "/sys/class/rtc/rtc0/wakealarm"
STATE_FILE = "/run/rx8-ignition/state"      # read by core/key_off.py: screen dark at key off


class Watcher:
    """Decides when to shut down. No hardware in here, so it can be tested."""

    def __init__(self, now):
        self.seen_on = False
        self.off_since = now

    def update(self, on, now):
        """True once the Pi should shut down."""
        if on:
            self.seen_on, self.off_since = True, None
            return False
        if self.off_since is None:
            self.off_since = now
        return now - self.off_since >= (GRACE if self.seen_on else BOOT_GRACE)


def set_wake_alarm(path=WAKEALARM):
    """Ignition back on during the shutdown? Then the key keeps the main relay
    closed, the power never goes away and nothing would start the Pi again. This
    alarm does. Normally the power is cut and the alarm is lost with it."""
    try:
        for value in ("0", f"+{WAKE_AFTER}"):
            with open(path, "w") as f:
                f.write(value)
    except OSError as e:
        print(f"wake alarm not set: {e}", flush=True)


def write_state(on, path=STATE_FILE):
    try:
        with open(path, "w") as f:
            f.write("on" if on else "off")
    except OSError as e:
        print(f"state not written: {e}", flush=True)


def hold_power():
    """pinctrl only writes the pin and does not reserve it, so the pin keeps its
    level when this service is stopped during the shutdown."""
    try:
        subprocess.run(["pinctrl", "set", str(HOLD_PIN), "op", "dh"], check=True, timeout=5)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"hold pin not set: {e}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true", help="show the signal, never shut down")
    ap.add_argument("--check", action="store_true", help="exit code 0 when the ignition reads ON")
    args = ap.parse_args()

    from gpiozero import DigitalInputDevice
    signal = DigitalInputDevice(PIN, pull_up=True)      # active = pulled to GND
    if args.check:
        time.sleep(0.2)
        raise SystemExit(0 if signal.is_active else 1)

    if not args.test:
        hold_power()
    watcher, last = Watcher(time.monotonic()), None
    while True:
        on = bool(signal.is_active)
        if on != last:
            print("ignition", "ON" if on else "OFF", flush=True)
            last = on
            if not args.test and (on or watcher.seen_on):
                write_state(on)
        if watcher.update(on, time.monotonic()) and not args.test:
            print("shutting down", flush=True)
            # Off since boot = nobody is there: no alarm, or it would restart for ever
            if watcher.seen_on:
                set_wake_alarm()
            os.sync()
            subprocess.run(["systemctl", "poweroff"])
            return
        time.sleep(0.25)


if __name__ == "__main__":
    main()
