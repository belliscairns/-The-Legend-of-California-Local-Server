"""What a skinned animal gives and the backpack cannot take lies in a sack at the player's feet (ALTA_CARCASS_SACK=1, off without it).

THE GAME (READ 25 December 2026, emulator_out/swarm4/game-side/reader/out):
- DR_Component_Harvestable action 17: when the 5 seconds are over it calls ITF_IAreaLoot_Procedure_Loot on the body.
- DR_Component_AreaLoot, part RootScript_Proxy0, action 17: all the stacks go to the looter at once with
  ITF_IItemReceiver_Procedure_ReceiveStacks, "DropUnaccepted: true". What he cannot carry is dropped. Nothing is lost.
- DR_Component_Harvestable action 37: then the body is destroyed, whether he could carry it or not.
- UNKNOWN: where exactly the dropped stacks lie and what they look like (ITF_IItemReceiver was not read).

THE SERVER WITHOUT THE SWITCH (gathering._hand_over): a kind of thing that finds no room is LOST, and only the chat says so.
The owner's chat is off, so nobody is told. The body is gone all the same. MEASURED 25 December (check12/edges.py "full"):
a bear skinned with a full backpack gave nothing: 9 hide, 6 bone, 13 fat, 10 sinew and 3 meat were lost.

WHAT THIS DOES, with nothing new in what is sent: the same sack that already takes what a trade or a caught fish cannot put
into the backpack (trade.py and fishing.py: loot.drop at the player's place; the sack was SEEN in runs 162121 and 162441 of
22 December). All that one skinning could not give lies in ONE sack. F on it takes what has room by then and leaves the rest
in it (loot.py). It is kept with the other sacks (local_world.py). The HUD says it (red_message.say).
The "gather" event is told when the thing goes into the sack: he skinned it, and taking it out of a sack of his own tells
nothing more (loot.py tells "loot" only for a found sack). So it counts once.

A sack is a thing of the world and takes 730 bits of every message (MEASURED). When the messages have no room for it at
that moment (the body, 1030 bits, is still there when the first kind is handed over), the things WAIT and the sack is
tried again every AGAIN seconds, TRIES times. Only then are they lost, and said so, as before.

LIMITS:
- Only for what a BODY gives. A tree, a rock or a bush whose yield finds no room loses it as before: the game drops that
  too (the same AreaLoot), but those are not this task's.
- Only when the reason is the room. A thing the server cannot give at all is lost and said, as before.
- Without ALTA_LOOT (a normal start has it) there are no sacks: lost and said, as before.
- What waits for a sack is not saved: a restart of the server in those seconds loses it."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.carcass_sack")

NAME = "From the animal"             # as combat._leave_loot names the sack of an animal that is not skinned
SAME = 300.0                         # OURS: units; the sack of the last skinning takes more as long as he stands this near
AGAIN, TRIES = 1.0, 30               # OURS: seconds between two tries for a sack, and how many
WORDS = "No room in the backpack: the rest is in a sack at your feet"
LOST = "No room in the backpack and none for a sack: it is lost"


def enabled() -> bool:
    return switches.on("ALTA_CARCASS_SACK")


def left(gather, item: str, count: int, tool: str, source: str, why) -> bool:
    """gathering._hand_over asks this when a thing found no room in the backpack. True: it lies in a sack now (or waits
    for one), and the caller must not call it lost. False: nothing was done (always without the switch). Never raises."""
    if source != "body" or not enabled():
        return False
    try:
        return _left(gather, item, count, tool, source, why)
    except Exception:  # noqa: BLE001 - then it is lost and said, as before
        log.exception("[CARCASS] %g %s could not be left in a sack", count, item)
        return False


def _loot(gather):
    return getattr(getattr(gather, "combat", None), "loot", None)


def _left(gather, item: str, count: int, tool: str, source: str, why) -> bool:
    world = gather.world
    if _loot(gather) is None or world.player is None or "room" not in str(why) or count <= 0:
        return False
    log.info("[CARCASS] %g %s has no room in the backpack (%s)", count, item, why)
    if _into_sack(gather, {item: count}):
        _told(gather, item, count, tool, source)
        return True
    waits = getattr(gather, "carcass_waits", None)
    if waits is None:
        waits = gather.carcass_waits = []
    waits.append((item, count, tool, source))
    if len(waits) == 1:
        gather.carcass_tries = TRIES
        world.at(world.clock + AGAIN, lambda: _again(gather))
    return True


def _into_sack(gather, contents: dict) -> bool:
    """These things into the sack of this skinning, or into a new one at his feet. False: there is no room for a sack now."""
    world, loot = gather.world, _loot(gather)
    if loot is None or world.player is None:
        return False
    here = tuple(world.player.position)
    number = getattr(gather, "carcass_sack", None)
    box, thing = loot.boxes.get(number), world.things.get(number)
    if (box is not None and thing is not None and not box.busy and isinstance(box.holds, dict) and box.name == NAME
            and math.dist(thing.place[:2], here[:2]) <= SAME):
        for item, count in contents.items():                         # one sack for one skinning
            box.holds[item] = box.holds.get(item, 0) + count
    else:
        try:
            number = loot.drop(dict(contents), here, name=NAME)
        except ValueError as ex:                                     # no room in the messages for one more thing
            log.info("[CARCASS] no sack yet: %s", ex)
            return False
        gather.carcass_sack = number
    log.info("[CARCASS] in the sack (entity %d): %s", number, ", ".join(f"{n:g} {k}" for k, n in contents.items()))
    return True


def _told(gather, item: str, count: int, tool: str, source: str) -> None:
    gather.counts[item] = gather.counts.get(item, 0) + count
    gather.say(f"No room for {count} {item}: it lies in a sack at your feet.")
    from . import events, red_message
    red_message.say(WORDS)                                           # the chat is off for the owner: the HUD says it
    events.tell("gather", item=item, count=count, tool=tool, source=source)


def _again(gather) -> None:
    """What waits for a sack is tried once more, all of it together."""
    try:
        waits = gather.carcass_waits
        if not waits:
            return
        contents = {}
        for item, count, _, _ in waits:
            contents[item] = contents.get(item, 0) + count
        if _into_sack(gather, contents):
            done, waits[:] = list(waits), []
            for row in done:
                _told(gather, *row)
            return
        gather.carcass_tries -= 1
        if gather.carcass_tries > 0:
            gather.world.at(gather.world.clock + AGAIN, lambda: _again(gather))
            return
        from .trade import name_of
        lost, waits[:] = list(waits), []
        for item, count, _, _ in lost:                               # as gathering._hand_over says it
            log.warning("[GATHER] %g %s is lost: no room in the backpack, and none in the messages for a sack", count, item)
            gather.say(f"{count} {name_of(item)} is lost: no room in the backpack, and none for a sack")
        from . import red_message
        red_message.say(LOST)
    except Exception:  # noqa: BLE001 - a timer of the world must not fail
        log.exception("[CARCASS] what waits for a sack could not be tried again")
