"""
PVGIS API (Evropska komisija, Joint Research Centre).

Za datu lokaciju vraća očekivanu proizvodnju fotonaponskog sistema po mjesecima,
na osnovu VIŠEGODIŠNJEG PROSJEKA satelitskih mjerenja sunčevog zračenja.

Napomena: PVGIS ne dozvoljava pozive direktno iz browsera (AJAX/CORS),
zato ga poziva naš Flask backend.

Pozivamo ga uvijek za sistem od 1 kWp -> dobijemo "specifični prinos" (kWh po kWp),
pa ga u kalkulatoru množimo stvarnom snagom sistema. Tako jedan poziv važi
za bilo koju veličinu krova.
"""

import requests

import config
from servisi import baza


class PvgisGreska(Exception):
    pass


def specificni_prinos(lat, lon, nagib, orijentacija):
    """
    Vraća rječnik:
      {
        "mjesecno_kwh_po_kwp": [12 vrijednosti],
        "godisnje_kwh_po_kwp": float,
        "zracenje_mjesecno_kwh_m2": [12 vrijednosti],
        "izvor": "PVGIS" | "PVGIS (keš)"
      }
    """
    kljuc = f"{lat:.3f}|{lon:.3f}|{nagib}|{orijentacija}|{config.GUBICI_SISTEMA_PROCENAT}"
    kes = baza.procitaj_kes(kljuc, max_dana=config.PVGIS_KES_DANA)
    if kes:
        kes["izvor"] = "PVGIS (sačuvano u bazi)"
        return kes

    parametri = {
        "lat": lat,
        "lon": lon,
        "peakpower": 1,
        "loss": config.GUBICI_SISTEMA_PROCENAT,
        "angle": nagib,
        "aspect": orijentacija,
        "outputformat": "json",
    }

    podaci = None
    posljednja_greska = None
    for url in (config.PVGIS_URL, config.PVGIS_URL_REZERVA):
        try:
            odgovor = requests.get(url, params=parametri, timeout=config.HTTP_TIMEOUT)
            odgovor.raise_for_status()
            podaci = odgovor.json()
            break
        except (requests.RequestException, ValueError) as e:
            posljednja_greska = e

    if podaci is None:
        stari = baza.procitaj_kes(kljuc)  # i stariji od 90 dana: višegodišnji prosjek se jedva mijenja
        if stari:
            stari["izvor"] = "PVGIS (sačuvano u bazi)"
            return stari
        raise PvgisGreska(f"PVGIS trenutno nije dostupan: {posljednja_greska}")

    rezultat = obradi_odgovor(podaci)
    baza.upisi_kes(kljuc, rezultat)
    rezultat["izvor"] = "PVGIS"
    return rezultat


def obradi_odgovor(podaci):
    """Izvlači samo ono što nam treba iz PVGIS JSON odgovora."""
    try:
        mjeseci = sorted(podaci["outputs"]["monthly"]["fixed"], key=lambda m: m["month"])
        godisnje = podaci["outputs"]["totals"]["fixed"]["E_y"]
    except (KeyError, TypeError) as e:
        raise PvgisGreska(f"Neočekivan format PVGIS odgovora: {e}")

    return {
        "mjesecno_kwh_po_kwp": [round(m["E_m"], 1) for m in mjeseci],
        "godisnje_kwh_po_kwp": round(godisnje, 1),
        "zracenje_mjesecno_kwh_m2": [round(m.get("H(i)_m", 0), 1) for m in mjeseci],
    }


# ---------------------------------------------------------------- udio proizvodnje u nižoj tarifi
def _lokalno_vrijeme(t_utc):
    """UTC -> vrijeme u Crnoj Gori (CET, ljeti CEST od posljednje nedjelje u martu do posljednje u oktobru, 01 h UTC)."""
    from datetime import datetime, timedelta

    def posljednja_nedjelja(godina, mjesec):
        d = datetime(godina, mjesec + 1, 1) - timedelta(days=1)
        return d - timedelta(days=(d.weekday() + 1) % 7)

    pocetak = posljednja_nedjelja(t_utc.year, 3).replace(hour=1)
    kraj = posljednja_nedjelja(t_utc.year, 10).replace(hour=1)
    ljeto = pocetak <= t_utc < kraj
    return t_utc + timedelta(hours=2 if ljeto else 1), ljeto


def _sat_nize_tarife_radnim_danom(lokalno, ljeto, brojilo):
    """Sati niže tarife od ponedjeljka do subote (EPCG račun): novo 23-07 h; staro zimi 23-07 h, ljeti 00-08 h."""
    h = lokalno.hour
    if brojilo == "staro" and ljeto:
        return h < 8
    return h >= 23 or h < 7


def obradi_satne(podaci, brojilo):
    """
    Udio proizvodnje u nižoj tarifi po mjesecima:
        udio = 1/7 + 6/7 x (proizvodnja u satima niže tarife radnim danom / ukupna proizvodnja)
    Nedjeljom je niža tarifa cijeli dan, a vrijeme ne zavisi od dana u sedmici, pa je očekivani
    udio nedjelja tačno 1/7; jutarnji dio se računa iz satnih PVGIS podataka za sve dane.
    """
    from datetime import datetime

    ukupno, nt = [0.0] * 12, [0.0] * 12
    for red in podaci["outputs"]["hourly"]:
        t = datetime.strptime(red["time"][:11] + "00", "%Y%m%d:%H%M")
        lokalno, ljeto = _lokalno_vrijeme(t)
        m = lokalno.month - 1
        ukupno[m] += red["P"]
        if _sat_nize_tarife_radnim_danom(lokalno, ljeto, brojilo):
            nt[m] += red["P"]
    return [round(1 / 7 + 6 / 7 * (n / u if u else 0.0), 4) for n, u in zip(nt, ukupno)]


def udio_nt_proizvodnje(lat, lon, nagib, orijentacija, brojilo):
    """12 mjesečnih udjela proizvodnje u nižoj tarifi za datu površinu krova (keš u bazi)."""
    od, do = config.PVGIS_SATNI_GODINE
    kljuc = f"nt|{lat:.3f}|{lon:.3f}|{nagib}|{orijentacija}|{brojilo}|{od}-{do}"
    kes = baza.procitaj_kes(kljuc, max_dana=config.PVGIS_KES_DANA)
    if kes:
        return kes["udio_nt"]
    parametri = {"lat": lat, "lon": lon, "angle": nagib, "aspect": orijentacija, "pvcalculation": 1,
                 "peakpower": 1, "loss": config.GUBICI_SISTEMA_PROCENAT, "startyear": od, "endyear": do,
                 "outputformat": "json"}
    try:
        odgovor = requests.get(config.PVGIS_SATNI_URL, params=parametri, timeout=config.HTTP_TIMEOUT * 3)
        odgovor.raise_for_status()
        udio = obradi_satne(odgovor.json(), brojilo)
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        stari = baza.procitaj_kes(kljuc)
        if stari:
            return stari["udio_nt"]
        raise PvgisGreska(f"PVGIS satni podaci trenutno nisu dostupni: {e}")
    baza.upisi_kes(kljuc, {"udio_nt": udio})
    return udio
