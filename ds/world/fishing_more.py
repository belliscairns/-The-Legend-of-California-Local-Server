"""What fishing.py left out (swarm 13, worker 10, 25 December 2026). NOT SEEN in the game. Off by default.

  ALTA_FISHING_MORE=finds,says     each word by itself:
      finds  a right click opens what is fished up: a Message in a Bottle (1 s) and a Waterlogged Chest (5 s). Rules only.
      says   short words on the HUD (the banner, SEEN with other texts): how tight the line is, in five steps, and what was caught by its
             name. fishing.py says when to pull and to reel already; the picture of the catch is the game's notice of a new item (pickup.py).
Seaweed, soggy refuse, the red herring, the bottle and the chest came out of the water before: they are in the tables fishing.py rolls.

READ all_DCR.txt: DCR_Fishing_RecipeInABottle UseTime 1, table LootTable_Shared_AllDroppedRecipes_AutoTiered+;
DCR_Consumable_RandomizedFishingChest UseTime 5, table LootTable_RandomizedFishingChest; one is used up, all it held comes into the
backpack (DR_Consumable_ConsumeToLoot). The tables: data/loot_tables.json.
OURS: what has no room lies at one's feet; the tier is the place's; closing the backpack does not stop it, being downed does.
The fish itself held up before the camera for 3.33 s: fishing_show.py (its own switch, never sent to a game: its mesh is a
kind of mesh that was never sent). NOT: the tension bar of the game: no recorded shape.
Texts announced: 23500 to 23574."""
from __future__ import annotations

import logging
import random

from .. import switches

log = logging.getLogger("ds.fishing_more")

SWITCH, WORDS = "ALTA_FISHING_MORE", ("finds", "says")
OPENS = {"fishing_recipe_in_a_bottle": (1.0, "LootTable_Shared_AllDroppedRecipes_AutoTiered+", "AAE_UI_Panel_Map_Close"),
         "consumable_randomized_fishing_chest": (5.0, "LootTable_RandomizedFishingChest", "AAE_UI_Panel_Loot_Chest_Medium_Open")}
CATCHES = ("seaweed", "fishing_refuse", *OPENS)
FIRST, LINE_FIRST, STEPS = 23500, 23570, 5
LOOK = 0.25                                              # seconds
_now = None                                              # the Finds of the newest join


def words() -> frozenset:
    return frozenset(w.strip() for w in switches.text(SWITCH).lower().split(",")) & frozenset(WORDS)


def texts() -> dict:
    """{text: its number}"""
    from .fishing import _name, data
    out = {f"Caught: {_name(key)}": FIRST + n for n, key in enumerate((*sorted(data()["fish"]), *CATCHES))}
    out.update({line(n): LINE_FIRST + n - 1 for n in range(1, STEPS + 1)})
    return out


def line(n: int) -> str:
    """From the fourth step on fishing.py says to let go; these words take that banner's place, so they say it too."""
    return f"The line: {'|' * n}{'.' * (STEPS - n)}" + (" let go!" if n > 3 else "")


def _hint(text: str) -> bool:
    """As hud_status.hint, with a number of our own, so that the few of the others stay theirs."""
    from . import hud_status
    number = texts().get(text)
    if number is None or hud_status._now is None:
        return False
    hud_status._numbers.setdefault(hud_status.plain(text), number)
    return hud_status.hint(text)


class Finds:
    def __init__(self, server, fishing) -> None:
        self.server, self.world, self.fishing = server, server.world, fishing
        self.rng, self.opening = random.Random(), None
        self.step = 0                                    # of the line, as it was told

    # -- the bottle and the chest --
    def click(self, use, bag, slot: int):
        row = bag.slots.get(slot)
        if row is None or row[1] not in OPENS or bag is not self.world.bag or self.fishing.ended or "finds" not in words():
            return use(bag, slot)
        if self.opening is not None:
            self.fishing.say("You are opening one already.")
        elif slot in bag.locked:
            self.fishing.say("It is locked: unlock it first.")
        else:
            seconds = OPENS[row[1]][0]
            self.opening = mine = (row[0], slot, row[1])
            self.world.at(self.world.clock + seconds, lambda: self._open(mine))
        return None

    def _open(self, mine) -> None:
        if self.opening is not mine:
            return
        self.opening = None
        entity, slot, key = mine
        bag = self.world.bag
        if self.fishing.ended or _now is not self or bag is None or self.fishing.down():
            return
        slot = next((at for at, row in bag.slots.items() if row[0] == entity and row[1] == key), None)
        if slot is None:
            return                                       # sold, dropped or put away meanwhile
        from . import loot, sound
        x, y = self.world.player.position[:2]
        _seconds, table, noise = OPENS[key]
        try:
            held, more = loot.merged(loot.roll_full(table, self.rng, self.fishing.place.tier(x, y)))
        except Exception as ex:  # noqa: BLE001 - it stays whole
            log.warning("[FINDS] %s cannot be rolled: %s: %s", table, type(ex).__name__, ex)
            return
        if not held:
            log.warning("[FINDS] %s gave nothing: it stays whole", table)
            return
        if not self.fishing.take(key, 1, slot):
            return
        sound.play(self.world, noise)
        came = []
        for item, count in held.items():
            try:
                loot.give_with(self.world, self.server.giver, item, count, more.get(item))
            except Exception as ex:  # noqa: BLE001 - no room, no recorded layout
                if not self.fishing._spilled(item, count, ex):
                    continue
            came.append(item)
        from .trade import name_of, pieces
        self.fishing.say(f"In the {name_of(key)}: " + (", ".join(pieces(held[i], i) for i in came) or "nothing one can use") + ".")

    # -- what the HUD says --
    def heard(self, what: str, facts: dict) -> None:
        if "says" in words() and not self.fishing.ended:
            from .fishing import _name
            _hint(f"Caught: {_name(facts.get('item') or '')}")

    def look(self) -> None:
        if _now is not self or self.fishing.ended:
            return
        self.world.at(self.world.clock + LOOK, self.look)
        c = self.fishing.cast
        fish = c is not None and c.phase == "pulling" and c.hooked is not None and c.hooked["fish"]
        step = min(STEPS, int(c.tension * STEPS + 1e-9) + (c.tension > 0)) if fish else 0
        if step > self.step:                             # on its way down fishing.py says when to reel again
            _hint(line(step))
        self.step = step


def attach(server, fishing) -> None:
    """HOOK: fishing.from_env, last. Nothing happens without the switch."""
    global _now
    _now = None
    on = words()
    if not on:
        return
    from . import events, hooks
    _now = made = Finds(server, fishing)
    items = getattr(server, "item_moves", None)
    if "finds" in on and items is not None:
        # 9: right before fishing.py's own (10), which it hands everything else on to
        hooks.on(items, "use").add(made.click, order=9, name="fishing finds", kind="around", replace=True)
    if "says" in on:
        events.listen(made.heard, "fish")
        made.look()
    log.info("[FINDS] on: %s", ", ".join(sorted(on)))
