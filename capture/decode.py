"""Capture decoder -- turns a recorded session into the wire spec.

Reads the capture files written by the DS listener (`python -m ds --save`),
whose record format is:  [8B ts_ns LE][2B src_port LE][4B len LE][payload...].

This is the instrument for every capture-gated unknown. It now walks each
connection packet through the recovered layers (NETCODE_SPEC):

    prefix: SessionID(2b) ClientID(3b) bHandshakePacket(1b)
    -> handshake packet  : dump the v4 fields (HANDSHAKE_FRAMING)
    -> connection packet : 0x00 AESGCM marker, FNetPacketNotify header
                           (Seq/Ack/history), packet-info (jitter/frametime),
                           then the bunches (BUNCH_FRAMING) and, on channel 0,
                           the NMT control messages (CONTROL_SPEC).

It never prints token/credential bytes: any FString that looks like a token is
redacted to its length only.

Usage:
  python -m capture.decode <file.capture>            # summary + hex of each pkt
  python -m capture.decode <file.capture> --bits N   # show first N bits LSB-first
  python -m capture.decode <file.capture> --classify # full per-layer field dump
  python -m capture.decode <file.capture> --classify --ws
        # records are ws-proto gateway frames (src_port 5100 = S->C): auth /
        # auth_ack / pubsub LoginReady are summarised with tokens redacted
"""
from __future__ import annotations

import argparse
import re
import struct
import sys
from pathlib import Path
from typing import Iterator

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds.unreal.bitio import BitReader
from ds.unreal.handshake import Handshake

REC_HEADER = struct.Struct("<QHI")  # ts_ns, src_port, length

# Ports: the DS listens on 7777, so a record whose src_port == 7777 is
# server->client; anything else is client->server. The listener records the
# source port, so this is a heuristic the caller can override.
DS_PORT = 7777
GATEWAY_PORT = 5100

# ---------------------------------------------------------------- redaction
_TOKENISH = re.compile(r"^(eyJ[\w-]+\.[\w-]+\.[\w-]*|[A-Za-z0-9+/=_-]{24,}|[0-9a-fA-F]{16,})$")


def redact_str(s: str) -> str:
    """Token/JWT/hex-id looking strings -> length only. Short plain words pass."""
    if s and _TOKENISH.match(s):
        return f"<REDACTED len={len(s)}>"
    return s


def redact_bytes(b: bytes) -> str:
    return f"<REDACTED {len(b)}B>" if b else "<empty>"


def _strip_url_secrets(url: str) -> str:
    return re.sub(r"(EncryptionToken|Token|Password|Key)=([^?&]*)", r"\1=<REDACTED>", url, flags=re.I)


def read_capture(path: Path) -> Iterator[tuple[int, int, bytes]]:
    raw = path.read_bytes()
    off = 0
    while off + REC_HEADER.size <= len(raw):
        ts, port, length = REC_HEADER.unpack_from(raw, off)
        off += REC_HEADER.size
        payload = raw[off:off + length]
        off += length
        if len(payload) < length:
            break
        yield ts, port, payload


def bits_preview(data: bytes, nbits: int) -> str:
    r = BitReader(data)
    out = []
    for _ in range(min(nbits, len(data) * 8)):
        out.append(str(r.read_bit()))
    return "".join(out)


def classify_packet(payload: bytes, is_server_to_client: bool) -> list[str]:
    """Walk one datagram through the layers and return a list of field lines.
    Never raises on a short/odd packet -- it reports where it stopped."""
    lines: list[str] = []
    try:
        r = BitReader(payload)
        sid = r.read_bits(2)
        cid = r.read_bits(3)
        hs_bit = r.read_bit()
        lines.append(f"prefix: SessionID={sid} ClientID={cid} bHandshakePacket={hs_bit}")
    except Exception as ex:  # noqa: BLE001
        return [f"prefix: unreadable ({ex})"]

    if hs_bit == 1:
        parsed = Handshake().parse(payload)
        if parsed:
            lines.append(f"handshake stage={parsed['stage']} restart={parsed.get('restart')} "
                         f"secret_id={parsed.get('secret_id')} ts={parsed.get('timestamp'):.3f} "
                         f"cookie[0:4]={parsed['cookie'][:4].hex()}")
            for k in ("remote_min_version", "remote_cur_version", "session_id", "client_id",
                      "remote_network_version", "remote_network_features"):
                if k in parsed:
                    lines.append(f"  {k}={parsed[k]}")
        else:
            lines.append("handshake: bit set but parse() returned None")
        return lines

    # AESGCM marker byte (PACKET_FRAMING: always present, 0x00 = plaintext).
    try:
        marker = r.read_bits(8)
        if marker == 0:
            lines.append("aesgcm: marker=0x00 (plaintext)")
        else:
            lines.append(f"aesgcm: marker=0x{marker:02x} (ENCRYPTED; payload not decoded, "
                         f"{len(payload)}B ciphertext {redact_bytes(payload)})")
            return lines
    except Exception as ex:  # noqa: BLE001
        lines.append(f"aesgcm: marker unreadable ({ex})")
        return lines

    # connection packet: hand the whole datagram to a stateless PacketCodec.
    try:
        from ds.unreal.packet import PacketCodec, PacketError, PacketFraming
        # stateless: accept whatever SessionID/ClientID the prefix carried
        codec = PacketCodec(PacketFraming(session_id=sid, client_id=cid),
                            is_server=not is_server_to_client)
        pkt = codec.unwrap_packet(payload, update_state=False)
        lines.append(f"packet: seq={pkt.seq} acked_seq={pkt.acked_seq} "
                     f"history_words={len(pkt.history)} jitter_ms={pkt.jitter_ms} "
                     f"payload_bits={pkt.payload_bits}")
    except PacketError as ex:
        lines.append(f"packet: rejected ({ex})")
        return lines
    except Exception as ex:  # noqa: BLE001
        lines.append(f"packet: decode stopped ({ex})")
        return lines

    # bunches
    try:
        from ds.unreal import bunch as bunch_mod
        from ds.unreal import control
        bunches = bunch_mod.decode_bunches(BitReader(pkt.payload, pkt.payload_bits))
    except Exception as ex:  # noqa: BLE001
        lines.append(f"bunch: decode stopped ({ex})")
        return lines

    for ch, cbytes, cbits in bunches:
        lines.append(f"bunch: channel={ch} payload_bits={cbits}")
        if ch == bunch_mod.CONTROL_CHANNEL_INDEX and cbits >= 8:
            try:
                mtype, msg = control.parse_control_message(BitReader(cbytes, cbits))
                lines.append(f"  control NMT={mtype} {_redact(msg)}")
            except Exception as ex:  # noqa: BLE001
                lines.append(f"  control parse stopped ({ex})")
        elif ch == 3:
            lines.append("  AltaNetwork(ch3) EntitySync stream -- hand to producer decode "
                         "(bucket payloads capture-gated)")
    return lines


def _redact(msg) -> str:
    """Stringify a parsed control message without leaking token/url bytes.
    The dataclasses set repr=False on token/url fields; we add the safe parts."""
    if msg is None:
        return ""
    if isinstance(msg, int):
        return str(msg)
    out = repr(msg)
    if hasattr(msg, "encryption_token"):
        out += f" encryption_token={redact_str(msg.encryption_token) if msg.encryption_token else '<empty>'}"
    if hasattr(msg, "request_url"):
        out += f" url={_strip_url_secrets(msg.request_url)}"
    return out


# ---------------------------------------------------------------- gateway frames
def classify_gateway_frame(data: bytes, is_server_to_client: bool) -> list[str]:
    """Summarise one ws-proto binary frame (ClientEnvelope / ServerEnvelope).
    Credentials (auth token, auth_ack token, LoginReady.encryption_token, ids)
    are reduced to lengths. Never raises."""
    try:
        import altaproto  # noqa: F401
        import transport_pb2 as tp
    except Exception as ex:  # noqa: BLE001
        return [f"gateway: protobuf modules unavailable ({ex})"]
    env = tp.ServerEnvelope() if is_server_to_client else tp.ClientEnvelope()
    try:
        env.ParseFromString(data)
    except Exception as ex:  # noqa: BLE001
        return [f"gateway: not a {'Server' if is_server_to_client else 'Client'}Envelope ({ex})"]
    case = env.WhichOneof("payload")
    rid = env.request_id if env.HasField("request_id") else None
    lines = [f"gateway: {'S->C' if is_server_to_client else 'C->S'} case={case} "
             f"protocol_version={env.protocol_version} request_id={rid}"]
    if case == "auth":
        cred = env.auth.WhichOneof("credential")
        c = getattr(env.auth, cred) if cred else None
        lines.append(f"  auth.{cred}: id={redact_bytes(getattr(c, 'id', '').encode()) if c else '-'} "
                     f"token={redact_bytes(getattr(c, 'token', '').encode()) if c else '-'} "
                     f"namespace={getattr(c, 'namespace', '') if c else ''} "
                     f"version_hash={env.auth.version_hash}")
    elif case == "auth_ack":
        a = env.auth_ack
        lines.append(f"  auth_ack: token={redact_bytes(a.token.encode())} "
                     f"expires_in={a.expires_in_seconds} connection_type={a.connection_type} "
                     f"namespace={a.namespace} eos_deployment_id={redact_bytes(a.eos_deployment_id.encode())} "
                     f"fleet_rev={a.fleet_config.revision} text_filter_rev={a.text_filter.revision}")
    elif case in ("pubsub_event", "pubsub_publish"):
        ev = getattr(env, case)
        which = ev.WhichOneof("payload")
        lines.append(f"  {case}: channel={redact_str(ev.channel)} payload={which}")
        if which == "login_ready":
            lr = ev.login_ready
            lines.append(f"  LoginReady: request_serial={lr.request_serial} "
                         f"encryption_token={redact_bytes(lr.encryption_token)} "
                         f"server_id={redact_str(lr.server_id)}")
    elif case == "server_query":
        if is_server_to_client:
            for e in env.server_query.servers:
                lines.append(f"  server: name={e.server_name} addr={e.server_address} "
                             f"version_hash={e.version_hash} epoch_set={bool(e.epoch_id_hex)}")
        else:
            lines.append(f"  query: max_results={env.server_query.max_results}")
    return lines


def analyze(path: Path, show_bits: int = 0, classify: bool = False, ws: bool = False) -> None:
    hs = Handshake()
    n = 0
    for i, (ts, port, payload) in enumerate(read_capture(path)):
        n += 1
        if ws:
            s2c = (port == GATEWAY_PORT)
            print(f"[{i}] {'S->C' if s2c else 'C->S'} port={port} len={len(payload)} ws-proto")
            for line in classify_gateway_frame(payload, s2c):
                print("     " + line)
            continue
        s2c = (port == DS_PORT)
        parsed = hs.parse(payload)
        kind = "HANDSHAKE/" + parsed["stage"] if parsed else "connection?"
        direction = "S->C" if s2c else "C->S"
        print(f"[{i}] {direction} port={port} len={len(payload)} {kind}")
        print("     hex:", payload[:48].hex(" "), "..." if len(payload) > 48 else "")
        if show_bits:
            print("     bits:", bits_preview(payload, show_bits))
        if classify:
            for line in classify_packet(payload, s2c):
                print("     " + line)
        elif parsed:
            print(f"     -> restart={parsed['restart']} secret_id={parsed['secret_id']} "
                  f"ts={parsed['timestamp']:.3f} cookie[0:4]={parsed['cookie'][:4].hex()}")
    print(f"\n{n} packet(s). Handshake framing used: {hs.framing}")
    if n == 0:
        print("(empty capture)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--bits", type=int, default=0, help="show first N bits of each packet")
    ap.add_argument("--classify", action="store_true", help="full per-layer field dump")
    ap.add_argument("--ws", action="store_true",
                    help="records are ws-proto gateway frames (src_port 5100 = S->C)")
    args = ap.parse_args()
    p = Path(args.file)
    if not p.exists():
        print("no such capture:", p, file=sys.stderr)
        return 1
    analyze(p, args.bits, args.classify, args.ws)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
