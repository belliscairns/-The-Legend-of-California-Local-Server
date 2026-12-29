"""Getting on, riding and getting off the owned animal (ds/world/mounts.py). No game, no port."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from ds.world import horses, mounts  # noqa: E402
from test_horses import stable  # noqa: E402


def rider():
    s, world, _, _, _ = stable()
    s.buy("mule")
    lines = []
    return mounts.Riding(s, lines.append), s, world, lines


def both(r, s, dt):
    s.step(dt)
    r.step(dt)


def test_off_without_the_switch():
    s, _, _, _, _ = stable()
    os.environ.pop("ALTA_MOUNTS", None)
    assert mounts.from_env(s) is None
    os.environ["ALTA_MOUNTS"] = "1"
    try:
        assert mounts.from_env(None) is None, "no riding without horses"
        assert isinstance(mounts.from_env(s), mounts.Riding)
    finally:
        del os.environ["ALTA_MOUNTS"]


def test_mount_ride_dismount():
    r, s, world, _ = rider()
    assert r.state == mounts.OFF and "not riding" in r.dismount() and "not riding" in r.set_gait("trot")
    assert "get on" in r.mount() and r.state == mounts.MOUNTING and s.ridden
    assert "already" in r.mount()
    both(r, s, 0.5)
    assert r.state == mounts.MOUNTING and r.speed() == 0.0
    both(r, s, 0.6)
    assert r.state == mounts.RIDING and r.gait == "walk" and r.speed() == s.rules["speed"]["walk"]
    world.player.position = (800.0, 600.0, 0.0)
    both(r, s, 0.1)
    assert s.animal.place == (800.0, 600.0, 0.0) and world.things[s.number].place == (800.0, 600.0, 0.0)
    world.player.position = (60000.0, 0.0, 0.0)       # a long ride: it is never put away under the rider
    both(r, s, 0.1)
    assert s.number in world.things and s.animal.place == (60000.0, 0.0, 0.0)
    assert "get off" in r.dismount() and r.state == mounts.DISMOUNTING
    both(r, s, 1.1)
    assert r.state == mounts.OFF and not s.ridden
    assert s.animal.place == (60000.0, 0.0, 0.0), "it stays where it was ridden to"
    world.player.position = (60100.0, 0.0, 0.0)
    both(r, s, 0.1)
    assert s.animal.place == (60000.0, 0.0, 0.0), "on foot the animal no longer moves with the player"


def test_too_far_or_none_or_down():
    s, world, _, _, _ = stable()
    r = mounts.Riding(s)
    assert "own no animal" in r.mount()
    s.buy("mule")
    world.player.position = (2000.0, 0.0, 0.0)
    assert "too far" in r.mount() and r.state == mounts.OFF and not s.ridden
    world.player.position = s.animal.place
    s.hurt(1000.0)
    assert "down" in r.mount() and r.state == mounts.OFF


def test_gaits():
    r, s, _, lines = rider()
    r.mount()
    both(r, s, 1.1)
    assert "Gaits" in r.set_gait("fly")
    assert "Trot" in r.set_gait("trot") and r.speed() == s.rules["speed"]["trot"]
    assert "Gallop" in r.set_gait("gallop") and r.speed() == s.rules["speed"]["gallop"]
    both(r, s, 60.0)
    assert r.gait == "gallop" and r.speed() == s.rules["speed"]["gallop"], "a horse does not tire (READ)"


def test_bond_grows_while_riding():
    r, s, _, _ = rider()
    both(r, s, 100.0)
    assert s.animal.bond == 0.0, "not ridden, no bond"
    r.mount()
    both(r, s, 1.1)
    both(r, s, 100.0)
    assert abs(s.animal.bond - 3.0) < 1e-6            # READ: .03 a second ridden
    r.set_gait("gallop")
    both(r, s, 5.0)
    assert abs(s.animal.bond - 3.4) < 1e-6            # READ: .08 a second galloping
    s.animal.bond = horses.BOND_MAX
    both(r, s, 5.0)
    assert s.animal.bond == horses.BOND_MAX


def test_death_under_the_rider():
    r, s, world, lines = rider()
    r.mount()
    both(r, s, 1.1)
    s.hurt(1000.0)
    both(r, s, 0.1)
    assert r.state == mounts.OFF and not s.ridden and any("thrown" in line for line in lines)
    assert not world.things and s.animal is not None


def test_leaving_ends_the_ride_and_keeps_the_animal():
    r, s, world, _ = rider()
    r.mount()
    both(r, s, 1.1)
    world.player.position = (900.0, 0.0, 0.0)
    both(r, s, 0.1)
    r.set_gait("gallop")
    both(r, s, 3.0)
    saved_horse, saved_ride = s.dump(), r.dump()
    s.load(saved_horse)
    r.load(saved_ride)
    assert r.state == mounts.OFF and not s.ridden
    assert s.animal.place == (900.0, 0.0, 0.0)
    both(r, s, 0.1)
    assert len(world.things) == 1


def test_the_wire_plan_is_silent_without_its_switch():
    r, s, _, _ = rider()
    os.environ.pop("ALTA_MOUNTS_WIRE", None)
    assert r.wire_plan(3) is None
    os.environ["ALTA_MOUNTS_WIRE"] = "1"
    try:
        plan = r.wire_plan(3)
        assert plan["not_seen_in_the_game"] and plan["horse"]["members"] == {41: None}
        r.mount()
        plan = r.wire_plan(3)
        assert plan["horse"]["members"] == {41: 3} and plan["owner"]["members"] == {1: s.number}
    finally:
        del os.environ["ALTA_MOUNTS_WIRE"]


def test_stable_keys():
    s, world, purse, _, _ = stable()
    r = mounts.Riding(s)
    def press(*keys, blocked=False, keeper=42):
        r.controls((), False, False, keeper)
        for _ in range(3):
            r.controls(keys, False, blocked, keeper)
    press(26)
    assert s.animal is None
    world.clock += 6
    press(26)
    press(26, blocked=True)
    press(26)
    press(26, keeper=84)
    assert s.animal is None
    press(26, 18)
    assert s.animal is None
    press(26, 18)
    assert s.animal.kind == "mule" and list(purse.amounts.values()) == [50]
    press(17)                                            # H, the game's own "Summon Mount" key
    assert s._whistle > 0
    both(r, s, 2)
    s._whistle = None
    press(51)                                            # Y still calls it
    assert s._whistle > 0
    both(r, s, 2)
    press(26)
    both(r, s, 2)
    r.controls([18], True, False)
    assert r.state == mounts.RIDING and r.gait == "gallop"
    press(26)
    both(r, s, 2)
    assert not s.ridden


def test_the_summon_key():
    """H (bit 17) with nobody to call says so; with an animal the player whistles: the arm when the hands are free, else the voice."""
    s, world, purse, _, _ = stable()
    lines = []
    r = mounts.Riding(s, lines.append)
    r.controls((), False, False)
    r.controls((17,), False, False)
    assert lines and "own no animal" in lines[-1]
    r.controls((), False, False)
    r.controls((51,), False, False)                      # Y is the window's key: it says nothing without an animal
    assert len(lines) == 1
    s.buy("mule")

    class Arms:
        free, shown = True, []
        def hand(self, word, seconds):
            if self.free:
                self.shown.append((word, seconds))
            return self.free

    class Server:
        body_anim = Arms()

    r.server = Server()
    r.controls((), False, False)
    r.controls((17,), False, False)
    assert "whistle" in lines[-1] and Arms.shown == [("Whistle", horses.WHISTLE_SECONDS)]
    Arms.free = False                                    # a weapon in the hand: no arm, and the voice must not raise without a game
    r.controls((), False, False)
    r.controls((17,), False, False)
    assert "whistle" in lines[-1] and len(Arms.shown) == 1


def test_chat():
    r, s, _, _ = rider()
    assert r.answer("/horse") is None and r.answer("hello") is None
    assert "get on" in r.answer("/mount")
    both(r, s, 1.1)
    assert "Trot" in r.answer("/gait trot") and "get off" in r.answer("/dismount")


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
    print("all passed")
