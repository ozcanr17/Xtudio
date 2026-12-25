@echo off
setlocal
cd /d "%~dp0"
set "PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1"
if exist "%~dp0runtime\python\python.exe" (
    "%~dp0runtime\python\python.exe" "%~dp0main.py" %*
) else (
    where py >nul 2>nul
    if errorlevel 1 (
        echo Python 3.13 x64 or the prepared portable runtime is required.
        if not defined RPA_STUDIO_NONINTERACTIVE pause
        exit /b 2
    )
    py -3.13 "%~dp0main.py" %*
)
set "RPA_EXIT=%errorlevel%"
if not "%RPA_EXIT%"=="0" if not defined RPA_STUDIO_NONINTERACTIVE pause
exit /b %RPA_EXIT%
