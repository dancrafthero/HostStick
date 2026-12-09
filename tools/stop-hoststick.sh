#!/usr/bin/env bash
# HostStick - STOP (shared by the Linux ".desktop" and the macOS ".command").
#
# Saves and stops every running server, then stops the panel.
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

"$PY" "$ROOT/hoststick.py" stop "$@"

echo
read -r -p "Press Enter to close this window..." _
