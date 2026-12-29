"""The areas of the map and how dangerous each one is, 1 (easy) to 4 (very hard).

The map with its 56 areas, seven regions and 583 place names is the game's own (data/area_map.bin and areas.json, made by
emulator_out/swarm4/zones/make_areas.py). The tiers are NOT in any file of the game: its server deals them out at every start, from
the world's number, with the weights 0.5, 2, 3.5 and 3.5 (READ: spawning-and-zones.md). So this server deals them, by the same weights:
of 56 areas 3 are tier 1, 12 tier 2, 20 tier 3 and 21 tier 4. Which ones is our own rule: the area the player starts in is the
easiest, and the more areas one has to cross from there the harder it gets, so the way in is always from easy to hard."""
from __future__ import annotations

import json
import logging
import math
import struct
import zlib
from pathlib import Path

log = logging.getLogger("ds.zones")

DATA = Path(__file__).resolve().parents[2] / "data"
WEIGHTS = (0.5, 2.0, 3.5, 3.5)                       # tier 1 to 4, READ
WORDS = {1: "easy", 2: "medium", 3: "hard", 4: "very hard"}
HEADER, MAGIC = "<4sHH3f", b"ALTZ"


def shares(count: int) -> list[int]:
    """How many of `count` areas each tier gets: at least one of the first, and all of them together."""
    ends, total = [], 0.0
    for weight in WEIGHTS:
        total += weight
        ends.append(round(count * total / sum(WEIGHTS)))
    ends[0] = max(1, ends[0])
    return [end - before for before, end in zip([0, *ends], ends)]


class Zones:
    """The areas, with tiers dealt out from the place where the player starts."""

    def __init__(self, blob: bytes, areas: dict, start) -> None:
        magic, self.width, self.height, self.x0, self.y0, self.cell = struct.unpack_from(HEADER, blob)
        self._cells = zlib.decompress(blob[struct.calcsize(HEADER):])
        if magic != MAGIC or len(self._cells) != self.width * self.height:
            raise ValueError("this is not a map of the areas")
        self.areas = {int(n): area for n, area in areas.items()}
        self.start = (float(start[0]), float(start[1]))
        self.first = self.at(*self.start) or min(self.areas, key=self._middle_away)
        self.tiers = self._deal()

    @classmethod
    def load(cls, start, folder: Path = DATA) -> "Zones | None":
        """None when the files were never made."""
        try:
            return cls((folder / "area_map.bin").read_bytes(),
                       json.loads((folder / "areas.json").read_text(encoding="utf-8"))["areas"], start)
        except FileNotFoundError as ex:
            log.warning("[ZONE] no %s: run emulator_out/swarm4/zones/make_areas.py once", Path(ex.filename).name)
            return None

    def _middle_away(self, area: int) -> float:
        return math.dist(self.areas[area]["middle"], self.start)

    def steps(self) -> dict[int, int]:
        """How many borders one has to cross from the first area to reach each of them; far more for one that has no way."""
        found, queue = {self.first: 0}, [self.first]
        for area in queue:
            for other in self.areas[area]["next"]:
                if other not in found:
                    found[other] = found[area] + 1
                    queue.append(other)
        return {area: found.get(area, len(self.areas)) for area in self.areas}

    def _deal(self) -> dict[int, int]:
        steps = self.steps()
        order = sorted(self.areas, key=lambda area: (steps[area], self._middle_away(area), area))
        tiers = [tier for tier, count in enumerate(shares(len(order)), 1) for _ in range(count)]
        return dict(zip(order, tiers))

    def at(self, x: float, y: float) -> int:
        """The number of the area there; 0 is the sea, and everything outside the map."""
        if not (math.isfinite(x) and math.isfinite(y)):
            return 0
        i, j = math.floor((x - self.x0) / self.cell), math.floor((y - self.y0) / self.cell)
        return self._cells[j * self.width + i] if 0 <= i < self.width and 0 <= j < self.height else 0

    def facts(self, x: float, y: float) -> dict:
        """{"zone": region, "tier": 1 to 4} for habitat.py; nothing on the sea."""
        area = self.at(x, y)
        return {"zone": self.areas[area]["region"], "tier": self.tiers[area]} if area in self.areas else {}

    def name(self, x: float, y: float) -> str:
        """The nearest place name of the area there, and its region: "San Pablo, Central Coast"."""
        area = self.areas.get(self.at(x, y))
        if area is None:
            return "the sea"
        region = area["region"].replace("_", " ").title()
        if not area["names"]:
            return region
        return f"{min(area['names'], key=lambda one: math.dist(one[1:3], (x, y)))[0]}, {region}"
