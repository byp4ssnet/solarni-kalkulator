@echo off
rem Instalacija Solarnog kalkulatora kao Windows servisa (sam trazi administratorska prava).
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process '%~f0' -Verb RunAs" & exit /b)
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File deploy\windows\instaliraj.ps1 -NovaLozinkaPodrske
pause
