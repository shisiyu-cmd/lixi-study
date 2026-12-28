param(
    [switch]$PurgeUserData,
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$local = [Environment]::GetFolderPath("LocalApplicationData")
$programs = Join-Path $local "Programs\LixiStudy"
$profileDir = Join-Path $local "LixiStudy"
$desktopShortcut = Join-Path ([Environment]::GetFolderPath("DesktopDirectory")) "理析学情.lnk"
$startMenuDir = Join-Path ([Environment]::GetFolderPath("Programs")) "理析学情"
$regPath = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\LixiStudy"

$running = Get-Process -Name "理析学情" -ErrorAction SilentlyContinue
if ($running) {
    throw "请先保存工作并关闭正在运行的「理析学情」窗口，再执行卸载。"
}

$shell = New-Object -ComObject WScript.Shell
if (Test-Path -LiteralPath $desktopShortcut) {
    $link = $shell.CreateShortcut($desktopShortcut)
    if ($link.TargetPath.StartsWith("$programs\", [StringComparison]::OrdinalIgnoreCase)) {
        Remove-Item -LiteralPath $desktopShortcut -Force
    }
}
if (Test-Path -LiteralPath $startMenuDir) {
    Remove-Item -LiteralPath $startMenuDir -Recurse -Force
}
if (Test-Path -LiteralPath $regPath) {
    Remove-Item -Path $regPath -Recurse -Force
}
$currentLink = Join-Path $programs "current"
if (Test-Path -LiteralPath $currentLink) {
    try { [IO.Directory]::Delete($currentLink, $false) } catch { cmd /c rmdir "$currentLink" | Out-Null }
}
if (Test-Path -LiteralPath $programs) {
    Remove-Item -LiteralPath $programs -Recurse -Force
}

Write-Output "已卸载「理析学情」应用程序、快捷方式及系统卸载入口。"

if ($PurgeUserData) {
    if (!$Force) {
        $confirm = Read-Host "高风险操作：确定永久删除本机教学数据目录（$profileDir）？请输入 DELETE 确认"
        if ($confirm -ne "DELETE") {
            Write-Output "已取消删除个人数据，数据保留于：$profileDir"
            return
        }
    }
    if (Test-Path -LiteralPath $profileDir) {
        Remove-Item -LiteralPath $profileDir -Recurse -Force
        Write-Output "已清理本机数据目录：$profileDir"
    }
} else {
    Write-Output "已默认保留您的全部本机教学数据、试卷原图与历史备份：$profileDir"
}
