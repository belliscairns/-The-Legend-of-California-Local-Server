"""Write timestamped join timelines for runs, so they can be compared side by side.

For each run folder it reads client.log (the game) and events.txt (the server) and writes
<run>/timeline.txt: one line per notable event, with the clock time and the seconds since
the game started joining ("Browse: 127.0.0.1"). Noise (rendering, audio, repeated mock
calls) is left out. It also writes logs/compare/compare-<time>.txt: the main milestones of
every run in one table, with the first run that misses a milestone marked "--- missing".

Usage (from alta-local-server):
    python tools/timeline.py respond-20261221-110106 respond-20261221-110312 respond-20261221-105914
    python tools/timeline.py --first-join respond-20261221-111628 respond-20261221-112004
The second form writes only milestone names and timings relative to the first server join.
Run folders may be given as names (looked up in logs/) or full paths.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

LOGS = Path(__file__).resolve().parents[1] / "logs"

NOISE = re.compile(
    r"Niagara|LogRenderer|\]r\.|LogSlate|LogAudio|MeshMixer|SkeletalMeshMerge|LogRHI|LogFSR|LogTexture|PSO|"
    r"Failed to find object|GetFriendsList|LogD3D|LogShader|BlendShapeWaterData|GetCurrentClient|GetUserId|"
    r"FlushNotifications|LogStreamline|LogDLSS|LogRenderTargetPool|located at address|LogConfig: Set CVar|"
    r"LogConsoleManager|LogStaticMesh|LogPakFile|LogCsvProfiler|Reallocating detail texture|LogTerrainSceneBuffers|"
    r"over budget and eviction|LogMaterial|LogChaos|LogAkAudio|LogLinker|LogUObjectHash")

# (label, pattern in the game log or the server log)
MILESTONES = [
    ("game starts joining", "G", r"LogNet: Browse: 127"),
    ("server: handshake", "S", r"\[M1\] handshake: valid Response"),
    ("server: login", "S", r"\[M2\] Login from"),
    ("game: welcomed", "G", r"Welcomed by server"),
    ("game: map loaded", "G", r"TravelCompleted"),
    ("server: join", "S", r"\[M3\] Join from"),
    ("game: player input set up", "G", r"Enhanced Input local player"),
    ("server: began play received", "S", r"client began play"),
    ("server: world settings sent", "S", r"ClientSendGameParams"),
    ("game: NetId dictionary", "G", r"Preloaded NetId dictionary"),
    ("game: zones generated", "G", r"Generating Zones took"),
    ("game: voxel runtime ready", "G", r"Voxel runtime for actor .* is ready"),
    ("game: terrain created", "G", r"Created voxel runtime"),
    ("server: world ready", "S", r"ServerPlayerWorldReady"),
    ("game: closed", "G", r"LogExit: Preparing to exit|RequestExit"),
]

GAME_TIME = re.compile(r"^\[(\d{4})\.(\d\d)\.(\d\d)-(\d\d)\.(\d\d)\.(\d\d):(\d{3})\]")
SERVER_TIME = re.compile(r"^(\d\d):(\d\d):(\d\d)\.(\d{3}) ")


def game_events(path: Path):
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = GAME_TIME.match(line)
        if m:
            y, mo, d, h, mi, s, ms = map(int, m.groups())
            yield datetime(y, mo, d, h, mi, s, ms * 1000), line[m.end():]


def server_events(path: Path, day: datetime):
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = SERVER_TIME.match(line)
        if m:
            h, mi, s, ms = map(int, m.groups())
            stamp = day.replace(hour=h, minute=mi, second=s, microsecond=ms * 1000)
            # Server logs have no date. Short sessions can straddle midnight.
            if stamp - day > timedelta(hours=12):
                stamp -= timedelta(days=1)
            elif day - stamp > timedelta(hours=12):
                stamp += timedelta(days=1)
            yield stamp, line[m.end():]


def run_dir(arg: str) -> Path:
    p = Path(arg)
    return p if p.is_dir() else LOGS / arg


def timeline(run: Path):
    game = list(game_events(run / "client.log")) if (run / "client.log").is_file() else []
    if not game:
        return None, {}
    start = next((t for t, text in game if "LogNet: Browse: 127" in text), None)
    if start is None:
        return None, {}
    server = list(server_events(run / "events.txt", start)) if (run / "events.txt").is_file() else []
    rows = [(t, "game  ", text) for t, text in game if not NOISE.search(text) and t >= start.replace(second=0) ]
    rows += [(t, "server", text) for t, text in server
             if re.search(r"ds\.(server|sim)|ERROR|WARNING", text) and "RX #" not in text]
    rows.sort(key=lambda r: r[0])
    marks = {}
    for label, who, pat in MILESTONES:
        src = game if who == "G" else server
        hit = next((t for t, text in src if t >= start and re.search(pat, text)), None)
        marks[label] = hit
    out = run / "timeline.txt"
    with out.open("w", encoding="utf-8") as f:
        f.write(f"Timeline for {run.name}; 0.000 = the game starts joining ({start:%H:%M:%S.%f})\n\n")
        f.write("Milestones:\n")
        for label, _, _ in MILESTONES:
            t = marks[label]
            f.write(f"  {label:32s} {'--- missing' if t is None else f'{t:%H:%M:%S.%f}'[:-3] + f'  +{(t - start).total_seconds():8.3f}s'}\n")
        f.write("\nAll events (game and server, noise removed):\n")
        for t, who, text in rows:
            f.write(f"{t:%H:%M:%S.%f}"[:-3] + f"  {(t - start).total_seconds():+9.3f}s  {who}  {text[:220]}\n")
    return start, marks


JOIN_STEPS = [
    ("client static world init", "G", "Initializing static world with voxel data"),
    ("client California loaded", "G", "Load map complete /Game/Alta/Levels/World/AltaCalifornia"),
    ("client travel complete", "G", "TravelCompleted"),
    ("server join", "S", "-> JOINED"),
    ("server game state spawn", "S", "-> spawn gamestate"),
    ("server controller spawn", "S", "-> spawn pc "),
    ("server joined split message", "S", "joined a split message"),
    ("server saw begin play", "S", "client began play"),
    ("server sent settings", "S", "ClientSendGameParams"),
    ("client dictionary loaded", "G", "Preloaded NetId dictionary"),
    ("client generated zones", "G", "Generating Zones took"),
    ("client created terrain", "G", "Created voxel runtime"),
    ("server saw world ready", "S", "ServerPlayerWorldReady"),
]


def first_join(run: Path):
    """Bound both logs to one attempt. Never silently substitute a later success."""
    if not all((run / name).is_file() for name in ("client.log", "events.txt")):
        return None
    game = list(game_events(run / "client.log"))
    index = next((i for i, (_, msg) in enumerate(game) if "LogNet: Browse: 127." in msg), None)
    if index is None:
        return None
    start = game[index][0]
    stop = next((t for t, msg in game[index + 1:] if re.search(
        r"LogNet: Browse:|NetworkFailure:|LogExit: Preparing to exit|LogWorld: BeginTearingDown for "
        r"/Game/Alta/Levels/World/AltaCalifornia|LoadMap: /Game/Alta/Levels/Shell/AltaShell", msg)), None)
    server = list(server_events(run / "events.txt", start))
    def in_attempt(t):
        return t >= start and (stop is None or t < stop)

    sources = {"G": game[index:], "S": server}
    marks = {label: next((t for t, msg in sources[who] if in_attempt(t) and marker in msg), None)
             for label, who, marker in JOIN_STEPS}
    join = marks["server join"]
    if join is None:
        return None
    return {label: (t - join).total_seconds() if t is not None else None
            for label, t in marks.items()}


def compare_joins(runs):
    results = [(run.name, first_join(run)) for run in runs]
    lines = ["First local attempt only. Seconds from server join. A dash means no matching log entry.",
             "Client and server clocks can differ slightly. Server spawn logs do not prove client receipt.", ""]
    for name, row in results:
        if row is None:
            lines.append(f"{name} skipped (missing logs or first attempt did not reach join)")
    usable = [(name, row) for name, row in results if row is not None]
    if usable:
        labels = [label for label, _, _ in JOIN_STEPS]
        lines.append(f"{'milestone':30s}" + "".join(f"{name:>26s}" for name, _ in usable))
        for label in labels:
            cells = ["-" if row[label] is None else f"{row[label]:+.3f}" for _, row in usable]
            lines.append(f"{label:30s}" + "".join(f"{cell:>26s}" for cell in cells))
        out = LOGS / "compare" / f"first-join-{datetime.now():%Y%m%d-%H%M%S-%f}.txt"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Wrote {out}")
    print("\n".join(lines))
    return 0 if len(usable) == len(results) else 1


def main() -> int:
    if sys.argv[1:2] == ["--first-join"]:
        if len(sys.argv) > 2:
            return compare_joins([run_dir(a) for a in sys.argv[2:]])
        print(__doc__)
        return 1
    runs = [run_dir(a) for a in sys.argv[1:]]
    if not runs:
        print(__doc__)
        return 1
    results = []
    for run in runs:
        start, marks = timeline(run)
        if start is None:
            print(f"{run.name}: no join found in client.log")
            continue
        print(f"Wrote {run / 'timeline.txt'}")
        results.append((run.name, start, marks))
    if len(results) < 2:
        return 0
    compare = LOGS / "compare"
    compare.mkdir(exist_ok=True)
    out = compare / f"compare-{datetime.now():%Y%m%d-%H%M%S}.txt"
    width = 26
    with out.open("w", encoding="utf-8") as f:
        f.write("Seconds after the game starts joining. '--- missing' = never happened in that run.\n\n")
        f.write(f"{'milestone':32s}" + "".join(f"{name[-15:]:>{width}s}" for name, _, _ in results) + "\n")
        for label, _, _ in MILESTONES:
            cells = []
            for _, start, marks in results:
                t = marks.get(label)
                cells.append("--- missing" if t is None else f"+{(t - start).total_seconds():.3f}s")
            f.write(f"{label:32s}" + "".join(f"{c:>{width}s}" for c in cells) + "\n")
    print(f"Wrote {out}")
    print(out.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
