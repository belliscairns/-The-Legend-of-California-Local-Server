"""Writes data/water_map.bin and data/lake_levels.json: where the game's own files put water, and how high the lakes stand.

    python tools/make_water.py [the folder with emulator_out/]              reads the game's files, checks, writes the two files
    python tools/make_water.py [the folder] --check                        writes nothing: are the two files what it would write today?
    python tools/make_water.py --sessions LOGS                             writes nothing: the two files against the lines of old sessions

It reads the game's files only (through emulator_out/recovered/tools/utoc_read.py), never a running game. Nothing in the server reads
the two files yet. A file that cannot be read as it is stops the tool: no key is looked for.

READ, Alta/Content/Alta/Levels/World/LevelData/WTR_AltaCalifornia.uasset (class AVWaterData; the members in the order of the class dump):
  StaticWaterDistanceFieldTextureData   a TextureData of 2048 x 2048, format R8G8B8A8: 4 bytes a cell. THIS is copied, byte for byte
  OceanOptimizedScanlines, ContinentInteriorOptimizedScanlines   two small pictures of row ranges: not copied (they say less)
  MinimumWaterDistance -10000, MaximumWaterDistance 50000, MaximumWaterDepth 4090, DepthForStillShore 512 (what this one is for: not known)
READ, Alta/Content/Alta/Levels/World/AltaCalifornia.umap: the land begins at x = y = -816000 (the root of VoxelActor_1) and is 1638400
  wide (the size of OceanologyManager_0), so a cell is 800; the sea (OceanologyInfiniteOcean_0) stands at height 0; seven lakes
  OceanologyLake_0 to _6 and one BP_AltaLake_C_0, each with its place, its height and the name its makers gave it.
READ, the stamp levels: ten more lakes BP_AltaLake_C lie in five of them (<stamp>_Overworld_Server_Level.umap). Where a stamp lies is
  the root of its AltaLevelInstance in AltaCalifornia.umap or LevelData/SL_AltaCalifornia_Zone_Stamps.umap; none is turned or scaled.
MEASURED on this build (the numbers are printed and written into lake_levels.json at every run):
  bytes 1, 2, 3   each is a distance to its own shore line: units = byte / 255 * 60000 - 10000, below 0 (byte under 42.5) is in the water
  byte 1          the sea: it agrees with "the ground is below 0" in 99.95% of 4,190,209 cells
  byte 2          lakes: 20 groups of cells; 18 of them hold one lake of the level files each
  byte 4          the depth of the water: byte = depth * 255 / 4090 rounded DOWN, so the depth is (byte + 0.5) / 255 * 4090, give or take 8
  a cell          its values fit the ground at its MIDDLE (4 to 6 m from its corner, tried on the game's 1 m ground under the sea and
                  under two lakes), not at its corner as the heights of terrain_map.bin
  a lake's level  the middle value of ground + depth over its cells is within 3.6 of the height of its actor for all 18 lakes: so the
                  actor's height is the level the picture's depths were taken from. THE CHECK of this tool: every lake within LIMIT,
                  or nothing is written. (That a body in the running game floats at that height: not seen, nobody has been in a lake.)
GUESS: byte 3 marks rivers. For it: every one of its 27,055 cells lies in the strip Water_Fresh_River of the game's habitat picture
  (data/habitat_map.bin), and that strip ends 2941 from byte 3's lines exactly as the strip Water_Fresh_Lake ends 2941 from byte 2's
  lakes; 168 of its cells are sea too and 135 lake too; 103 of the 142 river actors in the stored reading of 26 December
  (data/read_places.json) stand inside it; the order sea, lake, river is that of the game's list ENebulaWaterType. Against calling it
  sure: nobody has stood at one, and the picture gives a river no depth and no height (of its 26,752 cells outside the sea and the
  lakes 1 has a depth). So the file's own text calls it unsure.
OURS: the format of the two files, LIMIT's use for all 18 lakes, the other limits below, and which group of cells is which lake (the
  one whose box the lake's actor lies in: exactly one for every lake).

water_map.bin: HEADER (magic ALTW, version, width, height, bytes a cell; x0, y0, cell; nearest, farthest, deepest; length of the text),
  the text (the file's own description), then the cells row after row (row = y, column = x), 4 bytes each, as in the game.
lake_levels.json: the sea, the lakes (level, place, cells as [row, first column, last column]), the lake groups without an actor, the
  numbers of the checks."""
from __future__ import annotations

import array
import json
import math
import re
import struct
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
MAP, LEVELS = DATA / "water_map.bin", DATA / "lake_levels.json"
WORLD = "Alta/Content/Alta/Levels/World/"
HEADER, MAGIC, VERSION = "<4s4H6fI", b"ALTW", 1
SHORE = 42.5                                             # MEASURED: the byte at which a distance is 0: 10000 / 60000 * 255
LIMIT = 10.0                                             # the plan's number: every lake's level by the picture this near the level file's
SEA_AGREES, DEPTH_FITS = 99.9, 16.0                      # OURS: percent of cells; units, one step of the depth byte (MEASURED 99.95 and 6.6)
LAKES = ("OceanologyLake_", "BP_AltaLake_C_")
TEXT = """The game's water picture (WTR_AltaCalifornia, StaticWaterDistanceFieldTextureData), copied byte for byte by tools/make_water.py.
{width} x {height} cells of 4 bytes, row after row (row = y, column = x). Cell (i, j) covers x from x0 + i * cell to x0 + (i + 1) * cell,
and y the same way; its values fit the ground at its middle (MEASURED).
byte 1  sea: the distance to the sea's shore line, units = byte / 255 * {span:g} - {shore:g}. Below 0 (byte under 42.5) is in the sea.
byte 2  lakes: the same kind of distance to the nearest lake's shore line. data/lake_levels.json says which lake, and how high it stands.
byte 3  river mark, unsure: the same kind of distance to thin lines that look like rivers. Not seen in a running game. No depth, no height.
byte 4  depth of the water over the ground, sea and lakes only: units = (byte + 0.5) / 255 * {deep:g} (the game rounds down). 0 = none.
The sea stands at height {sea:g}."""


class Stop(Exception):
    """Something in the game's files is not as this tool read it: nothing is written."""


def middle(values) -> float:
    """The middle value (OURS: of an even number the upper one)."""
    values = sorted(values)
    return values[len(values) // 2]


# --- the game's files ---------------------------------------------------------------------------------------------------------------
class Game:
    """The game's container, read only."""

    def __init__(self, root: Path) -> None:
        tools = root / "emulator_out" / "recovered" / "tools"
        if not (tools / "utoc_read.py").is_file():
            raise Stop(f"no container reader in {tools}: say the folder that holds emulator_out/")
        sys.path.insert(0, str(tools))
        import utoc_read
        try:
            self.reader, self.files = utoc_read, utoc_read.Container()   # an encrypted container ends here, by the reader's own word
        except OSError as wrong:
            raise Stop(f"the game's files are not under {root} ({type(wrong).__name__}): say the folder that holds the game and emulator_out/")

    def has(self, path: str) -> bool:
        return path in self.files.files

    def package(self, path: str):
        if not self.has(path):
            raise Stop(f"the game has no file {path}")
        data = self.files.read(self.files.files[path])
        return data, self.reader.Package(data)

    def members(self, data: bytes, export: dict) -> tuple:
        """(which members are written, which of them are zero, where their bytes begin)"""
        return self.reader._fragments(data, export["at"])


def picture(game: Game) -> tuple:
    """(the numbers of the water asset, the cells of its big picture)"""
    path = WORLD + "LevelData/WTR_AltaCalifornia.uasset"
    data, package = game.package(path)
    asset = next((e for e in package.exports if e["outer"] >= len(package.exports)), None)
    if asset is None:
        raise Stop(f"{path}: no asset in it")
    names = ("StaticWaterDistanceFieldTextureData", "OceanOptimizedScanlines", "ContinentInteriorOptimizedScanlines",
             "StaticWaterSDFBlendShapeHash", "WaterWorldZ", "DepthForStillShore", "MaximumWaterDistance", "MinimumWaterDistance",
             "MaximumWaterDepth")                         # READ: AltaGame_classes.hpp, class UAVWaterData, in this order
    written, zero, o = game.members(data, asset)
    if not written or written[-1] >= len(names):
        raise Stop(f"{path}: the water asset has other members than this tool knows: {written}")
    numbers = {}
    for n, is_zero in zip(written, zero):
        form = "<f" if n > 3 else "<I" if n == 3 else "<i"
        numbers[names[n]] = 0 if is_zero else struct.unpack_from(form, data, o)[0]
        o += 0 if is_zero else 4
    if o + 4 != asset["at"] + asset["size"] or not 0 < numbers.get(names[0], 0) <= len(package.exports):
        raise Stop(f"{path}: the water asset does not end where its members end")
    missing = [name for n, name in enumerate(names) if n not in written]      # MEASURED: WaterWorldZ: the class's own value holds, not known
    texture = package.exports[numbers.pop(names[0]) - 1]
    del numbers[names[1]], numbers[names[2]]              # which export the two small pictures are: of no use outside the file
    written, zero, o = game.members(data, texture)
    if written != list(range(11)) or any(zero):          # READ: class UTextureData: Width, Height, Depth, Slices, Mips, Dimensions, Format,
        raise Stop(f"{path}: the picture has other members than this tool knows: {written}")     # Data, MipOffset, SlicePitch, DataHash
    width, height, depth, slices, mips, dimensions, form, count = struct.unpack_from("<5i2Bi", data, o)
    cells = data[o + 26:o + 26 + count]
    if (depth, slices, mips, dimensions, form) != (1, 1, 1, 2, 2) or count != width * height * 4 or len(cells) != count:
        raise Stop(f"{path}: not one flat picture of 4 bytes a cell: {width} x {height}, {count} bytes, format {form}")
    o += 26 + count
    if struct.unpack_from("<iIiI", data, o) != (1, 0, 1, count) or o + 24 != texture["at"] + texture["size"]:
        raise Stop(f"{path}: the picture does not end where its bytes end")
    numbers["DataHash"] = struct.unpack_from("<I", data, o + 16)[0]
    return numbers, missing, width, height, cells


def heights(game: Game) -> tuple:
    """(lowest, one step, the 16-bit heights) of the game's 8 m height picture: for the checks only."""
    path = WORLD + "AHM_AltaCalifornia.uasset"
    data, _ = game.package(path)
    at = data.find(b"MHVA")
    width, height, _, _, low, high = struct.unpack_from("<2i4f", data, at - 40)
    end = at + 12 + width * height * 2                   # MEASURED by the research and again here: 8 bytes lie between the tag and the
    if at < 40 or data[end:end + 4] != b"MHVA":          # picture, and every value equals every 8th of the 1 m ground read this way
        raise Stop(f"{path}: the height picture is not where it was")
    return width, height, low, (high - low) / 65535.0, array.array("H", data[at + 12:end])


def _places(game: Game, data: bytes, package, owners: tuple, root: str, known: tuple) -> list:
    """[(the owner's export, {member: three numbers})] of the root parts of the actors whose names begin with `owners`."""
    out = []
    for e in package.exports:
        owner = package.exports[e["outer"]] if e["outer"] < len(package.exports) else None
        if e["name"] != root or owner is None or not owner["name"].startswith(owners):
            continue
        written, zero, o = game.members(data, e)
        if any(zero) or not set(written) <= set(known) or o + 24 * len(written) + 8 != e["at"] + e["size"]:
            raise Stop(f"{owner['name']}: its root part has other members than a place, a turn and a size: {written}")
        out.append((owner, {n: struct.unpack_from("<3d", data, o + 24 * k) for k, n in enumerate(written)}))
    return out


def _label(data: bytes, export: dict) -> str:
    """The name its makers gave an actor: the last text in its bytes that has its own length before it. "" when there is none."""
    found = ""
    for hit in re.finditer(rb"([\x04-\x40])\x00\x00\x00([A-Za-z0-9_]{3,63})\x00", data[export["at"]:export["at"] + export["size"]]):
        if hit[1][0] == len(hit[2]) + 1:
            found = hit[2].decode()
    return found


def _lakes(game: Game, path: str, where: str, at: tuple) -> list:
    """The lakes of one level file, the level lying at `at` in the world."""
    data, package = game.package(path)
    out = []
    for owner, parts in _places(game, data, package, LAKES, "DefaultSceneRoot", (5, 6, 7)):      # READ: USceneComponent's members 5, 6, 7 are
        if 5 not in parts or any(abs(v) > 1e-6 for v in parts.get(6, ())):                       # RelativeLocation, -Rotation, -Scale3D
            raise Stop(f"{where}/{owner['name']}: a lake without a place, or a turned one: {parts}")
        x, y, z = (a + b for a, b in zip(at, parts[5]))
        out.append({"id": f"{where}/{owner['name']}", "label": _label(data, owner), "level": round(z, 4), "at": [round(x, 2), round(y, 2)],
                    "scale": [round(v, 4) for v in parts.get(7, (1.0, 1.0, 1.0))]})
    return out


def _stamps(game: Game, path: str) -> list:
    """[(the stamp's name, the folder of its files, where it lies)] of the level instances in one level file."""
    data, package = game.package(path)
    roots = {id(owner): parts for owner, parts in _places(game, data, package, ("AltaLevelInstance_",), "Root", (116,))}
    out = []
    for e in package.exports:
        if not e["name"].startswith("AltaLevelInstance_"):
            continue
        raw, found = data[e["at"]:e["at"] + e["size"]], set()
        for k in range(len(raw) - 3):                    # the stamp's manifest is one of the instance's references to another file
            v, = struct.unpack_from("<i", raw, k)
            name = package.object_ref(v) if -len(package.imports) <= v < 0 else None
            if name and name.endswith("_RootManifest"):
                found.add(name)
        if len(found) != 1 or id(e) not in roots:
            raise Stop(f"{path}: {e['name']} names {len(found)} stamps, or has no root")
        folder, stamp = found.pop().replace("/Game/", "Alta/Content/", 1).rsplit("/", 1)
        out.append((stamp[:-len("_RootManifest")], folder, roots[id(e)].get(116, (0.0, 0.0, 0.0))))
    return out


def actors(game: Game) -> dict:
    """What the level files say: the corner and size of the land, the sea's height, every lake."""
    path = WORLD + "AltaCalifornia.umap"
    data, package = game.package(path)
    corner = [parts for _, parts in _places(game, data, package, ("VoxelActor_",), "Root", (116,))]
    size = [parts for _, parts in _places(game, data, package, ("OceanologyManager_",), "DefaultSceneRoot", (5, 7))]
    sea = [parts for _, parts in _places(game, data, package, ("OceanologyInfiniteOcean_",), "DefaultSceneRoot", (5,))]
    if [len(found) for found in (corner, size, sea)] != [1, 1, 1] or 116 not in corner[0] or 7 not in size[0] or 5 not in sea[0]:
        raise Stop(f"{path}: not one land, one water manager and one sea in it")
    lakes, stamps = _lakes(game, path, "AltaCalifornia", (0.0, 0.0, 0.0)), []
    for level in (path, WORLD + "LevelData/SL_AltaCalifornia_Zone_Stamps.umap"):
        for stamp, folder, at in _stamps(game, level):
            file = f"{folder}/{stamp}_Overworld_Server_Level.umap"
            stamps.append(stamp)
            if game.has(file):                           # MEASURED: 21 of the 29 stamps have such a level, 5 of them hold lakes
                lakes += _lakes(game, file, stamp, at)
    return {"corner": corner[0][116][:2], "size": size[0][7][:2], "sea": sea[0][5][2], "lakes": lakes, "stamps": len(stamps)}


# --- the picture ---------------------------------------------------------------------------------------------------------------------
class Water:
    """The water picture, from the file or fresh from the game."""

    def __init__(self, width, height, x0, y0, cell, near, far, deep, cells, text="") -> None:
        self.width, self.height, self.x0, self.y0, self.cell = width, height, x0, y0, cell
        self.near, self.far, self.deep, self.cells, self.text = near, far, deep, cells, text
        if len(cells) != width * height * 4:
            raise ValueError("this is not a water map")

    @classmethod
    def load(cls, path=MAP) -> "Water":
        blob = Path(path).read_bytes()
        magic, version, width, height, each, x0, y0, cell, near, far, deep, length = struct.unpack_from(HEADER, blob)
        if magic != MAGIC or version != VERSION or each != 4:
            raise ValueError("this is not a water map")
        o = struct.calcsize(HEADER)
        return cls(width, height, x0, y0, cell, near, far, deep, blob[o + length:], blob[o:o + length].decode("utf-8"))

    def blob(self) -> bytes:
        text = self.text.encode("utf-8")
        return struct.pack(HEADER, MAGIC, VERSION, self.width, self.height, 4, self.x0, self.y0, self.cell, self.near, self.far, self.deep,
                           len(text)) + text + self.cells

    def distance(self, byte: int) -> float:
        """Units to a shore line; below 0: in the water."""
        return byte / 255.0 * (self.far - self.near) + self.near

    def depth(self, byte: int) -> float:
        return (byte + 0.5) / 255.0 * self.deep if byte else 0.0

    def number(self, x: float, y: float) -> int | None:
        """Which cell holds a place; None outside the map."""
        if not (math.isfinite(x) and math.isfinite(y)):
            return None
        i, j = math.floor((x - self.x0) / self.cell), math.floor((y - self.y0) / self.cell)
        return j * self.width + i if 0 <= i < self.width and 0 <= j < self.height else None

    def at(self, x: float, y: float) -> tuple | None:
        """(to the sea, to a lake, to a river mark, depth) there, in units; None outside the map."""
        k = self.number(x, y)
        if k is None:
            return None
        sea, lake, river, deep = self.cells[4 * k:4 * k + 4]
        return self.distance(sea), self.distance(lake), self.distance(river), self.depth(deep)

    def groups(self, byte: int) -> list:
        """The cells in the water of one byte (0 sea, 1 lakes, 2 river marks), as groups that touch (also by a corner); the largest first."""
        wet = bytes(v < SHORE for v in self.cells[byte::4])
        seen, out, w, n = bytearray(len(wet)), [], self.width, len(wet)
        k = wet.find(1)
        while k >= 0:
            if not seen[k]:
                seen[k], todo, group = 1, [k], []
                while todo:
                    c = todo.pop()
                    group.append(c)
                    for d in (-w - 1, -w, -w + 1, -1, 1, w - 1, w, w + 1):
                        q = c + d
                        if 0 <= q < n and wet[q] and not seen[q] and abs(q % w - c % w) <= 1:
                            seen[q] = 1
                            todo.append(q)
                out.append(sorted(group))
            k = wet.find(1, k + 1)
        return sorted(out, key=lambda g: (-len(g), g[0]))


class Ground:
    """The 8 m height picture, for the checks: the ground at the middle of a water cell is the mean of the cell's four corners."""

    def __init__(self, width, height, low, step, cells) -> None:
        self.width, self.height, self.low, self.step, self.cells = width, height, low, step, cells

    def middle(self, k: int) -> float:
        c, w = self.cells, self.width
        right, below = (1 if k % w < w - 1 else 0), (w if k // w < self.height - 1 else 0)
        return self.low + self.step * (c[k] + c[k + right] + c[k + below] + c[k + below + right]) / 4.0

    def corner(self, k: int) -> float:
        return self.low + self.step * self.cells[k]


def _runs(group: list, width: int) -> list:
    """[row, first column, last column] of a group of cells."""
    out = []
    for k in group:
        j, i = divmod(k, width)
        if out and out[-1][0] == j and out[-1][2] == i - 1:
            out[-1][2] = i
        else:
            out.append([j, i, i])
    return out


def _box(water: Water, group: list) -> list:
    columns, rows = [k % water.width for k in group], [k // water.width for k in group]
    return [water.x0 + min(columns) * water.cell, water.y0 + min(rows) * water.cell,
            water.x0 + (max(columns) + 1) * water.cell, water.y0 + (max(rows) + 1) * water.cell]


def sea_checks(water: Water, ground: Ground, sea: float) -> dict:
    """How well bytes 1 and 4 fit the ground: over every cell."""
    w, cells, same, wet, off, slope = water.width, water.cells, 0, 0, [], []
    limit = 4.0 * (sea - ground.low) / ground.step       # the sum of four corners below which the middle is under the sea
    for j in range(water.height - 1):
        row, below = ground.cells[j * w:(j + 1) * w], ground.cells[(j + 1) * w:(j + 2) * w]
        sums = [a + b + c + d for a, b, c, d in zip(row, row[1:], below, below[1:])]
        marks, depths = cells[4 * j * w:4 * (j + 1) * w:4], cells[4 * j * w + 3:4 * (j + 1) * w:4]
        same += sum((m < SHORE) == (s < limit) for m, s in zip(marks, sums))
        for m, d, s in zip(marks, depths, sums):
            if m < SHORE and d:
                wet += 1
                if wet % 7 == 0:                         # OURS: every 7th sea cell with a depth is enough for a middle value
                    miss = abs(sea - (ground.low + ground.step * s / 4.0) - water.depth(d))
                    off.append(miss)
                    if d < 124:                          # MEASURED: 126 and 127 are the flat floor of the open sea
                        slope.append(miss)
    count = (water.height - 1) * (w - 1)
    return {"cells": count, "sea_mark_agrees_with_ground_below_sea": round(100.0 * same / count, 3), "sea_cells_with_depth": wet,
            "depth_off_middle": round(middle(off), 1), "depth_off_middle_sloping_floor": round(middle(slope), 1)}


def lake_table(water: Water, ground: Ground, lakes: list) -> tuple:
    """(the lakes with their cells and their level by the picture, the groups without a lake)"""
    groups = water.groups(1)
    boxes, taken, rest = [_box(water, g) for g in groups], {}, []
    for lake in lakes:
        x, y = lake["at"]
        inside = [n for n, b in enumerate(boxes) if b[0] <= x <= b[2] and b[1] <= y <= b[3]]
        if len(inside) != 1 or inside[0] in taken:
            raise Stop(f"{lake['id']}: its place lies in the boxes of {len(inside)} groups of lake cells, or two lakes share one")
        taken[inside[0]] = lake
    for n, group in enumerate(groups):
        deep = [k for k in group if water.cells[4 * k + 3]]
        row = {"cells": len(group), "cells_with_depth": len(deep), "box": boxes[n], "by_picture": None}
        if deep:
            row["by_picture"] = round(middle(ground.middle(k) + water.depth(water.cells[4 * k + 3]) for k in deep), 1)
        if n in taken:
            lake = taken[n]
            if row["by_picture"] is None:
                raise Stop(f"{lake['id']}: no cell of its group has a depth")
            plain = middle(ground.corner(k) + water.cells[4 * k + 3] / 255.0 * water.deep for k in deep)      # as the research took it
            lake.update(row, off=round(row["by_picture"] - lake["level"], 1), off_plain=round(plain - lake["level"], 1), runs=_runs(group, water.width))
        else:
            rest.append(dict(row, level=None, runs=_runs(group, water.width), inside_the_box_of=[],
                             note="no lake of the level files lies in its box: only the picture's own level is known, and it is less sure"))
    for row in rest:                                     # a fact, not a finding: such a group may be an arm of that lake, or a lake of its own
        a = row["box"]
        row["inside_the_box_of"] = [lake["id"] for lake in lakes
                                    if lake["box"][0] <= a[0] and lake["box"][1] <= a[1] and a[2] <= lake["box"][2] and a[3] <= lake["box"][3]]
    return lakes, rest


def make(root: Path) -> tuple:
    """(the bytes of water_map.bin, the text of lake_levels.json, what to print)"""
    game = Game(root)
    numbers, missing, width, height, cells = picture(game)
    said = actors(game)
    cell = said["size"][0] / width
    if said["size"][0] != said["size"][1] or width != height or cell != 800.0:
        raise Stop(f"the land is {said['size']} wide for {width} x {height} cells: not the 8 m cells this tool was made for")
    near, far, deep = numbers["MinimumWaterDistance"], numbers["MaximumWaterDistance"], numbers["MaximumWaterDepth"]
    if abs(-near / (far - near) * 255.0 - SHORE) > 1e-6:
        raise Stop(f"the shore is no longer at byte {SHORE}: distances from {near} to {far}")
    x0, y0 = said["corner"]
    text = TEXT.format(width=width, height=height, span=far - near, shore=-near, deep=deep, sea=said["sea"])
    water = Water(width, height, x0, y0, cell, near, far, deep, cells, text)
    ground = Ground(*heights(game))
    if (ground.width, ground.height) != (width, height):
        raise Stop("the height picture and the water picture are not of one size")
    sea = sea_checks(water, ground, said["sea"])
    if sea["sea_mark_agrees_with_ground_below_sea"] < SEA_AGREES or sea["depth_off_middle"] > DEPTH_FITS:
        raise Stop(f"bytes 1 and 4 do not fit the ground as they did: {sea}")
    lakes, rest = lake_table(water, ground, said["lakes"])
    worst = max(lakes, key=lambda lake: abs(lake["off"]))
    seven = [lake for lake in lakes if lake["id"].startswith("AltaCalifornia/OceanologyLake_")]
    if len(seven) != 7 or abs(worst["off"]) > LIMIT:
        raise Stop(f"{len(seven)} of the seven big lakes found, and {worst['id']} is {worst['off']} from its level by the picture: more than {LIMIT}")
    rivers = water.groups(2)
    alone = [k for g in rivers for k in g if cells[4 * k] >= SHORE and cells[4 * k + 1] >= SHORE]
    checks = dict(sea, lakes=len(lakes), lakes_within=LIMIT, lake_worst_off=worst["off"], lake_groups=len(lakes) + len(rest),
                  lake_cells=sum(lake["cells"] for lake in lakes) + sum(r["cells"] for r in rest), stamps=said["stamps"],
                  river_mark_cells=sum(map(len, rivers)), river_mark_groups=len(rivers),
                  river_mark_cells_outside_sea_and_lakes=len(alone), river_mark_cells_there_with_depth=sum(1 for k in alone if cells[4 * k + 3]))
    levels = {
        "about": ["Where the game's own files put water. Written by tools/make_water.py from the game's files; no running game was read.",
                  "Heights and places in units of the world (100 = 1 m). 'runs' are the cells of a lake in water_map.bin: [row, first column, last column].",
                  "level: READ from the lake's actor in its level file. by_picture: MEASURED, the middle value of ground + depth over the lake's cells.",
                  "The river mark (byte 3 of the map) is unsure: see 'map'. Nothing here says how high a river's water stands."],
        "map": {"file": MAP.name, "width": width, "height": height, "x0": x0, "y0": y0, "cell": cell, "nearest": near, "farthest": far,
                "deepest": deep, "shore_at_byte": SHORE, "text": text.split("\n")},
        "numbers": numbers, "not_in_the_asset": missing,
        "sea": {"level": said["sea"], "read": "the height of OceanologyInfiniteOcean_0 in AltaCalifornia.umap"},
        "lakes": lakes, "other_lakes": rest, "checks": checks}
    lines = [f"the picture: {width} x {height} cells of 4 bytes; a cell is {cell:g}; the corner at {x0:g}, {y0:g}; the sea at {said['sea']:g}",
             f"the sea: byte 1 agrees with the ground below the sea in {sea['sea_mark_agrees_with_ground_below_sea']}% of {sea['cells']} cells; "
             f"depth against the ground: middle miss {sea['depth_off_middle']} ({sea['depth_off_middle_sloping_floor']} on a sloping floor)",
             f"lakes: {len(lakes)} from the level files ({said['stamps']} stamps looked at), {checks['lake_groups']} groups of lake cells, "
             f"{checks['lake_cells']} cells; level file against picture:"]
    lines += [f"  {lake['id']:44s} {lake['label']:34s} level {lake['level']:9.2f}  picture {lake['by_picture']:9.1f}  off {lake['off']:+5.1f}"
              f"  (plain {lake['off_plain']:+6.1f})  {lake['cells']:5d} cells" for lake in lakes]
    lines += [f"  no actor: {r['cells']} cells in x {r['box'][0]:g} to {r['box'][2]:g}, y {r['box'][1]:g} to {r['box'][3]:g}: picture {r['by_picture']}"
              f"; inside the box of {', '.join(r['inside_the_box_of']) or 'no lake'}" for r in rest]
    lines += [f"all {len(lakes)} lakes within {LIMIT:g} of the level read from the level files: the worst is {worst['off']:+.1f} ({worst['id']})",
              f"the river mark (unsure): {checks['river_mark_cells']} cells in {checks['river_mark_groups']} groups, "
              f"{checks['river_mark_cells_outside_sea_and_lakes']} of them outside the sea and the lakes, {checks['river_mark_cells_there_with_depth']} of those with a depth"]
    flat = re.sub(r"\[\s+([^\[\]{}\"]+?)\s+\]", lambda found: "[" + re.sub(r"\s+", " ", found[1]) + "]",       # a list of numbers on one line
                  json.dumps(levels, indent=1, ensure_ascii=False))
    return water.blob(), flat + "\n", lines


# --- old sessions --------------------------------------------------------------------------------------------------------------------
STAMP = re.compile(r"^(\d\d):(\d\d):(\d\d)\.(\d\d\d) (.*)")
NUMBER = r"-?\d+(?:\.\d+)?"


def _events(path: Path) -> list:
    """[(seconds since the run's first midnight, the line)] of one events.txt; the line of the settings is left out."""
    out, days = [], 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        found = STAMP.match(line)
        if found and "Settings:" not in line:
            t = int(found[1]) * 3600 + int(found[2]) * 60 + int(found[3]) + int(found[4]) / 1000.0 + days * 86400
            if out and t < out[-1][0] - 3600:            # past midnight
                days, t = days + 1, t + 86400
            out.append((t, found[5]))
    return out


def _track(run: Path, events: list):
    """when -> (x, y) of the game's own report nearest to that time of day, or None. The two clocks meet at a "standing still" line."""
    rows = []
    if (run / "body_track.jsonl").is_file():
        for line in (run / "body_track.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    stood = [(t, [float(v) for v in re.findall(NUMBER, x.split(" at ")[1])[:3]]) for t, x in events if "[BODY] standing still at" in x]
    sent = [(r["t"], r["sent"]) for r in rows if "sent" in r]
    apart = [tw - tm for (tw, pw), (tm, pm) in zip(stood, sent) if max(abs(a - b) for a, b in zip(pw, pm)) < 0.11]
    seen = [(r["t"], r["camera"]) for r in rows if "camera" in r and r["camera"] != [0.0, 0.0, 0.0]]
    if not apart or not seen:
        return lambda when: None
    shift = middle(apart)
    return lambda when: min(seen, key=lambda row: abs(row[0] + shift - when))[1][:2]


def sessions(folder: Path, water: Water) -> list:
    """What the map says where the lines of old sessions put water, or none. The lines are the SERVER's own (sea by the 8 m height map,
    rivers and lakes by the habitat map), not the game's: so this is a check of the place, not of the game."""
    out, wet, dry = [], [0, 0], [0, 0]
    for run in sorted(folder.glob("respond-*")):
        if not (run / "events.txt").is_file():
            continue
        events = _events(run / "events.txt")
        where, cast, yaw = _track(run, events), None, None
        for t, line in events:
            if "[INPUT] decoded" in line and " yaw " in line:
                yaw = (t, float(re.search(r"look pitch \S+ yaw (" + NUMBER.replace("-?", "[+-]?") + ")", line)[1]))
            place = said = None
            if "[FISH] cast with" in line:
                cast = (t, float(re.search(r": (" + NUMBER + ") units out", line)[1]), where(t))
            elif "Bobber_Splash at" in line:
                place, said, cast = [float(v) for v in re.findall(NUMBER, line.split(" at ")[1])[:2]], "the bobber lands in water", None
            elif "[FISH] chat: Your cast didn't land in water" in line and cast and cast[2] and yaw and cast[0] - yaw[0] < 3.0:
                turn = math.radians(yaw[1])              # as fishing.start_cast: straight ahead of the body
                place, said, cast = [cast[2][0] + cast[1] * math.cos(turn), cast[2][1] + cast[1] * math.sin(turn)], "the cast lands on dry land", None
            elif "[SWIM] Swim" in line:
                place, said = where(t), "the body swims"
            if place is None or water.at(*place) is None:
                continue
            sea, lake, river, deep = water.at(*place)
            in_water = sea < 0 or lake < 0
            count = dry if "dry" in said else wet
            count[0] += 1
            count[1] += in_water != ("dry" in said)
            out.append(f"  {run.name[8:]} {int(t) // 3600 % 24:02d}:{int(t) // 60 % 60:02d}:{t % 60:04.1f} {said:26s} at {place[0]:9.0f}, {place[1]:9.0f}: "
                       f"sea {sea:6.0f}, lake {lake:6.0f}, river mark {river:6.0f}, depth {deep:4.0f}: {'water' if in_water else 'no water'} on the map")
    return out + [f"lines that put water somewhere: {wet[0]}, water on the map there: {wet[1]}; lines that put dry land: {dry[0]}, dry on the map: {dry[1]}"]


def main(argv: list) -> int:
    words = [a for a in argv if not a.startswith("-")]
    if "-h" in argv or "--help" in argv or len(words) > 1:
        print(__doc__)
        return 2
    if "--sessions" in argv:
        if len(words) != 1 or not MAP.is_file():
            print("say the folder of the logs; data/water_map.bin has to be there")
            return 2
        print("\n".join(sessions(Path(words[0]), Water.load())))
        return 0
    try:
        blob, levels, lines = make(Path(words[0]) if words else DATA.parents[1])
    except Stop as stop:
        print(f"NOTHING WRITTEN: {stop}")
        return 1
    print("\n".join(lines))
    if "--check" in argv:
        same = MAP.is_file() and MAP.read_bytes() == blob, LEVELS.is_file() and LEVELS.read_text(encoding="utf-8") == levels
        print(f"{MAP.name}: {'as the tool would write it' if same[0] else 'DIFFERENT or missing'}; "
              f"{LEVELS.name}: {'as the tool would write it' if same[1] else 'DIFFERENT or missing'}")
        return 0 if all(same) else 1
    MAP.write_bytes(blob)
    LEVELS.write_text(levels, encoding="utf-8", newline="\n")
    print(f"written: {MAP} ({len(blob)} bytes), {LEVELS} ({len(levels.encode('utf-8'))} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
