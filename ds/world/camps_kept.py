"""The camps of bandits that come by themselves (encounters.Camps) over a restart of the server (25 December 2026, swarm 13 worker 15).

  ALTA_CAMPS_KEPT=1    off by default. Needs ALTA_ZONE_CAMPS and the saved game. Without it a restart deals everything anew: a camp
                       one has just cleared can stand full at the same place again

Kept in the WORLD's register, part "camps": the ground that rests after a camp (seconds left), and each camp that still stands: its
kind, place, level and how many of its men live. It comes back with so many men, on the places round its middle, all in good health; which
kind of man stands there is dealt again. A cleared camp whose chest was not opened comes back with the chest and nobody in it.
A camp whose chest WAS opened does not come back, its ground rests: the opened chest is in "local_world" already and would be there
twice. Hideouts and strongholds keep their dead by themselves (hideouts.py). Wild animals are dealt again as before.
OURS, all of it. INFERRED: on the real server a camp outlives nothing but the server itself. Nothing new is sent."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.encounters")

PART, SOON = "camps", 1.0                                # SOON: seconds after the join: the player's things come first
SEED = "ALTA_WORLD_SEED"


def on() -> bool:
    return switches.on("ALTA_CAMPS_KEPT")


def _seed() -> str:
    return switches.text(SEED) or "622"


def _opened(camps, camp) -> bool:
    numbers = [n for n in (camp.chest, camp.supplies, *camp.boxes) if n is not None]
    boxes = getattr(camps.loot, "boxes", {})
    return any(n not in boxes or boxes[n].holds is not None for n in numbers)


def dump(camps) -> dict:
    if getattr(camps, "to_come", None) is not None:
        return camps.to_come                             # not put there yet: as it was read
    clock = float(getattr(camps.world, "life_clock", camps.world.clock))
    rests = [[round(until - clock, 1), round(x, 1), round(y, 1)] for until, x, y in camps.spots if until > clock]
    stand = [{"name": camp.name, "middle": [round(float(v), 1) for v in camp.middle[:2]], "tier": camp.tier, "men": camps.alive(camp),
              "current": camp is camps.camp} for camp in camps.stand if not _opened(camps, camp)]
    return {"seed": _seed(), "rests": rests, "stand": stand}


def load(camps, saved) -> None:
    if getattr(camps, "kept_read", False):
        return                                           # a kept world: what stands is newer than what was written down
    if not isinstance(saved, dict) or str(saved.get("seed")) != _seed():
        camps.kept_read = True
        return
    camps.kept_read, camps.to_come = True, saved


def put_back(camps) -> None:
    """Called by the world's clock, SOON after a join."""
    saved, camps.to_come = getattr(camps, "to_come", None), None
    if saved is None:
        return
    if camps.world.player is None:
        camps.to_come = saved                            # nobody is in yet: the next join asks again
        return
    clock, world = float(getattr(camps.world, "life_clock", camps.world.clock)), camps.world
    try:
        camps.spots += [(clock + float(left), float(x), float(y)) for left, x, y in saved.get("rests", ()) if float(left) > 0]
    except (TypeError, ValueError) as ex:
        log.warning("[CAMP] the ground that rests was not read: %s", ex)
    at = world.player.position
    from . import camp_chests
    from .encounters import CAMPS, LEFT
    for row in saved.get("stand", ()):
        try:
            name, middle, tier, men = str(row["name"]), tuple(float(v) for v in row["middle"]), int(row["tier"]), int(row["men"])
            if math.dist(middle, at[:2]) > LEFT or name not in camp_chests.every_kind(CAMPS) or not 0 <= men <= 12:
                continue                                 # left behind anyway: only its ground rests
            places = camps._places(*middle, men) if men else []
            before = camps.camp
            if places is None or not camps._build(name, middle, tier, places):
                log.info("[CAMP] %s of the run before has no room now", name)
                continue
            camps.camp.over = not men                    # told already
            log.info("[CAMP] %s of the run before stands again, %d alive", name, men)
            if not row.get("current"):
                camps.camp = before
        except Exception as ex:  # noqa: BLE001 - one camp must not stop the others or the world
            log.warning("[CAMP] a camp of the run before is not back: %s: %s", type(ex).__name__, ex)


def joined(server) -> None:
    """Called by server._join_windows at every join, after the loot and the life of the world were made."""
    if not on():
        return
    from . import encounters, progress_save
    register = progress_save.world_register(server)
    camps = next((m for m in getattr(getattr(server.world, "life", None), "managers", ()) if isinstance(m, encounters.Camps)), None)
    if register is None or camps is None:
        return
    progress_save.keep(register, PART, lambda: dump(camps), lambda saved: load(camps, saved))
    camps.kept_read = True                               # nothing was saved: from here on the world itself knows
    if getattr(camps, "to_come", None) is not None:
        # A kept world takes out what a join planned and made when that join ends (kept.py): a camp is the world's own
        world = server.world
        mark, world.planning_for = getattr(world, "planning_for", None), None
        try:
            world.at(world.clock + SOON, lambda: put_back(camps))
        finally:
            world.planning_for = mark
