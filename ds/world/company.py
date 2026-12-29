"""The company progress window (key J): a party thing in the world that holds the company's challenges (ALTA_COMPANY).
OFF BY DEFAULT. NOTHING HERE WAS IN A GAME. Built offline on 23 December 2026, gone over on 24 December against the personal
window (L, ALTA_CHALLENGE_LIST=follow), whose rows are SEEN since (runs 103305 and 141756). What that showed about this file:
  * L had no rows as long as its record InterfaceState was empty (run 093554). Here only ALTA_COMPANY=1 sent that record, so every
    first try of a single step would have shown no rows either. Now each step from `manager` on sends it by itself.
  * a click on a tab came to nothing: nobody read which set was chosen. feed() reads it now, and the record goes back with it.
  * all four tabs would have a lock: see ALTA_COMPANY_LOCKS.

  ALTA_COMPANY=party     step 1: one new thing in the world, the party (recipe DR_Party, script 1772), Remote, without a
                         place: its Members and Leader are the player, its DefaultName is "<player>'s Company".
                         Expected: nothing to see. It only tells whether the game takes a party thing.
  ALTA_COMPANY=manager   step 2: that, and on the party the challenge manager (script 1046: the group "Ranch" and the party's
                         panel type) and the tier (script 2). While J is open, the window's script (932) is told that the
                         party holds the challenges. Expected: J opens with a "Summary" button and a search box, as L did
                         in run 093554, and the tabs TIER 1 to TIER 4 (its record is `state` below). No rows.
  ALTA_COMPANY=sets      step 3: that, and one thing per company set (4, script 629, made by challenge_list.Wrapper); the
                         manager's map Wrappers names them two seconds after the game has them.
  ALTA_COMPANY=status    step 4: that, and on each set's thing one copy of RootScript_EachChallenge per challenge, with the
                         record the rows are drawn from. Expected: "Base Camp 1/3" ... and "0/10".
  ALTA_COMPANY=1         status, and ALTA_COMPANY_CHOICE=chosen unless that switch says something else.
Off: nothing is announced, nothing is put into the world, no state is touched; the server's bytes are unchanged.
THE SAFER WAY to the same window, without a party thing, since 25 December 2026: company_window.py (ALTA_COMPANY_WINDOW). Try that first.
TRY EACH STEP ALONE, in this order. ALTA_WINDOWS must hold challenges_party (or be 1): the window's script must be on the body.
REVIEW (23 December): the two windows share ONE copy of script 932 on the body (READ windows.py, live_state: `mine`), and it
  says "personal" while J is not the open window when both are switched on. So with ALTA_WINDOWS=1 the link to the party and
  the record go out at the press of J, together with the change of PanelEnum; with ALTA_WINDOWS=challenges_party alone they
  go out two seconds after the game has the party, before J is pressed, which is how the personal window's link went out in
  the runs it was SEEN in (092920: at the join). FIRST TRIES OF J: ALTA_WINDOWS=challenges_party.
  With a set chosen and no set's thing the list and the track ask Wrappers[the set] and get nothing (READ Proxy5 states 27
  and 30): so `manager` sends the record without a choice, `sets` and `status` with one.

More switches, each only read while ALTA_COMPANY is on:
  ALTA_COMPANY_LOCKS=party     with step 2 and up, a try of its own, after `status` ran: script 1858 on the party, it hands
                               the party's tier out as its progress. Expected: nothing to see, or the lock of tier 1 goes.
  ALTA_COMPANY_LOCKS=body      that, and script 1436 on the player's body with the party named in the party script that
                               ALTA_PARTY_FRAME=1 sends (1366: member 7, bit 36). Expected: tabs up to the company's tier
                               without a lock. WHY: READ DR_Component_ChallengeManager part RootScript_7_EachSet state 1: the
                               lock of a tab is Self().IProgression.Data.Tier.Value < the set's RequiredTier, and nothing
                               gives IProgression without ALTA_LEARN_WINDOW=known. Self() is the party or the body: INFERRED the body,
                               so `body`. With ALTA_LEARN_WINDOW=known (it is set) script 1858 on the body gives a tier already: then 1436
                               is left out, two of them on one thing would both answer, and only the party's name goes into 1366.
  ALTA_COMPANY_CHOICE=0        no step sends the window's record (as this file was before 24 December: then no rows).
  ALTA_COMPANY_CHOICE=state    the normal one of `manager`: the window's own record InterfaceState (member 0 of 932, record 182)
                               is sent as a new player has it: only GroupByChallengeSet = true. The game then chooses.
  ALTA_COMPANY_CHOICE=chosen   the normal one of `sets`, `status` and 1. The server chooses: SelectedGroup = Ranch, PerGroup[Ranch].SelectedSet = the set of the
                               company's tier. WHY: run 093554 showed that the game cannot choose while that record is
                               empty (challenge_list.py, "Why there were no rows"). The same forms as the personal
                               window's steps `state` and `chosen`, SEEN with L. A click on another tab replaces the choice.
  ALTA_COMPANY_SELECT=tier2    which set `chosen` selects (tier1 to tier4), or `summary` for the Summary page.
  ALTA_COMPANY_TITLE=game      the window's title is the game's own text "{0} Progress" (it may show the {0}).
  ALTA_COMPANY_TITLE=plain     the title is "<player>'s Company Progress" as a text of no table (the form mail_window.py
                               calls PlainText: INFERRED, never seen). Each alone, after step 2 showed the window.
  ALTA_COMPANY_TIER=0          step 2 and up without script 2 on the party (then every tier tab shows its lock).
  ALTA_COMPANY_LATER=20        the things come so many seconds after the join. Not set (since 25 December 2026): nothing goes out until J is
                               pressed for the first time or somebody calls ask(); so a fault can never show at a join.
  ALTA_COMPANY_SETS=1          only the first so many sets get a thing (for a first try of step 3 and of step 4).
  ALTA_COMPANY_PARTY_BITS=3    branch bits (hex) of 1772: 0 "I am a party" in, 1 out (the name, the members).
  ALTA_COMPANY_PARTY_VALUES=0  the party's own script goes without its three variables (no name, members, leader). Only to
                               find the cause when step 1 closes the game: first ALTA_COMPANY_PARTY_BITS=0, then this
                               with it. With both, the party is the bare form the sets' things had in run 093408.
  ALTA_COMPANY_BITS=0          branch bits of 1046 on the party. Bits 2 and 6 are never sent (challenge_list.py).
                               400 = its "Client Only" state: only if step 2 opens J and shows nothing at all.
  ALTA_COMPANY_TIER_BITS=5     branch bits of script 2: 0 "I have a tier" in, 2 out. Bit 1 is never sent.
The sets' things use challenge_list's own switches for their bits (ALTA_CHALLENGE_LIST_WRAPPER_BITS, _COPY_BITS, _MOST).

Marks: READ = a file on this disk, MEASURED = worked out offline, SEEN = a recorded game run, INFERRED, UNKNOWN.
"reader" = emulator_out/swarm4/game-side/reader/out, "ghidra" = emulator_out/ghidra/out.

How the real game does it (READ):
  reader DR_PlayerBody.txt state 121: the body starts a second DR_Player_ChallengesPanel (932) with
    ChallengeManager: Self().IPartyMember.PartyEntity, PanelEnum STUI_EHudPanel_Challengees_Party (1719), the colour of
    STUI_ChallengeManager_PanelInterfaceType_Party (3274), and the title as a function:
    TextFormat(Text("GameUI","DR_Player_ChallengesPanel.PartyProgressFormat"), ...ProgressingParty.IParty.CurrentName).
    READ emulator_out/swarm4/downed/hud/GameUI.utf8.csv line 256: that text is "{0} Progress".
  reader DR_Party.txt: the party is a thing of its own, script 1772. State 1 gives IParty (CurrentName: SetName ??
    DefaultName; Members; Leader). State 3 (server only) makes DefaultName = "{0}'s Company" of the leader's name. Its
    part RootScript_Challenges makes the manager for it, state 17 the tier (DR_Component_Tier, InTier STUI_ETier_1).
    reader index.tsv: STUI_ChallengeSetGroup_Ranch (2526) is named by DR_Party; its sets are Ranch_Tier1 to 4.
  reader DR_PartyMember.txt: HOW THE BODY POINTS AT ITS PARTY: script 1366 on the body, variable v8 CurrentParty
    (member 7 as Simulated), handed out as IPartyMember.PartyEntity by its state 19. NOT SENT TODAY (READ ds/server.py
    line 51: the body's scripts are 976, 12, 225, 279, 34, 9, 365 and what the windows add). Not needed for the list:
    in Simulated mode the server writes the window's own variable ChallengeManager (member 8 of 932), as
    challenge_list.py does for the personal window (SEEN: its tabs, run 092920). It would be needed for the title's function.
  reader DR_Component_ChallengeManager.txt part RootScript_Proxy5 (GetInterface): state 31 works out the lock as
    procSrc.ITier.Tier.Value < SelectedSet.RequiredTier.Value; procSrc is the thing the manager is on, the party. So the
    party needs script 2. States 18 to 20 draw one tab per set of the selected group, 32 to 35 the track and the rewards
    from SelectedSet.Rewards: those come out of the game's own set assets, the server sends nothing for them. State 15:
    the row of group tabs is only drawn for more than one group, so J has none (as the owner's picture).
  reader DR_Component_Tier.txt: script 2, variables BaseTier 0, Tier 1, TierOverride 2; state 1 gives Tier.
Where each number is from:
  1772 as Remote: 14 members, 30 bits (AllLandClaims 1, DefaultName 2, Members 5, SetName 7, Leader 10)
  1046 as Remote: 6 members, 11 bits (Wrappers 1, Groups 3, PanelType 4);  2 as Remote: 3 members, 3 bits
                                                MEASURED data/script_state.json; reader, the column "rem"; fits() checks
  2526, 3274, 1719, STUI_ETier_1 to 4 = 178, 107, 227, 344                 READ reader/index.tsv (the test compares)
  records 182 InterfaceState (5 members), 183 PerGroup (4), 185 Summary (3) READ ghidra/step6/i1items/global_types.json
Every form that is written here was sent before by another module:
  a Remote thing of a bare script recipe without a place     SEEN no crash: challenge_list's sets, runs 093408 to 093554
  several scripts on one Remote thing                        SEEN: the map's arrow (worldmap.py, run 003449)
  a list of entities, an entity, an asset, a list of assets  SEEN (worldmap.py, purse.py, windows.py)
  a String by an announced number                            SEEN (downed.py run 184311, hud_status.py run 092824)
  a map asset -> entity box                                  SEEN no crash (challenge_list, run 093408); read: UNKNOWN
  the record InterfaceState with a map asset -> record       SEEN with L (challenge_list `follow`, runs 103305, 141756)
INFERRED, so a run has to show it:
  * the game takes a thing of the bare recipe DR_Party as Remote. A real server most likely sends it as Simulated to its
    members (READ DR_Party state 16 "Client Predict Inherit": the members predict it). Remote is chosen because every
    Remote form here is SEEN and a second Simulated thing must go out again with the body (worldmap.py);
  * the manager's "Client Only" state (11, which defines GetInterface) runs on a Remote thing without its bit. SEEN on the
    body only. If J shows nothing at all in step 2: ALTA_COMPANY_BITS=400, alone;
  * script 2 hands its Tier out with bits 0 and 2. If all four tabs show a lock, ITier is not handed out.
  * the chosen set in what the window tells: since 24 December 2026 input_decode reads the map PerGroup, and feed() takes the
    set from it (challenge_list.chosen_set). What follows is the older way, kept for a record that is still read in part
    (its "Unread" bits): the 64-bit names of the assets stand in it as they are. MEASURED in 40 samples of L in logs/respond-*/client_clicks.jsonl:
    behind a group's name comes first the name of its selected set. The sets of the company are in no other group, so the first
    of their four names is the chosen one. No sample of J exists.
This file calls challenge_list's builders (Wrapper, AssetMap, Box, table, counted through Wrapper), so a repair there is here too.
NOT BUILT: keeping the chosen challenge when the record goes back (the first of the list is chosen again); the title
  as the game's own function; the party's other parts (mail, jobs, wallet, fog of war, ping).
Numbers announced: 12750 to 12799, one for each text (the company's name, the title), kept for the whole server run.
Entities: 24 to 28 (the five that challenge_list.py's eleven personal sets leave free of its 24 to 39)."""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.company")

SWITCH = "ALTA_COMPANY"
LEVELS = ("party", "manager", "sets", "status")
CHOICES = ("state", "chosen")
PARTY_RECIPE = "/Game/Alta/UI/HUD/Party/DR_Party.DR_Party"
PARTY, PARTY_MEMBERS, PARTY_BIT_COUNT = 1772, 14, 30             # DR_Party as Remote
P_DEFAULT_NAME, P_MEMBERS, P_LEADER = 2, 5, 10                   # its members
MANAGER, MANAGER_MEMBERS, MANAGER_BIT_COUNT = 1046, 6, 11        # DR_Component_ChallengeManager as Remote
M_WRAPPERS, M_GROUPS, M_PANEL_TYPE = 1, 3, 4
MANAGER_NEVER = 1 << 2 | 1 << 6                                  # the further bits of its two "Implement in" states
TIER, TIER_MEMBERS, TIER_BIT_COUNT = 2, 3, 3                     # DR_Component_Tier as Remote
GIVES_PARTY, GIVES_BODY, GIVES_BITS = 1858, 1436, 3               # DR_Component_ProgressionRedirector_Party / _Player: 0 members, 2 bits
MEMBER_SCRIPT, MEMBER_PARTY, MEMBER_GIVES = 1366, 7, 1 << 36     # DR_PartyMember on the body: CurrentParty, its state 19 (IPartyMember)
ON_BODY = 1912                                                   # its instance number: behind party_frame.py's 1910 and 1911
T_BASE, T_TIER, TIER_NEVER = 0, 1, 1 << 1                        # BaseTier, Tier; the further bit of its "Implement in"
TIERS = {1: 178, 2: 107, 3: 227, 4: 344}                         # STUI_ETier_1 to 4
GROUP, PARTY_PANEL = 2526, 3274                                  # STUI_ChallengeSetGroup_Ranch, ..._PanelInterfaceType_Party
SET_NAMES = tuple(f"STUI_ChallengeSet_Ranch_Tier{n}" for n in (1, 2, 3, 4))
PANEL, PANEL_MEMBERS = 932, 9                                    # DR_Player_ChallengesPanel as Simulated (on the body)
PANEL_STATE, PANEL_TITLE, PANEL_ENUM, PANEL_MANAGER = 0, 1, 6, 8
PARTY_WINDOW = 1719                                              # STUI_EHudPanel_Challengees_Party (windows.py)
STATE_TYPE, PER_GROUP_TYPE, SUMMARY_TYPE = (182, 5), (183, 4), (185, 3)
I_GROUP, I_PER_GROUP, I_BY_SET, G_SET, G_SUMMARY, SUM_SELECTED = 0, 1, 4, 1, 3, 0
MAP_KIND, LIST_KIND, STRUCT_KIND, TEXT_KIND, ENTITIES_KIND = "14d434300", "14d3e92e0", "14d394fa0", "14d447aa8", "14d3f93d0"
TITLE_FILE, TITLE_KEY = "GameUI", "DR_Player_ChallengesPanel.PartyProgressFormat"
ENTITY_IDS = (24, 25, 26, 27, 28)                                # the party first, then the sets
TEXT_FIRST, TEXT_LAST = 12750, 12799                             # project-status/05-entity-sync/ANNOUNCING_NUMBERS.md
LETTERS = 40
RECORD_ROOM = 130                                                # bits a thing without a place takes in every message
NAME_AFTER = 40                                                  # messages (2 seconds) before a thing is named to others
_texts: dict[str, int] = {}                                      # text -> its announced number, for good
_warned: set = set()
_now = None                                                      # the Company of the newest join


def _off(text: str) -> bool:
    return text in ("", "0", "off", "no", "false")


def level(text: str | None = None) -> int:
    """0 off, 1 party, 2 manager, 3 sets, 4 status, as ALTA_COMPANY says now."""
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    if _off(text):
        return 0
    if text in ("1", "on", "yes", "true", "all"):
        return len(LEVELS)
    if text in LEVELS:
        return LEVELS.index(text) + 1
    if text not in _warned:
        _warned.add(text)
        log.warning("%s=%r is not %s or 1: it stays off", SWITCH, text, ", ".join(LEVELS))
    return 0


def choice() -> int:
    """0 the window's record is not sent, 1 as a new player has it, 2 with the server's choice (ALTA_COMPANY_CHOICE)."""
    if level() < 2:
        return 0
    text = switches.text(SWITCH + "_CHOICE").strip().lower()
    if text in CHOICES:
        return CHOICES.index(text) + 1
    if text == "":                                       # the normal one: without the record there are no rows (run 093554)
        return 1 if level() == 2 else 2
    if not _off(text) and text not in _warned:
        _warned.add(text)
        log.warning("%s_CHOICE=%r is not %s: the record is not sent", SWITCH, text, " or ".join(CHOICES))
    return 0


def locks() -> int:
    """ALTA_COMPANY_LOCKS: 0 off, 1 the party gives its tier as progress, 2 the player's body too."""
    text = switches.text(SWITCH + "_LOCKS").strip().lower()
    return (("party", "body").index(text) + 1) if text in ("party", "body") and level() >= 2 else 0


def title_mode() -> str:
    text = switches.text(SWITCH + "_TITLE").strip().lower()
    return text if level() >= 2 and text in ("game", "plain") else ""


def _hex(name: str, normal: int, bits: int, never: int = 0) -> int:
    try:
        value = int(switches.text(name) or f"{normal:x}", 16) & ((1 << bits) - 1)
    except ValueError:
        log.warning("%s is not a hex number: %x is used", name, normal)
        value = normal
    if value & never and name not in _warned:
        _warned.add(name)
        log.warning("[COMPANY] %s: the bits %x are not sent (a further bit of an \"Implement in\" crashes the game)", name,
                    value & never)
    return value & ~never


def _number(name: str, normal: float) -> float:
    try:
        return max(0.0, switches.number(name, normal))
    except ValueError:
        return normal


# ---- texts -------------------------------------------------------------------------------------------------------
def plain(text) -> str:
    """The text as it can be announced: plain letters only (producer.write_announced sends one byte for each)."""
    out = "".join(c for c in str(text or "") if " " <= c <= "~").strip()
    return " ".join(out.split())


def company_name(player) -> str:
    """READ DR_Party state 3: Format("{0}'s Company", the leader's name)."""
    from . import ranch_more                             # ALTA_RANCH_MORE=name: a name of one's own; "" without it
    if own := ranch_more.company(player):
        return own
    who = plain(player)[:LETTERS - 26].strip()
    return f"{who}'s Company" if who else "Company"


def number_for(text: str) -> int | None:
    """The number the game is told this text by, announced from now on; None when none is left or it is taken."""
    from . import producer
    text = plain(text)
    if not text:
        return None
    if text not in _texts:
        free = next((n for n in range(TEXT_FIRST, TEXT_LAST + 1)
                     if n not in _texts.values() and n not in producer.ANNOUNCED), None)
        if free is None:
            log.warning("[COMPANY] no number is left for one more text: %d letters are not shown", len(text))
            return None
        _texts[text] = free
    number = _texts[text]
    if producer.ANNOUNCED.setdefault(number, text) != text:
        log.error("[COMPANY] the number %d is taken by something else: the text is not sent", number)
        return None
    return number


def _told(text: str) -> int | None:
    """The text's number, only if the game is being told it (announced at the join)."""
    from . import producer
    number = _texts.get(plain(text))
    return number if number is not None and producer.ANNOUNCED.get(number) == plain(text) else None


# ---- the layouts -------------------------------------------------------------------------------------------------
def _shape(netid: int, mode: int) -> dict | None:
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    records = sim.ADIC_RECORDS
    if not 0 <= netid < len(records) or not isinstance(records[netid], int):
        return None
    return script_state.state_for(records[netid], mode)


_fits: dict = {}


def fits(wanted: int = 4) -> str:
    """"" when the recorded layouts are what this file was written for, as far as step `wanted` needs them; else what
    is different. A value of a wrong kind crashes the game, so nothing is sent then. Worked out once for each step."""
    if wanted not in _fits:
        _fits[wanted] = _fits_now(wanted)
    return _fits[wanted]


def _fits_now(wanted: int) -> str:
    from . import producer
    try:
        party = _shape(PARTY, producer.DS_SYNC_REMOTE)
        kinds = [tuple(k) for k in (party or {}).get("var_kinds") or []]
        if not party or (party.get("var_members"), party.get("branch_bits"), len(kinds)) != (
                PARTY_MEMBERS, PARTY_BIT_COUNT, PARTY_MEMBERS):
            return f"script {PARTY} has another layout (data/script_state.json)"
        if (kinds[P_DEFAULT_NAME], kinds[P_MEMBERS], kinds[P_LEADER]) != ((16, TEXT_KIND), (16, ENTITIES_KIND), (4, STRUCT_KIND)):
            return f"the members of script {PARTY} are of another kind"
        if wanted < 2:
            return ""
        manager, tier = _shape(MANAGER, producer.DS_SYNC_REMOTE), _shape(TIER, producer.DS_SYNC_REMOTE)
        kinds = [tuple(k) for k in (manager or {}).get("var_kinds") or []]
        if not manager or (manager.get("var_members"), manager.get("branch_bits"), len(kinds)) != (
                MANAGER_MEMBERS, MANAGER_BIT_COUNT, MANAGER_MEMBERS):
            return f"script {MANAGER} has another layout as Remote"
        if (kinds[M_WRAPPERS], kinds[M_GROUPS], kinds[M_PANEL_TYPE]) != ((80, MAP_KIND), (16, LIST_KIND), (8, STRUCT_KIND)):
            return f"the members of script {MANAGER} are of another kind"
        kinds = [tuple(k) for k in (tier or {}).get("var_kinds") or []]
        if not tier or (tier.get("var_members"), tier.get("branch_bits")) != (TIER_MEMBERS, TIER_BIT_COUNT) or \
                kinds != [(8, STRUCT_KIND)] * TIER_MEMBERS:
            return f"script {TIER} has another layout"
        panel = _shape(PANEL, producer.DS_SYNC_SIMULATED)
        kinds = [tuple(k) for k in (panel or {}).get("var_kinds") or []]
        if not panel or panel.get("var_members") != PANEL_MEMBERS or len(kinds) != PANEL_MEMBERS or (
                kinds[PANEL_STATE], kinds[PANEL_TITLE], kinds[PANEL_ENUM], kinds[PANEL_MANAGER]) != (
                (112, STRUCT_KIND), (40, STRUCT_KIND), (8, STRUCT_KIND), (4, STRUCT_KIND)):
            return f"script {PANEL} has another layout"
        if wanted < 3:
            return ""
        from . import challenge_list
        return challenge_list.kinds_fit(3 if wanted >= 4 else 2)         # the sets' things and their rows are its forms
    except Exception as ex:  # noqa: BLE001 - no dictionary, a broken file
        return f"{type(ex).__name__}: {ex}"


# ---- the window's choice -----------------------------------------------------------------------------------------
def selected(tier: int = 1) -> tuple:
    """(the set's name, summary) that `chosen` selects: ALTA_COMPANY_SELECT, else the set of the company's tier."""
    want = switches.text(SWITCH + "_SELECT").strip().lower()
    name = SET_NAMES[max(1, min(len(SET_NAMES), int(tier or 1))) - 1]
    if not want and _now is not None and _now.picked in SET_NAMES:
        return _now.picked, False                        # the tab that was clicked
    if want and want != "summary":
        hit = next((s for s in SET_NAMES if s.lower().endswith(want.replace(" ", "").replace("_", ""))), None)
        if hit is None and want not in _warned:
            _warned.add(want)
            log.warning("%s_SELECT: %r is not tier1 to tier4 or summary", SWITCH, want)
        name = hit or name
    return name, want == "summary"


def choice_record(tier: int = 1):
    """The window's record InterfaceState for the company window; None when ALTA_COMPANY_CHOICE is off. The same forms as
    challenge_list.interface_state (its map and its box are used)."""
    from . import challenge_list
    from .inventory import AnyValue, AssetRef, StructOf
    mode = choice()
    if not mode:
        return None
    values = {I_BY_SET: True}                            # the script's own start value (READ: v0 of 932)
    if mode >= 2:
        name, summary = selected(tier)
        record = {G_SET: AssetRef(challenge_list.SETS[name])}
        if summary:
            record[G_SUMMARY] = StructOf(*SUMMARY_TYPE, {SUM_SELECTED: True})
        values.update({I_GROUP: AssetRef(GROUP),
                       I_PER_GROUP: challenge_list.AssetMap({GROUP: AnyValue(StructOf(*PER_GROUP_TYPE, record))})})
    return StructOf(*STATE_TYPE, values)


# ---- one join ----------------------------------------------------------------------------------------------------
class Company:
    """One for each join: the party's thing, and the things of its challenge sets. For challenge_list.Wrapper it stands
    where challenge_list.Lists stands: it has .table, .rows_wanted, .stamp and .seen()."""

    def __init__(self, world, body: int = 3, changed=None, tiers=None, player: str = "") -> None:
        self.world, self.body, self.changed, self.tiers = world, body or 3, changed, tiers
        self._game = getattr(world, "things", None)      # sim.new_game makes a new one: then this join is over
        self.level = level()
        self.name = company_name(player)
        self.number: int | None = None                   # the party's entity
        self.wrappers: dict = {}                         # set name -> challenge_list.Wrapper
        self.table, self.rows_wanted, self.stamp = None, False, 0
        self.shown_frame: int | None = None              # the message the game first had the party in
        self.known = False                               # the game has had the party for a while: others may name it
        self.told = None                                 # what the party's script data last said
        self.why_not = ""
        self.picked = ""                                 # the set whose tab was clicked last (feed)
        if not self.level:
            return
        self.why_not = fits(self.level)
        if self.why_not:
            log.warning("[COMPANY] %s=%s is cut down to what fits: %s", SWITCH, LEVELS[self.level - 1], self.why_not)
            self.level = next((n for n in range(self.level - 1, 0, -1) if not fits(n)), 0)
            if not self.level:
                return
        self.asked = bool(switches.text(SWITCH + "_LATER").strip()) or not callable(getattr(world, "at", None))
        if not self.asked:
            log.info("[COMPANY] step %s: the party comes with the first J", LEVELS[self.level - 1])
            return
        self._tell_texts()
        wait = _number(SWITCH + "_LATER", 7.0)
        log.info("[COMPANY] step %s: the party comes %s", LEVELS[self.level - 1],
                 f"in {wait:g} s" if wait > 0 and callable(getattr(world, "at", None)) else "now")
        if wait > 0 and callable(getattr(world, "at", None)):
            world.at(getattr(world, "clock", 0.0) + wait, self.arm)
        else:
            self.arm()

    def ask(self) -> None:
        """Somebody needs the party now (J, the placing ghost): its texts at once, the thing itself 0.6 seconds later. Once in a join."""
        if self.asked or not self.level or not self.here():
            return
        self.asked = True
        self._tell_texts()
        self.world.at(getattr(self.world, "clock", 0.0) + 0.6, self.arm)

    def _tell_texts(self) -> None:
        texts = [self.name] + ([self.name + " Progress"] if title_mode() == "plain" else [])
        if title_mode() == "game":                       # a word the dictionary does not have is announced
            texts += [text for text, word in zip((TITLE_FILE, TITLE_KEY), self.title_words()) if word is None]
        room = sum(40 + 8 * len(t) for t in texts if number_for(t) is not None)
        if getattr(self.world, "room_bits", None) is not None:
            self.world.room_bits -= room                 # announced texts are in every message (hud_status.py, review)

    # -- what the rest asks --
    def here(self) -> bool:
        """Still the join this was made for, and the switch still says so."""
        return bool(level()) and getattr(self.world, "things", None) is self._game

    def tier(self) -> int:
        try:
            return max(1, min(4, int(getattr(self.tiers, "tier", 1) or 1)))
        except (TypeError, ValueError):
            return 1

    @staticmethod
    def title_words() -> tuple:
        """(table, key) of the game's own title text as numbers of the dictionary; None for one that is no word of it."""
        from . import sim
        if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
            sim.load_adic(sim.DEFAULT_ADIC_PATH)
        words = sim.ADIC_RECORDS
        return tuple(words.index(text) if text in words else None for text in (TITLE_FILE, TITLE_KEY))

    def heard(self, what=None, facts=None) -> None:
        """The listener of events.py: something was counted, perhaps (a challenge, a tier)."""
        self.stamp += 1

    def listen(self) -> None:
        """progression.py takes all listeners out at each join, after this was made: so it is put in again when missing."""
        try:
            from . import events
            if not any(f == self.heard for f, _ in events._listeners):
                events.listen(self.heard)
        except Exception:  # noqa: BLE001 - then the counts are looked at every two seconds only
            pass

    # -- the things --
    def arm(self) -> None:
        """Puts the party and its sets into the world. Never raises."""
        if self.number is not None or not self.level or not self.here():
            return
        try:
            self._arm()
        except Exception as ex:  # noqa: BLE001 - the player comes first
            log.warning("[COMPANY] the company's things are left out: %s: %s", type(ex).__name__, ex)

    def _room(self) -> bool:
        room = getattr(self.world, "room_bits", None)
        if room is not None and self.world.used_bits(wild=False) + RECORD_ROOM > room:
            return False
        if room is not None:
            self.world.room_bits -= RECORD_ROOM
        return True

    def _arm(self) -> None:
        from . import producer
        prod = getattr(self.world, "producer", None)
        if prod is None:
            raise ValueError("this world sends nothing")
        free = [n for n in ENTITY_IDS if n not in prod.entities]
        if not free or not self._room():
            raise ValueError("no number or no room is free for the party")
        self.appear = max(1, prod.frame_index + 1)
        producer.try_out([self.party_entity(free[0])])   # a fault shows here, not in a message
        self.told = None
        self.number = free[0]
        prod.add_entity(self.party_entity(self.number))
        if self.level >= 3:
            try:
                self._arm_sets(prod, free[1:])
            except Exception as ex:  # noqa: BLE001 - the party alone stays
                log.warning("[COMPANY] no challenge sets in the world: %s: %s", type(ex).__name__, ex)
        self.listen()
        log.info("[COMPANY] the party is entity %d (%s)%s", self.number,
                 ", ".join(n for n, on in (("party", True), ("manager", self.level >= 2),
                                           ("tier %d" % self.tier(), self.level >= 2 and self.tier_wanted())) if on),
                 "" if not self.wrappers else "; its sets are entities %s%s" % (
                     ", ".join(str(w.number) for w in self.wrappers.values()),
                     ", each with its challenges' rows" if self.rows_wanted else ", without rows"))

    def _arm_sets(self, prod, free: list) -> None:
        from . import challenge_list, producer
        self.table = challenge_list.table()
        self.rows_wanted = self.level >= 4 and challenge_list.copy_number() == challenge_list.COPY_NUMBER
        names = [n for n in SET_NAMES if self.table.sets.get(n) and n in challenge_list.SETS]
        for name in names[:int(_number(SWITCH + "_SETS", len(names)))]:
            if not free or not self._room():
                log.warning("[COMPANY] no number or no room is free for %s and the sets after it", name)
                break
            number = free.pop(0)
            producer.try_out([challenge_list.Wrapper(self, name, number, self.appear).entity()])
            made = challenge_list.Wrapper(self, name, number, self.appear)
            prod.add_entity(made.entity())
            self.wrappers[name] = made

    def tier_wanted(self) -> bool:
        return not _off(switches.text(SWITCH + "_TIER", "1").strip().lower())

    def values_wanted(self) -> bool:
        """ALTA_COMPANY_PARTY_VALUES=0: the party's script without its variables (to find the cause of a crash in step 1)."""
        return not _off(switches.text(SWITCH + "_PARTY_VALUES", "1").strip().lower())

    def party_instances(self) -> list:
        """[(instance number, script, state)] of the party, as producer.encode_ds_payload takes them."""
        from . import challenge_list, producer
        from .inventory import AssetRef, EntityRef, ListOf
        remote = producer.DS_SYNC_REMOTE
        values = {}
        if self.values_wanted():
            values = {P_MEMBERS: ListOf(EntityRef(self.body)), P_LEADER: EntityRef(self.body)}
            number = _told(self.name)
            if number is not None:
                values[P_DEFAULT_NAME] = producer.Text(number)
        out = [(1, PARTY, dict(_shape(PARTY, remote), branch_value=_hex(SWITCH + "_PARTY_BITS", 3, PARTY_BIT_COUNT),
                               var_values=values))]
        if self.level < 2:
            return out
        values = {M_GROUPS: ListOf(AssetRef(GROUP)), M_PANEL_TYPE: AssetRef(PARTY_PANEL)}
        there = self.there()
        if there:
            values[M_WRAPPERS] = challenge_list.AssetMap({
                k: challenge_list.Box(challenge_list.BOX_ENTITY, EntityRef(v)) for k, v in there.items()})
        out.append((2, MANAGER, dict(_shape(MANAGER, remote), var_values=values,
                                     branch_value=_hex(SWITCH + "_BITS", 0, MANAGER_BIT_COUNT, MANAGER_NEVER))))
        if self.tier_wanted():
            out.append((3, TIER, dict(_shape(TIER, remote), branch_value=_hex(SWITCH + "_TIER_BITS", 5, TIER_BIT_COUNT, TIER_NEVER),
                                      var_values={T_BASE: AssetRef(TIERS[1]), T_TIER: AssetRef(TIERS[self.tier()])})))
        if locks() and _bare(GIVES_PARTY, remote):
            out.append((4, GIVES_PARTY, dict(_shape(GIVES_PARTY, remote), branch_value=GIVES_BITS)))
        return out

    def _says(self) -> tuple:
        """What the party's script data depends on, as something to compare."""
        return (self.level, self.tier(), tuple(sorted(self.there().items())), _told(self.name), self.tier_wanted(),
                self.values_wanted(), locks())

    def party_entity(self, number: int):
        from . import producer
        asset = producer.ds_asset_id(PARTY_RECIPE)
        e = producer.Entity(entity_id=number, archetype="DR_Party", sync_mode=producer.DS_SYNC_REMOTE, appear_frame=self.appear)
        e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET
        e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = lambda frame: producer.encode_replication_desire_bucket(
            asset, frame_offset=max(0, frame - self.appear), guid=None)
        sent = producer.SentOnce()

        def ds_data(frame):
            self._seen_party(frame)
            says = self._says()
            if not sent.due(frame) and says == self.told:
                return None
            if self.told is not None and says != self.told:
                log.info("[COMPANY] the party changed (tier %d, %d sets named): the game is told", says[1], len(says[2]))
            sent.note(frame)
            self.told = says
            return producer.encode_ds_data(self.party_instances(), producer.DS_SYNC_REMOTE, 0)

        def lost(alone=False):
            sent.first = sent.last = None                # all of it again: every telling here is the whole data
        e.ds_data, e.ds_lost = ds_data, lost
        return e

    def _shown(self) -> set:
        return getattr(getattr(self.world, "producer", None), "_shown", ())

    def _seen_party(self, frame: int) -> None:
        """Called while a message is made. The window is pointed at the party only when the game has had it for
        NAME_AFTER messages: a message can be lost, and a name for a thing the game does not have is not tried."""
        self.listen()
        if self.known or self.number is None:
            return
        if self.number not in self._shown():
            self.shown_frame = None
        elif self.shown_frame is None:
            self.shown_frame = frame
        elif frame - self.shown_frame >= NAME_AFTER:
            self.known = True
            if self.level < 2:                           # step 1: nothing on the body points at the party
                log.info("[COMPANY] the game has the party (step party: the window is not pointed at it)")
                return
            log.info("[COMPANY] the game has the party: the window (J) may ask it now")
            if callable(self.changed):
                self.changed()                           # the body's scripts go out again, with the window's link

    def seen(self, wrapper, frame: int) -> None:
        """challenge_list.Wrapper calls this while a message is made (as challenge_list.Lists.seen): the manager's map
        names a set only when the game has had its thing for NAME_AFTER messages. The party then goes out again."""
        self.listen()
        if wrapper.named:
            return
        if wrapper.number not in self._shown():
            wrapper.shown_frame = None
        elif wrapper.shown_frame is None:
            wrapper.shown_frame = frame
        elif frame - wrapper.shown_frame >= NAME_AFTER:
            wrapper.named = True                         # _says() differs now: the party's ds_data tells the game

    def there(self) -> dict:
        """{set's number: entity} of the sets the manager's map may name now."""
        from . import challenge_list
        prod = getattr(self.world, "producer", None)
        entities, shown, out = getattr(prod, "entities", {}), self._shown(), {}
        for name, w in self.wrappers.items():
            e = entities.get(w.number)
            if w.named and e is not None and e.archetype == "DR_ChallengeSetWrapper" and not e.leaving and w.number in shown:
                out[challenge_list.SETS[name]] = w.number
        return out

    def party_there(self) -> int:
        """The party's entity when the window may be pointed at it, else 0."""
        prod = getattr(self.world, "producer", None)
        e = getattr(prod, "entities", {}).get(self.number)
        ok = self.known and self.level >= 2 and self.here() and e is not None and e.archetype == "DR_Party" \
            and not e.leaving and self.number in self._shown()
        return self.number if ok else 0


def joined(server=None, world=None, body: int | None = None, changed=None, tiers=None, player=None) -> Company | None:
    """HOOK: ds/server.py, once per join, where hud_status.joined(self) is called (the progression is made by then, so the
    tier is known). Never raises. None while the switch is off. In a test: world, body, changed, tiers, player."""
    global _now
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
        world = world if world is not None else getattr(server, "world", None)
        body = body if body is not None else getattr(server, "body_entity_id", None)
        changed = changed if changed is not None else getattr(getattr(server, "panels", None), "_changed", None)
        tiers = tiers if tiers is not None else getattr(server, "tiers", None)
        player = player if player is not None else getattr(getattr(server, "begun_play", None), "character_name", "")
        _now = Company(world, body or 3, changed, tiers, player or "")
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[COMPANY] %s is left out: %s: %s", SWITCH, type(ex).__name__, ex)
        _now = None
    return _now


def ask() -> bool:
    """For whoever needs the party in the game (the placing ghost). -> it is there or on its way; False while the switch is off."""
    if _now is None or not _now.level or not _now.here():
        return False
    _now.ask()
    return True


def key(panels, name: str) -> bool:
    """HOOK: window_registry.py, the chain `key`: the first J sends the party. Always False: the window opens as it would."""
    if name == "challenges_party":
        try:
            ask()
        except Exception as ex:  # noqa: BLE001 - the window opens without it
            log.warning("[COMPANY] the party was not sent: %s: %s", type(ex).__name__, ex)
    return False


FRAME_KEPT = "company_kept"                              # in the state: what the window's script said before J
FRAME_OURS = (PANEL_STATE, PANEL_TITLE, PANEL_MANAGER)


def dress(made: dict, new: dict) -> dict:
    """The window's script (932) with J's own values. Its state is kept from one message to the next, and L uses the same copy of the
    script: so what stood there (L's manager, record, title) goes into the state's FRAME_KEPT and comes back with `undress`."""
    values = made.get("var_values") or {}
    kept = made.get(FRAME_KEPT)
    if kept is None:
        kept = {member: values[member] for member in FRAME_OURS if member in values}
    return dict(made, var_values={**{k: v for k, v in values.items() if k not in FRAME_OURS}, **new}, **{FRAME_KEPT: kept})


def undress(made: dict) -> dict:
    """After J: as it was before. `made` itself when J did not say anything."""
    if FRAME_KEPT not in made:
        return made
    values = {k: v for k, v in (made.get("var_values") or {}).items() if k not in FRAME_OURS}
    return dict({k: v for k, v in made.items() if k != FRAME_KEPT}, var_values={**values, **made[FRAME_KEPT]})


def live_state(netid: int, made: dict | None, state: dict, entity: int = 0) -> dict | None:
    """`made` is what the others gave for this script (None: they have no part in it). -> `made` itself while the switch
    is off, for every other script, and for the window's script while it is the personal window (challenge_list's).
    HOOK: panels.HudPanels.live_state, after challenge_list.live_state. Never raises."""
    if level() < 2 or made is None:
        return made
    try:
        if (netid, made.get("var_members")) != (PANEL, PANEL_MEMBERS) or fits(2):
            return made
        values = made.get("var_values") or {}
        if getattr(values.get(PANEL_ENUM), "netid", None) != PARTY_WINDOW:
            return undress(made)
        party = _now.party_there() if _now is not None else 0
        if not party:
            return made                                  # no party the game knows: the window stays as it was
        from .inventory import EntityRef
        # Until 25 December 2026 this left alone what was there: and L's manager and record are there from the join on, so in the whole
        # server J never asked the party.
        more = {PANEL_MANAGER: EntityRef(party)}
        for member, value in ((PANEL_STATE, choice_record(_now.tier())), (PANEL_TITLE, _title(_now))):
            if value is not None:
                more[member] = value
        return dress(made, more)
    except Exception as ex:  # noqa: BLE001
        log.error("[COMPANY] the window could not be pointed at the party: %s: %s", type(ex).__name__, ex)
        return made


def _bare(netid: int, mode: int) -> bool:
    """The recorded layout has no variables and the two bits that GIVES_BITS sets."""
    shape = _shape(netid, mode)
    return bool(shape) and (shape.get("var_members"), shape.get("branch_bits")) == (0, 2)


def with_parts(instances: list, entity: int) -> list:
    """The body's script instances with ALTA_COMPANY_LOCKS=body in them; the same list in every other case. HOOK: ds/server.py,
    wire_instances, after party_frame.with_parts, whose party script it adds the party to. Never raises."""
    if locks() < 2 or _now is None:
        return instances
    try:
        from . import producer
        from .inventory import EntityRef
        from .party_frame import differs
        party, sim = _now.party_there(), producer.DS_SYNC_SIMULATED
        at = next((i for i, row in enumerate(instances) if row[1] == MEMBER_SCRIPT), None)
        if not party or at is None or not _bare(GIVES_BODY, sim) or any(row[0] == ON_BODY for row in instances) or \
                differs({MEMBER_SCRIPT: (18, 41, {MEMBER_PARTY: (4, STRUCT_KIND)})}):
            return instances
        number, script, state = instances[at]
        out = list(instances)
        out[at] = (number, script, dict(state, branch_value=state.get("branch_value", 0) | MEMBER_GIVES,
                                        var_values={**(state.get("var_values") or {}), MEMBER_PARTY: EntityRef(party)}))
        from . import learn_window
        if not (learn_window.on() and learn_window._now is not None):    # it gives the progression out already (1858): never two of them
            out.append((ON_BODY, GIVES_BODY, dict(_shape(GIVES_BODY, sim), branch_value=GIVES_BITS)))
        return sorted(out, key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001
        log.error("[COMPANY] the body could not be told its party: %s: %s", type(ex).__name__, ex)
        return instances


# ---- the click on a tier's tab -----------------------------------------------------------------------------------
def picked_set(unread) -> str:
    """The set that is chosen, out of the unread bits of the window's record; "" when none of the company's is in them."""
    from . import challenge_list
    found = {}
    for name in SET_NAMES:
        number = challenge_list._asset64(challenge_list.SETS[name])
        at = str(unread or "").find("".join(str(number >> i & 1) for i in range(64))) if number > 0 else -1
        if at >= 0:
            found[at] = name
    return found[min(found)] if found else ""


def feed(shot: dict, body: int = 3) -> bool:
    """HOOK: ds/server.py, _on_one_shots, after challenge_list.feed. The company window told what it shows. -> True when the body's
    scripts have to go out again, with that set. Never raises."""
    if choice() < 2 or _now is None or not _now.here():
        return False
    try:
        from . import challenge_list
        for value in challenge_list._states(shot):
            if (value.get("SelectedGroup") or 0) != challenge_list._asset64(GROUP):
                continue
            number = challenge_list.chosen_set(value)        # the map, read; else out of the bits that were not read
            name = next((n for n in SET_NAMES if number and challenge_list._asset64(challenge_list.SETS.get(n, -1)) == number), "")
            name = name or picked_set(shot.get("Unread"))
            log.info("[COMPANY] the window tells its choice: %s", name or "no set that could be read")
            if name and name != selected(_now.tier())[0]:
                _now.picked = name
                if callable(_now.changed):
                    _now.changed()
                return True
    except Exception as ex:  # noqa: BLE001 - a message of the game must not end the server's reading
        log.warning("[COMPANY] the window's choice could not be read: %s: %s", type(ex).__name__, ex)
    return False


def _title(company: Company):
    mode = title_mode()
    if mode == "game":
        from .challenge_window import GameText
        words = [_told(text) if word is None else word
                 for text, word in zip((TITLE_FILE, TITLE_KEY), company.title_words())]
        return GameText(*words) if None not in words else None
    if mode == "plain":
        from .mail_window import PlainText
        number = _told(company.name + " Progress")
        return PlainText(number) if number is not None else None
    return None


def state() -> dict:
    """For saving: nothing is counted here (the counts are challenges.py's, the tier is tiers.py's)."""
    return {}


def restore(saved) -> None:
    """Nothing to take back."""
