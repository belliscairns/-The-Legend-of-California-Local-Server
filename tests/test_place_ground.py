"""ds/world/place_ground.py: the walls of all kinds of settlement, nobody shut in, and no look through a fence (note 1 of 26 December 2026).
Offline, with a made-up data file: the real one is the game's. `python tests/test_place_ground.py [part of a name]`"""
import base64
import json
import math
import os
import struct
import sys
import tempfile
import zlib
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import cover, outposts, place_ground as P, place_walls as W, settlement_ground as G, townsfolk, true_walls, whole_swing  # noqa: E402,F401
from tests.support import env, run                                                                                # noqa: E402
from tests.test_place_walls import ON, at, wrecks                                                                 # noqa: E402

true_walls.FILE = Path("no such file.bin")                # here the guesses are tried: with the real walls nobody asks for them (test_true_walls.py)
ALL = {**ON, "ALTA_PLACE_GROUND": "1", "ALTA_COVER": "1"}
pack = lambda b: base64.b64encode(zlib.compress(bytes(b), 9)).decode()


def row(cols, rows, walk, things, own=12, ground=0):
    """A place: whole land within `own` cells of the middle; things = [(from column, to, from row, to, top)]."""
    top, land = [P.NOTHING] * (cols * rows), bytearray(cols * rows)
    for j in range(rows):
        for i in range(cols):
            if math.hypot(i + .5 - cols / 2, j + .5 - rows / 2) < own:
                land[j * cols + i] = 255
            for a, b, c, d, z in things:
                if a <= i < b and c <= j < d:
                    top[j * cols + i] = z
    out = dict(cells=cols, why="test", walk=walk, land=pack(land), built=pack(t > ground + 45 for t in top), top=pack(struct.pack(f"<{len(top)}h", *top)))
    if walk:
        out["height"] = pack(struct.pack(f"<{len(top)}h", *[ground] * len(top)))
    return out


class file:
    """data/place_ground.json is this one for a while. The switch is on in there."""

    def __init__(self, kinds):
        self.kinds = kinds

    def __enter__(self):
        self.old, self.folder = P.FILE, tempfile.TemporaryDirectory()
        P.FILE = Path(self.folder.name) / "place_ground.json"
        P.FILE.write_text(json.dumps(dict(kinds=self.kinds)), encoding="utf-8")
        P._file.clear()
        P._made.clear()

    def __exit__(self, *_):
        P.FILE = self.old
        self.folder.cleanup()
        P._file.clear()
        P._made.clear()


# 60 x 40 metres: a hull 10 x 6 m and 5 m high in the middle, a fence 1.2 m high 8 m south of it, 1 m thick, and a palisade of 3 m north
THINGS = [(25, 35, 17, 23, 500), (22, 38, 30, 31, 120), (22, 38, 9, 10, 300)]


def test_off_or_without_a_file_nothing_is_different():
    with file({"ShipwreckC": row(60, 40, True, THINGS), "Barn": row(60, 60, True, [])}):
        for word in ("0", "out", "thin"):
            with env(**{**ALL, "ALTA_PLACE_GROUND": word}):
                assert hasattr(G.kind("ShipwreckC"), "partial") or G.kind("ShipwreckC") is None
                assert G.kind("Barn").__class__ is G.Kind
    old, P.FILE = P.FILE, Path("no such file.json")
    try:
        with env(**ALL):
            assert G.kind("ShipwreckC") is None and G.kind("Barn").__class__ is G.Kind
            assert W.between(at(-700, 700), at(2200, 700)), "today's rule: the shape round its known spots"
    finally:
        P.FILE = old


def test_a_known_place():
    """Not square, turned, and in the land of world 622."""
    with file({"ShipwreckC": row(60, 40, True, THINGS)}), env(**ALL):
        kind, land = G.kind("ShipwreckC"), G.ground()
        assert (kind.cells, kind.rows) == (60, 40) and not hasattr(kind, "partial")
        assert land.usable(*at(900, 0)[:2]) and not land.usable(*at(0, 0)[:2]) and land(*at(900, 0)[:2]) == 0.0
        assert kind.top(0, 0) == 500 and kind.top(900, 0) is None and kind.top(0, 1050) == 120
        for place in wrecks():
            if place.kind == "ShipwreckC":
                for post in townsfolk.posts_of(place):
                    if post.what == "guard":
                        assert land.usable(*post.at[:2]) and abs(post.at[2] - land(*post.at[:2])) < 1, (place.key, post.at)
                        assert not P.shut_in(land, *post.at[:2])


def test_looks_and_shots():
    with file({"ShipwreckC": row(60, 40, True, THINGS)}), env(**ALL):
        assert W.between(at(0, -500, 160), at(0, 500, 160)), "through the hull"
        assert not W.between(at(0, -500, 700), at(0, 500, 700)), "over it"
        assert not W.between(at(900, -500, 160), at(900, 500, 160)), "past it, within the shape round its spots: there is nothing"
        assert W.between(at(0, -600, 160), at(0, -1700, 160)), "a palisade 1 m thick"
        assert not W.between(at(0, 600, 160), at(0, 1700, 160)), "over a fence of 1.2 m"
        assert W.between(at(0, 600, 60), at(0, 1700, 60)), "a man who ducks behind it"
        assert not W.between(at(0, 940, 60), at(0, 1700, 60)), "right beside it: he looks round it"
        with env(ALTA_PLACE_GROUND="kinds"):
            assert not W.between(at(0, -600, 160), at(0, -1700, 160)), "without `thin` only houses count"
            assert W.between(at(0, -500, 160), at(0, 500, 160))


def test_the_players_shots_stay_as_they_were():
    a, b = at(0, -900, 160), at(0, 900, 160)
    for walk in (True, False):
        with file({"ShipwreckC": row(60, 40, walk, THINGS)}), env(**ALL):
            assert W.between(a, b) and cover.Cover(None)._house(a, b) is None and G.ground().bullet(*at(500, 0)[:2]) is None


def test_the_real_file():
    """data/place_ground.json when this PC has it: the 65 kinds as they are, and no wall anywhere near the owner's wreck but the wreck."""
    if not P.FILE.exists():
        print("  no data/place_ground.json here: not looked at")
        return
    rows = json.loads(P.FILE.read_text(encoding="utf-8"))["kinds"]
    today = json.loads(G.FILE.read_text(encoding="utf-8"))["kinds"]
    for name in set(rows) & set(today):
        assert all(rows[name][k] == today[name][k] for k in ("cells", "height", "land", "built")), name
    new = set(rows) - set(today)
    assert len(new) >= 25, len(new)
    with env(**ALL):
        for name in new:
            kind = G.kind(name)
            assert kind is not None and kind.fresh and hasattr(kind, "partial") != rows[name]["walk"], name
            assert 0.01 < sum(kind.built) / len(kind.built) < 0.4, name
        assert W.between(at(-700, 700), at(2200, 700)), "right through the wreck of the bug note"
        assert not W.between(at(-2000, -2000), at(-2000, 2000)), "past it"


def test_walls_without_a_ground():
    with file({"ShipwreckC": row(60, 40, False, THINGS)}), env(**ALL):
        kind, land = G.kind("ShipwreckC"), G.ground()
        assert kind.partial and W.between(at(0, -500, 160), at(0, 500, 160)) and not W.between(at(900, -500, 160), at(900, 500, 160))
        assert not land.usable(*at(900, 0)[:2]) and land.bullet(*at(900, 0)[:2]) is None, "its ground is not known: nobody walks there"
        wild = land._land
        rim = [at(x, y)[:2] for x in range(-2900, 2900, 100) for y in (-1700, 1700)]
        assert not land.usable(*at(0, 0)[:2]) and any(land.usable(*p) for p in rim) and all(land.usable(*p) == wild.usable(*p) for p in rim), "at the rim it is the wild land"


def test_a_ground_that_is_known_stays():
    with file({"Barn": row(60, 60, False, [])}), env(**ALL):
        assert G.kind("Barn").__class__ is G.Kind
    with file({"ShipwreckC": {"cells": 60, "walk": True}}), env(**ALL):
        assert G.kind("ShipwreckC") is None, "a damaged row"


def test_nobody_is_shut_in():
    """A yard of 6 x 6 m between four walls, and a larger one of 14 x 14 m."""
    walls = lambda a, b: [(a, b, a, a + 1, 400), (a, b, b - 1, b, 400), (a, a + 1, a, b, 400), (b - 1, b, a, b, 400)]
    with file({"ShipwreckC": row(60, 60, True, walls(26, 34), own=20)}):
        with env(**ALL):
            land = G.ground()
            here = at(0, 0, 0)
            assert P.shut_in(land, *here[:2]) and not P.shut_in(land, *at(1000, 0)[:2])
            out = land.way_out(here)
            assert out is not None and not P.shut_in(land, *out[:2])
        with env(**{**ALL, "ALTA_PLACE_GROUND": "kinds"}):
            assert G.ground().way_out(here) is None, "without the word `out` he stays"
    with file({"ShipwreckC": row(60, 60, True, walls(22, 38), own=20)}), env(**ALL):
        assert not P.shut_in(G.ground(), *here[:2]), "a yard that one can walk about in"
    with file({"ShipwreckC": row(60, 60, True, [(5, 55, 5, 28, 400), (5, 55, 32, 55, 400), (5, 28, 5, 55, 400), (32, 55, 5, 55, 400)], own=25)}), env(**ALL):
        assert G.ground().way_out(here) is None, "nowhere a way out: he stays"


def test_the_world_as_it_is():
    """The kinds that are known today: hardly anybody is left between walls. MEASURED: 31 before, 4 now, all in the mining complex.
    Since the places have all their men (27 December 2026, place_men.py): 55 before, 7 now of 1845, and still all in the mining complex."""
    names = [n for n in G.kinds() if n and not n.startswith("Outpost")]
    from types import SimpleNamespace as N
    left = {"0": 0, "out": 0}
    for word in left:
        with env(**{**ON, "ALTA_PLACE_GROUND": word, "ALTA_GUARDS_DOWN": "half"}):
            land, posts = G.ground(), []
            for n in names:
                for x, y, z, yaw, *_ in outposts.table()["points"].get(n, ()):
                    place = N(kind=n, key=f"{n}@{int(x)},{int(y)}/0", name=n, at=(x, y, z), yaw=yaw, source="read", what="town", tier=1, reach=0.0)
                    posts += [p.at for p in townsfolk.posts_of(place) if p.what == "guard"]
        with env(**{**ON, "ALTA_PLACE_GROUND": "out"}):
            left[word] = sum(abs(p[2] - land(*p[:2])) <= 50 and P.shut_in(land, *p[:2]) for p in posts)
    print(f"  {len(posts)} guards, shut in: {left['0']} before, {left['out']} now")
    assert left["0"] > 20 and left["out"] <= 0.005 * len(posts)


def test_an_unknown_yard_is_no_house():
    """settlement_floors.py knows some floors of a farmhouse. Until 26 December all the rest of it stopped shots as if it were a house."""
    with env(**{**ON, "ALTA_PLACE_GROUND": "0", "ALTA_COVER": "houses"}):
        x, y, z, yaw, *_ = outposts.table()["points"]["Farmhouse"][0]
        kind, land = G.kind("Farmhouse"), G.ground()
        assert kind.partial and not kind.free(1900, -1900) and not G.solid(kind, 1900, -1900)
        a, b = (x - 3500, y, land.at(x - 3500, y) + 150), (x + 3500, y, land.at(x + 3500, y) + 150)
        assert cover.Cover(None)._house(a, b) is None


if __name__ == "__main__":
    run(globals())
