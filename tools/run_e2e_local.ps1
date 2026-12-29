<#
.SYNOPSIS
  ALTA end-to-end LOOPBACK harness (workstream cc-7). Starts the local gateway +
  DS with wire logging, prints the exact manual steps to drive the user's OWN
  client against the local gateway for the GO path, and collects+REDACTS the
  run's logs. Loopback (127.0.0.1) only -- never contacts any live host.

.DESCRIPTION
  Owns ONLY: alta-local-server/tools/run_e2e_local.ps1 and
  project-status/old/run-and-tools/E2E_HARNESS_STATUS_20261220.md. Does NOT touch tools/run_integration.ps1
  (the lead's). Windows PowerShell 5.1 safe.

  This harness never contacts, probes, resolves or scans gw.alta.k10a.dev, Epic/
  EOS, Steam or any non-loopback host. It starts local processes, reads local log
  files, queries LOCAL socket tables, and (in -SelfTest) sends ONE datagram to
  127.0.0.1:7777. It never applies the exe patch -- it only PRINTS the documented
  reversible steps and the backup reminder; applying them is the lead's call,
  gated on GATE_ANALYSIS.md's STOP/GO verdict.

.PARAMETER SelfTest
  Non-interactive: start/reuse servers, confirm bind, fire a synthetic loopback
  datagram, confirm a DS wire-log line, collect logs, exit. No GUI.

.PARAMETER NoClient
  Start servers + print the manual GO-path steps, but do not launch the client.

.PARAMETER TimeoutSec
  Seconds to wait for a bind line / the synthetic wire line.

.EXAMPLE
  .\tools\run_e2e_local.ps1 -SelfTest
  .\tools\run_e2e_local.ps1            # servers up, GO-path steps, launches client, waits for Ctrl+C
#>
[CmdletBinding()]
param(
    [switch]$SelfTest,
    [switch]$NoClient,
    [int]$TimeoutSec = 12
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# --- paths ------------------------------------------------------------------
$ToolsDir  = $PSScriptRoot
$ServerDir = Split-Path $ToolsDir -Parent                 # alta-local-server
$RepoRoot  = Split-Path $ServerDir -Parent                # repo root
$Py        = Join-Path $ServerDir ".venv\Scripts\python.exe"
$LogsDir   = Join-Path $ServerDir "logs"
$LastRun   = Join-Path $RepoRoot "emulator_out\integration\last_e2e"
$GameAlta  = Join-Path $RepoRoot "The Legend of California Playtest\The Legend of California Playtest\Alta"
$ClientLog = Join-Path $GameAlta "Saved\Logs\Alta.log"
$ClientExe = Join-Path $GameAlta "Binaries\Win64\AltaClient-Win64-Test.exe"
$ClientIni = Join-Path $GameAlta "Saved\Config\WindowsClient\Engine.ini"
$Launcher  = Join-Path $ToolsDir "run_alta_verbose.bat"   # workstream A
$GateDoc   = Join-Path $RepoRoot "emulator_out\build\GATE_ANALYSIS.md"   # cc-3 verdict (STOP/GO)

$Stamp     = Get-Date -Format "yyyyMMdd-HHmmss"
$GwOut     = Join-Path $LogsDir "e2e-gateway-$Stamp.out"
$GwErr     = Join-Path $LogsDir "e2e-gateway-$Stamp.log"   # python logging -> stderr
$DsOut     = Join-Path $LogsDir "e2e-ds-$Stamp.out"
$DsErr     = Join-Path $LogsDir "e2e-ds-$Stamp.log"

if ($SelfTest) { $NoClient = $true }
$script:Started = @()

# --- helpers ----------------------------------------------------------------
function Say([string]$m) { Write-Host "[e2e] $m" }

function Test-TcpListening([int]$port) {
    try { return [bool](Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction Stop) } catch { return $false }
}
function Test-UdpBound([int]$port) {
    try { return [bool](Get-NetUDPEndpoint -LocalPort $port -ErrorAction Stop) } catch { return $false }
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
    $bytes = [System.Text.Encoding]::ASCII.GetBytes("ALTA-E2E-SELFTEST")
    $udp = New-Object System.Net.Sockets.UdpClient
    try { [void]$udp.Send($bytes, $bytes.Length, "127.0.0.1", $port) } finally { $udp.Close() }
    Say "sent synthetic loopback datagram ($($bytes.Length) B) to 127.0.0.1:$port"
}

function Redact-Text([string]$text) {
    if (-not $text) { return $text }
    $text = [regex]::Replace($text, '(?i)(EncryptionToken|token|secret|clientsecret|encryptionkey|authorization|bearer|puid|productuserid|epicaccountid|password|apikey|api_key|idtoken|id_token)(["'':=\s]+)\S+', '$1$2<REDACTED>')
    $text = $text -replace 'local-dev-token', '<REDACTED>'
    $text = [regex]::Replace($text, '\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b', {
        param($m) $ip = $m.Groups[1].Value
        if ($ip -eq '127.0.0.1' -or $ip -eq '0.0.0.0') { return $ip } else { return '<REDACTED-IP>' } })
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
    foreach ($pair in @(@($GwErr,"e2e-gateway-$Stamp.log"), @($GwOut,"e2e-gateway-$Stamp.stdout.log"),
                        @($DsErr,"e2e-ds-$Stamp.log"), @($DsOut,"e2e-ds-$Stamp.stdout.log"))) {
        $d = Copy-Redacted $pair[0] $pair[1]; if ($d) { $collected += $d }
    }
    # Wire JSONL sinks (gateway + DS), newest few.
    foreach ($glob in @("gateway-*.jsonl","wire-*.jsonl")) {
        Get-ChildItem -Path $LogsDir -Filter $glob -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending | Select-Object -First 3 | ForEach-Object {
                $d = Copy-Redacted $_.FullName $_.Name; if ($d) { $collected += $d } }
    }
    $d = Copy-Redacted $ClientLog "Alta.log.tail.txt" 500; if ($d) { $collected += $d }
    if ($collected.Count -gt 0) { Say "collected:"; $collected | ForEach-Object { Write-Host "    $_" } }
    else { Say "no logs found to collect yet." }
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
        Say "gateway already listening on 127.0.0.1:5100 -- reusing it (not started by me)"; $gwOk = $true
    } else {
        Start-Server "gateway" @("-m","gateway") $GwOut $GwErr | Out-Null
        $line = Wait-ForPattern @($GwErr,$GwOut) "ws-proto gateway on ws://127\.0\.0\.1:5100" $TimeoutSec
        if ($line) { $gwOk = $true; Say "gateway bound: $line" }
        else       { Say "WARN: no gateway bind line within ${TimeoutSec}s (see $GwErr)" }
    }

    # --- DS (udp 127.0.0.1:7777) -------------------------------------------
    if (Test-UdpBound 7777) {
        Say "DS already bound on udp 127.0.0.1:7777 -- reusing it (not started by me)"; $dsOk = $true
    } else {
        Start-Server "ds" @("-m","ds") $DsOut $DsErr | Out-Null
        $line = Wait-ForPattern @($DsErr,$DsOut) "DS listening on udp://127\.0\.0\.1:7777" $TimeoutSec
        if ($line) { $dsOk = $true; Say "DS bound: $line" }
        else       { Say "WARN: no DS bind line within ${TimeoutSec}s (see $DsErr)" }
    }

    # --- synthetic wire check (non-interactive) ----------------------------
    if ($dsOk -and ($script:Started | Where-Object { $_.Name -eq "ds" })) {
        Start-Sleep -Milliseconds 400
        Send-SyntheticPacket 7777
        $line = Wait-ForPattern @($DsErr,$DsOut) "from 127\.0\.0\.1:" $TimeoutSec
        if ($line) { $wireOk = $true; Say "WIRE LOG OK -- DS recorded the loopback packet: $line" }
        else       { Say "WARN: synthetic packet not seen in DS wire log (see $DsErr)" }
    } elseif ($dsOk) {
        Say "DS was reused (another owner) -- skipping synthetic check so its log is left alone"
    }

    Write-Host ""
    Say "=== status ==="
    Say ("gateway bind : {0}" -f ($(if($gwOk){"OK"}else{"FAIL"})))
    Say ("DS bind      : {0}" -f ($(if($dsOk){"OK"}else{"FAIL"})))
    Say ("wire log     : {0}" -f ($(if($wireOk){"OK (synthetic loopback packet logged)"}elseif($dsOk){"not re-tested (DS reused)"}else{"NOT CONFIRMED"})))
    Write-Host ""

    if ($SelfTest) { Say "self-test complete; stopping."; }
    else {
        if (-not $NoClient) {
            if (Test-Path $Launcher) {
                Say "launching client via $Launcher (warm-up ~55s to AltaShell)"
                Start-Process -FilePath $Launcher -WorkingDirectory $ToolsDir | Out-Null
            } else {
                Say "client launcher not found: $Launcher (workstream A). Launch manually or use -NoClient."
            }
        }

        # --- manual GO-path steps (loopback; gated on GATE_ANALYSIS.md) -----
        $gateVerdict = $(if (Test-Path $GateDoc) { "present -- follow its STOP/GO verdict + exact steps" } else { "NOT PUBLISHED YET (cc-3) -- GO path is PENDING until it lands" })
        Write-Host ""
        Say "=== MANUAL GO-PATH STEPS (loopback only; do NOT contact any live host) ==="
        Write-Host "  GATE_ANALYSIS.md: $gateVerdict"
        Write-Host "    ($GateDoc)"
        Write-Host ""
        Write-Host "  1. BACK UP the client exe FIRST (reversible; no re-signing, no redistribution):"
        Write-Host "       copy `"$ClientExe`" `"$ClientExe.bak`""
        Write-Host "  2. Apply the documented REVERSIBLE change from GATE_ANALYSIS.md so the client"
        Write-Host "     proceeds on LOCAL identity accepted by OUR gateway (branch-flip/hook or"
        Write-Host "     online-subsystem/config). This script does NOT apply it -- the lead applies"
        Write-Host "     it on the backup once GATE_ANALYSIS.md's verdict is GO. If that verdict is"
        Write-Host "     that a live Epic-validated token is required with NO local substitute, STOP:"
        Write-Host "     the GO path is a dead-end and only the mock/NULL-subsystem path remains."
        Write-Host "  3. Point the client's gateway at the local one (client Engine.ini; back it up too):"
        Write-Host "       [/Script/AltaGame.AltaOnlineConfig]"
        Write-Host "       GatewayUrl=ws://127.0.0.1:5100/ws-proto"
        Write-Host "     ($ClientIni)"
        Write-Host "  4. Launch the client: tools\run_alta_verbose.bat (workstream A)."
        Write-Host "  5. WATCH the two loopback signals:"
        Write-Host "       - gateway log: a 'recv auth (request_id=...)' line = the client's"
        Write-Host "         ClientAuthRequest reached OUR gateway, and 'advertising server' = the"
        Write-Host "         Local entry is offered to the browser."
        Write-Host "       - DS log ($DsErr): '#N from 127.0.0.1:...' = the join handshake packets."
        Write-Host "     Both sides logging the same exchange is the end-to-end proof."
        Write-Host ""
        Say "servers are running on loopback. Press Ctrl+C to stop and collect logs."
        while ($true) { Start-Sleep -Seconds 1 }
    }
}
finally {
    Write-Host ""
    Stop-Started
    Collect-Logs
    Say "done. Re-run safely any time (idempotent, loopback only)."
}
