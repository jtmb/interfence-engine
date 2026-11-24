@echo off
rem Preferred: app\interfence-engine.exe (built by build.ps1).
rem Falls back to the existing Windows Strata installation only if the packaged copy is absent.
setlocal
set "APP=%~dp0app\interfence-engine.exe"
if exist "%APP%" (
    start "" "%APP%"
    exit /b 0
)
if exist "%ProgramFiles%\interfence-engine\interfence-engine.exe" (
    start "" "%ProgramFiles%\interfence-engine\interfence-engine.exe"
    exit /b 0
)
echo Build the app first: powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1"
pause
exit /b 1
