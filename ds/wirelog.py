"""Server-side wire log: one JSON object per line for every datagram the local
DS receives (rx) or sends (tx).

File:   alta-local-server/logs/wire-<YYYYMMDD-HHMMSS>.jsonl  (created on first record;
        logs/ gets its own .gitignore so captured traffic is never versioned)
Line:   {"ts": epoch_ms, "dir": "rx"|"tx", "peer": "127.0.0.1:<port>", "length": N,
         "hex": "<lowercase hex>", "decoded": {...}}

Levels (constructor arg, --log-level flag, or env ALTA_WIRELOG):
  off    nothing is written
  basic  hex capped at the first 256 bytes, then "..."   (default)
  full   full hex

Decoding reuses the existing codecs (handshake.Handshake.parse, packet.PacketCodec
.unwrap_packet with update_state=False, bunch.decode_bunches, control ids); it never
changes server state. Secrets: Hello EncryptionToken, the Login URL (which can carry
?EncryptionToken=) and UniqueNetId bytes are written as "<redacted len=N>", and the
hex of any datagram that carries them is replaced by "<redacted len=N>" too. Peer
addresses other than loopback are written as "<redacted-ip>:<port>".

Scope: loopback only, owner's own client. This module opens no sockets.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from .unreal.bitio import BitReader
from .unreal.handshake import Handshake
from .unreal.packet import PacketCodec, PacketFraming, PacketError
from .unreal import bunch as bunch_mod
from .unreal import control
from . import switches

LEVELS = ("off", "basic", "full")
DEFAULT_LEVEL = "basic"
ENV_LEVEL = "ALTA_WIRELOG"
HEX_CAP_BYTES = 256
LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOOPBACK = {"127.0.0.1", "::1", "localhost"}

NMT_NAMES = {v: k for k, v in vars(control).items()
             if k.startswith("NMT_") and isinstance(v, int)}


def resolve_level(level: str | None = None) -> str:
    lv = (level or switches.text(ENV_LEVEL) or DEFAULT_LEVEL).strip().lower()
    if lv not in LEVELS:
        raise ValueError(f"wire log level must be one of {LEVELS}, got {lv!r}")
    return lv


def redacted(n: int) -> str:
    return f"<redacted len={n}>"


def format_peer(addr) -> str:
    if not addr:
        return "?"
    ip, port = str(addr[0]), addr[1] if len(addr) > 1 else 0
    if ip not in LOOPBACK:
        ip = "<redacted-ip>"
    return f"{ip}:{port}"


# --------------------------------------------------------------------- decoding
def _decode_control(payload: bytes, bits: int) -> tuple[dict, bool]:
    """Decode one control-channel payload. Returns (info, carries_secret)."""
    info: dict = {}
    secret = False
    if bits < 8:
        return info, secret
    nmt = payload[0]
    info["nmt"] = nmt
    info["nmt_name"] = NMT_NAMES.get(nmt, f"#{nmt}")
    try:
        mtype, msg = control.parse_control_message(BitReader(payload, bits))
    except Exception as ex:  # noqa: BLE001 - logging must never break the server
        info["parse_error"] = type(ex).__name__
        # Hello/Login bodies may hold secrets even if they fail to parse
        return info, nmt in (control.NMT_Hello, control.NMT_Login)
    if mtype == control.NMT_Hello and msg is not None:
        info["network_version"] = msg.network_version
        info["network_features"] = msg.network_features
        tok = msg.encryption_token or ""
        info["encryption_token"] = redacted(len(tok))
        secret = bool(tok)
    elif mtype == control.NMT_Login and msg is not None:
        info["client_response_len"] = len(msg.client_response or "")
        info["request_url"] = redacted(len(msg.request_url or ""))
        uid = msg.unique_net_id
        info["unique_net_id"] = None if uid is None else {
            "type": uid.type, "id": redacted(len(uid.id or uid.v2_data or b""))}
        info["online_platform_name"] = msg.online_platform_name
        secret = True
    elif mtype == control.NMT_Netspeed and msg is not None:
        info["netspeed"] = msg
    return info, secret


def decode_datagram(data: bytes, direction: str, *, handshake: Handshake | None = None,
                    framing: PacketFraming | None = None,
                    connected: bool | None = None) -> tuple[dict, bool]:
    """Best-effort decode for the log. Returns (decoded, carries_secret).

    direction 'rx' = client->server (decoded as the server sees it); 'tx' =
    server->client (decoded as the client would, so the S->C frame-time byte is
    read). connected=False forces handshake-only decoding."""
    hs = handshake or Handshake()
    decoded: dict = {}
    if connected is not True:
        parsed = hs.parse(data)
        if parsed is not None:
            stage = parsed["stage"]
            decoded = {"kind": "handshake", "stage": stage,
                       "restart": parsed["restart"],
                       "remote_cur_version": parsed["remote_cur_version"],
                       "session_id": parsed["session_id"],
                       "client_id": parsed["client_id"]}
            return decoded, False
        if connected is False:
            return {"kind": "unknown"}, False
    codec = PacketCodec(framing or PacketFraming(), is_server=(direction == "rx"))
    try:
        pkt = codec.unwrap_packet(data, update_state=False)
    except PacketError as ex:
        return {"kind": "unknown", "error": str(ex)}, False
    if pkt.is_handshake:
        return {"kind": "handshake", "stage": "unparsed"}, False
    decoded = {"kind": "packet", "seq": pkt.seq, "ack": pkt.acked_seq,
               "history_words": len(pkt.history), "jitter_ms": pkt.jitter_ms,
               "has_server_frame_time": pkt.has_server_frame_time,
               "payload_bits": pkt.payload_bits, "bunches": []}
    if pkt.frame_time_ms is not None:
        decoded["frame_time_ms"] = pkt.frame_time_ms
    secret = False
    try:
        bunches = bunch_mod.decode_bunches(BitReader(pkt.payload, pkt.payload_bits))
    except Exception as ex:  # noqa: BLE001
        decoded["bunch_error"] = type(ex).__name__
        return decoded, False
    for channel, payload, bits in bunches:
        b = {"channel": channel, "payload_bits": bits}
        if channel == bunch_mod.CONTROL_CHANNEL_INDEX:
            info, s = _decode_control(payload, bits)
            b.update(info)
            secret = secret or s
        decoded["bunches"].append(b)
    nmts = [b["nmt"] for b in decoded["bunches"] if "nmt" in b]
    if nmts:
        decoded["nmt"] = nmts[0] if len(nmts) == 1 else nmts
    return decoded, secret


# --------------------------------------------------------------------- the log
class WireLog:
    """Thread-safe JSONL wire log. record() never raises into the caller."""

    def __init__(self, level: str | None = None, *, log_dir: Path | str | None = None,
                 path: Path | str | None = None, handshake: Handshake | None = None,
                 framing: PacketFraming | None = None):
        self.level = resolve_level(level)
        self.log_dir = Path(log_dir) if log_dir else LOG_DIR
        self.path = Path(path) if path else self.log_dir / time.strftime(
            "wire-%Y%m%d-%H%M%S.jsonl")
        self.handshake = handshake or Handshake()
        self.framing = framing
        self._lock = threading.Lock()
        self._fh = None
        self.count = 0

    @property
    def enabled(self) -> bool:
        return self.level != "off"

    def _open(self):
        if self._fh is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            gi = self.path.parent / ".gitignore"
            if not gi.exists():
                gi.write_text("# captured wire traffic: never version\n*\n", encoding="utf-8")
            self._fh = self.path.open("a", encoding="utf-8")
        return self._fh

    def _hex(self, data: bytes) -> str:
        if self.level == "full" or len(data) <= HEX_CAP_BYTES:
            return data.hex()
        return data[:HEX_CAP_BYTES].hex() + "..."

    def record(self, direction: str, addr, data: bytes, *, connected: bool | None = None,
               decoded: dict | None = None) -> dict | None:
        """Append one line. Returns the dict written (None when off or on error)."""
        if not self.enabled:
            return None
        try:
            secret = False
            if decoded is None:
                decoded, secret = decode_datagram(
                    data, direction, handshake=self.handshake, framing=self.framing,
                    connected=connected)
            entry = {
                "ts": int(time.time() * 1000),
                "dir": direction,
                "peer": format_peer(addr),
                "length": len(data),
                "hex": redacted(len(data)) if secret else self._hex(data),
                "decoded": decoded,
            }
            line = json.dumps(entry, separators=(",", ":"), default=str)
            with self._lock:
                fh = self._open()
                fh.write(line + "\n")
                fh.flush()
                self.count += 1
            return entry
        except Exception:  # noqa: BLE001 - logging must never break the server
            return None

    def close(self) -> None:
        with self._lock:
            if self._fh is not None:
                self._fh.close()
                self._fh = None
