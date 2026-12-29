"""The server's world on its own: the player's health, damage and respawn, and a non-flat terrain. Things that come and
go are in test_world_changes.py. Standalone (no pytest): `python tests/test_world_sim.py`.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world.health import MAX_HEALTH
from ds.world.sim import Simulation, terrain_height, SPAWN_XY

results = {"pass": 0, "fail": 0}
def _ok(n): results["pass"] += 1; print("OK   " + n)


def test_a_new_player_is_whole_and_alone():
    sim = Simulation()
    sim.spawn_player()
    assert sim.vitals is not None and sim.vitals.hp == MAX_HEALTH and sim.vitals.alive
    assert not sim.things and sim.bag is None, "nothing the game is not told about"
    _ok("a_new_player_is_whole_and_alone")


def test_terrain_is_not_flat():
    a = terrain_height(SPAWN_XY[0], SPAWN_XY[1])
    b = terrain_height(SPAWN_XY[0] + 4000.0, SPAWN_XY[1] + 1200.0)
    assert a != b, "terrain must vary with position"
    assert terrain_height(123.0, 456.0) == terrain_height(123.0, 456.0), "must be deterministic"
    _ok("terrain_is_not_flat")


def test_damage_death_and_respawn():
    sim = Simulation()
    sim.spawn_player()
    assert sim.apply_damage(30.0) == 70.0
    assert sim.heal(100.0) == MAX_HEALTH, "heal clamps at max"
    assert sim.apply_damage(MAX_HEALTH) == 0.0
    assert not sim.vitals.alive and sim.vitals.deaths == 1
    assert sim.apply_damage(10.0) == 0.0, "dead player takes no more damage"
    sim.respawn()
    assert sim.vitals.alive and sim.vitals.hp == MAX_HEALTH
    assert sim.player.position[:2] == SPAWN_XY
    _ok("damage_death_and_respawn")


def test_bad_inputs_rejected():
    sim = Simulation(); sim.spawn_player()
    try:
        sim.apply_damage(-5.0); raise AssertionError("expected ValueError")
    except ValueError:
        pass
    _ok("bad_inputs_rejected")


TESTS = [test_a_new_player_is_whole_and_alone, test_terrain_is_not_flat, test_damage_death_and_respawn,
         test_bad_inputs_rejected]

if __name__ == "__main__":
    for t in TESTS:
        try:
            t()
        except AssertionError as e:
            results["fail"] += 1; print("FAIL %s: %s" % (t.__name__, e))
    print("\n%d pass, %d fail" % (results["pass"], results["fail"]))
    sys.exit(1 if results["fail"] else 0)
