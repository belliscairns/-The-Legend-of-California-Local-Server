"""The bar on the HUD while something is made, and its cross (ds/world/craft_window.py, ALTA_CRAFT_BAR). Offline: NOT SEEN in the game."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import craft_window as W, producer, script_state, windows  # noqa: E402
from ds.world.chaser import SECONDS_PER_FRAME  # noqa: E402
from ds.world.inventory import AssetRef, EntityRef  # noqa: E402
from tests.test_craft_window import Hooks, craft_shot  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

K = windows.WINDOWS["crafting"].key
AXE = 3482


def _started(bar="1"):
    W._now = None                                            # the join of the test before
    return Started(ALTA_CRAFT_INSIDE="menu", ALTA_CRAFT_BUTTON="slot", ALTA_CRAFT_BAR=bar)


def _click(s, amount):
    s._on_one_shots([dict(craft_shot(AXE, amount), Frame={"Value": s.input_seen}, Id=_click.id)])
    _click.id += 1


def _cross(s, entity, part=5):
    leaving = {"Name": f"_+DR_CraftingSlot+RootScript_Proxy{part}+OutLink0", "Type": "0", "TypeStore": 0,
               "Value": {"OnCancel_Player": 3}}
    s._on_one_shots([{"UserWidgetInputs": [], "ClientOnlyExitInputs": [{"SourceNodeId": {"Data": {
        "EntityId": entity, "InstanceId": 1, "NodeIndex": 3}}, "Data": leaving, "LinkIndex": 0}],
        "Frame": {"Value": s.input_seen}, "Id": _click.id}])
    _click.id += 1


_click.id = 1


def _told(s):
    """What the slot was last sent with: (bits, values)."""
    entity = s.world.producer.entities[s.trade.crafting.button.slot]
    state = entity.told_last[2][0]["state"]
    return state["branch_value"], state["var_values"]


def _watch(s):
    entity = s.world.producer.entities[s.trade.crafting.button.slot]
    entity.told_last, entity.sent_bits, real = None, [], entity.ds_data

    def ds_data(frame):
        got = real(frame)
        if got is not None:
            entity.told_last = got.told
            entity.sent_bits.append(got.num_bits)
        return got
    entity.ds_data = ds_data
    return entity


def test_the_bar():
    with Hooks() as h, _started() as g:
        s = g.server
        craft, button = s.trade.crafting, s.trade.crafting.button
        assert button.bar and button.work is None, g.faults.lines
        entity, room = _watch(s), s.world.room_bits
        for what in ("/give stone 20", "/give timber_base 40"):
            g.say(what, 1.0)
        g.play(K, seconds=0.3), g.play(seconds=0.5)
        assert h.seen[W.WINDOW]["var_values"][W.WINDOW_SLOTS].items == (EntityRef(button.slot),)
        assert _told(s) == (W.SLOT_BITS, {}), "nothing is made: the slot is free, as the button asks"
        free, room = max(entity.sent_bits), s.world.room_bits
        print("the free slot:", free, "bits")
        _click(s, 2.0)
        g.play(seconds=0.2)
        bits, values = _told(s)
        assert bits == W.SLOT_BITS | W.MAKING_BIT and set(values) == {W.PROGRESS, W.RECIPE, W.REMAINING, W.OUTPUT}
        assert values[W.RECIPE] == AssetRef(AXE) and (values[W.REMAINING], values[W.OUTPUT]) == (2.0, 1.0)
        assert max(entity.sent_bits) - free <= W.BAR_ROOM, max(entity.sent_bits) - free
        print("with a job:", max(entity.sent_bits) - free, "bits more")
        assert s.world.room_bits == room - W.BAR_ROOM or s.world.room_bits < room, "its room is taken"
        first, now = values[W.PROGRESS], s.world.producer.frame_index
        assert first.target == 3.0 and abs(first.value(now) - 0.2) < 0.15, (first, now)
        assert abs(first.value(first.frames + round(3 / SECONDS_PER_FRAME)) - 3.0) < 0.05, "full when the piece is ready"
        shape = W._shape(W.SLOT_SCRIPT, producer.DS_SYNC_SIMULATED)
        assert script_state.fitting_values(dict(shape, var_values=values), W.SLOT_SCRIPT).keys() >= values.keys()
        g.play(K, seconds=0.3), g.play(seconds=0.4)          # the window is shut: sent again, and the bar does not begin anew
        assert _told(s)[1][W.PROGRESS] == first
        g.play(seconds=2.6)                                  # the second piece
        bits, values = _told(s)
        assert values[W.REMAINING] == 1.0 and values[W.PROGRESS].frames > first.frames + 150, values
        g.play(seconds=6)
        assert craft.job is None and _told(s) == (W.SLOT_BITS, {}) and button.work is None
        assert g.bag().get("axe_t1") == 2
        assert not s.world.producer.failures and not s.errors, s.world.producer.failures
        bad = [x for x in g.faults.lines if "CRAFT" in x or "failed" in x or "could not" in x or "NOT sent" in x]
        assert not bad, bad


def test_the_cross():
    with _started() as g:
        s = g.server
        craft, button = s.trade.crafting, s.trade.crafting.button
        _watch(s)
        for what in ("/give stone 20", "/give timber_base 40"):
            g.say(what, 1.0)
        before = g.bag()
        for part in (4, 5):
            _click(s, 2.0)
            g.play(seconds=0.5)
            assert craft.job is not None
            _cross(s, 9999, part)
            assert craft.job is not None, "another thing's cross"
            _cross(s, button.slot, part)
            assert craft.job is None
            g.play(seconds=1.5)
            assert _told(s) == (W.SLOT_BITS, {}) and g.bag() == before, "the materials are back"
            _cross(s, button.slot, part)                     # once more, a moment too late
        assert not s.errors


def test_more_of_the_same_and_waiting():
    with _started() as g:
        s = g.server
        craft, button = s.trade.crafting, s.trade.crafting.button
        _watch(s)
        for what in ("/give stone 20", "/give timber_base 40"):
            g.say(what, 1.0)
        _click(s, 1.0)
        g.play(seconds=0.3)
        _click(s, 2.0)
        g.play(seconds=0.3)
        assert craft.job.left == 3 and _told(s)[1][W.REMAINING] == 3.0
        craft.begun(craft.job, None)                         # a station without fuel: the bar stands still
        g.play(seconds=0.5)
        bits, values = _told(s)
        assert bits == W.SLOT_BITS and values[W.PROGRESS].rate == 0.0
        craft.stop()


def test_off():
    with Hooks() as h, _started("0") as g:
        s = g.server
        _watch(s)
        for what in ("/give stone 20", "/give timber_base 40"):
            g.say(what, 1.0)
        g.play(K, seconds=0.3), g.play(seconds=0.5)
        _click(s, 1.0)
        g.play(seconds=1)
        assert s.trade.crafting.job is not None and _told(s) == (W.SLOT_BITS, {})
        assert W.WINDOW_SLOTS not in (h.seen[W.WINDOW].get("var_values") or {})


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
