"""settlement_ground._places: the file of the places is looked at once a second, not at every question (step E of the ground plan of 28 December
2026). No live server. `python tests/test_settlement_ground.py [part of a name]`"""
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import outposts, settlement_ground as G  # noqa: E402
from tests.support import run  # noqa: E402


class Watched:
    """`with Watched(path) as w`: w.looks counts the looks at the disk, w.reads the readings of the file; w.clock is the time."""

    def __init__(self, path):
        self.path, self.looks, self.reads, self.clock = path, 0, 0, 1000.0

    def __enter__(self):
        self.old = outposts.FILE, outposts.table, G.os, G.time, dict(G._read)
        outposts.FILE = self.path
        G._read.clear()

        def stat(path):
            self.looks += 1
            return os.stat(path)

        def table(path=None):
            self.reads += 1
            return self.old[1](path)
        G.os, G.time, outposts.table = SimpleNamespace(stat=stat), SimpleNamespace(monotonic=lambda: self.clock), table
        return self

    def __exit__(self, *_):
        outposts.FILE, outposts.table, G.os, G.time, kept = self.old
        G._read.clear()
        G._read.update(kept)


def write(path, seed, when):
    path.write_text(json.dumps(dict(seed=seed, points={})), encoding="utf-8")
    os.utime(path, ns=(when, when))


def test_one_look_for_many_calls_within_a_second():
    with tempfile.TemporaryDirectory() as folder, Watched(Path(folder) / "outposts.json") as w:
        write(w.path, "622", 10 ** 18)
        first = G._places(outposts)
        for n in range(1000):
            w.clock = 1000.0 + n * 0.000999
            assert G._places(outposts) is first
        assert first["seed"] == "622" and (w.looks, w.reads) == (1, 1), (w.looks, w.reads)
        w.clock = 1001.0                                 # a second later it is looked again; the same file is not read again
        assert G._places(outposts) is first and (w.looks, w.reads) == (2, 1)


def test_a_changed_file_is_noticed_after_a_second():
    with tempfile.TemporaryDirectory() as folder, Watched(Path(folder) / "outposts.json") as w:
        write(w.path, "622", 10 ** 18)
        assert G._places(outposts)["seed"] == "622"
        write(w.path, "7", 10 ** 18 + 10 ** 9)
        w.clock += 0.9
        assert G._places(outposts)["seed"] == "622" and w.looks == 1
        w.clock += 0.1
        assert G._places(outposts)["seed"] == "7" and (w.looks, w.reads) == (2, 2)
        other = Path(folder) / "other.json"              # another path is no question of time
        write(other, "8", 10 ** 18)
        outposts.FILE = other
        assert G._places(outposts)["seed"] == "8" and w.looks == 3


def test_a_file_that_is_not_there_and_comes():
    with tempfile.TemporaryDirectory() as folder, Watched(Path(folder) / "outposts.json") as w:
        for _ in range(50):
            assert G._places(outposts) == {}
        assert (w.looks, w.reads) == (1, 1)
        write(w.path, "622", 10 ** 18)
        w.clock += 1.0
        assert G._places(outposts)["seed"] == "622"
        w.path.unlink()
        w.clock += 1.0
        assert G._places(outposts) == {}, "gone again: as before"


def test_the_real_ground_asks_the_disk_once():
    with Watched(outposts.FILE) as w:
        for _ in range(200):
            G.ground()
        assert w.looks == 1 and w.reads == 1


if __name__ == "__main__":
    run(globals())
