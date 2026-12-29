#!/usr/bin/env bash
# Installs LIVI (https://github.com/f-io/LIVI, GPL-3.0) for Android Auto.
#     bash setup/install_android_auto.sh
# Runs LIVI's own installer without the parts that would fight the head unit:
# no autostart, no boot splash, no CarPlay chip.
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "Run this without sudo."; exit 1; }

sudo apt-get install -y curl wlrctl
SCRIPT="$(mktemp)"
trap 'rm -f "$SCRIPT"' EXIT
curl -fL https://raw.githubusercontent.com/f-io/LIVI/main/scripts/install/install.sh -o "$SCRIPT"
LIVI_CHANNEL=release LIVI_MFI=no LIVI_SPLASH=no LIVI_HDMI_PR=no bash "$SCRIPT" --desktop

# The head unit starts LIVI when it is needed
rm -f "$HOME/.config/autostart/LIVI.desktop"
[ -x "$HOME/LIVI/LIVI.AppImage" ] || { echo "LIVI was not installed."; exit 1; }
echo
echo "Done. Now run: sudo reboot"
