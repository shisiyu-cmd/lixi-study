$ErrorActionPreference = "Stop"
$env:PATH = "$env:ProgramFiles\nodejs;$env:PATH"
$root = $PSScriptRoot
$python = Join-Path $root "backend\.venv\Scripts\python.exe"
if (!(Test-Path $python)) {
    python -m venv "$root\backend\.venv"
}
& $python -c "import fastapi, docx, zxingcpp, typst, pint, cv2, sympy, qrcode, openpyxl, ortools" 2>$null
if ($LASTEXITCODE -ne 0) {
    & $python -m pip install -r "$root\backend\requirements.txt"
    if ($LASTEXITCODE) { throw "Backend install failed" }
}
if (!(Test-Path "$root\frontend\node_modules\.bin\vite.cmd")) {
    npm.cmd --prefix "$root\frontend" ci
    if ($LASTEXITCODE) { throw "Frontend install failed" }
}
function Test-LocalService([int]$Port){
    $tcp = [System.Net.Sockets.TcpClient]::new()
    try { $tcp.Connect("127.0.0.1",$Port); return $true } catch { return $false } finally { $tcp.Dispose() }
}
function Start-LocalService($Folder,$Program,$Arguments,$Port){
    if (Test-LocalService $Port) { Write-Host "Port $Port already in use"; return }
    $p=Start-Process -FilePath $Program -ArgumentList $Arguments -WorkingDirectory "$root\$Folder" -WindowStyle Hidden -PassThru -RedirectStandardOutput "$root\$Folder\dev.log" -RedirectStandardError "$root\$Folder\dev-error.log"
    Write-Host "$Folder process $($p.Id)"
    for ($i=0; $i -lt 90; $i++) {
        if (Test-LocalService $Port) { return }
        if ($p.HasExited) { break }
        Start-Sleep -Milliseconds 500
    }
    throw "Start failed. See $Folder\dev-error.log"
}
# Only the local launcher opts into demo mode when no deployment config exists.
if (-not $env:APP_ENV -and -not (Test-Path -LiteralPath "$root\backend\.env")) {
    $env:APP_ENV = "development"
}
Start-LocalService backend $python "-m uvicorn app.main:app --host 127.0.0.1 --port 8000" 8000
Start-LocalService frontend (Get-Command node.exe).Source "node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173 --strictPort" 5173
Write-Host "Open http://127.0.0.1:5173" -ForegroundColor Green
