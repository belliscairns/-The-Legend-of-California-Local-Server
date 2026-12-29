"""Small game and birds (ds/world/birds.py, small_game.py: ALTA_SMALL_GAME).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_small_game.py"""
import collections
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.unreal.bitio import BitReader  # noqa: E402
from ds.world import animals as A, birds as B, challenges, events, gathering, habitat, prey as Y, small_game as G, terrain, wildlife  # noqa: E402
from ds.world.life import Life  # noqa: E402
from ds.world.producer import read_movement_entry, read_packed_u32  # noqa: E402
from ds.world.sim import Simulation  # noqa: E402
from test_combat import START, at_ease, game  # noqa: E402
from test_prey import Flat, live  # noqa: E402

ON = {"ALTA_ANIMALS": "wander", "ALTA_COMBAT_ANIMALS": "1", "ALTA_ANIMAL_FLEE": "1", "ALTA_ANIMAL_GROUND": "1", "ALTA_SMALL_GAME": "1"}


def air(*spawns):
    world, fight, _, _ = game(*spawns)
    those = list(world.things.values())
    for t in those:
        bird = t.entity.animal
        bird.heights = bird.ground = Flat()
        bird._settle(t.place, bird.at(1)[1], 1)
    world.reports = 1
    return world, fight, B.Shy(world, fight, random.Random(1)), those


def said(thing, frame):
    """What the message says of it."""
    w = thing.entity.animal.movement(thing.entity, frame, None, True)
    r = BitReader(w.to_bytes(), w.num_bits)
    assert r.read_bit()
    read_packed_u32(r)                                       # since when it is so
    return read_movement_entry([r.read_bit() for _ in range(r.read_bits(8 * (r.read_bit() + 1)))])


def test_off_changes_nothing():
    with at_ease(**{**ON, "ALTA_SMALL_GAME": ""}):
        world, _, _, _ = game("crow_stationary+@2000,0,0,180")
        thing, = world.things.values()
        assert type(thing.entity.animal) is A.Animal and B.from_env(world) is None
    print("off, a bird is what it was: OK")


def test_the_tortoise_has_its_body_only_with_the_switch():
    """Its shape turns it with the ground as well (footing.py): with the switch off not a bit of it may change (fault found by the checker)."""
    c = A.table()["creatures"]["tortoise"]
    for on in ("", "1", ""):
        with at_ease(**{**ON, "ALTA_SMALL_GAME": on}):
            assert ("shape" in A.gait_of(c)) == bool(on) and "run" in A.gait_of(c)
            assert (len(A.body_shape(c)) > 1) == bool(on) and any(b[0] for b in A.body_shape(c)) == bool(on)
    print("the tortoise is hit by its own shape with the switch, and is what it was without: OK")


def test_it_sits_sees_him_and_flies_away():
    for key in ("crow_stationary", "gull_stationary", "eagle_stationary_new", "hawk_stationary", "vulture_stationary", "condor_stationary"):
        with at_ease(**ON):
            world, _, shy, (one,) = air(key + "+@2000,0,0,180")
            bird = one.entity.animal
            here = one.place
            live(world, 0.5)
            assert not bird.flies(world.producer.frame_index) and math.dist(one.place, here) < 1.0
            live(world, 6.0)
            f = world.producer.frame_index
            assert bird.flies(f) and shy.flights == 1, key
            last, frames = bird.pose(bird_start(bird)), range(bird_start(bird), bird_start(bird) + 600)
            for frame in frames:                                 # no jump, and never faster than it can
                now = bird.pose(frame)
                assert math.dist(now[0], last[0]) < 1.6 * bird.moves["speed"] * A.FRAME_SECONDS * 1.5 + 2.0, (key, frame, now, last)
                assert now[0][2] >= last[0][2] - 0.5 and 0.0 <= now[3] < 1.0
                last = now
            assert "TransformLocation" in said(one, f + 1)
            live(world, B.GONE + 1.0)
            assert one.number not in world.things and not shy._faults, key
    print("each kind sits, sees the player, takes off, climbs and is gone: OK")


def bird_start(bird):
    return round(bird.flight.start / A.FRAME_SECONDS) + int(bird.start_frame) + 1


def test_a_flock_goes_together():
    with at_ease(**ON):
        world, _, shy, those = air("crow_flock_member+@2000,0,0,180", "crow_flock_member+@2200,200,0,0", "crow_flock_member+@2300,-100,0,0")
        herd = object()
        for t in those:
            t.entity.animal.herd = herd
        live(world, 7.0)
        assert shy.flights == 3, "two of them look away: they were told"
    print("a flock flies when one of them has seen him: OK")


def test_it_circles_and_leaves():
    for key in ("vulture_kettle", "hawk_kettle", "eagle_kettle", "condor_kettle", "gull_kettle"):
        with at_ease(**ON):
            world, _, shy, (one,) = air(key + "+@2000,0,0,0")
            bird, seen = one.entity.animal, collections.Counter()
            middle, last = bird.home, None
            said(one, 1)
            for frame in range(1, int(290 / A.FRAME_SECONDS), 3):
                place, yaw, clip, share, pitch, roll = bird.pose(frame)
                assert abs(math.dist(place[:2], middle) - 2_000.0) < 1.0 and 1_000.0 <= place[2] - START[2] <= 4_000.0
                if last:
                    assert Y.apart(math.degrees(math.atan2(place[1] - last[1], place[0] - last[0])), yaw) < 5.0, "it looks where it flies"
                    assert abs(math.dist(place[:2], last[:2]) / (3 * A.FRAME_SECONDS) - bird.moves["speed"]) < 5
                last = place
                seen[clip["clip"].rsplit("_", 1)[-1]] += 1
            assert set(seen) == {"Glide", "WingBuffet"}, seen
            live(world, 2.0)
            assert shy.flights == 0, "it notices nobody"
            assert not bird.over(int(305 / A.FRAME_SECONDS)) and bird.over(int(315 / A.FRAME_SECONDS))
    print("one in the air circles, beats its wings now and then, and flies off after five minutes: OK")


def test_shot_out_of_the_air():
    with at_ease(**ON):
        world, fight, shy, (one,) = air("vulture_kettle+@2000,0,0,0")
        bird, f = one.entity.animal, world.producer.frame_index
        balls = fight._animal_balls(one)
        assert len(balls) == len(bird.moves["flies"]) and all(b[1][2] - START[2] > 900 for b in balls)
        middle = [sum(b[1][n] for b in balls) / len(balls) for n in range(3)]
        assert math.dist(middle, bird.pose(f)[0]) < 200
        gun = fight.shot_of("pistol_single_action")
        from ds.world.combat import _unit
        eye = fight.eye()
        head = next(b[1] for b in fight.targets(gun) if b[2][0])
        assert head
        # Straight at where its trunk will be when the bullet is there
        trunk = next(b for b in fight.targets(gun) if b[2][1] and b[2][1][2] > 25)
        t = math.dist(eye, trunk[1]) / gun.speed
        to = [p + v * t for p, v in zip(trunk[1], trunk[3])]
        hit, _ = fight.trace(eye, _unit([a - b for a, b in zip(to, eye)]), gun, fight.targets(gun))
        assert hit and hit.number == one.number, hit
        assert not fight.trace(eye, _unit((to[0] - eye[0], to[1] - eye[1], to[2] - eye[2] + 900.0)), gun, fight.targets(gun))[0]
        told = []
        def hear(what, *a, **facts):
            told.append((what, a, facts))
        events.listen(hear, "kill")
        fight.strike(one.number, 500.0)
        events.forget(hear)
        assert bird.dead and one.number in fight.dead and "vulture_kettle" in repr(told), told
        frame, last = fight._next_frame(), None
        while (frame - bird.drop.frame) * A.FRAME_SECONDS < bird.drop.seconds + 1.0:
            place = bird.pose(frame)[0]
            assert last is None or math.dist(place, last) < 60.0 and place[2] <= last[2] + 6.0, (last, place)
            assert "TransformLocation" in said(one, frame)
            last, frame = place, frame + 1
        assert abs(one.place[2] - START[2]) < 40 and 1.0 < bird.drop.seconds < 6.0, (one.place, bird.drop.seconds)
        same = said(one, frame + 50), one.place
        assert same[1] == one.place and "Vulture_Idle" in bird.pose(frame)[2]["clip"]
    print("one in the air can be hit where it is, falls and lies on the ground: OK")


def test_shot_on_the_ground_and_what_it_gives():
    with at_ease(**ON):
        world, fight, shy, those = air("crow_flock_member+@1500,0,0,0", "gull_stationary+@1500,400,0,0")
        for t in those:
            assert max(b[1][2] for b in fight._animal_balls(t)) - START[2] < 60
            fight.strike(t.number, 500.0)
            assert t.entity.animal.dead and not t.entity.animal.flies(world.producer.frame_index + 5)
        live(world, 2.0)
        assert all(t.number in world.things and abs(t.place[2] - START[2]) < 30 for t in those)
    creatures = gathering.data()["skinning"]["creatures"]
    for key in ("crow_flock_member", "gull_kettle", "hawk_kettle", "vulture_stationary", "condor_kettle", "rabbit_base", "fox_kit_regional_color_variant"):
        dcr = A.table()["creatures"][key]["dcr"].rsplit(".", 1)[-1]
        assert creatures.get(dcr), key
    print("one on the ground falls where it sat; every kind has its own table for the knife: OK")


def test_the_hunter_counts_them():
    c = challenges.Challenges()
    for who, word in (("rabbit_base", "Rabbit"), ("fox_red_regional_color_variant", "Fox"), ("fox_kit_regional_color_variant", "Fox"),
                      ("crow_flock_member", "Bird"), ("gull_kettle", "Bird"), ("vulture_kettle", "Bird"), ("eagle_kettle", "Raptor")):
        types = c.things.of(who)["agent_types"]
        assert word in types and "Critter" in types, (who, types)
    hunter = c.challenges["CRI_Journal_KillAnimals_1"]
    for who in 2 * ["rabbit_base"] + 2 * ["fox_grey_regional_color_variant"] + 2 * ["crow_flock_member"] + 9 * ["gull_kettle"]:
        c.on_event("kill", {"who": who, "kind": "animal", "weapon": "", "head": False})
    assert all(c.counts.get(o.key, 0) >= o.target for o in hunter.objectives), {o.text: c.counts.get(o.key) for o in hunter.objectives}
    print("the first tier of The Hunter is counted to its end: OK")


def test_who_lives_where():
    facts = {"height": 500.0, "slope": 2.0, "tier": 1, "biome": frozenset(), "waterside": "", "night": False}

    def score(kind, **more):
        return habitat.fit(kind, {**facts, **more}).score
    assert score("gull", zone="klamath") == 0 and score("gull", waterside="sea") == 1 and score("gull", waterside="sea", night=True) == 0
    assert score("crow") == 1 and score("crow", night=True) == 1 and score("crow", waterside="sea") == 0
    assert score("vulture") == 1 and score("vulture", night=True) == 0
    assert score("hawk", zone="klamath") == 0 and score("hawk", zone="mojave_desert") == 1
    assert score("eagle", zone="klamath") == 1 and score("eagle", zone="mojave_desert") == 0
    assert G.fox_of({"zone": "mojave_desert", "biome": {"forest"}}).startswith("fox_kit")
    assert G.fox_of({"zone": "klamath", "biome": {"forest"}}).startswith("fox_grey") and G.fox_of({"zone": "klamath"}).startswith("fox_red")
    print("each kind where and when the game has it: OK")


def by_day():
    """A world at the start place, and its small game."""
    world = Simulation()
    world.start = (-281_000.0, -90_000.0, 1_000.0)
    world.day_shift = next(s for s in range(0, 3_600, 60) if not habitat.sky(s).night)
    world.spawn_player()
    return world, G.SmallGame(Life(world), terrain.land(), world.start)


def test_the_circles_of_one_kettle_overlap():
    """READ DR_BirdKettleSpawn 9 and 10: every bird is born 10 to 20 m from the spawner on both axes, not from the bird before it."""
    if terrain.land() is None:
        print("no height map here: SKIPPED")
        return
    with at_ease(**ON):
        _, game = by_day()
        several = 0
        for _ in range(200):
            born = game.in_the_air(-281_000.0, -90_000.0, 1.0)
            several += len(born) > 1
            for one in born if len(born) > 1 else ():
                assert all(1_000.0 <= p - q <= 2_000.0 for p, q in zip(one.mover.home, (-281_000.0, -90_000.0))), one.mover.home
        assert several > 20
    print("birds that circle together do it over one place: OK")


def test_without_their_clips_there_are_no_birds():
    if terrain.land() is None:
        print("no height map here: SKIPPED")
        return
    file, moves = B.MOVES_FILE, B._moves
    B.MOVES_FILE, B._moves = file.with_name("nowhere.json"), None
    try:
        with at_ease(**ON):
            _, game = by_day()
            assert set(game._made) == {"rabbit_base", "tortoise", "raccoon", *(f"fox_{c}_regional_color_variant" for c in ("red", "grey", "kit"))}
            assert not game.in_the_air(-281_000.0, -90_000.0, 1.0)
    finally:
        B.MOVES_FILE, B._moves = file, moves
    print("without data/bird_moves.json only the others live there, no bird stands about like a post: OK")


def test_they_live_in_the_world():
    if terrain.land() is None:
        print("no height map here: SKIPPED")
        return
    with at_ease(**{**ON, "ALTA_WILDLIFE": "1"}):
        for night in (False, True):
            world = Simulation()
            world.start = (-281_000.0, -90_000.0, 1_000.0)
            world.day_shift = next(s for s in range(0, 3_600, 60) if habitat.sky(s).night == night)
            world.spawn_player()
            text = wildlife.settle(world, "1")
            assert "groups of small game" in text and "birds in the air" in text, text
            life, kinds = world.life, collections.Counter()
            for n in range(400):
                world.clock += 0.25
                life.step()
                ours = [r for m in life.managers if isinstance(m, G.Groups) for r in m.members]
                assert len({r.mover.herd for r in ours}) <= G.GROUPS + G.SKY
            for r in ours:
                kinds[r.spawn.recipe] += 1
                place = r.where(world.clock)[0]
                assert place[2] >= -1.0
            assert ours and (night or any("kettle" in k for k in kinds)), kinds
            assert not night or not any("gull" in k or "kettle" in k or "vulture" in k for k in kinds), kinds
    print("they come by themselves, by day and by night, and stay few: OK")


def main():
    failed = 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
            except Exception:  # noqa: BLE001
                import traceback
                failed += 1
                traceback.print_exc()
                print("FAIL", name)
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
