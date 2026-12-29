"""Tests for capture/crosscheck_structs.py and the capture/decode.py
classify paths (AESGCM marker, NMT Hello, gateway auth / LoginReady).

Offline: synthetic bytes only, no sockets. Runs standalone with the repo venv
(`.venv/Scripts/python.exe tests/test_crosscheck.py`) or under pytest.
"""
import contextlib
import io
import os
import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from capture import crosscheck_structs as cc
from capture import decode
from ds.unreal import bunch as bunch_mod
from ds.unreal import control
from ds.unreal.bitio import BitWriter
from ds.unreal.packet import PacketCodec, PacketFraming

TOKEN = "SuperSecretEncryptionToken0123456789abcdef"   # fake; must never be printed
TOKEN_BYTES = b"\xA5" * 32                              # fake LoginReady token


def _by_id():
    return {c.id: c for c in cc.run_all()}


def test_crosscheck_hello_encack_loginready_match():
    r = _by_id()
    for cid in ("N1", "N2", "G3"):
        assert r[cid].status == cc.MATCH, (cid, r[cid].detail)


def test_crosscheck_all_struct_checks_match():
    bad = [c for c in cc.run_all() if c.status == cc.MISMATCH]
    assert not bad, [(c.id, c.detail) for c in bad]


def test_crosscheck_lists_pending_decomp():
    pend = [c for c in cc.run_all() if c.status == cc.PENDING]
    assert len(pend) >= 1 and all(c.id.startswith("P") for c in pend)


def test_compare_detects_mismatch():
    # The checker must not be vacuous: a renumbered/retyped field is reported.
    a = [("request_serial", 1, "uint64"), ("encryption_token", 2, "bytes")]
    assert cc._compare(a, [("request_serial", 1, "uint64"), ("encryption_token", 3, "bytes")])
    assert cc._compare(a, [("request_serial", 1, "uint32"), ("encryption_token", 2, "bytes")])
    assert not cc._compare(a, list(a))


def _hello_bytes() -> tuple[bytes, int]:
    w = BitWriter()
    w.write_bits(control.NMT_Hello, 8)
    w.write_bits(1, 8)
    w.write_uint32(control.NETWORK_CHECKSUM)
    control.write_fstring(w, TOKEN)
    w.write_bits(control.LOCAL_NETWORK_FEATURES, 16)
    return w.to_bytes(), w.num_bits


def _plaintext_hello_packet() -> bytes:
    payload, nbits = _hello_bytes()
    bunch_bytes, bunch_bits = bunch_mod.encode_control_bunch(payload, nbits)
    codec = PacketCodec(PacketFraming(session_id=0, client_id=0), is_server=False)
    return codec.wrap_control(bunch_bytes, bunch_bits)


def test_classify_plaintext_marker_packet_no_leak():
    pkt = _plaintext_hello_packet()
    lines = decode.classify_packet(pkt, is_server_to_client=False)
    text = "\n".join(lines)
    assert "aesgcm: marker=0x00 (plaintext)" in text, text
    assert "packet: seq=" in text, text
    assert "control NMT=0" in text, text
    assert "network_version=1198459802" in text, text
    assert TOKEN not in text and "SuperSecret" not in text, text
    assert "<REDACTED" in text, text


def test_classify_encrypted_marker_not_decoded():
    pkt = bytearray(_plaintext_hello_packet())
    pkt[0] |= 0x40                    # first marker bit (prefix is 6 bits)
    text = "\n".join(decode.classify_packet(bytes(pkt), is_server_to_client=False))
    assert "ENCRYPTED" in text and "control NMT" not in text, text


def _write_capture(records) -> Path:
    fd, name = tempfile.mkstemp(suffix=".capture")
    with os.fdopen(fd, "wb") as f:
        for port, payload in records:
            f.write(decode.REC_HEADER.pack(0, port, len(payload)) + payload)
    return Path(name)


def test_read_capture_and_analyze_classify_no_leak():
    pkt = _plaintext_hello_packet()
    p = _write_capture([(51000, pkt)])
    try:
        recs = list(decode.read_capture(p))
        assert len(recs) == 1 and recs[0][2] == pkt
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            decode.analyze(p, classify=True)
        out = buf.getvalue()
        assert "aesgcm: marker=0x00" in out and TOKEN not in out, out
    finally:
        p.unlink()


def test_gateway_auth_and_loginready_redacted():
    import altaproto  # noqa: F401
    import transport_pb2 as tp
    a = tp.ClientEnvelope(); a.protocol_version = 1; a.request_id = 1
    a.auth.client.id = "0123456789abcdef0123456789abcdef"; a.auth.client.token = TOKEN
    a.auth.client.namespace = "alta"
    ack = tp.ServerEnvelope(); ack.protocol_version = 1; ack.request_id = 1
    ack.auth_ack.token = TOKEN; ack.auth_ack.eos_deployment_id = "deploymentvalue123"
    ev = tp.ServerEnvelope(); ev.protocol_version = 1
    ev.pubsub_event.channel = "login:local-0001"
    lr = ev.pubsub_event.login_ready
    lr.request_serial = 7; lr.encryption_token = TOKEN_BYTES; lr.server_id = "local-0001"

    p = _write_capture([(51001, a.SerializeToString()),
                        (decode.GATEWAY_PORT, ack.SerializeToString()),
                        (decode.GATEWAY_PORT, ev.SerializeToString())])
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            decode.analyze(p, classify=True, ws=True)
        out = buf.getvalue()
    finally:
        p.unlink()
    assert "case=auth " in out and "case=auth_ack" in out, out
    assert "LoginReady: request_serial=7 encryption_token=<REDACTED 32B>" in out, out
    assert "server_id=local-0001" in out, out
    for secret in (TOKEN, "0123456789abcdef0123456789abcdef", "deploymentvalue123",
                   TOKEN_BYTES.hex(), "a5a5a5a5"):
        assert secret not in out, (secret, out)


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except Exception as ex:  # noqa: BLE001
                fails += 1
                print(f"FAIL {name}: {type(ex).__name__}: {ex}")
    print("ALL PASS" if not fails else f"{fails} FAILED")
    sys.exit(1 if fails else 0)
