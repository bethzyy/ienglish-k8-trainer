<#
  把 APK 装到学习机，并做装完必做的几项设置（少一样体验就不对）：
    1. adb connect 学习机（Wi-Fi 调试端口 5555，机器灭屏深睡时 adb 会掉线，先按电源键唤醒）
    2. install -r 覆盖安装（换了签名会失败，要先卸载：adb uninstall com.k8trainer.app）
    3. 悬浮窗权限 appops SYSTEM_ALERT_WINDOW allow（iEnglish 页面上的"← 回训练机"浮按钮要它）
    4. 设成默认桌面（iEnglish 每次运行都会抢回去，所以开机靠 BootReceiver 点名启动，不靠这个）
    5. 开启无障碍服务 ReturnService（浮按钮的本体）
    6. 启动训练机
  用法：powershell -ExecutionPolicy Bypass -File tools\install.ps1 -Ip 192.168.31.250 [-WorkDir D:\k8work] [-Adb C:\adb\adb.exe]
#>
param([string]$Ip = '192.168.31.250', [string]$WorkDir = (Join-Path (Split-Path $PSScriptRoot -Parent) '.work'), [string]$Adb = '', [switch]$Build)
$ErrorActionPreference = 'Continue'
$repo = Split-Path $PSScriptRoot -Parent
if (-not $Adb) { $Adb = Join-Path $WorkDir 'platform-tools\adb.exe'; if (-not (Test-Path $Adb)) { $Adb = 'adb' } }
$apk = Join-Path $WorkDir 'out\k8-trainer.apk'
# 没有 APK 或带 -Build：先打包（prepare_assets -> build）
if ($Build -or -not (Test-Path $apk)) {
    if (-not (Test-Path (Join-Path $WorkDir 'vosk\vosk-model-small-en-us-0.15'))) { throw "工具链没下载：先跑 tools\fetch_toolchain.ps1" }
    & (Join-Path $repo 'android\prepare_assets.ps1') -WorkDir $WorkDir
    if ($LASTEXITCODE -ne 0) { throw "prepare_assets 失败" }
    & (Join-Path $repo 'android\build.ps1') -WorkDir $WorkDir
    if ($LASTEXITCODE -ne 0) { throw "build 失败" }
}
if (-not (Test-Path $apk)) { throw "没有 APK：$apk" }
$ser = "${Ip}:5555"
& $Adb connect $ser | Out-Null
$state = (& $Adb -s $ser get-state 2>&1 | Out-String).Trim()
if ($state -ne 'device') { throw "连不上 $ser（state=$state）。确认学习机和工作机在同一个 Wi-Fi、机器亮着；USB 线连的话去掉 -Ip 用 adb devices 看序列号。" }
& $Adb -s $ser shell input keyevent KEYCODE_WAKEUP

Write-Host "== 安装 APK（约 2-5 分钟，机器慢是正常的）"
& $Adb -s $ser install -r $apk
if ($LASTEXITCODE -ne 0) { throw "安装失败。如果是签名不一致（INSTALL_FAILED_UPDATE_INCOMPATIBLE），先卸载旧版：adb -s $ser uninstall com.k8trainer.app（会丢做题记录）" }

Write-Host "== 悬浮窗权限 + 默认桌面 + 无障碍服务"
& $Adb -s $ser shell appops set com.k8trainer.app SYSTEM_ALERT_WINDOW allow
& $Adb -s $ser shell cmd package set-home-activity com.k8trainer.app/.MainActivity
$svc = (& $Adb -s $ser shell settings get secure enabled_accessibility_services) -join ''
if ($svc -notmatch 'com\.k8trainer\.app/\.ReturnService') {
    $new = if ($svc -and $svc -ne 'null') { "$svc`:com.k8trainer.app/.ReturnService" } else { 'com.k8trainer.app/.ReturnService' }
    & $Adb -s $ser shell settings put secure enabled_accessibility_services $new
}
& $Adb -s $ser shell settings put secure accessibility_enabled 1
& $Adb -s $ser shell am start -n com.k8trainer.app/.MainActivity
Write-Host "== 完成。检查："
& $Adb -s $ser shell appops get com.k8trainer.app SYSTEM_ALERT_WINDOW
& $Adb -s $ser shell settings get secure enabled_accessibility_services
Write-Host "如果首页没有出现训练机而是 iEnglish，请在设置里手动开一次无障碍服务「K8 返回按钮」，并把桌面切回「听说训练机」。"
