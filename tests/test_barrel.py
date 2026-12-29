"""The flash, the bang and the streak at the barrel of the gun in the hand (ALTA_GUN_BARREL, barrel.py). Offline: the whole server
with a stand-in for the game; nothing here says that the game shows it. Standalone: `python tests/test_barrel.py`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import barrel, producer, script_state, sim, spawns, weapons  # noqa: E402
from ds.world.body_anim import FIRE  # noqa: E402
from tests.test_clicks import play  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402
from tests.test_weapons import _run  # noqa: E402

PLAYED = {"ALTA_COMBAT": "1", "ALTA_GUNFIRE_OWN": "1", "ALTA_TRACER": "beam,arrow,impact", "ALTA_GUN_BARREL": "1"}


class _Heard:
    """Every time script data of the helpers is written: (script, actions, bits, values, how many bits it took)."""

    def __enter__(self):
        self.told, self.real, self.announced = [], spawns.encode_ds_data, dict(producer.ANNOUNCED)

        def spy(instances, *args, **more):
            out = self.real(instances, *args, **more)
            self.told.extend((i["script"], i.get("actions"), i["state"]["branch_value"], dict(i["state"]["var_values"] or {}), out.num_bits)
                             for i in instances if i["script"] in (barrel.PART_NUMBER, barrel.BULLET, 1174, 2530))
            return out
        spawns.encode_ds_data = spy
        return self

    def __exit__(self, *_):
        spawns.encode_ds_data = self.real
        producer.ANNOUNCED.clear()
        producer.ANNOUNCED.update(self.announced)


def test_the_shapes_are_the_games_own():
    weapons.recorded(barrel.BULLET)
    part = script_state.state_for(producer.ds_asset_id(barrel.PART), producer.DS_SYNC_REMOTE)
    assert (part["branch_bits"], part["var_members"]) == barrel.PART_SHAPE and len(part["var_kinds"]) == 9
    assert sim.ADIC_RECORDS[73] == "barrel_end" and barrel.PART_NUMBER > len(sim.ADIC_RECORDS)
    names = script_state.variable_names(sim.ADIC_RECORDS[barrel.BULLET], producer.DS_SYNC_REMOTE)
    assert [names[n] for n in (barrel.DATA, barrel.SOCKET, barrel.FROM, barrel.HANDLE, barrel.SHOOTER, barrel.HIT)] == [
        "ProjectileData", "InitialSceneSocket", "InitialPosition", "InitialSceneHandle", "Shooter", "AnyImpact"]


def test_a_shot_hangs_on_the_mesh_in_the_hand():
    for key in ("pistol_double_action", "shotgun_double_barrel"):
        with _Heard() as heard:
            def act(server, game, clock):
                play(server, game, clock, seconds=1.0)
                here = set(server.world.producer.entities)
                assert {9160, 9161, 9162, 9163} <= here and not {47, 48, 49} & here, "ready before the first shot"
                ready = [t for t in heard.told if t[0] == barrel.PART_NUMBER]
                assert len(ready) >= 1 and ready[-1][1] is None and barrel.SOUND in ready[-1][3], "it knows the bang already"
                del heard.told[:]
                play(server, game, clock, [FIRE])
                play(server, game, clock, seconds=3.0)
                (shot,) = [t for t in heard.told if t[1] and t[0] == barrel.PART_NUMBER]
                hand = server.body_anim
                handle = shot[3][barrel.MESH]
                assert shot[1] == (6, (0, 5)) and (handle.entity, handle.instance, handle.node) == (hand.mesh_owner, hand.mesh_instance, 1)
                assert hand.mesh_owner == (server.body_entity_id or 3) and hand.mesh_instance
                assert shot[3][barrel.VFX].values[1] is (key in barrel.MANY_BARRELS)
                fly, hit, gone = [t for t in heard.told if t[0] == barrel.BULLET]
                assert (fly[2], hit[2], gone[2]) == (barrel.FLIES, barrel.LANDED, 0) and hit[3][barrel.HIT] is True and not gone[3]
                print("   ", key, "bits: shot", shot[4], "streak", fly[4], hit[4], gone[4])
                assert not {47, 48, 49} & set(server.world.producer.entities), "the old helpers are not needed"
                warmed = [t[3][barrel.WARM_EFFECT].netid for t in heard.told if t[0] == barrel.WARM_SCRIPT and t[3] and t[1]]
                assert set(server.combat.barrel.warmed) == {weapons.own_fire(key)[1], 13, 3813, 321}, warmed
            _run(dict(PLAYED, ALTA_WEAPON=key), act)


def test_a_puff_lies_on_the_ground():
    """A steep shot ends at the ground within some centimetres, not up to five metres below it."""
    from ds.world import tracer
    ahead = (0.9063, 0.0, -0.4226)                                     # 25 degrees down
    way = tracer.Flight((0, 0, 160.0), (0, 0, 160.0), ahead, 25000.0, 1.0, None)
    t = tracer.down(way, lambda x, y: 0.0, 0.0, 0.02)
    assert abs(way.at(t)[2]) < 5.0, way.at(t)


def test_the_bow_and_the_switch():
    """The bow keeps the old way; without the switch nothing of this is sent."""
    for settings in (dict(PLAYED, ALTA_WEAPON="wooden_bow"), dict(PLAYED, ALTA_WEAPON="pistol_double_action", ALTA_GUN_BARREL="0")):
        with _Heard() as heard:
            def act(server, game, clock):
                play(server, game, clock, seconds=1.0)
                server.combat.fire(settings["ALTA_WEAPON"])
                play(server, game, clock, seconds=1.0)
                assert {47, 48} <= set(server.world.producer.entities)
                assert not [t for t in heard.told if t[0] in (barrel.PART_NUMBER, barrel.BULLET)]
                assert barrel.PART_NUMBER not in producer.ANNOUNCED
            _run(settings, act)


def test_fast_shots_share_three_streaks():
    with _Heard() as heard:
        def act(server, game, clock):
            play(server, game, clock, seconds=1.0)
            del heard.told[:]
            for _ in range(5):
                server.combat.fire("pistol_double_action")
                play(server, game, clock, seconds=0.2)
            assert sum(t[2] == barrel.FLIES for t in heard.told if t[0] == barrel.BULLET) == 5
            assert sum(bool(t[1]) for t in heard.told if t[0] == barrel.PART_NUMBER) == 5
            assert sum(t[2] == 0 for t in heard.told if t[0] == barrel.BULLET) >= 2, "a busy one is off before it flies again"
            play(server, game, clock, seconds=3.0)
            assert all(s.way is None and not s.bits for s in server.combat.barrel.streaks), "all are over"
        _run(dict(PLAYED, ALTA_WEAPON="pistol_double_action"), act)


def test_a_second_game_in_a_kept_world_has_its_own():
    """ALTA_WORLD_START: the helpers belong to a join. The next game gets new ones, and its shot is told at the barrel."""
    from tests.test_world_start import KEPT, WORLD, Clock, One
    with _Heard() as heard, Clock() as clock:
        v = One("barrel", clock, ALTA_SPAWNS=WORLD, **{**KEPT, **PLAYED, "ALTA_WEAPON": "pistol_double_action"})
        before = None
        for goodbye in (True, False, True):
            v.join(seconds=3.0)
            s = v.s
            one = s.combat.barrel
            assert one is not None and one is not before and not one.dead, (one and one.dead)
            assert {9160, 9161, 9162, 9163, 9164} <= set(s.world.producer.entities)
            assert one.ready and one.ready[0] == "pistol_double_action", "nothing more to look up at every input"
            del heard.told[:]
            s.combat.fire("pistol_double_action")
            v.play(seconds=0.05 if not goodbye else 2.0)     # once the game goes while the bullet flies
            assert [t for t in heard.told if t[0] == barrel.PART_NUMBER and t[1]], "the flash is told"
            assert s.world_errors == 0 and not s.errors, (s.world_errors, s.errors)
            before = one
            if goodbye:
                v.leave()


def test_everything_at_once():
    """All of run_everything.bat, two guns after each other, and bandits who shoot: no fault in any message."""
    from tests.test_everything import switches
    with _Heard() as heard, Started(**{**switches(), "ALTA_GUN_BARREL": "1"}) as g:
        g.play(seconds=3.0)
        g.play(FIRE)
        assert g.say("/fire 2", 2.0).startswith("Pulled the trigger"), g.faults.lines
        g.say("/spawn bandit_revolver" if "bandit_revolver" in spawns.RECIPES else "/spawn bandit", 1.0)
        them = g.server.combat.bandits
        g.play(seconds=2.0)
        for mind in list(them.minds.values()):       # he is peaceful until he is shot at: here he just fires
            them.fire(mind, g.server.combat.feet(), g.server.world.clock)
        g.play(seconds=3.0)
        shots = them.shots
        by_others = [t for t in heard.told if t[0] == barrel.BULLET and t[2] == barrel.FLIES
                     and t[3][barrel.SHOOTER].entity_id != (g.server.body_entity_id or 3)]
        print("    bandits shot", shots, "times, streaks", len(by_others), "room left", g.server.world.room_bits)
        assert shots and len(by_others) >= min(3, shots), "bandits who fire at once share the three streaks"
        assert not g.faults.lines, g.faults.lines


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
