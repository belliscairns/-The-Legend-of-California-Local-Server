"""Floors for the settlements whose ground is not known (25 December 2026). NOT SEEN in the game: tested offline only. No byte of a new form.

  ALTA_GROUND_SPOTS=1     off: settlement_ground.py as before, and in 33 of its 98 kinds nobody walks and no floor is known

settlement_ground.py has the game's own pictures of the land for 65 kinds. For the other 33 the picture could not be fitted, and the pictures
are not on this disk any more. What IS known of them are the game's own spots, READ: where its people stand and walk (settlements.json), where its
doors and small fires are (settlement_doors.json, settlement_chests.json), each with its height. Here they make small floors:
  * spots within LEVEL of each other in height and APART on the ground are one floor, those at YARD however far apart; it counts with ENOUGH
    spots, one of them of a person
  * it reaches REACH round each spot and along the way between two of them that are near. Its height is the nearest spot's, less what the kind
    of spot stands above the floor (LIFTS: MEASURED below)
  * between and round them nothing is known: there nobody walks and no shot is stopped, as before
  * a floor at YARD (100 above the middle, where the game levels its places: MEASURED, 59 small fires stand 0 above it at the median) is the
    open ground: people walk there. Every other one is a storey of a house: its height is known (a jump lands on it), but nobody walks, as in
    the 65 known kinds nobody walks in a house, for the walls are not known
  * of two floors above each other the yard is meant, then the lowest storey, then a cellar: nobody says which one is asked for
MEASURED on the 65 known kinds (tests/test_settlement_floors.py): the same rule, against the game's own picture of the land.
OURS: LEVEL, APART, REACH, ENOUGH. missing() names the kinds that have too few spots. For those the pictures have to be read again from the
game's files (LHCD_<name>.uasset, emulator_out/swarm5/bandits/geo4.py) or somebody has to walk there."""
from __future__ import annotations

import json
import logging
import math
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.settlement_ground")

SWITCH, DATA = "ALTA_GROUND_SPOTS", Path(__file__).resolve().parents[2] / "data"
LEVEL, APART, REACH, ENOUGH = 25.0, 1_200.0, 200.0, 3
YARD, NEAR_YARD = 100.0, 30.0
LIFTS = {"nodes": 0.0, "patrol": 10.0, "doors": 0.0, "fires": 0.0}
PEOPLE = ("nodes", "patrol")
_made: dict = {}
_files: dict = {}


def on() -> bool:
    return switches.on(SWITCH)


def _file(name: str) -> dict:
    if name not in _files:
        try:
            _files[name] = json.loads((DATA / name).read_text(encoding="utf-8")).get("places") or {}
        except (OSError, ValueError):
            _files[name] = {}
    return _files[name]


def spots(name: str) -> list:
    """[(x, y, height of the floor, kind of spot)] of one kind of settlement, from its middle."""
    people = _file("settlements.json").get(name) or {}
    rows = [(*spot[:3], word) for word in PEOPLE for spot in people.get(word) or ()]
    rows += [(*spot[1:4], "doors") for spot in _file("settlement_doors.json").get(name) or ()]
    rows += [(*spot[:3], "fires") for spot in (_file("settlement_chests.json").get(name) or {}).get("fires") or ()]
    return [(float(x), float(y), float(z) - LIFTS[word], word) for x, y, z, word in rows]


class Floors:
    """The known floors of one kind; it answers what settlement_ground.Kind answers."""
    partial = True

    def __init__(self, floors: list) -> None:
        self.floors = floors                             # [[(x, y, z, kind of spot)]]
        self.ways = []                                   # (rank, x, y, z, x, y, z) of two spots of a floor that are near
        for floor in floors:
            high = floor[0][2] - YARD
            rank = 0.0 if abs(high) <= NEAR_YARD else high if high > 0 else 100_000.0 - high
            for i, a in enumerate(floor):
                self.ways.append((rank, *a[:3], *a[:3]))
                self.ways += [(rank, *a[:3], *b[:3]) for b in floor[:i] if math.dist(a[:2], b[:2]) <= 2 * REACH]

    def _here(self, x: float, y: float) -> tuple | None:
        """(rank, how far from its middle line, its height) of the floor that is meant there; None: nothing is known."""
        best = None
        for rank, ax, ay, az, bx, by, bz in self.ways:
            dx, dy = bx - ax, by - ay
            along = dx * dx + dy * dy
            t = min(1.0, max(0.0, ((x - ax) * dx + (y - ay) * dy) / along)) if along else 0.0
            far = math.hypot(x - ax - t * dx, y - ay - t * dy)
            if far <= REACH and (best is None or (rank, far) < best[:2]):
                best = rank, far, az + (bz - az) * t
        return best

    def share(self, x: float, y: float) -> float:
        return 0.0 if self._here(x, y) is None else 1.0

    def at(self, x: float, y: float) -> float:
        here = self._here(x, y)
        return here[2] if here is not None else 0.0

    def free(self, x: float, y: float) -> bool:
        """The open ground is there."""
        here = self._here(x, y)
        return here is not None and here[0] == 0.0

    def solid(self, x: float, y: float) -> bool:
        """Nobody knows of a wall. (Until 26 December 2026 all that is not `free` counted as a house here, and shots ended in it.)"""
        return False


def fitted(rows: list) -> Floors | None:
    """The floors that these spots agree on; None: there is none."""
    yard = [r for r in rows if abs(r[2] - YARD) <= NEAR_YARD]
    floors = [yard] if len(yard) >= ENOUGH and any(r[3] in PEOPLE for r in yard) else []
    left = sorted((r for r in rows if r not in yard), key=lambda r: (r[2], r[0], r[1]))
    while left:
        floor, grown = [left.pop(0)], True
        while grown:
            near = [r for r in left if abs(r[2] - floor[0][2]) <= LEVEL and any(math.dist(r[:2], f[:2]) <= APART for f in floor)]
            left, grown = [r for r in left if r not in near], bool(near)
            floor += near
        if len(floor) >= ENOUGH and any(r[3] in PEOPLE for r in floor):
            floors.append(floor)
    return Floors(floors) if floors else None


def kind(name: str) -> Floors | None:
    """HOOK settlement_ground.kind, for a kind whose picture is not known. None while off."""
    if not on() or name == "":
        return None
    if name not in _made:
        _made[name] = fitted(spots(name))
    return _made[name]


def missing() -> tuple[list, list]:
    """(the kinds without a picture that have a floor here, the ones that have none either)."""
    from . import settlement_ground
    unknown = [n for n in _file("settlements.json") if n not in settlement_ground.kinds()]
    good = [n for n in unknown if fitted(spots(n)) is not None]
    return good, [n for n in unknown if n not in good]
