"""How many of a kind live around the player: enough, never too many, and none where the player has long gone.

Two circles around the player, as in the open-world reference project (UPopulationSubsystem): inside the small one the game
is told about creatures (interest.py), the big one is where they live. New ones are born between the two, so nobody appears
in sight; only at the start, and after a jump across the map, the inside is filled as well. Farther out they are forgotten."""
from __future__ import annotations

import math
import random

from . import animal_ways
from .grid import Grid

RADIUS = 25_000.0                        # 250 m: the big circle
FORGET = 1.15                            # times the radius: beyond this one is taken out
ENOUGH = 0.8                             # nothing is born while there are this many of the wanted number
SCAN_SECONDS = 1.0
IN_SIGHT = 8_000.0                       # after a later jump (waking up after death, /tp) nobody appears nearer than 80 m
# Wild animals are rare and far apart (the owner, 24 December 2026: deer are something one has to hunt for). READ in the original's
# scripts (ORIGINAL-RULES.md): after a birth nothing is born within 120 m of it, and the next birth waits 30 seconds.
WIDE = 50_000.0                          # 500 m: the big circle of the wild animals. Ours
APART = 12_000.0                         # 120 m between two groups; less when so many are asked for that they would not fit
REST = 30.0                              # seconds between two births, but for the first filling and after a jump
_LOOKS = 64                              # places looked at to know how much of the circle is land


class Population:
    """`count` creatures of one kind in a whole circle of land; where part of the circle cannot be lived in (sea, cliffs)
    there are fewer, not more to a place. `make(x, y, clock)` gives the residents of one group born there, or none when
    the place does not suit them; `usable(x, y)` says whether a place could at all."""

    def __init__(self, grid: Grid, count: int, make, usable, *, inner: float, first_inner: float = 2_000.0,
                 radius: float = RADIUS, rng: random.Random | None = None, apart: float = 0.0, rest: float = 0.0,
                 leaves=None) -> None:
        if not 0 <= first_inner <= inner < radius:
            raise ValueError("creatures are born between the two circles: the inner one has to be the smaller")
        self.grid, self.count, self.make, self.usable = grid, count, make, usable
        self.inner, self.first_inner, self.radius = inner, first_inner, radius
        self.rng = rng or random.Random()
        # `apart`: how far a group is born from every living one of this population; `rest`: seconds after one group's birth
        self.apart, self.rest, self._rests_until = apart, rest, 0.0
        self.leaves = leaves                                   # leaves(resident): its time is over; it goes when it is out of sight
        self.members: dict = {}                                # the residents this one made that still live
        self._at: tuple[float, float] | None = None            # where the player was at the last scan
        self._next_scan = 0.0

    def step(self, clock: float, x: float, y: float) -> None:
        if clock < self._next_scan:
            return
        self._next_scan = clock + SCAN_SECONDS
        around = {resident for _, resident in self.grid.near(x, y, self.radius * FORGET)}
        for resident in [r for r in self.members if r not in around]:
            self.grid.remove(resident)
            del self.members[resident]
        if self.leaves is not None:
            for resident in [r for r in self.members if math.dist(r.where(clock)[0][:2], (x, y)) > IN_SIGHT and self.leaves(r)]:
                self.grid.remove(resident)
                del self.members[resident]
        nearest = None
        if self._at is None:
            nearest = self.first_inner
        elif math.dist(self._at, (x, y)) > self.inner:
            nearest = min(max(self.first_inner, IN_SIGHT), self.inner)
        self._at = (x, y)
        wanted = round(self.count * self.land(x, y))
        if len(self.members) < ENOUGH * wanted and (nearest is not None or clock >= self._rests_until):
            self._fill(clock, x, y, wanted, nearest)

    def land(self, x: float, y: float) -> float:
        """The share of the big circle that can be lived in, 0 to 1."""
        good = 0
        for n in range(_LOOKS):                                # evenly over the circle: a sunflower's seeds
            r, a = self.radius * math.sqrt((n + 0.5) / _LOOKS), n * 2.399963
            good += bool(self.usable(x + r * math.cos(a), y + r * math.sin(a)))
        return good / _LOOKS

    def _fill(self, clock: float, x: float, y: float, wanted: int, nearest: float | None) -> None:
        """`nearest`: the inside too, from there on, and more of them near the player, so that there is something to see."""
        for _ in range(4 * max(1, wanted)):                    # places that do not suit are tried again elsewhere
            if len(self.members) >= wanted:
                return
            r = (self.rng.uniform(nearest, self.radius) if nearest is not None
                 else math.sqrt(self.rng.uniform(self.inner ** 2, self.radius ** 2)))
            a = self.rng.uniform(0.0, 2 * math.pi)
            px, py = x + r * math.cos(a), y + r * math.sin(a)
            if self.apart and any(math.dist((px, py), one.where(clock)[0][:2]) < self.apart for one in self.members):
                continue
            if animal_ways.no_birth(px, py):                   # ALTA_ANIMAL_WAYS=repel: the player's claim; False without it
                continue
            born = self.make(px, py, clock)[:wanted - len(self.members)]
            for resident in born:
                self.members[resident] = None
                self.grid.put(resident, *resident.where(clock)[0][:2])
            if born and self.rest:
                self._rests_until = clock + self.rest
                if nearest is None:                            # one group, then the land rests
                    return


def room_between(count: int, group: float, radius: float = WIDE) -> float:
    """How far apart groups of about `group` animals keep: APART, or what `count` animals leave each other in the circle."""
    return min(APART, 0.4 * math.sqrt(math.pi * radius ** 2 * group / max(1, count)))
