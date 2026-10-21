@echo off
rem StudentCrew CLI for native Windows (experimental). Runs bin\crew.py with the
rem Python chosen by bin\_python.cmd and returns its exit status.
setlocal
call "%~dp0_python.cmd" || exit /b 2
"%CREW_PY%" %CREW_PY_ARGS% "%~dp0crew.py" %*
exit /b %ERRORLEVEL%
