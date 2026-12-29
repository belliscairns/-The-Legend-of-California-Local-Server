"""The reader of the land around the player (tools/read_land.py), with stand-ins for the two tools: no game, no real files."""
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_spec = importlib.util.spec_from_file_location("read_land", ROOT / "tools" / "read_land.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)


def _raw(areas, trees):
    return {"version": 1, "seed": 622, "areas": areas, "places": {"oak": trees}}


class Tools:
    """foliage_peek.py and read_grids.py: `read` is what the first one leaves in its file; None: it fails."""

    def __init__(self, read=None, code=0, grids=0):
        self.read, self.code, self.grids, self.ran, self.asked = read, code, grids, [], []

    def __call__(self, *command):
        self.ran.append(Path(command[0]).name)
        self.asked.append(command)
        if command[0] == str(R.GRIDS):
            return self.grids, "grids"
        if self.code == 0:
            Path(command[command.index("--out") + 1]).write_text(json.dumps(self.read), encoding="utf-8")
        return self.code, "game is not running"


def test_new_land_is_given_once():
    """Land that is not known goes to the server's file, whole; standing still afterwards writes nothing."""
    with tempfile.TemporaryDirectory() as folder:
        data, said = Path(folder), []
        first = _raw([[0.0, 0.0, 60000.0, 1, "t"]], [[100.0, 0.0, 0.0, 1.0]])
        tools = Tools(first)
        assert R.read_once(data, tools, said.append) == "new"
        assert json.loads((data / R.LIVE).read_text(encoding="utf-8")) == first and len(said) == 1
        assert tools.ran == ["foliage_peek.py", "read_grids.py"]
        stamp = (data / R.LIVE).stat().st_mtime_ns
        assert R.read_once(data, tools, said.append) == "known"
        assert (data / R.LIVE).stat().st_mtime_ns == stamp and tools.ran[2:] == ["foliage_peek.py"]
        tools.read = _raw([[0.0, 0.0, 60000.0, 1, "t"], [70000.0, 0.0, 60000.0, 1, "t"]],
                          [[100.0, 0.0, 0.0, 1.0], [70100.0, 0.0, 0.0, 1.0]])
        assert R.read_once(data, tools, said.append) == "new"
        assert len(json.loads((data / R.LIVE).read_text(encoding="utf-8"))["places"]["oak"]) == 2


def _grid(key, mesh, *at):
    return {"key": [*key, 1, 2], "mesh": mesh, "sums": [0, 0], "bits": (1 << len(at)) - 1, "at": [list(p) for p in at]}


def test_in_known_land_the_grids_are_read_again_where_a_plant_has_none():
    """28 December 2026, the owner's notes 68 and 69: a pine and a rock in land read two days before had no usable grid, and stayed so,
    because the second tool ran for new land only."""
    x, y = 173 * R.SQUARE - R.SHIFT, 233 * R.SQUARE - R.SHIFT          # the corner of the square the two trees stand in
    oak, pine, grass = [x + 400.0, y + 1400.0, 480.0, 1.0], [x + 900.0, y + 1400.0, 470.0, 1.0], [x + 500.0, y + 500.0, 470.0, 1.0]

    def land(*middle):
        raw = _raw([[x, y, 60000.0, 3, "t"], *([[*middle, 60000.0, 3, "t"]] if middle else [])], [oak])
        raw["meshes"] = {"oak": {"kind": "tree"}, "pine": {"kind": "tree"}, "grass": {"kind": ""}}
        raw["places"].update(pine=[pine], grass=[grass])
        return raw
    whole = [_grid((173, 233, 0, 1), "oak", oak[:3]), _grid((173, 233, 0, 2), "pine", pine[:3])]
    half = [whole[0], _grid((173, 233, 0, 2), "pine", [x, pine[1], pine[2]])]              # its x was read as zero
    lost = ("pine", tuple(pine[:3]))
    assert R.missing({"grids": whole}, land(), x, y) == [] and R.missing({"grids": half}, land(), x, y) == [lost]
    assert R.missing({"grids": whole[:1]}, land(), x, y) == [lost] and len(R.missing({}, land(), x, y)) == 2, "no grid, no file: grass is not asked for"
    assert R.missing({"grids": half}, land(), x + R.NEAR + 2000.0, y) == [], "far from the player it can wait"
    with tempfile.TemporaryDirectory() as folder:
        data, said = Path(folder), []
        (data / R.LIVE).write_text(json.dumps(land()), encoding="utf-8")
        (data / R.GRID_FILE).write_text(json.dumps({"version": 1, "seed": 622, "grids": whole}), encoding="utf-8")
        tools = Tools(land())
        assert R.read_once(data, tools, said.append) == "known" and tools.ran == ["foliage_peek.py"], "every plant has its grid"
        (data / R.GRID_FILE).write_text(json.dumps({"version": 1, "seed": 622, "grids": half}), encoding="utf-8")
        stamp = (data / R.LIVE).stat().st_mtime_ns
        assert R.read_once(data, tools, said.append) == "known" and tools.ran[1:] == ["foliage_peek.py", "read_grids.py"]
        assert tools.asked[-1][1:] == ("--drawn", str(data / R.SPARE)), "the second tool is told what the first has just read"
        assert len(said) == 1 and "1 trees, rocks or plants near you had no grid" in said[0], said
        assert (data / R.LIVE).stat().st_mtime_ns == stamp, "nothing is new for the server's file of the places"
        assert R.read_once(data, tools, said.append) == "known" and tools.ran[3:] == ["foliage_peek.py"], "once at a place"
        tools.read = land(x + R.STEP + 100.0, y)           # he walked on, still in known land, still near the pine
        assert R.read_once(data, tools, said.append) == "known" and tools.ran[4:] == ["foliage_peek.py", "read_grids.py"]
        # the game gave nothing better at either try: that pine asks no more, wherever he walks
        tools.read = land(x - 200.0, y)
        assert R.read_once(data, tools, said.append) == "known" and tools.ran[6:] == ["foliage_peek.py"]
        R._asked.clear()
        tools.ran[6:] = []
        # the second tool fails: nothing is noted, the next reading tries again
        tools.read, tools.grids = land(x + 2 * R.STEP + 200.0, y), 1
        assert R.read_once(data, tools, said.append) == "known" and tools.ran[6:] == ["foliage_peek.py", "read_grids.py"]
        assert "stay drawn" in said[-1] and R.read_once(data, tools, said.append) == "known" and tools.ran[8:] == ["foliage_peek.py", "read_grids.py"]


def test_new_land_names_what_was_just_read_to_the_second_tool():
    with tempfile.TemporaryDirectory() as folder:
        data, tools = Path(folder), Tools(_raw([[0.0, 0.0, 60000.0, 1, "t"]], [[100.0, 0.0, 0.0, 1.0]]))
        assert R.read_once(data, tools, lambda _: None) == "new"
        assert tools.asked[-1] == (str(R.GRIDS), "--drawn", str(data / R.SPARE))


def test_only_one_reads_at_a_time():
    name = "Local\\alta_local_server_read_land_test_%d" % os.getpid()
    assert R.alone(name), "the first one"
    assert not R.alone(name), "a second one beside it is told so and ends"
    kept, ran = (R.alone, R.loop), []
    R.loop = lambda stay=False: ran.append(stay) or 0
    try:
        R.alone = lambda: False
        assert R.main([]) == 0 and not ran, "it reads nothing and ends"
        R.alone = lambda: True
        assert R.main([]) == 0 and R.main(["--stay"]) == 0 and ran == [False, True]
    finally:
        R.alone, R.loop = kept


def test_what_is_news():
    known = _raw([[0.0, 0.0, 60000.0, 1, "t"]], [[100.0, 0.0, 0.0, 1.0]])
    inside = [[0.0, 0.0, 60000.0, 1, "t"], [30000.0, 0.0, 60000.0, 1, "t"]]
    assert not R.is_news(known, _raw(inside, known["places"]["oak"] + [[80000.0, 0.0, 0.0, 1.0]])), "far off: it can wait"
    assert R.is_news(known, _raw(inside, known["places"]["oak"] + [[31000.0, 0.0, 0.0, 1.0]])), "a tree near the player"
    assert R.is_news(known, _raw([[45000.0, 0.0, 60000.0, 1, "t"]], [])), "the known land ends 150 m ahead"
    assert R.is_news({}, known) and not R.is_news(known, _raw([], []))
    assert R.is_news(dict(known, seed=7), known), "another world"


def test_a_failed_reading_leaves_the_file_alone():
    with tempfile.TemporaryDirectory() as folder:
        data = Path(folder)
        (data / R.LIVE).write_text("{}", encoding="utf-8")
        for code, found in ((1, "no game"), (2, "no game"), (3, "nothing")):
            assert R.read_once(data, Tools(code=code), lambda _: None) == found
            assert (data / R.LIVE).read_text(encoding="utf-8") == "{}"


def test_it_waits_for_the_game_and_ends_with_it():
    now = [0.0]

    def play(*results):
        left = list(results)
        now[0] = 0.0
        code = R.loop(lambda: left.pop(0) if left else "no game", lambda _: None,
                      lambda s: now.__setitem__(0, now[0] + s), lambda: now[0])
        return code, left
    assert play("no game", "nothing", "new", "no game", "known", "no game") == (0, [])
    assert play()[0] == 1 and now[0] > R.WAIT


def test_near_the_end_of_the_known_land_it_reads_sooner():
    """Note 73: the land ended 44 m behind him. A sprint covers 255 m in 45 s, and the land ahead was only known to be 200 m wide."""
    with tempfile.TemporaryDirectory() as folder:
        data, now, tree = Path(folder), [0.0], [100.0, 0.0, 0.0, 1.0]
        circle = [0.0, 0.0, 75000.0, 1, "t"]
        (data / R.LIVE).write_text(json.dumps(_raw([circle], [tree])), encoding="utf-8")
        (data / R.GRID_FILE).write_text(json.dumps({"grids": [_grid((0, 0, 0, 0), "oak", tree[:3])]}), encoding="utf-8")

        def at(x, when):
            now[0] = when
            return R.read_once(data, Tools(_raw([circle, [x, 0.0, 60000.0, 1, "t"]], [tree])), lambda _: None, lambda: now[0])
        assert R.pause(data) == R.EVERY, "before the first reading"
        assert at(0.0, 0.0) == "known" and R.pause(data) == R.EVERY, "in the middle of it there is time"
        assert at(54000.0, 1000.0) == "known"
        wait = R.pause(data)
        assert R.SOONEST <= wait < R.EVERY and (wait + R.TOOK) * R.SPRINT <= 21000.0, "210 m are left: the next one is done before a sprint is out"
        assert at(20000.0, 2000.0) == "known" and at(54000.0, 2036.0) == "known" and R.pause(data) < wait, "he rides: sooner still"
        assert at(60000.0, 3000.0) == "new" and R.pause(data) == R.EVERY, "a new circle around him"


def test_stay_waits_for_the_next_game():
    now, said = [0.0], []
    left = ["known", *["no game"] * R.GONE, "no game", "known", *["no game"] * R.GONE]
    seen = []
    code = R.loop(lambda: seen.append(1) or (left.pop(0) if left else "no game"), said.append, lambda s: now.__setitem__(0, now[0] + s),
                  lambda: now[0], lambda: 45.0, stay=True)
    assert code == 0 and not left and now[0] > R.WAIT, "it ends by itself when no other game comes"
    assert [s.split(".")[0] for s in said] == ["The game is closed"] * 2 + ["No other game was started"], said


def test_the_tools_are_there():
    assert R.TREES.is_file() and R.GRIDS.is_file()
    code, said = R.tool(str(R.TREES), "--selftest")
    assert code == 0 and "selftest ok" in said, said


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
