"""The lamp on the miner's hat (ds/world/miner_light.py), in the whole server with the start file's settings.
Run: python tests/test_miner_light.py [names]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import equipment, fires, miner_light as L, producer as P, still_piece  # noqa: E402
from tests.support import moved_dates, run  # noqa: E402
from tests.test_mine import build, started  # noqa: E402


def lamp(g):
    e = g.server.world.producer.entities.get(L.ENTITY)
    return None if e is None or e.leaving else e


def wear(key=L.HAT):
    worn = equipment.now().worn
    worn.pop("head", None)
    if key:
        worn["head"] = (4242, key)


def test_it_shines_in_the_mine_under_the_hat():
    with started(ALTA_MINER_LIGHT="1") as g:
        world, part = g.server.world, g.server.trade.mine
        number = build(g)
        (x, y, z), _ = part.origin(number)
        world.player.position = (x, y, world.player.position[2])
        assert part.inside(x, y)
        g.play(seconds=1.5)
        assert lamp(g) is None, "no hat, no light"
        wear("hat_fishing_01")
        g.play(seconds=1.0)
        assert lamp(g) is None
        room = world.room_bits
        wear()
        g.play(seconds=1.5)
        e = lamp(g)
        assert e is not None and world.room_bits == room - world.THING_BITS
        for step in range(3):                            # it goes with the head
            world.player.position = (x + 40.0 * step, y, world.player.position[2])
            g.play(seconds=0.2)
            eye = g.server.combat.eye()
            assert all(abs(a - b) < 1.0 for a, b in zip(e.position, eye)), (e.position, eye)
        def heard(seconds):                              # the game says of every message that it has it
            for _ in range(round(seconds * 30)):
                g.play(seconds=1 / 30)
                world.producer.arrived(world.producer.sent)
        for on, many, first in (("0", 150, 10_000), ("1", 1, 11_000)):       # ALTA_OWN_STILL: who stands still is not told again
            os.environ["ALTA_OWN_STILL"] = on
            dates = moved_dates(e, first, 300)
            assert len(set(dates[150:])) == many, dates[-3:]
        del os.environ["ALTA_OWN_STILL"]
        world.player.position = (x + 60_000.0, y, world.player.position[2])
        assert not part.inside(*world.player.position[:2])
        heard(1.0)
        assert lamp(g) is None and world.room_bits == room, "outside it is out"
        assert L.ENTITY not in world.producer.entities
        world.player.position = (x, y, world.player.position[2])
        heard(1.5)
        assert lamp(g) is not None
        wear(None)
        g.play(seconds=1.0)
        assert lamp(g) is None and world.room_bits == room and not g.server.world_errors, g.server.world_errors
    print("hat on in the mine: the light goes with the head; hat off or outside: out: OK")


def test_the_form_is_the_recorded_one():
    root, source, one = L.scripts()
    assert [r[:2] for r in (root, source, one)] == [(1, 2530), (2, 132), (3, 113)] and one[2]["parent"] == 2
    assert root[2]["branch_value"] == 0 and source[2]["branch_value"] == fires.LIGHT_ON and one[2]["branch_value"] == 1
    for (_, script, state), bits, members in ((root, 5, 5), (source, 19, 4), (one, 2, 1)):
        shape = still_piece.shape(script, bits, members)
        assert {k: v for k, v in state.items() if k not in ("parent", "branch_value", "var_values")} == \
            {k: v for k, v in shape.items() if k not in ("branch_value", "var_values")}, script
    # the same bytes as a lamp of fires.py but for the numbers of the light itself
    lantern = fires.scripts("lamp", 1.0, True, frozenset(("light",)), frozenset())
    assert [(r[0], r[1], r[2]["branch_value"], r[2].get("parent")) for r in lantern] == \
        [(r[0], r[1], r[2]["branch_value"], r[2].get("parent")) for r in L.scripts()]
    mine_light, its = L.light(), lantern[2][2]["var_values"][0]
    lantern[2][2]["var_values"][0] = mine_light
    assert P.encode_ds_data(lantern, P.DS_SYNC_REMOTE).to_bytes() == P.encode_ds_data(L.scripts(), P.DS_SYNC_REMOTE).to_bytes()
    assert (mine_light.values[3], mine_light.values[5], mine_light.values[11]) == (65.0, 2250.0, 8500.0) and type(mine_light) is type(its)


def test_off_nothing_is_there():
    for more in ({}, {"ALTA_MINER_LIGHT": "0"}):
        with started(**more) as g:
            assert L._now is None
            number = build(g)
            (x, y, _), _ = g.server.trade.mine.origin(number)
            g.server.world.player.position = (x, y, g.server.world.player.position[2])
            wear()
            g.play(seconds=1.5)
            assert L.ENTITY not in g.server.world.producer.entities


if __name__ == "__main__":
    run(globals())
