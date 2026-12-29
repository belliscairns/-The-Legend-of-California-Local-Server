"""Standalone tests for tools/replay_capture.py (workstream cc-7).

Repo venv, no pytest, no game, no socket:
    alta-local-server/.venv/Scripts/python.exe tests/test_replay_capture.py

Builds a tiny synthetic capture in a temp dir and replays it through the real
DSProtocol with the fake transport, then checks the reader, the replay result
and the id guard. Loopback/offline only.
"""
import io
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import replay_capture as rc
from capture.decode import read_capture
from ds.unreal.handshake import Handshake

REC = struct.Struct("<QHI")  # ts_ns, src_port, length -- same as the listener writes


def _write_capture(path: Path, records: list[tuple[int, int, bytes]]) -> None:
    with path.open("wb") as fh:
        for ts, port, data in records:
            fh.write(REC.pack(ts, port, len(data)))
            fh.write(data)


results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, bool(ok), detail))


def test_reader_roundtrip(tmp: Path) -> None:
    recs = [(111, 5555, b"\x01\x02\x03"), (222, 7777, b""), (333, 40000, bytes(range(20)))]
    p = tmp / "rt.capture"
    _write_capture(p, recs)
    back = list(read_capture(p))
    got = [(port, data) for _ts, port, data in back]
    want = [(port, data) for _ts, port, data in recs]
    check("reader_roundtrip", got == want, f"{got!r}")


def test_replay_initial_gets_challenge(tmp: Path) -> None:
    port = 54321
    initial = Handshake().build_initial(("127.0.0.1", 7777))
    p = tmp / "one.rx.capture"
    _write_capture(p, [(1, port, initial)])
    out = io.StringIO()
    stats = rc.replay(p, out=out)
    text = out.getvalue()
    # Capture the one reply via a fresh transport the same way replay does, to
    # assert its stage. Easiest: re-run with a transport we own.
    transport = rc.FakeTransport()
    proto = _fresh_proto()
    proto.connection_made(transport)
    proto.datagram_received(initial, ("127.0.0.1", port))
    stage = None
    if transport.sent:
        parsed = Handshake().parse(transport.sent[0][0])
        stage = parsed["stage"] if parsed else None
    check("replay_records", stats["records"] == 1, str(stats))
    check("replay_one_reply", stats["replies"] == 1, str(stats))
    check("reply_is_challenge", stage == "challenge", f"stage={stage}")
    check("log_mentions_challenge", "Challenge" in text, text[:200])


def _fresh_proto():
    from ds.server import DSProtocol
    from ds.wirelog import WireLog
    return DSProtocol(wirelog=WireLog("off"))


def test_no_wire_file_written(tmp: Path) -> None:
    # Replay must not create any logs/wire-*.jsonl: it uses an off wire log.
    logs = ROOT / "logs"
    before = set(logs.glob("wire-*.jsonl")) if logs.exists() else set()
    port = 50001
    initial = Handshake().build_initial(("127.0.0.1", 7777))
    p = tmp / "quiet.rx.capture"
    _write_capture(p, [(1, port, initial)])
    rc.replay(p, out=io.StringIO())
    after = set(logs.glob("wire-*.jsonl")) if logs.exists() else set()
    check("no_new_wire_file", before == after, f"new={sorted(x.name for x in after - before)}")


def test_hide_ids() -> None:
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcDEF-_123"
    blob = "a" * 40  # 40 hex digits -> a GUID/token-shaped blob
    hidden = rc.hide_ids(f"token={jwt} id={blob}")
    ok = jwt not in hidden and blob not in hidden and "<id len=" in hidden
    check("hide_ids_hides_secrets", ok, hidden)
    # Public protocol symbols and short hashes must stay readable.
    safe = "call ServerSetSpectatorLocation dict_hash 733e17a0"
    check("hide_ids_keeps_symbols", rc.hide_ids(safe) == safe, rc.hide_ids(safe))


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        test_reader_roundtrip(tmp)
        test_replay_initial_gets_challenge(tmp)
        test_no_wire_file_written(tmp)
    test_hide_ids()
    passed = sum(1 for _n, ok, _d in results if ok)
    for name, ok, detail in results:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  -- {detail}" if not ok else ""))
    print(f"\n{passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
