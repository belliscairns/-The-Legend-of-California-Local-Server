"""Login authority (M2): the server side of the login queue.

In the real system the DS authenticates to the gateway, registers, subscribes to
its login channel, and answers each LoginRequestMessage with a LoginReady that
carries the 32-byte encryption token the client then uses on UDP. Here the DS
connects to the LOCAL gateway as a server and does the same, all on loopback.

Fully implementable from the recovered protos (pubsub.proto LoginReady). The
token is ours to mint; whether the client must use it to derive a UDP
encryption key, or whether encryption can be skipped (net.AllowEncryption), is
the open question tracked in JOIN_AND_ENTITYSYNC.md -- if encryption is
required, the token->key derivation is a further capture-dependent unknown.

Confidence: HIGH for the queue relay; MEDIUM for how the token is consumed.
"""
from __future__ import annotations

import logging
import os

import websockets

import altaproto  # noqa: F401
import transport_pb2 as tp
import common_pb2

log = logging.getLogger("ds.login")

GATEWAY_URL = "ws://127.0.0.1:5100/ws-proto"
SERVER_ID = "local-0001"
TOKEN_BYTES = 32


class LoginAuthority:
    def __init__(self, gateway_url: str = GATEWAY_URL, server_id: str = SERVER_ID):
        self.gateway_url = gateway_url
        self.server_id = server_id

    async def run(self) -> None:
        async with websockets.connect(self.gateway_url) as ws:
            await self._auth(ws)
            await self._subscribe(ws, f"login:{self.server_id}")
            log.info("login authority up; awaiting login requests on login:%s", self.server_id)
            async for data in ws:
                env = tp.ServerEnvelope()
                env.ParseFromString(data)
                if env.WhichOneof("payload") == "pubsub_event":
                    await self._on_event(ws, env.pubsub_event)

    async def _auth(self, ws) -> None:
        env = tp.ClientEnvelope(protocol_version=1, request_id=1)
        env.auth.registered_server.registration_id = self.server_id
        env.auth.registered_server.secret = "local"
        await ws.send(env.SerializeToString())
        resp = tp.ServerEnvelope(); resp.ParseFromString(await ws.recv())
        log.info("gateway auth: %s", resp.WhichOneof("payload"))

    async def _subscribe(self, ws, channel: str) -> None:
        env = tp.ClientEnvelope(protocol_version=1, request_id=2)
        env.pubsub_subscribe.channel = channel
        await ws.send(env.SerializeToString())
        await ws.recv()

    async def _on_event(self, ws, event) -> None:
        if event.WhichOneof("payload") != "login_request":
            return
        req = event.login_request
        log.info("[M2] login_request user=%s serial=%d -> LoginReady", req.user_id, req.request_serial)
        out = tp.ClientEnvelope(protocol_version=1, request_id=0)
        pub = out.pubsub_publish
        pub.channel = req.response_channel or f"login-resp:{req.user_id}"
        ready = pub.login_ready
        ready.request_serial = req.request_serial
        ready.encryption_token = os.urandom(TOKEN_BYTES)
        ready.server_id = self.server_id
        await ws.send(out.SerializeToString())
