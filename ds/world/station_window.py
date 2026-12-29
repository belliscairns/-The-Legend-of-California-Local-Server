"""F at a station opens the game's own crafting window with what that station makes (25 December 2026). NOT SEEN IN A GAME YET.

  ALTA_STATION_WINDOW=1   F at a workbench, stove, furnace, kiln, saw, rack, stamp mill, campfire or Weapon Modification Table: the crafting window
                          the player knows from the key K, with the station's kinds, filters, verb and recipes. Needs ALTA_TRADE, ALTA_WINDOWS
                          with crafting, ALTA_CRAFT_INSIDE=menu, ALTA_CRAFT_BUTTON=slot, ALTA_LEARN_WINDOW=known.
  ALTA_STATION_PAGE=1     the same as rows of the list window (shop_window.py, a form that is SEEN): where the window above is off, has no
                          number for its kind (NO_NUMBER) or no room. A right click makes one, a left click tells what it takes.
  ALTA_MOD_PAGE=1         F at a Weapon Modification Table: rows for the gun in the hand and the mods in the backpack, and the way to making mods.
Off: every byte as before. On: also as before until F is pressed at a station; when the window closes all of it goes again.

WHAT THE GAME DOES (READ, emulator_out/swarm4/game-side/reader/out/): a workbench has script 1462. For each player who uses it that script runs a
part ON THE PLAYER (RootScript_Interactors) that opens panel 1230 with the tabs Craft, Repair, Upgrade and asks the PLAYER'S OWN crafting manager (356)
for the inside, with the bench as "CraftingMedium" and the bench's kinds of crafting. So the inside of the bench's window and of the window of
the key K is one procedure of one script; what differs is the CraftingConfig it is given (name, kinds, filters, verb, grouping).
WHY NOT PANEL 1230 ITSELF: its part has no number in the game's dictionary, reads variables of the script that made it (^PanelEnum, ^Config,
^CanRepairAt), and that one stands on ANOTHER thing, the bench. A part whose maker is on another thing was never sent. Nor was 1462.

HOW IT IS SENT. Script 356 stands on the body with the config of the hand in its creation data (ALTA_CRAFT_INSIDE=menu, SEEN). While a station is used
that copy is taken off and another copy of 356, with a number of its own, stands there: the same form, other numbers in it. Creation data is
read when a copy is made, so it must be a new copy and not a change of the old one. BEFORE seconds later the window of the key K opens (1041,
SEEN); AFTER seconds behind its closing the hand's copy is back. learn_window.py tells the game what of the STATION's list is known.
INFERRED, so a run has to show it: that the game takes 356 off the body and a new copy on while it runs (it does so with script 12300, a new copy
for each fall, SEEN in run 184311; 356 has more hanging on it); that the inside follows the new copy's config. OURS: the title stays "Craft", there are no tabs; F once more leads to the upgrades where
the station has any (none of those configs has a FilterGroup, so their windows have no search box and an F there is never a letter: READ, 356 Proxy6 [9]).

HOOKS: trade.Trade._keys (at_thing), trade.Trade.feed_input (key), ds/server.py wire_instances (with_parts) and _join_windows (joined), learn_window.Known.
FOR THE STATIONS' OWN RULES (fuel, yield, working alone): `also(f)`: f(trade, number) -> True means that F there is yours now. What is made goes
through crafting.Crafting.start, as /craft does; `_now.number` is the station whose window is open.
Numbers: script instances 21040 to 21057 on the body, one after the other."""
from __future__ import annotations

import itertools
import logging
import math

from .. import switches

log = logging.getLogger("ds.station_window")

WINDOW, PAGE, MOD_PAGE = "ALTA_STATION_WINDOW", "ALTA_STATION_PAGE", "ALTA_MOD_PAGE"
CRAFTING = "crafting"                                    # the window's name in windows.WINDOWS
MANAGER, MEMBERS = 356, 26                               # DR_Component_CraftingManager, Simulated
V_TYPES, V_RECIPES, V_FUNCTIONS, V_CONFIG = 8, 11, {12: 45, 13: 32, 14: 44}, 16      # as windows.live_state
INSTANCES = range(21040, 21058)
BEFORE, AFTER, LOOK = 0.4, 1.0, 0.2                      # seconds; OURS (loot_panel.py's)
AGAIN = 0.4                                              # the F that opened it is not the F that turns to the upgrades
REACH = 500.0                                            # crafting.REACH: farther off crafting.start refuses
SPARE = 4000                                             # bits left free beside it, for what comes while it is open
FEWEST = 5                                               # fewer recipes than this (and not all of them): rather the list window
BENCHES = ("workbench", "makeshift_workbench", "weapon_mod_bench")       # READ, 1462 and 2767: their kinds and the hand's

# {station: (its CraftingConfig, the kinds of crafting in it that have a number)}. READ: all_STUI.txt, STUI_CraftingConfig_*. The kinds without one
# (Makeshift, WeaponModification) are left out of variable 8 alone; the game reads them out of the config itself.
CONFIGS = {
    "workbench": (3462, (1876, 5316, 5459)), "makeshift_workbench": (4866, (1876, 5316)), "campfire": (7211, (1011,)),
    "stove": (7087, (1733, 1011)), "furnace": (5578, (1650,)), "kiln": (7805, (2873,)), "sawmill": (7940, (4631,)),
    "stamp_mill": (8305, (2974,)), "tanning_rack": (7787, (2577,)), "weapon_mod_bench": (3893, (1876,)),
}
NAMES = {3462: "Workbench", 4866: "MakeshiftWorkbench", 7211: "Campfire", 7087: "Stove", 5578: "Furnace", 7805: "Kiln", 7940: "Sawmill",
         8305: "StampMill", 7787: "TanningRack", 3893: "WeaponModBench"}
_PATH = "/Game/Alta/Gameplay/Core/Components/Crafting/CraftingConfigs/STUI_CraftingConfig_{0}.STUI_CraftingConfig_{0}"
NO_NUMBER = ("blast_furnace", "kitchen_mill", "pedal_saw")       # their configs are not in the dictionary: one recipe each

_mine: list = []                                         # `also`
_now: "StationWindow | None" = None


def also(f) -> None:
    """For the module with the stations' own rules: f(trade, number) -> True: F at this station does something of yours now."""
    if f not in _mine:
        _mine.append(f)


def config_fits(station: str) -> bool:
    """The number is that config in the dictionary of the game the server speaks to."""
    from . import sim
    number = CONFIGS[station][0]
    return sim.name_to_netid(_PATH.format(NAMES[number])) == number


# --- what a station makes -------------------------------------------------------------------------------------------
def station_of(trade, number: int) -> str | None:
    """The station word of a thing that stands, when anything can be made at it."""
    from . import stations
    from .crafting import recipes
    of = stations.of(trade)
    key = of.key_of(number) if of is not None else trade.placing.up.get(number)
    word = stations.word(key) if key else None
    return word if word and any(word in r["by"] for r in recipes().values()) else None


def makes(station: str) -> list:
    """The recipes of a station that this server can make and that are known: what it takes is there first, then by name."""
    from . import inventory, learning
    from .crafting import recipes
    from .trade import data, name_of
    placed = data()["placed"]
    rows = {k: r for k, r in recipes().items() if station in r["by"] and (r["item"] in inventory.ITEMS or r["item"] in placed)}
    return sorted(learning.allowed(rows), key=lambda k: (name_of(rows[k]["item"]).lower(), k))


def asked() -> tuple:
    """The NetIds of the recipes the game's window is about now. HOOK: learn_window.Known (in place of windows.HAND_RECIPES)."""
    from . import windows
    return _now.listed if _now is not None and _now.on_body() else windows.HAND_RECIPES


# --- the game's own window ------------------------------------------------------------------------------------------
class StationWindow:
    """One for each join. At rest `number` is None and nothing of it is sent."""

    def __init__(self, server) -> None:
        self.server, self.trade, self.world = server, server.trade, server.world
        self._things = self.world.things                 # sim.new_game makes a new one: then this join is over
        self._numbers = itertools.cycle(INSTANCES)
        self.number = self.station = self.instance = None
        self.listed: tuple = ()
        self.booked, self.since, self._opening = 0, 0.0, 0
        self._told: set = set()

    panels = property(lambda self: self.trade.panels)

    def here(self) -> bool:
        return _now is self and self.world.things is self._things

    def on_body(self) -> bool:
        return self.here() and self.number is not None

    @property
    def open(self) -> bool:
        return self.on_body() and CRAFTING in self.panels.shown

    def why_not(self) -> str:
        """"" when the window can be shown in this join."""
        from . import craft_window, learn_window, windows
        if not switches.on(WINDOW):
            return f"{WINDOW} is off"
        if self.panels is None or CRAFTING not in self.panels.windows:
            return "the crafting window is not switched on (ALTA_WINDOWS)"
        if not windows.craft_creation():
            return "it needs ALTA_CRAFT_INSIDE=menu"
        button = craft_window._now
        if button is None or not button.armed or not button.slot_there():
            return "it needs ALTA_CRAFT_BUTTON=slot"
        if learn_window._now is None or not learn_window.on():
            return "it needs ALTA_LEARN_WINDOW=known, else the game hides what must be learned"
        return ""

    def there(self) -> bool:
        thing, player = self.world.things.get(self.number), self.world.player
        return (thing is not None and player is not None and not self.world.health.down
                and math.dist(player.position[:2], thing.place[:2]) <= REACH)

    # -- opening --
    def show(self, number: int, station: str) -> bool:
        """-> True: it opens (BEFORE seconds from now) or is on its way. False: not possible here; nothing was changed."""
        if self.on_body() and self.number == number:
            if not self.open:                            # closed a moment ago, its copy is still there: open it again
                self._opening += 1
                self._later(BEFORE, self._open)
            return True
        why = self.why_not()
        if not why and station not in CONFIGS:
            why = f"the config of a {station} has no number"
        if not why and not config_fits(station):
            why = f"the number of the config of a {station} is another one in this game's dictionary"
        if not why and self.panels.open is not None:
            return False
        if why:
            log.info("[STATION WINDOW] not the game's window: %s", why)
            return False
        self._drop()
        keys = self._first_ones(station)
        room = self._room()
        self.number, self.station, self.instance = number, station, next(self._numbers)
        try:
            few = self._fit(keys, room)
        except Exception as ex:  # noqa: BLE001 - then the list window
            log.warning("[STATION WINDOW] it cannot be written: %s: %s", type(ex).__name__, ex)
            few = 0
        if not few or few < min(FEWEST, len(keys)):
            log.info("[STATION WINDOW] no room for %s: %d of %d recipes", station, few, len(keys))
            self._clear()
            return False
        if few < len(keys):
            log.info("[STATION WINDOW] room for %d of the %d recipes of %s", few, len(keys), station)
            self._say("Not every recipe fits in the list here")
        self._book()
        self._opening += 1
        self.panels._changed()                           # the copy with the station's config, the window still closed
        self._later(BEFORE, self._open)
        return True

    def _first_ones(self, station: str) -> list:
        """The recipes with a number, those the player has the materials for first: they stay when the room is short."""
        from .crafting import recipes
        table, most = recipes(), self.trade.crafting.most
        return sorted((k for k in makes(station) if "id" in table[k]), key=lambda k: not most(k))      # by name within: sorted keeps it

    def _room(self) -> float:
        room = self.world.room_bits
        return math.inf if room is None else room - self.world.used_bits(wild=False) - SPARE

    def _bits(self) -> int:
        """What the station's copy and what is known of its list take more of a message than those of the hand."""
        from . import producer
        return producer.encode_ds_payload(self._sample(), 2).num_bits - self._hand_bits()

    def _sample(self) -> list:
        from . import craft_window, learn_window, windows
        body = self.trade.giver.body_id if getattr(self.trade, "giver", None) else 3
        shape = craft_window._shape(MANAGER, 2)
        at = self.instance if self.on_body() else 40
        state = windows.live_state(MANAGER, shape, body, {MANAGER: 40}, [CRAFTING], ())
        row = (at, MANAGER, self._state(state, body) if self.on_body() else state)
        return sorted([row, *learn_window._now.parts()], key=lambda r: r[0])

    def _hand_bits(self) -> int:
        from . import producer
        number, self.number = self.number, None
        try:
            return producer.encode_ds_payload(self._sample(), 2).num_bits
        finally:
            self.number = number

    def _fit(self, keys: list, room: float) -> int:
        """`listed`: as many of these recipes as there is room for. -> how many."""
        from .crafting import recipes
        table = recipes()

        def fits(n: int) -> bool:
            self.listed = tuple(int(table[k]["id"]) for k in keys[:n])
            self.booked = max(0, self._bits())
            return self.booked <= room
        low, high = 0, len(keys)
        if fits(high):
            return high
        while low < high:
            mid = (low + high + 1) // 2
            low, high = (mid, high) if fits(mid) else (low, mid - 1)
        return low if low and fits(low) else 0

    def _book(self) -> None:
        if self.world.room_bits is not None:
            self.world.room_bits -= self.booked

    def _later(self, seconds: float, what) -> None:
        this = self._opening
        self.world.at(self.world.clock + seconds, lambda: what() if this == self._opening and self.on_body() else None)

    def _open(self) -> None:
        if not self.open:                                # open: K came first. Then the copy has to stay until it is shut (_look)
            if self.panels.open is not None or not self.there():
                self._drop()
                return
            self.panels._show(CRAFTING)
        self.since = self.world.clock
        log.info("[STATION WINDOW] %s (entity %d) is open with %d recipes", self.station, self.number, len(self.listed))
        if self._upgrades() and self.station not in self._told:
            self._told.add(self.station)
            self._say("F again: upgrades")
        self._later(LOOK, self._look)

    @staticmethod
    def _say(text: str) -> None:
        from . import red_message
        red_message.say(text)

    def _look(self) -> None:
        """While it is open: who walks away has it closed; the station can be taken down or the window closed by its X."""
        if self.open and not self.there():
            self.panels.close(CRAFTING)
        if self.open:
            self._later(LOOK, self._look)
        else:
            self._opening += 1
            self._later(AFTER, self._end)

    def _end(self) -> None:
        """The hand's copy again. Opened by its key within that second, the window stays the station's until it is closed."""
        if self.open:
            self._later(LOOK, self._look)
        else:
            self._drop()

    def _drop(self) -> None:
        if self.number is None:
            return
        if self.world.room_bits is not None:
            self.world.room_bits += self.booked
        self._clear()
        self.panels._changed()

    def _clear(self) -> None:
        self._opening += 1
        self.number = self.station = self.instance = None
        self.listed, self.booked = (), 0

    # -- F while it is open --
    def _upgrades(self):
        """upgrades.Upgrades when this station has any and their page can be shown."""
        from . import shop_pages, upgrades
        part = upgrades.of(self.trade)
        there = part is not None and shop_pages.enabled() and self.trade.placing.up.get(self.number) in upgrades.data()
        return part if there else None

    def key(self) -> bool:
        if not self.open or self.panels.open != CRAFTING or self.world.clock - self.since < AGAIN or not self.there():
            return False
        chat = getattr(self.panels, "chat", None)
        part = self._upgrades()
        if getattr(chat, "typing", False):
            return False
        from . import shop_window
        own = _own_page(self.trade, self.number)         # ALTA_STATION_WORK: what is being made, what is ready, fuel, upgrades
        if own is not None:
            return shop_window.current(self.trade).show_page(own)
        if part is None:
            return False
        window = shop_window.current(self.trade)
        return window.show_page(upgrade_page()(window, self.number, part))       # it takes the crafting window's place

    # -- what the body says --
    def _state(self, state: dict, entity: int) -> dict:
        """The hand's state of 356, with the station's config, kinds and recipes, for the copy `instance`."""
        from .inventory import AssetRef, ListOf
        from .purse import FunctionRef
        from .windows import CRAFTING_CONFIG, HAND_CRAFT
        config, kinds = CONFIGS[self.station]
        kinds = dict.fromkeys((HAND_CRAFT, *kinds) if self.station in BENCHES else kinds)
        values = {**(state.get("var_values") or {}), V_TYPES: ListOf(*map(AssetRef, kinds)), V_RECIPES: ListOf(*map(AssetRef, self.listed)),
                  V_CONFIG: AssetRef(config), **{v: FunctionRef(entity, self.instance, node) for v, node in V_FUNCTIONS.items()}}
        creation = [(what, record, {0: AssetRef(config)}) for what, record, _ in state["creation"] if what == CRAFTING_CONFIG]
        if len(creation) != 1:
            raise ValueError("the crafting manager has no creation data to change")
        return dict(state, creation=creation, var_values=values)


def with_parts(instances: list, entity: int) -> list:
    """The body's script instances with the station's copy of 356 in place of the hand's while a station is used, else the same list.
    HOOK: ds/server.py, wire_instances, after learn_window.with_parts. Never raises."""
    part = _now
    if part is None or not part.on_body():
        return instances
    try:
        found = [row for row in instances if row[1] == MANAGER]
        if len(found) != 1 or found[0][2].get("var_members") != MEMBERS or part.instance in {row[0] for row in instances}:
            return instances
        mine = (part.instance, MANAGER, part._state(found[0][2], entity))
        return sorted([mine if row is found[0] else row for row in instances], key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001 - then it is the hand's window
        log.error("[STATION WINDOW] it could not be written: %s: %s", type(ex).__name__, ex)
        return instances


# --- the pages of the list window -----------------------------------------------------------------------------------
_pages: dict = {}


def _made(name: str, make):
    if name not in _pages:
        _pages[name] = make()
    return _pages[name]


def _cost_lines(trade, costs) -> list:
    from .shop_pages import Line
    from .trade import have, name_of
    out = []
    for keys, count in costs:
        first = keys if isinstance(keys, str) else keys[0]
        more, there = "" if isinstance(keys, str) or len(keys) == 1 else " or alike", have(trade.bag, keys)
        lacks = "you have it" if there >= count else "you lack some"
        out.append(Line(f"- {count:g} {name_of(first)}{more} ({lacks})"))
    return out


def _over(window) -> None:
    """To the game's crafting window of the station whose page is open; the same station's page of recipes when that cannot be."""
    page = window.page
    trade, number = page.trade, page.number
    station = station_of(trade, number)
    window.hide()
    if _now is None or station is None or not _now.show(number, station):
        window.show_page(recipe_page()(window, number, station) if station else page)


def upgrade_page():
    def make():
        from .shop_pages import Line, Upgrade

        class StationUpgrade(Upgrade):
            """shop_pages.Upgrade with the way back to what the station makes."""

            def fixed(self) -> list:
                return [Line("< What it makes", go=lambda: _over(self.window))]
        return StationUpgrade
    return _made("upgrade", make)


def recipe_page():
    def make():
        from .shop_pages import Line, Page

        class Recipes(Page):
            hint = "Right click: make one. Left click: its cost"

            def __init__(self, window, number: int, station: str) -> None:
                super().__init__(window, number)
                self.station, self.chosen = station, None

            def title(self) -> str:
                from . import stations
                from .trade import name_of
                of = stations.of(self.trade)
                return name_of((of.key_of(self.number) if of is not None else None) or self.trade.placing.up[self.number])

            def lines(self) -> list:
                from .crafting import recipes
                from .trade import name_of
                table, craft, out = recipes(), self.trade.crafting, []
                if craft.job is not None:
                    out.append(Line(f"Stop making {name_of(table[craft.job.recipe]['item'])}", act=craft.stop))
                ready, lacking = [], []
                for k in makes(self.station):
                    (ready if craft.most(k) else lacking).append(k)
                for words, keys in (("You have what these take:", ready), ("For these you still lack something:", lacking)):
                    out += [Line(words)] if keys else []
                    for k in keys:
                        out.append(Line(name_of(table[k]["item"]), act=lambda k=k: craft.start(k), pick=lambda k=k: self._pick(k)))
                        if k == self.chosen:
                            out += _cost_lines(self.trade, table[k]["costs"])
                return out or [Line("You know no recipe for it yet")]

            def _pick(self, recipe: str) -> None:
                self.chosen = None if self.chosen == recipe else recipe

            def fixed(self) -> list:
                from . import upgrades
                part = upgrades.of(self.trade)
                if part is None or self.trade.placing.up.get(self.number) not in upgrades.data():
                    return []
                return [Line("Upgrades >", go=lambda: self.window.turn(upgrade_page()(self.window, self.number, part)))]
        return Recipes
    return _made("recipes", make)


def mod_page():
    def make():
        from .shop_pages import Line, Page

        class Mods(Page):
            """The table's tab "Modify" as rows (READ, DR_Component_WeaponModBench: a mod that is confirmed stays in the gun for good, so
            it asks once more). The rules are weapon_mods.WeaponMods.add's; here is only what the player sees of them."""
            hint = "Right click a mod to put it in"

            def __init__(self, window, number: int, mods) -> None:
                super().__init__(window, number)
                self.mods, self.sure = mods, None

            def title(self) -> str:
                from .trade import name_of
                return name_of("weapon_mod_bench")

            def lines(self) -> list:
                from . import weapon_mods as wm
                from .trade import name_of
                _, gun, entity = self.mods.in_hand()
                if gun not in wm.FITS:
                    return [Line("Take the gun you want to change in hand" if gun is None else f"{name_of(gun)} takes no mods")]
                have = self.mods.on.get(entity, [])
                if self.sure is not None and self.sure[0] == entity:
                    mod = self.sure[1]
                    return [Line(f"{wm._name(mod)}: it stays in for good"), Line("Yes, put it in", act=lambda: self._add(entity, mod)),
                            Line("No", go=lambda: self._ask(None))]
                out = [Line(f"{name_of(gun)}: {len(have)} of {wm.slots_of(gun)} mods")] + [Line(f"- {wm._name(m)}") for m in have]
                mine = dict.fromkeys(row[1] for _, row in sorted(self.trade.bag.slots.items()) if row[1] in wm.mods())
                fit = [m for m in mine if not wm.why_not(gun, have, m)]
                out += [Line(wm._name(m), act=lambda m=m: self._ask((entity, m))) for m in fit]
                return out + ([] if fit else [Line("You carry no mod that fits now")])

            def _ask(self, sure) -> str:
                self.sure = sure
                if sure is None:
                    self.window.turn(self)
                return ""

            def _add(self, entity: int, mod: str) -> str:
                self.sure = None
                if self.mods.in_hand()[2] != entity:
                    raise ValueError("another gun is in your hand now")
                return self.mods.add(mod)

            def fixed(self) -> list:
                if not (switches.on(WINDOW) or switches.on(PAGE)):
                    return []
                return [Line("Make weapon mods >", go=lambda: _over(self.window))]
        return Mods
    return _made("mods", make)


# --- the keys -------------------------------------------------------------------------------------------------------
def _on() -> bool:
    return switches.on(WINDOW) or switches.on(PAGE) or switches.on(MOD_PAGE)


def _own_page(trade, number: int):
    """The page of station_list.py for a station that works by itself (ALTA_STATION_WORK=queue); None without it."""
    from . import shop_window, station_work
    part = station_work.of(trade)
    if part is None or not part.is_auto(number):
        return None
    from . import station_list
    return station_list.page(shop_window.current(trade), number)


def _busy(trade, number: int) -> bool:
    """Something is in work or ready there: F first shows that."""
    from . import station_work
    part = station_work.of(trade)
    return part is not None and part.is_auto(number) and not part.machine(number).empty()


def _first_f(trade, number: int, station: str) -> bool:
    """Is F there something else now: feeding a fire that waits for fuel, or the one thing a campfire can cook at once?"""
    from . import stations
    from .crafting import recipes
    of = stations.of(trade)
    if of is not None and number in of.waiting:
        return True
    if station == "campfire" and len([k for k, r in recipes().items() if station in r["by"] and trade.crafting.most(k)]) == 1:
        return True                                      # placing.Placing.use: as the owner knows it
    return any(f(trade, number) for f in _mine)


def at_thing(trade, number: int) -> bool:
    """F at something that stands. -> True: a window is open or on its way. False: what F did before this file.
    HOOK: trade.Trade._keys, before placing.use. Never raises."""
    if not _on():
        return False
    try:
        station = station_of(trade, number)
        if station is None or _first_f(trade, number, station) or _busy(trade, number) or trade.panels is None or trade.panels.open is not None:
            return False
        from . import shop_pages, shop_window, weapon_mods
        pages = shop_pages.enabled()
        window = shop_window.current(trade) if pages else None
        mods = weapon_mods._active
        if pages and switches.on(MOD_PAGE) and station == weapon_mods.BENCH and mods is not None:
            return window.show_page(mod_page()(window, number, mods))
        if switches.on(WINDOW) and _now is not None and _now.trade is trade and _now.show(number, station):
            return True
        from . import station_work
        if station_work.has("queue") or station_work.has("bench"):
            return False                                 # its page has the same rows, and what is ready
        return bool(pages and switches.on(PAGE) and window.show_page(recipe_page()(window, number, station)))
    except Exception as ex:  # noqa: BLE001 - what F did before is still there
        log.warning("[STATION WINDOW] left out: %s: %s", type(ex).__name__, ex)
        return False


def key(trade) -> None:
    """F while a window is open. HOOK: trade.Trade.feed_input. Never raises."""
    if _now is None or not _now.on_body() or _now.trade is not trade:
        return
    try:
        _now.key()
    except Exception as ex:  # noqa: BLE001
        log.warning("[STATION WINDOW] the key could not be answered: %s: %s", type(ex).__name__, ex)


def joined(server) -> StationWindow | None:
    """HOOK: ds/server.py, _join_windows, after learn_window. None without ALTA_STATION_WINDOW."""
    global _now
    _now = None
    if not switches.on(WINDOW) or getattr(server, "trade", None) is None:
        return None
    _now = StationWindow(server)
    why = _now.why_not()
    if why:
        log.warning("[STATION WINDOW] F at a station does not open the game's window: %s", why)
    return _now
