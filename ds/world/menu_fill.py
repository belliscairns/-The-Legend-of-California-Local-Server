"""What is inside the windows of the bottom bar, as far as the server already has the values (23 December 2026, evening).
The switch is ALTA_MENUS (ds/world/menus.py reads it and says which values there are); this file holds the new steps:

  statlist   the character window's list of attributes: script 7 (DR_StatManager) on the body, as `stats` puts it, and in
             its variables AllStats / AllValues the one stat the server has a number for: Damage Reduction.
  statout    that, and bit 8 of script 7 ("Implement Out": the stat manager hands its list to other scripts). LEAVE IT OFF:
             the window does not need it, and the many scripts that ask would get a list with one stat in it.
  ranchtext  the ranch window's script (1105) gets every value its inside reads: "no ranch, no tent", the two button
             texts and the reasons. ALONE THIS SHOWS NOTHING NEW: the inside is drawn by a part that is not there.
  ranchui    that, and the part that draws the inside (6134, procedure GetRanchPanelUI) as one more script on the body,
             started by 1105. THE RISKIEST STEP: how a procedure's part is told to the game is INFERRED.
Off without the value: nothing here is announced, added or changed. NOTHING HERE WAS IN A GAME.

Marks: READ = a file (named), MEASURED = worked out offline, SEEN = a recorded run, INFERRED, UNKNOWN.
"reader" = emulator_out/swarm4/game-side/reader/out.

THE ATTRIBUTES (READ reader DR_CharacterPanel.txt, DR_StatManager.txt):
  The character window's part RootScript_Proxy0 ("Predicting Client Only", no number in the dictionary: the game runs it
  alone) makes one row per value of Self().IStatManager_Client.Stats whose stat has ShowOnPlayerStatPanel. That list is
  given by the part RootScript_StatManagerClientProxy of script 7 ("Client Only", no number either), state 3; it is made
  of what other scripts hand in PLUS the root's AllStats / AllValues (states 1 and 2 of that part: `^AllStats`,
  `^AllValues`, "unless Self().IStatManager.HideFromDisplay"). The root's two lists are members 2 and 3 when sent as
  Simulated (reader, "sim 2", "sim 3"); MEASURED data/script_state.json: 8 members, member 2 is 16 bytes of kind
  14d3e92e0 (a list of assets, as VisiblePanels of 712, SEEN written) and member 3 is 16 bytes of kind 14d3fbcf0.
  READ (reviewer) ghidra step6/types_live.txt lines 1490, 1491: kind 14d3fbcf0 is TArray<FDSNumber>, and line 1445: a
  number in a value is the plain 4-byte float 14d447968. INFERRED: it is read by the same list
  reader as every list (ghidra step5/visitor/149e93de0, the generic one; a plain number in it is 'Prim' + a float,
  149e94370). Since then such lists were SENT and taken by the game elsewhere (the map's fog, script 2528,
  members 0 and 1; SEEN run 041005): `statlist` is a known form on a script that was not on the body before.
  READ all_STUI.txt, DamageReduction: HideIfZero. Its line shows only while something worn protects.
  Stats with ShowOnPlayerStatPanel and a number in the dictionary (MEASURED over reader all_STUI.txt and data/Alta.adic):
  DamageReduction 80, SprintSpeed 2642, CrouchSpeed 5870, ClimbingSpeed 3298, Durability_Increase 3288,
  ModHealthMax_Percent 2417, GoldScavenging 1357, LuckyGathering 1404, LogYield 634, WoodYield 614, MiningYield 1161,
  DamageIncrease_Throwing 2739, Comfort_Final_DisplayOnly 1747. The server has a true number for one of them only:
  DamageReduction = what the worn clothes add up to (equipment.Equipment.protection, 0 with nothing worn or with
  ALTA_EQUIPMENT off). "Max Health" is STUI_AltaStat_Health_MaxHealth_DisplayOnly, which has NO number in the dictionary;
  the game hands it in by itself (reader DR_PlayerBody.txt, part RootScript_Proxy1 under state 27) if that state runs.
  Bits: none by default. READ: script 7 has no condition. Its states 0 and 1 are "Implement in" with four bits each
  (0-3, 4-7): further bits of such a state read a list without looking (the crash of run 153701, challenge_list.py), so
  they are never set here. `statout` sets bit 8 alone.

THE RANCH WINDOW (READ reader DR_RanchPanel.txt):
  Root 1105: the frame is state 4 (SEEN drawn, title "Ranch Management", run 160846). State 5 calls the procedure
  GetRanchPanelUI on the body itself; state 7 defines it: part RootScript_Proxy0. MEASURED: that part is record 6134 of
  data/Alta.adic and its layout is recorded (1 member, 12 bits), so it is a script the server can name; it is NOT client
  only, so the game does not make it alone (SEEN: the window is empty). Its state 2 is the widget WBP_RanchManage, which
  reads the ROOT's variables: BuildModeShow (sim member 14), BuildModeErrorMsg (1), RanchPlacementShow (22),
  RanchPlacementErrorMsg (5), RanchPickupShow (21), RanchPickupErrorMsg (4), TentPackUpErrorMessage (6),
  RanchFreeRelocateShow (19), RanchFreeRelocateError (3), TentPackUpText (7), FoundRanchText (2).
  What they are with no ranch, no tent and no party, by the script's own rules (states 16 to 51):
    FoundRanchText  = Text("GameUI","RanchManage.Btn_FoundRanch.ButtonText")       state 22, the ranch is not packed
    TentPackUpText  = Text("GameUI","RanchManage.Btn_MoveTent.ButtonText")         state 19, no tent
    TentPackUpErrorMessage = Text("Content","DR_RanchPanel.TentNoTentError")       state 24 under condition 23 (bit 32)
    RanchPickupErrorMsg    = Text("Content","DR_RanchPanel.PackUpNoRanchError")    state 28 under condition 27 (bit 34)
    BuildModeErrorMsg      = Text("Content","DR_RanchPanel.BuildModeNoRanchError") state 40 under condition 39 (bit 40)
    RanchPlacementErrorMsg = Text("Content","DR_RanchPanel.PlacementNotRightTierError") below tier 2: state 34 under
                             condition 33 (bit 37); from tier 2 on condition 37 (bit 39, "the leader is not me": there is
                             no party, so no leader) gives "DR_RanchPanel.PlacementNotPartyLeaderError". So "Found Ranch"
                             is grey with a reason at every tier: the server cannot found a ranch, and says so.
    PanelValid (17), BuildModeShow (14), RanchPlacementShow (22) = true            states 49 to 51
    RanchPackUpCost (12) is NOT sent (reviewer: MEASURED, script_state.state_for(1105) has no start value, so the game
    has 0 there). Only the pack-up dialog reads it, and that needs a tent or a ranch: never reached here.
  A Text is {FileId, StringKey, IsFormattedString} (READ ghidra step6/types_live.txt lines 3096 to 3099), written member by
  member (challenge_window.GameText; SEEN drawn for the tutorial box's title with an announced "Content" and a key of the
  dictionary, tip_widget.py, run 093731). MEASURED: "GameUI" is dictionary word 3; the keys Btn_FoundRanch 2075,
  Btn_MoveTent 2283, TentNoTentError 2470, PackUpNoRanchError 2678, BuildModeNoRanchError 2680 are words too; "Content"
  is word 0, which nobody sent yet, and the two placement keys are no words: those three are announced (below).
  The part 6134: its states are [3] Power bit 0, [4] the pack-up dialog bits 1-3, [9] the link to its starter bit 4,
  [0] "Procedure In" bit 5, [1] "Procedure Out" bit 6, [2] the widget bit 7, [5] [6] two more calls bits 8 and 9,
  [7] a component bit 10, [8] a client-only part bit 11. Sent while the window is open: bits 4 and 5 (ALTA_MENUS_RANCH_BITS
  = other bits, hex, only out of 4 to 7: see UI_ALLOWED); closed: none. Its one variable ranchHandle (member 0) = its own state 2, and
  the root's RanchWidget (member 9) the same, so that state 6 of the root can put the widget into the frame.
  ALTA_MENUS_RANCH_ROOT_BITS (hex, only bits 17 "the call" and 18 "the definition", default 0): one more thing to try
  when the inside stays empty.
  INFERRED, so a run has to show it: (1) a procedure's part is told like any started part, "parent" = the instance that
  defines and calls it (FDSSyncInstanceData has only ScriptPlayerId and SourceInstanceId; the same guess as
  ALTA_MAIL_WINDOW=inbox, which was not run either); (2) the game needs no note at the calling or the defining state
  (UNKNOWN: FDSAction_InvokeProcedure_Data and FDSEntityProcedureData, types_live.txt lines 919 and 1037, have no
  decompiled reader); (3) "Procedure In" is on with its one bit.
  The buttons: a click on a grey button does nothing in the game (READ actions 11, 14, 16: each asks for an empty reason).
  "Move Tent" (PackUpClicked, action 13) asks `if ^TentClaim`: no tent, nothing. Nothing reaches the server.

Numbers announced (project-status/05-entity-sync/ANNOUNCING_NUMBERS.md, range 12800 to 12849): 12800 "Content",
12801 and 12802 the two placement keys. Only with `ranchtext`."""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.menu_fill")

SIM = 2
ASSETS, NUMBERS, STRUCT, BOOL, NUMBER = "14d3e92e0", "14d3fbcf0", "14d394fa0", "14d447728", "14d447968"

# ---- the attributes --------------------------------------------------------------------------------------------
STAT_MANAGER, STAT_MEMBERS, STAT_BIT_COUNT = 7, 8, 10    # DR_StatManager as Simulated
ALL_STATS, ALL_VALUES = 2, 3
STAT_OUT = 1 << 8                                        # state 4, "Implement Out"
DAMAGE_REDUCTION = 80                                    # STUI_AltaStat_DamageReduction; its Max is 100 (reader all_STUI.txt)
DAMAGE_REDUCTION_PATH = "/Game/Alta/Gameplay/Core/AltaStat/Stats/Player/STUI_AltaStat_DamageReduction"

# ---- the ranch window ------------------------------------------------------------------------------------------
RANCH, RANCH_MEMBERS, RANCH_BIT_COUNT = 1105, 25, 44     # DR_RanchPanel as Simulated
R_BUILD_ERROR, R_FOUND_TEXT, R_RELOCATE_ERROR, R_PICKUP_ERROR, R_PLACE_ERROR, R_TENT_ERROR, R_TENT_TEXT = 1, 2, 3, 4, 5, 6, 7
R_WIDGET, R_BUILD_SHOW, R_VALID, R_PLACE_SHOW = 9, 14, 17, 22
NO_TENT, NO_RANCH_PLACED, LOW_TIER, NOT_LEADER, NO_CLAIM = 1 << 32, 1 << 34, 1 << 37, 1 << 39, 1 << 40
RANCH_CONDITIONS = NO_TENT | 1 << 33 | NO_RANCH_PLACED | 1 << 35 | 1 << 36 | LOW_TIER | 1 << 38 | NOT_LEADER | NO_CLAIM | 1 << 41 | 1 << 42 | 1 << 43
RANCH_CALL, RANCH_DEFINE = 1 << 17, 1 << 18
RANCH_UI, RANCH_UI_MEMBERS, RANCH_UI_BIT_COUNT = 6134, 1, 12      # its part RootScript_Proxy0: GetRanchPanelUI
UI_HANDLE, UI_WIDGET = 0, 2                              # its variable ranchHandle; its state with WBP_RanchManage
UI_LINK, UI_IN = 1 << 4, 1 << 5
UI_ALLOWED = 0xF0                                        # bits 4 to 7 only. 0 to 3 are the pack-up dialog; 8 and 9 call
#   procedures whose part (5134) is not sent; 10 is a "Create Component" without the part it makes: the crash of run
#   153701 (swarm-findings/game-side-2026-12-22/README.md, the three rules); 11 is a part only the game runs (reviewer)
RANCH_PART_PATH = "/Game/Alta/UI/HUD/Panels/Ranch/DR_RanchPanel.DR_RanchPanel:RootScript_Proxy0_Compiled"
RANCH_TIER = 2                                           # READ state 33: Tier.Value < 2

GAME_UI, CONTENT = "GameUI", "Content"
CONTENT_NUMBER = 12800
ANNOUNCE = {CONTENT_NUMBER: CONTENT, 12801: "DR_RanchPanel.PlacementNotRightTierError",
            12802: "DR_RanchPanel.PlacementNotPartyLeaderError"}
RANCH_TEXTS = {R_FOUND_TEXT: (GAME_UI, "RanchManage.Btn_FoundRanch.ButtonText"),
               R_TENT_TEXT: (GAME_UI, "RanchManage.Btn_MoveTent.ButtonText"),
               R_TENT_ERROR: (CONTENT, "DR_RanchPanel.TentNoTentError"),
               R_PICKUP_ERROR: (CONTENT, "DR_RanchPanel.PackUpNoRanchError"),
               R_BUILD_ERROR: (CONTENT, "DR_RanchPanel.BuildModeNoRanchError")}
PLACE_LOW_TIER = (CONTENT, "DR_RanchPanel.PlacementNotRightTierError")
PLACE_NOT_LEADER = (CONTENT, "DR_RanchPanel.PlacementNotPartyLeaderError")

# (script, members, bits, {member: (bytes, kind)}) each step was written for
SHAPES = {"statlist": [(STAT_MANAGER, STAT_MEMBERS, STAT_BIT_COUNT, {ALL_STATS: (16, ASSETS), ALL_VALUES: (16, NUMBERS)})],
          "ranchtext": [(RANCH, RANCH_MEMBERS, RANCH_BIT_COUNT,
                         {**{m: (40, STRUCT) for m in range(8)}, 8: (12, STRUCT), R_WIDGET: (12, STRUCT), 12: (4, NUMBER),
                          R_BUILD_SHOW: (1, BOOL), R_VALID: (1, BOOL), R_PLACE_SHOW: (1, BOOL)})],
          "ranchui": [(RANCH_UI, RANCH_UI_MEMBERS, RANCH_UI_BIT_COUNT, {UI_HANDLE: (12, STRUCT)})]}
NEEDS = {"statout": "statlist", "ranchui": "ranchtext"}  # a step holds the one before it

_fit: dict[str, str] = {}
_server = None                                           # the server of the newest join (joined): worn clothes, the tier
_part: dict = {}                                         # {RANCH_UI: its instance number} once with_copies put it on the body
_warned: set = set()


def on(step: str) -> bool:
    """ALTA_MENUS names this step (or one that holds it) and the recorded layouts are the ones it was written for."""
    from . import menus
    names = menus.chosen()
    if step not in names:
        return False
    return not kinds_fit(step) and not (step in NEEDS and kinds_fit(NEEDS[step]))


def _shape(netid: int) -> dict | None:
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    if not 0 <= netid < len(sim.ADIC_RECORDS) or not isinstance(sim.ADIC_RECORDS[netid], int):
        return None
    return script_state.state_for(sim.ADIC_RECORDS[netid], SIM)


def kinds_fit(step: str) -> str:
    """"" when the recorded layouts of this step are what this file was written for; else what is different. A value of
    another kind than the game expects crashes it, so then the step is left out."""
    if step in _fit:
        return _fit[step]
    why = ""
    for netid, members, bits, kinds in SHAPES.get(step, ()):
        try:
            shape = _shape(netid)
            have = (shape or {}).get("var_kinds") or []
            if shape is not None and any(m >= len(have) for m in kinds):
                why = f"the kinds of script {netid}'s variables are not recorded"
                break
        except Exception as ex:  # noqa: BLE001 - asked at every send: a window never stops the game
            why = f"the layout of script {netid} could not be read ({type(ex).__name__}: {ex})"
            break
        if shape is None:
            why = f"the layout of script {netid} is not recorded (data/script_state.json)"
        elif (shape.get("var_members"), shape.get("branch_bits")) != (members, bits):
            why = f"script {netid} has another layout than the one this was written for"
        elif any(tuple((shape.get("var_kinds") or [])[m]) != kind for m, kind in kinds.items()):
            why = f"a variable of script {netid} is of another kind than this was written for"
        if why:
            break
    _fit[step] = why
    if why:
        log.warning("[MENU] ALTA_MENUS=%s is left out: %s", step, why)
    return why


# ---- what the server knows -------------------------------------------------------------------------------------
def joined(server) -> None:
    """Once per join: where the worn clothes and the company's tier are asked. Never raises. HOOK: ds/server.py, optional.
    Without it Damage Reduction is 0 and the tier is 1."""
    global _server
    _server = server


def protection() -> float:
    """What the worn clothes take off a hit, 0 to 100 (the stat's own Max). 0 with nothing worn, or when nobody keeps it."""
    try:
        worn = getattr(getattr(_server, "gameplay", None), "equipment", None)
        value = float(worn.protection()) if worn is not None else 0.0
    except Exception as ex:  # noqa: BLE001 - a window never stops the game
        log.warning("[MENU] the worn clothes could not be asked: %s: %s", type(ex).__name__, ex)
        value = 0.0
    return min(100.0, max(0.0, value)) if value == value else 0.0


def tier() -> int:
    try:
        return max(1, int(getattr(getattr(_server, "tiers", None), "tier", 1) or 1))
    except Exception:  # noqa: BLE001
        return 1


# ---- texts -----------------------------------------------------------------------------------------------------
class GameText:
    """A text of the game's own tables as a variable (Alta::FDSText), member by member: FileId and StringKey each as a
    text by its number, IsFormattedString left false. The same bits as challenge_window.GameText and tip_widget.GameText."""

    def __init__(self, table_number: int, key_number: int) -> None:
        self.table_number, self.key_number = table_number, key_number

    def write_delta(self, p) -> int:
        from .inventory import Asker
        from .producer import Text
        q = Asker(p)
        q.value(Text(self.table_number))
        q.value(Text(self.key_number))
        q.no()                                           # IsFormattedString
        return q.noes


def _word(text: str) -> int | None:
    """The number the game knows this text by: its word in the dictionary, else the number this file announces for it and
    only once it IS announced. "Content" always goes by the announced number (word 0 was never sent)."""
    from . import producer
    from .body_anim import dictionary_number
    _shape(0)                                            # loads the dictionary
    own = next((n for n, t in ANNOUNCE.items() if t == text), None)
    if own is not None:
        return own if producer.ANNOUNCED.get(own) == text else None
    return dictionary_number(text)


def game_text(pair) -> GameText | None:
    table, key = (_word(t) for t in pair)
    if table is None or key is None:
        if pair not in _warned:
            _warned.add(pair)
            log.warning("[MENU] the game has no number for the text %s / %s: it is left out", *pair)
        return None
    return GameText(table, key)


def announce() -> bool:
    """At the join, BEFORE the body's scripts are put together (menus.announce calls it): has the texts of the ranch
    window announced from the next message on. -> True when they are. A number the game was never told crashes it, so
    nothing is sent without this, and never when a number means something else already."""
    if not on("ranchtext"):
        return False
    from . import producer
    if any(producer.ANNOUNCED.get(number, text) != text for number, text in ANNOUNCE.items()):
        log.error("[MENU] a number of %d to %d is taken by something else: the ranch window stays empty",
                  min(ANNOUNCE), max(ANNOUNCE))
        return False
    producer.ANNOUNCED.update(ANNOUNCE)
    return True


def _announced() -> bool:
    from . import producer
    return all(producer.ANNOUNCED.get(number) == text for number, text in ANNOUNCE.items())


# ---- the attributes ----------------------------------------------------------------------------------------------
def wants_stat_manager() -> bool:
    return on("statlist")


def stat_state(state: dict) -> dict | None:
    """Script 7 with the stats the server has a number for. None when `statlist` is off or the state is not the
    recorded Simulated one. Called by menus.live_state."""
    if not on("statlist") or state.get("var_members") != STAT_MEMBERS or state.get("branch_bits") != STAT_BIT_COUNT:
        return None
    from .inventory import AssetRef, ListOf
    values = dict(state.get("var_values") or {})
    values[ALL_STATS] = ListOf(AssetRef(DAMAGE_REDUCTION))
    values[ALL_VALUES] = ListOf(protection())           # a plain number: 'Prim' and a float; 0 = "as a new element is"
    branch = state.get("branch_value", 0) & ~STAT_OUT | (STAT_OUT if on("statout") else 0)
    return dict(state, branch_value=branch, var_values=values)


# ---- the ranch window --------------------------------------------------------------------------------------------
def _hex(name: str, allowed: int) -> int:
    text = switches.text(name).strip().lower()
    if not text:
        return -1
    try:
        asked = int(text, 16)
    except ValueError:
        if (name, text) not in _warned:                  # asked at every send: say it once
            _warned.add((name, text))
            log.warning("%s=%r is no hex number: left out", name, text)
        return -1
    if asked & ~allowed and name not in _warned:
        _warned.add(name)
        log.warning("%s: only the bits %x may be set here; %x is left out", name, allowed, asked & ~allowed)
    return asked & allowed


def ui_bits() -> int:
    asked = _hex("ALTA_MENUS_RANCH_BITS", UI_ALLOWED)
    return UI_LINK | UI_IN if asked < 0 else asked


def root_bits() -> int:
    return max(0, _hex("ALTA_MENUS_RANCH_ROOT_BITS", RANCH_CALL | RANCH_DEFINE))


def ranch_values(now_tier: int) -> tuple[dict, int]:
    """({member: value}, condition bits) of script 1105 for a player with no ranch, no tent and no party."""
    low = now_tier < RANCH_TIER
    values = {member: game_text(pair) for member, pair in RANCH_TEXTS.items()}
    values[R_PLACE_ERROR] = game_text(PLACE_LOW_TIER if low else PLACE_NOT_LEADER)
    values = {member: text for member, text in values.items() if text is not None}
    values.update({R_BUILD_SHOW: True, R_VALID: True, R_PLACE_SHOW: True})
    return values, NO_TENT | NO_RANCH_PLACED | NO_CLAIM | (LOW_TIER if low else NOT_LEADER)


def with_copies(instances: list) -> list:
    """The body's script instances [(number, script, state)] plus the part that draws the inside of the ranch window,
    started by 1105. The same list when `ranchui` is off or 1105 is not on the body. HOOK: panels.HudPanels.with_copies."""
    _part.clear()
    try:
        if not on("ranchui") or not _announced():
            return instances
        numbers = {netid: number for number, netid, _ in instances}
        shape = _shape(RANCH_UI)
        if RANCH not in numbers or RANCH_UI in numbers or shape is None:
            return instances
        number = max(n for n, _, _ in instances) + 1
        _part[RANCH_UI] = number
        return list(instances) + [(number, RANCH_UI, dict(shape, parent=numbers[RANCH]))]
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.error("[MENU] the ranch window's part is left out: %s: %s", type(ex).__name__, ex)
        _part.clear()
        return instances


def live_state(netid: int, made: dict | None, state: dict, entity: int, instances: dict, open_name: str | None) -> dict | None:
    """`made` (what the windows made of this script's state, or None) with what the ranch window reads; `made` itself
    for every other script and always while the steps are off. HOOK: panels.HudPanels.live_state, last."""
    if netid not in (RANCH, RANCH_UI):
        return made
    try:
        if not on("ranchtext") or not _announced():
            return made
        base = made or state
        members, is_open = base.get("var_members"), open_name == "ranch"
        part = _part.get(RANCH_UI) if on("ranchui") and instances.get(RANCH_UI) == _part.get(RANCH_UI) else None
        if (netid, members) == (RANCH, RANCH_MEMBERS) and netid in instances:
            values, conditions = ranch_values(tier())
            values = {**(base.get("var_values") or {}), **values}
            extra = root_bits() if part else 0
            if part:
                from .producer import NodeHandle
                values[R_WIDGET] = NodeHandle(entity, part, UI_WIDGET)
            branch = base.get("branch_value", 0) & ~(RANCH_CONDITIONS | RANCH_CALL | RANCH_DEFINE) | conditions
            branch |= extra & RANCH_DEFINE | (extra & RANCH_CALL if is_open else 0)
            return dict(base, branch_value=branch, var_values=values)
        if (netid, members) == (RANCH_UI, RANCH_UI_MEMBERS) and part:
            from .producer import NodeHandle
            return dict(base, branch_value=ui_bits() if is_open else 0, var_values={UI_HANDLE: NodeHandle(entity, part, UI_WIDGET)})
    except Exception as ex:  # noqa: BLE001
        log.error("[MENU] the state of script %d could not be written: %s: %s", netid, type(ex).__name__, ex)
    return made
