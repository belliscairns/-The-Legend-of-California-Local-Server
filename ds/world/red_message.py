"""The red line under the compass: "OUT OF AMMO", "YOU DON'T HAVE PERMISSION TO DO THAT".

THE CONTRACT for everybody else: `red_message.say("Out of ammo")` -> True when the player will see it. Never raises. One text
again within a second is told once. Which refusal gets which words: red_texts.py.

  ALTA_RED_MESSAGES=1     what the server refuses is told on the HUD (heard(), refused()). Without it only say() itself speaks
  ALTA_RED_LINE           how a text is shown. Not set: the short banner of hud_status.py (its form was SEEN). NEVER SEEN yet:
      =root               script 659 stands on the body with its two places for lines, and says nothing; texts are still banners
      =line               a text whose key is a word of the game's dictionary is the game's own red line; the others are banners
      =own (also 1)       every text is a red line, our own words too
  ALTA_RED_LINE_TEST=8    so many seconds after the join the line "you have no permission" comes, and 5 s later "Out of ammo"
  ALTA_SMALL_LINES=1      needs ALTA_RED_LINE=own. What the server still says in the middle of the screen with the game's big message ("Learned:
                          Iron Arrows", "Log split into wood", a challenge done, hud_status.py) is a small line under the compass too. READ: no
                          script of the game plays the big message for such things, only the hot zone of the fights between players does
                          (DR_PvPHotzone); they all go through PlaySystemMessage. The form is the line's (SEEN). NEVER SEEN: four of the types
                          in it (banner_rules.KINDS), and a line in the place SystemMsgContainer_Main, where the game puts three of them
  ALTA_LINE_TIMES=1       NEVER SEEN. needs ALTA_SMALL_LINES. Such a text stays as long as hud_status.py says (a hint 2.5 to 6 s) and not the 8 s
                          of every line. READ: StyleOverride of the message, TimeToShow (record 684, member 3); the game itself sends 6 in it for
                          a friend who comes or goes (DR_Component_FriendLoginNotify)

THE BANNER lies behind the open windows (SEEN, run 20261224-121039), and many refusals come from a click in one. So a text waits
until they are closed, HOLD seconds at most, the newest only. With =own nothing of this file is a banner any more: what finds no room waits
the same HOLD seconds for room. MEASURED in run 20261226-232043: 40 of the 125 lines had "no room" and stood in the middle of the screen, huge.

THE GAME'S LINE. READ reader/out/DR_SystemMessageHandler.txt: script 659 on the body. State [0] is what others call; under it [1]
and [3] find the HUD's children SystemMsgContainer_Main and _Critical and write their handles into the variables 12 and 13; [2]
"for each" of SystemMsgArray (variable 9) runs one copy of the part RootScript_1_EachMessage. A copy draws WBP_UISystemMsg with
Text: msg.Text, in the critical place when the type has EmphasizeDuplicates: Error_PlayerInput has, and that is the red one.
MEASURED (data/script_state.json): 659 as Simulated: 17 bits, 16 members; the part is number 994: 4 bits, 3 members, 0 = msg.
READ (global_types.json, both lists): STU_SystemMsg is record 681: Text, ServerText, Type, StyleOverride, ID and four more.
READ in the game's exe, 1472c9190 (24 December): what a "for each" of RECORDS is told of its copies. For each a 1, the
difference of the instance numbers (146f1e930), a 1 "the value changed", then the record as a generic delta. It is the form of the
money lines (1472c86f0, SEEN) with a record where the asset is, and as there nothing in it goes by numbers: an asset is its 8 raw
bytes, a string is 'Str ', a 1, its length (148360970) and 16 bits for each letter. READ 1476a4c90: the game compares the value in
that list with those of the array, so both name the same text, type and ID.
READ: the widget goes after SystemMsgTimeToShow = 8 seconds. The sound of a line is an action of the script, which the server does not
send: there is none.
ONE LINE COMES ONCE. READ, the copy's state [2] and action 9: when its widget is gone the game says OnRemove, and the message leaves
SystemMsgArray. The server did not listen, so the game drew it again. MEASURED, the same run: a second line pushes the first out of its
place, the server still named the first, so the game drew it anew and it was pushed out again, up to 17 times in 8 s (measured again on
28 December: it is the older one that goes each time, see below); and a line alone came a second time, because 8.5 s is longer than 8.
READ, the same script: a text of the same type that stands there already is no new message, only made to pulse (EmphasizeArray, which is
not sent).
WHAT IS DRAWN MOSTLY STAYS. No rule without exception: this is what one run showed, and why is not known. MEASURED, the same run, sent.*.jsonl
beside the game's OnRemove (sent.*.jsonl has 42 lines; measured again on 28 December). Nine of them the server named for a short time only,
because the same words came anew:
  FOR   five said OnRemove 8.03 to 8.05 s after their first word, though the server had dropped them after 1.0 to 1.7 s (instance 1941 sent at
        23:24:12.7, 1942 at 23:37:05.6, 1950 at 23:39:27.0, 1953 at 23:40:58.8, 1971 at 23:47:58.1). They were not taken off the screen, and the
        next line did not push them away.
  NOT   three never said OnRemove at all (1942 sent at 23:24:14.170, 1943 at 23:24:15.269, 1968 at 23:28:21.396; named 1.1 to 1.6 s). When their
        widget went, and whether they ever had one, the log does not tell.
  NOT   1949 (sent at 23:39:23.6, named 3.4 s) said it 10.15 s after its first word: longer than 8 s. It was the newer of two (see below).
  NOT   one more, 1948, was named its whole 8.5 s and then no more, from 23:39:25.871. It said OnRemove at 23:39:28.279: 2.4 s later and 0.23 s
        after 1951 was sent, as if the new line had pushed it out though the server named it no more.
Of a line that is still named the game says OnRemove 0.27 to 0.31 s after a new one comes (seven of them); it is the older of the two that goes,
again and again while it is named (up to 17 times), and the newer one says OnRemove once, 7.6 to 8.0 s after the server stopped naming the
older one (1949, 1966, 1969, 1975, 1978, 1980).
WHAT THE CODE MAKES OF IT. It has no way to take a line off the screen at once. One that is of no use any more goes on being named, so that the
next one pushes it out (over()). A line that nothing pushes is named until EARLY before its end only: mostly it stays without that, and the game
cannot draw it a second time when the server's answer to OnRemove comes too late. By the cases under NOT it may go up to EARLY sooner, or
when the next line comes. In a run of the game an OnRemove that is early or missing after the server stopped naming a line is therefore no
fault: the server takes the line for gone LATE after its time (_end) whether the game said so or not.
A LINE THAT GIVES WAY (OURS; say(..., soft=True), challenges.py's metres of a kill). INFERRED: two lines that come in one moment in the same
place are both drawn, and the older is pushed out after about 0.3 s, so it only flashes. That is taken from the lines above, which came
0.25 s or more apart (the nearest pair of that run, 1974 and 1975: 0.254 s); two lines in ONE message were never measured in a game.
The test's stand-in for the screen does it so. A soft line is dropped instead, before the game hears of it, when another line for the same
place comes before the next message to the game is written; the log says so. Once it was written into a message it is a line like every
other. Only this one way: a line that was told BEFORE the soft one in that place is pushed out by the soft one, as by any new line
(challenges.py says what that means for the metres). Nothing new is sent for it: one line less."""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.red_message")

EVENTS, SWITCH, TEST = "ALTA_RED_MESSAGES", "ALTA_RED_LINE", "ALTA_RED_LINE_TEST"
SMALL, TIMES = "ALTA_SMALL_LINES", "ALTA_LINE_TIMES"
LEVELS = ("root", "line", "own")
AGAIN, HOLD, LOOK = 1.0, 6.0, 0.25                       # seconds: one text is told once in; a banner waits for the windows; looks
SHOWS, MOST = 8.0, 2                                     # READ SystemMsgTimeToShow; how many lines are named at once (OURS)
EARLY, LATE = 1.0, 1.0                                   # OURS: named until so long before its end; taken for gone so long after it
# --- announced numbers, project-status/05-entity-sync/ANNOUNCING_NUMBERS.md: 20000 to 20049 (pickup.py has 20050 to 20099) ---
FILE_NUMBER, FILE = 20000, "Content"
FIRST, LAST = 20001, 20049
MORE_FIRST, MORE_LAST = 30000, 31999                     # and then these: a target dummy alone has a new text for every number it says
# With many features on, a line that matters is not pushed off by the next two that do not (OURS; words of ALTA_SWIM and ALTA_BODY only)
MATTERS = ("You are running out of breath", "You are drowning", "Brought down by ", "Killed by ")
# --- the game's scripts ---
HUD, ROOT, EACH = 279, 659, 994
ROOT_BITS, ROOT_MEMBERS, ROOT_NODES = 17, 16, 20 + 14
EACH_BITS, EACH_MEMBERS = 4, 3
IN_BIT, MAIN_BIT, CRITICAL_BIT = 1 << 2, 1 << 3, 1 << 5
MAIN_STATE, EACH_STATE, CRITICAL_STATE = 1, 2, 3
MESSAGES, MAIN_PLACE, CRITICAL_PLACE = 9, 12, 13         # members of 659
LINKED, MSG, INDEX = 1, 0, 1                             # of a copy: its first bit, two members
RECORD, RECORD_MEMBERS, R_TEXT, R_TYPE, R_STYLE, R_ID = 681, 9, 0, 2, 3, 4
STYLE, STYLE_MEMBERS, TIME_TO_SHOW = 684, 4, 3           # STU_SystemMsgStyle, READ global_types.json, both lists
ERROR = 1468                                             # STUI_ESystemMsgType_Error_PlayerInput
DRAWS, REMOVED = 2, "OnRemove"                           # of a copy: the state with its widget, and what that says when it is gone
# A general line, and the end of the exact one that tells the same thing (gear.py): one fault is told once
GENERAL = {"What you were using is broken": " is broken: repair it"}
ON_BODY, ONE_FIRST, ONE_LAST = 1940, 1941, 1989          # instance numbers: above learn_window.py (1932), below the tips (2000)

_numbers: dict[str, int] = {}                            # text -> its announced number, for as long as the server runs
_now = None                                              # the Red of the newest join


def on() -> bool:
    return switches.on(EVENTS)


def level() -> str:
    text = switches.text(SWITCH).strip().lower()
    return "own" if text in ("1", "on", "yes", "true") else text if text in LEVELS else ""


# --- texts ---------------------------------------------------------------------------------------------------------
def number_for(text: str, more: bool = False) -> int | None:
    """Our number for this text, announced from now on. A text keeps its number for good; None when all are used up."""
    from . import producer
    if text not in _numbers:
        given = set(_numbers.values())
        free = next((n for n in (*range(FIRST, LAST + 1), *(range(MORE_FIRST, MORE_LAST + 1) if more else ()))
                     if n not in given and n not in producer.ANNOUNCED), None)
        if free is None:
            return None
        _numbers[text] = free
    number = _numbers[text]
    return number if producer.ANNOUNCED.setdefault(number, text) == text else None


class _Raw:
    """A string as its letters: only inside the list of copies, where nothing goes by numbers."""

    def __init__(self, text: str) -> None:
        self.text = text

    def write_delta(self, p) -> int:
        from .producer import TAG_STR
        p.write_bits(TAG_STR, 32)
        p.write_bit(1)                                   # there is a text
        if len(self.text) > 255:
            raise ValueError("a text is too long")
        p.write_bit(0)                                   # 148360970: 8 bits of length
        p.write_bits(len(self.text), 8)
        for c in self.text:
            p.write_bits(ord(c), 16)
        return 0


class _RawAsset:
    def __init__(self, netid: int) -> None:
        self.netid = netid

    def write_delta(self, p) -> int:
        from . import sim
        from .inventory import TAG_DSAS, Asker
        q = Asker(p)
        q.yes(TAG_DSAS)
        raw = sim.ADIC_RECORDS[self.netid]
        p.write_bits(raw & 0xFFFFFFFF, 32)
        p.write_bits(raw >> 32, 32)
        return q.noes


class _TextValue:
    """Alta::FDSText member by member: FileId (left empty for words of our own, OWNER-seen in the shop's rows), StringKey, and
    IsFormattedString, never set."""

    def __init__(self, file, key) -> None:
        self.file, self.key = file, key

    def write_delta(self, p) -> int:
        from .inventory import Asker
        q = Asker(p)
        q.value(self.file)
        q.value(self.key)
        q.no()
        return q.noes


class Line:
    """One message: the game's own key (`key`, `number` in its dictionary) or a text of ours by its announced number.
    `kind`: its type, None: by its text. `gone`: called when it goes before its owner (hud_status.py) is done with it. `stay`: seconds of
    its own (ALTA_LINE_TIMES), None: the game's 8. `named`: the server says it; without that it only stands on the screen still.
    `over`: its owner is done with it. `sent`: the game was told of it. `soft`: it gives way to a line that comes AFTER it in the same
    moment for the same place; a line told before it does not win (see the top)."""

    def __init__(self, text: str, key: str, number: int, one: int, instance: int, kind: int | None = None, gone=None,
                 stay: float | None = None) -> None:
        self.text, self.key, self.number = text, key, number
        self.one, self.instance = one, instance
        self.kind, self.gone, self.stay = kind, gone, stay
        self.named, self.over = True, False
        self.sent = False                                # it was written into a message to the game at least once (with_parts)
        self.soft = False

    def type(self) -> int:
        from . import banner_rules                       # ALTA_CALM_LINES: good news is not red
        return self.kind or banner_rules.type_of(self.text, ERROR)

    def record(self, raw: bool):
        from .inventory import AssetRef, Optional_, StructOf
        from .producer import Text
        if raw:
            text = _TextValue(_Raw(FILE), _Raw(self.key)) if self.key else _TextValue(None, _Raw(self.text))
        else:
            text = _TextValue(Text(FILE_NUMBER) if self.key else None, Text(self.number))
        kind = self.type()
        values = {R_TEXT: text, R_TYPE: _RawAsset(kind) if raw else AssetRef(kind), R_ID: float(self.one)}
        if self.stay:
            values[R_STYLE] = StructOf(STYLE, STYLE_MEMBERS, {TIME_TO_SHOW: Optional_(float(self.stay))})
        return StructOf(RECORD, RECORD_MEMBERS, values)

    def announced(self) -> bool:
        from . import producer
        return producer.ANNOUNCED.get(FILE_NUMBER) == FILE if self.key else producer.ANNOUNCED.get(self.number) == self.text


def record_copies(lines: list):
    """What the "for each record" state is told about its copies (READ 1472c9190, see the top)."""
    from .inventory import Asker, _write_count_delta
    from .producer import BitWriter
    w, before = BitWriter(), 0
    for line in lines:
        w.write_bit(1)                                   # one more
        _write_count_delta(w, line.instance - before)    # READ 146f1e930: above 255 there are 32 bits, not 16 (tip_widget.py, SEEN)
        before = line.instance
        w.write_bit(1)                                   # the value changed (a generic delta against nothing)
        q = Asker(w)
        q.yes()                                          # the struct round it
        q.yes()                                          # its element 0
        q.value(line.record(raw=True))                   # its member Value
        q.yes()                                          # the end
    w.write_bit(0)
    return w


def fits() -> str:
    """"" when the recorded layouts are what this file was written for; else what is different."""
    from . import producer, sim
    from .hud_status import _kind, _shape
    root, each = _shape(ROOT), _shape(EACH)
    if not root or (root.get("branch_bits"), root.get("var_members")) != (ROOT_BITS, ROOT_MEMBERS) or _kind(root, MESSAGES) != (
            16, "14d401fb8") or {_kind(root, MAIN_PLACE), _kind(root, CRITICAL_PLACE)} != {(12, "14d394fa0")}:
        return f"script {ROOT} has another layout"
    if not each or (each.get("branch_bits"), each.get("var_members")) != (EACH_BITS, EACH_MEMBERS):
        return f"script {EACH} has another layout"
    path = "/Game/Alta/UI/HUD/SystemMessage/DR_SystemMessageHandler.DR_SystemMessageHandler:RootScript_1_EachMessage_Compiled"
    if sim.ADIC_RECORDS[EACH] != producer.ds_asset_id(path) or not isinstance(sim.ADIC_RECORDS[ERROR], int):
        return "the numbers of the dictionary are others"
    return ""


# --- one join ------------------------------------------------------------------------------------------------------
class Red:
    def __init__(self, world, panels, server=None) -> None:
        self.world, self.panels, self.server = world, panels, server
        self._game = getattr(world, "things", None)      # sim.new_game makes a new one: then this join is over
        self.level = level()
        self.lines: list[Line] = []                      # what stands on the screen, as far as the server knows
        self.count = 0                                   # lines made so far: the ID of each, and its instance number
        self.told: dict[str, float] = {}                 # text -> when it was told last
        self.asked: tuple | None = None                  # (text, when): asked for again while it was told a moment ago or stands there
        self.held: tuple | None = None                   # the banner that waits for the windows: (text, seconds, until)
        self.waiting: list[tuple] = []                   # the lines that wait for room, the oldest first: (text, type, until)
        self.looking = False
        self.shown = 0
        why = fits() if self.level else ""
        if why:
            log.warning("[RED] %s is left out: %s", SWITCH, why)
            self.level = ""

    def body(self) -> int:
        return getattr(self.server, "body_entity_id", None) or 3

    def here(self) -> bool:
        return _now is self and getattr(self.world, "things", None) is self._game

    def say(self, text: str, seconds: float, calm: bool = False, soft: bool = False) -> bool:
        from .hud_status import plain
        text, clock = plain(text), self.world.clock
        if not text or not self.here():
            return False
        if clock - self.told.get(text, -AGAIN) < AGAIN - 1e-6:
            return self._again(text)
        from . import banner_rules                       # ALTA_BANNER_RULES=twice: one fault, told by two parts at once
        if banner_rules.said_already(text, self.told, clock, AGAIN):
            return self._again(text)
        if text in GENERAL and any(x.endswith(GENERAL[text]) for x in (*(x.text for x in self.lines), *(w[0] for w in self.waiting))):
            return self._again(text)                     # the exact words stand there already
        kind = banner_rules.calm_type() if calm else None
        up = next((x for x in self.lines if x.text == text), None)
        if up is not None and up.type() == (kind or banner_rules.type_of(text, ERROR)) and (up.gone or text in self.told):
            self.told[text] = clock                      # READ: the same text and type stands there already: no new message. Who took it
            return True                                  # out of `told` (the wheels) wants it told again
        if self.level == "own":                          # what waits for room comes first: no old word after a newer one
            ok = not self.waiting and self._line(text, kind, soft) or self._wait(text, kind)
        else:
            ok = self._line(text, kind, soft) or self._banner(text, seconds)
        if ok:
            self.told[text] = clock
            log.info("[RED] %s", text)
        return ok

    def _again(self, text: str) -> bool:
        """It is no new line: its words were told a moment ago, or stand there. just_said() hears of it all the same, so that no general
        "that does not go" takes the reason's place at the second press of a key (the owner's run, 23:28:21.324 and .631)."""
        self.asked = (text, self.world.clock)
        return True

    def take_back(self, text: str) -> None:
        """This text is not true any more: it goes, whether it waits behind a window, waits its turn or stands there now."""
        from . import hud_status
        text = hud_status.plain(text)
        self.told.pop(text, None)
        if self.asked is not None and self.asked[0] == text:
            self.asked = None
        if self.held is not None and self.held[0] == text:
            self.held = None
        for line in [x for x in self.lines if x.text == text]:
            self._end(line)
        part, number = hud_status._now, hud_status._numbers.get(text)
        if part is not None and number is not None:
            part.queue[:] = [n for n in part.queue if n != number]
            if part.active == number:
                part.over()

    # -- the short banner --
    def _banner(self, text: str, seconds: float) -> bool:
        from . import hud_status
        if hud_status._now is None or not hud_status._wants_banner(hud_status._now.names):
            return False
        if getattr(self.panels, "open", None):
            self.held = (text, seconds, self.world.clock + HOLD)
            if not self.looking:
                self.looking = True
                self.world.at(self.world.clock + LOOK, self._look)
            return True
        self.held = None
        number = None if text in hud_status._numbers else number_for(text)       # it has one there: a second would stay announced
        if number is not None:                           # out of our numbers, so that the other banners do not run out of theirs
            hud_status._numbers.setdefault(text, number)
        part = hud_status._now
        if not part.hint(text):
            return False
        if part.active == hud_status._numbers.get(text):
            shown = part.shown
            part._later(max(seconds, 3.0 + len(text) / 20.0), lambda: part._over(shown))
        return True

    def _look(self) -> None:
        self.looking = False
        if self.here() and self.waiting:
            self._room()
        if not self.here() or self.held is None:
            return
        text, seconds, until = self.held
        if self.world.clock > until:
            self.held = None
        elif getattr(self.panels, "open", None):
            self.looking = True
            self.world.at(self.world.clock + LOOK, self._look)
        else:
            self._banner(text, seconds)

    # -- the game's line --
    def _wait(self, text: str, kind: int | None) -> bool:
        """No room at this moment: the line comes when there is some, HOLD seconds at most. Never the big message instead."""
        self.waiting = [w for w in self.waiting if w[0] != text]
        for old, _kind, _until in self.waiting[:1 - MOST]:
            log.info("[RED] newer ones wait for room too, it is not shown: %s", old)
        self.waiting = [*self.waiting[1 - MOST:], (text, kind, self.world.clock + HOLD)]
        if not self.looking:
            self.looking = True
            self.world.at(self.world.clock + LOOK, self._look)
        return True

    def _room(self) -> None:
        """Is there room now? One line at a look: the one before it has to be drawn first."""
        text, kind, _until = self.waiting[0]
        if self._line(text, kind):
            self.waiting.pop(0)
        for late in [w for w in self.waiting if self.world.clock > w[2]]:
            self.waiting.remove(late)
            log.info("[RED] there was no room, it is not shown: %s", late[0])
        if self.waiting:
            self.looking = True
            self.world.at(self.world.clock + LOOK, self._look)

    def _free(self) -> int | None:
        """The bits there are for lines; None: as many as they need."""
        room, used = getattr(self.world, "room_bits", None), getattr(self.world, "used_bits", None)
        if room is None or not callable(used):
            return None
        if getattr(getattr(self.world, "producer", None), "share", False):
            return room                                  # ALTA_WORLD_SHARE: the player's own script data goes first, the things wait
        return room - used()                             # (producer.py, SHARE_NEAR): what is around him takes nothing from a line

    def _new(self, text: str, key: str, number: int, kind: int | None, gone=None, stay: float | None = None) -> "Line | None":
        """The line, now under the compass; None when there is no room. The one before it is named on, the same words too: the game takes
        it away itself, and only then."""
        line = Line(text, key, number, self.count + 1, ONE_FIRST + self.count % (ONE_LAST - ONE_FIRST + 1), kind, gone, stay)
        kept = named = [x for x in self.lines if x.named]
        kept = [x for x in kept if not self._gives_way(x, line)]
        kept = ([x for x in kept if x.text.startswith(MATTERS)] or kept)[-(MOST - 1):]
        free = self._free()
        if free is not None:
            if cost([*kept, line]) > free:
                kept = []
            if cost([line]) > free:
                return None
        off = [x for x in named if x not in kept]
        self.count += 1
        self.lines = [*(x for x in self.lines if x not in off), line]
        self.shown += 1
        self._changed()
        at, shows = self.world.clock, stay or SHOWS
        self.world.at(at + shows - EARLY, lambda: self._enough(line))
        self.world.at(at + shows + LATE, lambda: self._end(line))
        for x in off:
            if not x.sent:                               # three in one moment: the game never heard of the first, and the log said "[RED] ..."
                log.info("[RED] a newer line took its place before it was sent, it is not shown: %s", x.text)
            x.gone and x.gone(x)
        return line

    @staticmethod
    def _gives_way(old: Line, new: Line) -> bool:
        """`old` is soft, the game has not heard of it yet, and `new`, which comes AFTER it, goes in the same place: `old` would only
        flash (see the top). Not the other way round: a soft `new` pushes out an `old` like every line does."""
        from . import banner_rules
        return old.soft and not old.sent and banner_rules.critical(old.type()) == banner_rules.critical(new.type())

    def _enough(self, line: Line) -> None:
        """It stands there, and stays for its time: the server need not say it any longer."""
        if self.here() and line in self.lines:
            line.named = False
            self._changed()

    def take(self, line: Line) -> None:
        """This line is not on the screen any more."""
        if line in self.lines:
            self.lines.remove(line)
            self._changed()
            self.world.at(self.world.clock + 5.0, lambda: self.here() and self._unname())

    def removed(self, instance: int) -> bool:
        """The game took the line away (its time is over, or another one pushed it out): it is not said again."""
        line = next((x for x in self.lines if x.instance == instance), None)
        if line is None:
            return False
        self.take(line)
        if line.gone:
            line.gone(line)
        return True

    def _line(self, text: str, kind: int | None = None, soft: bool = False) -> bool:
        from . import producer, sim
        from .red_texts import KEYS
        key, number = KEYS.get(text.lower(), ("", None))
        if number is None or sim.ADIC_RECORDS[number] != key:
            key, number = "", None
        if self.level != "own" and not (self.level == "line" and key):
            return False
        if key:
            if producer.ANNOUNCED.setdefault(FILE_NUMBER, FILE) != FILE:
                return False
        else:
            number = number_for(text, more=True)         # a banner goes on to the numbers of hud_status.py instead
            if number is None:
                return False
            from . import hud_status
            if hud_status._numbers.get(text) == number:  # it was a banner before: hud_status._unname would take the word back
                del hud_status._numbers[text]            # while the line still names it, and a new game was never told it
        line = self._new(text, key, number, kind)
        if line is None:
            self._unname()
            return False
        line.soft = soft
        return True

    def _end(self, line: Line) -> None:
        if self.here() and line in self.lines:
            self.take(line)
        elif self.here() and line.number >= MORE_FIRST:  # pushed off by others: many texts in a row must not fill the messages
            self.world.at(self.world.clock + 5.0, lambda: self.here() and self._unname())

    def _unname(self) -> None:
        """An announced text is in every message: it goes when nothing names it any more. The game keeps what it was told."""
        from . import hud_status, producer
        banner = hud_status._now
        busy = {x.number for x in self.lines} | (set() if banner is None else {banner.active, *banner.queue})
        for text, number in _numbers.items():
            if number not in busy and producer.ANNOUNCED.get(number) == text:
                del producer.ANNOUNCED[number]
        if not any(x.key for x in self.lines) and producer.ANNOUNCED.get(FILE_NUMBER) == FILE:
            del producer.ANNOUNCED[FILE_NUMBER]

    def _changed(self) -> None:
        if self.panels is not None:
            self.panels.version += 1

    def written(self) -> None:
        """HOOK with_parts: what is named now is in a message to the game."""
        for x in self.lines:
            if x.named and not x.sent and x.announced():
                x.sent = True

    def parts(self, entity: int) -> list:
        """The body's rows [(instance number, script, state)] of this file: 659, and a copy of 994 for each line."""
        from .hud_status import _shape
        from .inventory import ListOf
        from .producer import DS_NODES, NodeHandle
        DS_NODES.setdefault(ROOT, ROOT_NODES)            # so that the server's own reader can read the list back
        lines = sorted((x for x in self.lines if x.named and x.announced()), key=lambda x: x.instance)   # numbers go up in a list of copies
        values: dict = {MAIN_PLACE: NodeHandle(entity, ON_BODY, MAIN_STATE),
                        CRITICAL_PLACE: NodeHandle(entity, ON_BODY, CRITICAL_STATE)}
        root = dict(_shape(ROOT), branch_value=IN_BIT | MAIN_BIT | CRITICAL_BIT, var_values=values)
        if lines:
            values[MESSAGES] = ListOf(*(x.record(raw=False) for x in lines))
            root.update(nodes=ROOT_NODES, custom_data={EACH_STATE: record_copies(lines)})
        return [(ON_BODY, ROOT, root)] + [
            (x.instance, EACH, dict(_shape(EACH), parent=ON_BODY, branch_value=LINKED,
                                    var_values={MSG: x.record(raw=False), **({INDEX: float(i)} if i else {})}))
            for i, x in enumerate(lines)]


def cost(lines: list) -> int:
    """Bits that these lines take of a message, with 659 itself and what is announced for them. MEASURED by writing them."""
    from . import producer
    now = Red.__new__(Red)
    now.lines = lines
    told = {x.number: x.text for x in lines if not x.key} | ({FILE_NUMBER: FILE} if any(x.key for x in lines) else {})
    return producer.encode_ds_payload(now.parts(3), 2).num_bits + sum(40 + 8 * len(t) for t in told.values())


# --- what the others call --------------------------------------------------------------------------------------------
def say(text: str, seconds: float = 3.0, calm: bool = False, soft: bool = False) -> bool:
    """`calm`: it is no refusal, so with ALTA_CALM_LINES it is not red. `soft`: as a line (ALTA_RED_LINE) it gives way to another line that
    comes AFTER it in the same moment for the same place, and is then not shown at all; a line told before it does not win (see the
    top). True says no more than that it was taken."""
    try:
        if _now is not None and _now.here():
            return _now.say(text, seconds, calm, soft)
        from . import hud_status
        return hud_status.hint(text)
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[RED] not shown (%s: %s): %r", type(ex).__name__, ex, text)
        return False


def take_back(text: str) -> None:
    """What was said is not true any more (say): it is not shown any more, or not at all. Never raises."""
    try:
        if _now is not None and _now.here():
            _now.take_back(text)
    except Exception as ex:  # noqa: BLE001 - then it stands there for its seconds
        log.warning("[RED] not taken back (%s: %s): %r", type(ex).__name__, ex, text)


def heard(line: str) -> bool:
    """HOOK chat.Lines.append: a line of the server's own. -> it is a refusal of the table and stands on the HUD now."""
    if not on():
        return False
    from . import red_texts
    text = red_texts.words_for(line)
    return bool(text) and say(text)


def anew(line: str) -> None:
    """HOOK gathering.py: this sentence of the server is about ANOTHER thing than the same words before it (a second rock with nothing left).
    Its line comes anew though the same words still stand, as the wheels do it for another tool (tool_wheel.py, ammo_wheel.py): the form is
    the one of every line. Without it the line of the first rock, which stood there still, was all the second rock got (28 December 2026,
    the owner's note 69). The same thing again stays under the rule of say(): no new message while its words stand. Never raises."""
    try:
        if on() and _now is not None and _now.here():
            from . import hud_status, red_texts
            text = red_texts.words_for(line)
            if text:
                _now.told.pop(hud_status.plain(text), None)
    except Exception as ex:  # noqa: BLE001 - then the standing line is all there is, as before
        log.warning("[RED] not told anew (%s: %s): %r", type(ex).__name__, ex, line)


def refused(why) -> bool:
    """HOOK where a key or a click was refused with a sentence: the table's words, else the sentence itself. What is no fault of
    the player's (red_texts.QUIET) is not said."""
    if not on():
        return False
    from . import chat, red_texts
    text = red_texts.words_for(str(why))
    if text is None:
        text = chat.hint_for(str(why)) or red_texts.sentence(str(why))
    return bool(text) and say(text)


def just_said(seconds: float = 0.1) -> bool:
    """Something was told in this moment, or asked for again while its words were new or stood there still: a general "that does not go" after
    it would only take its place. With ALTA_SMALL_LINES that general line is a line in the same place, and it pushed the reason out for 8 s."""
    if not on() or _now is None or not _now.here():
        return False
    clock = _now.world.clock
    return any(clock - t <= seconds for t in _now.told.values()) or (_now.asked is not None and clock - _now.asked[1] <= seconds)


def lines() -> bool:
    """Every text is the small line under the compass in this join (ALTA_RED_LINE=own): say() makes no big message of it.
    For who has something to tell that is no refusal and must not stand in the middle of the screen (challenges.py, the metres of a kill)."""
    return _now is not None and _now.here() and _now.level == "own"


# --- ALTA_SMALL_LINES: what hud_status.py has to say ------------------------------------------------------------------
def small() -> bool:
    """The texts of the big message are small lines."""
    if not switches.on(SMALL):
        return False
    return _now.level == "own" if _now is not None and _now.here() else level() == "own" and not fits()


def put(text: str, number: int, kind: int, gone, stay: float) -> Line | None:
    """HOOK hud_status._as_line: this text by its own announced number, for `stay` seconds. -> its line, or the one that says it already
    (its `gone` is another one's). None: not now, there is no room or the join is not that far. `gone(line)`: it went by itself."""
    if _now is None or not _now.here():
        return None
    up = next((x for x in _now.lines if x.text == text and not x.over), None)
    return up if up is not None else _now._new(text, "", number, kind, gone, round(stay, 1) if switches.on(TIMES) else None)


def over(line: Line) -> None:
    """HOOK hud_status.over: its owner is done with it. It stays until its time is over or the next line pushes it out (see the top)."""
    line.over, line.gone = True, None


def says(number: int) -> bool:
    """HOOK hud_status._unname: a line has this text still."""
    return _now is not None and _now.here() and any(x.number == number for x in _now.lines)


def feed_click(entity: int, instance: int, state: int, event: str) -> bool:
    """HOOK panels.feed_click (window_registry.py): the widget of a line is gone."""
    if event != REMOVED or state != DRAWS or _now is None or not _now.here() or entity != _now.body():
        return False
    return _now.removed(instance)


# --- the hooks -----------------------------------------------------------------------------------------------------
def joined(server) -> Red | None:
    """At each join, after hud_status.joined."""
    global _now
    old, _now = _now, None
    if old is not None:
        old.lines = []
        old._unname()
    world, panels = getattr(server, "world", None), getattr(server, "panels", None)
    if world is None or panels is None or not callable(getattr(world, "at", None)):
        return None
    _now = red = Red(world, panels, server)
    try:
        wait = switches.number(TEST, 0)
    except ValueError:
        wait = 0.0
    if 0 < wait < 3600:
        from .red_texts import PERMISSION
        world.at(world.clock + wait, lambda: red.here() and red.say(PERMISSION, 3.0))
        world.at(world.clock + wait + 5.0, lambda: red.here() and red.say("Out of ammo", 3.0))
    if red.level:
        red._changed()                                   # the body's scripts were made before this: they go again, with 659
        log.info("[RED] the game's own line under the compass: %s", red.level)
    return red


def with_parts(instances: list, entity: int) -> list:
    """The body's script instances with 659 and its lines among them; the same list without ALTA_RED_LINE.
    HOOK: ds/server.py, wire_instances. Never raises."""
    if _now is None or not _now.level or not _now.here():
        return instances
    try:
        have = {row[1] for row in instances}
        if HUD not in have or ROOT in have:
            return instances
        out = sorted([*instances, *_now.parts(entity)], key=lambda row: row[0])
        _now.written()
        return out
    except Exception as ex:  # noqa: BLE001
        log.error("[RED] the line could not be written: %s: %s", type(ex).__name__, ex)
        return instances
