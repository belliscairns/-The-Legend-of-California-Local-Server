"""The people of the settlements (ds/world/townsfolk.py). Standalone: python tests/test_townsfolk.py"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import outposts, terrain, townsfolk as T, wildlife  # noqa: E402
from ds import normal_start  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

ON = {"ALTA_OUTPOSTS": "1", "ALTA_TOWNSFOLK": "1"}
_table = outposts.table
OWN = {k: v for k, v in _table().items() if k not in ("outposts", "points", "seed")}      # a world nobody has read


class own:
    def __enter__(self):
        outposts.table = lambda path=None: OWN

    def __exit__(self, *_):
        outposts.table = _table


def there(folk, what=None):
    return [p for rows in folk.posts.values() for p in rows if p.number is not None and what in (None, p.what)]


def go(g, at, seconds=3.0):
    g.server.world.player_moved((at[0], at[1], at[2]))
    g.play(seconds=seconds)


def real(world):
    """Places as poi_peek.py would have read them, on a flat piece of land inland."""
    x, y, z = world.start
    return dict(outposts.table(), seed=622, outposts={"Outpost_Horse": [[x + 60_000, y, z + 500, 90.0]]},
                points={"WesternTown": [[x - 60_000, y, z + 500, 0.0]]})


def test_off_without_the_switch():
    with Started(ALTA_OUTPOSTS="1") as g:
        assert not hasattr(g.server.world, "townsfolk")


def test_no_horses_on_the_hills():
    assert "horse" not in wildlife.DEFAULT
    assert "ALTA_SPAWNS" not in {**normal_start.NORMAL, **normal_start.WITH_ZONES}, "nothing is placed at the start"
    for text in (normal_start.TEST_THINGS,):
        at = {i.split("+@")[0]: tuple(map(float, i.split("+@")[1].split(",")[:2])) for i in text.split("|")}
        assert math.dist(at["horse"], at["vendor_stable"]) < 500


def test_the_keeper_comes_and_goes():
    with own(), Started(**ON) as g:
        w = g.server.world
        folk, home, first = w.townsfolk, w.player.position, outposts.of(w).starter()
        g.play(seconds=4.0)
        assert not there(folk)
        go(g, first.at)
        keeper, = there(folk, "keeper")
        thing = w.things[keeper.number]
        assert abs(thing.place[2] - terrain.land().at(*thing.place[:2])) < 1.0, "no building there: he stands on the ground"
        assert g.server.trade.shops.keeper(keeper.number), "one can trade with him"
        go(g, home)
        assert not there(folk) and keeper.number is None
        go(g, first.at)
        assert there(folk, "keeper") and not g.faults.lines, g.faults.lines


def test_real_places():
    with Started(**ON) as g:
        w = g.server.world
        keep, outposts.table = outposts.table, lambda path=None, d=real(w): d
        try:
            made = outposts.from_env(w, None)
        finally:
            outposts.table = keep
        folk = w.townsfolk
        assert folk.outposts is made and made.source == "read" and sum(m is folk for m in w.life.managers) == 1
        stables, = made.outposts()
        go(g, stables.at)
        assert len(there(folk, "keeper")) == 1 and len(there(folk, "horse")) == T.HORSES
        horse = there(folk, "horse")[0]
        g.play(seconds=6.0)
        assert math.dist(w.things[horse.number].place, horse.at) < 1.0, "it stays in its stall, at the stall's height"
        town = next(p for p in made.places if p.kind == "WesternTown")
        go(g, town.at)
        men = there(folk, "guard")
        assert 1 <= len(men) <= T.GUARDS and not there(folk, "horse"), len(men)
        w.remove_thing(men[0].number)                    # shot, and taken away
        g.play(seconds=2.0)
        assert men[0].number is None and men[0].not_before > 0
        assert not g.faults.lines, g.faults.lines


def test_the_places_of_world_622():
    """Read from the running game on 23 December 2026: the game's own log says 38 outposts too."""
    with Started(**ON) as g:
        w = g.server.world
        made = outposts.of(w)
        assert made.source == "read" and len(made.outposts()) == 38 and len(made.places) == 416
        assert not [p.name for p in made.outposts() if not [q for q in T.posts_of(p) if q.what == "keeper"]]
        near = sorted((abs(terrain.land().at(*p.at[:2]) - p.at[2]) for p in made.places if terrain.land().at(*p.at[:2]) is not None))
        assert near[len(near) // 2] < 100, "they stand on this server's land"
        empty = [p.kind for p in made.places if p.what != "outpost" and not T.posts_of(p, terrain.land().at)]
        assert not empty, set(empty)
        shop = made.nearest(*w.start[:2])
        go(g, shop.at)
        assert there(w.townsfolk, "keeper") and not g.faults.lines, g.faults.lines


def test_a_kept_world_keeps_them():
    with own(), Started(ALTA_WORLD_START="1", **ON) as g:
        w = g.server.world
        go(g, outposts.of(w).starter().at, 4.0)
        folk, (keeper,) = w.townsfolk, there(w.townsfolk, "keeper")
        g.server.end_join()
        assert keeper.number in w.things
        outposts.from_env(w, None)
        assert w.townsfolk is folk and sum(isinstance(m, T.Townsfolk) for m in w.life.managers) == 1


def test_nobody_sells_by_night():
    with own(), Started(**ON) as g:
        w = g.server.world
        folk, first = w.townsfolk, outposts.of(w).starter()
        go(g, first.at)
        assert there(folk, "keeper")
        was, w.clock = w.clock, 2500.0                    # behind the world's back: only the look of the townsfolk is asked
        folk.step(2500.0, *first.at[:2])
        assert not there(folk, "keeper") and not there(folk, "horse")
        w.clock = 3100.0
        folk.step(3100.0, *first.at[:2])
        assert there(folk, "keeper")
        w.clock = was


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
