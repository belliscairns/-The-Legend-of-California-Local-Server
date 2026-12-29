"""The character's look in the body's variables: the bytes, read back the way the client's reader asks for them."""
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ds.unreal.bitio import BitReader, BitWriter
from ds.world import looks, producer as P


class Asker:
    """149e91dd0: one yes/no per question, from run codes. `ask` counts like the client does."""
    def __init__(self, r): self.r, self.left = r, None
    def ask(self):
        if self.left is None: self.left = P._read_run(self.r)
        if self.left: self.left -= 1; return False
        self.left = None; return True


def read_scope(w, members):
    """The client's walk (149e939e0 and 149e94cc0) over a VariableScope whose struct variables hold assets only."""
    r = BitReader(w.to_bytes(), w.num_bits); q = Asker(r); out = {}
    def type_ref():
        assert r.read_bits(32) == P.TAG_DSTC
        if r.read_bit():                          # 149e8ec10: `111` = 0; `0`, sign, one bit
            assert r.read_bit() and r.read_bit(); store = 0
        else:
            assert not r.read_bit(); store = r.read_bit()
        wide = r.read_bit()
        if wide: assert not r.read_bit()
        assert not r.read_bit()
        return store, r.read_bits(16 if wide else 8)
    assert r.read_bit() and q.ask() and q.ask() and q.ask() and q.ask()
    tid = type_ref()
    for i in range(members):
        if not q.ask(): continue
        if i != looks.LOOK_VARIABLE:
            assert r.read_bits(32) == P.TAG_PRIM; out[i] = r.read_bit(); continue
        assert q.ask() and q.ask()
        inner, assets = type_ref(), {}
        for k in range(8):
            if q.ask():
                assert q.ask() and r.read_bits(32) == P.TAG_DSAS
                assets[k] = P.read_netid(r)
        out[i] = (inner, assets)
    assert q.ask(), "the list must end on a pending yes"
    assert r._pos == w.num_bits, (r._pos, w.num_bits)
    return tid, out


def test_scope_round_trip():
    for assets in ({0: 976}, {0: 70000, 1: 12, 5: 300}, {7: 5}, {}, dict.fromkeys(range(8), 4000)):
        for extra in ({}, {0: True}, {2: True, 21: False}):
            w = BitWriter()
            P.write_variable_scope(w, 260, 22, values={1: P.StructValue(601, 8, assets, store=1), **extra})
            tid, out = read_scope(w, 22)
            assert tid == (0, 260) and out.pop(1) == ((1, 601), assets) and out == extra


def read_handle(r, q):
    """The client's walk over one Alta::FDSNodeHandle variable: NodeId, Data, then entity, instance, node."""
    def number(widths):
        if not r.read_bit(): width = widths[0]
        elif not r.read_bit(): width = widths[1]
        elif r.read_bit(): return 0
        else: width = widths[2]
        sign = -1 if r.read_bit() else 1
        return sign * r.read_bits(width)
    out = [0, 0, 0]
    if q.ask() and q.ask():
        for k in range(3):
            if q.ask():
                assert r.read_bits(32) == P.TAG_PRIM
                out[k] = number((4, 8, 16) if k == 2 else (8, 16, 32))
    return tuple(out)


def test_node_handle():
    for want in ((3, 1, 99), (3, 3, 47), (70000, 300, 5000), (3, 1, 7), (3, 0, 0), (1, 2, 255), (1, 2, 256)):
        for before, after in (({}, {}), ({2: True}, {8: False, 21: True})):
            w = BitWriter()
            P.write_variable_scope(w, 260, 22, values={**before, 7: P.NodeHandle(*want), **after})
            r = BitReader(w.to_bytes(), w.num_bits); q = Asker(r); got = {}
            assert r.read_bit() and q.ask() and q.ask() and q.ask() and q.ask()
            assert r.read_bits(32) == P.TAG_DSTC and r.read_bits(3) == 7 and r.read_bits(3) == 1
            assert r.read_bits(16) == 260
            for i in range(22):
                if q.ask():
                    if i == 7:
                        got[i] = read_handle(r, q)
                    else:
                        assert r.read_bits(32) == P.TAG_PRIM; got[i] = bool(r.read_bit())
            assert q.ask() and r._pos == w.num_bits
            assert got == {**before, 7: want, **after}, got


def session(**look):
    return json.dumps({"Data": {"LookSettings": {"Value": {"Data": {"$type": "x", **look}}}}})


def test_looks():
    names = ["Head", "SkinTone", "Hair", "Gender", "HairColor", "FacialHair", "FacialHair_Beard", "FacialHair_Mustache"]
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "t.json"; ids = {"/Game/H": 10, "/Game/S": 11, looks.DEFAULT_LOOK["Head"]: 99}
        look = looks.look_from_session(session(Head="/Game/H", SkinTone="/Game/S", Hair="", Gender="/Game/G_Female"))
        assert set(look) == {"Head", "SkinTone", "Gender"} and looks.is_female(look)
        body = {"branch_value": 1 << 148 | 1, "var_values": {15: True}}
        assert looks.adjust(976, body, look, ids.get, f) is body                 # no recorded type: nothing
        f.write_text(json.dumps({"type_id": 601, "store": 1, "members": names}))
        got = looks.adjust(976, body, look, ids.get, f)
        assert got["branch_value"] == 1 << 148 | 1 and got["var_values"][15] is True     # a woman: male hit boxes
        assert got["var_values"][1].assets == {0: 10, 1: 11} and got["var_values"][18] is False
        assert 18 not in looks.adjust(976, body, look, ids.get, f, mode=0)["var_values"]
        assert looks.adjust(225, {"branch_value": 1 << 59}, look, ids.get, f)["branch_value"] == 1 << 59 | 1 << 61
        assert looks.adjust(12, body, look, ids.get, f) is body
        assert looks.look_value({}, ids.get, f).assets == {0: 99}                # direct join: the default head
        assert looks.adjust(976, body, {}, ids.get, f)["branch_value"] == 1              # a man: female hit boxes
        assert looks.adjust(976, body, {}, ids.get, f, mode=0)["branch_value"] == 1 << 148 | 1
        ids.update({v: 100 + i for i, v in enumerate(looks.DEFAULT_LOOK.values())})
        whole = looks.adjust(976, body, {}, ids.get, f)                          # the complete default: hair, no beard
        assert whole["var_values"][18] is True and len(whole["var_values"][1].assets) == 7 and whole["branch_value"] == 1 << 159 | 1
    for bad in (None, "", "{}", "[]", session()):
        assert looks.look_from_session(bad) == {}


if __name__ == "__main__":
    test_scope_round_trip(); test_node_handle(); test_looks(); print("looks: ok")
