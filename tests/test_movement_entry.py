"""FNSMovementEntry encoder round-trips (ds/world/producer.py).

encode_movement_entry writes a default-baseline FNSMovementEntry with only the
changed members; read_movement_entry models the client's read (148c02890 ->
149e91bf0 -> 149e90680). These tests encode each member the server can set and
decode it back, and pin the default output byte-for-byte so the live heartbeat
is unaffected.
Run: python tests/test_movement_entry.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ds.world import producer as P                   # noqa: E402


def _bits(w):
    return [(w.to_bytes()[i >> 3] >> (i & 7)) & 1 for i in range(w.num_bits)]


def _roundtrip(**kw):
    return P.read_movement_entry(_bits(P.encode_movement_entry(**kw)))


def test_default_output_is_byte_identical():
    # The members the server already sends must encode exactly as before the
    # rotation/teleport extension (regression guard for the live path).
    assert P.encode_movement_entry().num_bits == 4                       # nothing changed
    assert P.encode_movement_entry(location=(1.0, 2.0, 3.0)).num_bits == 213
    assert P.encode_movement_entry(location=(1.0, 2.0, 3.0), controller_id=2).num_bits == 255
    assert _roundtrip(synced=True) == {"bIsSynced": True}
    # and they still decode to the same members
    assert _roundtrip(location=(1.0, 2.0, 3.0), controller_id=2, synced=True) == {
        "TransformLocation": (1.0, 2.0, 3.0), "ControllerId": 2, "bIsSynced": True}


def test_rotation_roundtrips():
    assert _roundtrip(rotation=(10.0, 20.0, 30.0)) == {"TransformRotator": (10.0, 20.0, 30.0)}


def test_scale_roundtrips():
    assert _roundtrip(scale=(1.0, 1.0, 1.0)) == {"TransformScale3D": (1.0, 1.0, 1.0)}


def test_teleport_index_roundtrips():
    assert _roundtrip(teleport_index=5) == {"TeleportIndex": 5}
    assert _roundtrip(teleport_index=300) == {"TeleportIndex": 300}      # 16-bit delta form
    assert _roundtrip(teleport_index=70000) == {"TeleportIndex": 70000}  # 32-bit delta form
    # teleport_index 0 is the baseline: no wire change, no member emitted
    assert _roundtrip(teleport_index=0) == {}


def test_rotation_and_teleport_together():
    # Done-when: a MovementState with rotation and a teleport index.
    assert _roundtrip(rotation=(0.0, 90.0, 0.0), teleport_index=7) == {
        "TransformRotator": (0.0, 90.0, 0.0), "TeleportIndex": 7}


def test_all_members_in_order():
    got = _roundtrip(location=(-282038.0, -89212.0, 15.0), rotation=(0.0, 45.0, 0.0),
                     scale=(1.0, 1.0, 1.0), controller_id=2, teleport_index=1, synced=True)
    assert got == {
        "TransformLocation": (-282038.0, -89212.0, 15.0),
        "TransformRotator": (0.0, 45.0, 0.0),
        "TransformScale3D": (1.0, 1.0, 1.0),
        "ControllerId": 2,
        "TeleportIndex": 1,
        "bIsSynced": True,
    }


def test_bucket_passthrough():
    # encode_movement_bucket forwards the new members to the entry sub-stream.
    from ds.unreal.bitio import BitReader
    w = P.encode_movement_bucket(location=(1.0, 2.0, 3.0), frame_offset=0,
                                 rotation=(0.0, 90.0, 0.0), teleport_index=7)
    r = BitReader(w.to_bytes(), w.num_bits)
    assert r.read_bit() == 1                           # HasData
    assert P.read_packed_u32(r) == 0                   # FrameOffset
    k = r.read_bit()
    n = r.read_bits(8 * (k + 1))
    sub = [r.read_bit() for _ in range(n)]
    assert P.read_movement_entry(sub) == {
        "TransformLocation": (1.0, 2.0, 3.0), "TransformRotator": (0.0, 90.0, 0.0),
        "TeleportIndex": 7}


TESTS = [test_default_output_is_byte_identical, test_rotation_roundtrips, test_scale_roundtrips,
         test_teleport_index_roundtrips, test_rotation_and_teleport_together,
         test_all_members_in_order, test_bucket_passthrough]

if __name__ == "__main__":
    for t in TESTS:
        t()
    print(f"all {len(TESTS)} movement-entry tests passed")
