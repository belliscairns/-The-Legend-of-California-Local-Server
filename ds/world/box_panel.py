"""The game's own two panels for a container of the player's own: a storage box, the shipping bin, the horse's bags (25 December 2026, swarm 14).
NOT SEEN IN A GAME YET. Off: nothing is made and every byte is as before. On: also as before until such a thing is opened.

  ALTA_BOX_PANEL=1         F at a storage box you put up opens the window of loot_panel.py: its things as tiles beside the backpack, in place of the
                           list page "Camp Storage". A pantry, an icebox ... open the main cabinet, as before. The shipping bin has it only with
                           ALTA_SHOP_RULES=bin: the window has no button to sell, the page has. Needs ALTA_STORAGE, ALTA_TRADE, the backpack, the HUD.
  ALTA_BAGS_PANEL=1        Z at your own horse or mule opens its bags in the same window, and F gets on: READ, so it is in the game. Needs
                           ALTA_HORSES. Until now Z got on as well as F; riding, Z still gets off. OURS: without ALTA_PROMPTS, where Z is the
                           only key to get on, F opens the bags.
  ALTA_BOX_PANEL_STORE=1   with one of the two: the HUD's script (279) is told which container is open (its variable ActiveContainer, member 31).
                           READ: the inventory's button "Store All" can be used only then. A NEW FORM of one value, so a step of its own.

IN THE WINDOW. Right click on a tile takes it, right click in the backpack puts that stack in, a drag goes in either direction or from one slot of
the box to another, with Shift a part of the stack; onto another kind of thing the two change places. "Loot All" takes everything out, one after the
other; what finds no room stays, and the window stays open then. "Store All" (last switch) puts in all that is not locked and not in the hand.
Close, Escape, Tab, the X, or walking 400 units away close it. A thing keeps how worn it is with ALTA_BOX_WEAR=1 (box_wear.py).
No room in the messages: the list page opens as before; the bags, which have no page, say so and "/horse take" still works.

WHICH WINDOW, AND WHY NOT THE BOX'S OWN (READ, reader/out/DR_StorageBox.txt, DR_ShippingBin.txt, DR_Horse.txt):
- A storage box does NOT use the loot library. Its script 1570 runs the part 4153 on every player in its list Interactors ("For Each Target"),
  and that makes WBP_StandardPanel with WBP_StorageBox in it (buttons SortItems and TakeItems). The bin has 7185 under 2742, the horse Proxy20 under 118.
- 4153 reads ^PanelEnum, a variable of 1570 on ANOTHER entity, the box, and asks src.IPlaceable.WhilePlaced. So it needs, all never sent by this
  server: 1570 on the box with a component state for script 10 and one for 24, the box as a placed thing with a script that says so (ours is a
  mesh on a plain item), a "For Each" whose copy lies on another entity than the state that made it (how that link is written was never read),
  and only then 4153. A part without the script it hangs under is what must not be guessed. NOT POSSIBLE YET without one recording.
- 5344 of the loot library (loot_panel.py) names nothing but its own variables and takes ANY item container. The picture is nearly the same: a panel
  with a grid of tiles in the same place of the HUD beside the inventory. Different: the buttons say "Loot All" and "Close", the empty slots are
  hidden, and there is NO SORT BUTTON for the box (the inventory's own sorts the backpack). So 5344 is what is sent, byte for byte the
  form of the loot window; whether that one runs is not seen either: try ALTA_LOOT_PANEL first.

THE THINGS stay where they were: storage.Box.slots and horses.Animal.bags are the one place of the truth and are saved as before; the window only
shows them. Every step is done in one go: out of the box only what the backpack has taken, and a swap that fails halfway is undone.
READ: slots of the box as its recipe says; one thing moved on purpose ignores the player's lock, Store All does not; the bin takes only what has a
price; the bags take nothing lawless. OURS: a taken thing lies where the backpack has room, not always on the slot it was dropped on (as
loot_drag.py); at most MOST_TILES tiles are shown at once, because a ledger of more rows was never sent: the rest comes up when places get free.
Numbers: those of loot_panel.py (its script instance, its entities, one row of numbers for both); the two windows are never open together."""
from __future__ import annotations

import itertools
import logging
import math

from .. import switches
from . import box_wear, loot_panel
from .loot_drag import UNSEEN, _said
from .loot_panel import CLOSE, LOOT_ALL, P_BOX, LootPanel, Stack

log = logging.getLogger("ds.box_panel")

SWITCH, BAGS, STORE = "ALTA_BOX_PANEL", "ALTA_BAGS_PANEL", "ALTA_BOX_PANEL_STORE"
RANGE = 400.0                                            # READ, 279 state 4: WithinRange
REACH = 350.0                                            # placing.REACH: how near F finds the animal
LOOK = 0.2                                               # seconds between two looks at an open window
MOST_TILES = 30                                          # inventory.MOST_ITEMS: the longest ledger that was ever sent
STORE_ALL, INV_STATE = "StoreAllItems", 3                # READ: DR_InventoryPanel [14], the button of the backpack's widget
ACTIVE_CONTAINER = 31                                    # READ: script 279, v31 as Simulated; an entity, as members 4 and 5 of 5344
FULL_BOX = "the box is full: it stays with you"          # "It is full" was taken for the backpack
NO_ROOM = "Too much is around you: try it farther off"   # loot_window._why
NO_BAGS = "It wears no bags"

_now: "BoxWindow | None" = None


def boxes_on() -> bool:
    return switches.on(SWITCH)


def bags_on() -> bool:
    return switches.on(BAGS)


def store_on() -> bool:
    return switches.on(STORE)


def _refused(why: str):
    from .item_moves import Refused
    return Refused(why)


# --- what is open: the two kinds of containers --------------------------------------------------------------------------
class BoxGoods:
    """A storage box or the shipping bin. `number`: the thing F was pressed at; `target`: the one that holds the things."""

    def __init__(self, store, number: int, target: int) -> None:
        from .trade import name_of
        self.store, self.number, self.target = store, number, target
        self.box, self.name = store.box(target), name_of(store.trade.placing.up[target])

    def here(self) -> bool:
        up, things = self.store.trade.placing.up, self.store.world.things
        return (self.number in up and self.number in things and self.target in up and self.target in things
                and self.store.boxes.get(self.target) is self.box)

    def size(self) -> int:
        return self.store.size(self.target)

    def rows(self) -> dict:
        """{slot: [item, how many]}: the box's own lists."""
        return self.box.slots

    def extras(self, slot: int) -> dict:
        return self.box.extras.get(slot) or {}

    def add(self, slot: int, key: str, n: float, extras: dict | None = None) -> None:
        if slot in self.box.slots:
            self.box.slots[slot][1] += n
            return
        self.box.slots[slot] = [key, float(n)]
        self.box.extras.pop(slot, None)
        if extras:
            self.box.extras[slot] = dict(extras)

    def lower(self, slot: int, n: float) -> None:
        self.box.lower(slot, n)

    def keep(self):
        """-> a function that makes it again as it is now."""
        slots, extras = {slot: list(row) for slot, row in self.box.slots.items()}, dict(self.box.extras)

        def back() -> None:
            self.box.slots, self.box.extras = slots, extras
        return back

    def why_not(self, key: str, count: float) -> str:
        from .storage import BIN
        from .trade import name_of
        if self.box.key == BIN and not self.store.price(key):
            return f"nobody buys {name_of(key)}: it does not go into the shipping bin"
        return ""

    def went_in(self) -> None:
        from . import lawless_marks                      # ALTA_LAWLESS_ITEMS: as storage.put
        lawless_marks.put_down()


class BagGoods:
    """The bags of the owned animal: rows without slots of their own, so each keeps the slot it was given here while it is shown."""

    def __init__(self, stable) -> None:
        self.stable, self.animal, self.number, self.name = stable, stable.animal, stable.number, f"{stable.animal.name}'s bags"
        self._at: dict[int, list] = {}                   # slot -> the row

    def here(self) -> bool:
        s, a = self.stable, self.animal
        return (s.animal is a and a.alive and not a.away and not s.ridden and s.number == self.number
                and self.number in s.world.things)

    def size(self) -> int:
        return max(self.animal.bag_slots, len(self.animal.bags))      # more rows than slots: bags that were changed for smaller ones

    def rows(self) -> dict:
        rows = self.animal.bags
        self._at = {slot: row for slot, row in self._at.items() if any(row is r for r in rows)}
        for row in rows:
            if not any(row is r for r in self._at.values()):
                self._at[next(n for n in itertools.count() if n not in self._at)] = row
        return self._at

    def extras(self, slot: int) -> dict:
        row = self.rows()[slot]
        return row[2] if len(row) > 2 else {}

    def add(self, slot: int, key: str, n: float, extras: dict | None = None) -> None:
        rows = self.rows()
        if slot in rows:
            rows[slot][1] += n
            return
        row = [key, float(n), *([dict(extras)] if extras else [])]
        self.animal.bags.append(row)
        self._at[slot] = row

    def lower(self, slot: int, n: float) -> None:
        row = self.rows()[slot]
        row[1] -= n
        if row[1] <= 1e-9:
            self.animal.bags[:] = [r for r in self.animal.bags if r is not row]
            del self._at[slot]

    def keep(self):
        rows, at = [(row, list(row)) for row in self.animal.bags], dict(self._at)

        def back() -> None:
            for row, was in rows:
                row[:] = was
            self.animal.bags[:] = [row for row, _ in rows]
            self._at = at
        return back

    def why_not(self, key: str, count: float) -> str:
        from . import lawless_marks                      # ALTA_LAWLESS_ITEMS: the game's own filter of these bags
        return lawless_marks.no_bag(key, count)

    def went_in(self) -> None:
        from . import lawless_marks
        lawless_marks.clean_went()


class Slots:
    """The open container as item_moves.py sees one."""
    locked = frozenset()                                 # no locks of the player in a box (READ: SupportsSoftLocking)

    def __init__(self, tiles) -> None:
        self.goods, self._tiles = tiles.goods, tiles
        self.kind = {"slot_count": max([self.goods.size(), *(n + 1 for n in self.goods.rows())])}

    @property
    def slots(self) -> dict:
        shown = self._tiles.stacks()
        return {n: ((shown[n].entity or 0) if n in shown else 0, row[0], row[1]) for n, row in self.goods.rows().items()}


# --- the picture: loot_panel.py's window over other things --------------------------------------------------------------
class Tiles(LootPanel):
    """LootPanel with the slots of a container that has slots itself."""

    def __init__(self, of) -> None:
        super().__init__(of)
        self.goods, self._size = None, 1
        first = loot_panel._now
        if first is not None and first.world is self.world:
            self._numbers, self._out = first._numbers, first._out     # one row of numbers for both: each is used again only after all the others

    def here(self) -> bool:
        return _now is self.of and self.world.things is self._things and self.world.bag is self.bag

    def size(self) -> int:
        if self.goods is not None:                       # else it is closed, and its container leaves in a moment
            self._size = max([self.goods.size(), *(n + 1 for n in self._tiles)])
        return self._size

    def _add(self, key: str, more: int = 0) -> int | None:
        """As LootPanel's; a container that is closed says an empty ledger until it leaves, never the things of the box opened after it."""
        number = super()._add(key, more)
        if key == loot_panel.CONTAINER_KEY and number is not None:
            self.bag.live[number] = lambda: self._instances() if number == self.container else self._emptied()
        return number

    def _emptied(self) -> list:
        tiles, goods, self._tiles, self.goods = self._tiles, self.goods, {}, None
        try:
            return self._instances()
        finally:
            self._tiles, self.goods = tiles, goods

    def slots(self) -> Slots:
        return Slots(self)

    def stacks(self) -> dict:
        """{slot: Stack}: the first MOST_TILES of the container's own slots. A thing that changed its slot keeps its entity."""
        rows = self.goods.rows() if self.goods is not None else {}
        want = {slot: rows[slot] for slot in sorted(rows)[:MOST_TILES]}
        kept = {slot: stack for slot, stack in self._tiles.items() if slot in want and want[slot][0] == stack.key}
        loose = [stack for slot, stack in self._tiles.items() if slot not in kept]
        for slot, (key, count, *_) in want.items():
            if slot not in kept:                         # not one that lies alone: it may be another of its kind, better or worse (moved)
                kept[slot] = next((stack for stack in loose if stack.key == key and not _alone(key)), None) or Stack(key, count)
                loose = [stack for stack in loose if stack is not kept[slot]]
            kept[slot].count = count
        self._tiles = dict(sorted(kept.items()))
        return self._tiles

    def moved(self, slot: int, to: int) -> None:
        """What lay in the one slot of the box lies in the other now, and the other way round: each thing keeps its entity (READ: MoveSlot
        moves the row with its Entity)."""
        one, other = self._tiles.pop(slot, None), self._tiles.pop(to, None)
        self._tiles.update({n: stack for n, stack in ((to, one), (slot, other)) if stack is not None})

    def _fill(self) -> list:
        """As LootPanel's, but it stops at the first that finds no room: a big box is not tried thirty times at every look."""
        new = []
        for stack in self.stacks().values():
            if stack.entity is None:
                try:
                    stack.entity = self._add(stack.key)
                except Exception as ex:  # noqa: BLE001 - this one is not shown; Loot All gives it
                    log.info("[BOX PANEL] %s has no tile: %s: %s", stack.key, type(ex).__name__, ex)
                    continue
                if stack.entity is None:
                    break
                new.append(stack.entity)
        return new

    def show(self, goods) -> bool:
        """-> True: it opens as soon as the game has the things. False: it cannot be sent."""
        self._clear()
        self.goods, self.number, self._told = goods, goods.number, False
        self._opening += 1
        this = self._opening
        try:
            shape = loot_panel._shape()
            if (shape.get("var_members"), shape.get("branch_bits")) != loot_panel.SHAPE:
                raise ValueError(f"script {loot_panel.SCRIPT} is recorded with another shape than loot_panel.py was written for")
            self.container = self._add(loot_panel.CONTAINER_KEY, loot_panel.PART_BITS)
            fine = self.container is not None and (self._fill() or not goods.rows())
        except Exception as ex:  # noqa: BLE001 - then without a window
            log.warning("[BOX PANEL] no window: %s: %s", type(ex).__name__, ex)
            fine = False
        if not fine:
            log.info("[BOX PANEL] %s cannot be shown: no room in the messages, or nothing with a tile", goods.name)
            self._clear()
            return False
        self._soon(self._bits, lambda: self._open(this))
        return True

    def _open(self, this: int) -> None:
        if this != self._opening or self.container is None:
            return
        if not self.here() or self.panels.open is not None or not self.of.there():
            self._clear()
            return
        self._ready |= set(self._bits)
        self.page = loot_panel.Page()
        loot_panel.register()
        self.panels._show(loot_panel.NAME)
        log.info("[BOX PANEL] %s (entity %d) shows %d of %d stacks, %d slots", self.goods.name, self.number,
                 len(self._ready) - 1, len(self.goods.rows()), self.goods.size())
        self.of._watch()

    def _clear(self) -> None:
        super()._clear()
        self.goods = None

    def more(self, netid: int) -> dict:
        """HOOK loot_panel.live_state: what else the HUD's script says. ALTA_BOX_PANEL_STORE."""
        if netid != loot_panel.HUD or not store_on():
            return {}
        from .inventory import EntityRef
        return {ACTIVE_CONTAINER: EntityRef(self.container)}

    def click(self, instance: int, state: int, event: str) -> bool:
        if (state, event) == (INV_STATE, STORE_ALL) and instance == self.panels._frame[1]:
            self.of.store_all()
            return True
        return super().click(instance, state, event)


# --- the window of one join ---------------------------------------------------------------------------------------------
class BoxWindow:
    """One for each join: which container is open, and what a click and a drag do with it."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.tiles = Tiles(self)
        self._watching = False
        self.z_down = self.z_mine = False                # feed_input: the key Z, and that this press of it was for the bags

    goods = property(lambda self: self.tiles.goods)

    @staticmethod
    def _tell(text: str) -> bool:
        from .loot_window import LootWindow
        return LootWindow._tell(text)

    # -- opening and closing --
    def open(self, goods) -> bool:
        """-> True: the window comes, or is on its way already."""
        if not self.tiles.here() or self.server.panels.open is not None or self.world.health.down:
            return False
        if self.goods is not None and self.goods.number == goods.number:
            return True
        return self.tiles.show(goods)

    def there(self) -> bool:
        """The container still stands, in reach, and somebody stands there who can use it."""
        goods, player = self.goods, self.world.player
        return (goods is not None and player is not None and getattr(self.server, "giver", None) is not None and not self.world.health.down
                and goods.here() and math.dist(player.position[:2], self.world.things[goods.number].place[:2]) <= RANGE)

    def mine(self) -> bool:
        return self.tiles.page is not None and self.tiles.here() and self.tiles.open

    def _watch(self) -> None:
        if not self._watching:
            self._watching = True
            self.world.at(self.world.clock + LOOK, self._look)

    def _look(self) -> None:
        self._watching = False
        if self.tiles.page is None:
            return
        if self.mine() and self.there():
            self.tiles.tend()
            self._watch()
        else:
            self.close()

    def close(self) -> None:
        if self.tiles.page is None:
            return
        if self.mine():
            self.tiles.hide()
        self.tiles._clear()

    # -- what the player does --
    def _use(self):
        """The open container; Refused when nothing can be done with it now."""
        if not self.mine() or not self.there():
            raise _refused("it is out of reach")
        return self.goods

    @staticmethod
    def _count(there: float, mode, count) -> float:
        from .item_moves import split_count
        if mode:
            return split_count(there, mode)
        count = there if count is None else min(float(count), there)
        if not count > 0:
            raise _refused("nothing of it is to be moved")
        return count

    def _give(self, key: str, n: float, extras: dict, lent=None, to: int | None = None) -> float:
        """Into the backpack: all of it, or what tops up the stacks that are there. -> how many; Refused, and nothing changed, for none.
        `lent`: loot_panel.LootPanel.lend, `to`: the slot it was dropped on."""
        from .storage import _stack
        bag, most, giver = self.world.bag, _stack(key), self.server.giver
        fits = sum(max(0.0, most - row[2]) for row in bag.slots.values() if row[1] == key)
        why = None
        for part in dict.fromkeys((n, min(n, most), min(n, fits))):
            if part <= 0:
                continue
            try:
                with giver.using(lent):
                    before = {row[0] for row in giver.waiting}
                    box_wear.give(self.world, giver, key, part, extras)
                    new = [row[0] for row in giver.waiting if row[0] not in before]
                    if len(new) == 1 and to is not None:
                        giver.want[new[0]] = to
                return part
            except Exception as ex:  # noqa: BLE001 - no room, or a thing that cannot be sent
                why = why or ex
        raise _refused(_said(why))

    def out(self, slot: int, to: int | None = None, mode=0, count=None) -> str:
        """Out of the box into the backpack."""
        goods = self._use()
        row = goods.rows().get(slot)
        if row is None:
            raise _refused(f"slot {slot} is empty")
        key, there = row[0], row[1]
        n, other = self._count(there, mode, count), self.world.bag.slots.get(to) if to is not None else None
        if other is not None and (other[1] != key or _alone(key)):
            if n < there:
                raise _refused(f"slot {to} has something else in it")
            return self.swap(to, slot)
        came = self._give(key, n, goods.extras(slot), self.tiles.lend(slot, n >= there), to)
        goods.lower(slot, came)
        return f"{came:g} {key} out of {goods.name}"

    def into(self, slot: int, to: int | None = None, mode=0, count=None) -> str:
        """Out of the backpack into the box: into the slot it was dropped on, else where there is room."""
        from .item_moves import stack_in
        from .storage import _stack
        from .trade import take_out
        goods, bag = self._use(), self.world.bag
        entity, key, there = stack_in(bag, slot)
        n = self._count(there, mode, count)
        self._may(goods, entity, key, n)
        rows, most, steps = goods.rows(), _stack(key), []
        if to is not None and to in rows:
            if rows[to][0] != key or most == 1:
                if n < there:
                    raise _refused(f"slot {to} has something else in it")
                return self.swap(slot, to)
            if rows[to][1] >= most:
                raise _refused(f"the stack in slot {to} is full")
            steps = [(to, min(n, most - rows[to][1]))]
        elif to is not None and to < goods.size():
            steps = [(to, min(n, most))]
        else:
            left = n
            if most > 1:
                for at in sorted(rows):
                    if rows[at][0] == key and rows[at][1] < most and left > 0:
                        steps.append((at, min(left, most - rows[at][1])))
                        left -= steps[-1][1]
            for at in range(goods.size()):
                if left <= 0:
                    break
                if at not in rows:
                    steps.append((at, min(left, most)))
                    left -= steps[-1][1]
        went = sum(part for _, part in steps)
        if went <= 0:
            raise _refused(FULL_BOX)
        extras = box_wear.worn_of(self.world, entity, key)
        slots, locked, back, bare = dict(bag.slots), set(bag.locked), goods.keep(), self.tiles.bare(key)
        take_out(bag, {slot: went})
        for at, part in steps:
            goods.add(at, key, part, extras)
        if not self.tiles.put_in(entity, key, bare):     # as loot_drag.py: it would lie in there unseen
            bag.slots, bag.locked = slots, locked
            back()
            self.tiles.stacks()
            raise _refused(UNSEEN)
        goods.went_in()
        return f"{went:g} {key} into {goods.name}"

    def _may(self, goods, entity: int, key: str, n: float) -> None:
        bag = self.world.bag
        if callable(getattr(bag, "in_hands", None)) and entity in set(bag.in_hands()):
            raise _refused("it is in your hand or locked")
        why = goods.why_not(key, n)
        if why:
            raise _refused(why)

    def swap(self, slot: int, at: int) -> str:
        """The stack in this slot of the backpack and the one in that slot of the box change places. All of it or nothing."""
        from .item_moves import stack_in
        from .storage import _stack
        from .trade import take_out
        goods, bag = self._use(), self.world.bag
        entity, key, there = stack_in(bag, slot)
        if slot in bag.locked:
            raise _refused("the slot is locked")         # OURS, as loot_drag.py: the lock would be gone with the stack
        self._may(goods, entity, key, there)
        if there > _stack(key):
            raise _refused(FULL_BOX)
        other, many = goods.rows()[at][:2]
        extras, worn = dict(goods.extras(at)), box_wear.worn_of(self.world, entity, key)
        slots, locked, back = dict(bag.slots), set(bag.locked), goods.keep()
        lent, bare = self.tiles.lend(at), self.tiles.bare(key)
        try:
            take_out(bag, {slot: there})
            goods.lower(at, many)
            goods.add(at, key, there, worn)
            with self.server.giver.using(lent):
                box_wear.give(self.world, self.server.giver, other, many, extras)
        except Exception as ex:  # noqa: BLE001 - nothing has changed
            bag.slots, bag.locked = slots, locked
            back()
            raise _refused(_said(ex)) from None
        self.tiles.put_in(entity, key, bare)
        goods.went_in()
        return f"{there:g} {key} into {goods.name}, {many:g} {other} out of it"

    def within(self, slot: int, to: int | None, mode=0, count=None) -> str:
        """From one slot of the box to another (READ: MoveSlot)."""
        from .storage import _stack
        goods = self._use()
        rows = goods.rows()
        if slot not in rows:
            raise _refused(f"slot {slot} is empty")
        if to is None or to == slot:
            raise _refused("it lies in that box already")
        key, there = rows[slot][:2]
        n, extras = self._count(there, mode, count), dict(goods.extras(slot))
        if to in rows and (rows[to][0] != key or _stack(key) == 1):
            if n < there:
                raise _refused(f"slot {to} has something else in it")
            other, many = rows[to][:2]
            worn = dict(goods.extras(to))
            self.tiles.stacks()
            goods.lower(slot, there), goods.lower(to, many)
            goods.add(to, key, there, extras), goods.add(slot, other, many, worn)
            self.tiles.moved(slot, to)
            return f"{key} and {other} in {goods.name} changed places"
        if to in rows:
            n = min(n, _stack(key) - rows[to][1])
            if n <= 0:
                raise _refused(f"the stack in slot {to} is full")
        self.tiles.stacks()
        whole = to not in rows and n >= there
        goods.lower(slot, n)
        goods.add(to, key, n, extras)
        if whole:
            self.tiles.moved(slot, to)
        return f"{n:g} {key} to slot {to} of {goods.name}"

    def take_all(self) -> None:
        """"Loot All": every stack at once, as loot.py hands a chest over (READ: ReceiveContainer). What finds no room stays."""
        from .loot_window import _why
        if not self.mine() or not self.there():
            return
        goods, why = self.goods, None
        self.tiles.unsay()                               # "use Loot All": he does
        for slot in sorted(goods.rows()):
            try:
                self.out(slot)
            except Exception as ex:  # noqa: BLE001 - it stays in the box
                log.info("[BOX PANEL] slot %d stays in %s: %s", slot, goods.name, ex)
                why = why or ex
        self.server.panels._changed()
        if goods.rows():
            text = str(why or "the backpack has no room")
            self._tell(text if text.startswith("Too much") else _why(text))
        else:
            self.close()                                 # READ, 5344 [15]: empty is finished

    def store_all(self) -> None:
        """"Store All" of the inventory (READ: ReceiveContainer without the soft-locked ones)."""
        from . import item_lock, loot_drag, sound
        if not self.mine() or not self.there():
            return
        went = False
        for slot in list(item_lock.free(self.world.bag)):
            try:
                self.into(slot)
                went = True
            except ValueError as ex:                     # full, or nothing for this box: it stays in the backpack
                log.info("[BOX PANEL] slot %d stays in the backpack: %s", slot, ex)
        if went:
            self.server.panels._changed()
            if loot_drag.DEPOSIT_ALL in sound.MORE:      # ALTA_LOOT_DRAG_SOUND
                sound.play(self.world, loot_drag.DEPOSIT_ALL)
        else:
            self._tell("Nothing of yours goes in")

    # -- the game's requests: around item_moves.ItemMoves --
    def container(self, go, entity: int):
        if entity is not None and self.tiles.page is not None and entity == self.tiles.container:
            self._use()
            return self.tiles.slots()
        return go(entity)

    def move(self, go, bag, slot: int, dest, to, mode=0, count=None):
        out, into = isinstance(bag, Slots), isinstance(dest, Slots)
        if not out and not into:
            return go(bag, slot, dest, to, mode, count)
        if out and into:
            return self.within(slot, to, mode, count)
        if (dest if out else bag) is not self.world.bag:
            raise _refused("only the backpack and the open box go together")
        return (self.out if out else self.into)(slot, to, mode, count)

    def click(self, use, bag, slot: int):
        if isinstance(bag, Slots):
            return self.out(slot)                        # READ: Take, priority 30
        if bag is self.world.bag and self.mine() and self.there():
            return self.into(slot)                       # READ: Deposit, priority 20, before equip and use
        return use(bag, slot)

    def stays(self, go, bag, slot: int, *more):
        if isinstance(bag, Slots):
            raise _refused("that lies in the box: take it first")
        return go(bag, slot, *more)


def _alone(key: str) -> bool:
    from .storage import _stack
    return _stack(key) == 1


# --- the hooks ----------------------------------------------------------------------------------------------------------
def at_thing(trade, number: int) -> bool:
    """HOOK shop_pages.at_thing, F at something the player put up. -> True: its window comes, the page is not needed. Never raises."""
    part = _now
    if part is None or not boxes_on() or getattr(part.server, "trade", None) is not trade:
        return False
    try:
        from . import storage, trading
        store, key = storage.of(trade), trade.placing.up.get(number)
        if store is None or not storage.wanted() or key not in (*storage.BOXES, *storage.REMOTE):
            return False
        target = store.target(number)
        if trade.placing.up[target] == storage.BIN and not trading.waits_for_morning():
            return False                                 # its page has the row that sells
        return part.open(BoxGoods(store, number, target))
    except Exception as ex:  # noqa: BLE001 - the page is still there
        log.warning("[BOX PANEL] no window: %s: %s", type(ex).__name__, ex)
        return False


def feed_input(server, buttons, blocked: bool):
    """HOOK ds/server.py, every input command, before mounts.py -> the buttons for the others. Only with ALTA_PROMPTS, where F at the animal
    is already the key to get on (prompts.py hands it on as Z): the key Z itself opens the bags, as in the game. Never raises."""
    part = _now
    if part is None or part.server is not server or not bags_on():
        return buttons
    from . import prompts
    try:
        aim = prompts.aim(server)
        down = aim is not None and prompts.Z in buttons and not aim.down         # aim.down: it is F, handed on as Z
        was, part.z_down = part.z_down, down
        if down and not was:
            number = getattr(getattr(server, "stable", None), "number", None)
            part.z_mine = bool(not blocked and number is not None and part.world.aimed == number and at_animal(server.trade))
        part.z_mine = part.z_mine and down
        return [b for b in buttons if b != prompts.Z] if part.z_mine else buttons
    except Exception as ex:  # noqa: BLE001 - it stands in the middle of the reading of the input
        log.warning("[BOX PANEL] the key was not read: %s: %s", type(ex).__name__, ex)
        return buttons


def at_animal(trade, pressed=()) -> bool:
    """The own animal in front of the player. HOOK trade.Trade._keys (`pressed`: F, when it was for nothing else; not with ALTA_PROMPTS, where
    F is for getting on) and feed_input. Never raises."""
    part = _now
    if part is None or not bags_on() or getattr(part.server, "trade", None) is not trade:
        return False
    try:
        from . import prompts
        if pressed and prompts.aim(part.server) is not None:
            return False
        stable = getattr(part.server, "stable", None)
        animal, number = getattr(stable, "animal", None), getattr(stable, "number", None)
        if (animal is None or number is None or stable.ridden or not animal.alive or prompts.skips(part.world, number)
                or trade.in_front({number: animal}, REACH) != number):
            return False
        if stable.gear_on and "back" not in animal.gear:
            return part._tell(NO_BAGS)
        return part.open(BagGoods(stable)) or part.server.panels.open is None and part._tell(NO_ROOM)
    except Exception as ex:  # noqa: BLE001 - /horse take is still there
        log.warning("[BOX PANEL] no bags: %s: %s", type(ex).__name__, ex)
        return False


def joined(server) -> BoxWindow | None:
    """For ds/server.py, by name, at every join, after loot_window and loot_drag. Without the switches nothing is made or hung on."""
    global _now
    _now = loot_panel._other = None
    items = getattr(server, "item_moves", None)
    if not (boxes_on() or bags_on()):
        return None
    bag = getattr(server.world, "bag", None)
    if (bag is None or bag.mode != 2 or items is None or getattr(server, "giver", None) is None or getattr(server, "panels", None) is None
            or getattr(server, "trade", None) is None):
        log.warning("[BOX PANEL] off: it needs the backpack in Simulated mode, give.py, the HUD and ALTA_TRADE")
        return None
    from . import hooks
    made = _now = BoxWindow(server)
    loot_panel._other = made.tiles
    # Outside those of loot_drag.py (10, 5): only one of the two windows is ever open, and what does not name this one's goes on.
    hooks.on(items, "_container").add(made.container, order=8, name="own box: the open box", kind="around", replace=True)
    hooks.on(items, "move").add(made.move, order=8, name="own box: in and out", kind="around", replace=True)
    hooks.on(items, "use").add(made.click, order=4, name="own box: take and put", kind="around", replace=True)
    hooks.on(items, "drop").add(made.stays, order=4, name="own box: not out of the box", kind="around", replace=True)
    hooks.on(items, "lock").add(made.stays, order=4, name="own box: no lock in the box", kind="around", replace=True)
    log.info("[BOX PANEL] the game's window for boxes: %s, for the horse's bags: %s", boxes_on(), bags_on())
    return made
