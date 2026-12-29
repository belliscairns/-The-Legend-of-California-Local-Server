"""The tool that reads the grids of the drawn plants from the running game (emulator_out/swarm12/seedling_hide/read_grids.py): which
reading of a grid is kept in data/plant_grids.json. No game and no real file: the pure parts, and main() over a made-up memory that is
laid out as the tool reads it (28 December 2026, the owner's notes 68 and 69).

    PYTHONPATH=. PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python tests/test_read_grids.py [part of a name]"""
import contextlib
import io
import json
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
TOOL = ROOT.parent / "emulator_out" / "swarm12" / "seedling_hide"
sys.path.insert(0, str(TOOL))
import read_grids as G  # noqa: E402 - the tool itself; importing it reads nothing

PINE, ROCK, GRASS = "FoliageMesh_yellow_pine_lrg_seed_01", "SM_granite_rocks_med_08", "Grass_01"
MESHES = [PINE, ROCK, GRASS]


def corner(a, b):
    return a * G.SQUARE - G.SHIFT, b * G.SQUARE - G.SHIFT


def row(key, mesh, *at):
    return {"key": list(key), "mesh": mesh, "sums": [0, 0], "bits": (1 << len(at)) - 1, "at": [list(p) for p in at]}


def test_a_place_on_the_corner_line_was_read_half():
    x, y = corner(185, 202)
    his = row((185, 202, 0, 8, 1, 2), PINE, (-224000.0, -167711.3, 1536.1))        # the owner's row, as it stands in his file
    assert G.whole(his) and G.on_line(his), "more than half of it lies in the square, so whole() alone took it"
    assert G.on_line(row((185, 202, 0, 3, 1, 2), PINE, (x + 5.0, y, 3.0), (x + 900.0, y + 900.0, 3.0))), "y read as zero, in one of two"
    assert not G.on_line(row((185, 202, 0, 8, 1, 2), PINE, (-222966.4, -167711.3, 1536.1), (float("nan"), 0.0, 0.0)))


def test_the_row_of_which_more_is_drawn_stays():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "places.json"
        path.write_text(json.dumps({"places": {PINE: [[-222966.4, -167711.3, 1536.1, 1.1], [-222000.0, -167000.0, 1500.0, 1.0]]}}))
        drawn = G.drawn_places(path)
        assert G.drawn_places(Path(folder) / "none.json") is None and G.drawn_places(path.parent) is None
    key = (185, 202, 0, 8, 1, 2)
    right, other = row(key, PINE, (-222966.0, -167711.0, 1536.0)), row(key, PINE, (-223261.9, -167000.3, 59.2))
    both = row(key, PINE, (-222966.4, -167711.3, 1536.1), (-222000.0, -167000.0, 1500.0))
    assert (G.proven(right, drawn), G.proven(other, drawn), G.proven(both, drawn)) == (1, 0, 2)
    assert G.proven(row(key, ROCK, (-222966.4, -167711.3, 1536.1)), drawn) == 0, "a plant of another mesh is not it"
    assert G.stays(right, other, drawn) and not G.stays(other, right, drawn) and not G.stays(right, both, drawn)
    assert G.stays(other, dict(other), drawn), "neither is better: the file is not written anew for nothing"
    assert not G.stays(other, dict(other, sums=[5, 6]), drawn), "the game's own checksums are others now: the newest"
    half = row(key, PINE, (-224000.0, -167711.3, 1536.1))
    assert G.stays(other, half, drawn) and G.stays(other, half, None), "a half reading does not take the place of a whole one"
    assert not G.stays(half, other, drawn) and not G.stays(half, right, None), "a whole one takes the place of a half one"
    assert not G.stays(None, half, drawn), "and where nothing is it comes in"
    half2 = row(key, PINE, (-224000.0, -167711.3, 1536.1), (-222000.0, -167000.0, 1500.0))
    assert not G.stays(other, half2, drawn), "but of this half one a place is drawn, and of the file's row none"
    assert not G.stays(None, other, drawn) and not G.stays(right, other, None), "nothing in the file, or nothing known of what is drawn"


class Memory:
    """In the place of the running game: what stands at which address."""
    base = 0

    def __init__(self):
        self.blocks = {}

    def put(self, at, data):
        self.blocks[at] = bytes(data)

    def read(self, at, count):
        for start, data in self.blocks.items():
            if start <= at and at + count <= start + len(data):
                return data[at - start:at - start + count]
        return None

    def q(self, at):
        raw = self.read(at, 8)
        return struct.unpack("<Q", raw)[0] if raw else 0


class Names:
    def name(self, index, _number):
        return MESHES[index]


def game(readings):
    """The memory and the table of the grids for these readings: [(key, mesh, [the places as the game holds them now])]."""
    job, objects, chunk, p, table = 0x1000, 0x3000, 0x4000, Memory(), []
    p.put(job + 0x88, struct.pack("<Q", 0x2000))
    p.put(0x2000, bytes(72))                             # no checksums: every row is "without"
    p.put(G.F.GOBJECTS, struct.pack("<Q", objects))
    p.put(objects, struct.pack("<Q", chunk))
    for i in range(len(MESHES)):
        p.put(chunk + G.F.ITEM * i, struct.pack("<Q", 0x5000 + 0x100 * i))
        p.put(0x5000 + 0x100 * i + 0x18, struct.pack("<II", i, 0))
    for n, (key, mesh, places) in enumerate(readings):
        at, spots = 0x100000 + 0x1000 * n, 0x800000 + 0x1000 * n
        r = bytearray(G.ROW)
        struct.pack_into("<Q", r, 0, MESHES.index(mesh))
        struct.pack_into("<3d", r, 0x88, key[0] * G.SQUARE, key[1] * G.SQUARE, key[2] * G.SQUARE)
        struct.pack_into("<Qii", r, 0xc8, spots, len(places), 0)
        struct.pack_into("<i", r, 0x140, len(places))
        struct.pack_into("<I", r, 0x128, (1 << len(places)) - 1)
        raw = bytearray(0x30 * len(places))
        for i, (x, y, z) in enumerate(places):           # its own place in the square, as the game holds it
            struct.pack_into("<3f", raw, 0x30 * i + 16, x - (key[0] * G.SQUARE - G.SHIFT), y - (key[1] * G.SQUARE - G.SHIFT), z - key[2] * G.SQUARE)
        p.put(at, r)
        p.put(spots, raw)
        table.append((struct.pack("<4h2I", *key), at))
    return p, job, table


def read(folder: Path, before, readings, drawn=None, named=True) -> tuple:
    """One run of the tool's main() -> ({the first four numbers of a key: its places in the file afterwards}, what it printed)."""
    out, places = folder / "plant_grids.json", folder / ("drawn.json" if named else "foliage_places.json")
    if before is not None:
        out.write_text(json.dumps({"version": 1, "seed": 622, "grids": before}), encoding="utf-8")
    if drawn is not None:
        places.write_text(json.dumps({"places": drawn}), encoding="utf-8")
    p, job, table = game(readings)
    kept = G.OUT, G.opened, G.find_job, G.table, sys.argv
    G.OUT, G.opened, G.find_job, G.table = out, lambda: (p, Names(), None), lambda _p, _h: job, lambda _p, _job: table
    sys.argv = ["read_grids.py", *(["--drawn", str(places)] if named else [])]
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said):
            assert G.main() == 0
    finally:
        G.OUT, G.opened, G.find_job, G.table, sys.argv = kept
    return {tuple(g["key"][:4]): [tuple(p) for p in g["at"]] for g in json.loads(out.read_text(encoding="utf-8"))["grids"]}, said.getvalue()


def test_which_reading_of_a_grid_is_kept():
    """main() itself, over a made-up memory. Before: a row with x read as zero was written (note 68), and a row read right was written
    over with whatever stood there when the player was far away (note 69: the rock's row holds a place where nothing is)."""
    (x, y), k = corner(185, 202), lambda d: (185, 202, 0, d, 11, 12)
    pine, pine2, rock = (x + 1033.6, y + 1888.7, 1536.1), (x + 2000.0, y + 700.0, 1500.0), (x + 1803.5, y + 2722.2, 1642.0)
    nothing = (x + 738.1, y + 2111.7, 59.2)              # inside the square, and nothing is drawn there
    drawn = {PINE: [[*pine, 1.1], [*pine2, 1.0]], ROCK: [[*rock, 0.3]]}
    before = [row(k(2), PINE, (x, pine2[1], pine2[2])),                   # read half before
              row(k(3), ROCK, rock),                                        # read right before
              row(k(4), ROCK, nothing),                                     # another grid's places before
              row(k(6), GRASS, (x + 5.0, y + 5.0, 5.0))]
    readings = [(k(0), PINE, [pine]),                                       # new, and whole
                (k(1), PINE, [(x, y + 1888.7, 1536.1)]),                    # x read as zero: the owner's pine
                (k(2), PINE, [pine2]),                                      # whole this time
                (k(3), ROCK, [nothing]),                                    # far away now: another grid's places
                (k(4), ROCK, [rock]),                                       # right this time
                (k(5), PINE, [(x - 9000.0, y + 12000.0, 4.0)]),             # nonsense outside the square: whole() refuses it, as before
                (k(6), GRASS, [(x + 50.0, y + 50.0, 5.0)])]                 # a mesh nobody reads as drawn: the newest wins, as before
    with tempfile.TemporaryDirectory() as folder:
        got, said = read(Path(folder), before, readings, drawn)
    near = lambda a, b: all(abs(u - v) < 0.06 for u, v in zip(a, b))        # noqa: E731 - the game holds single floats
    assert set(got) == {k(d)[:4] for d in (0, 1, 2, 3, 4, 6)}, got
    assert near(got[k(1)[:4]][0], (x, y + 1888.7, 1536.1)), "read half, and nothing better is there: the server needs the row (note 68)"
    assert near(got[k(0)[:4]][0], pine) and near(got[k(2)[:4]][0], pine2), "a whole reading comes in, and takes the place of a half one"
    assert near(got[k(3)[:4]][0], rock), "the row that is drawn stays"
    assert near(got[k(4)[:4]][0], rock), "the row of which nothing was drawn gives way"
    assert near(got[k(6)[:4]][0], (x + 5.0, y + 5.0, 5.0)), "neither is better: the file's stays"
    assert "6 grids, 6 plants, 2 grids new" in said and "1 too far away to be read, 1 read half" in said, said
    assert "4 written, 2 not taken" in said, said
    # without a word of what is drawn the newest whole reading wins, as it did
    with tempfile.TemporaryDirectory() as folder:
        got, said = read(Path(folder), before, readings)
        assert near(got[k(3)[:4]][0], nothing) and near(got[k(6)[:4]][0], (x + 50.0, y + 50.0, 5.0)) and "0 not taken" in said, (got, said)
    # and the file of the drawn plants beside the output is found by itself
    with tempfile.TemporaryDirectory() as folder:
        got, said = read(Path(folder), before, readings, drawn, named=False)
        assert near(got[k(3)[:4]][0], rock) and "2 not taken" in said, (got, said)
    # nothing was there before
    with tempfile.TemporaryDirectory() as folder:
        got, said = read(Path(folder), None, readings, drawn)
        assert set(got) == {k(d)[:4] for d in (0, 1, 2, 3, 4, 6)} and "6 grids new" in said, (got, said)


def test_the_file_is_written_only_when_a_row_came_in():
    """The server loads the file anew inside its step whenever it changes."""
    (x, y), key = corner(185, 202), (185, 202, 0, 0, 11, 12)
    pine, drawn = (x + 1033.6, y + 1888.7, 1536.1), {PINE: [[x + 1033.6, y + 1888.7, 1536.1, 1.1]]}
    readings = [(key, PINE, [pine]), ((185, 202, 0, 1, 11, 12), PINE, [(float("nan"), y + 5.0, 5.0), (x + 9.0, y + 9.0, 9.0), (x + 99.0, y + 9.0, 9.0)])]
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "plant_grids.json"
        _got, said = read(Path(folder), None, readings, drawn)
        assert "2 written" in said, said
        text = out.read_text(encoding="utf-8")
        G.os.utime(out, (1, 1))
        _got, said = read(Path(folder), None, readings, drawn)
        assert "0 written" in said and out.stat().st_mtime == 1 and out.read_text(encoding="utf-8") == text, said
        _got, said = read(Path(folder), None, [*readings, ((185, 202, 0, 2, 11, 12), ROCK, [(x + 50.0, y + 50.0, 5.0)])], drawn)
        assert "1 written" in said and out.stat().st_mtime > 1, said


def test_the_owners_pine_read_half_is_still_found_by_the_server():
    """The two together: what the tool writes of a half reading is what plant_gone.lone finds the pine by (note 68)."""
    from ds.world import plant_gone
    pine = (-222966.4, -167711.3, 1536.1)
    with tempfile.TemporaryDirectory() as folder:
        read(Path(folder), None, [((185, 202, 0, 8, 1, 2), PINE, [(-224000.0, *pine[1:])])], {PINE: [[*pine, 1.1]]})
        raw = json.loads((Path(folder) / "plant_grids.json").read_text(encoding="utf-8"))
    assert plant_gone.Grids(raw, {PINE: [[*pine, 1.1]]}).find(pine) == [(0, 0)]


if __name__ == "__main__":
    from tests.support import run
    run(globals(), sort=False, end="ALL OK")
