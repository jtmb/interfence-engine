@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0strata-latest.ps1" -Action Start
if errorlevel 1 pause
