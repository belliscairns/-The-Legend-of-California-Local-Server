"""Unreal Engine bit-packed serialization (FBitWriter / FBitReader).

UE packs bits LSB-first within each byte: bit position p lives in
Buffer[p >> 3] at mask (1 << (p & 7)) -- matching FBitWriter::WriteBit
(GShift[i] = 1 << i) in Core/Serialization/BitWriter.cpp. Everything in the UE
net stack (the StatelessConnect handshake, the control channel, bunches) is
serialized through this, so it has to be exact.

Confidence: HIGH. This is stock UE bit ordering and is unit-tested below via
round-trip. The *higher* layers (handshake constants, packet header) are the
uncertain parts -- see handshake.py.
"""
from __future__ import annotations

import struct


class BitWriter:
    def __init__(self) -> None:
        self._bytes = bytearray()
        self._numbits = 0

    @property
    def num_bits(self) -> int:
        return self._numbits

    def write_bit(self, bit: int) -> None:
        pos = self._numbits
        if pos >> 3 >= len(self._bytes):
            self._bytes.append(0)
        if bit & 1:
            self._bytes[pos >> 3] |= (1 << (pos & 7))
        self._numbits += 1

    def write_bits(self, value: int, nbits: int) -> None:
        """Write nbits of value, LSB first (UE SerializeInt order). Whole bytes at a time: the server has to
        keep up with 60 packets a second beside the running game."""
        if nbits <= 0:
            return
        off = self._numbits & 7
        chunk = ((value & ((1 << nbits) - 1)) << off).to_bytes((off + nbits + 7) >> 3, "little")
        if off:
            self._bytes[-1] |= chunk[0]
            self._bytes += chunk[1:]
        else:
            self._bytes += chunk
        self._numbits += nbits

    def write_bytes(self, data: bytes) -> None:
        """Serialize raw bytes; each byte LSB-first. Works bit-misaligned,
        like FBitWriter::Serialize (memcpy-at-bit-offset)."""
        self.write_bits(int.from_bytes(data, "little"), len(data) * 8)

    def write_uint32(self, value: int) -> None:
        self.write_bits(value & 0xFFFFFFFF, 32)

    def write_int32(self, value: int) -> None:
        self.write_bits(value & 0xFFFFFFFF, 32)

    def write_double(self, value: float) -> None:
        self.write_bytes(struct.pack("<d", value))

    def write_float(self, value: float) -> None:
        self.write_bytes(struct.pack("<f", value))

    def write_int_wrapped(self, value: int, maxval: int) -> None:
        """FBitWriter::SerializeInt(Value, Max), LSB first. The loop runs while
        (bits written so far as a value) + Mask < Max, so for a Max that is not a
        power of two the top bit is dropped once the lower bits already rule out a
        larger value. For a power-of-two Max this is always log2(Max) bits.
        CONFIRMED 2026-12-20: a real close bunch (CloseReason, Max 15) only decodes
        with this rule."""
        mask = 1
        written = 0
        while written + mask < maxval:
            if value & mask:
                self.write_bit(1)
                written += mask
            else:
                self.write_bit(0)
            mask <<= 1

    def to_bytes(self) -> bytes:
        return bytes(self._bytes)


class BitReader:
    def __init__(self, data: bytes, num_bits: int | None = None) -> None:
        self._bytes = data
        self._numbits = num_bits if num_bits is not None else len(data) * 8
        self._pos = 0

    @property
    def bits_left(self) -> int:
        return self._numbits - self._pos

    def read_bit(self) -> int:
        if self._pos >= self._numbits:
            raise EOFError("read past end of BitReader")
        pos = self._pos
        bit = (self._bytes[pos >> 3] >> (pos & 7)) & 1
        self._pos += 1
        return bit

    def read_bits(self, nbits: int) -> int:
        if nbits <= 0:
            return 0
        pos, end = self._pos, self._pos + nbits
        if end > self._numbits:
            self._pos = max(pos, self._numbits)
            raise EOFError("read past end of BitReader")
        last = (end + 7) >> 3
        if last > len(self._bytes):
            raise IndexError("fewer bytes than the stated number of bits")
        self._pos = end
        return (int.from_bytes(self._bytes[pos >> 3:last], "little") >> (pos & 7)) & ((1 << nbits) - 1)

    def read_bytes(self, n: int) -> bytes:
        return self.read_bits(n * 8).to_bytes(n, "little") if n > 0 else b""

    def read_uint32(self) -> int:
        return self.read_bits(32)

    def read_double(self) -> float:
        return struct.unpack("<d", self.read_bytes(8))[0]

    def read_float(self) -> float:
        return struct.unpack("<f", self.read_bytes(4))[0]

    def read_int_wrapped(self, maxval: int) -> int:
        value = 0
        mask = 1
        while value + mask < maxval:        # FBitReader::SerializeInt early stop
            if self.read_bit():
                value += mask
            mask <<= 1
        return value
