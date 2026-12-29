"""Where the outposts are, and finding them (23 December 2026). NOT SEEN in the game: tested offline only.

  ALTA_OUTPOSTS=1      on. Off without it: nothing here runs, and every byte to the game is as before.
With it the server knows the outposts of the world, says in the chat box when the player first comes to one ("Discovered ..."),
tells ds/world/events.py "discover" for outposts, areas and other points, keeps the list of what was found (state, restore), and
answers /outpost: where the nearest one is, how far and in which direction. Nothing new is sent to the game but chat lines.

WHERE THE PLACES COME FROM (data/outposts.json, made by emulator_out/swarm4/progression/make_outposts.py):
- The game's files hold 2,953 places where an outpost MAY stand (table DT_Outposts). Which of them become outposts is decided at
  each start from the world's number (ours: 622) by the game's own program; no file holds the result (READ: FUN_146422290, log line
  "Generating placements with seed 622"). The game that connects works it out by itself and draws the buildings there.
- "read": when somebody has read the real places from a running game (emulator_out/swarm2/npcs/tools/poi_peek.py fills
  data/poi_places.json, make_outposts.py takes them over), those are used, and they are where the game draws its buildings.
- "own": until then the server deals its own, from the same 2,953 places, by its own rule: the one nearest to the start first, the
  others at least a set distance apart, as many of each kind as the game placed for this seed (READ in a run's log: 38). They are
  good ground for an outpost, but the game's buildings will mostly stand elsewhere. /outpost says which of the two it is.
What is the game's own in both cases (READ, see the data file): the eight kinds and what stands in each, that only a general store
may stand where the danger is 1, the name forms ("{0} Mercantile"), that a place counts as found within 30 m, and that a new player
is shown the nearest outpost of danger 1 from the start. The danger of an area is this server's own dealing (zones.py).

The other team's modules hand out rewards and tiers; this one only counts and tells. No mark is put on the game's map: what that
needs is written in project-status/swarm-findings/progression-2026-12-23/outposts-and-discovery.md."""
from __future__ import annotations

import json
import logging
import math
import os
import random
from dataclasses import dataclass
from pathlib import Path

from . import events
from .. import switches

log = logging.getLogger("ds.outposts")

FILE = Path(__file__).resolve().parents[2] / "data" / "outposts.json"
METRE = 100.0
FOUND_WITHIN = 3000.0                                    # units from a point's edge, READ: DR_DiscoveryManager, Radius 30 x 100
MOST = 37                                                # outposts in a world, READ: OutpostMax of the world settings
APART = (300_000.0, 250_000.0, 200_000.0, 150_000.0, 100_000.0, 60_000.0, 30_000.0)   # own rule: the widest spacing that fits them all
WAYS = ("east", "south-east", "south", "south-west", "west", "north-west", "north", "north-east")   # yaw 0, 45, ... as commands.py
GENERAL = "Outpost_General"
HELLO_AFTER = 8.0                                        # seconds in the world before the first line about the nearest outpost
OFF = "outposts are switched off (start the server with ALTA_OUTPOSTS=1)"


def wanted() -> bool:
    """ALTA_OUTPOSTS, read each time it is asked."""
    return switches.on("ALTA_OUTPOSTS")


@dataclass(frozen=True)
class Place:
    """One outpost, or one other point that can be found."""
    key: str                 # stays the same from run to run: kind and place
    name: str
    what: str                # "outpost" or "poi"
    kind: str                # the game's name of its level: "Outpost_General", "Prison"
    shop: str                # "general store"; "" for a point that is no outpost
    tier: int                # the danger of the area it stands in, 1 to 4; 0 when that is not known
    at: tuple                # x, y, z
    yaw: float
    reach: float             # units from its middle within which it counts as found
    source: str              # "read" from a running game, or the server's "own"


def way(here, there) -> str:
    """"north-east": the direction from one place to another, in the words the game's compass uses."""
    return WAYS[round(math.degrees(math.atan2(there[1] - here[1], there[0] - here[0])) / 45.0) % 8]


def far(here, there) -> str:
    units = math.dist(here[:2], there[:2])
    return f"{units / METRE:.0f} m" if units < 100_000 else f"{units / 100_000:.1f} km"


def table(path=None) -> dict:
    """The data file; {} when it was never made."""
    try:
        return json.loads(Path(path or FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        log.warning("[OUTPOST] no %s: run emulator_out/swarm4/progression/make_outposts.py once", Path(path or FILE).name)
        return {}


class Outposts:
    """The outposts of one world and what the player has found of them. `areas` is zones.Zones or None; `start` the place the
    player first stood; `say(text)` puts a line in the chat box."""

    def __init__(self, data: dict, areas=None, start=None, seed="622", say=None) -> None:
        self.data, self.areas, self.seed = data or {}, areas, str(seed)
        self.start = tuple(float(v) for v in (start or (0.0, 0.0, 0.0)))[:3]
        self.say = say or (lambda text: None)
        self.kinds = self.data.get("kinds") or {}
        self.source = "read" if any((self.data.get("outposts") or {}).values()) and self._same_world() else "own"
        self.places: list[Place] = self._read() if self.source == "read" else self._own()
        self.by_key = {p.key: p for p in self.places}
        self.regions: list[int] = []                     # the game's own regions that are open on its map: map_places.py fills it
        self.found: dict[str, list] = {"outpost": [], "poi": [], "area": []}     # keys, and the numbers of the areas, in the order found
        self._said_hello = False
        self._since: float | None = None

    # -- which places --
    def _same_world(self) -> bool:
        """Places read from a running game belong to one world's number: for another one they are of no use."""
        seed = self.data.get("seed")
        if seed is None or str(seed) == self.seed:
            return True
        log.warning("[OUTPOST] the places in the file are of world %s, this one is %s: the server deals its own", seed, self.seed)
        return False

    def _tier(self, x: float, y: float) -> int:
        area = self.areas.at(x, y) if self.areas is not None else 0
        return self.areas.tiers.get(area, 0) if area else 0

    def _area_name(self, x: float, y: float) -> str:
        if self.areas is None or not self.areas.at(x, y):
            return ""
        return self.areas.name(x, y).split(",")[0]

    def _name(self, kind: str, x: float, y: float, rng: random.Random, taken: set) -> str:
        """A name of the game's own forms that needs the area's name only ("{0} Mercantile"): the shopkeeper's is not ours to give."""
        shop_type, area = (self.kinds.get(kind) or {}).get("type"), self._area_name(x, y)
        forms = sorted(n["form"] for n in self.data.get("names") or ()
                       if "{1}" not in n["form"] and (not n["types"] or shop_type in n["types"]) and ("{0}" not in n["form"] or area))
        rng.shuffle(forms)
        for form in forms + ["{0} Outpost" if area else "Outpost"]:
            name = form.replace("{0}", area).strip()
            if name not in taken:
                break
        else:
            name = f"{name} {sum(t.startswith(name) for t in taken) + 1}"
        taken.add(name)
        return name

    def _place(self, kind: str, row, rng, taken: set, source: str, what: str = "outpost") -> Place:
        x, y, z, yaw = (float(v) for v in row[:4])
        facts = self.kinds.get(kind) or {}
        reach = FOUND_WITHIN + float((facts.get("stands") or {}).get("reach") or 0.0)
        if what == "poi":
            from . import discovery                      # ALTA_DISCOVER: 30 m from the edge of the place (OURS: its farthest thing)
            reach += discovery.reach_more(kind)
        name = self._name(kind, x, y, rng, taken) if what == "outpost" else self._point_name(kind, x, y, taken)
        return Place(f"{kind}@{round(x)},{round(y)}", name, what, kind, facts.get("shop") or "", self._tier(x, y), (x, y, z), yaw,
                     reach, source)

    def _point_name(self, kind: str, x: float, y: float, taken: set) -> str:
        words = "".join(" " + c if c.isupper() and i and not kind[i - 1].isupper() else c for i, c in enumerate(kind)).replace("_", " ")
        area = self._area_name(x, y)
        from . import discovery                          # ALTA_DISCOVER=names: as the game calls it; two may be called the same
        own = discovery.point_name(self, kind, x, y)
        if own:
            taken.add(own)
            return own
        name = f"{words.strip()} of {area}" if area else words.strip()
        if name in taken:
            name = f"{name} {sum(t.startswith(name) for t in taken) + 1}"
        taken.add(name)
        return name

    def _read(self) -> list[Place]:
        """The places somebody read from a running game: outposts, and every other point that was read with them."""
        rng, taken, out = random.Random(f"{self.seed} outpost names"), set(), []
        for what, group in (("outpost", self.data.get("outposts") or {}), ("poi", self.data.get("points") or {})):
            for kind in sorted(group):
                out += [self._place(kind, row, rng, taken, "read", what) for row in group[kind]]
        return out

    def _counts(self) -> list[str]:
        """Which kinds this world has, and how many of each: as the game placed them for this seed when a run's log told it."""
        placed = (self.data.get("placed") or {})
        counts = placed.get("outposts") if str(placed.get("seed")) == self.seed else None
        if not counts:
            counts = {GENERAL: MOST} if GENERAL in self.kinds else {}
        return [kind for kind in sorted(counts) if kind in self.kinds for _ in range(int(counts[kind]))]

    def _own(self) -> list[Place]:
        """The server's own dealing from the game's candidate places: see the module's text."""
        rows = [tuple(row) for row in self.data.get("candidates") or ()]
        kinds = self._counts()
        if not rows or not kinds:
            return []
        rng = random.Random(f"{self.seed} outposts")
        easy = [row for row in rows if self._tier(row[0], row[1]) == 1] or rows
        first = min(easy, key=lambda row: math.dist(row[:2], self.start[:2]))
        rest = sorted(row for row in rows if row is not first)
        rng.shuffle(rest)
        for apart in APART:
            chosen = [first]
            for row in rest:
                if len(chosen) == len(kinds):
                    break
                if all(math.dist(row[:2], one[:2]) >= apart for one in chosen):
                    chosen.append(row)
            if len(chosen) == len(kinds):
                break
        # READ: only a general store has tier 1 in its list of tiers, so where the danger is 1 a general store stands.
        pool = list(kinds)
        rng.shuffle(pool)
        dealt: dict[int, str] = {}
        for index in sorted(range(len(chosen)), key=lambda i: (self._tier(*chosen[i][:2]) != 1, i)):
            tier = self._tier(*chosen[index][:2])
            # A kind whose list of tiers is empty in the game's data (the stables) is dealt anywhere but where the danger is 1:
            # what an empty list means to the game is UNKNOWN, and the rule above is the only one that was READ.
            fits = [k for k in pool if not tier or tier in (self.kinds[k].get("tiers") or ([] if tier == 1 else [tier]))]
            kind = (GENERAL if (index == 0 or (tier == 1 and not fits)) and GENERAL in pool else None) or (fits[0] if fits else pool[0])
            pool.remove(kind)
            dealt[index] = kind
        taken: set = set()
        return [self._place(dealt[i], chosen[i], rng, taken, "own") for i in range(len(chosen))]

    # -- asking --
    def outposts(self) -> list[Place]:
        return [p for p in self.places if p.what == "outpost"]

    def nearest(self, x: float, y: float, kind: str = "", found: bool | None = None) -> Place | None:
        """The outpost nearest to a place; `kind` is a word of its kind or shop ("general", "stables"); `found` True or False
        takes only those the player has, or has not, been to."""
        word = kind.strip().lower()
        rows = [p for p in self.outposts() if (not word or word in p.kind.lower() or word in p.shop)
                and (found is None or (p.key in self.found["outpost"]) == found)]
        return min(rows, key=lambda p: math.dist(p.at[:2], (x, y))) if rows else None

    def starter(self) -> Place | None:
        """READ (DR_PlayerBody states 146-151): the tier 1 outpost nearest to where the new player first stood."""
        rows = [p for p in self.outposts() if p.tier == 1] or self.outposts()
        return min(rows, key=lambda p: math.dist(p.at[:2], self.start[:2])) if rows else None

    def where(self, place: Place, x: float, y: float) -> str:
        danger = f", danger {place.tier} of 4" if place.tier else ""
        return f"{place.name} ({place.shop or 'a place'}{danger}), {far((x, y), place.at)} to the {way((x, y), place.at)}"

    # -- finding --
    def _discover(self, what: str, key, name: str, **facts) -> bool:
        if key in self.found[what]:
            return False
        self.found[what].append(key)
        log.info("[OUTPOST] found %s %s (%d of this kind so far)", what, name, len(self.found[what]))
        try:
            events.tell("discover", what=what, name=name, **facts)
        except TypeError:
            # events.tell(what, **facts) as it stands on 23 December cannot take a fact that is itself called "what" (its own
            # first parameter has that name). Until that line is `def tell(what, /, **facts)` the fact goes out as "sort".
            events.tell("discover", sort=what, name=name, **facts)
        return True

    def step(self, clock: float, x: float, y: float) -> None:
        """Four times a second (life.Life): what has the player come to?"""
        if self._since is None:
            self._since = clock
        for place in self.places:
            if place.key not in self.found[place.what] and math.dist(place.at[:2], (x, y)) <= place.reach:
                if self._discover(place.what, place.key, place.name, kind=place.kind, tier=place.tier, place=place.at):
                    if place.what == "outpost" and getattr(self.world, "trail", None) is not None:
                        self.world.trail.note_safe = True        # respawn.py: here one may wake up after dying
                    if self._banner(place.what, place.name):
                        continue
                    count = f"{len(self.found[place.what])} of {sum(p.what == place.what for p in self.places)}"
                    self.say(f"Discovered {place.name}: {place.shop}. Outposts found: {count}." if place.what == "outpost"
                             else f"Discovered {place.name}. Places found: {count}.")
        area = self.areas.at(x, y) if self.areas is not None else 0
        if area and area in self.areas.areas and area not in self.found["area"]:
            name, tier = self.areas.name(x, y), self.areas.tiers.get(area, 0)
            first = not self.found["area"]
            if self._discover("area", area, name, area=area, tier=tier) and not first and not self._border_speaks() \
                    and not self._banner("area", name):
                self.say(f"Discovered {name}. Areas found: {len(self.found['area'])} of {len(self.areas.areas)}.")
        if not self._said_hello and clock - self._since >= HELLO_AFTER:
            self._said_hello = True
            first = self.starter()
            if first is not None and first.key not in self.found["outpost"]:
                self.say(f"The nearest outpost: {self.where(first, x, y)}. /outpost says the way again.")

    world = None                                         # set by from_env: to see whether zones.py's border already names areas

    def _border_speaks(self) -> bool:
        life = getattr(self.world, "life", None)
        return any(type(m).__name__ == "Border" for m in getattr(life, "managers", ()))

    def _banner(self, what: str, name: str) -> bool:
        """ALTA_DISCOVER: the game's own banner says it, so the chat need not."""
        from . import discovery
        return discovery.shows(self.world, what, name)

    # -- the chat command --
    def answer(self, rest: str, x: float, y: float) -> str:
        """/outpost, /outpost list, /outpost <kind>."""
        word = rest.strip().lower()
        if not self.outposts():
            return "No outposts are known: data/outposts.json is missing or empty."
        if word in ("list", "found"):
            mine = [self.by_key[k] for k in self.found["outpost"] if k in self.by_key]
            lines = [f"Outposts found: {len(mine)} of {len(self.outposts())}. Areas found: {len(self.found['area'])}"
                     + (f" of {len(self.areas.areas)}" if self.areas is not None else "") + "."]
            lines += [self.where(p, x, y) for p in sorted(mine, key=lambda p: math.dist(p.at[:2], (x, y)))[:8]]
            return "\n".join(lines)
        if word in ("help", "?"):
            return "/outpost: the nearest one. /outpost new: the nearest you have not been to. /outpost list: those you found. " \
                   "/outpost stables (or general, gun, food, wood, mining, clothing, fishing): the nearest of that kind."
        place = self.nearest(x, y, found=False) if word == "new" else self.nearest(x, y, "" if word == "new" else word)
        if place is None:
            return "You have been to every outpost." if word == "new" else f"There is no outpost of the kind {word!r}. /outpost help lists the kinds."
        been = "you have been there" if place.key in self.found["outpost"] else "not found yet"
        own = "" if place.source == "read" else " (The server's own trading place: the game's buildings may stand elsewhere.)"
        return f"The nearest {word + ' ' if word and word != 'new' else ''}outpost: {self.where(place, x, y)}; {been}.{own}"

    # -- the shopkeepers --
    def keepers(self, count: int = 1, near=None) -> list:
        """[(recipe key of people.py, (x, y, z), yaw, the outpost)] of the shopkeepers of the `count` outposts nearest to `near`
        (the start, when left out), each at the spot the game's own list gives the shopkeeper of that kind of outpost. For the
        server's own outposts the height is None: there is no building, so they stand on the ground."""
        from . import people
        near = self.start if near is None else near
        out = []
        for place in sorted(self.outposts(), key=lambda p: math.dist(p.at[:2], near[:2]))[:max(0, count)]:
            for key, at, yaw in people.shopkeepers({place.kind: [[*place.at, place.yaw]]}):
                out.append((key, at if place.source == "read" else (at[0], at[1], None), yaw, place))
        return out

    def spawn_text(self, count: int = 1, near=None, home=None) -> str:
        """The same as text for ALTA_SPAWNS ("vendor_outpost+@dx,dy,dz,yaw|..."), counted from `home`, the player's start."""
        home = self.start if home is None else home
        return "|".join(f"{key}+@{at[0] - home[0]:.1f},{at[1] - home[1]:.1f},{0.0 if at[2] is None else at[2] - home[2]:.1f},{yaw:.1f}"
                        for key, at, yaw, _ in self.keepers(count, near))

    # -- saving --
    def state(self) -> dict:
        """What was found, as plain values (for persistence.py)."""
        return {"version": 1, "seed": self.seed, "source": self.source,
                "outposts": list(self.found["outpost"]), "points": list(self.found["poi"]), "areas": list(self.found["area"]),
                **({"regions": list(self.regions)} if self.regions else {})}

    def restore(self, saved: dict | None) -> None:
        """Takes back what state() gave. What belongs to another world, or names a place that is not there now, is left out;
        nothing is told to events.py and nothing is said: these were found before."""
        if not isinstance(saved, dict) or str(saved.get("seed", self.seed)) != self.seed:
            return
        same = saved.get("source", self.source) == self.source
        for what, name in (("outpost", "outposts"), ("poi", "points")):
            rows = saved.get(name) if same else ()
            self.found[what] = list(dict.fromkeys(k for k in (rows if isinstance(rows, list) else ()) if isinstance(k, str) and k in self.by_key))
        known, areas = self.areas.areas if self.areas is not None else {}, saved.get("areas")
        self.found["area"] = list(dict.fromkeys(a for a in (areas if isinstance(areas, list) else ()) if type(a) is int and a in known))
        self._said_hello = self._said_hello or bool(self.found["outpost"])
        rows = saved.get("regions") if same else ()
        self.regions = list(dict.fromkeys(r for r in (rows if isinstance(rows, list) else ()) if type(r) is int and 0 <= r < 255))


# --- for the server ----------------------------------------------------------------------
def make(start, say=None, seed=None, path=None) -> Outposts | None:
    """The outposts for a world whose player starts at `start`; None when the data file is missing."""
    from . import zones
    data = table(path)
    if not data:
        return None
    return Outposts(data, zones.Zones.load(start), start, seed or switches.text("ALTA_WORLD_SEED") or "622", say)


def from_env(world, chat=None) -> Outposts | None:
    """For ds/server.py, once for each join, after the things of the world are made: with ALTA_OUTPOSTS the outposts are known and
    looked after four times a second. Never raises; None without the switch, and then nothing was touched."""
    if not wanted():
        return None
    try:
        before = getattr(world, "outposts", None)
        if before is not None and getattr(world, "life", None) is not None and before in world.life.managers:
            world.life.managers.remove(before)           # or the same world would look, and tell, twice
        world.outposts = None                            # a second join in one run: the outposts of the game before are not this one's
        lines = getattr(chat, "lines", None)
        made = make(world.start or world.player.position, lines.append if lines is not None else None)
        if made is None:
            return None
        made.world = world
        if world.life is None:
            from .interest import SPARE_BITS
            from .life import Life
            world.life = Life(world, SPARE_BITS)
        world.life.managers.append(made)
        world.outposts = made
        from . import townsfolk                          # ALTA_TOWNSFOLK: shopkeepers and others stand there
        townsfolk.join(world, made)
        log.info("[OUTPOST] %d outposts (%s), %d other points; the nearest to the start: %s", len(made.outposts()),
                 "read from the game" if made.source == "read" else "the server's own", len(made.places) - len(made.outposts()),
                 made.where(made.starter(), *made.start[:2]) if made.starter() else "none")
        return made
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[OUTPOST] no outposts: %s: %s", type(ex).__name__, ex)
        return None


def of(world) -> Outposts | None:
    return getattr(world, "outposts", None)


def command(ds, rest: str = "") -> str:
    """The answer to /outpost, for ds/world/commands.py."""
    made = of(ds.world)
    if made is None:
        return OFF
    x, y = ds.world.player.position[:2]
    return made.answer(rest, x, y)


def with_shopkeepers(spawn_text: str, start, count: int = 1) -> str:
    """For ds/server.py, where it reads ALTA_SPAWNS: with ALTA_OUTPOSTS=1 and ALTA_OUTPOST_KEEPERS=<how many outposts> the
    shopkeepers of the nearest outposts are added to the text. Unchanged without both switches, and when anything is missing."""
    if not wanted():
        return spawn_text
    try:
        count = int(switches.text("ALTA_OUTPOST_KEEPERS").strip() or 0)
        made = make(start) if count > 0 else None
        more = made.spawn_text(count) if made is not None else ""
    except Exception as ex:  # noqa: BLE001 - the spawns the owner asked for come first
        log.warning("[OUTPOST] no shopkeepers at the outposts: %s: %s", type(ex).__name__, ex)
        return spawn_text
    if not more:
        return spawn_text
    return more if spawn_text.strip().lower() in ("", "0", "off", "no", "false", "none") else f"{spawn_text}|{more}"


def state(world) -> dict | None:
    """What was found in this world, for the saved file; None without ALTA_OUTPOSTS."""
    made = of(world)
    return made.state() if made is not None else None


def restore(world, saved: dict | None) -> None:
    made = of(world)
    if made is not None:
        made.restore(saved)
