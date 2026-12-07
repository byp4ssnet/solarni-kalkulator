"""
Podešavanja i REZERVNE vrijednosti kalkulatora.

Cijena struje i emisioni faktor CO2 se AUTOMATSKI preuzimaju iz zvaničnih izvora
(servisi/azuriranje.py) pri pokretanju i svaka 24 sata. Vrijednosti ispod se koriste
samo ako izvor nije dostupan i u bazi još nema nijednog preuzetog podatka.
"""

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Verzija aplikacije. Izdanje na GitHub-u se pravi oznakom "v" + VERZIJA (npr. v1.0.0);
# automatsko izdanje (.github/workflows/izdanje.yml) odbija oznaku koja se ne slaže sa ovim brojem.
VERZIJA = "1.0.0"


def _ucitaj_env(putanja):
    """Tajne (Discord webhook, Loki token) stoje u fajlu .env, koji NIJE na GitHub-u (.gitignore).
    Format: NAZIV=vrijednost po liniji. Promjenljive već postavljene u sistemu imaju prednost."""
    if not os.path.exists(putanja):
        return
    with open(putanja, encoding="utf-8") as f:
        for red in f:
            red = red.strip()
            if red and not red.startswith("#") and "=" in red:
                naziv, vrijednost = red.split("=", 1)
                os.environ.setdefault(naziv.strip(), vrijednost.strip().strip('"').strip("'"))


_ucitaj_env(os.path.join(BASE_DIR, ".env"))
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "podaci", "baza.sqlite3"))

# --- Spoljni API-ji (oba su besplatna i ne traže API ključ) ---
PVGIS_URL = "https://re.jrc.ec.europa.eu/api/v5_3/PVcalc"
PVGIS_URL_REZERVA = "https://re.jrc.ec.europa.eu/api/v5_2/PVcalc"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
HTTP_TIMEOUT = 20  # sekunde

# --- Automatsko ažuriranje podataka ---
# Eurostat API (zvanična statistika EU, besplatno, bez ključa): cijene struje za
# domaćinstva, dataset nrg_pc_204, objavljuje se dva puta godišnje.
EUROSTAT_URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/nrg_pc_204"
EUROSTAT_PARAMETRI = {
    "format": "JSON", "lang": "EN", "geo": "ME",      # ME = Crna Gora
    "tax": "I_TAX", "currency": "EUR", "unit": "KWH",
    # bez "lastTimePeriod": dolazi cijela istorija (CG od 2011), pa se iz istog odgovora uzima
    # najnovija cijena i računa prosječan godišnji rast cijene
}
# Razred za koji se računa rast cijene (tipično domaćinstvo, kao "cijena_struje")
RAZRED_ZA_RAST = "KWH2500-4999"
MIN_GODINA_ZA_RAST = 5  # kraći niz ne daje pouzdan trend

# --- Rast cijene struje (rezervna; prava se automatski računa iz Eurostat istorije) ---
# Eurostat nrg_pc_204, CG, 2.500-4.999 kWh, sa porezima: 2011-S1 0,0870 -> 2026-S1 0,1039 €/kWh,
# tj. (0,1039 / 0,0870)^(1/15) - 1 = 1,19 % godišnje (prosječan složeni rast, isto polugodište).
RAST_CIJENE_GODISNJE = 0.0119
# Our World in Data (podaci Ember / Energy Institute): intenzitet CO2 proizvodnje struje
OWID_CO2_URL = ("https://ourworldindata.org/grapher/carbon-intensity-electricity.csv"
                "?v=1&csvType=full&useColumnShortNames=true")
OWID_KOD_ZEMLJE = "MNE"
# Eurostat razredi godišnje potrošnje domaćinstava (cijena po kWh se razlikuje po razredu)
RAZREDI_POTROSNJE = [  # (kod, od kWh, do kWh)
    ("KWH_LT1000", 0, 1000),
    ("KWH1000-2499", 1000, 2500),
    ("KWH2500-4999", 2500, 5000),
    ("KWH5000-14999", 5000, 15000),
    ("KWH_GE15000", 15000, float("inf")),
]
AUTO_AZURIRANJE = os.environ.get("AUTO_AZURIRANJE", "1") == "1"
INTERVAL_AZURIRANJA_SATI = 24
PVGIS_KES_DANA = 90  # PVGIS odgovori se osvježavaju svaka 3 mjeseca

# --- Cijena struje po Eurostatu (prikaz i rast cijene; RAČUNICA koristi EPCG tarifne stavke ispod) ---
# Eurostat, 1. polugodište 2026: domaćinstva u Crnoj Gori 0,1039 €/kWh (sa svim porezima,
# potrošnja 2.500-4.999 kWh godišnje). Rezerva ako Eurostat nije dostupan.
CIJENA_STRUJE_EUR_KWH = 0.1039

# --- EPCG tarifne stavke za domaćinstva (0,4 kV, dvotarifno mjerenje, tarifni model OSNOVNI) ---
# Izvor: EPCG račun za 10/2026 (zvanični obračun snabdjevača; cijene su iste za sva domaćinstva u ovoj
# kategoriji). Iznosi su BEZ PDV-a, u €/kWh, osim fiksnog dijela (€ mjesečno).
# Cijene gubitaka u mreži (VT 1,9130 i NT 0,9565 €c/kWh) iste su kao u odluci REGAGEN-a za CEDIS.
TARIFA = {
    "aktivna": {"VT": 0.052424, "NT": 0.026212},             # Aktivna energija - EPCG
    "mrezni_kapacitet": {"VT": 0.039178, "NT": 0.019589},    # Angažovanje mrežnog kapaciteta - CEDIS i CGES
    "gubici": {"VT": 0.019130, "NT": 0.009565},              # Gubici u mreži - CEDIS i CGES
    "fiksni_mjesecno": 1.3832,                               # Fiksni dio mrežnog kapaciteta, € po mjesecu
    "oie_prag_kwh": 300,                                     # OIE1 do 300 kWh, OIE2 preko 300 kWh mjesečno
    "oie1": 0.0,                                             # Naknada za podsticanje OIE1 - COTEE
    "oie2": 0.004730,                                        # Naknada za podsticanje OIE2 - COTEE
    "pdv": 0.21,                                             # PDV 21%
}
TARIFA_IZVOR = "EPCG račun za 10/2026, 0,4 kV domaćinstva, dvotarifno, model OSNOVNI"

# Sati niže tarife (EPCG račun, poleđina): novo brojilo 23-07 h svim danima; staro brojilo 23-07 h
# zimi i 00-08 h ljeti; NEDJELJOM se niža tarifa primjenjuje tokom cijelog dana (oba brojila).
BROJILA = {"novo": "novo brojilo (niža tarifa 23-07 h)", "staro": "staro brojilo (ljeti niža tarifa 00-08 h)"}
# Podrazumijevani udio potrošnje u nižoj tarifi = prosjek svih kupaca u Crnoj Gori na 0,4 kV sa dvotarifnim
# mjerenjem, bez mjerenja snage (domaćinstva i mali kupci). Izvor: REGAGEN, Odluka o utvrđivanju regulatorno
# dozvoljenog prihoda i cijena za korišćenje distributivnog sistema za 2024. i 2025. (28.11.2023.), str. 80,
# Tabela 11 (isporučena energija, MWh): NT 606.400 / 560.089 / 605.697 i VT 1.053.734 / 1.009.032 / 1.103.843
# za 2019. / 2020. / 2021. -> NT ukupno 35,88%. Svako domaćinstvo ima svoj udio (piše na računu).
UDIO_NT_PROSJEK_CG = 0.359
# Satni PVGIS podaci za udio proizvodnje u nižoj tarifi (posljednje godine dostupne u PVGIS-SARAH3)
PVGIS_SATNI_URL = "https://re.jrc.ec.europa.eu/api/v5_3/seriescalc"
PVGIS_SATNI_GODINE = (2021, 2023)

# --- Obračun kupca-proizvođača do 16 kW ---
# Zakon o korišćenju energije iz obnovljivih izvora ("Sl. list CG" 82/24):
#   čl. 66: do 16 kW šema NETO MJERENJA; obračun "posebno po tarifnim elementima koji se odnose na doba
#           dana preuzimanja i isporuke" -> viša i niža tarifa se prebijaju odvojeno;
#   čl. 68: osnovica mjesečnog obračuna je neto razlika preuzete i isporučene energije (uz energetski
#           depozit); kad je isporučeno više, razlika se prenosi u naredni mjesec, a "snabdjevač vrši obračun
#           kao da nema potrošnje"; konačni obračun 1. aprila za prethodnih 12 mjeseci; višak se plaća "po
#           cijeni energije iz ugovora, bez obračuna mrežnih i drugih naknada, u okviru tarife po kojoj je
#           energija proizvedena", u roku od 30 dana; naknada za OIE se računa na neto osnovicu.
GRANICA_GODISNJEG_OBRACUNA_KW = 16

# --- Popusti EPCG na aktivnu energiju ---
# 38% za članove "Zlatnog tima" i 21,5% za ostala domaćinstva bez dugovanja, samo za mjesece sa
# potrošnjom do 500 kWh, samo na stavku aktivne energije. Izvori: REGAGEN, Izvještaj o stanju energetskog
# sektora za 2025. (jul 2026.), str. 131; EPCG račun za 10/2026 (obračunat popust 21,5%, uslov 500 kWh).
POPUSTI = {"bez": 0.0, "redovan": 0.215, "zlatni_tim": 0.38}
POPUST_MAX_KWH_MJESECNO = 500

# --- Fotonaponski sistem ---
# Panel: 430 Wp, 108 polućelija (6 x 18), dimenzije 1722 x 1134 x 30 mm - standardne dimenzije
# ove klase modula (npr. Suntech STP430S-C54, IBC MonoSol 430, Solar Fabrik Mono S4). Snaga podesiva u formi.
PANEL_WP = 430
PANEL_DUZINA_M = 1.722
PANEL_SIRINA_M = 1.134
IVICA_KROVA_M = 0.3            # slobodan pojas uz ivice krova (održavanje, vjetar)
# Cijena sistema: ZA OVO NE POSTOJI DRŽAVNI PODATAK. Vrijednost je samo početna u formi; za tačan
# rezultat korisnik upisuje cijenu iz pisane ponude instalatera (polje "Cijena sistema").
CIJENA_SISTEMA_EUR_KWP = 1100
GUBICI_SISTEMA_PROCENAT = 14   # standardna PVGIS vrijednost (kablovi, invertor, prljavština)
# NREL (Jordan & Kurtz, Progress in Photovoltaics 2013): medijana ~2000 izmjerenih stopa degradacije = 0,5%/god.
DEGRADACIJA_GODISNJE = 0.005
VIJEK_TRAJANJA_GODINA = 25
# Prognoza: proizvodnja = kWp x zračenje na kosoj površini x PVGIS odnos E_m / H(i)_m za taj mjesec
# (servisi/prognoza.py). Ova vrijednost je REZERVA samo kad PVGIS nije dostupan: ne uključuje
# gubitke zbog temperature panela, pa je tada prognoza gornja procjena.
PERFORMANCE_RATIO = 1 - GUBICI_SISTEMA_PROCENAT / 100

# --- Baterija ---
# ZA CIJENU I VIJEK BATERIJE NE POSTOJI DRŽAVNI PODATAK. Vrijednosti su samo početne u formi;
# korisnik upisuje cijenu iz ponude i trajanje garancije proizvođača (polja u formi).
CIJENA_BATERIJE_EUR_KWH = 711
VIJEK_BATERIJE_GODINA = 10

# --- Električni automobil ---
# Weiss, Winbush, Newman, Helmers: "Energy Consumption of Electric Vehicles in Europe",
# Sustainability 2024, 16(17), 7529: stvarna potrošnja 21 ± 4 kWh/100 km (certifikovana 19 ± 4).
EV_KWH_PO_100KM = 21

# --- Ekologija (rezervna; prava se automatski preuzima sa OWID/Ember) ---
CO2_KG_PO_KWH = 0.264

# --- Scraper cijena ---
# Stranice koje scraper pokušava da pročita (redom). Možete dodati/izmijeniti URL.
IZVORI_CIJENA = [
    "https://www.epcg.com/",
    "https://regagen.co.me/",
]
SCRAPER_MIN_CIJENA = 0.03  # sve van ovog opsega se odbacuje kao nevažeće
SCRAPER_MAX_CIJENA = 0.40
