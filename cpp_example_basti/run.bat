@echo off
echo Starting KUKA RSI Controller...
echo Press Ctrl+C to stop.
echo.

cd /d "%~dp0"

if not exist "build\Release\kuka_rsi_controller.exe" (
    echo Executable not found! Please run build.bat first.
    pause
    exit /b 1
)

build\Release\kuka_rsi_controller.exe
