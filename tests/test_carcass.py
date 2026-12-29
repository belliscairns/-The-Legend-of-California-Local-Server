"""A dead animal goes down the way it was going and the way it was hit, a bear is hunted and skinned from the shot to the
backpack, and each area has the bear of its own danger (ds/world/carcass.py ALTA_CARCASS_FALL, ds/world/bear_country.py
ALTA_BEAR_TIERS). The first cases are the reckoning alone, the later ones the whole server with a stand-in game.
Standalone: `python tests/test_carcass.py [part of a name ...]`."""
import math
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_move_player import up                                     # noqa: E402
from tests.test_rejoin import Clock, view_call                            # noqa: E402
from tests.test_trade_play import F, Started                              # noqa: E402
from tests.test_world_start import KEPT, One, Records                     # noqa: E402
from ds.world import animals, bear_country as B, carcass as C, carcass_sack, carcass_stays, combat as K  # noqa: E402
from ds.world import footing, gathering as G, hooks, wildlife                                           # noqa: E402
from ds.world.npc import FRAME_SECONDS                                    # noqa: E402

# The animal lines of run_everything.bat, without the animals that come by themselves (the test puts its own bear there).
HUNT = {"ALTA_COMBAT": "1", "ALTA_COMBAT_ANIMALS": "1", "ALTA_ANIMALS": "wander", "ALTA_ANIMAL_GROUND": "1", "ALTA_GATHER": "1",
        "ALTA_GATHER_SQUARES": "0", "ALTA_GATHER_SEED": "7", "ALTA_SKINNING": "1", "ALTA_PROMPTS": "1", "ALTA_SOUNDS": "1",
        "ALTA_CHAT_MESSAGES": "0", "ALTA_WILDLIFE": "0", "ALTA_SPAWNS": "0", "ALTA_BEACH": "0", "ALTA_ANIMAL_ATTACK": "0",
        "ALTA_ANIMAL_FLEE": "0", "ALTA_SOLID": "1"}
ON = {**HUNT, "ALTA_CARCASS_FALL": "1"}
KNIFE = "skinning_knife_t1"
BEAR_GIVES = ("animal_hide", "bone", "animal_fat", "sinew", "tough_meat")      # READ LootTable_Skinning_Bear, tier 2


class Env:
    def __init__(self, **env):
        self.env = env

    def __enter__(self):
        self.kept = dict(os.environ)
        for k in [k for k in os.environ if k.startswith("ALTA_")]:
            del os.environ[k]
        os.environ.update(self.env)

    def __exit__(self, *_):
        os.environ.clear()
        os.environ.update(self.kept)


def flat(x, y):
    return 100.0


flat.distance = lambda x, y: 0.0


def one(key, yaw=0.0, ground=flat):
    c = animals.table()["creatures"][key]
    return animals.Animal((0.0, 0.0, ground(0.0, 0.0)), yaw, animals.gait_of(c), seed=3, start_frame=1, roam=False,
                          heights=ground, creature=c, size=float(c.get("scale") or 1.0))


def hit(mover, frame, direction, part=0.6, head=False, pellets=1, melee=False):
    mover.struck = (frame, direction, part, head, pellets, melee)


# --- the reckoning ----------------------------------------------------------------------------------------------------------
def test_the_factor_is_the_games_own():
    """READ script 228, actions 51 to 64."""
    assert C.factor(0.5) == 1.0 and C.factor(0.25) == 0.5 and C.factor(3.0) == 1.0            # clamp(part * 2, 0, 1)
    assert C.factor(1.0, head=True) == C.HEAD == 0.7
    assert abs(C.factor(0.25, melee=True) - 1.35 * 0.5) < 1e-9 and C.factor(1.0, head=True, melee=True) == 1.35
    assert abs(C.factor(1.75, pellets=8) - 1.0) < 1e-9 and C.factor(9.0, pellets=8) == 1.3 and C.factor(0.0, pellets=8) == 0.0
    assert C.IMPULSE == 30_000.0 and C.KEEPS == 1.0             # READ state 38: Death_VelocityScale: 1, for every kill but an arrow's
    assert not hasattr(C, "KEEPS_IN_A_STRIKE"), "0.15 is read by the arrow's state 37 alone and set for hand weapons alone: never"
    # what the server's own guns give of the impulse on a bear of 900: the killing hit alone counts (TotalDamage of one frame)
    assert abs(C.factor(67.5 / 900) - 0.15) < 1e-9 and abs(C.factor(137.5 / 900) - 137.5 / 450) < 1e-9
    assert abs(C.factor(180.0 / 900, pellets=9) - 180.0 / 900 / 1.75) < 1e-9


def test_it_keeps_its_speed_out_of_its_own_strike():
    """Fault 2 of the checker: until 25 December an animal that died in its strike kept 0.15 of its speed. READ: it keeps all."""
    with Env(ALTA_ANIMALS="wander", ALTA_ANIMAL_GROUND="1", ALTA_CARCASS_FALL="run"):
        m = one("wolf_tier2")
        clip = next(c for c in m.gait["start"].values() if c["path"][-1][0] > 1.0)       # one that goes ahead, as a strike's does
        step = m.strike(100, clip, 0.0, 400.0)
        assert isinstance(step, animals._Lunge) and step.far == 400.0
        frame = 100 + int(0.5 * step.seconds / FRAME_SECONDS)
        assert isinstance(m.now(frame), animals._Lunge)
        speed = math.dist(m.at(frame)[0][:2], m.at(frame - C.BACK)[0][:2]) / (C.BACK * FRAME_SECONDS)
        assert speed > 100.0, speed
        here = m.at(frame)[0]
        assert m.die(frame) and m.thrown is not None
        far = math.dist(m.at(frame + 200)[0][:2], here[:2])
        want = min(C.MOST_FAR, speed * m.thrown.seconds / 2.0)
        assert abs(far - want) < 0.05 * want + 1.0, (far, want)      # all of it, not 0.15 of it
        assert far > 3.0 * 0.15 * want


def test_the_three_steps():
    """side: nothing moves, the side alone; run: it goes on, the hit does not move it; 1: both."""
    def fallen(step, runs):
        with Env(ALTA_ANIMALS="wander", ALTA_ANIMAL_GROUND="1", ALTA_CARCASS_FALL=step):
            assert C.mode() == ("all" if step == "1" else step) and C.enabled()
            m = one("wolf_tier2")
            frame = 200
            if runs:
                m.run(100, m.plan_run(100, 0.0, 6000.0))
                frame = 400
                m.at(frame)
            hit(m, frame, (0.0, -1.0))                               # from its left side to its right: it falls on its left
            here = m.at(frame)[0]
            assert m.die(frame)
            end = m.at(frame + 200)[0]
            return m, end[0] - here[0], end[1] - here[1]
    m, ahead, aside = fallen("side", True)
    assert m.thrown is None and (ahead, aside) == (0.0, 0.0) and m.tips["tip"] == -90.0, "side: it lies where it died"
    assert [m.at(f)[0] for f in (400, 410, 600)] == [m.at(400)[0]] * 3
    m, ahead, aside = fallen("run", True)
    assert m.thrown is not None and ahead > 30.0 and abs(aside) < 1e-6 and m.tips["tip"] == -90.0, (ahead, aside)
    m, ahead, aside = fallen("run", False)
    assert m.thrown is None and (ahead, aside) == (0.0, 0.0) and m.tips["tip"] == -90.0, "run: a standing one is not moved by the hit"
    m, ahead, aside = fallen("1", False)
    assert m.thrown is not None and aside < -50.0 and abs(ahead) < 1e-6 and m.tips["tip"] == -90.0
    for word in ("", "0", "off", "no", "sideways"):                 # a word that is none of the steps is off
        with Env(ALTA_ANIMALS="wander", ALTA_ANIMAL_GROUND="1", ALTA_CARCASS_FALL=word):
            assert C.mode() == "" and not C.enabled(), word
    with Env(ALTA_ANIMALS="wander", ALTA_ANIMAL_GROUND="1", ALTA_CARCASS_FALL="side"):
        elk = one("elk_cow_tier1")                                   # a falling clip of its own: this step changes nothing of it
        hit(elk, 200, (0.0, -1.0))
        assert elk.die(200) and elk.tips is None and elk.thrown is None


class _Fight:
    """As much of combat.Combat as carcass.note asks."""
    def __init__(self, mover, player=(0.0, -500.0, 100.0), place=(0.0, 0.0, 100.0)):
        from types import SimpleNamespace as N
        self.thing = N(entity=N(animal=mover), place=place, key="wolf_tier2")
        self.world = N(things={7: self.thing}, player=None if player is None else N(position=player))

    def full_health(self, thing):
        return 100.0

    def _next_frame(self):
        return 200


def test_who_hits_it():
    """The notes 6, 7 and 9 of the checker: the weapon of THIS hit, a command without a direction, an arrow."""
    with Env(ALTA_ANIMALS="wander", ALTA_ANIMAL_GROUND="1", ALTA_CARCASS_FALL="1"):
        def struck(weapon="unset", facts=None, player=(0.0, -500.0, 100.0), **hit_):
            m = one("wolf_tier2")
            f = _Fight(m, player)
            if weapon != "unset":
                f.last_weapon = weapon
            if facts:
                f.kill_facts = facts
            C.note(f, 7, hit_.pop("damage", 50.0), **hit_)
            return m.struck
        # a command names no direction: no weapon whatever was used last, and away from the player, wherever he stands
        for last in ("unset", "", "axe", "rifle_repeater", "shotgun_pump", "wooden_bow"):
            got = struck(last)
            assert got == (200, (0.0, 1.0), 0.5, False, 1, False), (last, got)
        assert struck(player=(300.0, 0.0, 100.0))[1] == (-1.0, 0.0)
        assert struck(player=None) is None and struck(player=(0.0, 0.0, 500.0)) is None, "nobody there, or right above: no push"
        # a real hit names its direction
        way = dict(direction=(1.0, 0.0, 0.0))
        assert struck("", **way)[5] is True and struck("axe_t2", **way)[5] is True and struck("spear", **way)[5] is True
        assert struck("rifle_repeater", **way) == (200, (1.0, 0.0), 0.5, False, 1, False)
        assert struck("unset", **way)[5] is False, "nothing used yet in this game is no hand weapon"
        assert struck("", {"damage_type": "Trample", "mounted": True}, **way)[5] is False, "trampling is no hand weapon"
        assert struck("shotgun_pump", pellets=1, **way)[4] == 2 and struck("shotgun_pump", pellets=9, **way)[4] == 9
        assert struck("rifle_repeater", pellets=3, **way)[4] == 1, "a gun without pellets is no shotgun"
        assert struck("wooden_bow", **way) is None and struck("recurve_bow", **way) is None, "READ state 37: an arrow's kill is played"
        assert struck("rifle_repeater", direction=(0.0, 0.0, -1.0)) is None, "straight down: no side"
        # the newest hit counts: an arrow after a bullet takes the bullet's push away
        m = one("wolf_tier2")
        f = _Fight(m)
        f.last_weapon = "rifle_repeater"
        C.note(f, 7, 50.0, False, (1.0, 0.0, 0.0))
        assert m.struck is not None
        f.last_weapon = "wooden_bow"
        C.note(f, 7, 50.0, False, (1.0, 0.0, 0.0))
        assert m.struck is None and m.die(200) and m.thrown is None and m.tips["tip"] == 90.0
        # every weapon the server has is one of the three kinds
        from ds.world import weapons
        assert {k for k in K.SHOTS if any(a.startswith("arrows") for a in weapons.FITS.get(k, ()))} == {"wooden_bow", "recurve_bow"}
        assert {k for k, s in K.SHOTS.items() if s.rings} == {"shotgun_pump", "shotgun_double_barrel"}


def test_it_goes_on_slows_down_and_rests():
    with Env(ALTA_ANIMALS="wander", ALTA_ANIMAL_GROUND="1", ALTA_CARCASS_FALL="1"):
        m = one("wolf_tier2")
        steps = m.plan_run(100, 0.0, 6000.0)
        m.run(100, steps)
        m.at(400)
        speed = math.dist(m.at(400)[0][:2], m.at(395)[0][:2]) / (5 * FRAME_SECONDS)
        assert speed > 500, speed                                    # it gallops
        died_at = m.at(400)[0]
        assert m.die(400) and m.dead and m.thrown is not None
        far = [math.dist(m.at(400 + n)[0][:2], died_at[:2]) for n in range(0, 80)]
        assert far[0] == 0.0 and all(b >= a for a, b in zip(far, far[1:])), "never back"
        steps_ = [b - a for a, b in zip(far, far[1:])]
        assert all(b <= a + 1e-6 for a, b in zip(steps_, steps_[1:])), "slower and slower"
        rests = round(m.thrown.seconds / FRAME_SECONDS) + 1
        assert far[rests] == far[-1] and 30.0 < far[-1] <= C.MOST_FAR + 1e-6, far[-1]
        assert abs(far[-1] - min(C.MOST_FAR, speed * m.thrown.seconds / 2)) < 30.0, (far[-1], speed)
        assert m.at(410) == m.at(410) and m.at(405)[0] != m.at(410)[0], "the same answer for the same frame, a past one too"
        # ahead, not aside: it ran along yaw 0
        end = m.at(480)[0]
        assert end[0] - died_at[0] > 0.9 * far[-1] and abs(end[1] - died_at[1]) < 0.3 * far[-1]
        assert end[2] == 100.0


def test_the_hit_pushes_and_chooses_the_side():
    with Env(ALTA_ANIMALS="wander", ALTA_ANIMAL_GROUND="1", ALTA_CARCASS_FALL="1"):
        usual = footing.fall_of(animals.table()["creatures"]["wolf_tier2"])
        assert usual["tip"] == 90.0 and usual["lift"] > 0
        right, left, along, none = (one("wolf_tier2") for _ in range(4))
        hit(right, 200, (0.0, 1.0)), hit(left, 200, (0.0, -1.0)), hit(along, 200, (1.0, 0.0))
        for m in (right, left, along, none):
            assert m.die(200)
        assert right.tips["tip"] == 90.0 and right.at(300)[0][1] > 50.0 and abs(right.at(300)[0][0]) < 1e-6
        assert left.tips["tip"] == -90.0 and left.tips["lift"] == -usual["lift"] and left.at(300)[0][1] < -50.0
        assert along.tips["tip"] == 90.0 and along.at(300)[0][0] > 50.0, "a push along the body keeps the side it had"
        assert none.thrown is None and none.tips == usual and none.at(300)[0] == none.at(200)[0], "nobody hit it, it stood: as before"
        assert usual == footing.fall_of(animals.table()["creatures"]["wolf_tier2"]), "the table itself is not changed"
        # both lie ON the ground, on the side the push went to (footing.lie)
        (_, _, zr), (_, _, roll_r) = footing.of(right, right.at(300)[0], 0.0, 300)
        (_, _, zl), (_, _, roll_l) = footing.of(left, left.at(300)[0], 0.0, 300)
        assert abs(zr - zl) < 1e-6 and zr > 100.0 and abs(roll_r - 90.0) < 1e-6 and abs(roll_l + 90.0) < 1e-6, (zr, zl, roll_r, roll_l)
        # an old hit is not the one that kills
        old = one("wolf_tier2")
        hit(old, 100, (0.0, -1.0))
        old.die(200)
        assert old.thrown is None and old.tips["tip"] == 90.0


def test_heavy_ones_move_less_and_nothing_flies():
    with Env(ALTA_ANIMALS="wander", ALTA_ANIMAL_GROUND="1", ALTA_CARCASS_FALL="1"):
        far = {}
        for key in ("bear_tier2", "bison_tier2", "wolf_tier2", "coyote_tier1", "boar_tier1", "cougar_tier3", "elk_cow_tier1"):
            m = one(key)
            hit(m, 200, (0.0, 1.0), part=5.0)
            m.die(200)
            far[key] = math.dist(m.at(400)[0][:2], (0.0, 0.0))
            assert C.weight(m) >= C.LIGHTEST and far[key] <= C.MOST_PUSHED + 1e-6, (key, far[key])
        assert far["bison_tier2"] < far["bear_tier2"] < far["wolf_tier2"] <= far["coyote_tier1"], far
        assert 150 < C.weight(one("bear_tier2")) < 500, C.weight(one("bear_tier2"))
        m = one("coyote_tier1")                                      # a shot AND a gallop: never more than MOST_FAR
        m.run(100, m.plan_run(100, 0.0, 6000.0))
        hit(m, 400, (1.0, 0.0), part=5.0)
        here = m.at(400)[0]
        m.die(400)
        assert math.dist(m.at(600)[0][:2], here[:2]) <= C.MOST_FAR + 1e-6


def test_what_does_not_fall_does_not_glide_and_a_moved_one_stays():
    with Env(ALTA_ANIMALS="wander", ALTA_CARCASS_FALL="1"):          # no ALTA_ANIMAL_GROUND: a wolf has no falling clip
        m = one("wolf_tier2")
        m.run(100, m.plan_run(100, 0.0, 6000.0))
        hit(m, 400, (0.0, 1.0))
        assert not m.die(400) and m.thrown is None and m.at(400)[0] == m.at(500)[0]
        elk = one("elk_cow_tier1")                                   # it has a clip of its own: it is carried, and keeps its side
        hit(elk, 200, (0.0, -1.0))
        assert elk.die(200) and elk.tips is None and elk.thrown is not None and elk.at(300)[0][1] < -20.0
    with Env(ALTA_ANIMALS="wander", ALTA_ANIMAL_GROUND="1", ALTA_CARCASS_FALL="1"):
        m = one("wolf_tier2")
        hit(m, 200, (0.0, 1.0))
        m.die(200)
        assert m.at(300)[0][1] > 50.0
        m._settle((5000.0, 5000.0, 100.0), 0.0, 300)                 # somebody put the dead one elsewhere (Simulation.move_thing)
        assert m.at(301)[0][:2] == (5000.0, 5000.0) == m.at(900)[0][:2]


def test_it_follows_the_ground():
    def hill(x, y):
        return 100.0 + 0.2 * y
    hill.distance = lambda x, y: 0.0
    with Env(ALTA_ANIMALS="wander", ALTA_ANIMAL_GROUND="1", ALTA_CARCASS_FALL="1"):
        m = one("wolf_tier2", ground=hill)
        hit(m, 200, (0.0, 1.0))
        m.die(200)
        x, y, z = m.at(300)[0]
        assert y > 50.0 and abs(z - hill(x, y)) < 1e-6


def test_off_the_reckoning_is_not_asked():
    with Env(ALTA_ANIMALS="wander", ALTA_ANIMAL_GROUND="1"):
        m, same = one("wolf_tier2"), one("wolf_tier2")
        m.run(100, m.plan_run(100, 0.0, 6000.0)), same.run(100, same.plan_run(100, 0.0, 6000.0))
        hit(m, 400, (0.0, -1.0))
        real, C._thrown = C._thrown, lambda *a: (_ for _ in ()).throw(AssertionError("asked"))
        try:
            m.die(400), same.die(400)
        finally:
            C._thrown = real
        assert m.thrown is None and m.tips == same.tips and m.tips["tip"] == 90.0
        assert [m.at(f) for f in (400, 420, 500)] == [same.at(f) for f in (400, 420, 500)] and m.at(400)[0] == m.at(500)[0]


# --- the bear of the area ---------------------------------------------------------------------------------------------------
def test_the_bear_of_each_danger():
    with Env():
        assert B.hunters(wildlife.HUNTERS) == wildlife.HUNTERS and B.at_home("bear_tier3", flat, (0, 0, 0)) is flat
    with Env(ALTA_BEAR_TIERS="1"):
        text = B.hunters(wildlife.HUNTERS)
        assert text == "coyote_tier1*1;boar_tier1*2;wolf_tier2*2;bear_tier2*1;bear_tier3*1;bear_tier4*1;cougar_tier3*1", text
        assert B.at_home("wolf_tier2", flat, (0, 0, 0)) is flat and B.at_home("bear_tier2", None, (0, 0, 0)) is None
        from ds.world import spawns, zones
        assert all(f"bear_tier{t}" in spawns.RECIPES for t in B.TIERS)
        start = (-281000.0, -88000.0, 0.0)
        areas = zones.Zones.load(start)
        if areas is None:
            print("  (no map of the areas here: the homes are not tried)")
            return
        homes = {t: B.at_home(f"bear_tier{t}", lambda x, y: True, start) for t in B.TIERS}
        rng, seen = random.Random(3), {}
        for _ in range(4000):
            x, y = start[0] + rng.uniform(-3e5, 3e5), start[1] + rng.uniform(-3e5, 3e5)
            tier = areas.facts(x, y).get("tier")
            seen[tier] = seen.get(tier, 0) + 1
            assert [t for t in B.TIERS if homes[t](x, y)] == ([tier] if tier in B.TIERS else []), (x, y, tier)
        print(f"  places tried by danger: {dict(sorted((str(k), v) for k, v in seen.items()))}")
        assert any(t in seen for t in B.TIERS)


def test_the_wild_has_them_and_off_is_as_before():
    def kinds(**env):
        with Started(**{**HUNT, "ALTA_WILDLIFE": "1", "ALTA_ANIMAL_ATTACK": "1", **env}) as g:
            life = getattr(g.server.world, "life", None)
            assert life is not None and not [line for line in g.faults.lines if "left out" in line], g.faults.lines
            return len(life.managers)
    before, with_it = kinds(), kinds(ALTA_BEAR_TIERS="1")
    assert with_it == before + len(B.TIERS) - 1, (before, with_it)
    real = B.hunters, B.at_home
    B.hunters, B.at_home = (lambda text: text), (lambda name, home, start: home)
    try:
        assert kinds() == before
    finally:
        B.hunters, B.at_home = real
    print(f"  kinds that live in the wild: {before}, with the bears of every danger {with_it}")


# --- the whole server: a bear from the shot to the backpack -------------------------------------------------------------------
def bear(g, off=700.0, key="bear_tier2"):
    s = g.server
    g.game.call(*view_call(*up(s.world.player.position)))
    g.play(seconds=0.5)
    said = g.say(f"/spawn {key}@{off:g},0", 1.0)
    number = max(n for n, t in s.world.things.items() if t.key == key)
    assert s.world.things[number].kind == "animal", said
    return number


def beside(g, number, away=150.0):
    s = g.server
    x, y, z = s.world.things[number].place
    px, py, _ = s.world.player.position
    far = math.dist((px, py), (x, y)) or 1.0
    to = (x + (px - x) / far * away, y + (py - y) / far * away, z)
    assert s.world.move_player(to)
    for _ in range(3):
        g.game.call(*view_call(*up(to)))
        g.play(seconds=0.4)


def test_the_servers_own_guns_move_a_bear_a_hand_and_a_doe_a_stride():
    """Fault 1 of the checker: the distances of a real hunt, each animal shot until it dies (not one hit of 5000)."""
    with Started(**ON) as g:
        s = g.server
        g.say("/freezeai on", 0.3)

        def hunted(key, gun, pellets=1):
            number = bear(g, key=key)
            thing = s.world.things[number]
            stood, shots = tuple(thing.place), 0
            s.combat.last_weapon = gun                               # as combat._fire sets it for every shot
            while number not in s.combat.dead:
                assert s.combat.strike(number, K.SHOTS[gun].damage * pellets, False, (0.0, 1.0, 0.0), pellets) and shots < 200
                shots += 1
                g.play(seconds=0.1)
            g.play(seconds=1.5)
            gone = (thing.place[0] - stood[0], thing.place[1] - stood[1])
            s.world.remove_thing(number)
            g.play(seconds=0.2)
            return math.hypot(*gone), gone, shots
        far = {}
        for key, gun, pellets in (("bear_tier2", "rifle_repeater", 1), ("bear_tier2", "powder_rifle", 1), ("bear_tier2", "shotgun_pump", 9),
                                  ("bison_tier2", "rifle_repeater", 1), ("wolf_tier2", "rifle_repeater", 1), ("doe", "rifle_repeater", 1),
                                  ("wolf_tier2", "recurve_bow", 1)):
            far[key, gun], gone, shots = hunted(key, gun, pellets)
            # away from the shooter; the lying body also settles on the slope, by less than half a centimetre to the side
            assert far[key, gun] < 1.0 or gone[1] > far[key, gun] - max(0.05, 0.01 * far[key, gun]), (key, gun, gone)
            print(f"  {key} with {gun}: {shots} hits, the body moved {far[key, gun]:.1f} units")
        assert 3.0 < far["bear_tier2", "rifle_repeater"] < 8.0 and 8.0 < far["bear_tier2", "powder_rifle"] < 13.0, far
        assert far["bear_tier2", "shotgun_pump"] < far["bear_tier2", "rifle_repeater"], far       # 180 of 900 through 1.75
        assert far["bison_tier2", "rifle_repeater"] < 5.0 and 100.0 < far["wolf_tier2", "rifle_repeater"] <= C.MOST_PUSHED
        assert abs(far["doe", "rifle_repeater"] - C.MOST_PUSHED) < 1.0, "a light one gets the most there is from any gun"
        # an arrow does not push (a rifle: 112.8); what is left is the jerk of the hits before, which it was still in
        assert far["wolf_tier2", "recurve_bow"] < 2.0, far
        # the chat's /kill: the whole impulse, away from the player, whatever was used last (hidden run 1)
        for last in ("", "rifle_repeater"):
            s.combat.last_weapon = last
            number = bear(g)
            thing = s.world.things[number]
            stood, (px, py, _) = tuple(thing.place), s.world.player.position
            assert "dead" in g.say(f"/kill {number}", 0.2)
            g.play(seconds=1.5)
            away = math.dist(thing.place[:2], (px, py)) - math.dist(stood[:2], (px, py))
            gone = math.dist(thing.place[:2], stood[:2])
            assert 30.0 < gone < 36.0 and away > 0.99 * gone, (last, gone, away)
            s.world.remove_thing(number)
        assert not g.faults.lines, g.faults.lines
        print(f"  /kill moves a bear {gone:.1f} units away from the player")


def test_a_bear_is_shot_falls_and_is_skinned():
    with Started(**ON) as g:
        s, said = g.server, []
        s.gather.say = (lambda real: lambda text: (said.append(text), real(text))[1])(s.gather.say)
        assert hooks.on(s.combat, "strike").has(C.NAME)
        g.say("/clearinventory", 0.5)
        number = bear(g)
        thing = s.world.things[number]
        mover, stood = thing.entity.animal, tuple(thing.place)
        px, py, _ = s.world.player.position
        away = ((stood[0] - px) / math.dist(stood[:2], (px, py)), (stood[1] - py) / math.dist(stood[:2], (px, py)), 0.0)
        assert s.combat.strike(number, 100.0, False, away) and not mover.dead and mover.thrown is None       # hurt, not dead
        assert s.combat.strike(number, 5000.0, False, away) and mover.dead and number in s.combat.dead
        g.play(seconds=2.0)
        lies = tuple(thing.place)
        gone = math.dist(lies[:2], stood[:2])
        ahead = (lies[0] - stood[0]) * away[0] + (lies[1] - stood[1]) * away[1]
        assert mover.thrown is not None and 5.0 < gone <= C.MOST_PUSHED + 1.0 and ahead > 0.9 * gone, (gone, ahead)
        assert abs(abs(thing.entity.rotation[2]) - 90.0) < 41.0, thing.entity.rotation      # on its side, along the ground
        g.play(seconds=1.0)
        assert tuple(thing.place) == lies, "it rests"
        # no knife: F does nothing but say so
        beside(g, number)
        g.play(F, seconds=5.6)
        g.play(seconds=0.5)
        assert number in s.world.things and not s.gather.skinned and any("skinning knife" in t for t in said), said
        assert not any(k in g.bag() for k in BEAR_GIVES), g.bag()
        # with the knife: let go too early, then the whole 5 seconds
        assert not g.say(f"/give {KNIFE}", 1.0).startswith("Not done")
        g.play(F, seconds=2.0)
        g.play(seconds=0.5)
        assert number in s.world.things and not s.gather.skinned, "READ ResetOnRelease: let go, and it begins anew"
        g.play(F, seconds=5.6)
        g.play(seconds=3.0)
        assert s.gather.skinned == {number} and number not in s.world.things, said
        bag = g.bag()
        assert all(bag.get(k, 0) > 0 for k in BEAR_GIVES), bag
        assert 8 <= bag["animal_hide"] <= 10 * 2 and 5 <= bag["bone"] <= 8 * 2 and 10 <= bag["animal_fat"] <= 14 * 2, bag
        assert not g.faults.lines, g.faults.lines
        print(f"  the bear went {gone:.0f} units with the shot and gave {({k: bag[k] for k in BEAR_GIVES})}")


def test_every_bear_gives_the_games_own_table():
    with Started(**ON) as g:
        s = g.server
        for key, hide in (("bear_tier2", "animal_hide"), ("bear_tier3", "animal_hide_pristine"), ("bear_tier4", "animal_hide_pristine")):
            number = bear(g, key=key)
            name, table, tier = s.gather._animal(number)
            assert (name, table, tier) == ("bear", "LootTable_Skinning_Bear", int(key[-1])), (name, table, tier)
            won = G.roll(table, random.Random(1), tier, {})
            assert hide in won and {"bone", "animal_fat", "sinew", "tough_meat"} <= set(won), won
            s.world.remove_thing(number)
        assert not g.faults.lines, g.faults.lines


def _kept(name, **env):
    """The bear dies, they leave; they come back and skin it; the server stops and starts: what was won is there once."""
    env = {**ON, "ALTA_TRADE": "1", "ALTA_SAVE_WORLD": "1", "ALTA_GIVE": "1", **env}
    kept = bool(env.get("ALTA_WORLD_START"))

    def have(v):
        out = {}
        for _, key, n in (*v.world.bag.slots.values(), *getattr(v.s.giver, "waiting", ())):
            out[key] = out.get(key, 0) + n
        return out

    with Clock() as clock:
        v = One(name, clock, **env)
        v.join(seconds=3.0)
        x, y, z = v.world.player.position
        v.s._command("/clearinventory"), v.s._command(f"/give {KNIFE}")
        v.play(None, 1.0)
        v.s._command("/spawn bear_tier2@600,0")
        v.play(None, 1.0)
        number = max(n for n, t in v.world.things.items() if t.key == "bear_tier2")
        assert v.s.combat.strike(number, 5000.0, False, (1.0, 0.0, 0.0))
        v.play(None, 2.0)
        lies = tuple(v.world.things[number].place)
        v.leave()
        if not kept:                                                 # a new world each time: the body is not there again,
            v.join(place=False, seconds=3.0)                         # and nothing of it is in the backpack either
            assert not any(k in have(v) for k in BEAR_GIVES) and have(v).get(KNIFE) == 1, have(v)
            assert v.s.world_errors == 0
            v.leave()
            return
        v.join(place=False, seconds=3.0)                             # a kept world: it lies where it fell
        assert number in v.world.things and tuple(v.world.things[number].place) == lies and number in v.s.combat.dead
        to = (lies[0] - 150.0, lies[1], lies[2])
        v.world.move_player(to)
        v.play(to, 1.0)
        v.play(None, 5.6, F)
        v.play(None, 3.0)
        won = {k: have(v).get(k, 0) for k in BEAR_GIVES}
        assert number not in v.world.things and all(won.values()), (won, have(v))
        v.leave()
        v.join(place=False, seconds=3.0)                             # joined again: once, not twice, and no body
        assert {k: have(v).get(k, 0) for k in BEAR_GIVES} == won and number not in v.world.things
        v.play(None, 5.6, F)
        assert {k: have(v).get(k, 0) for k in BEAR_GIVES} == won and v.s.world_errors == 0
        v.leave()
    with Clock() as clock:                                           # the server stops and starts
        v = One(name, clock, **env)
        v.join(place=False, seconds=3.0)
        assert {k: have(v).get(k, 0) for k in BEAR_GIVES} == won and have(v).get(KNIFE) == 1, have(v)
        v.leave()


def test_left_and_joined_again():
    _kept("carcass_new")
    print("  a new world each time: OK")


def test_the_same_in_a_kept_world_and_after_a_restart():
    _kept("carcass_kept", **KEPT)
    print("  kept world, rejoin, restart: OK")


def _records(**env):
    """Every record of every message while a wolf and a bear are shot and lie."""
    with Records() as seen, Started(**{**HUNT, **env}) as g:
        s = g.server
        random.seed(5)
        out = []
        for key, part in (("wolf_tier2", 5000.0), ("bear_tier2", 5000.0)):
            number = bear(g, key=key)
            s.combat.strike(number, 20.0, False, (0.0, 1.0, 0.0))
            g.play(seconds=0.3)
            s.combat.strike(number, part, False, (0.0, -1.0, 0.0))
            g.play(seconds=2.0)
            out.append(tuple(s.world.things[number].place))
        assert not g.faults.lines, g.faults.lines
        return [rows for _, rows in seen.by.values()], out


def test_off_nothing_changes():
    """Without the switch every record of every message is what it is when carcass.py is not asked at all."""
    off = _records()
    real = C.thrown, C.place, C.joined, carcass_stays.time, carcass_sack.left
    C.thrown, C.place, C.joined = (lambda mover, frame, tips: (None, tips)), (lambda mover, frame, lies: lies), (lambda server: False)
    carcass_stays.time, carcass_sack.left = (lambda combat, thing, before: before), (lambda *a: False)
    try:
        without = _records()
    finally:
        C.thrown, C.place, C.joined, carcass_stays.time, carcass_sack.left = real
    assert off == without and off[1][0] is not None
    on = _records(ALTA_CARCASS_FALL="1")
    assert on[1] != off[1], "and with it they lie elsewhere"
    print(f"  off: the same records in {sum(len(rows) for rows in off[0])} messages; on: other places")


def test_what_it_costs():
    """The largest sum of the records of one message, with and without: it moves as long as it tipped over before."""
    def most(**env):
        rows = _records(**env)[0]
        return max(sum(bits for bits, _ in rec.values()) for conn in rows for _, rec, _ in conn)
    off, on = most(), most(ALTA_CARCASS_FALL="1")
    print(f"  bits of the records of the largest message: off {off}, on {on}")
    assert on <= off + 64, (off, on)


def test_with_all_that_the_owner_has_on():
    text = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "switches/base_switches.bat"),
                encoding="utf-8", errors="replace").read()
    env = dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', text, re.M))
    for name in ("ALTA_SAVE", "ALTA_WORLD_PACKETS"):
        env.pop(name, None)
    with Started(**{**env, "ALTA_CARCASS_FALL": "1", "ALTA_BEAR_TIERS": "1"}) as g:
        s = g.server
        assert hooks.on(s.combat, "strike").has(C.NAME)
        number = bear(g)
        thing = s.world.things[number]
        stood = tuple(thing.place)
        assert s.combat.strike(number, 5000.0, False, (0.0, 1.0, 0.0))
        g.play(seconds=2.0)
        assert thing.entity.animal.dead and tuple(thing.place) != stood and number in s.world.things
        ours = [line for line in g.faults.lines if "CARCASS" in line or "carcass" in line or "bear_country" in line]
        assert not ours, ours
        print(f"  with the start file: the bear lies {math.dist(thing.place[:2], stood[:2]):.0f} units from where it stood; "
              f"{len(g.faults.lines)} warnings of other parts")


if __name__ == "__main__":
    wanted = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not wanted or any(w in name for w in wanted)):
            print(name)
            test()
    print("ALL PASS")
