"""The sign in the middle of the screen (24 December 2026).

  ALTA_CROSSHAIR=hide,cross      each part by itself, all off by default. Neither was ever sent to the game.
  ALTA_CROSSHAIR=hide,cross,circle   (25 December 2026, never in a game) and the circle of the double barrelled shotgun
      hide     no sign while a window is open, as in the real game
      cross    the thin cross of four lines while a gun or a bow is in the hand; the dot for everything else

SEEN in our own hidden runs (logs/respond-20261223-* and -20261224-*): the small white DOT is there always, with the revolver, a long gun, the
axe, bare hands, and also with a window open. SEEN in the pictures of the real game: the cross with a revolver that is not aimed, and no
sign while the company window is open.
READ (emulator_out/swarm4/game-side/reader/out/DR_PlayerBody_HUD.txt, DR_Reticle_Crosshairs.txt, all_DCR.txt):
- HUD state 34, bit 65, "a panel is visible": only while it is NOT so, state 39 shows one of two: with bit 71 state 40 puts the widget of
  member 10 (ReticleOverride) into the place AWS_Reticle, without it state 41 puts the dot (WBP_Reticle) there.
- The weapon in the hand makes the script its recipe names (Reticle) on the player. DR_Reticle_Crosshairs is script 876: bit 0 it is there,
  bit 1 its widget (member 0), bit 2 it gives the widget to the HUD. Named by both pistols, the powder pistol and rifle, the lever, bolt,
  breech and repeating rifles, the pump shotgun and both bows. The double barrelled shotgun names a circle: that script has no recorded
  shape, so it keeps the dot. Spear, axe, pickaxe, knife, fishing pole name none: the dot.
- Aiming and reloading are in none of these conditions: the sign stays. The game also takes it away for the wheels of weapons and ammunition,
  for emotes and while pinging; this server has none of them open.
CIRCLE. READ DR_Reticle_Circle.txt: state for state and variable for variable DR_Reticle_Crosshairs with another widget (WBP_Reticle_Circle).
Its script has no number in the game's dictionary, so it is announced (32200, the way run 184311 SHOWED for 12300), and its layout was
never recorded. INFERRED: 3 bits and one member of type 6, as the cross, because the reader finds the same three states and the same one
variable. If the type were another one the game names the one it expects in its log ("summary-type-mismatch"): that number goes into
CIRCLE_SHAPE. The script stands on the body only while that shotgun is in the hand."""
from __future__ import annotations

import os

from .. import switches

SWITCH, KNOWN = "ALTA_CROSSHAIR", ("hide", "cross", "circle")
SCRIPT, SHAPE, ON, WIDGET, WIDGET_STATE = 876, (3, 1), 7, 0, 1
HUD, HUD_MEMBERS, OVERRIDE = 279, 42, 10
WINDOW_BIT, OVERRIDE_BIT = 1 << 65, 1 << 71
CIRCLE = ("shotgun_double_barrel",)
CIRCLE_SCRIPT = "/Game/Alta/Gameplay/Weapons/Reticles/DR_Reticle_Circle.DR_Reticle_Circle:RootScript_Compiled"
CIRCLE_NUMBER, CIRCLE_AT = 32200, 21742                  # announced; its instance on the body
CIRCLE_SHAPE = {"branch_bits": 3, "branch_value": 0, "var_type": 6, "var_members": 1}          # INFERRED: the cross's own


def shows() -> frozenset:
    said = switches.text(SWITCH).strip().lower().replace("+", ",").replace(" ", ",").split(",")
    return frozenset(w for w in said if w in KNOWN)


def _fits() -> bool:
    from .weapons import recorded
    shape = recorded(SCRIPT)
    return shape is not None and (shape.get("branch_bits"), shape.get("var_members")) == SHAPE


def body_scripts(extra: str) -> str:
    """HOOK: ds/server.py, last of the body's scripts, so that the others keep their numbers. It sleeps (no bit) until a gun comes."""
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    return f"{extra},{SCRIPT}" if "cross" in shows() and str(HUD) in have and str(SCRIPT) not in have and _fits() else extra


def wanted(anim) -> bool:
    """A weapon whose recipe names the cross is in the hand."""
    held = getattr(anim, "held", None)
    return bool(held is not None and held.rounds and held.word != "FishingPole" and anim.slots.get(anim.slot) not in CIRCLE)


def round_one(anim) -> bool:
    """The weapon in the hand names the circle, it is asked for, and the game was told the script's number."""
    held = getattr(anim, "held", None) if "circle" in shows() else None
    if held is None or not held.rounds or anim.slots.get(anim.slot) not in CIRCLE or not _fits():
        return False
    from . import producer
    script = producer.ds_asset_id(CIRCLE_SCRIPT)
    return producer.ANNOUNCED.setdefault(CIRCLE_NUMBER, script) == script


def with_circle(shown: list, body: int) -> list:
    """HOOK: ds/server.py wire_instances. The circle's script while the HUD's state names it, else the same list."""
    from .producer import NodeHandle
    hud = next((state for _i, net, state in shown if net == HUD), {})
    if getattr((hud.get("var_values") or {}).get(OVERRIDE), "instance", None) != CIRCLE_AT:
        return shown
    named = NodeHandle(body, CIRCLE_AT, WIDGET_STATE)
    row = CIRCLE_AT, CIRCLE_NUMBER, dict(CIRCLE_SHAPE, branch_value=ON, var_values={WIDGET: named})
    return sorted([*shown, row], key=lambda one: one[0])


def live_state(netid: int, state: dict, body: int, instances: dict, anim, panels) -> dict:
    """HOOK: ds/server.py, after panels.live_state. `instances` {script: its number on the body}."""
    want = shows()
    if not want or netid not in (HUD, SCRIPT):
        return state
    from .producer import NodeHandle
    own = instances.get(SCRIPT)
    cross = "cross" in want and own is not None and wanted(anim)
    values, branch = dict(state.get("var_values") or {}), state.get("branch_value", 0)
    if netid == SCRIPT:
        if own is None or (state.get("branch_bits"), state.get("var_members")) != SHAPE:
            return state
        return dict(state, branch_value=ON if cross else 0, var_values={WIDGET: NodeHandle(body, own, WIDGET_STATE)} if cross else {})
    if state.get("var_members") != HUD_MEMBERS:
        return state
    branch &= ~(WINDOW_BIT | OVERRIDE_BIT)
    values.pop(OVERRIDE, None)
    if "hide" in want and panels is not None and getattr(panels, "shown", None):
        branch |= WINDOW_BIT
    circle = not cross and round_one(anim)               # ALTA_CROSSHAIR=circle
    if cross or circle:
        branch |= OVERRIDE_BIT
        values[OVERRIDE] = NodeHandle(body, CIRCLE_AT if circle else own, WIDGET_STATE)
    return dict(state, branch_value=branch, var_values=values)
