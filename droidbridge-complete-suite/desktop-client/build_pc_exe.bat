@echo off
setlocal enabledelayedexpansion
echo === DroidBridge PC Desktop (.exe) Builder ===

cd /d "%~dp0"

if not exist ".venv" (
    echo [1/4] Creating Python virtual environment...
    python -m venv .venv
)

call .venv\Scripts\activate.bat
echo [2/4] Installing dependencies...
pip install --upgrade pip
pip install -r requirements.txt

if not exist "platform-tools\adb.exe" (
    echo [3/4] Downloading Android Platform Tools ^(ADB^)...
    powershell -Command "Invoke-WebRequest -Uri 'https://dl.google.com/android/repository/platform-tools-latest-windows.zip' -OutFile 'platform-tools.zip'"
    powershell -Command "Expand-Archive -Path 'platform-tools.zip' -DestinationPath '.' -Force"
    del platform-tools.zip
)

echo [4/4] Compiling standalone DroidBridge.exe via PyInstaller...
pyinstaller --noconfirm --onefile --windowed ^
    --name "DroidBridge" ^
    --add-data "ui;ui" ^
    --add-data "platform-tools;platform-tools" ^
    main.py

echo.
echo Build complete: %~dp0dist\DroidBridge.exe
pause
