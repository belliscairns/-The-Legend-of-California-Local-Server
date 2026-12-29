"""Guards who stand where the server knows no floor come down to where they can walk (25 December 2026, swarm 13 worker 15).

  ALTA_GUARDS_DOWN=half    every second one of them; the others stay up there as lookouts
  ALTA_GUARDS_DOWN=all     all of them. Off by default. Needs ALTA_BANDITS_FIGHT, as the rule it adds to (townsfolk._outside)

MEASURED (world 622, all 378 settlements, 1,802 guards without the snipers): 798, 44 %, stand where they can take no step: they only
turn and shoot. 427 of them belong to the 33 kinds of settlement whose ground is not known (settlement_ground.py): nothing can
be done for those here. 354 stand on an upper floor, a roof or a wall, most of them 4 to 11 m up: the game has floors there, the server has not.
OURS, all of it: in the game they walk about up there. Snipers keep their posts (READ: the sniper spots are chosen for the view).

The spot is the nearest free ground with room round it, at most FAR away, and 2.5 m from the others. Nothing new is sent: he stands
somewhere else, on his feet, as the guards do who stood in a house on the ground floor."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.townsfolk")

FAR = 2_500.0                            # OURS: units from his post to where he comes down


def word() -> str:
    said = switches.text("ALTA_GUARDS_DOWN").strip().lower()
    return said if said in ("half", "all") else "half" if switches.is_on(said) else ""


def spot(ground, at: tuple, taken) -> tuple | None:
    """HOOK, townsfolk._outside, for one whom the rule before did not move. None: he stays."""
    how = word()
    if not how:
        return None
    from .patrol import OFF_THE_GROUND
    if abs(at[2] - ground(at[0], at[1])) <= OFF_THE_GROUND:
        return None                                      # he can walk already
    if how == "half" and int(abs(at[0]) + abs(at[1])) % 2:       # by his place: the same men every time
        return None
    return ground.way_out(at, taken, far=FAR, high=float("inf"))
