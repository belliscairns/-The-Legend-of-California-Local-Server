"""Stock UE 5.6 actor-channel open bunch: tell the client to spawn an actor.

What the client is waiting for after NMT_Join (CAPTURED 2026-12-20: its log says
"using replication model Generic" and iris="0", so this is classic actor-channel
replication, not Iris): the server opens an Actor channel and sends the player
controller. The payload below is the stock engine layout; every field is
INFERRED from public engine behaviour and is confirmed only by what the game's
own log says when it receives it.

Bunch payload, in order:

  -- only when bHasPackageMapExports (UPackageMapClient::ReceiveNetGUIDBunch) --
  bHasRepLayoutExport(1) = 0
  NumGUIDsInBunch (int32)
  per GUID (InternalLoadObject, recursive):
      NetGUID (SerializeIntPacked64)          0 = null, ends the recursion
      ExportFlags (uint8)                     bit0 bHasPath, bit1 bNoLoad, bit2 bHasNetworkChecksum
      if bHasPath: <outer, same layout>, PathName (FString), [checksum uint32]

  -- UPackageMapClient::SerializeNewActor --
  Actor NetGUID            dynamic = even
  Archetype NetGUID        the class default object exported above
  Level NetGUID            0 = the persistent level
  bSerializeLocation(1) [bQuantize(1), vector]
  bSerializeRotation(1) [rotator]
  bSerializeScale(1)    [bQuantize(1), vector]
  bSerializeVelocity(1) [bQuantize(1), vector]

  -- APlayerController::OnActorChannelOpen --
  NetPlayerIndex (uint8) = 0
  32 more bits                               this game's own addition; meaning unknown

  -- optional property block (UActorChannel::ReadContentBlockPayload) --
  bHasRepLayout(1) = 1, bIsActor(1) = 1
  NumPayloadBits (SerializeIntPacked)
  payload: bDoChecksum(1) = 0, then per property: handle (SerializeIntPacked,
           1-based) + its value bits; handle 0 ends the list

CAPTURED 2026-12-21, from the game's own log:
  * the export block, the new-actor header and NetPlayerIndex are accepted as
    written ("SerializeNewActor END", "setplayer");
  * a plain engine actor and the game-state actor end exactly there: one extra
    bit makes the client drop the connection;
  * the player controller reads exactly 32 more bits. With fewer it logs a
    read error, with 32 it is clean, with 40 it drops the connection.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .bitio import BitReader, BitWriter
from .bunch import _read_fstring, _write_fstring, read_serialize_int_packed

EXPORT_HAS_PATH = 0x01
PLAYER_CONTROLLER_EXTRA_BITS = 32      # CAPTURED 2026-12-21 (see module docstring); sent as zero
# 1-based property handle of AGameStateBase::bReplicatedHasBegunPlay, counted
# from the stock engine property order (15 handles for AActor, then GameModeClass,
# SpectatorClass). INFERRED until the client is seen to begin play.
GAME_STATE_BEGUN_PLAY_HANDLE = 18

# Asset paths read from the game's own content index (Alta-WindowsClient.utoc).
PLAYER_CONTROLLER_PACKAGE = "/Game/Alta/Gameplay/Player/AltaPlayerController"
PLAYER_CONTROLLER_CDO = "Default__AltaPlayerController_C"
GAME_STATE_PACKAGE = "/Game/Alta/Gameplay/GameMode/AltaGameState"
GAME_STATE_CDO = "Default__AltaGameState_C"


def static_guid(index: int) -> int:
    """NetGUID of an object both sides load from disk (odd)."""
    return (index << 1) | 1


def dynamic_guid(index: int) -> int:
    """NetGUID of an actor the server spawned (even)."""
    return index << 1


def write_netguid(w: BitWriter, value: int) -> None:
    """FNetworkGUID: SerializeIntPacked64 (7 value bits per byte, low bit = more)."""
    value &= 0xFFFFFFFFFFFFFFFF
    while True:
        byte = (value & 0x7F) << 1
        value >>= 7
        if value:
            byte |= 1
        w.write_bits(byte, 8)
        if not value:
            break


def write_export(w: BitWriter, guid: int, path: str, outer: tuple | None = None) -> None:
    """One exported object: its GUID, flags, outer chain and path name.
    outer is (guid, path, outer) or None for a top-level package."""
    write_netguid(w, guid)
    w.write_bits(EXPORT_HAS_PATH, 8)
    if outer is None:
        write_netguid(w, 0)
    else:
        write_export(w, *outer)
    _write_fstring(w, path)


def write_exports(w: BitWriter, exports: list[tuple]) -> None:
    """The NetGUID export block that leads a bunch with bHasPackageMapExports."""
    w.write_bit(0)                               # bHasRepLayoutExport
    w.write_int32(len(exports))
    for export in exports:
        write_export(w, *export)


def write_new_actor(w: BitWriter, actor_guid: int, archetype_guid: int,
                    level_guid: int = 0) -> None:
    """SerializeNewActor with default location, rotation, scale and velocity."""
    write_netguid(w, actor_guid)
    write_netguid(w, archetype_guid)
    write_netguid(w, level_guid)
    w.write_bit(0)                               # bSerializeLocation
    w.write_bit(0)                               # bSerializeRotation
    w.write_bit(0)                               # bSerializeScale
    w.write_bit(0)                               # bSerializeVelocity


# READ FROM THE EXECUTABLE 2026-12-21 (Ghidra, function 145fea0c0): the client's
# world-generation job needs GameState->GameModeClass to be a class derived from
# AltaGameModeBase. GameModeClass is the first replicated property of
# AGameStateBase: handle 16 (SpectatorClass 17, bReplicatedHasBegunPlay 18).
GAME_STATE_GAME_MODE_CLASS_HANDLE = 16
GAME_MODE_PACKAGE = "/Game/Alta/Gameplay/GameMode/AltaGameMode"
GAME_MODE_CLASS = "AltaGameMode_C"


def write_bool_property_block(w: BitWriter, handles: list[tuple[int, object]]) -> None:
    """One property block for the channel's own actor: [(handle, value), ...] in
    rising handle order. A bool value is one bit; an int value is an object
    reference, written as its NetGUID (the object must be in the bunch's
    exports or already known to the client)."""
    body = BitWriter()
    body.write_bit(0)                            # bDoChecksum
    for handle, value in sorted(handles, key=lambda h: h[0]):
        write_netguid(body, handle)              # same packing as SerializeIntPacked
        if isinstance(value, bool):
            body.write_bit(1 if value else 0)
        elif isinstance(value, tuple):           # FVector: three doubles
            for part in value:
                body.write_double(float(part))
        else:
            write_netguid(body, value)
    write_netguid(body, 0)                       # terminator handle
    w.write_bit(1)                               # bHasRepLayout
    w.write_bit(1)                               # bIsActor
    write_netguid(w, body.num_bits)              # NumPayloadBits
    data = body.to_bytes()
    for i in range(body.num_bits):
        w.write_bit((data[i >> 3] >> (i & 7)) & 1)


# --- placing the player -------------------------------------------------------
# With no character, the player controller is a spectator. Stock Unreal spawns
# the spectator camera from GameState->SpectatorClass at the controller's
# SpawnLocation, when the controller enters the Spectating state.
GAME_STATE_SPECTATOR_CLASS_HANDLE = 17   # READ FROM THE EXECUTABLE: listed right after GameModeClass
SPECTATOR_PACKAGE = "/Script/Engine"
SPECTATOR_CLASS = "SpectatorPawn"
# INFERRED: the controller's replicated properties in the executable's order are
# PlayerState, Pawn (Controller), TargetViewRotation, SpawnLocation
# (PlayerController), following the 15 actor handles.
PLAYER_CONTROLLER_SPAWN_LOCATION_HANDLE = 19
# CAPTURED 2026-12-21: the client names call 25 as ClientFlushLevelStreaming, three
# places before ClientGotoState in the alphabetical table.
CLIENT_GOTO_STATE = 28
# Near where the real session's camera went (X=-273642.53, Y=-93569.30, Z=1177.78).
DEFAULT_START_LOCATION = (-273642.0, -93569.0, 3000.0)


def build_property_update(handles: list[tuple[int, object]]) -> tuple[bytes, int]:
    """A property block on its own, for an actor channel that is already open."""
    w = BitWriter()
    write_bool_property_block(w, handles)
    return w.to_bytes(), w.num_bits


def build_goto_state(state: str) -> tuple[bytes, int]:
    """ClientGotoState(NewState): one name parameter, sent as text."""
    p = BitWriter()
    p.write_bit(1)                               # parameter sent
    p.write_bit(0)                               # name not hardcoded
    _write_fstring(p, state)
    p.write_int32(0)                             # name number
    return build_server_call(CLIENT_GOTO_STATE, p.num_bits, p.to_bytes())


CLIENT_SET_LOCATION = 12     # Controller::ClientSetLocation; low numbers take 8 index bits


def build_set_location(location) -> tuple[bytes, int]:
    """ClientSetLocation(NewLocation, NewRotation) with a zero rotation."""
    p = BitWriter()
    p.write_bit(1)                               # NewLocation sent
    for part in location:
        p.write_double(float(part))
    p.write_bit(1)                               # NewRotation sent
    p.write_bits(0, 3)                           # pitch, yaw, roll all zero
    return build_server_call(CLIENT_SET_LOCATION, p.num_bits, p.to_bytes(), index_bits=8)


def build_spawn_payload(*, actor_index: int, package_index: int, cdo_index: int,
                        package: str, cdo: str,
                        net_player_index: int | None = None,
                        bool_properties: list[tuple[int, object]] | None = None,
                        extra_exports: list[tuple] | None = None,
                        pad_bits: int = 0) -> tuple[bytes, int]:
    """Exports + new-actor header for one dynamic actor. Pass net_player_index
    for a player controller (it reads one byte plus this game's 32 extra bits
    when its channel opens). bool_properties adds one property block.
    pad_bits appends zero bits, for probing how much the client reads."""
    w = BitWriter()
    cdo_guid = static_guid(cdo_index)
    write_exports(w, [(cdo_guid, cdo, (static_guid(package_index), package, None))]
                  + list(extra_exports or []))
    write_new_actor(w, dynamic_guid(actor_index), cdo_guid)
    if net_player_index is not None:
        w.write_bits(net_player_index, 8)
        w.write_bits(0, PLAYER_CONTROLLER_EXTRA_BITS)
    if bool_properties:
        write_bool_property_block(w, bool_properties)
    for _ in range(pad_bits):
        w.write_bit(0)
    return w.to_bytes(), w.num_bits


# Actors the server knows how to spawn on the client: name -> (package, class
# default object, is it a player controller).
SPAWNABLE = {
    "pc": (PLAYER_CONTROLLER_PACKAGE, PLAYER_CONTROLLER_CDO, True),
    "gamestate": (GAME_STATE_PACKAGE, GAME_STATE_CDO, False),
    "target": ("/Script/Engine", "Default__TargetPoint", False),     # plain engine actor, for probing
}


def build_player_controller_spawn(actor_index: int = 16) -> tuple[bytes, int]:
    return build_spawn_payload(actor_index=actor_index, package_index=1, cdo_index=2,
                               package=PLAYER_CONTROLLER_PACKAGE, cdo=PLAYER_CONTROLLER_CDO,
                               net_player_index=0)


# --- calls from the client (RPCs on an actor channel) -----------------------
# A client RPC arrives as one content block for the channel's actor:
#   bHasRepLayout(1) = 0, bIsActor(1) = 1, NumPayloadBits (SerializeIntPacked)
#   RepIndex (SerializeInt, width depends on the class's field count)
#   NumParamBits (SerializeIntPacked), then the parameters
# Parameters: every non-bool parameter has a one-bit "was sent" flag in front of
# its value; a bool parameter is just its bit.
#
# CAPTURED 2026-12-21: the indices below are what the real client sent on the
# player controller's channel, matched by size and order to its own log of
# "Sent RPC" lines. The index is 7 bits wide for this class.
PLAYER_CONTROLLER_RPCS = {
    80: "ServerSetSpectatorLocation",
    82: "ServerShortTimeout",
    117: "ServerBegunPlay",
    138: "ServerScriptConsoleCommandExec",
}
# Call numbers run in alphabetical order of the call names within a class
# (CAPTURED: 80/82 with ServerSetSpectatorWaiting between; 117 and 138 are 21
# names apart in the executable's list). The ones below are counted from that
# list and are INFERRED until seen.
# Names compare without regard to case, so "Server_..." sorts before "ServerB...".
# CAPTURED 2026-12-21: 115 is Server_FSMLog_SetWatch (the client said so when it
# refused it). Counting back through the eight Server_ debug calls and the
# Client calls gives the two below. 107 is CAPTURED too: the client logged
# "Received RPC: ClientSendGameParams" for it.
CLIENT_SEND_GAME_PARAMS = 107
CLIENT_SET_ADMIN = 108
PLAYER_CONTROLLER_RPCS.update({115: "Server_FSMLog_SetWatch", 116: "Server_SetDebugSelection"})
PLAYER_CONTROLLER_RPCS.update({131: "ServerPlayerWorldReady", 139: "ServerScriptSlashCommandExec",
                               140: "ServerSendChatMessage", 141: "ServerSendWhisper",
                               142: "ServerSetDeclareScriptSettings",
                               143: "ServerSetRemoteControlHold", 144: "ServerSetSessionStruct",
                               145: "ServerTeleport"})
PLAYER_CONTROLLER_INDEX_BITS = 7       # for call numbers below 128 (class has 139..208 fields)


def build_server_call(rep_index: int, param_bits: int = 0, params: bytes = b"",
                      index_bits: int = PLAYER_CONTROLLER_INDEX_BITS) -> tuple[bytes, int]:
    """One call from the server to the channel's actor (same block layout as a
    client call). Zero parameter bits mean "every parameter left at its default"."""
    body = BitWriter()
    body.write_bits(rep_index, index_bits)
    write_netguid(body, param_bits)
    for i in range(param_bits):
        body.write_bit((params[i >> 3] >> (i & 7)) & 1 if (i >> 3) < len(params) else 0)
    w = BitWriter()
    w.write_bit(0)                               # bHasRepLayout
    w.write_bit(1)                               # bIsActor
    write_netguid(w, body.num_bits)
    data = body.to_bytes()
    for i in range(body.num_bits):
        w.write_bit((data[i >> 3] >> (i & 7)) & 1)
    return w.to_bytes(), w.num_bits
ALTA_ADIC_HASH = 0x733E17A0            # the client's NetId dictionary hash (its own log)


@dataclass
class ClientCall:
    rep_index: int
    index_bits: int
    param_bits: int
    params: bytes = field(repr=False, default=b"")

    @property
    def name(self) -> str:
        return PLAYER_CONTROLLER_RPCS.get(self.rep_index, f"call #{self.rep_index}")


def read_client_call(payload: bytes, bits: int) -> ClientCall | None:
    """Parse one client RPC bunch. The RepIndex width is not known in advance, so
    it is taken as the one width for which the parameter length that follows
    exactly fills the rest of the block. Returns None if nothing fits."""
    try:
        r = BitReader(payload, bits)
        has_layout, is_actor = r.read_bit(), r.read_bit()
        if has_layout or not is_actor:
            return None
        block_bits = read_serialize_int_packed(r)
        if block_bits != r.bits_left:
            return None
        start = bits - r.bits_left
    except EOFError:
        return None
    for width in range(6, 12):
        try:
            r = BitReader(payload, bits)
            r.read_bits(start)
            index = r.read_bits(width)
            param_bits = read_serialize_int_packed(r)
            if param_bits != r.bits_left:
                continue
            data = bytearray((param_bits + 7) >> 3)
            for i in range(param_bits):
                if r.read_bit():
                    data[i >> 3] |= 1 << (i & 7)
            return ClientCall(index, width, param_bits, bytes(data))
        except EOFError:
            continue
    return None


@dataclass
class BegunPlay:
    """ServerBegunPlay, the client's first game-specific call after it begins
    play. Field order CAPTURED 2026-12-21 (decodes to the last bit)."""
    user_name: str = field(repr=False, default="")
    character_name: str = field(repr=False, default="")
    dictionary_hash: int | None = None
    message_address: str = field(repr=False, default="")
    session_json: str = field(repr=False, default="")
    observer: bool = False


def read_begun_play(call: ClientCall) -> BegunPlay:
    r = BitReader(call.params, call.param_bits)

    def text() -> str:
        return _read_fstring(r) if r.read_bit() else ""

    out = BegunPlay()
    out.user_name = text()
    out.character_name = text()
    out.dictionary_hash = r.read_uint32() if r.read_bit() else None
    out.message_address = text()
    out.session_json = text()
    out.observer = bool(r.read_bit())
    if r.bits_left:
        raise ValueError(f"ServerBegunPlay: {r.bits_left} bits left over")
    return out


# --- ClientSendGameParams (server -> client, call 107) ----------------------
# READ FROM THE EXECUTABLE 2026-12-21 (reflection tables):
#   Params: FAltaWorldCreationParams
#       Seed uint32, PostGenerationSeed int32, FilterPOISpawnRadius float,
#       FilterPOIFromLocation FVector, NetIdDictionaryHash uint32,
#       PvPOverrides { AreaPercentage float, TierPvPWeights float[] }, bFullPvP bool
#   DevelopmentLinkAddress FString, ServerAddressGuid FString, InAdminCapabilities uint8
# Wire form: stock Unreal RPC parameters. A struct parameter is one "was sent"
# bit, then its members in order with no flags; an FVector is three doubles
# (CAPTURED: the client's own ServerSetSpectatorLocation is 1+192+1+3 bits); a
# dynamic array is a uint16 count then the elements (INFERRED).
REAL_SESSION_SEED = 622                # the seed in the one real-session log


def build_game_params(*, seed: int = REAL_SESSION_SEED, post_generation_seed: int = 0,
                      filter_radius: float = 0.0, filter_from=(0.0, 0.0, 0.0),
                      dictionary_hash: int = ALTA_ADIC_HASH, pvp_area: float = 0.0,
                      pvp_weights=(), full_pvp: bool = False, link_address: str = "",
                      server_guid: str = "", admin: int = 0) -> tuple[bytes, int]:
    import struct as _s
    w = BitWriter()

    def raw(data: bytes) -> None:
        for byte in data:
            w.write_bits(byte, 8)

    w.write_bit(1)                                         # Params sent
    raw(_s.pack("<Iif", seed, post_generation_seed, filter_radius))
    raw(_s.pack("<ddd", *filter_from))
    raw(_s.pack("<If", dictionary_hash, pvp_area))
    raw(_s.pack("<H", len(pvp_weights)))
    for x in pvp_weights:
        raw(_s.pack("<f", x))
    w.write_bit(1 if full_pvp else 0)
    for text in (link_address, server_guid):
        w.write_bit(1 if text else 0)
        if text:
            _write_fstring(w, text)
    w.write_bit(1 if admin else 0)
    if admin:
        w.write_bits(admin, 8)
    return build_server_call(CLIENT_SEND_GAME_PARAMS, w.num_bits, w.to_bytes())
