"""UE NetConnection packet framing (PacketHandler prefix + FNetPacketNotify
header + packet info + trailer) for AltaClient (UE 5.6, EngineNetworkVersion 42).

Source of truth: project-status/04-network-protocol/PACKET_FRAMING.md sections 2-6. That doc
was statically recovered from the client binary and every field is tagged there
(SEEN = disassembly at a cited VA). The bunch bits themselves are NOT built here:
callers pass already-encoded bunch bytes + bit count (BUNCH_FRAMING.md / bunch
and control modules).

Wire order, first bit on the wire first, UE LSB-first bit order (bitio.py):

  [MagicHeader M bits]       net.MagicHeader, default empty, so M = 0
  [SessionID 2][ClientID 3]  StatelessConnect, present when handshake version >= 3 (this build: 4)
  [bHandshakePacket 1] = 0   1 would mean a handshake packet (handshake.py)
  [AESGCM marker 8] = 0x00   ALWAYS present: the client always loads AESGCMHandlerComponent;
                             0x00 = unencrypted. A non-zero byte 0 = encrypted (IV|tag|ciphertext),
                             which is not supported here.
  [PackedHeader u32]         ((Seq&0x3FFF)<<18) | ((AckedSeq&0x3FFF)<<4) | ((W-1)&0xF)
  [History W x u32]          W in 1..8 (256-bit max sequence history)
  [bHasPacketInfoPayload 1]  1 on the first packet of a frame
    [JitterClockTimeMS 10]   SerializeInt(max=1024); 1023 = "no send in the last second"
    [bHasServerFrameTime 1]
    [FrameTimeByte 8]        server->client only, and only if bHasServerFrameTime
  [bunch bits ...]           supplied by the caller
  [NC terminator 1] = 1      UNetConnection::FlushNet
  [PH terminator 1] = 1      PacketHandler::Outgoing
  [zero pad to byte]         a receiver rejects a datagram whose last byte is 0x00

There is no CRC, checksum or magic trailer.

Worked example (PACKET_FRAMING.md section 4; codex-1's test asserts it):
  S=0, C=0, Seq=1, Ack=0, W=1, history=[0], jitter=1023, F=0, empty bunch
  -> 92 bits -> bytes 00 00 00 00 01 00 00 00 00 C0 FF 0D
  i.e. PacketCodec(PacketFraming(session_id=0, client_id=0)).encode(
           seq=1, acked_seq=0, history=[0], jitter_ms=1023,
           has_server_frame_time=False) == bytes.fromhex("000000000100000000c0ff0d")
  (12 bytes: 00 00 00 00 01 00 00 00 00 C0 FF 0D)

Residual UNKNOWNs (PACKET_FRAMING.md section 7, loopback capture confirms):
  U1 runtime net.MagicHeader (expected empty); U2 negotiated handshake version
  (expected 4); U3 initial OutSeq after the handshake (initial_out_seq below);
  U5 marker byte always present (expected yes); U6 whether the client sets
  bHasServerFrameTime.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .bitio import BitReader, BitWriter

SEQ_BITS = 14
SEQ_MASK = (1 << SEQ_BITS) - 1          # 0x3FFF
SEQ_HALF = 1 << (SEQ_BITS - 1)          # 0x2000: diffs >= this are "old"
PACKED_SEQ_SHIFT = 18
PACKED_ACK_SHIFT = 4
PACKED_WORDCOUNT_MASK = 0xF
HISTORY_WORD_BITS = 32
MAX_HISTORY_WORDS = 8                   # 256-bit MaxSequenceHistoryLength
JITTER_MAX = 1024                       # SerializeInt max -> 10 bits
JITTER_INVALID = 1023
FRAME_TIME_BITS = 8
AESGCM_PLAIN_MARKER = 0x00


class PacketError(ValueError):
    """A datagram that a UE receiver would drop."""


@dataclass
class PacketFraming:
    magic_header_bits: int = 0           # net.MagicHeader default empty (U1)
    magic_header_value: int = 0
    # StatelessConnect per-packet ids (handshake version >= 3). This build's join log:
    # server SessionID 0, client ClientID 1.
    session_id: int = 0
    client_id: int = 1
    handshake_version: int = 4           # >= 3 -> SessionID/ClientID bits present
    session_id_bits: int = 2
    client_id_bits: int = 3
    aesgcm_loaded: bool = True           # client always loads it -> 0x00 marker byte
    # FNetPacketNotify
    seq_bits: int = SEQ_BITS
    ack_seq_bits: int = SEQ_BITS
    history_word_bits: int = HISTORY_WORD_BITS
    max_history_words: int = MAX_HISTORY_WORDS
    # Bunch-layer hints kept for callers (bunch layout is BUNCH_FRAMING.md, not here).
    chindex_bits_max: int = 1 << 16
    control_channel_index: int = 0

    @property
    def has_id_bits(self) -> bool:
        return self.handshake_version >= 3


@dataclass
class UnwrappedPacket:
    """Result of PacketCodec.unwrap_packet."""
    is_handshake: bool = False
    session_id: int = 0
    client_id: int = 0
    seq: int = 0
    acked_seq: int = 0
    history: list[int] = field(default_factory=list)
    has_packet_info: bool = False
    jitter_ms: int | None = None
    has_server_frame_time: bool = False
    frame_time_ms: int | None = None
    payload: bytes = b""                 # bunch bits realigned to bit 0, zero-padded
    payload_bits: int = 0
    raw: bytes = b""                     # the original datagram (handshake packets)


# --------------------------------------------------------------------------- helpers
def _copy_bits(dst: BitWriter, src: bytes, nbits: int, start: int = 0) -> None:
    """Append nbits of src starting at bit offset start (LSB-first) to dst."""
    r = BitReader(src, start + nbits)
    r._pos = start
    dst.write_bits(r.read_bits(nbits), nbits)


def _slice_bits(src: bytes, start: int, nbits: int) -> bytes:
    """Return bits [start, start+nbits) of src realigned to bit 0 (PacketHandler
    RealignPacket equivalent)."""
    w = BitWriter()
    _copy_bits(w, src, nbits, start)
    return w.to_bytes()


def _strip_terminator(buf: bytes, nbits: int) -> int:
    """UE receivers: the last byte must be non-zero; the highest set bit of it is
    the terminator. Returns the bit count before the terminator."""
    nbytes = (nbits + 7) >> 3
    if nbytes == 0:
        raise PacketError("zero-size packet")
    # mask off bits beyond nbits in the last byte
    last = buf[nbytes - 1]
    rem = nbits & 7
    if rem:
        last &= (1 << rem) - 1
    if last == 0:
        raise PacketError("packet with 0's in last byte")
    return (nbytes - 1) * 8 + last.bit_length() - 1


def seq_diff(a: int, b: int) -> int:
    """Signed 14-bit sequence difference a - b (UE TSequenceNumber::Diff)."""
    d = (a - b) & SEQ_MASK
    return d - (1 << SEQ_BITS) if d >= SEQ_HALF else d


def history_word_count(pending: int, max_words: int = MAX_HISTORY_WORDS) -> int:
    """W = clamp(ceil(min(pending, 256) / 32), 1, 8)  (SEEN writer 0x144A9DD49)."""
    pending = max(0, min(pending, max_words * HISTORY_WORD_BITS))
    return max(1, min(max_words, (pending + HISTORY_WORD_BITS - 1) // HISTORY_WORD_BITS))


class Delivery:
    """Which of the messages sent did the game get? Every packet of the game says which of ours it took: AckedSeq is the
    newest one, bit i of the history stands for AckedSeq - i, and what is older than the history counts as lost (stock
    FNetPacketNotify). CHECKED on 40 recorded runs of 22 December 2026: 2 to 6 packets refused in the first 1.3 s of
    each, while the map was not up yet, and none after that."""

    KEEP = 4096                              # packets without an answer that are remembered

    def __init__(self, last_seq: int = 0) -> None:
        self.answered = last_seq & SEQ_MASK  # the newest packet the game has answered for
        self._message_of: dict[int, dict] = {}       # packet number -> {"what", "open": packets without an answer}

    def sent(self, seqs, what) -> None:
        """`what` went out in the packets `seqs`; the game has it only when all of them arrive."""
        message = {"what": what, "open": len(seqs)}
        for seq in seqs:
            self._message_of[seq] = message
        while len(self._message_of) > self.KEEP:     # a game that was killed answers no more
            del self._message_of[next(iter(self._message_of))]

    def heard(self, pkt: UnwrappedPacket) -> list[tuple[object, bool]]:
        """[(what, arrived)] for the messages this packet of the game settles."""
        out = []
        for back in range(seq_diff(pkt.acked_seq, self.answered) - 1, -1, -1):
            message = self._message_of.pop((pkt.acked_seq - back) & SEQ_MASK, None)
            if message is None or not message["open"]:
                continue
            word, bit = divmod(back, HISTORY_WORD_BITS)
            if word < len(pkt.history) and pkt.history[word] >> bit & 1:
                message["open"] -= 1
                if not message["open"]:
                    out.append((message["what"], True))
            else:
                message["open"] = 0                  # one piece missing: the whole message is
                out.append((message["what"], False))
        if seq_diff(pkt.acked_seq, self.answered) > 0:
            self.answered = pkt.acked_seq
        return out


# --------------------------------------------------------------------------- codec
class PacketCodec:
    """Wrap/unwrap connected (post-handshake) NetConnection packets.

    State: out_seq (14-bit, last sent), in_seq (last in-order received, echoed as
    AckedSeq), in_history (received-bit history, bit 0 = in_seq). Delivery
    bookkeeping is the minimal "accept in-window, ack it" model; UE's full
    FNetPacketNotify ack/nak replay is not reproduced (INFERRED semantics).
    """

    def __init__(self, framing: PacketFraming | None = None, *,
                 is_server: bool = True, initial_out_seq: int = 0,
                 initial_in_seq: int = 0):
        self.framing = framing or PacketFraming()
        self.is_server = is_server
        self.restart(initial_out_seq, initial_in_seq)

    def restart(self, out_seq: int = 0, in_seq: int = 0) -> None:
        """A new connection: its own numbers (last sent, last received), nothing received yet."""
        self.out_seq = out_seq & SEQ_MASK              # U3: true start value from capture
        self.in_seq = in_seq & SEQ_MASK
        self.in_history = 0                            # up to 256 bits
        self.pending_acks = 0                          # received since last send
        self.peer_wants_frame_time = False             # last bHasServerFrameTime from peer
        self.last_rx: UnwrappedPacket | None = None

    # ---- history ------------------------------------------------------------
    def history_words(self) -> list[int]:
        w = history_word_count(self.pending_acks, self.framing.max_history_words)
        return [(self.in_history >> (32 * i)) & 0xFFFFFFFF for i in range(w)]

    def _record_received(self, seq: int) -> bool:
        """Accept seq if it is newer than in_seq (within the half window)."""
        d = seq_diff(seq, self.in_seq)
        if d <= 0:
            return False
        limit = self.framing.max_history_words * HISTORY_WORD_BITS
        self.in_history = ((self.in_history << d) | 1) & ((1 << limit) - 1)
        self.in_seq = seq & SEQ_MASK
        self.pending_acks += d
        return True

    # ---- encode ---------------------------------------------------------------
    def encode(self, *, seq: int, acked_seq: int, history: list[int],
               payload: bytes = b"", payload_bits: int | None = None,
               has_packet_info: bool = True, jitter_ms: int = JITTER_INVALID,
               has_server_frame_time: bool = False, frame_time_ms: int = 0) -> bytes:
        """Stateless encoder: build one datagram from explicit field values."""
        f = self.framing
        if payload_bits is None:
            payload_bits = len(payload) * 8
        if payload_bits > len(payload) * 8:
            raise ValueError("payload_bits exceeds payload length")
        w = len(history)
        if not 1 <= w <= f.max_history_words:
            raise ValueError("history must have 1..8 words")

        # UNetConnection packet (FNetPacketNotify header, packet info, bunches, NC terminator)
        nc = BitWriter()
        packed = (((seq & SEQ_MASK) << PACKED_SEQ_SHIFT)
                  | ((acked_seq & SEQ_MASK) << PACKED_ACK_SHIFT)
                  | ((w - 1) & PACKED_WORDCOUNT_MASK))
        nc.write_uint32(packed)
        for word in history:
            nc.write_uint32(word)
        nc.write_bit(1 if has_packet_info else 0)
        if has_packet_info:
            nc.write_int_wrapped(min(max(jitter_ms, 0), JITTER_INVALID), JITTER_MAX)
            nc.write_bit(1 if has_server_frame_time else 0)
            if has_server_frame_time and self.is_server:   # C->S never carries the byte
                nc.write_bits(min(max(frame_time_ms, 0), 255), FRAME_TIME_BITS)
        _copy_bits(nc, payload, payload_bits)
        nc.write_bit(1)                                     # NC terminator

        # PacketHandler: StatelessConnect prefix, AESGCM marker, then PH terminator
        out = BitWriter()
        if f.magic_header_bits > 0:
            out.write_bits(f.magic_header_value, f.magic_header_bits)
        if f.has_id_bits:
            out.write_bits(f.session_id, f.session_id_bits)
            out.write_bits(f.client_id, f.client_id_bits)
        out.write_bit(0)                                    # bHandshakePacket
        if f.aesgcm_loaded:
            out.write_bits(AESGCM_PLAIN_MARKER, 8)          # unencrypted marker byte
        _copy_bits(out, nc.to_bytes(), nc.num_bits)
        out.write_bit(1)                                    # PH terminator
        return out.to_bytes()                               # zero-padded to byte

    def wrap_control(self, control_payload: bytes, payload_bits: int | None = None, *,
                     jitter_ms: int = JITTER_INVALID,
                     has_server_frame_time: bool | None = None,
                     frame_time_ms: int = 0) -> bytes:
        """Wrap already-encoded bunch bits (control channel or other) into one
        datagram, advancing out_seq. payload_bits defaults to len*8."""
        if has_server_frame_time is None:
            has_server_frame_time = self.peer_wants_frame_time if self.is_server else False
        self.out_seq = (self.out_seq + 1) & SEQ_MASK
        data = self.encode(seq=self.out_seq, acked_seq=self.in_seq,
                           history=self.history_words(),
                           payload=control_payload, payload_bits=payload_bits,
                           jitter_ms=jitter_ms,
                           has_server_frame_time=has_server_frame_time,
                           frame_time_ms=frame_time_ms)
        self.pending_acks = 0
        return data

    # ---- decode ---------------------------------------------------------------
    def unwrap_packet(self, data: bytes, *, update_state: bool = True) -> UnwrappedPacket:
        f = self.framing
        nbits = _strip_terminator(data, len(data) * 8)      # PacketHandler terminator
        r = BitReader(data, nbits)
        try:
            if f.magic_header_bits > 0:
                if r.read_bits(f.magic_header_bits) != f.magic_header_value:
                    raise PacketError("magic header mismatch")
            sid = cid = 0
            if f.has_id_bits:
                sid = r.read_bits(f.session_id_bits)
                cid = r.read_bits(f.client_id_bits)
            if r.read_bit():
                return UnwrappedPacket(is_handshake=True, session_id=sid,
                                       client_id=cid, raw=data)
            if f.has_id_bits and (sid, cid) != (f.session_id, f.client_id):
                raise PacketError(f"session/client id mismatch ({sid},{cid})")
            pos = nbits - r.bits_left
            rest = _slice_bits(data, pos, r.bits_left)      # RealignPacket
            rest_bits = nbits - pos
            if f.aesgcm_loaded:
                if rest_bits < 8:
                    raise PacketError("missing AESGCM marker byte")
                if rest[0] != AESGCM_PLAIN_MARKER:
                    raise PacketError("encrypted (AESGCM) packet: not supported")
                rest = rest[1:]
                rest_bits -= 8
            nc_bits = _strip_terminator(rest, rest_bits)    # NC terminator
            a = BitReader(rest, nc_bits)
            packed = a.read_uint32()
            seq = packed >> PACKED_SEQ_SHIFT
            ack = (packed >> PACKED_ACK_SHIFT) & SEQ_MASK
            w = min((packed & PACKED_WORDCOUNT_MASK) + 1, f.max_history_words)
            hist = [a.read_uint32() for _ in range(w)]
            pkt = UnwrappedPacket(session_id=sid, client_id=cid, seq=seq,
                                  acked_seq=ack, history=hist)
            if a.read_bit():                                # EngineNetVer 42 >= 14
                pkt.has_packet_info = True
                pkt.jitter_ms = a.read_int_wrapped(JITTER_MAX)
                pkt.has_server_frame_time = bool(a.read_bit())
                if pkt.has_server_frame_time and not self.is_server:
                    pkt.frame_time_ms = a.read_bits(FRAME_TIME_BITS)
            start = nc_bits - a.bits_left
            pkt.payload_bits = a.bits_left
            pkt.payload = _slice_bits(rest, start, pkt.payload_bits)
        except EOFError as ex:
            raise PacketError(f"truncated packet: {ex}") from ex

        if update_state:
            if self.is_server and pkt.has_packet_info:
                self.peer_wants_frame_time = pkt.has_server_frame_time
            self._record_received(pkt.seq)
            self.last_rx = pkt
        return pkt

    def unwrap(self, data: bytes) -> list[bytes]:
        """Compatibility entry point for ds/server.py: returns the bunch region as
        one realigned byte string (empty list for a handshake packet). Exact bit
        count and header fields are in self.last_rx / unwrap_packet()."""
        pkt = self.unwrap_packet(data)
        if pkt.is_handshake:
            self.last_rx = pkt
            return []
        return [pkt.payload]

    def describe(self) -> str:
        f = self.framing
        return (
            "PacketCodec (PACKET_FRAMING.md): "
            f"magic={f.magic_header_bits}b ids={'2b+3b' if f.has_id_bits else 'none'} "
            f"session={f.session_id} client={f.client_id} "
            f"aesgcm_marker={'0x00 byte' if f.aesgcm_loaded else 'none'} "
            f"seq_bits={f.seq_bits} history<= {f.max_history_words}x{f.history_word_bits}b "
            f"jitter=10b terminators=NC+PH, no CRC"
        )
