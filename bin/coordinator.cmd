@echo off
rem Start the StudentCrew coordinator in a dedicated local Codex server.
setlocal
if not "%HERDR_ENV%"=="1" goto :outside
if not defined HERDR_PANE_ID goto :outside
call "%~dp0_python.cmd" || exit /b 2
pushd "%~dp0.." || exit /b 2
"%CREW_PY%" %CREW_PY_ARGS% "%~dp0coordinator.py" %*
set "_crew_rc=%ERRORLEVEL%"
popd
exit /b %_crew_rc%

:outside
echo Run this from a shell pane inside Herdr. 1>&2
exit /b 2
