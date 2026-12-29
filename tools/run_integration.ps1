<#
.SYNOPSIS
  Alta local-server integration run: start the local gateway + DS with wire
  logging, (optionally) launch the user's own client, verify a loopback packet
  produces a wire-log line, print the manual browser/join steps, then collect
  and REDACT the run's logs into emulator_out/integration/last_run/.

.DESCRIPTION
  Workstream INTEGRATION (claude-code-7). Owns: this file and
  project-status/old/run-and-tools/INTEGRATION_HARNESS_STATUS_20261220.md only.

  LOOPBACK ONLY (127.0.0.1). This script never contacts, probes, resolves or
  scans any live host. It starts local processes, sends one synthetic datagram
  to 127.0.0.1:7777, reads local log files, and queries LOCAL socket tables.

  Idempotent: if a port is already bound it reuses that server instead of
  starting (and never stops a server it did not start). Clean Ctrl+C: the
  finally block stops only the processes this run started and still collects
  logs.

.PARAMETER NoClient
  Do not launch the GUI client. Runs the fully non-interactive path only
  (start servers, confirm bind, synthetic wire-log check, collect logs).

.PARAMETER SelfTest
  Non-interactive: start servers (if needed), confirm bind, send the synthetic
  loopback packet, confirm the wire log recorded it, collect logs, then stop
  and exit. Implies -NoClient. This is the CI/automation path.

.PARAMETER TimeoutSec
  How long to wait for a server bind line / the synthetic wire line.

.EXAMPLE
  .\tools\run_integration.ps1 -SelfTest
  .\tools\run_integration.ps1            # full run, launches the client, waits for Ctrl+C
  .\tools\run_integration.ps1 -NoClient  # servers up + manual steps, no client
#>
[CmdletBinding()]
param(
    [switch]$NoClient,
    [switch]$SelfTest,
    [int]$TimeoutSec = 12
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# --- paths (resolved from this script's location) ---------------------------
$ToolsDir  = $PSScriptRoot
$ServerDir = Split-Path $ToolsDir -Parent                 # alta-local-server
$RepoRoot  = Split-Path $ServerDir -Parent                # repo root
$Py        = Join-Path $ServerDir ".venv\Scripts\python.exe"
$LogsDir   = Join-Path $ServerDir "logs"
$LastRun   = Join-Path $RepoRoot "emulator_out\integration\last_run"
$GameAlta  = Join-Path $RepoRoot "The Legend of California Playtest\The Legend of California Playtest\Alta"
$ClientLog = Join-Path $GameAlta "Saved\Logs\Alta.log"
$Launcher  = Join-Path $ToolsDir "run_alta_verbose.bat"   # workstream A's deliverable

$Stamp     = Get-Date -Format "yyyyMMdd-HHmmss"
$GwOut     = Join-Path $LogsDir "gateway-$Stamp.log"      # stdout
$GwErr     = Join-Path $LogsDir "gateway-$Stamp.err"      # stderr (python logging writes here)
$DsOut     = Join-Path $LogsDir "wire-ds-$Stamp.log"
$DsErr     = Join-Path $LogsDir "wire-ds-$Stamp.err"

if ($SelfTest) { $NoClient = $true }

$script:Started = @()   # processes WE started (only these get stopped)

# --- helpers ----------------------------------------------------------------
function Say([string]$m) { Write-Host "[integration] $m" }

function Test-TcpListening([int]$port) {
    try { return [bool](Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction Stop) }
    catch { return $false }
}
function Test-UdpBound([int]$port) {
    try { return [bool](Get-NetUDPEndpoint -LocalPort $port -ErrorAction Stop) }
    catch { return $false }
}

function Start-Server([string]$name, [string[]]$pyArgs, [string]$outFile, [string]$errFile) {
    Say "starting $name : python $($pyArgs -join ' ')"
    $p = Start-Process -FilePath $Py -ArgumentList $pyArgs -WorkingDirectory $ServerDir `
                       -RedirectStandardOutput $outFile -RedirectStandardError $errFile `
                       -PassThru -WindowStyle Hidden
    $script:Started += [pscustomobject]@{ Name = $name; Proc = $p }
    return $p
}

function Wait-ForPattern([string[]]$files, [string]$pattern, [int]$timeout) {
    $deadline = (Get-Date).AddSeconds($timeout)
    while ((Get-Date) -lt $deadline) {
        foreach ($f in $files) {
            if (Test-Path $f) {
                $hit = Select-String -Path $f -Pattern $pattern -ErrorAction SilentlyContinue | Select-Object -First 1
                if ($hit) { return $hit.Line }
            }
        }
        Start-Sleep -Milliseconds 300
    }
    return $null
}

function Send-SyntheticPacket([int]$port) {
    # One loopback datagram so the DS wire log produces a line even with no GUI.
    # Loopback only: destination is hard-wired to 127.0.0.1.
    $bytes = [System.Text.Encoding]::ASCII.GetBytes("ALTA-LOOPBACK-SELFTEST")
    $udp = New-Object System.Net.Sockets.UdpClient
    try { [void]$udp.Send($bytes, $bytes.Length, "127.0.0.1", $port) }
    finally { $udp.Close() }
    Say "sent synthetic loopback datagram ($($bytes.Length) B) to 127.0.0.1:$port"
}

function Redact-Text([string]$text) {
    if (-not $text) { return $text }
    # Tokens / secrets / ids (keep the key name, drop the value).
    $text = [regex]::Replace($text, '(?i)(EncryptionToken|token|secret|clientsecret|encryptionkey|authorization|bearer|puid|password|apikey|api_key)(["'':=\s]+)\S+', '$1$2<REDACTED>')
    $text = $text -replace 'local-dev-token', '<REDACTED>'
    # IPv4 addresses, but keep loopback / wildcard so the loopback story stays readable.
    $text = [regex]::Replace($text, '\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b', {
        param($m)
        $ip = $m.Groups[1].Value
        if ($ip -eq '127.0.0.1' -or $ip -eq '0.0.0.0') { return $ip } else { return '<REDACTED-IP>' }
    })
    # Long hex blobs (>=24 hex chars) are likely keys/epochs/hashes.
    $text = [regex]::Replace($text, '\b[0-9a-fA-F]{24,}\b', '<REDACTED-HEX>')
    return $text
}

function Copy-Redacted([string]$src, [string]$dstName, [int]$tail = 0) {
    if (-not (Test-Path $src)) { return $null }
    $dst = Join-Path $LastRun $dstName
    if ($tail -gt 0) { $raw = (Get-Content -Path $src -Tail $tail -ErrorAction SilentlyContinue) -join "`r`n" }
    else            { $raw = Get-Content -Path $src -Raw -ErrorAction SilentlyContinue }
    (Redact-Text $raw) | Set-Content -Path $dst -Encoding UTF8
    return $dst
}

function Collect-Logs() {
    Say "collecting + redacting logs into $LastRun"
    New-Item -ItemType Directory -Force -Path $LastRun | Out-Null
    $collected = @()
    # Server stdout/stderr from THIS run.
    foreach ($pair in @(@($GwErr,"gateway-$Stamp.log"), @($GwOut,"gateway-$Stamp.stdout.log"),
                        @($DsErr,"wire-ds-$Stamp.log"), @($DsOut,"wire-ds-$Stamp.stdout.log"))) {
        $d = Copy-Redacted $pair[0] $pair[1]
        if ($d) { $collected += $d }
    }
    # Any wire/gateway JSONL (workstream B/D deliverables), newest few.
    Get-ChildItem -Path $LogsDir -Filter "wire-*.jsonl" -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 3 | ForEach-Object {
            $d = Copy-Redacted $_.FullName $_.Name; if ($d) { $collected += $d } }
    Get-ChildItem -Path $LogsDir -Filter "gateway-*.jsonl" -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 3 | ForEach-Object {
            $d = Copy-Redacted $_.FullName $_.Name; if ($d) { $collected += $d } }
    # Optional C hook log.
    $d = Copy-Redacted (Join-Path $LogsDir "wire_client.log") "wire_client.log"
    if ($d) { $collected += $d }
    # Client log tail (never the whole thing; redacted).
    $d = Copy-Redacted $ClientLog "Alta.log.tail.txt" 500
    if ($d) { $collected += $d }

    if ($collected.Count -gt 0) {
        Say "collected:"
        $collected | ForEach-Object { Write-Host "    $_" }
    } else {
        Say "no logs found to collect yet."
    }
}

function Stop-Started() {
    foreach ($s in $script:Started) {
        if ($s.Proc -and -not $s.Proc.HasExited) {
            Say "stopping $($s.Name) (pid $($s.Proc.Id))"
            try { Stop-Process -Id $s.Proc.Id -Force -ErrorAction SilentlyContinue } catch {}
        }
    }
}

# --- preflight --------------------------------------------------------------
if (-not (Test-Path $Py)) {
    Say "venv python not found at $Py"
    Say "create it:  python -m venv .venv  (from $ServerDir), then pip install -r requirements.txt"
    exit 1
}
New-Item -ItemType Directory -Force -Path $LogsDir | Out-Null
New-Item -ItemType Directory -Force -Path $LastRun | Out-Null

$gwOk = $false; $dsOk = $false; $wireOk = $false

try {
    # --- gateway (ws 127.0.0.1:5100) ---------------------------------------
    if (Test-TcpListening 5100) {
        Say "gateway already listening on 127.0.0.1:5100 -- reusing it (not started by me)"
        $gwOk = $true
    } else {
        Start-Server "gateway" @("-m","gateway") $GwOut $GwErr | Out-Null
        $line = Wait-ForPattern @($GwErr,$GwOut) "ws-proto gateway on ws://127\.0\.0\.1:5100" $TimeoutSec
        if ($line) { $gwOk = $true; Say "gateway bound: $line" }
        else       { Say "WARN: did not see gateway bind line within ${TimeoutSec}s (see $GwErr)" }
    }

    # --- DS (udp 127.0.0.1:7777) -------------------------------------------
    if (Test-UdpBound 7777) {
        Say "DS already bound on udp 127.0.0.1:7777 -- reusing it (not started by me)"
        $dsOk = $true
    } else {
        Start-Server "ds" @("-m","ds") $DsOut $DsErr | Out-Null
        $line = Wait-ForPattern @($DsErr,$DsOut) "DS listening on udp://127\.0\.0\.1:7777" $TimeoutSec
        if ($line) { $dsOk = $true; Say "DS bound: $line" }
        else       { Say "WARN: did not see DS bind line within ${TimeoutSec}s (see $DsErr)" }
    }

    # --- synthetic wire-log check (non-interactive proof the log path works) -
    if ($dsOk) {
        Start-Sleep -Milliseconds 400
        Send-SyntheticPacket 7777
        $line = Wait-ForPattern @($DsErr,$DsOut) "from 127\.0\.0\.1:" $TimeoutSec
        if ($line) { $wireOk = $true; Say "WIRE LOG OK -- DS recorded the loopback packet: $line" }
        else       { Say "WARN: synthetic packet not seen in DS wire log (see $DsErr)" }
    }

    Write-Host ""
    Say "=== status ==="
    Say ("gateway bind : {0}" -f ($(if($gwOk){"OK"}else{"FAIL"})))
    Say ("DS bind      : {0}" -f ($(if($dsOk){"OK"}else{"FAIL"})))
    Say ("wire log     : {0}" -f ($(if($wireOk){"OK (synthetic loopback packet logged)"}else{"NOT CONFIRMED"})))
    Write-Host ""

    if ($SelfTest) {
        Say "self-test complete; stopping."
    } else {
        # --- optional GUI client (workstream A's verbose launcher) ----------
        if (-not $NoClient) {
            if (Test-Path $Launcher) {
                Say "launching client via $Launcher (warm-up ~55s to AltaShell)"
                Start-Process -FilePath $Launcher -WorkingDirectory $ToolsDir | Out-Null
            } else {
                Say "client launcher not found: $Launcher"
                Say "  -> workstream A owns it. Launch the client yourself, or re-run with -NoClient."
            }
        }

        # --- manual GUI steps (cannot be scripted in the 55s client) --------
        Write-Host ""
        Say "=== MANUAL STEPS (GUI) ==="
        Write-Host "  1. Wait for the client to reach the main menu (AltaShell, ~55s)."
        Write-Host "  2. Open the in-game Server Browser."
        Write-Host "  3. Confirm a 'Local' entry (name 'Local (offline)', 127.0.0.1:7777)."
        Write-Host "     - If absent: check the gateway log for 'advertising server' and that the"
        Write-Host "       client's Engine.ini points its gateway at ws://127.0.0.1:5100/ws-proto"
        Write-Host "       (workstreams A + D)."
        Write-Host "  4. Select the 'Local' entry and attempt Join."
        Write-Host "  5. Watch both sides: client Alta.log (LogNet/LogAltaNetwork) and the DS wire"
        Write-Host "     log ($DsErr) should show the SAME packets from opposite ends."
        Write-Host ""
        Say "servers are running on loopback. Press Ctrl+C to stop and collect logs."
        while ($true) { Start-Sleep -Seconds 1 }
    }
}
finally {
    Write-Host ""
    Stop-Started
    Collect-Logs
    Say "done. Re-run safely any time (idempotent)."
}
