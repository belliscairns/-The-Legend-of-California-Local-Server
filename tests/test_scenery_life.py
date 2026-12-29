"""ds/world/scenery_life.py: the camp's fire place gives Cozy Fire. Stand-ins for the signs; nothing is sent, no port."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from ds.world import camp_scenery, scenery_life  # noqa: E402


class Signs:
    def __init__(self, on=True):
        self.on, self.has, self.calls = on, set(), []

    def give(self, name, seconds=None):
        self.calls.append(("give", name, seconds))
        if self.on:
            self.has.add(name)
        return self.on

    def take(self, name):
        self.calls.append(("take", name))
        self.has.discard(name)
        return True


def made(place, on=True):
    signs, at = Signs(on), [place]
    return scenery_life.SceneryLife(lambda: at[0], signs.give, signs.take), signs, at


def test_switch():
    old = os.environ.pop("ALTA_SCENERY_LIFE", None)
    try:
        assert scenery_life.from_env(lambda: None, lambda *a: True, lambda *a: True) is None
        os.environ["ALTA_SCENERY_LIFE"] = "1"
        assert scenery_life.from_env(lambda: None, lambda *a: True, lambda *a: True) is not None
    finally:
        os.environ.pop("ALTA_SCENERY_LIFE", None)
        if old is not None:
            os.environ["ALTA_SCENERY_LIFE"] = old


def test_fire_places_turn_with_the_camp():
    assert scenery_life.fires_of("camp site", (1000.0, 2000.0, 0.0), 0.0) == [(1000.0, 2000.0)]
    (x, y), = scenery_life.fires_of("trappers", (0.0, 0.0, 0.0), 90.0)       # READ CAMPS: its fire is at 350, 90
    assert abs(x + 90.0) < 1e-6 and abs(y - 350.0) < 1e-6
    assert scenery_life.fires_of("moonshiners", (0.0, 0.0, 0.0), 0.0) == []  # tent only
    assert scenery_life.fires_of("no such camp", (0.0, 0.0, 0.0), 0.0) == []
    assert camp_scenery.FIRE == 2817


def test_warm_near_and_cold_away():
    life, signs, at = made((5000.0, 0.0, 0.0))
    assert life.camp(7, "camp site", (0.0, 0.0, 0.0), 30.0) == 1
    life.step(1.0)
    assert not signs.has and not signs.calls
    at[0] = (300.0, 0.0, 50.0)                    # within 4 m; the height does not count
    life.step(1.0)
    assert signs.has == {"fire"} and signs.calls == [("give", "fire", None)]
    life.step(1.0)
    life.step(1.0)
    assert len(signs.calls) == 1                  # given once, not every second
    at[0] = (401.0, 0.0, 0.0)
    life.step(1.0)
    assert not signs.has and signs.calls[-1] == ("take", "fire")
    assert "by a fire: no" in life.status()


def test_looks_once_a_second():
    life, signs, at = made((0.0, 0.0, 0.0))
    life.fire("x", 0.0, 0.0)
    life.step(0.1)                                # the first look is at once
    assert signs.has == {"fire"}
    at[0] = (9000.0, 0.0, 0.0)
    life.step(0.5)
    assert signs.has == {"fire"}                  # not yet a second
    life.step(0.6)
    assert not signs.has


def test_never_takes_a_sign_it_did_not_give():
    life, signs, at = made((9000.0, 0.0, 0.0))
    signs.has.add("fire")                         # the player's own campfire gave it (buffs.by_fire)
    life.fire("x", 0.0, 0.0)
    life.step(1.0)
    life.left()
    assert signs.has == {"fire"} and not signs.calls


def test_signs_off_tries_again():
    life, signs, at = made((0.0, 0.0, 0.0), on=False)
    life.fire("x", 0.0, 0.0)
    life.step(1.0)
    assert not life.warm
    signs.on = True
    life.step(1.0)
    assert life.warm and signs.has == {"fire"}


def test_camp_gone_no_player_and_leaving():
    life, signs, at = made((0.0, 0.0, 0.0))
    life.camp("a", "loggers", (0.0, 0.0, 0.0), 0.0)
    life.step(1.0)
    assert life.warm
    life.gone("a")
    life.step(1.0)
    assert not life.warm and not signs.has
    life.fire("b", 10.0, 10.0)
    life.step(1.0)
    assert life.warm
    life.left()
    assert not life.warm and not signs.has
    at[0] = None                                  # nobody in the world
    life.step(1.0)
    assert not life.warm


def test_a_failing_sign_does_not_stop_the_world():
    def bad(*a):
        raise RuntimeError("no")
    life = scenery_life.SceneryLife(lambda: (0.0, 0.0, 0.0), bad, bad)
    life.fire("x", 0.0, 0.0)
    life.step(1.0)
    assert not life.warm


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
    print("all ok")
