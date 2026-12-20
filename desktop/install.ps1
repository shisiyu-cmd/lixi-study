param([switch]$LinkRecognition)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$output = Join-Path $root "output\desktop"
$build = (Get-Content -LiteralPath (Join-Path $output "latest.txt") -Raw).Trim()
if ($build -notmatch '^build-[a-z0-9_]+$') { throw "构建目录名无效" }
$source = Join-Path $output $build
$local = [Environment]::GetFolderPath("LocalApplicationData")
$programs = Join-Path $local "Programs\LixiStudy"
$profileDir = Join-Path $local "LixiStudy"
$dest = Join-Path $programs $build
$desktop = [Environment]::GetFolderPath("DesktopDirectory")
$shortcutPath = Join-Path $desktop "理析学情.lnk"
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($shortcutPath)
$exe = Join-Path $dest "理析学情.exe"

foreach ($entry in @("理析学情.exe","web\index.html","backend\server.py","runtime\python.exe","WebView2Loader.dll")) {
    if (!(Test-Path -LiteralPath (Join-Path $source $entry) -PathType Leaf)) { throw "缺少文件 $entry" }
}
if (Test-Path -LiteralPath $shortcutPath) {
    if (!$link.TargetPath.StartsWith("$programs\", [StringComparison]::OrdinalIgnoreCase) -or
        (Split-Path -Leaf $link.TargetPath) -ne "理析学情.exe") { throw "已存在其他同名快捷方式，保留原文件。" }
}
if (Test-Path -LiteralPath $dest) {
    if ($link.TargetPath -eq $exe -and (Test-Path -LiteralPath $exe)) {
        Write-Output "已安装 $exe"
        return
    }
    throw "目标目录已存在，请重新构建。"
}

# Keep previous builds and all user data in place when updating the shortcut.
New-Item -ItemType Directory -Path $programs -Force | Out-Null
New-Item -ItemType Directory -Path $profileDir -Force | Out-Null
Copy-Item -LiteralPath $source -Destination $dest -Recurse -Force
if (!(Test-Path -LiteralPath $exe)) { throw "本机程序复制未完成" }
Write-Output "正在验证安装目录中的运行环境及离线题包…"
& (Join-Path $root "backend\.venv\Scripts\python.exe") (Join-Path $PSScriptRoot "verify.py") $dest
if ($LASTEXITCODE -ne 0) { throw "安装验证失败，桌面快捷方式未更改。" }
if ($LinkRecognition) {
    $envFile = Join-Path $root "backend\.env"
    $pointer = Join-Path $profileDir "recognition.path"
    if ((Test-Path -LiteralPath $envFile -PathType Leaf) -and !(Test-Path -LiteralPath $pointer)) {
        [IO.File]::WriteAllText($pointer, $envFile, [Text.Encoding]::UTF8)
    }
}
if (Test-Path -LiteralPath $shortcutPath) {
    Copy-Item -LiteralPath $shortcutPath -Destination (Join-Path $output "before-$build.lnk")
}
$link.TargetPath = $exe
$link.Arguments = ""
$link.WorkingDirectory = $dest
$link.WindowStyle = 1
$link.IconLocation = "$exe,0"
$link.Description = "理析学情 · 本机教学工作台"
$link.Save()
$check = $shell.CreateShortcut($shortcutPath)
if ($check.TargetPath -ne $exe -or $check.WorkingDirectory -ne $dest -or $check.Arguments) {
    throw "快捷方式校验失败"
}
Write-Output $shortcutPath
Write-Output $exe
