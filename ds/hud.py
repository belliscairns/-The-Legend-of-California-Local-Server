"""Text for the player: content blocks for the server -> client calls that carry a line of text.

Pure functions. Each returns (bytes, bits): the content block that goes into one reliable bunch on the
player controller's actor channel, the same way ClientSendGameParams (call 107) is sent:

    payload, bits = hud.build_diagnostic_message("hello")
    self._send_bunch(addr, payload, bits, ch_index=channel, name="Actor",
                     name_index=bunch_mod.NAME_ACTOR_HARDCODED_INDEX)

Nothing here sends anything, and no existing module is changed. The call numbers come from
ds/unreal/rpc_table.py, the block layout from ds/unreal/actor.build_server_call, the string form from
ds/unreal/bunch._write_fstring.

What each call does in the game (READ in the client exe on 21 December 2026; notes with the addresses:
emulator_out/ghidra/out/step6/h2hudmessage/NOTES.md). "Console" is the game's own drop-down console, which
exists in this build (SEEN in a running game).

  kind       call  name                        what the game does with the text
  "diag"     100   ClientDiagnosticMessage     writes "LogConsoleResponse: Warning: <text>" to client.log, always;
                                               lines of that log category also go to the console's scrollback
  "console"   98   ClientConsoleMessage        adds the text to the console's scrollback (seen with the console
                                               open); not written to client.log
  "command"   97   ClientConsoleExecute        runs the text as a console command in the game
  "message"   31   ClientMessage               stock Unreal: needs a game state, then the same as "console"
  "chat"     102   ClientReceiveChatMessage    builds a chat event and hands it to the chat widgets; shown only if
                                               the HUD has its chat widget; logs a warning if the game has no
                                               online platform client
  "rejected"  96   ClientChatMessageRejected   writes "LogAltaOnline: [ClientChat] Chat rejected by policy on
                                               channel '<ChannelName>': reasonCode=<ReasonCode> notAfter=<NotAfter>"
                                               to client.log, then hands a "rejected" chat event to the widgets
  (not built here: 99 ClientCopyToClipboard, which replaces the Windows clipboard with the text)

Parameters on the wire (stock Unreal, see project-status/09-game-systems/HUD_RPC_WIRE.md): every parameter has
a one-bit "was sent" flag in front of its value. The real engine leaves out a parameter that still has its
default (empty text, 0, no name); so does this module, unless send_defaults=True.
"""
from __future__ import annotations

from .unreal import actor, rpc_table
from .unreal.bitio import BitWriter
from .unreal.bunch import _write_fstring

# Call numbers, from the table read out of the executable.
CLIENT_MESSAGE = rpc_table.index_of("ClientMessage")                              # 31
CLIENT_CHAT_MESSAGE_REJECTED = rpc_table.index_of("ClientChatMessageRejected")    # 96
CLIENT_CONSOLE_EXECUTE = rpc_table.index_of("ClientConsoleExecute")               # 97
CLIENT_CONSOLE_MESSAGE = rpc_table.index_of("ClientConsoleMessage")               # 98
CLIENT_DIAGNOSTIC_MESSAGE = rpc_table.index_of("ClientDiagnosticMessage")         # 100
CLIENT_RECEIVE_CHAT_MESSAGE = rpc_table.index_of("ClientReceiveChatMessage")      # 102

# EAltaChatChannelType (READ in the class dump, AltaGame_structs.hpp). The parameter itself is a plain byte.
CHANNEL_UNKNOWN = 0
CHANNEL_PERSONAL = 1        # a whisper: the game then fills in the other player's name
CHANNEL_GROUP = 2           # what the game's own test command Alta.ReceiveChat uses
CHANNEL_SAY = 3
CHANNEL_COMPANY = 4
CHANNEL_TYPES = (CHANNEL_UNKNOWN, CHANNEL_PERSONAL, CHANNEL_GROUP, CHANNEL_SAY, CHANNEL_COMPANY)

# The channel name the game's own test command uses for "the global channel" (SEEN in the running game: the
# text of the global at 14f32ce48).
GLOBAL_CHANNEL_NAME = "DedicatedServerGlobalChat"
# Made-up sender values. The game marks a line "sent by self" when SenderUserId equals its own user id, and
# looks the display name up itself when SenderDisplayName is empty.
DEFAULT_SENDER_USER_ID = "local-server"
DEFAULT_SENDER_DISPLAY_NAME = "Server"

# One call must fit one bunch: this server does not split a bunch it sends. INFERRED safe size.
MAX_CONTENT_BITS = 6400


def write_text(w: BitWriter, text: str) -> None:
    """One string value (FString): int32 length with the ending zero, then the characters. Plain ASCII goes
    through the existing writer; anything else is written as UTF-16 with a negative length, the engine's form."""
    if "\x00" in text:
        raise ValueError("text must not contain a zero character")
    if text.isascii():
        _write_fstring(w, text)
        return
    data = (text + "\x00").encode("utf-16-le")
    w.write_int32(-(len(data) // 2))
    w.write_bytes(data)


def _text_param(w: BitWriter, text: str, send_defaults: bool) -> None:
    sent = bool(text) or send_defaults
    w.write_bit(1 if sent else 0)
    if sent:
        write_text(w, text)


def _byte_param(w: BitWriter, value: int, send_defaults: bool) -> None:
    if not 0 <= value <= 255:
        raise ValueError(f"byte parameter out of range: {value}")
    sent = bool(value) or send_defaults
    w.write_bit(1 if sent else 0)
    if sent:
        w.write_bits(value, 8)


def _call(index: int, params: BitWriter) -> tuple[bytes, int]:
    data, bits = actor.build_server_call(index, params.num_bits, params.to_bytes(),
                                         index_bits=rpc_table.rep_index_bits(index))
    if bits > MAX_CONTENT_BITS:
        raise ValueError(f"{rpc_table.name_of(index)}: {bits} bits is too long for one bunch "
                         f"(limit {MAX_CONTENT_BITS}); shorten the text")
    return data, bits


def _one_text_call(index: int, text: str, send_defaults: bool) -> tuple[bytes, int]:
    p = BitWriter()
    _text_param(p, text, send_defaults)
    return _call(index, p)


def build_diagnostic_message(text: str, *, send_defaults: bool = False) -> tuple[bytes, int]:
    """Call 100 ClientDiagnosticMessage(Message). The game logs the text as a LogConsoleResponse warning."""
    return _one_text_call(CLIENT_DIAGNOSTIC_MESSAGE, text, send_defaults)


def build_console_message(text: str, *, send_defaults: bool = False) -> tuple[bytes, int]:
    """Call 98 ClientConsoleMessage(Message). The game adds the text to its console's scrollback."""
    return _one_text_call(CLIENT_CONSOLE_MESSAGE, text, send_defaults)


def build_console_command(command: str, *, send_defaults: bool = False) -> tuple[bytes, int]:
    """Call 97 ClientConsoleExecute(Command). The game runs the text as a console command."""
    return _one_text_call(CLIENT_CONSOLE_EXECUTE, command, send_defaults)


def build_client_message(text: str, *, msg_type: str | None = None, life_time: float = 0.0,
                         send_defaults: bool = False) -> tuple[bytes, int]:
    """Call 31 ClientMessage(S, Type, MsgLifeTime), stock Unreal. With no Type the game uses "Event"; the
    Type "Say" would put the sender's player name in front. The name is written as text, the way
    actor.build_goto_state writes one (bit 0 = not a hardcoded name, the text, int32 number 0)."""
    p = BitWriter()
    _text_param(p, text, send_defaults)
    p.write_bit(1 if msg_type else 0)
    if msg_type:
        p.write_bit(0)                               # name not hardcoded
        write_text(p, msg_type)
        p.write_int32(0)                             # name number
    sent = bool(life_time) or send_defaults
    p.write_bit(1 if sent else 0)
    if sent:
        p.write_float(float(life_time))
    return _call(CLIENT_MESSAGE, p)


def build_chat_message(message: str, *, channel_name: str = GLOBAL_CHANNEL_NAME,
                       sender_user_id: str = DEFAULT_SENDER_USER_ID,
                       sender_display_name: str = DEFAULT_SENDER_DISPLAY_NAME,
                       channel_type: int = CHANNEL_GROUP,
                       send_defaults: bool = False) -> tuple[bytes, int]:
    """Call 102 ClientReceiveChatMessage(ChannelName, Message, SenderUserId, SenderDisplayName, ChannelType).
    The defaults copy what the game's own test command Alta.ReceiveChat builds: the global channel, type GROUP."""
    p = BitWriter()
    for text in (channel_name, message, sender_user_id, sender_display_name):
        _text_param(p, text, send_defaults)
    _byte_param(p, channel_type, send_defaults)
    return _call(CLIENT_RECEIVE_CHAT_MESSAGE, p)


def build_chat_rejected(reason_code: str, *, channel_name: str = GLOBAL_CHANNEL_NAME, rejected_message: str = "",
                        channel_type: int = CHANNEL_GROUP, player_facing_key: str = "", not_after: str = "",
                        send_defaults: bool = False) -> tuple[bytes, int]:
    """Call 96 ClientChatMessageRejected(ChannelName, RejectedMessage, ChannelType, ReasonCode, PlayerFacingKey,
    NotAfter). The game logs ChannelName, ReasonCode and NotAfter at the normal log level."""
    p = BitWriter()
    _text_param(p, channel_name, send_defaults)
    _text_param(p, rejected_message, send_defaults)
    _byte_param(p, channel_type, send_defaults)
    for text in (reason_code, player_facing_key, not_after):
        _text_param(p, text, send_defaults)
    return _call(CLIENT_CHAT_MESSAGE_REJECTED, p)


# Short names for a switch in the server: kind -> (call number, builder taking one text).
BUILDERS = {
    "diag": (CLIENT_DIAGNOSTIC_MESSAGE, build_diagnostic_message),
    "console": (CLIENT_CONSOLE_MESSAGE, build_console_message),
    "command": (CLIENT_CONSOLE_EXECUTE, build_console_command),
    "message": (CLIENT_MESSAGE, build_client_message),
    "chat": (CLIENT_RECEIVE_CHAT_MESSAGE, build_chat_message),
    "rejected": (CLIENT_CHAT_MESSAGE_REJECTED, build_chat_rejected),
}


def build(kind: str, text: str) -> tuple[bytes, int]:
    """The content block for one kind of text call (a key of BUILDERS)."""
    return BUILDERS[kind][1](text)


def call_name(kind: str) -> str:
    return rpc_table.name_of(BUILDERS[kind][0])
