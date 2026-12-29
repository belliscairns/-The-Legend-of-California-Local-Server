"""ALTA_TREES=steady,fall,reach (ds/world/timber.py) in the whole server: one of the game's own trees that is felled falls and goes,
server trees do not come and go near the player. Offline; trees and grids are made up. Standalone: python tests/test_tree_falls.py"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import foliage, gathering, plant_gone, timber  # noqa: E402
from tests.test_ancient_trees import axe, chop, go  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

FOLDER = Path(tempfile.mkdtemp())
X, Y = -262000.0, -69000.0                               # inland; the ground's height is asked of the land in the test
ASPEN, THIN = "FoliageMesh_quaking_aspen_lrg_02", "quaking_aspen_sml_02"
KEY = (172, 233, -1, 5, 0x379C3095, 0xDCD23492)
ON = {"ALTA_TREES": "steady,fall,reach", "ALTA_PLANT_GONE": "seedling,pick,tree,rock"}


def made_up():
    from ds.world import terrain
    z, z2 = (terrain.land().at(x, Y) for x in (X, X + 3000.0))
    foliage.FILE, plant_gone.FILE = FOLDER / "places.json", FOLDER / "grids.json"
    foliage.FILE.write_text(json.dumps({
        "version": 1, "seed": 622, "areas": [[X, Y, 9000.0, 7, "made up"]],
        "meshes": {ASPEN: {"kind": "tree", "recipe": "DCR_ResourceNode_Wood_QuakingAspen", "guessed": False, "extent": [520.1, 547.8, 1479.1]},
                   THIN: {"kind": "tree", "recipe": "DCR_ResourceNode_Wood_Sapling", "guessed": False, "extent": [35.0, 31.0, 567.7]}},
        "places": {ASPEN: [[X, Y, z, 0.8]], THIN: [[X + 3000.0, Y, z2, 0.3]]}}), encoding="utf-8")
    plant_gone.FILE.write_text(json.dumps({"version": 1, "seed": 622, "grids": [
        {"key": KEY, "mesh": ASPEN, "sums": (1, 2), "bits": 0b11, "at": [[X, Y, z], [X + 3000.0, Y, z2]]}]}), encoding="utf-8")
    return (X, Y, z), (X + 3000.0, Y, z2)


class Fresh(Started):
    """The saved world of the test before this one had felled trees."""
    def __enter__(self):
        g = super().__enter__()
        g.server.gather.sites.clear()
        if g.server.gather.gone is not None:
            g.server.gather.gone.look()
        g.play(seconds=1.5)
        return g


def started(**more):
    return Fresh(**{**switches(), "ALTA_SAVE": "0", "ALTA_OUTPOST_DEFENCE": "0", "ALTA_WILDLIFE": "0", "ALTA_BANDITS": "0",
                      "ALTA_ZONES": "0", **ON, **more})


def beside(g, at, far=150.0):
    go(g, (at[0] - far, at[1], at[2]), 0.7)
    g.server.commands.look(0.0, 0.0)
    g.server.timber.yaw = 0.0


def bits(g):
    return [b for _thing, b in g.server.gather.gone.made.values()]


def fell(g, at, far=150.0):
    """Chops until the tree's first step is over -> its key and site."""
    axe(g, "axe_t1")
    for _ in range(25):
        beside(g, at, far)
        chop(g)
        for key, site in g.server.gather.sites.items():
            if key[0] == "tree" and site.at and math.dist(site.at[:2], at[:2]) < 5 and (not site.steps or site.steps[0][0] != "tree"):
                return key, site
    raise AssertionError(g.server.gather.sites)


def test_a_real_tree_falls_and_becomes_logs_and_a_stump():
    big, _thin = made_up()
    with started() as g:
        t, w = g.server.timber, g.server.world
        key, site = fell(g, big)
        assert key in t.stand_ins and bits(g) == [0b10], (t.trees, bits(g))
        tree, n = t.trees[key]
        g.play(seconds=2.5)
        assert w.things[n].entity.rotation[0] == -88.0
        yaw = t.falls[key][1]
        x, y, z = timber.offset(big, yaw, 500.0)         # half way along the trunk, 5 m from its foot
        for _ in range(12):
            if site.steps[0][0] != "trunk":
                break
            left = site.steps[0][1]
            go(g, (x - 100.0, y, g.server.gather.land.at(x - 100.0, y)), 0.3)
            g.server.gather._aim = lambda: (g.server.combat.eye(), foliage.facing(-55.0, 0.0))      # he looks down at it
            chop(g)
            del g.server.gather._aim
            assert site.steps[0][0] != "trunk" or site.steps[0][1] < left, "the trunk is met where it lies"
        assert t.logs and site.steps[0][0] == "stump" and key not in t.falls
        beside(g, big)
        g.play(seconds=1.5)
        assert key in t.stand_ins and w.things[t.trees[key][1]].entity.rotation in (None, (0.0, 0.0, 0.0)), "the stump stands there"
        assert bits(g) == [0b10]
        # it grows back while he is far away: the real one is drawn again, the stand-in is gone
        site.back, site.steps = w.clock, []
        go(g, (X + 30000.0, Y), 0.5)
        g.server.gather.tend(); g.server.gather._watch(); g.play(seconds=1.5)
        assert key not in g.server.gather.sites and key not in t.trees and not t.stand_ins and bits(g) == [0b11]


def test_a_thin_one_falls_and_is_gone():
    _big, thin = made_up()
    with started() as g:
        t = g.server.timber
        key, site = fell(g, thin)
        assert not site.steps and site.back is not None and bits(g) == [0b01] and key in t.thin
        g.play(seconds=4.0)
        assert key not in t.trees and not t.thin and not t.falls and bits(g) == [0b01]


def test_a_trunk_that_lies_from_the_start_becomes_logs():
    """ALTA_GAME_NUMBERS=lying_trunk: nothing falls and no stump comes; the logs lie there and the real one is hidden."""
    _big, at = made_up()
    rows = json.loads(foliage.FILE.read_text(encoding="utf-8"))
    rows["meshes"][THIN] = {"kind": "tree", "recipe": "DCR_ResourceNode_Wood_PreFelled", "guessed": False, "extent": [52.6, 309.4, 38.8]}
    rows["places"][THIN][0][3] = 1.0
    foliage.FILE.write_text(json.dumps(rows), encoding="utf-8")
    with started(ALTA_GAME_NUMBERS="lying_trunk") as g:
        t, gather = g.server.timber, g.server.gather
        thing = next(p for p in gather._places().around(*at[:2], 50, "tree"))
        axe(g, "axe_t1")
        beside(g, at, 100.0)
        key, before = ("tree", thing.id, 0), len(t.logs)         # the logs of the test before are kept
        for chops in range(1, 30):
            gather.work_thing(thing, "axe", gathering.data()["tools"]["axe"], "tree")
            g.play(seconds=0.3)
            assert key not in t.stand_ins and key not in t.falls and key not in t.trees
            if gather.sites[key].back is not None:
                break
        assert chops == 9 and len(t.logs) - before == 4 and not gather.sites[key].steps, (chops, len(t.logs))
        g.play(seconds=1.5)
        assert bits(g) == [0b01] and not g.server.world_errors


def test_without_the_words_it_is_as_before():
    big, _thin = made_up()
    with started(ALTA_TREES="") as g:
        t = g.server.timber
        key, site = fell(g, big)
        assert not t.stand_ins and key not in t.trees and not bits(g)[1:] and site.steps[0][0] == "trunk"
    with started(ALTA_PLANT_GONE="seedling") as g:       # the real one cannot be hidden: no second one beside it
        key, site = fell(g, big)
        assert not g.server.timber.stand_ins and bits(g) == []


def run(g, frm, seconds):
    """At a run through the land -> how near the player was when a server tree came or went."""
    t, near = g.server.timber, []
    seen = {k: tree for k, (tree, _n) in t.trees.items()}
    x, y = frm
    for _ in range(int(seconds / .5)):
        x += 300.0
        go(g, (x, y), 0.5)
        now = {k: tree for k, (tree, _n) in t.trees.items()}
        near += [tree.far(x, y) for k, tree in {**seen, **now}.items() if (k in seen) != (k in now)]
        seen = now
    return near


def test_server_trees_come_and_go_far_away_and_not_among_real_ones():
    made_up()
    with started() as g:
        t = g.server.timber
        go(g, (X, Y), 2.0)
        assert not [1 for tree, _n in t.trees.values() if math.dist((tree.x, tree.y), (X, Y)) < 9000.0], "real ones stand there"
        go(g, (X + 40000.0, Y), 2.0)
        first = len(t.trees)
        near = run(g, (X + 40000.0, Y), 30)
        assert first and t.trees and min(near, default=9e9) > 7000.0, (first, sorted(near)[:5])
    with started(ALTA_TREES="") as g:
        go(g, (X + 40000.0, Y), 2.0)
        assert min(run(g, (X + 40000.0, Y), 30)) < 4400.0, "before: they came and went before his eyes"


def test_the_axe_reaches_one_step_farther():
    big, _thin = made_up()
    with started() as g:
        fell(g, big, far=270.0)
    with started(ALTA_TREES="steady,fall") as g:
        try:
            fell(g, big, far=270.0)
        except AssertionError:
            return
        raise AssertionError("without the word it is too far")


if __name__ == "__main__":
    part = (sys.argv[1:] or [""])[0]
    for name, test in list(globals().items()):
        if name.startswith("test_") and part in name:
            test()
            print("ok", name)
    print("ALL OK")
