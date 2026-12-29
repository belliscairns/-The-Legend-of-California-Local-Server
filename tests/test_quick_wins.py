"""Swarm 13, worker 1: four small rows, each behind its own switch, through the whole server with a stand-in game.
client_settings.py, third_person.py, dropped.py, two switches of horses.py.
Offline, no port. Run: python tests/test_quick_wins.py [part of a name]
`--visit` is no test: the scripted visit that test_off_sends_the_same_bytes runs in processes of its own (this tree and base)."""
import hashlib
import json
import math
import os
import random
import subprocess
import sys
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VISIT = "--visit" in sys.argv
sys.path.insert(0, os.getcwd() if VISIT else ROOT)

from tests.test_persistence import EYE, START, Clock, One, P  # noqa: E402
from tests.test_rejoin import view_call  # noqa: E402
from tests.test_logout import SETTINGS, menu_command  # noqa: E402
from tests.test_gameplay import fresh  # noqa: E402
from ds.unreal import actor, rpc_table  # noqa: E402
from ds.world import downed as D  # noqa: E402

HOME, SHIFT, Z = 23, 18, 26


def begin(name, clock, place=START, **more):
    fresh()
    return One(name + "/player", clock, **{**SETTINGS, **more}).join(place, 0.6)


def visit() -> None:
    """What the new parts hang on, with none of their switches set: the settings call, the menu's Unstuck, two drops beside
    each other, a fall and waking up, the horse keys, a leave, a second join."""
    random.seed(5)
    said = []
    with Clock() as clock:
        v = begin(f"visit{os.getpid()}", clock, ALTA_WEATHER_SEED="3", ALTA_LOOT_SEED="4", ALTA_ITEM_DROP="1", ALTA_RESPAWN="near")
        s = v.s
        menu_command(v, "Support.Unstuck")
        v.game.call(*settings_call(142, SHOW, False))
        v.play(seconds=1.0)
        bag = s.world.bag
        for _ in range(2):
            slot = next(n for n, row in sorted(bag.slots.items()))
            said.append(s.item_moves.drop(bag, slot))
            v.play(seconds=0.5)
        v.play(None, 0.3, HOME), v.play(None, 0.3, Z), v.play(seconds=16.0)
        v.world.apply_damage(200.0)
        v.play(seconds=75.0)
        said += [s.health.down, [round(c) for c in v.world.player.position], len(v.world.things)]
        v.leave()
        v.join(None, 2.0)
        said.append([round(c) for c in v.world.player.position])
        total = hashlib.sha256()
        for sent in s.transport.sent:
            total.update(sent[0] if isinstance(sent, tuple) else sent)
        print("SAID", said, s.errors)
        print("SHA", len(s.transport.sent), total.hexdigest())


SHOW = 0x0000F418E6B7AA45                                # DSS_ShowTutorial


def settings_call(index, asset, yes, more=()):
    params, bits = rpc_table.build_player_world_ready([(asset, 1, 0.0, yes, 0), *more])
    return actor.build_server_call(index, bits, params, index_bits=8)


if VISIT:
    visit()
    sys.exit(0)

from ds.world import client_settings as C, dropped, horses  # noqa: E402
from ds.world import red_message, third_person as V  # noqa: E402
from tests.support import run, with_env  # noqa: E402


# --- 1. a new player's start ------------------------------------------------------------------------------------------------
# --- 2. the tutorial's setting ----------------------------------------------------------------------------------------------
def test_the_games_own_setting_switches_the_tips():
    with Clock() as clock:
        v = begin("tips", clock, ALTA_TUTORIAL_SETTING="1")
        tips = v.s.tutorial
        assert tips is not None and tips.on
        v.game.call(*settings_call(142, SHOW, False))
        assert not tips.on and tips.state()["by_setting"] is True
        v.game.call(*settings_call(142, 77, True))       # another setting: nothing
        assert not tips.on
        v.leave()
        v.join(None)                                     # the stand-in's join says nothing of it: not changed, so on
        assert v.s.tutorial.on and "by_setting" not in v.s.tutorial.state()
        v.s.tutorial.command("off")                      # the player's own word stays
        v.game.call(*settings_call(142, SHOW, True))
        assert not v.s.tutorial.on
        v.s.tutorial.command("on")
        assert v.s.tutorial.on
        v.game.call(*actor.build_server_call(142, 9, b"\xff\x01", index_bits=8))
        assert v.s.tutorial.on and not v.s.errors, "a message that does not add up changes nothing"
        v.leave()


def test_reading_the_settings():
    params, bits = rpc_table.build_player_world_ready([(SHOW, 1, 0.0, False, 0), (5, 0, 2.5, False, 0)])
    assert C.show_tutorial(C.read(params, bits)) is False and C.read(params, bits)[5][:2] == (0, 2.5)
    from ds.world.producer import ds_asset_id
    assert ds_asset_id(C.SHOW_TUTORIAL) == SHOW and C.show_tutorial(C.read(b"", 0)) is None
    for wrong in ((params, bits - 3), (params + b"\0", bits + 8)):
        try:
            C.read(*wrong)
        except ValueError:
            continue
        raise AssertionError("read a message that does not add up")


# --- 3. unstuck ---------------------------------------------------------------------------------------------------------------
class Heard:
    def __enter__(self):
        self.lines, self.real = [], red_message.say
        red_message.say = lambda text, seconds=3.0: self.lines.append(text) or self.real(text, seconds)
        return self.lines

    def __exit__(self, *_):
        red_message.say = self.real


# --- 4. the view ----------------------------------------------------------------------------------------------------------------
def camera(server):
    """Script 225 as state_now makes it from what was sent last."""
    bits = getattr(server, "_t_bits", 1 << D.FIRST_PERSON_BIT | 1)
    st = dict(branch_value=bits, var_members=D.MEMBERS[D.CAMERA], var_values=getattr(server, "_t_values", {}))
    st = D.live_state(D.CAMERA, st, server.health) or st
    st = V.view_state(server, D.CAMERA, st)
    server._t_bits, server._t_values = st["branch_value"], st["var_values"]
    return bool(st["branch_value"] >> D.FIRST_PERSON_BIT & 1), st["var_values"].get(D.CAMERA_3P)


def test_view_there_and_back():
    for with_downed in (True, False):
        phase = SimpleNamespace(first_person=None, down=False, knocked=False, phase=D.UP, getting_up=False) if with_downed else None
        s = SimpleNamespace(health=SimpleNamespace(downed=phase, down=False, version=0), riding=SimpleNamespace(state="off"),
                            body_tracker=SimpleNamespace(feed_view=lambda first: seen.append(first)))
        seen = []

        def go():
            V.joined(s)
            before = camera(s)
            assert before[0] is True
            assert V.command(s, "").startswith("Third") and s.health.version == 1
            assert camera(s) == (False, True) and camera(s) == (False, True)
            V.feed_view(s)
            assert seen[-1] is False
            if with_downed:                              # a fall and back: over the shoulder still
                phase.down = s.health.down = True
                assert camera(s) == (False, True) and V.view_of(s).turn(True).startswith("Not while")
                phase.down = s.health.down = False
                assert camera(s) == (False, True)
            s.riding.state = "Ride"                      # first person on the horse, and again third after it
            V.feed(s, (), False)
            assert s.health.version == 2 and camera(s) == (True, False)
            V.feed_view(s)
            assert seen[-1] is True
            s.riding.state = "off"
            V.feed(s, (), False)
            assert camera(s) == (False, True)
            V.feed(s, (HOME,), False)
            assert V.view_of(s).wanted, "the key has its own word"
            assert V.command(s, "first") == "First person." and camera(s) == (True, False)
        with_env(go, ALTA_VIEW="1")

        def key():
            V.joined(s)
            camera(s)
            V.feed(s, (HOME,), False), V.feed(s, (HOME,), False)
            assert V.view_of(s).wanted
            V.feed(s, (), False), V.feed(s, (HOME,), False)
            assert not V.view_of(s).wanted
        with_env(key, ALTA_VIEW="key")
        st = {"branch_value": 5, "var_members": 45, "var_values": {}}
        assert with_env(lambda: V.view_state(s, D.CAMERA, st), ALTA_VIEW="0") is st


def test_view_through_the_server():
    """/view in the real server: the body goes out again, and script 225 in it has the bit off and member 36 on."""
    with Clock() as clock:
        v = begin("view", clock, ALTA_VIEW="1")
        v.play(seconds=1.0)
        seen, real = [], V.view_state

        def look(server, netid, state):
            out = real(server, netid, state)
            if netid == D.CAMERA:
                seen.append((bool(out["branch_value"] >> D.FIRST_PERSON_BIT & 1), (out.get("var_values") or {}).get(D.CAMERA_3P)))
            return out
        V.view_state = look
        try:
            assert v.s._command("/view").startswith("Third person")
            v.play(seconds=1.0)
            assert seen and seen[-1] == (False, True), seen
            assert v.s._command("/view") == "First person."
            v.play(seconds=1.0)
            assert seen[-1] == (True, False), seen
        finally:
            V.view_state = real
        v.s._command("/view")
        v.leave()
        v.join(None)
        assert not v.s.third_person.wanted and not v.s.errors, "each join begins with their own eyes"
        v.leave()


# --- 5. graveyards --------------------------------------------------------------------------------------------------------------
# --- 6. what is dropped -----------------------------------------------------------------------------------------------------------
def test_a_drop_joins_the_sack_that_lies_there():
    for on in ("1", "0"):
        with Clock() as clock:
            v = begin("drop" + on, clock, ALTA_DROP_JOIN=on, ALTA_ITEM_DROP="1")
            v.play(seconds=0.5)
            bag, loot, boxes = v.world.bag, v.s.loot, set(v.s.loot.boxes)
            slots = [n for n, row in sorted(bag.slots.items())][:3]
            rows = [bag.slots[n] for n in slots]
            v.s.item_moves.drop(bag, slots[0]), v.s.item_moves.drop(bag, slots[1])
            new = [n for n in loot.boxes if n not in boxes]
            assert len(new) == (1 if on == "1" else 2)
            lies = {}
            for n in new:
                for key, count in loot.boxes[n].holds.items():
                    lies[key] = lies.get(key, 0) + count
            want = {}
            for _, key, count in rows[:2]:
                want[key] = want.get(key, 0) + count
            assert lies == want, "nothing lost, nothing double"
            if on == "1":
                loot.boxes[new[0]].busy = True           # its things are on their way: a sack of its own
                v.s.item_moves.drop(bag, slots[2])
                assert len([n for n in loot.boxes if n not in boxes]) == 2
            v.leave()


# --- 7. starting over ---------------------------------------------------------------------------------------------------------------
BODY = {"world": {"version": 1, "parts": {"time": {"age": 9}, "stations": [1]}}, "local_world": {"a": 1}, "clock": 0.0, "loads": 0, "placed": [],
        "players": {"1": {"place": [1, 2, 3], "trail": [[1, 2, 3]], "money": {"cash": 5}, "bag": [[0, "stone", 3, False, None]]}},
        "progression": {"version": 1, "parts": {"tiers": {"tier": 2}, "stations": [2], "harvest": {}}}}


# --- 8. horses --------------------------------------------------------------------------------------------------------------------
def test_horse_switches():
    from ds.world import horse_window
    real = horse_window.on
    try:
        for window, wanted in ((True, False), (False, True)):
            horse_window.on = lambda: window
            assert horses.quick_buy() is wanted, "with the game's own window a horse is bought there alone"
    finally:
        horse_window.on = real


# --- the switches off -----------------------------------------------------------------------------------------------------------
def test_off_sends_the_same_bytes():
    base = os.path.normpath(os.path.join(ROOT, "..", "..", "base"))
    trees = [ROOT] + ([base] if os.path.isdir(os.path.join(base, "ds")) else [])
    out = []
    for tree in trees:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}
        env.update(PYTHONPATH=tree, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", PYTHONHASHSEED="0", ALTA_WORLD_PACKETS="24")
        p = subprocess.run([sys.executable, os.path.abspath(__file__), "--visit"], cwd=tree, env=env, capture_output=True, timeout=150)
        lines = p.stdout.decode("utf-8", "replace").splitlines()
        assert p.returncode == 0, (tree, p.stderr.decode()[-1500:])
        out.append([x for x in lines if x.startswith(("SHA ", "SAID "))])
    print("    ", *out[0], "" if len(out) == 2 else "(no base tree here: not compared)")
    assert all(x == out[0] for x in out), out


if __name__ == "__main__":
    run(globals())
