#!/bin/bash
# HostStick - STOP (macOS). Double-click this file (it opens in Terminal).
exec bash "$(dirname "$0")/../tools/stop-hoststick.sh" "$@"
