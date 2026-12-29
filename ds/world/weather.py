"""The weather: every region of the map has its own, from the game's own tables (swarm 9, worker 9, 24 December 2026).

  ALTA_WEATHER=1          the server has weather: /weather tells it, rain and snow bring the fish that bite only then. Off without it
  ALTA_WEATHER_SEED=622   the same weather in every run (tests). Without it every new world has its own
  ALTA_WEATHER_SEND=1     the game is told, so that its sky shows it. Needs ALTA_WEATHER. SEEN 24 December 2026, run 173505

How the game does it, READ in emulator_out/swarm4/game-side/reader/out/ (DR_ClimateRegion.txt, DR_WorldClimate.txt, all_STUI.txt) and
in its files Singletons/AltaClimateRegions and World/ACD_AltaCalifornia (emulator_out/swarm9/worker9/make_weather.py):
  - the map is a picture of 56 regions (data/area_map.bin, the one zones.py uses: all 4,194,304 cells the same). Each region is a thing
    of its own with script 593 DR_ClimateRegion, made by the server; the client does not predict it;
  - a region takes the table of its own or its parent's; 13 tables, 25 kinds, 8 of them rain or snow (data/weather.json);
  - a kind lasts as long as it says (10 to 15 or 15 to 20 minutes), then the table is rolled again; the new one comes in over 20 s;
  - when the part of the day changes (day, evening, night, morning) half of the regions roll again after 1 to 3 seconds, if
    their weather is more than half over;
  - the sea is region 0, which has no table: no weather is ever picked there.
NOT KNOWN: seven entries of the table "Klamath" carry a modifier for the night, by which their COUNT changes, not their chance. What a
count other than 1 does to a table that gives one weather was not read: it is left out. The wiki's chances leave it out too.
OURS: who fishes at the shore has the weather of the shore (the sea has none); nothing changes while nobody asks, and a gap of more
than GAP seconds starts anew.

    weather.current(world, (x, y))   -> Now or None (off, or the sea)          weather.wet(world, (x, y)) -> True in rain or snow

What is sent (Sky, below): for each region near the player one thing with script 593 as Remote. MEASURED (data/script_state.json):
16 branch bits, 9 variables. INFERRED: which state has which bit (the sum is 16 if the Configure states have none of their own; the
two are not in the reader's native_types.json). READ: which variables state 11 "Configure Climate
Region" takes. Bits 0 ("there is a region") and 1 (the first of "Implement in"; bit 2 is a further one and would crash the game). State
11 has no bit: it runs while bit 5 is not set. All 25 kinds and their 25 skies are in the game's dictionary.
The list NativeSpawnPayload (variable 2) has the region's own row, record 204 (SEEN: the game's log of run 173505 gives that number to
STU_ClimateRegionSpawnPayload), with an empty name: state 2, a name for the authors' debugging, reads it.
SEEN in that run, by /weather and /time: clear, rain, fog, thunderstorm, evening, night; no crash, no mismatch in the log. Bit 3 ("Implement Out") is not set. That nothing
needs it is INFERRED: only fishing, the console and the automation were found asking for a region, all on the server's side."""
from __future__ import annotations

import json
import logging
import math
import os
import random
from collections import deque
from pathlib import Path
from typing import NamedTuple

from .. import switches

log = logging.getLogger("ds.weather")

FILE = Path(__file__).resolve().parents[2] / "data" / "weather.json"
SWITCH, SEED_SWITCH, SEND_SWITCH = "ALTA_WEATHER", "ALTA_WEATHER_SEED", "ALTA_WEATHER_SEND"
LERP = 20.0                                              # READ: WeatherLerpTime, seconds
REROLL, REROLL_WAIT = 0.5, (1.0, 3.0)                    # READ: action 35, state 16
GAP = 6 * 3600.0                                         # OURS
LOOK = 1.0                                               # OURS: seconds between two looks while somebody is in
NEARBY = 20_000.0                                        # OURS: /weather rain changes the regions that far around, as the game's command does
ON = ("1", "on", "yes", "true")
# what one may write -> the kinds it can mean, the best first; besides them every kind by its own name. OURS. An area gives the first one
# that is in its own table, for no table has them all: snow is for six mountains, dust for the Mojave, the start's coast has no storm
FINE = ("Clear", "Partly_Cloudy", "Partly_Cloudy_Alpine")
WORDS = {"rain": ("Rainy", "Light_Rain", "Light_Fog_Light_Rain", "Foggy_Rain"), "drizzle": ("Light_Rain", "Light_Fog_Light_Rain"),
         "storm": ("Thunderstorm", "Blizzard", "Duststorm"), "thunder": ("Thunderstorm",), "snow": ("Snowy", "Light_Snow", "Blizzard"),
         "fog": ("Foggy", "Foggy_Alpine", "Light_Fog_OldForest"), "clouds": ("Cloudy", "Cloudy_Alpine", "Cloudy_Light_Fog"),
         "clear": FINE, "sun": FINE, "sunny": FINE, "dust": ("Dusty", "Light_Dust"), "sandstorm": ("Duststorm",)}
ANYWAY = "anyway"                                        # /weather snow anyway: also where the game never has it
_data: dict | None = None
_warned: set = set()


def enabled() -> bool:
    return switches.on(SWITCH)


def sending() -> bool:
    return enabled() and switches.on(SEND_SWITCH)


def _once(key, text: str, *args) -> None:
    if key not in _warned:
        _warned.add(key)
        log.warning(text, *args)


def data() -> dict:
    global _data
    if _data is None:
        _data = json.loads(FILE.read_text(encoding="utf-8"))
    return _data


def name_of(kind: str) -> str:
    return kind.replace("_", " ")


def kinds_of(words: str) -> tuple:
    """"rain" -> the kinds that are rain, "light rain", "Foggy_Alpine" -> that kind alone; (): there is none of that name."""
    word = "_".join(words.lower().split())
    return WORDS.get(word) or tuple(k for k in data()["kinds"] if k.lower() == word)


def kind_in(region: int, kinds) -> str | None:
    """The first of the kinds that this region's own table has."""
    has = {row[0] for row in data()["tables"][data()["regions"][str(region)]["table"]]}
    return next((k for k in kinds if k in has), None)


class Now(NamedTuple):
    kind: str                                            # a key of data()["kinds"]
    name: str                                            # "Light Rain"
    wet: bool                                            # rain or snow (READ: the kind's Precipitation)
    region: int                                          # the region's number: zones.Zones.at, the game's own
    place: str                                           # its name in the game's files
    left: float                                          # seconds until the next one


class Region:
    """The weather of one region. `n` counts what was rolled: with the seed it says what comes next, also after a restart."""
    __slots__ = ("kind", "before", "since", "until", "lasts", "n", "again")

    def __init__(self) -> None:
        self.kind, self.before, self.since, self.until, self.lasts, self.n, self.again = "", "", 0.0, 0.0, 0.0, 0, None


class Weather:
    """The weather of the whole map. `phase()` gives the part of the day (daynight.sun_phase)."""

    def __init__(self, picture, seed: str, clock: float = 0.0, phase=lambda: 0) -> None:
        self.picture, self.seed, self.phase = picture, str(seed), phase      # picture: zones.Zones, or anything with at(x, y)
        self.clock, self.part = float(clock), phase()
        self.regions = {int(n): Region() for n in data()["regions"]}
        for n in self.regions:
            self._roll(n, self.clock)

    # -- the rules --
    def _dice(self, n: int) -> random.Random:
        return random.Random(f"{self.seed}/{n}/{self.regions[n].n}")

    def _roll(self, n: int, at: float) -> None:
        rows = data()["tables"][data()["regions"][str(n)]["table"]]
        dice = self._dice(n)
        self._begin(n, dice.choices([r[0] for r in rows], [r[1] for r in rows])[0], at, dice)

    def _begin(self, n: int, kind: str, at: float, dice: random.Random) -> None:
        low, high = data()["kinds"][kind]["minutes"]
        r = self.regions[n]
        r.before, r.kind, r.since, r.again, r.n = r.kind, kind, at, None, r.n + 1
        r.lasts = max(LERP, dice.uniform(low, high) * 60.0)      # READ: the wait begins together with the 20 s
        r.until = at + r.lasts

    def advance(self, clock: float) -> None:
        """Everything that happened until now, in each region in its order."""
        if clock <= self.clock:
            return
        gap, self.clock, part = clock - self.clock, clock, self.phase()
        turned, self.part = part != self.part, part
        for n, r in self.regions.items():
            if gap > GAP:
                self._roll(n, clock)
                continue
            while True:
                due = r.until
                if r.again is not None and r.again < due:
                    due = r.again
                if due > clock:
                    break
                if due == r.again and r.until - due > r.lasts / 2:       # READ action 33: less than half is over: it stays
                    r.again = None
                    continue
                self._roll(n, due)
            if turned:
                dice = random.Random(f"{self.seed}/{n}/{r.n}/{part}/{int(clock)}")
                if dice.random() < REROLL:
                    r.again = clock + dice.uniform(*REROLL_WAIT)

    # -- the questions --
    def at(self, x: float, y: float) -> Now | None:
        n = self.picture.at(x, y)
        return self.of(n) if n in self.regions else None

    def of(self, n: int) -> Now:
        r = self.regions[n]
        return Now(r.kind, name_of(r.kind), bool(data()["kinds"][r.kind]["wet"]), n, data()["regions"][str(n)]["name"],
                   max(0.0, r.until - self.clock))

    def around(self, x: float, y: float, rings=(5_000.0, 12_000.0, NEARBY, 40_000.0, 70_000.0)) -> list[int]:
        """The regions round a place: the one it lies in, then the others, the nearest first."""
        out = [self.picture.at(x, y)]
        for far in rings:
            for step in range(16):
                way = step * math.pi / 8
                out.append(self.picture.at(x + far * math.cos(way), y + far * math.sin(way)))
        return [n for n in dict.fromkeys(out) if n in self.regions]

    def nearest(self, x: float, y: float, kinds) -> tuple | None:
        """(region, (x, y)) of the nearest area that can have one of the kinds; the place is a little inside of it."""
        for ring in range(1, 121):
            for step in range(48):
                way = step * math.pi / 24
                there = [(x + far * math.cos(way), y + far * math.sin(way)) for far in (ring * 10_000.0, ring * 10_000.0 + 8_000.0)]
                n = self.picture.at(*there[0])
                if n in self.regions and kind_in(n, kinds) and self.picture.at(*there[1]) == n:
                    return n, there[1]
        return None

    # -- what somebody asks for --
    def set(self, kind: str | None, regions) -> None:
        """This kind now, for as long as the kind lasts; None: what the table gives next."""
        for n in regions:
            if kind is None:
                self._roll(n, self.clock)
            else:
                self._begin(n, kind, self.clock, self._dice(n))

    # -- for the save (READ state 28: the game saves each region's weather and how much of it is over) --
    def dump(self) -> dict:
        return {"version": 1, "seed": self.seed, "regions": {
            str(n): [r.kind, round(r.lasts, 1), round(max(0.0, r.until - self.clock), 1), r.n] for n, r in self.regions.items()}}

    def load(self, saved) -> None:
        rows = {}
        for n, row in saved["regions"].items():
            kind, lasts, left, count = str(row[0]), float(row[1]), float(row[2]), int(row[3])
            if kind not in data()["kinds"] or not 0.0 <= left <= lasts <= 7200.0 or count < 0:
                raise ValueError(f"no weather: {row}")
            rows[int(n)] = (kind, lasts, left, count)
        if not switches.text(SEED_SWITCH).strip():
            self.seed = str(saved.get("seed", self.seed))
        for n, (kind, lasts, left, count) in rows.items():
            if n in self.regions:
                r = self.regions[n]
                r.kind, r.before, r.again, r.lasts, r.n = kind, "", None, lasts, count
                r.until = self.clock + left
                r.since = r.until - lasts


# --- the world's weather ----------------------------------------------------------------------------------------------------------------
def of(world) -> Weather | None:
    """The weather of this world, brought up to now; None without ALTA_WEATHER or without its files. Made at the first question
    (Simulation.new_world forgets it)."""
    if not enabled():
        return None
    mine = getattr(world, "weather", None)
    if mine is None:
        from . import daynight, habitat, zones
        try:
            data()
        except (OSError, ValueError) as ex:
            _once("data", "[WEATHER] no %s (%s): no weather. Make it with emulator_out/swarm9/worker9/make_weather.py", FILE.name,
                  type(ex).__name__)
            return None
        picture = zones.Zones.load((0.0, 0.0))
        if picture is None:
            return None
        seed = switches.text(SEED_SWITCH).strip() or str(random.SystemRandom().randrange(1 << 32))
        mine = world.weather = Weather(picture, seed, world.clock,
                                       lambda: daynight.sun_phase(daynight.hour_of(habitat.now(world))[0]))
    mine.advance(world.clock)
    return mine


def current(world, position) -> Now | None:
    """What the weather is at a place (x, y[, z]); None in the sea and without ALTA_WEATHER."""
    mine = of(world)
    return mine.at(*position[:2]) if mine is not None and position is not None else None


def wet(world, position, or_else=None) -> bool:
    """Rain or snow there. `or_else`: another place that counts when this one lies in the sea."""
    now = current(world, position) or (current(world, or_else) if or_else is not None else None)
    return now is not None and now.wet


def before_spawns(server, world_parts) -> None:
    """world_save.py: the weather is the world's part "weather"."""
    from . import progress_save
    if of(server.world) is not None:
        progress_save.keep(world_parts, "weather", lambda: of(server.world).dump(), lambda saved: of(server.world).load(saved))


# --- a join -----------------------------------------------------------------------------------------------------------------------------
def joined(server) -> None:
    """At every join, after the fishing was made (server._join_windows)."""
    server.sky = None
    if of(server.world) is None:
        return
    world, fishing = server.world, getattr(server, "fishing", None)
    if fishing is not None:                              # READ: the game asks for the weather where the bobber lies
        fishing.wet = lambda: wet(world, fishing.cast.at if fishing.cast is not None else fishing.position(), fishing.position())
    if sending():
        why = misfit()
        if why:
            _once("misfit", "[WEATHER] the sky is not sent: %s", why)
        else:
            server.sky = Sky(world)
    here = _here(world)
    if here is not None:
        log.info("[WEATHER] %s in %s%s", here.name, here.place, "" if server.sky else " (the game is not told)")
    things, told = world.things, [here and here[:4]]
    mine = server.weather_join = object()                # a kept world has the same things in the next join

    def look() -> None:
        if world.things is not things or server.weather_join is not mine:        # that join is over
            return
        world.at(world.clock + LOOK, look)
        if world.player is None:
            return
        now = _here(world)
        if (now and now[:4]) != told[0]:
            told[0] = now and now[:4]
            if now is not None:
                log.info("[WEATHER] now %s in %s, for %.0f minutes", now.name, now.place, now.left / 60)
        if server.sky is not None:
            server.sky.look()
    world.at(world.clock + LOOK, look)


def _here(world) -> Now | None:
    return current(world, world.player.position) if world.player is not None else None


# --- what the game is told (ALTA_WEATHER_SEND) ------------------------------------------------------------------------------------------
SCRIPT, MEMBERS, BIT_COUNT = 593, 9, 16                  # MEASURED: DR_ClimateRegion as Remote
BITS, NEVER = 1 << 0 | 1 << 1, 1 << 2                    # see the module's text
PAYLOAD, FADE, KIND, OLD_SKY, REGION = 2, 3, 4, 5, 8                 # WeatherChaser, ActiveWeather, PreviousWeatherData, ClimateRegionId
ROW, ROW_MEMBERS = 204, 3                                # STU_ClimateRegionSpawnPayload: id, radius, name (MEASURED, record_numbers.py)
SIZES = {PAYLOAD: 16, FADE: 16, KIND: 8, OLD_SKY: 8, REGION: 4}       # MEASURED: bytes of these variables
KEY = "climate_region"
NUMBERS = range(9780, 9800)                              # worker 9's entity numbers
MOST = 5                                                 # OURS: regions the game knows at once
ROOM = 1700                                              # bits asked for before one more comes (MEASURED: 854 of script data and 730 for the thing)


def recipe():
    from . import spawns
    if KEY not in spawns.RECIPES:
        folder = "/Game/Alta/Gameplay/ClimateRegion/"
        spawns.RECIPES[KEY] = spawns._r(KEY, "prop", folder + "DCR_ClimateRegion", folder + "DR_ClimateRegion",
                                        "280987ee05c51a4d99a3d3e369645d45", (), "nothing: it has no body", branch=BITS)
    return spawns.RECIPES[KEY]


def misfit() -> str:
    """"" when the game's recorded layout is the one this was written for, else what is different."""
    from . import outpost_marks, producer, spawns
    shape = outpost_marks._shape(SCRIPT, producer.DS_SYNC_REMOTE)
    if not shape:
        return f"the layout of script {SCRIPT} is not recorded"
    if (shape.get("var_members"), shape.get("branch_bits")) != (MEMBERS, BIT_COUNT):
        return f"script {SCRIPT} has another layout"
    kinds = shape.get("var_kinds") or []
    if len(kinds) != MEMBERS or any(kinds[m][0] != size for m, size in SIZES.items()):
        return f"a variable of script {SCRIPT} is of another size"
    made = spawns.script_data(recipe())
    if made is None or made["instances"][0]["script"] != SCRIPT or "guid_index" not in made:
        return "the recipe of the regions is not known"
    return ""


class Sky:
    """The regions near the player as things of the game. One for each join; they belong to the connection, not to the world."""

    def __init__(self, world) -> None:
        self.world, self.shown, self._free = world, {}, deque(NUMBERS)       # shown: region -> [number, what it was told, due]

    def look(self) -> None:
        world, prod = self.world, self.world.producer
        mine = of(world)
        near = mine.around(*world.player.position[:2])
        for n in [n for n in self.shown if n not in near]:
            self._remove(n)
        for n in near[:MOST]:
            row = self.shown.get(n)
            if row is None:
                if len(self.shown) >= MOST:              # the farthest makes room
                    self._remove(max(self.shown, key=lambda one: near.index(one)))
                if self._add(n, mine):
                    break                                # one in a look: its script takes room in one message
            elif row[1] != mine.regions[n].n:            # another weather
                row[1], row[2], row[3] = mine.regions[n].n, None, self._values(n, mine, max(1, prod.frame_index + 1))
                log.info("[WEATHER] sent to the game: %s in region %d", mine.regions[n].kind, n)
                break                                    # the others in the next looks: one message has no room for five

    def _values(self, n: int, mine: Weather, frame: int) -> dict:
        from .chaser import Chaser
        from .inventory import AssetRef, ListOf, StructOf
        r, kinds = mine.regions[n], data()["kinds"]
        over = min(1.0, max(0.0, (mine.clock - r.since) / LERP)) if r.before else 1.0
        out = {FADE: Chaser.towards(frame, over, 1.0 / LERP, 1.0), KIND: AssetRef(kinds[r.kind]["number"]), REGION: float(n),
               PAYLOAD: ListOf(StructOf(ROW, ROW_MEMBERS, {0: float(n), 1: float(data()["regions"][str(n)]["radius"])}))}
        if r.before:                                     # none before it, as in a new world of the original
            out[OLD_SKY] = AssetRef(kinds[r.before]["sky"])
        return out

    def _entity(self, n: int, number: int, row: list):
        from . import spawns, terrain
        x, y = data()["regions"][str(n)]["middle"]
        land = terrain.land()
        z = land.at(x, y) if land is not None else None
        ds = spawns.script_data(recipe())
        first, appear = ds["instances"][0], max(1, self.world.producer.frame_index + 1)
        e = spawns.build_entity(spawns.Spawn(KEY, (float(x), float(y), float(z or 0.0))), number, appear)

        def ds_data(frame):
            if row[2] not in (None, frame):
                return None
            row[2] = frame
            return spawns.encode_ds_data([dict(first, state=dict(first["state"], var_values=row[3]))], ds["mode"], 0,
                                         ds["guid_index"], ds["guid_count"])

        def ds_lost(alone=False):
            row[2] = None                                # all of it goes out again
        e.ds_data, e.ds_lost = ds_data, ds_lost
        return e

    def _add(self, n: int, mine: Weather) -> bool:
        from . import producer
        world, prod = self.world, self.world.producer
        number = next((k for k in self._free if k not in prod.entities), None)
        room = getattr(world, "room_bits", None)
        if number is None or (room is not None and world.used_bits(wild=False) + ROOM > room):
            _once("room", "[WEATHER] no room for the sky of region %d now: it waits", n)
            return False
        frame = max(1, prod.frame_index + 1)
        values = self._values(n, mine, frame)
        try:
            producer.try_out([self._entity(n, number, [number, 0, None, values])])
            row = [number, mine.regions[n].n, None, values]
            prod.add_entity(self._entity(n, number, row))
        except Exception as ex:  # noqa: BLE001 - no sky is better than a step that fails every second
            _once(("add", type(ex).__name__), "[WEATHER] region %d is not sent: %s: %s", n, type(ex).__name__, ex)
            return False
        self._free.remove(number)
        self.shown[n] = row
        log.info("[WEATHER] sent to the game: %s in region %d (entity %d)", mine.regions[n].kind, n, number)
        return True

    def _remove(self, n: int) -> None:
        number = self.shown.pop(n)[0]
        self.world.producer.remove_entity(number)
        self._free.append(number)                        # the last to be taken again
        log.info("[WEATHER] region %d is far away: entity %d goes", n, number)


# --- /weather --------------------------------------------------------------------------------------------------------------------------
def tell(server) -> str:
    here = _here(server.world)
    if here is None:
        return "There is no weather here: this is the sea."
    minutes = max(1, round(here.left / 60))
    text = (f"{here.name} in {here.place}, for {minutes} more minute{'' if minutes == 1 else 's'}."
            + (" Fish that want rain or snow bite now." if here.wet else ""))
    return text if getattr(server, "sky", None) else text + " (Only the server knows it: the game's sky does not follow.)"


def answer(server, rest: str) -> str:
    mine, word = of(server.world), rest.strip()
    if mine is None:
        raise ValueError(f"the files of the weather are missing (data/{FILE.name}, data/area_map.bin)")
    if not word:
        return tell(server)
    x, y = server.world.player.position[:2]
    if word.lower() == "list":
        here = mine.at(x, y)
        if here is None:
            return tell(server)
        rows = data()["tables"][data()["regions"][str(here.region)]["table"]]
        return f"{here.place}: " + ", ".join(f"{name_of(k)} {chance:g}%" for k, chance, _night in sorted(rows, key=lambda r: -r[1]))
    near = mine.around(x, y, (NEARBY / 4, NEARBY / 2, NEARBY))
    if word.lower() == "next":
        mine.set(None, near)
        return _told(server)
    words = word.lower().split()
    force = len(words) > 1 and words[-1] == ANYWAY
    kinds = kinds_of(" ".join(words[:-1] if force else words))
    if not kinds:
        raise ValueError(f"there is no weather {word!r}. Write /weather clear, rain, storm, fog, snow, dust, or one of: "
                         + ", ".join(name_of(k).lower() for k in data()["kinds"]))
    here = mine.picture.at(x, y)
    if force:
        mine.set(kinds[0], near)
    elif here in mine.regions and not kind_in(here, kinds):
        raise ValueError(_not_here(server, mine, here, word, kinds))
    else:                                                # each area its own; one that has none of them keeps what it has
        for n in near:
            if kind_in(n, kinds):
                mine.set(kind_in(n, kinds), [n])
    return _told(server)


def _not_here(server, mine: Weather, here: int, word: str, kinds) -> str:
    """Why this area does not get it, and the way to the nearest one that does."""
    (x, y, z), there = server.world.player.position, mine.nearest(*server.world.player.position[:2], kinds)
    text = f"{data()['regions'][str(here)]['name']} never has {word}"
    if there is not None:
        text += (f". The nearest place that does: {data()['regions'][str(there[0])]['name']}, {server.commands._way((*there[1], z))}"
                 f" (/tp {there[1][0]:.0f} {there[1][1]:.0f})")
    return text + f". /weather list says what this area has, /weather {word} {ANYWAY} does it all the same"


def _told(server) -> str:
    if server.world.things and getattr(server, "sky", None) is not None:
        server.sky.look()
    return tell(server)
