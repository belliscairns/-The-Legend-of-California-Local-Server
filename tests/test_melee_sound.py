"""The sounds of swings and blows (ds/world/melee_sound.py). Run: PYTHONPATH=. <python> tests/test_melee_sound.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import combat, melee_sound, producer, spawns, weapons
from ds.world.body_anim import FIRE
from tests.test_clicks import play, prod_of
from tests.test_rejoin import Game
from tests.test_weapons import _run


def test_every_blow_has_its_sounds():
    for how in combat.BLOWS:
        swings, rush, hit = melee_sound.row_of(how)
        for path in filter(None, (*swings, rush, hit)):
            assert melee_sound.number_of(path), (how, path)
    assert melee_sound.row_of("spear_white_stag_unique")[1].endswith("Hartspear_Swing_Sprint"), "READ all_DCR.txt line 45011"
    assert melee_sound.number_of(melee_sound._SPEAR[2]) == 3269 and set(melee_sound.NEW.values()) <= set(range(13350, 13400))


def test_in_the_server():
    told, real = [], spawns.encode_ds_data

    def spy(instances, *args, **more):
        told.extend((i["state"]["var_values"], i["actions"]) for i in instances if i["script"] == 1174 and i.get("actions"))
        return real(instances, *args, **more)

    def act(expect):
        def script(server, game, clock):
            play(server, game, clock, seconds=0.5)
            play(server, game, clock, [FIRE])
            play(server, game, clock, seconds=1.0)
            there = {9200, 9201} <= set(server.world.producer.entities)
            assert there == expect and len(told) == expect, (there, told)
            if expect:
                assert told[0][0][2].netid == weapons.asset_number(melee_sound._SPEAR[0][0]) if hasattr(told[0][0][2], "netid") else told
                melee_sound.hits(server.combat, "spear")
                play(server, game, clock, seconds=0.5)
                assert len(told) == 2 and told[0][0] != told[1][0], told
        return script
    spawns.encode_ds_data = spy
    try:
        base = {"ALTA_WEAPON": "spear", "ALTA_COMBAT": "1", "ALTA_BLOWS": "1", "ALTA_WORLD_START": "1"}
        _run({**base, "ALTA_MELEE_SOUND": "0"}, act(False))
        _run({**base, "ALTA_MELEE_SOUND": "1"}, act(True))
    finally:
        spawns.encode_ds_data = real


def test_the_sounds_come_again_after_a_leave_and_a_death():
    """A kept world: the second game gets its own two helpers. And who is down makes no blow."""
    def act(server, game, clock):
        play(server, game, clock, [FIRE])
        play(server, game, clock, seconds=1.0)
        first = server.combat.melee_sound[1]
        assert first.told == 1 and not first.dead
        game.leave()
        server.send_world_heartbeats()
        game = Game(server, 50002, client_id=2).join()
        play(server, game, clock, seconds=1.0)
        assert not {9200, 9201} & set(prod_of(server, game).entities)
        play(server, game, clock, [FIRE])
        play(server, game, clock, seconds=1.0)
        second = server.combat.melee_sound[1]
        assert second is not first and not second.dead and second.told == 1, (second.dead, second.told)
        assert {9200, 9201} <= set(prod_of(server, game).entities) and server.world_errors == 0
        type(server.health).down, real = property(lambda _self: True), type(server.health).down
        try:
            play(server, game, clock, [FIRE], seconds=1.0)
        finally:
            type(server.health).down = real
        assert second.told == 1, "nothing for the hands to do while down"
    _run({"ALTA_WEAPON": "spear", "ALTA_COMBAT": "1", "ALTA_BLOWS": "1", "ALTA_WORLD_START": "1", "ALTA_SPEAR_STAB": "1",
          "ALTA_SPEAR_AIM": "1", "ALTA_GUN_ARMS": "1", "ALTA_MELEE_SOUND": "1"}, act)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
