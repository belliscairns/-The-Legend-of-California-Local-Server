"""The background of a weapon mod's tile, wherever the mod lies (28 December 2026, the owner's note 40: "weapon mods wrong icons").

  ALTA_MOD_TILES=1     every weapon mod that goes into the game carries the game's own mod script (1240 DR_Component_ItemMod), also in
                       the window of a box. NEVER SENT to a game: off, and first a hidden run. A wrong form can close the game.

WHAT NOTE 40 WAS. READ: a mod's tile is made of two things. The picture is the gun it fits (item_pictures.py). Behind it lies a background
of its own, one of seven by the kind of part: DR_Lib_Item gives the tile "BackgroundOverride: EntityToUse.IItemMod.ModTileBackground", and
each of the 48 recipes names MI_WeaponMod_Background_001 to _007 (001 the sights, 002 mostly ammo, 003 barrels, 004 stocks, 005 receivers).
ITF_IItemMod is taken in by script 1240 alone. MEASURED (run 20261226-232043): 1240 is in none of the messages, not for the mods in the
boxes "Kit: riflemods" and "Kit: pistolmods" either. weapon_mods.with_scripts gives it only to what the player carries.
INFERRED: that the background comes with 1240. The precedent is the item's own script (15): name and picture came once it had the
recipe's values (SEEN, run 040219 without and 040307 with them; inventory.Bag._instances).

The form is the one of weapon_mods.with_scripts (ALTA_WEAPON_MODS_SHOW, which the start file has on for the backpack): bits 0 and 1, the
recipe's values, the mod's tags (6 mods without: the game's dictionary has no number for Grip, String and Limbs). MEASURED: 300 bits
more for each mod, so a box full of mods can show fewer tiles when the messages are nearly full."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.mod_tiles")

SWITCH = "ALTA_MOD_TILES"
_told = False


def with_script(key: str, mode: int, instances: list) -> list:
    """HOOK inventory.Bag._entity: the scripts of a thing, and 1240 behind them when it is a weapon mod without it. The very list for all
    else and without the switch. Never raises."""
    global _told
    if mode != 2 or not key.startswith("weapon_mod_") or not switches.on(SWITCH):
        return instances
    from . import weapon_mods as M
    from .inventory import ListOf
    try:
        row = M.mods().get(key)
        if row is None or not instances or any(i["script"] == M.MOD for i in instances):
            return instances
        shape = M._shape(M.MOD)
        if (shape.get("branch_bits"), shape.get("var_members")) != M.SHAPES[M.MOD]:
            raise ValueError(f"script {M.MOD} is recorded with another shape than this file was written for")
        tags = [a for a in (M._asset(M._TAG, tag) for tag in row["tags"]) if a is not None]
        return list(instances) + [{"id": max(i["id"] for i in instances) + 1, "script": M.MOD, "entry": 0,
                                   "interfaces": instances[-1].get("interfaces", 0),
                                   "state": dict(shape, branch_value=M.MOD_BITS, var_values={M.MOD_TAGS: ListOf(*tags)} if tags else {})}]
    except Exception as ex:  # noqa: BLE001 - the thing itself comes first
        if not _told:
            _told = True
            log.warning("[MOD TILES] a weapon mod goes out without its background: %s: %s", type(ex).__name__, ex)
        return instances
