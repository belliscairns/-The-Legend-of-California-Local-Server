<#
.SYNOPSIS
  ALTA SERVER-BROWSER loopback test runner (workstream: browser-test).
  Brings up the local gateway + DS, proves SERVER-SIDE that the browser's
  server_query/FindSessions response carries exactly one joinable 'Local' row at
  127.0.0.1:7777 that passes the client reject filter, then prints the manual GUI
  steps. Loopback (127.0.0.1) ONLY -- never contacts, probes or resolves any live
  host (Epic/EOS/Steam/gw.alta.k10a.dev). Owner's own copy, personal preservation.

.DESCRIPTION
  Owns ONLY: alta-local-server/tools/run_browser_test.ps1.
  Reuses (does NOT edit) tools/run_end_to_end.ps1 for the client gateway config.
  Windows PowerShell 5.1 safe (no &&, no ternary).

  Order of operations (full run):
    1. Point the client at our gateway  (run_end_to_end.ps1 -SetGatewayOnly)
    2. Start gateway (ws 127.0.0.1:5100) + DS (udp 127.0.0.1:7777) on the venv
    3. SERVER-SIDE PROOF: a loopback ws client sends server_query and asserts the
       response has exactly one 'Local' entry at 127.0.0.1:7777 passing the filter
    4. Print NEXT STEPS for the human GUI browser check
    5. Collect + redact gateway/DS logs into emulator_out/integration/last_browser_test/

.PARAMETER SelfTest
  Non-interactive: run steps 2, 3 and 5 only (NO client-config change, NO GUI
  steps). Exits 0 on PASS (the 'Local' entry proven server-side), 1 otherwise.

.PARAMETER Restore
  Undo the client Engine.ini GatewayUrl change (run_end_to_end.ps1 -RestoreGateway)
  and exit.

.PARAMETER TimeoutSec
  Seconds to wait for a server bind line / the ws proof.

.EXAMPLE
  .\tools\run_browser_test.ps1 -SelfTest
  .\tools\run_browser_test.ps1            # full run: config + servers + proof + GUI steps
  .\tools\run_browser_test.ps1 -Restore   # undo the client gateway config change
#>
[CmdletBinding()]
param(
    [switch]$SelfTest,
    [switch]$Restore,
    [int]$TimeoutSec = 15
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# --- paths ------------------------------------------------------------------
$ToolsDir  = $PSScriptRoot
$ServerDir = Split-Path $ToolsDir -Parent                 # alta-local-server
$RepoRoot  = Split-Path $ServerDir -Parent                # repo root 'Project 1'
$Py        = Join-Path $ServerDir ".venv\Scripts\python.exe"
$LogsDir   = Join-Path $ServerDir "logs"
$E2E       = Join-Path $ToolsDir "run_end_to_end.ps1"
$OutDir    = Join-Path $RepoRoot "emulator_out\integration\last_browser_test"
$GameAlta  = Join-Path $RepoRoot "The Legend of California Playtest\The Legend of California Playtest\Alta"
$ClientIni = Join-Path $GameAlta "Saved\Config\WindowsClient\Engine.ini"
$Launcher  = Join-Path $ToolsDir "run_alta_verbose.bat"
$GateDoc   = Join-Path $RepoRoot "emulator_out\build\GATE_ANALYSIS.md"

$Stamp     = Get-Date -Format "yyyyMMdd-HHmmss"
$GwOut     = Join-Path $LogsDir "browser-gateway-$Stamp.out"
$GwErr     = Join-Path $LogsDir "browser-gateway-$Stamp.log"
$DsOut     = Join-Path $LogsDir "browser-ds-$Stamp.out"
$DsErr     = Join-Path $LogsDir "browser-ds-$Stamp.log"
$ProbeOut  = Join-Path $LogsDir "browser-probe-$Stamp.log"
$ProbePy   = Join-Path $env:TEMP ("alta_ws_browser_probe_{0}.py" -f $Stamp)

$script:Started = @()

function Say([string]$m) { Write-Host "[browser-test] $m" }

# --- -Restore: delegate to run_end_to_end.ps1 and exit ----------------------
if ($Restore) {
    if (-not (Test-Path $E2E)) { Say "run_end_to_end.ps1 not found: $E2E"; exit 1 }
    Say "restoring client gateway config (run_end_to_end.ps1 -RestoreGateway)"
    & $E2E -RestoreGateway
    exit $LASTEXITCODE
}

# --- preflight --------------------------------------------------------------
if (-not (Test-Path $Py)) {
    Say "venv python not found at $Py"
    Say "create it:  python -m venv .venv  (from $ServerDir), then pip install -r requirements.txt"
    exit 1
}
New-Item -ItemType Directory -Force -Path $LogsDir | Out-Null
New-Item -ItemType Directory -Force -Path $OutDir  | Out-Null

# --- helpers ----------------------------------------------------------------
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
    $dst = Join-Path $OutDir $dstName
    if ($tail -gt 0) { $raw = (Get-Content -Path $src -Tail $tail -ErrorAction SilentlyContinue) -join "`r`n" }
    else            { $raw = Get-Content -Path $src -Raw -ErrorAction SilentlyContinue }
    (Redact-Text $raw) | Set-Content -Path $dst -Encoding UTF8
    return $dst
}

function Collect-Logs() {
    Say "collecting + redacting logs into $OutDir"
    New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
    $collected = @()
    foreach ($pair in @(@($GwErr,"gateway-$Stamp.log"), @($GwOut,"gateway-$Stamp.stdout.log"),
                        @($DsErr,"ds-$Stamp.log"), @($DsOut,"ds-$Stamp.stdout.log"),
                        @($ProbeOut,"ws-probe-$Stamp.log"))) {
        $d = Copy-Redacted $pair[0] $pair[1]; if ($d) { $collected += $d }
    }
    foreach ($glob in @("gateway-*.jsonl","wire-*.jsonl")) {
        Get-ChildItem -Path $LogsDir -Filter $glob -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending | Select-Object -First 2 | ForEach-Object {
                $d = Copy-Redacted $_.FullName $_.Name; if ($d) { $collected += $d } }
    }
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

# --- the ws server-side proof (written to a temp .py, run on the venv) -------
# Connects to the RUNNING gateway over loopback ws, sends a server_query
# ClientEnvelope, and asserts the response has exactly one 'Local' entry at
# 127.0.0.1:7777 that passes the client reject filter (non-empty name/address/
# epoch). Prints each entry and PASS/FAIL. Exit 0 = PASS.
$ProbeSource = @'
import asyncio
import sys

server_dir = sys.argv[1]
sys.path.insert(0, server_dir)

import altaproto  # noqa: F401  (puts generated modules on sys.path)
import transport_pb2 as tp
import websockets

URI = "ws://127.0.0.1:5100/ws-proto"


async def main() -> int:
    req = tp.ClientEnvelope(protocol_version=1, request_id=5)
    req.server_query.SetInParent()
    try:
        async with websockets.connect(URI, max_size=None) as ws:
            await ws.send(req.SerializeToString())
            data = await asyncio.wait_for(ws.recv(), timeout=10)
    except Exception as ex:  # noqa: BLE001
        print("FAIL: could not query gateway over loopback ws: %r" % (ex,))
        return 1

    if isinstance(data, str):
        print("FAIL: gateway sent a text frame, expected binary")
        return 1
    env = tp.ServerEnvelope()
    env.ParseFromString(data)
    if env.WhichOneof("payload") != "server_query":
        print("FAIL: unexpected payload %r" % env.WhichOneof("payload"))
        return 1

    servers = list(env.server_query.servers)
    for s in servers:
        epoch = "set" if s.epoch_id_hex else "EMPTY"
        print("ENTRY name=%r address=%r version_hash=%d epoch=%s"
              % (s.server_name, s.server_address, s.version_hash, epoch))

    def passes_filter(s):
        return bool(s.server_name) and bool(s.server_address) and bool(s.epoch_id_hex)

    locals_ = [s for s in servers
               if s.server_name == "Local" and s.server_address == "127.0.0.1:7777"]
    if len(servers) == 1 and len(locals_) == 1 and passes_filter(locals_[0]):
        print("PASS: exactly one 'Local' entry at 127.0.0.1:7777 passes the reject filter")
        return 0
    print("FAIL: expected exactly one 'Local' entry at 127.0.0.1:7777, "
          "got %d servers (%d Local)" % (len(servers), len(locals_)))
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
'@

$gwOk = $false; $dsOk = $false; $proofOk = $false

try {
    # --- Step 1: point the client at our gateway (full run only) -----------
    if (-not $SelfTest) {
        if (-not (Test-Path $E2E)) { throw "run_end_to_end.ps1 not found: $E2E" }
        Say "Step 1: pointing the client at the local gateway (run_end_to_end.ps1 -SetGatewayOnly)"
        & $E2E -SetGatewayOnly
        if ($LASTEXITCODE -ne 0) { Say "WARN: -SetGatewayOnly exited $LASTEXITCODE (continuing)" }
    } else {
        Say "SelfTest: running steps 2,3,5 only (no client-config change, no GUI steps)"
    }

    # --- Step 2: start gateway + DS on loopback ----------------------------
    if (Test-TcpListening 5100) {
        Say "gateway already listening on 127.0.0.1:5100 -- reusing it"; $gwOk = $true
    } else {
        Start-Server "gateway" @("-m","gateway") $GwOut $GwErr | Out-Null
        $line = Wait-ForPattern @($GwErr,$GwOut) "ws-proto gateway on ws://127\.0\.0\.1:5100" $TimeoutSec
        if ($line) { $gwOk = $true; Say "gateway bound: $line" }
        else       { Say "WARN: no gateway bind line within ${TimeoutSec}s (see $GwErr)" }
    }
    if (-not $gwOk -and (Test-TcpListening 5100)) { $gwOk = $true }

    if (Test-UdpBound 7777) {
        Say "DS already bound on udp 127.0.0.1:7777 -- reusing it"; $dsOk = $true
    } else {
        Start-Server "ds" @("-m","ds") $DsOut $DsErr | Out-Null
        $line = Wait-ForPattern @($DsErr,$DsOut) "DS listening on udp://127\.0\.0\.1:7777" $TimeoutSec
        if ($line) { $dsOk = $true; Say "DS bound: $line" }
        else       { Say "WARN: no DS bind line within ${TimeoutSec}s (see $DsErr) -- the server_query proof does not require the DS" }
    }

    # --- Step 3: SERVER-SIDE PROOF via loopback ws -------------------------
    if ($gwOk) {
        Say "Step 3: server-side proof -- querying the gateway over loopback ws for the 'Local' entry"
        Set-Content -Path $ProbePy -Value $ProbeSource -Encoding UTF8
        & $Py $ProbePy $ServerDir *>&1 | Tee-Object -FilePath $ProbeOut
        $probeExit = $LASTEXITCODE
        if ($probeExit -eq 0) { $proofOk = $true; Say "PROOF OK: the browser server_query returns the joinable 'Local' row" }
        else                  { Say "PROOF FAILED (probe exit $probeExit) -- see $ProbeOut" }
    } else {
        Say "gateway not up -- skipping the server-side proof"
    }

    # --- Step 4: NEXT STEPS for the human GUI check (full run only) --------
    if (-not $SelfTest) {
        $gateVerdict = $(if (Test-Path $GateDoc) { "present -- follow its STOP/GO verdict" } else { "NOT PUBLISHED YET (cc-3) -- real post-auth path is PENDING" })
        Write-Host ""
        Say "=== NEXT STEPS (human GUI browser check; loopback only) ==="
        Write-Host "  GATE_ANALYSIS.md: $gateVerdict"
        Write-Host "  1. Launch the client: tools\run_alta_verbose.bat (or the hooked client once"
        Write-Host "     GATE_ANALYSIS GATE is GO). Warm-up ~55s to AltaShell."
        Write-Host "       ($Launcher)"
        Write-Host "  2. Open the in-game Server Browser."
        Write-Host "  3. Confirm the 'Local' row renders (map AltaCalifornia, 127.0.0.1:7777) and joins."
        Write-Host ""
        Write-Host "  IMPORTANT: with the STOCK MOCK client the browser shows only 'Mock Server N'"
        Write-Host "  (mockN.invalid:7777) and never queries the gateway. The 'Local' row appears"
        Write-Host "  ONLY on the REAL post-auth path, where the client issues server_query/FindSessions"
        Write-Host "  against OUR gateway (proven server-side above). The client Engine.ini now points"
        Write-Host "  GatewayUrl at ws://127.0.0.1:5100/ws-proto; undo with:  run_browser_test.ps1 -Restore"
        Write-Host "       ($ClientIni)"
        Write-Host ""
    }

    # --- status ------------------------------------------------------------
    Write-Host ""
    Say "=== status ==="
    Say ("gateway bind      : {0}" -f ($(if($gwOk){"OK"}else{"FAIL"})))
    Say ("DS bind           : {0}" -f ($(if($dsOk){"OK"}else{"not up (not required for this proof)"})))
    Say ("'Local' row proof : {0}" -f ($(if($proofOk){"PASS"}else{"FAIL"})))
}
finally {
    Write-Host ""
    Stop-Started
    Collect-Logs
    if (Test-Path $ProbePy) { Remove-Item -Path $ProbePy -Force -ErrorAction SilentlyContinue }
    Say "done. Loopback only; re-run safely any time."
}

if ($gwOk -and $proofOk) { exit 0 } else { exit 1 }
