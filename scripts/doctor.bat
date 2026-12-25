@echo off
setlocal
cd /d "%~dp0.."
if exist "%~dp0..\runtime\python\python.exe" (
    "%~dp0..\runtime\python\python.exe" -m automation doctor %*
) else (
    py -3.13 -m automation doctor %*
)
set "RPA_EXIT=%errorlevel%"
if not "%RPA_EXIT%"=="0" if not defined RPA_STUDIO_NONINTERACTIVE pause
exit /b %RPA_EXIT%
