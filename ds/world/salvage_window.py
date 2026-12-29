"""The salvage station's own window: two fields of tiles, Start, Stop, the bar of the thing in work, Take All (25 December 2026).

  ALTA_SALVAGE_WINDOW=frame   F at a salvage station (ALTA_SALVAGE=1, salvage.py) opens the game's own window without its two fields: only to see that
                              the scripts do no harm and the frame with its title comes. Nothing can be put in there.
  ALTA_SALVAGE_WINDOW=1       all of it, and the station can be used with the mouse.
Needs the backpack (ALTA_BAG) and the HUD (ALTA_PANELS). NOT SEEN IN A GAME YET. Off: nothing is made and every byte is as before. On: also as before
until F is pressed at a station; all that is new comes with the opening and goes with the closing. No room in the messages, or a form that is not
the recorded one: today's page in the list window (ALTA_WINDOW_PAGES). /salvage works beside it.

IN THE WINDOW. A drag from the backpack into the upper field, or a right click in the backpack, puts a stack in; a right click or a drag takes a thing back
out, or a finished part. Start, Stop and Take All are the window's buttons. The X, Escape, Tab or walking away close it; the work goes on. Every rule
is salvage.py's (Bench): here is only what the game is shown and what its clicks mean. Refusals are told on the HUD (red_message.py).

WHAT THE GAME DOES (READ, emulator_out/swarm4/game-side/reader/out/DR_Component_Salvager.txt). Script 2743 stands on the station: state [4] makes the input
container, [7] the output, Running, ActiveSlot, Progress (a chaser) and Duration say how the work goes. F puts the player into Interactors, and state [29]
runs the part 4563 ON THE PLAYER for each of them: [0] and [1] switch the inventory (203) and the salvager's panel (1552) on, [2] waits until the panel is in
the HUD's list, [4] draws WBP_StandardPanel with ^Mode.Title, [5] WBP_SalvagerInterface in it with every word from ^Mode, and [6], which the game runs alone,
asks both containers for their grids. Buttons: OnStartClicked, OnStopClicked, OnTakeAll of [5], OnClosed of [4] (actions 10, 11, 16, 17).

HOW IT IS SENT, and where each form was seen before:
- 2743 on the player's BODY with 4563 under it, as the shop window has the shopkeeper's 2392 and its part 4204 there (PLAYED by the owner), and like there
  without a note of the copy: [29] is a "for each TARGET", which has no list of copies (shop_window.py, READ). Sent are
  values and the outcomes of conditions: "is placed" of 2743, "the list holds the panel" of 4563.
- the containers are entities with the scripts of a second Small Backpack, each stack an entity: loot_panel.py's way, which no run has shown yet either.
- both layouts are recorded (MEASURED, data/script_state.json: 57 members and 41 bits, 5 and 33); 9220 and 1552 are numbers of the game's dictionary.
INFERRED: that 2743 does no harm on a body (its state [1] lets the game predict the containers with it; the crafting manager 356, which stands on the
body and was SEEN, has the same state); that the buttons are told by the names above.
NOT SENT: Overflow, a list of records (then the window would say "output full" itself; here the HUD says it), the speed scalar, the lock on the slot in work
(the server refuses to give that thing out).
The research station has the same script with another mode, and asks before it stops: it keeps its page.

Numbers: script instances 21202 and 21203 on the body, entities 12400 to 12439 (each again only when it has left)."""
from __future__ import annotations

import itertools
import logging
import math

from .. import switches

log = logging.getLogger("ds.salvage_window")

SWITCH, NAME = "ALTA_SALVAGE_WINDOW", "salvager"         # NAME: its name among the windows (panels.HudPanels.open)
PANEL, INVENTORY_PANEL, MODE = 1552, 203, 9220           # STUI_EHUDPanel_Salvager, STUI_EInventoryPanel, STUI_ESalvageMode_Salvage
HUD, HUD_PANEL_LAYER, HUD_VISIBLE = 279, 25, 3           # as panels.py
INVENTORY, INV_VISIBLE = 703, 1
STATION, STATION_SHAPE, ON_BODY = 2743, (57, 41), 21202  # members and bits
PART, PART_SHAPE, ON_BODY_PART = 4563, (5, 33), 21203
PLACED = 1 << 28                                         # 2743: the condition [26]
LINKED, LISTED = 1 << 4, 1 << 29                         # 4563: it was started; the HUD's list holds the panel
S_INTERACTORS, S_PROGRESS, S_MODE, S_PANEL, S_ACTIVE, S_BASE, S_DURATION, S_IN, S_OUT, S_OUT_COUNT, S_COUNT, S_RUNNING = (
    17, 20, 27, 29, 37, 38, 41, 43, 47, 48, 51, 56)
P_VISIBLE, P_PANELS_WIDGET, P_PANEL_WIDGET, P_SALVAGER_WIDGET, P_SRC = range(5)
FRAME, INSIDE = 4, 5                                     # the states with the two widgets
CLOSED, START, STOP, TAKE_ALL = "OnClosed", "OnStartClicked", "OnStopClicked", "OnTakeAll"
CONTAINER, CONTAINER_KEY = 24, "backpack_small"
NUMBERS = range(12400, 12440)
BEFORE, AFTER, LOOK = 0.6, 1.0, 0.2                      # seconds: as loot_panel.py; how often the open window is looked after
REACH = 450.0                                            # OURS: a little more than F reaches (salvage.REACH)
PART_BITS = 2300                                         # both scripts in a message (MEASURED: tests/test_salvage_window.py)
INPUT, OUTPUT = "in", "out"
FULL = "The output is full: take something out first"    # OURS

_now: "SalvageWindow | None" = None


def level() -> str:
    text = switches.text(SWITCH).strip().lower()
    return "all" if text in ("1", "on", "yes", "true", "all") else "frame" if text == "frame" else ""


def _refused(why) -> Exception:
    from .item_moves import Refused
    return Refused(str(why))


class Side:
    """The input or the output of the open station as item_moves.py sees a container."""

    def __init__(self, window, side: str) -> None:
        self.window, self.side, self.locked = window, side, frozenset()
        self.kind = {"slot_count": window.size(side)}

    @property
    def slots(self) -> dict:
        tiles = self.window.tiles
        return {n: (tiles.get((self.side, n), (None, 0))[1] or 0, key, count) for n, (key, count) in self.window.holds(self.side).items()}


class SalvageWindow:
    """One for each join."""

    def __init__(self, server, bench) -> None:
        self.server, self.world, self.panels, self.bench = server, server.world, server.panels, bench
        self.bag, self.giver, self.items = self.world.bag, server.giver, getattr(server, "item_moves", None)
        self._things = self.world.things                 # sim.new_game makes a new one: then this join is over
        self._numbers = itertools.cycle(NUMBERS)
        self.number: int | None = None                   # the station whose window is open or on its way
        self.containers: dict[str, int] = {}             # INPUT, OUTPUT -> the entity
        self.tiles: dict[tuple, tuple] = {}              # (side, slot) -> (item, its entity)
        self._bits: dict[int, int] = {}                  # what each entity takes of a message
        self._ready: set[int] = set()                    # those the game has had for long enough to be named
        self._turn, self._told, self._last = 0, False, None

    # -- as a window --
    def here(self) -> bool:
        return _now is self and self.world.things is self._things and self.world.bag is self.bag

    @property
    def open(self) -> bool:
        return self.number is not None and self.panels.open == NAME

    def there(self) -> bool:
        """The station still stands, and the player before it."""
        thing, player = self.world.things.get(self.number), self.world.player
        return (thing is not None and player is not None and self.bench.is_mine(self.number) and not self.world.health.down
                and math.dist(player.position[:2], thing.place[:2]) <= REACH)

    # -- what the station holds --
    def size(self, side: str) -> int:
        return self.bench.SLOTS_IN if side == INPUT else self.bench.SLOTS_OUT

    def holds(self, side: str) -> dict:
        """{slot: (item, how many)}"""
        if self.number not in self.world.things:
            return {}
        machine = self.bench.machine(self.number)
        return ({n: (p.key, p.count) for n, p in sorted(machine.inputs.items())} if side == INPUT
                else {n: (key, count) for n, (key, count) in sorted(machine.out.slots.items())})

    # -- the things in the game --
    def _instances(self, side: str) -> list:
        """The scripts of one container: a Small Backpack's, with this side's own ledger (loot_panel.py)."""
        from . import inventory
        from .inventory import Optional_, SlotMap, item_stack
        shown = {n: item_stack(self.tiles[side, n][1], count) for n, (key, count) in self.holds(side).items()
                 if self.tiles.get((side, n), (None, None))[0] == key and self.tiles[side, n][1] in self._ready}
        size, used = float(self.size(side)), float(len(shown))
        named = {"Ledger": SlotMap(shown), "AvailableSlotCount": Optional_(size - used), "BaseSlotCount": Optional_(size),
                 "SlotCount": Optional_(size), "OccupiedSlotCount": used, "GridBased": True, **inventory._IC_NO_SLOT}
        out = self.bag._instances(CONTAINER_KEY)
        for inst in out:
            if inst["script"] == CONTAINER:
                inst["state"] = dict(inst["state"], var_values={inventory._IC_SIMULATED[k]: v for k, v in named.items()})
        return out

    def _add(self, key: str, side: str = "", more: int = 0) -> int | None:
        """One entity more in the game: an item, or the container of a `side`. -> its number; None: no room for it now."""
        from . import give, producer
        world, prod, bag = self.world, self.world.producer, self.bag
        number = next((n for n in itertools.islice(self._numbers, len(NUMBERS)) if n not in prod.entities), None)
        if number is None:
            return None
        appear = max(1, prod.frame_index + 1)
        if side:
            bag.live[number] = lambda: self._instances(side)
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

    def _drop(self, numbers) -> None:
        """These entities leave a moment after the last message that names them. Their room is free at once."""
        gone = [n for n in numbers if n in self._bits]
        for n in gone:
            self._ready.discard(n)
            bits = self._bits.pop(n)
            if self.world.room_bits is not None:
                self.world.room_bits += bits
        prod = self.world.producer

        def leave() -> None:
            for n in gone:
                prod.remove_entity(n)
                self.bag.live.pop(n, None)
        if gone:
            self.world.at(self.world.clock + AFTER, leave)

    def _fill(self) -> list:
        """A tile for every stack that has none, and none for what is gone. -> the new entities."""
        if not self.containers:                          # =frame
            return []
        want, new = {(side, n): key for side in (INPUT, OUTPUT) for n, (key, _) in self.holds(side).items()}, []
        old = {at: row for at, row in self.tiles.items() if want.get(at) != row[0]}
        for at in old:
            del self.tiles[at]
        spare = [row for row in old.values()]
        for at, key in want.items():
            if at in self.tiles:
                continue
            same = next((row for row in spare if row[0] == key), None)      # the same thing in another slot: its entity goes along
            if same is not None:
                spare.remove(same)
                self.tiles[at] = same
                continue
            try:
                entity = self._add(key)
            except Exception as ex:  # noqa: BLE001 - it has no tile; Take All and /salvage give it all the same
                log.info("[SALVAGE WINDOW] %s has no tile: %s: %s", key, type(ex).__name__, ex)
                entity = None
            if entity is None:
                if not self._told:
                    self._told = True
                    self._say("Not everything in it can be shown: use Take All")
                continue                                 # the next look tries again
            self.tiles[at] = (key, entity)
            new.append(entity)
        self._drop([row[1] for row in spare])
        return new

    # -- opening, looking after, closing --
    def show(self, number: int) -> bool:
        """-> True: it opens (in BEFORE seconds) or is on its way already. False: it cannot be sent, the page has to do."""
        if self.number == number and (self.open or self._last is None):
            return True                                  # (shut a moment ago, and _look has not seen it yet: opened anew)
        self._clear()
        self.number = number
        self._turn += 1
        turn = self._turn
        try:
            why = fits()
            if why:
                raise ValueError(why)
            if level() == "all":
                for side, more in ((INPUT, PART_BITS), (OUTPUT, 0)):
                    entity = self._add(CONTAINER_KEY, side, more)
                    if entity is None:
                        raise ValueError("no room in the messages")
                    self.containers[side] = entity
                self._fill()
            elif self.world.room_bits is not None and self.world.used_bits() + PART_BITS > self.world.room_bits:
                raise ValueError("no room in the messages")
        except Exception as ex:  # noqa: BLE001
            log.warning("[SALVAGE WINDOW] the page instead: %s: %s", type(ex).__name__, ex)
            self._clear()
            return False
        self.world.at(self.world.clock + BEFORE, lambda: self._open(turn))
        return True

    def _open(self, turn: int) -> None:
        if turn != self._turn or self.number is None:
            return
        if not self.here() or self.panels.open is not None or not self.there():
            self._clear()
            return
        self._ready |= set(self._bits)
        self._last = self._state()
        register()
        self.panels._show(NAME)
        self.world.at(self.world.clock + LOOK, lambda: self._look(turn))

    def _state(self) -> tuple:
        """What the window shows, without the clock: another one has to be sent."""
        machine = self.bench.machine(self.number)
        return machine.running, machine.active, tuple(self.holds(INPUT).items()), tuple(self.holds(OUTPUT).items()), bool(machine.over), frozenset(self._ready)

    def _look(self, turn: int) -> None:
        if turn != self._turn or self.number is None:
            return
        try:
            if not self.here() or not self.open or not self.there():
                self.close()
                return
            self.tend()
        except Exception:  # noqa: BLE001 - what is in the station is not touched by this
            log.exception("[SALVAGE WINDOW] closed")
            self.close()
            return
        self.world.at(self.world.clock + LOOK, lambda: self._look(turn))

    def tend(self) -> None:
        new, turn = self._fill(), self._turn
        if new:
            def name() -> None:
                if turn == self._turn and self.here():
                    self._ready.update(n for n in new if n in self._bits)
            self.world.at(self.world.clock + BEFORE, name)
        state = self._state()
        if state != self._last:
            if state[4] and not (self._last and self._last[4]):
                self._say(FULL)
            self._last = state
            self.panels._changed()

    def close(self) -> None:
        if self.here() and self.open:
            self.panels._show(None)
        self._clear()

    def _clear(self) -> None:
        self._turn += 1
        self._drop(list(self._bits))
        self.number, self._told, self._last = None, False, None
        self.containers, self.tiles = {}, {}

    def _say(self, text: str) -> None:
        from . import red_message
        red_message.say(text)

    # -- what the body says --
    def rows(self, entity: int, instances: list) -> list:
        from .chaser import Chaser
        from .inventory import AssetRef, EntityRef, ListOf
        from .producer import NodeHandle
        at = {row[1]: row[0] for row in instances}
        if HUD not in at or {ON_BODY, ON_BODY_PART} & {row[0] for row in instances}:
            return []
        machine, me, frame = self.bench.machine(self.number), EntityRef(entity), max(0, self.world.producer.frame_index)
        active, seconds, done = machine.active, 0.0, 0.0
        if active is not None:                           # the work is reckoned once a second: how far it is in this moment
            seconds = self.bench.seconds(machine.inputs[active])
            done = min(seconds, machine.done + (max(0.0, self.world.clock - self.bench._clock) if machine.running else 0.0))
        runs = machine.running and active is not None
        values = {S_INTERACTORS: ListOf(me), S_MODE: AssetRef(MODE), S_PANEL: AssetRef(PANEL), S_ACTIVE: float(-1 if active is None else active),
                  S_BASE: float(self.size(INPUT)), S_COUNT: float(self.size(INPUT)), S_OUT_COUNT: float(self.size(OUTPUT)),
                  S_DURATION: float(seconds), S_RUNNING: bool(machine.running),
                  S_PROGRESS: Chaser.running(frame, done, 1.0) if runs else Chaser.still(frame, done)}
        if self.containers:
            values[S_IN], values[S_OUT] = EntityRef(self.containers[INPUT]), EntityRef(self.containers[OUTPUT])
        station = dict(_shape(STATION), branch_value=PLACED, var_values=values)
        part = dict(_shape(PART), parent=ON_BODY, branch_value=LINKED | LISTED, var_values={
            P_VISIBLE: ListOf(AssetRef(PANEL), AssetRef(INVENTORY_PANEL)), P_PANELS_WIDGET: NodeHandle(entity, at[HUD], HUD_PANEL_LAYER),
            P_PANEL_WIDGET: NodeHandle(entity, ON_BODY_PART, FRAME), P_SALVAGER_WIDGET: NodeHandle(entity, ON_BODY_PART, INSIDE), P_SRC: me})
        return [(ON_BODY, STATION, station), (ON_BODY_PART, PART, part)]

    # -- the buttons --
    def click(self, instance: int, state: int, event: str) -> bool:
        if (instance, state, event) == (ON_BODY_PART, FRAME, CLOSED):
            self.close()
            return True
        if (instance, state) != (ON_BODY_PART, INSIDE) or event not in (START, STOP, TAKE_ALL):
            return False
        do = {START: self.bench.start, STOP: self.bench.stop, TAKE_ALL: self.bench.take_out}[event]
        if self.there() and self.containers:
            self._do(lambda: do(self.number))
        return True

    def _do(self, do) -> None:
        from . import red_message
        from .trade import Refused
        try:
            log.info("[SALVAGE WINDOW] %s", do())
        except Refused as ex:
            log.info("[SALVAGE WINDOW] not done: %s", ex)
            red_message.refused(ex)
        self.tend()

    # -- the game's requests for its tiles --
    def container(self, go, entity: int):
        """Around ItemMoves._container: the station's two are containers of this player while its window is open."""
        side = next((side for side, n in self.containers.items() if n == entity), None) if entity is not None else None
        if side is None:
            return go(entity)
        if not (self.here() and self.open and self.there()):
            raise _refused("it is out of reach")
        return Side(self, side)

    def _bench(self, do) -> str:
        from .trade import Refused
        try:
            return do()
        except Refused as ex:
            raise _refused(ex) from None

    def move(self, go, bag, slot: int, dest, to, mode=0, count=None):
        """Around ItemMoves.move: a drag that begins or ends in one of the two fields."""
        if not isinstance(bag, Side) and not isinstance(dest, Side):
            return go(bag, slot, dest, to, mode, count)
        if mode or count is not None:
            raise _refused("only a whole stack goes in or out")      # OURS: a stack is one piece of work whatever its size
        if isinstance(bag, Side) and isinstance(dest, Side):
            if bag.side != INPUT or dest.side != INPUT:
                raise _refused("only the backpack and the station go together")
            return self._order(slot, to)
        if isinstance(dest, Side):
            if bag is not self.world.bag:
                raise _refused("only the backpack and the station go together")
            return self._in(slot, dest, to)
        if dest is not self.world.bag:
            raise _refused("only the backpack and the station go together")
        return self._out(bag, slot)

    def use(self, go, bag, slot: int):
        """Around ItemMoves.use, a right click: out of the station, or out of the backpack into it (READ: Deposit goes before equip and use)."""
        if isinstance(bag, Side):
            return self._out(bag, slot)
        if bag is self.world.bag and self.containers and self.here() and self.open and self.there():
            return self._in(slot, Side(self, INPUT), None)
        return go(bag, slot)

    def stays(self, go, bag, slot: int, *more):
        """Around ItemMoves.drop and .lock."""
        if isinstance(bag, Side):
            raise _refused("that lies in the station: take it first")
        return go(bag, slot, *more)

    def _in(self, slot: int, dest: Side, to) -> str:
        from .item_moves import stack_in
        if dest.side != INPUT:
            raise _refused("only finished parts lie there")
        entity, key, _ = stack_in(self.world.bag, slot)
        if not self.bench.fits(key):
            raise _refused("it cannot be taken apart")
        machine = self.bench.machine(self.number)
        before = set(machine.inputs)
        said = self._bench(lambda: self.bench.put(self.number, slot, entity))
        (at,) = set(machine.inputs) - before
        if to is not None and to not in machine.inputs:
            machine.inputs[to] = machine.inputs.pop(at)  # where it was dropped; the work takes the lowest slot first (READ [78])
        return said

    def _order(self, slot: int, to) -> str:
        machine = self.bench.machine(self.number)
        if slot not in machine.inputs or to is None or to == slot:
            raise _refused("it is not in there any more" if slot not in machine.inputs else "it lies there already")
        if machine.active in (slot, to):
            raise _refused("stop first: it is in work")
        one, other = machine.inputs.pop(slot), machine.inputs.pop(to, None)
        machine.inputs[to] = one
        if other is not None:
            machine.inputs[slot] = other
        return f"{one.key} from slot {slot} to {to} of the station"

    def _out(self, side: Side, slot: int) -> str:
        if side.side == INPUT:
            return self._bench(lambda: self.bench.back(self.number, slot))
        machine, bench = self.bench.machine(self.number), self.bench
        row = machine.out.slots.get(slot)
        if row is None:
            raise _refused("it is not in there any more")
        key, there = row
        n = min(there, math.floor(bench._room(key)))
        if n < 1:
            raise _refused("your backpack is full")
        self._bench(lambda: bench._give(key, n))         # raises when it does not go: then it is still in the station
        row[1] -= n
        if row[1] <= 0:
            del machine.out.slots[slot]
        bench._settle(machine)                           # what waited outside goes in
        bench.trade.changed()
        return f"{n:g} {key} out of the station"


def _shape(netid: int) -> dict | None:
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return script_state.state_for(sim.ADIC_RECORDS[netid], 2)


def fits() -> str:
    """"" when the recorded layouts are what this file was written for; else what is different."""
    from . import sim
    for netid, want in ((STATION, STATION_SHAPE), (PART, PART_SHAPE)):
        shape = _shape(netid)
        if not shape or (shape.get("var_members"), shape.get("branch_bits")) != want:
            return f"script {netid} is recorded with another shape than this file was written for"
    if not all(isinstance(sim.ADIC_RECORDS[n], int) for n in (PANEL, MODE)):
        return "the numbers of the dictionary are others"
    return ""


def register() -> None:
    """Makes the window known by its name to panels.py and windows.py; only when it opens."""
    from . import panels, windows
    panels.PANEL_ASSET.setdefault(NAME, PANEL)
    windows.WINDOWS.setdefault(NAME, windows.Window(PANEL, PART, PART_SHAPE[0], frame=FRAME, x=CLOSED,
                                                    why_not="it is opened at a salvage station (salvage_window.py)"))


def _open_now() -> SalvageWindow | None:
    return _now if _now is not None and _now.here() and _now.open else None


# --- the hooks ----------------------------------------------------------------------------------------------------------
def show(trade, number: int) -> bool:
    """HOOK shop_pages.at_thing, before the pages: F at a thing. -> True: it is a salvage station and its own window comes. Never raises."""
    window = _now
    try:
        if window is None or window.bench.trade is not trade or not window.here() or not window.bench.is_mine(number):
            return False
        return window.show(number)
    except Exception as ex:  # noqa: BLE001 - the page is still there
        log.error("[SALVAGE WINDOW] %s: %s", type(ex).__name__, ex)
        return False


def with_parts(instances: list, entity: int) -> list:
    """The body's script instances with 2743 and 4563 among them while the window is open, else the same list. HOOK: ds/server.py,
    beside loot_panel.with_parts. Never raises."""
    window = _open_now()
    if window is None:
        return instances
    try:
        rows = window.rows(entity, instances)
        return sorted([*instances, *rows], key=lambda row: row[0]) if rows else instances
    except Exception as ex:  # noqa: BLE001
        log.error("[SALVAGE WINDOW] it could not be written: %s: %s", type(ex).__name__, ex)
        return instances


def live_state(netid: int, made: dict) -> dict:
    """The HUD's script (279) and the inventory's (703) are told that the inventory is open beside it (READ: state 0 of 4563).
    HOOK: window_registry.py, the end of the chain `live`."""
    if netid not in (HUD, INVENTORY) or _open_now() is None:
        return made
    from .inventory import AssetRef, ListOf
    both, values = ListOf(AssetRef(PANEL), AssetRef(INVENTORY_PANEL)), dict(made.get("var_values") or {})
    values[HUD_VISIBLE if netid == HUD else INV_VISIBLE] = both
    return dict(made, var_values=values) if netid == HUD else dict(made, branch_value=made.get("branch_value", 0) | 1, var_values=values)


def feed_click(entity: int, instance: int, state: int, event: str) -> bool:
    """HOOK: window_registry.py, the chain `click`. The X of the inventory beside it closes both."""
    window = _open_now()
    if window is None or entity != window.giver.body_id:
        return False
    from .panels import X_BUTTON
    try:
        if event == X_BUTTON and (entity, instance, state) == window.panels._frame:
            window.close()
            return True
        return window.click(instance, state, event)
    except Exception as ex:  # noqa: BLE001 - what was not handed over is still in the station
        log.error("[SALVAGE WINDOW] the click: %s: %s", type(ex).__name__, ex)
        return False


def joined(server) -> SalvageWindow | None:
    """For ds/server.py, by name, at every join, after "salvage" and "loot_drag". None: off, or it cannot be sent in this join."""
    global _now
    _now = None
    if not level():
        return None
    from . import hooks, salvage
    trade, bag = getattr(server, "trade", None), getattr(server.world, "bag", None)
    bench, items = salvage.of(trade) if trade is not None else None, getattr(server, "item_moves", None)
    if bench is None or bag is None or bag.mode != 2 or getattr(server, "giver", None) is None or getattr(server, "panels", None) is None or items is None:
        log.warning("[SALVAGE WINDOW] off: it needs ALTA_SALVAGE, the backpack in Simulated mode, give.py and the HUD")
        return None
    _now = made = SalvageWindow(server, bench)
    # One step beside the loot window's (10 and 5, loot_drag.py): they hand on everything that does not name their own open box, and so do these.
    hooks.on(items, "_container").add(made.container, order=12, name="salvage window: its two fields", kind="around", replace=True)
    hooks.on(items, "move").add(made.move, order=12, name="salvage window: in and out", kind="around", replace=True)
    hooks.on(items, "use").add(made.use, order=6, name="salvage window: right click", kind="around", replace=True)
    hooks.on(items, "drop").add(made.stays, order=6, name="salvage window: not out of the station", kind="around", replace=True)
    hooks.on(items, "lock").add(made.stays, order=6, name="salvage window: no lock in the station", kind="around", replace=True)
    log.info("[SALVAGE WINDOW] on: %s", level())
    return made
