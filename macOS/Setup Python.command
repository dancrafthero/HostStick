#!/bin/bash
# HostStick - SET UP PYTHON (macOS).
#
# Downloads a private, self-contained Python into the drive (runtime/python/)
# so HostStick runs on a Mac with no Python installed. Needs internet once.
# Run tools/fetch-python.sh --all to fetch every platform.
cd "$(dirname "$0")/.." || exit 1
ROOT="$(pwd)"

bash "$ROOT/tools/fetch-python.sh"

echo
read -r -p "Press Enter to close..." _
