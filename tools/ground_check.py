"""The yardstick for the ground (28 December 2026, swarm 18, step 1 of the ground plan): how far a ground of the server lies from the places
where the game itself said the player's feet were. It reads only: no game, no live server, no game memory, nothing written (but --take).

    python tools/ground_check.py                     the land alone (terrain.land()), with the switches of the start file. Today: the 8 m map
    python tools/ground_check.py --ground low        the land with the settlements' own ground and the outposts' pads, as true_ground.low lays them
    python tools/ground_check.py --fine off          ALTA_FINE_GROUND=0 in this process: the 8 m map for sure.   --fine on: the 1 m land
    python tools/ground_check.py --fine on --gate    and the two numbers the plan asks before the fine land becomes the default (GATE below)
    python tools/ground_check.py --ground smooth     footing.fine: the curve through the points of the 8 m map (with --fine on the metres themselves)
    python tools/ground_check.py --ground ds.world.some_file:some_function --against layers      any function (x, y) -> height of the server
    python tools/ground_check.py --switches here     the switches of this process as they are, not those of the start file
    python tools/ground_check.py --set ALTA_X=1      one more switch on top (may be given more than once)
    python tools/ground_check.py --worst 20          also the 20 places outside sites that are farthest off
    python tools/ground_check.py --freeze            this ground's numbers as lines for FROZEN below. They are put there by hand: a decision
    python tools/ground_check.py --take FILE         freeze another file of recorded places as tests/ground_truth.jsonl (checked first).
                                                     The frozen numbers are then of other places: every group says so until they are frozen anew

It prints one line for each group of places and ends with exit code 1 when a judged group is WORSE than the frozen numbers, the gate that
was asked for is not met, or the fine land is measured and one of its 256 tiles cannot be read. Groups that are worse and not judged do not
change the exit code: they are named at the end. Exit code 2: nothing could be measured (no land, no file of places, the fine land asked
for and not there). From another test or tool: check(ground, against) gives the lines and what does not pass; tiles_not_known(land) the tiles.

EVERY TILE. The recorded feet lie in 9 of the 256 tiles of the 1 m ground, all in the files 05 to 08 (MEASURED). The numbers of the groups say
nothing about the other 12 files: with all 12 away they came out the same and the gate was met (MEASURED by the review of 29 December 2026).
So each tile is asked for its middle place, which unpacks it, about 1.5 s for all.

THE PLACES (tests/ground_truth.jsonl, 6,112 lines; units are the game's: 1 = a centimetre). The research of 28 December took them out of
the logs of 5 runs of 26 to 28 December, from the reports the game itself sends of where the player's eye is; the feet are the eye less the
eye's own height (READ: the research's extract_truth.py, the rule of body_report.py; all 6,112 in first person). `how` says how:
  stand   3 or more reports in a row within 1.5 sideways and 1.0 in height: one place, their middle value (377 places)
  walk    a report between two others while walking, neither jumping, falling, swimming, climbing nor crouching (5,735 places)
A line holds the place (x, y, z), the name of the run's log folder and the second of the day (run, t), how it was recorded, and where it lies,
as the research sorted it with the server's own data of that day (world 622), frozen here so that the groups never move:
  region  place = inside the square of a settlement or outpost; near = up to 60 m outside such a square; wild = all else
  place   the kind of the nearest site, outside_m how far outside its square (metres; under 0: inside)
  built   the server knew a house or a wall there (settlement_ground and the outposts, switches of 28 December)
  slope   degrees, of the 8 m map there
It holds no name of a player, no account, no token and no address: vet() says what a line may hold, and --take and the test ask it.
MEASURED before the research's other fields were left out (28 December 2026, at all 6,112 places, with the code of this tree): its `map` is
terrain.land().at to 0.05, its `low` is true_ground.Ground(land).low under the start file's switches to 0.05, its `built` is the same.

THE GROUPS (OURS; their limits are those of the research's tables, so that its numbers can be laid beside these):
  outside sites   wild land and near a site together: where the height map should hold. The headline (3,981 places)
  wild land, near a site        the two halves of it (2,716 and 1,265)
  standing only   outside sites, how = stand: the surest readings (241)
  beach           outside sites, feet lower than 50. MEASURED: all 259 lie within 300 m of the start beach
  steep           outside sites, 25 degrees and more on the 8 m map (369)
  inside sites; open ground; built on       all places inside a square; those with nothing built known; those with a house or wall known
  inside <kind>   the open ground of each kind of site (12 kinds)
Not every place inside a site is the ground: feet stand on floors and roofs there, and in the mine under the ground.

WORSE. Of every group: the middle value (median), the 90% value and the worst of |ground - feet|. A percentage value is the entry at the rank
int(share x n) of the sorted values, with no blending between two entries (READ: the judge's own script of 28 December, so that its
numbers come out to the digit). A group is worse when one of the three is more than SLACK above its frozen number.
JUDGED (OURS): the groups outside sites, always. Inside a site only a ground that claims to know it: with the layers (--against layers) each
kind whose height the server says it knows (true_ground.Ground.sure at every place of the group, asked at the run; at some of them only: not
judged, and said). The land alone is not judged inside sites: the game lays each site's own ground over it. The three mixed groups are
printed and never judged. A judged group whose ground has no answer somewhere, or that has no frozen numbers, does not pass either.

MEASURED 28 December 2026, so that it is known what this tool will say (the numbers of today's grounds are FROZEN below):
- the smooth curve (--ground smooth) ends with an error: the beach's worst is 14.58 against 5.16, though outside sites its median is 4.14.
- a stand-in for the plan's fine land (the judge's own reader of the game's 1 m ground files, a cell as two triangles; not in this tree):
  outside sites median 0.08, 90% 0.68, worst 104.7; standing only 0.03 / 0.12 / 4.8; the gate is met. With the sites laid over it no judged
  group is worse (LumberYard +0.12 and +0.60, inside the slack); CottageC, ShipwreckC and the two WesternHouses get worse and are not judged.
- with another world number the server lays no site: 9 groups are worse and it ends with an error.
MEASURED 29 December 2026 with the fine land that is now in the server (terrain.FineTerrain, --fine on): the same numbers as the stand-in to the
digit, and the gate is met. With the sites over it (--ground low) no judged group is worse. Of the four kinds whose height nobody knows, which
are not judged, the middle value gets better in three and the 90% value worse in all four (CottageC 147 to 205): the rule for them is still missing.
The end of the print names them: whether that is accepted when the fine land becomes the default is a decision, not a number.

WHAT IT CANNOT SAY. The places are where one player went: MEASURED 671 different 8 m cells outside sites, 12 kinds of site of 102 (one of
them an outpost). A ground that is right there may be wrong elsewhere. Walked places are less sure than places stood on: on the stand-in
fine land the 241 standing places are all within 5 and walked ones are up to 105 off."""
from __future__ import annotations

import argparse
import importlib
import json
import math
import os
import re
import sys
from collections import Counter, namedtuple
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1]
TRUTH = SERVER / "tests" / "ground_truth.jsonl"
START = SERVER / "run_server.bat"
FINE = "ALTA_FINE_GROUND"                                # the switch for the 1 m land (ds/world/terrain.py, step 4 of the plan)
NOT_TAKEN = ("ALTA_SAVE", "ALTA_GAME_EXE", "ALTA_DATA")  # as tests/support.start_file: the owner's own saved game and paths
SHOWN = ("ALTA_PLACE_GROUND", "ALTA_GROUND_SPOTS", "ALTA_WORLD_SEED", FINE)   # READ: what the ground's layers ask (settlement_ground.py,
#                                                          place_ground.py, settlement_floors.py); said at the top of the print

NATURAL, LAYERS = "natural", "layers"                    # the two kinds of frozen numbers: the land alone; the land with the sites over it
SLACK = 1.0                                              # OURS: a centimetre. MEASURED: where the body stood still its reports spread by 0.08 at
#                                                          the middle and 0.84 at most (zspread of the 377 standing places); and LumberYard's
#                                                          fitted ground moves by +0.12 and +0.60 when the land under it is the 1 m stand-in
SAME = 0.05                                              # OURS: within that of all three frozen numbers the line says "same"
BEACH, STEEP = 50.0, 25.0                                # OURS, as the research's tables: feet lower than that; degrees on the 8 m map
OUTSIDE, MIXED, KIND = "outside", "mixed", "kind"        # what a group is, for who is judged
GATE = (("wild land", "median", 0.2), ("standing only", "worst", 5.0))       # READ: the plan's step 7 (a), before the fine land is the default

# What a line of the file may hold, and nothing else. The first three and `run`, `how`, `region`, `built`, `slope` must be there.
KEYS = {"x": float, "y": float, "z": float, "run": str, "how": str, "t": float, "secs": float, "reports": int, "zspread": float,
        "speed": int, "climb": int, "bend": float, "region": str, "place": str, "outside_m": int, "built": bool, "slope": float}
NEEDED = ("x", "y", "z", "run", "how", "region", "built", "slope")
RUN, WORD = re.compile(r"respond-\d{8}-\d{6}\Z"), re.compile(r"[A-Za-z][A-Za-z0-9_]*\Z")
HOWS, REGIONS = ("stand", "walk"), ("wild", "near", "place")
EDGE = 822_400.0                                         # READ: the 8 m map's header (it lies from -819,200 to 821,600) and the plan's 1 m land
#                                                          (from -816,000, 16,384 cells of 100): nothing recorded lies farther out

# (places, median, 90% value, worst) of |ground - feet|. MEASURED 28 December 2026 with this tool; put here by hand from --freeze.
FROZEN: dict = {
    NATURAL: {                                           # python tools/ground_check.py --fine off --freeze
        "outside sites": (3981, 6.57, 31.45, 156.99),
        "wild land": (2716, 6.86, 32.15, 156.99),
        "near a site": (1265, 6.02, 28.46, 89.99),
        "standing only": (241, 6.45, 30.20, 111.21),
        "beach": (259, 0.58, 1.95, 5.16),
        "steep": (369, 9.93, 39.24, 119.63),
        "inside sites": (2131, 200.77, 830.12, 2810.96),
        "inside sites, open ground": (1482, 154.05, 588.28, 1283.77),
        "inside sites, built on": (649, 401.18, 1330.94, 2810.96),
        "inside LumberYard": (414, 339.47, 628.15, 1283.77),
        "inside AbandonedMine": (245, 420.82, 785.30, 1066.21),
        "inside CottageC": (139, 53.94, 147.35, 177.97),
        "inside ShipwreckC": (130, 39.42, 279.24, 327.71),
        "inside WesternHouseD": (121, 92.81, 343.27, 414.12),
        "inside Saloon": (113, 176.59, 290.22, 309.81),
        "inside Stable": (88, 67.45, 167.58, 189.57),
        "inside WesternHouseB": (72, 20.41, 305.08, 553.38),
        "inside Outpost_Woodworking": (69, 166.21, 223.36, 227.42),
        "inside Barn": (47, 15.28, 69.28, 85.99),
        "inside Hacienda": (28, 80.14, 108.62, 118.32),
        "inside GeneralStore": (16, 27.49, 36.76, 38.31),
    },
    LAYERS: {                                            # python tools/ground_check.py --fine off --ground low --freeze
        "outside sites": (3981, 6.56, 30.93, 156.99),
        "wild land": (2716, 6.86, 32.15, 156.99),
        "near a site": (1265, 6.00, 27.23, 89.61),
        "standing only": (241, 6.45, 30.20, 111.21),
        "beach": (259, 0.58, 1.95, 5.16),
        "steep": (369, 9.93, 39.24, 119.63),
        "inside sites": (2131, 13.59, 409.80, 3028.29),
        "inside sites, open ground": (1482, 10.30, 115.28, 1554.54),
        "inside sites, built on": (649, 113.80, 609.70, 3028.29),
        "inside LumberYard": (414, 4.85, 19.32, 35.23),
        "inside AbandonedMine": (245, 10.40, 1153.74, 1554.54),
        "inside CottageC": (139, 53.94, 147.35, 177.97),
        "inside ShipwreckC": (130, 39.42, 279.24, 327.71),
        "inside WesternHouseD": (121, 92.08, 343.27, 414.12),
        "inside Saloon": (113, 4.20, 16.59, 32.92),
        "inside Stable": (88, 3.52, 21.60, 42.90),
        "inside WesternHouseB": (72, 20.41, 305.08, 553.38),
        "inside Outpost_Woodworking": (69, 2.30, 12.68, 22.41),
        "inside Barn": (47, 3.30, 15.93, 19.44),
        "inside Hacienda": (28, 8.86, 12.84, 19.94),
        "inside GeneralStore": (16, 8.45, 33.45, 34.97),
    },
}

Line = namedtuple("Line", "n silent median p90 p99 worst within lean")


# --- the places ---------------------------------------------------------------------------------
def vet(rows, kinds=None) -> list:
    """What is wrong with these lines as a file of places: [] when each holds a place, a run's name, how it was recorded and where it lies, and
    nothing else. `kinds`: the kinds of site the server's own data names; a `place` must be one of them (without it: one plain word)."""
    faults = []
    for n, row in enumerate(rows, 1):
        wrong = [k for k in row if k not in KEYS] + [k + " is missing" for k in NEEDED if k not in row]
        for key, value in row.items():
            kind = KEYS.get(key)
            if kind is None:
                continue
            if type(value) is not kind and not (kind is float and type(value) is int):
                wrong.append(f"{key} is a {type(value).__name__}")
            elif kind is float and not math.isfinite(value):
                wrong.append(key + " is no number")
        if not wrong:
            if not RUN.match(row["run"]):
                wrong.append("run is not the name of a log folder")
            if row["how"] not in HOWS or row["region"] not in REGIONS:
                wrong.append("how or region is another word")
            place = row.get("place")
            if place is not None and (place not in kinds if kinds is not None else not WORD.match(place)):
                wrong.append("place is no kind of site")
            if row["region"] != "wild" and place is None:
                wrong.append("no kind of site, at a site")
            if max(abs(row["x"]), abs(row["y"])) > EDGE:
                wrong.append("outside the map")
        if wrong:
            faults.append(f"line {n}: " + ", ".join(wrong))
    return faults


def site_kinds(server: Path = SERVER) -> set | None:
    """The kinds of site of the server's own data (data/poi_places.json); None on a PC without it."""
    try:
        return set(json.loads((server / "data" / "poi_places.json").read_text(encoding="utf-8"))["points"])
    except (OSError, ValueError, KeyError):
        return None


def places(path=TRUTH) -> list:
    """The recorded places, each a dict. A file that vet() does not pass is not used."""
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    faults = vet(rows)
    if faults or not rows:
        raise ValueError(f"{path} is not a file of recorded places: " + "; ".join(faults[:5] or ["it is empty"]))
    return rows


def take(source, target=TRUTH, server: Path = SERVER) -> str:
    """--take: the research's file of places -> tests/ground_truth.jsonl. Only the KEYS are kept, each line is checked, and nothing is
    written when one is wrong. What it did, in words."""
    with open(source, encoding="utf-8") as f:
        raw = [json.loads(line) for line in f if line.strip()]
    left = Counter(k for row in raw for k in row if k not in KEYS)
    rows = [{k: row[k] for k in KEYS if row.get(k) is not None} for row in raw]
    kinds = site_kinds(server)
    faults = vet(rows, kinds)
    if faults or not rows:
        raise ValueError("nothing written: " + "; ".join(faults[:8] or ["no line in it"]))
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, separators=(",", ":")) + "\n")
    return (f"{len(rows)} places of {len({r['run'] for r in rows})} runs written to {target}. Left out: "
            + (", ".join(f"{k} ({n})" for k, n in sorted(left.items())) or "nothing")
            + (". Every `place` is a kind of site of data/poi_places.json." if kinds is not None else ". data/poi_places.json is not here: `place` only checked as a word."))


def groups(rows) -> list:
    """[(its name, OUTSIDE / MIXED / KIND, the numbers of its lines)]; the kinds of site by how many places of open ground they have."""
    out = lambda r: r["region"] != "place"
    tests = [("outside sites", OUTSIDE, out),
             ("wild land", OUTSIDE, lambda r: r["region"] == "wild"),
             ("near a site", OUTSIDE, lambda r: r["region"] == "near"),
             ("standing only", OUTSIDE, lambda r: out(r) and r["how"] == "stand"),
             ("beach", OUTSIDE, lambda r: out(r) and r["z"] < BEACH),
             ("steep", OUTSIDE, lambda r: out(r) and r["slope"] >= STEEP),
             ("inside sites", MIXED, lambda r: not out(r)),
             ("inside sites, open ground", MIXED, lambda r: not out(r) and not r["built"]),
             ("inside sites, built on", MIXED, lambda r: not out(r) and r["built"])]
    kinds = Counter(r["place"] for r in rows if not out(r) and not r["built"])
    for kind, _ in sorted(kinds.items(), key=lambda one: (-one[1], one[0])):
        tests.append(("inside " + kind, KIND, lambda r, kind=kind: not out(r) and not r["built"] and r["place"] == kind))
    return [(name, what, [n for n, r in enumerate(rows) if test(r)]) for name, what, test in tests]


# --- the measuring ------------------------------------------------------------------------------
def rank(values: list, share: float) -> float:
    """The entry at that share of the sorted values, without blending (READ: the judge's script, pct)."""
    return values[min(len(values) - 1, int(share * len(values)))]


def measure(rows, ground) -> list:
    """ground - feet at every place; None where the ground has no answer."""
    offs = []
    for row in rows:
        z = ground(row["x"], row["y"])
        offs.append(None if z is None else z - row["z"])
    return offs


def spread(offs) -> Line:
    """One group's numbers. `lean`: the middle of ground - feet with its sign (above 0: the ground is too high there, things float)."""
    known = sorted(off for off in offs if off is not None)
    if not known:
        return Line(len(offs), len(offs), *([math.nan] * 6))
    far = sorted(abs(off) for off in known)
    return Line(len(offs), len(offs) - len(known), rank(far, .5), rank(far, .9), rank(far, .99), far[-1],
                100.0 * sum(1 for d in far if d <= 5.0) / len(far), rank(known, .5))


def verdict(line: Line, frozen) -> str:
    """same / better / no worse / WORSE, or why the group cannot be held against its frozen numbers at all (in capitals: it fails too)."""
    if frozen is None:
        return "NOT FROZEN"
    if line.n != frozen[0]:
        return "OTHER PLACES"
    if line.silent:
        return "NO ANSWER"
    ups = [now - then for now, then in zip((line.median, line.p90, line.worst), frozen[1:])]
    if max(ups) > SLACK:
        return "WORSE"
    if all(abs(up) <= SAME for up in ups):
        return "same"
    return "better" if min(ups) < -SLACK else "no worse"


def unjudged(what: str, against: str, places_sure) -> str:
    """Why a group is not judged; "" when it is. `places_sure`: of a kind's places, does the server say it knows the height there."""
    if what == OUTSIDE:
        return ""
    if what == MIXED:
        return "a mix, never judged"
    if against != LAYERS:
        return "the land alone knows no site"
    if places_sure is None:
        return "nobody was asked what is known there"
    if all(places_sure):
        return ""
    return "the server does not know this kind's height" if not any(places_sure) else \
        f"the server knows the height at {sum(places_sure)} of {len(places_sure)} places only"


def check(ground, against: str = NATURAL, rows=None, sure=None, gate: bool = False) -> tuple:
    """For a test or another tool. `ground`: any function (x, y) -> height or None. `against`: NATURAL (the land alone) or LAYERS (with
    the sites). `sure`: a function (x, y) -> does the server know the height there (true_ground.Ground(land).sure); without it no kind of
    site is judged. -> ([(name, Line, the frozen numbers or None, the verdict, why it is not judged or "")], [what is worse, in words])."""
    rows = places() if rows is None else rows
    offs, lines, faults = measure(rows, ground), [], []
    for name, what, numbers in groups(rows):
        line, frozen = spread([offs[n] for n in numbers]), FROZEN[against].get(name)
        asked = [bool(sure(rows[n]["x"], rows[n]["y"])) for n in numbers] if what == KIND and against == LAYERS and sure is not None else None
        word, why = verdict(line, frozen), unjudged(what, against, asked)
        lines.append((name, line, frozen, word, why))
        if why or word.islower():
            continue
        if word == "WORSE":
            faults.append(by_how_much(name, line, frozen))
        else:
            faults.append(f"{name}: " + {"NOT FROZEN": "it has no frozen numbers", "NO ANSWER": f"the ground has no answer at {line.silent} of its places",
                                        "OTHER PLACES": f"{line.n} places, the frozen numbers are of {frozen[0] if frozen else 0}"}[word])
    if gate:
        by_name = {name: line for name, line, *_ in lines}
        for name, field, most in GATE:
            line = by_name.get(name)
            now = getattr(line, field) if line is not None else math.nan
            if not now <= most or line.silent:
                faults.append(f"the gate: {name}, {field} {now:.2f}, at most {most:g} is asked")
    return lines, faults


def by_how_much(name: str, line: Line, frozen) -> str:
    return f"{name}: " + ", ".join(f"{title} {now:.2f} against the frozen {then:.2f}" for title, now, then in
                                   zip(("median", "90%", "worst"), (line.median, line.p90, line.worst), frozen[1:]) if now - then > SLACK)


def worse_unjudged(lines) -> list:
    """The groups that are worse than their frozen numbers and that nobody judges, in words: they do not fail, and they are not kept quiet."""
    return [by_how_much(name, line, frozen) for name, line, frozen, word, why in lines if why and word == "WORSE"]


def table(lines) -> str:
    out = []
    for name, line, frozen, word, why in lines:
        then = "frozen %8.2f / %8.2f / %7.1f" % frozen[1:] if frozen else "frozen        - /        - /       -"
        out.append(f"  {name:28s} n={line.n:<5d} median {line.median:8.2f}  90% {line.p90:8.2f}  99% {line.p99:8.2f}  worst {line.worst:7.1f}"
                   f"  within 5: {line.within:5.1f}%  lean {line.lean:+8.2f}  |  {then}  "
                   + (f"({word.lower()}; not judged: {why})" if why else word)
                   + (f"  [no answer at {line.silent}]" if line.silent else ""))
    return "\n".join(out)


# --- the server's own grounds -------------------------------------------------------------------
def start_file(server: Path = SERVER) -> dict:
    """The switches the owner plays with: every `set "ALTA_...=..."` line of the files run_server.bat calls, in its order, and of the files
    those call (a later line wins, as in the start file). Without his saved game and paths. Read only; nothing is run."""
    found: dict = {}

    def read(path: Path, seen: tuple) -> None:
        if path in seen or not path.is_file():
            return
        for text in path.read_text(encoding="utf-8", errors="replace").splitlines():
            called = re.match(r'\s*call\s+"%~dp0([^"]+\.bat)"', text, re.I)
            if called:                                   # %~dp0 is the folder of the file that calls
                read(path.parent.joinpath(*re.split(r"[\\/]", called.group(1))), seen + (path,))
                continue
            said = re.match(r'\s*set "(ALTA_\w+)=(.*)"\s*$', text)
            if said:
                found[said.group(1)] = said.group(2)

    read(server / START.name, ())
    for name in NOT_TAKEN:
        found.pop(name, None)
    return found


def _map(land):
    return land.at


def _low(land):
    from ds.world import true_ground
    return true_ground.Ground(land).low                  # a new one: nothing was walked over, so nothing of the player's feet is in it


def _smooth(land):
    from ds.world import footing
    return lambda x, y: footing.fine(land, x, y)


# its word -> (the frozen numbers it is held against, what it is, how it is made of the land)
GROUNDS = {
    "map": (NATURAL, "the land alone: terrain.land().at", _map),
    "low": (LAYERS, "the land with the settlements' own ground and the outposts' pads: true_ground.Ground(land).low", _low),
    "smooth": (NATURAL, "the land with a curve through its points: footing.fine, the animals' ground", _smooth),
}


def _named(word: str, against, land):
    """(what it is held against, what it is, the function) of --ground."""
    if word in GROUNDS:
        held, what, make = GROUNDS[word]
        return against or held, what, make(land)
    module, _, name = word.partition(":")
    if not name:
        raise ValueError(f"--ground {word}: one of {', '.join(GROUNDS)}, or module:function")
    if against is None:
        raise ValueError("--ground module:function needs --against natural or --against layers")
    return against, f"{module}.{name}(x, y)", getattr(importlib.import_module(module), name)


def tiles_not_known(land) -> list:
    """Of the fine land: the tiles (row, column) of the 1 m ground that are not there or cannot be unpacked; [] when all 256 are, and for a
    land without metres. Each is asked for the height at its middle, through the same call the server uses."""
    metre = getattr(land, "metre", None)
    if metre is None:
        return []
    from ds.world import terrain as T
    middle = lambda n: T.CORNER + (n + 0.5) * T.SIDE * T.METRE
    return [(row, column) for row in range(T.TILES) for column in range(T.TILES) if metre(middle(column), middle(row)) is None]


def _tiles_said(tiles: list) -> str:
    """Those tiles in words, by the file they belong to."""
    by_row = Counter(row for row, _ in tiles)
    return (f"{len(tiles)} of the 256 tiles of the 1 m ground are not known, the 8 m map answers there: "
            + ", ".join(f"ground_1m_{row:02d}.bin ({'all 16' if n == 16 else n})" for row, n in sorted(by_row.items())))


def _metres(land, rows) -> str:
    """Of the fine land: at how many of the places the 1 m ground answered. Where a file is not there the 8 m map does, and that must be seen."""
    metre = getattr(land, "metre", None)
    if metre is None:
        return ""
    without = sum(1 for r in rows if metre(r["x"], r["y"]) is None)
    return ", one height every metre (data/ground_1m_*.bin)" + (
        f"; NOT KNOWN at {without} of the {len(rows)} places, the 8 m map answered there" if without else f", known at all {len(rows)} places")


def _measure(args, out) -> int:
    try:
        rows = places(args.truth)
    except (OSError, ValueError) as ex:
        out(f"The recorded places cannot be read: {type(ex).__name__}: {ex}")
        return 2
    taken = start_file() if args.switches == "start" else {}
    os.environ.update(taken)
    if args.fine:
        os.environ[FINE] = "1" if args.fine == "on" else "0"
    for one in args.set or ():
        name, equals, value = one.partition("=")
        if not equals or not name.startswith("ALTA_"):
            out(f"--set {one}: ALTA_NAME=VALUE is meant. Nothing measured.")
            return 2
        os.environ[name] = value
    if str(SERVER) not in sys.path:
        sys.path.insert(0, str(SERVER))
    from ds.world import terrain, true_ground
    land = terrain.land()
    if land is None:
        out("No land: data/terrain_map.bin is not there or damaged. Nothing measured.")
        return 2
    plain = type(land) is terrain.Terrain
    if args.fine == "on" and plain:
        out(f"The fine land was asked for and terrain.land() gave the 8 m map with {FINE}=1: the fine land is not in this server, "
            "or its files data/ground_1m_*.bin are not here. Nothing measured.")
        return 2
    if args.fine == "off" and not plain:
        out(f"The 8 m map was asked for and terrain.land() gave a {type(land).__name__} with {FINE}=0. Nothing measured.")
        return 2
    try:
        against, what, ground = _named(args.ground, args.against, land)
    except (ValueError, ImportError, AttributeError) as ex:
        out(f"{type(ex).__name__}: {ex}")
        return 2
    lines, faults = check(ground, against, rows, true_ground.Ground(land).sure if against == LAYERS else None, args.gate)
    away = tiles_not_known(land)
    if away:                                             # whatever the numbers say: they know 9 tiles
        faults.append("the fine land is not whole: " + _tiles_said(away))
    runs = len({r["run"] for r in rows})
    out(f"THE GROUND AGAINST THE PLAYER'S FEET: {len(rows)} places of {runs} runs ({Path(args.truth).name}); 1 = a centimetre")
    out(f"ground   : {args.ground} = {what}")
    out(f"land     : {type(land).__module__}.{type(land).__name__}" + (", one height every 8 m (data/terrain_map.bin)" if plain else
                                                                  _metres(land, rows) + ("" if away else "; all 256 tiles can be read")))
    out("switches : " + (f"the start file's ({len(taken)} set)" if taken else "those of this process") + "; of them "
        + ", ".join(f"{name}={os.environ[name]}" if name in os.environ else f"{name} not set" for name in SHOWN))
    out(f"held against the frozen numbers of {'the 8 m land alone' if against == NATURAL else 'the 8 m land with the sites over it'} "
        f"(median / 90% / worst of 28 December 2026); worse = more than {SLACK:g} above one of them")
    out("")
    out(table(lines))
    out("")
    out("  lean: the middle of ground - feet with its sign; above 0 the ground is too HIGH there (things float), under 0 too low (they sink).")
    if args.worst:
        offs = measure(rows, ground)
        far = sorted((n for n, r in enumerate(rows) if r["region"] != "place" and offs[n] is not None), key=lambda n: -abs(offs[n]))[:args.worst]
        out("")
        out(f"  The {len(far)} places outside sites that are farthest off (ground - feet):")
        for n in far:
            r = rows[n]
            out(f"    x {r['x']:10.1f}  y {r['y']:10.1f}  feet {r['z']:8.1f}  {offs[n]:+8.1f}  {r['region']:5s} {r['how']:5s} slope {r['slope']:4.1f}  {r['run']} at {r.get('t', 0):.0f} s")
    if args.gate:
        out("")
        out("  The gate (the plan's step 7 a): " + "; ".join(
            f"{name}, {field} {getattr(line, field):.2f}, at most {most:g}" for name, field, most in GATE for title, line, *_ in lines if title == name))
    if args.freeze:
        out("")
        out(f"    {'NATURAL' if against == NATURAL else 'LAYERS'}: {{")
        for name, line, *_ in lines:
            out(f'        "{name}": ({line.n}, {line.median:.2f}, {line.p90:.2f}, {line.worst:.2f}),')
        out("    },")
    out("")
    quiet = worse_unjudged(lines)
    if quiet:
        out(f"WORSE AND NOT JUDGED ({len(quiet)}; the table says why; it does not change the exit code, somebody has to decide on it):")
        for one in quiet:
            out("  " + one)
        out("")
    if faults:
        out(f"THIS GROUND DOES NOT PASS ({len(faults)}):")
        for fault in faults:
            out("  " + fault)
        return 1
    judged = sum(1 for *_, word, why in lines if not why)
    out(f"NO JUDGED GROUP IS WORSE than the frozen numbers ({judged} groups judged, {len(lines) - judged} only printed"
        + (f", {len(quiet)} of those worse: see above" if quiet else "") + ")" + (", and the gate is met." if args.gate else "."))
    return 0


def main(argv=None, out=print) -> int:
    ask = argparse.ArgumentParser(description="How far a ground of the server lies from the recorded places of the player's feet.")
    ask.add_argument("--ground", default="map", help="map, low, smooth, or module:function of the server (x, y) -> height")
    ask.add_argument("--against", choices=(NATURAL, LAYERS), help="which frozen numbers; needed with module:function")
    ask.add_argument("--fine", choices=("on", "off"), help=f"{FINE}=1 or 0 in this process only")
    ask.add_argument("--switches", choices=("start", "here"), default="start", help="start: those of run_server.bat (default); here: this process's")
    ask.add_argument("--set", action="append", metavar="ALTA_X=VALUE", help="one more switch on top")
    ask.add_argument("--gate", action="store_true", help="also ask the plan's two numbers for the fine land")
    ask.add_argument("--worst", type=int, default=0, metavar="N", help="list the N places outside sites that are farthest off")
    ask.add_argument("--freeze", action="store_true", help="print this ground's numbers as lines for FROZEN")
    ask.add_argument("--truth", default=str(TRUTH), help="another file of recorded places")
    ask.add_argument("--take", metavar="FILE", help="check FILE and write it as tests/ground_truth.jsonl")
    args = ask.parse_args(argv)
    if args.take:
        try:
            out(take(args.take))
        except (OSError, ValueError) as ex:
            out(f"{type(ex).__name__}: {ex}")
            return 2
        return 0
    before = {name: value for name, value in os.environ.items() if name.startswith("ALTA_")}
    try:
        return _measure(args, out)
    finally:                                             # the switches were for this measuring only: a test that calls main() keeps its own
        for name in [name for name in os.environ if name.startswith("ALTA_")]:
            del os.environ[name]
        os.environ.update(before)


if __name__ == "__main__":
    code = main()
    if code == 1:
        sys.stdout.flush()
        sys.stderr.write("ground_check: this ground does not pass (see above)\n")
    raise SystemExit(code)
