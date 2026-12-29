"""Rows of data/plant_grids.json that the tool read wrong (28 December 2026, the owner's notes 68, 69 and what came with them):
ds/world/plant_gone.py (not_read, lone), foliage.with_grids, what timber.py says when nothing falls, and the line of a second rock with
nothing left (gathering._used_up, red_message.anew). Offline. The trees, rocks and grids are made up after his rows; one test reads his
own two data files, and only reads them.

    PYTHONPATH=. PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python tests/test_plant_rows.py [part of a name]

The two tests in the whole server run with every switch of the start file (run_server.bat and its seven files, swarm17 too), but
without animals, bandits and zones, which would only come between him and the tree."""
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ds.world import foliage, gathering, plant_gone, red_message, timber  # noqa: E402
from tests.support import start_file  # noqa: E402
from tests.test_ancient_trees import go  # noqa: E402
from tests.test_tree_falls import Fresh, fell  # noqa: E402

FOLDER = Path(tempfile.mkdtemp())
X, Y = -262000.0, -69000.0                               # inland, as test_tree_falls.py; the square (173, 233) of the grids
CORNER = (173 * plant_gone.SQUARE - plant_gone.SHIFT, 233 * plant_gone.SQUARE - plant_gone.SHIFT)       # (-262400, -70400)
PINE, ASPEN = "FoliageMesh_yellow_pine_lrg_seed_01", "FoliageMesh_quaking_aspen_med_03"
ROCK_A, ROCK_B, ROCK_C = "SM_granite_rocks_med_04", "SM_granite_rocks_med_08", "SM_granite_rocks_med_02"
MESHES = {PINE: {"kind": "tree", "recipe": "DCR_ResourceNode_Wood_SugarPine", "guessed": False, "extent": [437.4, 478.5, 1393.7]},
          ASPEN: {"kind": "tree", "recipe": "DCR_ResourceNode_Wood_QuakingAspen", "guessed": False, "extent": [520.1, 547.8, 1479.1]},
          **{rock: {"kind": "rock", "recipe": "DCR_ResourceNode_Stone", "guessed": False, "extent": [116.1, 148.3, 99.2]}
             for rock in (ROCK_A, ROCK_B, ROCK_C)}}
# his three rows, as they stand in the file (key, mesh, place); the pine is drawn at -222966.4, the rock at (-222196.5, -170077.8, 1642.0)
HIS_PINE = ((185, 202, 0, 8), PINE, (-224000.0, -167711.3, 1536.1), (-222966.4, -167711.3, 1536.1))
HIS_ROCK = ((185, 201, 0, 4), ROCK_B, (-223261.9, -170688.3, 59.2), (-222196.5, -170077.8, 1642.0))


def row(key, mesh, *at):
    return {"key": [*key, 7, 8][:6], "mesh": mesh, "sums": [1, 2], "bits": (1 << len(at)) - 1, "at": [list(p) for p in at]}


def test_a_place_on_the_corner_line_is_no_place():
    key, mesh, read, drawn = HIS_PINE
    assert plant_gone.not_read(key, read) and not plant_gone.not_read(key, drawn)
    assert plant_gone.not_read((185, 202, 0, 3), (-224000.2, -169600.0, -0.2)), "y on the line"
    assert not plant_gone.not_read(HIS_ROCK[0], HIS_ROCK[2]), "inside the square: this one cannot be told by itself"
    grids = plant_gone.Grids({"version": 1, "seed": 622, "grids": [row(key, mesh, read), row((185, 202, 0, 9), ASPEN, drawn, read)]})
    assert grids.find(read) == [] and grids.half == 2, "nothing is looked up by a place that was not read"
    assert grids.find(drawn) == [(1, 0)] and grids.found == 0, "without the drawn plants only what the file says"


def test_one_grid_and_one_drawn_plant_left_over_are_the_same_plant():
    for key, mesh, read, drawn in (HIS_PINE, HIS_ROCK):
        rows = [row(key, mesh, read)]
        assert plant_gone.lone(rows, {mesh: [[*drawn, 1.0, 0.0]]}) == {0: drawn}
        grids = plant_gone.Grids({"version": 1, "seed": 622, "grids": rows}, {mesh: [[*drawn, 1.0]]})
        assert grids.find(drawn) == [(0, 0)] and grids.spots[0] == drawn and grids.found == 1 and grids.half == 0
        assert grids.find(read) == [], "where the tool read it nothing is drawn"
        other = (drawn[0] + 400.0, drawn[1], drawn[2])
        # two drawn ones without a grid: which of them it is cannot be known
        assert plant_gone.lone(rows, {mesh: [[*drawn, 1.0], [*other, 1.0]]}) == {}
        # the second one has its own grid: the first is the one
        assert plant_gone.lone([*rows, row((*key[:3], 1), mesh, other)], {mesh: [[*drawn, 1.0], [*other, 1.0]]}) == {0: drawn}
        # another grid of the mesh in the square lacks a plant too
        assert plant_gone.lone([*rows, row((*key[:3], 1), mesh, (read[0] + 5.0, read[1] + 900.0, 3.0))], {mesh: [[*drawn, 1.0]]}) == {}
        # a grid of two plants: the number in its list is not known
        assert plant_gone.lone([row(key, mesh, read, other)], {mesh: [[*drawn, 1.0], [*other, 1.0]]}) == {}
        # the drawn one stands in another square, or is of another mesh, or the grid's own place is drawn
        assert plant_gone.lone(rows, {mesh: [[drawn[0] + plant_gone.SQUARE, drawn[1], drawn[2], 1.0]]}) == {}
        assert plant_gone.lone(rows, {"Other": [[*drawn, 1.0]]}) == {}
        good = (drawn[0] - 300.0, drawn[1], drawn[2])
        assert plant_gone.lone([row(key, mesh, good)], {mesh: [[*good, 1.0], [*drawn, 1.0]]}) == {}
    assert plant_gone.lone([row((1, 1, 0, 0), "M", (math.nan, 0.0, 0.0))], {"M": [[-812000.0, -812000.0, 5.0, 1.0]]}) == {0: (-812000.0, -812000.0, 5.0)}


def test_outside_the_read_land_no_grid_is_said_to_be_wrong():
    """Nothing is drawn in the file outside its circles: a right row there looks like a wrong one, and would hide its neighbour."""
    key, mesh, read, drawn = HIS_ROCK
    rows, there = [row(key, mesh, read)], {mesh: [[*drawn, 1.0]]}
    x, y = key[0] * plant_gone.SQUARE - plant_gone.SHIFT, key[1] * plant_gone.SQUARE - plant_gone.SHIFT
    assert plant_gone.lone(rows, there, [[x + 1600.0, y + 1600.0, 2300.0, 1, "t"]]) == {0: drawn}, "the whole square was read"
    assert plant_gone.lone(rows, there, [[*drawn[:2], 900.0, 1, "t"]]) == {}, "only the drawn rock's side of it"
    assert plant_gone.lone(rows, there, []) == {}
    out = [row(key, mesh, (x - 500.0, read[1], read[2]))]                                 # its place lies beside its square, not read
    assert plant_gone.lone(out, there, [[x + 1600.0, y + 1600.0, 2300.0, 1, "t"]]) == {0: drawn}, "within the circle"
    out = [row(key, mesh, (x - 900.0, read[1], read[2]))]
    assert plant_gone.lone(out, there, [[x + 1600.0, y + 1600.0, 2300.0, 1, "t"]]) == {}
    assert plant_gone.Grids({"version": 1, "seed": 622, "grids": rows}, there, []).find(drawn) == []


def test_the_owners_pine_and_rock_are_found_in_his_files():
    """His own two files, only read. Before: neither was in a grid, so both stayed drawn. When a later reading has the rows whole they are
    found by their place, and this still holds."""
    here = ROOT / "data"
    try:
        raw = json.loads((here / "plant_grids.json").read_text(encoding="utf-8"))
        drawn, areas = plant_gone._drawn(here / "foliage_places.json", raw.get("seed"))
    except (OSError, ValueError):
        raw = drawn = None
    if not raw or not drawn or not any(math.dist(r[:3], HIS_PINE[3]) < 1 for r in drawn.get(PINE, ())):
        print("   (not his data files: nothing to look at)")
        return
    before, grids = plant_gone.Grids(raw), plant_gone.Grids(raw, drawn, areas)
    for key, _mesh, _read, at in (HIS_PINE, HIS_ROCK):
        (found, number), = grids.find(at)
        assert grids.rows[found][0][:4] == key and number == 0, grids.rows[found]
        print(f"   {key}: {len(before.find(at))} grid(s) without the drawn plants, {len(grids.find(at))} with them")
    print(f"   {len(grids.rows)} grids; {grids.found} of one plant are looked up where it is drawn; {grids.half} places not read are left out")


def made_up():
    """His rows, moved inland: a pine whose x was read as zero, two aspens whose grid has only zeros, a rock read right (A), a rock without a
    grid (B), a rock whose grid says a place inside the square where nothing is (C)."""
    from ds.world import terrain

    def at(dx, dy):
        return (X + dx, Y + dy, round(terrain.land().at(X + dx, Y + dy), 1))
    pine, aspen, aspen2 = at(0.0, 0.0), at(1500.0, 300.0), at(1500.0, -600.0)
    a, b, c = at(600.0, 1200.0), at(1100.0, 1200.0), at(600.0, 1700.0)
    foliage.FILE, plant_gone.FILE = FOLDER / "places.json", FOLDER / "grids.json"
    foliage.FILE.write_text(json.dumps({
        "version": 1, "seed": 622, "areas": [[X, Y, 9000.0, 7, "made up"]], "meshes": MESHES,
        "places": {PINE: [[*pine, 0.8, 0.0]], ASPEN: [[*aspen, 0.8, 0.0], [*aspen2, 0.8, 0.0]],
                   ROCK_A: [[*a, 0.9, 0.0]], ROCK_B: [[*b, 0.9, 0.0]], ROCK_C: [[*c, 0.9, 0.0]]}}), encoding="utf-8")
    plant_gone.FILE.write_text(json.dumps({"version": 1, "seed": 622, "grids": [
        row((173, 233, 0, 8), PINE, (CORNER[0], pine[1], pine[2])),
        row((173, 233, 0, 3), ASPEN, (CORNER[0] - 0.2, CORNER[1], -0.2), (CORNER[0] - 0.2, CORNER[1], -0.0)),
        row((173, 233, 0, 5), ROCK_A, a),
        row((173, 233, 0, 4), ROCK_C, (X + 2000.0, Y + 500.0, 59.2))]}), encoding="utf-8")
    return {"pine": pine, "aspen": aspen, "a": a, "b": b, "c": c}


def test_what_was_read_wrong_makes_no_tree_or_rock():
    """ALTA_PLACES_MORE=1 took every place of the grids for a thing: a second pine on the corner line, a rock under the ground."""
    kept = foliage.FILE, plant_gone.FILE, os.environ.get("ALTA_PLACES_MORE")
    try:
        where = made_up()
        extra = json.loads(plant_gone.FILE.read_text(encoding="utf-8"))
        extra["grids"].append(row((173, 233, 0, 6), ROCK_A, (X + 2500.0, Y + 2500.0, 77.0), where["a"]))     # one that only the grids know
        plant_gone.FILE.write_text(json.dumps(extra), encoding="utf-8")
        os.environ.pop("ALTA_PLACES_MORE", None)
        assert len(foliage.load().things) == 6
        os.environ["ALTA_PLACES_MORE"] = "1"
        places = foliage.load()
        more = sorted((t.mesh, t.x, t.y) for t in places.things if not t.sized)
        assert more == [(ROCK_A, X + 2500.0, Y + 2500.0)], more
        assert not places.around(CORNER[0], where["pine"][1], 100.0) and not places.around(X + 2000.0, Y + 500.0, 100.0)
    finally:
        foliage.FILE, plant_gone.FILE = kept[:2]
        os.environ.pop("ALTA_PLACES_MORE", None)
        if kept[2] is not None:
            os.environ["ALTA_PLACES_MORE"] = kept[2]


def owner(**more) -> dict:
    """Every switch run_server.bat sets, in its order."""
    env = start_file()
    with open(ROOT / "switches" / "swarm17_switches.bat", encoding="utf-8", errors="replace") as f:
        env.update(re.findall(r'(?m)^\s*set "(ALTA_\w+)=(.*)"\s*$', f.read()))
    assert env["ALTA_PLANT_GONE"] == "seedling,pick,tree,rock" and env["ALTA_PLACES_MORE"] == "1" and env["ALTA_SMALL_LINES"] == "1"
    assert env["ALTA_RED_LINE"] == "own" and env["ALTA_CHAT_MESSAGES"] == "0" and "fall" in env["ALTA_TREES"]
    from ds.world import progression                     # a server that has just been started: nothing felled in the test before
    progression._last = None
    progression._kept.clear()
    return {**env, "ALTA_SAVE": "0", "ALTA_OUTPOST_DEFENCE": "0", "ALTA_WILDLIFE": "0", "ALTA_BANDITS": "0", "ALTA_ZONES": "0", **more}


def told(part) -> dict:
    """{the first four numbers of a grid: its list as the game was told}"""
    grids = plant_gone.load()
    return {grids.rows[r][0][:4]: bits for r, (_thing, bits) in part.made.items()}


def test_the_pine_whose_row_was_read_half_falls_and_goes():
    """Note 68. Before: "is in no grid that was read: it stays drawn", no falling tree, and "Timber! Chop the fallen trunk" all the same."""
    kept = foliage.FILE, plant_gone.FILE
    where = made_up()
    try:
        with Fresh(**owner()) as g:
            t, part, said = g.server.timber, g.server.gather.gone, []
            real = t.note
            t.note = lambda msg: (said.append(msg), real(msg))[1]
            key, _site = fell(g, where["pine"])
            assert key in t.stand_ins and told(part) == {(173, 233, 0, 8): 0}, (t.trees, told(part), part.unknown)
            (thing, _bits), = part.made.values()
            assert thing.position == where["pine"], "the thing that tells the list stands where the pine is drawn"
            assert said == ["Timber! Chop the fallen trunk"] and not part.unknown, said
            # the aspen: its grid of two has only zeros, which of the two it is nobody knows. It stays drawn, and that is said
            key, site = fell(g, where["aspen"])
            assert key not in t.trees and key[1] in part.unknown and told(part) == {(173, 233, 0, 8): 0}
            assert said[-1] == timber.STANDS and "Timber" not in said[-1] and site.steps[0][0] == "trunk", said
            assert len(timber.STANDS) <= 60 and not g.server.world_errors
    finally:
        foliage.FILE, plant_gone.FILE = kept


def test_a_second_rock_with_nothing_left_gets_its_own_line():
    """Note 69. Before: the line of the first rock still stood, so the second rock, which stayed drawn, got no word; nor did any later
    swing at it."""
    kept = foliage.FILE, plant_gone.FILE
    where = made_up()
    try:
        with Fresh(**owner()) as g:
            gather, red, lines = g.server.gather, red_message._now, []
            part, tool = gather.gone, gathering.data()["tools"]["pickaxe_t2"]
            real = red._new

            def new(text, *more, **named):
                line = real(text, *more, **named)
                if line is not None:
                    lines.append(text)
                return line
            red._new = new

            def hit(name, times=1, wait=0.3):
                thing, = gather._places().around(*where[name][:2], 50.0, "rock")
                for _ in range(times):
                    gather.work_thing(thing, "pickaxe_t2", tool, "rock")
                    g.play(seconds=wait)
                return ("rock", thing.id, 0)

            def left() -> int:
                return lines.count("Nothing is left here")
            go(g, (where["a"][0] - 200.0, where["a"][1]), 0.5)
            a = hit("a", 2)
            assert gather.sites[a].back is not None and told(part) == {(173, 233, 0, 5): 0} and left() == 0, (
                gather.sites[a].back, gather.sites[a].steps, told(part), part.unknown, lines)
            hit("a")
            assert left() == 1, lines
            hit("a")
            assert left() == 1, "the same rock while its words stand: no new message, as before"
            # C: the grid says a place where nothing is, and it is the only one of its mesh in the square: found, and it goes
            c = hit("c", 2)
            assert gather.sites[c].back is not None and told(part) == {(173, 233, 0, 5): 0, (173, 233, 0, 4): 0}, (told(part), part.unknown)
            # B is in no grid: it stays drawn. Its own line comes though the first rock's same words still stand
            b = hit("b", 2)
            assert gather.sites[b].back is not None and b[1] in part.unknown and left() == 1
            hit("b")
            assert left() == 2, lines
            hit("b", 2)
            assert left() == 2, "and again only once while they stand"
            g.play(seconds=10.0)
            hit("b")
            assert left() == 3, "it is still drawn: a later swing says so again"
            assert {a, b} <= gather._told and c not in gather._told and not g.server.world_errors, g.server.world_errors
            # A was taken from the picture: a swing through the empty spot said it once, and says nothing more
            assert part.hidden(gather.sites[a].at) and not part.hidden(gather.sites[b].at)
            g.play(seconds=10.0)
            hit("a")
            assert left() == 3, "nothing is drawn there any more"
    finally:
        foliage.FILE, plant_gone.FILE = kept


if __name__ == "__main__":
    from tests.support import run
    run(globals(), sort=False, end="ALL OK")
