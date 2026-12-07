"""
Automatsko otvaranje GitHub Issue-a za prijave korisnika i greške servera.

Uključuje se u fajlu .env:
  GITHUB_TOKEN   fine-grained token SAMO za ovaj repozitorijum, sa pravom "Issues: Read and write"
  GITHUB_REPO    npr. byp4ssnet/solarni-kalkulator

Repozitorijum je javan, pa se na GitHub šalje samo ono što smije biti javno: opis prijave (korisnik je
upozoren u formi), vrsta i tehnički detalji uz saglasnost. Email korisnika se NIKAD ne šalje.
Ista greška servera ne otvara novi Issue: dok je postojeći otvoren (najviše 7 dana), samo se broje
ponavljanja i u Issue se upiše komentar najviše jednom na sat.
"""

import json
import os
from datetime import datetime, timedelta

import requests

from servisi import baza

API = "https://api.github.com"
OZNAKE = {"prijava": "prijava-korisnika", "greska_servera": "greska-servera"}
PERIOD_DUPLIKATA = timedelta(days=7)
PERIOD_KOMENTARA = timedelta(hours=1)


def _env(naziv):
    return os.environ.get(naziv, "").strip()


def ukljuceno():
    return bool(_env("GITHUB_TOKEN") and _env("GITHUB_REPO"))


def inicijalizuj():
    with baza.konekcija() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS github_issues (
            kljuc TEXT PRIMARY KEY,
            broj INTEGER NOT NULL,
            otvoren TEXT NOT NULL,
            posljednji_komentar TEXT NOT NULL,
            ponavljanja INTEGER NOT NULL DEFAULT 1
        )""")


def _zahtjev(metod, putanja, tijelo):
    odg = requests.request(metod, f"{API}/repos/{_env('GITHUB_REPO')}{putanja}", json=tijelo, timeout=15, headers={
        "Authorization": f"Bearer {_env('GITHUB_TOKEN')}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    if odg.status_code >= 400:
        raise RuntimeError(f"GitHub API {odg.status_code}: {odg.text[:200]}")
    return odg.json()


def _tijelo(d):
    detalji = json.dumps(d["detalji"], ensure_ascii=False, indent=2) if d["detalji"] else "(nema)"
    return (f"{d['poruka']}\n\n"
            f"- Vrsta: `{d['vrsta']}`\n- Nivo: `{d['nivo']}`\n- Vrijeme (UTC): {d['vrijeme']}\n\n"
            f"<details><summary>Tehnički detalji</summary>\n\n```json\n{detalji[:6000]}\n```\n</details>\n\n"
            "_Automatski otvoreno iz aplikacije (servisi/github_issues.py)._")


def otvori(d):
    """Otvara Issue za događaj ili, za ponovljenu grešku servera, samo bilježi ponavljanje."""
    if not ukljuceno() or d["vrsta"] not in OZNAKE:
        return None
    oznake = [OZNAKE[d["vrsta"]], "automatski"]
    if d["vrsta"] == "greska_servera":
        kljuc = "greska|" + d["poruka"][:300]
        sada = datetime.now()
        with baza.konekcija() as con:
            red = con.execute("SELECT * FROM github_issues WHERE kljuc = ?", (kljuc,)).fetchone()
        if red and sada - datetime.fromisoformat(red["otvoren"]) < PERIOD_DUPLIKATA:
            ponavljanja = red["ponavljanja"] + 1
            komentar = red["posljednji_komentar"]
            if sada - datetime.fromisoformat(komentar) >= PERIOD_KOMENTARA:
                _zahtjev("POST", f"/issues/{red['broj']}/comments",
                         {"body": f"Greška se ponovila (ukupno {ponavljanja} puta), posljednji put {d['vrijeme']} UTC."})
                komentar = sada.isoformat(timespec="seconds")
            with baza.konekcija() as con:
                con.execute("UPDATE github_issues SET ponavljanja = ?, posljednji_komentar = ? WHERE kljuc = ?",
                            (ponavljanja, komentar, kljuc))
            return red["broj"]
        issue = _zahtjev("POST", "/issues", {"title": f"Greška servera: {d['poruka'][:90]}",
                                             "body": _tijelo(d), "labels": oznake})
        with baza.konekcija() as con:
            con.execute("INSERT OR REPLACE INTO github_issues VALUES (?, ?, ?, ?, 1)",
                        (kljuc, issue["number"], sada.isoformat(timespec="seconds"), sada.isoformat(timespec="seconds")))
        return issue["number"]
    naslov = d["poruka"].split(": ", 1)
    issue = _zahtjev("POST", "/issues", {"title": f"{naslov[0]}: {naslov[-1][:80]}", "body": _tijelo(d), "labels": oznake})
    return issue["number"]
