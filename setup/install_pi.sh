#!/usr/bin/env bash
# RX-8 head unit: one-time setup on a fresh Raspberry Pi OS (Trixie, 64-bit,
# with desktop). Safe to run again. Run as your normal user, not with sudo:
#     bash setup/install_pi.sh
set -euo pipefail

APP="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ "$(id -u)" -ne 0 ] || { echo "Run this without sudo."; exit 1; }
[ "$(uname -m)" = "aarch64" ] || echo "Note: expected aarch64, found $(uname -m)."

echo "== 1/5 System packages"
sudo apt-get update
sudo apt-get install -y git i2c-tools python3-venv python3-pyqt5 python3-pyqt5.qtsvg

echo "== 2/5 Python environment"
# PyQt5 comes from apt; the venv sees it through --system-site-packages
python3 -m venv --system-site-packages "$APP/.venv"
"$APP/.venv/bin/pip" install -r "$APP/requirements.txt"
"$APP/.venv/bin/python" -c "import PyQt5.QtSvg, obd, gpsd, smbus2; print('imports ok')"

echo "== 3/5 Serial (OBD) and I2C (oil sensors)"
sudo usermod -aG dialout,i2c "$USER"
sudo raspi-config nonint do_i2c 0

echo "== 4/5 Head unit settings"
"$APP/.venv/bin/python" - "$APP" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
from core.app_state import AppState, CONFIG_PATH
s = AppState()
s.set("display", "layout", "v3")
s.set("startup", "default_screen", "gauges")
s.set("startup", "fullscreen", True)
s.save_config()
print("saved", CONFIG_PATH)
PY

echo "== 5/5 Start with the desktop"
sudo raspi-config nonint do_boot_behaviour B4     # desktop, log in automatically
mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/rx8-headunit.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=RX-8 Head Unit
Exec=bash "$APP/setup/start.sh"
Terminal=false
EOF

echo
echo "Done. Now run: sudo reboot"
