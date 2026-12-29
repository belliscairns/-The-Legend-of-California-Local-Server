"""Links between the parts of a script: which running state made the body's mesh, the main HUD, the status bars.

A script state that makes something (a mesh scene, a widget) stores a handle to itself in a script variable, and the
states that add parts to that thing look it up there. In Simulated mode (2) the game takes the variables from the
server, so a server that does not send the handles leaves them empty and the parts attach to nothing:
  - body script 976: state 99 makes the mesh -> BodyScene; the skin and clothes parts (100, 102, 104, 106, 107) use it.
    SEEN 22 December 2026, run 020437: both parts had parent 0/0/0, no merge was started, no body was drawn.
  - HUD script 279: state 33 makes the main HUD -> HUD_Main, used by 40, 41 and 46 to 49; state 49 finds the status
    bars in it -> StatusBars, used by 50 and 51, which feed the bars.
Which state makes which variable: READ from the saved script dumps (emulator_out/ghidra/overnight/link_vars.py).
The member numbers are those of the Simulated variables type; the other sync modes number them differently.
Switch: ALTA_LINKS=0 sends none, ALTA_LINKS=976 (or 976,279) only those scripts' links."""
from __future__ import annotations

import os

from .. import switches

# script NetId: {variable member: the state that makes it}. Only states that are alive with the server's default
# branch bits (SEEN, run 020437). 225 has two more (4: state 18, 5: state 16), which are not alive.
MADE = {
    976: {7: 99},                                                    # BodyScene
    279: {4: 47, 5: 48, 6: 33, 7: 25, 8: 46, 11: 49, 13: 71, 14: 68},  # AddedToInventory, Compass, HUD_Main,
}                                    # HUDPanelHandle, Objectives, StatusBars, WidgetHandleChat, WidgetHandleProgressBar


def chosen() -> set:
    text = switches.text("ALTA_LINKS", "1").strip().lower()
    if text in ("0", "off", "no", "false", ""):
        return set()
    if text in ("1", "on", "yes", "true"):
        return set(MADE)
    return {int(n) for n in text.split(",") if n.strip()} & set(MADE)


def add_links(entity: int, instances: list, mode: int) -> list:
    """[(instance id, script NetId, state)] with the handles added to the variables of the scripts that make them."""
    from .producer import DS_SYNC_SIMULATED, NodeHandle
    use = chosen() if mode == DS_SYNC_SIMULATED else set()
    out = []
    for inst, script, state in instances:
        if script in use and state and state.get("var_type", -1) >= 0:
            handles = {member: NodeHandle(entity, inst, node) for member, node in MADE[script].items()}
            state = dict(state, var_values={**(state.get("var_values") or {}), **handles})
        out.append((inst, script, state))
    return out
