"""New things come into the game faster (ALTA_FILL_FAST, ds/world/spawns.py). Run: PYTHONPATH=. python tests/test_fill_fast.py"""
import dataclasses
import os

from ds.world import guards_near, kept, sim, spawns
from ds.world import producer as P

THING = spawns.Spawn("stone", spawns.in_front(), ds={"instances": []})


def new_world():
    return sim.Simulation(P.WorldStateProducer())


def frames(world, setting, at, count=6):
    """The frames at which `count` new things appear, less the game's frame `at`."""
    if setting is None:
        os.environ.pop("ALTA_FILL_FAST", None)
    else:
        os.environ["ALTA_FILL_FAST"] = setting
    try:
        world.producer.frame_index, world._last_scripted = at, 0
        made = [world.add_thing(dataclasses.replace(THING, location=(100.0 * n, 0.0, 0.0))) for n in range(count)]
        return [t.entity.appear_frame - at - 1 for t in made]
    finally:
        os.environ.pop("ALTA_FILL_FAST", None)


def test_the_step():
    late = spawns.AFTER_THE_JOIN + 100
    assert frames(new_world(), None, late) == [4, 8, 12, 16, 20, 24]
    assert frames(new_world(), "2", late) == [2, 4, 6, 8, 10, 12]
    assert frames(new_world(), "1", late) == [1, 2, 3, 4, 5, 6]
    for same in ("0", "", "9", "4", "-1", "fast"):
        assert frames(new_world(), same, late) == [4, 8, 12, 16, 20, 24], same


def test_a_join_is_as_before():
    for at in (0, 1, spawns.AFTER_THE_JOIN):
        assert frames(new_world(), "1", at) == [4, 8, 12, 16, 20, 24], at


def test_a_rejoin_into_a_kept_world_is_as_before_too():
    """kept.py dates things in the world's frames, far ahead of those of the game that has just come."""
    world = kept.World(P.WorldStateProducer())
    world.frames_ahead = 50_000
    assert frames(world, "1", 100) == [4, 8, 12, 16, 20, 24]
    assert frames(world, "1", 5_000) == [1, 2, 3, 4, 5, 6]


def test_as_many_in_one_look():
    os.environ["ALTA_GUARDS_NEAR"] = "24"

    class World:
        def free_for_life(self):
            return 10 ** 9
    try:
        assert guards_near.most(World(), 8, 8) == 8 + guards_near.AT_ONCE
        os.environ["ALTA_FILL_FAST"] = "1"
        assert guards_near.most(World(), 8, 8) == 8 + 2 * guards_near.AT_ONCE and guards_near.most(World(), 8, 23) == 24
    finally:
        os.environ.pop("ALTA_FILL_FAST", None)
        os.environ.pop("ALTA_GUARDS_NEAR", None)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
