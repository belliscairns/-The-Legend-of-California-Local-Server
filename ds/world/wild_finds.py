"""More small scenes with something to loot in the wild, in the form of camp_chests.py (ALTA_FINDS, off without it).
NOT SEEN in the game yet: offline only (tests/test_wild_finds.py). It needs ALTA_CAMP_CHESTS, whose word says which boxes may be sent; no new form.

  ALTA_FINDS=wagon,shelter,haystacks,debris     1 is all four; kaboom is asked for by name: ALTA_FINDS=1,kaboom
      wagon        the first of the four layouts of the overturned wagon (B, C and D are camp_chests.py's)
      shelter      a makeshift shelter: two or three bandits, one or two chests
      haystacks    two or three bandits, a chest, tools, wood and Camp Supplies
      debris       what is left of a ship, on the shore: two chests and driftwood, nobody there
      kaboom       the fifth layout of the overturned wagon (APM_Vignette_OverturnedWagon_Kaboom), WITHOUT its five exploding barrels:
                   the owner wants none. Two chests, a fire, tools, wood and three Camp Supplies

READ (APM_Vignette_OverturnedWagon_A, _Haystacks_A, _Shipwreck_Debris_A, _OverturnedWagon_Kaboom in emulator_out/swarm4/game-side/05/camps.json; DCR_Vignette_MakeshiftShelter): what lies there and where, how many men.
Left out: what lies on the wagon and on the hay, for those are not drawn. OURS: where the shelter's chests lie (READ: by dice, within 3 m of its
middle), and that they throw the dice of a camp's chest.
Not made: the shelter itself (a blueprint of the level, there is no form for it); the crashed glider (READ: 15 in 10000 of the camps' dice; all but
two of its toolboxes lie on props); the windmill (its men stand on it); the wreck, the safehouse and the caves, whose places are in no file of ours."""
from __future__ import annotations

from .. import switches

SWITCH = "ALTA_FINDS"
WORDS = "wagon", "shelter", "haystacks", "debris"
ASKED = "kaboom",                                         # not in "1", whose meaning stays what it was
KINDS = {"shelter": ("makeshift shelter", (2, 3)), "haystacks": ("haystacks", (2, 3))}          # READ: how many men


def _box(kind: str, x: float, y: float, yaw: float = 0.0) -> dict:
    return {"kind": kind, "at": [x, y, 0.0], "yaw": yaw}


FIRE, SUPPLIES = "campfire_b_lootable", "camp_supplies"
LAYOUTS = {
    "wagon": ("overturned wagon", [{"layout": "OverturnedWagon_A", "boxes": [
        _box("generic", -236.0, 167.0, 39.1), _box("generic", 196.0, 42.0, -147.7), _box(FIRE, -333.0, 505.0), _box("flavor_wood_pile", -385.0, 432.0),
        _box("flavor_toolbox", -307.8, 53.6, 61.6), _box("flavor_lumber_pile", -123.0, 246.0), _box("chest_food_crate", -291.0, 255.0),
        _box(SUPPLIES, 208.0, -82.0, -72.9), _box(SUPPLIES, -284.4, -159.2, 141.8)]}]),
    "shelter": ("makeshift shelter", [
        {"layout": "MakeshiftShelter 1", "boxes": [_box("generic", 140.0, 90.0, -150.0)]},
        {"layout": "MakeshiftShelter 2", "boxes": [_box("generic", 140.0, 90.0, -150.0), _box("generic", -250.0, -150.0, 60.0)]}]),
    "haystacks": ("haystacks", [{"layout": "Haystacks_A", "boxes": [
        _box("generic", -245.9, 17.6, 81.0), _box(FIRE, -351.0, 381.0), _box("flavor_wood_pile", -447.0, 472.0), _box("flavor_toolbox", 275.6, -214.1, 43.7),
        _box(SUPPLIES, 151.1, 10.4, -66.7), _box(SUPPLIES, -384.8, -338.6, -57.3)]}]),
    "kaboom": ("overturned wagon", [{"layout": "OverturnedWagon_Kaboom", "boxes": [
        _box("generic", -255.5, -50.8, 110.0), _box("generic", 222.9, 94.8, -57.7), _box(FIRE, -206.0, 294.0), _box("flavor_wood_pile", -267.0, 221.0),
        _box("flavor_toolbox", 243.8, -180.8, 43.7), _box(SUPPLIES, -88.5, 147.1), _box(SUPPLIES, -286.0, 391.8, 39.3), _box(SUPPLIES, 2.3, -238.6, -178.2)]}]),
    "debris": ("beach", [{"layout": "Shipwreck_Debris_A", "boxes": [
        _box("generic", 149.6, -15.0, -134.1), _box("generic", -178.1, 23.3, 53.5), _box("flavor_wood_pile", -210.7, -294.4)]}]),
}


def words() -> tuple:
    text = switches.text(SWITCH).strip().lower()
    if switches.is_on(text):
        return WORDS
    asked = {word.strip() for word in text.split(",")}
    if any(switches.is_on(word) for word in asked):
        asked |= set(WORDS)
    return tuple(word for word in (*WORDS, *ASKED) if word in asked)


def kinds() -> dict:
    """HOOK camp_chests.kinds and every_kind: {kind of camp: how many men}. {} without the switch."""
    return {KINDS[word][0]: KINDS[word][1] for word in words() if word in KINDS}


def more(name: str, rows: list | None) -> list | None:
    """HOOK camp_chests: the layouts of this kind of camp with ours behind them; without the switch the same object."""
    ours = [one for word in words() if LAYOUTS[word][0] == name for one in LAYOUTS[word][1]]
    return [*(rows or ()), *ours] if ours else rows
