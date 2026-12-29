"""More for the one who builds (ALTA_BUILD_MORE, a list of words, off without it; 1: all but "unlocks"). Needs ALTA_BUILD_MENU=1.

  undo      two rows of the build menu: "Take the last one down again" and "Put it back where it was" (READ: the game's build mode has
            both). Everything comes back, and is paid again. For this visit only: the game forgets it, too
  double    a double door is two leaves that open for themselves, also those of the Stables, the shed, the Workshop, the Stone House
  draft     F at the drafting table opens the build menu (READ: it is what the table is for)
  objects   the Lumber Mill has its saw mill, the Trading Post its sign (READ: the objects of their recipes)
  workshop  Workshop Ingenuity: with a Workshop on the ranch its furnaces, kilns and stamp mills are 20 % faster and burn 10 % less
            (READ DCR_Buff_WorkshopBuff, and the item type Industrial of those four)
  site      a house one cannot pay yet is marked as a building site; F at its pile puts in what one has, and gives it back
  left      a building that is taken down leaves what stood in it in one sack, "Leftovers" (READ DR_BuildingLeftoversBox)
  unlocks   five furnishings one wins with a challenge. NEW FORM: their meshes have no number and are announced (as ALTA_BUILD_MESHES
            does, which was never seen in the game). Not in "1"; say it by name, after a hidden run

NO NEW FORM but "unlocks": meshes on script 36 as every placed thing, rows of the list window, a button with a word of the game's own.
READ: leaves DR_DoorDouble (60 and 340 along the doorway, the right one mirrored and turned round, each with its own F);
Door01/02, their mirrored and their double meshes are numbers of the game's dictionary (MEASURED by their asset ids).
OURS: a site's house comes up whole when all is there (the game raises it piece by piece); the menu's two rows in place of the game's keys; five of the eleven furnishings (the other six are prefabs or have no mesh)."""
from __future__ import annotations

import logging
import math

from .. import switches
from . import building, build_place
from .trade import Refused, have, missing, name_of, plan, take_out

log = logging.getLogger("ds.build_more")

SWITCH = "ALTA_BUILD_MORE"
WORDS = ("undo", "double", "draft", "objects", "workshop", "site", "left", "unlocks")
KEPT = 20                                                # OURS: so many steps back
DOUBLE = "kit_piece_door_double"
LEAVES = {1891: (940, 1297), 8235: (1235, 7489)}         # double mesh -> its left leaf, its right one (the mirrored)
LEFT_AT, RIGHT_AT = 60.0, 340.0
MILL_HOUSE, MILL, POST_HOUSE = "building_lumbermill", "processing_station_saw_mill", "building_trading_post"
MILL_AT, SIGN, SIGN_AT = (209.9, 341.5, 38.5), 8745, (267.4828, 0.0, 380.2115)
INDUSTRIAL = ("processing_station_blast_furnace", "processing_station_industrial_furnace", "processing_station_kiln",
              "processing_station_stamp_mill", "processing_station_stamp_mill_double")       # the double one: INFERRED
FASTER, BURNS = 1.2, 0.9
PILE = 3752                                              # SM_Gameplay_Stockpile_A, a number of the game's dictionary (MEASURED by its asset id)
PILE_OUT = 300.0                                         # READ: StockpileOffset of most buildings, before the front
SITES_MOST = 3                                           # OURS
SAME = 25.0                                              # units: the same spot
# key -> (its challenge, the announced number, the mesh). READ data/challenges.json "unlocks"; the meshes all_DCR.txt
_PROPS = "/Game/Alta/Environments/"
UNLOCKS = {
    "prop_generic_mine_cart_a": ("CRI_Journal_Player_Eureka", 23700, _PROPS + "Props/Generic/SM_Generic_MineCart_A.SM_Generic_MineCart_A"),
    "prop_generic_sawmill_blade_a": ("CRI_Journal_Player_Woodcutter_3", 23701, _PROPS + "Props/Generic/SM_Generic_Sawmill_Blade_A.SM_Generic_Sawmill_Blade_A"),
    "prop_generic_sawmill_blade_a1": ("CRI_Journal_Player_Woodcutter_3", 23702, _PROPS + "Props/Generic/SM_Generic_Sawmill_Blade_A1.SM_Generic_Sawmill_Blade_A1"),
    "prop_tools_saw_a": ("CRI_Journal_Player_Woodcutter_3", 23703, _PROPS + "PropsReference/Generic/Tools/SM_Tools_Saw_A.SM_Tools_Saw_A"),
    "prop_tools_saw_b": ("CRI_Journal_Player_Woodcutter_3", 23704, _PROPS + "PropsReference/Generic/Tools/SM_Tools_Saw_B.SM_Tools_Saw_B"),
}


def on(word: str) -> bool:
    if not switches.on(SWITCH, other=True):
        return False
    said = switches.text(SWITCH).strip().lower()
    return word != "unlocks" if said in switches.ON_WORDS else word in {w.strip() for w in said.split(",")}


# --- double doors -----------------------------------------------------------------------------------------------------
def door_row(key: str, row: dict | None) -> dict | None:
    """HOOK building.kit_row: a double door stands as its left leaf; "shown": the picture while it is only shown."""
    return {**row, "mesh": LEAVES[row["mesh"]][0], "shown": row["mesh"]} if row and key == DOUBLE and row["mesh"] in LEAVES and on("double") else row


def shown_row(row: dict) -> dict:
    """HOOK build_place.Preview._bring."""
    return {**row, "mesh": row["shown"]} if "shown" in row else row


def home(thing) -> tuple:
    """HOOK local_world.pose, build_place.standing: where the piece's own zero point is. A double door's left leaf hangs 60 beside it."""
    return getattr(thing.entity, "home_place", None) or thing.place


def _along(at, yaw: float, far: float) -> tuple:
    dx, dy = build_place.turned(0.0, far, yaw)
    return round(at[0] + dx, 1), round(at[1] + dy, 1), at[2]


def _right_leaf(b, mesh: int, at, yaw: float, parts: list) -> bool:
    number = b._stand(LEAVES[mesh][1], _along(at, yaw, RIGHT_AT), yaw + 180.0)
    if number is None:
        return False
    b.world.things[number].entity.is_door = -1           # READ: the left one opens counter-clockwise, the right one does not
    parts.append(number)
    return True


def _doors(b) -> None:
    if not on("double"):
        return
    kit = building.data()["kit"].get(DOUBLE) or {}
    for number, key in list(b.placing.up.items()):
        thing = b.world.things.get(number)
        if thing is None or number not in b.parts:
            continue
        if key == DOUBLE and getattr(thing.entity, "home_place", None) is None and kit.get("mesh") in LEAVES:
            at, yaw = tuple(thing.place), build_place.yaw_of(thing)
            b.world.move_thing(number, _along(at, yaw, LEFT_AT), yaw)
            thing.entity.home_place, thing.entity.is_door = at, 1
            _right_leaf(b, kit["mesh"], at, yaw, b.parts[number])
        house = building.data()["buildings"].get(key) or {}
        if house.get("plan") and number not in b._leafed:
            b._leafed.add(number)
            origin, yaw = b.origin(key, thing)
            for p in building.data()["plans"][house["plan"]]["pieces"]:
                if p.get("kit") != DOUBLE or p.get("n") not in LEAVES or p is b.anchor(key):
                    continue
                at, turn = b._at(origin, yaw, p["at"]), yaw + p["yaw"]
                whole = next((n for n in b.parts[number] if n in b.world.things and math.dist(b.world.things[n].place, at) < 1.0
                              and abs((build_place.yaw_of(b.world.things[n]) - turn + 180) % 360 - 180) < 1.0), None)
                if whole is None:
                    continue
                left = b._stand(LEAVES[p["n"]][0], _along(at, turn, LEFT_AT), turn)
                if left is None:
                    continue                             # no room: it stays one closed door
                b.world.things[left].entity.is_door = 1
                b.parts[number].append(left)
                _right_leaf(b, p["n"], at, turn, b.parts[number])
                b.parts[number].remove(whole)
                b.world.remove_thing(whole)


# --- the things of the buildings ----------------------------------------------------------------------------------------
def mill_of(b, number: int) -> int | None:
    """The saw mill of this Lumber Mill; None: there is none."""
    thing = b.world.things.get(number)
    if thing is None or b.placing.up.get(number) != MILL_HOUSE:
        return None
    origin, yaw = b.origin(MILL_HOUSE, thing)
    at = b._at(origin, yaw, MILL_AT)
    there = [n for n, k in b.placing.up.items() if k == MILL and n in b.world.things and math.dist(b.world.things[n].place, at) < SAME]
    for more in there[1:]:                               # one that came late out of a save
        b.world.remove_thing(more)
        del b.placing.up[more]
    return there[0] if there else None


def house_of(b, number: int) -> int | None:
    """The Lumber Mill this saw mill belongs to."""
    if not on("objects") or b.placing.up.get(number) != MILL:
        return None
    return next((n for n, k in b.placing.up.items() if k == MILL_HOUSE and mill_of(b, n) == number), None)


def _its_upgrades(b, house: int) -> None:
    """The mill did not come through placing.put_up, where upgrades.py gives the next one of a kind the level of one taken down."""
    from . import upgrades
    ups, mill = upgrades.of(b.trade), mill_of(b, house)
    left = ups.spare.get(MILL) if ups is not None else None
    if left and mill is not None and not ups.level(mill):
        ups.levels[mill] = left.pop(left.index(max(left)))
        if not left:
            del ups.spare[MILL]


def _objects(b) -> None:
    if not on("objects"):
        return
    from . import loot, placing
    for number, key in list(b.placing.up.items()):
        if number not in b.parts or number not in b.world.things:
            continue
        origin, yaw = b.origin(key, b.world.things[number]) if key in (MILL_HOUSE, POST_HOUSE) else (None, 0.0)
        if key == MILL_HOUSE and number != b._going and mill_of(b, number) is None:
            try:
                spawn = loot._spawn(loot.BAG_CARRIER, placing.picture(b.placing.row(MILL)), b._at(origin, yaw, MILL_AT), round(yaw % 360.0, 1))
                b.placing.up[b.world.add_thing(spawn).number] = MILL
                _its_upgrades(b, number)
            except (Refused, ValueError) as ex:
                log.info("[BUILD] the Lumber Mill has no saw mill now: %s", ex)
        elif key == POST_HOUSE and number not in b._signed:
            sign = b._stand(SIGN, b._at(origin, yaw, SIGN_AT), yaw)
            if sign is not None:
                b._signed.add(number)
                b.parts[number].append(sign)


# --- Workshop Ingenuity ----------------------------------------------------------------------------------------------------
def ingenuity(world, number) -> bool:
    """This station stands on a claim with a Workshop, and is one of the industrial ones."""
    placing = getattr(world, "placing", None)
    b = getattr(placing, "building", None)
    if b is None or not on("workshop") or placing.up.get(number) not in INDUSTRIAL or number not in world.things:
        return False
    claim = b.claim_at(*world.things[number].place[:2])
    return claim is not None and any(key == "building_workshop" for _, key in b.on_claim(claim))


def speed(trade, job, seconds: float) -> float:
    """HOOK upgrades.piece, upgrades.left: the same number without the switch."""
    if not on("workshop"):
        return seconds
    from .crafting import REACH, recipes
    placing, world = trade.placing, trade.world
    by, here = recipes().get(job.recipe, {}).get("by", ()), world.player.position[:2]
    near = [(math.dist(here, world.things[n].place[:2]), n) for n, key in placing.up.items()
            if n in world.things and key in INDUSTRIAL and (placing.row(key).get("station") in by)]
    far, number = min(near, default=(math.inf, 0))
    if far > REACH or not ingenuity(world, number):
        return seconds
    from . import upgrades
    ups = upgrades.of(trade)                             # READ DR_Component_CraftingManager 12: what makes it faster is ADDED
    others = 1.0 + (ups.total(number, "speed") if ups is not None else 0.0)
    return seconds * others / (others + FASTER - 1.0)


def _hook_fuel(server) -> None:
    from . import stations
    made = stations._kept.get("stations") if hasattr(stations, "_kept") else None
    if made is None or getattr(made, "_ingenuity", False) or not hasattr(made, "take_fuel"):
        return
    made._ingenuity, take_fuel = True, made.take_fuel

    def less(number: int, seconds: float, faster: float = 0.0):
        if made.fire(number) is None or not ingenuity(made.world, number):
            return take_fuel(number, seconds, faster)
        took = take_fuel(number, seconds * BURNS, faster)        # it burns for so much less, and the piece takes as long as before
        return None if took is None else took / BURNS
    made.take_fuel = less


# --- building sites ----------------------------------------------------------------------------------------------------------
class Site:
    def __init__(self, key: str, pose, place, turn: float, given: dict | None = None) -> None:
        self.key, self.pose, self.place, self.turn, self.given = key, pose, tuple(place), turn, dict(given or {})
        self.number: int | None = None


class Sites:
    """The piles that stand, by the number of their thing."""

    def __init__(self, b) -> None:
        self.b, self.world, self.trade = b, b.world, b.trade
        self.sites: list[Site] = []

    def at(self, number) -> Site | None:
        return next((s for s in self.sites if s.number is not None and s.number == number and number in self.world.things), None)

    def numbers(self) -> dict:
        return {s.number: s for s in self.sites if s.number in self.world.things}

    def _bring(self, site: Site) -> None:
        from . import loot, prompts
        spawn = loot._spawn(loot.BAG_CARRIER, loot.placed(PILE), site.place, round(site.turn % 360.0, 1))
        site.number = self.world.add_thing(spawn).number
        self.b.ghosts.add(site.number)                   # it stands in nobody's way
        if prompts.on():
            prompts.KINDS.setdefault("site", prompts.Kind((prompts.GAME, "DR_Stockpile_Base.InteractPrompt"), 0.0,
                                                          (prompts.CONTENT, "DR_Stockpile_Base.Name"), dot=(0.0, 0.0, 60.0)))
            prompts.show(self.world, site.number, "site")

    def look(self) -> None:
        """One that has no thing (no room at the join) gets it as soon as there is room."""
        for site in self.sites:
            if site.number not in self.world.things:
                self.b.ghosts.discard(site.number)
                try:
                    self._bring(site)
                except (Refused, ValueError) as ex:
                    site.number = None
                    log.info("[BUILD] a building site is not shown: %s", ex)

    def _where(self, key: str, pose) -> tuple:
        first = self.b.anchor(key)
        yaw = pose.yaw - first["yaw"]
        dx, dy = build_place.turned(*first["at"][:2], yaw)
        origin = (pose.at[0] - dx, pose.at[1] - dy, pose.at[2] - first["at"][2])
        x0, y0, x1, y1 = building.data()["plans"][building.data()["buildings"][key]["plan"]]["box"]
        here = self.world.player.position                # before the side the player stands at: READ it is before the front
        spots = [self.b._at(origin, yaw, at) for at in ((x1 + 150.0, (y0 + y1) / 2, 0.0), (x0 - 150.0, (y0 + y1) / 2, 0.0),
                                                       ((x0 + x1) / 2, y1 + 150.0, 0.0), ((x0 + x1) / 2, y0 - 150.0, 0.0))]
        spot = min(spots, key=lambda s: math.dist(s[:2], here[:2]))
        return (*spot[:2], round(self.b.placing._ground(*spot[:2]), 1)), yaw

    def begin(self, key: str, pose) -> str:
        if len(self.sites) >= SITES_MOST:
            raise Refused(f"{SITES_MOST} building sites are open: finish one or give it up")
        if any(s.key == key for s in self.sites):
            raise Refused("you have a building site for that already")
        b = self.b
        b.placing.spot(b.placing.row(key), key=key, pose=pose)       # the rules of the house itself
        place, turn = self._where(key, pose)
        site = Site(key, pose, place, turn)
        try:
            self._bring(site)
        except ValueError as ex:
            raise Refused(str(ex)) from None
        self.sites.append(site)
        log.info("[BUILD] a building site for %s, entity %d", key, site.number)
        from . import red_message
        red_message.say("F at the pile puts your materials in")
        return f"The place for {name_of(key)} is marked. Bring the materials to the pile and press F."

    def rows(self, site: Site) -> list[tuple]:
        """[(what counts, how many it takes, how many are in)]"""
        out, given = [], dict(site.given)
        for keys, n in self.b.cost(site.key, True):
            there = 0.0
            for key in [keys] if isinstance(keys, str) else keys:
                take = min(n - there, given.get(key, 0.0))
                if take > 0:
                    given[key] -= take
                    there += take
            out.append((keys, n, there))
        return out

    def lacks(self, site: Site) -> list:
        return [[keys, n - there] for keys, n, there in self.rows(site) if n - there > 1e-9]

    def give(self, site: Site) -> str:
        """Everything of it that the player has with them, and logs that lie near."""
        self.trade.awake()
        self._reach(site)
        bag, put = self.trade.bag, 0.0
        rest, logs = self.b.with_logs(self.lacks(site))
        for piece in logs:
            self.b.placing.timber.logs.remove(piece)
            self.b.placing.timber.hide(piece)
        if logs:
            site.given["log"] = site.given.get("log", 0.0) + len(logs)
            put += len(logs)
        for keys, n in rest:
            for key in [keys] if isinstance(keys, str) else keys:
                count = min(n, math.floor(have(bag, key)))
                if count <= 0:
                    continue
                take, short = plan(bag, [[key, count]])
                if short:
                    continue
                take_out(bag, take)
                site.given[key] = site.given.get(key, 0.0) + count
                n, put = n - count, put + count
        if put:
            self.trade.changed()
        if self.lacks(site):
            if not put:
                raise Refused("you have nothing with you that is still needed")
            return f"{put:g} pieces are in. It still needs {missing(self.lacks(site)[:3])}."
        return self.finish(site)

    def finish(self, site: Site) -> str:
        if self.lacks(site):
            raise Refused(f"it still needs {missing(self.lacks(site)[:2])}")
        said = self.b.placing.put_up(site.key, paid=True, pose=site.pose._replace(far=6_000.0))      # refused: all stays in the pile
        self._end(site)
        return said

    def stop(self, site: Site) -> str:
        self._reach(site)
        back = dict(site.given)
        self._end(site)
        said = self.trade.hand_over(back) if back else ""
        return "The building site is given up." + (f" {said}" if said else "")

    def _reach(self, site: Site) -> None:
        if site not in self.sites or site.number not in self.world.things:
            raise Refused("the building site is not there any more")
        if math.dist(self.world.player.position[:2], site.place[:2]) > 500.0:
            raise Refused("go to the pile first")

    def _end(self, site: Site) -> None:
        self.sites.remove(site)
        self.b.ghosts.discard(site.number)
        self.world.remove_thing(site.number)

    # saved with the world
    def dump(self) -> list:
        return [{"key": s.key, "at": list(s.pose.at), "yaw": s.pose.yaw, "place": list(s.place), "turn": s.turn, "given": dict(s.given)}
                for s in self.sites]

    def load(self, saved) -> None:
        if not isinstance(saved, list):
            raise ValueError("no building sites")
        if self.sites:
            return                                       # a kept world: they stand
        from .placing import Pose
        for r in saved:
            at, place = tuple(float(v) for v in r["at"]), tuple(float(v) for v in r["place"])
            if len(at) != 3 or len(place) != 3 or r["key"] not in self.b._buildable():
                raise ValueError("a building site that cannot be read")
            self.sites.append(Site(r["key"], Pose(at, float(r["yaw"])), place, float(r["turn"]),
                                   {str(k): float(n) for k, n in (r.get("given") or {}).items() if float(n) > 0}))


# --- the pages ------------------------------------------------------------------------------------------------------------------
def _pages():
    """The classes, made when the window is there (build_menu.py imports this module's neighbours)."""
    from .build_menu import BuildPage, Item, words
    from .shop_pages import Line

    class SitePage(BuildPage):
        hint = "Right click: do it"

        def __init__(self, window, number: int, sites: Sites) -> None:
            super().__init__(sites.b.menu, number)
            self.window, self.sites = window, sites

        def title(self) -> str:
            site = self.sites.at(self.number)
            return f"Building site: {words(site.key)}" if site is not None else "Building site"

        def _do(self, act) -> str:
            """The site may be over with it: then the window goes, after this click."""
            said = act()
            if self.sites.at(self.number) is None:
                window, page = self.window, self
                window.world.at(window.world.clock + 1.0, lambda: window.hide() if window.open and window.page is page else None)
            return said

        def lines(self) -> list:
            sites, site = self.sites, self.sites.at(self.number)
            if site is None:
                return [Line("It is done")]
            ready = not sites.lacks(site)
            out = [Line("Raise it now", act=lambda: self._do(lambda: sites.finish(site))) if ready else Line("Put in what I have", act=lambda: self._do(lambda: sites.give(site)))]
            for keys, n, there in sites.rows(site):
                first = keys if isinstance(keys, str) else keys[0]
                more = "" if isinstance(keys, str) or len(keys) == 1 else " or alike"
                out.append(Line(f"- {name_of(first)}{more}: {there:g} of {n:g}", short=f"- {name_of(first)}{more}" + (": all there" if there >= n else "")))
            return out

        def fixed(self) -> list:
            site = self.sites.at(self.number)
            return [Line("Give it up, all comes back", act=lambda: self._do(lambda: self.sites.stop(site)))] if site is not None else []

    class Won(BuildPage):
        name = "Won by challenges"

        def lines(self) -> list:
            menu, out = self.menu, []
            from . import build_menu
            for key, (challenge, _number, _path) in UNLOCKS.items():
                if unlocked(challenge):
                    item = Item(key, building.data()["furnish"][key]["costs"], made=1.0)
                    out.append(Line(words(key), act=lambda i=item: menu.choose(i, self),
                                    pick=lambda i=item: self.window.turn(build_menu.Choice(menu, self.number, self, i))))
                else:
                    out.append(Line(f"- {words(key)}: {_challenge_title(challenge)}"[:44]))
            return out
    return SitePage, Won


def rows(page) -> list:
    """HOOK build_menu.Main.lines: before "Take something down"."""
    from .shop_pages import Line
    menu, out = page.menu, []
    more = getattr(menu, "more", None)
    if more is None:
        return out
    if on("unlocks") and menu.b.claim_at(*menu.world.player.position[:2]) is not None:
        out.append(page.to("Won by challenges", lambda: _pages()[1](menu, page.number, page)))
    if on("undo"):
        from .build_menu import words
        last, back = more.last(), more.undone[-1] if more.undone else None
        if last is not None:
            out.append(Line(f"Take down again: {words(last[1])}"[:44], act=more.undo, short="Take the last one down again"))
        if back is not None:
            out.append(Line(f"Put back: {words(back[0].key)}"[:44], act=more.redo, short="Put it back where it was"))
    return out


def choice(page, out: list) -> list:
    """HOOK build_menu.Choice.lines: a house may also be begun without all its materials."""
    more = getattr(page.menu, "more", None)
    if more is None or more.sites is None or not page.item.house or not on("site"):
        return out
    from .build_menu import Item
    from .shop_pages import Line
    item = Item(page.item.key, page.item.costs, house=True)
    item.site = True
    return [out[0], Line("Mark a building site, bring it bit by bit", act=lambda: page.menu._later(item, page) or ""), *out[1:]]


# --- taking back what one did ------------------------------------------------------------------------------------------------------
class More:
    """What this module keeps for one build menu."""

    def __init__(self, menu) -> None:
        self.menu, self.world, self.done, self.undone = menu, menu.world, [], []
        self.sites = Sites(menu.b)

    def last(self) -> tuple | None:
        """(number, key, item, pose) of the newest that still stands."""
        up = self.menu.b.placing.up
        while self.done and (up.get(self.done[-1][0]) != self.done[-1][1] or self.done[-1][0] not in self.world.things):
            self.done.pop()
        return self.done[-1] if self.done else None

    def noted(self, before: set, item, pose) -> None:
        up = self.menu.b.placing.up
        new = [n for n in up if n not in before and up[n] == item.key]
        if len(new) == 1:
            self.done = [*self.done, (new[0], item.key, item, pose)][-KEPT:]
            self.undone = []

    def undo(self) -> str:
        last = self.last()
        if last is None:
            raise Refused("there is nothing to take down again")
        number, key, item, pose = last
        said = self.menu.take(number, key)               # refused (something is in it): it stays the last one
        self.done.pop()
        self.undone = [*self.undone, (item, pose)][-KEPT:]
        return said

    def redo(self) -> str:
        if not self.undone:
            raise Refused("there is nothing to put back")
        item, pose = self.undone[-1]
        menu, rest = self.menu, self.undone[:-1]
        was, menu.item = menu.item, item
        try:
            menu.trade.awake()
            said = menu._put_up(pose._replace(far=6_000.0))
        finally:
            menu.item = was
        self.undone = rest
        return said


# --- leftovers -------------------------------------------------------------------------------------------------------------------------
def _inside(b, number: int, key: str) -> list[int]:
    """What stands in this building: no claim, no building, no kit piece."""
    thing, data = b.world.things.get(number), building.data()
    house = data["buildings"].get(key) or {}
    if thing is None or not house.get("plan"):
        return []
    (ox, oy, oz), yaw = b.origin(key, thing)
    x0, y0, x1, y1 = data["plans"][house["plan"]]["box"]
    out = []
    for n, k in b.placing.up.items():
        there = b.world.things.get(n)
        if n == number or there is None or k in data["buildings"] or k in data["kit"] or k == building.RANCH or k in data["claims_land"]:
            continue
        u, v = build_place.turned(there.place[0] - ox, there.place[1] - oy, -yaw)
        if x0 <= u <= x1 and y0 <= v <= y1 and house_of(b, n) != number:
            out.append(n)
    return out


def collected(trade, do) -> dict:
    """What `do()` would have put into the backpack. trade.hand_over is this one's for the time."""
    pile: dict = {}

    def into(items: dict, keep: bool = False) -> str:
        for item, n in items.items():
            pile[item] = pile.get(item, 0) + n
        return ""
    own = trade.__dict__.get("hand_over")
    trade.hand_over = into
    try:
        do()
    finally:
        if own is None:
            del trade.hand_over
        else:
            trade.hand_over = own
    return pile


def _hook_placing(b) -> None:
    placing = b.placing
    if getattr(placing, "_more_hooked", False):
        return
    placing._more_hooked = True
    near, greeting, use, take = placing.near, placing.greeting, placing.use, placing.take

    def sites():
        more = getattr(b.menu, "more", None)
        return more.sites if more is not None and on("site") else None

    def _near():
        found, mine = near(), sites()
        piles = mine.numbers() if mine is not None else {}
        if piles:
            pile = placing.trade.in_front(piles, 350.0)
            here = b.world.player.position[:2]
            if pile is not None and (found is None or math.dist(here, b.world.things[pile].place[:2]) <= math.dist(here, b.world.things[found].place[:2])):
                return pile
        return found

    def _greeting(number: int) -> str:
        site = sites() and sites().at(number)
        return f"Building site for {name_of(site.key)}: F puts materials in" if site else greeting(number)

    def _use(number: int) -> str:
        site = sites() and sites().at(number)
        if site:
            from . import shop_pages
            if not shop_pages.enabled():
                return sites().give(site)
            return "It still needs " + missing(sites().lacks(site)) + "." if sites().lacks(site) else "All of it is there."
        if on("draft") and placing.up.get(number) in building.data().get("drafting", ()):
            return "The drafting table: /build tells what you can build here."
        return use(number)

    def _take(number: int) -> str:
        mine = sites()
        if mine is not None and mine.at(number):
            return mine.stop(mine.at(number))
        key = placing.up.get(number)
        if house_of(b, number) is not None:
            raise Refused("it belongs to the Lumber Mill: take that down first")
        if key == building.RANCH and mine is not None and mine.sites:
            raise Refused("give up the building site first")
        mill = mill_of(b, number) if key == MILL_HOUSE and on("objects") else None
        inside = _inside(b, number, key) if on("left") else []
        origin = b.origin(key, b.world.things[number])[0] if inside else None
        b._going = number                                # tidy() brings this one no new saw mill now
        try:
            if mill is not None:
                collected(placing.trade, lambda: take(mill))      # what is in it: refused, and the house stands. It came with the house
            said, pile = take(number), {}
        finally:
            b._going = None
            b._more_done = None                          # refused after the mill was gone: it gets a new one
            b.tidy()
        for n in inside:
            try:
                for item, count in collected(placing.trade, lambda n=n: take(n)).items():
                    pile[item] = pile.get(item, 0) + count
            except Refused as ex:                        # something is in it: it stays, as it is
                log.info("[BUILD] %s stays where it stood: %s", placing.up.get(n), ex)
        if pile:
            said += _leftovers(placing.trade, pile, origin)
        return said
    placing.near, placing.greeting, placing.use, placing.take = _near, _greeting, _use, _take


def _leftovers(trade, pile: dict, at) -> str:
    try:
        ground = trade.placing._ground(*at[:2])
        number = trade.loot.drop(pile, (round(at[0], 1), round(at[1], 1), round(ground, 1)), 0.0, "Leftovers")
        from . import build_tools                        # ALTA_BUILD_TOOLS=mark
        build_tools.dropped(trade, number)
        from . import red_message
        red_message.say("What stood in it lies in a sack there")
        return " What stood in it lies there in a sack."
    except Exception as ex:  # noqa: BLE001 - no room for a sack, no loot: into the backpack, so nothing is lost
        log.info("[BUILD] no sack for the leftovers: %s", ex)
        more = trade.hand_over(pile)
        return " You have what stood in it." + (f" {more}" if more else "")


# --- furnishings won by challenges -----------------------------------------------------------------------------------------------------
def unlocked(challenge: str) -> bool:
    from . import challenges
    return challenges.current is not None and challenge in challenges.current.done


def _challenge_title(challenge: str) -> str:
    from . import challenges
    row = challenges.current.challenges.get(challenge) if challenges.current is not None else None
    return row.title if row is not None else "a challenge"


def prepare(data: dict) -> None:
    """HOOK building.data: their rows; nothing without the word."""
    if not on("unlocks"):
        return
    for key, (_challenge, number, path) in UNLOCKS.items():
        if key in data.get("furnish", {}):
            data["placed"][key] = {"base": "item", "mesh": number, "named": path, "wall": "saw" in key}
            data["asks"][key] = {"claim": True}


def announce(row: dict) -> None:
    """HOOK placing.picture: the game is told the mesh of this number before a thing shows it."""
    if "named" in row and on("unlocks"):
        from . import producer
        asset = producer.ds_asset_id(row["named"])
        if producer.ANNOUNCED.setdefault(row["mesh"], asset) != asset:
            raise Refused("the server cannot show that one yet")


def _hook_back(placing) -> None:
    if getattr(placing, "_won_hooked", False):
        return
    placing._won_hooked, gives_back = True, placing.gives_back

    def back(key: str) -> dict:
        if key in UNLOCKS and on("unlocks"):
            return {item: n for item, n in building.data()["furnish"][key]["costs"]}
        return gives_back(key)
    placing.gives_back = back


# --- the hooks -----------------------------------------------------------------------------------------------------------------------------
def _hook_building(b) -> None:
    if getattr(b, "_more_hooked", False):
        return
    b._more_hooked, b._leafed, b._signed, b._going, tidy = True, set(), set(), None, b.tidy

    def more_tidy() -> None:
        before = b._seen
        tidy()
        if b._seen is before and getattr(b, "_more_done", None) is b._seen:
            return
        try:
            for known in (b._leafed, b._signed):
                known.intersection_update(b.parts)
            _doors(b)
            _objects(b)
        except Exception as ex:  # noqa: BLE001 - what stands comes first
            log.warning("[BUILD] leaves or objects are left out: %s: %s", type(ex).__name__, ex)
        b._more_done = b._seen
    b.tidy = more_tidy


def _hook_menu(menu) -> None:
    if menu is None or getattr(menu, "more", None) is not None:
        return
    menu.more = more = More(menu)
    put_up, command = menu._put_up, menu.command

    def _put_up(pose) -> str:
        item = menu.item
        if getattr(item, "site", False):
            return more.sites.begin(item.key, pose)
        before = set(menu.b.placing.up)
        said = put_up(pose)
        more.noted(before, item, pose)
        return said

    def _command(word: str, rest: str) -> str | None:
        if on("undo") and word in ("undo", "redo"):
            return more.undo() if word == "undo" else more.redo()
        return command(word, rest)
    menu._put_up, menu.command = _put_up, _command


def _at_thing(window, number: int):
    placing = window.trade.placing
    b = placing.building
    more = getattr(getattr(b, "menu", None), "more", None)
    if more is None:
        return None
    if on("site") and more.sites.at(number) is not None:
        return _pages()[0](window, number, more.sites)
    if on("draft") and placing.up.get(number) in building.data().get("drafting", ()):
        from .build_menu import Main
        return Main(b.menu, number)
    return None


def joined(server) -> None:
    """HOOK: ds/server.py, by name, after tent, permission and ranch, whose hooks it goes round."""
    placing = getattr(getattr(server, "trade", None), "placing", None)
    b = getattr(placing, "building", None)
    if b is None or not switches.on(SWITCH, other=True):
        return
    from . import progress_save, shop_pages
    _hook_building(b)
    _hook_placing(b)
    _hook_back(placing)
    _hook_menu(b.menu)
    _hook_fuel(server)
    if _at_thing not in shop_pages.THINGS:
        shop_pages.THINGS.insert(0, _at_thing)
    b._more_done = None
    b.tidy()
    if b.menu is not None and on("site"):
        sites = b.menu.more.sites
        progress_save.keep(progress_save.world_register(server), "build_sites", sites.dump, sites.load)
        sites.look()
        world, game = b.world, b.world.things

        def again() -> None:
            if world.things is game and b.menu.more.sites is sites and getattr(server, "world", None) is world and server._sites_join is mark:
                sites.look()
                world.at(world.clock + 5.0, again)
        mark = server._sites_join = object()
        world.at(world.clock + 5.0, again)
