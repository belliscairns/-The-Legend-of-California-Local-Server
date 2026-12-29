"""The game's own tutorial box on the HUD (top right): the current tip and its counts, drawn by the game (23 December 2026).
NOTHING here was in a game yet. Off without the switch: nothing is announced, no script is added, every byte is as before.

  ALTA_TIP_WIDGET=away    step 1. Script 2886 (DR_TutorialTips) on the body. While the server's tutorial says "you are in a
                          harder area", the game itself draws its box "Head Back to Safety / Return to a Tier 1 area".
                          Nothing new is announced, no record, no copy of a part.
  ALTA_TIP_WIDGET=box     step 2. That, and ONE copy of the part RootScript_EachTip (script 1325) for the current tip, with
                          a record that names only the tip. Expected: the tip's box, with no title.
  ALTA_TIP_WIDGET=title   step 3. That, and the tip's name in the record (a Text). Expected: the box says "Loot Debris".
                          From here on ONE number is announced: 12602 = the text "Content", the name of the text table.
  ALTA_TIP_WIDGET=list    step 4. That, and the objectives inside the record (texts, counts). Nothing more to see: no rows yet.
  ALTA_TIP_WIDGET=rows    step 5. That, and one copy of the part RootScript_EachTipObjective (script 3208) for each
                          objective. Expected: the rows, "Gather Wood 0/5". "1" means the same.
  ALTA_TIP_WIDGET_AWAY=1      for a test run: "away" all the time, so step 1 shows its box where the player stands.
  ALTA_TIP_WIDGET_CONTENT=dictionary   for a test run, from step 3: the text table's name "Content" by its own number in
                          the game's dictionary, which is 0, instead of the announced number 12602. NOT FIRST: that the
                          game knows number 0 is INFERRED, and a text number it does not know crashes it (see below).
Each step holds everything of the one before, so try them in this order, each in a run of its own.
  ALTA_TIP_WIDGET=rowbits step 6 (added 23 December, after the runs; "1" still means rows). ONLY if `rows` was in a game,
                          did not crash and drew no row: rows, and three more bits: bit 7 of the box's copy (its "for
                          each objective" state) and bit 6 (its widget state), and bit 1 of every row's copy (the row's
                          widget state). See WHY THE ROWS WERE NOT DRAWN below.

WHY THE ROWS WERE NOT DRAWN (23 December, after the runs 093004, 093649, 093731, 093813, 094340, 094453)
  SEEN (events.txt of each run, the line "[TIP] the tutorial box: step ..."): the steps that were in a game are away, box,
  title and list. Run 093813 and the two runs with everything on were `list`, and run_everything.bat line 39 says `list`.
  Step `list` sends the objectives INSIDE the record and NO copy of the part 3208, and that is what its line above says
  ("Nothing more to see: no rows yet"). The step that sends the row copies, `rows`, was never in a game. So nothing is
  broken that a run has shown; the rows were never sent. client1.log of run 093813 has no line about scripts 2886, 1325
  or 3208 and no "summary-type-mismatch" (the game logs nothing when a part it waits for is missing).
  READ, and it says the game does not make the rows itself: 1472c5b40 fills the list of a "for each index" state from what
  the server left for it, and its caller 147693fa3 (line 127) only compares each listed copy's index with the Count it
  works out from TipStatus.ObjectiveStatus. No copy listed, no row.
  What the runs did show for `rows` (SEEN): the box hangs in the HUD's "Objectives" place and reads its title out of the
  record the server sent (tiplist.png), so the parent handle, the record and a Text inside a record are right.
  Still not SEEN: the list of copies for "for each index" and a copy whose parent is itself a copy.
  `rowbits` is the second try. READ ghidra/out/step6/q6branch/NOTES.md section 2: a "for each index" state takes its bit
  as bit 0 of a "generic set" (1 switches one list of children on, 0 another; only bits from 1 up can read a list that
  is not there, and this state has one bit: MEASURED, 11 in all). What a widget state's bit switches is NOT READ (the
  notes list no handler for it); as 0 the widget is drawn and the states under it run (SEEN: this box; the challenge
  window's tabs under 932's frame, whose bit 16 windows.py never sends). As 1 it was never in a game (mail_window.py
  sends such bits only with ALTA_MAIL_WINDOW_BITS=all, which no events.txt of 23 December names). So `rowbits` is a GUESS with three
  unknowns at once: a run of its own, and expect that it may close the game.

PINNED BOXES (ds/world/hud_track.py, ALTA_HUD_TRACK=pin or pinrows): more boxes of the same kind under the tutorial's, one
  for each pinned challenge. A box is one more copy of 1325 whose record names the challenge; its asset is put at the end
  of AllTips so that the "for each" has a value for it. OURS: the real game draws a pinned challenge with another widget
  (script 932), this one says "TUTORIAL" above the title. With `pin` alone (ALTA_TIP_WIDGET off) only script 2886 and
  the pinned boxes go out, no tutorial box.

The counts come from ds/world/tutorial.py (ALTA_TUTORIAL=1; its module variable `_live`). Without it the box shows the
first tip with nothing done, so the box can be tried alone.

WHERE EVERY NUMBER COMES FROM (READ = a file on this disk; "reader" = emulator_out/swarm4/game-side/reader/out)
  2886, on the body                 READ reader/DR_TutorialTips.txt line 4; reader/index.tsv line 8560 "created by DR_PlayerBody".
  its 4 variables as Simulated      READ the same file, lines 6 to 13: 0 AllTips, 1 CompletedTips (lists of assets), 2 CurrentTip
                                    (an asset), 3 AwayFromStarterZone (true/false). MEASURED data/script_state.json: 8 rows, mask c3.
  its conditions                    READ the same file: state [0] bit 0 (the setting DSS_ShowTutorial), [5] bit 4 (tips are left),
                                    [7] bit 5 (away), [13] bit 10 (cheats, stays off). 11 bits.
  "Head Back to Safety"             READ line 96 and the part RootScript_ReturnToTier1 (line 196 on): state [11] is "Predicting
                                    Client Only" under 7.WhileTrue, its two widgets use fixed texts. The game runs it itself.
  the tip's box                     READ part RootScript_EachTip (line 127 on): state [4], widget WBP_TutorialTracking, parent
                                    Self().IHUD.WIdgetHandles.Objectives, Title: TipStatus.Name; it stores its handle in Widget.
                                    Variables: 0 TipStatus (a record), 1 Widget, 2 Tip, 3 FadeOut. One copy for each tip: root
                                    state [4], "For Each Value State" over assets. MEASURED script_state.json key
                                    e3ebab77281d16a0 = producer.ds_asset_id(EACH_TIP): 4 members, 11 bits.
  1325 and 3208                     MEASURED: data/Alta.adic holds the asset ids of the two parts at these places
                                    (producer.ds_asset_id of EACH_TIP and EACH_OBJECTIVE). The reader's print says "NetId
                                    none" for them; that is the print's fault. The part ReturnToTier1, which the game runs
                                    alone, has no number in the dictionary: the dictionary has the parts a server sends.
  its conditions                    READ: [0] "not completed" is bit 1, [2] "Tip == CurrentTip" and [3] "away" follow the Criteria
                                    State [1]. MEASURED: that state has two bits (11 bits in all here; 5 in all in the part
                                    RootScript_EachChallenge of DR_ChallengeSetWrapper, which has one such state and three
                                    one-bit states). So [2] is bit 4 and [3] is bit 5.
  the Criteria State's two bits     READ (reviewer) emulator_out/ghidra/out/step6/tipwidget/148f1cb80.c, the one two-bit branch
                                    handler that uses the offsets 0x28, 0x40 and 0x58, which are WhileRunning, WhileComplete and
                                    OnComplete of Alta::FDeclareScript_State_Criteria_Base (READ types_live.txt lines 6723 to
                                    6729): the two bits are ONE number. 0 = running (WhileRunning on, the box hangs under it),
                                    1 = complete (WhileComplete on: the game then adds the tip to its own CompletedTips and
                                    fires its telemetry action), 2 = fires OnComplete, 3 = nothing. So 0 is right and is sent;
                                    there is no knob for these bits any more. That this handler is the Criteria State's is
                                    INFERRED from the three offsets; the handler itself was not followed from the state.
  the Simulated branch masks        MEASURED data/script_state.json "branch_masks": 2886 = 67b (bits 0, 1, 3 to 6, 9, 10 are
                                    taken from the server), 1325 = 7ff (all), 3208 = 7.
  the parent, HUD handle            READ reader/DR_PlayerBody_HUD.txt lines 265 to 280: script 279, state [42] hands out
                                    WIdgetHandles.Objectives = variable 8, which state [46] fills. ds/world/links.py sends
                                    that handle already (MADE[279][8] = 46).
  the rows                          READ part RootScript_EachTipObjective (line 157 on): widget WBP_JournalObjective, parent
                                    ^Widget; variables 0 Objective (a record), 1 idx. One copy for each objective: state [5] of
                                    EachTip, "For Each Index State". MEASURED script_state.json key 1d04ab77281d16a0: 2 members, 6 bits.
  records 238 and 236               READ emulator_out/ghidra/out/step6/i1items/global_types.json (the running game's own list
                                    of record types, written down on 22 December): 238 = CriteriaGuid, Name, Description,
                                    IsComplete, ObjectiveStatus, StaticCriteriaAsset, CompletedUnixSeconds; 236 = ObjectiveGuid,
                                    Text, Description, CountComplete, CountTotal, IsOptional, IsComplete, Trigger.
  the tips, their texts' keys       READ data/tutorial.json (name_key, text_key, netid). MEASURED: all 11 name keys and all 27
                                    objective keys have a number in the game's dictionary (data/Alta.adic), "Content" is number 0.
  the list of copies, for assets    READ emulator_out/ghidra/out/step6/q1money/1472c86f0.c (purse.py uses it; SEEN, run 145804).
  the list of copies, for indices   READ emulator_out/ghidra/out/step6/tipwidget/1472c5b40.c (new): for each copy a 1, the
                                    instance number as a difference (146f1e930), then the index as a small number
                                    (`0`+4 bits, `10`+8, `110`+32, `111` = 0), and a 0 at the end. READ (reviewer)
                                    tipwidget/147693fa3.c, its caller: right after the list it works a Number out, turns it
                                    into a whole number and compares each copy's stored number with it. That is "Count" and
                                    "index", so this is the for-each-index state.
  the instance difference           READ q1money/146f1e930.c: `111` = 0, `0` sign 4 bits, `10` sign 8 bits, `110` sign 32 bits.
                                    purse.py writes 16 bits in the last case; that is only right below 256. Here it is 32.

FORMS AND THEIR STANDING
  SEEN   a list of assets and an asset as variables (windows.py, the list of open windows); a node handle (links.py);
         a record as a variable and a list of records (people.py, run 161752); a number and a true/false in a record;
         copies of a "for each asset" part by its dictionary number (purse.py, script 801, run 145804); only the
         conditions' bits have to be sent for a widget to be drawn (run 184311).
  INFERRED, so each has its own step
         step 1: that a "Predicting Client Only" part starts in our game when the server sets the condition above it.
         step 1 and on: that the game, which runs the body's scripts itself in this mode, comes to the same answers as
                 the bits sent: condition [0] asks the game's own setting DSS_ShowTutorial through the controller, and
                 "away" is worked out from a sub zone the server never sends. If the game says no, nothing is drawn.
         step 2: that the game keeps the record it is sent and does not work the tip's status out itself (READ
                 e3ecsdeps/state_kind_chain.json: _State_Criteria_Static has no job on the game's side); that
                 Self().IHUD.WIdgetHandles.Objectives is found by a script other than the HUD's own (no such reader was
                 SEEN yet, hud-status.md says the same).
         step 3: a Text inside a record, written member by member: table name, key, "is a format" (the same form as
                 challenge_window.GameText, which was not in a game either). The table's name goes under the announced
                 number 12602 (announced texts are SEEN, run 184311). With the knob it goes as dictionary number 0:
                 READ 149e949e0 and 148b063f0: a text is 'Str ', a 1, its number, and a number that is not in the
                 game's table makes it read address 8. That number 0 is in that table is INFERRED.
         step 5: the list of copies for "for each index" (READ, see above; never sent to a game before).
A completed tip keeps its box for 2 seconds: every tick, then FadeOut (READ EachTip states 6 to 9; tutorial.Tutorial.closing).
NOT DONE: the marker entity 4135 on the map, the
descriptions of the objectives (their keys are not in the dictionary), the setting DSS_ShowTutorial in the options menu
(/tutorial off does the same here: bit 0 goes off and the box goes away)."""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.tip_widget")

SWITCH, AWAY_SWITCH, CONTENT_SWITCH = "ALTA_TIP_WIDGET", "ALTA_TIP_WIDGET_AWAY", "ALTA_TIP_WIDGET_CONTENT"
LEVELS = ("away", "box", "title", "list", "rows")
MORE_BITS = "rowbits"                                            # a sixth step: rows, and the bits of three more states
TIP_WIDGET_BIT, TIP_ROWS_BIT, OBJECTIVE_WIDGET_BIT = 1 << 6, 1 << 7, 1 << 1      # only sent with `rowbits`
PIN_FIRST, PIN_MOST = 6000, 4                                    # instance numbers of the pinned boxes; how many at most
HUD = 279
TIPS, TIPS_MEMBERS, TIPS_BITS, TIPS_NODES = 2886, 4, 11, 24      # DR_TutorialTips: 17 states + 7 actions
ALL_TIPS, COMPLETED_TIPS, CURRENT_TIP, AWAY = 0, 1, 2, 3         # its variables as Simulated
SHOWN_BIT, LEFT_BIT, AWAY_BIT = 1 << 0, 1 << 4, 1 << 5           # its conditions [0], [5], [7]
EACH_STATE = 4                                                   # its "for each tip"
_PATH = "/Game/Alta/Gameplay/Systems/Tutorial/TutorialTips/DR_TutorialTips.DR_TutorialTips:"
EACH_TIP, EACH_OBJECTIVE = _PATH + "RootScript_EachTip_Compiled", _PATH + "RootScript_EachTipObjective_Compiled"
TIP_NUMBER, OBJECTIVE_NUMBER = 1325, 3208                        # the two parts' own numbers in the game's dictionary
CONTENT_NUMBER = 12602                                           # announced from step title on (not with ..._CONTENT=dictionary);
#                                                                  05-entity-sync/ANNOUNCING_NUMBERS.md (this module's range: 12600 to 12649)
TIP_MEMBERS, TIP_BIT_COUNT, TIP_NODES = 4, 11, 16                # the part EachTip: 13 states + 3 actions
TIP_STATUS, TIP_WIDGET, TIP_ASSET, TIP_FADE = 0, 1, 2, 3         # its variables
TIP_LINKED, TIP_OPEN, TIP_CURRENT, TIP_AWAY = 1 << 0, 1 << 1, 1 << 4, 1 << 5     # the link to the root, and conditions [0], [2], [3]
TIP_WIDGET_STATE, TIP_ROWS_STATE = 4, 5                          # the box, and its "for each objective"
OBJECTIVE_MEMBERS, OBJECTIVE_BIT_COUNT = 2, 6                    # the part EachTipObjective
OBJECTIVE_RECORD, OBJECTIVE_INDEX, OBJECTIVE_LINKED = 0, 1, 1 << 0
STATUS, STATUS_MEMBERS = 238, 7                                  # Criteria_Status in the game-wide list of record types
S_NAME, S_COMPLETE, S_OBJECTIVES, S_ASSET = 1, 3, 4, 5
OBJECTIVE, OBJECTIVE_RECORD_MEMBERS = 236, 8                     # Criteria_ObjectiveStatus
O_TEXT, O_HAVE, O_TOTAL, O_OPTIONAL, O_COMPLETE = 1, 3, 4, 5, 6
TEXT_TABLE = "Content"
FIRST_INSTANCE, PER_TIP = 2000, 16                               # above the body's other scripts (downed.py: 1000 and up)
LOOK = 0.5                                                       # seconds between two looks at what the tutorial counted
_STRUCT, _NUMBER, _BOOL = "14d394fa0", "14d447968", "14d447728"
_OFF = ("", "0", "off", "no", "false")
_warned: set = set()
_now: "_Join | None" = None                                      # of the newest join: the server has one player
_demo: dict | None = None


def level(text: str | None = None) -> str:
    """"" (off) or one of LEVELS, as ALTA_TIP_WIDGET says now."""
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    if text in _OFF:
        return ""
    if text in ("1", "on", "yes", "true"):
        return LEVELS[-1]
    if text in LEVELS or text == MORE_BITS:
        return text
    if text not in _warned:
        _warned.add(text)
        log.warning("%s=%r is none of %s: it stays off", SWITCH, text, ", ".join(LEVELS))
    return ""


def _at(lvl: str, step: str) -> bool:
    lvl = LEVELS[-1] if lvl == MORE_BITS else lvl        # rowbits holds everything of rows
    return bool(lvl) and LEVELS.index(lvl) >= LEVELS.index(step)


def pin_level() -> str:
    """"" or the step the pinned boxes of hud_track.py are written at ("list": box and title; "rows" or "rowbits": and the
    rows). Never raises: without that module, or with its switch off, there are no pinned boxes."""
    try:
        from . import hud_boxes, hud_track
        return hud_track.box_level() or hud_boxes.level()        # ALTA_HUD_BOXES: the job and the mission
    except Exception:  # noqa: BLE001
        return ""


def pinned() -> list:
    """The pinned boxes as hud_track.py has them now: dicts in the shape of a tip ("key", "netid", "name_key",
    "objectives" [{"text_key", "count", "optional"}], "counts", "done"). [] when there are none."""
    try:
        from . import hud_boxes, hud_track
        return hud_boxes.with_boxes(list(hud_track.boxes())[:PIN_MOST], PIN_MOST)
    except Exception:  # noqa: BLE001
        return []


def _recorded(asset_id: int) -> dict | None:
    from . import producer, script_state
    return script_state.state_for(asset_id, producer.DS_SYNC_SIMULATED)


def _dictionary():
    from . import sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return sim.ADIC_RECORDS


def _kinds(shape: dict) -> list:
    return [tuple(k) for k in shape.get("var_kinds") or ()]


def kinds_fit(lvl: str = "rows") -> str:
    """"" when the game's recorded layouts are what this file was written for; else what is different. Nothing is sent then."""
    from . import producer
    records = _dictionary()
    if len(records) <= TIPS:
        return "the game's dictionary is not there"
    root, hud = _recorded(records[TIPS]), _recorded(records[HUD])
    if not root or not hud:
        return f"the layout of script {TIPS} or {HUD} is not recorded (data/script_state.json)"
    kinds = _kinds(root)
    if (root.get("var_members"), root.get("branch_bits"), len(kinds)) != (TIPS_MEMBERS, TIPS_BITS, TIPS_MEMBERS):
        return f"script {TIPS} has another layout"
    lists = {kinds[ALL_TIPS], kinds[COMPLETED_TIPS], (_kinds(hud) + [None] * 4)[3]}      # 279's VisiblePanels: a list of assets
    if len(lists) != 1 or kinds[CURRENT_TIP] != (8, _STRUCT) or kinds[AWAY][1] != _BOOL:
        return f"the variables of script {TIPS} are of other kinds"
    if _at(lvl, "box"):
        if len(records) <= OBJECTIVE_NUMBER or records[TIP_NUMBER] != producer.ds_asset_id(EACH_TIP):
            return f"number {TIP_NUMBER} of the dictionary is not the part EachTip"
        tip = _recorded(producer.ds_asset_id(EACH_TIP))
        if not tip or (tip.get("var_members"), tip.get("branch_bits")) != (TIP_MEMBERS, TIP_BIT_COUNT):
            return "the part EachTip has another layout, or none is recorded"
        if _kinds(tip) != [(112, _STRUCT), (16, _STRUCT), (8, _STRUCT), (1, _BOOL)]:
            return "the variables of the part EachTip are of other kinds"
    if _at(lvl, "rows"):
        if records[OBJECTIVE_NUMBER] != producer.ds_asset_id(EACH_OBJECTIVE):
            return f"number {OBJECTIVE_NUMBER} of the dictionary is not the part EachTipObjective"
        row = _recorded(producer.ds_asset_id(EACH_OBJECTIVE))
        if not row or (row.get("var_members"), row.get("branch_bits")) != (OBJECTIVE_MEMBERS, OBJECTIVE_BIT_COUNT):
            return "the part EachTipObjective has another layout, or none is recorded"
        if _kinds(row) != [(112, _STRUCT), (4, _NUMBER)]:
            return "the variables of the part EachTipObjective are of other kinds"
    return ""


def _announced_content() -> bool:
    """The table's name goes under the announced number (the default), not as dictionary number 0."""
    return switches.text(CONTENT_SWITCH).strip().lower() != "dictionary"


def wanted_numbers(lvl: str) -> dict:
    """{number: what it stands for} this step has to announce: from step title on the text table's name (not with the
    test knob). The scripts and the texts' keys have numbers of their own in the game's dictionary."""
    return {CONTENT_NUMBER: TEXT_TABLE} if (_at(lvl, "title") or pin_level()) and _announced_content() else {}


def announce(lvl: str | None = None) -> bool:
    """At the join, BEFORE the body's scripts are put together: has the table's name announced from the next
    message on. -> True when everything this step uses is known to the game then. A number the game was never told about
    crashes it, so nothing is sent without this, and never when the number means something else already."""
    from . import producer
    wanted = wanted_numbers(level() if lvl is None else lvl)
    if any(producer.ANNOUNCED.get(number, thing) != thing for number, thing in wanted.items()):
        log.error("[TIP] the number %s is taken by something else: the box is not sent", sorted(wanted))
        return False
    producer.ANNOUNCED.update(wanted)
    producer.DS_NODES.setdefault(TIPS, TIPS_NODES)       # so that the server's own reader of its messages can read the
    producer.DS_NODES.setdefault(TIP_NUMBER, TIP_NODES)  # two lists of copies back (producer.decode_ds_data)
    return True


def _is_announced(lvl: str) -> bool:
    from . import producer
    return all(producer.ANNOUNCED.get(number) == thing for number, thing in wanted_numbers(lvl).items())


# ---- what the tutorial counted ---------------------------------------------------------------------------------
def view() -> dict:
    """{"on", "tips", "done" (keys), "tip" (the current one or None), "counts" (of the current one), "away"}: from the
    server's tutorial when there is one, else the first tip with nothing done."""
    global _demo
    live = None
    try:
        from . import tutorial
        live = tutorial._live if tutorial._live is not None and not tutorial._live.stopped else None
        if live is None and _demo is None:
            _demo = tutorial.data()
    except Exception as ex:  # noqa: BLE001 - no tutorial module, or no table: then there is nothing to show
        if "table" not in _warned:
            _warned.add("table")
            log.warning("[TIP] no tips to show: %s: %s", type(ex).__name__, ex)
    forced = switches.on(AWAY_SWITCH)
    if live is None:
        tips = (_demo or {}).get("tips") or []
        tip = tips[0] if tips else None
        return {"on": bool(tips), "tips": tips, "done": (), "tip": tip,
                "counts": [0] * len(tip["objectives"]) if tip else [], "away": forced and bool(tips)}
    closing = getattr(live, "closing", None)
    closing = closing() if callable(closing) and not forced and switches.on("ALTA_TIP_FADE") else None
    if closing is not None:                              # just completed: the game keeps its box for 2 s, ticked, then fading
        tip, fading = closing
        return {"on": bool(live.on), "tips": live.tips, "done": tuple(k for k in live.done if k != tip["key"]), "tip": dict(tip, done=True),
                "counts": list(live.counts.get(tip["key"], ())), "away": False, "fading": fading}
    tip = live.current()
    return {"on": bool(live.on), "tips": live.tips, "done": tuple(live.done), "tip": tip,
            "counts": list(live.counts.get(tip["key"], ())) if tip else [], "away": bool(tip) and (forced or bool(live.away))}


def signature(seen: dict | None = None) -> tuple:
    seen = view() if seen is None else seen
    told = (seen["on"], seen["done"], seen["tip"]["key"] if seen["tip"] else None, tuple(seen["counts"]), seen["away"])
    if seen["tip"] and seen["tip"].get("done"):
        told += ("ending", bool(seen.get("fading")))
    pins = tuple((p["key"], tuple(p.get("counts") or ()), bool(p.get("done"))) for p in pinned()) if pin_level() else ()
    return told + (pins,) if pins else told


# ---- values ------------------------------------------------------------------------------------------------------
class GameText:
    """A text of the game's own text tables (Alta::FDSText) inside a record: FileId, StringKey, IsFormattedString, member by
    member, each String by its number. The same form as challenge_window.GameText."""

    def __init__(self, table_number: int, key_number: int) -> None:
        self.table_number, self.key_number = table_number, key_number

    def write_delta(self, p) -> int:
        from .inventory import Asker
        from .producer import Text
        q = Asker(p)
        q.yes()                                          # FileId changed
        q.noes = Text(self.table_number).write_delta(p)
        q.yes()                                          # StringKey changed
        q.noes = Text(self.key_number).write_delta(p)
        q.no()                                           # IsFormattedString stays false
        return q.noes


def text_of(key: str | None):
    """The text with this key of the table Content, or None when the game's dictionary has no number for the key."""
    from .body_anim import dictionary_number
    _dictionary()
    table = CONTENT_NUMBER if _announced_content() else dictionary_number(TEXT_TABLE)
    number = dictionary_number(key) if key else None
    if table is None or number is None:
        if key and key not in _warned:
            _warned.add(key)
            log.warning("[TIP] the game's dictionary has no number for the text %r: it is left out", key)
        return None
    return GameText(table, number)


def objective_record(objective: dict, have):
    """One Criteria_ObjectiveStatus: its text and how far it is."""
    from .inventory import StructOf
    total = max(0, int(objective.get("count", 1)))
    have = max(0, min(total, int(have or 0)))
    values = {O_TEXT: objective.get("own_text") or text_of(objective.get("text_key")), O_HAVE: float(have), O_TOTAL: float(total),
              O_OPTIONAL: bool(objective.get("optional")), O_COMPLETE: have >= total}
    return StructOf(OBJECTIVE, OBJECTIVE_RECORD_MEMBERS, {k: v for k, v in values.items() if v is not None})


def status_record(tip: dict, counts, lvl: str):
    """The tip's Criteria_Status, as far as this step goes."""
    from .inventory import AssetRef, ListOf, StructOf
    values = {S_ASSET: AssetRef(int(tip["netid"]))}
    if tip.get("done"):                                  # a pinned box, or a tip in the 2 seconds after it is completed
        values[S_COMPLETE] = True
    if _at(lvl, "title"):
        name = tip.get("own_name") or text_of(tip.get("name_key"))
        if name is not None:
            values[S_NAME] = name
    if _at(lvl, "list"):
        values[S_OBJECTIVES] = ListOf(*(objective_record(o, have) for o, have in zip(tip["objectives"], counts)))
    return StructOf(STATUS, STATUS_MEMBERS, values)


def asset_copies(copies: list):
    """What a "for each asset" state is told about its copies: [(instance number, NetId of its asset)]. As
    purse.copies_list, but the instance numbers may be above 255 (READ 146f1e930: 32 bits there, not 16)."""
    from .inventory import Asker, TAG_DSAS, _write_count_delta
    from .producer import BitWriter
    records = _dictionary()
    w, before = BitWriter(), 0
    for number, netid in copies:
        w.write_bit(1)                                   # one more
        _write_count_delta(w, number - before)
        before = number
        w.write_bit(1)                                   # the value changed (a generic delta against nothing)
        q = Asker(w)
        for _ in range(3):                               # the struct, element 0, its member Value
            q.yes()
        q.yes(TAG_DSAS)
        raw = records[netid]
        w.write_bits(raw & 0xFFFFFFFF, 32)               # in this list alone an asset is its 8 raw bytes (purse.py)
        w.write_bits(raw >> 32, 32)
        q.yes()                                          # the end
    w.write_bit(0)
    return w


def index_copies(copies: list):
    """What a "for each index" state is told about its copies: [(instance number, index)]. READ 1472c5b40."""
    from .inventory import _write_count_delta
    from .producer import BitWriter, write_small
    w, before = BitWriter(), 0
    for number, index in copies:
        w.write_bit(1)                                   # one more
        _write_count_delta(w, number - before)
        before = number
        write_small(w, index)
    w.write_bit(0)
    return w


# ---- one join ----------------------------------------------------------------------------------------------------
class _Join:
    def __init__(self, lvl: str, world=None, panels=None, pins: str = "") -> None:
        self.level, self.world, self.panels = lvl, world, panels
        self.pins = pins                                 # "" or the step of the pinned boxes, as it was at the join
        self.told = signature()
        self.shown: str | None = None                    # the key of the tip whose copy is out
        self.turn = -1                                   # goes up with every other tip: each copy has numbers of its own
        self.pin_keys: tuple = ()                        # the pinned boxes that are out, in their order
        self.pin_turn = -1                               # goes up whenever they are others: new numbers then
        self.failed = False

    def here(self) -> bool:
        """Still the newest join (body_scripts makes a new one each time), and the switches still say these steps."""
        return _now is self and level() == self.level and pin_level() == self.pins

    def look(self) -> None:
        """Twice a second: when the tutorial counted something, the body's scripts go out again."""
        if not self.here():
            return
        try:
            now = signature()
            if now != self.told:
                self.told = now
                changed = getattr(self.panels, "_changed", None)
                if callable(changed):
                    changed()
        except Exception:  # noqa: BLE001 - a fault here must not stop the world, and is not written twice a second
            if not self.failed:
                self.failed = True
                log.exception("[TIP] a look at the tutorial failed; further ones are not logged")
        at = getattr(self.world, "at", None)
        if callable(at):
            at(self.world.clock + LOOK, self.look)

    def first_instance(self, key: str) -> int:
        if key != self.shown:
            self.shown, self.turn = key, self.turn + 1
        return FIRST_INSTANCE + PER_TIP * self.turn

    def build(self, instances: list, entity: int) -> list:
        from . import producer
        from .inventory import AssetRef, ListOf
        from .producer import NodeHandle
        others = without_tip(instances)
        at = next((k for k, row in enumerate(others) if row[1] == TIPS and len(row) > 2 and row[2]
                   and row[2].get("var_members") == TIPS_MEMBERS), None)
        if at is None:
            return others
        own, _, state = others[at]
        seen = view()
        tip, lvl = seen["tip"], self.level
        on = bool(lvl) and seen["on"] and tip is not None            # no step of the tutorial's own: pinned boxes only
        bits = ((SHOWN_BIT if seen["on"] else 0) | (LEFT_BIT if tip else 0) | (AWAY_BIT if on and seen["away"] else 0)) if lvl else 0
        by_key = {t["key"]: int(t["netid"]) for t in seen["tips"]}
        pins = [p for p in pinned() if int(p["netid"]) not in by_key.values()] if self.pins and _is_announced("title") else []
        if pins:                                         # they hang under the same two conditions as a tip's box
            bits |= SHOWN_BIT | LEFT_BIT
        values = {ALL_TIPS: ListOf(*(AssetRef(n) for n in [*by_key.values(), *(int(p["netid"]) for p in pins)]))}
        done = [AssetRef(by_key[k]) for k in seen["done"] if k in by_key]
        if done:                                         # an empty list is what the game has anyway
            values[COMPLETED_TIPS] = ListOf(*done)
        if tip:
            values[CURRENT_TIP] = AssetRef(int(tip["netid"]))
        if on and seen["away"]:
            values[AWAY] = True
        root = {k: v for k, v in state.items() if k not in ("custom_data", "nodes")}
        root.update(branch_value=bits, var_values=values)
        copies, told = [], []                            # the copies, and what the root's "for each" is told of them

        def box_of(one: dict, counts, first: int, step: str, away: bool) -> None:
            """One box: a copy of 1325 and, from step rows on, a copy of 3208 for each of its objectives."""
            more = step == MORE_BITS
            shape = _recorded(producer.ds_asset_id(EACH_TIP))
            box = dict(shape, parent=own, branch_value=TIP_LINKED | TIP_OPEN | TIP_CURRENT   # Criteria State: 0, running
                       | (TIP_AWAY if away else 0) | (TIP_WIDGET_BIT | TIP_ROWS_BIT if more else 0),
                       var_values={TIP_STATUS: status_record(one, counts, step),
                                   TIP_WIDGET: NodeHandle(entity, first, TIP_WIDGET_STATE),
                                   TIP_ASSET: AssetRef(int(one["netid"]))})
            if one.get("fading"):
                box["var_values"][TIP_FADE] = True       # READ: StartFadeOut of the box
            told.append((first, int(one["netid"])))
            copies.append((first, TIP_NUMBER, box))
            if _at(step, "rows"):
                rows = [(first + 1 + i, i) for i in range(len(one["objectives"]))]
                box.update(nodes=TIP_NODES, custom_data={TIP_ROWS_STATE: index_copies(rows)})
                line = _recorded(producer.ds_asset_id(EACH_OBJECTIVE))
                for number, i in rows:
                    held = {OBJECTIVE_RECORD: objective_record(one["objectives"][i], counts[i])}
                    if i:
                        held[OBJECTIVE_INDEX] = float(i)
                    copies.append((number, OBJECTIVE_NUMBER, dict(
                        line, parent=first, branch_value=OBJECTIVE_LINKED | (OBJECTIVE_WIDGET_BIT if more else 0),
                        var_values=held)))

        if on and _at(lvl, "box") and _is_announced(lvl):
            box_of(dict(tip, fading=bool(seen.get("fading"))), seen["counts"], self.first_instance(tip["key"]), lvl, seen["away"])
        else:
            self.shown = None                            # the box is away: when it comes back it gets new numbers, as
            #                                              the bleeding-out script does for each fall (downed.py, SEEN)
        keys = tuple(p["key"] for p in pins)
        if keys != self.pin_keys:                        # other boxes than before: every one of them gets new numbers
            self.pin_keys, self.pin_turn = keys, self.pin_turn + (1 if keys else 0)
        for k, pin in enumerate(pins):
            counts = (list(pin.get("counts") or ()) + [0] * len(pin["objectives"]))[:len(pin["objectives"])]
            box_of(pin, counts, PIN_FIRST + PER_TIP * (self.pin_turn * PIN_MOST + k), self.pins, False)
        if told:
            root.update(nodes=TIPS_NODES, custom_data={EACH_STATE: asset_copies(told)})
        out = list(others)
        out[at] = (own, TIPS, root)
        return out + copies


def body_scripts(extra: str, world=None, panels=None) -> str:
    """The body's extra scripts plus 2886, at the end, so the numbers of the others stay. Announces what the step needs
    and begins to look at the tutorial. Unchanged without the switch, without the HUD script, and when a layout is not the
    recorded one. HOOK: ds/server.py, where the body's scripts are put together."""
    global _now
    _now = None
    lvl, pins = level(), pin_level()
    if not lvl and not pins:
        return extra
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    if str(HUD) not in have or str(TIPS) in have:
        return extra
    try:
        why = kinds_fit(lvl if not pins or (lvl and _at(lvl, "rows")) else pins if _at(pins, "rows") or not _at(lvl, "box") else lvl)
        if why:
            log.warning("[TIP] %s is left out: %s", SWITCH, why)
            return extra
        if not announce(lvl):
            return extra
        _now = _Join(lvl, world, panels, pins)
        at = getattr(world, "at", None)
        if callable(at):
            at(world.clock + LOOK, _now.look)
    except Exception as ex:  # noqa: BLE001 - the join must go on without the box
        log.warning("[TIP] %s is left out: %s: %s", SWITCH, type(ex).__name__, ex)
        _now = None
        return extra
    log.info("[TIP] the tutorial box: step %s, script %d on the body%s", lvl or "none", TIPS,
             f"; pinned boxes at step {pins}" if pins else "")
    return f"{extra},{TIPS}"


def again() -> None:
    """The box is made anew, with new numbers: join_fade.py calls this when the loading is over. The first box is made while
    the game still loads, under its loading screen; whether it is always seen afterwards is only known for a direct start
    (run 011759: the game made it, the owner said there was none). Nothing without the switch. Never raises."""
    if not switches.on("ALTA_TIP_AGAIN") or _now is None or not _now.here():
        return
    _now.shown = None
    changed = getattr(_now.panels, "_changed", None)
    if callable(changed):
        try:
            changed()
        except Exception as ex:  # noqa: BLE001
            log.warning("[TIP] the box is not made anew: %s: %s", type(ex).__name__, ex)


def without_tip(instances: list) -> list:
    """The body's script instances without the copies this module added. The same list when there are none.
    HOOK: ds/server.py, before the weapon in the hand takes "the highest number plus one"."""
    if not any(row[1] in (TIP_NUMBER, OBJECTIVE_NUMBER) for row in instances):
        return instances
    return [row for row in instances if row[1] not in (TIP_NUMBER, OBJECTIVE_NUMBER)]


def _plain(instances: list) -> list:
    """Without the copies, and script 2886 no longer names any."""
    out = []
    for row in without_tip(instances):
        if row[1] == TIPS and len(row) > 2 and row[2] and "custom_data" in row[2]:
            row = (row[0], row[1], {k: v for k, v in row[2].items() if k not in ("custom_data", "nodes")})
        out.append(row)
    return out


def with_tip(instances: list, entity: int) -> list:
    """The body's script instances [(number, script, state)] with script 2886 as the tutorial stands now and, from step
    `box` on, the copies for the current tip at the end. The same list while the switch is off. Never raises.
    HOOK: ds/server.py, last of all that change the list."""
    if _now is None:
        return instances
    try:
        if not _now.here():
            return _plain(instances)
        return _now.build(instances, entity)
    except Exception as ex:  # noqa: BLE001
        log.error("[TIP] the box could not be written: %s: %s", type(ex).__name__, ex)
        return _plain(instances)
