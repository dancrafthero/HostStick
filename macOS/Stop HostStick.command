#!/bin/bash
# HostStick - STOP (macOS).
#
# Double-click this file to stop HostStick (it saves and stops all servers,
# then stops the panel).
cd "$(dirname "$0")/.." || exit 1
ROOT="$(pwd)"

PY=""
for cand in python3 python; do
    if command -v "$cand" >/dev/null 2>&1; then PY="$cand"; break; fi
done
if [ -z "$PY" ]; then
    echo
    echo "  Python 3 was not found on this Mac."
    echo
    read -r -p "Press Enter to close..." _
    exit 1
fi

"$PY" "$ROOT/hoststick.py" stop "$@"

echo
read -r -p "Press Enter to close this window..." _
