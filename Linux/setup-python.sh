#!/usr/bin/env bash
# HostStick - SET UP PYTHON (Linux).
#
# Downloads a private, self-contained Python into the drive (runtime/python/)
# so HostStick runs on a computer that has no Python installed. Needs internet
# once. Pass "--all" to fetch every platform (see tools/fetch-python.sh).
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"

bash "$ROOT/tools/fetch-python.sh" "$@"

echo
read -r -p "Press Enter to close..." _
