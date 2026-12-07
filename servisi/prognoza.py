"""
Open-Meteo API - prognoza vremena (besplatno, bez API ključa).

Za razliku od PVGIS-a (višegodišnji prosjek), ovi podaci se mijenjaju SVAKI DAN.
Proizvodnja iz zračenja se računa PVGIS odnosom za taj mjesec (E_m / H(i)_m), isto kao
za protekle dane, pa su prognoza i istorija uporedive.
Ukratko:
uzimamo prognozu sunčevog zračenja na kosoj površini (pod nagibom i orijentacijom
krova) i oblačnosti za naredna 3 dana i procjenjujemo dnevnu proizvodnju sistema.
"""

from collections import defaultdict

import requests

import config

DANI = ["Ponedjeljak", "Utorak", "Srijeda", "Četvrtak", "Petak", "Subota", "Nedjelja"]


class PrognozaGreska(Exception):
    pass


def _preuzmi(lat, lon, nagib, azimut, dana):
    parametri = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "global_tilted_irradiance,cloud_cover",
        "tilt": nagib,
        "azimuth": azimut,
        "forecast_days": dana,
        "timezone": "Europe/Podgorica",
    }
    try:
        odgovor = requests.get(config.OPEN_METEO_URL, params=parametri, timeout=config.HTTP_TIMEOUT)
        odgovor.raise_for_status()
        return odgovor.json()
    except (requests.RequestException, ValueError) as e:
        raise PrognozaGreska(f"Open-Meteo trenutno nije dostupan: {e}")


def prognoza_proizvodnje(lat, lon, povrsi, dana=3):
    """
    povrsi: lista {azimut, nagib, kwp}. Za svaku površinu se uzima zračenje na TOJ kosoj
    površini, pa se proizvodnja sabira po danima.
    """
    ukupno = None
    for p in povrsi:
        if p["kwp"] <= 0:
            continue
        dani = obradi_odgovor(_preuzmi(lat, lon, p["nagib"], p["azimut"], dana), p["kwp"], p.get("prinos"))
        if ukupno is None:
            ukupno = dani
        else:
            for u, d in zip(ukupno, dani):
                u["proizvodnja_kwh"] = round(u["proizvodnja_kwh"] + d["proizvodnja_kwh"], 1)
    if ukupno is None:
        raise PrognozaGreska("Nema panela za prognozu.")
    return ukupno


def odnos_performansi(prinos, mjesec):
    """
    Koliko kWh daje 1 kWp po 1 kWh/m² zračenja u tom mjesecu: PVGIS E_m / H(i)_m.
    Uključuje SVE gubitke iz PVGIS modela (i temperaturu panela), pa se prognoza i grafikon
    proteklih dana računaju istim modelom. Bez PVGIS podataka koristi se 1 - gubici sistema.
    """
    if prinos:
        e, h = prinos["mjesecno_kwh_po_kwp"][mjesec - 1], prinos["zracenje_mjesecno_kwh_m2"][mjesec - 1]
        if h > 0:
            return e / h
    return config.PERFORMANCE_RATIO


def obradi_odgovor(podaci, snaga_kwp, prinos=None):
    """Sabira satne vrijednosti u dnevne (W/m² po satu -> kWh/m² po danu)."""
    from datetime import date

    try:
        sati = podaci["hourly"]["time"]
        zracenje = podaci["hourly"]["global_tilted_irradiance"]
        oblacnost = podaci["hourly"]["cloud_cover"]
    except (KeyError, TypeError) as e:
        raise PrognozaGreska(f"Neočekivan format Open-Meteo odgovora: {e}")

    zracenje_po_danu = defaultdict(float)
    oblacnost_po_danu = defaultdict(list)
    for vrijeme, z, o in zip(sati, zracenje, oblacnost):
        dan = vrijeme[:10]
        zracenje_po_danu[dan] += (z or 0) / 1000  # Wh/m² -> kWh/m²
        sat = int(vrijeme[11:13])
        if 7 <= sat <= 18 and o is not None:     # oblačnost nas zanima samo danju
            oblacnost_po_danu[dan].append(o)

    rezultat = []
    for dan in sorted(zracenje_po_danu):
        kwh_m2 = zracenje_po_danu[dan]
        obl = oblacnost_po_danu[dan]
        rezultat.append({
            "datum": dan,
            "dan": DANI[date.fromisoformat(dan).weekday()],
            "zracenje_kwh_m2": round(kwh_m2, 2),
            "oblacnost_procenat": round(sum(obl) / len(obl)) if obl else None,
            "proizvodnja_kwh": round(snaga_kwp * kwh_m2 * odnos_performansi(prinos, int(dan[5:7])), 1),
        })
    return rezultat


# ---------------------------------------------------------------- protekli dani
def protekli_dani(lat, lon, povrsi, dana=30):
    """
    Stvarna (procijenjena) proizvodnja za proteklih `dana` dana, u poređenju sa prosjekom.

    povrsi: lista {azimut, nagib, kwp, prinos}, gdje je prinos rezultat PVGIS-a (za 1 kWp).
    Za svaki dan i svaku površinu:
        prosjek_kwh  = PVGIS E_m[mjesec] / broj dana u mjesecu x kWp
        odnos        = stvarno zračenje na površini (Open-Meteo) / prosječno zračenje (PVGIS H(i)_m / broj dana)
        stvarno_kwh  = prosjek_kwh x odnos
    Tako se porede ista veličina (zračenje na kosoj površini) iz dva izvora, a gubici sistema
    (temperatura, invertor, kablovi) ostaju isti kao u PVGIS modelu.
    """
    import calendar
    from datetime import date

    po_danu = {}
    for p in povrsi:
        if p["kwp"] <= 0:
            continue
        podaci = _preuzmi_proslost(lat, lon, p["nagib"], p["azimut"], dana)
        zracenje = defaultdict(float)
        for vrijeme, z in zip(podaci["hourly"]["time"], podaci["hourly"]["global_tilted_irradiance"]):
            zracenje[vrijeme[:10]] += (z or 0) / 1000
        danas = _danas_na_lokaciji(podaci)
        for dan, kwh_m2 in zracenje.items():
            if dan >= danas:  # današnji dan još nije završen
                continue
            d = date.fromisoformat(dan)
            dana_u_mj = calendar.monthrange(d.year, d.month)[1]
            prosjek = p["prinos"]["mjesecno_kwh_po_kwp"][d.month - 1] / dana_u_mj * p["kwp"]
            h_prosjek = p["prinos"]["zracenje_mjesecno_kwh_m2"][d.month - 1] / dana_u_mj
            stvarno = prosjek * (kwh_m2 / h_prosjek) if h_prosjek > 0 else 0
            r = po_danu.setdefault(dan, {"datum": dan, "stvarno_kwh": 0.0, "prosjek_kwh": 0.0})
            r["stvarno_kwh"] += stvarno
            r["prosjek_kwh"] += prosjek
    if not po_danu:
        raise PrognozaGreska("Nema podataka za protekle dane.")

    dani = sorted(po_danu.values(), key=lambda r: r["datum"])
    for r in dani:
        r["stvarno_kwh"] = round(r["stvarno_kwh"], 1)
        r["prosjek_kwh"] = round(r["prosjek_kwh"], 1)
    ukupno = sum(r["stvarno_kwh"] for r in dani)
    prosjek = sum(r["prosjek_kwh"] for r in dani)
    return {
        "dani": dani,
        "ukupno_kwh": round(ukupno),
        "prosjek_kwh": round(prosjek),
        "procenat_prosjeka": round(100 * ukupno / prosjek) if prosjek else None,
        "juce": dani[-1],
    }


def _danas_na_lokaciji(podaci):
    """
    Današnji datum po vremenu u Crnoj Gori. Server (npr. Render) radi po UTC-u, pa bi između
    ponoći i 01/02 h date.today() vratio jučerašnji datum. Open-Meteo javlja pomak zone.
    """
    from datetime import date, datetime, timedelta, timezone

    pomak = podaci.get("utc_offset_seconds")
    if pomak is None:
        return date.today().isoformat()
    return (datetime.now(timezone.utc) + timedelta(seconds=pomak)).date().isoformat()


def _preuzmi_proslost(lat, lon, nagib, azimut, dana):
    parametri = {
        "latitude": lat, "longitude": lon,
        "hourly": "global_tilted_irradiance",
        "tilt": nagib, "azimuth": azimut,
        "past_days": dana, "forecast_days": 1,
        "timezone": "Europe/Podgorica",
    }
    try:
        odgovor = requests.get(config.OPEN_METEO_URL, params=parametri, timeout=config.HTTP_TIMEOUT)
        odgovor.raise_for_status()
        podaci = odgovor.json()
        podaci["hourly"]["time"], podaci["hourly"]["global_tilted_irradiance"]
        return podaci
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        raise PrognozaGreska(f"Podaci za protekle dane trenutno nisu dostupni: {e}")
