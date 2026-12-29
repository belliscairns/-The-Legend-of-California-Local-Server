"""The real walls of every settlement: what a shot or a look does not go through there (27 December 2026, the owner's bug 55: "my shots go
through outposts and all buildings"). NOT SEEN in the game: offline tests only. Nothing is sent: the server only knows better who is hit.

  ALTA_PLACE_WALLS=1      and the word "houses" in ALTA_COVER (or 1), with data/settlement_walls.bin there. Without one of the three: the guesses of
                          cover.py and place_walls.py, as before. cover.py asks here for every shot and look

CAUSE. READ in our code: a shot of the player asked cover.py only, and that knew one picture of each place from above. A house counted when 3 m of it
in one piece lay in the way with nobody in it or beside it; in the 33 kinds that settlement_ground.json lacks none counted, and the outposts were
not among its places at all (data/outposts.json keeps them in a list of their own). So a wall, a shed, a
fence, a tower and whoever sits in a house were no cover from the player. place_walls.py was for the bandits' shots alone, because its walls
are guesses. MEASURED in the owner's run of 26 December (23:20): not one "[COVER]" line, though he shot at a house from 4 m away.

READ in the game's files (tools/make_settlement_walls.py, where it says how): the shapes that the game itself tests against, for each of the 102
kinds of places of this world, with the surface of each. These are walls with their true doorways, windows and holes: nothing is guessed, and what is
open there is open here. Doors are things of their own (doors.py); so are the crates and people that a place is filled with.
INFERRED: that a projectile meets the "simple" and "mixed" shapes and not the finer ones (see the tool).
OURS: whoever shoots out of the middle of a shape is not stopped by that one. A look is a line from eye to eye."""
from __future__ import annotations

import logging
import math
import struct
import zipfile
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.true_walls")

SWITCH = "ALTA_PLACE_WALLS"
FILE = Path(__file__).resolve().parents[2] / "data" / "settlement_walls.bin"
CELL = 400.0                                             # as tools/make_settlement_walls.py
GRID = 30_000.0                                          # OURS: the places are looked up in squares of this size
_file: dict = {}                                         # what was read of FILE
_index: dict = {}                                        # the places of this world


def _turned(q, p) -> tuple:
    """p turned by q (x, y, z, w)."""
    x, y, z, w = q
    a, b, c = 2 * (y * p[2] - z * p[1]), 2 * (z * p[0] - x * p[2]), 2 * (x * p[1] - y * p[0])
    return p[0] + w * a + y * c - z * b, p[1] + w * b + z * a - x * c, p[2] + w * c + x * b - y * a


def _box(a, d, low, high) -> bool:
    """Does a, a + d meet the box?"""
    first, last = 0.0, 1.0
    for p, way, lo, hi in zip(a, d, low, high):
        if way == 0.0:
            if not lo <= p <= hi:
                return False
            continue
        s, t = (lo - p) / way, (hi - p) / way
        if s > t:
            s, t = t, s
        first, last = first if first > s else s, last if last < t else t
        if first > last:
            return False
    return True


def _planes(a, d, planes) -> float | None:
    """Where a, a + d goes into the solid between the planes; None: past it, or it begins inside."""
    first, last = -1.0, 1.0
    for x, y, z, far in planes:
        out, along = x * a[0] + y * a[1] + z * a[2] - far, x * d[0] + y * d[1] + z * d[2]
        if along == 0.0:
            if out > 0.0:
                return None
        elif along < 0.0:
            s = -out / along
            first = s if s > first else first
        else:
            s = -out / along
            last = s if s < last else last
        if first > last:
            return None
    return first if first >= 0.0 else None


def _faces(a, d, corners, faces) -> float | None:
    """Where a, a + d meets the first of the triangles, from either side."""
    best = None
    ax, ay, az = a
    dx, dy, dz = d
    for i, j, k in faces:
        x, y, z = corners[i]
        ux, uy, uz = corners[j]
        vx, vy, vz = corners[k]
        ux, uy, uz, vx, vy, vz = ux - x, uy - y, uz - z, vx - x, vy - y, vz - z
        px, py, pz = dy * vz - dz * vy, dz * vx - dx * vz, dx * vy - dy * vx
        det = ux * px + uy * py + uz * pz
        if -1e-9 < det < 1e-9:
            continue
        tx, ty, tz = ax - x, ay - y, az - z
        u = (tx * px + ty * py + tz * pz) / det
        if not 0.0 <= u <= 1.0:
            continue
        qx, qy, qz = ty * uz - tz * uy, tz * ux - tx * uz, tx * uy - ty * ux
        v = (dx * qx + dy * qy + dz * qz) / det
        if v < 0.0 or u + v > 1.0:
            continue
        s = (vx * qx + vy * qy + vz * qz) / det
        if 0.0 <= s <= 1.0 and (best is None or s < best):
            best = s
    return best


def _round(a, d, low, high, thick: float) -> float | None:
    """Where a, a + d goes into a round bar from `low` to `high`, or into a ball when the two are one; None: past it, or it begins inside."""
    axis = tuple(h - p for p, h in zip(low, high))
    size = sum(c * c for c in axis)
    o = tuple(p - q for p, q in zip(a, low))
    dd = sum(c * c for c in d)
    if not dd:
        return None
    hits = []
    if size > 1e-6:
        along, start = sum(p * q for p, q in zip(d, axis)), sum(p * q for p, q in zip(o, axis))
        beside = max(0.0, min(1.0, start / size))
        if sum((p - q * beside) ** 2 for p, q in zip(o, axis)) <= thick * thick:
            return None
        k = size * dd - along * along
        b = size * sum(p * q for p, q in zip(o, d)) - start * along
        c = size * sum(p * p for p in o) - start * start - thick * thick * size
        if k > 1e-6 and b * b - k * c >= 0.0:
            s = (-b - math.sqrt(b * b - k * c)) / k
            if 0.0 <= s <= 1.0 and 0.0 <= start + s * along <= size:
                hits.append(s)
    elif sum(p * p for p in o) <= thick * thick:
        return None
    for end in (low, high):
        o = tuple(p - q for p, q in zip(a, end))
        b, c = sum(p * q for p, q in zip(o, d)), sum(p * p for p in o) - thick * thick
        if b * b - dd * c >= 0.0:
            s = (-b - math.sqrt(b * b - dd * c)) / dd
            if 0.0 <= s <= 1.0:
                hits.append(s)
    return min(hits, default=None)


class Shapes:
    """hulls.bin and meshes.bin: a shape is unpacked when it is first in the way."""

    def __init__(self, hulls: bytes, meshes: bytes) -> None:
        self._data, self._made = (hulls, meshes), ({}, {})

    def hull(self, at: int) -> tuple:
        made = self._made[0]
        if at not in made:
            size, *box = struct.unpack_from("<i6f", self._data[0], at)
            made[at] = box[:3], box[3:], tuple(struct.iter_unpack("<4f", self._data[0][at + 28:at + 4 + size]))
        return made[at]

    def mesh(self, at: int) -> tuple:
        made, data = self._made[1], self._data[1]
        if at not in made:
            _size, *box, corners, faces = struct.unpack_from("<i6f2i", data, at)
            end = at + 36 + 12 * corners
            made[at] = (box[:3], box[3:], tuple(struct.iter_unpack("<3f", data[at + 36:end])), tuple(struct.iter_unpack("<3i", data[end:end + 12 * faces])))
        return made[at]


class Kind:
    """The walls of one kind of settlement, round its own origin."""

    def __init__(self, data: bytes, shapes: Shapes) -> None:
        self.shapes = shapes
        capsules, balls, hulls, meshes, squares, self.reach = struct.unpack_from("<5if", data)
        o, self.pieces = 24, []
        for form, many in (("<7f", capsules), ("<4f", balls), ("<7fi", hulls), ("<10fi", meshes)):
            end = o + struct.calcsize(form) * many
            self.pieces += struct.iter_unpack(form, data[o:end])
            o = end
        n = len(self.pieces)
        self.first = capsules, capsules + balls, capsules + balls + hulls      # up to here bars, balls, hulls; then meshes
        self.surfaces, o = data[o:o + n], o + n
        self.heights, o = struct.unpack_from("<%dh" % (2 * n), data, o), o + 4 * n
        begins, self.squares = o + 8 * squares, {}
        for i, j, many in struct.iter_unpack("<2hi", data[o:begins]):
            self.squares[i, j] = struct.unpack_from("<%dH" % many, data, begins)
            begins += 2 * many
        if begins != len(data):
            raise ValueError("the file does not end where it should")

    def _piece(self, n: int, a, d) -> float | None:
        row, (bars, balls, hulls) = self.pieces[n], self.first
        if n < bars:
            return _round(a, d, row[:3], row[3:6], row[6])
        if n < balls:
            return _round(a, d, row[:3], row[:3], row[3])
        x, y, z, w = row[3:7]
        back = -x, -y, -z, w
        a, d = _turned(back, (a[0] - row[0], a[1] - row[1], a[2] - row[2])), _turned(back, d)
        if n < hulls:
            low, high, planes = self.shapes.hull(row[7])
            return _planes(a, d, planes) if _box(a, d, low, high) else None
        size = row[7:10]
        if 0.0 in size:
            return None
        a, d = tuple(p / s for p, s in zip(a, size)), tuple(p / s for p, s in zip(d, size))
        low, high, corners, faces = self.shapes.mesh(row[10])
        return _faces(a, d, corners, faces) if _box(a, d, low, high) else None

    def meets(self, a, b) -> tuple | None:
        """(how far along a-b, 0 to 1; the number of its surface) of the first wall on the straight way; both from the origin of the place."""
        d = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        best, seen = None, set()
        i, j = math.floor(a[0] / CELL), math.floor(a[1] / CELL)
        ends = math.floor(b[0] / CELL), math.floor(b[1] / CELL)
        step = 1 if d[0] > 0 else -1, 1 if d[1] > 0 else -1
        wide = tuple(CELL / abs(c) if c else math.inf for c in d[:2])
        nexts = [((k + (c > 0)) * CELL - p) / c if c else math.inf for k, c, p in zip((i, j), d, a)]
        begins = 0.0
        for _ in range(abs(ends[0] - i) + abs(ends[1] - j) + 1):              # square by square, the nearest first
            leaves = min(1.0, *nexts)
            z, to = a[2] + d[2] * begins, a[2] + d[2] * leaves
            low, high = (z, to) if z < to else (to, z)
            for n in self.squares.get((i, j), ()):
                if n in seen or self.heights[2 * n] > high + 1.0 or self.heights[2 * n + 1] < low - 1.0:
                    continue
                seen.add(n)
                s = self._piece(n, a, d)
                if s is not None and (best is None or s < best[0]):
                    best = s, self.surfaces[n]
            if best is not None and best[0] <= leaves:
                return best
            begins = leaves
            if nexts[0] < nexts[1]:
                i, nexts[0] = i + step[0], nexts[0] + wide[0]
            else:
                j, nexts[1] = j + step[1], nexts[1] + wide[1]
        return best


def _open() -> dict:
    """What FILE holds, read once: {"reach": {kind: how far}, "shapes", "kinds": {name: Kind}}."""
    if _file.get("key") != FILE:
        reach, shapes = {}, None
        if FILE.is_file():
            try:
                with zipfile.ZipFile(FILE) as z:
                    reach = {name: float(far) for name, far in (line.split() for line in z.read("reach.txt").decode().splitlines())}
                    shapes = Shapes(z.read("hulls.bin"), z.read("meshes.bin"))
            except Exception as ex:  # noqa: BLE001 - a damaged file: as if there were none
                log.warning("data/%s cannot be read, the walls of the settlements are guessed: %s: %s", FILE.name, type(ex).__name__, ex)
                reach = {}
        _index.clear()
        _file.update(key=FILE, reach=reach, shapes=shapes, kinds={})
    return _file


def on() -> bool:
    """Both: cover.py has to hang it on shots and looks, or the guesses of place_walls.py would be gone and nothing in their place."""
    from . import cover
    return switches.on(SWITCH) and "houses" in cover.words()


def kind(name: str) -> Kind | None:
    held = _open()
    if name not in held["reach"]:
        return None
    if name not in held["kinds"]:
        try:
            with zipfile.ZipFile(FILE) as z:
                held["kinds"][name] = Kind(z.read(name), held["shapes"])
        except Exception as ex:  # noqa: BLE001 - said once; a shot must never fail for a wall
            log.warning("the walls of %s are damaged in data/%s: %s: %s", name, FILE.name, type(ex).__name__, ex)
            held["kinds"][name] = None
            held["reach"].pop(name)                      # from now on they are guessed
            _index.clear()
    return held["kinds"][name]


def _places() -> dict:
    """{square: [(kind, x, y, z, cos, sin, reach)]} of this world."""
    from . import outposts, settlement_ground
    held = _open()
    key = held["key"], outposts.FILE, switches.text("ALTA_WORLD_SEED") or "622"
    if _index.get("key") != key:                         # asked at every shot and look: no file is looked at here
        data = settlement_ground._places(outposts)
        squares: dict = {}
        # the outposts stand in a list of their own there, which settlement_ground.Ground does not read: no picture knew them
        rows = [*(data.get("points") or {}).items(), *(data.get("outposts") or {}).items()]
        for name, places in rows if str(data.get("seed")) == key[-1] else ():
            far = held["reach"].get(name)
            for x, y, z, yaw, *_ in places if far else ():
                one = name, x, y, z, math.cos(math.radians(yaw)), math.sin(math.radians(yaw)), far
                for i in range(math.floor((x - far) / GRID), math.floor((x + far) / GRID) + 1):
                    for j in range(math.floor((y - far) / GRID), math.floor((y + far) / GRID) + 1):
                        squares.setdefault((i, j), []).append(one)
        _index.update(key=key, squares=squares)
    return _index["squares"]


def covers(x: float, y: float) -> bool:
    """That spot lies in a place whose real walls are known and used: nobody has to guess there."""
    return on() and any(math.hypot(x - ox, y - oy) <= far for _name, ox, oy, _z, _c, _s, far in _places().get((math.floor(x / GRID), math.floor(y / GRID)), ()))


def whole(a, b) -> bool:
    """All of the way a-b lies in one such place (they are round): then the guesses have nothing to say, and nobody asks them metre by metre."""
    return on() and any(math.hypot(a[0] - ox, a[1] - oy) <= far and math.hypot(b[0] - ox, b[1] - oy) <= far
                        for _name, ox, oy, _z, _c, _s, far in _places().get((math.floor(a[0] / GRID), math.floor(a[1] / GRID)), ()))


def meets(a, b) -> tuple | None:
    """(how far along a-b, 0 to 1; the number of the surface) of the first wall of a settlement on the straight way. None without the switch."""
    if not on():
        return None
    squares, places = _places(), {}
    size = math.dist(a[:2], b[:2])
    for n in range(int(size / GRID * 4) + 2):
        s = min(1.0, n * GRID / 4 / size) if size else 0.0
        for one in squares.get((math.floor((a[0] + (b[0] - a[0]) * s) / GRID), math.floor((a[1] + (b[1] - a[1]) * s) / GRID)), ()):
            places[one] = None
    best = None
    for name, ox, oy, oz, c, s, far in places:
        ax, ay, bx, by = a[0] - ox, a[1] - oy, b[0] - ox, b[1] - oy
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, -(ax * dx + ay * dy) / (dx * dx + dy * dy))) if dx or dy else 0.0
        if math.hypot(ax + dx * t, ay + dy * t) > far:   # it goes past the whole place
            continue
        own = kind(name)
        if own is None:
            continue
        found = own.meets((ax * c + ay * s, ay * c - ax * s, a[2] - oz), (bx * c + by * s, by * c - bx * s, b[2] - oz))
        if found is not None and (best is None or found[0] < best[0]):
            best = found
    return best
