"""The sounds the server starts (ALTA_SOUNDS, sound.py) and the body's own sound scripts (ALTA_FOOTSTEPS and its two, body_sounds.py).
Offline: the whole server with a stand-in for the game. Nothing here says that anybody hears it.
Standalone: `python tests/test_sound.py`."""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import body_sounds, producer, sound, spawns, weapons  # noqa: E402
from tests.test_clicks import play  # noqa: E402
from tests.test_weapons import _run  # noqa: E402

PISTOL = {"ALTA_WEAPON": "pistol_single_action", "ALTA_COMBAT": "1"}
OURS = set(range(sound.FIRST_ENTITY, sound.FIRST_ENTITY + sound.OF_WORLD + sound.OF_PLAYER))


class _Heard:
    def __enter__(self):
        self.told, self.real = [], spawns.encode_ds_data

        def spy(instances, *args, **more):
            self.told.extend((i.get("actions"), dict(i["state"]["var_values"]), dict(producer.ANNOUNCED))
                             for i in instances if i["script"] == 1174 and i.get("actions"))
            return self.real(instances, *args, **more)
        spawns.encode_ds_data = spy
        return self

    def __exit__(self, *_):
        spawns.encode_ds_data = self.real
        for n in range(sound.FIRST_NUMBER, sound.FIRST_NUMBER + sound.NUMBERS):
            producer.ANNOUNCED.pop(n, None)


def test_the_names():
    weapons.recorded(12)
    names = sound.table()["names"]
    used = ["AAE_Wpn_Axe_WindUp", "AAE_Wpn_Pickaxe_WindUp", "AAE_Wpn_Axe_Swing_R2L", "AAE_Imp_Fist_Unit", "AAE_Imp_Axe_Unit",
            "AAE_Imp_Spear_Unit", "AAE_Imp_Bow_Arrow_Unit", "AAE_Imp_Bullet_Medium_Unit", "AAE_Npc_Animal_BodyFall_Small",
            "AAE_Npc_Animal_BodyFall_Medium", "Play_VO_NPC_Death_Short", "Play_VO_Enemy_PainHeavy", "Play_VO_Enemy_PainMedium",
            "Play_VO_Enemy_PainLight", "Play_Foley_Player_BodyFall_3P", "AAE_Imp_GetHit_Bullet_Medium", "AAE_Imp_GetHit_Bow_Arrow",
            "AAE_Imp_GetHit_Animal_Bite", "AAE_VO_Player_PainMedium", "AAE_Imp_Axe_Tree_Chop", "AAE_Imp_Axe_Tree_Destroy",
            "Play_Imp_Log_Destroy", "AAE_Imp_Axe_Tree_Destroy_Small", "AAE_Imp_Pickaxe_Stone_Destroy_Mine",
            "AAE_Consumable_Food_Eat_Start", "AAE_Consumable_Food_Eat_End", "AAE_Consumable_Bandage_Use", "Play_VO_NPC_Alert_Short"]
    used += ["AAE_Imp_Pickaxe_" + o.capitalize() for o in sound.STONE + ("stone",)]
    for name in used:
        assert name in names, name
        number, thing = sound.number_of(name)
        assert (number < 12281) == (thing is None) and (thing is None or 13250 <= number < 13300), name
    assert sound.number_of("AAE_Consumable_Food_Eat") is None and sound.number_of("AAE_Obj_Fire_Burning_Lp") is None
    assert sound.number_of("no such thing") is None
    assert sound.of_weapon("axe", "Equip") == "AAE_Wpn_Axe_Equip" and sound.of_weapon("spear", "FiringWeapon") == "AAE_Wpn_Spear_Swing"
    assert all(sound.of_weapon(k, "Equip") for k in weapons.WEAPONS), [k for k in weapons.WEAPONS if not sound.of_weapon(k, "Equip")]


def test_nothing_without_the_switch():
    with _Heard() as heard:
        def act(server, game, clock):
            play(server, game, clock, seconds=0.5)
            assert not sound.play(server.world, "AAE_Wpn_Axe_Equip")
            server.body_anim.select(0)
            play(server, game, clock, seconds=1.0)
            assert not OURS & set(server.world.producer.entities) and not heard.told
        _run(PISTOL, act)


def test_on_the_player_and_in_the_world():
    with _Heard() as heard:
        def act(server, game, clock):
            world = server.world
            world._numbers.update(range(9000, 9500))             # as a kept world does
            play(server, game, clock, seconds=0.5)
            x, y, z = world.player.position
            assert sound.play(world, "AAE_Consumable_Bandage_Use")
            play(server, game, clock, seconds=1.5)
            assert OURS <= set(world.producer.entities)
            (own,) = heard.told
            assert own[0] == (2, (0,)) and isinstance(own[1][sound.ATTACH], producer.NodeHandle)
            number = own[1][sound.SOUND].netid
            assert 13250 <= number < 13300 and own[2][number] == producer.ds_asset_id(
                "/Game/Alta/Audio/Consumable/AAE_Consumable_Bandage_Use.AAE_Consumable_Bandage_Use")
            del heard.told[:]
            place = (x + 2000.0, y, z)
            assert sound.play(world, "Play_Npc_Animal_Doe_Vox_Death", place)
            assert not sound.play(world, "Play_Npc_Animal_Doe_Vox_Death", place), "the same twice at once is one"
            assert not sound.play(world, "Play_Npc_Animal_Doe_Vox_Death", (x + 50000.0, y, z)), "too far"
            play(server, game, clock, seconds=0.1)
            assert not heard.told and any(world.producer.entities[n].position == place for n in OURS), "moved first"
            play(server, game, clock, seconds=0.5)
            (far,) = heard.told
            assert far[0] == (2, (1,)) and far[1][sound.SOUND].netid == 1930 and sound.ATTACH not in far[1]
            for name in ("AAE_VO_Player_PainMedium", "AAE_VO_Player_PainLight", "AAE_VO_Player_SighRelief"):
                sound.play(world, name)
                play(server, game, clock, seconds=0.5)
            assert len([n for n in producer.ANNOUNCED if 13250 <= n < 13300]) == 3, "only what a helper's data names"
        _run(dict(PISTOL, ALTA_SOUNDS="1"), act)


def test_the_next_join():
    """The same sound right after a second join, whose clock begins again at 0; nothing of the first stays announced."""
    with _Heard() as heard:
        def act(server, game, clock):
            world, name = server.world, "AAE_Consumable_Bandage_Use"
            play(server, game, clock, seconds=5.0)
            assert sound.play(world, name)
            play(server, game, clock, seconds=1.5)
            first, (number,) = world._speaker, [n for n in producer.ANNOUNCED if 13250 <= n < 13300]
            assert len(heard.told) == 1
            old, world.producer = world.producer, producer.WorldStateProducer()
            world.clock = 0.5
            assert sound.play(world, "AAE_Wpn_Axe_Equip") and sound.play(world, name)
            assert world._speaker is not first and not first.helpers and number not in producer.ANNOUNCED
            assert OURS <= set(world.producer.entities)
            world.producer = old
        _run(dict(PISTOL, ALTA_SOUNDS="1"), act)


def test_a_change_of_weapon_and_an_empty_gun():
    with _Heard() as heard:
        def act(server, game, clock):
            play(server, game, clock, seconds=0.5)
            anim = server.body_anim
            anim.on_noise("Equip", "pistol_single_action")
            play(server, game, clock, seconds=1.0)
            anim.on_noise("DryFire", "pistol_single_action")
            play(server, game, clock, seconds=0.5)
            assert [t[1][sound.SOUND].netid for t in heard.told] == [3422, 3228]
        _run(dict(PISTOL, ALTA_SOUNDS="1"), act)


def test_hits_and_voices():
    said = []
    real, sound.play = sound.play, lambda world, name, place=None, after=0.0: said.append(name) or True
    os.environ["ALTA_SOUNDS"], os.environ["ALTA_ANIMALS"] = "1", os.environ.get("ALTA_ANIMALS", "wander")
    try:
        wolf = next(k for k in spawns.RECIPES if k == "wolf_tier1")
        bandit = "bandit"
        sound.struck(None, SimpleNamespace(key=wolf, place=(0, 0, 0)), "axe_t2", 0.2, False)
        assert said == ["AAE_Imp_Axe_Unit", "Play_Npc_Animal_Wolf_Vox_Pain"], said
        del said[:]
        sound.struck(None, SimpleNamespace(key=bandit, place=(0, 0, 0)), "pistol_single_action", 0.6, True)
        assert said == ["AAE_Imp_Bullet_Medium_Unit", "Play_VO_NPC_Death_Short", "Play_Foley_Player_BodyFall_3P"], said
        del said[:]
        sound.cry(None, SimpleNamespace(key=wolf, place=(0, 0, 0)), "AggroStart")
        sound.worked(None, "rock", "Iron Node", "rock", True)
        assert said == ["Play_Npc_Animal_Vox_Wolf_Aggro_Bark", "AAE_Imp_Pickaxe_Iron", "AAE_Imp_Pickaxe_Stone_Destroy_Mine"], said
    finally:
        sound.play = real
        del os.environ["ALTA_SOUNDS"]


def test_the_bodys_own():
    weapons.recorded(12)
    try:
        assert body_sounds.body_scripts("12:c,45:f0") == "12:c,45:f0"
        os.environ.update(ALTA_FOOTSTEPS="1")
        assert body_sounds.body_scripts("12:c") == "12:c", "without 45 no steps"
        assert body_sounds.body_scripts("12:c,45:f0") == "12:c,45:f0,35:40000000"
        assert body_sounds.body_scripts("35:1,45:f0") == "35:1,45:f0", "never twice"
        os.environ.update(ALTA_PLAYER_AUDIO="1", ALTA_MUSIC="1")
        assert body_sounds.body_scripts("45:f0", True) == "45:f0,35:40000000,1410:4,142:0,298:1"
        assert body_sounds.live_state(298, {"var_members": 13})["var_values"] == {10: True}
        assert body_sounds.live_state(12, {"a": 1}) == {"a": 1}
    finally:
        for k in ("ALTA_FOOTSTEPS", "ALTA_PLAYER_AUDIO", "ALTA_MUSIC"):
            os.environ.pop(k, None)


def test_the_whole_server_sends_them():
    sent, bits = [], []
    real = producer.encode_ds_data

    def spy(instances, *args, **more):
        got = real(instances, *args, **more)
        if any(net == 976 for _n, net, _s in instances):
            bits.append(got.num_bits)
            sent.append({net: (n, st.get("branch_value"), st.get("var_values")) for n, net, st in instances})
        return got

    def act(server, game, clock):
        play(server, game, clock, seconds=1.0)
    producer.encode_ds_data = spy
    try:
        _run(dict(PISTOL, ALTA_DOWNED="1", ALTA_LIFE_SCRIPT="1", ALTA_FOOTSTEPS="1", ALTA_PLAYER_AUDIO="1", ALTA_MUSIC="1"), act)
    finally:
        producer.encode_ds_data = real
    assert sent and {35, 45, 142, 298, 1410} <= set(sent[-1])
    assert sent[-1][35][1] == 1 << 30 and sent[-1][298][2] == {10: True}
    assert len({n for n, *_ in sent[-1].values()}) == len(sent[-1])
    print('   the body is', bits[-1], 'bits (or bytes) with them')


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
