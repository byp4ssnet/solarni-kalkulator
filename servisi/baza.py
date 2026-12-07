"""
SQLite baza podataka (baza znanja sistema).

Tabele:
  - parametri   : istorija automatski preuzetih podataka (cijena struje, CO2 faktor)
  - azuriranja  : dnevnik svakog pokušaja ažuriranja (uspjeh / greška)
  - cijene      : istorija cijena struje koje je prikupio scraper
  - pvgis_kes   : sačuvani odgovori PVGIS API-ja (da se isti upit ne šalje dva puta)
  - izracuni    : svi izračuni korisnika (koristi se za statistiku po gradovima)
"""

import json
import os
import sqlite3
from datetime import datetime

import config


def konekcija():
    os.makedirs(os.path.dirname(config.DB_PATH), exist_ok=True)
    con = sqlite3.connect(config.DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def inicijalizuj():
    with konekcija() as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS parametri (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                naziv TEXT NOT NULL,
                vrijednost REAL NOT NULL,
                period TEXT,
                izvor TEXT NOT NULL,
                datum_preuzimanja TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS azuriranja (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                datum TEXT NOT NULL,
                izvor TEXT NOT NULL,
                uspjeh INTEGER NOT NULL,
                poruka TEXT
            );
            CREATE TABLE IF NOT EXISTS cijene (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                datum TEXT NOT NULL,
                izvor TEXT NOT NULL,
                cijena_eur_kwh REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS pvgis_kes (
                kljuc TEXT PRIMARY KEY,
                datum TEXT NOT NULL,
                odgovor TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS izracuni (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                datum TEXT NOT NULL,
                grad TEXT NOT NULL,
                snaga_kwp REAL,
                proizvodnja_kwh REAL,
                potrosnja_kwh REAL,
                usteda_eur REAL,
                povrat_godina REAL,
                co2_tona REAL
            );
            """
        )


def sad():
    return datetime.now().isoformat(timespec="seconds")


# ---------- automatski preuzeti parametri ----------
def sacuvaj_parametar(naziv, vrijednost, period, izvor):
    """Upisuje novu vrijednost samo ako se razlikuje od posljednje (čuva se istorija promjena)."""
    zadnji = posljednji_parametar(naziv)
    with konekcija() as con:
        if zadnji and zadnji["vrijednost"] == vrijednost and zadnji["period"] == period:
            con.execute("UPDATE parametri SET datum_preuzimanja = ? WHERE id = ?", (sad(), zadnji["id"]))
            return False
        con.execute(
            "INSERT INTO parametri (naziv, vrijednost, period, izvor, datum_preuzimanja) VALUES (?, ?, ?, ?, ?)",
            (naziv, vrijednost, period, izvor, sad()),
        )
        return True


def posljednji_parametar(naziv):
    with konekcija() as con:
        red = con.execute(
            "SELECT * FROM parametri WHERE naziv = ? ORDER BY id DESC LIMIT 1", (naziv,)
        ).fetchone()
    return dict(red) if red else None


def istorija_parametra(naziv, limit=20):
    with konekcija() as con:
        redovi = con.execute(
            "SELECT vrijednost, period, izvor, datum_preuzimanja FROM parametri WHERE naziv = ? "
            "ORDER BY id DESC LIMIT ?", (naziv, limit)).fetchall()
    return [dict(r) for r in redovi]


def zabiljezi_azuriranje(izvor, uspjeh, poruka):
    with konekcija() as con:
        con.execute("INSERT INTO azuriranja (datum, izvor, uspjeh, poruka) VALUES (?, ?, ?, ?)",
                    (sad(), izvor, int(uspjeh), poruka))


def posljednja_azuriranja(limit=10):
    with konekcija() as con:
        redovi = con.execute("SELECT * FROM azuriranja ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in redovi]


# ---------- cijene ----------
def sacuvaj_cijenu(izvor, cijena):
    with konekcija() as con:
        con.execute(
            "INSERT INTO cijene (datum, izvor, cijena_eur_kwh) VALUES (?, ?, ?)",
            (sad(), izvor, cijena),
        )


def posljednja_cijena():
    with konekcija() as con:
        red = con.execute(
            "SELECT datum, izvor, cijena_eur_kwh FROM cijene ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return dict(red) if red else None


def istorija_cijena(limit=20):
    with konekcija() as con:
        redovi = con.execute(
            "SELECT datum, izvor, cijena_eur_kwh FROM cijene ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in redovi]


# ---------- PVGIS keš ----------
def procitaj_kes(kljuc, max_dana=None):
    """Vraća sačuvan odgovor; ako je stariji od max_dana, vraća None da bi se preuzeo ponovo."""
    with konekcija() as con:
        red = con.execute("SELECT datum, odgovor FROM pvgis_kes WHERE kljuc = ?", (kljuc,)).fetchone()
    if not red:
        return None
    if max_dana is not None:
        starost = datetime.now() - datetime.fromisoformat(red["datum"])
        if starost.days >= max_dana:
            return None
    return json.loads(red["odgovor"])


def upisi_kes(kljuc, odgovor):
    with konekcija() as con:
        con.execute(
            "INSERT OR REPLACE INTO pvgis_kes (kljuc, datum, odgovor) VALUES (?, ?, ?)",
            (kljuc, sad(), json.dumps(odgovor)),
        )


# ---------- izračuni i statistika ----------
def sacuvaj_izracun(grad, r):
    with konekcija() as con:
        con.execute(
            """INSERT INTO izracuni (datum, grad, snaga_kwp, proizvodnja_kwh, potrosnja_kwh,
                                     usteda_eur, povrat_godina, co2_tona)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                sad(), grad, r["snaga_kwp"], r["proizvodnja_godisnja_kwh"],
                r["potrosnja_godisnja_kwh"], r["usteda_godisnja_eur"],
                r["povrat_godina"], r["co2_tona_godisnje"],
            ),
        )


def statistika_po_gradovima():
    """Agregacija (pivot) svih izračuna po gradu - kao pivot tabela iz vježbi."""
    with konekcija() as con:
        redovi = con.execute(
            """SELECT grad,
                      COUNT(*)                         AS broj_izracuna,
                      ROUND(AVG(snaga_kwp), 1)         AS prosjecna_snaga_kwp,
                      ROUND(AVG(proizvodnja_kwh / NULLIF(snaga_kwp, 0))) AS prinos_kwh_po_kwp,
                      -- AVG preskače NULL (investicija se ne vraća), pa se ti izračuni broje posebno
                      ROUND(AVG(povrat_godina), 1)     AS prosjecan_povrat_god,
                      SUM(povrat_godina IS NULL)       AS bez_povrata,
                      ROUND(SUM(co2_tona), 2)          AS ukupno_co2_tona
               FROM izracuni
               GROUP BY grad
               ORDER BY broj_izracuna DESC"""
        ).fetchall()
    return [dict(r) for r in redovi]
