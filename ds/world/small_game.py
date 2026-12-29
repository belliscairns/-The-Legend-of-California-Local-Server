"""Rabbits, foxes, raccoons, tortoises and birds that live around the player (ALTA_SMALL_GAME=1, off without it; with ALTA_WILDLIFE=1).

READ (the game's tables STUI_CritterSpawnTable_SmallPrey, _FlyingBirds, _Prey_* and _Bird_*; rows of habitat.KINDS):
- What comes, by weight: rabbit 1, fox 1, tortoise 1 (desert, by day), raccoon 3 (by night), crow 0.5, gull 5 (at the water, by day), vulture 0.25
  (by day). A fox is red, grey in the woods, a kit fox in the Mojave. Crows sit alone or 3 to 5 together (1 to 3), gulls alone or 3 to 7 (1 to 5).
- In the air, by day: gulls 5, eagle 1, hawk 1, vulture 0.75, condor 0.25, alone or a few whose circles overlap.
- The game makes small prey twice as often as large (a rest of 15 seconds after a birth, not 30), nothing within 120 m of the last birth, and
  birds in the air only now and then.
OURS: how many. The original makes them just out of sight, 20 to 80 m away, so there is always one; the owner wants animals to be rare. So GROUPS
in the 500 m around the player where the large ones are four, and SKY groups in the air.
Not here: gulls at rivers and lakes (nobody knows how high the water stands there), flocks of crows in the air."""
from __future__ import annotations

import logging
import math
import random

from . import animal_more, animals, birds, habitat, zones
from .interest import SHOW
from .life import Life, Resident
from .npc import FRAME_SECONDS
from .population import APART, ENOUGH, FORGET, IN_SIGHT, SCAN_SECONDS, WIDE, Population
from .producer import try_out
from .wildlife import Roamer

log = logging.getLogger("ds.small")

GROUPS, SKY = 6, 2                       # OURS
REST, SKY_REST = 15.0, 300.0             # READ: seconds after a birth; so long the birds in the air stay away
FIRST, SKY_FIRST = 3_000.0, 6_000.0      # OURS: at the start nobody is born nearer than that. The game: 20 m, 50 m
TRIES = 8                                # OURS: places looked at for one group
KINDS = {"rabbit": 1.0, "fox": 1.0, "tortoise": 1.0, "raccoon": 3.0, "crow": 0.5, "gull": 5.0, "vulture": 0.25}         # READ
AIR = {"gull": 5.0, "eagle": 1.0, "hawk": 1.0, "vulture": 0.75, "condor": 0.25}         # READ; the crow, 1, is left out
FLOCKS = {"crow": (3 / 4, "crow_flock_member", 3, 5), "gull": (5 / 6, "gull_flock_member", 3, 7)}         # READ: how often, what, how many
CIRCLING = {"gull": (1.0, 3, 7), "eagle": (0.0, 1, 1), "hawk": (1 / 3, 2, 4), "vulture": (0.5, 3, 5), "condor": (1 / 3, 3, 5)}
FLOCK, BETWEEN = 350.0, 150.0            # READ DR_BirdFlock: units; how far from the middle, how far from each other
BESIDE = 1_000.0, 2_000.0                # READ DCR_*_Kettle_Spawner, DR_BirdKettleSpawn 9 and 10: so far on both axes from the spawner is each circle


def fox_of(facts: dict) -> str:
    colour = "kit" if facts.get("zone") == "mojave_desert" else "grey" if "forest" in facts.get("biome", ()) else "red"
    return f"fox_{colour}_regional_color_variant"


class Land:
    """What is known of a place."""

    def __init__(self, world, ground, start) -> None:
        self.world, self.ground, self.areas = world, ground, zones.Zones.load(start)
        self.marks = habitat.Marks.load(zones.DATA / "habitat_map.bin")
        if self.areas is None or self.marks is None:
            raise FileNotFoundError("the maps of the areas or of the habitats are missing")

    def facts(self, x: float, y: float) -> dict:
        out = {"height": self.ground.at(x, y), "slope": self.ground.slope(x, y), **self.areas.facts(x, y), **self.marks.facts(x, y),
               "night": habitat.sky(habitat.now(self.world)).night}
        return {word: value for word, value in out.items() if value is not None}

    def dry(self, x: float, y: float) -> bool:
        """Somebody can stand there, also with the sea beside it."""
        return self.ground.usable(x, y) and (self.ground.at(x, y) or 0.0) > 0.0 and self.marks.facts(x, y).get("waterside") not in ("river", "lake")


class Groups(Population):
    """Population, counted by groups: a flock of gulls is one. Not a kind of its own but all of a table: `born(x, y, clock)` chooses."""

    def step(self, clock: float, x: float, y: float) -> None:
        if clock < self._next_scan:
            return
        self._next_scan = clock + SCAN_SECONDS
        around = {resident for _, resident in self.grid.near(x, y, self.radius * FORGET)}
        for one in [r for r in self.members if r not in around or self.leaves(r, clock) and math.dist(r.where(clock)[0][:2], (x, y)) > IN_SIGHT]:
            self.grid.remove(one)
            del self.members[one]
        nearest = None
        if self._at is None:
            nearest = self.first_inner
        elif math.dist(self._at, (x, y)) > self.inner:
            nearest = min(max(self.first_inner, IN_SIGHT), self.inner)
        self._at = (x, y)
        if nearest is None and clock < self._rests_until:
            return
        there = len({r.mover.herd for r in self.members})
        if there >= ENOUGH * self.count:
            return
        for _ in range(self.count - there if nearest is not None else 1):
            self._one(clock, x, y, nearest)

    def _one(self, clock: float, x: float, y: float, nearest: float | None) -> None:
        for _ in range(TRIES):
            r = (self.rng.uniform(nearest, self.radius) if nearest is not None else math.sqrt(self.rng.uniform(self.inner ** 2, self.radius ** 2)))
            a = self.rng.uniform(0.0, math.tau)
            px, py = x + r * math.cos(a), y + r * math.sin(a)
            if any(math.dist((px, py), one.where(clock)[0][:2]) < self.apart for one in self.members):
                continue
            born = self.make(px, py, clock)
            for resident in born:
                self.members[resident] = None
                self.grid.put(resident, *resident.where(clock)[0][:2])
            if born:
                self._rests_until = clock + self.rest
                return


class SmallGame:
    def __init__(self, life: Life, ground, start, seed: int = 0) -> None:
        self.life, self.ground, self.land = life, ground, Land(life.world, ground, start)
        self.rng, self._made = random.Random(f"{seed} small game"), {}
        self.known(["rabbit_base", "tortoise", "raccoon", "fox_red_regional_color_variant", "fox_grey_regional_color_variant",
                    "fox_kit_regional_color_variant", *(habitat.KINDS[k].recipes[1] for k in ("crow", "gull", "vulture")),
                    *(row[1] for row in FLOCKS.values()), *(k + "_kettle" for k in AIR)])

    def known(self, names) -> None:
        """What is wrong with one shows now; then the others live on without it."""
        from . import spawns
        for name in names:
            try:
                spawn, = spawns.parse_spawns(name + "+")
                recipe = spawns.RECIPES[spawn.recipe]
                creature = animals.creature_of(recipe)
                if animals.scripts(recipe) is None:
                    raise ValueError("it has no body that can be drawn")
                if habitat.kind_of(name) in AIR or name.split("_")[0] in FLOCKS or name.endswith("_kettle"):
                    if birds.maker(creature) is None:        # one in the air would stand on the ground as if nailed to it
                        raise ValueError("its clips are missing (data/bird_moves.json)")
                try_out(spawns.build_entities([spawn]))
                self._made[name] = spawn, creature, animals.gait_of(creature), animals.posed(recipe)
            except Exception as ex:  # noqa: BLE001 - one kind must not keep the others away
                log.warning("[SMALL] no %s: %s: %s", name, type(ex).__name__, ex)

    def pick(self, weights: dict, facts: dict) -> str | None:
        row = {k: w * habitat.fit(k, facts).score for k, w in weights.items()}
        row = {k: w for k, w in row.items() if w > 0}
        return self.rng.choices(list(row), list(row.values()))[0] if row else None

    def _resident(self, name: str, x: float, y: float, clock: float, herd) -> Resident | None:
        if name not in self._made:
            return None
        spawn, creature, gait, posed = self._made[name]
        where, yaw, seed, frame = (x, y, self.ground(x, y)), self.rng.uniform(-180.0, 180.0), self.rng.getrandbits(32), int(clock / FRAME_SECONDS)
        size, make = animals.size_of(creature, spawn), birds.maker(creature)
        mover = (make(where, yaw, gait, seed, frame, False, self.ground, creature, size) if make
                 else Roamer(where, yaw, gait, seed, frame, self.ground, creature, size))
        mover.herd = herd
        return Resident(spawn, mover, creature.get("health"), posed)

    def on_the_ground(self, x: float, y: float, clock: float) -> list[Resident]:
        """One animal, or a flock of birds, or nobody when the place suits none."""
        rng, herd = self.rng, object()
        if not self.land.dry(x, y) or animal_more.no_birth(x, y):      # ALTA_ANIMAL_MORE=birth: the player's claim; False without it
            return []
        facts = self.land.facts(x, y)
        kind = self.pick(KINDS, facts)
        if kind is None:
            return []
        if habitat.KINDS[kind].group != "birds":             # it needs room to walk about, as in wildlife.populate
            if not all(self.ground.usable(x + Roamer.RADIUS * math.cos(a), y + Roamer.RADIUS * math.sin(a)) for a in (math.tau * k / 8 for k in range(8))):
                return []
            one = self._resident(fox_of(facts) if kind == "fox" else habitat.recipe(kind, facts), x, y, clock, herd)
            return [one] if one else []
        share, member, least, most = FLOCKS.get(kind, (0.0, "", 1, 1))
        if rng.random() >= share:
            one = self._resident(habitat.recipe(kind, facts), x, y, clock, herd)
            return [one] if one else []
        places = [(x, y)]
        wanted = rng.randint(least, most)
        for _ in range(60):
            if len(places) == wanted:
                break
            r, a = FLOCK * math.sqrt(rng.random()), rng.uniform(0.0, math.tau)
            p = x + r * math.cos(a), y + r * math.sin(a)
            if self.land.dry(*p) and not animal_more.no_birth(*p) and all(math.dist(p, q) >= BETWEEN for q in places):
                places.append(p)
        return [one for p in places if (one := self._resident(member, *p, clock, herd))]

    def in_the_air(self, x: float, y: float, clock: float) -> list[Resident]:
        rng, herd = self.rng, object()
        kind = self.pick(AIR, self.land.facts(x, y))
        if kind is None:
            return []
        share, least, most = CIRCLING[kind]
        places = [(x + rng.uniform(*BESIDE), y + rng.uniform(*BESIDE)) for _ in range(rng.randint(least, most))] if rng.random() < share else [(x, y)]
        return [one for p in places if (one := self._resident(kind + "_kettle", *p, clock, herd))]

    def leaves(self, resident, clock: float) -> bool:
        """It has flown away, or its hour is over and it is afraid of nobody."""
        mover = resident.mover
        if isinstance(mover, birds.Bird):
            if mover.over(int(clock / FRAME_SECONDS)):
                return True
            kind = resident.spawn.recipe.split("_")[0]
        else:
            kind = habitat.kind_of(resident.spawn.recipe)
        if kind not in habitat.KINDS or mover.dead or mover.mind is not None and mover.mind.phase != "calm":
            return False
        night = {"height": 0.0, "slope": 0.0, "night": habitat.sky(habitat.now(self.life.world)).night}
        return any({f for f, *_ in r.when} == {"night"} and habitat.TESTS[r.when[0][1]](night["night"], r.when[0][2]) for r in habitat.KINDS[kind].rows)


def settle(life: Life, ground, start, seed: int = 0) -> list[str]:
    """Let them live in the world -> what the log says of it."""
    game = life.small_game = SmallGame(life, ground, start, seed)      # animals_near.py asks it for more
    inner = SHOW + Roamer.RADIUS + 1_000.0
    for count, born, first, rest, name in ((GROUPS, game.on_the_ground, FIRST, REST, "small"), (SKY, game.in_the_air, SKY_FIRST, SKY_REST, "sky")):
        life.managers.append(Groups(life.grid, count, born, ground.usable, rng=random.Random(f"{seed} {name}"), first_inner=first, inner=inner,
                                    radius=WIDE, leaves=game.leaves, apart=APART, rest=rest))
    return [f"{GROUPS} groups of small game", f"{SKY} of birds in the air"]
