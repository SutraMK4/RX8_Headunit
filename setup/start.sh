#!/usr/bin/env bash
# Starts the head unit on the Pi. Used by autostart; also fine by hand.
APP="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$APP" || exit 1
mkdir -p "$HOME/.rx8_headunit"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"
exec "$APP/.venv/bin/python" main.py "$@" 2> "$HOME/.rx8_headunit/start.log"
