<#
  在学习机上以 root 跑一段 shell 脚本（这台机器刷过 boot，su 可用），把脚本推成文件再执行，避开引号地狱。
  用法：
    . tools\k8sh.ps1 -Adb C:\path\adb.exe -Ip 192.168.31.250
    Invoke-K8Sh @'
      id
      ls /data/misc/wifi
    '@
    Invoke-K8Sh "getprop ro.build.display.id" -NoRoot
#>
param([string]$Adb = 'adb', [string]$Ip = '192.168.31.250')
$script:ADB = $Adb
$script:SER = "${Ip}:5555"

function Invoke-K8Sh {
    param([string]$Script, [switch]$NoRoot, [int]$TimeoutSec = 60)
    $local = Join-Path $env:TEMP "k8_sh.sh"
    $txt = $Script -replace "`r`n", "`n"
    [IO.File]::WriteAllText($local, $txt, (New-Object System.Text.UTF8Encoding $false))
    $o = Join-Path $env:TEMP "k8_sh_out.txt"; $e = Join-Path $env:TEMP "k8_sh_err.txt"
    $p = Start-Process -FilePath $script:ADB -ArgumentList '-s', $script:SER, 'push', $local, '/sdcard/k8_sh.sh' -NoNewWindow -PassThru -RedirectStandardOutput $o -RedirectStandardError $e
    if (-not $p.WaitForExit(30000)) { $p.Kill(); "push TIMEOUT"; return }
    $cmd = if ($NoRoot) { 'sh /sdcard/k8_sh.sh' } else { 'su -c "sh /sdcard/k8_sh.sh"' }
    $p = Start-Process -FilePath $script:ADB -ArgumentList '-s', $script:SER, 'shell', $cmd -NoNewWindow -PassThru -RedirectStandardOutput $o -RedirectStandardError $e
    if (-not $p.WaitForExit($TimeoutSec * 1000)) { $p.Kill(); "shell TIMEOUT"; return }
    $out = Get-Content $o -Raw -ErrorAction SilentlyContinue
    $err = Get-Content $e -Raw -ErrorAction SilentlyContinue
    if ($out) { $out.TrimEnd() }
    if ($err) { "STDERR: " + $err.Trim() }
}
