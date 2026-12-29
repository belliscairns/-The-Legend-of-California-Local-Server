"""The game's own hit volumes as an animal's body for a shot (animals.hit_shape, combat._animal_balls), and what a [SHOT] line says.
The owner's note 76 of 28 December 2026: "hit box of elk with pistol seemed to be off"; the server's own log, S6: six misses by "0.0 m".
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_animal_hits.py"""
import json
import logging
import math
import os
import random
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import animals as A, combat as C, spawns as S           # noqa: E402
from tests.support import run                                         # noqa: E402
from tests.test_combat import at_ease, game, look_at, only            # noqa: E402

ELK = "elk_cow_tier2+@1700,0,0,90"                      # the one of the note; she stands across his view, her head to his left (+y)
ON = {"ALTA_ANIMALS": "pose", "ALTA_COMBAT_ANIMALS": "1"}
# READ in the game's HV_* files (emulator_out/swarm18/animals/make_animal_hits.py prints them): the thickest capsule of each
THICKEST = {"elk_cow_tier2": ("HV_Elk", 16, 43.3), "deer_doe_tier1": ("HV_Deer", 15, 30.5), "boar_tier1": ("HV_Boar", 8, 30.5), "rabbit_base": ("HV_Rabbit", 8, 14.3),
            "fox_red_regional_color_variant": ("HV_Fox", 10, 22.8), "horse": ("HV_Horse", 12, 39.0), "wolf_tier1": ("HV_Wolf", 15, 28.4)}


class Lines(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())

    def __enter__(self):
        self.before = C.log.level
        C.log.addHandler(self)
        C.log.setLevel(logging.INFO)
        return self.lines

    def __exit__(self, *_):
        C.log.removeHandler(self)
        C.log.setLevel(self.before)


def trace(fight, shot=None):
    shot = shot or C.SHOTS["rifle_lever_action"]
    return fight.trace(fight.eye(), C.facing(fight.pitch, fight.yaw), shot, fight.targets(shot))


def test_the_file_holds_the_games_volumes():
    creatures, file = A.table()["creatures"], json.loads(A.HITS_FILE.read_text(encoding="utf-8"))
    for key, (hv, capsules, thickest) in THICKEST.items():
        c = creatures[key]
        row = file["horse" if A.body_of(c) == "horse" else c["graph"]]
        assert row["hv"] == hv and len(row["parts"]) == capsules, (key, row["hv"], len(row["parts"]))
        assert abs(max(r for _, r in row["parts"]) - thickest) < 0.06 and sum(head for head, _ in row["parts"]) == 1, key
        for clip, moments in row["clips"].items():
            assert len(moments) in (1, 5, 9) and all(len(m) == capsules and all(len(ends) == 6 for ends in m) for m in moments), (key, clip)
        shape = A.hit_shape(c)
        assert shape and shape[0][0] and not any(b[0] for b in shape[sum(b[0] for b in shape):]), "the head comes first"
        assert abs(max(b[4] for b in shape) - thickest) < 0.06, key
        low, high = min(b[3] - b[4] for b in shape), max(b[3] + b[4] for b in shape)
        assert -25.0 < low < 12.0 and high > 2 * thickest, (key, low, high)          # it stands on the ground
    # no clip carries the body away from the place the server has it at (one of the rabbit's does in the game's file: left out, not guessed)
    for graph, row in file.items():
        trunk = max(range(len(row["parts"])), key=lambda i: row["parts"][i][1])
        for clip, moments in row["clips"].items():
            middles = [[(m[trunk][k] + m[trunk][k + 3]) / 2 for k in range(2)] for m in moments]
            assert max(math.dist(p, middles[0]) for p in middles) <= 150.0, (graph, clip)
    rabbit = creatures["rabbit_base"]
    gait = A.gait_of(rabbit)
    assert "CLP_WILD_Rabbit_Gallop_Start_R_180" not in file[rabbit["graph"]]["clips"] and "CLP_WILD_Rabbit_Gallop_Start_L_180" in file[rabbit["graph"]]["clips"]
    assert A.hit_shape(rabbit, gait["start"]["180"], 0.7) == A.hit_shape(rabbit, gait["idle"], 0.7), "that one start: the standing body"
    print("the file has the capsules of the game's HV files, and every kind stands on the ground in them: OK")


def test_a_capsule_is_a_chain_of_balls_without_a_gap():
    c = A.table()["creatures"]["elk_cow_tier2"]
    shape = A.hit_shape(c)
    row = A.table()["hits"][c["graph"]]
    idle = row["clips"]["CLP_WILD_Elk_Idle_A"][0]
    assert len(shape) > len(idle)
    for (head, radius), ends in zip(row["parts"], idle):
        mine = [b for b in shape if b[4] == radius and b[0] == bool(head)]
        on = [b for b in mine if abs(math.dist(b[1:4], ends[:3]) + math.dist(b[1:4], ends[3:]) - math.dist(ends[:3], ends[3:])) < 1e-6]
        assert any(math.dist(b[1:4], ends[:3]) < 1e-6 for b in on) and any(math.dist(b[1:4], ends[3:]) < 1e-6 for b in on), "both ends"
        gaps = sorted(math.dist(b[1:4], ends[:3]) for b in on)
        widest = max(q - p for p, q in zip(gaps, gaps[1:]))
        dent = radius - math.sqrt(radius * radius - widest * widest / 4)          # how much thinner the chain is between two balls
        assert widest <= radius + 1e-6 and dent <= A.DENT + 1e-6, (radius, widest, dent)
    assert len(shape) < 80, len(shape)
    print(f"each capsule is balls from end to end, its side nowhere more than {A.DENT} units thinner than the game's ({len(shape)} balls for an elk): OK")


def test_a_bullet_over_the_row_of_balls_meets_the_games_trunk():
    """MEASURED 28 December: nine pistol shots at a running elk cow, eight "nobody hit" by 0.1 to 0.3 m. READ: the trunk of HV_Elk is two
    capsules of radius 42.8 and 43.3 about 130 above the ground; the row of balls was 25.4 thick at 111."""
    with at_ease(**ON):
        world, fight, _, _ = game(ELK)
        elk = only(world)
        world.producer.produce_frame_bits(5)
        parts = fight.targets()
        assert abs(max(box[2] for _, _, boxes, *_ in parts for box in boxes if box) - 43.3 * elk.entity.animal.size) < 0.06
        assert all(foot[2] == elk.place[2] for _, foot, *_ in parts), "under each part is the ground she stands on (trampling.py asks)"
        assert parts[0][2][0] is not None and parts[-1][2][0] is None, "the head first"
        look_at(fight, elk, 160.0)                             # 23 above the old tube's top, 30 from the middle of the game's trunk
        hit, _ = trace(fight)
        assert hit and hit.number == elk.number and not hit.head and abs(hit.radius - 43.0) < 0.6 and 1_600 < hit.far < 1_760, hit
        look_at(fight, elk, 60.0)                              # under her belly, between the legs: past her as before
        hit, miss = trace(fight)
        assert hit is None and miss and miss[1] == elk.number and 15.0 < miss[0] < 35.0, (hit, miss)
        look_at(fight, elk, 30.0, right=56.0)                  # a fore leg, where the clip has it (READ: lowerarm, radius 13 and 14)
        assert trace(fight)[0]
        look_at(fight, elk, 162.0, right=88.0)                 # the neck (READ: neck_03, radius 27.3)
        hit, _ = trace(fight)
        assert hit and not hit.head, hit
        look_at(fight, elk, 196.0, right=118.0)                # the head (READ: radius 23.4, the only volume named "head")
        hit, _ = trace(fight)
        assert hit and hit.head and hit.damage == 2 * C.SHOTS["rifle_lever_action"].damage, hit
        look_at(fight, elk, 250.0, right=118.0)                # over her head
        assert trace(fight)[0] is None
        os.environ["ALTA_ANIMAL_HITS"] = "0"                   # the row of balls again
        try:
            look_at(fight, elk, 160.0)
            assert trace(fight)[0] is None, "as until 28 December"
            assert max(box[2] for _, _, boxes, *_ in fight.targets() for box in boxes if box) < 30.0
        finally:
            del os.environ["ALTA_ANIMAL_HITS"]
    print("a shot 23 cm over the old trunk of an elk meets the game's; legs, neck and head are where the clip has them: OK")


def test_a_small_one_and_a_doe_have_their_size():
    with at_ease(**ON):
        for spawn, thickest in (("doe+@1700,0,0,90", 30.5), ("rabbit_base+@900,0,0,90", 14.3)):
            world, fight, _, _ = game(spawn)
            one = only(world)
            world.producer.produce_frame_bits(5)
            size = one.entity.animal.size
            assert abs(max(box[2] for _, _, boxes, *_ in fight.targets() for box in boxes if box) - thickest * size) < 0.06, spawn
            look_at(fight, one, 300.0)
            assert trace(fight)[0] is None
    print("a doe and a rabbit are as thick as the game's volumes times their size: OK")


def test_the_body_is_where_the_clip_has_it_and_turns_with_the_animal():
    c = A.table()["creatures"]["elk_cow_tier2"]
    gait = A.gait_of(c)
    head = lambda clip, share: next(b for b in A.hit_shape(c, clip, share) if b[0])
    assert head(gait["eat"], 0.5)[3] < head(gait["idle"], 0.5)[3] - 60.0, "one that eats has its head down"
    a, b = head(gait["run"], 0.2), head(gait["run"], 0.55)
    assert abs(a[3] - b[3]) > 10.0, "in a gallop the head goes up and down with the clip"
    assert A.hit_shape(c, gait["fall"], 0.5) == A.hit_shape(c, gait["idle"], 0.5), "a clip the file has not counts as standing"
    between = head(gait["run"], 0.25 + 0.125 / 2)
    one, two = head(gait["run"], 0.25), head(gait["run"], 0.375)
    assert all(abs(m - (p + q) / 2) < 1e-6 for m, p, q in zip(between[1:4], one[1:4], two[1:4])), "between two moments: half way"
    with at_ease(**ON):
        for yaw, want in ((90.0, (0.0, 1.0)), (0.0, (1.0, 0.0)), (180.0, (-1.0, 0.0))):
            world, fight, _, _ = game(f"elk_cow_tier2+@1700,0,0,{yaw:.0f}")
            elk = only(world)
            world.producer.produce_frame_bits(5)
            foot = fight.targets()[0][1]                       # under the head
            ahead = math.hypot(foot[0] - elk.place[0], foot[1] - elk.place[1])
            assert ahead > 80.0 and math.dist(((foot[0] - elk.place[0]) / ahead, (foot[1] - elk.place[1]) / ahead), want) < 0.02, (yaw, foot)
    print("the volumes follow the clip, the moment in it and the way the animal faces: OK")


def test_on_a_slope_the_volumes_tilt_with_the_body():
    """ALTA_ANIMAL_GROUND=1 (the owner plays with it): the body is drawn with all four feet on the ground, nose up on a rise. The volumes
    hang on its bones, so they turn with it; and with ALTA_HEAD_FAIR=1 (his too) the head is still the head."""
    from ds.world import footing
    from tests.test_combat import START

    class Slope:
        def __call__(self, x, y):
            return START[2] + 0.2 * (y - START[1])           # it rises the way she looks

        def distance(self, x, y):
            return 0.0
    heads = {}
    for ground in ("", "1"):
        with at_ease(**ON, ALTA_ANIMAL_GROUND=ground, ALTA_HEAD_FAIR="1"):
            world, fight, _, _ = game(ELK)
            elk = only(world)
            a = elk.entity.animal
            a.heights = a.ground = Slope()
            world.producer.produce_frame_bits(5)
            place, yaw, clip, share = a.at(world.producer.frame_index)
            # the ball at the tip of her head (the other end of that capsule lies inside the neck's: there the neck is met first)
            number, foot, (box, _), _ = max((t for t in fight.targets() if t[2][0]), key=lambda t: math.dist(t[1][:2], elk.place[:2]))
            if ground:
                place, turn = footing.stand(a, place[0], place[1], yaw)
                assert 10.5 < turn[0] < 12.0 and abs(turn[2]) < 0.5, turn      # a rise of 0.2: 11.3 degrees nose up
            heads[ground] = (foot[0] - place[0], foot[1] - place[1], box[0])
            x, y, z = foot[0], foot[1], foot[2] + box[0]
            for _ in range(3):
                e = fight.eye()
                fight.feed_input(math.degrees(math.atan2(z - e[2], math.dist(e[:2], (x, y)))), math.degrees(math.atan2(y - e[1], x - e[0])))
            hit, _ = trace(fight)
            assert hit and hit.head and hit.number == number, (ground, hit)
            fight.feed_input(fight.pitch + 2.6, fight.yaw)             # 75 cm higher at 17 m: over her
            assert trace(fight)[0] is None, ground
    (_, flat_ahead, flat_up), (_, ahead, up) = heads[""], heads["1"]
    tilt = math.atan(0.2)
    assert abs(ahead - (flat_ahead * math.cos(tilt) - flat_up * math.sin(tilt))) < 1.5, (heads, "nose up: the head comes back")
    assert abs(up - (flat_ahead * math.sin(tilt) + flat_up * math.cos(tilt))) < 1.5, heads
    print("on a slope the volumes are tilted as the body is drawn, and a shot at the head is a head shot there: OK")


def head_on(kind, clip, share, far=1_000):
    """[(how far beside the middle of its head in the head's radius, did it count for the head)] of aims at the head of one that looks at him."""
    world, fight, _, _ = game(f"{kind}+@{far},0,0,180")
    world.producer.produce_frame_bits(5)
    mover = only(world).entity.animal
    gait, real = A.gait_of(A.creature_of(S.RECIPES[only(world).key])), type(mover).at
    mover.at = lambda frame: (*real(mover, frame)[:2], gait[clip], share)
    shot, eye = C.SHOTS["rifle_lever_action"], fight.eye()
    targets = fight.targets(shot)
    balls = [(foot[0], foot[1], foot[2] + boxes[0][0], boxes[0][2]) for _, foot, boxes, *_ in targets if boxes[0]]
    middle, radius, out = [sum(b[k] for b in balls) / len(balls) for k in range(3)], balls[0][3], []
    for i in range(-4, 5):
        for j in range(-4, 5):
            if i * i + j * j <= 16:
                y, z = middle[1] + radius * i / 5, middle[2] + radius * j / 5
                drop = C.GRAVITY * (math.dist((middle[0], y, z), eye) / shot.speed) ** 2 / 2
                hit, _ = fight.trace(eye, C._unit((middle[0] - eye[0], y - eye[1], z - eye[2] + drop)), shot, targets)
                assert hit, (kind, clip, share, i, j)
                out.append((math.hypot(i, j) / 5, hit.head))
    return out


def test_a_shot_at_the_head_of_one_that_comes_at_him_is_a_head_shot():
    """ALTA_HEAD_FAIR=1, as the owner plays. MEASURED in the review of 28 December: with the game's thick trunk behind the head that rule
    made body hits of shots at the exact middle of a boar's and a bear's head."""
    with at_ease(**ON, ALTA_HEAD_FAIR="1"):
        for kind in ("boar_tier1", "bear_tier2", "wolf_tier1", "elk_cow_tier2"):
            for clip, share in (("idle", 0.0), ("run", 0.0), ("run", 0.25), ("run", 0.5), ("run", 0.75)):
                aims = head_on(kind, clip, share)
                # the head is a chain of balls: between two of them its rim begins a little farther in
                assert all(head for beside, head in aims if beside <= 0.7), (kind, clip, share, [b for b, head in aims if not head])
                assert sum(head for _, head in aims) >= 0.9 * len(aims), (kind, clip, share)
        # and the rule is still there: at the rim of the head, with the shoulder behind it, and beside the head it is a body hit
        world, fight, _, _ = game("boar_tier1+@1000,0,0,180")
        boar = only(world)
        world.producer.produce_frame_bits(5)
        size, balls = boar.entity.animal.size, [b for b in A.hit_shape(A.creature_of(S.RECIPES[boar.key])) if b[0]]
        _, _, _, high, radius = max(balls, key=lambda b: b[3])
        got = {}
        for part in (0.5, 0.93, 1.3):
            look_at(fight, boar, high * size, right=radius * size * part)
            got[part] = trace(fight)[0].head
        assert got == {0.5: True, 0.93: False, 1.3: False}, got
        os.environ["ALTA_HEAD_FAIR"] = "0"
        look_at(fight, boar, high * size, right=radius * size * 0.93)
        assert trace(fight)[0].head, "without the switch: the first volume on the way, as in the game"
    print("the head of one that looks at him, standing and at a gallop, is the head; its rim before the shoulder is the body: OK")


def test_who_has_no_volumes_keeps_the_balls():
    creatures = A.table()["creatures"]
    bird = next(c for c in creatures.values() if c.get("graph") and "Bird" in str(c.get("graph")))
    assert A.hit_shape(bird) is None and A.hit_shape(None) is None
    other = dict(creatures["elk_cow_tier2"], hit_volumes="/Game/Somewhere/HV_Other.HV_Other")
    assert A.hit_shape(other) is None, "another HV file than the one that was read: not guessed"
    with at_ease(**ON):
        world, fight, _, _ = game(ELK)
        world.producer.produce_frame_bits(5)
        new = fight.targets()
        os.environ["ALTA_ANIMAL_HITS"] = "0"
        try:
            assert A.hit_shape(creatures["elk_cow_tier2"]) is None
            old = fight.targets()
        finally:
            del os.environ["ALTA_ANIMAL_HITS"]
        shape = A.body_shape(creatures["elk_cow_tier2"], A.gait_of(creatures["elk_cow_tier2"])["idle"])
        assert len(old) == len(shape) < len(new)
    print("a kind without volumes, and ALTA_ANIMAL_HITS=0, is the row of balls as before: OK")


def test_many_animals_do_not_hold_the_server_up():
    with at_ease(**ON):
        world, fight, _, _ = game(*[f"elk_cow_tier2+@{1500 + 300 * (n % 8)},{400 * (n // 8) - 800},0,90" for n in range(40)])
        world.producer.produce_frame_bits(5)
        fight.targets()
        began = time.perf_counter()
        for _ in range(5):
            parts = fight.targets()
        took = (time.perf_counter() - began) / 5
        look_at(fight, only(world), 150.0)
        began = time.perf_counter()
        hit, _ = trace(fight)
        shot = time.perf_counter() - began
        print(f"  40 elk: {len(parts)} parts in {took * 1000:.1f} ms, one bullet through them in {shot * 1000:.1f} ms")
        assert hit and took < 0.25 and shot < 0.25, (took, shot)
    print("forty elk at once are no load: OK")


def test_the_quick_ways_change_nothing():
    """The pellets of one shot share one sorting of the targets, and an animal that is as a whole farther from the bullet than the
    nearest miss so far is not asked part by part. Both must give what asking every part gives."""
    with at_ease(**ON):
        herd = [f"elk_cow_tier2+@{1500 + 260 * (n % 4)},{330 * (n // 4) - 300},0,{90 * (n % 4)}" for n in range(8)]
        world, fight, _, _ = game(*herd, "bandit_pistol_t2+@1200,250,0,180", "rabbit_base+@900,-150,0,90")
        world.producer.produce_frame_bits(5)
        rng, shot, eye = random.Random(7), C.SHOTS["shotgun_pump"], fight.eye()
        targets = fight.targets(shot)
        hits = misses = nothing = 0
        for _ in range(400):
            way = C._unit((1.0, rng.uniform(-0.45, 0.45), rng.uniform(-0.09, 0.12)))
            quick = fight.trace(eye, way, shot, targets)
            many, C.MANY = C.MANY, 10 ** 9
            try:
                slow = fight.trace(eye, way, shot, list(targets))      # another list: sorted anew, and nobody asked as a whole
            finally:
                C.MANY = many
            assert quick == slow, (way, quick, slow)
            hits, misses, nothing = hits + bool(quick[0]), misses + (not quick[0] and bool(quick[1])), nothing + (quick == (None, None))
        assert hits > 60 and misses > 60, (hits, misses, nothing)
        # one that has moved is a new list of targets: nothing old is kept for it
        elk = only(world)
        look_at(fight, elk, 130.0)
        assert trace(fight)[0].number == elk.number
        step = elk.entity.animal.steps[0]
        step.a = step.b = (step.a[0], step.a[1] + 5_000.0, *step.a[2:])
        assert trace(fight)[0] is None or trace(fight)[0].number != elk.number
    print(f"400 bullets through a herd: {hits} hits and {misses} near misses, the same with and without the quick ways: OK")


FACTS = re.compile(r"(aimed in the air|in the air|aimed|from the hip), (\d+\.\d) m away, the spread moved the bullet (\d+) cm there \((\d+\.\d\d) degrees\), "
                   r"the (head|body) part there is (\d+) cm thick")


def test_a_shot_line_says_what_is_needed_to_judge_it():
    with at_ease(**ON):
        world, fight, _, _ = game(ELK)
        elk = only(world)
        world.producer.produce_frame_bits(5)
        with Lines() as lines:
            look_at(fight, elk, 300.0, right=118.0)            # 78 cm over her head, aimed: no spread
            fight.fire("rifle_lever_action", True)
            look_at(fight, elk, 130.0)                         # the middle of her trunk
            fight.fire("rifle_lever_action", True)
            look_at(fight, elk, 130.0, right=-3_000.0)         # nobody there
            fight.fire("rifle_lever_action")
        miss, hit, none = [line for line in lines if line.startswith("[SHOT]")]
        got = FACTS.search(miss)
        assert miss.startswith(f"[SHOT] rifle_lever_action: nobody hit, 0.8 m past elk_cow_tier2 (entity {elk.number}); aimed, ") and got, miss
        assert got.groups()[2:] == ("0", "0.00", "head", "47") and 16.5 < float(got.group(2)) < 17.5, got.groups()
        assert re.search(r", (\d+) cm outside it$", miss) and 70 <= int(re.search(r", (\d+) cm outside it$", miss).group(1)) <= 85, miss
        got = FACTS.search(hit)
        assert hit.startswith(f"[SHOT] rifle_lever_action: meets elk_cow_tier2 (entity {elk.number}); aimed, ") and "nobody hit" not in hit, hit
        assert got and got.groups()[2:] == ("0", "0.00", "body", "86"), hit
        assert none.startswith("[SHOT] rifle_lever_action: nobody hit; from the hip, the spread turned the bullet 0.00 degrees"), none
    # from the hip the game's own spread moves the bullet (READ DR_Component_BasicProjectile): the line says by how much
    with at_ease(**ON):
        world, fight, _, _ = game(ELK, rng=random.Random(4))
        elk = only(world)
        world.producer.produce_frame_bits(5)
        look_at(fight, elk, 130.0)
        with Lines() as lines:
            for _ in range(12):
                fight.fire("pistol_single_action")
            fight.fire("pistol_single_action", False, True)
        lines = [line for line in lines if line.startswith("[SHOT]")]
        assert len(lines) == 13 and all(FACTS.search(line) for line in lines), lines
        most = math.degrees(math.atan(math.sqrt(2) * C.SHOTS["pistol_single_action"].spread / 360.0))
        for line in lines[:12]:
            how, far, moved, turn, part, thick = FACTS.search(line).groups()
            assert how == "from the hip" and 0.0 < float(turn) <= most + 0.01, line
            assert abs(int(moved) - float(far) * 100 * math.tan(math.radians(float(turn)))) <= 1.5, line
            assert ("nobody hit" in line) == ("cm outside it" in line), line
        assert len({FACTS.search(line).group(4) for line in lines[:12]}) > 6, "each bullet its own spread"
        assert FACTS.search(lines[12]).group(1) == "in the air"
    print("every [SHOT] line says aimed or from the hip, how far, what the spread did there and how thick the part is: OK")


def test_a_running_one_is_said_to_run():
    with at_ease(**{**ON, "ALTA_ANIMALS": "wander"}):
        world, fight, _, _ = game("elk_cow_tier2+@3000,0,0,90")
        elk = only(world)
        a = elk.entity.animal
        a.run(20, a.plan_run(20, 90.0, 6_000.0))
        world.producer.frame_index = 200
        fight.feed_input(0, 0, 0, 0, 0.19)
        x, y, z = a.at(200 - round(0.19 / C.FRAME_SECONDS))[0]
        for _ in range(3):
            e = fight.eye()
            fight.feed_input(math.degrees(math.atan2(z + 130 - e[2], math.dist(e[:2], (x, y)))), math.degrees(math.atan2(y - e[1], x - e[0])), 0, 0, 0.19)
        with Lines() as lines:
            fight.fire("rifle_lever_action", True)
        line, = [line for line in lines if line.startswith("[SHOT]")]
        assert "meets elk_cow_tier2" in line and re.search(r", it went \d+\.\d m a second and is taken where the game showed it 0\.19 s before$", line), line
    print("of one that runs the line says how fast, and how old the picture was: OK")


if __name__ == "__main__":
    run(globals())
