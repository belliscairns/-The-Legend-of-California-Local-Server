"""Wood and stone on the shore (ds/world/beach.py). Standalone: python tests/test_beach.py"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import beach as B, terrain  # noqa: E402
from tests.test_trade_play import F, Started  # noqa: E402

BAD = ("BEACH", "WORLD", "failed", "PRODUCER", "message")


def shown(b):
    return [f for f in b.finds if f.number is not None]


def stand_at(g, find):
    """The player beside it, looking at it."""
    x, y, z = find.place
    g.server.world.player.position = (x - 100, y, z)


def faults(g):
    return [x for x in g.faults.lines if any(w in x for w in BAD)]


def test_off_without_the_switch():
    with Started() as g:
        assert g.server.beach is None
        assert g.say("/shore").startswith("Not done")


def test_they_lie_on_the_sand():
    with Started(ALTA_BEACH="1") as g:
        b, land = g.server.beach, terrain.land()
        g.play(seconds=3.0)
        assert len(b.finds) >= 40 and len(shown(b)) >= 8, (len(b.finds), len(shown(b)), g.faults.lines)
        assert {"DebrisWood", "Rock"} <= {f.kind for f in shown(b)}
        for f in b.finds:
            assert B.LOW <= f.place[2] <= B.HIGH and land.slope(*f.place[:2]) <= B.STEEP
        assert sum(b._far(f) < 1500 for f in shown(b)) >= 6, "they must be seen from where one wakes up"
        assert not faults(g), g.faults.lines
        print("   ", g.say("/shore"), "|", len(g.server.world.things), "things in the world")


def test_the_wild_animals_know_the_room_is_taken():
    for more in ({}, {"ALTA_WORLD_START": "1"}):
        with Started(ALTA_BEACH="1", **more) as g:
            assert g.server.world.life.interest.spare_bits >= 5000, "else they are shown where there is no room, and are lost"
            g.play(seconds=8.0)
            assert not g.faults.lines, g.faults.lines


def test_f_picks_up_and_the_tutorial_counts():
    with Started(ALTA_BEACH="1", ALTA_TUTORIAL="1") as g:
        b, t = g.server.beach, g.server.tutorial
        g.say("/clearinventory", 1.0)
        first = t.tips[0]["key"]
        for n in range(1, 4):
            find = next(f for f in shown(b) if B.KINDS[f.kind][2])
            number = find.number
            stand_at(g, find)
            g.play(seconds=0.1)
            g.play(F, seconds=0.2)
            g.play(seconds=2.0)
            assert number not in g.server.world.things, g.faults.lines
            assert t.counts[first][0] == n, (t.counts[first], n)
        rock = next(f for f in shown(b) if f.kind == "Rock")
        before = g.bag().get("stone", 0)
        stand_at(g, rock)
        g.play(seconds=0.1), g.play(F, seconds=0.2), g.play(seconds=2.0)
        assert g.bag().get("stone", 0) > before, g.bag()
        assert g.bag().get("timber_base", 0) + g.bag().get("cloth", 0) >= 1, g.bag()
        g.play(seconds=3.0)
        assert first in t.done, "three pieces of debris are the first step"
        assert not faults(g), g.faults.lines
        print("   ", g.bag())


def test_one_press_is_one_find():
    with Started(ALTA_BEACH="1") as g:
        b = g.server.beach
        stand_at(g, shown(b)[0])
        g.play(seconds=0.1)
        g.play(F, seconds=1.0)                           # held down
        assert sum(f.back is not None for f in b.finds) == 1


def test_a_full_backpack_loses_nothing():
    with Started(ALTA_BEACH="1") as g:
        b = g.server.beach
        rock = next(f for f in shown(b) if f.kind == "Rock")
        stand_at(g, rock)
        real, b.giver = b.giver, type("Full", (), {"give": lambda self, *a: (_ for _ in ()).throw(ValueError("no room"))})()
        assert b.nearest() is not None
        b.pick(rock)
        held = list(rock.holds)
        assert held and rock.back is None
        g.play(seconds=2.0)
        assert rock.number is not None, "it lies there again"
        b.giver, before = real, g.bag().get("stone", 0)
        b.pick(rock)
        g.play(seconds=1.0)
        assert g.bag().get("stone", 0) == before + held[0][1]


def test_they_follow_the_walk_and_come_back():
    with Started(ALTA_BEACH="1") as g:
        b, w = g.server.beach, g.server.world
        home, gone = w.player.position, shown(b)[0]
        stand_at(g, gone)
        b.pick(gone)
        g.play(seconds=12.0)
        assert gone.back is not None and gone.number is None, "not while somebody is within 50 m"
        far = max(b.finds, key=lambda f: math.dist(f.place[:2], home[:2]))
        w.player.position = far.place
        for _ in range(12):
            b.look()
        assert far.number is not None and len(shown(b)) <= b.shown
        assert gone.back is None, "back once the player is away"
        w.player.position = home
        for _ in range(12):
            b.look()
        assert min(b._far(f) for f in shown(b)) < 1200
        assert not faults(g), g.faults.lines


def test_go_leads_there_from_far_inland():
    with Started(ALTA_BEACH="1") as g:
        s, asked = g.server, []
        s.world.player.position = (-264178.0, -124668.0, 3304.0)     # run 152641: a saved place 400 m from the shore
        for _ in range(12):
            s.beach.look()
        assert not shown(s.beach)
        s.commands.cmd_tp = lambda where: asked.append(where) or "moved"
        s.commands.cmd_shore("go")
        x, y = map(float, asked[0].split())
        assert any(math.dist((x + 150, y), f.place[:2]) < 2 for f in s.beach.finds), asked


def test_sticks_and_rocks_lie_inland_too():
    from ds.world import producer as P
    with Started(ALTA_BEACH="1", ALTA_STICKS="1") as g:
        b, w, land = g.server.beach, g.server.world, terrain.land()
        g.play(seconds=2.0)
        assert P.ANNOUNCED[13020] == P.ds_asset_id(B.STICK)
        w.player.position = (-264178.0, -124668.0, 3304.0)             # run 152641: a hill 400 m from the shore
        g.play(seconds=8.0)
        here = shown(b)
        assert {"Branch", "Rock"} == {f.kind for f in here} and len(here) >= 8, [(f.kind, b._far(f)) for f in here]
        assert sum(b._far(f) < 3000 for f in here) >= 3, "some lie close by"
        assert all(abs(f.place[2] - land.at(*f.place[:2])) < 1 for f in here)
        places = {f.place for f in here}
        for kind, item in (("Branch", "timber_base"), ("Rock", "stone")):
            find, before = next(f for f in shown(b) if f.kind == kind), g.bag().get(item, 0)
            stand_at(g, find)
            g.play(seconds=0.2), g.play(F, seconds=0.2), g.play(seconds=2.0)
            assert g.bag().get(item, 0) > before, (kind, g.bag())
            assert find.back > w.clock + 200, "back after minutes, not seconds"
        w.player.position = (-250000.0, -124668.0, 3304.0)
        g.play(seconds=8.0)
        assert not places & {f.place for f in shown(b)}
        w.player.position = (-264178.0, -124668.0, 3304.0)
        g.play(seconds=8.0)
        assert len(places & {f.place for f in shown(b)}) >= len(places) - 4, "the same ones lie there again"
        assert len(b.finds) < 200 and not faults(g), g.faults.lines


def test_a_kept_world_keeps_them():
    with Started(ALTA_BEACH="1", ALTA_WORLD_START="1") as g:
        s = g.server
        b = s.beach
        taken = shown(b)[0]
        stand_at(g, taken)
        b.pick(taken)
        g.play(seconds=2.0)
        numbers = {f.number for f in shown(b)}
        s.end_join()
        assert numbers <= set(s.world.things), "what lies on the shore is the world's"
        s.world.step(1.0), s.world.step(1.0)             # nobody is in: it goes on without a player
        b.joined(None, None)
        assert s.beach is b and not faults(g), g.faults.lines


def test_a_world_started_before_anybody_is_there():
    """As run_everything.bat does it: the shore is made with nobody in, the first game picks up from it."""
    from ds.world import spawns
    from tests import test_trade_play as T
    real = T.new_server

    def early():
        server = real()
        server.world.start = server.world.start or spawns.COAST_SPAWN
        assert server.start_world_early() and server.beach is not None and server.beach.giver is None
        return server
    T.new_server = early
    try:
        with Started(ALTA_BEACH="1", ALTA_WORLD_START="1") as g:
            b = g.server.beach
            assert b.giver is not None and len(shown(b)) >= 6, len(shown(b))
            rock, before = next(f for f in shown(b) if f.kind == "Rock"), g.bag().get("stone", 0)
            stand_at(g, rock)
            g.play(seconds=0.1), g.play(F, seconds=0.2), g.play(seconds=2.0)
            assert g.bag().get("stone", 0) > before and not faults(g), (g.bag(), g.faults.lines)
    finally:
        T.new_server = real


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
