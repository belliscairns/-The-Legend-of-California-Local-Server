"""/kit (ds/world/kit.py). Needs data/ (the item list), like the other tests of the things of the game.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_kit.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import inventory as inv, item_catalog, kit  # noqa: E402
from test_commands import at_work, game, step  # noqa: E402

CASH = 771


def carried(ds) -> dict:
    out = {}
    for _, key, count in ds.world.bag.slots.values():
        out[key] = out.get(key, 0) + count
    return out


def sacks(ds) -> dict:
    return {box.name: box for box in ds.loot.boxes.values()}


def test_the_lists():
    for word, (what, text) in {"first": ("", kit.FIRST), **kit.KINDS}.items():
        rows = kit.order(text)
        assert len({key for key, _ in rows}) == len(rows), word
        good, wrong = kit._known(rows)
        assert not wrong, (word, wrong)
        stacks = sum(-(-n // (inv.ITEMS[k].get("max_stack") or item_catalog.rows()[k].get("stack") or 1)) for k, n in good.items())
        assert stacks <= 30, (word, stacks)              # a Small Backpack
    print("every thing of the kit is known, can be sent, and each kind fits an empty backpack: OK")


def test_everything():
    with at_work():
        ds, c = game()
        said = c.run("kit")
        step(ds.world, 2)
        have = carried(ds)
        assert have["stone"] == 3 and all(have[k] == n for k, n in kit.order(kit.FIRST)), said
        assert ds.panels.purse.amounts[CASH] == kit.MONEY
        assert set(sacks(ds)) == {kit.sack_name(w) for w in kit.KINDS}, said
        for word, (_, text) in kit.KINDS.items():
            assert sacks(ds)[kit.sack_name(word)].holds == dict(kit.order(text)), word
        assert "cannot" not in said and "No room" not in said, said
        again = c.run("kit")                             # nothing twice
        step(ds.world, 2)
        assert carried(ds) == have and len(ds.loot.boxes) == len(kit.KINDS) and "Still lying near" in again, again
    print("/kit: backpack, money and a sack of each kind; a second time adds nothing: OK")


def test_one_kind_and_a_full_backpack():
    with at_work():
        ds, c = game()
        said = c.run("kit", "guns")
        step(ds.world, 2)
        assert not ds.loot.boxes and all(carried(ds)[k] == n for k, n in kit.order(kit.KINDS["guns"][1])), said
        before = carried(ds)
        said = c.run("kit", "clothes")                   # 6 slots are free: the others lie at his feet, nothing is lost
        step(ds.world, 2)
        have, rest = carried(ds), sacks(ds)[kit.sack_name("the rest")].holds
        assert all(have[k] == n for k, n in before.items()) and len(ds.world.bag.slots) == 30, said
        assert {**{k: have[k] for k in have if k not in before}, **rest} == dict(kit.order(kit.KINDS["clothes"][1])), said
        assert c.run("kit", "x").startswith("Not done: write /kit") and all(w in c.run("kit", "list") for w in kit.KINDS)
    print("/kit guns, a full backpack, a wrong word, /kit list: OK")


def test_f_takes_a_sack():
    with at_work():
        ds, c = game()
        c.run("kit")
        step(ds.world, 2)
        number = next(n for n, box in ds.loot.boxes.items() if box.name == kit.sack_name("clothes"))
        c.run("clearinventory")
        ds.loot.open(number)
        step(ds.world, 15)
        assert number not in ds.loot.boxes and carried(ds) == dict(kit.order(kit.KINDS["clothes"][1]))
    print("F at a sack of the kit: all of it comes, and the sack is gone: OK")


if __name__ == "__main__":
    if not item_catalog.rows():
        print("skipped: data/item_catalog.json is not here")
    else:
        test_the_lists()
        test_everything()
        test_one_kind_and_a_full_backpack()
        test_f_takes_a_sack()
