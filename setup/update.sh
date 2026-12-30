#!/usr/bin/env bash
# Fetches the newest version from GitHub. Used by SETTINGS > SYSTEM > UPDATE,
# also fine by hand. The last line of the output is shown on the screen.
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
export GIT_TERMINAL_PROMPT=0
timeout 60 git fetch --quiet || { echo "NO INTERNET"; exit 1; }
old="$(git rev-parse HEAD)"
if [ "$old" = "$(git rev-parse '@{u}')" ]; then echo "ALREADY UP TO DATE"; exit 0; fi
# Only ever moves forward: files changed by hand on the Pi are never overwritten
git merge --quiet --ff-only '@{u}' || { echo "FILES CHANGED BY HAND"; exit 1; }
if ! git diff --quiet "$old" HEAD -- requirements.txt; then
    .venv/bin/pip install --quiet -r requirements.txt || { echo "UPDATED, PACKAGES MISSING"; exit 1; }
fi
echo "UPDATED, RESTARTING"
