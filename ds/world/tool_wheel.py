"""The key X: the last tool, and the wheel of tools (swarm 13 round 2, 25 December 2026). OFF BY DEFAULT. NOTHING HERE WAS IN A GAME.

  ALTA_TOOL_KEY=1      X tapped draws the tool that was in the hand last, or the first one carried. X held: the mouse wheel (or
                       the left button) goes through the tools and the line under the compass says which (ALTA_RED_MESSAGES);
                       X let go draws it. No new form for the game.
  ALTA_TOOL_WHEEL=1    that, and the game's own wheel while X is held; the mouse chooses. Try ALTA_EMOTES=wheel first: it is
                       the same wheel in a form that leans on less.
  ALTA_TOOL_WHEEL=full with the bits of the widgets themselves too. Only when `1` did not crash and drew nothing.

READ (emulator_out/swarm4/game-side/reader/out/DR_WeaponManager.txt, script 225 on the player's body, IA_WeaponWheel = X). The
game calls it a weapon wheel, but every list in it is "the slots whose item is a Tool": axe, pickaxe, fishing pole.
- [13] X is down, [14] a tool is carried, [15] after 0.25 s [16] the wheel WBP_MultiSelectionWheel, [17] one copy of the part
  RootScript_Proxy0 for each tool, [18][19] no crosshair. Its widget says Selected, Deselected, SelectImmediatelyRequested.
- X up ([129][120] to [127]): with the wheel open the highlighted tool is drawn, nothing highlighted: nothing. Without the
  wheel: ActiveTool when it is still carried, else the first tool. [20] a tool that comes into the hand is ActiveTool.
MEASURED (data/script_state.json, Simulated): 225 = 99 bits, 45 or 46 members; Proxy0 = 2 bits, 2 members, not in the game's
dictionary, so its number is announced.
INFERRED: which of the bits 20 to 27 are needed. `1` sets the key's first bit and the outcomes (22, 23) and the link of each
copy, as the tutorial box was SEEN to be drawn; `full` adds 24 to 27 and the copy's widget bit.
NOT SENT: SlotIndex (member 2). The wheel sorts its tools by it, but the game also watches it ([99] draws "the new weapon").
So the order round the wheel may be another than 4, 5, 6.
OURS: the mouse wheel and the left button while X is down. UNKNOWN: does X still reach the server while the wheel has the
focus? If not, the hold ends at once, and that counts as a let go with nothing chosen."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.tool_wheel")

KEY_SWITCH, WHEEL_SWITCH = "ALTA_TOOL_KEY", "ALTA_TOOL_WHEEL"
X, HOLD = 70, 0.25
TOOL_SLOTS = (4, 5, 6)
MANAGER, MANAGER_SHAPES = 225, ((99, 45), (99, 46))
PATH = "/Game/Alta/Gameplay/Weapons/DR_WeaponManager.DR_WeaponManager:RootScript_Proxy0_Compiled"
SLOT, SLOT_SHAPE, SLOT_AT = 32230, (2, 2), 21743         # announced; instances 21743 to 21745
NODES, EACH_STATE, WIDGET_STATE, RETICLE_STATE = 161, 17, 16, 18
RETICLE, WHEEL, ACTIVE_TOOL, HIGHLIGHTED, OPENED = 4, 5, 10, 14, 43
OPEN_BITS, WIDGET_BITS = 1 << 20 | 1 << 22 | 1 << 23, 1 << 24 | 1 << 25 | 1 << 26 | 1 << 27
SLOT_IN, SLOT_WIDGET, SLOT_TOOL, SLOT_STATE = 1 << 0, 1 << 1, 1, 0
SELECTED, DESELECTED, NOW = "Selected", "Deselected", "SelectImmediatelyRequested"


def wheel() -> str:
    text = switches.text(WHEEL_SWITCH).strip().lower()
    return "full" if text == "full" else "1" if switches.is_on(text) else ""


def on() -> bool:
    return switches.on(KEY_SWITCH) or bool(wheel())


class Pick:
    """X is down."""

    def __init__(self, clock: float, wanted: int) -> None:
        self.since, self.wanted = clock, wanted
        self.tools: list[int] = []                       # the slots to choose from; empty until the hold is long enough
        self.slot = 0                                    # the highlighted one


def tools(anim) -> list:
    return [n for n in TOOL_SLOTS if n in anim.slots]


# --- the keys ------------------------------------------------------------------------------------------------------------
def keys(anim, held, pressed, buttons, in_window: bool):
    """HOOK: weapons.WeaponAnimation.feed_input. -> (pressed, buttons) for the rest of it; the same two while it is off."""
    if not on():
        return pressed, buttons
    try:
        return _keys(anim, held, pressed, buttons, in_window)
    except Exception:  # noqa: BLE001 - a key must not end the player's input
        log.exception("[TOOLS] the key could not be answered")
        anim.tool_pick = None
        return pressed, buttons


def _keys(anim, held, pressed, buttons, in_window: bool):
    from .weapons import FIRE, NEXT_SLOT, PREVIOUS_SLOT
    if anim.wanted in TOOL_SLOTS and anim.wanted in anim.slots:
        anim.last_tool = anim.wanted                     # READ [20]
    pick = getattr(anim, "tool_pick", None)
    if pick is not None and (in_window or anim.wanted != pick.wanted or tools(anim) != (pick.tools or tools(anim))):
        _end(anim)                                       # a window, another weapon, a tool that went: nothing is chosen
        return pressed, buttons
    if pick is None:
        if in_window or X not in pressed or not tools(anim):
            return pressed, buttons
        anim.tool_pick = pick = Pick(anim.clock(), anim.wanted)
    if X not in held:
        chosen = pick.slot if pick.tools else last(anim)
        if pick.tools and FIRE in held:
            anim._trigger_used = True                    # the button chose: it does not strike as well
        _end(anim)
        if chosen:
            anim.select(chosen)
        return pressed, buttons
    if not pick.tools and anim.clock() - pick.since >= HOLD:
        pick.tools = tools(anim)
        _changed(anim)
        if len(pick.tools) > 1 or not _shown(anim):
            _line("Mouse wheel: choose a tool")
    if not pick.tools:
        return pressed, buttons
    step = (NEXT_SLOT in pressed) + (FIRE in pressed) - (PREVIOUS_SLOT in pressed)
    if step:
        at = pick.tools.index(pick.slot) + step if pick.slot else (0 if step > 0 else -1)
        choose(anim, pick.tools[at % len(pick.tools)])
    return pressed - {NEXT_SLOT, PREVIOUS_SLOT, FIRE}, [b for b in buttons if b != FIRE]


def last(anim) -> int:
    """READ [127]: the tool that was in the hand last when it is still carried, else the first."""
    have, was = tools(anim), getattr(anim, "last_tool", 0)
    return was if was in have else have[0] if have else 0


def choose(anim, slot: int) -> None:
    from .weapons import _name
    anim.tool_pick.slot = slot
    _line(f"Let X go: {_name(anim.slots[slot])}")
    _changed(anim)


def _end(anim) -> None:
    anim.tool_pick = None
    _changed(anim)


def _line(text: str) -> None:
    from . import red_message
    from .hud_status import plain
    if red_message._now is not None:
        red_message._now.told.pop(plain(text), None)     # the same tool again is told again
    red_message.say(text)


# --- the game's wheel ----------------------------------------------------------------------------------------------------
def _shown(anim) -> bool:
    show = getattr(anim, "tool_shown", None)
    return show is not None and show.up is not None


def _changed(anim) -> None:
    show = getattr(anim, "tool_shown", None)
    if show is not None:
        show.look()


def _shape() -> dict | None:
    from . import producer, script_state
    return script_state.state_for(producer.ds_asset_id(PATH), producer.DS_SYNC_SIMULATED)


class Shown:
    """The wheel of one join."""

    def __init__(self, server, anim) -> None:
        self.server, self.world, self.anim = server, server.world, anim
        self.up: list | None = None                      # the tool slots on the wheel
        self.failed = False

    def look(self) -> None:
        pick = self.anim.tool_pick
        want = [n for n in pick.tools if self.anim.entity.get(n)] if pick is not None and not self.failed else None
        want = want or None
        if want and self.up is None and not self._room(want):
            want = None
        if want is None and self.up is None:
            return
        self.up = want
        self.server.panels.version += 1                  # the body's scripts go again

    def _room(self, up: list) -> bool:
        from . import producer
        room, used = getattr(self.world, "room_bits", None), getattr(self.world, "used_bits", None)
        need = producer.encode_ds_payload(self.copies(3, up), 2).num_bits + 600      # 600: what 225 grows by, at most
        ok = room is None or not callable(used) or need <= room - used()
        if not ok:
            log.info("[TOOLS] no wheel: the messages have no room for it; the line says the tool")
        return ok

    def copies(self, parent: int, up: list) -> list:
        from .inventory import EntityRef
        bits = SLOT_IN | (SLOT_WIDGET if wheel() == "full" else 0)
        return [(SLOT_AT + n, SLOT, dict(_shape(), parent=parent, branch_value=bits,
                                         var_values={SLOT_TOOL: EntityRef(self.anim.entity[slot])}))
                for n, slot in enumerate(up)]

    def with_wheel(self, instances: list, body: int) -> list:
        from .inventory import EntityRef
        from .mail_window import entity_copies
        from .producer import DS_NODES, NodeHandle
        row = next((r for r in instances if r[1] == MANAGER), None)
        if row is None or (row[2].get("branch_bits"), row[2].get("var_members")) not in MANAGER_SHAPES or row[2].get("custom_data"):
            return instances
        at, anim, up = row[0], self.anim, self.up
        DS_NODES.setdefault(MANAGER, NODES)              # so that the server's own reader can read the list back
        values = dict(row[2].get("var_values") or {})
        values.update({WHEEL: NodeHandle(body, at, WIDGET_STATE), RETICLE: NodeHandle(body, at, RETICLE_STATE), OPENED: True})
        was = last(anim)
        if was in up:
            values[ACTIVE_TOOL] = EntityRef(anim.entity[was])
        if anim.tool_pick is not None and anim.tool_pick.slot in up:
            values[HIGHLIGHTED] = EntityRef(anim.entity[anim.tool_pick.slot])
        bits = row[2]["branch_value"] | OPEN_BITS | (WIDGET_BITS if wheel() == "full" else 0)
        listed = entity_copies([(SLOT_AT + n, anim.entity[slot]) for n, slot in enumerate(up)])
        state = dict(row[2], branch_value=bits, nodes=NODES, custom_data={EACH_STATE: listed}, var_values=values)
        rest = [r for r in instances if r is not row]
        return sorted([*rest, (at, MANAGER, state), *self.copies(at, up)], key=lambda r: r[0])

    def click(self, instance: int, state: int, event: str) -> bool:
        """An event of a tool's widget (READ Proxy0 [3] to [7])."""
        pick, n = self.anim.tool_pick, instance - SLOT_AT
        if not self.up or pick is None or state != SLOT_STATE or not 0 <= n < len(self.up):
            return False
        slot = self.up[n]
        if event == SELECTED:
            choose(self.anim, slot)
        elif event == DESELECTED:
            if pick.slot == slot:
                pick.slot = 0
                self.look()
        elif event == NOW:                               # READ [119]: drawn at once, X need not go up
            from .weapons import FIRE
            if FIRE in self.anim._buttons:
                self.anim._trigger_used = True
            _end(self.anim)
            self.anim.select(slot)
        else:
            return False
        return True


# --- the hooks -----------------------------------------------------------------------------------------------------------
def joined(server) -> Shown | None:
    """At each join, by name in ds/server.py _join_windows."""
    anim = getattr(server, "body_anim", None)
    server.tool_shown = None
    if not on() or anim is None or not hasattr(anim, "slots") or not hasattr(anim, "select"):
        return None
    anim.tool_pick, anim.tool_shown = None, None
    log.info("[TOOLS] X draws the last tool, X held chooses one")
    if not wheel() or not getattr(server, "panels", None):
        return None
    from . import producer
    shape, what = _shape(), producer.ds_asset_id(PATH)
    if not shape or (shape.get("branch_bits"), shape.get("var_members")) != SLOT_SHAPE:
        log.warning("[TOOLS] no wheel: the part of a tool has no layout or another one")
        return None
    if producer.ANNOUNCED.setdefault(SLOT, what) != what:
        log.warning("[TOOLS] no wheel: the announced number is taken")
        return None
    server.tool_shown = anim.tool_shown = server.panels.tool_shown = shown = Shown(server, anim)
    return shown


def feed_click(panels, instance: int, state: int, event: str) -> bool:
    """HOOK: the click chain of window_registry.py. Never raises."""
    shown = getattr(panels, "tool_shown", None)
    try:
        return shown is not None and shown.click(instance, state, event)
    except Exception:  # noqa: BLE001
        log.exception("[TOOLS] the wheel")
        return False


def with_parts(server, instances: list, body: int) -> list:
    """HOOK: ds/server.py, wire_instances: the same list unless the wheel is up. Never raises."""
    shown = getattr(server, "tool_shown", None)
    if shown is None or shown.up is None:
        return instances
    try:
        return shown.with_wheel(instances, body)
    except Exception as ex:  # noqa: BLE001 - the body comes first
        log.error("[TOOLS] the wheel is left out: %s: %s", type(ex).__name__, ex)
        shown.up, shown.failed = None, True
        return instances
