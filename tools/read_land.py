"""Teaches the server the land you walk through, while you play. Started by hand ("test tools\\read_land.bat") or by the start file
in a second window; a second one beside a running one ends at once (alone).

Why: the game draws the trees, rocks and plants of the world itself and tells the server nothing about them. The server only
knows the places in data/foliage_places.json and data/plant_grids.json. Until 25 December that was ONE circle of 750 m, so F
and the axe did nothing at any plant or tree outside it (the player's report "F does not work on lots of things").

What it does, until the game is closed: every EVERY seconds, sooner near the end of the known land (pause), it runs
the two tools that were run by hand before
(emulator_out/swarm4/on-screen/real-trees/foliage_peek.py and emulator_out/swarm12/seedling_hide/read_grids.py), at the
lowest priority. Both only READ the running game's memory; nothing is written to it. The server never does that itself.
The new places are given to the server only when the land around you is not known yet: it loads the files anew each time.
What was read before is kept, so land has to be walked only once.

In land that is known the second tool was never run again, so a grid that it had read half there stayed so for good (28 December 2026,
the owner's notes 68 and 69: a felled pine and a broken rock stayed drawn, well inside land that was read). Now it is run there
too when a tree, rock or plant drawn within NEAR of the player has no place in data/plant_grids.json (missing: the server's own test,
ds/world/plant_gone.py): once at a place, and again STEP further on, but no plant asks more than TRIES times: 8,398 of the 59,948 drawn
ones have no grid (MEASURED in the owner's files), and whether a second reading gives it is not known.
NOT RUN on the game since (the stand-ins: tests/test_read_land.py).

    python tools/read_land.py            until the game is closed (it may be started before the game)
    python tools/read_land.py --stay     for the start file: after the game it waits for the next one, until none came for WAIT seconds
    python tools/read_land.py --once     one reading
Exit code 0: the end. 1: the game never came, or --once could not read. Untested on the running game as a loop (25 December)."""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "alta-local-server" / "data"
TREES = ROOT / "emulator_out" / "swarm4" / "on-screen" / "real-trees" / "foliage_peek.py"
GRIDS = ROOT / "emulator_out" / "swarm12" / "seedling_hide" / "read_grids.py"
LIVE, SPARE = "foliage_places.json", "foliage_places.reading.json"
EVERY = 45.0                 # seconds between two readings; a walk covers about 190 m in that time, a sprint 255 m
SPRINT = 567.0               # SEEN in the owner's log of 28 December: units a second; a horse is faster, that is measured on the way (pause)
TOOK, SOONEST = 10.0, 10.0   # OURS, seconds: what one reading takes; the shortest wait
RADIUS = 750                 # metres; foliage_peek.py writes less where the loaded land ends sooner
AROUND = 20000.0             # units: so much land around the player has to be known
WAIT, GONE = 1800.0, 4       # seconds until the game must be there; so many empty readings in a row are its end
LONGEST = 300                # seconds for one tool
GRID_FILE = "plant_grids.json"
NEAR, STEP = 10000.0, 5000.0 # OURS, units: a plant without a grid this near the player asks for the grids again; the next time this far on
SAME, SQUARE, SHIFT = 6.0, 3200.0, 816000.0        # as ds/world/plant_gone.py (this tool stands alone: it imports nothing of the server)
KINDS = ("tree", "rock", "pick")                   # as ds/world/foliage.py: what the server lets one gather
TRIES = 2                    # OURS: so many times a plant without a grid asks for the grids while this tool runs
_grids_read: dict = {}       # the data folder -> where the player stood when the grids were last read again in known land
_asked: dict = {}            # the data folder -> {(mesh, its place): how many readings of the grids it was near and lacking at}
_stood: dict = {}            # the data folder -> (x, y, when, how fast since the reading before, how far to the end of the known land)


def newest(raw: dict) -> tuple | None:
    """Where the player stood at the last reading, and how far it goes."""
    areas = raw.get("areas") or ()
    return tuple(areas[-1][:3]) if areas else None


def _near(raw: dict, x: float, y: float) -> set:
    return {(round(r[0]), round(r[1]), round(r[2])) for rows in raw.get("places", {}).values() for r in rows
            if math.hypot(r[0] - x, r[1] - y) <= AROUND}


def is_news(live: dict, read: dict) -> bool:
    """The land around the player is not in the server's file yet, or something in it is missing there."""
    here = newest(read)
    if here is None:
        return False
    if live.get("seed") != read.get("seed"):
        return True
    x, y, far = here
    known = any(math.hypot(a[0] - x, a[1] - y) + min(AROUND, far) <= a[2] for a in live.get("areas") or ())
    return not known or bool(_near(read, x, y) - _near(live, x, y))


def missing(grids: dict, read: dict, x: float, y: float) -> list:
    """[(mesh, its place)] of the trees, rocks and plants drawn within NEAR of (x, y) that have no place in the file of the grids: their
    grid was not read, or read wrong. As the server looks it up: a place of the same mesh within SAME; one on its square's corner line is none."""
    kinds = read.get("meshes") or {}
    near = [(mesh, tuple(r[:3])) for mesh, rows in (read.get("places") or {}).items() if (kinds.get(mesh) or {}).get("kind") in KINDS
            for r in rows if math.hypot(r[0] - x, r[1] - y) <= NEAR]
    if not near:
        return []
    wanted, have = {mesh for mesh, _ in near}, {}
    for grid in grids.get("grids") or ():
        if grid.get("mesh") not in wanted:
            continue
        a, b = grid["key"][:2]
        for px, py, pz in grid["at"]:
            if (all(map(math.isfinite, (px, py, pz))) and math.hypot(px - x, py - y) <= NEAR + SAME
                    and abs(px + SHIFT - a * SQUARE) >= 0.05 and abs(py + SHIFT - b * SQUARE) >= 0.05):
                have.setdefault(grid["mesh"], []).append((px, py, pz))
    return [(mesh, at) for mesh, at in near if not any(math.dist(p, at) <= SAME for p in have.get(mesh, ()))]


def grids_again(data: Path, read: dict) -> list:
    """In land that is known: which plants near the player lack a grid and ask for a new reading of the grids; else [].
    Once at a place (read_once notes where the grids were read) and again STEP further on, and each plant TRIES times at most: what
    the game does not give then comes no sooner, and every walk through the same land would read it all again."""
    here = newest(read)
    if here is None:
        return []
    x, y, _far = here
    last = _grids_read.get(data)
    if last is not None and math.hypot(last[0] - x, last[1] - y) < STEP:
        return []
    asked = _asked.get(data, {})
    try:
        return [one for one in missing(_load(data / GRID_FILE), read, x, y) if asked.get(one, 0) < TRIES]
    except (TypeError, ValueError, KeyError, IndexError):        # a file that is not what it should be: the server says so itself
        return []


def _note(data: Path, areas, read: dict, now: float) -> None:
    """Where the player stands, how fast he came there, and how far the land the server knows goes on from there."""
    here = newest(read)
    if here is None:
        return
    x, y, _far = here
    before = _stood.get(data)
    fast = math.hypot(x - before[0], y - before[1]) / (now - before[2]) if before is not None and now > before[2] else 0.0
    _stood[data] = x, y, now, fast, max((a[2] - math.hypot(a[0] - x, a[1] - y) for a in areas), default=0.0)


def pause(data: Path = DATA) -> float:
    """Seconds until the next reading: EVERY, or sooner when a sprint (or as fast as he just rode) would leave the known land before the
    next reading is done. 45 s at a sprint are 255 m, and a reading is only asked for when the known land ends within AROUND, 200 m."""
    if data not in _stood:
        return EVERY
    _x, _y, _now, fast, left = _stood[data]
    return min(EVERY, max(SOONEST, left / max(SPRINT, min(fast, 3.0 * SPRINT)) - TOOK))      # faster than that he was set down elsewhere


def _load(path: Path) -> dict:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def give(source: Path, target: Path) -> None:
    """The whole file or nothing: the server may look at any moment. Windows refuses while it reads: again a moment later."""
    spare = target.with_suffix(".json.new")
    shutil.copyfile(source, spare)
    for attempt in range(20):
        try:
            os.replace(spare, target)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.1)


def tool(*command: str) -> tuple[int, str]:
    """Runs one tool to its end. -> (its exit code, what it said)."""
    flags = getattr(subprocess, "IDLE_PRIORITY_CLASS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        done = subprocess.run([sys.executable, *command], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              errors="replace", timeout=LONGEST, creationflags=flags)
    except subprocess.TimeoutExpired:
        return 1, f"it took longer than {LONGEST} s and was stopped"
    return done.returncode, done.stdout or ""


def read_once(data: Path = DATA, run=tool, say=print, clock=time.monotonic) -> str:
    """One reading. -> "no game", "nothing" (read, but no land), "known" or "new"."""
    live, spare = data / LIVE, data / SPARE
    if live.exists():
        shutil.copyfile(live, spare)                     # foliage_peek.py adds to what is in it
    elif spare.exists():
        spare.unlink()
    code, text = run(str(TREES), "--radius", str(RADIUS), "--out", str(spare))
    last = (text.strip().splitlines() or [""])[-1]
    if code != 0:
        if code == 3:
            return "nothing"                             # the land around the player is still loading
        say(f"  not read: {last}")
        return "no game"
    read = _load(spare)
    known = _load(live)
    news = is_news(known, read)
    _note(data, (read if news else known).get("areas") or (), read, clock())
    lack = [] if news else grids_again(data, read)
    if not news and not lack:
        return "known"
    # which drawn plant is which, so that a harvested one can go. --drawn: what the first tool has just read, so that a grid read
    # right is not written over with another grid's places (read_grids.py, stays)
    code, text = run(str(GRIDS), "--drawn", str(spare))
    if code != 0:
        say("  the plants can be harvested, but stay drawn: " + (text.strip().splitlines() or ["?"])[-1])
    else:
        _grids_read[data] = tuple(newest(read)[:2])
        asked = _asked.setdefault(data, {})
        for one in lack:
            asked[one] = asked.get(one, 0) + 1
    if not news:
        if code == 0:
            say(f"  known land: {len(lack)} trees, rocks or plants near you had no grid, so the grids were read again")
        return "known"
    give(spare, live)
    x, y, far = newest(read)
    say(f"  new land: {far / 100:.0f} m around {x:.0f}, {y:.0f}; "
        f"{sum(map(len, read['places'].values()))} trees, rocks and plants are known now")
    return "new"


def loop(once=read_once, say=print, sleep=time.sleep, clock=time.monotonic, wait=pause, stay=False) -> int:
    began, seen, empty, ended = clock(), False, 0, False
    while True:
        try:
            found = once()
        except OSError as ex:                            # a file that is held for a moment: the next reading does it
            say(f"  not written: {ex}")
            found = "nothing"
        if found in ("new", "known"):
            seen, empty = True, 0
        elif found == "no game":
            empty += 1
            if seen and empty >= GONE:
                say("The game is closed. What was read is kept.")
                if not stay:
                    return 0
                ended, seen, empty, began = True, False, 0, clock()          # --stay: the next game of the same evening
                _stood.clear()
            if not seen and clock() - began > WAIT:
                say("No other game was started." if ended else "The game was not found.")
                return 0 if ended else 1
        sleep(wait() if seen and not empty else 15.0)


_one = None                  # the mark of this running tool, held until it ends


def alone(name: str = "Local\\alta_local_server_read_land") -> bool:
    """Is this the only read_land that runs? Two of them would write the same files (the start file may open one, and the bat is still
    there to be started by hand). A named mark of Windows that goes with the process; elsewhere always yes."""
    global _one
    if os.name != "nt":
        return True
    import ctypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    mark = kernel.CreateMutexW(None, 0, name)
    if mark and ctypes.get_last_error() == 183:          # ERROR_ALREADY_EXISTS
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel.CloseHandle(mark)
        return False
    _one = mark
    return True


def main(argv: list) -> int:
    if "--once" in argv:
        found = read_once()
        print(found)
        return 0 if found in ("new", "known") else 1
    if not alone():
        print("The land is being read already, in another window. This one is not needed.")
        return 0
    print("Reading the land around you while you play. Leave this window open; it ends "
          + ("when no other game comes for half an hour." if "--stay" in argv else "with the game."))
    print("A line comes for every piece of new land. Before that line, F and the axe do nothing there.")
    try:
        return loop(stay="--stay" in argv)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
