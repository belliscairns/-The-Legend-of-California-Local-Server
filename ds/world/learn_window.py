"""The crafting window shows what is known: the game is told which recipes are learned and the company's tier.
ALTA_LEARN_WINDOW=known, with ALTA_LEARN=1 or =open. Off without it: with_parts gives back the list it was given.

Why. READ, reader/DR_Component_CraftingManager.txt action [44] (emulator_out/swarm4/game-side/reader/out/): the window works out
by itself whether a recipe is known. One that is learned: is it among the keys of
crafter.IProgression.Data.CraftingManager.IRecipeManager.UnlockedRecipes? Any other one: is crafter.IProgression.Data.Tier at least
the recipe's tier? The body handed out no IProgression at all, so for the window nothing was ever learned and the tier was none:
of the 23 recipes of the hand window only those without a tier could be picked, whatever the server knew.

What is sent, three scripts more on the player's body (Simulated, like the body's others):
  1858 DR_Component_ProgressionRedirector_Party   no variables; bit 1 hands IProgression out. READ: its tier is Self().ITier.Tier,
       its CraftingManager and RecipeManager are Self(), so all three stand on one thing
  1489 DR_Component_RecipeManager                 variable 0 UnlockedRecipes = {recipe: {quality: true}}; bit 2 hands it out
  2    DR_Component_Tier                          variables 0 and 1 the tier; bit 2 hands it out
Beside each "Implement Out" the first bit of the "Implement in" it hangs on is sent, never the further bits of one: they are
links that come from outside, and they crash the game (READ, challenge_list.py).

OURS: in the game the body has the redirector for players (1436), which points at the party's own entity, and the party has these three.
This server has no party entity in a normal game, so the body stands for its party. Only the recipes of the window's own list
(windows.HAND_RECIPES) that are marked "learned" are sent, not all that are known: nothing else asks for them.
OURS: the tier that is told is the company's, or the highest one that the window's known recipes need when that is more: a
company that keeps everything (learning.is_open) must not read "locked" at what it can make.

The map in the map: its box has the number 31, a map with assets as keys (READ 148eb4b70, step6/p2map: 24 types, each plain, list,
optional, map; the asset is 28). A map is too big for the box (80 bytes in one of 24), so it stands behind a pointer with its type,
as a struct does (inventory.AnyValue). Written straight into the box it crashed the game at the join (SEEN, run 20261224-120700)."""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.learn_window")

SWITCH = "ALTA_LEARN_WINDOW"
PROGRESSION, RECIPES, TIER = 1858, 1489, 2
ON_BODY = {PROGRESSION: 1930, RECIPES: 1931, TIER: 1932}  # instance numbers (buffs.py has 1920 to 1922, the tips begin at 2000)
OUT = {PROGRESSION: 1 << 0 | 1 << 1, RECIPES: 1 << 0 | 1 << 2, TIER: 1 << 0 | 1 << 2}
CRAFTER = 356                                            # the window's script: without it nobody asks
UNLOCKED, BASE_TIER, NOW_TIER = 0, 0, 1
COMMON = 94                                              # STUI_EQuality_Common
TIERS = {1: 178, 2: 107, 3: 227, 4: 344}                 # STUI_ETier_1 to 4
BOX_BOOL, BOX_ASSET_MAP = 0, 31
ASSET_MAP_WRAPPER = 0x07E64B94                          # TWrapper<TDSMap<FDSAsset>>, READ in the running game (type_ids_live.py, run 121039)
MAP, STRUCT = "14d434300", "14d394fa0"
SHAPES = {PROGRESSION: (0, 2, {}), RECIPES: (3, 5, {UNLOCKED: (80, MAP)}), TIER: (3, 3, {BASE_TIER: (8, STRUCT), NOW_TIER: (8, STRUCT)})}
ROOM = 3200                                              # bits of the body's data (MEASURED, the test: with all eight learned recipes)
_fit: list = []
_now = None                                              # the Known of the newest join


def on() -> bool:
    from . import learning
    return switches.text(SWITCH).strip().lower() == "known" and learning.enabled()


def fits() -> str:
    """"" when the recorded layouts are those above; a value of another kind than the game expects crashes it."""
    if not _fit:
        from . import party_frame
        _fit.append(party_frame.differs(SHAPES))
    return _fit[0]


class MapBox:
    """A map value that is itself a map with assets as keys: number 31, then the pointer's type, then the map."""

    def __init__(self, value) -> None:
        self.value = value

    def write_delta(self, p) -> int:
        from .inventory import TAG_REF, TAG_VRNT, Asker, _write_count_delta
        q = Asker(p)
        q.yes(TAG_VRNT)
        _write_count_delta(p, BOX_ASSET_MAP)
        q.yes()
        q.yes(TAG_REF)
        p.write_bit(1)                                   # there is a type
        p.write_bits(ASSET_MAP_WRAPPER, 32)
        q.value(self.value)
        return q.noes


class Known:
    def __init__(self, learning_part) -> None:
        self.part = learning_part

    def learned(self) -> list:
        """The NetIds of the window's recipes that need learning and can be made."""
        from . import station_window
        rows = {r.get("id"): (k, r) for k, r in self.part.recipes().items()}
        return [n for n in station_window.asked() if n in rows and rows[n][1].get("learned") and self.part.known(rows[n][0])]

    def tier(self) -> int:
        from . import station_window                     # ALTA_STATION_WINDOW: the list of a station while its window is used
        asked = station_window.asked()
        needed = [int(r.get("tier") or 0) for k, r in self.part.recipes().items()
                  if r.get("id") in asked and not r.get("learned") and self.part.known(k)]
        return max(1, min(4, max([self.part.tier() or 1, *needed])))

    def parts(self) -> list:
        """[(instance number, script, state)]."""
        from . import party_frame
        from .challenge_list import AssetMap, Box, Flag
        from .inventory import AssetRef
        tier = AssetRef(TIERS[self.tier()])
        known = {n: MapBox(AssetMap({COMMON: Box(BOX_BOOL, Flag(True))})) for n in self.learned()}
        values = {PROGRESSION: {}, RECIPES: {UNLOCKED: AssetMap(known)} if known else {}, TIER: {BASE_TIER: tier, NOW_TIER: tier}}
        return [(ON_BODY[n], n, dict(party_frame.shape_of(n), branch_value=OUT[n], var_values=values[n]))
                for n in (PROGRESSION, RECIPES, TIER)]


def joined(server) -> "Known | None":
    """Once for each join, after progression.from_env. HOOK: ds/server.py, _join_windows. Never raises."""
    global _now
    _now = None
    if not on():
        return None
    try:
        from . import events, learning
        part = learning.now()
        if part is None:
            return None
        why = fits()
        if why:
            log.warning("[LEARN] %s=known is left out: %s", SWITCH, why)
            return None
        _now = Known(part)
        world, changed = getattr(server, "world", None), getattr(getattr(server, "panels", None), "_changed", None)
        if getattr(world, "room_bits", None) is not None:
            world.room_bits -= ROOM                      # the body was measured without these
        if callable(changed):
            events.listen(lambda what, facts: changed(), "tier")     # a new tier opens recipes; learning says so itself
            changed()                                    # the body's scripts were made before this: they go again
        log.info("[LEARN] the crafting window is told: tier %d, learned %d of its recipes", _now.tier(), len(_now.learned()))
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[LEARN] %s is left out: %s: %s", SWITCH, type(ex).__name__, ex)
        _now = None
    return _now


def with_parts(instances: list) -> list:
    """The body's script instances with the three among them; the same list without the switch, before `joined`, or when the
    window's script is not there. HOOK: ds/server.py, wire_instances. Never raises."""
    if _now is None or not on():
        return instances
    try:
        have = {row[1] for row in instances}
        if CRAFTER not in have or have & set(ON_BODY):
            return instances
        return sorted([*instances, *_now.parts()], key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001
        log.error("[LEARN] what is known could not be written: %s: %s", type(ex).__name__, ex)
        return instances
