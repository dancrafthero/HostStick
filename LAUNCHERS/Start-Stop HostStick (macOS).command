#!/bin/bash
# HostStick - START OR STOP (macOS).
#
# Double-click this file. It starts HostStick if it is stopped, or stops it
# (saving worlds) if it is running, then closes this Terminal window and shows
# a notification.
here="$(cd "$(dirname "$0")" && pwd)"
tty_id="$(tty 2>/dev/null)"

HOSTSTICK_NO_PAUSE=1 bash "$here/../tools/start-stop-hoststick.sh"

# Close this Terminal window so it does not linger (best effort).
if [ -n "$tty_id" ] && command -v osascript >/dev/null 2>&1; then
    osascript -e "tell application \"Terminal\" to close (every window whose tty is \"$tty_id\")" >/dev/null 2>&1
fi
exit 0
