#!/usr/bin/env bash
# HostStick - fetch self-contained Java (JRE) runtimes into runtime/java/<platform>/.
#
# HostStick bundles a JRE (like the bundled Python), so Minecraft servers run on
# a machine with no system Java. This downloads Eclipse Temurin JREs per
# platform/version. Needs internet once. Windows uses tools/fetch-java.ps1.
#
# Usage:
#   ./fetch-java.sh              # this machine's platform
#   ./fetch-java.sh --all        # every platform (for a portable drive)
#   ./fetch-java.sh macosx-arm64 # one platform
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
BASE="https://api.adoptium.net/v3/binary/latest"

# Java versions HostStick ships (see core/minecraft.py required_java()).
VERSIONS="8 17 21 25"

platform_map() {  # $1 -> "adoptium_os adoptium_arch"
  case "$1" in
    linux-x64)    echo "linux x64" ;;
    linux-arm64)  echo "linux aarch64" ;;
    windows-x64)  echo "windows x64" ;;
    macosx-x64)   echo "mac x64" ;;
    macosx-arm64) echo "mac aarch64" ;;
    *) echo "" ;;
  esac
}

current_platform() {
  case "$(uname -s)" in
    Linux)  case "$(uname -m)" in aarch64|arm64) echo linux-arm64 ;; *) echo linux-x64 ;; esac ;;
    Darwin) case "$(uname -m)" in arm64|aarch64) echo macosx-arm64 ;; *) echo macosx-x64 ;; esac ;;
    *) echo "" ;;
  esac
}

download() {  # url dest
  if command -v curl >/dev/null 2>&1; then
    curl -sfL --retry 2 -o "$2" "$1"
  elif command -v wget >/dev/null 2>&1; then
    wget -q -O "$2" "$1"
  else
    echo "  Need 'curl' or 'wget' to download."
    return 1
  fi
}

install_one() {  # $1 = platform
  plat="$1"
  pair="$(platform_map "$plat")"
  if [ -z "$pair" ]; then echo "  Unknown platform '$plat'"; return 1; fi
  set -- $pair
  aos="$1"; aarch="$2"

  for ver in $VERSIONS; do
    dest="$ROOT/runtime/java/$plat/$ver"
    if [ -e "$dest" ]; then
      echo "  $plat $ver: already installed."
      continue
    fi
    url="$BASE/$ver/ga/$aos/$aarch/jre/hotspot/normal/eclipse"
    echo "  $plat $ver: downloading ..."
    tmp="$(mktemp -d)"
    if download "$url" "$tmp/jre.tar.gz" \
        && [ "$(wc -c < "$tmp/jre.tar.gz" 2>/dev/null || echo 0)" -gt 1000000 ]; then
      mkdir -p "$dest"
      tar -xzf "$tmp/jre.tar.gz" -C "$dest"
      echo "  $plat $ver: installed -> runtime/java/$plat/$ver"
    else
      echo "  $plat $ver: no Temurin build (skipped)."
    fi
    rm -rf "$tmp"
  done
  return 0
}

targets=()
if [ "${1:-}" = "--all" ]; then
  targets=(linux-x64 linux-arm64 windows-x64 macosx-x64 macosx-arm64)
elif [ -n "${1:-}" ]; then
  targets=("$1")
else
  cur="$(current_platform)"
  [ -n "$cur" ] || { echo "Could not detect this platform; pass one explicitly."; exit 1; }
  targets=("$cur")
fi

echo "Fetching Java runtimes into runtime/java/ ..."
fail=0
for t in "${targets[@]}"; do install_one "$t" || fail=1; done
echo
if [ "$fail" = "0" ]; then
  echo "Done."
else
  echo "Some platforms failed; see the messages above."
fi
exit "$fail"
