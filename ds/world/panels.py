"""The HUD's panels: which one is open, and the script data that shows it (22 December 2026).

READ from the scripts' own rules (rt_exprs.py on the saved dumps of 279, 703): the HUD script (279) keeps a list
VisiblePanels; every panel has a script of its own that shows its widgets while that list holds the panel's asset.
In Simulated mode (2) the game takes the list, the outcome of the conditions (branch bits) and the widget handles from
the server, so pressing I does nothing until the server answers. The server follows the player's buttons:
I or Tab opens the inventory; the same keys, Escape, Cancel or the X of the window close it. The X is no key: the game
reports it as the event OnClosed of the panel's frame (state 2 of 703; SEEN, run 140234).

Inventory panel, script 703: state 0 "VisiblePanels has my PanelEnum" (branch bit 0), under it state 2 (the panel's
frame, placed in the widget of 279's state 25) and state 3 (the backpack, placed in the frame).
HUD script 279, while any panel is open: bit 0 (tells other scripts), bit 57 (Escape closes the panel instead of opening
the game menu), bit 93 (mouse pointer and the bar with the panel names).
The bar with the panel names (state 77 of 279) reports a click as an event with the button's name (SEEN, run 155220: all
nine names). One window at a time: the key or the name of another window goes to that window, its own closes it. The table
of windows is windows.py; all but the inventory are off until ALTA_WINDOWS names them.
ALTA_WINDOWS_TOGETHER=1: character, crafting and inventory stand side by side (windows.py has the reading). Tab opens all three,
C, K and I add or take away their own, an X closes its own, Escape closes all. Any other window still stands alone.
The chat box (chat.py) and the money (purse.py) are HUD parts too, and go along with the panels.
Switch: ALTA_PANELS=0 answers none of the keys and sends no chat box and no money.
What each window does in body_scripts, with_copies, feed_click and live_state, and in which order, is declared once for each
window in window_registry.py; the four methods here walk those chains."""
from __future__ import annotations

import logging
import os

from . import window_registry, windows
from .. import switches

log = logging.getLogger("ds.panels")

HUD, INVENTORY = 279, 703
INVENTORY_KEY, ESCAPE, CANCEL, TAB = 27, 31, 45, 53      # button bits, ds/world/input_actions.json
CLOSE_ALL = 44                                           # the game's own "close all windows" key
PANEL_ASSET = {name: w.asset for name, w in windows.WINDOWS.items()}      # NetId of each window's asset
HUD_OPEN_BITS = 1 << 0 | 1 << 57 | 1 << 93
HUD_MEMBERS, HUD_VISIBLE, HUD_PANEL_LAYER = 42, 3, 25    # members of 279, its VisiblePanels, the state all panels sit in
INV_MEMBERS = 8                                          # of 703, Simulated; the numbers below are its members
INV_FRAME, X_BUTTON = 2, "OnClosed"                      # the state of 703 the X belongs to, and its event
HUD_BAR = 77                                             # the state of 279 with the bar of panel names
INV_VISIBLE, INV_BACKPACK_WIDGET, INV_PANELS_WIDGET, INV_PANEL_WIDGET, INV_ENUM, INV_BACKPACK = 1, 2, 3, 4, 5, 7


def enabled() -> bool:
    return switches.on("ALTA_PANELS", True, other=True, empty=True)


class HudPanels:
    def __init__(self) -> None:
        self.version = 0                                 # goes up with every change: the server sends when it moved
        self.shown: list[str] = []                       # the windows that are open, the newest last
        self.player_name = ""                            # ALTA_MENUS: set by the server at the join (menus.announce)
        self._held: frozenset = frozenset()
        self._frame: tuple | None = None                 # (entity, instance, state) of the inventory's frame, once sent
        self._bar: tuple | None = None                   # the same of the bar with the panel names
        self.windows = windows.chosen()                  # the names of the windows that are switched on
        self._instances: tuple = (0, {})                 # the body, and {script: its instance number there}, once sent
        from . import chat, purse
        self.chat = chat.Chat(self._changed) if chat.enabled() else None
        self._typed = False                              # the chat was closed by the last message (_eaten_key)
        self.purse = purse.from_env()
        window_registry.check()                          # a window that forgot a chain: a test stops here, a real run warns

    def _changed(self) -> None:
        self.version += 1

    @property
    def open(self) -> str | None:
        """The window that was opened last; the only one, but for those that stand side by side (`shown`)."""
        return self.shown[-1] if self.shown else None

    @open.setter
    def open(self, name: str | None) -> None:
        self.shown = [name] if name else []

    @property
    def in_window(self) -> bool:
        """The mouse belongs to a window now: a panel is open, or the player types in the chat."""
        return self.open is not None or bool(self.chat and self.chat.typing)

    def body_scripts(self, extra: str) -> str:
        """The body's extra scripts plus those of the chat box, the money and every window: each adds its own at the end,
        and nothing while its switch is off. Who and in which order: the chain `scripts` of window_registry.py."""
        return window_registry.body_scripts(self, extra)

    def with_copies(self, instances: list) -> list:
        """The body's script instances plus the copies the inventory's money line is made of, and the parts of the
        windows that are started by one another. The chain `copies` of window_registry.py: a later one takes the next
        free numbers, so those of the earlier ones stay."""
        return window_registry.with_copies(self, instances)

    def feed_input(self, buttons) -> None:
        held = frozenset(buttons)
        pressed, self._held = held - self._held, held
        self._typed = False
        was_typing = bool(self.chat) and self.chat.typing
        if self.chat:
            self.chat.feed_input(held)
        if was_typing:                                   # the keys belong to the chat
            return
        from . import ask_window                         # the same while the game asks something (ask_window.py)
        pressed = ask_window.keys(pressed)
        if self.open is not None and pressed & {TAB, ESCAPE, CANCEL, CLOSE_ALL}:
            self._show(None)
        elif TAB in pressed:
            for name in windows.together(self.windows):  # the inventory alone without ALTA_WINDOWS_TOGETHER
                self._show(name)
        else:
            for name in self.windows:
                if windows.WINDOWS[name].key in pressed:
                    self.toggle(name)
                    break

    def feed_click(self, entity: int, instance: int, state: int, event: str, texts=()) -> bool:
        """An event of a window, with the texts that came along. -> True when it changed something. The first part that
        says "mine" has it: the chain `click` of window_registry.py, and last of all the bar and the X (_own_click)."""
        if self._eaten_key(entity, instance, state, event, texts):
            self._show(None)
            return True
        typing = bool(self.chat) and self.chat.typing
        done = window_registry.feed_click(self, entity, instance, state, event, texts)
        if typing and not self.chat.typing:
            self._typed = True                           # the box says it twice, both in one message (SEEN)
        return done

    def _eaten_key(self, entity: int, instance: int, state: int, event: str, texts) -> bool:
        """ALTA_ESC_CHAT=1: Escape or Tab was pressed while windows are open, and the chat box had the keyboard. SEEN on the owner's evening
        (26 December 2026, note 3): 03:57:45 and 03:58:48, 5 and 10 times the box said "not typing" in the rhythm of a hand while nobody
        typed; no key reached the server, and then the windows were closed one by one with their X. Sends nothing new."""
        return (self.open is not None and self.chat is not None and not self._typed and switches.on("ALTA_ESC_CHAT")
                and self.chat.let_go(entity, instance, state, event, texts))

    def _own_click(self, entity: int, instance: int, state: int, event: str) -> bool:
        """A click on the bar with the panel names, or on the X of an open window. -> True when it changed something."""
        if (entity, instance, state) == self._bar:
            name = windows.BY_EVENT.get(event)
            if name in self.windows:
                self.toggle(name)
                return True
            if event == "CloseAll" and self.open is not None:
                self._show(None)
                return True
            if name:
                log.info("[PANEL] the window %s is not switched on: %s", name,
                         windows.WINDOWS[name].why_not or "add it to ALTA_WINDOWS")
            return False
        if self.open is None:
            return False
        for name in self.shown:
            window = windows.WINDOWS[name]
            frame, x = (self._frame, X_BUTTON) if name == "inventory" else (self._part(window.frame, name), window.x)
            if event == x and (entity, instance, state) == frame:
                self.close(name)
                return True
        return False

    def _part(self, state: int, name: str | None = None) -> tuple | None:
        """(entity, instance, state) of a part of an open window's script (None: the newest one's), once sent."""
        entity, instances = self._instances
        instance = instances.get(windows.WINDOWS[name or self.open].script)
        return (entity, instance, state) if instance is not None and state >= 0 else None

    def feed_exit(self, entity: int, instance: int, state: int) -> bool:
        """A signal that left a part of a window that only the game runs. The frames of the crafting window and of the map
        are drawn in such a part, so their X arrives this way. -> True when it closed the window."""
        for name in self.shown:
            if self._part(windows.WINDOWS[name].exit, name) == (entity, instance, state):
                self.close(name)
                return True
        return False

    def toggle(self, name: str) -> None:
        """What a window's key, its name on the bar and /window do: open it, or close it when it is open."""
        if window_registry.key(self, name):              # ALTA_COMPANY_PAGE: J opens the list window while the game's own is empty
            return
        self.close(name) if name in self.shown else self._show(name)

    def close(self, name: str) -> None:
        """Closes this one window; what stands beside it stays."""
        if self.shown == [name]:
            self._show(None)
        elif name in self.shown:
            self.shown.remove(name)
            self.version += 1
            log.info("[PANEL] %s closed, still open: %s", name, ", ".join(self.shown))

    def _show(self, name: str | None) -> None:
        """Opens this window; None closes all. Those it cannot stand beside are closed."""
        side = windows.together(self.windows)
        stay = [n for n in self.shown if n != name and n in side] if name in side else []
        before = [n for n in self.shown if n not in stay and n != name]
        self.shown = stay + ([name] if name else [])
        self.version += 1
        log.info("[PANEL] %s", "closed" if name is None else f"{name} opened" + (
            f" beside {', '.join(stay)}" if stay else "") + (f", {', '.join(before)} closed" if before else ""))
        window_registry.opened(self, name)               # ALTA_CHALLENGE_WINDOW=chat: what was counted, into the chat box

    def live_state(self, netid: int, state: dict, entity: int, instances: dict, backpack: int = 0) -> dict | None:
        """The script's state with the panel open or closed; None for scripts that have no part in it.
        `instances` is {script NetId: its instance number on the body}, `backpack` the backpack's entity id.
        The chain `live` of window_registry.py: first the parts whose answer is the state (the chat, the money, the
        game's own windows); then, for every script but the HUD's and the inventory's, the windows one after the other,
        each with what the one before made; for those two _own_state and the inventory beside the shop."""
        return window_registry.live_state(self, netid, state, entity, instances, backpack)

    @staticmethod
    def _is_own(netid: int, state: dict) -> bool:
        """Is it the HUD's script or the inventory's, in the form this file writes?"""
        return (netid, state.get("var_members", 0)) in ((HUD, HUD_MEMBERS), (INVENTORY, INV_MEMBERS))

    def _begin(self, c) -> None:
        """A step of the chain `live`, after the chat and the money: remembers the body and its instance numbers for the
        clicks, and which kind of script this is."""
        c.own = self._is_own(c.netid, c.state)
        self._instances = (c.entity, c.instances)

    def _own_state(self, netid: int, state: dict, entity: int, instances: dict, backpack: int = 0) -> dict:
        """The state of the HUD's script (279) or the inventory's (703) with the windows that are open."""
        from .inventory import AssetRef, EntityRef, ListOf
        from .producer import NodeHandle
        values = dict(state.get("var_values") or {})
        assets = [PANEL_ASSET[name] for name in self.shown if PANEL_ASSET.get(name)]
        visible = ListOf(*map(AssetRef, assets)) if assets else None
        branch = state.get("branch_value", 0)
        if netid == HUD:
            self._bar = (entity, instances[HUD], HUD_BAR)
            branch = branch & ~HUD_OPEN_BITS | (HUD_OPEN_BITS if assets else 0)
            values.pop(HUD_VISIBLE, None)
            if visible:
                values[HUD_VISIBLE] = visible
        else:
            branch = branch & ~1 | (1 if "inventory" in self.shown else 0)
            own = instances[INVENTORY]
            self._frame = (entity, own, INV_FRAME)
            values = {INV_ENUM: AssetRef(PANEL_ASSET["inventory"]), INV_PANEL_WIDGET: NodeHandle(entity, own, INV_FRAME),
                      INV_BACKPACK_WIDGET: NodeHandle(entity, own, 3)}
            if HUD in instances:
                values[INV_PANELS_WIDGET] = NodeHandle(entity, instances[HUD], HUD_PANEL_LAYER)
            if backpack:
                values[INV_BACKPACK] = EntityRef(backpack)
            if visible:
                values[INV_VISIBLE] = visible
        return dict(state, branch_value=branch, var_values=values)     # then shop_window.beside (ALTA_SHOP_WINDOW=sell)
