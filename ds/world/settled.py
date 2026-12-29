"""Where wild animals and camps do not come: the settlements of this world (23 December 2026).

READ: an outpost keeps animals away within 50 m (DR_Outpost, state 36), a stronghold within 1.25 times its radius (30, 40, 85, 130 m for
micro, small, medium, large), and no camp stands within the radius + 60 m. Before, they walked through houses: the server did not
know where the houses are. It does for a world whose places were read from the game (data/outposts.json); for others nothing changes.
Goes with ALTA_TOWNSFOLK."""
from __future__ import annotations

import math

from .. import switches

RADIUS = {"micro": 3_000.0, "small": 4_000.0, "medium": 8_500.0, "large": 13_000.0}
OUTPOST, ANIMALS, CAMP = 5_000.0, 1.25, 6_000.0
KEEPS_OFF = {2_000.0: 2.5, 4_000.0: 2.0, 8_000.0: 1.75, 12_000.0: 1.5}    # READ (ALTA_GAME_NUMBERS=settlement_radius): radius -> times that
CELL = 25_000.0


class Settled:
    def __init__(self, circles, keeps_off: dict | None = None) -> None:
        self.cells: dict = {}
        self.keeps_off = {**(keeps_off or {}), OUTPOST: 1.0}         # radius -> animals stay out so many times as far; else ANIMALS
        for x, y, r in circles:
            far = r * max(ANIMALS, self.keeps_off.get(r, ANIMALS)) + CAMP
            for i in range(math.floor((x - far) / CELL), math.floor((x + far) / CELL) + 1):
                for j in range(math.floor((y - far) / CELL), math.floor((y + far) / CELL) + 1):
                    self.cells.setdefault((i, j), []).append((x, y, r))

    def _near(self, x: float, y: float):
        return self.cells.get((math.floor(x / CELL), math.floor(y / CELL)), ())

    def animals_stay_out(self, x: float, y: float) -> bool:
        return any(math.dist((x, y), one[:2]) < one[2] * self.keeps_off.get(one[2], ANIMALS) for one in self._near(x, y))

    def no_camp(self, x: float, y: float) -> bool:
        return any(math.dist((x, y), one[:2]) < one[2] + CAMP for one in self._near(x, y))


WET = 1_000.0                            # a strip that may be under water: walked through only when every other way is worse


class Wilds:
    """The land as the wild animals see it: terrain.Terrain, but a settlement is no place to walk or to be born."""

    marks = False                        # habitat.Marks or None; False: not read yet

    def __init__(self, ground, settled: Settled) -> None:
        self._ground, self.settled = ground, settled

    def __call__(self, x: float, y: float) -> float:
        return self._ground(x, y)

    def __getattr__(self, name):
        return getattr(self._ground, name)

    def usable(self, x: float, y: float) -> bool:
        return self._ground.usable(x, y) and not self.settled.animals_stay_out(x, y)

    def distance(self, x: float, y: float) -> float:
        """Also for one that walks or runs: a settlement's ground is dug and heaped up, and its houses stand there. Without footing.py's
        switch as before: only the land counts."""
        from . import footing
        if not footing.enabled():
            return self._ground.distance(x, y)
        if not self.usable(x, y):
            return math.inf
        marks = self._marks()
        return WET if marks is not None and marks.facts(x, y).get("waterside") in ("river", "lake") else 0.0

    def _marks(self):
        if self.marks is False:
            from . import habitat, zones
            self.marks = habitat.Marks.load(zones.DATA / "habitat_map.bin")
        return self.marks


def wilds(ground):
    """The land for the wild animals; the land itself when the settlements are not known or not switched on."""
    import os
    from . import game_numbers, outposts, town_chests, townsfolk
    if ground is None or not (townsfolk.wanted() and outposts.wanted()):
        return ground
    data = outposts.table() or {}
    if str(data.get("seed")) != (switches.text("ALTA_WORLD_SEED") or "622"):
        return ground
    size = {kind: row.get("size", "micro") for kind, row in townsfolk.layouts().items()}
    circles = [(row[0], row[1], OUTPOST) for rows in (data.get("outposts") or {}).values() for row in rows]
    own = game_numbers.on("settlement_radius")
    radius = town_chests.RADIUS if own else RADIUS
    circles += [(row[0], row[1], radius[size.get(kind, "micro")]) for kind, rows in (data.get("points") or {}).items() for row in rows]
    return Wilds(ground, Settled(circles, KEEPS_OFF if own else None)) if circles else ground
