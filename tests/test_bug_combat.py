"""Bug-hunt checks for fighting / health / death (team-d N=8, 24 Dec 2026).

Run (claude-code-1 only; this worker never runs it):
    cd alta-local-server
    PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe tests/test_bug_combat.py

Plain-script tests, no pytest. Each check prints its own line. Checks tagged
[EXPECT-FAIL] demonstrate a fault/divergence found in the review and are
expected to raise AssertionError TODAY; [EXPECT-PASS] are sanity anchors that
should already hold. See project-status/swarm-findings/team-d-2026-12-24/
8-bugs-combat-health.md for the write-up. Self-contained: only health.py and
downed.py are exercised (no world/combat fakes), so an import error here is a
real problem, not test scaffolding.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FAILED: list[str] = []


def check(name: str, fn) -> None:
    try:
        fn()
        print("ok   ", name)
    except AssertionError as ex:
        print("FAIL ", name, "->", ex)
        FAILED.append(name)


# --- 1 & 2: HUD branch bits disagree with the .wounded/.critical properties at
# the exact threshold. health.py uses `<` for the properties (lines 137, 140)
# but component_branch uses `>`/`<=` (lines 292-293). At exactly 50% or 25%
# health the HUD paints a state the booleans deny. Harm: cosmetic flicker at the
# boundary; fix = make one side match the other (use the same comparison).
def _fresh_health(**env):
    for k in ("ALTA_PLAYER_DEATH", "ALTA_DOWNED", "ALTA_RESPAWN", "ALTA_INJURY", "ALTA_HEALTH_HIT"):
        os.environ.pop(k, None)
    os.environ.update(env)
    import importlib
    from ds.world import health as h
    importlib.reload(h)
    return h


def wounded_boundary_agrees():  # [EXPECT-FAIL]
    h = _fresh_health()
    ph = h.PlayerHealth(100.0, 50.0)                 # exactly the wounded threshold
    bit_says_wounded = bool(h.component_branch(ph) >> 7 & 1)
    assert bit_says_wounded == ph.wounded, (
        f"at 50%% HUD wounded-bit={bit_says_wounded} but .wounded={ph.wounded}")


def critical_boundary_agrees():  # [EXPECT-FAIL]
    h = _fresh_health()
    ph = h.PlayerHealth(100.0, 25.0)                 # exactly the critical threshold
    bit_says_critical = bool(h.component_branch(ph) >> 8 & 1)
    assert bit_says_critical == ph.critical, (
        f"at 25%% HUD critical-bit={bit_says_critical} but .critical={ph.critical}")


# --- 3: a DOWNED (bleeding) player cannot be finished off by more damage. The
# game's DR_IReviveDefault keeps a separate DownedHP that starts at 100 and
# drops by AmountTaken ([58]); at DownedHP<=0 the player dies ([28]/[79]) -> the
# "100 damage while downed" rule. Our downed.py holds DOWNED_HEALTH at a constant
# 100 and health.damage() returns early whenever current<=0, so nothing an enemy
# does while the player bleeds can shorten the bleed-out. Divergence, not a
# regression: masked today because bandits/predators go calm when the player is
# down. [EXPECT-FAIL] encodes the game rule we do not yet model.
def downed_player_can_be_finished():  # [EXPECT-FAIL]
    h = _fresh_health(ALTA_DOWNED="1")
    from ds.world import downed as d
    ph = h.PlayerHealth(100.0, 100.0)
    assert ph.downed is not None, "ALTA_DOWNED should build a Downed"
    ph.damage(100.0, "shot", now=0.0)                # to 0 -> bleeding
    assert ph.down and ph.downed.phase == d.BLEEDING, "should be bleeding at 0"
    ph.damage(100.0, "finished", now=1.0)            # 100 more while downed
    assert ph.downed.phase == d.DEAD, (
        "a downed player hit for >=100 should die at once (game: DownedHP<=0)")


# --- anchors that should already pass -----------------------------------------
def fall_damage_is_bounded():  # [EXPECT-PASS]
    h = _fresh_health()
    last = -1.0
    for sp in (0, 500, 700, 1000, 1500, 1800, 2100, 2600, 5000, 9000):
        dmg = h.fall_damage(float(sp), 100.0)
        assert 0.0 <= dmg <= 100.0, f"fall dmg {dmg} out of [0,max] at {sp}"
        assert dmg + 1e-9 >= last, f"fall dmg not monotonic at {sp}"
        last = dmg


def health_stays_in_range():  # [EXPECT-PASS]
    h = _fresh_health()
    ph = h.PlayerHealth(100.0, 100.0)
    ph.heal(50.0)
    assert ph.current == 100.0, "heal must not exceed maximum"
    ph.damage(250.0, "big", now=0.0)
    assert ph.current == 0.0, "damage must not drive health below 0"


if __name__ == "__main__":
    check("wounded_boundary_agrees [EXPECT-FAIL]", wounded_boundary_agrees)
    check("critical_boundary_agrees [EXPECT-FAIL]", critical_boundary_agrees)
    check("downed_player_can_be_finished [EXPECT-FAIL]", downed_player_can_be_finished)
    check("fall_damage_is_bounded [EXPECT-PASS]", fall_damage_is_bounded)
    check("health_stays_in_range [EXPECT-PASS]", health_stays_in_range)
    print()
    print(f"{len(FAILED)} failing (3 EXPECT-FAIL demonstrate the review's findings):", FAILED)
