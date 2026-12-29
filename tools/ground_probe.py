"""The hidden-game instrument for the ground (swarm 18, step 6 of the ground plan): where does the body really come to stand?

    python tools/ground_probe.py                              the sets of places there are; starts nothing
    python tools/ground_probe.py --show control               the steps of that set and what a run of it would be; starts nothing
    python tools/ground_probe.py --run control [--set ALTA_X=1] [--queue 900]
                                                              ONE hidden run (tools/hidden_run.py) that visits the set, then reads it
    python tools/ground_probe.py --read logs/respond-... [--of control] [--set ALTA_X=1] [--gate]
                                                              a finished run: per place "measured: difference N" or "not measured"
    python tools/ground_probe.py --stands logs/respond-...    any run: every place the body stood still at, against every ground
    python tools/ground_probe.py --make --truth F --tail F    writes tools/ground_probe_places.json anew
    python tools/ground_probe.py --tap W 0.25                 a step of the run itself: holds that key in the game so long

What a run does at each place (the steps are hidden_run's own: a chat command, "until N TEXT", "program"):
  1. /tp x y height puts the test character 150 to 300 ABOVE the ground expected there (READ commands.cmd_tp: three numbers are taken as
     they are). The body was only ever seen to settle by itself when it was put above the ground.
  2. it waits for the server's own line "[BODY] standing still at" (READ body_report.py, to_send): the game's own report has not
     moved for 2 seconds and lies more than 1 unit from where the body was put. A body that hangs where it was put, because the ground
     under it is not loaded, writes no such line.
  3. /coords, then the key W is held for a quarter of a second (about 150 units, see WALK_SECONDS), and it waits for the line again.
The reading takes everything from the run's events.txt. A place counts as measured only when a standing line lies under the height the
body was put at; everything else is "not measured" and says why. Nothing that was not measured is ever counted as good.
The second reading, after the walk, counts too: at the control set (dry land without a step all round, so the files know it wherever the body
walks) it is held against the game's 1 m files, with --gate against the server's own land as well. In every set a place without a second
reading keeps the run from ending with 0. How a run ends: 0 all measured and nothing differs, 2 something differs, 3 something was not measured.

"difference" is always: where the body stood, less the ground asked. Plus means the body stands higher than that ground says.
The grounds asked: what the list of places keeps (the old feet, the pad of an outpost), the server's own land as this process loads it
(with --set the switches of the run), that land with the server's settlements and outpost pads laid in (true_ground.low, with the two
switches of the start file that shape it, SITE_SWITCHES), the game's own 1 m ground read from its files (when the game and
emulator_out/recovered/tools/utoc_read.py are on this PC; --project says where), and every other ground the yardstick
(tools/ground_check.py, GROUNDS) knows, when that tool is there. --ground module:function asks one more.
The outposts and the sites are there in every hidden run: the game works them out by itself from the world's number (READ outposts.py), 622
without a word about it (READ switches.py, ALTA_WORLD_SEED). ALTA_POI_FILTER would leave some out: a run of the probe refuses it.

Rules of every run (hidden_run keeps them): no window, no sound, never beside another open game, ALTA_SAVE=0 (never the owner's
character). This tool is no part of the server: it changes nothing the server answers, and reads no setting of its own.
NOT SEEN in the game yet: no run of it was made when it was written (28 December 2026). Offline: tests/test_ground_probe.py."""
from __future__ import annotations

import argparse
import array
import importlib
import importlib.util
import json
import math
import os
import re
import struct
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PLACES = Path(__file__).with_name("ground_probe_places.json")
STANDS = "[BODY] standing still at"                      # READ body_report.py: the line the server writes when the body rests
LOAD_WAIT = 60                                           # READ body_report.JUMP_SECONDS: far ground took up to 52.6 s to load (MEASURED there)
WALK_WAIT = 8                                            # OURS: the line comes 2 s after the body stops (READ body_report.REST_SECONDS)
# How far a held key takes the body: its seconds x the walking speed, there is next to no time of getting going. MEASURED in the owner's play of
# 28 December (run 154851, at ALTA_WALK_SPEED=425; frames of the key against the reported places): 0.14 s: 61 units, 0.26 s: 116, 0.35 s: 152
# to 156. A hidden run without other switches has 600 (READ switches.py); the run says it all the same, so that 0.25 s stays 150.
WALK_KEY, WALK_SECONDS, WALK_SPEED = "W", 0.25, 600
DROP_SURE, DROP_UNSURE = 150, 200                        # OURS, within the plan's 150 to 300: so far above the highest ground known there
DROP_SITE = 250                                          # OURS: inside a site where the old feet are the ground: so far above THEM (the files' ground lies up to 300 over them)
FALL_MOST = 550.0                                        # OURS, under sim.THROUGH = 600 (READ): a body 600 under its place is "fallen through" and put back
WITHIN = 5.0                                             # the plan's gate: "standing places all within 5"
PAD_WITHIN = 15.0                                        # MEASURED at Woodworking, the one proven pad: 40 old feet on it lie 12.4 under to 0.1 over it
SPOT, NEAR, HUNG = 10.0, 25.0, 5.0                       # OURS: so near the place sideways it is the same spot; so near it has not walked; so near the put height it hangs
WALK_FAR = 1500.0                                        # OURS: further than this it was not this place's walk
JOIN_SECONDS, PLACE_SECONDS = 150, 76                    # OURS: what --longest allows for the join and for one place at its worst
START = (-282038.0, -89212.0)                            # READ logs of 28 December ("Movement at -282038,-89212,15"): where a new character stands
SETS = ("control", "outposts", "clumps", "wreck")
WALK_HELD = "control"                                    # the one set whose reading after the walk has a right answer: make() took only places the files know 3 m all round
CONTROL, TELLING = 12, 4                                 # OURS: places of the control set; so many of them where the 8 m map is 15 or more off
SITE_SWITCHES = ("ALTA_PLACE_GROUND", "ALTA_GROUND_SPOTS")      # what the server's ground of the sites asks besides (READ ground_check.SHOWN)
OLD_FEET, PAD, FILES, LAND, KNOWN = "the old feet", "the outpost's pad", "the game's 1 m files", "the server's land", "the server's land with its sites and pads"

CLOCK = re.compile(r"^(\d\d):(\d\d):(\d\d)[.,](\d+) ")
JUMP = re.compile(r"\[BODY\] jump \d+: from (-?[\d.]+), (-?[\d.]+), (-?[\d.]+) to (-?[\d.]+), (-?[\d.]+), (-?[\d.]+) ")
THERE = re.compile(r"\[BODY\] jump \d+: the game reports itself there after ([\d.]+) s")
NEVER = "the game did not go there"
STOOD = re.compile(r"\[BODY\] standing still at (-?[\d.]+), (-?[\d.]+), (-?[\d.]+) ")
BACK = "[WORLD] the player fell through the ground: put back"
VIEW = re.compile(r"\[BODY\] the game reports its (first-person eye|view point), (-?\d+) above the body")
LOOKS = re.compile(r"\[COMMAND\] /coords: .*looking ([\w-]+) \(yaw (-?\d+), pitch (-?\d+)\)")
REFUSED = re.compile(r"\[COMMAND\] /tp: (Not done: .*)")
JOINED = re.compile(r"world ready.* Movement at (-?[\d.]+),(-?[\d.]+),(-?[\d.]+)")


# --- the list of places -----------------------------------------------------------------------------------------------
def places(path: Path = PLACES) -> dict:
    """{set: [place, ...]}; a place is {"name", "x", "y", "put", "grounds": {name: height}, "expect", "what"}."""
    return json.loads(Path(path).read_text(encoding="utf-8"))["sets"]


def chosen(name: str, path: Path = PLACES) -> list:
    """The places of one set, or of several ("control+wreck"), or of all ("all")."""
    sets = places(path)
    names = list(sets) if name == "all" else name.split("+")
    unknown = [n for n in names if n not in sets]
    if unknown:
        raise ValueError(f"there is no set {' or '.join(unknown)}; there are {', '.join(sets)}")
    return [dict(p, set=n) for n in names for p in sets[n]]


# --- the steps of a run -----------------------------------------------------------------------------------------------
def tap_step(port: int = 0) -> str:
    """The step that holds W for a moment: this file itself, started by hidden_run's "program" (both paths may have spaces)."""
    return f'program "{sys.executable}" "{Path(__file__).resolve()}" --tap {WALK_KEY} {WALK_SECONDS:g}' + (f" --port {port}" if port else "")


def steps(some: list, port: int = 0) -> list:
    """What hidden_run does, in order. /god first: a fall of two metres must not hurt the test character."""
    out = ["/god"]
    for p in some:
        out += [f"/tp {p['x']} {p['y']} {p['put']}", f"until {LOAD_WAIT} {STANDS}", "/coords", tap_step(port), f"until {WALK_WAIT} {STANDS}"]
    return out


def longest(some: list) -> int:
    """Seconds after which the server ends by itself, should every place take its longest."""
    return JOIN_SECONDS + PLACE_SECONDS * len(some)


def run_arguments(some: list, pairs: list, queue: float, result: Path, slot: int = 1) -> list:
    """The arguments of tools/hidden_run.py for one run of these places. ALTA_TEST_VIEW=1 is what /game needs (READ view_test.py)."""
    for pair in pairs:
        if pair.startswith("ALTA_SAVE=") and pair != "ALTA_SAVE=0":
            raise ValueError("a run of the probe never uses a saved character: ALTA_SAVE stays 0")
        if pair.startswith("ALTA_POI_FILTER=") and pair != "ALTA_POI_FILTER=":
            raise ValueError("ALTA_POI_FILTER leaves sites out of the world: their ground would not be there")
    sets = ["ALTA_SAVE=0", "ALTA_TEST_VIEW=1", f"ALTA_WALK_SPEED={WALK_SPEED}", *(p for p in pairs if p != "ALTA_SAVE=0")]
    port = 0 if slot == 1 else 5111                      # READ hidden_run.use_slot: the second slot's direct connection
    return [*(x for pair in sets for x in ("--set", pair)), "--longest", str(longest(some)), "--world", "2", "--queue", f"{queue:g}",
            "--slot", str(slot), "--result", str(result), *steps(some, port)]


def tap(key: str, seconds: float, port: int = 0) -> str:
    """Holds a key in the game itself, as a finger does (READ view_test.py: /game Input.+key W ... Input.-key W)."""
    from tools import hidden_run
    if port:
        hidden_run.mcp.PORT = port
    down = up = "no answer"
    try:
        down = hidden_run.ask(f"/game Input.+key {key}")
        time.sleep(seconds)
    finally:                                             # a key that stayed down would walk through all the places after this one
        up = hidden_run.ask(f"/game Input.-key {key}")
    return f"{key} held {seconds:g} s: {down} / {up}"


# --- the grounds ------------------------------------------------------------------------------------------------------
class GameFiles:
    """The game's own ground of 1 m cells, read from its files as they are; no key is needed, and none is looked for.
    READ (the plan's step 3, and scratchpad map/judge/j1.py): 256 files SVD_AltaCalifornia_X_Y_0, X along x and Y along y; between the
    two tags "CDVA" lie the packed levels, and right before the closing tag a table of 9 rows (packed size, plain size, offset from the
    first tag + 12), the first row being the 1 m level; unpacked (zlib) it is 1024 x 1024 numbers of 16 bits, row = y, column = x.
    height = -2045 + number x 74100 / 65535; the map's corner is x = y = -816000; a cell is 100.
    A cell is split into two triangles along the corner (0,0) to (1,1): a FIT, the best one (MEASURED by the judge on 241 standing
    places: nine of ten within 0.12), not read from the program."""
    FOLDER = "Alta/Content/Alta/Levels/World/LevelData/_Generated/"
    LOW, STEP, CORNER, CELL, SIDE, TILES = -2045.0, 74100.0 / 65535.0, -816000.0, 100.0, 1024, 16

    def __init__(self, project: Path) -> None:
        reader = Path(project) / "emulator_out" / "recovered" / "tools" / "utoc_read.py"
        spec = importlib.util.spec_from_file_location("utoc_read_of_the_project", reader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)                  # FileNotFoundError when it is not there
        self.game = module.Container()                   # SystemExit or OSError when the game's files are not there or not readable
        self.tiles: dict = {}

    def _tile(self, a: int, b: int):
        if (a, b) not in self.tiles:
            self.tiles[(a, b)] = self._read(a, b)
        return self.tiles[(a, b)]

    def _read(self, a: int, b: int):
        """One tile's 1 m level, or None when the file is not of the form above (a sea tile holds one value: not read here)."""
        number = self.game.files.get(f"{self.FOLDER}SVD_AltaCalifornia_{a}_{b}_0.uasset")
        if number is None:
            return None
        raw = self.game.read(number)
        first, last = raw.find(b"CDVA"), raw.rfind(b"CDVA")
        if first < 0 or last - 9 * 16 <= first:
            return None
        packed, plain, offset = struct.unpack_from("<IIQ", raw, last - 9 * 16)
        if plain != self.SIDE * self.SIDE * 2:
            return None
        try:
            data = zlib.decompress(raw[first + 12 + offset:first + 12 + offset + packed])
        except zlib.error:
            return None
        return array.array("H", data) if len(data) == plain else None

    def _cell(self, i: int, j: int):
        tile = self._tile(i // self.SIDE, j // self.SIDE)
        return None if tile is None else tile[(j % self.SIDE) * self.SIDE + i % self.SIDE]

    def at(self, x: float, y: float) -> float | None:
        u, v = (x - self.CORNER) / self.CELL, (y - self.CORNER) / self.CELL
        i, j = math.floor(u), math.floor(v)
        if not (0 <= i < self.SIDE * self.TILES - 1 and 0 <= j < self.SIDE * self.TILES - 1):
            return None
        a, b, c, d = self._cell(i, j), self._cell(i + 1, j), self._cell(i, j + 1), self._cell(i + 1, j + 1)
        if None in (a, b, c, d):
            return None
        u, v = u - i, v - j
        value = a + (b - a) * u + (d - b) * v if u >= v else a + (c - a) * v + (d - c) * u
        return self.LOW + self.STEP * value


def project_folder(given: str | None = None) -> Path | None:
    """The folder that has the game and the reader of its files: the one given, else the first above this file that has both."""
    has = lambda f: (f / "emulator_out" / "recovered" / "tools" / "utoc_read.py").is_file() and (f / "The Legend of California Playtest").is_dir()
    if given:
        return Path(given) if has(Path(given)) else None
    return next((f for f in ROOT.parents if has(f)), None)


def site_switches() -> dict:
    """SITE_SWITCHES as the start file has them: run_server.bat calls the files, the last line wins (READ run_server.bat). Without
    them the sites lie otherwise than in the owner's play (MEASURED: at 77 of the 6,112 old feet)."""
    from tools import hidden_run
    called = re.findall(r'^call "%~dp0([^"]+)"', (hidden_run.ROOT / "run_server.bat").read_text(encoding="utf-8", errors="replace"), re.M)
    found = dict(p.split("=", 1) for p in hidden_run.as_played(*(name.replace("\\", "/") for name in called)))
    return {name: found[name] for name in SITE_SWITCHES if name in found}


def switch_on(pairs: list) -> None:
    """The switches the server's grounds are read with: the start file's for the sites, then those of the run. BEFORE the server's parts are
    imported; this tool reads no setting itself."""
    os.environ.update(site_switches())
    os.environ.update(dict(p.split("=", 1) for p in pairs))


def grounds(project: str | None = None, pairs: list = (), more: list = ()) -> tuple[dict, list]:
    """({name: a function of x, y -> height or None}, what could not be asked and why). `pairs`: ALTA_NAME=VALUE of the run, so that
    the server's land is loaded as the run had it. `more`: "module:function" of further grounds."""
    switch_on(pairs)
    out, missing = {}, []
    folder = project_folder(project)
    try:
        if folder is None:
            raise FileNotFoundError("no folder with the game and emulator_out/recovered/tools/utoc_read.py (say --project)")
        out[FILES] = GameFiles(folder).at
    except (Exception, SystemExit) as ex:  # noqa: BLE001 - then the readings are compared with what is left
        missing.append(f"{FILES}: {type(ex).__name__}: {ex}")
    try:
        from ds.world import terrain, true_ground
        land = terrain.land()
        if land is None:
            raise FileNotFoundError("data/terrain_map.bin is not there")
        out[f"{LAND} ({type(land).__name__})"] = land.at
        out[KNOWN] = true_ground.Ground(land).low        # one of its own: nothing a player walked over is in it
    except Exception as ex:  # noqa: BLE001
        missing.append(f"{LAND}: {type(ex).__name__}: {ex}")
        return out, missing
    try:                                                 # its "map" and "low" are the two above, by the same functions (READ ground_check.GROUNDS)
        from tools import ground_check
        for word, (_held, _what, make_of) in ground_check.GROUNDS.items():
            if word not in ("map", "low"):
                out[f"the yardstick's '{word}'"] = make_of(land)
    except ImportError:
        missing.append("the yardstick's other grounds: tools/ground_check.py is not in this tree yet")
    except Exception as ex:  # noqa: BLE001
        missing.append(f"the yardstick's other grounds: {type(ex).__name__}: {ex}")
    for word in more:
        try:
            module, _, name = word.partition(":")
            out[word] = getattr(importlib.import_module(module), name)
        except Exception as ex:  # noqa: BLE001
            missing.append(f"{word}: {type(ex).__name__}: {ex}")
    return out, missing


def _d(off: float) -> str:
    """A difference as it is printed: one place after the point, never "-0.0"."""
    return f"{round(off, 1) + 0.0:+.1f}"


def asked(ground, x: float, y: float) -> float | None:
    """A ground's height there; None when it has none, or fails."""
    try:
        return ground(x, y)
    except Exception:  # noqa: BLE001 - one ground that fails must not hide the others
        return None


# --- reading a run ----------------------------------------------------------------------------------------------------
class Visit:
    """One time the server put the body somewhere, and what the log says until the next time."""

    def __init__(self, at: float, line: int, to: tuple, join: bool = False) -> None:
        self.at, self.line, self.to, self.join = at, line, to, join      # join: not a /tp, the place a join began at
        self.there: float | None = None                  # seconds until the game reported itself there
        self.never = False                               # the game did not go there within the server's minute
        self.back = 0                                    # times the server put the body back because it fell through the ground
        self.stands: list = []                           # (seconds after it was put, x, y, z) of every standing line
        self.looks = ""                                  # which way it looked, from /coords

    def aside(self, stand: tuple) -> float:
        return math.dist(stand[1:3], self.to[:2])

    def rest(self):
        """The standing line of the body where it was put: the last one on the very spot, else the last one that has not walked
        (a body that hung first and landed then has two: the later one counts). None: there is none."""
        here = [s for s in self.stands if self.aside(s) <= SPOT] or [s for s in self.stands if self.aside(s) <= NEAR]
        return here[-1] if here else None

    def walked(self):
        """The standing line after the walk: the last one that lies further on, but not far, and later than the rest at the place.
        None: there is none."""
        rest = self.rest()
        on = [s for s in self.stands if NEAR < self.aside(s) <= WALK_FAR and (rest is None or s[0] > rest[0])]
        return on[-1] if on else None


def read_log(lines) -> tuple[list, dict]:
    """(the visits in order, {"view", "refused", "ready"}) from the lines of a run's events.txt. Only the server's own lines of the
    body, of /tp and of /coords are looked at; nothing else of the log is kept."""
    visits, more, day, last = [], {"view": "", "refused": [], "ready": 0}, 0.0, 0.0
    for n, line in enumerate(lines, 1):
        if "[BODY]" not in line and "[WORLD]" not in line and "[COMMAND] /" not in line and "world ready" not in line:
            continue
        clock = CLOCK.match(line)
        if clock is None:
            continue
        at = int(clock[1]) * 3600 + int(clock[2]) * 60 + int(clock[3]) + float("0." + clock[4]) + day
        if at < last - 43200.0:                          # the clock went back by half a day: midnight
            day, at = day + 86400.0, at + 86400.0
        last = at
        found = JUMP.search(line)
        if found:
            visits.append(Visit(at, n, tuple(float(found[k]) for k in (4, 5, 6))))
            continue
        found = JOINED.search(line)
        if found:                                        # a join: what stood before it does not go on
            more["ready"] += 1
            visits.append(Visit(at, n, tuple(float(found[k]) for k in (1, 2, 3)), join=True))
            continue
        found = VIEW.search(line)
        if found:
            more["view"] = f"{found[1]}, {found[2]} above the body"
        found = REFUSED.search(line)
        if found:
            more["refused"].append(found[1][:160])
        if not visits:
            continue
        now = visits[-1]
        found = STOOD.search(line)
        if found:
            now.stands.append((round(at - now.at, 1), float(found[1]), float(found[2]), float(found[3])))
        elif BACK in line:
            if len(visits) > 1 and not visits[-2].join and math.dist(visits[-2].to[:2], now.to[:2]) <= 1.0:      # the same place again, only higher
                first = visits.pop(-2)
                now.back, now.looks = first.back + 1, first.looks
            else:
                now.back += 1
        elif NEVER in line:
            now.never = True
        elif THERE.search(line):
            now.there = float(THERE.search(line)[1])
        elif LOOKS.search(line):
            found = LOOKS.search(line)
            now.looks = now.looks or f"looking {found[1]} (yaw {found[2]}, pitch {found[3]})"
    return visits, more


def read_run(folder: Path) -> tuple[list, dict]:
    with (Path(folder) / "events.txt").open(encoding="utf-8", errors="replace") as f:
        return read_log(f)


def visit_of(place: dict, visits: list):
    """The last visit to this place: the server writes where it put the body in whole units, and the list has whole units."""
    found = [v for v in visits if not v.join and abs(v.to[0] - place["x"]) <= 1.0 and abs(v.to[1] - place["y"]) <= 1.0]
    return found[-1] if found else None


def hold_walk(place: dict, rows: list, gate: bool) -> str:
    """The verdict on the reading after the walk; "" where nothing is sure (every set but WALK_HELD). The grounds it is held against:
    the game's 1 m files, and with the gate the server's own land. The old feet are the place's own and say nothing about this spot."""
    if place.get("set") != WALK_HELD:
        return ""
    off, lost = [], []
    for ground in (FILES, LAND) if gate else (FILES,):
        row = next((r for r in rows if r[0] == ground or r[0].startswith(ground + " (")), None)
        if row is None:
            lost.append(ground)
        elif abs(row[1]) > WITHIN:
            off.append(f"{ground} by {_d(row[1])}")
    if off:
        return "DIFFERS from " + " and from ".join(off)
    if lost:
        return "not compared with " + " and ".join(lost)
    return f"AS EXPECTED (within {WITHIN:g} of {FILES}{' and of ' + LAND if gate else ''})"


def judge(place: dict, visit, live: dict, gate: bool = False) -> dict:
    """What a run says about one place -> {"measured": bool, "why", "rows": [(name, difference, ground)], "walk": [...], "verdict",
    "walk_verdict", ...}. measured is True only when a standing line lies at the place and under the height the body was put at; "walk" has
    rows only when the body stood on ground further on."""
    out = {"name": place["name"], "measured": False, "why": "", "rows": [], "walk": [], "walk_why": "", "verdict": "", "walk_verdict": "", "notes": []}
    if visit is None:
        out["why"] = out["walk_why"] = "the run did not put the body there"
        return out
    put = visit.to[2]
    if visit.back:
        out["notes"].append(f"the body fell through the ground and was put back {visit.back} time(s), at last at {put:.0f}")
    if visit.looks:
        out["notes"].append(visit.looks)
    stand, walked = visit.rest(), visit.walked()
    if visit.never:
        out["why"] = "the game did not go there within the server's minute"
    elif stand is None and walked is not None:
        out["why"] = f"the body came to rest {visit.aside(walked):.0f} aside of where it was put, not there (see the walk)"
    elif stand is None:
        out["why"] = "no standing line: the body never came to rest there (the ground did not load in time, or it swims or slides)"
    elif stand[3] > put + HUNG:                          # SEEN in two old runs (045256, 070012 of 28 December): put at 8020, it stood at 8124.0
        out["why"] = (f"the body rests at {stand[3]:.1f}, ABOVE the height it was put at ({put:.0f}): it was put into something and came up "
                      f"out of it; no fall onto ground was seen")
    elif stand[3] > put - HUNG:
        out["why"] = (f"the body rests at {stand[3]:.1f}, the height it was put at ({put:.0f}): it hangs, or stands on something that high; "
                      f"no ground under it was seen")
    else:
        out["measured"] = True
        after, x, y, z = stand
        out["stood"] = f"stood at {z:.1f}, {after:.1f} s after it was put at {put:.0f} (fell {put - z:.1f}); {visit.aside(stand):.1f} aside"
        same_spot = visit.aside(stand) <= SPOT
        if not same_spot:
            out["notes"].append(f"it stands more than {SPOT:g} aside: what the list keeps for the place is not compared")
        for name, height in (place.get("grounds") or {}).items() if same_spot else ():
            if name in (OLD_FEET, PAD) or (name == FILES and FILES not in live):
                out["rows"].append((name + (" (as the list keeps them)" if name == FILES else ""), z - height, height))
        for name, ground in live.items():
            height = asked(ground, x, y)
            if height is not None:
                out["rows"].append((name, z - height, height))
        expected, within = place.get("expect"), place.get("within", WITHIN)
        if expected:
            row = next((r for r in out["rows"] if r[0] == expected), None)
            out["verdict"] = ("not compared with " + expected if row is None else
                              f"AS EXPECTED (within {within:g} of {expected})" if abs(row[1]) <= within else f"DIFFERS from {expected} by {_d(row[1])}")
    if visit.never:                                      # what it stands on then is where it was before, not this place's walk
        out["walk_why"] = out["why"]
    elif walked is None:
        out["walk_why"] = "no standing line after the walk"
    elif not out["measured"] and walked[3] > put - HUNG:   # a key may move a body that hangs (not known): a height without a fall is no ground
        out["walk_why"] = (f"it stood at {walked[3]:.1f}, {visit.aside(walked):.0f} units on, but it was put at {put:.0f} and no landing was seen: "
                           f"it may still hang")
    else:
        after, x, y, z = walked
        out["walk_stood"] = f"stood at {z:.1f} at x {x:.0f}, y {y:.0f}, {visit.aside(walked):.0f} units on, {after:.1f} s after it was put"
        out["walk"] = [(name, z - height, height) for name, ground in live.items() for height in [asked(ground, x, y)] if height is not None]
        if not out["walk"]:
            out["walk_why"] = "it stood there, but no ground could be asked at that spot"
        out["walk_verdict"] = hold_walk(place, out["walk"], gate)
    return out


def report(some: list, visits: list, more: dict, live: dict, missing: list, gate: bool = False) -> tuple[list, int]:
    """(the lines to print, the exit code). 0: every place was measured, on the spot and after the walk, and nothing differs from what was
    expected; 2: something differs; 3: nothing differs, but a reading is missing. Not measured is never good."""
    lines = [f"the game's view in this run: {more['view'] or 'no line says it: the heights may be off by the height of the eye'}",
             "difference = where the body stood, less that ground (+: the body stands higher than the ground says)"]
    lines += [f"cannot be asked here: {m}" for m in missing]
    lines += [f"a /tp was refused: {r}" for r in more["refused"]]
    told = [judge(p, visit_of(p, visits), live, gate) for p in some]
    for place, one in zip(some, told):
        lines.append(f"{one['name']}  x {place['x']}  y {place['y']}  ({place.get('what', '')})")
        if not one["measured"]:
            lines.append(f"    not measured: {one['why']}")
        for name, off, height in one["rows"]:
            lines.append(f"    measured: difference {_d(off):>7}  against {name} ({height:.1f})")
        if one["measured"]:
            lines.append(f"    {one['stood']}")
        if one["walk"]:
            lines += [f"    after the walk, measured: difference {_d(off):>7}  against {name} ({height:.1f})" for name, off, height in one["walk"]]
            lines.append(f"    after the walk it {one['walk_stood']}")
        elif one["walk_why"]:
            lines.append(f"    after the walk: not measured: {one['walk_why']}")
        lines += [f"    note: {note}" for note in one["notes"]]
        if one["verdict"]:
            lines.append(f"    {one['verdict']}")
        if one["walk_verdict"]:
            lines.append(f"    after the walk: {one['walk_verdict']}")
    measured = [one for one in told if one["measured"]]
    judged = [one for one in told if one["verdict"]]
    good = [one for one in judged if one["verdict"].startswith("AS EXPECTED")]
    differs = [one for one in judged if one["verdict"].startswith("DIFFERS")]
    lines.append(f"{len(told)} places: {len(measured)} measured, {len(told) - len(measured)} not measured"
                 + (f"; of {len(judged)} with something expected: {len(good)} as expected, {len(differs)} differ" if judged else ""))
    for name in dict.fromkeys(row[0] for one in measured for row in one["rows"]):
        offs = sorted(abs(row[1]) for one in measured for row in one["rows"] if row[0] == name)
        lines.append(f"against {name}: n {len(offs)}, median {offs[len(offs) // 2]:.1f}, worst {offs[-1]:.1f}, within {WITHIN:g}: {sum(o <= WITHIN for o in offs)} of {len(offs)}")
    walks = [one for one in told if one["walk"]]
    walks_held = [one for place, one in zip(some, told) if place.get("set") == WALK_HELD]
    walks_good = [one for one in walks_held if one["walk_verdict"].startswith("AS EXPECTED")]
    walks_off = [one for one in walks_held if one["walk_verdict"].startswith("DIFFERS")]
    lines.append(f"after the walk: {len(walks)} of {len(told)} measured, {len(told) - len(walks)} not measured"
                 + (f"; of {len(walks_held)} of the control set: {len(walks_good)} as expected, {len(walks_off)} differ" if walks_held else ""))
    for name in dict.fromkeys(row[0] for one in walks for row in one["walk"]):
        offs = sorted(abs(row[1]) for one in walks for row in one["walk"] if row[0] == name)
        lines.append(f"after the walk, against {name}: n {len(offs)}, median {offs[len(offs) // 2]:.1f}, worst {offs[-1]:.1f}, within {WITHIN:g}: {sum(o <= WITHIN for o in offs)} of {len(offs)}")
    short = len(measured) < len(told) or len(good) < len(judged) or len(walks) < len(told) or len(walks_good) < len(walks_held)
    code = 2 if differs or walks_off else 3 if short else 0
    if gate:                                             # step 7 of the plan: the server's own land at every place of the control set, on the spot and after the walk
        wanted = [one for place, one in zip(some, told) if place.get("set") == "control"]
        for when, word in (("on the spot", "rows"), ("after the walk", "walk")):
            land = [row for one in wanted for row in one[word] if row[0].startswith(LAND + " (")]
            off = [row for row in land if abs(row[1]) > WITHIN]
            lines.append(f"the gate, {when}: {LAND} is within {WITHIN:g} of the body at {len(land) - len(off)} of {len(wanted)} places of the control set"
                         + ("" if len(land) == len(wanted) else f"; at {len(wanted) - len(land)} it could not be asked or was not measured"))
            code = 2 if off or code == 2 else 3 if len(land) < len(wanted) or not wanted else code
        lines.append("THE GATE IS " + ("PASSED" if code == 0 else "NOT PASSED"))
    return lines, code


def stands_report(visits: list, more: dict, live: dict, missing: list) -> list:
    """Any run, also one somebody played: every standing line against every ground. A reading, no verdict: a body also stands on
    floors, rocks and decks."""
    lines = [f"the game's view in this run: {more['view'] or 'no line says it'}",
             "difference = where the body stood, less that ground (+: the body stands higher than the ground says)"]
    lines += [f"cannot be asked here: {m}" for m in missing]
    count = 0
    for visit in visits:
        lines.append(f"{'joined' if visit.join else 'put'} at {visit.to[0]:.0f}, {visit.to[1]:.0f}, {visit.to[2]:.0f} (line {visit.line})"
                     + (f": the game was there after {visit.there:g} s" if visit.there is not None else "")
                     + (": THE GAME DID NOT GO THERE" if visit.never else "") + (f"; put back {visit.back} time(s)" if visit.back else ""))
        for stand in visit.stands:
            after, x, y, z = stand
            count += 1
            offs = "; ".join(f"{_d(z - height)} against {name}" for name, ground in live.items() for height in [asked(ground, x, y)] if height is not None)
            lines.append(f"    stood at {x:.1f}, {y:.1f}, {z:.1f}, {after:.1f} s later, {visit.aside(stand):.0f} from there: "
                         + (f"measured: difference {offs}" if offs else "no ground could be asked"))
    lines.append(f"{sum(v.join for v in visits)} join(s), {sum(not v.join for v in visits)} times the body was put somewhere, {count} standing lines")
    return lines


# --- making the list --------------------------------------------------------------------------------------------------
def _spread(rows: list, many: int, taken: list = ()) -> list:
    """`many` of the rows, each time the one furthest from all taken so far; the first is the one nearest the start."""
    left, out = list(rows), []
    while left and len(out) < many:
        if not out and not taken:
            best = min(left, key=lambda r: math.dist((r["x"], r["y"]), START))
        else:
            best = max(left, key=lambda r: min(math.dist((r["x"], r["y"]), (t["x"], t["y"])) for t in [*taken, *out]))
        out.append(best)
        left.remove(best)
    return out


def _route(some: list) -> list:
    """The places in an order that keeps the ways short: from the start always to the nearest one left."""
    left, out, here = list(some), [], START
    while left:
        nxt = min(left, key=lambda p: math.dist((p["x"], p["y"]), here))
        out.append(nxt)
        left.remove(nxt)
        here = (nxt["x"], nxt["y"])
    return out


def _place(name: str, x: float, y: float, known: dict, drop: int, expect: str, what: str, within: float = WITHIN, over: str = "") -> dict | None:
    """One place of the list. The body is put `drop` above the highest ground anything knows there, or above the one ground `over`; None when
    the lowest one known lies so far under that height that the server would take a right landing for a fall through the ground."""
    known = {k: round(v, 1) for k, v in known.items() if v is not None}
    put = math.ceil((known[over] if over else max(known.values())) + drop)
    if put - min(known.values()) > FALL_MOST:
        return None
    return {"name": name, "x": round(x), "y": round(y), "put": put, "drop": drop, "grounds": known, "expect": expect, "within": within, "what": what}


def make(truth: Path, tail: Path, project: str | None) -> dict:
    """The list of places, from the frozen feet places (the yardstick's file), the left-over places the judge kept, the server's data and
    the game's 1 m files. Everything it chooses is OURS and written into the list's own "about"."""
    from types import SimpleNamespace

    from ds.world import outpost_defence, terrain, true_ground
    folder = project_folder(project)
    if folder is None:
        raise SystemExit("the game's files and emulator_out/recovered/tools/utoc_read.py are needed to make the list (say --project)")
    files, land = GameFiles(folder), terrain.land()
    low = true_ground.Ground(land).low
    rows = [json.loads(line) for line in Path(truth).read_text(encoding="utf-8").splitlines() if line.strip()]
    if files.at(*START) is None:
        raise SystemExit("the game's 1 m ground cannot be read as it is: nothing written")

    def known(x: float, y: float, **more) -> dict:
        x, y = round(x), round(y)
        return {**more, FILES: files.at(x, y), LAND: land.at(x, y), KNOWN: low(x, y)}

    def smooth(x: float, y: float) -> bool:
        """Dry land without a step for 3 m all round (no metre rises by more than 40): wherever the body walks from there, the files
        know the ground."""
        here = files.at(x, y)
        ring = [files.at(x + dx, y + dy) for dx in range(-300, 301, 100) for dy in range(-300, 301, 100)]
        return here is not None and None not in ring and min(ring) > 40.0 and all(
            abs(files.at(x + dx, y + dy) - files.at(x + dx + 100, y + dy)) <= 40.0 and abs(files.at(x + dx, y + dy) - files.at(x + dx, y + dy + 100)) <= 40.0
            for dx in range(-300, 300, 100) for dy in range(-300, 300, 100))

    plants = json.loads((ROOT / "data" / "foliage_places.json").read_text(encoding="utf-8"))
    big = [(row[0], row[1]) for mesh, there in plants["places"].items() if plants["meshes"].get(mesh, {}).get("kind") in ("tree", "rock") for row in there]
    squares: dict = {}
    for x, y in big:
        squares.setdefault((int(x // 1000), int(y // 1000)), []).append((x, y))

    def free(x: float, y: float) -> bool:
        """No tree or rock the stored reading knows within 3 m. Where nothing was read, nothing is known: that is no proof."""
        i, j = int(x // 1000), int(y // 1000)
        return all(math.dist((x, y), p) > 300.0 for a in (i - 1, i, i + 1) for b in (j - 1, j, j + 1) for p in squares.get((a, b), ()))

    # 1. the control set: wild land where the body stood still, and where the game's files and those feet agree to within 1
    seen, stood = set(), []
    for r in sorted((r for r in rows if r["how"] == "stand" and r["region"] == "wild" and r["secs"] >= 1.0 and r["zspread"] <= 1.0), key=lambda r: -r["secs"]):
        cell = (round(r["x"] / 300), round(r["y"] / 300))
        height = files.at(round(r["x"]), round(r["y"]))
        if cell in seen or height is None or abs(height - r["z"]) > 1.0 or r["slope"] > 15.0 or not smooth(r["x"], r["y"]) or not free(r["x"], r["y"]):
            continue
        seen.add(cell)
        stood.append(dict(r, off=abs(land.at(r["x"], r["y"]) - r["z"])))
    telling = _spread([r for r in stood if r["off"] >= 15.0], TELLING)         # the 8 m map is NOT right there: these tell the two grounds apart
    rest = _spread([r for r in stood if r not in telling], CONTROL - len(telling), telling)      # and as far from all taken as there are any
    control = []
    for r in [*telling, *rest]:
        day = r["run"].replace("respond-", "")
        control.append(_place("", r["x"], r["y"], known(r["x"], r["y"], **{OLD_FEET: r["z"]}), DROP_SURE, OLD_FEET,
                              f"wild land; the body stood here for {r['secs']:.0f} s in run {day}; the 8 m map is {r['off']:.0f} off there"))

    # 2. one outpost of each kind (the one nearest the start), two free spots on its levelled pad
    data = json.loads((ROOT / "data" / "outposts.json").read_text(encoding="utf-8"))
    posts = []
    for kind in sorted(data["outposts"]):
        px, py, pz, yaw = min(data["outposts"][kind], key=lambda p: math.dist(p[:2], START))[:4]
        post = outpost_defence.Ground(land, SimpleNamespace(kind=kind, at=(px, py, pz), yaw=yaw))
        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        things = [v["at"][:2] for v in data["kinds"][kind]["stands"].values() if isinstance(v, dict) and "at" in v]
        spots = []
        for reach in (300, 200):                           # some pads are a narrow band round the houses
            for i in range(post.cols):
                for j in range(post.rows):
                    u, v = (i + 0.5 - post.cols / 2) * 100.0, (j + 0.5 - post.rows / 2) * 100.0
                    x, y = round(px + u * c - v * s), round(py + u * s + v * c)
                    ring = [(x + dx, y + dy) for dx in range(-reach, reach + 1, 100) for dy in range(-reach, reach + 1, 100)]
                    wild = files.at(x, y)
                    if (wild is not None and all(post._share(*p) >= 0.999 and not post.house(*p) for p in ring)
                            and all(math.dist((u, v), t) > 300.0 for t in things) and abs(wild - (pz + post.high)) <= FALL_MOST - DROP_UNSURE - 20.0):
                        spots.append({"x": x, "y": y, "wild": abs(wild - (pz + post.high)), "reach": reach})
            if spots:
                break
        spots.sort(key=lambda p: -p["wild"])               # where the wild land lies furthest from the pad's height: there the two can be told apart
        first = spots[:1]
        apart = lambda far: [p for p in spots if first and math.dist((p["x"], p["y"]), (first[0]["x"], first[0]["y"])) >= far][:1]
        for n, p in enumerate([*first, *(apart(800.0) or apart(400.0))], 1):
            one = _place(f"{kind.replace('Outpost_', '').lower()}-{n}", p["x"], p["y"], known(p["x"], p["y"], **{PAD: pz + post.high}), DROP_UNSURE, PAD,
                         f"{kind} at {px:.0f}, {py:.0f}: on its pad (its height {pz:.1f} + {post.high:.0f}), no house within {p['reach'] // 100} m; the wild land "
                         f"is {p['wild']:.0f} from the pad's height there" + ("" if kind != "Outpost_Woodworking" else "; the one kind where the pad is proven"),
                         PAD_WITHIN)
            posts += [one] if one else []

    # 3. the left-over clumps: where the 1 m files and the feet differ by more than 15 (the judge's list), in groups 30 m apart
    left = json.loads(Path(tail).read_text(encoding="utf-8"))
    groups: list = []
    for p in left:
        near = [g for g in groups if any(math.dist((p["x"], p["y"]), (q["x"], q["y"])) <= 3000.0 for q in g)]
        for g in near:
            groups.remove(g)
        groups.append([p, *(q for g in near for q in g)])
    groups.sort(key=lambda g: -len(g))
    clumps = []
    for letter, group in zip("ABCDEFGHIJKLMNOP", groups):
        worst = max(group, key=lambda p: abs(p["d"]))
        picked = [worst] if len(group) < 3 else _spread([p for p in group if p is not worst], 1 if len(group) < 10 else 2, [worst])
        picked = [worst, *(p for p in picked if p is not worst)]
        for n, p in enumerate(picked, 1):
            one = _place(f"clump-{letter}-{n}", p["x"], p["y"], known(p["x"], p["y"], **{OLD_FEET: p["z"]}), DROP_UNSURE, "",
                         f"left over: the feet walked here at {p['z']:.1f} in run {p['run']}, the 1 m files say {p['d']:+.1f} more; {len(group)} such places in this clump")
            clumps += [one] if one else []

    # 4. one ShipwreckC site, the one by the start beach: where the body stood still on its land (not on the wreck)
    wreck = []
    there = [r for r in rows if r["region"] == "place" and r.get("place") == "ShipwreckC" and r["how"] == "stand" and not r["built"]
             and r["secs"] >= 1.0 and r["zspread"] <= 1.0 and math.dist((r["x"], r["y"]), START) < 20000.0
             and 100.0 <= land.at(r["x"], r["y"]) - r["z"] <= 300.0]
    for n, r in enumerate(_spread(there, 3), 1):
        one = _place(f"wreck-{n}", r["x"], r["y"], known(r["x"], r["y"], **{OLD_FEET: r["z"]}), DROP_SITE, OLD_FEET,
                     f"inside the ShipwreckC site by the start beach, where the sacks of 28 December hung; the body stood here in run "
                     f"{r['run'].replace('respond-', '')}; the 8 m map lies {land.at(r['x'], r['y']) - r['z']:.0f} above those feet", over=OLD_FEET)
        wreck += [one] if one else []

    sets = {"control": _route(control), "outposts": _route(posts), "clumps": _route(clumps), "wreck": _route(wreck)}
    for name, some in sets.items():
        for n, p in enumerate(some, 1):
            p["name"] = p["name"] or f"{name}-{n:02d}"
    return {
        "about": "The places the ground probe visits (tools/ground_probe.py --make wrote this; do not edit by hand). x, y: where the body is put, "
                 "whole units. put: the height it is put at, `drop` above the highest ground known there (in the wreck: above the old feet). grounds: what was known when the list "
                 f"was made: '{OLD_FEET}' MEASURED (where the game itself reported the body, old runs), '{FILES}' READ from the game's files "
                 f"(two triangles a cell), '{LAND}' the 8 m map, '{KNOWN}' true_ground.low, '{PAD}' the outpost's height + 100 (proven at "
                 "Woodworking only). expect: the ground a measured place is held against, to `within` units; empty where nothing is sure. "
                 "OURS: which places, the drops, the order (always the nearest next).",
        "made": {"when": time.strftime("%Y-%m-%d"), "feet": f"{Path(truth).name}, {len(rows)} places", "left over": f"{Path(tail).name}, {len(left)} places in {len(groups)} clumps",
                 "control": f"{len(stood)} standing places on wild land passed (stood 1 s or longer, files within 1 of the feet, slope at most 15 degrees, dry and no step "
                            f"for 3 m round, no known tree or rock within 3 m); taken: {len(telling)} where the 8 m map is 15 or more off, then {len(rest)} others, each "
                            "the one farthest from all taken",
                 "outposts": "of each kind the one nearest the start; on its pad (full share, no house for 3 m round, 2 m where the pad is narrow, 3 m from "
                             "every thing the outpost's table names) the spot where the wild land lies furthest from the pad's height, and a second one far from it",
                 "wreck": f"{len(there)} standing places inside the site where the 8 m map lies 100 to 300 above the old feet",
                 "walk": f"the key {WALK_KEY} for {WALK_SECONDS:g} s"},
        "sets": sets,
    }


# --- the way in -------------------------------------------------------------------------------------------------------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="the hidden-game instrument for the ground")
    ap.add_argument("--show", metavar="SET", help="the steps of a set (control, outposts, clumps, wreck, a+b, all); starts nothing")
    ap.add_argument("--run", metavar="SET", help="one hidden run of that set, and then its reading")
    ap.add_argument("--read", metavar="FOLDER", help="reads a finished run's folder (its events.txt)")
    ap.add_argument("--of", metavar="SET", default="all", help="with --read: which set was run (all: every place of the list that was visited)")
    ap.add_argument("--stands", metavar="FOLDER", help="any run: every standing line against every ground")
    ap.add_argument("--set", action="append", default=[], metavar="ALTA_NAME=VALUE", help="a switch of the run; the server's land is read with it too")
    ap.add_argument("--ground", action="append", default=[], metavar="MODULE:FUNCTION", help="with --read and --stands: one more ground to compare with, a "
                    "function (x, y) -> height of the server")
    ap.add_argument("--gate", action="store_true", help="also the server's own land must be within 5 of the body at every place of the control set, on the spot and after "
                    "the walk (step 7)")
    ap.add_argument("--queue", type=float, default=0.0, metavar="SECONDS", help="with --run: wait so long for the game slot")
    ap.add_argument("--slot", type=int, choices=(1, 2), default=1, help="with --run: hidden_run's slot")
    ap.add_argument("--project", metavar="FOLDER", help="the folder with the game and emulator_out/, when it is not above this file")
    ap.add_argument("--places", metavar="FILE", default=str(PLACES), help="another list of places")
    ap.add_argument("--make", action="store_true", help="writes the list of places anew; needs --truth and --tail")
    ap.add_argument("--truth", metavar="FILE", help="the frozen feet places (tests/ground_truth.jsonl of the yardstick)")
    ap.add_argument("--tail", metavar="FILE", help="the left-over places the judge kept (tail_points.json)")
    ap.add_argument("--tap", nargs=2, metavar=("KEY", "SECONDS"), help="holds a key in the game of the run that is going")
    ap.add_argument("--port", type=int, default=0, help="with --tap: the direct connection of another slot")
    a = ap.parse_args(argv)
    for pair in a.set:
        if not pair.startswith("ALTA_") or "=" not in pair:
            print(f"--set takes ALTA_NAME=VALUE, not {pair!r}")
            return 1
    if a.tap:
        print(tap(a.tap[0], float(a.tap[1]), a.port))
        return 0
    switch_on(a.set)                                     # before any part of the server's land is imported: it is read as the run had it
    if a.make:
        if not (a.truth and a.tail):
            print("--make needs --truth FILE and --tail FILE")
            return 1
        made = make(Path(a.truth), Path(a.tail), a.project)
        Path(a.places).write_text(json.dumps(made, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"written: {a.places}: " + ", ".join(f"{name} {len(some)}" for name, some in made["sets"].items()))
        return 0
    try:
        if a.show or a.run:
            some = chosen(a.show or a.run, Path(a.places))
            result = ROOT / "logs" / f"ground-probe-{(a.show or a.run).replace('+', '-')}.json"
            arguments = run_arguments(some, a.set, a.queue, result, a.slot)
        elif a.read:
            some = chosen(a.of, Path(a.places))
    except ValueError as ex:
        print(ex)
        return 1
    if a.show:
        print(f"{len(some)} places, about {12 * len(some) + 60} seconds when the ground loads at once, {longest(some)} at the most")
        for p in some:
            print(f"  {p['name']:14} x {p['x']:8} y {p['y']:8} put at {p['put']:6}  {p['what']}")
        print("the steps:")
        print("\n".join("  " + s for s in arguments[arguments.index(str(result)) + 1:]))
        print("the switches: " + " ".join(arguments[n + 1] for n, word in enumerate(arguments) if word == "--set"))
        print("it is run by: python tools/ground_probe.py --run " + a.show + "".join(f" --set {p}" for p in a.set))
        return 0
    if a.run:
        from tools import hidden_run
        result.parent.mkdir(exist_ok=True)
        result.unlink(missing_ok=True)
        code = hidden_run.main(arguments)
        try:
            folder = json.loads(result.read_text(encoding="utf-8")).get("run")
        except (OSError, ValueError):
            folder = None
        if not folder:
            print(f"the run left no folder to read (hidden_run ended with {code}): nothing was measured")
            return 1
        print(f"\nhidden_run ended with {code}; the reading of {folder}:")
        a.read = folder
    if a.read:
        live, missing = grounds(a.project, a.set, a.ground)
        visits, more = read_run(Path(a.read))
        if a.gate and a.of == "all" and not a.run:       # the gate asks for the whole control set: a few good places are not enough
            some = chosen("control", Path(a.places))
        elif a.of == "all" and not a.run:                # only what the run went to: which set it was meant to visit is not known here
            went = [p for p in some if visit_of(p, visits) is not None]
            print(f"without --of: only the {len(went)} places of the list this run went to are told; with --of SET the others of it count as not measured")
            some = went or some
        lines, code = report(some, visits, more, live, missing, a.gate)
        print("\n".join(lines))
        return code
    if a.stands:
        live, missing = grounds(a.project, a.set, a.ground)
        print("\n".join(stands_report(*read_run(Path(a.stands)), live, missing)))
        return 0
    for name, some in places(Path(a.places)).items():
        print(f"{name:9}{len(some):3} places, a run of at most {longest(some)} s: python tools/ground_probe.py --run {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
