"""The death coffin: the game's own look and rules for the box of lost_gear.py (25 December 2026, swarm 12 worker 7).

lost_gear.py (ALTA_LOST_GEAR) takes what a death costs, keeps it in the character's file and draws a sack. This file
changes how that box LOOKS and how it is OPENED, one switch for each step. All are off: then lost_gear.py makes its own
LostGear, this file makes nothing, and every byte is as before (tests/test_coffin.py).

  ALTA_COFFIN_MODEL=1    the box is drawn as the game's coffin (SM_Gameplay_Coffin_A), turned as the player looked when he died, in place of the sack. Needs ALTA_LOST_GEAR.
  ALTA_COFFIN_PROMPT=1   the button of the box has the game's own words for a death box (DR_DeathBox.InteractPrompt), 4 s of holding with ALTA_F_HOLD=1. Needs ALTA_PROMPTS and ALTA_LOST_GEAR.
  ALTA_COFFIN_WINDOW=1   F at the box opens the game's loot window (loot_window.py) in place of the list of lost_gear.py; with ALTA_LOOT_WINDOW=1 the first F gives all at once, as the game does, and says so on the HUD while the server's messages are off. Needs ALTA_LOOT and ALTA_LOST_GEAR.
  ALTA_COFFIN_SOUNDS=1   F at the box plays the game's coffin sound (AAE_Obj_Coffin_Open_End) at the box. Needs ALTA_SOUNDS and ALTA_LOST_GEAR.
  ALTA_COFFIN_MARKS=1    every box has its mark on the map and the compass, not only the newest (three at most). Needs ALTA_MAP_MARKS and ALTA_LOST_GEAR.
  ALTA_COFFIN_ABANDON=1  a box that is given up stays where it lies, without a mark, until its time is over, as in the game; without it the box goes at once. Needs ALTA_LOST_GEAR.

READ (emulator_out/swarm4/game-side/reader/out/DR_DeathBox.txt, script 4503, and DR_HealthDeathReive_Common.txt):
- One box for each death, made 0.8 s after the body is hidden, at DeathTransform: where the body lay and how it was turned.
- Its mesh is /Game/Alta/Gameplay/WorldObjects/DeathBag/SM_Gameplay_Coffin_A with a name plate (SM_Gameplay_Coffin_A1).
- Only the owner opens it: F held for 4 s (ResetOnRelease). The owner's FIRST time gives everything at once
  (ReceiveContainer; HasBeenLootedByOwner is then true and saved); what found no room is shown in the loot window, and
  every later time shows the window.
- When the 4 s are over a DR_OutroSound with AAE_Obj_Coffin_Open_End is made at the box (action 61). While F is held
  AAE_Obj_Coffin_Open_Start and the loop AAE_Obj_Coffin_Open_Lp play.
- Abandon: Owner = none, LootableByOthers = true. The box is NOT destroyed: it loses its marks and anyone may open it.
- Marks: every box has a map annotation ("DR_DeathBox.MapAnnotation.Title"), a compass annotation and a sign in the world.
- Duration 86400 s; then it is destroyed with what is in it. An empty box is destroyed.

HOW IT IS SENT. Script 4503 itself was never sent to a game (72 branch bits, six components): it is NOT sent here.
The coffin is the mesh alone, in the form the sack has (script 36, loot.placed), with an announced number for the mesh
(21400, producer.ANNOUNCED): the form camp_chests.py uses for its stands. NOT SEEN drawn in a game yet, so off.
THE ROOM. An announced number is in EVERY message. Its bits are taken off the room of the messages (world.room_bits) once
for each JOIN, because ds/server.py sets the room anew at every join (Coffins._count). MEASURED: the mesh 85 bits. The
texts of ALTA_COFFIN_PROMPT are not in the game's dictionary either: prompts.py announces them with its own numbers (13450
to 13499) and never takes one out again, so they are told when the box is drawn and counted in the same moment: 629 bits
for the three ("Content", the button's word, the box's name). The mesh's number is forgotten at the next join (swept).
The two texts of the death box stay announced for as long as the server runs: every later join counts them (534 bits)
from its start, whatever the switches say then (maker, Coffins.__init__).
NO ROOM (Coffins._afford). A number is told only when the box still has room in the messages with it. Where the place is
too full the box comes with less, in this order: the coffin with its own words, the coffin with the sack's words, the
sack. Never no box at all where lost_gear.py's sack would have had room: a box that is not drawn cannot be found.
The window is loot_window.py as it is (SEEN, run 184514); nothing new is sent for it. The sound goes the way of all
sounds (sound.py, the game's own DR_OutroSound). The marks are more of the mark lost_gear.py's newest box has.

NOTHING IS LOST OR DOUBLED. The rows of lost_gear.py in the character's file stay the ONE place where the things are.
For the window a row stands in loot.py's list as a CoffinBox whose `holds` writes every taking through to the row in
the same call as the purse or the backpack gets it. local_world.py does not save a CoffinBox (of_death), a kept world
drops its thing at the end of the join (thing.join), and this file throws stale ones out at the next join.

OURS: the place is the player's own place as lost_gear.py takes it; the turn is where he LOOKED at his last input (the
server does not know the body's turn). The name of the window is "Lost Gear" (WIKI); the game's own is a text with the
owner's name in it, whose English words are not known. Two stacks of the same thing (two worn guns) are shown one after
the other. A box that was given up can still be opened by the one who gave it up, by nobody else: each player's boxes
are his own here."""
from __future__ import annotations

import logging
import math
from dataclasses import replace

from .. import switches
from . import loot, lost_gear

log = logging.getLogger("ds.coffin")

MODEL, PROMPT, WINDOW = "ALTA_COFFIN_MODEL", "ALTA_COFFIN_PROMPT", "ALTA_COFFIN_WINDOW"
SOUNDS, MARKS, ABANDON = "ALTA_COFFIN_SOUNDS", "ALTA_COFFIN_MARKS", "ALTA_COFFIN_ABANDON"

MESH = "/Game/Alta/Gameplay/WorldObjects/DeathBag/SM_Gameplay_Coffin_A.SM_Gameplay_Coffin_A"      # READ, DR_DeathBox
MESH_NUMBER = 21400                                      # announced; this worker's numbers are 21400 to 21499
OPENED = "AAE_Obj_Coffin_Open_End"                       # READ, action 61; data/sounds.json has its path
KIND = "coffin"                                          # prompts.KINDS, only with ALTA_COFFIN_PROMPT
WORD = ("GameUI", "DR_DeathBox.InteractPrompt")          # READ, state 21
TITLE = ("Content", "DR_DeathBox.MapAnnotation.Title")   # READ; the box's own name needs the owner's name as an argument
HOLD = 4.0                                               # READ, seconds; counts only with ALTA_F_HOLD=1
NAME = "Lost Gear"                                       # WIKI; the window's title
BACK = "You have your lost gear back"                    # OURS; the HUD, while the server's chat messages are off
MORE_MARKS = 2                                           # OURS: the newest and two more, as many as lost_gear.py draws


def model() -> bool:
    return switches.on(MODEL)


def prompt() -> bool:
    return switches.on(PROMPT)


def window() -> bool:
    return switches.on(WINDOW)


def sounds() -> bool:
    return switches.on(SOUNDS)


def marks() -> bool:
    return switches.on(MARKS)


def abandon() -> bool:
    return switches.on(ABANDON)


def maker(server=None):
    """HOOK lost_gear.joined, once for each join: the class of this join's boxes. lost_gear.py's own while none of the
    switches is on. With the server it first takes away what a join before left of this file's (swept)."""
    made = Coffins if any((model(), prompt(), window(), sounds(), marks(), abandon())) else lost_gear.LostGear
    if server is not None:
        swept(server)
        if made is not Coffins:                          # Coffins counts them itself, with what it tells in its join
            count(server.world, left_texts())
    return made


def swept(server) -> None:
    """What a join before left behind, whatever the switches say now (they may have been changed between two games).
    Nothing is there while no switch of this file was ever on."""
    from . import producer
    if producer.ANNOUNCED.get(MESH_NUMBER) == producer.ds_asset_id(MESH):
        del producer.ANNOUNCED[MESH_NUMBER]              # its coffins went with that join (thing.join); it is told again, and
        #                                                  counted again, when this join draws one: the room is new at every join
    chests = getattr(server, "loot", None)
    for number in [n for n, box in getattr(chests, "boxes", {}).items() if isinstance(box, CoffinBox)]:
        del chests.boxes[number]                         # a kept world: of the join before, its thing went with that join


def bits(number: int, thing) -> int:
    """What one announced number takes in every message. MEASURED alone, with the bit that ends the list: never too few."""
    from . import producer
    said = producer.BitWriter()
    producer.write_announced(said, {number: thing})
    return said.num_bits


def left_texts() -> list:
    """The numbers of the death box's own two texts that prompts.py announces: once told, for as long as the server runs."""
    from . import producer
    return [number for number, text in producer.ANNOUNCED.items() if text in (WORD[1], TITLE[1])]


def count(world, numbers, counted: set | None = None) -> None:
    """Every message says an announced number: its bits go off the room of the messages (world.room_bits). `counted`:
    those that are off the room of this join already; none is taken off twice."""
    from . import producer
    for number in numbers:
        if number not in producer.ANNOUNCED or counted is not None and number in counted:
            continue
        if counted is not None:
            counted.add(number)
        if getattr(world, "room_bits", None) is not None:
            world.room_bits -= bits(number, producer.ANNOUNCED[number])


# --- a row of lost_gear.py as a box of loot.py ---------------------------------------------------------------------------
class Holds(dict):
    """What loot.py and loot_window.py see of a row: {item: how many}, one stack for each kind of thing. Taking from it
    takes from the row itself, in the same call. What is put in (another module may let things be dragged there) becomes
    a stack of the row too: it is kept like the rest, never lost."""

    def __init__(self, box) -> None:
        super().__init__()
        self.box, self.shown = box, {}                   # item -> the stack of the row it stands for
        self.fill()

    def fill(self) -> None:
        """Anew from the row: the first stack of each kind."""
        for key, hold in self.shown.items():             # how worn a thing is that was put in: said beside it (box.extras)
            if not hold[2] and self.box.extras.get(key):
                hold[2].update(self.box.extras[key])
        dict.clear(self)
        self.shown = {}
        for hold in self.box.row["holds"]:
            if hold[0] not in self.shown and hold[1] > 0:
                self.shown[hold[0]] = hold
                dict.__setitem__(self, hold[0], float(hold[1]))
        self.box.extras = {key: dict(hold[2]) for key, hold in self.shown.items() if hold[2]}

    def _out(self, hold) -> None:
        row = self.box.row
        row["holds"][:] = [h for h in row["holds"] if h is not hold]

    def __setitem__(self, key, count) -> None:
        count, row = float(count), self.box.row
        if not math.isfinite(count):
            raise ValueError("not a number of things")
        hold = self.shown.get(key)
        if hold is None:
            if count <= 0:
                return
            hold = self.shown[key] = [str(key), 0.0, dict(self.box.extras.get(key) or {})]
        hold[1] = max(0.0, count)
        if count <= 0:
            self._out(hold)                              # the caller deletes the key next; the row is right already
        elif not any(h is hold for h in row["holds"]):
            row["holds"].append(hold)                    # put in, or back in
        dict.__setitem__(self, key, hold[1])
        self.box.coffins.taken()

    def __delitem__(self, key) -> None:
        self._out(self.shown.pop(key))
        dict.__delitem__(self, key)
        self.box.coffins.taken()

    def pop(self, key, *default):
        if key not in self:
            if default:
                return default[0]
            raise KeyError(key)
        count = self[key]
        del self[key]
        return count

    def popitem(self):
        key = next(reversed(self))
        return key, self.pop(key)

    def clear(self) -> None:
        for key in list(self):
            del self[key]

    def setdefault(self, key, default=0.0):
        if key not in self:
            self[key] = default
        return self.get(key, 0.0)

    def update(self, *more, **named) -> None:
        for key, count in dict(*more, **named).items():
            self[key] = count


class CoffinBox(loot.Box):
    """One row while its box is in the world. `stays`: loot.py never takes it away, Coffins does when the row is empty."""
    of_death = True                                      # local_world.py: not a container of the world (the row is saved)

    def __init__(self, coffins, row: dict) -> None:
        super().__init__(NAME, stays=True)
        self.coffins, self.row = coffins, row
        self.holds = Holds(self)


def _more(saved) -> dict:
    """What this file keeps in a row beside lost_gear.py's own."""
    out = {name: True for name in ("looted", "abandoned") if saved.get(name) is True}
    yaw = saved.get("yaw")
    if isinstance(yaw, (int, float)) and not isinstance(yaw, bool) and math.isfinite(yaw):
        out["yaw"] = float(yaw)
    return out


class Coffins(lost_gear.LostGear):
    """lost_gear.LostGear with the switches of this file. A row may also have "yaw", "looted" and "abandoned"."""

    def __init__(self, server) -> None:
        super().__init__(server)
        self._yaw = 0.0
        self._settling = False
        self._counted: set[int] = set()                  # announced numbers whose bits are off the room of THIS join
        self._count(left_texts())                        # what a join before had told of the button's texts is still said

    # -- saving --
    def load(self, saved) -> None:
        rows, strange = [], []
        for one in (saved or {}).get("boxes", ()):
            try:
                row = lost_gear._row(one)
                row.update(_more(one))
                rows.append(row)
            except Exception as ex:  # noqa: BLE001 - as lost_gear.py: it stays in the file, the others are read
                strange.append(one)
                log.warning("[COFFIN] a box of the file cannot be read, it stays there: %s: %s", type(ex).__name__, ex)
        self.rows, self.strange = rows, strange

    # -- a death --
    def died(self) -> None:
        count = len(self.rows)
        super().died()
        if len(self.rows) > count:
            self.rows[-1]["yaw"] = round(self._yaw, 1)   # saved in this very step, with the purse

    # -- the room of the messages --
    def _count(self, numbers) -> None:
        """Every message says an announced number from now on: its bits go off the room of the messages, once for each
        number in this join. Never for a world: ds/server.py sets world.room_bits anew at every join."""
        count(self.world, numbers, self._counted)

    def mesh_number(self) -> int | None:
        """The announced number of the coffin's mesh, told from the next message on; None when it cannot be told."""
        from . import producer
        thing = producer.ds_asset_id(MESH)
        if producer.ANNOUNCED.setdefault(MESH_NUMBER, thing) != thing:
            log.warning("[COFFIN] number %d means something else: the sack is drawn", MESH_NUMBER)
            return None
        self._count((MESH_NUMBER,))
        return MESH_NUMBER

    def _afford(self, tell, need=None):
        """`tell()` announces numbers and takes their bits off the room of the messages. When the things of the world,
        and the one that is about to come (`need(what tell gave)`: its bits), have no room left after that, all of it is
        taken back -> None. In one call: no message is made in between, so the game never hears of a number that is taken
        back. Else what tell() gave. FOUND 25 December with every switch of run_everything.bat: in a full place (22
        things) the 714 bits of the mesh and the texts were taken first, the box then had no room and was never drawn,
        where lost_gear.py's sack had room: nothing lay where the player died. sim.add_thing asks the same question."""
        from . import producer
        world = self.world
        room = getattr(world, "room_bits", None)
        told, counted = set(producer.ANNOUNCED), set(self._counted)

        def back() -> None:
            for number in [n for n in producer.ANNOUNCED if n not in told]:
                del producer.ANNOUNCED[number]
            self._counted = counted
            if room is not None:
                world.room_bits = room
        try:
            out = tell()
        except Exception:
            back()
            raise
        if room is None or world.room_bits == room:
            return out                                   # no limit, or nothing new is said: nothing to weigh
        if world.used_bits() + (need(out) if need is not None else 0) <= world.thing_room:
            return out
        if not self._full:                               # lost_gear.py tries every second while there is no room at all
            log.info("[COFFIN] the messages have no room for %d more bits beside the box: it is drawn without them",
                     room - world.room_bits)
        back()
        return None

    def _button(self) -> str:
        """The kind of the box's button for prompts.py: the death box's own with ALTA_COFFIN_PROMPT, else the sack's.
        The texts of the death box are not in the game's dictionary: prompts.py announces them and never takes one out
        again. So they are told here, when the box is drawn and not when it is first aimed at, and counted in the same
        moment. "Content" is every button's table: counted too, so that the room is never said to be larger than it is."""
        if not prompt():
            return "sack"
        from . import producer, prompts
        texts = (*WORD, *TITLE)
        numbers = [prompts.number(text) for text in texts]
        self._count(n for n, text in zip(numbers, texts) if n is not None and producer.ANNOUNCED.get(n) == text)
        if None in numbers:
            log.warning("[COFFIN] no number is left for the death box's texts: the button has the sack's words")
            return "sack"
        prompts.KINDS.setdefault(KIND, prompts.Kind(WORD, HOLD, TITLE))
        return KIND

    # -- the box in the world --
    def _chests(self):
        chests = getattr(self.server, "loot", None)
        return chests if chests is not None and chests.giver is not None else None

    def _box(self, number) -> CoffinBox | None:
        box = getattr(getattr(self.server, "loot", None), "boxes", {}).get(number)
        return box if isinstance(box, CoffinBox) else None

    def boxed(self) -> bool:
        """F goes through loot.py. Not with ALTA_MONEY_ITEMS=slot: the cash of a row is purse money, never a thing in a slot."""
        from . import purse
        return window() and self._chests() is not None and not purse.keeps_slots()

    def _spawn(self, row: dict):
        from . import prompts
        spawn = super()._spawn(row)
        if not model():
            return spawn

        def coffin(words: bool):
            number = self.mesh_number()
            if number is None:
                return spawn                             # said in the log; the sack needs no number
            made = loot._spawn(loot.BAG_CARRIER, loot.placed(number), tuple(row["place"]), float(row.get("yaw", 0.0)))
            if prompts.on():                             # this mesh is no sack to prompts.py: its button is said here
                made = replace(made, ds=dict(made.ds, prompt=(self._button() if words else "sack", None, None)))
            return made
        try:                                             # the coffin with its own words; with the sack's; the sack itself
            for words in ((True, False) if prompts.on() and prompt() else (False,)):
                made = self._afford(lambda: coffin(words), self.world.bits_of)
                if made is not None:
                    return made
        except Exception as ex:  # noqa: BLE001 - then the sack: a box that is not drawn cannot be found
            log.warning("[COFFIN] the coffin cannot be made, the sack is drawn: %s: %s", type(ex).__name__, ex)
        return spawn

    def _draw(self) -> None:
        before = set(self.things)
        super()._draw()
        for number in [n for n in self.things if n not in before]:
            self._drawn(number, self.things[number])
        boxed = self.boxed()
        for number, row in self.things.items():          # also when the switch changed while it lay there (/try)
            box = self._box(number)
            if box is None and boxed and number in self.world.things:
                self.server.loot.boxes[number] = CoffinBox(self, row)
            elif box is not None and not boxed and not box.busy:
                del self.server.loot.boxes[number]
        self._settle()

    def _drawn(self, number: int, row: dict) -> None:
        from . import prompts
        if not (prompts.on() and prompt()):
            return
        kind = self._afford(self._button)                # None: no room for its texts, it keeps the words it came with
        if kind is not None and getattr(prompts.shown(self.world, number), "kind", None) != kind:
            prompts.show(self.world, number, kind)       # the sack came with the sack's words

    def _hide(self, number: int) -> None:
        if self._box(number) is not None:
            del self.server.loot.boxes[number]
        super()._hide(number)

    def taken(self) -> None:
        """HOOK Holds: something left a row. Saved with this step; what is empty goes in the next one."""
        self._changed()
        if not self._settling:
            self._settling = True
            self.world.at(self.world.clock, self._settle_soon)

    def _settle_soon(self) -> None:
        self._settling = False
        if self.here():
            self._settle()

    def _settle(self) -> None:
        """The boxes of loot.py's list are what the rows say: an empty row goes with its box, a box whose row has more
        (a second stack of the same thing) shows it when nobody is at it."""
        chests = getattr(self.server, "loot", None)
        if chests is None:
            return
        for number in [n for n, box in chests.boxes.items() if isinstance(box, CoffinBox) and n not in self.things]:
            del chests.boxes[number]                     # its thing was taken away by a command
        open_ = getattr(chests.window, "box", None)
        for number, row in list(self.things.items()):
            box = self._box(number)
            if box is None:
                continue
            if not row["holds"] and any(r is row for r in self.rows):
                log.info("[COFFIN] the box (entity %d) is empty and goes", number)
                self._gone(row)
            elif not box.busy and box is not open_ and len(box.holds) != len({h[0] for h in row["holds"]}):
                box.holds.fill()

    # -- F --
    def near(self, yaw: float) -> int | None:
        number = super().near(yaw)
        return None if self._box(number) is not None else number     # that one is loot.py's to open

    def feed_input(self, buttons, yaw: float, blocked: bool):
        self._yaw = yaw
        chests = self._chests()
        if (chests is not None and chests.boxes and not self._down and not blocked and self.world.player is not None
                and lost_gear.USE.intersection(buttons)):
            number = chests.nearest(yaw)
            box = self._box(number)
            if box is not None and self._pressed(number, box):
                self._down = self._mine = True           # this F was answered here: the others do not get it
                return [b for b in buttons if b not in lost_gear.USE]
        return super().feed_input(buttons, yaw, blocked)

    def _pressed(self, number: int, box: CoffinBox) -> bool:
        """F at a box of loot.py's list. -> it was answered here (all at once); False: loot.py opens it now."""
        from . import loot_window
        row = box.row
        first = not row.get("looted") and not row.get("abandoned")
        if not row.get("looted"):
            row["looted"] = True                         # READ: HasBeenLootedByOwner, saved
            self._changed()
        self._hear(number)
        if not (first and loot_window.level() == "game"):
            return False
        log.info("[COFFIN] the box (entity %d) is opened the first time: all of it at once", number)
        told = self.take(row)                            # READ: ReceiveContainer; what finds no room is in the window next time
        if told:
            self.say(told)
            self._back(told)
        return True

    def _back(self, told: str) -> None:
        """Everything came at once and no window showed it (only the first F of ALTA_COFFIN_WINDOW, above): with the
        server's messages off the HUD says so, unless chat.py has a line of its own for what was said."""
        try:
            from . import chat, hud_status
            if told.startswith("You have back") and not chat.messages_on() and chat.hint_for(told) is None:
                hud_status.hint(BACK)                    # one text for all: a text on the HUD keeps its number for good
        except Exception as ex:  # noqa: BLE001 - the player comes first
            log.warning("[COFFIN] not told on the HUD: %s: %s", type(ex).__name__, ex)

    def open(self, number: int) -> None:
        self._hear(number)
        super().open(number)

    def _hear(self, number: int) -> None:
        thing = self.world.things.get(number)
        if sounds() and thing is not None:
            from . import sound
            sound.play(self.world, OPENED, tuple(thing.place))

    def take(self, row: dict, only: list | None = None) -> str:
        try:
            return super().take(row, only)
        finally:
            for number, shown in self.things.items():
                box = self._box(number)
                if shown is row and box is not None and not box.busy:
                    box.holds.fill()

    def give_up(self, row: dict) -> str:
        if not abandon():
            return super().give_up(row)
        if not any(r is row for r in self.rows):
            raise ValueError("it is gone")
        row["abandoned"] = True                          # READ Proxy5: it is not destroyed, it loses its marks
        self._changed()
        log.info("[COFFIN] given up, it lies there until its time is over: %s", ", ".join(map(lost_gear._words, row["holds"])))
        return "You gave it up. It lies there without a mark until its time is over."

    # -- the marks --
    def more_marks(self, first) -> list:
        """HOOK waymarks.Waymarks.wanted: [(name, place)] of the boxes beside `first`, the one it marks itself."""
        if not marks() or first is None:
            return []
        rows = [row for row in reversed(self.rows) if row is not first and row is not self.fresh and not row.get("abandoned")]
        return [(f"gear{n}", tuple(row["place"])) for n, row in enumerate(rows[:MORE_MARKS], 2)]

    # -- what the player is told --
    def say(self, text: str) -> None:
        """As lost_gear.py says it; only ALTA_COFFIN_MODEL changes a word, for what lies there is no sack then."""
        super().say(text.replace("in a sack", "in a coffin") if model() else text)


# --- the command -----------------------------------------------------------------------------------------------------------
def command(server, rest: str) -> str:
    """/lostgear: where the boxes lie; `abandon` gives the nearest one up, asked twice. ValueError: why not."""
    from .outposts import far, way
    made = getattr(server, lost_gear.PART, None)
    if made is None:
        raise ValueError("a death costs nothing here (ALTA_LOST_GEAR=1)")
    player = server.world.player
    if player is None:
        raise ValueError("you are not in the world yet")
    here, words = tuple(player.position[:2]), rest.split()
    rows = sorted((r for r in made.rows if r is not made.fresh), key=lambda r: math.dist(here, r["place"][:2]))
    fresh = made.fresh if any(r is made.fresh for r in made.rows) else None      # taken by this death, not drawn before he is up
    coming = fresh and f"This death cost you {', '.join(map(lost_gear._words, fresh['holds']))}: it will lie where you died once you are up again."

    def told(row) -> str:
        hours = int(row["left"] // 3600)
        return (f"{far(here, row['place'])} to the {way(here, row['place'])}: {', '.join(map(lost_gear._words, row['holds']))}, "
                + (f"{hours} more hours" if hours > 1 else "less than 2 hours")
                + (", given up" if row.get("abandoned") else ""))
    if not words:
        if not rows:
            return coming or "Nothing of yours lies anywhere: no death has cost you anything."
        return f"{len(rows)} box(es) of lost gear. " + "; ".join(map(told, rows)) + "." + (f" {coming}" if coming else "")
    if words[0] != "abandon" or words[1:] not in ([], ["yes"]):
        raise ValueError("Say /lostgear, or /lostgear abandon.")
    mine = [r for r in rows if not r.get("abandoned")]
    if not mine:
        raise ValueError("The box of this death does not lie there yet: stand up first." if fresh else "No box of yours lies anywhere.")
    if not words[1:]:
        return f"Give up the box {told(mine[0])}? It cannot be undone. Then type /lostgear abandon yes"
    return made.give_up(mine[0])
