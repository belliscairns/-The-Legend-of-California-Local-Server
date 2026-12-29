"""The small idle movements (ALTA_FIDGET), "Looting" (ALTA_LOOTING_BODY) and the dark slot of a drag (ALTA_DRAG_DARK).
Standalone: python tests/test_body_words.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import body_anim, body_words as B, drag_dark as D, inventory, tool_wheel  # noqa: E402
from ds.world.producer import Text  # noqa: E402
from ds.world.body_anim import CROUCH  # noqa: E402
from tests import support  # noqa: E402
from tests.layout import Watch, follows  # noqa: E402
from tests.test_loot_window import Chests as Boxes, tap  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

NUMBER, FLAG = body_anim.MORE_VAR[B.FIDGET], body_anim.MORE_VAR[B.IS_LOOTING]
QUIET = {"ALTA_WILDLIFE": "0", "ALTA_SPAWNS": "", "ALTA_WEAPON": "0"}


def told(seen, member):
    """What the game was told of one member of script 9, each change once."""
    out = []
    for state in seen.every(9):
        value = (state or {}).get("var_values", {}).get(member)
        value = value.netid if isinstance(value, Text) and hasattr(value, "netid") else value
        if not out or out[-1] != value:
            out.append(value)
    return out


def test_small_movements():
    with Started(**QUIET) as g, Watch(tool_wheel) as seen:
        g.play(CROUCH, seconds=1.0)
        g.play(seconds=30.0)
        assert g.server.body_anim.more_words is None
        assert all(NUMBER not in s["var_values"] and FLAG not in s["var_values"] for s in seen.every(9) if s), "off: as before"
    with Started(ALTA_FIDGET="1", **QUIET) as g, Watch(tool_wheel) as seen:
        g.play(CROUCH, seconds=1.0)
        g.play(seconds=24.0)
        assert set(told(seen, NUMBER)) == {0.0}, told(seen, NUMBER)
        g.play(seconds=85.0)
        assert told(seen, NUMBER) == [0.0, 1.0, 0.0, 2.0, 0.0, 3.0, 0.0, 1.0, 0.0], told(seen, NUMBER)
        state = seen.last(9)
        follows(9, state)
        assert FLAG not in state["var_values"] and not g.faults.lines
    with Started(ALTA_FIDGET="5", **QUIET) as g, Watch(tool_wheel) as seen:
        for _ in range(4):
            g.play(CROUCH, seconds=0.5)
            g.play(seconds=4.0)
        assert g.server.body_anim.more_words.count == 0, "whoever moves gets none"
        g.play(seconds=2.0)
        assert g.server.body_anim.more_words.count == 1
    os.environ[B.FIDGET_SWITCH] = "0"
    try:
        assert B.after() == 0.0
    finally:
        del os.environ[B.FIDGET_SWITCH]


def test_looting():
    word = body_anim.dictionary_number
    for on in (False, True):
        with Boxes(**({"ALTA_LOOTING_BODY": "1"} if on else {})) as b, Watch(tool_wheel) as seen:
            b.chest()
            tap(b.g)
            b.g.play(seconds=1.0)
            assert b.open(), "the window of the box"
            state = seen.last(9)
            values = state["var_values"]
            names = [values[body_anim.VAR[n]] for n in ("Character_State", "MovementState")]
            if not on:
                assert FLAG not in values and all(t.write_delta is not None for t in names)
                assert vars(names[0]) != vars(Text(word(B.LOOTING)))
                continue
            assert values[FLAG] is True and [vars(t) for t in names] == [vars(Text(word(B.LOOTING)))] * 2
            follows(9, state)
            b.s.loot.window.close()
            b.g.play(seconds=0.5)
            values = seen.last(9)["var_values"]
            assert values[FLAG] is False and vars(values[14]) == vars(Text(word("Stand")))
            assert not b.g.faults.lines, b.g.faults.lines


def test_the_dark_slot():
    for how, member in (("0", None), ("1", D.DEBUG_SLOT), ("map", D.SLOTS)):
        with Started(ALTA_DRAG_DARK=how, ALTA_BAG="stone*3,potato*5", **QUIET) as g:
            s = g.server
            bag, items, version = s.world.bag, s.item_moves, []
            plain = bag._container_values()
            assert plain[D.DEBUG_SLOT] == -1.0 and D.SLOTS not in plain
            real, items.changed = items.changed, lambda: (version.append(1), real())
            entity, body = bag.backpack_id, items.body

            def pulse(link):
                items._try("Drag", lambda: items._answer("Drag", {"Player": body, "Slot": 1.0}, entity, link))
            pulse(1)
            now = bag._container_values()
            if member is None:
                assert now.keys() == plain.keys() and now[D.DEBUG_SLOT] == -1.0 and not version
                continue
            assert len(version) == 1
            if how == "1":
                assert now[D.DEBUG_SLOT] == 1.0 and now.keys() == plain.keys()
            else:
                assert now[D.DEBUG_SLOT] == -1.0 and now[D.SLOTS].slots == {1: body}
            container = next(i for i in bag._instances("backpack_small") if i["script"] == inventory.NETID_COMPONENT_ITEM_CONTAINER)
            follows(24, container["state"])
            g.play(seconds=4.0)
            pulse(2)
            g.play(seconds=4.0)
            assert member in bag._container_values() and bag.dark, "it goes on"
            g.play(seconds=2.0)
            assert not bag.dark and bag._container_values()[D.DEBUG_SLOT] == -1.0, "5 s without a word"
            pulse(2)
            assert not bag.dark
            pulse(1), pulse(3)
            assert not bag.dark and len(version) == 4 and D.SLOTS not in bag._container_values()
            pulse(1)
            assert not g.faults.lines, g.faults.lines


if __name__ == "__main__":
    support.run(globals())
