<#
CargoGuard: who is holding the Supabase database connections?

Read-only by default. It does NOT read .env and prints no passwords.
Run from anywhere in PowerShell:

    powershell -ExecutionPolicy Bypass -File "C:\Cargo Guard\cargoguard-backend\scripts\diagnose_db_connections.ps1"

It shows:
  1. every backend (uvicorn) Python process, its parent and start time
  2. which process is serving port 8000 (the backend the browser talks to)
  3. every TCP connection from THIS laptop to Supabase (ports 5432 and 6543),
     per process
  4. which backend processes are leftovers (not part of the backend serving port 8000)

To stop ONLY those leftover backend processes afterwards:

    powershell -ExecutionPolicy Bypass -File "C:\Cargo Guard\cargoguard-backend\scripts\diagnose_db_connections.ps1" -StopLeftovers

It never stops the backend serving port 8000, and stops nothing if two
backends are serving port 8000 at once (it reports that instead).
#>
param([switch]$StopLeftovers)

$ErrorActionPreference = 'Continue'
function Section($title) { Write-Host ""; Write-Host "== $title" -ForegroundColor Cyan }

$all = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe' OR Name='uvicorn.exe'")
$byId = @{}
foreach ($p in $all) { $byId[[int]$p.ProcessId] = $p }
# Supabase connections from this laptop (read once, used below)
$db = @(Get-NetTCPConnection -RemotePort 5432, 6543 -State Established -ErrorAction SilentlyContinue)
$dbPids = @($db | Select-Object -ExpandProperty OwningProcess -Unique)

# Backend processes: uvicorn, anything run from the CargoGuard folder, or a
# Python process holding a Supabase connection. Unrelated Python programs
# are never counted (and never stopped).
$backend = @($all | Where-Object {
    ([string]$_.CommandLine -match 'uvicorn|Cargo Guard') -or ($dbPids -contains $_.ProcessId)
})

function Get-Tree([int]$root) {
    # The process, its python/uvicorn ancestors and all its descendants
    $set = New-Object 'System.Collections.Generic.HashSet[int]'
    [void]$set.Add($root)
    $changed = $true
    while ($changed) {
        $changed = $false
        foreach ($p in $all) {
            if ($set.Contains([int]$p.ParentProcessId) -and $set.Add([int]$p.ProcessId)) { $changed = $true }
        }
    }
    $cur = $root
    while ($byId.ContainsKey($cur)) {
        $parent = [int]$byId[$cur].ParentProcessId
        if (-not $byId.ContainsKey($parent)) { break }
        if (-not $set.Add($parent)) { break }
        $cur = $parent
    }
    return ,$set
}

# 1. Backend processes
Section "1. Backend (uvicorn) Python processes"
if ($backend.Count -eq 0) {
    Write-Host "None running"
} else {
    foreach ($p in ($backend | Sort-Object CreationDate)) {
        $gone = ""
        if (-not $byId.ContainsKey([int]$p.ParentProcessId)) { $gone = " (parent not a python process / gone)" }
        $cmd = [string]$p.CommandLine
        if ($cmd.Length -gt 100) { $cmd = $cmd.Substring(0, 100) + "..." }
        Write-Host ("PID {0,-7} parent {1,-7} started {2}{3}" -f $p.ProcessId, $p.ParentProcessId, $p.CreationDate.ToString("dd MMM HH:mm:ss"), $gone)
        Write-Host ("      {0}" -f $cmd)
    }
}

# 2. Port 8000
Section "2. Process serving port 8000"
$listenPids = @(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique)
if ($listenPids.Count -eq 0) {
    Write-Host "Nothing is listening on port 8000: the backend is not running"
} else {
    foreach ($id in $listenPids) {
        $name = (Get-Process -Id $id -ErrorAction SilentlyContinue).ProcessName
        Write-Host ("PID {0} ({1})" -f $id, $name)
    }
}

# 3. Connections to Supabase from this laptop
Section "3. Connections from this laptop to Supabase (ports 5432 / 6543)"
if ($db.Count -eq 0) {
    Write-Host "None"
} else {
    foreach ($g in ($db | Group-Object OwningProcess | Sort-Object Count -Descending)) {
        $id = [int]$g.Name
        $name = (Get-Process -Id $id -ErrorAction SilentlyContinue).ProcessName
        $ports = ($g.Group | Select-Object -ExpandProperty RemotePort -Unique) -join ","
        Write-Host ("PID {0,-7} {1,-10} {2,2} connection(s) to port {3}" -f $id, $name, $g.Count, $ports)
    }
}
$laptopTotal = $db.Count
Write-Host ("Total from this laptop: {0}" -f $laptopTotal)

# 4. Leftovers
Section "4. Assessment"
$current = New-Object 'System.Collections.Generic.HashSet[int]'
foreach ($id in $listenPids) { foreach ($x in (Get-Tree ([int]$id))) { [void]$current.Add($x) } }
$leftovers = @($backend | Where-Object { -not $current.Contains([int]$_.ProcessId) })

if ($listenPids.Count -gt 1) {
    Write-Host "More than one process is serving port 8000: two backends are running. Close one terminal." -ForegroundColor Yellow
}
if ($leftovers.Count -gt 0) {
    $leftDb = @($db | Where-Object { $ids = $leftovers.ProcessId; $ids -contains $_.OwningProcess }).Count
    Write-Host ("{0} leftover backend process(es) not serving port 8000: PID {1}; holding {2} Supabase connection(s)" -f `
        $leftovers.Count, (($leftovers.ProcessId) -join ", "), $leftDb) -ForegroundColor Yellow
} else {
    Write-Host "No leftover backend processes"
}
if ($laptopTotal -ge 15) {
    Write-Host "This laptop alone holds 15 or more Supabase connections: the cause is on this laptop." -ForegroundColor Yellow
} elseif ($laptopTotal -gt 10) {
    Write-Host "This laptop holds more than the backend's limit of 10: something besides one backend is connected." -ForegroundColor Yellow
} else {
    Write-Host ("This laptop holds {0} connection(s), within the backend's limit of 10." -f $laptopTotal)
    Write-Host "If Supabase still reports 'max clients reached', the other connections come from outside this laptop" `
        "(another computer or app using the same Supabase project)."
}

if ($StopLeftovers) {
    Section "Stopping leftover backend processes"
    if ($listenPids.Count -gt 1) {
        Write-Host "Not stopping anything: two backends are serving port 8000. Close one terminal instead."
    } elseif ($leftovers.Count -eq 0) {
        Write-Host "Nothing to stop"
    } else {
        foreach ($p in $leftovers) {
            Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
            Write-Host ("Stopped PID {0}" -f $p.ProcessId)
        }
    }
}
