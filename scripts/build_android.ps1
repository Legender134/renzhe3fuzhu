param(
    [string]$Python = $env:NINJA_BUILD_PYTHON,
    [string]$AndroidSdk = $env:ANDROID_HOME,
    [string]$JavaHome = $env:JAVA_HOME
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
if (-not $Python) { $Python = 'python' }
if (-not $JavaHome -or -not (Test-Path -LiteralPath (Join-Path $JavaHome 'bin/java.exe'))) {
    throw 'Set JAVA_HOME or -JavaHome to a JDK 17 directory.'
}
if (-not $AndroidSdk -or -not (Test-Path -LiteralPath (Join-Path $AndroidSdk 'platforms/android-35/android.jar'))) {
    throw 'Install Android SDK platform 35 and build-tools 35.0.0, then set ANDROID_HOME or -AndroidSdk.'
}
& $Python -c "import sys; assert sys.version_info[:2] == (3, 10), 'Python 3.10 is required'"
if ($LASTEXITCODE -ne 0) { throw 'Python 3.10 check failed.' }
$env:JAVA_HOME = $JavaHome
$env:ANDROID_HOME = $AndroidSdk
$env:NINJA_BUILD_PYTHON = $Python
if (-not $env:GRADLE_USER_HOME) { $env:GRADLE_USER_HOME = Join-Path $projectRoot '.local/gradle-cache' }
Push-Location $projectRoot
try {
    & $Python scripts/prepare_vendor.py
    if ($LASTEXITCODE -ne 0) { throw 'Vendor preparation failed.' }
    & $Python scripts/prepare_android_native.py --download
    if ($LASTEXITCODE -ne 0) { throw 'Native preparation failed.' }
    $signingDir = Join-Path $projectRoot '.local/signing'
    $debugKey = Join-Path $signingDir 'debug.keystore'
    if (-not (Test-Path -LiteralPath $debugKey)) {
        New-Item -ItemType Directory -Path $signingDir -Force | Out-Null
        & (Join-Path $JavaHome 'bin/keytool.exe') -genkeypair -keystore $debugKey -storepass android -keypass android -alias androiddebugkey -dname 'CN=Android Debug,O=Android,C=US' -keyalg RSA -keysize 2048 -validity 10000 -noprompt
        if ($LASTEXITCODE -ne 0) { throw 'Debug signing key creation failed.' }
    }
    & ./gradlew.bat :app:testX86_64DebugUnitTest :app:assembleDebug :app:lintX86_64Debug --console=plain
    if ($LASTEXITCODE -ne 0) { throw 'Android verification/build failed.' }
    Get-FileHash app/build/outputs/apk/arm64/debug/app-arm64-debug.apk, app/build/outputs/apk/x86_64/debug/app-x86_64-debug.apk -Algorithm SHA256
} finally {
    Pop-Location
}
