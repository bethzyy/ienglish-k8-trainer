<#
  把 APK 装到学习机，并做装完必做的几项设置（少一样体验就不对）：
    1. adb connect 学习机（Wi-Fi 调试端口 5555，机器灭屏深睡时 adb 会掉线，先按电源键唤醒）
    2. install -r 覆盖安装（换了签名会失败，要先卸载：adb uninstall com.k8trainer.app）
       这台机器的无线 adb 传整包会断（adbd 卡死，见 docs 21.24），装不上会自动改成分块 base64 传、逐块校验、机器上拼回再装
    3. 悬浮窗权限 appops SYSTEM_ALERT_WINDOW allow（iEnglish 页面上的"← 回训练机"浮按钮要它）
    4. 设成默认桌面，并禁掉 iEnglish 的桌面入口和没用的 Launcher3（这台 ROM 开机把"排在最前面的"桌面组件设成默认桌面，
       iEnglish 排第一，所以每次开机它都抢回去、先冒出登录页；禁掉之后训练机就是唯一的桌面。App 回到前台时会再维持一次）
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
$out = (& $Adb -s $ser install -r $apk 2>&1) -join ' '
if ($out -match 'UPDATE_INCOMPATIBLE') { throw "签名不一致：先卸载旧版 adb -s $ser uninstall com.k8trainer.app（会丢做题记录）" }
if ($LASTEXITCODE -ne 0 -or $out -notmatch 'Success') {
    # 这台机器的无线 adb 传整包会断：adbd 碰到 APK 里某些字节内容就卡死不再应答（见 docs/K8刷机经验_完整记录.md 21.24）。
    # 退路：切成 2 MB 小块转成 base64 文本逐块传（字节变了就不触发）、逐块 md5 校验，机器上拼回整包再 pm install。
    Write-Host "== 整包装不上（$($out.Trim())），改用分块方式（约 10 分钟，机器不用动）"
    $script:partsOk = 0
    function Install-Chunked {
        $tmp = Join-Path $env:TEMP ('k8parts-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
        New-Item -ItemType Directory -Force -Path $tmp | Out-Null
        $md5s = @{}
        $fs = [IO.File]::OpenRead($apk); $i = 0
        $md5 = [Security.Cryptography.MD5]::Create()
        try {
            while ($fs.Position -lt $fs.Length) {
                $len = [int][Math]::Min(2MB, $fs.Length - $fs.Position); $buf = New-Object byte[] $len
                [void]$fs.Read($buf, 0, $len)
                $name = 'p{0:d3}' -f $i
                [IO.File]::WriteAllText((Join-Path $tmp $name), [Convert]::ToBase64String($buf), (New-Object Text.ASCIIEncoding))   # 不加换行：toybox base64 -d 遇到 \r 会停
                $md5s[$name] = ([BitConverter]::ToString($md5.ComputeHash($buf)) -replace '-', '').ToLower()
                $i++
            }
        } finally { $fs.Close() }
        $hasSu = ((& $Adb -s $ser shell "su -c id" 2>$null) -join ' ') -match 'uid=0'
        if ($hasSu) {
            # 有 root（刷过 su 的机器）就挂个看门狗：adbd 卡死时每 45 秒 stop/start 一次，不用重启机器
            $watch = "#!/system/bin/sh`nn=0`nwhile [ -e /data/local/tmp/k8_adbd_watch ] && [ `$n -lt 30 ]; do sleep 45; stop adbd; start adbd; n=`$((n+1)); done`n"
            [IO.File]::WriteAllText((Join-Path $tmp 'k8watch.sh'), $watch, (New-Object Text.ASCIIEncoding))
            & $Adb -s $ser push (Join-Path $tmp 'k8watch.sh') /data/local/tmp/k8watch.sh 2>$null | Out-Null
            & $Adb -s $ser shell "touch /data/local/tmp/k8_adbd_watch; su -c 'nohup sh /data/local/tmp/k8watch.sh >/dev/null 2>&1 &'" 2>$null | Out-Null
        }
        & $Adb -s $ser shell "rm -f /data/local/tmp/p[0-9][0-9][0-9]*" 2>$null | Out-Null
        foreach ($name in ($md5s.Keys | Sort-Object)) {
            $done = $false
            for ($try = 0; $try -lt 6 -and -not $done; $try++) {
                & $Adb connect $ser 2>$null | Out-Null
                $have = ((& $Adb -s $ser shell "base64 -d /data/local/tmp/$name.b64 > /data/local/tmp/$name 2>/dev/null; md5sum /data/local/tmp/$name" 2>$null) -join ' ').Trim()
                if ($have -match $md5s[$name]) { $done = $true; break }
                & $Adb -s $ser push (Join-Path $tmp $name) /data/local/tmp/$name.b64 2>&1 | Out-Null
                Start-Sleep -Seconds 6
                $have = ((& $Adb -s $ser shell "base64 -d /data/local/tmp/$name.b64 > /data/local/tmp/$name 2>/dev/null; md5sum /data/local/tmp/$name" 2>$null) -join ' ').Trim()
                if ($have -match $md5s[$name]) { $done = $true } else { Start-Sleep -Seconds 20 }   # adbd 大概卡死了，等看门狗 45 秒后把它拉起来
            }
            if (-not $done) { throw "分块 $name 传不上去（试了 6 次）" }
            $script:partsOk++
            if ($script:partsOk % 10 -eq 0) { Write-Host "   已传 $($script:partsOk) / $($md5s.Count)" }
        }
        # 装之前停掉看门狗：stop adbd 会杀掉它的子进程，装到一半的 pm install 会被杀
        & $Adb -s $ser shell "rm -f /data/local/tmp/k8_adbd_watch /data/local/tmp/p*.b64" 2>$null | Out-Null
        if ($hasSu) { Start-Sleep -Seconds 50 }
        & $Adb connect $ser 2>$null | Out-Null
        $pcMd5 = (Get-FileHash $apk -Algorithm MD5).Hash.ToLower()
        $joined = ((& $Adb -s $ser shell "cd /data/local/tmp && cat p[0-9][0-9][0-9] > k8.apk && md5sum k8.apk" 2>$null) -join ' ')
        if ($joined -notmatch $pcMd5) { throw "机器上拼回来的整包 md5 不对：$joined" }
        Write-Host "== 整包已核对一致，开始安装"
        $before = ((& $Adb -s $ser shell "dumpsys package com.k8trainer.app | grep lastUpdateTime" 2>$null) -join ' ')
        # 后台装：su 起的进程活得过 adbd 重启；没有 su 就普通后台跑
        if ($hasSu) { & $Adb -s $ser shell "nohup su -c 'pm install -r /data/local/tmp/k8.apk > /data/local/tmp/k8install.log 2>&1' >/dev/null 2>&1 &" }
        else { & $Adb -s $ser shell "nohup sh -c 'pm install -r /data/local/tmp/k8.apk > /data/local/tmp/k8install.log 2>&1' >/dev/null 2>&1 &" }
        $res = ''
        for ($i = 0; $i -lt 60; $i++) {
            Start-Sleep -Seconds 10
            & $Adb connect $ser 2>$null | Out-Null
            $res = ((& $Adb -s $ser shell "su -c 'cat /data/local/tmp/k8install.log' 2>/dev/null || cat /data/local/tmp/k8install.log" 2>$null) -join ' ')
            $after = ((& $Adb -s $ser shell "dumpsys package com.k8trainer.app | grep lastUpdateTime" 2>$null) -join ' ')
            if ($res -match 'Success|Failure|Error' -or ($after -and $after -ne $before)) { if ($after -ne $before) { $res = "Success（lastUpdateTime 已更新）" }; break }
        }
        & $Adb -s $ser shell "rm -f /data/local/tmp/k8.apk /data/local/tmp/p[0-9][0-9][0-9]* /data/local/tmp/k8install.log /data/local/tmp/k8watch.sh" 2>$null | Out-Null
        Remove-Item -Recurse -Force $tmp
        if ($res -notmatch 'Success') { throw "分块安装也没成：$res" }
        Write-Host $res
    }
    Install-Chunked
}

Write-Host "== 悬浮窗权限 + 默认桌面 + 无障碍服务"
& $Adb -s $ser shell appops set com.k8trainer.app SYSTEM_ALERT_WINDOW allow
& $Adb -s $ser shell cmd package set-home-activity com.k8trainer.app/.MainActivity
# 开机不出现 iEnglish 登录页的关键：靠刷机时装的 /system/bin/su 禁掉这两个桌面组件（状态重启后保留）。没有 su 就只剩 BootReceiver 兜底（登录页会先闪一下）
& $Adb -s $ser shell "su -c 'pm disable com.android.launcher3/.Launcher'" 2>$null | Out-Null
& $Adb -s $ser shell "su -c 'pm disable com.ReadApp.client/com.readapp.newreadappeng.AppActivity'" 2>$null | Out-Null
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
& $Adb -s $ser shell "cmd package resolve-activity -a android.intent.action.MAIN -c android.intent.category.HOME | grep name="
Write-Host "如果首页没有出现训练机而是 iEnglish，请在设置里手动开一次无障碍服务「K8 返回按钮」，并把桌面切回「听说训练机」。"
