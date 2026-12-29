"""Animals and bandits that come by themselves, by where the player is: easy ones near the start, harder ones the deeper he goes.

  ALTA_ZONES=1       on. Off without it. Takes the place of ALTA_WILDLIFE (set that to 0) and of the animals and bandits of ALTA_SPAWNS.
  ALTA_ZONE_ANIMALS=14     how many animals live within 500 m of the player      ALTA_ZONE_CAMPS=0     no bandits

Three managers in life.Life, which looks after them four times a second:
  Wildlife   keeps the land round the player filled (population.py: born out of sight, forgotten 290 m away). WHICH kind is born is asked
             of the very place: tier and region (zones.py), forest, desert, snow, mountain (habitat.py), day or night
  Camps      one group of bandits at a time, 110 to 150 m ahead of a player who is on his way, with a chest in the middle
  Border     tells the player in the chat when he comes into an area of another danger

READ in the original's scripts (living-world-design-2026-12-22/ORIGINAL-RULES.md, game-side-2026-12-22/05-...): the weights of the kinds,
one predator for two large prey (more at night), no predator until the player was 250 m from his first place and no camp until 200 m; the
distances, pauses and sizes of camps; who stands in them: tier 1 bows only, tier 2 a pistol or a single-shot rifle, tier 3 and 4 pistol,
carbine or shotgun. ALTA_CAMP_HERE="camp site" puts one beside the player at the start (25 m, or the
first good ground beyond), to look at. ALTA_CAMP_SUPPLIES=1 adds a box of Camp Supplies (never sent to a game: off). OURS: how many animals, the share of small animals and horses, the chest, how the men stand, and which area has which
tier (zones.py). Not made yet: reinforcements. Tents and fire: camp_scenery.py. Strongholds: townsfolk.py; hideouts: hideouts.py."""
from __future__ import annotations

import logging
import math
import os
import random
from collections import deque
from dataclasses import replace

from . import animals, camp_chests, habitat, zones
from .interest import SHOW, SPARE_BITS
from .life import Life, Resident
from .npc import FRAME_SECONDS
from .population import REST, WIDE, Population, room_between
from .. import switches

log = logging.getLogger("ds.encounters")

# --- animals
ANIMALS = 14                                                       # ours: within 500 m, all kinds together (36 within 250 m before)
GROUPS = {"large prey": 2.0, "predators": 1.0, "small prey": 1.0}      # the first two READ, the other ours. No horses: they belong to the stables
AT_NIGHT = (1.75, 2.0)                                             # READ: how much more a predator counts at night, in tier 1 and above
NO_PREDATORS = 25_000.0                                            # READ DR_SuppressInitialPredators: until he was so far from his first place
STAGS = 1 / 3                                                      # READ: stag 33, doe 66

# --- bandits
MEN = {1: ("bandit_bow",), 2: ("bandit_sapistol_t2", "bandit_breech_t2"),
       3: ("bandit_pistol_t3", "bandit_carbine_t3", "bandit_shotgunner_t3"),
       4: ("bandit_pistol_t4", "bandit_carbine_t4", "bandit_shotgunner_t4")}           # READ
CAMPS = {"camp site": (2, 3), "moonshiners": (2, 3), "loggers": (2, 3), "trappers": (1, 3), "target practice": (3, 5)}      # READ: how many
FIRST_WAY = 20_000.0                                               # READ: no camp until he was so far from his first place
QUIET, WALK_ON = (30.0, 90.0), (2_000.0, 5_000.0)                  # READ: seconds of quiet, and then so far on foot
AHEAD, HALF = (11_000.0, 15_000.0), 20.0                           # READ: how far away, how many degrees to either side of his way
TRY_EVERY, TRIES = 5.0, 12                                         # READ; ours
TRAVELS, WINDOW, JUMP = 300.0, 5.0, 4_000.0                        # READ: units a second in the mean of 5 s; ours: faster is no walking
ROOM = 9_000.0                                                     # READ 50 to 90 m, the longer one taken: kept free round an earlier camp
RESTS = 600.0                                                      # ours: for so long
LEFT = 19_500.0                                                    # READ: nobody so near any more: it goes (camp site: 195 m)
CLEARED = 2_500.0                                                  # READ: he is so far outside a camp where nobody lives: it is over
SPREAD, LEVEL = (250.0, 450.0), 150.0                              # ours: how far from the middle they stand, and how much higher or lower
CAMP_BITS = 7_000                                                  # of every message, kept free of animals: five men and a chest
CHEST = "chest_small"
DRY, EVEN = 60.0, 15.0                                             # ours: so high above the sea and no steeper is where a man or a chest stands
TREE = 90.0                                                        # ours: so far from a trunk or a rock, where they are known (foliage.py)
FULL = 30.0                                                        # ours: seconds until the next try when the messages had no room
BESIDE = tuple(range(2_500, 15_000, 500))                          # ALTA_CAMP_HERE: so far from him, the first that has good ground

SETTLED = 6.0                                                      # seconds in a new area before it is told: a border is walked along, too


def wanted() -> bool:
    return switches.on("ALTA_ZONES", other=True)


def _number(name: str, normal: int, most: int) -> int:
    text = switches.text(name).strip()
    try:
        return max(0, min(most, int(text or normal)))
    except ValueError:
        log.warning("[ZONE] %s=%s is not a whole number: %d is used", name, text, normal)
        return normal


class Land:
    """All that is known of a place: height and slope, forest or desert, region and tier."""

    def __init__(self, ground, marks, areas) -> None:
        self.ground, self.marks, self.areas = ground, marks, areas

    def facts(self, x: float, y: float, clock: float | None = None) -> dict:
        out = {"height": self.ground.at(x, y), "slope": self.ground.slope(x, y), **self.areas.facts(x, y),
               **(self.marks.facts(x, y) if self.marks else {})}
        if clock is not None:
            out["night"] = habitat.sky(clock).night
        return {word: value for word, value in out.items() if value is not None}

    def tier(self, x: float, y: float) -> int:
        return self.areas.facts(x, y).get("tier", 1)


# --- animals --------------------------------------------------------------------------
class Wildlife:
    """The manager for all kinds together."""

    def __init__(self, life: Life, land: Land, rng: random.Random, count: int = ANIMALS) -> None:
        from .wildlife import HERD_SPREAD, Roamer
        self.life, self.land, self.rng = life, land, rng
        self.home: tuple | None = None
        self.careful = True                                        # he has not left the place where he began
        self.population = Population(life.grid, count, self.born, land.ground.usable, rng=rng, first_inner=2_000.0,
                                     inner=SHOW + Roamer.RADIUS + HERD_SPREAD, radius=WIDE,
                                     apart=room_between(count, 1.2), rest=REST)

    def step(self, clock: float, x: float, y: float) -> None:
        self.home = self.home or (x, y)
        if self.careful and math.dist(self.home, (x, y)) > NO_PREDATORS:
            self.careful = False
        self.population.step(clock, x, y)

    def choose(self, facts: dict) -> str | None:
        """A kind for a place, by the game's weights and by how well each one suits it. None: nothing lives here."""
        kinds = {}
        for group, weight in GROUPS.items():
            if group == "predators":
                if self.careful:
                    continue
                weight *= AT_NIGHT[facts.get("tier", 1) > 1] if facts.get("night") else 1.0
            row = {kind: (one.weight or 1.0) * habitat.fit(kind, facts).score for kind, one in habitat.KINDS.items() if one.group == group}
            total = sum(row.values())
            if total > 0:
                kinds.update({kind: weight * share / total for kind, share in row.items() if share > 0})
        return self.rng.choices(list(kinds), list(kinds.values()))[0] if kinds else None

    def recipe(self, kind: str, facts: dict) -> str:
        key = habitat.recipe(kind, facts)
        if kind == "deer" and self.rng.random() < STAGS:
            key = f"deer_stag_tier{facts.get('tier', 1)}"
        return key

    def born(self, x: float, y: float, clock: float) -> list[Resident]:
        """One herd, pack or single animal, or nobody when the place suits none."""
        from .wildlife import HERD_SPREAD, PACKS, Roamer
        ground, rng, facts = self.land.ground, self.rng, self.land.facts(x, y, habitat.now(self.life.world))
        kind = self.choose(facts)
        if kind is None:
            return []
        out, together, folder = [], object(), _animal(self.recipe(kind, facts))[1]["dcr"].split("/")[-2]
        size = rng.randint(*PACKS.get((folder, facts.get("tier", 1)), (1, 1)))
        for _ in range(3 * size):                                  # a place that does not suit one is tried again beside it
            if len(out) == size:
                break
            spawn, creature, gait, posed = _animal(self.recipe(kind, facts))
            r, a = HERD_SPREAD * math.sqrt(rng.random()), rng.uniform(0.0, math.tau)
            hx, hy = x + r * math.cos(a), y + r * math.sin(a)
            if all(ground.usable(hx + d * math.cos(b), hy + d * math.sin(b)) for d, n in ((0.0, 1), (Roamer.RADIUS, 8))
                   for b in (math.tau * k / n for k in range(n))):
                mover = Roamer((hx, hy, ground(hx, hy)), rng.uniform(-180.0, 180.0), gait, rng.getrandbits(32),
                               int(clock / FRAME_SECONDS), ground, creature, animals.size_of(creature, spawn))
                mover.herd = together
                out.append(Resident(spawn, mover, creature.get("health"), posed))
        return out


_animals: dict = {}


def _animal(key: str) -> tuple:
    """(spawns.Spawn, creature, gait, posed) of a recipe. The spawn is read once: it is the same for all of them."""
    from . import spawns
    if key not in _animals:
        spawn, = spawns.parse_spawns(key + "+")
        recipe = spawns.RECIPES[spawn.recipe]
        creature = animals.creature_of(recipe)
        _animals[key] = spawn, creature, animals.gait_of(creature), animals.posed(recipe)
    return _animals[key]


def read_ahead(kinds: bool, men: bool) -> None:
    """Reads what every animal and bandit is made of now, while nobody is in the world yet. Read when the first ones come, the files held
    up one step of the world for 50 to 100 ms (MEASURED)."""
    from . import loot, people, spawns
    makers = {}
    if kinds:
        keys = {habitat.recipe(kind, {"tier": tier}) for kind, one in habitat.KINDS.items() if one.group in GROUPS for tier in MEN}
        makers.update({key: lambda key=key: _animal(key) for key in keys | {f"deer_stag_tier{tier}" for tier in MEN}})
    if men:
        makers.update({name: lambda name=name: spawns.parse_spawns(people.find(name, spawns.RECIPES) + "+") for tier in MEN for name in MEN[tier]})
        makers[CHEST] = loot.boxes
    for name, make in sorted(makers.items()):
        try:
            make()
        except Exception as ex:  # noqa: BLE001 - one that cannot be made must not keep the others away
            log.warning("[ZONE] %s cannot be made: %s: %s", name, type(ex).__name__, ex)


# --- bandits --------------------------------------------------------------------------
class Camp:
    over_says = "The bandits here are dead: their camp is yours."

    def __init__(self, name: str, middle: tuple, tier: int, men: list[int], chest: int | None) -> None:
        self.name, self.middle, self.tier, self.men, self.chest = name, middle, tier, men, chest
        self.over = False                                          # nobody lives here any more
        self.scenery: list[int] = []                               # tents, wagons and the like (camp_scenery.py)
        self.supplies: int | None = None                           # ALTA_CAMP_SUPPLIES: a second box
        self.boxes: list[int] = []                                 # ALTA_CAMP_CHESTS: those of its layout, and what they stand on
        self.stands: list[int] = []


class Camps:
    """One group at a time. The men are things like those of ALTA_SPAWNS: bandits.py and combat.py find them by themselves."""

    def __init__(self, world, land: Land, rng: random.Random, loot=None, say=None) -> None:
        self.world, self.land, self.rng, self.loot = world, land, rng, loot
        self.say = say or (lambda text: None)
        self.home: tuple | None = None
        self.away = False                                          # he was once 200 m from his first place
        self.camp: Camp | None = None
        self.stand: list[Camp] = []                                # every one that still has something in the world
        self.spots: list[tuple] = []                               # (until when, x, y) of ground that rests
        self.quiet_until = 0.0
        self.walk: tuple | None = None                             # (from where, how far) he has to walk after the quiet
        self.next_try = 0.0
        self.show_one = switches.text("ALTA_CAMP_HERE").strip().lower()
        self.trail: deque = deque()                                # (clock, x, y) of the last seconds
        self.posse = None                                          # posse.Posse (ALTA_POSSE)
        self.scenes: list = []                                     # animal_scenes.py (ALTA_ANIMAL_SCENES)
        self.asked = None                                          # bounty.py: (x, y) -> is it in the area of his job? A camp is wanted there

    def step(self, clock: float, x: float, y: float) -> None:
        self.home = self.home or (x, y)
        self.away = self.away or math.dist(self.home, (x, y)) > FIRST_WAY
        if clock > 1.0 and not self.camp and self.show_one:         # ALTA_CAMP_HERE=camp site: one beside him at once, to look at
            name, self.show_one = self.show_one, ""
            self.beside(name if name in camp_chests.every_kind(CAMPS) else "camp site", x, y)
        self._note(clock, x, y)
        self._look_after(clock, x, y)
        if self.asked is not None and not self.camp and self.asked(x, y):
            self._for_the_job(clock, x, y)
            return
        if self.camp or not self.away or clock < self.quiet_until:
            return
        if self.walk is None:
            self.walk = (x, y), self.rng.uniform(*WALK_ON)
        if math.dist(self.walk[0], (x, y)) < self.walk[1] or clock < self.next_try:
            return
        heading = self.heading()
        if heading is not None:
            self.next_try = clock + TRY_EVERY
            self._make(clock, x, y, heading)

    def _note(self, clock: float, x: float, y: float) -> None:
        if self.trail and math.dist(self.trail[-1][1:], (x, y)) > JUMP * max(1.0, clock - self.trail[-1][0]):
            self.trail.clear()                                     # he was put somewhere else
        self.trail.append((clock, x, y))
        while self.trail[-1][0] - self.trail[0][0] > WINDOW:
            self.trail.popleft()

    def heading(self) -> float | None:
        """The way he travels, in degrees; None while he stands, wanders about or has only just set off."""
        (t0, x0, y0), (t1, x1, y1) = self.trail[0], self.trail[-1]
        if t1 - t0 < 0.8 * WINDOW or math.dist((x0, y0), (x1, y1)) < TRAVELS * (t1 - t0):
            return None
        return math.degrees(math.atan2(y1 - y0, x1 - x0))

    def _pause(self, clock: float) -> None:
        self.camp, self.walk, self.quiet_until = None, None, clock + self.rng.uniform(*QUIET)

    # -- one comes --
    def beside(self, name: str, x: float, y: float) -> bool:
        """One near him at once, to look at: on the first good ground round him. False: there is none, or no room."""
        for far in BESIDE:
            for n in range(12):
                a = math.tau * n / 12
                mx, my = x + far * math.cos(a), y + far * math.sin(a)
                places = self._places(mx, my, max(2, camp_chests.every_kind(CAMPS)[name][0])) if self._good(mx, my) else None
                if places:
                    made = self._build(name, (mx, my), self.land.tier(mx, my), places)
                    if made:
                        log.info("[CAMP] %s was asked for: %.0f m from the player at %.0f, %.0f", name, far / 100, mx, my)
                    return made
        log.warning("[CAMP] no good ground for a camp round %.0f, %.0f", x, y)
        return False

    def _for_the_job(self, clock: float, x: float, y: float) -> None:
        """He hunts bandits and is where they are said to be: the camp comes without the quiet between two camps, and also when he
        stands still."""
        if clock >= self.next_try:
            self.next_try = clock + TRY_EVERY
            heading = self.heading()
            self._make(clock, x, y, self.rng.uniform(-180.0, 180.0) if heading is None else heading, self.asked)

    def _make(self, clock: float, x: float, y: float, heading: float, where=None) -> None:
        self.spots = [spot for spot in self.spots if spot[0] > clock]
        for _ in range(TRIES):
            angle, far = math.radians(heading + self.rng.uniform(-HALF, HALF)), self.rng.uniform(*AHEAD)
            mx, my = x + far * math.cos(angle), y + far * math.sin(angle)
            if self._why_not(mx, my) or (where is not None and not where(mx, my)):
                continue
            kinds = camp_chests.kinds(self.land, CAMPS, mx, my)    # ALTA_CAMP_CHESTS: three kinds more; else CAMPS itself
            if where is None and self.posse is not None and self.posse.takes(self, mx, my, self.land.tier(mx, my), len(kinds)):
                self.spots.append((clock + RESTS, mx, my))         # ALTA_POSSE: one that walks about came in its place
                return
            if where is None and self.scenes and any(one.takes(self, mx, my, self.land.tier(mx, my), len(kinds)) for one in self.scenes):
                self.spots.append((clock + RESTS, mx, my))         # ALTA_ANIMAL_SCENES: beasts at a carcass, birds at a heap of bones
                return
            tier, name = self.land.tier(mx, my), self.rng.choice(list(kinds))
            places = self._places(mx, my, self.rng.randint(*kinds[name]))
            if places and not self._build(name, (mx, my), tier, places):
                self.next_try = clock + FULL                       # no room for it: that is no better at the next spot
                return
            if places:
                self.spots.append((clock + RESTS, mx, my))
                log.info("[CAMP] %s: %d bandit(s) of tier %d in %s, %.0f m from the player", name, len(self.camp.men), tier,
                         self.land.areas.name(mx, my), far / 100)
                return

    def _why_not(self, x: float, y: float) -> str:
        """"" when a camp may stand here."""
        facts = self.land.facts(x, y)
        why = "" if "tier" in facts else "the sea"
        settled = getattr(self.land.ground, "settled", None)
        if not why and settled is not None and settled.no_camp(x, y):
            why = "a settlement"
        why = why or habitat.why_not("bandit", {**facts, "biome": facts.get("biome", frozenset())}, 0.5)
        if not why and any(math.dist((x, y), spot[1:]) < ROOM for spot in self.spots):
            why = "an earlier camp"
        if not why and any(math.dist((x, y), thing.place[:2]) < ROOM / 2 for thing in self.world.things.values()
                           if getattr(thing.entity, "stance", None) is not None or thing.kind in ("npc", "vendor")):
            why = "somebody is there"
        up = getattr(getattr(self.world, "placing", None), "up", None) or ()
        if not why and any(math.dist((x, y), self.world.things[number].place[:2]) < ROOM for number in up if number in self.world.things):
            why = "the player lives here"                          # his ranch, his tent, his fire
        return why or ("" if self._good(x, y) else "no place to stand")

    def _good(self, x: float, y: float) -> bool:
        """A man or a chest can stand there: dry, nearly level, in no tree or rock that is known, in no settlement."""
        ground, marks = self.land.ground, self.land.marks
        if not ground.usable(x, y) or ground(x, y) < DRY or (ground.slope(x, y) or 0.0) > EVEN:
            return False
        if marks is not None and marks.facts(x, y).get("waterside") in ("river", "lake"):
            return False
        settled = getattr(ground, "settled", None)
        if settled is not None and settled.no_camp(x, y):
            return False
        from . import foliage
        known = foliage.load()
        return known is None or not any(one.kind != "pick" and one.far(x, y) < one.radius + TREE for one in known.around(x, y, 600.0 + TREE))

    def _places(self, x: float, y: float, count: int) -> list[tuple] | None:
        """((x, y, z), yaw) for each man, round the middle; None when one of them has no even ground."""
        ground, turn, out = self.land.ground, self.rng.uniform(0.0, math.tau), []
        for n in range(count):
            for _ in range(4):
                a, r = turn + math.tau * (n + self.rng.uniform(-0.25, 0.25)) / count, self.rng.uniform(*SPREAD)
                px, py = x + r * math.cos(a), y + r * math.sin(a)
                if self._good(px, py) and abs(ground(px, py) - ground(x, y)) <= LEVEL:
                    break
            else:
                return None
            looks = math.degrees(a) + (180.0 if self.rng.random() < 0.67 else 0.0) + self.rng.uniform(-30.0, 30.0)
            out.append(((px, py, ground(px, py)), (looks + 180.0) % 360.0 - 180.0))
        return out

    def _build(self, name: str, middle: tuple, tier: int, places: list[tuple]) -> bool:
        """All of them or none: a world without room for the third man gets no half a camp."""
        from . import camp_scenery, people, spawns
        own, men, chest, supplies, turn = None, [], None, None, random.Random(f"{middle}").uniform(-180.0, 180.0)
        try:
            for place, yaw in places:
                key = people.find(self.rng.choice(MEN[tier]), spawns.RECIPES)
                spawn, = spawns.parse_spawns(key + "+")
                men.append(self.world.add_thing(replace(spawn, location=place, yaw=yaw)).number)
            own = camp_chests.build(self, name, middle, turn, tier, places)      # ALTA_CAMP_CHESTS: all its boxes; else None
            if self.loot is not None and own is None:
                cx, cy = camp_scenery.chest_at(middle, turn)
                chest = self.loot.add_box(CHEST, (cx, cy, self.land.ground(cx, cy)), self.rng.uniform(-180.0, 180.0))
                self.loot.boxes[chest].tier = tier
                self.loot.boxes[chest].stats = {"POI_Enemy_Bandit": 1.0}
                self.loot.boxes[chest].of_camp = True     # local_world.py: unopened it is the camp's, and is not saved
                supplies = self._supplies(middle, turn, tier)
        except Exception as ex:  # noqa: BLE001 - no room, a missing data file: no camp, and no fault in every step
            log.warning("[CAMP] no camp: %s: %s", type(ex).__name__, ex)
            for number in (*men, *([] if chest is None else [chest])):
                self.world.remove_thing(number)
            if chest is not None:
                self.loot.boxes.pop(chest, None)
            self._pause(getattr(self.world, "life_clock", self.world.clock))
            return False
        self.camp = Camp(name, middle, tier, men, chest)
        self.camp.supplies = supplies
        self.camp.boxes, self.camp.stands = own or ([], [])
        self.camp.scenery = camp_scenery.build(self.world, name, middle, turn, self.land.ground)
        self.stand.append(self.camp)
        return True

    def _supplies(self, middle: tuple, turn: float, tier: int) -> int | None:
        """ALTA_CAMP_SUPPLIES=1: the box of Camp Supplies, which the game has at its small camps (READ: six places for it at a camp site,
        and the challenge Treasure Hunter asks for them). None: off, no even ground beside the chest, or no room left."""
        x, y = middle[0] - 170.0 * math.cos(math.radians(turn)), middle[1] - 170.0 * math.sin(math.radians(turn))
        if not switches.on("ALTA_CAMP_SUPPLIES") or not self._good(x, y):
            return None
        try:
            number = self.loot.add_box("camp_supplies", (x, y, self.land.ground(x, y)), self.rng.uniform(-180.0, 180.0))
        except Exception as ex:  # noqa: BLE001 - the camp stands without it
            log.info("[CAMP] no supplies: %s", ex)
            return None
        box = self.loot.boxes[number]
        box.tier, box.stats, box.of_camp = tier, {"POI_Enemy_Bandit": 1.0}, True
        return number

    # -- and goes --
    def alive(self, camp: Camp) -> int:
        things = [self.world.things.get(number) for number in camp.men]
        return sum(thing is not None and (thing.health is None or thing.health > 0) for thing in things)

    def _look_after(self, clock: float, x: float, y: float) -> None:
        for camp in list(self.stand):
            far = math.dist(camp.middle, (x, y))
            if far > LEFT:
                if camp is self.camp:
                    log.info("[CAMP] %s is left behind, %d of %d alive", camp.name, self.alive(camp), len(camp.men))
                    self._pause(clock)
                for number in (*camp.men, camp.chest, camp.supplies, *camp.boxes):
                    if number is not None and self.world.remove_thing(number) and self.loot is not None:
                        self.loot.boxes.pop(number, None)
                for number in (*camp.scenery, *camp.stands):
                    self.world.remove_thing(number)
                self.stand.remove(camp)
                continue
            if not camp.over and not self.alive(camp):
                camp.over = True
                log.info("[CAMP] %s is cleared", camp.name)
                if camp.over_says:
                    self.say(camp.over_says)
            if camp is self.camp and camp.over and far > SPREAD[1] + CLEARED:
                self._pause(clock)                                 # its chest stays until he has gone


# --- the border -----------------------------------------------------------------------
class Border:
    """Says where the player is when the danger, or the area, is another one."""

    def __init__(self, areas, say=None) -> None:
        self.areas, self.say = areas, say or (lambda text: None)
        self.told: int | None = None
        self._new: tuple | None = None                             # (area, since when)

    def step(self, clock: float, x: float, y: float) -> None:
        area = self.areas.at(x, y)
        if area not in self.areas.tiers or area == self.told:
            self._new = None
            return
        if self._new is None or self._new[0] != area:
            self._new = area, clock
        if self.told is not None and clock - self._new[1] < SETTLED:
            return
        self.told, tier = area, self.areas.tiers[area]
        text = f"{self.areas.name(x, y)}: danger {tier} of 4, {zones.WORDS[tier]}"
        log.info("[ZONE] the player is in area %d, %s", area, text)
        self.say(text)


def joined(world, chat=None) -> None:
    """A kept world (ALTA_WORLD_START, ds/world/kept.py): the next game is in. The managers live on; each one gets what it
    knows of the player as new: where they began, what they were told, and this join's chat. Never called without the
    switch."""
    lines = getattr(chat, "lines", None)
    for manager in getattr(getattr(world, "life", None), "managers", ()):
        if isinstance(manager, Border):
            manager.say, manager.told, manager._new = (lines.append if lines is not None else (lambda text: None)), None, None
        elif isinstance(manager, Wildlife):
            manager.home, manager.careful = None, True
        elif isinstance(manager, Camps):
            manager.home, manager.away, manager.walk, manager.asked = None, False, None, None
            manager.say = lines.append if lines is not None else (lambda text: None)
            manager.trail.clear()


def from_env(world, loot=None, chat=None) -> str:
    """Let animals and bandits come by themselves in this game (ALTA_ZONES). -> what lives there now, for the log; "" without it.
    Called when the loot is made, after whatever else is in the world."""
    from . import people, terrain
    if not wanted():
        return ""
    from .settled import wilds
    ground = wilds(terrain.land())
    if ground is None:
        log.warning("[ZONE] the ground heights are missing (emulator_out/recovered/tools/extract_heights.py): nobody comes")
        return ""
    areas = zones.Zones.load(world.start or world.player.position)
    if areas is None:
        return ""
    marks = habitat.Marks.load(zones.DATA / "habitat_map.bin")
    if marks is None:
        log.warning("[ZONE] no habitat_map.bin: every kind of animal may live everywhere")
    seed, land = switches.text("ALTA_WORLD_SEED") or "622", Land(ground, marks, areas)
    if world.life is None:
        world.life = Life(world, SPARE_BITS)
    say = lines.append if (lines := getattr(chat, "lines", None)) is not None else None
    said, managers = [], [Border(areas, say)]
    count = _number("ALTA_ZONE_ANIMALS", ANIMALS, 200)
    if count and animals.way() != "off":
        managers.append(Wildlife(world.life, land, random.Random(f"{seed} animals"), count))
        said.append(f"{count} animals")
    if _number("ALTA_ZONE_CAMPS", 1, 1):
        if {"live", "pose"} <= people.words():
            managers.append(Camps(world, land, random.Random(f"{seed} camps"), loot, say))
            world.life.interest.spare_bits += CAMP_BITS
            said.append("camps of bandits")
        else:
            log.warning("[CAMP] bandits need ALTA_PEOPLE=live,pose: there are none")
    read_ahead(*(any(isinstance(one, kind) for one in managers) for kind in (Wildlife, Camps)))
    world.life.managers += managers
    return " and ".join(said) + " by zone" if said else ""
