"""
Početne cijene struje za današnji dan.

Cijene mreže u Crnoj Gori utvrđuje REGAGEN unaprijed, po godinama. Zato su odluke upisane ovdje sa datumom
od kog važe, pa aplikacija 1. januara sama pređe na nove cijene. Aktivna energija (EPCG), naknada za OIE i
PDV nijesu u tim odlukama: za njih ostaje posljednji provjereni račun (config.TARIFA), a korisnik upisuje
cijene sa svog računa.
"""

from datetime import date, datetime, timedelta, timezone

import config

# REGAGEN, Odluka broj 26/2902-22 od 30.11.2026. (regulatorni period 2027-2029), tačke 7-9, 16-18 i 25-27:
# kupci na 0,4 kV bez mjerenja snage, dvotarifno; fiksni dio za priključnu snagu preko 8 do 16 kW. Bez PDV-a.
# https://regagen.co.me/wp-content/uploads/2026/12/2026.11.30_CEDIS_RDP_-Odluka.pdf
ODLUKE = [
    (date(2027, 1, 1), {"mrezni_kapacitet": {"VT": 0.034534, "NT": 0.017267},
                        "gubici": {"VT": 0.016123, "NT": 0.008062}, "fiksni_mjesecno": 1.1633}),
    (date(2028, 1, 1), {"mrezni_kapacitet": {"VT": 0.034084, "NT": 0.017042},
                        "gubici": {"VT": 0.015856, "NT": 0.007928}, "fiksni_mjesecno": 1.0963}),
    (date(2029, 1, 1), {"mrezni_kapacitet": {"VT": 0.033746, "NT": 0.016873},
                        "gubici": {"VT": 0.015524, "NT": 0.007762}, "fiksni_mjesecno": 1.0293}),
]


def danas():
    """Datum po zimskom vremenu u Crnoj Gori (cijene se mijenjaju 1. januara), bez obzira na sat servera."""
    return datetime.now(timezone(timedelta(hours=1))).date()


def vazeca(dan=None):
    """(tarifa, izvor) koji važe na dati dan; bez argumenta: danas."""
    dan = dan or danas()
    odluka = None
    for pocetak, cijene in ODLUKE:
        if dan >= pocetak:
            odluka = (pocetak.year, cijene)
    if odluka is None:
        return config.TARIFA, config.TARIFA_IZVOR
    godina, cijene = odluka
    napomena = "" if dan.year == godina else f" (cijene za {dan.year}. još nijesu unesene, provjerite svoj račun)"
    return {**config.TARIFA, **cijene}, (
        f"mreža: REGAGEN, cijene za {godina}. godinu{napomena}; ostalo: {config.TARIFA_IZVOR}")
