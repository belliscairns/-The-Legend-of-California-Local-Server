"""The game's own notice "you got this" (picture, name, how many) and the sound that goes with it.

  ALTA_PICKUP=notice,sound   both (also: 1). Off unless it is set.

How the original does it (READ, reader/out/DR_PlayerContainers.txt): script 650 (DR_PlayerContainers, on the body) runs one part in its
state 31, RootScript_GainItemLog. That part keeps ItemAddedListMap, a map from the item's recipe to a record STU_ItemsAddedList (recipe,
how many, order, bonus, the item's entity). Its state 4, "Predicting Client Only", draws one W_ItemAddedToInventory per entry of the map
into the HUD's AddedToInventory place. The widget stays 7 s and fades (its DisplayDuration), then the entry leaves the map.
When things come into the backpack from outside, the part plays the item's PickupSound and AAE_UI_Pickup_AddToInventory; for money the
currency's own PickupSound and the same second one.

hud_status.py says this notice cannot be built because its parts have no numbers. That is only so for the two inner parts, and
those are never sent: they are inside the "client only" state, so the game makes them itself. The outer part has a number in the game's
dictionary (NUMBER is looked up) and a recorded layout. So the server sends that one part with the map in it, and nothing else.

Sent: the part as a copy under 650 (the list of copies of a "for each index", as tip_widget.py sends it), its member 2 = the map.
The game tells when a notice is over (the exit of its client-only part, state 4, with the recipe): `feed_exit`. If that does not come, the
entry goes after LASTS seconds.
SEEN (hidden direct starts, no Local join): 022326 rifle, pickaxe, wood from the shore, Bucks by mail; 022653 a bandage that was made,
coins out of a chest, deer pelts (a recipe with an announced number); 023525 a bought fishing pole; 021645 cloth 5 + 3 as x8;
034735 what a skinned doe gave; 033907 a second join of the kept world, and a thing that was gone while its notice still stood.
MEASURED: the game takes a notice away 3 s after it appears, not 7; a second equal thing does not make it stay longer.
The sound was only told to the game: these runs have no sound (-nosound), so nobody has heard it yet.
The sound: two of the game's things "a sound, once, where I stand" (own_shot.py, SEEN and heard for the own gun), entities 9240 and 9241.
Which item has which sound: pickup_sounds.json, made from the recipes by emulator_out/swarm5/pickup/make_sounds.py.

Where it hears of things: give.Giver.give, the one door into the backpack (picked up, looted, skinned, bought, made, by mail), and for
money the purse itself, which is looked at ten times a second (many places write into it). What is there at the join is never told, and
neither is a move inside the backpack: neither goes through that door.
OURS: a second thing within SOUND_GAP seconds has no sound of its own; the numbers of recipes that are not in the dictionary (13400 to
13449, ANNOUNCING_NUMBERS.md)."""
from __future__ import annotations

import contextlib
import json
import logging
import os
from types import SimpleNamespace

from .. import switches

log = logging.getLogger("ds.pickup")

SWITCH = "ALTA_PICKUP"
PARTS = ("notice", "sound")
PART = "/Game/Alta/Gameplay/Player/DR_PlayerContainers.DR_PlayerContainers:RootScript_GainItemLog_Compiled"
CONTAINERS, NODES, PART_STATE = 650, 53 + 18, 31         # its states and actions; the state that runs the part
MEMBERS, BITS, MAP, MAP_KIND = 13, 5, 2, (80, "14d434300")
LOG_STATE = 4                                            # of the part: "Predicting Client Only"
RECORD, RECORD_MEMBERS = 495, 5                          # STU_ItemsAddedList (record_numbers.py)
RECIPE, COUNT, ORDER, BONUS, ENTITY = range(5)
MONEY = {771: ("cash", 299, "AAE_UI_Pickup_Bucks"),      # currency: name, the item of its largest denomination, its sound
         849: ("coins", 350, "AAE_UI_Pickup_Coin_Small")}
LASTS = 12.0                                             # seconds, if the game never says that a notice is over
SETTLED = 0.7                                            # what came so shortly before a notice ended was not on it
FIRST, LAST = 13400, 13449                               # announced numbers: sounds from below, recipes above
FIRST_RECIPE = 13406
MORE, MORE_NUMBERS = "ALTA_PICKUP_MORE", range(20050, 20100)      # ALTA_PICKUP_MORE=1: so many more recipes can have a notice
SOUND_FOLDER = "/Game/Alta/Audio/UI/Item/Pickup/"
ADDED = "AAE_UI_Pickup_AddToInventory"
ENTITIES = {"item": 9240, "added": 9241}
SOUND_GAP, LOOK, HELPERS_AFTER = 0.25, 0.1, 3.0
AGAIN = 0.3                                              # seconds without the entry, so that the game makes a new widget
NOTICE, SOUND = PARTS

_numbers: dict[int, int] = {}                            # asset id -> its announced number, for as long as the server runs
_sounds: dict | None = None
_quiet = False
_now = None                                              # the Pickup of the newest join


def chosen() -> frozenset:
    names = {n.strip().lower() for n in switches.text(SWITCH).split(",") if n.strip()}
    return frozenset(PARTS if names & {"1", "on", "yes", "true"} else names & set(PARTS))


def part_number() -> int | None:
    """The part's number in the game's dictionary, None when its recorded layout is not what this file was written for."""
    from . import producer, script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    number, shape = sim.name_to_netid(PART), _shape()
    if number is None or not shape or (shape.get("var_members"), shape.get("branch_bits")) != (MEMBERS, BITS):
        return None
    return number if tuple(shape["var_kinds"][MAP]) == MAP_KIND else None


def _shape() -> dict | None:
    from . import producer, script_state
    return script_state.state_for(producer.ds_asset_id(PART), producer.DS_SYNC_SIMULATED)


def _number(asset_id: int, first: int, last: int) -> int | None:
    """The number the game knows an asset by: the dictionary's, else one of ours, announced from now on."""
    from . import producer, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    found = _known().get(asset_id)
    if found is not None:
        return found
    if asset_id not in _numbers:
        free = next((n for n in (*range(first, last + 1), *(MORE_NUMBERS if last == LAST and _more() else ()))
                     if n not in _numbers.values() and n not in producer.ANNOUNCED), None)
        if free is None:
            return None
        _numbers[asset_id] = free
    number = _numbers[asset_id]
    return number if producer.ANNOUNCED.setdefault(number, asset_id) == asset_id else None


def _more() -> bool:
    return switches.on(MORE)


_dictionary: dict[int, int] = {}


def _known() -> dict:
    from . import sim
    if not _dictionary:
        _dictionary.update({r: i for i, r in reversed(list(enumerate(sim.ADIC_RECORDS))) if isinstance(r, int)})
    return _dictionary


def sound_of(key: str) -> str | None:
    global _sounds
    if _sounds is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pickup_sounds.json"), encoding="utf-8") as f:
            _sounds = {item: name for name, items in json.load(f).items() for item in items}
    return _sounds.get(key)


def sound_path(name: str) -> str:
    folder = "/Game/Alta/Audio/Object/Harvest/" if name.startswith("AAE_Obj_") else SOUND_FOLDER
    return f"{folder}{name}.{name}"


class Notice:
    def __init__(self, order: int) -> None:
        self.order, self.entity, self.version, self.parts = order, 0, 0, []      # parts: [(when, how many)]

    @property
    def count(self) -> float:
        return round(sum(n for _, n in self.parts), 2)


class Pickup:
    """One for each join."""

    def __init__(self, world, panels, names: frozenset) -> None:
        self.world, self.panels, self.names = world, panels, set(names)
        self.notices: dict[int, Notice] = {}             # number of the recipe -> what is on the screen
        self.order, self.told, self.sounds = 0, 0, 0
        self.ended: dict[int, float] = {}                # number of the recipe -> when its last notice went
        self.at: tuple | None = None                     # (entity, instance) of the part on the body
        self.guns: dict = {}
        self.sound_at = -1.0
        self._game = getattr(world, "things", None)
        self.money = self._money()
        if NOTICE in self.names and part_number() is None:
            log.warning("[PICKUP] no notice: the layout of the game's item log is not recorded")
            self.names.discard(NOTICE)
        world.at(world.clock + LOOK, self._look)
        if SOUND in self.names:
            world.at(world.clock + HELPERS_AFTER, self._helpers)

    def here(self) -> bool:
        return _now is self and getattr(self.world, "things", None) is self._game

    # -- what came --
    def got(self, key: str, count: float, entity: int, ready: bool) -> None:
        """`count` of an item came into the backpack as `entity`; not `ready`: the ledger names it only in a moment."""
        self._sound(sound_of(key))
        if NOTICE not in self.names:
            return
        if ready:
            self._add(key, count, entity)
        else:
            from .give import BEFORE_LEDGER              # planned after the ledger's own step, so it comes after it
            self.world.at(self.world.clock + BEFORE_LEDGER, lambda: self._add(key, count, entity))

    def _add(self, key: str, count: float, entity: int) -> None:
        from . import inventory
        bag = self.world.bag
        if not self.here() or bag is None:
            return
        if entity not in {row[0] for row in bag.slots.values()}:
            entity = 0                                   # used, or put onto another stack, in that moment: the recipe has a name too
        number = _number(inventory.ITEMS[key]["asset_id"], FIRST_RECIPE, LAST)
        if number is None:
            log.warning("[PICKUP] no number is left for the notice of %s", key)
            return
        self._show(number, count, entity, key)

    def _show(self, number: int, count: float, entity: int, name: str) -> None:
        notice = self.notices.get(number)
        if notice is None:
            wait = self.ended.get(number, -AGAIN) + AGAIN - self.world.clock
            if wait > 1e-6:                              # the game has to see it gone first, or it makes no new widget
                self.world.at(self.world.clock + wait, lambda: self.here() and self._show(number, count, entity, name))
                return
            self.order -= 1                              # READ: NextSlotOrder - 1 for each new one
            notice = self.notices[number] = Notice(self.order)
        notice.parts.append((self.world.clock, float(count)))
        notice.entity = entity or notice.entity
        notice.version += 1
        self.told += 1
        log.info("[PICKUP] notice: %g %s%s", count, name, "" if notice.count == count else f", {notice.count:g} together")
        self._changed()
        version = notice.version
        self.world.at(self.world.clock + LASTS, lambda: self._late(number, notice, version))

    def _changed(self) -> None:
        self.panels.version += 1

    def _late(self, number: int, notice: Notice, version: int) -> None:
        if self.here() and self.notices.get(number) is notice and notice.version == version:
            log.info("[PICKUP] the game did not say that a notice is over: taken away")
            self._end(number)

    def _end(self, number: int) -> None:
        self.notices.pop(number, None)
        self.ended[number] = self.world.clock
        self._changed()
        self.world.at(self.world.clock + 5.0, lambda: self._unname(number))

    def _unname(self, number: int) -> None:
        """A recipe's announced number is in every message: it goes when no notice names it any more. The game keeps it."""
        from . import producer
        if number not in self.notices and number in _numbers.values() and number >= FIRST_RECIPE:
            producer.ANNOUNCED.pop(number, None)

    def feed_exit(self, entity: int, instance: int, state: int, value: dict | None) -> bool:
        """The game says that the notice of one recipe has faded. -> True when the map changed."""
        if self.at != (entity, instance) or state != LOG_STATE:
            return False
        number = self._recipe_in(value)
        notice = self.notices.get(number)
        if notice is None:
            return False
        fresh = [p for p in notice.parts if self.world.clock - p[0] < SETTLED]
        self._end(number)
        if fresh:                                        # came while the old one was fading: a notice of its own
            count, thing = round(sum(n for _, n in fresh), 2), notice.entity
            self.world.at(self.world.clock + AGAIN, lambda: self.here() and self._show(number, count, thing, "again"))
        return True

    def _recipe_in(self, value) -> int | None:
        """The recipe in an exit's value. With only one notice on the screen it is that one, whatever the value says."""
        from . import producer
        found = None
        for v in ((value or {}).get("Value") or {}).values():
            if isinstance(v, dict):
                v = v.get("NetId", v.get("Value"))
            if isinstance(v, str):
                v = producer.ds_asset_id(v) if v.startswith("/") else int(v, 16) if len(v) == 16 else None
            if isinstance(v, int):
                found = v if v in self.notices else _known().get(v, _numbers.get(v))
        if found not in self.notices and len(self.notices) == 1:
            found = next(iter(self.notices))
        return found

    # -- money --
    def _money(self) -> dict:
        return dict(getattr(getattr(self.panels, "purse", None), "amounts", None) or {})

    def _look(self) -> None:
        if not self.here():
            return
        now = self._money()
        for currency, (name, item, sound) in MONEY.items():
            more = round(now.get(currency, 0.0) - self.money.get(currency, 0.0), 2)
            if more > 0:
                self._sound(sound)
                if NOTICE in self.names:
                    self._show(item, more, 0, name)
        self.money = now
        self.world.at(self.world.clock + LOOK, self._look)

    # -- the sound --
    def _helpers(self) -> None:
        from . import own_shot
        if not self.here() or self.guns or SOUND not in self.names:
            return
        recipe, script, members, value, _ = own_shot.PARTS["sound"]
        kept = getattr(self.world, "_numbers", set())
        try:
            kept.difference_update(ENTITIES.values())    # kept.py holds all of 9000 to 9499 back for the player's own
            self.guns = own_shot.make(SimpleNamespace(world=self.world, pitch=0.0, yaw=0.0),
                                      {w: (recipe, script, members, value, n) for w, n in ENTITIES.items()}, self._ear)
        except Exception as ex:  # noqa: BLE001 - no sound is better than no item
            log.warning("[PICKUP] no sound: %s: %s", type(ex).__name__, ex)
            self.names.discard(SOUND)
        finally:
            kept.update(ENTITIES.values())

    def _ear(self) -> tuple:
        player = self.world.player
        return tuple(player.position) if player is not None else (0.0, 0.0, 0.0)

    def _sound(self, name: str | None) -> None:
        if SOUND not in self.names or self.world.clock - self.sound_at < SOUND_GAP:
            return
        self.sound_at = self.world.clock
        self._helpers()
        if self.guns:
            from . import own_shot
            own_shot.when_there(self.world, list(ENTITIES.values()), lambda: self._play(name), "the sound of a thing picked up")

    def _play(self, name: str | None) -> None:
        from . import own_shot, producer
        from .inventory import AssetRef
        for which, what in (("item", name), ("added", ADDED)):
            number = _number(producer.ds_asset_id(sound_path(what)), FIRST, FIRST_RECIPE - 1) if what else None
            if number is None:
                continue
            gun = self.guns[which]
            gun.values[own_shot.PARTS["sound"][3]] = AssetRef(number)
            gun.fire(max(1, self.world.producer.frame_index + 1), 0, 0, 0.0)
        self.sounds += 1
        log.info("[PICKUP] sound: %s", name or ADDED)

    # -- what the body's scripts say --
    def state(self, state: dict, entity: int, instance: int) -> dict:
        from .inventory import AnyValue, AssetRef, EntityRef, StructOf
        self.at = (entity, instance)
        rows = {n: StructOf(RECORD, RECORD_MEMBERS, {RECIPE: AssetRef(n), COUNT: x.count, ORDER: float(x.order),
                                                     ENTITY: EntityRef(x.entity) if x.entity else None})
                for n, x in self.notices.items()}
        return dict(state, var_values={MAP: _Records({n: AnyValue(r) for n, r in rows.items()})} if rows else {})


class _Records:
    """{recipe: record}: purse.AssetMap with a record in the box (inventory.AnyValue, SEEN in the backpack's ledger)."""

    def __init__(self, rows: dict) -> None:
        self.rows = rows

    empty = False

    def write_delta(self, p) -> int:
        from .inventory import Asker, AssetRef
        q = Asker(p)
        for number in sorted(self.rows):
            q.yes()                                      # one more
            q.value(AssetRef(number))
            q.value(self.rows[number])
        q.no()                                           # no more
        q.no()                                           # none removed
        return q.noes


# --- the hooks -----------------------------------------------------------------------------------------------------
def joined(server) -> Pickup | None:
    """At each join, when the player has everything that was saved."""
    global _now
    _now = None
    if _numbers:                                         # what a notice of the join before still named: nothing names it now
        from . import producer
        for number in _numbers.values():
            if number >= FIRST_RECIPE:
                producer.ANNOUNCED.pop(number, None)
    world, panels = getattr(server, "world", None), getattr(server, "panels", None)
    if chosen() and world is not None and panels is not None and world.bag is not None:
        _now = Pickup(world, panels, chosen())
    return _now


@contextlib.contextmanager
def quietly():
    """What is given in here is not told: a new character's clothes."""
    global _quiet
    _quiet = True
    try:
        yield
    finally:
        _quiet = False


def came(world, key: str, count: float, entity: int, ready: bool) -> None:
    """give.Giver.give put this into the backpack. Never raises."""
    if _quiet or _now is None or _now.world is not world or not _now.here():
        return
    try:
        _now.got(key, count, entity, ready)
    except Exception:  # noqa: BLE001 - a notice must not cost the item
        log.exception("[PICKUP] %s could not be told", key)


def tells(world) -> bool:
    """The notice says what was picked up: a line in the chat for the same is not needed. When our numbers are used up (586 of
    the 988 items need one, each keeps its own until the server ends) some things have no notice: then the lines come back."""
    return _now is not None and _now.world is world and _now.here() and NOTICE in _now.names \
        and sum(n >= FIRST_RECIPE for n in _numbers.values()) < LAST - FIRST_RECIPE + 1 + (len(MORE_NUMBERS) if _more() else 0)


def with_copies(instances: list) -> list:
    """The body's scripts with the item log under 650."""
    number = part_number() if NOTICE in chosen() else None
    above = next((i for i, net, _ in instances if net == CONTAINERS), None)
    if number is None or above is None:
        return instances
    from . import producer
    from .tip_widget import index_copies
    producer.DS_NODES.setdefault(CONTAINERS, NODES)      # so that the server's own reader can read the list back
    own = max(i for i, _, _ in instances) + 1
    out = [(i, net, dict(st, nodes=NODES, custom_data={**(st.get("custom_data") or {}), PART_STATE: index_copies([(own, 0)])})
            if net == CONTAINERS else st) for i, net, st in instances]
    return out + [(own, number, dict(_shape(), parent=above, branch_value=0, var_values={}))]


def live_state(netid: int, state: dict, entity: int, instances: dict) -> dict | None:
    if state.get("var_members") != MEMBERS or NOTICE not in chosen() or netid != part_number():
        return None
    if _now is None or not _now.here():
        return dict(state, var_values={})
    return _now.state(state, entity, instances[netid])


def feed_exit(entity: int, instance: int, state: int, value: dict | None) -> bool:
    return _now is not None and _now.here() and _now.feed_exit(entity, instance, state, value)
