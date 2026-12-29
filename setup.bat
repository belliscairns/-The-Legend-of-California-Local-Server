@echo off
REM Run once on a new PC (tools\setup_pc.py): the Python environment, the game's folder and its plain-text settings.
REM It changes no exe. Then start run_server.bat.
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
py -3.12 -c "" >nul 2>nul && set "PY=py -3.12"
%PY% tools\setup_pc.py %*
pause
