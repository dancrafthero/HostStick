#!/usr/bin/env bash
# HostStick - START (shared by the Linux ".desktop" and the macOS ".command").
#
# Wrapper over `hoststick.py start`. Prefers the Python bundled on the drive
# (runtime/python), then a system Python 3. Extra options pass through, e.g.
#   ./start-hoststick.sh --port 64002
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
    echo "  No Python found on this computer."
    echo "  Run the 'Setup Python' launcher (in the tools folder) once, then"
    echo "  try again. It downloads a private copy into the drive."
    echo
    read -r -p "Press Enter to close..." _
    exit 1
fi

"$PY" "$ROOT/hoststick.py" start "$@"

echo
echo "  HostStick panel:  http://127.0.0.1:64001"
echo "  On your network:  http://<this-computer-ip>:64001"
echo
echo "  To stop it later, use the matching 'Stop HostStick' launcher."
echo
read -r -p "Press Enter to close this window (HostStick keeps running)..." _
