<#
  WebView 远程调试小工具：通过 Chrome DevTools 协议在学习机的页面上执行 JS、读 console。
  用法：
    . tools\devtools.ps1 -Adb C:\path\adb.exe          （先 dot-source；机器 IP 用 -Ip 指定）
    Invoke-WebView -Js "window.innerHeight"
    Invoke-WebView -Js "document.getElementById('inp').value" -Console
  页面里留了调试钩子 window.__v（Mic、语音状态 st()、listen/exit/tap），AI 助手页可用。
  注意：Page.captureScreenshot 在这台机器上不回包，截图请用 adb shell screencap -p。
#>
param([string]$Adb = 'adb', [string]$Ip = '192.168.31.250', [int]$Port = 19222)
$script:Adb = $Adb
$script:Ser = "${Ip}:5555"
$script:DevPort = $Port
$script:WebViewPid = $null
function Get-WebViewTarget {
    if (-not $script:WebViewPid) {
        $pid_line = (& $script:Adb -s $script:Ser shell "pidof com.k8trainer.app") -join ''
        if (-not $pid_line.Trim()) { throw 'app not running' }
        $script:WebViewPid = $pid_line.Trim()
    }
    & $script:Adb -s $script:Ser forward "tcp:$script:DevPort" "localabstract:webview_devtools_remote_$($script:WebViewPid)" | Out-Null
    $json = & "$env:SystemRoot\System32\curl.exe" -s "http://127.0.0.1:$script:DevPort/json" | ConvertFrom-Json
    $page = $json | Where-Object { $_.url -like '*8766*' } | Select-Object -First 1
    if (-not $page) { throw "no page: $($json | ConvertTo-Json -Compress)" }
    return $page
}
function Invoke-WebView {
    param([string]$Js, [switch]$Console, [int]$WaitMs = 600)
    $page = Get-WebViewTarget
    $ws = New-Object System.Net.WebSockets.ClientWebSocket
    $ct = [Threading.CancellationToken]::None
    $ws.ConnectAsync([Uri]$page.webSocketDebuggerUrl, $ct).Wait(5000) | Out-Null
    $script:did = 0
    function Send($method, $params) {
        $script:did++
        $obj = @{ id = $script:did; method = $method }
        if ($params) { $obj.params = $params }
        $txt = $obj | ConvertTo-Json -Compress -Depth 5
        $bytes = [Text.Encoding]::UTF8.GetBytes($txt)
        $seg = New-Object System.ArraySegment[byte] -ArgumentList @(,$bytes)
        $ws.SendAsync($seg, [System.Net.WebSockets.WebSocketMessageType]::Text, $true, $ct).Wait(5000) | Out-Null
    }
    function Recv {
        $buf = New-Object byte[] 262144
        $sb = New-Object Text.StringBuilder
        try {
            do {
                $seg = New-Object System.ArraySegment[byte] -ArgumentList @(,$buf)
                $t = $ws.ReceiveAsync($seg, $ct)
                [void]$t.Wait(8000)
                [void]$sb.Append([Text.Encoding]::UTF8.GetString($buf, 0, $t.Result.Count))
            } while (-not $t.Result.EndOfMessage)
        } catch { return $null }
        return $sb.ToString()
    }
    $results = @()
    $want = 0
    if ($Console) { Send 'Runtime.enable' @{}; Send 'Log.enable' @{} }
    if ($Js) { Send 'Runtime.evaluate' @{ expression = $Js; returnByValue = $true }; $want++ }
    if ($WaitMs -gt 600 -and -not $Console) { Start-Sleep -Milliseconds $WaitMs }
    $deadline = (Get-Date).AddSeconds(12)
    $errs = 0
    while ($want -gt 0 -and (Get-Date) -lt $deadline) {
        $raw = Recv
        if (-not $raw) { $errs++; if ($errs -gt 3) { break }; continue }
        $m = $raw | ConvertFrom-Json
        if ($m.id) {
            if ($m.error) { $results += ("error: " + ($m.error | ConvertTo-Json -Compress -Depth 4)) }
            elseif ($m.result -and $m.result.PSObject.Properties['exceptionDetails']) { $results += ("exception: " + ($m.result.exceptionDetails | ConvertTo-Json -Compress -Depth 4)) }
            elseif ($m.result -and $m.result.PSObject.Properties['result']) { $results += ("" + $m.result.result.value) }
            else { $results += ($m | ConvertTo-Json -Compress -Depth 4) }
            if ($want -eq 1 -and -not $Console) { break }
            $want--
        } elseif ($m.method -like 'Log.*' -or $m.method -like 'Runtime.console*') {
            $results += ("console: " + ($m.params | ConvertTo-Json -Compress -Depth 4))
        }
    }
    $ws.Dispose()
    return $results
}
