"""A bandit shoots back at the player (ALTA_BANDIT_FIRE; off unless it is set).

A life.Life manager (the shape population.py uses: one `step(clock, x, y)` a look, every LOOK_SECONDS). For each
living, armed bandit in Simulation.things it:
  1. notices the player when they are inside the weapon's own effective range and roughly in front;
  2. turns the bandit to face the player (people.face) and keeps his alert idle (people.STANDING, the aim pose we
     already send with ALTA_PEOPLE=pose; the game ships no separate AI fire clip in data/people.json, so the shot
     itself is not a new clip);
  3. fires on the weapon's rhythm, after a first delay so the player can react;
  4. decides a hit from distance and the weapon's spread, the same geometry combat.py uses for the player's own
     guns, and a hit calls Simulation.apply_damage with the weapon's damage.

A dead bandit (Thing.health <= 0) or one in a flinch clip (combat.py set it with Stance.play, not held) does not
shoot.

Where the numbers come from:
- damage, spread and the near/far falloff: combat.SHOTS (READ: the ammo's Damage times the weapon's factor, falling
  to half between near and far). We reuse them read-only.
- rate (shots a second): weapons.WEAPONS[key].rate (READ from the recipes).
- a bandit's gun category (data/people.json "gun") -> a concrete weapon whose numbers the files hold: INFERRED
  mapping below; the numbers it points at are READ.
- first delay, the notice cone and the instant turn: INFERRED (fairness and simplicity); the game's Chase script
  waits Rand(0.8, 1.2) between actions (cc-3, 03 report) which is the order of FIRST_DELAY.

Switch: ALTA_BANDIT_FIRE=1. Off (the default) nothing is created and nothing sent today changes.
"""
from __future__ import annotations

import logging
import math
import os
import random

from . import combat, people, weapons
from .npc import FRAME_SECONDS
from .. import switches

log = logging.getLogger("ds.bandit_fire")

# A bandit's gun category -> a concrete weapon key in combat.SHOTS / weapons.WEAPONS. INFERRED; the numbers are READ.
GUN_WEAPON = {"pistol": "pistol_single_action", "carbine": "rifle_lever_action",
              "shotgun": "shotgun_pump", "bow": "wooden_bow", "named": "rifle_breech_loader"}

FIRST_DELAY = 1.0            # seconds from first seeing the player to the first shot (INFERRED; see module docstring)
NOTICE_DEGREES = 110.0       # half-angle in front within which a standing bandit notices the player (INFERRED)
TARGET_RADIUS = combat.BODY[2]      # the player torso capsule radius (READ from combat.py: BODY = (low, high, radius))


def enabled() -> bool:
    return switches.on("ALTA_BANDIT_FIRE")


def weapon_of(thing) -> str | None:
    """The concrete weapon key an armed bandit fires, or None when `thing` is not one."""
    from .spawns import RECIPES
    person = people.person_of(RECIPES[thing.key]) if thing.key in RECIPES else None
    if not person or person.get("kind") != "npc" or not person.get("gun"):
        return None
    return GUN_WEAPON.get(person["gun"])


class BanditFire:
    """The manager. One per game; `rng` is injectable so a test is repeatable."""

    def __init__(self, world, rng: random.Random | None = None) -> None:
        self.world = world
        self.rng = rng or random.Random()
        self._next_shot: dict[int, float] = {}       # bandit number -> world-clock time of its next shot

    # -- the look --
    def step(self, clock: float, x: float, y: float) -> None:
        living: set[int] = set()
        for number, thing in list(self.world.things.items()):
            key = weapon_of(thing)
            if key is None:
                continue
            living.add(number)
            if self._dead(thing) or self._flinching(thing):
                self._next_shot.pop(number, None)
                continue
            self._consider(number, thing, key, clock, (x, y))
        for gone in [n for n in self._next_shot if n not in living]:
            self._next_shot.pop(gone, None)

    def _consider(self, number: int, thing, key: str, clock: float, player_xy: tuple) -> None:
        shot = combat.SHOTS[key]
        distance = math.dist(thing.place[:2], player_xy)
        if distance > shot.far or not self._in_front(thing, player_xy):
            self._next_shot.pop(number, None)             # out of range or not facing: he forgets the player
            return
        people.face(thing, player_xy)                     # turn to look at the player (what the game shows)
        if number not in self._next_shot:                 # just noticed: the first shot waits the reaction delay
            self._next_shot[number] = clock + FIRST_DELAY
            return
        rate = weapons.WEAPONS[key].rate or 1.0
        while clock >= self._next_shot[number]:
            self._fire(thing, shot, distance)
            self._next_shot[number] += 1.0 / rate

    # -- one shot --
    def _fire(self, thing, shot, distance: float) -> None:
        offsets = self._pellet_offsets(shot)
        hits = sum(1 for frac in offsets if distance * frac <= TARGET_RADIUS)
        if not hits:
            log.info("[BANDIT] %s misses from %.1f m", people.name_of(thing.key), distance / 100.0)
            return
        amount = round(combat.damage_at(shot, distance) * hits, 1)
        hp = self.world.apply_damage(amount)
        log.info("[BANDIT] %s hits for %.0f (%d of %d), player at %.0f hp",
                 people.name_of(thing.key), amount, hits, len(offsets), hp)

    def _pellet_offsets(self, shot) -> list:
        """How far off the aim line each pellet goes, as a fraction of the distance (lateral/forward), the same
        model as combat.directions: a single bullet scatters in a square of side spread/360; a shotgun's pellets
        sit on fixed rings, so the centre ring (0 degrees) always lands and the outer rings miss at range."""
        if shot.rings:
            out: list = []
            for count, degrees in shot.rings:
                out += [math.tan(math.radians(degrees))] * count
            return out
        size = shot.spread / 360.0
        return [math.hypot(size * self.rng.uniform(-1, 1), size * self.rng.uniform(-1, 1))]

    # -- who may shoot --
    def _dead(self, thing) -> bool:
        return thing.health is not None and thing.health <= 0

    def _flinching(self, thing) -> bool:
        """He is in a one-off reaction clip (combat.py Stance.play, not held): wait until it is over."""
        stance = getattr(getattr(thing, "entity", None), "stance", None)
        plays = getattr(stance, "_plays", None)
        if not plays:
            return False
        _clip, seconds, since, stays = plays
        if stays:                                         # a held (death) pose: _dead already covers a dead one
            return False
        frame = max(1, getattr(self.world.producer, "frame_index", 1)) + getattr(self.world, "frames_ahead", 0)
        return (frame - since) * FRAME_SECONDS < seconds

    def _in_front(self, thing, player_xy: tuple) -> bool:
        entity = getattr(thing, "entity", None)
        rot = (getattr(entity, "rotation", None) or (0.0, 0.0, 0.0))
        bx, by = thing.place[:2]
        bearing = math.degrees(math.atan2(player_xy[1] - by, player_xy[0] - bx))
        diff = abs((bearing - rot[1] + 180.0) % 360.0 - 180.0)
        return diff <= NOTICE_DEGREES


def from_env(world, rng: random.Random | None = None) -> "BanditFire | None":
    """The bandit-fire manager for this game, or None when ALTA_BANDIT_FIRE is not set."""
    if not enabled():
        return None
    log.info("[BANDIT] bandits will shoot back (ALTA_BANDIT_FIRE); range/damage/rate from the weapon data")
    return BanditFire(world, rng)
