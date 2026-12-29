"""ALTA_TREE_KIND (ds/world/tree_kinds.py): a felled tree falls as its own kind. ALTA_CHIPS (ds/world/chips.py): chips, dust, leaves.
In the whole server, offline, with the made-up trees of test_tree_falls.py. `python tests/test_tree_kinds.py [part of a name]`"""
import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import chips, fires, producer as P, timber, tree_kinds as K, weapons  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_tree_falls import ASPEN, beside, fell, made_up, started  # noqa: E402


def mesh(g, key):
    return fires.mesh_of(g.server.world.things[g.server.timber.trees[key][1]])


def test_every_name_has_one_number_of_its_own():
    assert len(K.NAMES) == len(set(K.NAMES)) == 79 and K.FIRST + len(K.NAMES) <= 23900
    assert all(K.path(n) and weapons.asset_number(K.path(n)) is None for n in K.NAMES)
    assert K.NAMES[0] == "FoliageMesh_black_oak_lrg_01" and K.NAMES[44] == "yellow_pine_sml_02" and K.NAMES[-1] == "yellow_pine_med_03", "the order is for good"
    file = Path(__file__).resolve().parents[1] / "data" / "foliage_places.json"
    if file.exists():                                    # the owner's own copy: every upright tree of the world is known
        rows = json.loads(file.read_text(encoding="utf-8"))["meshes"]
        for name in (n for n, r in rows.items() if r["kind"] == "tree" and not n.startswith("sculpted")):
            assert weapons.asset_number(K.path(name)) is not None or name in K.NAMES, name


def test_an_aspen_falls_as_an_aspen():
    big, _thin = made_up()
    with started(ALTA_TREE_KIND="1") as g:
        key, _site = fell(g, big)
        n = K.FIRST + K.NAMES.index(ASPEN)
        assert mesh(g, key) == n and P.ANNOUNCED[n] == P.ds_asset_id(f"{K.path(ASPEN)}.{ASPEN}")
        g.play(seconds=2.5)
        thing = g.server.world.things[g.server.timber.trees[key][1]]
        assert thing.entity.rotation[0] == -88.0
        g.server.timber.drop(key)
        g.server.gather.sites.clear()
        g.play(seconds=1.5)
        assert n not in P.ANNOUNCED, "a tree that is gone takes no room"
        assert not g.faults.lines, g.faults.lines


def test_off_or_unknown_it_is_a_cottonwood():
    big, _thin = made_up()
    with started() as g:
        key, _site = fell(g, big)
        assert mesh(g, key) == timber.TREE and not [n for n in P.ANNOUNCED if 23800 <= n < 23900]
        assert chips._now is None and not set(chips.ENTITIES.values()) & set(g.server.world.producer.entities)
    with started(ALTA_TREE_KIND="1") as g:
        real, K.FOLDERS = K.FOLDERS, ()
        try:
            key, _site = fell(g, big)
        finally:
            K.FOLDERS = real
        assert mesh(g, key) == timber.TREE


def test_chips_fly_and_leaves_come_down():
    big, _thin = made_up()
    with started(ALTA_CHIPS="tree,leaves") as g:
        key, _site = fell(g, big)
        g.play(seconds=0.5)
        me, w = chips._now, g.server.world
        assert "tree" in me.guns and me.told and not me.failed, (me.told, me.failed)
        which, number, where = me.told[-1]
        assert which == "tree" and number == 23802 and math.dist(where[:2], big[:2]) < 160 and where[2] > big[2]
        g.play(seconds=2.5)
        which, number, where = me.told[-1]
        assert which == "leaves" and number == 10036 and 500 < math.dist(where[:2], big[:2]) < 2000
        assert {13312, 13314} <= set(w.producer.entities) and 13313 not in w.producer.entities
        assert not g.faults.lines, g.faults.lines


def test_dust_by_the_kind_of_rock():
    assert chips.effect_of_rock("Stone rock") == 2896 and chips.effect_of_rock("Dirt x") == 3813
    assert chips.effect_of_rock("Coal_Large coal") == 23803 and chips.effect_of_rock("Iron_Generic_Ore Iron") == 23805
    made_up()
    with started(ALTA_CHIPS="rock") as g:
        gather = g.server.gather
        x, y, z = g.server.world.player.position
        for _ in range(3):
            chips.hit(gather, "pickaxe", "rock", "Stone rock", (x + 200.0, y, z))
            g.play(seconds=0.6)
        assert [t[:2] for t in chips._now.told] == [("rock", 2896)] * 3
        chips.hit(gather, "axe", "tree", "aspen", (x + 200.0, y, z))
        g.play(seconds=0.6)
        assert len(chips._now.told) == 3, "the word tree is not on"
        assert 23803 not in P.ANNOUNCED or chips.joined(g.server) and 23803 not in P.ANNOUNCED
        assert not g.faults.lines, g.faults.lines


if __name__ == "__main__":
    run(globals())
