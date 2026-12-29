"""Offline smoke test: no socket, just drive the dispatcher and check the
client-facing responses are well-formed. Run:  python -m pytest -q
(or plain:  python tests/test_envelope.py)
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import altaproto  # noqa: F401
import transport_pb2 as tp
import common_pb2
from gateway.server import GatewayServer


def _run(coro):
    return asyncio.run(coro)


def test_auth_ack():
    gw = GatewayServer()
    req = tp.ClientEnvelope(protocol_version=1, request_id=7)
    req.auth.client.id = "player-1"
    req.auth.client.namespace = "alta"
    env = _run(gw.dispatch(None, req))
    assert env.WhichOneof("payload") == "auth_ack"
    assert env.request_id == 7
    assert env.auth_ack.connection_type == common_pb2.CONNECTION_TYPE_PROTO_USER_GAME_CLIENT
    assert env.auth_ack.namespace == "alta"
    print("auth_ack OK")


def test_server_query_passes_filters():
    gw = GatewayServer()
    req = tp.ClientEnvelope(protocol_version=1, request_id=9)
    req.server_query.SetInParent()
    env = _run(gw.dispatch(None, req))
    assert env.WhichOneof("payload") == "server_query"
    servers = env.server_query.servers
    assert len(servers) == 1
    s = servers[0]
    # reject rules from BROWSER_VISIBILITY.md: these must be non-empty, hash 0 passes
    assert s.server_name and s.server_address and s.epoch_id_hex
    assert s.version_hash == 0
    print("server_query entry:", s.server_name, s.server_address)


def test_cloudsave_not_found():
    gw = GatewayServer()
    req = tp.ClientEnvelope(protocol_version=1, request_id=3)
    req.cloudsave_load.key = "profile"
    env = _run(gw.dispatch(None, req))
    assert env.WhichOneof("payload") == "cloudsave_load"
    assert env.cloudsave_load.found is False
    print("cloudsave not-found OK")


if __name__ == "__main__":
    test_auth_ack()
    test_server_query_passes_filters()
    test_cloudsave_not_found()
    print("\nall smoke tests passed")
