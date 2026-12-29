"""The ground height of the whole map, from the game's own height map (data/terrain_map.bin, made by
emulator_out/recovered/tools/extract_heights.py). One height every 8 metres, blended in between. Units: 1 = a centimetre.

MEASURED with tools/ground_check.py on 3,981 recorded places of the player's feet outside settlements and outposts (28 December 2026): half
of them are off by more than 6.6, one in ten by more than 31, the worst by 157; on 4,696 places the game's own tables name, nine of ten are
within 15. Until that day it said here "nine of ten within 1 centimetre": that is true of the ground with a height for every metre
(half within 0.1, nine of ten within 0.7, 97 of 100 within 5, the worst 105), not of this map, which is every 8th value of it.

ALTA_FINE_GROUND=1 the server knows the natural ground to the metre (data/ground_1m_*.bin). Off without it: the 8 m map, as before
Then land() gives a FineTerrain. It is a Terrain: height and nothing else comes from the metres; how steep it is and whether something may
stand there stays with the 8 m cells, so that nobody is put anywhere else because of it. Who goes over the whole map asks coarse().

It is the natural ground, with the switch too: no buildings, bridges, caves, dug holes, roads or a settlement's own ground, and it does not
know rivers and lakes."""
from __future__ import annotations

import array
import logging
import math
import struct
import time
import traceback
import zlib
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.terrain")

HEADER, MAGIC = "<4sHH5f", b"ALTH"           # magic, width, height, lowest, highest, x and y of the first cell, cell size
FILE = Path(__file__).resolve().parents[2] / "data" / "terrain_map.bin"
LOWEST_GROUND = -40.0                    # the shore: the map goes on under the sea. 95% of the game's own start points are higher
STEEPEST = 30.0                          # degrees

# --- the ground to the metre: 16 files, one for each row of tiles. READ: tools/make_ground.py, which writes them and says how it knows ---
FINE_FILE = "ground_1m_%02d.bin"
FINE_HEAD, FINE_ENTRY, FINE_MAGIC = "<4sHH", "<IIi", (b"ALT1", 1)     # magic, version, row; for each tile where, how many bytes, one value
TILES, SIDE = 16, 1024                   # 16 x 16 tiles of 1024 x 1024 cells; row = y, column = x
CORNER, METRE = -816000.0, 100.0         # x and y of the first cell; a cell
FINE_LOW, FINE_STEP = -2045.0, 74100.0 / 65535.0
MAP = (-819200.0, -816000.0, 800.0, 2048, 2048)          # READ: the head of data/terrain_map.bin, the 8 m map these metres belong to
MOST_OPEN = 32                           # tiles that stay unpacked, 2 MB each (the plan's number): the longest unused goes first
OFTEN, WITHIN = 64, 10.0                 # OURS: so many tiles unpacked within so many seconds (about 0.4 s of work) are said in the log


class Terrain:
    def __init__(self, blob: bytes) -> None:
        magic, self.width, self.height, low, high, self.x0, self.y0, self.cell = struct.unpack_from(HEADER, blob)
        self._cells = array.array("H", blob[struct.calcsize(HEADER):])
        if magic != MAGIC or len(self._cells) != self.width * self.height:
            raise ValueError("this is not a terrain map")
        self._low, self._step = low, (high - low) / 65535.0

    @classmethod
    def load(cls, path=FILE) -> "Terrain | None":
        """The map, or None when it was never extracted."""
        try:
            return cls(Path(path).read_bytes())
        except FileNotFoundError:
            return None

    def at(self, x: float, y: float) -> float | None:
        """The height of the ground there; None outside the map."""
        u, v = (x - self.x0) / self.cell, (y - self.y0) / self.cell
        i, j = math.floor(u), math.floor(v)
        if not (0 <= i < self.width - 1 and 0 <= j < self.height - 1):
            return None
        u, v, k, c = u - i, v - j, j * self.width + i, self._cells
        near, far = c[k] * (1 - u) + c[k + 1] * u, c[k + self.width] * (1 - u) + c[k + self.width + 1] * u
        return self._low + self._step * (near * (1 - v) + far * v)

    def slope(self, x: float, y: float) -> float | None:
        """How steep it is there, in degrees; None at the edge of the map."""
        d = self.cell / 2
        around = [self.at(x + d, y), self.at(x - d, y), self.at(x, y + d), self.at(x, y - d)]
        if None in around:
            return None
        east, west, north, south = around
        return math.degrees(math.atan(math.hypot(east - west, north - south) / self.cell))

    def coarse(self, x: float, y: float) -> float | None:
        """at() from the 8 m map alone, whatever land this is. For whoever goes over the whole map: with ALTA_FINE_GROUND each piece of 1 km
        that at() is asked for has to be unpacked first, 7 ms."""
        return self.at(x, y)

    # --- as the ground of animals.Animal ------------------------------------------
    def __call__(self, x: float, y: float) -> float:
        return self.at(x, y) or 0.0

    def usable(self, x: float, y: float) -> bool:
        """Dry and not too steep to live on."""
        z, slope = self.at(x, y), self.slope(x, y)
        return z is not None and slope is not None and z >= LOWEST_GROUND and slope <= STEEPEST

    def distance(self, x: float, y: float) -> float:
        """How far the nearest ground is that can be walked on, as far as an animal has to know."""
        return 0.0 if self.usable(x, y) else math.inf


class FineTerrain(Terrain):
    """The same land with its height to the metre (ALTA_FINE_GROUND). Where a tile is not there it answers as the 8 m map does, and so
    it does beyond the metres' edge. A metre is two triangles that meet along the line from its corner (0, 0) to (1, 1), and a cell's number
    is the height AT its corner, with no shift by half a cell. MEASURED, not read in the game's program: where the body stood still nine
    of ten are within 0.12 so, and within 0.63 when the four corners are blended.

    MEASURED 29 December 2026: 0.9 microseconds a lookup against 0.65 of the 8 m map; 7 to 10 ms to unpack a tile. The whole server with the
    owner's switches and a stand-in game unpacks 8 tiles at the start and 15 more on six jumps over the map: nothing there goes over all of it.

    `opened`: how many tiles were unpacked so far."""

    def __init__(self, plain: Terrain, files: dict) -> None:
        """`plain`: the 8 m map; `files`: {row of tiles: (path, the 16 entries of its head)}."""
        # its 8 m cells, for who reads them by themselves (footing.fine). One by one: touching __dict__ makes both slower to read (MEASURED: 0.15)
        self.width, self.height, self.x0, self.y0, self.cell = plain.width, plain.height, plain.x0, plain.y0, plain.cell
        self._cells, self._low, self._step = plain._cells, plain._low, plain._step
        self._plain, self._paths = plain, {row: path for row, (path, _) in files.items()}
        self._where: list = [None] * (TILES * TILES)     # None: not there; (begin, bytes) in its file; or its cells, when all are one (the sea)
        seas: dict = {}
        for row, (_, entries) in files.items():
            for column, (begin, length, one) in enumerate(entries):
                if one >= 0 and one not in seas:
                    seas[one] = array.array("H", [one]) * (SIDE * SIDE)
                self._where[row * TILES + column] = seas[one] if one >= 0 else (begin, length)
        # no answer where the 8 m map has none; the last cell has no neighbour to blend with
        self._across = min(TILES * SIDE - 1, int((plain.x0 + (plain.width - 1) * plain.cell - CORNER) / METRE))
        self._down = min(TILES * SIDE - 1, int((plain.y0 + (plain.height - 1) * plain.cell - CORNER) / METRE))
        self._open: dict = {}                            # number of the tile -> its cells; the longest unused first
        self._now: tuple = (-1, None)                    # the tile that was asked last, and its cells: nearly always the next one too
        self.opened, self._since, self._many = 0, -math.inf, 0

    @classmethod
    def over(cls, plain, folder: Path | None = None) -> "FineTerrain | None":
        """The 8 m map with the metres of data/ground_1m_*.bin; None when none of the files can be used, or `plain` is another map."""
        if type(plain) is not Terrain or (plain.x0, plain.y0, plain.cell, plain.width, plain.height) != MAP or not (
                abs(plain._low - FINE_LOW) < 0.01 and abs(plain._step - FINE_STEP) < 1e-6):
            log.info("[WORLD] this land is not the map the ground files belong to: its heights stay as they are")
            return None
        files, without = {}, []
        for row in range(TILES):
            path = (folder or FILE.parent) / (FINE_FILE % row)
            try:
                files[row] = path, _entries(path, row)
            except (OSError, ValueError, struct.error) as ex:
                without.append(f"{path.name} ({type(ex).__name__}: {ex})" if not isinstance(ex, FileNotFoundError) else path.name)
        if without:
            log.warning("[WORLD] the ground to the metre is not here for %d of %d rows of the map, the 8 m map answers there "
                        "(make them with tools/make_ground.py): %s", len(without), TILES, ", ".join(without[:3]) + (" ..." if without[3:] else ""))
        return cls(plain, files) if files else None

    def metre(self, x: float, y: float) -> float | None:
        """The height there from the 1 m ground; None where it is not known (then the 8 m map is all there is)."""
        u, v = (x - CORNER) / METRE, (y - CORNER) / METRE
        i, j = math.floor(u), math.floor(v)
        if not (0 <= i < self._across and 0 <= j < self._down):
            return None
        n, (last, cells) = j // SIDE * TILES + i // SIDE, self._now
        if n != last:
            cells = self._tile(n)
            if cells is None:
                return None
            self._now = n, cells
        u, v, p, q = u - i, v - j, i % SIDE, j % SIDE
        if p < SIDE - 1 and q < SIDE - 1:
            k = q * SIDE + p
            a, b, c, d = cells[k], cells[k + 1], cells[k + SIDE], cells[k + SIDE + 1]
        else:                                            # the metre between two tiles, or four
            a = cells[q * SIDE + p]
            b, c, d = self._cell(i + 1, j), self._cell(i, j + 1), self._cell(i + 1, j + 1)
            if b is None or c is None or d is None:
                return None
        return FINE_LOW + FINE_STEP * (a + u * (b - a) + v * (d - b) if u >= v else a + v * (c - a) + u * (d - c))

    def _cell(self, i: int, j: int) -> int | None:
        cells = self._tile(j // SIDE * TILES + i // SIDE)
        return None if cells is None else cells[j % SIDE * SIDE + i % SIDE]

    def _tile(self, n: int):
        """The cells of this tile, unpacked if need be; None: it is not there."""
        cells = self._open.pop(n, None)
        if cells is None:
            where = self._where[n]
            if type(where) is not tuple:
                return where
            cells = self._unpacked(n, *where)
            if cells is None:
                return None
            while len(self._open) >= MOST_OPEN:
                self._open.pop(next(iter(self._open)))
        self._open[n] = cells                            # the last in line now
        return cells

    def _unpacked(self, n: int, begin: int, length: int):
        path = self._paths[n // TILES]
        try:
            with open(path, "rb") as file:
                file.seek(begin)
                cells = array.array("H", zlib.decompress(file.read(length)))
            if len(cells) != SIDE * SIDE:
                raise ValueError("a tile of another size")
        except (OSError, ValueError, zlib.error) as ex:
            log.warning("[WORLD] tile %d of data/%s cannot be read, the 8 m map answers there from now on: %s: %s", n % TILES, path.name,
                        type(ex).__name__, ex)
            self._where[n] = None
            return None
        self.opened += 1
        self._often()
        return cells

    def _often(self) -> None:
        """Somebody goes back and forth over the map: each unpacking holds the server up for 7 ms. Nothing is wrong then, only slow: a line in
        the log, no warning."""
        now = time.monotonic()
        if now - self._since > WITHIN:
            self._since, self._many = now, 0
        self._many += 1
        if self._many == OFTEN:
            here = [f for f in reversed(traceback.extract_stack(limit=8)) if f.filename != __file__]
            log.info("[WORLD] %d tiles of the 1 m ground were unpacked within %.0f s (%d since the start, %d stay open): who goes over the "
                     "whole map asks coarse(). Asked by %s", OFTEN, WITHIN, self.opened, MOST_OPEN,
                     " < ".join(f"{Path(f.filename).name}:{f.lineno}" for f in here[:4]) or "nobody known")

    def at(self, x: float, y: float) -> float | None:
        """The height of the ground there; None outside the map."""
        z = self.metre(x, y)
        return self._plain.at(x, y) if z is None else z

    def coarse(self, x: float, y: float) -> float | None:
        return self._plain.at(x, y)

    # --- on the 8 m cells, as without the switch ----------------------------------
    def slope(self, x: float, y: float) -> float | None:
        return self._plain.slope(x, y)

    def usable(self, x: float, y: float) -> bool:
        return self._plain.usable(x, y)


def _entries(path: Path, row: int) -> list:
    """The head of one ground file: [(begin, bytes, one value)] of its 16 tiles. ValueError when it is not that file, or not whole."""
    size = struct.calcsize(FINE_HEAD) + TILES * struct.calcsize(FINE_ENTRY)
    with open(path, "rb") as file:
        head = file.read(size)
        whole = file.seek(0, 2)
    magic, version, number = struct.unpack_from(FINE_HEAD, head)
    if (magic, version) != FINE_MAGIC or number != row or len(head) != size:
        raise ValueError("this is not that row of the 1 m ground")
    entries = [struct.unpack_from(FINE_ENTRY, head, struct.calcsize(FINE_HEAD) + n * struct.calcsize(FINE_ENTRY)) for n in range(TILES)]
    for begin, length, one in entries:
        if not (0 <= one <= 65535 or one == -1 and length > 0 and size <= begin <= whole - length):
            raise ValueError("its table does not fit the file, it is damaged")
    return entries


_land: list = []                         # empty until it was tried, then the map or None; after it the map to the metre or None, once asked for


def land() -> Terrain | None:
    """The ground of this map, read once; None when it was never extracted, or the file is damaged. With ALTA_FINE_GROUND to the metre."""
    if not _land:
        try:
            _land.append(Terrain.load())
        except (OSError, ValueError, struct.error) as ex:
            log.warning("[WORLD] data/%s is damaged, make it again with extract_heights.py: no ground heights (%s: %s)",
                        FILE.name, type(ex).__name__, ex)
            _land.append(None)
    if switches.on("ALTA_FINE_GROUND"):
        if len(_land) == 1:
            _land.append(FineTerrain.over(_land[0]) if _land[0] is not None else None)
        return _land[1] or _land[0]
    return _land[0]
