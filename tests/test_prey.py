"""Animals that run from the player (ds/world/prey.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_prey.py"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import animals as A, prey as Y  # noqa: E402
from test_combat import START, at_ease, game, step  # noqa: E402

ON = {"ALTA_ANIMALS": "wander", "ALTA_COMBAT_ANIMALS": "1", "ALTA_ANIMAL_FLEE": "1"}


class Flat:
    """Endless flat ground; the sea begins where x is less than `sea`."""
    def __init__(self, sea=-math.inf):
        self.sea = sea

    def __call__(self, x, y):
        return START[2]

    def distance(self, x, y):
        return 0.0 if x > self.sea else math.inf


def meadow(*spawns, sea=-math.inf):
    world, fight, _, _ = game(*spawns)
    does = list(world.things.values())
    for d in does:
        d.entity.animal.heights = d.entity.animal.ground = Flat(sea)
        d.entity.animal.roam = False                       # it stands and looks where it was put
    shy = Y.Prey(world, fight, random.Random(1))
    world.reports = 1
    return world, fight, shy, does


def live(world, seconds, walk=None):
    """The player walks `walk` units a second along x."""
    for n in range(round(seconds * 25)):
        if walk and n % 10 == 0:
            x, y, z = world.player.position
            world.player_moved((x + walk * 0.4, y, z))
        world.step(0.04)
        world.producer.produce_frame_bits(int(world.clock / A.FRAME_SECONDS) + 1)


def phase(thing):
    return thing.entity.animal.mind.phase if thing.entity.animal.mind else None


def test_she_sees_him_looks_and_runs():
    with at_ease(**ON):
        world, _, shy, (doe,) = meadow("doe+@2000,0,0,180")
        live(world, 0.6)
        assert phase(doe) == "calm"
        live(world, 2.8)
        assert phase(doe) == "alert" and doe.entity.animal.at(world.producer.frame_index)[2] is doe.entity.animal.gait["alert"]
        live(world, 3.0)
        assert phase(doe) == "flee" and shy.flights == 1
        live(world, 14.0)
        assert math.dist(doe.place[:2], START[:2]) > Y.SAFE * 0.9 and phase(doe) == "recover", (doe.place, phase(doe))
        looks = doe.entity.animal.at(world.producer.frame_index)[1]
        assert Y.apart(looks, Y.towards(doe.place, START)) < 31
        live(world, 32.0)
        assert phase(doe) == "calm" and doe.entity.animal.mind.at is None and not shy._faults
        assert math.dist(doe.entity.animal.home, doe.place[:2]) < 1.0              # she lives there now
    print("a doe sees the player, looks, runs 90 metres, looks back and calms down: OK")


def test_who_does_not_notice():
    with at_ease(**ON):
        world, _, _, (away, bison, horse) = meadow("doe+@2000,0,0,0", "bison_tier2+@1500,0,0,180", "horse+@1500,500,0,180")
        live(world, 8.0)
        assert phase(away) == "calm"                       # behind her, standing still
        assert bison.entity.animal.mind is None and horse.entity.animal.mind is None
        live(world, 5.0, walk=425.0)                       # his steps, nearer and nearer, until they went on for a while
        assert phase(away) in ("alert", "flee")
        world, _, _, (far,) = meadow("doe+@6000,0,0,180")
        live(world, 6.0)
        assert phase(far) == "calm"
    with at_ease(**ON):
        world, _, _, (doe,) = meadow("doe+@2000,0,0,180")
        world.health.current = 0.0                         # who is dead frightens nobody
        live(world, 6.0)
        assert phase(doe) == "calm"
        world.health.current, world.reports = 100.0, 0     # nobody has come yet
        live(world, 6.0)
        assert phase(doe) == "calm"
    print("not from behind, not from far, not from the dead; bison and horses never: OK")


def test_how_he_goes():
    """The reports of his place come unevenly: a walk is never heard as a ride for that. Creeping and sprinting go by the keys."""
    with at_ease(**ON):
        world, fight, shy, (doe,) = meadow("doe+@20000,0,0,0")
        heard, rng, due = set(), random.Random(4), 0.0
        x, y, z = START
        for n in range(3_000):
            world.step(0.04)
            if world.clock >= due:
                world.player_moved((x + 600.0 * world.clock, y, z))
                due = world.clock + rng.choice((0.08, 0.2, 0.25, 0.25, 0.3, 0.45))
            if n > 50 and n % 6 == 0:
                heard.add(shy._gait(world.clock))
        assert heard == {"walks"}, heard
        fight.anim.movement = "Crouch"
        assert shy._gait(world.clock) == "creeps"
        fight.anim.movement, fight.anim.sprinting = "Stand", True
        assert shy._gait(world.clock) == "sprints"
        for n in range(8):
            world.step(0.25)
            world.player_moved((x + 72_000.0 + 1_400.0 * world.clock, y, z))
            shy._gait(world.clock)
        assert shy._gait(world.clock) == "rides"
        world.step(2.0)
        assert shy._gait(world.clock) == ""                    # no report for two seconds: he stands
    print("a walk stays a walk, creeping and sprinting go by the keys: OK")


def test_a_shot_while_frozen_is_not_heard_later():
    with at_ease(**ON):
        world, fight, shy, (doe,) = meadow("doe+@2500,0,0,0")
        live(world, 0.5)
        A.own_time.freeze(world.producer.frame_index)
        try:
            fight.feed_input(0.0, 90.0)
            fight.fire("pistol_single_action")
            live(world, 2.0)
        finally:
            A.own_time.go_on(world.producer.frame_index)
        live(world, 1.0)
        assert phase(doe) == "calm"
        A.own_time.__init__()
    print("what was shot while they were frozen they do not hear afterwards: OK")


def test_a_shot_and_the_herd():
    with at_ease(**ON):
        world, fight, shy, (a, b, c, other) = meadow("doe+@2500,0,0,0", "doe+@4500,900,0,0", "doe+@9500,900,0,0", "doe+@4400,-900,0,0")
        herd = object()
        for one in (a, b, c):
            one.entity.animal.herd = herd
        fight.feed_input(0.0, 90.0)                        # not at her
        fight.fire("pistol_single_action")
        live(world, 1.5)
        assert phase(a) == "flee"                          # 25 m: a shot she runs from at once
        live(world, 1.0)
        assert phase(b) == "flee" and phase(c) == "calm" and phase(other) == "calm"        # c is too far, the other is of no herd of theirs
        assert Y.apart(a.entity.animal.mind.way, b.entity.animal.mind.way) < 1.0
        fight.strike(a.number, 20.0)                       # wounded she only trots
        live(world, 1.0)
        assert a.entity.animal.at(world.producer.frame_index)[2] is a.entity.animal.gait["trot_hurt"]
        fight.strike(a.number, 1e6)
        live(world, 0.1)
        was = a.place
        live(world, 3.0)
        assert a.place == was and not shy._faults
    print("a shot sends off who hears it and its herd; the wounded trot, the dead lie: OK")


def test_she_does_not_run_into_the_sea():
    with at_ease(**ON):
        x = START[0]
        world, _, _, (doe,) = meadow("doe+@-2000,0,0,0", sea=x - 2_600.0)
        for _ in range(40):
            live(world, 0.5)
            assert doe.place[0] > x - 2_600.0
        assert phase(doe) in ("flee", "recover") and math.dist(doe.place[:2], (x, START[1])) > 4_000
        world, _, shy, (doe,) = meadow("doe+@-2000,0,0,0", sea=math.inf)        # no way anywhere: she stays, and nothing breaks
        live(world, 8.0)
        assert phase(doe) == "recover" and not shy._faults
    print("she runs along the shore, not into the sea: OK")


def test_frozen_and_off():
    with at_ease(**ON):
        world, _, _, (doe,) = meadow("doe+@2000,0,0,180")
        live(world, 0.2)
        A.own_time.since = 1
        try:
            live(world, 5.0)
            assert phase(doe) in (None, "calm")
        finally:
            A.own_time.since = None
        assert Y.from_env(world, None) is not None
    with at_ease(**{**ON, "ALTA_ANIMAL_FLEE": "0"}):
        world, fight, _, _ = game("doe+@2000,0,0,180")
        assert Y.from_env(world, fight) is None and not fight._alarms
    print("frozen animals take no notice, without the switch nobody does: OK")


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
    print(f"{len(tests)} tests passed")
