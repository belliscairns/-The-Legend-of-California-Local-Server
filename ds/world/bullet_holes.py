"""What a bullet does to the wall it meets: the game's own effect for wood, stone and earth, with its hole
(swarm 13 round 2, 25 December 2026). OFF BY DEFAULT. NOT SEEN in the game.

  ALTA_BULLET_HOLES=1             every shot of the player that meets no living thing: at a trunk, a house, a built wall or door,
                                  a rock, the ground. Trunks, rocks and houses need ALTA_COVER; without it only walls, doors, ground
  ALTA_BULLET_HOLES=wood,stone    only at these; "ground" is the third word

THE FORM is the one-time effect of chips.py and seedlings.py (recipe DR_OutroVFX, script 2530, remote action 1): SEEN in run
052704. New are only the numbers of the effects, which are announced: the game's dictionary has none of them.
READ:
- DR_Component_BasicProjectile, part Proxy1 [6][7]: where a projectile ends, the game shows, turned along the wall's normal, the
  effect of the surface: GetSurfaceResponseValue(SurfaceType, ProjectileEffect_Light) for an arrow, ..._Medium for everything else.
- The effects are in the game's list of names (emulator_out/swarm4/game-side/05/names.txt): VFX/Particles/Material/NS_Bul_Imp_Wood,
  _Stone, _StoneGravel, _Dirt, _Sand, _Metal, and each with _Bow. Beside them VFX/DecalSystem/NDC_ImpactDecal.
INFERRED: which surface has which effect (from the names; the table AltaSurfaceResponse was not read); that the hole comes with
the effect (NDC_ImpactDecal is a channel into which an effect writes a decal) and stays as long as the game keeps it.
NOT USED: the materials MI_Decal_BulletHoles_Plaster and _Wood: no script names them, they belong to the ready-made houses, and no
script with a recorded layout draws a decal of a material we choose (DR_AttachImpactEffect and DR_SingleBloodEffect would, but
their layouts were never recorded).
OURS: the wall's normal. A trunk and a rock are taken as round, the ground as level, a house, a wall and a door as facing the shooter.
How exact the place is: as exact as cover.py knows it. A hole that hangs a hand's breadth before the bark shows no decal.
Of a shotgun only the middle. With ALTA_TRACER=impact the older puff comes too: leave that word out to judge this one.
Numbers: entities 14480 to 14482 (three, so that quick shots do not wait for each other); announced 32240 to 32245.
Hook: own_shot.fired (every shot of the player). Nothing is saved."""
from __future__ import annotations

import logging
import math
from types import SimpleNamespace

from . import still_piece
from .. import switches

log = logging.getLogger("ds.bullet_holes")

SWITCH, WORDS = "ALTA_BULLET_HOLES", ("wood", "stone", "ground")
ENTITIES = (14480, 14481, 14482)
SCRIPT, MEMBERS, EFFECT = 2530, 5, 4                     # DR_OutroVFX in Remote form, Effect is member 4 (chips.py)
_FX = "/Game/Alta/VFX/Particles/Material/NS_Bul_Imp_"
EFFECTS = {("wood", False): (32240, _FX + "Wood"), ("wood", True): (32241, _FX + "Wood_Bow"),
           ("stone", False): (32242, _FX + "Stone"), ("stone", True): (32243, _FX + "Stone_Bow"),
           ("ground", False): (32244, _FX + "Dirt"), ("ground", True): (32245, _FX + "Dirt_Bow")}
OF_COVER = {"trees": "wood", "houses": "wood", "rocks": "stone"}
PIECE = 1_000.0                                          # the way is looked at in pieces this long, at most 40
MOVES = 0.15                                             # OURS, as chips.MOVES: moved there so long before it is told


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    return frozenset(WORDS) if switches.is_on(said) else frozenset(w.strip() for w in said.split(",")) & frozenset(WORDS)


def turned(normal) -> tuple:
    """(pitch, yaw) in degrees of the way the wall faces."""
    x, y, z = normal
    return math.degrees(math.atan2(z, math.hypot(x, y))), math.degrees(math.atan2(y, x)) if x or y else 0.0


def meets(combat, way) -> tuple | None:
    """(seconds, "wood" / "stone" / "ground", the way the wall faces) where this flight (tracer.Flight) ends; None: in somebody, or
    in the sky."""
    from .tracer import FAR
    if way.hit is not None:
        return None
    back = (-way.ahead[0], -way.ahead[1], 0.0) if way.ahead[0] or way.ahead[1] else (0.0, 0.0, 1.0)
    ends, server = way.seconds, getattr(combat, "holes_server", None)
    built, doors = getattr(server, "built_walls", None), getattr(combat.world, "doors", None)
    if built is not None or doors is not None:
        from .doors import _cross
        pieces = min(40, max(1, math.ceil(ends * way.speed / PIECE)))
        for n in range(pieces):                          # in pieces: the way bends
            a, b, best = way.at(ends * n / pieces), way.at(ends * (n + 1) / pieces), None
            met = built.met(a, b) if built is not None else None
            if met is not None:
                best = met[0]
            door = doors.blocks(a, b) if doors is not None else None
            if door is not None:
                far = _cross(a, b, *door.leaf(0.0))
                best = far if best is None else min(best, far)
            if best is not None:
                return ends * (n + best) / pieces, "wood", back
    end = way.at(ends)
    if way.cover is not None:
        kind, thing = way.cover
        if thing is not None:                            # a trunk or a rock: round
            out = end[0] - thing.x, end[1] - thing.y, 0.0
            back = out if out[0] or out[1] else back
        return ends, OF_COVER.get(kind, "wood"), back
    if ends >= FAR / way.speed:
        return None
    return ends, "ground", (0.0, 0.0, 1.0)


class Holes:
    """The helpers of one join: made at the first shot, each moved to where it is needed, told once."""

    def __init__(self, world) -> None:
        self.world, self.producer, self.on = world, world.producer, words()
        self.looks = [SimpleNamespace(world=world, pitch=0.0, yaw=0.0) for _ in ENTITIES]
        self.spots = [(0.0, 0.0, 0.0) for _ in ENTITIES]
        self.guns: list = []
        self.turn, self.failed = 0, False
        self.told: list = []                             # the last ones: (which, number, where, (pitch, yaw))

    def _make(self) -> None:
        from . import own_shot
        for n, entity in enumerate(ENTITIES):
            part = own_shot.PARTS["flash"][0], SCRIPT, MEMBERS, EFFECT, entity
            self.guns.append(own_shot.make(self.looks[n], {"hole": part}, lambda n=n: self.spots[n])["hole"])

    def shot(self, combat, key: str) -> None:
        from .tracer import flight
        from .weapons import WEAPONS
        shot = combat.shot_of(key)
        if shot is None or self.world.player is None or self.failed or self.world.producer is not self.producer:
            return
        way = flight(combat, shot)
        end = meets(combat, way)
        if end is None or end[1] not in self.on:
            return
        seconds, surface, normal = end
        number = still_piece.announce(*EFFECTS[surface, key in WEAPONS and WEAPONS[key].word == "Bow"])
        if number is None:
            return
        first = not self.guns
        if first:
            try:
                self._make()
            except Exception as ex:  # noqa: BLE001 - a shot without a hole is still a shot
                log.warning("[HOLES] none: %s: %s", type(ex).__name__, ex)
                self.failed = True
                return
        n, self.turn = self.turn, (self.turn + 1) % len(self.guns)
        self.spots[n] = where = way.at(seconds)
        self.looks[n].pitch, self.looks[n].yaw = look = turned(normal)

        def tell() -> None:
            from .inventory import AssetRef
            if self.world.producer is not self.producer or self.spots[n] != where:
                return                                   # another join, or a later shot has it
            self.guns[n].values[EFFECT] = AssetRef(number)
            self.guns[n].fire(max(1, self.world.producer.frame_index + 1), 0, 0, 0.0)
            self.told = [*self.told[-9:], (surface, number, where, look)]
        from . import own_shot
        self.world.at(self.world.clock + max(MOVES, seconds), lambda: own_shot.when_there(
            self.world, [ENTITIES[n]], tell, "the hole of " + key))


_now: Holes | None = None


def fired(combat, key: str) -> None:
    """HOOK own_shot.fired, for every shot of the player. Never raises."""
    me = _now
    if me is None or me.world is not combat.world:
        return
    try:
        me.shot(combat, key)
    except Exception as ex:  # noqa: BLE001
        log.warning("[HOLES] %s: %s", type(ex).__name__, ex)


def joined(server) -> Holes | None:
    """HOOK ds/server.py _join_windows, by name. None without the switch."""
    global _now
    _now = None
    for number, path in EFFECTS.values():
        still_piece.forget(number, path)                 # those of the join before: announced again when they are used
    if not words() or getattr(server, "world", None) is None or getattr(server, "combat", None) is None:
        return None
    server.combat.holes_server = server
    _now = Holes(server.world)
    log.info("[HOLES] bullets mark: %s", ", ".join(sorted(_now.on)))
    return _now
