"""Bodies for the animals whose mesh or skin has no number in the game's dictionary (ALTA_RARE_BODIES, off without it).

READ 25 December 2026 (data/creatures.json against Alta.adic): the great bison lacks a number for its mesh, the black panther for its
mesh, Nightfang (dire_wolf_feral_rare_spawn) for its mesh and skin, the snake for its animation graph, mesh and hit boxes. Everything else
they need is there: the graphs and clips are those of bison, cougar and wolf. So animals.scripts said "gets no body".
  mesh      a number of our own for the three meshes (producer.ANNOUNCED). That form was SEEN for clothing and a tree's log, never on an animal
  skin      the variable MaterialOverrides (12) of the root script: albino bear, giant boar, dire wolf, Nightfang. READ: a list of
            assets that state 83 (the mesh) uses. A form NOBODY has sent to a game. Without it the albino bear is a brown bear, only bigger
  snake     its graph, mesh and hit boxes by our own numbers; an announced graph was never seen. Only for /spawn snake
ALTA_RARE_BODIES=mesh or mesh,skin or mesh,skin,snake; 1 = mesh.

An announced number is in every message, about 84 bits each. A number the game was not told crashes it, so number() announces in the
moment in which the body is made, and joined() announces all of them for every join and takes them off the room."""
from __future__ import annotations

import logging

from . import producer
from .. import switches

log = logging.getLogger("ds.lands")

SWITCH, WORDS = "ALTA_RARE_BODIES", ("mesh", "skin", "snake")
WILD = "/Game/Alta/Characters/Wildlife/"
MATERIALS = 12                           # READ (s31_vars.txt): the number the variable has for a game that is told everything
FIRST, LAST = 22600, 22699
# creature -> word; what it lacks is looked up in data/creatures.json
WHO = {"great_bison_rare_spawn": "mesh", "black_panther_rare_spawn": "mesh", "dire_wolf_feral_rare_spawn": "mesh", "snake": "snake"}
SKINS = ("bear_albino_rare_spawn", "boar_giant_boar_rare_spawn", "dire_wolf_feral_rare_spawn", "dire_wolf_tier3", "dire_wolf_tier4",
         "dire_wolf_tier5")


def words() -> frozenset:
    if not switches.on(SWITCH, other=True):
        return frozenset()
    if switches.on(SWITCH):
        return frozenset(("mesh",))
    return frozenset(w.strip().lower() for w in switches.text(SWITCH).split(",")) & frozenset(WORDS)


def _all() -> dict:
    """{path: (number, word)}: the same number for the same asset in every run, whatever is switched on."""
    from . import animals, sim
    rows = animals.table()["creatures"]
    out = {}
    for name, word in WHO.items():
        for path in (rows[name].get(part) for part in ("graph", "mesh", "hit_volumes")):
            if path and path not in out and sim.name_to_netid(path) is None:
                out[path] = FIRST + len(out), word
    for name in SKINS:
        for path in rows[name].get("materials", ()):
            if path not in out and sim.name_to_netid(path) is None:
                out[path] = FIRST + len(out), "skin"
    return out


def number(path: str | None) -> int | None:
    """Our own number of an asset, announced from now on. None: not one of ours, or switched off."""
    on = words()
    if not path or not on:
        return None
    mine, word = _all().get(path, (None, None))
    if word not in on or mine > LAST:
        return None
    thing = producer.ds_asset_id(path)
    if producer.ANNOUNCED.setdefault(mine, thing) != thing:
        log.warning("[LANDS] number %d is taken: no body with %s", mine, path)
        return None
    return mine


def skin(creature: dict) -> dict:
    """{member: value} for a creature with a skin of its own; {} without the word."""
    if "skin" not in words() or not creature.get("materials"):
        return {}
    from . import sim
    from .inventory import AssetRef, ListOf
    numbers = [sim.name_to_netid(path) or number(path) for path in creature["materials"]]
    return {} if None in numbers else {MATERIALS: ListOf(*map(AssetRef, numbers))}


def drawn(name: str) -> bool:
    """Can this rare one be born? Its body is known to the game, or announced."""
    return name not in WHO or WHO[name] in words()


def bits() -> int:
    """What the numbers of the words that are on take of every message."""
    said = producer.BitWriter()
    on = words()
    producer.write_announced(said, {n: producer.ds_asset_id(path) for path, (n, word) in _all().items() if word in on})
    return said.num_bits - 1 if on else 0        # but for the 0 after the last, which every message has


def joined(world) -> None:
    """Every number that is on is told from this join on, before anything that lives comes, and is counted: the room was measured anew."""
    on = words()
    if not on:
        return
    told = [path for path, (_, word) in _all().items() if word in on and number(path) is not None]
    if getattr(world, "room_bits", None) is not None:
        world.room_bits = max(0, world.room_bits - bits())
    log.info("[LANDS] %d parts of rare animals have a number of our own (%s)", len(told), ", ".join(sorted(on)))
