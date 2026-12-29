"""A felled tree falls as its own kind, not as a cottonwood (swarm 13, worker 13, 25 December 2026). ALTA_TREE_KIND=1, needs
ALTA_TREES=fall. Off: timber.py is what it was (tests/test_tree_kinds.py).

NOT SEEN in the game yet. The FORM is the falling cottonwood's (script 36 with a mesh, turned a little further in each message);
new is only which mesh it names. Sources:
- data/foliage_places.json (READ from the game's foliage) has the mesh name of each of the 93 upright trees of our world, its place
  and its scale. MEASURED 25 Dec: each of these names is exactly one file in the game's list of files (swarm5/hudbars/allpaths.txt),
  in the folders below. 48 of them have a number in the game's dictionary, the 45 of NAMES have none and are announced.
- timber.py: an announced mesh in script 36 is drawn (the cottonwood itself is one, 13031).
The last 34 names came on 26 December 2026, when more land had been read (150 meshes of trees by then).
INFERRED: a mesh that is made for the drawn forest (FoliageMesh_...) can also be drawn as a single thing.
A tree of no known name falls as a cottonwood, as before. A trunk that lies already (sculpted_trunk_...) is none of these.
Numbers: announced 23820 to 23898, one for good for each name: the ORDER of NAMES must never change, new ones go to the end.
A number is announced only while such a tree lies or falls (it takes room in every message)."""
from __future__ import annotations

import logging

from . import still_piece
from .. import switches

log = logging.getLogger("ds.timber")

FIRST = 23820
_BIOMES, _DRAWN = "/Game/Alta/Environments/Biomes/", "FoliageMesh_"
FOLDERS = (                                              # the beginning of a mesh's name -> its folder
    (_DRAWN, "AltaFoliageMeshes/Meshes"), ("quaking_aspen_", "Aspen/quaking_aspen_01"),
    ("cottonwood_", "OakWoodlands/cottonwood_01"), ("blue_oak_", "OakWoodlands/blue_oak_01"),
    ("black_oak_", "OakWoodlands/black_oak_01"), ("live_oak_", "OakWoodlands/live_oak_01"),
    ("cali_scrub_oak_", "Chaparral/cali_scrub_oak_01"), ("manzanita_tree_", "Chaparral/manzanita_tree_01"),
    ("redshank_", "Chaparral/redshank_01"), ("yellow_pine_", "Coniferous/yellow_pine_01"),
    ("foothill_pine_", "Coniferous/foothill_pine_01"), ("monterey_pine_", "Coniferous/monterey_pine_01"),
    ("monterey_cypress_", "Coniferous/monterey_cypress_01"), ("western_juniper_", "Juniper/western_juniper_01"),
    ("cali_fan_palm_", "Desert/cali_fan_palm_01"), ("laurel_sumac_", "Redwood/laurel_sumac_01"),
    ("rhododendron_", "Redwood/rhododendron_01"), ("whitebark_pine_", "Alpine/whitebark_pine_01"),
    ("alpine_fir_", "Juniper/alpine_fir_01"), ("incense_cedar_", "Coniferous/incense_cedar_01"),
    ("mountain_hemlock_", "Coniferous/mountain_hemlock_01"), ("leyland_cypress_", "Coniferous/leyland_cypress_01"),
    ("coastal_redwood_", "Redwood/coastal_redwood_01"), ("douglas_fir_", "Coniferous/douglas_fir_01"),      # tree_notch.py: from here on
    ("pinyon_pine_", "Coniferous/pinyon_pine_01"), ("joshua_tree_", "Desert/joshua_tree_01"), ("palo_verde_", "Desert/palo_verde_01"),
    ("eucalyptus_tree_", "Eucalyptus/eucalyptus_tree_01"), ("weeping_willow_", "Riparian/weeping_willow_01"),
    ("sequoia_", "Sequoia/sequoia_tree_01"))
NAMES = tuple(_DRAWN + n for n in """
    black_oak_lrg_01 black_oak_med_seed_01 black_oak_sml_seed_01 blue_oak_lrg_01 blue_oak_lrg_02 blue_oak_med_02
    blue_oak_sml_01 coastal_redwood_med_seed_03 coastal_redwood_sap_seed_01 coastal_redwood_sml_seed_01
    coastal_redwood_sml_seed_02 cottonwood_lrg_01 cottonwood_lrg_02 cottonwood_med_01 cottonwood_sml_01
    foothill_pine_lrg_01 foothill_pine_lrg_02 foothill_pine_lrg_03 live_oak_sml_seed_01 manzanita_tree_lrg_02
    monterey_cypress_lrg_seed_02 monterey_pine_lrg_02 monterey_pine_lrg_04 quaking_aspen_lrg_02 quaking_aspen_med_01
    quaking_aspen_med_02 quaking_aspen_med_03 yellow_pine_lrg_seed_01 yellow_pine_lrg_seed_02
""".split()) + tuple("""
    cali_fan_palm_lrg_02 cali_fan_palm_lrg_04 cottonwood_med_02 cottonwood_sml_02 cottonwood_sml_03 cottonwood_sml_dead_01
    laurel_sumac_lrg_01 live_oak_sml_02 monterey_cypress_med_01 monterey_cypress_med_02 quaking_aspen_sap_01
    quaking_aspen_sml_03 rhododendron_lrg_02 yellow_pine_dead_02 yellow_pine_sml_01 yellow_pine_sml_02
""".split()) + tuple("""
    FoliageMesh_coastal_redwood_lrg_seed_01 FoliageMesh_coastal_redwood_lrg_seed_02 FoliageMesh_coastal_redwood_lrg_seed_03
    FoliageMesh_coastal_redwood_lrg_seed_04 FoliageMesh_coastal_redwood_sap_seed_02 FoliageMesh_coastal_redwood_sap_seed_03
    FoliageMesh_douglas_fir_lrg_seed_01 FoliageMesh_douglas_fir_lrg_seed_02 FoliageMesh_douglas_fir_lrg_seed_03
    FoliageMesh_douglas_fir_med_seed_01 FoliageMesh_douglas_fir_med_seed_02 FoliageMesh_douglas_fir_med_seed_03
    FoliageMesh_incense_cedar_lrg_seed_01 FoliageMesh_incense_cedar_lrg_seed_02 FoliageMesh_incense_cedar_lrg_seed_03
    FoliageMesh_mountain_hemlock_med_seed_01 FoliageMesh_mountain_hemlock_sml_seed_01 FoliageMesh_yellow_pine_lrg_seed_03
    incense_cedar_lrg_04 incense_cedar_lrg_05 incense_cedar_med_02 incense_cedar_sml_01 leyland_cypress_sml_01
    mountain_hemlock_lrg_02 mountain_hemlock_sml_02 rhododendron_lrg_01 rhododendron_lrg_01_flowers western_juniper_lrg_dead_01
    western_juniper_lrg_dead_02 western_juniper_lrg_dead_03 western_juniper_lrg_dead_04 western_juniper_lrg_dead_05
    yellow_pine_dead_01 yellow_pine_med_03
""".split())


def on() -> bool:
    return switches.on("ALTA_TREE_KIND")


def path(mesh: str) -> str | None:
    folder = next((f for start, f in FOLDERS if mesh.startswith(start)), None)
    return f"{_BIOMES}{folder}/{mesh}" if folder else None


def number(mesh: str) -> int | None:
    """The number to send for this mesh, announced when the game's dictionary has none. None: it is not known here."""
    from . import weapons
    where = path(mesh)
    if where is None:
        return None
    own = weapons.asset_number(where)
    if own is None and mesh in NAMES:
        own = still_piece.announce(FIRST + NAMES.index(mesh), where)
    return own


def looks(tree) -> tuple | None:
    """HOOK timber.stand_in: (mesh, scale) of this falling tree. None: a cottonwood, as before. Never raises."""
    if not on():
        return None
    try:
        mesh = number(tree.mesh)
    except Exception as ex:  # noqa: BLE001 - a cottonwood is better than no tree
        log.warning("[TIMBER] %s falls as a cottonwood: %s: %s", tree.mesh, type(ex).__name__, ex)
        return None
    if mesh is None:
        log.info("[TIMBER] %s has no known file: it falls as a cottonwood", tree.mesh)
        return None
    return mesh, (tree.scale,) * 3


def tidy(timber) -> None:
    """HOOK timber.scan: the numbers of trees that lie no more are not announced any longer."""
    if not on():
        return
    lie = {timber.trees[k][0].mesh for k in timber.stand_ins if k in timber.trees and k in timber.falls}
    from . import tree_notch
    lie |= {tree_notch.kind(tree.mesh) for tree, _number in timber.notches.values()}      # shown standing, by its plain name
    for i, mesh in enumerate(NAMES):
        if mesh not in lie:
            still_piece.forget(FIRST + i, path(mesh))
