"""Channel-3 world-state heartbeat (ds/server.py send_world_heartbeats).

Builds a DSProtocol with a fake transport, marks one client world-ready, and
decodes what it sends: an unreliable bunch on channel 3 whose payload is
Inline=1 + a packed-delta message carrying the player body (step 4).
Run: python tests/test_world_heartbeat.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ds.server import DSProtocol                     # noqa: E402
from ds.unreal import bunch as bunch_mod             # noqa: E402
from ds.unreal.bitio import BitReader                # noqa: E402
from ds.world import producer as prod_mod            # noqa: E402

ADDR = ("127.0.0.1", 50000)
os.environ["ALTA_BAG"] = "0"     # the decoder here does not read items (tests/test_inventory.py covers them)


class FakeTransport:
    def __init__(self):
        self.sent = []

    def sendto(self, data, addr):
        self.sent.append((data, addr))


def _proto(**env):
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        p = DSProtocol(log_level="off")
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    p.transport = FakeTransport()
    p.codec.framing.aesgcm_loaded = False
    return p


def _decode_sent(p, data):
    pkt = p.codec.unwrap_packet(data, update_state=False)
    bunches = bunch_mod.decode_bunches_ex(BitReader(pkt.payload, pkt.payload_bits))
    assert len(bunches) == 1
    b = bunches[0]
    assert b["channel"] == 3 and not b["reliable"] and not b["open"]
    r = BitReader(b["payload"], b["bits"])
    assert r.read_bit() == 1                             # Inline
    n = b["bits"] - 1
    out = bytearray((n + 7) // 8)
    for i in range(n):
        if r.read_bit():
            out[i >> 3] |= 1 << (i & 7)
    return prod_mod.decode_message(bytes(out), n)


# The plain body (no script data, no controller): the settings from before the coast spawn became the default.
PLAIN = dict(ALTA_DS_BODY="off", ALTA_CONTROLLER_ID="0", ALTA_BODY_SYNCED="0")


def test_coast_spawn_is_the_default():
    names = ("ALTA_DS_BODY", "ALTA_CONTROLLER_ID", "ALTA_BODY_SYNCED", "ALTA_BODY_BRANCH", "ALTA_BODY_EXTRA_SCRIPTS")
    old = {k: os.environ.pop(k, None) for k in names}
    try:
        p = DSProtocol(log_level="off")
    finally:
        os.environ.update({k: v for k, v in old.items() if v is not None})
    assert (p.controller_id, p.body_synced, p.ds_body) == (2, False, "once")   # synced on would blank the player's input
    from ds import server as server_mod
    assert server_mod.BODY_SCRIPT_DEFAULTS == {"ALTA_BODY_BRANCH": "14000000000000000000000000000000004481", "ALTA_BODY_EXTRA_SCRIPTS": "12:c,225:0800000000000000,279:1000000000000000,34:50,9:0,365:0"}


def test_heartbeat_carries_body():
    p = _proto(ALTA_BODY_LOCATION="-273642,-93569,1500", **PLAIN)
    p._start_world_heartbeat(ADDR)
    assert len(p.transport.sent) == 1
    msg = _decode_sent(p, p.transport.sent[0][0])
    body = msg.bodies[0]
    assert body.mode == prod_mod.SYNC_SIMULATED and body.frame_last == 1
    assert [(e.entity_id, e.leaving, e.bucket_mask) for e in body.entities] == [(3, False, 0b011)]
    ent = body.entities[0]
    assert ent.movement_frame_offset == 0
    assert ent.desire_frame_offset == 0
    assert ent.desire == {"replicating": True, "recipe": 0x00002BC196561353, "guid": None}
    assert prod_mod.read_movement_entry(ent.movement_bits) == {
        "TransformLocation": (-273642.0, -93569.0, 1500.0)}
    assert msg.controller_id == 0
    # Same frame again sends nothing; a later time sends a later frame.
    t0 = p.world_ready[ADDR][0]
    assert p.send_world_heartbeats(now=t0) == 0
    assert p.send_world_heartbeats(now=t0 + 10.0) == 1
    later = _decode_sent(p, p.transport.sent[-1][0]).bodies[0]
    assert later.frame_last == 626                             # 62.5 frames a second, the game's own count
    # The recipe entry stays dated at frame 1, so the client acts on it once.
    assert later.entities[0].desire_frame_offset == 625


def test_heartbeat_switches():
    p = _proto(ALTA_BODY_ENTITY_ID="0", ALTA_CONTROLLER_ID="2")
    p._start_world_heartbeat(ADDR)
    msg = _decode_sent(p, p.transport.sent[0][0])
    assert msg.bodies[0].entities == [] and msg.controller_id == 2
    off = _proto(ALTA_WORLD_HEARTBEAT="off")
    off._start_world_heartbeat(ADDR)
    assert off.transport.sent == [] and off.world_ready == {}


def test_body_without_movement():
    p = _proto(ALTA_BODY_LOCATION="off", ALTA_BODY_RECIPE="off", **PLAIN)
    p._start_world_heartbeat(ADDR)
    body = _decode_sent(p, p.transport.sent[0][0]).bodies[0]
    assert [(e.entity_id, e.bucket_mask) for e in body.entities] == [(3, 0)]
    p = _proto(ALTA_BODY_RECIPE="off", **PLAIN)
    p._start_world_heartbeat(ADDR)
    body = _decode_sent(p, p.transport.sent[0][0]).bodies[0]
    assert [(e.entity_id, e.bucket_mask) for e in body.entities] == [(3, 0b010)]


def test_asset_id_and_desire_bits():
    # FNV-1a 64 of the UTF-16LE path, low 48 bits (148e14be0). This value was
    # found in the running game's memory on 21 December 2026.
    assert prod_mod.ds_asset_id(prod_mod.PLAYER_BODY_RECIPE) == 0x00002BC196561353
    assert prod_mod.ds_asset_id("/Game/A.A:Sub") >> 48 != 0
    w = prod_mod.encode_replication_desire_bucket(0x00002BC196561353, frame_offset=5)
    r = BitReader(w.to_bytes(), w.num_bits)
    assert prod_mod.read_packed_u32(r) == 5              # FrameOffset
    assert r.read_bit() == 0 and r.read_bits(8) == 68    # PackedU16 NumBits
    assert r.read_bit() == 1 and r.read_bit() == 0       # bReplicating, raw asset id
    assert r.read_bits(32) | (r.read_bits(32) << 32) == 0x00002BC196561353
    assert r.read_bit() == 0 and r.read_bit() == 0       # no guid, no creator
    assert r.bits_left == 0
    gone = prod_mod.encode_replication_desire_bucket(None)
    assert gone.num_bits == 2 + 8 + 1 + 8 + 1            # offset, length, one bit


def test_movement_entry_bits():
    # Exact layout: A, has-changes, Q1 '1', Q2 '1', run '001', then per axis
    # '1' + 32-bit 'Prim' + '0' + 32-bit float, then run '00000001'.
    s = prod_mod.encode_movement_entry((1.0, 2.0, 3.0))
    assert s.num_bits == 1 + 1 + 1 + 1 + 3 + 3 * (1 + 32 + 1 + 32) + 8
    bits = [(s.to_bytes()[i >> 3] >> (i & 7)) & 1 for i in range(s.num_bits)]
    assert bits[:7] == [0, 1, 1, 1, 0, 0, 1]
    assert bits[-8:] == [0, 0, 0, 0, 0, 0, 0, 1]
    assert prod_mod.read_movement_entry(bits) == {"TransformLocation": (1.0, 2.0, 3.0)}


def test_movement_controller_and_synced():
    # ControllerId (member 6, FEntityId: one uint32) is a delta against the
    # default 0: '0' + sign + 8 bits for small values (149e94370 -> 146f1e1b0).
    # bIsSynced (member 8) is a bool: 'Prim' then one raw bit.
    def bits(w):
        return [(w.to_bytes()[i >> 3] >> (i & 7)) & 1 for i in range(w.num_bits)]
    both = prod_mod.encode_movement_entry((1.0, 2.0, 3.0), controller_id=2)
    assert both.num_bits == 255
    assert prod_mod.read_movement_entry(bits(both)) == {
        "TransformLocation": (1.0, 2.0, 3.0), "ControllerId": 2}
    big = prod_mod.encode_movement_entry(controller_id=300)    # needs the 16-bit form
    assert prod_mod.read_movement_entry(bits(big)) == {"ControllerId": 300}
    synced = prod_mod.encode_movement_entry((1.0, 2.0, 3.0), controller_id=2, synced=True)
    assert prod_mod.read_movement_entry(bits(synced)) == {
        "TransformLocation": (1.0, 2.0, 3.0), "ControllerId": 2, "bIsSynced": True}
    only = prod_mod.encode_movement_entry(synced=True)
    assert prod_mod.read_movement_entry(bits(only)) == {"bIsSynced": True}
    assert prod_mod.encode_movement_entry().num_bits == 4        # nothing changed


def test_variable_values_are_written_after_their_run():
    """A changed number member: the run of unchanged members before it, 'Prim', a 0 bit and 32 raw bits."""
    import struct
    from ds.world import producer as P
    from ds.unreal.bitio import BitWriter
    plain, valued = BitWriter(), BitWriter()
    P.write_variable_scope(plain, 128, 25)
    P.write_variable_scope(valued, 128, 25, values={15: 600.0, 10: 1.0})
    head, tail = BitWriter(), BitWriter()
    P._write_run(head, 25)
    assert plain.num_bits > head.num_bits
    P._write_run(tail, 25 - 15 - 1)
    extra = BitWriter()
    P._write_run(extra, 10); extra.write_bits(P.TAG_PRIM, 32); P._write_float(extra, 1.0)
    P._write_run(extra, 4); extra.write_bits(P.TAG_PRIM, 32); P._write_float(extra, 600.0)
    assert valued.num_bits == plain.num_bits - head.num_bits + extra.num_bits + tail.num_bits
    try:
        P.write_variable_scope(BitWriter(), 128, 25, values={25: 1.0})
    except P.BucketPayloadUnknown:
        pass
    else:
        raise AssertionError("a member outside the type must be refused")


def test_input_is_acknowledged_and_the_clock_number_is_clamped():
    from ds.world.producer import WorldStateProducer, decode_message
    prod = WorldStateProducer(controller_id=2)
    msg = prod.produce_frame_bits(100)
    d = decode_message(msg.to_bytes(), msg.num_bits)
    assert (d.last_ack, d.diff_adj) == (0, 0)                  # nothing received yet: as before
    prod.last_ack, prod.steer_clock = 97, True                 # input 3 frames behind the server's frame
    msg = prod.produce_frame_bits(100)
    d = decode_message(msg.to_bytes(), msg.num_bits)
    assert (d.last_ack, d.diff_adj) == (97, -3), (d.last_ack, d.diff_adj)
    prod.last_ack = 20                                         # far behind: never below -5
    msg = prod.produce_frame_bits(200)
    assert decode_message(msg.to_bytes(), msg.num_bits).diff_adj == -5
    prod.last_ack = 900                                        # far ahead: never above 60
    msg = prod.produce_frame_bits(201)
    assert decode_message(msg.to_bytes(), msg.num_bits).diff_adj == 60
    prod.steer_clock = False                                   # "ack" mode: the frame alone
    msg = prod.produce_frame_bits(202)
    d = decode_message(msg.to_bytes(), msg.num_bits)
    assert (d.last_ack, d.diff_adj) == (900, 0)


TESTS = [test_input_is_acknowledged_and_the_clock_number_is_clamped, test_variable_values_are_written_after_their_run, test_heartbeat_carries_body, test_heartbeat_switches, test_body_without_movement,
         test_asset_id_and_desire_bits, test_movement_entry_bits, test_movement_controller_and_synced]

if __name__ == "__main__":
    for t in TESTS:
        t()
    print(f"all {len(TESTS)} world-heartbeat tests passed")
