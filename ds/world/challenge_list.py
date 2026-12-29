"""The game's own challenge window lists the challenges with their counts (ALTA_CHALLENGE_LIST).
SEEN in a game: the window with its two group tabs (run 092920 and three more). NOT SEEN: set tabs, rows, steps 4 to 6.

  ALTA_CHALLENGE_LIST=manager    step 1: the challenge manager (script 1046) on the player's body, with its groups and panel
                                 type, and the window's script (932) is told that the body holds the challenges.
                                 Expected: the L window shows the tabs "Challenges" / "Achievements" and the set tabs, empty.
  ALTA_CHALLENGE_LIST=wrappers   step 2: that, and one thing in the world per challenge set (script 629) with its set and the
                                 map "which challenge is done"; the manager's map Wrappers names them once the game has them.
  ALTA_CHALLENGE_LIST=status     step 3: that, and on each of those things one copy of the part RootScript_EachChallenge per
                                 challenge, holding the record the rows are drawn from (name, done, objectives "2 / 5").
  ALTA_CHALLENGE_LIST=1          the same as status.
THE THREE STEPS ABOVE SHOW TABS AND NO ROWS (SEEN, runs 092920, 093408, 093500, 093554 of 23 December 2026). The cause and
the three steps that repair it (each holds `status`) are below, under "Why there were no rows".
  ALTA_CHALLENGE_LIST=state      step 4: status, and the window's own record InterfaceState (member 0 of 932, record 182)
                                 is sent as a real server has it for a new player: only GroupByChallengeSet = true.
                                 The game then makes its first choice by itself (first group, first set, first challenge).
  ALTA_CHALLENGE_LIST=chosen     step 5: that, and the server makes the first choice: SelectedGroup = the first group, and
                                 for every group PerGroup[group].SelectedSet = its first set. Rows without the game's help.
  ALTA_CHALLENGE_LIST=follow     step 6: chosen, and when the game tells which group tab was clicked (HOOK: feed, in
                                 ds/server.py) the record is sent back with that group.
Off (the default): nothing is announced, nothing is put on the body or into the world; the server's bytes are unchanged.
TRY EACH STEP ALONE, in this order. Only the personal window (L): the company window (J) asks a party entity, and there is none.

More switches, each only read while the one above is on:
  ALTA_CHALLENGE_LIST_GROUPS=personal,achievements   which groups the manager names (the company's sets are on the party, in the window J).
  ALTA_CHALLENGE_LIST_SETS=3     only the first so many sets get a thing in the world (for a first try: 1).
  ALTA_CHALLENGE_LIST_SELECT=weapons   steps 5 and 6: which set is chosen at the start, by a piece of its name (weapons,
                                 enemies, poi, achievements ...; its group is chosen with it). `summary` = the Summary
                                 page of the first group, which lists all its sets; that sends one more new form (a
                                 record inside a record), so try it only after `chosen` showed rows.
  ALTA_CHALLENGE_LIST_LATER=20   the things come so many seconds after the join (default 5): a crash then names its cause.
  ALTA_CHALLENGE_LIST_MOST=60000 the most bits one set's rows may take in a message (default 60000; a message holds 91392
                                 for everything). A set above it goes without its descriptions, then without the
                                 objectives' texts. MEASURED: only "Weapons" is above it (65370 -> 52582).
  ALTA_CHALLENGE_LIST_BITS=1b    branch bits (hex) of 1046 on the body. Default 0, as script 356 has (its window part ran).
                                 Bits 2 and 6 are taken out whatever is asked: they are the further bits of its two
                                 "Implement in" states, the crash of run 153701 (READ ghidra/step6/q6branch/NOTES.md, 2).
                                 400 = its "Client Only" state: only if step 1 opens L and shows nothing new. NOT TRIED.
  ALTA_CHALLENGE_LIST_WRAPPER_BITS=7   branch bits of 629: 0 interface in, 1 for-each, 2 interface out.
  ALTA_CHALLENGE_LIST_COPY_BITS=19     branch bits of a copy: 0 its link, 3 interface out, 4 the client-only part.
                                 Bits 1 and 2 are the "Criteria State": what they mean is UNKNOWN, they stay 0.
                                 If the rows stay empty, try 1b. Do NOT try 1d or 1f before that: bit 2 is the second
                                 bit of a state with two bits, and for the state kinds that are READ such a bit reads
                                 a list without looking whether it is there (the crash of run 153701).

Marks: READ = seen in a file (named), MEASURED = worked out offline, SEEN = in a recorded game run, INFERRED, UNKNOWN.
"reader" = emulator_out/swarm4/game-side/reader/out, "ghidra" = emulator_out/ghidra/out.

The chain (READ, reader DR_Player_ChallengesPanel.txt, DR_Component_ChallengeManager.txt, DR_ChallengeSetWrapper.txt):
  932 part ClientOnlyInterface state 0 calls GetInterface of the entity in its variable ChallengeManager (v8, member 8 as
  Simulated). That procedure is defined by 1046's own part RootScript_4_ClientOnly, which the game runs by itself; it reads the
  root's Groups (member 5), PanelType (6), Wrappers (2). The rows come from `Invoke State ITF_IChallengeSetWrapper_Client` on
  the wrappers: each copy of 629's part RootScript_EachChallenge has a client-only part that hands out its CriteriaStatus.
  The rows are matched by Status.StaticCriteriaAsset (Proxy16 state 2); the two Guid members are only used by cheats.

Where each number is from:
  1046: 8 members as Simulated, 11 bits; 629: 4 members as Remote, 8 bits; its part: 1 member as Remote (the record),
    5 bits                                                            MEASURED data/script_state.json (kinds_fit checks them)
  groups 1066, 1836, 2526; panel type 1898; the 15 sets               READ reader/index.tsv
  records 238 Criteria_Status (7 members), 236 Criteria_ObjectiveStatus (8)
                                                                      READ ghidra/step6/i1items/global_types.json
  the part's asset = path + ":RootScript_EachChallenge_Compiled"      MEASURED: script_state.json has a layout under that id,
    and it is record 8 of the game's dictionary (Alta.adic): so the part has a number and NOTHING IS ANNOUNCED here
  a map value's box: kind 0 = true/false, kind 24 = an entity         READ ghidra/step6/p2map/148eb4b70.c: entry 0 (line 16)
    is made by 1468f9d00, whose type hash is c894953d (ghidra/step6/boxkinds/1468f9d00.c line 17) = "Bool" in the reader's
    table (reader/dslib.py line 37); entry 24 (line 376) is hash 1483436a = Alta::FEntityId (ghidra/step6/types_live.txt).
    Kinds 12, 28, 29 of the same list are sent by purse.py (12 and 29 SEEN, run 145804).
  the box's form: changed, 'Vrnt', the kind, then the value           READ ghidra/step5/visitor/149e950a0.c
  an "Implement in" state: its first bit switches two lists that are mostly empty, each further bit one "while" link coming
    in; the children on WhileActive do not hang on a bit              READ ghidra/step6/q6branch/NOTES.md section 2;
    MEASURED: 1046 state 1 has 2 bits and ITF_IChallengeManager one while link in (reader/all_ITF.txt), 629 state 0 has 1 bit
    and its interface none; SEEN: 932's own "Implement in" bit is sent 0 and its window is drawn (windows.py, run 160846).
    So on the body (Simulated) no "Implement in" bit is set. On the set's thing (Remote) the FIRST bit of 629's one
    "Implement in" is set (bit 0 of the default 7): its children, the "for each" and the "Implement Out", hang on it
    (READ reader DR_ChallengeSetWrapper.txt: states 1, 4, 5 "<- 0.WhileActive"; the first bit only switches between two
    lists, each looked at before it is read). 629 has no state with a second bit. A second bit is never set here.
  the copies of a "for each index": per copy a 1, the instance number as the difference from the one before, the index as
    `111` = 0, `0` + 4 bits, `10` + 8 bits, `110` + 32 bits (no sign), then a 0
                                                                      READ ghidra/step6/tipwidget/1472c5b40.c. INFERRED that
    this is the reader of "for each index": of the 25 such readers it is the only one whose value is a bare whole number
    (MEASURED, emulator_out/swarm4/on-screen/tip-widget/copy_readers.py); the one for assets is purse.copies_list (SEEN).
  a copy started by a script of the same entity ("parent")            SEEN purse.py, run 145804
  a list of records inside a record                                   SEEN people.py (the outfit), run 161939
  a Text = {FileId, StringKey, IsFormattedString}                     READ types_live.txt lines 3096 to 3099; NOT SEEN
  every name and objective text of the table is a word of the game's dictionary, and so is every criteria asset
                                                                      MEASURED tests/test_challenge_list.py
INFERRED, so a run has to show it:
  * a "Client Only" state runs in the game without its bit being sent. SEEN for "Predicting Client Only" (356, 611) and,
    on the body, for a plain one: the money line is drawn by the "Client Only" part of the copy 801, which purse.py
    sends with bits 0 and 1 of 3 only (run 145804; that its third bit is that state's is INFERRED from the count).
    NOT SEEN on a Remote thing, which the sets are;
  * the game takes a thing made of the bare recipe DR_ChallengeSetWrapper as Remote (the map's arrow is such a thing, drawn
    in run 003449; without rows the script data is bit for bit the arrow's form, MEASURED in the test) and makes the
    client-only part of each copy there; the thing has no place (as the map's own entity 50 has none, SEEN);
  * the map Wrappers may name a thing 40 messages after the game was sent it (an entity link to a thing it has: SEEN
    with the backpack; in a map's box: never sent);
  * the order of the copy's bits: link 0, Criteria State 1 and 2, interface out 3, client-only 4 (the reader's rule for the
    order is checked; that the Criteria State has two bits follows from the recorded total of 5);
  * Text("Content", key) puts the table into FileId and the key into StringKey.
UNKNOWN: what the two bits of a "Criteria State" do. If the rows stay empty in step 3, try ALTA_CHALLENGE_LIST_COPY_BITS=1b.
  MEASURED that it has two: the part RootScript_1_EachTracker of 1046 is a link and a Criteria State, 3 bits recorded.
Why there were no rows (worked out from run 093554, ALTA_CHALLENGE_LIST=status, all sets):
  * SEEN client1.log line 108267, in the same 2 ms in which the window opened (09.36.36:311):
    "LogDeclareRecipe: Error: Could not write to part of variable that does not exist". MEASURED: that line is in each of the
    four runs in which this window was opened, once, and in none of the 17 other runs of that morning.
  * READ reader DR_Component_ChallengeManager.txt, part RootScript_Proxy5 (the procedure GetInterface): state 1 sets its
    State = InState, and InState is the window's variable InterfaceState (DR_Player_ChallengesPanel.txt, part
    ClientOnlyInterface state 0: "State: ^InterfaceState"). State 13 asks "is a group selected"; when not, action 61 writes
    State.SelectedGroup = Groups.First(). That is the only write that happens when the window opens with nothing chosen.
  * READ ds/world/windows.py line 152 (found earlier, for other windows): a variable the server leaves out is EMPTY in
    the game, not the script's start value. The server never sent member 0 of 932. So InterfaceState was an empty record,
    State was an empty record, and the write of its part SelectedGroup failed with the line above. INFERRED (the line does
    not name the variable), but nothing else in the chain writes a part of a variable at that moment.
  * So no group was ever selected. Everything in the picture follows from that (READ Proxy5): the two group tabs are drawn
    from Groups (state 17) but none is the selected one; SelectedGroup_Sets = the sets of group "none" = empty, so there
    are no set tabs, only the "Summary" button (state 19); the list (state 27) is given the wrappers of no set, so it is
    its search box and nothing else. The wrappers were never asked.
  * MEASURED received.jsonl of that run: after the window opened every input message is 323, 379 or 435 bits (the plain
    sizes with a cursor); no one-shot came. The game sent NO "Exit to Server". So the first build's worry (the game waits
    for an answer) is not what happened: the game could not even make its choice.
  * SEEN at the close (client1.log 115771 to 115774): both tab bars say "index -1" of their children: nothing selected.
  What the run does NOT show (UNKNOWN until a group is selected): whether the game runs the copies on the sets' things and
  whether the rows then come. The game's log has no line about entities 29 to 39; the messages with them were taken (0
  lost, no crash), and the manager's map with the entity boxes went out without a crash.
  The game's "Exit to Server" (READ DR_Player_ChallengesPanel.txt action [5]) comes as a one-shot whose value is of type
  a1bbbc53f5af2b56 "_+DR_Player_ChallengesPanel+RootScript_Proxy0+OutLink0" with one member InterfaceState of type
  ff31eb507149150a (READ ds/world/window_actions.json). Until 24 December 2026 input_decode.py read SelectedGroup (the
  first member) and stopped at a changed map PerGroup ("not modelled"): the one-shot was read in part, logged, and kept
  with its unread bits in client_clicks.jsonl. Since then the map is read too (input_decode._Reader.map; MEASURED on the
  owner's nine records of runs respond-20261224-141647 and -011759, which now read to their last bit): chosen_set() gives
  the set tab that was clicked, and feed() logs it. A record that still cannot be read whole reaches feed() as before.
  REVIEW (23 December 2026), what the three new steps do NOT settle; none of it is a new form on the wire:
  * With a group selected the game runs, for the first time, its own code on the sets' things: the list asks each wrapper
    (Proxy11 state 1) and reads its ChallengeSet. The bytes of those things were taken in four runs; that they are READ
    rightly is UNKNOWN. So the crash check of each step is "join AND press L", not the join alone.
  * Press L only after "[CHALLENGE LIST] N challenge sets are in the world" plus 2 seconds (NAME_AFTER): before that the
    manager's map names no set, the selected set has no wrapper and the list is empty for a reason that is not a fault.
  * `chosen` / `follow` send PerGroup records without their member Summary (record 185 in a 112-byte holder, READ
    global_types.json 183: Summary at 96, size 208). Whether a left-out holder inside a sent record is the type's start
    value or empty as a left-out script variable was UNKNOWN. SEEN 26 December (run 135852): it is empty, and the "Summary"
    button writes into nothing: the same error line in client1.log at each click. challenge_summary.py sends the part.
    `state` has no such doubt: there the game makes every PerGroup entry itself.
  * The asset number the game sends for a group (8 raw bytes) is taken to be the dictionary's record of that asset. SEEN
    only the other way (purse.copies_list). If it is not, feed() logs "group not known here" and `follow` is as `chosen`.
Not made: the company window (no party entity), the tier (script 2), tracked challenges on the HUD (they read the manager's
"Implement Out", bit 4: try ALTA_CHALLENGE_LIST_BITS=1b alone), the rewards (they come from the game's own set assets).
The counts come from ds/world/challenges.py (ALTA_CHALLENGES=1); without it every count is 0 and the lists still show."""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.challenge_list")

SWITCH = "ALTA_CHALLENGE_LIST"
DATA = Path(__file__).resolve().parents[2] / "data"
MANAGER, MANAGER_MEMBERS, MANAGER_BIT_COUNT = 1046, 8, 11        # DR_Component_ChallengeManager as Simulated
WRAPPERS, GROUPS, PANEL_TYPE = 2, 5, 6                           # its members
PANEL, PANEL_MEMBERS, PANEL_ENUM, PANEL_MANAGER = 932, 9, 6, 8   # DR_Player_ChallengesPanel as Simulated
PANEL_STATE = 0                                                  # its member InterfaceState, a record
# Records of the window's choice: number in the game-wide list and members (READ ghidra/step6/i1items/global_types.json;
# SEEN client1.log of run 093554: "index: 182" ... "index: 185" in the list in which STU_ItemStack is 497).
STATE_TYPE, PER_GROUP_TYPE, SUMMARY_TYPE = (182, 5), (183, 4), (185, 3)
I_GROUP, I_PER_GROUP, I_BY_SET = 0, 1, 4                         # SelectedGroup, PerGroup, GroupByChallengeSet
G_SET, G_SUMMARY, SUM_SELECTED = 1, 3, 0                         # SelectedSet, Summary; Summary.IsSelected
STATE_NAME = "STU_ChallengeManagerInterfaceState"                # as input_decode names the game's record
CHOICES = ("state", "chosen", "follow")                          # steps 4 to 6: each is `status` and a way to choose
PERSONAL_WINDOW = 1716                                           # STUI_EHudPanel_Challengees_Personal (windows.py)
GROUP = {"personal": 1066, "achievements": 1836}
PERSONAL_PANEL = 1898                                            # STUI_ChallengeManager_PanelInterfaceType_Personal
SETS = {"STUI_ChallengeSet_PlayerChallenges_Exploration": 1689, "STUI_ChallengeSet_PlayerChallenges_Weapons": 1779,
        "STUI_ChallengeSet_PlayerChallenges_Enemies": 1791, "STUI_ChallengeSet_PlayerChallenges_Animals": 1695,
        "STUI_ChallengeSet_PlayerChallenges_Gather": 1797, "STUI_ChallengeSet_PlayerChallenges_POI": 1784,
        "STUI_ChallengeSet_PlayerChallenges_Horse": 1777, "STUI_ChallengeSet_PlayerChallenges_Cooking": 1802,
        "STUI_ChallengeSet_PlayerChallenges_Fishing": 1799, "STUI_ChallengeSet_PlayerChallenges_PvP": 1774,
        "STUI_ChallengeSet_PlayerAchievements_All": 1765, "STUI_ChallengeSet_Ranch_Tier1": 2637,
        "STUI_ChallengeSet_Ranch_Tier2": 2653, "STUI_ChallengeSet_Ranch_Tier3": 3126, "STUI_ChallengeSet_Ranch_Tier4": 3182}
WRAPPER_RECIPE = "/Game/Alta/Gameplay/Systems/Journal/Challenges/DR_ChallengeSetWrapper.DR_ChallengeSetWrapper"
WRAPPER, WRAPPER_MEMBERS, WRAPPER_BIT_COUNT, WRAPPER_NODES = 629, 4, 8, 15       # as Remote; 11 states and 4 actions
COMPLETE, SET, EACH_CHALLENGE = 0, 2, 4                          # members ChallengesComplete and Set; the "for each" state
COPY_SCRIPT = WRAPPER_RECIPE + ":RootScript_EachChallenge_Compiled"
COPY_NUMBER = 8                                                  # its number in the dictionary: nothing is announced
COPY_MEMBERS, COPY_BIT_COUNT, COPY_STATUS = 1, 5, 0              # as Remote
STATUS_TYPE, OBJECTIVE_TYPE = (238, 7), (236, 8)                 # number in the game-wide list, members
S_NAME, S_DESCRIPTION, S_COMPLETE, S_OBJECTIVES, S_ASSET, S_WHEN = 1, 2, 3, 4, 5, 6
O_TEXT, O_DESCRIPTION, O_HAVE, O_NEED, O_COMPLETE = 1, 2, 3, 4, 6
BOX_BOOL, BOX_ENTITY = 0, 24
MAP_KIND, LIST_KIND, STRUCT_KIND = "14d434300", "14d3e92e0", "14d394fa0"
ENTITY_IDS = tuple(range(39, 23, -1))                            # 41 and up are taken (worldmap.py, craft_window.py)
RECORD_ROOM = 130                                                # bits a wrapper takes in every message (MEASURED: the test)
DATA_MOST = 60_000                                               # bits of one set's script data; above it texts are left out
NAME_AFTER = 40                                                  # messages (2 seconds) before the manager names a set
LOOK_EVERY = 125                                                 # frames: the counts are looked at again at least this often
LEVELS = ("manager", "wrappers", "status")
MANAGER_NEVER = 1 << 2 | 1 << 6                                  # the further bits of 1046's two "Implement in" states
_warned: set = set()


def level(text: str | None = None) -> int:
    """0 off, 1 manager, 2 wrappers, 3 status, as ALTA_CHALLENGE_LIST says now."""
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    if text in ("", "0", "off", "no", "false"):
        return 0
    if text in ("1", "on", "yes", "true", "all"):
        return len(LEVELS)
    if text in LEVELS:
        return LEVELS.index(text) + 1
    if text in CHOICES:
        return len(LEVELS)
    if text not in _warned:
        _warned.add(text)
        log.warning("%s=%r is not %s or 1: it stays off", SWITCH, text, ", ".join(LEVELS + CHOICES))
    return 0


def choice(text: str | None = None) -> int:
    """0: the window's record InterfaceState is not sent (all the old steps). 1 state, 2 chosen, 3 follow."""
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    return CHOICES.index(text) + 1 if text in CHOICES else 0


def _hex(name: str, normal: int, bits: int) -> int:
    try:
        return int(switches.text(name) or f"{normal:x}", 16) & ((1 << bits) - 1)
    except ValueError:
        log.warning("%s is not a hex number: %x is used", name, normal)
        return normal


def _number(name: str, normal: float) -> float:
    try:
        return max(0.0, switches.number(name, normal))
    except ValueError:
        return normal


def most() -> int:
    """How many bits one set's script data may take (ALTA_CHALLENGE_LIST_MOST). A message holds 91392 with all else."""
    return int(_number(SWITCH + "_MOST", DATA_MOST)) or DATA_MOST


def groups() -> list:
    """The names of the groups the manager shows, in the game's order."""
    text = switches.text(SWITCH + "_GROUPS").strip().lower() or "personal,achievements"
    names = [n.strip() for n in text.split(",") if n.strip()]
    for name in names:
        if name not in GROUP and name not in _warned:
            _warned.add(name)
            log.warning("%s_GROUPS: no group is called %r; there are: %s", SWITCH, name, ", ".join(GROUP))
    return [n for n in GROUP if n in names]


# ---- the forms ---------------------------------------------------------------------------------------------------
class Flag:
    """A true/false that is written out also when it is false (the box of a map value has no value before it)."""

    def __init__(self, value) -> None:
        self.value = bool(value)

    def write_delta(self, p) -> int:
        from .producer import TAG_PRIM
        p.write_bits(TAG_PRIM, 32)
        p.write_bit(1 if self.value else 0)
        return 0


class Box:
    """A map value that sits in its box itself (as purse._Box): changed, 'Vrnt', the kind's number, the value."""

    def __init__(self, kind: int, value) -> None:
        self.kind, self.value = kind, value

    def write_delta(self, p) -> int:
        from .inventory import TAG_VRNT, Asker, _write_count_delta
        q = Asker(p)
        q.yes(TAG_VRNT)
        _write_count_delta(p, self.kind)
        q.value(self.value)
        return q.noes


class AssetMap:
    """{NetId of an asset: boxed value}, written as purse.AssetMap writes the purse (SEEN, run 145804)."""

    def __init__(self, values: dict) -> None:
        self.values = dict(values)

    @property
    def empty(self) -> bool:
        return not self.values

    def write_delta(self, p) -> int:
        from .inventory import Asker, AssetRef
        q = Asker(p)
        for netid in sorted(self.values):
            q.yes()                                      # one more
            q.value(AssetRef(netid))
            q.value(self.values[netid])
        q.no()                                           # no more
        q.no()                                           # none removed
        return q.noes


def copies_list(copies: list):
    """What a "for each index" state is told about its copies: [(instance number, index)]. READ 1472c5b40."""
    from .producer import BitWriter, _write_int16_delta
    w, before = BitWriter(), 0
    for number, index in copies:
        w.write_bit(1)                                   # one more
        _write_int16_delta(w, number - before)           # 146f1e930, as purse.copies_list
        before = number
        if index == 0:
            w.write_bits(7, 3)                           # 111
        elif index < 16:
            w.write_bit(0)
            w.write_bits(index, 4)
        elif index < 256:
            w.write_bit(1)
            w.write_bit(0)
            w.write_bits(index, 8)
        else:
            w.write_bit(1)
            w.write_bit(1)
            w.write_bit(0)
            w.write_bits(index, 32)
    w.write_bit(0)
    return w


# ---- the game's table --------------------------------------------------------------------------------------------
_tables: dict = {}


def _dictionary() -> list:
    from . import sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return sim.ADIC_RECORDS


class Table:
    """data/challenges.json as this module needs it: per set its challenges, each with the numbers of its asset and texts."""

    def __init__(self, folder: Path = DATA) -> None:
        data = json.loads((Path(folder) / "challenges.json").read_text(encoding="utf-8"))
        records = _dictionary()
        from .producer import ds_asset_id
        self.words = {r: i for i, r in enumerate(records) if isinstance(r, str)}
        assets = {r: i for i, r in enumerate(records) if isinstance(r, int)}
        self.groups, self.sets, self.rows = data.get("groups", {}), {}, {}
        self.left_out = 0                                # texts with no word in the dictionary
        for key, row in data.get("challenges", {}).items():
            path = row.get("asset") or ""
            netid = assets.get(ds_asset_id(f"{path}.{path.rsplit('/', 1)[-1]}")) if path else None
            if netid is None or row.get("set") not in SETS:
                continue
            objectives = [{"text": self.text(o.get("text")), "description": self.text(o.get("description")),
                           "need": float(o.get("count") or 0) or 1.0} for o in row.get("objectives") or []]
            self.rows[key] = {"netid": netid, "name": self.text(row.get("name")),
                              "description": self.text(row.get("description")), "objectives": objectives,
                              "index": row.get("index", 0)}
            self.sets.setdefault(row["set"], []).append(key)
        for keys in self.sets.values():
            keys.sort(key=lambda k: self.rows[k]["index"])

    def text(self, entry) -> tuple | None:
        """(number of the table's name, number of the key) of a text of the game, None when it cannot be sent."""
        key = (entry or {}).get("key") if isinstance(entry, dict) else None
        if not key or ":" not in key:
            return None
        table, _, name = key.partition(":")
        if table not in self.words or name not in self.words:
            self.left_out += 1
            return None
        return self.words[table], self.words[name]

    def sets_of(self, names) -> list:
        """The set names of these groups in the game's order, those that have challenges and a number."""
        out = []
        for group in names:
            out += [s for s in (self.groups.get(group) or {}).get("sets", []) if s in SETS and self.sets.get(s)]
        return out


def table(folder: Path = DATA) -> Table:
    if str(folder) not in _tables:
        _tables[str(folder)] = Table(folder)
    return _tables[str(folder)]


def _tracker():
    """ds/world/challenges.py's counter of this server, None when ALTA_CHALLENGES is off."""
    try:
        from . import challenges
        return challenges.current
    except Exception:  # noqa: BLE001 - no such module: then every count is 0
        return None


def counted(key: str, row: dict) -> tuple:
    """(done, [(have, need, complete)]) of one challenge as the server has counted it; all 0 without a counter."""
    tracker = _tracker()
    known = getattr(tracker, "challenges", {}).get(key) if tracker is not None else None
    if known is None or len(known.objectives) != len(row["objectives"]):
        return False, [(0.0, o["need"], False) for o in row["objectives"]]
    done, parts = key in tracker.done, []
    for o in known.objectives:
        need = float(o.target or 1)
        have = max(0.0, min(float(tracker.progress(o)), need))
        parts.append((need if done else have, need, done or have >= need))
    return done, parts


def status(row: dict, done: bool, parts: list, texts: int = 2, when: float = 0.0):
    """The record Criteria_Status of one challenge. `texts`: 2 all, 1 without the descriptions, 0 names only."""
    from .challenge_window import GameText
    from .inventory import AssetRef, ListOf, StructOf
    from .purse import BigNumber
    text = lambda pair: GameText(*pair) if pair else None  # noqa: E731
    objectives = []
    for o, (have, need, complete) in zip(row["objectives"], parts):
        objectives.append(StructOf(*OBJECTIVE_TYPE, {
            O_TEXT: text(o["text"]) if texts else None, O_DESCRIPTION: text(o["description"]) if texts > 1 else None,
            O_HAVE: float(have), O_NEED: float(need), O_COMPLETE: bool(complete)}))
    return StructOf(*STATUS_TYPE, {
        S_NAME: text(row["name"]), S_DESCRIPTION: text(row["description"]) if texts > 1 else None,
        S_COMPLETE: bool(done), S_OBJECTIVES: ListOf(*objectives), S_ASSET: AssetRef(row["netid"]),
        S_WHEN: BigNumber(when) if done and when > 0 else None})


# ---- the window's choice -----------------------------------------------------------------------------------------
def first_choice(names: list, sets) -> tuple:
    """(group, {group: its set}, summary) as ALTA_CHALLENGE_LIST_SELECT says: the first group and each group's first set
    when it says nothing. `sets(group)` gives a group's set names in the game's order."""
    want = switches.text(SWITCH + "_SELECT").strip().lower()
    per = {g: sets(g)[0] for g in names if sets(g)}
    group = next((g for g in names if g in per), None)
    if want and want != "summary":
        # looked for in the set's own name ("weapons", "poi", "achievements", "all", "tier2"), not in "PlayerChallenges_":
        # else `all` or `player` would hit the first set instead of the one meant
        short = lambda s: s.lower().removeprefix("stui_challengeset_").removeprefix("playerchallenges_")  # noqa: E731
        hit = next(((g, s) for g in names for s in sets(g) if want in short(s)), None)
        if hit is None:
            if want not in _warned:
                _warned.add(want)
                log.warning("%s_SELECT: no set of the groups shown has %r in its name", SWITCH, want)
        else:
            group, per[hit[0]] = hit
    return group, per, want == "summary"


def interface_state(group: str | None = None):
    """The record InterfaceState of the window (member 0 of 932) for the step that is on; None for the old steps.
    `group`: the group the game said it shows now (step 6); it stays in the first choice otherwise."""
    from . import challenge_summary                      # ALTA_CHALLENGE_SUMMARY; without it `name` as it is, and no record
    from .inventory import AnyValue, AssetRef, StructOf
    mode = choice()
    if not mode:
        return None
    values = {I_BY_SET: True}                            # the script's own start value (READ: v0 of 932)
    if mode >= 2:
        try:
            names, known = groups(), table()
            first, per, summary = first_choice(names, lambda g: known.sets_of([g]))
            group = group if group in per else first
            if group is not None and challenge_summary.follows():      # what the window told last, else this first choice
                return challenge_summary.personal(group, per, summary).record()
            if group is not None:
                boxes = {}
                for g, name in per.items():
                    name, page = challenge_summary.chosen(g, name)
                    record = {G_SET: AssetRef(SETS[name]), **({G_SUMMARY: page} if page is not None else {})}
                    if summary and g == group:
                        record[G_SUMMARY] = StructOf(*SUMMARY_TYPE, {SUM_SELECTED: True})
                    boxes[GROUP[g]] = AnyValue(StructOf(*PER_GROUP_TYPE, record))
                values.update({I_GROUP: AssetRef(GROUP[group]), I_PER_GROUP: AssetMap(boxes)})
        except Exception as ex:  # noqa: BLE001 - no table: then the game chooses, as in step 4
            if "choice" not in _warned:
                _warned.add("choice")
                log.warning("[CHALLENGE LIST] the first choice could not be made (%s: %s): the game makes it", type(ex).__name__, ex)
    return StructOf(*STATE_TYPE, values)


def _asset64(netid: int) -> int:
    """The 64-bit number by which the game names an asset in what it sends (input_decode: "asset")."""
    records = _dictionary()
    return records[netid] if 0 <= netid < len(records) and isinstance(records[netid], int) else -1


def _states(node):
    """Every record InterfaceState in a one-shot as input_decode gives it, also one that was read only in part."""
    if isinstance(node, dict):
        if node.get("Name") == STATE_NAME and isinstance(node.get("Value"), dict):
            yield node["Value"]
        for inner in node.values():
            yield from _states(inner)
    elif isinstance(node, list):
        for inner in node:
            yield from _states(inner)


def chosen_set(value: dict) -> int:
    """The 64-bit number of the set that is chosen in the record's selected group (its map PerGroup, as input_decode reads
    it: {group's number: a value of STU_ChallengeManagerInterfaceState_PerGroup}); 0 when the record does not say."""
    per_group = value.get("PerGroup")
    entry = per_group.get(value.get("SelectedGroup") or 0) if isinstance(per_group, dict) else None
    inner = entry.get("Value") if isinstance(entry, dict) else None
    number = inner.get("SelectedSet") if isinstance(inner, dict) else 0
    return number if isinstance(number, int) and not isinstance(number, bool) else 0


_shown_group: str | None = None                          # step 6: the group the game said it shows (of the newest join)


def feed(shot: dict, body: int = 3) -> bool:
    """HOOK: ds/server.py, _on_one_shots, where job_window.feed is called. A one-shot of the game: when it holds the
    window's "Exit to Server" (its record InterfaceState), the chosen group is logged, and in step 6 the record goes back
    to the game with that group. -> True when the body's scripts have to go out again. Never raises."""
    global _shown_group
    if not choice():
        return False
    again = False
    from . import challenge_summary
    try:
        for value in _states(shot):
            number = value.get("SelectedGroup") or 0
            name = next((g for g in groups() if _asset64(GROUP[g]) == number), None)
            picked = chosen_set(value)
            log.info("[CHALLENGE LIST] the window tells its choice: group %s%s%s", name or ("none" if not number else "not known here"),
                     ", set " + next((s for s, n in SETS.items() if _asset64(n) == picked), "not known here") if picked else "",
                     "; the rest of it was not read (the bits are in client_clicks.jsonl)" if shot.get("Unread") else "")
            challenge_summary.heard(value)
            if choice() >= 2 and name is not None and challenge_summary.follows():
                first, per, summary = first_choice(groups(), lambda g: table().sets_of([g]))
                kept = challenge_summary.personal(_shown_group if _shown_group in per else first, per, summary)
                sets = {GROUP[g]: [SETS[n] for n in table().sets_of([g])] for g in per}
                if kept.told(challenge_summary.read(value, sets), challenge_summary.frame_of(shot)):
                    again, _shown_group = True, name
            elif choice() >= 3 and name is not None:
                shown = _shown_group or first_choice(groups(), lambda g: table().sets_of([g]))[0]
                again, _shown_group = again or name != shown, name
                if name != shown:
                    challenge_summary.adopt()
        if again and _now is not None and callable(_now.changed):
            _now.changed()
    except Exception as ex:  # noqa: BLE001 - a message of the game must not end the server's reading
        log.warning("[CHALLENGE LIST] the window's choice could not be read: %s: %s", type(ex).__name__, ex)
        return False
    return again


# ---- the layouts -------------------------------------------------------------------------------------------------
def _shape(asset, mode: int) -> dict | None:
    from . import script_state
    records = _dictionary()
    if isinstance(asset, int) and asset < 1 << 32:
        if not 0 <= asset < len(records) or not isinstance(records[asset], int):
            return None
        asset = records[asset]
    return script_state.state_for(asset, mode)


def _copy_shape() -> dict | None:
    from . import producer
    return _shape(producer.ds_asset_id(COPY_SCRIPT), producer.DS_SYNC_REMOTE)


_fits: dict = {}


def kinds_fit(wanted: int = 3) -> str:
    """As _kinds_fit, worked out once for each step (the layouts are a file that does not change while the server runs)."""
    if wanted not in _fits:
        _fits[wanted] = _kinds_fit(wanted)
    return _fits[wanted]


def _kinds_fit(wanted: int = 3) -> str:
    """"" when the recorded layouts are what this file was written for (as far as step `wanted` needs them); else what
    is different. A value of a wrong kind crashes the game, so nothing is sent then."""
    from . import producer
    try:
        manager, panel = _shape(MANAGER, producer.DS_SYNC_SIMULATED), _shape(PANEL, producer.DS_SYNC_SIMULATED)
        if not manager or not panel:
            return "a layout is not recorded (data/script_state.json)"
        kinds = manager.get("var_kinds") or []
        if (manager.get("var_members"), manager.get("branch_bits"), len(kinds)) != (MANAGER_MEMBERS, MANAGER_BIT_COUNT, 8):
            return f"script {MANAGER} has another layout"
        if (tuple(kinds[WRAPPERS]), tuple(kinds[GROUPS]), tuple(kinds[PANEL_TYPE])) != (
                (80, MAP_KIND), (16, LIST_KIND), (8, STRUCT_KIND)):
            return f"the members of script {MANAGER} are of another kind"
        kinds = panel.get("var_kinds") or []
        if panel.get("var_members") != PANEL_MEMBERS or len(kinds) != PANEL_MEMBERS or tuple(kinds[PANEL_MANAGER]) != (
                4, STRUCT_KIND) or tuple(kinds[PANEL_ENUM]) != (8, STRUCT_KIND):
            return f"script {PANEL} has another layout"
        if wanted < 2:
            return ""
        if wanted == 4:                                  # the record InterfaceState, a variable like the copy's record
            return "" if tuple(kinds[PANEL_STATE]) == (112, STRUCT_KIND) else f"member 0 of script {PANEL} is of another kind"
        wrapper = _shape(WRAPPER, producer.DS_SYNC_REMOTE)
        kinds = (wrapper or {}).get("var_kinds") or []
        if not wrapper or (wrapper.get("var_members"), wrapper.get("branch_bits"), len(kinds)) != (
                WRAPPER_MEMBERS, WRAPPER_BIT_COUNT, 4):
            return f"script {WRAPPER} has another layout"
        if (tuple(kinds[COMPLETE]), tuple(kinds[SET])) != ((80, MAP_KIND), (8, STRUCT_KIND)):
            return f"the members of script {WRAPPER} are of another kind"
        if wanted < 3:
            return ""
        copy = _copy_shape()
        kinds = (copy or {}).get("var_kinds") or []
        if not copy or (copy.get("var_members"), copy.get("branch_bits")) != (COPY_MEMBERS, COPY_BIT_COUNT) or \
                [tuple(k) for k in kinds] != [(112, STRUCT_KIND)]:
            return "the part RootScript_EachChallenge has another layout"
        return ""
    except Exception as ex:  # noqa: BLE001 - no dictionary, a broken file
        return f"{type(ex).__name__}: {ex}"


def copy_number() -> int | None:
    """The part's number in the game's dictionary (8), None when the dictionary at hand has no such record: then no rows."""
    from . import producer, sim
    _dictionary()
    return sim.ADIC_RECORDS.index(producer.ds_asset_id(COPY_SCRIPT)) if producer.ds_asset_id(COPY_SCRIPT) in sim.ADIC_RECORDS \
        else None


# ---- one challenge set in the world ------------------------------------------------------------------------------
class Wrapper:
    """The thing that holds one challenge set: script 629, and with step 3 one copy of its part per challenge."""

    def __init__(self, lists: "Lists", name: str, number: int, appear: int) -> None:
        self.lists, self.name, self.number, self.appear = lists, name, number, appear
        self.keys = list(lists.table.sets[name])
        self.rows = [lists.table.rows[k] for k in self.keys]
        self.told = None                                 # what the game was last told (see now)
        self.texts = 2
        self.frame_looked = -LOOK_EVERY
        self.stamp = -1
        self.named = False                               # the manager's map names it already
        self.when: dict = {}                             # challenge -> the second it was seen done
        self._made = None
        self.shown_frame = None                          # the message the game first had it in

    def now(self) -> tuple:
        """What the server has counted for this set, as something to compare."""
        out = []
        for key, row in zip(self.keys, self.rows):
            done, parts = counted(key, row)
            if done and key not in self.when:
                self.when[key] = float(int(time.time()))
            out.append((done, tuple(parts)))
        return tuple(out)

    def instances(self, counts: tuple | None = None) -> list:
        """[(instance number, script, state)] as producer.encode_ds_payload takes them."""
        from . import producer
        from .inventory import AssetRef
        counts = self.now() if counts is None else counts
        root = _shape(WRAPPER, producer.DS_SYNC_REMOTE)
        complete = AssetMap({row["netid"]: Box(BOX_BOOL, Flag(done)) for row, (done, _) in zip(self.rows, counts)})
        state = dict(root, branch_value=_hex(SWITCH + "_WRAPPER_BITS", 7, WRAPPER_BIT_COUNT),
                     var_values={COMPLETE: complete, SET: AssetRef(SETS[self.name])})
        if not self.lists.rows_wanted:
            return [(1, WRAPPER, state)]
        copy, bits, number = _copy_shape(), _hex(SWITCH + "_COPY_BITS", 0x19, COPY_BIT_COUNT), copy_number()
        out = [(1, WRAPPER, dict(state, nodes=WRAPPER_NODES,
                                 custom_data={EACH_CHALLENGE: copies_list([(2 + i, i) for i in range(len(self.rows))])}))]
        for i, (key, row, (done, parts)) in enumerate(zip(self.keys, self.rows, counts)):
            record = status(row, done, parts, self.texts, self.when.get(key, 0.0))
            out.append((2 + i, number, dict(copy, parent=1, branch_value=bits, var_values={COPY_STATUS: record})))
        return out

    def data(self, counts: tuple | None = None):
        """The script data, with fewer texts when it would be too much for one message. Made once for each state of
        the counts: a set that waits for room is asked for in every message."""
        from . import producer
        counts = self.now() if counts is None else counts
        key = (counts, self.texts, self.lists.rows_wanted)
        if self._made is not None and self._made[0] == key:
            return self._made[1]
        while True:
            bits = producer.encode_ds_data(self.instances(counts), producer.DS_SYNC_REMOTE, 0)
            if bits.num_bits <= most() or self.texts == 0 or not self.lists.rows_wanted:
                break
            self.texts -= 1
            log.info("[CHALLENGE LIST] %s: %d bits are too many for one message, %s are left out", self.name, bits.num_bits,
                     "the descriptions" if self.texts == 1 else "the objectives' texts")
        self._made = ((counts, self.texts, self.lists.rows_wanted), bits)
        return bits

    def entity(self):
        from . import producer
        asset = producer.ds_asset_id(WRAPPER_RECIPE)
        e = producer.Entity(entity_id=self.number, archetype="DR_ChallengeSetWrapper",
                            sync_mode=producer.DS_SYNC_REMOTE, appear_frame=self.appear)
        e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET
        e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = lambda frame: producer.encode_replication_desire_bucket(
            asset, frame_offset=max(0, frame - self.appear), guid=None)
        sent = producer.SentOnce()

        def ds_data(frame):
            self.lists.seen(self, frame)
            counts = self.told
            if counts is None or self.stamp != self.lists.stamp or frame - self.frame_looked >= LOOK_EVERY:
                self.stamp, self.frame_looked = self.lists.stamp, frame
                counts = self.now()
            if not sent.due(frame) and counts == self.told:
                return None
            if counts != self.told and self.told is not None:
                log.info("[CHALLENGE LIST] %s: the counts changed, the game is told", self.name)
            sent.note(frame)
            self.told = counts
            return self.data(counts)

        def lost(alone=False):
            sent.first = sent.last = None                # all of it again: every telling here is the whole data
        e.ds_data, e.ds_lost = ds_data, lost
        return e


class Lists:
    """One for each join."""

    def __init__(self, world, body: int, changed=None) -> None:
        self.world, self.body, self.changed = world, body or 3, changed
        self._game = getattr(world, "things", None)
        self.level = level()
        self.why_not = ""
        self.wrappers: dict = {}                         # set name -> Wrapper, those that are in the world
        self.stamp = 0                                   # goes up with every event: the counts may have moved
        self.rows_wanted = False
        self.table = None
        if not self.level:
            return
        self.why_not = kinds_fit(self.level)
        if not self.why_not and self.level >= 2:
            try:
                self.table = table()
            except Exception as ex:  # noqa: BLE001 - no table: the tabs still show
                self.why_not = f"data/challenges.json was not read ({type(ex).__name__}: {ex})"
        if self.why_not:
            log.warning("[CHALLENGE LIST] %s=%s is cut down to what fits: %s", SWITCH, LEVELS[self.level - 1], self.why_not)
            self.level = 1 if not kinds_fit(1) else 0
            if not self.level:
                return
        log.info("[CHALLENGE LIST] step %s: the manager is on the body%s%s", LEVELS[self.level - 1],
                 "" if self.level < 2 else ", the sets follow",
                 "" if not choice() else "; the window's choice: " + CHOICES[choice() - 1])
        if self.level >= 2:
            wait = _number(SWITCH + "_LATER", 5.0)
            if wait > 0 and callable(getattr(world, "at", None)):
                world.at(getattr(world, "clock", 0.0) + wait, self.arm)
            else:
                self.arm()

    def here(self) -> bool:
        """Still the join this was made for, and the switch still says so."""
        return bool(level()) and getattr(self.world, "things", None) is self._game

    def heard(self, what=None, facts=None) -> None:
        """The listener of events.py: something was counted, perhaps."""
        self.stamp += 1

    def listen(self) -> None:
        """progression.py takes all listeners out at each join, after this was made: so it is put in again when missing."""
        try:
            from . import events
            if not any(f == self.heard for f, _ in events._listeners):
                events.listen(self.heard)
        except Exception:  # noqa: BLE001 - then the counts are looked at every two seconds only
            pass

    def arm(self) -> None:
        """Puts the sets' things into the world. Never raises: the manager alone stays."""
        if self.wrappers or self.level < 2 or not self.here():
            return
        try:
            self._arm()
        except Exception as ex:  # noqa: BLE001
            log.warning("[CHALLENGE LIST] no challenge sets in the world: %s: %s", type(ex).__name__, ex)

    def _arm(self) -> None:
        from . import producer
        prod = getattr(self.world, "producer", None)
        if prod is None:
            raise ValueError("this world sends nothing")
        self.rows_wanted = self.level >= 3 and copy_number() == COPY_NUMBER
        names = self.table.sets_of(groups())
        most = int(_number(SWITCH + "_SETS", len(names)))
        appear = max(1, prod.frame_index + 1)
        for name in names[:most]:
            number = next((n for n in ENTITY_IDS if n not in prod.entities), None)
            if number is None:
                log.warning("[CHALLENGE LIST] no number is free for %s and the sets after it", name)
                break
            room = getattr(self.world, "room_bits", None)
            if room is not None and self.world.used_bits(wild=False) + RECORD_ROOM > room:
                log.warning("[CHALLENGE LIST] the messages have no room for %s and the sets after it", name)
                break
            producer.try_out([Wrapper(self, name, number, appear).entity()])     # a fault shows here, not in a message
            made = Wrapper(self, name, number, appear)
            prod.add_entity(made.entity())
            if room is not None:
                self.world.room_bits -= RECORD_ROOM
            self.wrappers[name] = made
        self.listen()
        log.info("[CHALLENGE LIST] %d challenge sets are in the world (entities %s)%s", len(self.wrappers),
                 ", ".join(str(w.number) for w in self.wrappers.values()),
                 ", each with its challenges' rows" if self.rows_wanted else ", without rows")

    def seen(self, wrapper: Wrapper, frame: int) -> None:
        """Called while a message is made. The manager's map names a set only when the game has had its thing for
        NAME_AFTER messages: a message can be lost, and a name for a thing the game does not have is not tried."""
        self.listen()
        if wrapper.named:
            return
        shown = getattr(getattr(self.world, "producer", None), "_shown", ())
        if wrapper.number not in shown:
            wrapper.shown_frame = None
        elif wrapper.shown_frame is None:
            wrapper.shown_frame = frame
        elif frame - wrapper.shown_frame >= NAME_AFTER:
            wrapper.named = True
            if callable(self.changed):
                self.changed()                           # the body's scripts go out again, with the map

    def there(self) -> dict:
        """{set's number: entity} of the sets the map may name now."""
        prod = getattr(self.world, "producer", None)
        entities, shown = getattr(prod, "entities", {}), getattr(prod, "_shown", ())
        out = {}
        for name, w in self.wrappers.items():
            e = entities.get(w.number)
            if w.named and e is not None and e.archetype == "DR_ChallengeSetWrapper" and not e.leaving and w.number in shown:
                out[SETS[name]] = w.number
        return out


_now: Lists | None = None                                # of the newest join: the server has one player


def joined(world, body: int = 3, changed=None) -> Lists | None:
    """HOOK: ds/server.py, once per join, after the map's things are put in. Never raises. None while the switch is off."""
    global _now, _shown_group
    _shown_group = None
    if _now is not None:
        try:
            from . import events
            events.forget(_now.heard)
        except Exception:  # noqa: BLE001
            pass
        _now = None
    if not level():
        return None
    try:
        _now = Lists(world, body, changed)
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[CHALLENGE LIST] %s is left out: %s: %s", SWITCH, type(ex).__name__, ex)
        _now = None
    return _now


def body_scripts(extra: str) -> str:
    """The body's scripts plus the challenge manager: at the end, so the numbers of the others stay. Only when the window's
    script (932) is among them. HOOK: panels.HudPanels.body_scripts."""
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    if not level() or str(PANEL) not in have or str(MANAGER) in have or kinds_fit(1):
        return extra
    return f"{extra},{MANAGER}"


def live_state(netid: int, made: dict | None, state: dict, entity: int = 0) -> dict | None:
    """`made` is what the others gave for this script (None: they have no part in it), `state` what they were given.
    -> `made` itself while the switch is off. HOOK: panels.HudPanels.live_state. Never raises.
    The groups and the panel type need no join (they are the same for every player); the map of the sets does."""
    if not level():
        return made
    try:
        from .inventory import AssetRef, EntityRef, ListOf
        if (netid, state.get("var_members")) == (MANAGER, MANAGER_MEMBERS):
            if kinds_fit(1):
                return made
            values = {**(state.get("var_values") or {}), GROUPS: ListOf(*(AssetRef(GROUP[g]) for g in groups())),
                      PANEL_TYPE: AssetRef(PERSONAL_PANEL)}
            there = _now.there() if _now is not None and _now.level >= 2 and _now.here() else {}
            values.pop(WRAPPERS, None)
            if there:
                values[WRAPPERS] = AssetMap({k: Box(BOX_ENTITY, EntityRef(v)) for k, v in there.items()})
            bits = _hex(SWITCH + "_BITS", 0, MANAGER_BIT_COUNT)
            if bits & MANAGER_NEVER:
                if "never" not in _warned:
                    _warned.add("never")
                    log.warning("[CHALLENGE LIST] %s_BITS: bits 2 and 6 are not sent (they crash the game)", SWITCH)
                bits &= ~MANAGER_NEVER
            return dict(state, branch_value=bits, var_values=values)
        if made is not None and (netid, made.get("var_members")) == (PANEL, PANEL_MEMBERS):
            values = made.get("var_values") or {}
            if getattr(values.get(PANEL_ENUM), "netid", None) != PERSONAL_WINDOW or kinds_fit(1):
                return made                              # the party window asks a party: there is none
            more = {}
            if PANEL_MANAGER not in values:
                more[PANEL_MANAGER] = EntityRef(entity or 3)
            from . import challenge_summary
            # `state` is what went out last, so without `follow` the first record stays for the whole join (FOUND 26 December: the group
            # tab's answer of run 135852, 15:25:53, held the old record, and the game took no notice of it)
            if choice() and (PANEL_STATE not in values or challenge_summary.follows()):
                if not kinds_fit(4):
                    record = interface_state(_shown_group)   # steps 4 to 6: without it the game cannot select a group
                    if record is not None:
                        more[PANEL_STATE] = record
                elif "record" not in _warned:                # said once: else the step looks on and sends nothing new
                    _warned.add("record")
                    log.warning("[CHALLENGE LIST] %s=%s: the window's record is NOT sent (%s); this run is as `status`",
                                SWITCH, CHOICES[choice() - 1], kinds_fit(4))
            return dict(made, var_values={**values, **more}) if more else made
        return made
    except Exception as ex:  # noqa: BLE001
        log.error("[CHALLENGE LIST] the manager could not be written: %s: %s", type(ex).__name__, ex)
        return made


def state() -> dict:
    """For saving: the group the window showed last (the counts are in challenges.py)."""
    return {"group": _shown_group} if _shown_group else {}


def restore(saved) -> None:
    """The group the window showed when the player left is the one it shows again. Call it after `joined`."""
    global _shown_group
    name = saved.get("group") if isinstance(saved, dict) else None
    if name in groups() and name != _shown_group:
        _shown_group = name
        from . import challenge_summary
        challenge_summary.forget()
        if _now is not None and callable(getattr(_now, "changed", None)):
            _now.changed()
