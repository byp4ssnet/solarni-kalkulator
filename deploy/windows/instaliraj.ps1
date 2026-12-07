<#
  Solarni kalkulator - instalacija na Windows serveru kao stalni servis.

  Pokretanje (PowerShell kao Administrator), iz foldera projekta:
      powershell -ExecutionPolicy Bypass -File deploy\windows\instaliraj.ps1
  Opciono, nova lozinka za pregled prijava:
      powershell -ExecutionPolicy Bypass -File deploy\windows\instaliraj.ps1 -NovaLozinkaPodrske

  Šta radi:
    1. provjeri Python (3.12+), napravi virtualno okruženje .venv i instalira pakete,
    2. provjeri fajl .env (tajne) i doda podešavanja za rad iza Cloudflare Tunnel-a,
    3. instalira NSSM (ako nije instaliran) i napravi Windows servis "SolarniKalkulator"
       koji se sam pali pri pokretanju mašine i sam se restartuje ako padne,
    4. napravi zakazani zadatak za dnevnu rezervnu kopiju baze (03:00),
    5. provjeri da aplikacija odgovara na http://127.0.0.1:8000.
  Skripta se može pokrenuti ponovo; postojeći servis i zadatak se samo ažuriraju.
#>
param([switch]$NovaLozinkaPodrske)

$ErrorActionPreference = "Stop"
$Servis = "SolarniKalkulator"
$Port = 8000
$Koren = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Koren

function Korak($tekst) { Write-Host "`n== $tekst" -ForegroundColor Cyan }
function Greska($tekst) { Write-Host "`nGREŠKA: $tekst" -ForegroundColor Red; exit 1 }

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { Greska "Pokrenite PowerShell kao Administrator (desni klik -> Run as administrator)." }

# ---------------------------------------------------------------- 1. Python i paketi
Korak "1/5 Python i paketi"
$py = $null
foreach ($kandidat in @("py -3", "python")) {
    $exe = $kandidat.Split(" ")[0]
    if (Get-Command $exe -ErrorAction SilentlyContinue) { $py = $kandidat; break }
}
if (-not $py) { Greska "Python nije instaliran. Instalirajte Python 3.12+ sa python.org (za sve korisnike, opcija 'Add to PATH')." }
$verzija = Invoke-Expression "$py -c `"import sys; print('%d.%d' % sys.version_info[:2])`""
if ([version]$verzija -lt [version]"3.12") { Greska "Potreban je Python 3.12 ili noviji (pronađen $verzija)." }
Write-Host "Python $verzija"
if (-not (Test-Path ".venv\Scripts\python.exe")) { Invoke-Expression "$py -m venv .venv" }
$Python = Join-Path $Koren ".venv\Scripts\python.exe"
& $Python -m pip install --disable-pip-version-check -q --upgrade pip
& $Python -m pip install --disable-pip-version-check -q -r requirements.txt
if ($LASTEXITCODE -ne 0) { Greska "Instalacija paketa nije uspjela (provjerite internet vezu)." }

# ---------------------------------------------------------------- 2. .env
Korak "2/5 Podešavanja (.env)"
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Napravljen je .env iz .env.example. Upišite u njega svoje tajne (Discord, GitHub token) i pokrenite skriptu ponovo." -ForegroundColor Yellow
}
$env_tekst = Get-Content ".env" -Raw -Encoding UTF8
function Postavi($naziv, $vrijednost) {
    if ($script:env_tekst -match "(?m)^$naziv=.*$") {
        $script:env_tekst = $script:env_tekst -replace "(?m)^$naziv=.*$", "$naziv=$vrijednost"
    } else {
        $script:env_tekst = $script:env_tekst.TrimEnd() + "`r`n$naziv=$vrijednost`r`n"
    }
}
Postavi "IZA_CLOUDFLARE" "1"
if ($env_tekst -notmatch "(?m)^DNEVNIK_FAJL=\S") { Postavi "DNEVNIK_FAJL" "logs/dogadjaji.log" }
if ($NovaLozinkaPodrske -or $env_tekst -notmatch "(?m)^PODRSKA_TOKEN=\S") {
    $bajtovi = New-Object byte[] 24
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bajtovi)
    $lozinka = [Convert]::ToBase64String($bajtovi).Replace("+", "-").Replace("/", "_").TrimEnd("=")
    Postavi "PODRSKA_TOKEN" $lozinka
    Write-Host "Nova lozinka za pregled prijava (sačuvajte je):" -ForegroundColor Yellow
    Write-Host "  https://VAŠ-DOMEN/api/podrska/prijave?token=$lozinka"
}
[IO.File]::WriteAllText((Join-Path $Koren ".env"), $env_tekst, (New-Object Text.UTF8Encoding($false)))
New-Item -ItemType Directory -Force -Path "logs", "backup" | Out-Null

# ---------------------------------------------------------------- 3. Windows servis (NSSM)
Korak "3/5 Windows servis '$Servis'"
$nssm = Get-Command nssm -ErrorAction SilentlyContinue
if (-not $nssm) {
    Write-Host "Instaliram NSSM (upravljač servisa) preko winget-a..."
    winget install --id NSSM.NSSM -e --silent --accept-source-agreements --accept-package-agreements | Out-Null
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
    $nssm = Get-Command nssm -ErrorAction SilentlyContinue
}
if (-not $nssm) { Greska "NSSM nije pronađen. Instalirajte ga ručno sa https://nssm.cc/download i dodajte nssm.exe u PATH." }
$nssm = $nssm.Source

if (Get-Service $Servis -ErrorAction SilentlyContinue) {
    & $nssm stop $Servis | Out-Null
} else {
    & $nssm install $Servis $Python "server.py" | Out-Null
}
& $nssm set $Servis Application $Python | Out-Null
& $nssm set $Servis AppParameters "server.py" | Out-Null
& $nssm set $Servis AppDirectory $Koren | Out-Null
& $nssm set $Servis DisplayName "Solarni kalkulator" | Out-Null
& $nssm set $Servis Description "Solarni kalkulator za Crnu Goru (Flask + Waitress), port $Port" | Out-Null
& $nssm set $Servis Start SERVICE_AUTO_START | Out-Null
& $nssm set $Servis AppEnvironmentExtra "PORT=$Port" "PYTHONIOENCODING=utf-8" | Out-Null
& $nssm set $Servis AppStdout (Join-Path $Koren "logs\servis.log") | Out-Null
& $nssm set $Servis AppStderr (Join-Path $Koren "logs\servis.log") | Out-Null
& $nssm set $Servis AppRotateFiles 1 | Out-Null
& $nssm set $Servis AppRotateBytes 10485760 | Out-Null
& $nssm set $Servis AppExit Default Restart | Out-Null
& $nssm set $Servis AppRestartDelay 5000 | Out-Null
& $nssm start $Servis | Out-Null

# ---------------------------------------------------------------- 4. dnevna rezervna kopija baze
Korak "4/5 Dnevna rezervna kopija baze (03:00)"
$akcija = New-ScheduledTaskAction -Execute $Python -Argument "deploy\rezervna_kopija.py" -WorkingDirectory $Koren
$okidac = New-ScheduledTaskTrigger -Daily -At 3am
Register-ScheduledTask -TaskName "$Servis-RezervnaKopija" -Action $akcija -Trigger $okidac `
    -User "SYSTEM" -RunLevel Highest -Force | Out-Null
Write-Host "Kopije se čuvaju u folderu backup (posljednjih 30)."

# ---------------------------------------------------------------- 5. provjera
Korak "5/5 Provjera"
$radi = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 2
    try {
        $odg = Invoke-WebRequest "http://127.0.0.1:$Port/" -UseBasicParsing -TimeoutSec 5
        if ($odg.StatusCode -eq 200) { $radi = $true; break }
    } catch { }
}
if (-not $radi) { Greska "Aplikacija ne odgovara na portu $Port. Pogledajte logs\servis.log." }
Write-Host "Aplikacija radi na http://127.0.0.1:$Port (servis '$Servis', automatsko pokretanje)." -ForegroundColor Green
Write-Host "Sljedeći korak: Cloudflare Tunnel do http://localhost:$Port (deploy\windows\UPUTSTVO.md, korak 4)."
