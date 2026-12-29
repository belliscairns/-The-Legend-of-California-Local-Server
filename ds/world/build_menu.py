"""The build menu: a list one clicks through, the thing shown where it would stand, F puts it up (24 December 2026).

  ALTA_BUILD_MENU=1   Off without it. Needs ALTA_BUILDING=1, ALTA_SHOP_WINDOW=buy and ALTA_WINDOW_PAGES=1. NOT SEEN in the game yet.

    U (the game's own key for building; its ranch window is empty here and stays away), or F at the tent or the ranch post     opens the menu; U again closes it
    a right click on a row, or a left click and then the button                 picks a thing: it stands in front of you
    F or the left mouse button   puts it up and takes the materials, exactly once       R or the wheel   turns it
    E / Q   raises / lowers it   right mouse button or U   stops (U goes back to the list, which says why a spot is refused)
    F at a door                  opens and shuts it
    a right click in the backpack on something that can be put up shows it the same way

WHY NOT THE GAME'S OWN MENU. READ: DR_BuildMode_Menu runs on a camera thing of its own (DR_BuildingModeCamera, made by the procedure
EnterBuildMode); 29 of the menu's 87 actions are the server's. MEASURED: none of DR_BuildMode_Menu, _HUDNew, _NavBar, the
camera and the two placement scripts has a number in the game's list, so nothing of it can be named in a message. The list
window here is the shop's (SEEN, shop_window.py); what is shown and put up has the form of every placed thing (SEEN).

THE RULES are building.Building.check, READ from the game's validators, and the menu always asks them, whatever ALTA_LAND_CLAIM
says: a house and its pieces need a claim. For a thing out of the backpack that switch decides, as it does for /place.
OURS: the words and the order; a tent or a chair is there at once and not after its seconds of work; what cannot be sent is not listed; the
last wall of a claim may stand when the claim's own thing is taken down, except that a ranch post waits for its buildings (READ).

SAVED: everything put up is in placing.up, so local_world.py keeps it as it keeps a campfire; an open door is kept shut.
Commands for a test: /build menu, /build put, /build turn, /build up, /build down, /build stop, /build door."""
from __future__ import annotations

import logging
import math
import re

from . import build_more, build_place, building, events, ghost, inventory, prompts, ranch_panel, shop_pages, shop_window
from .shop_pages import Line, Page
from .trade import Refused, data, have, missing, name_of, plan, take_out

log = logging.getLogger("ds.build_menu")

SWITCH = "ALTA_BUILD_MENU"
U, F, LEFT, RIGHT, R, E, Q, WHEEL, BACK, ESCAPE = 46, 25, 0, 1, 2, 15, 16, 13, 14, 31
KEYS = frozenset({F, LEFT, RIGHT, R, E, Q, WHEEL, BACK, U})
MINE = KEYS | {3, 4, 5, 6, 7, 8, 9, 10, 26, 47, 50, 57, 70, 84}      # no other module hears of these while a thing is shown
CALM = 0.3                                               # seconds
WALK, NEAR, DOOR_REACH = 600.0, 1500.0, 260.0            # OURS: who goes that far from where U was pressed closes the list; what "take down" lists
HINT_KEYS = "F put up | R turn | E Q height | right click: stop"
NO_ROOM = "Too much is around you: try it farther off"          # OURS, the shop window's words for it
HINT_NO, HINT_U = "It cannot stand there: U tells why", "U opens the build menu"
GROUPS = (("Beds and seats", r"bed|chair|bench|stool|couch"), ("Tables", r"table|nightstand"), ("Lights", r"lamp|light|lantern|sconce|candle"),
          ("Cabinets and shelves", r"cabinet|pantry|wardrobe|shelf|icebox"), ("Decoration", r""))

prompts.KINDS.setdefault("door", prompts.Kind((prompts.GAME, "DR_Door.InteractPrompt.Open"), 0.0, dot=(0.0, 70.0, 120.0)))
prompts.KINDS.setdefault("door_open", prompts.Kind((prompts.GAME, "DR_Door.InteractPrompt.Close"), 0.0, dot=(0.0, 70.0, 120.0)))


def enabled() -> bool:
    return building.on(SWITCH) and building.on() and shop_pages.enabled() and shop_window.level() in ("buy", "sell")


def words(key: str) -> str:
    """A kit piece's name as one reads it: Wall 4m Door."""
    if key == building.RANCH:
        return "Ranch"
    kit = building.data()["kit"].get(key)
    if kit is None:
        return name_of(key)
    return " ".join(re.sub(r"(?<=[a-z])(?=\d+m)|(?<=[a-z])(?=[A-Z])", " ", kit["name"]).split())


class Item:
    """One thing the menu offers: `costs` as in the recipes, `needs` a backpack slot's item, `made`: what the event craft says."""

    def __init__(self, key: str, costs=(), house: bool = False, own: bool = False, made: float = 0.0) -> None:
        self.key, self.costs, self.house, self.own, self.made = key, [list(c) for c in costs], house, own, made


# --- the pages ---------------------------------------------------------------------------------------------------
class BuildPage(Page):
    """`menu`: the Menu; `number`: the tent or the ranch post, 0 when U opened it with nothing at hand."""
    name = "Build"

    def __init__(self, menu: "Menu", number: int = 0, back: "BuildPage | None" = None) -> None:
        super().__init__(menu.window(), number)
        self.menu, self.of = menu, back

    def title(self) -> str:
        return self.name

    def to(self, words_: str, page) -> Line:
        return Line(f"{words_} >", go=lambda: self.window.turn(page()))

    def fixed(self) -> list[Line]:
        return [self.back("Back", self.of)] if self.of is not None else []


class Main(BuildPage):
    def lines(self) -> list[Line]:
        menu, b = self.menu, self.menu.b
        here = b.claim_at(*b.world.player.position[:2])
        kinds = {c.kind for c in b.claims()}
        if here is None:
            out = [Line("You are not on your own land" if kinds else "No land of yours yet: put up a tent")]
        else:
            used, limit = b.cap(here)
            out = [Line(f"Your {here.kind}, {here.size()}: {used}" + (f" of {limit}" if limit else "") + " things",
                        short=f"Your {here.kind}, {here.size()}")]
        from . import home_more                          # ALTA_HOME=comfort: the bar; none without it
        out += home_more.rows(self)
        for item in menu.lands(kinds):
            out.append(self.to("Found a ranch" if item.key == building.RANCH else words(item.key), lambda i=item: Choice(menu, self.number, self, i)))
        if here is not None and here.spec.get("slots", {}).get("House"):
            out.append(self.to("Houses and workshops", lambda: Houses(menu, self.number, self)))
        if here is not None:
            out.append(self.to("Walls, floors, roofs", lambda: Kinds(menu, self.number, self)))
            out.append(self.to("Furniture", lambda: Groups(menu, self.number, self)))
        out.append(self.to("From your backpack", lambda: Backpack(menu, self.number, self)))
        out += build_more.rows(self)                     # ALTA_BUILD_MORE; none without it
        from . import build_tools                        # ALTA_BUILD_TOOLS; none without it
        out += build_tools.rows(self)
        from . import furnish                            # ALTA_FURNISH=props; none without it
        out += furnish.rows(self)
        out.append(self.to("Take something down", lambda: Down(menu, self.number, self)))
        return out


class Choices(BuildPage):
    """A list of things: a left click tells what one takes, a right click shows it at once."""

    def items(self) -> list[Item]:
        return []

    def lines(self) -> list[Line]:
        out = []
        for item in self.items():
            first = item.costs[0] if item.costs else None
            pay = (first[0] if isinstance(first[0], str) else first[0][0], first[1]) if first else None
            out.append(Line(words(item.key), act=lambda i=item: self.menu.choose(i, self),
                            pick=lambda i=item: self.window.turn(Choice(self.menu, self.number, self, i)), item=pay, iconed=words(item.key)))
        return out or [Line("Nothing here can be put up now")]


class Houses(Choices):
    name = "Houses and workshops"

    def items(self) -> list[Item]:
        b = self.menu.b
        return [Item(key, b.cost(key, True), house=True) for key in sorted(b._buildable(), key=lambda k: words(k).lower())]

    def lines(self) -> list[Line]:
        out, seen = super().lines(), {}
        for line in out:                                 # two of them are called Cabin
            seen[line.name] = seen.get(line.name, 0) + 1
            if seen[line.name] > 1:
                line.name = line.iconed = f"{line.name} {seen[line.name]}"
        return out


class Kinds(BuildPage):
    name = "Walls, floors, roofs"

    def lines(self) -> list[Line]:
        have_ = {v["category"] for v in building.data()["kit"].values() if v.get("mesh")}
        order = ["Floor", "Wall", "Doors", "Windows", "Roof", "Stairs", "Posts", "Railings", "Chimneys", "Awnings"]
        return [self.to({"Floor": "Floors", "Wall": "Walls", "Roof": "Roofs"}.get(c, c), lambda c=c: Kit(self.menu, self.number, self, c))
                for c in order if c in have_]


class Kit(Choices):
    def __init__(self, menu, number, back, category: str) -> None:
        super().__init__(menu, number, back)
        self.category = category

    def title(self) -> str:
        return {"Floor": "Floors", "Wall": "Walls", "Roof": "Roofs"}.get(self.category, self.category)

    def items(self) -> list[Item]:
        return [Item(k, v["cost"]) for k, v in sorted(building.data()["kit"].items(), key=lambda kv: words(kv[0]))
                if v["category"] == self.category and v.get("mesh")]


class Groups(BuildPage):
    name = "Furniture"

    def lines(self) -> list[Line]:
        mine = self.menu.furniture()
        return [self.to(name, lambda n=name: Furniture(self.menu, self.number, self, n)) for name, _ in GROUPS if mine.get(name)] \
            or [Line("Nothing here can be put up now")]


class Furniture(Choices):
    def __init__(self, menu, number, back, group: str) -> None:
        super().__init__(menu, number, back)
        self.group = group

    def title(self) -> str:
        return self.group

    def items(self) -> list[Item]:
        return self.menu.furniture().get(self.group, [])


class Backpack(Choices):
    name = "From your backpack"

    def items(self) -> list[Item]:
        keys = {key for _, key, _ in self.trade.bag.slots.values()}
        return [Item(k, own=True) for k in sorted(keys, key=lambda k: words(k).lower()) if self.menu.can_show(k)]


class Choice(BuildPage):
    """One thing: the row that puts it in front of the player, and what it takes."""

    def __init__(self, menu, number, back, item: Item) -> None:
        super().__init__(menu, number, back)
        self.item = item

    def title(self) -> str:
        return words(self.item.key)

    def lines(self) -> list[Line]:
        item, b, bag = self.item, self.menu.b, self.trade.bag
        from . import station_work                       # ALTA_STATION_WORK=blueprints
        if not item.own and (why := station_work.no_blueprint(item.key)):
            return station_work.locked_rows(why)
        out = [Line("Show it in front of me", act=lambda: self.menu.choose(item, self), chosen=True)]
        if item.own:
            return out + [Line("- It is in your backpack")]
        if not item.costs:
            return out + [Line("- It costs nothing")]
        logs = len(b.with_logs(item.costs)[1]) if item.house else 0
        for keys, count in item.costs:
            first = keys if isinstance(keys, str) else keys[0]
            more = "" if isinstance(keys, str) or len(keys) == 1 else " or alike"
            there = have(bag, keys) + (logs if "log" in ([keys] if isinstance(keys, str) else keys) else 0)
            out.append(Line(f"- {count:g} {name_of(first)}{more} (you have {there:g})", item=(first, count),
                            iconed=f"- {name_of(first)}{more} (you have {there:g})",
                            short=f"- {count:g} {name_of(first)}{more} " + ("(you have it)" if there >= count else "(you lack some)")))
        from . import home_more                          # ALTA_HOME=comfort: what it gives; the same rows without it
        return home_more.choice(item.key, build_more.choice(self, out))      # ALTA_BUILD_MORE=site; the same rows without it


class Down(BuildPage):
    name = "Take down, all of it comes back"

    def lines(self) -> list[Line]:
        from . import build_tools                        # ALTA_BUILD_TOOLS=area; no row without it
        b, out = self.menu.b, build_tools.down_rows(self)
        x, y = b.world.player.position[:2]
        near = sorted((math.dist((x, y), b.world.things[n].place[:2]), n, k) for n, k in b.placing.up.items() if n in b.world.things)
        for far, number, key in near:
            if far <= NEAR:
                out.append(Line(f"{words(key)}, {max(1, round(far / 100))} m", act=lambda n=number, k=key: self.menu.take(n, k), short=words(key)))
        return out or [Line("Nothing of yours stands near you")]


# --- the menu itself ----------------------------------------------------------------------------------------------
class Menu:
    """One for each building.Building. HOOK: ds/server.py asks `feed` for every input command, before the buttons (prompts.py)."""

    def __init__(self, b) -> None:
        self.b, self.trade, self.world = b, b.trade, b.world
        self.server = None
        self.shown: build_place.Preview | None = None
        self.item: Item | None = None
        self.page: BuildPage | None = None               # where the list was when the thing was chosen
        self.held: frozenset = KEYS                      # a key that is down at the join was not pressed for this
        self.swallow: frozenset = frozenset()            # it did something here: nobody else hears of it until it is up
        self.slot = None                                 # what was in the hands
        self.why = ""
        self.at: tuple | None = None                     # where U was pressed
        self.watched = None                              # the window our own watch is planned for
        self.pitch = self.yaw = 0.0
        self._doors, self._told = -1.0, False
        self._who, self._since = None, -math.inf         # the player of this join; when the thing came in front of them

    def window(self):
        return shop_window.current(self.trade)

    # -- what there is --
    def can_show(self, key: str) -> bool:
        """It can be put up, and the server knows a picture of it."""
        from . import placing
        if key not in data()["placed"] and key not in building.data()["placed"]:
            return False
        try:
            row = self.b.placing.row(key)
            from . import furnish                        # ALTA_FURNISH: a list announces nothing
            if furnish.listed(row):
                return True
            placing.picture(row)
            return True
        except Refused:
            return False

    def lands(self, kinds: set) -> list[Item]:
        out = []
        if "tent" not in kinds and self.can_show("building_tent"):
            from .crafting import recipes
            made = next((r for r in recipes().values() if r["item"] == "building_tent"), None)
            if made is not None:
                out.append(Item("building_tent", made["costs"], made=1.0))
        if "ranch" not in kinds:
            out.append(Item(building.RANCH))
        return out

    def furniture(self) -> dict[str, list[Item]]:
        out: dict[str, list[Item]] = {}
        for r in building.data()["furnish"].values():
            key = r["item"]
            if r.get("placeable") and r["count"] == 1 and key in inventory.ITEMS and self.can_show(key):
                group = next(name for name, pattern in GROUPS if re.search(pattern, key))
                out.setdefault(group, []).append(Item(key, r["costs"], made=1.0))
        for rows in out.values():
            rows.sort(key=lambda i: words(i.key).lower())
        return out

    # -- the list --
    def open(self, page: BuildPage | None = None, note: str = "") -> bool:
        window = self.window()
        page = page or Main(self)
        from .shops import REACH
        thing, here = self.world.things.get(page.number), self.world.player.position[:2]
        if thing is None or math.dist(here, thing.place[:2]) > REACH:
            page.number = 0                              # back from putting something up, far from the tent
        if not page.number:                              # nothing to stand beside: the window's own watch would close it
            if window._watching and self.watched is not window:
                self.world.at(self.world.clock + shop_window.WATCH, lambda: window.open or self.open(page, note))
                return True                              # its last look, for a window that was just shut, comes first
            window._watching = True
        self.at = tuple(self.world.player.position[:2])
        self._own_room(window)
        if not window.open and self._rows(window, page) < 1:             # a list without a row tells nothing (SEEN, run 232043)
            window._watching = window._watching and self.watched is window
            log.info("[BUILD MENU] not opened: the messages have no room for its rows")
            from . import red_message
            red_message.say(NO_ROOM)
            return False
        if not window.show_page(page):
            window._watching = window._watching and self.watched is window
            return False
        if note:
            window.note = note[:shop_window.NOTE_LETTERS]
            window.fill()
        if not page.number and self.watched is not window:
            self.watched = window
            self.world.at(self.world.clock + shop_window.WATCH, self._watch)
        return True

    @staticmethod
    def _rows(window, page) -> int:
        """How many rows it would have with `page`."""
        old, window.page = window.page, page
        try:
            return window._room()
        finally:
            window.page = old

    def _own_room(self, window) -> None:
        """The room for this menu's rows. The window goes out with the player's own data; with ALTA_WORLD_SHARE that has its room first in
        every message and the things of the world take turns in the rest (producer._fit), so what stands around takes no row away.
        Only while a page of this menu is shown: the shop, the boxes and the stations ask shop_window._room as they did."""
        if getattr(window, "_build_room", False):
            return
        window._build_room, room = True, window._room
        world = self.world

        def rows() -> int:
            if not isinstance(window.page, BuildPage) or world.room_bits is None or not world.producer.share:
                return room()
            names = (64, 2 * (48 + 8 * shop_window.NOTE_LETTERS)) if shop_window._pages() else (0, 0)       # as shop_window._room
            row = shop_window.ROW_ROOM + names[0] + (shop_window.PICTURE_ROOM if shop_window.pictures() else 0)
            return max(room(), int(world.room_bits - shop_window.FRAME_ROOM - names[1]) // row, 0)
        window._room = rows

    def _watch(self) -> None:
        """The window's own watch asks how far its thing is; a list that U opened has none, so: how far one has walked."""
        window = self.watched
        if window is None:
            return
        mine = window.open and isinstance(window.page, BuildPage) and not window.keeper
        if mine and window.here() and self.world.player is not None and self.at is not None \
                and math.dist(self.at, self.world.player.position[:2]) <= WALK:
            self.world.at(self.world.clock + shop_window.WATCH, self._watch)
            return
        self.watched = None
        window._watching = False
        if mine:
            window.hide()
        elif window.open:                                # a shop or a box meanwhile: its own watch goes on
            window._watching = True
            self.world.at(self.world.clock + shop_window.WATCH, window._watch)
        else:
            window._tell([])

    # -- choosing --
    def choose(self, item: Item, page: BuildPage | None = None) -> str:
        """A row was clicked: refuses what cannot be paid, else the window goes and the thing is shown."""
        if item.own:
            if have(self.trade.bag, item.key) < 1:
                raise Refused("it is not in your backpack any more")
        else:
            from . import station_work                   # ALTA_STATION_WORK=blueprints; nothing while off
            station_work.ask_blueprint(item.key)
        if not item.own and self._short(item):
            if isinstance(page, Choice):
                raise Refused("you lack some of these materials")
            raise Refused(f"you lack {missing(self._short(item)[:1])}")
        self._later(item, page)
        return ""

    def _later(self, item: Item, page) -> None:
        """After this input: the window fills itself once more when a row was clicked."""
        self.world.at(self.world.clock, lambda: self._begin(item, page))

    def _begin(self, item: Item, page) -> None:
        self.stop()
        panels = self.trade.panels
        window = self.window()
        if window.open:
            window.hide()
        elif panels is not None and getattr(panels, "open", None) is not None:
            panels._show(None)                           # the backpack the thing was clicked in
        self.item, self.page, self.why = item, page, ""
        kit, self._since = item.key in building.data()["kit"], self.world.clock
        from . import designs                            # ALTA_BUILD_TOOLS=designs; None without it
        self.shown = designs.preview(self, item) or build_place.Preview(self.b, item.key, self._put_up, again=kit)
        anim = getattr(self.server, "body_anim", None)
        if anim is not None and getattr(anim, "wanted", 0):
            self.slot = anim.wanted
            anim.select(0)                               # a gun in the hands would fire at the click that puts it up
        self._hint(HINT_KEYS)
        self._look()

    def _short(self, item: Item) -> list:
        """What the backpack lacks for it; logs that lie ready count for a house."""
        costs = self.b.with_logs(item.costs)[0] if item.house else item.costs
        return plan(self.trade.bag, costs)[1]

    # -- putting up --
    def _put_up(self, pose) -> str:
        """Everything is asked first, then it stands, then it is paid: nothing in between can fail."""
        item, placing = self.item, self.b.placing
        if item.house:
            return self.b.raise_house(item.key, pose)
        if item.own:
            rules = building.on("ALTA_LAND_CLAIM")
            if have(self.trade.bag, item.key) < 1:
                raise Refused("it is not in your backpack any more")
            said = placing.put_up(item.key, pose=pose._replace(rules=rules))
            placing._take_one(item.key)
            return said
        from . import station_work
        station_work.ask_blueprint(item.key)
        take, short = plan(self.trade.bag, item.costs)
        if short:
            raise Refused(f"you lack {missing(short)}")
        if item.key == "building_tent":
            from . import learning
            learning.refuse("tent")
        elif item.made and self.b.claim_at(*self.world.player.position[:2]) is None:
            raise Refused(self.b.off_claim("furnishing is done"))
        said = placing.put_up(item.key, paid=True, pose=pose)
        if take:
            take_out(self.trade.bag, take)
            self.trade.changed()
        if item.made:
            events.tell("craft", item=item.key, count=item.made)
        return said

    def confirm(self) -> str:
        """F. -> what the player reads; "" when it was refused (`why` says so)."""
        shown = self.shown
        try:
            self.trade.awake()
            said = shown.put()
        except Refused as ex:
            self.why = str(ex)
            self.trade.say(self.why[:1].upper() + self.why[1:] + ".")
            from . import red_message                    # ALTA_RED_MESSAGES: also a reason without a row in red_texts.py
            red_message.refused(ex)
            self._hint(HINT_NO)
            return ""
        self.why = ""
        log.info("[BUILD MENU] %s is put up at %s", self.item.key, shown.spot.at)
        self.trade.say(said)
        if shown.again and not self._short(self.item):
            shown.lift, shown.moved = 0, -math.inf
        else:
            self.stop()
        return said

    def take(self, number: int, key: str) -> str:
        """A row of "take down"."""
        if self.b.placing.up.get(number) != key or number not in self.world.things:
            raise Refused("it does not stand there any more")
        if key == building.RANCH:                        # READ, RequireNoBuildings; pieces of a house count as one here (OURS)
            claim = next((c for c in self.b.claims() if c.number == number), None)
            if claim and any(k in building.data()["buildings"] or k in building.data()["kit"] for _, k in self.b.on_claim(claim)):
                raise Refused("take down the buildings on it first")
        return self.b.placing.take(number)

    def stop(self) -> None:
        """Nothing is shown any more, and the hands have back what they held."""
        if self.shown is not None:
            self.shown.end()
            from . import banner_rules                   # ALTA_BANNER_RULES=keys
            banner_rules.gone(HINT_KEYS)
        self.shown = None
        anim = getattr(self.server, "body_anim", None)
        if self.slot and anim is not None and not getattr(anim, "wanted", 0):
            anim.select(self.slot)
        self.slot = None

    def from_bag(self, key: str) -> bool:
        """placing.from_bag: a right click in the backpack. -> True: it is shown, and taken when it is put up."""
        if not enabled() or not self.can_show(key) or self.server is None:
            return False
        self._later(Item(key, own=True), None)
        return True

    # -- the keys --
    def _hint(self, text: str) -> None:
        from . import hud_status, red_message
        if text == HINT_NO and red_message.just_said():  # ALTA_RED_MESSAGES: the reason itself stands there already, at a second
            return                                       # press of F too. As a small line this one would push the reason out for 8 s
        hud_status.hint(text)

    def _feet(self) -> tuple:
        gather = getattr(self.server, "gather", None)
        return tuple(gather.feet()) if gather is not None else tuple(self.world.player.position)

    def _look(self) -> None:
        try:
            self.shown.look(self._feet(), self.pitch, self.yaw)
        except Refused as ex:                            # no room for one more thing
            self.trade.say(str(ex))
            self.why = str(ex)
            self._hint(NO_ROOM if "no room" in self.why else HINT_NO)
            self.stop()

    def feed(self, server, buttons, pitch: float, yaw: float, in_window: bool, down: bool):
        """Every input command -> the buttons the other modules get. Never raises."""
        try:
            return self._feed(server, buttons, pitch, yaw, in_window, down)
        except Exception:  # noqa: BLE001 - the player's keys come first
            log.exception("[BUILD MENU] an input could not be read")
            self.stop()
            return buttons

    def _feed(self, server, buttons, pitch, yaw, in_window, down):
        self.server, self.pitch, self.yaw = server, pitch, yaw
        if self.world.player is not self._who:           # a new join in a kept world: what the old one planned is gone (kept.end_join)
            if self._who is not None:
                self.stop()
                self.held, self._told = KEYS, False
                if self.watched is not None:
                    self.watched._watching, self.watched = False, None
            self._who = self.world.player
        held = frozenset(buttons) & KEYS
        pressed, self.held = held - self.held, held
        self.swallow &= frozenset(buttons)
        if self.shown is not None and (down or self.shown.gone() or self.world.player is None):
            self.stop()
        if down or self.world.player is None:
            return buttons
        self._dress_doors()
        if in_window:
            if U in pressed and ranch_panel.is_open(server):     # ALTA_RANCH_PANEL: the game's ranch window
                ranch_panel.toggle(server)
            elif U in pressed and self.window().open and isinstance(self.window().page, BuildPage):
                self.window().hide()
            return buttons                               # a window has the mouse; what is shown waits
        if self.shown is not None:
            if self.world.clock - self._since >= CALM:   # the click on the row is no click for the thing
                self._keys(pressed)
            self.swallow |= pressed
            if self.shown is not None:
                self._look()
            return [k for k in buttons if k not in MINE]
        if U in pressed:
            ranch_panel.toggle(server) or self.open()
            self.swallow |= {U}
        elif F in pressed and (door := self.door()) is not None:
            self.swing(door)
            self.swallow |= {F}
        return [k for k in buttons if k not in self.swallow] if self.swallow else buttons

    def _keys(self, pressed) -> None:
        shown = self.shown
        if pressed & {F, LEFT}:
            self._look()
            if self.shown is not None:
                self.confirm()
        elif RIGHT in pressed:
            self.stop()
        elif U in pressed:                               # back to the list, and why the spot was refused
            page, why = self.page, self.why or (shown.spot.why if shown.spot else "")
            self.stop()
            self.open(page, why[:1].upper() + why[1:])
        elif pressed & {R, WHEEL}:
            shown.turn(1)
        elif BACK in pressed:
            shown.turn(-1)
        elif E in pressed:
            shown.raise_(1)
        elif Q in pressed:
            shown.raise_(-1)

    # -- doors --
    def doors(self) -> list[int]:
        """Every single door that stands: kit pieces, and those of a house."""
        out = [n for n, k in self.b.placing.up.items() if k == "kit_piece_door" or k == build_more.DOUBLE and n in self.world.things
               and getattr(self.world.things[n].entity, "is_door", 0)]
        return [n for n in out + [p for parts in self.b.parts.values() for p in parts
                                  if p in self.world.things and getattr(self.world.things[p].entity, "is_door", 0)] if n in self.world.things]

    def _dress_doors(self) -> None:
        """The button "F Open" of every door, once a second. The pieces of a house a save put back rise here, too."""
        if self.world.clock - self._doors < 1.0:
            return
        self._doors = self.world.clock
        self.b.tidy()
        if not self._told and self.shown is None and self.b.claim_at(*self.world.player.position[:2]) is not None:
            self._told = True                            # once a join, on one's own land
            self._hint(HINT_U)
        for number in self.doors():
            if prompts.shown(self.world, number) is None:
                prompts.show(self.world, number, "door")

    def door(self) -> int | None:
        """The door the player looks at, when F is for nothing else."""
        aim = prompts.aim(self.server) if self.server is not None else None
        doors = self.doors()
        if not doors:
            return None
        if aim is not None:
            aimed = aim.target(self.pitch, self.yaw)
            return aimed if aimed in doors else None
        x, y = self.world.player.position[:2]
        best = None
        for number in doors:
            thing = self.world.things[number]
            dx, dy = build_place.turned(0.0, 70.0, thing.entity.rotation[1] if thing.entity.rotation else 0.0)
            mx, my = thing.place[0] + dx, thing.place[1] + dy
            far = math.dist((x, y), (mx, my))
            off = (math.degrees(math.atan2(my - y, mx - x)) - self.yaw + 180) % 360 - 180
            if far <= DOOR_REACH and abs(off) <= 30 and (best is None or far < best[0]):
                best = (far, number)
        return best and best[1]

    def swing(self, number: int) -> str:
        """READ, DR_Door.txt: the door's zero point is its hinge, so turning it by a quarter opens it, away from the player."""
        from . import doors                              # ALTA_DOOR_BUILT: the game's rules for it (doors.py); None without
        if (said := doors.swing_built(self, number)) is not None:
            return said
        thing = self.world.things[number]
        entity, now = thing.entity, (thing.entity.rotation or (0.0, 0.0, 0.0))[1]
        shut = getattr(entity, "shut_yaw", None)
        if shut is None:
            dx, dy = (a - b for a, b in zip(self.world.player.position[:2], thing.place[:2]))
            side = build_place.turned(dx, dy, -now)[0]   # which side of the door the player is on
            entity.shut_yaw = now
            self.world.move_thing(number, thing.place, (now + (90.0 if side > 0 else -90.0)) % 360.0)
        else:
            self.world.move_thing(number, thing.place, shut)
            entity.shut_yaw = None
        opened = entity.shut_yaw is not None
        if prompts.shown(self.world, number) is not None:
            prompts.show(self.world, number, "door_open" if opened else "door")
        log.info("[BUILD MENU] the door %d is %s", number, "open" if opened else "shut")
        return "The door is open." if opened else "The door is shut."

    # -- /build --
    def command(self, word: str, rest: str) -> str | None:
        """The menu's words of /build; None: building.py's own."""
        if word == "menu":
            return "The build menu is open." if self.open() else "The build menu does not open here."
        if word == "door":
            door = self.door()
            if door is None:
                raise Refused("you look at no door")
            return self.swing(door)
        if word not in ("put", "turn", "up", "down", "stop"):
            return None
        if self.shown is None:
            raise Refused("nothing is shown: choose something in the build menu (U)")
        if word == "put":
            self._look()
            said = self.confirm() if self.shown is not None else ""
            if not said:
                raise Refused(self.why or "it cannot stand there")
            return said
        if word == "stop":
            self.stop()
            return "Nothing is shown any more."
        self.shown.turn(1) if word == "turn" else self.shown.raise_(1 if word == "up" else -1)
        self._look()
        return "Turned." if word == "turn" else "Moved."


# --- the hooks ----------------------------------------------------------------------------------------------------
def attach(b) -> Menu | None:
    """building.attach: the menu of this join; None without the switch."""
    if not enabled():
        return None
    shop_pages.also(thing=_at_thing)
    ghost.fresh(b.world)
    return Menu(b)


def _of(world) -> Menu | None:
    return getattr(getattr(getattr(world, "placing", None), "building", None), "menu", None)


def _at_thing(window, number: int):
    """F at the tent or the ranch post: the menu in place of the chat line."""
    menu = _of(window.world)
    key = window.trade.placing.up.get(number)
    if menu is None or not (key == building.RANCH or key in building.data()["claims_land"]):
        return None
    return Main(menu, number)


def for_panels(server, buttons):
    """HOOK: ds/server.py, panels.feed_input. U is this menu's: the game's ranch window, which has nothing in it (runs 160846, 162441),
    would open over the list. The same buttons without the switch."""
    return buttons if _of(getattr(server, "world", None)) is None else [k for k in buttons if k != U]


def feed_input(server, buttons, pitch: float, yaw: float, in_window: bool, down: bool):
    """HOOK: ds/server.py, before prompts.aim. -> the buttons for everybody else."""
    menu = _of(getattr(server, "world", None))
    return buttons if menu is None else menu.feed(server, buttons, pitch, yaw, in_window, down)
