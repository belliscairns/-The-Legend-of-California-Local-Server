"""Skinning is to be seen and heard, and no animal drops a sack (ALTA_SKINNING=1, off without it).

gathering.py does the work itself: F held 5 seconds at a dead animal with a skinning knife in the backpack, the roll of the kind's own
table, the things into the backpack. This adds, READ in DR_Component_Harvestable, DR_PlayerAnimation and STUI_EHarvestingType_Skinning:
- The player kneels and cuts. Seen from outside: the game's own clip for it, sent as the pose of a body that stands still (body_anim.py),
  stretched to the time it takes. In the first person: the word "Skinning" for Character_State and MovementState, as the original says it.
- The knife's sounds, when the sounds worker's ds/world/sound.py is there and on (ALTA_SOUNDS). OURS: when each comes.
- A dead animal says once, when the player comes near, what can be done with it, or that a knife is missing.
- The event "skin" (who, types, tier, tool), which the challenges and the tip "Skin an Animal" count.
- No sack beside a dead animal, whether or not anything can be skinned off it.
Not here: the knife in the hand (a part of the weapon scripts), the slower walk meanwhile, the player's crouching view."""
from __future__ import annotations

import logging
import math
import os

from . import events
from .. import switches

log = logging.getLogger("ds.skinning")

CLIP = ("/Game/Alta/Animations/3P/Systems/Skinning/CLP_CHAR_C3P_Systems_Skinning", 5.6667)        # READ: its length in seconds
WORDS = {"Character_State": "Skinning", "MovementState": "Skinning"}
SOUNDS = ((0.1, "AAE_Skinning_Knife_Brandish"), (1.1, "AAE_Skinning_Knife_Stab_In"), (2.1, "AAE_Skinning_Knife_Movement"),
          (3.1, "AAE_Skinning_Knife_Movement"), (4.2, "AAE_Skinning_Knife_Stab_Out"))
HINT_EVERY = 0.5                                     # OURS: seconds between two looks for a dead animal near the player


def enabled() -> bool:
    return switches.on("ALTA_SKINNING")


class Work:
    """What the hands are busy with: body_anim.BodyAnimation.work."""

    def __init__(self, clock, seconds: float) -> None:
        self.clock, self.seconds, self.since, self.words = clock, max(0.1, seconds), clock(), WORDS

    def pose(self) -> tuple[int, float]:
        from .producer import ds_asset_id
        path = CLIP[0]
        return ds_asset_id(path + "." + path.rsplit("/", 1)[1]), min(0.999, max(0.0, (self.clock() - self.since) / self.seconds))


def _sound(world, name: str) -> None:
    try:
        from . import sound
    except ImportError:
        return
    sound.play(world, name)                          # on the player: these events have a first-person version only (SEEN in the game log)


def follow(gather) -> None:
    """After every input: `gather` is gathering.Gathering. Its `_skin` says whether an animal is being skinned."""
    if not enabled():
        return
    now, was = gather._skin, getattr(gather, "_shown_skin", None)
    if now != was:
        gather._shown_skin = now
        anim = getattr(gather.combat, "anim", None)
        if anim is not None and hasattr(anim, "work"):
            anim.work = None
            if now is None:
                _take_again(gather, anim)
            else:
                _put_away(gather, anim)
                from .gathering import data
                anim.work = Work(anim.clock, data()["skinning"].get("seconds", 5.0))
        if now is not None:
            log.info("[SKIN] begins at entity %d", now[0])
            for after, name in SOUNDS:
                gather.world.at(gather.world.clock + after, lambda name=name: gather._skin is now and _sound(gather.world, name))
        elif was is not None:
            log.info("[SKIN] ends after %.1f s", gather.world.clock - was[1])
    from . import hint_rules                             # ALTA_HINT_RULES=ends
    hint_rules.follow(gather)
    if now is None:
        _hint(gather)


def _put_away(gather, anim) -> None:
    """The weapon goes down meanwhile: the original has the knife in that hand (AnimInfo.ItemName)."""
    slot = getattr(anim, "wanted", 0)
    if slot and getattr(gather, "_weapon_down", 0) == 0:
        gather._weapon_down = slot
        anim.select(0)


def _take_again(gather, anim) -> None:
    slot, gather._weapon_down = getattr(gather, "_weapon_down", 0), 0
    down = getattr(getattr(gather.world, "health", None), "down", False)
    if slot and not down and getattr(anim, "wanted", 0) == 0 and slot in getattr(anim, "slots", ()):
        anim.select(slot)


def _hint(gather) -> None:
    clock = gather.world.clock
    if gather.world.player is None or clock < getattr(gather, "_hint_at", -math.inf):
        return
    gather._hint_at = clock + HINT_EVERY
    number = gather.body()
    told = gather.__dict__.setdefault("_hinted", set())
    if number is None or number in told:
        return
    from . import hint_rules
    if hint_rules.has_button(gather.world, number):      # ALTA_HINT_RULES=carcass: the game's button tells it
        return
    told.add(number)
    name = gather._animal(number)[0]
    gather.say(f"Dead {name}: hold F to skin it." if gather.knife() is not None else
               f"Dead {name}: to skin it you need a skinning knife in the backpack (K: Crude Skinning Knife).")


def skinned(gather, number: int, name: str, tier: int, knife: str) -> None:
    """gathering.skin: this one has just been skinned."""
    from . import lineup
    if not enabled() or lineup.still(gather.world.things.get(number)):      # /test animals: no challenge counts it
        return
    thing, types = gather.world.things.get(number), []
    try:
        from . import animals, harvesting
        from .spawns import RECIPES
        types = (harvesting.row_of(animals.creature_of(RECIPES[thing.key]), thing.key) or {}).get("types", [])
    except Exception as ex:  # noqa: BLE001 - the event is told without them
        log.warning("[SKIN] the kind's types are not known: %s: %s", type(ex).__name__, ex)
    events.tell("skin", who=getattr(thing, "key", name), types=list(types), tier=tier, tool=knife,
                place=tuple(thing.place) if thing is not None else ())


def takes_f(server) -> bool:
    """A dead animal in reach can be skinned now: F is for that, not for the stick that lies beside it (beach.py)."""
    gather = getattr(server, "gather", None)
    return enabled() and gather is not None and gather.knife() is not None and gather.body() is not None
