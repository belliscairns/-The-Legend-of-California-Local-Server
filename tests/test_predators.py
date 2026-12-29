"""Animals that attack the player (ds/world/predators.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_predators.py"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import animals as A, habitat, predators as B, prey as Y, wildlife  # noqa: E402
from test_combat import START, at_ease, game  # noqa: E402
from test_prey import Flat, live, phase  # noqa: E402

ON = {"ALTA_ANIMALS": "wander", "ALTA_COMBAT_ANIMALS": "1", "ALTA_ANIMAL_ATTACK": "1"}


def den(*spawns, sea=-math.inf, seed=1):
    world, fight, _, _ = game(*spawns)
    beasts = list(world.things.values())
    for b in beasts:
        b.entity.animal.heights = b.entity.animal.ground = Flat(sea)
        b.entity.animal.roam = False
    pack = B.Predators(world, fight, random.Random(seed))
    world.reports = 1
    world.hits = []

    def hurt(amount):                                          # he is hard to kill here, so that a fight goes on
        world.hits.append((world.clock, amount))
        return 100.0
    world.apply_damage = hurt
    world.hurt = lambda amount, why, kind, now=None: hurt(amount)      # the one door (hurt_door.py): a bite comes this way
    return world, pack, beasts


def down(world, yes):
    world.health.current = 0.0 if yes else 100.0


def far(world, thing):
    return math.dist(thing.entity.animal.at(world.producer.frame_index)[0][:2], world.player.position[:2])


def test_a_wolf_comes_and_bites():
    with at_ease(**ON):
        world, pack, (wolf,) = den("wolf_tier2+@2200,0,0,180")
        live(world, 0.6)
        assert phase(wolf) == "calm"
        seen, close = set(), math.inf
        for _ in range(200):
            live(world, 0.1)
            seen.add(phase(wolf))
            close = min(close, far(world, wolf))
        assert {"threat", "chase", "strike", "hold"} <= seen, seen
        assert len(world.hits) >= pack.strikes - 1, (len(world.hits), pack.strikes)       # the leap out of the run too
        assert 80 < close < 200, close                         # it stops in front of him, not inside him
        assert len(world.hits) >= 2 and {a for _, a in world.hits} == {54.0}, world.hits
        gaps = [b[0] - a[0] for a, b in zip(world.hits, world.hits[1:])]
        assert min(gaps) > 1.0 and not pack._faults, (gaps, pack._faults)
    print("a wolf sees him, threatens, runs, bites for 54, waits and bites again: OK")


def test_every_hunter_gets_there():
    with at_ease(**ON):
        for name, amount in (("coyote_tier1", 20), ("bobcat_tier1", 20), ("cougar_tier3", 96), ("jaguar_tier3", 112), ("boar_tier1", 35),
                             ("black_panther_rare_spawn", 190), ("dire_wolf_tier3", 120), ("bear_tier2", 54)):
            for seed, look in ((1, 180), (2, 125)):
                world, pack, (one,) = den(f"{name}+@1800,0,0,{look}", seed=seed)
                live(world, 30.0 if look == 180 else 45.0)
                assert len(world.hits) >= 2 and world.hits[0][1] == amount and not pack._faults, (name, look, world.hits, phase(one), pack._faults)
                assert len(world.hits) >= 0.8 * pack.strikes, (name, len(world.hits), pack.strikes)
    print("wolf, coyote, cats, boar and bear all reach him and hit for the game's own damage: OK")


def test_one_who_runs_and_one_who_steps_aside():
    with at_ease(**ON):
        world, pack, _ = den("wolf_tier2+@2000,0,0,180")
        live(world, 5.0)
        live(world, 12.0, walk=-600.0)                         # he runs away from it
        assert world.hits and not pack._faults, pack.strikes
        world, pack, (wolf,) = den("wolf_tier2+@2000,0,0,180")
        while not pack.strikes:
            live(world, 0.04)
        x, y, z = world.player.position
        world.player_moved((x, y + 600.0, z))                  # out of the way before the jaws snap
        live(world, 1.3)
        assert pack.strikes == 1 and not world.hits
    print("it catches one who runs; who steps aside in time is not bitten: OK")


def test_bear_warns_first():
    with at_ease(**ON):
        world, pack, (bear,) = den("bear_tier2+@2200,0,0,180")
        live(world, 5.0)
        assert phase(bear) == "warn"
        live(world, 12.0)
        assert world.hits and not pack._faults, phase(bear)
        world, pack, (bear,) = den("bear_tier2+@2200,0,0,180")
        live(world, 5.0)
        assert phase(bear) == "warn"
        world.player_moved((START[0] - 6_000.0, *START[1:]))         # he goes at once
        live(world, 34.0)
        assert not world.hits and phase(bear) == "calm", phase(bear)
    print("a bear warns, then charges; who leaves at once is left alone: OK")


def test_the_big_ones_only_defend_themselves():
    with at_ease(**ON):
        for name, amount, away in (("bison_tier2", 72, 950), ("big_horn_tier1", 35, 1400), ("elk_bull_tier1", 50, 1400)):
            world, pack, (one,) = den(f"{name}+@{away},0,0,180")
            live(world, 4.6)
            assert phase(one) == "warn" and not world.hits, (name, phase(one))
            live(world, 25.0)                                  # he stays
            assert world.hits and world.hits[0][1] == amount and not pack._faults, (name, world.hits, phase(one), pack._faults)
        world, _, (cow, doe) = den("elk_cow_tier1+@900,0,0,180", "doe+@900,300,0,180")
        live(world, 6.0)
        assert cow.entity.animal.mind is None and doe.entity.animal.mind is None and not world.hits
    print("bison, bighorn and bull elk warn and then charge who stays; a cow elk and a doe never: OK")


def test_a_hit_stops_the_bite():
    with at_ease(**ON):
        world, pack, (wolf,) = den("wolf_tier2+@2000,0,0,180")
        while not pack.strikes:
            live(world, 0.04)
        live(world, 0.24)
        frame = world.producer.frame_index + 1
        assert wolf.entity.animal.flinch(frame, "front", 0.4)
        live(world, 0.8)
        assert not world.hits
        world, pack, (wolf,) = den("wolf_tier2+@2000,0,0,180")
        while not pack.strikes:
            live(world, 0.04)
        wolf.entity.animal.die(world.producer.frame_index + 1)
        live(world, 6.0)
        assert not world.hits and not pack._faults
    print("a wolf that is hit or killed before its jaws close does not bite: OK")


def test_it_gives_up():
    with at_ease(**ON):
        world, pack, (wolf,) = den("wolf_tier2+@2000,0,0,180", sea=START[0] + 1_000.0)
        live(world, 9.0)                                       # he stands in the water
        assert not world.hits and phase(wolf) in ("return", "calm", "threat", "chase") and far(world, wolf) > 900, phase(wolf)
        world, pack, (wolf,) = den("wolf_tier2+@2000,0,0,180")
        x, y, z = world.player.position
        world.player_moved((x, y, z + 400.0))                  # on a rock
        live(world, 20.0)
        assert pack.strikes == 0 and not pack._faults
        world, pack, (wolf,) = den("wolf_tier2+@2000,0,0,180")
        down(world, True)                               # who lies on the ground is left alone
        live(world, 8.0)
        assert pack.strikes == 0
        down(world, False)
        live(world, 8.0)
        assert pack.strikes
        down(world, True)
        n = pack.strikes
        live(world, 8.0)
        assert pack.strikes == n and phase(wolf) in ("return", "calm")
    print("no way there, too high, or he is down: it lets him be: OK")


def test_the_leash():
    with at_ease(**ON):
        world, pack, (coyote,) = den("coyote_tier1+@2000,0,0,180")
        live(world, 3.5)
        home = coyote.entity.animal.mind.start
        x, y, z = world.player.position
        for n in range(400):                                   # he rides away, a little ahead of it all the time
            world.player_moved((x - 900.0 * 0.1 * n, y, z))
            live(world, 0.1)
        assert phase(coyote) in ("return", "calm"), phase(coyote)
        live(world, 20.0)
        assert math.dist(coyote.place[:2], home) < B.LEASH_REST + 1_000, math.dist(coyote.place[:2], home)
    print("it does not follow him farther than 100 metres, and goes back: OK")


def test_off_and_beside_the_shy_ones():
    with at_ease(ALTA_ANIMALS="wander", ALTA_COMBAT_ANIMALS="1"):
        world, fight, _, _ = game("wolf_tier2+@2000,0,0,180")
        assert B.from_env(world, fight) is None
        live(world, 5.0)
        assert next(iter(world.things.values())).entity.animal.mind is None
    with at_ease(**ON, ALTA_ANIMAL_FLEE="1"):
        world, pack, (wolf, doe) = den("wolf_tier2+@1800,400,0,180", "doe+@1800,-400,0,180")
        shy = Y.Prey(world, pack.combat, random.Random(3))
        live(world, 8.0)
        assert phase(doe) == "flee" and pack.strikes and not pack._faults and not shy._faults
        pack.joined()
        assert wolf.entity.animal.mind.at is None
    print("off without the switch; a doe beside the wolf still runs: OK")


def test_where_and_when_they_live():
    with at_ease(**ON):
        clock = [600.0]
        night = lambda: habitat.sky(clock[0]).night  # noqa: E731
        homes = {n: wildlife.home_of(n, START, night) for n in ("coyote_tier1", "wolf_tier2", "bear_tier2", "boar_tier1", "cougar_tier3")}
        if None in homes.values():
            print("no maps here: where they live is not checked")
            return
        spots = [(START[0] + 4_000.0 * i, START[1] + 4_000.0 * j) for i in range(-60, 60, 3) for j in range(-60, 60, 3)]
        count = lambda n: sum(homes[n](*p) for p in spots)  # noqa: E731
        by_day = {n: count(n) for n in homes}
        clock[0] = 2_500.0
        assert night()
        by_night = {n: count(n) for n in homes}
        assert by_day["wolf_tier2"] == 0 < by_night["wolf_tier2"] and by_night["bear_tier2"] == 0 < by_day["bear_tier2"], (by_day, by_night)
        assert by_night["coyote_tier1"] < by_day["coyote_tier1"] and by_day["boar_tier1"] == by_night["boar_tier1"] > 0
        print("   places of", len(spots), "by day", by_day, "by night", by_night)
    print("wolves by night, bears by day, each in its own area: OK")


if __name__ == "__main__":
    only = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not only or any(o in name for o in only)):
            test()
    print("ALL OK")
