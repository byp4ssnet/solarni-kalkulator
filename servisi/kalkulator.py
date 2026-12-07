"""
Glavna računica: proizvodnja, ušteda, novčani tok, povrat investicije i izbjegnuti CO2.

Ušteda se računa tačnim obračunom računa po EPCG tarifnim stavkama i po zakonu o neto
mjerenju (servisi/obracun.py): račun bez panela - račun sa panelima + isplata viška 1. aprila.

Posljedica za bateriju: energija se ionako prebija preko energetskog depozita, pa baterija
NE povećava finansijsku uštedu kod ovog modela obračuna, nego samo investiciju.
Njena korist je rezervno napajanje kad nestane struje. Baterija traje kraće od panela
(garancija proizvođača), pa novčani tok uključuje njenu zamjenu i preostalu vrijednost.
"""

import config
from servisi import obracun

MJESECI = ["Jan", "Feb", "Mar", "Apr", "Maj", "Jun", "Jul", "Avg", "Sep", "Okt", "Nov", "Dec"]


def rasporedi_panele(povrsi, potrosnja_god, panel_wp, rezim):
    """
    Određuje broj panela po površini krova.
      rezim "krov"      -> sve površine popunjene do maksimuma
      rezim "optimalna" -> paneli se stavljaju prvo na površine sa najvećim prinosom,
                           dok godišnja proizvodnja ne dostigne godišnju potrošnju
    """
    kw_po_panelu = panel_wp / 1000
    for p in povrsi:
        p["broj_panela"] = 0
    if rezim == "krov":
        for p in povrsi:
            p["broj_panela"] = p["max_panela"]
        return
    preostalo = potrosnja_god
    for p in sorted(povrsi, key=lambda x: x["prinos"]["godisnje_kwh_po_kwp"], reverse=True):
        kwh_po_panelu = p["prinos"]["godisnje_kwh_po_kwp"] * kw_po_panelu
        if preostalo <= 0 or kwh_po_panelu <= 0:
            continue
        n = min(p["max_panela"], round(preostalo / kwh_po_panelu))
        p["broj_panela"] = n
        preostalo -= n * kwh_po_panelu
    if sum(p["broj_panela"] for p in povrsi) == 0:  # bar jedan panel ako krov dozvoljava
        najbolja = max(povrsi, key=lambda x: x["prinos"]["godisnje_kwh_po_kwp"] if x["max_panela"] else -1)
        if najbolja["max_panela"]:
            najbolja["broj_panela"] = 1


def godina_povrata(kumulativno):
    """
    Povrat = trenutak poslije kojeg kumulativni tok OSTAJE >= 0 (linearno unutar godine).
    kumulativno[0] je početna investicija (negativna), kumulativno[i] stanje na kraju godine i.
    Ovako je povrat tačan i kad zamjena baterije privremeno vrati tok ispod nule.
    """
    if kumulativno[-1] < 0:
        return None
    zadnji_negativan = max((i for i, k in enumerate(kumulativno) if k < 0), default=None)
    if zadnji_negativan is None:
        return 0.0
    a, b = kumulativno[zadnji_negativan], kumulativno[zadnji_negativan + 1]
    return round(zadnji_negativan + (-a) / (b - a), 1)


def izracunaj(povrsi, potrosnja_mjesecno, udio_nt_potrosnje, cijena_kwp, co2_faktor,
              rezim="optimalna", panel_wp=None, popust=0.0, baterija_kwh=0.0,
              cijena_baterije=None, vijek_baterije=None, ev_kwh_godisnje=0.0, rast_cijene=0.0,
              tarifa=None):
    """
    povrsi             - lista površina krova: {naziv, azimut, nagib, max_panela, prinos, udio_nt}
                         prinos  = servisi.pvgis.specificni_prinos za 1 kWp,
                         udio_nt = 12 mjesečnih udjela proizvodnje u nižoj tarifi (servisi.pvgis.udio_nt_proizvodnje)
    potrosnja_mjesecno - 12 mjesečnih vrijednosti u kWh (već uključuje električni automobil)
    udio_nt_potrosnje  - udio potrošnje u nižoj tarifi (sa računa: NT / (VT + NT))
    """
    tarifa = tarifa or config.TARIFA
    panel_wp = panel_wp or config.PANEL_WP
    cijena_baterije = config.CIJENA_BATERIJE_EUR_KWH if cijena_baterije is None else cijena_baterije
    vijek_bat = vijek_baterije or config.VIJEK_BATERIJE_GODINA
    potrosnja_god = sum(potrosnja_mjesecno)
    potrosnja_t = obracun.podijeli_po_tarifama(potrosnja_mjesecno, udio_nt_potrosnje)

    # 1) Broj panela i snaga po površini; proizvodnja podijeljena na višu i nižu tarifu
    rasporedi_panele(povrsi, potrosnja_god, panel_wp, rezim)
    proizvodnja_mjesecno = [0.0] * 12
    proizvodnja_nt = [0.0] * 12
    detalji_povrsi = []
    for p in povrsi:
        kwp = p["broj_panela"] * panel_wp / 1000
        mj = [m * kwp for m in p["prinos"]["mjesecno_kwh_po_kwp"]]
        proizvodnja_mjesecno = [a + b for a, b in zip(proizvodnja_mjesecno, mj)]
        proizvodnja_nt = [a + b * u for a, b, u in zip(proizvodnja_nt, mj, p["udio_nt"])]
        detalji_povrsi.append({
            "id": p.get("id", ""), "naziv": p["naziv"], "azimut": p["azimut"], "nagib": p["nagib"],
            "max_panela": p["max_panela"], "broj_panela": p["broj_panela"], "snaga_kwp": round(kwp, 2),
            "prinos_kwh_po_kwp": p["prinos"]["godisnje_kwh_po_kwp"], "proizvodnja_kwh": round(sum(mj)),
            "izvor": p["prinos"].get("izvor", "PVGIS"),
            "udio_nt_procenat": round(100 * sum(x * u for x, u in zip(mj, p["udio_nt"])) / sum(mj), 1) if sum(mj) else None,
        })
    snaga = sum(d["snaga_kwp"] for d in detalji_povrsi)
    broj_panela = sum(d["broj_panela"] for d in detalji_povrsi)
    max_snaga = sum(p["max_panela"] for p in povrsi) * panel_wp / 1000
    proizvodnja_god = sum(proizvodnja_mjesecno)
    prosjecan_prinos = proizvodnja_god / snaga if snaga else 0
    optimalna_kwp = potrosnja_god / prosjecan_prinos if prosjecan_prinos else 0

    def godina_obracuna(faktor_proizvodnje):
        proizvodnja_t = {"NT": [x * faktor_proizvodnje for x in proizvodnja_nt],
                         "VT": [(a - b) * faktor_proizvodnje for a, b in zip(proizvodnja_mjesecno, proizvodnja_nt)]}
        return obracun.obracun_godine(potrosnja_t, proizvodnja_t, popust, tarifa)

    # 2) Računi i ušteda u prvoj godini (tačan obračun po EPCG stavkama i neto mjerenju)
    prva = godina_obracuna(1.0)
    usteda_god = prva["usteda"]
    visak = sum(prva["visak_kwh"].values())
    racun_prije = prva["racun_prije"]
    racun_poslije = prva["racun_poslije"] - prva["isplata_viska"]
    cijena_ef = racun_prije / potrosnja_god if potrosnja_god else 0.0  # prosječno sa PDV-om i fiksnim dijelom
    bez_ev = [c - ev_kwh_godisnje / 12 for c in potrosnja_mjesecno]
    ev_trosak = racun_prije - obracun.obracun_godine(
        obracun.podijeli_po_tarifama(bez_ev, udio_nt_potrosnje),
        {"VT": [0.0] * 12, "NT": [0.0] * 12}, popust, tarifa)["racun_prije"] if ev_kwh_godisnje else 0.0

    # 3) Investicija i novčani tok kroz vijek trajanja (uz degradaciju panela)
    investicija_paneli = snaga * cijena_kwp
    investicija_baterija = baterija_kwh * cijena_baterije
    investicija = investicija_paneli + investicija_baterija
    vijek = config.VIJEK_TRAJANJA_GODINA
    # Baterija traje kraće od panela: mijenja se po isteku vijeka (po istoj cijeni), a na kraju
    # perioda se vraća neiskorišćeni dio vrijednosti posljednje baterije (linearno).
    iskorisceno_zadnje = vijek - ((vijek - 1) // vijek_bat) * vijek_bat
    ostatak_baterije = investicija_baterija * (1 - iskorisceno_zadnje / vijek_bat)
    kum = [-investicija]
    kum_bb = [-investicija_paneli]
    usteda_vijek, zamjene_baterije, proizvodnja_vijek = 0.0, 0.0, 0.0
    for godina in range(1, vijek + 1):
        faktor_proizvodnje = (1 - config.DEGRADACIJA_GODISNJE) ** (godina - 1)
        e = proizvodnja_god * faktor_proizvodnje
        # Sve stavke računa (i cijena viška) rastu prosječnim rastom ukupne cijene iz Eurostat
        # istorije; zvaničan podatak o rastu pojedinih stavki ne postoji. Prva godina = današnje cijene.
        faktor_cijene = (1 + rast_cijene) ** (godina - 1)
        u = godina_obracuna(faktor_proizvodnje)["usteda"] * faktor_cijene
        zamjena = investicija_baterija if godina > 1 and (godina - 1) % vijek_bat == 0 else 0.0
        ostatak = ostatak_baterije if godina == vijek else 0.0
        kum.append(kum[-1] + u - zamjena + ostatak)
        kum_bb.append(kum_bb[-1] + u)
        usteda_vijek += u
        zamjene_baterije += zamjena
        proizvodnja_vijek += e
    tok = [round(k) for k in kum]
    tok_bez_baterije = [round(k) for k in kum_bb]
    povrat = godina_povrata(kum) if snaga else None
    povrat_bb = godina_povrata(kum_bb) if snaga else None

    # 4) Ekologija (za cijeli vijek se uračunava i pad proizvodnje panela)
    co2_tona = proizvodnja_god * co2_faktor / 1000
    co2_tona_vijek = proizvodnja_vijek * co2_faktor / 1000

    return {
        "povrsi": detalji_povrsi,
        "snaga_kwp": round(snaga, 2),
        "max_kwp_krov": round(max_snaga, 2),
        "optimalna_kwp": round(optimalna_kwp, 1),
        "broj_panela": broj_panela,
        "panel_wp": panel_wp,
        "specificni_prinos_kwh_kwp": round(prosjecan_prinos),
        "mjeseci": MJESECI,
        "proizvodnja_mjesecno_kwh": [round(m, 1) for m in proizvodnja_mjesecno],
        "potrosnja_mjesecno_kwh": [round(p, 1) for p in potrosnja_mjesecno],
        "proizvodnja_godisnja_kwh": round(proizvodnja_god),
        "potrosnja_godisnja_kwh": round(potrosnja_god),
        "ev_kwh_godisnje": round(ev_kwh_godisnje),
        "ev_trosak_punjenja_eur": round(ev_trosak),
        "pokrivenost_procenat": round(100 * proizvodnja_god / potrosnja_god) if potrosnja_god else 0,
        "visak_kwh": round(visak),
        "visak_vt_kwh": round(prva["visak_kwh"]["VT"]),
        "visak_nt_kwh": round(prva["visak_kwh"]["NT"]),
        "isplata_viska_eur": round(prva["isplata_viska"]),
        "proizvodnja_nt_procenat": round(100 * sum(proizvodnja_nt) / proizvodnja_god, 1) if proizvodnja_god else 0,
        "udio_nt_potrosnje": udio_nt_potrosnje,
        "cijena_efektivna_eur_kwh": round(cijena_ef, 4),
        "mjeseci_sa_popustom": obracun.mjeseci_sa_popustom(potrosnja_mjesecno, popust),
        "racun_prije_eur": round(racun_prije),
        "racun_poslije_eur": round(racun_poslije),
        "usteda_godisnja_eur": round(usteda_god),
        "investicija_eur": round(investicija),
        "investicija_paneli_eur": round(investicija_paneli),
        "investicija_baterija_eur": round(investicija_baterija),
        "zamjene_baterije_eur": round(zamjene_baterije),
        "ostatak_baterije_eur": round(ostatak_baterije),
        "baterija_kwh": baterija_kwh,
        "povrat_godina": povrat,
        "povrat_bez_baterije_godina": povrat_bb,
        "novcani_tok_eur": tok,
        "novcani_tok_bez_baterije_eur": tok_bez_baterije,
        "usteda_vijek_eur": round(usteda_vijek),
        "neto_dobit_vijek_eur": round(kum[-1]),
        "neto_dobit_bez_baterije_vijek_eur": round(kum_bb[-1]),
        "co2_tona_godisnje": round(co2_tona, 2),
        "co2_tona_vijek": round(co2_tona_vijek, 1),
        "pretpostavke": {
            "tarifa": tarifa, "tarifa_izvor": config.TARIFA_IZVOR, "popust": popust,
            "cijena_kwp": cijena_kwp, "co2_faktor": co2_faktor, "panel_wp": panel_wp,
            "gubici_procenat": config.GUBICI_SISTEMA_PROCENAT,
            "degradacija_godisnje": config.DEGRADACIJA_GODISNJE,
            "vijek_godina": config.VIJEK_TRAJANJA_GODINA,
            "vijek_baterije_godina": vijek_bat,
            "rast_cijene": rast_cijene,
        },
    }
