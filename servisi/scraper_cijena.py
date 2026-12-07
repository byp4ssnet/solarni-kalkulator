"""
Web scraper za cijenu električne energije (requests + BeautifulSoup, kao na vježbama 2).

Koraci (isti kao na vježbama):
  1. Pronađi URL      -> config.IZVORI_CIJENA
  2. Pregledaj stranicu i pronađi podatke -> tražimo linkove ka tarifama/cjenovniku
  3. Napiši kod i izdvoji podatke        -> regularni izrazi nad tekstom stranice
  4. Sačuvaj podatke                     -> SQLite tabela "cijene"

Web nije idealno označen: tarife se često mijenjaju ili objavljuju u PDF-u.
Zato scraper NIKAD ne obara aplikaciju: ako ne nađe cijenu, koristi se posljednja
sačuvana vrijednost iz baze, a ako ni nje nema, podrazumijevana iz config.py.

Ručno pokretanje (npr. jednom sedmično):
    python -m servisi.scraper_cijena
"""

import re
import statistics
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

import config
from servisi import baza

ZAGLAVLJA = {"User-Agent": "Mozilla/5.0 (solarni-kalkulator; +https://github.com/byp4ssnet/solarni-kalkulator)"}

# "9,7 c€/kWh", "9.70 centi po kWh", "0,0970 €/kWh", "0.097 EUR/kWh"
UZORAK_CENTI = re.compile(r"(\d{1,2}[.,]\d{1,4})\s*(?:c€|€c|centi|eurocenti|evrocenti|eur ?centi)\s*(?:/|po|za)?\s*kWh", re.I)
UZORAK_EURA = re.compile(r"(0[.,]\d{2,5})\s*(?:€|eur|evra|eura)\s*(?:/|po|za)\s*kWh", re.I)
KLJUCNE_RIJECI_LINKOVA = ("tarif", "cjenovnik", "cijen", "cjene", "cijena")


def _u_broj(tekst):
    return float(tekst.replace(",", "."))


def izdvoji_cijene(tekst):
    """Iz teksta stranice izdvaja sve vrijednosti koje liče na cijenu struje u €/kWh."""
    nadjene = [_u_broj(m) / 100 for m in UZORAK_CENTI.findall(tekst)]
    nadjene += [_u_broj(m) for m in UZORAK_EURA.findall(tekst)]
    return [round(c, 4) for c in nadjene if config.SCRAPER_MIN_CIJENA <= c <= config.SCRAPER_MAX_CIJENA]


def preuzmi_stranicu(url):
    odgovor = requests.get(url, headers=ZAGLAVLJA, timeout=config.HTTP_TIMEOUT)
    odgovor.raise_for_status()
    if "html" not in odgovor.headers.get("Content-Type", "html"):
        return None
    try:
        return BeautifulSoup(odgovor.text, "html5lib")
    except Exception:
        return BeautifulSoup(odgovor.text, "html.parser")


def relevantni_linkovi(soup, bazni_url, maks=5):
    """Linkovi na istom domenu čiji tekst ili adresa pominje tarife ili cijene."""
    domen = urlparse(bazni_url).netloc
    linkovi = []
    for a in soup.find_all("a", href=True):
        href = urljoin(bazni_url, a["href"])
        opis = (a.get_text(" ", strip=True) + " " + href).lower()
        if urlparse(href).netloc == domen and any(k in opis for k in KLJUCNE_RIJECI_LINKOVA):
            if not href.lower().endswith(".pdf") and href not in linkovi:
                linkovi.append(href)
        if len(linkovi) >= maks:
            break
    return linkovi


def scrapuj():
    """Pokušava redom sve izvore; vraća {'cijena', 'izvor', 'broj_vrijednosti'} ili None."""
    for pocetni_url in config.IZVORI_CIJENA:
        try:
            soup = preuzmi_stranicu(pocetni_url)
        except requests.RequestException as e:
            print(f"[scraper] {pocetni_url} nedostupan: {e}")
            continue
        if soup is None:
            continue

        stranice = [(pocetni_url, soup)]
        for link in relevantni_linkovi(soup, pocetni_url):
            try:
                pod = preuzmi_stranicu(link)
                if pod is not None:
                    stranice.append((link, pod))
            except requests.RequestException:
                pass

        for url, s in stranice:
            cijene = izdvoji_cijene(s.get_text(" ", strip=True))
            if cijene:
                cijena = round(statistics.median(cijene), 4)
                baza.sacuvaj_cijenu(url, cijena)
                print(f"[scraper] Pronađena cijena {cijena} €/kWh na {url} ({len(cijene)} vrijednosti)")
                return {"cijena": cijena, "izvor": url, "broj_vrijednosti": len(cijene)}

    print("[scraper] Cijena nije pronađena ni na jednom izvoru.")
    return None


def aktuelna_cijena():
    """Cijena koju aplikacija koristi: posljednja scrapovana, ili podrazumijevana."""
    zadnja = baza.posljednja_cijena()
    if zadnja:
        return {"cijena": zadnja["cijena_eur_kwh"], "izvor": zadnja["izvor"], "datum": zadnja["datum"]}
    return {"cijena": config.CIJENA_STRUJE_EUR_KWH, "izvor": "podrazumijevana vrijednost (config.py)", "datum": None}


if __name__ == "__main__":
    baza.inicijalizuj()
    rezultat = scrapuj()
    print("Rezultat:", rezultat or aktuelna_cijena())
