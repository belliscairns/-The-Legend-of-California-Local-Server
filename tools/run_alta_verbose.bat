@echo off
REM ===========================================================================
REM run_alta_verbose.bat  (Workstream A)
REM Launch the user's own Alta client (UE 5.6.1 Test) with verbose network /
REM online logging + Unreal Insights net tracing, for LOCAL loopback debugging.
REM
REM LOOPBACK ONLY. This does not connect anywhere by itself; it just opens the
REM client to the main menu with tracing on. The persistent [Core.Log] verbosity
REM also lives in Alta/Saved/Config/WindowsClient/Engine.ini (backup: Engine.ini.bak).
REM
REM Logs (keep LOCAL, do not commit): client -> Alta/Saved/Logs/Alta.log
REM                                   trace  -> alta-local-server/logs/alta_trace.utrace
REM ===========================================================================

REM %~dp0 = this file's folder (alta-local-server\tools\); repo root is two up.
set "EXE=%~dp0..\..\The Legend of California Playtest\The Legend of California Playtest\Alta\Binaries\Win64\AltaClient-Win64-Test.exe"

if not exist "%EXE%" (
  echo [run_alta_verbose] ERROR: exe not found at:
  echo   "%EXE%"
  exit /b 1
)

REM make sure the trace output dir exists
if not exist "%~dp0..\logs" mkdir "%~dp0..\logs"

REM --- flags -----------------------------------------------------------------
REM  -log                 open the log console window / write Alta.log
REM  -windowed            run windowed (not fullscreen) for local debugging
REM  -LogCmds=...         raise these categories to VeryVerbose at startup
REM                       (redundant with Engine.ini [Core.Log] but explicit)
REM  -trace=default,net,log   enable Unreal Insights channels: default + net + log
REM  -NetTrace=4          per-packet network trace verbosity (0..n; 4 = detailed)
REM  -tracefile=...       write the .utrace next to the server logs
REM ---------------------------------------------------------------------------

start "" "%EXE%" -log -windowed ^
  -LogCmds="LogNet VeryVerbose, LogNetTraffic VeryVerbose, LogIris VeryVerbose, LogAltaNetwork VeryVerbose, LogAltaOnline VeryVerbose" ^
  -trace=default,net,log ^
  -NetTrace=4 ^
  -tracefile="%~dp0..\logs\alta_trace.utrace"

echo [run_alta_verbose] launched. Client takes ~55s to reach the main menu.
echo [run_alta_verbose] watch: "%~dp0..\..\The Legend of California Playtest\The Legend of California Playtest\Alta\Saved\Logs\Alta.log"
