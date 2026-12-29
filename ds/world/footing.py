"""Animals stand on the ground with all four feet, and lie on it when they are dead (ALTA_ANIMAL_GROUND=1, off without it).

Why some of them did not (MEASURED 24 December 2026, emulator_out/swarm5/animals/NOTES.md):
- On a slope the body was sent level. A deer's feet are 1 m apart, a bison's 2 m: on 15 degrees (half of the land is steeper than 10) its
  hind feet stood 14 to 27 units under the ground and its front feet as much above it. Now it is turned with the ground, uphill
  and downhill whole, to the side by half (a living one bends its legs there).
  NOT shown to be the reason for the one wild animal of the owner's session (antelope, run 20261224-011759): it was sent at the
  map's own height, mostly on ground of 1 to 4 degrees. What the owner saw there is not known.
- The game's hills are rounder than straight lines between the points of its height map, 8 metres apart. `fine` bends them. With
  ALTA_FINE_GROUND (terrain.py) the land knows every metre itself: then `fine` asks it, and bends nothing.
- An owned horse or a placed animal got the height of the map, also where a settlement has built its ground higher or lower. What puts
  an animal somewhere says how high the ground is there; that difference stays with it (`lift`), and fades away over 15 metres.
- Only deer and elk have a clip for falling; all others were taken away when they died. The original lets the game's physics drop
  them, which a server cannot reckon out. Here they tip over on their side within 0.6 seconds, in the pose the original's fall begins with
  (READ: the clip of the kind's own animation graph, data/animal_falls.json) and lie along the slope.
The origin of every kind's body is at its feet (MEASURED: the lowest bone of 21 kinds in 7 clips is 0 to 9 units above it).

Not to be had: the game's own ground is worked out from voxels, with small bumps the height map does not know. MEASURED against 7,900 trees,
rocks and sticks the game itself put on its ground: half within 6 units of `fine`, nine of ten within 25 (of the bent 8 m map).
MEASURED 29 December 2026 against the player's feet (tools/ground_check.py): the bend helps the middle (6.6 to 4.1) and is worse on the
beach (worst 5.2 to 14.6); with the 1 m ground they are 0.1 and 0.9."""
from __future__ import annotations

import json
import logging
import math
import os
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.footing")

FALLS_FILE = Path(__file__).resolve().parents[2] / "data" / "animal_falls.json"      # emulator_out/swarm5/animals/make_falls.py
MOST = 40.0                              # OURS: degrees; more than that is an edge between two things, not a slope
SIDEWAYS = 0.5                           # OURS: so much of a slope across its way a living one leans with
NEAR = 60.0                              # OURS: how far to each side the ground under a lying body is looked at
FADES = 1_500.0                          # OURS: units from there on the map's height counts again, from half of them on more and more
TRUSTED = 400.0                          # OURS: a told height farther than that from the map's is a mistake or a tower
_falls: dict | None = None


def enabled() -> bool:
    return switches.on("ALTA_ANIMAL_GROUND")


def fall_of(creature: dict | None) -> dict | None:
    """How a kind without a falling clip lies down: {"clip", "seconds", "tip" in degrees, "lift"}, with "plays" when the clip itself
    lays it down (the bat); None: not known."""
    global _falls
    if _falls is None:
        try:
            _falls = json.loads(FALLS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError) as ex:
            log.warning("no poses for dead animals: %s: %s", type(ex).__name__, ex)
            _falls = {}
    from . import animals
    if not enabled() or not creature:
        return None
    return _falls.get("horse" if animals.body_of(creature) == "horse" else creature.get("graph"))


# --- the height ---------------------------------------------------------------------------
def fine(land, x: float, y: float) -> float | None:
    """The height there: of the land's own metres where it has them (terrain.FineTerrain), else with a curve through the points of the
    8 m map (Catmull-Rom) instead of straight lines; `land`: terrain.Terrain."""
    metre = getattr(land, "metre", None)
    if metre is not None and (z := metre(x, y)) is not None:
        return z
    u, v = (x - land.x0) / land.cell, (y - land.y0) / land.cell
    i, j = math.floor(u), math.floor(v)
    if not (1 <= i < land.width - 2 and 1 <= j < land.height - 2):
        return land.at(x, y)
    a, b, cells = u - i, v - j, land._cells
    ways = _weights(a)
    total = 0.0
    for n, w in enumerate(_weights(b)):
        k = (j - 1 + n) * land.width + i - 1
        total += w * sum(p * c for p, c in zip(ways, cells[k:k + 4]))
    return land._low + land._step * total


def _weights(t: float) -> tuple:
    return (0.5 * t * (-1.0 + t * (2.0 - t)), 1.0 + 0.5 * t * t * (3.0 * t - 5.0),
            0.5 * t * (1.0 + t * (4.0 - 3.0 * t)), 0.5 * t * t * (t - 1.0))


def height(ground, x: float, y: float) -> float:
    """`ground`: what an animals.Animal walks on. A whole map (also behind settled.Wilds) is read finely, anything else as it is."""
    land = getattr(ground, "_ground", ground)
    if hasattr(land, "_cells"):
        z = fine(land, x, y)
        return 0.0 if z is None else z
    return ground(x, y)


def lift_of(ground, place) -> tuple | None:
    """Somebody put an animal at this height. ((x, y), how much higher than the map that is), or None when the map says the same."""
    above = place[2] - height(ground, place[0], place[1])
    if abs(place[2] - ground(place[0], place[1])) < 2.0 or abs(above) < 2.0 or abs(above) > TRUSTED:
        return None
    return (place[0], place[1]), above


def beside(owner, x: float, y: float) -> tuple:
    """A place next to somebody who stands at `owner`: as much above the map as he is, not at his height, which is wrong on a slope."""
    from .terrain import land
    ground = land() if enabled() else None
    if ground is None or ground.at(x, y) is None or ground.at(owner[0], owner[1]) is None:
        return x, y, owner[2]
    above = owner[2] - fine(ground, owner[0], owner[1])
    return x, y, fine(ground, x, y) + (above if abs(above) <= TRUSTED else 0.0)


def level(mover, x: float, y: float) -> float:
    """The height of the ground under an animal there."""
    z, lift = height(mover.ground, x, y), getattr(mover, "lift", None)
    if lift:
        z += lift[1] * min(1.0, max(0.0, (FADES - math.dist(lift[0], (x, y))) / (FADES / 2)))
    return z


# --- the turn -----------------------------------------------------------------------------
def _feet(mover) -> tuple[float, float]:
    """(how far ahead of its place its hind legs are, and its front legs), as it is drawn."""
    trunk = ((mover.gait.get("shape") or {}).get("trunk")) if mover.gait else None
    if trunk:
        back, front = trunk[0][0], trunk[-1][0]
    else:
        c = mover.creature or {}
        back, front = 0.6 * (c.get("bounds_min") or (-20.0,))[0], 0.6 * (c.get("bounds_max") or (20.0,))[0]
    if front - back < 10.0:
        back, front = -10.0, 10.0
    return back * mover.size, front * mover.size


def _clamp(v: float) -> float:
    return min(MOST, max(-MOST, v))


def stand(mover, x: float, y: float, yaw: float) -> tuple:
    """((x, y, z), (pitch, yaw, roll)) of a living one: hind and front feet are both on the ground."""
    a = math.radians(yaw)
    c, s = math.cos(a), math.sin(a)
    back, front = _feet(mover)
    zb, zf = level(mover, x + back * c, y + back * s), level(mover, x + front * c, y + front * s)
    up = (zf - zb) / (front - back)
    pitch = _clamp(math.degrees(math.atan(up)))
    wide = 0.25 * (front - back)
    right, left = level(mover, x - wide * s, y + wide * c), level(mover, x + wide * s, y - wide * c)
    roll = -_clamp(math.degrees(math.atan((right - left) / (2 * wide)))) * SIDEWAYS        # ground that rises to its right lifts its right side
    return (x, y, zb - back * math.tan(math.radians(pitch))), (pitch, yaw, roll)


def lie(mover, x: float, y: float, yaw: float, tip: float, lift: float, share: float = 1.0) -> tuple:
    """((x, y, z), (pitch, yaw, roll)) of a dead one that has fallen over to its right side by `share` of `tip` degrees. `lift`: how thick it is on
    that side."""
    dx = (level(mover, x + NEAR, y) - level(mover, x - NEAR, y)) / (2 * NEAR)
    dy = (level(mover, x, y + NEAR) - level(mover, x, y - NEAR)) / (2 * NEAR)
    steep, most = math.hypot(dx, dy), math.tan(math.radians(MOST))
    if steep > most:
        dx, dy = dx * most / steep, dy * most / steep
    n = _unit((-dx, -dy, 1.0))
    a = math.radians(yaw)
    ahead = _unit((math.cos(a), math.sin(a), dx * math.cos(a) + dy * math.sin(a)))
    right = _cross(n, ahead)                                               # the game's axes are left-handed: up x ahead = right
    r = math.radians(tip * share)
    z = level(mover, x, y)
    side = [math.cos(r) * p - math.sin(r) * q for p, q in zip(right, n)]
    over = [math.cos(r) * q + math.sin(r) * p for p, q in zip(right, n)]
    rise = lift * mover.size * math.sin(r)
    pitch = math.degrees(math.atan2(ahead[2], math.hypot(ahead[0], ahead[1])))
    return (x + n[0] * rise, y + n[1] * rise, z + n[2] * rise), (pitch, yaw, math.degrees(math.atan2(-side[2], over[2])))


def _unit(v) -> tuple:
    n = math.sqrt(sum(a * a for a in v))
    return tuple(a / n for a in v)


def _cross(a, b) -> tuple:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def axes(rotation) -> tuple:
    """(ahead, right, up) of a (pitch, yaw, roll) in degrees, as the game has it (FRotationMatrix)."""
    (sp, sy, sr), (cp, cy, cr) = ([f(math.radians(v)) for v in rotation] for f in (math.sin, math.cos))
    return ((cp * cy, cp * sy, sp), (sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp),
            (-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp))


def of(mover, place, yaw: float, frame: int) -> tuple:
    """(place, rotation) to send for an animals.Animal that is there at this frame."""
    if not mover.dead or frame < mover._fallen[0]:
        return stand(mover, place[0], place[1], yaw)
    since = (frame - mover._fallen[0]) * 0.016
    fall = mover.tips
    if fall is None:                                     # its own clip lays it down: only the slope comes under it meanwhile
        (x, y, z), (pitch, _, roll) = lie(mover, place[0], place[1], yaw, 0.0, 0.0)
        share = min(1.0, since / 1.0)
        a, b = stand(mover, place[0], place[1], yaw)
        return (tuple(p + (q - p) * share for p, q in zip(a, (x, y, z))), (b[0] + (pitch - b[0]) * share, yaw, b[2] + (roll - b[2]) * share))
    seconds = fall["seconds"]
    return lie(mover, place[0], place[1], yaw, fall["tip"], fall["lift"], min(1.0, since / seconds) ** 2)
