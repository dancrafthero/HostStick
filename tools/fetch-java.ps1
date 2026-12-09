# HostStick - fetch self-contained Java (JRE) runtimes into runtime\java\<platform>\.
#
# Windows equivalent of tools/fetch-java.sh. Downloads Eclipse Temurin JREs so
# Minecraft servers run with no system Java installed. Needs internet once.
# Call it via "Windows\... " or from the tools folder.
param(
    [string]$Platform = "windows-x64"
)
$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = Split-Path -Parent $Here
$Base = "https://api.adoptium.net/v3/binary/latest"
$Versions = @("8", "17", "21", "25")
$Map = @{ "windows-x64" = @("windows", "x64") }
$pair = $Map[$Platform]
if (-not $pair) { Write-Host "Unknown platform '$Platform'"; exit 1 }
$Os = $pair[0]; $Arch = $pair[1]

foreach ($ver in $Versions) {
    $dest = Join-Path $Root "runtime\java\$Platform\$ver"
    if (Test-Path $dest) { Write-Host "  $Platform $ver: already installed."; continue }
    $url = "$Base/$ver/ga/$Os/$Arch/jre/hotspot/normal/eclipse"
    $tmp = Join-Path $env:TEMP "hoststick-jre-$ver.tar.gz"
    Write-Host "  $Platform $ver: downloading ..."
    try {
        Invoke-WebRequest -Uri $url -OutFile $tmp -UseBasicParsing
    } catch {
        Write-Host "  $Platform $ver: no Temurin build (skipped)."
        continue
    }
    if ((Get-Item $tmp).Length -lt 1000000) {
        Write-Host "  $Platform $ver: no Temurin build (skipped)."
        Remove-Item $tmp -Force
        continue
    }
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    tar -xzf $tmp -C $dest
    Write-Host "  $Platform $ver: installed -> runtime\java\$Platform\$ver"
    Remove-Item $tmp -Force
}
Write-Host "Done."
