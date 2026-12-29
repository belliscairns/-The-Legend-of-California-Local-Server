"""tools/make_plants.py: the baked plant points of the game's files, written as data/plants_NN.bin and asked again, and what a stored reading
showed of them, written as data/plants_known.json. Without the game: a
made-up tile in the game's own layout goes through the tool's reader, writer and asking side; then the 16 real files, when they are here,
are held against themselves and against the two stored readings. `python tests/test_make_plants.py [part of a name]`"""
import json
import math
import os
import random
import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import make_plants as M  # noqa: E402

A, B, BACK = (0xAAAA0001, 2), (0xBBBB0002, 0), M.BACKGROUND[0]
BOX = (100.0, 200.0, 10.0, 3100.0, 3000.0, 90.0)
OUTSIDE = (-600.0, -600.0, 10.0, 3100.0, 3800.0, 90.0)     # a node whose points may lie outside their own square: as in the game


def blob(nodes, tags=3) -> bytes:
    """One square's blob as the game lays it out, written here from the layout alone (not with the tool's reader). nodes: [(type, key,
    first half, sim, rule, box of 6, [(x, y, z) each 0..1023])]."""
    runs = []
    for n, node in enumerate(nodes):
        if runs and runs[-1][0] == node[0]:
            runs[-1][2] = n + 1
        else:
            runs.append([node[0], n, n + 1])
    points = [p for node in nodes for p in node[6]]
    six = sum(len(node[6]) for node in nodes if node[0] == 6)
    with_sim = sum(1 for node in nodes if node[3] >= 0)
    pad = lambda data: data + bytes(-len(data) % 4)
    out = struct.pack("<6f", -700.0, -700.0, 0.0, 3900.0, 3900.0, 100.0)
    out += struct.pack("<9I", 0xf9f37cd6, len(runs), len(nodes), six, sum(1 for node in nodes if node[0] == 6), with_sim, six, len(points), tags) + b"DCST"
    out += bytes(M.TABLES - len(out))
    out = pad(out + bytes(r[0] for r in runs))
    out += struct.pack(f"<{2 * len(runs)}I", *[r[1] for r in runs], *[r[2] for r in runs])
    out += struct.pack(f"<{len(nodes)}I", *[node[2] for node in nodes]) + struct.pack(f"<{len(nodes)}I", *[node[1][0] for node in nodes])
    out += struct.pack(f"<{len(nodes)}h", *[node[3] for node in nodes]) + struct.pack(f"<{len(nodes)}H", *[node[1][1] for node in nodes])
    out = pad(out + struct.pack(f"<{len(nodes)}H", *[node[4] for node in nodes]) + bytes(2 * len(nodes)))
    out += b"".join(struct.pack("<12f", *node[5], 1.0, 1.0, 1.0, 2.0, 2.0, 2.0) for node in nodes)
    ends = [sum(len(node[6]) for node in nodes[:n + 1]) for n in range(len(nodes))]
    out += struct.pack(f"<{len(nodes)}I", *([0] + ends[:-1])) + struct.pack(f"<{len(nodes)}I", *ends)
    out += struct.pack(f"<{2 * len(nodes)}I", *([0] * len(nodes)), *([tags] * len(nodes)))
    out = pad(out + bytes(5 * six))                       # the five tables of the points of type 6
    out += bytes(4 * six) + bytes(8 * sum(1 for node in nodes if node[0] == 6)) + bytes(6 * with_sim)
    for x, y, z in points:                               # the place: 10 bits a side, spread over the third and fourth pair of bytes
        out += struct.pack("<5H", 0x8080, 0x8080, x | (y & 0x3f) << 10, z | (y >> 6) << 10 | 3 << 14, 0x8080)
    return out + bytes(2 * tags)


def tile(squares) -> bytes:
    """A tile file after its package head: the four hashes, the list of squares, the word, the blobs. squares: [((x, y, z), blob)]."""
    out, where = struct.pack("<H4Ii", 0x0b00, 1, 2, 3, 4, len(squares)), 0
    for (x, y, z), data in squares:
        long = len(data) + (-len(data) % 4)               # the game counts some blobs to the next 4 bytes
        out += struct.pack("<H5i", 0x0700, x, y, z, long, where)
        where += long
    return out + bytes(4) + b"CSTV" + bytes(8) + b"".join(data + bytes(-len(data) % 4) for _, data in squares)


def place(square, box, q) -> tuple:
    """Where a point lies in the world."""
    return tuple(square[n] * M.SIDE + (M.CORNER if n < 2 else 0.0) + box[n] + q[n] / 1023.0 * (box[n + 3] - box[n]) for n in range(3))


SIX = [(0, 0, 0), (1023, 1023, 1023), (500, 100, 7), (20, 900, 512), (700, 700, 700), (64, 63, 1)]
GAME = {                                                 # two tiles, one above the other: square y 31 is the last of row 0, 32 the first of row 1
    (0, 0): [((3, 5, 0), [(6, BACK, 0, -1, 14, BOX, [(1, 1, 1), (2, 2, 2)]), (6, A, 0, -1, 272, BOX, SIX), (1, B, 0x1234, 4, 13, BOX, [(9, 8, 7), (1000, 2, 3)])]),
             ((3, 5, 1), [(1, B, 0x1234, 0, 13, BOX, [(5, 5, 5)])]),
             ((3, 7, 0), [(6, A, 0, -1, 272, OUTSIDE, [(0, 0, 0), (1023, 1023, 5)])]),
             ((3, 31, 0), [(6, A, 0, -1, 272, BOX, [(10, 1020, 0)])]),
             ((9, 9, 0), [(6, BACK, 0, -1, 14, BOX, [(3, 3, 3)])])],
    (0, 1): [((3, 32, 0), [(6, A, 0, -1, 300, OUTSIDE, [(40, 0, 9), (41, 1023, 9)])])],
}
WANTED = {(place(sq, node[5], q), node[1], sq, n, p) for squares in GAME.values() for sq, nodes in squares
          for n, node in enumerate(nodes) if node[1] != BACK for p, q in enumerate(node[6])}


def tiles():
    for (tx, ty), squares in GAME.items():
        yield tx, ty, tile([(sq, blob(nodes, tags=3 if sq != (3, 5, 1) else 1)) for sq, nodes in squares]), 0


def reading(folder: Path) -> Path:
    """A stored reading: six trees on the six points of key A in square (3, 5), five things in square (20, 20) where nothing is baked."""
    on = [list(place((3, 5, 0), BOX, q)) + [1.0] for q in SIX]
    away = [[20 * M.SIDE + M.CORNER + 300.0 * n + 50.0, 20 * M.SIDE + M.CORNER + 100.0, 0.0, 1.0] for n in range(5)]
    file = folder / "foliage_places.json"
    file.write_text(json.dumps({"version": 1, "seed": 7, "areas": [[on[0][0], on[0][1], 75000.0, 6, "then"], [away[0][0], away[0][1], 75000.0, 5, "then"]],
                                "meshes": {"oak": {"kind": "tree", "recipe": "wood"}, "stone": {"kind": "rock", "recipe": "ore"}},
                                "places": {"oak": on, "stone": away}}), encoding="utf-8")
    return file


def made(folder: Path) -> tuple:
    seen = M.Seen(reading(folder))
    got = M.read_map(tiles(), seen, say=lambda _: None)
    site = (3 * M.SIDE + M.CORNER + 1600.0, 5 * M.SIDE + M.CORNER + 1600.0)
    sizes, differ, _ = M.write(got, {A: 11}, seen, [site], 7, folder, say=lambda _: None)
    return got, sizes, differ, M.Plants(folder)


def same(found, wanted) -> bool:
    """The same points (key, square, node, which point), each at the same place to a hundredth of a unit."""
    a, b = sorted(found, key=lambda p: p[1:]), sorted(wanted, key=lambda p: p[1:])
    return len(a) == len(b) and all(p[1:] == q[1:] and all(abs(u - v) < 0.01 for u, v in zip(p[0], q[0])) for p, q in zip(a, b))


def rows(plants, found) -> set:
    table = plants.about()["keys"]
    return {((p.x, p.y, p.z), (int(table[p.key]["key"][:8], 16), int(table[p.key]["key"][9:])), p.square, p.node, p.point) for p in found}


def test_a_made_up_tile_is_read_as_the_game_wrote_it():
    with tempfile.TemporaryDirectory() as folder:
        got, sizes, differ, plants = made(Path(folder))
        count = got["count"]
        assert (count["tiles"], count["squares"], count["nodes"], count["points"], count["keys"], count["failures"]) == (2, 6, 8, 17, 3, 0), count
        assert (count["written points"], count["written nodes"], count["written keys"]) == (14, 6, 2), count
        assert differ == 0 and len(sizes) == 16
        assert sum(plants.row(n).points for n in range(16)) == 14 and plants.row(0).points == 12 and plants.row(1).points == 2
        everything = plants.near(3 * M.SIDE + M.CORNER, 20 * M.SIDE + M.CORNER, 200_000.0)
        assert same(rows(plants, everything), WANTED), sorted(rows(plants, everything))
        # the background key's node is not written, and the numbers of the others keep the gap it leaves
        assert {p.node for p in everything if p.square == (3, 5, 0)} == {1, 2} and not any(p.square == (9, 9, 0) for p in everything)


def test_a_point_outside_its_own_square_is_kept_and_found():
    """No filter 'inside its own square': the game's own boxes reach outside (MEASURED: up to 773 units on the real map)."""
    with tempfile.TemporaryDirectory() as folder:
        got, _, _, plants = made(Path(folder))
        x, y, z = place((3, 7, 0), OUTSIDE, (0, 0, 0))        # 600 units before the square's own corner, both ways: it lies in column (2, 6)
        assert M.column(x, y) == (2, 6) and got["reach"] == 600.0 and plants.row(0).reach == 601.0
        found = plants.near(x, y, 1.0)
        assert len(found) == 1 and found[0].square == (3, 7, 0) and found[0].point == 0 and abs(found[0].x - x) < 0.01, found
        # and over the border of two files: a point of square y 32 (file 1) that lies 600 before it, among the squares of file 0
        x, y, z = place((3, 32, 0), OUTSIDE, (40, 0, 9))
        assert M.column(x, y) == (2, 31)
        found = plants.near(x, y, 1.0)
        assert len(found) == 1 and found[0].square == (3, 32, 0) and abs(found[0].y - y) < 0.01, found


def test_asking_is_the_same_as_looking_at_every_point():
    with tempfile.TemporaryDirectory() as folder:
        _, _, _, plants = made(Path(folder))
        rng = random.Random(5)
        for _ in range(400):
            x, y, r = rng.uniform(-812_000, -796_000), rng.uniform(-803_000, -708_000), rng.choice((1.0, 300.0, 2500.0, 9000.0))
            wanted = {w for w in WANTED if math.hypot(w[0][0] - x, w[0][1] - y) <= r}
            assert same(rows(plants, plants.near(x, y, r)), wanted), (x, y, r)
        assert plants.near(0.0, 0.0, 500.0) == [] and plants.near(-2e6, -2e6, 100.0) == [] and plants.near(2e6, 2e6, 100.0) == []


def test_the_marks_and_what_is_known_of_a_key():
    with tempfile.TemporaryDirectory() as folder:
        _, _, _, plants = made(Path(folder))
        at = lambda i, j: (i * M.SIDE + M.CORNER + 10.0, j * M.SIDE + M.CORNER + 10.0)
        assert plants.marks(*at(3, 5)) == M.NEAR_SITE | M.AS_BAKED          # the site in its middle; six drawn things, each on a baked point
        assert plants.marks(*at(4, 5)) == M.NEAR_SITE and plants.marks(*at(5, 5)) == 0      # 3200 and 6400 from the site
        assert plants.marks(*at(20, 20)) == M.REPLANTED                    # five drawn things and no baked point near any
        assert plants.marks(*at(3, 7)) == 0 and plants.marks(*at(3, 31)) == 0 and plants.marks(-9e9, 0.0) == 0
        a, b = plants.key(0), plants.key(1)
        assert plants.missing() == []
        assert (a["key"], a["type"], a["points"], a["nodes"], a["squares"], a["rules"], a["first"], a["with_sim"]) == ("aaaa0001/2", 6, 11, 4, 4, {"272": 3, "300": 1}, 0, 0), a
        assert a["group"] == "tree" and a["tree_file"] and a["seen"]["meshes"] == {"oak": [6, "tree", "wood"]} and a["seen"]["as_baked"] == [6, 6] and a["seen"]["things"] == {"tree": 6}, a
        assert (b["key"], b["type"], b["first"], b["with_sim"], b["group"], b["tree_file"]) == ("bbbb0002/0", 1, 0x1234, 2, "", False), b
        assert b["seen"] == {"as_baked": [3, 0], "group": "", "meshes": {}, "things": {}}      # three of its points in the square seen as baked, nothing drawn on them
        row = plants.row(0)
        assert struct.unpack_from(M.KEY, row.data, row.at_keys) == (A[0], 0, A[1], 6, 0, M.TREE_FILE)
        assert all(plants.row(n).about_bytes == row.about_bytes for n in range(16))
        assert M.word(M.REPLANTED | M.NEAR_SITE) == "planted anew" and M.word(M.AS_BAKED) == "as baked" and M.word(0) == "not judged" and M.word(None) == "no marks here"


def bytes_of(folder: Path) -> dict:
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.name.startswith("plants")}


def test_a_new_reading_changes_the_small_file_only():
    """The stored reading grows while one plays: the 16 large files hold nothing of it."""
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        got, *_ = made(folder)
        before = bytes_of(folder)
        file = folder / "foliage_places.json"
        read = json.loads(file.read_text(encoding="utf-8"))
        read["places"]["stone"] = read["places"]["stone"][:2]
        file.write_text(json.dumps(read), encoding="utf-8")
        seen = M.Seen(file)
        got = M.read_map(tiles(), seen, say=lambda _: None)
        assert M.write(got, {A: 11}, seen, [], 7, folder, say=lambda _: None)[1:] == (0, ["plants_known.json"])
        after = bytes_of(folder)
        assert len(after) == 17 and {n for n in after if after[n] != before[n]} == {"plants_known.json"}
        assert M.write(got, {A: 11}, seen, [], 7, folder, say=lambda _: None)[1:] == (0, [])


def test_all_files_or_none():
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        made(folder)
        before, other, real_replace = bytes_of(folder), dict(GAME), os.replace
        other[(0, 0)] = [(sq, [(*node[:4], node[4] + 1, *node[5:]) for node in nodes]) for sq, nodes in GAME[(0, 0)]]      # other rule numbers
        seen = M.Seen(folder / "foliage_places.json")
        got = M.read_map([(tx, ty, tile([(sq, blob(nodes)) for sq, nodes in squares]), 0) for (tx, ty), squares in other.items()], seen, say=lambda _: None)
        for stop in (1, 2, 5, 6, 34):                    # the step of the putting in place that fails: a file held by another program
            steps = iter(range(1, 1000))

            def replace(a, b):
                if next(steps) == stop:
                    raise PermissionError("held")
                real_replace(a, b)
            M.os.replace = replace
            try:
                M.write(got, {A: 11}, seen, [], 7, folder, say=lambda _: None)
                raise AssertionError("it went through")
            except PermissionError:
                pass
            finally:
                M.os.replace = real_replace
            assert bytes_of(folder) == before, stop      # no new file, and neither plants.new nor plants.old is left
        # what does not read back as it was read is not put in place either
        assert M.put({M.OUT % 0: b"bad"}, folder, lambda _: 3) == (3, []) and bytes_of(folder) == before
        assert M.write(got, {A: 11}, seen, [], 7, folder, say=lambda _: None)[1] == 0 and bytes_of(folder) != before


def refuses(what) -> bool:
    try:
        what()
    except ValueError as ex:
        return "make_plants.py makes them" in str(ex)
    return False


def test_a_file_that_is_missing_or_wrong_is_not_an_empty_land():
    with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as second:
        folder, second = Path(folder), Path(second)
        made(folder)
        at = place((3, 5, 0), BOX, SIX[2])[:2]
        assert len(M.Plants(folder).near(*at, 1.0)) == 1
        file, known = folder / (M.OUT % 0), folder / M.KNOWN
        whole, small = file.read_bytes(), known.read_bytes()
        file.unlink()
        plants = M.Plants(folder)
        assert plants.missing() == ["plants_00.bin"] and plants.near(*at, 1.0) is None and plants.near(0.0, 0.0, 500.0) == []
        cut = bytearray(whole)
        cut[-len(whole) // 2] ^= 1
        for bad in (bytes(cut), whole[:-9], whole[:20], b"", (folder / (M.OUT % 1)).read_bytes()):
            file.write_bytes(bad)
            assert refuses(lambda: M.Plants(folder).near(*at, 1.0)), len(bad)
        # one file of another making among the others (the tree file's flag is another): the text at its end is not theirs
        seen = M.Seen(folder / "foliage_places.json")
        M.write(M.read_map(tiles(), seen, say=lambda _: None), {}, seen, [], 7, second, say=lambda _: None)
        file.write_bytes((second / (M.OUT % 0)).read_bytes())
        plants = M.Plants(folder)
        assert plants.row(0) and refuses(lambda: plants.row(1))
        file.write_bytes(whole)
        # the small file: missing, or belonging to others
        known.unlink()
        plants = M.Plants(folder)
        assert plants.missing() == [M.KNOWN] and plants.marks(*at) is None and [p.marks for p in plants.near(*at, 1.0)] == [None]
        assert plants.key(0)["group"] is None and plants.key(0)["seen"] is None and plants.key(0)["points"] == 11
        known.write_bytes((second / M.KNOWN).read_bytes())
        assert refuses(lambda: M.Plants(folder).marks(*at))
        known.write_bytes(small)
        assert M.Plants(folder).marks(*at) == M.NEAR_SITE | M.AS_BAKED
    with tempfile.TemporaryDirectory() as folder:
        plants = M.Plants(Path(folder))
        assert len(plants.missing()) == 17 and plants.near(0.0, 0.0, 100.0) is None and plants.marks(0.0, 0.0) is None
        try:
            plants.about()
            raise AssertionError("it answered")
        except FileNotFoundError as ex:
            assert "make_plants.py makes them" in str(ex)


def test_broken_rows_of_the_second_reading_are_left_out():
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        reading(folder)
        x, y, z = 30 * M.SIDE + M.CORNER, 30 * M.SIDE + M.CORNER, M.SIDE
        first = json.loads((folder / "foliage_places.json").read_text(encoding="utf-8"))["places"]["oak"][0][:3]
        good, floating, wild, outside = [x + 100.0, y + 200.0, z + 50.0], [x + 300.0, y + 200.0, z + 350.0], [x + 9.0, y + 9.0, 1e30], [x + 4001.0, y + 9.0, z + 1.0]
        (folder / "plant_grids.json").write_text(json.dumps({"grids": [
            {"key": [30, 30, 1, 0, 1, 2], "mesh": "oak", "at": [good, floating, wild, outside]}, {"key": [3, 5, 0, 0, 1, 2], "mesh": "oak", "at": [first]}]}), encoding="utf-8")
        ground = lambda a, b: z + 40.0
        things, broken, off = M.drawn(folder, ground)
        assert (len(things), broken, off) == (12, 2, 1) and [t[:3] for t in things if t[5]] == [tuple(good)], things
        things, broken, off = M.drawn(folder)            # without the ground's height none is left out for it
        assert (len(things), broken, off) == (13, 2, 0)


def test_a_blob_that_does_not_add_up_is_a_failure_and_another_build_is_refused():
    whole = blob(GAME[(0, 0)][0][1])
    assert not M.Blob(whole, 0, len(whole)).faults and M.Blob(whole, 0, len(whole) - 8).faults
    cut = bytearray(whole)
    struct.pack_into("<I", cut, 0x18 + 4 * 7, 5)             # one point fewer than its nodes say
    assert "the nodes do not share out the points" in M.Blob(bytes(cut), 0).faults
    seen = M.Seen(Path("no such file.json"))
    bad = tile([((3, 5, 0), bytes(cut))])
    got = M.read_map([(0, 0, bad, 0)], seen, say=lambda _: None)
    assert got["count"]["failures"] == 1 and not got["rows"][0], got["faults"]
    lost = tile([((3, 5, 0), whole)]).replace(b"DCST", b"gone")               # the list names a blob that a search does not find
    assert "differ" in M.read_map([(0, 0, lost, 0)], seen, say=lambda _: None)["faults"][0]
    wrong_tile = M.read_map([(1, 0, tile([((3, 5, 0), whole)]), 0)], seen, say=lambda _: None)
    assert "in the wrong tile" in wrong_tile["faults"][0]
    refused = M.judge(M.read_map(tiles(), seen, say=lambda _: None))            # two tiles and other keys: not the build that was measured
    assert any("tiles read" in line for line in refused) and any("background" in line for line in refused), refused


# ------------------------------------------------------------------ the 16 real files -----------------------------------------------------------
def real():
    if not (M.DATA / (M.OUT % 0)).is_file():
        print("   (data/plants_00.bin is not here: python tools/make_plants.py makes it)")
        return None
    plants = M.Plants()
    assert plants.missing() == [], plants.missing()
    return plants


def test_the_real_files_hold_what_the_tool_counted():
    plants = real()
    if plants:
        files = [plants.row(n) for n in range(16)]
        assert all(files) and all((M.DATA / (M.OUT % n)).stat().st_size < 95_000_000 for n in range(16))
        said = plants.about()["from_files"]
        assert (said["tiles"], said["squares"], said["points"], said["keys"], said["failures"]) == (256, 289_688, 74_380_367, 483, 0), said
        assert sum(f.points for f in files) == said["written_points"] == 3_431_810 and sum(f.nodes for f in files) == said["written_nodes"]
        assert {f.keys for f in files} == {said["written_keys"]} == {470} == {len(plants.about()["keys"])}
        first = files[0]
        assert all(f.about_bytes == first.about_bytes and f.reach == first.reach and f.row == n for n, f in enumerate(files))
        assert all(f.data[f.at_keys:f.at_columns] == first.data[first.at_keys:first.at_columns] for f in files)
        assert sum(k["points"] for k in plants.about()["keys"]) == 3_431_810
        assert not {"group", "seen", "marks"} & (set(plants.about()) | set(plants.about()["keys"][0])) and b"foliage_places" not in first.about_bytes
        assert set(plants.known()["keys"]) <= {k["key"] for k in plants.about()["keys"]}
        for f in files:                                  # every part ends where the next begins, every number points inside its part
            assert f.at_columns - f.at_keys == 16 * f.keys and f.at_squares - f.at_columns == 4 * (M.COLUMNS + 1) and f.at_nodes - f.at_squares == 12 * (f.squares + 1)
            assert f.at_points - f.at_nodes == 10 * f.nodes and f.at_about - f.at_points == 12 * f.points and f.at_about + len(f.about_bytes) == len(f.data)
            assert f.columns[0] == 0 and f.columns[-1] == f.squares and all(a <= b for a, b in zip(f.columns, f.columns[1:]))
            assert struct.unpack_from(M.SQUARE, f.data, f.at_squares + 12 * f.squares)[1:] == (f.nodes, f.points)
            many = 0
            for key, points, _rule, sim, _number in struct.iter_unpack(M.NODE, f.data[f.at_nodes:f.at_points]):
                assert key < f.keys and points > 0 and sim >= -1
                many += points
            assert many == f.points
            places = struct.unpack_from(f"<{3 * f.points}f", f.data, f.at_points)
            assert all(-f.reach <= v <= M.SIDE + f.reach for v in places[0::3]) and all(-f.reach <= v <= M.SIDE + f.reach for v in places[1::3])


def test_asking_the_real_files_is_the_same_as_looking_at_every_point():
    plants = real()
    if plants:
        asked = [(-282_037.5, -89_212.2, 2_000.0), (-298_938.2, -188_480.3, 700.0), (-250_000.0, -304_000.0, 1_500.0), (-115_701.0, -247_639.0, 60.0)]
        assert M.column(0.0, asked[2][1] - 1.0)[1] // 32 == 4 and M.column(0.0, asked[2][1])[1] // 32 == 5      # on the border of files 4 and 5
        for x, y, r in asked:
            wanted = []
            for j in range(M.column(x, y - r - 3200.0)[1], M.column(x, y + r + 3200.0)[1] + 1):
                row = plants.row(j // 32)
                for i in range(M.column(x - r - 3200.0, y)[0], M.column(x + r + 3200.0, y)[0] + 1):
                    for z, _key, _rule, _sim, number, at in row.column(i, j):
                        wanted += [(i, j, z, number, p // 3) for p in range(0, len(at), 3)
                                   if math.hypot(at[p] + i * M.SIDE + M.CORNER - x, at[p + 1] + j * M.SIDE + M.CORNER - y) <= r]
            found = plants.near(x, y, r)
            assert sorted((*p.square, p.node, p.point) for p in found) == sorted(wanted) and (len(found) > 3 or r < 100), (x, y, r, len(found))
            assert all(math.hypot(p.x - x, p.y - y) <= r and p.marks == plants.marks(*(c * M.SIDE + M.CORNER + 1.0 for c in p.square[:2])) for p in found)


def test_the_drawn_trees_and_rocks_against_the_files():
    """The three read circles, by the rows that prove something (see compare()): all squares, which no mark chooses; squares that the OTHER
    things of the same square say are as baked; and the points of the files. "as baked" and "planted anew" of foliage_places.json are asked
    here only for being what the marks mean: those rows are so by definition, they measure nothing. The readings grow while one plays: the
    bars are loose. The numbers of 28 December 2026 are printed by --compare."""
    plants = real()
    if plants and (M.DATA / "plant_grids.json").is_file() and (M.DATA / "foliage_places.json").is_file():
        table = M.compare(say=lambda _: None)
        for name, *_ in M.CIRCLES:
            drawn = {row[3:5]: row[5:] for row in table if row[:3] == (name, "drawn", "foliage_places")}
            points = {row[2:4]: row[4:] for row in table if row[0] == name and row[1] in ("points", "tree file")}
            for kind in ("tree", "rock"):
                n, metre, _on, chance = drawn[(kind, "all")]
                assert n > 1000 and metre >= 0.7 * n and chance <= 0.25 * n, (name, kind, drawn[(kind, "all")])
                n, metre, _on, _chance = drawn[(kind, M.BY_OTHERS)]
                assert n > 500 and metre >= 0.9 * n, (name, kind, drawn[(kind, M.BY_OTHERS)])
                n, metre, _on, _chance = drawn[(kind, "as baked")]
                assert metre >= 0.99 * n, (name, kind, drawn[(kind, "as baked")])
                n, metre, _on, _chance = drawn[(kind, "planted anew")]
                assert metre <= 0.6 * n, (name, kind, drawn[(kind, "planted anew")])
            n, bare = points[("", "as baked")]           # the points of the tree file's keys
            assert n > 500 and bare <= 0.05 * n, (name, points[("", "as baked")])
            n, bare = points[("", "planted anew")]
            assert n > 100 and bare >= 0.7 * n, (name, points[("", "planted anew")])


if __name__ == "__main__":
    from tests.support import run
    run(globals())
