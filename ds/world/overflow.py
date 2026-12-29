"""The backpack is full: what does not fit lies at the player's feet, with the game's two red lines (swarm 13, worker 8).

  ALTA_CARRY=feet       for every way of getting something where the game drops the rest: gathering, picking up on the shore, harvesting a
                        carcass, rewards, crafting, buying, taking down. As much as fits goes in first. Rules only, no new form: the
                        sack (loot.py) and the red lines (red_message.py) were SEEN. Off without it, as before
  ALTA_CARRY=bag        what the backpack has no room for goes into a worn extra bag that takes it. extra_count.py counts it
Both: ALTA_CARRY=feet,bag. use_items.py uses Overflow for what comes out of a carried chest, whatever this switch says.

READ emulator_out/swarm4/game-side/reader/out/DR_PlayerContainers.txt, ReceiveStacks and ReceiveContainer: a new thing goes 1 to the purse
(money), 2 onto the same thing in an equipment place (into an empty one only with AutoEquip), 3 into the expansion bags, 4 into the backpack;
with DropUnaccepted the rest is dropped 50 units over the player's middle, and two red lines come: "Inventory full" and "Items have been
dropped". DropUnaccepted is true for the harvested tree and rock, the loot roller, the pick, the crafter, the vendor, the trading post, a
taken down thing, dismantling, a consumed chest. It is false for the salvager. A chest one opens, a letter and a storage box keep what does
not fit: those callers are left alone here, and so are thrown weapons, which stay where they lie.
Here 1 is purse.take_in and 2 quick_slots.room_for, both in give.Giver.give already.

OURS: one sack takes more while the player stands within SAME of it (the game makes a thing for each stack: the messages have no room for
that). When the messages have no room even for a sack, the things WAIT here, saved with the character, and are tried again every second: first
at the feet, and nothing is ever thrown away. "No room" in the messages counts as full, because the player cannot carry it either.
`bag` was held back in the first round, because reloading, crafting and selling looked only into the backpack. extra_count.py makes them look into
the worn extra bag too, and says which things never go into it by themselves (what is used by hand out of the backpack).
OURS, against the game's order 3 before 4 (the owner's notes 51 and 53, "cant get feathers"): the BACKPACK FIRST. The game's extra bag is a grid of
its own in the backpack window; the server does not send it. MEASURED in run 232043: seven feathers, /give and picked up, went into the
worn hunting bag, and with them all hide, bone, sinew and fat. No notice came, the backpack did not show them, and the game's crafting window, which
counts the backpack alone (READ: craft_window.py, InStorages of script 1250), had none for arrows. So only what does not fit goes there, with the
notice and a line in the chat; and what lies there without the player having put it there comes back as soon as the backpack has room.
ROOM IS ONE FREE SLOT, or a stack of its kind that is not full (28 December). Until then a thing came out only while 3 MORE slots stayed
free (SPARE = 3). READ for why: the comment said OURS and no reason, the commit that made it (8b74ce9, 27 December) gives none, its test
only repeated the number, and nothing else in the server asks for free slots of the backpack. RUN by the second check of swarm 17 with all
the owner's start files: a full backpack, two feathers gathered, the line "it comes out when there is room"; with 1, 2 and 3 free slots
they stayed unseen for 23 s each, and came with 4. INFERRED: to him that looks like his notes 51 and 53 again. The reserve is gone.
WHAT FOLLOWS FROM IT (OURS): while such things lie in the extra bag, a slot the player frees is taken by one of them at the next look
(BACK_EVERY seconds), until the extra bag holds none. What he wants to keep there he puts there himself (/gear put): that stays.

HOW THE PLAYER IS TOLD (28 December). READ in the owner's start files (run_server.bat calls switches\\base, swarm13, swarm14, swarm15, round2 with
never_sent, playtest, swarm17; a later line wins): ALTA_CHAT_MESSAGES=0, ALTA_RED_MESSAGES=1, ALTA_RED_LINE=own, ALTA_CALM_LINES=1. So the server's own
lines in the chat never come, and what he reads is the small line under the compass (red_message.say). RUN with all those files: a gathered
feather went into the extra bag while the messages were full, the chat's line was dropped, and the one small line asked for was "Your backpack
could not take all of it", though the backpack was empty. So what he must know is said as a small line here, by say() itself and not by the chat's table
of words (red_texts.py), once in HIDDEN_SAID seconds and not for every thing: where the thing is, that it comes out by itself, and which of
the two was full (in_bag; for a full backpack the game's own "Inventory full" before it), and later that it has come out (SAY_OUT). For full
messages it is ONE line: MEASURED with those files, two lines of our own words take 5,326 bits of every message for their 8 seconds, at the
very moment the messages are short of room. The words are OURS, 60 letters at most (hud_status.LETTERS). The lines in the chat stay for when
its messages are on (/debuginfo).
TWO LIMITS OF THAT (FOUND 28 December, RUN by the second check of swarm 17). 1. These sentences are told only with ALTA_RED_MESSAGES, like the
refusals they stand for (red_message.refused asks that switch, say() does not): without it and with the banner of ALTA_HUD_STATUS they came
as the big message in the middle of the screen, where nothing was said before. 2. A small line that finds no room waits 6 s
(red_message.HOLD) and is then dropped. It counted as told for HIDDEN_SAID all the same. Now it counts from the moment it stands under the
compass (_tell_once); until then the next thing asks for it again. MEASURED by that check: with all the owner's files one such line costs
3,040 bits, and with his ALTA_WORLD_SHARE=1 a line may use the whole room, so with him it was drawn."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.overflow")

SWITCH, WORDS = "ALTA_CARRY", ("feet", "bag")
NAME = "Dropped items"                                   # the sack: loot.Loot.drop's own word
DROPPED = "Items have been dropped"                      # the game's second line; the first is red_message's own (InventoryFull)
SAME, AGAIN, SAID = 300.0, 1.0, 4.0                      # OURS: units; seconds between two tries; the two lines once in so many seconds
BACK_AFTER, BACK_EVERY = 6.0, 2.0                        # OURS: out of the extra bag: seconds after the join (lawless_marks.SETTLES), between two
HIDDEN_SAID, REFUSED = 120.0, 15.0                       # looks. The chat's line once in so many seconds; so long no look when the messages
#                                                          had no room for a thing more. No slot is kept free any more (see the top)
# Which of the two was full, for an answer in the chat (/give, /gear take). OURS
BACKPACK_FULL, MESSAGES_FULL = "the backpack is full", "the messages to the game are full, not the backpack"
# The small lines under the compass. OURS
SAY_MESSAGES = "The messages to the game are full, not your backpack"                # with DROPPED, in the place of the game's "Inventory full"
SAY_IN, SAY_OUT = "It is in your extra bag", "Out of your extra bag into your backpack"
SAY_COMES, SAY_STAYS = ": it comes out when there is room", ", with what you put there"
SAY_UNTIL = "In your extra bag until the messages to the game have room"
PART = "overflow"
_now: "Overflow | None" = None


def words() -> frozenset:
    said = {w.strip().lower() for w in switches.text(SWITCH).replace("+", ",").split(",") if w.strip()}
    if said & {"1", "on", "yes", "true"}:
        return frozenset({"feet"})
    for wrong in sorted(said - set(WORDS) - {"0", "off", "no", "false"}):
        log.warning("%s: %r is none of %s", SWITCH, wrong, ", ".join(WORDS))
    return frozenset(said & set(WORDS))


def full(why) -> bool:
    """Did give.Giver.give refuse because there is no place (and not because it does not know the thing)?"""
    text = str(why)
    return "no room" in text or "no numbers are left" in text


def reason(why) -> str:
    """Which of the two was full, in words for the player: give.Giver.give names the backpack or the messages when it refuses. Its own
    sentence when it is neither (no number is left for a new thing)."""
    text = str(why)
    return BACKPACK_FULL if "backpack" in text else MESSAGES_FULL if "messages" in text else text


def in_bag(comes: bool | None, messages: bool = False) -> str:
    """The small line that says where a thing is that went into the extra bag. `comes`: it comes out by itself; False: it lies with what the
    player put there himself (/gear put), which stays; None: not said. `messages`: they were full and the backpack was not, so that is
    what it waits for."""
    return SAY_UNTIL if comes and messages else SAY_IN + ("" if comes is None else SAY_COMES if comes else SAY_STAYS)


class Overflow:
    """One for each join."""

    def __init__(self, server) -> None:
        self.server, self.world, self.giver = server, server.world, server.giver
        self.sack: int | None = None
        self.waits: list = []                            # [item, count, extras]: no sack could be made for it yet
        self._said = self._refused = -math.inf
        self._hidden_said: dict = {}                     # why -> when the chat's line and the red line were asked for
        self._line_said: dict = {}                       # why, or SAY_OUT -> since when the calm small line for it stood there
        self._line_looks: set = set()                    # of those: a look after its wait is planned
        self._planned = False
        self.why = ""                                    # why take_back brought nothing the last time; "": it brought something

    @property
    def loot(self):
        return getattr(self.server, "loot", None)

    def here(self) -> bool:
        return _now is self and getattr(self.server, "world", None) is self.world

    # -- in --
    def _most_that_fits(self, key: str) -> list:
        """The counts worth a try when the whole does not fit, largest first: with the free slots, and onto the stacks alone."""
        from . import item_catalog, inventory, quick_slots
        bag = self.world.bag
        most = inventory.ITEMS[key].get("max_stack") or item_catalog.rows().get(key, {}).get("stack") or 1      # as give.py counts
        onto = sum(max(0.0, most - n) for _, k, n in bag.slots.values() if k == key)
        quick = quick_slots.now()
        if quick is not None:
            onto += quick.room_for(key, 1e6)
        free = max(0, int(bag.kind["slot_count"]) - len(bag.slots) - len(self.giver.waiting))
        return [onto + n * most for n in range(free, -1, -1)]

    def give(self, name: str, count: float, extras: dict | None = None) -> tuple[float, float]:
        """As much as fits into the backpack, the rest to the feet. -> (in it, at the feet). Raises what give.Giver.give raises for a
        thing that cannot be given at all, and when nothing can lie on the ground (ALTA_LOOT off): then nothing was given."""
        from . import inventory, item_catalog, loot
        count = float(count)
        try:
            loot.give_with(self.world, self.giver, name, count, extras)
            return count, 0.0
        except ValueError as ex:
            if not full(ex) or self.loot is None or self.world.player is None:
                raise
            why = ex
            log.info("[FULL] %g %s: %s", count, name, ex)
        key = item_catalog.find(name, inventory.ITEMS) or name
        went = 0.0
        for part in self._most_that_fits(key):
            part = min(float(math.floor(part)), count)
            if not 0 < part < count:
                continue
            try:
                loot.give_with(self.world, self.giver, key, part, extras)
            except ValueError as ex:
                if not full(ex):
                    raise
                continue
            went = part
            break
        self.drop({key: count - went}, {key: extras} if extras else None, why)
        return went, count - went

    # -- down --
    def drop(self, contents: dict, extras: dict | None = None, why=None) -> None:
        """These things lie at the player's feet, or wait for a sack. Nothing of it is ever lost. `why`: what give.Giver.give said when
        it refused them; None: the backpack was full."""
        self.waits += [[key, float(count), (extras or {}).get(key) or None] for key, count in contents.items() if count > 0]
        self._lasting_look()
        self.tell(why)

    def _lasting_look(self) -> None:
        """look() for the world and not for this join: a sack that is made while a join is built, or by a plan of a join (what fishing_more
        gives), would be taken out with the player's things in it when the game leaves (kept.World.end_join; as camps_kept.py)."""
        mark, self.world.planning_for = getattr(self.world, "planning_for", None), None
        try:
            self.look()
        finally:
            self.world.planning_for = mark

    def tell(self, why=None) -> None:
        now = self.world.clock
        if now - self._said < SAID:
            return
        self._said = now
        from . import red_message
        if why is not None and reason(why) == MESSAGES_FULL:
            self._say(SAY_MESSAGES)                      # not the game's "Inventory full": the backpack had room
        else:
            red_message.refused("the backpack has no room")  # the game's own line, by its own key
        red_message.say(DROPPED)

    def look(self) -> None:
        """What waits goes into a sack now, if one can be."""
        if not self.waits:
            return
        while self.waits and self.loot is not None and self.world.player is not None and self._into_sack():
            pass                                         # another sack, for what must not lie with the same kind of thing
        if self.waits and not self._planned and callable(getattr(self.world, "at", None)):
            self._planned = True
            self.world.at(self.world.clock + AGAIN, self._again)

    def _again(self) -> None:
        self._planned = False
        try:
            if self.here():
                self.look()
        except Exception:  # noqa: BLE001 - a timer of the world must not fail; the things still wait, and are saved
            log.exception("[FULL] what waits for a sack could not be tried again")

    @staticmethod
    def _together(one: dict | None, other: dict | None) -> bool:
        """Can two heaps of one kind lie in one sack? A sack knows one worn, quality and mods for all of a kind (loot.Box.extras); only the
        records of gear.py lie there one by one."""
        return all(not extras or set(extras) <= {"gear"} for extras in (one, other))

    def _into_sack(self) -> bool:
        """What waits, or the part of it that may lie in one sack. False: no sack can be made now."""
        loot, here = self.loot, tuple(self.world.player.position)
        now_, later = [], []
        for row in self.waits:
            (now_ if all(row[0] != r[0] or self._together(row[2], r[2]) for r in now_) else later).append(row)
        box, thing = loot.boxes.get(self.sack), self.world.things.get(self.sack)
        if box is None or thing is None or box.busy or not isinstance(box.holds, dict) or box.name != NAME \
                or math.dist(thing.place[:2], here[:2]) > SAME \
                or not all(key not in box.holds or self._together(extras, box.extras.get(key)) for key, _, extras in now_):
            contents: dict = {}
            for key, count, _ in now_:
                contents[key] = contents.get(key, 0) + count
            try:
                self.sack = loot.drop(contents, here, name=NAME)
            except ValueError as ex:                     # no room in the messages for one more thing
                log.info("[FULL] no sack yet: %s", ex)
                return False
            box = loot.boxes[self.sack]
        else:
            for key, count, _ in now_:
                if key not in box.holds:
                    box.extras.pop(key, None)            # what was said of one that is out of it already
                box.holds[key] = box.holds.get(key, 0) + count
        for key, _, extras in now_:
            if extras:
                there = box.extras.get(key) or {}
                box.extras[key] = {**there, **extras, **({"gear": [*there.get("gear", ()), *extras.get("gear", ())]}
                                                         if "gear" in there or "gear" in extras else {})}
        log.info("[FULL] at the feet (entity %d): %s", self.sack, ", ".join(f"{n:g} {k}" for k, n, _ in now_))
        self.waits = later
        return True

    # -- the extra bag, which the game does not show --
    def _chat(self, text: str) -> None:
        """A line of the server's own in the chat: it comes only while the chat's messages are on."""
        chat = getattr(getattr(self.server, "panels", None), "chat", None)
        if chat is not None:
            chat.lines.append(text)

    @staticmethod
    def _stands(text: str) -> bool:
        """The small line with these words stands under the compass now: it does not only wait for room. Where the texts are no small
        lines (not ALTA_RED_LINE=own: a banner), no more is known than that it was taken."""
        from . import red_message
        if not red_message.lines():
            return True
        return any(line.text == text for line in red_message._now.lines)

    @classmethod
    def _say(cls, text: str, calm: bool = False) -> bool:
        """A small line under the compass (see the top), only with ALTA_RED_MESSAGES. `calm`: no refusal, so not red with
        ALTA_CALM_LINES. -> it stands there now (_stands). Never raises."""
        try:
            from . import red_message
            if not red_message.on():
                return False
            return bool(red_message.say(text, calm=True) if calm else red_message.say(text)) and cls._stands(text)
        except Exception:  # noqa: BLE001 - a line must not cost the thing
            log.exception("[FULL] a line was not told: %s", text)
            return False

    def _tell_once(self, mark: str, text: str) -> None:
        """This calm small line, once in HIDDEN_SAID, counted from when it STANDS there (see the top, limit 2): now, or at one look a
        second after its wait for room is over. Not drawn by then: the next thing asks for it again."""
        if self.world.clock - self._line_said.get(mark, -math.inf) < HIDDEN_SAID:
            return
        if self._say(text, calm=True):
            self._line_said[mark] = self.world.clock
            return
        from . import red_message
        if mark in self._line_looks or not red_message.on() or not callable(getattr(self.world, "at", None)):
            return
        self._line_looks.add(mark)

        def look() -> None:
            self._line_looks.discard(mark)
            try:
                if self.here() and red_message.lines() and self._stands(text):
                    self._line_said[mark] = self.world.clock
            except Exception:  # noqa: BLE001 - a timer of the world must not fail
                log.exception("[FULL] a line could not be looked for: %s", text)
        self.world.at(self.world.clock + red_message.HOLD + 1.0, look)

    def hidden(self, shown: str, bag: str, why, comes: bool | None = True) -> str:
        """It went into the extra bag: the player reads where the thing is and which of the two was full, once in HIDDEN_SAID for each of the
        two. -> the reason, for the answer of /give. `comes`: see in_bag(). The words are OURS."""
        from . import red_message
        from .trade import name_of
        said = reason(why)                               # neither of the two: give.py has no number left for a new thing
        first = self.world.clock - self._hidden_said.get(said, -math.inf) >= HIDDEN_SAID
        if first:
            self._hidden_said[said] = self.world.clock
        if said == BACKPACK_FULL:                        # the chat's line asks for the same red line (chat.Lines.append): it comes once
            if first:
                self._chat(f"Your backpack is full: {shown} is in your {name_of(bag)}. /gear bag shows it, /gear take 0 takes it out.")
                red_message.refused("the backpack has no room")
            self._tell_once(said, in_bag(comes))
        elif said == MESSAGES_FULL:                      # worded so that the chat's table has no row for it: that row named the backpack
            if first:
                self._chat(f"Your backpack has free slots, but the messages to the game are full: {shown} is in your {name_of(bag)}. "
                           "It comes out by itself when there is room.")
            self._tell_once(said, in_bag(comes, True))
        else:
            if first:
                self._chat(f"{shown} is in your {name_of(bag)}: {why}.")
                red_message.refused(str(why))
            self._tell_once(said, in_bag(None))
        return said

    def look_back(self) -> None:
        """A timer of the world: never raises."""
        if not self.here():
            return
        try:
            self.come_back()
        except Exception:  # noqa: BLE001 - it stays where it is, and is saved there
            log.exception("[FULL] what lies in the extra bag could not come out")
        self.world.at(self.world.clock + BACK_EVERY, self.look_back)

    def come_back(self) -> dict:
        """What lies in the worn extra bag and was not put there by hand goes into the backpack, as soon as one slot is free for it
        there or a stack of its kind has room (see the top: no slots are kept free any more). So SAY_COMES says what is true."""
        from . import equipment, extra_count
        worn = equipment.now()
        pouch = worn.pouch() if worn is not None else None
        out: dict = {}
        if self.world.clock - self._refused < REFUSED:
            return out
        for slot, (_, key, _n) in sorted(pouch.slots.items()) if pouch is not None and self.world.bag is not None else ():
            if slot in pouch.locked or key in pouch.by_hand or not extra_count.by_itself(key):
                continue
            n = self.take_back(worn, slot, new=self._refused != self.world.clock)      # refused once: no new thing more in this look
            if n:
                out[key] = out.get(key, 0.0) + n
        if out:
            from .trade import name_of, pieces
            said = ", ".join(pieces(n, k) for k, n in out.items())
            log.info("[FULL] out of the extra bag into the backpack: %s", said)
            self._chat(f"Out of your {name_of(worn.worn['bag'][1])} into your backpack: {said}.")
            self._tell_once(SAY_OUT, SAY_OUT)            # one look brings one stack when room is short: not a line for each
        return out

    def take_back(self, worn, slot: int, spare: int = 0, count: float | None = None, new: bool = True) -> float:
        """From this slot of the extra bag into the backpack, as much as fits (`new` False: only onto what is there; `spare`: so many
        slots of the backpack are left free, which nobody asks for any more). -> how many. A new
        thing of the game each time (give.py): what lies in the extra bag has a number of the server's only, and a ledger that names it would show an empty slot.
        `self.why` says afterwards why nothing came (reason()), for /gear take."""
        from . import gear, give, pickup
        from .item_moves import most
        bag, giver, pouch = self.world.bag, self.giver, worn.pouch()
        _, key, there = pouch.slots[slot]
        want = there if count is None else max(0.0, min(float(count), there))
        high = float(most(key))
        onto = sum(max(0.0, high - n) for _, k, n in bag.slots.values() if k == key)
        free = max(0, int(bag.kind["slot_count"]) - len(bag.slots) - len(giver.waiting) - spare) if new else 0
        self.why = BACKPACK_FULL if want > 0 else "nothing of it is to be moved"       # no free slot, no stack of it with room
        for n in dict.fromkeys(min(want, float(math.floor(part))) for part in (onto + free * high, onto)):
            if n <= 0:
                continue
            kept, first = gear.taken(pouch, {slot: n}), len(giver.waiting)
            try:
                with pickup.quietly():                   # it is no find
                    give.Giver.give(giver, key, n)       # past the hooks: it must not go straight back into the extra bag
            except ValueError as ex:
                if not full(ex):
                    raise
                self._refused, self.why = self.world.clock, reason(ex)
                continue                                 # no room in the messages for a new thing; onto a stack it needs none
            gear.give_back(giver, first, kept)
            if n >= there:
                del pouch.slots[slot]
                pouch.locked.discard(slot)
            else:
                pouch.slots[slot] = (*pouch.slots[slot][:2], there - n)
            if all(row[1] != key for row in pouch.slots.values()):
                pouch.by_hand.discard(key)
            worn._told()
            self.why = ""
            return n
        return 0.0

    # -- saving --
    def dump(self) -> list:
        return [list(row) for row in self.waits]

    def load(self, saved) -> None:
        for row in saved if isinstance(saved, list) else ():
            if isinstance(row, (list, tuple)) and len(row) == 3 and isinstance(row[0], str) and type(row[1]) in (int, float) and row[1] > 0:
                self.waits.append([row[0], float(row[1]), row[2] if isinstance(row[2], dict) else None])
        self._lasting_look()


class Feet:
    """Stands in the place of give.Giver for one caller: it never says "no room", the rest lies at the feet."""

    def __init__(self, over: Overflow) -> None:
        self.over = over

    def __getattr__(self, name: str):
        return getattr(self.over.giver, name)

    def give(self, name: str, count: float) -> str:
        from . import inventory, item_catalog
        into, down = self.over.give(name, count)
        if not down:
            return f"Given: {count:g} {name}"
        key = item_catalog.find(name, inventory.ITEMS) or name
        shown = item_catalog.rows().get(key, {}).get("name") or key
        return f"Given: {count:g} {shown} ({down:g} at your feet)"

    def try_give(self, name: str, count: float) -> str:
        try:
            return self.give(name, count)
        except Exception as ex:  # noqa: BLE001 - as give.Giver.try_give
            return f"Not given: {ex}"


def _callers(server) -> list:
    """The parts whose `giver` puts what the world gives into the backpack, and that lose it, keep it or leave it when it is full."""
    game = getattr(server, "gameplay", None)
    return [part for part in (getattr(server, "gather", None), getattr(server, "beach", None), getattr(server, "rewards", None),
                              getattr(game, "harvest", None)) if part is not None and hasattr(part, "giver")]


def _fish(over: Overflow):
    def give(go, key: str, count: float):
        """fishing.Fishing.give -> the number of the new thing. What does not fit went to the ground whole, with a line in the chat."""
        try:
            return go(key, count)
        except ValueError as ex:
            if not full(ex) or not over.here():
                raise
        over.give(key, count)
        return None
    return give


def _hand_over(over: Overflow):
    def hand_over(go, items: dict, keep: bool = False) -> str:
        """trade.Trade.hand_over: as much as fits goes in, where before a heap that did not fit went to the feet whole."""
        if not over.here():
            return go(items, keep)
        if keep:                                         # its refusals are what the caller asks for: they stay
            said = go(items, keep)
            if "lies at your feet" in str(said):
                over.tell()
            return said
        from .trade import pieces
        left, other = {}, {}
        for key, count in items.items():
            if count <= 0:
                continue
            try:
                down = over.give(key, count)[1]
            except Exception as ex:  # noqa: BLE001 - not a question of room: as before
                log.info("[FULL] %g %s: %s", count, key, ex)
                other[key] = count
                continue
            if down:
                left[key] = down
        said = "" if not left else f"No room for {', '.join(pieces(n, k) for k, n in left.items())}: it lies at your feet."
        return " ".join(s for s in (said, go(other, keep) if other else "") if s)
    return hand_over


def _then_bag(over: Overflow):
    def give(go, name: str, count: float) -> str:
        """As much as fits into the backpack, the rest into the worn extra bag when it takes this thing; else "no room" as ever."""
        try:
            return go(name, count)
        except ValueError as ex:
            if not full(ex) or not over.here():
                raise
            why = last = ex
        from . import equipment, extra_count, inventory, item_catalog, pickup, purse
        from .item_moves import most
        from .trade import name_of
        worn = equipment.now()
        pouch = worn.pouch() if worn is not None else None
        key = item_catalog.meant(name, inventory.ITEMS) if pouch is not None else None
        if key is None or not pouch.accepts(key) or key in purse.MONEY_ITEMS or not extra_count.by_itself(key):
            raise why
        count, high = float(count), float(most(key))
        slots = [(slot, row) for slot in range(int(pouch.kind["slot_count"])) if (row := pouch.slots.get(slot)) is None or row[1] == key]
        room = sum(high - row[2] if row else high for _, row in slots)
        used = {r[0] for r in over.world.bag.slots.values()} | {r[0] for r in pouch.slots.values()} | {r[0] for r in worn.worn.values()}
        for part in over._most_that_fits(key):           # what the backpack still takes, the largest part first; none at the last
            part = min(float(math.floor(part)), count)
            if part >= count or count - part > room:
                continue
            left, plan = count - part, []
            for slot, row in sorted(slots, key=lambda s: s[1] is None):   # first onto what is there
                n = min(left, high - (row[2] if row else 0.0))
                if n > 0:
                    plan.append((slot, row, n))
                    left -= n
            numbers = {slot: next((n for n in over.giver._numbers if n not in used), None) for slot, row, _ in plan if row is None}
            taken = [n for n in numbers.values() if n is not None]
            if len(taken) < len(numbers):
                over.giver._numbers.put_back(taken)
                continue
            try:                                         # raises before anything was put into the bag
                if part:
                    go(key, part)
                break
            except ValueError as ex:
                over.giver._numbers.put_back(taken)
                if not full(ex):
                    raise
                last = ex                                # why not even this much: the backpack, or the messages
        else:
            raise why
        for slot, row, n in plan:
            pouch.slots[slot] = (row[0] if row else numbers[slot], key, (row[2] if row else 0.0) + n)
        worn._told()
        log.info("[FULL] %g %s into the extra bag: %s", count - part, key, last)
        pickup.came(over.world, key, count - part, 0, True)      # the game's notice and sound, as for all that comes in
        shown = item_catalog.rows().get(key, {}).get("name") or key
        said = over.hidden(shown, worn.worn["bag"][1], last, key not in pouch.by_hand)
        return f"Given: {count:g} {shown} ({count - part:g} in your {name_of(worn.worn['bag'][1])}: {said})"
    return give


def now() -> Overflow | None:
    return _now if _now is not None and _now.here() else None


def of(server) -> Overflow | None:
    """The one of this join, made when it is first asked for. None: there is no backpack."""
    global _now
    if _now is not None and _now.server is server and _now.world is getattr(server, "world", None) \
            and _now.giver is getattr(server, "giver", None):
        return _now
    if getattr(server, "world", None) is None or getattr(server, "giver", None) is None or server.world.bag is None:
        return None
    _now = Overflow(server)
    from . import progress_save
    progress_save.keep(progress_save.character_register(server), PART, _now.dump, _now.load)
    return _now


def joined(server) -> Overflow | None:
    """HOOK: ds/server.py, _join_windows, after storage, stations and salvage. Never raises."""
    global _now
    _now = None
    try:
        for part in _callers(server):                    # a world that is kept: the part of the join before
            if isinstance(part.giver, Feet):
                part.giver = server.giver
        said = words()
        if not said:
            return None
        over = of(server)
        if over is None:
            return None
        from . import equipment, hooks
        if "feet" in said:
            for part in _callers(server):
                part.giver = Feet(over)
            if getattr(server, "fishing", None) is not None:
                hooks.on(server.fishing, "give").add(_fish(over), order=50, name="overflow", kind="around", replace=True)
            if getattr(server, "trade", None) is not None:
                hooks.on(server.trade, "hand_over").add(_hand_over(over), order=50, name="overflow", kind="around", replace=True)
        if "bag" in said:
            hooks.on(server.giver, "give").add(_then_bag(over), order=10, name="overflow", kind="around", replace=True)
            server.world.at(server.world.clock + BACK_AFTER, over.look_back)
        worn = equipment.now()
        if worn is not None:                             # /gear take: with a thing of the game for it (take_back)
            def bring(slot: int, count) -> float:
                if not over.here():
                    return 0.0
                n = over.take_back(worn, slot, count=count)
                if not n and over.why:                   # which of the two was full: the answer of /gear take says it
                    raise equipment.Refused(f"{over.why}. It stays in the extra bag")
                return n
            worn.bring = bring
        log.info("[FULL] on: %s", ", ".join(sorted(said)))
        return over
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[FULL] left out: %s: %s", type(ex).__name__, ex)
        return None
