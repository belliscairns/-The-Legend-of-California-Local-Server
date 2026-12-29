"""The top right of the game's own HUD: the names of the area, and pinned challenges with live counts (23 December 2026).
Seen in a game: `area` (runs 030958 and 031330, 24 December), nothing else of it. Off without ALTA_HUD_TRACK: nothing is announced, no script is added, no state is touched,
and the server sends the same bytes as before.

  ALTA_HUD_TRACK=area0    TRY ALONE, 1st. Script 713 (DR_Player_LocationManager) on the player's body exactly as recorded,
                          nothing switched on, nothing filled in. Shows nothing: it only tells whether the game takes it.
  ALTA_HUD_TRACK=area     2nd. That, and its two names and the tier of the area the player stands in:
                          "SIERRA NEVADA" / "YOSEMITE" with the small square in the tier's colour. The game's own part
                          draws them. Two texts are announced (numbers 12850 to 12895), other ones as the player walks.
  ALTA_HUD_TRACK=pin      3rd. A pinned challenge as a box under the tutorial's: its title, no rows. Only forms that were
                          SEEN (tip_widget.py steps box to rows, runs 093649, 093731, 141756). OURS: it is the tutorial's
                          box, so the small word above the title is "TUTORIAL", not the challenge icon.
  ALTA_HUD_TRACK=pinrows  4th (ALTA_TIP_WIDGET=rows was SEEN in run 141756, "Loot Debris 0/3"): that, and a row for each objective with
                          its count, "Kill Wolves 3/6", ticked when done. (With ALTA_TIP_WIDGET=rowbits the pinned rows
                          are written with those bits too.)
  ALTA_HUD_TRACK=tracked  the game's OWN way: the pinned challenges are named in the challenge window's record
                          (script 932, InterfaceState.TrackedChallengeCriteria). Draws only if the challenge window's
                          rows draw (ALTA_CHALLENGE_LIST=status), because the title and the rows come from the same
                          place. Needs its own hook line in panels.py. May be joined with pin: then both are tried.
  ALTA_HUD_TRACK=warning  say_warning("Axe not strong enough") shows the game's BIG message (hud_status.py's banner, SEEN
                          in run 092824). It is NOT the red line under the compass: see NOT BUILT.
  ALTA_HUD_TRACK=1        area and pin.
Words can be joined with commas. Knobs, read only while a word above is on:
  ALTA_HUD_TRACK_PIN=CRI_Journal_Player_Animals_Small_1   pinned from the join on (key or title, several with commas), so
                          a short run needs no chat command. Works without ALTA_CHALLENGES too: every count is 0 then.
  ALTA_HUD_TRACK_AREA_PART=1   only if `area` shows nothing: bit 8 of 713 is sent as 1 (its "Predicting Client Only" state).
In the chat: /challenges pin 3, /challenges pin (what is pinned), /challenges unpin 3, /challenges unpin (all).

THE AREA NAMES. Marks: READ = a file on this disk ("reader" = emulator_out/swarm4/game-side/reader/out), MEASURED = worked
out offline, SEEN = a recorded game run, INFERRED, UNKNOWN.
  READ reader/DR_Player_LocationManager.txt: script 713, made by the player's body. As Simulated its variables 15
    TEMP_SubZoneName and 16 TEMP_ZoneName are Strings and 17 TEMP_ZoneTags is a list of assets (lines 20 to 22). The
    states that fill them are "Server Only" (lines 110 to 114, with the game's own comment that the names are worked out on
    the server). State [4] is "Predicting Client Only", part RootScript_ClientData (line 93): it runs in the game alone.
    That part (line 255 on) works DisplayedZoneName, DisplayedSubZoneName and Tier out of the three variables
    (Tier = TEMP_ZoneTags.First(t => t.ETier), colour = Tier.DifficultyData.Color) and feeds the HUD's own child widget
    "LocationPanel" (ZoneName, SubZoneName) and its child "Tier" (TierColor), states [2] and [3].
  MEASURED data/script_state.json (kinds_fit checks it before anything is sent): 713 as Simulated has 33 variables and 45
    bits; 15 and 16 are 16 bytes of the String kind, 17 is 16 bytes of the kind of the HUD's list of open windows.
  READ reader/index.tsv lines 3499 to 3502: STUI_ETier_1 to 4 are the numbers 178, 107, 227, 344.
  SEEN and used: a String variable as producer.Text of an announced text (run 184311); a list of assets (windows.py);
    a part that only the game runs draws from the root's variables (the crafting list, run 013116; "Head Back to Safety",
    run 093004); a widget finds Self().IHUD.HUDData.WidgetHandle (the banner, run 092824).
  INFERRED, so a run has to show it: that 713 can sit on the body with every bit 0 (its other states make a travel
    calculator, track zones, teleport: all need a bit or a variable that is not sent); that the client-only part starts
    without bit 8 (as 2886's part did, SEEN; if not: ALTA_HUD_TRACK_AREA_PART=1); that a tier asset in TEMP_ZoneTags
    counts as "t.ETier".
  OURS: the zone is the region of data/areas.json ("Sierra Nevada"), the sub zone is the place name nearest to the middle
    of the area the player is in (the areas have no name of their own in that file), the tier is zones.py's dealing.
  A text keeps its number for the whole run of the server (the game keeps what it was told, READ 148c29c60). 10 numbers
  for regions, 36 for places: after 36 different places the sub zone's line stays as it was. Only the two texts on the
  screen are announced (each announced text is sent in every world message).

PINNED CHALLENGES. Three ways were read; two are built.
  1. `pin`, `pinrows` (built, in tip_widget.py): one more copy of the tutorial box's part 1325 with a record made here.
     A box is {"key", "netid", "name_key", "objectives", "counts", "done"} in the shape of a tip; tip_widget.py asks
     boxes() twice a second and sends the body's scripts again when a count moved. Every text is the game's own
     (table "Content", MEASURED: all 248 challenges name only that table); a challenge whose asset or title has no number
     in the game's dictionary is refused with a sentence.
  2. `tracked` (built here, hook in panels.py): READ reader/DR_Player_ChallengesPanel.txt: script 932 state [7] is
     "Predicting Client Only", part RootScript_ClientOnly: it asks the manager's wrappers for every status (AllStatus) and
     makes, for each asset in InterfaceState.TrackedChallengeCriteria, the widget WBP_JournalTracking in the HUD's
     "Objectives" place (SlotOrder 3, Title: Status.Name) and a row for each objective. The game makes all copies
     itself. The server only has to name the assets: member 2 of record 182 (READ ghidra/out/step6/i1items/
     global_types.json: TrackedChallengeCriteria, a list of assets), which is member 0 of 932. challenge_list.py owns
     that record; panel_state() adds the one member to what it made. The window's pin button comes back as that same
     record ("Exit to Server", action [5] of the part ClientOnlyInterface): reading it is challenge_list.py's.
     UNKNOWN whether Status is found: the challenge window's own rows were not drawn in any run (092920 to 093554), and
     they come from the same AllStatus. With an empty Status the box has no title and no rows.
  3. not built: the HUD's job line (script 1405, TrackedJob) with a thing whose script 1377 carries the title as a
     String and the record as CriteriaStatus (READ reader/DR_HUD_TrackingList.txt part RootScript_Client_TrackJob:
     rows from ^TrackedJob.ITask.Status.ObjectiveStatus, made by the game itself). It would give any title, but
     job_window.py owns TrackedJob and its line was not SEEN yet.

NOT BUILT: the red line under the compass ("AXE NOT STRONG ENOUGH"). READ reader/DR_Component_AttackType_Tool_Axe.txt
  line 325: it is ITF_ISystemMsg_Procedure_PlaySystemMessage with Text("Content", "Script_LumberJacking_WeakAxeError")
  and the type STUI_ESystemMsgType_Error_PlayerInput (number 1468). READ reader/DR_SystemMessageHandler.txt: script 659
  on the body keeps SystemMsgArray (member 9 as Simulated) and draws one copy of its part RootScript_1_EachMessage
  (dictionary number 994, MEASURED) for each record in it: a "for each RECORD value" state [2]. Missing:
    * how the list of copies of a "for each record value" is written (the readers for assets, 1472c86f0, and for
      indices, 1472c5b40, are READ; the one for records is one of the 24 that copy_readers.py lists and was not read:
      inside such a list an asset is 8 raw bytes, so a Text inside the record may not be a number there either);
    * the key "Script_LumberJacking_WeakAxeError" has no number in the game's dictionary (MEASURED): it would have to be
      announced like "Content" (12602 in tip_widget.py);
    * the record SystemMsg (9 members, READ reader/all_STU.txt line 4143) was never sent.
  Three forms nobody has sent, one of them not even read: not safe. say_warning() uses the banner until then."""
from __future__ import annotations

import json
import logging
import math
import os
import unicodedata
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.hud_track")

SWITCH, PIN_SWITCH, PART_SWITCH = "ALTA_HUD_TRACK", "ALTA_HUD_TRACK_PIN", "ALTA_HUD_TRACK_AREA_PART"
WORDS = ("area0", "area", "pin", "pinrows", "tracked", "warning")
OFF, ON = ("", "0", "off", "no", "false"), ("1", "on", "yes", "true")
DATA = Path(__file__).resolve().parents[2] / "data"
HUD = 279
LOCATION, LOCATION_MEMBERS, LOCATION_BIT_COUNT = 713, 33, 45     # DR_Player_LocationManager as Simulated
SUB_ZONE_NAME, ZONE_NAME, ZONE_TAGS = 15, 16, 17                 # TEMP_SubZoneName, TEMP_ZoneName, TEMP_ZoneTags
CLIENT_PART_BIT = 1 << 8                                         # state [4]; only with ALTA_HUD_TRACK_AREA_PART=1
TIERS = {1: 178, 2: 107, 3: 227, 4: 344}                         # STUI_ETier_1 to 4
ZONE_NUMBERS, SUB_NUMBERS = range(12850, 12860), range(12860, 12896)     # announced; 12896 to 12899 are not used
LETTERS = 40                                                     # of a name: it is sent in every message while shown
LOOK = 1.0                                                       # seconds between two looks at where the player is
PANEL, PANEL_MEMBERS, PANEL_STATE, PANEL_ENUM = 932, 9, 0, 6     # DR_Player_ChallengesPanel as Simulated
PERSONAL_WINDOW = 1716                                           # STUI_EHudPanel_Challengees_Personal
STATE_TYPE, STATE_MEMBERS, TRACKED, BY_SET = 182, 5, 2, 4        # ChallengeManagerInterfaceState; two of its members
PIN_MOST, ROWS_MOST = 3, 12                                      # boxes at a time; rows of one box
WEAK_AXE = "Axe not strong enough"                               # what the gathering code says through say_warning()

_texts: dict[str, int] = {}                              # name -> its number, for this run of the server
_pins: list[str] = []                                    # keys of the pinned challenges, in their order
_rows: dict | None = None                                # data/challenges.json "challenges", read once
_assets: dict | None = None                              # asset id -> its number in the game's dictionary
_warned: set = set()
_now: "_Join | None" = None                              # of the newest join: the server has one player


def chosen(text: str | None = None) -> frozenset:
    """What ALTA_HUD_TRACK switches on, out of WORDS. Empty = off."""
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    names = {n.strip() for n in text.split(",") if n.strip()} - set(OFF)
    if names & set(ON):
        names = names - set(ON) | {"area", "pin"}
    for name in sorted(names - set(WORDS) - _warned):
        _warned.add(name)
        log.warning("%s: nothing is called %r; there are: %s", SWITCH, name, ", ".join(WORDS))
    return frozenset(names & set(WORDS))


def _dictionary() -> list:
    from . import sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return sim.ADIC_RECORDS


def _shape(netid: int) -> dict | None:
    from . import producer, script_state
    records = _dictionary()
    if not 0 <= netid < len(records):
        return None
    return script_state.state_for(records[netid], producer.DS_SYNC_SIMULATED)


def _kinds(shape: dict | None) -> list:
    return [tuple(k) for k in (shape or {}).get("var_kinds") or ()]


def area_fits() -> str:
    """"" when the recorded layout of 713 is what this file was written for; else what is different. Nothing is sent then."""
    from . import script_state
    place, hud = _shape(LOCATION), _shape(HUD)
    if not place or not hud:
        return f"the layout of script {LOCATION} or {HUD} is not recorded (data/script_state.json)"
    kinds = _kinds(place)
    if (place.get("var_members"), place.get("branch_bits"), len(kinds)) != (LOCATION_MEMBERS, LOCATION_BIT_COUNT, LOCATION_MEMBERS):
        return f"script {LOCATION} has another layout"
    text = (16, script_state.TEXT_KIND)
    if kinds[SUB_ZONE_NAME] != text or kinds[ZONE_NAME] != text or kinds[ZONE_TAGS] != (_kinds(hud) + [None] * 4)[3]:
        return f"the variables {SUB_ZONE_NAME} to {ZONE_TAGS} of script {LOCATION} are of other kinds"
    if any(n >= len(_dictionary()) for n in TIERS.values()):
        return "the game's dictionary is not there"
    return ""


# ---- the area's names ----------------------------------------------------------------------------------------------
def plain(text) -> str:
    """A name as it can be announced: plain letters only (an accent is dropped, the letter stays: "La Canada"), not
    longer than LETTERS."""
    out = "".join(c for c in unicodedata.normalize("NFKD", str(text or "")) if " " <= c <= "~").strip()
    return " ".join(out.split())[:LETTERS].strip()


def names_of(zones, x: float, y: float) -> tuple:
    """(zone, sub zone, tier) of the place: the region, the place name nearest to the middle of its area, zones.py's
    tier. ("", "", 0) on the sea and without a map of the areas."""
    number = zones.at(x, y) if zones is not None else 0
    area = zones.areas.get(number) if number else None
    if area is None:
        return "", "", 0
    zone = plain(str(area.get("region") or "").replace("_", " ").title())
    middle = area.get("middle") or (x, y)
    sub = plain(min(area["names"], key=lambda one: math.dist(one[1:3], middle))[0]) if area.get("names") else ""
    return zone, sub, int(zones.tiers.get(number, 0))


def number_of(text: str, pool: range) -> int | None:
    """The number this name has for the whole run of the server; None when it is empty or the pool is given away."""
    text = plain(text)
    if not text:
        return None
    if text not in _texts:
        free = next((n for n in pool if n not in _texts.values()), None)
        if free is None:
            if pool.start not in _warned:
                _warned.add(pool.start)
                log.warning("[HUD TRACK] no number is left for one more name (%d to %d are given away): %r is not shown",
                            pool.start, pool.stop - 1, text)
            return None
        _texts[text] = free
    return _texts[text] if _texts[text] in pool else None


def _announce(number: int | None) -> bool:
    """Has the name announced from the next message on. Never a number that means something else."""
    from . import producer
    text = next((t for t, n in _texts.items() if n == number), None)
    if number is None or text is None:
        return False
    if producer.ANNOUNCED.setdefault(number, text) != text:
        log.error("[HUD TRACK] the number %d is taken by something else: the name is not sent", number)
        return False
    return True


def _forget(keep=()) -> None:
    """The names that are no longer on the screen need not go out with every message (as hud_status._unname)."""
    from . import producer
    for text, number in _texts.items():
        if number not in keep and producer.ANNOUNCED.get(number) == text:
            del producer.ANNOUNCED[number]


# ---- the pinned challenges -----------------------------------------------------------------------------------------
def _tracker():
    """ds/world/challenges.py's counter of this server; None while ALTA_CHALLENGES is off."""
    try:
        from . import challenges
        return challenges.current
    except Exception:  # noqa: BLE001
        return None


def _table() -> dict:
    global _rows
    if _rows is None:
        tracker = _tracker()
        data = getattr(tracker, "data", None)
        if not isinstance(data, dict):
            data = json.loads((DATA / "challenges.json").read_text(encoding="utf-8"))
        _rows = {k: row for k, row in (data.get("challenges") or {}).items() if row.get("group")}
    return _rows


def _key(entry) -> str | None:
    """The key of a text of the game's table "Content" ("Content:General.KillRabbits" -> "General.KillRabbits")."""
    key = (entry or {}).get("key") if isinstance(entry, dict) else None
    table, _, name = (key or "").partition(":")
    return name if table == "Content" and name else None


def _netid(row: dict) -> int | None:
    """The number of the challenge's asset in the game's dictionary."""
    global _assets
    from . import producer
    if _assets is None:
        _assets = {r: i for i, r in enumerate(_dictionary()) if isinstance(r, int)}
    path = row.get("asset") or ""
    return _assets.get(producer.ds_asset_id(f"{path}.{path.rsplit('/', 1)[-1]}")) if path else None


def why_not(key: str) -> str:
    """"" when this challenge can be a box; else the reason, as a sentence for the player."""
    row = _table().get(key)
    if row is None:
        return "no challenge has that key"
    words = _dictionary()
    if _netid(row) is None:
        return "the game's dictionary has no number for this challenge"
    if _key(row.get("name")) not in words:
        return "the game's dictionary has no number for this challenge's title"
    return ""


def box(key: str) -> dict | None:
    """One pinned challenge in the shape of a tip of the tutorial, with what the server has counted."""
    row = _table().get(key)
    if row is None or why_not(key):
        return None
    words, tracker = _dictionary(), _tracker()
    known = getattr(tracker, "challenges", {}).get(key) if tracker is not None else None
    listed = (row.get("objectives") or [])[:ROWS_MOST]
    if known is not None and len(known.objectives) != len(row.get("objectives") or []):
        known = None
    done = known is not None and key in tracker.done
    objectives, counts = [], []
    for i, o in enumerate(listed):
        total = max(1, int(float(o.get("count") or 0) or 1))
        text = _key(o.get("text"))
        objectives.append({"text_key": text if text in words else None, "count": total, "optional": bool(o.get("optional"))})
        have = total if done else int(max(0.0, min(float(tracker.progress(known.objectives[i])), total))) if known else 0
        counts.append(have)
    return {"key": key, "netid": _netid(row), "name_key": _key(row.get("name")), "objectives": objectives,
            "counts": counts, "done": bool(done)}


def boxes() -> list:
    """The pinned challenges as boxes, in their order. [] while neither pin nor pinrows is on. tip_widget.py asks this."""
    if not box_level():
        return []
    out = []
    for key in list(_pins):
        try:
            one = box(key)
        except Exception as ex:  # noqa: BLE001 - one challenge that cannot be written must not take the others along
            one = None
            if key not in _warned:
                _warned.add(key)
                log.warning("[HUD TRACK] %s cannot be shown: %s: %s", key, type(ex).__name__, ex)
        if one is not None:
            out.append(one)
    return out


def box_level() -> str:
    """"" or the step of tip_widget.py the pinned boxes are written at: "list" for pin, "rows" for pinrows, and "rowbits"
    for pinrows while ALTA_TIP_WIDGET says rowbits."""
    words = chosen()
    if "pinrows" in words:
        return "rowbits" if switches.text("ALTA_TIP_WIDGET").strip().lower() == "rowbits" else "rows"
    return "list" if "pin" in words else ""


def pinned() -> list:
    return list(_pins)


def pin(key: str) -> str:
    """Pins one challenge by its key. -> "" or why not."""
    why = why_not(key)
    if why:
        return why
    if key in _pins:
        return "it is pinned already"
    if len(_pins) >= PIN_MOST:
        return f"{PIN_MOST} challenges are pinned already (/challenges unpin)"
    _pins.append(key)
    _changed()
    return ""


def unpin(key: str | None = None) -> bool:
    """Takes one challenge, or all of them, off the HUD. -> True when something was pinned."""
    before = len(_pins)
    if key is None:
        _pins.clear()
    elif key in _pins:
        _pins.remove(key)
    if len(_pins) != before:
        _changed()
    return len(_pins) != before


def _changed() -> None:
    if _now is not None and callable(_now.changed):
        try:
            _now.changed()                               # the body's scripts go out again
        except Exception:  # noqa: BLE001
            log.exception("[HUD TRACK] the body's scripts could not be asked for again")


def command(tracker, word: str, rest: str = "") -> str:
    """/challenges pin [3 | name], /challenges unpin [3 | name]. `tracker` is challenges.Challenges (its find() knows the
    numbers of the listing). Raises ValueError with a sentence for the player. HOOK: trade_commands.cmd_challenges."""
    if not chosen() & {"pin", "pinrows", "tracked"}:
        raise ValueError(f"pinning is off ({SWITCH}=pin)")
    rest, titles = rest.strip(), {k: getattr(c, "title", k) for k, c in getattr(tracker, "challenges", {}).items()}
    title = lambda key: titles.get(key, key)  # noqa: E731
    if word == "unpin":
        if not rest:
            return "Nothing is pinned any more." if unpin() else "Nothing was pinned."
        c = tracker.find(rest)
        return f"{c.title} is no longer pinned." if unpin(c.key) else f"{c.title} was not pinned."
    if not rest:
        return ("Pinned: " + ", ".join(title(k) for k in _pins) + ".") if _pins else "Nothing is pinned. /challenges pin <number or name>"
    c = tracker.find(rest)
    why = pin(c.key)
    if why:
        raise ValueError(f"{c.title} cannot be pinned: {why}")
    return f"{c.title} is pinned: it is on the HUD, top right."


def _find(text: str) -> str | None:
    """A challenge's key by its key, its title or a part of either (for ALTA_HUD_TRACK_PIN, without a counter)."""
    low, rows = text.strip().lower(), _table()
    if not low:
        return None
    title = lambda row: str((row.get("name") or {}).get("text") or "").lower()  # noqa: E731
    for test in (lambda k, r: k.lower() == low or title(r) == low, lambda k, r: low in title(r), lambda k, r: low in k.lower()):
        hit = next((k for k, r in rows.items() if test(k, r)), None)
        if hit is not None:
            return hit
    return None


# ---- the game's own way: the window's record names what is tracked ------------------------------------------------
def panel_state(netid: int, made: dict | None) -> dict | None:
    """`made` is the state of a body script as panels.py and challenge_list.py made it. For the personal challenge window
    (932) it gets the pinned challenges in its record's member TrackedChallengeCriteria; everything else, and everything
    while `tracked` is off or nothing is pinned, comes back as it is. Never raises.
    HOOK: panels.HudPanels.live_state, round the last line (challenge_list.live_state)."""
    try:
        if made is None or netid != PANEL or made.get("var_members") != PANEL_MEMBERS or "tracked" not in chosen():
            return made
        values = made.get("var_values") or {}
        if getattr(values.get(PANEL_ENUM), "netid", None) != PERSONAL_WINDOW:
            return made
        netids = [n for n in (_netid(_table()[k]) for k in _pins if k in _table()) if n is not None]
        if not netids:
            return made
        from .inventory import AssetRef, ListOf, StructOf
        record = values.get(PANEL_STATE)
        if record is None:
            held = {BY_SET: True}                        # the script's own start value (READ: v0 of 932)
        elif isinstance(record, StructOf) and (record.type_id, record.members) == (STATE_TYPE, STATE_MEMBERS):
            held = dict(record.values)
        else:
            return made                                  # not the record this file knows: it is left alone
        held[TRACKED] = ListOf(*(AssetRef(n) for n in netids))
        return dict(made, var_values={**values, PANEL_STATE: StructOf(STATE_TYPE, STATE_MEMBERS, held)})
    except Exception as ex:  # noqa: BLE001
        log.error("[HUD TRACK] the tracked challenges could not be written: %s: %s", type(ex).__name__, ex)
        return made


# ---- a warning -----------------------------------------------------------------------------------------------------
def say_warning(text: str = WEAK_AXE) -> bool:
    """Shows a warning on the game's HUD. -> False when it could not be shown (then say it in the chat).
    For now it is the game's big message (hud_status.py, which must be on with a banner word): the red line under the
    compass is not built, see NOT BUILT at the top. Never raises."""
    try:
        from . import red_message                        # ALTA_RED_MESSAGES: built now, with the switch of its own
        if red_message.on():
            return red_message.say(plain(text))
        if "warning" not in chosen():
            return False
        from . import hud_status
        now = getattr(hud_status, "_now", None)
        return bool(now is not None and now.say(plain(text)))
    except Exception as ex:  # noqa: BLE001
        log.warning("[HUD TRACK] the warning %r could not be shown: %s: %s", text, type(ex).__name__, ex)
        return False


# ---- one join ------------------------------------------------------------------------------------------------------
class _Join:
    def __init__(self, world=None, changed=None) -> None:
        self.world, self.changed = world, changed
        self._game = getattr(world, "things", None)      # sim.new_game makes a new one: then this join is over
        self.words = chosen()                            # read at the join: the body's scripts are chosen then
        self.zones = None
        self.area: tuple = ("", "", 0)                   # zone, sub zone, tier as the HUD was last told
        self.numbers: tuple = (None, None)               # the numbers of the two names
        self.failed = False
        if "area" in self.words:
            why = area_fits()
            if why:
                log.warning("[HUD TRACK] no area names: %s", why)
                self.words -= {"area"}
        if "area" in self.words:
            from . import zones
            start = getattr(world, "start", None) or self.where()
            self.zones = zones.Zones.load(start) if start else None
            if self.zones is None:
                log.warning("[HUD TRACK] no area names: there is no map of the areas")
                self.words -= {"area"}

    def here(self) -> bool:
        return getattr(self.world, "things", None) is self._game

    def where(self):
        return getattr(getattr(self.world, "player", None), "position", None)

    def look(self) -> None:
        """Once a second: when the player is in another area, the body's scripts go out again."""
        if _now is not self or not self.here() or "area" not in self.words:
            return
        try:
            self.step()
        except Exception:  # noqa: BLE001 - a fault here must not stop the world, and is not written every second
            if not self.failed:
                self.failed = True
                log.exception("[HUD TRACK] a look at the player's area failed; further ones are not logged")
        at = getattr(self.world, "at", None)
        if callable(at):
            at(self.world.clock + LOOK, self.look)

    def step(self) -> bool:
        """-> True when the HUD has to be told other names."""
        place = self.where()
        if place is None:
            return False
        zone, sub, tier = names_of(self.zones, float(place[0]), float(place[1]))
        if not zone:                                     # the sea: the last names stay
            return False
        from . import discovery                          # ALTA_DISCOVER: inside a place its name stands there, not the area's
        inside = discovery.place_here(self.world, float(place[0]), float(place[1]))
        from . import subzones                           # ALTA_SUBZONES=names: the name of the region of the map. Off: "" and None
        sub = inside[0] if inside else subzones.place_name(self.world, float(place[0]), float(place[1])) or sub
        own = None if inside else subzones.number_of(sub)
        if own is not None:
            _texts[sub] = own
        numbers = (number_of(zone, ZONE_NUMBERS), inside[1] if inside else own or number_of(sub, SUB_NUMBERS))
        from . import ranch                              # ALTA_RANCH_NAME: on one's own land the first line is the land's name
        numbers = (ranch.land_name(self.world, float(place[0]), float(place[1])) or numbers[0], numbers[1])
        if numbers[1] is None and sub and self.numbers[0] == numbers[0]:
            numbers = (numbers[0], self.numbers[1])      # no number left for this place: the line stays as it was
        if (numbers, tier) == (self.numbers, self.area[2]):
            return False
        self.area, self.numbers = (zone, sub, tier), numbers
        for number in numbers:
            discovery.announce(number) or _announce(number)
        log.info("[HUD TRACK] area: %s / %s, tier %s", zone, sub or "-", tier or "-")
        if callable(self.changed):
            self.changed()
        return True

    def location_state(self, state: dict) -> dict | None:
        from . import producer
        from . import discovery
        from .inventory import AssetRef, ListOf
        from .producer import Text
        if "area" not in self.words or not self.here() or area_fits():
            return None
        values = dict(state.get("var_values") or {})
        for member in (ZONE_NAME, SUB_ZONE_NAME, ZONE_TAGS):
            values.pop(member, None)
        named = []
        for member, number in ((ZONE_NAME, self.numbers[0]), (SUB_ZONE_NAME, self.numbers[1])):
            text = next((t for t, n in _texts.items() if n == number), None) or discovery.text_of(number)
            if number is not None and producer.ANNOUNCED.get(number) == text is not None:
                values[member] = Text(number)
                named.append(number)
        if named and self.area[2] in TIERS:
            values[ZONE_TAGS] = ListOf(AssetRef(TIERS[self.area[2]]))
        _forget(keep=named)
        branch = state.get("branch_value", 0)
        if switches.on(PART_SWITCH):
            branch |= CLIENT_PART_BIT
        return dict(state, branch_value=branch, var_values=values)

    def close(self) -> None:
        _forget()
        self.words = frozenset()


# ---- the hooks -----------------------------------------------------------------------------------------------------
def joined(server=None, world=None, changed=None) -> "_Join | None":
    """At each join, after hud_status.joined (HOOK: ds/server.py). Never raises. None while the switch is off."""
    global _now, _rows
    try:
        if _now is not None:
            _now.close()
        _now = None
        if not chosen():
            return None
        world = world if world is not None else getattr(server, "world", None)
        changed = changed or getattr(getattr(server, "panels", None), "_changed", None)
        _rows = None                                     # the counter of this join may hold a newer table
        _now = _Join(world, changed)
        if box_level() or "tracked" in _now.words:
            for name in (n.strip() for n in switches.text(PIN_SWITCH).split(",") if n.strip()):
                key = _find(name)
                why = "no challenge is called so" if key is None else "" if key in _pins else pin(key)
                if why:
                    log.warning("[HUD TRACK] %s=%r is not pinned: %s", PIN_SWITCH, name, why)
        if "area" in _now.words:
            _now.step()                                  # the body's scripts were made before this: they go again
            at = getattr(world, "at", None)
            if callable(at):
                at(world.clock + LOOK, _now.look)
        log.info("[HUD TRACK] on: %s%s", ", ".join(sorted(_now.words)) or "nothing fits",
                 f"; pinned: {', '.join(_pins)}" if _pins else "")
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[HUD TRACK] %s is left out: %s: %s", SWITCH, type(ex).__name__, ex)
        _now = None
    return _now


def body_scripts(extra: str) -> str:
    """The body's extra scripts plus the location manager (713) with area0 or area: at the end, so the numbers of the
    others stay. Only beside the HUD script. Unchanged while the switch is off. (The pinned boxes hang on script 2886,
    which tip_widget.body_scripts adds.) HOOK: panels.HudPanels.body_scripts."""
    if not chosen() & {"area0", "area"} or not extra.strip():
        return extra
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    if str(HUD) not in have or str(LOCATION) in have:
        return extra
    try:
        why = area_fits()
    except Exception as ex:  # noqa: BLE001
        why = f"{type(ex).__name__}: {ex}"
    if why:
        log.warning("[HUD TRACK] script %d is left out: %s", LOCATION, why)
        return extra
    return f"{extra},{LOCATION}"


def live_state(netid: int, state: dict | None) -> dict | None:
    """The state of 713 with the names of the player's area; None for every other script, while the switch is off, with
    area0, and before `joined` was called for this join. HOOK: panels.HudPanels.live_state."""
    if _now is None or netid != LOCATION or not state or state.get("var_members") != LOCATION_MEMBERS:
        return None
    try:
        return _now.location_state(state)
    except Exception as ex:  # noqa: BLE001
        log.error("[HUD TRACK] the area's names could not be written: %s: %s", type(ex).__name__, ex)
        return None
