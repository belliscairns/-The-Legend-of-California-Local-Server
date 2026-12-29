"""Tests for ds/wirelog.py (server-side JSONL wire log) and its hooks in
ds/server.py / ds/listener.py.

Self-contained, no sockets: protocols are driven with a fake transport. Runs
under pytest if present and standalone (`python tests/test_wirelog.py`).
"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitWriter
from ds.unreal.handshake import Handshake
from ds.unreal.packet import PacketCodec
from ds.unreal import bunch as bunch_mod
from ds.unreal import control
from ds.wirelog import WireLog, decode_datagram, format_peer
from ds.server import DSProtocol
from ds.listener import CaptureProtocol

CLIENT = ("127.0.0.1", 51000)
TOKEN = "SuperSecretEncryptionToken0123456789abcdef"   # fake; must never reach the log


def _lines(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def _hello_payload(token: str) -> bytes:
    w = BitWriter()
    w.write_bits(control.NMT_Hello, 8)
    w.write_bits(1, 8)                                  # IsLittleEndian
    w.write_uint32(control.NETWORK_CHECKSUM)
    control.write_fstring(w, token)
    w.write_bits(control.LOCAL_NETWORK_FEATURES, 16)
    return w.to_bytes()


def _client_packet(payload: bytes) -> bytes:
    """Client->server connected datagram carrying one control bunch."""
    bb, bits = bunch_mod.encode_control_bunch(payload)
    return PacketCodec(is_server=False).wrap_control(bb, bits)


def _tmp_log(level="basic") -> WireLog:
    d = Path(tempfile.mkdtemp(prefix="wirelog-test-"))
    return WireLog(level, log_dir=d)


def test_handshake_initial_rx():
    wl = _tmp_log()
    data = Handshake().build_initial(CLIENT)
    wl.record("rx", CLIENT, data)
    wl.close()
    (e,) = _lines(wl.path)
    assert e["dir"] == "rx" and e["length"] == len(data)
    assert e["peer"] == "127.0.0.1:51000"
    assert e["decoded"]["kind"] == "handshake" and e["decoded"]["stage"] == "initial"
    assert e["hex"] == data.hex() and isinstance(e["ts"], int)
    assert (wl.path.parent / ".gitignore").exists()


def test_control_hello_redacted():
    wl = _tmp_log("full")
    data = _client_packet(_hello_payload(TOKEN))
    wl.record("rx", CLIENT, data, connected=True)
    wl.close()
    (e,) = _lines(wl.path)
    d = e["decoded"]
    assert e["dir"] == "rx" and e["length"] == len(data)
    assert d["kind"] == "packet" and d["seq"] == 1 and d["history_words"] == 1
    assert d["nmt"] == control.NMT_Hello and d["bunches"][0]["nmt_name"] == "NMT_Hello"
    assert d["bunches"][0]["channel"] == 0
    assert d["bunches"][0]["encryption_token"] == f"<redacted len={len(TOKEN)}>"
    assert e["hex"] == f"<redacted len={len(data)}>"       # datagram carries a secret
    raw = wl.path.read_text(encoding="utf-8")
    assert TOKEN not in raw and TOKEN.encode().hex() not in raw
    assert data.hex() not in raw


def test_control_welcome_tx_decoded():
    wl = _tmp_log()
    srv = PacketCodec()
    bb, bits = bunch_mod.encode_control_bunch(control.build_welcome("AltaCalifornia", "Alta"))
    data = srv.wrap_control(bb, bits)
    wl.record("tx", CLIENT, data, connected=True)
    wl.close()
    (e,) = _lines(wl.path)
    assert e["dir"] == "tx" and e["decoded"]["nmt"] == control.NMT_Welcome
    assert e["hex"] == data.hex()


def test_levels_and_peer():
    off = _tmp_log("off")
    assert off.record("rx", CLIENT, b"\x01") is None and not off.path.exists()
    wl = _tmp_log("basic")
    big = bytes(range(256)) * 2
    wl.record("rx", CLIENT, big, connected=False)
    wl.close()
    (e,) = _lines(wl.path)
    assert e["hex"].endswith("...") and len(e["hex"]) == 256 * 2 + 3
    assert format_peer(("10.1.2.3", 7777)) == "<redacted-ip>:7777"
    assert format_peer(("127.0.0.1", 7777)) == "127.0.0.1:7777"


def test_decode_rejects_garbage_quietly():
    d, secret = decode_datagram(b"\x00\x00", "rx", connected=True)
    assert d["kind"] == "unknown" and not secret


class _FakeTransport:
    def __init__(self):
        self.sent = []

    def sendto(self, data, addr):
        self.sent.append((data, addr))


def test_server_hooks_rx_and_tx():
    wl = _tmp_log()
    proto = DSProtocol(wirelog=wl)
    proto.transport = _FakeTransport()
    initial = Handshake().build_initial(CLIENT)
    proto.datagram_received(initial, CLIENT)
    wl.close()
    lines = _lines(wl.path)
    assert [l["dir"] for l in lines] == ["rx", "tx"]
    assert lines[0]["decoded"]["stage"] == "initial"
    assert lines[1]["decoded"]["stage"] == "challenge"
    assert lines[1]["length"] == len(proto.transport.sent[0][0])   # behaviour unchanged: 1 send


def test_listener_hook_rx():
    wl = _tmp_log()
    proto = CaptureProtocol(False, wirelog=wl)
    proto.datagram_received(Handshake().build_initial(CLIENT), CLIENT)
    wl.close()
    (e,) = _lines(wl.path)
    assert e["dir"] == "rx" and e["decoded"]["stage"] == "initial"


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
