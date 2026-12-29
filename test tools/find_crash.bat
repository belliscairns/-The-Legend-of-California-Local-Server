@echo off
REM When run_server.bat closes the game: finds the feature that does it (tools\find_crash.py). Game and server must be closed.
REM It switches the new features off in halves, about ten hidden runs. Nothing is seen or heard, your saved game is not used.
cd /d "%~dp0.."
".venv\Scripts\python.exe" "tools\find_crash.py" %*
pause
