"""Three scripts of the body that were never sent (ds/world/body_forms.py) and the two music skips (music_more.py), in the whole server with a
stand-in for the game; the bytes are read back by a reader written down here a second time. `python tests/test_body_forms.py [part of a name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitWriter  # noqa: E402
from ds.world import body_forms as F, emotes, music_more as X, producer  # noqa: E402
from tests.test_red_message import Read  # noqa: E402
from tests.test_waymarks import on  # noqa: E402

BODY = 3


class Scope(Read):
    """Summary.VariableScope of one of the scripts, by the recorded kinds of its members."""

    def __init__(self, state):
        w = BitWriter()
        producer.write_variable_scope(w, state["var_type"], state["var_members"], 0, state["var_values"])
        super().__init__([(w.to_bytes()[i >> 3] >> (i & 7)) & 1 for i in range(w.num_bits)])
        self.size = w.num_bits

    def whole(self, small):                              # 146f1e1b0, and 148c96b10 for 16 bits
        if not self.bit():
            sign, n = self.bit(), small
        elif not self.bit():
            sign, n = self.bit(), 2 * small
        elif self.bit():
            return 0
        else:
            sign, n = self.bit(), 4 * small
        return -self.raw(n) if sign else self.raw(n)

    def netid(self):                                     # 148360970
        return self.raw(8) if not self.bit() else self.raw(16) if not self.bit() else self.raw(32) if not self.bit() else 0

    def handle(self):
        assert self.ask() and self.ask()                 # NodeId, and its Data
        out = []
        for k in range(3):
            if not self.ask():
                out.append(0)
                continue
            assert self.tag() == "Prim"
            out.append(self.whole(4 if k == 2 else 8))
        return tuple(out)

    def assets(self):
        assert self.ask() and self.tag() == "Arr "
        count = self.small()
        assert not self.ask()                            # nothing was compared from the far end
        out = []
        for _ in range(count):
            assert self.ask() and self.ask() and self.tag() == "DSAs"
            out.append(self.netid())
        return out

    def members(self, kinds):
        assert self.bit() == 1
        assert self.ask() and self.ask() and self.ask() and self.ask() and self.tag() == "DStc"
        self.type = [self.bit() for _ in range(3)], self.bit(), self.bit(), self.raw(8)
        out = {}
        for k, kind in enumerate(kinds):
            if self.ask():
                out[k] = {"14d394fa0": self.handle, "14d3e92e0": self.assets, "14d447728": lambda: self.tag() == "Prim" and bool(self.bit())}[kind[1]]()
        assert self.ask(), "a member too many"           # the run that ends the list
        assert self.at == self.size, (self.at, self.size, "bits are left over")
        return out


def on_the_body(g):
    """{script: (its number on the body, its state)} as the next message has them: what goes through the last of the body's hooks."""
    seen, real = [], emotes.with_parts
    emotes.with_parts = lambda rows, entity: seen.append(list(rows)) or real(rows, entity)
    try:
        g.server.panels._changed()
        g.play(seconds=0.4)
    finally:
        emotes.with_parts = real
    assert seen, "nothing of the body was sent"
    return {net: (n, st) for n, net, st in seen[-1]}


def read(state, netid):
    return Scope(state).members(F.SHAPES[netid][1])


def good(g):
    assert not [x for x in g.faults.lines if "BODY" in x or "left out" in x or "MUSIC" in x or "failed" in x], g.faults.lines
    assert not g.server.world_errors and not g.server.world.producer.failures


def test_the_recorded_shapes():
    for netid in F.SHAPES:
        assert F.misfit(netid) == "", netid
    assert X.misfit() == ""


def test_the_ranch_tip():
    with on(ALTA_RANCH_TIP="1") as g:
        s, me = g.server, F._now
        g.play(seconds=3.5)                              # nobody looks at the world in the first three seconds of a join
        hud, (own, state) = on_the_body(g)[F.HUD][0], on_the_body(g)[F.TIP]
        assert me.tier() == 1 and state["branch_value"] == F.POWER | F.COMES_IN
        assert read(state, F.TIP) == {0: (BODY, hud, 25)}
        s.tiers.tier = 2
        before = s.panels.version
        g.play(seconds=0.6)
        assert s.panels.version > before, "the body's scripts go out again"
        state = on_the_body(g)[F.TIP][1]
        assert state["branch_value"] == F.POWER | F.TIER | F.COMES_IN
        assert read(state, F.TIP) == {0: (BODY, hud, 25), 1: (BODY, own, 5)}
        s.panels.shown = ["inventory"]
        state = on_the_body(g)[F.TIP][1]
        assert state["branch_value"] == F.POWER | F.TIER | F.WINDOW | F.COMES_IN and read(state, F.TIP) == {0: (BODY, hud, 25)}
        s.panels.shown = ["ranch"]
        g.play(seconds=0.6)
        state = on_the_body(g)[F.TIP][1]
        assert me.opened and state["branch_value"] == F.COMES_IN and read(state, F.TIP) == {2: True}
        s.panels.shown = []
        saved = me.dump()
        me.load(None), me.load({})
        assert not me.opened
        me.load(saved)
        assert me.opened
        good(g)
    with on(ALTA_RANCH_TIP="bits") as g:
        g.server.tiers.tier = 2
        assert on_the_body(g)[F.TIP][1]["branch_value"] == 0b1101011
        good(g)


def test_the_unlock_list():
    with on(ALTA_UNLOCK_LIST="1", ALTA_PERSONAL_REWARDS="1") as g:
        s = g.server
        g.play(seconds=3.5)
        state = on_the_body(g)[F.UNLOCKS][1]
        song = F.number_of("MusicPiece_PianoRoll_Song1")
        assert song == 1678 and state["branch_value"] == 7 and read(state, F.UNLOCKS) == {1: [song]}
        s.personal.unlocked += ["Emote_Sorry", "No_Such_Thing", "Emote_Taunt01", "Emote_Sorry"]
        before = s.panels.version
        g.play(seconds=0.6)
        assert s.panels.version > before
        assert read(on_the_body(g)[F.UNLOCKS][1], F.UNLOCKS) == {1: [song, 1945, 1590]}
        every = [n for n in F._numbers if n != "MusicPiece_PianoRoll_Song1"]
        s.personal.unlocked[:] = every
        state = on_the_body(g)[F.UNLOCKS][1]
        assert len(every) + 1 == 121
        told = read(state, F.UNLOCKS)[1]
        first = [F.number_of(n) for n in every if n.startswith(("Emote_", "MusicPiece_"))]
        assert len(told) == F.MOST and told[1:len(first) + 1] == first[:F.MOST - 1]
        print("    a full list:", Scope(state).size, "bits")
        g.play(seconds=1.0)
        good(g)


def test_own_land_and_the_music_of_coming_home():
    from ds.world import stagecoach
    with on(ALTA_OWN_LAND="1", ALTA_MUSIC="1", ALTA_MUSIC_MORE="ranch,coach") as g:
        s, there = g.server, [False]
        g.play(seconds=3.5)
        state = on_the_body(g)[F.LAND][1]
        assert state["branch_value"] == 0b101 and read(state, F.LAND) == {}
        real, F.at_own_ranch = F.at_own_ranch, lambda server: there[0]
        plain = {"var_members": 13, "var_values": {}}

        def music():
            return X.with_skip(298, plain)["var_values"]
        try:
            assert X.with_skip(298, plain) is plain
            there[0] = True
            g.play(seconds=0.6)
            state = on_the_body(g)[F.LAND][1]
            assert state["branch_value"] == 0b111111 and read(state, F.LAND) == {5: True}
            assert music() == {11: True}
            g.play(seconds=2.0)
            assert music() == {11: False}
            there[0] = False
            g.play(seconds=0.6)
            assert music() == {11: False, 9: True} and X._now.dump() == {"visited_ranch": True}
            there[0] = True
            g.play(seconds=0.6)
            assert music()[11] is False, "not twice in 240 s"
            coaches = stagecoach.of(s.world)
            if coaches is not None:
                coaches.ride, was = {"fare": 0.0, "at": [0.0, 0.0, 0.0], "name": "a test", "seconds": 1.0}, coaches.ride
                X._now.step(s.world.clock, 0.0, 0.0)
                assert music()[12] is True
                coaches.ride = was
                g.play(seconds=2.0)
                assert music()[12] is False
            from ds.world import events
            events.tell("discover", what="area", name="Stockton")
            assert 8 not in music(), "zone was not asked for"
        finally:
            F.at_own_ranch = real
        good(g)


def test_off_there_is_none():
    with on() as g:
        assert F._now is None and not {F.TIP, F.UNLOCKS, F.LAND} & set(on_the_body(g))
    assert F.with_forms("279,12") == "279,12"
    state = {"var_members": 3}
    assert F.state_of(F.TIP, state, 3, {}) is state


if __name__ == "__main__":
    from tests.support import run
    run(globals())
