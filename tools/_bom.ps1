# 给仓库里所有 .ps1 补 UTF-8 BOM（Windows PowerShell 5.1 读中文注释必须），然后按参数执行一个脚本
# 用法：pwsh -File tools\_bom.ps1 -Run tools\_t.ps1 -Args2 gk
param([string]$Run = '', [string[]]$Args2 = @())
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$root = Split-Path $PSScriptRoot -Parent
$bom = New-Object Text.UTF8Encoding($true)
$n = 0
foreach ($f in Get-ChildItem $root -Recurse -Filter *.ps1) {
    $b = [IO.File]::ReadAllBytes($f.FullName)
    if ($b.Length -gt 3 -and $b[0] -ne 0xEF) { [IO.File]::WriteAllText($f.FullName, [Text.Encoding]::UTF8.GetString($b), $bom); $n++ }
}
"BOM added: $n"
if ($Run) { & $Run @Args2 }
