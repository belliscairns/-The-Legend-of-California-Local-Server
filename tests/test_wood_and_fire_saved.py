"""What swarm 13's worker 13 keeps: a lamp that was put out, the stored warmth of a fire, the logs in a holder and their kind, over a
leave and a rejoin and over a restart of the server, with a save of the test's own. `python tests/test_wood_and_fire_saved.py`"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import fires as F, named_wood as N, timber as T  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_persistence import One  # noqa: E402
from tests.test_rejoin import Clock  # noqa: E402

LAMP, HOLDER, WOOD = "decoration_lighting_lantern_a", "log_holder", "LootTable_ResourceNode_Wood_LogChunk"
OAK = {"CraftingOutput_Log_IsOak": 1.0, N.NAMED: 1.0}


def put(v, key, dy):
    placing = v.s.trade.placing
    x, y, z = v.world.player.position
    placing.land, placing.spot = None, lambda *a, **k: (round(x + 400.0, 1), round(y + dy, 1), round(z, 1))
    placing.put_up(key)
    del placing.spot


def up(v, key):
    return [n for n, k in v.s.trade.placing.up.items() if k == key and n in v.world.things]


def same(v):
    (lamp,), (holder,) = up(v, LAMP), up(v, HOLDER)
    v.play(seconds=1.5)
    assert F._now.out == {F._now.spot(lamp)}, (F._now.out, F._now.spot(lamp))
    assert not F._now.pieces.up, "it stays dark"
    keys = [N.key_of(p.step) for p in v.s.timber.load_of(holder)]
    assert keys == ["log_named_oak", "log"], keys
    assert len(v.s.timber.logs) == 2, "none is lost and none doubled"
    return lamp, holder


def visit(kept):
    on = {**switches(), "ALTA_TRADE": "1", "ALTA_ZONES": "0", "ALTA_WILDLIFE": "0", "ALTA_BANDITS": "0", "ALTA_OUTPOST_DEFENCE": "0", "ALTA_TIMBER": "1", "ALTA_BUFFS": "1", "ALTA_SPAWNS": "", "ALTA_LOOT": "", "ALTA_SAVE_WORLD": "1",
          "ALTA_FIRES": "1",
          "ALTA_FIRE_LIGHT": "light", "ALTA_LOG_CARRY": "1", "ALTA_NAMED_WOOD": "1", "ALTA_WORLD_START": kept}
    with Clock() as clock:
        on.pop("ALTA_SAVE", None)
        v = One(f"wood{kept}", clock, **on).join()
        put(v, LAMP, 0.0), put(v, HOLDER, 400.0)
        (lamp,), (holder,) = up(v, LAMP), up(v, HOLDER)
        v.s.trade.placing.use(lamp)
        for stats in (OAK, {}):
            piece = T.Piece(tuple(v.world.player.position), 0.0, ["log", 60.0, [[WOOD, 1, dict(stats)]]])
            v.s.timber.logs.append(piece)
            v.s.timber.carry(piece)
            v.s.timber.put(holder)
        F._now.until = v.world.clock + 500.0             # Cozy Fire that he took along
        same(v)
        v.leave()
        v.join()
        same(v)
        assert 400.0 < F._now.dump_warm() < 500.0, F._now.dump_warm()
        v.leave()
        w = One(f"wood{kept}", clock, **on).join()       # the server was started again
        lamp, _holder = same(w)
        w.s.trade.placing.use(lamp)
        w.play(seconds=1.5)
        assert F._now.pieces.up and not F._now.out
        w.leave()


def test_over_a_rejoin_and_a_restart():
    visit("0")


def test_the_same_in_a_kept_world():
    visit("1")


if __name__ == "__main__":
    run(globals())
