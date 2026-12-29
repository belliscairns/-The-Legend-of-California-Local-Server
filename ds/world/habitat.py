"""Which animal or person suits which place and hour: a table and small functions. Designed and tested in
emulator_out/swarm4/living-world-design/08; used by encounters.py (ALTA_ZONES). The marks come from data/habitat_map.bin,
zone and tier from zones.py.

What it offers (nothing in here changes anything, asks a clock or rolls dice):
  FACTS                    the words for what is known of a place, what each one means, where it comes from, whether we have it today
  Marks.load(path)         the game's own habitat map (eight yes/no marks for every 8 m), or None when it was never extracted
  Marks.facts(x, y)        what it says there, for Terrain.facts: with agent 07's ground.py `land.more.append(marks.facts)`
  known(ground, x, y)      all that is known of a place: height and slope, and what ground.facts says. With a clock also "night"
  KINDS                    the table: kind -> its group, its recipes by tier, its rows. Every row has a source
  fit(kind, facts)         Fit(score 0 to 1, why, missing): 1 = the full number lives here, 0 = none
  why_not(kind, facts)     "" or the reason, the form population.find_place wants; `draw` (0 to 1) thins out places that suit only partly
  recipe(kind, facts)      the name to give spawns.parse_spawns; "" = we have no definition of this kind
  kind_of(recipe)          the other way round: "doe" -> "deer"; None = in no row of the table (added by the checker)
  sky(clock)               Sky(night, share, left): day and night from the world's clock
  now(world)               the clock sky() is asked with: the world's, moved on by /time and by a saved game (daynight.py)

The rule for what is missing: a row whose fact is not known is passed over and named in Fit.missing. Three facts have a careful
stand-in (ASSUME): tier 1, day, nobody lives near. Height and slope have none: without them nothing suits.
It decides where something is BORN, never that it has to go (contract, rule 6)."""
from __future__ import annotations

import math
import struct
from pathlib import Path
from typing import NamedTuple

LOWEST_GROUND, STEEPEST = -40.0, 30.0          # units, degrees: those of terrain.py:15-16
HEADER, MAGIC = "<4sHH3f", b"ALTB"             # magic, width, height, x and y of the first cell, cell size


# --- the facts ----------------------------------------------------------------------------------------------------------------------
class Fact(NamedTuple):
    what: str
    source: str
    today: bool                                # do we have it now?


FACTS = {
    "height": Fact("units above the sea's level", "terrain.py:35 Terrain.at", True),
    "slope": Fact("degrees", "terrain.py:45 Terrain.slope", True),
    "water": Fact("true: under water; false: no water here; not there: not known", "sea: the height; false: the game's habitat map", True),
    "waterside": Fact('"river" or "lake": a strip along it that may be wet; "sea": the shore and the sea; "": none of them',
                      "data/habitat_map.bin", True),
    "biome": Fact('a set of "forest", "arid", "wetlands", "snow", "mountain"; empty = open land', "the game's habitat map", True),
    "zone": Fact("one word of ZONES, the seven parts of California (not the 500 m regions of agent 06)",
                 "zones.py", True),
    "tier": Fact("1 to 4, how dangerous", "zones.py: dealt out by us", True),
    "road": Fact("units to the nearest road", "probably the file ARD_OutpostRoadNetwork; not read", False),
    "people": Fact("units to the nearest camp or settlement that exists in our world", "Encounters.camps, once there are some", False),
    "night": Fact("true or false", "sky(now(world)); with ALTA_DAYNIGHT the game's own sky follows it", True),
    "weather": Fact("a word", "nobody: the server sends the game no weather, and no table that was read asks for it", False)}
ZONES = ("central_coast", "central_valley", "klamath", "modoc", "mojave_desert", "sierra_nevada", "south_coast")
ASSUME = {"tier": 1, "night": False, "people": math.inf}
BIOMES = ("forest", "arid", "wetlands", "snow", "mountain")            # bits 0 to 4 of a cell
SALT, RIVER, LAKE = 1 << 5, 1 << 6, 1 << 7


class Marks:
    """The game's habitat map: one byte for every 8 metres. Made by extract_habitats.py."""

    def __init__(self, blob: bytes) -> None:
        magic, self.width, self.height, self.x0, self.y0, self.cell = struct.unpack_from(HEADER, blob)
        self._cells = blob[struct.calcsize(HEADER):]
        if magic != MAGIC or len(self._cells) != self.width * self.height:
            raise ValueError("this is not a habitat map")

    @classmethod
    def load(cls, path) -> "Marks | None":
        try:
            return cls(Path(path).read_bytes())
        except FileNotFoundError:
            return None

    def at(self, x: float, y: float) -> int | None:
        """The eight marks there as bits; None outside the map."""
        if not (math.isfinite(x) and math.isfinite(y)):
            return None
        i, j = math.floor((x - self.x0) / self.cell), math.floor((y - self.y0) / self.cell)
        return self._cells[j * self.width + i] if 0 <= i < self.width and 0 <= j < self.height else None

    def facts(self, x: float, y: float) -> dict:
        return words(self.at(x, y))


def words(bits: int | None) -> dict:
    """The marks of one cell as facts. Beside a river or a lake it is not known whether the place itself is wet."""
    if bits is None:
        return {}
    out = {"biome": frozenset(word for n, word in enumerate(BIOMES) if bits >> n & 1),
           "waterside": "river" if bits & RIVER else "lake" if bits & LAKE else "sea" if bits & SALT else ""}
    if not out["waterside"]:
        out["water"] = False
    return out


def known(ground, x: float, y: float, clock: float | None = None) -> dict:
    """What is known of this place, and with a clock of this hour. `ground`: anything with at(x, y) and slope(x, y); facts(x, y) if it has it."""
    out = {"height": ground.at(x, y), "slope": ground.slope(x, y), **(ground.facts(x, y) if hasattr(ground, "facts") else {})}
    if clock is not None:
        out["night"] = sky(clock).night
    return {word: value for word, value in out.items() if value is not None}


# --- the table ----------------------------------------------------------------------------------------------------------------------
class Row(NamedTuple):
    when: tuple                                # ((fact, test, value), ...): all have to be true
    factor: float                              # what the score is multiplied with then: 0 = never here
    why: str
    source: str                                # READ <file of the game> | STATED, COMMUNITY <page of RESEARCH.md> | contract | ours


class Kind(NamedTuple):
    group: str
    recipes: dict                              # tier -> name for spawns.parse_spawns; {} = we have no definition
    weight: float | None                       # how often it is picked in its group's table (READ); None = in none of them
    rows: tuple


TESTS = {"has": lambda is_, value: value in is_, "lacks": lambda is_, value: value not in is_,
         "in": lambda is_, value: is_ in value, "not in": lambda is_, value: is_ not in value,
         "over": lambda is_, value: is_ > value, "under": lambda is_, value: is_ < value}


def row(fact, test, value, factor, why, source="ours", *also) -> Row:
    return Row(((fact, test, value), *also), factor, why, source)


NIGHT, DAY = ("night", "in", (True,)), ("night", "in", (False,))
GROUPS = {name: f"READ STUI_CritterSpawnTable_{name}" for name in ("LargePrey", "AllPredators", "SmallPrey")}
GROUND = (row("height", "under", LOWEST_GROUND, 0.0, "sea", "terrain.py:15"),
          row("slope", "over", STEEPEST, 0.0, "steep", "terrain.py:16"),
          row("water", "in", (True,), 0.0, "water", "contract 7, rule 7"),
          row("waterside", "in", ("river", "lake"), 0.0, "may stand in water"))
WILD = GROUND + (row("people", "under", 5_000.0, 0.0, "too near people"),)


def tiers(name: str, first: int, last: int = 4) -> dict:
    return {t: f"{name}_tier{t}" for t in range(first, last + 1)}


def from_tier(first: int, source: str) -> Row:
    return row("tier", "under", first, 0.0, f"only from tier {first}", source)


def not_in(source: str, *zones: str) -> Row:
    return row("zone", "in", zones, 0.0, "none of them in this region", source)


def never(source: str, *biomes: str) -> tuple:
    return tuple(row("biome", "has", biome, 0.0, f"never in {biome}", source) for biome in biomes)


def only(source: str, biome: str) -> Row:
    return row("biome", "lacks", biome, 0.0, f"only in {biome}", source)


def _own(name: str) -> str:
    return f"READ STUI_CritterSpawnTable_{name}"


def not_at_sea(name: str) -> Row:
    return row("waterside", "in", ("sea",), 0.0, "not at the sea", _own(name))


# Where each kind lives is READ in the game's own table of that animal (24 December 2026; the two fan wikis say the same wherever they
# say anything: project-status/swarm-findings/wiki-animals-and-areas-2026-12-24). Deer, elk and antelope share the seven regions
# between them: every region has exactly one of the three.
KINDS = {
    # large prey
    "deer": Kind("large prey", {1: "doe", 2: "deer_doe_tier2", 3: "deer_doe_tier3", 4: "deer_doe_tier4"}, 5.0, WILD + (
        not_in(_own("Prey_Deer"), "klamath", "modoc", "central_valley", "sierra_nevada", "mojave_desert"),)),
    "antelope": Kind("large prey", tiers("antelope", 1), 5.0, WILD + (
        not_in(_own("Prey_Antelope"), "klamath", "modoc", "central_coast", "sierra_nevada", "south_coast"),
        *never(_own("Prey_Antelope"), "snow"))),
    "elk": Kind("large prey", tiers("elk_cow", 1), 5.0, WILD + (
        not_in(_own("Prey_Elk"), "central_coast", "central_valley", "south_coast", "mojave_desert"),)),
    "bighorn": Kind("large prey", tiers("big_horn", 1), 2.0, WILD + (only(_own("Prey_Sheep"), "mountain"),)),
    "bison": Kind("large prey", tiers("bison", 2), 2.0, WILD + (
        row(*NIGHT, 0.0, "only by day", GROUPS["LargePrey"]), from_tier(2, _own("Prey_Bison_Group")),
        *never(_own("Prey_Bison_Group"), "forest", "arid", "wetlands", "mountain"),
        row("waterside", "in", ("sea",), 0.0, "not at the sea", _own("Prey_Bison_Group")))),
    # horses: in none of the game's three tables, so all of this is ours
    "horse": Kind("horses", {1: "horse"}, None, WILD + (
        row("slope", "over", 15.0, 0.3, "steep for a horse"), row("biome", "has", "forest", 0.3, "forest"),
        row("biome", "has", "snow", 0.0, "snow"))),
    # small prey
    "rabbit": Kind("small prey", {1: "rabbit_base"}, 1.0, WILD + (
        row("waterside", "in", ("sea",), 0.0, "not at the sea", _own("Prey_Rabbit")),)),
    # its table names dry land and the shore; how the two count together is UNKNOWN, players only tell of the desert
    "tortoise": Kind("small prey", {1: "tortoise"}, 1.0, WILD + (
        row(*NIGHT, 0.0, "only by day", GROUPS["SmallPrey"]), only(_own("Prey_Tortoise"), "arid"))),
    "fox": Kind("small prey", {1: "fox_base"}, 1.0, WILD + (
        row("waterside", "in", ("sea",), 0.0, "not at the sea", _own("Prey_Fox")),)),
    "raccoon": Kind("small prey", {1: "raccoon"}, 3.0, WILD + (row(*DAY, 0.0, "only at night", GROUPS["SmallPrey"]),)),
    # birds (small_game.py). The first three are in the game's table of small prey as well, the others only fly or sit on perches.
    # No rows for the ground under them: they also circle over what nobody can stand on
    "crow": Kind("birds", {1: "crow_stationary"}, 0.5, (not_at_sea("Bird_Crow"),)),
    "gull": Kind("birds", {1: "gull_stationary"}, 5.0, (
        row(*NIGHT, 0.0, "only by day", GROUPS["SmallPrey"]),
        row("waterside", "in", ("",), 0.0, "only at the water", _own("Bird_Gull")))),
    "vulture": Kind("birds", {1: "vulture_stationary"}, 0.25, (
        row(*NIGHT, 0.0, "only by day", GROUPS["SmallPrey"]), not_at_sea("Bird_Vulture"))),
    "condor": Kind("birds", {1: "condor_stationary"}, None, (
        row(*NIGHT, 0.0, "only by day", _own("FlyingBirds")), not_at_sea("Bird_Condor"))),
    "hawk": Kind("birds", {1: "hawk_stationary"}, None, (
        row(*NIGHT, 0.0, "only by day", _own("FlyingBirds")), not_at_sea("Bird_Hawk"),
        not_in(_own("Bird_Hawk"), "klamath", "modoc", "sierra_nevada"))),
    "eagle": Kind("birds", {1: "eagle_stationary_new"}, None, (
        row(*NIGHT, 0.0, "only by day", _own("FlyingBirds")), not_at_sea("Bird_Eagle"),
        not_in(_own("Bird_Eagle"), "central_coast", "central_valley", "south_coast", "mojave_desert"))),
    # predators, the boar too: the game picks it from their table
    "coyote": Kind("predators", tiers("coyote", 1), 90.0, WILD + (
        row(*NIGHT, 0.0, "at night only in tier 1", GROUPS["AllPredators"], ("tier", "over", 1)),
        *never(_own("Predators_Coyote_Pack"), "forest"))),
    "boar": Kind("predators", tiers("boar", 1), 90.0, WILD + (only(_own("Predators_Boar"), "forest"),)),
    "wolf": Kind("predators", tiers("wolf", 2), 100.0, WILD + (
        row(*DAY, 0.0, "only at night", GROUPS["AllPredators"]), from_tier(2, _own("Predators_WolfPack")))),
    "bobcat": Kind("predators", tiers("bobcat", 2), 15.0, WILD + (from_tier(2, GROUPS["AllPredators"]),)),
    "bear": Kind("predators", tiers("bear", 2), 5.0, WILD + (
        row(*NIGHT, 0.0, "only by day", GROUPS["AllPredators"]), from_tier(2, _own("Predators_Bear")))),
    "cougar": Kind("predators", tiers("cougar", 3), 10.0, WILD + (
        from_tier(3, _own("Predators_Cougar")), only(_own("Predators_Cougar"), "mountain"))),
    "jaguar": Kind("predators", tiers("jaguar", 3), 10.0, WILD + (
        from_tier(3, _own("Predators_Jaguar")), only(_own("Predators_Jaguar"), "forest"),
        *never(_own("Predators_Jaguar"), "snow", "arid"))),
    # livestock: the game's files have no cow, pig, goat or hen, so there is a rule and nothing to put there
    "livestock": Kind("livestock", {}, None, GROUND + (
        row("people", "over", 10_000.0, 0.0, "nobody lives near"), row("slope", "over", 10.0, 0.0, "steep"))),
    # people: a camp in the open. Distances to other camps and strongholds are the work of Encounters.free
    "bandit": Kind("people", {1: "bandit_pistol", 2: "bandit_pistol_t2", 3: "bandit_pistol_t3", 4: "bandit_pistol_t4"}, None, GROUND + (
        row("slope", "over", 12.0, 0.0, "too steep for a tent"), row("biome", "has", "snow", 0.3, "snow"),
        row("biome", "has", "wetlands", 0.0, "wetlands"),
        row("road", "over", 50_000.0, 0.5, "far from every road", "STATED, retold T-CAMP; number ours")))}


# --- the questions ------------------------------------------------------------------------------------------------------------------
class Fit(NamedTuple):
    score: float                               # 0 to 1
    why: str                                   # the row that counted most, "" at 1.0
    missing: tuple                             # facts its rows asked for that are not known, in the order of the rows


def fit(kind: str, facts: dict) -> Fit:
    """How well this kind suits a place with these facts. KeyError: no such kind."""
    known = {k: v for k, v in facts.items() if v is not None and v == v}         # "not a number" is not known either
    missing = dict.fromkeys(f for r in KINDS[kind].rows for f, *_ in r.when if f not in known)
    if "height" in missing or "slope" in missing:
        return Fit(0.0, "no height", tuple(missing))
    known = {**ASSUME, **known}
    score, worst, why = 1.0, 1.0, ""
    for r in KINDS[kind].rows:
        if all(f in known and TESTS[test](known[f], value) for f, test, value in r.when):
            score *= r.factor
            if r.factor < worst:
                worst, why = r.factor, r.why
    return Fit(score, why, tuple(missing))


def why_not(kind: str, facts: dict, draw: float = 0.0) -> str:
    """"" when one may be born here, else the reason. `draw`: a number from 0 up to 1 of the caller's own stream."""
    score, why, _ = fit(kind, facts)
    return "" if score > draw else why


def recipe(kind: str, facts: dict) -> str:
    """The recipe for the tier here, the nearest lower one when that tier has none; "" when we have no definition."""
    of, tier = KINDS[kind].recipes, facts.get("tier") or ASSUME["tier"]
    return of[max((t for t in of if t <= tier), default=min(of))] if of else ""


_KIND_OF = {name: kind for kind, of in KINDS.items() for name in of.recipes.values()}


def kind_of(recipe: str) -> str | None:
    """The row for a name of the spawn table; tiers the table does not name go by the first word. Added by the checker: managers are made
    with "doe" (contract, 09), this table says "deer", and fit("doe", ...) is a KeyError."""
    word = recipe.split("_tier")[0]
    return _KIND_OF.get(recipe) or next((k for r, k in _KIND_OF.items() if r.split("_tier")[0] == word), None)


# --- day and night ------------------------------------------------------------------------------------------------------------------
DAY_SECONDS, NIGHT_SECONDS = 3_000.0, 600.0    # READ DR_WorldTime: Duration_Daytime 3000 s of 3600 s
FIRST = 600.0                                  # ours: ten minutes after sunrise; with ALTA_DAYNIGHT 8:18 as in the game


class Sky(NamedTuple):
    night: bool
    share: float                               # how much of this day, or of this night, is over: 0 to 1
    left: float                                # seconds until it changes; math.inf without nights


def sky(clock: float, day: float = DAY_SECONDS, night: float = NIGHT_SECONDS, first: float = FIRST) -> Sky:
    """Day or night at this moment of the world's clock. night=0: it is always day (what the server does today)."""
    if not day > 0 or not night >= 0:
        raise ValueError("a day has to last a while")
    t = (clock + first) % (day + night)
    if t < day:
        return Sky(False, t / day, day - t if night else math.inf)
    return Sky(True, (t - day) / night, day + night - t)


def now(world) -> float:
    """The world's clock as the time of day counts it."""
    return getattr(world, "clock", 0.0) + getattr(world, "day_shift", 0.0)


def minutes_left(clock: float) -> str:
    """"4 minutes": until it is day, or night, again."""
    n = max(1, math.ceil(sky(clock).left / 60.0))
    return f"{n} minute{'s' * (n > 1)}"
