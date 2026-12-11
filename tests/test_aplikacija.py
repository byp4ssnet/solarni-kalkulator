"""
Testovi bez interneta: PVGIS i Open-Meteo odgovori se simuliraju (isti format kao pravi API).
Pokretanje:  python -m pytest -q
"""

import io
import os
import sys
import tempfile
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.sqlite3")
os.environ["AUTO_AZURIRANJE"] = "0"  # bez pozadinske niti u testovima
os.environ["AZURIRAJ_RAZMAK_SEKUNDI"] = "0"  # testovi ručno ažuriraju više puta zaredom
# Testovi nikad ne šalju na pravi Discord / Loki iz .env (prazna vrijednost ima prednost nad .env)
for _naziv in ("DISCORD_WEBHOOK_URL", "LOKI_URL", "LOKI_KORISNIK", "LOKI_TOKEN", "DNEVNIK_FAJL", "PODRSKA_TOKEN",
               "GITHUB_TOKEN", "GITHUB_REPO"):
    os.environ[_naziv] = ""

import json  # noqa: E402

import pytest  # noqa: E402

import app as aplikacija  # noqa: E402
from servisi import azuriranje, dogadjaji, github_issues, kalkulator, obracun, podrska, pravila, prognoza, pvgis, scraper_cijena, tarife  # noqa: E402
import config  # noqa: E402

# Približne vrijednosti za Podgoricu, 1 kWp, jug, 30° (kWh po mjesecu)
E_M = [70, 85, 120, 135, 155, 165, 180, 170, 135, 110, 78, 62]
LAZNI_PVGIS = {
    "outputs": {
        "monthly": {"fixed": [{"month": i + 1, "E_m": e, "E_d": e / 30, "H(i)_m": e * 1.2} for i, e in enumerate(E_M)]},
        "totals": {"fixed": {"E_y": sum(E_M)}},
    }
}


# Stvarni odgovor Eurostat API-ja za Crnu Goru, 1. polugodište 2026 (svi razredi potrošnje)
RAZREDI_INDEKS = {"TOT_KWH": 0, "KWH_LT1000": 1, "KWH1000-2499": 2, "KWH2500-4999": 3, "KWH5000-14999": 4,
                  "KWH_GE15000": 5, "KWH600": 6, "KWH1200": 7, "KWH3500": 8, "KWH7500": 9, "KWH20000": 10}
LAZNI_EUROSTAT = {
    "updated": "2026-10-19T23:00:00+0200",
    "id": ["freq", "siec", "nrg_cons", "unit", "tax", "currency", "geo", "time"],
    "size": [1, 1, 11, 1, 1, 1, 1, 1],
    "value": {"0": 0.1105, "1": 0.1662, "2": 0.1119, "3": 0.1039, "4": 0.1103, "5": 0.1140},
    "dimension": {"nrg_cons": {"category": {"index": RAZREDI_INDEKS}},
                  "time": {"category": {"index": {"2026-S1": 0}}}},
}
LAZNI_OWID = ("entity,code,year,co2_intensity__gco2_kwh\n"
              "Montenegro,MNE,2023,280.1\nMontenegro,MNE,2025,264.23\nSerbia,SRB,2025,600\n")


def lazna_prognoza():
    sati, zr, obl = [], [], []
    for dan in ("2026-11-28", "2026-11-29", "2026-11-30"):
        for h in range(24):
            sati.append(f"{dan}T{h:02d}:00")
            zr.append(max(0, 500 - 60 * abs(h - 12)) if dan != "2026-11-29" else 50)
            obl.append(20 if dan != "2026-11-29" else 95)
    return {"hourly": {"time": sati, "global_tilted_irradiance": zr, "cloud_cover": obl}}


def lazni_satni():
    """Satni PVGIS odgovor: 15. u mjesecu 2023, proizvodnja od 05 do 19 h UTC (06-20 h zimi, 07-21 h ljeti lokalno)."""
    sati = []
    for m in range(1, 13):
        for h in range(24):
            sati.append({"time": f"2023{m:02d}15:{h:02d}10", "P": 100.0 if 5 <= h <= 19 else 0.0})
    return {"outputs": {"hourly": sati}}


JUG = {"id": "glavna", "naziv": "Prednja strana", "azimut": 0, "nagib": 30, "max_panela": 20}
SJEVER = {"id": "zadnja", "naziv": "Zadnja strana", "azimut": 180, "nagib": 30, "max_panela": 20}


def forma(**dodatno):
    podaci = {"lat": "42.4411", "lon": "19.2636", "povrsi": json.dumps([JUG]), "potrosnja": "450", "udio_nt": "35"}
    podaci.update(dodatno)
    return podaci


UDIO_NT = 0.35          # udio potrošnje u nižoj tarifi (testna vrijednost)
NEDJELJE = [1 / 7] * 12  # udio proizvodnje u nižoj tarifi bez jutarnjih sati


def povrsi_sa_prinosom(*povrsi):
    prinos = pvgis.obradi_odgovor(LAZNI_PVGIS)
    return [{**p, "prinos": prinos, "udio_nt": NEDJELJE} for p in povrsi]


class LazniOdgovor:
    def __init__(self, json_podaci=None, tekst="", tip="text/html"):
        self._json, self.text, self.headers = json_podaci, tekst, {"Content-Type": tip}

    def raise_for_status(self):
        pass

    def json(self):
        return self._json


@pytest.fixture
def klijent(monkeypatch):
    def lazni_get(url, params=None, **kw):
        if "seriescalc" in url:
            return LazniOdgovor(lazni_satni())
        if "jrc" in url:
            return LazniOdgovor(LAZNI_PVGIS)
        if "open-meteo" in url:
            return LazniOdgovor(lazna_prognoza())
        if "eurostat" in url:
            return LazniOdgovor(LAZNI_EUROSTAT)
        if "ourworldindata" in url:
            return LazniOdgovor(tekst=LAZNI_OWID, tip="text/csv")
        return LazniOdgovor(tekst="<p>Cijena aktivne energije: 9,85 c€/kWh u višoj tarifi</p>")

    monkeypatch.setattr(pvgis.requests, "get", lazni_get)
    monkeypatch.setattr(prognoza.requests, "get", lazni_get)
    monkeypatch.setattr(scraper_cijena.requests, "get", lazni_get)
    monkeypatch.setattr(azuriranje.requests, "get", lazni_get)
    # cijene mreže zavise od datuma, pa testovi uvijek računaju kao da je decembar 2026.
    monkeypatch.setattr(tarife, "danas", lambda: date(2026, 12, 11))
    aplikacija.app.config["TESTING"] = True
    return aplikacija.app.test_client()


def test_izdvajanje_cijena():
    assert scraper_cijena.izdvoji_cijene("tarifa 9,7 c€/kWh") == [0.097]
    assert scraper_cijena.izdvoji_cijene("iznosi 0,1234 €/kWh") == [0.1234]
    assert scraper_cijena.izdvoji_cijene("snaga 120 kWh mjesečno") == []


def test_kalkulator_osnovno():
    r = kalkulator.izracunaj(povrsi_sa_prinosom(JUG), [450] * 12, UDIO_NT, 1100, 0.264)
    assert 0 < r["snaga_kwp"] <= 20 * 0.43
    assert r["proizvodnja_godisnja_kwh"] > 0
    assert r["povrat_godina"] and 3 < r["povrat_godina"] < 15
    assert len(r["novcani_tok_eur"]) == 26 and r["novcani_tok_eur"][0] == -r["investicija_eur"]


def test_racun_mjeseca_po_epcg_stavkama():
    # 200 kWh VT + 150 kWh NT, popust 21,5% (ukupno 350 <= 500 kWh): ručno po stavkama sa računa
    aktivna = (200 * 0.052424 + 150 * 0.026212) * (1 - 0.215)
    mreza = 200 * (0.039178 + 0.019130) + 150 * (0.019589 + 0.009565)
    oie = 50 * 0.004730  # OIE2 samo za kWh preko 300
    ocekivano = (aktivna + mreza + 1.3832 + oie) * 1.21
    assert abs(obracun.racun_mjeseca(200, 150, 0.215) - ocekivano) < 1e-9
    # preko 500 kWh nema popusta
    bez = obracun.racun_mjeseca(400, 150, 0.0)
    assert obracun.racun_mjeseca(400, 150, 0.38) == bez
    # bez potrošnje ostaje samo fiksni dio sa PDV-om
    assert abs(obracun.racun_mjeseca(0, 0) - 1.3832 * 1.21) < 1e-9


def test_neto_mjerenje_po_tarifama_i_depozit():
    nula = [0.0] * 12
    # potrošnja samo u NT, proizvodnja samo u VT: tarife se ne prebijaju (čl. 66)
    potrosnja = {"VT": nula, "NT": [100.0] * 12}
    proizvodnja = {"VT": [100.0] * 12, "NT": nula}
    r = obracun.obracun_godine(potrosnja, proizvodnja)
    assert r["racun_poslije"] == r["racun_prije"]                 # NT račun ostaje isti
    assert abs(r["visak_kwh"]["VT"] - 1200) < 1e-9                # sav VT ide u višak
    assert abs(r["isplata_viska"] - 1200 * 0.052424) < 1e-9       # po cijeni aktivne energije VT
    # depozit iz ljeta pokriva zimu: april-septembar višak 100, oktobar-mart manjak 100 -> sve se prebija
    ljeto = [1.0 if 3 <= m <= 8 else 0.0 for m in range(12)]
    potrosnja = {"VT": [100.0] * 12, "NT": nula}
    proizvodnja = {"VT": [200.0 * x for x in ljeto], "NT": nula}
    r = obracun.obracun_godine(potrosnja, proizvodnja)
    assert r["visak_kwh"]["VT"] < 1e-9 and r["isplata_viska"] < 1e-9
    assert abs(r["racun_poslije"] - 12 * obracun.racun_mjeseca(0, 0)) < 1e-9  # ostaje samo fiksni dio
    # obračunska godina počinje u aprilu: višak iz marta se ne prenosi na raniju zimu
    mart = [200.0 if m == 2 else 0.0 for m in range(12)]
    r = obracun.obracun_godine({"VT": [10.0] * 12, "NT": nula}, {"VT": mart, "NT": nula})
    assert abs(r["visak_kwh"]["VT"] - 190) < 1e-9


def test_kalkulator_usteda_iz_obracuna():
    r = kalkulator.izracunaj(povrsi_sa_prinosom(JUG), [100] * 12, UDIO_NT, 1100, 0.264, rezim="krov")
    assert r["proizvodnja_godisnja_kwh"] > r["potrosnja_godisnja_kwh"]
    assert abs(r["usteda_godisnja_eur"] - (r["racun_prije_eur"] - r["racun_poslije_eur"])) <= 1
    assert r["visak_vt_kwh"] > 0 and abs(r["proizvodnja_nt_procenat"] - 100 / 7) < 0.1


def test_baterija_ne_mijenja_ustedu():
    bez = kalkulator.izracunaj(povrsi_sa_prinosom(JUG), [450] * 12, UDIO_NT, 1100, 0.264)
    sa = kalkulator.izracunaj(povrsi_sa_prinosom(JUG), [450] * 12, UDIO_NT, 1100, 0.264,
                              baterija_kwh=10, cijena_baterije=711)
    assert sa["usteda_godisnja_eur"] == bez["usteda_godisnja_eur"]
    assert sa["investicija_eur"] == bez["investicija_eur"] + 7110
    # sa zamjenom baterije po isteku garancije ovaj sistem se ne vraća za 25 godina (None) ili se vraća kasnije
    assert sa["povrat_godina"] is None or sa["povrat_godina"] > bez["povrat_godina"]
    assert sa["povrat_bez_baterije_godina"] == bez["povrat_godina"]


def test_popust_samo_na_aktivnu_energiju():
    bez = obracun.racun_mjeseca(200, 100, 0.0)
    sa = obracun.racun_mjeseca(200, 100, 0.38)
    aktivna = 200 * 0.052424 + 100 * 0.026212
    assert abs((bez - sa) - aktivna * 0.38 * 1.21) < 1e-9  # umanjenje = 38% aktivne energije, sa PDV-om


def test_optimalna_prvo_najbolja_povrs():
    prinos_jug = pvgis.obradi_odgovor(LAZNI_PVGIS)
    prinos_sjever = {k: (v if k == "izvor" else ([x * 0.5 for x in v] if isinstance(v, list) else v * 0.5))
                     for k, v in prinos_jug.items()}
    povrsi = [{**SJEVER, "prinos": prinos_sjever, "udio_nt": NEDJELJE}, {**JUG, "prinos": prinos_jug, "udio_nt": NEDJELJE}]
    r = kalkulator.izracunaj(povrsi, [300] * 12, UDIO_NT, 1100, 0.264)
    po_id = {p["id"]: p["broj_panela"] for p in r["povrsi"]}
    assert po_id["glavna"] > 0 and po_id["zadnja"] == 0


def test_pravila_ulancavanje():
    r = kalkulator.izracunaj(povrsi_sa_prinosom(JUG, SJEVER), [150] * 12, UDIO_NT, 1100, 0.264,
                             rezim="krov", baterija_kwh=5)
    z = pravila.zakljuci({**r, "grad": "Podgorica"})
    assert "Predimenzionisan sistem" in z["aktivirana_pravila"]
    assert "Preporuka: smanjiti sistem" in z["aktivirana_pravila"]  # koristi izvedenu činjenicu
    assert "Upozorenje: sjeverna strana" in z["aktivirana_pravila"]
    assert "Baterija: bez finansijske uštede" in z["aktivirana_pravila"]


def test_api_izracunaj(klijent):
    odg = klijent.post("/api/izracunaj", data=forma(profil="grijanje_struja"))
    assert odg.status_code == 200, odg.json
    p = odg.json
    assert p["rezultat"]["snaga_kwp"] > 0 and p["preporuke"]
    assert p["ulaz"]["grad"] == "Podgorica"
    assert klijent.get("/api/statistika").json[0]["grad"] == "Podgorica"


def test_api_ev(klijent):
    bez = klijent.post("/api/izracunaj", data=forma()).json["rezultat"]
    sa = klijent.post("/api/izracunaj", data=forma(ev="1", ev_km="12000", ev_kwh_100km="20")).json["rezultat"]
    assert sa["ev_kwh_godisnje"] == 2400
    assert sa["potrosnja_godisnja_kwh"] == bez["potrosnja_godisnja_kwh"] + 2400


def test_api_csv(klijent):
    with open(os.path.join(os.path.dirname(__file__), "..", "podaci", "primjer_brojilo.csv"), "rb") as f:
        csv_bajtovi = f.read()
    podaci = forma(lat="42.7731", lon="18.9445")
    podaci.pop("potrosnja")
    podaci["csv_brojilo"] = (io.BytesIO(csv_bajtovi), "brojilo.csv")
    odg = klijent.post("/api/izracunaj", data=podaci, content_type="multipart/form-data")
    assert odg.status_code == 200, odg.json
    assert odg.json["rezultat"]["potrosnja_mjesecno_kwh"][0] == 720
    assert odg.json["ulaz"]["grad"] == "Nikšić"


def test_api_greska_unosa(klijent):
    assert klijent.post("/api/izracunaj", data=forma(lat="44.8", lon="20.4")).status_code == 400  # Beograd
    assert klijent.post("/api/izracunaj", data=forma(povrsi="[]")).status_code == 400
    lose = json.dumps([{**JUG, "nagib": 85}])
    assert klijent.post("/api/izracunaj", data=forma(povrsi=lose)).status_code == 400


def test_api_prognoza(klijent):
    odg = klijent.post("/api/prognoza", json={"lat": 42.09, "lon": 19.1,
                                              "povrsi": [{"azimut": 0, "nagib": 30, "kwp": 3},
                                                         {"azimut": 180, "nagib": 30, "kwp": 2}]})
    assert odg.status_code == 200
    dani = odg.json["dani"]
    assert len(dani) == 3 and dani[1]["proizvodnja_kwh"] < dani[0]["proizvodnja_kwh"]
    assert odg.json["savjeti"]


def test_obrada_eurostat_i_owid():
    r = azuriranje.obradi_eurostat(LAZNI_EUROSTAT)
    assert r["period"] == "2026-S1"
    assert r["cijene"] == {"KWH_LT1000": 0.1662, "KWH1000-2499": 0.1119, "KWH2500-4999": 0.1039,
                           "KWH5000-14999": 0.1103, "KWH_GE15000": 0.114}
    assert azuriranje.obradi_owid(LAZNI_OWID) == {"vrijednost": 0.264, "period": "2025"}


def test_eurostat_dva_perioda():
    # dva polugodišta: pozicija = razred * 2 + vrijeme; noviji period ima prednost
    podaci = {**LAZNI_EUROSTAT, "size": [1, 1, 11, 1, 1, 1, 1, 2],
              "value": {"6": 0.0998, "7": 0.1039},
              "dimension": {"nrg_cons": {"category": {"index": RAZREDI_INDEKS}},
                            "time": {"category": {"index": {"2025-S2": 0, "2026-S1": 1}}}}}
    r = azuriranje.obradi_eurostat(podaci)
    assert r["period"] == "2026-S1" and r["cijene"] == {"KWH2500-4999": 0.1039}


def test_razred_potrosnje():
    assert azuriranje.razred_za_potrosnju(800) == "KWH_LT1000"
    assert azuriranje.razred_za_potrosnju(2500) == "KWH2500-4999"
    assert azuriranje.razred_za_potrosnju(5400) == "KWH5000-14999"
    assert azuriranje.razred_za_potrosnju(20000) == "KWH_GE15000"


def test_popust_samo_mjeseci_do_500():
    # 6 mjeseci po 400 kWh (popust važi), 6 mjeseci po 600 kWh (ne važi)
    potrosnja = [400] * 6 + [600] * 6
    assert obracun.mjeseci_sa_popustom(potrosnja, 0.38) == 6
    po_tarifama = obracun.podijeli_po_tarifama(potrosnja, 0.3)
    nula = {"VT": [0.0] * 12, "NT": [0.0] * 12}
    godina = obracun.obracun_godine(po_tarifama, nula, 0.38)["racun_prije"]
    ocekivano = 6 * obracun.racun_mjeseca(280, 120, 0.38) + 6 * obracun.racun_mjeseca(420, 180, 0.38)
    assert abs(godina - ocekivano) < 1e-9
    assert obracun.racun_mjeseca(420, 180, 0.38) == obracun.racun_mjeseca(420, 180, 0.0)


def test_automatsko_azuriranje(klijent):
    odg = klijent.post("/api/azuriraj").json
    assert odg["rezultat"]["cijena_struje"]["uspjeh"]
    assert odg["cijena_struje"]["cijena"] == 0.1039
    assert odg["cijena_struje"]["period"] == "1. polugodište 2026."
    assert odg["co2_faktor"]["vrijednost"] == 0.264
    assert odg["rezultat"]["scraping"]["cijena"] == 0.0985
    # drugo ažuriranje sa istim podatkom ne pravi duplikat u istoriji
    klijent.post("/api/azuriraj")
    podaci = klijent.get("/api/podaci").json
    assert len(podaci["istorija_cijene"]) == 1
    assert len(podaci["cijene_po_razredima"]) == 5
    # izračun koristi EPCG tarifne stavke, a CO2 faktor iz ažuriranja
    odg = klijent.post("/api/izracunaj", data=forma()).json
    r = odg["rezultat"]
    assert r["pretpostavke"]["tarifa"] == config.TARIFA and r["pretpostavke"]["co2_faktor"] == 0.264
    assert odg["ulaz"]["izvor_cijene"].startswith(config.TARIFA_IZVOR)


def test_izvor_nedostupan(klijent, monkeypatch):
    def pada(*a, **k):
        raise azuriranje.requests.ConnectionError("nema interneta")
    monkeypatch.setattr(azuriranje.requests, "get", pada)
    monkeypatch.setattr(scraper_cijena.requests, "get", pada)
    odg = klijent.post("/api/azuriraj").json
    assert not odg["rezultat"]["cijena_struje"]["uspjeh"]
    assert odg["cijena_struje"]["cijena"] > 0  # aplikacija i dalje radi sa posljednjim podatkom


def test_protekli_dani_racunica(monkeypatch):
    from datetime import date, timedelta
    import calendar
    juce = date.today() - timedelta(days=1)
    prekjuce = date.today() - timedelta(days=2)
    prinos = pvgis.obradi_odgovor(LAZNI_PVGIS)

    def lazno(lat, lon, nagib, azimut, dana):
        sati, zr = [], []
        for d, faktor in ((prekjuce, 1.0), (juce, 0.5)):
            dana_u_mj = calendar.monthrange(d.year, d.month)[1]
            h_dan = prinos["zracenje_mjesecno_kwh_m2"][d.month - 1] / dana_u_mj  # prosječno zračenje tog dana
            for h in range(24):
                sati.append(f"{d.isoformat()}T{h:02d}:00")
                zr.append(h_dan * faktor * 1000 / 24)  # ravnomjerno po satima, W/m²
        sati.append(f"{date.today().isoformat()}T10:00"); zr.append(500)  # današnji (nepotpun) dan se ignoriše
        return {"hourly": {"time": sati, "global_tilted_irradiance": zr}}

    monkeypatch.setattr(prognoza, "_preuzmi_proslost", lazno)
    r = prognoza.protekli_dani(42.44, 19.26, [{"azimut": 0, "nagib": 30, "kwp": 4, "prinos": prinos}])
    assert len(r["dani"]) == 2
    d1, d2 = r["dani"]
    assert abs(d1["stvarno_kwh"] - d1["prosjek_kwh"]) <= 0.1         # prosječan dan = prosjek
    assert abs(d2["stvarno_kwh"] - d2["prosjek_kwh"] / 2) <= 0.1     # pola zračenja = pola proizvodnje
    assert r["juce"]["datum"] == juce.isoformat()


def test_api_protekli(klijent, monkeypatch):
    monkeypatch.setattr(prognoza, "_preuzmi_proslost", lambda *a: {"hourly": {"time": ["2020-01-01T12:00"], "global_tilted_irradiance": [800]}})
    odg = klijent.post("/api/protekli", json={"lat": 42.44, "lon": 19.26, "povrsi": [{"azimut": 0, "nagib": 30, "kwp": 4}]})
    assert odg.status_code == 200 and odg.json["dani"][0]["stvarno_kwh"] > 0
    assert klijent.post("/api/protekli", json={"lat": 50, "lon": 19, "povrsi": []}).status_code == 400


def test_scraping_info_umjesto_greske(klijent, monkeypatch):
    monkeypatch.setattr(scraper_cijena, "scrapuj", lambda: None)
    dnevnik = klijent.post("/api/azuriraj").json["dnevnik"]
    scraping = [d for d in dnevnik if "Scraping" in d["izvor"]][0]
    assert scraping["uspjeh"] == 2 and "Eurostat" in scraping["poruka"]


# ---------------------------------------------------------------- ispravke računice (07.12.2026.)
def test_zamjena_baterije_u_novcanom_toku():
    bez = kalkulator.izracunaj(povrsi_sa_prinosom(JUG), [450] * 12, UDIO_NT, 1100, 0.264)
    sa = kalkulator.izracunaj(povrsi_sa_prinosom(JUG), [450] * 12, UDIO_NT, 1100, 0.264,
                              baterija_kwh=10, cijena_baterije=711)
    # vijek panela 25, baterije 10 (garancija): zamjene u 11. i 21. godini,
    # posljednja baterija iskorišćena 5 od 10 godina -> vraća se pola vrijednosti
    assert config.VIJEK_BATERIJE_GODINA == 10
    assert sa["zamjene_baterije_eur"] == 2 * 7110
    assert sa["ostatak_baterije_eur"] == round(7110 / 2)
    ocekivano = bez["neto_dobit_vijek_eur"] - 7110 - 2 * 7110 + 7110 / 2
    assert abs(sa["neto_dobit_vijek_eur"] - ocekivano) <= 1
    tok = sa["novcani_tok_eur"]
    assert tok[11] - tok[10] < tok[10] - tok[9]  # u 11. godini se plaća nova baterija
    assert tok[21] - tok[20] < tok[20] - tok[19]  # i u 21. godini
    assert bez["zamjene_baterije_eur"] == 0 and bez["ostatak_baterije_eur"] == 0


def test_co2_za_vijek_sa_padom_proizvodnje():
    r = kalkulator.izracunaj(povrsi_sa_prinosom(JUG), [450] * 12, UDIO_NT, 1100, 0.264)
    faktor = sum((1 - 0.005) ** i for i in range(25))  # ~23,56 umjesto 25
    ocekivano = r["proizvodnja_godisnja_kwh"] * 0.264 / 1000 * faktor
    assert abs(r["co2_tona_vijek"] - ocekivano) <= 0.1
    assert r["co2_tona_vijek"] < r["co2_tona_godisnje"] * 25


def test_godina_povrata():
    assert kalkulator.godina_povrata([-100, -50, 0, 50]) == 2.0
    assert kalkulator.godina_povrata([-100, -40, 20]) == 1.7
    # tok prelazi nulu, pa ga zamjena baterije vrati ispod: važi posljednji prelazak
    assert kalkulator.godina_povrata([-100, 10, -20, 30]) == 2.4
    assert kalkulator.godina_povrata([-100, -50]) is None


def test_povrat_bez_baterije_linearno_u_godini():
    # bez baterije tok stalno raste, pa je povrat = godina - 1 + ostatak / ušteda te godine
    r = kalkulator.izracunaj(povrsi_sa_prinosom(JUG), [300] * 12, UDIO_NT, 1100, 0.264)
    tok = r["novcani_tok_eur"]
    g = next(i for i, k in enumerate(tok) if k >= 0)
    assert g - 1 < r["povrat_godina"] <= g


def test_statistika_broji_izracune_bez_povrata(klijent):
    from servisi import baza
    baza.sacuvaj_izracun("Test-grad", {"snaga_kwp": 4, "proizvodnja_godisnja_kwh": 5000, "potrosnja_godisnja_kwh": 5000,
                                       "usteda_godisnja_eur": 500, "povrat_godina": 8.0, "co2_tona_godisnje": 1.3})
    baza.sacuvaj_izracun("Test-grad", {"snaga_kwp": 4, "proizvodnja_godisnja_kwh": 5000, "potrosnja_godisnja_kwh": 5000,
                                       "usteda_godisnja_eur": 50, "povrat_godina": None, "co2_tona_godisnje": 1.3})
    red = [r for r in klijent.get("/api/statistika").json if r["grad"] == "Test-grad"][0]
    assert red["broj_izracuna"] == 2 and red["prosjecan_povrat_god"] == 8.0 and red["bez_povrata"] == 1


def test_csv_broj_sa_tackom_za_hiljade():
    assert aplikacija.procitaj_broj_kwh("1.250") == 1250
    assert aplikacija.procitaj_broj_kwh("1.250,5") == 1250.5
    assert aplikacija.procitaj_broj_kwh("1,250.5") == 1250.5
    assert aplikacija.procitaj_broj_kwh("720") == 720
    assert aplikacija.procitaj_broj_kwh("450,5") == 450.5
    assert aplikacija.procitaj_broj_kwh("450.5") == 450.5
    assert aplikacija.procitaj_broj_kwh("1 250 kWh") == 1250
    assert aplikacija.procitaj_broj_kwh("Januar") is None


def test_api_csv_sa_hiljadama(klijent):
    csv_tekst = "mjesec;kwh\n" + "\n".join(f"M{i};1.250" for i in range(12))
    podaci = forma()
    podaci.pop("potrosnja")
    podaci["csv_brojilo"] = (io.BytesIO(csv_tekst.encode("utf-8")), "brojilo.csv")
    odg = klijent.post("/api/izracunaj", data=podaci, content_type="multipart/form-data")
    assert odg.status_code == 200, odg.json
    assert odg.json["rezultat"]["potrosnja_godisnja_kwh"] == 15000


def test_prognoza_isti_model_kao_protekli_dani():
    prinos = pvgis.obradi_odgovor(LAZNI_PVGIS)  # H(i)_m = 1,2 x E_m -> odnos 1 / 1,2
    dani = prognoza.obradi_odgovor(lazna_prognoza(), 1, prinos)
    zracenje = dani[0]["zracenje_kwh_m2"]
    assert abs(dani[0]["proizvodnja_kwh"] - zracenje / 1.2) <= 0.1
    bez_pvgis = prognoza.obradi_odgovor(lazna_prognoza(), 1)
    assert abs(bez_pvgis[0]["proizvodnja_kwh"] - zracenje * 0.86) <= 0.1


def test_danas_po_crnogorskom_vremenu():
    from datetime import datetime, timedelta, timezone
    ocekivano = (datetime.now(timezone.utc) + timedelta(hours=1)).date().isoformat()
    assert prognoza._danas_na_lokaciji({"utc_offset_seconds": 3600}) == ocekivano


# ---------------------------------------------------------------- rast cijene struje
def eurostat_istorija(cijene):
    """Lažni Eurostat odgovor sa više polugodišta za razred 2.500-4.999 kWh."""
    periodi = {p: i for i, p in enumerate(cijene)}
    n = len(periodi)
    return {"id": ["freq", "siec", "nrg_cons", "unit", "tax", "currency", "geo", "time"],
            "size": [1, 1, 11, 1, 1, 1, 1, n],
            "value": {str(RAZREDI_INDEKS["KWH2500-4999"] * n + i): c for i, c in enumerate(cijene.values()) if c is not None},
            "dimension": {"nrg_cons": {"category": {"index": RAZREDI_INDEKS}},
                          "time": {"category": {"index": periodi}}}}


def test_rast_cijene_iz_eurostat_istorije():
    # stvarne Eurostat vrijednosti za CG: 2011-S1 0,087 i 2026-S1 0,1039; S2 se ne koristi
    podaci = eurostat_istorija({"2010-S1": None, "2011-S1": 0.087, "2011-S2": 0.0852, "2020-S1": 0.0988,
                                "2025-S2": 0.0998, "2026-S1": 0.1039})
    r = azuriranje.obradi_rast_cijene(podaci)
    assert r["vrijednost"] == round((0.1039 / 0.087) ** (1 / 15) - 1, 4) == 0.0119
    assert r["period"] == "2011-S1 – 2026-S1"
    # najnovija cijena iz istog odgovora i dalje radi
    assert azuriranje.obradi_eurostat(podaci)["cijene"]["KWH2500-4999"] == 0.1039


def test_rast_cijene_prekratka_istorija():
    with pytest.raises(ValueError):
        azuriranje.obradi_rast_cijene(eurostat_istorija({"2024-S1": 0.097, "2026-S1": 0.1039}))


def test_kalkulator_rast_cijene():
    args = (povrsi_sa_prinosom(JUG), [450] * 12, UDIO_NT, 1100, 0.264)
    bez = kalkulator.izracunaj(*args)
    sa = kalkulator.izracunaj(*args, rast_cijene=0.0119)
    assert sa["usteda_godisnja_eur"] == bez["usteda_godisnja_eur"]  # prva godina: današnja cijena
    assert sa["novcani_tok_eur"][1] == bez["novcani_tok_eur"][1]
    # u godini g ušteda je (1 + rast)^(g-1) puta veća nego bez rasta
    u_bez = bez["novcani_tok_eur"][25] - bez["novcani_tok_eur"][24]
    u_sa = sa["novcani_tok_eur"][25] - sa["novcani_tok_eur"][24]
    assert abs(u_sa - u_bez * 1.0119 ** 24) <= 1.5
    assert sa["neto_dobit_vijek_eur"] > bez["neto_dobit_vijek_eur"]
    assert sa["povrat_godina"] <= bez["povrat_godina"]
    assert kalkulator.izracunaj(*args, rast_cijene=0.0)["neto_dobit_vijek_eur"] == bez["neto_dobit_vijek_eur"]


def test_api_rast_cijene(klijent):
    r = klijent.post("/api/izracunaj", data=forma()).json
    assert r["rezultat"]["pretpostavke"]["rast_cijene"] > 0 and "Eurostat" in r["ulaz"]["izvor_rasta"]
    r0 = klijent.post("/api/izracunaj", data=forma(rast_cijene="0")).json
    assert r0["rezultat"]["pretpostavke"]["rast_cijene"] == 0 and r0["ulaz"]["izvor_rasta"] == "upisao korisnik"
    r2 = klijent.post("/api/izracunaj", data=forma(rast_cijene="2,5")).json
    assert r2["rezultat"]["pretpostavke"]["rast_cijene"] == 0.025
    assert klijent.post("/api/izracunaj", data=forma(rast_cijene="50")).status_code == 400
    assert "rast_cijene" in klijent.get("/api/podaci").json


def test_api_udio_nize_tarife_prosjek_ako_nije_upisan(klijent):
    podaci = forma()
    podaci.pop("udio_nt")
    odg = klijent.post("/api/izracunaj", data=podaci).json
    assert odg["rezultat"]["udio_nt_potrosnje"] == 0.359  # REGAGEN, prosjek 2019-2021
    assert odg["ulaz"]["izvor_udjela_nt"].startswith("prosjek")
    assert "Udio niže tarife: prosjek" in odg["aktivirana_pravila"]
    upisan = klijent.post("/api/izracunaj", data=forma(udio_nt="47")).json
    assert upisan["rezultat"]["udio_nt_potrosnje"] == 0.47 and upisan["ulaz"]["izvor_udjela_nt"] == "sa računa domaćinstva"
    assert "Udio niže tarife: prosjek" not in upisan["aktivirana_pravila"]
    assert klijent.post("/api/izracunaj", data=forma(udio_nt="120")).status_code == 400
    assert klijent.post("/api/izracunaj", data=forma(brojilo="nepoznato")).status_code == 400


def test_udio_nt_proizvodnje_iz_satnih_podataka():
    # lazni_satni(): proizvodnja 05-19 h UTC; novo brojilo: NT 23-07 h lokalno
    # zimi (UTC+1) 06 h lokalno je NT -> 1 od 15 sati; ljeti (UTC+2) 05 i 06 h UTC = 07 i 08 h -> 0 sati NT
    udio = pvgis.obradi_satne(lazni_satni(), "novo")
    assert abs(udio[0] - (1 / 7 + 6 / 7 * 1 / 15)) < 1e-4    # januar
    assert abs(udio[6] - 1 / 7) < 1e-4                       # jul
    # staro brojilo ljeti: NT 00-08 h lokalno -> 07 h lokalno (05 h UTC) je NT -> 1 od 15 sati
    udio = pvgis.obradi_satne(lazni_satni(), "staro")
    assert abs(udio[6] - (1 / 7 + 6 / 7 * 1 / 15)) < 1e-4


# ---------------------------------------------------------------- tarife po domaćinstvu i podrška
def test_tarifa_sa_racuna_korisnika(klijent):
    pocetno = klijent.post("/api/izracunaj", data=forma()).json
    assert "početne vrijednosti" in pocetno["ulaz"]["izvor_cijene"]
    # drugo domaćinstvo: drugačije cijene sa svog računa -> drugačiji račun i ušteda
    drugo = klijent.post("/api/izracunaj", data=forma(t_aktivna_vt="0.07", t_fiksni="2.5")).json
    t = drugo["rezultat"]["pretpostavke"]["tarifa"]
    assert t["aktivna"]["VT"] == 0.07 and t["fiksni_mjesecno"] == 2.5 and t["aktivna"]["NT"] == 0.026212
    assert "računa korisnika" in drugo["ulaz"]["izvor_cijene"]
    assert drugo["rezultat"]["racun_prije_eur"] > pocetno["rezultat"]["racun_prije_eur"]
    assert klijent.post("/api/izracunaj", data=forma(t_gubici_vt="5")).status_code == 400  # van opsega


def test_cijene_mreze_se_mijenjaju_po_datumu(klijent, monkeypatch):
    assert tarife.vazeca(date(2026, 12, 31)) == (config.TARIFA, config.TARIFA_IZVOR)
    t27, izvor = tarife.vazeca(date(2027, 1, 1))
    assert t27["mrezni_kapacitet"] == {"VT": 0.034534, "NT": 0.017267} and t27["fiksni_mjesecno"] == 1.1633
    assert t27["aktivna"] == config.TARIFA["aktivna"] and "REGAGEN" in izvor and "2027" in izvor
    assert tarife.vazeca(date(2028, 6, 1))[0]["gubici"]["VT"] == 0.015856
    t31, izvor31 = tarife.vazeca(date(2031, 1, 1))  # dok nema nove odluke, važi posljednja, uz napomenu
    assert t31["gubici"]["VT"] == 0.015524 and "2031. još nijesu unesene" in izvor31
    # forma i izračun od 1. januara koriste nove cijene; korisnikov unos i dalje ima prednost
    prije = klijent.post("/api/izracunaj", data=forma()).json["rezultat"]["racun_prije_eur"]
    monkeypatch.setattr(tarife, "danas", lambda: date(2027, 1, 1))
    assert b'value="0.034534"' in klijent.get("/").data
    odg = klijent.post("/api/izracunaj", data=forma()).json
    assert odg["rezultat"]["racun_prije_eur"] < prije and "2027" in odg["ulaz"]["izvor_cijene"]
    odg = klijent.post("/api/izracunaj", data=forma(t_mreza_vt="0.04")).json
    assert odg["rezultat"]["pretpostavke"]["tarifa"]["mrezni_kapacitet"]["VT"] == 0.04


def test_pvgis_nedostupan_koristi_stari_kes(klijent, monkeypatch):
    prije = klijent.post("/api/izracunaj", data=forma()).json["rezultat"]["proizvodnja_godisnja_kwh"]
    with aplikacija.baza.konekcija() as con:
        con.execute("UPDATE pvgis_kes SET datum = '2020-01-01T00:00:00'")  # keš stariji od 90 dana

    def nema_mreze(*a, **kw):
        raise pvgis.requests.RequestException("nema mreže")
    monkeypatch.setattr(pvgis.requests, "get", nema_mreze)
    odg = klijent.post("/api/izracunaj", data=forma())
    assert odg.status_code == 200 and odg.json["rezultat"]["proizvodnja_godisnja_kwh"] == prije
    assert klijent.post("/api/izracunaj", data=forma(lat="42.77", lon="18.95")).status_code == 503  # nova lokacija
    assert odg.headers["X-Content-Type-Options"] == "nosniff"


def test_jednotarifno_mjerenje(klijent):
    # bez upisanih cijena: greška (za jednotarifno nema provjerenih početnih cijena)
    podaci = forma(mjerenje="jednotarifno", t_aktivna_vt="", t_mreza_vt="", t_gubici_vt="", t_fiksni="", t_oie2="")
    podaci.pop("udio_nt")
    odg = klijent.post("/api/izracunaj", data=podaci)
    assert odg.status_code == 400 and "jednotarifno" in odg.json["greska"]
    podaci.update(t_aktivna_vt="0.06", t_mreza_vt="0.04", t_gubici_vt="0.015", t_fiksni="1.38", t_oie2="0.00473")
    r = klijent.post("/api/izracunaj", data=podaci).json["rezultat"]
    assert r["udio_nt_potrosnje"] == 0 and r["proizvodnja_nt_procenat"] == 0 and r["visak_nt_kwh"] == 0
    # račun prije: 450 kWh mjesečno po jednotarifnim cijenama, 12 mjeseci
    mjesec = (450 * (0.06 + 0.04 + 0.015) + 1.38 + 150 * 0.00473) * 1.21
    assert abs(r["racun_prije_eur"] - 12 * mjesec) <= 1


def test_prijava_podrsci(klijent, monkeypatch):
    poslato = []
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://primjer.test/discord")
    monkeypatch.setenv("LOKI_URL", "https://primjer.test/loki")
    monkeypatch.setenv("PODRSKA_TOKEN", "tajna")

    class Odg:
        status_code = 204
        text = ""

    monkeypatch.setattr(dogadjaji.requests, "post", lambda url, json, timeout, **kw: poslato.append((url, json)) or Odg())
    monkeypatch.setattr(dogadjaji.threading, "Thread",
                        lambda target, args, daemon: type("T", (), {"start": lambda s: target(*args)})())
    podrska._posljednje.clear()
    odg = klijent.post("/api/podrska", json={"vrsta": "greska", "opis": "Izračun ne radi za Ulcinj",
                                             "kontakt": "test@primjer.com", "saglasnost_detalji": True,
                                             "detalji": {"stranica": "/"}})
    assert odg.status_code == 200 and "Prijava #" in odg.json["poruka"]
    discord = [j for u, j in poslato if "discord" in u][0]
    assert "Ulcinj" in discord["embeds"][0]["description"] and discord["allowed_mentions"] == {"parse": []}
    assert "test@primjer.com" not in json.dumps(poslato)  # email ostaje samo u bazi
    loki = [j for u, j in poslato if u.endswith("/loki/api/v1/push")][0]
    assert loki["streams"][0]["stream"] == {"app": "solarni-kalkulator", "vrsta": "prijava", "nivo": "greska"}
    assert "Ulcinj" in loki["streams"][0]["values"][0][1]
    prijave = klijent.get("/api/podrska/prijave?token=tajna").json
    assert prijave[0]["opis"] == "Izračun ne radi za Ulcinj" and prijave[0]["kontakt"] == "test@primjer.com"
    assert klijent.get("/api/podrska/prijave?token=pogresno").status_code == 404
    # bez saglasnosti se tehnički detalji ne čuvaju
    klijent.post("/api/podrska", json={"opis": "Pitanje o popustu", "detalji": {"x": 1}})
    assert klijent.get("/api/podrska/prijave?token=tajna").json[0]["detalji"] is None
    # neispravan unos i ograničenje broja prijava
    assert klijent.post("/api/podrska", json={"opis": "ab"}).status_code == 400
    assert klijent.post("/api/podrska", json={"opis": "Opis problema", "kontakt": "nije-email"}).status_code == 400
    for _ in range(5):
        klijent.post("/api/podrska", json={"opis": "Još jedna prijava"})
    assert klijent.post("/api/podrska", json={"opis": "Previše prijava"}).status_code == 400


def test_neocekivana_greska_vraca_poruku(klijent, monkeypatch):
    def pada(*a, **k):
        raise RuntimeError("test")
    monkeypatch.setattr(kalkulator, "izracunaj", pada)
    aplikacija.app.config["PROPAGATE_EXCEPTIONS"] = False
    odg = klijent.post("/api/izracunaj", data=forma())
    assert odg.status_code == 500 and odg.json["prijava"] and "podršci" in odg.json["greska"]


def test_github_issues(klijent, monkeypatch):
    pozivi = []

    class Odg:
        status_code = 201
        text = ""

        def __init__(self, broj):
            self._broj = broj

        def json(self):
            return {"number": self._broj}

    def lazni_request(metod, url, json, timeout, headers):
        pozivi.append((metod, url, json, headers))
        return Odg(40 + len(pozivi))

    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    monkeypatch.setenv("GITHUB_REPO", "vlasnik/repo")
    monkeypatch.setattr(github_issues.requests, "request", lazni_request)
    monkeypatch.setattr(dogadjaji.threading, "Thread",
                        lambda target, args, daemon: type("T", (), {"start": lambda s: target(*args)})())
    podrska._posljednje.clear()
    # prijava korisnika -> novi Issue, bez emaila
    klijent.post("/api/podrska", json={"vrsta": "greska", "opis": "Karta se ne učitava", "kontakt": "a@b.com"})
    metod, url, tijelo, zaglavlja = pozivi[-1]
    assert metod == "POST" and url == "https://api.github.com/repos/vlasnik/repo/issues"
    assert "Karta se ne učitava" in tijelo["title"] + tijelo["body"] and "a@b.com" not in str(tijelo)
    assert "prijava-korisnika" in tijelo["labels"] and zaglavlja["Authorization"] == "Bearer test-token"
    # ista greška servera dva puta -> samo jedan Issue (drugi put se samo broji)
    prije = len(pozivi)
    for _ in range(2):
        dogadjaji.zapisi("greska_servera", "RuntimeError: test duplikata", nivo="greska")
    novi = [p for p in pozivi[prije:] if p[1].endswith("/issues")]
    assert len(novi) == 1 and "greska-servera" in novi[0][2]["labels"]
    # bez tokena se ništa ne šalje
    monkeypatch.setenv("GITHUB_TOKEN", "")
    prije = len(pozivi)
    dogadjaji.zapisi("greska_servera", "RuntimeError: druga greška", nivo="greska")
    assert len(pozivi) == prije


def test_granica_crne_gore(klijent):
    from servisi import granica
    u_cg = {"Podgorica": (42.4411, 19.2636), "Stari grad Budva": (42.2780, 18.8400), "Herceg Novi": (42.4531, 18.5375),
            "Ulcinj": (41.9050, 19.2900), "Pljevlja": (43.3567, 19.3584), "Rožaje": (42.8333, 20.1667)}
    van = {"Dubrovnik": (42.6507, 18.0944), "Molunat (HR)": (42.4520, 18.4290), "Trebinje": (42.7114, 18.3439),
           "Novi Pazar": (43.1367, 20.5144), "Skadar": (42.0683, 19.5126), "more 8 km od Budve": (42.2000, 18.8000)}
    for ime, (lat, lon) in u_cg.items():
        assert granica.u_crnoj_gori(lat, lon), ime
    for ime, (lat, lon) in van.items():
        assert not granica.u_crnoj_gori(lat, lon), ime
    assert klijent.get("/api/lokacija?lat=42.4520&lon=18.4290").json["u_crnoj_gori"] is False
    assert klijent.get("/api/lokacija?lat=42.4531&lon=18.5375").json == {"u_crnoj_gori": True, "opstina": "Herceg Novi"}
    assert klijent.post("/api/izracunaj", data=forma(lat="42.6507", lon="18.0944")).status_code == 400


def test_adresa_klijenta_iza_cloudflare(monkeypatch):
    with aplikacija.app.test_request_context("/", environ_base={"REMOTE_ADDR": "127.0.0.1"},
                                             headers={"CF-Connecting-IP": "1.2.3.4"}):
        monkeypatch.setenv("IZA_CLOUDFLARE", "")
        assert aplikacija.adresa_klijenta() == "127.0.0.1"   # bez podešavanja zaglavlje se ignoriše
        monkeypatch.setenv("IZA_CLOUDFLARE", "1")
        assert aplikacija.adresa_klijenta() == "1.2.3.4"
    # zahtjevu spolja (ne od lokalnog cloudflared-a) zaglavlje se ne vjeruje, da se ne može lažirati
    with aplikacija.app.test_request_context("/", environ_base={"REMOTE_ADDR": "9.9.9.9"},
                                             headers={"CF-Connecting-IP": "1.2.3.4"}):
        assert aplikacija.adresa_klijenta() == "9.9.9.9"


def test_rucno_azuriranje_ograniceno(monkeypatch):
    monkeypatch.setenv("AZURIRAJ_RAZMAK_SEKUNDI", "600")
    monkeypatch.setattr(azuriranje, "_rucno_posljednje", 0.0)
    pozivi = []
    monkeypatch.setattr(azuriranje, "azuriraj_sve", lambda: pozivi.append(1) or {"ok": True})
    klijent = aplikacija.app.test_client()
    prvi = klijent.post("/api/azuriraj")
    assert prvi.status_code == 200 and prvi.json["rezultat"] == {"ok": True}
    drugi = klijent.post("/api/azuriraj")
    assert drugi.status_code == 429
    assert "min" in drugi.json["greska"] and 0 < drugi.json["preostalo_sekundi"] <= 600
    assert "cijena_struje" in drugi.json  # pregled podataka i dalje stiže
    assert len(pozivi) == 1


def test_token_prijava_poredjenje(monkeypatch):
    monkeypatch.setenv("PODRSKA_TOKEN", "tajna")
    assert podrska.lista("tajna") is not None
    for los in ("", "tajn", "tajna2", None, 123, "čćž"):
        assert podrska.lista(los) is None