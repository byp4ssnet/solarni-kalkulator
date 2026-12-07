"""
Provjera da li je tačka u Crnoj Gori, po zvaničnoj granici država.

Izvor granica: GISCO (geografski servis Eurostata), Countries 2020, razmjera 1:1.000.000
  - static/geo/crna_gora.geojson      granica Crne Gore (koristi i mapa za prikaz granice)
  - podaci/granice_susjeda.geojson    Hrvatska, Bosna i Hercegovina, Srbija, Albanija

Pravilo:
  1. tačka unutar granice Crne Gore              -> ispravna
  2. tačka unutar neke susjedne države            -> van Crne Gore
  3. tačka ni u jednoj državi (more ili obalni pojas koji granica u razmjeri 1:1.000.000
     pojednostavljuje) i najviše TOLERANCIJA_OBALA_KM od granice Crne Gore -> ispravna (npr. Stari grad Budva)
  4. sve ostalo                                    -> van Crne Gore
"""

import json
import math
import os

import config

TOLERANCIJA_OBALA_KM = 1.5
_PUTANJA_CG = os.path.join(config.BASE_DIR, "static", "geo", "crna_gora.geojson")
_PUTANJA_SUSJEDI = os.path.join(config.BASE_DIR, "podaci", "granice_susjeda.geojson")
_kes = {}


def _poligoni(putanja):
    """Lista poligona (svaki: [spoljni prsten, rupe...]) i njihovi okvirni pravougaonici, za sve objekte u fajlu."""
    if putanja not in _kes:
        with open(putanja, encoding="utf-8") as f:
            podaci = json.load(f)
        poligoni = []
        for obj in podaci["features"]:
            g = obj["geometry"]
            for p in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
                xs = [t[0] for t in p[0]]
                ys = [t[1] for t in p[0]]
                poligoni.append((p, (min(xs), min(ys), max(xs), max(ys))))
        _kes[putanja] = poligoni
    return _kes[putanja]


def _u_prstenu(lon, lat, prsten):
    unutra = False
    j = len(prsten) - 1
    for i in range(len(prsten)):
        xi, yi = prsten[i][0], prsten[i][1]
        xj, yj = prsten[j][0], prsten[j][1]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            unutra = not unutra
        j = i
    return unutra


def _unutar(lon, lat, putanja):
    for p, (x0, y0, x1, y1) in _poligoni(putanja):
        if x0 <= lon <= x1 and y0 <= lat <= y1 and _u_prstenu(lon, lat, p[0]) \
                and not any(_u_prstenu(lon, lat, rupa) for rupa in p[1:]):
            return True
    return False


def udaljenost_od_granice_km(lat, lon):
    """Najkraća udaljenost tačke od granice Crne Gore (km), u lokalnoj ravni (dovoljno tačno za par km)."""
    kx, ky = 111.32 * math.cos(math.radians(lat)), 110.57
    najmanja = float("inf")
    for p, _ in _poligoni(_PUTANJA_CG):
        for prsten in p:
            for (x1, y1, *_), (x2, y2, *_) in zip(prsten, prsten[1:]):
                ax, ay = (x1 - lon) * kx, (y1 - lat) * ky
                dx, dy = (x2 - x1) * kx, (y2 - y1) * ky
                d2 = dx * dx + dy * dy
                t = max(0.0, min(1.0, -(ax * dx + ay * dy) / d2)) if d2 else 0.0
                najmanja = min(najmanja, math.hypot(ax + t * dx, ay + t * dy))
    return najmanja


def u_crnoj_gori(lat, lon):
    if _unutar(lon, lat, _PUTANJA_CG):
        return True
    if _unutar(lon, lat, _PUTANJA_SUSJEDI):
        return False
    return udaljenost_od_granice_km(lat, lon) <= TOLERANCIJA_OBALA_KM
