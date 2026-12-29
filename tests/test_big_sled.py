"""The big log sled behind a horse (ALTA_BIG_SLED, ds/world/big_sled.py) in the whole server. Offline.
`python tests/test_big_sled.py [name]`."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import big_sled as S, building, horses, prompts  # noqa: E402
from ds.world.horse_window import Offer, random_look  # noqa: E402
from ds.world.timber import Piece  # noqa: E402
from ds.world.trade import data  # noqa: E402
from tests.test_company_ranch import Land  # noqa: E402
from tests.test_horses import CASH  # noqa: E402

F, SHIFT = 25, 18


def horse(g, strength=5):
    s = g.server
    s.panels.purse.amounts[CASH] = 9000.0
    s.stable.near_keeper = None
    s.stable.load({})                                    # the horse of the test before comes along in one run (gameplay._last)
    x, y, z = s.world.player.position
    said = s.stable.buy("horse", offer=Offer("horse", {**{k: 1 for k in horses.STATS}, "strength": strength}, 100.0, random_look()), place=(x, y + 300.0, z))
    assert "bought" in said, said
    return s.stable.animal


def goods():
    return next(g for g in data()["shops"]["stables"]["groups"] if g["title"] == "Goods")["tables"]


def test_pull_load_and_lose():
    with Land(ALTA_BIG_SLED="1") as g:
        s, t = g.server, g.server.timber
        assert S.TABLE in goods()
        row, = s.trade.shops._fill({"tables": [S.TABLE], "limited": False}, 1)
        assert row.key == S.KEY and data()["prices"][S.KEY]["buy"] == 50.0, "the stables sell it"
        n = g.put(S.KEY)
        assert g.up[n] == S.KEY and prompts.shown(s.world, n).kind == "sled"
        thing = s.world.things[n]
        g.before(n)
        g.tap(F)
        assert t.tow is None and t.hitched is None and "horse" in g.red[-1], g.red
        a = horse(g, 1)
        s.stable.follow(True)
        a.place = tuple(thing.place)
        s.stable._put(a.place)
        g.before(n), g.tap(F)
        assert t.hitched == (n, a.id) and not a.following and s.stable.pull_share == 0.8 and s.riding.speeds()[0] == 750 * 0.8
        x, y, z = thing.place
        for far in range(100, 2000, 100):                # the horse walks on, step by step
            s.stable._put((x, y + far, s.world.approximate_ground_height(x, y + far)))
            g.play(seconds=0.1)
        gone = math.dist(thing.place[:2], a.place[:2])
        assert t.hitched and 780 <= gone <= 801, gone
        # logs
        for i in range(S.HOLDS):
            t.logs.append(Piece(tuple(thing.place), 0.0, ["log", 10.0, []], sled=n))
        g.play(seconds=1.0)
        shown = [p for p in t.load_of(n) if p.number is not None]
        assert len(t.load_of(n)) == 40 and len(shown) <= S.DRAWN, len(shown)
        assert t.holds(n) == 40
        s.world.player.position = (thing.place[0] - 150.0, thing.place[1], g.home[2])
        saved = t.dump()
        t.restore(saved)
        assert len(t.load_of(n)) == 40, "saved and back on the sled"
        s.stable._put((x, y + 9000.0, z))
        g.play(seconds=0.2)
        assert t.hitched is None and s.stable.pull_share == 1.0 and not s.stable.hitched, "the rope is lost"
        assert len(t.load_of(n)) == 40
        g.fine()


def test_let_go_and_put_back():
    with Land(ALTA_BIG_SLED="1") as g:
        s, t = g.server, g.server.timber
        n = g.put(S.KEY)
        a = horse(g)
        x, y, z = s.world.things[n].place
        s.stable._put((x + 250.0, y + 250.0, z))         # beside it: the button in front of him is the sled's
        g.before(n), g.tap(F)
        assert t.hitched and s.stable.pull_share == 1.0
        g.play(seconds=0.5), g.before(n), g.tap(F)
        assert t.hitched is None
        g.before(n), g.tap(F)
        assert t.hitched
        s.stable.hurt(9999.0)
        g.play(seconds=0.2)
        assert t.hitched is None, "a horse that goes down lets it go"
        s.trade.placing.take(n)
        g.play(seconds=1.0)
        assert g.bag().get(S.KEY) == 1, g.bag()
        g.fine()


def test_a_kept_sled_is_as_big():
    from ds.world import local_world
    with Land(ALTA_BIG_SLED="1") as g:
        n = g.put(S.KEY)
        thing = g.server.world.things[n]
        keeper = object.__new__(local_world.LocalWorld)
        keeper.placing, keeper.world = g.server.trade.placing, g.server.world
        before, scales, add = set(g.up), [], g.server.world.add_thing
        g.server.world.add_thing = lambda spawn: (scales.append(spawn.scale), add(spawn))[1]
        keeper._place({"key": S.KEY, "place": [thing.place[0] + 900.0, *thing.place[1:]], "yaw": 0.0})
        new, = set(g.up) - before
        del g.server.world.add_thing
        assert g.server.world.things[new].key == thing.key and scales == [(2.0, 2.0, 2.0)], scales
        g.fine()


def test_off():
    building._shared.pop(S.KEY, None)                    # a new server reads the tables anew; here the tests before left their row in them
    data()["placed"].pop(S.KEY, None)
    with Land(ALTA_BIG_SLED="0") as g:
        assert data()["placed"].get(S.KEY) is not S.ROW and S.TABLE not in goods(), (data()["placed"].get(S.KEY), goods())
        try:
            g.put(S.KEY)
        except Exception as ex:  # noqa: BLE001
            assert "cannot" in str(ex), ex
        else:
            raise AssertionError("it stands")
        small = g.put("log_sled")
        g.before(small), g.tap(F)
        assert g.server.timber.tow == small and g.server.timber.holds(small) == 8, "the small one is as it was"
        g.fine()


if __name__ == "__main__":
    wanted = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not wanted or any(w in name for w in wanted)):
            test()
            print("ok", name)
    print("all passed")
