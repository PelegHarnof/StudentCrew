@echo off
rem Start Codex as the StudentCrew coordinator from a Herdr pane on native Windows
rem (experimental). --no-daemon keeps Herdr's HERDR_ENV/HERDR_PANE_ID in Codex's
rem command environment; see bin/coordinator.
setlocal
if not "%HERDR_ENV%"=="1" goto :outside
if not defined HERDR_PANE_ID goto :outside
pushd "%~dp0.." || exit /b 2
rem call: codex may be an npm .cmd shim, which would otherwise never return here.
set "STUDENTCREW_ROLE=coordinator"
call codex --no-daemon %*
set "_crew_rc=%ERRORLEVEL%"
popd
exit /b %_crew_rc%

:outside
echo Run this from a shell pane inside Herdr. 1>&2
exit /b 2
