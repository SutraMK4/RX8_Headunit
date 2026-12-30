#!/usr/bin/env bash
# Right time in the car without internet: the clock is set from the GPS.
# Needs setup/install_gps.sh first. With internet, the time servers still help.
#     bash setup/install_clock.sh
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "Run this without sudo."; exit 1; }
systemctl is-enabled --quiet gpsd.service || { echo "Run setup/install_gps.sh first."; exit 1; }

sudo apt-get install -y chrony          # replaces the Pi's internet-only time service
sudo tee /etc/chrony/conf.d/rx8-gps.conf > /dev/null <<'EOF'
# Written by the RX-8 head unit (setup/install_clock.sh)
# gpsd hands over the GPS time through shared memory. Good to about 0.1 s.
refclock SHM 0 refid GPS precision 1e-1 offset 0.1 delay 0.2
# (chrony's own settings let the first readings after the start set the clock at once)
EOF
sudo systemctl enable chrony
sudo systemctl restart chrony
echo
echo "Done. With a GPS fix, this shows a line '#* GPS' or '#+ GPS' after a minute:"
echo "    chronyc sources"
