<#
  打包 K8 训练机 APK（不用 Gradle）：aapt2 -> javac -> d8 -> zipalign -> apksigner
  源码在本目录（AndroidManifest.xml / res / src），工具链和 assets 在 -WorkDir（见 tools\fetch_toolchain.ps1 和 prepare_assets.ps1）
  需要 Python 3（fix_apk_assets.py 修 Windows 版 aapt2 写反斜杠的 bug）
  产物：<WorkDir>\out\k8-trainer.apk（约 125 MB）
  签名：<WorkDir>\k8.jks，第一次自动生成。换电脑打包 = 换了签名，装之前要先卸载旧版（会丢做题记录）
  用法：powershell -ExecutionPolicy Bypass -File android\build.ps1 [-WorkDir D:\k8work]
#>
param([string]$WorkDir = (Join-Path (Split-Path $PSScriptRoot -Parent) '.work'))
$ErrorActionPreference = 'Stop'
$app = $PSScriptRoot
$JDK = Get-ChildItem (Join-Path $WorkDir 'jdk') -Directory | Select-Object -First 1 | ForEach-Object FullName
$BT  = Get-ChildItem (Join-Path $WorkDir 'bt')  -Directory | Select-Object -First 1 | ForEach-Object FullName
$AJ  = Get-ChildItem (Join-Path $WorkDir 'platform') -Recurse -Filter android.jar | Select-Object -First 1 | ForEach-Object FullName
$out = Join-Path $WorkDir 'out'
$assets = Join-Path $WorkDir 'app\assets'
$voskJar = Join-Path $WorkDir 'vosk\vosk-android-0.3.47\classes.jar'
$jnaJar  = Join-Path $WorkDir 'vosk\jna-5.13.0\classes.jar'
$libs    = @((Join-Path $WorkDir 'vosk\vosk-android-0.3.47\jni\armeabi-v7a\libvosk.so'), (Join-Path $WorkDir 'vosk\jna-5.13.0\jni\armeabi-v7a\libjnidispatch.so'))
foreach ($p in @($JDK, $BT, $AJ, $assets, $voskJar, $jnaJar) + $libs) { if (-not $p -or -not (Test-Path $p)) { throw "缺文件：$p（先跑 tools\fetch_toolchain.ps1 和 prepare_assets.ps1）" } }
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw "需要 Python 3（PATH 里有 python）" }
$env:JAVA_HOME = $JDK
if (Test-Path $out) { Remove-Item $out -Recurse -Force }
New-Item -ItemType Directory -Force -Path "$out\classes", "$out\dex" | Out-Null

$ErrorActionPreference = 'Continue'
function Step($name, [scriptblock]$sb) {
    Write-Host "== $name"
    $msgs = & $sb 2>&1
    $msgs | Where-Object { $_ -notmatch 'CategoryInfo|FullyQualifiedErrorId|^\s*At |^\+ |RemoteException|^\s*$|warning' } | ForEach-Object { "   $_" }
    if ($LASTEXITCODE -ne 0) { throw "step failed: $name (exit $LASTEXITCODE)" }
}
Step 'aapt2 compile' { & "$BT\aapt2.exe" compile --dir "$app\res" -o "$out\res.zip" }
Step 'aapt2 link'   { & "$BT\aapt2.exe" link -o "$out\base.apk" -I $AJ --manifest "$app\AndroidManifest.xml" "$out\res.zip" --min-sdk-version 24 --target-sdk-version 24 -A $assets }
Step 'fix asset names' { python -X utf8 "$app\fix_apk_assets.py" "$out\base.apk" }
Step 'javac' {
    $src = Get-ChildItem "$app\src" -Recurse -Filter *.java | ForEach-Object FullName
    & "$JDK\bin\javac.exe" --release 8 -encoding UTF-8 -classpath "$AJ;$voskJar;$jnaJar" -d "$out\classes" $src
}
Step 'd8' {
    $cls = Get-ChildItem "$out\classes" -Recurse -Filter *.class | ForEach-Object FullName
    & "$JDK\bin\java.exe" -cp "$BT\lib\d8.jar" com.android.tools.r8.D8 --release --min-api 24 --lib $AJ --output "$out\dex" $cls $voskJar $jnaJar
}
Step 'add dex + libs' {
    Add-Type -AssemblyName System.IO.Compression; Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::Open("$out\base.apk", [IO.Compression.ZipArchiveMode]::Update)
    Get-ChildItem "$out\dex" -Filter *.dex | ForEach-Object {
        [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $_.FullName, $_.Name, [IO.Compression.CompressionLevel]::Optimal) | Out-Null
    }
    foreach ($so in $libs) {
        [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $so, "lib/armeabi-v7a/$([IO.Path]::GetFileName($so))", [IO.Compression.CompressionLevel]::Optimal) | Out-Null
    }
    $zip.Dispose()
}
Step 'zipalign' { & "$BT\zipalign.exe" -f -p 4 "$out\base.apk" "$out\trainer-aligned.apk" }
$ks = Join-Path $WorkDir 'k8.jks'
Step 'keystore' { if (-not (Test-Path $ks)) { & "$JDK\bin\keytool.exe" -genkeypair -keystore $ks -alias k8 -keyalg RSA -keysize 2048 -validity 10000 -storepass k8k8k8 -keypass k8k8k8 -dname 'CN=K8 Trainer, O=Home' } }
Step 'apksigner' { & "$JDK\bin\java.exe" -jar "$BT\lib\apksigner.jar" sign --ks $ks --ks-pass pass:k8k8k8 --key-pass pass:k8k8k8 --out "$out\k8-trainer.apk" "$out\trainer-aligned.apk" }
Write-Host "APK: $out\k8-trainer.apk $([math]::Round((Get-Item "$out\k8-trainer.apk").Length/1MB,1)) MB"
