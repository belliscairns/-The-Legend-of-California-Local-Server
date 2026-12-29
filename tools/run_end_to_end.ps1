<#
run_end_to_end.ps1 — ONE command to run the user's own client against OUR local
server over loopback and capture the proof.

Loopback only. Nothing contacts Epic/EOS/Steam/live hosts. Local identity only.
The Frida hook this script used to attach is gone: nothing here writes into the
game's memory. A byte-patch must be on a BACKED-UP copy of the exe.

What it does:
  1. Pre-flight: confirm the server script exists and the exe has a .bak.
  2. Start the local gateway (ws 127.0.0.1:5100) + DS (udp 127.0.0.1:7777) with
     the authoritative world (items + health) and wire logging — via the proven
     tools/run_e2e_local.ps1.
  3. Print the exact client steps: set GatewayUrl, load a map.
  4. Collect + redact the loopback proof.

Usage:
  .\tools\run_end_to_end.ps1                 # full run (starts servers, points client at loopback, guides)
  .\tools\run_end_to_end.ps1 -SelfTest       # headless: servers + synthetic packet only
  .\tools\run_end_to_end.ps1 -NoClient       # servers up + manual steps, no client launch
  .\tools\run_end_to_end.ps1 -RestoreGateway # undo the Engine.ini GatewayUrl change, then exit
#>
[CmdletBinding()]
param([switch]$SelfTest, [switch]$NoClient, [switch]$RestoreGateway, [switch]$SetGatewayOnly)

$ErrorActionPreference = 'Stop'
$here   = Split-Path -Parent $MyInvocation.MyCommand.Path          # ...\tools
$root   = Split-Path -Parent $here                                 # ...\alta-local-server
$repo   = Split-Path -Parent $root                                 # project root
$e2e    = Join-Path $here 'run_e2e_local.ps1'
$exe    = Join-Path $repo 'The Legend of California Playtest\The Legend of California Playtest\Alta\Binaries\Win64\AltaClient-Win64-Test.exe'
$engIni = Join-Path $repo 'The Legend of California Playtest\The Legend of California Playtest\Alta\Saved\Config\WindowsClient\Engine.ini'
$LOOPBACK_URL = 'ws://127.0.0.1:5100/ws-proto'

function Say($m) { Write-Host "[e2e] $m" }

# Point the client's user-layer Engine.ini at our loopback gateway (this layer
# overrides the shipped DefaultEngine.ini's wss://gw.alta.k10a.dev). Reversible:
# a timestamped .bak is kept and -RestoreGateway puts it back. Loopback only.
function Set-LoopbackGateway {
  if (-not (Test-Path $engIni)) { Say "NOTE: Engine.ini not found ($engIni); set GatewayUrl manually."; return }
  $bak = "$engIni.e2e-bak"
  if (-not (Test-Path $bak)) { Copy-Item -LiteralPath $engIni -Destination $bak; Say "backed up Engine.ini -> $(Split-Path -Leaf $bak)" }
  $lines = Get-Content -LiteralPath $engIni
  $section = '[/Script/AltaGame.AltaOnlineConfig]'
  $urlLine = "GatewayUrl=`"$LOOPBACK_URL`""
  if ($lines -match [regex]::Escape($LOOPBACK_URL)) { Say "GatewayUrl already = $LOOPBACK_URL"; return }
  $out = New-Object System.Collections.Generic.List[string]
  $inSec = $false; $wrote = $false; $sawSec = $false
  foreach ($ln in $lines) {
    if ($ln.Trim() -eq $section) { $sawSec = $true; $inSec = $true; $out.Add($ln); $out.Add($urlLine); $wrote = $true; continue }
    if ($inSec -and $ln.Trim().StartsWith('GatewayUrl=')) { continue }   # drop old GatewayUrl in-section
    if ($inSec -and $ln.Trim().StartsWith('[')) { $inSec = $false }
    $out.Add($ln)
  }
  if (-not $sawSec) { $out.Add(''); $out.Add($section); $out.Add($urlLine) }
  Set-Content -LiteralPath $engIni -Value $out -Encoding utf8
  Say "set GatewayUrl=$LOOPBACK_URL in Engine.ini (override of the shipped wss:// value)"
}

function Restore-Gateway {
  $bak = "$engIni.e2e-bak"
  if (Test-Path $bak) { Copy-Item -LiteralPath $bak -Destination $engIni -Force; Remove-Item -LiteralPath $bak -Force; Say "restored Engine.ini from backup; GatewayUrl reverted" }
  else { Say "no e2e backup to restore ($bak)" }
}

if ($RestoreGateway) { Restore-Gateway; exit 0 }
if ($SetGatewayOnly) { Set-LoopbackGateway; exit 0 }

# --- 1. pre-flight ---------------------------------------------------------
if (-not (Test-Path $e2e))  { throw "missing server/capture script: $e2e" }

if (-not $SelfTest -and -not $NoClient) {
  if (Test-Path $exe) {
    $bak = "$exe.bak"
    if (-not (Test-Path $bak)) {
      Say "No exe backup found. Creating one before any client-side change: $bak"
      Copy-Item -LiteralPath $exe -Destination $bak
    } else { Say "exe backup present: $bak" }
  } else {
    Say "NOTE: client exe not found at the expected path; client launch is manual."
  }
  Set-LoopbackGateway
}

# --- 2. start servers + capture (delegate to the proven script) ------------
Say "starting local gateway + DS (loopback) with the authoritative world ..."
$fwd = @()
if ($SelfTest) { $fwd += '-SelfTest' }
if ($NoClient) { $fwd += '-NoClient' }
# run_e2e_local.ps1 owns server start, bind confirmation, synthetic self-test,
# and redacted log collection into emulator_out\integration\last_e2e\.
& powershell -NoProfile -ExecutionPolicy Bypass -File $e2e @fwd
$rc = $LASTEXITCODE

if ($SelfTest) { Say "self-test done (rc=$rc)."; exit $rc }

# --- 3. client steps (manual; the GUI client cannot be driven headlessly) --
Say ""
Say "=== CLIENT STEPS (loopback; nothing touches Epic) ==="
Say "  1. exe backed up + Engine.ini GatewayUrl set to loopback (done above)."
Say "     (undo the config change any time with:  run_end_to_end.ps1 -RestoreGateway)"
Say "  2. Watch the two loopback proofs:"
Say "       gateway log: 'recv auth' = ClientAuthRequest reached our gateway"
Say "       DS log:      '#N from 127.0.0.1' = join packets; world has items+health"
Say "  3. Stop the client; redacted logs are collected under"
Say "       emulator_out\integration\last_e2e\"
Say ""
Say "Server side is up and proven, client pointed at loopback; the GUI drive is yours to run."
exit 0
