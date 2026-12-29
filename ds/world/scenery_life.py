"""Scenery that reacts: the fire place of a bandits' camp warms like a campfire (ALTA_SCENERY_LIFE=1, 24 December 2026). Off without it.

READ (emulator_out/swarm4/game-side/reader/out/DR_Campfire.txt, states 28 to 30): a campfire that is placed and not out looks once
a second for players within IAOEPlayerBuffProvider.RadiusOfEffect (400, all_DCR.txt) and gives them Cozy Fire, untimed while in range.
Today (ds/world/buffs.py, by_fire) only a campfire the player put up counts. The fire place of a camp (camp_scenery.py, mesh
SM_Generic_Campfire_B, sent as a single mesh) is a mesh without that script, so nothing happens beside it.
OURS: the camp's fire place gives the same sign. Nothing new is sent: the sign is buffs.give("fire"), whose form was SEEN in hidden
runs (buffs.py). No entity, no announced number, no new kind of data. Without ALTA_BUFFS (or its word fire) nothing is shown at all.
Not saved: it is a state of where the player stands, found again within a second."""
from __future__ import annotations

import logging
import math
import os

from .. import switches

log = logging.getLogger("ds.scenery")

NEAR = 400.0          # READ all_DCR.txt (RadiusOfEffect of the campfire), the same number as buffs.FIRE_NEAR
EVERY = 1.0           # READ DR_Campfire state 29: SecondsPerUpdate 1
SIGN = "fire"


def wanted() -> bool:
    return switches.on("ALTA_SCENERY_LIFE")


def fires_of(name: str, middle: tuple, turn: float) -> list[tuple[float, float]]:
    """Where the fire places of this kind of camp are, turned as camp_scenery.build turns them (READ its CAMPS)."""
    from . import camp_scenery
    row = camp_scenery.CAMPS.get(name)
    if row is None:
        return []
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return [(middle[0] + x * c - y * s, middle[1] + x * s + y * c)
            for mesh, x, y, _yaw in row[2] if mesh == camp_scenery.FIRE]


class SceneryLife:
    """give and take are buffs.give and buffs.take (or stand-ins); where() -> the player's place or None."""

    def __init__(self, where, give=None, take=None) -> None:
        self.where = where
        if give is None or take is None:
            from . import buffs
            give, take = give or buffs.give, take or buffs.take
        self.give, self.take = give, take
        self.fires: dict = {}            # the camp's own name or number -> [(x, y)]
        self.warm = False                # the sign is ours at the moment
        self.wait = 0.0

    def camp(self, key, name: str, middle: tuple, turn: float) -> int:
        """A camp was built -> how many fire places it has. Call after camp_scenery.build with the same values."""
        places = fires_of(name, middle, turn)
        if places:
            self.fires[key] = places
        return len(places)

    def fire(self, key, x: float, y: float) -> None:
        """Any other fire that burns without being a campfire of the player."""
        self.fires.setdefault(key, []).append((float(x), float(y)))

    def gone(self, key) -> None:
        self.fires.pop(key, None)

    def near(self) -> bool:
        place = self.where()
        if place is None:
            return False
        return any(math.dist(one, place[:2]) <= NEAR for places in self.fires.values() for one in places)

    def step(self, dt: float) -> None:
        self.wait -= dt
        if self.wait > 0:
            return
        self.wait = EVERY
        try:
            near = self.near()
            if near and not self.warm:
                self.warm = bool(self.give(SIGN, None))      # False: the signs are off, try again next second
            elif not near and self.warm:
                self.take(SIGN)
                self.warm = False
        except Exception as ex:  # noqa: BLE001 - scenery never stops the world
            log.info("[SCENERY] %s", ex)

    def left(self) -> None:
        """The player left the world: the sign is not ours any more."""
        if self.warm:
            try:
                self.take(SIGN)
            except Exception as ex:  # noqa: BLE001
                log.info("[SCENERY] %s", ex)
        self.warm, self.wait = False, 0.0

    def status(self) -> str:
        count = sum(len(p) for p in self.fires.values())
        return f"scenery: {count} fire places in {len(self.fires)} camps, by a fire: {'yes' if self.warm else 'no'}"


def from_env(where, give=None, take=None) -> "SceneryLife | None":
    return SceneryLife(where, give, take) if wanted() else None
