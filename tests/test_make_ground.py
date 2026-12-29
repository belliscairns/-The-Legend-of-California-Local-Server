"""tools/make_ground.py and the 16 files of the 1 m ground (28 December 2026, swarm 18, step 3 of the ground plan). A small made-up game (tiles of
32 x 32 cells instead of 1024 x 1024) shows the format to the byte and that every check of the tool stops it before anything is written; the
real files in data/ are whole, agree with the server's 8 m map and with the player's recorded feet, and Git takes them. The game's own files
are not asked here (they are not in every copy): python tools/make_ground.py --check FOLDER does that. No live server.
`python tests/test_make_ground.py`"""
import array
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import game_data, make_ground as M  # noqa: E402

SIDE = 32                                                # a tile of the made-up game
SEA = {(0, 0): 20, (3, 0): 20, (15, 15): 7}              # its tiles of one number
FOLDER = "Alta/Content/Alta/Levels/World/LevelData/_Generated/SVD_AltaCalifornia_"


class small:
    """with small(): the tool works on tiles of 32 x 32 cells. The rest of it (16 x 16 tiles, every 8th value, the levels) stays."""

    def __enter__(self):
        self.was = M.SIDE, M.PLAIN
        M.SIDE, M.PLAIN = SIDE, SIDE * SIDE * 2

    def __exit__(self, *_):
        M.SIDE, M.PLAIN = self.was


def number(i, j):
    """The number of the cell in column i and row j of the whole made-up map: no two neighbours alike, and x is not y."""
    return SEA.get((i // SIDE, j // SIDE), (i * 131 + j * 17 + (i * j) % 251) % 65521)


def cells(x, y, every=1):
    return [number(x * SIDE + c, y * SIDE + r) for r in range(0, SIDE, every) for c in range(0, SIDE, every)]


def packed(values):
    return zlib.compress(struct.pack(f"<{len(values)}H", *values))


def chunk(values, side, version=1, gap=0, tag=b"CDVA", stream=None):
    """An object as the game keeps a tile: the ground first, then 8 streams the tool does not know."""
    streams = [packed(values) if stream is None else stream] + [zlib.compress(b"other %d" % k) for k in range(8)]
    table, at = struct.pack("<3I", side, side, 181), 0
    for k, s in enumerate(streams):
        table += struct.pack("<IIQ", len(s), side * side * 2 if k == 0 else 7, at + (gap if k == 5 else 0))
        at += len(s)
    return tag + struct.pack("<2I", version, 0) + b"".join(streams) + table + b"CDVA"


def eight(change=None):
    """The object of the 8 m picture: every 8th cell of the whole map."""
    wide = 16 * SIDE // 8
    values = [number(8 * i, 8 * j) for j in range(wide) for i in range(wide)]
    if change:
        change(values)
    return (b"before" * 9 + struct.pack("<2i4f", wide, wide, 1 / 800, 1 / 800, -2045.0001, 72055.008) + b"sixteen bytes ok" + b"MHVA" + bytes(8)
            + struct.pack(f"<{wide * wide}H", *values) + b"MHVA")


class FakeGame:
    def __init__(self):
        self.files = {f"{FOLDER}{x}_{y}_{level}.uasset": chunk(cells(x, y, every), SIDE // every)
                      for x in range(16) for y in range(16) for level, every in ((0, 1), (1, 2), (2, 4))}
        self.files[M.PICTURE] = eight()
        self.files["Alta/Content/Alta/Levels/World/LevelData/SVD_AltaCalifornia/SVD_AltaCalifornia_5_7_0.uasset"] = b"the set the game does not use"

    def names(self):
        return list(self.files)

    def first_object(self, path):
        return self.files[path]


def server_map(change=None):
    """The server's 8 m map as old_map() gives it: 4 columns before the corner, as data/terrain_map.bin has it."""
    wide = 16 * SIDE // 8
    values = array.array("H", [number(8 * max(i - 4, 0), 8 * j) for j in range(wide) for i in range(wide)])
    if change:
        change(values)
    return wide, wide, 4, 0, values


def quiet(*_):
    pass


def refused(game, *words, old=None):
    """make() says Wrong, with these words in it, and the folder is as it was: what lay in it before is still there, nothing new."""
    with tempfile.TemporaryDirectory() as folder:
        before = Path(folder) / M.name(3)
        before.write_bytes(b"the file of last time")
        try:
            M.make(game, Path(folder), old, quiet)
        except M.Wrong as ex:
            assert all(w in str(ex) for w in words), (words, str(ex))
        else:
            raise AssertionError(("not refused", words))
        assert [p.name for p in Path(folder).iterdir()] == [before.name] and before.read_bytes() == b"the file of last time"


# --- the format ---
def test_the_files_are_the_plans_format_to_the_byte():
    """Read here with plain numbers, not with the tool's own unpack(): whoever writes the server's reader can go by this."""
    game = FakeGame()
    with small(), tempfile.TemporaryDirectory() as folder:
        facts = M.make(game, Path(folder), server_map(), quiet)
        assert sorted(p.name for p in Path(folder).iterdir()) == [f"ground_1m_{y:02d}.bin" for y in range(16)]
        for y in range(16):
            blob = (Path(folder) / f"ground_1m_{y:02d}.bin").read_bytes()
            assert blob[:4] == b"ALT1" and struct.unpack_from("<HH", blob, 4) == (1, y)
            end = 200
            for x in range(16):
                begins, length, one = struct.unpack_from("<IIi", blob, 8 + 12 * x)
                if (x, y) in SEA:
                    assert (begins, length, one) == (0, 0, SEA[(x, y)])
                    continue
                assert begins == end and one == -1
                end += length
                theirs = game.files[f"{FOLDER}{x}_{y}_0.uasset"]
                assert blob[begins:end] == theirs[12:12 + length], "the stream is not the game's own, byte for byte"
                values = struct.unpack(f"<{SIDE * SIDE}H", zlib.decompress(blob[begins:end]))
                assert values[5 * SIDE + 9] == number(x * SIDE + 9, y * SIDE + 5), "row = y, column = x"
            assert end == len(blob)
    assert (facts["tiles"], facts["sea"], facts["sea values"]) == (256, 3, {7, 20})
    assert facts["equal"] == facts["compared"] == (16 * SIDE // 8) ** 2 and facts["levels off"] == {1: 0, 2: 0}
    assert facts["old equal"] == facts["old compared"] == (16 * SIDE // 8 - 4) * (16 * SIDE // 8), "the 4 columns before the corner are not on the map"


def test_what_was_written_is_checked_again_and_a_damaged_file_is_found():
    game = FakeGame()
    with small(), tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        M.make(game, folder, None, quiet)
        lines = []
        M.check(folder, None, server_map(), lines.append)
        M.check(folder, game, None, lines.append)
        assert "256 tiles: 253 of land, 3 sea tiles" in lines[0] and any("byte for byte" in line for line in lines)
        good = (folder / M.name(4)).read_bytes()
        for bad in (good[:-1], good + b"x", b"ALT2" + good[4:], good[:6] + b"\5\0" + good[8:], good[:900] + bytes((good[900] ^ 1,)) + good[901:]):
            (folder / M.name(4)).write_bytes(bad)
            try:
                M.check(folder, None, None, quiet)
            except M.Wrong as ex:
                assert M.name(4) in str(ex)
            else:
                raise AssertionError("a damaged file passed")
        (folder / M.name(4)).unlink()
        try:
            M.check(folder, None, None, quiet)
        except M.Wrong as ex:
            assert "1 of the 16 files" in str(ex)
        else:
            raise AssertionError("a missing file passed")


# --- every check stops the tool before it writes ---
def test_one_flaw_in_the_games_files_and_nothing_is_written():
    with small():
        tile, level1, level2 = (f"{FOLDER}5_7_{level}.uasset" for level in (0, 1, 2))

        def flawed(path, data):
            game = FakeGame()
            game.files[path] = data
            return game
        # 1. the tiles
        game = FakeGame()
        del game.files[tile]
        refused(game, "level 0", "255 tiles", "1 of the 256 missing")
        refused(flawed(f"{FOLDER}16_0_0.uasset", b""), "level 0", "1 besides")
        # 2. the chunk
        whole = cells(5, 7)
        refused(flawed(tile, chunk(whole, SIDE, tag=b"XXXX")), "tile 5_7", "CDVA")
        refused(flawed(tile, chunk(whole, SIDE, version=2)), "tile 5_7", "version 2")
        refused(flawed(tile, chunk(whole, SIDE, gap=1)), "tile 5_7", "stream 5")
        refused(flawed(tile, chunk(cells(5, 7, 2), SIDE // 2)), "tile 5_7", "16 x 16")
        refused(flawed(tile, chunk(whole, SIDE, stream=packed(whole)[:-3])), "tile 5_7", "not one whole stream")
        refused(flawed(tile, chunk(whole, SIDE, stream=packed(whole) + b"xy")), "tile 5_7", "not one whole stream")
        refused(flawed(tile, chunk(whole, SIDE, stream=b"no zlib at all")), "tile 5_7", "zlib")
        # 3. one cell of the 8 m picture, on either side of the comparison
        one = list(whole)
        one[8 * SIDE + 16] += 1
        refused(flawed(tile, chunk(one, SIDE)), "tile 5_7: 1 of its 16 cells of the 8 m picture")
        refused(flawed(M.PICTURE, eight(lambda v: v.__setitem__(70, v[70] ^ 1))), "1 of its 16 cells of the 8 m picture")
        # 4. the levels: a cell with even row and column that no 8th value shows
        one = list(whole)
        one[2 * SIDE + 6] += 1
        refused(flawed(tile, chunk(one, SIDE)), "tile 5_7: 1 cells of level 1")
        low = cells(5, 7, 4)
        low[3] += 1
        refused(flawed(level2, chunk(low, SIDE // 4)), "tile 5_7: 1 cells of level 2 are not every 4th")
        refused(flawed(level1, chunk([0] * 256, 16)), "cells of level 1 are not every 2nd")
        # 5. the server's own map
        refused(FakeGame(), "terrain_map.bin", old=server_map(lambda v: v.__setitem__(4, v[4] ^ 1)))


def test_a_picture_of_averages_does_not_pass():
    """The research refuted that the 8 m picture is the mean of 8 x 8 cells. A picture made that way has to be refused."""
    def mean(values):
        wide = 16 * SIDE // 8
        for j in range(wide):
            for i in range(wide):
                values[j * wide + i] = sum(number(8 * i + a, 8 * j + b) for a in range(8) for b in range(8)) // 64
    game = FakeGame()
    game.files[M.PICTURE] = eight(mean)
    with small():
        refused(game, "cells of the 8 m picture are not its every 8th value")


# --- what cannot be read is said, not tried ---
def test_a_container_that_cannot_be_read_as_it_is_ends_the_tool():
    def said(root):
        lines, was = [], sys.modules.pop("utoc_read", None)
        try:
            return M.main([str(root)], lines.append), "\n".join(lines)
        finally:
            sys.modules.pop("utoc_read", None)
            if was is not None:
                sys.modules["utoc_read"] = was

    before = {p.name: p.stat().st_mtime_ns for p in M.DATA.glob("ground_1m_*")}
    with tempfile.TemporaryDirectory() as folder:
        code, text = said(folder)
        assert code == 2 and "the container reader is not there" in text
        tools = Path(folder) / "emulator_out" / "recovered" / "tools"
        tools.mkdir(parents=True)
        reader = ("from pathlib import Path\nPAKS = Path(__file__).parent{more}\n\n\nclass Container:\n    def __init__(self):\n"
                  "        raise SystemExit('the container is encrypted: not read')\n")
        (tools / "utoc_read.py").write_text(reader.format(more=" / 'nothing'"), encoding="utf-8")
        code, text = said(folder)
        assert code == 2 and "the game's files are not there" in text
        (tools / "utoc_read.py").write_text(reader.format(more="      "), encoding="utf-8")
        code, text = said(folder)
        assert code == 2 and "STOPPED, nothing written" in text and "encrypted" in text
    assert before == {p.name: p.stat().st_mtime_ns for p in M.DATA.glob("ground_1m_*")}
    lines = []
    assert M.main(["--what"], lines.append) == 2 and "python tools/make_ground.py" in lines[0]


# --- the real files ---
def test_the_real_files_are_whole_and_agree_with_the_8_m_map():
    blobs, old = M.read(), M.old_map()
    assert old is not None, "data/terrain_map.bin is not here"
    facts = M.looked_at(blobs, old)
    assert (facts["tiles"], facts["sea"], facts["sea values"]) == (256, 79, {20})
    assert facts["old equal"] == facts["old compared"] == 4_186_112
    assert (facts["lowest"], facts["highest"]) == (0, 48421)
    assert sum(facts["sizes"]) == 127_110_670 and max(facts["sizes"]) == 13_793_138 < 14_000_000 < M.LIMIT


def test_the_real_files_hold_the_ground_under_the_players_feet():
    """The one witness for the cells between the 8 m ones that is not of the game's files. MEASURED 29 December 2026 with a reader of its own:
    outside sites middle 0.08, 90% 0.68; standing only: all 241 within 5, the worst 4.8 (the judge of the plan had the same from the game's
    files). The cell is split along (0,0) to (1,1), as the plan fitted it; read here with plain numbers."""
    tiles = {}

    def cell(i, j):
        x, y = i >> 10, j >> 10
        if (x, y) not in tiles:
            blob = (M.DATA / f"ground_1m_{y:02d}.bin").read_bytes()
            begins, length, one = struct.unpack_from("<IIi", blob, 8 + 12 * x)
            assert one == -1, "the player did not walk in the sea tiles"
            tiles[x, y] = memoryview(zlib.decompress(blob[begins:begins + length])).cast("H")
        return tiles[x, y][(j & 1023) * 1024 + (i & 1023)]

    def ground(x, y):
        u, v = (x + 816000.0) / 100.0, (y + 816000.0) / 100.0
        i, j = math.floor(u), math.floor(v)
        u, v, a, d = u - i, v - j, cell(i, j), cell(i + 1, j + 1)
        b = cell(i + 1, j) if u >= v else cell(i, j + 1)
        return -2045.0 + 74100.0 / 65535.0 * (a + (b - a) * max(u, v) + (d - b) * min(u, v))

    rows = [json.loads(line) for line in (M.SERVER / "tests" / "ground_truth.jsonl").read_text(encoding="utf-8").splitlines()]
    outside = [r for r in rows if r["region"] != "place"]
    off = sorted(abs(ground(r["x"], r["y"]) - r["z"]) for r in outside)
    stood = [abs(ground(r["x"], r["y"]) - r["z"]) for r in outside if r["how"] == "stand"]
    assert (len(off), len(stood)) == (3981, 241)
    assert off[len(off) // 2] < 0.1 and off[int(len(off) * 0.9)] < 0.7 and max(stood) < 5.0, (off[len(off) // 2], off[int(len(off) * 0.9)], max(stood))


def test_the_files_are_in_the_table_and_git_does_not_leave_them_out():
    assert not [M.name(row) for row in range(16) if game_data.TABLE.get(M.name(row), ("", []))[1] != ["tools/make_ground.py"]]
    try:
        for row in range(16):
            left_out = subprocess.run(["git", "check-ignore", "-q", "--no-index", f"data/{M.name(row)}"], cwd=M.SERVER, capture_output=True).returncode
            assert left_out in (1, 128), f"{M.name(row)} is ignored by Git"      # 128: a copy that is no repository
    except FileNotFoundError:
        pass                                             # no Git on this PC


if __name__ == "__main__":
    from tests.support import run
    run(globals())
