"""Replicated-property handle layout. Standalone (no pytest):
    alta-local-server\\.venv\\Scripts\\python.exe tests\\test_replayout.py

Proves the handle-generation method by reproducing the two CAPTURED anchors on
the game state (GameModeClass=16, bReplicatedHasBegunPlay=18) from the reflection
tables in ds/unreal/replayout.py. If the executable is present it also re-reads
the reflection tables live and confirms they still match (never launches the
game -- static read only); if it is absent that check is skipped, not failed.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal import replayout
from ds.unreal.replayout import rep_handles, handle_of

results = {"pass": 0, "fail": 0}


def _ok(n):
    results["pass"] += 1
    print("OK   " + n)


def _bad(n, e):
    results["fail"] += 1
    print(f"FAIL {n}: {e}")


def test_game_state_begun_play_is_handle_18():
    # The headline proof: the method must put bReplicatedHasBegunPlay at 18.
    assert handle_of("AltaGameState", "bReplicatedHasBegunPlay") == 18
    # ...and it must be the game state's handle, not some other class's handle 18.
    h18 = [e for e in rep_handles("AltaGameState") if e.handle == 18]
    assert h18 and h18[0].name == "bReplicatedHasBegunPlay" and h18[0].owner == "AGameStateBase"


def test_game_state_game_mode_class_is_handle_16():
    # Independent CAPTURED anchor: same base (15) must also yield 16 here.
    assert handle_of("AltaGameState", "GameModeClass") == 16
    assert handle_of("AltaGameState", "SpectatorClass") == 17


def test_actor_base_is_15_handles_wide():
    # The whole scheme rests on AActor occupying handles 1..15. The last AActor
    # handle is Instigator at 15; the next class starts at 16.
    actor = [e for e in rep_handles("AltaGameState") if e.owner == "AActor"]
    assert len(actor) == 15
    assert actor[-1].name == "Instigator" and actor[-1].handle == 15


def test_handles_are_contiguous_and_parent_first():
    for cls in ("AltaGameState", "AltaPlayerController", "AltaPlayerState", "SpectatorPawn"):
        hs = rep_handles(cls)
        assert [e.handle for e in hs] == list(range(1, len(hs) + 1)), cls
        # parents first: AActor handles must all precede any non-AActor handle.
        last_actor = max((e.handle for e in hs if e.owner == "AActor"), default=0)
        first_other = min((e.handle for e in hs if e.owner != "AActor"), default=10**9)
        assert last_actor < first_other, cls


def test_player_controller_camera_lever():
    # The camera proposal depends on these exact handles.
    assert handle_of("AltaPlayerController", "Pawn") == 17
    assert handle_of("AltaPlayerController", "SpawnLocation") == 19
    assert replayout.PLAYER_CONTROLLER_SPAWN_LOCATION == 19


def test_module_constants_match_actor_py():
    # replayout must agree with the magic numbers the running server already uses.
    assert replayout.GAME_STATE_GAME_MODE_CLASS == 16
    assert replayout.GAME_STATE_BEGUN_PLAY == 18


def test_unknown_class_and_prop_raise():
    try:
        rep_handles("NotAClass")
        raise AssertionError("expected KeyError for unknown class")
    except KeyError:
        pass
    try:
        handle_of("AltaGameState", "NoSuchProp")
        raise AssertionError("expected KeyError for unknown prop")
    except KeyError:
        pass


def test_live_reflection_matches_tables_if_exe_present():
    # Bonus: reproduce the tables straight from the exe reflection data. Skipped
    # (not failed) when the exe or refl.py is not reachable.
    try:
        problems = replayout.verify_against_exe()
    except (FileNotFoundError, IndexError, OSError) as e:
        print(f"SKIP live-exe check ({type(e).__name__}: {e})")
        return
    assert problems == [], f"reflection/table mismatch: {problems}"
    print("     (live-exe reflection check passed)")


TESTS = [
    test_game_state_begun_play_is_handle_18,
    test_game_state_game_mode_class_is_handle_16,
    test_actor_base_is_15_handles_wide,
    test_handles_are_contiguous_and_parent_first,
    test_player_controller_camera_lever,
    test_module_constants_match_actor_py,
    test_unknown_class_and_prop_raise,
    test_live_reflection_matches_tables_if_exe_present,
]

if __name__ == "__main__":
    for t in TESTS:
        try:
            t()
            _ok(t.__name__)
        except Exception as e:  # noqa: BLE001 - standalone runner reports every failure
            _bad(t.__name__, e)
    print(f"\n{results['pass']} pass, {results['fail']} fail")
    print("PASS" if results["fail"] == 0 else "FAILED")
    sys.exit(1 if results["fail"] else 0)
