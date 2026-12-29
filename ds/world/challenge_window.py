"""The game's own two challenge windows (key L: personal, key J: party / company), as far as the files allow (23 December 2026).

  ALTA_CHALLENGE_WINDOW=1        `chat` and `title`
  ALTA_CHALLENGE_WINDOW=chat     when one of the two windows opens, the chat box says what the server counted for it
  ALTA_CHALLENGE_WINDOW=title    TRY IT ALONE FIRST: the personal window gets the game's own title, "Personal Progress"
Off without the switch: nothing is announced, no state is touched, nothing is said; the server sends the same bytes as before.
The switch is read each time it is used. NOTHING here was in a game yet, but the form of the title was: tip_widget.py and
red_message.py send the same 40 bytes. Until 25 December 2026 nobody called announce(), so `title` did nothing; menus.announce does.

The whole map (which entity, which script, which variable, which record, and what is missing for the lists) is in
project-status/swarm-findings/progression-2026-12-23/challenge-windows.md. Here only what is built.

title. Where each number comes from (READ = the game's own data or code as it lies on this disk):
  READ reader/out/DR_Player_ChallengesPanel.txt: script 932, state 5 (the window's frame) shows
    `Title_Lambda ? Title_Lambda() : Title`; Title is variable v1, member 1 when sent as Simulated, of the kind Text.
  READ reader/out/DR_PlayerBody.txt, state 120: the body starts the personal window with
    PanelTitle: Text("GameUI","DR_Player_ChallengesPanel.PlayerProgress").
  READ emulator_out/swarm4/downed/hud/GameUI.utf8.csv, line 257: that key of the game's text table GameUI is "Personal Progress".
  MEASURED data/script_state.json: 932 has 9 members as Simulated; member 1 is 40 bytes of the general struct kind 14d394fa0.
  READ emulator_out/ghidra/out/step6/types_live.txt, lines 3096 to 3099 (the game's own type list, read on 21 December):
    Alta::FDSText (9fa422b2), 3 members: FileId (16 bytes, kind 14d447aa8 = a String), StringKey (the same),
    IsFormattedString (1 byte, true/false). 16 + 16 + 1, padded to 40: the 40 bytes of member 1.
  READ emulator_out/ghidra/out/step5/visitor/149e94cc0.c with step6/i1items/149e8e490.c, 149e8e4e0.c, 149e8e530.c: the reader
    of a struct value has a form of its own for four types only (a weak object pointer 289f540d, FDSAsset e792650e,
    FGuid 2b0cc7f3, FDSActorReference 6fb8c8fb). Every other struct is read member by member, one "changed?" question
    each, no tag for the struct. FDSText is none of the four. Precedents the server sends this way: NodeHandle
    (producer.py, SEEN), EntityRef (inventory.py, SEEN), FunctionRef (purse.py, not seen yet).
  READ step5/visitor/149e949e0.c: a String member is 'Str ', one bit, the text's number. The server writes that already
    (producer.Text; SEEN in run 184311 with a text the server announced itself, downed.py).
  So: the two texts are announced (producer.ANNOUNCED) and member 1 is written as {FileId, StringKey}; IsFormattedString
  stays false, as the game's own data assets have it (READ all_STUI.txt: it is left out or false there).
  INFERRED, not READ: that Text("GameUI", key) puts "GameUI" into FileId and the key into StringKey (the order of the two
  members, and the data assets print {FileId="Content", StringKey=...} for texts of the table Content).
  The party window gets no title: its real one is a function that asks a party for its name, and there is no party.

chat. The lists of the two windows cannot be filled yet (see the note), so the server's own count is said in the chat box at
  the moment the window opens. The numbers come from ds/world/challenges.py (another worker's): whatever has .listing().
  Nothing is counted here, so state() is empty.
"""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.challenge_window")

PANEL, PANEL_MEMBERS = 932, 9                            # DR_Player_ChallengesPanel, its variables as Simulated
TITLE, PANEL_ENUM = 1, 6                                 # members: Title (FDSText), PanelEnum (which window am I)
TITLE_BYTES, STRUCT_KIND = 40, "14d394fa0"
PERSONAL, PARTY = 1716, 1719                             # STUI_EHudPanel_Challengees_Personal / _Party (windows.py)
TEXT_FILE, TEXT_KEY = "GameUI", "DR_Player_ChallengesPanel.PlayerProgress"
FILE_NUMBER, KEY_NUMBER = 12440, 12441                   # announced; project-status/05-entity-sync/ANNOUNCING_NUMBERS.md
WINDOW_SETS = {"challenges_personal": "personal", "challenges_party": "company"}       # window -> the set in events.py
LINES = 8                                                # at most this many challenges in one telling
KNOWN = ("chat", "title")
_warned: set = set()
_source = None                                           # whatever has .listing(); see use()


def chosen(text: str | None = None) -> set:
    """What ALTA_CHALLENGE_WINDOW switches on, out of KNOWN. Empty = off."""
    if text is None:
        text = switches.text("ALTA_CHALLENGE_WINDOW")
    names = {n.strip().lower() for n in text.split(",") if n.strip()} - {"0", "off", "no", "false"}
    if names & {"1", "on", "yes", "true", "all"}:
        names = names - {"1", "on", "yes", "true", "all"} | set(KNOWN)
    for name in sorted(names - set(KNOWN) - _warned):
        _warned.add(name)
        log.warning("ALTA_CHALLENGE_WINDOW: nothing is called %r; there are: %s. The lists of the two windows cannot be "
                    "filled yet: project-status/swarm-findings/progression-2026-12-23/challenge-windows.md", name,
                    ", ".join(KNOWN))
    return names & set(KNOWN)


class GameText:
    """A text of the game's own text tables as a variable (Alta::FDSText): the table and the key, each by its number in the
    dictionary or its announced number. Member by member, like every plain struct: FileId, StringKey, IsFormattedString."""

    def __init__(self, file_number: int, key_number: int, formatted: bool = False) -> None:
        self.file_number, self.key_number, self.formatted = file_number, key_number, bool(formatted)

    def write_delta(self, p) -> int:
        """After the "variable changed" yes; returns how many "no" answers are still unwritten."""
        from .inventory import Asker
        from .producer import Text
        q = Asker(p)
        q.value(Text(self.file_number))
        q.value(Text(self.key_number))
        q.value(self.formatted)
        return q.noes


def announce() -> bool:
    """At the join, BEFORE the body's scripts are put together: has the two texts of the title announced from the next
    message on. -> True when the title can be sent. A number the game was never told about crashes it, so live_state sends
    the title only after this, and never when one of the two numbers means something else already."""
    if "title" not in chosen():
        return False
    from . import producer
    wanted = {FILE_NUMBER: TEXT_FILE, KEY_NUMBER: TEXT_KEY}
    if any(producer.ANNOUNCED.get(number, text) != text for number, text in wanted.items()):
        log.error("[CHALLENGE WINDOW] the numbers %d and %d are taken by something else: no title", FILE_NUMBER, KEY_NUMBER)
        return False
    producer.ANNOUNCED.update(wanted)
    return True


def _announced() -> bool:
    from . import producer
    return producer.ANNOUNCED.get(FILE_NUMBER) == TEXT_FILE and producer.ANNOUNCED.get(KEY_NUMBER) == TEXT_KEY


def live_state(netid: int, state: dict | None) -> dict | None:
    """The state of the challenge window's script as windows.live_state made it, with the personal title added; None when
    this module adds nothing (always without the switch, for another script, for the party window, without announce)."""
    if not state or "title" not in chosen():
        return None
    if (netid, state.get("var_members")) != (PANEL, PANEL_MEMBERS):
        return None
    kinds = state.get("var_kinds") or []
    if len(kinds) != PANEL_MEMBERS or tuple(kinds[TITLE]) != (TITLE_BYTES, STRUCT_KIND):
        return None                                      # not the recorded form: nothing is guessed
    values = state.get("var_values") or {}
    if getattr(values.get(PANEL_ENUM), "netid", None) != PERSONAL or TITLE in values or not _announced():
        return None
    return dict(state, var_values={**values, TITLE: GameText(FILE_NUMBER, KEY_NUMBER)})


# ---- chat: what the server counted, said when the window opens -------------------------------------------------
def use(source) -> None:
    """Whatever has .listing() (ds/world/challenges.py). None: look for it when it is needed."""
    global _source
    _source = source


def _listing() -> list:
    source = _source
    if source is None:
        try:
            from . import challenges                     # not at module load: it may not be there
            source = getattr(challenges, "current", None) or challenges
        except Exception:  # noqa: BLE001 - no such module yet, or it does not load: then there is nothing to say
            return []
    try:
        listing = getattr(source, "listing", None)
        found = listing() if callable(listing) else ()
        if isinstance(found, str):                       # a ready text, as jobs.py's and crafting.py's listing() give it
            return [_Ready(line) for line in found.splitlines() if line.strip()]
        if isinstance(found, dict):                      # name -> entry: the entries, the key as the name if it has none
            return [dict(entry, name=entry.get("name", name)) if isinstance(entry, dict) else entry
                    for name, entry in found.items()]
        return list(found or ())
    except Exception:  # noqa: BLE001 - a fault in the telling must not stop a key press
        log.exception("[CHALLENGE WINDOW] the listing failed")
        return []


class _Ready(str):
    """A line of a listing that came as one ready text: said as it is, nothing counted from it."""


def _number(value) -> str:
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return str(value)


def _first(entry: dict, *keys):
    for key in keys:
        if entry.get(key) is not None:
            return entry[key]
    return None


def _line(entry) -> tuple:
    """(done, text) of one challenge of the listing: a plain text, or a dict with name, done / state, have / need or
    objectives [{text, have, need}]. What is not there is left out, never made up."""
    if not isinstance(entry, dict):
        return False, str(entry)
    done = bool(entry.get("done")) or entry.get("state") == "done"
    text = str(_first(entry, "name", "title") or "?")
    parts = []
    for objective in entry.get("objectives") or ():
        if not isinstance(objective, dict):
            parts.append(str(objective))
            continue
        have, need = _first(objective, "have", "count", "progress"), _first(objective, "need", "total", "goal")
        label = str(_first(objective, "text", "name") or "").strip()
        if have is not None and need is not None:
            parts.append(f"{label} {_number(have)}/{_number(need)}".strip())
        elif label:
            parts.append(label)
    if not parts:
        have, need = _first(entry, "have", "count", "progress"), _first(entry, "need", "total", "goal")
        if have is not None and need is not None:
            parts.append(f"{_number(have)}/{_number(need)}")
    if done:
        return True, f"{text}: done"
    return False, f"{text}: {', '.join(parts)}" if parts else text


def digest(listing, wanted: str) -> list:
    """The lines for the chat box: the challenges of one set ("personal" or "company"), those still open first."""
    mine = [e for e in listing if not isinstance(e, dict) or e.get("set", wanted) == wanted]
    if not mine:
        return []
    lines = [_line(e) for e in mine]
    done = sum(1 for d, _ in lines if d)
    tiers = sorted({e.get("tier") for e in mine if isinstance(e, dict) and isinstance(e.get("tier"), int)})
    head = f"{'Company' if wanted == 'company' else 'Personal'} challenges: {done} of {len(lines)} done"
    if wanted == "company" and tiers:
        head += f" (tier {tiers[0]}" + (f" to {tiers[-1]})" if len(tiers) > 1 else ")")
    shown = [text for d, text in lines if not d][:LINES]
    more = len(lines) - done - len(shown)
    return [head + "."] + shown + ([f"... and {more} more."] if more > 0 else [])


def opened(name: str | None, lines) -> list:
    """Called when a window opens (`name` as in windows.WINDOWS) with the chat box's list of lines. -> what was said."""
    from . import challenge_summary
    challenge_summary.adopt(name)                        # ALTA_CHALLENGE_SUMMARY=keep: the tab that was looked at last
    wanted = WINDOW_SETS.get(name or "")
    if not wanted or lines is None or "chat" not in chosen():
        return []
    import textwrap
    from .chat import LONGEST
    listing = _listing()
    if listing and all(isinstance(entry, _Ready) for entry in listing):
        told = [str(entry) for entry in listing[:LINES + 1]]         # a ready text has no sets: said as it is
    else:
        told = digest(listing, wanted)
    said = [piece for line in told for piece in textwrap.wrap(line, LONGEST)]
    if said and said[0] in lines:                        # the same telling still waits in the chat box: not queued twice
        return []
    lines.extend(said)
    if said:
        log.info("[CHALLENGE WINDOW] %s", " | ".join(said))
    return said


def state() -> dict:
    """For saving: nothing is counted here (the counts are in challenges.py)."""
    return {}


def restore(saved) -> None:
    """Nothing to take back."""
