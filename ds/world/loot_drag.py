"""Things between the backpack and an open chest or sack, in both directions. OFF BY DEFAULT (swarm 12).

  ALTA_LOOT_DRAG=1        needs the loot window (ALTA_LOOT_WINDOW, loot_window.py). Two things:
      1. IN THE LIST WINDOW (the form that was seen): a row "Put something in >" under what the box holds. It leads to a list
         of what the backpack has: a right click puts that kind into the box, "Put everything in" all of it. What is locked
         (item_lock.py) or in the hand stays. "< Back to what is in it" goes back, and so does F on that page (it takes
         nothing there); on the first page F or "Loot & Close" takes all as before, also what was put in.
         THE ROW NEVER TAKES THE PLACE OF A THING: the first rows are those the window shows without the switch. Where "More >"
         stands anyway, the row is the last one behind it. Where the things and "Loot & Close" fill the window exactly, the
         row is LEFT OUT and the heading says so (LEFT_OUT, or the window's own "Too much is around you" below three rows).
         How many rows the window has moves from second to second (shop_window.Window._room: what the things of the world
         leave of a message). MEASURED with every switch of the start file: 0 to 3 rows, and sometimes no window at all
         (then F gives everything at once, as without this switch, and nothing can be put in).
         WITH ROOM FOR ONE ROW the page "Into:" shows one kind of the backpack and neither "More >" nor "< Back" (the
         window cuts those first): F goes back. When nothing is left to put in, its one row is "< Back to what is in it".
      2. THE GAME'S OWN REQUESTS for a box that is open: a drag from the box onto the backpack, from the backpack onto the
         box, onto a stack, onto a slot with something else in it (they change places), with Shift a part of it; and a right
         click on a thing in the box (it is taken). They are answered with the rules of item_moves.move.
         Only the game's own window with tiles can send them (ALTA_LOOT_PANEL=1, loot_panel.py, which hangs these answers on
         without ALTA_LOOT_DRAG too); the list window has rows.
  ALTA_LOOT_DRAG_SOUND=1  "Put everything in" plays the game's sound of Store All (needs ALTA_SOUNDS=1).
Without ALTA_LOOT_DRAG nothing is hung on anything, the loot window has no new row, and every byte is as before.

WHAT THE GAME DOES (READ, emulator_out/swarm4/game-side/reader/out/):
- DR_Lib_Loot, Proxy2 (5344): the LOOT panel beside the inventory. It makes the box the HUD's ActiveContainer and draws the box's
  own container (script 24) as a grid of tiles, empty slots hidden.
- DR_Component_ItemContainer (24): a tile that something is dropped on sends RequestMove {Instigator, SourceContainer,
  DestinationContainer, SourceSlot, DestinationSlot, SplitMode} from the container that is dropped ON (exit 5; exit 7 for a
  list, without a slot). The server's MoveSlot allows a swap for exit 5. A right click sends RequestPrimaryAction (exit 0).
- DR_Component_PlayerCommands: a right click in the box is Take (priority 30), on a backpack tile while a box is open it is
  Deposit (priority 20, before equip and use), both with IncludeSoftLocked true: one thing moved on purpose ignores the lock.
- DR_LootContainer, DR_Component_Lootable (a body), DR_DropStorage (a sack) all make their container with ITF_IItemReceiver:
  things can be put INTO them. DR_InventoryPanel: "Store All" (StoreAllItems) then puts in all that is not soft-locked,
  with the sound AAE_UI_Button_DepositAll. Whether a chest's default permission lets everybody add was not read: INFERRED yes.
- "Loot All": Self.ReceiveContainer(the box), sound AAE_UI_Button_LootAll; what finds no room stays (InventoryFull).

OURS: the box of loot.py holds {item: how many} and no slots, so the slots a request names are counted here: the kinds in
their order, each cut into full stacks (BoxSlots). A thing that comes out of the box lies where the backpack has room (onto its
stacks first, as give.py does), what is left of it in the slot it was dropped on when that is free. A box takes SLOTS stacks, counted for every kind:
what tops up a stack that is there goes in, then so many new stacks as there are free places, and the rest stays in the
backpack (room_for). Only the loot itself can lie beyond that; a drag request sees the first SLOTS stacks, the list all.
What the player put in himself is not counted as loot when it comes out again (until the server is started anew: the save
keeps what the box holds, not who put it there). A chest of the world is no storage: when it is renewed or goes, what was put
in goes with it. The stove of a camp takes nothing (a machine with its own window in the game).
LIMITS, as before this file: F at an EMPTY chest opens no window and the chest goes, so nothing can be put into an empty one;
and a box whose last thing is taken out goes too (nothing is in it then).
A tool or a weapon keeps how worn it is (ALTA_DURABILITY) only as the one of its kind in the box: a second one is refused.
A gun keeps its mods (ALTA_WEAPON_MODS): they are written down beside the kind (FITTED) and are on the gun again when it comes out. FOUND
28 December (RUN by the recheck of swarm 17): they hung on the number of the thing alone, so a gun that lay in a chest over a closing came
out bare.
THE MODS AS THINGS OF THE GAME (ALTA_WEAPON_MODS_SHOW, which the owner's start files have on as "tooltip"): weapon_mods.py makes a thing for
each mod slot of a gun and for each mod in it, and their scripts from the gun in the backpack. FOUND 28 December (RUN by the second check
of swarm 17, with all the owner's start files): with the gun in a chest each slot thing raised KeyError in every world message, and went
on doing so after the gun was out again; and the gun that came out, a thing with a new number, had none, so its tooltip showed no mod
until the next join. So: when a gun has gone into a box, its slot things and mod things leave the game and their room is given back;
when a gun comes out with its mods, they are made anew for it, in the way weapon_mods.py makes them at a join for the mods of a saved
game ("tooltip" only, as there). Both are forms this server sends already with that switch: a thing that leaves, and the things of a
join. NOT SEEN in the real game. Since the last repair of swarm 17 both are weapon_mods.py's own work (WeaponMods.left and show_again),
for every way a gun leaves the backpack and not only for a chest; this file asks for them at once after its own moves (Drag._left,
Drag._show_mods), where that file would look only a moment later.
THE NUMBERS OF THOSE THINGS: a gun that comes out with its mods takes one of give.py's 1000 numbers of a join for each mod and each
slot (a Rare gun with one mod: 4), also when the window stayed open. They are given back only where no message ever carried them: a
thing that could not be made, or one that left before its first message. NOT given back once a message carried them, and why not, is
written at the top of weapon_mods.py (NUMBERS). So at most 250 such in-and-outs fit in a join, fewer with all else that is given: every
new thing of the backpack takes a number too. With none left the mods still work and are not shown (WeaponMods.show_again logs it), and
give.py gives nothing new until the next join, as it says ("join again").
A drop out of the box onto a LOCKED stack of the backpack is refused: the lock would be lost with the swap.
What is refused is said in words without a slot's number or a box's name: a text keeps one of the red line's 49 numbers.

BITS (MEASURED, emulator_out/swarm12/w6/repair/bits.py and rest.py): at rest the two switches cost nothing. The row is one row of
the list window more: its data once, and 22 bytes in every message while the window is open (its name is announced);
shop_window.py books 1,364 bits for a row. The heading LEFT_OUT is one announced text, 376 bits (counted) while it shows.
The page "Into:" is rows of the same window, never more than the messages have room for (Window._room). The sound uses the
helpers of sound.py (item_lock.py says what those cost); its name is 232 bits in every message while a helper names it.
The number of the sound: 21302 (ANNOUNCING_NUMBERS.md), used only when the game's dictionary has none for it."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.loot_drag")

SWITCH, SOUND = "ALTA_LOOT_DRAG", "ALTA_LOOT_DRAG_SOUND"
SLOTS = 30                                               # OURS: as a small backpack. The game's boxes say their own SlotCount
PUT_IN, PUT_ALL, BACK = "Put something in >", "Put everything in", "< Back to what is in it"
TAKE_HINT, PUT_HINT = "Right click: take it. F: take all", "Right click: put it in. F: back"
LEFT_OUT = "No row to put in: take one thing out first"    # the heading when the row found no place (44 letters at most)
FULL = "the box is full: it stays with you"              # "It is full" was taken for the backpack. OURS: the game's own chests have no
#                                                          such limit (READ: DR_LootContainer and DR_DropStorage name no SlotCount); a
#                                                          ledger of more rows was never sent
UNSEEN = "too much is around you to put a part of it in"  # its tile would need an entity more, and the messages have no room for one
FITTED = "fitted"                                        # OURS: box.extras[kind][FITTED] = [[what it is, its mods, where it lies], ...], a row for
#                                                          each gun with mods that was put in. "mods" is taken: the table's word for random ones
DEPOSIT_ALL = "AAE_UI_Button_DepositAll"                 # READ: DR_InventoryPanel, StoreAllItems
SOUND_NUMBER = 21302


def _said(ex) -> str:
    """Why the backpack did not take it. Too little room in the messages is no fault of the backpack (bug 34: he was told that it was)."""
    if "messages" not in str(ex):
        return str(ex)
    log.info("[LOOT DRAG] %s", ex)
    from .loot_window import _why
    return _why(ex)


def enabled() -> bool:
    return switches.on(SWITCH)


def _shown():
    """The keeper of the weapon mods while it sends them to the game as things (ALTA_WEAPON_MODS_SHOW); else None."""
    from . import weapon_mods
    keeper = weapon_mods._active
    return keeper if keeper is not None and keeper.here() else None


def _then_mods(move):
    """Around Drag.out, Drag.into and Drag.put: after the move, done or refused, the mod slots of a gun that is carried no more leave the
    game (Drag._left). Afterwards and not in the middle: a swap whose second half fails puts the first thing back."""
    import functools

    @functools.wraps(move)
    def run(self, *args, **kwargs):
        try:
            return move(self, *args, **kwargs)
        finally:
            self._left()
    return run


def _mods_of(entity: int) -> list:
    """The weapon mods in this thing; [] without ALTA_WEAPON_MODS."""
    from . import weapon_mods
    keeper = weapon_mods._active
    return list(keeper.on.get(entity) or ()) if keeper is not None else []


def _like(rec) -> list:
    """What tells two things of a kind apart for good: quality and material (gear.py). Not the wear, which is counted anew."""
    rec = rec if isinstance(rec, dict) else {}
    return [int(rec.get("q") or 0), list(rec.get("m") or ())]


def _most(key: str) -> float:
    """How many go in one slot; money and what the item list does not know lie in one."""
    from .item_moves import most
    try:
        return float(most(key))
    except KeyError:
        return float("inf")


def stacks(box) -> int:
    """How many stacks the box holds, all of them."""
    return sum(1 if math.isinf(_most(key)) else math.ceil(float(count) / _most(key))
               for key, count in (box.holds or {}).items() if float(count) > 0)


def room_for(box, key: str) -> float:
    """How many more of this kind the box takes: what tops up its last stack, and SLOTS minus the stacks that are there."""
    high, have, free = _most(key), float((box.holds or {}).get(key, 0)), max(0, SLOTS - stacks(box))
    if math.isinf(high):
        return high if have > 0 or free else 0.0
    return (-have) % high + free * high


class BoxSlots:
    """A loot box as item_moves.py sees a container: `slots`, `locked`, `kind`. Counted anew at every look."""
    kind = {"slot_count": SLOTS}

    def __init__(self, box) -> None:
        self.box, self.locked = box, frozenset()         # a box has no locks of the player (READ: SupportsSoftLocking)

    @property
    def slots(self) -> dict:
        out: dict = {}
        for key, count in (self.box.holds or {}).items():
            high, left = _most(key), float(count)
            while left > 0 and len(out) < SLOTS:
                out[len(out)] = (0, key, min(left, high))
                left -= out[len(out) - 1][2]
        return out


def found(box, key: str, came: float) -> float:
    """HOOK loot_window.LootWindow.take: how many of what came out the player had NOT put in himself. Counts them off."""
    own = getattr(box, "put_in", None)
    if not own or key not in own:
        return came
    back = min(came, own[key])
    own[key] -= back
    if own[key] <= 0:
        del own[key]
    return came - back


class Drag:
    """One for each join: the answers for the box whose window is open (`of`, loot_window.LootWindow)."""

    def __init__(self, server, of, loud: bool) -> None:
        self.server, self.world, self.items, self.of, self.loud = server, server.world, server.item_moves, of, loud

    # -- which box --
    def takes(self, box) -> bool:
        """Things can be put into this one."""
        from . import build_tools                        # ALTA_BUILD_TOOLS=mark: a sack of leftovers is sealed after 10 s
        return box is not None and box.holds is not None and not getattr(box, "station", None) and not build_tools.sealed(self.world, box)

    def open_box(self):
        """(its number, the box) while its window is open and in reach; else (None, None)."""
        of = self.of
        if of.page is None or of.box is None or not of.mine() or not of.there():
            return None, None
        return of.number, of.box

    def container(self, go, entity: int):
        """Around ItemMoves._container: the open box is a container of this player for as long as it is open."""
        number, box = self.open_box()
        if box is not None and entity == number and entity != self.world.bag.backpack_id:
            return self._slots(box)
        if self.of.panel is not None and entity is not None and entity == self.of.panel.container:
            if box is None:
                raise self._refused("it is out of reach")
            return self._slots(box)
        return go(entity)

    def _slots(self, box):
        """The box as a container: with the slots of its tiles while the game's own window shows it (loot_panel.py)."""
        panel = self.of.panel
        return panel.slots() if panel is not None and panel.box is box else BoxSlots(box)

    @staticmethod
    def _refused(why: str):
        from .item_moves import Refused
        return Refused(why)

    def _mine(self, box) -> None:
        from .item_moves import Refused
        if self.open_box()[1] is not box:
            raise Refused("it is out of reach")

    # -- the game's requests --
    def move(self, go, bag, slot: int, dest, to, mode=0, count=None):
        """Around ItemMoves.move: a drag that begins or ends in the box."""
        out, into = isinstance(bag, BoxSlots), isinstance(dest, BoxSlots)
        if not out and not into:
            return go(bag, slot, dest, to, mode, count)
        from .item_moves import Refused
        if out and into:
            raise Refused("it lies in that box already")     # OURS: a box has no places of its own to order
        if (dest if out else bag) is not self.world.bag:
            raise Refused("only the backpack and the open box go together")
        return self.out(bag.box, slot, to, mode, count) if out else self.into(dest.box, slot, to, mode, count)

    def click(self, use, bag, slot: int):
        """Around ItemMoves.use: a right click on a thing in the box takes it (READ: Take, priority 30)."""
        if isinstance(bag, BoxSlots):
            return self.out(bag.box, slot, None)
        if self.of.panel is not None and bag is self.world.bag and self.takes(box := self.open_box()[1]):
            return self.into(box, slot, None)            # READ: Deposit, priority 20, before equip and use
        return use(bag, slot)

    def stays(self, go, bag, slot: int, *more):
        """Around ItemMoves.drop and ItemMoves.lock: neither is for a thing that lies in the box. (OURS for the drop: the game
        would lay it on the ground; here it is taken first and dropped from the backpack.)"""
        if isinstance(bag, BoxSlots):
            from .item_moves import Refused
            raise Refused("that lies in the box: take it first")
        return go(bag, slot, *more)

    def _count(self, there: float, mode, count) -> float:
        from .item_moves import Refused, split_count
        if mode:
            return split_count(there, mode)
        count = there if count is None else min(float(count), there)
        if not count > 0:
            raise Refused("nothing of it is to be moved")
        return count

    @_then_mods
    def out(self, box, slot: int, to, mode=0, count=None) -> str:
        """Out of the box into the backpack. `to`: the slot it was dropped on, None: where there is room."""
        from .item_moves import Refused, stack_in
        self._mine(box)
        bag = self.world.bag
        _, key, there = stack_in(self._slots(box), slot)
        n = self._count(there, mode, count)
        panel = self._panel(box)
        lent = panel.lend(slot, n >= there) if panel is not None else None      # the tile's own entity goes along: no room is needed for it
        other = bag.slots.get(to) if to is not None else None
        bare = panel.bare(other[1]) if panel is not None and other is not None else 0
        if panel is not None:
            panel.taking(slot)
        swap = other is not None and not (other[1] == key and _most(key) != 1)
        undo = None
        if swap:                                         # READ: MoveSlot with AllowSwap, whole stacks only
            if n < there:
                raise Refused("something else lies there")
            if to in bag.locked:                         # OURS: the lock would be gone with the stack
                raise Refused("the slot is locked")      # red_texts.py: "That is locked or in your hand"
            undo, went = self._put(box, bag, to)         # its place is free now, so the other one finds room
            if went < other[2]:                          # the box had room for a part of it only
                undo()
                raise Refused(FULL)
        try:
            self._give(box, key, n, lent, to)
        except Exception as ex:  # noqa: BLE001 - no room in the backpack or in the messages: nothing has changed
            if undo is not None:
                undo()
            raise Refused(_said(ex)) from None
        if swap and panel is not None:
            panel.put_in(other[0], other[1], bare)
        return f"{n:g} {key} out of {box.name}" + (f", {other[1]} into it" if swap else "")

    @_then_mods
    def into(self, box, slot: int, to, mode=0, count=None) -> str:
        """Out of the backpack into the box. `to`: the slot of the box it was dropped on."""
        from .item_moves import Refused, stack_in
        self._mine(box)
        bag = self.world.bag
        _, key, there = stack_in(bag, slot)
        want = self._count(there, mode, count)
        other = self._slots(box).slots.get(to) if to is not None else None
        swap = other is not None and other[1] != key
        if swap and want < there:
            raise Refused("something else lies there")
        panel = self._panel(box)
        entity, bare = bag.slots[slot][0], panel.bare(key) if panel is not None else 0
        undo, n = self._put(box, bag, slot, want)        # as much of it as the box has room for
        if swap:
            if n < want:                                 # whole stacks only change places
                undo()
                raise Refused(FULL)
            lent = panel.lend(to) if panel is not None else None
            if panel is not None:
                panel.taking(to)
            try:
                self._give(box, other[1], other[2], lent, slot)
            except Exception as ex:  # noqa: BLE001
                undo()
                raise Refused(_said(ex)) from None
        if panel is not None and not panel.put_in(entity, key, bare) and not swap:
            undo()                                       # FOUND 26 Dec: it lay in the box without a tile, "they just disappear"
            panel.stacks()
            raise Refused(UNSEEN)
        return f"{n:g} {key} into {box.name}" + (f", {other[1]} out of it" if swap else "")

    # -- the two steps everything is made of --
    def _panel(self, box):
        """The game's own window, when it shows this box."""
        panel = self.of.panel
        return panel if panel is not None and panel.box is box else None

    def _give(self, box, key: str, n: float, lent=None, to: int | None = None) -> None:
        """So many of this out of the box into the backpack (money: the purse). Raises and changes nothing when it has no room.
        Each part leaves the box in the moment the backpack has it, as in loot_window.take. `lent`: loot_panel.LootPanel.lend; `to`: the slot
        of the backpack it was dropped on (READ: MoveSlot lays it there)."""
        import contextlib
        from . import events, gear, loot, purse
        giver = self.of.loot.giver
        if giver is None:
            raise ValueError("nobody is there to take it")
        if purse.take_in(getattr(giver, "panels", None), key, n) is None:
            with giver.using(lent) if lent is not None else contextlib.nullcontext():
                before = {row[0] for row in getattr(giver, "waiting", ())}
                if lent is not None:
                    gear.next_is(box, key, lent.of(key))
                loot.give_with(self.world, giver, key, n, box.extras.get(key))
                new = [row[0] for row in getattr(giver, "waiting", ()) if row[0] not in before]
                if len(new) == 1 and to is not None and hasattr(giver, "want"):
                    giver.want[new[0]] = to
        left = float(box.holds[key]) - n
        if left > 0:
            box.holds[key] = left
        else:
            del box.holds[key]
        new = found(box, key, n)
        if new > 0 and (box.tables or getattr(box, "found", False)):
            events.tell("loot", item=key, count=new, source="chest" if box.tables else "body")
        changed = getattr(self.server.panels, "_changed", None)
        if changed is not None:
            changed()

    def _put(self, box, bag, slot: int, n: float | None = None):
        """So many of the stack in this slot of the backpack into the box (None: all of it), or as many of them as the box
        has room for. -> (undo(), how many went in); undo is for a swap whose other half fails. Raises Refused and changes
        nothing."""
        from .item_moves import Refused, stack_in
        from .trade import take_out
        entity, key, there = stack_in(bag, slot)
        if not self.takes(box):
            raise Refused("it takes nothing")
        held = set(bag.in_hands()) if callable(getattr(bag, "in_hands", None)) else set()
        if entity in held:
            raise Refused("it is in your hand or locked")    # red_texts.py: "That is locked or in your hand"
        n = min(there if n is None else min(float(n), there), room_for(box, key))
        if not n > 0:
            raise Refused(FULL)
        worn = self._worn(entity, key) if _most(key) == 1 else None      # a tool or a weapon: as worn as it was
        if worn is not None and key in box.holds:        # the box knows one wear for a kind: the second one's would be lost
            raise Refused("it holds one of these already")
        own = getattr(box, "put_in", None)
        before = (dict(bag.slots), set(bag.locked), dict(box.holds), dict(box.extras), dict(own or {}))
        if key not in box.holds:
            box.extras.pop(key, None)                    # the box's own is out of it: this one is not as good or as worn as that was
        if worn is not None:
            box.extras[key] = {**box.extras.get(key, {}), "worn": worn}
        from . import gear                               # quality, lining and wear stay with the thing (swarm 13)
        rec = gear.record(entity, key) if _most(key) == 1 and n >= there else {}
        mods = _mods_of(entity) if _most(key) == 1 and n >= there else []
        if mods:                                         # before gear's list, which then has a row for this one too
            more, panel = box.extras.get(key) or {}, self._panel(box)
            where = [entity, panel.container] if panel is not None else None     # the tile of this opening shows this very thing
            box.extras[key] = {**more, FITTED: [*more.get(FITTED, ()), [_like(rec), mods, where]]}
        if rec or gear.now() is not None and _most(key) == 1 and box.extras.get(key):       # {}: a plain one beside a better one of the box comes out plain
            more = box.extras.get(key) or {}
            box.extras[key] = {**more, gear.PART: [*more.get(gear.PART, ()), rec]}
        take_out(bag, {slot: n})
        box.holds[key] = float(box.holds.get(key, 0)) + n
        box.put_in = {**(own or {}), key: float((own or {}).get(key, 0)) + n}
        from . import lawless_marks                      # ALTA_LAWLESS_ITEMS: what was lawless is it again when it comes back
        lawless_marks.put_down()
        log.info("[LOOT DRAG] %g %s from slot %d into %s", n, key, slot, box.name)

        def undo() -> None:
            bag.slots, bag.locked = before[0], before[1]
            box.holds.clear(), box.holds.update(before[2])
            box.extras.clear(), box.extras.update(before[3])
            box.put_in = before[4]
        return undo, n

    def fitted(self, _world, entities, key: str, extras) -> None:
        """HOOK loot.apply_extras, after gear.py: the guns that come out of a box have the mods that were written down for them (_put), and
        each row is used once. Never raises. Which gun gets which row: the thing itself while its tile still shows it; else one of the same
        quality and material; and when more rows are left than guns in the box, the next gun, so that no mod is lost (OURS, all three)."""
        kept = extras.get(FITTED) if isinstance(extras, dict) else None
        if not isinstance(kept, list) or not kept:
            return
        try:
            from . import gear, weapon_mods
            keeper = weapon_mods._active
            if keeper is None:                           # the mods are off in this join: they stay written down
                return
            box = next((b for b in self.of.loot.boxes.values() if b.extras.get(key) is extras), None)
            panel = self._panel(box) if box is not None else None
            left = float((box.holds or {}).get(key, 0)) if box is not None else 0.0      # with those that come now

            def lies(row) -> bool:
                """Its thing is in the open box still, as the entity it was, with these mods on it."""
                where = row[2] if len(row) > 2 else None
                return (isinstance(where, list) and len(where) == 2 and panel is not None and panel.container == where[1]
                        and keeper.on.get(where[0]) == row[1])
            for entity in entities:
                left -= 1
                rows = [r for r in kept if isinstance(r, list) and len(r) >= 2 and isinstance(r[1], list)]
                row = next((r for r in rows if lies(r) and r[2][0] == entity), None)
                if row is None:
                    free, mine = [r for r in rows if not lies(r)], _like(gear.record(entity, key))
                    row = next((r for r in free if r[0] == mine), None)
                    if row is None and len(rows) > left:
                        row = (free or rows)[0]
                if row is None:
                    continue
                old = row[2][0] if len(row) > 2 and isinstance(row[2], list) and row[2] and not lies(row) else None
                kept.remove(row)
                good = [m for m in row[1] if m in weapon_mods.mods()]
                if good and keeper.on.get(entity) != good:
                    keeper.on[entity] = good
                    keeper._refit(entity)
                    log.info("[LOOT DRAG] %s (entity %d) has its mods again: %s", key, entity, ", ".join(good))
                if old is not None and old != entity and keeper.on.get(old) == row[1] and keeper.key_of(old) is None:
                    keeper.on.pop(old, None)             # the thing it went in as is no more: this one has taken its place
                    keeper._cache.clear()
                if good:
                    self._show_mods(keeper, entity, key)
            if not [r for r in kept if isinstance(r, list)]:
                extras.pop(FITTED, None)
        except Exception:  # noqa: BLE001 - the gun itself has come; its mods stay written down
            log.exception("[LOOT DRAG] the mods of %s could not be put back", key)

    # -- the mods as things of the game (ALTA_WEAPON_MODS_SHOW; see the top) --
    def _left(self) -> None:
        """After every move in or out, done or refused: the slot things and mod things of a gun that the player carries no more leave
        the game now, and what they took of the room is free again (weapon_mods.WeaponMods.left, which looks by itself only every
        0.1 s: the room is wanted for the very next move). Never raises."""
        try:
            keeper = _shown()
            if keeper is not None:
                keeper.left()
        except Exception:  # noqa: BLE001 - the move itself is done
            log.exception("[LOOT DRAG] the mod slots of a gun that left could not be taken out of the game")

    def _show_mods(self, keeper, gun: int, key: str) -> None:
        """This gun came out of a box with its mods and has no things for them: they are made as at a join for the mods of a saved game,
        for this gun alone (weapon_mods.WeaponMods.show_again: first the mods, then the slots that name them; "tooltip" only; a number
        that was taken and not used is given back there). Never raises: the mods work without their pictures."""
        try:
            if keeper.show_again(gun, key):
                log.info("[LOOT DRAG] the mods of %s (entity %d) are things of the game again", key, gun)
        except Exception:  # noqa: BLE001
            log.exception("[LOOT DRAG] the mods of %s are not shown", key)

    def _worn(self, entity: int, key: str) -> float | None:
        try:
            from . import loot
            wear = loot.wear_keeper(self.world)
            row = wear.state.get(entity) if wear is not None else None
            most = wear.most(key) if row is not None else 0
            return min(1.0, max(0.0, float(row["now"]) / most)) if most else None
        except Exception as ex:  # noqa: BLE001 - then it comes back as new
            log.info("[LOOT DRAG] how worn %s is was not kept: %s: %s", key, type(ex).__name__, ex)
            return None

    # -- the list window --
    def key(self, go):
        """Around loot_window.LootWindow.key (F while the window is open): on the page "Into:" F goes back to what is in the
        box and takes nothing. OURS: there F took everything out again, what was just put in too, and the box went.
        Never raises, as the function it stands around."""
        of = self.of
        if not getattr(of.page, "putting", False):
            return go()
        try:
            from .loot_window import AGAIN
            chat = getattr(self.server.panels, "chat", None)
            if of.mine() and not getattr(chat, "typing", False) and self.world.clock - of.since >= AGAIN:
                of.since = self.world.clock              # the F that turned the page is not the F that takes everything
                of.page._turn(False)
        except Exception as ex:  # noqa: BLE001 - nothing was moved
            log.error("[LOOT DRAG] the key could not be answered: %s: %s", type(ex).__name__, ex)
        return None

    def free(self) -> dict:
        """{item: how many} of the backpack that may go in by the list: not locked, not in the hand."""
        from . import item_lock
        out: dict = {}
        for _, key, count in item_lock.free(self.world.bag).values():
            out[key] = out.get(key, 0) + count
        return out

    @_then_mods
    def put(self, box, keys) -> str:
        """A right click on a row: all free stacks of these kinds. -> the sentence; ValueError: why nothing went in."""
        from . import item_lock
        from .item_moves import Refused
        from .trade import pieces
        self._mine(box)
        went, why = {}, None
        for slot, (_, key, count) in list(item_lock.free(self.world.bag).items()):
            if key not in keys:
                continue
            try:
                n = self._put(box, self.world.bag, slot)[1]
            except Refused as ex:                        # the box is full: the rest stays in the backpack
                why = ex
                continue
            went[key] = went.get(key, 0) + n
            if n < count:
                why = Refused(FULL)
        if not went:
            text = str(why) if why else "You have nothing for it"
            raise ValueError(text[:1].upper() + text[1:])
        changed = getattr(self.server.panels, "_changed", None)
        if changed is not None:
            changed()
        if self.loud and len(keys) > 1:
            from . import sound
            sound.play(self.world, DEPOSIT_ALL)
        return f"Into {box.name}: {', '.join(pieces(n, k) for k, n in went.items())}." + (
            "" if why is None else " It is full now." if str(why) == FULL else " The rest stays with you.")


def page(of):
    """HOOK loot_window.LootWindow._show: the page of this window with the row "Put something in"; None: its own page.
    `of.drag` is the Drag of that window's join (joined): nothing of a join is kept in this module."""
    if getattr(of, "drag", None) is None or not enabled():
        return None
    made = getattr(of.drag, "page_class", None)
    if made is None:
        made = of.drag.page_class = _page_class()
    return made


def _page_class():
    """Made late (shop_pages.py is not needed without the switch), once for each join's window and kept on its Drag."""
    from . import loot_window
    from .shop_pages import Line
    from .trade import name_of, pieces

    class LootAndPut(loot_window._page()):
        """The loot window's page, and turned over: what the backpack has to put in. One page, so that the window stays the
        loot window's own (F, "Loot & Close", walking away)."""
        putting = left_out = False
        drag = property(lambda self: getattr(self.of, "drag", None))      # of this player's join, not of the newest one

        @property
        def hint(self) -> str:
            return PUT_HINT if self.putting else LEFT_OUT if self.left_out else TAKE_HINT

        def _turn(self, putting: bool) -> None:
            self.putting = putting
            self.window.turn(self)

        def title(self) -> str:
            return f"Into: {self.box.name}" if self.putting else super().title()

        def lines(self) -> list:
            if not self.putting or not self.box.holds or self.of.loot.boxes.get(self.number) is not self.box:
                self.putting = self.left_out = False
                out = super().lines()
                if (not self.box.holds or self.of.loot.boxes.get(self.number) is not self.box or self.drag is None
                        or not self.drag.takes(self.box)):
                    return out
                from . import shop_window
                rows = min(len(shop_window._parts.get("rows") or ()), self.window._room())
                room = rows - len(self.fixed())          # what shop_window.Window._cut leaves for these rows
                if len(out) == room and getattr(out[0], "of_loot", None) == "all":
                    del out[0]                           # "Loot & Close" stands twice: its upper one makes way, no thing does
                if len(out) != room:
                    # The LAST of the things, not one of the rows that always stand there. Fewer than `room`: it stands
                    # under them. More: "More >" is there without it too, the first rows are the same, and it is the
                    # last one behind it.
                    out.append(Line(PUT_IN, go=lambda: self._turn(True)))
                else:
                    # They fill the window exactly: one more row would put "More >" where a thing stood. The heading says it.
                    self.left_out = True
                return out
            drag = self.drag
            free = sorted(drag.free().items(), key=lambda kv: name_of(kv[0]).lower()) if drag is not None else []
            out = [Line(pieces(count, key), act=lambda key=key: drag.put(self.box, [key]), short=name_of(key))
                   for key, count in free if count >= 1]
            if len(out) > 1:
                out.insert(0, Line(PUT_ALL, act=lambda: drag.put(self.box, [key for key, _ in free])))
            if not out:
                # Nothing is left to put in. Where the messages have room for ONE row (MEASURED with the start file of
                # 25 December: 6,334 bits free, one row), that row is the way back (fixed) and not this sentence:
                # shop_window.Window._cut shows the rows of lines() first and cuts "< Back" off behind them.
                from . import shop_window
                if min(len(shop_window._parts.get("rows") or ()), self.window._room()) < 2:
                    return []
                return [Line("You have nothing for it")]
            return out

        def fixed(self) -> list:
            if self.putting:
                return [Line(BACK, go=lambda: self._turn(False))]
            return super().fixed()

    return LootAndPut


def joined(server) -> Drag | None:
    """For ds/server.py, by name, at every join, after loot_window. Without the switch nothing is made or hung on."""
    loot, items = getattr(server, "loot", None), getattr(server, "item_moves", None)
    if loot is None or loot.window is None or not loot.window.how or items is None or not (enabled() or loot.window.panel is not None):
        return None                                      # the game's own window cannot do without the answers to its requests
    from . import hooks
    loud = switches.on(SOUND)
    if loud:
        from . import sound
        sound.MORE.update({DEPOSIT_ALL: SOUND_NUMBER})
    made = loot.window.drag = Drag(server, loot.window, loud)
    # 10 each: the only hooks on these two. They hand on everything that does not name the open box.
    hooks.on(items, "_container").add(made.container, order=10, name="loot drag: the open box", kind="around", replace=True)
    hooks.on(items, "move").add(made.move, order=10, name="loot drag: in and out", kind="around", replace=True)
    # 5: before fishing (10) and the lock (20): those are for the backpack, this takes only a click in the box.
    hooks.on(items, "use").add(made.click, order=5, name="loot drag: take", kind="around", replace=True)
    # 5 too, before the lock's own (10, item_lock.py): a thing in the box is neither dropped nor locked.
    hooks.on(items, "drop").add(made.stays, order=5, name="loot drag: not out of the box", kind="around", replace=True)
    hooks.on(items, "lock").add(made.stays, order=5, name="loot drag: no lock in the box", kind="around", replace=True)
    # 10: the only hook on the window's F. The window is made anew at every join (loot_window.joined), its list with it.
    hooks.on(loot.window, "key").add(made.key, order=10, name="loot drag: F on the put page", kind="around", replace=True)
    # 9, after: between gear.py (10), which says first how good the gun is, and fight_more.py (8), which gives random mods to a gun that
    # has none. The list stands in the module ds.world.loot for as long as the server runs: the newest join takes the place of the one before.
    from . import loot as loot_
    hooks.on(loot_, "apply_extras").add(made.fitted, order=9, name="loot drag: the mods of a gun", kind="after", replace=True)
    log.info("[LOOT DRAG] things go into an open box too; the sound of Store All: %s", "on" if loud else "off")
    return made
