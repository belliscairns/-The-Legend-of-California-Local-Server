"""Script 45 and the death screen (ds/world/death.py), the injury, the ten seconds nobody attacks, and where one wakes up.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_death.py"""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.update(ALTA_DOWNED="1", ALTA_LIFE_SCRIPT="1", ALTA_DEATH_SCREEN="1", ALTA_INJURY="1", ALTA_RESPAWN="near")

from ds.world import death as D, downed, health as H, producer, respawn as R, script_state, sim  # noqa: E402

sim.load_adic(sim.DEFAULT_ADIC_PATH)


def shapes():
    out = []
    for n, item in enumerate(D.body_scripts("12:c").split(",")[1:]):
        net, _, bits = item.partition(":")
        out.append((20 + n, int(net), dict(script_state.state_for(sim.asset_of(int(net)), 2), branch_value=int(bits, 16))))
    return out


def bits(state):
    return {b for b in range(100) if state["branch_value"] >> b & 1}


def test_a_whole_death():
    now = [100.0]
    h = H.PlayerHealth()
    h.downed.clock = lambda: now[0]
    screen, there = h.downed.screen, [False]
    screen.arrived = lambda: there[0]
    woke = []
    h.on_respawn = lambda: (h.restore(), woke.append(now[0]))

    def at(t, buttons=None):
        now[0] = t
        before = h.version
        h.tick(t) if buttons is None else h.feed_input(buttons, t)
        got = D.with_screen(h, shapes(), int(t * 62.5))
        for rows in (got,):                                            # everything can be written
            producer.encode_ds_data(rows, 2, frame_offset=0)
        life, curtain = got[0][2], got[1][2]
        return h.version != before, bits(life), life["var_values"], bits(curtain), curtain["var_values"][D.FADE_MEMBER]

    _, b, v, c, _ = at(100)
    assert b == {4, 5, 6, 7, 26, 56} and v[D.ALIVE] and v[D.STATE] == 0 and not c
    h.damage(100, "test", now=100.0)
    _, b, v, c, _ = at(101)
    assert b == {4, 5, 8, 31, 56, 81, 83, 84} and v[D.ALIVE] and v[D.STATE] == 1 and not c
    at(102, ()), at(103, (25,))
    assert at(106, (25,))[2][D.STATE] == 2                             # gave up: dead, F still held
    changed, b, v, c, _ = at(107.4)
    assert not changed and 74 not in b and not v[D.ALIVE] and v[D.AWAITING] and not c
    changed, b, *_ = at(107.6)
    assert changed and 74 in b and 77 not in b
    changed, b, v, c, fade = at(109.1)
    assert changed and 77 in b and c == {2} and fade.target == 1.0 and v[D.FALLING] and not v[D.CAN_WAKE]
    assert not at(110.9, (25,))[2][D.CAN_WAKE]
    changed, b, v, c, again = at(111.1, (25,))
    assert changed and v[D.CAN_WAKE] and again == fade                 # the picture goes on, it does not start again
    at(115, (25,))
    assert h.down                                                      # a key held since before does nothing
    click = {"NodeId": {"Data": {"EntityId": 3, "InstanceId": 20, "NodeIndex": 73}}, "PulseName": "OnResurrectClicked", "Parameters": []}
    other = {"NodeId": {"Data": {"EntityId": 3, "InstanceId": 4, "NodeIndex": 77}}, "PulseName": "x", "Parameters": []}
    assert not D.feed_click(h, 3, 20, other) and h.down and D.feed_click(h, 3, 20, click)
    _, b, v, c, fade = at(116)
    assert woke == [116] and b == {4, 5, 6, 7, 26, 56} and v[D.ALIVE] and not v[D.AWAITING] and not v[D.CAN_WAKE] and not v[D.FALLING]
    assert c == {2} and fade.value(9999) == 1.0 and h.current == 100
    assert not at(120)[0]                                              # still on the way there
    there[0] = True
    changed, _, _, c, fade = at(121)
    assert changed and c == {2} and fade.target == 0.0
    changed, _, _, c, _ = at(122.3)
    assert changed and not c
    assert not at(200)[0]
    # The second fall within five minutes: dead at once.
    h.damage(100, "test", now=201.0)
    assert h.downed.phase == downed.DEAD and h.injury.farther == 2.0
    assert at(206.1)[2][D.CAN_WAKE] and not at(206.5, ())[2] is None
    at(207, (25,)), at(207.1)
    assert len(woke) == 2 and not h.down                               # Interact does what the button does
    assert screen.fresh((25, 3)) == (3,) and screen.fresh((25,)) == () # the same press does nothing else
    assert screen.fresh(()) == () and screen.fresh((25,)) == (25,)     # let go, and pressed anew
    h.damage(100, "test", now=600.0)
    assert h.downed.phase == downed.BLEEDING                           # the injury is over


def test_nobody_is_stuck():
    h = H.PlayerHealth()
    h.on_respawn = h.restore
    h.damage(100, "x", now=0.0)
    h.tick(31), h.tick(36.5), h.tick(31 + 5 + D.WAITS - 1)
    assert h.down
    h.tick(31 + 5 + D.WAITS + 0.1)
    assert not h.down


def test_the_place():
    body, points = (0.0, 0.0, 0.0), [(10_000.0, 0, 0), (20_000.0, 0, 0), (29_000.0, 0, 0), (55_000.0, 0, 0)]
    assert R.choose(body, points)[0][0] == 29_000
    assert R.choose(body, points, enemies=[(30_000.0, 0, 0)])[0][0] == 20_000
    assert R.choose(body, points, times=2.0)[0][0] == 55_000
    assert R.choose(body, [(10_000.0, 0, 0), (20_000.0, 0, 0)], times=2.0, enemies=[(20_000.0, 0, 0)])[0][0] == 10_000
    near = dict(enemies=[(10_000.0, 0, 0)])
    far = [points[0], (45_000.0, 0, 0), (60_000.0, 0, 0)]              # a quiet point farther back on the way, before the start
    assert R.choose(body, far, start=(-400_000.0, 0, 0), **near)[0][0] == 45_000
    assert R.choose(body, points[:1], **near)[0][0] == 10_000                              # there is no other
    assert R.choose(body, points[:1], start=(100.0, 0, 0), **near)[0][0] == 100            # nobody is where he died: better than beside one
    assert R.choose(body, points[:1], start=(100.0, 0, 0), enemies=[(5_000.0, 0, 0)])[0][0] == 10_000
    assert R.choose(body, points[:1], start=(-40_000.0, 0, 0), **near) is None             # the start it is
    assert R.choose(body, points[:1], start=(-40_000.0, 0, 0), safe=[(0, 50_000.0, 0)], **near)[0][1] == 50_000
    assert R.choose(body, [], safe=[(90_000.0, 0, 0), (80_000.0, 0, 0), (100.0, 0, 0)])[0][0] == 80_000


def test_injury_and_peace():
    h = H.PlayerHealth()
    assert not h.injury.unseen()
    import time
    h.injury.woke(time.monotonic())
    assert h.injury.unseen()
    h.injury.attacked()
    assert not h.injury.unseen()
    from ds.world.healing import Healing
    heal = Healing(SimpleNamespace(health=h, clock=0.0, at=None))
    assert heal.minor == 0
    h.injury.fell(time.monotonic())
    assert heal.minor == 1
    heal.minor = 0
    assert h.injury.left() == 0


def test_off_changes_nothing():
    kept = {k: os.environ.pop(k) for k in ("ALTA_LIFE_SCRIPT", "ALTA_DEATH_SCREEN", "ALTA_INJURY")}
    try:
        h = H.PlayerHealth()
        assert D.body_scripts("12:c") == "12:c" and h.downed.screen is None
        h.damage(100, "x", now=0.0), h.restore(), h.damage(100, "x", now=1.0)
        assert h.downed.phase == downed.BLEEDING
    finally:
        os.environ.update(kept)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
