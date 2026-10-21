@echo off
rem Native Windows setup entry point (experimental); see bin\setup.ps1 and docs/SETUP.md.
rem The execution policy is bypassed for this one PowerShell process only, as the
rem vendor installers' own instructions do; no machine or user policy changes.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
exit /b %ERRORLEVEL%
