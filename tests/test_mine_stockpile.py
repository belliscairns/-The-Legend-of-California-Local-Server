"""The stockpile of the ranch's mine (ds/world/mine_stockpile.py: ALTA_MINE_STOCKPILE), in the whole server with the settings of run_everything.bat.
Run: PYTHONPATH=. python tests/test_mine_stockpile.py [part of a name]"""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import building, mine, mine_stockpile as M, shop_window as W      # noqa: E402
from tests.test_everything import switches                      # noqa: E402
from tests.test_mine import QUIET, Told, build, every_row, face, give, right_click, started    # noqa: E402
from tests.test_trade_play import F                             # noqa: E402

GUN, IRON, WOOD, NAILS = (key for key, _ in mine.cost(2))


def all_of(g, key):
    waiting = getattr(g.server.trade.giver, "waiting", ())
    return g.bag().get(key, 0) + sum(n for _, k, n in waiting if k == key) + M.stock(g.server.trade.mine).get(key, 0)


def test_piece_by_piece_at_the_page():
    with started(ALTA_MINE_STOCKPILE="1") as g, Told() as told:
        s = g.server
        number, part = build(g), s.trade.mine
        face(g, number)
        g.play(F, seconds=0.15)
        g.play(seconds=0.2)
        rows = every_row(g)
        assert "Level 1 of 10 is open" in rows and any(r.startswith("Put in Gunpowder: 0 of 15") for r in rows), rows
        assert not any(r.startswith(("Dig level", "Open level")) for r in rows), rows
        W._now.fill()
        right_click(g, "Put in all you have for level 2")
        assert part.level == 1 and not part.stock and "lack" in W._now.note.lower(), W._now.note
        # a part of one material, then the rest; more than it takes stays in the backpack
        give(g, [(GUN, 6), (IRON, 25)])
        W._now.fill()
        right_click(g, next(r for r in every_row(g) if r.startswith("Put in Gunpowder")))
        assert part.stock == {GUN: 6.0} and GUN not in g.bag() and g.bag()[IRON] == 25
        W._now.fill()
        right_click(g, "Put in all you have for level 2")
        assert part.stock == {GUN: 6.0, IRON: 20.0} and g.bag()[IRON] == 5 and part.level == 1
        try:
            part.dig()
        except Exception as ex:  # noqa: BLE001
            assert "lacks" in str(ex) and part.level == 1 and part.stock == {GUN: 6.0, IRON: 20.0}, ex
        else:
            raise AssertionError("it is not full")
        # back again: nothing is lost or made
        W._now.fill()
        right_click(g, "Take all of it back")
        g.play(seconds=1.0)
        assert not part.stock and all_of(g, GUN) == 6 and all_of(g, IRON) == 25
        # full: it opens by a step of its own, once, and is used up
        give(g, [(GUN, 9), (WOOD, 50), (NAILS, 10)])
        W._now.fill()
        right_click(g, "Put in all you have for level 2")
        assert part.level == 1 and M.ready(part) and "- 50 Lumber: all in" in every_row(g), every_row(g)
        W._now.fill()
        right_click(g, "Open level 2")
        assert part.level == 2 and not part.stock and g.bag().get(IRON) == 5 and GUN not in g.bag(), (part.stock, g.bag())
        assert [f["level"] for f in told.of("mine_level")] == [1, 2]
        assert not s.world_errors and not s.errors and not g.faults.lines, g.faults.lines
    print("in, refused, back, in, opened: OK")


def test_the_command():
    with started(ALTA_MINE_STOCKPILE="1") as g:
        s = g.server
        assert s._command("/mine put").startswith("Not done")
        number, part = build(g), s.trade.mine
        face(g, number)
        assert "Gunpowder 0 of 15" in s._command("/mine"), s._command("/mine")
        assert s._command("/mine dig").startswith("Not done") and s._command("/mine put").startswith("Not done")
        give(g, [(GUN, 15), (NAILS, 4)])
        assert "It still lacks" in s._command("/mine put gunpowder") and part.stock == {GUN: 15.0}
        assert s._command("/mine put gunpowder").startswith("Not done") and s._command("/mine put a horse").startswith("Not done")
        assert "Nails" in s._command("/mine put nails") and part.stock[NAILS] == 4
        assert s._command("/mine jump").startswith("Not done")
        assert "Taken back" in s._command("/mine back nails") and NAILS not in part.stock and part.stock[GUN] == 15
        g.play(seconds=1.0)
        s.trade.giver.give, real = (lambda *a: (_ for _ in ()).throw(ValueError("no room"))), s.trade.giver.give
        assert s._command("/mine back").startswith("Not done") and part.stock == {GUN: 15.0}, "no room: it stays"
        s.trade.giver.give = real
        x, y, z = s.world.player.position
        s.world.player.position = (x - 3000, y, z)
        assert s._command("/mine put").startswith("Not done") and s._command("/mine back").startswith("Not done"), "too far away"
        s.world.player.position = (x, y, z)
        part.level = part.told = mine.LEVELS
        assert s._command("/mine put").startswith("Not done") and "stockpile" not in part.text() and not M.rows(part)
        assert not g.faults.lines, g.faults.lines
    print("the command: OK")


def test_saved_and_taken_down():
    from tests.test_world_start import Clock, One
    kept = dict(os.environ)
    env = {**switches(), **QUIET, "ALTA_MINE": "1", "ALTA_MINE_STOCKPILE": "1", "ALTA_SAVE_WORLD": "1"}
    env.pop("ALTA_SAVE", None)
    try:
        with Clock() as clock:
            building._data = None
            v = One("mine_stockpile", clock, **env).join()
            g = SimpleNamespace(server=v.s, play=lambda seconds=0.3: v.play(None, seconds))
            number, part = build(g), v.s.trade.mine
            part.stock = {GUN: 6.0}
            v.play(None, 1.0)
            v.leave()
            v.join(None)
            assert v.s.trade.mine.stock == {GUN: 6.0}
            (number,) = v.s.trade.mine.entrances()
            v.s.trade.placing.take(number)
            assert v.s.trade.mine.stock == {GUN: 6.0}, "it belongs to the ranch"
            v.leave()
            building._data = None
            v = One("mine_stockpile", clock, **env).join(None)
            part = v.s.trade.mine
            assert part.stock == {GUN: 6.0} and part.dump()["stock"] == {GUN: 6.0}
            for bad in ({"stock": 3}, {"stock": {"x": "y"}}, {"stock": {"x": -1}}):
                try:
                    part.load({"level": 2, **bad})
                except (ValueError, TypeError, AttributeError):
                    pass
                else:
                    raise AssertionError(bad)
            assert part.stock == {GUN: 6.0} and part.level == 1, "a bad save changes nothing"
            v.leave()
    finally:
        os.environ.clear()
        os.environ.update(kept)
    print("left, taken down, started anew: OK")


def test_off():
    with started() as g:
        s = g.server
        number, part = build(g), s.trade.mine
        face(g, number)
        assert "stock" not in part.dump() and "/mine dig" in part.text() and "stockpile" not in part.text()
        g.play(F, seconds=0.15)
        g.play(seconds=0.2)
        assert "Dig level 2" in every_row(g)
        assert s._command("/mine put").startswith("Not done")
        part.load({"level": 1, "told": 1, "stock": {GUN: 6}})        # saved with the switch on: kept, not used
        assert part.dump()["stock"] == {GUN: 6.0}
    print("off: as before: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or any(a in name for a in sys.argv[1:])):
            test()
