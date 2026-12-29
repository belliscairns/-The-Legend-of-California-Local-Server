"""Wear and repair (ds/world/durability.py), with stand-ins for the backpack and the purse. No game, no port.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_durability.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import durability as D  # noqa: E402
from ds.world.durability import Broken, Durability, Refused  # noqa: E402
from ds.world.purse import CURRENCY  # noqa: E402

# in the shape of data/equipment.json; the numbers are the game's for these items
ITEMS = {
    "axe_t1": {"max": 150.0, "repair": {"cash": 5.0, "materials": {"timber_base": 5.0}}},
    "hat_t2": {"max": 150.0, "repair": {"cash": 25.0, "materials": {"leather": 15.0}}},
    "boots_t0": {"max": 100.0},                          # wears out, and has no repair recipe
    "knife": {"max": 4.0, "repair": {"cash": 2.0, "materials": {"timber_base": 2.0}}},
}
CASH = CURRENCY["cash"]


class FakeBag:
    def __init__(self, contents):
        self.slots = {n: (100 + n, key, float(count)) for n, (key, count) in enumerate(contents)}
        self.locked = set()
        self.kind = {"slot_count": 10}

    def count(self, key):
        return sum(c for _, k, c in self.slots.values() if k == key)


class FakePurse:
    def __init__(self, cash):
        self.amounts = {CASH: float(cash)}


def refused(do, kind=Refused) -> bool:
    try:
        do()
    except kind:
        return True
    return False


def test_a_new_thing_is_whole():
    keeper = Durability(ITEMS)
    keeper.track(1, "axe_t1")
    assert keeper.left(1) == 150.0 and keeper.state[1]["life"] == 300 and not keeper.damaged(1)
    assert keeper.left(2) is None and keeper.usable(2, "stone")      # a stone has no durability


def test_each_use_costs_what_the_game_says():
    keeper = Durability(ITEMS)
    assert keeper.use(1, "axe_t1", "axe") == 149.0
    assert keeper.use(1, "axe_t1", "shot") == 148.0
    assert keeper.use(1, "axe_t1", "harvest", 3) == 145.0            # one for each thing looted
    assert keeper.use(9, "stone", "melee") is None
    assert refused(lambda: keeper.use(1, "axe_t1", "juggle"))
    assert refused(lambda: keeper.use(1, "axe_t1", "axe", 0))
    assert keeper.left(1) == 145.0


def test_a_broken_thing_is_refused():
    keeper, told = Durability(ITEMS), []
    keeper.on_broken = lambda entity, key: told.append((entity, key))
    for _ in range(4):
        keeper.use(1, "knife", "harvest")
    assert keeper.broken(1) and not keeper.usable(1) and told == [(1, "knife")]
    assert refused(lambda: keeper.use(1, "knife", "harvest"), Broken)
    assert keeper.left(1) == 0.0 and told == [(1, "knife")]          # not below zero, told once


def test_damaged_below_a_fifth():
    keeper = Durability(ITEMS)
    keeper.use(1, "axe_t1", "axe", 119)
    assert not keeper.damaged(1)
    keeper.use(1, "axe_t1", "axe")
    assert keeper.damaged(1) and not keeper.broken(1)                # 30 of 150


def test_clothing_wears_when_hit():
    keeper = Durability(ITEMS)
    worn = [(1, "hat_t2"), (2, "boots_t0"), (3, "stone")]
    assert keeper.hit(worn, 50.0) == {1: 149.0, 2: 99.0}             # 50 * 0.02
    assert keeper.hit(worn, 1000.0) == {1: 145.0, 2: 95.0}           # never more than 4 a hit
    assert keeper.hit(worn, 0.0) == {} and keeper.left(1) == 145.0


def test_repair_with_materials_takes_the_cost_once():
    keeper = Durability(ITEMS)
    keeper.use(1, "axe_t1", "axe", 60)                               # 90 of 150: 40 % is missing
    bag = FakeBag([("timber_base", 10), ("stone", 3)])
    assert keeper.repair_cost(1) == {"amount": 60.0, "cash": 2.0, "materials": {"timber_base": 2}}
    keeper.repair(1, bag)
    assert keeper.left(1) == 150.0 and bag.count("timber_base") == 8 and bag.count("stone") == 3
    assert keeper.state[1]["life"] == 240.0                          # the repair came out of the lifetime store
    assert refused(lambda: keeper.repair(1, bag))                    # a second time: nothing to repair
    assert bag.count("timber_base") == 8 and keeper.left(1) == 150.0


def test_no_free_repair():
    keeper = Durability(ITEMS)
    keeper.use(1, "axe_t1", "axe", 60)
    empty, purse = FakeBag([("stone", 3)]), FakePurse(0)
    assert refused(lambda: keeper.repair(1, empty))                  # no timber
    assert refused(lambda: keeper.repair(1, None))                   # no backpack
    assert refused(lambda: keeper.repair(1, use_cash=True, purse=purse))
    assert refused(lambda: keeper.repair(1, use_cash=True))          # no purse
    assert refused(lambda: keeper.repair(7, empty))                  # a thing nobody knows
    assert keeper.left(1) == 90.0 and empty.count("stone") == 3 and purse.amounts[CASH] == 0.0
    keeper.use(2, "boots_t0", "melee", 10)                           # no repair recipe in the game
    assert refused(lambda: keeper.repair(2, FakeBag([("timber_base", 50)])))


def test_a_part_payment_repairs_a_part():
    keeper = Durability(ITEMS)
    keeper.use(1, "hat_t2", "melee", 150)                            # broken: all 15 leather are wanted
    bag = FakeBag([("leather", 2), ("leather", 1)])                  # a fifth of them
    keeper.repair(1, bag)
    assert bag.count("leather") == 0 and abs(keeper.left(1) - 30.0) < 1e-9
    assert abs(keeper.state[1]["life"] - 270.0) < 1e-9


def test_repair_with_money():
    keeper = Durability(ITEMS)
    keeper.use(1, "hat_t2", "melee", 60)                             # 40 % missing: 10 of the 25
    purse = FakePurse(100)
    keeper.repair(1, use_cash=True, purse=purse)
    assert purse.amounts[CASH] == 90.0 and keeper.left(1) == 150.0
    assert refused(lambda: keeper.repair(1, use_cash=True, purse=purse)) and purse.amounts[CASH] == 90.0
    keeper.use(1, "hat_t2", "melee", 60)
    poor = FakePurse(5)                                              # half the price: half the repair
    keeper.repair(1, use_cash=True, purse=poor)
    assert poor.amounts[CASH] == 0.0 and abs(keeper.left(1) - 120.0) < 1e-9


def test_the_lifetime_store_ends_repairs():
    keeper = Durability(ITEMS)
    bag = FakeBag([("timber_base", 1000)])
    total = 0.0
    for _ in range(10):
        keeper.use(1, "knife", "harvest", 4)
        if keeper.repair_cost(1) is None:
            break
        before = keeper.left(1)
        keeper.repair(1, bag)
        total += keeper.left(1) - before
    assert total == 8.0 and keeper.broken(1)                         # twice the maximum, then never again
    assert refused(lambda: keeper.repair(1, bag))


def test_a_station_when_one_is_asked_for():
    keeper = Durability(ITEMS, needs_station=lambda key: "workbench")
    keeper.use(1, "axe_t1", "axe", 60)
    bag = FakeBag([("timber_base", 10)])
    assert refused(lambda: keeper.repair(1, bag)) and bag.count("timber_base") == 10
    keeper.repair(1, bag, station="workbench")
    assert keeper.left(1) == 150.0


def test_nothing_resets_after_a_reconnect():
    keeper = Durability(ITEMS)
    keeper.use(1, "axe_t1", "axe", 60)
    keeper.use(2, "knife", "harvest", 4)                             # broken
    again = Durability(ITEMS)
    again.load(keeper.dump())
    assert again.left(1) == 90.0 and again.broken(2) and again.state == keeper.state
    again.track(1, "axe_t1")                                         # seeing the item again must not make it new
    assert again.left(1) == 90.0
    assert refused(lambda: again.use(2, "knife", "harvest"), Broken)


def test_load_puts_wrong_values_right():
    keeper = Durability(ITEMS)
    keeper.load({"items": {"1": ["axe_t1", 9999, 9999], "2": ["axe_t1", -5, -5], "3": ["unknown", 5, 5],
                           "4": "nonsense", "x": ["axe_t1", 1, 1], "5": ["axe_t1", float("nan"), 1]}})
    assert keeper.state == {1: {"key": "axe_t1", "now": 150.0, "life": 300},
                            2: {"key": "axe_t1", "now": 0.0, "life": 0.0}}
    keeper.load(None)
    assert keeper.state == {}


def test_forget():
    keeper = Durability(ITEMS)
    keeper.use(1, "axe_t1", "axe")
    keeper.forget(1)
    assert keeper.left(1) is None and keeper.dump() == {"items": {}}


def test_switch():
    old = os.environ.pop("ALTA_DURABILITY", None)
    try:
        assert D.from_env(ITEMS) is None
        os.environ["ALTA_DURABILITY"] = "1"
        assert isinstance(D.from_env(ITEMS), Durability)
    finally:
        os.environ.pop("ALTA_DURABILITY", None)
        if old is not None:
            os.environ["ALTA_DURABILITY"] = old


def test_the_data_file_when_it_is_there():
    items = D.load_data()
    if not items:
        return
    keeper = Durability(items)
    assert keeper.most("hat_t2") == 150.0 and items["hat_t2"]["repair"] == {"cash": 25.0, "materials": {"leather": 15.0}}
    assert keeper.most("axe_t1") == 150.0


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
    print("all passed")
