param(
    [string]$Source = "",
    [switch]$LinkRecognition,
    [switch]$NoDesktopShortcut,
    [int]$KeepBuilds = 2
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$output = Join-Path $root "output\desktop"

if ($Source) {
    $source = (Resolve-Path -LiteralPath $Source).Path
    $build = Split-Path -Leaf $source
} else {
    $build = (Get-Content -LiteralPath (Join-Path $output "latest.txt") -Raw).Trim()
    $source = Join-Path $output $build
}
if ($build -notmatch '^build-[a-z0-9_]+$') { throw "构建目录名无效：$build" }

$local = [Environment]::GetFolderPath("LocalApplicationData")
$programs = Join-Path $local "Programs\LixiStudy"
$profileDir = Join-Path $local "LixiStudy"
$dest = Join-Path $programs $build
$exe = Join-Path $dest "理析学情.exe"

$desktopDir = [Environment]::GetFolderPath("DesktopDirectory")
$desktopShortcut = Join-Path $desktopDir "理析学情.lnk"
$startMenuDir = Join-Path ([Environment]::GetFolderPath("Programs")) "理析学情"
$startMenuShortcut = Join-Path $startMenuDir "理析学情.lnk"
$shell = New-Object -ComObject WScript.Shell
$currentLink = Join-Path $programs "current"
if (Test-Path -LiteralPath $currentLink) {
    if ((Get-Item -LiteralPath $currentLink -Force).LinkType -ne "Junction") {
        throw "稳定入口不是目录联接，已保留原目录。"
    }
}

foreach ($entry in @("理析学情.exe","web\index.html","backend\server.py","runtime\python.exe","WebView2Loader.dll")) {
    if (!(Test-Path -LiteralPath (Join-Path $source $entry) -PathType Leaf)) { throw "安装包缺少文件：$entry" }
}

# Refuse to overwrite an unrelated shortcut on the user's desktop.
if (!$NoDesktopShortcut -and (Test-Path -LiteralPath $desktopShortcut)) {
    $existingLink = $shell.CreateShortcut($desktopShortcut)
    if (!$existingLink.TargetPath.StartsWith("$programs\", [StringComparison]::OrdinalIgnoreCase) -or
        (Split-Path -Leaf $existingLink.TargetPath) -ne "理析学情.exe") {
        throw "桌面已存在其他同名快捷方式，已中止安装以保留原文件。"
    }
}

$running = Get-Process -Name "理析学情" -ErrorAction SilentlyContinue
if ($running) {
    Write-Warning "检测到正在运行的「理析学情」旧进程。请保存工作并关闭旧窗口后再启动新版，避免单实例机制唤回旧版。"
}

if (Test-Path -LiteralPath $dest) {
    if ((Test-Path -LiteralPath $exe) -and (Test-Path -LiteralPath $desktopShortcut)) {
        $existingLink = $shell.CreateShortcut($desktopShortcut)
        if ($existingLink.TargetPath -eq $exe) {
            Write-Output "已安装 $exe"
            return
        }
    }
    throw "目标目录已存在（$dest），请重新构建或先清理该目录。"
}

# Keep previous builds and all user data untouched while installing the new side-by-side build.
New-Item -ItemType Directory -Path $programs -Force | Out-Null
New-Item -ItemType Directory -Path $profileDir -Force | Out-Null
Copy-Item -LiteralPath $source -Destination $dest -Recurse -Force
if (!(Test-Path -LiteralPath $exe)) { throw "本机程序复制未完成" }

# Self-contained verification using the packaged runtime (zero dependency on repo .venv).
Write-Output "正在使用自带运行时验证安装目录及离线题包…"
$bundledPython = Join-Path $dest "runtime\python.exe"
$verifyScript = Join-Path $dest "tools\verify.py"
if (!(Test-Path -LiteralPath $verifyScript)) {
    $verifyScript = Join-Path $PSScriptRoot "verify.py"
}
& $bundledPython -B -X utf8 $verifyScript $dest
if ($LASTEXITCODE -ne 0) {
    Remove-Item -LiteralPath $dest -Recurse -Force -ErrorAction SilentlyContinue
    throw "安装目录自检失败，已清理新目录且保留旧版本与快捷方式。"
}

if ($LinkRecognition) {
    $envFile = Join-Path $root "backend\.env"
    $pointer = Join-Path $profileDir "recognition.path"
    if ((Test-Path -LiteralPath $envFile -PathType Leaf) -and !(Test-Path -LiteralPath $pointer)) {
        [IO.File]::WriteAllText($pointer, $envFile, [Text.Encoding]::UTF8)
    }
}

# Read build-info.json for version & install metadata.
$productVersion = "1.1.4"
$buildInfoPath = Join-Path $dest "build-info.json"
if (Test-Path -LiteralPath $buildInfoPath) {
    try {
        $bi = Get-Content -LiteralPath $buildInfoPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($bi.product_version) { $productVersion = [string]$bi.product_version }
    } catch { }
}

# Track previous build for instant rollback.
$stateFile = Join-Path $programs "current-install.json"
$previousBuild = ""
if (Test-Path -LiteralPath $stateFile) {
    try {
        $prev = Get-Content -LiteralPath $stateFile -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($prev.current_build -and $prev.current_build -ne $build) {
            $previousBuild = [string]$prev.current_build
        }
    } catch { }
}
$installState = @{
    current_build   = $build
    previous_build  = $previousBuild
    product_version = $productVersion
    installed_at    = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    install_dir     = $dest
    data_dir        = $profileDir
} | ConvertTo-Json -Depth 4
[IO.File]::WriteAllText($stateFile, $installState, [Text.Encoding]::UTF8)

# Maintain stable upgrade-safe directory junction (Programs\LixiStudy\current -> active build)
# so external Agent MCP/CLI configs never break when older build-* folders are pruned.
if (Test-Path -LiteralPath $currentLink) {
    [IO.Directory]::Delete($currentLink, $false)
}
New-Item -ItemType Junction -Path $currentLink -Target $dest | Out-Null

# Create Start Menu shortcut.
New-Item -ItemType Directory -Path $startMenuDir -Force | Out-Null
$smLink = $shell.CreateShortcut($startMenuShortcut)
$smLink.TargetPath = $exe
$smLink.Arguments = ""
$smLink.WorkingDirectory = $dest
$smLink.WindowStyle = 1
$smLink.IconLocation = "$exe,0"
$smLink.Description = "理析学情 · 本机教学工作台"
$smLink.Save()

# Create/update Desktop shortcut unless opted out.
if (!$NoDesktopShortcut) {
    if ((Test-Path -LiteralPath $desktopShortcut) -and (Test-Path -LiteralPath $output)) {
        Copy-Item -LiteralPath $desktopShortcut -Destination (Join-Path $output "before-$build.lnk") -Force
    }
    $link = $shell.CreateShortcut($desktopShortcut)
    $link.TargetPath = $exe
    $link.Arguments = ""
    $link.WorkingDirectory = $dest
    $link.WindowStyle = 1
    $link.IconLocation = "$exe,0"
    $link.Description = "理析学情 · 本机教学工作台"
    $link.Save()
    $check = $shell.CreateShortcut($desktopShortcut)
    if ($check.TargetPath -ne $exe -or $check.WorkingDirectory -ne $dest -or $check.Arguments) {
        throw "桌面快捷方式校验失败"
    }
}

# Register Windows Apps & Features (HKCU Uninstall entry, zero admin privileges required).
$uninstallScript = Join-Path $dest "tools\uninstall.ps1"
if (Test-Path -LiteralPath $uninstallScript) {
    $regPath = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\LixiStudy"
    New-Item -Path $regPath -Force | Out-Null
    Set-ItemProperty -Path $regPath -Name "DisplayName" -Value "理析学情"
    Set-ItemProperty -Path $regPath -Name "DisplayVersion" -Value $productVersion
    Set-ItemProperty -Path $regPath -Name "Publisher" -Value "理析学情教学工作台"
    Set-ItemProperty -Path $regPath -Name "InstallLocation" -Value $dest
    Set-ItemProperty -Path $regPath -Name "DisplayIcon" -Value "$exe,0"
    Set-ItemProperty -Path $regPath -Name "UninstallString" -Value "powershell.exe -ExecutionPolicy Bypass -File `"$uninstallScript`""
    Set-ItemProperty -Path $regPath -Name "NoModify" -Value 1 -Type DWord
    Set-ItemProperty -Path $regPath -Name "NoRepair" -Value 1 -Type DWord
}

# Automatically prune older side-by-side installs while always preserving current, rollback, and running builds.
if ($KeepBuilds -gt 0) {
    $protected = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
    [void]$protected.Add($build)
    if ($previousBuild) { [void]$protected.Add($previousBuild) }
    foreach ($proc in (Get-Process -Name "理析学情" -ErrorAction SilentlyContinue)) {
        if ($proc.Path -and $proc.Path.StartsWith($programs + "\", [System.StringComparison]::OrdinalIgnoreCase)) {
            $bdir = $proc.Path.Substring($programs.Length + 1).Split("\")[0]
            if ($bdir) { [void]$protected.Add($bdir) }
        }
    }
    $allBuilds = Get-ChildItem -LiteralPath $programs -Directory -Force |
        Where-Object { $_.Name -match '^build-[a-z0-9_]+$' } |
        Sort-Object LastWriteTime -Descending
    foreach ($b in $allBuilds) {
        if ($protected.Count -ge $KeepBuilds) { break }
        [void]$protected.Add($b.Name)
    }
    $prunedCount = 0
    foreach ($b in $allBuilds) {
        if ($protected.Contains($b.Name)) { continue }
        try {
            Remove-Item -LiteralPath $b.FullName -Recurse -Force -ErrorAction Stop
            $prunedCount++
        } catch { }
    }
    if ($prunedCount -gt 0) {
        Write-Output "已自动清理 $prunedCount 个更早的历史安装版本（保留当前版本与上一可回滚版本）。"
    }
}

if (!$NoDesktopShortcut) { Write-Output $desktopShortcut }
Write-Output $startMenuShortcut
Write-Output $exe
