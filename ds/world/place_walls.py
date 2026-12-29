"""Bandits do not stand in a wreck's walls, and do not shoot through walls (26 December 2026). OURS, NOT SEEN in the game: offline tests only.

  ALTA_PLACE_WALLS=1      off without it: not a byte is different. Needs ALTA_HIDEOUTS (where they stand) and ALTA_COVER (what stops shots)

The owner's bug 1 of 26 December: "bandits spawning stuck and shooting through all walls and objects", at the S.S. Pyrrhic Victory. CAUSE
(the session's log): a wreck (ShipwreckC) is one of the 33 kinds of places whose ground and walls the server does not know
(settlement_ground.py). hideouts.py had to fill up its men there, knew no ground, and put one at a place for a chest: on a shelf of the
wreck, 3 m up. Nobody walks where the ground is not known, so he stood there for good; and since no wall was known either, both men hit
the owner through the hull. In the places that ARE known, a house stopped a shot only with nobody in it or right beside it.

With data/settlement_walls.bin there nothing of this is guessed any more: this switch then gives everybody, the player too, the real walls of each
settlement (true_walls.py, 27 December 2026, the owner's bug 55), and the two guesses below are for a place that file lacks.

What this does, for bandits only (the player's own shots are not touched: a server that guesses walls must not eat the player's bullets):
  * where they stand: in a place without known ground the men who are missing stand outside, on the open land round it (RING from the middle,
    beyond what counts as the place), where they can walk. The game's own spots for its people are kept
  * a place without known walls: the game's own spots there (people, chests, fires, doors) say how far it reaches: the smallest shape round
    them, MARGIN wider. A look or a shot that goes through more than THROUGH of it is stopped. Two who are both inside see each other only
    when they are near (NEAR) and on one floor (FLOOR)
  * a known house: DEEP metres of it between the two stop a look and a shot also when one of them is inside. Both in one house: nothing
The true walls of the 33 kinds are in the game's files (LHCD_<name>.uasset): place_ground.py reads them (ALTA_PLACE_GROUND), and where it knows a
place nothing is guessed here."""
from __future__ import annotations

import logging
import math
import random

from .. import switches
from . import hooks, true_walls

log = logging.getLogger("ds.place_walls")

SWITCH = "ALTA_PLACE_WALLS"
RING = (2_900.0, 3_600.0)                    # OURS: from the middle; settlement_ground.UNKNOWN (20 m to each side) begins to be walked on at 28.3 m
APART = 300.0                                # OURS: between two of them
MARGIN, THROUGH = 150.0, 250.0               # OURS: units round the known spots; so much of the place in the way is a wall
NEAR, FLOOR = 700.0, 200.0                   # OURS: both inside
DEEP = 400.0                                 # OURS: of a known house, with one of the two in it
PIECE = 50.0
_shapes: dict = {}


def on() -> bool:
    return switches.on(SWITCH)


# --- the shape of a place whose walls are not known ---
def _hull(points: list) -> list:
    """The smallest shape round these points, against the clock."""
    rows = sorted(set(points))
    if len(rows) < 3:
        return rows

    def half(some):
        out = []
        for p in some:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]
    return half(rows) + half(rows[::-1])


def shape(kind: str) -> list:
    """The corners, from the middle of the place; [] when hardly a spot of it is known."""
    if kind not in _shapes:
        from . import settlement_floors, town_chests, townsfolk
        spots = [row[:2] for row in settlement_floors.spots(kind)]
        for rows in (townsfolk.layouts().get(kind) or {}, town_chests.layouts().get(kind) or {}):
            spots += [tuple(p[:2]) for name, some in rows.items() if isinstance(some, list) and name not in ("horses", "snipers", "patrol")
                      for p in some if isinstance(p, (list, tuple)) and len(p) >= 3 and all(isinstance(v, (int, float)) for v in p[:3])]
        spots = [(float(x), float(y)) for x, y in spots]
        round_it = [(x + MARGIN * math.cos(a), y + MARGIN * math.sin(a)) for x, y in spots for a in (n * math.tau / 8 for n in range(8))]
        _shapes[kind] = _hull(round_it) if len(spots) >= 3 else []
    return _shapes[kind]


def _inside(corners: list, x: float, y: float) -> bool:
    return len(corners) > 2 and all((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) >= 0
                                    for a, b in zip(corners, corners[1:] + corners[:1]))


def _places(land, a, b) -> list:
    """Every place without known walls near the way a-b: (kind, x, y, cos, sin)."""
    from . import settlement_ground
    found = {}
    n = max(1, math.ceil(math.dist(a[:2], b[:2]) / 5_000.0))
    for k in range(n + 1):
        x, y = a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n
        for name, ox, oy, _oz, c, s, _reach in land._squares.get((math.floor(x / settlement_ground.GRID), math.floor(y / settlement_ground.GRID)), ()):
            row = settlement_ground.kind(name)
            if (row is None or hasattr(row, "partial") and not hasattr(row, "tops")) and not true_walls.covers(ox, oy):
                # a kind with `tops`: place_ground.py knows its walls
                found[name, ox, oy] = c, s
    return [(name, x, y, *turned) for (name, x, y), turned in found.items()]


def between(a, b) -> bool:
    """Is a wall between a and b, as far as this file can tell?"""
    from . import settlement_ground
    land = settlement_ground.ground()
    size = math.dist(a, b)
    if not hasattr(land, "_squares") or size < 1.0:
        return False
    steps = max(1, math.ceil(size / PIECE))
    way = [tuple(p + (q - p) * n / steps for p, q in zip(a, b)) for n in range(steps + 1)]
    for name, ox, oy, c, s in _places(land, a, b):
        corners = shape(name)
        if len(corners) < 3:
            continue
        own = [((x - ox) * c + (y - oy) * s, (y - oy) * c - (x - ox) * s) for x, y, _ in way]
        there = [_inside(corners, *p) for p in own]
        if there[0] and there[-1]:
            if size > NEAR or abs(a[2] - b[2]) > FLOOR:
                return True
        elif sum(there) * size / len(there) > THROUGH:
            return True
    if true_walls.whole(a, b):
        return False
    from . import place_ground                           # ALTA_PLACE_GROUND=thin
    return _house(land, way, size) or place_ground.between(land, a, b)


def _house(land, way: list, size: float) -> bool:
    """DEEP of a known house in one piece, with one of the two in it at most (cover.py has the one with nobody in it)."""
    from . import settlement_ground
    from .cover import ROOF
    built = []
    for x, y, z in way:
        there = land._inside(x, y)
        built.append(there is not None and there[0] is not None and settlement_ground.solid(*there[:3]) and not true_walls.covers(x, y)
                     and (z - there[3] < there[0].top(there[1], there[2]) if hasattr(there[0], "tops") else z - (land.at(x, y) or z) < ROOF))
    if all(built):
        return False
    piece, since = size / len(way), 0
    for one in built:
        since = since + 1 if one else 0
        if since * piece >= DEEP:
            return True
    return False


# --- where the missing men of a hideout stand ---
def outside(place, missing: int, seed: str, free) -> list:
    """[(place, yaw)]: on the open land round a place whose ground is not known. [] without the switch, or when it is known."""
    from . import settlement_ground, terrain, true_ground
    if not on():
        return []
    row, land, ground = settlement_ground.kind(place.kind), terrain.land(), settlement_ground.ground()
    if land is None or (row is not None and not hasattr(row, "partial")) or not hasattr(ground, "usable"):
        return []
    known, out = true_ground.of(land) if true_ground.on() else None, []
    rng = random.Random(f"{seed} outside {place.key}")
    for _ in range(400):
        if len(out) == missing:
            break
        a, r = rng.uniform(0.0, math.tau), rng.uniform(*RING)
        x, y = place.at[0] + r * math.cos(a), place.at[1] + r * math.sin(a)
        if (free((x, y)) and all(math.dist((x, y), one[0][:2]) >= APART for one in out)
                and all(ground.usable(x + dx, y + dy) for dx, dy in ((0, 0), (200, 0), (-200, 0), (0, 200), (0, -200)))):
            z = known.at(x, y) if known is not None else ground(x, y)
            out.append(((x, y, z), (math.degrees(a) + rng.uniform(-40.0, 40.0) + 180.0) % 360.0 - 180.0))
    return out


# --- the hooks ---
def sees(go, mind, feet):
    """Around bandits.sees, before cover.py's: nobody sees through a wall."""
    seen = go(mind, feet)
    try:
        if seen and on():
            from .bandits import EYE
            return not between(mind.eye(), (feet[0], feet[1], feet[2] + EYE))
    except Exception as ex:  # noqa: BLE001 - the fight goes on
        log.warning("[COVER] a look at a place's walls failed: %s: %s", type(ex).__name__, ex)
    return seen


def trace(go, start, direction, shot, targets):
    """Around combat.trace: a shot AT THE PLAYER (number 0) ends in a wall."""
    found = go(start, direction, shot, targets)
    try:
        hit = found[0]
        if hit is None or not on() or [row[0] for row in targets] != [0]:
            return found
        feet = targets[0][1]
        from .bandits import CHEST
        if between(start, (feet[0], feet[1], feet[2] + CHEST)):
            log.info("[COVER] a bandit's shot stops at a wall")
            return None, found[1]
    except Exception as ex:  # noqa: BLE001
        log.warning("[COVER] a bandit's shot was not looked at: %s: %s", type(ex).__name__, ex)
    return found


def hook(combat) -> None:
    """HOOK combat.from_env, after cover.hook. Order 76: behind the trees and rocks (75)."""
    if not on():
        return
    for owner, name, fn in ((combat, "trace", trace), (getattr(combat, "bandits", None), "sees", sees)):
        if owner is not None:
            hooks.on(owner, name).add(fn, order=76, name="place walls", kind="around", replace=True)
