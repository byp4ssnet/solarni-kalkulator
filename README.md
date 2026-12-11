# Solarni kalkulator za Crnu Goru
[live demo](https://st.nevadaroleplay.eu)

[![Testovi](https://github.com/byp4ssnet/solarni-kalkulator/actions/workflows/testovi.yml/badge.svg)](https://github.com/byp4ssnet/solarni-kalkulator/actions/workflows/testovi.yml)

Web aplikacija koja domaćinstvu u Crnoj Gori pokazuje **koliko bi struje proizvela solarna elektrana na
njegovom krovu, koliko bi se uštedjelo na računu, za koliko godina se investicija vraća i koliko se
izbjegne emisije CO₂**. Na kraju daje preporuke i objašnjava zašto ih daje.

Projekat je nastao u okviru predmeta *Savremene tehnologije* (FIST, Univerzitet Donja Gorica), oblast
**Zelena agenda: energetska tranzicija**. Kod je otvoren (licenca MIT) i svako ga može koristiti i unaprijediti.

---

## Preuzimanje i pokretanje

1. Instalirajte **Python 3.12 ili noviji** sa [python.org/downloads](https://www.python.org/downloads/)
   (na Windowsu uključite opciju **„Add python.exe to PATH“**).
2. Sa stranice [**Releases**](https://github.com/byp4ssnet/solarni-kalkulator/releases/latest) preuzmite
   najnoviji `solarni-kalkulator-vX.Y.Z.zip` i raspakujte ga.
3. Pokrenite **`pokreni.bat`** (Windows, dvostruki klik) ili `sh pokreni.sh` (Linux, macOS).
4. Aplikacija se otvori u pregledaču na **http://127.0.0.1:5000**. Prvo pokretanje traje 1–2 minuta.

## Kako se koristi

1. **Lokacija** – na mapi kliknite na svoju kuću (ili izaberite opštinu). Sunčevo zračenje se računa baš za tu tačku.
2. **Krov** – izaberite tip krova (dvovodni, četvorovodni, jednovodni, ravni), dimenzije, nagib i stranu svijeta.
   U 3D prikazu se vidi kuća, raspored panela i kretanje Sunca za izabrani mjesec i sat.
3. **Potrošnja i račun** – upišite prosječnu mjesečnu potrošnju (ili učitajte CSV sa 12 mjesečnih očitavanja)
   i podatke sa svog **EPCG računa za struju**: vrstu mjerenja, koliki dio potrošnje je u nižoj tarifi i cijene
   stavki. Cijene se razlikuju od domaćinstva do domaćinstva, pa je najtačnije prepisati ih sa sopstvenog računa.
   Ko ne zna udio niže tarife, može ostaviti polje prazno: tada se uzima prosjek za Crnu Goru (35,9%).
4. **Opcije** – veličina sistema, EPCG popust, baterija, električni automobil, cijena sistema iz ponude.
5. **Izračunaj** – dobijate snagu sistema, proizvodnju po mjesecima, račun prije i poslije, uštedu, povrat
   investicije kroz 25 godina, prognozu proizvodnje za naredne dane i preporuke.

Rezultat se može sačuvati kao PDF (dugme „Preuzmi PDF izvještaj“ → „Sačuvaj kao PDF“), a do 4 varijante se
mogu uporediti jedna pored druge. Ako nešto ne radi, u podnožju stranice je link **„Podrška / prijava problema“**.

---

## Kako se računa ušteda

Ušteda je razlika između računa za struju bez panela i računa sa panelima, uz novac koji se dobije za višak:

    ušteda = račun bez panela − račun sa panelima + isplata viška

Oba računa se računaju **istim stavkama koje stoje na EPCG računu** (aktivna energija, angažovanje mrežnog
kapaciteta, gubici u mreži, fiksni dio, naknada za obnovljive izvore, PDV), i to za svaki mjesec posebno.
Formula je provjerena na stvarnom EPCG računu: iznos se poklapa do centa.

Pravila za domaćinstva koja imaju solarnu elektranu do 16 kW (kupac-proizvođač) propisuje
**Zakon o korišćenju energije iz obnovljivih izvora** („Sl. list CG“ 82/24):

- **Viša i niža tarifa se obračunavaju odvojeno** (čl. 66). Struja koju paneli proizvedu u višoj tarifi ne može
  pokriti potrošnju u nižoj tarifi. Niža tarifa važi noću i **nedjeljom cijeli dan**, pa paneli oko 14% struje
  proizvedu u nižoj tarifi.
- **Višak se prenosi iz mjeseca u mjesec** kao „energetski depozit” (čl. 68). Ljetni višak tako pokriva zimsku
  potrošnju.
- **Konačni obračun je 1. aprila** za prethodnih 12 mjeseci. Višak koji tada preostane plaća se po cijeni
  aktivne energije, bez mrežnih naknada, u roku od 30 dana.
- **EPCG popust** (38% za „Zlatni tim“, 21,5% za ostale bez dugovanja) važi samo za aktivnu energiju i samo u
  mjesecima sa potrošnjom do 500 kWh.

Kroz 25 godina se uračunava i pad proizvodnje panela (0,5% godišnje), rast cijene struje (prosjek za Crnu Goru
iz zvanične statistike Eurostata, 1,19% godišnje za 2011–2026) i, ako je izabrana, zamjena baterije po isteku
garancije.

**Baterija ne povećava uštedu**: višak se ionako čuva kao energetski depozit. Njena korist je rezervno napajanje
kad nestane struje, a kalkulator to jasno pokazuje.

### Stavke računa korišćene kao početne vrijednosti

Sa EPCG računa za 10/2026 (0,4 kV domaćinstva, dvotarifno mjerenje, tarifni model OSNOVNI), cijene bez PDV-a.
Važe samo za tu kategoriju; svako domaćinstvo u aplikaciji upisuje cijene sa svog računa.

Cijene mreže u tabeli važe do 31. 12. 2026. Od 1. 1. 2027. aplikacija sama prelazi na cijene koje je REGAGEN
utvrdio za 2027, 2028. i 2029. ([odluka od 30. 11. 2026.](https://regagen.co.me/wp-content/uploads/2026/12/2026.11.30_CEDIS_RDP_-Odluka.pdf),
kod: `servisi/tarife.py`).

| Stavka | Viša tarifa | Niža tarifa |
|---|---|---|
| Aktivna energija – EPCG | 0,052424 €/kWh | 0,026212 €/kWh |
| Angažovanje mrežnog kapaciteta – CEDIS i CGES | 0,039178 €/kWh | 0,019589 €/kWh |
| Gubici u mreži – CEDIS i CGES | 0,019130 €/kWh | 0,009565 €/kWh |
| Fiksni dio mrežnog kapaciteta | 1,3832 € mjesečno | |
| Naknada za obnovljive izvore (OIE) | do 300 kWh: 0; preko 300 kWh: 0,004730 €/kWh | |
| PDV | 21% | |

Za jednotarifno mjerenje nema provjerenih početnih cijena, pa ih korisnik mora upisati.

---

## Odakle dolaze podaci

Koriste se samo zvanični i primarni izvori. Gdje zvaničan podatak ne postoji, to je napisano i korisnik upisuje
svoju vrijednost.

| Podatak | Izvor |
|---|---|
| Stavke računa i sati niže tarife | EPCG račun za struju (dokument snabdjevača) |
| Prosječan udio potrošnje u nižoj tarifi (35,9%, ako korisnik ne upiše svoj) | REGAGEN, Odluka o cijenama za korišćenje distributivnog sistema za 2024. i 2025. (28.11.2023.), Tabela 11: isporučena energija 2019–2021 |
| Pravila obračuna za kupca-proizvođača | Zakon o korišćenju energije iz obnovljivih izvora, „Sl. list CG“ 82/24, čl. 66–69 |
| EPCG popusti | REGAGEN, Izvještaj o stanju energetskog sektora Crne Gore za 2025. godinu; EPCG račun |
| Cijena struje i njen rast kroz godine | Eurostat (statistički zavod EU), skup podataka `nrg_pc_204`, Crna Gora – automatski |
| Proizvodnja panela za tačnu lokaciju i krov | PVGIS, Zajednički istraživački centar Evropske komisije (JRC) – automatski |
| Prognoza zračenja za naredne dane | Open-Meteo – automatski |
| Granica Crne Gore (provjera lokacije i prikaz na mapi) | GISCO, geografski servis Eurostata, Countries 2020, razmjera 1:1.000.000 |
| Emisija CO₂ po kWh struje u Crnoj Gori | Our World in Data / Ember (naučna baza podataka; nije državni izvor) – automatski |
| Pad proizvodnje panela 0,5% godišnje | NREL (nacionalna laboratorija SAD), Jordan i Kurtz, *Progress in Photovoltaics*, 2013 |
| Gubici sistema 14% | podrazumijevana vrijednost PVGIS-a |
| Potrošnja električnog automobila (početno 21 kWh/100 km) | Weiss i sar., *Sustainability* 2024, 16(17), 7529; korisnik upisuje svoj auto |
| Cijena sistema (početno 1.100 €/kWp) | nema zvaničnog podatka – upisuje se cijena iz ponude |
| Cijena i garancija baterije (početno 711 €/kWh, 10 godina) | nema zvaničnog podatka – upisuje se iz ponude |

Automatski podaci se osvježavaju sami, pri pokretanju i zatim svaka 24 sata. U dijelu stranice
**„Aktuelni podaci“** vidi se svaka vrijednost, na koji period se odnosi, odakle je i kad je posljednji put
provjerena. Ako neki izvor privremeno nije dostupan, koristi se posljednja sačuvana vrijednost.

**Šta kalkulator ne uzima u obzir:** sjenke susjednih zgrada i drveća; stvarno vrijeme u budućim godinama
(PVGIS daje višegodišnji prosjek). Profili potrošnje („grijanje na struju“, „klima ljeti“) su okvirni; za tačan
rezultat najbolje je učitati 12 mjesečnih očitavanja.

---

## Za programere

### Pokretanje na računaru

Potreban je Python 3.12 ili noviji. Najlakše: `pokreni.bat` / `pokreni.sh` (prave virtualno okruženje u `.venv`
i instaliraju pakete). Ručno:

```bash
pip install -r requirements.txt
python app.py
```

Aplikacija je zatim na **http://127.0.0.1:5000**. Ručno osvježavanje podataka: `python -m servisi.azuriranje`.
Razvojni režim Flask-a (`FLASK_DEBUG=1`) koristiti samo pri programiranju.

### Novo izdanje (Release)

1. U `config.py` povećajte `VERZIJA` (npr. `1.0.1`) i pošaljite izmjenu.
2. `git tag v1.0.1` pa `git push origin v1.0.1`.
3. GitHub (`.github/workflows/izdanje.yml`) pokrene testove, napravi ZIP i objavi izdanje sa uputstvom.
   Oznaka koja se ne slaže sa `VERZIJA` se odbija.

### Testovi

```bash
pip install pytest
python -m pytest -q
```

Testovi rade bez interneta (svi spoljni servisi se simuliraju). Na GitHub-u se automatski pokreću na svaki
push i pull request (`.github/workflows/testovi.yml`, Python 3.12 i 3.13, uz provjeru JavaScript koda).

### Struktura

```
app.py                     Flask rute: stranica i API
config.py                  sve konstante sa navedenim izvorom (tarife, zakon, pretpostavke)
podaci/gradovi.py          25 opština sa koordinatama
podaci/primjer_brojilo.csv primjer CSV-a sa 12 mjesečnih očitavanja
servisi/obracun.py         račun za struju po EPCG stavkama i neto mjerenje po zakonu
servisi/kalkulator.py      proizvodnja, ušteda, novčani tok, povrat, CO2
servisi/pravila.py         ekspertni sistem (pravila AKO-ONDA, ulančavanje unaprijed)
servisi/pvgis.py           PVGIS: mjesečna proizvodnja i udio proizvodnje u nižoj tarifi
servisi/prognoza.py        Open-Meteo: prognoza i protekli dani
servisi/azuriranje.py      automatsko osvježavanje (Eurostat, Our World in Data)
servisi/scraper_cijena.py  čitanje tarifa sa web stranica (requests + BeautifulSoup)
servisi/baza.py            SQLite baza
servisi/podrska.py         prijave problema
servisi/dogadjaji.py       slanje događaja na Discord, Grafana Loki i GitHub
servisi/github_issues.py   automatski GitHub Issues
templates/, static/        korisnički interfejs (mapa Leaflet, 3D Three.js, grafikoni Chart.js)
static/js/sunce.js         položaj Sunca (NOAA algoritam)
monitoring/                Grafana dashboard
tests/                     automatski testovi
```

### Arhitektura

```
Izvori podataka              Platforma              Analitika                    Pametno upravljanje
PVGIS, Open-Meteo,     ─┐
Eurostat, OWID,         ├─>  Flask + SQLite   ─>  obracun.py, kalkulator.py  ─>  preporuke, prognoza,
EPCG račun, zakon,      │    (baza znanja)        pravila.py (ekspertni         statistika po opštinama
unos / CSV sa brojila  ─┘                         sistem)
```

### Podešavanja (fajl `.env`)

Sve stavke su neobavezne. Primjer je u `.env.example`. **Fajl `.env` sadrži tajne i nikad se ne stavlja na
GitHub** (naveden je u `.gitignore`).

| Promjenljiva | Namjena |
|---|---|
| `DISCORD_WEBHOOK_URL` | prijave i greške servera stižu u Discord kanal |
| `LOKI_URL`, `LOKI_KORISNIK`, `LOKI_TOKEN` | isti događaji idu u Grafana Loki |
| `DNEVNIK_FAJL` | događaji se upisuju i u fajl (JSON linije), npr. za Grafana Alloy |
| `GITHUB_TOKEN`, `GITHUB_REPO` | prijave i greške servera automatski otvaraju GitHub Issue |
| `PODRSKA_TOKEN` | lozinka za pregled prijava na `/api/podrska/prijave?token=...` |
| `IZA_CLOUDFLARE` | `1` kad aplikacija radi iza Cloudflare Tunnel-a (prava IP adresa posjetioca za ograničenje prijava) |

### Prijave problema i praćenje

Kad u aplikaciji nastane greška, korisnik vidi obavještenje sa dugmetom **„Prijavi problem podršci“**.
Prijava se čuva u bazi i, zavisno od podešavanja, šalje na Discord, u Grafana Loki i kao GitHub Issue.
Email korisnika je neobavezan i ostaje samo u bazi; tehnički detalji se šalju samo uz saglasnost korisnika.
Pošto je repozitorijum javan, korisnik je u formi upozoren da je opis prijave javan.

- **GitHub Issues:** oznake `prijava-korisnika`, `greska-servera` i `automatski`. Ista greška servera ne otvara
  novi Issue 7 dana, nego se u postojećem bilježe ponavljanja. Token: *GitHub → Settings → Developer settings →
  Fine-grained tokens*, pristup samo ovom repozitorijumu, dozvola **Issues: Read and write**.
- **Grafana Loki:** događaji imaju oznake `app="solarni-kalkulator"`, `vrsta` i `nivo`. Za Grafana Cloud
  (besplatni plan) podaci su u *My Account → Loki → Details*, a token se pravi u *Access Policies* sa dozvolom
  `logs:write`. Za sopstveni Loki dovoljno je `LOKI_URL=http://localhost:3100`. Gotov dashboard:
  *Dashboards → Import* → `monitoring/grafana-dashboard.json`.

### Objava na internetu

**Windows server (stalni rad, sopstveni domen preko Cloudflare Tunnel-a):** uputstvo korak po korak je u
[`deploy/windows/UPUTSTVO.md`](deploy/windows/UPUTSTVO.md); skripta `deploy/windows/instaliraj.ps1` napravi servis koji
se sam pali i restartuje, i dnevnu rezervnu kopiju baze.

**Linux:** `pip install -r requirements.txt`, pa `gunicorn app:app` ili `python server.py` (Waitress) iza obrnutog
proksija. Za Render.com je pripremljen `render.yaml`.

---

## Veza sa sadržajem predmeta

- **Zelena agenda i pametni gradovi:** digitalna tehnologija kao sredstvo zelene tranzicije (Smart Energy).
- **Energetska tranzicija:** obnovljivi izvori, energetska efikasnost, pametna brojila (CSV očitavanja),
  decentralizovana proizvodnja (kupac-proizvođač), analiza podataka za donošenje odluka.
- **Rad sa podacima:** CSV fajlovi, regularni izrazi, web scraping, rad sa API-jima, zbirna statistika po opštinama.
- **Inteligentni sistemi:** baza znanja, pravila zaključivanja i ekspertni sistem koji objašnjava svoje zaključke.

## Doprinos i licenca

Greške i prijedlozi: [Issues](https://github.com/byp4ssnet/solarni-kalkulator/issues); izmjene: *Pull request*.
Svaki broj koji ulazi u računicu mora imati zvaničan izvor naveden u `config.py`.

Licenca: [MIT](LICENSE).
