<#
  下载打包 APK 需要的工具链到工作目录（默认 <仓库>\.work，已 gitignore），约 380 MB：
    jdk\jdk-17.x              Temurin JDK 17（javac / d8 / keytool）
    bt\android-14             Android build-tools 34（aapt2 / zipalign / apksigner）
    platform\android-7.0      android.jar（API 24 = Android 7.0，和学习机一致）
    platform-tools\           adb
    vosk\vosk-android-0.3.47\ classes.jar + jni\armeabi-v7a\libvosk.so（从 android\libs 里的 AAR 解出来）
    vosk\jna-5.13.0\          classes.jar + jni\armeabi-v7a\libjnidispatch.so
    vosk\vosk-model-small-en-us-0.15\   Vosk 离线英文识别小模型（40 MB）
  用法：powershell -ExecutionPolicy Bypass -File tools\fetch_toolchain.ps1 [-WorkDir D:\k8work]
#>
param([string]$WorkDir = (Join-Path (Split-Path $PSScriptRoot -Parent) '.work'))
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = 'SilentlyContinue'
$repo = Split-Path $PSScriptRoot -Parent
New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
$dl = Join-Path $WorkDir '_downloads'
New-Item -ItemType Directory -Force -Path $dl | Out-Null

function Get-Zip([string]$name, [string]$url, [string]$destDir) {
    $zip = Join-Path $dl "$name.zip"
    if (-not (Test-Path $zip)) {
        Write-Host "下载 $name ..."
        Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing
    }
    if (Test-Path (Join-Path $destDir $name)) { Write-Host "已解压 $name"; return }
    $tmp = Join-Path $dl "${name}_x"
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Write-Host "解压 $name ..."
    Expand-Archive -Path $zip -DestinationPath $tmp -Force
    # 压缩包里通常有一层顶层目录，把它挪到 destDir 下
    $top = Get-ChildItem $tmp | Select-Object -First 1
    if ((Get-ChildItem $tmp).Count -eq 1 -and $top.PSIsContainer) { Move-Item $top.FullName (Join-Path $destDir $name) }
    else { Move-Item $tmp (Join-Path $destDir $name) }
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}

Get-Zip 'jdk-17'       'https://api.adoptium.net/v3/binary/latest/17/ga/windows/x64/jdk/hotspot/normal/eclipse?project=jdk' (Join-Path $WorkDir 'jdk')
Get-Zip 'android-14'   'https://dl.google.com/android/repository/build-tools_r34-windows.zip'  (Join-Path $WorkDir 'bt')
Get-Zip 'android-7.0'  'https://dl.google.com/android/repository/platform-24_r02.zip'         (Join-Path $WorkDir 'platform')
Get-Zip 'platform-tools' 'https://dl.google.com/android/repository/platform-tools-latest-windows.zip' $WorkDir

# Vosk / JNA 的 AAR（仓库里自带，Apache 2.0）：解出 classes.jar 和 armeabi-v7a 的 so
foreach ($aar in Get-ChildItem (Join-Path $repo 'android\libs') -Filter *.aar) {
    $name = [IO.Path]::GetFileNameWithoutExtension($aar.Name)
    $dest = Join-Path $WorkDir "vosk\$name"
    if (Test-Path (Join-Path $dest 'classes.jar')) { Write-Host "已解压 $name"; continue }
    $z = Join-Path $dl "$name.aar.zip"; Copy-Item $aar.FullName $z -Force
    $tmp = Join-Path $dl "${name}_aar"; if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Archive -Path $z -DestinationPath $tmp -Force
    New-Item -ItemType Directory -Force -Path "$dest\jni\armeabi-v7a" | Out-Null
    Copy-Item (Join-Path $tmp 'classes.jar') "$dest\classes.jar"
    Copy-Item (Join-Path $tmp 'jni\armeabi-v7a\*.so') "$dest\jni\armeabi-v7a\"
    Remove-Item $tmp -Recurse -Force
}

Get-Zip 'vosk-model-small-en-us-0.15' 'https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip' (Join-Path $WorkDir 'vosk')

Write-Host "工具链就绪：$WorkDir"
