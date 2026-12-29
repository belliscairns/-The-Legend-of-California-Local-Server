"""Round 2 of swarm 13 as a player uses it, and as one would not (checker 3). Each test failed before its repair.
Run: PYTHONPATH=. python tests/test_check3_play.py [part of a name]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import build_far as F, home_more as H, piano, sound, tool_wheel, weapons  # noqa: E402
from ds.world.trade import Refused, data as trade_data  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_build_tools import Yard  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402


def test_a_sign_costs_what_the_game_asks():
    assert H.SIGN_COST == trade_data()["recipes"]["sign_01"]["costs"] == [["timber_base", 20.0]]


def test_meals_count_without_clothing():
    from ds.world import meals
    with Started(ALTA_SURVIVAL="1", ALTA_MEALS="1", ALTA_EQUIPMENT="0", ALTA_DURABILITY="0", ALTA_SPAWNS="") as g:
        body = g.server.survival
        assert body is not None and g.server.gameplay.equipment is None
        body.meal, body.meal_stats = "food_chili", {"Weapon_ReloadSpeedMulti": 0.1}
        assert abs(meals.stat(g.server.world, "reload", "Weapon_ReloadSpeedMulti") - 0.1) < 1e-9
        before = g.server.world.health.current
        g.server.world.hurt(10.0, "a test", "test")      # and a hit is what it was
        assert abs(before - g.server.world.health.current - 10.0) < 1e-6, g.server.world.health.current


def test_a_song_goes_on_when_its_piano_slept():
    with Yard(ALTA_PIANO="once", ALTA_SOUNDS="1", ALTA_BUILD_TOOLS="1", ALTA_BUILD_FAR="1", ALTA_FAR_THINGS="1", ALTA_PROMPTS="1") as g:
        number = g.at("furniture_piano", 300, 0)
        g.play(seconds=0.3)
        assert g.placing.use(number) == "The piano plays."
        for _ in range(4):
            g.go(20_000, 0), g.play(seconds=1.0)
        assert number in F._now.asleep
        for _ in range(4):
            g.go(0, 0), g.play(seconds=1.0)
        (new,) = [n for n, key in g.placing.up.items() if key == "furniture_piano"]
        assert new != number and not F._now.asleep and list(piano.now().playing) == [new]
        try:
            said = g.placing.use(new)
        except Refused as ex:
            said = str(ex)
        assert said == "it plays to its end", said       # it was "The piano plays.": the song a second time over the first


def test_more_than_fifty_sounds_in_a_long_session():
    names = [n for n, path in sound.table()["names"].items() if "_Lp" not in n and n not in sound.ENDLESS and n not in sound.MORE
             and weapons.asset_number(path) is None][:90]
    kept = dict(sound._numbers)
    sound._numbers.clear()
    try:
        rows = [sound.number_of(n) for n in names]
        assert all(rows) and len({r[0] for r in rows}) == 90, rows.count(None)
        assert [r[0] for r in rows[:50]] == list(range(13250, 13300))      # the first ones as ever
        assert [sound.number_of(n) for n in names] == rows, "a number keeps its meaning"
    finally:
        sound._numbers.clear(), sound._numbers.update(kept)


def test_a_fall_with_x_down_draws_no_tool():
    with Started(ALTA_TOOL_KEY="1", ALTA_WILDLIFE="0", ALTA_WEAPON="pistol_single_action,axe,pickaxe") as g:
        hands, health = g.server.body_anim, g.server.world.health
        hands.select(0)
        g.play(seconds=2.0)
        g.play(tool_wheel.X, seconds=0.1)
        swaps = hands.swaps
        g.server.world.hurt(5000.0, "a test", "test")
        g.play(tool_wheel.X, seconds=0.5)
        assert health.down and hands.wanted == 0 and hands.swaps == swaps, hands.swaps - swaps      # 2: a tool drawn and put away


if __name__ == "__main__":
    run(globals())
