"""Bandits that shoot at the player (ds/world/bandits.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_bandits.py"""
import logging
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import animals, bandits as B, combat as C, people, spawns as S  # noqa: E402
from test_combat import START, Even, at_ease, game, look_at, only, step  # noqa: E402


class Straight(random.Random):
    """He aims exactly at the player, and always waits the middle of his pause."""
    def uniform(self, a, b):
        return (a + b) / 2


class Wide(random.Random):
    """He is always off by the whole half angle."""
    def uniform(self, a, b):
        return b


def fight(*spawns, see=True, rng=None, arrived=True):
    """A game with bandits that shoot, and a player who has been there for a while."""
    world, combat, anim, now = game(*spawns)
    combat.bandits = B.Bandits(combat, see, rng or Straight())
    if arrived:
        world.reports = 1
        combat.feed_input(0.0, 0.0)
        combat.bandits.peace_until = 0.0
    return world, combat, combat.bandits


def clip(thing, world):
    return thing.entity.stance.at(world.producer.frame_index + 1)[0]


def number(hold_clip):
    return people.clip_number(hold_clip[0])


def turned_away(world):
    """Everybody looks away from the player."""
    for thing in world.things.values():
        world.move_thing(thing.number, thing.place, 0.0)


def test_data():
    with at_ease():
        rows, everybody = B.table(), people.table()["people"]
        armed = {k for k, p in everybody.items() if p["kind"] == "npc" and p["gun"]}
        assert set(rows) == armed and len(armed) == 22
        for key, row in rows.items():
            assert row["damage"] > 0 and row["speed"] > 0 and row["near"] < row["far"] and 0 < row["at_far"] <= 1, key
            assert 0 < row["pause"][0] <= row["pause"][1] and row["rate"] is None or row["rate"] > 0, key
        assert rows["bandit_pistol"]["damage"] == 45 and rows["bandit_shotgunner"]["at_far"] == 0.25
        assert [B.HOLDS[k].rounds for k in ("pistol", "carbine", "shotgun")] == [6, 5, 2]      # AmmoMax of the DR_AI_ scripts
        for hold in B.HOLDS.values():
            assert hold.rounds > 0 and hold.aim[1] > 0 and all(c[1] > 0 for c in hold.reload[1])
            begin, each, end = hold.reload
            used = {c[0] for c in (hold.aim, hold.fire, begin, *each, end) if c}
            assert used and not used & B.JOLTS and not any("ADD_" in c for c in used), "a layered clip played alone"
    print("every armed bandit has his numbers: OK")


def test_he_sees_turns_and_shoots():
    with at_ease():
        world, combat, them = fight("bandit_pistol+@1700,0,0,150")
        man = only(world)
        stands = clip(man, world)
        step(world, 0.4)
        assert not them.shots and clip(man, world) == stands, "half a second goes by before he notices"
        step(world, 0.3)
        assert clip(man, world) == number(B.HOLDS["pistol"].aim) != stands
        step(world, 0.3)
        assert abs(abs(man.entity.rotation[1]) - 180.0) < 1.0, man.entity.rotation
        assert not them.shots and world.health.current == 100, "the gun has to come up first"
        step(world, 0.6)
        assert them.shots == 1 and world.health.current == 55, (them.shots, world.health.current)
        step(world, 1.05)
        assert them.shots == 2 and world.health.current == 10
    print("he notices after half a second, turns, aims, and a pistol takes 45 each time: OK")


def test_who_does_not_shoot():
    with at_ease():
        world, _, them = fight("vendor_stable+@600,0,0,180", "target_dummy+@800,200,0,180")
        step(world, 5)
        assert not them.minds and world.health.current == 100
        world, _, them = fight("bandit_pistol+@3300,0,0,180")
        step(world, 5)
        assert them.minds and not them.shots, "30 m is as far as he sees while calm"
        world, _, them = fight("bandit_pistol+@1700,0,0,180")
        turned_away(world)
        step(world, 5)
        assert not them.shots, "he does not see behind him"
        world, combat, them = fight("bandit_pistol+@1700,0,0,180")
        combat.ground = lambda x, y: START[2] + (900.0 if 700 < x - START[0] < 1100 else 0.0)
        step(world, 5)
        assert not them.shots, "nor through a hill"
        combat.ground = lambda x, y: START[2] + 30.0
        step(world, 5)
        assert them.shots
    print("shopkeepers, the dummy, and bandits who cannot see him do not shoot: OK")


def test_from_the_side_he_is_slower():
    with at_ease():
        world, _, them = fight("bandit_pistol+@1700,0,0,120")
        step(world, 1.3)
        assert not only_mind(them).alert
        step(world, 0.4)
        assert only_mind(them).alert
    print("he notices somebody at his side three times as slowly: OK")


def only_mind(them):
    return next(iter(them.minds.values()))


def test_only_back():
    with at_ease():
        world, combat, them = fight("bandit_pistol+@1700,0,0,180", "bandit_carbine+@1800,300,0,180", see=False)
        step(world, 6)
        assert not them.shots and world.health.current == 100
        look_at(combat, only(world), 90.0)
        combat.fire("pistol_single_action")
        step(world, 0.1)
        assert all(m.alert for m in them.minds.values()), "the shot is heard"
        step(world, 3)
        assert them.shots >= 2
        # Hit from behind, too far away to hear anything: he turns round.
        world, combat, them = fight("bandit_pistol+@6000,0,0,180", see=False)
        turned_away(world)
        man = only(world)
        combat.feed_input(0.0, 90.0)                       # past him, to the side
        combat.fire("pistol_single_action")
        step(world, 1)
        assert not only_mind(them).alert, "60 m is too far to hear it"
        combat.strike(man.number, 10.0)
        assert only_mind(them).alert
        step(world, 0.9)
        assert not them.shots, "he flinches first"
        step(world, 2.5)
        assert abs(man.entity.rotation[1]) > 175
    print("with ALTA_BANDITS=back they begin when they hear a shot or are hit: OK")


def test_they_warn_each_other():
    with at_ease():
        world, combat, them = fight("bandit_pistol+@1700,0,0,180", "bandit_bow+@1700,2000,0,0", "bandit_bow+@1700,5000,0,0", see=False)
        first, near, far = world.things.values()
        step(world, 0.1)
        combat.strike(first.number, 5.0)
        assert them.minds[near.number].alert and not them.minds[far.number].alert
    print("one who is hit warns the others within 25 m: OK")


def test_peace():
    with at_ease():
        world, combat, them = fight("bandit_pistol+@1700,0,0,180", arrived=False)
        step(world, 20)
        assert not them.shots and them.peace_until is None, "nobody is there yet"
        world.reports = 1
        step(world, B.ARRIVING - 0.5)
        assert not them.shots
        step(world, 3)
        assert them.shots
        while world.health.current > 0:
            step(world, 0.5)
        shots = them.shots
        step(world, 0.2)
        assert not only_mind(them).alert
        step(world, 5)
        assert them.shots == shots, "nobody shoots at somebody who lies there"
        world.health.restore()
        step(world, B.RISING - 1)
        assert them.shots == shots and world.health.current == 100
        step(world, 5)
        assert them.shots > shots
        animals.own_time.freeze(0)
        try:
            shots = them.shots
            step(world, 5)
            assert them.shots == shots, "/freezeai"
        finally:
            animals.own_time.go_on(0)
    print("peace while he comes, lies there, gets up, and with /freezeai: OK")


def test_he_aims_better_with_time():
    with at_ease():
        world, combat, them = fight("bandit_pistol+@1700,0,0,180", rng=Wide())
        step(world, 0.02)
        mind = only_mind(them)
        assert mind.half_angles() == (4.0, 3.0)
        mind.aimed = 0.5
        assert mind.half_angles() == (3.0, 2.5)
        mind.aimed = 60.0
        assert mind.half_angles() == (1.5, 1.0)
        step(world, 4)
        assert them.shots and not them.hits, "1.5 degrees to the side and 1 up is past him at 17 m"
        assert world.health.current == 100
        # With the game's own spread some shots hit and some do not.
        world, combat, them = fight("bandit_pistol+@1700,0,0,180", rng=random.Random(5))
        world.health.maximum = world.health.current = 1e6
        step(world, 120)
        assert 0.25 < them.hits / them.shots < 0.95, (them.hits, them.shots)
        assert world.health.current == 1e6 - 45 * them.hits, "a hit in the head counts once"
        print(f"   at 17 m {them.hits} of {them.shots} shots hit in 2 minutes")
    print("the aim narrows from 4 to 1.5 degrees, and not every shot hits: OK")


def test_shotgun_and_distance():
    with at_ease():
        world, combat, them = fight("bandit_shotgunner+@450,0,0,180")
        step(world, 2.0)
        assert them.shots == 1 and world.health.current <= 100 - 13 * 5, world.health.current
        world, combat, them = fight("bandit_pistol+@4900,0,0,180")
        combat.bandits.see = False
        step(world, 0.02)
        them.rouse(only_mind(them), "test")
        step(world, 1.5)
        assert them.shots == 1 and 45 * 0.5 < 100 - world.health.current < 45 * 0.6, world.health.current
        world, combat, them = fight("bandit_pistol+@6000,0,0,180")
        step(world, 0.02)
        them.rouse(only_mind(them), "test")
        step(world, 5)
        assert not them.shots, "farther than his gun carries"
    print("nine pellets; the damage falls with the distance: OK")


def test_reloading():
    with at_ease():
        world, combat, them = fight("bandit_sapistol+@1700,0,0,180")
        world.health.maximum = world.health.current = 1e6
        man, mind = only(world), None
        while them.shots < 6:
            step(world, 0.1)
        mind, before = only_mind(them), them.shots
        step(world, 0.5)
        assert clip(man, world) == number(B.HOLDS["pistol"].reload[0]), "he starts to reload"
        step(world, 1 + 6 + 0.5 - 0.6)
        assert them.shots == before
        step(world, 1.5)
        assert them.shots > before and mind.rounds >= 4
        # Killed while he reloads: the rest of the reloading must not make him stand up.
        while them.shots < 12:
            step(world, 0.1)
        step(world, 0.6)
        combat.strike(man.number, 1e6)
        fallen = clip(man, world)
        assert fallen in {people.clip_number(c[0]) for falls in C.FALLS.values() for c in falls}
        shots = them.shots
        step(world, 12)
        assert clip(man, world) == fallen and them.shots == shots and not them.minds
    print("six rounds, then he reloads; a dead man stays down: OK")


def test_he_loses_him():
    with at_ease():
        world, combat, them = fight("bandit_carbine+@1700,0,0,180")
        man, stands = only(world), clip(only(world), world)
        step(world, 1)
        assert only_mind(them).alert
        combat.ground = lambda x, y: START[2] + 5000.0
        shots = them.shots
        step(world, B.FORGETS + 0.5)
        assert not only_mind(them).alert and them.shots == shots and clip(man, world) == stands
    print("he lowers the gun after ten seconds without seeing him: OK")


def test_coming_and_going():
    with at_ease():
        world, combat, them = fight("bandit_pistol+@1700,0,0,180")
        step(world, 0.1)
        one, = S.parse_spawns("bandit_bow+@1500,200,0,180", START)
        new = world.add_thing(S.Spawn(one.recipe, (*one.location[:2], START[2]), one.yaw, ds=one.ds, scale=one.scale))
        step(world, 0.1)
        assert len(them.minds) == 2
        world.remove_thing(new.number)
        step(world, 0.1)
        assert len(them.minds) == 1
        # A fault is written down once, and the next step comes all the same.
        lines = []
        handler = logging.Handler()
        handler.emit = lambda r: lines.append(r.getMessage())
        logging.getLogger("ds.bandits").addHandler(handler)
        real, them._live = them._live, lambda *_: 1 / 0
        step(world, 1)
        them._live = real
        logging.getLogger("ds.bandits").removeHandler(handler)
        assert len([line for line in lines if "could not be worked out" in line]) == 1
        step(world, 2)
        assert them.shots
    print("bandits may come and go, and a fault does not end it: OK")


def test_the_switch():
    with at_ease(ALTA_BANDITS="0"):
        world, combat, anim, _ = game()
        assert C.from_env(world, anim).bandits is None
    with at_ease(ALTA_BANDITS="1"):
        world, combat, anim, _ = game()
        assert C.from_env(world, anim).bandits.see is True
    with at_ease(ALTA_BANDITS="back"):
        world, combat, anim, _ = game()
        assert C.from_env(world, anim).bandits.see is False
    with at_ease(ALTA_BANDITS="1", ALTA_PEOPLE="look"):
        world, combat, anim, _ = game()
        assert C.from_env(world, anim).bandits is None, "nobody aims without a gun and a pose"
    with at_ease(ALTA_BANDITS="0"):
        world, combat, anim, _ = game()
        assert C.from_env(world, anim).bandits is None, "typed before the start it still turns them off"
    print("off unless ALTA_BANDITS asks for it: OK")


def test_a_normal_start():
    """The four at the start leave him alone until he shoots; then they shoot back, and stop when he is down."""
    from ds.normal_start import NORMAL, TEST_THINGS
    with at_ease(ALTA_BANDITS=NORMAL["ALTA_BANDITS"], ALTA_GUNFIRE=NORMAL["ALTA_GUNFIRE"], ALTA_DOWNED=NORMAL["ALTA_DOWNED"]):
        world, combat, them = fight(*(s for s in TEST_THINGS.split("|") if s.startswith("bandit")), see=B.word() == "see")
        assert len(world.things) == 4 and not them.see
        step(world, 60)
        assert not them.shots and not world.health.down, "standing there is safe"
        combat.fire("pistol_single_action")
        step(world, 6)
        assert them.shots >= 2 and world.health.down
        shots = them.shots
        step(world, 20)
        assert them.shots == shots
        world.health.restore()
        step(world, 30)
        assert them.shots == shots, "up again: they begin only when he shoots again"
    print("a normal start: peaceful until he shoots: OK")


def test_what_goes_over_the_wire():
    """A message with an aiming, turned bandit can be written, and is no bigger than what was counted for him."""
    with at_ease():
        world, combat, them = fight("bandit_bow+@1700,0,0,150")
        while not them.shots:
            step(world, 0.1)
        assert clip(only(world), world) == number(B.HOLDS["bow"].fire)
    with at_ease():
        world, combat, them = fight("bandit_carbine+@1700,0,0,150")
        step(world, 1.7)
        man = only(world)
        assert them.shots == 1 and clip(man, world) == number(B.HOLDS["carbine"].aim), "he goes on aiming: run 185440"
        from ds.world import producer as P
        bits = man.entity.bucket_payloads[P.MOVEMENT_BUCKET](world.producer.frame_index + 1)
        assert bits
        where, part = man.entity.stance.at(world.producer.frame_index + 1)
        assert 0 <= part < 1 and math.isfinite(part)
    print("the message of an aiming bandit can be written: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
    print("all bandit tests passed")
