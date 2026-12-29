"""Gateway auth / auth_ack + LoginReady gate tests (workstream cc-4).

Standalone, repo venv, no pytest required:
    alta-local-server/.venv/Scripts/python.exe tests/test_auth_gate.py
(also importable under pytest). Loopback/offline only -- drives the dispatcher
in-process, opens no socket and contacts no host.

Covers:
  1. auth (ClientEnvelope.auth, case 10) -> auth_ack ECHOES the configured
     EOSDeploymentId (client FATAL-rejects a mismatch @0x53891D0) and carries the
     expected fields; expires_in_seconds == 0 (refresh disabled, 0xcf09ac0).
  2. login path: pubsub_publish{login_request} -> pubsub_event{login_ready} with a
     32-byte encryption_token and a non-empty server_id, request_serial echoed.
  3. no token / secret string is ever written to the wire log or the logger.
"""
import asyncio
import io
import logging
import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import altaproto  # noqa: F401
import transport_pb2 as tp
import common_pb2
from gateway.config import GatewayConfig
from gateway.server import GatewayServer

# A distinctive client-sent credential we must never see echoed into any log.
CLIENT_TOKEN = "CLIENT-SECRET-TOKEN-DO-NOT-LOG-abc123"


def _run(coro):
    return asyncio.run(coro)


class FakeWS:
    """Minimal stand-in for a websocket: records sent frames, hashable so it can
    live in the gateway's subscription sets."""
    def __init__(self):
        self.sent: list[bytes] = []

    async def send(self, data):
        self.sent.append(data)


def _server_with_temp_logs():
    tmp = Path(tempfile.mkdtemp(prefix="authgate-"))
    cfg = replace(GatewayConfig(), log_dir=tmp, verbose=True)
    return GatewayServer(cfg), cfg, tmp


# -- 1. auth_ack echoes the configured EOS deployment id --------------------
def test_auth_ack_echoes_deployment_and_fields():
    gw, cfg, _ = _server_with_temp_logs()
    req = tp.ClientEnvelope(protocol_version=1, request_id=11)
    req.auth.client.id = "player-1"
    req.auth.client.namespace = "alta"
    req.auth.client.token = CLIENT_TOKEN
    env = _run(gw.dispatch(None, req))

    assert env.WhichOneof("payload") == "auth_ack"
    assert env.request_id == 11
    a = env.auth_ack
    assert a.eos_deployment_id == cfg.eos_deployment_id, \
        "auth_ack must echo the configured EOSDeploymentId (client FATAL on mismatch)"
    assert a.eos_deployment_id != "", "deployment id must not be empty"
    assert a.connection_type == common_pb2.CONNECTION_TYPE_PROTO_USER_GAME_CLIENT
    assert a.namespace == "alta"
    assert a.session_id == cfg.session_id
    assert a.token == cfg.token
    assert a.expires_in_seconds == 0, "0 => token refresh disabled (0xcf09ac0)"
    print("ok: auth_ack echoes deployment id + fields")


def test_auth_ack_namespace_falls_back_to_default():
    gw, cfg, _ = _server_with_temp_logs()
    req = tp.ClientEnvelope(protocol_version=1, request_id=12)
    req.auth.client.id = "player-2"          # no namespace sent
    env = _run(gw.dispatch(None, req))
    assert env.auth_ack.namespace == cfg.namespace
    print("ok: auth_ack namespace falls back to config default")


# -- 2. login path yields LoginReady with a 32-byte token -------------------
def test_login_ready_has_32byte_token_and_server_id():
    gw, cfg, _ = _server_with_temp_logs()
    resp_chan = "resp:player-1"

    async def scenario():
        client = FakeWS()
        # client subscribes to its response channel
        sub = tp.ClientEnvelope(request_id=1)
        sub.pubsub_subscribe.channel = resp_chan
        await gw.dispatch(client, sub)
        # client publishes a login_request on the login:<ServerId> channel
        pub = tp.ClientEnvelope(request_id=2)
        pub.pubsub_publish.channel = f"login:{cfg.advertise.server_id}"
        lr = pub.pubsub_publish.login_request
        lr.user_id = "player-1"
        lr.request_serial = 4242
        lr.response_channel = resp_chan
        await gw.dispatch(client, pub)
        return client

    client = _run(scenario())
    # the gateway should have pushed exactly one pubsub_event{login_ready}
    events = []
    for frame in client.sent:
        ev = tp.ServerEnvelope()
        ev.ParseFromString(frame)
        if ev.WhichOneof("payload") == "pubsub_event" and \
           ev.pubsub_event.WhichOneof("payload") == "login_ready":
            events.append(ev.pubsub_event.login_ready)
    assert len(events) == 1, f"expected 1 login_ready, got {len(events)}"
    ready = events[0]
    assert len(ready.encryption_token) == 32, \
        f"encryption_token must be 32 bytes, got {len(ready.encryption_token)}"
    assert ready.server_id != "", "server_id must be non-empty"
    assert ready.request_serial == 4242, "request_serial must be echoed"
    print("ok: login_ready carries 32-byte token + server_id, serial echoed")


# -- 3. no token / secret ever reaches the log ------------------------------
def test_no_secret_is_logged():
    gw, cfg, tmp = _server_with_temp_logs()

    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    gwlog = logging.getLogger("gateway")
    prev_level = gwlog.level
    gwlog.setLevel(logging.DEBUG)
    gwlog.addHandler(handler)
    try:
        async def scenario():
            client = FakeWS()
            # auth (carries the client secret token)
            auth = tp.ClientEnvelope(request_id=1)
            auth.auth.client.id = "player-1"
            auth.auth.client.token = CLIENT_TOKEN
            env = await gw.dispatch(client, auth)
            gw.wire.write("send", env.WhichOneof("payload"),
                          len(env.SerializeToString()),
                          env.request_id, id(client))
            # login -> login_ready (carries the 32-byte encryption token)
            sub = tp.ClientEnvelope(request_id=2)
            sub.pubsub_subscribe.channel = "resp:player-1"
            await gw.dispatch(client, sub)
            pub = tp.ClientEnvelope(request_id=3)
            pub.pubsub_publish.channel = f"login:{cfg.advertise.server_id}"
            m = pub.pubsub_publish.login_request
            m.user_id = "player-1"; m.request_serial = 7; m.response_channel = "resp:player-1"
            await gw.dispatch(client, pub)
        _run(scenario())
    finally:
        gwlog.removeHandler(handler)
        gwlog.setLevel(prev_level)

    log_text = buf.getvalue()
    # gather every wire-log file written
    wire_text = ""
    for p in tmp.glob("gateway-*.jsonl"):
        wire_text += p.read_text(encoding="utf-8")

    enc_hex = cfg.encryption_token.hex()
    for blob, name in ((log_text, "logger"), (wire_text, "wire log")):
        assert CLIENT_TOKEN not in blob, f"client token leaked into {name}"
        assert cfg.token not in blob, f"gateway token leaked into {name}"
        assert enc_hex not in blob, f"encryption token leaked into {name}"
    # sanity: the wire log DID record the secret-bearing reply (metadata only),
    # marked redacted -- proving contents are tracked but never written.
    assert '"auth_ack"' in wire_text and '"redacted": true' in wire_text, \
        "wire log should record auth_ack as a redacted entry"
    print("ok: no token/secret string reaches logger or wire log")


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
    print(f"\nall {len(tests)} auth-gate tests passed")


if __name__ == "__main__":
    main()
