"""
Automatsko ažuriranje podataka.

Aplikacija pri pokretanju, a zatim svaka 24 sata (config.INTERVAL_AZURIRANJA_SATI),
sama preuzima najnovije zvanične podatke i upisuje ih u bazu:

  Podatak               Izvor                                     Koliko često se mijenja
  -------------------   ---------------------------------------   -------------------------
  Cijena struje         Eurostat API (nrg_pc_204), Crna Gora,      dva puta godišnje (polugodišta)
                        za svih 5 razreda godišnje potrošnje
  Emisioni faktor CO2   Our World in Data (Ember), Crna Gora       jednom godišnje
  Tarife EPCG           web scraping (servisi/scraper_cijena.py)   kad EPCG / REGAGEN promijene tarife

Uz to, bez ikakvog ažuriranja:
  - prognoza (Open-Meteo) se preuzima svježa pri svakom izračunu,
  - PVGIS odgovori se u bazi čuvaju najviše 90 dana pa se preuzimaju ponovo.

Svako ažuriranje se bilježi u tabelu "azuriranja" (uspjeh ili greška), a svaka nova
vrijednost u tabelu "parametri", pa se vidi istorija promjena kroz vrijeme.
Ako izvor nije dostupan, aplikacija nastavlja da radi sa posljednjim sačuvanim podatkom.

Ručno pokretanje:  py -m servisi.azuriranje
"""

import csv
import io
import os
import threading
import time

import requests

import config
from servisi import baza, scraper_cijena

ZAGLAVLJA = {"User-Agent": "Mozilla/5.0 (solarni-kalkulator; +https://github.com/byp4ssnet/solarni-kalkulator)"}
_nit_pokrenuta = False
_brava = threading.Lock()

# Ručno ažuriranje (dugme "Ažuriraj sada" / POST /api/azuriraj) je javno, pa je ograničeno:
# najviše jednom u RAZMAK sekundi za cijeli server (ne po posjetiocu) i nikad dva istovremeno.
# Automatsko ažuriranje svaka 24 h (_petlja) ide mimo ovog ograničenja.
_rucno_brava = threading.Lock()
_rucno_posljednje = 0.0


def _razmak_rucnog():
    try:
        return max(0, int(os.environ.get("AZURIRAJ_RAZMAK_SEKUNDI", "600")))
    except ValueError:
        return 600


def rucno_azuriraj():
    """Ručno ažuriranje uz ograničenje. Vraća (rezultat, None) ili (None, sekundi_do_sljedeceg)."""
    global _rucno_posljednje
    if not _rucno_brava.acquire(blocking=False):
        return None, _razmak_rucnog() or 1  # ažuriranje je već u toku
    try:
        sada = time.monotonic()
        preostalo = _razmak_rucnog() - (sada - _rucno_posljednje)
        if _rucno_posljednje and preostalo > 0:
            return None, int(preostalo) + 1
        _rucno_posljednje = sada
        return azuriraj_sve(), None
    finally:
        _rucno_brava.release()


def _citljiv_period(period):
    """'2026-S1' -> '1. polugodište 2026.'"""
    if period and "-S" in period:
        godina, polugodiste = period.split("-S")
        return f"{polugodiste}. polugodište {godina}."
    return period


# ------------------------------------------------------------------ Eurostat
def preuzmi_eurostat():
    """Jedan zahtjev: svi razredi potrošnje, cijela istorija (za cijenu i za rast cijene)."""
    odg = requests.get(config.EUROSTAT_URL, params=config.EUROSTAT_PARAMETRI,
                       headers=ZAGLAVLJA, timeout=config.HTTP_TIMEOUT)
    odg.raise_for_status()
    return odg.json()


def obradi_eurostat(podaci):
    """
    Čita JSON-stat 2.0 odgovor i vraća cijenu za SVAKI razred potrošnje, za najnoviji
    period u kome postoje podaci.
    U JSON-stat formatu vrijednosti su u jednom ravnom nizu; pozicija se računa iz
    indeksa svake dimenzije (redoslijed dimenzija je u "id", veličine u "size").
    """
    ids, velicine = podaci["id"], podaci["size"]
    vrijednosti = podaci.get("value") or {}
    if not vrijednosti:
        raise ValueError("Eurostat nije vratio vrijednosti za Crnu Goru.")
    koraci = [1] * len(ids)
    for i in range(len(ids) - 2, -1, -1):
        koraci[i] = koraci[i + 1] * velicine[i + 1]
    i_razred, i_vrijeme = ids.index("nrg_cons"), ids.index("time")
    razredi = podaci["dimension"]["nrg_cons"]["category"]["index"]
    periodi = podaci["dimension"]["time"]["category"]["index"]

    for period in sorted(periodi, key=lambda p: periodi[p], reverse=True):
        cijene = {}
        for kod, _, _ in config.RAZREDI_POTROSNJE:
            if kod not in razredi:
                continue
            pozicija = razredi[kod] * koraci[i_razred] + periodi[period] * koraci[i_vrijeme]
            v = vrijednosti.get(str(pozicija))
            if v is not None and config.SCRAPER_MIN_CIJENA <= float(v) <= config.SCRAPER_MAX_CIJENA:
                cijene[kod] = round(float(v), 4)
        if cijene:
            return {"cijene": cijene, "period": period, "objavljeno": podaci.get("updated")}
    raise ValueError("Eurostat nema važećih cijena ni za jedan razred potrošnje.")


def obradi_rast_cijene(podaci, kod=None):
    """
    Prosječan godišnji rast cijene (složeni, CAGR) iz Eurostat istorije za jedan razred potrošnje:
        rast = (cijena_posljednja / cijena_prva) ^ (1 / broj_godina) - 1
    Porede se samo PRVA polugodišta (S1 sa S1), da sezona ne utiče na rezultat.
    """
    kod = kod or config.RAZRED_ZA_RAST
    ids, velicine = podaci["id"], podaci["size"]
    vrijednosti = podaci.get("value") or {}
    koraci = [1] * len(ids)
    for i in range(len(ids) - 2, -1, -1):
        koraci[i] = koraci[i + 1] * velicine[i + 1]
    razredi = podaci["dimension"]["nrg_cons"]["category"]["index"]
    periodi = podaci["dimension"]["time"]["category"]["index"]
    if kod not in razredi:
        raise ValueError(f"Eurostat nema razred {kod}.")
    niz = []
    for period, indeks in periodi.items():
        if not period.endswith("-S1"):
            continue
        v = vrijednosti.get(str(razredi[kod] * koraci[ids.index("nrg_cons")] + indeks * koraci[ids.index("time")]))
        if v is not None and config.SCRAPER_MIN_CIJENA <= float(v) <= config.SCRAPER_MAX_CIJENA:
            niz.append((int(period[:4]), float(v), period))
    niz.sort()
    if len(niz) < 2 or niz[-1][0] - niz[0][0] < config.MIN_GODINA_ZA_RAST:
        raise ValueError(f"Eurostat istorija je prekratka za trend (potrebno bar {config.MIN_GODINA_ZA_RAST} godina).")
    (g0, c0, p0), (g1, c1, p1) = niz[0], niz[-1]
    rast = (c1 / c0) ** (1 / (g1 - g0)) - 1
    return {"vrijednost": round(rast, 4), "period": f"{p0} – {p1}",
            "opis": f"{c0:.4f} → {c1:.4f} €/kWh za {g1 - g0} godina".replace(".", ",")}


def razred_za_potrosnju(godisnje_kwh):
    for kod, od, do in config.RAZREDI_POTROSNJE:
        if od <= godisnje_kwh < do:
            return kod
    return config.RAZREDI_POTROSNJE[-1][0]


def opis_razreda(kod):
    for k, od, do in config.RAZREDI_POTROSNJE:
        if k == kod:
            return f"od {od:,} kWh godišnje".replace(",", ".") if do == float("inf") else \
                f"{od:,}-{do - 1:,} kWh godišnje".replace(",", ".")
    return kod


# ------------------------------------------------------------------ OWID / Ember
def preuzmi_co2_owid():
    odg = requests.get(config.OWID_CO2_URL, headers=ZAGLAVLJA, timeout=config.HTTP_TIMEOUT)
    odg.raise_for_status()
    return obradi_owid(odg.text)


def obradi_owid(tekst):
    """CSV sa kolonama entity, code, year, <vrijednost gCO2/kWh>; uzima najnoviju godinu za Crnu Goru."""
    citac = csv.reader(io.StringIO(tekst))
    zaglavlje = next(citac)
    i_kod, i_god = zaglavlje.index("code"), zaglavlje.index("year")
    i_vr = next(i for i, k in enumerate(zaglavlje) if "gco2" in k.lower() and "year" not in k.lower())
    redovi = []
    for red in citac:
        if len(red) > i_vr and red[i_kod] == config.OWID_KOD_ZEMLJE and red[i_vr]:
            redovi.append((int(red[i_god]), float(red[i_vr])))
    if not redovi:
        raise ValueError("U podacima nema vrijednosti za Crnu Goru.")
    godina, g_po_kwh = max(redovi)
    return {"vrijednost": round(g_po_kwh / 1000, 3), "period": str(godina)}


# ------------------------------------------------------------------ glavna funkcija
def azuriraj_sve():
    """Pokreće sva ažuriranja. Greška jednog izvora ne zaustavlja ostale."""
    rezultat = {}

    izvor = "Eurostat (nrg_pc_204)"
    sirovo = None
    try:
        sirovo = preuzmi_eurostat()
        podatak = obradi_eurostat(sirovo)
        promjene = [kod for kod, v in podatak["cijene"].items()
                    if baza.sacuvaj_parametar(f"cijena_struje:{kod}", v, podatak["period"], izvor)]
        glavni = podatak["cijene"].get("KWH2500-4999") or next(iter(podatak["cijene"].values()))
        if baza.sacuvaj_parametar("cijena_struje", glavni, podatak["period"], izvor):
            promjene.append("tipično domaćinstvo")
        poruka = (f"cijene za {len(podatak['cijene'])} razreda potrošnje ({podatak['period']}), "
                  + ", ".join(f"{kod}: {v}" for kod, v in podatak["cijene"].items())
                  + (" - NOVE VRIJEDNOSTI" if promjene else ""))
        baza.zabiljezi_azuriranje(izvor, True, poruka)
        rezultat["cijena_struje"] = {"uspjeh": True, "vrijednost": glavni, **podatak, "promjena": bool(promjene)}
    except Exception as e:  # mreža, format, ...
        baza.zabiljezi_azuriranje(izvor, False, str(e)[:300])
        rezultat["cijena_struje"] = {"uspjeh": False, "greska": str(e)[:300]}
    print(f"[azuriranje] {izvor}: {rezultat['cijena_struje']}")

    # Rast cijene iz istog Eurostat odgovora (bez dodatnog poziva)
    izvor_rasta = "Eurostat (nrg_pc_204), trend cijene"
    if sirovo is not None:
        try:
            rast = obradi_rast_cijene(sirovo)
            promjena = baza.sacuvaj_parametar("rast_cijene", rast["vrijednost"], rast["period"], izvor_rasta)
            baza.zabiljezi_azuriranje(izvor_rasta, True,
                                      f"rast cijene = {rast['vrijednost'] * 100:.2f}% godišnje ({rast['period']}; {rast['opis']})"
                                      + (" - NOVA VRIJEDNOST" if promjena else ""))
            rezultat["rast_cijene"] = {"uspjeh": True, **rast, "promjena": promjena}
        except Exception as e:
            baza.zabiljezi_azuriranje(izvor_rasta, False, str(e)[:300])
            rezultat["rast_cijene"] = {"uspjeh": False, "greska": str(e)[:300]}

    izvor = "Our World in Data / Ember"
    try:
        podatak = preuzmi_co2_owid()
        promjena = baza.sacuvaj_parametar("co2_faktor", podatak["vrijednost"], podatak["period"], izvor)
        poruka = f"co2_faktor = {podatak['vrijednost']} ({podatak['period']})" + (" - NOVA VRIJEDNOST" if promjena else "")
        baza.zabiljezi_azuriranje(izvor, True, poruka)
        rezultat["co2_faktor"] = {"uspjeh": True, **podatak, "promjena": promjena}
    except Exception as e:
        baza.zabiljezi_azuriranje(izvor, False, str(e)[:300])
        rezultat["co2_faktor"] = {"uspjeh": False, "greska": str(e)[:300]}
    print(f"[azuriranje] {izvor}: {rezultat['co2_faktor']}")

    try:
        s = scraper_cijena.scrapuj()
        # 1 = uspjeh, 2 = informacija (stranica pročitana, ali tarife nisu objavljene kao tekst)
        baza.zabiljezi_azuriranje(
            "Scraping tarifa (EPCG/REGAGEN)", 1 if s else 2,
            f"pronađeno {s['cijena']} €/kWh na {s['izvor']}" if s else
            "tarife nisu objavljene kao tekst na stranici (objavljuju se u PDF-u); "
            "koristi se zvanična Eurostat cijena")
        rezultat["scraping"] = {"uspjeh": s is not None, **(s or {})}
    except Exception as e:
        baza.zabiljezi_azuriranje("Scraping tarifa (EPCG/REGAGEN)", False, str(e)[:300])
        rezultat["scraping"] = {"uspjeh": False, "greska": str(e)[:300]}

    return rezultat


# ------------------------------------------------------------------ vrijednosti koje aplikacija koristi
def cijene_po_razredima():
    """Najnovije Eurostat cijene za sve razrede potrošnje, od najmanjeg razreda (lista čuva redoslijed)."""
    rez = []
    for kod, _, _ in config.RAZREDI_POTROSNJE:
        p = baza.posljednji_parametar(f"cijena_struje:{kod}")
        if p:
            rez.append({"kod": kod, "cijena": p["vrijednost"], "period": _citljiv_period(p["period"]),
                        "opis": opis_razreda(kod), "datum": p["datum_preuzimanja"]})
    return rez


def cijena_za_potrosnju(godisnje_kwh):
    """Cijena iz Eurostat razreda u koji spada godišnja potrošnja korisnika."""
    kod = razred_za_potrosnju(godisnje_kwh)
    p = baza.posljednji_parametar(f"cijena_struje:{kod}")
    if p:
        return {"cijena": p["vrijednost"], "izvor": f"Eurostat, razred {opis_razreda(kod)}",
                "period": _citljiv_period(p["period"]), "razred": kod}
    a = aktuelna_cijena()
    return {**a, "razred": None}


def aktuelna_cijena():
    """Prioritet: 1) Eurostat (zvanično)  2) scrapovana tarifa  3) rezervna iz config.py"""
    p = baza.posljednji_parametar("cijena_struje")
    if p:
        return {"cijena": p["vrijednost"], "izvor": p["izvor"], "period": _citljiv_period(p["period"]),
                "datum": p["datum_preuzimanja"]}
    s = baza.posljednja_cijena()
    if s:
        return {"cijena": s["cijena_eur_kwh"], "izvor": s["izvor"], "period": None, "datum": s["datum"]}
    return {"cijena": config.CIJENA_STRUJE_EUR_KWH, "izvor": "rezervna vrijednost (config.py)",
            "period": "1. polugodište 2026.", "datum": None}


def aktuelni_co2():
    p = baza.posljednji_parametar("co2_faktor")
    if p:
        return {"vrijednost": p["vrijednost"], "izvor": p["izvor"], "period": p["period"],
                "datum": p["datum_preuzimanja"]}
    return {"vrijednost": config.CO2_KG_PO_KWH, "izvor": "rezervna vrijednost (config.py)",
            "period": "2025", "datum": None}


def aktuelni_rast_cijene():
    p = baza.posljednji_parametar("rast_cijene")
    if p:
        return {"vrijednost": p["vrijednost"], "izvor": p["izvor"], "period": p["period"],
                "datum": p["datum_preuzimanja"]}
    return {"vrijednost": config.RAST_CIJENE_GODISNJE, "izvor": "rezervna vrijednost (config.py, Eurostat)",
            "period": "2011-S1 – 2026-S1", "datum": None}


def pregled():
    """Sve što korisnik treba da vidi o svježini podataka."""
    return {
        "rast_cijene": aktuelni_rast_cijene(),
        "cijena_struje": aktuelna_cijena(),
        "cijene_po_razredima": cijene_po_razredima(),
        "co2_faktor": aktuelni_co2(),
        "istorija_cijene": baza.istorija_parametra("cijena_struje"),
        "istorija_co2": baza.istorija_parametra("co2_faktor"),
        "dnevnik": baza.posljednja_azuriranja(),
        "interval_sati": config.INTERVAL_AZURIRANJA_SATI,
    }


# ------------------------------------------------------------------ pozadinsko ažuriranje
def _petlja():
    while True:
        uspjeh = False
        try:
            rezultat = azuriraj_sve()
            uspjeh = all(rezultat[k]["uspjeh"] for k in ("cijena_struje", "co2_faktor"))
        except Exception as e:
            print(f"[azuriranje] neočekivana greška: {e}")
        # Ako izvor nije odgovorio (npr. server se upalio prije interneta), novi pokušaj je za sat, a ne za dan.
        time.sleep((config.INTERVAL_AZURIRANJA_SATI if uspjeh else 1) * 3600)


def pokreni_u_pozadini():
    """Pokreće ažuriranje u pozadinskoj niti (odmah, pa svaka 24 h). Poziva se jednom."""
    global _nit_pokrenuta
    if not config.AUTO_AZURIRANJE:
        return
    with _brava:
        if _nit_pokrenuta:
            return
        _nit_pokrenuta = True
    threading.Thread(target=_petlja, name="azuriranje-podataka", daemon=True).start()


if __name__ == "__main__":
    baza.inicijalizuj()
    for k, v in azuriraj_sve().items():
        print(k, "->", v)
