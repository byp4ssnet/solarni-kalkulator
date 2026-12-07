<#
  Solarni kalkulator - automatsko ažuriranje sa GitHub-a (pokreće ga zakazani zadatak svakih 15 minuta).

  Ako na GitHub-u (origin/main) nema ništa novo, ne radi ništa.
  Ako ima:
    1. rezervna kopija baze,
    2. git pull --ff-only,
    3. paketi (requirements.txt),
    4. testovi (pytest) - ako padnu, vraća prethodnu verziju i NE restartuje servis,
    5. restart servisa i provjera da odgovara - ako ne odgovara, vraća prethodnu verziju i restartuje ponovo.
  Ako u folderu postoje lokalne izmjene praćenih fajlova, ne radi ništa (da ih ne pregazi).
  Sve se bilježi u logs\auto_azuriranje.log.

  Uključivanje / isključivanje: deploy\windows\auto_azuriranje_zadatak.ps1 (ili ukljuci_auto_azuriranje.bat).
#>
# "Continue": u Windows PowerShell 5.1 bi "Stop" pretvorio svaku poruku git-a/pip-a na stderr u prekid skripte.
# Greške se provjeravaju preko $LASTEXITCODE i -ErrorAction Stop tamo gdje treba.
$ErrorActionPreference = "Continue"
$Servis = "SolarniKalkulator"
$Port = 8000
$Koren = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Koren
$Python = Join-Path $Koren ".venv\Scripts\python.exe"
$Log = Join-Path $Koren "logs\auto_azuriranje.log"
New-Item -ItemType Directory -Force -Path (Join-Path $Koren "logs") | Out-Null

function Zapisi($tekst) {
    $red = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $tekst
    Add-Content -Path $Log -Value $red -Encoding UTF8
}

# Log ne smije rasti beskonačno: preko 1 MB se prebaci u .old
if ((Test-Path $Log) -and (Get-Item $Log).Length -gt 1MB) { Move-Item $Log "$Log.old" -Force }

$GitExe = @("C:\Program Files\Git\cmd\git.exe", "C:\Program Files (x86)\Git\cmd\git.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $GitExe) { $c = Get-Command git -ErrorAction SilentlyContinue; if ($c) { $GitExe = $c.Source } }
if (-not $GitExe) { Zapisi "GREŠKA: git nije pronađen"; exit 1 }

# Zadatak radi kao SYSTEM, a repo pripada drugom korisniku: safe.directory samo za ovaj poziv
function Git { & $GitExe -c "safe.directory=$($Koren -replace '\\','/')" @args 2>&1 | ForEach-Object { "$_" } }

function Odgovara {
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 2
        try {
            if ((Invoke-WebRequest "http://127.0.0.1:$Port/" -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200) { return $true }
        } catch { }
    }
    return $false
}

function Vrati($stari, $razlog) {
    Zapisi "VRAĆAM na $stari ($razlog)"
    Git reset --hard $stari | Out-Null
    & $Python -m pip install --disable-pip-version-check -q -r requirements.txt 2>&1 | Out-Null
}

try {
    if (-not (Test-Path $Python)) { Zapisi "GREŠKA: nema .venv (prvo instaliraj.ps1)"; exit 1 }

    $fetch = Git fetch --quiet origin main
    if ($LASTEXITCODE -ne 0) { Zapisi "git fetch nije uspio: $($fetch -join ' ')"; exit 1 }

    $stari = (Git rev-parse HEAD | Select-Object -First 1).Trim()
    $novi = (Git rev-parse origin/main | Select-Object -First 1).Trim()
    if ($stari -eq $novi) { exit 0 }  # nema ništa novo - tiho

    $izmjene = Git status --porcelain --untracked-files=no
    if ($izmjene) { Zapisi "PRESKOČENO: lokalne izmjene u fajlovima ($($izmjene -join '; ')). Ažurirajte ručno."; exit 1 }

    $iza = (Git rev-list --count "HEAD..origin/main" | Select-Object -First 1).Trim()
    Zapisi "Nova verzija na GitHub-u: $($stari.Substring(0,7)) -> $($novi.Substring(0,7)) ($iza commit/a)"

    & $Python deploy\rezervna_kopija.py 2>&1 | Out-Null
    Zapisi "Rezervna kopija baze napravljena"

    $pull = Git pull --ff-only --quiet origin main
    if ($LASTEXITCODE -ne 0) { Zapisi "git pull nije uspio: $($pull -join ' ')"; exit 1 }

    & $Python -m pip install --disable-pip-version-check -q -r requirements.txt 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Vrati $stari "pip install nije uspio"; exit 1 }

    & $Python -c "import pytest" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $testovi = & $Python -m pytest -q -p no:cacheprovider 2>&1 | ForEach-Object { "$_" }
        if ($LASTEXITCODE -ne 0) {
            Vrati $stari "testovi nisu prošli: $(($testovi | Select-Object -Last 3) -join ' | ')"
            exit 1
        }
        Zapisi "Testovi: $(($testovi | Select-Object -Last 1))"
    } else {
        Zapisi "pytest nije instaliran - testovi preskočeni"
    }

    Restart-Service $Servis -ErrorAction Stop
    if (Odgovara) {
        $v = & $Python -c "import config; print(config.VERZIJA)" 2>$null
        Zapisi "OK: ažurirano na $($novi.Substring(0,7)), verzija $v, servis radi"
        exit 0
    }

    Vrati $stari "aplikacija ne odgovara poslije restarta"
    Restart-Service $Servis -ErrorAction Stop
    if (Odgovara) { Zapisi "Prethodna verzija vraćena i radi" } else { Zapisi "GREŠKA: ni prethodna verzija ne odgovara - pogledati logs\servis.log" }
    exit 1
} catch {
    Zapisi "GREŠKA: $($_.Exception.Message)"
    exit 1
}
