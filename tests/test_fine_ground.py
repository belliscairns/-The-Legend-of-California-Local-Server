"""The natural ground to the metre (ds/world/terrain.py FineTerrain, ALTA_FINE_GROUND, step 4 of the ground plan of 28 December 2026). Small
made-up files show the arithmetic; the real ones in data/ that nothing but the height changes. How right the heights are is
tests/test_ground_check.py's. No live server. `python tests/test_fine_ground.py [part of a name]`"""
import array
import contextlib
import logging
import math
import os
import random
import struct
import sys
import tempfile
import zlib
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds import switches  # noqa: E402
from ds.world import footing, settlement_ground, terrain as T, true_ground  # noqa: E402
from tests.support import env, run  # noqa: E402

SIDE = T.SIDE
NAME = "ALTA_FINE_GROUND"


def number(i, j):
    """The number of a cell of the made-up ground, by its column and row on the whole map: no two neighbours alike, and x is not y."""
    return (i * 131 + j * 17 + (i * j) % 251) % 5000 + 100


def height(i, j):
    return -2045.0 + number(i, j) * 74100.0 / 65535.0


def write(folder, row, tiles, sea=20, flat=False):
    """ground_1m_<row>.bin with these tiles as land and the others as sea, as the plan's format says it; packed anew here. `flat`: only to be
    opened, quickly made."""
    head, body = struct.pack("<4sHH", b"ALT1", 1, row), b""
    for x in range(16):
        if x in tiles:
            cells = array.array("H", [x + 1]) * (SIDE * SIDE) if flat else array.array("H", (number(x * SIDE + c, row * SIDE + r) for r in range(SIDE) for c in range(SIDE)))
            stream = zlib.compress(cells.tobytes(), 1)
            head += struct.pack("<IIi", 200 + len(body), len(stream), -1)
            body += stream
        else:
            head += struct.pack("<IIi", 0, 0, sea)
    path = Path(folder) / f"ground_1m_{row:02d}.bin"
    path.write_bytes(head + body)
    return path


def place(i, j):
    """x and y of a place given in metres from the corner of the map."""
    return -816000.0 + 100.0 * i, -816000.0 + 100.0 * j


@contextlib.contextmanager
def heard():
    said, listen = [], logging.Handler(logging.INFO)
    listen.emit = lambda record: said.append((record.levelno, record.getMessage()))
    level = T.log.level
    T.log.addHandler(listen), T.log.setLevel(logging.INFO)
    try:
        yield said
    finally:
        T.log.removeHandler(listen), T.log.setLevel(level)


def lands():
    """(the 8 m map, the land to the metre) as the server hands them out."""
    with env(**{NAME: "0"}):
        plain = T.land()
    with env(**{NAME: "1"}):
        fine = T.land()
    assert type(plain) is T.Terrain and type(fine) is T.FineTerrain, "data/terrain_map.bin and data/ground_1m_*.bin belong here"
    return plain, fine


def spots(count, seed=5):
    """Places in clumps of 50 (each clump within one tile or two), all over the map and a little beyond it."""
    rng = random.Random(seed)
    for _ in range(count // 50):
        x, y = rng.uniform(-825_000, 825_000), rng.uniform(-825_000, 825_000)
        for _ in range(50):
            yield x + rng.uniform(-9_000, 9_000), y + rng.uniform(-9_000, 9_000)


def test_the_switch_is_off_by_itself_and_then_it_is_todays_object():
    assert switches.described(NAME)[1] == "off" and switches.described(NAME)[3] == "ds/world/terrain.py"
    before = os.environ.pop(NAME, None)
    try:
        assert type(T.land()) is T.Terrain and T.land() is T._land[0]
    finally:
        if before is not None:
            os.environ[NAME] = before
    plain, fine = lands()
    assert isinstance(fine, T.Terrain) and lands() == (plain, fine), "each is one object for the whole run: the layers are remembered by it"
    assert plain.coarse(-280000.0, -88700.0) == plain.at(-280000.0, -88700.0)


def test_a_metre_is_two_triangles():
    plain, _ = lands()
    with tempfile.TemporaryDirectory() as folder, heard() as said:
        write(folder, 7, (5, 6))
        write(folder, 8, (5,))
        land = T.FineTerrain.over(plain, Path(folder))
        assert len(said) == 1 and "not here for 14 of 16 rows" in said[0][1] and "make_ground.py" in said[0][1], said
        for i, j in ((5 * SIDE + 300, 7 * SIDE + 41), (5 * SIDE, 7 * SIDE), (6 * SIDE - 1, 7 * SIDE + 41), (5 * SIDE + 9, 8 * SIDE - 1)):
            a, b, c, d = height(i, j), height(i + 1, j), height(i, j + 1), height(i + 1, j + 1)
            near = lambda u, v, want: abs(land.at(*place(i + u, j + v)) - want) < 1e-6          # noqa: E731,B023
            assert near(0, 0, a) and near(.5, .5, (a + d) / 2), "a cell's number is the height at its corner; the diagonal is an edge"
            assert near(.5, 0, (a + b) / 2) and near(0, .5, (a + c) / 2), (i, j)
            assert near(.75, .25, a + .75 * (b - a) + .25 * (d - b)) and near(.25, .75, a + .75 * (c - a) + .25 * (d - c)), (i, j)
        assert land.opened == 3
        # the sea is one number and is not unpacked; its neighbour across the edge is asked for
        assert abs(land.at(*place(7 * SIDE + 500, 7 * SIDE + 500)) - (-2045.0 + 20 * 74100.0 / 65535.0)) < 1e-6 and land.opened == 3
        i, j = 7 * SIDE - 1, 7 * SIDE + 77
        assert abs(land.at(*place(i + .5, j)) - (height(i, j) + T.FINE_LOW + 20 * T.FINE_STEP) / 2) < 1e-6
        # a row whose file is not there, and the last metre beside it: the 8 m map, as today
        for x, y in (place(5 * SIDE + 300, 9 * SIDE + 41), place(5 * SIDE + 300, 9 * SIDE - .5), place(3, 3), place(-20, 7 * SIDE + 9)):
            assert land.metre(x, y) is None and land.at(x, y) == plain.at(x, y) is not None and footing.fine(land, x, y) == footing.fine(plain, x, y)
        # what stands there is asked of the 8 m cells: they know nothing of this made-up ground
        x, y = place(5 * SIDE + 300, 7 * SIDE + 41)
        assert land.at(x, y) != plain.at(x, y) == land.coarse(x, y) and land.slope(x, y) == plain.slope(x, y)
        assert land.usable(x, y) is plain.usable(x, y) and land.distance(x, y) == plain.distance(x, y) and land(x, y) == land.at(x, y)


def test_a_damaged_file_is_as_no_file_and_said_once():
    plain, _ = lands()
    x, y = place(5 * SIDE + 300, 7 * SIDE + 41)
    with tempfile.TemporaryDirectory() as folder, heard() as said:
        path = write(folder, 7, (5, 6))
        whole = path.read_bytes()
        for bad in (b"", whole[:100], b"XXXX" + whole[4:], whole[:6] + b"\x08\x00" + whole[8:], whole[:4] + b"\x02\x00" + whole[6:], whole[:-1]):
            path.write_bytes(bad)
            said.clear()
            assert T.FineTerrain.over(plain, Path(folder)) is None and len(said) == 1 and said[0][0] == logging.WARNING, said
        path.write_bytes(whole)                          # the head is good, one stream is not
        begin, = struct.unpack_from("<I", whole, 8 + 12 * 5)
        path.write_bytes(whole[:begin + 50] + b"\xff" * 50 + whole[begin + 100:])
        land = T.FineTerrain.over(plain, Path(folder))
        said.clear()
        assert [land.at(x, y) for _ in range(3)] == [plain.at(x, y)] * 3 and len(said) == 1 and "tile 5 of data/ground_1m_07.bin" in said[0][1], said
        assert abs(land.at(*place(6 * SIDE + 9, 7 * SIDE + 9)) - height(6 * SIDE + 9, 7 * SIDE + 9)) < 1e-6, "the others go on"


def test_another_map_does_not_get_these_metres():
    """The tests' own small maps, or a map that is not there."""
    small = T.Terrain(struct.pack(T.HEADER, T.MAGIC, 2, 2, -2045.0, 72055.0, 0.0, 0.0, 800.0) + bytes(8))
    kept = list(T._land)
    try:
        with env(**{NAME: "1"}), heard() as said:
            for land in (small, None):
                T._land[:] = [land]
                assert T.land() is land and T.land() is land
            assert not [one for one in said if one[0] >= logging.WARNING], said
    finally:
        T._land[:] = kept


def test_nothing_but_the_height_changes_and_the_8_m_points_are_the_same():
    plain, fine = lands()
    other = 0
    for x, y in spots(10_000):
        a, b = plain.at(x, y), fine.at(x, y)
        assert (a is None) == (b is None) and fine.coarse(x, y) == a, "no answer where there is none today"
        assert fine.slope(x, y) == plain.slope(x, y) and fine.usable(x, y) is plain.usable(x, y)
        other += a != b
    assert other > 3_000
    rng = random.Random(3)
    for _ in range(60):                                  # the 8 m map is every 8th number of the metres
        n, m = rng.randrange(0, 2000), rng.randrange(0, 2000)
        for k in range(20):
            x, y = place(8 * (n + k), 8 * m)
            assert abs(fine.metre(x, y) - plain.at(x, y)) < 0.01


def test_the_settlements_over_it_let_stand_where_they_did():
    plain, fine = lands()
    with env(ALTA_PLACE_GROUND="1", ALTA_GROUND_SPOTS="1"):
        old, new = settlement_ground.ground(plain), settlement_ground.ground(fine)
        assert isinstance(old, settlement_ground.Ground) and isinstance(new, settlement_ground.Ground) and old is not new
        from ds.world import outposts
        rng, other = random.Random(11), 0
        some = [p for rows in settlement_ground._places(outposts)["points"].values() for p in rows]
        for px, py, *_ in sorted(rng.sample(some, 60)):
            for _ in range(60):
                x, y = px + rng.uniform(-6_000, 6_000), py + rng.uniform(-6_000, 6_000)
                assert new.usable(x, y) is old.usable(x, y) and new.coarse(x, y) == old.at(x, y) == old.coarse(x, y)
                other += new.at(x, y) != old.at(x, y)
        assert other > 1_000
        assert true_ground.Ground(fine)._shaped() is new, "true_ground.py takes it for the game's own land"


def test_an_outposts_pad_lets_stand_where_it_did():
    plain, fine = lands()
    from types import SimpleNamespace
    from ds.world import outpost_defence, outposts
    rng, other, pads = random.Random(4), 0, 0
    for kind, rows in outposts.table()["outposts"].items():
        if kind not in outpost_defence.grounds():
            continue
        for x, y, z, yaw, *_ in rows:
            old, new = (outpost_defence.Ground(land, SimpleNamespace(kind=kind, at=(x, y, z), yaw=yaw)) for land in (plain, fine))
            pads += abs(new.coarse(x, y) - plain.at(x, y)) > 1.0
            for _ in range(200):
                p = x + rng.uniform(-6_000, 6_000), y + rng.uniform(-6_000, 6_000)
                assert new.usable(*p) is old.usable(*p) and new.coarse(*p) == old.at(*p) == old.coarse(*p), (kind, p)
                other += new.at(*p) != old.at(*p)
    assert other > 1_000 and pads > 10, "coarse() has the pad in it"


def test_who_stands_on_the_metres_is_saved_where_he_stands():
    from types import SimpleNamespace
    from ds.world import persistence
    plain, fine = lands()
    x, y = -290_000.0, -181_000.0
    for word, land, half_under in (("0", plain, persistence.LIFT + 0.5), ("1", fine, 0.0)):
        with env(**{NAME: word}):
            for under, more in ((-3.0, 0.0), (0.5, half_under), (2.0, persistence.LIFT + 2.0)):
                at = x, y, land.at(x, y) - under
                assert abs(persistence.Keeper._firm(SimpleNamespace(stood=None), at)[2] - at[2] - more) < 1e-6, (word, under)


def test_only_so_many_tiles_stay_open_and_too_much_of_it_is_said():
    plain, _ = lands()
    clock, real = [100.0], T.time.monotonic
    with tempfile.TemporaryDirectory() as folder, heard() as said:
        for row in range(3):
            write(folder, row, tuple(range(16)), flat=True)
        land = T.FineTerrain.over(plain, Path(folder))
        said.clear()
        T.time.monotonic = lambda: clock[0]
        try:
            middle = [place((n % 16) * SIDE + 500, n // 16 * SIDE + 500) for n in range(48)]
            for n in range(T.MOST_OPEN):
                land.at(*middle[n])
            assert land.opened == T.MOST_OPEN == 32 and list(land._open) == list(range(32))
            land.at(*middle[0]), land.at(*middle[0])     # used again: now it is not the longest unused
            land.at(*middle[32])
            assert land.opened == 33 and len(land._open) == 32 and 0 in land._open and 1 not in land._open
            land.at(*middle[0])
            assert land.opened == 33
            land.at(*middle[1])
            assert land.opened == 34 and 2 not in land._open
            assert not said, "a player who goes about opens a few, and nobody is told"
            for p in middle:
                land.coarse(*p), land.slope(*p), land.usable(*p)
            assert land.opened == 34, "the 8 m map needs no tile"
            for _ in range(3):
                for p in middle:
                    land.at(*p)
            assert land.opened > 150 and len(land._open) == 32 and len(said) == 1, (land.opened, said)
            assert "64 tiles of the 1 m ground were unpacked within 10 s" in said[0][1] and "test_fine_ground.py:" in said[0][1], said
            clock[0] += 11.0
            for p in middle[:40]:
                land.at(*p)
            assert len(said) == 1, "40 in the next ten seconds are not too many"
        finally:
            T.time.monotonic = real


def test_the_animals_ground_asks_the_metres_and_bends_nothing():
    plain, fine = lands()
    from ds.world.settled import Settled, Wilds
    wilds, bent = Wilds(fine, Settled([])), 0
    for x, y in spots(2_000, 9):
        z = fine.metre(x, y)
        if z is not None:
            assert footing.fine(fine, x, y) == footing.height(fine, x, y) == footing.height(wilds, x, y) == z
            bent += abs(footing.fine(plain, x, y) - plain.at(x, y)) > 0.01
    assert bent > 100, "without the switch the 8 m map is bent as before"
    x, y = -290_000.0, -181_000.0
    with env(ALTA_ANIMAL_GROUND="1", **{NAME: "1"}):
        beside = footing.beside((x, y, fine.at(x, y) + 30.0), x + 250.0, y)
    assert beside[:2] == (x + 250.0, y) and math.isclose(beside[2], fine.at(x + 250.0, y) + 30.0, abs_tol=1e-6)


if __name__ == "__main__":
    run(globals())
