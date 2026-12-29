"""A game that has fallen silent holds the world still (25 December 2026, swarm 13 worker 15).

The fault: a game that is killed or crashes says no goodbye. Until the server gives it up (ALTA_GAME_TIMEOUT, 120 s) or the
next join comes, the world went on around a body nobody steers: it was shot down 5 s after the game had closed (SEEN, run
041122), a bandage was used up (071741), a lantern burned on for 14 s (044932).

  ALTA_QUIET_HOLD=1    off by default. After QUIET seconds without one packet of the game no step of the world and none of
                       the player's own rules is made, until the game is heard again, or is given up. Nothing else changes: the world
                       messages go out as before. Nothing new is ever sent.

A living game sends a packet about every 0.2 s (CAPTURED, server.send_keepalives), so in play this never happens. A game that
hangs for a moment finds the world where it left it: its enemies do not shoot meanwhile. QUIET is the moment at which the
saving takes its picture of the player (persistence.QUIET): what is saved and what stands still are the same moment.

OURS: that the world waits. What the real server does with a silent game is not known; it keeps the body 20 s after a
logout (READ, DR_Player_Loading MaintainOfflineBodyTime).

Only a game that was heard AFTER it came into the world can fall silent: while it loads, up to 39 s without a word are usual."""
from __future__ import annotations

import logging
import time

from .. import switches
from .persistence import QUIET

log = logging.getLogger("ds.quiet")


def on() -> bool:
    return switches.on("ALTA_QUIET_HOLD")


def silent(ds) -> float:
    """Seconds since the game that is in the world was last heard; 0.0 when it has not spoken since it came in."""
    came = max((ready[0] for ready in ds.world_ready.values()), default=None)
    if came is None or ds.heard_at <= came:
        return 0.0
    return time.monotonic() - ds.heard_at


def holds(ds, dt: float) -> bool:
    """HOOK, ds/server.py step_world, before a step of `dt` seconds. True: this step is not made."""
    if not on() or silent(ds) <= QUIET:
        if getattr(ds, "_held", False):
            ds._held = False
            log.info("[WORLD] the game is heard again: the world goes on")
        return False
    if not getattr(ds, "_held", False):
        ds._held = True
        log.info("[WORLD] nothing heard from the game for %.1f s: the world stands still until it is heard again", silent(ds))
    if getattr(ds.world, "kept", False):
        ds.world.watched += max(0.0, dt)         # the frames of this connection go on, and the next join counts on from them
    return True
