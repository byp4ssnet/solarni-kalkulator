"""
Događaji aplikacije (prijave podršci, greške servera) i njihovo slanje u alate za praćenje.

Svaki događaj se:
  1. upisuje u dnevnik kao jedna JSON linija (standardni izlaz, i fajl ako je zadat DNEVNIK_FAJL) -
     takav dnevnik čitaju Grafana Alloy / Promtail i šalju ga u Loki,
  2. šalje na Discord, ako je zadat DISCORD_WEBHOOK_URL,
  3. šalje direktno u Grafana Loki (push API), ako je zadat LOKI_URL,
  4. otvara GitHub Issue (prijave i greške servera), ako su zadati GITHUB_TOKEN i GITHUB_REPO
     (servisi/github_issues.py).

Sve je neobavezno i podešava se promjenljivim okruženja (fajl .env, koji se NE stavlja na GitHub):
  DISCORD_WEBHOOK_URL   https://discord.com/api/webhooks/...
  LOKI_URL              npr. http://localhost:3100 ili https://logs-prod-XXX.grafana.net (Grafana Cloud)
  LOKI_KORISNIK         Grafana Cloud: broj korisnika (User) za Loki; lokalni Loki: prazno
  LOKI_TOKEN            Grafana Cloud: API token (Access Policy token sa pravom logs:write)
  LOKI_APLIKACIJA       oznaka "app" u Lokiju (podrazumijevano: solarni-kalkulator)
  DNEVNIK_FAJL          putanja fajla za JSON dnevnik (npr. logs/dogadjaji.log)
Slanje ide u pozadinskoj niti, pa spor ili nedostupan servis nikad ne usporava aplikaciju.
"""

import json
import os
import threading
import time
from datetime import datetime, timezone

import requests

from servisi import github_issues

BOJE = {"greska": 0xC2412D, "upozorenje": 0xF4A524, "info": 0x2F8F5B}
_brava_fajla = threading.Lock()


def _env(naziv):
    return os.environ.get(naziv, "").strip()


def zapisi(vrsta, poruka, nivo="info", detalji=None):
    """Bilježi događaj i šalje ga na podešene kanale. vrsta: npr. 'prijava', 'greska_servera'."""
    dogadjaj = {
        "vrijeme": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "aplikacija": _env("LOKI_APLIKACIJA") or "solarni-kalkulator",
        "vrsta": vrsta,
        "nivo": nivo,
        "poruka": poruka,
        "detalji": detalji or {},
    }
    linija = json.dumps(dogadjaj, ensure_ascii=False)
    print(linija, flush=True)
    fajl = _env("DNEVNIK_FAJL")
    if fajl:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(fajl)), exist_ok=True)
            with _brava_fajla, open(fajl, "a", encoding="utf-8") as f:
                f.write(linija + "\n")
        except OSError as e:
            print(f"[dogadjaji] upis u dnevnik nije uspio: {e}", flush=True)
    threading.Thread(target=_posalji, args=(dogadjaj, linija), daemon=True).start()
    return dogadjaj


def _posalji(dogadjaj, linija):
    if _env("DISCORD_WEBHOOK_URL"):
        _discord(dogadjaj)
    if _env("LOKI_URL"):
        _loki(dogadjaj, linija)
    if github_issues.ukljuceno():
        try:
            github_issues.otvori(dogadjaj)
        except Exception as e:  # GitHub nedostupan ili token neispravan: aplikacija radi dalje
            print(f"[dogadjaji] GitHub Issue nije otvoren: {e}", flush=True)


def _discord(d):
    detalji = json.dumps(d["detalji"], ensure_ascii=False, indent=1) if d["detalji"] else ""
    opis = d["poruka"][:1800] + (f"\n```json\n{detalji[:1800]}\n```" if detalji else "")
    tijelo = {
        "username": "Solarni kalkulator",
        "allowed_mentions": {"parse": []},  # tekst korisnika ne smije pozvati @everyone i sl.
        "embeds": [{
            "title": f"{d['vrsta']} ({d['nivo']})"[:250],
            "description": opis[:4000],
            "color": BOJE.get(d["nivo"], BOJE["info"]),
            "timestamp": d["vrijeme"],
        }],
    }
    try:
        odg = requests.post(_env("DISCORD_WEBHOOK_URL"), json=tijelo, timeout=10)
        if odg.status_code >= 400:
            print(f"[dogadjaji] Discord je odbio poruku: HTTP {odg.status_code}", flush=True)
    except requests.RequestException as e:
        print(f"[dogadjaji] slanje na Discord nije uspjelo: {e}", flush=True)


def _loki(d, linija):
    url = _env("LOKI_URL").rstrip("/") + "/loki/api/v1/push"
    tijelo = {"streams": [{
        "stream": {"app": d["aplikacija"], "vrsta": d["vrsta"], "nivo": d["nivo"]},
        "values": [[str(time.time_ns()), linija]],
    }]}
    auth = (_env("LOKI_KORISNIK"), _env("LOKI_TOKEN")) if _env("LOKI_TOKEN") else None
    try:
        odg = requests.post(url, json=tijelo, auth=auth, timeout=10)
        if odg.status_code >= 400:
            print(f"[dogadjaji] Loki je odbio zapis: HTTP {odg.status_code} {odg.text[:200]}", flush=True)
    except requests.RequestException as e:
        print(f"[dogadjaji] slanje u Loki nije uspjelo: {e}", flush=True)
