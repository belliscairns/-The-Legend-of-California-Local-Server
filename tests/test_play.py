"""Responder launcher (ds/play.py) with a stand-in client: no game, no gateway.
Checks that it replies, saves raw bytes both ways, survives junk, and writes a
summary. Standalone: `python tests/test_play.py`. Needs UDP 127.0.0.1:7777 free.
"""
import asyncio
import socket
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ds import play
from ds.unreal.handshake import Handshake


def read_capture(path: Path) -> list[bytes]:
    raw, out, i = path.read_bytes(), [], 0
    while i < len(raw):
        n = int.from_bytes(raw[i + 10:i + 14], "little")
        out.append(raw[i + 14:i + 14 + n])
        i += 14 + n
    return out


async def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        job = asyncio.create_task(play.run(4, no_game=True, gateway=False,
                                           logs_root=tmp / "logs", captures_root=tmp / "cap"))
        await asyncio.sleep(0.5)
        initial = Handshake().build_initial((play.HOST, play.PORT))
        junk = b"\xff" * 37
        def client() -> bytes:          # blocking socket: keep it off the event loop
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.bind(("127.0.0.1", 0))
                s.settimeout(2)
                s.sendto(initial, (play.HOST, play.PORT))
                data, _ = s.recvfrom(4096)
                s.sendto(junk, (play.HOST, play.PORT))
                return data

        try:
            reply = await asyncio.to_thread(client)
        except BaseException:
            await job                  # let the launcher close its files first
            raise
        assert await job == 0
        assert reply, "no challenge came back"
        rx = read_capture(next((tmp / "cap").glob("*.rx.capture")))
        tx = read_capture(next((tmp / "cap").glob("*.tx.capture")))
        assert rx == [initial, junk], "rx capture must hold the exact bytes received"
        assert tx == [reply], "tx capture must hold the exact bytes sent"
        run_dir = next((tmp / "logs").glob("respond-*"))
        summary = (run_dir / "summary.txt").read_text(encoding="utf-8")
        assert "Received: 2 datagrams" in summary and "Replied:  1 datagrams" in summary, summary
        assert "challenge sent" in summary, summary
        events = (run_dir / "events.txt").read_text(encoding="utf-8")
        assert "RX #1" in events and "TX #1" in events and "STOP received=2 replies=1" in events
        assert "[M1] handshake: InitialPacket" in events, events
        assert list(run_dir.glob("wire-*.jsonl")), "wire log missing"
        print(summary)
    print("responder launcher OK")


asyncio.run(main())
