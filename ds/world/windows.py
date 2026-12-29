"""The game's windows behind the bar with the panel names: inventory, character, crafting, map, social, ranch, challenges.

READ from the scripts' own graphs (emulator_out/swarm2/tabs, 22 December 2026): the HUD script (279) keeps the list of
open windows; each window has a script of its own on the player's body that draws it while the list holds the window's
asset. In Simulated mode (2) the server sends that list, the outcome of the conditions (branch bits) and the links
between the parts. So one table is enough for all of them, and panels.py opens and closes any row of it.

How a window is asked for (both reach the server as input):
- a key: the button number of ds/world/input_actions.json (`key`). While a window is open the game still passes the keys
  of the other windows on (READ: STUI_InputActionSet_NavBar names them all), so one can go from window to window by key;
- a click on the bar: a one-shot from script 279, state 77, with the name in `event` (SEEN: Horse in run
  145210, the other eight in run 155220).
How it is closed: its key or its name again, Escape, Cancel, Close all, or its X. The X is either an event of the window's
frame (`frame`, `x`), or, where the frame is drawn inside a part that only the game runs, anything that leaves that part
(`exit`: no other signal leaves the crafting window's part, and none that we cause leaves the map's).

Switch: ALTA_WINDOWS. Default: the inventory alone, as before. "1" = every window that is ready, or names with commas:
ALTA_WINDOWS=character,map,crafting. The inventory is always there. All eight open in the game (SEEN, run 160846): by key
(K, C, M, O, I) or by a click on the bar (all but Craft and Social). The X of the seven new ones was not clicked yet.
ALTA_CRAFT_INSIDE=1 (default 0, not run yet) also sends what is inside the crafting window, without the script's creation data,
so the menu may not know which kind of crafting it is for (it asks the entity's ICraftingConfig, not variable 16).
ALTA_CRAFT_INSIDE=menu sends that too. TRY IT ALONE: its form is partly a guess (producer.write_creation), and a wrong one
crashes the game. Its button "craft" needs more still (script 1250 and a crafting slot); crafting.py answers it already.

ALTA_WINDOWS_TOGETHER=1 (default 0): several windows at once. READ, DR_PlayerBody_HUD (279): VisiblePanels is a list and every
window looks for itself in it, so there is no region and no combined state; where each one stands is its widget's SlotOrder
(character 0, crafting 20, inventory 25: left, middle, right). Its rules:
  - IA_PrimaryPanels (Tab, state 64): nothing open -> character, inventory and crafting, in this order; something open -> nothing;
  - a window's own key and its name on the bar are TogglePanel: in when it is not in the list, out when it is; an X is PanelOff;
  - Escape (103), Close all (111) empty the list;
  - state 69: the sizes in the list may add up to 3, the newest stay. Character, inventory and crafting have size 1; the map and both
    challenge windows size 2. So the game would keep the newest small one beside the map. OURS: here any other window
    closes the three, because the map and the challenges were only ever seen alone."""
from __future__ import annotations

import logging
import os
from typing import NamedTuple

from .. import switches

log = logging.getLogger("ds.windows")

HUD, HUD_PANEL_LAYER = 279, 25                           # the HUD script, and its state that all windows sit in

# The inside of the crafting window (search box, recipe list, amount) comes from script 356, DR_Component_CraftingManager. The
# game builds it by itself (READ: a procedure under the client-only state 16, as the backpack's grid has in script 24), out of
# these variables: the three functions its own states 45, 32 and 44 store, the kind of crafting, and the recipes for it.
CRAFTER, CRAFTER_MEMBERS = 356, 26
CRAFTING_CONFIG = 672                                    # ITF_ICraftingConfig
HAND_CRAFT, HAND_CONFIG = 1876, 5752                     # STUI_TCraftingType_HandCraft, STUI_CraftingConfig_Handcraft
HAND_RECIPES = (2578, 2910, 3335, 3365, 3434, 3442, 3444, 3482, 3492, 3513, 3514, 3527, 3531, 3532, 3583, 3593, 3629, 3666,
                3691, 3755, 3769, 3882, 5306)            # the recipes that name no other kind (tools/hand_recipes.py)


class Window(NamedTuple):
    asset: int                                           # NetId of the window's asset: what the list of open windows holds
    script: int = 0                                      # the script on the body that draws it
    members: int = 0                                     # its number of variables in Simulated mode; other numbers below fit only that
    event: str = ""                                      # its name on the bar
    key: int = -1                                        # its button
    bits: int = 0                                        # branch bits that are on while it is open
    enum: int = -1                                       # variable: which window am I
    visible: int = -1                                    # variable: the list of open windows (some read it from the HUD script)
    layer: int = -1                                      # variable: link to the HUD's window layer (some read it there too)
    own: tuple = ()                                      # variables that link to the script's own parts: (variable, state)
    yes: tuple = ()                                      # variables that are true while it is open
    frame: int = -1                                      # the state with the X, and the event the X sends
    x: str = "OnClosed"
    exit: int = -1                                       # the client-only part whose signals mean "close me"
    why_not: str = ""                                    # not ready: what is missing


WINDOWS = {
    # The inventory's script (703) is handled in panels.py, because it also needs the backpack.
    "inventory": Window(203, event="Inventory", key=27),
    # The picture of the character is made by a part that only the game runs; the list of attributes stays empty.
    "character": Window(888, 712, 6, "Character", 33, 1 << 12, enum=4, visible=0, layer=3, own=((1, 3), (2, 5)), yes=(5,),
                        frame=3, x="Close"),
    # Frame and title only: the recipes come from script 356, which is not sent.
    "crafting": Window(1041, 1218, 16, "Craft", 32, enum=9, exit=5),
    # Bit 3 "ShowMap", bit 16 "the list holds the map". The picture is a thing of its own: worldmap.py, ALTA_MAP.
    "map": Window(362, 611, 10, "Map", 28, 1 << 3 | 1 << 16, enum=3, visible=1, layer=2, yes=(6, 8), exit=6),
    "social": Window(1676, 719, 14, "Social", 42, 1 << 12, enum=6, visible=2, layer=4, own=((3, 3),), yes=(12,), frame=3,
                     x="Close"),
    "ranch": Window(1616, 1105, 25, "Ranch", 46, 1 << 15, enum=10, own=((8, 4),), frame=4),
    # One script draws both; it is told which one it is. (A real server puts it on the body twice, but only one is open here.)
    # Its title is a variable of a kind the server cannot write yet, so the title stays empty.
    "challenges_personal": Window(1716, 932, 9, "Challenges_Personal", 35, 1 << 15, enum=6, own=((2, 5),), frame=5),
    "challenges_party": Window(1719, 932, 9, "Challenges_Party", 36, 1 << 15, enum=6, own=((2, 5),), frame=5),
    "horse": Window(1658, 3052, 4, "Horse", 51, why_not="it is drawn by a procedure of script 279 (its copy is script 342): how "
                    "a server announces a running procedure is not known, and the player needs a horse"),
    "customization": Window(1803, 1416, 4, why_not="no key and no name on the bar: it opens from an item"),
    "feedback": Window(2369, 3283, 2, why_not="opened by the chat commands /bug and /feedback; drawn by the same procedure as "
                       "the horse window"),
    "station": Window(1230, 1462, 8, why_not="runs on a crafting station, not on the player: needs such an entity"),
}
BY_EVENT = {w.event: name for name, w in WINDOWS.items() if w.event}
BY_KEY = {w.key: name for name, w in WINDOWS.items() if w.key >= 0}


def chosen(text: str | None = None) -> list:
    """The names of the windows that are switched on (ALTA_WINDOWS), in the table's order; the inventory always is."""
    if text is None:
        text = switches.text("ALTA_WINDOWS")
    names = {n.strip().lower() for n in text.split(",") if n.strip()} - {"0", "off", "no", "false"}
    if names & {"1", "on", "yes", "true", "all"}:
        names = {n for n, w in WINDOWS.items() if not w.why_not}
    for name in sorted(names):
        if name not in WINDOWS:
            log.warning("ALTA_WINDOWS: no window is called %r; there are: %s", name, ", ".join(WINDOWS))
        elif WINDOWS[name].why_not:
            log.warning("ALTA_WINDOWS: the window %s cannot be opened yet: %s", name, WINDOWS[name].why_not)
    return [n for n, w in WINDOWS.items() if n == "inventory" or n in names and not w.why_not]


SIDE_BY_SIDE = ("character", "inventory", "crafting")    # READ: states 65, 66 and 67 of 279, in the order they are opened


def together(names) -> tuple:
    """The windows out of `names` that may be open at the same time, and what Tab opens. Only the inventory when it is off."""
    if not switches.on("ALTA_WINDOWS_TOGETHER"):
        return ("inventory",)
    return tuple(n for n in SIDE_BY_SIDE if n in names)


def craft_inside() -> bool:
    return switches.text("ALTA_CRAFT_INSIDE", "0").strip().lower() in ("1", "on", "yes", "true", "menu")


def craft_creation() -> list:
    """What script 356 is started with: ICraftingConfig {Config}. Record type 7550 of the game-wide list (READ, two starts)."""
    from .inventory import AssetRef
    if switches.text("ALTA_CRAFT_INSIDE").strip().lower() != "menu":
        return []
    return [(CRAFTING_CONFIG, (7550, 1), {0: AssetRef(HAND_CONFIG)})]


def body_scripts(extra: str, names) -> str:
    """The body's extra scripts plus those of the windows. At the end: the numbers of the other scripts stay the same.
    Without the HUD script there is nothing to put a window in."""
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    if str(HUD) not in have:
        return extra
    for name in names:
        script = str(WINDOWS[name].script or "")
        if script and script not in have:
            have.add(script)
            extra = f"{extra},{script}"
    if "crafting" in names and craft_inside() and str(CRAFTER) not in have:
        extra = f"{extra},{CRAFTER}"
    return extra


def live_state(netid: int, state: dict, entity: int, instances: dict, names, open_names) -> dict | None:
    """The state of a window's script, with that window open or closed; None when no window of `names` has this script.
    `open_names`: the names of the open windows, or the one name, or None.
    `instances` is {script NetId: its instance number on the body}."""
    from .inventory import AssetRef, ListOf
    from .producer import NodeHandle
    if (netid, state.get("var_members")) == (CRAFTER, CRAFTER_MEMBERS) and netid in instances and craft_inside():
        from .purse import FunctionRef
        function = lambda node: FunctionRef(entity, instances[CRAFTER], node)
        return dict(state, creation=craft_creation(), var_values={**(state.get("var_values") or {}), 8: ListOf(AssetRef(HAND_CRAFT)),
                                       11: ListOf(*map(AssetRef, HAND_RECIPES)), 12: function(45), 13: function(32),
                                       14: function(44), 16: AssetRef(HAND_CONFIG), 25: True})
    mine = [n for n in names if WINDOWS[n].script == netid and WINDOWS[n].members == state.get("var_members")]
    if not netid or not mine or netid not in instances:
        return None
    open_names = [open_names] if isinstance(open_names, str) else list(open_names or ())
    open_name = next((n for n in open_names if n in mine), None)
    is_open = open_name is not None
    w = WINDOWS[open_name if is_open else mine[0]]
    changing = {w.visible, *w.yes}                       # sent only while something is open; all else in the state stays
    values = {member: v for member, v in (state.get("var_values") or {}).items() if member not in changing}
    values.update({member: NodeHandle(entity, instances[netid], node) for member, node in w.own})
    values[w.enum] = AssetRef(w.asset)                   # must be sent: what is left out is empty, not the script's start value
    if w.layer >= 0 and HUD in instances:
        values[w.layer] = NodeHandle(entity, instances[HUD], HUD_PANEL_LAYER)
    if w.visible >= 0 and open_names:                    # the same list for all, whichever window is open
        values[w.visible] = ListOf(*(AssetRef(WINDOWS[n].asset) for n in open_names))
    if is_open:
        values.update({member: True for member in w.yes})
    from .worldmap import window_values
    values.update(window_values(netid, state.get("var_members")))        # ALTA_MAP: which thing is the map
    branch = state.get("branch_value", 0) & ~w.bits | (w.bits if is_open else 0)
    return dict(state, branch_value=branch, var_values=values)
