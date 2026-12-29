"""Names for input bits (ds/world/input_actions.py): works with and without the name table."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.world import input_actions as ia
from ds.world.input_decode import describe


def _cmd(buttons, tx=0, ty=0):
    return {"Frame": {"Value": 7}, "Flags": 0,
            "Input": {"Buttons": buttons, "ThrottleX": tx, "ThrottleY": ty, "ThrottleZ": 0, "RotationPitch": 0,
                      "RotationYaw": 0, "RotationRoll": 0, "CursorWSRotationPitch": 0, "CursorWSRotationYaw": 0}}


def test_without_table_bits_are_numbers():
    saved = dict(ia.ACTIONS)
    ia.ACTIONS.clear()
    try:
        assert ia.action_name(11) == "bit 11"
        line = describe(_cmd([2048, 0, 256], tx=127))
        assert "buttons 11,72," in line and "(forward)" in line, line
    finally:
        ia.ACTIONS.update(saved)


def test_with_table_names_are_shown():
    saved_a, saved_k = dict(ia.ACTIONS), dict(ia.KEYS)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "t.json")
        json.dump({"actions": {"11": "IA_Example", "72": "Other"}, "keys": {"IA_Example": "W"}}, open(path, "w"))
        try:
            assert ia.load(path) == 2
            assert ia.held_names([11, 72, 5]) == ["Example", "Other", "bit 5"]
            assert "buttons 11,72 (Example, Other)" in describe(_cmd([2048, 0, 256]))
            assert ia.load(os.path.join(d, "missing.json")) == 0
        finally:
            ia.ACTIONS.clear(); ia.ACTIONS.update(saved_a); ia.KEYS.clear(); ia.KEYS.update(saved_k)


def test_throttle_words():
    assert ia.throttle_words(127, 0) == "forward"
    assert ia.throttle_words(-127, 0) == "back"
    assert ia.throttle_words(89, -89) == "forward and left"
    assert ia.throttle_words(0, 0) == ""


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
