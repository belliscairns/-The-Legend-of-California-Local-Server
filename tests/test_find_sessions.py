"""FindSessions / server_query: the local gateway advertises EXACTLY ONE 'Local' row
that passes the client's reject filter (BROWSER_VISIBILITY.md §2, ref W 0xd7c4430):
  drop if server_name, server_address or epoch_id_hex is empty; dedupe by address;
  version_hash 0 skips the hash compare.

Standalone (no pytest): alta-local-server/.venv/Scripts/python.exe alta-local-server/tests/test_find_sessions.py
Loopback only: nothing here opens a socket. The handler is driven in-process.
"""
import asyncio
import ipaddress
import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import altaproto  # noqa: F401,E402
import transport_pb2 as tp  # noqa: E402
from gateway.config import CONFIG, GatewayConfig  # noqa: E402
from gateway.server import GatewayServer  # noqa: E402

results = {"pass": 0, "fail": 0}

EXPECT = dict(server_name="Local", server_address="127.0.0.1:7777", map_name="AltaCalifornia",
              version_hash=0, player_count=0, max_players=4)


def ok(n):
    results["pass"] += 1
    print("PASS " + n)


def query(gw, request_id=7):
    req = tp.ClientEnvelope(protocol_version=1, request_id=request_id)
    req.server_query.SetInParent()
    return asyncio.run(gw.dispatch(None, req))


def client_reject_filter(entries):
    """Mirror of the client-side filter: what survives into the browser list."""
    seen, kept = set(), []
    for e in entries:
        if not e.server_name or not e.server_address or not e.epoch_id_hex:
            continue
        if e.server_address in seen:
            continue
        if e.version_hash not in (0, 0xCDA6BABD):   # 0 passes; else must equal the build hash
            continue
        seen.add(e.server_address)
        kept.append(e)
    return kept


def _is_loopback_host(host):
    if host in ("localhost",):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def test_exactly_one_local_entry():
    env = query(GatewayServer())
    assert env.WhichOneof("payload") == "server_query", env.WhichOneof("payload")
    assert env.request_id == 7, "request_id must be echoed"
    servers = list(env.server_query.servers)
    assert len(servers) == 1, "expected exactly 1 entry, got %d" % len(servers)
    e = servers[0]
    for k, v in EXPECT.items():
        assert getattr(e, k) == v, "%s=%r, want %r" % (k, getattr(e, k), v)
    assert e.server_name == "Local"
    assert e.server_address.endswith("7777")
    assert e.epoch_id_hex != ""
    assert e.version_hash == 0
    ok("exactly_one_local_entry")


def test_passes_client_reject_filter():
    servers = list(query(GatewayServer()).server_query.servers)
    kept = client_reject_filter(servers)
    assert len(kept) == 1 and kept[0].server_name == "Local", "Local row dropped by filter"
    assert len({e.server_address for e in servers}) == len(servers), "duplicate address"
    ok("passes_client_reject_filter")


def test_repeat_queries_stay_single():
    gw = GatewayServer()
    for rid in (1, 2, 3):
        env = query(gw, rid)
        assert len(env.server_query.servers) == 1, "query %d returned %d" % (rid, len(env.server_query.servers))
    ok("repeat_queries_stay_single")


def test_no_non_loopback_address():
    env = query(GatewayServer())
    blob = env.SerializeToString()
    for e in env.server_query.servers:
        host, _, port = e.server_address.rpartition(":")
        assert _is_loopback_host(host), "non-loopback server_address %r" % e.server_address
        assert port == "7777"
    for ip in re.findall(rb"\b\d{1,3}(?:\.\d{1,3}){3}\b", blob):
        assert ipaddress.ip_address(ip.decode()).is_loopback, "non-loopback IP in response"
    assert CONFIG.host == "127.0.0.1", "gateway must bind loopback"
    ok("no_non_loopback_address")


def test_wirelog_counts_one_and_no_secrets():
    class FakeWS:
        def __init__(self):
            self.sent = []

        async def send(self, data):
            self.sent.append(data)

    with tempfile.TemporaryDirectory() as d:
        cfg = GatewayConfig(log_dir=Path(d), verbose=False)
        gw = GatewayServer(cfg)
        ws = FakeWS()
        env = query(gw)
        asyncio.run(gw._send(ws, env))
        assert len(ws.sent) == 1
        text = "".join(p.read_text(encoding="utf-8") for p in Path(d).rglob("*") if p.is_file())
        lines = [json.loads(l) for l in text.splitlines() if l.strip()]
        assert any(l.get("servers") == 1 for l in lines), "wire log should record servers=1"
        assert cfg.token not in text, "auth token leaked into wire log"
        assert cfg.encryption_token.hex() not in text, "encryption token leaked into wire log"
    ok("wirelog_counts_one_and_no_secrets")


TESTS = [test_exactly_one_local_entry, test_passes_client_reject_filter,
         test_repeat_queries_stay_single, test_no_non_loopback_address,
         test_wirelog_counts_one_and_no_secrets]

if __name__ == "__main__":
    for t in TESTS:
        try:
            t()
        except Exception as ex:  # noqa: BLE001
            results["fail"] += 1
            print("FAIL %s: %s: %s" % (t.__name__, type(ex).__name__, ex))
    print("\n%d pass, %d fail" % (results["pass"], results["fail"]))
    print("RESULT: " + ("FAIL" if results["fail"] else "PASS"))
    sys.exit(1 if results["fail"] else 0)
