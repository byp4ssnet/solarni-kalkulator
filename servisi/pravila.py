"""
Ekspertni sistem: pravila rezonovanja AKO-ONDA nad bazom činjenica.

Koristi se ULANČAVANJE UNAPRIJED (forward chaining): krećemo od poznatih činjenica
(rezultati računice + unos korisnika), primjenjujemo pravila čiji su uslovi ispunjeni,
pravila dodaju NOVE činjenice (npr. "isplativost = visoka"), i postupak se ponavlja
dok se više nijedno novo pravilo ne može aktivirati.

Svako pravilo ima:
  - naziv      : kratko ime (prikazuje se u objašnjenju zaključka)
  - uslov      : funkcija koja nad činjenicama vraća True/False
  - zakljucak  : nove činjenice koje pravilo dodaje (rječnik)
  - poruka     : preporuka korisniku (ili None ako pravilo samo izvodi činjenicu)
  - nivo       : "uspjeh" | "info" | "upozorenje"
"""

import config


def f(x):
    """Broj sa decimalnim zarezom (crnogorski format)."""
    return str(x).replace(".", ",")


class Pravilo:
    def __init__(self, naziv, uslov, zakljucak=None, poruka=None, nivo="info"):
        self.naziv = naziv
        self.uslov = uslov
        self.zakljucak = zakljucak or {}
        self.poruka = poruka
        self.nivo = nivo


def _zima_ljeto_odnos(c):
    p = c["potrosnja_mjesecno_kwh"]
    zima = p[11] + p[0] + p[1]
    ljeto = p[5] + p[6] + p[7]
    return zima / ljeto if ljeto else 1


def _aktivne(c):
    return [p for p in c["povrsi"] if p["broj_panela"] > 0]


def _cijena_aktivne(c):
    a = c["pretpostavke"]["tarifa"]["aktivna"]
    if c["udio_nt_potrosnje"] == 0 and c["proizvodnja_nt_procenat"] == 0:  # jednotarifno mjerenje
        return f(a["VT"])
    return f"viša tarifa {f(a['VT'])}, niža {f(a['NT'])}"


def _uz_bateriju(c):
    """Dopuna preporuke kad korisnik ima bateriju, da se ne kosi sa karticom 'Povrat' (koja uključuje bateriju)."""
    if c["povrat_godina"] is None:
        return (f" Sa baterijom se ukupna investicija ne vraća za {config.VIJEK_TRAJANJA_GODINA} godina "
                f"(neto rezultat {f(c['neto_dobit_vijek_eur'])} €).")
    return f" Sa baterijom je povrat {f(c['povrat_godina'])} godina."


def _glavna(c):
    a = _aktivne(c)
    return max(a, key=lambda p: p["broj_panela"]) if a else None


PRAVILA = [
    # ---------- 1. nivo: izvođenje činjenica iz podataka ----------
    Pravilo("Visoka isplativost",
            lambda c: c["povrat_bez_baterije_godina"] is not None and c["povrat_bez_baterije_godina"] <= 8,
            {"isplativost": "visoka"}),
    Pravilo("Srednja isplativost",
            lambda c: c["povrat_bez_baterije_godina"] is not None and 8 < c["povrat_bez_baterije_godina"] <= 12,
            {"isplativost": "srednja"}),
    Pravilo("Niska isplativost",
            lambda c: c["povrat_bez_baterije_godina"] is None or c["povrat_bez_baterije_godina"] > 12,
            {"isplativost": "niska"}),
    Pravilo("Predimenzionisan sistem",
            lambda c: c["pokrivenost_procenat"] > 110,
            {"dimenzija": "prevelika"}),
    Pravilo("Premali sistem",
            lambda c: c["pokrivenost_procenat"] < 50,
            {"dimenzija": "premala"}),
    Pravilo("Dobar položaj krova",
            lambda c: _glavna(c) is not None and abs(_glavna(c)["azimut"]) <= 45 and 20 <= _glavna(c)["nagib"] <= 40,
            {"polozaj": "dobar"}),
    Pravilo("Paneli na sjevernoj strani",
            lambda c: any(abs(p["azimut"]) > 135 for p in _aktivne(c)),
            {"polozaj": "sjever"}),
    Pravilo("Grijanje na struju",
            lambda c: _zima_ljeto_odnos(c) > 1.8,
            {"sezonska_potrosnja": "zimska"}),
    Pravilo("Ima bateriju",
            lambda c: c["baterija_kwh"] > 0,
            {"baterija": True}),

    # ---------- 2. nivo: preporuke (koriste izvedene činjenice) ----------
    Pravilo("Preporuka: isplativo",
            lambda c: c.get("isplativost") == "visoka" and c.get("polozaj") != "sjever",
            poruka=lambda c: f"Paneli se isplate za oko {f(c['povrat_bez_baterije_godina'])} godina, a vijek im je "
                             f"{config.VIJEK_TRAJANJA_GODINA} godina."
                             + (_uz_bateriju(c) if c.get("baterija") else " Sistem se isplati."),
            nivo="uspjeh"),
    Pravilo("Preporuka: umjereno isplativo",
            lambda c: c.get("isplativost") == "srednja",
            poruka=lambda c: f"Povrat panela od {f(c['povrat_bez_baterije_godina'])} godina je prihvatljiv. EPCG Solar "
                             "gradnja nudi i otplatu elektrane u mjesečnim ratama (epcg-sg.com)."
                             + (_uz_bateriju(c) if c.get("baterija") else ""),
            nivo="info"),
    Pravilo("Preporuka: neisplativo",
            lambda c: c.get("isplativost") == "niska",
            poruka=lambda c: "Uz ove pretpostavke paneli se teško isplaćuju. Probajte drugu površinu krova ili manji sistem.",
            nivo="upozorenje"),
    Pravilo("Preporuka: smanjiti sistem",
            lambda c: c.get("dimenzija") == "prevelika",
            poruka=lambda c: f"Sistem proizvodi {c['pokrivenost_procenat']}% vaše potrošnje. Višak preostao 1. aprila "
                             f"({c['visak_kwh']} kWh) plaća se samo po cijeni aktivne energije ({_cijena_aktivne(c)} €/kWh, "
                             "bez mrežnih naknada; Zakon o OIE, čl. 68). "
                             f"Snaga po mjeri potrošnje je oko {f(c['optimalna_kwp'])} kWp.",
            nivo="info"),
    Pravilo("Višak u višoj tarifi",
            lambda c: c["visak_vt_kwh"] > 0 and c["udio_nt_potrosnje"] > 0 and c.get("dimenzija") != "prevelika",
            poruka=lambda c: f"Iako paneli ne proizvode više od godišnje potrošnje, {c['visak_vt_kwh']} kWh ostaje kao višak "
                             "u višoj tarifi: viša i niža tarifa se obračunavaju odvojeno (Zakon o OIE, čl. 66), pa višak "
                             "iz više tarife ne pokriva potrošnju u nižoj. Taj višak se plaća samo po cijeni aktivne energije.",
            nivo="info"),
    Pravilo("Preporuka: energetska efikasnost",
            lambda c: c.get("dimenzija") == "premala",
            poruka=lambda c: f"Krov pokriva {c['pokrivenost_procenat']}% potrošnje. Smanjenje potrošnje (LED rasvjeta, "
                             "uređaji višeg energetskog razreda, izolacija) najjeftiniji je način da se pokrije veći dio.",
            nivo="info"),
    Pravilo("Upozorenje: sjeverna strana",
            lambda c: c.get("polozaj") == "sjever",
            poruka=lambda c: "Dio panela je na strani krova okrenutoj ka sjeveru, gdje je prinos znatno manji. "
                             "Uporedite prinos po površinama u tabeli ispod i isključite tu površinu ako se ne isplati.",
            nivo="upozorenje"),
    Pravilo("Pohvala: položaj",
            lambda c: c.get("polozaj") == "dobar",
            poruka=lambda c: "Orijentacija i nagib glavne površine krova su povoljni (prema jugu, 20-40°).",
            nivo="uspjeh"),
    Pravilo("Upozorenje: drugačiji obračun",
            lambda c: c["snaga_kwp"] > config.GRANICA_GODISNJEG_OBRACUNA_KW,
            poruka=lambda c: f"Za sisteme od {config.GRANICA_GODISNJEG_OBRACUNA_KW} do 50 kW važi neto obračun (Zakon o "
                             "korišćenju energije iz obnovljivih izvora, čl. 69): višak se ne prenosi kao energija, nego "
                             "kao finansijski depozit po cijeni energije iz ugovora umanjenoj za 5%. Ovaj kalkulator "
                             "računa po pravilima za sisteme do 16 kW (neto mjerenje, čl. 68), pa je rezultat za veći "
                             "sistem samo okviran.",
            nivo="upozorenje"),
    Pravilo("Baterija: bez finansijske uštede",
            lambda c: c.get("baterija"),
            poruka=lambda c: f"Baterija od {f(c['baterija_kwh'])} kWh poskupljuje investiciju za {c['investicija_baterija_eur']} €, "
                             "a ne povećava uštedu: za sisteme do 16 kW višak predat mreži se ionako čuva kao energetski "
                             "depozit (Zakon o OIE, čl. 68). Korist baterije je rezervno napajanje kad nestane struje. "
                             f"Sa garancijom od {c['pretpostavke']['vijek_baterije_godina']} godina baterija traje kraće od "
                             f"panela, pa je u novčani tok uračunata i njena zamjena ({c['zamjene_baterije_eur']} €).",
            nivo="upozorenje"),
    Pravilo("Električni automobil",
            lambda c: c["ev_kwh_godisnje"] > 0,
            poruka=lambda c: f"Punjenje automobila kod kuće troši oko {c['ev_kwh_godisnje']} kWh godišnje "
                             f"(≈ {c['ev_trosak_punjenja_eur']} € po vašoj cijeni struje). Ta potrošnja je uračunata u "
                             "dimenzionisanje sistema.",
            nivo="info"),
    Pravilo("Popust ne važi svaki mjesec",
            lambda c: c["pretpostavke"]["popust"] > 0 and c["mjeseci_sa_popustom"] < 12,
            poruka=lambda c: f"EPCG popust važi samo u mjesecima sa potrošnjom do {config.POPUST_MAX_KWH_MJESECNO} kWh. "
                             f"Kod vas je to {c['mjeseci_sa_popustom']} od 12 mjeseci (prije ugradnje panela); obračun "
                             "računa popust posebno za svaki mjesec.",
            nivo="info"),
        Pravilo("Savjet: zimska potrošnja",
            lambda c: c.get("sezonska_potrosnja") == "zimska",
            poruka=lambda c: "Zimi trošite znatno više struje nego ljeti, a paneli tada najmanje proizvode. Godišnji "
                             "obračun to izravnava, ali toplotna pumpa i izolacija bi dodatno smanjile račune.",
            nivo="info"),
    Pravilo("Udio niže tarife: prosjek",
            lambda c: c.get("udio_nt_prosjek"),
            poruka=lambda c: f"Za udio potrošnje u nižoj tarifi uzet je prosjek za Crnu Goru ({f(round(c['udio_nt_potrosnje'] * 100, 1))}%). "
                             "Vaš udio piše na računu (niža / ukupno); ako je drugačiji, i ušteda je drugačija, jer se "
                             "viša i niža tarifa obračunavaju odvojeno.",
            nivo="info"),
    Pravilo("Ekološki doprinos",
            lambda c: c["co2_tona_godisnje"] > 0,
            poruka=lambda c: f"Sistem godišnje izbjegava oko {f(c['co2_tona_godisnje'])} t CO₂ "
                             f"(za {config.VIJEK_TRAJANJA_GODINA} godina ≈ {f(c['co2_tona_vijek'])} t).",
            nivo="uspjeh"),
]


def zakljuci(cinjenice):
    """Ulančavanje unaprijed. Vraća preporuke i redoslijed aktiviranih pravila."""
    cinjenice = dict(cinjenice)
    aktivirana = []
    promjena = True
    while promjena:
        promjena = False
        for pravilo in PRAVILA:
            if pravilo.naziv in aktivirana:
                continue
            try:
                ispunjen = pravilo.uslov(cinjenice)
            except (KeyError, TypeError, ZeroDivisionError):
                ispunjen = False
            if ispunjen:
                aktivirana.append(pravilo.naziv)
                cinjenice.update(pravilo.zakljucak)
                promjena = True

    preporuke = []
    for pravilo in PRAVILA:
        if pravilo.naziv in aktivirana and pravilo.poruka:
            preporuke.append({"pravilo": pravilo.naziv, "nivo": pravilo.nivo,
                              "poruka": pravilo.poruka(cinjenice)})
    return {"preporuke": preporuke, "aktivirana_pravila": aktivirana}


def savjeti_prognoze(prognoza):
    """Pravila nad prognozom: kad je najbolje uključiti veće potrošače."""
    if not prognoza:
        return []
    najbolji = max(prognoza, key=lambda d: d["proizvodnja_kwh"])
    savjeti = []
    if najbolji["proizvodnja_kwh"] > 0:
        savjeti.append(f"Najsunčaniji dan je {najbolji['dan'].lower()} ({f(najbolji['proizvodnja_kwh'])} kWh). "
                       "Tada uključite veš mašinu, sudomašinu ili bojler, između 11 i 15h.")
    if all((d["oblacnost_procenat"] or 0) > 80 for d in prognoza):
        savjeti.append("Naredni dani su pretežno oblačni, pa očekujte manju proizvodnju i veće preuzimanje iz mreže.")
    return savjeti
