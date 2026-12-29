"""The list of corrected numbers (ds/world/game_numbers.py). Run: python tests/test_game_numbers.py"""
import os
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ds.world import game_numbers as g

ROWS = {"one": ("1", "2", "here"), "two": ("3", "4", "there")}


def asked(value):
    with patch.dict(os.environ, {g.SWITCH: value}), patch.object(g, "WORDS", ROWS):
        return g.chosen(), g.unknown()


def test_words():
    assert asked("") == (set(), [])
    assert asked("0") == (set(), [])
    assert asked("one") == ({"one"}, [])
    assert asked("one, TWO") == ({"one", "two"}, [])
    assert asked("all") == ({"one", "two"}, [])
    assert asked("all,-two") == ({"one"}, [])
    assert asked("on,wrong") == ({"one", "two"}, ["wrong"])


def test_a_word_that_is_not_there_raises():
    try:
        g.on("no such word")
    except KeyError:
        return
    raise AssertionError("a wrong word passed")


def test_every_row_is_whole():
    for word, row in g.WORDS.items():
        assert word == word.lower() and "," not in word and not word.startswith("-"), word
        assert len(row) == 3 and all(row), word


def test_what_a_dead_sniper_leaves():
    """sniper_body: his own table with the word, the carbine man's without it; nobody else's changes; both can be rolled."""
    import random
    from types import SimpleNamespace

    from ds.world import combat, loot, people, spawns
    with patch.dict(os.environ, {"ALTA_PEOPLE": "1"}):
        table = lambda name: combat.Combat._table_for(SimpleNamespace(world=None), SimpleNamespace(number=0, key=people.find(name, spawns.RECIPES)))      # noqa: E731
        for word, wanted in (("", "LootTable_CarbineEnemy"), ("sniper_body", "LootTable_SniperEnemy")):
            with patch.dict(os.environ, {g.SWITCH: word}):
                assert table("bandit_sniper_t4") == (wanted, 4) and table("bandit_sniper_t5") == (wanted, 5)
                assert table("bandit_carbine") == ("LootTable_CarbineEnemy", 1) and table("bandit_pistol_t4") == ("LootTable_PistolEnemy", 4)
        dice = random.Random(1)
        assert any(key.startswith("component") for _ in range(200) for key in loot.roll("LootTable_SniperEnemy", dice, 4))


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
