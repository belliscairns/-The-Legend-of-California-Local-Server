"""Berg's Mighty Pick thrown (ALTA_THROW_PICK=1, off without it; needs ALTA_THROW and, for the pick itself, ALTA_WEAPON_MORE;
swarm 13, 25 December 2026).

READ all_DCR.txt 41674 (DCR_Tool_Pickaxe_Legendary_Thrown, on DR_PlayerWeapon_Throwable): with the aim button held a click throws it
in the place of the swing: 200 damage, speed 2000, half from 100 m on, it turns 540 degrees a second, sticks and stays 600 s.
READ DR_Tool_PickAxe_Legendary_Thrown: where it lands it charges for 2 s, during which it cannot be taken, and then bursts: every
enemy within 300 units of a point 100 above it takes its throwing damage again, and the pick loses 5 durability; then not again
for 30 s. It also breaks the ground round it: NOT DONE, the digging here knows only the square in front of the player.
OURS: an enemy is everybody but the player and their own horse. Nothing is seen flying, and it lies as the sack of dropped things
(SEEN): where in the game's files its mesh SM_Weapon_LegendaryPickaxe_A lies is UNKNOWN, so it cannot be named. The burst is heard
(sound.py); its light is not sent."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.throwing")

SWITCH, KEY = "ALTA_THROW_PICK", "pickaxe_legendary_thrown"
CHARGES, AGAIN, RADIUS, UP, DAMAGE, WEARS, STAYS = 2.0, 30.0, 300.0, 100.0, 200.0, 5.0, 600.0      # READ
BURST = "AAE_Wpn_Pickaxe_Legendary_Explosion"


def on() -> bool:
    return switches.on(SWITCH)


def install() -> None:
    """throwing.from_env: its row in the table of what can be thrown is there only with the switch."""
    from . import throwing
    if on():
        throwing.THROWN[KEY] = throwing.Thrown("Berg's Mighty Pick", 41674, DAMAGE, 2000.0, 0.0, 0.1, 0.666667, STAYS, 6000.0, 10000.0, 0.5,
                                               held=True, spin=-540.0)
    else:
        throwing.THROWN.pop(KEY, None)


def landed(thrown, key: str, place) -> None:
    """throwing._impact, when it lies there."""
    if key != KEY or not on():
        return
    now, world = thrown.world.clock, thrown.world
    if now < getattr(thrown, "pick_again", -math.inf):
        return
    thrown.pick_again = now + CHARGES + AGAIN
    for one in thrown.lying:
        if one.key == KEY:
            one.since = now + CHARGES                    # READ [7]: it cannot be taken while it charges
    world.at(now + CHARGES, lambda: thrown._safely(burst, thrown, tuple(place)))


def burst(thrown, place) -> None:
    from . import people, sound
    c, world, told = thrown.combat, thrown.world, []
    middle, own = (place[0], place[1], place[2] + UP), getattr(getattr(getattr(world, "_gameplay", None), "stable", None), "number", None)
    sound.play(world, BURST, place=place)
    c.last_weapon = KEY
    for number, foot in thrown.bodies().items():
        if number == own or math.dist((foot[0], foot[1], foot[2] + UP), middle) > RADIUS:
            continue
        away = tuple(q - p for p, q in zip(place, foot))
        size = math.sqrt(sum(v * v for v in away)) or 1.0
        thing = world.things.get(number)
        if c.strike(number, c._felt(number, DAMAGE), False, tuple(v / size for v in away)):
            told.append(people.name_of(thing.key) if thing else "it")
    wear = getattr(getattr(world, "_gameplay", None), "_wear", None)
    if wear is not None:
        wear(KEY, "melee", WEARS)
    log.info("[THROW] the pick bursts at %.0f,%.0f,%.0f: %s", *place, ", ".join(told) or "nobody near")
