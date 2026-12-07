"""
Prijave problema podršci.

Kad u aplikaciji nastane greška, korisnik dobije obavještenje sa dugmetom "Prijavi problem".
Prijava se upisuje u bazu (tabela "prijave") i šalje kao događaj (servisi/dogadjaji.py):
na Discord (DISCORD_WEBHOOK_URL) i u Grafana Loki (LOKI_URL), ako su podešeni.
Pregled prijava: /api/podrska/prijave?token=... (token iz promjenljive PODRSKA_TOKEN).

Lični podaci: kontakt (email) je neobavezan i upisuje se samo ako ga korisnik sam unese;
tehnički detalji (poruka greške, adresa stranice, pregledač) šalju se samo uz saglasnost korisnika.
Email se ne šalje na Discord ni u Loki (ostaje samo u bazi), da ne bi završio u tuđim alatima.
"""

import hmac
import json
import os
import threading
import time
from collections import defaultdict, deque

from servisi import baza, dogadjaji

MAX_OPIS = 2000
MAX_KONTAKT = 120
MAX_DETALJI = 4000
# Zaštita od zloupotrebe: najviše 5 prijava sa jedne adrese u 10 minuta
LIMIT_BROJ, LIMIT_SEKUNDI = 5, 600
_posljednje = defaultdict(deque)
_brava = threading.Lock()


class GreskaPrijave(ValueError):
    pass


def inicijalizuj():
    with baza.konekcija() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS prijave (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            datum TEXT NOT NULL,
            vrsta TEXT NOT NULL,
            opis TEXT NOT NULL,
            kontakt TEXT,
            detalji TEXT,
            stanje TEXT NOT NULL DEFAULT 'nova'
        )""")


def _ogranicenje(adresa):
    sada = time.time()
    with _brava:
        red = _posljednje[adresa]
        while red and sada - red[0] > LIMIT_SEKUNDI:
            red.popleft()
        if len(red) >= LIMIT_BROJ:
            raise GreskaPrijave("Poslali ste više prijava u kratkom roku. Pokušajte ponovo za nekoliko minuta.")
        red.append(sada)


def sacuvaj(podaci, adresa):
    """Provjerava i upisuje prijavu. Vraća broj prijave."""
    if not isinstance(podaci, dict):
        raise GreskaPrijave("Neispravna prijava.")
    opis = str(podaci.get("opis", "")).strip()
    vrsta = "greska" if podaci.get("vrsta") == "greska" else "pitanje"
    kontakt = str(podaci.get("kontakt", "")).strip()[:MAX_KONTAKT] or None
    detalji = podaci.get("detalji") if podaci.get("saglasnost_detalji") else None
    if len(opis) < 5:
        raise GreskaPrijave("Opišite problem (najmanje 5 znakova).")
    if len(opis) > MAX_OPIS:
        raise GreskaPrijave(f"Opis je predug (najviše {MAX_OPIS} znakova).")
    if kontakt and "@" not in kontakt:
        raise GreskaPrijave("Kontakt mora biti email adresa (ili ostavite polje prazno).")
    detalji_tekst = json.dumps(detalji, ensure_ascii=False)[:MAX_DETALJI] if detalji else None
    _ogranicenje(adresa)
    with baza.konekcija() as con:
        cur = con.execute("INSERT INTO prijave (datum, vrsta, opis, kontakt, detalji) VALUES (?, ?, ?, ?, ?)",
                          (baza.sad(), vrsta, opis, kontakt, detalji_tekst))
        broj = cur.lastrowid
    dogadjaji.zapisi(
        "prijava", f"Prijava #{broj} ({'greška' if vrsta == 'greska' else 'pitanje'}): {opis}",
        nivo="greska" if vrsta == "greska" else "info",
        detalji={"broj": broj,
                 "kontakt": "ostavljen - vidi prijavu u bazi" if kontakt else "nije ostavljen",
                 "tehnicki_detalji": detalji if detalji else "bez saglasnosti"})
    return broj


def lista(token):
    ocekivani = os.environ.get("PODRSKA_TOKEN", "")
    if not ocekivani or not isinstance(token, str) or not hmac.compare_digest(
            token.encode("utf-8"), ocekivani.encode("utf-8")):
        return None
    with baza.konekcija() as con:
        redovi = con.execute("SELECT * FROM prijave ORDER BY id DESC LIMIT 200").fetchall()
    return [dict(r) for r in redovi]
