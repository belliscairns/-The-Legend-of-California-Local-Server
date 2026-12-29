"""UE 5.6 StatelessConnectHandler handshake (connectionless phase, UDP 7777).

This is the first thing the client does after it resolves the server address:
the PacketHandler's StatelessConnectHandler exchanges connectionless handshake
packets before any NetConnection exists. Flow (UE 5.5/5.6 *versioned* handshake):

    client --> InitialPacket        (bHandshakePacket=1, Timestamp=0, zeroed cookie)
    server --> Challenge            (Timestamp + server-computed cookie)
    client --> Response             (echoes Timestamp + cookie)
    server --> Ack                  (Cookie + OrigCookie; connection established)

This build runs the **versioned** handshake (EHandshakeVersion min=3, cur=4),
NOT the legacy fixed layout. Recovered statically in
project-status/old/network-protocol/HANDSHAKE_FRAMING.md (§4) and NETCODE_SPEC.md §2.1:

  - MinHandshakeVersion = 3, CurrentHandshakeVersion = 4   (SEEN .data 0x14ED91268/..126C)
  - net.MagicHeader default empty -> 0 magic bits          (SEEN)
  - the v4 packet carries RemoteMin/RemoteCur versions, SessionID, ClientID,
    RemoteNetworkVersion (== the network checksum 1198459802, not 42) and
    RemoteNetworkFeatures, before Timestamp + Cookie.

The cookie is an HMAC the server computes over (address|timestamp|secret) with a
per-run random secret, so its *content* need match nothing external -- the server
only validates its own cookies, and the client just echoes them. What has to be
byte-exact is the **framing** (field order + bit widths), or the client discards
the packet.

Bit order is UE LSB-first throughout (via bitio.BitWriter/BitReader).

WIRE LAYOUT -- CONFIRMED against 59 InitialPackets captured from the real client
on 2026-12-20 (captures/respond-20261220-232411.rx.capture); every one decodes
with this layout and nothing else:

    SessionID            2 bits
    ClientID             3 bits   (== the "CachedClientID" the client logs)
    bHandshakePacket     1 bit    (1)
    bRestartHandshake    1 bit
    MinVersion           8 bits   (3)
    CurVersion           8 bits   (4)
    PacketType           8 bits   (0 Initial, 1 Challenge, 2 Response, 3 Ack)
    SentPacketCount      8 bits   (0, 1, 2, ... per resend)
    NetworkVersion      32 bits   (1198459802)
    NetworkFeatures     16 bits   (0)
    SecretId             1 bit
    Timestamp           64 bits   (double)
    Cookie             160 bits
    random filler     8..16 bytes
    terminator           1 bit    (1)

Only the client->server InitialPacket has been seen on the wire. The Challenge
and Ack the server sends use the same layout by the stock engine source
(Ack: Timestamp = -1.0, Cookie = the cookie the client echoed); they are
UNCONFIRMED until the client answers one.

Residual UNKNOWN (HANDSHAKE_FRAMING.md §5): the exact bit widths of the version
bytes and RemoteNetworkFeatures, and the features *value* the client expects, are
the UE 5.6 baseline here and are confirmed by a single loopback capture of the
client's real InitialPacket. Every such constant lives in HandshakeFraming so it
can be corrected in one place.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import struct
import time
from dataclasses import dataclass

from .bitio import BitReader, BitWriter

# --- stock UE sizes (StatelessConnectHandler.cpp; INFERRED, unchanged across 5.x) ---
COOKIE_BYTE_SIZE = 20          # UE COOKIE_BYTE_SIZE
SECRET_BYTE_SIZE = 64          # UE SECRET_BYTE_SIZE
SECRET_COUNT = 2               # UE SECRET_COUNT
MAX_PACKET_SIZE_BITS = 2048

# --- this-build versioned-handshake constants (SEEN unless noted) ---------------
MAGIC_HEADER_BITS = 0          # SEEN: net.MagicHeader default "" (0 bits); max 32
MAGIC_HEADER_VALUE = 0         # SEEN: none for this build
VERIFY_MAGIC_HEADER = False    # SEEN: irrelevant while the header is empty

HANDSHAKE_MIN_VERSION = 3      # SEEN: net.MinHandshakeVersion backing @0x14ED91268
HANDSHAKE_CURRENT_VERSION = 4  # SEEN: net.CurrentHandshakeVersion backing @0x14ED9126C
HANDSHAKE_RESEND_INTERVAL = 1.0  # SEEN: net.HandshakeResendInterval @0x14ED91264

# Network identity the server must present (SEEN logs; PROTOCOL_NETWORK / DS_TRANSPORT).
# The u32 the client expects in RemoteNetworkVersion is the CHECKSUM, not 42.
ENGINE_NETWORK_VERSION = 42
GAME_NETWORK_VERSION = 0
NETWORK_CHECKSUM = 1198459802
NET_CL = 0

# Field bit widths.
# SessionID=2 / ClientID=3 are SEEN (PACKET_FRAMING corrects the HANDSHAKE_FRAMING §4
# draft's 8/8). RemoteNetworkVersion is a full u32. The version-byte width (8) and the
# features width (16) + the features *value* are the UE 5.6 baseline and are the
# residual UNKNOWN (HANDSHAKE_FRAMING.md §5 U1/U3) confirmed by a loopback capture.
VERSION_FIELD_BITS = 8         # RemoteMinVersion, RemoteCurVersion each (UNKNOWN exact; §5 U1)
SESSIONID_BITS = 2             # SEEN (PACKET_FRAMING)
CLIENTID_BITS = 3              # SEEN (PACKET_FRAMING)
NET_FEATURES_BITS = 16         # EEngineNetworkRuntimeFeatures (UNKNOWN exact width; §5 U3)
NETWORK_VERSION_BITS = 32

# RemoteNetworkFeatures. CAPTURED 2026-12-20 (59 real InitialPackets): the client
# sends 0. The server echoes whatever the client sent; this is only the fallback.
NET_FEATURES_VALUE = 0

# EHandshakePacketType (8-bit field in every versioned handshake packet).
PT_INITIAL, PT_CHALLENGE, PT_RESPONSE, PT_ACK = 0, 1, 2, 3
PT_RESTART, PT_RESTART_RESPONSE, PT_VERSION_UPGRADE = 4, 5, 6
STAGES = {PT_INITIAL: "initial", PT_CHALLENGE: "challenge", PT_RESPONSE: "response",
          PT_ACK: "ack", PT_RESTART: "restart", PT_RESTART_RESPONSE: "restart_response",
          PT_VERSION_UPGRADE: "version_upgrade"}
PACKET_TYPE_BITS = 8
SENT_COUNT_BITS = 8

# Every handshake packet ends with random filler and then a single 1 bit. The
# receiver finds the end of the bit stream from the highest set bit of the last
# byte, so a packet without that bit is unreadable. CAPTURED: 8..16 filler bytes.
RANDOM_PAD_MIN_BYTES = 8
RANDOM_PAD_MAX_BYTES = 16


@dataclass
class HandshakeFraming:
    """Every bit-layout constant the client's parser cares about, in one place.
    Defaults are the recovered v4 values; correct any UNKNOWN-width field here once a
    loopback InitialPacket is captured (HANDSHAKE_FRAMING.md §5)."""
    magic_header_bits: int = MAGIC_HEADER_BITS
    magic_header_value: int = MAGIC_HEADER_VALUE
    verify_magic_header: bool = VERIFY_MAGIC_HEADER

    min_version: int = HANDSHAKE_MIN_VERSION
    current_version: int = HANDSHAKE_CURRENT_VERSION

    version_field_bits: int = VERSION_FIELD_BITS
    sessionid_bits: int = SESSIONID_BITS
    clientid_bits: int = CLIENTID_BITS
    net_features_bits: int = NET_FEATURES_BITS
    network_version_bits: int = NETWORK_VERSION_BITS

    network_version: int = NETWORK_CHECKSUM     # the u32 == checksum, NOT 42
    net_features_value: int = NET_FEATURES_VALUE


class Handshake:
    """Server side of the StatelessConnect handshake: answers the client's
    InitialPacket with a Challenge, and its Response with an Ack, validating only
    its own cookies."""

    def __init__(self, framing: HandshakeFraming | None = None):
        self.framing = framing or HandshakeFraming()
        self.secret = os.urandom(SECRET_BYTE_SIZE)
        self.active_secret_id = 0
        # Used only when there is no client packet to echo (tests, build_initial).
        self.session_id = 0
        self.client_id = 1

    # -- cookie ----------------------------------------------------------
    def compute_cookie(self, addr: tuple[str, int], timestamp: float) -> bytes:
        """HMAC over (addr|timestamp) with the per-run secret. Self-validated only;
        no external key is involved."""
        msg = f"{addr[0]}:{addr[1]}".encode() + struct.pack("<d", timestamp)
        return hmac.new(self.secret, msg, hashlib.sha256).digest()[:COOKIE_BYTE_SIZE]

    # -- one whole packet ------------------------------------------------
    def _build(self, packet_type: int, timestamp: float, cookie: bytes, *,
               peer: dict | None = None, restart: int = 0) -> bytes:
        """Header + SecretId + Timestamp + Cookie + random filler + terminator.
        `peer` is the parsed client packet being answered: its SessionID, ClientID,
        resend count and network features are echoed back."""
        f = self.framing
        peer = peer or {}
        w = BitWriter()
        if f.magic_header_bits:
            w.write_bits(f.magic_header_value, f.magic_header_bits)
        w.write_bits(peer.get("session_id", self.session_id), f.sessionid_bits)
        w.write_bits(peer.get("client_id", self.client_id), f.clientid_bits)
        w.write_bit(1)                                         # bHandshakePacket
        w.write_bit(restart & 1)                               # bRestartHandshake
        w.write_bits(f.min_version, f.version_field_bits)
        w.write_bits(f.current_version, f.version_field_bits)
        w.write_bits(packet_type, PACKET_TYPE_BITS)
        w.write_bits(peer.get("sent_count", 0) & 0xFF, SENT_COUNT_BITS)
        w.write_bits(f.network_version & 0xFFFFFFFF, f.network_version_bits)
        w.write_bits(peer.get("remote_network_features", f.net_features_value),
                     f.net_features_bits)
        w.write_bit(self.active_secret_id & 1)                 # SecretId
        w.write_double(timestamp)
        w.write_bytes(cookie)
        pad = RANDOM_PAD_MIN_BYTES + os.urandom(1)[0] % (
            RANDOM_PAD_MAX_BYTES - RANDOM_PAD_MIN_BYTES + 1)
        w.write_bytes(os.urandom(pad))
        w.write_bit(1)                                         # terminator
        return w.to_bytes()

    # -- parse an incoming handshake packet -----------------------------------
    def parse(self, data: bytes) -> dict | None:
        f = self.framing
        r = BitReader(data)
        try:
            if f.magic_header_bits:
                if r.read_bits(f.magic_header_bits) != f.magic_header_value:
                    return None
            session_id = r.read_bits(f.sessionid_bits)
            client_id = r.read_bits(f.clientid_bits)
            if not r.read_bit():
                return None  # bHandshakePacket == 0 -> belongs to a NetConnection
            b_restart = r.read_bit()
            remote_min = r.read_bits(f.version_field_bits)
            remote_cur = r.read_bits(f.version_field_bits)
            packet_type = r.read_bits(PACKET_TYPE_BITS)
            sent_count = r.read_bits(SENT_COUNT_BITS)
            if packet_type not in STAGES or remote_min > remote_cur:
                return None
            remote_net_version = r.read_bits(f.network_version_bits)
            remote_net_features = r.read_bits(f.net_features_bits)
            secret_id = r.read_bit()
            timestamp = r.read_double()
            cookie = r.read_bytes(COOKIE_BYTE_SIZE)
            orig_cookie = None
            if packet_type == PT_RESTART_RESPONSE:
                orig_cookie = r.read_bytes(COOKIE_BYTE_SIZE)
            return {
                "restart": bool(b_restart),
                "secret_id": secret_id,
                "remote_min_version": remote_min,
                "remote_cur_version": remote_cur,
                "session_id": session_id,
                "client_id": client_id,
                "packet_type": packet_type,
                "sent_count": sent_count,
                "remote_network_version": remote_net_version,
                "remote_network_features": remote_net_features,
                "timestamp": timestamp,
                "cookie": cookie,
                "orig_cookie": orig_cookie,
                "stage": STAGES[packet_type],
            }
        except EOFError:
            return None

    # -- build handshake packets ------------------------------------------
    def build_initial(self, addr: tuple[str, int]) -> bytes:
        """Client-side InitialPacket (Timestamp=0, zeroed cookie). Provided for
        round-trip tests / the capture decoder."""
        return self._build(PT_INITIAL, 0.0, b"\x00" * COOKIE_BYTE_SIZE)

    def build_challenge(self, addr: tuple[str, int], parsed: dict | None = None) -> bytes:
        ts = time.time()          # the client requires Timestamp > 0 on a Challenge
        return self._build(PT_CHALLENGE, ts, self.compute_cookie(addr, ts), peer=parsed)

    def build_response(self, parsed_challenge: dict) -> bytes:
        """Client-side Response: echo the Challenge's timestamp and cookie. Tests only."""
        return self._build(PT_RESPONSE, parsed_challenge["timestamp"],
                           parsed_challenge["cookie"])

    def validate_response(self, addr: tuple[str, int], parsed: dict) -> bool:
        expected = self.compute_cookie(addr, parsed["timestamp"])
        return hmac.compare_digest(expected, parsed["cookie"])

    def build_ack(self, addr: tuple[str, int], parsed: dict) -> bytes:
        """Ack: Timestamp < 0 is how the client tells it from a Challenge, and the
        cookie is the one it just echoed (it derives both starting packet sequence
        numbers from the first four bytes; see initial_sequences)."""
        return self._build(PT_ACK, -1.0, parsed["cookie"], peer=parsed)

    @staticmethod
    def initial_sequences(cookie: bytes) -> tuple[int, int]:
        """(server_seq, client_seq) both ends start from after the Ack: the first
        two little-endian int16s of the authorised cookie, masked to 14 bits."""
        return (int.from_bytes(cookie[0:2], "little") & 0x3FFF,
                int.from_bytes(cookie[2:4], "little") & 0x3FFF)
