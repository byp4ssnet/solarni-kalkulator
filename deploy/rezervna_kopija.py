"""
Rezervna kopija baze (prijave, statistika, keš PVGIS-a) u folder "backup".

    python deploy/rezervna_kopija.py

Koristi SQLite backup API, pa je kopija ispravna i dok aplikacija radi. Čuva se posljednjih 30 kopija.
Na Windows serveru je pokreće zakazani zadatak koji napravi deploy/windows/instaliraj.ps1 (svaki dan u 03:00).
"""

import os
import sqlite3
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402

ZADRZATI = 30


def napravi():
    if not os.path.exists(config.DB_PATH):
        print("Baza još ne postoji, nema šta da se kopira.")
        return None
    folder = os.path.join(config.BASE_DIR, "backup")
    os.makedirs(folder, exist_ok=True)
    cilj = os.path.join(folder, f"baza-{datetime.now():%Y-%m-%d_%H%M}.sqlite3")
    izvor = sqlite3.connect(config.DB_PATH)
    kopija = sqlite3.connect(cilj)
    with kopija:
        izvor.backup(kopija)
    izvor.close()
    kopija.close()
    stare = sorted(f for f in os.listdir(folder) if f.startswith("baza-") and f.endswith(".sqlite3"))
    for f in stare[:-ZADRZATI]:
        os.remove(os.path.join(folder, f))
    print(f"Rezervna kopija: {cilj}")
    return cilj


if __name__ == "__main__":
    napravi()
