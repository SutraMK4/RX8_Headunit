#!/usr/bin/env python3
"""
setup/ignition.py
-----------------
Shuts the Pi down cleanly when the ignition is switched off. Runs as the
system service rx8-ignition, separate from the head unit, so it still works
when the head unit has crashed. Wiring and timing: docs/POWER_PLAN.md

Signal: an optocoupler pulls GPIO17 (pin 11) to GND while the ignition is on.
A broken wire therefore reads as "off".

    python3 setup/ignition.py --test      only show the signal, never shut down
"""

import argparse
import os
import subprocess
import time

PIN = 17
GRACE = 10          # s "off" before shutting down: bridges engine cranking
BOOT_GRACE = 300    # s when it was off since boot: leaves time to fix a wiring fault
WAKE_AFTER = 75     # s; must be longer than the delay relay (60 s)
WAKEALARM = "/sys/class/rtc/rtc0/wakealarm"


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
    """Ignition back on before the relay has cut the power? Then the power
    never goes away and nothing would start the Pi again. This alarm does. In
    the normal case the relay cuts first and the alarm is lost with it."""
    try:
        for value in ("0", f"+{WAKE_AFTER}"):
            with open(path, "w") as f:
                f.write(value)
    except OSError as e:
        print(f"wake alarm not set: {e}", flush=True)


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

    watcher, last = Watcher(time.monotonic()), None
    while True:
        on = bool(signal.is_active)
        if on != last:
            print("ignition", "ON" if on else "OFF", flush=True)
            last = on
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
