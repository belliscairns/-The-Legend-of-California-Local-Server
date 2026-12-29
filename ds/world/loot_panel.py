"""The game's own loot window: the box's things as tiles beside the backpack, "Loot All" and "Close" (25 December 2026).

  ALTA_LOOT_PANEL=1   where loot_window.py shows a window (ALTA_LOOT_WINDOW says at which boxes; without that switch: where the game's own data has one), it is
                      this one and never the list window of the shop. Needs ALTA_LOOT, the backpack (ALTA_BAG) and the HUD (ALTA_PANELS). NOT SEEN IN A GAME YET.
  ALTA_LOOT_SPLIT=1   a part of a stack (Shift) also goes in or out when the messages have no room for one entity more: both stacks then name the
                      same entity, as the two halves of a stack split inside the backpack do (SEEN there, run 161301; in two containers at once
                      NEVER SEEN: off). Without it such a part is refused with words, and nothing moves.
Off: nothing is made and every byte is as before. On: also as before until a box is opened; what a game never got from this server comes with
the opening and goes with the closing, so a fault in it can only show there and never at a join.
No room in the messages, or a thing that cannot be sent: F gives everything at once, as without a window. The list window is no way out here.

IN THE WINDOW. A right click on a tile takes it, a drag moves it in either direction, a right click in the backpack puts that stack into
the box (READ: Deposit, before equip and use), "Loot All" or F takes everything and closes, "Close", Escape, Tab, the X or walking away
leave the rest there. Taking, putting in and all their rules are loot_drag.py's and loot_window.py's: here is only what the game is shown.
A box that was emptied stays open until it is closed, so that something can be put in; then it goes.

WHAT THE GAME DOES (READ, emulator_out/swarm4/game-side/reader/out/DR_Lib_Loot.txt, RootScript_Proxy2 = script 5344): the library's procedure
ShowLootWindow runs ON THE PLAYER. While its LootItemContainer is set and the HUD's list of open windows holds STUI_ELootingPanel (1613), state 8
makes WBP_LootContainer in the HUD's window layer; below it a client-only part asks the container for its grid (GetWidget, empty slots
hidden), the procedure the inventory asks the backpack for. It switches the inventory on beside it (state 6).

HOW IT IS SENT, and where each form was SEEN before:
- 5344 as a part on the body, started by the inventory's script (703). A LIBRARY'S procedure told as a part that another script of the same
  body started is what the shop window's 3800 is (DR_Lib_Vendor; PLAYED by the owner), its variables and conditions sent the same way.
  On and off the body while the game runs: as the red line's 659 (red_message.with_parts).
- The box's things are in a container of its own: an entity with the scripts of a second Small Backpack (24 draws the grid; the
  backpack's own was SEEN), each stack in it an entity as every thing in the backpack is. All of them come at once, and
  the window as soon as the game says that it has them (give.there), after 0.6 s at the latest; they leave a moment after nothing names them.
- What is taken out or put in keeps its entity: it goes from one ledger and stands in the other with the same message (READ: MoveSlot and
  ReceiveContainer do that). So a thing out of a box needs no room, and none that is put in lies there unseen. See give.Giver.using.
INFERRED, so a run has to show it: that 5344 runs under 703 and not under one of the scripts that call it in the real game; that state 7 (an
"edge state", it has no bit) lets state 8 through; that a second backpack does no harm; that Close and LootAll are told as clicks of state 8.
NOT SENT: the HUD's ActiveContainer (the game's tooltip then does not say "Take" and "Deposit"; the server answers the clicks all the same).

Numbers: script instance 20360 on the body, entities 13400 to 14399 (each is used again only after all the others)."""
from __future__ import annotations

import itertools
import logging

from .. import switches
from .loot_drag import SLOTS, BoxSlots, _most

log = logging.getLogger("ds.loot_panel")

SPLIT = "ALTA_LOOT_SPLIT"
SWITCH, NAME = "ALTA_LOOT_PANEL", "loot"                 # NAME: its name among the windows (panels.HudPanels.open)
PANEL, INVENTORY_PANEL = 1613, 203                       # STUI_ELootingPanel, STUI_EInventoryPanel
HUD, HUD_PANEL_LAYER, HUD_VISIBLE = 279, 25, 3           # as panels.py
INVENTORY, INV_VISIBLE = 703, 1
SCRIPT, INSTANCE = 5344, 20360
SHAPE = (7, 32)                                          # its members and bits in Simulated mode
P_VISIBLE, P_PANEL_WIDGET, P_BOX_WIDGET, P_ENUM, P_LOOT, P_CONTAINER = 0, 1, 2, 3, 4, 5      # 6, finished, stays false
OPEN_BITS = 1 << 0 | 1 << 2 | 1 << 4                     # it was called; it has a container; the list of windows holds it
P_BOX = 8                                                # the state with the widget, and what its buttons send
CLOSE, LOOT_ALL = "Close", "LootAll"
CONTAINER, CONTAINER_KEY = 24, "backpack_small"
NUMBERS = range(13400, 14400)                            # ANNOUNCING_NUMBERS.md
BEFORE = 0.6                                             # seconds a thing is in the game before something names it (give.py), at most:
ASK = 0.05                                               # so often it is asked whether the game has it already (give.there)
AFTER = 1.0                                              # and how long it stays when nothing names it any more (an update can be dated back)
PART_BITS = 900                                          # the open window in a message without its container (MEASURED, test)
MORE = "There is more in it: use Loot All"

_now: "LootPanel | None" = None
_other: "LootPanel | None" = None                        # box_panel.py: the same window for a box of the player's own (ALTA_BOX_PANEL)


def enabled() -> bool:
    return switches.on(SWITCH)


class Stack:
    """One tile: a stack of the box, and the entity that shows it (None: not in the game)."""
    __slots__ = ("key", "count", "entity")

    def __init__(self, key: str, count: float, entity: int | None = None) -> None:
        self.key, self.count, self.entity = key, count, entity


class Lent:
    """For give.Giver.using: the entities of the tiles that are taken now. `part`: the tile of which only a part goes, it keeps its own."""

    def __init__(self, panel, stacks: list, part: Stack | None = None) -> None:
        self.panel, self.part = panel, part
        self.rows = {stack.entity: stack for stack in stacks if stack.entity in panel._ready}

    def of(self, key: str) -> list:
        return [entity for entity, stack in self.rows.items() if stack.key == key]

    def share(self, key: str) -> int | None:
        """ALTA_LOOT_SPLIT. -> the entity both stacks name from now on; None: not so."""
        part, world = self.part, self.panel.world
        if part is None or part.key != key or part.entity not in self.panel._ready or not self.panel.may_share():
            return None
        if world.room_bits is not None:
            world.room_bits -= _row_bits()
        return part.entity

    def take(self, entity: int) -> int:
        """It is the backpack's now. -> its bits and those of its row, which stay taken off the room."""
        panel, stack = self.panel, self.rows.pop(entity, None)
        if stack is None:                                # shared: the tile keeps a row, the thing itself is counted where it is carried
            whole, panel._bits[entity] = panel._bits[entity], _row_bits()
            return whole
        panel._ready.discard(entity)
        stack.entity = None
        if _most(stack.key) == 1:
            panel._out.add(entity)
        return panel._bits.pop(entity)


def _row_bits() -> int:
    from . import give
    return give.ROW_BITS


class Slots(BoxSlots):
    """The open box as item_moves.py sees a container, with the slots of the tiles: a tile keeps its slot while the others go."""

    def __init__(self, panel) -> None:
        super().__init__(panel.box)
        self.panel = panel

    @property
    def slots(self) -> dict:
        return {n: (stack.entity or 0, stack.key, stack.count) for n, stack in self.panel.stacks().items()}


class Page:
    """What loot_window.py knows an opening by."""
    putting = False


class LootPanel:
    """One for each join. To loot_window.LootWindow (`of`) it is the window: `open`, `here`, `page`, `hide`."""

    def __init__(self, of) -> None:
        self.of, self.server, self.world, self.panels = of, of.server, of.world, of.server.panels
        self.bag, self.giver = self.world.bag, self.server.giver
        self._things = self.world.things                 # sim.new_game makes a new one: then this join is over
        self._numbers = itertools.cycle(NUMBERS)
        self.page = self.box = self.number = self.container = None
        self._tiles: dict[int, Stack] = {}               # slot -> its stack
        self._seen: dict = {}                            # what the box held when the slots were last made
        self._first: int | None = None                   # the slot something is taken from now: that tile gets smaller
        self._bits: dict[int, int] = {}                  # what each entity of the open box takes of a message
        self._ready: set[int] = set()                    # those the game has had for long enough to be named
        self._out: set[int] = set()                      # tools and weapons that left with their number: wear and quality hang on it, no other gets it
        self._lent: set[int] = set()                     # these outlive the closing for a moment: Loot All hands them over (hold, sweep)
        self._opening = 0                                # goes up with every opening: a plan of an earlier one does nothing
        self._told = self._says = False                  # MORE was told once in this opening; it still stands, or waits to be shown

    # -- as a window --
    def here(self) -> bool:
        return _now is self and self.world.things is self._things and self.world.bag is self.bag

    @property
    def open(self) -> bool:
        return self.panels.open == NAME

    def hide(self) -> None:
        if self.open:
            self.panels._show(None)

    def size(self) -> int:
        """The slots the container says it has."""
        return SLOTS

    # -- the slots --
    def stacks(self) -> dict:
        """{slot: Stack} of what the box holds now."""
        holds = {key: float(n) for key, n in (self.box.holds or {}).items() if float(n) > 0} if self.box is not None else {}
        first, self._first = self._first, None
        if holds == self._seen:
            return self._tiles
        self._seen = holds
        for key in dict.fromkeys([*(stack.key for stack in self._tiles.values()), *holds]):
            # What goes, goes from the tile that was clicked, then from those without a picture, then from the last ones.
            mine = sorted((n for n, stack in self._tiles.items() if stack.key == key), key=lambda n: (n == first, self._tiles[n].entity is None, n))
            change, most = holds.get(key, 0.0) - sum(self._tiles[n].count for n in mine), _most(key)
            while change < 0 and mine:                   # the tile that was clicked first, then the last ones
                stack = self._tiles[mine[-1]]
                off = min(stack.count, -change)
                stack.count, change = stack.count - off, change + off
                if stack.count <= 0:
                    del self._tiles[mine.pop()]
            for n in mine:                               # onto the stacks that are there
                add = min(change, most - self._tiles[n].count)
                if add > 0:
                    self._tiles[n].count, change = self._tiles[n].count + add, change - add
            while change > 0 and len(self._tiles) < SLOTS:
                free = next(n for n in range(SLOTS) if n not in self._tiles)
                self._tiles[free] = Stack(key, min(change, most))
                change -= self._tiles[free].count
        if sum(stack.count for stack in self._tiles.values()) != sum(holds.values()):
            # Half stacks took the places of others: packed anew. More than SLOTS stacks lie in it: the rest shows when places get free.
            old = list(self._tiles.values())
            self._tiles = {}
            for n, (_, key, count) in BoxSlots(self.box).slots.items():
                same = next((stack for stack in old if stack.key == key), None)
                self._tiles[n] = Stack(key, count, same.entity if same else None)
                if same:
                    old.remove(same)
            self._seen = {} if len(self._tiles) >= SLOTS else holds      # looked at again each time while not all of it is in a slot
        return self._tiles

    def slots(self) -> Slots:
        return Slots(self)

    def taking(self, slot: int) -> None:
        """HOOK loot_drag.Drag.out: the next that goes, goes from this tile."""
        self.stacks()
        self._first = slot

    # -- the things in the game --
    def _instances(self) -> list:
        """The scripts of the box's container: a Small Backpack's, with the box's own ledger."""
        from . import inventory
        from .inventory import Optional_, SlotMap, item_stack
        shown = {n: stack for n, stack in self.stacks().items() if stack.entity in self._ready}
        size, used = float(self.size()), float(len(shown))
        named = {"Ledger": SlotMap({n: item_stack(stack.entity, stack.count) for n, stack in shown.items()}),
                 "AvailableSlotCount": Optional_(size - used), "BaseSlotCount": Optional_(size), "SlotCount": Optional_(size),
                 "OccupiedSlotCount": used, "GridBased": True, **inventory._IC_NO_SLOT}
        out = self.bag._instances(CONTAINER_KEY)
        for inst in out:
            if inst["script"] == CONTAINER:
                inst["state"] = dict(inst["state"], var_values={inventory._IC_SIMULATED[k]: v for k, v in named.items()})
        return out

    def _add(self, key: str, more: int = 0) -> int | None:
        """One entity more in the game, an item or (CONTAINER_KEY) the container. -> its number; None: no room for it."""
        from . import give, producer
        world, prod, bag = self.world, self.world.producer, self.bag
        if len(self._out) > len(NUMBERS) // 2:
            self._out.clear()
        kept = give.carried_numbers(bag) | self._out     # what was taken out of a box keeps its number in the backpack
        number = next(n for n in self._numbers if n not in prod.entities and n not in kept)
        appear = max(1, prod.frame_index + 1)
        if key == CONTAINER_KEY:
            bag.live[number] = self._instances
        try:
            producer.try_out([bag._entity(number, key, appear)])
            bits = self.giver._bits_of(bag, number, key, appear) + give.ROW_BITS + more
            if world.room_bits is not None:
                if world.used_bits(wild=False) + bits + world.THING_BITS > world.room_bits:
                    bag.live.pop(number, None)
                    return None
                world.room_bits -= bits
        except Exception:
            bag.live.pop(number, None)
            raise
        entity = bag._entity(number, key, appear)
        entity.ds_leader = self.giver.body_id            # the game replays the player and what it carries together
        prod.add_entity(entity)
        self._bits[number] = bits
        return number

    def _soon(self, numbers, do) -> None:
        """`do` as soon as the game has these things, and after BEFORE seconds in any case."""
        from . import give
        until, numbers = self.world.clock + BEFORE, list(numbers)

        def look() -> None:
            if self.world.clock >= until - 1e-6 or give.there(self.server, numbers):
                do()
            else:
                self.world.at(min(until, self.world.clock + ASK), look)
        self.world.at(min(until, self.world.clock + ASK), look)

    def _name(self, numbers: list) -> None:
        """They have been in the game for long enough."""
        if self.here():
            self._ready |= {n for n in numbers if n in self._bits}
            self.panels._changed()

    def _drop(self, numbers) -> None:
        """These entities leave the game, a moment after the last message that names them. Their room is free at once."""
        gone = [n for n in numbers if n in self._bits]
        for n in gone:
            self._ready.discard(n)
            bits = self._bits.pop(n)
            if self.world.room_bits is not None:
                self.world.room_bits += bits
        prod = self.world.producer

        def leave() -> None:
            for n in gone:
                if n in self.giver._bits:                # the backpack has it: it goes when that has not (give._tidy)
                    continue
                prod.remove_entity(n)
                self.bag.live.pop(n, None)
        if gone:
            self.world.at(self.world.clock + AFTER, leave)

    def _fill(self) -> list:
        """An entity for every stack that has none, as far as there is room. -> the new ones."""
        new = []
        for stack in self.stacks().values():
            if stack.entity is None:
                try:
                    stack.entity = self._add(stack.key)
                except Exception as ex:  # noqa: BLE001 - this one is not shown; Loot All gives it
                    log.info("[LOOT PANEL] %s has no tile: %s: %s", stack.key, type(ex).__name__, ex)
                if stack.entity is not None:
                    new.append(stack.entity)
        return new

    def tend(self) -> None:
        """HOOK loot_window.LootWindow._look, five times a second while it is open: what was put in gets its tile, the entity of
        what went leaves."""
        if self.container is None:
            return
        new = self._fill()
        self._drop(set(self._bits) - {self.container} - {stack.entity for stack in self._tiles.values()})
        if new:
            self._soon(new, lambda: self._name(new))
        if all(stack.entity is not None for stack in self._tiles.values()):
            self.unsay()
        elif not self._told:
            self._told = self._says = True
            self.of._tell(MORE)

    def unsay(self) -> None:
        """MORE is not true any more. SEEN by the owner (26 December): the line waited behind the window (red_message.HOLD) and came when
        Loot All had just emptied the box."""
        if self._says:
            self._says = False
            from . import red_message
            red_message.take_back(MORE)

    # -- what changes hands keeps its entity --
    def may_share(self) -> bool:
        """Two stacks may name one entity (ALTA_LOOT_SPLIT), and there is room for the one row more."""
        world = self.world
        return switches.on(SPLIT) and (world.room_bits is None or world.used_bits(wild=False) + _row_bits() <= world.room_bits)

    def lend(self, slot: int | None = None, whole: bool = True) -> Lent:
        """What give.Giver.using takes over: the tile in this slot (not `whole`: a part of it goes), None: every tile."""
        stacks = self.stacks()
        if slot is None:
            return Lent(self, list(stacks.values()))
        stack = stacks.get(slot)
        return Lent(self, [stack] if stack is not None and whole else [], None if whole else stack)

    def hold(self, lent: Lent) -> None:
        """The window closes now and these are handed over then: until sweep() they stay."""
        self._lent = set(lent.rows)

    def sweep(self) -> None:
        self._lent = set()
        if self.container is None:
            self._drop(list(self._bits))

    def bare(self, key: str) -> int:
        """How many stacks of it lie in the box without a tile."""
        return sum(stack.key == key and stack.entity is None for stack in self.stacks().values())

    def put_in(self, entity: int, key: str, bare: int = 0) -> bool:
        """HOOK loot_drag.Drag.into, box_panel.BoxWindow.into: a stack of the backpack has gone into the box, and has its tile in the same
        moment, with the entity it had. `bare`: so many stacks of it had none before. -> False: it would lie in there unseen."""
        giver, world = self.giver, self.world
        new = [stack for stack in self.stacks().values() if stack.key == key and stack.entity is None]
        if len(new) > bare and entity in giver._bits and entity not in self._bits:
            free, row = entity not in self._carried(), _row_bits()
            if free:                                     # the whole stack went: the thing is the box's now, its room with it
                bits = giver._bits.pop(entity) + row
                giver._gone.discard(entity)
                if world.carried_bits is not None:
                    world.carried_bits -= bits
            if free or self._no_room_for(key) and self.may_share():
                if not free:
                    bits = row
                    if world.room_bits is not None:
                        world.room_bits -= row
                new.pop(0).entity = entity
                self._bits[entity] = bits
                self._ready.add(entity)
        if len(new) > bare:                              # a part of a stack: an entity of its own
            fresh = self._fill()
            if fresh:
                self._soon(fresh, lambda: self._name(fresh))
        return sum(stack.entity is None for stack in new) <= bare

    def _carried(self) -> set:
        """The things the backpack still has in some place."""
        from . import quick_slots
        bag = self.bag
        return ({row[0] for row in bag.slots.values()} | {row[0] for row in self.giver.waiting} | quick_slots.entities()
                | (set(bag.in_hands()) if callable(getattr(bag, "in_hands", None)) else set()))

    def _no_room_for(self, key: str) -> bool:
        world, prod = self.world, self.world.producer
        if world.room_bits is None:
            return False
        bits = self.giver._bits_of(self.bag, NUMBERS[0], key, max(1, prod.frame_index + 1)) + _row_bits()
        return world.used_bits(wild=False) + bits + world.THING_BITS > world.room_bits

    # -- opening and closing --
    def show(self, number: int, box) -> bool:
        """HOOK loot_window.LootWindow._show. -> True: it opens (when the game has the things) or is on its way already. False: it cannot be sent."""
        if self.box is box and self.container is not None:
            return True
        self._clear()
        self.number, self.box, self._told, self._says = number, box, False, False
        self._opening += 1
        this = self._opening
        try:
            shape = _shape()
            if (shape.get("var_members"), shape.get("branch_bits")) != SHAPE:
                raise ValueError(f"script {SCRIPT} is recorded with another shape than this file was written for")
            self.container = self._add(CONTAINER_KEY, PART_BITS)
            tiles = self._fill() if self.container is not None else []
        except Exception as ex:  # noqa: BLE001 - then without a window
            log.warning("[LOOT PANEL] no window: %s: %s", type(ex).__name__, ex)
            tiles = []
        if not tiles:
            log.info("[LOOT PANEL] %s cannot be shown (no room in the messages, or nothing with a tile): all of it at once", box.name)
            self._clear()
            return False
        self._soon(self._bits, lambda: self._open(this))
        return True

    def _open(self, this: int) -> None:
        """The game has the things now: the window comes, if the player still stands there and does nothing else."""
        if this != self._opening or self.container is None:
            return
        of = self.of
        of.number, of.box = self.number, self.box
        if not self.here() or self.panels.open is not None or not of.there():
            of.number = of.box = None
            self._clear()
            return
        self._ready |= set(self._bits)
        self.page = of.page = Page()
        of.window, of.since = self, self.world.clock
        register()
        self.panels._show(NAME)
        of.shown(self.box, self.number)

    def closed(self, number: int, box) -> None:
        """HOOK loot_window.LootWindow.close. An empty box goes now."""
        loot = self.of.loot
        if not box.holds:
            self.unsay()
        self._clear()
        if not box.holds and not box.busy and loot.giver is not None and loot.boxes.get(number) is box:
            loot._hand_over(number, [])

    def _clear(self) -> None:
        self._drop([n for n in self._bits if n not in self._lent])
        self.page = self.box = self.number = self.container = None
        self._tiles, self._seen, self._first = {}, {}, None

    # -- what the body says --
    def part(self, entity: int, instances: list) -> tuple | None:
        """Script 5344 as the body has it while the window is open."""
        from .inventory import AssetRef, EntityRef, ListOf
        from .producer import NodeHandle
        at = {row[1]: row[0] for row in instances}
        if HUD not in at or INVENTORY not in at or INSTANCE in {row[0] for row in instances}:
            return None
        values = {P_VISIBLE: ListOf(AssetRef(PANEL), AssetRef(INVENTORY_PANEL)),
                  P_PANEL_WIDGET: NodeHandle(entity, at[HUD], HUD_PANEL_LAYER), P_BOX_WIDGET: NodeHandle(entity, INSTANCE, P_BOX),
                  P_ENUM: AssetRef(PANEL), P_CONTAINER: EntityRef(self.container)}
        if self.number in self.world.producer.entities:
            values[P_LOOT] = EntityRef(self.number)
        return INSTANCE, SCRIPT, dict(_shape(), parent=at[INVENTORY], branch_value=OPEN_BITS, var_values=values)

    def more(self, netid: int) -> dict:
        """More values of the HUD's (279) or the inventory's (703) script while it is open: none here. See box_panel.py."""
        return {}

    def click(self, instance: int, state: int, event: str) -> bool:
        if (instance, state) == (INSTANCE, P_BOX) and event in (CLOSE, LOOT_ALL):
            self.of.take_all() if event == LOOT_ALL else self.of.close()
            return True
        return False


def _shape() -> dict:
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    shape = script_state.state_for(sim.ADIC_RECORDS[SCRIPT], 2)
    if shape is None:
        raise ValueError(f"no recorded shape for script {SCRIPT}")
    return shape


def register() -> None:
    """Makes the window known by its name to panels.py and windows.py; only when it opens."""
    from . import panels, windows
    panels.PANEL_ASSET.setdefault(NAME, PANEL)
    windows.WINDOWS.setdefault(NAME, windows.Window(PANEL, SCRIPT, SHAPE[0], frame=P_BOX, x=CLOSE, why_not="it is opened at a box (loot_panel.py)"))


def _open_now() -> LootPanel | None:
    if _other is not None and _other.page is not None and _other.here() and _other.open:
        return _other
    return _now if _now is not None and _now.here() and _now.open and _now.container is not None else None


def shown_entities() -> set:
    """HOOK give.Giver._tidy: what a tile of an open box shows stays in the game, also when the backpack has it no more."""
    return {stack.entity for panel in (_now, _other) if panel is not None and panel.container is not None
            for stack in panel._tiles.values() if stack.entity is not None}


# --- the hooks ----------------------------------------------------------------------------------------------------------
def with_parts(instances: list, entity: int) -> list:
    """The body's script instances with 5344 among them while the window is open, else the same list. HOOK: ds/server.py, beside
    red_message.with_parts. Never raises."""
    panel = _open_now()
    if panel is None:
        return instances
    try:
        part = panel.part(entity, instances)
        return instances if part is None else sorted([*instances, part], key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001
        log.error("[LOOT PANEL] the window could not be written: %s: %s", type(ex).__name__, ex)
        return instances


def live_state(netid: int, made: dict) -> dict:
    """The HUD's script (279) and the inventory's (703) are told that the inventory is open beside the box (READ: state 6 of 5344).
    HOOK: window_registry.py, the end of the chain `live`."""
    if netid not in (HUD, INVENTORY) or _open_now() is None:
        return made
    from .inventory import AssetRef, ListOf
    both, values = ListOf(AssetRef(PANEL), AssetRef(INVENTORY_PANEL)), dict(made.get("var_values") or {})
    values[HUD_VISIBLE if netid == HUD else INV_VISIBLE] = both
    values.update(_open_now().more(netid))
    return dict(made, var_values=values) if netid == HUD else dict(made, branch_value=made.get("branch_value", 0) | 1, var_values=values)


def feed_click(entity: int, instance: int, state: int, event: str) -> bool:
    """HOOK: window_registry.py, the chain `click`. The X of the inventory beside it closes both."""
    panel = _open_now()
    if panel is None or entity != panel.giver.body_id:
        return False
    from .panels import X_BUTTON
    try:
        if event == X_BUTTON and (entity, instance, state) == panel.panels._frame:
            panel.of.close()
            return True
        return panel.click(instance, state, event)
    except Exception as ex:  # noqa: BLE001 - what was not handed over is still in the box
        log.error("[LOOT PANEL] the click: %s: %s", type(ex).__name__, ex)
        return False


def joined(of) -> LootPanel | None:
    """HOOK loot_window.joined. None: off, or it cannot be sent in this join."""
    global _now, _other
    _now = _other = None
    server = of.server
    if not enabled():
        return None
    bag = getattr(server.world, "bag", None)
    if bag is None or bag.mode != 2 or getattr(server, "giver", None) is None or getattr(server, "panels", None) is None:
        log.warning("[LOOT PANEL] off: it needs the backpack in Simulated mode, give.py and the HUD")
        return None
    _now = LootPanel(of)
    return _now
