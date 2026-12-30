#!/usr/bin/env bash
# Clean shutdown when the ignition goes off. Run once, with the signal wired
# and the ignition ON (or, on the desk, a jumper wire between pins 9 and 11):
#     bash setup/install_ignition.sh
# Undo: sudo systemctl disable --now rx8-ignition
#       and remove the line gpio=27=op,dh from /boot/firmware/config.txt
set -euo pipefail
APP="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ "$(id -u)" -ne 0 ] || { echo "Run this without sudo."; exit 1; }

sudo apt-get install -y python3-gpiozero python3-lgpio
sudo apt-get install -y wlopm || echo "wlopm not available: the screen goes black, its light may stay on"

sudo systemctl stop rx8-ignition 2>/dev/null || true
if ! /usr/bin/python3 "$APP/setup/ignition.py" --check; then
    echo "The ignition signal reads OFF, so nothing was installed: the Pi would"
    echo "shut itself down. Switch the ignition on, or connect pins 9 and 11."
    exit 1
fi

# Root runs its own copy, so changing the repo cannot change what root runs
sudo install -m 755 -o root -g root "$APP/setup/ignition.py" /usr/local/sbin/rx8-ignition
sudo tee /etc/systemd/system/rx8-ignition.service > /dev/null <<'EOF'
[Unit]
Description=RX-8: clean shutdown when the ignition is off

[Service]
RuntimeDirectory=rx8-ignition
ExecStart=/usr/bin/python3 -u /usr/local/sbin/rx8-ignition
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF

# Needed for the wake alarm, and the Pi uses almost nothing when off
CONF="$(mktemp)"
sudo rpi-eeprom-config > "$CONF"
if ! grep -q '^POWER_OFF_ON_HALT=1' "$CONF" || ! grep -q '^WAKE_ON_GPIO=0' "$CONF"; then
    sed -i '/^POWER_OFF_ON_HALT=/d; /^WAKE_ON_GPIO=/d' "$CONF"
    printf '\n[all]\nPOWER_OFF_ON_HALT=1\nWAKE_ON_GPIO=0\n' >> "$CONF"
    sudo rpi-eeprom-config --apply "$CONF"
fi
rm -f "$CONF"

# Hold relay: GPIO27 high from the first seconds of the boot until the Pi is off
BOOTCONF=/boot/firmware/config.txt
grep -q '^gpio=27=op,dh' "$BOOTCONF" || printf '\n[all]\n# RX-8: hold relay\ngpio=27=op,dh\n' | sudo tee -a "$BOOTCONF" > /dev/null

# A frozen Pi would keep its own power on and drain the battery: restart it instead
sudo mkdir -p /etc/systemd/system.conf.d
printf '[Manager]\nRuntimeWatchdogSec=15\n' | sudo tee /etc/systemd/system.conf.d/rx8-watchdog.conf > /dev/null

sudo systemctl daemon-reload
sudo systemctl enable --now rx8-ignition
echo "Done. Now run: sudo reboot"
