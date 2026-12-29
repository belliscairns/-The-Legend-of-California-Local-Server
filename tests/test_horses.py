"""The owned animal of ds/world/horses.py: bought once, never lost, the same after saving. No game, no port."""
import json
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from ds.world import events, horses  # noqa: E402
from ds.world.purse import CURRENCY  # noqa: E402

CASH = CURRENCY["cash"]


class World:
    """Stands in for Simulation: a player, a clock and the things."""

    def __init__(self) -> None:
        self.player = SimpleNamespace(position=(0.0, 0.0, 0.0))
        self.clock, self.things, self._n, self.full = 0.0, {}, 100, False
        self.added = 0

    def add_thing(self, spawn):
        if self.full:
            raise ValueError("no room")
        self._n += 1
        self.added += 1
        self.things[self._n] = SimpleNamespace(number=self._n, place=tuple(spawn["place"]), key=spawn["kind"])
        return self.things[self._n]

    def move_thing(self, number, place, yaw=None):
        self.things[number].place = tuple(place)

    def remove_thing(self, number, slowly=False):
        return self.things.pop(number, None) is not None


class Pack:
    def __init__(self, room: int = 99, **items) -> None:
        self.items, self.room = dict(items), room

    def take(self, key, count):
        if self.items.get(key, 0) < count:
            return False
        self.items[key] -= count
        return True

    def give(self, key, count):
        if self.room <= 0:
            return False
        self.items[key] = self.items.get(key, 0) + count
        return True


def stable(cash: float = 100.0, pack: Pack | None = None, world: World | None = None):
    world, pack = world or World(), pack or Pack()
    purse = SimpleNamespace(amounts={CASH: cash})
    lines = []
    s = horses.Stable(world, lambda: purse, take_item=pack.take, give_item=pack.give, say=lines.append,
                      make_spawn=lambda kind, place, yaw: {"kind": kind, "place": place},
                      rules=horses.load_rules(os.devnull))
    return s, world, purse, pack, lines


def total(s, pack, key) -> float:
    return pack.items.get(key, 0) + sum(c for k, c in s.animal.bags if k == key)


def test_off_without_the_switch():
    os.environ.pop("ALTA_HORSES", None)
    assert horses.from_env(World(), lambda: None) is None
    os.environ["ALTA_HORSES"] = "1"
    try:
        assert isinstance(horses.from_env(World(), lambda: None), horses.Stable)
    finally:
        del os.environ["ALTA_HORSES"]


def test_buying_takes_the_money_once_and_tells():
    told = []
    events.forget()
    events.listen(lambda what, facts: told.append((what, facts)), "buy")
    s, world, purse, _, _ = stable(100.0)
    price = s.price("mule")[0]
    assert "bought" in s.buy("mule")
    assert purse.amounts[CASH] == 100.0 - price
    assert s.animal.kind == "mule" and s.number in world.things
    assert "already" in s.buy("mule") and "already" in s.buy("horse")
    assert purse.amounts[CASH] == 100.0 - price and len(world.things) == 1
    assert told == [("buy", {"item": "mule", "count": 1, "price": price})]
    events.forget()


def test_no_money_no_animal():
    s, world, purse, _, _ = stable(1.0)
    assert "costs" in s.buy("mule")
    assert s.animal is None and purse.amounts[CASH] == 1.0 and not world.things
    assert "sells" in s.buy("dragon")

    def no_purse():
        raise RuntimeError("no purse")
    s.purse_of = no_purse
    assert "purse" in s.buy("mule") and s.animal is None


def test_keeper_must_be_near():
    s, _, purse, _, _ = stable()
    s.near_keeper = lambda: False
    assert "not here" in s.buy("mule") and purse.amounts[CASH] == 100.0 and s.animal is None


def test_walking_far_and_back_keeps_the_same_animal():
    s, world, _, _, _ = stable()
    s.buy("mule")
    ident, place = s.animal.id, s.animal.place
    world.player.position = (50000.0, 0.0, 0.0)
    s.step(1.0)
    assert s.number is None and not world.things, "far away it is put away"
    assert s.animal is not None and s.animal.id == ident and s.animal.place == place
    world.player.position = (100.0, 0.0, 0.0)
    s.step(1.0)
    assert s.number in world.things and world.things[s.number].place == place
    for _ in range(5):
        s.step(1.0)
    assert len(world.things) == 1, "shown once, never twice"


def test_a_thing_taken_away_by_somebody_else_comes_back():
    s, world, _, _, _ = stable()
    s.buy("mule")
    world.things.clear()                             # a manager that should not have
    s.step(0.1)
    assert s.number in world.things and len(world.things) == 1


def test_no_room_keeps_the_animal_owned():
    s, world, purse, _, _ = stable()
    world.full = True
    s.buy("mule")
    assert s.animal is not None and s.number is None
    world.full = False
    s.step(0.1)
    assert s.number in world.things


def test_call_and_follow():
    s, world, _, _, _ = stable()
    s.buy("mule")
    world.player.position = (3000.0, 0.0, 0.0)
    assert "whistle" in s.call()
    s.step(0.5)
    assert s._far(s.animal.place, world.player.position) > 1000.0, "the whistle is not over yet"
    s.step(1.0)
    assert s._far(s.animal.place, world.player.position) <= 300.0
    s.follow(True)
    world.player.position = (5000.0, 0.0, 0.0)
    for _ in range(100):
        s.step(0.1)
    far = s._far(s.animal.place, world.player.position)
    assert far <= s.rules["follow_stop"] + 1.0 and far > 1.0, far
    s.follow(False)
    world.player.position = (5500.0, 0.0, 0.0)
    here = s.animal.place
    s.step(1.0)
    assert s.animal.place == here


def test_feeding_and_the_bond_are_told():
    """CRD_Consume and CRD_Mount_LevelUp: once for each meal and each new level, never by a load."""
    told = []
    events.forget()
    events.listen(lambda what, facts: told.append((what, facts)), "consume", "mount_level")
    s, world, _, pack, lines = stable(100.0, Pack(horse_food_basic=9))
    s.buy("mule")
    s.animal.place = world.player.position
    for day in range(4):
        world.clock = day * 3600.0
        s.animal.place = world.player.position
        assert "eats" in s.feed() and "eats" not in s.feed()
    assert [f for w, f in told if w == "consume"] == [{"item": "horse_food_basic", "count": 1}] * 4
    assert [f for w, f in told if w == "mount_level"] == [{"type": "mule", "level": 2}, {"type": "mule", "level": 3}]
    assert sum("bond level" in line for line in lines) == 2
    del told[:]
    saved = json.loads(json.dumps(s.animal.dump()))
    s.animal = type(s.animal).load(saved)
    assert s.animal.bond == 400.0 and horses.level_of(s.animal.bond) == 3
    s.gain_bond(0.03)
    assert not told, "a loaded animal has its level already"
    s.animal.bond = 599.99
    s.gain_bond(0.08), s.gain_bond(0.08)                 # riding
    assert told == [("mount_level", {"type": "mule", "level": 4})]
    events.forget()


def test_feeding_once_a_day():
    pack = Pack(horse_food_basic=3)
    s, world, _, _, _ = stable(pack=pack)
    assert "not nearby" in s.feed()
    s.buy("mule")
    world.player.position = s.animal.place
    assert "eats" in s.feed() and pack.items["horse_food_basic"] == 2 and s.animal.bond == 100.0
    assert "already" in s.feed() and pack.items["horse_food_basic"] == 2
    world.clock += s.rules["day_seconds"]
    assert "eats" in s.feed() and pack.items["horse_food_basic"] == 1
    world.clock += s.rules["day_seconds"]
    world.player.position = (2000.0, 0.0, 0.0)
    assert "not nearby" in s.feed() and pack.items["horse_food_basic"] == 1
    world.player.position = s.animal.place
    assert "does not eat" in s.feed("rock")
    pack.items["horse_food_basic"] = 0
    assert "no horse_food_basic" in s.feed() and s.animal.bond == 200.0


def test_bags_lose_and_double_nothing():
    pack = Pack(wood=10, stone=5)
    s, world, _, _, _ = stable(pack=pack)
    s.buy("mule")
    world.player.position = s.animal.place
    assert "into" in s.stow("wood", 4) and total(s, pack, "wood") == 10 and pack.items["wood"] == 6
    assert "do not have" in s.stow("wood", 50) and total(s, pack, "wood") == 10
    pack.room = 0                                     # a full backpack
    assert "no room" in s.unstow("wood", 2) and s.animal.bags == [["wood", 4.0]] and pack.items["wood"] == 6
    pack.room = 99
    assert "only" in s.unstow("wood", 9) and total(s, pack, "wood") == 10
    assert "out of" in s.unstow("wood", 1) and total(s, pack, "wood") == 10 and pack.items["wood"] == 7
    assert "out of" in s.unstow("wood") and s.animal.bags == [] and pack.items["wood"] == 10
    assert "no wood" in s.unstow("wood") and pack.items["wood"] == 10
    s.animal.bag_slots = 1
    s.stow("wood", 1)
    assert "full" in s.stow("stone", 1) and pack.items["stone"] == 5, "refused before anything is taken"
    world.player.position = (5000.0, 0.0, 0.0)
    assert "not nearby" in s.stow("wood", 1) and "not nearby" in s.unstow("wood") and total(s, pack, "wood") == 10


def test_dump_and_load_give_the_same_animal():
    pack = Pack(wood=10)
    s, world, _, _, _ = stable(pack=pack)
    s.buy("mule")
    world.player.position = s.animal.place
    s.stow("wood", 3)
    s.answer("/horse name Old Bess")
    before = s.animal.dump()
    saved = json.loads(json.dumps(s.dump()))          # it must go through a file
    again, world2, purse2, _, _ = stable(5.0)
    again.load(saved)
    assert again.animal.dump() == before and again.animal.name == "Old Bess"
    assert "already" in again.buy("mule") and purse2.amounts[CASH] == 5.0, "a reconnect sells no second one"
    again.step(0.1)
    assert again.number in world2.things and world2.things[again.number].place == tuple(before["place"])
    s.load(saved)                                     # loading over a running one shows it once, not twice
    s.step(0.1)
    assert len(world.things) == 1 and s.animal.bags == [["wood", 3.0]]
    empty, _, _, _, _ = stable()
    empty.load({})
    assert empty.animal is None


def test_death_keeps_the_bags_and_it_comes_back():
    pack = Pack(wood=4)
    s, world, _, _, lines = stable(pack=pack)
    s.buy("mule")
    world.player.position = s.animal.place
    s.stow("wood", 4)
    s.animal.bond = 450.0                             # level 3 starts at 400
    assert s.hurt(30.0) == 70.0 and s.animal.alive
    assert s.hurt(500.0) == 0.0 and not s.animal.alive
    assert s.number is None and not world.things and s.animal.bags == [["wood", 4.0]]
    assert s.animal.bond == 430.0
    assert "hurt" in s.call() and "not nearby" in s.feed() and "not nearby" in s.unstow("wood")
    assert s.hurt(10.0) == 0.0, "it does not die twice"
    saved = json.loads(json.dumps(s.dump()))
    s.load(saved)                                     # leaving and returning does not heal it
    assert not s.animal.alive
    s.step(horses.RESPAWN_SECONDS - 1.0)
    assert not s.animal.alive and not world.things
    s.step(2.0)
    s.step(0.1)
    assert s.animal.alive and s.animal.health == s.animal.max_health and s.number in world.things
    assert s.animal.bags == [["wood", 4.0]]
    s.animal.bond = 405.0
    s.hurt(500.0)
    assert s.animal.bond == 400.0, "never below the start of its level"


def test_levels_and_chat():
    assert [horses.level_of(b) for b in (0, 199, 200, 800, 1299, 1300, 2000)] == [1, 1, 2, 5, 5, 6, 8]
    s, _, _, _, _ = stable()
    assert s.answer("hello") is None and s.answer("/horses") is None
    assert "own no animal" in s.answer("/horse")
    assert "bought" in s.answer("/horse buy mule")
    assert "mule" in s.answer("/horse") and "bags" in s.answer("/horse bags")
    assert "whistle" in s.answer("/horse call") and "follows" in s.answer("/horse follow")


# ---- 23 December 2026: saddle, shoes and bags (ALTA_HORSE_GEAR) ----
GEAR = {
    "saddle_1": {"types": ["Horse_Saddle"], "max": 100.0, "stats": {"DamageReduction": 20.0},
                 "horse_wear": {"moving": 0.5, "when_hit": True}},
    "saddle_extra_trait": {"types": ["Horse_Saddle"], "max": 450.0, "horse_wear": {"moving": 0.5, "when_hit": True},
                           "stats": {"DamageReduction": 70.0, "HorseTrait_BondExpMulti": 0.2}},
    "shoes_1": {"types": ["Horse_Shoes"], "max": 100.0, "stats": {"HorseTrait_GallopSpeedMulti": 0.1},
                "horse_wear": {"moving": 1.0, "when_hit": False}},
    "bags_1": {"types": ["Horse_Back"], "horse_slots": 6},
    "bags_2": {"types": ["Horse_Back"], "horse_slots": 9},
    "bridle": {"types": ["Horse_Bridle"]},
}
TRAITS = {"CanterSpeed": {"HorseTrait_CanterSpeedMulti": 0.2}}


def geared(bond: float = 2000.0, **items):
    world, pack = World(), Pack(**items)
    purse = SimpleNamespace(amounts={CASH: 100.0})
    lines = []
    s = horses.Stable(world, lambda: purse, take_item=pack.take, give_item=pack.give, say=lines.append,
                      make_spawn=lambda kind, place, yaw: {"kind": kind, "place": place},
                      rules=horses.load_rules(os.devnull), gear=True, items=GEAR, traits=TRAITS)
    s.buy("mule")
    s.animal.bond = bond
    return s, pack, lines


def test_gear_is_off_without_its_switch():
    old = os.environ.pop("ALTA_HORSE_GEAR", None)
    try:
        s, _world, _purse, pack, _lines = stable(pack=Pack(stone=5))
        s.buy("mule")
        assert not s.gear_on and s.animal.bag_slots == 6 and "into the bags" in s.stow("stone", 5)
        assert "off" in s.wear("saddle_1") and "off" in s.answer("/horse gear") and s.gear_stats() == {}
        assert "gear" not in s.answer("/horse") and "gear" in s.animal.dump()
    finally:
        if old is not None:
            os.environ["ALTA_HORSE_GEAR"] = old


def test_slots_open_with_the_bond_level():
    s, pack, _ = geared(0.0, saddle_1=1, shoes_1=1, bags_1=1, bridle=1)
    assert s.open_slots() == [] and "bond level 2" in s.wear("saddle_1") and pack.items["saddle_1"] == 1
    s.animal.bond = 0.1 * horses.BOND_MAX                # level 2
    assert s.open_slots() == ["saddle"] and "wears" in s.wear("saddle_1") and pack.items["saddle_1"] == 0
    assert "bond level 4" in s.wear("shoes_1")
    s.animal.bond = 0.3 * horses.BOND_MAX                # level 4
    assert "wears" in s.wear("shoes_1") and "bond level 6" in s.wear("bags_1")
    s.animal.bond = 0.65 * horses.BOND_MAX               # level 6
    assert "6 slots" in s.wear("bags_1") and s.open_slots() == ["saddle", "shoes", "back"]
    assert "no slot for a bridle" in s.wear("bridle") and "nothing a horse wears" in s.wear("stone")
    assert pack.items["bridle"] == 1
    assert "saddle: saddle_1 100" in s.answer("/horse gear")


def test_the_bags_are_the_container():
    s, pack, _ = geared(bags_1=1, bags_2=1, stone=9)
    assert s.animal.bag_slots == 0 and "wears no bags" in s.stow("stone", 1) and pack.items["stone"] == 9
    s.wear("bags_1")
    assert s.animal.bag_slots == 6 and "into the bags" in s.stow("stone", 4)
    assert s.strip("back") == "The bags are not empty." and s.wear("bags_2") == "The bags are not empty."   # READ
    assert pack.items["bags_2"] == 1 and s.animal.gear["back"]["key"] == "bags_1"
    s.unstow("stone")
    assert "9 slots" in s.wear("bags_2") and pack.items["bags_1"] == 1 and pack.items["bags_2"] == 0
    assert "off" in s.strip("back") and s.animal.bag_slots == 0 and pack.items["bags_2"] == 1


def test_the_saddle_takes_part_of_a_hit_and_wears():
    s, pack, _ = geared(saddle_1=1, shoes_1=1)
    s.wear("saddle_1"), s.wear("shoes_1")
    assert s.hurt(50.0) == 60.0                          # 20 of 100 less: 40 goes through
    assert s.animal.gear["saddle"]["now"] == 99.0        # READ: min(4, 50 x 0.02)
    assert s.animal.gear["shoes"]["now"] == 100.0        # READ: horseshoes do not wear when the mount is hit
    s.animal.health = 100.0
    s.hurt(100.0)
    assert s.animal.gear["saddle"]["now"] == 97.0
    assert "stays with the tack" in s.strip("saddle") and pack.items["saddle_1"] == 0     # OURS: no free repair
    assert "saddle" not in s.animal.gear and "Taken off: saddle_1 97" in s.gear_text()
    assert "wears" in s.wear("saddle_1") and s.animal.gear["saddle"]["now"] == 97.0 and not s.spare
    s.animal.gear["saddle"]["now"] = 0.0                 # broken: it gives nothing
    s.animal.health = 100.0
    assert s.gear_stat("DamageReduction") == 0.0 and s.hurt(10.0) == 90.0


def test_a_scratched_or_broken_piece_does_not_hold_its_slot():
    """Until 25 December 2026 one hit on the horse kept the first saddle on it for good."""
    s, pack, _ = geared(saddle_1=2, saddle_extra_trait=1, shoes_1=2)
    s.wear("saddle_1")
    s.hurt(50.0)
    assert "wears" in s.wear("saddle_extra_trait") and s.animal.gear["saddle"]["key"] == "saddle_extra_trait"
    assert [(row["key"], row["now"]) for row in s.spare] == [("saddle_1", 99.0)] and pack.items["saddle_1"] == 1
    assert "wears" in s.wear("saddle_1") and s.animal.gear["saddle"]["now"] == 100.0, "a new one of the backpack first"
    assert pack.items == {**pack.items, "saddle_1": 0, "saddle_extra_trait": 1}, "whole: back into the backpack"
    s.wear("shoes_1")
    s.animal.gear["shoes"]["now"] = 0.0
    assert "thrown away" in s.strip("shoes") and pack.items["shoes_1"] == 1 and len(s.spare) == 1
    assert "wears" in s.wear("shoes_1") and s.animal.gear["shoes"]["now"] == 100.0
    again, _p, _ = geared()
    again.load(json.loads(json.dumps(s.dump())))
    assert again.spare == s.spare
    s.give_item = lambda key, count: False               # a full backpack: nothing is lost and nothing is doubled
    before = [dict(row) for row in s.spare]
    s.hurt(0.0)
    s.animal.gear["saddle"]["key"] = "saddle_extra_trait"
    s.animal.gear["saddle"]["now"] = 450.0
    assert "no room" in s.wear("saddle_1") and s.spare == before and s.animal.gear["saddle"]["key"] == "saddle_extra_trait"


def test_tack_alone_leaves_the_bags_as_they_are():
    old = os.environ.get("ALTA_HORSE_GEAR")
    os.environ["ALTA_HORSE_GEAR"] = "tack"
    try:
        s, _world, _purse, pack, _lines = stable(pack=Pack(stone=5, saddle_1=1, bags_1=1))
        s._items, s._traits = GEAR, TRAITS
        s.buy("mule")
        s.animal.bond = horses.BOND_MAX
        assert s.gear_on and s.animal.bag_slots == 6 and "into the bags" in s.stow("stone", 5)
        assert s.open_slots() == ["saddle", "shoes"] and "wears" in s.wear("saddle_1")
        assert "nothing a horse wears" in s.wear("bags_1") and pack.items["bags_1"] == 1
        assert s.animal.bag_slots == 6 and "back" not in s.gear_text()
        s.load(json.loads(json.dumps(s.dump())))
        assert s.animal.bag_slots == 6 and s.animal.gear["saddle"]["key"] == "saddle_1" and s.animal.bags == [["stone", 5.0]]
    finally:
        os.environ.pop("ALTA_HORSE_GEAR")
        if old is not None:
            os.environ["ALTA_HORSE_GEAR"] = old


def test_gear_wears_at_a_gallop_only():
    s, _pack, lines = geared(saddle_1=1, shoes_1=1)
    s.wear("saddle_1"), s.wear("shoes_1")
    s.gear_moved("walk", 1000.0), s.gear_moved("trot", 1000.0)
    assert s.animal.gear["shoes"]["now"] == 100.0
    s.gear_moved("gallop", 40.0)                         # READ: .025 a second x 1.0: one point in 40 seconds
    assert s.animal.gear["shoes"]["now"] == 99.0 and s.animal.gear["saddle"]["now"] == 100.0
    s.gear_moved("gallop", 40.0)                         # the saddle's scalar is 0.5: one point in 80 seconds
    assert s.animal.gear["shoes"]["now"] == 98.0 and s.animal.gear["saddle"]["now"] == 99.0
    s.gear_moved("gallop", 40.0 * 200)
    assert s.animal.gear["shoes"]["now"] == 0.0 and any("broken" in line for line in lines)
    assert s.gear_stat("HorseTrait_GallopSpeedMulti") == 0.0


def test_the_unique_saddle_has_one_trait_for_good_and_gear_is_saved():
    s, pack, _ = geared(saddle_extra_trait=1, bags_1=1, stone=3)
    s.wear("saddle_extra_trait"), s.wear("bags_1"), s.stow("stone", 3)
    assert s.saddle_trait == "CanterSpeed" and s.gear_stat("HorseTrait_CanterSpeedMulti") == 0.2
    assert abs(s.gear_stat("HorseTrait_BondExpMulti") - 0.2) < 1e-9 and "Trait: CanterSpeed" in s.gear_text()
    saved = json.loads(json.dumps(s.dump()))
    again, _pack2, _ = geared()
    again.load(saved)
    assert again.animal.gear == s.animal.gear and again.saddle_trait == "CanterSpeed" and again.animal.bag_slots == 6
    assert again.animal.bags == [["stone", 3.0]]
    saved["animal"]["bag_slots"], saved["animal"]["gear"] = 0, {}
    off, _pack3, _ = geared()
    off.gear_on = False                                   # the switch is off again: the animal has its 6 slots back
    off.load(saved)
    assert off.animal.bag_slots == int(off.rules["bag_slots"]) > 0


def test_riding_counts_the_gear():
    from ds.world import mounts
    s, _pack, _ = geared(0.3 * horses.BOND_MAX, saddle_extra_trait=1, shoes_1=1)
    r = mounts.Riding(s)
    plain = float(s.rules["speed"]["gallop"])
    r.mount(), r.step(5.0), r.set_gait("gallop")
    assert r.speed() == plain
    s.wear("shoes_1"), s.wear("saddle_extra_trait")
    assert abs(r.speed() - plain * 1.1) < 1e-6           # READ: horseshoes, HorseTrait_GallopSpeedMulti 0.1
    before = s.animal.bond
    r.step(1.0)
    assert abs(s.animal.bond - before - 0.08 * 1.2) < 1e-9                   # READ: .08 a second, BondExpMulti 0.2
    assert abs(s.animal.gear["shoes"]["chaser"] - 0.025) < 1e-9
    r.set_gait("trot")
    assert r.speed() == float(s.rules["speed"]["trot"])


def test_what_a_mule_and_a_horse_cost():
    """READ, DR_Horse_Neutral: a mule 50, a horse 100 x (1 + what its four stats cost); 100 to 1140."""
    s, world, purse, _, _ = stable(5000.0)
    assert s.price("mule") == (50.0, "cash")
    seen = []
    for day in range(300):
        world.clock = day * 3600.0
        rows = s.sale()
        assert len(rows) == 3 and rows == s.sale() and [r[1] for r in rows] == sorted(r[1] for r in rows)
        for stats, price in rows:
            assert price == round(100 * (1 + sum((0, .5, 1.1, 1.8, 2.6)[v - 1] for v in stats.values())), 2)
            assert 100 <= price <= 1140
            seen += stats.values()
    share = [seen.count(n) / len(seen) for n in (1, 2, 3, 4, 5)]
    assert all(abs(a - b) < 0.03 for a, b in zip(share, (.5, .2, .15, .1, .05))), share
    stats, price = s.sale()[2]
    assert f"horse 3 {price:g} cash" in s.answer("/horse sale")
    assert "1 to 3" in s.answer("/horse buy horse 4") and s.animal is None
    assert "bought" in s.answer("/horse buy horse 3") and purse.amounts[CASH] == 5000.0 - price
    assert s.animal.stats == stats and s.animal.max_health == 100.0 * (1, 1.5, 2, 2.5, 3)[stats["health"] - 1]
    assert horses.Animal.load(s.animal.dump()) == s.animal


def test_a_horse_only_by_day_a_mule_always():
    s, world, purse, _, _ = stable(5000.0)
    world.clock = 2400.0                                  # 600 + 2400: the sun is down
    assert "by day" in s.buy("horse") and s.animal is None and purse.amounts[CASH] == 5000.0
    assert "10 minutes" in s.buy("horse") and "only the mule" in s.answer("/horse sale")
    assert "bought" in s.buy("mule") and purse.amounts[CASH] == 4950.0 and s.animal.stats == {}


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
    print("all passed")
