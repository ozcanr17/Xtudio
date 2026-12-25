@echo off
setlocal
cd /d "%~dp0"
py -3.13 -m pip install --disable-pip-version-check --upgrade --ignore-installed --only-binary=:all: --target ".dev" -r requirements-lock.txt
if errorlevel 1 pause
