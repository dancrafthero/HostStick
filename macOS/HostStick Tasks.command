#!/bin/bash
# HostStick - TASKS (macOS).
#
# Double-click this file to show the advanced commands and run one
# (status, start on a different port, list servers, logs, ...).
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

"$PY" "$ROOT/hoststick.py" --help

echo
echo "  ------------------------------------------------------------"
echo "   Type a HostStick command and press Enter. Examples:"
echo "     status"
echo "     start --port 64002"
echo "     list"
echo "     stop"
echo "   Leave it blank and press Enter to close."
echo "  ------------------------------------------------------------"
echo
read -r -p "HostStick> " CMD
[ -z "$CMD" ] && exit 0
"$PY" "$ROOT/hoststick.py" $CMD
echo
read -r -p "Press Enter to close..." _
