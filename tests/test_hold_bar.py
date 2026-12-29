"""Holding F (ds/world/hold_bar.py: ALTA_HOLD_COUNTS, ALTA_HOLD_BAR), in the whole server with a stand-in game: a tap is enough, the game's
seconds count, what takes long goes on by itself with its bar. Standalone: `python tests/test_hold_bar.py [part of a name]`."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_lost_gear import ON, cash, die, go_to, wake                     # noqa: E402
from tests.test_prompts import MORE, face, faults                               # noqa: E402
from tests.test_trade_play import F, Started                                    # noqa: E402
from ds.world import coffin, hold_bar as H, hud_status, producer, prompts as Q, shop_window as W, sim    # noqa: E402

BOX = {**ON, "ALTA_COFFIN_PROMPT": "1", "ALTA_COFFIN_WINDOW": "1", "ALTA_LOOT_WINDOW": "all"}
BODY = [(7, 279, {})]


def fresh():
    H._now, H._broken = None, False
    for n in (H.PART_NUMBER, H.BOX_TEXT):
        producer.ANNOUNCED.pop(n, None)


def boxed(g):
    """They died and stand before their box. -> its number"""
    die(g)
    g.play(seconds=2.0)
    wake(g)
    (number,) = g.server.lost_gear.things
    go_to(g, number)
    s, aim = g.server, Q.aim(g.server)                   # the stand-in game always looks level: here it looks at the box when it is near
    aim.target = lambda pitch, yaw: number if number in s.world.things and math.dist(
        s.world.player.position, s.world.things[number].place) < 250 else None
    g.play(seconds=0.3)
    return number


def opened():
    return W._now is not None and W._now.here() and bool(W._now.open)


def clean(g):
    bad = [x for x in g.faults.lines if "HOLD" in x or "PROMPT" in x or "PRODUCER" in x]
    assert not bad and not g.server.world_errors, (bad, g.server.world_errors)


def bare(rows):
    return [(i, net, dict(st, var_values={}, start_values={})) for i, net, st in rows]      # the reader reads no variables


def test_a_tap_and_a_hold():
    with Started(ALTA_HOLD_COUNTS="1", ALTA_PROMPTS="1", **MORE) as g:
        fresh()
        s, w = g.server, g.server.world
        g.say("/spawn chest", 1.0)
        chest, aim = next(iter(s.loot.boxes)), Q.aim(s)
        pitch, yaw = face(g, chest)
        for seconds in (0.11, 0.19, 0.24):               # the twelve taps of run 20261224-141647
            aim.down, aim.hold = False, None
            assert aim.feed([F, 3], pitch, yaw, False) == [3], "it is not known yet whether it is a tap"
            aim.done()
            w.clock += seconds
            assert aim.feed([], pitch, yaw, False) == [F] and w.aimed == chest, "the tap, when the key comes up"
            aim.done()
            assert aim.feed([], pitch, yaw, False) == [], "and once only"
            aim.done()
        assert aim.feed([F], pitch, yaw, False) == []
        w.clock += 0.25
        assert aim.feed([F], pitch, yaw, False) == [F], "the game's own seconds"
        aim.done()
        assert aim.feed([], pitch, yaw, False) == [], "not a second time when it comes up"
        aim.feed([F], pitch, yaw, False)
        aim.feed([F], pitch, yaw + 90, False)
        w.clock += 0.9
        assert aim.feed([], pitch, yaw + 90, False) == [F] and w.aimed == chest, "he looked away: no bar was there, so nothing was broken off"
        aim.feed([F], pitch, yaw, False)
        aim.feed([F], pitch, yaw, True)
        assert aim.feed([], pitch, yaw, False) == [], "a window came: the key is for the window"
        aim.feed([F], pitch, yaw, False)
        w.remove_thing(chest)
        assert aim.feed([], pitch, yaw, False) == [], "it is gone"
        assert H.with_parts(BODY, 3) is BODY
        assert not faults(g), faults(g)


def test_a_tap_opens_a_chest_in_the_game():
    for how in ({}, {"ALTA_HOLD_COUNTS": "1"}):
        with Started(ALTA_PROMPTS="1", ALTA_BAG="stone*1", **{**MORE, **how}) as g:
            fresh()
            s = g.server
            g.say("/spawn chest", 1.0)
            chest = next(iter(s.loot.boxes))
            face(g, chest)
            aim = Q.aim(s)
            aim.target = lambda pitch, yaw: chest        # the stand-in game always looks level
            s.loot.nearest = lambda *a, **k: chest
            opens, real = [], s.loot.open
            s.loot.open = lambda number, *a, **k: (opens.append(number), real(number, *a, **k))[1]
            g.play(F, seconds=0.13), g.play(seconds=0.3)
            assert opens == [chest], (how, opens)
            clean(g)


def test_the_form():
    fresh()
    assert H.fits() == "" and producer.ds_asset_id(H.PATH) == 0x23693704f56dc1fa
    assert sim.ADIC_RECORDS[3] == "GameUI"
    assert set(range(27000, 27100)) >= {H.PART_NUMBER, H.BOX_TEXT} and set(range(21200, 21220)) >= {H.ON_BODY, H.ON_BODY_PART}


def test_the_bar_at_a_lost_gear_box():
    with Started(ALTA_HOLD_COUNTS="1", ALTA_HOLD_BAR="1", **BOX) as g:
        fresh()
        s = g.server
        before = cash(s)
        number = boxed(g)
        assert Q.shown(s.world, number).kind == coffin.KIND and Q.aim(s).seconds(number) == 4.0
        g.play(F, seconds=0.13)
        assert H._now is None and not opened()
        g.play(seconds=1.0)
        assert H._now is not None and not opened(), "a tap begins it, and it goes on by itself (READ)"
        g.play(seconds=3.2)
        assert H._now is None and opened(), "after its 4 s"
        s.panels._show(None)
        g.play(seconds=1.5)
        room, version = s.world.room_bits - s.world.used_bits(), s.panels.version
        g.play(F, seconds=1.0)
        bar = H._now
        assert bar is not None and bar.of == ("box", number) and s.panels.version == version + 1, g.faults.lines
        assert producer.ANNOUNCED[H.PART_NUMBER] == producer.ds_asset_id(H.PATH) and producer.ANNOUNCED[H.BOX_TEXT] == H.TEXTS["box"]
        # what goes out
        rows = H.with_parts([*BODY, (99999, 279, {})], 3)
        assert [(i, n) for i, n, _ in rows] == [(7, 279), (21200, 10), (21201, 27000), (99999, 279)]
        thing, part = rows[1][2], rows[2][2]
        assert (thing["branch_value"], part["branch_value"], part["parent"]) == (1 << 19, 1, 21200) and "parent" not in thing or not thing.get("parent")
        values = thing["var_values"]
        assert sorted(values) == [2, 8, 16, 17, 27, 28, 29, 30, 31, 32, 34, 36]
        assert values[27] == 4.0 and values[34] is False and values[36] is True
        now = values[16].value(s.world.producer.frame_index)
        assert abs(now - (s.world.clock - bar.since)) < 0.1, (now, s.world.clock - bar.since)
        base = [(7, 279, dict(hud_status._shape(279), branch_value=0, var_values={}))]
        whole, none = producer.encode_ds_data([*base, *rows[1:3]], 2), producer.encode_ds_data(base, 2)
        said, was = producer.BitWriter(), producer.BitWriter()
        producer.write_announced(said, {n: producer.ANNOUNCED[n] for n in (27000, 27001)}), producer.write_announced(was, {})
        bits = whole.num_bits - none.num_bits + said.num_bits - was.num_bits
        print("   bits of a message while it shows:", bits, "of them the two numbers:", said.num_bits - was.num_bits, "free room there:", room)
        assert bits < H.BITS <= 2 * bits, bits
        r = producer.BitReader(producer.encode_ds_data([*base, *bare(rows[1:3])], 2).to_bytes())
        r.read_bit()
        back = producer.decode_ds_data(r)["instances"]
        assert len(back) == 3, back
        # Escape: broken off, nothing opened
        g.play(31, seconds=0.1), g.play(seconds=0.2)
        assert H._now is None and not opened() and s.panels.version > version + 1 and H.with_parts(BODY, 3) is BODY
        g.play(seconds=6.0)
        assert H.PART_NUMBER not in producer.ANNOUNCED and H.BOX_TEXT not in producer.ANNOUNCED, "at rest nothing of it is told"
        # the whole 4 s
        g.play(F, seconds=3.8)
        assert H._now is not None and not opened()
        g.play(F, seconds=0.5)
        assert H._now is None and opened(), "it opens at the end, and the bar is gone"
        g.play(seconds=0.5)
        s.panels._show(None)
        assert cash(s) < before, "opening takes nothing"
        clean(g)


def test_it_goes_when_he_looks_away_or_goes_down_or_leaves():
    with Started(ALTA_HOLD_COUNTS="1", ALTA_HOLD_BAR="1", **BOX) as g:
        fresh()
        s, number = g.server, boxed(g)
        g.play(F, seconds=1.0)
        assert H._now is not None
        aim, real = Q.aim(s), Q.aim(s).target
        aim.target = lambda pitch, yaw: None
        g.play(F, seconds=0.1)
        aim._found = lambda *a: False                    # farther aside than the 15 degrees more that the game allows
        g.play(F, seconds=0.1)
        assert H._now is None, "he looks away"
        aim.target = real
        del aim._found
        g.play(seconds=5.0)
        assert not opened(), "it was broken off"
        g.play(F, seconds=0.1), g.play(seconds=0.9)
        assert H._now is not None
        s.world.health.current -= 5.0
        g.play(seconds=5.0)
        assert H._now is None and not opened(), "a hit breaks it off"
        g.play(F, seconds=0.1), g.play(seconds=0.9)
        assert H._now is not None
        x, y, z = s.world.player.position
        s.world.player.position = (x - 2000, y, z)
        g.play(F, seconds=0.1)
        assert H._now is None, "he walks away"
        go_to(g, number)
        s.panels._show(None)
        g.play(seconds=0.5), g.play(F, seconds=1.0)
        assert H._now is not None
        g.say("/kill")
        g.play(F, seconds=0.2)
        assert H._now is None, "down"
        clean(g)
        # no input any more: it ends by itself
        H._now = bar = H.Bar(s, ("box", number), 4.0, s.world.clock)
        s.world.things = dict(s.world.things)            # a new game (sim.new_game): this bar is of the join before
        assert not bar.here() and H.with_parts(BODY, 3) is BODY


def test_no_room_and_off():
    with Started(ALTA_HOLD_COUNTS="1", ALTA_HOLD_BAR="1", **BOX) as g:
        fresh()
        s = g.server
        boxed(g)
        room, s.world.room_bits = s.world.room_bits, s.world.used_bits() + H.BITS - 1
        g.play(F, seconds=1.0)
        assert H._now is None and H.PART_NUMBER not in producer.ANNOUNCED
        s.world.room_bits = room
        g.play(seconds=3.5)
        assert opened(), "without a bar it goes on all the same"
        clean(g)
    with Started(**BOX) as g:
        fresh()
        boxed(g)
        assert not any(Q.hold_of(kind) for kind in Q.KINDS)
        g.play(F, seconds=0.1)
        assert opened() and H._now is None and H.with_parts(BODY, 3) is BODY and H.PART_NUMBER not in producer.ANNOUNCED


def test_no_bar_while_skinning():
    """READ DR_Component_Harvestable [2]: HideProgressBar is true for all that is harvested."""
    with Started(ALTA_HOLD_BAR="1", ALTA_GATHER="1", ALTA_BAG="skinning_knife_t1*1", **{**MORE, "ALTA_PROMPTS": "1"}) as g:
        fresh()
        s = g.server
        g.say("/spawn doe", 1.0)
        doe = next(n for n, t in s.world.things.items() if t.key == "doe" or "doe" in str(t.key).lower())
        s.combat.dead.add(doe)
        s.gather.body = lambda: doe
        g.play(F, seconds=1.0)
        assert s.gather._skin is not None and H._now is None
        g.play(F, seconds=4.7)
        assert H._now is None and doe in s.gather.skinned
        clean(g)


def test_a_tap_skins():
    """READ DR_PlayerBody_Interact 45: nobody has to keep the key down."""
    with Started(ALTA_HOLD_COUNTS="1", ALTA_GATHER="1", ALTA_BAG="skinning_knife_t1*1", **{**MORE, "ALTA_PROMPTS": "1"}) as g:
        fresh()
        s, w = g.server, g.server.world
        g.say("/spawn doe", 1.0)
        doe = next(n for n, t in w.things.items() if "doe" in str(t.key).lower())
        s.combat.dead.add(doe)
        Q.show(w, doe, "carcass")
        s.gather.body = lambda: doe
        aim, done, at = Q.aim(s), [], doe
        aim.target = lambda pitch, yaw: at
        aim._found = lambda *a: False
        s.gather.skin = done.append
        g.play(F, seconds=0.12), g.play(seconds=4.5)
        assert s.gather._skin is not None and not done
        g.play(seconds=0.8)
        assert done == [doe] and s.gather._skin is None
        g.play(F, seconds=0.12), g.play(seconds=1.0)
        at = None
        g.play(seconds=5.0)
        assert done == [doe] and s.gather._skin is None, "he looks away"


if __name__ == "__main__":
    sim.load_adic(sim.DEFAULT_ADIC_PATH)
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or any(a in name for a in sys.argv[1:])):
            test(), print(name, "OK")
