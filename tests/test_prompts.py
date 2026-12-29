"""The button on things one can use (ds/world/prompts.py, ALTA_PROMPTS). Run: PYTHONPATH=. python tests/test_prompts.py"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import prompts as Q  # noqa: E402
from tests.test_trade_play import F, Started  # noqa: E402

MORE = dict(ALTA_BEACH="8", ALTA_STICKS="1", ALTA_TIMBER="1", ALTA_MAIL_WINDOW="letters", ALTA_MAILBOX="1", ALTA_ANIMALS="wander",
            ALTA_SOLID="1", ALTA_COMBAT_ANIMALS="1", ALTA_LOOT="drops")
BAD = ("PROMPT", "failed", "PRODUCER", "NOT sent", "refused", "no recorded")


def faults(g):
    return [x for x in g.faults.lines if any(w in x for w in BAD)]


def buttons(g):
    out = {}
    for n, t in g.server.world.things.items():
        b = Q.shown(g.server.world, n)
        if b is not None:
            out.setdefault(b.kind, []).append((n, t.key, b.live))
    return out


def face(g, number, far=90.0):
    """The player stands `far` in front of it and looks at its dot. -> pitch, yaw"""
    w, t = g.server.world, g.server.world.things[number]
    x, y, z = t.place
    w.player.position = (x - far, y, z)
    a = Q.aim(g.server)
    g.server.commands.look(0.0, 0.0)
    if g.server.combat is not None:
        g.server.combat.pitch = g.server.combat.yaw = 0.0
    ex, ey, ez = a.eye()
    ax, ay, up = Q.shown(w, number).dot
    turn = math.radians((t.entity.rotation or (0, 0, 0))[1])
    x, y = x + ax * math.cos(turn) - ay * math.sin(turn), y + ax * math.sin(turn) + ay * math.cos(turn)
    return math.degrees(math.atan2(z + up - ez, math.hypot(x - ex, y - ey))), math.degrees(math.atan2(y - ey, x - ex))


def test_off_without_the_switch():
    with Started(**MORE) as g:
        g.play(seconds=1.0)
        assert not buttons(g) and Q.aim(g.server) is None and Q.body_scripts("12:c") == "12:c"


def test_the_kinds():
    with Started(ALTA_PROMPTS="1", **MORE) as g:
        for what in ("chest", "horse", "mule", "doe", "vendor", "stone", "supply_box"):
            print("   ", g.say(f"/spawn {what}", 0.5))
        g.play(seconds=3.0)
        have = buttons(g)
        for kind, rows in have.items():
            print("   ", kind, rows[:3])
        assert {"pick", "chest", "vendor", "mailbox", "sack", "carcass", "horse", "mule"} <= set(have), (set(have), faults(g))
        assert all(live == (kind != "carcass") for kind, rows in have.items() for _, _, live in rows)
        assert not faults(g), faults(g)
        from ds.world import producer
        print("    announced:", {n: t for n, t in producer.ANNOUNCED.items() if 13450 <= n <= 13499})


def test_one_choice_and_the_time():
    with Started(ALTA_F_HOLD="1", ALTA_PROMPTS="1", **MORE) as g:
        s, w = g.server, g.server.world
        g.say("/spawn chest", 1.0)
        chest, aim = next(iter(s.loot.boxes)), Q.aim(s)
        pitch, yaw = face(g, chest)
        assert aim.target(pitch, yaw) == chest
        assert aim.target(pitch, yaw + 90) != chest and aim.target(60.0, yaw) is None
        aim.down = False
        assert aim.feed([F, 3], pitch, yaw, False) == [3], "not held long enough"
        assert w.aimed == chest and Q.skips(w, chest + 1) and not Q.skips(w, chest)
        aim.done()
        assert w.aimed is None and not Q.skips(w, chest + 1)
        w.clock += 0.3
        assert F in aim.feed([F], pitch, yaw, False)
        assert F in aim.feed([F], pitch, yaw, False), "still down"
        aim.feed([], pitch, yaw, False)
        aim.feed([F], pitch, yaw, False)
        w.clock += 1
        assert F not in aim.feed([F], pitch, yaw + 90, False), "he looked away"
        aim.feed([], pitch, yaw, False)
        assert F in aim.feed([F], 80.0, yaw, False), "nothing in the middle: as before"
        aim.done()


def test_a_tap_is_enough():
    """Run 20261224-141647: 12 taps of 0.11 to 0.19 s on plants, sticks and chests, and nothing happened."""
    with Started(ALTA_PROMPTS="1", **MORE) as g:
        g.say("/spawn chest", 1.0)
        s, w = g.server, g.server.world
        chest, aim = next(iter(s.loot.boxes)), Q.aim(s)
        pitch, yaw = face(g, chest)
        aim.down = False
        assert F in aim.feed([F], pitch, yaw, False), "the first input with the key down"
        aim.done()
        assert not any(Q.hold_of(kind) for kind in Q.KINDS) and Q.KINDS["carcass"].needs == 5.0
        assert not faults(g), faults(g)


def test_a_fault_a_wobble_and_the_feet():
    with Started(ALTA_F_HOLD="1", ALTA_PROMPTS="1", ALTA_GATHER="1", **MORE) as g:
        s, w = g.server, g.server.world
        g.say("/spawn chest", 1.0)
        chest, aim = next(iter(s.loot.boxes)), Q.aim(s)
        pitch, yaw = face(g, chest)
        aim.down = False
        aim.feed([F], pitch, yaw, False)
        w.clock += 0.3
        assert F in aim.feed([F], pitch, yaw, False)
        assert F in aim.feed([F], pitch, yaw + 40, False) and w.aimed == chest, "the held key stays with its thing"
        aim.feed([], pitch, yaw, False)
        picked, gather = [], getattr(s, "gather", None)
        if gather is not None:
            gather.pick, gather.body = lambda own: picked.append(own), lambda: None
            for w.aimed in (chest, None):
                gather._held = frozenset()
                gather._feed([F], False, False)
            assert picked == [None], "nothing at the feet while another thing has the button"
        else:
            print("    no gathering in this test's server")
        Q.shown(w, chest).kind = "nobody knows this"
        assert aim.feed([F], pitch, yaw, False) == [F] and w.aimed is None, "a fault must not stop the input"
        aim.done()


def test_the_games_own_stone_goes_before_ours():
    """Run 035528: the game showed "Branch [F] Harvest" and F took the shore's rock 2 m beside it and opened the mail."""
    from ds.world import beach, foliage
    with Started(ALTA_F_HOLD="1", ALTA_PROMPTS="1", ALTA_GATHER="1", **MORE) as g:
        s, w = g.server, g.server.world
        assert s.gather is not None and s.beach is not None
        rock = next(f for f in s.beach.finds if f.number is not None)
        x, y, z = rock.place
        w.player.position = (x - 150.0, y, z)
        aim = Q.aim(s)
        ex, ey, ez = aim.eye()
        branch = foliage.Thing("a_branch", {"kind": "pick", "recipe": "DCR_ResourceNode_Branch"}, (ex, ey + 110.0, z, 1.0))

        class Near:
            known = staticmethod(lambda x, y: True)
            around = staticmethod(lambda x, y, far, kind=None: [branch] if kind == "pick" else [])
        s.gather.places = Near()
        pitch, yaw = math.degrees(math.atan2(z + 30 - ez, 110.0)), 90.0
        assert aim.target(pitch, yaw) == ("own", branch)
        aim.down = False
        assert F not in aim.feed([F], pitch, yaw, False)
        w.clock += 0.3
        keys = aim.feed([F], pitch, yaw, False)
        assert F in keys and aim.sign.number is None and Q.own_thing(w) is branch
        assert s.beach.nearest() is None and Q.skips(w, rock.number)
        s.gather._held = frozenset()
        s.gather.feed_input(keys, yaw, False, False)
        assert ("pick", branch.id, 0) in s.gather.sites, "the branch that shows the button is the one that is taken"
        aim.done()
        assert not faults(g), faults(g)


def test_own_horse_and_a_button_that_changes():
    with Started(ALTA_PROMPTS="1", **MORE) as g:
        g.say("/spawn horse", 1.0)
        w = g.server.world
        n = next(n for n, t in w.things.items() if t.key == "horse")
        b, before = Q.shown(w, n), len(g.server.world.producer.entities)
        Q.show(w, n, "own_horse")
        assert b.kind == "own_horse"
        pitch, yaw = face(g, n)
        aim = Q.aim(g.server)
        aim.down = False
        assert aim.feed([F], pitch, yaw, False) == [Q.Z]
        aim.done()
        sign = aim.sign.number
        assert sign in Q.SIGNS and sign in w.producer.entities and aim.sign.at[0] == n and not aim.sign.broken
        from ds.world import producer
        aim.sign.with_body(w.producer.frame_index + 1, 0)
        print("    bits of the button:", w.producer.entities[sign].ds_data(w.producer.frame_index + 1).num_bits)
        g.play(seconds=0.5)
        w.move_thing(n, tuple(v + 9 for v in w.things[n].place))
        aim.sign.show(n)
        assert aim.sign.number == sign, "it moves with the horse"
        aim.sign.show(None)
        Q.hide(w, n)
        assert aim.target(pitch, yaw) != n
        g.play(seconds=1.0)
        assert sign not in w.producer.entities or w.producer.entities[sign].leaving
        assert len(w.producer.entities) <= before + 1 and not faults(g), faults(g)


def test_a_bought_mule_can_be_mounted():
    """It is a bare recipe without script data: run 032108 showed no button on it."""
    with Started(ALTA_PROMPTS="1", ALTA_HORSES="1", ALTA_PURSE="1", **MORE) as g:
        g.say("/spawn stable_vendor", 0.7)
        w = g.server.world
        face(g, buttons(g)["vendor"][-1][0])
        g.say("/give coins_gold 500", 0.7)
        assert "bought a mule" in str(g.say("/horse buy mule", 0.7))
        n = g.server.stable.number
        assert Q.shown(w, n).kind == "own_mule"
        pitch, yaw = face(g, n)
        aim = Q.aim(g.server)
        aim.down = False
        assert aim.feed([F], pitch, yaw, False) == [Q.Z]
        aim.done()
        assert aim.sign.at[0] == n
        assert not faults(g)


def test_a_dead_animal_gets_it():
    with Started(ALTA_PROMPTS="1", **MORE) as g:
        g.say("/spawn doe", 1.0)
        w = g.server.world
        n = next(n for n, t in w.things.items() if Q.shown(w, n) and Q.shown(w, n).kind == "carcass")
        assert not Q.shown(w, n).live
        g.server.combat._die(w.things[n], "front")
        g.play(seconds=3.0)
        assert Q.shown(w, n).live, faults(g)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print(name, "OK")
