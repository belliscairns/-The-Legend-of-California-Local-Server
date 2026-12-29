"""Run the ACTIVE responder (ds/server.py) against the real game, once.

Unlike the observers, this replies. It starts the local gateway, binds
UDP 127.0.0.1:7777 with DSProtocol, launches the client pointed at it, saves
every datagram in both directions, and writes a short summary of how far the
join got.

Each run gets its own folder, logs/respond-<stamp>/:
    events.txt        one line per datagram and per server decision
    client.log        the game's own log (network categories verbose)
    wire-*.jsonl      decoded wire log (full hex; secrets redacted by wirelog)
    summary.txt       counts, last stage reached, client-side timeline
and captures/respond-<stamp>.rx.capture / .tx.capture hold the raw bytes in
the listener's format (ts_ns u64 | port u16 | len u32 | data, little endian).

Run:  python -m ds.play                direct connect, local-browser test copy
      python -m ds.play --community    same client, opens at the menu (join Local by hand)
      python -m ds.play --original     same client (there is only one exe now; kept for old commands)
      python -m ds.play --no-game      services only (for a stand-in client)

Scope: loopback only, owner's own client. Keep logs/ and captures/ private.
"""
from __future__ import annotations

import argparse
import os
import asyncio
import datetime as _dt
import logging
import re
import subprocess
import sys
import time
from pathlib import Path

from .server import DSProtocol, HOST, PORT
from .decode_log import Decoded
from . import typed
from .console import FriendlyConsole, GameLogTail, say, status_line
from .wirelog import WireLog, format_peer
from . import game_dir, join_db, normal_start, rhythm
from . import switches

log = logging.getLogger("ds.play")

SERVER_ROOT = Path(__file__).resolve().parent.parent
GAME_BIN = game_dir.game_dir() / "Alta" / "Binaries" / "Win64"
# One client exe since 21 December 2026: AltaClient-Win64-Test.exe is the patched copy we change directly
# (backups are kept outside the game folder). --original is kept for old commands and uses the same file.
COMMUNITY_EXE = "AltaClient-Win64-Test.exe"
ORIGINAL_EXE = COMMUNITY_EXE
# LogAltaOnline stays at Verbose: VeryVerbose writes several lines per frame and
# the game's log falls minutes behind.
# LogNet stays at Log: at Verbose the game writes a line per actor, and loading
# the generated world (tens of thousands of actors) takes minutes longer.
LOG_CMDS = ("LogNet Log,LogHandshake Verbose,LogNetTraffic Warning,"
            "LogAltaNetwork Verbose,LogAltaOnline Verbose,LogHttp Warning,LogOnline Warning")
# Extra categories for the stage after the join: what the client makes of the
# actor channels the server opens, and which calls it sends back.
TRACE_CMDS = (",LogNet Verbose,LogNetTraffic Verbose,LogNetPackageMap VeryVerbose,LogNetPartialBunch Verbose,"
              "LogRep Verbose,LogRepTraffic Verbose,LogPlayerController Verbose,"
              "LogGameMode Verbose,LogGameState Verbose,LogAltaGame Verbose,LogActor Verbose,"
              "LogAltaAudioMisuse Verbose")      # "[AltaAudioPost] event=...": a line for every sound the game starts (READ 1463d4700)
# --log scripts: for work on scripts and the sync of entities, picked by what the categories really wrote in the runs of
# 22 December 2026 (emulator_out/swarm2/decode-log/NOTES.md). LogDeclareRecipe has the game's own notes on the sync
# ("[DS sync-diag]", 18 useful lines a run), and some 60,000 lines while the game loads: this log is two to three times as
# big as trace. For a small one take that category out.
SCRIPT_CMDS = ("LogNet Log,LogHandshake Verbose,LogNetTraffic Log,LogNetPackageMap VeryVerbose,LogRep Verbose,"
               "LogRepTraffic Verbose,LogAltaNetwork VeryVerbose,LogAltaOnline Verbose,LogHttp Warning,LogOnline Warning,"
               "LogPlayerController Verbose,LogGameMode Verbose,LogGameState Verbose,LogAltaGame Verbose,LogActor Verbose,"
               "LogDeclareRecipe Verbose,LogDeclareScriptPrint VeryVerbose,LogDeclareScriptWorkflow VeryVerbose,"
               "LogAltaWorld VeryVerbose,LogSpawn Verbose")
# --log ui: the same and the categories of the windows. NOT TRIED yet: how much they write is not known.
UI_CMDS = (",AltaUserWidget VeryVerbose,LogCommonUI VeryVerbose,LogUIActionRouter VeryVerbose,LogUMG Verbose,"
           "LogEnhancedInput Verbose,LogPuppet Verbose")

# client.log lines worth surfacing, in the order a join produces them
TIMELINE = [
    (r"LogNet: Browse: (\S+)", "Game requested a connection to {0}"),
    (r"LogAltaOnline: \[LoginRequest\] (.*)", "Login request: {0}"),
    (r"EnqueueTravelSessionId set: '([^']*)'", "Travel queued for session {0}"),
    (r"LogHandshake: (.*)", "Handshake: {0}"),
    (r"Initial Connect Diagnostics: Sent '(\d+)' packets in last '([\d.]+)' seconds, no packets received yet",
     "Game sent {0} packets in {1}s and heard nothing"),
    (r"(Encryption\w* .{0,140}|.{0,60}EncryptionAck.{0,100})", "Encryption: {0}"),
    (r"(.{0,50}(?:AllowEncryption|RequireGameplayEncryption).{0,120})", "Setting: {0}"),
    (r"NotifyControlMessage: (.{0,120})", "Control message: {0}"),
    (r"(UAltaMockClient::(?:Join|Find|Travel|Login)\w*.{0,140})", "Mock client: {0}"),
    (r"LogAltaOnline: (?:Display: |Warning: |Error: )?((?:JoinSession|\[LoginQueue\]|\[Travel|ClientTravel|Travel).{0,160})", "Online: {0}"),
    (r"LogNet: Welcomed by server(.*)", "Game was welcomed by the server{0}"),
    (r"UNetConnection::Tick: Connection TIMED OUT", "Game timed out"),
    (r"LogNet: NetworkFailure: (\w+)", "Game reported a network failure: {0}"),
    (r"LogNet: UNetConnection::Close: (.{0,120})", "Game closed the connection: {0}"),
    (r"LogNet: Warning: (.{0,160})", "Net warning: {0}"),
    (r"LogNet: Error: (.{0,160})", "Net error: {0}"),
]


class RecordingDS(Decoded, DSProtocol):
    """DSProtocol that saves raw bytes both ways and never lets a parse error
    on real-game bytes kill the run."""

    def __init__(self, run_dir: Path, capture_stem: Path) -> None:
        wire = WireLog("full", log_dir=run_dir)
        super().__init__(wirelog=wire)
        # let the wire log decode with this server's own codecs
        wire.handshake = self.handshake
        wire.framing = self.codec.framing
        self.rx = self.tx = self.rx_bytes = self.tx_bytes = self.errors = 0
        self.peers: set = set()
        self.ends_as = ""            # "stop" or "again" once somebody asked for the end (ds/typed.py)
        self._quiet = False          # True while sending keep-alives (not worth a line each)
        self.keepalives = 0
        self._events = (run_dir / "events.txt").open("a", encoding="utf-8")
        self.private_dir = run_dir   # the server saves "began play" in full here (git-ignored)
        self.join_db_file = join_db.SAVE_FILE   # the game's saved characters (see ds/join_db.py)
        capture_stem.parent.mkdir(parents=True, exist_ok=True)
        self._rx_sink = Path(f"{capture_stem}.rx.capture").open("xb")
        self._tx_sink = Path(f"{capture_stem}.tx.capture").open("xb")
        self.rx_path = Path(self._rx_sink.name)
        self.lateness = Lateness()
        self.stopwatch = rhythm.Stopwatch(self.event)
        self.start_decode(run_dir)   # received.jsonl, sent.jsonl, ... (ds/decode_log.py; ALTA_DECODE=off: none)

    def new_connection(self) -> None:
        super().new_connection()
        if "lateness" in self.__dict__:      # not yet there while the server itself is being set up
            self.lateness.new_game()

    # A run records 22 MB a minute, 37 with wild animals (MEASURED, runs 163107 and 163808), so the recordings end after about
    # 27 minutes; ALTA_RECORD_MB=3000 for a longer test. The window may stay open for days. After so many MB the recordings of the packets stop; the game, events and problems go on. 0 = no end.
    RECORD_MB = float(switches.text("ALTA_RECORD_MB", "1000"))
    recorded = 0

    def _count_recording(self, size: int) -> None:
        self.recorded += 3 * size + 800      # raw bytes, their hex and what they mean: fits both of those runs
        if self.recording and 0 < self.RECORD_MB * 1e6 < self.recorded:
            self.event(f"[RECORD] about {self.RECORD_MB:.0f} MB recorded: packets are no longer saved in this run")
            self.recording = False
            self.wirelog.level = "off"

    def event(self, message: str) -> None:
        stamp = _dt.datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self._events.write(f"{stamp} {message}\n")
        self._events.flush()

    @staticmethod
    def _save(sink, port: int, data: bytes) -> None:
        sink.write(time.time_ns().to_bytes(8, "little"))
        sink.write(port.to_bytes(2, "little"))
        sink.write(len(data).to_bytes(4, "little"))
        sink.write(data)
        sink.flush()

    def _sendto(self, data: bytes, addr, *, connected: bool) -> None:
        self.tx += 1
        self.tx_bytes += len(data)
        self._count_recording(len(data))
        if self.recording:
            self._save(self._tx_sink, addr[1], data)
        if self.recording and not self._quiet:
            self.event(f"TX #{self.tx} to={format_peer(addr)} bytes={len(data)} connected={connected}")
        super()._sendto(data, addr, connected=connected)

    def datagram_received(self, data: bytes, addr):
        with self.stopwatch.part("packets from the game"):
            self._datagram(data, addr)

    def _datagram(self, data: bytes, addr) -> None:
        if self.answered_the_list(data, addr):           # before anything is counted or saved
            return
        self.rx += 1
        self.rx_bytes += len(data)
        self.peers.add(addr)
        self._count_recording(len(data))
        if self.recording:
            self._save(self._rx_sink, addr[1], data)   # saved before any parsing
            self.event(f"RX #{self.rx} from={format_peer(addr)} bytes={len(data)}")
        try:
            super().datagram_received(data, addr)
        except Exception as ex:  # noqa: BLE001 - real bytes may break the codecs
            self.note_error("a packet from the game", ex, data, packet=self.rx)
        last = self.codec.last_rx
        if last is not None:
            line = self.lateness.feed(time.time() * 1000.0, last.jitter_ms)
            if line:
                self.event(line)
            self.codec.last_rx.jitter_ms = None      # counted once, whatever the next packet turns out to be

    def keepalive_tick(self) -> None:
        self._quiet = True
        try:
            self.keepalives += self.send_keepalives()
        finally:
            self._quiet = False

    def step_world(self, now: float) -> None:
        with self.stopwatch.part("the rules of the world"):
            super().step_world(now)

    def _send_world_message(self, addr, t0, prod, now) -> int:
        with self.stopwatch.part("making and sending the message"):
            return super()._send_world_message(addr, t0, prod, now)

    def world_tick(self) -> None:
        self._quiet = True
        try:
            self.send_world_heartbeats()
        finally:
            self._quiet = False

    def stage(self, now: bool = False) -> str:
        """How far any game of this run came, or (now=True) where the connected one is."""
        calls = self.calls_seen if now else self.client_calls
        if now and self.joins and not self.hs_done:
            return "the game has left; ready for the next join"
        sessions = [*self.sessions.values(), *([self.last_session] if self.last_session and not now else [])]
        if "ServerBegunPlay" in calls:
            return ("in the world map and begun play (player controller and game state accepted, "
                    "ServerBegunPlay received); the world's contents are the next wall")
        if calls:
            return "joined; player controller accepted and calling the server; play not begun"
        if any(s.state == "joined" for s in sessions):
            return "joined (control channel done); no call from a player controller yet"
        if sessions:
            states = ", ".join(sorted({str(s.state) for s in sessions}))
            return f"handshake complete; control channel at {states}"
        if self.tx:
            return "challenge sent; no valid response accepted"
        if self.rx:
            return "packets received; none recognised as a handshake"
        return "nothing received"

    def close(self) -> None:
        self.end_decode()
        for f in (self._rx_sink, self._tx_sink, self._events):
            f.close()
        self.wirelog.close()
        self.body_tracker.close()
        cap = self.__dict__.get("_capture")
        if cap is not None:
            cap.close()


class Lateness:
    """How long the game's packets waited before the server handled them. Each packet carries the
    millisecond of the game's own clock (same PC), so a growing distance to our clock is waiting time.
    SEEN 22 December 2026: the runs that threw the player back had the server 5 to 17 s behind, the smooth
    ones 5 ms; nothing in the logs said so."""

    WARN_MS = 250.0

    def __init__(self) -> None:
        self.prev = None             # (our clock in ms, the game's millisecond)
        self.offset = 0.0            # our clock less the game's, since the first packet
        self.least = 0.0
        self.now = self.worst = 0.0
        self.late_packets = self.packets = 0
        self._warned_at = -1e9

    def new_game(self) -> None:
        """Another game connected: its clock has nothing to do with the last one's. The worst value and the counts stay."""
        self.prev = None
        self.offset = self.least = self.now = 0.0

    def feed(self, wall_ms: float, game_ms: int | None) -> str | None:
        """-> a line for the log when the server has fallen behind (at most one every 5 s)."""
        if game_ms is None or game_ms >= 1000:
            return None
        if self.prev is not None:
            wall = wall_ms - self.prev[0]
            step = (game_ms - self.prev[1]) % 1000
            if wall > 1000:          # a long silence (loading): whole seconds from our clock
                step += 1000 * max(0, round((wall - step) / 1000))
            self.offset += wall - step
            self.least = min(self.least, self.offset)
        self.prev = (wall_ms, game_ms)
        self.packets += 1
        self.now = self.offset - self.least
        self.worst = max(self.worst, self.now)
        if self.now < self.WARN_MS:
            return None
        self.late_packets += 1
        if wall_ms - self._warned_at < 5000:
            return None
        self._warned_at = wall_ms
        return f"[LATE] the server is {self.now:.0f} ms behind the game's packets"


def stay_responsive() -> str:
    """Windows gives a busy game in the foreground most of the processor and runs other programs in its
    power-saving mode. The server needs little time but needs it at once: ask for a priority above normal
    and for no power saving. The game is started with normal priority as before. -> what was set, for the log."""
    if sys.platform != "win32" or switches.text("ALTA_SERVER_PRIORITY", "1").strip().lower() in ("0", "off", "no"):
        return "normal priority"
    import ctypes
    from ctypes import wintypes

    class PowerThrottling(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    me = k.GetCurrentProcess()
    high = bool(k.SetPriorityClass(me, 0x00008000))                    # ABOVE_NORMAL_PRIORITY_CLASS
    state = PowerThrottling(1, 0x1 | 0x4, 0)                           # execution speed, timer resolution: off
    full = bool(k.SetProcessInformation(me, 4, ctypes.byref(state), ctypes.sizeof(state)))  # ProcessPowerThrottling
    return f"priority {'above normal' if high else 'normal'}, power saving {'off' if full else 'unchanged'}"


def _told(record: logging.LogRecord) -> str:
    """The line for events.txt. A warning or an error says so, and names its exception and the place: faults() of ds/mcp.py looks for that."""
    level = f"{record.levelname} " if record.levelno >= logging.WARNING else ""
    what = ""
    if record.exc_info and record.exc_info[1] is not None:
        ex, last = record.exc_info[1], record.exc_info[2]
        while last is not None and last.tb_next is not None:
            last = last.tb_next
        where = f" at {Path(last.tb_frame.f_code.co_filename).name}:{last.tb_lineno}" if last is not None else ""
        what = f" ({type(ex).__name__}: {ex}{where})"
    return f"{record.name}: {level}{record.getMessage()}{what}"


class _EventHandler(logging.Handler):
    """Mirror the server's own log lines ([M1]/[M2]/[WALL]...) into events.txt."""

    def __init__(self, ds: RecordingDS) -> None:
        super().__init__(logging.INFO)
        self.ds = ds

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.ds.event(_told(record))
        except Exception:  # noqa: BLE001
            pass


def guarded(ds: DSProtocol, where: str, job) -> None:
    """One of the regular jobs of the main loop. An error in it is written down; the server and the other jobs go on."""
    try:
        job()
    except Exception as ex:  # noqa: BLE001
        ds.note_error(where, ex)


def note_stray_errors(ds: DSProtocol, loop) -> None:
    """Errors that nobody waits for (a background task, a callback of the network) go to the log like all others."""
    def stray(_loop, context: dict) -> None:
        ex = context.get("exception")
        if ex is None:
            log.warning("background: %s", context.get("message"))
        else:
            ds.note_error("a background task", ex, message=str(context.get("message")))
    loop.set_exception_handler(stray)


def client_timeline(client_log: Path) -> list[str]:
    if not client_log.is_file():
        return ["(no client.log was written)"]
    out: list[str] = []
    stamp = re.compile(r"^\[\d{4}\.\d{2}\.\d{2}-(\d{2})\.(\d{2})\.(\d{2}):\d+\]")
    with client_log.open(encoding="utf-8", errors="replace") as f:
        for number, line in enumerate(f, 1):
            m = stamp.match(line)
            if not m:
                continue
            for pattern, text in TIMELINE:
                hit = re.search(pattern, line)
                if hit:
                    groups = [g.strip() for g in hit.groups()]
                    out.append(f"{m[1]}:{m[2]}:{m[3]}  {text.format(*groups)}  [line {number}]")
                    break
    return out or ["(no connection events in client.log)"]


def game_running() -> bool:
    try:
        listing = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True,
                                 text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return ORIGINAL_EXE.lower() in listing.lower() or COMMUNITY_EXE.lower() in listing.lower()


# A made-up local value in the same shape as a real token (32 hex characters).
# The game refuses to start a join without one (net.AllowEncryption requires it).
TEST_TOKEN = "00112233445566778899aabbccddeeff"


# Launch settings that ask this client not to require encryption, so a join can
# stay in plain text on loopback. Two stock mechanisms are passed; the client log
# shows which, if either, the build honours.
PLAIN_CVARS = ("net.AllowEncryption=0", "AltaOnline.RequireGameplayEncryption=0")
# Extra game console variables for experiments: ALTA_GAME_CVARS="Name=Value,Name=Value".
PLAIN_CVARS += tuple(c for c in switches.text("ALTA_GAME_CVARS").split(",") if c)
PLAIN_ARGS = (" ".join(f"-ini:Engine:[SystemSettings]:{c}" for c in PLAIN_CVARS)
              + " -dpcvars=" + ",".join(PLAIN_CVARS) + " ")


def log_arg(level) -> str:
    """The -LogCmds argument for a logging level: 'off', 'normal' or 'trace'
    (True/False are accepted for the old --trace flag)."""
    level = {True: "trace", False: "normal"}.get(level, level)
    if level == "off":
        return ""
    sets = {"trace": LOG_CMDS + TRACE_CMDS, "scripts": SCRIPT_CMDS, "ui": SCRIPT_CMDS + UI_CMDS}
    return f'-LogCmds="{sets.get(level, LOG_CMDS)}" '


def insights_args(client_log: Path) -> str:
    # UE parses the quotes around the value. Paths here contain spaces.
    output = client_log.resolve().with_suffix(".utrace")
    return f'-trace=cpu,frame,bookmark,log,loadtime,net -NetTrace=1 -tracefile="{output}"'


# No window and no sound: nothing comes to the front (tools/hidden_run.py). -unattended: no message boxes either.
HIDDEN_SIZE = "-ResX=640 -ResY=360"
HIDDEN_ARGS = '-RenderOffScreen -nosound -unattended -ExecCmds="t.MaxFPS 30"'


def launch_game(exe: Path, client_log: Path, community: bool, token: str = "",
                plain: bool = False, trace: bool = False, *, insights: bool = False, hidden: bool = False):
    option = f"?EncryptionToken={token}" if token else ""
    target = "" if community else f"{HOST}:{PORT}{option} "
    if plain:
        target += PLAIN_ARGS
    # One command-line string, quoted the way the engine expects (-abslog="...").
    command = (f'"{exe}" {target}-windowed -ResX=1280 -ResY=720 -nosplash '
               f'-abslog="{client_log}" {log_arg(trace)}')
    if insights:
        command += " " + insights_args(client_log)
    if hidden:
        command = command.replace("-ResX=1280 -ResY=720", HIDDEN_SIZE) + " " + HIDDEN_ARGS
        return subprocess.Popen(command, cwd=str(exe.parent), creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    return subprocess.Popen(command, cwd=str(exe.parent))


async def world_messages(ds: RecordingDS) -> None:
    """The game step and a world message, 30 times a second, until this task is cancelled. An error is written down
    and is not the end of it: the game would hear nothing more of the world."""
    loop = asyncio.get_running_loop()
    due = loop.time()
    watch = getattr(ds, "stopwatch", None) or rhythm.Stopwatch(log.info)
    while True:
        watch.step(lambda: guarded(ds, "sending the world", ds.world_tick), counts=bool(getattr(ds, "world_ready", True)))
        # Wait for what is left of the turn, not a whole one after the work: with 127 things in the world that made 25 a
        # second of the 30 (MEASURED, run 20261224-001703). One that is late does not send several at once to catch up.
        turn = 1.0 / max(5.0, ds.WORLD_MESSAGES_HZ)
        due = max(due + turn, loop.time() + min(0.005, turn))     # always a moment to hear what the game sends
        await asyncio.sleep(due - loop.time())


async def run(seconds: float, *, community: bool = False, no_game: bool = False,
              original: bool = False, token: str = TEST_TOKEN, plain: bool = False,
              trace: bool = False, player: bool = True, spawns: list | None = None,
              gateway: bool = True, logs_root: Path | None = None,
              captures_root: Path | None = None, console: str = "plain",
              insights: bool = False) -> int:
    # The console shows plain sentences by default (ds/console.py); every
    # technical line still goes to events.txt. --console technical shows the
    # raw log lines as before.
    root_log = logging.getLogger()
    root_log.setLevel(logging.INFO)
    if console == "technical":
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
        friendly = None
    else:
        friendly = FriendlyConsole()
        root_log.addHandler(friendly)
    exe = GAME_BIN / (ORIGINAL_EXE if original else COMMUNITY_EXE)
    if not no_game:
        if not exe.is_file():
            print(f"Missing game file: {exe}")
            return 2
        if game_running():
            print("Alta is already running. Close it before starting a fresh test.")
            return 2

    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = (logs_root or SERVER_ROOT / "logs") / f"respond-{stamp}"
    run_dir.mkdir(parents=True)
    capture_stem = (captures_root or SERVER_ROOT / "captures") / f"respond-{stamp}"
    client_log = run_dir / "client.log"

    ds = RecordingDS(run_dir, capture_stem)
    if spawns is not None:
        ds.spawns = list(spawns)
    elif not player:
        ds.spawns = []
    handler = _EventHandler(ds)
    server_log = logging.getLogger()      # every logger's lines go to events.txt
    server_log.addHandler(handler)
    game_tail = GameLogTail(client_log) if friendly is not None else None
    loop = asyncio.get_running_loop()
    note_stray_errors(ds, loop)
    from .world import persistence
    os.environ.setdefault("ALTA_SAVE_WORLD", "1")
    ds.keeper = persistence.from_env(ds)                 # ALTA_SAVE: the player is kept; None without it
    if ds.keeper:
        ds.keeper.when_the_window_closes(loop)
    if ds.keep_world:                                    # ALTA_WORLD_START=1 only (off by default): the world before a game
        ds.start_world_early()
    from .world import second_player                     # ALTA_SECOND_PLAYER=1 (off by default): a second game on the same port
    front = second_player.front(ds, run_dir, capture_stem)       # without the switch this is `ds` itself
    game = None
    bridge = bridge_listener = None
    transport = assistant = None
    taken = ""                                           # why it cannot start: said last, the report before it is long
    started = time.monotonic()
    try:
        try:
            transport, _ = await loop.create_datagram_endpoint(lambda: front, local_addr=(HOST, PORT))
        except OSError as ex:
            taken = f"UDP {HOST}:{PORT}: {ex}"
            return 2
        ds.event(f"START udp={HOST}:{PORT} mode=respond logs={run_dir}")
        ds.event(f"Server process: {stay_responsive()}, {rhythm.described()}")
        ds.stopwatch.watch()
        ds.event(f"Settings: {normal_start.described()}")
        from .world import posts_kept
        ds.event(f"Places: {posts_kept.begin()}")
        for line in switches.warnings():                 # a setting that nothing reads (a typing mistake in the start file)
            log.warning("%s", line)
        if ds.keeper:
            ds.event(f"Saving: {ds.keeper}")
        # The body bridge (tools/body_bridge.py) reads the body's exact position from the game's memory. It is
        # off unless ALTA_BODY_BRIDGE=1: the server works from what the game itself sends
        # (ServerSetSpectatorLocation), as a real server would. The bridge is a measuring tool only.
        from .world import body_report
        ds.body_tracker.track_path = run_dir / "body_track.jsonl"
        if switches.on("ALTA_BODY_BRIDGE"):
            try:
                bridge_listener, _ = await loop.create_datagram_endpoint(
                    lambda: body_report.BodyReports(ds.body_tracker), local_addr=(HOST, body_report.BRIDGE_PORT))
            except OSError as ex:
                print(f"Body bridge listener not started on port {body_report.BRIDGE_PORT}: {ex}")
        print(f"Server is running on {HOST}:{PORT} (this PC only). Full logs: {run_dir}")
        from . import mcp                                # ALTA_MCP: the direct connection for an AI assistant
        assistant = await mcp.start(ds, run_dir)
        if assistant is not None:
            print(f"An assistant on this PC can connect at http://{mcp.HOST}:{assistant.sockets[0].getsockname()[1]}/mcp")

        async def session() -> None:
            nonlocal game, bridge
            if not no_game:
                if friendly is not None:
                    say("Starting the game...")
                if insights:
                    print(f"Unreal Insights recording requested at {client_log.with_suffix('.utrace')}")
                game = launch_game(exe, client_log, community, "" if plain else token, plain, trace,
                                   insights=insights)
                ds.event(f"Launched {exe.name} PID={game.pid} "
                         f"target={'menu' if community else f'{HOST}:{PORT}'}")
                if community:
                    print("Game opens at the menu. Choose Play > Community > Local and join.")
            next_note = 0.0
            next_tail = 0.0

            worker = asyncio.create_task(world_messages(ds))
            second = asyncio.create_task(front.messages()) if front is not ds else None
            typed.listen(ds, loop, say if friendly is not None else print)
            while (elapsed := time.monotonic() - started) < seconds:
                if ds.ends_as:                           # /stop or /initialize, typed here, in the chat or by the assistant
                    await asyncio.sleep(1.0)             # the answer still reaches the chat box
                    for player in list(ds.world_ready):
                        guarded(ds, "putting the game back at its menu", lambda: ds.logout(player))
                    if front is not ds:
                        guarded(ds, "putting the second game back at its menu", front.logout_second)
                    await asyncio.sleep(0.5)
                    break
                if game is not None and game.poll() is not None:
                    ds.event(f"Game exited with code {game.returncode}")
                    if game_tail is not None:
                        game_tail.poll()
                        say(f"The game has closed (exit code {game.returncode})")
                    break
                if (bridge is None and bridge_listener is not None and game is not None
                        and ds.client_calls.get("ServerPlayerWorldReady")):
                    # Started only once the world is up: its memory search would slow the game's loading.
                    bridge = subprocess.Popen(
                        [sys.executable, str(SERVER_ROOT / "tools" / "body_bridge.py"), "--pid", str(game.pid),
                         "--port", str(body_report.BRIDGE_PORT)],
                        stdout=(run_dir / "body_bridge.txt").open("w", encoding="utf-8"), stderr=subprocess.STDOUT)
                if game_tail is not None and elapsed >= next_tail:
                    next_tail = elapsed + 1
                    guarded(ds, "reading the game's log", game_tail.poll)
                if elapsed >= next_note:
                    next_note += 15
                    guarded(ds, "the status line", lambda: print(
                        status_line(ds, elapsed) if friendly is not None else
                        f"t={elapsed:4.0f}s  rx={ds.rx} tx={ds.tx} errors={ds.errors}  {ds.stage(now=True)}", flush=True))
                guarded(ds, "keeping the connection alive", ds.keepalive_tick)
                if front is not ds:
                    guarded(ds, "keeping the second connection alive", front.keepalive_second)
                await asyncio.sleep(0.2)
            worker.cancel()
            if second is not None:
                second.cancel()

        async def session_and_save() -> None:
            try:
                await session()
            finally:                                     # at once: the gateway may wait 10 s for a game that does not answer
                if ds.keeper and (words := ds.keeper.last_words()):
                    print(words, flush=True)
                if front is not ds:
                    guarded(ds, "saving the second player", front.save)

        if gateway:
            from gateway.server import GatewayServer
            try:
                async with GatewayServer().listening():
                    await session_and_save()
            except OSError as ex:
                if ds.rx or game is not None:
                    raise
                taken = f"port 5100: {ex}"
                return 2
        else:
            await session_and_save()
    finally:
        if ds.keeper and (words := ds.keeper.last_words()):
            print(words, flush=True)
        if front is not ds:
            guarded(ds, "ending the second server", front.close)
        if bridge is not None and bridge.poll() is None:
            bridge.terminate()
        ds.body_tracker.heights.save()
        if assistant is not None:
            assistant.close()
        if bridge_listener is not None:
            bridge_listener.close()
        if transport is not None:
            transport.close()
        server_log.removeHandler(handler)
        if friendly is not None:
            root_log.removeHandler(friendly)
        lines = [
            f"Run folder: {run_dir}",
            f"Client: {'none (--no-game)' if no_game else exe.name}"
            f"{' at the menu' if community and not no_game else ''}",
            f"Duration: {time.monotonic() - started:.0f}s",
            f"Received: {ds.rx} datagrams, {ds.rx_bytes} bytes from {len(ds.peers)} source port(s)",
            f"Replied:  {ds.tx} datagrams, {ds.tx_bytes} bytes ({ds.keepalives} of them keep-alives, "
            f"{ds.heartbeats_sent} channel-3 world states); "
            f"channel-3 messages from the game: {getattr(ds, 'alta_rx', 0)}",
            f"Games that connected: {ds.joins}",
            f"Handling errors: {ds.errors}, of them in the world and its messages: {ds.world_errors}",
            f"Behind the game's packets: {ds.lateness.worst:.0f} ms at worst, "
            f"{ds.lateness.late_packets} of {ds.lateness.packets} packets more than {Lateness.WARN_MS:.0f} ms late",
            ds.stopwatch.end(),
            f"Furthest stage: {ds.stage()}",
            "Calls from the game: " + (", ".join(f"{n} x{c}" for n, c in ds.client_calls.items()) or "none"),
            f"Raw bytes: {ds.rx_path}",
            "",
            "Client timeline (from client.log):",
            *client_timeline(client_log),
        ]
        ds.event(f"STOP received={ds.rx} replies={ds.tx} errors={ds.errors} stage={ds.stage()}")
        lines += ["", *ds.end_decode()]
        ds.close()
        (run_dir / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print()
        print("\n".join(lines))
        if game is not None and game.poll() is None:
            print("\nThe game is still open. Close it when you are done.")
        if taken:
            print("\nNOT STARTED: another server is already running on this PC. Go to its window and type   stop"
                  f"\nthen start this one again. Nothing was changed or saved here. ({taken})")
    return typed.AGAIN if ds.ends_as == "again" else 0


def main() -> None:
    ap = argparse.ArgumentParser(description="run the active responder against the game once")
    ap.add_argument("--seconds", type=int, default=240,
                    help="stop after this long (default 240; 0 = run until the window is closed with Ctrl+C)")
    ap.add_argument("--community", action="store_true",
                    help="open at the menu instead of connecting directly")
    ap.add_argument("--original", action="store_true",
                    help="kept for old commands; there is only one client exe now (AltaClient-Win64-Test.exe)")
    ap.add_argument("--token", default=TEST_TOKEN,
                    help="EncryptionToken put on the connect address (default: a local test value)")
    ap.add_argument("--no-token", action="store_true", help="connect with no EncryptionToken")
    ap.add_argument("--log", choices=("off", "normal", "trace", "scripts", "ui"), default="normal",
                    help="game logging: off = the game's own defaults (fastest), normal = "
                         "network and Alta categories (default), trace = verbose: per-actor and "
                         "per-packet detail (use this for test runs; the log gets large)")
    ap.add_argument("--trace", action="store_true", help="same as --log trace")
    ap.add_argument("--insights", action="store_true",
                    help="record Unreal timing and networking in client.utrace beside client.log")
    ap.add_argument("--spawn", action="append", metavar="NAME[:PADBITS]",
                    help="actor to spawn after the join (repeatable; default: game state, then player controller)")
    ap.add_argument("--no-player", action="store_true",
                    help="send no actors after the join")
    ap.add_argument("--plain", action="store_true",
                    help="no token, and ask the client not to require encryption")
    ap.add_argument("--no-game", action="store_true", help="start the services only")
    ap.add_argument("--no-gateway", action="store_true", help="do not start the ws gateway")
    ap.add_argument("--console", choices=("plain", "technical"), default="plain",
                    help="plain = short sentences on what is happening (default); "
                         "technical = the raw server log lines")
    args = ap.parse_args()
    normal_start.apply()
    os.environ.setdefault("ALTA_CHAT_MESSAGES", "0")     # /debuginfo turns them on (chat.py)
    if args.insights and args.no_game:
        ap.error("--insights needs this launcher to start the game")
    if args.seconds == 0:
        if args.no_game:
            os.environ.setdefault("ALTA_SAVE", "1")
            os.environ.setdefault("ALTA_BOW_DRAW", "1")
            os.environ.setdefault("ALTA_TRACER", "arrow")
        args.seconds = 7 * 24 * 3600          # no limit in practice
    elif not 5 <= args.seconds <= 1800:
        ap.error("--seconds must be 0 (no limit) or between 5 and 1800")
    try:
        sys.exit(rhythm.run(run(args.seconds, community=args.community, no_game=args.no_game,
                                original=args.original, plain=args.plain,
                                trace="trace" if args.trace else args.log, player=not args.no_player, spawns=args.spawn,
                                token="" if args.no_token else args.token,
                                gateway=not args.no_gateway, console=args.console, insights=args.insights)))
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
