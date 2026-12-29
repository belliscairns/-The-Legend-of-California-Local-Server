"""The wedge that shows who hit you (ds/world/hurt_marks.py) and the music of new land (ds/world/music_more.py), in the whole server
with a stand-in for the game. Standalone: `python tests/test_hurt_music.py [part of a name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import body_sounds, events, hooks, hud_status, hurt_marks as H, music_more as X, producer  # noqa: E402
from tests.test_red_message import Read  # noqa: E402
from tests.test_waymarks import on  # noqa: E402


def attacker(g):
    """Somebody the game has."""
    world = g.server.world
    return next(n for n, t in world.things.items() if n in world.producer.entities and getattr(t, 'key', '') == 'bow')


def back(rows):
    """What is on the wire, read back by the server's own reader (without the variables)."""
    bare = [(i, net, dict(st, var_values={})) for i, net, st in rows]
    r = producer.BitReader(producer.encode_ds_data([(1, 279, hud_status._shape(279)), *bare], 2).to_bytes())
    r.read_bit()
    return producer.decode_ds_data(r)["instances"]


class Wedges(Read):
    def copies(self):
        out, instance = [], 0
        while self.bit():
            instance += self.small()
            assert self.bit() == 1
            self.noes = None
            assert self.ask() and self.ask() and self.ask() and self.ask() and self.ask() and self.tag() == "DStc"
            kind = [self.bit() for _ in range(3)], self.bit(), self.bit(), self.bit(), self.raw(16)
            assert not self.ask()                        # FiringEntity
            damage = self.number()
            assert not self.ask() and not self.ask() and self.ask()
            out.append((instance, kind[-1], damage))
        return out


def test_a_wedge_for_a_hit():
    with on(ALTA_HURT_MARKS="1", ALTA_SPAWNS="bandit_bow+@1700,300,0,180;barrel@300,0,0") as g:
        g.play(seconds=3.0)
        world, me = g.server.world, H._now
        assert H.fits() == "" and me.level == "all"
        plain = me.parts()
        assert [(i, net) for i, net, _ in plain] == [(20640, 26)] and plain[0][2]["branch_value"] == 0
        who = attacker(g)
        health = world.health.current
        H.by(world, who)
        left = world.hurt(20.0, "shot by a test", "bullet")
        assert left < health and [(m.dealer, m.damage) for m in me.marks] == [(who, round(health - left, 1))]
        rows = me.parts()
        assert [(i, net) for i, net, _ in rows] == [(20640, 26), (20641, 454)]
        said = back(rows)
        assert said[-1]["parent"] == 20640 and set(said[-2]["custom_data"]) == {20}
        told = Wedges(said[-2]["custom_data"][20]).copies()
        assert [(i, kind) for i, kind, _ in told] == [(20641, 273)] and abs(told[0][2] - me.marks[0].damage) < 0.01
        assert rows[1][2]["var_values"][2].entity_id == who if hasattr(rows[1][2]["var_values"][2], "entity_id") else True
        print("    a wedge:", producer.encode_ds_payload(rows, 2).num_bits - producer.encode_ds_payload(plain, 2).num_bits, "bits; at rest",
              producer.encode_ds_payload(plain, 2).num_bits)
        world.hurt(1.0, "fell", "fall")                  # nobody's hit: no second wedge
        assert len(me.marks) == 1
        g.play(seconds=1.5)
        assert not me.marks and len(me.parts()) == 1     # READ: 1 s
        H.by(world, 999_999)                             # somebody the game does not have
        world.hurt(1.0, "shot by a ghost", "bullet")
        assert not me.marks and me.by is None
        for _ in range(5):
            H.by(world, who), world.hurt(1.0, "shot by a test", "bullet")
        assert len(me.marks) == H.MOST and len({m.instance for m in me.marks}) == H.MOST
        g.play(seconds=1.0)
        assert not g.faults.lines and not g.server.world_errors, g.faults.lines


def test_root_alone_and_off():
    with on(ALTA_HURT_MARKS="root", ALTA_SPAWNS="bandit_bow+@1700,300,0,180;barrel@300,0,0") as g:
        g.play(seconds=2.0)
        who = attacker(g)
        H.by(g.server.world, who), g.server.world.hurt(5.0, "shot by a test", "bullet")
        assert not H._now.marks and [net for _, net, _ in H._now.parts()] == [26]
    with on() as g:
        g.play(seconds=2.0)
        rows = [(1, 279, {})]
        assert H._now is None and H.with_parts(rows) is rows and not isinstance(g.server.world.hurt, hooks.Hooks)


def whole(netid, state):
    """As ds/server.py makes it: body_sounds at the join, then state_now with every update."""
    return X.with_skip(netid, body_sounds.live_state(netid, state))


def test_music_of_new_land():
    state = {"var_members": 13, "var_values": {}}
    with on(ALTA_MUSIC="1", ALTA_MUSIC_MORE="zone") as g:
        world, me = g.server.world, X._now
        assert X.misfit() == "" and me is not None
        me.until, me.sent, me._next = None, False, 0.0
        assert whole(298, state)["var_values"] == {10: True}
        events.tell("discover", what="poi", name="a barn")
        assert not me.sent
        events.tell("discover", what="area", name="Stockton")
        assert whole(298, state)["var_values"] == {10: True, 8: True}
        g.play(seconds=2.5)
        assert whole(298, state)["var_values"] == {10: True, 8: False}
        events.tell("discover", what="area", name="Delano")
        assert me.until is None                          # READ: not twice in 240 s
        me._next = 0.0
        events.tell("discover", what="subzone", name="Delano")
        assert me.until is not None
        g.play(seconds=1.0)
        assert not g.faults.lines and not g.server.world_errors, g.faults.lines
    with on(ALTA_MUSIC="1") as g:
        events.tell("discover", what="area", name="Stockton")
        assert X._now is None and whole(298, state)["var_values"] == {10: True}


if __name__ == "__main__":
    from tests.support import run
    run(globals())
