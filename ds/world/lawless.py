"""Lawless land for one player: where it is, what lies there, who trades there (24 December 2026).

  ALTA_LAWLESS=1          on. Needs ALTA_OUTPOSTS=1 (the places of this world); ALTA_LOOT for the caches at strongholds, ALTA_TRADE for the
                          black market, ALTA_MAP_PLACES=1 for the marks on the map. Off without it: nothing is made or sent
  ALTA_LAWLESS_LOOKS=1    the game's own cache (mesh 5308), its lawless icon (8556) and the black market's own recipe. NEVER
                          SENT to a game, so off: a Medium Chest, the gunsmith's and the store's icon, an outpost's keeper
  ALTA_LAWLESS_RULES=bunker,satchel,chest,words     (1: all of them). Rules only, nothing new is sent. Off without it
      bunker   nobody is lawless at the Doomsday Bunker, the game's one dungeon (READ DR_Dungeons_POI, RootScript_Proxy5: "PvP is off"
               for the players inside). OURS: "inside" is within bunker.OUT of its entrance, as the fight is there and not below
      satchel  (lawless_marks.py) a satchel that is itself lawless falls with all that is in it, READ DR_DeathBox 54 to 59
      chest    (use_items.py) the Marauder's and the Waterlogged Chest roll as tier 4, their own tier (READ InTier), wherever they are opened
      words    (lawless_marks.py) what takes nothing lawless says it as the game does: "You can't place lawless items here"

READ in the game's files (project-status/swarm-findings/swarm9-2026-12-24/10-lawless.md says where):
  - 15 % of the land is lawless, dealt by the danger of a region with the weights 0, 20, 33, 33; never where the danger is 1.
    Which regions is dealt by the server from the world's number and stands in no file: here the dealing is OURS, the same
    in every run;
  - one becomes lawless 5 s after coming in and is it no longer 15 s after leaving; not at an outpost, not on one's own claim;
  - Contraband (pv_p_token) has no price in money. It IS the money of the black market, by the game's own prices;
  - it comes out of Contraband Caches (1 to 3, refilled after 900 s), stronghold chests in lawless land, 10 % of the people
    killed there, and jobs there: the game's tables ask for the stat PvP_Active, which stats() gives;
  - the black market stands at one place in lawless land, 250 m or more from the player when it comes, for 22 to 26 hours, is
    then away for 20 to 40 minutes and comes elsewhere. By night its keeper is gone, as every one but the wandering one;
  - who dies there loses the lawless things into the box of the dead (lost_gear.py), not those in a Smuggler's Satchel they wear. The satchel takes no
    Contraband (READ DCR_InventoryExpansion_PvP, DisallowedTypes).
OURS: without ALTA_LAWLESS_ITEMS only contraband counts as lawless, not everything picked up there (lawless_marks.py has the
game's rule); that the market's hours count only while the player is in.
The caches of strongholds are dealt by town_chests.py and more_chests.py, those of the event by lawless_events.py. There are none in the open.
NOT SENT, on purpose: that the player is lawless (script 397) and the sign for it on the HUD.

For others:  at(place)  active()  stats(place)  force(key, place, radius)  unforce(key)     all nothing without the switch"""
from __future__ import annotations

import logging
import math
import random
from collections import deque
from dataclasses import replace
from types import SimpleNamespace

from . import loot as loot_, map_places, shop_pages
from .. import switches

log = logging.getLogger("ds.lawless")

SWITCH, LOOKS, PART = "ALTA_LAWLESS", "ALTA_LAWLESS_LOOKS", "lawless"
RULES, RULE_WORDS = "ALTA_LAWLESS_RULES", ("bunker", "satchel", "chest", "words")
TOKEN, SATCHEL, CACHE, DRAWN_AS = "pv_p_token", "inventory_expansion_pv_p", "chest_pv_p", "chest_medium"
SHARE, WEIGHTS = 0.15, {1: 0.0, 2: 20.0, 3: 33.0, 4: 33.0}                   # READ
ENTER, LEAVE = 5.0, 15.0                                 # READ, seconds
OUTPOST = 5_000.0                                        # INFERRED: units round an outpost's middle that are never lawless
STAYS, AWAY, FAR_OFF = (79_200.0, 93_600.0), (1_200.0, 2_400.0), 25_000.0    # READ, seconds and units
KILLED = 1_200.0                                         # OURS: seconds until the market's keeper is back after a death
SHOW, HIDE, RETRY = 7_000.0, 8_500.0, 5.0                # OURS: when the market's keeper is in the game
STEP = 8                                                 # every so many cells of the map of regions one is looked at (64 m)
MARKED = 5                                               # OURS: rows of lawless things on the page
MARK_IDS = tuple(range(9800, 9820))
TEXTS = {"land": (19000, "Lawless land"), "market": (19001, "Black market")}
TEXT_FIRST, TEXT_LAST = 19000, 19099
ICONS = {"land": (5938, 8556), "market": (4819, 8556)}   # numbers of the game's own list: (icon of an outpost, never sent)

_now = None                                              # Lawless of the newest join


def _on(name: str) -> bool:
    return switches.on(name)


def on() -> bool:
    return _on(SWITCH)


def rule(word: str) -> bool:
    """One word of ALTA_LAWLESS_RULES. The chest's tier is asked without ALTA_LAWLESS too: it is no matter of the land."""
    said = {w.strip().lower() for w in switches.text(RULES).replace("+", ",").split(",")}
    return word in said or bool(said & {"1", "on", "yes", "true", "all"})


def now() -> "Lawless | None":
    return _now if _now is not None and on() else None


# --- what others ask ------------------------------------------------------------------------------------------------------
def at(place) -> bool:
    """This place is lawless land (or an event made it so)."""
    part = now()
    return part is not None and part.land_at(place[0], place[1]) and not part.safe(place[0], place[1])


def active() -> bool:
    """The PLAYER is lawless now: 5 s after coming in until 15 s after leaving."""
    part = now()
    return part is not None and part.active


def stats(place) -> dict:
    """For the dice of loot.roll: {"PvP_Active": 1.0} at a lawless place, else {}."""
    return {"PvP_Active": 1.0} if place is not None and at(place) else {}


def is_market(number: int) -> bool:
    """This thing of the world is the black market's keeper. INFERRED: he gives no jobs."""
    part = now()
    return part is not None and part.number is not None and part.number == number


def force(key: str, place, radius: float) -> None:
    """An event makes a place lawless until unforce(key), as the game does at a stronghold. It is not saved."""
    if now() is not None:
        _now.forced[key] = (float(place[0]), float(place[1]), float(radius))


def unforce(key: str) -> None:
    if _now is not None:
        _now.forced.pop(key, None)


def with_place(facts: dict, where=None) -> dict:
    """challenges.py: whether what happened, happened in lawless land. The same facts without the switch."""
    if now() is None or "pvp" in facts:
        return facts
    try:
        place = facts.get("place")
        if isinstance(place, str) or not place:          # a job tells its place by name: then where the player is (FOUND 24 Dec:
            place = where() if where is not None else None       # no job was counted for a challenge with ALTA_LAWLESS on)
    except Exception:  # noqa: BLE001 - nobody is in the world
        place = None
    return {**facts, "pvp": at(place)} if place else facts


def drawn(kind: str, row: dict) -> dict:
    """loot.py: the row of the box a box is drawn as."""
    if kind != CACHE or not on() or _on(LOOKS):
        return row
    return loot_.boxes().get(DRAWN_AS, row)


def _lost(server, place) -> list:
    """lost_gear.also_drops: what a death here takes besides the cash."""
    from . import lawless_marks                          # ALTA_LAWLESS_ITEMS: all that is marked, by the game's own rule
    mine = lawless_marks.lost(server)
    if mine is not None:
        return mine
    if not at(place):
        return []
    from . import lost_gear
    from .trade import take_out
    bag = getattr(server.world, "bag", None)
    if bag is None:
        return []

    def part(slot, entity, count):
        def take():
            if bag.slots.get(slot, (None,))[0] != entity or bag.slots[slot][2] != count:
                raise ValueError("the contraband is not there any more")
            take_out(bag, {slot: count})
            server.trade.changed()
        return lost_gear.Part(TOKEN, count, take)
    return [part(slot, entity, count) for slot, (entity, key, count) in sorted(bag.slots.items()) if key == TOKEN]


# --- the land -------------------------------------------------------------------------------------------------------------
class Region:
    def __init__(self, number: int, tier: int, cells: list) -> None:
        self.number, self.tier, self.cells = number, tier, cells
        mx, my = (sum(c[n] for c in cells) / len(cells) for n in (0, 1))
        self.middle = min(cells, key=lambda c: math.dist(c, (mx, my)))       # a place inside, also of a bent region


def _regions(known) -> tuple:
    """(what finds the region of a place, [Region]). The game's own 90 regions, or the server's areas in another world."""
    own = map_places.load_regions(known)
    source, grid = (own, own) if own is not None else (known.areas, known.areas)
    if source is None:
        return None, []
    cells: dict[int, list] = {}
    for row in range(STEP // 2, grid.height, STEP):
        for column in range(STEP // 2, grid.width, STEP):
            x, y = grid.x0 + (column + 0.5) * grid.cell, grid.y0 + (row + 0.5) * grid.cell
            number = source.at(x, y)
            if number in source.tiers:
                cells.setdefault(number, []).append((x, y))
    return source, [Region(n, source.tiers[n], rows) for n, rows in sorted(cells.items())]


def deal(regions: list, not_in: set, seed: str) -> list:
    """The lawless ones: drawn by weight until they are 15 % of the land."""
    rng, land = random.Random(f"{seed} lawless land"), sum(len(r.cells) for r in regions)
    pool, out = [r for r in regions if WEIGHTS.get(r.tier) and r.number not in not_in], []
    while pool and sum(len(r.cells) for r in out) < SHARE * land:
        one, = rng.choices(pool, [WEIGHTS[r.tier] for r in pool])
        pool.remove(one)
        out.append(one)
    return out


class Marks(map_places.MapPlaces):
    """The names on the map, in the form of an outpost's mark (1656, SEEN)."""

    def __init__(self, world, body: int) -> None:
        super().__init__(world, body, frozenset({"places"}), None)
        self._free = deque(MARK_IDS)

    def show(self, clock: float, wanted: dict) -> None:
        """`wanted`: {key: (what, place)}. One new mark in a look: its scripts take room in a message."""
        from . import map_cards
        self._clock = clock
        self._forget_texts()
        if "places" not in self.on or not self.here() or getattr(self.world, "producer", None) is None:
            return
        for key in [k for k, mark in self.marks.items() if wanted.get(k) != mark[1]]:
            self._remove(key)
        for key, (what, place) in wanted.items():
            if key in self.marks:
                continue
            number = next((n for n in self._free if n not in self.world.producer.entities), None)
            if number is None:
                return
            text, words = TEXTS[what]
            script, values = map_cards.card(what, text, ICONS[what][_on(LOOKS)])      # ALTA_MAP_CARDS. Off: an outpost's
            try:
                self._announce({text: words})
                if self._put(lambda: self._thing(number, script, lambda: self._drawn(script, values, map_places.LAYER_MARKS),
                                                 {text: words}, place), map_places.FIRST_BITS, "a mark of lawless land"):
                    self._free.remove(number)
                    self.marks[key] = (number, (what, place), None)
                    log.info("[LAWLESS] + mark %d: %s", number, words)
            except Exception as ex:  # noqa: BLE001 - the land without its marks is better than a step that fails for ever
                self.on = frozenset()
                log.warning("[LAWLESS] no marks on the map: %s: %s", type(ex).__name__, ex)
            return


class Lawless:
    """A manager of life.Life. `trader` is the black market: {"at", "yaw", "until": it stays, or None and "back": when it comes}."""

    def __init__(self, world, known) -> None:
        self.world, self.outposts, self.seed = world, known, str(known.seed)
        self.server = self.marks = None
        self.source, regions = _regions(known)
        starter, start = known.starter(), known.start
        never = {self.source.at(*p[:2]) for p in (start, starter.at if starter else start)} if self.source is not None else set()
        self.regions = {r.number: r for r in deal(regions, never, self.seed)}
        self.rng = random.Random(f"{self.seed} black market")
        self.active, self._since, self.found = False, None, []
        self.forced: dict[str, tuple] = {}
        self.trader: dict | None = None
        self.number: int | None = None                   # of the market's keeper while the game has him
        self.not_before, self.loaded, self.said = 0.0, False, False
        self._land = self._ground()

    # -- the ground --
    def _ground(self):
        from . import encounters, habitat, terrain, zones
        from .settled import wilds
        ground = wilds(terrain.land())
        if ground is None:
            log.warning("[LAWLESS] no heights of the ground: no black market")
            return None
        return SimpleNamespace(land=encounters.Land(ground, habitat.Marks.load(zones.DATA / "habitat_map.bin"), self.outposts.areas))

    def _spot(self, region: Region, rng: random.Random, fits=lambda x, y: True, tries: int = 60) -> tuple | None:
        """A place in this region where a man or a chest can stand, as encounters.py judges it."""
        from . import encounters
        if self._land is None:
            return None
        half = self.source.cell * STEP / 2
        for _ in range(tries):
            x, y = rng.choice(region.cells)
            x, y = x + rng.uniform(-half, half), y + rng.uniform(-half, half)
            if self.source.at(x, y) == region.number and not self.safe(x, y) and fits(x, y) and encounters.Camps._good(self._land, x, y):
                return x, y, self._land.land.ground(x, y)
        return None

    def name(self, region: Region) -> str:
        return self.outposts._area_name(*region.middle) or "the wild"

    def land_at(self, x: float, y: float) -> bool:
        return (self.source is not None and self.source.at(x, y) in self.regions) or self._forced(x, y)

    def _forced(self, x: float, y: float) -> bool:
        return any(math.dist((x, y), one[:2]) <= one[2] for one in self.forced.values())

    def safe(self, x: float, y: float) -> bool:
        """READ: not at an outpost, not on one's own claim (every claim here is the player's), not in the game's one dungeon."""
        if rule("bunker"):
            from . import bunker
            if bunker.inside(x, y):
                return True
        if any(p.what == "outpost" and math.dist(p.at[:2], (x, y)) <= OUTPOST for p in self.outposts.places):
            return True
        placing = getattr(getattr(self.server, "trade", None), "placing", None)
        building = getattr(placing, "building", None)
        return building is not None and building.claim_at(x, y) is not None

    # -- four times a second --
    def clock(self) -> float:
        return getattr(self.world, "life_clock", self.world.clock)

    def say(self, text: str) -> None:
        lines = getattr(getattr(getattr(self.server, "panels", None), "chat", None), "lines", None)
        if lines is not None:
            lines.append(text)

    def step(self, clock: float, x: float, y: float) -> None:
        self._border(clock, x, y)
        self._market(clock, x, y)
        self._on_the_map(clock)

    def _border(self, clock: float, x: float, y: float) -> None:
        land = self.land_at(x, y)
        here = self.source.at(x, y) if self.source is not None else None
        if here in self.regions and here not in self.found:
            self.found.append(here)
            log.info("[LAWLESS] region %d was found, %d of %d", here, len(self.found), len(self.regions))
        inside = land and not self.safe(x, y)
        if inside == self.active:
            self._since = None
            return
        if self._since is None:
            self._since = clock
            if inside:
                self.say("You are entering lawless land: contraband lies here, and who dies here loses it")
        elif clock - self._since >= (ENTER if inside else LEAVE):
            self.active, self._since = inside, None
            log.info("[LAWLESS] the player is %s", "lawless" if inside else "no longer lawless")
            if not inside:
                self.say("You have left lawless land")

    # -- the black market --
    def _market(self, clock: float, x: float, y: float) -> None:
        from . import habitat
        if getattr(self.server, "trade", None) is None or not self.regions or self._land is None:
            return
        one = self.trader
        if one is not None and one["until"] is not None and clock >= one["until"] and math.dist(one["at"][:2], (x, y)) > 10_000.0:
            self._hide()                                 # READ: it waits until nobody is within 100 m
            shops, spot = self.server.trade.shops, "@%d,%d" % (round(one["at"][0]), round(one["at"][1]))
            for who in [w for w in shops._saved if w.endswith(spot)]:
                del shops._saved[who]                    # nobody stands there again: his shelves go with him
            one = self.trader = {"at": None, "yaw": 0.0, "until": None, "back": clock + self.rng.uniform(*AWAY)}
            log.info("[LAWLESS] the black market has left")
        if one is None or (one["until"] is None and clock >= one["back"]):
            if clock < self.not_before:
                return
            region = self.rng.choice(sorted(self.regions.values(), key=lambda r: r.number))
            spot = self._spot(region, self.rng, lambda a, b: math.dist((a, b), (x, y)) >= FAR_OFF, 20)                 # READ: 20 tries
            if spot is None:
                self.not_before = clock + RETRY
                return
            one = self.trader = {"at": spot, "yaw": round(self.rng.uniform(-180.0, 180.0), 1), "until": clock + self.rng.uniform(*STAYS), "back": 0.0}
            log.info("[LAWLESS] the black market stands in region %d, at %.0f,%.0f", region.number, *spot[:2])
        if one["until"] is None:
            return
        if self.number is not None:
            thing = self.world.things.get(self.number)
            if thing is None or (thing.health is not None and thing.health <= 0):
                self._put_away()
                self.number, self.not_before = None, clock + KILLED
        far, night = math.dist(one["at"][:2], (x, y)), habitat.sky(habitat.now(self.world)).night
        if self.number is not None:
            if far > HIDE or night:
                self._hide()
            else:                                        # a new join has new shops
                self.server.trade.shops.kinds.setdefault(self.number, "black_market")
        elif far <= SHOW and not night and clock >= self.not_before:
            self._show(clock)

    def _show(self, clock: float) -> None:
        from . import people, spawns
        try:
            key = people.find("vendor_pvp" if _on(LOOKS) else "vendor_outpost", spawns.RECIPES)
            spawn, = spawns.parse_spawns(key + "+")
            self.number = self.world.add_thing(replace(spawn, location=tuple(self.trader["at"]), yaw=self.trader["yaw"])).number
        except Exception as ex:  # noqa: BLE001 - no room in the message, a missing data file: it is tried again
            self.not_before = clock + RETRY
            if not self.said:
                self.said = True
                log.warning("[LAWLESS] the black market's keeper cannot be there: %s: %s", type(ex).__name__, ex)
            return
        self.server.trade.shops.kinds[self.number] = "black_market"
        log.info("[LAWLESS] the black market's keeper is entity %d", self.number)

    def _put_away(self) -> None:
        """His shelves wait in shops.py under his place, as they come out of a file: bought out stays bought out."""
        shops, number = self.server.trade.shops, self.number
        who = shops._known(number)
        have = shops._stock.pop((number, "black_market"), None)
        if who is not None and have is not None:
            day, shelves = have
            shops._saved[who] = {"shop": "black_market", "stocks": {"black_market": (day, [
                [group["title"], [[r.key, r.left, dict(r.extras)] for r in rows]] for group, rows in shelves])}}
        shops.kinds.pop(number, None)

    def _hide(self) -> None:
        if self.number is not None:
            self._put_away()
            self.world.remove_thing(self.number)
            self.number = None

    # -- the map --
    def known_regions(self) -> list:
        """The lawless regions the player has been in."""
        return [n for n in dict.fromkeys((*self.found, *self.outposts.regions)) if n in self.regions]

    def _market_known(self) -> bool:
        """READ: only who has discovered the region sees it on the map."""
        one = self.trader
        return one is not None and one["until"] is not None and self.source.at(*one["at"][:2]) in self.known_regions()

    def _on_the_map(self, clock: float) -> None:
        if not map_places.steps() or not _on("ALTA_MAP"):
            return
        if self.marks is None:                           # the first look of a join: the body has its number now
            from . import producer
            for number in range(TEXT_FIRST, TEXT_LAST + 1):
                producer.ANNOUNCED.pop(number, None)     # what the join before had no time to take back
            self.marks = Marks(self.world, getattr(self.server, "body_entity_id", None) or 3)
            why = map_places.misfit("places")
            if why:
                self.marks.on = frozenset()
                log.warning("[LAWLESS] no marks on the map: %s", why)
        height = self._land.land.ground if self._land is not None else lambda x, y: 0.0
        wanted = {}
        if self._market_known():
            wanted["market"] = ("market", tuple(self.trader["at"]))
        for n in self.known_regions()[:len(MARK_IDS) - 1]:
            middle = self.regions[n].middle
            wanted[n] = ("land", (*middle, height(*middle)))
        self.marks.show(clock, wanted)

    # -- what the player asks --
    def nearest(self, x: float, y: float) -> Region | None:
        return min(self.regions.values(), key=lambda r: min(math.dist(c, (x, y)) for c in r.cells), default=None)

    def edge(self, region: Region, x: float, y: float) -> tuple:
        return min(region.cells, key=lambda c: math.dist(c, (x, y)))

    def contraband(self) -> float:
        from .trade import have
        bag = getattr(self.world, "bag", None)
        return have(bag, TOKEN) if bag is not None else 0

    def market_words(self, x: float, y: float) -> str:
        from .outposts import far, way
        one = self.trader
        if one is None or one["until"] is None:
            return "The black market is on its way"
        if not self._market_known():
            return "Black market: in lawless land you do not know"
        if math.dist((x, y), one["at"][:2]) < 1_000.0:
            return "The black market is here, by day"
        return f"Black market: {far((x, y), one['at'])} {way((x, y), one['at'])}, by day"

    def answer(self, x: float, y: float) -> str:
        """/lawless"""
        from .outposts import far, way
        if not self.regions:
            return "This world has no lawless land: its regions are not known."
        out = []
        if self.active:
            out.append("You are lawless: you are in lawless land, or left it a moment ago.")
        if not self.land_at(x, y):
            region = self.nearest(x, y)
            there = self.edge(region, x, y)
            out.append(f"The nearest lawless land: {self.name(region)}, danger {region.tier} of 4, {far((x, y), there)} to the {way((x, y), there)}.")
        elif self.safe(x, y):
            out.append("Lawless land lies around you, but here you are safe.")
        elif not self.active:
            out.append("You are in lawless land.")
        out.append(self.market_words(x, y) + ".")
        out.append(f"You carry {self.contraband():g} Contraband. Only the black market takes it.")
        from . import lawless_marks
        if (marks := lawless_marks.now()) is not None:
            words = marks.words()
            out.append("Lawless in your bags: " + ", ".join(f"{n:g} {name}" for name, n in words) + ". " + marks.way_out() if words
                       else "Nothing else you carry is lawless.")
        return "\n".join(out)

    # -- saving: all of it is the world's --
    def dump(self) -> dict:
        clock, one = self.clock(), self.trader
        out = {"seed": self.seed, "found": list(self.found), "market": None}
        if one is not None:
            left = lambda when: round(max(0.0, when - clock), 1)  # noqa: E731
            out["market"] = {"at": list(one["at"]) if one["at"] else None, "yaw": one["yaw"],
                             "stays": None if one["until"] is None else left(one["until"]), "back": left(one["back"])}
        return out

    def load(self, saved) -> None:
        if self.loaded or not isinstance(saved, dict) or saved.get("seed") != self.seed:
            return                                       # a kept world: what lives here is newer than what was written down
        clock, found = self.clock(), [int(n) for n in saved.get("found") or ()]
        one, trader = saved.get("market"), None
        if one:
            place = tuple(float(v) for v in one["at"]) if one.get("at") else None
            stays = one.get("stays")
            if stays is not None and (place is None or len(place) != 3 or not self.land_at(*place[:2])):
                raise ValueError("the black market does not stand in lawless land")
            trader = {"at": place, "yaw": float(one["yaw"]), "until": None if stays is None else clock + float(stays), "back": clock + float(one["back"])}
        self.found, self.trader = [n for n in found if n in self.regions], trader


# --- at a shopkeeper ------------------------------------------------------------------------------------------------------
class Told(shop_pages.Page):
    """Where lawless land is, seen from this shopkeeper: the texts stay the same while the player walks about."""

    def title(self) -> str:
        return "Lawless land"

    def lines(self) -> list:
        from .outposts import far, way
        part, place = now(), self.trade.world.things[self.number].place[:2]
        if part is None:
            return []
        out, region = [], part.nearest(*place)
        if region is not None:
            there = part.edge(region, *place)
            out.append(shop_pages.Line("It is lawless here" if part.source.at(*place) in part.regions
                                       else f"The nearest: {far(place, there)} {way(place, there)}, danger {region.tier}"))
        out += [shop_pages.Line(words) for words in (
            part.market_words(*place), "It takes Contraband, not money", "Look for strongholds there")]
        from . import lawless_marks
        if (marks := lawless_marks.now()) is None:
            return out + [shop_pages.Line("Who dies there loses Contraband")]
        rows = marks.words()
        out.append(shop_pages.Line("Who dies there loses what is lawless"))
        out += [shop_pages.Line(f"- {n:g} {name}"[:shop_pages.LETTERS]) for name, n in rows[:MARKED]]
        if len(rows) > MARKED:
            out.append(shop_pages.Line(f"- and {len(rows) - MARKED} more kinds"))
        return out + ([shop_pages.Line(marks.way_out())] if rows else [])

    def fixed(self) -> list:
        return [self.back("Back to the shop", None)]


def _at_keeper(window) -> list:
    if now() is None or not _now.regions:
        return []
    return [shop_pages.Line("Lawless land >", go=lambda: window.turn(Told(window, window.keeper)))]


# --- a join ---------------------------------------------------------------------------------------------------------------
def join(server) -> Lawless | None:
    """Called by progression.from_env at every join, after the outposts. A kept world keeps its lawless land. Never raises."""
    global _now
    _now = None
    if not on():
        return None
    try:
        _now = _join(server)
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[LAWLESS] there is no lawless land: %s: %s", type(ex).__name__, ex)
    return _now


def _join(server) -> Lawless | None:
    from . import lost_gear, progress_save
    world = server.world
    known, life = getattr(world, "outposts", None), getattr(world, "life", None)
    if known is None or life is None:
        log.warning("[LAWLESS] %s needs ALTA_OUTPOSTS=1", SWITCH)
        return None
    before = getattr(world, "lawless", None)
    if before is not None and before in life.managers and before.seed == str(known.seed):
        made = before
        made.outposts = known
    else:
        if before is not None and before in life.managers:
            life.managers.remove(before)
        made = world.lawless = Lawless(world, known)
        life.managers.append(made)
        world._numbers.update(MARK_IDS)                  # no thing of the world takes a mark's number
    made.server, made.marks, made.active, made._since = server, None, False, None
    made.forced.clear()                                  # an event that goes on says it again
    progress_save.keep(progress_save.world_register(server), PART, made.dump, made.load)
    made.loaded = True
    lost_gear.also_drops(_lost)
    shop_pages.also(keeper=_at_keeper)
    log.info("[LAWLESS] %d regions are lawless (%s)", len(made.regions), ", ".join(map(str, sorted(made.regions))))
    return made
