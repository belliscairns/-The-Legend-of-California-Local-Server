"""The loot window of chests and sacks, and the sounds that belong to each kind of them. OFF BY DEFAULT, two switches.

  ALTA_LOOT_WINDOW=1       F shows what is in it, in the list window (shop_pages.py), where the game's own data has a window: the
                           Hideout Stash, the Stronghold Chest and the War Chest always; a dropped sack always; every other chest,
                           crate, pile and body only when something had to stay in it the first time. All others give at once.
  ALTA_LOOT_WINDOW=all     every one of them shows it, the first time too (OURS: the game gives a common chest's things at once)
  ALTA_LOOT_WINDOW=0       straight into the backpack, no window ever. So it is also without the switch. With the sounds on, a
                           red line says when something had to stay, and of a stack comes what there is room for.
  ALTA_LOOT_SOUNDS=1       the sounds of the game for it (needs ALTA_SOUNDS=1)
ALTA_LOOT_PANEL=1 (loot_panel.py): the game's own window with tiles in place of the list window that is told of here.
The window needs ALTA_SHOP_WINDOW=buy (or sell) and ALTA_WINDOW_PAGES=1; without them, or when the messages have no room for its
rows, F gives all at once as before.

IN THE WINDOW. "Loot & Close" last, and first too when five or more things lie in it; one row for each kind of thing. A right click takes that one; a click on "Loot & Close"
or F again takes everything and closes. What finds no room stays in the box and the player is told. Escape, Tab, the X or walking
away leave it all there. Nothing is moved before the box has handed it over (take), so a box that goes, a death or a leave in
between loses nothing: what is not in the backpack is in the box.

WHAT THE GAME DOES (READ, emulator_out/swarm4/game-side/reader/out/):
- DR_LootContainer (456: chests, crates, piles, nests, the Contraband Cache): 0.25 s of F; the FIRST use pushes everything to the
  player (actions 5 to 12) and plays Sound_OnLootComplete at the box, 50 units up (action 47). Only a later use, when something
  stayed, opens the window (ShowLootWindow). Sound_OnLootStarted (action 50) exists, but no container's recipe names one.
- DR_Individual_LootContainer (2405, 5403: Hideout Stash, Stronghold Chest, War Chest): ShowLootWindow every time (state 5).
- DR_Component_Lootable (908: bodies): as a chest, with Play_Obj_Pack_Loot (action 33). DR_DropStorage (3323: a dropped sack): the
  window at once.
- DR_Lib_Loot, Proxy2 (5344), is that window: panel STUI_ELootingPanel with the inventory beside it, "Loot All" and "Close", the
  recipe's Sound_OverridePanelOpen and ...Close on the player, else the panel's own AAE_UI_Panel_Pack_Open and _Close. "Loot All"
  plays AAE_UI_Button_LootAll. What finds no room stays, with the message InventoryFull. It closes when out of range (400 units).
- No rule keeps it shut in a fight; being hit only breaks off the 5 s of the Stronghold Chest and the War Chest.
Not here: those 5 s (there is no bar on the screen for them), the grid of the game's own window (the note says what it needs).

The sounds that the game's dictionary has no number for are announced by 20400 to 20449, while a helper of sound.py names them."""
from __future__ import annotations

import contextlib
import logging
import math
import os

from .. import switches

log = logging.getLogger("ds.loot_window")

SWITCH, SOUNDS = "ALTA_LOOT_WINDOW", "ALTA_LOOT_SOUNDS"
AS_THE_GAME, ALL = "game", "all"
INDIVIDUAL = "DR_Individual_LootContainer"
RANGE = 400.0                                            # READ, 279 state 4: WithinRange
LOOK = 0.2                                               # seconds between two looks at an open window
AGAIN = 0.4                                              # OURS: the F that opened it is not the F that takes everything
ABOVE = 50.0                                             # READ: the sound comes from so far above the box
LOOT_ALL = "Loot & Close"
FULL = "Your backpack is full"                           # READ: InventoryFull

# --- the sounds (READ, all_DCR.txt: Sound_OverridePanelOpen, Sound_OverridePanelClose, Sound_OnLootComplete) ---
PANEL = "AAE_UI_Panel_"
TAKE_ALL = "AAE_UI_Button_LootAll"
PACK = (PANEL + "Pack_Open", PANEL + "Pack_Close", None) # what the panel plays when a recipe names nothing
BODY = "Play_Obj_Pack_Loot"
_SMALL, _MEDIUM, _TOOLS, _LUMBER, _MINE = (
    (PANEL + "Loot_Chest_Small_Open", PANEL + "Loot_Chest_Small_Close", "Play_Obj_Chest_Small_Open_Loot"),
    (PANEL + "Loot_Chest_Medium_Open", PANEL + "Loot_Chest_Medium_Close", "Play_Obj_Chest_Medium_Loot"),
    (PANEL + "Loot_ToolBox_Open", PANEL + "Loot_ToolBox_Close", "Play_Obj_ToolBox_Loot"),
    (PANEL + "Loot_Lumber_Open", PANEL + "Loot_Lumber_Close", "Play_Obj_Lumber_Loot"),
    (PANEL + "Furnace_Open", PANEL + "Furnace_Close", "Play_Obj_Stone_Loot"))
OF_KIND = {                                              # loot.boxes() -> (window opens, window closes, all was given at once)
    "chest_small": _SMALL, "flavor_med_supplies": _SMALL,
    "chest_medium": _MEDIUM, "chest_pv_p": _MEDIUM, "camp_supplies": _MEDIUM, "flavor_butcher_crate": _MEDIUM,
    "spoi_safehouse_loot": _MEDIUM, "spoi_shipwreck_loot": _MEDIUM, "bundle_legendary_glider": _MEDIUM,
    "chest_ammo_crate": (PANEL + "Loot_AmmoCrate_Open", PANEL + "Loot_AmmoCrate_Close", "Play_Obj_AmmoCrate_Loot"),
    "chest_food_crate": (PANEL + "Loot_FoodCrate_Open", PANEL + "Loot_FoodCrate_Close", "Play_Obj_FoodCrate_Loot"),
    "chest_supply_box": _TOOLS, "flavor_toolbox": _TOOLS,
    "flavor_construction_pile": _LUMBER, "flavor_lumber_pile": _LUMBER, "flavor_wood_pile": _LUMBER,
    "flavor_mine_bucket": _MINE, "flavor_mine_crate": _MINE,
    "bird_nest": (PANEL + "Loot_Twigs_Open", PANEL + "Loot_Twigs_Close", "Play_Obj_Nest_Harvest"),
    "cave_mushroom": (*PACK[:2], "Play_UI_Pickup_Food_Vegetable"),
    "chest_hideout_stash": (PANEL + "Loot_Stash_Open", PANEL + "Loot_Chest_Small_Close", None),
    "poi_main_chest": PACK, "invasion_dungeon_main_chest": PACK,
}
FIRST_NUMBER = 20400                                     # ANNOUNCING_NUMBERS.md; a new name goes to the END of the list below:
NAMES = (                                                # a number keeps its meaning for as long as a game runs
    PANEL + "Pack_Open", PANEL + "Pack_Close", TAKE_ALL, BODY,
    *_SMALL, *_MEDIUM, *_TOOLS, *_LUMBER, *_MINE, *OF_KIND["chest_ammo_crate"], *OF_KIND["chest_food_crate"],
    *OF_KIND["bird_nest"], "Play_UI_Pickup_Food_Vegetable", PANEL + "Loot_Stash_Open")


def level() -> str:
    """"" (straight into the backpack), "game" or "all"."""
    text = switches.text(SWITCH).strip().lower()
    if text in ("", "0", "off", "no", "false"):
        return ""
    if text in ("1", "on", "yes", "true", AS_THE_GAME):
        return AS_THE_GAME
    if text == ALL:
        return ALL
    log.warning("%s=%r is none of 0, 1, all: it stays off", SWITCH, text)
    return ""


def sounds() -> bool:
    return switches.on(SOUNDS)


def sounds_of(box) -> tuple:
    """(the window opens, it closes, everything was given at once) for this box; None where the game has none."""
    kind = getattr(box, "kind", None)
    if kind in OF_KIND:
        return OF_KIND[kind]
    return (*PACK[:2], BODY if getattr(box, "found", False) else None)       # a body; a sack; a station has no sound of its own


def has_window(box, first: bool) -> bool:
    """The game's own data shows a window for this one now. `first`: nobody used it yet."""
    from . import loot
    if getattr(box, "station", None):                    # a stove of a camp: in the game a machine with a window of its own kind
        return False
    row = loot.boxes().get(getattr(box, "kind", None))
    if row is None:
        return not getattr(box, "found", False) or not first     # a dropped sack; a body only the second time
    return row.get("root") == INDIVIDUAL or not first


class LootWindow:
    """One for each join; loot.Loot asks it at every F (`loot.window`)."""

    def __init__(self, server, how: str, loud: bool) -> None:
        self.server, self.world, self.loot = server, server.world, server.loot
        self.how, self.loud = how, loud
        self.number = self.box = self.page = self.window = None      # the box whose window is open
        self.since, self.pushed = 0.0, None              # `pushed`: the box that gives its things at once now
        self._watching = False                           # one look is planned
        self.panel = None                                # loot_panel.LootPanel (ALTA_LOOT_PANEL): the game's own window

    # -- the sounds --
    def _hear(self, name: str | None, box=None, number: int | None = None) -> None:
        """At the box, or on the player."""
        if not self.loud or not name:
            return
        from . import sound
        thing = self.world.things.get(number) if box is not None else None
        if box is not None and thing is None:
            return
        sound.play(self.world, name, None if thing is None else (*thing.place[:2], thing.place[2] + ABOVE))

    # -- F at a box --
    def opened(self, number: int, box, first: bool) -> bool:
        """HOOK: loot.Loot.open, what is in it is known. True: the window shows it, nothing is handed over yet."""
        first = first and not getattr(box, "used", False)
        if box.holds and (self.how == ALL or (self.how and has_window(box, first))) and self._show(number, box):
            return True
        box.used, self.pushed = True, box if box.holds else None
        if box.holds or first:                           # an empty stove makes no noise a second time
            self._hear(sounds_of(box)[2], box, number)
        if not box.holds and not first:
            self._tell("It is empty")
        return False

    def _show(self, number: int, box) -> bool:
        trade, panels = getattr(self.server, "trade", None), getattr(self.server, "panels", None)
        if panels is None or panels.open is not None or self.world.health.down:
            return False
        if self.panel is not None:                       # never the list window then: it is the shop's
            return self.panel.show(number, box)
        if trade is None:
            return False
        window = None
        try:
            from . import shop_pages, shop_window
            if not shop_pages.enabled():
                return False
            window = shop_window.current(trade)
            from . import loot_drag                      # ALTA_LOOT_DRAG: the same page, with the row "Put something in"
            page = (loot_drag.page(self) or _page())(window, number, self, box)
            if not window.show_page(page):
                return False
            if {getattr(shown.row, "of_loot", None) for shown in window.rows} < {"all", "one"}:
                window.hide()                            # much is around: the messages have no room for the rows
                log.info("[LOOT WINDOW] there is no room for the rows of %s: all of it at once", box.name)
                return False
        except Exception as ex:  # noqa: BLE001 - then without a window
            log.warning("[LOOT WINDOW] no window: %s: %s", type(ex).__name__, ex)
            try:                                         # half open it would stand there with nothing in it
                if window is not None and window.open:
                    window.hide()
            except Exception as more:  # noqa: BLE001
                log.warning("[LOOT WINDOW] and it does not close: %s: %s", type(more).__name__, more)
            return False
        self.number, self.box, self.page, self.window, self.since = number, box, page, window, self.world.clock
        self.shown(box, number)
        return True

    def shown(self, box, number: int) -> None:
        """The window stands there now (loot_panel.py calls it too)."""
        self._hear(sounds_of(box)[0])
        log.info("[LOOT WINDOW] %s (entity %d) shows %d things", box.name, number, len(box.holds))
        self._watch()

    # -- while it is open --
    def mine(self) -> bool:
        w = self.window
        return self.page is not None and w.open and w.here() and w.page is self.page

    def there(self) -> bool:
        """The box is still that box, in reach, and somebody stands there who can take from it."""
        thing, player = self.world.things.get(self.number), self.world.player
        return (self.loot.boxes.get(self.number) is self.box and not self.box.busy and thing is not None and player is not None
                and self.loot.giver is not None and not self.world.health.down
                and math.dist(player.position[:2], thing.place[:2]) <= RANGE)

    def _watch(self) -> None:
        if not self._watching:
            self._watching = True
            self.world.at(self.world.clock + LOOK, self._look)

    def _look(self) -> None:
        self._watching = False
        if self.page is None:
            return
        if self.mine() and self.there() and (self.box.holds or self.panel is not None):
            if self.panel is not None:                   # an emptied box stays open there: something can be put in
                self.panel.tend()
            self._watch()
        else:
            self.close()

    def close(self) -> None:
        """The window goes, if it is still there (Escape may have closed it, or another one took its place)."""
        if self.page is None:
            return
        if self.mine():
            self.window.hide()
        number, box = self.number, self.box
        self.page = self.box = self.number = self.window = None
        if self.loot.giver is not None:                  # else nobody is in any more
            self._hear(sounds_of(box)[1])
        if self.panel is not None:
            self.panel.closed(number, box)

    def key(self) -> None:
        """HOOK: loot.Loot.feed_input, F was pressed while a window is open. Never raises: the other keys come after it."""
        try:
            chat = getattr(self.server.panels, "chat", None)
            if self.mine() and not getattr(chat, "typing", False) and self.world.clock - self.since >= AGAIN:
                self.take_all()
        except Exception as ex:  # noqa: BLE001 - what was not handed over is still in the box
            log.error("[LOOT WINDOW] the key could not be answered: %s: %s", type(ex).__name__, ex)

    def take_all(self) -> None:
        number, box, there, panel = self.number, self.box, self.there(), self.panel
        if not (there and box.holds):
            return self.close()
        lent = None
        if panel is not None:
            panel.unsay()                                # "use Loot All": he does
            if panel.box is box:
                lent = panel.lend()                      # what has a tile is in the game already: it comes over as it is
                panel.hold(lent)
        try:
            self.close()                                 # first the window, then the things
            self._hear(TAKE_ALL)
            box.busy = True
            with self.loot.giver.using(lent) if lent is not None else contextlib.nullcontext():
                self.loot._hand_over(number, list(box.holds))
        finally:
            if panel is not None:
                panel.sweep()

    def take_one(self, box, key: str) -> str:
        """A right click on a row. -> the sentence for the player; ValueError: why nothing came."""
        if box is not self.box or not self.mine() or not self.there():
            raise ValueError("It is out of reach")
        before = box.holds.get(key, 0)
        if not before:
            raise ValueError("It is not in there any more")
        failed = None
        try:
            self.take(box, key)
        except Exception as ex:  # noqa: BLE001 - no room, or a thing that cannot be sent: it stays in the box
            failed = ex
        came = before - box.holds.get(key, 0)
        if came <= 0:
            raise ValueError(_why(failed))
        if not box.holds:
            number = self.number
            self.close()
            self.loot._hand_over(number, [])             # nothing is left to hand over: the empty box goes
        return f"Out of {box.name}: {_words(self.server, key, came)}." + (" The rest stays there." if failed else "")

    # -- handing over --
    def take(self, box, key: str) -> None:
        """In place of loot.Loot._take: as much of this thing as there is room for, as the game does. Each part leaves the box
        in the moment the backpack has it. Raises when some of it stays."""
        from . import events, loot, pickup, purse
        giver, whole, failed = self.loot.giver, float(box.holds[key]), None

        def give(count: float) -> bool:
            nonlocal failed
            try:
                loot.give_with(self.world, giver, key, count, box.extras.get(key))
            except Exception as ex:  # noqa: BLE001 - no room, no recorded layout
                failed = ex
                return False
            box.holds[key] = float(box.holds[key]) - count
            if box.holds[key] <= 0:
                del box.holds[key]
            return True
        paid = purse.take_in(getattr(giver, "panels", None), key, whole)
        if paid is not None:
            del box.holds[key]
            if not pickup.tells(self.world):
                self.loot.say(f"{box.name}: {paid}.")
        else:
            most, bag = _stack(key), getattr(self.world, "bag", None)
            more = not give(whole) and bag is not None and "no room" in str(failed)
            while more and key in box.holds:             # not all of it at once: a stack, or what tops up those there are
                left = float(box.holds[key])
                fits = sum(most - n for _, k, n in bag.slots.values() if k == key and n < most)
                more = any(give(n) for n in dict.fromkeys((min(left, most), min(left, most, fits))) if 0 < n < whole)
        from . import loot_drag                          # ALTA_LOOT_DRAG: what the player put in himself is no loot
        came = loot_drag.found(box, key, whole - float(box.holds.get(key, 0)))
        if came > 0 and (box.tables or getattr(box, "found", False)):        # not a sack the player dropped himself
            events.tell("loot", item=key, count=came, source="chest" if box.tables else "body")
        if key in box.holds:
            raise failed or ValueError("the backpack has no room for it")

    def ended(self, box) -> bool:
        """HOOK: loot.Loot._hand_over, all was tried. -> the player was told what has to be told."""
        pushed, self.pushed = self.pushed is box, None
        if not box.holds and pushed:                     # READ, DR_Lib_Loot Proxy4 action 7
            self._hear(TAKE_ALL)
        return bool(box.holds and self.loot.giver is not None) and self._tell(_why(getattr(box, "why", "")))

    @staticmethod
    def _tell(text: str) -> bool:
        """What the player must know; the chat may be off."""
        try:
            from . import red_message
            return bool(red_message.say(text))
        except Exception:  # noqa: BLE001 - that file is not there, or failed
            from . import hud_status
            return hud_status.hint(text)


def _why(ex) -> str:
    text = str(ex)
    return FULL if "backpack has no room" in text else "Too much is around you: try it farther off" if "no room" in text else "This cannot be taken"


def _stack(key: str) -> float:
    from .storage import _stack as most
    return most(key)


def _words(server, key: str, count: float) -> str:
    from . import purse
    from .trade import pieces
    money = purse.money_of(key)
    if money is not None and getattr(server.panels, "purse", None) is not None and not purse.keeps_slots():
        return purse.money_text({money[0]: round(money[1] * count, 2)}) or pieces(count, key)
    return pieces(count, key)


# --- its page in the list window ----------------------------------------------------------------------------------------
_made = None


def _page():
    """Made late: shop_pages.py is not needed without the switch."""
    global _made
    if _made is not None:
        return _made
    from .shop_pages import Line, Page

    class Loot(Page):
        def __init__(self, window, number: int, of: LootWindow, box) -> None:
            super().__init__(window, number)
            self.of, self.box = of, box

        hint = "Right click: take it. F: take all"

        def title(self) -> str:
            return self.box.name

        def _all(self) -> Line:
            def go() -> None:                            # either click; not the second half of a double click on another row
                if self.of.mine() and self.window._calmed():
                    self.of.take_all()
            line = Line(LOOT_ALL, go=go)
            line.of_loot = "all"
            return line

        def lines(self) -> list:
            from . import shop_window
            from .trade import name_of
            if not self.box.holds or self.of.loot.boxes.get(self.number) is not self.box:
                return [Line("It is empty")]             # the window closes in a moment
            rows = min(len(shop_window._parts.get("rows") or ()), self.window._room())
            out = [self._all()] if 5 <= len(self.box.holds) <= rows - 2 else []   # a short list has it once, below
            for key, count in self.box.holds.items():
                out.append(Line(_words(self.of.server, key, count), act=lambda key=key: self.of.take_one(self.box, key), short=name_of(key)))
                out[-1].of_loot = "one"
            return out

        def fixed(self) -> list:
            return [self._all()] if self.box.holds else []

    _made = Loot
    return _made


# --- the hook -----------------------------------------------------------------------------------------------------------
def joined(server) -> LootWindow | None:
    """For ds/server.py, by name, at every join. Without both switches nothing is made and loot.py does what it did."""
    loot = getattr(server, "loot", None)
    if loot is None:
        return None
    if loot.window is not None:
        loot.window.page = None                          # a kept world: that window went with the game that left
    from . import loot_panel, sound                      # ALTA_LOOT_PANEL alone: where the game has a window
    how, loud = level() or (AS_THE_GAME if loot_panel.enabled() else ""), sounds()
    if loud:
        sound.MORE.update({name: FIRST_NUMBER + n for n, name in enumerate(dict.fromkeys(NAMES))})
    if not how and not loud:
        loot.window = None
        return None
    loot.window = LootWindow(server, how, loud)
    loot.window.panel = loot_panel.joined(loot.window) if how else None
    log.info("[LOOT WINDOW] window: %s%s, sounds: %s", how or "none, straight into the backpack",
             " (the game's own panel)" if loot.window.panel is not None else "", "on" if loud else "off")
    return loot.window
