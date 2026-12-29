"""The places round the body in the character window: what is worn, and the weapons and tools on the keys 1 to 6 (24 December 2026).

  ALTA_PAPER_DOLL=1    off by default. Needs ALTA_WINDOWS with character. Clothing needs ALTA_EQUIPMENT too, weapons ALTA_WEAPON_ITEM.

How the game does it (READ: emulator_out/swarm4/game-side/reader/out, the files named):
- DR_PlayerContainers states 0 to 16: each place is a thing of its own, recipe DCR_EquipmentSlot_*, owned by the player.
- DR_Component_EquipmentSlotOwner (312, made by the body) keeps the list of them: variable 0, handed out by state 1.
- DR_CharacterPanel part RootScript_Proxy2 state 2 goes through that list; its part EachEquipmentSlot asks each thing for its picture
  (procedure GetWidget) and puts it into the window's child of the name in the recipe (UISlotName, "EquipmentSlot_Hat").
  All of this is below a "predicting client only" state: the game runs it alone, as it does the grid of the backpack.
- DR_IEquipmentSlotDefault (106): the thing's script. GetWidget lives in a client-only part too (state 10). It shows EquippedItem, and takes
  the item's tile out of the thing's own one-place container (24, GetSlotWidget 0), the script that also draws the backpack.
So nothing here is a procedure the server would have to announce (what menus.WHY_NOT was afraid of): the server only sends the things.

Moving: the tile is a container's tile, so a drag from the backpack onto a place is told as ItemContainer_RequestMove with the place's number,
and a right click as RequestPrimaryAction. `answer` puts on and takes off by equipment.py and weapons.py. ALTA_WEAPON_OFF=1: a weapon
can be taken off too (weapons.take_off); without it, only by putting another in its place.

OURS: an empty place is sent as well, so that something can be dragged onto it; the places are in the game a moment before the list names them."""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.doll")

SWITCH = "ALTA_PAPER_DOLL"
OWNER, OWNER_SHAPE, O_SLOTS, OWNER_BITS = 312, (5, 2), 0, 1 << 0 | 1 << 2
SLOT, SLOT_SHAPE, CONTAINER, CONTAINER_BITS = 106, (30, 10), 24, 45
S_STACK, S_TYPES, S_ITEM, S_OWNER, S_PLAYER = 0, 3, 6, 7, 8
# [6] its container, [14] takes the owner in, [15] hands itself out; [7] the container is empty, [12] nothing is in it; [18] something is
SLOT_BITS, EMPTY_BITS, FULL_BITS = 1 << 5 | 1 << 14 | 1 << 20, 1 << 10 | 1 << 12, 1 << 22
FIRST = 9080                                             # 9080 to 9096, in the order of PLACES. 9100 on are the letters' (mail_window),
                                                         # up to 9079 and from 9400 the worn things' (gameplay.WORN_IDS)
BEFORE = 0.6                                             # seconds a thing is in the game before something names it (give.py)
_TYPE = "/Game/Alta/Gameplay/Core/Items/Equip/Slots/STUI_EquipType_{0}.STUI_EquipType_{0}"
# the place's recipe (inventory.ITEMS) -> (its equip type, equipment.py's slot or weapons.py's number)
PLACES = {
    "slot_hat": ("Apparel_Hat", "hat"), "slot_coat": ("Apparel_Coat", "coat"), "slot_shirt": ("Apparel_Shirt", "shirt"),
    "slot_gloves": ("Apparel_Gloves", "gloves"), "slot_pants": ("Apparel_Pants", "pants"), "slot_boots": ("Apparel_Boots", "boots"),
    "slot_glider": ("Glider", "glider"),
    "slot_primary1": ("Weapon_Primary", 1), "slot_primary2": ("Weapon_Primary", 2), "slot_secondary": ("Weapon_Secondary", 3),
    "slot_tool_wood": ("Tool_Wood", 4), "slot_tool_mining": ("Tool_Mining", 5), "slot_tool_fishing": ("Tool_Fishing", 6),
    "slot_tool_skinning": ("Tool_Skin", None), "slot_tool_heals": ("Tool_Heals", None), "slot_light": ("Light", None),
    "slot_auxiliary": ("Weapon_Auxiliary", None),        # None: the place stays empty, unless quick_slots.py has it (Q, E, T)
}
_now: "PaperDoll | None" = None


def enabled() -> bool:
    return switches.on(SWITCH)


def body_scripts(extra: str) -> str:
    """The body's extra scripts plus the one that keeps the list of places. At the end: the others keep their numbers."""
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    return f"{extra},{OWNER}" if enabled() and extra.strip() and str(OWNER) not in have else extra


def _shape(netid: int) -> dict:
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    shape = script_state.state_for(sim.ADIC_RECORDS[netid], 2)
    if shape is None:
        raise ValueError(f"no recorded shape for script {netid}")
    return shape


def live_state(netid: int, state: dict) -> dict | None:
    """The list of places, for the body's script 312; None for every other script."""
    if netid != OWNER or (state.get("branch_bits"), state.get("var_members")) != OWNER_SHAPE:
        return None
    from .inventory import EntityRef, ListOf
    places = _now.named() if _now is not None else []
    return dict(state, branch_value=OWNER_BITS, var_values={O_SLOTS: ListOf(*map(EntityRef, places))} if places else {})


class PaperDoll:
    """One for each join. What is worn is asked for at each sending, so it can never say something else than the server."""

    def __init__(self, server) -> None:
        self.server, self.world, self.bag = server, server.world, server.world.bag
        self.giver, self.panels = server.giver, server.panels
        self._ready: set[int] = set()                    # things the game has had for long enough to be named
        self._things = self.world.things                 # sim.new_game makes a new one: then this join is over
        self._type_of: dict = {}

    def here(self) -> bool:
        return _now is self and self.world.things is self._things

    def named(self) -> list[int]:
        return [n for n in range(FIRST, FIRST + len(PLACES)) if n in self._ready] if self.here() else []

    # -- what is in a place --
    def _worn(self):
        return getattr(self.server, "equipment", None)

    def _anim(self):
        anim = getattr(self.server, "body_anim", None)
        return anim if getattr(anim, "items", False) and hasattr(anim, "slots") else None

    def item_in(self, place: str) -> int | None:
        """The number of the thing that is in this place now."""
        what = PLACES[place][1]
        if what is None:
            from . import quick_slots                    # ALTA_QUICK_SLOTS
            return quick_slots.item_in(place)
        if isinstance(what, str):
            pair = self._worn().worn.get(what) if self._worn() is not None else None
            return pair[0] if pair else None
        anim = self._anim()
        return anim.entity.get(what) if anim is not None and what in anim.slots else None

    def instances(self, place: str) -> list:
        """The scripts of one place: the place itself (106) and its container with room for one thing (24)."""
        from . import inventory, quick_slots
        from .inventory import EntityRef, ListOf, Optional_, SlotMap, item_stack
        from .spawns import interface_count
        item, many = self.item_in(place), quick_slots.count_in(place)
        # A weapon has been in the game since the join or came out of the backpack; a worn thing may just have been made.
        if item is not None and (item not in self.world.producer.entities or
                                 (isinstance(PLACES[place][1], str) and item not in self._ready)):
            item = None                                  # not in the game (yet): the place is empty for a moment
        body = self.giver.body_id
        values = {S_OWNER: EntityRef(body), S_PLAYER: EntityRef(body), S_TYPES: ListOf(self._type_of[place])}
        named = {"SlotCount": Optional_(1.0), "GridBased": True, "SupportSoftLocking": True, **inventory._IC_NO_SLOT}
        if item is not None:
            values.update({S_STACK: Optional_(item_stack(item, many)), S_ITEM: EntityRef(item)})
            named["Ledger"] = SlotMap({0: item_stack(item, many)})
        count = interface_count(inventory.ITEMS[place]["guid_bytes"])
        own = {"id": 1, "script": SLOT, "entry": 0, "interfaces": count, "state": dict(
            _shape(SLOT), branch_value=SLOT_BITS | (EMPTY_BITS if item is None else FULL_BITS), var_values=values)}
        if PLACES[place][1] is None and not quick_slots.holds(place):
            return [own]                                 # nothing can be put there: only its outline, which 106 draws alone
        return [own,
                {"id": 2, "script": CONTAINER, "entry": 0, "interfaces": count, "state": dict(
                    _shape(CONTAINER), branch_value=inventory._IC_BRANCH_SIMULATED,
                    var_values={inventory._IC_SIMULATED[k]: v for k, v in named.items()})}]

    # -- the things in the game --
    def start(self) -> None:
        from . import inventory, producer, sim
        if (_shape(OWNER)["branch_bits"], _shape(OWNER)["var_members"]) != OWNER_SHAPE or \
                (_shape(SLOT)["branch_bits"], _shape(SLOT)["var_members"]) != SLOT_SHAPE or \
                _shape(CONTAINER)["branch_bits"] != CONTAINER_BITS:
            raise ValueError("a script is recorded with another shape than this file was written for")
        for place, (kind, _) in PLACES.items():
            number = sim.name_to_netid(_TYPE.format(kind))
            if number is None:
                raise ValueError(f"the equip type {kind} has no number in the game's dictionary")
            self._type_of[place] = inventory.AssetRef(number)
        for n, place in enumerate(PLACES):               # read anew at each sending (inventory.Bag._entity)
            self.bag.live[FIRST + n] = lambda place=place: self.instances(place)
        numbers = {FIRST + n: place for n, place in enumerate(PLACES)}
        producer.try_out([self.bag._entity(n, place, 1) for n, place in numbers.items()])
        self._add(numbers)
        before = self.bag.in_hands
        self.bag.in_hands = lambda: list(before()) + self._worn_things()      # what is worn stays in the game (give._tidy)
        if self._worn() is not None:
            self._worn().listeners.append(self.look)
        self.look()

    def _worn_things(self) -> list[int]:
        worn = self._worn()
        return [e for e, _ in worn.worn.values()] if worn is not None and self.here() else []

    def _add(self, numbers: dict) -> None:
        """Puts these things {number: key of ITEMS} into the game; they may be named a little later."""
        world, prod = self.world, self.world.producer
        new = {n: key for n, key in numbers.items() if n not in prod.entities}
        if not new:
            return self._name(numbers)
        appear = max(1, prod.frame_index + 1)
        each = {n: self.giver._bits_of(self.bag, n, key, appear) for n, key in new.items()}
        if world.room_bits is not None:
            if world.used_bits(wild=False) + sum(each.values()) + world.THING_BITS > world.room_bits:
                raise ValueError(f"the messages to the game have no room for {len(new)} things more ({sum(each.values())} bits)")
            world.room_bits -= sum(each.values())
        for n, key in new.items():
            e = self.bag._entity(n, key, appear)
            e.ds_leader = self.giver.body_id             # the game replays the player and what it carries together
            prod.add_entity(e)
            if n < FIRST or n >= FIRST + len(PLACES):    # a worn thing: give.py counts it with what is carried from now on
                self.giver._bits[n] = each[n]
                if world.carried_bits is not None:
                    world.carried_bits += each[n]
        world.at(world.clock + BEFORE, lambda: self._name(numbers))
        log.info("[DOLL] %d things more in the game, %d bits", len(new), sum(each.values()))

    def _name(self, numbers) -> None:
        if self.here() and not self._ready >= set(numbers):
            self._ready |= set(numbers)
            self.panels._changed()

    def look(self) -> None:
        """What is worn or held has to be in the game: a thing of a saved game has only a number of the server's until now."""
        if not self.here():
            return
        wanted = {e: key for e, key in self._worn().worn.values()} if self._worn() is not None else {}
        missing = {e: key for e, key in wanted.items() if e not in self._ready}
        if missing:
            try:
                self._add(missing)
            except Exception as ex:  # noqa: BLE001 - it is worn all the same, it is only not shown
                log.warning("[DOLL] not shown: %s: %s", type(ex).__name__, ex)

    # -- the mouse --
    def place(self, entity: int) -> str | None:
        return list(PLACES)[int(entity) - FIRST] if entity is not None and FIRST <= entity < FIRST + len(PLACES) else None

    def _room(self, bits: int) -> bool:
        """Room in the messages for one row more in the backpack, and then it is taken (as item_moves.move does it)."""
        world = self.world
        if world.room_bits is not None:
            if world.used_bits() + bits > world.room_bits:
                return False
            world.room_bits -= bits
            if getattr(world, "carried_bits", None) is not None:
                world.carried_bits += bits
        return True

    def answer(self, moves, kind: str, v: dict, source: int) -> str | None:
        from .equipment import Refused as NotWorn
        from .item_moves import Refused, stack_in
        if kind == "Move":
            out_of, into = self.place(v["SourceContainer"]), self.place(v["DestinationContainer"])
        else:
            out_of, into = self.place(v["Container"] if kind == "Drop" else source), None
        if out_of is None and into is None:
            return None
        try:
            if into is not None:
                if out_of is not None or v["SourceContainer"] != self.bag.backpack_id or v["SourceSlot"] is None:
                    raise Refused("only a thing out of the backpack can be put there")
                at, to = int(v["SourceSlot"]), PLACES[into][1]
                entity, key, _ = stack_in(self.bag, at)
                from . import quick_slots
                if (quick := quick_slots.now()) is not None and quick_slots.holds(into):
                    return quick.onto(into, at, v.get("SplitMode") or 0)
                if to is None:
                    raise Refused(f"nothing can be put into {into} yet")
                if isinstance(to, str):
                    if self._worn() is None:
                        raise Refused("clothing is off (ALTA_EQUIPMENT=1)")
                    return self._worn().equip(at, to)
                from . import weapons
                word = weapons.weapon_of(key)
                if word is None or to not in weapons.WEAPONS[word].slots:
                    raise Refused(f"{key} does not go there")
                if moves.on_equip is None or not moves.on_equip(key, entity, at):
                    raise Refused(f"{key} was not taken in the hand")
                return f"{key} is on a weapon key"
            slot = PLACES[out_of][1]
            if kind not in ("Move", "PrimaryAction"):
                raise Refused(f"no answer to {kind} for what is worn")
            from . import quick_slots
            if (quick := quick_slots.now()) is not None and quick_slots.holds(out_of):
                if kind == "Move" and v["DestinationContainer"] != self.bag.backpack_id:
                    raise Refused("it goes only into the backpack")
                to = v.get("DestinationSlot") if kind == "Move" else None
                return quick.off(out_of, None if to is None else int(to), (v.get("SplitMode") or 0) if kind == "Move" else 0)
            if slot is None or (isinstance(slot, str) and self.item_in(out_of) is None):
                raise Refused("nothing is in that place")
            if not isinstance(slot, str) and not switches.on("ALTA_WEAPON_OFF"):
                raise Refused("a weapon goes back into the backpack only when another takes its place")
            if kind == "Move" and v["DestinationContainer"] != self.bag.backpack_id:
                raise Refused("what is worn goes only into the backpack")
            to = v.get("DestinationSlot") if kind == "Move" else None
            if not isinstance(slot, str):
                from . import weapons
                return weapons.take_off(self._anim(), self.bag, slot, None if to is None else int(to), self._room)
            return self._worn().unequip(slot, None if to is None else int(to))
        except NotWorn as ex:
            raise Refused(str(ex)) from None


def is_place(entity: int) -> bool:
    """Is it one of the places of the character window that is open now?"""
    return _now is not None and _now.here() and _now.place(entity) is not None


def answer(moves, kind: str, v: dict, source: int) -> str | None:
    """HOOK: item_moves.ItemMoves._answer. None: it is not about a place of the character window."""
    if kind == "Drag" or _now is None or not _now.here():
        return None
    return _now.answer(moves, kind, v, source)


def joined(server) -> PaperDoll | None:
    """HOOK: ds/server.py, once per join, after the clothing is there. None: off, or it cannot be sent."""
    global _now
    _now = None
    world = getattr(server, "world", None)
    if not enabled() or world is None or world.bag is None or getattr(server, "giver", None) is None or server.panels is None:
        return None
    if world.bag.mode != 2:
        log.warning("[DOLL] the backpack is not sent in Simulated mode: the character window stays empty")
        return None
    try:
        _now = PaperDoll(server)
        _now.start()
        return _now
    except Exception as ex:  # noqa: BLE001 - the player comes first
        _now = None
        log.warning("[DOLL] the character window stays empty: %s: %s", type(ex).__name__, ex)
        return None
