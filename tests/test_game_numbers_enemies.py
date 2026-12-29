"""The corrected numbers of animals, bandits and horses (ALTA_GAME_NUMBERS), each off as it was and on as in the game's files.
Run: PYTHONPATH=. python tests/test_game_numbers_enemies.py [name ...]"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import animals as A, bandit_fight as F, game_numbers, horses, predators as B  # noqa: E402
from test_bandit_fight import OPEN, Fight  # noqa: E402
from test_combat import START, at_ease  # noqa: E402
from test_horses import stable  # noqa: E402
from test_predators import ON, den, far, phase  # noqa: E402
from test_prey import live  # noqa: E402

WORDS = ("animal_gallop", "animal_charge", "predator_side_sight", "ram_senses", "sniper_aim", "close_pause", "horse_health")


def asked(word: str) -> dict:
    return {**ON, "ALTA_GAME_NUMBERS": word}


def runs(name: str, to: float = 0.0, charge: bool = False) -> tuple:
    """(speed, stride, how far the feet slide in one second at full speed) of a run of this kind"""
    world, _, (one,) = den(name + "+@2000,0,0,180")
    mover = one.entity.animal
    clip = A.strikes_of(mover.creature)["charge"] if charge else None
    step = next(s for s in mover.plan_run(10, to, 5_000.0, charge=clip) if isinstance(s, A._Run))
    t = step.whole / 2
    (p, _, k), (q, _, m) = step.pose(t), step.pose(t + 0.1)
    return step.speed, step.stride, abs(math.dist(p, q) - (m - k) % 1.0 * step.stride), math.dist(p, q) / 0.1


def test_every_word_is_there():
    assert set(WORDS) <= set(game_numbers.WORDS)


def test_animal_gallop():
    for name, old, new in (("bear_tier2", 941.18, 752.94), ("fox_base", 944.0, 566.4), ("deer_white_stag_rare_spawn", 850.0, 977.5),
                           ("wolf_tier2", 1416.67, 1416.67), ("doe", 850.0, 850.0)):
        with at_ease(**asked("")):
            was = runs(name)
        with at_ease(**asked("animal_gallop")):
            now = runs(name)
        assert abs(was[0] - old) < 1 and abs(now[0] - new) < 1, (name, was, now)
        assert was[1] == now[1] and was[2] < 0.5 and now[2] < 0.5 and abs(now[3] - new) < 2, (name, was, now)     # the feet hold
    with at_ease(**asked("animal_gallop")):
        assert abs(runs("bear_tier2", charge=True)[0] - 1200.1) < 1                 # its charge is another clip
    print("bear, fox and white stag gallop at the game's speed, the others as before, and nobody slides: OK")


def speeds(word: str, name: str, start: float) -> list:
    """[(how far it was, how fast the run it began there)] until its first strike"""
    with at_ease(**asked(word)):
        world, pack, (one,) = den(f"{name}+@{start},0,0,180")
        out, last = [], None
        for _ in range(1_500):
            live(world, 0.04)
            step = one.entity.animal.now(world.producer.frame_index)
            if isinstance(step, A._Run) and step is not last and phase(one) == "chase":
                out.append((far(world, one), step.speed))
                last = step
            if pack.strikes:
                break
        assert pack.strikes and not pack._faults, (word, name, phase(one), pack._faults)
        return out


def test_animal_charge():
    was, now = speeds("", "bear_tier2", 3_000.0), speeds("animal_charge", "bear_tier2", 3_000.0)
    assert was and all(abs(v - 1200.1) < 1 for _, v in was), was
    assert abs(now[0][1] - 941.18) < 1 and abs(now[-1][1] - 1200.1) < 1, now
    assert all((d > 1_100) == (v < 1_000) for d, v in now), now
    was, now = speeds("", "boar_tier1", 2_500.0), speeds("animal_charge", "boar_tier1", 2_500.0)
    assert {round(v) for _, v in was} == {900} and {round(v) for _, v in now} == {600}, (was, now)
    # the source named has to be the behaviour the game runs: ICRamMelee in all_DCR.txt says Disable: true
    source = game_numbers.WORDS["animal_charge"][2]
    assert "BehaviorFSM_Combat_StandoffRammer" in source and "_Boar" in source, source
    assert "INFERRED" in game_numbers.WORDS["animal_gallop"][2] and "INFERRED" in game_numbers.WORDS["throw_walls"][2]
    print("a bear gallops until 12 m and charges from there, a boar gallops: OK")


def test_who_runs_from_a_boar():
    got = {}
    for word in ("", "animal_charge"):
        with at_ease(**asked(word)):
            world, pack, _ = den("boar_tier1+@1500,0,0,180")
            while not any(phase(t) == "chase" for t in world.things.values()):
                live(world, 0.04)
            live(world, 12.0, walk=-637.5)                     # 425 x 1.5, the sprint of the start file
            got[word] = pack.strikes
    assert got[""] and not got["animal_charge"], got
    print("a boar comes near enough to strike at who sprints at the old speed, and not at the game's; strikes:", got, "OK")


def test_senses():
    def of(word, folder):
        with at_ease(**asked(word)):
            return B.senses_of(B.NATURES[folder])
    for folder, nature in B.NATURES.items():
        assert of("", folder) == (nature.eyes, nature.ears), folder
    for folder in ("Wolf", "Bear", "Boar", "Cougar"):
        eyes, ears = of("predator_side_sight", folder)
        assert eyes == ((4_000.0, 20.0, 75.0, 1.0, 0.5), B.EYES[1]) and ears == (1_500.0, 0.5)
        assert of("ram_senses", folder) == (B.EYES, ears)
    for folder, sees, ears in (("BigHornSheep", 2_500.0, (2_500.0, 0.75)), ("Elk", 2_500.0, (2_500.0, 0.75)), ("Bison", 1_750.0, (2_000.0, 2.0))):
        eyes, hears = of("ram_senses", folder)
        assert eyes[0] == (sees, 15.0, 45.0, 1.0, 0.25) and hears == ears and eyes[1] == B.NATURES[folder].eyes[1]
        assert of("predator_side_sight", folder) == (B.NATURES[folder].eyes, B.NATURES[folder].ears)
    print("the senses are the old ones without the words and the game's with them: OK")


def notices(word: str, name: str, look: float, away: float) -> float:
    """seconds until it knows of who stands there"""
    with at_ease(**asked(word)):
        world, _, (one,) = den(f"{name}+@{away},0,0,{look}")
        for n in range(1_000):
            live(world, 0.04)
            if phase(one) not in (None, "calm"):
                return n * 0.04
        return math.inf


def test_a_wolf_sees_beside_it():
    was, now = notices("", "wolf_tier2", 125, 1_200.0), notices("predator_side_sight", "wolf_tier2", 125, 1_200.0)
    assert 1.8 < was / now < 3.0, (was, now)                   # more than twice: what it half noticed fades meanwhile
    print(f"a wolf notices who stands beside it at 12 m after {was:.1f} s, with the game's number after {now:.1f} s: OK")


def test_elite_damage():
    for word, k in (("", 1.6),):
        with at_ease(ALTA_GAME_NUMBERS=word):
            for key, shot, blow in (("bandit_pistol_t5", 80, 160), ("bandit_carbine_t5", 100, 160), ("bandit_shotgunner_t5", 33, None),
                                    ("bandit_sniper_t5", 267, 160)):
                f = Fight(OPEN, (key, 1500, 0, 180))
                f.go(0.1)
                mind = f.mind()
                assert abs(mind.shot.damage - shot * k) < 1e-6 and (mind.blow is None if blow is None else abs(mind.blow - blow * k) < 1e-6), key
            f = Fight(OPEN, ("bandit_pistol_t4", 1500, 0, 180))
            f.go(0.1)
            assert f.mind().shot.damage == 80 and f.mind().blow == 160
    print("the men of tier 5 do 60 per cent more, and nobody else: OK")


def shots(word: str, key: str, away: float, seconds: float, seed: int = 1) -> list:
    """when he fires, counted from when he took aim"""
    with at_ease(ALTA_GAME_NUMBERS=word):
        f = Fight(OPEN, (key, away, 0, 180), seed=seed)
        f.world.health.current = f.world.health.maximum = 1e6
        at, fire = [], f.them.fire
        f.them.fire = lambda mind, feet, now: (at.append(now), fire(mind, feet, now))
        while not (f.them.minds and f.mind().alert):
            f.go(0.05)
        began = f.world.clock
        f.go(seconds)
        assert not f.them._faults, f.them._faults
        return [t - began for t in at]


def test_sniper_aim():
    was, now = shots("", "bandit_sniper_t4", 2_500, 30), shots("sniper_aim", "bandit_sniper_t4", 2_500, 30)
    gaps = [b - a for a, b in zip(now, now[1:])]
    assert was[0] < 1.8 and min(b - a for a, b in zip(was, was[1:])) < 1.6, was
    assert now[0] > 2.8 and gaps and min(gaps) >= 4.2 and max(gaps) < 5.5, now
    elite = shots("sniper_aim", "bandit_sniper_t5", 2_500, 30)
    assert 2.3 < elite[0] < now[0]
    print(f"a sniper: first shot after {was[0]:.1f} s and {len(was)} in 30 s; as in the game after {now[0]:.1f} s and {len(now)}: OK")


def test_close_pause():
    n = {}
    for word in ("", "close_pause"):
        with at_ease(ALTA_GAME_NUMBERS=word):
            f = Fight(OPEN, ("bandit_pistol_t3", 400, 0, 180))
            f.go(0.1)
            mind, waits = f.mind(), []
            mind.magazine = 10 ** 6
            mind.rounds = 10 ** 6
            for _ in range(200):
                mind.close_since = 100.0                       # he has just come within 5 m
                f.them.fire(mind, f.me, 100.0)
                waits.append(mind.may_fire - 100.0)
            n[word] = min(waits), max(waits)
            mind.close_since = None                            # farther off it is his own pause as ever
            f.them.fire(mind, f.me, 100.0)
            assert 0.5 <= mind.may_fire - 100.0 <= 1.5
    assert 1.2 <= n[""][0] and n[""][1] <= 3.0 and n[""][1] > 2.5, n
    assert 0.55 <= n["close_pause"][0] + 1e-9 and n["close_pause"][1] <= 0.75, n        # 1.8 shots a second at most: his gun's own rate
    print("the pause of a gun within 5 m:", n, "OK")


def test_horse_health():
    for word, bare in (("", 100.0), ("horse_health", 200.0)):
        with at_ease(ALTA_GAME_NUMBERS=word):
            s, *_ = stable(1_000.0)
            s.buy("mule")
            assert s.animal.health == s.animal.max_health == bare
            s, *_ = stable(1_000.0)
            s.buy("horse 3")
            assert s.animal.max_health == bare * horses.HEALTH[s.animal.stats["health"] - 1]
            kept = horses.Animal.load(s.animal.dump())
        assert kept.max_health == s.animal.max_health          # who is in a save keeps his
    print("a bought animal has 100 health, with the word 200, times its star: OK")


if __name__ == "__main__":
    only = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not only or name in only):
            test()
    print("ALL OK")
