"""Standalone tests for tools/decode_run.py (workstream cc-7).

Repo venv, no pytest, no game, no socket:
    alta-local-server/.venv/Scripts/python.exe tests/test_decode_run.py

Builds a tiny synthetic capture and checks the lister decodes a handshake
packet, resolves direction from the .rx/.tx suffix, honours --dir, hides long
identifiers, and errors cleanly on an unknown target. Loopback/offline only.
"""
import io
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import decode_run as dr
from ds.unreal.handshake import Handshake

REC = struct.Struct("<QHI")


def _write_capture(path: Path, records: list[tuple[int, int, bytes]]) -> None:
    with path.open("wb") as fh:
        for ts, port, data in records:
            fh.write(REC.pack(ts, port, len(data)))
            fh.write(data)


results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, bool(ok), detail))


def test_decode_handshake_capture(tmp: Path) -> None:
    initial = Handshake().build_initial(("127.0.0.1", 7777))
    p = tmp / "syn.rx.capture"
    _write_capture(p, [(1, 40000, initial)])
    out = io.StringIO()
    rc = dr.run(str(p), out=out)
    text = out.getvalue()
    check("exit_ok", rc == 0, f"rc={rc}")
    check("direction_cs", "C->S" in text, text[:120])
    check("lists_handshake", "handshake initial" in text, text[:200])


def test_dir_override(tmp: Path) -> None:
    initial = Handshake().build_initial(("127.0.0.1", 7777))
    # A file with no .rx/.tx suffix: default would be C->S; --dir sc forces S->C.
    p = tmp / "plain.capture"
    _write_capture(p, [(1, 7777, initial)])
    out = io.StringIO()
    dr.run(str(p), dir_override="sc", out=out)
    check("dir_override_sc", "S->C" in out.getvalue(), out.getvalue()[:120])


def test_unknown_target(tmp: Path) -> None:
    out = io.StringIO()
    rc = dr.run(str(tmp / "does-not-exist-run"), out=out)
    check("unknown_target_exit1", rc == 1, f"rc={rc}")
    check("unknown_target_message", "cannot resolve" in out.getvalue(), out.getvalue()[:120])


def test_hide_ids() -> None:
    blob = "deadbeef" * 5  # 40 hex digits
    hidden = dr.hide_ids(f"id={blob}")
    check("hide_ids_hides_blob", blob not in hidden and "<id len=" in hidden, hidden)
    safe = "bunch ch0 Control NMT_Welcome"
    check("hide_ids_keeps_symbols", dr.hide_ids(safe) == safe, dr.hide_ids(safe))


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        test_decode_handshake_capture(tmp)
        test_dir_override(tmp)
        test_unknown_target(tmp)
    test_hide_ids()
    passed = sum(1 for _n, ok, _d in results if ok)
    for name, ok, detail in results:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  -- {detail}" if not ok else ""))
    print(f"\n{passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
