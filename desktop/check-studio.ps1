param([switch]$FromDesktop)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$latest = (Get-Content -LiteralPath (Join-Path $root 'output\desktop\latest.txt') -Raw).Trim()
if ($latest -notmatch '^build-[a-z0-9_]+$') { throw "Invalid build" }
$launch = Join-Path $root "output\desktop\$latest\理析学情.exe"
if ($FromDesktop) {
    $launch = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) "理析学情.lnk"
    $target = (New-Object -ComObject WScript.Shell).CreateShortcut($launch).TargetPath
    if ($target -ne (Join-Path $env:LOCALAPPDATA "Programs\LixiStudy\$latest\理析学情.exe")) {
        throw "Desktop link does not point to the latest build"
    }
}
$listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
$listener.Start()
$port = $listener.LocalEndpoint.Port
$listener.Stop()
$oldHome = $env:LIXI_DESKTOP_HOME
$oldArgs = $env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS
Push-Location $root
try {
    $env:LIXI_DESKTOP_HOME = Join-Path $root ("output\desktop\studio-" + [Guid]::NewGuid().ToString("N"))
    $env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS = "--remote-debugging-port=$port --remote-debugging-address=127.0.0.1"
    $testApp = Start-Process -FilePath $launch -WindowStyle Hidden -PassThru
    & node.exe desktop/verify_studio.mjs $port
    if ($LASTEXITCODE) { throw "Studio verification failed" }
} finally {
    $env:LIXI_DESKTOP_HOME = $oldHome
    $env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS = $oldArgs
    if ($testApp -and !$testApp.HasExited) {
        if (!$testApp.CloseMainWindow() -or !$testApp.WaitForExit(8000)) {
            Stop-Process -InputObject $testApp
        }
    }
    Pop-Location
}
