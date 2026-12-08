#!/usr/bin/env bash
# HostStick - fetch a self-contained Python into runtime/python/<platform>/.
#
# HostStick ships no Python of its own, so a machine without Python cannot run
# it. This downloads a relocatable CPython (python-build-standalone) into
# runtime/python/<platform>/python/, which the launchers then use. Needs
# internet once. Run on Linux or macOS; Windows uses tools/fetch-python.ps1.
#
# Usage:
#   ./fetch-python.sh            # this machine's platform
#   ./fetch-python.sh --all      # every platform (for a portable drive)
#   ./fetch-python.sh linux-x64  # one specific platform
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"

TAG="20261201"
PYVER="3.12.16"
BASE="https://github.com/astral-sh/python-build-standalone/releases/download/$TAG"

asset_for() {
  case "$1" in
    windows-x64) echo "cpython-${PYVER}+${TAG}-x86_64-pc-windows-msvc-install_only.tar.gz" ;;
    linux-x64)   echo "cpython-${PYVER}+${TAG}-x86_64-unknown-linux-gnu-install_only.tar.gz" ;;
    linux-arm64) echo "cpython-${PYVER}+${TAG}-aarch64-unknown-linux-gnu-install_only.tar.gz" ;;
    macos-x64)   echo "cpython-${PYVER}+${TAG}-x86_64-apple-darwin-install_only.tar.gz" ;;
    macos-arm64) echo "cpython-${PYVER}+${TAG}-aarch64-apple-darwin-install_only.tar.gz" ;;
    *) echo "" ;;
  esac
}

current_platform() {
  case "$(uname -s)" in
    Linux)  case "$(uname -m)" in aarch64|arm64) echo linux-arm64 ;; *) echo linux-x64 ;; esac ;;
    Darwin) case "$(uname -m)" in arm64|aarch64) echo macos-arm64 ;; *) echo macos-x64 ;; esac ;;
    *) echo "" ;;
  esac
}

download() {  # url dest
  if command -v curl >/dev/null 2>&1; then
    curl -fL --retry 2 -o "$2" "$1"
  elif command -v wget >/dev/null 2>&1; then
    wget -q -O "$2" "$1"
  else
    echo "  Need 'curl' or 'wget' to download."
    return 1
  fi
}

install_platform() {  # $1 = platform tag
  plat="$1"
  asset="$(asset_for "$plat")"
  if [ -z "$asset" ]; then echo "  Unknown platform '$plat'"; return 1; fi
  dest="$ROOT/runtime/python/$plat"
  if [ -x "$dest/python/bin/python3" ]; then
    echo "  $plat: already installed."
    return 0
  fi
  echo "  $plat: downloading $asset ..."
  tmp="$(mktemp -d)"
  if ! download "$BASE/$asset" "$tmp/py.tar.gz"; then rm -rf "$tmp"; return 1; fi
  echo "  $plat: extracting ..."
  mkdir -p "$dest"
  tar -xzf "$tmp/py.tar.gz" -C "$dest"
  rm -rf "$tmp"
  if [ -x "$dest/python/bin/python3" ]; then
    echo "  $plat: installed -> runtime/python/$plat/python"
    return 0
  fi
  echo "  $plat: extraction did not produce python/bin/python3"
  return 1
}

targets=()
if [ "${1:-}" = "--all" ]; then
  targets=(windows-x64 linux-x64 linux-arm64 macos-x64 macos-arm64)
elif [ -n "${1:-}" ]; then
  targets=("$1")
else
  cur="$(current_platform)"
  [ -n "$cur" ] || { echo "Could not detect this platform; pass one explicitly."; exit 1; }
  targets=("$cur")
fi

echo "Fetching a bundled Python into runtime/python/ ..."
fail=0
for t in "${targets[@]}"; do install_platform "$t" || fail=1; done
echo
if [ "$fail" = "0" ]; then
  echo "Done. The Start launcher will now use the bundled Python."
else
  echo "Some platforms failed; see the messages above."
fi
exit "$fail"
