"""Tests for ds.world.bandit_fire: a bandit shooting back at the player.

Run from alta-local-server:
    PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe tests/test_bandit_fire.py

A stand-in world is used (no Simulation, no ports). weapon_of is stubbed so the test does not depend on the
people.json/RECIPES data; the manager logic (range, first delay, rhythm, damage, dead/flinch, switch off) is what
is under test. combat.SHOTS / weapons.WEAPONS supply the real numbers.
"""
import os
import random

os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

from ds.world import bandit_fire, combat, weapons


class FakeEntity:
    def __init__(self, position, rotation=(0.0, 0.0, 0.0)):
        self.position = position
        self.rotation = rotation
        self.stance = None


class FakeThing:
    def __init__(self, number, key, position, health=80.0, rotation=(0.0, 0.0, 0.0)):
        self.number = number
        self.key = key
        self.kind = "npc"
        self.health = health
        self.entity = FakeEntity(position, rotation)

    @property
    def place(self):
        return self.entity.position


class FakeProducer:
    frame_index = 1


class FakeWorld:
    def __init__(self):
        self.things = {}
        self.clock = 0.0
        self.producer = FakeProducer()
        self.damage_calls = []          # (amount,) in order
        self._hp = 100.0

    def apply_damage(self, amount):
        self.damage_calls.append(amount)
        self._hp = max(0.0, self._hp - amount)
        return self._hp


def _manager(world, weapon="pistol_single_action", rng_seed=0):
    # Stub weapon_of so the test does not need the real people/RECIPES tables.
    bandit_fire.weapon_of = lambda thing, _w=weapon: _w if thing.kind == "npc" else None
    bandit_fire.people.name_of = lambda key: key           # keep logging data-free
    return bandit_fire.BanditFire(world, random.Random(rng_seed))


def _run_looks(world, mgr, seconds, dt=0.25):
    """Advance the world clock in dt steps, calling step() each look, like life.Life does."""
    steps = int(round(seconds / dt))
    for _ in range(steps):
        world.clock = round(world.clock + dt, 6)
        px, py = world._player_xy
        mgr.step(world.clock, px, py)


def test_out_of_range_silent():
    w = FakeWorld()
    w._player_xy = (100000.0, 0.0)                          # far beyond any weapon's `far`
    w.things[1] = FakeThing(1, "bandit_pistol", (0.0, 0.0, 0.0))
    mgr = _manager(w)
    _run_looks(w, mgr, 10.0)
    assert w.damage_calls == [], w.damage_calls
    print("ok out_of_range_silent")


def test_first_shot_after_delay():
    w = FakeWorld()
    w._player_xy = (200.0, 0.0)                             # point blank, dead ahead (bandit yaw 0 faces +x)
    w.things[1] = FakeThing(1, "bandit_pistol", (0.0, 0.0, 0.0))
    mgr = _manager(w)
    # Up to just before FIRST_DELAY: nothing yet.
    _run_looks(w, mgr, bandit_fire.FIRST_DELAY - 0.3)
    assert w.damage_calls == [], f"fired too early: {w.damage_calls}"
    # Past the delay: the first shot lands.
    _run_looks(w, mgr, 0.6)
    assert len(w.damage_calls) >= 1, "no shot after the first delay"
    print("ok first_shot_after_delay, first shot at clock >", bandit_fire.FIRST_DELAY)


def test_rhythm_matches_rate():
    w = FakeWorld()
    w._player_xy = (200.0, 0.0)
    w.things[1] = FakeThing(1, "bandit_pistol", (0.0, 0.0, 0.0))
    mgr = _manager(w)
    rate = weapons.WEAPONS["pistol_single_action"].rate     # 1.25 shots/s
    seconds = 8.0
    _run_looks(w, mgr, seconds)
    shots = len(w.damage_calls)
    window = seconds - bandit_fire.FIRST_DELAY
    expected = int(window * rate) + 1                       # first at FIRST_DELAY, then every 1/rate
    assert abs(shots - expected) <= 1, f"{shots} shots, expected ~{expected} at rate {rate}"
    print(f"ok rhythm_matches_rate: {shots} shots in {seconds}s at {rate}/s")


def test_damage_reaches_apply_damage():
    w = FakeWorld()
    w._player_xy = (200.0, 0.0)                             # within `near`: full damage, no falloff
    w.things[1] = FakeThing(1, "bandit_pistol", (0.0, 0.0, 0.0))
    mgr = _manager(w)
    _run_looks(w, mgr, bandit_fire.FIRST_DELAY + 0.3)
    assert w.damage_calls, "no damage applied"
    shot = combat.SHOTS["pistol_single_action"]
    expected = round(combat.damage_at(shot, 200.0), 1)
    assert w.damage_calls[0] == expected, f"{w.damage_calls[0]} != {expected}"
    print(f"ok damage_reaches_apply_damage: {w.damage_calls[0]} per pistol hit at point blank")


def test_dead_bandit_is_silent():
    w = FakeWorld()
    w._player_xy = (200.0, 0.0)
    w.things[1] = FakeThing(1, "bandit_pistol", (0.0, 0.0, 0.0), health=0.0)
    mgr = _manager(w)
    _run_looks(w, mgr, 8.0)
    assert w.damage_calls == [], f"a dead bandit fired: {w.damage_calls}"
    print("ok dead_bandit_is_silent")


def test_flinching_bandit_is_silent():
    w = FakeWorld()
    w._player_xy = (200.0, 0.0)
    t = FakeThing(1, "bandit_pistol", (0.0, 0.0, 0.0))

    class Stance:
        _plays = ("clip", 1.5, 1, False)                   # a 1.5 s reaction clip from frame 1, not held
    t.entity.stance = Stance()
    w.things[1] = t
    mgr = _manager(w)
    _run_looks(w, mgr, 8.0)
    assert w.damage_calls == [], f"a flinching bandit fired: {w.damage_calls}"
    print("ok flinching_bandit_is_silent")


def test_shotgun_falloff_with_distance():
    """A shotgun lands most pellets point blank and few at range: more damage near than far."""
    near = FakeWorld(); near._player_xy = (300.0, 0.0)
    near.things[1] = FakeThing(1, "bandit_shotgun", (0.0, 0.0, 0.0))
    far = FakeWorld(); far._player_xy = (3500.0, 0.0)
    far.things[1] = FakeThing(1, "bandit_shotgun", (0.0, 0.0, 0.0))
    for w in (near, far):
        mgr = _manager(w, weapon="shotgun_pump")
        _run_looks(w, mgr, bandit_fire.FIRST_DELAY + 0.5)
    near_total = sum(near.damage_calls)
    far_total = sum(far.damage_calls)
    assert near_total > far_total, f"shotgun not falling off: near {near_total} vs far {far_total}"
    print(f"ok shotgun_falloff: near {near_total} > far {far_total}")


def test_switch_off_creates_nothing():
    os.environ.pop("ALTA_BANDIT_FIRE", None)
    assert bandit_fire.from_env(FakeWorld()) is None
    os.environ["ALTA_BANDIT_FIRE"] = "1"
    try:
        assert bandit_fire.from_env(FakeWorld()) is not None
    finally:
        os.environ.pop("ALTA_BANDIT_FIRE", None)
    print("ok switch_off_creates_nothing")


if __name__ == "__main__":
    test_out_of_range_silent()
    test_first_shot_after_delay()
    test_rhythm_matches_rate()
    test_damage_reaches_apply_damage()
    test_dead_bandit_is_silent()
    test_flinching_bandit_is_silent()
    test_shotgun_falloff_with_distance()
    test_switch_off_creates_nothing()
    print("\nall bandit_fire tests passed")
