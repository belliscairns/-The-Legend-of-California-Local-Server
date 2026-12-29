"""Check listener output with synthetic loopback data."""
import asyncio
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ds import listener


class ListenerActivityTest(unittest.IsolatedAsyncioTestCase):
    async def test_saved_bytes_without_wire_logging(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            listener, "CAPTURE_DIR", Path(tmp)
        ), patch.object(listener.WireLog, "record", side_effect=AssertionError) as record:
            loop = asyncio.get_running_loop()
            transport, protocol = await loop.create_datagram_endpoint(
                lambda: listener.CaptureProtocol(True, log_level="off"),
                local_addr=("127.0.0.1", 0),
            )
            samples = [bytes(range(256)), b"two\x00\xff"]
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                    for sample in samples:
                        client.sendto(sample, transport.get_extra_info("sockname"))
                    for _ in range(100):
                        if protocol.n == len(samples):
                            break
                        await asyncio.sleep(0.02)
                self.assertEqual(protocol.n, len(samples))
                record.assert_not_called()
                saved = Path(protocol.sink.name).read_bytes()
                for sample in samples:
                    self.assertEqual(saved[14:14 + len(sample)], sample)
                    saved = saved[14 + len(sample):]
                self.assertEqual(saved, b"")
            finally:
                transport.close()
                protocol.sink.close()

    async def test_receive_and_cancel(self):
        with tempfile.TemporaryDirectory() as tmp, socket.socket(
            socket.AF_INET, socket.SOCK_DGRAM
        ) as local:
            # Reserve an ephemeral port. Never send test traffic to the game port.
            local.bind(("127.0.0.1", 0))
            port = local.getsockname()[1]
            local.close()
            path = Path(tmp) / "listener.log"

            async def wait_for(text):
                for _ in range(100):
                    if path.exists() and text in path.read_text(encoding="utf-8"):
                        return
                    if task.done():
                        await task
                    await asyncio.sleep(0.02)
                self.fail(f"Missing event {text}")

            with patch.object(listener, "PORT", port):
                task = asyncio.create_task(listener.serve(False, "off", directory=Path(tmp)))
                try:
                    await wait_for("START")
                    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                        for payload in [b"private-example", b"xyz"]:
                            client.sendto(payload, ("127.0.0.1", port))
                        await wait_for("RX #2")
                finally:
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
            log = path.read_text(encoding="utf-8")
            self.assertIn("bytes=15 gap_ms=- total_bytes=15", log)
            self.assertRegex(log, r"bytes=3 gap_ms=\d+ total_bytes=18")
            self.assertIn("STOP received=2 bytes=18 replies=0", log)
            self.assertNotIn("private-example", log)
            self.assertNotIn(b"private-example".hex(), log)
            self.assertEqual(list(Path(tmp).iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
