"""The world's words of ALTA_GAME_NUMBERS: each number as it was and as the game has it. Standalone: python tests/test_game_numbers_world.py"""
import math
import os
import random
import sys
from types import SimpleNamespace as Is
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import bunker, discovery, outpost_defence as D, settled as S, terrain, town_chests, townsfolk as T  # noqa: E402

TOWN = {"ALTA_OUTPOSTS": "1", "ALTA_TOWNSFOLK": "1", "ALTA_WORLD_SEED": "622"}


def words(text, **more):
    return patch.dict(os.environ, {"ALTA_GAME_NUMBERS": text, **more})


def edge(test, x, y):
    """How far east of a point the answer of `test` stays True."""
    return next(r for r in range(0, 30_000, 50) if not test(x + r, y))


# --- outpost defence -------------------------------------------------------------------------------------------------
def taken(men, text, player=True, seconds=1.0):
    fight = D.OutpostDefence.__new__(D.OutpostDefence)
    things = {n: Is(place=(100.0 * n, 0.0, 0.0)) for n in range(men)}
    fight.__dict__.update(taken=0.0, alone=0.0, left=200.0, next_wave=99.0, next_word=99.0, middle=(0.0, 0.0, 0.0), _warned=set(),
                          men=[Is(number=n) for n in things], world=Is(things=things),
                          hub=Is(standing=lambda: True, server=Is(combat=Is(dead=()))))
    fight._late = fight._send = fight._word = lambda *a: None
    with words(text):
        fight._fight(seconds, 0.0 if player else 5_000.0, 0.0)
    return round(fight.taken / D.SLOWLY, 6)


def test_defence_taking():
    assert [taken(n, "") for n in (1, 2, 3, 4)] == [0.0, 0.015, 0.04, 0.1], "by the bandits more than players"
    assert [taken(n, "defence_taking") for n in (1, 2, 3, 4)] == [0.0, 0.04, 0.1, 0.1], "by all bandits"
    for text in ("", "defence_taking"):                  # nobody defends: the same count both ways
        assert [taken(n, text, player=False) for n in (1, 2, 3)] == [0.015, 0.04, 0.1]


# --- the bunker ------------------------------------------------------------------------------------------------------
def test_bunker_taking():
    from tests import test_bunker as B
    for text, one, three in (("", 0.5, 0.5), ("bunker_taking", 0.075, 0.5)):
        for men, want in ((1, one), (3, three)):
            with B.Started(**{**B.ON, "ALTA_BUNKER_HOLD": "600", "ALTA_BANDITS_FIGHT": "0", "ALTA_BANDITS_WALK": "0", "ALTA_GAME_NUMBERS": text}) as g:
                B.safe(g)
                b = B.here(g)
                charge = b.charges[0]
                B.press(g, charge.number, bunker.SETS + 0.8)
                B.go(g, (b.middle[0] * 2 - charge.at[0], b.middle[1] * 2 - charge.at[1], b.middle[2]), 1.0)
                b._wave(charge)
                assert len(b.alive()) >= 3, len(b.alive())
                for n, t in enumerate(b.alive()):
                    off = 200.0 if n < men else 2_500.0
                    t.entity.position = (charge.at[0] + off, charge.at[1], charge.at[2])
                b.wave_in, charge.taken = 99.0, 0.0
                g.play(seconds=5.0)
                assert abs(charge.taken - want) <= 0.15 * want + 0.01, (text, men, charge.taken)


# --- settlements -----------------------------------------------------------------------------------------------------
def test_settlement_radius():
    with words("", **TOWN):
        old = S.wilds(terrain.land()).settled
    with words("settlement_radius", **TOWN):
        new = S.wilds(terrain.land()).settled
    from ds.world import outposts
    points, size = outposts.table()["points"], {k: row.get("size") for k, row in T.layouts().items()}
    every = [(row[0], row[1]) for rows in (*points.values(), *outposts.table()["outposts"].values()) for row in rows]
    want = {"micro": ((3_750, 5_000), (9_000, 8_000)), "small": ((5_000, 8_000), (10_000, 10_000)),
            "medium": ((10_625, 14_000), (14_500, 14_000)), "large": ((16_250, 18_000), (19_000, 18_000))}
    seen = set()
    for kind, rows in points.items():
        for x, y, *_ in rows:
            east = [p for p in every if p != (x, y) and p[0] > x - 25_000 and math.dist(p, (x + 10_000, y)) < 45_000]
            if size.get(kind) in seen or size.get(kind) not in want or east:
                continue
            seen.add(size[kind])
            animals, camps = want[size[kind]]
            for one, n in ((old, 0), (new, 1)):
                assert abs(edge(one.animals_stay_out, x, y) - animals[n]) <= 50, (kind, n, edge(one.animals_stay_out, x, y))
                assert abs(edge(one.no_camp, x, y) - camps[n]) <= 50, (kind, n, edge(one.no_camp, x, y))
    shop = S.Settled([(0.0, 0.0, S.OUTPOST)], S.KEEPS_OFF)
    assert edge(shop.animals_stay_out, 0.0, 0.0) == edge(S.Settled([(0.0, 0.0, S.OUTPOST)]).animals_stay_out, 0.0, 0.0) == 5_000, "outposts stay"
    print("  sizes looked at in the world itself:", sorted(seen))
    for name, (animals, camps) in want.items():          # and each size alone
        for one, n in ((S.Settled([(0.0, 0.0, S.RADIUS[name])]), 0), (S.Settled([(0.0, 0.0, town_chests.RADIUS[name])], S.KEEPS_OFF), 1)):
            assert abs(edge(one.animals_stay_out, 0.0, 0.0) - animals[n]) <= 50 and abs(edge(one.no_camp, 0.0, 0.0) - camps[n]) <= 50, name


def test_place_radius():
    kinds = ("Barn", "AbandonedMine", "WesternTown", "Prison")
    with words("place_radius", ALTA_DISCOVER="0"):
        assert [discovery.reach_more(k) for k in kinds] == [0.0] * 4, "nothing without ALTA_DISCOVER"
    with words("", ALTA_DISCOVER="1"):
        assert [discovery.reach_more(k) for k in kinds] == [1009.0, 3044.0, 5973.0, 10489.0]
    with words("place_radius", ALTA_DISCOVER="1"):
        assert [discovery.reach_more(k) for k in kinds] == [2000.0, 4000.0, 8000.0, 12000.0]
        assert discovery.reach_more("no such kind") == 0.0


# --- the dead of a settlement ----------------------------------------------------------------------------------------
def back_after(text, path, kind="AbandonedMine"):
    """A small settlement with two dead; `path`: [(seconds, how far the player is)]. -> the second in which both may stand there again."""
    folk = T.Townsfolk.__new__(T.Townsfolk)
    place = Is(key="a", kind=kind, at=(0.0, 0.0, 0.0), reach=3_000.0, name="A")
    dead = [Is(what="guard", number=None, gone=1, not_before=1_800.0 + n, at=(0.0, 0.0, 0.0), key="x", yaw=0.0) for n in range(2)]
    folk.__dict__.update(world=Is(things={}), outposts=Is(places=[place]), ground=None, posts={"a": dead}, said=set(), refills={})
    folk._look = lambda *a: None
    clock = 0.0
    with words(text), patch.object(T.random, "uniform", lambda low, high: high):
        for seconds, far in path:
            for _ in range(seconds):
                clock += 1.0
                folk.step(clock, far, 0.0)
                if all(p.not_before <= clock for p in dead):
                    return clock
    return None


def test_place_refill():
    away, near, between = 4_000 + 10_600, 4_000 + 5_000, 4_000 + 9_000
    assert back_after("", [(1_790, away)]) is None and back_after("", [(1_900, away)]) == 1_801, "1800 s each"
    assert back_after("place_refill", [(300, near)]) is None, "not while he is there"
    assert back_after("place_refill", [(1_900, near)]) == 1_801, "and the old way stays"
    assert back_after("place_refill", [(10, near), (300, away)]) == 130
    assert back_after("place_refill", [(10, near), (60, away), (100, near), (300, away)]) == 230, "the seconds stand still while he is there"
    assert back_after("place_refill", [(10, between), (300, between)]) is None, "75 to 105 m: he has not left"
    assert back_after("place_refill", [(10, away), (300, between)]) == 121, "once gone, he is not there again before 75 m"
    for kind in T.REFILL_OWN:                            # READ: these camps have their own time, 20 to 40 s
        assert T.layouts()[kind]["size"] == "small" and back_after("place_refill", [(10, near), (300, away)], kind) == 50, kind


# --- numbers of the wiki: money, pelts and mods by the danger -----------------------------------------------------------
def test_tier_money():
    from ds.world import game_numbers as N, loot
    table = "LootTable_Event_Reward_CaravanDefense"

    def span(tier, text):
        with words(text):
            got = [loot.roll(table, random.Random(n), tier)["currency_cash_dollars"] for n in range(400)]
        return min(got), max(got)
    assert [span(t, "") for t in (1, 4)] == [(50, 65), (50, 65)]
    assert [span(t, "tier_money") for t in (1, 2, 3, 4, 5)] == [(50, 65), (65, 84), (85, 110), (100, 130), (100, 130)]
    with words("tier_money"):
        assert N.by_tier([{"curve": "C_LootTable_Skinning_HQPelt_TierChanceIncrease", "use_tier": True}], 1) == 1.0, "another word"
        assert N.by_tier([{"curve": "C_JobReward_TierScaling_Gold", "use_tier": True}, {"stats": ["x"], "scalar": 3}], 4) == 1.0
        assert N.by_tier(None, 4) == 1.0


def test_tier_skins():
    from ds.world import gathering
    knife = {"Skinning_DropsHQPelt": 1, "Skinning_DropsSpecialtyPart": 1, "Skinning_DropsSpecialtyMeat": 1}

    def share(tier, text, table="LootTable_Skinning_Bear_SpecificHide", key="bear_pelt_hq", n=20_000):
        rng = random.Random(5)
        with words(text):
            return sum(key in gathering.roll(table, rng, tier, knife) for _ in range(n)) / n
    for tier in (1, 4):
        assert abs(share(tier, "") - 0.1) < 0.01
    for tier, wanted in ((1, 0.5 / 9.5), (2, 0.75 / 9.75), (3, 0.1), (4, 1.25 / 10.25)):
        assert abs(share(tier, "tier_skins") - wanted) < 0.008, (tier, wanted)
    fur = [share(t, "tier_skins", "LootTable_Skinning_Fox", "rare_fur") for t in (1, 4)]
    assert abs(fur[0] - 0.375) < 0.015 and abs(fur[1] - 0.55) < 0.015, fur       # the wiki: 38 and 55 of 100


def test_found_mods():
    from ds.world import fight_more, weapon_mods
    key, gun = "rifle_lever_action", "rifle_lever_action"

    def shares(text, slots, curve="default", n=4000):
        part = Is(world="w", on={}, _cache={})
        with words(text, ALTA_FIGHT="looted"), patch.object(weapon_mods, "_active", part), patch.object(weapon_mods, "slots_of", lambda *a: slots), \
                patch.object(weapon_mods, "_own", lambda e: None), patch.object(weapon_mods, "mods", lambda: {m: {} for m in "abcd"}), \
                patch.object(weapon_mods, "why_not", lambda g, have, m, own: m in have), patch.object(fight_more, "say_mods", lambda *a: None):
            random.seed(3)
            fight_more.random_mods("w", range(n), key, {"mods": curve})
        return [round(sum(len(part.on.get(e, ())) == k for e in range(n)) / n, 2) for k in range(4)]

    def near(got, wanted):
        assert all(abs(a - b) < 0.03 for a, b in zip(got, wanted)), (got, wanted)
    near(shares("", 3), (0.75, 0.25, 0, 0))
    near(shares("found_mods", 1), (0.55, 0.45, 0, 0))
    near(shares("found_mods", 2), (0.55, 0.20, 0.25, 0))
    near(shares("found_mods", 3), (0.55, 0.20, 0.175, 0.075))
    near(shares("found_mods", 3, "C_ItemMods_LinearAlwaysModRandomChance"), (0, 1 / 3, 1 / 3, 1 / 3))
    assert gun in weapon_mods.FITS


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
