@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-savdoos.ps1"
if errorlevel 1 (
    echo.
    echo SavdoOS could not be started. Read the error above.
    pause
    exit /b 1
)
endlocal
