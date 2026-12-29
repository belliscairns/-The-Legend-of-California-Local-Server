"""What is inside the windows that open empty: character, social, ranch, the two challenge windows (23 December 2026).

  ALTA_MENUS=1            what is ready: `character`
  ALTA_MENUS=character    the player's name as the title of the character window
  ALTA_MENUS=stats        TRY IT ALONE: the list of attributes in the character window (the game's own line: Max Health)
  ALTA_MENUS=character,stats
New on the evening of 23 December, each a value of its own and none of them part of ALTA_MENUS=1 (ds/world/menu_fill.py
has the reading for the last four; the order to try them in is in
project-status/swarm-findings/on-screen-2026-12-23/other-menus.md):
  ALTA_MENUS=namebit      `character`, and bit 11 of the body's script: the state that hands the name to other scripts
  ALTA_MENUS=statlist     `stats`, and the stat the server has a number for (Damage Reduction) in the stat manager's lists
  ALTA_MENUS=statout      `statlist`, and bit 8 of the stat manager ("Implement Out")
  ALTA_MENUS=ranchtext    the ranch window's script gets its texts and flags for "no ranch, no tent" (shows nothing alone)
  ALTA_MENUS=ranchui      `ranchtext`, and the part that draws the inside of the ranch window. THE RISKIEST: alone, last
`ranch`, `social`, `horse` and the others in WHY_NOT still do nothing but say why in the log.
Off without ALTA_MENUS: then this module changes nothing and the server sends the same data as before. The switch is read
each time the body's data is put together; the name is given its number at the join (announce), so switching `character`
on later shows from the next join on. NOTHING here was in a game yet.

Where each number comes from (READ = the reader's print of the game's own scripts, emulator_out/swarm4/game-side/reader/out;
MEASURED = alta-local-server/data/script_state.json, the layouts recorded from the game):

character, the title. READ DR_CharacterPanel.txt, state 3: the window's widget takes `name: Self().IPlayer.Data.PlayerName`.
  READ DR_PlayerBody.txt, state 14 (under 9 and 13): the body's own script (976) gives IPlayer.Data.PlayerName out of its
  variable PlayerName, v5, member 5 when sent as Simulated. MEASURED: 976 has 21 members there and member 5 is 16 bytes of
  kind 14d447aa8, the same kind as Character_State of script 9, which the server already writes as a text (downed.py; SEEN
  in run 184311 with a text the server announced itself). The conditions above state 14 (bits 7 and 10) are on in the
  server's start value for 976 already (READ ds/server.py, BODY_SCRIPT_DEFAULTS). UNKNOWN (reviewer, 23 December): state 14
  is an "Implement Out" with a bit of its own, bit 11, and that bit is NOT in the start value 4481 (bits 0, 7, 10, 14). The
  project's rule (swarm-findings/game-side-2026-12-22/README.md) says no other script sees the thing without that bit;
  against it, I3PVisuals (state 94, bit 154, also not set) was SEEN read by the window. So the title may stay empty until
  bit 11 is sent as well; this module does not set it (state 15 below it is not understood). The name is no
  word of the game's dictionary, so it is announced (producer.ANNOUNCED, project-status/05-entity-sync/ANNOUNCING_NUMBERS.md).
  The same name also goes to what else reads IPlayer.Data.PlayerName: READ state 65 of 976, the name in the "interact" hint.

character, the attributes. READ DR_CharacterPanel.txt, part RootScript_Proxy0: one row for each value of
  `Self().IStatManager_Client.Stats` whose stat has Display.ShowOnPlayerStatPanel. READ DR_StatManager.txt: that list is
  made inside the game by a part of DR_StatManager (7) that only the game runs. READ DR_PlayerBody.txt, state 61: the body
  makes DR_StatManager for itself, so the script belongs on the body; the server has not sent it so far, so there is nobody
  to ask and the list is empty. READ DR_PlayerBody.txt, part RootScript_Proxy1 (made by state 27, "Client Only"): the game
  itself hands the stat manager one stat, STUI_AltaStat_Health_MaxHealth_DisplayOnly = Self().IHealth.Data.HealthMax, and
  READ all_STUI.txt: that stat has ShowOnPlayerStatPanel. The health script (34) is on the body already. So `stats` only
  puts script 7 on the body, with no variable of its own (MEASURED: 8 members and 10 branch bits as Simulated, recorded;
  READ: it has no condition, so no branch bit is the server's to set). INFERRED, NOT TRIED: that state 27 of the body runs
  in the game as we start it (its parents 22 and 26 are not conditions); if it does not, the list stays empty as now.
  One more script on the body is a change for every script that asks `IStatManager.Stats[...]` (READ: 189 places): they
  now find an empty list where they found nobody. So `stats` is not part of ALTA_MENUS=1 and wants a run of its own.

What is NOT made, and why (details: project-status/swarm-findings/fix-the-eight-2026-12-23/empty-menus.md): see WHY_NOT."""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.menus")

BODY, BODY_MEMBERS, PLAYER_NAME = 976, 21, 5             # DR_PlayerBody as Simulated; its variable PlayerName
TEXT_KIND = "14d447aa8"                                  # as recorded for that member (data/script_state.json)
STAT_MANAGER, STAT_MEMBERS = 7, 8                        # DR_StatManager as Simulated
# Numbers this module announces. Free choices above the dictionary's 12,281 (12300 and 12302 are downed.py's): a number
# keeps its first meaning for as long as the game runs, so each name gets a number of its own.
NAME_FIRST, NAME_COUNT = 12400, 32
NAME_LETTERS = 40                                        # as the chat's sender name is cut (ds/server.py)

READY = ("character",)                                   # what ALTA_MENUS=1 means
KNOWN = ("character", "stats", "namebit", "statlist", "statout", "ranchtext", "ranchui")
HOLDS = {"namebit": ("character",), "statlist": ("stats",), "statout": ("statlist", "stats"), "ranchui": ("ranchtext",)}
NAME_OUT = 1 << 11                                       # state 14 of 976, "Implement Out" of ITF_IPlayer (namebit)
WHY_NOT = {
    "equipment": "what he wears has a switch of its own: ALTA_PAPER_DOLL=1 (paper_doll.py)",
    "social": "the tabs and the friends list are drawn by DR_SocialPanel_Players, _Lists and _NameChange: none of the three "
              "has a number in the dictionary or a recorded layout, and the first holds a \"Friends State\" of the game itself",
    "ranch": "everything inside is drawn by the procedure GetRanchPanelUI (part 6134 of script 1105); how a server tells the "
             "game that a procedure runs is not known (the same as the horse window). A guess is built: ALTA_MENUS=ranchui",
    "horse": "the frame is the HUD's procedure CreatePanel (part 342) and the inside the horse's own procedure GetWidget "
             "(a part of script 118 on the horse): two procedure parts, one of them on another thing, and the body has no "
             "DR_HorseOwner (903) that names an active horse. Wait for what ALTA_MENUS=ranchui shows about procedures",
    "customization": "it opens from an item (procedure ShowCustomizationUI), there is nothing to customize",
    "feedback": "its inside is a client-only part that the game runs alone once the frame is there, and the frame is the "
                "HUD's procedure CreatePanel (part 342), as for the horse window",
    "challenges_personal": "the title is a variable of the kind Text (40 bytes): how it is written is not known; the list "
                           "needs DR_Component_ChallengeManager (1046) and a procedure",
    "challenges_party": "the title is a function of the body's script that asks for the party's name, and there is no party; "
                        "the list needs a party thing with DR_Component_ChallengeManager and a procedure",
}
_names: dict[str, int] = {}                              # name -> its announced number
_warned: set = set()


def chosen(text: str | None = None) -> set:
    """What ALTA_MENUS switches on, as a set of names out of KNOWN. Empty = off."""
    if text is None:
        text = switches.text("ALTA_MENUS")
    names = {n.strip().lower() for n in text.split(",") if n.strip()} - {"0", "off", "no", "false"}
    if names & {"1", "on", "yes", "true"}:
        names = names - {"1", "on", "yes", "true"} | set(READY)
    for name in [n for n in names if n in HOLDS]:        # a later step holds the earlier ones
        names |= set(HOLDS[name])
    for name in sorted(names - set(KNOWN) - _warned):
        _warned.add(name)
        log.warning("ALTA_MENUS: %s", f"{name} cannot be filled yet: {WHY_NOT[name]}" if name in WHY_NOT
                    else f"nothing is called {name!r}; there are: {', '.join(KNOWN)}")
    return names & set(KNOWN)


def plain_name(name) -> str:
    """The name as it can be announced: plain letters only (producer.write_announced sends a byte for each)."""
    text = "".join(c for c in str(name or "") if " " <= c <= "~").strip()
    return text[:NAME_LETTERS].strip()


def name_number(name: str) -> int | None:
    """The number the game is told this name by, announced from now on. None: no name, or no number left."""
    from . import producer
    text = plain_name(name)
    if not text:
        return None
    if text not in _names:
        if len(_names) >= NAME_COUNT:
            log.error("[MENU] no number left for one more name: the character window keeps its title")
            return None
        _names[text] = NAME_FIRST + len(_names)
    number = _names[text]
    if producer.ANNOUNCED.setdefault(number, text) != text:
        log.error("[MENU] the number %d is taken by something else: the name is not sent", number)
        return None
    return number


def body_scripts(extra: str) -> str:
    """The body's extra scripts plus the one the list of attributes comes from. At the end, so that the instance numbers
    of the others stay the same. Unchanged without `stats`."""
    if "stats" not in chosen():                          # `statlist` and `statout` hold `stats`
        return extra
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    return extra if str(STAT_MANAGER) in have or not extra.strip() else f"{extra},{STAT_MANAGER}"


def _kind(state: dict, member: int) -> str:
    kinds = state.get("var_kinds") or []
    return kinds[member][1] if 0 <= member < len(kinds) else ""


def announce(name) -> str:
    """At the join, BEFORE the body's scripts are put together: gives the name its number and has it announced from the
    next message on. -> the name as it will be shown ("" = none, or the switch is off). live_state sends only a name that
    was announced here: a number the game was never told about crashes it, so nothing is announced on the way."""
    try:
        from . import menu_fill
        menu_fill.announce()                             # the texts of the ranch window; nothing without `ranchtext`
    except Exception as ex:  # noqa: BLE001 - the join comes first; without it the ranch steps send nothing
        log.error("[MENU] the ranch window's texts are not announced: %s: %s", type(ex).__name__, ex)
    try:
        from . import challenge_window
        challenge_window.announce()                      # the title of the challenge window; nothing without `title`
    except Exception as ex:  # noqa: BLE001 - the same: without it the window has no title
        log.error("[MENU] the challenge window's title is not announced: %s: %s", type(ex).__name__, ex)
    if "character" not in chosen():
        return ""
    name = switches.text("ALTA_MENUS_NAME") or name     # for test runs: the real name is in no picture
    return plain_name(name) if name_number(name) is not None else ""


def live_state(netid: int, state: dict, name: str = "") -> dict | None:
    """The state of one of the body's scripts with what the windows show in it; None when this module adds nothing to it
    (always, without ALTA_MENUS, and for a name that `announce` was not asked for). What the state holds already stays."""
    names = chosen()
    if netid == STAT_MANAGER and "statlist" in names:
        try:
            from . import menu_fill
            return menu_fill.stat_state(state)
        except Exception as ex:  # noqa: BLE001 - asked at every send: the list is left out, the game goes on
            if "!statlist" not in _warned:
                _warned.add("!statlist")
                log.error("[MENU] the list of attributes is left out: %s: %s", type(ex).__name__, ex)
            return None
    if "character" not in names:
        return None
    if (netid, state.get("var_members")) != (BODY, BODY_MEMBERS) or _kind(state, PLAYER_NAME) != TEXT_KIND:
        return None
    from . import producer
    text = plain_name(name)
    number = _names.get(text)
    if not text or number is None or producer.ANNOUNCED.get(number) != text:
        return None
    named = dict(state, var_values={**(state.get("var_values") or {}), PLAYER_NAME: producer.Text(number)})
    if "namebit" in names and state.get("branch_bits", 0) > 11:
        named["branch_value"] = state.get("branch_value", 0) | NAME_OUT
    return named
