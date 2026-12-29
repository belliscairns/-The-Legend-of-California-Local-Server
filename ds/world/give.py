"""Putting an item into the backpack of a player who is in the world (off unless one of the two settings is there).

  ALTA_GIVE_COMMANDS=1                       the chat takes "/give short bow", "/give arrows_tier1 40" ("!give" too)
  ALTA_GIVE="8:wooden_bow*1,14:potato*4"     the same at 8 and 14 seconds after the join, without a hand on the keys

What goes to the game: first the new item as an entity of its own, like those that are there at the join; half a second
later the backpack's ledger with the item in the first free slot. The ledger travels with the player's body
(Bag.with_body), and that is sent again when the HUD's version number moves. The update is dated a few frames back
(server.update_frame), so the item has to be in the world for a while before the ledger names it. More of an item that
has a stack with room only changes the ledger."""
from __future__ import annotations

import contextlib
import itertools
import logging
import math
import os
import re

from . import inventory, item_catalog
from .producer import try_out
from .. import switches

log = logging.getLogger("ds.give")

# Seconds between the item and the ledger that names it. An update can be dated 32 frames back (server.update_frame:
# 30 and INPUT_MARGIN), half a second and a bit; on that date the item has to be there already.
BEFORE_LEDGER = 0.6
ROW_BITS = 450                                           # one more row of the ledger in a message (MEASURED: 385)
GIVEN_IDS = range(8000, 9000)                            # the numbers of given things, each used once in a game
LEAVES = 1.0                                             # and until a thing that was put down leaves: an update can be dated back
TIDY = 2.0                                               # seconds between two looks for things that nobody has any more
COMMAND = re.compile(r"\s*[/!]give\b\s*(.*?)\s*$", re.I | re.S)


def _on(value: str) -> bool:
    return switches.is_on(value, other=True)


def read_order(text: str) -> tuple[str, float]:
    """("short bow", 2.0) from "short bow 2", "short bow*2", "short bow x2", "2 short bows" or "2x short bow"; without a number it is 1."""
    text = text.strip()
    m = re.fullmatch(r"(\d+)\s*[x*]?\s+(\D.*?)", text, re.I)     # no thing of the game has a name that begins with a number
    if m and not re.search(r"(\*\s*|\s+x?)\d+$", text):
        text = f"{m[2]} {m[1]}"
    m = re.fullmatch(r"(.*?)(?:\s*\*\s*|\s+x?)(\d+)", text)
    name, count = (m[1], float(m[2])) if m else (text, 1.0)
    if not name or not 0 < count < 1e6:
        raise ValueError("say it like /give arrows_tier1 40")
    return name.strip(), count


def there(server, numbers) -> bool:
    """Can a ledger name these now, before BEFORE_LEDGER is over? The game has said that the message with each of them came, and the date the
    next update of the body gets (server.update_frame) is no earlier than that message: which is all that BEFORE_LEDGER waits for.
    False when it cannot be told: no input came yet, or the game is paused."""
    prod, seen = server.world.producer, getattr(server, "input_seen", 0)
    if prod is None:
        return False
    got, frame = getattr(prod, "got", {}), prod.frame_index + 1
    if not seen or abs(frame - seen) > 30:               # update_frame then dates it "now", and the one after it may be dated back
        return False
    date = min(frame, seen) - server.INPUT_MARGIN
    return all(n in got and n in prod.entities and max(got[n], prod.entities[n].appear_frame) <= date for n in numbers)


def carried_numbers(bag) -> set:
    """What is worn, in a worn bag or in a slot of the backpack: no new thing may take one of these numbers."""
    from . import equipment
    worn = equipment._now
    kept = set() if worn is None else {row[0] for rows in (worn.worn, *(p.slots for p in worn.pouches.values())) for row in rows.values()}
    return kept | {stack[0] for stack in getattr(bag, "slots", {}).values()}      # FOUND 24 Dec: a rejoin starts at 8000 again


class Numbers:
    """GIVEN_IDS one after the other. What was taken for a thing that then could not be given comes back: no message ever carried it. FOUND 28 Dec:
    without this a try that was refused used its numbers up, and with full messages the tries of overflow.py took all 999 in 26 minutes."""

    def __init__(self, ids) -> None:
        self._ids, self._back = iter(ids), []

    def __iter__(self):
        return self

    def __next__(self) -> int:
        return self._back.pop() if self._back else next(self._ids)

    def put_back(self, numbers) -> None:
        self._back = sorted({*self._back, *numbers}, reverse=True)      # the lowest is the next


class Giver:
    """One for each join. `panels` is the player's HUD (panels.HudPanels)."""
    _bag = None                                          # not known: whatever backpack is there is the right one

    lent = None                                          # loot_panel.Lent: things of an open box that are in the game already (using)
    want: dict = {}                                      # entity that waits -> the slot it was dropped on

    def __init__(self, world, panels, body_id: int) -> None:
        self.world, self.panels, self.body_id = world, panels, body_id
        self.commands = _on(switches.text("ALTA_GIVE_COMMANDS"))
        self.waiting: list = []                          # (entity, key, count) that the ledger does not name yet
        self.want = {}
        self._over: list = []                            # of what is lent: taken over since
        self._again = False                              # something waits for a free slot and is looked at again
        self._bag = world.bag                            # the backpack of this join: the next one's is another
        self._numbers = Numbers(GIVEN_IDS)
        self._bits: dict[int, int] = {}                  # what each carried thing takes of a message, without its row
        self._gone: set[int] = set()                     # things that were in no slot at the last look
        world.carried_bits = None                        # what of the room is taken off for things carried (None: not counted yet)
        if world.bag is not None:
            for eid, key, _ in world.bag.slots.values():
                self._bits[eid] = self._bits_of(world.bag, eid, key, 1)
            for e in (world.producer.entities.get(n) for n in world.bag.in_hands()):     # it can end in the backpack too
                if e is not None and e.entity_id not in self._bits:
                    data = world.producer.script_data(e, max(1, e.appear_frame))
                    self._bits[e.entity_id] = world.producer.RECORD_BITS_MOST[True] + (data.num_bits if data else 0)
                    if data is not None and callable(e.ds_lost):
                        e.ds_lost(True)                  # only asked, not sent
            world.at(world.clock + TIDY, self._tidy)
        for order in (o.strip() for o in switches.text("ALTA_GIVE").split(",") if o.strip()):
            when, _, what = order.partition(":")
            try:
                at, (name, count) = float(when), read_order(what)
                if not (math.isfinite(at) and at >= 0):
                    raise ValueError(f"{when} is not a time")
            except ValueError as ex:
                log.warning("[GIVE] ALTA_GIVE: %r is left out: %s", order, ex)
                continue
            world.at(at, lambda name=name, count=count: self.try_give(name, count))

    def answer(self, text: str) -> str | None:
        """The answer to a chat line that is a command; None: it is something the player says."""
        m = COMMAND.match(text) if self.commands else None
        if m is None:
            return None
        try:
            name, count = read_order(m[1])
        except ValueError as ex:
            return str(ex)
        return self.try_give(name, count)

    def try_give(self, name: str, count: float) -> str:
        """give(), with what is wrong as a sentence."""
        try:
            said = self.give(name, count)
        except Exception as ex:  # noqa: BLE001 - no room, no such item, no recorded layout: the player reads it
            said = f"Not given: {ex}"
            log.warning("[GIVE] %s", said)
        return said

    def give(self, name: str, count: float) -> str:
        bag = self.world.bag
        if bag is None or self.panels is None:
            raise ValueError("there is no backpack (ALTA_BAG=0) or no HUD (ALTA_PANELS=0)")
        key = item_catalog.meant(name, inventory.ITEMS)
        if key is None:
            raise ValueError(item_catalog.no_such(name, inventory.ITEMS))
        from . import purse
        paid = purse.take_in(self.panels, key, count)
        if paid is not None:
            return f"Given: {paid}."
        if key.startswith(("slot_", "legacy_collectible_")) or key == "backpack_small":    # a collectible stands in the world, READ: no ITF_IItem
            raise ValueError(f"{key} is not a thing to put in a backpack")
        # A recipe scroll and some others do not say how many go in a slot: one each.
        most = inventory.ITEMS[key].get("max_stack") or item_catalog.rows().get(key, {}).get("stack") or 1
        from . import quick_slots                        # ALTA_QUICK_SLOTS: first onto the same thing in the slot Q or E
        quick = quick_slots.now()
        into = quick.room_for(key, count) if quick is not None else 0.0
        more, left = {}, count - into                    # slot -> its new count; what is left for new stacks
        for slot, (eid, there, amount) in bag.slots.items():
            if there == key and amount < most and left:
                add = min(left, most - amount)
                more[slot], left = amount + add, left - add
        stacks = []
        while left > 0:
            stacks.append(min(left, most))
            left -= stacks[-1]
            if len(bag.slots) + len(self.waiting) + len(stacks) > bag.kind["slot_count"]:
                raise ValueError(f"the backpack has no room for {count:g} {key}")
        self._add_entities(bag, key, stacks)             # first what can go wrong
        for slot, amount in more.items():
            bag.slots[slot] = (*bag.slots[slot][:2], amount)
        onto = quick.add(key, into) if into else None
        if more or into:
            self.panels.version += 1
        if stacks:
            self.world.at(self.world.clock + BEFORE_LEDGER, self._into_ledger)
        log.info("[GIVE] %g %s: %d stack(s) raised, %d new", count, key, len(more), len(stacks))
        from . import pickup                             # ALTA_PICKUP: the notice and the sound; nothing without it
        if more or stacks or into:                       # nothing came with a count of 0
            pickup.came(self.world, key, count, bag.slots[max(more)][0] if more else self.waiting[-1][0] if stacks else onto,
                        bool(more or not stacks))
        return f"Given: {count:g} {item_catalog.rows().get(key, {}).get('name') or key}"

    def _bits_of(self, bag, number: int, key: str, frame: int) -> int:
        return self.world.producer.RECORD_BITS_MOST[True] + bag._entity(number, key, frame).ds_data(frame).num_bits

    @contextlib.contextmanager
    def using(self, lent):
        """Within it a thing that lies in the open box comes over as the entity its tile has: the game has it already, so it takes no more
        room and nothing has to be waited for (READ: MoveSlot and ReceiveContainer move the row with its Entity from one container to
        the other). Without this every single thing out of a box was a second entity beside the tile's own, and in a full world none
        could be taken (MEASURED, owner's run of 26 December). `lent` None: as without it."""
        self.lent, self._over = lent, []
        try:
            yield
        finally:
            over, self.lent, self._over = set(self._over), None, []
            if over:
                self._into_ledger(only=over)

    def _add_entities(self, bag, key: str, stacks: list) -> None:
        """An entity for each new stack: first those the open box lends, new ones for the rest. Raises before anything has changed."""
        lent = self.lent.of(key)[:len(stacks)] if self.lent is not None and stacks else []
        fresh = stacks[:len(stacks) - len(lent)]
        try:
            self._new_entities(bag, key, fresh)
        except ValueError:
            number = self.lent.share(key) if len(fresh) == 1 and self.lent is not None else None
            if number is None:
                raise
            lent.append(number)                          # ALTA_LOOT_SPLIT: a part of a tile, and no room for an entity more
        for number, amount in zip(lent, stacks[len(stacks) - len(lent):]):
            bits = self.lent.take(number)                # with its row. The room of the messages stays as it is: it was the box's before
            self._bits.setdefault(number, bits - ROW_BITS)
            if self.world.carried_bits is not None:
                self.world.carried_bits += bits
            self._over.append(number)
            self.waiting.append((number, key, float(amount)))

    def _new_entities(self, bag, key: str, stacks: list) -> None:
        if not stacks:
            return
        prod = self.world.producer
        # What is worn, or in a worn bag, keeps its number over a leave and a join: a new thing must not take one. SEEN run 122814: looted
        # cloth was "Survivor's Pants" in the notice; at the next join Equipment.load would have left the pants out.
        kept = carried_numbers(bag)
        numbers = list(itertools.islice((n for n in self._numbers if n not in kept), len(stacks)))
        try:
            if len(numbers) < len(stacks):
                raise ValueError("no numbers are left for new items in this game; join again")
            first, appear = numbers[0], max(1, prod.frame_index + 1)
            test = bag._entity(first, key, appear)       # raises when the item cannot be sent
            try_out([test])
            each = self._bits_of(bag, first, key, appear)
            bits = len(stacks) * (ROW_BITS + each)
            # One sack stays free: without it a player with a full backpack could not even drop something.
            if self.world.room_bits is not None \
                    and self.world.used_bits(wild=False) + bits + self.world.THING_BITS > self.world.room_bits:
                raise ValueError("the messages to the game have no room for another item")
        except Exception:
            self._numbers.put_back(numbers)
            raise
        if self.world.room_bits is not None:
            self.world.room_bits -= bits
            if self.world.carried_bits is not None:
                self.world.carried_bits += bits
        for number, amount in zip(numbers, stacks):
            e = bag._entity(number, key, appear)
            self._bits[number] = each
            e.ds_leader = self.body_id                   # the game replays the player and what it carries together
            prod.add_entity(e)
            self.waiting.append((e.entity_id, key, float(amount)))

    def let_go(self, entity: int):
        """A whole stack leaves the backpack in this step (item_moves.drop): its room is free at once, and it leaves the game LEAVES seconds
        later. _tidy does the same after two looks; until then a player in a full world could lay nothing down. -> a function that takes
        it back, or None when nothing is known of it."""
        world, bits = self.world, self._bits.get(entity)
        from . import quick_slots
        if (bits is None or world.room_bits is None or sum(row[0] == entity for row in world.bag.slots.values()) != 1
                or entity in set(world.bag.in_hands()) | quick_slots.entities()):
            return None
        bag, prod, had = world.bag, world.producer, world.carried_bits
        del self._bits[entity]
        world.room_bits += bits + ROW_BITS
        if had is not None:
            world.carried_bits -= bits + ROW_BITS
        back = [False]

        def undo() -> None:
            back[0] = True
            self._bits[entity] = bits
            world.room_bits -= bits + ROW_BITS
            if had is not None:
                world.carried_bits += bits + ROW_BITS

        def leave() -> None:
            if not back[0] and entity not in self._bits and world.bag is bag and entity not in carried_numbers(bag) and prod.remove_entity(entity):
                bag.live.pop(entity, None)
                log.info("[GIVE] entity %d was put down: taken out of the game", entity)
        world.at(world.clock + LEAVES, leave)
        return undo

    def _tidy(self) -> None:
        """Things that are in no slot and in no hand any more (eaten, dropped, put onto another stack) leave the game too,
        one look after they were first missed: the ledger without them has long arrived then. Without this every
        message would carry all that the player ever had."""
        bag, prod = self.world.bag, self.world.producer
        self.world.at(self.world.clock + TIDY, self._tidy)
        if bag is None or prod is None:
            return
        from . import quick_slots
        kept = {e for e, _, _ in bag.slots.values()} | {e for e, _, _ in self.waiting} | set(bag.in_hands()) | quick_slots.entities()
        from . import loot_panel
        kept |= loot_panel.shown_entities()              # ALTA_LOOT_SPLIT: a tile of the open box still shows it
        lost = {e for e in prod.entities if e in self._bits and e not in kept}
        for e in lost & self._gone:
            if prod.remove_entity(e):
                bag.live.pop(e, None)
                self._bits.pop(e, None)
                log.info("[GIVE] entity %d is in no slot any more: taken out of the game", e)
        self._gone = lost
        # The room is counted anew from what the player carries now. Adding and taking off at each move went wrong: ten
        # things dropped and picked up again took their room twice, until no animal was shown any more. Only the player's
        # part changes: setting the whole room back gave away what map marks and challenge rows had taken since (FOUND 23 Dec).
        if self.world.room_bits is not None:
            carried = sum(self._bits.values()) + ROW_BITS * (len(bag.slots) + len(self.waiting) + quick_slots.tidy_rows())
            if self.world.carried_bits is not None:
                self.world.room_bits += self.world.carried_bits - carried
            self.world.carried_bits = carried

    def _once_more(self) -> None:
        self._again = False
        if self.waiting:
            self._into_ledger(told=True)

    def _into_ledger(self, told: bool = False, only: set | None = None) -> None:
        """The items that came before are put in the first free slots, or where they were dropped. `only`: these, the others wait on."""
        bag, waiting = self.world.bag, self.waiting
        if bag is None or self._bag not in (None, bag):  # the player left in between, or is in again: what waits was saved with him
            return
        self.waiting = [] if only is None else [row for row in waiting if row[0] not in only]
        waiting, young = waiting if only is None else [row for row in waiting if row[0] in only], len(self.waiting)
        for eid, key, amount in waiting:
            slot = self.want.pop(eid, None)
            if slot is None or slot in bag.slots:
                slot = next((n for n in range(bag.kind["slot_count"]) if n not in bag.slots), None)
            if slot is None:                             # something else has filled the backpack meanwhile (a hat taken
                # off, a stack split): it waits for a free slot. FOUND 24 Dec: before, it was destroyed. Saved while it waits.
                (log.debug if told else log.info)("[GIVE] no slot is free any more for %s (entity %d): it waits", key, eid)
                self.waiting.append((eid, key, amount))
                continue
            bag.slots[slot] = (eid, key, amount)
            log.info("[GIVE] slot %d: %g %s (entity %d)", slot, amount, key, eid)
        if len(self.waiting) > young and not self._again:      # one timer, however many wait
            self._again = True
            self.world.at(self.world.clock + BEFORE_LEDGER, self._once_more)
        if len(self.waiting) - young == len(waiting):
            return                                       # nothing came in: nothing to tell
        self.panels.version += 1
