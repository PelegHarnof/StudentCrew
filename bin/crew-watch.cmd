@echo off
rem Typed into the crew:watch Herdr tab (cwd bin\) as .\crew-watch.cmd, which works
rem in PowerShell and cmd.exe. Inputs arrive as environment variables set with
rem herdr tab create --env, never in the typed command.
setlocal
if not defined CREW_WATCH_COORDINATOR (echo CREW_WATCH_COORDINATOR is not set 1>&2 & exit /b 2)
if defined CREW_WATCH_PYTHON (
  "%CREW_WATCH_PYTHON%" "%~dp0crew.py" watch --coordinator "%CREW_WATCH_COORDINATOR%"
  exit /b
)
call "%~dp0_python.cmd" || exit /b 2
"%CREW_PY%" %CREW_PY_ARGS% "%~dp0crew.py" watch --coordinator "%CREW_WATCH_COORDINATOR%"
exit /b %ERRORLEVEL%
