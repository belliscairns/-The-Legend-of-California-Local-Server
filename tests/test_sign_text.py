"""The words on a sign's board (ds/world/sign_text.py). Run: PYTHONPATH=. python tests/test_sign_text.py [part of a name]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader, BitWriter  # noqa: E402
from ds.world import build_far as F, building as B, home_more as H, producer, script_state, sign_text as S, sim  # noqa: E402
from ds.world.input_decode import _Q, _read_delta, _read_float  # noqa: E402
from tests.support import run, with_env  # noqa: E402
from tests.test_build_tools import Yard  # noqa: E402

ON = {"ALTA_HOME": "signs", "ALTA_REST": "1", "ALTA_PROMPTS": "1"}


class Signs(Yard):
    def __init__(self, **more):
        B._data = None
        S._numbers.clear()
        super().__init__(**{**ON, **more})

    def __exit__(self, *a):
        super().__exit__(*a)
        B._data = None

    def sign(self, dx=300, dy=0, yaw=30.0):
        self.b.menu.can_show(H.BLANK)
        return self.at(H.BLANK, dx, dy, yaw)

    def the(self):
        n, = [n for n, k in self.up.items() if k == H.BLANK]
        return n, self.w.things[n]


def scripts(thing):
    return [(i["script"], i["state"]["branch_value"]) for i in thing.spawn.ds["instances"]]


def shape():
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return script_state.state_for(sim.ADIC_RECORDS[S.SCRIPT], 0)


def read(bits, members):
    """What the variables' part says, read by the rules of the game's reader (input_decode.py) and the recorded kinds."""
    r = BitReader(bits.to_bytes(), bits.num_bits)
    q, out = _Q(r), {}
    netid = lambda: r.read_bits(8) if not r.read_bit() else r.read_bits(16) if not r.read_bit() else r.read_bits(32)  # noqa: E731
    assert r.read_bit() and q() and q() and q() and q()
    assert r.read_bits(32) == producer.TAG_DSTC and [r.read_bit() for _ in range(3)] == [1, 1, 1] and [r.read_bit() for _ in range(2)] == [0, 0]
    out["type"] = r.read_bits(8)
    for m, (size, kind) in enumerate(members):
        if not q():
            continue
        if kind == "14d447aa8":
            assert r.read_bits(32) == producer.TAG_STR and r.read_bit() == 1
            out[m] = netid()
        elif kind == "14d434b78":                            # an optional handle
            assert r.read_bits(32) == producer.TAG_OPTN and q() and q()
            handle = []
            for code in (7, 3, 6):
                handle.append(_read_delta(r, code) if q() and r.read_bits(32) == producer.TAG_PRIM else 0)
            out[m] = tuple(handle)
        elif size == 8:
            assert q() and r.read_bits(32) == producer.TAG_DSAS
            out[m] = netid()
        elif kind == "14d447968":
            assert r.read_bits(32) == producer.TAG_PRIM
            out[m] = _read_float(r)
        elif size == 4:                                      # a colour: four bytes, each asked
            out[m] = tuple(_read_delta(r, 5) & 0xFF if (first if k == 0 else q()) and r.read_bits(32) == producer.TAG_PRIM else 0
                           for k, first in ((0, q()), (1, None), (2, None), (3, None)))
        elif kind == "14d447728":
            assert r.read_bits(32) == producer.TAG_PRIM
            out[m] = bool(r.read_bit())
        else:
            raise AssertionError((m, size, kind))
    assert q() and r._pos == bits.num_bits, "the pending yes ends the list, and that is the last bit"
    return out


def test_the_bytes_follow_the_layout():
    s = shape()
    assert (s["branch_bits"], s["var_type"], s["var_members"]) == (24, 32, 11) and S.fits() == ""

    def go():
        from ds.world import spawns
        script, bits, values = S.component(32320)
        assert (script, bits) == (2869, 8)
        inst, = spawns.with_links([{"id": 3, "state": {"var_values": values}}], 777)
        values = inst["state"]["var_values"]
        assert script_state.fitting_values(dict(s, var_values=values)) == values, "each value fits the kind that was recorded"
        w = BitWriter()
        producer.write_variable_scope(w, 32, 11, 0, values)
        assert read(w, s["var_kinds"]) == {"type": 32, 2: (777, 2, 52), 3: 32301, 4: 32320, 5: 32302, 6: 30.0, 7: 84.0, 8: 26.0,
                                           9: (191, 191, 191, 255), 10: True}
        print(f"{w.num_bits} bits of variables")
    with_env(go, ALTA_SIGN_TEXT="1")
    with_env(lambda: (S.component(32320)[1] == 0xB and S.SCENE not in S.component(32320)[2]) or (_ for _ in ()).throw(AssertionError()),
             ALTA_SIGN_TEXT="root", ALTA_SIGN_TEXT_BITS="b")


def test_off_the_same():
    with Signs() as g:
        n = g.sign()
        H.now().write(n, "Keep out")
        g.play(seconds=2.0)
        assert g.the()[0] == n and [s for s, _ in scripts(g.the()[1])][1:] == [36] and not [k for k in producer.ANNOUNCED if 32300 <= k < 32400]


def test_words_on_the_board():
    with Signs(ALTA_SIGN_TEXT="1", ALTA_STORAGE="1") as g:
        n = g.sign()
        g.play(seconds=1.0)
        n, thing = g.the()
        was = tuple(thing.place), tuple(thing.entity.rotation)
        assert scripts(thing)[1:] == [(36, 1 << 34)] and set(producer.ANNOUNCED) >= {S.BOARD} and S.SOCKET_WORD not in producer.ANNOUNCED
        H.now().write(n, "Beware of the dog and of the cat")
        g.play(seconds=1.0)
        n2, thing = g.the()
        assert n2 != n and n not in g.w.things and (tuple(thing.place), tuple(thing.entity.rotation)) == was
        assert scripts(thing)[1:] == [(36, 1 << 34), (2869, 8)] and H.now().words(n2) == "Beware of the dog and of the cat"
        text = S.number_of("Beware of the dog and of t")
        assert producer.ANNOUNCED[text] == "Beware of the dog and of t" and producer.ANNOUNCED[S.SOCKET_WORD] == "Sign"
        from ds.world import prompts
        assert prompts.shown(g.w, n2).kind == "sign"
        g.play(seconds=1.0)
        assert g.the()[0] == n2, "nothing changes, nothing is sent again"
        H.now().write(n2, "Welcome")
        g.play(seconds=12.0)
        assert text not in producer.ANNOUNCED and S._numbers["Beware of the dog and of t"] == text, "not in every message, but its number is kept"
        n3, _ = g.the()
        assert g.w.used_bits() > 0 and g.placing.take(n3) and not H.now().signs
        g.play(seconds=12.0)
        assert not [k for k in producer.ANNOUNCED if 32300 <= k < 32400]
        assert not g.faults.lines, g.faults.lines


def test_no_room_leaves_the_old_one():
    with Signs(ALTA_SIGN_TEXT="1") as g:
        g.sign()
        g.play(seconds=1.0)
        n, thing = g.the()
        H.now().write(n, "Home")
        add = g.w.add_thing

        def full(*a, **k):
            raise ValueError("no room")
        g.w.add_thing = full
        try:
            mine = lambda: {k: v for k, v in producer.ANNOUNCED.items() if 32300 <= k < 32400}  # noqa: E731
            before = mine()
            g.play(seconds=1.0)
            assert g.the() == (n, thing) and mine() == before, (n, g.the()[0], before, mine())
        finally:
            g.w.add_thing = add
        g.play(seconds=1.0)
        assert scripts(g.the()[1])[-1][0] == 2869
        for k in range(S.TEXTS + 5):
            S.number_of(f"text {k}")
        assert S.number_of("one more") is None
        H.now().write(g.the()[0], "one more")
        g.play(seconds=1.0)
        assert [s for s, _ in scripts(g.the()[1])][1:] == [36] and H.now().words(g.the()[0]) == "one more", "then it is told as before"


def test_it_sleeps_with_its_words():
    with Signs(ALTA_SIGN_TEXT="c", ALTA_BUILD_FAR="1", ALTA_FAR_THINGS="1") as g:
        n = g.sign()
        H.now().write(n, "Trade here")
        g.go(300, 0)
        g.play(seconds=1.0)
        assert producer.ANNOUNCED[S.BOARD + 3] == producer.ds_asset_id(S.OTHER_PATH.format("C"))
        g.go(40000, 0)
        F._now.step()
        assert g.the()[0] in F._now.asleep
        S._now.step()
        g.go(300, 0)
        F._now.step()
        n, thing = g.the()
        S._now.step()
        assert g.the()[0] == n and not F._now.asleep and scripts(thing)[-1][0] == 2869 and H.now().words(n) == "Trade here"


if __name__ == "__main__":
    run(globals())
