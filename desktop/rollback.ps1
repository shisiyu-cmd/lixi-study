param(
    [string]$TargetBuild = ""
)

$ErrorActionPreference = "Stop"
$local = [Environment]::GetFolderPath("LocalApplicationData")
$programs = Join-Path $local "Programs\LixiStudy"
$stateFile = Join-Path $programs "current-install.json"

if (!$TargetBuild) {
    if (!(Test-Path -LiteralPath $stateFile)) { throw "未找到安装状态记录，请通过 -TargetBuild 指定要回退的构建目录名。" }
    $state = Get-Content -LiteralPath $stateFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $TargetBuild = [string]$state.previous_build
}
if ($TargetBuild -notmatch '^build-[a-z0-9_]+$') {
    throw "没有可回退的上一版本构建记录。"
}

$targetDir = Join-Path $programs $TargetBuild
$exe = Join-Path $targetDir "理析学情.exe"
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) {
    throw "未找到目标版本程序：$exe"
}

$running = Get-Process -Name "理析学情" -ErrorAction SilentlyContinue
if ($running) {
    throw "请先保存工作并关闭正在运行的「理析学情」窗口，再执行版本回退。"
}

$bundledPython = Join-Path $targetDir "runtime\python.exe"
$verifyScript = Join-Path $targetDir "tools\verify.py"
if ((Test-Path -LiteralPath $bundledPython) -and (Test-Path -LiteralPath $verifyScript)) {
    Write-Output "正在校验回退目标版本 $TargetBuild …"
    & $bundledPython -B -X utf8 $verifyScript $targetDir
    if ($LASTEXITCODE -ne 0) { throw "目标版本自检未通过，已保持当前版本不变。" }
}

$shell = New-Object -ComObject WScript.Shell
$desktopShortcut = Join-Path ([Environment]::GetFolderPath("DesktopDirectory")) "理析学情.lnk"
$startMenuDir = Join-Path ([Environment]::GetFolderPath("Programs")) "理析学情"
$startMenuShortcut = Join-Path $startMenuDir "理析学情.lnk"

foreach ($sc in @($desktopShortcut, $startMenuShortcut)) {
    if (Test-Path -LiteralPath $sc) {
        $lnk = $shell.CreateShortcut($sc)
        $lnk.TargetPath = $exe
        $lnk.WorkingDirectory = $targetDir
        $lnk.IconLocation = "$exe,0"
        $lnk.Save()
    }
}

$currentBefore = ""
if (Test-Path -LiteralPath $stateFile) {
    try {
        $prev = Get-Content -LiteralPath $stateFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $currentBefore = [string]$prev.current_build
    } catch { }
}
$newState = @{
    current_build  = $TargetBuild
    previous_build = $currentBefore
    rolled_back_at = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    install_dir    = $targetDir
} | ConvertTo-Json -Depth 4
[IO.File]::WriteAllText($stateFile, $newState, [Text.Encoding]::UTF8)

$currentLink = Join-Path $programs "current"
if (Test-Path -LiteralPath $currentLink) {
    try { [IO.Directory]::Delete($currentLink, $false) } catch { cmd /c rmdir "$currentLink" | Out-Null }
}
New-Item -ItemType Junction -Path $currentLink -Target $targetDir | Out-Null

Write-Output "已回退桌面与开始菜单入口至：$exe"
Write-Output "提示：如新版本曾进行数据库结构升级，可在 %LOCALAPPDATA%\LixiStudy\backups\ 中找到升级前自动快照。"
