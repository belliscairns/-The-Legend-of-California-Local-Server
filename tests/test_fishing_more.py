"""ALTA_FISHING_MORE (ds/world/fishing_more.py) in the whole server: the bottle and the chest are opened, the HUD says what is caught and
how tight the line is. Offline. `python tests/test_fishing_more.py [name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_fishing_play import FISH, Play  # noqa: E402
from ds.world import fishing, fishing_more as M, hud_status, inventory, item_moves, loot, producer  # noqa: E402

BOTTLE, CHEST = M.OPENS


def use(p, key):
    at = next(n for n, (_e, k, _c) in p.world.bag.slots.items() if k == key)
    p.s.item_moves.use(p.world.bag, at)


def everything(p):
    out = dict(p.g.bag())
    for box in p.s.loot.boxes.values():
        for key, n in (box.holds or {}).items():
            out[key] = out.get(key, 0) + n
    return out


def test_every_catch_is_in_the_tables():
    import random
    seen, rng = set(), random.Random(1)
    for _ in range(30000):
        seen |= set(fishing.roll(fishing.data()["everywhere_table"], rng, 2, {}))
    assert set(M.CATCHES) <= seen, set(M.CATCHES) - seen
    assert all(k in inventory.ITEMS for k in (*M.CATCHES, fishing.data()["backup_fish"]))


def test_open_them():
    with Play(pole=False, bait=0, ALTA_FISHING_MORE="finds") as p:
        for key, seconds in ((BOTTLE, 1.0), (CHEST, 5.0)):
            for _ in range(4):
                p.give(key)
                before = everything(p), dict(p.s.panels.purse.amounts)
                use(p, key)
                p.g.play(seconds=seconds - 0.4)
                assert p.g.bag().get(key) == 1, "not yet"
                use(p, key)                              # a second click does not open it twice
                p.g.play(seconds=2.0)
                after = everything(p), dict(p.s.panels.purse.amounts)
                assert key not in p.g.bag() and after != before, (before, after)
                assert sum(after[0].values()) > sum(before[0].values()) - 1 or after[1] != before[1]
        p.well()


def test_what_comes_between():
    with Play(pole=False, bait=0, ALTA_FISHING_MORE="finds") as p:
        p.give(CHEST)
        at = next(n for n, row in p.world.bag.slots.items() if row[1] == CHEST)
        p.world.bag.locked.add(at)
        use(p, CHEST)
        p.g.play(seconds=5.5)
        assert p.g.bag()[CHEST] == 1, "a locked one stays shut"
        p.world.bag.locked.discard(at)
        real, loot.roll_full = loot.roll_full, lambda *a, **k: 1 / 0
        try:
            use(p, CHEST)
            p.g.play(seconds=5.5)
        finally:
            loot.roll_full = real
        assert p.g.bag()[CHEST] == 1, "a fault costs nothing"
        use(p, CHEST)
        p.g.play(seconds=1.0)
        gone = p.world.bag.slots.pop(at)
        before = everything(p)
        p.g.play(seconds=5.0)
        assert everything(p) == before, "who sold it meanwhile gets nothing"
        assert gone[1] == CHEST
        p.g.faults.lines[:] = [x for x in p.g.faults.lines if "cannot be rolled" not in x]      # the fault made above
        p.well()


def test_the_words():
    table = M.texts()
    assert len(set(table.values())) == len(table) and min(table.values()) == 23500 and max(table.values()) == 23574
    assert all(len(t) <= hud_status.LETTERS for t in table)
    with Play(ALTA_FISHING_MORE="says") as p:
        p.catch()
        caught = [b for b in p.banners if b.startswith("Caught: ")]
        fish = next(k for k in p.g.bag() if k in FISH)
        assert f"Caught: {fishing._name(fish)}" in caught, (caught, fish)
        lines = [b for b in p.banners if b.startswith("The line: ")]
        assert lines and all(b in table for b in lines), p.banners
        told = {n: t for n, t in producer.ANNOUNCED.items() if 23500 <= n < 23600}
        assert told and all(table[t] == n for n, t in told.items()), told
        p.well()


def test_off():
    with Play(pole=False, bait=0) as p:
        assert M._now is None and "fishing finds" not in str(getattr(p.s.item_moves.use, "names", list)())
        p.give(BOTTLE)
        try:
            use(p, BOTTLE)
        except item_moves.Refused:                       # the click's caller catches it and says so in the log
            pass
        else:
            raise AssertionError("nothing opens it without the switch")
        p.g.play(seconds=2.0)
        assert p.g.bag()[BOTTLE] == 1 and not any(23500 <= n < 23600 for n in producer.ANNOUNCED)


if __name__ == "__main__":
    wanted = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not wanted or any(w in name for w in wanted)):
            test()
            print("ok", name)
    print("all passed")
