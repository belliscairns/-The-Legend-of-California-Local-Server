"""Split (partial) bunches: header bits and re-joining.

CAPTURED 2026-12-21: a Local-tab join sends ServerBegunPlay as two partial bunches
on the player-controller channel. The partial header has three bits
(bPartialInitial, bPartialCustomExportsFinal, bPartialFinal); reading only two
put every later field one bit off, so the server never saw the call.
"""
from ds.unreal import bunch as B
from ds.unreal.bitio import BitReader, BitWriter


def _piece(w: BitWriter, ch: int, seq: int, initial: int, final: int, payload: bytes, nbits: int) -> None:
    w.write_bit(0)                                  # bControl
    w.write_bit(0)                                  # bIsReplicationPaused
    w.write_bit(1)                                  # bReliable
    B.write_serialize_int_packed(w, ch)
    w.write_bit(0)                                  # bHasPackageMapExports
    w.write_bit(0)                                  # bHasMustBeMappedGUIDs
    w.write_bit(1)                                  # bPartial
    w.write_int_wrapped(seq, B.MAX_CHSEQUENCE)
    w.write_bit(initial)
    w.write_bit(0)                                  # bPartialCustomExportsFinal
    w.write_bit(final)
    B.write_fname(w, "Actor", B.NAME_ACTOR_HARDCODED_INDEX)
    w.write_int_wrapped(nbits, B.BUNCH_DATA_BITS_MAX)
    B._write_payload_bits(w, payload, nbits)


def test_two_pieces_decode_and_join():
    a, b = bytes(range(1, 200)), bytes(range(50, 90))
    w = BitWriter()
    _piece(w, 11, 320, 1, 0, a, len(a) * 8 - 3)
    _piece(w, 11, 321, 0, 1, b, len(b) * 8 - 5)
    r = BitReader(w.to_bytes(), w.num_bits)
    pieces = B.decode_bunches_ex(r)
    assert [p["channel"] for p in pieces] == [11, 11]
    assert [p["name"] for p in pieces] == ["Actor", "Actor"]
    assert r.bits_left == 0

    asm = B.PartialAssembler()
    assert asm.add(pieces[0]) is None
    whole = asm.add(pieces[1])
    assert whole is not None and whole["partial"] == 0
    assert whole["bits"] == pieces[0]["bits"] + pieces[1]["bits"]
    joined = BitReader(whole["payload"], whole["bits"])
    first = B._read_payload_bits(joined, pieces[0]["bits"])
    assert first == B._read_payload_bits(BitReader(pieces[0]["payload"], pieces[0]["bits"]), pieces[0]["bits"])


def test_out_of_order_piece_is_dropped():
    asm = B.PartialAssembler()
    start = {"channel": 11, "partial": 1, "partial_initial": 1, "partial_final": 0, "reliable": 1,
             "ch_sequence": 5, "payload": b"\x01", "bits": 8}
    gap = dict(start, partial_initial=0, partial_final=1, ch_sequence=7)
    assert asm.add(start) is None
    assert asm.add(gap) is None


def test_whole_bunch_passes_through():
    b = {"channel": 3, "partial": 0, "payload": b"", "bits": 0}
    assert B.PartialAssembler().add(b) is b


if __name__ == "__main__":
    test_two_pieces_decode_and_join()
    test_out_of_order_piece_is_dropped()
    test_whole_bunch_passes_through()
    print("partial bunch OK")
