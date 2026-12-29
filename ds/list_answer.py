"""Answers the game's server list: "is there really a local server at 127.0.0.1:7777?" (25 December 2026, OURS).

The changed game (tools/server_list_patch.py) sends QUESTION to the port when it makes the server list and shows the row
"Local" only if ANSWER comes back within a quarter of a second. Nothing of Unreal is involved: both are 8 plain bytes, no
handshake packet is that short, and whoever asks does not become a connection.

Since 29 December 2026 the game asks QUESTION_2 and gets the number of players in the world with the answer, for the row's
player count. A game whose exe has the change of 25 December asks QUESTION and gets ANSWER, as before.

ALTA_LIST_ANSWER=1 switches it on. It is off by itself until the menu has been seen with it. WITH THE CHANGED GAME IT MUST
BE ON, or the row never shows; the tool says so."""
from __future__ import annotations

import struct

from . import switches

QUESTION = b"ALTAQRY1"
ANSWER = b"ALTAYES1"
QUESTION_2 = b"ALTAQRY2"
YES_2 = b"ALT2"                                   # and the players in the world, 4 bytes


def answer(data: bytes, players: int = 0) -> bytes | None:
    """What to send back to a packet, or None if it is not the server list's question."""
    if data not in (QUESTION, QUESTION_2) or not switches.on("ALTA_LIST_ANSWER"):
        return None
    return ANSWER if data == QUESTION else YES_2 + struct.pack("<I", players)
