<#
  Uključuje (ili sa -Iskljuci isključuje) automatsko ažuriranje sa GitHub-a svakih 15 minuta.
  Pokretanje kao Administrator, iz foldera projekta:
      powershell -ExecutionPolicy Bypass -File deploy\windows\auto_azuriranje_zadatak.ps1
      powershell -ExecutionPolicy Bypass -File deploy\windows\auto_azuriranje_zadatak.ps1 -Iskljuci
#>
param([switch]$Iskljuci)
$ErrorActionPreference = "Stop"
$Zadatak = "SolarniKalkulator-AutoAzuriranje"
$Koren = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { Write-Host "Pokrenite kao Administrator." -ForegroundColor Red; exit 1 }

if ($Iskljuci) {
    Unregister-ScheduledTask -TaskName $Zadatak -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Automatsko ažuriranje je isključeno." -ForegroundColor Yellow
    exit 0
}

$skripta = Join-Path $Koren "deploy\windows\auto_azuriranje.ps1"
$akcija = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$skripta`"" -WorkingDirectory $Koren
$okidac = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 15)
$podesavanja = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 20) `
    -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $Zadatak -Action $akcija -Trigger $okidac -Settings $podesavanja `
    -User "SYSTEM" -RunLevel Highest -Force | Out-Null

Write-Host "Automatsko ažuriranje je uključeno: provjera GitHub-a svakih 15 minuta." -ForegroundColor Green
Write-Host "Dnevnik: $Koren\logs\auto_azuriranje.log"
