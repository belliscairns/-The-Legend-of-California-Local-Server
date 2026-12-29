"""Right click uses what the game calls a consumable and this server did nothing with (swarm 13, worker 8).

  ALTA_USE_ITEMS=backpack,chests,mods,map,lore,climb      (1: all of them). Rules only: nothing is sent that was not sent before; the only
                          new VALUE is the backpack's slot count, 42 in place of 30 (word `backpack`). Off without it, byte for byte, but
                          for the red line NOT_YET at a right click on one of these things (28 December 2026, with ALTA_RED_MESSAGES)
      backpack  Medium and Large Backpack            chests  Marauder's Chest, Waterlogged Chest, Message in a Bottle, the two Letter Boxes
      mods      the eight random mod schematics      map     eight Map Fragments start the Doomsday Bunker (needs ALTA_BUNKER=1)
      lore      a lore paper: says why not           climb   the Climbing Bivouac: says why not
The Medium Backpack has 30 slots, the game's own number, which is what everybody starts with: the game answers "already upgraded",
and so does this file.

READ, emulator_out/swarm4/game-side/reader/out/ (all_DCR.txt for the numbers, one row of ITEMS each):
  DR_Component_Consumable   CanConsume first, else its red line; then a bar for UseTime seconds; if the stack changes meanwhile it is broken off;
                            OnConsumed; then the stack loses one (OverrideConsumeCount: 8 of the Map Fragments)
  DR_Consumable_UpgradeBackpack   only while SlotCount < Slots, else "Your backpack is already upgraded"; then SetBaseSlotCount(Slots)
  DR_Consumable_ConsumeToLoot, DR_Consumable_GrantItem   roll the thing's loot table, ReceiveStacks with DropUnaccepted (overflow.py)
  DR_Item_MapFragment_Consumable  asks for a full stack of 8 ("You must have a full stack to use this item"), refuses who is on the mission
                            already, uses up 8, creates the dungeon's mission with Source "MapFragment". That mission is bunker.py's
  DR_Component_UnlockLore   its paper names an entry of the Lore window; this build holds TEST entries only and lore_base names none
  DR_Consumable_Bivouac     only while climbing; then a blueprint actor of its own (BP_Bivouac_Entity), which this server cannot make
The table is whole: every other consumable of the item list is eaten (item_moves), healed with (healing.py), cut up (fishing.py) or read
(learning.py). tests/test_use_items.py counts them.

OURS: the words on the HUD in place of the game's progress bar; that a map fragment stands for all three pieces of intel (the game makes the
mission with its place known; so does bunker.Bunker as soon as it has its intel); "still busy" while something else is used; the red line
NOT_YET for one of these things whose word is off (the game has no such case: there every one of them does something).
MEASURED 28 December 2026, run respond-20261228-154851: the start file had every word but `backpack`; three right clicks on the Large Backpack
(15:54:44, :45, :52) were refused with "has nothing to do on a right click", a sentence red_texts.py keeps quiet, and he threw it away."""
from __future__ import annotations

import logging
from typing import NamedTuple

from . import events
from .. import switches

log = logging.getLogger("ds.use_items")

SWITCH = "ALTA_USE_ITEMS"
WORDS = ("backpack", "chests", "mods", "map", "lore", "climb")
FIRST, MOST = 30, 42                                     # READ: everybody's slots; those of the Large Backpack
SAVED = "bag_size"                                       # persistence.py keeps it beside the backpack's rows
ORDER = 16                                               # after fishing's (10) and the letter boxes of trading.py (15), before the lock's (20), which locks what has no use
NOT_YET = "It cannot be used on this server yet"         # OURS: under the compass for a thing of ITEMS whose word is off


class Use(NamedTuple):
    word: str
    seconds: float                                       # READ: ITF_IConsumable.UseTime
    doing: str                                           # what the HUD says meanwhile
    how: str                                             # Users.<how>
    what: object = None
    count: int = 1                                       # how many are used up
    tier: int | None = None                              # READ ITF_ITier.InTier: its own, for its dice (ALTA_LAWLESS_RULES=chest)


_MOD, _OPEN = "LootTable_Shared_WeaponModRecipes_", "Opening it..."
ITEMS = {
    "backpack_upgrade_t2": Use("backpack", 5.0, "Upgrading your backpack...", "upgrade", 30),
    "backpack_upgrade_t3": Use("backpack", 5.0, "Upgrading your backpack...", "upgrade", MOST),
    "consumable_purchaseable_pv_p_chest": Use("chests", 5.0, "Breaking it open...", "loot", "LootTable_PurchaseablePvPChest", tier=4),
    "consumable_randomized_fishing_chest": Use("chests", 5.0, "Prying it open...", "loot", "LootTable_RandomizedFishingChest", tier=4),
    "fishing_recipe_in_a_bottle": Use("chests", 1.0, _OPEN, "loot", "LootTable_Shared_AllDroppedRecipes_AutoTiered+"),
    "consumable_challenge_random_rare_recipe": Use("chests", 2.0, _OPEN, "loot", "LootTable_Challenge_RandomRareRecipe"),
    "consumable_challenge_random_uncommon_recipe": Use("chests", 2.0, _OPEN, "loot", "LootTable_Challenge_RandomUncommonRecipe"),
    **{"consumable_random_weapon_mod_" + key: Use("mods", 1.0, _OPEN, "loot", _MOD + table) for key, table in (
        ("da_pistol", "DAPistol"), ("recurve_bow", "RecurveBow"), ("repeater_carbine", "RepeaterCarbine"), ("rifle", "Rifle"),
        ("rifle_bolt", "RifleBolt"), ("sa_pistol", "Pistol"), ("shotgun_double_barrel", "DoubleBarrelShotgun"),
        ("shotgun_pump", "PumpShotty"))},
    "map_fragment": Use("map", 0.0, "", "map", None, 8),      # no UseTime of its own: the component's 0
    "lore_base": Use("lore", 0.0, "", "lore"),
    "consumable_bivouac": Use("climb", 3.0, "", "bivouac"),
}
_warned: set = set()


def words() -> frozenset:
    said = {w.strip().lower() for w in switches.text(SWITCH).replace("+", ",").split(",") if w.strip()}
    if said & {"1", "on", "yes", "true", "all"}:
        return frozenset(WORDS)
    for wrong in sorted(said - set(WORDS) - {"0", "off", "no", "false"} - _warned):
        _warned.add(wrong)
        log.warning("%s: %r is none of %s", SWITCH, wrong, ", ".join(WORDS))
    return frozenset(said & set(WORDS))


def not_yet(key: str) -> str:
    """HOOK item_moves.ItemMoves.use, where a right click finds nothing to do: the words for the player when the thing is one of ITEMS and
    its word of ALTA_USE_ITEMS is off; "" for everything else. Until 28 December 2026 that click said nothing at all (see the top)."""
    row = ITEMS.get(key)
    if row is None or row.word in words():
        return ""
    log.info("[USE] %s: the word `%s` of %s is off, so a right click does nothing with it", key, row.word, SWITCH)
    return NOT_YET


# --- the size of the backpack ------------------------------------------------------------------------------------------
def set_size(bag, slots: int) -> None:
    """This backpack has so many slots. `bag.kind` is the item list's own row: it is copied, never changed."""
    bag.kind = {**bag.kind, "slot_count": int(slots)}


def size_to_save(bag, rest: dict) -> dict:
    """HOOK persistence.Keeper._as_now: {} for a backpack as everybody has it, so that the file is what it was."""
    slots = int(bag.kind["slot_count"])
    return {SAVED: slots} if slots != FIRST else {}


def size_back(bag, rest: dict) -> None:
    """HOOK persistence.Keeper._give_back, before the rows go in. Without the switch the number stays in the file, and what lay in the slots
    from 30 on goes where persistence.py puts what does not fit: it waits in the file and comes back, it is never lost."""
    slots = rest.get(SAVED)
    if "backpack" not in words() or type(slots) is not int or not FIRST < slots <= MOST:
        return
    set_size(bag, slots)
    del rest[SAVED]                                      # size_to_save writes it from now on


class Users:
    """One for each join: hung on this join's item_moves.ItemMoves."""

    def __init__(self, server, items) -> None:
        self.server, self.world, self.items, self.words = server, server.world, items, words()

    # -- the right click --
    def use(self, go, bag, slot: int):
        from .item_moves import Refused, stack_in
        entity, key, count = stack_in(bag, slot)
        row = ITEMS.get(key)
        if row is None or row.word not in self.words:
            return go(bag, slot)
        if bag is not self.world.bag:
            raise Refused("Take it into your backpack first")
        healing = getattr(self.items, "healing", None)
        if self.items._eating or (healing is not None and healing.busy):
            raise Refused("You are still busy")
        health = getattr(self.world, "health", None)
        if health is not None and (health.current <= 0 or getattr(health, "down", False)):
            raise Refused("the player is down")
        if count < row.count:
            raise Refused("You need a full stack of them")
        getattr(self, "may_" + row.how)(row, key)        # raises Refused with what the player reads
        self.items._eating = True                        # the one flag eating and healing ask too
        from . import use_bar
        if not use_bar.begin(self.items.changed, self.world, "use", row.doing, row.seconds):       # ALTA_USE_BAR: else its banner
            self._hint(row.doing)
        self.world.at(self.world.clock + row.seconds, lambda: self._over(bag, slot, entity, key, count, row))
        log.info("[USE] %s from slot %d, %g s", key, slot, row.seconds)
        return None                                      # nothing changed yet

    @staticmethod
    def _hint(text: str) -> None:
        from . import hud_status
        if text:
            hud_status.hint(text)

    def _over(self, bag, slot: int, entity: int, key: str, count: float, row: Use) -> None:
        self.items._eating = False
        from . import red_message
        from .item_moves import _put
        try:
            health = getattr(self.world, "health", None)
            if bag is not self.world.bag or getattr(self.server, "item_moves", None) is not self.items:
                return                                   # another game
            if health is not None and (health.current <= 0 or getattr(health, "down", False)):
                return
            at = slot if bag.slots.get(slot, ())[:2] == (entity, key) else next(
                (n for n, s in sorted(bag.slots.items()) if s[:2] == (entity, key)), None)
            if at is None or bag.slots[at][2] != count:  # READ: the stack changed meanwhile
                red_message.refused("You moved it while you were using it")
                return
            getattr(self, "may_" + row.how)(row, key)    # it may have changed in these seconds
            done = getattr(self, "do_" + row.how)(row, key)      # works out what it gives; raises and nothing is used up
            left = count - row.count
            _put(bag, at, (entity, key, left) if left > 0 else None, at in bag.locked)
            log.info("[USE] %s is used up, %g left", key, left)
            done()
        except ValueError as ex:                         # item_moves.Refused among them
            red_message.refused(ex)
            log.info("[USE] %s: not done, %s", key, ex)
            return
        except Exception:  # noqa: BLE001 - a timer of the world must not fail
            log.exception("[USE] %s could not be used", key)
            return
        events.tell("use", item=key, count=row.count)
        self.items.changed()

    # -- a bigger backpack --
    def may_upgrade(self, row: Use, key: str) -> None:
        from .item_moves import Refused
        if int(self.world.bag.kind["slot_count"]) >= row.what:
            raise Refused("Your backpack is already upgraded")

    def do_upgrade(self, row: Use, key: str):
        slots = row.what

        def done() -> None:
            set_size(self.world.bag, slots)
            self._hint(f"Your backpack has {slots} slots now")
            from . import sound
            sound.play(self.world, "AAE_UI_Equip_Generic")
        return done

    # -- a carried chest --
    def may_loot(self, row: Use, key: str) -> None:
        from . import loot
        from .item_moves import Refused
        if getattr(self.server, "loot", None) is None or row.what not in loot.data()["tables"]:
            raise Refused("It cannot be opened on this server")

    def do_loot(self, row: Use, key: str):
        from . import lawless, loot, overflow
        chests, over = self.server.loot, overflow.of(self.server)
        tier = row.tier if row.tier and lawless.rule("chest") else chests.tier_at(self.world.player.position)
        gifts, extras = loot.merged(loot.roll_full(row.what, chests.rng, tier))
        if not gifts:
            raise ValueError("It was empty: try again")

        def done() -> None:
            for item, n in gifts.items():
                try:
                    over.give(item, n, extras.get(item))
                except Exception as ex:  # noqa: BLE001 - one thing that cannot be a tile must not take the others with it
                    log.warning("[USE] %g %s out of %s goes to the feet: %s: %s", n, item, key, type(ex).__name__, ex)
                    over.drop({item: n}, {item: extras.get(item)})
            events.tell("open", thing=key, id=0)
        return done

    # -- the map to the bunker --
    @staticmethod
    def _bunker():
        from . import bunker
        return bunker._now

    def may_map(self, row: Use, key: str) -> None:
        from .bunker import INTEL
        from .item_moves import Refused
        mission = self._bunker()
        if mission is None:
            raise Refused("There is no hidden base on this server")
        if mission.stage or mission.credits >= INTEL:
            raise Refused("You are already on this mission")

    def do_map(self, row: Use, key: str):
        from .bunker import INTEL
        mission = self._bunker()

        def done() -> None:
            while mission.credits < INTEL:               # its own next step finds the place, tells it and marks it
                before = mission.credits
                mission.add_intel()
                if mission.credits == before:
                    break
            self._hint("The map shows the Doomsday Bunker")
        return done

    # -- what cannot be done, said --
    def may_lore(self, row: Use, key: str) -> None:
        from .item_moves import Refused
        raise Refused("There is nothing written on it")

    def may_bivouac(self, row: Use, key: str) -> None:
        from . import ladders
        from .item_moves import Refused
        now = getattr(ladders, "_now", None)
        if now is not None and getattr(now, "climbing", False):
            raise Refused("It cannot be hung up on this server yet")
        raise Refused("You can only use that while you climb")


def joined(server) -> Users | None:
    """HOOK: ds/server.py, _join_windows. Never raises."""
    try:
        items = getattr(server, "item_moves", None)
        if not words() or items is None or server.world.bag is None:
            return None
        from . import hooks
        users = Users(server, items)
        hooks.on(items, "use").add(users.use, order=ORDER, name="use_items", kind="around", replace=True)
        log.info("[USE] a right click also uses: %s", ", ".join(sorted(users.words)))
        return users
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[USE] left out: %s: %s", type(ex).__name__, ex)
        return None
