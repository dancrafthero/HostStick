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
    echo "  No Python found on this computer."
    echo "  Double-click 'Setup Python' once (downloads a private copy into the"
    echo "  drive - needs internet), then run this again."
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
