"""The explosion of dynamite as the game is told of it (ds/world/dynamite.py, ALTA_DYNAMITE), in the whole server with a
stand-in for the game. No port is opened, no game is started. Note 37, 26 December 2026: it went off, and nothing was seen.
Run: PYTHONPATH=. PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe tests/test_dynamite.py [part of a name]"""
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import dynamite as D, own_shot, producer as P, spawns, throwing as T  # noqa: E402
from ds.world.inventory import AssetRef, EntityRef  # noqa: E402
from tests.test_torch_more import game_file  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

E = 15
ON = dict(ALTA_COMBAT="1", ALTA_GIVE_COMMANDS="1", ALTA_THROW="mesh,fx,arm", ALTA_SOUNDS="1")       # the owner's words
HELPER = own_shot.PARTS["flash"]                         # recipe, script, members, the effect's variable, ...


class Told:
    """The script data of things that went to the game: [(script, state, what happened)]."""

    def __enter__(self):
        self.rows, self.real = [], spawns.encode_ds_data
        self.named = []                                  # (a number of throwing.py that the data named, was it announced then)

        def spy(instances, *a, **k):
            out = self.real(instances, *a, **k)
            for i in instances:
                state = i["state"]
                self.rows.append((i["script"], dict(state, var_values=dict(state.get("var_values") or {})), i.get("actions"), out.num_bits))
                self.named += [(v.netid, v.netid in P.ANNOUNCED) for v in (state.get("var_values") or {}).values()
                               if isinstance(v, AssetRef) and v.netid in T.NUMBERS.values()]
            return out
        spawns.encode_ds_data = spy
        return self

    def __exit__(self, *_):
        spawns.encode_ds_data = self.real

    def of(self, script):
        return [row for row in self.rows if row[0] == script]


def shown(told):
    """Every time the helper was told to play the dynamite's effect."""
    return [1 for _s, st, actions, _b in told.of(HELPER[1]) if actions and st["var_values"].get(HELPER[3]) == AssetRef(12919)]


def thrown(g):
    """The player throws one stick. -> the way it takes (it leaves the hand 0.13 s after the key, where he looks then)."""
    t, ways = g.server.throwing, []
    real, t.bounces = t.bounces, lambda *a: ways.append(real(*a)) or ways[-1]
    t.feed_input(()), t.feed_input((E,))
    g.play(seconds=0.4)
    t.bounces = real
    return ways[0]


def test_the_form_is_the_scripts():
    """Its variables, states and actions as the game's own script has them, written out here as plain numbers on purpose."""
    assert (D.LAYOUT["branch_bits"], D.LAYOUT["var_type"], D.LAYOUT["var_members"]) == (12, 47, 4)
    assert [size for size, _kind in D.LAYOUT["var_kinds"]] == [112, 12, 12, 4]
    assert f"{P.ds_asset_id(D.SCRIPT):016x}" == "66ee6ea2c8a7b471" and T.SCRIPTS == {D.SCRIPT: 12918}
    assert D.BURNS == 1 and D.OVER == 17 and (D.EXPLODES_AT, D.SCENE, D.SHOOTER) == (1, 2, 3)
    assert D.rests_after([(0,), (1,), (2,), (2,), (2,)], 0.1) == 0.2 and D.rests_after([(0,), (1,)], 0.1) == 0.1
    path = game_file("swarm4", "game-side", "reader", "out", "DR_DynamiteProjectile.txt")
    if path:
        text = open(path, encoding="utf-8", errors="replace").read().split("RootScript_Proxy0   NetId")[0]
        assert "18 states, 13 actions, 12 branch bits" in text
        members = {int(n): name for n, name in re.findall(r"^  v\d+ +rem +(\d+) .*?  (\w+):", text, re.M)}
        assert members == {0: "ExplosiveData", 1: "ExplodeLoc", 2: "SceneHandle", 3: "Shooter"}, members
        assert re.search(r"\[7\] Wait State  FuseDuration  \{bit 4\}", text) and re.search(r"\[0\] Implement in State  \{bit 0\}", text)
        assert re.search(r"\[%d\] Static Mesh Scene State" % D.MESH_STATE, text) and "[11] Wait State  3  {bit 5}" in text
        actions = re.findall(r"action (Cascade Effect|Sound|Debris Explosion)[ \w]*\{remote action (\d)\}", text)
        assert actions == [("Cascade Effect", "0"), ("Sound", "1"), ("Debris Explosion", "2")], actions
        print("the form is that of DR_DynamiteProjectile: OK")
    else:
        print("SKIPPED: the form against the game's file (DR_DynamiteProjectile.txt is not beside this copy); only the numbers: OK")


def test_the_sticks_own_script():
    """ALTA_DYNAMITE=real: sparks while it burns, then the explosion at the place, then it is gone and has given all back."""
    with Told() as told, Started(**ON, ALTA_DYNAMITE="real") as g:
        s = g.server
        g.play(seconds=1.0)
        assert g.say("/give dynamite 3", 1.0).startswith("Given") and "dynamite" in g.say("/throw use dynamite").lower()
        g.play(seconds=6.0)
        things = set(s.world.things)
        way = thrown(g)
        lies = way[-1]
        entity = D.ENTITIES[0]
        stick = s.world.producer.entities[entity]
        assert set(s.world.things) == things, "not the plain mesh as well"
        assert P.ANNOUNCED[12918] == P.ds_asset_id(D.SCRIPT) and 12904 not in P.ANNOUNCED
        first = told.of(12918)
        assert first and all(actions is None for _s, _st, actions, _b in first), first
        state = first[-1][1]
        assert (state["branch_bits"], state["branch_value"], state["var_type"], state["var_members"]) == (12, 1, 47, 4)
        handle = state["var_values"][D.SCENE]
        assert (handle.entity, handle.instance, handle.node) == (entity, 1, 8) and set(state["var_values"]) == {D.SCENE, D.SHOOTER}
        assert state["var_values"][D.SHOOTER] == EntityRef(s.world.player.entity_id)
        assert math.dist(stick.position, lies) > 100 and stick.rotation[0] != 0.0, "it flies, and turns"
        g.play(seconds=2.0)
        lay, turned = stick.position, stick.rotation
        g.play(seconds=0.2)
        assert stick.rotation == turned and lay == stick.position == lies, "it lies still, and turns no more"
        assert not [row for row in told.of(12918) if row[2]]
        g.play(seconds=0.8)                              # the fuse is over
        after = [row for row in told.of(12918) if row[2]]
        assert len(after) == 1, "told once: " + str([row[2] for row in told.of(12918)])
        _script, state, actions, bits = after[0]
        assert actions == (3, (0,)) and state["branch_value"] == 17, "the effect; the bang is sound.py's"
        assert math.dist(state["var_values"][D.EXPLODES_AT].xyz, lies) < 1.0 and math.dist(stick.position, lies) < 1.0
        assert bits + s.world.producer.RECORD_BITS_MOST[0] < 2 * s.world.THING_BITS
        assert s.world._speaker.told >= 1 and "Dynamite goes off" in " ".join(s.panels.chat.lines)
        assert entity in s.world.producer.entities and not stick.leaving, "the thing itself stays 3 s more"
        g.play(seconds=3.0)
        assert stick.leaving or entity not in s.world.producer.entities
        g.play(seconds=6.0)
        assert 12918 not in P.ANNOUNCED
        room = s.world.room_bits                         # now with the helpers of sound.py, which the first bang brought
        assert not [x for x in g.faults.lines if "[THROW]" in x], g.faults.lines
        thrown(g)
        g.play(seconds=1.0)
        assert D.ENTITIES[1] in s.world.producer.entities, "the next stick has the next number"
        assert s.world.room_bits < room
        g.play(seconds=12.0)
        assert s.world.room_bits == room, (room, s.world.room_bits)
        assert all(e.leaving for n, e in s.world.producer.entities.items() if n in D.ENTITIES)
    print("ALTA_DYNAMITE=real: sparks, the explosion where it lies, then nothing is left of it: OK")


def test_the_other_words():
    """burst: the known helper plays an effect. Off: not a word of either, as before."""
    for word in ("burst", ""):
        with Told() as told, Started(**ON, ALTA_DYNAMITE=word) as g:
            s = g.server
            g.play(seconds=1.0)
            assert g.say("/give dynamite 1", 1.0).startswith("Given") and "dynamite" in g.say("/throw use dynamite").lower()
            thrown(g)
            g.play(seconds=0.6)
            assert 12904 in P.ANNOUNCED and not told.of(12918) and 12918 not in P.ANNOUNCED
            assert (T.HELPERS["effect"] in s.world.producer.entities) == (word == "burst"), "it is there before the blast"
            if word:                                     # once far under the player, so that the game has the effect loaded
                helper, foot = s.world.producer.entities[T.HELPERS["effect"]], s.world.player.position
                assert len(shown(told)) == 1 and helper.position[2] < foot[2] - 2000.0, (shown(told), helper.position)
                told.rows.clear()
            g.play(seconds=1.6)
            flying, = s.throwing.flying
            stick = s.world.things[flying].entity
            lay = stick.position, stick.rotation
            g.play(seconds=0.2)
            assert lay == (stick.position, stick.rotation), "READ, states 5 and 6: it turns no more when it lies"
            if word:
                assert math.dist(helper.position, lay[0]) < 200.0 and not shown(told), "the helper waits where it lies"
            g.play(seconds=1.6)
            played = shown(told)
            if word:
                assert P.ANNOUNCED[12919] == P.ds_asset_id(D.EFFECT + ".NS_ExplodingBarrel") and len(played) == 1, played
                assert math.dist(s.world.producer.entities[T.HELPERS["effect"]].position, lay[0]) < 200.0
            else:
                assert 12919 not in P.ANNOUNCED and not played
            assert s.world._speaker.told >= 1
            g.play(seconds=6.0)
            assert not {12904, 12918, 12919} & set(P.ANNOUNCED)
    print("ALTA_DYNAMITE=burst: the helper's effect; without the switch nothing new is sent: OK")


def test_two_sticks_one_after_the_other():
    """burst, the first two sticks of a join, the second key a little after the first. MEASURED offline by the recheck, with
    a stand-in for the game and the keys 2.0 s apart: the effect is played at the first throw (it is loaded), 3 s later, and
    for the second stick. Each use had its own 5 s until the number 12919 was announced no more, so the timer of the first
    took it away while the second explosion was told. Now the 5 s count from the last use: whenever data names the number,
    it is announced. Not seen in a game."""
    for apart in (1.7, 2.0, 2.3):
        with Told() as told, Started(**ON, ALTA_DYNAMITE="burst") as g:
            s = g.server
            g.play(seconds=1.0)
            assert g.say("/give dynamite 5", 1.0).startswith("Given") and "dynamite" in g.say("/throw use dynamite").lower()
            g.play(seconds=6.0)                          # 5: one stays, an empty stack would give its own room back
            told.rows.clear(), told.named.clear()
            thrown(g)
            g.play(seconds=apart - 0.4)
            thrown(g)
            for _ in range(20):                          # in small steps: the number is looked at all the time meanwhile
                g.play(seconds=0.2)
                assert 12919 in P.ANNOUNCED, "it is announced until both have gone off"
            assert s.throwing.throws == 2 and len(shown(told)) == 3, (apart, shown(told))
            assert (12919, True) in told.named and all(there for _number, there in told.named), (apart, told.named)
            g.play(seconds=7.0)
            assert not {12904, 12918, 12919} & set(P.ANNOUNCED), "and 5 s after the last use it is not announced any more"
            room = s.world.room_bits                     # with the helpers, which stay
            thrown(g)                                    # two more, 4 s apart: mesh and effect are used again within 5 s of
            g.play(seconds=3.6)                          # their last use. FOUND by the recheck: that lost 84 bits each time
            thrown(g)
            g.play(seconds=12.0)
            assert s.throwing.throws == 4 and len(shown(told)) == 5 and all(there for _number, there in told.named), told.named
            assert not {12904, 12918, 12919} & set(P.ANNOUNCED) and s.world.room_bits == room, (apart, room, s.world.room_bits)
            assert not [x for x in g.faults.lines if "[THROW]" in x], g.faults.lines
    print("two sticks one after the other: the effect's number is announced whenever it is told, and no room is lost: OK")


def test_a_fuse_that_outlives_the_join():
    """burst: he throws, his game is gone without a goodbye, and he joins again while the fuse burns. The
    world is kept over the join (ALTA_WORLD_START, as the owner has it), so the fuse burns on. MEASURED offline by the
    review, with a stand-in for the game: the old join announced the effect in the new one, for good, and showed nothing.
    Now it says nothing, and the next stick works."""
    from tests.test_clicks import in_the_world
    for early in (0.8, 0.0):                             # 0.0: right after the stick left his hand
        with Told() as told, Started(**ON, ALTA_DYNAMITE="burst", ALTA_WORLD_START="1") as g:
            s = g.server
            g.play(seconds=1.0)
            assert g.say("/give dynamite 1", 1.0).startswith("Given") and "dynamite" in g.say("/throw use dynamite").lower()
            g.play(seconds=6.0)
            old = s.throwing
            thrown(g)
            g.play(seconds=early)
            g.game, heard = in_the_world(s, g.clock), []
            assert old.stale and s.throwing is not old, "a new join"
            told.rows.clear()
            old.say = heard.append
            g.play(seconds=9.0)
            assert "goes off" in " ".join(heard), "the old fuse did burn on"
            assert 12919 not in P.ANNOUNCED and not shown(told), "the old join's fuse announces nothing in the new one"
            assert g.say("/give dynamite 2", 1.0).startswith("Given") and "dynamite" in g.say("/throw use dynamite").lower()
            thrown(g)
            g.play(seconds=0.6)
            assert len(shown(told)) == 1, "a new game has to load the effect again"
            g.play(seconds=3.0)
            assert len(shown(told)) == 2 and not s.throwing._helpers_dead, shown(told)
            thrown(g)
            g.play(seconds=3.6)
            assert len(shown(told)) == 3, "loaded once is enough"
            g.play(seconds=6.0)
            assert not {12904, 12918, 12919} & set(P.ANNOUNCED)
    print("a fuse that outlives the join leaves nothing announced, and the next stick is shown: OK")


def test_no_room_for_it():
    """The messages are full at the throw: it still burns and hurts, and it goes off as with the word burst when it can."""
    with Told() as told, Started(**ON, ALTA_DYNAMITE="real") as g:
        s = g.server
        g.play(seconds=1.0)
        assert g.say("/give dynamite 1", 1.0).startswith("Given") and "dynamite" in g.say("/throw use dynamite").lower()
        g.play(seconds=6.0)
        room = s.world.room_bits
        s.world.room_bits = full = s.world.used_bits(wild=False) + 50
        thrown(g)
        g.play(seconds=1.0)
        assert D.ENTITIES[0] not in s.world.producer.entities and s.throwing.throws == 1 and not s.throwing._helpers_dead, "full now is not full for good"
        s.world.room_bits += room - full
        g.play(seconds=3.4)
        assert "Dynamite goes off" in " ".join(s.panels.chat.lines)
        assert shown(told)
    print("no room at the throw: the explosion is still shown: OK")


if __name__ == "__main__":
    want = sys.argv[1] if len(sys.argv) > 1 else ""
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and want in name:
            test()
    print("ALL OK")
