"""The wild animals near the player over a restart of the server (swarm 13, round 2, worker 1; 25 December 2026). NOT SEEN in the game yet.

  ALTA_ANIMALS_KEPT=1    off by default. Needs the saved game and wild animals (ALTA_ZONES or ALTA_WILDLIFE). Without it a restart deals
                         all of them anew: the wounded elk one was after is gone, and another herd stands there

Kept in the WORLD's register, part "animals": of every living animal of the managers of wild animals (population.Population: those of the zones, of
the animal lands and the small game) its recipe, place, direction, health, and who belongs together. At the next start they are put back
SOON after the join, before the managers look for the first time; the managers then only add what is missing. In a kept world
(ALTA_WORLD_START) they live on by themselves, and nothing is read twice.
Not kept: birds (they come and go by the minute), the dead, what an animal knows (it is calm again), beasts of a scene (animal_scenes.py).
OURS, all of it; and that a beast of prey nearer than SAFE to where the player wakes up is left out: nobody shall be bitten while the
game still loads. Bandits: camps_kept.py (ALTA_CAMPS_KEPT) does the same for their camps. Nothing new is sent."""
from __future__ import annotations

import logging
import math
import random

from . import animals
from .. import switches

log = logging.getLogger("ds.animals_kept")

SWITCH, PART, SOON = "ALTA_ANIMALS_KEPT", "animals", 1.0      # SOON: seconds after the join; life.START_SECONDS is 3
SEED = "ALTA_WORLD_SEED"
SAFE, MOST = 10_000.0, 80                                 # OURS: units; so many are written down


def on() -> bool:
    return switches.on(SWITCH)


def _seed() -> str:
    return switches.text(SEED) or "622"


def populations(life) -> list:
    from .population import Population
    found = [getattr(m, "population", m) for m in getattr(life, "managers", ())]
    return [p for p in found if isinstance(p, Population)]


def dump(life) -> dict:
    from . import birds
    if getattr(life, "animals_to_come", None) is not None:
        return life.animals_to_come                      # not put there yet: as it was read
    world, rows, herds = life.world, [], {}
    clock, those = float(getattr(world, "life_clock", world.clock)), populations(life)
    for n, population in enumerate(those):
        for resident in population.members:
            mover, thing = resident.mover, world.things.get(life.interest.numbers.get(resident))
            health = thing.health if thing is not None else resident.health
            if isinstance(mover, birds.Bird) or mover.dead or health is not None and health <= 0 or len(rows) >= MOST:
                continue
            place, yaw = resident.where(clock)
            rows.append([n, resident.spawn.recipe, round(place[0]), round(place[1]), round(yaw), None if health is None else round(health, 1),
                         herds.setdefault(id(mover.herd), len(herds)), int(hasattr(mover, "troop"))])
    return {"seed": _seed(), "managers": len(those), "animals": rows}


def load(life, saved) -> None:
    if getattr(life, "animals_read", False):
        return                                           # a kept world: those that live there are newer
    life.animals_read = True
    if isinstance(saved, dict) and str(saved.get("seed")) == _seed() and saved.get("managers") == len(populations(life)):
        life.animals_to_come = saved


def put_back(life) -> None:
    """Called by the world's clock, SOON after a join."""
    saved = getattr(life, "animals_to_come", None)
    if saved is None or life.world.player is None:
        return                                           # nobody is in yet: the next join asks again
    life.animals_to_come = None
    from . import terrain
    from .settled import wilds
    ground, those, herds, back = wilds(terrain.land()), populations(life), {}, 0
    if ground is None:
        return
    for row in saved.get("animals", ())[:MOST]:
        try:
            back += _one(life, ground, those, herds, row)
        except Exception as ex:  # noqa: BLE001 - one animal must not stop the others or the world
            log.warning("[WILD] an animal of the run before is not back: %s: %s", type(ex).__name__, ex)
    if back:
        log.info("[WILD] %d animal(s) of the run before live here again", back)


def _one(life, ground, those: list, herds: dict, row) -> bool:
    from . import animal_ways, predators
    from .animal_lands import Member
    from .encounters import _animal
    from .life import Resident
    from .npc import FRAME_SECONDS
    from .wildlife import Roamer
    n, key, x, y, yaw, health, herd, troop = int(row[0]), str(row[1]), float(row[2]), float(row[3]), float(row[4]), row[5], int(row[6]), row[7]
    if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(yaw)) or not 0 <= n < len(those):
        raise ValueError(f"{row!r} is no animal")
    spawn, creature, gait, posed = _animal(key)
    far = math.dist((x, y), life.world.player.position[:2])
    if far > those[n].radius or not ground.usable(x, y) or animal_ways.no_birth(x, y) or predators.nature_of(creature) and far < SAFE:
        return False
    clock = float(getattr(life.world, "life_clock", life.world.clock))
    together, walkers = herds.setdefault(herd, (object(), []))
    args = ((x, y, ground(x, y)), yaw, gait, random.getrandbits(32), int(clock / FRAME_SECONDS), ground, creature, animals.size_of(creature, spawn))
    mover = Member(*args, troop=walkers) if troop else Roamer(*args)
    mover.herd = together
    full = creature.get("health")
    if health is not None:
        health = float(health)
        if not health > 0:
            return False
        health = min(health, full) if full else health
    resident = Resident(spawn, mover, full if health is None else health, posed)
    those[n].members[resident] = None
    life.grid.put(resident, x, y)
    return True


def joined(server) -> None:
    """Called by server._join_windows at every join, after the life of the world was made."""
    if not on():
        return
    from . import progress_save
    register, life = progress_save.world_register(server), getattr(server.world, "life", None)
    if register is None or life is None or not populations(life):
        return
    progress_save.keep(register, PART, lambda: dump(life), lambda saved: load(life, saved))
    life.animals_read = True                             # nothing was saved: from here on the world itself knows
    if getattr(life, "animals_to_come", None) is not None:
        # A kept world takes out what a join planned when that join ends (kept.py): these animals are the world's own
        world = server.world
        mark, world.planning_for = getattr(world, "planning_for", None), None
        try:
            world.at(world.clock + SOON, lambda: put_back(life))
        finally:
            world.planning_for = mark
