@echo off
REM The waiting hidden tests, one after the other (tools\overnight.py). Double-click it before bed, with the game and the server closed.
REM Nothing is seen or heard, and your saved game is not used. It ends after 8 hours; the next start goes on with the rest.
REM The report opens at the end: logs\overnight\report.html
cd /d "%~dp0.."
".venv\Scripts\python.exe" "tools\overnight.py" %*
if exist "logs\overnight\report.html" start "" "logs\overnight\report.html"
pause
