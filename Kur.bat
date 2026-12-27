@echo off
setlocal
title Xtudio
set "KAYNAK=%~dp0"
set "GECICI=%TEMP%\xtudio-kur\"
cd /d "%TEMP%"
if not exist "%KAYNAK%runtime\python\python.exe" goto eksik
if not exist "%KAYNAK%app\update.py" goto eksik
if exist "%KAYNAK%onceki-surum\surum.json" goto geri
"%KAYNAK%runtime\python\python.exe" "%KAYNAK%app\update.py" %* & (if not defined RPA_STUDIO_NONINTERACTIVE pause) & exit /b
:geri
robocopy "%KAYNAK%runtime\python" "%GECICI%runtime\python" /MIR /NFL /NDL /NJH /NJS /NP >nul
robocopy "%KAYNAK%app" "%GECICI%app" /MIR /NFL /NDL /NJH /NJS /NP >nul
"%GECICI%runtime\python\python.exe" "%GECICI%app\update.py" --back "%KAYNAK%." & (if not defined RPA_STUDIO_NONINTERACTIVE pause) & exit
:eksik
echo Bu paket eksik. ZIP dosyasinin tamamini bir klasore cikar, sonra o klasordeki Kur.bat dosyasini ac.
echo This package is incomplete. Extract the whole ZIP file into a folder, then open Kur.bat in that folder.
if not defined RPA_STUDIO_NONINTERACTIVE pause
exit /b 2
