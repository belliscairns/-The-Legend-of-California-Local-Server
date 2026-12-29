"""Pictures for the things whose own picture in the game's files is a stand-in of the developers (27 December 2026, the owner's note 40:
"weapon mods wrong icons, recipe fragments no icon").

  ALTA_ITEM_PICTURES=1     six things whose picture is "TEST" or another gun's show a fitting one of the game's own

WHAT NOTE 40 WAS. MEASURED over all 1,010 items of data/item_catalog.json, in the game's files: every picture a recipe names is there, and the
server told the game no picture of its own for a mod (run 20261226-232043, sent.1.jsonl: script 15 of each with "Registered" only).
  the mods      READ: the game has no picture of a scope, a stock or a barrel. The 48 ICO_WeaponMod_* show eight pictures, one for each gun they
                fit (WeaponMod_LAR_Icon_007 is the lever action rifle for all seven of its mods). What tells them apart in the game is the
                background behind the gun, one of seven by the kind of part, and that was never sent: mod_tiles.py (ALTA_MOD_TILES).
                Here is only the one that names the wrong gun: the Dual Wield Kit of the double action pistol shows the single action one.
  the fragment  READ: DCR_Item_MapFragment names ICO_TEST_Item01, a blue square with the word TEST. INFERRED: that it is the owner's "recipe
                fragment": the only fragment in the box he had open half a minute before; its scrolls were told their picture.

OURS: which picture stands in. The real game shows the stand-ins of its files, so without the switch the server does too. KNOWN FORM: member 9 of
the item's script 15, OverrideIconIn, as for clothing and scrolls; with a number of the dictionary where the picture has one, else announced
(22037 to 22039, clothing_look.announced_picture: when the messages have room for it).
Left as they are, because the game has no picture that fits: rare_venom_gland ("NEEDS ICON"), test_fancy_feast, building_lumbermill (a drawing for
a model, T_Sawmill_TEMP) and the two houses with "NEEDS ICON" (Log Cabin, Spanish House), which are no things for a backpack
here, and what only serves to build others on (decoration_base_*, *_base)."""
from __future__ import annotations

from .. import switches

SWITCH = "ALTA_ITEM_PICTURES"
_UI, _MADE = "/Game/Alta/UI/Icons/", "/Game/Alta/UI/Icons/Generated/"
_PLAN = _UI + "Schematic_blueprint.Schematic_blueprint"  # a folded plan: the nearest there is to a map
_TENT = _MADE + "StaticMeshCustomized/IconAssets/ICO_Tent_Gameplay_PlayerTent_A.ICO_Tent_Gameplay_PlayerTent_A"
# {our key: (what its own picture is, the picture in its place, the number announced for it or None: the dictionary has one)}
PICTURES = {
    "map_fragment": ("TEST", _PLAN, None),
    "consumable_bivouac": ("TEST", _TENT, None),
    "temp_player_tent_customizable": ("TEST", _TENT, None),
    "weapon_mod_da_pistol_dual_wield": (                 # the picture of the other six mods of that pistol
        "another gun", _MADE + "NoCapture/IconAssets/ICO_WeaponMod_DAPistol_LongBarrel.ICO_WeaponMod_DAPistol_LongBarrel", 22037),
    "climbing_hook": ("TEST", _MADE + "Props/IconAssets/ICO_Prop_Generic_Hanging_Hook_A.ICO_Prop_Generic_Hanging_Hook_A", 22038),
    "decoration_base_wall_picture": (
        "TEST", _MADE + "Placeables/IconAssets/ICO_Furniture_PictureFrame_01.ICO_Furniture_PictureFrame_01", 22039),
}


def values(key: str, mode: int) -> dict:
    """What script 15 of this item is told more; {} when it is off, no such thing, or not in Simulated form. HOOK: inventory._instances."""
    if mode != 2 or key not in PICTURES or not switches.on(SWITCH):
        return {}
    _own, path, number = PICTURES[key]
    if number is not None:
        from . import clothing_look
        return clothing_look.announced_picture({"number": number, "path": path}, key)
    from .clothing_icons import OVERRIDE_ICON
    from .inventory import AssetRef
    from .mail_window import dictionary_number
    number = dictionary_number(path)
    return {} if number is None else {OVERRIDE_ICON: AssetRef(number)}
