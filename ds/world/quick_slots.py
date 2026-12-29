"""The three small slots beside the weapon: Q heals, E throws, T is the light (24 December 2026).

  ALTA_QUICK_SLOTS=1       the slots are real: a stack is EITHER in the backpack OR in its slot. Off by default: without it
                           nothing here does anything and no byte changes (Q and E then use the backpack, as before).
  ALTA_QUICK_HUD=icons,counts,more,cooldown      what the HUD is told of them, each part by itself (off by default;
                           `all` is all four):
      icons      the pictures the game's dictionary has a number for (bandage, torch, tomahawk of bone, iron and steel, candle)
      counts     how many of Q and E are left
      more       the pictures without a number too, announced while the thing is in its slot (19900 to 19908)
      cooldown   the clock over E after a throw
  ALTA_LIGHT_ICON=lantern     the T slot alone (off by default): the lantern's picture, which has no dictionary number (announced as
                           19901, as `more` does)
  ALTA_KNIFE_PLACE=1       the skinning knife has its place in the character window too (READ STUI_EquipType_Tool_Skin): a right click puts
                           it there, and skinning finds it there. The place is sent as that of the bandage is. Off by default
  The light in the hand is torch.py.

READ (emulator_out/swarm4/game-side/reader/out):
- What fits (item recipes, ITF_IEquipable.ValidEquipTypes): Q STUI_EquipType_Tool_Heals: bandage, primitive poultice. E
  Weapon_Auxiliary: the tomahawks, the throwing knives, both fire bombs, dynamite, the candle, the climbing hook. T Light: torch, lantern.
- DR_PlayerBody_HUD state 33 hands the HUD AuxItem, HealItem and LightItem: icon, count, cooldown. As Simulated these are members
  15, 16, 17 (pictures), 29 and 30 (counts), 28 and 2 (cooldown) of script 279. Member 26, the weapon card, goes the same way and is SEEN.
- DR_PlayerContainers Proxy5 [15] and Proxy6 [17]: what is picked up goes first onto the same thing in an equipment slot, up to its
  greatest stack ("to fill up stacks of things you already have equipped such as bandages or tomahawks"), then into the backpack.
- DR_Bandage: one off the slot when the time is over; nothing fetches the next stack out of the backpack.
- The same state gives the light a picture only: the game has no mark for a burned-out one there. The client
  also works the light's picture out by itself (DR_IEquipmentSlotDefault [0] [3]). INFERRED: with `icons` alone the server says
  "none" for the lantern, whose picture has no number, and the client says the lantern, so it comes and goes; `more` ends that.
So the key of an EMPTY slot does nothing but say so, and a slot that runs out stays empty until something is put into it (a right click,
or a drag in the character window). OURS: the words of that line."""
from __future__ import annotations

import logging
import os

from . import events, inventory
from .. import switches

log = logging.getLogger("ds.quick")

SWITCH, SHOW = "ALTA_QUICK_SLOTS", "ALTA_QUICK_HUD"
KNOWN = ("icons", "counts", "more", "cooldown")          # what the game shows, and `all`
PLACES = {"slot_tool_heals": "heals", "slot_auxiliary": "aux", "slot_light": "light"}       # paper_doll.PLACES -> our name
EQUIP = {"Tool_Heals": "heals", "Weapon_Auxiliary": "aux", "Light": "light"}
WORD = {"heals": "heal", "aux": "auxiliary", "light": "light"}                              # what events.py is told
KNIFE_SWITCH, KNIFE_ROWS = "ALTA_KNIFE_PLACE", ((PLACES, "slot_tool_skinning", "knife"), (EQUIP, "Tool_Skin", "knife"), (WORD, "knife", "tool"))
NUMBERS = range(9960, 9980)                              # entities: things that come out of a saved game right into a slot, and lit torches
BEFORE = 0.6                                             # seconds a thing is in the game before something names it (give.py)
HUD, HUD_MEMBERS = 279, 42
COOLDOWN, ICON, COOLDOWN_MOST, COUNT = 2, {"aux": 15, "heals": 16, "light": 17}, 28, {"aux": 29, "heals": 30}
_ICONS = "/Game/Alta/UI/Icons/Generated/NoCapture/IconAssets/"
_KNIFE = "/Game/Alta/UI/Icons/Generated/StaticMeshCustomized/IconAssets/ICO_Weapon_ThrowingKnife_SteelKnife_A"
# --- announced numbers: 19900 to 19908, project-status/05-entity-sync/ANNOUNCING_NUMBERS.md. A number keeps its meaning. ---
ANNOUNCED = {_ICONS + "ICO_Heal_PrimitivePoultice": 19900, _ICONS + "ICO_Weapon_Lantern": 19901, _ICONS + "ICO_Weapon_Tomahawk_T3": 19902,
             _ICONS + "ICO_Weapon_Molotov_T3": 19903, _ICONS + "ICO_Weapon_Molotov_T4": 19904, _ICONS + "ICO_Weapon_Dynamite": 19905,
             _ICONS + "ICO_Weapon_ClimbingHook": 19906, _KNIFE: 19907, _ICONS + "ICO_Weapon_Tomahawk_Base": 19908}
_now: "QuickSlots | None" = None


def enabled() -> bool:
    return switches.on(SWITCH)


def shows() -> frozenset:
    said = switches.text(SHOW).strip().lower()
    if said == "all":
        return frozenset(KNOWN)
    return frozenset(w for w in said.replace("+", ",").replace(" ", ",").split(",") if w in KNOWN)


def now() -> "QuickSlots | None":
    """The slots of the join that is in; None: the switch is off."""
    return _now if _now is not None and _now.here() else None


def slot_of(key: str) -> str | None:
    """"heals", "aux", "light", or None: it goes into none of the three."""
    from . import item_catalog
    for kind in item_catalog.rows().get(key, {}).get("equip") or ():
        if (name := EQUIP.get(kind.removeprefix("STUI_EquipType_"))) is not None:
            return name
    return None


def name_of(key: str) -> str:
    from . import item_catalog
    return item_catalog.rows().get(key, {}).get("name") or key


def icon_path(key: str) -> str | None:
    from . import item_catalog
    icon = item_catalog.rows().get(key, {}).get("icon")
    return None if not icon else _KNIFE if _KNIFE.endswith("/" + icon) else _ICONS + icon


class QuickSlots:
    """One for each join. `held` {"heals" | "aux" | "light": (item's number, key, count)}."""

    def __init__(self, server) -> None:
        self.server, self.world, self.bag = server, server.world, server.world.bag
        self.giver, self.panels = server.giver, server.panels
        self._things = self.world.things                 # sim.new_game makes a new one: then this join is over
        self.held: dict[str, tuple] = {}
        self.odd: list = []                              # (slot, row) of the save this server cannot use: written back as they are
        self._late: set[int] = set()                     # numbers the game has not had for long enough to be told of
        self.cool: tuple | None = None                   # (seconds, chaser) of E
        self.torch = None                                # torch.Torch
        self.saved = False                               # world_save.py has registered the slots: else see `outside`
        self._free = iter(NUMBERS)                       # each number once in a join, as give.py does it
        self.take_quick = self._one_off                  # healing.py: "this bag is a slot"

    def here(self) -> bool:
        return _now is self and self.world.things is self._things and self.world.bag is self.bag

    # -- telling --
    def changed(self) -> None:
        self.panels._changed()

    # -- questions --
    def entities(self) -> set:
        return {row[0] for row in self.held.values()}

    def key(self, name: str) -> str | None:
        return self.held[name][1] if name in self.held else None

    def count(self, name: str) -> float:
        return self.held[name][2] if name in self.held else 0.0

    # -- in and out --
    def _set(self, name: str, row: tuple | None) -> None:
        """The one place where a slot changes."""
        old = self.held.get(name)
        if row is None:
            self.held.pop(name, None)
        else:
            self.held[name] = row
        if name == "light" and self.torch is not None and (row is None or old is None or old[0] != row[0]):
            self.torch.other(old)                        # another one, or none: what burned is out

    def put(self, at: int, count: float | None = None) -> str:
        """The stack in backpack slot `at`, or `count` of it, goes into the slot it fits. What was there goes back to where it
        came from. Raises Refused and changes nothing."""
        from .item_moves import Refused, _put, most, stack_in
        bag = self.bag
        entity, key, there = stack_in(bag, at)
        name = slot_of(key)
        if name is None:
            raise Refused(f"{key} goes into none of the three slots")
        count = there if count is None else min(count, there)
        if not count > 0:
            raise Refused("nothing of it is to be moved")
        locked, old = at in bag.locked, self.held.get(name)
        if old is not None and old[1] == key and most(key) > 1:
            count = min(count, most(key) - old[2])
            if count < 1:
                raise Refused(f"the slot is full of {name_of(key)}")
            row, back = (old[0], key, old[2] + count), None
        else:
            if old is not None and count < there:
                raise Refused("something else is in that slot: put the whole stack there")
            row, back = (entity, key, count), old
        left = there - count
        self._room(1 if left > 0 and old is None else 0)
        self._set(name, row)
        _put(bag, at, (entity, key, left) if left > 0 else back, locked and left > 0)
        log.info("[QUICK] %s: %g %s from backpack slot %d%s", name, count, key, at, f", {back[1]} went back" if back else "")
        events.tell("equip", item=key, slot=WORD[name])
        return f"{count:g} {key} in the {WORD[name]} slot"

    def take_off(self, name: str, to: int | None = None, count: float | None = None) -> str:
        """The stack of a slot goes into the backpack: onto `to`, or to where there is room."""
        from .item_moves import Refused, _put, most
        bag = self.bag
        if name not in self.held:
            raise Refused("nothing is in that slot")
        entity, key, there = self.held[name]
        count = there if count is None else min(count, there)
        if to is None:
            to = next((n for n, (_e, k, c) in sorted(bag.slots.items()) if k == key and c + count <= most(key)), None)
        if to is None:
            to = next((n for n in range(bag.kind["slot_count"]) if n not in bag.slots), None)
        if to is None:
            raise Refused("there is no more space")
        if not 0 <= to < bag.kind["slot_count"]:
            raise Refused(f"slot {to} is none of the backpack's")
        other = bag.slots.get(to)
        if other is None:
            left = there - count
            # What give.py has given and the ledger names only in a moment has its place already: without one it is taken away again.
            if len(bag.slots) + len(self.giver.waiting) >= bag.kind["slot_count"]:
                raise Refused("there is no more space")
            self._room(1 if left > 0 else 0)
            _put(bag, to, (entity, key, count))
        elif other[1] == key and most(key) > 1:
            count = min(count, most(key) - other[2])
            if count < 1:
                raise Refused(f"the stack in slot {to} is full")
            left = there - count
            bag.slots[to] = (*other[:2], other[2] + count)
        else:
            if slot_of(other[1]) != name or count < there:
                raise Refused(f"slot {to} has something else in it")
            locked = to in bag.locked
            _put(bag, to, (entity, key, there), locked)
            self._set(name, other)
            return f"{key} and {other[1]} changed places"
        self._set(name, (entity, key, left) if left > 0 else None)
        return f"{count:g} {key} from the {WORD[name]} slot to slot {to}"

    def _room(self, rows: int) -> None:
        from .item_moves import ROW_BITS, Refused
        room = self.world.room_bits
        if rows and room is not None and self.world.used_bits() + rows * ROW_BITS > room:
            raise Refused("the messages to the game have no room for another stack")

    def fetch(self, name: str, key: str) -> bool:
        """Into an empty slot the first stack of this kind from the backpack; a locked one last."""
        if name in self.held:
            return False
        for at, (_entity, other, _count) in self._in_order():
            if slot_of(other) == name and other == key:
                self.put(at)
                return True
        return False

    def _in_order(self) -> list:
        return sorted(self.bag.slots.items(), key=lambda row: (row[0] in self.bag.locked, row[0]))

    def take(self, name: str) -> bool:
        """One is used up. READ DR_Bandage: nothing fetches the next stack."""
        if name not in self.held:
            return False
        entity, key, there = self.held[name]
        self._set(name, (entity, key, there - 1) if there > 1 else None)
        self.changed()
        return True

    # -- what comes in (give.py) --
    def room_for(self, key: str, count: float) -> float:
        """How many of these go onto the same thing in its slot."""
        from .item_moves import most
        name = slot_of(key)
        if name is None or self.key(name) != key or most(key) <= 1:
            return 0.0
        return max(0.0, min(float(count), most(key) - self.count(name)))

    def add(self, key: str, count: float) -> int:
        """-> the number of the thing they were put onto."""
        name = slot_of(key)
        entity, _, there = self.held[name]
        self._set(name, (entity, key, there + count))
        log.info("[QUICK] %s: %g %s more, %g now", name, count, key, there + count)
        return entity

    def came_back(self, key: str) -> None:
        """A thrown weapon was picked up again. READ: AutoEquip is on for it, so an empty slot takes it. The ledger names a new
        thing only BEFORE seconds later (give.py), so a moment after that."""
        if "aux" not in self.held:
            self.world.at(self.world.clock + BEFORE + 0.1, lambda: self._later_fetch(key))

    def _later_fetch(self, key: str) -> None:
        if self.here() and self.fetch("aux", key):
            self.changed()

    # -- Q (healing.py) --
    def _one_off(self, entity: int, key: str) -> bool:
        """One bandage of the stack whose use began; False: another stack is there by now."""
        return self.held.get("heals", ())[:2] == (entity, key) and self.take("heals")

    def heal(self, healing) -> None:
        from .healing import No
        try:
            if "heals" not in self.held:
                raise No("There is no bandage in its slot.")
            healing.check(self.key("heals"))             # what is wrong is told before anything moves
        except No as ex:
            refuse(str(ex))
            healing.say(str(ex))
            return
        entity, key, _count = self.held["heals"]
        try:
            healing.use(self, 0, entity, key)
        except No:                                       # told by `use` itself
            return
        from . import use_bar
        from .healing import ITEMS
        if use_bar._now is None:                         # ALTA_USE_BAR=bandage: the bar says it
            sign(f"{ITEMS[key]['doing']}...")

    # -- E (throwing.py) --
    def before_throw(self, throwing) -> None:
        """The key E: what is in the slot is what is thrown. Raises ValueError with what is wrong."""
        from .throwing import THROWN
        key = self.key("aux")
        if key is None:
            raise ValueError("There is nothing to throw in its slot.")
        if (key not in THROWN or THROWN[key].held):
            raise ValueError(f"{name_of(key)}: E cannot use it on this server.")
        throwing.aux = key

    def thrown(self, seconds: float) -> None:
        """The slot waits so long (READ DR_Thrower: Chaser(cooldown, 1, 0))."""
        from .chaser import Chaser
        self.cool = (float(seconds), Chaser.towards(max(1, self.world.producer.frame_index), float(seconds), 1.0, 0.0))
        if "cooldown" in shows():
            self.changed()

    # -- the character window (paper_doll.py) --
    def onto(self, place: str, at: int, mode=0) -> str:
        from .item_moves import Refused, split_count, stack_in
        _, key, there = stack_in(self.bag, at)
        if slot_of(key) != PLACES[place]:
            raise Refused(f"{key} does not go there")
        return self.put(at, split_count(there, mode) if mode else None)

    def off(self, place: str, to: int | None, mode=0) -> str:
        from .item_moves import split_count
        name = PLACES[place]
        return self.take_off(name, to, split_count(self.count(name), mode) if mode and name in self.held else None)

    # -- the HUD --
    def live_state(self, state: dict) -> dict:
        from .inventory import AssetRef
        from .weapons import _with
        want, values = shows(), {}
        numbers = {}
        if want & {"icons", "more"}:
            extra = {w.strip().lower() for w in switches.text("ALTA_LIGHT_ICON").split(",")}      # lantern: see the top
            numbers = {name: self._icon(row[1], "more" in want or (name == "light" and "lantern" in extra)) for name, row in self.held.items()}
            _forget({n for n in numbers.values() if n})
            values.update({ICON[name]: AssetRef(numbers[name]) if numbers.get(name) else None for name in ICON})
        if "counts" in want:
            values.update({member: float(self.count(name)) or None for name, member in COUNT.items()})
        if "cooldown" in want:
            on = self.cool is not None and "aux" in self.held
            values.update({COOLDOWN_MOST: self.cool[0] if on else None, COOLDOWN: self.cool[1] if on else None})
        return _with(state, values) if values else state

    @staticmethod
    def _icon(key: str, more: bool) -> int | None:
        from . import producer
        from .weapons import _full, asset_number
        path = icon_path(key)
        if path is None:
            return None
        number = asset_number(path)
        if number is None and more and path in ANNOUNCED:
            number, thing = ANNOUNCED[path], producer.ds_asset_id(_full(path))
            if producer.ANNOUNCED.setdefault(number, thing) != thing:
                log.error("[QUICK] the number %d is taken by something else: %s has no picture", number, key)
                return None
        return number

    # -- the things in the game --
    def number(self) -> int:
        """A number no thing of this join had before: ours, and when they are used up one of give.py's."""
        used = {row[0] for row in self.bag.slots.values()} | self.entities() | set(self.world.producer.entities)
        free = next((n for some in (self._free, self.giver._numbers) for n in some if n not in used), None)
        if free is None:
            raise ValueError("no number is left for a thing in the three slots")
        return free

    def show(self, numbers: dict) -> None:
        """Puts these things {number: key} into the game. They are named a little later. Raises when there is no room."""
        world, prod, bag = self.world, self.world.producer, self.bag
        new = {n: key for n, key in numbers.items() if n not in prod.entities}
        if not new:
            return
        appear = max(1, prod.frame_index + 1)
        each = {n: self.giver._bits_of(bag, n, key, appear) for n, key in new.items()}
        if world.room_bits is not None:
            if world.used_bits(wild=False) + sum(each.values()) + world.THING_BITS > world.room_bits:
                raise ValueError(f"the messages to the game have no room for {len(new)} things more ({sum(each.values())} bits)")
            world.room_bits -= sum(each.values())
        self._late |= set(new)
        for n, key in new.items():
            e = bag._entity(n, key, appear)
            e.ds_leader = self.giver.body_id             # the game replays the player and what it carries together
            self.giver._bits[n] = each[n]                # give._tidy counts it from now on, and takes it out when nobody has it
            if world.carried_bits is not None:
                world.carried_bits += each[n]
            prod.add_entity(e)
        world.at(world.clock + BEFORE, lambda: self._ready(set(new)))

    def _ready(self, numbers: set) -> None:
        self._late -= numbers
        if self.here():
            self.changed()

    def shown(self, entity: int) -> bool:
        """The game has this thing for long enough: something may name it."""
        return entity in self.world.producer.entities and entity not in self._late

    # -- saving --
    def dump(self) -> dict:
        out = {}
        wear = self._wear()
        for name, (entity, key, count) in self.held.items():
            row = wear.state.get(entity) if wear is not None else None
            out[name] = [key, count] + ([row["now"], row["life"]] if row and row["key"] == key else self._worn.get(entity, []))
        more = []                                        # a slot that is in use now must not push out a row that waits
        for name, row in self.odd:
            if name in out:
                more.append([name, row])
            else:
                out[name] = row
        return {"slots": out, **({"odd": more} if more else {})}

    def outside(self) -> list:
        """persistence.Keeper._outside: without a register the things of the slots go into the saved backpack."""
        return [] if self.saved else [(None, key, count) for _entity, key, count in self.held.values()]

    def command(self, rest: str) -> str:
        """/slots: what is in them; /slots put bandage; /slots off e; /slots light."""
        from . import item_catalog
        word, _, more = rest.strip().lower().partition(" ")
        if word == "put":
            key = item_catalog.find(more, inventory.ITEMS) or item_catalog.guess(more, inventory.ITEMS)
            at = next((n for n, row in self._in_order() if row[1] == key), None)
            if at is None:
                raise ValueError(f"no {more or 'such thing'} is in your backpack")
            self.put(at)
        elif word == "off":
            name = {"q": "heals", "e": "aux", "t": "light", "k": "knife"}.get(more.strip(), more.strip())
            if name not in WORD:
                raise ValueError("say it like /slots off e (q, e or t)")
            self.take_off(name)
        elif word == "light":
            self.torch.press()
        elif word:
            raise ValueError("say /slots, /slots put bandage, /slots off e or /slots light")
        if word:
            self.changed()
        return f"{self}. The light is {'on' if self.torch.lit else 'off'}."

    def _wear(self):
        return getattr(getattr(self.server, "gameplay", None), "durability", None)

    _worn: dict = {}                                     # number -> [now, life] of the save, while durability is off

    def load(self, saved) -> None:
        """What was in the slots gets numbers of its own. Never raises for a row: one it cannot use stays in the file."""
        rows, more = (saved.get("slots"), saved.get("odd")) if isinstance(saved, dict) else (None, None)
        self._worn, new = {}, {}
        for name, row in (*(rows.items() if isinstance(rows, dict) else ()),
                          *((one for one in more if isinstance(one, list) and len(one) == 2) if isinstance(more, list) else ())):
            try:
                key, count = str(row[0]), float(row[1])
                if slot_of(key) != name or key not in inventory.ITEMS or not 0 < count <= 1e6 or name in self.held:
                    raise ValueError("it does not go into this slot")
                number = self.number()
                self.giver._bits_of(self.bag, number, key, 1)     # raises when it cannot be sent
                self.held[name] = (number, key, count)
                new[number] = key
                if len(row) >= 4:
                    self._worn[number] = [float(row[2]), float(row[3])]
                    if self._wear() is not None:
                        self._wear()._put(number, key, float(row[2]), float(row[3]))
            except Exception as ex:  # noqa: BLE001 - one row must not stop the others, and is not lost
                self.odd.append((str(name), row))
                log.warning("[QUICK] %s: %r stays in the file: %s: %s", name, row, type(ex).__name__, ex)
        for number, key in new.items():
            self._show_or_wait(number, key)

    def _show_or_wait(self, number: int, key: str, tries: int = 10) -> None:
        """It is the player's in any case; without room the character window has it empty for a while."""
        if number not in self.entities() or not self.here():
            return
        try:
            self.show({number: key})
        except Exception as ex:  # noqa: BLE001
            log.warning("[QUICK] %s is not shown yet: %s", key, ex)
            if tries:
                self.world.at(self.world.clock + 5.0, lambda: self._show_or_wait(number, key, tries - 1))

    def take_over(self, throwing, register) -> None:
        """The first join with real slots: what E threw until now (throwing.py's "aux") goes into the slot."""
        if register is not None and "quick_slots" in getattr(register, "_stored", {}):
            return
        if throwing is not None and throwing.aux and self.fetch("aux", throwing.aux):
            self.changed()

    def __str__(self) -> str:
        return ", ".join(f"{letter} {name_of(self.key(n)) + f' x{self.count(n):g}' if n in self.held else 'empty'}"
                         for letter, n in (("Q", "heals"), ("E", "aux"), ("T", "light")))


def _forget(used: set) -> None:
    """Every announced number goes along in every message: only the pictures in the slots now."""
    from . import producer
    from .weapons import _full
    for path, number in ANNOUNCED.items():
        if number not in used and producer.ANNOUNCED.get(number) == producer.ds_asset_id(_full(path)):
            del producer.ANNOUNCED[number]


# ---- what other modules call: nothing happens without the switch ----------------------------------------------------
def sign(text: str) -> None:
    """A short line on the screen: what the hands do now."""
    if now() is not None:
        from . import hud_status
        hud_status.hint(text)


def refuse(text: str) -> None:
    """Why a key did nothing, on the screen."""
    if now() is not None:
        from . import red_message
        red_message.say(text)


def knife() -> str | None:
    """gathering.py and harvesting.py: the skinning knife in its place (ALTA_KNIFE_PLACE); None: there is none."""
    q = now()
    return q.key("knife") if q is not None else None


def tidy_rows() -> int:
    """give.Giver._tidy: how many rows more to count."""
    q = now()
    return len(q.held) if q is not None else 0


def entities() -> set:
    """give.Giver._tidy: what stays in the game although it is in no slot of the backpack."""
    q = now()
    return q.entities() if q is not None else set()


def equip(bag, at: int) -> str | None:
    """item_moves.ItemMoves.use: a right click. None: not one of ours, or the switch is off."""
    q = now()
    if q is None or bag is not q.bag or slot_of(bag.slots[at][1]) is None:
        return None
    from .item_moves import Refused
    try:
        return q.put(at)
    except Refused as ex:
        refuse(str(ex)[:1].upper() + str(ex)[1:])
        raise


def holds(place: str) -> bool:
    """paper_doll.py: this place is a real slot. Only by the switch, so that a thing's scripts stay as many as they were."""
    return enabled() and place in PLACES


def item_in(place: str) -> int | None:
    q = now()
    row = q.held.get(PLACES.get(place, "")) if q is not None else None
    return row[0] if row is not None and q.shown(row[0]) else None


def count_in(place: str) -> float:
    q = now()
    return q.count(PLACES[place]) if q is not None and place in PLACES else 1.0


def live_state(netid: int, state: dict) -> dict:
    """HOOK: ds/server.py, after everybody else's: the HUD's three slots, and the light in the hand (torch.py). Never raises."""
    q = now()
    if q is None:
        return state
    try:
        if netid == HUD and state.get("var_members") == HUD_MEMBERS:
            return q.live_state(state)
        return q.torch.live_state(netid, state) if q.torch is not None else state
    except Exception as ex:  # noqa: BLE001 - the body comes first
        log.error("[QUICK] script %d is sent without the slots: %s: %s", netid, type(ex).__name__, ex)
        return state


def feed_input(buttons, in_window: bool = False) -> None:
    """HOOK: ds/server.py, beside throwing.feed_input: the key T. Q and E come through healing.py and throwing.py."""
    q = now()
    if q is not None and q.torch is not None:
        q.torch.feed_input(buttons, in_window)


def joined(server) -> QuickSlots | None:
    """HOOK: ds/server.py, _join_progress, after throwing and before world_save.player_made. Never raises."""
    global _now
    _now = None
    world = getattr(server, "world", None)
    _forget(set())                                       # what a join before left announced
    for table, word, name in KNIFE_ROWS:
        table.update({word: name}) if switches.on(KNIFE_SWITCH) else table.pop(word, None)
    if not enabled() or world is None or world.bag is None or getattr(server, "giver", None) is None or server.panels is None:
        return None
    try:
        for n in NUMBERS:                                # of the join before, in a world that is kept
            if n in world.producer.entities:
                world.producer.remove_entity(n)
        _now = QuickSlots(server)
        from . import torch
        _now.torch = torch.joined(_now)
        log.info("[QUICK] the slots Q, E and T are on; the HUD shows: %s", ", ".join(sorted(shows())) or "nothing of them")
    except Exception as ex:  # noqa: BLE001 - the player comes first
        _now = None
        log.warning("[QUICK] the three slots are off: %s: %s", type(ex).__name__, ex)
    return _now
