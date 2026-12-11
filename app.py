"""
Solarni kalkulator za Crnu Goru - Flask web aplikacija.

Arhitektura (kao na predavanjima):
  Izvori podataka (PVGIS, Open-Meteo, scraping cijena, unos korisnika / CSV sa brojila)
    -> Platforma (Flask backend + SQLite baza znanja)
    -> Analitika (kalkulator + ekspertni sistem sa pravilima)
    -> Pametno upravljanje (preporuke korisniku, prognoza, statistika)

Pokretanje lokalno:
    py -m pip install -r requirements.txt
    py app.py               -> http://127.0.0.1:5000

Pri pokretanju (i zatim svaka 24 h) aplikacija u pozadini sama preuzima najnovije
podatke: cijenu struje (Eurostat), emisioni faktor CO2 (OWID/Ember) i tarife (scraping).
"""

import csv
import io
import json
import math
import os
import re

from flask import Flask, jsonify, render_template, request, url_for

import config
from podaci.gradovi import GRADOVI
from servisi import azuriranje, baza, dogadjaji, github_issues, granica, kalkulator, podrska, pravila, prognoza, pvgis, tarife

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # CSV sa brojila i prijave su mali; veći zahtjev se odbija
baza.inicijalizuj()
podrska.inicijalizuj()
github_issues.inicijalizuj()
azuriranje.pokreni_u_pozadini()  # automatsko ažuriranje podataka


# Verzija u adresi statičkih fajlova (?v=vrijeme izmjene): Cloudflare i pregledači keširaju .js/.css
# satima, pa bi posjetioci poslije ažuriranja i dalje dobijali staru verziju. Promjena fajla = nova adresa.
def _staticki_url(putanja):
    try:
        v = int(os.path.getmtime(os.path.join(app.static_folder, putanja)))
    except OSError:
        return url_for("static", filename=putanja)
    return url_for("static", filename=putanja, v=v)


@app.after_request
def _bezbjednosna_zaglavlja(odg):
    odg.headers.setdefault("X-Content-Type-Options", "nosniff")
    odg.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    odg.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return odg


@app.context_processor
def _staticki_fajlovi():
    js = os.path.join(app.static_folder, "js")
    moduli = {url_for("static", filename=f"js/{ime}"): _staticki_url(f"js/{ime}")
              for ime in sorted(os.listdir(js)) if ime.endswith(".js")}
    return {"staticki_url": _staticki_url, "js_moduli": moduli}

# Raspodjela godišnje potrošnje po mjesecima (Jan..Dec) za tipične profile domaćinstava
PROFILI_POTROSNJE = {
    "ravnomjerno": [1] * 12,
    "grijanje_struja": [1.6, 1.45, 1.2, 0.9, 0.7, 0.65, 0.75, 0.75, 0.65, 0.85, 1.2, 1.5],
    "klima_ljeto": [0.95, 0.9, 0.85, 0.8, 0.9, 1.2, 1.45, 1.4, 1.05, 0.85, 0.85, 0.95],
}


# Okvir oko Crne Gore: brza prethodna provjera; stvarna provjera je po granici države (servisi/granica.py)
GRANICE_CG = {"lat": (41.80, 43.60), "lon": (18.40, 20.40)}
MAX_POVRSI = 6
PORUKA_VAN_CG = "Izabrana tačka je van Crne Gore. Izaberite lokaciju unutar granice države."


def u_crnoj_gori(lat, lon):
    return (GRANICE_CG["lat"][0] <= lat <= GRANICE_CG["lat"][1]
            and GRANICE_CG["lon"][0] <= lon <= GRANICE_CG["lon"][1]
            and granica.u_crnoj_gori(lat, lon))


class GreskaUnosa(ValueError):
    pass


def najbliza_opstina(lat, lon):
    """Opština čiji je centar najbliži tački (za statistiku po gradovima)."""
    def udaljenost(k):
        g_lat, g_lon = GRADOVI[k]
        return (g_lat - lat) ** 2 + ((g_lon - lon) * math.cos(math.radians(lat))) ** 2
    return min(GRADOVI, key=udaljenost)


def procitaj_lokaciju():
    lat = _broj("lat", minimum=-90, maksimum=90)
    lon = _broj("lon", minimum=-180, maksimum=180)
    if not u_crnoj_gori(lat, lon):
        raise GreskaUnosa(PORUKA_VAN_CG)
    return round(lat, 4), round(lon, 4)


def procitaj_povrsi():
    """Površine krova iz 3D konfiguratora: [{naziv, azimut, nagib, max_panela}, ...]"""
    try:
        povrsi = json.loads(request.form.get("povrsi", "[]"))
    except ValueError:
        raise GreskaUnosa("Neispravni podaci o krovu.")
    if not isinstance(povrsi, list) or not povrsi or len(povrsi) > MAX_POVRSI:
        raise GreskaUnosa("Izaberite bar jednu površinu krova za panele.")
    cisto = []
    for p in povrsi:
        try:
            azimut = float(p["azimut"])
            nagib = float(p["nagib"])
            max_panela = int(p["max_panela"])
        except (KeyError, TypeError, ValueError):
            raise GreskaUnosa("Neispravni podaci o površini krova.")
        if not (-180 <= azimut <= 180 and 0 <= nagib <= 60 and 0 <= max_panela <= 300):
            raise GreskaUnosa("Azimut, nagib ili broj panela su van dozvoljenog opsega.")
        cisto.append({"id": str(p.get("id", ""))[:20], "naziv": str(p.get("naziv", "Krov"))[:40], "azimut": round(azimut),
                      "nagib": round(nagib), "max_panela": max_panela})
    if sum(p["max_panela"] for p in cisto) == 0:
        raise GreskaUnosa("Na izabrane površine krova ne staje nijedan panel. Povećajte dimenzije krova.")
    return cisto


def _broj(naziv, podrazumijevano=None, minimum=None, maksimum=None):
    vrijednost = request.form.get(naziv, "").strip().replace(",", ".")
    if vrijednost == "":
        if podrazumijevano is None:
            raise GreskaUnosa(f"Polje '{naziv}' je obavezno.")
        return podrazumijevano
    try:
        broj = float(vrijednost)
    except ValueError:
        raise GreskaUnosa(f"Polje '{naziv}' mora biti broj.")
    if (minimum is not None and broj < minimum) or (maksimum is not None and broj > maksimum):
        raise GreskaUnosa(f"Polje '{naziv}' mora biti između {minimum} i {maksimum}.")
    return broj


HILJADE_TACKA = re.compile(r"^\d{1,3}(\.\d{3})+(,\d+)?$")   # 1.250 ili 1.250,5 (naš zapis)
HILJADE_ZAREZ = re.compile(r"^\d{1,3}(,\d{3})+(\.\d+)?$")   # 1,250 ili 1,250.5 (engleski zapis)


def procitaj_broj_kwh(tekst):
    """
    Broj iz CSV-a u oba zapisa. Na računima EPCG piše "1.250 kWh" (tačka = hiljade), pa se
    takav zapis čita kao 1250, a ne 1,25. Vraća None ako polje nije broj (zaglavlje, naziv mjeseca).
    """
    s = tekst.strip().replace(" ", "").replace(" ", "").lower().removesuffix("kwh")
    if HILJADE_TACKA.match(s):
        s = s.replace(".", "").replace(",", ".")
    elif HILJADE_ZAREZ.match(s) and "." in s:
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def procitaj_csv_brojila(datoteka):
    """
    Čita CSV sa mjesečnom potrošnjom (npr. izvoz sa pametnog brojila ili sa računa).
    Prihvata: jednu kolonu sa 12 vrijednosti, ili dvije kolone "mjesec;kwh",
    sa ili bez zaglavlja, razdvojeno zarezom, tačka-zarezom ili tabom.
    """
    tekst = datoteka.read().decode("utf-8-sig", errors="replace")
    try:
        dijalekt = csv.Sniffer().sniff(tekst[:1024], delimiters=",;\t")
    except csv.Error:
        dijalekt = csv.excel
    vrijednosti = []
    for red in csv.reader(io.StringIO(tekst), dijalekt):
        if not red:
            continue
        broj_kwh = procitaj_broj_kwh(red[-1])
        if broj_kwh is not None:
            vrijednosti.append(broj_kwh)  # ostalo je zaglavlje ili tekst
    if len(vrijednosti) != 12:
        raise GreskaUnosa(f"CSV mora imati tačno 12 mjesečnih vrijednosti (pronađeno {len(vrijednosti)}).")
    if any(v < 0 for v in vrijednosti):
        raise GreskaUnosa("Potrošnja u CSV-u ne može biti negativna.")
    return vrijednosti


POLJA_TARIFE = [  # (polje u formi, stavka, tarifa)
    ("t_aktivna_vt", "aktivna", "VT"), ("t_aktivna_nt", "aktivna", "NT"),
    ("t_mreza_vt", "mrezni_kapacitet", "VT"), ("t_mreza_nt", "mrezni_kapacitet", "NT"),
    ("t_gubici_vt", "gubici", "VT"), ("t_gubici_nt", "gubici", "NT"),
]


def procitaj_tarifu(mjerenje):
    """
    Stavke računa iz forme. Cijene zavise od kategorije i tarifnog modela domaćinstva, pa ih korisnik
    upisuje sa svog računa. Dvotarifno: prazno polje = početna cijena za današnji dan (servisi/tarife.py).
    Jednotarifno: za to mjerenje nema provjerenih početnih cijena, pa su polja obavezna.
    PDV (21%) i prag OIE (300 kWh) nisu unos.
    """
    pocetna_tarifa, pocetni_izvor = tarife.vazeca()
    t = {"aktivna": {}, "mrezni_kapacitet": {}, "gubici": {},
         "oie_prag_kwh": pocetna_tarifa["oie_prag_kwh"], "oie1": pocetna_tarifa["oie1"], "pdv": pocetna_tarifa["pdv"]}
    promijenjeno = False
    for polje, stavka, tar in POLJA_TARIFE:
        if mjerenje == "jednotarifno" and tar == "NT":
            continue
        if mjerenje == "jednotarifno" and not request.form.get(polje, "").strip():
            raise GreskaUnosa("Za jednotarifno mjerenje upišite cijene sa svog računa (aktivna energija, "
                              "mrežni kapacitet, gubici, fiksni dio, OIE2).")
        t[stavka][tar] = _broj(polje, pocetna_tarifa[stavka][tar], 0, 1)
        promijenjeno |= t[stavka][tar] != pocetna_tarifa[stavka][tar]
    if mjerenje == "jednotarifno":
        for stavka in ("aktivna", "mrezni_kapacitet", "gubici"):
            t[stavka]["NT"] = t[stavka]["VT"]  # nema niže tarife; NT se ne koristi (udio je 0)
        for polje in ("t_fiksni", "t_oie2"):
            if not request.form.get(polje, "").strip():
                raise GreskaUnosa("Za jednotarifno mjerenje upišite fiksni dio i naknadu OIE2 sa svog računa.")
    t["fiksni_mjesecno"] = _broj("t_fiksni", pocetna_tarifa["fiksni_mjesecno"], 0, 100)
    t["oie2"] = _broj("t_oie2", pocetna_tarifa["oie2"], 0, 1)
    promijenjeno |= (t["fiksni_mjesecno"] != pocetna_tarifa["fiksni_mjesecno"] or t["oie2"] != pocetna_tarifa["oie2"])
    if mjerenje == "jednotarifno" or promijenjeno:
        izvor = f"stavke sa računa korisnika ({mjerenje} mjerenje)"
    else:
        izvor = pocetni_izvor + " (početne vrijednosti)"
    return t, izvor


def mjesecna_potrosnja():
    datoteka = request.files.get("csv_brojilo")
    if datoteka and datoteka.filename:
        return procitaj_csv_brojila(datoteka), "CSV sa brojila"
    prosjek = _broj("potrosnja", minimum=10, maksimum=20000)
    profil = PROFILI_POTROSNJE.get(request.form.get("profil"), PROFILI_POTROSNJE["ravnomjerno"])
    tezine = [t / (sum(profil) / 12) for t in profil]
    return [round(prosjek * t, 1) for t in tezine], "prosjek + profil potrošnje"


# ------------------------------------------------------------------ stranice
@app.route("/")
def pocetna():
    tarifa, tarifa_izvor = tarife.vazeca()
    return render_template(
        "index.html",
        gradovi={g: GRADOVI[g] for g in sorted(GRADOVI)},
        cijena=azuriranje.aktuelna_cijena(),
        co2=azuriranje.aktuelni_co2(),
        rast=azuriranje.aktuelni_rast_cijene(),
        javne_prijave=github_issues.ukljuceno(),
        cfg=config,
        tarifa=tarifa,
        tarifa_izvor=tarifa_izvor,
    )


@app.route("/koriscenje")
def koriscenje():
    video = os.path.exists(os.path.join(app.static_folder, "video", "vodic.mp4"))
    return render_template("koriscenje.html", video=video)


# ------------------------------------------------------------------ API
@app.post("/api/izracunaj")
def api_izracunaj():
    try:
        lat, lon = procitaj_lokaciju()
        povrsi = procitaj_povrsi()
        potrosnja, izvor_potrosnje = mjesecna_potrosnja()

        ev_kwh = 0.0
        if request.form.get("ev") == "1":
            km = _broj("ev_km", 10000, 0, 100000)
            kwh_100 = _broj("ev_kwh_100km", config.EV_KWH_PO_100KM, 5, 50)
            ev_kwh = km * kwh_100 / 100
            potrosnja = [m + ev_kwh / 12 for m in potrosnja]

        mjerenje = request.form.get("mjerenje", "dvotarifno")
        if mjerenje not in ("dvotarifno", "jednotarifno"):
            raise GreskaUnosa("Nepoznata vrsta mjerenja.")
        tarifa, izvor_cijene = procitaj_tarifu(mjerenje)
        if mjerenje == "jednotarifno":
            udio_nt, brojilo, izvor_udjela_nt = 0.0, None, "jednotarifno mjerenje"
        else:
            # Udio potrošnje u nižoj tarifi je na računu (kWh "Niža" / ukupno). Ako ga korisnik ne upiše,
            # uzima se prosjek za Crnu Goru (REGAGEN) i to se jasno navodi u rezultatu.
            udio_nt = _broj("udio_nt", round(config.UDIO_NT_PROSJEK_CG * 100, 1), 0, 100) / 100
            izvor_udjela_nt = ("sa računa domaćinstva" if request.form.get("udio_nt", "").strip()
                               else "prosjek za Crnu Goru (REGAGEN), nije podatak ovog domaćinstva")
            brojilo = request.form.get("brojilo", "novo")
            if brojilo not in config.BROJILA:
                raise GreskaUnosa("Nepoznata vrsta brojila.")
        cijena_kwp = _broj("cijena_kwp", config.CIJENA_SISTEMA_EUR_KWP, 100, 5000)
        co2 = _broj("co2_faktor", azuriranje.aktuelni_co2()["vrijednost"], 0, 2)
        panel_wp = int(_broj("panel_wp", config.PANEL_WP, 100, 1000))
        # rast cijene u % godišnje; prazno = prosjek iz Eurostat istorije, 0 = cijena ostaje ista
        rast = azuriranje.aktuelni_rast_cijene()
        rast_cijene = _broj("rast_cijene", round(rast["vrijednost"] * 100, 2), -10, 20) / 100
        izvor_rasta = ("upisao korisnik" if request.form.get("rast_cijene", "").strip()
                       else f"{rast['izvor']}, {rast['period']}")
        popust = config.POPUSTI.get(request.form.get("popust", "bez"), 0.0)
        baterija_kwh = _broj("baterija_kwh", 0, 0, 100) if request.form.get("baterija") == "1" else 0.0
        cijena_baterije = _broj("cijena_baterije", config.CIJENA_BATERIJE_EUR_KWH, 100, 3000)
        vijek_baterije = int(_broj("vijek_baterije", config.VIJEK_BATERIJE_GODINA, 1, 30))
        rezim = request.form.get("rezim", "optimalna")
    except GreskaUnosa as e:
        return jsonify({"greska": str(e)}), 400

    try:
        for p in povrsi:
            p["prinos"] = pvgis.specificni_prinos(lat, lon, p["nagib"], p["azimut"])
            p["udio_nt"] = ([0.0] * 12 if brojilo is None
                            else pvgis.udio_nt_proizvodnje(lat, lon, p["nagib"], p["azimut"], brojilo))
    except pvgis.PvgisGreska as e:
        return jsonify({"greska": str(e)}), 503

    rezultat = kalkulator.izracunaj(
        povrsi, potrosnja, udio_nt, cijena_kwp, co2, rezim=rezim, panel_wp=panel_wp,
        popust=popust, baterija_kwh=baterija_kwh, cijena_baterije=cijena_baterije,
        vijek_baterije=vijek_baterije, ev_kwh_godisnje=ev_kwh, rast_cijene=rast_cijene, tarifa=tarifa)
    rezultat["pretpostavke"]["tarifa_izvor"] = izvor_cijene
    grad = najbliza_opstina(lat, lon)
    zakljucak = pravila.zakljuci({**rezultat, "grad": grad, "udio_nt_prosjek": izvor_udjela_nt.startswith("prosjek")})

    if rezultat["snaga_kwp"] > 0:
        baza.sacuvaj_izracun(grad, rezultat)

    return jsonify({
        "ulaz": {"grad": grad, "lat": lat, "lon": lon, "izvor_potrosnje": izvor_potrosnje,
                 "izvor_cijene": izvor_cijene, "izvor_rasta": izvor_rasta, "mjerenje": mjerenje,
                 "brojilo": config.BROJILA[brojilo] if brojilo else "jednotarifno mjerenje",
                 "izvor_udjela_nt": izvor_udjela_nt},
        "rezultat": rezultat,
        "preporuke": zakljucak["preporuke"],
        "aktivirana_pravila": zakljucak["aktivirana_pravila"],
        "izvor_zracenja": sorted({p["izvor"] for p in rezultat["povrsi"]}),
    })


@app.post("/api/prognoza")
def api_prognoza():
    podaci = request.get_json(silent=True) or {}
    try:
        lat, lon = float(podaci["lat"]), float(podaci["lon"])
        povrsi = [{"azimut": float(p["azimut"]), "nagib": float(p["nagib"]), "kwp": float(p["kwp"])}
                  for p in podaci["povrsi"]][:MAX_POVRSI]
        if not u_crnoj_gori(lat, lon):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return jsonify({"greska": "Neispravni parametri."}), 400
    # PVGIS odnos (sa svim gubicima) za isti model kao kod proteklih dana; podaci su obično već u bazi
    for p in povrsi:
        try:
            p["prinos"] = pvgis.specificni_prinos(lat, lon, round(p["nagib"]), round(p["azimut"]))
        except pvgis.PvgisGreska:
            p["prinos"] = None  # prognoza ipak radi, sa standardnim gubicima sistema
    try:
        dani = prognoza.prognoza_proizvodnje(lat, lon, povrsi)
    except prognoza.PrognozaGreska as e:
        return jsonify({"greska": str(e)}), 503
    return jsonify({"dani": dani, "savjeti": pravila.savjeti_prognoze(dani)})


@app.post("/api/protekli")
def api_protekli():
    """Procijenjena proizvodnja za proteklih 30 dana po stvarnom vremenu, u poređenju sa prosjekom."""
    podaci = request.get_json(silent=True) or {}
    try:
        lat, lon = float(podaci["lat"]), float(podaci["lon"])
        povrsi = [{"azimut": float(p["azimut"]), "nagib": float(p["nagib"]), "kwp": float(p["kwp"])}
                  for p in podaci["povrsi"]][:MAX_POVRSI]
        if not u_crnoj_gori(lat, lon):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return jsonify({"greska": "Neispravni parametri."}), 400
    try:
        for p in povrsi:
            p["prinos"] = pvgis.specificni_prinos(lat, lon, round(p["nagib"]), round(p["azimut"]))
        return jsonify(prognoza.protekli_dani(lat, lon, povrsi))
    except (pvgis.PvgisGreska, prognoza.PrognozaGreska) as e:
        return jsonify({"greska": str(e)}), 503


@app.get("/api/podaci")
def api_podaci():
    """Aktuelne vrijednosti, njihovi izvori, istorija promjena i dnevnik ažuriranja."""
    return jsonify(azuriranje.pregled())


@app.post("/api/azuriraj")
def api_azuriraj():
    """Ručno pokretanje ažuriranja (pored automatskog svaka 24 h), najviše jednom u 10 minuta."""
    rezultat, preostalo = azuriranje.rucno_azuriraj()
    if rezultat is None:
        minuta = max(1, -(-preostalo // 60))
        return jsonify({"greska": f"Podaci su nedavno ažurirani. Ponovo možete za oko {minuta} min.",
                        "preostalo_sekundi": preostalo, **azuriranje.pregled()}), 429
    return jsonify({"rezultat": rezultat, **azuriranje.pregled()})


@app.get("/api/lokacija")
def api_lokacija():
    """Mapa pita server da li je tačka u Crnoj Gori (ista provjera kao pri izračunu) i koja je najbliža opština."""
    try:
        lat, lon = float(request.args["lat"]), float(request.args["lon"])
    except (KeyError, ValueError):
        return jsonify({"greska": "Neispravne koordinate."}), 400
    if not u_crnoj_gori(lat, lon):
        return jsonify({"u_crnoj_gori": False, "poruka": PORUKA_VAN_CG})
    return jsonify({"u_crnoj_gori": True, "opstina": najbliza_opstina(lat, lon)})


@app.get("/api/statistika")
def api_statistika():
    return jsonify(baza.statistika_po_gradovima())


# ------------------------------------------------------------------ podrška i greške
def adresa_klijenta():
    """
    IP adresa posjetioca (za ograničenje broja prijava). Iza Cloudflare Tunnel-a svi zahtjevi dolaze sa
    127.0.0.1, pa se tada (IZA_CLOUDFLARE=1 u .env) uzima zaglavlje CF-Connecting-IP. Zaglavlju se vjeruje
    samo za zahtjeve koji stižu lokalno (od cloudflared-a), da ga niko spolja ne može lažirati.
    """
    adresa = request.remote_addr or "?"
    if os.environ.get("IZA_CLOUDFLARE") == "1" and adresa in ("127.0.0.1", "::1"):
        return request.headers.get("CF-Connecting-IP", adresa)
    return adresa


@app.post("/api/podrska")
def api_podrska():
    try:
        broj = podrska.sacuvaj(request.get_json(silent=True), adresa_klijenta())
    except podrska.GreskaPrijave as e:
        return jsonify({"greska": str(e)}), 400
    return jsonify({"broj": broj, "poruka": f"Prijava #{broj} je primljena. Hvala!"})


@app.get("/api/podrska/prijave")
def api_podrska_prijave():
    prijave = podrska.lista(request.args.get("token", ""))
    if prijave is None:
        return jsonify({"greska": "Nije pronađeno."}), 404
    return jsonify(prijave)


@app.errorhandler(Exception)
def neocekivana_greska(e):
    """Svaka neočekivana greška na serveru vraća razumljivu poruku; stranica tada nudi prijavu podršci."""
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        return jsonify({"greska": e.description, "kod": e.code}), e.code
    app.logger.exception("Neočekivana greška")
    dogadjaji.zapisi("greska_servera", f"{type(e).__name__}: {e}"[:500], nivo="greska",
                     detalji={"putanja": request.path, "metod": request.method})
    return jsonify({"greska": "Došlo je do greške na serveru. Prijavite problem podršci da bismo ga ispravili.",
                    "kod": 500, "prijava": True}), 500


if __name__ == "__main__":
    # Razvojni režim (FLASK_DEBUG=1) samo pri programiranju: njegov debugger dozvoljava izvršavanje koda
    # iz pregledača, pa je u običnom pokretanju isključen.
    # use_reloader=False: da se pozadinsko ažuriranje ne pokrene dva puta.
    print(f"Solarni kalkulator {config.VERZIJA} - otvorite http://127.0.0.1:5000 (zaustavljanje: Ctrl+C)", flush=True)
    app.run(host="127.0.0.1", port=5000, debug=os.environ.get("FLASK_DEBUG") == "1", use_reloader=False)
