@echo off
rem Ukljucuje automatsko azuriranje sa GitHub-a svakih 15 minuta (sam trazi administratorska prava).
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process '%~f0' -Verb RunAs" & exit /b)
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File deploy\windows\auto_azuriranje_zadatak.ps1
pause
