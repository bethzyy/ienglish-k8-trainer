<#
  组装 APK 的 assets 目录：网页(web\) + 题库(content\) + Vosk 离线模型 + 密钥配置 k8_config.json
  密钥放 secrets\glm_key.txt 和 secrets\dashscope_key.txt（各一行、只放 key；目录已 gitignore），或设环境变量 GLM_KEY / DASHSCOPE_KEY
    - 智谱 GLM key（https://open.bigmodel.cn）：训练机的 AI 评分纠偏 + AI 学习助手（默认免费模型 glm-4.5-flash）
    - 阿里 DashScope key（https://dashscope.aliyun.com）：在线语音识别 qwen3-asr-flash
  用法：powershell -ExecutionPolicy Bypass -File android\prepare_assets.ps1 [-WorkDir D:\k8work]
#>
param([string]$WorkDir = (Join-Path (Split-Path $PSScriptRoot -Parent) '.work'))
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$assets = Join-Path $WorkDir 'app\assets'
New-Item -ItemType Directory -Force -Path "$assets\web", "$assets\content", "$assets\audio", "$assets\vosk-model" | Out-Null

# index/app/style = 训练机；chat.html/chat.js/mic.js/assistant_prompt.txt = AI 学习助手（mic.js 麦克风语音输入，查一查也用）；lookup.html = 查一查（百度汉语/百科）
foreach ($f in 'index.html', 'app.js', 'style.css', 'chat.html', 'chat.js', 'mic.js', 'assistant_prompt.txt', 'lookup.html') { Copy-Item (Join-Path $repo "web\$f") "$assets\web\" -Force }
foreach ($f in 'items.json', 'papers.json') { Copy-Item (Join-Path $repo "content\$f") "$assets\content\" -Force }
robocopy (Join-Path $repo 'content\audio') "$assets\audio" *.mp3 /MIR /NFL /NDL /NJH /NJS /NP | Out-Null

$mdl = Join-Path $WorkDir 'vosk\vosk-model-small-en-us-0.15'
if (-not (Test-Path "$mdl\am\final.mdl")) {
    # 有的解压方式会多套一两层同名目录：找到 am\final.mdl 所在的那一层
    $found = Get-ChildItem $mdl -Recurse -Filter final.mdl -ErrorAction SilentlyContinue | Where-Object { $_.Directory.Name -eq 'am' } | Select-Object -First 1
    if ($found) { $mdl = $found.Directory.Parent.FullName }
}
if (-not (Test-Path "$mdl\am\final.mdl")) { throw "没有 Vosk 模型：先跑 tools\fetch_toolchain.ps1" }
robocopy $mdl "$assets\vosk-model" /MIR /NFL /NDL /NJH /NJS /NP | Out-Null

function Get-Key([string]$envName, [string]$file) {
    $v = [Environment]::GetEnvironmentVariable($envName)
    $p = Join-Path $repo "secrets\$file"
    if (-not $v -and (Test-Path $p)) { $v = [IO.File]::ReadAllText($p) }
    if (-not $v) { throw "缺少密钥：把 key 放到 secrets\$file（一行），或设置环境变量 $envName" }
    if ($v -match 'sk-[0-9a-zA-Z]{16,}') { return $Matches[0] }   # 文件里有别的文字也没关系
    return $v.Trim()
}
$glmKey = Get-Key 'GLM_KEY' 'glm_key.txt'
$aliKey = Get-Key 'DASHSCOPE_KEY' 'dashscope_key.txt'
if ($glmKey.Length -lt 20) { throw "GLM key 太短：[$glmKey]" }
if ($aliKey.Length -lt 20) { throw "DashScope key 太短：[$aliKey]" }

$cfgModel = if ($env:GLM_MODEL) { $env:GLM_MODEL } else { 'glm-5.4' }                 # 勾"深度思考"用的套餐模型
$cfgFree  = if ($env:GLM_FREE_MODEL) { $env:GLM_FREE_MODEL } else { 'glm-4.5-flash' } # 默认免费模型
$cfgAsr   = if ($env:ASR_MODEL) { $env:ASR_MODEL } else { 'qwen3-asr-flash' }
$cfg = "{`n  `"glm_key`": `"$glmKey`",`n  `"glm_model`": `"$cfgModel`",`n  `"chat_free_model`": `"$cfgFree`",`n  `"dashscope_key`": `"$aliKey`",`n  `"asr_model`": `"$cfgAsr`"`n}`n"
[IO.File]::WriteAllText("$assets\k8_config.json", $cfg, (New-Object System.Text.UTF8Encoding $false))
Write-Host "k8_config.json 已生成：glm=$($glmKey.Length) 字符，dashscope=$($aliKey.Length) 字符，模型 $cfgFree / $cfgModel / $cfgAsr"

$n = (Get-ChildItem "$assets\audio" -File).Count
$mb = [math]::Round(((Get-ChildItem $assets -Recurse -File | Measure-Object Length -Sum).Sum) / 1MB, 1)
Write-Host "assets 就绪：audio=$n 个，共 $mb MB"
