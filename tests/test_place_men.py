"""How many men a hideout or a stronghold has (ds/world/place_men.py; bug 54, "only 3 bandits at every outpost"). Offline.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_place_men.py [names]"""
import math
import os
import sys
from collections import Counter
from types import SimpleNamespace as N

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import bounty, hideouts, outlanders, outposts, place_men as M, settlement_ground, townsfolk      # noqa: E402
from tests.support import env, run                                                                             # noqa: E402

ON = dict(ALTA_HIDEOUTS="1", ALTA_TOWNSFOLK="1", ALTA_OUTPOSTS="1", ALTA_OUTLANDER_PLACES="1", ALTA_BANDITS="1", ALTA_BANDITS_FIGHT="1",
          ALTA_PLACE_WALLS="1", ALTA_PLACE_GROUND="1", ALTA_GROUND_SPOTS="1", ALTA_TRUE_GROUND="1", ALTA_GUARDS_DOWN="half")


# READ 28 December 2026, every kind: the one recipe that the import list of the kind's own file in the game's container names
# (POIM_<kind>_CreationData, POI_<SML|MED|LRG>_<...>_<kind>_CreationData, POIS_<kind>_CreationData), with the recipe's size and its
# SpawnCount (all_DCR.txt lines 48577 to 49083). recipe: (size, (fewest, most), the kinds)
RECIPES = {
    "DCR_POIM_Hybrid": ("micro", (2, 5), "Barn CaveA FishingHovel GraveyardA GraveyardB ShipwreckA ShipwreckB ShipwreckC SpanishRuinsA SpanishRuinsB"
                        " Stable"),
    "DCR_POIM_Visitor": ("micro", (2, 3), "PrimitiveCantine PrimitiveChalet PrimitiveDockA PrimitiveFishingCabin PrimitiveHouseA PrimitiveHouseB"
                         " PrimitiveLandingA PrimitiveLongHouseA"),
    "DCR_POIM_Bandit": ("micro", (2, 5), "ConstructionHouseA CottageA CottageB CottageC Firehouse GeneralStore LookoutTower Manor MilitaryTower"
                        " MoonshineShack OilWell PostOffice Saloon SpanishCantina SpanishChapel SpanishHouseA SpanishHouseB SpanishHouseC SpanishJail"
                        " Stockpile TrainStationA WesternChapel WesternHouseA WesternHouseB WesternHouseC WesternHouseD WesternJail"),
    "DCR_POI_SML_Visitor": ("small", (6, 6), "PrimitiveCaveCamp PrimitiveFishingCamp PrimitiveMiningCamp PrimitiveTrainingCamp PrimitiveTrapperCamp"),
    "DCR_POI_SML_Bandit": ("small", (12, 12), "AbandonedMine Asistencia Chalet CoastalBattery Farmhouse FishingHut FishingOutfitter FlouringMill"
                           " GrainElevator Hospital Hotel Lighthouse MachineShop Mansion MonumentWorks PoultryHouse RailwayOffice SpanishCasa"
                           " SpanishDepot"),
    "DCR_POI_MED_Visitor": ("medium", (20, 20), "PrimitiveFort"),
    "DCR_POI_MED_Bandit": ("medium", (25, 25), "Boomtown Distillery FishingVillage GhostTown Hacienda HillTown LightStation LumberYard Mission"
                           " Observatory Presidio Quarry RailYard SpanishVillage Vineyard WesternTown"),
    "DCR_POI_LRG_Bandit": ("large", (50, 50), "Battlefield MilitaryFort MiningComplex OilWorks PortTown Prison Resort Shipyard"),
    "DCR_POIM_Special_Safehouse": ("micro", (20, 25), "Discovery_GangSafehouse"),
}
BY_TIER = {"DCR_POIM_Hybrid": {1: (2, 3)}}               # READ: SpawnCountByTier; no other of these recipes has one
# READ 28 December 2026, emulator_out/swarm6/chests/creation.txt (110 rows, one per <...>_<kind>_CreationData file): every row that has an
# OverrideSpawnCount (21 rows; Min, Max) and every row that has an OverrideSpawnCountByTier (2 rows, both for STUI_ETier_2). No other row has one
OWN = {"Chalet": (14, 14), "Distillery": (30, 30), "FishingHut": (8, 8), "FishingOutfitter": (8, 8), "FlouringMill": (14, 14),
       "GrainElevator": (14, 14), "HillTown": (30, 30), "Hospital": (16, 16), "Hotel": (14, 14), "MachineShop": (14, 14), "Mansion": (16, 16),
       "MiningComplex": (55, 55), "PortTown": (55, 55), "PoultryHouse": (8, 8), "Presidio": (30, 30), "Prison": (55, 55), "RailYard": (30, 30),
       "SpanishVillage": (30, 30), "WesternTown": (30, 30), "Manor": (4, 6), "MilitaryTower": (4, 6)}
OWN_BY_TIER = {("Manor", 2): (3, 5), ("MilitaryTower", 2): (3, 5)}
SAFEHOUSE = "Discovery_GangSafehouse"                    # the server keeps its recipe's number in M.OWN; creation.txt has no number for it


def size(kind):
    return townsfolk.layouts()[kind].get("size", "micro")


def places(tier=None, kinds=None):
    """The hideouts and strongholds of world 622; `tier`: the danger they all get."""
    return [N(kind=k, key=f"{k}@{int(x)},{int(y)}", name=k, at=(x, y, z), yaw=yaw, source="read", what="town", tier=tier or 1, reach=0.0)
            for k, rows in outposts.table()["points"].items() if k in townsfolk.layouts() and size(k) in M.BANDIT and (kinds is None or k in kinds)
            and not k.startswith("Outpost") for x, y, z, yaw, *_ in rows]


def guards(place):
    return [p for p in townsfolk.posts_of(place) if p.what == "guard"]


def test_the_games_numbers():
    """READ in the recipes: the danger 1 makes no small numbers. Only the Primitive places have them, and at danger 1 the Hybrid ones."""
    for kind, tier, want in (("CottageC", 1, (2, 5)), ("GeneralStore", 1, (2, 5)), ("PrimitiveHouseA", 1, (2, 3)), ("CaveA", 1, (2, 3)), ("CaveA", 3, (2, 5)),
                             ("Barn", 1, (2, 3)), ("Barn", 2, (2, 5)), ("FishingHovel", 1, (2, 3)), ("Stable", 1, (2, 3)), ("Stable", 4, (2, 5)),
                             ("Discovery_GangSafehouse", 1, (20, 25)),
                             ("Manor", 3, (4, 6)), ("Manor", 2, (3, 5)), ("Lighthouse", 1, (12, 12)), ("PrimitiveFishingCamp", 1, (6, 6)),
                             ("Hotel", 2, (14, 14)), ("FishingHut", 1, (8, 8)), ("PrimitiveFort", 1, (20, 20)), ("LumberYard", 1, (25, 25)),
                             ("HillTown", 4, (30, 30)), ("OilWorks", 4, (50, 50)), ("Prison", 4, (55, 55))):
        assert M.reach(kind, size(kind), tier) == want, (kind, tier, M.reach(kind, size(kind), tier))
    named = {*M.HYBRID, *M.OWN, *M.OWN_SNIPERS, *(k for k, _ in M.OWN_BY_TIER)}
    assert named <= set(townsfolk.layouts()), named - set(townsfolk.layouts())


def test_every_kind_has_its_recipe():
    """Every kind of hideout and stronghold, at every danger: the number of the recipe that its own file names, or the file's own number.
    Barn, FishingHovel and Stable were not in the Hybrid list and had 2 to 5 at danger 1. The files' own numbers are held against the
    ones written above (OWN, OWN_BY_TIER), not against the server's: a wrong or new row in place_men.py fails here."""
    recipe_of = {kind: recipe for recipe, (_, _, kinds) in RECIPES.items() for kind in kinds.split()}
    assert len(OWN) == 21 and len(OWN_BY_TIER) == 2
    assert {k: v for k, v in M.OWN.items() if k != SAFEHOUSE} == OWN, set(M.OWN.items()) ^ set(OWN.items())
    assert M.OWN[SAFEHOUSE] == RECIPES["DCR_POIM_Special_Safehouse"][1] and M.OWN_BY_TIER == OWN_BY_TIER, (M.OWN[SAFEHOUSE], M.OWN_BY_TIER)
    assert sum(len(kinds.split()) for _, _, kinds in RECIPES.values()) == len(recipe_of) == 96, "a kind twice"
    ours = {k for k in townsfolk.layouts() if size(k) in M.BANDIT and not k.startswith("Outpost")}
    assert ours == set(recipe_of), ours ^ set(recipe_of)
    assert sorted(M.HYBRID) == RECIPES["DCR_POIM_Hybrid"][2].split() and len(M.HYBRID) == 11, M.HYBRID
    assert {k for k in recipe_of if k.startswith(outlanders.THEIRS)} == {k for k, r in recipe_of.items() if r.endswith("_Visitor")}
    for kind, recipe in recipe_of.items():
        big, count, _ = RECIPES[recipe]
        assert size(kind) == big, (kind, size(kind), big)
        for tier in (1, 2, 3, 4, 5):
            own = OWN_BY_TIER.get((kind, tier), OWN.get(kind))                   # the file's own number comes last (DR_CombatPoi 84 to 86)
            want = own or BY_TIER.get(recipe, {}).get(tier, count)
            assert M.reach(kind, big, tier) == want, (kind, tier, M.reach(kind, big, tier), want)


def test_hybrid_places_of_danger_one():
    """The men who really stand there: 2 or 3 at danger 1 at all 11 kinds (a FishingHovel of the owner's world had 5), 2 to 5 above it."""
    hybrid = RECIPES["DCR_POIM_Hybrid"][2].split()       # the game's list, not the server's
    with env(**ON):
        easy = {kind: [] for kind in hybrid}
        for place in places(1, hybrid):
            easy[place.kind].append(len(guards(place)))
        print("   at danger 1:", {k: sorted(set(v)) for k, v in sorted(easy.items())})
        assert all(v and all(2 <= n <= 3 for n in v) for v in easy.values()), easy
        hard = Counter(len(guards(p)) for p in places(3, hybrid) if not outlanders.home(p))
        assert set(hard) == {2, 3, 4, 5}, hard


def test_not_three_everywhere():
    """The owner's hideouts of danger 1: 2, 3, 4 and 5 men, not 14 of 21 with three."""
    with env(**ON):
        seen = Counter(len(guards(p)) for p in places(1) if size(p.kind) == "micro" and p.kind not in M.HYBRID and p.kind not in M.OWN
                       and not outlanders.home(p))
        print("   men in the hideouts:", dict(sorted(seen.items())))
        assert set(seen) == {2, 3, 4, 5} and max(seen.values()) < 0.4 * sum(seen.values()), seen


def test_a_stronghold_has_its_men():
    """As many as the game says, also where it names fewer spots; they stand where one can walk, not in each other, near the place."""
    kinds = ("Lighthouse", "Farmhouse", "Hotel", "Hospital", "LumberYard", "PrimitiveFishingCamp", "FishingHut")
    with env(**ON):
        land = settlement_ground.ground()
        for place in places(1, kinds):
            men, own = guards(place), sum(len(townsfolk.layouts()[place.kind].get(w, ())) for w in ("posts", "nodes", "patrol"))
            assert len(men) == M.reach(place.kind, size(place.kind), 1)[1] == bounty.men(place, townsfolk.layouts()[place.kind]), (place.key, len(men))
            for n, man in enumerate(men[own:], own):
                assert all(math.dist(man.at[:2], other.at[:2]) >= hideouts.APART - 1 for other in men[:n]), place.key
                assert math.dist(man.at[:2], place.at[:2]) < 9_000
            walks = sum(land.usable(*man.at[:2]) for man in men[own:])
            assert walks >= 0.8 * len(men[own:]), (place.key, walks, len(men[own:]))


def test_snipers_are_part_of_them():
    """READ: SpecialSpawns are taken off the number. It had one on every spot: 67 men at the Port Town."""
    with env(**ON):
        for kind, few, many in (("PortTown", 8, 10), ("Prison", 10, 12), ("LumberYard", 3, 5), ("Lighthouse", 1, 2), ("Asistencia", 0, 0)):
            place = next(iter(places(4, (kind,))))
            men = guards(place)
            snipers = [p for p in men if p.key == "bandit_sniper_t4"]
            assert few <= len(snipers) <= many and len({p.at for p in snipers}) == len(snipers), (kind, len(snipers))
            assert len(men) == M.reach(kind, size(kind), 4)[1], (kind, len(men))
            assert not [p for p in guards(next(iter(places(3, (kind,))))) if "sniper" in p.key]


def test_a_small_stronghold_says_that_all_are_dead():
    """With 12 or 14 men as with 5. The larger ones never said it."""
    with env(**ON):
        said = {}
        for place in places(1, ("CottageA", "PrimitiveFishingCamp", "Farmhouse", "Hotel", "LumberYard")):
            if place.kind in said:
                continue
            men, told = guards(place), []
            folk = N(posts={place.key: men}, outposts=N(places=[place]), say=told.append)
            for n, man in enumerate(men, 1):
                man.number, man.gone, man.not_before = None, 1, 1_800.0
                hideouts.killed(folk, man, 0.0)
                assert not told or n == len(men), "not before the last"
            said[place.kind] = len(told)
        assert said == {"CottageA": 1, "PrimitiveFishingCamp": 1, "Farmhouse": 1, "Hotel": 1, "LumberYard": 0}, said


def test_they_are_there_at_once():
    """The whole server with every start file the owner plays with, and the room of its messages: the Frontier Lumber Co. had 18 men in all.
    The 8 files in run_server.bat's order (round2 calls never_sent on its last line; swarm17 comes last)."""
    from pathlib import Path
    from tests.test_doors import StartFilesRoom, start_file
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    here = Path(__file__).resolve().parents[1] / "switches"
    owner = {k: v for word in ("base", "swarm13", "swarm14", "swarm15", "round2", "never_sent", "playtest", "swarm17")
             for k, v in start_file(here / f"{word}_switches.bat").items() if "%" not in v}
    with StartFilesRoom(), Clock() as clock:
        v = One("", clock, **{**owner, "ALTA_SPAWNS": ""}).join(seconds=3.0)
        world = v.world
        world.health.current = world.health.maximum = 1e9
        place = next(p for p in world.townsfolk.outposts.places if p.kind == "LumberYard")
        v.play((place.at[0] + 1_500, place.at[1], place.at[2] + 100), 12.0)
        men = [p for p in world.townsfolk.posts[place.key] if p.what == "guard"]
        shown = sum(p.number is not None for p in men)
        print(f"   {shown} of {len(men)} men at once, {len(world.things)} things")
        assert len(men) == 25 and shown >= 20 and not v.s.world_errors
        v.game.leave()


def test_the_same_men_in_every_run():
    with env(**ON):
        for place in places(1, ("CottageC", "Hotel")):
            assert [(p.key, p.at, p.yaw) for p in guards(place)] == [(p.key, p.at, p.yaw) for p in guards(place)]


def test_off_the_old_numbers():
    with env(**{**ON, "ALTA_HIDEOUTS": "0"}):
        (place, *_), (port, *_) = places(1, ("Lighthouse",)), places(4, ("PortTown",))
        assert len(guards(place)) == 6 and len(guards(port)) == 45 + 22


if __name__ == "__main__":
    run(globals())
