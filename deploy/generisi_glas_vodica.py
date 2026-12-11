"""
Pravi audio fajlove za glas vodiča kroz aplikaciju (prirodni ženski neuralni glas).

Tekstovi se čitaju iz static/js/vodic.js (polje tekst: "..." u nizu KORACI), a rezultat ide u
static/audio/vodic/: jedan .mp3 po koraku i manifest.json sa tekstom za koji je fajl napravljen.
Vodič u pregledaču pušta fajl samo ako se tekst u manifestu poklapa sa tekstom koraka; inače
za taj korak čita glas pregledača. Zato poslije svake izmjene teksta pokrenite ovu skriptu ponovo
(prave se samo fajlovi za izmijenjene korake).

Pokretanje (iz foldera projekta):
    .venv\\Scripts\\python.exe -m pip install edge-tts
    .venv\\Scripts\\python.exe deploy\\generisi_glas_vodica.py            # samo izmijenjeni koraci
    .venv\\Scripts\\python.exe deploy\\generisi_glas_vodica.py --sve      # sve ponovo
    .venv\\Scripts\\python.exe deploy\\generisi_glas_vodica.py --glas bs-BA-VesnaNeural

Glas: hr-HR-GabrijelaNeural (hrvatski, ijekavica; izabran poslije preslušavanja kao najprirodniji,
sa boljim izgovorom č, ć, š, ž). Drugi ženski glasovi: bs-BA-VesnaNeural, sr-RS-SophieNeural.
edge-tts koristi Microsoft-ov servis za čitanje naglas; za aplikaciju se ne poziva - fajlovi se
naprave jednom i čuvaju u repozitorijumu.
"""

import argparse
import asyncio
import hashlib
import json
import os
import re
import sys

KOREN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VODIC_JS = os.path.join(KOREN, "static", "js", "vodic.js")
IZLAZ = os.path.join(KOREN, "static", "audio", "vodic")
MANIFEST = os.path.join(IZLAZ, "manifest.json")

GLAS = "hr-HR-GabrijelaNeural"
BRZINA = "-4%"   # malo sporije od podrazumijevanog: smirenije i razgovjetnije
VISINA = "+0Hz"

# Samo za izgovor (tekst na ekranu ostaje isti): skraćenice koje glas inače čita čudno.
IZGOVOR = {
    "PDF": "pe-de-ef",
}


def tekstovi_iz_vodica():
    with open(VODIC_JS, encoding="utf-8") as f:
        js = f.read()
    blok = js[js.index("export const KORACI"):]
    blok = blok[:blok.index("\n];") + 3]
    tekstovi = re.findall(r'\btekst:\s*"((?:[^"\\]|\\.)*)"', blok)
    if not tekstovi:
        sys.exit("U vodic.js nisu pronađeni tekstovi koraka.")
    return [json.loads(f'"{t}"') for t in tekstovi]


def za_izgovor(tekst):
    for skracenica, izgovor in IZGOVOR.items():
        tekst = re.sub(rf"\b{re.escape(skracenica)}\b", izgovor, tekst)
    return tekst


async def napravi(tekst, putanja, glas):
    import edge_tts
    privremeni = putanja + ".tmp"
    await edge_tts.Communicate(za_izgovor(tekst), glas, rate=BRZINA, pitch=VISINA).save(privremeni)
    if os.path.getsize(privremeni) < 1000:
        os.remove(privremeni)
        raise RuntimeError("prazan audio")
    os.replace(privremeni, putanja)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--sve", action="store_true", help="napravi sve fajlove ponovo")
    p.add_argument("--glas", default=GLAS, help=f"ime glasa (podrazumijevano {GLAS})")
    a = p.parse_args()

    os.makedirs(IZLAZ, exist_ok=True)
    stari = {}
    if os.path.exists(MANIFEST) and not a.sve:
        with open(MANIFEST, encoding="utf-8") as f:
            m = json.load(f)
        if m.get("glas") == a.glas:
            stari = {k["fajl"]: k["tekst"] for k in m.get("koraci", [])}

    tekstovi = tekstovi_iz_vodica()
    koraci, napravljeno = [], 0
    for i, tekst in enumerate(tekstovi, 1):
        fajl = f"{i:02d}.mp3"
        putanja = os.path.join(IZLAZ, fajl)
        if stari.get(fajl) == tekst and os.path.exists(putanja):
            print(f"  {fajl}  bez izmjene")
        else:
            for pokusaj in range(3):
                try:
                    asyncio.run(napravi(tekst, putanja, a.glas))
                    break
                except Exception as e:  # mreža
                    if pokusaj == 2:
                        sys.exit(f"{fajl}: nije uspjelo ({e})")
            napravljeno += 1
            print(f"  {fajl}  napravljen ({os.path.getsize(putanja) // 1024} KB)")
        # v = otisak teksta i glasa: ide u adresu snimka (?v=), da keš ne vrati stari snimak poslije izmjene
        v = hashlib.sha1(f"{a.glas}|{tekst}".encode("utf-8")).hexdigest()[:10]
        koraci.append({"fajl": fajl, "v": v, "tekst": tekst})

    # fajlovi viška (vodič je skraćen) se brišu
    for ime in os.listdir(IZLAZ):
        if ime.endswith(".mp3") and ime not in {k["fajl"] for k in koraci}:
            os.remove(os.path.join(IZLAZ, ime))

    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump({"glas": a.glas, "koraci": koraci}, f, ensure_ascii=False, indent=1)
    print(f"Gotovo: {len(koraci)} koraka, novih {napravljeno}, glas {a.glas}.")


if __name__ == "__main__":
    main()
