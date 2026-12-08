#!/bin/bash
# HostStick - STOP (macOS).
#
# Double-click this file to stop HostStick (it saves and stops all servers,
# then stops the panel).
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

"$PY" "$ROOT/hoststick.py" stop "$@"

echo
read -r -p "Press Enter to close this window..." _
