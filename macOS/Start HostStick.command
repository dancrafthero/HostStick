#!/bin/bash
# HostStick - START (macOS).
#
# Double-click this file to start HostStick (it opens in Terminal).
# Extra options are passed through, e.g.  ./start-hoststick --port 64002
cd "$(dirname "$0")/.." || exit 1
ROOT="$(pwd)"

PY=""
for cand in python3 python; do
    if command -v "$cand" >/dev/null 2>&1; then PY="$cand"; break; fi
done
if [ -z "$PY" ]; then
    echo
    echo "  Python 3 was not found on this Mac."
    echo "  Install it from https://www.python.org/downloads/macos/ and try again."
    echo
    read -r -p "Press Enter to close..." _
    exit 1
fi

"$PY" "$ROOT/hoststick.py" start "$@"

echo
echo "  HostStick panel:  http://127.0.0.1:64001"
echo "  On your network:  http://<this-mac-ip>:64001"
echo
echo "  To stop it later, double-click 'Stop HostStick'."
echo
read -r -p "Press Enter to close this window (HostStick keeps running)..." _
