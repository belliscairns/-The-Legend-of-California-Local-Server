"""The picture of a garment in the backpack and in the character window (24 December 2026).

  ALTA_CLOTHING_ICONS=1    off by default.

READ: clothing has no Icon in its recipe. The game takes the picture out of the garment's mesh object (DR_Component_Customizable, 93,
state 24, GetMeshMixerObjectIcon) and hands it to the item (state 26). This server does not send script 93, so the tile stayed black
(SEEN, run 20261224-015755). The item's own script (15) has a member for just that: OverrideIconIn, which goes before the recipe's picture.
data/clothing_icons.json is read out of the mesh objects. A piece that is not in it has no number for its picture: it stays black."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from .. import switches

SWITCH, FILE = "ALTA_CLOTHING_ICONS", Path(__file__).resolve().parents[2] / "data/clothing_icons.json"
OVERRIDE_ICON = 9                                        # member of script 15 in Simulated form


def enabled() -> bool:
    return switches.on(SWITCH)


@lru_cache(maxsize=1)
def _icons() -> dict:
    return json.loads(FILE.read_text(encoding="utf-8"))["icons"]


def values(key: str, mode: int) -> dict:
    """The variables of script 15 this piece needs more; {} when it is off, not clothing, or not in Simulated form."""
    if not enabled() or mode != 2:
        return {}
    if key not in _icons():
        from . import clothing_look                      # ALTA_CLOTHING_PICTURES: {} when it is off
        return clothing_look.picture_values(key)
    from . import sim
    from .inventory import AssetRef
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    number = sim.name_to_netid(_icons()[key])
    return {} if number is None else {OVERRIDE_ICON: AssetRef(number)}
