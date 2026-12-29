"""How many men a hideout or a stronghold has (27 December 2026, the owner's bug 54: "only 3 bandits at every outpost and outside"). Used
with ALTA_HIDEOUTS (hideouts.py, townsfolk.py, bounty.py); without it their old numbers stay.

WHY IT WAS 3 NEARLY EVERYWHERE. MEASURED (all 300 places of world 622 with the owner's switches): of the 21 hideouts of danger 1 that are no
Primitive ones 14 had three men and 7 two, and nearly every small stronghold had 5 to 7. Two mistakes:
  * the server took the "Visitor" numbers (2 to 3, 6, 20) for EVERY place where the danger is 1. READ: only the Primitive places are made
    from the Visitor recipes. Danger 1 says WHO stands anywhere (DR_CombatPoi: Enemy_Visitor), not how many
  * a stronghold got no more men than the game's lists name spots there (5 to 14 in a small one). READ, DR_NavGraphNode state 75: men who
    come at one node stand anywhere within 30 m of it, 2 m apart, so several share a node

READ, DR_CombatPoi actions 84 to 86, in this order, the last that is there counts: SpawnCount of the place's recipe (DCR_POIM_*,
DCR_POI_*_Visitor and _Bandit in all_DCR.txt), its SpawnCountByTier, then OverrideSpawnCount and OverrideSpawnCountByTier of the layout
(emulator_out/swarm6/chests/creation.txt). Snipers (SpecialSpawns, STUI_DataPicker_Tiered_Sniper: danger 4 and 5 only) are part of that number.
OURS: the game throws the dice each time a place wakes up; here the number of a place is the same in every run (from the world's number), for
its dead are saved by their spot. NOT MADE: OverspawnFactor, the second helping of men that comes during a fight in the big places.

WHICH RECIPE A PLACE HAS. READ 28 December 2026, for every kind anew: each place kind has one file in the game's container,
POIM_<kind>_CreationData (hideouts), POI_<SML|MED|LRG>_<...>_<kind>_CreationData (strongholds) or POIS_<kind>_CreationData, and the import
list of that file names exactly one recipe (read with emulator_out/recovered/tools/utoc_read.py, Package.imported_packages; creation.txt
prints the file's own numbers but not this name). All 95 kinds of hideouts and strongholds:
  * DCR_POIM_Visitor, DCR_POI_SML_Visitor, DCR_POI_MED_Visitor: the 14 kinds whose name begins with Primitive, and no other
  * DCR_POIM_Hybrid: the 11 kinds in HYBRID. Barn, FishingHovel and Stable were missing there until 28 December: 2 to 5 at danger 1
  * DCR_POIM_Bandit: the other 27 hideouts, GeneralStore, MoonshineShack and Stockpile among them: 2 to 5 at every danger. The two sources
    do not agree on the label of these three. READ, creation.txt: it prints GameLabels CanSpawnVisitors for them, as for all 11 Hybrid
    kinds. READ, the import lists: they name STUI_POIGameLabel_NonStarterZone for these three and for Barn, FishingHovel and Stable, and
    STUI_POIGameLabel_CanSpawnVisitors only for the other 8 Hybrid kinds and the 14 Primitive ones. NOT KNOWN which of the two is right.
    Nothing here hangs on it: the number of men comes from the recipe, and DR_CombatPoi does not name this label
  * DCR_POI_SML_Bandit, DCR_POI_MED_Bandit, DCR_POI_LRG_Bandit: the other 19, 16 and 8 strongholds, each of the size the server has for it
  * DCR_POIM_Special_Safehouse (20 to 25): Discovery_GangSafehouse. No such place is in the world's list here, so nobody is made by it
The numbers of the recipes: all_DCR.txt lines 48577 to 49083 (SpawnCount, SpawnCountByTier). tests/test_place_men.py names every kind."""
from __future__ import annotations

import random

from .. import switches

VISITOR = {"micro": (2, 3), "small": (6, 6), "medium": (20, 20), "large": (20, 20)}        # READ; no large place has this recipe
BANDIT = {"micro": (2, 5), "small": (12, 12), "medium": (25, 25), "large": (50, 50)}      # READ
# READ: DCR_POIM_Hybrid, 2 to 5, but 2 to 3 where the danger is 1 (its SpawnCountByTier, STUI_ETier_1). READ: these 11 files name it
HYBRID = ("Barn", "CaveA", "FishingHovel", "GraveyardA", "GraveyardB", "ShipwreckA", "ShipwreckB", "ShipwreckC", "SpanishRuinsA", "SpanishRuinsB",
          "Stable")
HYBRID_EASY = 2, 3
OWN = {**dict.fromkeys(("Chalet", "FlouringMill", "GrainElevator", "Hotel", "MachineShop"), (14, 14)),                    # READ
       **dict.fromkeys(("Hospital", "Mansion"), (16, 16)), **dict.fromkeys(("FishingHut", "FishingOutfitter", "PoultryHouse"), (8, 8)),
       **dict.fromkeys(("Distillery", "HillTown", "Presidio", "RailYard", "SpanishVillage", "WesternTown"), (30, 30)),
       **dict.fromkeys(("MiningComplex", "PortTown", "Prison"), (55, 55)), "Manor": (4, 6), "MilitaryTower": (4, 6),
       "Discovery_GangSafehouse": (20, 25)}              # READ: its recipe's own SpawnCount; not in the world's list here
OWN_BY_TIER = {("Manor", 2): (3, 5), ("MilitaryTower", 2): (3, 5)}                                                        # READ
SNIPERS = {"micro": (1, 1), "small": (1, 2), "medium": (3, 5), "large": (6, 8)}                                           # READ
OWN_SNIPERS = {**dict.fromkeys(("Asistencia", "SpanishCasa"), (0, 0)),                                                    # READ
               **dict.fromkeys(("Chalet", "FlouringMill", "GrainElevator", "Hospital", "Hotel", "MachineShop", "Mansion"), (2, 3)),
               **dict.fromkeys(("HillTown", "Presidio", "SpanishVillage"), (6, 8)),
               **dict.fromkeys(("MilitaryFort", "MiningComplex", "OilWorks", "PortTown"), (8, 10)), "Prison": (10, 12)}
SNIPERS_FROM = 4                                         # READ: the danger


def _tier(place) -> int:
    from . import outlanders                             # ALTA_OUTLANDER_PLACES: their own places count as danger 1; else place.tier
    return outlanders.tier(place) or 1


def _visitors(kind: str) -> bool:
    from .outlanders import THEIRS
    return kind.startswith(THEIRS)


def reach(kind: str, size: str, tier: int) -> tuple:
    """(fewest, most) men of such a place, the snipers among them."""
    if (kind, tier) in OWN_BY_TIER:
        return OWN_BY_TIER[kind, tier]
    if kind in OWN:
        return OWN[kind]
    if _visitors(kind):
        return VISITOR[size]
    return HYBRID_EASY if kind in HYBRID and tier == 1 else BANDIT[size]


def many(place, size: str) -> int:
    seed = switches.text("ALTA_WORLD_SEED") or "622"
    return random.Random(f"{seed} men {place.key}").randint(*reach(place.kind, size, _tier(place)))


def snipers(place, size: str, spots: int) -> int:
    """How many of them are snipers; never more than there are spots for one."""
    if _tier(place) < SNIPERS_FROM or _visitors(place.kind):
        return 0
    seed = switches.text("ALTA_WORLD_SEED") or "622"
    return min(spots, random.Random(f"{seed} snipers {place.key}").randint(*OWN_SNIPERS.get(place.kind, SNIPERS[size])))
