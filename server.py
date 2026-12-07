"""
Pokretanje za stalni rad na serveru (Windows i Linux), sa Waitress web serverom.

    python server.py

Sluša samo lokalno (127.0.0.1), na portu iz promjenljive PORT (podrazumijevano 8000). Spolja se
aplikaciji pristupa preko Cloudflare Tunnel-a ili obrnutog proksija (vidi deploy/windows/UPUTSTVO.md).
Za razvoj na svom računaru koristite "python app.py" ili pokreni.bat.
"""

import os

from waitress import serve

import config
from app import app

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    print(f"Solarni kalkulator {config.VERZIJA} radi na http://{host}:{port}", flush=True)
    serve(app, host=host, port=port, threads=8, ident="solarni-kalkulator")
