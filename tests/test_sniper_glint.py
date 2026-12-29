"""The glint at a sniper's scope (ds/world/sniper_glint.py). Run: python tests/test_sniper_glint.py [names]"""
import math
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import producer as P, sniper_glint as S, still_piece, weapons  # noqa: E402
from ds.world.fires import FLAME_ON  # noqa: E402
from support import run  # noqa: E402
from test_bandit_fight import FRAME, OPEN, Fight  # noqa: E402
from test_combat import at_ease  # noqa: E402
from test_own_shot import _read_back  # noqa: E402

FULL = P.ds_asset_id(weapons._full(S.EFFECT))


def fight(*men, on="1"):
    os.environ[S.SWITCH] = on
    f = Fight(OPEN, *(men or (("bandit_sniper_t4", 3000, 0, 180),)))
    f.world.health.current = f.world.health.maximum = 1e6
    S.join(f.combat)
    return f


def up(f) -> list:
    return [n for n in S.ENTITIES if n in f.world.producer.entities and not f.world.producer.entities[n].leaving]


def test_it_comes_as_he_aims_and_goes_with_him():
    with at_ease():
        f = fight()
        f.go(0.1)
        f.them.rouse(f.mind(), "is hit")
        seen, told, shots, worst = [], [], 0, 0.0
        for _ in range(round(14 / FRAME)):
            f.go(FRAME)
            seen.append(len(up(f)))
            told.append(P.ANNOUNCED.get(S.NUMBER) == FULL)
            if f.them.shots > shots:
                shots = f.them.shots
                recent = seen[-round(1.0 / FRAME):-1]
                assert sum(recent) > 0.8 * len(recent), "it was there before the shot"
            if seen[-1]:
                assert told[-1], "its number is told as long as it stands"
                e = f.world.producer.entities[up(f)[0]]
                eye = f.men[0].place[2] + 160.0
                worst = max(worst, abs(math.dist(e.position[:2], f.men[0].place[:2]) - S.AHEAD), abs(e.position[2] - eye) - 60.0)
        came = sum(b > a for a, b in zip(seen, seen[1:]))
        print(f"  {shots} shots, {came} glints, {sum(seen) * FRAME:.1f} s of 14")
        assert shots >= 2 and came >= 1 and max(seen) == 1 and worst < 5.0, (shots, came, worst)
        assert not f.them.glints.dead
        f.combat.strike(f.men[0].number, 1e6)
        f.go(0.3)
        assert not up(f), "with him it goes"
        f.go(S.KEEPS + 1.0)
        assert S.NUMBER not in P.ANNOUNCED, "and its number is not told any more"


def test_the_form_is_the_recorded_one():
    (one,) = S.scripts(S.NUMBER)
    number, script, state = one
    shape = still_piece.shape(2530, 5, 5)
    assert (number, script) == (1, 2530) and state["branch_bits"] == 5 and state["branch_value"] == FLAME_ON == 3
    assert {k: v for k, v in state.items() if k not in ("branch_value", "var_values")} == \
        {k: v for k, v in shape.items() if k not in ("branch_value", "var_values")}
    assert _read_back(state["var_values"]) == [[], None, None, None, S.NUMBER]
    assert P.encode_ds_data([one], P.DS_SYNC_REMOTE).num_bits > 0


def test_who_has_none():
    with at_ease():
        f = fight(("bandit_carbine_t2", 1500, 0, 180))
        f.go(8)
        assert f.them.shots and not up(f)
        f = fight(on="0")
        f.go(8)
        assert not hasattr(f.them, "glints") and not up(f) and S.NUMBER not in P.ANNOUNCED
        assert "sniper's glint" not in getattr(f.them.step, "names", list)()
        S.join(SimpleNamespace(bandits=None))


if __name__ == "__main__":
    try:
        run(globals())
    finally:
        os.environ.pop(S.SWITCH, None)
