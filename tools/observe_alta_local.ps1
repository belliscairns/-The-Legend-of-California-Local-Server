# One local observation window. Save incoming UDP data without decoding or replying.
[CmdletBinding()]
param([ValidateRange(10,600)][int]$Seconds = 360, [switch]$Community, [switch]$Original)
$ErrorActionPreference = 'Stop'
$server = Split-Path -Parent $PSScriptRoot
$root = Split-Path -Parent $server
$game = Join-Path $root 'The Legend of California Playtest\The Legend of California Playtest'
$bin = Join-Path $game 'Alta\Binaries\Win64'
$original = Join-Path $bin 'AltaClient-Win64-Test.exe'
# Since 21 December 2026 there is one client exe, AltaClient-Win64-Test.exe (the patched one; backups live
# outside the game folder). -Original and -Community are kept so old commands still work; both use it.
$localCopy = $original
$exe = if ($Original) { $original } else { $localCopy }
function Get-LocalBuildHash([string]$path) {
    $file = [IO.File]::OpenRead($path)
    try {
        $sha = [Security.Cryptography.SHA256]::Create()
        try { return [BitConverter]::ToString($sha.ComputeHash($file)).Replace('-', '') }
        finally { $sha.Dispose() }
    } finally { $file.Dispose() }
}
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) { throw "Missing $exe" }
if (Get-Process -Name AltaClient-Win64-Test,AltaClient-LocalBrowser-Win64-Test -ErrorAction SilentlyContinue) { throw 'Alta is already running. Close it before starting a fresh test.' }
$runName = 'observe-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
$dir = Join-Path $server ('logs\' + $runName)
$captureDir = Join-Path $server 'captures'
$capturePath = Join-Path $captureDir ($runName + '.capture')
New-Item -ItemType Directory -Path $dir | Out-Null
$events = Join-Path $dir 'events.txt'
$clientLog = Join-Path $dir 'client.log'
function Write-Observation([string]$message) {
    $line = "$(Get-Date -Format 'HH:mm:ss.fff') $message"
    Add-Content -LiteralPath $events -Value $line -Encoding UTF8
    Write-Output $line
}
function Write-LocalDatagram([System.IO.BinaryWriter]$writer, [uint16]$sourcePort, [byte[]]$data) {
    # Match the local server's binary file format. Preserve the datagram unchanged.
    $timestamp = ([DateTime]::UtcNow.Ticks - 621355968000000000L) * 100L
    $writer.Write([int64]$timestamp)
    $writer.Write($sourcePort)
    $writer.Write([uint32]$data.Length)
    $writer.Write($data)
    $writer.Flush()
}
function Write-ClientTimeline {
    if (!(Test-Path -LiteralPath $clientLog)) { return }
    $timeline = Join-Path $dir 'timeline.txt'
    $lines = @(
        'Game connection events from client.log. Packet observations are in events.txt.'
        $lineNo = 0
        Get-Content -LiteralPath $clientLog | ForEach-Object {
            $lineNo++
            $entry = $_
            if ($entry -match '^\[\d{4}\.\d{2}\.\d{2}-(\d{2}\.\d{2}\.\d{2}):\d+\]') {
                $at = $Matches[1].Replace('.',':')
                $detail = switch -Regex ($entry) {
                    'LogNet: Browse: 127\.0\.0\.1\b' { 'Game requested a local connection.'; break }
                    'LogNet: .*AltaNetworkNetDriver_\d+ bound to port (\d+)' { "Game opened local UDP port $($Matches[1])."; break }
                    'LogHandshake: Stateless Handshake:' { 'Game started the connection handshake.'; break }
                    'LogNet: Game client on port 7777\b' { 'Destination port 7777.'; break }
                    "LogNet: Initial Connect Diagnostics: Sent '(\d+)' packets in last '([\d.]+)' seconds, no packets received yet" { "Game reports $($Matches[1]) packets sent in $($Matches[2]) seconds and no reply."; break }
                    'LogNet: Warning: UNetConnection::Tick: Connection TIMED OUT.*?Real: ([\d.]+),' { "Timed out after $($Matches[1]) seconds."; break }
                    'LogNet: NetworkFailure: ConnectionTimeout' { 'Game reported a connection timeout.'; break }
                    'LogLoad: LoadMap: /Game/Alta/Levels/Shell/AltaShell' { 'Game loaded the shell map.'; break }
                }
                if ($detail) { "$at  $detail  [line $lineNo]" }
            }
        }
    )
    Set-Content -LiteralPath $timeline -Value $lines -Encoding UTF8
    $lines
}
$udp = New-Object System.Net.Sockets.UdpClient
$timer = [System.Diagnostics.Stopwatch]::new()
$count = 0
$matched = 0
$saved = 0
$stream = $null
$writer = $null
try {
    $udp.ExclusiveAddressUse = $true
    try { $udp.Client.Bind([System.Net.IPEndPoint]::new([System.Net.IPAddress]::Loopback,7777)) } catch { throw "Cannot bind UDP 127.0.0.1:7777. Check whether run_server_old.bat is already running. $($_.Exception.Message)" }
    [void][System.IO.Directory]::CreateDirectory($captureDir)
    $stream = [System.IO.File]::Open($capturePath, 'CreateNew', 'Write', 'Read')
    $writer = [System.IO.BinaryWriter]::new($stream)
    Write-Observation "Listening on UDP 127.0.0.1:7777 for $Seconds seconds. No replies. Logs in $dir"
    Write-Observation "Saving incoming UDP data to $capturePath"
    $target = '127.0.0.1:7777'
    if ($Community) {
        $target = ''
        Write-Observation 'Opening Play > Community. Local is a static sample entry. Player count and ping are simulated.'
    }

    $opts = "$target -windowed -ResX=1280 -ResY=720 -nosplash -abslog=""$clientLog"" -LogCmds=""LogNet Verbose,LogHandshake Log,LogNetTraffic Warning,LogHttp Warning,LogOnline Warning"" -forcelogflush"
    $client = Start-Process -FilePath $exe -WorkingDirectory $bin -ArgumentList $opts -PassThru
    Write-Observation "Launched $([IO.Path]::GetFileName($exe)) PID=$($client.Id) target=$target"
    $timer.Start()
    $remote = [System.Net.IPEndPoint]::new([System.Net.IPAddress]::Any,0)
    $limit = 0
    while ($timer.Elapsed.TotalSeconds -lt $Seconds) {
        if ($udp.Client.Poll(200000, [System.Net.Sockets.SelectMode]::SelectRead)) {
            $packet = $udp.Receive([ref]$remote)
            $received = $timer.Elapsed.TotalMilliseconds
            $count++
            Write-LocalDatagram $writer $remote.Port $packet
            $saved++
            $size = $packet.Length
            $owner = 'unknown'
            try {
                $owners = @(Get-NetUDPEndpoint -LocalPort $remote.Port -ErrorAction Stop |
                    Where-Object { $_.LocalAddress -in '0.0.0.0','127.0.0.1','::','::1','::ffff:127.0.0.1' } |
                    Select-Object -ExpandProperty OwningProcess -Unique)
                if ($owners.Count -eq 1) { $owner = [string]$owners[0] }
            } catch { $owner = 'unknown' }
            if ($owner -eq [string]$client.Id -and !$client.HasExited) { $matched++ }
            Write-Observation ("RX #{0} t={1:F0}ms source={2} bytes={3} PID={4}" -f $count,$received,$remote,$size,$owner)
        }
        if ($client.HasExited) { Write-Observation "Game exited with code $($client.ExitCode)"; break }
        if ($timer.Elapsed.TotalSeconds -ge $limit) {
            Write-Observation ("Observing t={0:F0}s received={1} verified={2}" -f $timer.Elapsed.TotalSeconds,$count,$matched)
            if ($matched -gt 0 -and (Test-Path -LiteralPath $clientLog) -and
                (Select-String -LiteralPath $clientLog -Pattern 'LogNet: NetworkFailure: ConnectionTimeout' -Quiet)) { break }
            $limit += 15
        }
    }
} finally {
    $udp.Dispose()
    if ($null -ne $writer) { $writer.Dispose() }
    elseif ($null -ne $stream) { $stream.Dispose() }
    Write-Observation "Stopped listener. Received=$count saved=$saved verified_from_game=$matched. No replies sent."
    Write-ClientTimeline
}

