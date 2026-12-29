"""The look the player chose is kept by the server, for a join that brings none (25 December 2026, swarm 13 worker 15).

  ALTA_KEEP_LOOK=1     off by default. Needs the saved game. A join whose ServerBegunPlay has a look: that one counts, and it is saved
                       ("look" in the character's register: names of the game's own files, nothing else). A join without one: the saved
                       look is sent instead of the default head. Without the switch: the default head, as before

READ: the game sends name and look in ServerBegunPlay. A NAME came in only 5 of 341 joins (swarm 9 note 15). The name is not
saved: the saved game holds no name on purpose (persistence.py). The form is the one that is sent anyway (looks.py), with files
the player's own game named.

WHICH JOIN BRINGS A LOOK (28 December 2026, swarm 18). READ, DR_MainMenu: the join gets ClientSessionData {LookSettings, DesiredName}
(state 21, Populate Session Struct State). Character Create sets both (actions 137 and 148). "Enter World", the way in of a character
that is confirmed, EMPTIES the look first (RootScript_Proxy5 action 20: LookSettings = PlayerLookSettings{}) and never sets the name.
So only the join right after Character Create brings a look; every later one brings none (INFERRED from that: the game's own
server keeps the character's look itself). MEASURED: the owner's joins of 26, 27 and 28 December had 596 letters of session text
and no name, exactly as a direct start has; on 26 December the look sent was the saved one (6 parts), and the saved game that was
begun anew on 27 December had none, so the body was the default man from then on. A new saved game could never get the look back.

WHERE THE LOOK OF A JOIN COMES FROM, with the switch, the first that has a head:
  1. the join itself;
  2. the look file: beside the saved game, FILE + the saved game's name (data/kept_look.saved_game.json). It is written whenever
     a look is known, it is not a part of the saved game, and nothing here ever empties it: a new saved game and /startover
     leave it alone. OURS: the game's server keeps the character in a store of its own, how was not read;
  3. "look" in the saved game (a file from before 28 December, or one brought back from a backup);
  4. the game's own record of the character for the server it joined last (join_db.look: the menu's list of characters, a
     file of the game on this PC that the server reads anyway, join_db.confirm). Only for the owner's game, and only with a
     saved game: a second player's game may be another PC's, and a run without a saved game (the hidden test runs) is never
     the owner's character. OURS: the game's server has no need of it.
The files are read once for a ServerBegunPlay, not at every question."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .. import switches
from . import looks

log = logging.getLogger("ds.save")
PART = "look"
FILE = "kept_look."                                      # + the name of the saved game: the look file beside it
FORM = 1                                                 # of the look file (OURS)
# Where a look was found, for the log; {} is the look file's name
SAID = {"join": "the join brought it, kept in {}",
        "file": "the join brought none: the kept one, {}",
        "save": "the join brought none: the one in the saved game, kept in {} from now on",
        "game": "the join brought none and none was kept: the one of the game's own record of the character, kept in {} from now on"}


def on() -> bool:
    return switches.on("ALTA_KEEP_LOOK")


def _good(saved) -> dict:
    if not isinstance(saved, dict):
        return {}
    return {k: v for k, v in saved.items() if isinstance(k, str) and isinstance(v, str) and v.startswith("/Game/")}


# --- the look file ---------------------------------------------------------------------------------------------------------
def beside(save) -> Path:
    """The look file of the saved game `save`."""
    save = Path(save)
    return save.with_name(FILE + save.name)


def file_of(server) -> Path | None:
    """The look file of this server's saved game; None without a saved game."""
    path = getattr(getattr(server, "keeper", None), "path", None)
    return beside(path) if path else None


def read(path) -> dict:
    """The look in a look file; {} when there is none or it cannot be read (said once, the file is left as it is)."""
    try:
        return _good(json.loads(Path(path).read_text(encoding="utf-8")).get(PART))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, AttributeError) as ex:
        log.warning("[SAVE] the kept look in %s cannot be read (%s: %s)", os.path.basename(path), type(ex).__name__, ex)
        return {}


def write(path, look: dict) -> bool:
    """The look into a look file: names of the game's own files and nothing else. Whole or not at all. -> it is written."""
    from . import persistence
    path, look = Path(path), _good(look)
    if not look.get("Head"):
        return False
    part = path.with_name(path.name + ".part")
    try:
        os.makedirs(path.parent, exist_ok=True)          # as persistence.write: the first save may not have made the folder yet
        part.write_text(json.dumps({"kept-look": FORM, PART: look}, indent=1, sort_keys=True), encoding="utf-8")
        persistence._again(os.replace, part, path)       # Windows says "in use" for a moment after somebody looked at the file
        return True
    except OSError as ex:                                # the player comes first: the look is asked for again at the next join
        log.warning("[SAVE] the look was not kept in %s (%s: %s)", path.name, type(ex).__name__, ex)
        try:
            os.remove(part)
        except OSError:
            pass
        return False


# --- which look counts -------------------------------------------------------------------------------------------------------
def _from_game(server) -> dict:
    """Source 4. Only ds.play sets join_db_file: a tool or a test that makes a server of its own never reads the game's file."""
    path = getattr(server, "join_db_file", None)
    if path is None or getattr(server, "keeper", None) is None:
        return {}
    front = getattr(server, "front", None)               # second_player.Front: only its first server is the owner's
    if front is not None and getattr(front, "first", server) is not server:
        return {}
    from .. import join_db
    return _good(join_db.look(path))


def kept(server) -> tuple[dict, str]:
    """Sources 2 to 4, whatever the switch says: (the look, "file", "save" or "game"); ({}, "") when none of them has a head."""
    file = file_of(server)
    look = read(file) if file is not None else {}
    if look.get("Head"):
        return look, "file"
    data = getattr(getattr(server, "keeper", None), "data", None) or {}
    progression = data.get("progression") if isinstance(data, dict) else None
    parts = progression.get("parts") if isinstance(progression, dict) else None
    look = _good(parts.get(PART)) if isinstance(parts, dict) else {}
    if look.get("Head"):
        return look, "save"
    look = _from_game(server)
    if look.get("Head"):
        return look, "game"
    return {}, ""


def _look_up(server, session) -> tuple[dict, str]:
    sent = looks.look_from_session(session)
    if sent.get("Head"):
        return sent, "join"
    if on():
        look, source = kept(server)
        if source:
            return look, source
    return sent, ""


def found(server) -> tuple[dict, str]:
    """(the look for this join, where it is from: "join", "file", "save", "game", or "" for none)."""
    said = getattr(server, "begun_play", None)
    session, switch = getattr(said, "session_json", None), on()
    last = getattr(server, "_kept_look", None)
    if said is not None and last is not None and last[0] is said and last[1] == session and last[2] == switch:
        return last[3]
    answer = _look_up(server, session)
    if said is not None:
        try:
            server._kept_look = (said, session, switch, answer)
        except AttributeError:
            pass
    return answer


def of(server) -> dict:
    """The look for this join: what the game sent, else (with the switch) what is kept."""
    return found(server)[0]


def joined(server) -> None:
    """Called by server._join_windows at every join."""
    if not on():
        return
    from . import progress_save
    look, source = found(server)
    if not look.get("Head"):
        log.info("[SAVE] the character's look: the join brought none and none is kept: the default head")
        return
    progress_save.keep(progress_save.character_register(server), PART, lambda: look, lambda saved: None)
    file = file_of(server)
    if file is None:                                     # only a join's own look gets here: sources 2 to 4 need the saved game
        log.info("[SAVE] the character's look, %d parts: the join brought it; without a saved game it is not kept", len(look))
        return
    if source != "file":
        write(file, look)
    log.info("[SAVE] the character's look, %d parts: %s", len(look), SAID[source].format(file.name))
