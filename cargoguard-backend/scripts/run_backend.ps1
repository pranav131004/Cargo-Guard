<#
Start the CargoGuard backend after checking everything it needs.

    powershell -ExecutionPolicy Bypass -File "C:\Cargo Guard\cargoguard-backend\scripts\run_backend.ps1"

Checks, in order, and stops with a plain message if one fails:
  1. the virtual environment (.venv) and the .env file exist
  2. no other backend is already using port 8000
  3. this computer can look up and reach the Supabase database (internet / DNS)
Then it prints this computer's network address for the ESP32 (API_BASE_URL)
and starts:  uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

It never prints passwords or keys: only the database host name.
#>
param([int]$Port = 8000)

$ErrorActionPreference = 'Continue'
function Ok($t)   { Write-Host "  OK   $t" -ForegroundColor Green }
function Fail($t) { Write-Host "  STOP $t" -ForegroundColor Red }

$backend = Split-Path -Parent $PSScriptRoot
Set-Location $backend
Write-Host "CargoGuard backend start ($backend)" -ForegroundColor Cyan

# 1. Virtual environment and .env
$py = Join-Path $backend '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) {
    Fail "No virtual environment (.venv). Create it once:"
    Write-Host "       python -m venv .venv"
    Write-Host "       .\.venv\Scripts\pip install -r requirements.txt"
    exit 1
}
Ok "virtual environment found"
if (-not (Test-Path (Join-Path $backend '.env'))) {
    Fail "No .env file. Copy .env.example to .env and fill in your own values."
    exit 1
}
Ok ".env found"

# 2. Port free (only one backend at a time)
$busy = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
if ($busy.Count -gt 0) {
    $ids = ($busy | Select-Object -ExpandProperty OwningProcess -Unique) -join ', '
    Fail "Port $Port is already in use (PID $ids): a backend is probably still running."
    Write-Host "       Close that terminal, or see: scripts\diagnose_db_connections.ps1"
    exit 1
}
Ok "port $Port is free"

# 3. Internet / DNS / Supabase reachable
$lines = @(& $py -c "from urllib.parse import urlparse; from app.core.config import settings; u = urlparse(settings.database_url); print(u.hostname or ''); print(u.port or 5432)" 2>$null)
if ($LASTEXITCODE -ne 0 -or $lines.Count -lt 2 -or -not $lines[0]) {
    Fail "Could not read DATABASE_URL from .env (or a required setting is missing)."
    exit 1
}
$dbHost = $lines[0].Trim(); $dbPort = [int]$lines[1]
if ($dbHost -in @('localhost', '127.0.0.1')) {
    Ok "database is local ($dbHost)"
} else {
    try {
        Resolve-DnsName $dbHost -ErrorAction Stop | Out-Null
        Ok "database address found ($dbHost)"
    } catch {
        Fail "This computer cannot look up $dbHost : no internet, or a DNS problem."
        Write-Host "       Connect to a working Wi-Fi / hotspot, then run:  ipconfig /flushdns"
        Write-Host "       and start this script again."
        exit 1
    }
    $tcp = Test-NetConnection $dbHost -Port $dbPort -WarningAction SilentlyContinue
    if (-not $tcp.TcpTestSucceeded) {
        Fail "The database port $dbPort on $dbHost cannot be reached (network or firewall blocks it)."
        Write-Host "       Try another network (for example a phone hotspot)."
        exit 1
    }
    Ok "database port $dbPort reachable"
}

# 4. Address for the ESP32
$ips = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
    Select-Object -ExpandProperty IPAddress)
if ($ips.Count -gt 0) {
    foreach ($ip in $ips) { Write-Host "  ESP32 API_BASE_URL (same Wi-Fi as this computer):  http://$($ip):$Port" -ForegroundColor Yellow }
} else {
    Write-Host "  No network address found for the ESP32 (is Wi-Fi on?)" -ForegroundColor Yellow
}

# 5. Start
Write-Host ""
Write-Host "Starting the backend on http://0.0.0.0:$Port  (Ctrl+C to stop)" -ForegroundColor Cyan
& $py -m uvicorn app.main:app --host 0.0.0.0 --port $Port --reload
