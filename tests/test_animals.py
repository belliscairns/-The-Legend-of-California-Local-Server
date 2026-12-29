"""Animals that are drawn and walk about (ds/world/animals.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_animals.py"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import animals as A, producer as P, script_state, sim, spawns as S  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
HOME = (-281437.5, -89212.2, 30.0)


class setting:
    def __init__(self, value):
        self.value = value

    def __enter__(self):
        self.old = os.environ.pop("ALTA_ANIMALS", None)
        if self.value is not None:
            os.environ["ALTA_ANIMALS"] = self.value

    def __exit__(self, *_):
        os.environ.pop("ALTA_ANIMALS", None)
        if self.old is not None:
            os.environ["ALTA_ANIMALS"] = self.old


def dictionary():
    if not sim.ADIC_RECORDS and os.path.isfile(os.path.join(DATA, "Alta.adic")):
        sim.load_adic(os.path.join(DATA, "Alta.adic"))
    return bool(sim.ADIC_RECORDS)


def bits(value):
    return [i for i in range(value.bit_length()) if value >> i & 1]


def test_every_creature_has_a_recipe():
    by_guid = {r.guid: r for r in S.RECIPES.values()}
    creatures = A.table()["creatures"]
    assert len(creatures) == 185
    for key, c in creatures.items():
        assert by_guid[c["guid"]].dcr == c["dcr"] and by_guid[c["guid"]].root == c["root"], key
    assert S.RECIPES["doe"].guid == creatures["deer_doe_tier1"]["guid"]      # the old names stay
    assert S.RECIPES["elk_bull_tier1"].kind == "animal" and S.RECIPES["biped"].kind == "npc"


def test_off_changes_nothing():
    for off in (None, "", "0", "off", "nonsense"):
        with setting(off):
            assert A.way() == "off" and A.scripts(S.RECIPES["doe"]) is None and not A.posed(S.RECIPES["doe"])
            spawn = S.Spawn("doe", HOME, ds={"instances": []})
            assert A.payload(spawn, S.RECIPES["doe"], None, 1) is None
            assert sim.Simulation.bits_of(spawn) == sim.Simulation.THING_BITS
    with setting("wander"):
        assert A.scripts(S.RECIPES["barrel"]) is None
        assert A.scripts(S.RECIPES["bandit"]) is None                        # people are not this module's


def test_deer_scripts():
    if not dictionary():
        return print("   (Alta.adic is not on disk)")
    with setting("stand"):
        (script, branch, values), = A.scripts(S.RECIPES["doe"])
    assert script == S.root_script_netid(S.RECIPES["doe"]) == A.AGENT
    assert bits(branch) == [0, 7, 8, 51, 52, 68]
    assert sorted(values) == [13, 14, 15, 16, 17, 20, 23]                    # no hit boxes: the game's own graph
    assert values[13] == S.OwnState(83) and values[17].netid == 2719 and values[16].netid == 1614
    assert abs(values[23] - 0.9) < 1e-6 and values[15].xyz == (-200.0, -100.0, 0.0)
    with setting("wander"):
        (_, branch, values), = A.scripts(S.RECIPES["doe"])
    assert bits(branch) == [0, 7, 8, 51, 52, 68] and 18 in values


def test_horse_scripts():
    with setting("stand"):
        assert A.scripts(S.RECIPES["horse"]) == [(118, 1 | 2 | 1 << 46, {21: S.OwnState(34)})]
        assert A.scripts(S.RECIPES["mule"])[0][2] == {21: S.OwnState(34), 55: True}
    with setting("pose"):
        assert A.scripts(S.RECIPES["horse"])[1] == (357, 2)
    if dictionary():
        assert S.root_script_netid(S.RECIPES["horse"]) == A.HORSE
        path = "/Game/Alta/Gameplay/Vehicles/Horse/DR_HorseAnimControl.DR_HorseAnimControl:RootScript_Compiled"
        assert sim.name_to_netid(path) == A.HORSE_ANIMATION


def test_every_value_has_the_recorded_kind():
    """A value of a wrong kind crashes the game: fitting_values must not have to take one out, for any creature."""
    if not dictionary() or script_state.state_for(sim.ADIC_RECORDS[A.AGENT], 0) is None:
        return print("   (no recorded layouts on disk)")
    bodies = 0
    with setting("wander"):
        for recipe in S.RECIPES.values():
            if not A.scripts(recipe):                # not a creature, or its mesh is not in the game's dictionary
                continue
            made = S.script_data(recipe)
            bodies += 1
            for inst in made["instances"]:
                state = inst["state"]
                values = state["var_values"] or {}
                assert (script_state.fitting_values(state, inst["script"]) or {}).keys() == values.keys(), recipe.key
                assert state["branch_value"].bit_length() <= state["branch_bits"], recipe.key
                kinds = state.get("var_kinds")
                for member, value in values.items():
                    size = 4 if isinstance(value, float) else 1 if isinstance(value, bool) else (
                        8 if type(value).__name__ == "AssetRef" else 12)
                    assert kinds[member][0] in (size, size + 4 if size == 12 else size), (recipe.key, member)
    assert bodies == 127, bodies                                             # 123 of 132 agents with a mesh, 4 horses


def test_vector_form():
    """The same bits as the place in a Movement entry: three times "changed", the tag of a bare value, a number."""
    from ds.unreal.bitio import BitWriter
    a, b = BitWriter(), BitWriter()
    assert A.Vector((1.5, -2.0, 3.0)).write_delta(a) == 0
    for v in (1.5, -2.0, 3.0):
        P._write_run(b, 0)
        b.write_bits(P.TAG_PRIM, 32)
        P._write_float(b, v)
    assert (a.to_bytes(), a.num_bits) == (b.to_bytes(), b.num_bits)
    assert A.Vector((1.0, 2.0, 0.0)).write_delta(BitWriter()) == 1           # an unasked zero is reported


def test_walk():
    gait = A.gait_of(A.table()["creatures"]["deer_doe_tier1"])
    cells = {(int(HOME[0] // 50) + i, int(HOME[1] // 50) + j): 20.0 + 2 * i for i in range(-8, 9) for j in range(-8, 9)}
    a = A.Animal(HOME, 90.0, gait, seed=100, start_frame=50, roam=True, heights=cells)
    places = [a.at(f) for f in range(0, 20000)]
    assert places[0] == places[50] and places[0][1] == 90.0                  # it stands as it was put
    assert places[50 + 180][2] is gait["idle"] and places[50 + 190][2] is gait["walk"]
    clips = {s.clip["clip"] for s in a.steps}
    assert clips == {gait[k]["clip"] for k in ("idle", "eat", "walk")}
    walked = 0
    for (p, yaw, clip, phase), (q, yaw2, _, _) in zip(places, places[1:]):
        step = math.dist(p[:2], q[:2])
        assert step <= gait["walk_speed"] * A.FRAME_SECONDS * 1.001 and abs(p[2] - q[2]) < 1.5 and 0 <= phase < 1
        assert abs(A._wrap_degrees(yaw2 - yaw)) <= gait["turn_rate"] * A.FRAME_SECONDS * 1.001
        assert math.dist(p[:2], HOME[:2]) < A.Animal.RADIUS + 200
        if step > 1:
            walked += 1
            assert clip is gait["walk"]
            assert abs(A._wrap_degrees(math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) - yaw2)) < 1.0
    assert walked > 5000
    b = A.Animal(HOME, 90.0, gait, seed=100, start_frame=50, roam=True, heights=cells)
    assert [b.at(f) for f in (15000, 3, 700)] == [places[f] for f in (15000, 3, 700)]        # any order, same answer
    c = A.Animal(HOME, 90.0, gait, seed=101, start_frame=50, roam=True, heights=cells)
    assert c.at(5000) != places[5000]                                        # another one goes its own way


def test_ground():
    g = A.Ground({(0, 0): 10.0, (1, 0): 30.0}, 99.0)
    assert abs(g(25, 25) - 10) < 1.5 and 15 < g(50, 25) < 25 and g(5000, 0) == 99.0
    assert abs(g(25 + 399.9, 25) - 30) < 21                                  # known ground reaches 4 metres
    assert A.Ground({}, 5.0)(1, 2) == 5.0 and A.Ground({}, 5.0).distance(0, 0) == math.inf


def test_a_steep_place_is_left_out():
    gait = A.gait_of(A.table()["creatures"]["deer_doe_tier1"])
    ix, iy = int(HOME[0] // 50), int(HOME[1] // 50)
    cells = {(ix + i, iy + j): 400.0 if i > 5 else 20.0 for i in range(-12, 13) for j in range(-12, 13)}      # a rock
    a = A.Animal(HOME, 0.0, gait, seed=7, roam=True, heights=cells)
    a.at(60000)
    assert len(a.steps) > 50 and max(a.ground(*s.b) for s in a.steps) < 200


def test_stand_and_pose_do_not_walk():
    gait = A.gait_of(A.table()["creatures"]["horse"])
    a = A.Animal(HOME, 10.0, gait, roam=False)
    assert {a.at(f)[0] for f in range(1, 9000, 500)} == {HOME} and a.at(9000)[2] is gait["idle"]
    bird = A.gait_of(A.table()["creatures"]["crow"])
    assert not A.Animal(HOME, 0.0, bird, roam=True).roam                     # no walking clip


def test_moving_an_animal_gives_it_a_new_home():
    gait = A.gait_of(A.table()["creatures"]["horse"])
    a, e = A.Animal(HOME, 0.0, gait, roam=True), P.Entity(100, "x")
    a.movement(e, 400)
    S.put(e, (1000.0, 2000.0, 3.0), 45.0, 401)
    a.movement(e, 402)
    assert e.position == (1000.0, 2000.0, 3.0) and e.rotation[1] == 45.0
    a.movement(e, 403)
    assert a.home == (1000.0, 2000.0)


def test_a_message_with_animals():
    if not dictionary() or script_state.state_for(sim.ADIC_RECORDS[A.HORSE], 0) is None:
        return print("   (no recorded layouts on disk)")
    with setting("wander"):
        world = sim.Simulation()
        for text in ("doe+@600,-200,0", "horse+@700,250,0"):
            spawn, = S.parse_spawns(text)
            assert len(spawn.ds["instances"]) == (1 if text[0] == "d" else 2) and "guid_index" in spawn.ds
            world.add_thing(spawn)
        prod, most, seen, first_data = world.producer, 0, {}, []
        for frame in range(1, 900, 2):
            w = prod.produce_frame_bits(frame, max_bits=30464)
            assert not prod.failures, prod.failures
            most = max(most, w.num_bits)
            if prod.sent.data:                       # the script data goes once
                first_data += [e.entity_id for e in prod.sent.data]
                continue
            for ent in P.decode_message(w.to_bytes(), w.num_bits).bodies[0].entities:
                if ent.movement_bits:
                    assert ent.movement_frame_offset == 0
                    seen.setdefault(ent.entity_id, []).append(P.read_movement_entry(ent.movement_bits))
        assert sorted(first_data) == [100, 101], first_data
        for number, key, clips in ((100, "deer_doe_tier1", 3), (101, "horse", 2)):
            gait = A.gait_of(A.table()["creatures"][key])
            known = {P.ds_asset_id(gait[k]["clip"]) for k in ("idle", "eat", "walk") if k in gait}
            assert {e["AnimationState"][0][0] for e in seen[number]} <= known and len(known) == clips
            assert len({e["AnimationState"][0][0] for e in seen[number]}) >= 2                  # it stood and walked
            assert math.dist(seen[number][0]["TransformLocation"], seen[number][-1]["TransformLocation"]) > 100
        assert world.used_bits() == 2 * (sim.Simulation.THING_BITS + A.POSE_BITS)
        print("   most bits in one message:", most)


def _flat(home, span=40):
    ix, iy = int(home[0] // 50), int(home[1] // 50)
    return {(ix + i, iy + j): home[2] for i in range(-span, span) for j in range(-span, span)}


def _doe(**more):
    c = A.table()["creatures"]["deer_doe_tier1"]
    return A.Animal(HOME, 0.0, A.gait_of(c), seed=3, start_frame=1, roam=True, heights=_flat(HOME), creature=c, **more)


def _word(a, frame):
    clip = a.at(frame)[2]
    return next((k for k, v in a.gait.items() if v is clip), None)


def test_a_look_and_a_run():
    """Turned, the head up; then off, faster than it walks, without a jump, and it stands where it was sent."""
    a = _doe()
    a.look(100, 120.0)
    assert abs(a.at(100 + 125)[1] - 120.0) < 1.0 and _word(a, 225) == "alert"
    steps = a.plan_run(300, 45.0, 2_500.0)
    before = a.at(300)
    assert a.at(300) == before                              # a plan changes nothing
    a.run(300, steps)
    assert not a.can_act(310) and a.can_act(300 + 80)       # setting off is not interrupted
    end = a.start_frame + math.ceil(a.run_ends / A.FRAME_SECONDS)
    way = [a.at(f)[0] for f in range(300, end)]
    fast = [math.dist(p[:2], q[:2]) / A.FRAME_SECONDS for p, q in zip(way, way[1:])]
    assert 60 < sum(abs(v - 850) < 1 for v in fast) and 850 < max(fast) < 1_500      # the gallop's own speed, READ from its clip
    assert math.dist(way[-1][:2], a.home) < 1.0 and 2_400 < math.dist(HOME[:2], a.home) < 3_800
    went = math.degrees(math.atan2(a.home[1] - way[0][1], a.home[0] - way[0][0]))
    assert abs(went - 45.0) < 8.0, went
    at = {f: a.at(f) for f in (301, 350, 420, 600)}         # any order, also the past
    assert all(a.at(f) == at[f] for f in (600, 301, 420, 350))


def test_a_running_one_goes_over_into_a_new_way():
    a = _doe()
    a.run(100, a.plan_run(100, 0.0, 5_000.0))
    assert a.run_left(250) > 1.0
    before = a.at(250)
    a.run(250, a.plan_run(250, 90.0, 2_500.0))
    after = a.at(251)
    assert math.dist(before[0][:2], after[0][:2]) < 20 and after[2] is a.gait["run"]
    assert abs(after[3] - before[3]) < 0.05                 # the legs go on where they were
    assert abs(a.at(250 + 120)[1] - 90.0) < 1.0
    a.run(400, a.plan_run(400, 90.0, 1_200.0, hurt=True))
    assert a.at(410)[2] is a.gait["trot_hurt"]


def test_setting_off_does_not_slide():
    """At the end of the clip that sets off it moves where it looks, as fast as it runs then, whatever way it was sent."""
    for to in (0, 20, 70, 115, 135, 180, -160):
        a = _doe()
        steps = a.plan_run(100, float(to), 3_000.0)
        a.run(100, steps)
        end = a.start_frame + int((steps[0].start + steps[0].seconds) / A.FRAME_SECONDS)
        p, q = a.at(end - 2), a.at(end - 1)
        way = math.degrees(math.atan2(q[0][1] - p[0][1], q[0][0] - p[0][0]))
        assert abs((way - q[1] + 180) % 360 - 180) < 4 and 800 < math.dist(p[0][:2], q[0][:2]) / A.FRAME_SECONDS < 900, (to, way, q[1])


def test_a_jerk_and_a_fall():
    a = _doe()
    assert a.flinch(100, "left", 0.1) and a.at(101)[2] is a.gait["hurt"]["left"]
    assert not a.flinch(105, "left", 0.9)                   # in the middle of one
    x, y = a.at(180)[0][:2]
    assert abs(x - HOME[0]) < 1 and 55 < y - HOME[1] < 65   # hit from her left she lands on her right (0 degrees: +y is right)
    assert not a.flinch(180, "left", 0.1)                   # after one the bar is higher
    a.run(300, a.plan_run(300, 0.0, 2_500.0))
    assert not a.flinch(420, "back", 0.9)                   # who runs does not stop for it
    alive = a.at(449)
    assert a.die(450) and a.dead and a.at(449) == alive
    place = a.at(450)[0]
    assert a.at(455)[2] is a.gait["fall"] and a.at(5_000) == (place, a.at(450)[1], a.gait["fall"], a.HELD_AT)
    assert not a.can_act(500) and not a.flinch(500, "left", 1.0)
    horse = A.table()["creatures"]["horse"]
    b = A.Animal(HOME, 0.0, A.gait_of(horse), seed=2, start_frame=1, roam=True, heights=_flat(HOME), creature=horse)
    assert not b.die(200) and b.at(200)[0] == b.at(900)[0]  # no clip for it: it holds still


def test_a_moved_one_lives_there():
    a, e = _doe(), P.Entity(100, "x")
    a.movement(e, 100)
    a.run(101, a.plan_run(101, 0.0, 2_500.0))
    a.movement(e, 150)
    a.mind = object()
    e.position = (HOME[0] + 9_000.0, HOME[1], HOME[2])
    a.movement(e, 160)
    assert a.home == (HOME[0] + 9_000.0, HOME[1]) and a.mind is None and e.position[0] == HOME[0] + 9_000.0


def test_the_shape_of_a_body():
    c = A.table()["creatures"]["deer_doe_tier1"]
    gait = A.gait_of(c)
    head = lambda clip: next(b for b in A.body_shape(c, clip) if b[0])
    assert head(gait["idle"])[2] > 150 and head(gait["eat"])[3] < 60         # she eats from the ground
    trunk = [b for b in A.body_shape(c) if not b[0]]
    assert min(b[1] for b in trunk) < -30 and max(b[1] for b in trunk) > 50 and min(b[2] for b in trunk) < 10  # with legs, longer than wide
    for clip in ("idle", "alert", "walk"):                                   # no hole in the neck to shoot through
        row = sorted((b[1], b[2], b[4]) for b in A.body_shape(c, gait[clip]) if b[2] == b[3] and b[1] >= max(t[1] for t in trunk if t[2] == t[3]) - 1)
        assert all(math.dist(p[:2], q[:2]) < p[2] + q[2] for p, q in zip(row, row[1:])), (clip, row)
    for c in A.table()["creatures"].values():
        assert all(r > 0 and low <= high for _, _, low, high, r in A.body_shape(c)), c["name"]


def test_health_grows_with_the_tier():
    """READ, DR_AIAgent action 173 and the two C_HealthByTier curves; the numbers of the wiki too."""
    c = A.table()["creatures"]
    for key, health in dict(bear_tier2=900, bear_tier3=1350, bear_tier4=2025, jaguar_tier3=900, bison_tier2=600, wolf_tier1=90,
                            wolf_tier3=203, boar_tier2=240, elk_bull_tier5=743, cougar_tier3=751).items():
        assert c[key]["health"] == health, (key, c[key]["health"])
    for key, health in dict(bear_albino_rare_spawn=3750, deer_white_stag_rare_spawn=800, deer_doe_tier3=180, elk_cow_tier3=400).items():
        assert c[key]["health"] == health and "health_base" not in c[key]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"{len(tests)} tests passed")
