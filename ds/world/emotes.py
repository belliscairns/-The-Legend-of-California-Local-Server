"""The game's own emotes: B, the numpad, /emote wave (24 December 2026). OFF BY DEFAULT. NOTHING HERE WAS IN A GAME.

  ALTA_EMOTES=play     step 1. The game's emote script (119) stands on the body. An emote is played by the game's own part
                       "Play Emote": the arms or the whole body, the view from outside for the emotes that have it, the
                       feet that stand still. Asked for by: numpad 1 to 8 (the game's quick slots), /emote wave, and B.
                       B here is OURS: with no wheel yet it plays the emote that was played last (Wave at first).
  ALTA_EMOTES=wheel    step 2. That, and B held shows the game's own wheel with the eight slots; letting B go plays the
                       slot the mouse is on. Only after `play` was seen to work: the wheel leans on two forms more.
  ALTA_EMOTES=1        means play.
  ALTA_EMOTES_BITS=call    with any step: also the bit of the root's two calls (states [4] and [28]). Default: only the
                       outcome of conditions and the link of a started part, the way that was SEEN to work elsewhere
                       (tip_widget.py, run 184311). Try it only when the step alone draws nothing and does not crash.
Each step in a run of its own. Off: nothing is announced, no script is added, every byte is as before.

HOW THE GAME DOES IT (READ emulator_out/swarm4/game-side/reader/out/DR_Emotes.txt; "the client does not predict it": the
server decides, the game shows):
- Root, script 119, on the player's body. [21] B down sets EmoteButtonDown; [27] while it is down the procedure
  DisplaySelectorWidget runs (part RootScript_Proxy0): the wheel WBP_MultiSelectionWheel in the HUD, and for each of the
  eight EmoteListForDisplay one copy of the part RootScript_EachWheelSlot, whose widget says Selected / Deselected /
  PlayEmoteImmediatelyRequested. [46] to [51] B up: EmoteToPlay = EmoteSelected. [13] to [20] the eight quick slot keys set
  EmoteToPlay at once. [3][4] while EmoteToPlay is set the procedure PlayEmote runs (part RootScript_Proxy4); [36] when
  it is finished or aborted EmoteToPlay is empty again. [5] to [11] after an emote seen from outside the view stays
  outside for 0.4 s more.
- Part Proxy4 (PlayEmote): [7] the Animation State (Character_State "Emote", Emote: the emote's AnimationString); [11] it
  is finished after FrameCount/30 s unless the emote loops; [13] to [17] after half a second Cancel, fire, aim or another
  weapon abort it; [19] to [28] an emote with IsThirdPerson is seen from outside, the feet stand still, a move key
  aborts it and the crosshair is away; [29][30] the weapon goes out of the hand unless the emote uses it.
- The eight slots at first ([54]): Wave, Thumbs Up, Thumbs Down, Point, Sit Down, Inspect, Shrug, Dance.

WHAT THE SERVER SENDS (OURS, as red_message.py and horse_window.py do it): all on the player's body, in Simulated form. The
root with the outcome of its conditions; while an emote plays one copy of Proxy4 started by the root, with the emote in
its variable 1 and the outcome of ITS conditions; while the wheel is open one copy of Proxy0 and eight of EachWheelSlot.
The three parts have no number in the game's dictionary: they are announced (20500 to 20502, ANNOUNCING_NUMBERS.md).
ROOM: MEASURED by writing them (tests/test_emotes.py): the root 394 bits, an emote 360 to 500 more, the open wheel 3800
more (each slot is a script of its own, 220 to 290 bits). The server keeps 1500 bits of a world message free for what the
body grows by (server.ROOM_FOR_GROWTH); the wheel is more than that. So an emote and the wheel are only begun when the
world says there is room (world.room_bits - used_bits(), as red_message.py asks); without room B plays the last emote,
as in step `play`, and the log says so.
MEASURED (data/script_state.json, Simulated): 119 = 36 bits, 18 members; Proxy4 = 37 bits, 4 members; Proxy0 = 10 bits, 6
members; EachWheelSlot = 2 bits, 2 members. Which bit is which state: counted in the order of the states' numbers, the way
the reader prints them for Proxy4; for the root the count fits its Remote mask 3d0 (states [5], [8], [9], [10]).

WHAT THE SERVER HAS TO DO ITSELF (25 December 2026, found by reading; before, `play` left it to the game). The scripts of the
body run on what the server tells them: a condition is the bit it is sent, a variable the value it is sent. SEEN: the climbing speed
and the sprint factor are "stack variables" the game would work out itself, and it uses the numbers sent (runs 045902, 035059).
So a word that Proxy4 passes on to ANOTHER script of the body arrives there only when the server tells that script too:
- The arms and the body: Animation State [7], bit 6. It is sent now. SEEN with their bit: the animation states of scripts 9
  (bit 8), 97 (bit 36) and 2798 (bit 29). Without it none was ever sent.
- The view from outside: [22] asks for Force3P, which is Camera3p of script 225 and through it the condition [42], bit 59. The
  server switches it as downed.py does for somebody who lies wounded (SEEN, run 184311): body_state(). Until the 0.4 s after it
  are over; not on a horse, not while down, and not in run_third_person.bat, where the view is outside all the time.
- With the view outside, the pose the server sends of a body that stands would be drawn in place of the emote, and a place told again
  makes the game play its last second once more (downed.quiet). So neither goes out meanwhile: outside(), in ds/server.py.
- The weapon goes out of the hand unless the emote uses it: [30], slot -1. The server puts it away and brings it back, as for a
  bandage (medical.py `hold`, SEEN).
- READ: an emote is a primary action of priority 2 ([4], the root's [12]) and climbing one of priority 3 (DR_Climbing [13]):
  on a ladder none begins, and getting on one ends it.
The emotes themselves: data/emotes.json, from the game's 28 files STUI_Emote_*.

NOT DONE: changing a slot (the edit panel, parts EachEmoteGroup and EachEmote), unlocks (every emote is free), Escape as
Cancel (the wait [13] is never told to be over), the sounds of the wheel, other players seeing it, the dot in the middle of the
screen going away (OverrideReticle is a variable of script 279)."""
from __future__ import annotations

import json
import logging
import os
from functools import lru_cache
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.emotes")

SWITCH, BITS_SWITCH = "ALTA_EMOTES", "ALTA_EMOTES_BITS"
LEVELS = ("play", "wheel")
DATA = Path(__file__).resolve().parents[2] / "data" / "emotes.json"
_PATH = "/Game/Alta/Gameplay/Systems/Emotes/DR_Emotes.DR_Emotes:RootScript"
ROOT = 119
PLAY, WHEEL, SLOT = 20500, 20501, 20502                  # announced numbers of the three parts
PATHS = {PLAY: _PATH + "_Proxy4_Compiled", WHEEL: _PATH + "_Proxy0_Compiled", SLOT: _PATH + "_EachWheelSlot_Compiled"}
SHAPES = {ROOT: (36, 18), PLAY: (37, 4), WHEEL: (10, 6), SLOT: (2, 2)}      # branch bits, members (MEASURED)
# --- the root: members and bits ---
R_SLOTS, R_KEYS, R_OUTRO_WIDGET, R_SELECTED, R_PLAYS, R_INDEX, R_EDITED, R_DOWN, R_OUTRO = 3, 7, 8, 9, 10, 11, 12, 13, 14
R_PLAYING, R_PLAY_CALL, R_OUTRO_BIT, R_WHEEL_BIT, R_WHEEL_CALL = 1 << 2, 1 << 3, 1 << 4, 1 << 29, 1 << 30
R_OUTRO_STATE = 9
# --- Proxy4, PlayEmote ---
P_WIDGET, P_EMOTE = 0, 1
P_IN, P_UNLOCKED, P_MAY_CANCEL, P_ANIMATION, P_CHEST, P_ONCE, P_THIRD, P_NO_WEAPON = (
    1 << 0, 1 << 2, 1 << 3, 1 << 6, 1 << 7, 1 << 8, 1 << 20, 1 << 33)
P_WIDGET_STATE = 27
# --- Proxy0, the wheel, and a slot of it ---
W_MAIN, W_RETICLE, W_IN, W_MAIN_STATE, W_EACH_STATE, W_RETICLE_STATE, W_NODES = 1, 4, 1 << 0, 1, 2, 3, 16
S_INDEX, S_IN, S_WIDGET_STATE = 1, 1 << 0, 0
SELECTED, DESELECTED, PLAY_NOW = "Selected", "Deselected", "PlayEmoteImmediatelyRequested"
# --- instance numbers on the body: above the pinned boxes (6000 to 6003), below 7400. Each wheel and each emote has ten of its own ---
ROOT_AT, FIRST_AT, TURNS = 6100, 6110, 120
# --- keys, ds/world/input_actions.json ---
EMOTE_KEY, QUICK = 29, (60, 61, 62, 63, 64, 65, 66, 67)                  # IA_Emote (B), IA_Emote_Quick_Slot1 to 8 (numpad)
FIRE, AIM, CANCEL = 0, 1, 45
OTHER_WEAPON = frozenset((3, 4, 5, 6, 7, 8, 13, 14, 57))                 # weapons.py: the slots, next, previous, sheathe
MOVES = frozenset((72, 73, 74, 75))
CAMERA, CAMERA_MEMBERS, FIRST_PERSON_BIT, CAMERA_3P = 225, 45, 1 << 59, 36      # as downed.py, SEEN
CANCEL_AFTER, OUTRO_SECONDS = 0.5, 0.4                                   # READ: Proxy4 [13]; the root's [6]
FIRST_SLOTS = ("Wave", "ThumbsUp", "ThumbsDown", "Point", "SitDown", "WeaponInspect", "Shrug", "Dance")     # READ: root [54]

_now = None                                              # the Emotes of the newest join


def level() -> str:
    text = switches.text(SWITCH).strip().lower()
    return "play" if text in ("1", "on", "yes", "true") else text if text in LEVELS else ""


def calls() -> bool:
    return switches.text(BITS_SWITCH).strip().lower() == "call"


@lru_cache(None)
def table() -> dict:
    """{key: what the game's file says of the emote}; {} when data/emotes.json is not there."""
    try:
        return json.loads(DATA.read_text(encoding="utf-8"))["emotes"]
    except (OSError, ValueError, KeyError) as ex:
        log.warning("[EMOTE] no %s (%s): no emotes", DATA.name, type(ex).__name__)
        return {}


def find(word: str) -> str | None:
    """The emote somebody means: by its file's name, its name on the wheel or its slash command; letters only."""
    def plain(text: str) -> str:
        return "".join(c for c in text.lower() if c.isalnum())
    want = plain(word)
    if not want:
        return None
    for key, row in table().items():
        if want in (plain(key), plain(row["name"]), plain(row["slash"])):
            return key
    return None


def _shape(number: int) -> dict | None:
    from . import producer, script_state, sim
    if number == ROOT:
        if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
            sim.load_adic(sim.DEFAULT_ADIC_PATH)
        if len(sim.ADIC_RECORDS) <= ROOT or sim.ADIC_RECORDS[ROOT] != producer.ds_asset_id(_PATH + "_Compiled"):
            return None
        return script_state.state_for(sim.ADIC_RECORDS[ROOT], producer.DS_SYNC_SIMULATED)
    return script_state.state_for(producer.ds_asset_id(PATHS[number]), producer.DS_SYNC_SIMULATED)


@lru_cache(None)
def fits() -> str:
    """"" when the recorded layouts are the ones this file was written for (a value of another kind crashes the game) and
    every emote of the first eight has its number; else what is different."""
    from . import sim
    for number, (bits, members) in SHAPES.items():
        shape = _shape(number)
        if not shape or (shape.get("branch_bits"), shape.get("var_members")) != (bits, members) or not shape.get("var_kinds"):
            return f"script {number} has no layout or another one"
    kinds = {number: [tuple(k) for k in _shape(number)["var_kinds"]] for number in SHAPES}
    lists, asset, handle, number, flag = (16, "14d3e92e0"), (8, "14d394fa0"), "14d394fa0", (4, "14d447968"), (1, "14d447728")
    right = (kinds[ROOT][R_SLOTS] == kinds[ROOT][R_KEYS] == lists and kinds[ROOT][R_SELECTED] == kinds[ROOT][R_PLAYS] == asset
             and kinds[ROOT][R_INDEX] == kinds[ROOT][R_EDITED] == number and kinds[ROOT][R_DOWN] == kinds[ROOT][R_OUTRO] == flag
             and kinds[ROOT][R_OUTRO_WIDGET][1] == kinds[PLAY][P_WIDGET][1] == kinds[WHEEL][W_MAIN][1] == handle
             and kinds[PLAY][P_EMOTE] == asset and kinds[WHEEL][W_RETICLE][1] == handle and kinds[SLOT][S_INDEX] == number)
    if not right:
        return "a variable is of another kind than this was written for"
    rows = table()
    if any(key not in rows for key in FIRST_SLOTS):
        return f"{DATA.name} does not have the first eight emotes"
    if any(not isinstance(sim.ADIC_RECORDS[row["number"]], int) for row in rows.values()):
        return "an emote's number is not in the game's dictionary"
    return ""


def announce() -> bool:
    """Tells the game the numbers of the three parts. -> False when one of the numbers means something else already."""
    from . import producer
    return all(producer.ANNOUNCED.setdefault(number, producer.ds_asset_id(path)) == producer.ds_asset_id(path)
               for number, path in PATHS.items())


class Emotes:
    """One join. `world` has clock and at(); `panels.version` going up sends the body's scripts again."""

    def __init__(self, world, panels, server=None) -> None:
        self.world, self.panels, self.server = world, panels, server
        self._game = getattr(world, "things", None)      # sim.new_game makes a new one: then this join is over
        self.level = level()
        why = fits() if self.level else ""
        if self.level and (why or not announce()):
            log.warning("[EMOTE] left off: %s", why or "an announced number is taken")
            self.level = ""
        self.slots = list(FIRST_SLOTS)
        self.last = FIRST_SLOTS[0]                       # what B plays in step `play`
        self.turn = 0                                    # goes up with every wheel and every emote: fresh instance numbers
        self.playing: str | None = None
        self.since, self.at = 0.0, 0                     # when it began; the instance number of its part
        self.outro_until = 0.0
        self.wheel = 0                                   # the instance number of the open wheel's part, 0 = closed
        self.selected = -1
        self.put_away = 0                                # the weapon slot this put away, to bring back
        self.turned = False                              # the view was put outside for an emote
        self._held: frozenset = frozenset()

    def here(self) -> bool:
        return self._game is getattr(self.world, "things", None)

    def _changed(self) -> None:
        if self.panels is not None:
            self.panels.version += 1

    def _next(self) -> int:
        self.turn += 1
        return FIRST_AT + 10 * (self.turn % TURNS)

    def _room_for(self, begin) -> bool:
        """Does what `begin` adds to the body still fit in a message? `begin` changes this as if it had begun; when there is
        no room the caller takes it back. Without a world that counts its room: yes."""
        from .producer import encode_ds_payload
        room, used = getattr(self.world, "room_bits", None), getattr(self.world, "used_bits", None)
        before = encode_ds_payload(self.parts(3), 2).num_bits
        begin()
        if room is None or not callable(used):
            return True
        return encode_ds_payload(self.parts(3), 2).num_bits - before <= room - used()

    def _riding(self) -> bool:
        return bool(getattr(getattr(self.server, "riding", None), "mounted", False))

    def _climbing(self) -> bool:
        from . import ladders
        made = getattr(ladders, "_now", None)
        return bool(made is not None and made.server is self.server and made.climbing)

    def _lies(self) -> bool:
        health = getattr(self.world, "health", None)
        return health is not None and (health.current <= 0 or bool(getattr(health, "down", False)))

    # --- the hand and the view ---------------------------------------------------------------------------------------
    def _hand(self, row: dict | None) -> None:
        """READ Proxy4 [29][30]: bare hands while an emote plays that does not use the weapon; the weapon is back after it."""
        anim = getattr(self.server, "body_anim", None)
        if anim is None or not hasattr(anim, "select"):
            return
        if row is not None and not row["own_weapon"]:
            if getattr(anim, "wanted", 0):
                self.put_away = anim.wanted
                anim.select(0)
            return
        slot, self.put_away = self.put_away, 0
        if slot and not self._lies() and not getattr(anim, "wanted", 0):
            anim.select(slot)                            # select() itself leaves out a slot that is empty meanwhile

    def outside(self) -> bool:
        """The body is seen from outside now, because of an emote."""
        if self._riding() or self._lies():
            return False
        return bool(self.playing is not None and table()[self.playing]["third"]) or self.world.clock < self.outro_until

    def body_state(self, net: int, state: dict) -> dict:
        """Script 225 with the view from outside, or back as it was. The state it gets is the one sent last."""
        if net != CAMERA or state.get("var_members") != CAMERA_MEMBERS:
            return state
        bits, values = state.get("branch_value", 0), state.get("var_values") or {}
        out = self.outside()
        if out and bits & FIRST_PERSON_BIT:
            self.turned = True
            state = dict(state, branch_value=bits & ~FIRST_PERSON_BIT, var_values={**values, CAMERA_3P: True})
        elif not out and self.turned:
            self.turned = False
            if not self._lies():                         # somebody who lies there is seen from outside: downed.py's
                state = dict(state, branch_value=bits | FIRST_PERSON_BIT, var_values={**values, CAMERA_3P: False})
        else:
            return state
        tracker = getattr(self.server, "body_tracker", None)
        if tracker is not None and not self._lies():
            tracker.feed_view(not out)                   # from where the game reports the body: 160 lower from outside
        return state

    # --- playing ---------------------------------------------------------------------------------------------------
    def play(self, key: str) -> str:
        """Begins this emote, in place of the one that plays. -> a sentence for the chat."""
        row = table().get(key)
        if not self.level or row is None:
            return "Emotes are off (ALTA_EMOTES=play)." if not self.level else f"There is no emote {key}."
        if self._lies() or self._climbing():
            return "Not now."
        from . import emote_unlocks                      # ALTA_EMOTE_UNLOCKS: "" without it
        if (why := emote_unlocks.refuse(self.server, key)):
            return why
        self.close_wheel(quiet=True)
        was = self.playing, self.since, self.at, self.outro_until

        def begin():
            self.playing, self.since, self.at, self.outro_until = key, self.world.clock, self._next(), 0.0
        if not self._room_for(begin):
            self.playing, self.since, self.at, self.outro_until = was
            self._changed()                              # the wheel may have gone
            log.warning("[EMOTE] %s not begun: no room in a message", key)
            return "Not now: too much is going on around you."
        self.last = key
        self._hand(row)
        if not row["looping"]:                           # READ Proxy4 [10][11]: finished after FrameCount/30 s
            turn = self.turn
            self.world.at(self.world.clock + row["frames"] / 30.0, lambda: self._over(turn))
        self._changed()
        log.info("[EMOTE] %s begins%s", key, " (until a key ends it)" if row["looping"] else f", {row['frames'] / 30.0:.1f} s")
        return f"Emote: {row['name']}." if not row["looping"] else f"Emote: {row['name']}. Fire, aim or a move key ends it."

    def _over(self, turn: int) -> None:
        if self.here() and self.playing is not None and turn == self.turn:
            self.stop("it is over")

    def stop(self, why: str = "") -> bool:
        """Ends what plays. READ root [5][6]: after an emote seen from outside the view stays there for 0.4 s more."""
        if self.playing is None:
            return False
        row, self.playing = table()[self.playing], None
        self._hand(None)
        if row["third"]:
            self.outro_until = until = self.world.clock + OUTRO_SECONDS
            self.world.at(until, lambda: self._outro_over(until))
        self._changed()
        log.info("[EMOTE] ends: %s", why or "asked")
        return True

    def _outro_over(self, until: float) -> None:
        if self.here() and self.outro_until == until:
            self.outro_until = 0.0
            self._changed()

    # --- the wheel -------------------------------------------------------------------------------------------------
    def open_wheel(self) -> bool:
        """-> False when it is not shown: the step is `play`, or a message has no room for it (see ROOM at the top)."""
        if self.level != "wheel":
            return False
        if self.wheel:
            return True

        def begin():
            self.wheel, self.selected = self._next(), -1
        if not self._room_for(begin):
            self.wheel = 0
            log.warning("[EMOTE] the wheel is not shown: no room in a message; B plays %s", self.last)
            return False
        self._changed()
        return True

    def close_wheel(self, quiet: bool = False) -> None:
        if self.wheel:
            self.wheel, self.selected = 0, -1
            if not quiet:
                self._changed()

    def click(self, entity: int, instance: int, state: int, event: str) -> bool:
        """An event of a slot's widget (READ EachWheelSlot [0] and its actions [3] to [13])."""
        k = instance - self.wheel - 1
        if not self.wheel or state != S_WIDGET_STATE or not 0 <= k < len(self.slots):
            return False
        if event == SELECTED:
            self.selected = k
        elif event == DESELECTED:
            self.selected = -1 if self.selected == k else self.selected
        elif event == PLAY_NOW:
            self.play(self.slots[k])
            return True
        else:
            return False
        self._changed()
        return True

    # --- the keys --------------------------------------------------------------------------------------------------
    def feed_input(self, buttons, blocked: bool = False):
        """One input of the player. -> the buttons for the parts after this one: no fire or aim while the wheel is open."""
        held = frozenset(buttons)
        pressed, let_go, self._held = held - self._held, self._held - held, held
        if not self.level:
            return buttons
        if self._lies():                                 # also dead without ALTA_DOWNED, when nothing is "blocked"
            self.stop("down")
            blocked = True
        if blocked:                                      # a window is open, or the player lies on the ground
            self.close_wheel()
            return buttons
        if self.playing is not None and self._climbing():
            self.stop("climbing")
        if self.playing is not None and self.world.clock - self.since >= CANCEL_AFTER:      # READ Proxy4 [13] to [17], [23] to [26]
            third = table()[self.playing]["third"]
            if pressed & {CANCEL, FIRE, AIM} or pressed & OTHER_WEAPON or (third and pressed & MOVES):
                self.stop("a key")
        for k, key in enumerate(QUICK):                  # READ root [13] to [20]
            if key in pressed:
                self.play(self.slots[k])
        if EMOTE_KEY in pressed and not self.open_wheel():
            self.play(self.last)                         # OURS, see the top
        if EMOTE_KEY in let_go and self.wheel:           # READ root [46] to [51]
            chosen = self.selected
            self.close_wheel()
            if 0 <= chosen < len(self.slots):
                self.play(self.slots[chosen])
        return [b for b in buttons if b not in (FIRE, AIM)] if self.wheel else buttons

    # --- what the game is told -------------------------------------------------------------------------------------
    def parts(self, entity: int) -> list:
        """The body's rows [(instance number, script, state)] of this file."""
        from .inventory import AssetRef, ListOf
        from .producer import DS_NODES, NodeHandle
        rows, call = table(), calls()
        values: dict = {R_INDEX: float(self.selected), R_EDITED: -1.0}
        bits, out = 0, []
        if self.playing is not None:
            row = rows[self.playing]
            values[R_PLAYS] = AssetRef(row["number"])
            bits |= R_PLAYING | (R_PLAY_CALL if call else 0)
            part = P_IN | P_UNLOCKED | P_MAY_CANCEL | P_ANIMATION
            part |= P_CHEST if row["chest"] > 0 and not self._riding() else 0
            part |= 0 if row["looping"] else P_ONCE
            part |= P_THIRD if row["third"] else 0
            part |= 0 if row["own_weapon"] else P_NO_WEAPON
            told = {P_EMOTE: AssetRef(row["number"])}
            if row["third"]:
                told[P_WIDGET] = NodeHandle(entity, self.at, P_WIDGET_STATE)
            out.append((self.at, PLAY, dict(_shape(PLAY), parent=ROOT_AT, branch_value=part, var_values=told)))
        if self.world.clock < self.outro_until:
            values[R_OUTRO], values[R_OUTRO_WIDGET] = True, NodeHandle(entity, ROOT_AT, R_OUTRO_STATE)
            bits |= R_OUTRO_BIT
        if self.wheel:
            from .tip_widget import index_copies
            keys = _quick_key_numbers()
            values[R_SLOTS] = ListOf(*(AssetRef(rows[key]["number"]) for key in self.slots))
            if keys:
                values[R_KEYS] = ListOf(*(AssetRef(n) for n in keys))
            values[R_DOWN] = True
            if 0 <= self.selected < len(self.slots):
                values[R_SELECTED] = AssetRef(rows[self.slots[self.selected]]["number"])
            bits |= R_WHEEL_BIT | (R_WHEEL_CALL if call else 0)
            DS_NODES.setdefault(WHEEL, W_NODES)          # so that the server's own reader can read the list back
            copies = [(self.wheel + 1 + k, k) for k in range(len(self.slots))]
            out.append((self.wheel, WHEEL, dict(
                _shape(WHEEL), parent=ROOT_AT, branch_value=W_IN, nodes=W_NODES, custom_data={W_EACH_STATE: index_copies(copies)},
                var_values={W_MAIN: NodeHandle(entity, self.wheel, W_MAIN_STATE), W_RETICLE: NodeHandle(entity, self.wheel, W_RETICLE_STATE)})))
            out += [(at, SLOT, dict(_shape(SLOT), parent=self.wheel, branch_value=S_IN, var_values={S_INDEX: float(k)} if k else {}))
                    for at, k in copies]
        root = (ROOT_AT, ROOT, dict(_shape(ROOT), branch_value=bits, var_values=values))
        return sorted([root, *out], key=lambda r: r[0])


@lru_cache(None)
def _quick_key_numbers() -> tuple:
    """The numbers of the eight quick slot keys in the game's dictionary (READ root [55]); () when one has none."""
    from . import producer, sim
    index = {value: n for n, value in enumerate(sim.ADIC_RECORDS) if isinstance(value, int)}
    path = "/Game/Alta/Gameplay/Core/Input/IA_Emote_Quick_Slot{0}.IA_Emote_Quick_Slot{0}"
    numbers = tuple(index.get(producer.ds_asset_id(path.format(k))) for k in range(1, 9))
    return numbers if all(n is not None for n in numbers) else ()


# --- the hooks -------------------------------------------------------------------------------------------------------
def joined(server) -> Emotes | None:
    """At each join (ds/server.py, with the other parts of the screen)."""
    global _now
    before, _now = _now, None
    world, panels = getattr(server, "world", None), getattr(server, "panels", None)
    if not level() or world is None or not callable(getattr(world, "at", None)):
        return None
    _now = emotes = Emotes(world, panels, server)
    if before is not None and before.server is server and before.put_away:       # he left in the middle of one: the weapon is back
        emotes.put_away = before.put_away
        emotes._hand(None)
    if emotes.level:
        emotes._changed()                                # the body's scripts were made before this: they go again, with 119
        log.info("[EMOTE] the game's emotes: %s%s", emotes.level, ", with the calls' bits" if calls() else "")
    return emotes


def _live() -> Emotes | None:
    return _now if _now is not None and _now.level and _now.here() else None


def feed_input(buttons, blocked: bool = False):
    """HOOK: ds/server.py, with the other keys. Never raises: a fault here must not stop the player's keys."""
    emotes = _live()
    if emotes is None:
        return buttons
    try:
        return emotes.feed_input(buttons, blocked)
    except Exception:  # noqa: BLE001
        log.exception("[EMOTE] a key could not be answered")
        return buttons


def feed_click(entity: int, instance: int, state: int, event: str) -> bool:
    """HOOK: panels.HudPanels.feed_click."""
    emotes = _live()
    try:
        return emotes is not None and emotes.click(entity, instance, state, event)
    except Exception:  # noqa: BLE001
        log.exception("[EMOTE] the wheel")
        return False


def outside(server) -> bool:
    """HOOK: ds/server.py. The view is outside because of an emote: no pose and no place of the body goes out meanwhile."""
    emotes = _live()
    return emotes is not None and emotes.server is server and emotes.outside()


def body_state(server, net: int, state: dict) -> dict:
    """HOOK: ds/server.py state_now, after downed.py: the view from outside. The same state without ALTA_EMOTES. Never raises.
    Not named live_state: that is the name of a hook of panels.py."""
    emotes = _live() if net == CAMERA else None
    if emotes is None or emotes.server is not server:
        return state
    try:
        return emotes.body_state(net, state)
    except Exception:  # noqa: BLE001
        log.exception("[EMOTE] the view was left as it was")
        return state


def with_parts(instances: list, entity: int) -> list:
    """The body's script instances with 119 and its parts among them; the same list without ALTA_EMOTES.
    HOOK: ds/server.py, wire_instances. Never raises."""
    emotes = _live()
    if emotes is None:
        return instances
    try:
        if ROOT in {row[1] for row in instances}:
            return instances
        return sorted([*instances, *emotes.parts(entity)], key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001
        log.error("[EMOTE] could not be written: %s: %s", type(ex).__name__, ex)
        return instances


def command(rest: str) -> str:
    """"/emote wave", "/emote stop", "/emote" alone lists them. HOOK: gameplay_commands.cmd_emote."""
    emotes = _live()
    if emotes is None:
        return "Emotes are off (ALTA_EMOTES=play)."
    word = rest.strip()
    if not word or word.lower() == "list":
        from . import emote_unlocks
        return "Emotes: " + ", ".join(sorted(row["slash"].lower() for row in table().values())) + ". /emote stop ends one." \
            + emote_unlocks.note(emotes.server)
    if word.lower() == "stop":
        return "It ends." if emotes.stop("asked in the chat") else "No emote is playing."
    key = find(word)
    return emotes.play(key) if key else f"There is no emote {word}. /emote lists them."
