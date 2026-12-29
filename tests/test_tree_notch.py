"""ALTA_TREE_NOTCH (ds/world/tree_notch.py): the notch in one of the game's own trees while it is chopped. In the whole server, offline, with
the made-up trees of test_tree_falls.py; the aspen has 15 limbs. The form itself was never sent to the game. `python tests/test_tree_notch.py`"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import foliage, producer as P, sim, tree_kinds, tree_notch as N, weapons  # noqa: E402
from ds.world.gathering import Site  # noqa: E402
from ds.world.tree_notch_kinds import KINDS  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_ancient_trees import axe, chop, go  # noqa: E402
from tests.test_tree_falls import ASPEN, beside, bits, fell, made_up, started  # noqa: E402

NAME = "quaking_aspen_lrg_02"


def ours():
    return [n for n in P.ANNOUNCED if N.FIRST <= n < N.FIRST + N.EACH * len(KINDS)]


def blow(g, at, times=1):
    axe(g, "axe_t1")
    for _ in range(times):
        beside(g, at)
        chop(g)
    return next(((k, s) for k, s in g.server.gather.sites.items() if k[0] == "tree"), (None, None))


def said(g, key):
    entity = g.server.world.things[g.server.timber.notches[key][1]].entity
    return next(r for r in entity.ds_instances if r["script"] == N.SCRIPT)["state"]


def test_names_and_numbers():
    sim.load_adic(sim.DEFAULT_ADIC_PATH)
    assert N.kind(ASPEN) == NAME and N.kind("FoliageMesh_yellow_pine_lrg_seed_03") == "yellow_pine_lrg_03"
    assert N.kind("yellow_pine_sap_01") is None and KINDS[NAME] == (9, 15, frozenset(), 47.3) and KINDS["coastal_redwood_lrg_04"][0] == 40
    assert next(iter(KINDS)) == "alpine_fir_lrg_01" and len(KINDS) == 216, "the order is for good"
    assert all(tree_kinds.path(name) for name in KINDS), "of each the folder of its plain mesh is known"
    seen = [n for name in KINDS for n in N.files(name)]
    assert len(seen) == len(set(seen)) and N.FIRST + N.EACH * len(KINDS) < 1 << 16
    assert not set(seen) & {i for i, a in enumerate(sim.ADIC_RECORDS) if a}
    assert [sim.ADIC_RECORDS[n] for n in N.SOCKETS] == [f"child{i}" for i in range(15)]


def test_angle_and_cuts():
    tree = foliage.Thing(ASPEN, {"kind": "tree", "extent": [520.1, 547.8, 1479.1]}, (0.0, 0.0, 0.0, 0.8))
    cut = 90.0 - min(60.0, 47.3 * 0.8 * 0.2)
    assert math.isclose(N.angle(tree, (100.0, 0.0, 0.0)), -cut) and math.isclose(N.angle(tree, (0.0, 100.0, 0.0)), 90.0 - cut)
    turned = foliage.Thing(ASPEN, {"kind": "tree", "extent": None}, (0.0, 0.0, 0.0, 0.8, 90.0))
    assert turned.yaw == 90.0 and turned.sized and tree.yaw == 0.0 and tree.sized
    assert not foliage.Thing(ASPEN, {"kind": "tree", "extent": None}, (0.0, 0.0, 0.0, 1.0, None)).sized
    assert N.cuts([100.0, 4, [1.0, 2.0]]) == (4, [1.0, 2.0])
    most, angles = N.cuts([5000.0, 167, [float(i) for i in range(100)]])
    assert most <= N.CUTS and len(angles) == 20 and abs(len(angles) / most - 100 / 167) < 0.05, "as deep as with all of them"


def test_a_blow_shows_the_notch_and_the_fall_ends_it():
    big, _thin = made_up()
    with started(ALTA_TREE_NOTCH="1", ALTA_TREE_KIND="1") as g:
        timber, w = g.server.timber, g.server.world
        key, site = blow(g, big)
        assert site.steps[0][0] == "tree" and list(timber.notches) == [key] and bits(g) == [0b10], "the drawn one is hidden"
        state = said(g, key)
        v = state["var_values"]
        whole = site.notch[0]
        assert state["branch_value"] == N.BITS and v[N.HEALTH] == whole - 30.0 and v[N.HEALTH_MAX] == whole
        assert v[N.CHOPS] == min(N.CUTS, math.ceil(whole / 30.0)) and len(v[N.ANGLES].items) == 1
        limbs = v[N.BRANCHES].items
        assert len(limbs) == 15 and [x.values[1].number for x in limbs] == list(N.SOCKETS)
        assert all(x.values[5].items[0].values[1].number == N.SOCKETS[0] for x in limbs)
        number = timber.notches[key][1]
        entity = w.things[number].entity
        assert tuple(entity.position) == tuple(big) and w.things[number].join
        first = ours()
        assert set(first) <= set(N.files(NAME)) and all(weapons.asset_number(N.files(NAME)[n]) is None for n in first)
        mesh = v[N.MESH].netid
        plain = tree_kinds.path(NAME)
        assert plain.endswith("Aspen/quaking_aspen_01/quaking_aspen_lrg_02") and v[N.PIECES] == 9.0
        assert weapons.asset_number(plain) == mesh or P.ANNOUNCED[mesh] == P.ds_asset_id(f"{plain}.{NAME}"), "the plain mesh, not FoliageMesh_"
        assert math.isclose(v[N.SIZE], 47.3 * 0.8)
        g.play(seconds=2.0)
        assert ours() == first
        blow(g, big)
        v = said(g, key)["var_values"]
        assert timber.notches[key][1] == number and len(v[N.ANGLES].items) == 2 and v[N.HEALTH] == whole - 60.0
        g.play(seconds=1.0)
        fell(g, big)
        g.play(seconds=1.0)
        assert not timber.notches and number not in w.things and not ours() and site.notch is None
        assert key in timber.falls and bits(g) == [0b10]
        assert not g.faults.lines, g.faults.lines


def test_far_away_it_goes_and_comes_back():
    big, _thin = made_up()
    with started(ALTA_TREE_NOTCH="1") as g:
        timber = g.server.timber
        key, site = blow(g, big, 2)
        go(g, (big[0] + 20000.0, big[1], big[2]), 1.5)
        assert not timber.notches and bits(g) == [0b11] and not ours() and len(site.notch[2]) == 2
        beside(g, big)
        g.play(seconds=1.5)
        assert list(timber.notches) == [key] and len(said(g, key)["var_values"][N.ANGLES].items) == 2 and bits(g) == [0b10]
        saved = g.server.gather.state()
        g.server.gather.restore(saved)
        assert g.server.gather.sites[key].notch == site.notch
        assert not g.faults.lines, g.faults.lines


def test_off_or_without_what_it_needs_nothing_changes():
    big, _thin = made_up()
    for more in ({}, {"ALTA_TREE_NOTCH": "1", "ALTA_PLANT_GONE": "seedling"}, {"ALTA_TREE_NOTCH": "1", "ALTA_TREES": "steady"}):
        with started(**more) as g:
            key, site = blow(g, big, 2)
            assert key and not g.server.timber.notches and site.notch is None and "notch" not in site.plain(0.0) and not ours()
            assert not g.faults.lines, g.faults.lines
    assert "notch" not in Site("a", []).plain(0.0)


def test_no_room_no_notch_until_there_is():
    big, _thin = made_up()
    with started(ALTA_TREE_NOTCH="1") as g:
        assert g.server.world.room_bits is not None
        took, N.ANNOUNCED_BITS = N.ANNOUNCED_BITS, 10 ** 9
        try:
            key, site = blow(g, big)
        finally:
            N.ANNOUNCED_BITS = took
        assert key and not g.server.timber.notches and not ours() and site.notch, "it goes on being counted"
        g.play(seconds=1.5)
        assert key in g.server.timber.notches
        assert not g.faults.lines, g.faults.lines


def test_every_name_is_in_the_trees_own_file():
    """Where the owner's reading of the game's files lies (never in Git): each name that can be sent stands in the ACM_ file of its tree."""
    import pickle
    from pathlib import Path
    file = Path(__file__).resolve().parents[2] / "emulator_out/swarm16/data/acm.pickle"
    if not file.is_file():
        return print("     no acm.pickle here: not looked at")
    data = pickle.loads(file.read_bytes())
    for name in KINDS:
        known = set(data["ACM_" + name]["names"])
        assert set(N.files(name).values()) | {tree_kinds.path(name)} <= known, name


def test_the_reader_brings_the_turn():
    """foliage_peek.py: the fifth number of a row, and a row read before that is made whole."""
    import importlib.util
    import struct
    from pathlib import Path
    file = Path(__file__).resolve().parents[2] / "emulator_out/swarm4/on-screen/real-trees/foliage_peek.py"
    if not file.is_file():
        return
    spec = importlib.util.spec_from_file_location("foliage_peek", file)
    peek = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(peek)
    c, s = 0.8 * math.cos(math.radians(30)), 0.8 * math.sin(math.radians(30))
    raw = struct.pack("<16d", c, s, 0, 0, -s, c, 0, 0, 0, 0, 0.8, 0, 100, 200, 300, 1)
    half = math.radians(45)                              # the component itself is turned by 90 degrees
    assert peek.instances(raw, ((0.0, 0.0, 0.0, 1.0), (0.0,) * 3, (1.0,) * 3)) == [[100.0, 200.0, 300.0, 0.8, 30.0]]
    row = peek.instances(raw, ((0.0, 0.0, math.sin(half), math.cos(half)), (0.0,) * 3, (1.0,) * 3))[0]
    assert row == [-200.0, 100.0, 300.0, 0.8, 120.0]
    old = {"version": 1, "seed": 1, "areas": [], "meshes": {}, "places": {"a": [[1.0, 2.0, 3.0, 1.0], [9.0, 9.0, 9.0, 1.0]]}}
    new = peek.merge(old, {"a": {"kind": "tree"}}, {"a": [[1.1, 2.0, 3.0, 1.0, 45.0]]}, (0, 0), 10.0, 1, "now")
    assert new["places"]["a"] == [[1.1, 2.0, 3.0, 1.0, 45.0], [9.0, 9.0, 9.0, 1.0]]


if __name__ == "__main__":
    run(globals())
