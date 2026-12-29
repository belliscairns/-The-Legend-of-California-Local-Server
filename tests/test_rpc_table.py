"""The player-controller net-field table (ds/unreal/rpc_table.py) against the
call numbers captured from the real game on 2026-12-21. Standalone:
    .venv\\Scripts\\python.exe tests\\test_rpc_table.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ds.unreal import actor, rpc_table as rt

# CAPTURED: index -> name, from the game's own log of sent/received calls.
CAPTURED = {
    80: "ServerSetSpectatorLocation",
    82: "ServerShortTimeout",
    107: "ClientSendGameParams",
    115: "Server_FSMLog_SetWatch",
    117: "ServerBegunPlay",
    138: "ServerScriptConsoleCommandExec",
}


def test_six_captured_indices():
    for index, name in CAPTURED.items():
        assert rt.index_of(name) == index, (name, rt.index_of(name), index)
        assert rt.name_of(index) == name


def test_class_counts():
    per = {}
    for f in rt.TABLE:
        per.setdefault((f.owner, f.kind), 0)
        per[(f.owner, f.kind)] += 1
    assert per == {
        ("Actor", "property"): 10,
        ("Controller", "property"): 2, ("Controller", "function"): 2,
        ("PlayerController", "property"): 2, ("PlayerController", "function"): 77,
        ("AltaGamePlayerController", "function"): 53,
    }, per
    assert rt.NATIVE_FIELD_COUNT == 146


def test_order_is_parents_first_then_case_insensitive_names():
    order = ["Actor", "Controller", "PlayerController", "AltaGamePlayerController"]
    last_class, last_kind, last_name = -1, None, ""
    for f in rt.TABLE:
        c = order.index(f.owner)
        assert c >= last_class
        if c != last_class:
            last_class, last_kind, last_name = c, f.kind, ""
        if f.kind == "function":
            if last_kind == "function":
                assert f.name.lower() > last_name.lower(), (last_name, f.name)
            last_name = f.name
        else:
            assert last_kind == "property", f   # properties come before functions
        last_kind = f.kind


def test_agrees_with_actor_module():
    # Every index actor.py already uses must name the same call here.
    for index, name in actor.PLAYER_CONTROLLER_RPCS.items():
        assert rt.name_of(index) == name, (index, name, rt.name_of(index))
    assert rt.index_of("ClientSendGameParams") == actor.CLIENT_SEND_GAME_PARAMS
    assert rt.index_of("ClientSetAdmin") == actor.CLIENT_SET_ADMIN


def test_directions_and_params():
    assert rt.BY_NAME["ServerBegunPlay"].direction == "server"
    assert rt.BY_NAME["ClientSendGameParams"].direction == "client"
    assert [p[0] for p in rt.BY_NAME["ServerBegunPlay"].params] == [
        "InAltaUserNameOverride", "InAltaCharacterNameOverride", "InNetIdDictionaryHash",
        "ClientMessageAddress", "InSessionStructJson", "bInObserver"]
    assert [p[1] for p in rt.BY_NAME["ClientSendGameParams"].params] == [
        "FAltaWorldCreationParams", "Str", "Str", "Byte"]
    assert rt.BY_NAME["ServerPlayerWorldReady"].params == (
        ("Settings", "Array<FAltaDeclareScriptSettingSavedValueCompressed>", "in"),)
    loc = rt.BY_NAME["ClientSetLocation"]
    assert (loc.index, loc.direction, loc.reliable) == (12, "client", True)


def test_rep_index_widths_match_captures():
    # CAPTURED: 80 and 117 arrived in 7 bits, 138 in 8.
    assert rt.rep_index_bits(80) == 7
    assert rt.rep_index_bits(117) == 7
    assert rt.rep_index_bits(138) == 8
    assert rt.rep_index_bits(107) == 7
    # Native-only Max 147: low indices need 8 bits (INFERRED).
    assert rt.rep_index_bits(12) == 8
    assert rt.rep_index_bits(19) == 7


def test_world_ready_round_trip():
    settings = [(0x1122334455667788, 0, 1.5, False, 0), (7, 1, 0.0, True, 0), (9, 2, 0.0, False, 3)]
    data, bits = rt.build_player_world_ready(settings)
    assert bits == 1 + 16 + 3 * (64 + 2 + 32 + 1 + 64)
    out = rt.read_player_world_ready(data, bits)
    assert [s["type"] for s in out] == ["Number", "Bool", "Enum"]
    assert out[0]["number"] == 1.5 and out[1]["bool"] is True
    assert rt.read_player_world_ready(b"", 0) == []
    data, bits = rt.build_player_world_ready([])
    assert rt.read_player_world_ready(data, bits) == []


def test_handshake_id_bits_match_actor():
    assert rt.CLIENT_HANDSHAKE_ID_BITS == actor.PLAYER_CONTROLLER_EXTRA_BITS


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
