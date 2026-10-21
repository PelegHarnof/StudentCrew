@echo off
rem Live Herdr + agent check for native Windows (experimental); see bin\live-check.py.
setlocal
call "%~dp0_python.cmd" || exit /b 2
"%CREW_PY%" %CREW_PY_ARGS% "%~dp0live-check.py" %*
exit /b %ERRORLEVEL%
