"""How animals behave beyond "it sees you and comes" (ds/world/animal_ways.py, animal_hunt.py).
Run: PYTHONPATH=. python tests/test_animal_ways.py [part of a name]"""
import hashlib
import json
import math
import os
import random
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import animal_hunt as H, animal_ways as W, animals as A, events, foliage, mounts, population, predators as B, prey as Y  # noqa: E402
from ds.world.grid import Grid  # noqa: E402
from test_combat import START, at_ease, game  # noqa: E402
from test_prey import Flat, live, phase  # noqa: E402

BOTH = {"ALTA_ANIMALS": "wander", "ALTA_COMBAT_ANIMALS": "1", "ALTA_ANIMAL_ATTACK": "1", "ALTA_ANIMAL_FLEE": "1"}


def on(words, **more):
    return at_ease(**{**BOTH, "ALTA_ANIMAL_WAYS": words, **more})


def land(*spawns, seed=1, roam=False, sea=-math.inf):
    """-> (world, combat, predators, prey, the animals). The player stands at START and is hard to kill."""
    world, fight, _, _ = game(*spawns)
    them = list(world.things.values())
    for t in them:
        t.entity.animal.heights = t.entity.animal.ground = Flat(sea)
        t.entity.animal.roam = roam
    beasts, shy = B.Predators(world, fight, random.Random(seed)), Y.Prey(world, fight, random.Random(seed))
    if beasts.ways:
        beasts.ways.rng = random.Random(seed)
    world.reports, world.hits = 1, []

    def hurt(amount, why="", kind="", now=None):
        world.hits.append((world.clock, amount))
        return 100.0
    world.apply_damage = world.hurt = hurt
    return world, fight, beasts, shy, them


def fine(*minds):
    for m in minds:
        assert not m._faults, m._faults


def mover(thing):
    return thing.entity.animal


def far(world, thing, place=None):
    return math.dist(mover(thing).at(world.producer.frame_index)[0][:2], (place or world.player.position)[:2])


def until(world, true, seconds, dt=0.2):
    for n in range(int(seconds / dt)):
        if true():
            return n * dt
        live(world, dt)
    return None


# --- stalk -----------------------------------------------------------------------------------------------------------------------
def creeping(name, away=2200, seed=1):
    world, fight, beasts, shy, (one,) = land(f"{name}+@{away},0,0,180", seed=seed)
    got = until(world, lambda: phase(one) in ("stalk", "chase"), 12)
    assert got is not None, phase(one)
    return world, fight, beasts, one


def test_a_cat_creeps_up_and_then_comes():
    with on("stalk"):
        for name, speed in (("cougar_tier3", 120.0), ("coyote_tier1", 80.0), ("jaguar_tier3", 120.0)):
            world, _, beasts, one = creeping(name)
            assert phase(one) == "stalk", (name, phase(one))
            live(world, 1.5)
            a, clip = mover(one).at(world.producer.frame_index)[0], mover(one).at(world.producer.frame_index)[2]
            live(world, 1.0)
            b = mover(one).at(world.producer.frame_index)[0]
            assert abs(math.dist(a[:2], b[:2]) - speed) < 0.15 * speed, (name, math.dist(a[:2], b[:2]))
            assert clip["clip"] == mover(one).gait["walk"]["clip"], "a clip that is sent already"
            assert until(world, lambda: phase(one) == "chase", 30) is not None
            assert 1_400 < far(world, one) < 2_400, far(world, one)
            assert until(world, lambda: len(world.hits) > 0, 15) is not None, "and then it bites"
            fine(beasts)
    print("coyote and cats creep up on you, slowly, then run in and bite: OK")


def test_who_never_creeps_and_how_often_a_wolf():
    with on("stalk"):
        for name in ("bobcat_tier1", "boar_tier1"):
            assert phase(creeping(name)[3]) == "chase", name
        crept = sum(phase(creeping("wolf_tier2", seed=n)[3]) == "stalk" for n in range(24))
        assert 3 <= crept <= 14, crept
        assert phase(creeping("cougar_tier3", 1700)[3]) == "chase", "too near for creeping"
    with on(""):
        assert phase(creeping("cougar_tier3")[3]) == "chase"
    print("bobcat and boar never creep, a wolf one time in three, nobody without the switch: OK")


def test_what_ends_a_creep():
    with on("stalk"):
        seed = next(n for n in range(40) if phase(creeping("wolf_tier2", seed=n)[3]) == "stalk")
        world, fight, beasts, one = creeping("wolf_tier2", seed=seed)
        live(world, 0.5)
        ways = beasts.ways
        ways.aimed_at = lambda place: True
        took = until(world, lambda: phase(one) == "chase", 6)
        assert took is not None and took <= 3.6, took                     # READ: 0.1 to 3 seconds of being aimed at
        world, fight, beasts, one = creeping("cougar_tier3")
        x, y, z = mover(one).at(world.producer.frame_index)[0]
        ex, ey, ez = fight.eye()
        fight.feed_input(math.degrees(math.atan2(z + 60 - ez, math.dist((x, y), (ex, ey)))), math.degrees(math.atan2(y - ey, x - ex)))
        assert beasts.ways.aimed_at((x, y, z)) == bool(fight.anim.aiming)
        fight._alarm("shot", fight.eye(), None)
        assert beasts.ways.whizzed((x, y, z)) and not beasts.ways.whizzed((x, y + 900.0, z))
        live(world, 0.5)
        assert phase(one) == "chase"
        world, fight, beasts, one = creeping("cougar_tier3")
        fight.strike(one.number, 5.0)
        assert until(world, lambda: phase(one) == "chase", 3) is not None
        world, _, beasts, one = creeping("cougar_tier3")                  # who lies on the ground is no prey any more
        world.health.current = 0.0
        live(world, 1.0)
        assert phase(one) in ("return", "calm"), phase(one)
        fine(beasts)
    print("aiming at it, a near shot, a hit: it comes at once; and it lets the dead be: OK")


def test_the_clips_of_their_own_word():
    with on("1"):
        assert W.words() == frozenset(W.WORDS)
    with on("1,clips"):
        assert "clips" in W.words() and "hunt" in W.words()
        world, _, beasts, one = creeping("cougar_tier3")
        live(world, 1.0)
        assert mover(one).at(world.producer.frame_index)[2]["clip"].endswith("CLP_WILD_Cougar_Stalk_F.CLP_WILD_Cougar_Stalk_F")
        fine(beasts)
    with on("nonsense"):
        assert not W.words() and land("doe+@2000,0,0,180")[2].ways is None
    print("the game's own creeping clips only with the word clips: OK")


# --- camp ------------------------------------------------------------------------------------------------------------------------
def test_it_waits_at_your_coffin():
    with on("camp"):
        world, _, beasts, _, (wolf, coyote_far) = land("wolf_tier2+@1500,0,0,180", "coyote_tier1+@9000,0,0,180")
        until(world, lambda: world.hits, 20)
        world.health.current = 0.0
        live(world, 3.0)
        assert phase(wolf) == "camp" and phase(coyote_far) == "calm" and beasts.ways.camped == 1
        ring, moved = [], 0.0
        last = mover(wolf).at(world.producer.frame_index)[0]
        for _ in range(100):
            live(world, 1.0)
            here = mover(wolf).at(world.producer.frame_index)[0]
            moved, last = moved + math.dist(here[:2], last[:2]), here
            ring.append(far(world, wolf, START))
            assert phase(wolf) == "camp"
        assert moved > 1500 and max(ring) < 3_700 and min(ring[60:]) > 900, (moved, min(ring[60:]), max(ring))
        live(world, 60.0)
        assert phase(wolf) == "calm"
        fine(beasts)
        # he comes back for his things while it waits
        world, _, beasts, _, (wolf,) = land("wolf_tier2+@1500,0,0,180")
        until(world, lambda: world.hits, 20)
        world.health.current = 0.0
        live(world, 30.0)
        assert phase(wolf) == "camp"
        world.health.current = 100.0
        n = len(world.hits)
        assert until(world, lambda: phase(wolf) in ("threat", "chase"), 60) is not None
        assert until(world, lambda: len(world.hits) > n, 30) is not None
        fine(beasts)
    with on(""):
        world, _, beasts, _, (wolf,) = land("wolf_tier2+@1500,0,0,180")
        until(world, lambda: world.hits, 20)
        world.health.current = 0.0
        live(world, 5.0)
        assert phase(wolf) in ("return", "calm")
    print("a wolf that killed you walks round your coffin for two minutes and takes you again when you come: OK")


# --- repel -----------------------------------------------------------------------------------------------------------------------
class Claim(NS):
    def holds(self, x, y):
        return abs(x - self.place[0]) <= self.half and abs(y - self.place[1]) <= self.half


def settle(world, *claims, houses=()):
    world.placing = NS(building=NS(claims=lambda: list(claims), footprints=lambda: list(houses)))


def test_no_predator_stays_on_your_land():
    with on("repel"):
        x, y, z = START
        ranch, tent = Claim(kind="ranch", place=(x + 30_000.0, y, z), half=4_000.0), Claim(kind="tent", place=(x + 30_000.0, y, z), half=800.0)
        spawns = "wolf_tier2+@31000,0,0,0", "doe+@31000,900,0,0", "boar_tier1+@30900,-900,0,0"
        world, _, beasts, shy, (wolf, doe, boar) = land(*spawns)
        settle(world, ranch)
        live(world, 1.0)
        assert phase(wolf) == "repelled" and phase(doe) == "calm" and phase(boar) == "calm"
        assert until(world, lambda: phase(wolf) == "calm", 60) is not None
        assert far(world, wolf, ranch.place) > math.sqrt(2) * 4_000 + 500 and beasts.ways.repelled == 1
        live(world, 5.0)
        assert phase(wolf) == "calm"
        assert W.no_birth(x + 30_000.0 + 6_100.0, y) and not W.no_birth(x + 30_000.0 + 6_200.0, y)
        fine(beasts, shy)
        world, _, beasts, _, (wolf, *_) = land(*spawns)                    # a tent whose owner is away keeps nobody off
        settle(world, tent)
        live(world, 2.0)
        assert phase(wolf) == "calm" and not W.no_birth(x + 30_000.0, y)
        # one that is after you goes on, claim or not
        world, _, beasts, _, (wolf,) = land("wolf_tier2+@1500,0,0,180")
        settle(world, Claim(kind="ranch", place=START, half=4_000.0))
        assert until(world, lambda: phase(wolf) == "repelled", 2) is not None          # it had not seen him yet
        world, _, beasts, _, (wolf,) = land("wolf_tier2+@1500,0,0,180")
        assert until(world, lambda: phase(wolf) == "chase", 20) is not None
        settle(world, Claim(kind="ranch", place=START, half=4_000.0))
        assert until(world, lambda: world.hits, 20) is not None
        # his own tent, and a minute after he left it
        world, *_ = land("doe+@9000,0,0,0")
        settle(world, Claim(kind="tent", place=START, half=800.0))
        assert W.no_birth(x + 1_600.0, y) and not W.no_birth(x + 1_700.0, y)
        world.player.position = (x + 5_000.0, y, z)
        live(world, 50.0)
        assert W.no_birth(x, y)
        live(world, 15.0)
        assert not W.no_birth(x, y)
    with on(""):
        assert not W.no_birth(x, y)
    print("wolves leave a ranch, deer and boar may stay, a tent counts while you are there: OK")


def test_nobody_is_born_on_your_land():
    def births():
        x, y, z = START
        born = []
        people = population.Population(Grid(5_000.0), 60, lambda px, py, clock: born.append((px, py)) or [], lambda px, py: True,
                                       inner=10_000.0, rng=random.Random(4))
        people.step(0.0, x, y)
        return born
    x, y, z = START
    with on("repel"):
        world, *_ = land("doe+@9000,0,0,0")
        free = births()
        settle(world, Claim(kind="ranch", place=(x + 9_000.0, y, z), half=4_000.0))
        live(world, 1.1)
        kept = births()
        middle = x + 9_000.0, y
        assert any(math.dist(p, middle) < 6_100 for p in free) and all(math.dist(p, middle) > 6_100 for p in kept)
        assert kept == [p for p in free if math.dist(p, middle) >= math.sqrt(2) * 4_000 + 500]
    with on(""):
        assert births() == free
    print("nothing is born on a ranch: OK")


# --- gear ------------------------------------------------------------------------------------------------------------------------
def wears(world, ignored=(), **stats):
    world._gameplay = NS(equipment=NS(ignored_by=lambda: dict.fromkeys(ignored, 1_250.0), stat=lambda name: stats.get(name, 0.0)))


def test_hat_cloak_and_tunic():
    with on("gear"):
        world, fight, beasts, shy, (wolf, bear) = land("wolf_tier2+@2200,0,0,180", "bear_tier2+@0,2200,0,-90")
        wears(world, ["Canines"])
        live(world, 12.0)
        assert phase(wolf) == "calm" and phase(bear) != "calm" and not beasts.ways._anyway
        fight.strike(wolf.number, 5.0)
        assert until(world, lambda: phase(wolf) in ("threat", "chase"), 2) is not None, "a hit: it knows you"
        world, fight, beasts, _, (wolf,) = land("wolf_tier2+@1200,0,0,180")
        wears(world, ["Canines"])
        assert until(world, lambda: phase(wolf) != "calm", 5) is not None, "too near"
        # the tunic: half as fast
        took = {}
        for share in (0.0, -0.5):
            world, _, beasts, _, (wolf,) = land("wolf_tier2+@2300,0,0,180")
            wears(world, AISightAcquireScalar=share, FootstepVolumeMulti=share)
            live(world, 0.3)
            took[share] = until(world, lambda: phase(wolf) != "calm", 30, 0.05)
            assert beasts.ways.heard == 1.0 + share and W.sight_share(world) == 1.0 + share
        assert 1.8 < (took[-0.5] + 0.3) / (took[0.0] + 0.3) < 2.2, took
        fine(beasts, shy)
    with on(""):
        assert W.sight_share(world) == 1.0
    print("hat, cloak and tunic do what the game says of them: OK")


# --- around ----------------------------------------------------------------------------------------------------------------------
def forest(trees=(), rocks=()):
    x, y, z = START
    path = Path(tempfile.mkdtemp()) / "places.json"
    path.write_text(json.dumps({
        "version": 1, "seed": 622, "areas": [[x, y, 40000.0, 7, "made up"]],
        "meshes": {"cottonwood_med_02": {"kind": "tree", "recipe": "DCR_ResourceNode_Wood_Cottonwood", "extent": [590.5, 589.8, 923.2]},
                   "rock_a": {"kind": "rock", "recipe": "DCR_ResourceNode_Stone", "extent": [300.0, 300.0, 300.0]}},
        "places": {"cottonwood_med_02": [[x + a, y + b, z, 1.0] for a, b in trees], "rock_a": [[x + a, y + b, z, 1.0] for a, b in rocks]}}),
        encoding="utf-8")
    foliage.FILE = path


def nearest(world, thing, spot, seconds):
    best = math.inf
    for _ in range(int(seconds / 0.04)):
        live(world, 0.04)
        best = min(best, math.dist(mover(thing).at(world.producer.frame_index)[0][:2], spot))
        if world.hits:
            break
    return best


def test_they_go_round_trunks_rocks_and_houses():
    real, (x, y, z) = foliage.FILE, START
    try:
        forest(rocks=[(1200.0, 0.0)])
        rock, r = (x + 1200.0, y), 300.0 * 0.6
        got = {}
        for words in ("around", ""):
            with on(words):
                world, _, beasts, _, (wolf,) = land("wolf_tier2+@2300,0,0,180")
                got[words] = nearest(world, wolf, rock, 25.0)
                assert world.hits, "it still gets there"
                fine(beasts)
        assert got["around"] > r > got[""], got
        with on("around"):
            forest(trees=[(1500.0, 0.0)], rocks=[(-300.0, 0.0)])
            world, _, beasts, _, _ = land("wolf_tier2+@2300,0,0,180")
            ways = beasts.ways
            assert not ways.clear(((x + 3000.0, y), (x + 1000.0, y))) and ways.clear(((x + 3000.0, y + 300.0), (x + 1000.0, y + 300.0)))
            assert ways.clear(((x + 1500.0, y), (x + 1000.0, y))), "what it stands in does not hold it"
            assert ways.walled((x - 700.0, y, z), START) and not ways.walled((x + 600.0, y, z), START), "no bite through a rock"
            forest()
            house = "House", x, y, 30.0, (-300.0, -200.0, 300.0, 200.0)
            settle(world, houses=[house])
            assert not ways.clear(((x + 900.0, y), (x - 900.0, y))) and ways.clear(((x + 900.0, y + 700.0), (x - 900.0, y + 700.0)))
            assert ways.walled((x + 500.0, y, z), START), "he is in the house"
            assert not ways.walled((x + 100.0, y, z), START), "both are"
            settle(world, houses=[("Camp", *house[1:])])
            assert ways.clear(((x + 900.0, y), (x - 900.0, y)))
            # a doe that wanders and one that flees
            forest(rocks=[(4000.0 + 700.0 * math.cos(a), 700.0 * math.sin(a)) for a in (0.5, 2.0, 4.0)])
            world, _, _, shy, (doe,) = land("doe+@4000,0,0,0", roam=True)
            rocks = [(t.x, t.y) for t in foliage.load().around(x + 4000.0, y, 2000.0, "rock")]
            assert len(rocks) == 3
            for n in range(300):
                live(world, 0.5)
                here = mover(doe).at(world.producer.frame_index)[0]
                assert min(math.dist(here[:2], p) for p in rocks) > r, n
            fine(shy)
    finally:
        foliage.FILE = real
    print("round rocks, trunks and houses, and no bite through them: OK")


# --- wounded ---------------------------------------------------------------------------------------------------------------------
def test_wounded_prey():
    from ds.world import sound
    cries, real = [], sound.cry
    try:
        sound.cry = lambda world, thing, what: cries.append((world.clock, thing.number, what))
        speeds = {}
        for words in ("wounded", ""):
            with on(words):
                for name, share in (("fox_grey_regional_color_variant", 0.5), ("rabbit_base", 0.5), ("raccoon", 0.5)):
                    cries.clear()
                    world, fight, _, shy, (one,) = land(f"{name}+@1500,0,0,180")
                    fight.strike(one.number, share * fight.full_health(one))
                    assert until(world, lambda: phase(one) == "flee", 6) is not None, (name, phase(one))
                    live(world, 1.5)
                    a = mover(one).at(world.producer.frame_index)[0]
                    live(world, 1.0)
                    speeds[words, name.split("_")[0]] = math.dist(a[:2], mover(one).at(world.producer.frame_index)[0][:2])
                    live(world, 14.0)
                    fine(shy)
                    screams = [t for t, _, what in cries if what == "FleeScream"]
                    assert (len(screams) >= 3) == bool(words), (words, name, screams)
        for name, speed in (("fox", 240), ("rabbit", 150), ("raccoon", 100)):
            assert abs(speeds["wounded", name] - speed) < 0.2 * speed, (name, speeds)
            assert speeds["", name] > 1.5 * speed, (name, speeds)
        with on("wounded"):
            *_, shy, _ = land("doe+@9000,0,0,0")
            stag = next(c for k, c in A.table()["creatures"].items() if "Deer_Stag_Tier2" in c["dcr"])
            doe = next(c for k, c in A.table()["creatures"].items() if k == "deer_doe_base")
            assert shy.ways.limps_at(stag, 0.75) == 0.9 and shy.ways.limps_at(doe, 0.75) == 0.75
    finally:
        sound.cry = real
    print("hurt fox, rabbit and raccoon limp at the game's speeds and cry on the run: OK")


# --- rider -----------------------------------------------------------------------------------------------------------------------
def test_thrown_off_the_horse():
    with on("rider"):
        for name, thrown in (("boar_tier1", True), ("bison_tier2", True), ("cougar_tier3", False)):
            world, _, beasts, _, (one,) = land(f"{name}+@900,0,0,180")
            ride = NS(state=mounts.RIDING, calls=0)
            ride.dismount = lambda r=ride: setattr(r, "calls", r.calls + 1) or setattr(r, "state", mounts.DISMOUNTING)
            world._gameplay = NS(equipment=None, riding=ride)
            assert until(world, lambda: world.hits, 40) is not None, name
            assert (ride.calls == 1) == thrown, (name, ride.calls)
            fine(beasts)
        assert not beasts.ways.landed(mover(one).creature, True)
        ride.state = mounts.OFF
        assert not beasts.ways.landed({"dcr": "/x/Boar/DCR"}, True)
    print("boar and bison throw you off your horse, a cougar does not: OK")


# --- fear, hunt, feed -------------------------------------------------------------------------------------------------------------
def test_prey_fears_a_predator():
    for words, runs in (("fear", True), ("", False)):
        with on(words):
            world, _, beasts, shy, (doe, wolf) = land("doe+@20000,0,0,0", "wolf_tier2+@22000,0,0,0")
            live(world, 25.0)
            fine(beasts, shy)                      # first: a look that failed leaves her calm, and then its fault is what is to be read
            told = words, phase(doe), shy.flights, shy.ways and shy.ways.words, world.clock, {k: v for k, v in vars(mover(doe).mind).items() if k != "ways"}
            assert (phase(doe) != "calm") == runs == (shy.flights > 0), told
            if runs:
                assert far(world, doe, wolf.place) > 5_000
            fine(beasts, shy)
    print("a doe that sees a wolf runs from it: OK")


def test_a_wolf_hunts_and_eats():
    kills = []
    events_tell = events.tell
    events.tell = lambda what, **k: kills.append(what) if what == "kill" else events_tell(what, **k)
    try:
        with on("fear,hunt,feed"):
            caught = 0
            for seed in range(6):
                world, fight, beasts, shy, (wolf, doe) = land("wolf_tier2+@20000,0,0,0", "doe+@21300,0,0,0", seed=seed)
                assert until(world, lambda: phase(wolf) == "hunt", 12) is not None, phase(wolf)
                if until(world, lambda: doe.number in fight.dead, 40) is None:
                    assert phase(wolf) == "calm" and doe.number in world.things
                    continue
                caught += 1
                assert fight.kills == 0 and "kill" not in kills and not world.hits
                live(world, 12.0)
                assert phase(wolf) == "feed" and far(world, wolf, doe.place) < 300, (phase(wolf), far(world, wolf, doe.place))
                fine(beasts, shy)
            assert caught >= 2, caught
        with on("hunt"):
            world, fight, beasts, _, (wolf, doe) = land("wolf_tier2+@20000,0,0,0", "tortoise+@21300,0,0,0")
            live(world, 10.0)
            assert phase(wolf) == "calm"                                   # READ: never the tortoise
        with on(""):
            world, fight, beasts, _, (wolf, doe) = land("wolf_tier2+@20000,0,0,0", "doe+@21300,0,0,0")
            live(world, 10.0)
            assert phase(wolf) == "calm"
    finally:
        events.tell = events_tell
    print("a wolf hunts a doe, the kill is nobody's, and it eats: OK")


def test_you_come_first():
    with on("1"):
        world, fight, beasts, shy, (wolf, doe) = land("wolf_tier2+@20000,0,0,0", "doe+@21300,0,0,0", seed=1)
        until(world, lambda: phase(wolf) == "hunt", 12)
        x, y, z = mover(wolf).at(world.producer.frame_index)[0]
        fight.strike(wolf.number, 5.0)
        assert until(world, lambda: phase(wolf) in ("threat", "chase", "stalk"), 4) is not None, phase(wolf)
        fine(beasts, shy)
        # at its meal too
        world, fight, beasts, shy, (wolf, doe) = land("coyote_tier1+@3000,0,0,0", "doe+@3300,0,0,0", seed=1)
        fight._die(doe, "front", mine=False)
        live(world, 0.3)
        mind = mover(wolf).mind
        W.own(mind).meal, mind.phase = (doe.number, world.clock + 120.0), "feed"
        live(world, 6.0)
        assert phase(wolf) == "feed" and mover(wolf).at(world.producer.frame_index)[2] is mover(wolf).gait["eat"]
        world.remove_thing(doe.number)                                     # skinned: nothing left
        live(world, 0.6)
        assert phase(wolf) == "calm"
        beasts.joined(), shy.joined()
        fine(beasts, shy)
    print("a hit ends the hunt, a skinned body the meal: OK")


# --- the whole server -------------------------------------------------------------------------------------------------------------
def test_with_the_whole_server_and_a_rejoin():
    from ds.world import gameplay, progression
    from tests.test_build_menu import TENT_TAKES
    from tests.test_trade_play import Started
    progression._last, progression._kept, gameplay._last, gameplay._kept = None, {}, None, {}
    events.forget()
    with Started(ALTA_ANIMAL_WAYS="1", ALTA_EQUIPMENT="1", ALTA_BUILDING="1", ALTA_MOUNTS="1", ALTA_HORSES="1", ALTA_HARVESTING="1", **BOTH) as g:
        s = g.server
        s.world.reports = 1                                                # the game of the test reports no steps
        g.say("/give hat_bear_hat", 1.0), g.say("/use hat_bear_hat", 1.0)
        ways = W._now
        assert ways.world is s.world and ways._ignored == {"Bears": 1250.0}, ways._ignored
        for key, n in TENT_TAKES.items():
            g.say(f"/give {key} {n * 2}")
        g.say("/craft tent", 12.0)
        x, y, _ = s.world.player.position
        (zone,) = ways.zones()
        assert abs(zone[2] - 1631.4) < 0.1 and W.no_birth(x, y) and not W.no_birth(x + 5_000.0, y)
        g.say("/horse buy mule"), g.say("/horse mount", 3.0)
        s.stable.near_keeper = None
        if not s.riding.mounted:
            g.say("/money =100"), g.say("/horse buy mule"), g.say("/horse mount", 3.0)
        assert s.riding.mounted and ways.landed({"dcr": "/Game/Fauna/Boar/DCR_X"}, True)
        g.play(seconds=3.0)
        assert not s.riding.mounted
        g.say("/spawn wolf_tier2", 3.0)
        assert not g.faults.lines, g.faults.lines
        from tests.test_rejoin import second_game
        old, g.game = s.world, second_game(s, g.clock, 50002)              # they leave and come in again
        g.play(seconds=2.0)
        s.world.reports = max(1, s.world.reports)
        g.play(seconds=1.0)
        assert W._now.world is s.world and W._now._ignored == {"Bears": 1250.0}, (s.world is old, W._now._ignored)
        if not s.trade.placing.up:                                         # what stands is kept by the save's own switch: here a second tent
            for key, n in TENT_TAKES.items():
                g.say(f"/give {key} {n * 2}")
            g.say("/craft tent", 12.0)
        assert len(W._now.zones()) == 1, s.trade.placing.up
        assert s.world.player is not None and not g.faults.lines, g.faults.lines
    print("the hat, the tent, the mule and a wolf of the whole server, and all again after a rejoin: OK")


# --- all of it, and none ----------------------------------------------------------------------------------------------------------
def told(words):
    """What the game is sent about a scene of 30 seconds."""
    with on(words):
        random.seed(5)
        world, fight, beasts, shy, them = land("wolf_tier2+@3000,0,0,180", "doe+@3500,900,0,0", "coyote_tier1+@0,2500,0,-90", "fox_base+@-2500,0,0,0", roam=True)
        out = hashlib.sha256()
        for n in range(750):
            world.step(0.04)
            bits = world.producer.produce_frame_bits(int(world.clock / A.FRAME_SECONDS) + 1)
            out.update(bits.to_bytes())
            if n == 300:
                fight.strike(them[3].number, 10.0)
        fine(beasts, shy)
        return out.hexdigest()


def test_off_is_as_before():
    os.environ.pop("ALTA_ANIMAL_WAYS", None)
    off = told("")
    print("   scene", off[:16])
    assert off == told("0") == told("nonsense")
    assert off != told("1")
    print("off: the same bytes: OK")


if __name__ == "__main__":
    for name, test in [(k, v) for k, v in globals().items() if k.startswith("test_") and any(a in k for a in sys.argv[1:] or [""])]:
        test()
    print("ALL OK")
