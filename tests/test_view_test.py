"""The test runs' /see and /fell find a thing by its button's kind, its name or a word of its name (ds/world/view_test.py).
  python tests/test_view_test.py"""
import os
import sys
from types import SimpleNamespace as N

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.world import view_test  # noqa: E402


def server(*things):
    """things: (key, kind of its button or None, is the button live, how far away)"""
    made = {n: N(key=key, place=(far, 0.0, 0.0), entity=N(prompt=kind and N(kind=kind, live=live)))
            for n, (key, kind, live, far) in enumerate(things, 1)}
    ds = N(moved=[], died=[], commands=N(yaw=0.0))
    ds.world = N(things=made, player=N(position=(0.0, 0.0, 0.0)), move_player=ds.moved.append)
    ds.combat = N(_die=lambda thing, side: ds.died.append(thing.key))
    return ds


def test_a_word_of_the_name():
    ds = server(("wolf_tier2", "carcass", False, 500.0), ("deer_stag_tier4", "carcass", False, 9000.0), ("deer_doe_tier3", "carcass", False, 4000.0))
    assert view_test.run(ds, "see", "deer", 0.0) == "before the deer, entity 3" and len(ds.moved) == 1


def test_the_whole_name_or_the_kind_comes_first():
    ds = server(("deer_doe_tier3", "carcass", False, 400.0), ("deer_base", "carcass", False, 9000.0), ("sack_seller", "vendor", True, 300.0),
                ("something", "sack", True, 8000.0))
    assert view_test.nearest(ds.world, "deer")[1] == 2 and view_test.nearest(ds.world, "sack")[1] == 4
    assert view_test.nearest(ds.world, "dee") is None and view_test.nearest(ds.world, "") is None


def test_none_is_said_plainly():
    ds = server(("deer_doe_tier3", None, False, 400.0))
    for word in ("see", "fell"):
        answer = view_test.run(ds, word, "deer", 0.0)
        assert answer.startswith("there is no ") and "failed" not in answer, answer
    assert not ds.moved and not ds.died


def test_fell_takes_a_living_one():
    ds = server(("deer_doe_tier3", "carcass", True, 400.0), ("deer_stag_tier1", "carcass", False, 900.0))
    assert view_test.run(ds, "fell", "deer", 0.0) == "entity 2 is dead" and ds.died == ["deer_stag_tier1"]
    assert view_test.run(ds, "fell", "carcass", 0.0) == "entity 2 is dead"


def test_a_turn_ends_when_the_player_is_put_elsewhere():
    """commands.cmd_tp calls it: /door look and then /teleport brought the view back to the door's direction (run 135852)."""
    ds, told, before = server(), [], view_test.game
    view_test.game = lambda ds, words: told.append(words)
    try:
        view_test.let_go(ds)
        assert told == []                                # nothing turns: nothing is told
        view_test.turn(ds, -20.0, 60.0)
        view_test.follow(ds, 0.0, 0.0)
        assert [w.split()[1] for w in told] == ["MouseY", "MouseX"] and all("+key" in w for w in told)
        view_test.let_go(ds)
        assert told[2:] == ["Input.-key MouseY", "Input.-key MouseX"] and ds._steer is None
        view_test.follow(ds, 0.0, 0.0)
        assert len(told) == 4
    finally:
        view_test.game = before


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
