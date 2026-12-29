"""Local dedicated-server (DS) UDP listener / capture harness.

First building block of M1 (the join handshake) and the capture tool for M3.

This listener does not reply. It binds 127.0.0.1:7777 and records operational
events in logs/listener.log. Each entry includes a local timestamp, source,
length, time since the previous datagram and running byte count. The activity
log is separate from optional wire logs and never contains packet contents.

Scope: loopback only, the owner's own client. No live host is contacted.

Run:  python -m ds            (add --save to record packets to captures/;
                              --log-level off|basic|full for the JSONL wire log,
                              default env ALTA_WIRELOG or basic -> logs/wire-*.jsonl)
"""
from __future__ import annotations

import argparse
import asyncio
import logging
from logging.handlers import RotatingFileHandler
import time
from pathlib import Path

from .wirelog import WireLog, LEVELS, LOG_DIR, format_peer

log = logging.getLogger("ds")

HOST = "127.0.0.1"
PORT = 7777
CAPTURE_DIR = Path(__file__).resolve().parent.parent / "captures"


def activity_handler(directory: Path) -> RotatingFileHandler:
    """Keep only the listener's operational events in a bounded, readable log."""
    directory.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(directory / "listener.log", maxBytes=2_000_000,
                                  backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    return handler


class CaptureProtocol(asyncio.DatagramProtocol):
    def __init__(self, save: bool, wirelog: WireLog | None = None,
                 log_level: str | None = None, activity: logging.Logger | None = None):
        self.save = save
        self.activity = activity
        self.total_bytes = 0
        self.last_rx = None
        self.wirelog = wirelog or WireLog(log_level)
        self.n = 0
        self.sink = None
        if save:
            CAPTURE_DIR.mkdir(exist_ok=True)
            path = CAPTURE_DIR / f"ds-{time.time_ns()}.capture"
            self.sink = path.open("xb")
            log.info("recording packets to %s", path)

    def connection_made(self, transport):
        self.transport = transport
        if self.activity:
            self.activity.info("START udp=%s:%d mode=observe-only", HOST, PORT)
            if self.sink:
                self.activity.info("Saving local UDP data to %s", self.sink.name)
        log.info("DS listening on udp://%s:%d (no reply yet -- observe only)", HOST, PORT)
        if self.wirelog.enabled:
            log.info("wire log (%s): %s", self.wirelog.level, self.wirelog.path)

    def datagram_received(self, data: bytes, addr):
        self.n += 1
        self.total_bytes += len(data)
        now = time.monotonic()
        gap = "-" if self.last_rx is None else str(round((now - self.last_rx) * 1000))
        self.last_rx = now
        if self.activity:
            self.activity.info("RX #%d from=%s bytes=%d gap_ms=%s total_bytes=%d replies=0",
                               self.n, format_peer(addr), len(data), gap, self.total_bytes)
        if self.wirelog.enabled:
            self.wirelog.record("rx", addr, data)
        log.info("#%d from %s  len=%d  gap_ms=%s", self.n, format_peer(addr), len(data), gap)
        if self.sink:
            # Timestamp, source port and length precede each unchanged datagram.
            ts = time.time_ns()
            self.sink.write(ts.to_bytes(8, "little"))
            self.sink.write(addr[1].to_bytes(2, "little"))
            self.sink.write(len(data).to_bytes(4, "little"))
            self.sink.write(data)
            self.sink.flush()


async def serve(save: bool, log_level: str | None = None, *, seconds: float | None = None,
                directory: Path = LOG_DIR) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    loop = asyncio.get_running_loop()
    activity = logging.Logger("listener.activity", level=logging.INFO)
    handler = activity_handler(directory)
    activity.addHandler(handler)
    try:
        transport, protocol = await loop.create_datagram_endpoint(
            lambda: CaptureProtocol(save, log_level=log_level, activity=activity),
            local_addr=(HOST, PORT))
        try:
            log.info("Listener activity log: %s", handler.baseFilename)
            if seconds is None:
                await asyncio.Future()
            else:
                await asyncio.sleep(seconds)
        finally:
            transport.close()
            if protocol.sink:
                protocol.sink.close()
            activity.info("STOP received=%d bytes=%d replies=0", protocol.n, protocol.total_bytes)
    finally:
        activity.removeHandler(handler)
        handler.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", action="store_true", help="append packets to captures/")
    ap.add_argument("--log-level", choices=LEVELS, default=None,
                    help="wire log: off/basic/full (default: env ALTA_WIRELOG or basic)")
    ap.add_argument("--seconds", type=int, help="stop after this many seconds (default: until Ctrl+C)")
    args = ap.parse_args()
    if args.seconds is not None and args.seconds <= 0:
        ap.error("--seconds must be positive")
    try:
        asyncio.run(serve(args.save, args.log_level, seconds=args.seconds))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
