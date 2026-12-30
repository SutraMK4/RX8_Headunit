#!/usr/bin/env bash
# Starts the head unit again once the running one (process id in $1) has ended.
for _ in $(seq 50); do kill -0 "$1" 2>/dev/null || break; sleep 0.2; done
kill -9 "$1" 2>/dev/null
exec bash "$(dirname "${BASH_SOURCE[0]}")/start.sh"
