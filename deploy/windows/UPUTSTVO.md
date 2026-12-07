# Postavljanje na Windows server (stalni rad i sopstveni domen)

Aplikacija radi kao **Windows servis** (sama se pali sa mašinom i restartuje ako padne), sluša samo lokalno
na portu 8000, a na internetu je dostupna preko **Cloudflare Tunnel-a** (HTTPS automatski, bez otvaranja portova
na mašini i bez otkrivanja IP adrese servera). Potrebno je da DNS domena bude na Cloudflare-u.

Primjer u uputstvu: domen `projekat.example.com`; zamijenite ga svojim.

## 1. Programi na mašini (jednom)

U PowerShell-u kao Administrator:

```powershell
winget install --id Python.Python.3.13 -e --scope machine
winget install --id Git.Git -e
winget install --id Cloudflare.cloudflared -e
```

Zatvorite i ponovo otvorite PowerShell (kao Administrator), da se novi programi vide.

## 2. Preuzimanje projekta

```powershell
cd C:\
git clone https://github.com/byp4ssnet/solarni-kalkulator.git
cd C:\solarni-kalkulator
```

## 3. Tajne i instalacija servisa

1. Prebacite svoj fajl **`.env`** u `C:\solarni-kalkulator\` (preko RDP-a: kopiraj/zalijepi fajl).
   Fajl se nikad ne stavlja na GitHub. Ako ga nemate, skripta ga napravi iz `.env.example`.
2. Pokrenite instalaciju (napravi i novu lozinku za pregled prijava i ispiše je):

```powershell
powershell -ExecutionPolicy Bypass -File deploy\windows\instaliraj.ps1 -NovaLozinkaPodrske
```

Skripta instalira pakete, napravi servis **„Solarni kalkulator“** (NSSM), zakazani zadatak za dnevnu
rezervnu kopiju baze (03:00) i provjeri da aplikacija radi na `http://127.0.0.1:8000`.

## 4. Cloudflare Tunnel (domen i HTTPS)

1. Cloudflare → **Zero Trust** → **Networks → Tunnels** → **Create a tunnel** → tip **Cloudflared**,
   ime npr. `solarni-kalkulator`.
2. Izaberite **Windows**. Cloudflare prikaže komandu oblika `cloudflared.exe service install <TOKEN>`:
   kopirajte je i pokrenite u PowerShell-u kao Administrator. Tunel postaje Windows servis koji se sam pali.
3. U istom tunelu, **Public Hostname** → **Add a public hostname**:
   - Subdomain: `projekat`, Domain: vaš domen
   - Service: **HTTP**, URL: **`localhost:8000`**
4. Sačuvajte. Za minut-dva aplikacija radi na `https://projekat.example.com`.

DNS zapis Cloudflare napravi sam. Na mašini se **ne otvara nijedan port** u firewall-u.

## 5. Ažuriranje na novu verziju

```powershell
cd C:\solarni-kalkulator
powershell -ExecutionPolicy Bypass -File deploy\windows\azuriraj.ps1
```

Napravi rezervnu kopiju baze, preuzme izmjene sa GitHub-a, instalira pakete i restartuje servis.

## Održavanje

| Šta | Gdje / kako |
|---|---|
| Stanje servisa | `Get-Service SolarniKalkulator` ili `services.msc` |
| Ručni restart | `nssm restart SolarniKalkulator` |
| Dnevnik aplikacije | `logs\servis.log` (rotira se na 10 MB), događaji u `logs\dogadjaji.log` |
| Rezervne kopije baze | folder `backup\` (posljednjih 30); ručno: `.venv\Scripts\python deploy\rezervna_kopija.py` |
| Pregled prijava | `https://projekat.example.com/api/podrska/prijave?token=...` (lozinka `PODRSKA_TOKEN` iz `.env`) |
| Uklanjanje servisa | `nssm remove SolarniKalkulator confirm` |

Aplikacija koristi malo resursa (jedan Python proces, oko 100 MB RAM-a) i ne utiče na druge servere na mašini
(npr. FiveM), jer koristi samo lokalni port 8000. Ako je port 8000 zauzet, promijenite `$Port` u obje skripte i
URL u Cloudflare tunelu.
