"""More than 8 guards of a stronghold at once, as many as the messages have room for (swarm 13, 25 December 2026).

  ALTA_GUARDS_NEAR=1       up to 24 of them within 120 m; a number from 9 to 40 names another most. Nothing without it: 8, as before.

READ (townsfolk.LIVE): 50 live in a large place, 25 in a middle one, 12 in a small one, and the game shows all of them. The 8 were OURS.
MEASURED (offline, the start file with swarm13_switches.bat, five large strongholds): a message has room for about 78,000 bits, 33,000 to
43,000 of them are taken when 8 guards stand there, a man takes 1,030 to 1,230. So the room is asked every time: RESERVE of it stays free for
what comes later (8 doors, 8 chests, what the dead drop, the animals' own 5,000), and the men get the rest. Who is there already is never
sent away for lack of room. They come four at a time, for a man costs the server a few milliseconds when he is made.
Nothing new is sent, only more of the same men. It makes a stronghold much harder: they call each other within 25 m.
Not here: attacks on outposts (invasion.py) and the bunker have their own numbers. Nothing to save: the posts are the places' own."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.townsfolk")

SWITCH, USUAL, LARGEST = "ALTA_GUARDS_NEAR", 24, 40      # OURS
AT_ONCE = 4                                              # OURS: a look; there are four in a second
ONE = 730 + 200 + 300                                    # sim.THING_BITS, SCALE_BITS and people.POSE_BITS: a man at his largest
RESERVE = 5_000 + 16 * 730                               # interest.SPARE_BITS, eight doors and eight chests


def largest() -> int:
    said = switches.text(SWITCH).strip().lower()
    if said.isdigit() and int(said) > 1:
        return min(LARGEST, int(said))
    return USUAL if switches.is_on(said) else 0


def most(world, usual: int, shown: int) -> int:
    """HOOK townsfolk._look: how many guards of one place may be in the game now."""
    limit = largest()
    if limit <= usual:
        return usual
    if shown < usual:
        return usual                                     # the first ones as ever
    from .spawns import in_one_look
    more = max(0, world.free_for_life() - RESERVE) / ONE
    return max(usual, min(limit, shown + int(min(in_one_look(AT_ONCE), more))))
