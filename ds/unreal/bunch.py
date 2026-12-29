"""UE 5.6 bunch framing -- FInBunch / FOutBunch header + control-channel bunch.

Implements project-status/04-network-protocol/BUNCH_FRAMING.md (see NETCODE_SPEC.md §2.3). The
bunch layer is stock UE 5.6; the field *set* and the ChName-as-string branch are
SEEN in AltaClient-Win64-Test.exe, the bit *order* is the UE 5.6 canonical order
(confirmed end-to-end by one loopback capture).

Read/write order (leading local is-control-header flag FIRST):
    bControl(1)
    if bControl: bOpen(1), bClose(1)
    if bClose:   CloseReason = SerializeInt(CLOSE_REASON_MAX)
    bIsReplicationPaused(1)
    bReliable(1)
    ChIndex = SerializeIntPacked         # LSB 7-bit groups; ChIndex 0 => one 0x00 byte
    bHasPackageMapExports(1)
    bHasMustBeMappedGUIDs(1)
    bPartial(1)
    if bReliable: ChSequence = SerializeInt(MAX_CHSEQUENCE)
    if bPartial:  bPartialInitial(1), bPartialCustomExportsFinal(1), bPartialFinal(1)
                  (the middle bit CAPTURED 2026-12-21: the client's split ServerBegunPlay
                  only decodes cleanly with it; without it the header is one bit off)
    if bReliable or bOpen: ChName (net FName)
    BunchDataBits = SerializeInt(BUNCH_DATA_BITS_MAX)
    payload[BunchDataBits]

All bit order is UE LSB-first; write_int_wrapped(value, maxval) == UE SerializeInt.

Confidence: bunch order MEDIUM-HIGH (stock UE, SEEN field set). Three constants
are capture-residual and are NOT fabricated below -- see the CAPTURE-RESIDUAL
block. decode_bunches() is fully functional; encode_control_bunch() emits the
ChName via the valid string branch until the hardcoded Control index is captured.
"""
from __future__ import annotations

import struct

from .bitio import BitReader, BitWriter

# --- UE constants (INFERRED: public UE 5.6 source) -------------------------
MAX_CHSEQUENCE = 1024                 # UE const; SerializeInt(ChSequence, 1024) -> 10 bits
MAX_NETWORKED_HARDCODED_NAME = 410    # UnrealNames.h; hardcoded-name index upper bound
CONTROL_CHANNEL_INDEX = 0

# --- CAPTURE-RESIDUAL constants (BUNCH_FRAMING.md §3) ----------------------
# These are NOT fabricated. Each is confirmed by one loopback capture of the
# client's own control-channel open bunch (capture/decode.py). Defaults are the
# UE 5.6 baseline where known; None means "unknown, must be captured".
CLOSE_REASON_MAX = 15                 # EChannelCloseReason::MAX (B4); close bunches only; INFERRED
BUNCH_DATA_BITS_MAX = 8192            # MaxPacket*8 (B3); sets the BunchDataBits bit width; INFERRED
NAME_CONTROL_HARDCODED_INDEX = 255    # EName index for "Control". CAPTURED 2026-12-20 (real close bunch on ch 0)
NAME_ACTOR_HARDCODED_INDEX = 102      # EName index for "Actor" (UnrealNames.inl); INFERRED
HARDCODED_NAMES = {NAME_CONTROL_HARDCODED_INDEX: "Control", NAME_ACTOR_HARDCODED_INDEX: "Actor",
                   256: "Voice"}


# --- SerializeIntPacked (ChIndex) -- UE FBitWriter::SerializeIntPacked ------
def write_serialize_int_packed(w: BitWriter, value: int) -> None:
    """Each emitted byte = ((7 bits of value) << 1) | moreFlag, least-significant
    group first, written as 8 bits. write_serialize_int_packed(w, 0) -> one 0x00
    byte (8 zero bits), the control-channel ChIndex case."""
    src = value & 0xFFFFFFFF
    while True:
        nxt = (src & 0x7F) << 1
        src >>= 7
        if src:
            nxt |= 1               # low bit = "another byte follows"
        w.write_bits(nxt, 8)
        if not src:
            break


def read_serialize_int_packed(r: BitReader) -> int:
    """Inverse of write_serialize_int_packed."""
    value = 0
    shift = 0
    while True:
        byte = r.read_bits(8)
        value |= (byte >> 1) << shift
        shift += 7
        if not (byte & 1):
            break
    return value & 0xFFFFFFFF


# --- FString (UE FArchive): int32 SaveNum (len incl null, +ANSI / -UTF16) ---
def _write_fstring(w: BitWriter, s: str) -> None:
    if s == "":
        w.write_int32(0)
        return
    data = s.encode("ascii") + b"\x00"
    w.write_int32(len(data))
    w.write_bytes(data)


def _read_fstring(r: BitReader) -> str:
    raw = r.read_uint32()
    if raw == 0:
        return ""
    if raw & 0x80000000:                      # negative -> UTF-16
        n = 0x100000000 - raw
        b = r.read_bytes(n * 2)
        return b.decode("utf-16-le", "replace").rstrip("\x00")
    b = r.read_bytes(raw)
    return b.decode("ascii", "replace").rstrip("\x00")


# --- ChName net FName -------------------------------------------------------
def write_fname(w: BitWriter, name: str, hardcoded_index: int | None) -> None:
    """Net-serialize a channel FName.
      bHardcoded(1); if hardcoded: SerializeIntPacked(index)
                     else:         FString name + int32 Number(=0)
    CAPTURED 2026-12-20: the real client sends 'Control' as hardcoded index 255,
    packed (two bytes), and 'AltaNetwork' (channel 3) as a string."""
    if hardcoded_index is not None:
        w.write_bit(1)
        write_serialize_int_packed(w, hardcoded_index)
    else:
        w.write_bit(0)
        _write_fstring(w, name)
        w.write_int32(0)                      # FName Number


def read_fname(r: BitReader) -> tuple[int | None, str]:
    """Returns (hardcoded_index, name). For the hardcoded branch name is '' and
    the index is returned; for the string branch index is None."""
    if r.read_bit():
        idx = read_serialize_int_packed(r)
        return idx, ""
    name = _read_fstring(r)
    r.read_uint32()                            # FName Number (discarded)
    return None, name


# --- payload bit helpers ----------------------------------------------------
def _write_payload_bits(w: BitWriter, payload: bytes, nbits: int) -> None:
    w.write_bits(BitReader(payload, nbits).read_bits(nbits), nbits)      # LSB-first, UE bit order


def _read_payload_bits(r: BitReader, nbits: int) -> bytes:
    return r.read_bits(nbits).to_bytes((max(0, nbits) + 7) >> 3, "little")


# --- public API -------------------------------------------------------------
def encode_control_bunch(payload_bytes: bytes,
                         payload_bits: int | None = None,
                         *,
                         ch_sequence: int = 1,
                         b_open: bool = True,
                         control_name_index: int | None = None) -> tuple[bytes, int]:
    """Encode one reliable control-channel (ChIndex 0) bunch carrying a single
    NMT control payload. Returns (bytes, total_bits).

    control_name_index: the hardcoded 'Control' EName index if captured; when
    None, falls back to NAME_CONTROL_HARDCODED_INDEX, and if that is also None
    the ChName is emitted via the valid string branch ('Control'). The string
    branch is a conformant UE encoding; switch to the hardcoded index once a
    capture confirms it (BUNCH_FRAMING.md B2)."""
    if payload_bits is None:
        payload_bits = len(payload_bytes) * 8
    idx = control_name_index if control_name_index is not None else NAME_CONTROL_HARDCODED_INDEX

    w = BitWriter()
    # 1-3 header control bits
    w.write_bit(1)                             # bControl
    w.write_bit(1 if b_open else 0)            # bOpen
    w.write_bit(0)                             # bClose
    # 4 CloseReason: skipped (bClose == 0)
    # 5-6
    w.write_bit(0)                             # bIsReplicationPaused
    w.write_bit(1)                             # bReliable (control is always reliable)
    # 7 ChIndex (packed) == 0
    write_serialize_int_packed(w, CONTROL_CHANNEL_INDEX)
    # 8-10
    w.write_bit(0)                             # bHasPackageMapExports
    w.write_bit(0)                             # bHasMustBeMappedGUIDs
    w.write_bit(0)                             # bPartial
    # 11 ChSequence (bReliable)
    w.write_int_wrapped(ch_sequence, MAX_CHSEQUENCE)
    # 12-13 partial bits: skipped (bPartial == 0)
    # 14 ChName == Control (bReliable || bOpen)
    write_fname(w, "Control", idx)
    # 15 BunchDataBits
    w.write_int_wrapped(payload_bits, BUNCH_DATA_BITS_MAX)
    # 16 payload
    _write_payload_bits(w, payload_bytes, payload_bits)
    return w.to_bytes(), w.num_bits


def encode_bunch(payload_bytes: bytes, payload_bits: int | None = None, *,
                 ch_index: int, ch_sequence: int, name: str,
                 name_index: int | None = None, b_open: bool = False,
                 b_close: bool = False, close_reason: int = 0,
                 b_reliable: bool = True, has_exports: bool = False,
                 has_must_be_mapped: bool = False, partial: tuple[bool, bool] | None = None) -> tuple[bytes, int]:
    """Encode one bunch on any channel. Same field order as
    encode_control_bunch, which it generalises. Returns (bytes, total_bits).
    `partial` = (first piece, last piece) for a piece of a split bunch, see split_bunch."""
    if payload_bits is None:
        payload_bits = len(payload_bytes) * 8
    w = BitWriter()
    control_header = b_open or b_close
    w.write_bit(1 if control_header else 0)    # bControl
    if control_header:
        w.write_bit(1 if b_open else 0)
        w.write_bit(1 if b_close else 0)
        if b_close:
            w.write_int_wrapped(close_reason, CLOSE_REASON_MAX)
    w.write_bit(0)                             # bIsReplicationPaused
    w.write_bit(1 if b_reliable else 0)
    write_serialize_int_packed(w, ch_index)
    w.write_bit(1 if has_exports else 0)       # bHasPackageMapExports
    w.write_bit(1 if has_must_be_mapped else 0)
    w.write_bit(1 if partial else 0)           # bPartial
    if b_reliable:
        w.write_int_wrapped(ch_sequence, MAX_CHSEQUENCE)
    if partial:
        w.write_bit(1 if partial[0] else 0)    # bPartialInitial
        w.write_bit(0)                         # bPartialCustomExportsFinal
        w.write_bit(1 if partial[1] else 0)    # bPartialFinal
    if b_reliable or b_open:
        write_fname(w, name, name_index)
    w.write_int_wrapped(payload_bits, BUNCH_DATA_BITS_MAX)
    _write_payload_bits(w, payload_bytes, payload_bits)
    return w.to_bytes(), w.num_bits


SPLIT_PIECE_BITS = 7616       # 952 bytes: the size of the game's own pieces (CAPTURED, see PartialAssembler)


def split_bunch(payload_bytes: bytes, payload_bits: int, *, ch_index: int, name: str) -> list[tuple[bytes, int]]:
    """An unreliable bunch of any size as [(bytes, bits)], one per packet: whole when it fits, otherwise in pieces,
    each but the last a whole number of bytes. The receiver (UChannel::ReceivedNextBunch, stock Unreal) numbers
    unreliable pieces by their packet and joins them only when the packets follow each other: send them in one go."""
    if payload_bits <= SPLIT_PIECE_BITS:
        return [encode_bunch(payload_bytes, payload_bits, ch_index=ch_index, ch_sequence=0, name=name, b_reliable=False)]
    out, step = [], SPLIT_PIECE_BITS // 8
    for at in range(0, (payload_bits + 7) // 8, step):
        bits = min(SPLIT_PIECE_BITS, payload_bits - at * 8)
        out.append(encode_bunch(payload_bytes[at:at + step], bits, ch_index=ch_index, ch_sequence=0, name=name,
                                b_reliable=False, partial=(at == 0, at * 8 + bits == payload_bits)))
    return out


def decode_bunches_ex(reader: BitReader, out: list[dict] | None = None) -> list[dict]:
    """Decode a sequence of bunches, keeping every header field. Stops at end of
    stream or when too few bits remain to form a header (terminator / zero pad).
    With `out` the bunches go into that list, so the caller has the ones in front of
    a bunch that raises."""
    out = [] if out is None else out
    while reader.bits_left >= 8:
        start = reader.bits_left
        try:
            b = {"open": 0, "close": 0, "close_reason": None, "ch_sequence": None,
                 "name": None, "partial_initial": 0, "partial_custom_exports_final": 0,
                 "partial_final": 0}
            if reader.read_bit():                              # bControl
                b["open"] = reader.read_bit()
                b["close"] = reader.read_bit()
            if b["close"]:
                b["close_reason"] = reader.read_int_wrapped(CLOSE_REASON_MAX)
            b["paused"] = reader.read_bit()                    # bIsReplicationPaused
            b["reliable"] = reader.read_bit()
            b["channel"] = read_serialize_int_packed(reader)
            b["exports"] = reader.read_bit()                   # bHasPackageMapExports
            b["must_be_mapped"] = reader.read_bit()
            b["partial"] = reader.read_bit()
            if b["reliable"]:
                b["ch_sequence"] = reader.read_int_wrapped(MAX_CHSEQUENCE)
            if b["partial"]:
                b["partial_initial"] = reader.read_bit()
                b["partial_custom_exports_final"] = reader.read_bit()
                b["partial_final"] = reader.read_bit()
            if b["reliable"] or b["open"]:
                idx, name = read_fname(reader)
                b["name"] = name if idx is None else HARDCODED_NAMES.get(idx, f"#{idx}")
            bits = reader.read_int_wrapped(BUNCH_DATA_BITS_MAX)
            if bits > reader.bits_left:
                break                                          # truncated / was pad
            b["payload"] = _read_payload_bits(reader, bits)
            b["bits"] = bits
            out.append(b)
        except EOFError:
            break
        if reader.bits_left >= start:                          # no progress guard
            break
    return out


class PartialAssembler:
    """Joins split (partial) bunches back into one bunch, per channel, the way
    UChannel::ReceivedRawBunch does: a piece with bPartialInitial starts a new
    bunch, later pieces must carry the next reliable ChSequence, and the piece with
    bPartialFinal completes it. Returns the joined bunch (a dict shaped like
    decode_bunches_ex output, partial=0) or None while still waiting.
    CAPTURED 2026-12-21: a Local-tab join sends ServerBegunPlay as two pieces
    (7616 + 2535 bits) because the session text carries the whole character."""

    def __init__(self) -> None:
        self._open: dict[int, dict] = {}

    def add(self, b: dict) -> dict | None:
        ch = b["channel"]
        if not b.get("partial"):
            return b
        if b["partial_initial"]:
            self._open[ch] = {"head": b, "writer": BitWriter(), "next_seq": b["ch_sequence"]}
        cur = self._open.get(ch)
        if cur is None:
            return None                                # middle piece with no start: drop
        if not b["partial_initial"]:
            want = None if cur["next_seq"] is None else (cur["next_seq"] + 1) % MAX_CHSEQUENCE
            if b["reliable"] and want is not None and b["ch_sequence"] != want:
                del self._open[ch]                     # out of order: drop, as UE does
                return None
            cur["next_seq"] = b["ch_sequence"]
        _write_payload_bits(cur["writer"], b["payload"], b["bits"])
        if not b["partial_final"]:
            return None
        del self._open[ch]
        w = cur["writer"]
        whole = dict(cur["head"])
        whole.update(partial=0, partial_initial=0, partial_final=0, pieces=True,
                     payload=w.to_bytes(), bits=w.num_bits, ch_sequence=b["ch_sequence"])
        return whole


def decode_bunches(reader: BitReader) -> list[tuple[int, bytes, int]]:
    """Decode a sequence of bunches from reader. Returns a list of
    (channel_index, payload_bytes, payload_bits)."""
    return [(b["channel"], b["payload"], b["bits"]) for b in decode_bunches_ex(reader)]
