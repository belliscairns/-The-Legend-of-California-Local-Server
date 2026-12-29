"""The text calls for the player's screen and log (ds/hud.py): the worked examples of
project-status/09-game-systems/HUD_RPC_WIRE.md byte for byte, and each block read back. Standalone:
    .venv\\Scripts\\python.exe tests\\test_hud.py
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ds import hud
from ds.unreal import actor, rpc_table as rt
from ds.unreal.bitio import BitReader, BitWriter
from ds.unreal.bunch import _read_fstring, read_serialize_int_packed

# From HUD_RPC_WIRE.md, sections 6 and 7 (made-up values, no account data).
CHAT_PARAMS_HEX = "0f0000008ed8dec4c2d8000e000000a0a50114000000a80348000000405466071000"
CHAT_BLOCK_HEX = "26119837081e0000001cb1bd8985b1011c000000404b032800000050079000000080a8cc0e2000"
MESSAGE_PARAMS_HEX = "0d000000d0cad8d8de000400000502"
MESSAGE_BLOCK_HEX = "16087ccc1b000000a095b1b1bd010800000a04"


def open_block(data: bytes, bits: int, index_bits: int = 7):
    """Read a content block back: (call number, parameter bit count, reader placed at the parameters)."""
    r = BitReader(data, bits)
    assert r.read_bit() == 0                     # bHasRepLayout
    assert r.read_bit() == 1                     # bIsActor
    body_bits = read_serialize_int_packed(r)
    assert body_bits == r.bits_left, (body_bits, r.bits_left)
    index = r.read_bits(index_bits)
    param_bits = read_serialize_int_packed(r)
    assert param_bits == r.bits_left, (param_bits, r.bits_left)
    return index, param_bits, r


def read_text_param(r: BitReader):
    return _read_fstring(r) if r.read_bit() else None


def test_call_numbers_and_index_width():
    assert (hud.CLIENT_MESSAGE, hud.CLIENT_CHAT_MESSAGE_REJECTED, hud.CLIENT_CONSOLE_EXECUTE,
            hud.CLIENT_CONSOLE_MESSAGE, hud.CLIENT_DIAGNOSTIC_MESSAGE,
            hud.CLIENT_RECEIVE_CHAT_MESSAGE) == (31, 96, 97, 98, 100, 102)
    # Every one of them is a reliable server -> client call in the table.
    for index in (31, 96, 97, 98, 100, 102):
        f = rt.TABLE[index]
        assert f.direction == "client" and f.reliable, f
    # 7 index bits for the whole range of field counts that the captured calls allow for 96..102.
    for index in (96, 97, 98, 100, 102):
        assert {rt.rep_index_bits(index, m) for m in range(139, 209)} == {7}, index
    # Call 31 is 7 bits while the class has at most 158 fields (Max <= 159). ClientGotoState (28) was
    # received at 7 bits, which needs Max <= 156, so 31 is 7 bits too.
    assert rt.rep_index_bits(31) == 7
    assert {rt.rep_index_bits(31, m) for m in range(139, 157)} == {7}
    assert actor.PLAYER_CONTROLLER_INDEX_BITS == 7


def test_chat_line_worked_example():
    data, bits = hud.build_chat_message("hi", channel_name="Global", sender_user_id="u",
                                        sender_display_name="Dev", channel_type=0, send_defaults=True)
    assert bits == 310, bits
    assert data.hex() == CHAT_BLOCK_HEX, data.hex()
    index, param_bits, r = open_block(data, bits)
    assert (index, param_bits) == (102, 269)
    # The parameter bits on their own match the report's parameter bytes.
    start = bits - param_bits
    w = BitWriter()
    for i in range(param_bits):
        w.write_bit((data[(start + i) >> 3] >> ((start + i) & 7)) & 1)
    assert w.to_bytes().hex() == CHAT_PARAMS_HEX, w.to_bytes().hex()
    assert [read_text_param(r) for _ in range(4)] == ["Global", "hi", "u", "Dev"]
    assert r.read_bit() == 1 and r.read_bits(8) == 0 and r.bits_left == 0


def test_client_message_worked_example():
    data, bits = hud.build_client_message("hello", life_time=5.0)
    assert bits == 148, bits
    assert data.hex() == MESSAGE_BLOCK_HEX, data.hex()
    index, param_bits, r = open_block(data, bits)
    assert (index, param_bits) == (31, 115)
    start = bits - param_bits
    w = BitWriter()
    for i in range(param_bits):
        w.write_bit((data[(start + i) >> 3] >> ((start + i) & 7)) & 1)
    assert w.to_bytes().hex() == MESSAGE_PARAMS_HEX, w.to_bytes().hex()
    assert read_text_param(r) == "hello"
    assert r.read_bit() == 0                     # Type not sent
    assert r.read_bit() == 1 and r.read_float() == 5.0 and r.bits_left == 0


def test_client_message_with_a_type_name():
    # The name is written the way actor.build_goto_state writes one, which the game accepted.
    data, bits = hud.build_client_message("x", msg_type="Event")
    index, param_bits, r = open_block(data, bits)
    assert index == 31
    assert read_text_param(r) == "x"
    assert r.read_bit() == 1 and r.read_bit() == 0     # sent, not hardcoded
    assert _read_fstring(r) == "Event" and r.read_uint32() == 0
    assert r.read_bit() == 0 and r.bits_left == 0    # life time left at 0
    goto, goto_bits = actor.build_goto_state("Event")
    _, _, g = open_block(goto, goto_bits)
    assert g.read_bit() == 1 and g.read_bit() == 0 and _read_fstring(g) == "Event" and g.read_uint32() == 0


def test_one_text_calls():
    for build, index in ((hud.build_diagnostic_message, 100), (hud.build_console_message, 98),
                         (hud.build_console_command, 97)):
        data, bits = build("Local server says hello")
        got, param_bits, r = open_block(data, bits)
        assert got == index
        assert param_bits == 1 + 32 + 8 * (len("Local server says hello") + 1), param_bits
        assert read_text_param(r) == "Local server says hello" and r.bits_left == 0
    # Worked bytes for the shortest case: ClientDiagnosticMessage("hi") = 57 parameter bits.
    data, bits = hud.build_diagnostic_message("hi")
    assert (bits, data.hex()) == (82, "4292e50e000000a0a50100"), (bits, data.hex())
    # An empty text is a parameter left at its default: one zero bit, as the engine sends it.
    data, bits = hud.build_console_message("")
    assert open_block(data, bits)[:2] == (98, 1)
    data, bits = hud.build_console_message("", send_defaults=True)
    assert open_block(data, bits)[:2] == (98, 33)


def test_chat_defaults_copy_the_games_test_command():
    data, bits = hud.build_chat_message("hello")
    index, _, r = open_block(data, bits)
    assert index == 102
    assert [read_text_param(r) for _ in range(4)] == ["DedicatedServerGlobalChat", "hello", "local-server",
                                                      "Server"]
    assert r.read_bit() == 1 and r.read_bits(8) == hud.CHANNEL_GROUP == 2 and r.bits_left == 0
    # Channel type 0 is the default value, so the engine form leaves it out.
    data, bits = hud.build_chat_message("hello", channel_type=hud.CHANNEL_UNKNOWN)
    _, _, r = open_block(data, bits)
    for _ in range(4):
        read_text_param(r)
    assert r.read_bit() == 0 and r.bits_left == 0
    assert hud.CHANNEL_TYPES == (0, 1, 2, 3, 4)


def test_chat_rejected():
    data, bits = hud.build_chat_rejected("LOCAL_SERVER_HELLO", not_after="never")
    index, _, r = open_block(data, bits)
    assert index == 96
    assert read_text_param(r) == "DedicatedServerGlobalChat" and read_text_param(r) is None
    assert r.read_bit() == 1 and r.read_bits(8) == 2
    assert [read_text_param(r) for _ in range(3)] == ["LOCAL_SERVER_HELLO", None, "never"]
    assert r.bits_left == 0


def test_text_outside_ascii_and_limits():
    data, bits = hud.build_console_message("caf\u00e9")
    _, param_bits, r = open_block(data, bits)
    assert param_bits == 1 + 32 + 16 * 5
    assert r.read_bit() == 1
    assert struct.unpack("<i", struct.pack("<I", r.read_uint32()))[0] == -5      # 4 characters + the zero
    assert r.read_bytes(10).decode("utf-16-le") == "caf\u00e9\x00" and r.bits_left == 0
    data, bits = hud.build_console_message("caf\u00e9")
    _, _, r = open_block(data, bits)
    assert read_text_param(r) == "caf\u00e9"
    for bad in (lambda: hud.build_console_message("a\x00b"),
                lambda: hud.build_console_message("x" * 900),
                lambda: hud.build_chat_message("x", channel_type=256)):
        try:
            bad()
        except ValueError:
            continue
        raise AssertionError("expected ValueError")


def test_builders_by_kind():
    assert set(hud.BUILDERS) == {"diag", "console", "command", "message", "chat", "rejected"}
    for kind, (index, _) in hud.BUILDERS.items():
        data, bits = hud.build(kind, "hello")
        assert open_block(data, bits)[0] == index, kind
        assert hud.call_name(kind) == rt.name_of(index)
    assert hud.call_name("diag") == "ClientDiagnosticMessage"
    assert hud.build("diag", "hello") == hud.build_diagnostic_message("hello")


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print("PASS", t.__name__)
        except Exception as e:  # noqa: BLE001
            failed += 1
            print("FAIL", t.__name__, repr(e))
    print(f"{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
