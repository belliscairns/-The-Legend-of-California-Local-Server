"""The stage after the join: actor spawn messages and the client's calls.

Everything here was checked against the real game on 2026-12-21 (runs
respond-20261221-0012xx to 0018xx). The byte strings below are the client's own
packets with no personal content; ServerBegunPlay is rebuilt with stand-in text.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ds.unreal import actor, bunch
from ds.unreal.bitio import BitReader, BitWriter


def test_spawn_payload_sizes():
    # Sizes the real client accepted with no error.
    _, pc_bits = actor.build_player_controller_spawn()
    assert pc_bits == 845, pc_bits                       # 813 + this game's 32 extra bits
    _, gs_bits = actor.build_spawn_payload(
        actor_index=16, package_index=1, cdo_index=2, package=actor.GAME_STATE_PACKAGE,
        cdo=actor.GAME_STATE_CDO, bool_properties=[(actor.GAME_STATE_BEGUN_PLAY_HANDLE, True)])
    assert gs_bits == 737, gs_bits                       # 709 + 28-bit property block
    mode = actor.static_guid(4)
    _, gm_bits = actor.build_spawn_payload(
        actor_index=16, package_index=1, cdo_index=2, package=actor.GAME_STATE_PACKAGE,
        cdo=actor.GAME_STATE_CDO,
        bool_properties=[(actor.GAME_STATE_BEGUN_PLAY_HANDLE, True),
                         (actor.GAME_STATE_GAME_MODE_CLASS_HANDLE, mode)],
        extra_exports=[(mode, actor.GAME_MODE_CLASS, (actor.static_guid(3), actor.GAME_MODE_PACKAGE, None))])
    # one more export (two guids, two flag bytes, a zero outer, two strings) + handle 16 and its guid
    extra = 8 + 8 + 8 + 8 + 8 + (32 + 8 * (len(actor.GAME_MODE_PACKAGE) + 1)) + (32 + 8 * (len(actor.GAME_MODE_CLASS) + 1))
    assert gm_bits == 737 + extra + 16, (gm_bits, 737 + extra + 16)
    print("OK   spawn payload sizes match what the game accepted")


def test_spawn_bunch_round_trip():
    payload, bits = actor.build_player_controller_spawn()
    data, nbits = bunch.encode_bunch(payload, bits, ch_index=11, ch_sequence=953, name="Actor",
                                     name_index=bunch.NAME_ACTOR_HARDCODED_INDEX,
                                     b_open=True, has_exports=True)
    (b,) = bunch.decode_bunches_ex(BitReader(data, nbits))
    assert (b["channel"], b["name"], b["open"], b["reliable"], b["exports"], b["partial"]) == \
        (11, "Actor", 1, 1, 1, 0), b
    assert b["ch_sequence"] == 953 and b["bits"] == bits and b["payload"] == payload
    r = BitReader(payload, bits)
    assert r.read_bit() == 0 and r.read_uint32() == 1    # no rep-layout export, one GUID
    print("OK   spawn bunch encodes and decodes")


def test_real_client_calls():
    # Real bunch payloads from the client on the player controller's channel.
    short = actor.read_client_call(bytes.fromhex("7a480100"), 25)
    assert (short.name, short.index_bits, short.param_bits) == ("ServerShortTimeout", 7, 0), short
    spectator = actor.read_client_call(bytes.fromhex(
        "e60a40170502000000000000000000000000000000000000000000000004"), 238)
    assert (spectator.name, spectator.param_bits) == ("ServerSetSpectatorLocation", 197), spectator
    assert actor.read_client_call(b"\x00" * 4, 25) is None
    print("OK   real client calls are recognised")


def _begun_play_bunch(user: str, session: str, hash_: int) -> tuple[bytes, int]:
    params = BitWriter()
    for text in (user, ""):
        params.write_bit(1 if text else 0)
        if text:
            bunch._write_fstring(params, text)
    params.write_bit(1); params.write_uint32(hash_)
    params.write_bit(0)                                  # ClientMessageAddress not sent
    params.write_bit(1); bunch._write_fstring(params, session)
    params.write_bit(0)                                  # bInObserver
    body = BitWriter()
    body.write_bits(117, 7)
    actor.write_netguid(body, params.num_bits)
    for i in range(params.num_bits):
        body.write_bit((params.to_bytes()[i >> 3] >> (i & 7)) & 1)
    w = BitWriter()
    w.write_bit(0); w.write_bit(1)
    actor.write_netguid(w, body.num_bits)
    for i in range(body.num_bits):
        w.write_bit((body.to_bytes()[i >> 3] >> (i & 7)) & 1)
    return w.to_bytes(), w.num_bits


def test_begun_play_through_server():
    from ds.server import DSProtocol

    class FakeTransport:
        def __init__(self): self.sent = []
        def sendto(self, data, addr): self.sent.append(data)

    proto = DSProtocol(log_level="off")
    proto.transport = FakeTransport()
    addr = ("127.0.0.1", 50000)
    proto.actor_channels[11] = "pc"
    payload, bits = _begun_play_bunch("tester", '{"Data": {}}', actor.ALTA_ADIC_HASH)
    proto._drive_actor_channel(addr, 11, {"payload": payload, "bits": bits})
    bp = proto.begun_play
    assert bp is not None and bp.user_name == "tester" and bp.session_json == '{"Data": {}}'
    assert bp.dictionary_hash == actor.ALTA_ADIC_HASH and bp.observer is False
    assert proto.client_calls == {"ServerBegunPlay": 1}, proto.client_calls
    assert "tester" not in repr(bp), "names must stay out of logs"
    print("OK   ServerBegunPlay is decoded by the server and names stay out of its repr")


def test_game_params_size():
    payload, bits = actor.build_game_params()
    call = actor.read_client_call(payload, bits)          # same block layout both ways
    assert (call.rep_index, call.index_bits) == (actor.CLIENT_SEND_GAME_PARAMS, 7), call
    # 1 + three 32-bit + three doubles + two 32-bit + uint16 count + bool + 3 "not sent" flags
    assert call.param_bits == 1 + 96 + 192 + 64 + 16 + 1 + 3, call.param_bits
    assert call.params[0] >> 1 | (call.params[1] & 1) << 7 == actor.REAL_SESSION_SEED & 0xFF
    print("OK   ClientSendGameParams carries the world-creation struct")


for test in (test_game_params_size, test_spawn_payload_sizes, test_spawn_bunch_round_trip, test_real_client_calls,
             test_begun_play_through_server):
    test()
print("actor spawn tests passed")
