"""The game's own crafting window (key K) counts what lies in the storage cabinet too (25 December 2026). NEW FORM: never sent to the game.

  ALTA_CRAFT_BOXES=1     needs ALTA_CRAFT_BUTTON (craft_window.py), a backpack in Simulated mode, and ALTA_STATION_WORK with "boxes"
                         (materials.py says which cabinets the player may use now). Off: nothing here is sent, and the bytes are as before.

The window works out by itself how many can be made: MaxCanCraft = count(Crafter.IStorageAccess.All, ingredient) / cost, and All is
InStorages of script 1250 on the body (craft_window.py). So the cabinet has to be a thing of the game with a container in it:
  one thing   script 1441 DR_StorageCabinet (20 bits, 8 variables Simulated: all bits off, AvailableSlotCount [4]) and script 24 with a
              ledger, both as recorded in data/script_state.json, on the recipe DCR_StorageCabinet with its own Guid
  its items   one thing for each kind, made as the backpack makes its own (inventory.Bag, SEEN)
  1250        InStorages and ViewStorages = [the backpack, the cabinet]; IsRemote stays empty (READ: 1250 [2] asks it for Local and
              Remote only, never for All)
READ: reader/out/DR_StorageCabinet.txt, DR_Component_StorageAccessor.txt, DR_Component_CraftingManager.txt [21].
OURS: ALL cabinets the player may use are one cabinet here, with one stack of each kind, and only the KINDS kinds that the most recipes ask for:
  each kind is a thing of its own, which goes out again with every update of the body (MEASURED: 15,000 bits for all sixteen). The bits of 1441 are off: its own container, provider
  and panel would be parts of their own that the server does not make; the container (24) is given to it directly, as the backpack has it.
INFERRED, so a run has to show it: that the game takes 1441 with all bits off beside a 24; that a container without a place in the
  world is counted; that a stack larger than the item's largest is counted whole.
What a click on "craft" takes was right before: crafting.py takes from the cabinet through materials.py. Only what the window SHOWS changes.
Numbers: entities 14662 to 14678 (the cabinet, sixteen kinds)."""
from __future__ import annotations

import logging

from . import inventory
from .. import switches

log = logging.getLogger("ds.craft")

SWITCH, KEY = "ALTA_CRAFT_BOXES", "storage_cabinet"
FIRST, KINDS = 14662, 16
SCRIPT, MEMBERS, BITS, FREE_SLOTS = 1441, 8, 20, 4       # DR_StorageCabinet, Simulated; AvailableSlotCount
ROW = 420                                                # bits a row of the ledger takes: 390, rounded up (MEASURED: test_craft_boxes)
EVERY = 1.0                                              # OURS: seconds between two looks


def wanted() -> bool:
    return switches.on(SWITCH)


class Store(inventory.Bag):
    """The cabinet, written with the backpack's own writer."""

    def __init__(self) -> None:
        from . import producer, storage
        super().__init__(contents=(), first_id=FIRST, branches={}, mode=producer.DS_SYNC_SIMULATED)
        self.kind = dict(slot_count=storage.BOXES[KEY])
        self.free = list(range(FIRST + 1, FIRST + 1 + KINDS))

    def _instances(self, key: str) -> list:
        out = super()._instances(key)
        if key != KEY:
            return out
        from . import sim
        from .producer import DS_SYNC_SIMULATED
        from .script_state import state_for
        shape = state_for(sim.ADIC_RECORDS[SCRIPT], DS_SYNC_SIMULATED)
        box = state_for(sim.ADIC_RECORDS[inventory.NETID_COMPONENT_ITEM_CONTAINER], DS_SYNC_SIMULATED)
        if not shape or not box or (shape["var_members"], shape["branch_bits"]) != (MEMBERS, BITS):
            raise ValueError(f"script {SCRIPT} has another layout")
        faces, more = out[-1]["interfaces"], self._container_values()
        free = inventory.Optional_(float(self.kind["slot_count"] - len(self.slots)))
        for script, state, value, bits in ((SCRIPT, shape, {FREE_SLOTS: free}, 0),
                                           (inventory.NETID_COMPONENT_ITEM_CONTAINER, box, more, inventory._IC_BRANCH_SIMULATED)):
            out.append({"id": len(out) + 1, "script": script, "entry": 0, "interfaces": faces,
                        "state": dict(state, branch_value=bits, var_values=value)})
        return out


def asked_for() -> list:
    """The things that recipes are made of, the ones most recipes ask for first."""
    from .crafting import recipes
    times: dict = {}
    for row in recipes().values():
        for keys, _ in row["costs"]:
            for key in [keys] if isinstance(keys, str) else keys:
                times[key] = times.get(key, 0) + 1
    return sorted(times, key=lambda k: (-times[k], k))


class Boxes:
    def __init__(self, server) -> None:
        self.trade, self.world = server.trade, server.world
        self.producer, self.body = self.world.producer, getattr(server, "body_entity_id", None) or 3
        self.order, self.store = asked_for(), Store()
        self.there, self.bits, self.told = False, {}, None
        self.coming: dict = {}                           # kind -> its number: in the game, not in the ledger yet
        self.going: list = []                            # numbers that left the ledger at the last look

    def here(self) -> bool:
        return _now is self and self.world.producer is self.producer

    def content(self) -> dict:
        """{kind: how many} in every cabinet that counts now, at most KINDS of them."""
        from . import materials
        out: dict = {}
        for box in materials.boxes(self.trade):
            for key, n in box.items().items():
                out[key] = out.get(key, 0.0) + n
        return {k: out[k] for k in [k for k in self.order if out.get(k, 0) > 0 and k in inventory.ITEMS][:KINDS]}

    def _in(self, number: int, key: str) -> bool:
        """One thing more into the game; False: no room. Raises when it cannot be written."""
        from . import producer as P
        world, frame = self.world, max(1, self.producer.frame_index + 1)
        if number in self.producer.entities:
            return False                                 # the last one with this number is still leaving
        P.try_out([self.store._entity(number, key, frame)])
        bits = self.producer.RECORD_BITS_MOST[True] + self.store._entity(number, key, frame).ds_data(frame).num_bits
        if key == KEY:
            bits += KINDS * ROW                          # the rows its ledger can get
        if world.room_bits is not None:
            if world.used_bits(wild=False) + bits + world.THING_BITS > world.room_bits:
                return False
            world.room_bits -= bits
        e = self.store._entity(number, key, frame)
        e.ds_leader = self.body                          # it is replayed with the body, as the backpack
        self.producer.add_entity(e)
        self.bits[number] = bits
        return True

    def _out(self, number: int) -> None:
        self.producer.remove_entity(number)
        if self.world.room_bits is not None:
            self.world.room_bits += self.bits.pop(number, 0)

    def look(self) -> None:
        if not self.here():
            return
        try:
            self.step()
        except Exception as ex:  # noqa: BLE001 - the window counts the backpack alone, as before
            log.warning("[CRAFT] the cabinet is not counted in the crafting window: %s: %s", type(ex).__name__, ex)
            self.clear()
            self.world.at(self.world.clock + 60 * EVERY, self.look)
            return
        self.world.at(self.world.clock + EVERY, self.look)

    def step(self) -> None:
        store, have = self.store, self.content()
        for number in self.going:                        # one look after the ledger went out without it
            self._out(number)
            store.free.append(number)
        self.going = []
        if not have:
            if self.there:
                self.clear()
                self.changed()
            return
        if not self.there:
            if not self._in(FIRST, KEY):
                return
            self.there = True
        rows, named = {}, {key: eid for eid, key, _ in store.slots.values()}
        for key, count in have.items():
            if key in named or key in self.coming:       # it came one look before the ledger names it (give.py)
                rows[len(rows)] = (named.get(key) or self.coming.pop(key), key, count)
            elif store.free:
                number = store.free.pop(0)
                if self._in(number, key):
                    self.coming[key] = number
                else:
                    store.free.append(number)
        for key in [k for k in self.coming if k not in have]:
            self.going.append(self.coming.pop(key))
        self.going += [eid for key, eid in named.items() if key not in have]
        store.slots = rows
        now = sorted((eid, count) for eid, _, count in rows.values())
        if now != self.told:
            self.told = now
            self.changed()

    def changed(self) -> None:
        """The body's scripts go out again, and the cabinet's with them."""
        self.trade.changed()

    def clear(self) -> None:
        numbers = [eid for eid, _, _ in self.store.slots.values()] + list(self.coming.values()) + self.going
        for number in [*numbers, *([FIRST] if self.there else [])]:
            self._out(number)
        self.store.free += numbers
        self.store.slots, self.coming, self.going, self.there, self.told = {}, {}, [], False, None

    def storage(self) -> int | None:
        """The cabinet's number while it is in the game."""
        e = self.producer.entities.get(FIRST) if self.there and self.here() else None
        return FIRST if e is not None and not e.leaving else None


_now: Boxes | None = None


def storages(backpack: int):
    """HOOK craft_window.Button.live_state: what script 1250 names, the backpack first."""
    from .inventory import EntityRef, ListOf
    more = _now.storage() if _now is not None else None
    return ListOf(EntityRef(backpack), *([EntityRef(more)] if more else []))


def with_body(frame: int, back: int) -> None:
    """HOOK craft_window.Button.with_body."""
    if _now is not None and _now.there:
        _now.store.with_body(frame, back)


def joined(server) -> Boxes | None:
    """HOOK ds/server.py _join_windows, by name, after "storage" and "station_work"."""
    global _now
    _now = None
    if not wanted():
        return None
    from . import craft_window, producer, station_work
    bag, trade = getattr(server.world, "bag", None), getattr(server, "trade", None)
    if trade is None or not craft_window.level() or getattr(bag, "mode", None) != producer.DS_SYNC_SIMULATED or not (
            station_work.has("boxes")):
        log.warning("[CRAFT] %s needs ALTA_CRAFT_BUTTON, a backpack and ALTA_STATION_WORK with the word boxes", SWITCH)
        return None
    me = _now = Boxes(server)
    me.world.at(me.world.clock + EVERY, me.look)
    return me
