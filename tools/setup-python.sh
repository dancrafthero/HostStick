#!/usr/bin/env bash
# HostStick - SET UP PYTHON (shared by the Linux ".desktop" and macOS ".command").
#
# Downloads a private, self-contained Python into the drive (runtime/python/)
# so HostStick runs on a computer that has no Python installed. Needs internet
# once. Pass "--all" to fetch every platform (see tools/fetch-python.sh).
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$HERE"
while [ "$ROOT" != "/" ] && [ ! -f "$ROOT/hoststick.py" ]; do ROOT="$(dirname "$ROOT")"; done

bash "$ROOT/tools/fetch-python.sh" "$@"

echo
read -r -p "Press Enter to close..." _
