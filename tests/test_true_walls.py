"""ds/world/true_walls.py: the real walls of the settlements stop the player's shots too, and what is open there is open (bug 55 of 26
December 2026: "my shots go through outposts and all buildings"). Offline, with the game's own shapes in data/settlement_walls.bin.
`python tests/test_true_walls.py [part of a name]`"""
import json
import math
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import combat as C, cover, foliage, hooks, outposts, place_walls, true_walls as T      # noqa: E402
from tests.support import env, run                                                                   # noqa: E402

ON = dict(ALTA_COVER="1", ALTA_PLACE_WALLS="1", ALTA_PLACE_GROUND="1", ALTA_GROUND_SPOTS="1")          # as in the owner's start file
RIFLE = C.Shot(50.0, 40_000.0, 1_000.0, 5_000.0)
DOORS = json.loads((T.FILE.parent / "settlement_doors.json").read_text(encoding="utf-8"))["places"]
WIDTH = 135.6                                            # as doors.WIDTH
foliage.FILE = Path("no such file.json")                  # no tree stands in the way here


class Bare(C.Combat):
    """The real combat.trace, with what combat.from_env hangs on it."""

    def __init__(self):
        self.world = type("W", (), {"player": None, "things": {}})()
        self.ground, self.bandits, self.gather = None, type("B", (), {"sees": lambda self, mind, feet: True})(), None
        cover.hook(self)
        place_walls.hook(self)


def there(kind, x, y, z, number=0):
    """A spot of the first place of this kind, in the world."""
    table = outposts.table()
    ox, oy, oz, yaw, *_ = (table["outposts"] if kind in table["outposts"] else table["points"])[kind][number]
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return ox + x * c - y * s, oy + x * s + y * c, oz + z


def shoot(combat, kind, eye, feet, shot=RIFLE):
    """The player shoots at the body of a man (number 700) who stands at `feet`; both in the place's own numbers."""
    a, b = there(kind, *eye), there(kind, *feet)
    way = [q - p for p, q in zip(a, (b[0], b[1], b[2] + 110.0))]
    size = math.hypot(*way)
    return combat.trace(a, tuple(v / size for v in way), shot, [(700, b, (C.HEAD, C.BODY))])[0]


def doorway(row):
    """(the middle of the doorway on the floor, the way through it)."""
    _sort, x, y, z, yaw = row
    a = math.radians(yaw)
    return (x - math.sin(a) * WIDTH / 2, y + math.cos(a) * WIDTH / 2, z), (math.cos(a), math.sin(a))


def test_the_players_shot_and_a_house():
    """The house of the bug note (an Outlander Hideout, WesternHouseD): a man in it, the player before it."""
    (x, y, z), (u, v) = doorway(DOORS["WesternHouseD"][1])
    inside, outside = (1, -1) if T.kind("WesternHouseD").meets((x + u * 60, y + v * 60, z + 100), (x + u * 60, y + v * 60, z + 1500)) else (-1, 1)
    man = x + u * 200 * inside, y + v * 200 * inside, z
    before, aside = [(x + u * 500 * outside - v * d, y + v * 500 * outside + u * d, z + 160) for d in (0, 420)]
    with env(**{**ON, "ALTA_PLACE_WALLS": "0"}):
        assert shoot(Bare(), "WesternHouseD", aside, man) is not None, "how it was: through the wall"
    with env(**ON):
        me = Bare()
        assert shoot(me, "WesternHouseD", aside, man) is None and me.cover.last[1] == "houses", "a wall"
        assert shoot(me, "WesternHouseD", before, man).number == 700, "in at the open door"
        assert shoot(me, "WesternHouseD", (man[0], man[1], z + 160), (*before[:2], z)).number == 700, "and out of it"
        # an arrow is slow and bends
        arrow = C.Shot(50.0, 5_000.0, 1_000.0, 5_000.0)
        assert shoot(me, "WesternHouseD", aside, man, arrow) is None and shoot(me, "WesternHouseD", before, man, arrow) is not None


def test_an_outpost():
    """Each kind of outpost, from 30 m off all round, at men in the middle of it: before not one shot in a hundred was stopped by what stands there."""
    rng, count = random.Random(5), {}
    for word in ("0", "1"):
        with env(**{**ON, "ALTA_PLACE_WALLS": word}):
            me, rng = Bare(), random.Random(5)
            for kind in ("Outpost_General", "Outpost_Weapons", "Outpost_Food", "Outpost_Horse"):
                for _ in range(40):
                    a, r = rng.uniform(0, math.tau), rng.uniform(0, 800)
                    feet = r * math.cos(a), r * math.sin(a), 20.0
                    a = rng.uniform(0, math.tau)
                    hit = shoot(me, kind, (feet[0] + 3000 * math.cos(a), feet[1] + 3000 * math.sin(a), 180.0), feet)
                    count[word] = count.get(word, 0) + (hit is None)
    print("  stopped of 160:", count)
    assert count["1"] > count["0"] + 40


def test_every_doorway_is_open():
    """The doors come from another file of the game (settlement_doors.json): 1,587 of them, and the shapes leave a hole for each. That proves how
    the file is read, the turn of the pieces and their places, all at once."""
    shut, beside, many = [], 0, 0
    for kind, rows in DOORS.items():
        walls = T.kind(kind)
        assert walls is not None, kind
        for row in rows:
            for side in ((-1,) if row[0] == "saloon_a" else (1,)):            # this leaf hangs at the other end, see doors.py
                a = math.radians(row[4])
                cross = lambda along, up: walls.meets(*[(row[1] - math.sin(a) * along * side + math.cos(a) * s, row[2] + math.cos(a) * along * side
                                                         + math.sin(a) * s, row[3] + up) for s in (-70, 70)])
                many += 1
                if any(cross(along, up) for along in (30, 50, 70) for up in (40, 100, 150)):
                    shut.append((kind, *row))
                beside += any(cross(along, 100) for along in (-60, 170))
    print(f"  {many} doorways, {len(shut)} not open, beside {beside} a wall")
    assert many > 1500 and len(shut) <= 2 and beside > 0.85 * many, shut[:5]


def test_no_piece_is_missed():
    """Square by square, the nearest first, finds what a look at every piece finds."""
    rng, hits = random.Random(3), 0
    for kind in ("WesternHouseD", "Outpost_General", "CaveA", "ShipwreckC", "GraveyardB"):
        walls = T.kind(kind)
        for _ in range(40):
            a, b = [(rng.uniform(-1, 1) * walls.reach, rng.uniform(-1, 1) * walls.reach, rng.uniform(0, 500)) for _ in "ab"]
            if _ % 8 == 0:
                b = (a[0], a[1], -500.0) if _ % 16 else (a[0], *b[1:])        # straight down, and along an axis
            d = tuple(q - p for p, q in zip(a, b))
            slow = min((s for s in (walls._piece(n, a, d) for n in range(len(walls.pieces))) if s is not None), default=None)
            fast = walls.meets(a, b)
            assert (slow is None) == (fast is None) and (slow is None or abs(slow - fast[0]) < 1e-9), (kind, a, b, slow, fast)
            hits += fast is not None
    assert hits > 60


def test_round_things_and_triangles():
    assert abs(T._round((-10, 0, 5), (20, 0, 0), (0, 0, 0), (0, 0, 10), 2.0) - 0.4) < 1e-9, "a bar"
    assert T._round((-10, 3, 5), (20, 0, 0), (0, 0, 0), (0, 0, 10), 2.0) is None and T._round((0, 0, 5), (20, 0, 0), (0, 0, 0), (0, 0, 10), 2.0) is None
    assert abs(T._round((0, 0, 20), (0, 0, -20), (0, 0, 0), (0, 0, 10), 2.0) - 0.4) < 1e-9, "on its round end"
    assert abs(T._round((-10, 0, 0), (20, 0, 0), (0, 0, 0), (0, 0, 0), 5.0) - 0.25) < 1e-9, "a ball"
    corners, faces = ((0, 0, 0), (0, 10, 0), (0, 0, 10)), ((0, 1, 2),)
    assert T._faces((-5, 2, 2), (10, 0, 0), corners, faces) == T._faces((5, 2, 2), (-10, 0, 0), corners, faces) == 0.5
    assert T._faces((-5, 8, 8), (10, 0, 0), corners, faces) is None


def test_looks_and_where_a_shot_is_shown_to_end():
    (x, y, z), (u, v) = doorway(DOORS["WesternHouseD"][1])
    with env(**ON):
        me = Bare()
        assert hooks.on(me, "trace").has("cover")
        a, b = [there("WesternHouseD", x + u * d - v * 420, y + v * d + u * 420, z + 160) for d in (500, -500)]
        man = type("M", (), {"eye": lambda self: a})()
        assert not me.bandits.sees(man, (b[0], b[1], b[2] - 160)), "nobody sees through the house"
        way = tuple((q - p) / 1000.0 for p, q in zip(a, b))
        stop = cover.stop(me, a, way, 40_000.0, 1.0)
        assert stop is not None and stop[1] == "houses" and 0.0 < stop[0] * 40_000.0 < 1_000.0, stop
        assert T.covers(*b[:2]) and not place_walls.between(a, b), "nothing is guessed where the walls are known"
        assert T.meets((0.0, 0.0, 0.0), (5_000.0, 0.0, 0.0)) is None, "open land"


def test_without_the_file_or_the_words():
    with env(**{**ON, "ALTA_COVER": "trees"}):
        assert not T.on(), "cover.py would not ask: the guesses stay"
    old, T.FILE = T.FILE, Path("no such file.bin")
    try:
        with env(**ON):
            x, y, *_ = there("ShipwreckC", 0, 0, 0)
            assert not T.covers(x, y) and T.meets((x - 3000, y, 300), (x + 3000, y, 300)) is None and Bare() is not None
    finally:
        T.FILE = old


if __name__ == "__main__":
    run(globals())
