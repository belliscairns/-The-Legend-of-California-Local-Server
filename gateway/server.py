"""Local ws-proto gateway for the Alta client.

Implements the minimum client-facing surface reconstructed in
emulator_out/server_build/ (SERVER_BROWSER_PLAN.md s3): a WebSocket endpoint at
/ws-proto speaking length-agnostic binary ClientEnvelope/ServerEnvelope
protobuf frames, with request_id echoed.

Scope: LOCAL / loopback only, for the owner's own copy (personal preservation).
This talks only to a client the user runs on their own machine; it contacts no
live host.

Milestones (see README.md):
  M0  client reaches this gateway, gets auth_ack, local server shows in browser
  M1+ join handoff (login queue -> LoginReady token) relayed to a local DS
The world-state / gameplay stream is NOT here -- that is the DS (Phase 2 wall).
"""
from __future__ import annotations

import asyncio
import datetime as _dt
import json
import logging
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import Optional

import websockets

import altaproto  # noqa: F401  (puts generated modules on sys.path)
import transport_pb2 as tp
import auth_pb2
import server_browser_pb2 as sb
import cloud_save_pb2 as cs
import common_pb2
import pubsub_pb2 as ps

from .config import CONFIG, GatewayConfig

log = logging.getLogger("gateway")


# Message cases whose payload carries a credential. The wire log never writes
# payload contents for any case; this set only adds a "redacted" marker.
_SECRET_CASES = {"auth", "auth_ack"}


class WireLog:
    """Append-only JSONL log of every gateway WS message:
    {"ts", "dir": "recv"|"send", "case", "len", "request_id", "peer"}.
    Contents are never logged (no tokens, ids or addresses). One file per UTC
    day: logs/gateway-YYYY-MM-DD.jsonl."""

    def __init__(self, log_dir) -> None:
        self.log_dir = log_dir

    def write(self, direction: str, case: str | None, length: int,
              request_id=None, peer: int | None = None, **extra) -> None:
        now = _dt.datetime.now(_dt.timezone.utc)
        rec = {"ts": now.isoformat(timespec="milliseconds"), "dir": direction,
               "case": case, "len": length, "request_id": request_id, "peer": peer}
        if case in _SECRET_CASES:
            rec["redacted"] = True
        rec.update(extra)
        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            path = self.log_dir / f"gateway-{now.date().isoformat()}.jsonl"
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
        except OSError as ex:  # logging must never break the gateway
            log.warning("wire log write failed: %s", ex)


class GatewayServer:
    def __init__(self, cfg: GatewayConfig = CONFIG):
        self.cfg = cfg
        # channel -> set of websockets subscribed (pub/sub login-queue relay)
        self.subs: dict[str, set] = defaultdict(set)
        self.wire = WireLog(cfg.log_dir)

    # -- framing ---------------------------------------------------------
    @staticmethod
    def _reply(req: tp.ClientEnvelope) -> tp.ServerEnvelope:
        out = tp.ServerEnvelope()
        out.protocol_version = CONFIG.protocol_version
        if req.HasField("request_id"):
            out.request_id = req.request_id
        return out

    async def _send(self, ws, env: tp.ServerEnvelope) -> None:
        data = env.SerializeToString()
        extra = {}
        if env.WhichOneof("payload") == "server_query":
            extra["servers"] = len(env.server_query.servers)
        self.wire.write("send", env.WhichOneof("payload"), len(data),
                        env.request_id if env.HasField("request_id") else None,
                        id(ws), **extra)
        await ws.send(data)

    # -- handlers --------------------------------------------------------
    def _auth_ack(self, env: tp.ServerEnvelope, req: tp.ClientEnvelope) -> None:
        a = env.auth_ack
        a.token = self.cfg.token
        # expires_in_seconds = 0 is tolerated: the client logs "auth_ack missing
        # expiresIn, token refresh disabled" (0xcf09ac0) and simply turns refresh
        # off. A local gateway has no refresh service, so 0 is correct.
        a.expires_in_seconds = 0
        a.connection_type = common_pb2.CONNECTION_TYPE_PROTO_USER_GAME_CLIENT
        # namespace: echo whatever credential variant the client sent, else default
        cred = req.auth.WhichOneof("credential") if req.HasField("auth") else None
        req_ns = ""
        if cred in ("client", "server"):
            req_ns = getattr(req.auth, cred).namespace
        a.namespace = req_ns or self.cfg.namespace
        a.session_id = self.cfg.session_id
        # Echo the configured EOS deployment id. The client FATAL-rejects a mismatch
        # (RVA 0x53891D0; "Gateway did not confirm the requested EOS deployment."
        # 0xcf09be0). This is a local string match, not an Epic check; the value
        # must equal the client's AltaOnlineConfig EOSDeploymentId (see config.py).
        a.eos_deployment_id = self.cfg.eos_deployment_id
        a.fleet_config.revision = 1       # empty config at revision 1
        a.text_filter.revision = 1        # empty filter at revision 1

    def _login_ready_event(self, req_msg) -> tp.ServerEnvelope:
        """Build the pubsub_event{login_ready} the client waits for after it
        publishes a login_request. Local login-queue stub: no real queue, so we
        answer immediately with LoginReady on the request's response_channel.
        request_serial is echoed; encryption_token is the configured 32 bytes;
        server_id is the advertised server (the client falls back to the
        requested id if this is empty, 0xd7c3450)."""
        evt = tp.ServerEnvelope()
        evt.protocol_version = self.cfg.protocol_version
        e = evt.pubsub_event
        e.channel = req_msg.response_channel
        lr = e.login_ready
        lr.request_serial = req_msg.request_serial
        lr.encryption_token = self.cfg.encryption_token   # 32 bytes; never logged
        lr.server_id = self.cfg.advertise.server_id
        return evt

    def _server_query(self, env: tp.ServerEnvelope, req: tp.ClientEnvelope) -> None:
        e = self.cfg.advertise
        entry = env.server_query.servers.add()
        entry.server_id = e.server_id
        entry.server_name = e.server_name
        entry.map_name = e.map_name
        entry.server_address = e.server_address
        entry.epoch_id_hex = e.epoch_id_hex
        entry.version_hash = e.version_hash
        entry.player_count = e.player_count
        entry.max_players = e.max_players
        entry.is_official = e.is_official
        entry.server_qos_json = e.server_qos_json
        entry.is_full = e.is_full
        entry.recommended = e.recommended
        entry.capabilities.voice_chat = e.voice_chat
        entry.capabilities.SetInParent()      # message present even when all-default

    def _cloudsave_load(self, env: tp.ServerEnvelope) -> None:
        env.cloudsave_load.found = False

    async def _pubsub_publish(self, ws, req: tp.ClientEnvelope) -> None:
        """Relay a publish to everyone subscribed to the channel, as a
        PubSubEvent. This is the transport for the login queue; the DS and the
        client meet on channels like login:<ServerId>."""
        pub = req.pubsub_publish
        evt = tp.ServerEnvelope()
        evt.protocol_version = self.cfg.protocol_version
        e = evt.pubsub_event
        e.channel = pub.channel
        which = pub.WhichOneof("payload")
        if which:
            getattr(e, which).CopyFrom(getattr(pub, which)) if not isinstance(
                getattr(pub, which), str
            ) else setattr(e, which, getattr(pub, which))
        for peer in list(self.subs.get(pub.channel, ())):
            try:
                data = evt.SerializeToString()
                self.wire.write("send", "pubsub_event", len(data), None, id(peer))
                await peer.send(data)
            except Exception:
                self.subs[pub.channel].discard(peer)

        # Local login-queue stub: when the client publishes a login_request, there
        # is no separate queue service, so the gateway answers with LoginReady on
        # the request's response_channel (the channel the client is subscribed to).
        if which == "login_request":
            evt2 = self._login_ready_event(pub.login_request)
            resp_chan = pub.login_request.response_channel
            for peer in list(self.subs.get(resp_chan, ())):
                try:
                    data = evt2.SerializeToString()
                    # contents (incl. the 32-byte token) are never written
                    self.wire.write("send", "pubsub_event", len(data), None,
                                    id(peer), event="login_ready")
                    await peer.send(data)
                except Exception:
                    self.subs[resp_chan].discard(peer)

    # -- dispatch --------------------------------------------------------
    async def dispatch(self, ws, req: tp.ClientEnvelope) -> Optional[tp.ServerEnvelope]:
        kind = req.WhichOneof("payload")
        if self.cfg.verbose:
            log.info("recv %s (request_id=%s)", kind,
                     req.request_id if req.HasField("request_id") else None)

        if kind == "auth":
            env = self._reply(req); self._auth_ack(env, req); return env
        if kind == "server_query":
            env = self._reply(req); self._server_query(env, req); return env
        if kind == "cloudsave_load":
            env = self._reply(req); self._cloudsave_load(env); return env

        # empty acks the client expects for its housekeeping messages
        if kind == "fleet_config_applied":
            env = self._reply(req); env.fleet_config_applied.SetInParent(); return env
        if kind == "connection_heartbeat":
            env = self._reply(req); env.connection_heartbeat.SetInParent(); return env
        if kind == "text_filter_applied":
            env = self._reply(req); env.text_filter_applied.SetInParent(); return env

        # pub/sub login-queue relay (M1+)
        if kind == "pubsub_subscribe":
            self.subs[req.pubsub_subscribe.channel].add(ws)
            env = self._reply(req); env.success.SetInParent(); return env
        if kind == "pubsub_unsubscribe":
            self.subs[req.pubsub_unsubscribe.channel].discard(ws)
            env = self._reply(req); env.success.SetInParent(); return env
        if kind == "pubsub_publish":
            await self._pubsub_publish(ws, req)
            env = self._reply(req); env.success.SetInParent(); return env

        # everything else: generic success so the client keeps going
        env = self._reply(req); env.success.SetInParent(); return env

    # -- connection loop -------------------------------------------------
    async def handle(self, ws) -> None:
        path = getattr(getattr(ws, "request", None), "path", self.cfg.path)
        log.info("client connected on %s", path)
        self.wire.write("open", None, 0, None, id(ws), path=path)
        try:
            async for data in ws:
                if isinstance(data, str):
                    self.wire.write("recv", "text_frame", len(data), None, id(ws))
                    log.warning("ignoring text frame"); continue
                req = tp.ClientEnvelope()
                try:
                    req.ParseFromString(data)
                except Exception as ex:  # malformed frame
                    self.wire.write("recv", "malformed", len(data), None, id(ws))
                    log.warning("bad envelope: %s", ex); continue
                self.wire.write("recv", req.WhichOneof("payload"), len(data),
                                req.request_id if req.HasField("request_id") else None,
                                id(ws))
                resp = await self.dispatch(ws, req)
                if resp is not None:
                    await self._send(ws, resp)
        except websockets.ConnectionClosed:
            pass
        finally:
            for subs in self.subs.values():
                subs.discard(ws)
            log.info("client disconnected")
            self.wire.write("close", None, 0, None, id(ws))

    @asynccontextmanager
    async def listening(self):
        """Enter only after the local gateway has successfully bound its socket."""
        logging.basicConfig(level=logging.INFO,
                            format="%(asctime)s %(name)s %(message)s")
        log.info("wire log -> %s", self.cfg.log_dir)
        log.info("advertising server %r at %s (version_hash=%d)",
                 self.cfg.advertise.server_name,
                 self.cfg.advertise.server_address,
                 self.cfg.advertise.version_hash)
        async with websockets.serve(self.handle, self.cfg.host, self.cfg.port):
            log.info("ws-proto gateway on ws://%s:%d%s",
                     self.cfg.host, self.cfg.port, self.cfg.path)
            yield

    async def serve_forever(self) -> None:
        async with self.listening():
            await asyncio.Future()  # run until cancelled


def main() -> None:
    try:
        asyncio.run(GatewayServer().serve_forever())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
