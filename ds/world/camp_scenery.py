"""What stands in a bandits' camp: tents, wagons, tables, a fire place (ALTA_CAMP_SCENERY=1, 23 December 2026;
=tents: only the single tents and fires; =one: only ONE big piece and nothing else, for the first run of that form). Off without it.

READ (game-side-2026-12-22/05-spawning-and-encounters.md; layouts emulator_out/swarm4/game-side/05/camps.json): each kind of camp is a finished
layout. Its big pieces are "prop clusters": one thing of the recipe DCR_Prefab_PropCluster (script 503) that names the layout and the
number of the piece in it; the game draws all meshes of the piece by itself. Single tents and benches are one mesh each; they are
sent the way loot and beach finds are (script 36, SEEN).
OURS: which pieces, so that a camp is about ten things and leaves room for its men."""
from __future__ import annotations

import logging
import math
import os

from .. import switches

log = logging.getLogger("ds.camp")

CLUSTER, CLUSTER_ON, LAYOUT, PIECE = 503, 0x59, 1, 2         # script; READ bits 0, 3, 4, 6; its members: which layout, which piece
KEY = "prop_cluster"
FIRE, TENT, TENT_CLOSED, TENT_OPEN = 2817, 7089, 8466, 7783  # numbers of the dictionary: SM_Generic_Campfire_B and three tents
# camp of encounters.py -> (number of its layout, [(piece, x, y, yaw)], [(mesh, x, y, yaw)]); READ, the necessary pieces first
CAMPS = {
    "camp site": (5162, [(17, 749.1, 103.1, -175.0), (12, -18.9, 1001.3, -95.0), (13, -386.3, 847.6, 30.0), (11, 547.2, 441.1, 37.5)],
                  [(FIRE, 0.0, 0.0, 0.0), (TENT, -7.0, -662.1, -5.0), (TENT_CLOSED, 624.5, -691.8, 35.0), (TENT_OPEN, -536.4, -427.6, -50.0)]),
    "moonshiners": (5021, [(7, -150.3, 57.6, -10.0), (9, 268.6, 9.9, -51.1), (17, 257.4, 539.5, 10.0), (18, 617.6, 107.5, 0.0)],
                    [(TENT, -427.3, 399.7, -155.0)]),
    "loggers": (4721, [(9, 349.0, 411.0, 160.0), (14, -347.1, 501.6, 177.6), (16, 1017.2, 76.0, 90.0), (22, 328.7, -851.6, 60.0),
                       (23, -609.2, -428.6, -101.3)], [(FIRE, 0.0, 0.0, 0.0)]),
    "trappers": (4817, [(29, 479.1, 759.7, -161.8), (30, 1442.8, 460.2, -90.0), (18, 1290.5, -496.0, -85.7), (31, 694.9, 393.9, 5.0)],
                 [(FIRE, 350.0, 90.0, 0.0)]),
    "target practice": (6029, [(2, 502.3, -182.1, -25.0), (14, 332.1, -594.0, 88.1), (15, 673.6, 448.1, -90.0)], []),
}
STEEP = 150.0                                                # OURS: a piece that far above or below the middle is left out


def wanted() -> bool:
    return switches.text("ALTA_CAMP_SCENERY").strip().lower() in ("1", "on", "yes", "true", "tents", "one")


def only_tents() -> bool:
    """ALTA_CAMP_SCENERY=tents: only the single tents and fires, whose form was SEEN (script 36, loot and beach finds)."""
    return switches.text("ALTA_CAMP_SCENERY").strip().lower() == "tents"


def only_one() -> bool:
    """ALTA_CAMP_SCENERY=one: the first big piece alone (script 503 was never sent). Were it to crash the game, one thing is to blame."""
    return switches.text("ALTA_CAMP_SCENERY").strip().lower() == "one"


def chest_at(middle: tuple, turn: float) -> tuple[float, float]:
    """Where the camp's chest stands: in the middle, or beside the fire that burns there."""
    if not wanted():
        return middle
    return middle[0] + 200.0 * math.cos(math.radians(turn)), middle[1] + 200.0 * math.sin(math.radians(turn))


def recipe() -> str:
    from . import spawns
    if KEY not in spawns.RECIPES:
        folder = "/Game/Alta/Gameplay/WorldObjects/Vignette/Objects/"
        spawns.RECIPES[KEY] = spawns._r(KEY, "prop", folder + "DCR_Prefab_PropCluster", folder + "DR_Prefab_PropCluster",
                                        "ffc4fe63bee1ab40aab3b4a04a389e00", (), "nothing: the layout is in the game's files",
                                        branch=CLUSTER_ON)
    return KEY


def piece(layout: int, number: int, place: tuple, yaw: float):
    """spawns.Spawn of one prop cluster."""
    from . import spawns
    from .inventory import AssetRef
    key = recipe()
    ds = spawns.script_data(spawns.RECIPES[key])
    if ds is None or ds["instances"][0]["script"] != CLUSTER:
        raise ValueError("script 503 has no recorded layout")
    first = ds["instances"][0]
    first["state"] = dict(first["state"], var_values={LAYOUT: AssetRef(layout), PIECE: float(number)})
    return spawns.Spawn(key, tuple(place), yaw=yaw, ds=ds)


def build(world, name: str, middle: tuple, turn: float, ground) -> list[int]:
    """Puts the scenery there -> the numbers of its things. What has no room or no even ground is left out."""
    from . import loot
    if not wanted() or name not in CAMPS:
        return []
    layout, pieces, meshes = CAMPS[name]
    pieces = [] if only_tents() else pieces
    if only_one():
        pieces, meshes = pieces[:1], []
    c, s, level, out = math.cos(math.radians(turn)), math.sin(math.radians(turn)), ground(*middle[:2]), []

    def at(x, y):
        px, py = middle[0] + x * c - y * s, middle[1] + x * s + y * c
        return px, py, ground(px, py)
    for make, what, x, y, yaw in ([(lambda n, p, a: piece(layout, n, p, a), *row) for row in pieces]
                                  + [(lambda m, p, a: loot._spawn(loot.BAG_CARRIER, loot.placed(m), p, a), *row) for row in meshes]):
        place = at(x, y)
        if abs(place[2] - level) > STEEP:
            continue
        try:
            out.append(world.add_thing(make(what, place, (yaw + turn + 180.0) % 360.0 - 180.0)).number)
        except Exception as ex:  # noqa: BLE001 - no room: the camp stands without this piece
            log.info("[CAMP] %s without a piece: %s", name, ex)
            break
    return out
