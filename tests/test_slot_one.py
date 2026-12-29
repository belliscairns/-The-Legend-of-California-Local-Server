"""The first slot of the backpack (slot number 0) is a slot like the others (22 December 2026).
Run: PYTHONPATH=. python tests/test_slot_one.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_inventory import _OPT, _STACK_SHAPE, _round_trip  # the game's reader, written from its decompiled code

from ds.unreal.bitio import BitReader
from ds.world import inventory as inv, script_state


def _what_the_game_reads(bag):
    """{member number: value} of the container script's variables, read back from the bits the server sends."""
    st = bag._instances("backpack_small")[3]["state"]
    kinds = {"14d401600": _OPT, "14d447968": ("number",), "14d447728": ("bool",)}
    order = [("map", _STACK_SHAPE) if n in (9, 10) else kinds.get(k[1], ("number",)) for n, k in enumerate(st["var_kinds"])]
    values = script_state.fitting_values(st, 24)
    assert values == st["var_values"]                        # nothing was thrown out for its kind
    return _round_trip(order, values)


def _being_dragged(got, slot):
    """The rule of the container script (node 258 of its source): a tile that is "being dragged" is dark and dead."""
    return slot in got[10] or got[21] == slot


def test_no_slot_is_being_dragged():
    got = _what_the_game_reads(inv.Bag([("stone", 3), ("potato", 5)]))
    assert got[21] == got[22] == -1.0
    assert not any(_being_dragged(got, slot) for slot in range(30))


def test_leaving_the_two_numbers_out_breaks_the_first_slot_and_no_other():
    """What the server did until 22 December 2026."""
    bag = inv.Bag([("stone", 3), ("potato", 5)])
    kept, inv._IC_NO_SLOT, os.environ["ALTA_START_VALUES"] = inv._IC_NO_SLOT, {}, "0"
    try:
        got = _what_the_game_reads(bag)
        del os.environ["ALTA_START_VALUES"]                  # the start values of the script alone put it right as well
        state = bag._instances("backpack_small")[3]["state"]
        assert state["start_values"] == {21: -1.0, 22: -1.0} and script_state.fitting_values(state, 24)[21] == -1.0
    finally:
        inv._IC_NO_SLOT = kept
        os.environ.pop("ALTA_START_VALUES", None)
    assert [slot for slot in range(30) if _being_dragged(got, slot)] == [0]


def test_the_first_three_slots_read_back_alike():
    got = _what_the_game_reads(inv.Bag([("stone", 3), ("potato", 5), ("stone", 1)]))
    assert {n: (s[0], s[1], s[3]) for n, s in got[9].items()} == {0: (61, 3.0, True), 1: (62, 5.0, True), 2: (63, 1.0, True)}
    assert all(s[4:7] == [False, False, False] for s in got[9].values())       # not locked, no bonus
    assert got[18:21] == [27.0, 30.0, 30.0] and got[23] == 3.0                   # free, base, all slots; used


def test_a_full_bag_and_an_empty_one():
    assert len(_what_the_game_reads(inv.Bag([("stone", n + 1) for n in range(inv.MOST_ITEMS)]))[9]) == inv.MOST_ITEMS
    got = _what_the_game_reads(inv.Bag([]))
    assert got[9] == {} and got[18] == 30.0 and got[21] == -1.0


def test_the_selection_script_goes_along_only_when_asked():
    from ds.world import producer as P, sim
    bag, was = inv.Bag([("stone", 3)]), os.environ.pop("ALTA_ITEM_SELECT", None)
    try:
        assert bag.body_scripts("12:c") == "12:c,650:0,703:0"                 # as before
        os.environ["ALTA_ITEM_SELECT"] = "1"
        assert bag.body_scripts("12:c") == "12:c,650:0,703:0,3257:0"
        assert bag.body_scripts("3257,12") == "3257,12,650:0,703:0"           # not twice
    finally:
        os.environ.pop("ALTA_ITEM_SELECT")
        if was is not None:
            os.environ["ALTA_ITEM_SELECT"] = was
    st = script_state.state_for(sim.ADIC_RECORDS[inv.NETID_UI_MANAGER], P.DS_SYNC_SIMULATED)
    assert (st["branch_bits"], st["var_members"]) == (1, 0)                   # one bit, no variables
    w = P.encode_ds_data([(1, inv.NETID_UI_MANAGER, st)], P.DS_SYNC_SIMULATED)
    r = BitReader(w.to_bytes(), w.num_bits)
    assert r.read_bit() == 1
    back = P.decode_ds_data(r)
    assert [(i["script"], i["branch_bits"]) for i in back["instances"]] == [(inv.NETID_UI_MANAGER, 1)], back


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok", name)
