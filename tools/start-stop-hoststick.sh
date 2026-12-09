#!/usr/bin/env bash
# HostStick - START OR STOP (Linux/macOS launcher target).
#
# Runs `hoststick.py toggle`: starts HostStick if it is stopped, or stops it
# (saving servers) if it is running. Prefers the Python bundled on the drive
# (runtime/python), then a system Python 3.
#
# Called by the native Linux launcher (in a terminal) and by the macOS
# ".command". Set HOSTSTICK_NO_PAUSE=1 to skip the final "press Enter" wait
# (the macOS launcher closes its own window instead).
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$HERE"
while [ "$ROOT" != "/" ] && [ ! -f "$ROOT/hoststick.py" ]; do ROOT="$(dirname "$ROOT")"; done
if [ ! -f "$ROOT/hoststick.py" ]; then
    echo "  Could not find the HostStick folder next to this launcher."
    [ -t 0 ] && [ -z "${HOSTSTICK_NO_PAUSE:-}" ] && read -r -p "Press Enter to close..." _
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
    echo "  No Python found on this computer."
    echo "  Run the 'Setup Python' launcher (in the tools folder) once, then try again."
    [ -t 0 ] && [ -z "${HOSTSTICK_NO_PAUSE:-}" ] && read -r -p "Press Enter to close..." _
    exit 1
fi

"$PY" "$ROOT/hoststick.py" toggle "$@"

# Tell the user what happened (works in a terminal and headless).
if "$PY" "$ROOT/hoststick.py" status 2>/dev/null | grep -qi 'running'; then
    MSG="HostStick is running - open http://127.0.0.1:64001"
else
    MSG="HostStick stopped"
fi
if command -v notify-send >/dev/null 2>&1; then
    notify-send "HostStick" "$MSG" 2>/dev/null || true
elif command -v osascript >/dev/null 2>&1; then
    osascript -e "display notification \"$MSG\" with title \"HostStick\"" >/dev/null 2>&1 || true
fi

echo
echo "  $MSG"
echo

# Keep the window readable in a terminal - unless the caller manages it.
if [ -t 0 ] && [ -z "${HOSTSTICK_NO_PAUSE:-}" ]; then
    read -r -p "Press Enter to close this window..." _
fi
