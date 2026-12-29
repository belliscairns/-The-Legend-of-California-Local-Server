@echo off
REM The test area: the server on a save of its own, data\test-area. Your own saved game is not used and not changed.
REM Start the game, join Local, and type /area in the chat.
REM   run_test_area.bat         with everything of run_server.bat
REM   run_test_area.bat fresh   with a new character (the old test save is put beside it, never deleted)
setlocal
cd /d "%~dp0.."
set "START=%CD%\run_server.bat"
set "FRESH="
for %%w in (%*) do (
  if /i "%%~w"=="fresh" set "FRESH=1"
)
for /f %%t in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmmss"') do set "stamp=%%t"
if defined FRESH if exist "data\test-area" (
  ren "data\test-area" "test-area-before-%stamp%" || (
    echo The old test save could not be put aside. Is a server still open? Nothing was started.
    pause
    exit /b 1
  )
)
if not exist "data\test-area" mkdir "data\test-area"
set "ALTA_SAVE=%CD%\data\test-area\saved_game.json"
echo TEST AREA: this server uses the test save, not your own game.
echo When you are in the world, type /area in the chat.
echo.
call "%START%"
