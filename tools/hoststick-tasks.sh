#!/usr/bin/env bash
# HostStick - TASKS (shared by the Linux ".desktop" and the macOS ".command").
#
# Shows the available commands and lets you run one (status, start on a
# different port, list servers, logs, ...).
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$HERE"
while [ "$ROOT" != "/" ] && [ ! -f "$ROOT/hoststick.py" ]; do ROOT="$(dirname "$ROOT")"; done
if [ ! -f "$ROOT/hoststick.py" ]; then
    echo "  Could not find the HostStick folder next to this launcher."
    read -r -p "Press Enter to close..." _
    exit 1
fi

pick_python() {
    local pp="" c
    case "$(uname -s):$(uname -m)" in
        Linux:aarch64|Linux:arm64)   pp="linux-arm64" ;;
        Linux:*)                      pp="linux-x64" ;;
        Darwin:arm64|Darwin:aarch64) pp="macos-arm64" ;;
        Darwin:*)                     pp="macos-x64" ;;
    esac
    if [ -n "$pp" ] && [ -x "$ROOT/runtime/python/$pp/python/bin/python3" ]; then
        printf '%s\n' "$ROOT/runtime/python/$pp/python/bin/python3"
        return 0
    fi
    for c in python3 python; do
        if command -v "$c" >/dev/null 2>&1; then printf '%s\n' "$c"; return 0; fi
    done
    return 1
}

if ! PY="$(pick_python)"; then
    echo
    echo "  No Python found on this computer (run 'Setup Python' first)."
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
