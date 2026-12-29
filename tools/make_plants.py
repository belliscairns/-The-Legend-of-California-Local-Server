"""Writes data/plants_00.bin to plants_15.bin: where the game's own files put the trees, rocks, bushes and loose things of the whole map;
and data/plants_known.json: what stored readings of the running game showed about them.

    python tools/make_plants.py [the folder with emulator_out/ and the game]     reads only, half a minute; writes all 17 files or none
    python tools/make_plants.py --compare                                        the files against the two stored readings, in three read circles
    python tools/make_plants.py --near X Y R                                     what the files hold within R units of a place

No server code reads these files yet. `Plants` below is the reading side; it is NOT wired into the server.

WHAT THE GAME'S FILES HOLD (READ by the two research readers of 28 December 2026, plantfiles and plantfiles-check, from the game's own writer
FUN_14634c5b0, header reader FUN_146343a20 and unpacker FUN_146286f10; put together here and CHECKED by the bytes on every run):
  Alta/Content/Alta/Levels/World/LevelData/SVD_AltaCalifornia/SVD_AltaCalifornia_TerrainSpawnChunkBulkData_0_X_Y.uasset, 256 files, one for
  each tile of 32 x 32 squares. (The 256 files ..._1_X_Y are the grass: not read here.) A file is four hashes, a list of its squares (square
  x y z, how long, where) and then one blob for each square. A square is 3200 units to a side; square (x, y, z) begins in the world at
  x * 3200 - 816000, y * 3200 - 816000, z * 3200 (MEASURED by the second reader by voting: no other corner fits, no axis is swapped).
  A blob ("DCST" at 0x3c) is a box, nine counts at 0x18 and, from 0x108, its tables one after the other: the types and which nodes each
  type covers; for each NODE two halves of a key, a sim number, a node index, a rule number and one more number, a box of 12 floats (lowest
  and highest place, lowest and highest size), which points and which tags are its own; five tables of the points of type 6 and two lookups;
  then the POINTS, 10 bytes each (turn, size and the place as 10 bits a side inside the node's box), then the tags.
  A node is the result of one rule for one square: all its points are of the same sort. Its KEY here is (second half, node index): 483 keys.
  Type 1: one fixed mesh (INFERRED, not read: of the 20 such keys with 5 or more drawn things on their points 17 show one mesh only, of all
  70 with any drawn thing 52: MEASURED by this tool on 28 December 2026). Type 6: a "dynamic palette": WHICH mesh of its
  group, its size, a small shift and whether anything stands there at all is decided when the game runs: that step is not read. Type 4: unknown.
  What the numbers of a node mean was not read. The sim number is the fourth number of the game's own key of a drawn group of plants
  (MEASURED by the research: 143 of 144 nodes of one tile); the "rule number" was taken for the number of the rule file (a GUESS).
CHECKED on every run, and nothing is written when one fails: 256 tiles; the list of a file and a plain search for "DCST" give the same places;
every table of every blob ends where the next begins and the last one with the blob; the nodes share out the points without a gap.

WHAT IS WRITTEN: every point of every key but the 13 of BACKGROUND, in the game's order, nothing left out by where it lies: a point may lie
OUTSIDE its own square (MEASURED: up to 773 units; the node's box says so), and that is right, not a fault. Not written: the turn and the
size of a point (the turn was never compared with a drawn one; the size was the drawn size for 448 of 513 things on points of type 1, but
only for 2,275 of 26,349 on points of type 6), the tags, the tables of the points of type 6 (their bytes do not say whether a point is drawn:
MEASURED key by key).

WHAT THE FILES DO NOT SAY, and what is marked instead:
  - In about one square in seven of what was read the game plants ANEW when the world starts, and the baked points are not what is drawn
    there (MEASURED by the research, counted again here: 597 of 4,255 read squares; the research: of the baked points of the tree file
    0.8% have a drawn thing within 2 units there, 85.4% in the squares seen as baked). Nothing in a blob marks such a square. So
    plants_known.json gives columns of squares MARKS: NEAR_SITE (the rule that held in all 117 cases, counted again here: its middle is within 50 m of a placed site of
    data/poi_places.json), and what the stored reading data/foliage_places.json showed there: REPLANTED, AS_BAKED or MIXED. Most replanted
    squares lie in bands away from any site (503 of the 597): those are known only where the land was read. A square without a mark is
    NOT known to be as baked. Why the game plants a square anew is not read (the research's GUESS: land shaped when the world starts).
  - What a key is. From the files: its type, its numbers, how many points, whether it is in the game's own tree file
    (World/AFI_AltaCalifornia, 41 keys; they are not all the trees). From the stored reading (MEASURED, not from the files): which meshes
    were drawn on its points, and how many of its points in the squares seen as baked had a drawn thing on them. The reading keeps only
    what can be felled, mined or picked up, and small things only near where it was taken: a key never seen is not a key never drawn.
The marks and what was seen belong to world number 622, the one of both data files. They do NOT come from the game's plant files, and the
stored reading grows while one plays: so they lie in a small file of their own, and the 16 large ones change only with a new build of the game.

THE 16 FILES (OURS; little-endian; file N holds the squares with y from 32 * N to 32 * N + 31), from the game's files alone:
  HEAD     "ALP1", version 1, the row N, how many keys, squares, nodes and points; REACH: how far a point of the whole map lies outside its
           own square at the most, rounded up, plus 1; then where the six parts begin and how long the last one is
  keys     for each key 16 bytes (KEY): second half, first half (0 when its nodes have none), node index, type, the node's
           last number, flags (TREE_FILE). The same table in all 16 files; a key's number is its place in it
  columns  32 x 512 + 1 numbers: where the squares of column (x, y) begin among the squares; the next number is where they end
  squares  for each square 12 bytes (SQUARE): z, its first node, its first point; one more at the end. Sorted by y, x, z
  nodes    for each node 10 bytes (NODE): the key's number, how many points, the rule number, the sim number (-1: none), and which node of
           the game's blob it was (the nodes of the 13 background keys are left out, so this number has gaps)
  points   for each point 12 bytes: x, y, z as three floats, counted from the corner of its square (a float as the game's unpacker has it)
  about    a JSON text, the same in all 16: the counts of the whole map, for each key what the files say of it, and a checksum of each of the
           16 files, so that a damaged file or a mix of two makings is noticed

THE SMALL FILE plants_known.json (OURS): "set" (a checksum of the about text above: which 16 files it belongs to), "marks" (each mark with its
columns as the numbers y * 512 + x), "seen" (which reading) and "keys" (what was seen of each key, and its group)"""
from __future__ import annotations

import collections
import json
import math
import os
import re
import shutil
import struct
import sys
import time
import zlib
from array import array
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
OUT, KNOWN = "plants_%02d.bin", "plants_known.json"
TILE_FILE = "Alta/Content/Alta/Levels/World/LevelData/SVD_AltaCalifornia/SVD_AltaCalifornia_TerrainSpawnChunkBulkData_0_%d_%d.uasset"
TREE_FILE_NAME = "World/AFI_AltaCalifornia.uasset"
SIDE, CORNER = 3200.0, -816000.0                         # READ and MEASURED, see above
TILES, ACROSS = 16, 32                                   # tiles to a side of the map, squares to a side of a tile
WIDE = TILES * ACROSS                                    # 512 squares to a side of the map
BLOB, TABLES = b"DCST", 0x108

# MEASURED by both research readers and here: the 13 keys with the most points (70,948,557 of 74,380,367). The first four lie in nearly every
# square, open sea too; all 13 carry the rule number 14; a drawn thing sits on fewer than 1 in 1000 of their points. Not written.
BACKGROUND = ((0x02097f4c, 14), (0x20386b1a, 13), (0xe08a5be3, 11), (0xe18f6398, 29), (0xeab860f1, 19), (0xc13952f2, 24), (0xd915a131, 26),
              (0x5585cdfe, 18), (0x9254e235, 17), (0x1925ab6a, 27), (0xc4cdf09a, 23), (0xb650702f, 28), (0xd7589dde, 20))
# MEASURED on build 0.1.25612 by two independent readers. Another count is another build: then nothing is written without --other-build.
BUILD = {"tiles": 256, "squares": 289_688, "points": 74_380_367, "keys": 483, "failures": 0, "written points": 3_431_810, "written keys": 470}

MAGIC, VERSION = b"ALP1", 2                              # OURS
HEAD, KEY, SQUARE, NODE, POINT = "<4s6If7I", "<IIHBxHH", "<h2xII", "<3HhH", 12
COLUMNS = ACROSS * WIDE
GROUPS = ("", "tree", "rock", "pick")                    # OURS: the kinds of data/foliage_places.json; "" = not known
TREE_FILE = 1                                            # a key's flag: it is in the game's own tree file
NEAR_SITE, REPLANTED, AS_BAKED, MIXED = 1, 2, 4, 8       # OURS: the marks of a column of squares
SITE = 5000.0                # MEASURED: all 117 read squares whose middle is this near a placed site were planted anew, wholly (94) or partly (23)
FAR = 60000.0                # as the research: a drawn thing counts when it is this near the middle of a read circle
ANY, ON_IT = 25.0, 2.0       # as the research: "no baked point of any key this near" = not from the bake; "a drawn thing this near" = on the point
OFF_GROUND = 200.0           # OURS, for plant_grids.json only, see drawn()
ENOUGH, MOSTLY = 5, 0.8      # as the research: a square is judged from 5 drawn things; anew when this share of them is not from the bake
GROUP_FROM, GROUP_SHARE = 5, 0.8   # OURS: a key gets a group when this many things were seen on its points and this share is of one kind
CELL = 50.0


# ------------------------------------------------------------------ the game's files ------------------------------------------------------------
_GAME: dict = {}


def game(root: Path):
    """(the container, its module): emulator_out/recovered/tools/utoc_read.py, which reads the game's files as they are. It stops when
    the container is encrypted; nothing here looks for a key."""
    if root not in _GAME:
        tools = root / "emulator_out" / "recovered" / "tools"
        if not (tools / "utoc_read.py").is_file():
            raise SystemExit(f"no {tools / 'utoc_read.py'}: give the folder that holds emulator_out/ and the game")
        sys.path.insert(0, str(tools))
        import utoc_read
        try:
            _GAME[root] = (utoc_read.Container(), utoc_read)
        except OSError as ex:
            raise SystemExit(f"the game's files are not under {root} ({ex.filename}): give the folder that holds emulator_out/ and the game")
    return _GAME[root]


def _fields(b: bytes, o: int) -> tuple:
    """(which fields are written, where their values begin): two bytes a group (skip 7 bits, 'some are empty' 1, last 1, how many 7), then
    one bit for each field of a group that says 'some are empty'. READ: the head of utoc_read.py."""
    groups, bits = [], 0
    while True:
        v, = struct.unpack_from("<H", b, o)
        o += 2
        groups.append((v & 0x7f, bool(v & 0x80), v >> 9))
        bits += (v >> 9) if v & 0x80 else 0
        if v & 0x100:
            break
    empty = 0
    if bits:
        size = 1 if bits <= 8 else 2 if bits <= 16 else 4 * ((bits + 31) // 32)
        empty, o = int.from_bytes(b[o:o + size], "little"), o + size
    at, out, bit = 0, [], 0
    for skip, some, many in groups:
        at += skip
        for _ in range(many):
            if not (some and empty >> bit & 1):
                out.append(at)
            bit += some
            at += 1
    return out, o


def tile(raw: bytes, header: int) -> tuple:
    """({0: TileDataHash, 1: TerrainSpawnerHash, 2: StaticBlendShapeHash, 3: CacheFormat}, [(x, y, z, how long, where)], where the first blob
    begins) of one tile file. `header` is where the package's own head ends."""
    which, o = _fields(raw, header)
    hashes, squares = {}, []
    for field in which:
        if field < 4:
            hashes[field], = struct.unpack_from("<I", raw, o)
            o += 4
        elif field == 4:
            many, = struct.unpack_from("<i", raw, o)
            o += 4
            for _ in range(many):
                inner, o = _fields(raw, o)
                x = y = z = size = where = 0
                for part in inner:
                    if part == 0:
                        x, y, z = struct.unpack_from("<3i", raw, o)
                        o += 12
                    elif part == 1:
                        size, = struct.unpack_from("<i", raw, o)
                        o += 4
                    elif part == 2:
                        where, = struct.unpack_from("<i", raw, o)
                        o += 4
                    else:
                        raise ValueError(f"a square with a field {part}")
                squares.append((x, y, z, size, where))
        else:
            raise ValueError(f"a tile with a field {field}")
    if raw[o + 4:o + 8] != b"CSTV":                      # four bytes, this word, eight bytes (they read 0), then the blobs
        raise ValueError("no CSTV after the list of squares")
    return hashes, squares, o + 16


def _up4(n: int) -> int:
    return (n + 3) & ~3


class Blob:
    """One square's blob. `faults` names what does not add up (nothing, in every blob of the game)."""
    __slots__ = ("counts", "mark", "types", "first", "second", "sim", "index", "rule", "last", "boxes", "begin", "end", "points", "faults")

    def __init__(self, b: bytes, at: int, size: int | None = None) -> None:
        if b[at + 0x3c:at + 0x40] != BLOB:
            raise ValueError("no blob here")
        self.mark, a, n, c, d, e, f, g, h = struct.unpack_from("<9I", b, at + 0x18)
        self.counts = (a, n, c, d, e, f, g, h)
        o = at + TABLES
        types, o = b[o:o + a], at + _up4(o + a - at)
        covers = struct.unpack_from(f"<{2 * a}I", b, o)
        o += 8 * a
        self.first = struct.unpack_from(f"<{n}I", b, o)
        self.second = struct.unpack_from(f"<{n}I", b, o + 4 * n)
        self.sim = struct.unpack_from(f"<{n}h", b, o + 8 * n)
        self.index = struct.unpack_from(f"<{n}H", b, o + 10 * n)
        self.rule = struct.unpack_from(f"<{n}H", b, o + 12 * n)
        self.last = struct.unpack_from(f"<{n}H", b, o + 14 * n)
        o = at + _up4(o + 16 * n - at)
        self.boxes, o = o, o + 48 * n
        self.begin = struct.unpack_from(f"<{n}I", b, o)
        self.end = struct.unpack_from(f"<{n}I", b, o + 4 * n)
        tags = struct.unpack_from(f"<{2 * n}I", b, o + 8 * n)
        o = at + _up4(o + 16 * n + 5 * c - at)           # the five tables of the points of type 6: a number of 2 bytes and three bytes each
        o += 4 * f + 8 * d + 6 * e                       # their values, and the two lookups
        self.points, o = o, o + 10 * g
        o += 2 * h
        self.faults = []
        if size is not None and o - at != size and _up4(o - at) != size:
            self.faults.append(f"its tables end at {o - at}, the blob at {size}")
        if a and (covers[0] != 0 or covers[2 * a - 1] != n or any(covers[a + i] != covers[i + 1] for i in range(a - 1))):
            self.faults.append("the types do not share out the nodes")
        if n and (self.begin[0] != 0 or self.end[-1] != g or any(self.end[i] != self.begin[i + 1] for i in range(n - 1))):
            self.faults.append("the nodes do not share out the points")
        if any(tags[i] > tags[n + i] or tags[n + i] > h for i in range(n)):
            self.faults.append("a node's tags lie outside the tags")
        self.types = [0] * n
        for t in range(a):
            for i in range(covers[t], min(covers[a + t], n)):
                self.types[i] = types[t]

    def places(self, b: bytes, i: int) -> list:
        """[x, y, z, x, y, z, ...] of the points of node i, counted from the corner of the square. READ: the place is three numbers of 10
        bits (x: the low 10 of the third pair of bytes; y: its high 6 and bits 10 to 13 of the fourth; z: the low 10 of the fourth), each
        a share of 1023 of the way from the low to the high side of the node's box."""
        lx, ly, lz, hx, hy, hz = struct.unpack_from("<6f", b, self.boxes + 48 * i)
        sx, sy, sz, out = (hx - lx) / 1023.0, (hy - ly) / 1023.0, (hz - lz) / 1023.0, []
        for _, _, p2, p3, _ in struct.iter_unpack("<5H", b[self.points + 10 * self.begin[i]:self.points + 10 * self.end[i]]):
            out += (lx + (p2 & 0x3ff) * sx, ly + ((p2 >> 10) | ((p3 >> 10) & 0xf) << 6) * sy, lz + (p3 & 0x3ff) * sz)
        return out


# ------------------------------------------------------------------ the stored reading ----------------------------------------------------------
class Seen:
    """data/foliage_places.json against the baked points: which squares the game planted anew, and what was drawn on which key."""

    def __init__(self, file: Path) -> None:
        self.spots = collections.defaultdict(list)       # every drawn thing, also those farther than FAR: a square at the edge has both
        self.things, self.cells, self.kinds, self.recipes, self.world = [], collections.defaultdict(list), {}, {}, None
        if file.is_file():
            read = json.loads(file.read_text(encoding="utf-8"))
            self.world, areas = read.get("seed"), read["areas"]
            for mesh, row in read["meshes"].items():
                self.kinds[mesh], self.recipes[mesh] = row.get("kind") or "", row.get("recipe") or ""
            for mesh, places in read["places"].items():
                for x, y, *_ in places:
                    self.spots[(int(x // CELL), int(y // CELL))].append((x, y))
                    if min(math.hypot(x - a[0], y - a[1]) for a in areas) <= FAR:
                        self.cells[(int(x // CELL), int(y // CELL))].append(len(self.things))
                        self.things.append((x, y, mesh))
        self.close = {(i + a, j + b) for i, j in self.spots for a in (-1, 0, 1) for b in (-1, 0, 1)}
        self.best = [None] * len(self.things)            # (how far, the key, which point) of the nearest baked point of any key within ANY
        own = {column(x, y) for x, y, _ in self.things}
        self.watch = {(i + a, j + b) for i, j in own for a in (-1, 0, 1) for b in (-1, 0, 1)}     # a point lies less than a square outside its own
        self.baked = collections.Counter()               # (column, key) -> points, in the watched columns
        self.on: set = set()                             # (key, which point) of the points with a drawn thing within ON_IT

    def point(self, x: float, y: float, key: tuple, which: tuple) -> None:
        """One baked point of a watched column, of any key, in the world."""
        i, j = int(x // CELL), int(y // CELL)
        if (i, j) in self.close:
            for a in (i - 1, i, i + 1):
                for b in (j - 1, j, j + 1):
                    if any(math.hypot(u - x, v - y) <= ON_IT for u, v in self.spots.get((a, b), ())):
                        self.on.add((key, which))
                    for n in self.cells.get((a, b), ()):
                        far = math.hypot(self.things[n][0] - x, self.things[n][1] - y)
                        if far <= ANY and (self.best[n] is None or far < self.best[n][0]):
                            self.best[n] = (far, key, which)

    def marks(self) -> dict:
        """{column: REPLANTED, AS_BAKED or MIXED} of the columns with at least ENOUGH drawn things."""
        drawn, strange = collections.Counter(), collections.Counter()
        for (x, y, _), best in zip(self.things, self.best):
            drawn[column(x, y)] += 1
            strange[column(x, y)] += best is None
        return {c: AS_BAKED if not strange[c] else REPLANTED if strange[c] / n >= MOSTLY else MIXED for c, n in drawn.items() if n >= ENOUGH}

    def keys(self, marks: dict) -> dict:
        """{key: {"things": {kind: how many}, "meshes": {mesh: how many}, "as_baked": [points in squares seen as baked, of them with a drawn
        thing within ON_IT]}}. A thing counts for the key of the point nearest to it, when that one is within ON_IT."""
        out = collections.defaultdict(lambda: {"things": collections.Counter(), "meshes": collections.Counter(), "as_baked": [0, 0]})
        for (_, _, mesh), best in zip(self.things, self.best):
            if best is not None and best[0] <= ON_IT:
                out[best[1]]["things"][self.kinds.get(mesh, "")] += 1
                out[best[1]]["meshes"][mesh] += 1
        for (col, key), many in self.baked.items():
            if marks.get(col) == AS_BAKED:
                out[key]["as_baked"][0] += many
        for key, which in self.on:
            if marks.get(which[:2]) == AS_BAKED:
                out[key]["as_baked"][1] += 1
        return out


def column(x: float, y: float) -> tuple:
    """The column of squares (x, y) that a place of the world lies in."""
    return int((x - CORNER) // SIDE), int((y - CORNER) // SIDE)


def sites(file: Path) -> tuple:
    """([(x, y)] of the placed sites and outposts of data/poi_places.json, the world's number)."""
    if not file.is_file():
        return [], None
    read = json.loads(file.read_text(encoding="utf-8"))
    return [(p[0], p[1]) for rows in read["points"].values() for p in rows], read.get("seed")


def near_site(places: list) -> set:
    """The columns whose middle is within SITE of a site."""
    out, reach = set(), int(SITE // SIDE) + 1
    for x, y in places:
        i, j = column(x, y)
        for a in range(i - reach, i + reach + 1):
            for b in range(j - reach, j + reach + 1):
                if math.hypot(a * SIDE + CORNER + SIDE / 2 - x, b * SIDE + CORNER + SIDE / 2 - y) <= SITE:
                    out.add((a, b))
    return out


# ------------------------------------------------------------------ the whole map ---------------------------------------------------------------
def tiles_of(root: Path):
    """(tile x, tile y, the file's bytes, where its package head ends) of all the tiles the game has, row by row."""
    c, reader = game(root)
    for ty in range(TILES):
        for tx in range(TILES):
            n = c.files.get(TILE_FILE % (tx, ty))
            if n is not None:
                raw = c.read(n)
                yield tx, ty, raw, reader.Package(raw).header_size


def tree_file(root: Path) -> dict:
    """{key: points} of the game's own tree file: the same blobs, found by their word."""
    c, _ = game(root)
    name = next((p for p in c.files if p.endswith(TREE_FILE_NAME)), None)
    out = collections.Counter()
    if name:
        raw = c.read(c.files[name])
        for found in re.finditer(BLOB, raw):
            blob = Blob(raw, found.start() - 0x3c)
            if blob.faults:
                raise ValueError(f"the tree file: {blob.faults}")
            for i in range(blob.counts[1]):
                out[(blob.second[i], blob.index[i])] += blob.end[i] - blob.begin[i]
    return dict(out)


def read_map(tiles, seen: Seen, say=print) -> dict:
    """Everything of the standard tiles: the counts, each key's facts and, row by row, the squares with their nodes and points."""
    count = collections.Counter()
    keys = collections.defaultdict(lambda: {"points": 0, "nodes": 0, "squares": 0, "types": set(), "first": set(), "last": set(),
                                            "rules": collections.Counter(), "sim": collections.Counter()})
    rows, hashes, faults, reach = [dict() for _ in range(TILES)], collections.Counter(), [], 0.0
    background = set(BACKGROUND)
    for tx, ty, raw, header in tiles:
        try:
            head, squares, base = tile(raw, header)
        except (ValueError, struct.error) as ex:
            faults.append(f"tile {tx} {ty}: {ex}")
            continue
        count["tiles"] += 1
        hashes[(head.get(1), head.get(3))] += 1
        if [base + s[4] for s in squares] != [m.start() - 0x3c for m in re.finditer(BLOB, raw)]:
            faults.append(f"tile {tx} {ty}: its list of squares and a search for the blobs differ")
            continue
        for x, y, z, size, where in squares:
            try:
                blob = Blob(raw, base + where, size)
            except (ValueError, struct.error) as ex:
                faults.append(f"square {x} {y} {z}: {ex}")
                continue
            if blob.faults or (x // ACROSS, y // ACROSS) != (tx, ty):
                faults.append(f"square {x} {y} {z} of tile {tx} {ty}: {blob.faults or 'in the wrong tile'}")
                continue
            count["squares"] += 1
            count["nodes"] += blob.counts[1]
            count["points"] += blob.counts[6]
            watched = (x, y) in seen.watch
            ox, oy, oz = x * SIDE + CORNER, y * SIDE + CORNER, z * SIDE
            kept, here = [], set()
            for i in range(blob.counts[1]):
                key, many = (blob.second[i], blob.index[i]), blob.end[i] - blob.begin[i]
                k = keys[key]
                k["points"] += many
                k["nodes"] += 1
                k["types"].add(blob.types[i]), k["first"].add(blob.first[i]), k["last"].add(blob.last[i])
                k["rules"][blob.rule[i]] += 1
                k["sim"][(blob.sim[i] >= 0, blob.first[i] != 0)] += 1
                here.add(key)
                write = key not in background
                if not (write or watched):
                    continue
                at = blob.places(raw, i)
                if watched:
                    seen.baked[((x, y), key)] += many
                    for j in range(many):
                        seen.point(at[3 * j] + ox, at[3 * j + 1] + oy, key, (x, y, z, i, j))
                if write:
                    stored = array("f", at)              # as it is written: a float of 4 bytes, as the game's own unpacker has it
                    kept.append((key, blob.rule[i], blob.sim[i], i, stored))
                    count["written points"] += many
                    count["written nodes"] += 1
                    for j in range(0, 3 * many, 3):
                        reach = max(reach, -stored[j], stored[j] - SIDE, -stored[j + 1], stored[j + 1] - SIDE)
            for key in here:
                keys[key]["squares"] += 1
            if (y, x, z) in rows[y // ACROSS]:
                faults.append(f"square {x} {y} {z}: twice in its tile")
            elif kept:
                rows[y // ACROSS][(y, x, z)] = kept
        if tx == TILES - 1:
            say(f"  row {ty}: {count['squares']:,} squares, {count['points']:,} points so far")
    count["keys"], count["failures"] = len(keys), len(faults)
    count["written keys"] = sum(1 for k in keys if k not in background)
    return {"count": dict(count), "keys": keys, "rows": rows, "hashes": hashes, "faults": faults, "reach": reach}


def judge(got: dict) -> list:
    """What forbids writing: a fault in the files, or the 13 background keys not being what they were measured to be."""
    out = list(got["faults"][:20])
    if got["count"].get("tiles") != TILES * TILES:
        out.append(f"{got['count'].get('tiles', 0)} tiles read, not {TILES * TILES}")
    most = sorted(got["keys"], key=lambda k: -got["keys"][k]["points"])[:len(BACKGROUND)]
    if set(most) != set(BACKGROUND):
        out.append("the 13 keys with the most points are not the 13 background keys of this tool: another build of the game")
    elif any(set(got["keys"][k]["rules"]) != {14} or got["keys"][k]["types"] != {6} for k in BACKGROUND):
        out.append("a background key with another type or rule number than measured")
    for key, k in got["keys"].items():
        if len(k["types"]) != 1 or len(k["last"]) != 1 or len(k["first"] - {0}) > 1 or any(a != b for a, b in k["sim"]):
            out.append("key %08x/%d: its nodes differ in type, last number or first half, or a sim number comes without a first half" % key)
    if got["reach"] >= SIDE - ANY:
        out.append(f"a point {got['reach']:.0f} outside its square: more than a square")
    return out


def about(got: dict, trees: dict) -> dict:
    """The JSON text of the 16 files: the whole map's counts and what the files say of each written key (in the order of the key table)."""
    same = bool(trees) and all(got["keys"].get(k, {}).get("points") == n for k, n in trees.items())
    rows = []
    for key in sorted(k for k in got["keys"] if k not in BACKGROUND):
        k = got["keys"][key]
        rows.append({"key": "%08x/%d" % key, "type": min(k["types"]), "first": max(k["first"]), "last": min(k["last"]), "points": k["points"],
                     "nodes": k["nodes"], "squares": k["squares"], "rules": {str(r): n for r, n in sorted(k["rules"].items())},
                     "with_sim": sum(n for (sim, _), n in k["sim"].items() if sim), "tree_file": same and key in trees})
    return {
        "what": "The baked plant points of the game's own files, all keys but the 13 background keys. tools/make_plants.py wrote it and explains it.",
        "from_files": {**{k.replace(" ", "_"): v for k, v in got["count"].items()},
                       "hashes": {f"TerrainSpawnerHash {a} CacheFormat {b}": n for (a, b), n in got["hashes"].items()},
                       "background": {"%08x/%d" % k: got["keys"][k]["points"] for k in BACKGROUND if k in got["keys"]},
                       "tree_file": {"keys": len(trees), "points": sum(trees.values()), "every_count_as_in_the_tiles": same}},
        "keys": rows}


def known(seen: Seen, places: list, world, which_set: int) -> dict:
    """plants_known.json: the marks of the columns, and what the stored reading showed of each key."""
    marks, by_site, rows = seen.marks(), near_site(places), {}
    for key, m in sorted(seen.keys(marks).items()):
        if key in BACKGROUND:
            continue
        things = sum(m["things"].values())
        kind, most = m["things"].most_common(1)[0] if things else ("", 0)
        rows["%08x/%d" % key] = {
            "group": kind if things >= GROUP_FROM and most >= GROUP_SHARE * things and kind in GROUPS else "",
            "things": dict(sorted(m["things"].items())), "as_baked": m["as_baked"],
            "meshes": {mesh: [n, seen.kinds.get(mesh, ""), seen.recipes.get(mesh, "")] for mesh, n in m["meshes"].most_common()}}
    having = lambda mark: sorted(y * WIDE + x for (x, y), m in marks.items() if m == mark)
    return {
        "what": "What stored readings of the running game showed about data/plants_NN.bin. NOT from the game's plant files. tools/make_plants.py wrote it and explains it.",
        "set": which_set,
        "marks": {"world": world, "column": f"y * {WIDE} + x",
                  "near_site": {"means": f"the square's middle is within {SITE:.0f} of a place of data/poi_places.json. MEASURED: all 117 such "
                                         "squares that were read were planted anew, wholly or partly",
                                "columns": sorted(y * WIDE + x for x, y in by_site if 0 <= x < WIDE and 0 <= y < WIDE)},
                  "replanted": {"means": f"seen: {ENOUGH} or more drawn things and {MOSTLY:.0%} or more of them with no baked point of any key within "
                                         f"{ANY:.0f}: the game planted this square anew, the baked points are not what is drawn", "columns": having(REPLANTED)},
                  "as_baked": {"means": f"seen: {ENOUGH} or more drawn things, every one with a baked point of some key within {ANY:.0f}", "columns": having(AS_BAKED)},
                  "mixed": {"means": "seen: some drawn things are not from the bake", "columns": having(MIXED)},
                  "none": "not seen and no site near. NOT known to be as baked: the bands of replanted squares are known only where the land was read"},
        "seen": {"world": seen.world, "file": "data/foliage_places.json", "things": len(seen.things),
                 "on_a_baked_point": sum(1 for b in seen.best if b and b[0] <= ON_IT),
                 "on_a_background_point": sum(1 for b in seen.best if b and b[0] <= ON_IT and b[1] in BACKGROUND),
                 "no_baked_point_near": sum(1 for b in seen.best if b is None),
                 "note": "The reading keeps only what can be felled, mined or picked up, small things only near where it was taken. things, meshes: of "
                         f"the drawn things whose nearest baked point, of this key, is within {ON_IT:.0f}. group: {GROUP_FROM} or more such things, "
                         f"{GROUP_SHARE:.0%} or more of one kind (OURS). as_baked: [the key's points in squares seen as baked, of them with a drawn thing within {ON_IT:.0f}]"},
        "keys": rows}


def pack(row: int, squares: dict, key_table: bytes, numbers: dict, reach: float) -> tuple:
    """(one of the 16 files without its text, its checksum); finish() adds the text."""
    columns, square_rows, node_rows, points = array("I"), [], [], array("f")
    order, n, nodes = sorted(squares), 0, 0
    for c in range(COLUMNS):
        columns.append(n)
        y, x = row * ACROSS + c // WIDE, c % WIDE
        while n < len(order) and order[n][:2] == (y, x):
            square_rows.append(struct.pack(SQUARE, order[n][2], nodes, len(points) // 3))
            for key, rule, sim, number, at in squares[order[n]]:
                node_rows.append(struct.pack(NODE, numbers[key], len(at) // 3, rule, sim, number))
                points.extend(at)
            nodes += len(squares[order[n]])
            n += 1
    if n != len(order):
        raise ValueError("a square outside its row")
    columns.append(n)
    square_rows.append(struct.pack(SQUARE, 0, nodes, len(points) // 3))
    if sys.byteorder != "little":
        columns.byteswap(), points.byteswap()
    parts = [key_table, columns.tobytes(), b"".join(square_rows), b"".join(node_rows), points.tobytes()]
    where, o = [], struct.calcsize(HEAD)
    for part in parts:
        where.append(o)
        o += len(part)
    head = struct.pack(HEAD, MAGIC, VERSION, row, len(key_table) // struct.calcsize(KEY), n, nodes, len(points) // 3, reach, *where, o, 0)
    data = head + b"".join(parts)
    return data, zlib.crc32(data)


def finish(data: bytes, text: bytes) -> bytes:
    """The file with its text at the end and the text's length in the head."""
    return data[:struct.calcsize(HEAD) - 4] + struct.pack("<I", len(text)) + data[struct.calcsize(HEAD):] + text


def put(files: dict, out: Path, check) -> tuple:
    """All the files {name: bytes} or none: written into a folder beside them, read back there by check(folder), and only when that answers 0
    put in the place of the old ones, which come back when a step of that fails. (what check said, the names that were put in place: a file
    that is already there byte for byte is left alone.)"""
    new, old = out / "plants.new", out / "plants.old"
    for folder in (new, old):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
    done = []
    try:
        for name, data in files.items():
            (new / name).write_bytes(data)
        wrong = check(new)
        changed = [] if wrong else [name for name, data in files.items() if not (out / name).is_file() or (out / name).read_bytes() != data]
        try:
            for name in changed:
                done.append(name)
                if (out / name).exists():
                    os.replace(out / name, old / name)
                os.replace(new / name, out / name)
        except BaseException:
            for name in done:
                if (old / name).exists():
                    os.replace(old / name, out / name)
                elif not (new / name).exists():          # it was put in place, and there was none before it
                    (out / name).unlink()
            raise
    finally:
        shutil.rmtree(new, ignore_errors=True)
        if not old.is_dir() or not any(old.iterdir()) or all((out / name).is_file() for name in done):
            shutil.rmtree(old, ignore_errors=True)       # else an old file could not be brought back: it stays in plants.old
    return wrong, changed


def write(got: dict, trees: dict, seen: Seen, places: list, world, out: Path, say=print) -> tuple:
    """The 17 files from what read_map gave, read back and held against it, number by number, before they take the place of the old ones.
    (the sizes of the 16, how many squares differ, the names of the files that changed)"""
    text = about(got, trees)
    say(f"  the game's tree file: {len(trees)} keys, {sum(trees.values()):,} points, every count as in the tiles: {text['from_files']['tree_file']['every_count_as_in_the_tiles']}")
    numbers = {(int(r["key"][:8], 16), int(r["key"][9:])): n for n, r in enumerate(text["keys"])}
    key_table = b"".join(struct.pack(KEY, key[0], r["first"], key[1], r["type"], r["last"], TREE_FILE * r["tree_file"])
                         for key, r in zip(sorted(numbers), text["keys"]))
    reach = float(math.ceil(got["reach"]) + 1)           # OURS: rounded up, plus 1, so that a point on the very edge is never missed
    packed = [pack(row, got["rows"][row], key_table, numbers, reach) for row in range(TILES)]
    text["sums"] = [checksum for _, checksum in packed]
    words = json.dumps(text, sort_keys=True, separators=(",", ":")).encode()
    files = {OUT % row: finish(data, words) for row, (data, _) in enumerate(packed)}
    saw = known(seen, places, world, zlib.crc32(words))
    many = {name: len(row["columns"]) for name, row in saw["marks"].items() if isinstance(row, dict)}
    say(f"  the marks: {many['near_site']:,} squares near a site; seen in the stored reading: {many['as_baked']:,} as baked, {many['mixed']:,} mixed, "
        f"{many['replanted']:,} planted anew")
    say(f"  the stored reading: {saw['seen']['on_a_baked_point']:,} of {len(seen.things):,} drawn things on a baked point, "
        f"{saw['seen']['no_baked_point_near']:,} with none within {ANY:.0f}; keys with a group: "
        f"{dict(collections.Counter(r['group'] for r in saw['keys'].values() if r['group']))}")
    fixed = [saw["keys"][r["key"]] for r in text["keys"] if r["type"] == 1 and saw["keys"].get(r["key"], {}).get("meshes")]
    often = [r for r in fixed if sum(r["things"].values()) >= GROUP_FROM]
    say(f"  keys of type 1 that show one mesh only: {sum(len(r['meshes']) == 1 for r in often)} of the {len(often)} with {GROUP_FROM} or more drawn things, "
        f"{sum(len(r['meshes']) == 1 for r in fixed)} of the {len(fixed)} with any")
    files[KNOWN] = json.dumps(saw, sort_keys=True, separators=(",", ":")).encode()

    def check(folder: Path) -> int:
        back, differ = Plants(folder), 0
        for row in range(TILES):
            file, squares = back.row(row), got["rows"][row]
            differ += file.squares != len(squares)
            by_column = collections.defaultdict(list)
            for y, x, z in sorted(squares):
                by_column[(y, x)] += [(z, numbers[key], rule, sim, number, tuple(at)) for key, rule, sim, number, at in squares[(y, x, z)]]
            differ += sum(wanted != list(file.column(x, y)) for (y, x), wanted in by_column.items())
        return differ + (back.known() != saw)

    differ, changed = put(files, out, check)
    return [len(files[OUT % row]) for row in range(TILES)], differ, changed


def make(root: Path, out: Path = DATA, other_build: bool = False, data: Path = DATA, say=print) -> int:
    began = time.time()
    seen = Seen(data / "foliage_places.json")
    places, world = sites(data / "poi_places.json")
    say(f"reading the 256 tiles of the game (the stored reading: {len(seen.things):,} drawn things, {len(places)} sites)")
    got = read_map(tiles_of(root), seen, say)
    count, wrong = got["count"], judge(got)
    say(f"the game's files: {count.get('tiles', 0)} tiles, {count.get('squares', 0):,} squares, {count.get('nodes', 0):,} nodes, {count.get('points', 0):,} points, "
        f"{count['keys']} keys, {count['failures']} failures; to write: {count.get('written points', 0):,} points of {count['written keys']} keys "
        f"in {count.get('written nodes', 0):,} nodes")
    other = {k: (count.get(k, 0), v) for k, v in BUILD.items() if count.get(k, 0) != v}
    say("  as measured on build 0.1.25612 by the two research readers: " + ("yes, every count" if not other else f"NO: {other}"))
    if other and not other_build:
        wrong.append("the counts are not those of build 0.1.25612 (say --other-build when this is another build and the checks hold)")
    if wrong:
        say("NOTHING WRITTEN:\n  " + "\n  ".join(wrong))
        return 1
    sizes, differ, changed = write(got, tree_file(root), seen, places, world, out, say)
    if differ:
        say(f"NOTHING WRITTEN: read back, {differ} squares differ from what was read")
        return 1
    say(f"read back: 0 squares differ from what was read; {sum(sizes):,} bytes in the 16 files, the largest {max(sizes):,}; the farthest point lies "
        f"{got['reach']:.1f} outside its own square; {time.time() - began:.0f} s\nin {out}: "
        + (f"{len(changed)} of 17 files changed ({', '.join(changed)})" if changed else "all 17 files were already as they should be, none changed"))
    return 0


# ------------------------------------------------------------------ the reading side ------------------------------------------------------------
class Row:
    """One of the 16 files, as it is."""

    def __init__(self, data: bytes) -> None:
        magic, version, self.row, self.keys, self.squares, self.nodes, self.points, self.reach, *where, long = struct.unpack_from(HEAD, data)
        if magic != MAGIC or version != VERSION:
            raise ValueError("not a plants file of version 2: python tools/make_plants.py makes them")
        self.data = data
        self.at_keys, self.at_columns, self.at_squares, self.at_nodes, self.at_points, self.at_about = where
        self.columns = struct.unpack_from(f"<{COLUMNS + 1}I", data, self.at_columns)
        self.about_bytes = data[self.at_about:self.at_about + long]

    def column(self, x: int, y: int):
        """(square z, key number, rule, sim, node of the blob, [x, y, z, ...] from the square's corner) of every node of column (x, y)."""
        c, data = (y - self.row * ACROSS) * WIDE + x, self.data
        for s in range(self.columns[c], self.columns[c + 1]):
            z, node, point = struct.unpack_from(SQUARE, data, self.at_squares + 12 * s)
            _, last, _ = struct.unpack_from(SQUARE, data, self.at_squares + 12 * s + 12)
            for n in range(node, last):
                key, many, rule, sim, number = struct.unpack_from(NODE, data, self.at_nodes + 10 * n)
                yield z, key, rule, sim, number, struct.unpack_from(f"<{3 * many}f", data, self.at_points + POINT * point)
                point += many


Plant = collections.namedtuple("Plant", "x y z key marks square node point")      # square = (x, y, z); node = which of the game's blob; point = which of the node


class Plants:
    """Asks data/plants_NN.bin and plants_known.json. A file is read when a question first needs it (the largest is under 5 MB). A file that is
    not there is never an empty land: near() and marks() then answer None. A damaged file, or one of another making, raises ValueError."""

    def __init__(self, folder: Path = DATA) -> None:
        self.folder, self._rows, self._first, self._about, self._known, self._marks = Path(folder), {}, None, None, None, None

    def row(self, n: int) -> Row | None:
        """File n; None when it is not there."""
        if n not in self._rows:
            file = self.folder / (OUT % n)
            row = None
            if 0 <= n < TILES and file.is_file():
                try:
                    row, head = Row(file.read_bytes()), struct.calcsize(HEAD)
                    text = json.loads(row.about_bytes) if self._first is None else self._about
                    # the checksum was made while the text's length in the head was 0
                    own = zlib.crc32(row.data[head:row.at_about], zlib.crc32(row.data[:head - 4] + bytes(4)))
                    good = row.row == n and own == text["sums"][n] and row.about_bytes == (self._first or row).about_bytes
                except (ValueError, struct.error):
                    good = False
                if not good:
                    raise ValueError(f"{file} is damaged or of another making than the others: python tools/make_plants.py makes them all")
                if self._first is None:
                    self._first, self._about = row, text
            self._rows[n] = row
        return self._rows[n]

    def first(self) -> Row:
        """Any of the files, for what all of them hold."""
        if self._first is None and not any(self.row(n) for n in range(TILES)):
            raise FileNotFoundError(f"no {OUT % 0} to {OUT % (TILES - 1)} in {self.folder}: python tools/make_plants.py makes them")
        return self._first

    def missing(self) -> list:
        """The names of the 17 files that are not there."""
        return [name for name in [OUT % n for n in range(TILES)] + [KNOWN] if not (self.folder / name).is_file()]

    def about(self) -> dict:
        """The JSON text (the same in all 16 files)."""
        self.first()
        return self._about

    def known(self) -> dict | None:
        """plants_known.json; None when it is not there."""
        if self._known is None and (self.folder / KNOWN).is_file():
            read = json.loads((self.folder / KNOWN).read_bytes())
            if read["set"] != zlib.crc32(self.first().about_bytes):
                raise ValueError(f"{self.folder / KNOWN} belongs to other files than {OUT % 0} and the rest: python tools/make_plants.py makes them all")
            self._known, self._marks = read, bytearray(WIDE * WIDE)
            for mark, name in ((NEAR_SITE, "near_site"), (REPLANTED, "replanted"), (AS_BAKED, "as_baked"), (MIXED, "mixed")):
                for c in read["marks"][name]["columns"]:
                    self._marks[c] |= mark
        return self._known

    def key(self, number: int) -> dict:
        """What is known of the key with this number: from the files, and "group" and "seen" from the stored reading (both None without
        plants_known.json; "" and None for a key of which the reading says nothing)."""
        row, saw = self.about()["keys"][number], self.known()
        met = saw["keys"].get(row["key"]) if saw else None
        return {**row, "group": met["group"] if met else "" if saw else None, "seen": met}

    def _mark(self, i: int, j: int) -> int | None:
        if self._marks is None:                          # known() was asked before, and there is none
            return None
        return self._marks[j * WIDE + i] if 0 <= i < WIDE and 0 <= j < WIDE else 0

    def marks(self, x: float, y: float) -> int | None:
        """The marks of the column of squares that this place of the world lies in (0: none, which is NOT "as baked"); None: no
        plants_known.json."""
        self.known()
        return self._mark(*column(x, y))

    def near(self, x: float, y: float, r: float) -> list | None:
        """Every written point within r units of (x, y), level on the map, as Plant rows. A point is looked for in every square that it
        may belong to: it may lie up to `reach` outside its own. None when a file that this needs is not there."""
        if self._first is None and not any(self.row(n) for n in range(TILES)):
            return None
        out, rr, wide = [], r * r, r + self._first.reach
        ys = range(max(0, int((y - wide - CORNER) // SIDE)), min(WIDE - 1, int((y + wide - CORNER) // SIDE)) + 1)
        if any(self.row(n) is None for n in {j // ACROSS for j in ys}):
            return None
        self.known()
        for j in ys:
            row = self.row(j // ACROSS)
            for i in range(max(0, int((x - wide - CORNER) // SIDE)), min(WIDE - 1, int((x + wide - CORNER) // SIDE)) + 1):
                ox, oy, marks = i * SIDE + CORNER, j * SIDE + CORNER, self._mark(i, j)
                for z, key, _, _, number, at in row.column(i, j):
                    for p in range(0, len(at), 3):
                        px, py = at[p] + ox, at[p + 1] + oy
                        if (px - x) * (px - x) + (py - y) * (py - y) <= rr:
                            out.append(Plant(px, py, at[p + 2] + z * SIDE, key, marks, (i, j, z), number, p // 3))
        return out


# ------------------------------------------------------------------ the files against the stored readings ---------------------------------------
# OURS: three of the 29 read circles of data/foliage_places.json (its areas 0, 5 and 17 on 28 December 2026), far from each other.
CIRCLES = (("north", -282037.5, -89212.2, 75000.0), ("east", -115701.0, -247639.0, 60000.0), ("south", -298938.2, -188480.3, 75000.0))
METRE = 100.0


def _ground():
    """The ground height of data/terrain_map.bin, as the server asks it; None when it is not there."""
    sys.path.insert(0, str(DATA.parent))
    from ds.world import terrain
    land = terrain.land()
    return land.at if land else None


def drawn(data: Path = DATA, ground=None) -> tuple:
    """([(x, y, z, mesh, kind, reading)] of both stored readings, each thing once, reading 0 = foliage_places.json, 1 = only in
    plant_grids.json; how many places of plant_grids.json were left out as no numbers or outside their square; how many as off the ground).

    plant_grids.json is partly BROKEN: rows with a height that belongs to nothing. MEASURED on 28 December 2026 against the ground's own
    height: of the things found only there 21% stand more than 200 units off the ground, of foliage_places.json 0.3%; and the trees and rocks
    among those have a baked point within 1 m only as often as chance gives one. So a row of plant_grids.json that far off the ground is
    left out here. That is too strict for some: at least 281 of the left out rows are real plants on steep ground.
    What stays of it is still the weaker reading: the comparison keeps the two apart."""
    read = json.loads((data / "foliage_places.json").read_text(encoding="utf-8"))
    kinds = {mesh: row.get("kind") or "" for mesh, row in read["meshes"].items()}
    out, cells = [], collections.defaultdict(list)
    for mesh, places in read["places"].items():
        for x, y, z, *_ in places:
            cells[(int(x // 10), int(y // 10))].append((x, y, z))
            out.append((x, y, z, mesh, kinds[mesh], 0))
    broken = off = 0
    for grid in json.loads((data / "plant_grids.json").read_text(encoding="utf-8"))["grids"]:
        ox, oy, oz = grid["key"][0] * SIDE + CORNER, grid["key"][1] * SIDE + CORNER, grid["key"][2] * SIDE
        for x, y, z in grid["at"]:
            # as the research found: a row of that reading is broken when it is not a number, lies on the bare corner value of its square
            # in any axis, or more than 800 outside its square in any axis (the written points: at most 773; a broken height reads like
            # 1e30). "Inside its own square" is NOT asked.
            if (not all(map(math.isfinite, (x, y, z))) or x == ox or y == oy or z == oz
                    or not all(-800.0 <= v <= SIDE + 800.0 for v in (x - ox, y - oy, z - oz))):
                broken += 1
            elif not any(abs(q[0] - x) < 0.5 and abs(q[1] - y) < 0.5 and abs(q[2] - z) < 0.5
                         for a in (-1, 0, 1) for b in (-1, 0, 1) for q in cells.get((int(x // 10) + a, int(y // 10) + b), ())):
                height = ground(x, y) if ground else None
                if height is not None and abs(z - height) > OFF_GROUND:
                    off += 1
                    continue
                cells[(int(x // 10), int(y // 10))].append((x, y, z))
                out.append((x, y, z, grid["mesh"], kinds.get(grid["mesh"], ""), 1))
    return out, broken, off


def _lookup(rows, cell: float = METRE) -> dict:
    out = collections.defaultdict(list)
    for row in rows:
        out[(int(row[0] // cell), int(row[1] // cell))].append(row)
    return out


def _within(lookup: dict, x: float, y: float, r: float, cell: float = METRE) -> bool:
    i, j = int(x // cell), int(y // cell)
    return any((q[0] - x) ** 2 + (q[1] - y) ** 2 <= r * r for a in (-1, 0, 1) for b in (-1, 0, 1) for q in lookup.get((i + a, j + b), ()))


def word(marks: int | None) -> str:
    return "no marks here" if marks is None else "planted anew" if marks & REPLANTED else "mixed" if marks & MIXED else "near a site" if marks & NEAR_SITE else "as baked" if marks & AS_BAKED else "not judged"


READINGS = ("foliage_places", "plant_grids only")
BY_OTHERS = "said by others"


def compare(folder: Path = DATA, data: Path = DATA, say=print) -> list:
    """The three read circles: of the trees and rocks that were really drawn, how many the files have within 1 m; of the files' points, how
    many have nothing drawn within 1 m. Returns the rows it printed, as numbers.

    WHICH ROWS PROVE SOMETHING. The marks "as baked", "mixed" and "planted anew" were made from foliage_places.json by asking whether its
    things have a baked point near them: to count the same things again by those marks gives all of them, or few, BY DEFINITION. The row "all"
    is chosen by no mark. The row "said by others" is the fair question about squares that look as baked: each thing is judged by the OTHER
    things of its square (5 or more, every one with a point of the files within 25), then asked itself. The things only plant_grids.json has did
    not make the marks either, but that reading is partly broken, see drawn(). The points of the tree file's keys are fair too: they are a
    choice from the files, and the marks never asked whether a POINT has a thing."""
    plants = Plants(folder)
    if plants.missing():
        raise SystemExit(f"not here: {', '.join(plants.missing())}: python tools/make_plants.py makes them")
    ground = _ground()
    things, broken, off = drawn(data, ground)
    rows = [plants.key(n) for n in range(len(plants.about()["keys"]))]
    groups, in_tree_file = [row["group"] for row in rows], [row["tree_file"] for row in rows]
    everything = _lookup(things)
    say(f"both stored readings: {len(things):,} drawn things, each once, {sum(t[5] for t in things):,} of them only in plant_grids.json (left out of that one: "
        f"{broken:,} places that are no numbers or outside their square, " + (f"{off:,} more than {OFF_GROUND:.0f} off the ground)" if ground else "and WITHOUT data/terrain_map.bin none for its height)"))
    out = []
    for name, cx, cy, radius in CIRCLES:
        around = plants.near(cx, cy, radius + 2.0 * SIDE)       # wider than the circle: a thing at its edge may have its point outside
        points, baked = [p for p in around if math.hypot(p.x - cx, p.y - cy) <= radius], _lookup(around)
        say(f"\nread circle {name}: middle ({cx:.0f}, {cy:.0f}), {radius / 100:.0f} m; the files hold {len(points):,} points here")
        say("  DRAWN trees and rocks, by reading and by the mark of their square:         drawn   in the files within 1 m   within 2 units   by chance within 1 m")
        near, many, strange = [t for t in things if math.hypot(t[0] - cx, t[1] - cy) <= radius + 1.5 * SIDE], collections.Counter(), collections.Counter()
        for x, y, *_, reading in near:
            if reading == 0:
                many[column(x, y)] += 1
                strange[column(x, y)] += not _within(baked, x, y, ANY)
        table = collections.defaultdict(lambda: [0, 0, 0, 0])
        for x, y, _, _, kind, reading in near:
            if kind in ("tree", "rock") and math.hypot(x - cx, y - cy) <= radius:
                names, col = [word(plants.marks(x, y)), "all"], column(x, y)
                if reading == 0 and many[col] > ENOUGH and strange[col] == (not _within(baked, x, y, ANY)):
                    names.append(BY_OTHERS)
                for mark in names:
                    row = table[(READINGS[reading], kind, mark)]
                    row[0] += 1
                    row[1] += _within(baked, x, y, METRE)
                    row[2] += _within(baked, x, y, ON_IT)
                    row[3] += _within(baked, x + 1000.0, y + 700.0, METRE)         # as the research: the same things moved aside
        for (reading, kind, mark), (n, metre, on, chance) in sorted(table.items()):
            note = "   (by definition)" if reading == READINGS[0] and mark == "as baked" else "   (chosen for few)" if reading == READINGS[0] and mark == "planted anew" else ""
            say(f"    {reading:16s} {kind:5s} {mark:14s} {n:7,}   {metre:7,} ({metre / n:6.1%})   {on:7,} ({on / n:6.1%})   {chance:6,} ({chance / n:6.1%}){note}")
            out.append((name, "drawn", reading, kind, mark, n, metre, on, chance))
        say("  POINTS of the files, by the group of their key and the mark of their square:   points   nothing drawn within 1 m")
        table = collections.defaultdict(lambda: [0, 0])
        for p in points:
            for row in (table[(groups[p.key] or "not known", word(p.marks))], table[(groups[p.key] or "not known", "all")]):
                row[0] += 1
                row[1] += not _within(everything, p.x, p.y, METRE)
        for (group, mark), (n, bare) in sorted(table.items()):
            say(f"    {group:9s} {mark:13s} {n:8,}   {bare:8,} ({bare / n:6.1%})")
            out.append((name, "points", group, mark, n, bare))
        say("  POINTS of the keys of the game's own tree file (a choice of keys from the files alone, not from a reading):   points   nothing drawn within 1 m")
        table = collections.defaultdict(lambda: [0, 0])
        for p in points:
            if in_tree_file[p.key]:
                for row in (table[word(p.marks)], table["all"]):
                    row[0] += 1
                    row[1] += not _within(everything, p.x, p.y, METRE)
        for mark, (n, bare) in sorted(table.items()):
            say(f"    {'tree file':9s} {mark:13s} {n:8,}   {bare:8,} ({bare / n:6.1%})")
            out.append((name, "tree file", "", mark, n, bare))
    return out


def main(argv: list) -> int:
    if "-h" in argv or "--help" in argv:
        raise SystemExit(__doc__)
    if "--compare" in argv:
        compare()
        return 0
    if "--near" in argv:
        x, y, r = map(float, argv[argv.index("--near") + 1:argv.index("--near") + 4])
        plants = Plants()
        found = plants.near(x, y, r)
        if found is None:
            raise SystemExit(f"not here: {', '.join(plants.missing())}: python tools/make_plants.py makes them")
        print(f"{len(found)} points within {r:.0f} of ({x:.0f}, {y:.0f}); the square's marks: {plants.marks(x, y)} ({word(plants.marks(x, y))})")
        for p in sorted(found, key=lambda p: math.hypot(p.x - x, p.y - y))[:40]:
            k = plants.key(p.key)
            print(f"  {math.hypot(p.x - x, p.y - y):7.1f} away: ({p.x:.1f}, {p.y:.1f}, {p.z:.1f}) key {k['key']} type {k['type']} group {k['group'] or '-'} "
                  f"square {p.square} node {p.node} point {p.point} marks {p.marks}; seen on it: {[m for m, _ in sorted((k.get('seen') or {}).get('meshes', {}).items(), key=lambda row: -row[1][0])[:3]]}")
        return 0
    rest = [a for a in argv if not a.startswith("--")]
    return make(Path(rest[0]) if rest else DATA.parents[1], other_build="--other-build" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
