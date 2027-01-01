@echo off
cd /d "%~dp0"

python "crop_labels.py"

if %errorlevel% neq 0 (
    echo.
    echo An error occurred. Press any key to close...
    pause >nul
)