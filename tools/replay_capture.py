"""Offline replay harness -- drive the local DS from a saved capture, no game.

Feed a recorded `captures/<run>.rx.capture` (the datagrams the client sent to
127.0.0.1:7777) through the real `ds.server.DSProtocol` using a FAKE transport,
and print what the server would SEND back and what it LOGS -- all without the
game running and without binding any socket.

Record format (little-endian), as written by `ds/listener.py` and `ds/play.py`:

    [8B ts_ns][2B src_port][4B length][length B payload]  ... repeated

Why a cookie override is needed (and honest about it)
-----------------------------------------------------
The handshake cookie is an HMAC over (addr|timestamp) with a per-RUN random
secret (ds/unreal/handshake.py). A capture was made against a different run, so
a fresh server's secret can never reproduce that cookie and the captured
Response would be rejected. To replay past the handshake this tool overrides the
*instance* method `handshake.validate_response` to accept the captured cookie
(the sequence numbers still come from that captured cookie, exactly as the real
client derived them). This is a replay affordance, not a protocol claim; it
edits nothing on disk. Pass --strict to keep the real check (the replay then
stops at the handshake, which is the faithful result for a cross-run capture).

Privacy: this harness writes NO wire log and NO files. Server log lines are
already length-only; printed replies are decoded through capture.decode, which
redacts token/JWT/hex-id strings. A light extra pass hides any long id that
slips through. Loopback only; opens no socket and contacts no host.

Usage:
  python tools/replay_capture.py captures/respond-20261221-004041.rx.capture
  python tools/replay_capture.py <file.rx.capture> --verbose   # one line per record
  python tools/replay_capture.py <file.rx.capture> --strict    # real cookie check
  python tools/replay_capture.py <file.rx.capture> --max 40     # first 40 records
"""
from __future__ import annotations

import argparse
import logging
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from capture.decode import read_capture  # record (ts/port/len/payload) iterator
from ds.server import DSProtocol
from ds.unreal.bitio import BitReader
from ds.unreal.handshake import Handshake
from ds.unreal.packet import PacketCodec, PacketError, PacketFraming
from ds.unreal import bunch as bunch_mod
from ds.unreal import control
from ds.wirelog import NMT_NAMES
from ds.wirelog import WireLog

# Safety net for the printed lines. The decode paths already emit only lengths
# for real secrets (names, session text, net ids, tokens), so this only has to
# catch a raw JWT or a 32+ hex-digit blob (a GUID/token) if one ever slips
# through -- it deliberately does NOT touch public protocol symbols such as RPC
# or class names (letters), which are not secret and must stay readable.
_LONGID = re.compile(r"eyJ[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]*"
                     r"|\b[0-9a-fA-F]{32,}\b")


def hide_ids(text: str) -> str:
    return _LONGID.sub(lambda m: f"<id len={len(m.group(0))}>", text)


class FakeTransport:
    """Stand-in for an asyncio datagram transport: records sendto(), no socket."""

    def __init__(self) -> None:
        self.sent: list[tuple[bytes, tuple]] = []

    def sendto(self, data: bytes, addr=None) -> None:
        self.sent.append((bytes(data), addr))

    def get_extra_info(self, *_a, **_k):
        return None

    def close(self) -> None:
        pass


class _Collector(logging.Handler):
    """Capture ds.* log records as formatted strings."""

    def __init__(self) -> None:
        super().__init__(level=logging.INFO)
        self.lines: list[str] = []
        self.setFormatter(logging.Formatter("%(name)s %(levelname)s %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))


def _summarize_tx(data: bytes, framing: PacketFraming) -> str:
    """One redacted summary of a server->client datagram, decoded with the
    server's OWN framing (so the marker-absent/encryption-off case is not
    mis-read as ciphertext the way a marker-always decoder would)."""
    parsed = Handshake().parse(data)
    if parsed is not None:
        return f"handshake {parsed['stage']}"
    f = PacketFraming(session_id=framing.session_id, client_id=framing.client_id,
                      aesgcm_loaded=framing.aesgcm_loaded)
    codec = PacketCodec(f, is_server=False)
    try:
        pkt = codec.unwrap_packet(data, update_state=False)
    except PacketError as ex:
        return f"packet rejected ({ex})"
    if pkt.is_handshake:
        return "handshake (unparsed)"
    try:
        bunches = bunch_mod.decode_bunches_ex(BitReader(pkt.payload, pkt.payload_bits))
    except Exception as ex:  # noqa: BLE001
        return f"packet seq={pkt.seq} ack={pkt.acked_seq} (bunch decode stopped: {type(ex).__name__})"
    if not bunches:
        return f"packet seq={pkt.seq} ack={pkt.acked_seq} (keep-alive / header only)"
    parts = []
    for b in bunches:
        flags = "".join(k[0] for k in ("open", "close", "reliable") if b[k])
        tag = f"ch{b['channel']}"
        if b["name"]:
            tag += f"/{b['name']}"
        if b["channel"] == bunch_mod.CONTROL_CHANNEL_INDEX and b["bits"] >= 8:
            nmt = b["payload"][0]
            tag += f"/{NMT_NAMES.get(nmt, f'NMT#{nmt}')}"
        parts.append(f"{tag}[{flags} {b['bits']}b]")
    return f"packet seq={pkt.seq} ack={pkt.acked_seq}: " + " ".join(parts)


def _describe_replies(sent: list[tuple[bytes, tuple]], framing: PacketFraming) -> list[str]:
    """One redacted summary line per server->client datagram."""
    return [hide_ids(f"TX {len(data)}B  {_summarize_tx(data, framing)}") for data, _addr in sent]


def replay(path: Path, *, strict: bool = False, verbose: bool = False,
           max_records: int | None = None, out=sys.stdout) -> dict:
    """Replay one capture through a fresh DSProtocol. Returns a stats dict."""
    # A fresh server with a silent (off) wire log so nothing is written to disk.
    proto = DSProtocol(wirelog=WireLog("off"))

    if not strict:
        # Accept the captured handshake cookie (see module docstring). Per-instance
        # override only; handshake.py is not modified.
        proto.handshake.validate_response = lambda addr, parsed: True  # type: ignore[method-assign]

    transport = FakeTransport()
    proto.connection_made(transport)

    collector = _Collector()
    ds_logger = logging.getLogger("ds")
    prev_level = ds_logger.level
    ds_logger.setLevel(logging.INFO)
    ds_logger.addHandler(collector)

    records = 0
    replies = 0
    emitted = 0
    try:
        for i, (_ts, port, payload) in enumerate(read_capture(path)):
            if max_records is not None and i >= max_records:
                break
            records += 1
            addr = ("127.0.0.1", port)
            before_sent = len(transport.sent)
            before_log = len(collector.lines)
            try:
                proto.datagram_received(payload, addr)
            except Exception as ex:  # noqa: BLE001 - a replay must not abort on one packet
                print(hide_ids(f"[{i}] RX {len(payload)}B -> replay error: "
                                f"{type(ex).__name__}: {ex}"), file=out)
                continue
            new_sent = transport.sent[before_sent:]
            new_log = collector.lines[before_log:]
            replies += len(new_sent)
            emitted += len(new_log)
            if new_sent or new_log or verbose:
                print(f"[{i}] RX {len(payload)}B from 127.0.0.1:{port}", file=out)
                for ln in new_log:
                    print("     LOG " + hide_ids(ln), file=out)
                for ln in _describe_replies(new_sent, proto.codec.framing):
                    print("     " + ln, file=out)
    finally:
        ds_logger.removeHandler(collector)
        ds_logger.setLevel(prev_level)

    stats = {
        "records": records,
        "replies": replies,
        "log_lines": emitted,
        "handshake_done": len(proto.hs_done),
        "client_calls": dict(proto.client_calls),
        "actor_channels": len(proto.actor_channels),
    }
    print(file=out)
    print(f"replayed {records} record(s); server sent {replies} datagram(s), "
          f"logged {emitted} line(s).", file=out)
    print(f"connections established: {stats['handshake_done']}; "
          f"actor channels opened: {stats['actor_channels']}.", file=out)
    if stats["client_calls"]:
        print("client calls seen: "
              + ", ".join(f"{k}x{v}" for k, v in stats["client_calls"].items()), file=out)
    if strict and stats["handshake_done"] == 0:
        print("(strict mode: the cross-run cookie was rejected, so the replay "
              "stopped at the handshake -- this is expected; drop --strict to "
              "drive the rest of the join.)", file=out)
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description="replay a saved capture through the local DS (no game)")
    ap.add_argument("capture", help="path to a .capture file (usually a *.rx.capture)")
    ap.add_argument("--strict", action="store_true",
                    help="keep the real per-run cookie check (replay stops at the handshake)")
    ap.add_argument("--verbose", action="store_true", help="print a line for every record")
    ap.add_argument("--max", type=int, default=None, help="replay only the first N records")
    args = ap.parse_args()
    p = Path(args.capture)
    if not p.exists():
        print("no such capture:", p, file=sys.stderr)
        return 1
    if args.max is not None and args.max <= 0:
        print("--max must be positive", file=sys.stderr)
        return 1
    replay(p, strict=args.strict, verbose=args.verbose, max_records=args.max)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
