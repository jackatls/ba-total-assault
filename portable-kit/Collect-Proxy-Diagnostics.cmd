@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\collect-proxy-diagnostics.ps1"
pause
