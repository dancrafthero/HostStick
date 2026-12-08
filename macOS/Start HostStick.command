#!/bin/bash
# HostStick - START (macOS).
#
# Double-click this file to start HostStick (it opens in Terminal).
# Extra options are passed through, e.g.  ./start-hoststick --port 64002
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
    echo "  No Python found on this Mac."
    echo "  Double-click 'Setup Python' once (downloads a private copy into the"
    echo "  drive - needs internet), then run this again."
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
