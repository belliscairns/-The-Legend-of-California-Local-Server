"""A dead wild animal that is left behind lies on, and the one with the least to skin goes first (ds/world/carcass_stays.py,
ALTA_CARCASS_MORE; interest.py). Run: PYTHONPATH=. python tests/test_carcass_more.py [part of a name]"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_carcass import Env, HUNT, KNIFE, bear, beside, up, view_call                            # noqa: E402
from tests.test_carcass_kept import World                                                # noqa: E402
from tests.test_trade_play import F, Started                                             # noqa: E402
from ds.world import animals, carcass_stays as T, spawns                                 # noqa: E402
from ds.world.life import Life, Resident                                                 # noqa: E402
from ds.world.wildlife import Roamer                                                     # noqa: E402

ON = {**HUNT, "ALTA_CARCASS_STAYS": "1"}


class Flat:
    def __init__(self, z):
        self.z = z

    def __call__(self, x, y):
        return self.z

    def distance(self, x, y):
        return 0.0


def wild(g, key="wolf_tier2", off=700.0):
    """One animal of the wild near the player: shown and hidden by interest.py."""
    world = g.server.world
    spawn, = spawns.parse_spawns(key + "+")
    creature = animals.creature_of(spawns.RECIPES[spawn.recipe])
    x, y, z = world.player.position
    world.life = life = Life(world)
    one = Resident(spawn, Roamer((x + off, y, z), 0.0, animals.gait_of(creature), 5, 1, Flat(z), creature, 1.0), creature.get("health"), True)
    life.grid.put(one, x + off, y)
    g.play(seconds=4.0)
    assert one in life.interest.numbers
    return life, one


def here(g):
    g.game.call(*view_call(*up(g.server.world.player.position)))        # the game says where its player is
    g.play(seconds=0.5)


def go(g, x, y, z, seconds=2.0):
    here(g)
    assert g.server.world.move_player((x, y, z))
    g.play(seconds=seconds)


def test_left_behind_and_there_again():
    for words, there in (("hidden", True), ("", False)):
        with Started(**{**ON, "ALTA_CARCASS_MORE": words}) as g:
            s = g.server
            life, one = wild(g)
            old = life.interest.numbers[one]
            assert s.combat.strike(old, 5000.0, False, (0.0, 1.0, 0.0))
            g.play(seconds=40.0)
            x, y, z = s.world.player.position
            place, yaw = one.where(s.world.clock)
            go(g, x + 22_000.0, y, z)
            assert old not in s.world.things and (one in life.grid) == there and (one in s.world.carcass_keeper.hidden) == there, words
            g.play(seconds=200.0)
            go(g, x, y, z, 3.0)
            number = life.interest.numbers.get(one)
            assert (number is not None) == there
            if not there:
                continue
            thing = s.world.things[number]
            assert number != old and number in s.combat.dead and thing.health == 0.0 and one.mover.dead
            assert math.dist(thing.place[:2], place[:2]) < 5.0 and number in s.world.carcass_keeper.bodies and not s.world.carcass_keeper.hidden
            assert not s.combat.strike(number, 50.0), "it cannot be killed twice"
            # it can be skinned
            g.say(f"/give {KNIFE}", 1.0)
            here(g)
            beside(g, number)
            assert s.gather.body() == number
            s.gather.skin(number)
            g.play(seconds=3.0)
            assert number not in s.world.things and one not in life.grid and number not in s.world.carcass_keeper.bodies
            assert not [line for line in g.faults.lines if "CARCASS" in line], g.faults.lines
    print("a dead wolf left 220 m behind is there again after 3 minutes and is skinned; without the word it is gone: OK")


def test_after_five_minutes_it_is_gone_and_the_second_time_after_one():
    with Started(**{**ON, "ALTA_CARCASS_MORE": "1"}) as g:
        s = g.server
        life, one = wild(g)
        assert s.combat.strike(life.interest.numbers[one], 5000.0, False, (0.0, 1.0, 0.0))
        g.play(seconds=40.0)
        x, y, z = s.world.player.position
        go(g, x + 22_000.0, y, z, 290.0)
        assert one in life.grid
        go(g, x, y, z, 5.0)
        assert one in life.interest.numbers
        go(g, x + 22_000.0, y, z, 50.0)
        assert one in life.grid
        g.play(seconds=16.0)
        assert one not in life.grid and not s.world.carcass_keeper.hidden, "READ: a fifth of the time at the second leaving"
    print("5 minutes, then 1: OK")


def test_a_living_one_is_as_before():
    with Started(**{**ON, "ALTA_CARCASS_MORE": "1"}) as g:
        s = g.server
        life, one = wild(g)
        x, y, z = s.world.player.position
        s.combat.strike(life.interest.numbers[one], 5.0)
        g.play(seconds=1.0)
        left = s.world.things[life.interest.numbers[one]].health
        go(g, x + 22_000.0, y, z)
        assert one in life.grid and one.health == left and not getattr(s.world, "carcass_keeper", None)
        go(g, x, y, z, 3.0)
        assert s.world.things[life.interest.numbers[one]].health == left and life.interest.numbers[one] not in s.combat.dead


def test_the_least_to_skin_goes_first():
    real = T.worth
    T.worth = lambda thing: {1: 40.0, 2: 9.0, 3: 5.0, 4: 40.0, 5: 5.0}[thing.number]
    try:
        for words, left in (("least", {1, 2, 4}), ("hidden", {3, 4, 5}), ("", {3, 4, 5})):
            with Env(ALTA_CARCASS_STAYS="1", ALTA_CARCASS_MORE=words):
                w = World()
                for n in range(1, 6):
                    w.dies(n)
                    w.go(5.0)
                w.go(200.0)
                assert set(w.things) == left, (words, set(w.things))
    finally:
        T.worth = real
    with Started(**{**ON, "ALTA_CARCASS_MORE": "1"}) as g:
        things = g.server.world.things
        gives = {key: T.worth(things[bear(g, off, key)]) for key, off in (("bear_tier2", 700.0), ("wolf_tier2", 900.0), ("doe", 1100.0))}
        assert gives["bear_tier2"] > gives["wolf_tier2"] > 0 and gives["bear_tier2"] > gives["doe"] > 0, gives
    print("the bear stays, wolf and doe go first:", gives, "OK")


if __name__ == "__main__":
    for name, test in [(k, v) for k, v in globals().items() if k.startswith("test_") and any(a in k for a in sys.argv[1:] or [""])]:
        test()
    print("ALL OK")
