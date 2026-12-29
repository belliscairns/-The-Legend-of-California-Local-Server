"""/god: nothing takes the player's health and hunger stands still, to look around in peace (26 December 2026, the owner's wish).

    /god        on: full health now, and from then on no bullet, bite, fall, fire, water or hunger takes any
    /god off    off again. So it is after every join and every start of the server: it is never saved

OURS. A rule of the server only, nothing is sent for it: hurt_door.through, the one door for hurting the player, asks `keeps`, and
survival.py leaves the hunger where it is (a meal still runs out, and leaves it full). Blows are still heard and felt. /kill and /damage work:
who types them means it. The player's horse can be hurt as ever."""
from __future__ import annotations

import logging

log = logging.getLogger("ds.commands")


def keeps(world, kind: str) -> bool:
    """HOOK, hurt_door.through: this takes no health now."""
    return bool(getattr(world, "god", False)) and kind != "command"


def answer(commands, rest: str) -> str:
    from .commands import Refused
    word, world = rest.strip().lower(), commands.world
    if word not in ("", "on", "off"):
        raise Refused("write /god, or /god off")
    was = getattr(world, "god", False)
    if word == "off":
        world.god = False
        log.info("[COMMAND] /god is off")
        return "God mode is off: you can be hurt and get hungry again." if was else "God mode was not on."
    health = world.health
    if health.current <= 0 or getattr(health, "down", False):
        raise Refused("you are down. /respawn gets you up, then say /god again")
    world.god = True
    if health.current < health.maximum:
        health.heal(health.maximum)
    log.info("[COMMAND] /god is on")
    return ("God mode is on already." if was else "God mode is on: nothing can kill you, and you get no hungrier.") + " /god off ends it."
