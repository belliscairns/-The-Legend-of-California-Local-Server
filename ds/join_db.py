"""The game's saved "server join database": which character it has for each server.

Where it is: ``<game>/Alta/Saved/CloudSave/Unknown/STUI_Key_ServerJoinDB.json``. In this build the game's
built-in mock online service keeps its "cloud save" in that local file (PLAYER_PERSISTENCE.md, E1-E4).

Why this module exists (VERIFIED in-game, 21 December 2026): the menu offers "Enter World" for a server only
when that server's record has ``CharacterConfirmed: true``. Otherwise it opens Character Create every time.

How the game normally sets it (READ from the scripts' name maps, not yet seen working here):
  1. the client sends ``ServerBegunPlay`` with its ``DesiredName`` and ``LookSettings``;
  2. the server puts that name and look on the player's body;
  3. the body's script ``DR_Component_PlayerDataSync`` sees them and runs "DoDataSync" on the client;
  4. the client's ``DR_Component_PlayerDataSyncClientApp`` saves the join database (the second save, about
     13 s after arriving, in the real-service log of 16 November).
So the *client* writes the record, after the *server* has accepted the character. Our body does not run its
scripts yet (step 6), so step 3 never happens. Until it does, the server does step 4 itself, at the same
moment and on the same condition: after ``ServerBegunPlay``, for the record of the server just joined, and
only if the name in that record is the name the client sent.

Only the flag changes. The file is edited as text so the game's layout (tabs, CRLF, key order) is kept.
Names and server ids are never logged: records are shown by a short hash only.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

from . import game_dir, switches

SERVER_ROOT = Path(__file__).resolve().parent.parent
SAVE_FILE = game_dir.game_dir() / "Alta" / "Saved" / "CloudSave" / "Unknown" / "STUI_Key_ServerJoinDB.json"

# ALTA_CONFIRM_CHARACTER=0 turns the server's automatic confirm off.
AUTO_CONFIRM = switches.on("ALTA_CONFIRM_CHARACTER", True, other=True, empty=True)


def short(text: str) -> str:
    """A 6-character label for a server id or name, safe to print."""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:6]


@dataclass
class Record:
    server_id: str
    name: str
    confirmed: bool
    last_joined: bool

    @property
    def label(self) -> str:
        return short(self.server_id)


def _records(db: dict) -> list[Record]:
    pairs = db.get("JoinRecords") or []
    last = db.get("LastServerIdJoined", "")
    out = []
    for i in range(0, len(pairs) - 1, 2):
        try:
            data = pairs[i + 1]["Data"][1]["Field"]["Data"]
        except (KeyError, IndexError, TypeError):
            continue
        sid = str(data.get("ServerId", pairs[i]))
        out.append(Record(sid, str(data.get("CharacterName", "")), bool(data.get("CharacterConfirmed")),
                          sid == last))
    return out


def read(path: Path = SAVE_FILE) -> list[Record]:
    """The records in the save file. Raises OSError / ValueError if it is missing or not JSON."""
    return _records(json.loads(Path(path).read_text(encoding="utf-8-sig")))


def look(path: Path = SAVE_FILE) -> dict:
    """{"Head": asset path, ...}: the look of the character the game holds for the server it joined last. {} when the file
    cannot be read, has no such record, or the record has no look. Never raises, and nothing is written.

    READ, DR_MainMenu: Character Create writes JoinRecords[server].LookSettings (action 146) and both ways into the world set
    LastServerIdJoined (Character Create action 147, Enter World action 18) and save the file BEFORE the join is asked for.
    MEASURED 28 December 2026 on the owner's file (keys and yes/no only): the members are asset paths in the form the join
    sends them, each with a number in the game's dictionary, or the word "None". Who uses it and why: world/kept_look.py."""
    try:
        db = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        pairs, last = db.get("JoinRecords"), db.get("LastServerIdJoined", "")
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(pairs, list) or not isinstance(last, str):
        return {}
    for i in range(0, len(pairs) - 1, 2):
        try:
            data = pairs[i + 1]["Data"][1]["Field"]["Data"]
            if not last or str(data.get("ServerId", pairs[i])) != last:
                continue
            members = data["LookSettings"]["Data"]
            return {k: v for k, v in members.items()
                    if isinstance(k, str) and k != "$type" and isinstance(v, str) and v.startswith("/Game/")}
        except (KeyError, IndexError, TypeError, AttributeError):
            continue
    return {}


def session_name(session_json: str) -> str | None:
    """The DesiredName inside the client's ServerBegunPlay session text, or None."""
    try:
        return json.loads(session_json)["Data"]["DesiredName"]
    except (ValueError, KeyError, TypeError):
        return None


def confirm(path: Path = SAVE_FILE, *, server_id: str | None = None, name: str | None = None,
            every: bool = False) -> list[Record]:
    """Set CharacterConfirmed on the chosen record(s) and return the ones that changed.

    ``server_id`` picks one record; without it the record of the last server joined is used; ``every``
    picks them all. With ``name``, a record is only confirmed if its character name equals it. Records
    with no name are never confirmed: there is no character to enter the world with.
    """
    path = Path(path)
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
    records = _records(json.loads(text))

    wanted = set()
    for rec in records:
        chosen = every or (rec.server_id == server_id if server_id is not None else rec.last_joined)
        if chosen and not rec.confirmed and rec.name and (name is None or rec.name == name):
            wanted.add(rec.server_id)
    if not wanted:
        return []

    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(newline)
    current, done = None, set()
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith('"ServerId":'):
            current = json.loads("{" + s.rstrip(",") + "}")["ServerId"]
        elif s.startswith('"CharacterConfirmed":') and current in wanted and current not in done:
            lines[i] = line.replace("false", "true", 1)
            done.add(current)
    out = newline.join(lines)
    after = {r.server_id: r for r in _records(json.loads(out))}      # must still be valid, and changed
    if done != wanted or not all(after[s].confirmed for s in wanted):
        raise ValueError("the save file did not have the expected layout; nothing was written")

    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes((b"\xef\xbb\xbf" if bom else b"") + out.encode("utf-8"))
    os.replace(tmp, path)
    return [r for r in records if r.server_id in wanted]
