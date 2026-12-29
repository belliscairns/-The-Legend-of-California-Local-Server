"""The ground inside the settlements, for who walks there (24 December 2026). Used with ALTA_BANDITS_FIGHT.

Why: the game shapes the land anew round every barn, town and fort, so the server's own map of the land (terrain.py) is wrong there by one
metre at a barn and by thirty at a prison. Whoever belongs to such a place could not take a step: patrol.py leaves alone who does not
stand on the ground that it knows. That is why the bandits of the Barn of Stockton stood still in the session of 24 December.

READ in the game's files (data/settlement_ground.json, made by emulator_out/swarm5/bandits/make_settlement_ground.py, where it says how): for
each kind of settlement in cells of one metre how high its land is, how much of the wild land it replaces (all of it in the middle,
nothing at the rim), and what is built higher than 45 above it. A roof counts as built: nobody walks into a house.
FITTED: how high the lowest and the highest cell lie, from the known spots and plants of the place. CHECKED: the owner's own feet at the
Barn of Stockton are within a hand of it on the open ground. 65 of the 98 kinds are known well enough; in the others nobody walks."""
from __future__ import annotations

import base64
import json
import logging
import math
import os
import struct
import time
import zlib
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.settlement_ground")

FILE = Path(__file__).resolve().parents[2] / "data" / "settlement_ground.json"
METRE = 100.0
STEP = 45.0                              # OURS: so much higher from one cell to the next is a wall or a cliff
GRID = 30_000.0                          # OURS: the places are looked up in squares of this size
UNKNOWN = 2_000.0                        # OURS: so near to a settlement whose ground is not known nobody walks
LOOK = 1.0                               # OURS: seconds; so often it is looked whether the file of the places is another one
_kinds: dict = {}


class Kind:
    """The ground of one kind of settlement, round its own origin."""

    def __init__(self, row: dict) -> None:
        n = self.cells = row["cells"]
        out = lambda word: zlib.decompress(base64.b64decode(row[word]))
        self.land, self.built = out("land"), out("built")
        m = self.rows = len(self.land) // n              # `cells` is the width; two pictures are not square (Outpost_General, _Horse)
        self.height = struct.unpack("<%dh" % (n * m), out("height"))
        if len(self.land) != n * m or len(self.built) != n * m:
            raise ValueError("pictures of different sizes")

    def _between(self, picture, x: float, y: float) -> float | None:
        n = self.cells
        u, v = x / METRE + n / 2 - 0.5, y / METRE + self.rows / 2 - 0.5
        i, j = math.floor(u), math.floor(v)
        if not (0 <= i < n - 1 and 0 <= j < self.rows - 1):
            return None
        u, v, k = u - i, v - j, j * n + i
        return (picture[k] * (1 - u) + picture[k + 1] * u) * (1 - v) + (picture[k + n] * (1 - u) + picture[k + n + 1] * u) * v

    def share(self, x: float, y: float) -> float:
        """How much of the ground there is the settlement's, 0 to 1."""
        return (self._between(self.land, x, y) or 0.0) / 255.0

    def at(self, x: float, y: float) -> float:
        return self._between(self.height, x, y) or 0.0

    def free(self, x: float, y: float) -> bool:
        """Nothing is built there."""
        n = self.cells
        i, j = math.floor(x / METRE + n / 2), math.floor(y / METRE + self.rows / 2)
        return not (0 <= i < n and 0 <= j < self.rows) or not self.built[j * n + i]


def solid(kind, x: float, y: float) -> bool:
    """Something is built there. A kind whose walls are not all known says so itself: what is not `free` there may be only unknown."""
    own = getattr(kind, "solid", None)
    return own(x, y) if own is not None else not kind.free(x, y)


def kinds() -> dict:
    """{name: row or Kind}; empty when the file is not there."""
    if not _kinds:
        try:
            _kinds.update(json.loads(FILE.read_text(encoding="utf-8"))["kinds"])
        except (OSError, ValueError, KeyError) as ex:
            log.warning("the ground of the settlements is not known, nobody walks there: %s: %s", type(ex).__name__, ex)
            _kinds[""] = None
    return _kinds


def kind(name: str) -> Kind | None:
    from . import place_ground                           # ALTA_PLACE_GROUND: the newer file, with the walls of all kinds. None without it
    newer = place_ground.kind(name)
    if newer is not None:
        return newer
    row = kinds().get(name)
    if isinstance(row, dict):
        try:
            row = Kind(row)
        except (KeyError, ValueError, zlib.error, struct.error) as ex:
            log.warning("the ground of %s is damaged: %s: %s", name, type(ex).__name__, ex)
            row = None
        _kinds[name] = row
    if row is None:                                      # ALTA_GROUND_SPOTS: floors from the known spots; None without it
        from . import settlement_floors
        row = settlement_floors.kind(name)
    return row


class Ground:
    """terrain.Terrain with the settlements in it. `points`: {kind: [[x, y, z, yaw], ...]} of this world."""

    def __init__(self, land, points: dict) -> None:
        self._land, self._squares, self._last = land, {}, None
        for name, places in points.items():
            row = kind(name)
            reach = max(row.cells, row.rows) * 50.0 if row and hasattr(row, "cells") else UNKNOWN
            far = reach * 1.42                                # it is a square, and may be turned
            for x, y, z, yaw, *_ in places:
                one = name, x, y, z, math.cos(math.radians(yaw)), math.sin(math.radians(yaw)), reach
                for i in range(math.floor((x - far) / GRID), math.floor((x + far) / GRID) + 1):
                    for j in range(math.floor((y - far) / GRID), math.floor((y + far) / GRID) + 1):
                        self._squares.setdefault((i, j), []).append(one)

    def __getattr__(self, name):
        return getattr(self._land, name)

    def _inside(self, x: float, y: float) -> tuple | None:
        """(its kind or None when it is not known, x and y there, the height of its origin) of the settlement there."""
        for name, ox, oy, oz, c, s, reach in self._squares.get((math.floor(x / GRID), math.floor(y / GRID)), ()):
            dx, dy = x - ox, y - oy
            lx, ly = dx * c + dy * s, dy * c - dx * s
            if abs(lx) < reach and abs(ly) < reach:
                return kind(name), lx, ly, oz
        return None

    def at(self, x: float, y: float) -> float | None:
        return self._over(self._land.at(x, y), x, y)

    def coarse(self, x: float, y: float) -> float | None:
        """at() with the 8 m map under the settlements, whatever the land knows (terrain.Terrain.coarse)."""
        return self._over(getattr(self._land, "coarse", self._land.at)(x, y), x, y)

    def _over(self, z: float | None, x: float, y: float) -> float | None:
        """The settlement's ground, as far as it reaches there, over the wild land of the height `z`."""
        there = self._inside(x, y)
        if there is None or there[0] is None or z is None:
            return z
        own, lx, ly, oz = there
        share = own.share(lx, ly)
        return z + (oz + own.at(lx, ly) - z) * share if share else z

    def __call__(self, x: float, y: float) -> float:
        return self.at(x, y) or 0.0

    def bullet(self, x: float, y: float) -> float | None:
        """The ground that stops a shot; None where it is not known."""
        there = self._inside(x, y)
        if there is not None and hasattr(there[0], "partial") and not there[0].free(*there[1:3]):
            return None                                  # settlement_floors.py: beside its floors nothing is known
        if there is not None and getattr(there[0], "fresh", False) and not hasattr(there[0], "partial") and there[0].share(*there[1:3]) >= 0.02:
            return None                                  # place_ground.py: a fitted ground does not eat bullets that went through until now
        return None if there is not None and there[0] is None else self.at(x, y)

    def usable(self, x: float, y: float) -> bool:
        there = self._inside(x, y)
        if there is None:
            return self._land.usable(x, y)
        own, lx, ly, _ = there
        if own is None or not own.free(lx, ly):
            return False
        share = own.share(lx, ly)
        if share < 0.02:
            return self._land.usable(x, y)
        from .terrain import LOWEST_GROUND
        z = self.coarse(x, y)                            # as terrain.FineTerrain.usable: where one may stand is the same with ALTA_FINE_GROUND
        return z is not None and z >= LOWEST_GROUND and all(
            abs((self.coarse(x + dx, y + dy) or 0.0) - z) <= STEP for dx, dy in ((METRE, 0), (-METRE, 0), (0, METRE), (0, -METRE)))

    def distance(self, x: float, y: float) -> float:
        return 0.0 if self.usable(x, y) else math.inf

    def way_out(self, at, taken=(), far: float = 1_500.0, high: float = 250.0) -> tuple | None:
        """For somebody whose post is in a house: the nearest spot outside, on the ground, with room round it. None when he stands on
        the ground already, more than `high` above it, or in a place that is not known."""
        x, y, z = at
        there = self._inside(x, y)
        if there is None or there[0] is None or abs(z - self(x, y)) > high:
            return None
        room = lambda px, py: all(self.usable(px + dx, py + dy) for dx, dy in ((0, 0), (90, 0), (-90, 0), (0, 90), (0, -90)))
        from .place_ground import OUT, shut_in, words
        if hasattr(there[0], "partial") and hasattr(there[0], "tops") and "out" in words():
            far = max(far, OUT)                          # its walls are known, its ground is not: open land begins 20 m from the middle
        # ALTA_PLACE_GROUND=out: a free corner that no way leads out of is no place either
        walks, corner = abs(z - self(x, y)) <= 50.0 and room(x, y), None
        if walks and not shut_in(self, x, y):
            return None
        for ring in range(1, int(far / METRE) + 1):
            for n in range(6 * ring):
                turn = math.tau * n / (6 * ring)
                px, py = x + ring * METRE * math.cos(turn), y + ring * METRE * math.sin(turn)
                own = self._inside(px, py)
                sure = getattr(own[0], "sure", None) if own is not None else None
                sure = sure is None or sure(own[1], own[2])           # place_ground.Walls: is the height known there
                if (sure or corner is None) and room(px, py) and all(math.dist((px, py), t[:2]) >= 250.0 for t in taken):
                    if sure and not shut_in(self, px, py):
                        return px, py, self(px, py)
                    corner = corner or (px, py, self(px, py))
        return None if walks else corner                 # nowhere a way out: a free corner is still better than a wall


_grounds: dict = {}


_read: dict = {}                         # "last": (the path, when it was looked at, what the file was then, its table)


def _places(outposts) -> dict:
    """outposts.table(), read again only when the file is another one. cover.py asks for the ground at every look and shot of every
    bandit: reading 14 ms of JSON each time held the server up (MEASURED 25 December 2026: 55 looks took 0.8 s). The disk is asked
    once in LOOK seconds, not at every call (MEASURED 29 December 2026: 36 microseconds a call, now 0.1): so much later at most a file
    that was made anew is noticed. Another path is looked at right away."""
    path, now = outposts.FILE, time.monotonic()
    of, when, was, table = _read.get("last") or (None, 0.0, None, None)
    if of is path and now - when < LOOK:
        return table
    try:
        there = os.stat(path)
        key = str(path), there.st_mtime_ns, there.st_size
    except OSError:
        key = None                                       # not there: table() says so, now once a second too
    if key is None or key != was:
        table = outposts.table() or {}
    _read["last"] = path, now, key, table
    return table


def ground(land=None) -> Ground | None:
    """The land with the settlements of this world in it; the bare land when they are not known, None without land."""
    from . import outposts, terrain
    land = terrain.land() if land is None else land
    if land is None:
        return None
    data = _places(outposts)
    if str(data.get("seed")) != (switches.text("ALTA_WORLD_SEED") or "622"):
        return land
    from . import place_ground
    made = id(land), place_ground.key()
    if made not in _grounds:
        _grounds[made] = Ground(land, data.get("points") or {})
    return _grounds[made]
