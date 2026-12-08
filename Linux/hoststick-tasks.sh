#!/usr/bin/env bash
# HostStick - TASKS (Linux).
#
# Double-click this file (choose "Run"), or run it in a terminal.
# Shows the available commands, then lets you run one (status, start on a
# different port, list servers, logs, ...).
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
# shellcheck disable=SC2086
"$PY" "$ROOT/hoststick.py" $CMD
echo
read -r -p "Press Enter to close..." _
