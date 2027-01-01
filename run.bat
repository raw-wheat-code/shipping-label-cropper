@echo off
echo Please select PDF file to crop
echo (Please wait...)
cd /d "%~dp0"

set "LABEL_CROPPER_PROMPT_SHOWN=1"
python "crop_labels.py"

if %errorlevel% neq 0 (
    echo.
    echo An error occurred. Press any key to close...
    pause >nul
)