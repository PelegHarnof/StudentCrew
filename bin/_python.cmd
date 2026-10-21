@echo off
rem Called by the Windows launchers in bin\. Sets CREW_PY (and CREW_PY_ARGS) to a
rem Python 3.11 or newer: %CREW_PYTHON% if set, else the py launcher (-3, -3.14 ..
rem -3.11), else python.exe on PATH. The Microsoft Store python.exe/python3.exe
rem aliases under \WindowsApps\ are never run, because they can open the Store.
set "CREW_PY="
set "CREW_PY_ARGS="
set "_crew_check=%~dp0_pycheck.py"
if defined CREW_PYTHON goto :explicit
where py >nul 2>&1 && for %%V in (-3 -3.14 -3.13 -3.12 -3.11) do if not defined CREW_PY call :try py %%V
if defined CREW_PY exit /b 0
for /f "delims=" %%P in ('where python 2^>nul') do if not defined CREW_PY call :try_path "%%P"
if defined CREW_PY exit /b 0
echo StudentCrew needs Python 3.11 or newer, and none was found. 1>&2
echo Run bin\setup.cmd for a local check and install guidance, or set CREW_PYTHON. 1>&2
exit /b 1

:explicit
call :try "%CREW_PYTHON%"
if defined CREW_PY exit /b 0
echo StudentCrew: CREW_PYTHON=%CREW_PYTHON% is not a working Python 3.11 or newer. 1>&2
exit /b 1

:try_path
set "_crew_p=%~1"
if /i not "%_crew_p:\WindowsApps\=%"=="%_crew_p%" exit /b 1
call :try "%~1"
exit /b 0

:try
%* "%_crew_check%" >nul 2>&1 || exit /b 1
set "CREW_PY=%~1"
set "CREW_PY_ARGS=%~2"
exit /b 0
