"""The big log sled that a horse pulls (swarm 13, worker 10, 25 December 2026). NOT SEEN in the game. Off by default.

  ALTA_BIG_SLED=1     the stables sell the big sled (50 cash); put up like the small one; F hitches it to one's horse, F again lets it
                      go; a log in the hands goes on it with F, Shift+F takes one off. It holds 40.
Needs ALTA_TIMBER, ALTA_TRADE and ALTA_HORSES. Without it the item cannot be put up and nothing of this runs.

READ (emulator_out/swarm4/game-side/reader/out: DR_LogSled.txt, DR_LogSledFront.txt, all_DCR.txt DCR_LogSled_Big): it needs a horse; the
horse has to be summoned and within 500 of the sled ("DR_LogSledFront.NoNearbyHorse"); the rope is 800 long and is lost at 1.75 times
that; while it is hitched the horse neither follows nor wanders and its normal pace is slowed by its strength; price 50 cash.
40 logs: the name of its description, "LogSled_Big40". The shares of the pace: WIKI (horse_rules.PULL).
OURS: who sells it (no list of a shopkeeper names it); the picture is the small sled's (3845, SEEN) at twice its size, for the big one's own
mesh is known by its short name only; of the logs the first 10 are drawn, each is a thing in every message; the sled follows without
weight; a hitched sled is let go when one leaves. A place in the ground that is too steep holds it back, and then the rope goes."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.big_sled")

SWITCH, KEY, TABLE = "ALTA_BIG_SLED", "log_sled_big", "OURS_BigSled"
MESH, SCALE, HOLDS, DRAWN = 3845, 2.0, 40, 10
ROW = {"base": "item", "mesh": MESH, "scale": SCALE, "stand_in": "SM_Gameplay_LogSled_Big_A"}
HORSE_NEAR, ROPE, BREAKS = 500.0, 800.0, 1.75            # READ
ROUGH = 70.0                                             # as timber.pull: a step in the ground it is not drawn over


def on() -> bool:
    return switches.on(SWITCH)


def is_it(key) -> bool:
    return key == KEY and on()


def _stable(timber):
    stable = getattr(timber.server, "stable", None)
    return stable if hasattr(stable, "pull_share") else None


def at(i: int) -> tuple:
    """(along, aside, up) of the i-th log on the sled."""
    return 0.0, (i % 5 - 2) * 34.0, 88.0 + (i // 5) * 25.0


def press(timber, number: int) -> None:
    """F at the big sled with empty hands."""
    if getattr(timber, "hitched", None) is not None:
        return let_go(timber, "Sled unhitched")
    stable = _stable(timber)
    a = stable.animal if stable is not None else None
    sled = timber.w.things[number]
    if a is None or not a.alive or a.away or stable.number is None or math.dist(a.place[:2], sled.place[:2]) > HORSE_NEAR:
        from . import red_message
        text = "Your horse has to stand beside the sled"
        if not red_message.say(text):
            timber.note(text)
        return
    from .horse_rules import PULL, star
    timber.hitched = number, a.id
    a.following = False
    stable.hitched, stable.pull_share = True, PULL[star(a, "strength") - 1]
    timber.note("Sled hitched to your horse  |  F lets it go")
    log.info("[SLED] entity %d is hitched to %s", number, a.name)


def let_go(timber, why: str = "") -> None:
    timber.hitched = None
    stable = _stable(timber)
    if stable is not None:
        stable.hitched, stable.pull_share = False, 1.0
    if why:
        timber.note(why)


def step(timber) -> None:
    """HOOK: timber.Timber.tick. The sled comes after the horse at the rope's length."""
    if getattr(timber, "hitched", None) is None:
        return
    number, ident = timber.hitched
    stable, sled = _stable(timber), timber.w.things.get(number)
    a = stable.animal if stable is not None else None
    if sled is None or a is None or a.id != ident or not a.alive or a.away:
        return let_go(timber, "Sled released")
    p, q = a.place, sled.place
    far = math.hypot(p[0] - q[0], p[1] - q[1])
    if far <= ROPE:
        return
    if far > ROPE * BREAKS:
        return let_go(timber, "The rope is lost: the sled stays there")
    from . import terrain
    angle = math.atan2(p[1] - q[1], p[0] - q[0])
    to = timber.ground((p[0] - math.cos(angle) * ROPE, p[1] - math.sin(angle) * ROPE, q[2]))
    if to[2] < terrain.LOWEST_GROUND or abs(to[2] - q[2]) > max(ROUGH, far - ROPE):
        return                                           # it is caught there; the rope goes when the horse walks on
    timber.w.move_thing(number, to, math.degrees(angle))
    for piece in timber.load_of(number)[:DRAWN]:
        timber.render(piece)


def prepare() -> None:
    """HOOK: placing.Placing: what the stables sell and what can be put up, before a saved sled is put up again."""
    from . import loot
    from .trade import data
    placed = data()["placed"]
    goods = next((g for g in data()["shops"].get("stables", {}).get("groups", ()) if g["title"] == "Goods"), {"tables": []})
    if not on():
        if placed.get(KEY) is ROW:
            del placed[KEY]
        if TABLE in goods["tables"]:
            goods["tables"] = [t for t in goods["tables"] if t != TABLE]
        return
    placed[KEY] = ROW                                    # building.py names it too, without a picture (ALTA_PLACE_OWN)
    loot.data()["tables"].setdefault(TABLE, {"path": "", "all": [{"chance": 100, "min": 1, "max": 1, "item": KEY}]})
    if TABLE not in goods["tables"]:
        goods["tables"] = [*goods["tables"], TABLE]
