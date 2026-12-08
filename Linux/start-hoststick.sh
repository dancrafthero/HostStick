#!/usr/bin/env bash
# HostStick - START (Linux).
#
# Double-click this file (choose "Run"), or run it in a terminal:
#     ./start-hoststick.sh
#
# Extra options are passed straight through, for example:
#     ./start-hoststick.sh --port 64002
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
    echo "  Install it (for example: sudo apt install python3) and try again."
    echo
    read -r -p "Press Enter to close..." _
    exit 1
fi

"$PY" "$ROOT/hoststick.py" start "$@"

echo
echo "  HostStick panel:  http://127.0.0.1:64001"
echo "  On your network:  http://<this-computer-ip>:64001"
echo
echo "  To stop it later, run 'Stop HostStick'."
echo
read -r -p "Press Enter to close this window (HostStick keeps running)..." _
