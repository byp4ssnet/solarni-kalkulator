Web aplikacija koja domaćinstvu u Crnoj Gori pokazuje koliko bi struje proizvela solarna elektrana na krovu, koliko bi se uštedjelo na računu i za koliko godina se investicija vraća.

## Pokretanje na svom računaru

1. Instalirajte **Python 3.12 ili noviji** sa [python.org/downloads](https://www.python.org/downloads/).
   Na Windowsu pri instalaciji uključite opciju **„Add python.exe to PATH“**.
2. Preuzmite fajl **`solarni-kalkulator-{VERZIJA}.zip`** ispod (dio *Assets*) i raspakujte ga.
3. Pokrenite:
   - **Windows:** dvostruki klik na **`pokreni.bat`**
   - **Linux / macOS:** u terminalu `sh pokreni.sh`
4. Aplikacija se sama otvori u pregledaču na adresi **http://127.0.0.1:5000**.
   Prvo pokretanje traje 1–2 minuta (instaliraju se potrebni paketi), a svako sljedeće par sekundi.

Za rad je potreban internet: proizvodnja panela, cijene i prognoza se preuzimaju iz zvaničnih izvora
(PVGIS, Eurostat, Open-Meteo). Aplikacija se zaustavlja zatvaranjem prozora ili sa Ctrl+C.

Detaljan opis računice i izvora podataka je u fajlu `README.md`.
