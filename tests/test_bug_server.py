"""Bug-hunt checks for the server core, saving and re-joining (team-d-2026-12-24, worker 11).

Read-only findings turned into executable guards. Run by claude-code-1 only:

    cd alta-local-server
    PYTHONPATH=. PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe -I tests/test_bug_server.py

Each check asserts the DESIRED (fixed) behaviour. Findings 1 and 2 are repaired (24 and 25 December 2026). Finding 3 was no
fault: see test_world_packets_max_within_game_limit. All checks must pass.

No port is bound, the game/server are never started, and only this file's own
module imports touch the repo. Nothing is written to disk.
"""
from __future__ import annotations

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / "ds"


# --- finding 1: events.forget() must run even if the previous join's save() raises ----------------
def test_forget_runs_even_if_last_save_raises() -> None:
    from ds.world import events, progression

    class _Raiser:
        def save(self):
            raise RuntimeError("save blew up on rejoin")

    events.forget()                       # clean slate
    events.listen(lambda what, facts: None)   # a listener left by the "previous join"
    old_last = progression._last
    progression._last = _Raiser()
    try:
        try:
            progression.from_env(object())    # minimal stub: save() raises before any server use
        except Exception:                     # noqa: BLE001 - from_env currently lets it escape
            pass
        assert events._listeners == [], (
            "events.forget() must clear listeners from the previous join even when "
            "_last.save() raises; otherwise the next join double-counts every event")
    finally:
        progression._last = old_last
        events.forget()


# --- finding 2: _died (player-death listeners) should not survive a new game ----------------------
def test_died_reset_on_new_game() -> None:
    from ds.world.sim import Simulation

    sim = Simulation()
    sim.on_player_died(lambda: None)
    sim.new_game()
    assert sim._died == [], (
        "Simulation.new_game() should reset _died; stale death listeners from a "
        "previous join must not accumulate and fire again")
    sim.on_player_died(lambda: None)
    sim.new_player()                      # a world that is kept over the joins (kept.py) runs only this half
    assert sim._died == []


# --- finding 3: the packet clamp max must stay within what the client reassembles -----------------
def test_world_packets_clamp() -> None:
    from ds.server import world_packets
    assert world_packets(None) == 12          # default
    assert world_packets("0") == 1            # floor
    assert world_packets("not-a-number") == 12  # garbage falls back, server still starts
    assert world_packets("7") == 7            # in range, untouched


def test_world_packets_max_within_game_limit() -> None:
    """The check used to ask for 24 at most, because its writer BELIEVED that the client joins no more ("UNKNOWN", team D note
    11, finding 3). The game says its limit itself: net.MaxConstructedPartialBunchSizeBytes = 524288, READ in its own
    settings (project-status/02-run-and-tools/console/console_cvars_live.txt, line 1809, from the running game; ASSET_MAP.md, DefaultEngine lines
    455 to 464). So the check is against that number."""
    from ds.server import world_packets
    from ds.unreal.bunch import SPLIT_PIECE_BITS
    game_limit = 524288
    assert world_packets("999") * SPLIT_PIECE_BITS // 8 <= game_limit, "bigger than what the client reassembles"


# --- finding: only the known logging-mirror bare except in the server core ------------------------
def test_only_known_bare_except_in_core() -> None:
    pattern = re.compile(r"except Exception:\s*(#[^\n]*)?\n\s*pass\b")
    offenders: list[str] = []
    for name in ("server.py", "play.py"):
        src = (CORE / name).read_text(encoding="utf-8")
        for m in pattern.finditer(src):
            line = src.count("\n", 0, m.start()) + 1
            # The only accepted one: _EventHandler.emit mirrors log lines into events.txt.
            if not (name == "play.py" and "def emit(" in src[max(0, m.start() - 400):m.start()]):
                offenders.append(f"{name}:{line}")
    assert not offenders, f"unexpected bare 'except Exception: pass' in core: {offenders}"


TESTS = [
    ("test_forget_runs_even_if_last_save_raises", test_forget_runs_even_if_last_save_raises, "PASS"),
    ("test_died_reset_on_new_game", test_died_reset_on_new_game, "PASS"),
    ("test_world_packets_clamp", test_world_packets_clamp, "PASS"),
    ("test_world_packets_max_within_game_limit", test_world_packets_max_within_game_limit, "PASS"),
    ("test_only_known_bare_except_in_core", test_only_known_bare_except_in_core, "PASS"),
]


def main() -> int:
    surprises = 0
    for name, fn, expected in TESTS:
        try:
            fn()
            got = "PASS"
            detail = ""
        except AssertionError as ex:
            got = "FAIL"
            detail = f"  ({str(ex).splitlines()[0]})"
        except Exception as ex:  # noqa: BLE001 - setup trouble is itself worth seeing
            got = "ERROR"
            detail = f"  ({type(ex).__name__}: {ex})"
        mark = "ok" if got == expected else ">>> UNEXPECTED"
        if got != expected:
            surprises += 1
        print(f"[{got:5}] expected {expected:4} {mark:14} {name}{detail}")
    print(f"\n{surprises} surprise(s); 0 is correct.")
    return 1 if surprises else 0


if __name__ == "__main__":
    raise SystemExit(main())
