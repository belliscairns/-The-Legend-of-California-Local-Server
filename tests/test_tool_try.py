"""ALTA_TOOL_TRY (ds/world/tool_try.py): single better tools, and what they win. Offline. `python tests/test_tool_try.py [name]`"""
import os
import sys
from dataclasses import fields

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import ancient_trees, named_wood as N, tool_try, weapons as W  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_tree_falls import axe, fell, made_up, started  # noqa: E402
from tests.test_weapons import _Settings  # noqa: E402


def open_ones():
    return {k for k in W.NEW if not W.why_not(k)}


def test_one_tool_at_a_time():
    with _Settings(ALTA_WEAPON_MORE="0", ALTA_WEAPON_STAND_IN="0", ALTA_TOOL_TRY=""):
        assert open_ones() == set() and not ancient_trees.strong_axe()
        for key in tool_try.FIRST:
            with _Settings(ALTA_TOOL_TRY=key):
                assert open_ones() == {key}
        with _Settings(ALTA_TOOL_TRY="1"):
            assert open_ones() == set(tool_try.FIRST) and ancient_trees.strong_axe()
        with _Settings(ALTA_TOOL_TRY="axe_t3, recurve_bow,axe_legendary_one_shot,nonsense"):
            assert open_ones() == set(), "axe_t3 has no mesh of its own; the others are no tools of this switch"
            with _Settings(ALTA_WEAPON_STAND_IN="1"):
                assert open_ones() == {"axe_t3"}


def test_they_are_sent_as_the_tools_that_were_seen():
    for key in tool_try.FIRST:
        old, new = W.WEAPONS["pickaxe" if key.startswith("pick") else "axe"], W.WEAPONS[key]
        other = {f.name for f in fields(old) if getattr(old, f.name) != getattr(new, f.name)}
        assert other <= {"asset", "guid", "mesh", "card"} and W.asset_number(new.mesh) is not None, (key, other)


def test_in_the_hand_the_tier_four_axe_fells_and_makes_named_logs():
    big, _thin = made_up()
    with started(ALTA_TOOL_TRY="axe_t4", ALTA_NAMED_WOOD="1") as g:
        import tests.test_tree_falls as F
        real, F.axe = F.axe, lambda game, _key: axe(game, "axe_t4")
        try:
            key, site = fell(g, big)
        finally:
            F.axe = real
        assert "axe_t4" in g.server.body_anim.slots.values()
        tool = W.tool_row("axe_t4")
        assert tool["damage"] == 100.0
        timber = g.server.timber
        while site.steps[0][0] == "trunk":               # what a blow at the trunk does, without walking along it
            g.server.gather.work_thing(timber.trees[key][0], "axe_t4", tool, "tree")
        assert timber.logs and {N.key_of(p.step) for p in timber.logs} == {"log_named_finewood"}
        assert not g.faults.lines, g.faults.lines


if __name__ == "__main__":
    run(globals())
