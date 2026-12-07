#!/usr/bin/env sh
# Solarni kalkulator - pokretanje (Linux i macOS). Prvi put instalira pakete, sljedeći put kreće odmah.
set -e
cd "$(dirname "$0")"
PY=$(command -v python3 || command -v python || true)
if [ -z "$PY" ]; then
  echo "Python nije instaliran. Instalirajte Python 3.12 ili noviji (https://www.python.org/downloads/)."
  exit 1
fi
[ -x .venv/bin/python ] || { echo "Priprema okruženja (samo prvi put)..."; "$PY" -m venv .venv; }
echo "Provjera paketa..."
.venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
( sleep 4; (xdg-open http://127.0.0.1:5000 || open http://127.0.0.1:5000) >/dev/null 2>&1 ) &
exec .venv/bin/python app.py
