"""Picking your arrows up again (ALTA_ARROWS_BACK=1, off without it; swarm 13, 25 December 2026).

READ: both bows' recipes (all_DCR.txt lines 43679 and 44840) say CanRetrieveAmmo, DurationAfterImpact 600; what comes back is the
kind of arrow that was loaded (DR_Component_AttackType_BasicProjectile action 16). DR_Component_BasicProjectile states 34 to 37:
0.25 s after the hit the arrow gets DR_Component_AutoPickup, which gives it to its shooter, and nobody else, without a key: within
75 units, looked at every 0.2 s. An arrow in somebody goes where they go.

HERE: the same numbers. An arrow in the ground, a tree, a rock or a house stays to be seen until it is taken (tracer.py drew it
for 8 s; the form is the one SEEN fly and stick), MOST at a time, the oldest vanishes first but can still be taken. One that hits
somebody is not drawn on them (tracer.py cannot hang it there); it is had at their feet, also when they are dead.
Only arrows that came out of the backpack come back: with ALTA_AMMO off an arrow costs nothing, and none is given.
Leaving with arrows out there puts them in the saved backpack (persistence.py), as with a thrown tomahawk.
The arrow on the compass: arrow_marks.py (ALTA_ARROW_MARKS)."""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass

from .. import switches
from . import hooks

log = logging.getLogger("ds.arrows")

SWITCH = "ALTA_ARROWS_BACK"
BOWS = ("wooden_bow", "recurve_bow")
STAYS, FROM = 600.0, 0.25                                # READ
MOST = 6                                                 # OURS: so many drawn at once; each takes room in every message


def on() -> bool:
    return switches.on(SWITCH)


@dataclass
class Arrow:
    kind: str                                            # the item: "arrow_iron" ...
    place: tuple
    who: int | None                                      # it sticks in this one
    since: float                                         # when it hits
    number: int | None = None                            # its thing in the world


class Arrows:
    """The arrows of one player, on their combat."""

    def __init__(self, combat) -> None:
        self.combat, self.world, self.out, self.looking, self.full = combat, combat.world, [], False, False
        self.producer, self.giver = self.world.producer, None
        # 40: behind the wear (gameplay.py, 20), so a broken bow looses nothing. After the shot: tracer.py has its arrow then.
        hooks.on(combat, "fire").add(self.shot, order=40, name="arrows back", kind="after")

    def joined(self) -> None:
        """The next game is in a kept world: these arrows are in the saved backpack of the one who left."""
        for one in self.out:
            if one.number is not None:
                self.world.remove_thing(one.number)
        self.out, self.looking, self.producer = [], False, self.world.producer

    def shot(self, key: str, *_more, **_named) -> None:
        try:
            kind = getattr(self.combat.anim, "fired_ammo", "")
            shot = self.combat.shot_of(key)
            if key not in BOWS or not kind or shot is None or not on() or self.world.player is None:
                return
            from . import tracer
            way = tracer.flight(self.combat, shot)
            if way.hit is None and way.seconds >= tracer.FAR / way.speed:
                return                                   # nothing stops it: it is gone
            shown = getattr(self.combat, "tracer", None)
            number = shown.arrows[-1] if shown is not None and shown.arrows and way.hit is None and key in tracer.ARROWS else None
            self.out.append(Arrow(kind, way.at(way.seconds), way.hit, self.world.clock + way.seconds, number))
            if not self.looking:
                self.looking = True
                self.world.at(self.world.clock + 0.2, self.look)
        except Exception:  # noqa: BLE001 - the shot itself is done
            log.exception("[ARROW] an arrow cannot come back")

    def look(self) -> None:
        now, world = self.world.clock, self.world
        self.out = [one for one in self.out if now < one.since + STAYS]
        if not self.out or self.producer is not world.producer:
            self.looking = False
            return
        world.at(now + 0.2, self.look)
        if world.player is None or world.health.current <= 0 or getattr(world.health, "down", False):
            return
        from .throwing import BODY_HIGH, BODY_LOW, PICKUP
        x, y, z = self.combat.feet()
        for one in list(self.out):
            thing = world.things.get(one.who) if one.who is not None else None
            if thing is not None:
                one.place = tuple(thing.place)
            if now >= one.since + FROM and math.hypot(one.place[0] - x, one.place[1] - y) <= PICKUP and BODY_LOW <= one.place[2] - z <= BODY_HIGH:
                self.take(one)

    def take(self, one: Arrow) -> None:
        said = self.giver.try_give(one.kind, 1) if self.giver is not None else "Not given: there is no backpack"
        if said.startswith("Not given"):
            if not self.full:
                from . import red_message
                self.full = red_message.say("No room for your arrow") or True
            return
        self.full = False
        self.out.remove(one)
        shown = getattr(self.combat, "tracer", None)
        if one.number is not None and shown is not None:
            shown._away(one.number)
        log.info("[ARROW] %s is picked up again, %d still out there", one.kind, len(self.out))


# --- what the rest of the server calls ------------------------------------------------------------------------------------
def join(combat) -> None:
    """combat.from_env and Combat.joined."""
    if combat is None or not on():
        return
    if getattr(combat, "arrows_back", None) is None:
        combat.arrows_back = Arrows(combat)
    else:
        combat.arrows_back.joined()


def _of(server):
    return getattr(getattr(server, "combat", None), "arrows_back", None)


def wired(server) -> None:
    """ds/server.py, once a join, when the backpack is there."""
    if _of(server) is not None:
        _of(server).giver = getattr(server, "giver", None)


def over(server) -> None:
    """ds/server.py end_join, after the player was noted for the save: the next one finds none of them."""
    if _of(server) is not None:
        _of(server).joined()


def outside(server) -> list:
    """persistence.Keeper._outside: [(None, item, how many)] of what lies out there and is still this player's."""
    row = _of(server)
    if row is None or not on() or row.producer is not row.world.producer:
        return []
    now, have = row.world.clock, {}
    for one in row.out:
        if now < one.since + STAYS:
            have[one.kind] = have.get(one.kind, 0.0) + 1.0
    return [(None, kind, n) for kind, n in have.items()]


def stays(before: float) -> float:
    """tracer.py: how long an arrow that sticks in no one stays to be seen."""
    return STAYS if on() else before


def most(before: int) -> int:
    return MOST if on() else before
