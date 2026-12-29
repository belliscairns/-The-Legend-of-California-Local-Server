"""Bug hunt in the owner's last sessions (team-d 2026-12-24, note 7).

Shows, WITHOUT the game or a port, the one owner-facing fault the owner's logs carry: a window click is dropped when its
one-shot carries an array-length the decoder does not model. In run 011759 the server logged `array length prefix 111`
four times (first 227.1 s) and threw the click away; in run 141647 the sister case `PerGroup changed: not modelled`
dropped four clicks (first 129.2 s). Movement and firing are unaffected (those are `commands`, not one-shots).

The gap is in `ds.world.input_decode._read_array_len_delta`: a one-shot array length with the 3-bit prefix `1,1,1`
raises `InputDecodeError("array length prefix 111")`, so the read stops and the click is lost. Only the `0` (4-bit),
`1,0` (8-bit) and `1,1,0` (32-bit) prefixes are modelled.

No private data is used — every bit here is synthetic. Standalone: `python tests/test_bug_last_run.py`.

REPAIRED 24 December 2026, and the cause was not the one named above. Both runs dropped the same click: the Challenges
window's record, which holds a map (PerGroup) that input_decode could not read. In run 011759 the reader was already out
of step when it reached the map (a file's number was read without its second question, mended at 04:48 that morning),
so the same record showed up as `array length prefix 111`. The game cannot write a length that starts `1,1,1` (READ its
writers 146f33150 and 146f32ed0: `0`, `1,0` or `1,1,0`), so that prefix stays an error. The map is read now
(input_decode._Reader.map); the 18 stored messages of the two runs read to their last bit (tests/test_input_decode.py).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader, BitWriter
from ds.world.input_decode import InputDecodeError, _read_array_len_delta


def _reader(bits: str) -> BitReader:
    """A BitReader over the given 0/1 string, written LSB-first the way the game writes."""
    w = BitWriter()
    for b in bits:
        w.write_bit(int(b))
    return BitReader(bytes(w._bytes), w.num_bits)


def test_array_len_prefix_111_still_bails() -> None:
    """The `1,1,1` prefix the owner's run 011759 logged. It is not a form of the game's: it showed a reader out of step."""
    r = _reader("111")
    try:
        _read_array_len_delta(r)
    except InputDecodeError as e:
        assert "array length prefix" in str(e), f"wrong error: {e}"
        return
    raise AssertionError("expected InputDecodeError on the 1,1,1 array-length prefix, got none")


def test_array_len_modelled_prefixes_ok() -> None:
    """The three forms the game writes read a number and never raise: `0`, a sign and 4 bits; `1,0`, a sign and 8 bits;
    `1,1,0`, a sign and 32 bits. (As first written this check left the sign bit out and so read past its own end; it
    had not been run. Corrected 24 December 2026.)"""
    for prefix, sign, width, number in (("0", "0", 4, 11), ("10", "1", 8, 200), ("110", "0", 32, 0x12345678)):
        r = _reader(prefix + sign + "".join(str(number >> i & 1) for i in range(width)))
        value = _read_array_len_delta(r)
        assert value == (-number if sign == "1" else number) and r.bits_left == 0, f"width {width}: {value!r}, {r.bits_left} left"


def test_the_dropped_click_reads_whole() -> None:
    """The repair: the Challenges window's record with its map in a map reads to the last bit (a synthetic one, written
    by tests/test_input_decode.py in the layout measured on the owner's records)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import test_input_decode as t
    groups = {t.PERSONAL: (t.EXPLORATION, {t.EXPLORATION: t.CRITERIA}), t.ACHIEVEMENTS: (t.ALL, {})}
    r = t.challenges_click(groups)
    shot = t.read_click(r)
    state = shot["ClientOnlyExitInputs"][0]["Data"]["Value"]["InterfaceState"]["Value"]
    assert r.bits_left == 0 and sorted(state["PerGroup"]) == [t.PERSONAL, t.ACHIEVEMENTS]


PASS_TODAY = [test_array_len_prefix_111_still_bails, test_array_len_modelled_prefixes_ok, test_the_dropped_click_reads_whole]
XFAIL_TODAY = []


def main() -> int:
    bad = 0
    for t in PASS_TODAY:
        try:
            t()
            print(f"PASS  {t.__name__}")
        except Exception as e:  # noqa: BLE001 - a test runner wants every failure, not the first
            bad += 1
            print(f"FAIL  {t.__name__}: {e}")
    for t in XFAIL_TODAY:
        try:
            t()
            print(f"UNEXPECTED PASS (fault 1 looks fixed)  {t.__name__}")
        except Exception as e:  # noqa: BLE001
            print(f"XFAIL (expected until fault 1 is fixed)  {t.__name__}: {e}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
