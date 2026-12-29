"""What the player drops goes into a sack that lies there already (ALTA_DROP_JOIN=1, off without it).

The look first, for it was the question: the game draws EVERY dropped thing as the same sack. READ: DR_Component_Storable (Drop)
and DR_Lib_Item (GetDroppedItemContainer) make a DR_DropStorage (3323), whose mesh is SM_Gameplay_DeathBagGround_B. No
thing lies there with a mesh of its own. So the sack of loot.py is the game's own look, and nothing is to be changed.

READ too: a drop first looks for a sack within 250 that is not locked and has room, and goes into that one. Here the same, for
sacks the player dropped (never a dead enemy's, a chest, a sack somebody looks into just now or whose things are on their way).
OURS: also not when the sack has the same thing in it with a wear of its own, for a sack knows one wear for each kind.

Nothing new is sent: fewer sacks than before. HOOK: item_moves, where a thing is put down."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.dropped")

SWITCH = "ALTA_DROP_JOIN"
WITHIN = 250.0                                           # READ, DR_Component_Storable
NAME = "Dropped items"                                   # loot.Loot.drop's own name for what a player puts down


def enabled() -> bool:
    return switches.on("ALTA_DROP_JOIN")


def _fits(loot, box, contents: dict) -> bool:
    from . import loot_drag
    if box.name != NAME or not box.holds or box.busy or box.locked is not None or any(k in box.extras for k in contents):
        return False
    window = loot.window
    if window is not None and (getattr(window, "box", None) is box or getattr(window, "pushed", None) is box):
        return False
    after = type(box)(NAME, holds={k: box.holds.get(k, 0) + contents.get(k, 0) for k in {**box.holds, **contents}})
    return loot_drag.stacks(after) <= loot_drag.SLOTS


def put(put_down, contents: dict, place):
    """In the place of put_down(contents, place), which is loot.Loot.drop."""
    loot = getattr(put_down, "__self__", None)
    if enabled() and hasattr(loot, "boxes"):
        near = sorted((math.dist(thing.place, place), number) for number in loot.boxes
                      if (thing := loot.world.things.get(number)) is not None)
        for far, number in near:
            if far > WITHIN:
                break
            box = loot.boxes[number]
            if _fits(loot, box, contents):
                for key, count in contents.items():
                    box.holds[key] = box.holds.get(key, 0) + count
                log.info("[LOOT] put into the sack that lies there (entity %d)", number)
                return number
    return put_down(contents, place)
