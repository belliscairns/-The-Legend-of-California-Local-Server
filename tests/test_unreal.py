"""Tests for the UE netcode layer that does NOT need the game: bit I/O
round-trips, handshake cookie validation + framing, and the capture decoder on
a synthetic capture."""
import os
import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitWriter, BitReader
from ds.unreal.handshake import Handshake, COOKIE_BYTE_SIZE
from ds.unreal import control
from capture.decode import read_capture


def test_bit_roundtrip():
    w = BitWriter()
    w.write_bit(1); w.write_bit(0); w.write_bit(1)
    w.write_bits(0b1011, 4)
    w.write_bytes(b"\xde\xad")
    w.write_uint32(0x01020304)
    w.write_double(3.5)
    r = BitReader(w.to_bytes(), w.num_bits)
    assert r.read_bit() == 1 and r.read_bit() == 0 and r.read_bit() == 1
    assert r.read_bits(4) == 0b1011
    assert r.read_bytes(2) == b"\xde\xad"
    assert r.read_uint32() == 0x01020304
    assert r.read_double() == 3.5
    print("bit round-trip OK")


def test_int_wrapped():
    for val, mx in [(0, 100), (5, 100), (99, 100), (1, 2), (255, 256)]:
        w = BitWriter(); w.write_int_wrapped(val, mx)
        r = BitReader(w.to_bytes(), w.num_bits)
        assert r.read_int_wrapped(mx) == val, (val, mx)
    print("int_wrapped round-trip OK")


def test_handshake_cookie():
    hs = Handshake()
    addr = ("127.0.0.1", 50000)
    challenge = hs.build_challenge(addr)
    parsed = hs.parse(challenge)
    assert parsed is not None and parsed["stage"] == "challenge"
    # client would echo this back; validate it
    assert hs.validate_response(addr, parsed)
    # tampered cookie must fail
    bad = dict(parsed); bad["cookie"] = os.urandom(COOKIE_BYTE_SIZE)
    assert not hs.validate_response(addr, bad)
    print("handshake cookie validate OK")


def test_control_messages():
    w = control.build_welcome("AltaCalifornia", "Alta", "")
    r = BitReader(w)
    assert r.read_bits(8) == control.NMT_Welcome
    assert control.read_fstring(r) == "AltaCalifornia"
    assert control.read_fstring(r) == "Alta"
    # Hello parse round-trip
    hw = BitWriter()
    hw.write_bits(control.NMT_Hello, 8)
    hw.write_bits(1, 8)                 # is_little_endian
    hw.write_uint32(control.ENGINE_NETWORK_VERSION)
    control.write_fstring(hw, "")       # encryption token (empty)
    mtype, msg = control.parse_control_message(BitReader(hw.to_bytes(), hw.num_bits))
    assert mtype == control.NMT_Hello and msg.network_version == control.ENGINE_NETWORK_VERSION
    print("control message round-trip OK")


def test_capture_decoder():
    hs = Handshake()
    # v4 InitialPacket (versioned handshake) from the client helper + a Challenge
    pkts = [
        hs.build_initial(("127.0.0.1", 51000)),
        hs.build_challenge(("127.0.0.1", 51000)),
    ]
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.capture"
        with p.open("wb") as f:
            for port, pk in [(51000, pkts[0]), (7777, pkts[1])]:
                f.write(struct.pack("<QHI", 123, port, len(pk)))
                f.write(pk)
        recs = list(read_capture(p))
    assert len(recs) == 2
    assert hs.parse(recs[0][2])["stage"] == "initial"
    print("capture decoder OK (%d records)" % len(recs))


if __name__ == "__main__":
    test_bit_roundtrip()
    test_int_wrapped()
    test_handshake_cookie()
    test_control_messages()
    test_capture_decoder()
    print("\nall unreal-layer tests passed")
