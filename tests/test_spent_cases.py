"""Spent cases (ds/world/spent_cases.py), the whole server with a stand-in for the game. Run: python tests/test_spent_cases.py [names]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitWriter  # noqa: E402
from ds.world import own_shot, producer, spent_cases as S, still_piece, weapons  # noqa: E402
from ds.world.body_anim import FIRE  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_clicks import play  # noqa: E402
from tests.test_own_shot import _Heard, _read_back  # noqa: E402
from tests.test_weapons import _run  # noqa: E402

RELOAD_KEY = weapons.RELOAD


def visit(weapon, words, act):
    with _Heard() as heard:
        out = []
        _run({"ALTA_WEAPON": weapon, "ALTA_COMBAT": "1", **({S.SWITCH: words} if words is not None else {})},
             lambda server, game, clock: out.append(act(server, game, clock, heard)))
        return out[0]


def shoot_and_reload(shots, wait=0.0):
    def act(server, game, clock, heard):
        play(server, game, clock, seconds=0.5)
        for _ in range(shots):
            play(server, game, clock, [FIRE])
            play(server, game, clock, seconds=0.45)
        play(server, game, clock, seconds=wait + 0.3)
        play(server, game, clock, [RELOAD_KEY])
        play(server, game, clock, seconds=1.0)
        assert server.body_anim.reload or server.body_anim.rounds[server.body_anim.slot] > 0
        assert not server.world_errors, server.world_errors
        return heard.shots(), S.ENTITY in server.world.producer.entities, dict(producer.ANNOUNCED)
    return act


def test_the_reload_drops_the_cases_of_the_last_shots():
    assert [weapons.asset_number(p) for p in (S.RELOAD["pistol_single_action"], S.RELOAD["shotgun_double_barrel"], S.PUMP["shotgun_pump"])] \
        == [3424, 7889, None]
    told, there, _ = visit("pistol_single_action", "reload", shoot_and_reload(2))
    assert there and len(told) == 2, told
    for script, action, values in told:
        assert script == 2530 and action == (2, (1,)) and list(values) == [4] and values[4].netid == 3424
        assert _read_back(values) == [[], None, None, None, 3424], "the five variables in the recorded order, read as the game reads them"
    late, there, _ = visit("pistol_single_action", "1", shoot_and_reload(1, wait=2.5))
    assert there and not late, "READ: after 2 s there is nothing to see any more"
    told, *_ = visit("shotgun_double_barrel", "reload", shoot_and_reload(1))
    assert [v[4].netid for _, _, v in told] == [7889]
    told, there, _ = visit("rifle_lever_action", "reload,pump", shoot_and_reload(1))
    assert not told and not there, "its recipe has no such effect"
    print("two shots and R: two cases in the recorded form; after 2 s none: OK")


def test_the_pump_and_its_number():
    def act(server, game, clock, heard):
        play(server, game, clock, seconds=0.5)
        play(server, game, clock, [FIRE], seconds=0.1)
        play(server, game, clock, seconds=0.1)
        early = list(heard.shots())
        play(server, game, clock, seconds=1.2)
        during, number = list(heard.shots()), producer.ANNOUNCED.get(S.NUMBER)
        play(server, game, clock, seconds=6.0)
        return early, during, number, producer.ANNOUNCED.get(S.NUMBER)
    early, during, number, after = visit("shotgun_pump", "pump", act)
    assert not early and [v[4].netid for _, _, v in during] == [S.NUMBER]
    assert number == producer.ds_asset_id(weapons._full(S.PUMP["shotgun_pump"])) and after is None, "announced only while it is used"
    print("the pump shotgun: a moment after the shot, with a number of ours: OK")


def test_the_scripts_form_is_the_recorded_one():
    shape = still_piece.shape(2530, 5, 5)
    assert shape["var_type"] == 19 and own_shot.HERE == own_shot.gunfire.Actions(2, (1,))
    w = BitWriter()
    producer.write_announced(w, {S.NUMBER: producer.ds_asset_id(weapons._full(S.PUMP["shotgun_pump"]))})
    print(f"  the announced number takes {w.num_bits} bits of every message for {S.KEEPS:g} s after a shot")


def test_off_nothing_is_there():
    def act(server, game, clock, heard):
        shoot_and_reload(2)(server, game, clock, heard)
        c = server.combat
        assert not hasattr(c, "spent_cases") and "spent cases" not in getattr(c.fire, "names", list)()
        assert "spent cases" not in getattr(server.body_anim._start_reload, "names", list)()
        return heard.told, sorted(server.world.producer.entities)
    assert visit("pistol_single_action", None, act) == visit("pistol_single_action", "0", act)


if __name__ == "__main__":
    run(globals())
