"""A horse at a gallop runs people and animals down (24 December 2026).
NOT SEEN in the game: tested offline only. Off without its switch, and then nothing here runs.

  ALTA_TRAMPLING=1         who is in the way of the ridden, galloping horse is hurt and jerks; so is the horse
  ALTA_TRAMPLING_CLIPS=1   (with it) people fall in the game's own trample clips. The clips were never sent, only others of the
                           same kind: OFF until a hidden run has shown them. Without it: the hard flinch, which was SEEN
Needs ALTA_MOUNTS=1, ALTA_HORSES=1 and ALTA_COMBAT=1. Riding itself is not drawn by the game yet (mounts.py).

READ, reader/out/DR_Horse.txt [126 to 130], [159] and its part RootScript_Trample:
  * only while IsGalloping: how fast it goes makes no difference to the damage;
  * who is hit: within 125 units of a point 100 units ahead of the horse, looked for ten times a second, in line of sight, able to
    take damage, and an ENEMY of the rider;
  * once for each time somebody comes into that circle; there is no other cooldown. Who gets out of it and in again is hit again;
  * damage 30 x strength x (1 + HorseTrait_TrampleDamageMulti); the strength curve is 1, 1.75, 2.5, 3.5, 5 for 1 to 5
    horseshoes (WIKI, 13-wiki-reference/01-animals.md: the curve itself was not read). The trait "Brute" adds 1;
  * the horse takes 20 x (a curve by the victim's full health) x (1 + HorseTrait_DamageToHorseFromTramplingMulti), and no
    saddle lessens it (IgnoreDamageReduction). WIKI: 20 for a victim of 80 health, 40 from 200 on;
  * a person gets the reaction "Knockdown"; the hit reactions of people and animals know the type "Trample"
    (DR_AIAgentCombat [101], DR_AIAgent_Quadruped_HitReact [37]), and there are clips of that name.
OURS:
  * the game reports the rider's place about four times a second, a gallop goes 260 units in that time: the way between two
    reports is searched, not only its end;
  * the curve between 80 and 200 health is a straight line, below 80 it stays 1;
  * who left the circle has to be out of it for half a second before he is hit again;
  * at least WALKS units a second: a rider who holds the gallop key against a wall runs nobody down;
  * no line of sight is asked (the server knows no walls), but nobody more than 2 m higher or lower is hit;
  * everybody the combat of this server can hurt is an enemy (shopkeepers are not among them), except one's own animals.
NOT DONE: the buff of the trait "Warhorse" (15 % faster for 30 s after a hit): the horse's speed is the game's own here;
the push of loose things around (Rigid Body Explosion); the pelt linings of a saddle, which this server's saddles do not have."""
from __future__ import annotations

import logging
import math
import os

from .. import switches

log = logging.getLogger("ds.trampling")

SWITCH, CLIPS = "ALTA_TRAMPLING", "ALTA_TRAMPLING_CLIPS"
EVERY, AHEAD, RADIUS, HIGH = 0.1, 100.0, 125.0, 200.0
DAMAGE, SELF_DAMAGE = 30.0, 20.0
STRENGTH = (1.0, 1.75, 2.5, 3.5, 5.0)
AGAIN, WALKS, FAR = 0.5, 250.0, 1500.0                   # FAR: more between two reports is no ride but another place
_H = "/Game/Alta/Animations/AI/%s/HitReacts/CLP_CHAR_AI_HitReact_%s_Trample_%s"
SECONDS = {("Bow", "Back"): 2.333, ("Bow", "Front"): 2.167, ("Pistol", "Back"): 2.333, ("Pistol", "Front"): 2.167,
           ("Rifle", "Back"): 1.833, ("Rifle", "Front"): 1.833}      # MEASURED in the game's files (swarm2/animals/tools/clip_len.py)
_now = None


def _on(name: str) -> bool:
    return switches.on(name, other=True)


def enabled() -> bool:
    return _on(SWITCH)


def self_share(full: float) -> float:
    """C_HorseStat_Trample_SelfDamage: 1 for a victim of 80 health, 2 from 200 on."""
    return 1.0 + min(1.0, max(0.0, (full - 80.0) / 120.0))


def beside(point, a, b) -> float:
    """How far a point is from the way a to b, seen from above."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    long = dx * dx + dy * dy
    t = 0.0 if long <= 0 else min(1.0, max(0.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / long))
    return math.dist(point[:2], (a[0] + t * dx, a[1] + t * dy))


class Trampling:
    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.inside: dict[int, float] = {}               # number -> when it was last in the way
        self.count = 0                                   # READ: TrampleCount
        self._last = None                                # (place, clock) of the report before
        self.world.at(self.world.clock + EVERY, self._look)

    def _look(self) -> None:
        if _now is not self:
            return                                       # a later join has its own
        self.world.at(self.world.clock + EVERY, self._look)
        try:
            self.look()
        except Exception:  # noqa: BLE001 - the ride goes on
            log.exception("[TRAMPLE] a look was left out")

    def look(self) -> None:
        riding, combat, player = getattr(self.server, "riding", None), getattr(self.server, "combat", None), self.world.player
        stable, now = getattr(riding, "stable", None), self.world.clock
        if (player is None or combat is None or stable is None or stable.animal is None or riding.state != "Ride" or riding.gait != "gallop"):
            self._last = None
            self.inside.clear()
            return
        here, last = tuple(player.position), self._last
        if last is None:
            self._last = (here, now)
            return
        went = math.dist(here[:2], last[0][:2])
        if went < 1.0 and now - last[1] < 1.0:           # no new report yet
            return
        self._last = (here, now)
        if went > FAR or went < WALKS * (now - last[1]):
            return
        way = ((here[0] - last[0][0]) / went, (here[1] - last[0][1]) / went)
        a, b = ((p[0] + AHEAD * way[0], p[1] + AHEAD * way[1]) for p in (last[0], here))
        hit = {}
        for number, foot, *_ in combat.targets():        # an animal is there once for each part of its body
            if number != stable.number and abs(foot[2] - here[2]) <= HIGH and beside(foot, a, b) <= RADIUS:
                hit.setdefault(number, foot)
        self.inside = {n: t for n, t in self.inside.items() if n in hit or now - t < AGAIN}
        for number in hit:
            new = number not in self.inside
            self.inside[number] = now
            if new and stable.animal is not None and stable.animal.alive:
                self.trample(number, (*way, 0.0), combat, stable)

    def trample(self, number: int, direction: tuple, combat, stable) -> None:
        thing = self.world.things.get(number)
        full = combat.full_health(thing)
        if full <= 0:
            return
        strength = STRENGTH[min(5, max(1, int(stable.animal.stats.get("strength", 1)))) - 1]
        damage = DAMAGE * strength * (1.0 + stable.gear_stat("HorseTrait_TrampleDamageMulti"))
        kept = getattr(combat, "last_weapon", ""), getattr(combat, "kill_facts", None)
        combat.last_weapon, combat.kill_facts = "", {"damage_type": "Trample", "mounted": True}      # for the "kill" event
        try:
            struck = combat.strike(number, combat._felt(number, damage), direction=direction, jerks=False)
        finally:
            combat.last_weapon, combat.kill_facts = kept
        if not struck:
            return
        self.count += 1
        if number not in combat.dead and not combat._is_creature(thing):
            self._down(thing, direction, combat)
        own = SELF_DAMAGE * self_share(full) * max(0.0, 1.0 + stable.gear_stat("HorseTrait_DamageToHorseFromTramplingMulti"))
        log.info("[TRAMPLE] %s (entity %d): %.0f damage; the horse takes %.0f", thing.key, number, damage, own)
        if own > 0:
            stable.hurt(own, whole=True)

    def _down(self, thing, direction, combat) -> None:
        """He is knocked down, or jerks hard, and does not shoot for as long."""
        from . import people
        from .combat import FLINCHES
        from .spawns import RECIPES
        stance = people.person_of(RECIPES[thing.key])["stance"]
        yaw = math.radians((thing.entity.rotation or (0.0, 0.0, 0.0))[1])
        behind = direction[0] * math.cos(yaw) + direction[1] * math.sin(yaw) > 0
        kind = {"pistol": "Pistol", "bow": "Bow"}.get(stance, "Rifle")
        from . import floored                            # ALTA_FLOORED=horse: he lies there, and gets up
        if not _on(CLIPS) and floored.knock(combat, thing, "horse"):
            return
        if _on(CLIPS):
            side = "Back" if behind else "Front"
            clip = _H % (kind, kind, side), SECONDS[kind, side]
        else:
            clip = FLINCHES[stance][2 if behind else 1][0]
        combat._play(thing, clip)
        if combat.bandits:
            combat.bandits.hurt(thing.number, clip[1])


def joined(server) -> Trampling | None:
    """For ds/server.py, by name, after the combat and the horse are made."""
    global _now
    _now = None
    if not enabled():
        return None
    if getattr(server, "riding", None) is None or getattr(server, "combat", None) is None:
        log.warning("[TRAMPLE] off: it needs ALTA_HORSES, ALTA_MOUNTS and ALTA_COMBAT")
        return None
    _now = Trampling(server)
    log.info("[TRAMPLE] on: a galloping horse runs down who is in its way; the clips are %s", "sent (NEVER SEEN)" if _on(CLIPS) else "the usual ones")
    return _now
