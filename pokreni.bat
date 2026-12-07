@echo off
rem Solarni kalkulator - pokretanje jednim klikom (Windows)
rem Prvi put pravi virtualno okruzenje i instalira pakete (1-2 minuta), sljedeci put krece odmah.
cd /d "%~dp0"
title Solarni kalkulator

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo.
  echo Python nije instaliran.
  echo Preuzmite ga sa https://www.python.org/downloads/ ^(verzija 3.12 ili novija^)
  echo i pri instalaciji ukljucite opciju "Add python.exe to PATH". Zatim ponovo pokrenite ovaj fajl.
  echo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Priprema okruzenja ^(samo prvi put^)...
  %PY% -m venv .venv || (echo Pravljenje okruzenja nije uspjelo. & pause & exit /b 1)
)
echo Provjera paketa...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || (echo Instalacija paketa nije uspjela. Provjerite internet vezu. & pause & exit /b 1)

rem pregledac se otvara nakon par sekundi, kad je server spreman
start "" cmd /c "timeout /t 4 /nobreak >nul & start http://127.0.0.1:5000"
".venv\Scripts\python.exe" app.py
pause
