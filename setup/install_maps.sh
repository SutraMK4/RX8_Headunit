#!/usr/bin/env bash
# Installs Organic Maps (offline maps) from Flathub for the Map screen.
#     bash setup/install_maps.sh
set -euo pipefail
sudo apt-get install -y flatpak wlrctl      # wlrctl: switching back to the head unit
flatpak remote-add --user --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo
flatpak install --user -y flathub app.organicmaps.desktop
echo "Done. Tap CHECK AGAIN on the Map screen."
