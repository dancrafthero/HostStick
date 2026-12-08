#!/bin/bash
# HostStick - TASKS (macOS).
#
# Double-click this file to show the advanced commands and run one
# (status, start on a different port, list servers, logs, ...).
cd "$(dirname "$0")/.." || exit 1
ROOT="$(pwd)"

pick_python() {
    local pp="" c
    case "$(uname -m)" in
        arm64|aarch64) pp="macos-arm64" ;;
        *)             pp="macos-x64" ;;
    esac
    if [ -x "$ROOT/runtime/python/$pp/python/bin/python3" ]; then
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
    echo "  No Python found on this Mac (run 'Setup Python' first)."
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
