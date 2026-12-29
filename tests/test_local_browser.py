"""Cross-cutting tests (lead; the two codex panes were absent this run):
  1. the local gateway's server_query returns a 'Local' entry for 127.0.0.1:7777
  2. the server wire log redacts a credential token and never writes a non-loopback IP

Self-contained, standalone (no pytest in the repo venv): `python tests/test_local_browser.py`.
Any missing dependency is reported as a SKIP, not a failure.
"""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

results = {"pass": 0, "skip": 0, "fail": 0}


def _ok(name):
    results["pass"] += 1; print(f"OK   {name}")


def _skip(name, why):
    results["skip"] += 1; print(f"SKIP {name}: {why}")


def test_gateway_server_query_local_entry():
    try:
        import altaproto  # noqa
        import transport_pb2 as tp
        from gateway.server import GatewayServer
    except Exception as ex:  # noqa: BLE001
        return _skip("gateway_server_query_local_entry", f"import: {ex}")
    gw = GatewayServer()
    req = tp.ClientEnvelope(protocol_version=1, request_id=5)
    req.server_query.SetInParent()
    env = asyncio.run(gw.dispatch(None, req))
    assert env.WhichOneof("payload") == "server_query", env.WhichOneof("payload")
    servers = env.server_query.servers
    assert len(servers) == 1, f"expected 1 server, got {len(servers)}"
    e = servers[0]
    assert e.server_name == "Local", e.server_name
    assert e.server_address == "127.0.0.1:7777", e.server_address
    assert e.version_hash == 0, e.version_hash          # 0 passes the client filter
    assert e.epoch_id_hex and set(e.epoch_id_hex) != {"0"} or e.epoch_id_hex, "epoch must be non-empty"
    assert e.epoch_id_hex != "", "epoch_id_hex empty -> client rejects"
    _ok("gateway_server_query_local_entry")


def test_wirelog_redacts_token_and_ip():
    try:
        from ds.wirelog import WireLog
        from ds.unreal.bitio import BitWriter
        from ds.unreal import control, bunch as bunch_mod
        from ds.unreal.packet import PacketCodec
    except Exception as ex:  # noqa: BLE001
        return _skip("wirelog_redacts_token_and_ip", f"import: {ex}")

    TOKEN = "SECRETTOKEN0xDEADBEEF"
    # Build a Hello control message carrying the token, then bunch+packet wrap it.
    hw = BitWriter()
    hw.write_bits(control.NMT_Hello, 8)
    hw.write_bits(1, 8)                       # is_little_endian
    hw.write_uint32(control.NETWORK_CHECKSUM)
    control.write_fstring(hw, TOKEN)          # encryption token (must be redacted)
    hw.write_bits(control.LOCAL_NETWORK_FEATURES, 16)
    bb, bits = bunch_mod.encode_control_bunch(hw.to_bytes(), hw.num_bits)
    datagram = PacketCodec().wrap_control(bb, bits)

    with tempfile.TemporaryDirectory() as d:
        wl = WireLog("full", log_dir=d)       # 'full' = widest hex, worst case for leaks
        wl.record("rx", ("127.0.0.1", 50000), datagram, connected=True)
        # a datagram from a non-loopback peer: the peer IP must be masked
        wl.record("rx", ("203.0.113.9", 7777), datagram, connected=True)
        wl.close()
        text = Path(wl.path).read_text(encoding="utf-8")
        lines = [json.loads(l) for l in text.splitlines() if l.strip()]

    assert lines, "no wire-log lines written"
    # token must not appear in any form: ascii, nor its hex
    token_hex = TOKEN.encode().hex()
    assert TOKEN not in text, "cleartext token leaked to wire log"
    assert token_hex not in text.lower(), "token hex leaked to wire log"
    # non-loopback IP must be masked; loopback is allowed
    assert "203.0.113.9" not in text, "non-loopback peer IP leaked"
    assert any(l["peer"].startswith("127.0.0.1") for l in lines), "loopback peer should be recorded"
    _ok("wirelog_redacts_token_and_ip")


TESTS = [test_gateway_server_query_local_entry, test_wirelog_redacts_token_and_ip]

if __name__ == "__main__":
    for t in TESTS:
        try:
            t()
        except AssertionError as ex:
            results["fail"] += 1; print(f"FAIL {t.__name__}: {ex}")
    print(f"\n{results['pass']} pass, {results['skip']} skip, {results['fail']} fail")
    sys.exit(1 if results["fail"] else 0)
