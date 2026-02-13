@echo off
echo Building KUKA RSI Controller (C++)...
echo.

cd /d "%~dp0"

if not exist build (
    mkdir build
)

cd build

echo Running CMake...
cmake .. -G "Visual Studio 17 2022" -A x64
if errorlevel 1 (
    echo CMake configuration failed!
    pause
    exit /b 1
)

echo.
echo Building with 6 threads...
cmake --build . --config Release -j 6
if errorlevel 1 (
    echo Build failed!
    pause
    exit /b 1
)

echo.
echo Build successful!
echo Executable: %~dp0build\Release\kuka_rsi_controller.exe
pause
