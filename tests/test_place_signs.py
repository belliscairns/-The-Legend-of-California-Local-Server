"""ALTA_PLACE_SIGNS (ds/world/place_signs.py): the names of the outposts on boards. In the whole server, offline.
`python tests/test_place_signs.py [part of a name]`"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import fires, place_signs as S, producer as P, script_state, weapons  # noqa: E402
from ds.world.hud_status import plain  # noqa: E402
from tests.support import run, shape  # noqa: E402
from tests.test_flags import BASE  # noqa: E402
from tests.test_town_chests import go  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402


def test_the_layout_is_the_recorded_one():
    with Started(**BASE):
        rows = S.scripts(14657, 32620, 32616)
        assert [r[1] for r in rows] == [2530, S.POI, S.SIGN]
        for _, script, state in rows:
            real = shape(script, 0)
            assert (state["branch_bits"], state["var_members"], state["var_kinds"]) == (real["branch_bits"], real["var_members"], real["var_kinds"])
            assert state["branch_value"] < 1 << real["branch_bits"]
            assert len(script_state.fitting_values(state, script)) == len(state["var_values"]), script
        names = script_state.variable_names
        from ds.world import sim
        assert names(sim.ADIC_RECORDS[S.SIGN], 0) == ["Font", "FitHeight", "FitWidth", "MyPOI", "TextColor", "UpperCase"]
        assert names(sim.ADIC_RECORDS[S.POI], 0)[S.P_NAME] == "DisplayName" and names(sim.ADIC_RECORDS[S.POI], 0)[S.P_RADIUS] == "Radius"
        assert P.encode_ds_data(rows, P.DS_SYNC_REMOTE).num_bits > 0


def test_a_board_says_the_name():
    with Started(ALTA_PLACE_SIGNS="1", **BASE) as g:
        w, me = g.server.world, S._now
        assert me is not None, "the outposts of this world were read"
        key, (place, at, yaw) = next(iter(me.spots().items()))
        room = w.room_bits
        go(g, at, 1.5)
        me.show()
        assert key in me.pieces.up and key in me.boards and w.room_bits < room, g.faults.lines
        number, board = me.pieces.up[key], w.things[me.boards[key]]
        e = w.producer.entities[number]
        assert abs(math.dist(e.position, board.place) - S.BEFORE) < 0.5 and fires.mesh_of(board) == 4305
        e.ds_lost(True)
        rows = e.ds_data(e.appear_frame + 1).told[2]
        assert rows[2][2]["var_values"][S.S_PLACE].entity_id == number, "it is its own place"
        assert P.ANNOUNCED[rows[1][2]["var_values"][S.P_NAME].number] == plain(place.name)
        assert rows[2][2]["var_values"][S.S_FONT].netid == weapons.asset_number(S.FONT) is not None
        again = S.joined(g.server)                       # a rejoin into the kept world leaves no second board
        assert board.number not in w.things and not me.boards and again is not me
        go(g, (at[0] + 60_000.0, at[1], at[2]), 1.5)
        again.show()
        assert not again.boards and not set(range(32616, 32700)) & set(P.ANNOUNCED)
        assert not w.producer.failures and not [f for f in g.faults.lines if "OUTPOST" in f or "NOT sent" in f], g.faults.lines


def test_off_is_nothing():
    with Started(**BASE) as g:
        assert S._now is None and not any(n in g.server.world.producer.entities for n in S.NUMBERS)


if __name__ == "__main__":
    run(globals())
