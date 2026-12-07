"""
Obračun računa za struju po EPCG tarifnim stavkama i po Zakonu o korišćenju energije iz
obnovljivih izvora ("Sl. list CG" 82/24) za kupca-proizvođača do 16 kW (neto mjerenje).

Račun domaćinstva (dvotarifno mjerenje) se sastoji od istih stavki kao na EPCG računu:
    aktivna energija VT/NT (umanjena za popust u mjesecima do 500 kWh)
  + angažovanje mrežnog kapaciteta VT/NT
  + gubici u mreži VT/NT
  + fiksni dio mrežnog kapaciteta (mjesečno, ne zavisi od potrošnje)
  + naknada za OIE (OIE1 do 300 kWh, OIE2 preko 300 kWh)
  + PDV 21%

Neto mjerenje (čl. 66 i 68):
  - viša (VT) i niža tarifa (NT) se obračunavaju ODVOJENO,
  - svakog mjeseca osnovica = potrošnja - proizvodnja - energetski depozit iz ranijih mjeseci
    (sopstvena potrošnja iz panela se poništava: preuzeto - isporučeno = potrošnja - proizvodnja),
  - ako je osnovica negativna, razlika postaje depozit za naredni mjesec, a mjesec se obračunava
    "kao da nema potrošnje" (ostaje samo fiksni dio),
  - obračunska godina počinje 1. aprila; depozit preostao na kraju marta plaća se po cijeni
    aktivne energije te tarife, bez mrežnih i drugih naknada.
"""

import config

TARIFE = ("VT", "NT")
# Mjeseci obračunske godine: april (indeks 3) ... mart (indeks 2), jer je konačni obračun 1. aprila
REDOSLIJED_MJESECI = list(range(3, 12)) + [0, 1, 2]


def racun_mjeseca(vt, nt, popust=0.0, tarifa=None):
    """Iznos mjesečnog računa sa PDV-om (€) za obračunate kWh u višoj i nižoj tarifi."""
    t = tarifa or config.TARIFA
    ukupno = vt + nt
    aktivna = vt * t["aktivna"]["VT"] + nt * t["aktivna"]["NT"]
    if popust and ukupno <= config.POPUST_MAX_KWH_MJESECNO:
        aktivna *= 1 - popust
    mreza = (vt * (t["mrezni_kapacitet"]["VT"] + t["gubici"]["VT"])
             + nt * (t["mrezni_kapacitet"]["NT"] + t["gubici"]["NT"]))
    prag = t["oie_prag_kwh"]
    oie = min(ukupno, prag) * t["oie1"] + max(0.0, ukupno - prag) * t["oie2"]
    return (aktivna + mreza + t["fiksni_mjesecno"] + oie) * (1 + t["pdv"])


def podijeli_po_tarifama(mjesecno_kwh, udio_nt):
    """[12 kWh] i udio niže tarife (broj ili lista od 12) -> {"VT": [12], "NT": [12]}."""
    udjeli = udio_nt if isinstance(udio_nt, (list, tuple)) else [udio_nt] * 12
    return {"NT": [m * u for m, u in zip(mjesecno_kwh, udjeli)],
            "VT": [m * (1 - u) for m, u in zip(mjesecno_kwh, udjeli)]}


def obracun_godine(potrosnja, proizvodnja, popust=0.0, tarifa=None):
    """
    potrosnja, proizvodnja: {"VT": [12 kWh], "NT": [12 kWh]} (indeks 0 = januar).
    Vraća račun bez panela, račun sa panelima, isplatu viška 1. aprila i obračunate kWh po mjesecima.
    """
    t = tarifa or config.TARIFA
    depozit = {"VT": 0.0, "NT": 0.0}
    obracunato = {"VT": [0.0] * 12, "NT": [0.0] * 12}
    racun_prije = racun_poslije = 0.0
    for m in REDOSLIJED_MJESECI:
        for tar in TARIFE:
            osnovica = potrosnja[tar][m] - proizvodnja[tar][m] - depozit[tar]
            depozit[tar] = max(0.0, -osnovica)
            obracunato[tar][m] = max(0.0, osnovica)
        racun_prije += racun_mjeseca(potrosnja["VT"][m], potrosnja["NT"][m], popust, t)
        racun_poslije += racun_mjeseca(obracunato["VT"][m], obracunato["NT"][m], popust, t)
    isplata = sum(depozit[tar] * t["aktivna"][tar] for tar in TARIFE)
    return {
        "racun_prije": racun_prije,
        "racun_poslije": racun_poslije,
        "isplata_viska": isplata,
        "visak_kwh": {tar: depozit[tar] for tar in TARIFE},
        "obracunato_kwh": obracunato,
        "usteda": racun_prije - racun_poslije + isplata,
    }


def mjeseci_sa_popustom(potrosnja_mjesecno, popust):
    if not popust:
        return 0
    return sum(1 for c in potrosnja_mjesecno if c <= config.POPUST_MAX_KWH_MJESECNO)
