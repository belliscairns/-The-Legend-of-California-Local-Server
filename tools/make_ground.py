"""Writes data/ground_1m_00.bin to ground_1m_15.bin: the natural ground of the whole map, one height for every metre, from the game's own
files (28 December 2026, swarm 18, step 3 of the ground plan). It reads only: no game runs, no live server, no game memory.

    python tools/make_ground.py [FOLDER]            reads the game's files, checks everything below, then writes the 16 files, or nothing
    python tools/make_ground.py --check [FOLDER]    writes nothing: the 16 files that are here, checked by themselves and against
                                                    data/terrain_map.bin; with the game's files there also byte for byte against them

FOLDER is the project folder that holds emulator_out/recovered/tools/utoc_read.py (the container reader) and the game ("The Legend of
California Playtest"). Nothing said: the folder above alta-local-server. Exit code 0: all checks held. 1: a check did not hold, nothing was
written. 2: the game's files or the reader are not there or cannot be read as they are, or the disk said no. The container is read as it is:
when a file cannot be read that way the tool stops and says so. It never looks for a key and never works one out.

THE GAME'S FILES (build 0.1.25612)
READ (the research of 28 December, three readers; the bytes looked at again for this tool): the finest ground lies in 256 files
Alta/Content/Alta/Levels/World/LevelData/_Generated/SVD_AltaCalifornia_<X>_<Y>_0.uasset, X and Y from 0 to 15. Each holds one object, a chunk:
  "CDVA", the number 1, the number 0 (12 bytes)
  9 streams packed with zlib, back to back
  a table of 160 bytes: width, height, one more number; for each stream how long it is packed, how long unpacked, where it begins (counted
  from byte 12); "CDVA" again
The first stream is the ground: 1024 x 1024 numbers of 16 bits, low byte first. Row = y, column = x: the number at [row * 1024 + column] of
tile X_Y belongs to the cell x = -816000 + (X * 1024 + column) * 100, y = -816000 + (Y * 1024 + row) * 100, and
height = -2045 + number x 74100 / 65535. What the other 8 streams hold was not read, and they are not copied.
READ: the files of the same name with _1 and _2 at the end hold the same ground at 512 x 512 and 256 x 256.
READ: AHM_AltaCalifornia.uasset is the game's own 8 m picture, 2048 x 2048 numbers between two "MHVA" (8 bytes of 0 after the first). Before
it stand its size, its scale (1/800) and the heights that 0 and 65535 mean: -2045.00012 and 72055.0078 as the file has them. The plan's
rule above says -2045 and 72055: at the highest number of the map (48,421) the two differ by 0.006 of a centimetre.
MEASURED by the research with the player's recorded feet (wild land: middle error 0.16 against 58.5): the game uses the set in _Generated,
not the one in LevelData/SVD_AltaCalifornia. No file says so; the fixed stamps of the world are in _Generated only.

THE 16 FILES (the format is fixed by the plan so that the tool and the server's reader could be built apart; the widths of the fields are OURS)
One file for each row of tiles: ground_1m_<Y, two digits>.bin holds the tiles 0_Y to 15_Y, that is y from -816000 + Y * 102400 on. All
numbers low byte first.
  "<4sHH"   "ALT1", the version 1, the row number Y                                                                    8 bytes
  "<IIi"    16 times, the entry of tile X = 0 to 15: where its stream begins in the file, how many bytes it is, one value     192 bytes
              a tile of land: begin >= 200, bytes > 0, one value = -1
              a tile of sea:  begin 0, bytes 0, one value = the number every one of its 1,048,576 cells has (0 to 65535)
  the streams of the tiles of land, in the order of X, back to back from byte 200 to the end of the file. Each is the game's own stream,
  byte for byte as it lies in the game's file, never packed anew: zlib.decompress gives 2,097,152 bytes = 1024 rows of 1024 numbers.
A tile is "of sea" when all its numbers are one number. No stream is kept for it.

THE CHECKS. All of them must hold, or nothing is written:
  1. exactly 256 tiles of each of the levels 0, 1 and 2 are found, X and Y from 0 to 15, and none besides;
  2. every chunk is as READ above: both tags, the number 1, the streams back to back up to the table, the first stream as long as the table
     says and ending exactly there, 1024 x 1024 numbers (512, 256 for the levels 1 and 2);
  3. every 8th value of the 1 m ground (row and column both a multiple of 8) is EQUAL to the game's 8 m picture, in all 4,194,304 cells;
  4. level 1 is every 2nd and level 2 every 4th value of the 1 m ground, in every cell of all 256 tiles;
  5. when data/terrain_map.bin is here (the 8 m map the server reads today): every one of its cells that lies on the map is equal to every
     8th value too. Its picture begins 4 columns before the map's corner (READ: extract_heights.py reads 8 bytes early and says x -819200;
     the two cancel), so 4,186,112 of its cells can be compared;
  6. each file is under 95 MB (READ: the rule for data files; GitHub refuses 100 MB), and each file, read back from the disk before it gets
     its name, gives exactly the numbers that were read from the game.
Values are compared one by one. NEVER an average over 8 x 8 cells: the research refuted that (95 of 16,384 cells agree); the 8 m picture is a
sample, not a mean.

What the checks 3 to 5 cannot see: a cell with an odd row or column is in no other file of the game, so nothing in the files can speak
against it. Its witnesses are the checksum inside each zlib stream (it came out as the game packed it) and the player's recorded feet
(tests/test_make_ground.py, tests/ground_truth.jsonl).

MEASURED with this tool (28 and 29 December 2026): 256 tiles, 79 of them sea, all with the number 20; 4,194,304 of 4,194,304 cells of the
8 m picture equal; the levels 1 and 2 equal on all 256 tiles; numbers from 0 to 48,421. The game's 256 streams are 127,269,973 bytes; without
those of the sea the 16 files are 127,110,670 bytes together, the largest (row 10) 13,793,138. Two runs took 14 and 29 seconds.

WHAT THE FILES ARE NOT. The natural ground only: no ground of a settlement, camp or outpost (the game lays those over it when the world
starts), no road cut, no cave, mine or floor. This tool is not the reader: that is step 4 of the plan, in the server, behind its own switch."""
from __future__ import annotations

import array
import hashlib
import os
import re
import struct
import sys
import zlib
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1]
DATA = SERVER / "data"
OLD_MAP = DATA / "terrain_map.bin"                       # only read here, never written

# --- the game's files (READ, see above) ---
FOLDER = "Alta/Content/Alta/Levels/World/LevelData/_Generated/"
TILE = re.compile("^" + re.escape(FOLDER) + r"SVD_AltaCalifornia_(\d+)_(\d+)_(\d+)\.uasset$")
PICTURE = "Alta/Content/Alta/Levels/World/AHM_AltaCalifornia.uasset"
TAG, PICTURE_TAG = b"CDVA", b"MHVA"
STREAMS, TABLE = 9, 160                                  # a chunk: 9 streams, then a table of 160 bytes
TILES, SIDE = 16, 1024                                   # 16 x 16 tiles of 1024 x 1024 cells
CORNER, CELL = -816000.0, 100.0                          # x and y of the first cell of tile 0_0; a cell is a metre
LOW, HIGH = -2045.0, 72055.0                             # the heights the numbers 0 and 65535 stand for
LEVELS = {0: 1, 1: 2, 2: 4}                              # the number at the end of a file's name -> every how many metres
EVERY = {2: "2nd", 4: "4th"}
COARSE = 8                                               # the 8 m picture: every 8th value

# --- the 16 files (the plan's format; the widths are OURS) ---
MAGIC, VERSION = b"ALT1", 1
HEAD, ENTRY = "<4sHH", "<IIi"
LAND = -1                                                # the "one value" of a tile that has a stream
FIRST = struct.calcsize(HEAD) + TILES * struct.calcsize(ENTRY)       # 200: where the first stream begins
PLAIN = SIDE * SIDE * 2                                  # 2,097,152: a tile unpacked
LIMIT = 95_000_000                                       # READ: the rule for a data file of the server
OLD_HEAD, OLD_MAGIC = "<4sHH5f", b"ALTH"                 # READ ds/world/terrain.py: HEADER and MAGIC of data/terrain_map.bin


class Wrong(Exception):
    """A check did not hold: nothing is written."""


class NotThere(Exception):
    """The game's files or their reader are not there, or cannot be read as they are."""


def name(row: int) -> str:
    return f"ground_1m_{row:02d}.bin"


def numbers(data: bytes) -> array.array:
    """Numbers of 16 bits, low byte first, whatever this machine does by itself."""
    out = array.array("H", data)
    if sys.byteorder != "little":
        out.byteswap()
    return out


def unpacked(stream: bytes, length: int, what: str) -> bytes:
    """One zlib stream that must end exactly with its last byte and give exactly `length` bytes."""
    unpacker = zlib.decompressobj()
    try:
        data = unpacker.decompress(stream)
    except zlib.error as ex:
        raise Wrong(f"{what}: zlib cannot unpack it ({ex})") from None
    if not unpacker.eof or unpacker.unused_data or len(data) != length:
        raise Wrong(f"{what}: {len(stream)} bytes that unpack to {len(data)}, not one whole stream of {length}")
    return data


# --- reading the game's files ---
def heights(chunk: bytes, side: int = SIDE, what: str = "a tile") -> tuple:
    """(the first stream of a tile's chunk exactly as the game packed it, the same unpacked): side x side numbers of 16 bits."""
    if len(chunk) < 12 + TABLE or chunk[:4] != TAG or chunk[-4:] != TAG:
        raise Wrong(f"{what}: no chunk of the ground, it does not begin and end with {TAG.decode()}")
    version, = struct.unpack_from("<I", chunk, 4)
    if version != 1:
        raise Wrong(f"{what}: a chunk of version {version}, only 1 is known")
    table = len(chunk) - TABLE
    width, height, _ = struct.unpack_from("<3I", chunk, table)
    if (width, height) != (side, side):
        raise Wrong(f"{what}: {width} x {height} cells, not {side} x {side}")
    at = 0
    for k in range(STREAMS):
        packed, _plain, begins = struct.unpack_from("<IIQ", chunk, table + 12 + 16 * k)
        if begins != at:
            raise Wrong(f"{what}: stream {k} begins at {begins}, the one before it ends at {at}")
        at += packed
    if 12 + at != table:
        raise Wrong(f"{what}: the streams end at byte {12 + at}, the table begins at {table}")
    packed, plain, _ = struct.unpack_from("<IIQ", chunk, table + 12)
    if plain != side * side * 2:
        raise Wrong(f"{what}: the table says {plain} bytes of ground, not {side * side * 2}")
    stream = chunk[12:12 + packed]
    return stream, unpacked(stream, plain, what)


def picture(data: bytes) -> array.array:
    """The game's own 8 m picture (the first object of AHM_AltaCalifornia): 2048 x 2048 numbers, row = y."""
    wide = TILES * SIDE // COARSE
    at = data.find(PICTURE_TAG)
    if at < 40 or data[-4:] != PICTURE_TAG:
        raise Wrong(f"the 8 m picture: no {PICTURE_TAG.decode()} at its beginning and end")
    width, height, scale, _, low, high = struct.unpack_from("<2i4f", data, at - 40)
    cells = data[at + 12:-4]
    if (width, height) != (wide, wide) or len(cells) != wide * wide * 2 or data[at + 4:at + 12] != bytes(8):
        raise Wrong(f"the 8 m picture: {width} x {height} with {len(cells)} bytes, not {wide} x {wide}")
    if not (abs(scale * CELL * COARSE - 1.0) < 1e-4 and abs(low - LOW) < 0.01 and abs(high - HIGH) < 0.01):
        raise Wrong(f"the 8 m picture: scale {scale}, heights {low} to {high}; known are 1/800, {LOW} to {HIGH}")
    return numbers(cells)


def old_map(path: Path = OLD_MAP):
    """(width, height, columns and rows its first cell lies before the map's corner, the numbers) of the server's 8 m map; None: not here."""
    try:
        blob = Path(path).read_bytes()
    except FileNotFoundError:
        return None
    if len(blob) < struct.calcsize(OLD_HEAD):
        raise Wrong(f"{Path(path).name}: {len(blob)} bytes, not the 8 m map this tool knows")
    magic, width, height, _low, _high, x0, y0, cell = struct.unpack_from(OLD_HEAD, blob)
    cells = blob[struct.calcsize(OLD_HEAD):]
    across, down = (CORNER - x0) / cell, (CORNER - y0) / cell
    if magic != OLD_MAGIC or len(cells) != width * height * 2 or cell != CELL * COARSE or across != int(across) or down != int(down):
        raise Wrong(f"{Path(path).name}: not the 8 m map this tool knows (cell {cell}, first cell at {x0}, {y0})")
    return width, height, int(across), int(down), numbers(cells)


def eighths(fine, x: int, y: int, cells, width: int, height: int, across: int = 0, down: int = 0) -> tuple:
    """(how many are equal, how many were compared) of every 8th value of tile x_y against a picture of one value every 8 m, whose first cell
    lies `across` columns and `down` rows before the map's corner. Value by value: never an average over 8 x 8."""
    n, equal, compared = SIDE // COARSE, 0, 0
    for j in range(n):
        row, first = y * n + j + down, x * n + across
        low, high = max(first, 0), min(first + n, width)
        if not 0 <= row < height or low >= high:
            continue
        at = j * COARSE * SIDE
        ours, theirs = fine[at + (low - first) * COARSE:at + (high - first) * COARSE:COARSE], cells[row * width + low:row * width + high]
        compared += high - low
        equal += high - low if ours == theirs else sum(a == b for a, b in zip(ours, theirs))
    return equal, compared


def sampled(fine, coarse, every: int) -> int:
    """How many cells of a coarser level are NOT the value of every `every`-th cell of the 1 m ground."""
    n = SIDE // every
    if len(coarse) != n * n:
        return n * n
    off = 0
    for r in range(n):
        ours, theirs = fine[r * every * SIDE:r * every * SIDE + SIDE:every], coarse[r * n:(r + 1) * n]
        if ours != theirs:
            off += sum(a != b for a, b in zip(ours, theirs))
    return off


# --- the 16 files ---
def pack(row: int, tiles: list) -> bytes:
    """One file. `tiles`: 16 entries in the order of X, each the game's packed stream, or the one number of a tile of sea."""
    if len(tiles) != TILES:
        raise Wrong(f"row {row}: {len(tiles)} tiles, not {TILES}")
    at, entries, streams = FIRST, [], []
    for tile in tiles:
        if isinstance(tile, int):
            entries.append(struct.pack(ENTRY, 0, 0, tile))
        else:
            entries.append(struct.pack(ENTRY, at, len(tile), LAND))
            streams.append(bytes(tile))
            at += len(tile)
    return struct.pack(HEAD, MAGIC, VERSION, row) + b"".join(entries) + b"".join(streams)


def unpack(blob: bytes, row: int) -> list:
    """The 16 tiles of one file in the order of X: the 2,097,152 unpacked bytes of a tile of land, or the one number of a tile of sea.
    Wrong when the file is not exactly as this tool writes it."""
    what = name(row)
    if len(blob) < FIRST:
        raise Wrong(f"{what}: {len(blob)} bytes, shorter than its own beginning")
    magic, version, said = struct.unpack_from(HEAD, blob)
    if (magic, version, said) != (MAGIC, VERSION, row):
        raise Wrong(f"{what}: begins with {magic!r}, version {version}, row {said}; wanted {MAGIC!r}, {VERSION}, {row}")
    at, out = FIRST, []
    for x in range(TILES):
        begins, length, one = struct.unpack_from(ENTRY, blob, struct.calcsize(HEAD) + x * struct.calcsize(ENTRY))
        if one != LAND:
            if begins or length or not 0 <= one <= 0xFFFF:
                raise Wrong(f"{what}: tile {x} of sea with begin {begins}, {length} bytes, value {one}")
            out.append(one)
            continue
        if begins != at or not length or at + length > len(blob):
            raise Wrong(f"{what}: tile {x} begins at {begins} with {length} bytes; the one before it ends at {at}, the file at {len(blob)}")
        data = unpacked(blob[at:at + length], PLAIN, f"{what}, tile {x}")
        if data == data[:2] * (SIDE * SIDE):
            raise Wrong(f"{what}: tile {x} has a stream though all its numbers are one number")
        out.append(data)
        at += length
    if at != len(blob):
        raise Wrong(f"{what}: {len(blob) - at} bytes after the last stream")
    return out


def plain(tile) -> bytes:
    """The 2,097,152 bytes of a tile as unpack() gives it: a tile of sea spread out."""
    return struct.pack("<H", tile) * (SIDE * SIDE) if isinstance(tile, int) else tile


def read(folder: Path = DATA) -> list:
    """The bytes of the 16 files of a folder. Wrong when one is missing."""
    missing = [name(row) for row in range(TILES) if not (Path(folder) / name(row)).is_file()]
    if missing:
        raise Wrong(f"{len(missing)} of the {TILES} files are not in {folder}: {', '.join(missing)}")
    return [(Path(folder) / name(row)).read_bytes() for row in range(TILES)]


def looked_at(blobs: list, old=None, digests: dict | None = None) -> dict:
    """What 16 files hold, with no game: every file as unpack() wants it, the tiles counted, every 8th value against the server's 8 m map
    (`old`, as old_map() gives it) and each tile's numbers against `digests` ((x, y) -> sha256 of what was read from the game)."""
    if len(blobs) != TILES:
        raise Wrong(f"{len(blobs)} files, not {TILES}")
    facts = {"tiles": 0, "sea": 0, "sea values": set(), "sizes": [len(b) for b in blobs], "lowest": 0xFFFF, "highest": 0,
             "old equal": 0, "old compared": 0, "other numbers": 0}
    for y, blob in enumerate(blobs):
        if len(blob) >= LIMIT:
            raise Wrong(f"{name(y)}: {len(blob)} bytes, the rule for a data file is under {LIMIT}")
        for x, tile in enumerate(unpack(blob, y)):
            fine = numbers(plain(tile))
            facts["tiles"] += 1
            if isinstance(tile, int):
                facts["sea"] += 1
                facts["sea values"].add(tile)
                low = high = tile
            else:
                low, high = min(fine), max(fine)
            facts["lowest"], facts["highest"] = min(facts["lowest"], low), max(facts["highest"], high)
            if old is not None:
                equal, compared = eighths(fine, x, y, old[4], old[0], old[1], old[2], old[3])
                facts["old equal"] += equal
                facts["old compared"] += compared
            if digests is not None and hashlib.sha256(plain(tile)).digest() != digests[(x, y)]:
                facts["other numbers"] += 1
    if facts["tiles"] != TILES * TILES:
        raise Wrong(f"{facts['tiles']} tiles, not {TILES * TILES}")
    if facts["old equal"] != facts["old compared"]:
        raise Wrong(f"every 8th value is equal to {OLD_MAP.name} in only {facts['old equal']:,} of {facts['old compared']:,} cells. "
                    "Make that map again with extract_heights.py first if it is of another build of the game")
    if facts["other numbers"]:
        raise Wrong(f"{facts['other numbers']} tiles give other numbers when read back than were read from the game")
    return facts


# --- the game ---
class Game:
    """The game's files through the container reader of emulator_out/recovered/tools. Reads only, and only what is not encrypted."""

    def __init__(self, root: Path) -> None:
        tools = Path(root) / "emulator_out" / "recovered" / "tools"
        if not (tools / "utoc_read.py").is_file():
            raise NotThere(f"the container reader is not there: {tools / 'utoc_read.py'}")
        sys.path.insert(0, str(tools))
        try:
            import utoc_read
        finally:
            sys.path.remove(str(tools))
        if Path(utoc_read.__file__).resolve().parent != tools.resolve():
            raise NotThere(f"another utoc_read.py was already loaded: {utoc_read.__file__}")
        if not utoc_read.PAKS.is_dir():
            raise NotThere(f"the game's files are not there: {utoc_read.PAKS}. Give the folder that holds emulator_out/ and the game")
        self._reader = utoc_read
        try:
            self._files = utoc_read.Container()
        except SystemExit as ex:                         # the reader's own word for "encrypted" or "not a table of contents"
            raise NotThere(f"the game's container cannot be read as it is ({ex}). Nothing is tried beyond that") from None
        self.where = utoc_read.PAKS

    def names(self) -> list:
        return list(self._files.files)

    def first_object(self, path: str) -> bytes:
        """The bytes of the first object of one file."""
        try:
            raw = self._files.read(self._files.files[path])
            first = self._reader.Package(raw).exports[0]
        except (RuntimeError, OSError, struct.error, LookupError) as ex:
            raise NotThere(f"{path} cannot be read as it is ({type(ex).__name__}: {ex}). Nothing is tried beyond that") from None
        return raw[first["at"]:first["at"] + first["size"]]


def build(game, old=None, say=print) -> tuple:
    """(the bytes of the 16 files, what was found), after the checks 1 to 5. Wrong when one does not hold. `game` gives names() and
    first_object(path); `old` is the server's 8 m map as old_map() gives it, or None."""
    found = {level: {} for level in LEVELS}
    for path in game.names():
        hit = TILE.match(path)
        if hit and int(hit[3]) in found:
            found[int(hit[3])][(int(hit[1]), int(hit[2]))] = path
    wanted = {(x, y) for x in range(TILES) for y in range(TILES)}
    for level, tiles in found.items():
        if set(tiles) != wanted:
            raise Wrong(f"level {level}: {len(tiles)} tiles, {len(wanted - set(tiles))} of the {len(wanted)} missing and {len(set(tiles) - wanted)} besides")
    say(f"the game's files: {len(found[0])} tiles of 1 m, {len(found[1])} of 2 m, {len(found[2])} of 4 m")
    eight = picture(game.first_object(PICTURE))
    wide = TILES * SIDE // COARSE
    facts = {"tiles": 0, "sea": 0, "packed": 0, "kept": 0, "equal": 0, "compared": 0, "old equal": 0, "old compared": 0,
             "levels off": {1: 0, 2: 0}, "level tiles off": {1: 0, 2: 0}, "level cells": {1: 0, 2: 0}, "largest tile": 0}
    blobs, digests, off = [], {}, []
    for y in range(TILES):
        row = []
        for x in range(TILES):
            stream, data = heights(game.first_object(found[0][(x, y)]), SIDE, f"tile {x}_{y}")
            fine = numbers(data)
            digests[(x, y)] = hashlib.sha256(data).digest()
            facts["tiles"] += 1
            facts["packed"] += len(stream)
            facts["largest tile"] = max(facts["largest tile"], len(stream))
            if data == data[:2] * (SIDE * SIDE):
                facts["sea"] += 1
                row.append(fine[0])
            else:
                facts["kept"] += len(stream)
                row.append(stream)
            equal, compared = eighths(fine, x, y, eight, wide, wide)
            facts["equal"] += equal
            facts["compared"] += compared
            if equal != compared:
                off.append(f"tile {x}_{y}: {compared - equal} of its {compared} cells of the 8 m picture are not its every 8th value")
            if old is not None:
                equal, compared = eighths(fine, x, y, old[4], old[0], old[1], old[2], old[3])
                facts["old equal"] += equal
                facts["old compared"] += compared
                if equal != compared:
                    off.append(f"tile {x}_{y}: {compared - equal} of {compared} cells of {OLD_MAP.name} are not its every 8th value")
            for level, every in LEVELS.items():
                if level:
                    _, coarse = heights(game.first_object(found[level][(x, y)]), SIDE // every, f"tile {x}_{y} of level {level}")
                    wrong = sampled(fine, numbers(coarse), every)
                    facts["level cells"][level] += (SIDE // every) ** 2
                    facts["levels off"][level] += wrong
                    facts["level tiles off"][level] += bool(wrong)
                    if wrong:
                        off.append(f"tile {x}_{y}: {wrong} cells of level {level} are not every {EVERY[every]} value of the 1 m ground")
        blobs.append(pack(y, row))
        say(f"  row {y:2d}: {len(blobs[-1]):>10,} bytes, {sum(isinstance(t, int) for t in row):2d} of its 16 tiles are sea")
    if facts["compared"] != wide * wide:
        off.append(f"{facts['compared']:,} cells of the 8 m picture were compared, not all {wide * wide:,}")
    if off:
        raise Wrong(f"{len(off)} things are not as they must be:\n  " + "\n  ".join(off[:20]) + ("\n  ..." if len(off) > 20 else ""))
    back = looked_at(blobs, old, digests)                # the files as they will be, read again: the same tiles, the same numbers
    if (back["tiles"], back["sea"]) != (facts["tiles"], facts["sea"]) or (back["old equal"], back["old compared"]) != (facts["old equal"], facts["old compared"]):
        raise Wrong(f"read back, the files hold {back['tiles']} tiles and {back['sea']} of sea; read from the game were {facts['tiles']} and {facts['sea']}")
    facts.update({k: back[k] for k in ("sizes", "sea values", "lowest", "highest")})
    return blobs, facts


def report(facts: dict, say=print) -> None:
    """The lines the plan asks for."""
    highest = LOW + facts["highest"] * (HIGH - LOW) / 65535.0
    say(f"{facts['tiles']} tiles: {facts['tiles'] - facts['sea']} of land, {facts['sea']} sea tiles (one value each: "
        f"{', '.join(str(v) for v in sorted(facts['sea values']))}); numbers from {facts['lowest']} to {facts['highest']} (height {highest:.1f})")
    if "compared" in facts:
        say(f"every 8th value equals the 8 m picture (the game's AHM_AltaCalifornia): {facts['equal']:,} of {facts['compared']:,} cells")
        for level, every in LEVELS.items():
            if level:
                say(f"level _{level} is every {EVERY[every]} value: {TILES * TILES - facts['level tiles off'][level]} of {TILES * TILES} tiles, "
                    f"{facts['level cells'][level] - facts['levels off'][level]:,} of {facts['level cells'][level]:,} cells")
        say(f"the game's packed streams of the ground: {facts['packed']:,} bytes; of the tiles of land alone {facts['kept']:,}; the largest tile {facts['largest tile']:,}")
    if facts["old compared"]:
        say(f"every 8th value equals the server's 8 m map ({OLD_MAP.name}): {facts['old equal']:,} of {facts['old compared']:,} cells that lie on the map")
    else:
        say(f"the server's 8 m map ({OLD_MAP.name}) is not here: not compared")
    sizes = facts["sizes"]
    say(f"{len(sizes)} files, {sum(sizes):,} bytes together; the largest is {name(sizes.index(max(sizes)))} with {max(sizes):,}, the smallest "
        f"{name(sizes.index(min(sizes)))} with {min(sizes):,}")


def write(blobs: list, folder: Path = DATA) -> None:
    """The 16 files, each first under another name and read back from the disk; they get their names only when all 16 came back whole."""
    folder = Path(folder)
    new = [folder / (name(row) + ".new") for row in range(TILES)]
    try:
        for path, blob in zip(new, blobs):
            path.write_bytes(blob)
        for row, (path, blob) in enumerate(zip(new, blobs)):
            if path.read_bytes() != blob:
                raise Wrong(f"{name(row)}: the disk gave back other bytes than were written")
        for row, path in enumerate(new):
            os.replace(path, folder / name(row))
    finally:
        for path in new:
            if path.exists():
                path.unlink()


def make(game, folder: Path = DATA, old=None, say=print) -> dict:
    """Everything: read, check, write. Wrong (and nothing written) when a check does not hold."""
    blobs, facts = build(game, old, say)
    write(blobs, folder)
    report(facts, say)
    say(f"written: {name(0)} to {name(TILES - 1)} in {folder}")
    return facts


def check(folder: Path = DATA, game=None, old=None, say=print) -> dict:
    """The files that are here, with nothing written. With `game`: also byte for byte what the tool would write now."""
    here = read(folder)
    facts = looked_at(here, old)
    if game is not None:
        blobs, facts = build(game, old, say)
        other = [name(row) for row in range(TILES) if blobs[row] != here[row]]
        if other:
            raise Wrong(f"{len(other)} of the {TILES} files here are not what the game's files give now: {', '.join(other)}")
    report(facts, say)
    say(f"checked, nothing written: the {TILES} files in {folder}" + (" are byte for byte what the game's files give" if game is not None
                                                                     else " (the game's files were not asked: --check with their folder does that)"))
    return facts


def main(argv: list, say=print) -> int:
    words = [w for w in argv if not w.startswith("-")]
    if len(words) > 1 or set(argv) - set(words) - {"--check"}:
        say(__doc__)
        return 2
    root = Path(words[0]) if words else SERVER.parent
    try:
        old = old_map()
        if "--check" in argv:
            try:
                game = Game(root)
            except NotThere as ex:
                if words:
                    raise
                say(f"without the game's files ({ex})")
                game = None
            check(DATA, game, old, say)
        else:
            make(Game(root), DATA, old, say)
    except NotThere as ex:
        say(f"STOPPED, nothing written: {ex}")
        return 2
    except Wrong as ex:
        say(f"A CHECK DID NOT HOLD, nothing written: {ex}")
        return 1
    except OSError as ex:                                # a full disk, a file held open: the files that were half written are gone again
        say(f"STOPPED, the disk said no ({type(ex).__name__}: {ex}). python tools/make_ground.py --check says whether the {TILES} files here are whole")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
