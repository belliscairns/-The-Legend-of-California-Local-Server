"""What checker 6 of swarm 14 found (25 December 2026), each fault with its test. Standalone: `python tests/test_check6_swarm14.py [part of a name]`."""
import os
import random
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_hold_bar import boxed, fresh, BODY, BOX                             # noqa: E402
from tests.test_prompts import MORE, face                                         # noqa: E402
from tests.test_trade_play import F, Started                                      # noqa: E402
from tests.test_ammo_wheel import FIRE, R, T2, T3, Play, Table                    # noqa: E402
from ds.world import ammo_wheel as W, client_settings as C, hold_bar as H, producer, prompts as Q    # noqa: E402


def test_a_tap_counts_although_he_looks_elsewhere_when_it_comes_up():
    """The chests, the beach and the shopkeepers ask where he looks NOW: a quick tap in a turn was lost."""
    for walks in (90.0, -100.0):                         # he stands still; he is past it when the key comes up
        with Started(ALTA_PROMPTS="1", ALTA_HOLD_COUNTS="1", ALTA_BAG="stone*1", **MORE) as g:
            fresh()
            s = g.server
            g.say("/spawn chest", 1.0)
            chest = next(iter(s.loot.boxes))
            aim, opens, real = Q.aim(s), [], s.loot.open
            for n in [n for n in s.loot.boxes if n != chest]:
                s.world.remove_thing(n)
            s.loot.open = lambda number, *a, **k: (opens.append(number), real(number, *a, **k))[1]
            g.play(seconds=0.2)
            face(g, chest)
            aim.target = lambda pitch, yaw: chest        # the stand-in game always looks level
            g.play(F, seconds=0.13)
            assert not opens
            aim.target = lambda pitch, yaw: None
            x, y, z = s.world.things[chest].place
            s.world.player.position = (x - walks, y, z)
            g.play(seconds=0.3)
            assert opens == [chest], (walks, opens)
            assert getattr(aim, "late_yaw", None) is None and not s.world_errors


def test_a_for_each_target_gets_no_list_of_copies():
    """READ (shop_window.py): it has none, and the one that was PLAYED was sent without. A list there would be read as something else."""
    with Started(ALTA_HOLD_COUNTS="1", ALTA_HOLD_BAR="1", **BOX) as g:
        fresh()
        boxed(g)
        g.play(F, seconds=1.0)
        rows = [r for r in H.with_parts(BODY, 3) if r[0] in (H.ON_BODY, H.ON_BODY_PART)]
        assert len(rows) == 2 and not any(st.get("custom_data") for _, _, st in rows)
        fresh()
    from tests.test_salvage_window import Station
    with Station() as v:
        assert v.f()
        rows = v.body()
        assert {2743, 4563} <= set(rows) and not any(st.get("custom_data") for _, st in rows.values())


def test_the_click_that_chooses_does_not_shoot():
    with Table((T2, 20), (T3, 20), ALTA_AMMO_KEY="1") as t:
        t.load(5)
        shown = W.Shown(SimpleNamespace(world=SimpleNamespace(clock=0.0, at=lambda *a: None), panels=SimpleNamespace(version=0)), t.a)
        t.hold(0.4, R)
        shown.up = ([T2, T3], [1, 2], 0)
        t.hold(0.03, R, FIRE)
        assert t.a.ammo_pick is not None
        shown.click(W.SLOT_AT, W.S_WIDGET_STATE, W.NOW)  # the kind that is in the gun already
        t.a.reload = ""
        t.hold(0.2, R, FIRE)
        assert t.a.shots == 0 and t.total(T2) == 25 and t.total(T3) == 20


def test_the_numbers_stay_while_a_later_wheel_is_on_its_way_out():
    todo, world = [], SimpleNamespace(clock=0.0)
    world.at = lambda when, do: todo.append((when, do))
    anim = SimpleNamespace(ammo_pick=None)
    shown = W.Shown(SimpleNamespace(world=world, panels=SimpleNamespace(version=0)), anim)
    for shut in (0.0, 4.9):
        world.clock = shut
        assert shown._announced(True)
        shown.up = ([T2], [1], 0)
        shown.look()
    for when, do in todo:
        world.clock = when
        do()
        assert (W.WHEEL in producer.ANNOUNCED) == (when < 9.0), when
    assert W.SLOT not in producer.ANNOUNCED


def test_no_ammunition_is_lost_or_doubled_whatever_the_keys():
    for seed in range(60):
        rng = random.Random(seed)
        with Table((T2, 13), (T3, 9), ALTA_AMMO_KEY="1") as t:
            t.load(3)
            total = 25
            for _ in range(120):
                t.full = rng.random() < 0.3
                before = t.a.shots
                t.hold(rng.choice((0.03, 0.1, 0.3, 1.5)), *rng.sample((R, FIRE, 13, 14), rng.randint(0, 3)), window=rng.random() < 0.1)
                total -= t.a.shots - before
                assert t.total(T2) + t.total(T3) == total, (seed, total, t.a.rounds, t.a.loaded, t.bag.slots)


def test_no_bytes_of_the_settings_call_raise():
    os.environ[C.SWITCH] = "1"
    try:
        rng = random.Random(3)
        for n in range(4000):
            data = bytes(rng.randrange(256) for _ in range(rng.randrange(0, 60)))
            bits = rng.choice((len(data) * 8, rng.randrange(0, 600), 0))
            tips = SimpleNamespace(on=True)
            server = SimpleNamespace(tutorial=tips)
            C.heard(server, SimpleNamespace(name=rng.choice((C.AT_JOIN, C.CHANGED)), params=data, param_bits=bits))
            assert tips.on
        for params, bits in ((None, None), (None, 8), (b"", 9), (b"\xff" * 4, -3)):
            C.heard(SimpleNamespace(), SimpleNamespace(name=C.AT_JOIN, params=params, param_bits=bits))
    finally:
        del os.environ[C.SWITCH]


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or any(w in name for w in sys.argv[1:])):
            test()
            print(name, "OK")
