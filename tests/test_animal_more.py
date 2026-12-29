"""More of how animals behave (ds/world/animal_more.py): births, fire, houses, bandits and the own horse as prey, packs.
Run: PYTHONPATH=. python tests/test_animal_more.py [part of a name]"""
import hashlib
import math
import os
import random
import sys
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import animal_more as M, animal_ways as W, animals as A, bandit_fight, bandits, events, foliage, horses, settlement_ground, small_game as G  # noqa: E402
from test_animal_ways import Claim, fine, forest, land, mover, on, settle, told, until  # noqa: E402
from test_combat import START  # noqa: E402
from test_prey import Flat, live, phase  # noqa: E402

X, Y, Z = START


def more(words, ways="1", **env):
    return on(ways, ALTA_ANIMAL_MORE=words, **env)


def place(world, thing):
    return mover(thing).at(world.producer.frame_index)[0]


# --- birth -----------------------------------------------------------------------------------------------------------------------
def test_small_game_is_not_born_on_claimed_land():
    def births():
        game = G.SmallGame.__new__(G.SmallGame)
        game.rng, game.ground = random.Random(3), NS(usable=lambda x, y: True)
        game.land = NS(dry=lambda x, y: True, facts=lambda x, y: {})
        game.pick = lambda weights, facts: "crow"
        born = []
        game._resident = lambda name, x, y, clock, herd: born.append((x, y)) or NS(mover=NS(herd=herd), where=lambda clock, p=(x, y, 0.0): (p, 0.0))
        spots = random.Random(4)
        for _ in range(300):
            game.on_the_ground(X + spots.uniform(-9_000, 9_000), Y + spots.uniform(-9_000, 9_000), 0.0)
        return born
    ranch = Claim(kind="ranch", place=START, half=4_000.0)
    edge = math.sqrt(2) * 4_000 + 500
    for words, ways, kept in (("birth", "repel", True), ("", "repel", False), ("birth", "stalk", False)):
        with more(words, ways):
            world, *_ = land("doe+@19000,0,0,0")
            settle(world, ranch)
            live(world, 1.1)
            born = births()
            assert len(born) > 50 and any(math.dist(p, START[:2]) < edge for p in born) != kept, (words, ways)
    print("no rabbit and no crow is born on a ranch, also none of a flock at its edge: OK")


# --- fire ------------------------------------------------------------------------------------------------------------------------
def lights(world, *things):
    """They burn, as Throwing._burn has it. -> the dict; `out` empties it."""
    burning = {t.number: (world.clock + 99.0, 5.0, "firebomb") for t in things}
    world.throwing = NS(burning=burning)
    return burning


def test_who_burns_runs():
    from ds.world import sound
    cries, real = [], sound.cry
    sound.cry = lambda world, thing, what: cries.append((thing.number, what))
    try:
        with more("fire"):
            spawns = "doe+@20000,0,0,0", "wolf_tier2+@24000,0,0,0", "bison_tier2+@28000,0,0,0", "tortoise+@32000,0,0,0"
            world, fight, beasts, shy, them = land(*spawns)
            live(world, 1.0)
            begun = [place(world, t) for t in them]
            burning = lights(world, *them)
            live(world, 0.6)
            assert sorted(cries) == sorted((t.number, "Pain") for t in them), cries
            most, moved, last = [0.0] * 4, [0.0] * 4, list(begun)
            for _ in range(60):
                live(world, 0.2)
                for n, t in enumerate(them):
                    here = place(world, t)
                    most[n], moved[n], last[n] = max(most[n], math.dist(here, begun[n])), moved[n] + math.dist(here, last[n]), here
            assert all(m > 1_000 for m in most[:3]), most                       # 10 m at least, and on and on
            assert all(m > 5_000 for m in moved[:3]), moved
            assert len(cries) == 4 and all(isinstance(mover(t).now(world.producer.frame_index), (A._Run, A._Carried)) for t in them[:3])
            burning.clear()
            live(world, 2.0)
            still = [place(world, t) for t in them]
            live(world, 1.0)
            assert all(math.dist(a, place(world, t)) < 1.0 for a, t in zip(still, them)), "out: they stand"
            fine(beasts, shy)
            # a wolf that is after you lets you be while it burns, and comes again
            world, fight, beasts, shy, (wolf,) = land("wolf_tier2+@2000,0,0,180")
            assert until(world, lambda: phase(wolf) in ("chase", "stalk"), 12) is not None
            burning = lights(world, wolf)
            live(world, 4.0)
            assert not world.hits and phase(wolf) == "calm"
            burning.clear()
            assert until(world, lambda: world.hits, 60) is not None, phase(wolf)
            fine(beasts, shy)
        with more(""):
            world, fight, beasts, shy, (doe,) = land("doe+@20000,0,0,0")
            lights(world, doe)
            here = place(world, doe)
            live(world, 5.0)
            assert math.dist(here, place(world, doe)) < 1.0
    finally:
        sound.cry = real
    print("who burns cries out and gallops, whoever it is, and is itself again after: OK")


def test_a_real_fire_bomb():
    """The chain from Throwing._burn on."""
    from ds.world import throwing as T
    with more("fire"):
        world, fight, beasts, shy, (doe,) = land("doe+@20000,0,0,0")
        throw = T.Throwing(world, fight, rng=random.Random(2))
        assert world.throwing is throw
        row = next(r for r in T.THROWN.values() if getattr(r, "fire", None))
        key = next(k for k, r in T.THROWN.items() if r is row)
        throw._fx = lambda *a, **k: None
        throw.ground = lambda x, y: Z
        here = place(world, doe)
        throw._break(key, row, here)
        live(world, 6.0)
        assert beasts.ways.more.fled == 1 and math.dist(here, place(world, doe)) > 800.0, math.dist(here, place(world, doe))
        fine(beasts, shy)
    print("a fire bomb at a doe's feet: it runs out of the flames: OK")


# --- houses ----------------------------------------------------------------------------------------------------------------------
class Town:
    """A house of 8 by 8 m round one spot, and a fence of a metre."""
    def __init__(self, x, y):
        self.x, self.y = x, y

    def _inside(self, x, y):
        house = abs(x - self.x) < 400.0 and abs(y - self.y) < 400.0
        fence = abs(x - self.x - 2_000.0) < 50.0 and abs(y - self.y) < 3_000.0
        return NS(free=lambda lx, ly: not (house or fence)), 0.0, 0.0, 0.0


def test_they_go_round_a_house_of_a_town():
    real, places = settlement_ground.ground, foliage.FILE
    try:
        forest()
        settlement_ground.ground = lambda land=None: Town(X + 1_100.0, Y)
        got = {}
        for words in ("houses", ""):
            with more(words, "around"):
                world, fight, beasts, _, (wolf,) = land("wolf_tier2+@2300,0,0,180")
                ways = beasts.ways
                assert ways.clear(((X + 2_300.0, Y), (X + 600.0, Y))) == (not words)
                assert ways.clear(((X + 5_000.0, Y + 900.0), (X + 600.0, Y + 900.0))), "over a fence"
                assert ways.clear(((X + 1_100.0, Y), (X + 1_100.0, Y + 900.0))), "out of the house it stands in"
                nearest = math.inf
                for _ in range(600):
                    live(world, 0.04)
                    x, y, _ = place(world, wolf)
                    nearest = min(nearest, max(abs(x - X - 1_100.0), abs(y - Y)))
                    if world.hits:
                        break
                assert world.hits, "it still gets there"
                got[words] = nearest
                fine(beasts)
        assert got["houses"] > 250.0 and got[""] < 100.0, got
    finally:
        settlement_ground.ground, foliage.FILE = real, places
    print("a wolf goes round a house of a town, over a fence, and still gets you: OK", {k: round(v) for k, v in got.items()})


# --- people ----------------------------------------------------------------------------------------------------------------------
def camp(cls, *spawns, seed=1, tweak=None):
    world, fight, beasts, shy, them = None, None, None, None, None
    from ds.world import predators as B, prey as Yy
    from test_combat import game
    world, fight, _, _ = game(*spawns)
    them = list(world.things.values())
    for t in them:
        if getattr(t.entity, "animal", None):
            t.entity.animal.heights = t.entity.animal.ground = Flat()
            t.entity.animal.roam = False
    fight.bandits = cls(fight, True, random.Random(seed))
    beasts, shy = B.Predators(world, fight, random.Random(seed)), Yy.Prey(world, fight, random.Random(seed))
    beasts.ways.rng = beasts.ways.more.rng = random.Random(seed)
    world.reports, world.hits = 1, []
    world.apply_damage = world.hurt = lambda amount, why="", kind="", now=None: world.hits.append(amount) or 100.0
    return world, fight, beasts, shy, them


def test_a_wolf_and_a_camp():
    killed, tell = [], events.tell
    events.tell = lambda what, **k: killed.append(what) if what == "kill" else tell(what, **k)
    try:
        for cls in (bandits.Bandits, bandit_fight.Fighters):
            shot = bitten = dead = 0
            for seed in range(6):
                with more("people", "hunt,feed,fear", ALTA_ANIMAL_GROUND="0"):
                    world, fight, beasts, shy, (wolf, one, two) = camp(cls, "wolf_tier2+@20000,0,0,0", "bandit_pistol+@22000,0,0,180",
                                                                      "bandit_carbine+@22300,300,0,0", seed=seed)
                    assert until(world, lambda: phase(wolf) == "hunt", 15) is not None, phase(wolf)
                    for _ in range(200):
                        live(world, 0.2)
                        if wolf.number in fight.dead or phase(wolf) != "hunt":
                            break
                    ways = beasts.ways
                    shot += ways.more.shots
                    dead += wolf.number in fight.dead
                    bitten += any(t.health is not None and t.health < fight.full_health(t) for t in (one, two)) or bool({one.number, two.number} & fight.dead)
                    live(world, 6.0)
                    assert not ways.more.fights and not world.hits and fight.kills == 0 and not killed, killed
                    for t in (one, two):
                        mind = fight.bandits.minds.get(t.number)
                        assert mind is None or not mind.alert, "the player has done nothing to them"
                    assert not fight.bandits._faults, fight.bandits._faults
                    fine(beasts, shy)
            assert shot > 5 and dead >= 1 and bitten >= 1, (cls.__name__, shot, dead, bitten)
            print("  ", cls.__name__, "six nights:", shot, "shots,", dead, "dead wolves,", bitten, "times somebody was bitten")
        with more("", "hunt,feed,fear"):
            from ds.world import predators  # noqa: F401
            world, fight, _, _ = __import__("test_combat").game("wolf_tier2+@20000,0,0,0", "bandit_pistol+@22000,0,0,180")
            assert not hasattr(fight.bandits, "_live")
    finally:
        events.tell = tell
    print("a wolf goes for a camp, the men shoot at it, nobody's death is the player's: OK")


def test_who_knows_of_you_goes_on_with_you():
    with more("people", "hunt"):
        world, fight, beasts, _, (wolf, man) = camp(bandits.Bandits, "wolf_tier2+@4000,0,0,0", "bandit_pistol+@1500,0,0,180")
        live(world, 12.0)
        assert fight.bandits.minds[man.number].alert and man.number not in beasts.ways.more.fights
        assert fight.bandits.shots > 0
        fine(beasts)
    print("a bandit who sees you goes on with you: OK")


def test_prey_runs_from_people():
    for words, runs in (("people", True), ("", False)):
        with more(words, "fear"):
            if words:
                world, fight, beasts, shy, (doe, man) = camp(bandits.Bandits, "doe+@20000,0,0,0", "bandit_pistol+@22000,0,0,0")
            else:
                world, fight, beasts, shy, (doe, man) = _plain()
            live(world, 25.0)
            assert (phase(doe) != "calm") == runs, (words, phase(doe))
            fine(beasts, shy)
    print("a doe runs from a man who is not you: OK")


def _plain():
    from ds.world import predators as B, prey as Yy
    from test_combat import game
    world, fight, _, _ = game("doe+@20000,0,0,0", "bandit_pistol+@22000,0,0,0")
    doe, man = world.things.values()
    mover(doe).heights = mover(doe).ground = Flat()
    mover(doe).roam = False
    world.reports, world.hits = 1, []
    return world, fight, B.Predators(world, fight, random.Random(1)), Yy.Prey(world, fight, random.Random(1)), (doe, man)


# --- horse -----------------------------------------------------------------------------------------------------------------------
def test_your_own_horse():
    from ds.world import red_message, spawns as S
    said, real = [], red_message.say
    red_message.say = lambda text, *a, **k: said.append(text)
    try:
        for ridden in (False, True):
            with more("horse", "hunt,feed"):
                world, fight, beasts, shy, (wolf,) = land("wolf_tier2+@6000,0,0,0")
                made = lambda kind, p, yaw: S.Spawn(S.parse_spawns("horse+", START)[0].recipe, tuple(p), yaw, ds=S.parse_spawns("horse+", START)[0].ds)
                rules = horses.load_rules()
                rules["show_within"], rules["hide_beyond"] = 20_000.0, 25_000.0       # out of the wolf's sight of the player
                stable = horses.Stable(world, lambda: None, make_spawn=made, rules=rules)
                stable.animal = _horse(X + 8_000.0, Y)
                stable.ridden = ridden
                world._gameplay = NS(riding=NS(stable=stable, state=0), equipment=None)
                stable.step(0.1)
                assert stable.number in world.things
                said.clear()
                hunted = until(world, lambda: phase(wolf) == "hunt", 15)
                if ridden:
                    assert hunted is None
                    continue
                full = stable.animal.health
                assert until(world, lambda: stable.animal.health < full, 20) is not None
                assert said and "wolf" in said[0], said
                assert not world.hits
                stable.hurt(9_999.0)                                     # it goes down: the wolf lets be
                live(world, 3.0)
                assert phase(wolf) == "calm" and stable.number is None
                fine(beasts, shy)
    finally:
        red_message.say = real
    print("a wolf bites your horse while nobody rides it, and a line tells you: OK")


def _horse(x, y):
    return horses.Animal(1, "horse", "Bess", (x, y, Z))


# --- pack ------------------------------------------------------------------------------------------------------------------------
def test_a_pack_tells_each_other():
    """READ DR_AIPackMember state 4: what one sees the others know 0.25 s later, however far off they are."""
    three = "wolf_tier3+@20000,0,0,0", "wolf_tier3+@15000,900,0,180", "wolf_tier3+@15000,-900,0,180", "doe+@22300,0,0,180"
    for words, joins in (("pack", True), ("fire", False)):
        with more(words, "hunt,feed,fear"):
            world, fight, beasts, shy, (a, b, c, doe) = land(*three)
            herd = object()
            for t in (a, b):
                mover(t).herd = herd
            mover(c).herd = object()                                     # of another pack
            assert until(world, lambda: phase(a) == "hunt", 12) is not None
            began = world.clock
            assert phase(b) == phase(c) == "calm", "not at the same moment"
            heard = until(world, lambda: phase(b) == "hunt", 1.0)
            assert (heard is not None) == joins and phase(c) == "calm", (words, phase(b), phase(c))
            if joins:
                assert 0.2 <= world.clock - began <= 0.6, world.clock - began
                assert W.own(mover(a).mind).quarry == W.own(mover(b).mind).quarry == doe.number
            fine(beasts, shy)
    for words, joins in (("pack", True), ("fire", False)):               # the player: 40 m was as far as it went for all animals
        with more(words, "fear"):
            world, fight, beasts, shy, (a, b, c) = land("wolf_tier3+@20000,0,0,0", "wolf_tier3+@26000,0,0,0", "wolf_tier3+@26000,900,0,0")
            herd = object()
            for t in (a, b):
                mover(t).herd = herd
            mover(c).herd = object()
            live(world, 0.5)
            assert mover(b).mind.at is None
            mover(a).mind.learn("seen", START, world.clock)
            live(world, 0.8)
            assert (mover(b).mind.how == "told") == joins and mover(c).mind.at is None, (words, mover(b).mind.how)
    print("a wolf tells its pack of the doe and of you, another pack hears nothing: OK")


# --- off -------------------------------------------------------------------------------------------------------------------------
def test_off_is_as_before():
    os.environ.pop("ALTA_ANIMAL_MORE", None)
    before = told("1")
    print("   scene", before[:16])
    os.environ["ALTA_ANIMAL_MORE"] = "0"
    assert told("1") == before and told("") == told("0")
    os.environ["ALTA_ANIMAL_MORE"] = "1"
    alone = told("")
    os.environ.pop("ALTA_ANIMAL_MORE")
    assert alone == told(""), "without ALTA_ANIMAL_WAYS nothing happens"
    print("off, and without ALTA_ANIMAL_WAYS: the same bytes: OK")


if __name__ == "__main__":
    for name, test in [(k, v) for k, v in globals().items() if k.startswith("test_") and any(a in k for a in sys.argv[1:] or [""])]:
        test()
    print("ALL OK")
