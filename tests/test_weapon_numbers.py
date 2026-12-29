"""Weapon numbers put right after the comparison with the game's scripts (ALTA_GAME_NUMBERS=air_aim, aim_time, first_reload).
Each is tested off (as before) and on. Standalone: `python tests/test_weapon_numbers.py`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import combat, game_numbers, gun_arms, weapon_mods, weapons  # noqa: E402
from ds.world.body_anim import FIRE  # noqa: E402
from ds.world.weapons import AIM, RELOAD  # noqa: E402
from tests import test_combat as TC  # noqa: E402
from tests.test_weapons import _armed, _Settings, _wait  # noqa: E402

NUMBERS = game_numbers.SWITCH


def _wides(key, aiming, in_air):
    """How much wider than its recipe the shot of this weapon goes out."""
    with TC.at_ease():
        _world, fight, _anim, _now = TC.game(weapon=key)
        seen, real = [], fight.directions
        fight.directions = lambda shot, wide: seen.append(wide) or real(shot, wide)
        fight._fire(key, aiming, in_air)
    return seen


def test_aimed_in_a_jump():
    ways = {(True, True): 1.5, (False, True): 2.0, (False, False): 1.0}
    for key, still in (("pistol_single_action", 0.0), ("shotgun_pump", 0.5)):
        for (aiming, in_air), now in {**ways, (True, False): still}.items():
            old = 2.0 if in_air else now
            with _Settings(**{NUMBERS: ""}):
                assert _wides(key, aiming, in_air) == [old], (key, aiming, in_air)
            with _Settings(**{NUMBERS: "air_aim"}):
                assert _wides(key, aiming, in_air) == [now], (key, aiming, in_air)


def test_a_choke_that_never_widens_stays_the_same_in_a_jump():
    """What the mod takes out again is what combat.py put in: the rings are half as wide in every case."""
    row = {"stats": {weapon_mods.FIXED_SPREAD: 1}, "script": {}}
    base, real = combat.SHOTS["shotgun_pump"], weapon_mods.mods
    weapon_mods.mods = lambda: {"x": row}
    try:
        for word, wide in (("", 2.0), ("air_aim", 1.5)):
            with _Settings(**{NUMBERS: word}):
                shot, _ = weapon_mods.changed_shot(base, ["x"], True, True)
                assert all(abs(a[1] * wide - b[1] * 0.5) < 1e-9 for a, b in zip(shot.rings, base.rings)), word
    finally:
        weapon_mods.mods = real


def _aim_and_click(key, after, word, let_go=False):
    """The aim button goes down (or up again after a second), and `after` seconds later the trigger. -> was it aimed, [] = no shot"""
    with _Settings(**{NUMBERS: word}):
        c, a = _armed({weapons.WEAPONS[key].slots[0]: key})
        shots = []
        a.on_shot = lambda _key, aiming, _air: shots.append(aiming)
        a.feed_input((AIM,), 0, 0)
        held = (AIM,)
        if let_go:
            _wait(c, a, 1.0)
            a.feed_input((), 0, 0)
            held = ()
        if after:
            _wait(c, a, after)
        rounds = a.rounds[a.slot]
        a.feed_input((*held, FIRE), 0, 0)
        assert a.rounds[a.slot] == rounds - len(shots)
        _wait(c, a, 1.0)                                       # the button stays down: a lost click shoots nothing later either
        a.feed_input((*held, FIRE), 0, 0)
        assert len(shots) <= 1
        return shots


def test_the_way_to_the_eye():
    for key, whole in (("pistol_single_action", 0.2), ("rifle_lever_action", 0.2), ("shotgun_pump", 0.2), ("rifle_bolt_action", 0.5)):
        for after in (0.0, 0.05, 0.1, whole - 0.05, whole, whole + 0.3):
            assert _aim_and_click(key, after, "") == [True], "before: aimed at once"
            assert _aim_and_click(key, after, "", let_go=True) == [False]
            on_the_way = 0 < after < whole - 0.04
            assert _aim_and_click(key, after, "aim_time") == ([] if on_the_way else [after > 0]), (key, after)
            assert _aim_and_click(key, after, "aim_time", let_go=True) == ([] if on_the_way else [after == 0]), (key, after)


def test_a_second_click_and_a_shot_from_the_hip():
    with _Settings(**{NUMBERS: "aim_time"}):
        c, a = _armed()
        shots = []
        a.on_shot = lambda _key, aiming, _air: shots.append(aiming)
        a.feed_input((FIRE,), 0, 0)
        assert shots == [False], "from the hip as ever"
        _wait(c, a, 1.0)
        a.feed_input((AIM,), 0, 0)
        _wait(c, a, 0.1)
        a.feed_input((AIM, FIRE), 0, 0)
        a.feed_input((AIM,), 0, 0)
        _wait(c, a, 0.15)
        a.feed_input((AIM, FIRE), 0, 0)
        assert shots == [False, True], "the first click was lost, the second is aimed"


def test_a_bow_is_not_held_up():
    for word in ("", "aim_time"):
        assert _aim_and_click("wooden_bow", 0.1, word) == [True], "READ: charge weapons have no such block"


def test_another_gun_starts_from_below():
    with _Settings(**{NUMBERS: "aim_time"}):
        c, a = _armed({3: "pistol_single_action", 1: "rifle_bolt_action"})
        a.select(1)
        _wait(c, a, 2.0)
        a.feed_input((AIM,), 0, 0)
        _wait(c, a, 1.0)
        assert a.gun_up() == 1.0
        a.select(3)
        _wait(c, a, 2.0)
        assert a.gun_up() == 0.0
        a.feed_input((AIM,), 0, 0)
        _wait(c, a, 0.1)
        assert 0.4 < a.gun_up() < 0.6


def test_the_arms_take_the_same_time():
    for word, seconds in (("", 0.2), ("aim_time", 0.5)):
        with _Settings(**{NUMBERS: word, "ALTA_GUN_ARMS": "aim"}):
            _c, a = _armed({1: "rifle_bolt_action"})
            a.feed_input((AIM,), 0, 0)
            chaser = gun_arms.of(a).aim(100)
            at = 100 + round(0.2 / gun_arms.SECONDS_PER_FRAME) + 1
            assert (chaser.value(at) >= 1.0) == (seconds == 0.2), (word, chaser.value(at))


def _reload_seconds(c, a):
    """R until the first shell is in."""
    before, began = a.rounds[a.slot], c.t
    a.feed_input((RELOAD,), 0, 0)
    a.feed_input((), 0, 0)
    while a.rounds[a.slot] == before:
        _wait(c, a, 0.01)
        assert c.t < began + 10
    return c.t - began


def test_the_double_barrels_first_reload():
    for word, first in (("", 1.633), ("first_reload", 0.633)):
        with _Settings(**{NUMBERS: word}):
            c, a = _armed({1: "shotgun_double_barrel"})
            a.rounds[1] = 0                                       # as it is bought: empty, and never fired
            half = 0.933 * 0.357
            assert abs(_reload_seconds(c, a) - first - half) < 0.03, word
            _wait(c, a, 5.0)
            assert a.rounds[1] == 2 and not a.reload
            a.feed_input((FIRE,), 0, 0)
            _wait(c, a, 1.0)
            assert abs(_reload_seconds(c, a) - 1.633 - half) < 0.03, "a fired shell is taken out first"
            _wait(c, a, 5.0)
            a.rounds[1] = 1                                       # one was unloaded, none was fired since
            assert abs(_reload_seconds(c, a) - first - half) < 0.03, word


def test_no_other_gun_has_a_first_reload():
    for key, w in weapons.WEAPONS.items():
        if w.rounds and key != "shotgun_double_barrel":
            with _Settings(ALTA_WEAPON_MORE="1", **{NUMBERS: "first_reload"}):
                _c, a = _armed({w.slots[0]: key})
                assert a.held is w, key


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
