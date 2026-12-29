"""DeclareScript (DS) sync data: the codes, the instance payload and the script-state lookup.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_ds_data.py"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import producer as P, script_state  # noqa: E402
from ds.unreal.bitio import BitReader, BitWriter  # noqa: E402


def bits_of(w):
    r = BitReader(w.to_bytes(), w.num_bits)
    return "".join(str(r.read_bit()) for _ in range(w.num_bits))


def test_int_codes_round_trip():
    for v in (0, 1, 15, 16, 255, 256, 65535, 65536, 1 << 20):
        for write, read in ((P.write_netid, P.read_netid), (P.write_small, P.read_small)):
            w = BitWriter(); write(w, v)
            assert read(BitReader(w.to_bytes(), w.num_bits)) == v, (write.__name__, v)


def test_run_codes():
    # Read from 149e91dd0: `1` changed now, `01` one unchanged first, `001` three, `0001` two.
    for n, code in ((0, "1"), (1, "01"), (3, "001"), (2, "0001"), (12, "0000001000" + "1"),
                    (13, "0000000000" + "1"), (16, "0000001110" + "11" + "1"), (20, "0000001110" + "00010" + "1")):
        w = BitWriter(); P._write_run(w, n)
        assert bits_of(w) == code, (n, bits_of(w))
    for n in list(range(80)) + [271, 272, 600]:
        w = BitWriter(); P._write_run(w, n)
        r = BitReader(w.to_bytes(), w.num_bits)
        assert P._read_run(r) == n and r._pos == w.num_bits, n


def test_branch_bits_layout():
    w = BitWriter(); P.write_branch_bits(w, 0)
    assert bits_of(w) == "001"                       # unchanged: the untagged form, first query answered no
    w = BitWriter(); P.write_branch_bits(w, 42, 0x3_0000_0001)
    r = BitReader(w.to_bytes(), w.num_bits)
    assert [r.read_bit() for _ in range(5)] == [1, 1, 1, 1, 1]
    assert r.read_bits(32) == P.TAG_BITS and r.read_bits(32) == 42
    assert r.read_bits(32) == 1 and r.read_bits(32) == 3     # two 32-bit words, low word first
    assert r.read_bit() == 1 and r._pos == w.num_bits        # the end bit


def test_variable_scope_layout():
    w = BitWriter(); P.write_variable_scope(w, -1, 0)
    assert bits_of(w) == "001"
    w = BitWriter(); P.write_variable_scope(w, 53, 4)
    r = BitReader(w.to_bytes(), w.num_bits)
    assert [r.read_bit() for _ in range(5)] == [1, 1, 1, 1, 1]
    assert r.read_bits(32) == P.TAG_DSTC
    assert [r.read_bit() for _ in range(3)] == [1, 1, 1]     # type store 0 (the script's own)
    assert [r.read_bit(), r.read_bit()] == [0, 0] and r.read_bits(8) == 53
    assert P._read_run(r) == 4 and r._pos == w.num_bits      # four members unchanged, then the end
    # A type number above 255 (the player body's root script uses 264) takes the 16-bit form `10`, sign.
    w = BitWriter(); P.write_variable_scope(w, 264, 11)
    r = BitReader(w.to_bytes(), w.num_bits)
    assert [r.read_bit() for _ in range(5)] == [1, 1, 1, 1, 1] and r.read_bits(32) == P.TAG_DSTC
    assert [r.read_bit() for _ in range(3)] == [1, 1, 1]
    assert [r.read_bit(), r.read_bit(), r.read_bit()] == [1, 0, 0] and r.read_bits(16) == 264
    assert P._read_run(r) == 11 and r._pos == w.num_bits


def test_payload_round_trip():
    state = {"branch_bits": 42, "branch_value": 0x2a5, "var_type": 53, "var_members": 4}
    main = P.Entity(entity_id=1)
    main.ds_data = lambda frame: P.encode_ds_data([(1, 3964, state)], P.DS_SYNC_VIEWED, 0, main_entity_value=0)
    body_state = {"branch_bits": 204, "branch_value": 0, "var_type": 264, "var_members": 11}
    body = P.Entity(entity_id=3)
    body.ds_data = P.encode_ds_data([(1, 976, body_state)], P.DS_SYNC_VIEWED, 2)
    plain = P.Entity(entity_id=5)
    msg = P.WorldStateProducer.build_message(
        P.WorldStateProducer.build_preamble(),
        [P.WorldStateProducer.build_body(0, 1, 0, 7, P.SYNC_SIMULATED, [main, body, plain])])
    ents = P.decode_message(msg.to_bytes(), msg.num_bits).bodies[0].entities
    assert [e.entity_id for e in ents] == [1, 3, 5]
    assert ents[0].ds["instances"] == [{"id": 1, "script": 3964, "active": True, **state}]
    assert ents[0].ds["main_entity_value"] == 0 and ents[0].ds["mode"] == P.DS_SYNC_VIEWED
    assert ents[1].ds["instances"] == [{"id": 1, "script": 976, "active": True, **body_state}]
    assert ents[1].ds["frame_offset"] == 2 and ents[2].ds is None
    # Every entity ends with the voxel-modification flag (0): without it the client misreads the next entity.
    assert [e.has_voxel_data for e in ents] == [False, False, False]
    one = P.WorldStateProducer.build_body(0, 1, 0, 7, P.SYNC_SIMULATED, [plain])
    two = P.WorldStateProducer.build_body(0, 1, 0, 7, P.SYNC_SIMULATED, [plain, P.Entity(entity_id=6)])
    assert two.num_bits - one.num_bits == 1 + 32 + 1 + 3 + 1 + 1    # more, id, leaving, mask, DS flag, voxel flag


def test_simulated_mode_adds_its_empty_lists():
    state = {"branch_bits": 204, "branch_value": 0, "var_type": 260, "var_members": 22}
    viewed = P.encode_ds_payload([(1, 976, state)], P.DS_SYNC_VIEWED)
    simulated = P.encode_ds_payload([(1, 976, state)], P.DS_SYNC_SIMULATED)
    # Two per-instance "no entries" bits, then three "none" bits and a zero delta int (`111`).
    assert simulated.num_bits - viewed.num_bits == 2 + 5 + 3   # lists, tail (0, 001, 0), delta int
    body = P.Entity(entity_id=3)
    body.ds_data = P.encode_ds_data([(1, 976, state)], P.DS_SYNC_SIMULATED, 0)
    main = P.Entity(entity_id=1)
    main.ds_data = P.encode_ds_data([(1, 3964)], P.DS_SYNC_SIMULATED, 0, main_entity_value=5)
    msg = P.WorldStateProducer.build_message(
        P.WorldStateProducer.build_preamble(),
        [P.WorldStateProducer.build_body(0, 1, 0, 7, P.SYNC_SIMULATED, [main, body])])
    ents = P.decode_message(msg.to_bytes(), msg.num_bits).bodies[0].entities
    assert ents[0].ds["mode"] == P.DS_SYNC_SIMULATED and ents[0].ds["main_entity_value"] == 5
    assert ents[1].ds["instances"] == [{"id": 1, "script": 976, "active": True, **state}]


def test_entities_go_out_in_id_order_from_their_frame():
    prod = P.WorldStateProducer()
    late = P.Entity(entity_id=3); late.appear_frame = 10
    prod.add_entity(late)
    prod.add_entity(P.Entity(entity_id=1))
    assert [e.entity_id for e in prod._simulated_entities(5)] == [1]
    assert [e.entity_id for e in prod._simulated_entities(10)] == [1, 3]
    assert [e.entity_id for e in prod._simulated_entities()] == [1, 3]


def test_script_state_lookup():
    shape = {"00000000000000aa": {"branch_bits": [3, 4, 5], "storage": [1, 2, 0], "abbreviated": [6, 7, -1],
                                  "types": {"7": {"members": 9}}}}
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "script_state.json")
        with open(path, "w") as f:
            json.dump(shape, f)
        assert script_state.state_for(0xaa, 1, path) == {
            "branch_bits": 4, "branch_value": 0, "var_type": 7, "var_members": 9}
        assert script_state.state_for(0xaa, 2, path)["var_type"] == -1       # no variables in that mode
        assert script_state.state_for(0xbb, 1, path) is None                 # script never recorded
        shape["00000000000000aa"].update(abbreviated=[6, 7, 7], sim_var_mask=[9, "1ef"])
        with open(path, "w") as f:
            json.dump(shape, f)
        script_state._cache.clear()                                          # the file changed on disk
        assert script_state.state_for(0xaa, 2, path)["var_members"] == 8     # Simulated: the masked members only
        assert script_state.state_for(0xaa, 1, path)["var_members"] == 9
        assert script_state.state_for(0xaa, 1, os.path.join(tmp, "missing.json")) is None


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"{len(tests)} tests passed")
