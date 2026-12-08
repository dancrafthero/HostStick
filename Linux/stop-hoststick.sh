#!/usr/bin/env bash
# HostStick - STOP (Linux).
#
# Double-click this file (choose "Run"), or run it in a terminal.
# This saves and stops every running server, then stops the panel.
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"

PY=""
for cand in python3 python; do
    if command -v "$cand" >/dev/null 2>&1; then PY="$cand"; break; fi
done
if [ -z "$PY" ]; then
    echo
    echo "  Python 3 was not found on this computer."
    echo
    read -r -p "Press Enter to close..." _
    exit 1
fi

"$PY" "$ROOT/hoststick.py" stop "$@"

echo
read -r -p "Press Enter to close this window..." _
