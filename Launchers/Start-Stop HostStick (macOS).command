#!/bin/bash
# HostStick - START OR STOP (macOS). Double-click this file (opens Terminal).
# Starts HostStick if it is stopped, or stops it if it is running.
exec bash "$(dirname "$0")/../tools/start-stop-hoststick.sh" "$@"
