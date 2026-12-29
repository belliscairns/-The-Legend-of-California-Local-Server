"""Shots that hit people (ds/world/combat.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_combat.py"""
import logging
import math
import os
import random
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import combat as C, loot as L, people, producer as P, spawns as S, weapons as W  # noqa: E402
from ds.world.sim import Simulation  # noqa: E402

START = S.COAST_SPAWN
BANDIT = "bandit_pistol_t2+@1700,0,0,180"


class Even(random.Random):
    """No spread: every shot goes exactly where the player looks."""
    def uniform(self, a, b):
        return (a + b) / 2


class at_ease:
    """People on, the clock standing still."""
    ENV = {"ALTA_PEOPLE": "live,pose", "ALTA_COMBAT": "1"}

    def __init__(self, **env):
        self.env = {**self.ENV, **env}

    def __enter__(self):
        self.before = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)

    def __exit__(self, *_):
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def game(*spawns, rng=None, loot=False, weapon="pistol_single_action"):
    world = Simulation()
    world.start = START
    world.player = SimpleNamespace(position=START)
    for text in spawns or (BANDIT,):
        one, = S.parse_spawns(text, START)
        world.add_thing(S.Spawn(one.recipe, (*one.location[:2], START[2]), one.yaw, ds=one.ds, scale=one.scale))
    now = [0.0]
    anim = W.WeaponAnimation({3: weapon} if weapon.startswith("pistol") else {1: weapon}, clock=lambda: now[0])
    fight = C.Combat(world, anim, L.Loot(world, None, None, random.Random(1)) if loot else None, None, rng or Even())
    anim.on_shot = fight.fire
    return world, fight, anim, now


def step(world, seconds):
    for _ in range(round(seconds * 50)):
        world.step(0.02)


def look_at(fight, thing, above, right=0.0):
    x, y, z = fight.world.player.position
    fx, fy, fz = thing.place
    for _ in range(3):                                 # the eye moves a little with the look
        ex, ey, ez = fight.eye()
        flat = math.hypot(fx - ex, fy + right - ey)
        fight.feed_input(math.degrees(math.atan2(fz + above - ez, flat)), math.degrees(math.atan2(fy + right - ey, fx - ex)))


def only(world):
    return next(iter(world.things.values()))


def test_where_a_bullet_goes():
    with at_ease():
        world, fight, _, _ = game()
        thing, eye = only(world), fight.eye()
        assert eye == (*START[:2], START[2] + 160.0), eye      # MEASURED, run 173137
        for above, right, head in ((100, 0, False), (160, 0, True), (100, 20, False), (100, 40, None), (200, 0, None),
                                   (160, 40, None), (30, -20, False)):
            look_at(fight, thing, above, right)
            shot = C.SHOTS["rifle_lever_action"]
            hit, miss = fight.trace(fight.eye(), C.facing(fight.pitch, fight.yaw), shot, fight.targets())
            assert (hit.head if hit else None) == head, (above, right, hit, miss)
            if hit:
                assert abs(hit.after - 1700 / shot.speed) < 0.005 and hit.damage == 75.0 * (2 if head else 1), hit
        fight.feed_input(0.0, 90.0)
        assert fight.trace(fight.eye(), C.facing(0, 90), shot, fight.targets())[0] is None
        # The slow arrow drops 39 units on the way: aimed at the chin it hits the chest.
        look_at(fight, thing, 150)
        hit, _ = fight.trace(fight.eye(), C.facing(fight.pitch, fight.yaw), C.SHOTS["wooden_bow"], fight.targets())
        assert hit and not hit.head
    print("a bullet flies from the eye, drops, and knows the head from the body: OK")


def test_the_nearest_is_hit_and_the_ground_stops_it():
    with at_ease():
        world, fight, _, _ = game("bandit_pistol_t2+@2500,0,0,180", BANDIT)
        near = [t for t in world.things.values()][1]
        look_at(fight, near, 100)
        shot = C.SHOTS["rifle_lever_action"]
        assert fight.trace(fight.eye(), C.facing(fight.pitch, fight.yaw), shot, fight.targets())[0].number == near.number
        fight.dead.add(near.number)
        assert fight.trace(fight.eye(), C.facing(0.0, 0.0), shot, fight.targets())[0].number != near.number
        fight.ground = lambda x, y: START[2] + (400.0 if 900 < x - START[0] < 1100 else 0.0)      # a hill between them
        assert fight.trace(fight.eye(), C.facing(0.0, 0.0), shot, fight.targets())[0] is None
    print("the nearest one is hit, a dead one is not, a hill stops it: OK")


def test_damage():
    shot = C.SHOTS["pistol_single_action"]
    assert [round(C.damage_at(shot, d), 2) for d in (0, 2500, 3750, 5000, 9000)] == [50, 50, 37.5, 25, 25]
    pellets = {k: sum(n for n, _ in s.rings) * s.damage for k, s in C.SHOTS.items() if s.rings}
    assert {k: round(v) for k, v in pellets.items()} == {"shotgun_pump": 180, "shotgun_double_barrel": 300}, pellets
    assert set(C.SHOTS) == {k for k, w in W.WEAPONS.items() if w.rounds}
    print("damage falls with the distance, a shell's pellets add up: OK")


def test_spread():
    with at_ease():
        world, fight, _, _ = game(rng=random.Random(5))
        for key, wide, most in (("pistol_single_action", 1.0, 3.4), ("pistol_single_action", 0.0, 0.001),
                                ("shotgun_pump", 1.0, 1.71), ("shotgun_pump", 0.5, 0.86)):
            ways = [d for _ in range(200) for d in fight.directions(C.SHOTS[key], wide)]
            off = [math.degrees(math.acos(min(1.0, d[0]))) for d in ways]
            assert max(off) <= most and (most < 0.01 or max(off) > most * 0.9), (key, wide, max(off))
        assert len(fight.directions(C.SHOTS["shotgun_double_barrel"], 1.0)) == 15
    print("aiming takes the spread away, a shotgun keeps its rings: OK")


def test_two_shots_kill():
    with at_ease():
        world, fight, anim, now = game(loot=True)
        thing = only(world)
        look_at(fight, thing, 110)
        stand = thing.entity.stance.at(1)[0]
        version = anim.version

        def pull():
            now[0] += 1.0
            anim.feed_input({W.FIRE}, 0, 0)
            anim.feed_input(set(), 0, 0)
        pull()
        assert thing.health is None                             # the bullet is still on its way
        step(world, 0.1)
        assert thing.health is None
        step(world, 0.1)
        assert thing.health == 30.0 and anim.hits == 1 and anim.version > version
        first = max(1, world.producer.frame_index + 1)
        assert thing.entity.stance.at(first)[0] in {people.clip_number(p) for p, _ in C.FLINCHES["pistol"][1]}
        assert thing.entity.stance.at(first + 200)[0] == stand  # and then he stands again
        pull()
        step(world, 0.2)
        assert thing.health == 0.0 and anim.hits == 2 and fight.kills == 1 and thing.number in fight.dead
        falls = {people.clip_number(p) for p, _ in C.FALLS["front"]}
        assert all(seconds > 2 for clips in C.FALLS.values() for _, seconds in clips)      # a short one leaves him upright (run 175857)
        clip, part = thing.entity.stance.at(first + 5000)
        assert clip in falls and part == 0.999, (clip, part)    # he stays down
        pull()
        step(world, 0.2)
        assert anim.hits == 2 and thing.health == 0.0           # nobody dies twice
        P.try_out([thing.entity])
        step(world, 3.0)
        sacks = [t for t in world.things.values() if t.number != thing.number]
        assert len(sacks) <= 1 and all(math.dist(t.place, thing.place) < 100 for t in sacks)
        step(world, 58.0)
        assert thing.number not in world.things
    print("the first shot makes him flinch, the second kills him, his body goes after a minute: OK")


def test_heads_backs_and_shotguns():
    with at_ease():
        world, fight, anim, now = game()
        thing = only(world)
        assert fight.strike(thing.number, 60.0, head=True, direction=(1, 0, 0)) and anim.head_hits == 1 and anim.hits == 0
        assert not fight.strike(4711, 10.0) and not fight.strike(thing.number, 0.0)
        fight.strike(thing.number, 60.0, direction=(-1, 0, 0))  # he looks towards the player: this one comes from behind
        assert thing.entity.stance.at(9999)[0] == people.clip_number(C.FALLS["back"][0][0])
        world, fight, anim, now = game("bandit_shotgunner_t2+@600,0,0,180", weapon="shotgun_pump")
        thing = only(world)
        look_at(fight, thing, 100)
        anim.feed_input({W.FIRE}, 0, 0)
        step(world, 0.1)
        assert thing.health == 0.0 and anim.hits + anim.head_hits == 1      # all pellets are one hit
        world, fight, anim, now = game("vendor_outpost+@600,0,0,180", "barrel@900,0")
        assert fight.targets() == [] and fight.trace(fight.eye(), (1, 0, 0), C.SHOTS["shotgun_pump"], [])[0] is None
        fight.fire("axe"), fight.fire("nothing")
    print("heads count twice, a shell is one hit, shopkeepers and barrels are left alone: OK")


def test_loot_of_every_bandit():
    with at_ease():
        world, fight, _, _ = game(*[f"{k}+@{1000 + 200 * n},0,0,180" for n, k in enumerate(
            ("bandit_pistol_t2", "bandit_bow", "bandit_shotgunner_t2", "bandit_carbine_t3", "bandit_sapistol", "bandit_breech_t2"))],
            loot=True, rng=random.Random(3))
        before = set(world.things)
        for number in before:
            for _ in range(20):
                fight._leave_loot(world.things[number])
        found = {k for box in fight.loot.boxes.values() for k in box.holds}
        assert len(fight.loot.boxes) > 20 and len(found) > 5, (len(fight.loot.boxes), found)
        world.room_bits = 0
        fight.rng = SimpleNamespace(random=lambda: 0.0, randint=max, choices=lambda c, w: [c[0]])
        fight._leave_loot(world.things[min(before)])            # no room: a line in the log, nothing else
    print("bandits leave what their own tables say: OK")


def test_walking():
    with at_ease():
        world, fight, _, _ = game()
        world.reports = 1
        for _ in range(25):
            fight.feed_input(0.0, 90.0, 127, 0)
        x, y, _ = fight.eye()
        assert abs(x - START[0]) < 0.01 and abs(y - START[1] - 240.0) < 0.5, (x - START[0], y - START[1])    # 0.4 s at 600
        for _ in range(25):
            fight.feed_input(0.0, 90.0, 127, 127)               # slantwise is not faster
        assert abs(math.dist(fight.eye()[:2], START[:2]) - math.hypot(240 + 169.7, 169.7)) < 0.5
        world.player_moved((START[0], START[1] + 200.0, START[2]))
        fight.feed_input(359.0, 90.0)                           # the game's own word counts again
        assert abs(fight.eye()[1] - START[1] - 200.0) < 2 and fight.pitch == -1.0
    print("a shot on the walk starts where the player is by now: OK")


def test_the_mark_on_the_crosshair():
    with at_ease():
        _, _, anim, _ = game()
        assert W.body_scripts(anim, "12:c,34") == "12:c,34,457:100"
        assert W.body_scripts(W.BodyAnimation(), "12:c") == "12:c" and W.body_scripts(anim, "") == ""
        anim.mark_hit(), anim.mark_hit(True), anim.mark_hit()
        state = anim.live_state(W.HIT_MARK, dict(W.recorded(W.HIT_MARK), branch_value=W.HIT_MARK_BRANCH))
        from ds.world import script_state, sim
        names = script_state.variable_names(sim.ADIC_RECORDS[W.HIT_MARK], 2)
        assert {names[k]: v for k, v in state["var_values"].items()} == {"HitCount": 2.0, "CritCount": 1.0}
        bits = P.encode_ds_data([(1, W.HIT_MARK, state)], 2).num_bits
        assert bits < 500, bits
    with at_ease(ALTA_COMBAT="0"):
        world, _, anim, _ = game()
        assert W.body_scripts(anim, "12:c") == "12:c" and C.from_env(world, anim) is None
    with at_ease():
        fight = C.from_env(world, anim)
        assert anim.on_shot == fight.fire and C.from_env(world, W.BodyAnimation()) is None
    print(f"the hit mark goes out as two numbers of the body's script 457 ({bits} bits): OK")


def test_a_fault_does_not_stop_the_player():
    with at_ease():
        _, fight, anim, _ = game()
        fight.targets = lambda: 1 / 0
        logging.disable(logging.CRITICAL)
        anim.feed_input({W.FIRE}, 0, 0)
        logging.disable(logging.NOTSET)
        assert anim.shots == 1
    print("a fault in here is written down and the player goes on: OK")


DOE = "doe+@1700,0,0,180"


def _doe_health(world):
    """What creatures.json gives the doe, read the same way combat does (report 07: use the file, not report 05)."""
    from ds.world import animals, spawns
    doe = next(t for t in world.things.values() if t.key == "doe")
    return animals.creature_of(spawns.RECIPES[doe.key])["health"]


def test_a_doe_is_a_target_with_the_files_health():
    with at_ease(ALTA_ANIMALS="pose", ALTA_COMBAT_ANIMALS="1"):
        world, fight, _, _ = game(DOE)
        doe = only(world)
        want = _doe_health(world)
        assert want > 0 and fight.full_health(doe) == want, (want, fight.full_health(doe))
        assert doe.number in [n for n, *_ in fight.targets()]
    print("a doe has the health and hit shape of creatures.json and can be aimed at: OK")


def test_body_and_head_shots_on_a_doe():
    with at_ease(ALTA_ANIMALS="pose", ALTA_COMBAT_ANIMALS="1"):
        world, fight, _, _ = game(DOE)
        doe = only(world)
        shot = C.SHOTS["rifle_lever_action"]                   # 75 for one bullet
        world.producer.produce_frame_bits(5)                   # the game was told where she is
        look_at(fight, doe, 80)                                # aim at the trunk
        body, _ = fight.trace(fight.eye(), C.facing(fight.pitch, fight.yaw), shot, fight.targets())
        assert body and body.number == doe.number and not body.head and body.damage == 75.0, body
        look_at(fight, doe, 155 * 0.9)                         # her head is high and in front of her (she is 0.9 of full size)
        head, _ = fight.trace(fight.eye(), C.facing(fight.pitch, fight.yaw), shot, fight.targets())
        assert head and head.head and head.damage == 150.0, head        # a head shot counts twice
        for above, right in ((200, 0), (80, 60)):              # over her, beside her
            look_at(fight, doe, above, right)
            assert fight.trace(fight.eye(), C.facing(fight.pitch, fight.yaw), shot, fight.targets())[0] is None, (above, right)
        doe.entity.animal.steps[0].yaw_a = doe.entity.animal.steps[0].yaw_b = 90.0       # now she stands across his view
        look_at(fight, doe, 30)
        assert not fight.trace(fight.eye(), C.facing(fight.pitch, fight.yaw), shot, fight.targets())[0]       # between her legs
        look_at(fight, doe, 30, right=45 * 0.9)                # into a fore leg: where HV_Deer has it (READ, animals.hit_shape), 45 ahead of
        assert fight.trace(fight.eye(), C.facing(fight.pitch, fight.yaw), shot, fight.targets())[0]       # her; until 28 December a rod of OURS at 57
    print("a doe is hit in the body for one bullet and in the head for two: OK")


def test_a_doe_loses_health_dies_and_is_not_hit_again():
    with at_ease(ALTA_ANIMALS="pose", ALTA_COMBAT_ANIMALS="1"):
        world, fight, _, _ = game(DOE)
        doe = only(world)
        full = _doe_health(world)
        assert fight.strike(doe.number, 40.0) and doe.health == full - 40.0        # a 40 body shot
        assert doe.number not in fight.dead and doe.number in [n for n, *_ in fight.targets()]
        assert fight.strike(doe.number, 40.0) and doe.health == 0.0                # the next one kills it
        assert doe.number in fight.dead and fight.kills == 1
        assert not fight.strike(doe.number, 40.0)                                  # a dead doe is not hit again
        assert doe.number not in [n for n, *_ in fight.targets()]
    print("a doe loses health by the numbers, dies, and is not hit again: OK")


def test_the_alarm_hears_shots_and_hits():
    with at_ease(ALTA_ANIMALS="pose", ALTA_COMBAT_ANIMALS="1"):
        world, fight, anim, now = game(DOE)
        doe = only(world)
        heard = []
        fight.on_alarm(lambda kind, place, number: heard.append((kind, number)))
        fight.on_alarm(lambda *a: 1 / 0)                       # a faulty listener must not stop the rest
        world.producer.produce_frame_bits(5)
        look_at(fight, doe, 80)
        logging.disable(logging.CRITICAL)
        anim.feed_input({W.FIRE}, 0, 0)
        anim.feed_input(set(), 0, 0)
        step(world, 0.3)
        logging.disable(logging.NOTSET)
        assert ("shot", None) in heard and ("hit", doe.number) in heard, heard
    print("on_alarm tells a listener of each shot and hit, and a faulty listener is caught: OK")


def test_a_dead_doe_leaves_what_skinning_gives():
    with at_ease(ALTA_ANIMALS="pose", ALTA_COMBAT_ANIMALS="1"):
        world, fight, _, _ = game(DOE, loot=True)
        doe = only(world)
        assert fight._table_for(doe) == ("LootTable_Skinning_Deer_Doe", 1)       # the doe's own skinning table
        fight.strike(doe.number, 999.0)                        # kill it
        fight._leave_loot(doe)                                 # a sack beside it, or a line in the log; never raises
        sacks = [t for t in world.things.values() if t.number != doe.number]
        assert all(math.dist(t.place, doe.place) < 150 for t in sacks)
    print("a killed doe leaves its skinning table beside it (LootTable_Skinning_Deer_Doe): OK")


def test_people_and_animals_with_the_switch_off():
    with at_ease(ALTA_ANIMALS="pose"):                         # animals drawn, but ALTA_COMBAT_ANIMALS is OFF
        world, fight, _, _ = game(DOE, BANDIT)
        doe = next(t for t in world.things.values() if t.key == "doe")
        bandit = next(t for t in world.things.values() if t.key != "doe")
        assert fight.full_health(doe) == 0.0 and not fight._is_creature(doe)       # a doe is not a target
        assert doe.number not in [n for n, *_ in fight.targets()]
        assert fight.full_health(bandit) > 0 and bandit.number in [n for n, *_ in fight.targets()]
    print("with ALTA_COMBAT_ANIMALS off a doe is left alone and people are hit as before: OK")


def test_a_running_doe_is_hit_where_the_player_saw_her():
    with at_ease(ALTA_ANIMALS="wander", ALTA_COMBAT_ANIMALS="1"):
        world, fight, _, _ = game("doe+@3000,0,0,90")
        doe, shot = only(world), C.SHOTS["rifle_lever_action"]
        a = doe.entity.animal
        a.run(20, a.plan_run(20, 90.0, 6_000.0))               # across his view, a gallop
        world.producer.frame_index = 200
        def tries(late, ahead):
            fight.feed_input(0, 0, 0, 0, late)
            x, y, z = a.at(200 - round(late / C.FRAME_SECONDS))[0]
            for _ in range(3):
                e = fight.eye()
                fight.feed_input(math.degrees(math.atan2(z + 80 - e[2], math.dist(e[:2], (x, y + ahead)))),
                                 math.degrees(math.atan2(y + ahead - e[1], x - e[0])), 0, 0, late)
            return fight.trace(fight.eye(), C.facing(fight.pitch, fight.yaw), shot, fight.targets())[0]
        flight = 3_100 / shot.speed * 850
        assert tries(0.2, flight) and tries(0.0, flight)       # led by as much as she runs while the bullet flies
        fight.late = 0.0
        x, y, z = a.at(200 - round(0.3 / C.FRAME_SECONDS))[0]  # aimed at an old picture, reckoned with the new one: past her
        assert math.dist((x, y), a.at(200)[0][:2]) > 200
        assert not tries(0.0, flight - 255)
        fight.feed_input(0, 0, 0, 0, 9.0)
        assert fight.late == C.LATEST
    print("a galloping doe is hit where the player saw her, if he aims a little ahead: OK")


def test_a_doe_that_runs_uphill():
    """The bullet that is aimed where she will be meets her there, on a slope as well, and a big herd does not hold the server up."""
    class Slope:
        def __call__(self, x, y):
            return START[2] + 0.2 * (y - START[1])

        def distance(self, x, y):
            return 0.0
    with at_ease(ALTA_ANIMALS="wander", ALTA_COMBAT_ANIMALS="1"):
        for key in ("pistol_single_action", "rifle_lever_action", "wooden_bow"):
            world, fight, _, _ = game("doe+@3000,0,0,90")
            doe, shot = only(world), C.SHOTS[key]
            a = doe.entity.animal
            a.heights = a.ground = Slope()
            a.run(20, a.plan_run(20, 90.0, 6_000.0))
            world.producer.frame_index = 150
            fight.feed_input(0, 0, 0, 0, 0.3)
            seen = 150 - round(0.3 / C.FRAME_SECONDS)
            flight = 0.0
            for _ in range(4):                                     # where the middle of her trunk is when the bullet gets there
                e = fight.eye()
                x, y, z = a.at(seen + round(flight / C.FRAME_SECONDS))[0]
                flight = math.dist(e, (x, y, z)) / shot.speed
                drop = 490.0 * flight * flight
                fight.feed_input(math.degrees(math.atan2(z + 80 + drop - e[2], math.dist(e[:2], (x, y)))),
                                 math.degrees(math.atan2(y - e[1], x - e[0])), 0, 0, 0.3)
            assert fight.trace(fight.eye(), C.facing(fight.pitch, fight.yaw), shot, fight.targets(shot))[0], key
    print("a doe that runs uphill is hit by who leads her right: OK")


def test_a_walking_bandit_is_hit_where_the_player_saw_him():
    from ds.world import patrol
    from test_patrol import Flat
    with at_ease():
        world, fight, _, _ = game("bandit_pistol_t2+@1500,0,0,90")
        man, shot = only(world), C.SHOTS["rifle_lever_action"]
        stroll = man.entity.stance.stroll = patrol.Stroll(patrol.moves_of("pistol"), man.place[:2], man.place, 90.0, 1, Flat(), seed=3)
        frame = next(f for f in range(300, 3_000) if isinstance(next(s for s in reversed(stroll.steps) if stroll.at(f) and s.start <= stroll._seconds(f)), patrol._Walk)
                     and math.dist(stroll.at(f)[0], stroll.at(f - 28)[0]) > 20)
        world.producer.frame_index = frame
        fight.late = 0.45
        x, y, z = stroll.at(frame - round(0.45 / C.FRAME_SECONDS))[0]
        for _ in range(3):
            e = fight.eye()
            fight.feed_input(math.degrees(math.atan2(z + C.HEAD[0] - e[2], math.dist(e[:2], (x, y)))), math.degrees(math.atan2(y - e[1], x - e[0])), 0, 0, 0.45)
        got = fight.trace(fight.eye(), C.facing(fight.pitch, fight.yaw), shot, fight.targets(shot))[0]
        assert got and got.head, got
    print("a bandit who walks is hit where the player saw him: OK")


def test_an_animal_jerks_falls_and_goes():
    with at_ease(ALTA_ANIMALS="wander", ALTA_COMBAT_ANIMALS="1"):
        world, fight, _, _ = game("doe+@1700,0,0,180", "horse+@1700,900,0,180", loot=True)
        doe, horse = (next(t for t in world.things.values() if t.key == k) for k in ("doe", "horse"))
        for t in (doe, horse):
            world.producer.produce_frame_bits(world.producer.frame_index + 1)
        gait = doe.entity.animal.gait
        fight.strike(doe.number, 10.0, direction=(1.0, 0.0, 0.0))          # she looks at him: from the front
        now = world.producer.frame_index + 2
        assert doe.entity.animal.at(now)[2] is gait["hurt"]["front"]
        fight.strike(doe.number, 1e6)
        assert doe.entity.animal.at(now)[2] is gait["fall"]
        full = fight.full_health(horse)
        fight.strike(horse.number, full)
        step(world, 5.0)
        assert horse.number not in world.things and doe.number in world.things      # no falling clip: gone; she lies there
        step(world, 57.0)
        assert doe.number not in world.things
        assert [C.side_hit(0.0, d) for d in ((-1, 0, 0), (1, 0, 0), (0, 1, 0), (0, -1, 0))] == ["front", "back", "left", "right"]
    print("a doe jerks and falls, a kind without a falling clip is taken away: OK")


def test_quick_melee():
    """READ DR_QuickMelee: 20 to a man in front within 1.5 m, he jerks, and the weapon in the hand gets the credit."""
    with at_ease(ALTA_BLOWS="1"):
        world, fight, anim, now = game("bandit_pistol+@150,0,0,180")
        man = only(world)
        full = fight.full_health(man)
        look_at(fight, man, 120)
        fight.blow(C.QUICK_MELEE)
        step(world, 0.3)
        assert man.health == full - 20.0 and man.entity.stance._plays, man.health
        assert fight.last_weapon == getattr(anim, "slots", {}).get(getattr(anim, "slot", 0), "") and fight.sounds_as is None
        world.player.position = (START[0] - 200.0, START[1], START[2])               # too far
        look_at(fight, man, 120)
        fight.blow(C.QUICK_MELEE)
        step(world, 0.3)
        assert man.health == full - 20.0
    print("quick melee hurts who is in front and near: OK")


def test_blows():
    """Fists and axe reach a man 1.5 m away in front, once a swing; the axe hurts five times as much and does not make him jerk."""
    with at_ease(ALTA_BLOWS="1"):
        world, fight, anim, now = game("bandit_pistol+@150,0,0,180")
        man = only(world)
        full = fight.full_health(man)
        look_at(fight, man, 120)
        fight.blow("fists")
        step(world, 0.8)
        assert man.health == full - 10.0 and man.entity.stance._plays, man.health
        man.entity.stance._plays = None
        fight.blow("fists")
        step(world, 0.8)
        assert man.health == full - 20.0 and not man.entity.stance._plays            # he does not jerk again so soon
        fight.blow("axe")
        step(world, 0.3)
        assert man.health == full - 20.0                                             # it is still going up
        step(world, 0.5)
        assert man.health == full - 70.0 and not man.entity.stance._plays
        look_at(fight, man, 120, right=150)                                          # past him
        fight.blow("axe")
        step(world, 0.8)
        world.player.position = (START[0] - 200.0, START[1], START[2])               # too far
        look_at(fight, man, 120)
        fight.blow("fists")
        step(world, 0.8)
        fight.blow("stick")                                                          # no such thing
        assert man.health == full - 70.0
        world.player.position, world.health.current = START, 0.0                     # who lies on the ground hits nobody
        fight.blow("fists")
        step(world, 0.8)
        assert man.health == full - 70.0
    print("fists and axe hurt who is in front and near: OK")


def test_the_spear():
    """READ DCR_Weapon_Spear: 30 within 2 m, 0.1 s after the click, for 0.2 s; 36 after 0.5 s out of a sprint; never double in the
    head, nobody jerks, and it wears by one for each body it hits."""
    from ds.world import durability
    with at_ease(ALTA_BLOWS="1", ALTA_COMBAT_ANIMALS="1", ALTA_DURABILITY="1"):
        world, fight, anim, now = game("bandit_pistol+@190,0,0,180", weapon="spear")
        man = only(world)
        full = fight.full_health(man)
        fight.keeper = durability.Durability()
        look_at(fight, man, 160)                                                     # in the face
        fight.blow("spear")
        assert man.health in (None, full)
        step(world, 0.4)
        assert man.health == full - 30.0 and not man.entity.stance._plays, man.health
        import zlib
        assert fight.keeper.left(-(zlib.crc32(b"spear") & 0x7FFFFFFF) - 1) == fight.keeper.most("spear") - 1 == 129
        anim.slot, anim._rush, anim._swing_at = 1, True, now[0]
        fight.blow("spear")
        step(world, 0.45)
        assert man.health == full - 30.0, "0.4 s of running up and 0.1 s more"
        step(world, 0.5)
        assert man.health == full - 66.0, man.health
        anim._rush = False
        world.player.position = (START[0] - 60.0, START[1], START[2])                # 2.5 m
        look_at(fight, man, 120)
        fight.blow("spear")
        step(world, 0.5)
        assert man.health == full - 66.0
    print("the spear: reach, moment, hurt, wear: OK")


def test_a_click_is_a_blow():
    with at_ease(ALTA_BLOWS="1"):
        world, _, anim, now = game("bandit_pistol+@150,0,0,180")
        fight = C.from_env(world, anim)
        man, heard = only(world), []
        assert anim.on_blow == fight.blow
        anim.on_blow = heard.append
        anim.slot = anim.wanted = 0                                                  # bare hands
        anim.feed_input({W.FIRE}, 0, 0)
        anim.feed_input(set(), 0, 0)
        axe = W.WeaponAnimation({1: "axe"}, clock=lambda: 10.0)
        axe.on_blow, axe.slot, axe.wanted, axe._shown_at = heard.append, 1, 1, 0.0
        axe._attack(10.0)
        assert heard == ["fists", "axe"], (heard, axe.ready, axe.held)
    with at_ease(ALTA_BLOWS="0"):
        world, _, anim, now = game("bandit_pistol+@150,0,0,180")
        C.from_env(world, anim)
        assert anim.on_blow is None
    print("a click with bare hands is a blow, with the switch off it is not: OK")


def test_tough_ones_shrug_off_a_part():
    with at_ease(ALTA_TIERS="1"):
        for key, less in (("bandit_pistol_t2", 0.3), ("bandit_carbine_t3", 0.5), ("bandit_bow", 0.0)):
            world, fight, _, _ = game(key + "+@1700,0,0,180")
            assert abs(fight._felt(only(world).number, 100.0) - 100.0 * (1 - less)) < 1e-9, key
        man = only(world)
        look_at(fight, man, 120)
        fight.fire("pistol_single_action")
        step(world, 0.5)
        assert man.health is not None and man.health < fight.full_health(man)
    with at_ease(ALTA_TIERS="0"):
        world, fight, _, _ = game("bandit_carbine_t3+@1700,0,0,180")
        assert fight._felt(only(world).number, 100.0) == 100.0
    print("tier 2 shrugs off 30 percent, tier 3 half, archers nothing: OK")


def test_crouch_lowers_the_shot_eye():
    with at_ease():
        world, fight, _, _ = game()
        assert fight.eye()[2] == START[2] + C.CAMERA_ABOVE_BODY                     # standing, unchanged
        fight.feed_crouch(True)
        assert fight.eye()[2] == START[2] + C.CAMERA_ABOVE_BODY - C.CROUCH_DROP     # P1.7: crouch is CROUCH_DROP lower
        fight.feed_crouch(False)
        assert fight.eye()[2] == START[2] + C.CAMERA_ABOVE_BODY
    print("crouching lowers the shot's eye by CROUCH_DROP, standing is unchanged: OK")


if __name__ == "__main__":
    logging.basicConfig(level=logging.ERROR)
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("all combat tests passed")
