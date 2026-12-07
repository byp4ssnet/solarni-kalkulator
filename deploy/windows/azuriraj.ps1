<#
  Solarni kalkulator - ažuriranje na najnoviju verziju sa GitHub-a.

  Pokretanje (PowerShell kao Administrator), iz foldera projekta:
      powershell -ExecutionPolicy Bypass -File deploy\windows\azuriraj.ps1

  Preuzme izmjene (git pull), instalira nove pakete, napravi rezervnu kopiju baze i restartuje servis.
  Fajl .env i baza se ne diraju.
#>
$ErrorActionPreference = "Stop"
$Servis = "SolarniKalkulator"
$Port = 8000
$Koren = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Koren
$Python = Join-Path $Koren ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { Write-Host "Prvo pokrenite deploy\windows\instaliraj.ps1." -ForegroundColor Red; exit 1 }

Write-Host "== Rezervna kopija baze prije ažuriranja" -ForegroundColor Cyan
& $Python deploy\rezervna_kopija.py

Write-Host "== Preuzimanje izmjena" -ForegroundColor Cyan
git pull --ff-only
if ($LASTEXITCODE -ne 0) { Write-Host "git pull nije uspio (lokalne izmjene u fajlovima?)." -ForegroundColor Red; exit 1 }

Write-Host "== Paketi" -ForegroundColor Cyan
& $Python -m pip install --disable-pip-version-check -q -r requirements.txt

Write-Host "== Restart servisa" -ForegroundColor Cyan
nssm restart $Servis | Out-Null
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 2
    try {
        if ((Invoke-WebRequest "http://127.0.0.1:$Port/" -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200) {
            $v = & $Python -c "import config; print(config.VERZIJA)"
            Write-Host "Ažurirano, radi verzija $v." -ForegroundColor Green
            exit 0
        }
    } catch { }
}
Write-Host "Aplikacija ne odgovara poslije restarta. Pogledajte logs\servis.log." -ForegroundColor Red
exit 1
