# Build Buddy's XIAO firmware (and flash it, with -Port).
#
#   powershell -ExecutionPolicy Bypass -File firmware\build.ps1             # build only
#   powershell -ExecutionPolicy Bypass -File firmware\build.ps1 -Port COM11 # build and flash
#
# Needs ESP-IDF 6.1 in ~\esp\esp-idf (see firmware/README.md) and the XiaoZhi
# source in ~\esp\xiaozhi-esp32. Settings: firmware\buddy.sdkconfig.
param([string]$Port = "", [switch]$Clean)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
# XiaoZhi lives outside the project: the space in "Desktop Bot" breaks one of its link paths.
$xiaozhi = "$env:USERPROFILE\esp\xiaozhi-esp32"

# ESP-IDF's tools were installed with this Python 3.11 (ESP-IDF may not support 3.14 yet).
$py = Split-Path (& uv python find 3.11 --directory (Split-Path $here))
$env:PATH = "$py;$env:PATH"
. "$env:USERPROFILE\esp\esp-idf\export.ps1" | Out-Null

uv run --project (Split-Path $here) python (Join-Path $here "install_board.py")
Set-Location $xiaozhi
if ($Clean -or -not (Test-Path "build")) {
    # Start from a fresh configuration so buddy.sdkconfig is applied.
    Remove-Item -ErrorAction SilentlyContinue sdkconfig
    idf.py "-DSDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.buddy" set-target esp32s3
    if ($LASTEXITCODE -ne 0) { throw "set-target failed" }
}
idf.py "-DSDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.buddy" build
if ($LASTEXITCODE -ne 0) { throw "build failed" }
if ($Port) {
    idf.py -p $Port flash
    if ($LASTEXITCODE -ne 0) { throw "flash failed" }
}
