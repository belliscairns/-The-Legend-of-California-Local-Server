@echo off
REM THE START FILE: the server with everything on. Start this, then the game, and choose Play, Community, Local.
REM It copies your saved game first, to data\save-backups\before-new-<date>.
REM The features are in the folder "switches", a line each. To leave one out, put REM in front of its line there.
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Missing local Python environment. Run "setup.bat" first.
  pause
  exit /b 1
)
for /f %%t in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmmss"') do set "stamp=%%t"
if exist "data\saved_game*" (
  mkdir "data\save-backups\before-new-%stamp%"
  copy /y "data\saved_game*" "data\save-backups\before-new-%stamp%\" >nul || (
    echo The saved game could not be copied. Nothing was started.
    pause
    exit /b 1
  )
)
REM The order matters: a later line wins. round2_switches.bat calls never_sent_switches.bat on its last line.
call "%~dp0switches\base_switches.bat"
call "%~dp0switches\swarm13_switches.bat"
call "%~dp0switches\swarm14_switches.bat"
call "%~dp0switches\swarm15_switches.bat"
call "%~dp0switches\round2_switches.bat"
call "%~dp0switches\playtest_switches.bat"
call "%~dp0switches\swarm17_switches.bat"
call "%~dp0switches\swarm18_switches.bat"
REM Your character and progress are kept over a restart. ALTA_SAVE=0 opts out; a path of your own works too.
if not defined ALTA_SAVE set "ALTA_SAVE=1"
REM The server owns UDP 7777: only one server at a time.
REM The changed server list of the game asks this server whether it runs.
REM Without it the game never shows Local (tools\server_list_patch.py changed the exe on 26 December 2026).
if not defined ALTA_LIST_ANSWER set "ALTA_LIST_ANSWER=1"
".venv\Scripts\python.exe" tools\local_row_patch.py --check
".venv\Scripts\python.exe" tools\server_list_patch.py --check
echo.
echo Starting the local server only. Type here:  stop        saves and ends the server
echo                                             initialize  saves and starts it again
echo Every chat command works here too, once you are in the world. Ctrl+C also saves and ends it.
echo Then start AltaClient-Win64-Test.exe and choose Play, Community, Local.
echo Logs go in "%~dp0logs", raw data in "%~dp0captures". Keep both private.
echo.
:again
".venv\Scripts\python.exe" -m ds.play --no-game --seconds 0 %*
set "result=%errorlevel%"
REM 75: "initialize" was asked for (ds\typed.py)
if "%result%"=="75" goto again
pause
exit /b %result%
