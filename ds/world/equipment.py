"""What the player wears: hat, shirt, coat, trousers, boots, gloves and one extra bag (23 December 2026).

Switch: ALTA_EQUIPMENT=1 (default off). With it off `from_env` gives None: nothing is kept, nothing is told, nothing
is sent. A second switch, ALTA_EQUIPMENT_LOOK=1, only makes `look_values` give something; see there. NOT SEEN IN THE GAME.
ALTA_START_CLOTHES=1 (default off): a new character gets Survivor's Pants and Shirt and wears them (READ:
DR_PlayerContainers actions 55 to 58); "boots" also gives Survivor's Boots (OURS: the game hands out no boots).
The worn pieces are drawn on the body by worn_look.py (ALTA_WORN_LOOK=1), not here.

ADDED 23 December 2026 (project-status/swarm-findings/on-screen-2026-12-23/holes-clothing-bags-gear.md):
  - Defense as the game reckons it (READ: DR_Attributes state 3, DR_Component_Damageable function Damage):
    damage x (1 - min(100, sum of DamageReduction) / 100) x (1 - sum of the day or night reductions / 100).
    The 90 that stood here was OURS and is gone; it changes a hit only above 90, which no plain set reaches (71).
  - buffs of worn pieces (ITF_IBuffProvider.BuffsIn): by day or by night, only with a bow in the hand, "ignored by".
  - the other stats reach their readers: `with_worn` (loot stats: MiningYield), `damage_dealt` (animals, people,
    the night), `max_health`. `join` hangs them on the server; gathering.py needs one line of its own (the note).
  - an extra bag is a real second container: `join` registers it with item_moves, `stow` / `unstow` and /gear put /
    take fill it, and it takes only what the game's filter lets in (data/equipment.json "only", "never",
    "bag_filters").
  - the glider slot and the game's rule for gliding: 1 durability when it opens and 1 for each second in the air.

READ in the game's files (numbers and lists are in data/equipment.json, made by
emulator_out/swarm4/gameplay-c/10/extract_equipment.py from the game's own recipes):
  - A slot is an entity (recipes DCR_EquipmentSlot_*, script 106) with a list of slot types; an item names the types it
    fits (ITF_IEquipable.ValidEquipTypes). An item fits a slot when the two lists share a type and the slot is not locked
    (DR_Component_EquipmentSlotOwner, action 3, Func_FindEquipmentSlotsForItem).
  - The six clothing slots: Apparel_Hat, _Shirt, _Coat, _Pants, _Boots, _Gloves. There is a type Apparel_Neck in the
    type list, and no slot recipe and no item for it in this build.
  - Clothing gives its stats (most of them DamageReduction, 3 to 17 a piece) to the wearer only while its durability is
    above 0 (DR_IEquipableDefault state 6). How the game adds DamageReduction up into damage taken was not read: see
    `protection`.
  - The backpack is an item of type PlayerInventory_Base with 30 slots (DCR_Backpack_Small, InitialSlotCount). Extra
    bags (hunting, fishing, mining; 16 to 24 slots) are items of type PlayerInventory_Expansion with a container of
    their own (DR_Backpack: the wearer gets access to it while it is worn).
OURS (the game's own rule was not found or not read; each is said again at its place):
  - the names of the slots here ("hat" ...). That the player has one slot for an extra bag, and that a bag which
    still holds something cannot be taken off, is READ (DR_PlayerContainers part EachExpansionSlot, one slot);
  - the base backpack cannot be taken off at all;
  - a stack of more than one is not equipped; a worn item goes back into the backpack slot the new one came from.

Nothing is made and nothing is destroyed here: an item is either a row of a container's ledger or worn, never both.
The bag is anything with `.slots {slot: (entity, key, count)}`, `.locked` and `.kind["slot_count"]`, as item_moves.py
uses it. Nothing here is sent to the game."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from . import events, hooks
from .. import switches

log = logging.getLogger("ds.equipment")

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "equipment.json"
# our name for a slot -> the slot types it takes (READ: the types; OURS: the names and that there is one of each)
PLAYER_SLOTS = {"hat": ("Apparel_Hat",), "shirt": ("Apparel_Shirt",), "coat": ("Apparel_Coat",),
                "pants": ("Apparel_Pants",), "boots": ("Apparel_Boots",), "gloves": ("Apparel_Gloves",),
                "bag": ("PlayerInventory_Expansion",), "glider": ("Glider",)}
NOT_HIT = ("bag", "glider")                              # these do not wear when the wearer is hit (READ: only script 216 does)
BASE_TYPE = "PlayerInventory_Base"                       # the backpack itself: never taken off here (OURS)
PROTECTION_STAT = "DamageReduction"                      # STUI_AltaStat_DamageReduction (READ: DR_Equipable_Clothing 7)
EQUIPABLE_SCRIPT, EQUIP_SLOT_MEMBER = 66, 4              # DR_IEquipableDefault and its EquipSlot (READ: the reader's list)
CLOTHING_SCRIPT = 832                                    # DR_Component_Clothing: its part MMOApplier puts the mesh on
# READ, and in data/equipment.json "rules" (these stand in when the file has none)
RULES = {"defense_cap": 100.0,                           # DR_Attributes state 3: min(100, sum)
         "defense_quality_bonus": [0.0, 1.0, 2.0, 3.0],  # steps of C_Quality_ArmorDamageReductionBonus (MEASURED; order INFERRED)
         "start_clothes": ["pants_t0", "shirt_t0"],      # DR_PlayerContainers actions 55 to 58
         "glider_wear_per_second": 1.0,                  # DR_Glider states 3 to 6, action 13
         "glider_broken_fall": 1500.0}                   # DR_Glider part GliderOwner state 14
# READ: STUI_BonusDamageStatToAgentType_List: which stat is extra damage against which kind of target
DAMAGE_STAT = {"animal": "DamageIncrease_Animals", "humanoid": "DamageIncrease_Humanoids"}
BOW_WORDS = ("bow",)                                     # DR_BuffValidator_WeaponTypeEquipped, ValidWeaponTypes Bow
BAG_ON = "You wear this bag now. Chat: /gear bag, /gear off bag"      # OURS, 60 letters at most (hud_status.LETTERS). No window of this server shows
#                                                          a worn extra bag yet (READ: DR_InventoryPanel gives it a panel of its own, part
#                                                          RootScript_5_ExpansionStorage). MEASURED in the log of run 232043, 26 December,
#                                                          23:27:51.776: a right click on slot 6 put the hunting bag on, and the log has
#                                                          no word told to the player for it. So it left his backpack without a sign.
#                                                          NOT SEEN: nobody watched it. INFERRED from the time alone (he opened the chat
#                                                          3 s later), so a guess: that the owner's note 36 means this. The note speaks
#                                                          of right clicking any item and names no bag
_now: "Equipment | None" = None                          # the one of this join, for `with_worn`, `damage_dealt`, `max_health`


class Refused(ValueError):
    """It cannot be done; nothing was changed."""


def _on(name: str) -> bool:
    return switches.on(name, other=True)


def load_data(path=None) -> dict:
    """{item key: its row} out of data/equipment.json; {} when the file is not there."""
    try:
        with open(path or DATA_FILE, encoding="utf-8") as f:
            return json.load(f).get("items", {})
    except (OSError, ValueError) as ex:
        log.warning("[EQUIP] %s cannot be read (%s): nothing can be worn", path or DATA_FILE, ex)
        return {}


def load_more(path=None) -> tuple[dict, dict]:
    """(rules, {filter word: [item keys]}) out of data/equipment.json; the built-in rules and no lists without it."""
    try:
        with open(path or DATA_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return {**RULES, **(data.get("rules") or {})}, data.get("bag_filters") or {}
    except (OSError, ValueError):
        return dict(RULES), {}


class Pouch:
    """The container of a worn extra bag, in the shape item_moves.py wants for a second container.
    `only`: it takes nothing but these item keys (None: anything); `never`: and none of these (READ: the bag's
    BaseItemFilter, RequiredTypes_Any and DisallowedTypes)."""

    def __init__(self, slot_count: int, only=None, never=()) -> None:
        self.slots: dict = {}
        self.locked: set = set()
        self.kind = {"slot_count": int(slot_count)}
        self.only = None if only is None else frozenset(only)
        self.never = frozenset(never)
        self.by_hand: set = set()                        # item keys the player put in (/gear put): overflow.py takes the others out again

    def accepts(self, key: str) -> bool:
        return key not in self.never and (self.only is None or key in self.only)


class Equipment:
    """What one player wears. `bag` is the backpack; `items` the rows of data/equipment.json; `condition(entity)` says
    how much durability an item has left, or None when nobody keeps it (durability.Durability.left)."""

    def __init__(self, bag, items: dict | None = None, condition=None, changed=None, rules: dict | None = None,
                 filters: dict | None = None) -> None:
        self.bag = bag
        self.items = load_data() if items is None else items
        if rules is None or filters is None:
            file_rules, file_filters = load_more() if items is None else (dict(RULES), {})
            rules, filters = file_rules if rules is None else {**RULES, **rules}, file_filters if filters is None else filters
        self.rules, self.filters = rules, filters
        self.condition = condition
        self.changed = changed                           # called after each change (the ledger has to go out again)
        self.worn: dict[str, tuple[int, str]] = {}       # slot -> (entity, key)
        self.pouches: dict[str, Pouch] = {}              # slot -> the container of the bag worn there
        self.locked: set[str] = set()                    # slots nothing may go into or come out of
        self.version = 0                                 # goes up with every change of what is worn (worn_look.py)
        self.listeners: list = []                        # each is called after a change, after `changed`
        self.bring = None                                # bring(slot of the extra bag, count or None) -> how many came (overflow.py). It
        #                                                  raises Refused with the reason when nothing can come: the backpack is full,
        #                                                  or the messages to the game are (then the backpack is not)
        self.quality = None                              # quality(entity) -> 0..3, the step of the quality curve; None: plain
        self.more = None                                 # more() -> {stat: value} of what the worn pieces were made of (gear.py)
        self.is_day = None                               # is_day() -> bool; None: nobody knows, day and night buffs are off
        self.holding = None                              # holding() -> the word of what is in the hand ("bow"), or None
        self.wear = None                                 # wear(entity, key, amount) -> durability left (None: has none)
        self.on_pouch = None                             # on_pouch(entity, pouch or None): a bag was put on / taken off
        self.started = False                             # the starting clothes were handed out (saved)
        self.gliding = False                             # the glider is open (`glide`)
        self._glide_for = 0.0                            # seconds in the air since the last point of durability

    # -- questions --
    def types_of(self, key: str) -> tuple:
        return tuple(self.items.get(key, {}).get("types", ()))

    def slots_for(self, key: str) -> list[str]:
        """The slots this item fits, in the order of PLAYER_SLOTS. [] for a weapon, a tool, food: not ours."""
        has = set(self.types_of(key))
        return [slot for slot, types in PLAYER_SLOTS.items() if has & set(types)]

    def handles(self, key: str) -> bool:
        return bool(self.slots_for(key))

    def wearing(self, slot: str):
        return self.worn.get(slot)

    def slot_of(self, entity: int) -> str | None:
        return next((slot for slot, (worn, _) in self.worn.items() if worn == entity), None)

    def _whole(self, entity: int) -> bool:
        if self.condition is None:
            return True
        left = self.condition(entity)
        return left is None or left > 0

    def _quality_bonus(self, entity: int) -> float:
        """READ: DR_Equipable_Clothing state 7 adds the quality curve's value to DamageReduction. Nothing on this
        server gives an item a quality, so without `quality` it is 0 (plain)."""
        if self.quality is None:
            return 0.0
        steps = self.rules.get("defense_quality_bonus") or [0.0]
        try:
            return float(steps[max(0, min(len(steps) - 1, int(self.quality(entity) or 0)))])
        except (TypeError, ValueError):
            return 0.0

    def buffs(self) -> list[dict]:
        """The buffs of the worn, unbroken pieces that hold now (READ: ITF_IBuffProvider.BuffsIn; DR_IEquipableDefault
        state 6 for "unbroken"). A day or night buff is left out while nobody says which it is (`is_day`); FastBow
        only with a bow in the hand (its ValidatorScript)."""
        day = None
        if self.is_day is not None:
            try:
                day = bool(self.is_day())
            except Exception:  # noqa: BLE001 - the sky cannot be asked
                day = None
        out = []
        for entity, key in self.worn.values():
            if not self._whole(entity):
                continue
            for buff in self.items.get(key, {}).get("buffs", ()):
                when = buff.get("when")
                if when and (day is None or (when == "day") != day):
                    continue
                if buff.get("buff") == "FastBow":
                    try:
                        word = (self.holding() or "") if self.holding is not None else ""
                    except Exception:  # noqa: BLE001
                        word = ""
                    if not any(bow in str(word).lower() for bow in BOW_WORDS):
                        continue
                out.append(buff)
        return out

    def stats(self) -> dict[str, float]:
        """The sum of the stats of everything worn and not broken (READ: a broken piece gives none), with the
        quality's extra Defense and the stats of the buffs that hold now."""
        total: dict[str, float] = {}
        for slot, (entity, key) in self.worn.items():
            if self._whole(entity):
                row = self.items.get(key, {}).get("stats", {})
                for stat, value in row.items():
                    total[stat] = total.get(stat, 0.0) + float(value)
                if slot not in NOT_HIT and PROTECTION_STAT in row:
                    total[PROTECTION_STAT] += self._quality_bonus(entity)
        for buff in self.buffs():
            for stat, value in (buff.get("stats") or {}).items():
                total[stat] = total.get(stat, 0.0) + float(value)
        for stat, value in (self.more() if self.more is not None else {}).items():
            total[stat] = total.get(stat, 0.0) + float(value)
        return total

    def stat(self, name: str) -> float:
        return self.stats().get(name, 0.0)

    def protection(self) -> float:
        """Defense: the DamageReduction of all worn, unbroken clothing added up, at most 100 (READ: DR_Attributes
        state 3). A full set of tier 1 is 20, of tier 4 is 70; the best piece of each slot 71."""
        return min(float(self.rules.get("defense_cap", 100.0)), max(0.0, self.stats().get(PROTECTION_STAT, 0.0)))

    def typed_reduction(self) -> float:
        """The second reduction, of the buffs (coonskin cap at night 5, dire wolf coat by day 15), in per cent.
        READ: MultiplicativeDamageReductionTotal, summed. They name no damage type, so they count against every hit."""
        return min(100.0, sum(float(b.get("damage_reduction_multi") or 0.0) for b in self.buffs()))

    def damage_after(self, damage: float) -> float:
        """What is left of a hit. READ, DR_Component_Damageable function Damage:
        amount x (1 - DamageReduction / 100) x (1 - typed reduction / 100)."""
        return float(damage) * (1.0 - self.protection() / 100.0) * (1.0 - self.typed_reduction() / 100.0)

    def damage_dealt(self, damage: float, kind: str = "", unaware: bool = False) -> float:
        """A hit BY the wearer on an "animal" or a "humanoid". READ, the same function: amount x (1 + typed) x
        (1 + bonus taken), typed = the buffs' damage multi / 100 (dire wolf coat at night 20) + the stat for that kind
        of target (DamageIncrease_Animals, _Humanoids; a share, 0.4 = 40 %), bonus taken = DamageIncrease_UnawareTarget
        when the target does not know of the attacker (DR_Lib_PlayerWeapons state 5)."""
        stats = self.stats()
        typed = sum(float(b.get("damage_dealt_multi") or 0.0) for b in self.buffs()) / 100.0
        typed += stats.get(DAMAGE_STAT.get(kind, ""), 0.0)
        taken = stats.get("DamageIncrease_UnawareTarget", 0.0) if unaware else 0.0
        return float(damage) * (1.0 + typed) * (1.0 + taken)

    def max_health(self, base: float) -> float:
        """READ: DR_Component_Health state 1: (HealthMax + Health_ModHealthMax_Absolute) x (1 + ..._Percent)."""
        stats = self.stats()
        return (float(base) + stats.get("Health_ModHealthMax_Absolute", 0.0)) * (1.0 + stats.get("Health_ModHealthMax_Percent", 0.0))

    def ignored_by(self) -> dict[str, float]:
        """{"Canines": 1250.0, "Bears": 1250.0}: which animals leave the wearer alone, and the distance inside which
        they stop doing so (READ: DCR_Buff_IgnoredBy*, MinIgnoreDistance). Nobody on the server reads it yet."""
        return {b["ignored_by"]: float(b.get("distance") or 0.0) for b in self.buffs() if b.get("ignored_by")}

    def capacity(self) -> int:
        """Slots of the backpack plus those of the worn extra bag."""
        return int(self.bag.kind["slot_count"]) + sum(p.kind["slot_count"] for p in self.pouches.values())

    def clothing(self) -> list[tuple[int, str]]:
        """(entity, key) of every worn piece that takes wear when the player is hit: the six pieces of clothing
        (READ: DR_Equipable_Clothing action 10). Not the extra bag and not the glider."""
        return [pair for slot, pair in self.worn.items() if slot not in NOT_HIT]

    def _made(self, key: str) -> Pouch:
        row = self.items.get(key, {})
        size = row.get("slot_count")
        if not size:
            raise Refused(f"how many slots {key} has is not in the game's files")
        only = None
        if row.get("only"):
            only = [k for word in row["only"] for k in self.filters.get(word, ())]
        return Pouch(size, only, row.get("never") or ())

    def _told(self) -> None:
        self.version += 1
        if self.changed:
            self.changed()
        for tell in list(self.listeners):
            try:
                tell()
            except Exception as ex:  # noqa: BLE001 - a reader must not undo what was put on
                log.warning("[EQUIP] a reader of the change failed: %s: %s", type(ex).__name__, ex)

    # -- changes --
    def equip(self, bag_slot: int, slot: str | None = None) -> str:
        """Puts on the item in `bag_slot` of the backpack. What was worn there goes into that same backpack slot.
        -> what was done, in words. Raises Refused and changes nothing."""
        if bag_slot not in self.bag.slots:
            raise Refused(f"slot {bag_slot} is empty")
        entity, key, count = self.bag.slots[bag_slot]
        fits = self.slots_for(key)
        if not fits:
            raise Refused(f"{key} is nothing to wear")
        if slot is None:
            slot = next((s for s in fits if s not in self.worn and s not in self.locked), fits[0])
        elif slot not in PLAYER_SLOTS:
            raise Refused(f"there is no slot {slot}")
        elif slot not in fits:
            raise Refused(f"{key} does not go into the {slot} slot")
        if slot in self.locked:
            raise Refused(f"the {slot} slot is locked")
        if count != 1:
            raise Refused(f"{count:g} {key} are one stack: only a single one can be put on")      # OURS
        if self.slot_of(entity) is not None:
            raise Refused(f"{key} (entity {entity}) is worn already")
        pouch = self._made(key) if slot == "bag" else None
        old = self.worn.get(slot)
        if old is not None and slot in self.pouches and self.pouches[slot].slots:
            raise Refused(f"the {old[1]} still holds {len(self.pouches[slot].slots)} stacks")      # READ: not while it holds something
        if slot == "glider" and self.gliding:
            raise Refused("the glider is open")
        # from here on nothing can fail: the two places change hands in one go
        if old is None:
            del self.bag.slots[bag_slot]
        else:
            self.bag.slots[bag_slot] = (old[0], old[1], 1.0)
        self.bag.locked.discard(bag_slot)
        self.worn[slot] = (entity, key)
        self.pouches.pop(slot, None)
        if old is not None and slot == "bag" and self.on_pouch:
            self.on_pouch(old[0], None)
        if pouch is not None:
            self.pouches[slot] = pouch
            if self.on_pouch:
                self.on_pouch(entity, pouch)
        said = f"{key} is worn in the {slot} slot" + (f", {old[1]} is back in slot {bag_slot}" if old else "")
        log.info("[EQUIP] %s", said)
        events.tell("equip", item=key, slot=slot)
        self._told()
        return said

    def unequip(self, slot: str, bag_slot: int | None = None) -> str:
        """Takes off what is worn in `slot`, into `bag_slot` or the first free slot of the backpack."""
        if slot not in PLAYER_SLOTS:
            raise Refused(f"there is no slot {slot}")
        if slot not in self.worn:
            raise Refused(f"nothing is worn in the {slot} slot")
        if slot in self.locked:
            raise Refused(f"the {slot} slot is locked")
        entity, key = self.worn[slot]
        if slot in self.pouches and self.pouches[slot].slots:
            raise Refused(f"the {key} still holds {len(self.pouches[slot].slots)} stacks: empty it first")   # READ
        if slot == "glider" and self.gliding:
            raise Refused("the glider is open")
        size = int(self.bag.kind["slot_count"])
        if bag_slot is None:
            bag_slot = next((n for n in range(size) if n not in self.bag.slots), None)
            if bag_slot is None:
                raise Refused("the backpack is full")
        elif not isinstance(bag_slot, int) or isinstance(bag_slot, bool) or not 0 <= bag_slot < size:
            raise Refused(f"slot {bag_slot} is none of the {size} slots")
        elif bag_slot in self.bag.slots:
            raise Refused(f"slot {bag_slot} has something in it")
        del self.worn[slot]
        if self.pouches.pop(slot, None) is not None and self.on_pouch:
            self.on_pouch(entity, None)
        self.bag.slots[bag_slot] = (entity, key, 1.0)
        log.info("[EQUIP] %s is taken off into slot %d", key, bag_slot)
        self._told()
        return f"{key} is taken off into slot {bag_slot}"

    # -- the extra bag as a container --
    def pouch(self) -> Pouch | None:
        return self.pouches.get("bag")

    def stow(self, bag_slot: int, count: float | None = None) -> str:
        """From a slot of the backpack into the worn extra bag: onto a stack of the same kind, else into its first
        free slot. Only what the bag takes (READ: its item filter). Raises Refused and changes nothing."""
        from . import item_moves
        pouch = self.pouch()
        if pouch is None:
            raise Refused("you wear no extra bag")
        if bag_slot not in self.bag.slots:
            raise Refused(f"slot {bag_slot} is empty")
        key = self.bag.slots[bag_slot][1]
        if not pouch.accepts(key):
            raise Refused(f"the {self.worn['bag'][1]} does not take {key}")
        try:
            said = item_moves.move(self.bag, bag_slot, pouch, None, count)
        except item_moves.Refused as ex:
            raise Refused(str(ex)) from None
        pouch.by_hand.add(key)
        self._told()
        return said + f" of the {self.worn['bag'][1]}"

    def unstow(self, pouch_slot: int, count: float | None = None) -> str:
        """From a slot of the extra bag back into the backpack."""
        from . import item_moves
        pouch = self.pouch()
        if pouch is None:
            raise Refused("you wear no extra bag")
        if pouch_slot not in pouch.slots:
            raise Refused(f"slot {pouch_slot} of the bag is empty")
        if self.bring is not None:                       # overflow.py: with a new thing of the game, or the slot would look empty
            # FOUND 28 December (RUN by the recheck of swarm 17): "there is no more space" was the one answer for a full backpack and for
            # full messages, and with an empty backpack it read as if that were full. bring() says which of the two it was.
            key, n = pouch.slots[pouch_slot][1], self.bring(pouch_slot, count)
            if not n:                                    # it gave no reason (the join is over): the words of item_moves.py for no place
                raise Refused("there is no more space")
            return f"{n:g} {key} from slot {pouch_slot} of the bag to the backpack"
        try:
            said = item_moves.move(pouch, pouch_slot, self.bag, None, count)
        except item_moves.Refused as ex:
            raise Refused(str(ex)) from None
        self._told()
        return said + " of the backpack"

    # -- the glider: the game's rule, without the flight itself --
    def glider(self) -> dict | None:
        """The numbers of the worn glider: {"speed_multi", "terminal_velocity"[, "ground_launch"]} (READ: ITF_IGlider)."""
        pair = self.worn.get("glider")
        return dict(self.items.get(pair[1], {}).get("glider") or {}) if pair else None

    def fall_speed(self) -> float | None:
        """How fast the wearer falls at most while gliding (units a second); 1500 with a broken glider (READ:
        GliderOwner state 14, pitch left out). None without a glider."""
        pair = self.worn.get("glider")
        if pair is None:
            return None
        if not self._whole(pair[0]):
            return float(self.rules.get("glider_broken_fall", 1500.0))
        return float((self.glider() or {}).get("terminal_velocity") or 0.0)

    def glide(self, on: bool = True) -> str:
        """Opens or closes the glider. READ (DR_Glider states 3 to 6, action 13): opening costs 1 durability at once,
        then 1 for each full second in the air (`step`). A broken glider does not open here (the game lets it fall at
        1500: `fall_speed`). Whether the player IS in the air the server does not know: the caller says so."""
        pair = self.worn.get("glider")
        if not on:
            if not self.gliding:
                raise Refused("the glider is not open")
            self.gliding = False
            return "The glider is closed."
        if pair is None:
            raise Refused("you wear no glider")
        if self.gliding:
            raise Refused("the glider is open already")
        if not self._whole(pair[0]):
            raise Refused(f"the {pair[1]} is broken")
        self.gliding, self._glide_for = True, 0.0
        left = self._spend(pair)
        numbers = self.glider() or {}
        return (f"The {pair[1]} is open: speed x{numbers.get('speed_multi', 1):g}, falling at most "
                f"{numbers.get('terminal_velocity', 0):g}" + (f", durability {left:g}" if left is not None else "") + ".")

    def _spend(self, pair, amount: float | None = None) -> float | None:
        amount = float(self.rules.get("glider_wear_per_second", 1.0)) if amount is None else amount
        if self.wear is None:
            return None
        try:
            return self.wear(pair[0], pair[1], amount)
        except Exception as ex:  # noqa: BLE001 - broken already, or nobody keeps it
            log.info("[EQUIP] the wear of %s was not counted: %s", pair[1], ex)
            return self.condition(pair[0]) if self.condition is not None else None

    def launch(self) -> str:
        """Condor's Wing II from the ground. READ (DR_Glider_Legendary_VerticalBoost): 3 durability, then 3 seconds
        until the next one. The push itself is the game's (Apply Movement Impulse): nothing here moves the player."""
        pair, numbers = self.worn.get("glider"), self.glider() or {}
        start = numbers.get("ground_launch")
        if pair is None or not start:
            raise Refused("you wear no glider that can be launched from the ground")
        if not self._whole(pair[0]):
            raise Refused(f"the {pair[1]} is broken")
        from . import body_rules                     # ALTA_BODY=launch: 3 s between two
        why = body_rules.launches(self)
        if why:
            raise Refused(why)
        left = self._spend(pair, float(start.get("durability", 3.0)))
        return f"Launched ({start.get('durability', 3):g} durability" + (f", {left:g} left)" if left is not None else ")")

    def step(self, dt: float) -> None:
        """While the glider is open: 1 durability for each full second. At 0 it closes (the game lets the wearer
        fall at 1500 then). Never raises."""
        if not self.gliding:
            return
        pair = self.worn.get("glider")
        if pair is None:
            self.gliding = False
            return
        self._glide_for += max(0.0, float(dt))
        while self.gliding and self._glide_for >= 1.0:
            self._glide_for -= 1.0
            self._spend(pair)
            if not self._whole(pair[0]):
                self.gliding = False
                log.info("[EQUIP] %s broke in the air", pair[1])

    # -- a new character's clothes --
    def start_clothes(self, give, later=None, boots: bool = False, tries: int = 8) -> list[str]:
        """Hands a new character Survivor's Pants and Shirt and puts them on (READ: DR_PlayerContainers 55 to 58;
        `boots`: Survivor's Boots too, OURS). `give(key, 1)` puts one into the backpack (it may take a moment to be
        there); `later(seconds, do)` calls back, None: tried once, now. Done once for a character (`started` is saved).
        -> the keys it asked for."""
        if self.started:
            return []
        wanted = [k for k in list(self.rules.get("start_clothes") or ()) + (["boots_t0"] if boots else [])
                  if self.handles(k) and not any(self.slots_for(k)[0] == s for s in self.worn)]
        asked = [key for key in wanted if give(key, 1)]
        if wanted and not asked:                         # no backpack yet, or no room: tried again at the next join
            return []
        self.started = True

        def put_on(left: int) -> None:
            still = []
            for key in asked:
                if any(k == key for _e, k in self.worn.values()):
                    continue
                at = next((n for n, row in sorted(self.bag.slots.items()) if row[1] == key and row[2] == 1), None)
                try:
                    if at is None:
                        raise Refused("not in the backpack yet")
                    self.equip(at)
                except Refused:
                    still.append(key)
            if still and left > 0 and later is not None:
                later(1.0, lambda: put_on(left - 1))
            elif still:
                log.info("[EQUIP] the starting %s stay in the backpack", ", ".join(still))
        if asked:
            (later(1.0, lambda: put_on(tries)) if later is not None else put_on(0))
            log.info("[EQUIP] a new character: %s", ", ".join(asked))
        return asked

    # -- chat: /gear --
    def answer(self, text: str) -> str | None:
        """`/gear ...` -> a line for the chat; None: not for this module. Raises Refused with the reason."""
        words = text.strip().split()
        if not words or words[0].lower() != "/gear":
            return None
        verb, rest = (words[1].lower() if len(words) > 1 else ""), words[2:]

        def number(n: int, default=None):
            if len(rest) <= n:
                return default
            try:
                return int(float(rest[n]))
            except ValueError:
                raise Refused(f"{rest[n]} is no number") from None
        if verb == "off" and rest:
            return self.unequip(rest[0].lower())
        if verb == "on" and rest:                        # a right click for a hidden run, which has no mouse
            at = next((n for n, row in sorted(self.bag.slots.items()) if row[1] == rest[0].lower()), None)
            if at is None:
                raise Refused(f"there is no {rest[0]} in the backpack")
            return self.equip(at)
        if verb == "bag":
            pouch = self.pouch()
            if pouch is None:
                return "You wear no extra bag."
            rows = [f"{n}. {key} x{count:g}" for n, (_e, key, count) in sorted(pouch.slots.items())]
            takes = "anything" if pouch.only is None else f"{len(pouch.only)} kinds of things"
            return (f"{self.worn['bag'][1]} ({len(pouch.slots)}/{pouch.kind['slot_count']}, takes {takes}): "
                    + (", ".join(rows) or "empty") + ". /gear put <backpack slot> [n], /gear take <bag slot> [n]")
        if verb == "put":
            return self.stow(number(0, -1), number(1))
        if verb == "take":
            return self.unstow(number(0, -1), number(1))
        if verb == "glide":
            return self.glide(not (rest and rest[0].lower() in ("off", "close", "stop")))
        if verb == "launch":
            return self.launch()
        if verb == "look":
            from . import worn_look
            return worn_look.answer(self)
        if verb == "stats":
            rows = [f"{name} {value:g}" for name, value in sorted(self.stats().items())]
            return "Worn stats: " + (", ".join(rows) or "none") + "."
        on = ", ".join(f"{s}: {key}" for s, (_e, key) in sorted(self.worn.items()))
        more = self.typed_reduction()
        return (f"You wear {on or 'nothing'}. Defense {self.protection():g}%" + (f" and {more:g}% more now" if more else "")
                + f", {self.capacity()} slots. /gear on <item> | off <slot> | bag | put | take | stats | look | glide [off] | launch")

    # -- item_moves.ItemMoves.on_equip --
    def equipper(self, other=None):
        """The function for ItemMoves.on_equip: clothing and bags are put on here, everything else goes to `other`
        (weapons.equipper). -> True when something changed."""
        def on_equip(key: str, entity: int, at: int) -> bool:
            if not self.handles(key):
                if other is None:
                    raise Refused(f"{key} is nothing to wear, and nothing else equips it")
                return other(key, entity, at)
            if self.bag.slots.get(at, (None,))[0] != entity:
                raise Refused(f"slot {at} does not hold entity {entity}")
            self.equip(at)
            if self.worn.get("bag", (None,))[0] == entity:
                from . import red_message
                red_message.say(BAG_ON)
            return True
        return on_equip

    # -- saving --
    def dump(self) -> dict:
        return {"worn": {slot: [entity, key] for slot, (entity, key) in self.worn.items()},
                "pouches": {slot: {"slots": {str(n): list(stack) for n, stack in p.slots.items()},
                                   "locked": sorted(p.locked), **({"by_hand": sorted(p.by_hand)} if p.by_hand else {})} for slot, p in self.pouches.items()},
                "started": self.started}

    def load(self, saved: dict) -> None:
        """Takes over what `dump` gave. A row that cannot be true is left out, with a line in the log: an unknown slot, an
        item that does not fit, an entity worn twice, an entity that is also in the backpack (the backpack wins, so a
        thing can never be there twice after a reconnect)."""
        for slot, pouch in self.pouches.items():         # what was registered for the join before
            if self.on_pouch and slot in self.worn:
                self.on_pouch(self.worn[slot][0], None)
        self.worn, self.pouches, self.gliding = {}, {}, False
        saved = saved or {}                              # a save from before "started" was kept: who wears something began long ago
        self.started = bool(saved["started"]) if "started" in saved else bool(saved.get("worn"))
        in_bag = {stack[0] for stack in self.bag.slots.values()}
        for slot, pair in (saved or {}).get("worn", {}).items():
            try:
                entity, key = int(pair[0]), str(pair[1])
            except (TypeError, ValueError, IndexError):
                log.warning("[EQUIP] saved %s: %r is left out", slot, pair)
                continue
            if slot not in PLAYER_SLOTS or slot not in self.slots_for(key) or entity in in_bag \
                    or self.slot_of(entity) is not None:
                log.warning("[EQUIP] saved %s: %s (entity %d) is left out", slot, key, entity)
                continue
            self.worn[slot] = (entity, key)
        for slot, row in (saved or {}).get("pouches", {}).items():
            size = self.items.get(self.worn.get(slot, (0, ""))[1], {}).get("slot_count")
            if slot != "bag" or not size:
                continue
            pouch, taken = self._made(self.worn[slot][1]), in_bag | {e for e, _ in self.worn.values()}
            for n, stack in (row.get("slots") or {}).items():
                try:
                    n, stack = int(n), (int(stack[0]), str(stack[1]), float(stack[2]))
                except (TypeError, ValueError, IndexError):
                    continue
                if 0 <= n < size and stack[2] > 0 and stack[0] not in taken:
                    pouch.slots[n] = stack
            pouch.locked = {int(n) for n in row.get("locked", ()) if int(n) in pouch.slots}
            pouch.by_hand = {k for k in row.get("by_hand", ()) if any(stack[1] == k for stack in pouch.slots.values())}
            self.pouches[slot] = pouch
        if "bag" in self.worn and "bag" not in self.pouches:     # worn, and nothing was saved of what it held
            try:
                self.pouches["bag"] = self._made(self.worn["bag"][1])
            except Refused:
                pass
        for slot, pouch in self.pouches.items():
            if self.on_pouch:
                self.on_pouch(self.worn[slot][0], pouch)
        self.version += 1
        from . import clothing_look                      # ALTA_CLOTHING_MESHES: nothing when it is off
        clothing_look.told(self)

    # -- the look: NOT SEEN IN THE GAME --
    def look_plan(self) -> list[dict]:
        """What the game would need to draw each worn piece, in plain words and names (READ, nothing sent):
        the item entity (root script 216 DR_Equipable_Clothing with its parts 832, 160, 66, 82) must exist for the
        player; the item's script 66 must have EquipSlot (member 4, an entity) = a slot entity (script 106) whose
        Data.Owner is the player's body; then script 832's part MMOApplier runs ON THE BODY and adds the item's mesh
        object (`mesh_3p`) to the body scene."""
        return [{"slot": slot, "entity": entity, "item": key, "mesh_3p": self.items.get(key, {}).get("mesh_3p"),
                 "script": EQUIPABLE_SCRIPT, "member": EQUIP_SLOT_MEMBER} for slot, (entity, key) in self.worn.items()
                if slot not in NOT_HIT]

    def look_values(self, slot_entities: dict[str, int]) -> dict:
        """NOT SEEN IN THE GAME. With ALTA_EQUIPMENT_LOOK=1: {item entity: {66: {4: EntityRef(slot entity)}}}, the one
        variable that tells a clothing item where it is worn. Only an entity value, a kind that is written already for
        the weapon manager (inventory.EntityRef). `slot_entities` is {our slot name: number of the slot entity the
        master made}. It stops here: the slot entities for clothing (script 106 with Owner = the body) and the
        clothing items' own scripts (216, 832) are not made by anything on the server yet, and the part MMOApplier of
        832 has no script number of its own in the files (NetId none), so its branch bits on the body are not known."""
        if not _on("ALTA_EQUIPMENT_LOOK"):
            return {}
        from .inventory import EntityRef
        return {row["entity"]: {EQUIPABLE_SCRIPT: {EQUIP_SLOT_MEMBER: EntityRef(slot_entities[row["slot"]])}}
                for row in self.look_plan() if row["slot"] in slot_entities}


def from_env(bag, condition=None, changed=None, items: dict | None = None) -> Equipment | None:
    """The player's equipment, or None when ALTA_EQUIPMENT is off or there is no backpack."""
    global _now
    _now = None
    if not _on("ALTA_EQUIPMENT") or bag is None:
        return None
    worn = _now = Equipment(bag, items, condition, changed)
    log.info("[EQUIP] on: %d things can be worn, %d slots", sum(1 for k in worn.items if worn.handles(k)), len(PLAYER_SLOTS))
    return worn


# -- for the readers of the stats: each is one line where it is used, and does nothing while equipment is off --
def now() -> Equipment | None:
    return _now


def with_worn(stats: dict | None) -> dict:
    """The stats a loot roll is given, plus what the worn pieces add (READ: the game sums a stat over everything that
    gives it, so the miner's hat's MiningYield 0.1 is added to the pickaxe's own). The same dict when nothing is worn.
    HOOK: ds/world/gathering.py, where the tool's stats go into `roll`."""
    stats = stats or {}
    if _now is None:
        return stats
    try:
        worn = _now.stats()
    except Exception:  # noqa: BLE001 - gathering comes first
        return stats
    worn.pop(PROTECTION_STAT, None)
    if not worn:
        return stats
    out = dict(stats)
    for name, value in worn.items():
        out[name] = out.get(name, 0) + value
    return out


def damage_dealt(damage: float, kind: str = "", unaware: bool = False) -> float:
    """A hit by the player on an "animal" or a "humanoid", with what the worn pieces add; unchanged without them."""
    try:
        return damage if _now is None else _now.damage_dealt(damage, kind, unaware)
    except Exception:  # noqa: BLE001
        return damage


def max_health(base: float) -> float:
    try:
        return base if _now is None else _now.max_health(base)
    except Exception:  # noqa: BLE001
        return base


def join(server, game=None) -> None:
    """Hangs the worn things on the rest of the server, once per join. Everything it uses is asked for by name and may
    be missing. HOOK: ds/world/gameplay.py, after `g._join_combat()`: `equipment.join(server, g)`.
      - the extra bag is a container of item_moves (the game's Move may name it; /gear put and take use it);
      - day and night for the buffs (habitat.sky), the weapon in the hand for FastBow;
      - a hit by the player counts the worn damage stats (a hook on combat.strike, hooks.py);
      - the worn Max Health (albino coat +25) is the player's maximum;
      - the glider wears through durability.py, and `step` is called with the world's plans;
      - ALTA_START_CLOTHES: a new character's two (or three) pieces."""
    worn = _now
    if worn is None:
        return
    from . import clothing_look                          # ALTA_CLOTHING_MESHES: nothing when it is off
    clothing_look.joined(worn, getattr(server, "world", None))
    world = getattr(server, "world", None)
    wear = getattr(game, "durability", None) if game is not None else getattr(server, "durability", None)
    moves = getattr(server, "item_moves", None)
    if moves is not None:
        def on_pouch(entity: int, pouch) -> None:
            if pouch is None:
                moves.containers.pop(entity, None)
            else:
                moves.containers[entity] = pouch
        worn.on_pouch = on_pouch
        for slot, pouch in worn.pouches.items():
            on_pouch(worn.worn[slot][0], pouch)
    if world is not None:
        def is_day() -> bool:
            from . import habitat
            return not habitat.sky(habitat.now(world)).night
        worn.is_day = is_day
    anim = getattr(server, "body_anim", None)
    worn.holding = lambda: getattr(getattr(anim, "held", None), "word", "") or ""
    if wear is not None:
        def spend(entity: int, key: str, amount: float):
            return wear.use(entity, key, "melee", amount)        # "melee" costs 1 a use: `amount` is the durability
        worn.wear = spend
    combat = getattr(server, "combat", None)
    hits = hooks.on(combat, "strike") if combat is not None else None
    if hits is not None and not hits.has("worn stats"):
        def worn_strike(strike, number, damage, *more, **named):
            try:
                thing = combat.world.things.get(number)
                own = getattr(getattr(server, "stable", None), "number", None)
                if thing is not None and damage > 0 and damage < 1e5 and number != own:   # not the /kill of the chat, not the own horse
                    damage = damage_dealt(damage, "animal" if combat._is_creature(thing) else "humanoid")
            except Exception as ex:  # noqa: BLE001 - the shot comes first
                log.warning("[EQUIP] the worn damage stats were not counted: %s: %s", type(ex).__name__, ex)
            return strike(number, damage, *more, **named)
        # 20: inside the meal (survival.py, 10), so the worn stats count on what the meal made of the damage (a hit of
        # 100,000 or more, the chat's /kill, is judged AFTER the meal); outside the own animal (gameplay.py, 30).
        hits.add(worn_strike, order=20, name="worn stats", kind="around")
    health = getattr(world, "health", None)
    if health is not None:
        base = getattr(world, "_equipment_base_health", None)
        if base is None:
            base = world._equipment_base_health = float(health.maximum)

        def fit_health() -> None:
            most = max(1.0, worn.max_health(base))
            if most != health.maximum:
                health.maximum = most
                health.current = min(health.current, most)
                health.version += 1
                log.info("[EQUIP] max health is %g", most)
        worn.listeners.append(fit_health)
        fit_health()
    if world is not None and hasattr(world, "at"):
        def tick(last=[world.clock]) -> None:  # noqa: B006 - the time of the last tick is kept here
            if _now is not worn:
                return                                   # another join took over
            worn.step(world.clock - last[0])
            last[0] = world.clock
            world.at(world.clock + 0.5, tick)
        world.at(world.clock + 0.5, tick)
        mode = switches.text("ALTA_START_CLOTHES", "0").strip().lower()
        if mode not in ("", "0", "off", "no", "false") and game is not None:
            def begin(tries: int = 6) -> None:
                if _now is not worn or worn.started:
                    return
                if getattr(server, "giver", None) is None and tries > 0:    # the backpack is not ready yet
                    world.at(world.clock + 3.0, lambda: begin(tries - 1))
                    return
                from . import pickup                     # ALTA_PICKUP: what a new character wears is not a find
                with pickup.quietly():
                    worn.start_clothes(game.give_item, lambda seconds, do: world.at(world.clock + seconds, do),
                                       boots=mode == "boots")
            world.at(world.clock + 3.0, begin)
