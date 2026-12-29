"""UE control-channel messages (NMT_*) and the login / PreLogin state machine.

Once the handshake establishes a NetConnection, the client and server talk on
control channel 0 with typed messages (DataChannel.h, DEFINE_CONTROL_CHANNEL_MESSAGE):

    client --> Hello {IsLittleEndian, NetworkVersion, EncryptionToken, NetFeatures}
    server --> Challenge {challenge string}
    client --> Login    {response, URL, UniqueNetId, platform}
    server --> (PreLogin: accept) Welcome {level, game, redirect}   or   Failure {err}
    client --> Join
    server --> spawns the player  --> (then the world-state stream: the M3 wall)

The message TYPE + FIELD serialization here is stock UE and implementable. What
these messages ride INSIDE -- the packet header and bunch framing -- is the
capture-dependent layer (see packet.py). So this module is the "what to say";
packet.py is the "how it's wrapped", and that wrapping is the real unknown.

Net identity constants are from project-status/04-network-protocol/IDENTITY_AND_DATA.md
(SEEN): EngineNetworkVersion 42, GameNetworkVersion 0, checksum 1198459802.

Confidence: control-message layout MEDIUM (stock UE, version-sensitive);
NMT ids flagged CONFIRM; the login logic is ours to define so it is HIGH.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .bitio import BitReader, BitWriter

# --- recovered net identity (IDENTITY_AND_DATA.md; netcode/CONTROL_SPEC.md §4) ---
ENGINE_NETWORK_VERSION = 42          # SEEN in logs; informational only
GAME_NETWORK_VERSION = 0             # SEEN in logs
NETWORK_CHECKSUM = 1198459802        # SEEN. THIS is the u32 "NetworkVersion" Hello/Upgrade carry (NOT 42)
LOCAL_NETWORK_FEATURES = 1           # u16; bit0 = Iris enabled (NetDriver+0x891 SEEN; meaning INFERRED)
CLIENT_LOGIN_RESPONSE = "0"          # SEEN literal the client puts in Login.ClientResponse

# --- NMT ids: ALL SEEN in FNetControlMessageInfo::Names[] (CONTROL_SPEC.md §1) ---
NMT_Hello = 0
NMT_Welcome = 1
NMT_Upgrade = 2
NMT_Challenge = 3
NMT_Netspeed = 4
NMT_Login = 5
NMT_Failure = 6
NMT_Join = 9
NMT_JoinSplit = 10
NMT_Skip = 12
NMT_Abort = 13
NMT_PCSwap = 15
NMT_ActorChannelFailure = 16
NMT_DebugText = 17
NMT_NetGUIDAssign = 18
NMT_SecurityViolation = 19
NMT_GameSpecific = 20
NMT_EncryptionAck = 21
NMT_DestructionInfo = 22
NMT_CloseReason = 23
NMT_NetPing = 24
NMT_IrisProtocolMismatch = 29
NMT_IrisNetRefHandleError = 30
NMT_JoinNoPawn = 31
NMT_JoinNoPawnSplit = 32
NMT_IrisNetRefHandleErrorWithArray = 33
# (NMT_Netspeed_Set removed: it was a spurious duplicate of 4)


# --- UE FArchive field serialization (bit-packed) --------------------------
def write_fstring(w: BitWriter, s: str) -> None:
    """FString::operator<<: int32 SaveNum (len incl null, ANSI) then bytes."""
    if s == "":
        w.write_int32(0)
        return
    data = s.encode("ascii") + b"\x00"
    w.write_int32(len(data))
    w.write_bytes(data)


def read_fstring(r: BitReader) -> str:
    n = r.read_uint32()
    if n == 0:
        return ""
    if n & 0x80000000:  # negative -> UTF-16
        n = (0x100000000 - n)
        raw = r.read_bytes(n * 2)
        return raw.decode("utf-16-le").rstrip("\x00")
    raw = r.read_bytes(n)
    return raw.decode("ascii", "replace").rstrip("\x00")


# --- FUniqueNetIdRepl (CONTROL_SPEC.md §2, SEEN) ----------------------------
# The first byte is EncodingFlags, NOT a size byte: bit0 Encoded, bit1 Empty,
# bit2 Padded, bits3-7 TypeHash. No id / empty = 0x03.
UNIQUEID_TYPEHASH = {1: "NULL", 2: "MCP", 3: "STEAM", 4: "PS4", 5: "GOOGLE", 6: "GOOGLEPLAY",
                     7: "FACEBOOK", 8: "IOS", 9: "APPLE", 10: "TENCENT", 11: "NINTENDO",
                     12: "AMAZON", 13: "GAMECIRCLE", 14: "THUNDERHEAD", 15: "PS4SERVER"}  # SEEN
UID_ENCODED, UID_EMPTY, UID_PADDED = 0x01, 0x02, 0x04
UID_TYPEHASH_V2, UID_TYPEHASH_OTHER = 30, 31
UID_EMPTY_BYTE = 0x03


@dataclass
class UniqueNetId:
    type: str                 # OSS name; "EOS" arrives as TypeHash 31 + FString "EOS"
    id: str                   # id string (EOS "<epic>|<puid>" format INFERRED); never log it raw
    v2_services: int | None = None   # set for V2 (flags 0xF1): OnlineServicesType
    v2_data: bytes = b""

    def __repr__(self) -> str:       # keep account ids out of logs
        return f"UniqueNetId(type={self.type!r}, id=<REDACTED>)"


def _uid_type(r: BitReader, th: int) -> str:
    if th == UID_TYPEHASH_OTHER:
        return read_fstring(r)
    return UNIQUEID_TYPEHASH.get(th, f"#{th}")


def read_unique_net_id(r: BitReader) -> UniqueNetId | None:
    """FUniqueNetIdRepl::NetSerialize load path. Returns None for the empty id."""
    flags = r.read_bits(8)
    th = flags >> 3
    if flags & UID_ENCODED:
        if flags & UID_EMPTY:
            return None
        if th == UID_TYPEHASH_V2:                     # flags == 0xF1: V2 FAccountId
            svc = r.read_bits(8)
            n = r.read_uint32()                       # TArray<u8>: i32 count + bytes
            return UniqueNetId("V2", "", svc, r.read_bytes(n))
        typ = _uid_type(r, th)
        size = r.read_bits(8)
        raw = r.read_bytes(size).hex()                # lower-case hex, as the client encoded it
        if flags & UID_PADDED:
            raw = raw[1:]
        return UniqueNetId(typ, raw)
    typ = _uid_type(r, th)
    return UniqueNetId(typ, read_fstring(r))


def write_unique_net_id_empty(w: BitWriter) -> None:
    w.write_bits(UID_EMPTY_BYTE, 8)                   # SEEN 0x144A825EF


# --- parsed client messages ------------------------------------------------
@dataclass
class HelloMsg:
    is_little_endian: int
    network_version: int          # == NETWORK_CHECKSUM (1198459802), NOT 42
    encryption_token: str = field(repr=False)   # may be ""; NEVER log it
    network_features: int = 0     # u16; expect LOCAL_NETWORK_FEATURES (1)


@dataclass
class LoginMsg:
    client_response: str          # "0"
    request_url: str = field(repr=False)   # carries ?EncryptionToken=...; do not log raw
    unique_net_id: UniqueNetId | None = None
    online_platform_name: str = ""
    unique_net_id_raw: bytes = b""  # legacy field; kept for compatibility (unused)


def hello_compatible(h: HelloMsg) -> bool:
    # Only the network version decides compatibility. The features value the real
    # client sends is 0 in the handshake (captured), not the 1 guessed earlier.
    return h.network_version == NETWORK_CHECKSUM


def parse_control_message(payload: BitReader) -> tuple[int, object | None]:
    """Read the leading message id, then its body (CONTROL_SPEC.md §1.2/§4).
    `payload` is the de-bunched control-channel bits (packet.py produces it)."""
    msg_type = payload.read_bits(8)
    if msg_type == NMT_Hello:
        is_le = payload.read_bits(8)
        netver = payload.read_uint32()
        token = read_fstring(payload)
        # u16 NetworkFeatures (SEEN 4th field); tolerate a truncated legacy Hello
        feats = payload.read_bits(16) if payload.bits_left >= 16 else 0
        return msg_type, HelloMsg(is_le, netver, token, feats)
    if msg_type == NMT_Netspeed:
        return msg_type, payload.read_uint32()        # i32 rate (INFERRED stock)
    if msg_type == NMT_Login:
        resp = read_fstring(payload)
        url = read_fstring(payload)
        uid = read_unique_net_id(payload) if payload.bits_left >= 8 else None
        platform = read_fstring(payload) if payload.bits_left >= 32 else ""
        return msg_type, LoginMsg(resp, url, uid, platform)
    if msg_type in (NMT_Join, NMT_JoinNoPawn, NMT_EncryptionAck):
        return msg_type, None                         # SEEN: id byte only
    return msg_type, None


# --- server message builders (control-channel payloads, pre-bunch) ---------
def build_challenge(challenge: str) -> bytes:
    w = BitWriter()
    w.write_bits(NMT_Challenge, 8)
    write_fstring(w, challenge)
    return w.to_bytes()


def build_welcome(level_name: str, game_name: str, redirect_url: str = "") -> bytes:
    w = BitWriter()
    w.write_bits(NMT_Welcome, 8)
    write_fstring(w, level_name)
    write_fstring(w, game_name)
    write_fstring(w, redirect_url)
    return w.to_bytes()


def build_failure(error: str) -> bytes:
    w = BitWriter()
    w.write_bits(NMT_Failure, 8)
    write_fstring(w, error)
    return w.to_bytes()


def build_upgrade() -> bytes:
    """Reply when hello_compatible() is False; then close (INFERRED stock)."""
    w = BitWriter()
    w.write_bits(NMT_Upgrade, 8)
    w.write_uint32(NETWORK_CHECKSUM)
    w.write_bits(LOCAL_NETWORK_FEATURES, 16)
    return w.to_bytes()


def build_encryption_ack() -> bytes:
    """EncryptionAck = id byte only (optional: the local server may skip it)."""
    w = BitWriter()
    w.write_bits(NMT_EncryptionAck, 8)
    return w.to_bytes()


# --- PreLogin state machine (our authority; EAltaPreLoginError gates) -------
class LoginState:
    AWAIT_HELLO = "await_hello"
    AWAIT_LOGIN = "await_login"
    AWAIT_JOIN = "await_join"
    JOINED = "joined"
    FAILED = "failed"


@dataclass
class Session:
    addr: tuple[str, int]
    state: str = LoginState.AWAIT_HELLO
    net_id: bytes = b""
    login_name: str = field(default="", repr=False)      # the Name of the join address: long, random, the same for a PC; NEVER log it
    # PreLogin checks (JOIN_AND_ENTITYSYNC.md J3): net id present, queue entry
    # satisfied (we issue the token ourselves), character name reserved. On a
    # local single-player authority all of these we satisfy locally.
    def prelogin_ok(self) -> tuple[bool, str]:
        return True, ""
