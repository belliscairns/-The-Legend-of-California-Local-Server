"""What a dead man had on him is taken from his body, with no sack beside it (26 December 2026, the owner's playtest).

  ALTA_BODY_LOOT=1   F at the body gives what he had. Off: a sack lies beside the body, as before.

READ (reader/out/DR_AIDeath.txt): after DelayUntilLootable the body itself gets DR_Component_Lootable (state 5) and is what one
interacts with; no other thing is made. THE OWNER, 26 December 04:30: "looting the bodies of npcs gets rid of the bodies": who is
searched to the last thing goes at once (state 5 says DestroySelfWhenLooted false; what the owner saw in the game goes before it).
Who still has something on him lies on, by the rule that carcass_stays.py has read: 5 minutes after one walked 150 m away, 1 minute
the next times, one hour at the most.
NO NEW FORM: nothing more is sent than the button of prompts.py, which now stands at the body. It is less than before, for the sack is a thing.
OURS: at most MOST bodies with something on them lie longer than BODY_STAYS (they take room in every message): then the oldest goes. Who
had nothing on him goes as before, 60 s after the death. In a saved game he is a sack: a body is not saved."""
from __future__ import annotations

import logging
import math

from . import carcass_stays as rule
from .. import switches

log = logging.getLogger("ds.loot")

SWITCH, MOST, BODY_REACH = "ALTA_BODY_LOOT", 8, 400.0


def on() -> bool:
    return switches.on(SWITCH)


def of(loot, number: int):
    """The box that is this body, or None."""
    box = getattr(loot, "boxes", {}).get(number)
    return box if box is not None and getattr(box, "of_body", False) else None


def put(combat, thing, contents: dict, extras: dict) -> bool:
    """HOOK combat._put_loot: the things are on the body from now. False: not with this switch, or he is gone already."""
    world, loot = combat.world, combat.loot
    if not on() or not hasattr(loot, "boxes") or world.things.get(thing.number) is not thing:
        return False
    from . import prompts
    from .loot import Box
    before = of(loot, thing.number)
    if before is not None:                               # the leader of a posse has more than the others
        for key, count in contents.items():
            before.holds[key] = before.holds.get(key, 0) + count
        before.extras.update(extras or {})
        return True
    box = Box("What he had on him", holds=dict(contents))
    box.found, box.of_body, box.extras, box.died = True, True, dict(extras or {}), world.clock
    loot.boxes[thing.number] = box
    prompts.show(world, thing.number, "body")
    log.info("[LOOT] the body of entity %d can be searched: %s", thing.number, ", ".join(f"{k}*{n:g}" for k, n in contents.items()))
    lying = [n for n in loot.boxes if of(loot, n) and n in world.things]
    for number in sorted(lying, key=lambda n: loot.boxes[n].died)[:max(0, len(lying) - MOST)]:
        gone(loot, number)
        world.remove_thing(number)
    return True


def more(combat, place, contents: dict, extras: dict) -> bool:
    """HOOK posse: what the leader had more is on his body too, when it lies here."""
    if not on():
        return False
    near = [(math.dist(t.place, place), t) for n, t in combat.world.things.items() if of(combat.loot, n) or n in combat.dead]
    far, thing = min(near, key=lambda row: row[0], default=(math.inf, None))
    return far <= BODY_REACH and put(combat, thing, contents, extras)


def emptied(loot, number: int) -> bool:
    """HOOK loot._hand_over: nothing is left on him. True: it was a body, and it is gone now."""
    if of(loot, number) is None:
        return False
    gone(loot, number)
    loot.world.remove_thing(number)
    log.info("[LOOT] the body of entity %d is searched and gone", number)
    return True


def gone(loot, number: int) -> None:
    from . import prompts
    if loot.boxes.pop(number, None) is not None:
        prompts.hide(loot.world, number)


def take_away(combat, thing) -> None:
    """HOOK combat._die, in place of the removal: who has something on him lies as long as in the game."""
    world, loot = combat.world, combat.loot
    box = of(loot, thing.number)
    if box is None or not box.holds:
        world.remove_thing(thing.number)
        return
    lying = rule.Body(thing, box.died, 0.0)

    def look() -> None:
        if world.things.get(thing.number) is not thing:
            return                                       # taken away by something else
        there, now, player = of(loot, thing.number), world.clock, getattr(world, "player", None)
        over = there is None or not there.holds or now - lying.died >= rule.FIRST_SECONDS + rule.AT_LAST
        if player is not None and math.dist(player.position[:2], thing.place[:2]) <= (rule.NEAR_AGAIN if lying.left else rule.NEAR):
            lying.alone = None
        elif lying.alone is None:
            lying.alone, lying.wait, lying.left = now, rule.ALONE_AGAIN if lying.left else rule.ALONE, True
        else:
            over = over or now - lying.alone >= lying.wait
        if over:
            gone(loot, thing.number)
            world.remove_thing(thing.number)
            return
        world.at(now + rule.LOOK, look)
    look()
