@echo off
setlocal
set "PYTHONFAULTHANDLER=1"
set "PYTHONUNBUFFERED=1"
call "%~dp0..\start.bat" %*
exit /b %errorlevel%
