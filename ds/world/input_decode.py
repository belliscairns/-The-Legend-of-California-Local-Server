"""Decoder for what the game sends on channel 3 (AltaNetwork) about 60 times a second: its input packets.

Recovered 2026-12-21 from the client (step 6, "input" notes; decompiles in emulator_out/ghidra/out/step6/input
and .../inputw):

* Bunch payload (FAltaNetworkPackedBits, 146000920): UE SerializeIntPacked Header, SerializeIntPacked NumBits,
  then NumBits of data. Varint = bytes LSB-first, each (value7 << 1) | more.
* Data (builder 148c2bfe0):
    Compressed (1 bit). 1 = Oodle block follows (31-bit raw length/pad header, then bytes); not decoded here.
    Count (packed): input commands not yet acknowledged, oldest first, at most 8.
    Count x Alta::FInputCommand, each a delta against the one before it (the first against a zeroed command).
      Members UserWidgetInputs and ClientOnlyExitInputs are masked out (148c26390).
    OneShotCount (packed), OneShotCount x Alta::FPendingOneShotInputs (no baseline): the clicks in the game's windows
      (UserWidgetInputs) and what else the player does once (ClientOnlyExitInputs, for example a right click on one).
      The game repeats each of them in every message until the server confirms its Id (P4 of the world message).
* Delta format (writer 149e91270, untagged visitor 14da288c0): a flat stream of "changed?" questions, one per
  member, asked only inside structs that changed, answered by the run-length codes of 149e91dd0. Values:
  bool 1 bit; int8 / int16 / int32 / int64 deltas and floats with the prefix codes in _read_delta / _read_float;
  bit arrays per 32-bit word then per byte. Texts (149e9dff0): one bit "not empty", the length, UTF-16 characters.

Read from the 22 December 2026 recording (run 133100): 4 clicks, complete. A ClientOnlyExitInputs entry ends in a value
of one of the game's own types, named by a 64-bit number; window_actions.py has the types. One it does not list stays
unread.

Read from the owner's two sessions of 24 December 2026 (runs respond-20261224-011759 and -141647, 18 messages the server
had kept as unreadable): a script map (_Reader.map) and the box each of its values sits in (_Reader.box). The Challenges
window sends its whole record with every tab that is clicked, and that record holds a map in a map; until then every
such click was read in part only. All 18 now read to their last bit (tests/test_input_decode.py). A length that starts
`111` is still refused: the game's writer (146f33150, 146f32ed0) cannot write one, so it only shows that the reading
was out of step, as it was in run 011759 before a file's number got its second question.

A message that cannot be read to its end is not thrown away. read_input_packet keeps every command and one-shot in front
of the trouble, what was read of the part with the trouble, and the raw bits from there on. (Until 22 December 2026 one
unread one-shot cost the whole message, and the game repeats it: the server heard no key any more, run 133100.)
decode_input_packet is the strict form: it raises InputDecodeError.

What one member that cannot be read costs (24 December 2026, late). No member says how long it is: a command and a
one-shot are each one run of answers and values without a length or a mark between the members (READ: the writer
149e91270 and the answers of 149e91dd0; STEP5_MOVEMENT.md, CLIENT_INPUT_TX.md). So where an unread member ends cannot be
known, and nothing behind it in the same message is looked for: a start that is guessed gives keys and clicks that were
never pressed. What is used all the same:
  * everything in front of it in the message: the commands (keys, look), the one-shots, and of the one-shot with the
    trouble what stands in front of the member (its clicks stand in front of its ClientOnlyExitInputs);
  * of a COMMAND that stops at a member without a reading (ImguiInputEvents, the only one), its frame, keys and look:
    they stand in front of it (InputTracker._half_command). OURS, never seen from the game. Until then such a command
    was dropped, its frame was never confirmed, and the game sent it again in front of everything else: no key and no
    click any more for as long as it lasted;
  * everything behind it, one message later: the game repeats what is not confirmed, and the server confirms the frame
    or the Id of what it read in part, so the game drops that one and what stood behind it comes first.
Not saved, and why: what stands behind the member in the SAME command or one-shot (of a ClientOnlyExitInput its
LinkIndex and the exits after it; of a command its DSSyncHash and ButtonPressCounts, which only the logs use): it comes
once, and its first bit cannot be found. A command whose frame or keys are themselves not as expected: nothing of it is
proven, it is not used and not confirmed. A compressed message (Oodle): not opened here.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..unreal.bitio import BitReader


class InputDecodeError(ValueError):
    pass


class NotModelled(InputDecodeError):
    """The reader stopped at a member it has no reading for (kind "opaque"). The bits in front of it were as expected:
    what stands in front of it was read whole. Where the member ends cannot be known."""


# What reading a message that is not as expected can raise. The exception carries `partial`, what was read until then.
_READ_ERRORS = (ValueError, EOFError, IndexError, OverflowError)


def read_varint(r: BitReader) -> int:
    """UE SerializeIntPacked: bytes of (value7 << 1) | more."""
    value, shift = 0, 0
    while True:
        b = r.read_bits(8)
        value |= (b >> 1) << shift
        shift += 7
        if not b & 1:
            return value
        if shift > 35:
            raise InputDecodeError("varint too long")


class _Q:
    """The reader state of 149e91dd0: answers 'changed?' questions from run-length codes."""

    def __init__(self, r: BitReader) -> None:
        self.r = r
        self.count = 0          # +0x3c: further 'unchanged' answers owed
        self.pending = False    # +0x40: after the countdown, answer 'changed' without reading

    def bit(self) -> int:
        return self.r.read_bit()

    def __call__(self) -> bool:
        if self.count:
            self.count -= 1
            return False
        if self.pending:
            self.pending = False
            return True
        r = self.bit
        if r():
            return True
        for skip_then_changed in (1, 3, 2, 5, 4):          # bits 2..6
            if r():
                self._owe(skip_then_changed, True)
                return False
        if r():                                             # bit 7 = 1
            if not r():                                     # bit 8 = 0
                if r():
                    self._owe(7, True); return False
                if r():
                    self._owe(9, True); return False
                self._owe(12, False); return False
            if not r():                                     # bit 9 = 0
                if r():
                    self._owe(11, True); return False
                self._owe(15, False); return False
            if r():
                self._owe(14, True); return False
            n = self._small()
            self._owe(n + 16, False)
            return False
        if r():
            self._owe(6, True); return False
        if r():
            self._owe(10, True); return False
        if r():
            self._owe(8, True); return False
        self._owe(13, False)
        return False

    def _owe(self, unchanged: int, then_changed: bool) -> None:
        """This answer and unchanged-1 more are 'unchanged'; then 'changed' if then_changed."""
        self.count = unchanged - 1
        self.pending = then_changed

    def _small(self) -> int:                                # 149e8e900
        if self.bit():
            if self.bit():
                return 0
            return self.r.read_bits(8)
        return self.r.read_bits(4)


def _signed(r: BitReader, width: int) -> int:
    neg = r.read_bit()
    v = r.read_bits(width)
    return -v if neg else v


def _read_delta(r: BitReader, code: int) -> int:
    """Delta against the baseline, by primitive code (149e9d6a0)."""
    if code in (1, 5):                                      # int8: 0 s 4 | 10 s 8
        if not r.read_bit():
            return _signed(r, 4)
        if r.read_bit():
            raise InputDecodeError("int8 delta prefix 11")
        return _signed(r, 8)
    if code in (2, 6):                                      # int16: 0 s 4 | 1 (0 s 8 | 10 s 16)
        if not r.read_bit():
            return _signed(r, 4)
        if not r.read_bit():
            return _signed(r, 8)
        if r.read_bit():
            raise InputDecodeError("int16 delta prefix 111")
        return _signed(r, 16)
    if code in (3, 7):                                      # int32: 0 s 8 | 1 (0 s 16 | 10 s 32)
        if not r.read_bit():
            return _signed(r, 8)
        if not r.read_bit():
            return _signed(r, 16)
        if r.read_bit():
            raise InputDecodeError("int32 delta prefix 111")
        return _signed(r, 32)
    if code in (4, 8):                                      # int64: 0 s 8 | 1 (0 s 16 | 1 (0 s 32 | 10 s 64))
        if not r.read_bit():
            return _signed(r, 8)
        if not r.read_bit():
            return _signed(r, 16)
        if not r.read_bit():
            return _signed(r, 32)
        if r.read_bit():
            raise InputDecodeError("int64 delta prefix 1111")
        return _signed(r, 64)
    raise InputDecodeError(f"no delta code {code}")


def _read_float(r: BitReader) -> float:                    # 149e8f370
    import struct
    if not r.read_bit():
        return struct.unpack("<f", struct.pack("<I", r.read_bits(32)))[0]
    if r.read_bit():
        return float(r.read_bits(8) - 128)
    if not r.read_bit():
        if r.read_bit():
            raise InputDecodeError("float code 1001")
        return 0.0
    return -1.0 if r.read_bit() else 1.0                    # constants at 14bfbe700 / 14bfd6ee0 (assumed 1, -1)


def _read_array_len_delta(r: BitReader) -> int:            # 146f33150
    if not r.read_bit():
        return _signed(r, 4)
    if not r.read_bit():
        return _signed(r, 8)
    if r.read_bit():
        raise InputDecodeError("array length prefix 111")
    return _signed(r, 32)


# --- the types --------------------------------------------------------------------------------------------
# (name, kind, extra): kind "int" with prim code, "float", "bool", "struct" with member list, "bits" (bit array),
# "text", "array" of a member list, ("int", code), ("text", None), ("asset", None) or ("entity", None), "typed" (a value of one
# of the game's own types, window_actions.py), "asset" (the 64-bit number of a file, producer.ds_asset_id), "entity" (its number),
# "optional" of a (kind, extra), None when it is not set, "map" with its key's (kind, extra): {key: value}, each value a
# "typed" one in its box (_Reader.map), "opaque" (unchanged only).
BOX_STRUCT, BOX_WRAPPER = 32, 0x3E2BAB22                    # the same two numbers the server writes: inventory.AnyValue
DEEPEST = 16                                                # typed values inside one another; the deepest one seen is 4
FRAME_NUMBER = [("Value", "int", 3)]
PLAYER_SIM_INPUT = [
    ("Buttons", "bits", None),
    ("RotationPitch", "int", 6), ("RotationYaw", "int", 6), ("RotationRoll", "int", 6),
    ("CursorWSRotationPitch", "int", 6), ("CursorWSRotationYaw", "int", 6), ("CursorWSRotationRoll", "int", 6),
    ("ThrottleX", "int", 1), ("ThrottleY", "int", 1), ("ThrottleZ", "int", 1),
]
INPUT_COMMAND = [      # Alta::FInputCommand, members 4 and 5 masked out by 148c26390
    ("Frame", "struct", FRAME_NUMBER),
    ("Input", "struct", PLAYER_SIM_INPUT),
    ("RewindSeconds", "float", None),
    ("Flags", "int", 5),
    ("ImguiInputEvents", "opaque", None),
    ("DSSyncHash", "struct", [("Value", "int", 8)]),
    ("ButtonPressCounts", "array", ("int", 5)),
]
# Alta::FDSNodeHandle: which entity, which script instance on it, which state of that script.
NODE_ID = [("Data", "struct", [("EntityId", "int", 7), ("InstanceId", "int", 3), ("NodeIndex", "int", 6)])]
USER_WIDGET_INPUT = [  # Alta::FUserWidgetInput: a click, or another event of a window the game shows
    ("NodeId", "struct", NODE_ID),
    ("PulseName", "text", None),
    ("Parameters", "array", ("text", None)),
]
CLIENT_ONLY_EXIT = [   # Alta::FClientOnlyExitInput
    ("SourceNodeId", "struct", NODE_ID),
    ("Data", "typed", None),
    ("LinkIndex", "int", 3),
]
ONE_SHOT = [           # Alta::FPendingOneShotInputs
    ("Id", "int", 7),
    ("Frame", "struct", FRAME_NUMBER),
    ("UserWidgetInputs", "array", USER_WIDGET_INPUT),
    ("ClientOnlyExitInputs", "array", CLIENT_ONLY_EXIT),
]


def _default(members) -> dict:
    out = {}
    for name, kind, extra in members:
        out[name] = (_default(extra) if kind == "struct" else 0.0 if kind == "float" else {} if kind == "map" else
                     [] if kind in ("bits", "array") else "" if kind == "text" else None if kind in ("typed", "optional") else 0)
    return out


def _bits_words(words: list[int]) -> str:
    return ",".join(f"{w:08x}" for w in words)


class _Reader:
    def __init__(self, r: BitReader) -> None:
        self.r = r
        self.q = _Q(r)
        self.depth = 0          # typed values inside one another, counted by typed()

    def members(self, members, base: dict) -> dict:
        out = dict(base)
        for name, kind, extra in members:
            try:
                out[name] = self.member(name, kind, extra, base[name])
            except _READ_ERRORS as e:
                out[name] = getattr(e, "partial", out[name])     # as far as it was read
                e.partial = out
                e.member = name                                  # on the way out the outermost one stays: InputPacket.member
                raise
        return out

    def member(self, name: str, kind: str, extra, base):
        if kind == "struct":
            return self.members(extra, base) if self.q() else base
        if kind == "bits":
            return self.bits(base)
        if kind == "text":
            return self.text(base)
        if kind == "array":
            return self.array(base, extra)
        if kind == "optional":                             # 149e9d570: set or unset changed? Then the value's own question
            if (base is None) != self.q():
                return None
            return self.member(name, *extra, _default([(name, *extra)])[name] if base is None else base)
        if not self.q():
            return base
        if kind == "int":
            return base + _read_delta(self.r, extra)
        if kind == "float":
            return _read_float(self.r)
        if kind == "bool":
            return self.r.read_bit()
        if kind == "asset":                                # 149e9e190: 8 raw bytes (the helper 14d794dd0 answers "no" for a NetId)
            if not self.q():                               # and one more question, as an entity has: without it every asset
                return base                                # came out doubled and the rest was lost (MEASURED, run 021645)
            return self.r.read_bits(32) | self.r.read_bits(32) << 32
        if kind == "entity":                               # Alta::FEntityId in its wrapper: the wrapper's question, its own
            return base + _read_delta(self.r, 7) if self.q() else base
        if kind == "typed":
            return self.typed(name)
        if kind == "map":
            return self.map(name, base or {}, extra)
        raise NotModelled(f"{name} changed: not modelled (bit {self.r._pos})")

    def map(self, name: str, base: dict, key) -> dict:
        """A script map (writer 149e9af40) -> {key: value}: "one more", the key, the value in its box, until a no; then a
        second pass over the map as it was before, closed by one more no. READ in the writer: the two passes and their two
        closing answers; what it writes for one entry is in two functions that are not decompiled (149e8df00, 149e8e240).
        MEASURED 24 December 2026 for the first pass: the nine records of the Challenges window in runs
        respond-20261224-141647 and respond-20261224-011759 (three different ones) read to their last bit this way, and the
        server writes its own maps to the game in the same order (challenge_list.AssetMap). The second pass names what was
        taken out; a one-shot has nothing before it, so it is always empty here, and a yes there is refused, not guessed."""
        out, k = dict(base), None
        try:
            while self.q():
                k = None
                k = self.member(name, *key, 0)
                out[k] = self.box(name)
            if self.q():
                raise InputDecodeError(f"{name}: an entry taken out of a map: not modelled (bit {self.r._pos})")
        except _READ_ERRORS as e:
            if k is not None and k not in out and hasattr(e, "partial"):
                out[k] = e.partial                              # the value that was being read, as far as it was read
            e.partial = out
            raise
        return out

    def box(self, name: str):
        """The box a script map keeps a value in (Alta::FDSPropertyGenericValue; writers 149e9ebc0 and 149e9d870): the box
        changed, its kind changed, the kind's number; the pointer in it changed, its type changed, one bit "there is a
        value", the 32 bits of the wrapper's type; then the value. Kind 32, a value of one of the game's own types behind
        the wrapper 3e2bab22, is the only one the game was ever seen to send; anything else is refused. An empty box gives
        None (READ, never seen)."""
        if not (self.q() and self.q()):
            raise InputDecodeError(f"{name}: a map's value without its kind: not modelled (bit {self.r._pos})")
        kind = _read_array_len_delta(self.r)
        if kind != BOX_STRUCT:
            raise InputDecodeError(f"{name}: a map's value of kind {kind}: not modelled (bit {self.r._pos})")
        if not self.q():
            return None             # an empty box. READ 149e9d870: no type here and none before: one "unchanged", no more
        if not self.q():
            raise InputDecodeError(f"{name}: a map's value without its type: not modelled (bit {self.r._pos})")
        if not self.r.read_bit():
            return None             # READ in the same place: a type that became none. Cannot be in a one-shot; never seen
        wrapper = self.r.read_bits(32)
        if wrapper != BOX_WRAPPER:
            raise InputDecodeError(f"{name}: a map's value behind the wrapper {wrapper:08x}: not modelled (bit {self.r._pos})")
        return self.member(name, "typed", None, None)

    def text(self, base: str) -> str:                      # 149e9dff0, its length 148360970
        if not self.q():
            return base
        if not self.r.read_bit():
            return ""
        if not self.r.read_bit():
            n = self.r.read_bits(8)
        elif not self.r.read_bit():
            n = self.r.read_bits(16)
        elif not self.r.read_bit():
            n = self.r.read_bits(32)
        else:
            n = 0
        if n * 16 > self.r.bits_left:
            raise InputDecodeError(f"text of {n} characters, more than the message holds (bit {self.r._pos})")
        return self.r.read_bytes(2 * n).decode("utf-16-le", "replace")

    def typed(self, name: str) -> dict:
        """Alta::FDSStruct, a value of one of the game's own types (149e9c780): its Data changed, its type changed, the
        type store, the type's number; then the members of that type, each a difference from 0. Raises for a type that
        window_actions.py does not list, with its number in `partial`."""
        if self.q() and self.q():
            if self.depth >= DEEPEST:                          # without end: only a message read out of step does that
                raise InputDecodeError(f"{name}: more than {DEEPEST} values inside one another (bit {self.r._pos})")
            store = 0
            if not self.r.read_bit():
                store = _signed(self.r, 1)
            elif not (self.r.read_bit() and self.r.read_bit()):
                raise InputDecodeError(f"{name}: type store (bit {self.r._pos})")
            number = _read_delta(self.r, 8) & 0xffffffffffffffff
            value = {"TypeStore": store, "Type": f"{number:016x}"}
            from . import window_actions
            known = window_actions.lookup(value["Type"])
            try:
                if known is None:
                    raise InputDecodeError(f"{name} is a value of the game's type {number:016x}, whose members are not "
                                           f"known here (bit {self.r._pos})")
                value["Name"], members = known
                self.depth += 1
                try:
                    value["Value"] = self.members(members, _default(members))
                finally:
                    self.depth -= 1
            except _READ_ERRORS as e:
                if hasattr(e, "partial"):
                    value["Value"] = e.partial
                e.partial = value
                raise
            return value
        raise InputDecodeError(f"{name} changed, but not its type: not modelled (bit {self.r._pos})")

    def array(self, base: list, elem) -> list:
        """149e9cbd0: array scope; length changed? (+ delta); tail scope; head elements."""
        if not self.q():
            return base
        n_base = len(base)
        n = n_base + _read_array_len_delta(self.r) if self.q() else n_base
        if n < 0 or n > 4096:
            raise InputDecodeError(f"array length {n}")
        prim = isinstance(elem, tuple)                      # ("int", code), ("text", None), ("asset", None): plain elements
        text = prim and elem[0] == "text"
        zero = "" if text else 0 if prim else _default(elem)
        other = prim and elem[0] in ("asset", "entity", "float", "bool")

        def visit(b):
            if text:
                return self.text(b)
            if other:
                return self.member("", *elem, b)
            if prim:
                return b + _read_delta(self.r, elem[1]) if self.q() else b
            return self.members(elem, b) if self.q() else dict(b)

        # Tail scope: elements compared from the end (new index i against baseline index j) until one changes;
        # that one is written inside this scope. Then the head, elements 0..i-1, against baseline 0..i-1.
        out = [None] * n
        i, j = n, n_base
        if self.q():
            while i > 0 and j > 0:
                i -= 1; j -= 1
                out[i] = visit(base[j])
                if out[i] != base[j]:
                    break
            else:
                raise InputDecodeError("array tail scope changed but no element did")
        else:
            while i > 0 and j > 0:
                i -= 1; j -= 1
                out[i] = base[j]
        for k in range(i):
            try:
                out[k] = visit(base[k] if k < n_base else zero)
            except _READ_ERRORS as e:
                e.partial = out[:k] + ([e.partial] if hasattr(e, "partial") else [])
                raise
        return out

    def bits(self, base: list[int]) -> list[int]:          # 149e9c340: scope, count, words, bytes
        if not self.q():
            return base
        if self.q():                                        # bit count changed: whole array (14649e660)
            nbits = self.r.read_bits(32)
            return [self.r.read_bits(32) for _ in range((nbits + 31) // 32)]
        words = list(base)
        for i in range(len(words)):
            if self.q():
                w = words[i]
                for k in range(4):
                    if self.q():
                        w = (w & ~(0xff << (8 * k))) | (self.r.read_bits(8) << (8 * k))
                words[i] = w
        return words

    def value(self, members, base: dict) -> dict:
        """One value written by 149e9edd0: its first bit (WriteBit(param_7), 0 here: untagged writer),
        then 149e91270 with count 1: Q1 whole, Q2 element, members, end."""
        if self.r.read_bit():
            raise InputDecodeError(f"tagged value (bit {self.r._pos}): not modelled")
        self.q = _Q(self.r)
        if not self.q():
            return dict(base)
        if not self.q():
            raise InputDecodeError("element unchanged inside a changed value")
        out = self.members(members, base)
        try:
            if self.q.count:
                raise InputDecodeError("unchanged answers left over at the end")
            if not self.q.pending and not self.r.read_bit():
                raise InputDecodeError(f"missing end bit (bit {self.r._pos})")
        except _READ_ERRORS as e:
            e.partial = out         # every member was read and the end is not as expected: kept as "read in part", not
            raise                   # dropped. A one-shot that is dropped is never confirmed, and the game repeats it
        return out


@dataclass
class InputPacket:
    header: int
    num_bits: int
    compressed: bool
    commands: list[dict] = field(default_factory=list)
    one_shots: list[dict] = field(default_factory=list)
    leftover_bits: int = 0
    # Set when the message could not be read to its end. What stands before the trouble is in the lists above.
    problem: str | None = None               # where and what
    problem_bit: int = 0
    part: str = ""                           # the part with the trouble: "header", "command", "one-shot" or "end"
    part_bit: int = 0                        # where that part starts
    unfinished: dict | None = None           # what was read of it
    unread: str = ""                         # the message from part_bit on, as bits in reading order
    member: str = ""                         # the member of that command or one-shot in which the reading stopped
    no_reading: bool = False                 # it stopped at a member without a reading (NotModelled), not at bits that
    #                                          were not as expected: the members in front of `member` were read whole
    new_one_shots: list[dict] = field(default_factory=list)      # set by InputTracker: the ones not seen before


def read_input_packet(payload: bytes, nbits: int, count_kind: str = "varint") -> InputPacket:
    """One message, as far as it can be read; never raises for what is in it (see InputPacket.problem)."""
    r = BitReader(payload, nbits)
    pkt = InputPacket(0, 0, False)
    count_of = read_varint if count_kind == "varint" else _read_packed2
    where, pkt.part = "the start", "header"
    try:
        pkt.header = read_varint(r)
        pkt.num_bits = n = read_varint(r)
        if r.bits_left < n:
            raise InputDecodeError(f"NumBits {n} > {r.bits_left} left")
        end = r._pos + n
        r._numbits = end                     # nothing is read behind the bits the message says it has
        pkt.compressed = bool(r.read_bit())
        if pkt.compressed:
            pkt.leftover_bits, pkt.part = end - r._pos, ""
            return pkt
        rd = _Reader(r)
        where, pkt.part, pkt.part_bit = "the number of commands", "command", r._pos
        count = count_of(r)
        if count > 64:
            raise InputDecodeError(f"command count {count}")
        base = _default(INPUT_COMMAND)
        base["Input"]["Buttons"] = []
        for k in range(count):
            where, pkt.part_bit = f"command {k + 1} of {count}", r._pos
            base = rd.value(INPUT_COMMAND, base)
            pkt.commands.append(base)
        where, pkt.part, pkt.part_bit = "the number of one-shots", "one-shot", r._pos
        shots = count_of(r)
        if shots > 64:
            raise InputDecodeError(f"one-shot count {shots}")
        for k in range(shots):
            where, pkt.part_bit = f"one-shot {k + 1} of {shots}", r._pos
            pkt.one_shots.append(rd.value(ONE_SHOT, _default(ONE_SHOT)))
        where, pkt.part, pkt.part_bit = "the end", "end", r._pos
        pkt.leftover_bits = end - r._pos
        pkt.part = ""
    except _READ_ERRORS as e:
        pkt.problem, pkt.problem_bit = f"{where}: {e or type(e).__name__}", r._pos
        partial = getattr(e, "partial", None)
        pkt.unfinished = partial if isinstance(partial, dict) else None
        pkt.member, pkt.no_reading = getattr(e, "member", ""), isinstance(e, NotModelled)
        pkt.unread = bits_text(payload, pkt.part_bit, nbits)
    return pkt


def bits_text(payload: bytes, start: int, end: int) -> str:
    """Bits start to end of a message as 0 and 1, in the order they are read."""
    n = min(end, 8 * len(payload)) - start
    if n <= 0:
        return ""
    return format(int.from_bytes(payload, "little") >> start & (1 << n) - 1, f"0{n}b")[::-1]


def decode_input_packet(payload: bytes, nbits: int, count_kind: str = "varint") -> InputPacket:
    """One message, whole; InputDecodeError when it cannot be read to its end."""
    pkt = read_input_packet(payload, nbits, count_kind)
    if pkt.problem:
        raise InputDecodeError(pkt.problem)
    return pkt


def _read_packed2(r: BitReader) -> int:
    k = r.read_bits(2)
    return r.read_bits(8 * (k + 1))


# --- following the stream ---------------------------------------------------------------------------------------
ANGLE = 360.0 / 65536.0          # rotations are int16 angle units


def button_bits(words: list[int]) -> list[int]:
    return [32 * i + b for i, w in enumerate(words) for b in range(32) if (w >> b) & 1]


def describe(cmd: dict) -> str:
    """One line for a command: buttons held, movement throttle, look and cursor rotation."""
    i = cmd["Input"]
    held = button_bits(i["Buttons"])
    # Action names for the held bits, when the name table is there (ds/world/input_actions.py).
    from . import input_actions
    named = f" ({', '.join(input_actions.held_names(held))})" if held and input_actions.ACTIONS else ""
    moving = input_actions.throttle_words(i["ThrottleX"], i["ThrottleY"], i["ThrottleZ"])
    parts = [f"frame {cmd['Frame']['Value']}",
             "buttons " + (",".join(map(str, held)) if held else "none") + named,
             f"throttle x{i['ThrottleX']:+d} y{i['ThrottleY']:+d} z{i['ThrottleZ']:+d}" + (f" ({moving})" if moving else ""),
             f"look pitch {i['RotationPitch'] * ANGLE:+.1f} yaw {i['RotationYaw'] * ANGLE:+.1f}"]
    if i["RotationRoll"]:
        parts.append(f"roll {i['RotationRoll'] * ANGLE:+.1f}")
    if (i["CursorWSRotationPitch"], i["CursorWSRotationYaw"]) != (i["RotationPitch"], i["RotationYaw"]):
        parts.append(f"cursor pitch {i['CursorWSRotationPitch'] * ANGLE:+.1f} "
                     f"yaw {i['CursorWSRotationYaw'] * ANGLE:+.1f}")
    if cmd["Flags"]:
        parts.append(f"flags {cmd['Flags']:#x}")
    return ", ".join(parts)


def _node_words(node: dict) -> str:
    at = node["Data"]
    return f"entity {at['EntityId']}, script instance {at['InstanceId']}, state {at['NodeIndex']}"


def describe_one_shot(shot: dict) -> str:
    """One line for a one-shot. What was typed into a window stays out of it: only how many texts came along."""
    from . import window_actions
    parts = []
    for click in shot["UserWidgetInputs"]:
        with_ = f" with {len(click['Parameters'])} text(s)" if click["Parameters"] else ""
        parts.append(f"{click['PulseName'] or 'an event without a name'}{with_} on {_node_words(click['NodeId'])}")
    for act in shot["ClientOnlyExitInputs"]:
        data = act.get("Data")
        parts.append(f"an action from {_node_words(act['SourceNodeId'])}"
                     + (f": {window_actions.words(data)}" if data and data.get("Name") else
                        f", with a value of the game's type {data['Type']}" if data else ""))
    return (f"{shot['Id']} (frame {shot['Frame']['Value']}): " + ("; ".join(parts) or "nothing in it")
            + ("; not read to its end" if shot.get("Unread") else ""))


class InputTracker:
    """Decodes every channel-3 message from the game and keeps the newest input command.

    feed() returns the log lines worth printing: a line whenever the buttons, throttle or flags change, and
    for look-only changes at most one line a second. Packets repeat unacknowledged commands, so only
    commands with a newer frame count as new. The same goes for the one-shots (window clicks), by their Id: the new ones
    are in the packet's new_one_shots. last_one_shot is the highest Id seen, also of one that could not be read to its
    end: once it is confirmed the game drops it, and the ones behind it can be read."""

    MOST_FRAMES_AHEAD = 3600             # one minute: a frame number read out of step is almost always further off
    ACTED_ON = ("Frame", "Input", "RewindSeconds", "Flags")      # of a command; its other members only reach the logs
    MOST_CLICKS_AHEAD = 1000             # the Ids of the one-shots rise by one, and the game keeps at most 64 waiting

    def __init__(self, clock=None) -> None:
        import time
        self.clock = clock or time.monotonic
        self.decoded = 0
        self.failed = 0                  # nothing in it could be used
        self.partly = 0                  # read up to a point, and used up to there
        self.compressed = 0
        self.new_commands = 0
        self.one_shots = 0
        self.last_one_shot = 0
        self.last_frame = -1
        self.latest: dict | None = None
        self._last_key = None
        self._last_look_line = 0.0
        self._last_look = None

    def _believable(self, commands: list[dict]) -> list[dict]:
        """Of a message with trouble in it: the commands whose frame numbers follow on from what was there before. One
        wrong frame number far ahead would make every real command after it look old."""
        good, last = [], self.last_frame
        for c in commands:
            frame = c["Frame"]["Value"]
            if frame <= 0 or (good and frame <= good[-1]["Frame"]["Value"]) or (
                    last >= 0 and abs(frame - last) > self.MOST_FRAMES_AHEAD):
                break
            good.append(c)
        return good

    def _half_command(self, pkt: InputPacket) -> dict | None:
        """The command the reading stopped in, when it stopped at a member without a reading and everything the server
        acts on stands in front of that member: its frame, keys and look were read whole, so they count like any
        command's, and its frame is confirmed. Then the game drops it, and what stood behind it (the commands after it,
        the clicks) is first in its next message. "NotRead" names the members that keep the values of the command before:
        they were not read. Any other trouble in a command (bits that are not as expected) proves nothing: None."""
        if pkt.part != "command" or not pkt.no_reading or not pkt.unfinished:
            return None
        names = [name for name, _kind, _extra in INPUT_COMMAND]
        if pkt.member not in names or any(name in self.ACTED_ON for name in names[names.index(pkt.member):]):
            return None
        return dict(pkt.unfinished, NotRead=names[names.index(pkt.member):])

    def _new_one_shots(self, pkt: InputPacket) -> list[dict]:
        # A wrong Id far ahead would make every real click after it look old. The first one after a join may be any: the
        # game goes on counting when it joins again.
        last = self.last_one_shot
        most = last + self.MOST_CLICKS_AHEAD if last else 1_000_000
        new = [s for s in pkt.one_shots if last < s["Id"] <= most]
        half = pkt.unfinished if pkt.part == "one-shot" else None
        if half and last < half["Id"] <= most:
            new.append(dict(half, Unread=pkt.unread))
        if new:
            self.last_one_shot = max(s["Id"] for s in new)
        self.one_shots += len(new)
        return new

    def feed(self, payload: bytes, nbits: int) -> tuple[InputPacket, list[dict], list[str], str | None]:
        """-> (packet, the commands that are new, log lines, error text or None). With an error text the packet and the
        commands are what could be read in front of the trouble; it may be nothing. The command the trouble is in is
        among the commands when its frame, keys and look stand in front of the trouble (_half_command)."""
        pkt = read_input_packet(payload, nbits)
        if pkt.compressed:
            self.decoded += 1
            self.compressed += 1
            self.newest = pkt, []
            return pkt, [], [], None
        if pkt.leftover_bits and not pkt.problem:
            pkt.problem, pkt.problem_bit = f"{pkt.leftover_bits} bits left over", pkt.part_bit
            pkt.part, pkt.unread = "end", bits_text(payload, pkt.part_bit, nbits)
        commands = pkt.commands
        if pkt.problem:
            half = self._half_command(pkt)
            commands = self._believable(pkt.commands + [half] if half else pkt.commands)
            if half and commands and commands[-1] is half:
                pkt.problem += "; its frame, keys and look stood in front of that and are used"
        pkt.new_one_shots = self._new_one_shots(pkt)
        if not pkt.problem:
            self.decoded += 1
        elif commands:
            self.partly += 1
        else:
            self.failed += 1
        fresh = [c for c in commands if c["Frame"]["Value"] > self.last_frame]
        lines = []
        for c in fresh:
            self.last_frame = c["Frame"]["Value"]
            self.new_commands += 1
            self.latest = c
            i = c["Input"]
            key = (tuple(i["Buttons"]), i["ThrottleX"], i["ThrottleY"], i["ThrottleZ"], c["Flags"])
            look = (i["RotationPitch"], i["RotationYaw"], i["RotationRoll"])
            now = self.clock()
            if key != self._last_key:
                lines.append(describe(c))
                self._last_look_line = now
            elif look != self._last_look and now - self._last_look_line >= 1.0:
                lines.append(describe(c))
                self._last_look_line = now
            self._last_key, self._last_look = key, look
        self.newest = pkt, fresh             # for the decode log
        return pkt, fresh, lines, pkt.problem
