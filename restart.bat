@echo off
rem Restart servisa SolarniKalkulator (sam trazi administratorska prava).
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process '%~f0' -Verb RunAs" & exit /b)
powershell -NoProfile -Command "Restart-Service SolarniKalkulator; Start-Sleep 3; Get-Service SolarniKalkulator"
pause
