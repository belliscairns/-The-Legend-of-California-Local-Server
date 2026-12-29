"""Tables for running the HUD script on the player's body in Simulated mode. Tables and helpers only:
nothing here is called by the server yet.

Two scripts are covered:
  NetId 12  (DR_CharacterMover)  - member numbers of its Simulated variables type, so the walking speed can
                                   still be sent when the body is in sync mode 2;
  NetId 279 (DR_PlayerBody_HUD)  - which branch bit opens which widget.

Where each fact comes from (READ = decompiled code, SEEN = saved client dump, INFERRED = worked out) is in
emulator_out/ghidra/out/step6/g1hudmode2/NOTES.md. No mode 2 run with these scripts has been done yet.
"""
from __future__ import annotations

SYNC_REMOTE, SYNC_VIEWED, SYNC_SIMULATED = 0, 1, 2

# --- NetId 12, DR_CharacterMover -------------------------------------------------------------------------
MOVER_NETID = 12
MOVER_VIEWED_TYPE, MOVER_VIEWED_MEMBERS = 128, 25      # sync mode 1 (and type 126 in mode 0)
MOVER_SIM_TYPE, MOVER_SIM_MEMBERS = 124, 38            # sync mode 2; member number = variable index (SEEN)

# The Simulated type's members that the Viewed type leaves out (SEEN). Dropping them from 0..37 gives the
# Viewed member numbers the server already uses (15, 14, 17, 10).
MOVER_SIM_ONLY = (2, 3, 5, 9, 10, 11, 13, 25, 26, 27, 29, 31, 37)

# Member numbers in the Simulated type (SEEN in the dump's variable table).
MOVER_SIM = {
    "CrouchingSpeedStatMult": 17,    # number; state 69 writes it itself in mode 2 (READ: no mode test)
    "MovementScalarFinal": 21,       # number; state 46 would write it, but 46 is off at branch c
    "StandingMaxSpeed": 22,          # number; state 47 would write it, but 47 is off at branch c
    "WalkingSpeedStatMult": 24,      # number; state 67 writes it itself in mode 2
    "PlayerMover": 36,               # true/false; unnamed in the dump, read by CharacterMovement's PlayerMover
    "Condition4Flag": 37,            # true/false; unnamed in the dump, Condition 4 (branch bit 3) tests it
}


def mover_viewed_member(sim_member: int) -> int | None:
    """The Viewed type's member number for a Simulated member number (None: not in the Viewed type)."""
    if not 0 <= sim_member < MOVER_SIM_MEMBERS or sim_member in MOVER_SIM_ONLY:
        return None
    return sim_member - sum(1 for m in MOVER_SIM_ONLY if m < sim_member)


def mover_var_values(var_members: int, walk: float = 600.0) -> dict:
    """The {member: value} table to send for NetId 12, picked by the member count of the variables type.

    25 members (modes 0 and 1): what ds/server.py sends today.
    38 members (mode 2): the same four speeds at their Simulated numbers, plus the two true/false members.
    Member 37 is needed because in mode 2 the client works Condition 4 out itself from that variable.
    Any other count: nothing.
    """
    if walk <= 0:
        return {}
    s = MOVER_SIM
    if var_members == MOVER_SIM_MEMBERS:
        return {s["StandingMaxSpeed"]: float(walk), s["MovementScalarFinal"]: 1.0,
                s["WalkingSpeedStatMult"]: 1.0, s["CrouchingSpeedStatMult"]: 1.0,
                s["PlayerMover"]: True, s["Condition4Flag"]: True}
    if var_members == MOVER_VIEWED_MEMBERS:
        return {mover_viewed_member(s["StandingMaxSpeed"]): float(walk),
                mover_viewed_member(s["MovementScalarFinal"]): 1.0,
                mover_viewed_member(s["WalkingSpeedStatMult"]): 1.0,
                mover_viewed_member(s["CrouchingSpeedStatMult"]): 1.0}
    return {}


# --- NetId 279, DR_PlayerBody_HUD ------------------------------------------------------------------------
HUD_NETID = 279
HUD_BRANCH_BITS = 140
HUD_VIEWED_TYPE, HUD_VIEWED_MEMBERS = 188, 17
HUD_SIM_TYPE, HUD_SIM_MEMBERS = 184, 42

# Branch bits the server can set (bit number = position in the branch value, bit 0 lowest).
HUD_BITS = {
    "main_hud": 60,          # Condition 32: "my controller's body is me". 1 opens UIWidget 33, the main HUD.
    "reticle_gate_a": 65,    # Condition 34 under the main HUD; the crosshair (UIWidget 41) is on its 0 side.
    "reticle_gate_b": 71,    # Condition 39; the crosshair is on its 0 side.
    "panel_open": 93,        # Condition 74: a panel is open. 1 opens the nav bar (UIWidget 77) and the UI keys.
    "cancel_open": 57,       # Condition 29: Escape is routed to "cancel".
}

# (state, kind, own first branch bit, what must hold, layer or slot, interface, what it is)
HUD_WIDGET_STATES = (
    (25, "UIWidget", 56, "always (under ImplementIn 24, ITF_HUDPanels)", "AWS_Layer_Game_NavBar",
     "ITF_IWBP_PlayerHUDPanelLayout", "panel layout layer"),
    (33, "UIWidget", 61, "bit 60 = 1", "AWS_Layer_Game_HUD", "ITF_IHUD",
     "main HUD (variable HUD_Main); the bars, compass and crosshair are its children"),
    (41, "UIWidget", 72, "bit 60 = 1, bits 65 and 71 = 0", "AWS_Reticle (slot of the main HUD)",
     "ITF_IWBP_Reticle", "crosshair"),
    (46, "UINamedChildWidget", 74, "bit 60 = 1", "child 'Objectives' of the main HUD", "ITF_UI_ICompass",
     "objectives list"),
    (47, "UINamedChildWidget", 75, "bit 60 = 1", "child 'AddedToInventory' of the main HUD", "ITF_UI_ICompass",
     "added-to-inventory list"),
    (48, "UINamedChildWidget", 76, "bit 60 = 1", "child 'Compass' of the main HUD", "ITF_UI_ICompass", "compass"),
    (49, "UINamedChildWidget", 77, "bit 60 = 1", "child 'StatusBars' of the main HUD", "ITF_UI_IStatusBars",
     "bars container"),
    (50, "UINamedChildWidget", 78, "bit 60 = 1", "child 'StatusBarHealth' of StatusBars",
     "ITF_UI_IStatusBar_Health", "health bar"),
    (51, "UINamedChildWidget", 79, "bit 60 = 1", "child 'StatusBarHorse' of StatusBars",
     "ITF_UI_IStatusBar_Horse", "horse bar"),
    (68, "UIWidget", 136, "always", "AWS_Layer_ProgressBar", "ITF_UI_IProgressBarLayer", "progress bar layer"),
    (71, "UIWidget", 139, "always", "AWS_Layer_Chat", "ITF_UI_IChatLayer", "chat layer"),
    (77, "UIWidget", 94, "bit 93 = 1", "AWS_NavBar (slot of the panel layout)", "ITF_UI_NavBar",
     "nav bar; takes keyboard focus"),
)


def hud_branch(main_hud: bool = True, panel_open: bool = False) -> int:
    """The branch value to send for NetId 279."""
    value = 0
    if main_hud:
        value |= 1 << HUD_BITS["main_hud"]
    if panel_open:
        value |= 1 << HUD_BITS["panel_open"]
    return value


def body_extra_scripts(main_hud: bool = True, panel_open: bool = False, mover_branch: int = 0xC) -> str:
    """The ALTA_BODY_EXTRA_SCRIPTS text for mover + weapon manager + HUD, as ds/server.py reads it."""
    hud = hud_branch(main_hud, panel_open)
    return f"{MOVER_NETID}:{mover_branch:x},225,{HUD_NETID}" + (f":{hud:x}" if hud else "")
