"""Per-layer round-trip tests for the recovered UE 5.6 netcode (VALIDATION_PLAN.md).

Self-contained: imports only from ds.*. Runs under pytest if present, and also
standalone (`python tests/test_netcode_layers.py`) because pytest is not in the
repo venv. The EntitySync *framing* round-trips here; the per-bucket component
payloads stay capture-gated (one test is xfail for that).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitWriter, BitReader
from ds.unreal.handshake import Handshake, COOKIE_BYTE_SIZE
from ds.unreal.packet import PacketCodec, PacketFraming
from ds.unreal import bunch as bunch_mod
from ds.unreal import control
from ds.world import producer as prod_mod


# ---- tiny xfail shim so this runs with or without pytest -------------------
try:
    import pytest  # noqa
    xfail_strict = pytest.mark.xfail(strict=True, reason="per-bucket component serializers capture-gated")
except Exception:  # pytest absent: provide a decorator that asserts it DID fail
    class _XFail:
        def __call__(self, fn):
            def wrapper(*a, **k):
                try:
                    fn(*a, **k)
                except Exception:
                    return  # expected failure
                raise AssertionError(f"{fn.__name__} unexpectedly PASSED (xfail strict)")
            wrapper.__name__ = fn.__name__
            return wrapper
    xfail_strict = _XFail()


def test_handshake_v4_build_parse():
    hs = Handshake()
    addr = ("127.0.0.1", 50000)
    ch = hs.build_challenge(addr)
    p = hs.parse(ch)
    assert p is not None and p["stage"] == "challenge"
    assert len(p["cookie"]) == COOKIE_BYTE_SIZE == 20
    assert p["remote_min_version"] == 3 and p["remote_cur_version"] == 4
    assert p["remote_network_version"] == 1198459802
    assert hs.validate_response(addr, p)
    bad = dict(p); bad["cookie"] = bytes(COOKIE_BYTE_SIZE)
    assert not hs.validate_response(addr, bad)


def test_packet_worked_example():
    # PACKET_FRAMING §4: S=0,C=0,Seq=1,Ack=0,W=1,jitter=1023,F=0,empty bunch.
    codec = PacketCodec(PacketFraming(session_id=0, client_id=0))
    raw = codec.encode(seq=1, acked_seq=0, history=[0], payload=b"", payload_bits=0,
                       jitter_ms=1023, has_server_frame_time=False)
    assert raw.hex() == "000000000100000000c0ff0d", raw.hex()


def test_packet_wrap_unwrap_roundtrip():
    codec = PacketCodec()            # default S=0, C=1
    payload = bytes([0b10110101, 0b00000001])
    data = codec.wrap_control(payload, payload_bits=13)
    assert data[-1] != 0             # UE rejects a zero final byte
    pkt = PacketCodec().unwrap_packet(data, update_state=False)
    assert not pkt.is_handshake
    assert pkt.payload_bits == 13
    # compare the 13 carried bits
    want = BitReader(payload); got = BitReader(pkt.payload, pkt.payload_bits)
    for _ in range(13):
        assert want.read_bit() == got.read_bit()


def test_bunch_encode_decode():
    payload = bytes([0xA5, 0x3C, 0x01])
    enc, bits = bunch_mod.encode_control_bunch(payload, payload_bits=24)
    out = bunch_mod.decode_bunches(BitReader(enc, bits))
    assert len(out) == 1
    ch, got, gbits = out[0]
    assert ch == bunch_mod.CONTROL_CHANNEL_INDEX
    assert gbits == 24 and got[:3] == payload


def test_control_hello_welcome_roundtrip():
    assert control.NMT_Welcome == 1
    assert control.NETWORK_CHECKSUM == 1198459802
    assert control.GAME_NETWORK_VERSION == 0
    w = control.build_welcome("AltaCalifornia", "Alta", "")
    r = BitReader(w)
    assert r.read_bits(8) == control.NMT_Welcome
    assert control.read_fstring(r) == "AltaCalifornia"
    assert control.read_fstring(r) == "Alta"
    assert control.read_fstring(r) == ""
    # a hand-built real-client Hello (checksum + features=1) must be compatible
    hw = BitWriter()
    hw.write_bits(control.NMT_Hello, 8)
    hw.write_bits(1, 8)                               # is_little_endian
    hw.write_uint32(control.NETWORK_CHECKSUM)         # == 1198459802, not 42
    control.write_fstring(hw, "")                     # encryption token (empty)
    hw.write_bits(control.LOCAL_NETWORK_FEATURES, 16)  # u16 features = 1
    mtype, msg = control.parse_control_message(BitReader(hw.to_bytes(), hw.num_bits))
    assert mtype == control.NMT_Hello
    assert msg.network_version == 1198459802 and msg.network_features == 1
    assert control.hello_compatible(msg)


def test_entitysync_baseline_framing_roundtrip():
    prod = prod_mod.WorldStateProducer()
    prod.add_entity(prod_mod.Entity(entity_id=3, archetype="DR_PlayerBody",
                                    sync_mode=prod_mod.SYNC_SIMULATED))
    raw = prod.start_replication(frame=42)
    msg = prod_mod.decode_message(raw)
    assert msg.bodies[0].sequence == prod_mod.BASELINE_PARTITION_SEQUENCE == 1
    assert msg.bodies[0].frame_first == 0
    assert msg.bodies[0].mode == prod_mod.SYNC_SIMULATED
    assert msg.bodies[0].entities[0].entity_id == 3


def test_entitysync_leaver_has_no_bucket_mask():
    # 148c28590: Leaving=1 takes one LeaverTransitionBits entry and reads NO
    # 3-bit mask; the next entity must still decode at the right place.
    prod = prod_mod.WorldStateProducer(controller_id=7)
    prod.add_entity(prod_mod.Entity(entity_id=5, leaving=True, leaver_delay=1))
    prod.add_entity(prod_mod.Entity(entity_id=6))
    w = prod.produce_frame_bits(frame=400)
    msg = prod_mod.decode_message(w.to_bytes(), w.num_bits)
    assert msg.controller_id == 7 and msg.last_ack == 0
    ents = msg.bodies[0].entities
    assert [(e.entity_id, e.leaving, e.leaver_delay) for e in ents] == [(5, True, 1), (6, False, 0)]
    assert msg.bodies[0].frame_last == 400
    # Exact size: a leaver is 1+32+1 bits, a stayer 1+32+1+3 plus the DS-data flag (1) that
    # FDeclareScriptSyncClientSimJob::ReceiveEntity reads after the buckets (148b06741) and the
    # voxel-modification flag (1) that FVoxelModificationSyncClientSimJob reads after that (148c99360).
    with_leaver = prod_mod.WorldStateProducer.build_body(0, 2, 0, 1, 2, [prod_mod.Entity(5, leaving=True)])
    stayer = prod_mod.WorldStateProducer.build_body(0, 2, 0, 1, 2, [prod_mod.Entity(5)])
    # with_leaver also carries 1 bit in the leaver array: 34+1 vs 37 (+1 with the DS flag).
    assert stayer.num_bits - with_leaver.num_bits == (2 + int(prod_mod.WRITE_DS_DATA_BIT)
                                                      + int(prod_mod.WRITE_VOXEL_BIT))
    assert all(not e.has_voxel_data for e in ents)
    assert all(not e.has_ds_data for e in ents)


def test_entitysync_empty_heartbeat():
    # The channel-3 heartbeat: Inline=1, then one empty Simulated partition.
    prod = prod_mod.WorldStateProducer()
    msg = prod.produce_frame_bits(frame=301)
    bunch = prod_mod.WorldStateProducer.build_inline_bunch_payload(msg)
    assert bunch.num_bits == msg.num_bits + 1
    data = bunch.to_bytes()
    assert data[0] & 1 == 1
    r = BitReader(data, bunch.num_bits)
    r.read_bit()
    rest = bytearray((msg.num_bits + 7) // 8)
    for i in range(msg.num_bits):
        if r.read_bit():
            rest[i >> 3] |= 1 << (i & 7)
    dec = prod_mod.decode_message(bytes(rest), msg.num_bits)
    assert dec.bodies[0].entities == [] and dec.bodies[0].frame_last == 301
    assert dec.bodies[0].mode == prod_mod.SYNC_SIMULATED


@xfail_strict
def test_entitysync_bucket_payload_capture_gated():
    # An entity that carries a component bucket cannot be encoded without the
    # captured quantisation -- this MUST fail until a channel-3 capture lands.
    prod = prod_mod.WorldStateProducer()
    e = prod_mod.Entity(entity_id=3, sync_mode=prod_mod.SYNC_SIMULATED, bucket_mask=0b001)
    prod.add_entity(e)
    prod.start_replication(frame=0)   # raises BucketPayloadUnknown


TESTS = [
    test_handshake_v4_build_parse,
    test_packet_worked_example,
    test_packet_wrap_unwrap_roundtrip,
    test_bunch_encode_decode,
    test_control_hello_welcome_roundtrip,
    test_entitysync_baseline_framing_roundtrip,
    test_entitysync_leaver_has_no_bucket_mask,
    test_entitysync_empty_heartbeat,
    test_entitysync_bucket_payload_capture_gated,
]


if __name__ == "__main__":
    passed = 0
    for t in TESTS:
        t()
        print(f"OK  {t.__name__}")
        passed += 1
    print(f"\nall {passed} netcode-layer tests passed (1 xfail handled)")
