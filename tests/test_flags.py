"""ALTA_FLAGS (ds/world/flags.py): the flags of the outposts. In the whole server, offline. `python tests/test_flags.py [name]`"""
import math
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import flags as F, weapons as W  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_town_chests import go  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

BASE = {"ALTA_OUTPOSTS": "1", "ALTA_SPAWNS": "0", "ALTA_WILDLIFE": "0"}


def test_every_kind_has_its_two_numbers():
    for recipe in F.CLOTHS:
        (_root, (_two, script, state)) = F.scripts(recipe)
        assert script == 2437 and state["branch_value"] == 1 and state["var_values"][1].netid == 4929
        assert state["var_values"][0].netid == W.asset_number(F.CLOTHS[recipe]) is not None
    assert F.scripts("DCR_Flag_Outpost_Horses") is None


def test_a_flag_hangs_at_the_outpost_and_goes_with_it():
    with Started(ALTA_FLAGS="1", **BASE) as g:
        w, me = g.server.world, F._now
        if me is None:                                   # no places were read on this disk: the rule alone
            assert w.outposts.source != "read"
            place = SimpleNamespace(key="x", name="Test", kind="Outpost_General", at=(*w.player.position[:2], w.player.position[2]), yaw=90.0)
            me = F._now = F.Flags(w, SimpleNamespace(places=[place], kinds=w.outposts.kinds, source="read"))
        place = me.flags()[0][0]
        room = w.room_bits
        go(g, place.at, 1.0)
        me.show()
        assert place.key in me.pieces.up and w.room_bits < room
        e = w.producer.entities[me.pieces.up[place.key]]
        at = me.outposts.kinds[place.kind]["stands"]["flag"]["at"]
        assert abs(math.dist(e.position[:2], place.at[:2]) - math.hypot(*at[:2])) < 1.0 and abs(e.position[2] - place.at[2] - at[2]) < 1.0
        go(g, (place.at[0] + 60000.0, place.at[1], place.at[2]), 0.5)
        me.show()
        assert place.key not in me.pieces.up
        assert not g.faults.lines, g.faults.lines


def test_off_and_where_no_building_stands():
    with Started(**BASE) as g:
        assert F._now is None
        os.environ["ALTA_FLAGS"] = "1"
        w = g.server.world
        real, w.outposts = w.outposts, SimpleNamespace(source="own", places=[], kinds={})
        try:
            assert F.joined(g.server) is None
        finally:
            w.outposts = real
        assert not [n for n in F.NUMBERS if n in w.producer.entities]


if __name__ == "__main__":
    run(globals())
