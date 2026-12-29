"""Private capture of every game message (ds/client_capture.py)."""
import json
import struct
import tempfile
from pathlib import Path

from ds.client_capture import FILE_NAME, SUMMARY_NAME, ClientCapture, find_texts
from ds.unreal.actor import ClientCall
from ds.unreal.bitio import BitWriter


def _fstring_at(prefix_bits: int, text: str) -> tuple[bytes, int]:
    w = BitWriter()
    for _ in range(prefix_bits):
        w.write_bit(1)
    raw = struct.pack("<i", len(text) + 1) + text.encode("latin-1") + b"\0"
    for byte in raw:
        w.write_bits(byte, 8)
    w.write_bits(0b101, 3)
    return w.to_bytes(), w.num_bits


def test_find_texts_at_odd_bit():
    data, nbits = _fstring_at(5, "hello world")
    found = find_texts(data, nbits)
    assert found == [{"bit": 5, "text": "hello world"}]


def test_find_texts_ignores_noise():
    assert find_texts(bytes(range(256)) * 2, 4096) == []


def test_capture_dedupes_limits_and_summarises():
    with tempfile.TemporaryDirectory() as tmp:
        cap = ClientCapture(Path(tmp), per_kind=3, sample_every=5)
        call = ClientCall(rep_index=80, index_bits=7, param_bits=8, params=b"\x01")
        for _ in range(4):                                    # same payload four times
            cap.call(11, "pc", call, bunch={"reliable": 1})
        for i in range(20):                                   # 20 distinct stream payloads
            cap.stream(3, {"payload": bytes([i, 1]), "bits": 16})
        cap.close()
        recs = [json.loads(l) for l in open(Path(tmp) / FILE_NAME, encoding="utf-8")]
        kinds = [r["kind"] for r in recs]
        assert kinds.count("ServerSetSpectatorLocation") == 1
        # first 3 distinct, then every 5th distinct after that: #8, #13, #18
        assert [r["distinct_no"] for r in recs if r["kind"] == "channel 3 stream"] == [1, 2, 3, 8, 13, 18]
        summary = json.loads((Path(tmp) / SUMMARY_NAME).read_text())["kinds"]
        assert summary["ServerSetSpectatorLocation"] == {"total": 4, "distinct": 1, "kept": 1}
        assert summary["channel 3 stream"]["total"] == 20


if __name__ == "__main__":
    test_find_texts_at_odd_bit()
    test_find_texts_ignores_noise()
    test_capture_dedupes_limits_and_summarises()
    print("client capture OK")
