"""Thrown weapons (ds/world/throwing.py).
Run: PYTHONPATH=. PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe tests/test_throwing.py"""
import logging
import math
import os
import random
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import combat as C, events, producer as P, spawns as S, throwing as T, weapons as W  # noqa: E402
from ds.world.sim import Simulation  # noqa: E402
from tests.support import moved_dates  # noqa: E402

START = S.COAST_SPAWN
BANDIT = "bandit_pistol_t2+@1700,0,0,180"
OUT = Path(__file__).resolve().parents[2] / "emulator_out"
E, AIM, FIRE = 15, 1, 0
WAITS = {"ALTA_WORLD_SHARE": "1", "ALTA_ROOM_WAITS": "1"}       # the other way of counting the room (sim.free_for_life)


class Even(random.Random):
    def uniform(self, a, b):
        return (a + b) / 2


class switched:
    ENV = {"ALTA_PEOPLE": "live,pose", "ALTA_COMBAT": "1", "ALTA_THROW": "1", "ALTA_TIERS": "0", "ALTA_BLOWS": "0"}

    def __init__(self, **env):
        self.env = {**self.ENV, **env}

    def __enter__(self):
        self.before = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)
        self.announced = dict(P.ANNOUNCED)
        events.forget()

    def __exit__(self, *_):
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        P.ANNOUNCED.clear()
        P.ANNOUNCED.update(self.announced)
        events.forget()


class warnings_of(logging.Handler):
    """with warnings_of() as lines: what throwing.py warns of meanwhile."""
    def __enter__(self):
        self.lines = []
        logging.getLogger("ds.throw").addHandler(self)
        return self.lines

    def __exit__(self, *_):
        logging.getLogger("ds.throw").removeHandler(self)

    def emit(self, record):
        if record.levelno >= logging.WARNING:
            self.lines.append(record.getMessage())


class Giver:
    """give.Giver as far as throwing.py uses it: one more in the backpack."""
    def __init__(self, bag):
        self.bag = bag

    def try_give(self, key, count):
        if getattr(self, "full", False):
            return "Not given: the backpack has no room"
        slot = next((s for s, (_e, k, _n) in self.bag.slots.items() if k == key), None)
        if slot is None:
            self.bag.slots[max(self.bag.slots, default=-1) + 1] = (8100 + len(self.bag.slots), key, float(count))
        else:
            self.bag.slots[slot] = (*self.bag.slots[slot][:2], self.bag.slots[slot][2] + count)
        return f"Given: {count:g} {key}"


def game(*spawns, carry=None, weapon=None, giver=True):
    world = Simulation()
    world.start = START
    world.player = SimpleNamespace(position=START)
    for text in spawns or (BANDIT,):
        one, = S.parse_spawns(text, START)
        world.add_thing(S.Spawn(one.recipe, (*one.location[:2], START[2]), one.yaw, ds=one.ds, scale=one.scale))
    world.bag = SimpleNamespace(slots={n: (8001 + n, k, float(c)) for n, (k, c) in enumerate((carry or {}).items())}, locked=set())
    now = [0.0]
    anim = W.WeaponAnimation({1: weapon} if weapon else {}, clock=lambda: now[0])
    fight = C.Combat(world, anim, None, None, Even())
    anim.on_shot = fight.fire
    said = []
    throw = T.Throwing(world, fight, anim, Giver(world.bag) if giver else None, said.append, None, Even())
    throw._prev_blow, anim.on_blow = anim.on_blow, throw._blow
    assert throw._held == {T.THROW}                    # a key that is down at the join throws nothing
    throw.feed_input(())
    return world, fight, throw, said, anim, now


def step(world, seconds, now=None):
    for _ in range(round(seconds * 50)):
        world.step(0.02)
        if now is not None:
            now[0] = world.clock


def look_at(fight, place, above, speed=None):
    """Looks at a point so high above `place`; with a speed, so much higher that what is thrown drops onto it."""
    if speed:
        above += 980.0 / 2 * (math.dist(fight.eye()[:2], place[:2]) / speed) ** 2
    for _ in range(3):
        ex, ey, ez = fight.eye()
        fight.feed_input(math.degrees(math.atan2(place[2] + above - ez, math.hypot(place[0] - ex, place[1] - ey))),
                         math.degrees(math.atan2(place[1] - ey, place[0] - ex)))


def bandit(world):
    return next(iter(world.things.values()))


def count(world, key):
    return sum(n for _e, k, n in world.bag.slots.values() if k == key)


def test_the_numbers_are_the_games_own():
    text = OUT / "swarm4/game-side/reader/out/all_DCR.txt"
    if text.is_file():
        lines = text.read_text(encoding="utf-8", errors="replace").splitlines()

        def part(line):
            end = next(n for n in range(line, len(lines)) if lines[n].startswith("#### "))
            return "\n".join(lines[line - 1:end])
        for key, row in T.THROWN.items():
            assert lines[row.line - 1].startswith("#### DCR_Weapon_"), (key, lines[row.line - 1][:60])
            own = part(row.line)
            if row.damage:
                assert f"Damage: {row.damage:g}\n" in own or f"Damage={row.damage:g}," in own, key
            assert f"Speed: {row.speed:g}\n" in own or f"Speed={row.speed:g}" in own or key.startswith(("tomahawk_t", "molotov")), key
        base, kunai, bomb, stick, spear = (part(n) for n in (44378, 44449, 30683, 42931, 44268))
        assert "Cooldown: 3\n" in base and "DelayBeforeProjectileFires: 0.1" in base and "DurationAfterImpact: 600" in base
        assert "OutroTime: 0.5" in base and "OutroTime: 0.1" in part(44508) and "ValidEquipTypes: [STUI_EquipType_Weapon_Auxiliary]" in base
        assert all(w in kunai for w in ("Cooldown: 0.5", "DurationAfterImpact: 30", "DisablePickup: true", "Pitch=-1080",
                                        "HeadshotMulti_Thrown, Value=0.5", "OutroTime: 0.2"))
        assert "Cooldown: 3\n" in bomb and "OutroTime: 0.1" in bomb and "DelayBeforeProjectileFires" not in bomb
        assert "Speed: 500\n" in bomb and "Radius: 50\n" in bomb and "LingerHiddenAfterImpact" in bomb
        for line, fire, buff in ((30777, T.THROWN["molotov_t3"].fire, "T3"), (30827, T.THROWN["molotov_t4"].fire, "T4")):
            own = part(line)
            assert f"DamagePerSecond: {fire.second:g}\n" in own and f"DurationAfterImpact: {fire.burns:g}\n" in own
            at = next(n for n, text_ in enumerate(lines) if text_.startswith(f"#### DCR_Buff_Molotov_DoT_{buff} "))
            assert f"DamagePerSecond: {fire.buff:g}" in part(at + 1).replace(".0", ""), buff
        assert "InDurationSeconds: 3" in part(30634)
        b = T.THROWN["dynamite"].blast
        assert (f"ExplosiveSettings{{Damage={b.damage:g}, FalloffDamageMultiplierAtOuter={b.at_outer:g}, RadiusInner={b.inner:g}, "
                f"RadiusOuter={b.outer:g}}}") in stick and f"FuseDuration: {b.fuse:g}" in stick and "Cooldown: 1\n" in stick
        assert "FalloffRangeEnd: 10000" in spear and "FalloffDamageMultiplierAtEnd: 0.5" in spear and "X=-190" in spear
        assert "FalloffRangeEnd=13333, FalloffRangeStart=8000, Speed=7500" in part(44953)
        assert [(n, d) for n, d in T.RINGS] == [(1, 0.0)] + [(3, float(d)) for d in range(10, 100, 10)]
        assert all(f"SpreadDegrees={d}}}" in bomb for d in range(10, 100, 10)) and "STU_ShotgunRings{NumProjectiles=1}" in bomb
    scripts = OUT / "swarm4/game-side/reader/out"
    if (scripts / "DR_Thrower.txt").is_file():
        thrower = (scripts / "DR_Thrower.txt").read_text(encoding="utf-8", errors="replace")
        assert "InputAction: IA_DamageItem" in thrower and "Wait State  4/30" in thrower and "Wait State  3/30" in thrower
        pick = (scripts / "DR_Component_AutoPickup.txt").read_text(encoding="utf-8", errors="replace")
        assert "Radius: 75 + InflateRadius" in pick and "SecondsPerUpdate: 0.2" in pick
        assert ".35" in (scripts / "DR_DynamiteProjectile.txt").read_text(encoding="utf-8", errors="replace")
    from ds.world import input_actions, people, sim
    assert input_actions.ACTIONS.get(T.THROW) == "IA_DamageItem" and input_actions.ACTIONS.get(T.AIM) == "IA_SecondaryFire"
    numbers = list(T.NUMBERS.values()) + list(T.WORDS.values())
    assert len(set(numbers)) == len(numbers) and all(12900 <= n < 12920 for n in numbers)
    for path in T.NUMBERS:
        assert people.number_of(path + "." + path.rsplit("/", 1)[1]) is None, path     # else it would need no number here
    assert all(n > len(sim.ADIC_RECORDS) for n in numbers)
    paths = OUT / "ghidra/out/step6/g1hudmode2/asset_low48.json"
    if paths.is_file():
        known = paths.read_text(encoding="utf-8", errors="replace")
        assert all(f'{path}"' in known for path in T.NUMBERS), [p for p in T.NUMBERS if f'{p}"' not in known]
    assert people.number_of(T._T + "SK_BoneTomahawk_A.SK_BoneTomahawk_A") == 7009
    assert not set(T.HELPERS.values()) & ({47, 48, 49, 50, 51} | set(range(41, 47)) | set(range(52, 77)))
    assert set(T.THROWN) <= set(__import__("ds.world.inventory", fromlist=["ITEMS"]).ITEMS)
    print("every number is the one in the game's files: OK")


def test_the_switch():
    for said, want in (("", None), ("0", None), ("off", None), ("1", ()), ("mesh", ("mesh",)), ("mesh,fx", ("mesh", "fx")),
                       ("all", T.KNOWN), ("nonsense", ())):
        with switched(ALTA_THROW=said):
            assert T.parts() == (None if want is None else frozenset(want)) and T.enabled() == (want is not None), said
    with switched(ALTA_THROW="0"):
        world, fight, throw, said, anim, _ = game(carry={"tomahawk_t1": 3})
        things = set(world.things)
        throw.feed_input((E,))
        step(world, 2.0)
        assert count(world, "tomahawk_t1") == 3 and set(world.things) == things and not said and not throw.throws
        server = SimpleNamespace(world=world, combat=fight, body_anim=anim, item_moves=SimpleNamespace(on_equip=None))
        assert T.from_env(server) is None and server.item_moves.on_equip is None
        assert T.with_hand(None, [1], 3, 2) == [1]
        passed = []
        assert throw.equipper(lambda *a: passed.append(a) or True)("tomahawk_t1", 8001, 0) and passed
    print("off unless ALTA_THROW is set; its parts are read: OK")


def test_falloff_of_a_blast_and_where_flames_land():
    b = T.Blast()
    assert [round(T.blast_damage(b, far), 1) for far in (0, 200, 350, 500, 501)] == [100, 100, 60, 20, 0]
    spots = T.flame_spots((0.0, 0.0, 5.0), Even())
    assert len(spots) == 28 and spots[0] == ((0.0, 0.0, 5.0), 2 * 500 / 980)
    reach = [math.hypot(x, y) for (x, y, _z), _ in spots]
    assert max(reach) < 255.2 and round(reach[1]) == 87 and round(max(reach)) == 251 and min(reach[-3:]) < 1e-6
    assert all(z == 5.0 and 0 <= after <= 1.03 for (_x, _y, z), after in spots)
    print("a blast falls from 100 to 20 between 2 m and 5 m; 28 flames land within 2.6 m: OK")


def test_a_tomahawk_hits_and_comes_back():
    with switched():
        world, fight, throw, said, _, _ = game(carry={"tomahawk_t1": 3})
        told = []
        events.listen(lambda what, facts: told.append((what, facts)), "throw", "throw_hit", "throw_back", "loot")
        him = bandit(world)
        full = fight.full_health(him)
        look_at(fight, him.place, 110, 3000)
        throw.feed_input((E,))
        assert count(world, "tomahawk_t1") == 2 and throw.aux == "tomahawk_t1" and "Auxiliary slot: Bone Tomahawk." in said
        step(world, T.RAISE + 0.1 - 0.04)
        assert not throw.throws, "it is still in the hand"
        throw.feed_input(())
        throw.feed_input((E,))                                         # the slot cools down: READ 7/30 + 3 s
        step(world, 0.1)
        assert throw.throws == 1 and count(world, "tomahawk_t1") == 2
        step(world, 1700 / 3000 + 0.1)
        assert him.health == full - 50.0 and throw.hits == 1, (him.health, full, said)
        assert any(line.startswith("Bone Tomahawk: 50 to ") and "17 m" in line for line in said), said
        assert [w for w, _ in told] == ["throw", "throw_hit"] and told[1][1]["item"] == "tomahawk_t1" and not told[1][1]["dead"]
        assert abs(told[1][1]["far"] - 1700) < 60 and fight.last_weapon == "tomahawk_t1"
        one, = throw.lying
        assert one.place == tuple(him.place) and one.number in world.things and one.until - one.since == 600.0
        world.player.position = (him.place[0] - 60.0, him.place[1], him.place[2])
        throw.combat._report = None                                    # the body's place was reported anew
        step(world, 0.3)
        assert throw.lying and count(world, "tomahawk_t1") == 2, "READ: not before 0.5 s + 0.1 s after the hit"
        step(world, 0.5)
        assert not throw.lying and count(world, "tomahawk_t1") == 3 and one.number not in world.things and throw.back == 1
        assert told[-1] == ("throw_back", {"item": "tomahawk_t1", "count": 1.0}) and "Picked up: Bone Tomahawk" in said
        assert not [w for w, _ in told if w == "loot"], "his own weapon coming back is no loot for the challenges"
        assert abs(throw.ready_at - (7 / 30 + 3.0)) < 1e-6
        throw.feed_input(())
        throw.feed_input((E,))
        assert count(world, "tomahawk_t1") == 3, "not before the cooldown is over"
        step(world, 2.5)
        throw.feed_input(())
        throw.feed_input((E,))
        assert count(world, "tomahawk_t1") == 2
    print("a tomahawk: 50 at 17 m, lies at his feet, comes back at 75 units, 3 s cooldown: OK")


def test_a_miss_lies_on_the_ground_and_a_full_backpack_leaves_it_there():
    with switched():
        world, fight, throw, said, _, _ = game(carry={"tomahawk_t2": 1})
        fight.feed_input(-10.0, 90.0)                                  # sideways and a little down: nobody is there
        way, hit, lands = throw.way(T.THROWN["tomahawk_t2"])
        end = way.at(way.seconds)
        assert hit is None and lands and abs(end[2] - START[2]) < 1.0 and 700 < math.dist(end[:2], START[:2]) < 900, end
        assert throw.command("") == "Auxiliary slot: Iron Tomahawk. Iron Tomahawk: thrown where you look."
        assert throw.command("").startswith("Not yet: the slot is ready in 3.")
        step(world, 1.0)
        one, = throw.lying
        assert math.dist(one.place, end) < 1.0 and any(f"missed, it lies {math.dist(end, START) / 100:.0f} m from you" in line for line in said), said
        throw.giver.full = True
        world.player.position = (one.place[0], one.place[1] + 20.0, START[2])
        throw.combat._report = None
        step(world, 1.0)
        assert throw.lying == [one] and [s for s in said if "stays there" in s] == ["Iron Tomahawk stays there: the backpack has no room"]
        throw.giver.full = False
        step(world, 0.3)
        assert not throw.lying and count(world, "tomahawk_t2") == 1
        try:
            throw.use("dynamite")
        except ValueError as ex:
            assert "you carry no Dynamite" in str(ex)
        else:
            raise AssertionError("nothing to use")
        assert throw.command("list").startswith("You carry: Iron Tomahawk x1 (in the slot). 1 thrown, 0 hits, 0 kills, 0 to pick up")
    print("a miss lies where the arc meets the ground; a full backpack leaves it there: OK")


def test_the_kunai_counts_the_head_and_stays_out():
    with switched():
        world, fight, throw, said, _, _ = game(carry={"tomahawk_legendary_throwing_knives": 5})
        him = bandit(world)
        look_at(fight, him.place, 159, 5000)
        throw.feed_input((E,))
        step(world, 1.0)
        assert him.number in fight.dead and throw.kills == 1 and any("900 to" in s and "in the head" in s and "dead" in s for s in said), said
        one, = throw.lying
        assert not one.owner and one.number is None and one.until - one.since == 30.0
        world.player.position = one.place
        throw.combat._report = None
        step(world, 1.0)
        assert throw.lying and count(world, "tomahawk_legendary_throwing_knives") == 4
        step(world, 30.0)
        assert not throw.lying
        assert abs(throw.ready_at - (7 / 30 + 0.5)) < 1e-6
    print("the kunai: 300, three times in the head (INFERRED), never picked up, gone after 30 s: OK")


def test_dynamite():
    with switched():
        world, fight, throw, said, _, _ = game("bandit_pistol_t2+@700,0,0,180", "bandit_pistol_t2+@2500,0,0,180", carry={"dynamite": 2})
        near, far = sorted((t for t in world.things.values()), key=lambda t: t.place[0])
        fight.feed_input(-5.0, 0.0)
        path = throw.bounces(fight.eye(), [a * 1600.0 for a in C.facing(-5.0, 0.0)], 3.0)
        assert len(path) == 151 and abs(path[-1][2] - START[2]) < 1e-6 and min(p[2] for p in path) >= START[2] - 1e-6
        rest = path[-1]
        assert path[-2] == rest and 600 < rest[0] - START[0] < 1100, rest          # it lies still before it goes off
        health = world.health.current
        throw.feed_input((E,))
        step(world, 2.9)
        assert near.health is None and "Dynamite: 3 seconds." in said
        step(world, 0.5)
        want = T.blast_damage(T.Blast(), math.dist(near.place, rest))
        assert want > 20 and near.health == max(0.0, fight.full_health(near) - want) and far.health is None, (near.health, want)
        assert world.health.current == health, "the thrower stands more than 5 m away"
        assert any(s.startswith("Dynamite goes off: ") for s in said)
        # at his own feet: it hurts him too
        step(world, 1.0)
        fight.feed_input(-89.0, 0.0)
        throw.feed_input(())
        throw.feed_input((E,))
        step(world, 3.5)
        assert world.health.current == max(0.0, health - 100.0), world.health.current
        assert any("100 to you" in s for s in said) and count(world, "dynamite") == 0
        try:
            throw.throw()
        except ValueError as ex:
            assert "down" in str(ex) or "nothing to throw" in str(ex)
    print("dynamite: bounces, lies, goes off after 3 s, hurts by the distance, and its thrower too: OK")


def test_the_fire_bomb():
    with switched():
        world, fight, throw, said, _, _ = game(carry={"molotov_t3": 1})
        him = bandit(world)
        full = fight.full_health(him)
        look_at(fight, him.place, 100, 3000)
        throw.feed_input((E,))
        step(world, T.RAISE + 1700 / 3000 + 0.1)
        assert him.health == full - 15.0 and len(throw.fires) == 1 and not throw.lying, him.health
        step(world, 1.5)                                               # the middle flame lands after 1.02 s
        assert him.number in throw.burning and him.health < full - 15.0
        before = him.health
        step(world, 0.5)
        if him.number not in fight.dead:
            assert abs((before - him.health) - 0.5 * (15.0 + 30.0)) < 1e-6, (before, him.health)
        assert world.health.current == world.health.maximum, "the thrower is 17 m away"
        step(world, 9.0)
        assert not throw.fires and not throw.burning and not throw._ticking
        assert any(s.startswith("Fire Bomb: it burns for 4 s") for s in said)
        # the thrower in his own fire
        world2, fight2, throw2, _, _, _ = game("bandit_pistol_t2+@9000,0,0,180", carry={"molotov_t4": 1})
        fight2.feed_input(-89.0, 0.0)
        throw2.feed_input((E,))
        step(world2, 3.0)
        assert world2.health.current < world2.health.maximum and "you" in throw2.burning
    print("a fire bomb: 15 on the hit, then 15 + 30 a second in the flames, the thrower too: OK")


def test_the_spear_is_thrown_with_the_aim_held():
    with switched():
        world, fight, throw, said, anim, now = game(weapon="spear", giver=False)
        stabs = []
        throw._prev_blow = stabs.append
        him = bandit(world)
        full = fight.full_health(him)
        look_at(fight, him.place, 110, 5000)
        for buttons in ((), (FIRE,), ()):
            throw.feed_input(buttons)
            anim.feed_input(buttons, 0, 0)
        assert stabs == ["spear"] and anim.slots == {1: "spear"}, "a click without aiming is a stab"
        step(world, 1.0, now)
        for buttons in ((AIM,), (AIM, FIRE)):
            throw.feed_input(buttons)
            anim.feed_input(buttons, 0, 0)
        assert stabs == ["spear"] and anim.slots == {} and anim.slot == 0 and anim.held is None
        step(world, 0.1 + 1700 / 5000 + 0.1, now)
        assert him.health == full - 50.0 and len(throw.lying) == 1 and throw.lying[0].key == "spear"
        anim.feed_input((), 0, 0)
        anim.tick()
        world.player.position = tuple(him.place)
        throw.combat._report = None
        step(world, 0.6, now)
        assert not throw.lying and anim.slots == {1: "spear"} and "Picked up: Wood Spear" in said
        row = T.THROWN["spear_white_stag_unique"]
        shot = C.Shot(row.damage, row.speed, row.near, row.far, at_far=row.at_far)
        assert [C.damage_at(shot, d) for d in (8000, 13333, 20000)] == [200.0, 100.0, 100.0]
    print("a spear: a click stabs, with the aim held it is thrown, leaves the hand and comes back: OK")


def test_the_mesh_flies_and_its_number_is_announced():
    with switched(ALTA_THROW="mesh"):
        world, fight, throw, said, _, _ = game(carry={"tomahawk_t1": 1})
        him = bandit(world)
        look_at(fight, him.place, 110, 3000)
        before, room = set(world.things), world.room_bits
        throw.feed_input((E,))
        step(world, T.RAISE + 0.1 + 0.2)
        number, = set(world.things) - before
        mesh = T._T + "SM_BoneTomahawk_A"
        assert P.ANNOUNCED[12900] == P.ds_asset_id(mesh + ".SM_BoneTomahawk_A") and number in throw.flying
        first = world.things[number].place
        assert 300 < first[0] - START[0] < 800 and first[2] > START[2] + 100, first
        step(world, 0.1)
        assert world.things[number].place[0] > first[0] + 250, "it moves with every step of the world"
        assert world.things[number].entity.rotation[1] == fight.yaw - 90.0
        step(world, 0.5)
        assert world.things[number].place == tuple(him.place) and throw.lying[0].number == number and number not in throw.flying
        world.player.position = tuple(him.place)
        throw.combat._report = None
        step(world, 0.6)
        assert number not in world.things and 12900 in P.ANNOUNCED
        step(world, 5.5)
        assert 12900 not in P.ANNOUNCED and world.room_bits == room
    print("ALTA_THROW=mesh: the thing flies with its own mesh, announced only while it is there: OK")


def test_a_spear_lies_on_the_real_ground_and_can_be_taken():
    """ALTA_TRUE_GROUND: the server's map is 256 too high here. Without it the spear hangs up there and cannot be had again."""
    from ds.world import terrain, true_ground
    high = SimpleNamespace(at=lambda x, y: START[2] + 256.0)
    before, terrain._land[:] = list(terrain._land), [high]
    try:
        for word, low in (("0", False), ("1", True)):
            true_ground._now = (None, None)
            with switched(ALTA_TRUE_GROUND=word):
                world, fight, throw, said, anim, now = game("bandit_pistol_t2+@-9000,0,0,180", carry={"spear": 1})
                fight.ground = high.at
                look_at(fight, (START[0] + 600.0, START[1], START[2]), 0.0)
                throw._release("spear")
                step(world, 2.0)
                one, = throw.lying
                assert (abs(one.place[2] - START[2]) < 60.0) is low, (word, one.place)
                world.player.position = (one.place[0], one.place[1], START[2])
                step(world, 1.0)
                assert (not throw.lying) is low, "he walks over it and has it"
    finally:
        terrain._land[:], true_ground._now = before, (None, None)


def test_thrown_while_the_messages_are_full():
    """MEASURED in the owner's run of 26 December 2026, 23:55:33: a tomahawk thrown while there was no room lay there unseen for
    its ten minutes. It is shown as soon as there is some, as the thing it is, and can be taken again before that too."""
    with switched(ALTA_THROW="mesh"):
        world, fight, throw, said, _, _ = game(carry={"tomahawk_t1": 2})
        him = bandit(world)
        look_at(fight, him.place, 110, 3000)
        before, world.room_bits = set(world.things), world.used_bits()
        throw.feed_input((E,))
        step(world, 1.5)
        assert set(world.things) == before and len(throw.lying) == 1 and throw.lying[0].number is None
        assert him.health is not None, "it hits, seen or not"
        world.room_bits += 5000
        step(world, 1.4)
        number, = set(world.things) - before
        assert throw.lying[0].number == number and P.ANNOUNCED[12900], "itself, not a sack"
        assert math.dist(world.things[number].place, him.place) < 1.0 and world.things[number].entity.rotation[1] == fight.yaw - 90.0
        step(world, 3.0)
        assert set(world.things) - before == {number}, "once"
        world.player.position = tuple(him.place)
        fight._report = None
        step(world, 0.6)
        assert number not in world.things and not throw.lying and count(world, "tomahawk_t1") == 2
    with switched(ALTA_THROW="mesh"):                    # the wild animals make way for it
        world, fight, throw, said, _, _ = game(BANDIT, "bandit_pistol_t2+@9000,0,0,180", carry={"tomahawk_t1": 1})
        him, wolf = world.things.values()
        held = wild(world, wolf)
        world.room_bits = world.used_bits()
        fight.feed_input(20.0, 90.0)
        throw.feed_input((E,))
        step(world, 0.4)
        assert wolf.number not in world.things and not held.numbers and him.number in world.things and throw.flying, said
    print("thrown while the messages are full: shown when there is room: OK")


def wild(world, *things):
    """These things of the world are its wild animals, shown to the game now: an interest.Interest with stand-ins for its
    residents. An animal that makes way is taken out of the world, as there. -> the Interest.
    It never LOOKS here (life.step does nothing, and it has no grid): only what throwing.py itself does with the animals is
    tested with this. In the server life.py has it choose again every 0.25 s: thrown_with_the_look() below has that."""
    from ds.world import interest

    class Animal:
        health = None

        def __init__(self, place):
            self.place = tuple(place)

        def where(self, now):
            return self.place, 0.0
    held = interest.Interest(world, None)
    held.numbers = {Animal(thing.place): thing.number for thing in things}
    world.life = SimpleNamespace(step=lambda: None, interest=held)
    return held


def test_the_animal_it_is_thrown_at_makes_no_way():
    """FOUND by the recheck of swarm 17, with a stand-in for the game: when the messages are full the wild animals make way
    for what is thrown, the farthest first, and whom it hits was worked out before that. So the animal the tomahawk was
    thrown at was taken out of the world and the throw hurt nobody. Now _make_way leaves him, and nobody goes when that
    would not help. The animals here do not look (see wild): only what throwing.py itself does is tested. That their own
    look keeps him too while it flies is in test_thrown_at_while_the_animals_look.
    The 600 bits in the first case are for the time after the hit, while the tomahawk lies unseen at his feet: he does
    not go for it either (Lying.whom in Throwing._look), and it is not tried while it could only come if he went (_kept
    in _has_room). That lasts only because these animals do not look. In the server the look hides the farthest animal
    within 0.25 s when the messages are that full: after the hit that is he, when he is the farthest. See the two tests
    with the look."""
    other = "bandit_pistol_t2+@300,900,0,180"            # nearer, and not where the tomahawk flies
    with switched(ALTA_THROW="mesh"):                    # he is the only wild one
        world, fight, throw, said, _, _ = game(carry={"tomahawk_t1": 1})
        him = bandit(world)
        held = wild(world, him)
        look_at(fight, him.place, 110, 3000)
        world.room_bits = world.used_bits()
        throw.feed_input((E,))
        step(world, 1.0)
        assert him.number in world.things and list(held.numbers.values()) == [him.number], "he is still there"
        assert throw.hits == 1 and any(line.startswith("Bone Tomahawk: 50 to") for line in said), said
        assert throw.lying[0].number is None, "no room: the tomahawk is not seen"
        step(world, 3.0)                                 # nor does he go later for the tomahawk that lies at his feet
        assert him.number in world.things and throw.lying[0].number is None
        assert 600 < 2 * world.THING_BITS <= him.bits + 600, "room for it if HE went, none beside him"
        world.room_bits += 600
        with warnings_of() as lines:
            step(world, 4.0)
        assert him.number in world.things, "he does not go for the tomahawk at his feet"
        assert throw.lying[0].number is None and not lines, "and it is not tried while he would have to go: %r" % (lines,)
        world.room_bits += 5000
        step(world, 1.2)
        assert throw.lying[0].number in world.things and him.number in world.things, "with room it is shown, and he stays"
    with switched(ALTA_THROW="mesh"):                    # he is the farthest of two: the other one goes
        world, fight, throw, said, _, _ = game(BANDIT, other, carry={"tomahawk_t1": 1})
        him, near = world.things.values()
        held = wild(world, him, near)
        look_at(fight, him.place, 110, 3000)
        world.room_bits = world.used_bits()
        throw.feed_input((E,))
        step(world, T.RAISE + 0.1 + 0.2)
        assert list(held.numbers.values()) == [him.number] and near.number not in world.things and throw.flying, said
        step(world, 0.8)
        assert throw.hits == 1 and any(line.startswith("Bone Tomahawk: 50 to") for line in said), said
    with switched(ALTA_THROW="mesh"):                    # the other's room would not be enough: nobody goes
        world, fight, throw, said, _, _ = game(BANDIT, other, carry={"tomahawk_t1": 1})
        him, near = world.things.values()
        held = wild(world, him, near)
        look_at(fight, him.place, 110, 3000)
        world.room_bits = him.bits + 500                 # for him, not for a thing more (730 bits)
        throw.feed_input((E,))
        step(world, 1.0)
        assert set(held.numbers.values()) == {him.number, near.number} <= set(world.things) and not throw.flying, said
        assert throw.hits == 1, said
    print("the animal it is thrown at makes no way, and nobody goes when that would not help: OK")


class Roamer:
    """A resident of life.py's grid as far as interest.py uses it. It stands still."""
    health = None

    def __init__(self, text):
        one, = S.parse_spawns(text, START)
        self.spawn = S.Spawn(one.recipe, (*one.location[:2], START[2]), one.yaw, ds=one.ds, scale=one.scale)

    def where(self, now):
        return self.spawn.location, self.spawn.yaw

    def drive(self, entity):
        pass


def thrown_with_the_look(far, others=(), look_after=0.2, free=300, one_message=False):
    """A tomahawk is thrown at a wild animal `far` units ahead while the messages get full, with the real life.Life: its
    grid, and its Interest that chooses again in Simulation.step. `others` stand to the side, so far away each.
    As in the review's probe the room shrinks to `free` bits one step before the tomahawk leaves the hand. OURS, so that
    the test does not hang on how the look's 0.25 s fall: the next look comes `look_after` seconds after it has left.
    `one_message`, with ALTA_ROOM_WAITS only: it is not the whole world that is so full but the one message of what moves
    (Simulation.near_room); the world has room for three times as much.
    -> (the Throwing, the target's number, who was hidden: (the target?, by "make way" or "the look", hits until then))"""
    from ds.world import life as L
    world, fight, throw, said, _, _ = game("bandit_pistol_t2+@-9000,0,0,180", carry={"tomahawk_t1": 1})
    life = L.Life(world)
    target = Roamer("bandit_pistol_t2+@%d,0,0,180" % far)
    rest = [Roamer("bandit_pistol_t2+@300,%d,0,180" % side) for side in others]
    for one in (target, *rest):
        life.grid.put(one, *one.spawn.location[:2])
    world.life = life
    world.room_bits = 200_000

    def fill(bits):
        """So many bits are free now."""
        if not one_message:
            world.room_bits = world.used_bits() + bits
            return
        world.message_bits = 2 * (world.used_bits() + bits)          # near_room: half a message, while that is the most
        world.room_bits = world.WAITS_ROOM * world.message_bits
        assert world.producer.waits and world.near_room == world.used_bits() + bits < world.thing_room
        assert world.free_for_life() == bits
    step(world, L.START_SECONDS + 0.5)                   # the first look: all are shown
    assert len(life.interest.numbers) == 1 + len(rest), life.interest.numbers
    fill(life.interest.spare_bits)                       # as usual: the animals fill it but for the spare bits
    step(world, 0.5)
    assert len(life.interest.numbers) == 1 + len(rest), "nobody goes for that"
    number = life.interest.numbers[target]
    look_at(fight, world.things[number].place, 110, 3000)
    gone, making, hide, make_way = [], [], life.interest.hide_one, throw._make_way

    def hidden(resident):
        gone.append((resident is target, "make way" if making else "the look", throw.hits))
        hide(resident)

    def makes_way(bits):
        making.append(bits)
        try:
            make_way(bits)
        finally:
            making.pop()
    life.interest.hide_one, throw._make_way = hidden, makes_way
    since = world.clock
    throw.feed_input((E,))
    while not throw.throws:
        if world.clock - since >= T.RAISE + 0.1 - 0.03 and life._next_look < 1e9:
            fill(free)
            life._next_look = 1e9                        # no look between this and the throw
        world.step(0.02)
        assert world.clock - since < 1.0, "it never left the hand"
    assert not [who for who in gone if who[1] == "the look"], gone
    aimed = throw.aimed()
    life._next_look = world.clock + look_after
    step(world, 1.5)
    assert not throw.aimed() and throw.throws == 1 and not throw.flying, said
    return throw, number, aimed, gone


def test_thrown_at_while_the_animals_look():
    """What test_the_animal_it_is_thrown_at_makes_no_way cannot see, because its animals never look. FOUND offline by the
    reviews of swarm 17, with the real life.Life and a stand-in for the game: the animals' own look (interest.py, every
    0.25 s) keeps 5000 bits free and hides the farthest animals for that, and a tomahawk takes 814 bits itself. So when
    less than that was free beyond the 5000, the next look took the farthest animal, also the one the tomahawk was flying
    at (0.57 s from 17 m), and it hurt nobody. No room had to be made for that, and no distance was safe.
    Now the look keeps whom Throwing.aimed() names (interest.Interest.update), with both ways of counting the room
    (ALTA_ROOM_WAITS off and on). Asserted in every case here: nobody hides him before the hit, and the throw hurts.
    When others are shown and the room is short, the farthest of THEM goes.
    This is the time from the hand to the hit, with ALTA_THROW=mesh, where the key itself takes no room, and the helper
    lets no look come before the hand. The time from the key to the hand, with the part "arm" as the start files have
    it, is in test_thrown_from_the_key_while_the_animals_look.
    What does not hold: after the hit he is an animal like the others. When the room is still short at the next look
    (the tomahawk lies there), the farthest animal the game has goes, and that is HE when he is the farthest and no
    look came while it flew: a look in the air sends one of the others, and then there is room. He lives on with the
    health he has left and comes back when there is room. The line printed counts how often he went, and how often
    of those others were still shown: in these cases never, because each has a look while it flies whenever others are
    there. The other test has cases without one."""
    nearer, spare, runs, after, beside = (500, 700, 900, 1100, 1300), 5000, 0, 0, 0

    def thrown(env, far, others, look_after, free, one_message=False):
        nonlocal runs, after, beside
        with switched(ALTA_THROW="mesh", **env):
            throw, number, aimed, gone = thrown_with_the_look(far, others, look_after, free, one_message)
            said = (sorted(env), far, others, look_after, free, one_message, throw.hits, gone)
            assert throw.world.producer.waits == bool(env) and throw.world.life.interest.spare_bits == spare
            assert aimed == {number}, "while it flies, he is the one it is thrown at"
            before = [who for who in gone if who[2] == 0]            # they went before it hit
            assert not [who for who in before if who[0]], "nobody hides whom it is thrown at: %r" % (said,)
            assert throw.hits == 1, "and it hurts him: %r" % (said,)
            went = (True, "the look", 1) in gone
            runs, after, beside = runs + 1, after + went, beside + (went and bool(throw.world.life.interest.numbers))
            return gone, before
    for env in ({}, WAITS):
        thrown(env, 300, (), 0.24, 300)                  # near: it lands before the next look
        for others in ((), nearer):                      # 17 m: the only wild one, and the farthest of six
            for free in (300, spare + 400):              # the room is cut all at once; or it is as always, and the tomahawk
                for look_after in (0.04, 0.12, 0.2):     # itself takes more than the 400
                    gone, before = thrown(env, 1700, others, look_after, free)
                    if free >= spare:
                        assert not [who for who in gone if who[1] == "make way"], "no room has to be made: %r" % (gone,)
                    if others:
                        assert before and not [who for who in before if who[0]], "the farthest of the others goes: %r" % (gone,)
                        assert (before[0][1] == "make way") == (free < spare), gone
    # ALTA_ROOM_WAITS, and it is the one message of what moves that is full. A tomahawk does not move: it takes none of that.
    for others in ((), nearer):
        assert not thrown(WAITS, 1700, others, 0.12, spare + 400, True)[0], "nobody goes at all"
        gone, before = thrown(WAITS, 1700, others, 0.12, 300, True)
        assert bool(before) == bool(others) and not [who for who in gone if who[1] == "make way"], gone
    print("thrown at while the animals look: nobody hides whom it flies at, and all %d throws hurt, counting the room both "
          "ways; after the hit the look hid him in %d, in %d of them with others still shown: OK" % (runs, after, beside))


def test_the_look_keeps_whom_it_is_thrown_at():
    """interest.Interest.update by itself: whom Throwing.aimed() names stays whatever the room and however far away, and
    his bits are counted first and once, so the farthest of the others goes, and only when there is not room for all.
    When it has hit he is chosen like the others again.
    Something at world.throwing that has no aimed() and counts no throws (tests/test_animal_more.py puts one there)
    changes nothing."""
    from dataclasses import replace
    from ds.world import interest as I, life as L
    for env in ({}, WAITS):
        with switched(ALTA_THROW="mesh", **env):
            world, fight, throw, said, _, _ = game("bandit_pistol_t2+@-9000,0,0,180")
            life = L.Life(world)
            far, mid, near = (Roamer("bandit_pistol_t2+@%d,0,0,180" % d) for d in (1700, 900, 300))
            for one in (far, mid, near):
                life.grid.put(one, *one.spawn.location[:2])
            world.life, world.room_bits, numbers = life, 200_000, life.interest.numbers
            step(world, L.START_SECONDS + 0.5)
            assert set(numbers) == {far, mid, near} and world.producer.waits == bool(env)
            assert life.interest.thrown_at() == []
            throw._aimed.append(numbers[near])           # the NEAREST of them: his bits are counted first, and once
            world.room_bits = world.used_bits() + life.interest.spare_bits           # exactly enough for the three
            step(world, 0.5)
            assert set(numbers) == {far, mid, near}, "nobody goes: he is not counted again in his turn"
            throw._aimed.remove(numbers[near])
            throw._aimed.append(numbers[far])            # as Throwing._release does
            assert life.interest.thrown_at() == [far] and throw.aimed() == {numbers[far]}
            world.room_bits = world.used_bits() + life.interest.spare_bits - 1       # one of the three has to go
            step(world, 0.5)
            assert set(numbers) == {far, near}, "the farthest of the others, not he"
            world.room_bits = world.used_bits(wild=False)                             # no room for any animal
            step(world, 0.5)
            assert set(numbers) == {far} and numbers[far] in world.things, "he stays whatever the room"
            x, y, z = far.spawn.location
            far.spawn = replace(far.spawn, location=(x + I.HIDE + 5_000.0, y, z))     # farther than where an animal goes
            step(world, 0.5)
            assert set(numbers) == {far}, "and however far away"
            throw._aimed.remove(numbers[far])            # it has hit
            step(world, 0.5)
            assert not numbers and far in life.grid, "then he goes like the others, and lives on"
            world.room_bits = 200_000
            world.throwing = SimpleNamespace(burning={})
            assert life.interest.update(*world.player.position[:2]) == [] and set(numbers) == {mid, near}
            assert life.interest.raising() is False
    print("the look keeps whom it is thrown at, whatever the room and however far, and nobody else: OK")


def test_the_look_takes_nobody_while_it_is_in_the_hand():
    """interest.Interest.update and raising by themselves, with both ways of counting the room. From the key until the
    thing has left the hand nobody the game has goes for room: the look's spare bits pay. Throwing only counts here
    (started: the keys, throws: what left a hand), as Throwing.throw and Throwing._release do; the test has the animals
    look. The 86 bits are what the key takes with the part "arm" of ALTA_THROW (the word Throw1 or Throw2)."""
    from ds.world import life as L
    in_hand = T.RAISE + T.THROWN["tomahawk_t1"].delay    # seconds from the key to the hand
    for env in ({}, WAITS):
        with switched(ALTA_THROW="mesh", **env):
            world, fight, throw, said, _, _ = game("bandit_pistol_t2+@-9000,0,0,180")
            life = L.Life(world)
            far, mid, near = (Roamer("bandit_pistol_t2+@%d,0,0,180" % d) for d in (1700, 900, 300))
            for one in (far, mid, near):
                life.grid.put(one, *one.spawn.location[:2])
            world.life, world.room_bits, numbers = life, 200_000, life.interest.numbers
            step(world, L.START_SECONDS + 0.5)
            assert set(numbers) == {far, mid, near} and world.producer.waits == bool(env)
            life._next_look = 1e9                        # from here on the test says when they look
            spare, others = life.interest.spare_bits, world.used_bits(wild=False)
            full = world.used_bits() + spare             # exactly enough for the three

            def look(room_bits):
                world.room_bits = room_bits
                assert life.interest.update(*world.player.position[:2]) == []
                return set(numbers)

            def all_again():
                assert look(200_000) == {far, mid, near}
            assert look(full) == {far, mid, near} and look(full - 86) == {mid, near}, "no key: the farthest goes for 86 bits"
            all_again()
            throw.started += 1                           # the key
            assert look(full - 86) == {far, mid, near}, "in the hand: nobody goes"
            step(world, 0.1)
            assert look(full - 86) == {far, mid, near}, "still in the hand at a second look"
            throw.throws += 1                            # it has left the hand, thrown at nobody
            assert look(full - 86) == {mid, near}, "it has left: the farthest goes as always"
            all_again()
            throw.started, throw.throws = throw.started + 1, throw.throws + 1
            assert look(full - 86) == {mid, near}, "the key and the hand between two looks: nothing is lent"
            all_again()
            throw.started += 1                           # a throw that fails and is never counted
            assert look(full - 86) == {far, mid, near}
            step(world, in_hand - 0.04)
            assert look(full - 86) == {far, mid, near}
            step(world, 0.06)
            assert look(full - 86) == {mid, near}, "no longer than a thing is in the hand"
            all_again()
            bits = {one: world.things[numbers[one]].bits for one in (mid, near)}
            throw.started += 1                           # only the spare bits are lent: the nearest that fit stay
            assert look(others + bits[near] + bits[mid] - 1) == {near}, "not more than the messages hold"
            step(world, in_hand + 0.02)
            all_again()
            new = Roamer("bandit_pistol_t2+@100,0,0,180")
            throw.started += 1
            life.grid.put(new, *new.spawn.location[:2])
            assert look(full - 86) == {far, mid, near}, "and no new one is shown for the spare bits"
            step(world, in_hand + 0.02)
            assert look(full - 86) == {mid, near} and look(200_000) == {far, mid, near, new}
            assert (throw.started, throw.throws) == (5, 2)
            world.throwing = SimpleNamespace(started=1, throws=0, aimed=frozenset)     # the next join's: it counts from 0
            assert look(world.used_bits() + spare - 86) == {far, mid, near, new}, "the first key of a new join"
    print("the look takes nobody while a throw is in the hand: the spare bits pay, no longer and no more than that: OK")


def thrown_from_the_key(far, others=(), slack=0, look_after=0.1):
    """E is pressed with a tomahawk for a wild animal `far` units ahead, with the real life.Life: its grid, and its
    Interest that chooses again in Simulation.step. `others` stand to the side, so far away each. From before the key
    the animals fill the room up to the look's spare bits and `slack` bits more, as they do by themselves. OURS, so that
    the test does not hang on how the look's 0.25 s fall: the first look comes `look_after` seconds after the key; the
    next ones as life.py has them.
    -> (the Throwing, the bits the key took, who was hidden: (the target?, "in the hand", "in the air" or "after",
    hits until then, how many others the game still had))"""
    from ds.world import life as L
    world, fight, throw, said, _, _ = game("bandit_pistol_t2+@-9000,0,0,180", carry={"tomahawk_t1": 1})
    life = L.Life(world)
    target = Roamer("bandit_pistol_t2+@%d,0,0,180" % far)
    rest = [Roamer("bandit_pistol_t2+@300,%d,0,180" % side) for side in others]
    for one in (target, *rest):
        life.grid.put(one, *one.spawn.location[:2])
    world.life = life
    world.room_bits = 200_000
    step(world, L.START_SECONDS + 0.5)                   # the first look: all are shown
    numbers = life.interest.numbers
    assert len(numbers) == 1 + len(rest), numbers
    world.room_bits = world.used_bits() + life.interest.spare_bits + slack
    step(world, 0.5)
    assert len(numbers) == 1 + len(rest), "nobody goes for that"
    look_at(fight, world.things[numbers[target]].place, 110, 3000)
    gone, hide = [], life.interest.hide_one

    def hidden(resident):
        when = "in the hand" if not throw.throws else "in the air" if throw.aimed() or throw.flying else "after"
        gone.append((resident is target, when, throw.hits, len(numbers) - 1))
        hide(resident)
    life.interest.hide_one = hidden
    life._next_look, room = world.clock + look_after, world.room_bits
    throw.feed_input((E,))
    took = room - world.room_bits
    assert throw.started == 1 and not throw.throws and not throw.aimed(), "in the hand: nobody is named yet"
    step(world, 2.5)
    assert throw.throws == 1 and not throw.aimed() and not throw.flying, said
    return throw, took, gone


def test_thrown_from_the_key_while_the_animals_look():
    """FOUND offline by the last review of swarm 17, with the real life.Life and a stand-in for the game: with the part
    "arm" of ALTA_THROW (the start files have mesh,fx,arm) the key E takes 86 bits of the room at once, for the word
    Throw1 or Throw2. Whom the throw hits is worked out 0.23 s later, when it leaves the hand, so nobody was kept before
    that. A look in between hid the farthest animal the game had when less than 86 bits were free beyond the look's
    spare bits: also the one aimed at, and then the throw hurt nobody (36 of the review's 168 throws).
    Now the look takes nobody away for room while a throw is in the hand (interest.Interest.raising): the spare bits
    pay. Asserted in every case here, with both ways of counting the room: the key took more than was free, nobody at
    all goes before the hand, nobody hides him before the hit, and the throw hurts.
    What does not hold, as in test_thrown_at_while_the_animals_look: after the hit he is an animal like the others. The
    room is still short, so the farthest the game has goes at the next look. That is he when no look came while it flew
    (then one of the others went, and there is room): always when he is alone, and from 5 m when the look in the hand
    was the last one before it landed. The line printed counts both.
    The part "hand" takes 266 bits more at the key (not in the start files): one throw with it at the end."""
    nearer, close, runs, after, beside = (500, 700, 900, 1100, 1300), (100, 150, 200, 250, 300), 0, 0, 0
    for env in ({}, WAITS):
        for far, others in ((1700, ()), (1700, nearer), (500, close)):
            for slack in (0, 80):
                for look_after in (0.03, 0.12, 0.21):
                    with switched(ALTA_THROW="mesh,arm", **env):
                        throw, took, gone = thrown_from_the_key(far, others, slack, look_after)
                        said = (sorted(env), far, others, slack, look_after, took, throw.hits, gone)
                        assert throw.world.producer.waits == bool(env) and look_after < T.RAISE + 0.1
                        assert took == 86 > slack, "the key takes more than was free: %r" % (said,)
                        assert not [who for who in gone if who[1] == "in the hand"], "nobody goes before the hand: %r" % (said,)
                        assert not [who for who in gone if who[0] and not who[2]], "nor he before the hit: %r" % (said,)
                        assert throw.hits == 1, "and it hurts him: %r" % (said,)
                        if len(others) and far == 1700:              # 0.57 s in the air: a look comes, one of the others goes
                            assert gone and not [who for who in gone if who[0]], "he stays: %r" % (said,)
                        went = [who for who in gone if who[0]]
                        runs, after, beside = runs + 1, after + bool(went), beside + bool(went and went[0][3])
    with switched(ALTA_THROW="mesh,hand,arm"):
        throw, took, gone = thrown_from_the_key(1700, nearer, 0, 0.12)
        assert took == 86 + 266 and throw.hits == 1, (took, throw.hits, gone)
        assert gone and not [who for who in gone if who[1] == "in the hand" or who[0]], gone
        runs += 1
    print("thrown from the key while the animals look: nobody goes while it is in the hand, and all %d throws hurt, counting "
          "the room both ways; after the hit the look hid him in %d, in %d of them with others still shown: OK"
          % (runs, after, beside))


def test_a_number_that_is_used_again_soon():
    """FOUND by the recheck of swarm 17: a number that was used again within 5 s of its last use had its bits taken off the
    room once more, and they came back once. Seven sticks about 4 s apart lost 420 bits until the next join. And each use
    had its own 5 s, so the timer of an older use could end the announcement while a newer one was still told."""
    with switched(ALTA_THROW="mesh"):
        world, fight, throw, said, _, now = game("bandit_pistol_t2+@-9000,0,0,180", carry={"dynamite": 4})
        world.room_bits = room = world.used_bits() + 20000
        mesh = T.NUMBERS[T.STICK]
        bits = T.Throwing._bits(mesh, P.ds_asset_id(T.STICK + ".SM_Dynamite"))
        fight.feed_input(20.0, 90.0)
        throw.use("dynamite")
        for n in range(4):                               # a stick every 4 s: its mesh is free 0.9 s before the next needs it
            throw.feed_input(())
            throw.feed_input((E,))
            step(world, 4.0, now)
            assert throw.throws == n + 1 and mesh in P.ANNOUNCED and not throw.flying, said
            assert world.room_bits == room - bits, "its bits are taken once, however often it is used: %d" % (n + 1)
        step(world, 3.0, now)                            # the first three uses ended more than 5 s ago, the last one 3.9 s
        assert mesh in P.ANNOUNCED and world.room_bits == room - bits
        step(world, 1.5, now)
        assert mesh not in P.ANNOUNCED and world.room_bits == room, (room, world.room_bits)
        # Two uses 3 s apart that are over at once, as an effect's are: announced until 5 s after the LAST of them.
        assert throw._announce(T.STICK) == mesh
        throw._release_number(mesh)
        step(world, 3.0, now)
        assert throw._announce(T.STICK) == mesh and world.room_bits == room - bits
        throw._release_number(mesh)
        step(world, 2.5, now)
        assert mesh in P.ANNOUNCED, "the 5 s of the first use are over, those of the second are not"
        step(world, 2.0, now)
        assert mesh in P.ANNOUNCED and world.room_bits == room - bits
        step(world, 1.0, now)
        assert mesh not in P.ANNOUNCED and world.room_bits == room, (room, world.room_bits)
    print("a number that is used again soon: its bits are taken once, and it stays 5 s after the last use: OK")


def test_the_left_hand_and_the_helpers():
    with switched(ALTA_THROW="hand,fx"):
        world, fight, throw, said, anim, now = game(carry={"tomahawk_t3": 1, "dynamite": 1})
        body = [(1, W.BODY_SCRIPT, {}), (2, 9, {})]
        assert T.with_hand(throw, body, 3, 2) == body
        version = anim.version
        throw.use("tomahawk_t3")
        throw.feed_input((E,))
        got = T.with_hand(throw, body, 3, 2)
        assert anim.version == version + 1 and len(got) == 3 and got[:2] == body and got[2][1] == W.MESH_SCRIPT
        values = got[2][2]["var_values"]
        assert values[9].netid == 7009 and values[1].number == 12914 and values[7].netid == 12913, values
        assert P.ANNOUNCED[12914] == "attach_ik_l_socket" and T.with_hand(throw, body, 3, 0) == body
        assert len(T.with_hand(throw, W.with_hand(anim, got, 3, 2), 3, 2)) == 3, "weapons.with_hand takes it out, it comes once"
        step(world, T.RAISE + 0.1 + 0.05, now)
        assert T.with_hand(throw, body, 3, 2) == body and anim.version == version + 2
        step(world, 4.0, now)
        throw.use("dynamite")
        fight.feed_input(-30.0, 90.0)
        throw.feed_input(())
        throw.feed_input((E,))
        step(world, 3.5, now)
        assert not throw._helpers_dead and set(T.HELPERS.values()) <= set(world.producer.entities), said
        assert P.ANNOUNCED.get(12910) == P.ds_asset_id(T.BANG + ".Play_Wpn_Dynamite_Explosion")
    with switched(ALTA_THROW="fx", ALTA_OWN_STILL="1"):  # a helper that stays where the last thing went off is not told again
        world, fight, throw, *_ = game(carry={"dynamite": 1})
        assert throw._ensure_helpers()
        for number in T.HELPERS.values():
            dates = moved_dates(world.producer.entities[number], 10_000, 300)
            assert dates[0] == 10_000 and len(set(dates[150:])) == 1, dates[-3:]
        throw._fx_place[:] = [(1.0, 2.0, 3.0)]
        assert moved_dates(world.producer.entities[number], 11_000, 1) == [11_000], "another place: at once"
    print("ALTA_THROW=hand: one more copy of script 450 while it is in the hand; fx: two helpers at the blast: OK")


def one_tree(at):
    """A made-up land with one trunk, for cover.py. -> what puts the real one back."""
    import json
    import tempfile
    from pathlib import Path
    from ds.world import foliage
    before, foliage.FILE = foliage.FILE, Path(tempfile.mkdtemp()) / "places.json"
    foliage.FILE.write_text(json.dumps({
        "version": 1, "seed": 622, "areas": [[at[0], at[1], 9000.0, 7, "made up"]],
        "meshes": {"cottonwood_med_02": {"kind": "tree", "recipe": "DCR_ResourceNode_Wood_Cottonwood", "extent": [590.5, 589.8, 923.2]}},
        "places": {"cottonwood_med_02": [[*at, 1.0]]}}), encoding="utf-8")
    return lambda: setattr(foliage, "FILE", before)


def test_a_mesh_and_a_trunk():
    """ALTA_THROW=mesh with ALTA_COVER: the tomahawk flies to the bark, stays there as itself and hurts nobody behind it."""
    from ds.world import cover
    back = one_tree((START[0] + 600.0, START[1], START[2]))
    try:
        with switched(ALTA_THROW="mesh", ALTA_COVER="1"):
            world, fight, throw, said, _, _ = game("bandit_pistol_t2+@1200,0,0,180", carry={"tomahawk_t1": 1})
            cover.hook(fight)
            him = bandit(world)
            fight.feed_input(0.0, 0.0)
            before = set(world.things)
            throw.feed_input((E,))
            step(world, T.RAISE + 0.1 + 0.4)
            number, = set(world.things) - before
            assert him.health is None and number not in throw.flying and throw.lying[0].number == number, said
            x, y, z = world.things[number].place
            assert 480 < x - START[0] < 600 and abs(y - START[1]) < 30 and START[2] + 100 < z < START[2] + 200, (x, y, z)
            world.player.position = (x - 40.0, START[1], START[2])
            fight._report = None
            step(world, 0.7)
            assert number not in world.things and count(world, "tomahawk_t1") == 1, said
    finally:
        back()
    print("ALTA_THROW=mesh and ALTA_COVER: it sticks in the trunk and can be fetched: OK")


class Gate:
    """doors.Doors with one shut door across the way, so far from START."""
    def __init__(self, far):
        from ds.world.doors import Door
        self.door = Door("gate", "house", {}, (START[0] + far, START[1] - 60.0, START[2]), 0.0)

    def blocks(self, a, b, bars=False):
        from ds.world.doors import _cross
        return self.door if _cross(a, b, *self.door.leaf(0.0)) is not None else None


def test_walls():
    """The word "throw_walls": dynamite bounces off a trunk and a shut door, its blast needs a free line, a tomahawk stops at a door."""
    from ds.world import cover
    back = one_tree((START[0] + 500.0, START[1], START[2]))
    try:
        for word in ("throw_walls", ""):
            with switched(ALTA_THROW="mesh", ALTA_COVER="1", ALTA_DOOR_SHOTS="1", ALTA_GAME_NUMBERS=word):
                world, fight, throw, said, _, _ = game("bandit_pistol_t2+@650,0,0,180", carry={"dynamite": 1, "tomahawk_t1": 1})
                cover.hook(fight)
                him, way = bandit(world), [1600.0, 0.0, 0.0]
                path = throw.bounces(fight.eye(), way, 3.0)
                assert (path[-1][0] < START[0] + 500.0) == bool(word), path[-1]
                assert max(p[0] for p in path) < START[0] + 500.0 or not word
                throw._explode("dynamite", T.THROWN["dynamite"], (START[0] + 350.0, START[1], START[2]), None)
                assert (him.health is None) == bool(word), "he stands behind the trunk"
                throw._explode("dynamite", T.THROWN["dynamite"], (START[0] + 650.0, START[1] + 100.0, START[2]), None)
                assert him.health is not None, "nothing between them"
                fight.cover, world.doors = None, Gate(300.0)
                path = throw.bounces(fight.eye(), way, 3.0)
                assert (path[-1][0] < START[0] + 300.0) == bool(word), path[-1]
                fight.feed_input(0.0, 0.0)
                flight, hit, lands = throw.way(T.THROWN["tomahawk_t1"])
                assert not word or (abs(flight.seconds - 0.1) < 0.02 and hit is None and lands), flight.seconds
                world.doors.door.part = 1.0
    finally:
        back()
    print("the word throw_walls: trunks and shut doors throw dynamite back and shelter from it; off: as before: OK")


def test_the_bang_by_sound_py():
    """ALTA_THROW=fx with ALTA_SOUNDS: the bang by the helpers of sound.py, one helper less; the burst's effect moves first."""
    from unittest.mock import patch
    from ds.world import own_shot, sound
    waited = []
    with switched(ALTA_THROW="fx", ALTA_SOUNDS="1"), patch.object(own_shot, "when_there", lambda w, n, do, what: (waited.append((w.clock, n)), do())):
        world, fight, throw, said, anim, now = game(carry={"dynamite": 1, "molotov_t3": 1})
        world.player.entity_id = 3
        fight.feed_input(-30.0, 90.0)
        throw.use("dynamite")
        throw.feed_input((E,))
        step(world, 3.5, now)
        assert world._speaker.told == 1 and not set(T.HELPERS.values()) & set(world.producer.entities), said
        assert P.ANNOUNCED[sound.FIRST_NUMBER] == P.ds_asset_id(T.BANG + ".Play_Wpn_Dynamite_Explosion") or \
            P.ds_asset_id(T.BANG + ".Play_Wpn_Dynamite_Explosion") in P.ANNOUNCED.values()
        assert 12910 not in P.ANNOUNCED, "one asset, one number"
        step(world, 1.5, now)
        fight.feed_input(-8.0, 90.0)
        throw.use("molotov_t3")
        throw.feed_input(())
        throw.feed_input((E,))
        at = world.clock
        step(world, 1.5, now)
        assert waited[-1][1] == [T.HELPERS["effect"]] and waited[-1][0] >= at + T.RAISE + sound.MOVES, (at, waited)
        assert set(throw._helpers) == {"effect"} and T.HELPERS["effect"] in world.producer.entities and not throw._helpers_dead
        assert P.ANNOUNCED[12912] == P.ds_asset_id(T.BURST + ".NS_Molotov_Impact") and 12911 not in P.ANNOUNCED
    print("ALTA_THROW=fx with ALTA_SOUNDS: the bang and the burst through sound.py: OK")


def test_the_arm():
    """ALTA_THROW=arm: Throw1 and Throw2 by turns for 0.1 s, not over a shot; announced only meanwhile; nothing without the word."""
    from ds.world.body_anim import SIM_MEMBERS, VAR
    state = {"var_members": SIM_MEMBERS, "var_values": {VAR["HandState"]: P.Text(5), 3: 1.0}}
    word = lambda throw: T.body_state(throw, 9, state)["var_values"][VAR["HandState"]].number
    with switched(ALTA_THROW="arm"):
        world, fight, throw, said, anim, now = game(carry={"tomahawk_t1": 2})
        room = world.room_bits
        assert T.body_state(throw, 9, state) is state and T.body_state(None, 9, state) is state
        for number, text in ((12916, "Throw1"), (12917, "Throw2")):
            version = anim.version
            throw.feed_input(())
            throw.feed_input((E,))
            assert anim.version == version + 1 and word(throw) == number and P.ANNOUNCED[number] == text
            assert T.body_state(throw, 12, state) is state and state["var_values"][3] == 1.0
            with_shot, anim._hand_state = anim._hand_state, lambda: ("Idle", "Shoot1")
            assert T.body_state(throw, 9, state) is state
            anim._hand_state = with_shot
            step(world, 0.12, now)
            assert T.body_state(throw, 9, state) is state and anim.version >= version + 2
            step(world, 5.2, now)
            assert number not in P.ANNOUNCED
        step(world, 6.0, now)
        assert world.room_bits == room and T.with_hand(throw, [(1, W.BODY_SCRIPT, {})], 3, 2) == [(1, W.BODY_SCRIPT, {})]
    with switched():
        world, fight, throw, said, anim, now = game(carry={"tomahawk_t1": 1})
        version = anim.version
        throw.feed_input((E,))
        assert anim.version == version and T.body_state(throw, 9, state) is state and not {12916, 12917} & set(P.ANNOUNCED)
    print("ALTA_THROW=arm: the arm's two words: OK")


def test_leaving_while_it_flies():
    """The word "throw_leave": what still flies when the player leaves is in the saved backpack, once."""
    for word in ("throw_leave", ""):
        with switched(ALTA_GAME_NUMBERS=word):
            world, fight, throw, said, _, _ = game(carry={"tomahawk_t1": 1})
            fight.feed_input(20.0, 90.0)
            throw.feed_input((E,))
            assert throw.outside() == ({"tomahawk_t1": 1.0} if word else {})
            step(world, 0.4)
            assert throw.flying == set() and throw.outside() == ({"tomahawk_t1": 1.0} if word else {})
            if word:
                step(world, 5.0)
                assert throw.outside() == {"tomahawk_t1": 1.0} and len(throw.lying) == 1 and not throw._air
                world, fight, throw, said, _, _ = game(carry={"tomahawk_t1": 1})
                throw.feed_input((E,))
                throw.stale = True
                step(world, 5.0)
                assert not throw.lying and not throw.throws
    print("the word throw_leave: OK")


def test_joined_to_a_server():
    with switched():
        world, fight, _, _, anim, _ = game(carry={"molotov_t3": 2})
        lines, changed = [], []
        clicks = SimpleNamespace(on_equip=lambda *a: "other")
        old = anim.on_blow
        server = SimpleNamespace(world=world, combat=fight, body_anim=anim, item_moves=clicks, giver=None,
                                 panels=SimpleNamespace(chat=SimpleNamespace(lines=lines), _changed=lambda: changed.append(1)))
        first = T.from_env(server)
        second = T.from_env(server)                                    # the next join
        # hooks.py (swarm 11): the newest Throwing is the one hook of that name on the swing, the older one gave way, and
        # the Throwing that game() put there by hand is not behind them
        blows, heard = anim.on_blow, []
        assert second is not None and blows.listed() == [(20, "throwing", "around")] and first.stale and not second.stale
        assert not getattr(blows.base, "throwing", False) and second._prev_blow == first._prev_blow and old is not None
        blows.base = heard.append
        anim.on_blow("axe")
        assert heard == ["axe"], "a swing that is no throw goes on to what stands behind"
        blows.base = None
        assert clicks.on_equip("molotov_t3", 8001, 0) is False and second.aux == "molotov_t3" and lines[-1].startswith("Auxiliary slot: Fire Bomb, 2 left")
        assert clicks.on_equip("stone", 8002, 1) == "other" and clicks.on_equip("spear", 8003, 2) == "other"
        second.feed_input((E,))                                        # it was down at the join: no throw
        assert not changed and count(world, "molotov_t3") == 2
        second.feed_input(())
        second.feed_input((E,), in_window=True)
        second.feed_input(())
        assert not changed, "in a window the key belongs to the window"
        second.feed_input((E,))
        assert changed and count(world, "molotov_t3") == 1
        assert T.from_env(SimpleNamespace(world=world, combat=None)) is None
    print("from_env: the right click, the blow and the chat are joined, once however often the game joins: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
    print("ALL OK")
