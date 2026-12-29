"""The player piano (ds/world/piano.py). Run: PYTHONPATH=. python tests/test_piano.py [part of a name]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader, BitWriter  # noqa: E402
from ds.world import piano as P, producer, prompts, script_state, sim, sound  # noqa: E402
from ds.world.input_decode import _Q  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_build_menu import F  # noqa: E402
from tests.test_build_tools import Yard  # noqa: E402


class Saloon(Yard):
    def stand(self):
        n = self.at(P.KEY, 1000, 0)
        self.go(850, 0)
        self.server.trade.yaw = self.server.commands.yaw = 0.0
        self.play(seconds=1.5)
        self.go(850, 0)
        return n


def singers(g):
    return [n for n, t in g.w.things.items() if any(i["script"] == P.SCRIPT for i in ((t.spawn.ds or {}).get("instances") or ()))]


def test_the_bytes_follow_the_layout():
    assert P.fits() == ""
    shape = script_state.state_for(sim.ADIC_RECORDS[P.SCRIPT], 0)
    script, bits, values = P.component()
    assert (script, bits) == (4528, 0) and script_state.fitting_values(dict(shape, var_values=values)) == values
    w = BitWriter()
    producer.write_variable_scope(w, shape["var_type"], shape["var_members"], 0, values)
    r = BitReader(w.to_bytes(), w.num_bits)
    q = _Q(r)
    assert r.read_bit() and q() and q() and q() and q() and r.read_bits(32) == producer.TAG_DSTC
    assert [r.read_bit() for _ in range(5)] == [1, 1, 1, 0, 0] and r.read_bits(8) == 6
    assert q() and q() and r.read_bits(32) == producer.TAG_DSAS and [r.read_bit(), r.read_bit()] == [1, 0] and r.read_bits(16) == P.NUMBER
    assert q() and r._pos == w.num_bits


def test_off():
    with Saloon() as g:
        n = g.stand()
        g.tap(F)
        g.play(seconds=1.0)
        assert P.now() is None and not singers(g) and P.NUMBER not in producer.ANNOUNCED and prompts.shown(g.w, n) is None


def test_f_plays_and_stops():
    with Saloon(ALTA_PIANO="1", ALTA_PROMPTS="1") as g:
        n = g.stand()
        assert prompts.shown(g.w, n).kind == "piano"
        g.tap(F)
        one, = singers(g)
        x, y, z = g.w.things[n].place
        assert g.w.things[one].place == (x, y, z + 100) and producer.ANNOUNCED[P.NUMBER] == producer.ds_asset_id(sound.table()["names"][P.SONG] + "." + P.SONG)
        assert prompts.shown(g.w, n).kind == "piano_stop"
        g.play(seconds=1.5)
        g.tap(F)
        assert not singers(g) and prompts.shown(g.w, n).kind == "piano"
        g.play(seconds=5.0)
        assert P.NUMBER not in producer.ANNOUNCED
        g.tap(F)
        assert singers(g)
        g.play(seconds=163.0)
        assert not singers(g), "the song is over"
        g.tap(F)
        assert singers(g)
        g.placing.take(n)
        g.play(seconds=1.0)
        assert not singers(g) and not g.faults.lines, g.faults.lines


def test_once_is_the_known_form():
    with Saloon(ALTA_PIANO="once", ALTA_SOUNDS="1") as g:
        n = g.stand()
        told, play = [], sound.play
        sound.play = lambda world, name, place=None, after=0.0: told.append((name, place)) or True
        try:
            g.tap(F)
            g.play(seconds=1.5)
            g.tap(F)
        finally:
            sound.play = play
        x, y, z = g.w.things[n].place
        assert [t for t in told if t[0] == P.SONG] == [(P.SONG, (x, y, z + 100))] and not singers(g) and n in P.now().playing
        assert sound.number_of(P.SONG) is not None


if __name__ == "__main__":
    run(globals())
