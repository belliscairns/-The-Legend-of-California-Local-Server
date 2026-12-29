"""tools/make_water.py and its two files, data/water_map.bin and data/lake_levels.json: the game's own water picture and the levels of
the lakes. Offline: the files as they lie in data/, the server's own ground (data/terrain_map.bin), and small made-up pictures. The game's
files are not read here: `python tools/make_water.py [the folder] --check` does that. `python tests/test_make_water.py [part of a name]`"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import terrain                 # noqa: E402
from tools import make_water as M            # noqa: E402
from tests.support import run                # noqa: E402

SEVEN = ["AltaCalifornia/OceanologyLake_%d" % n for n in range(7)]           # the plan's seven lakes


def files():
    return M.Water.load(), json.loads(M.LEVELS.read_text(encoding="utf-8"))


def middle_of(water, k):
    j, i = divmod(k, water.width)
    return water.x0 + (i + 0.5) * water.cell, water.y0 + (j + 0.5) * water.cell


def cells_of(row, width):
    return [j * width + i for j, first, last in row["runs"] for i in range(first, last + 1)]


# --- the two files ------------------------------------------------------------------------------------------------------------------
def test_the_map_is_the_whole_picture_and_says_what_it_is():
    water, levels = files()
    assert (water.width, water.height, water.x0, water.y0, water.cell) == (2048, 2048, -816000.0, -816000.0, 800.0)
    assert (water.near, water.far, water.deep) == (-10000.0, 50000.0, 4090.0)
    assert len(water.cells) == 2048 * 2048 * 4 and M.MAP.stat().st_size < 95_000_000
    assert water.blob() == M.MAP.read_bytes()                                # nothing is lost between the file and the reader
    said = levels["map"]
    assert [said[k] for k in ("width", "height", "x0", "y0", "cell", "nearest", "farthest", "deepest")] == \
        [water.width, water.height, water.x0, water.y0, water.cell, water.near, water.far, water.deep]
    assert "\n".join(said["text"]) == water.text
    assert abs(water.distance(M.SHORE)) < 1e-9 and water.distance(0) == -10000.0 and water.distance(255) == 50000.0


def test_the_river_mark_is_called_unsure_in_both_files():
    water, levels = files()
    line = [x for x in water.text.split("\n") if x.startswith("byte 3")]
    assert len(line) == 1 and "river mark, unsure" in line[0], line
    assert any("river mark" in x and "unsure" in x for x in levels["about"])
    assert all("river" not in key for lake in levels["lakes"] for key in lake)           # and no level of a river is made up


def test_the_lakes_of_the_file_are_the_lake_cells_of_the_map():
    water, levels = files()
    seen = []
    for row in levels["lakes"] + levels["other_lakes"]:
        cells = cells_of(row, water.width)
        assert len(cells) == row["cells"] and all(water.cells[4 * k + 1] < M.SHORE for k in cells), row.get("id")
        assert sum(1 for k in cells if water.cells[4 * k + 3]) == row["cells_with_depth"]
        seen += cells
    wet = [k for k in range(water.width * water.height) if water.cells[4 * k + 1] < M.SHORE]
    assert sorted(seen) == wet and len(wet) == levels["checks"]["lake_cells"] == 19702   # every lake cell once, none twice
    for lake in levels["lakes"]:
        x, y = lake["at"]
        a = lake["box"]
        assert a[0] <= x <= a[2] and a[1] <= y <= a[3], lake["id"]
    names = [lake["id"] for lake in levels["lakes"]]
    assert len(names) == len(set(names)) == 18 and set(SEVEN) <= set(names)
    assert [row["level"] for row in levels["other_lakes"]] == [None, None]              # no level is made up for a group without an actor


def test_every_lake_is_within_10_of_its_level_by_the_servers_own_ground():
    """The plan's "done when", taken once more with the ground as the server reads it (ds/world/terrain.py), not as the tool read it: so
    the map also lies where the server's coordinates say."""
    water, levels = files()
    ground = terrain.Terrain.load()
    assert ground is not None
    worst = {}
    for lake in levels["lakes"]:
        deep = [k for k in cells_of(lake, water.width) if water.cells[4 * k + 3]]
        by_picture = M.middle(ground.at(*middle_of(water, k)) + water.depth(water.cells[4 * k + 3]) for k in deep)
        worst[lake["id"]] = by_picture - lake["level"]
        assert abs(by_picture - lake["by_picture"]) < 0.5, (lake["id"], by_picture, lake["by_picture"])     # the tool's own number
        assert abs(lake["off"] - (lake["by_picture"] - lake["level"])) < 0.051
    assert max(abs(v) for v in worst.values()) <= M.LIMIT, worst
    assert max(abs(worst[name]) for name in SEVEN) < 3.0, worst                  # MEASURED 28 December 2026: 2.3 at the most
    assert levels["checks"]["lakes_within"] == M.LIMIT and abs(levels["checks"]["lake_worst_off"]) <= M.LIMIT


def test_the_sea_of_the_map_is_where_the_servers_ground_is_below_the_sea():
    water, levels = files()
    ground = terrain.Terrain.load()
    same = count = 0
    for j in range(8, water.height - 8, 16):                                 # OURS: every 16th cell both ways is enough: 16,129 cells
        for i in range(8, water.width - 8, 16):
            k = j * water.width + i
            count += 1
            same += (water.cells[4 * k] < M.SHORE) == (ground.at(*middle_of(water, k)) < levels["sea"]["level"])
    assert count == 127 * 127 and same / count > 0.999, (same, count)            # MEASURED over all cells by the tool: 99.949%


# --- the tool's own parts, on made-up pictures ------------------------------------------------------------------------------------
def made_up(width=8, height=6, lake=(), sea=(), river=(), depth=None):
    cells = bytearray(b"\xff\xff\xff\x00" * (width * height))
    for byte, wet in ((0, sea), (1, lake), (2, river)):
        for i, j in wet:
            cells[4 * (j * width + i) + byte] = 0
    for (i, j), value in (depth or {}).items():
        cells[4 * (j * width + i) + 3] = value
    return M.Water(width, height, -400.0, -300.0, 100.0, -10000.0, 50000.0, 4090.0, bytes(cells), "made up")


def flat_ground(water, height=0.0):
    return M.Ground(water.width, water.height, height, 1.0, [0] * (water.width * water.height))


def test_a_place_falls_into_the_cell_that_covers_it():
    water = made_up(sea=[(0, 0)], lake=[(3, 2)], river=[(7, 5)], depth={(3, 2): 10})
    assert water.number(-400.0, -300.0) == 0 and water.number(-300.1, -200.1) == 0 and water.number(-300.0, -300.0) == 1
    assert water.number(-400.1, 0.0) is None and water.number(400.0, 0.0) is None and water.number(0.0, 300.0) is None
    assert water.number(float("nan"), 0.0) is None
    assert water.at(-399.0, -299.0) == (-10000.0, 50000.0, 50000.0, 0.0)
    sea, lake, river, deep = water.at(-50.0, -50.0)                              # cell (3, 2)
    assert (sea, lake, river) == (50000.0, -10000.0, 50000.0) and abs(deep - 10.5 / 255 * 4090) < 1e-9
    assert water.at(399.0, 299.0)[2] == -10000.0 and water.depth(0) == 0.0


def test_groups_touch_by_a_corner_and_not_round_the_edge():
    water = made_up(lake=[(0, 0), (1, 1), (7, 1), (0, 2), (4, 4), (5, 4), (4, 5)])
    groups = water.groups(1)
    assert groups == [[0, 8 + 1, 16], [32 + 4, 32 + 5, 40 + 4], [8 + 7]], groups          # the largest first, of two as large the earlier one;
    assert M._runs(groups[1], 8) == [[4, 4, 5], [5, 4, 4]] and M._box(water, groups[1]) == [0.0, 100.0, 200.0, 300.0]     # (7, 1) and (0, 2) are
    assert M._runs(groups[0], 8) == [[0, 0, 0], [1, 1, 1], [2, 0, 0]]                                                     # neighbours in the bytes only
    assert water.groups(0) == [] and M.middle([3, 1, 2]) == 2 and M.middle([4, 1, 3, 2]) == 3


def test_the_file_comes_back_as_it_was_written():
    water = made_up(lake=[(2, 2)], depth={(2, 2): 7})
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "w.bin"
        path.write_bytes(water.blob())
        back = M.Water.load(path)
        assert (back.width, back.height, back.x0, back.y0, back.cell, back.near, back.far, back.deep, back.text, back.cells) == \
            (8, 6, -400.0, -300.0, 100.0, -10000.0, 50000.0, 4090.0, "made up", water.cells)
        path.write_bytes(b"ALTB" + water.blob()[4:])
        try:
            M.Water.load(path)
        except ValueError:
            pass
        else:
            raise AssertionError("another file's magic was taken for a water map")


def test_a_lake_gets_the_group_its_actor_lies_in_and_its_level_from_ground_and_depth():
    water = made_up(lake=[(1, 1), (2, 1), (1, 2), (6, 4)], depth={(1, 1): 10, (2, 1): 10, (1, 2): 20, (6, 4): 5})
    ground = flat_ground(water, 1000.0)
    lakes, rest = M.lake_table(water, ground, [{"id": "a", "level": 1170.0, "at": [-250.0, -150.0]}])
    assert len(lakes) == 1 and lakes[0]["cells"] == 3 and lakes[0]["runs"] == [[1, 1, 2], [2, 1, 1]]
    assert lakes[0]["by_picture"] == round(1000.0 + 10.5 / 255 * 4090, 1) and lakes[0]["off"] == round(lakes[0]["by_picture"] - 1170.0, 1)
    assert len(rest) == 1 and rest[0]["cells"] == 1 and rest[0]["level"] is None and rest[0]["inside_the_box_of"] == []
    assert rest[0]["by_picture"] == round(1000.0 + 5.5 / 255 * 4090, 1)
    for wrong in ([{"id": "nowhere", "level": 0.0, "at": [350.0, -250.0]}],                                  # in no group's box
                  [{"id": "a", "level": 0.0, "at": [-250.0, -150.0]}, {"id": "b", "level": 0.0, "at": [-240.0, -150.0]}]):    # two in one
        try:
            M.lake_table(water, ground, wrong)
        except M.Stop:
            continue
        raise AssertionError(f"a lake was given a group it has no right to: {wrong}")


def test_the_ground_at_a_cells_middle_is_the_mean_of_its_four_corners():
    ground = M.Ground(3, 2, -10.0, 2.0, [0, 4, 8, 12, 16, 20])
    assert ground.corner(4) == -10.0 + 2.0 * 16 and ground.middle(0) == -10.0 + 2.0 * (0 + 4 + 12 + 16) / 4
    assert ground.middle(2) == -10.0 + 2.0 * (8 + 8 + 20 + 20) / 4 and ground.middle(5) == -10.0 + 2.0 * 20           # at the edges: what is there


def test_old_sessions_lines_are_put_on_the_map():
    """A splash, a swim and a cast on dry land, as the server writes them; the place of the last two from the game's own reports."""
    water = made_up(sea=[(0, 0), (1, 0)], lake=[(3, 2)], depth={(0, 0): 3, (3, 2): 9})
    with tempfile.TemporaryDirectory() as folder:
        run_folder = Path(folder) / "respond-20260101-120000"
        run_folder.mkdir()
        (run_folder / "events.txt").write_text("\n".join([
            "12:00:00.000 ds.server: Settings: [SWIM] SwimSurface and Bobber_Splash at -350, -250, 0 are only words here",
            "12:00:10.000 ds.body: [BODY] standing still at -350.0, -250.0, 90.0: 1.0 s",
            "12:00:11.000 ds.fishing: [FISH] the sound SFX_Bobber_Splash at -50.0, -50.0, 0.0",
            "12:00:12.000 ds.swimming: [SWIM] SwimSurface",
            "12:00:20.000 ds.input: [INPUT] decoded: look pitch +0.0 yaw +90.0",
            "12:00:21.000 ds.fishing: [FISH] cast with fishing_pole_t1: 300.0 units out, lands in 1.2 s",
            "12:00:22.500 ds.fishing: [FISH] chat: Your cast didn't land in water"]), encoding="utf-8")
        (run_folder / "body_track.jsonl").write_text("\n".join(json.dumps(row) for row in [
            {"t": 5.0, "sent": [-350.0, -250.0, 90.0]},
            {"t": 7.0, "camera": [-350.0, -250.0, 250.0]},
            {"t": 16.0, "camera": [150.0, -250.0, 250.0]}]), encoding="utf-8")
        lines = M.sessions(Path(folder), water)
    assert len(lines) == 4, lines
    assert "the bobber lands in water" in lines[0] and lines[0].endswith(": water on the map") and "lake -10000" in lines[0]
    assert "the body swims" in lines[1] and lines[1].endswith(": water on the map") and "sea -10000" in lines[1]
    assert "the cast lands on dry land" in lines[2] and "at       150,        50:" in lines[2] and lines[2].endswith("no water on the map")
    assert lines[3] == "lines that put water somewhere: 2, water on the map there: 2; lines that put dry land: 1, dry on the map: 1"


if __name__ == "__main__":
    run(globals())
