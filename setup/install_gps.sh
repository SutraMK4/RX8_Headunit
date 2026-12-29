#!/usr/bin/env bash
# USB GPS receiver -> gpsd -> head unit, and -> geoclue -> Organic Maps.
# Plug the receiver in first, then:
#     bash setup/install_gps.sh
# Several serial adapters connected? Name it: bash setup/install_gps.sh /dev/serial/by-id/...
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "Run this without sudo."; exit 1; }

DEVICE="${1:-}"
# The GlobalSat BU-353-S4 shows up under the name of its USB chip: Prolific
if [ -z "$DEVICE" ]; then
    DEVICE="$(find /dev/serial/by-id -iname '*u-blox*' -o -iname '*gps*' -o -iname '*gnss*' \
              -o -iname '*prolific*' 2>/dev/null | head -n 1 || true)"
fi
if [ -z "$DEVICE" ] || [ ! -e "$DEVICE" ]; then
    echo "No GPS receiver found. Connected serial devices:"
    ls /dev/serial/by-id/ 2>/dev/null || echo "  (none)"
    echo "Is it one of these? Then run: bash setup/install_gps.sh /dev/serial/by-id/<name>"
    exit 1
fi
echo "GPS receiver: $DEVICE"

sudo apt-get install -y gpsd gpsd-clients geoclue-2.0 socat

echo "== gpsd"
sudo tee /etc/default/gpsd > /dev/null <<EOF
# Written by the RX-8 head unit (setup/install_gps.sh)
START_DAEMON="true"
USBAUTO="false"
DEVICES="$DEVICE"
# -n: read the receiver all the time, so the position is there at once
GPSD_OPTIONS="-n"
EOF
sudo systemctl enable gpsd.socket gpsd.service
sudo systemctl restart gpsd.socket gpsd.service

echo "== Position for Organic Maps (geoclue)"
sudo tee /etc/systemd/system/rx8-nmea.service > /dev/null <<'EOF'
[Unit]
Description=RX-8: GPS position from gpsd for geoclue
After=gpsd.service

[Service]
User=gpsd
RuntimeDirectory=rx8-nmea
ExecStart=/usr/bin/socat UNIX-LISTEN:/run/rx8-nmea/nmea.sock,fork,unlink-early,mode=0666 "SYSTEM:gpspipe -r | grep --line-buffered ^.G"
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
sudo mkdir -p /etc/geoclue/conf.d
# wifi off: otherwise nearby Wi-Fi names are sent to an online service for a rough position
sudo tee /etc/geoclue/conf.d/90-rx8.conf > /dev/null <<'EOF'
[network-nmea]
enable=true
nmea-socket=/run/rx8-nmea/nmea.sock

[wifi]
enable=false

[app.organicmaps.desktop]
allowed=true
system=true
users=

[xdg-desktop-portal]
allowed=true
system=true
users=
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now rx8-nmea.service
sudo systemctl restart rx8-nmea.service
sudo systemctl stop geoclue.service 2>/dev/null || true      # reads the new file at its next start
if command -v flatpak > /dev/null; then
    flatpak permission-set location location app.organicmaps.desktop EXACT 0 || true
fi

echo
echo "Done. Near a window or outside, watch the satellites with: cgps"
