@echo off
echo === DroidBridge Android Companion (.apk) Builder ===

cd /d "%~dp0"

echo [1/3] Fetching Flutter packages...
call flutter pub get
if errorlevel 1 (
    echo Failed to fetch packages. Ensure Flutter SDK is on PATH.
    pause
    exit /b 1
)

echo [2/3] Building release APKs (arm64-v8a & armeabi-v7a)...
call flutter build apk --release --split-per-abi
if errorlevel 1 (
    echo Gradle APK build failed. Run 'flutter doctor' to verify Android SDK.
    pause
    exit /b 1
)

echo [3/3] Build complete! Output APKs:
echo %~dp0build\app\outputs\flutter-apk\app-arm64-v8a-release.apk
echo %~dp0build\app\outputs\flutter-apk\app-armeabi-v7a-release.apk
pause
