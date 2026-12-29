"""X: the last tool, and the wheel of tools (ALTA_TOOL_KEY, ALTA_TOOL_WHEEL). Standalone: python tests/test_tool_wheel.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import producer, tool_wheel as T, window_registry  # noqa: E402
from ds.world.weapons import FIRE, NEXT_SLOT, SLOT_KEYS  # noqa: E402
from tests import support  # noqa: E402
from tests.layout import Watch, follows  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

THINGS = {"ALTA_WILDLIFE": "0", "ALTA_WEAPON": "pistol_single_action,axe,pickaxe"}
GUN = next(k for k, n in SLOT_KEYS.items() if n == 3)
AXE, PICK = 4, 5


def test_off_nothing_changes():
    with Started(**THINGS) as g, Watch(T) as seen:
        hands = g.server.body_anim
        g.play(next(k for k, n in SLOT_KEYS.items() if n == PICK), seconds=2.0)
        g.play(GUN, seconds=2.0)
        g.play(T.X, seconds=0.1)
        assert hands.wanted == 3
        g.play(T.X, NEXT_SLOT, seconds=1.0)
        g.play(seconds=1.0)
        assert hands.wanted == AXE, "the mouse wheel is the weapons' as before"
        assert T.SLOT not in producer.ANNOUNCED and g.server.tool_shown is None
        rows, same = list(seen.rows), object()
        assert any(net == T.MANAGER for _i, net, _s in rows[-1])
        assert T.with_parts(g.server, same, 3) is same and T.keys(hands, {T.X}, {T.X}, same, False)[1] is same
        assert all(s["branch_value"] & T.OPEN_BITS == 0 for r in rows for _i, net, s in r if net == T.MANAGER)


def test_the_key():
    with Started(ALTA_TOOL_KEY="1", **THINGS) as g:
        hands = g.server.body_anim
        assert sorted(hands.slots) == [3, AXE, PICK], hands.slots
        g.play(GUN, seconds=2.0)
        hands.last_tool = 0
        g.play(T.X, seconds=0.1)
        assert hands.wanted == 3, "it is X let go that draws"
        g.play(seconds=2.0)
        assert hands.slot == AXE, "the first tool"
        g.play(next(k for k, n in SLOT_KEYS.items() if n == PICK), seconds=2.0)
        g.play(GUN, seconds=2.0)
        g.play(T.X, seconds=0.1)
        g.play(seconds=2.0)
        assert hands.slot == PICK, "the last tool"
        g.play(GUN, seconds=2.0)
        shots = hands.shots
        g.play(T.X, seconds=0.6)
        assert hands.tool_pick.tools == [AXE, PICK] and not hands.tool_pick.slot
        g.play(seconds=1.0)
        assert hands.slot == 3, "held and nothing chosen: nothing"
        g.play(T.X, seconds=0.6)
        g.play(T.X, FIRE, seconds=0.2)
        assert hands.tool_pick.slot == AXE and hands.shots == shots, "the button chooses and does not shoot"
        g.play(T.X, seconds=0.2)
        g.play(T.X, NEXT_SLOT, seconds=0.2)
        assert hands.tool_pick.slot == PICK and hands.wanted == 3
        g.play(seconds=2.0)
        assert hands.slot == PICK and not g.faults.lines, g.faults.lines
        assert T.SLOT not in producer.ANNOUNCED, "the key alone sends no new form"


def test_the_wheel():
    kept = dict(producer.ANNOUNCED)
    try:
        for word, more in (("1", 0), ("full", T.WIDGET_BITS)):
            with Started(ALTA_TOOL_WHEEL=word, **THINGS) as g, Watch(T) as seen:
                hands, server = g.server.body_anim, g.server
                g.play(next(k for k, n in SLOT_KEYS.items() if n == AXE), seconds=2.0)
                g.play(GUN, seconds=2.0)
                plain = seen.last(T.MANAGER)
                assert producer.ANNOUNCED[T.SLOT] == producer.ds_asset_id(T.PATH)
                g.play(T.X, seconds=0.6)
                up = seen.last(T.MANAGER)
                assert server.tool_shown.up == [AXE, PICK]
                assert up["branch_value"] == plain["branch_value"] | T.OPEN_BITS | more
                follows(T.MANAGER, up)
                assert set(plain["var_values"]) <= set(up["var_values"]) and T.HIGHLIGHTED not in up["var_values"]
                copies = [r for r in seen.rows[-1] if r[1] == T.SLOT]
                at = next(r[0] for r in seen.rows[-1] if r[1] == T.MANAGER)
                assert [(r[0], r[2]["parent"]) for r in copies] == [(T.SLOT_AT, at), (T.SLOT_AT + 1, at)]
                for (_, _, state), slot in zip(copies, (AXE, PICK)):
                    follows(T.SLOT, state, asset=producer.ds_asset_id(T.PATH))
                    assert state["branch_value"] == (3 if more else 1)
                    assert state["var_values"][T.SLOT_TOOL].entity_id == hands.entity[slot]
                panels, body = server.panels, server.body_entity_id or 3
                assert panels.feed_click(body, T.SLOT_AT + 1, T.SLOT_STATE, T.SELECTED), "through the window registry"
                g.play(T.X, seconds=0.2)
                assert seen.last(T.MANAGER)["var_values"][T.HIGHLIGHTED].entity_id == hands.entity[PICK]
                g.play(seconds=2.0)
                assert hands.slot == PICK and seen.last(T.MANAGER)["branch_value"] & T.OPEN_BITS == 0 and seen.last(T.SLOT) is None
                g.play(T.X, seconds=0.6)
                assert panels.feed_click(body, T.SLOT_AT, T.SLOT_STATE, T.NOW)
                g.play(T.X, seconds=2.0)
                assert hands.slot == AXE and server.tool_shown.up is None, "a click draws it at once"
                assert not panels.feed_click(body, T.SLOT_AT, T.SLOT_STATE, T.SELECTED), "no wheel, not ours"
                assert not g.faults.lines and not server.world_errors, g.faults.lines
    finally:
        producer.ANNOUNCED.clear(), producer.ANNOUNCED.update(kept)


if __name__ == "__main__":
    support.run(globals())
