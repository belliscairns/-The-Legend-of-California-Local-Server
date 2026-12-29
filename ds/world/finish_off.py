"""Finishing off a player who is down (ALTA_FINISH_OFF=1, off without it; swarm 13, 25 December 2026).

READ DR_IReviveDefault: who bleeds out has DownedHP 100 ([58]); 0.5 s after they fell ([28], [29]) every damage they take is
subtracted from it ([79]), and at 0 the bleeding is over: dead at once. The damage is reckoned as any other (DR_Component_Damageable),
so clothing counts.
Without the switch whoever is down cannot be hurt at all, as before.

Who asks: hurt_door.through (clothing) and health.PlayerHealth.damage. The bleeding bar and the message are unchanged: only when it
ends. `takes` is True while more damage counts. `goes_on` is asked by the bandits (bandits.py, bandit_fight.py) before they
calm down: from the fall to the end of the bleeding they go on at a player who is down. INFERRED: the game's own aiming service
(DR_AITarget) asks who is down (IsDowned), so its people know of it; whether each of them shoots on was not read. Animals stop.
Not saved: who leaves while down comes back as before."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.health")

SWITCH, POOL, SAFE = "ALTA_FINISH_OFF", 100.0, 0.5       # READ


def takes(health, now: float | None = None) -> bool:
    """Is the player on the ground, bleeding, and can be hurt?"""
    from .downed import BLEEDING
    down = getattr(health, "downed", None)
    if down is None or down.phase != BLEEDING or not switches.on(SWITCH):
        return False
    return (down.clock() if now is None else now) - down.since >= SAFE


def goes_on(health) -> bool:
    """Do the bandits go on at the player? From the fall on, also in the half second in which nothing counts yet."""
    from .downed import BLEEDING
    down = getattr(health, "downed", None)
    return down is not None and down.phase == BLEEDING and switches.on(SWITCH)


def hurt(health, amount: float, why: str, now: float | None = None) -> bool:
    """health.damage, for somebody with no health left. -> True: it was reckoned here."""
    if amount <= 0 or not takes(health, now):
        return False
    down = health.downed
    fall, left = getattr(down, "_pool", (None, POOL))
    left = (left if fall == down.falls else POOL) - amount               # each fall has a pool of its own
    down._pool = (down.falls, left)
    log.info("[HEALTH] down, -%g (%s): %g of %g until it is over", amount, why, max(0.0, left), POOL)
    if left <= 0:
        before = down.version
        down.die(down.clock() if now is None else now, f"finished off: {why}")
        health.version += down.version != before
    return True
