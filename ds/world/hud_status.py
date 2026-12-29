"""The game's own HUD says what the progression counted: a big banner, and the food bar (23 December 2026).
NOTHING here was in a game yet. Off without ALTA_HUD_STATUS: then nothing is announced, no script is added, no state is
touched, and the server sends the same bytes as before.

  ALTA_HUD_STATUS=banner   a finished challenge shows the game's big message: "<title> - Challenge Completed"
  ALTA_HUD_STATUS=tier     a new company tier shows the same big message: "Company Tier 2"
  ALTA_HUD_STATUS=gained   a reward that was handed out shows it too: "Reward: 100 coins, 2 cloth". This is the big
                           message, NOT the game's small item popup (that one is pickup.py, ALTA_PICKUP=notice)
  ALTA_HUD_STATUS=bars     TRY IT ALONE: the food bar of the HUD (script 625 on the body)
  ALTA_HUD_STATUS=bars0    the step before `bars`: script 625 on the body as recorded, nothing of it switched on or filled.
                           Shows nothing; it only tells whether the game takes that script on the body at all
  ALTA_HUD_STATUS=1        banner and tier (they are one mechanism)
  ...,wait1                a helper for ONE run, only if the banner does not show: the Wait state's bit is sent as 1 too
  ALTA_HUD_STATUS_TEST=8   a test banner 8 seconds after the join, so a short run can see it without a challenge
  ALTA_HUD_STATUS_SECONDS  how long a banner stays (6)
  ALTA_SMALL_LINES=1       all of these texts, and the short hints of the other files, are a small line under the compass and not the big
                           message (red_message.py; needs ALTA_RED_LINE=own). When and in which order stays as here; each stays 8 s, or as
                           long as here with ALTA_LINE_TIMES=1, or until the next one pushes it out: the server cannot take it away early
                           (mostly so in the one run that was measured; the cases that do not fit are in red_message.py)
Several names with commas. The switch is read each time it is used; the scripts on the body are chosen at the join.

THE BANNER. Where each number comes from (READ = a file on this disk, MEASURED = data/script_state.json, the layouts
recorded from the game, SEEN = a recorded game run):
  READ reader/out/DR_HudMessage.txt: script 1434 (DR_HudMessage) shows the widget WBP_BigMessage in the HUD's slot
    AWS_BigMessage. State [1] is the condition "if ActiveMessage" (bit 1). Under it [2] is a Wait of
    Max(0.1, ActiveMessage[0].Duration) (bit 2), and [3], the widget, runs "WhileWaiting" with
    Message: ActiveMessage[0].Message. Variables as Simulated: 0 IncomingMessage, 1 MessageQueue, 2 ActiveMessage.
  READ reader/out/DR_PlayerBody_HUD.txt state [57]: the HUD script plays 1434 on the body itself. reader/index.tsv
    names nobody else. So it belongs on the player's body, like the chat's script.
  MEASURED: 1434 as Simulated has 5 branch bits and variables type 17 with 3 members; member 2 is 16 bytes of the
    kind 14d401fb8, a list of records.
  READ reader/out/all_STU.txt: STU_TimedMessage has two members, 0 Message (a String, start "") and 1 Duration.
  READ ghidra/out/step6/i1items/global_types.json and _2.json (both lists of the running game's record types, written
    down on 22 December): number 716 is the only record with exactly the members Message (kind 14d447aa8, a String)
    and Duration (kind 14d447968, a number). game-side/overview/record_numbers.py STU_TimedMessage gives 716 in both.
  SEEN run 161752 (project-status/swarm-findings/living-world-2026-12-22/npcs.md): the game takes a list of records
    in the form inventory.ListOf(inventory.StructOf(...)); people.py sends the outfit so.
  SEEN run 184311: the game takes a String variable as producer.Text(number) with a text the server announced itself
    (downed.py, the word "Crawl").
  SEEN run 184311: in Simulated mode only the CONDITIONS' bits have to come from the server. The bleeding-out script
    was sent with bits 2 and 26 (two conditions) and without bit 20 (its widget state), and the widget was drawn.
  MEASURED for one state only (script 45 state [24], project-status/swarm-findings/living-world-2026-12-22/
    respawning.md line 152): the bit of a Wait state is 1 when the wait is OVER. So the banner is sent with bit 1 on
    and bit 2 off.
  INFERRED, so a run has to show it:
    * that a String INSIDE a record of a list is written like a String variable ('Str ', one bit, the number). The
      game's reader of a record goes member by member with the same reader for every kind (READ ghidra/out/step5/
      visitor/149e94cc0.c, 149e949e0.c), so it should be; it was never sent.
    * that the widget finds its parent, Self().IHUD.HUDData.WidgetHandle. The HUD script gives that out of its
      variable HUD_Main (state [42]), which links.py sends already. The bleeding-out widget found its parent through
      the same kind of link (Self().HUDPanels...), SEEN in run 184311.
    * that the Wait bit means the same here as in script 45. If the banner does not show, try `banner,wait1` once.
    * whether the game ends the banner itself when its own wait is over. The server ends it in any case: after
      ALTA_HUD_STATUS_SECONDS it sends the script again without the message and with bit 1 off.
  The text is no word of the game's dictionary, so it is announced (producer.ANNOUNCED). A number keeps its first
  meaning for as long as the game runs, so each text gets one number for good; the numbers are 12700 to 12749. When
  they are used up, a finished challenge shows the plain text "Challenge Completed".

THE FOOD BAR. READ reader/out/DR_Hunger.txt: script 625 (DR_Hunger), made by the body. State [21] is the condition
  "if Self().IHUD.HUDData.WidgetHandle" (bit 11); under it [22] finds the HUD's child "StatusBars" and writes its
  handle into the variable StatusBars, and [23] feeds the child "StatusBarFood" with HungerState, HungerCurrent,
  HungerMax, HungerLowMax, HungerMin. MEASURED: as Simulated 625 has 56 branch bits and 24 members (variables 11 and
  23 are not sent); member 3 HungerCurrent is 16 bytes (a chaser), 7 StatusBars is 12 bytes (a handle), 18 HungerState
  is a number; HungerMax 45, HungerLowMax 15 and the other start values are sent by script_state already.
  Sent here: bit 11, HungerState, HungerCurrent as a chaser that stands still, and StatusBars = the handle of state
  [22] of this very script (as links.py does for the HUD's own StatusBars: SEEN, the health bar).
  NOT sent: bit 0, the script's Power. With it off the game does not work the hunger out itself (states 1 to 20), so
  it shows exactly what the server says, and the messages "you are hungry" (which ask for a script the body does not
  have) cannot start. HungerState 0 (a meal) is sent as 1: in state 0 the bar reads a buff thing that does not exist.
  The hunger is survival.py's (the server's `gameplay.survival`); without it the bar says 30 of 45, the game's start.
  INFERRED: that 625 can sit on the body with nothing else of it running. It was never sent to a game.

REVIEW, 23 December 2026 (still offline, nothing SEEN):
  * the body's scripts are made BEFORE `joined` is called (READ ds/server.py: ds_for at about line 989, the gameplay
    block at about 1151). So with `bars` the first 625 went out empty and stayed so until a key moved the panels.
    `joined` now asks for the body's scripts once more.
  * every announced text goes out in EVERY world message, and that room is not counted at the join (READ
    producer.build_body, server.py ROOM_FOR_GROWTH = 1500 bits). A banner text costs about 40 bits and 8 a letter, so
    a few finished challenges would have used the room up for good. A text is taken out of producer.ANNOUNCED again
    when a state without it is written (HudStatus._unname); the game keeps what it was told (READ 148c29c60).

What is not built, and the fact that is missing for each: NOT_BUILT."""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.hud_status")

SWITCH, TEST, SECONDS = "ALTA_HUD_STATUS", "ALTA_HUD_STATUS_TEST", "ALTA_HUD_STATUS_SECONDS"
KNOWN = ("banner", "tier", "gained", "bars", "bars0")
READY = ("banner", "tier")                               # what ALTA_HUD_STATUS=1 means
HELPERS = ("wait1",)
HUD = 279
# --- the banner ---
MESSAGE, MESSAGE_MEMBERS, MESSAGE_BITS = 1434, 3, 5      # DR_HudMessage as Simulated
ACTIVE = 2                                               # its variable ActiveMessage, a list of STU_TimedMessage
ACTIVE_BIT, WAIT_BIT = 1 << 1, 1 << 2                    # [1] "if ActiveMessage", [2] the Wait (1 = over)
TIMED_MESSAGE, TIMED_MEMBERS, TM_MESSAGE, TM_DURATION = 716, 2, 0, 1
LIST_KIND, STRUCT_KIND, NUMBER_KIND = "14d401fb8", "14d394fa0", "14d447968"
STAY, GAP = 6.0, 0.75                                    # OURS: seconds a banner stays, and between two banners
LETTERS = 60                                             # OURS: a banner's longest text
# --- announced numbers: 12700 to 12749, project-status/05-entity-sync/ANNOUNCING_NUMBERS.md ---
FIXED = {12700: "Challenge Completed", 12701: "Company Tier 1", 12702: "Company Tier 2", 12703: "Company Tier 3",
         12704: "Company Tier 4", 12705: "Reward received", 12706: "Local server: the banner works"}
POOL_FIRST, POOL_LAST = 12707, 12749                     # one for each other text, in the order they are first said
MORE_FIRST, MORE_LAST = 19600, 19699                     # and then these: 32 short hints and every challenge's name share them (24 December)
# --- the food bar ---
HUNGER, HUNGER_MEMBERS, HUNGER_BITS = 625, 24, 56        # DR_Hunger as Simulated
HUNGER_CURRENT, STATUS_BARS, HUNGER_STATE = 3, 7, 18     # members
HUD_THERE_BIT, BARS_STATE = 1 << 11, 22                  # [21] "the HUD is there", [22] finds "StatusBars"
HUNGER_START, HUNGER_LOW, HUNGER_FULL = 30.0, 15.0, 45.0 # READ DR_Hunger: HungerStarting, HungerLowMax, HungerMax

NOT_BUILT = {
    "system message": "the small line 'X Challenge Completed' (DR_SystemMessageHandler, script 659, record STU_SystemMsg "
                      "= number 681): each line is drawn by a copy of a part of 659 (RootScript_1_EachMessage) that has no "
                      "number in the dictionary and no recorded layout, and the list of copies of a 'for each record' "
                      "(FDSStateForEachValueData<FDSStruct>) has a form nobody has read; purse.py knows it for assets only",
    "item popup": "not from here any more: the game's own small notice W_ItemAddedToInventory is built in pickup.py (ALTA_PICKUP=notice) for "
                  "whatever give.py and the purse hand out, a challenge's reward too",
    "tier on the HUD": "the game's own 'Ranch level increased' (WBP_RanchTierMessage) is drawn by a part of DR_Party on a "
                       "party thing that watches the party's tier; there is no party thing, and the part has no number",
    "stamina": "the HUD has no stamina bar: DR_PlayerBody_HUD feeds StatusBarHealth and StatusBarHorse only, DR_Hunger "
               "feeds StatusBarFood",
}
_numbers: dict[str, int] = {text: number for number, text in FIXED.items()}       # text -> its number, for good
_warned: set = set()
_now = None                                              # the HudStatus of the newest join


def chosen(text: str | None = None) -> set:
    """What ALTA_HUD_STATUS switches on, out of KNOWN and HELPERS. Empty = off."""
    if text is None:
        text = switches.text(SWITCH)
    names = {n.strip().lower() for n in text.split(",") if n.strip()} - {"0", "off", "no", "false"}
    if names & {"1", "on", "yes", "true"}:
        names = names - {"1", "on", "yes", "true"} | set(READY)
    for name in sorted(names - set(KNOWN) - set(HELPERS) - _warned):
        _warned.add(name)
        log.warning("%s: nothing is called %r; there are: %s", SWITCH, name, ", ".join(KNOWN))
    return names & (set(KNOWN) | set(HELPERS))


def _wants_banner(names: set) -> bool:
    return bool(names & {"banner", "tier", "gained"})


def _number_of(name: str, usual: float) -> float:
    try:
        value = switches.number(name, usual)
    except ValueError:
        return usual
    return value if 0 < value < 3600 else usual


def _shape(netid: int) -> dict | None:
    from . import producer, script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    if not 0 <= netid < len(sim.ADIC_RECORDS):
        return None
    return script_state.state_for(sim.ADIC_RECORDS[netid], producer.DS_SYNC_SIMULATED)


def _kind(state: dict, member: int) -> tuple:
    kinds = state.get("var_kinds") or []
    return tuple(kinds[member]) if 0 <= member < len(kinds) else ()


def banner_fits(state: dict | None = None) -> str:
    """"" when the recorded layout of 1434 is what this file was written for; else what is different."""
    state = _shape(MESSAGE) if state is None else state
    if not state:
        return f"the layout of script {MESSAGE} is not recorded (data/script_state.json)"
    if (state.get("var_members"), state.get("branch_bits")) != (MESSAGE_MEMBERS, MESSAGE_BITS):
        return f"script {MESSAGE} has another layout"
    if _kind(state, ACTIVE) != (16, LIST_KIND):
        return f"variable {ACTIVE} of script {MESSAGE} is no list of records"
    return ""


def bars_fit(state: dict | None = None) -> str:
    """The same for 625."""
    state = _shape(HUNGER) if state is None else state
    if not state:
        return f"the layout of script {HUNGER} is not recorded (data/script_state.json)"
    if (state.get("var_members"), state.get("branch_bits")) != (HUNGER_MEMBERS, HUNGER_BITS):
        return f"script {HUNGER} has another layout"
    if (_kind(state, HUNGER_CURRENT), _kind(state, STATUS_BARS), _kind(state, HUNGER_STATE)) != (
            (16, STRUCT_KIND), (12, STRUCT_KIND), (4, NUMBER_KIND)):
        return f"the variables of script {HUNGER} are of another kind"
    return ""


# --- texts ---------------------------------------------------------------------------------------------------------
def plain(text) -> str:
    """The text as it can be announced: plain letters only (producer.write_announced sends one byte for each)."""
    out = "".join(c for c in str(text or "") if " " <= c <= "~").strip()
    return " ".join(out.split())[:LETTERS].strip()


def number_for(text: str, instead: int | None = None) -> int | None:
    """The number the game is told this text by, announced from now on. A text keeps its number for good. When no number
    is left: `instead` (one of FIXED) or None. Never gives a number that means something else."""
    from . import producer
    text = plain(text)
    if not text:
        return None
    if text not in _numbers:
        free = next((n for n in (*range(POOL_FIRST, POOL_LAST + 1), *range(MORE_FIRST, MORE_LAST + 1))
                     if n not in _numbers.values() and n not in producer.ANNOUNCED), None)
        if free is None:
            if instead in FIXED:
                return number_for(FIXED[instead])
            log.warning("[HUD] no number is left for one more text: %r is not shown", text)
            return None
        _numbers[text] = free
    number = _numbers[text]
    if producer.ANNOUNCED.setdefault(number, text) != text:
        log.error("[HUD] the number %d is taken by something else: %r is not shown", number, text)
        return None
    return number


def _announced(number: int | None) -> bool:
    from . import producer
    return number is not None and producer.ANNOUNCED.get(number) == next(
        (t for t, n in _numbers.items() if n == number), None)


# --- what a join holds ---------------------------------------------------------------------------------------------
class HudStatus:
    """One for each join. The banners wait in a line; one is on the screen at a time."""

    def __init__(self, server=None, world=None, changed=None) -> None:
        self.server = server
        self.world = world if world is not None else getattr(server, "world", None)
        self.changed = changed or self._bump
        self._game = getattr(self.world, "things", None)         # sim.new_game makes a new one: then this join is over
        self.names = chosen()                                    # read at the join, as the body's scripts are
        self.queue: list[int] = []                               # numbers of the texts that wait
        self.waits = False                                       # the join's black screen hides them (hint_rules.dark)
        self.active: int | None = None                           # the number of the text that is on the screen
        self.hints: set[int] = set()                             # those of them that hint() said
        self.line = None                                         # ALTA_SMALL_LINES: the small line that says the active text
        self.tried: tuple | None = None                          # (number, since when it finds no room for a small line)
        self.shown = 0                                           # how many banners were put on the screen
        self.hunger_sent: tuple | None = None                    # what the food bar was last told
        self.listener = self.heard                               # one object, as events.forget wants it
        why = banner_fits() if _wants_banner(self.names) else ""
        if why:
            log.warning("[HUD] no banner: %s", why)
            self.names -= {"banner", "tier", "gained"}
        why = bars_fit() if "bars" in self.names else ""
        if why:
            log.warning("[HUD] no food bar: %s", why)
            self.names.discard("bars")

    def _bump(self) -> None:
        panels = getattr(self.server, "panels", None)
        if panels is not None:
            panels.version += 1                                  # the body's scripts go out again

    def here(self) -> bool:
        return getattr(self.world, "things", None) is self._game

    def _later(self, seconds: float, do) -> bool:
        at, clock = getattr(self.world, "at", None), getattr(self.world, "clock", None)
        if not callable(at) or clock is None:
            return False
        at(clock + seconds, do)
        return True

    # -- banners --
    def say(self, text: str, instead: int | None = None) -> bool:
        """Put a banner in the line. -> False when it cannot be shown (no number, or banners are off)."""
        if not _wants_banner(self.names) or not self.here():
            return False
        number = number_for(text, instead)
        if number is None:
            return False
        if number == self.active or number in self.queue:
            return True                                          # the same text is on its way already
        self.queue.append(number)
        self._next()
        return True

    def hint(self, text: str) -> bool:
        """A short word that is only of use now ("A bite!"): it takes the place of the hint before it instead of waiting for it."""
        from . import hint_rules
        if not hint_rules.dark(self):                    # ALTA_HINT_RULES=dark: nobody has seen the one before it yet
            self.queue[:] = [n for n in self.queue if n not in self.hints]
        from . import banner_rules                       # ALTA_BANNER_RULES=log
        banner_rules.make_way(self)
        number = number_for(text) if _wants_banner(self.names) else None
        if self.active in self.hints and self.active != number:
            self.over()
        if number is not None:
            self.hints.add(number)
        return self.say(text)

    def _next(self) -> None:
        if self.active is not None or not self.queue or not self.here() or self.waits:
            return
        from . import hint_rules                         # ALTA_HINT_RULES=dark, short
        if hint_rules.dark(self) and self._later(0.25, self._look):
            self.waits = True                            # the join's black screen is before it
            return
        from . import red_message                        # ALTA_SMALL_LINES
        if red_message.small():
            if not self._as_line():
                return
        else:
            self.active = self.queue.pop(0)
        self.shown += 1
        shown = self.shown
        log.info("[HUD] %s on: %s", "banner" if self.line is None else "line", next((t for t, n in _numbers.items() if n == self.active), "?"))
        self.changed()
        if not self._later(hint_rules.stay(self, _number_of(SECONDS, STAY)), lambda: self._over(shown)):
            log.warning("[HUD] this world plans nothing: the banner stays until the next one (call over())")

    def _as_line(self) -> bool:
        """The first text of the queue as a small line. -> False: it is not on now (there is no room yet, or it stands there already)."""
        from . import banner_rules, hint_rules, red_message
        number = self.queue[0]
        text = next((t for t, n in _numbers.items() if n == number), "")
        stay = hint_rules.stay(self, _number_of(SECONDS, STAY), number)
        line = red_message.put(text, number, banner_rules.kind_of(text, number), self._taken, stay) if text else None
        if line is None and text:
            clock = getattr(self.world, "clock", 0.0)
            if self.tried is None or self.tried[0] != number:
                self.tried = (number, clock)
            if clock - self.tried[1] < red_message.HOLD and self._later(red_message.LOOK, self._begin):
                self.waits = True
                return False
            log.info("[HUD] there was no room, it is not shown: %s", text)
        self.queue.pop(0)
        self.tried = None
        if line is None or line.gone != self._taken:             # not shown, or another file's line says it already
            self._next()
            return False
        self.active, self.line = number, line
        return True

    def _taken(self, line) -> None:
        """The game took the small line away before its time, or another line took its place."""
        if line is self.line:
            self.over()

    def _look(self) -> None:
        """Is the picture there now? Then the first banner comes when it has cleared up."""
        from . import hint_rules
        from ..join_fade import OPENING
        if hint_rules.dark(self) and self._later(0.25, self._look):
            return
        if not self._later(OPENING, self._begin):
            self._begin()

    def _begin(self) -> None:
        self.waits = False
        self._next()

    def _over(self, shown: int) -> None:
        if shown == self.shown and self.active is not None:
            self.over()

    def over(self) -> None:
        """The banner on the screen goes; the next one comes a moment later. A small line (ALTA_SMALL_LINES) cannot be taken off the screen
        by the server: mostly it stays for its time, or until the next one pushes it out (red_message.py, WHAT IS DRAWN MOSTLY STAYS)."""
        if self.active is None:
            return
        line, self.line = self.line, None
        self.active = None
        if line is not None:
            from . import red_message
            red_message.over(line)
        log.info("[HUD] %s off", "banner" if line is None else "line")
        if self.here():
            self.changed()
            if not self._later(GAP, self._next):
                self._next()

    def heard(self, what, facts) -> None:
        """events.py: a challenge is done, a tier is reached, a reward was handed out."""
        if what == "challenge" and facts.get("state") == "done" and "banner" in self.names:
            title = plain(facts.get("title") or "")
            self.say(f"{title[:LETTERS - 22]} - Challenge Completed" if title else FIXED[12700], instead=12700)
        elif what == "tier" and "tier" in self.names:
            try:
                tier = int(facts.get("tier"))
            except (TypeError, ValueError):
                return
            if 1 <= tier <= 4:
                self.say(FIXED[12700 + tier])
        elif what == "reward" and "gained" in self.names:
            self.say(reward_text(facts.get("reward")), instead=12705)

    # -- the food bar --
    def hunger(self) -> tuple:
        """(HungerCurrent, HungerState) to show: survival.py's when it runs, else the game's start, 30 = fed."""
        survival = getattr(getattr(self.server, "gameplay", None), "survival", None)
        meter = getattr(survival, "hunger", None)
        try:
            current = float(meter.current)
        except (AttributeError, TypeError, ValueError):
            current = HUNGER_START
        current = min(max(current, 0.0), HUNGER_FULL)
        return round(current), 3 if current <= 0 else 2 if current < HUNGER_LOW else 1

    def watch(self) -> None:
        """Every 5 seconds: when the hunger is another whole number than the bar was told, the body's scripts go again."""
        if "bars" not in self.names or not self.here():
            return
        if self.hunger_sent is not None and self.hunger() != self.hunger_sent:
            self.changed()
        self._later(5.0, self.watch)

    # -- what the body's scripts say --
    def live_state(self, netid: int, state: dict, entity: int, instances: dict) -> dict | None:
        members = state.get("var_members")
        if (netid, members) == (MESSAGE, MESSAGE_MEMBERS) and _wants_banner(self.names):
            return self._message_state(state)
        if (netid, members) == (HUNGER, HUNGER_MEMBERS) and "bars" in self.names:
            return self._hunger_state(state, entity, instances)
        return None

    def _message_state(self, state: dict) -> dict | None:
        from .inventory import ListOf, StructOf
        from .producer import Text
        if banner_fits(state):
            return None
        values = dict(state.get("var_values") or {})
        values.pop(ACTIVE, None)
        branch = state.get("branch_value", 0) & ~(ACTIVE_BIT | WAIT_BIT)
        if self.active is not None and self.line is None and self.here() and _announced(self.active):
            from . import hint_rules
            stay = hint_rules.stay(self, _number_of(SECONDS, STAY))
            values[ACTIVE] = ListOf(StructOf(TIMED_MESSAGE, TIMED_MEMBERS, {TM_MESSAGE: Text(self.active), TM_DURATION: stay}))
            branch |= ACTIVE_BIT | (WAIT_BIT if "wait1" in chosen() else 0)
        else:
            self._unname()                                       # this state names no text: the old ones need not go on
        return dict(state, branch_value=branch, var_values=values)

    def _unname(self) -> None:
        """The texts of banners that are over go out of producer.ANNOUNCED: every one of them is sent again in EVERY world
        message (about 40 bits and 8 for each letter), and that room is not counted at the join. The game keeps what it
        was told (READ 148c29c60, ANNOUNCING_NUMBERS.md), and a text that is shown again is announced again by `say`,
        in the same message as its use. Only called while a state WITHOUT a text is being written, so no state that is
        on its way names one of them; job_window.py does the same with its titles."""
        from . import producer, red_message
        for text, number in _numbers.items():
            if number != self.active and number not in self.queue and producer.ANNOUNCED.get(number) == text and not red_message.says(number):
                del producer.ANNOUNCED[number]

    def _hunger_state(self, state: dict, entity: int, instances: dict) -> dict | None:
        from .chaser import Chaser
        from .producer import NodeHandle
        own = instances.get(HUNGER)
        if bars_fit(state) or own is None or HUD not in instances or not self.here():
            return None
        current, level = self.hunger()
        self.hunger_sent = (current, level)
        values = dict(state.get("var_values") or {})
        values.update({HUNGER_STATE: float(level), HUNGER_CURRENT: Chaser.still(1, float(current)),
                       STATUS_BARS: NodeHandle(entity, own, BARS_STATE)})
        return dict(state, branch_value=state.get("branch_value", 0) | HUD_THERE_BIT, var_values=values)


def _name_of(key: str) -> str:
    """"Rabbit Meat", the name in the game (SEEN in run 135852 without it: "5 meat rabbit"); a thing without one by its key."""
    try:
        from . import item_catalog
        return item_catalog.rows().get(key, {}).get("name") or key.replace("_", " ")
    except Exception:  # noqa: BLE001 - no item list: the key is readable too
        return key.replace("_", " ")


def reward_text(reward) -> str:
    """"Reward: 100 coins, 2 cloth" out of rewards.py's plain dict; "Reward received" when it names nothing."""
    parts = []
    if isinstance(reward, dict):
        money = reward.get("money") if isinstance(reward.get("money"), dict) else {}
        parts += [f"{amount:g} {name}" for name, amount in money.items()]
        for row in reward.get("items") or ():
            try:
                key, count = row
                parts.append(f"{float(count):g} {_name_of(str(key))}")
            except (TypeError, ValueError):
                continue
    return plain("Reward: " + ", ".join(parts)) if parts else FIXED[12705]


# --- the hooks -----------------------------------------------------------------------------------------------------
def joined(server=None, world=None, changed=None) -> HudStatus | None:
    """At each join, AFTER progression.from_env and gameplay.from_env (the first forgets every listener). Never raises.
    -> None while the switch is off: then nothing listens and nothing is announced."""
    global _now
    try:
        from . import events
        if _now is not None:
            events.forget(_now.listener)
        _now = None
        if not chosen() - set(HELPERS):
            return None
        _now = HudStatus(server, world, changed)
        if _wants_banner(_now.names):
            events.listen(_now.listener, "challenge", "tier", "reward")
            wait = _number_of(TEST, 0.0)
            if wait > 0 and not _now._later(wait, lambda now=_now: now.say(FIXED[12706])):
                _now.say(FIXED[12706])
        if "bars" in _now.names:
            _now.changed()                               # the body's scripts were made before this join was known here:
            _now._later(5.0, _now.watch)                 # they go again, now with the bar (REVIEW: else only after a key)
        log.info("[HUD] on: %s", ", ".join(sorted(_now.names)) or "nothing fits")
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[HUD] %s is left out: %s: %s", SWITCH, type(ex).__name__, ex)
        _now = None
    return _now


def hint(text: str) -> bool:
    """chat.Lines: a line one cannot play without, while the server's messages are off. Never raises."""
    try:
        return _now is not None and _now.hint(text)
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[HUD] no hint: %s: %s", type(ex).__name__, ex)
        return False


def body_scripts(extra: str) -> str:
    """The body's extra scripts plus the big message's (1434) and the hunger's (625), each only with its step. At the end,
    so that the instance numbers of the others stay. Only beside the HUD script, which both hang on. Unchanged while the
    switch is off. HOOK: panels.HudPanels.body_scripts."""
    names = chosen()
    if not names - set(HELPERS) or not extra.strip():
        return extra
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    if str(HUD) not in have:
        return extra
    if _wants_banner(names) and str(MESSAGE) not in have and not banner_fits():
        extra = f"{extra},{MESSAGE}"
    if names & {"bars", "bars0"} and str(HUNGER) not in have and not bars_fit():
        extra = f"{extra},{HUNGER}"
    return extra


def live_state(netid: int, state: dict, entity: int = 0, instances: dict | None = None) -> dict | None:
    """The state of 1434 or 625 as it is to be now; None for every other script, and always while the switch is off or
    `joined` was not called for this join. HOOK: panels.HudPanels.live_state."""
    if _now is None or netid not in (MESSAGE, HUNGER):
        return None
    try:
        return _now.live_state(netid, state, entity, instances or {})
    except Exception as ex:  # noqa: BLE001
        log.error("[HUD] the state of script %d could not be made: %s: %s", netid, type(ex).__name__, ex)
        return None
