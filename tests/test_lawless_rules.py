"""The rules of ALTA_LAWLESS_RULES (ds/world/lawless.py says where each was read). Offline: no game.
Standalone: python tests/test_lawless_rules.py [part of a name]"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ds.world import building as B, chat, equipment, gameplay, inventory, lawless as X, lawless_marks as M, loot  # noqa: E402
from ds.world import red_texts, tent, use_items as U  # noqa: E402
from ds.world.placing import Pose  # noqa: E402
from tests import test_bunker as TB, test_lost_gear as T  # noqa: E402
from tests.test_build_menu import Flat  # noqa: E402
from tests.test_lawless_marks import Said, give, ok, on, slot_of, wild  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

ALL = "bunker,satchel,chest,words"


def test_the_words_of_the_switch():
    with on(**{X.RULES: ""}):
        assert not any(X.rule(w) for w in X.RULE_WORDS)
    with on(**{X.RULES: "satchel, Chest"}):
        assert [w for w in X.RULE_WORDS if X.rule(w)] == ["satchel", "chest"]
    for one in ("1", "all"):
        with on(**{X.RULES: one}):
            assert all(X.rule(w) for w in X.RULE_WORDS)


def _bunker(rules):
    """The bunker's place is made lawless by force, while the player is in the fight. -> is the place lawless, is the player."""
    with Started(**{**TB.ON, "ALTA_LAWLESS": "1", X.RULES: rules}) as g:
        TB.safe(g)
        b = TB.here(g)
        X.force("test", b.middle, 60_000.0)
        TB.go(g, b.middle, X.ENTER + 2.0)
        away = (b.middle[0] + 20_000.0, b.middle[1], b.middle[2])
        assert X.at(away), "the land around it stays lawless"
        out = X.at(b.middle), X.active()
        if rules:
            b.stage = 0                                  # the mission is over: ordinary land again
            assert X.at(b.middle)
        return out


def test_nobody_is_lawless_at_the_bunker():
    assert _bunker(ALL) == (False, False)


def test_the_bunker_without_the_word():
    assert _bunker("") == (True, True)


def test_a_tent_and_a_ranch_may_stand_in_lawless_land():
    """READ RequireFindValidLandClaim: the game has a sentence against it, but InPvPZone is never set and never asked in this build."""
    with on(ALTA_TENT="0", ALTA_LAND_CLAIM="0", ALTA_CLAIM_RULES="0", **{X.RULES: ALL}) as g:
        wild(g)
        p = g.server.trade.placing
        x, y, z = g.server.world.player.position
        p.land = Flat(z)
        for key in (tent.TENT, B.RANCH):
            assert p.spot(p.row(key), key=key) and p._spot_at(p.row(key), key, Pose((x + 300.0, y, z), 0.0))
        p.put_up(tent.TENT)
        assert tent.TENT in p.up.values()
        mid = p.building.claims()[0].place
        assert not X.at(mid) and X.at((mid[0] + 5_000.0, mid[1])), "READ DR_LandClaimOwner: one's own claim is safe, the land round it is not"


def _satchel(rules, at_home):
    """-> what falls at a death in lawless land. `at_home`: the satchel came from outside, so it is the player's own."""
    gameplay._last = None                                # what the test before wore is not this one's
    gameplay._kept.clear()
    with on(**{X.RULES: rules}) as g:
        s, worn = g.server, equipment.now()
        if at_home:
            give(g, X.SATCHEL)
            wild(g)
        else:
            wild(g)
            give(g, X.SATCHEL)
        worn.equip(slot_of(g, X.SATCHEL))
        give(g, "coal", 3), give(g, X.TOKEN, 2)
        pouch = next(iter(worn.pouches.values()))
        pouch.slots[0] = s.world.bag.slots.pop(slot_of(g, "coal"))
        assert not pouch.accepts(X.TOKEN), "READ: no Contraband in it"
        T.die(g)
        fell = [(h[0], h[1]) for h in s.lost_gear.rows[-1]["holds"]]
        ok(g)
        assert X.TOKEN in dict(fell)
        kept = sum(row[2] for one in worn.pouches.values() for row in one.slots.values() if row[1] == "coal")
        assert kept + sum(n for k, n in fell if k == "coal") == 3, ("nothing is lost or doubled", kept, fell)
        return dict(fell)


def test_a_satchel_of_ones_own_keeps_what_is_in_it():
    fell = _satchel(ALL, True)
    assert "coal" not in fell and X.SATCHEL not in fell, fell


def test_a_lawless_satchel_falls_with_what_is_in_it():
    fell = _satchel(ALL, False)
    assert fell.get("coal") == 3 and fell.get(X.SATCHEL) == 1, fell


def test_a_lawless_satchel_without_the_word():
    fell = _satchel("bunker,chest,words", False)
    assert "coal" not in fell and X.SATCHEL not in fell, (fell, "as before: what still holds something does not come off")


def _tiers(rules):
    """The tiers that the two chests and a bottle are rolled with, where the land is of tier 2."""
    with on(ALTA_USE_ITEMS="1", **{X.RULES: rules}) as g:
        users, chests, real, seen = U.Users.__new__(U.Users), g.server.loot, loot.roll_full, []
        users.server, users.world, chests.tier_at = g.server, g.server.world, lambda place: 2
        loot.roll_full = lambda table, rng, tier=1, stats=None: seen.append(tier) or real(table, rng, tier, stats)
        try:
            for key in ("consumable_purchaseable_pv_p_chest", "consumable_randomized_fishing_chest", "fishing_recipe_in_a_bottle"):
                try:
                    users.do_loot(U.ITEMS[key], key)
                except ValueError:                       # empty this time: the dice were asked all the same
                    pass
        finally:
            loot.roll_full = real
        return seen


def test_two_chests_roll_at_their_own_tier():
    assert _tiers(ALL) == [4, 4, 2]
    assert _tiers("") == [2, 2, 2]


def test_contraband_in_a_third_of_the_marauders_chests():
    rng, n, found = random.Random(7), 3000, []
    row = U.ITEMS["consumable_purchaseable_pv_p_chest"]
    for _ in range(n):
        gifts, _extras = loot.merged(loot.roll_full(row.what, rng, row.tier))
        assert all(key in inventory.ITEMS for key in gifts), gifts
        if X.TOKEN in gifts:
            found.append(gifts[X.TOKEN])
    print(f"   {len(found)} of {n} chests, {min(found):g} to {max(found):g}")
    assert 0.30 < len(found) / n < 0.36 and min(found) == 5 and max(found) == 10


def test_the_games_words():
    text = M.NO_PLACE
    assert len(text) <= red_texts.LONGEST and red_texts.sentence(text) == text, text
    assert red_texts.words_for(text) is None and chat.hint_for(text) is None, "no row makes other words of it"
    for rules, words in ((ALL, M.NO_PLACE), ("", "Lawless things do not go into a weapon")):
        with on(**{X.RULES: rules}) as g, Said() as said:
            wild(g)
            give(g, "iron_ore", 6)
            assert M.no_use(g.server.world.bag.slots[slot_of(g, "iron_ore")][0], "a weapon") == words == said[-1]
            assert M.no_bag("iron_ore", 6) == said[-1] and ("horse" in said[-1]) is (not rules)
            assert M.no_bag("iron_ore", 7) == ""


if __name__ == "__main__":
    asked, bad = sys.argv[1:], 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not asked or any(part in name for part in asked)):
            try:
                test()
                print("ok", name, flush=True)
            except Exception:  # noqa: BLE001
                import traceback
                bad += 1
                print("FAILED", name, flush=True)
                traceback.print_exc()
    sys.exit(bool(bad))
