"""What the third swarm repaired without a switch (25 December 2026), attacked with old and odd saved games.

The whole server with a stand-in game and a file in a throwaway folder. Standalone: `python tests/test_live_repairs.py`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.support import run  # noqa: E402
from tests.test_world_start import Clock, One  # noqa: E402 - clears every ALTA_ setting
from tests.test_world_save import MOD, PISTOL, bag, new_process, rewrite  # noqa: E402

ON = dict(ALTA_TRADE="1", ALTA_COMBAT="1", ALTA_AMMO="1", ALTA_EQUIPMENT="1", ALTA_PROGRESSION="1", ALTA_CHALLENGES="1", ALTA_JOBS="1",
          ALTA_MAIL="1", ALTA_REWARDS="1", ALTA_LEARN="1", ALTA_WEAPON_MODS="1", ALTA_WORLD_START="1", ALTA_SURVIVAL="1", ALTA_QUICK_SLOTS="1")


def _saved(name, clock, change):
    """A server whose file was changed after a first visit."""
    new_process()
    first = One(name, clock, **ON).join()
    first.leave()
    rewrite(first, change)
    return One(name, clock, **ON)


def test_a_tier_that_is_climbed_at_the_load_reaches_the_challenges_and_the_jobs():
    def seven_done(data):
        data["progression"]["parts"]["tiers"] = {"tier": 1, "done": {f"c{n}": 1 for n in range(7)}}
    with Clock() as clock:
        v = _saved("tier", clock, seven_done).join()
        for _ in range(3):
            assert (v.s.tiers.tier, v.s.challenges.tier, v.s.jobs.tier) == (2, 2, 2), (v.s.tiers.tier, v.s.challenges.tier, v.s.jobs.tier)
            v.leave()
            v.join()


def test_a_save_whose_tier_was_climbed_before_the_repair_is_mended_too():
    def apart(data):
        parts = data["progression"]["parts"]
        parts["tiers"] = {"tier": 3, "done": {}}
        parts["challenges"]["tier"], parts["jobs"]["tier"] = 1, 1
    with Clock() as clock:
        v = _saved("tier-old", clock, apart).join()
        assert (v.s.tiers.tier, v.s.challenges.tier, v.s.jobs.tier) == (3, 3, 3)
        v.leave()


def _all(v, key):
    return bag(v).get(key, 0) + sum(row[2] for row in v.s.keeper.rest.get("lost", []) if row[1] == key)


def test_a_gun_that_cannot_be_held_is_there_once_with_its_rounds():
    """Its switch (ALTA_WEAPON_MORE) is off in this visit."""
    def held(data):
        hands = data["players"]["1"]["hands"] if "1" in data["players"] else next(iter(data["players"].values()))["hands"]
        hands["slots"] = [[3, "powder_pistol", 1]] + [row for row in hands["slots"] if row[0] != 3]
        hands["held"], hands["loaded"] = 3, {**hands.get("loaded", {}), "3": "ammo_powder_tier1"}
    with Clock() as clock:
        v = _saved("unheld", clock, held).join()
        for _ in range(3):
            assert bag(v).get("powder_pistol") == 1 and 3 not in v.s.body_anim.slots, (bag(v), v.s.body_anim.slots)
            entity = next(e for e, key, _n in v.world.bag.slots.values() if key == "powder_pistol")
            assert v.s.body_anim.put_away.get(entity) == 1, v.s.body_anim.put_away
            assert v.s.body_anim._kind_away.get(entity) == "ammo_powder_tier1", v.s.body_anim._kind_away
            v.leave()
            v.join()


def test_the_same_with_a_full_backpack_loses_and_doubles_nothing():
    def full(data):
        player = next(iter(data["players"].values()))
        player["hands"]["slots"] = [[3, "powder_pistol", 1]] + [row for row in player["hands"]["slots"] if row[0] != 3]
        taken = {row[0] for row in player["bag"]}
        player["bag"] += [[n, "stone", 1.0, False, None] for n in range(30) if n not in taken]         # as many as it has slots
    with Clock() as clock:
        v = _saved("unheld-full", clock, full).join()
        size = v.world.bag.kind["slot_count"]
        stones = _all(v, "stone")
        for _ in range(3):
            assert len(v.world.bag.slots) == size and "powder_pistol" not in bag(v)
            assert _all(v, "powder_pistol") == 1 and _all(v, "stone") == stones, v.s.keeper.rest.get("lost")
            v.leave()
            v.join()
        for n in [n for n, row in v.world.bag.slots.items() if row[1] == "stone"]:
            del v.world.bag.slots[n]
        v.leave()
        v.join()
        assert bag(v).get("powder_pistol") == 1 and _all(v, "powder_pistol") == 1, "there is room now"
        v.leave()


def test_mail_half_way_and_again_after_a_join():
    with Clock() as clock:
        new_process()
        v = One("mail", clock, **ON).join()
        s = v.s
        s.rewards.grant({"money": {"cash": 5}, "items": [["stone", 3]], "recipes": ["ammo_arrows_tier2"]}, "a", by_mail=True)
        real, s.mail.teach = s.mail.teach, lambda keys: 1 / 0
        before, cash = bag(v).get("stone", 0), s.panels.purse.amounts.get(771, 0)
        s.mail.take()
        s.mail.take()
        assert bag(v)["stone"] == before + 3 and s.panels.purse.amounts[771] == cash + 5 and s.mail.learned == ["ammo_arrows_tier2"]
        v.play(None, 1.0)
        v.leave()
        v.join()
        s = v.s
        assert s.mail.teach is not real                  # and it is taught after the book of recipes is back, not before
        s.mail.take()
        assert s.mail.learned == [] and "ammo_arrows_tier2" in s.learning.book("") and bag(v)["stone"] == before + 3
        assert s.panels.purse.amounts[771] == cash + 5
        v.leave()


def test_dying_is_told_once_however_often_one_joins():
    with Clock() as clock:
        new_process()
        v = One("died", clock, **ON).join()
        for _ in range(3):
            assert len(v.world._died) == 1, v.world._died
            v.leave()
            v.join()
        v.leave()


if __name__ == "__main__":
    run(globals(), end="all passed")
