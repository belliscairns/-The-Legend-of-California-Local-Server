"""/teleport (ds/world/teleport.py). Needs data/ (the places and the height map), like the other tests of the things of the game.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_teleport.py"""
import math
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import outposts, settlement_ground, teleport as T, terrain, waymarks  # noqa: E402
from test_commands import START, at_work, game  # noqa: E402


class there:
    """A game with the places of the map, and the names the game gives them."""
    def __enter__(self):
        self.work, self.before = at_work(), os.environ.get("ALTA_DISCOVER")
        self.work.__enter__()
        os.environ["ALTA_DISCOVER"] = "1"
        ds, c = game()
        moved = []
        ds.world.move_body = lambda place: moved.append(place) or True
        ds.world.outposts = outposts.make(START)
        return ds, c, moved

    def __exit__(self, *_):
        os.environ.pop("ALTA_DISCOVER") if self.before is None else os.environ.__setitem__("ALTA_DISCOVER", self.before)
        self.work.__exit__()


def test_the_list():
    with there() as (ds, c, moved):
        places = ds.world.outposts.places
        assert all(any(T._in(p, w) for w in T.GROUPS) for p in places), "every place is in a list"
        assert all(any(T._in(p, w) for p in places) for w in T.GROUPS), "no list is empty"
        said = c.answer("/teleport list")
        assert said == c.answer("/teleport") and all(w in said for w in T.GROUPS) and str(len(places)) in said, said
        said = c.answer("/teleport list shops")
        assert "38 in all" in said and said.startswith("1: Napa Millworks (wood store, danger 1), 520 m north-west") and "/teleport list shops 2" in said, said
        assert c.answer("/teleport list shops 4").startswith("37: ") and "has 4 pages" in c.answer("/teleport list shops 5")
        assert "danger 1" in c.answer("/teleport list danger 1") and "danger 2" not in c.answer("/teleport list danger 1")
        assert not moved
    print("/teleport list: the words, the places with numbers, pages, danger: OK")


def test_going_there():
    with there() as (ds, c, moved):
        assert c.answer("/teleport 1").startswith("Not done: the numbers are those of a list")
        c.answer("/teleport list shops")
        said, first = c.answer("/teleport 1"), next(p for p in ds.world.outposts.places if p.name == "Napa Millworks")
        assert said.startswith("You are at Napa Millworks (danger 1). It is "), said
        assert 3000 < math.dist(moved[-1][:2], first.at[:2]) < 5500
        assert "Not done" in c.answer("/teleport 99")
        assert c.answer("/teleport Legion Sangre").startswith("You are at Legión Sangre Hideout")
        assert c.answer("/teleport blackwel").startswith("You are at Blackwell")          # a part of the name
        assert "Blackwell" in c.answer("/teleport blackwall") and "Not done" in c.answer("/teleport blackwall")
        seen = set()
        for _ in range(20):                              # said again it goes on to another one
            seen.add(c.answer("/teleport saloon").split(". It is")[0] + str(moved[-1]))
        assert len(seen) == sum(T._in(p, "saloons") for p in ds.world.outposts.places) == 20, seen
        assert "(danger 4)" in c.answer("/teleport mines danger 4") and "1 to 4" in c.answer("/teleport danger 7")
        left = moved[-2]
        c.answer("/teleport back")
        assert moved[-1] == left
        c.answer("/teleport start")
        assert moved[-1][:2] == tuple(ds.world.start_place()[:2])
    print("/teleport: by number, name, kind and danger, on to the next, back and start: OK")


def test_every_place_has_good_ground():
    with there() as (ds, c, moved):
        land, bad, far = terrain.land(), [], []
        for p in ds.world.outposts.places:
            at = T.spot(ds.world, p.at, p.yaw, T._half(p))
            if at is None:
                bad.append(p.name)
                continue
            assert land.usable(*at[:2]) and abs(at[2] - 15.0 - land.at(*at[:2])) < 1.0, (p.name, "the height map's own ground")
            far.append((math.dist(at[:2], p.at[:2]) - T._half(p), p.name))
        assert not bad, bad
        assert max(far)[0] < 10_000, max(far)
    print(f"all {len(far)} places have dry, level ground beside them, outside the shaped land; the farthest off: {max(far)}: OK")


def test_your_own():
    with there() as (ds, c, moved):
        assert "no waypoint" in c.answer("/teleport waypoint") and "no ranch" in c.answer("/teleport ranch") and "no job" in c.answer("/teleport job")
        before, waymarks._now = waymarks._now, SimpleNamespace(waypoint=(-282037.5, -80000.0, 0.0))
        claim = SimpleNamespace(kind="ranch", place=(-265000.0, -89000.0, 500.0), yaw=30.0, half=3200.0)
        ds.trade = SimpleNamespace(placing=SimpleNamespace(building=SimpleNamespace(claims=lambda: [claim])))
        try:
            assert c.answer("/teleport waypoint").startswith("You are at your waypoint") and math.dist(moved[-1][:2], (-282037.5, -80000.0)) < 10_000
            assert c.answer("/teleport ranch").startswith("You are at your ranch") and math.dist(moved[-1][:2], claim.place[:2]) > claim.half
        finally:
            waymarks._now = before
        ds.world.outposts = None
        assert "ALTA_OUTPOSTS=1" in c.answer("/teleport towns")
        ds.world.health.current = 0
        assert "you are down" in c.answer("/teleport start")
    print("/teleport waypoint and ranch, and what it says when there is none: OK")


if __name__ == "__main__":
    for test in (test_the_list, test_going_there, test_every_place_has_good_ground, test_your_own):
        test()
