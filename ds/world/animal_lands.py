"""Which animals live where, as the game's own tables say it (ALTA_ANIMAL_LANDS, off without it; needs ALTA_WILDLIFE=1).

It takes the place of wildlife.DEFAULT and wildlife.HUNTERS (one kind of prey per region, five kinds of hunters). Two managers in
life.Life: PREY groups of large prey within 500 m of the player and one group of hunters for two of prey (READ), more by night.
WHICH animal is born is asked of the very place: region, danger, forest, mountain, hour.

  ALTA_ANIMAL_LANDS=1               the game's own tables of where animals live; or only some of the words below, "herds,start"

    (always)  the kinds and how often: deer, antelope, elk 5, bighorn 2, bison 2; coyote 90, boar 90, wolf 100, bobcat 15, bear 5,
              cougar and jaguar 10. Each in the strength of its area's danger. Stags 33 to does 66, bulls 1 to cows 1.5. Coyotes and
              wolves in packs from danger 3 on; dire wolves
    herds     now and then several of one kind that walk behind a leader
    start     no hunters, bison, bighorn, bull elk or herds until a NEW character was once 250 m from where it began
    rare      white stag, albino bear, giant boar; with ALTA_RARE_BODIES (animal_bodies.py) black panther, great bison, Nightfang
  ALTA_RARE_ODDS=1                  times the game's own odds, which are small: 20 is about one deer in 100 a white stag
  ALTA_HERD_SHARE=0.25              how many births of prey are a herd; of hunters half as many
  ALTA_HERD_SIZE=5                  how many animals a herd has at most, 1 to 12 (the game: up to 12 bison), for the room in the messages

READ in the game's tables (emulator_out/swarm4/game-side/reader/out: all_STUI.txt, STUI_CritterSpawnTable_*, STUI_DataPicker_Vignette_WanderPack;
all_DCR.txt, DCR_AIPack_*): kinds, weights, dangers, sizes of packs and herds. "PercentChance" is a weight among the entries that suit the
place, not a hundredth. READ (all_FN.txt, DR_SuppressInitialPredators): the rule of the start, looked at every second, over for good
when it is over, saved. READ (DR_Vignette of the wandering pack): the first that lives leads, at a walk; the others stand in rows
200 units behind it.

  ALTA_GROVE_RARES=1                on a night of ancient trees (ancient_trees.py) the hunters in the grove come by that night's own table, and with
                                    them the rare ones: white bear, giant boar, black panther, Nightfang. READ STUI_CritterSpawnTable_WorldEvent_
                                    SpecialTrees, STUI_CritterSpawnTable_Top, DR_Component_SingleCritterSpawnChannel state 46: no prey, a bear weighs
                                    10 of 120 to 195 and not 5 of 200 and comes by night too, and from danger 2 on each is of the next higher
                                    danger, so a white bear already where it is 2. The odds of ONE bear stay as they are. Danger 5 is not there: 4

OURS: how many groups (the owner wants them rare), the share and the most of a herd, that a follower looks for its leader when its clip is
over and not every 2 to 3 seconds. The game makes a wandering herd through its scenes by the way, not in the place of a birth.
Not here: bats (only the clip in which they hang is known), white bears at bear caves (where the caves are is not known), snakes
(in no table of the game that makes animals)."""
from __future__ import annotations

import logging
import math
import random

from . import animal_bodies, animals, habitat, wildlife
from .interest import HIDE, SHOW
from .life import Life, Resident
from .npc import FRAME_SECONDS, _wrap_degrees
from .population import APART, REST, WIDE
from .producer import try_out
from .small_game import Groups, Land, fox_of
from .. import switches

log = logging.getLogger("ds.lands")

SWITCH, PART = "ALTA_ANIMAL_LANDS", "animal_start"
WORDS = ("herds", "start", "rare")
PREY = 4                                 # OURS: groups within 500 m, as many as wildlife.DEFAULT has animals
HUNTERS = 0.5                            # READ: predators 1, large prey 2
AT_NIGHT = (1.75, 2.0)                   # READ: so much more a hunter counts by night, in danger 1 and above
FAR_ENOUGH = 25_000.0                    # READ: until they were once so far from their first place
LOOKS = 1.0                              # READ: seconds
ROW = 200.0                              # READ: units between two of a herd
SLACK = 200.0                            # OURS: so far from its place in the row a follower stays where it is
GROVE_SWITCH = "ALTA_GROVE_RARES"
NOT_FOR_NEW = ("bighorn", "bison")       # READ, ExcludeStatValues: STUI_AltaStat_IsNewbie. All hunters as well
DIRE = {3: (1, 3), 4: (1, 3)}            # READ: both dangers have DCR_AIPack_DireWolves_Tier4: one and none to two more
# READ: name -> (its weight beside the usual one, from which danger on)
RARE = {"deer": ("deer_white_stag_rare_spawn", 0.05, 1), "bear": ("bear_albino_rare_spawn", 0.6, 3),
        "boar": ("boar_giant_boar_rare_spawn", 0.075, 2), "cougar": ("black_panther_rare_spawn", 0.375, 3),
        "jaguar": ("black_panther_rare_spawn", 0.375, 3), "bison": ("great_bison_rare_spawn", 0.19, 2),
        "wolf": ("dire_wolf_feral_rare_spawn", 0.135, 3)}
WITH_IT = {"great_bison_rare_spawn": ("bison_tier4", 2, 3), "dire_wolf_feral_rare_spawn": ("wolf_tier4", 2, 3)}      # READ: who goes with it
# READ, the wandering pack: (kind, weight, least, most, from which danger on)
HERDS = (("deer", 10, 3, 5, 1), ("fox", 10, 3, 5, 1), ("rabbit", 10, 4, 8, 1), ("antelope", 10, 3, 5, 2), ("bison", 5, 2, 4, 2),
         ("bison", 5, 8, 12, 3), ("bighorn", 10, 3, 5, 2), ("elk", 10, 3, 5, 2))
HUNTING_HERDS = (("coyote", 20, 3, 5, 2), ("wolf", 20, 3, 5, 3), ("wolf", 20, 6, 10, 4), ("dire wolf", 5, 2, 3, 3))


def words() -> frozenset:
    """What is on. Empty: nothing, and nothing of this module is used."""
    if not switches.on(SWITCH, other=True):
        return frozenset()
    if switches.on(SWITCH):
        return frozenset(("kinds", *WORDS))
    named = {w.strip().lower() for w in switches.text(SWITCH).split(",") if w.strip()}
    if named - {"kinds", *WORDS}:
        log.warning("[LANDS] %s knows no %s: kinds, %s", SWITCH, ", ".join(sorted(named - {"kinds", *WORDS})), ", ".join(WORDS))
    return frozenset(named & {"kinds", *WORDS})


def enabled() -> bool:
    return bool(words())


def _limited(name: str, normal: float, least: float, most: float) -> float:
    try:
        value = switches.number(name, normal)
    except ValueError:
        value = math.nan
    if value != value:
        log.warning("[LANDS] %s=%s is not a number: %g is used", name, switches.text(name), normal)
        return normal
    return min(most, max(least, value))


# --- a herd that walks together ---------------------------------------------------------------------------------------------------
class Member(wildlife.Roamer):
    """One of several. `troop` is the same list for all of them; the first in it that lives leads, the others go where it goes."""
    RADIUS = 5_000.0                     # READ: a leader stays so near its first place

    def __init__(self, *args, troop: list, **kw) -> None:
        super().__init__(*args, **kw)
        self.troop = troop
        self.leads = not troop
        troop.append(self)

    def _next(self) -> None:
        first = next((one for one in self.troop if not one.dead), self)
        if first is self:
            if not self.leads:           # the one before it is dead: it leads from here on
                self.leads, self.home = True, self.steps[-1].b
            super()._next()
            return
        if not self.roam:
            super()._next()
            return
        last = self.steps[-1]
        start, here, yaw = last.start + last.seconds, last.b, last.yaw_b
        there = self._place_behind(first, start)
        self.home = here
        far, walk = math.dist(here, there), self.gait["walk"]
        if far > SLACK:
            speed, to = self.gait["walk_speed"], math.degrees(math.atan2(there[1] - here[1], there[0] - here[0]))
            turning = abs(_wrap_degrees(to - yaw)) / self.gait.get("turn_rate", 90.0)
            rounds = max(1, round((turning + far / speed) / walk["seconds"]))       # whole ones, as in animals.Animal._next
            while rounds * walk["seconds"] - turning < 1.0:
                rounds += 1
            far = (rounds * walk["seconds"] - turning) * speed
            c, s = math.cos(math.radians(to)), math.sin(math.radians(to))
            if all(self.ground.distance(here[0] + far * k / 8 * c, here[1] + far * k / 8 * s) < math.inf for k in range(1, 9)):
                self.steps.append(animals._Step(start, walk, rounds * walk["seconds"], here, (here[0] + far * c, here[1] + far * s),
                                                yaw, to, turning))
                return
        clip = self.random.choice([self.gait[k] for k in ("idle", "eat", "eat") if k in self.gait])
        self.steps.append(animals._Step(start, clip, clip["seconds"], here, here, yaw, yaw))

    def _place_behind(self, first, start: float) -> tuple:
        """Where it belongs when the leader has got to where it is going."""
        t = max(0.0, start + (self.start_frame - first.start_frame) * FRAME_SECONDS)       # in the leader's own time
        while t >= first.steps[-1].start + first.steps[-1].seconds:
            first._next()
        step = next((s for s in reversed(first.steps) if s.start <= t), first.steps[0])
        alive = [one for one in self.troop if not one.dead]
        return in_row(step.b, step.yaw_b, alive.index(self) - 1, len(alive) - 1)


def in_row(place, yaw: float, n: int, followers: int) -> tuple:
    """READ: the place of the n-th follower (from 0) behind a leader who stands there and looks this way."""
    wide = max(1, math.ceil(math.sqrt(followers)))
    back, side = (n // wide + 1) * ROW, (n % wide - (wide - 1) / 2) * ROW
    a = math.radians(yaw)
    return place[0] - back * math.cos(a) - side * math.sin(a), place[1] - back * math.sin(a) + side * math.cos(a)


# --- a new character's first steps ------------------------------------------------------------------------------------------------
class Start:
    """READ, DR_SuppressInitialPredators: True until they were once 250 m from where they began. A manager in life.Life."""

    def __init__(self, world) -> None:
        self.world, self.new, self.first, self.known = world, True, None, False
        self._next = 0.0

    def step(self, clock: float, x: float, y: float) -> None:
        if not self.new or not self.known or 0.0 <= self._next - clock <= LOOKS:
            return
        self._next = clock + LOOKS
        if self.first is None:
            self.first = tuple(float(v) for v in self.world.start_place()[:2])
        if math.dist(self.first, (x, y)) > FAR_ENOUGH:
            self.new = False
            log.info("[LANDS] the player has left the place where they began: hunters may come from now on")

    def dump(self) -> dict:
        return {"new": self.new, "first": list(self.first) if self.first else None}

    def load(self, value) -> None:
        new, first = value["new"], value.get("first")
        if not isinstance(new, bool) or first is not None and not (len(first) == 2 and all(math.isfinite(v) for v in first)):
            raise ValueError("this is not what was saved")
        self.new, self.first = new, None if first is None else (float(first[0]), float(first[1]))


# --- who is born ------------------------------------------------------------------------------------------------------------------
class Lands:
    def __init__(self, life: Life, ground, start, seed: int = 0) -> None:
        from . import birds, predators
        self.life, self.ground, self.land = life, ground, Land(life.world, ground, start)
        self.rng, self.words, self._made = random.Random(f"{seed} lands"), words(), {}
        self.odds = _limited("ALTA_RARE_ODDS", 1.0, 0.0, 10_000.0) if "rare" in self.words else 0.0
        self.share = _limited("ALTA_HERD_SHARE", 0.25, 0.0, 1.0) if "herds" in self.words else 0.0
        self.most = int(_limited("ALTA_HERD_SIZE", 5, 1, 12))
        self.small = birds.enabled()                        # rabbits and foxes: only where they live at all
        self.start = Start(life.world) if "start" in self.words else None
        self.inner = SHOW + Member.RADIUS + 1_000.0         # so far away nobody is seen to be born
        tiers = (1, 2, 3, 4)
        names = {habitat.recipe(kind, {"tier": t}) for kind, one in habitat.KINDS.items() if one.group in ("large prey", "predators") for t in tiers}
        names |= {f"deer_stag_tier{t}" for t in tiers} | {f"elk_bull_tier{t}" for t in tiers} | {"dire_wolf_tier4"}
        if self.share and self.small:
            names |= {"rabbit_base", *(f"fox_{c}_regional_color_variant" for c in ("red", "grey", "kit"))}
        if self.odds:
            names |= {row[0] for row in RARE.values() if animal_bodies.drawn(row[0])}
        self._know(sorted(names))
        self.prey = Groups(life.grid, PREY, self.some_prey, ground.usable, rng=random.Random(f"{seed} large prey"), first_inner=2_000.0,
                           inner=self.inner, radius=WIDE, leaves=self.leaves, apart=APART, rest=REST)
        self.managers = [self.start] if self.start else []
        self.managers.append(self.prey)
        if predators.enabled():                             # without ALTA_ANIMAL_ATTACK a wolf would only walk about
            self.hunters = _ByHour(life.grid, 1, self.some_hunters, ground.usable, rng=random.Random(f"{seed} hunters"),
                                   first_inner=self.inner, inner=self.inner, radius=WIDE, leaves=self.leaves, apart=APART, rest=REST)
            self.hunters.wanted = self.hunters_here
            self.managers.append(self.hunters)

    def _know(self, names) -> None:
        """What is wrong with one shows now; then the others live on without it."""
        from . import spawns
        for name in names:
            try:
                spawn, = spawns.parse_spawns(name + "+")
                recipe = spawns.RECIPES[spawn.recipe]
                creature = animals.creature_of(recipe)
                if creature is None or animals.scripts(recipe) is None:
                    raise ValueError("it has no body that can be drawn")
                try_out(spawns.build_entities([spawn]))
                self._made[name] = spawn, creature, animals.gait_of(creature), animals.posed(recipe)
            except Exception as ex:  # noqa: BLE001 - one kind must not keep the others away
                log.warning("[LANDS] no %s: %s: %s", name, type(ex).__name__, ex)

    # -- the choice --
    def is_new(self) -> bool:
        return self.start is not None and self.start.new

    def hunters_here(self, x: float, y: float) -> int:
        facts = self.land.facts(x, y)
        return max(1, round(PREY * HUNTERS * (AT_NIGHT[facts.get("tier", 1) > 1] if facts.get("night") else 1.0)))

    def hunters_share(self, facts: dict) -> float:
        """READ STUI_CritterSpawnTable_Large: predators 1, more by night, to large prey 2."""
        weight = AT_NIGHT[facts.get("tier", 1) > 1] if facts.get("night") else 1.0
        return weight / (2.0 + weight)

    def in_grove(self, x: float, y: float) -> bool:
        """Is this a night of ancient trees, and here? False without ALTA_GROVE_RARES."""
        if not switches.on(GROVE_SWITCH) or self.is_new():
            return False
        from . import ancient_trees
        return ancient_trees.tonight(self.life.world, x, y)

    def grove_party(self, x: float, y: float) -> list[str]:
        """The recipes of the hunters that come there in such a night; [] when none suits the place."""
        from .ancient_trees import HUNTERS as weights
        facts = dict(self.land.facts(x, y))
        tier = facts.get("tier", 1)
        facts["tier"] = tier = min(tier + 1, 4) if tier > 1 else tier
        rows = []
        for kind, weight in weights.items():
            if kind == "coyote" and tier != 1:
                continue
            here = {**facts, "night": False} if kind == "bear" else facts        # READ: only the table of every day has bears by day alone
            rows.append((weight * habitat.fit(kind, here).score, kind))
        kind = self.pick(rows)
        return self.party(kind, facts) if kind else []

    def pick(self, rows: list):
        """One of [(weight, what)]; None when none has any."""
        rows = [row for row in rows if row[0] > 0]
        return self.rng.choices([r[1] for r in rows], [r[0] for r in rows])[0] if rows else None

    def kind(self, group: str, facts: dict) -> str | None:
        new = self.is_new()
        return self.pick([(one.weight * habitat.fit(kind, facts).score, kind) for kind, one in habitat.KINDS.items()
                          if one.group == group and one.weight and not (new and kind in NOT_FOR_NEW)])

    def one_of(self, kind: str, facts: dict, rare: bool = True) -> str:
        """The recipe of one animal of this kind for a place."""
        tier, usual = facts.get("tier", 1), habitat.recipe(kind, facts)
        rows = [(100.0, usual)]
        if kind == "deer":
            rows = [(33.0, f"deer_stag_tier{tier}"), (66.0, usual)]
        elif kind == "elk":
            rows = [(0.0 if tier == 1 and self.is_new() else 40.0, f"elk_bull_tier{tier}"), (60.0, usual)]
        if rare and kind in RARE:
            name, weight, first = RARE[kind]
            if tier >= first and name in self._made and not (self.is_new() and kind != "deer"):
                rows.append((weight * self.odds, name))
        return self.pick([row for row in rows if row[1] in self._made]) or usual

    def party(self, kind: str, facts: dict) -> list[str]:
        """The recipes of all that are born together, the first of them leads."""
        tier, rng = facts.get("tier", 1), self.rng
        if kind == "wolf" and tier >= 3 and "dire_wolf_tier4" in self._made and rng.random() < (0.04 if tier == 3 else 0.06):       # READ: 4 to 96, 6 to 94
            return ["dire_wolf_tier4"] * rng.randint(*DIRE[min(tier, 4)])
        first = self.one_of(kind, facts)
        if first in WITH_IT:
            with_it, least, most = WITH_IT[first]
            return [first] + [with_it] * rng.randint(least, most)
        return [first] * rng.randint(*wildlife.PACKS.get((kind.capitalize(), tier), (1, 1)))

    def herd(self, table, facts: dict) -> list[str]:
        """The recipes of a wandering herd for this place; [] when none suits it."""
        tier = facts.get("tier", 1)
        rows = []
        for kind, weight, least, most, first in table:
            of = "wolf" if kind == "dire wolf" else kind
            if tier >= first and (self.small or kind not in ("fox", "rabbit")):
                rows.append((weight * habitat.fit(of, facts).score, (kind, least, most)))
        found = self.pick(rows)
        if found is None:
            return []
        kind, least, most = found
        many = min(self.most, self.rng.randint(least, most))
        if kind == "dire wolf":
            return ["dire_wolf_tier4"] * many
        if kind == "fox":
            return [fox_of(facts)] * many
        return [self.one_of(kind, facts, rare=False) for _ in range(many)]

    # -- the birth --
    def some_prey(self, x: float, y: float, clock: float, near: bool = False) -> list[Resident]:
        facts = self.land.facts(x, y)
        names = self.herd(HERDS, facts) if not self.is_new() and self.rng.random() < self.share else []
        if not names:
            kind = self.kind("large prey", facts)
            names = self.party(kind, facts) if kind else []
        return self._born(names, x, y, clock, None if near else self.prey)

    def some_hunters(self, x: float, y: float, clock: float, near: bool = False) -> list[Resident]:
        if self.is_new():
            return []
        if near and self.in_grove(x, y):
            return self._born(self.grove_party(x, y), x, y, clock, None)
        facts = self.land.facts(x, y)
        names = self.herd(HUNTING_HERDS, facts) if self.rng.random() < self.share / 2 else []
        if not names:
            kind = self.kind("predators", facts)
            names = self.party(kind, facts) if kind else []
        return self._born(names, x, y, clock, None if near else self.hunters)

    def _born(self, names: list, x: float, y: float, clock: float, manager) -> list[Resident]:
        """`manager` None: animals_near.py asks, which has looked itself that nobody sees it."""
        from . import predators
        names = [name for name in names if name in self._made]
        ground, rng = self.ground, self.rng
        if not names or not all(ground.usable(x + r * math.cos(a), y + r * math.sin(a)) for r in (wildlife.Roamer.RADIUS,)
                                for a in (math.tau * k / 8 for k in range(8))):
            return []
        if any(predators.nature_of(self._made[name][1]) is not None for name in names) and manager is not None and manager._at is not None \
                and math.dist(manager._at, (x, y)) < self.inner:
            return []                                       # what can hurt them is never born in sight, a bison neither
        out, herd, troop, yaw = [], object(), [], rng.uniform(-180.0, 180.0)
        for n, name in enumerate(names):
            px, py = (x, y) if n == 0 else in_row((x, y), yaw, n - 1, len(names) - 1)
            if n and not ground.usable(px, py):
                continue
            spawn, creature, gait, posed = self._made[name]
            args = ((px, py, ground(px, py)), yaw, gait, rng.getrandbits(32), int(clock / FRAME_SECONDS), ground, creature,
                    animals.size_of(creature, spawn))
            mover = wildlife.Roamer(*args) if len(names) == 1 else Member(*args, troop=troop)
            mover.herd = herd
            out.append(Resident(spawn, mover, creature.get("health"), posed))
        return out

    def leaves(self, resident, clock: float) -> bool:
        """Its hour is over (a wolf by day, a bison by night), and it is neither afraid of anybody nor after them."""
        mover, kind = resident.mover, _kind_of(resident.spawn.recipe)
        if kind is None or mover.dead or mover.mind is not None and mover.mind.phase != "calm":
            return False
        player = self.life.world.player
        if player is not None and math.dist(resident.where(clock)[0][:2], player.position[:2]) <= HIDE:
            return False                                    # not before their eyes
        rows = [r for r in habitat.KINDS[kind].rows if any(f == "night" for f, *_ in r.when)]
        if not rows:
            return False
        facts = {**habitat.ASSUME, **self.land.facts(*mover.home)}
        return any(all(f in facts and habitat.TESTS[test](facts[f], value) for f, test, value in r.when) for r in rows)


def _kind_of(name: str) -> str | None:
    for word, kind in (("dire_wolf", "wolf"), ("deer_", "deer"), ("elk_", "elk"), ("fox_", "fox")):        # stags, bulls and coloured foxes are in no row of habitat.KINDS
        if name.startswith(word):
            return kind
    return next((k for k, row in RARE.items() if row[0] == name), None) or habitat.kind_of(name)


class _ByHour(Groups):
    """How many it keeps depends on the hour and the danger where the player is."""
    wanted = None

    def step(self, clock: float, x: float, y: float) -> None:
        if clock >= self._next_scan:
            self.count = self.wanted(x, y)
        super().step(clock, x, y)


def settle(life: Life, ground, start, seed: int = 0) -> list[str]:
    """Let them live in the world, in the place of wildlife.DEFAULT and HUNTERS -> what the log says of it."""
    lands = Lands(life, ground, start, seed)
    life.managers += lands.managers
    life.world.animal_lands = lands
    said = [f"{PREY} groups of large prey by the game's own tables"]
    return said + (["hunters, one group for two of prey"] if len(lands.managers) > (2 if lands.start else 1) else [])


def joined(server) -> None:
    """A join: is this a new character? Its value is saved with it. Nothing without the switches."""
    world = server.world
    animal_bodies.joined(world)
    lands = getattr(world, "animal_lands", None)
    if not enabled() or lands is None or lands.start is None or getattr(world, "life", None) is not lands.life:
        return
    from . import progress_save
    start = lands.start
    keeper = getattr(server, "keeper", None)
    if keeper is not None:                                  # a world that was kept knows the character before; the save knows this one
        start.first, start.new = None, getattr(keeper, "noted", None) is None       # an older save without this value: not new (READ, the default)
    progress_save.keep(progress_save.character_register(server), PART, start.dump, start.load)
    start.known = True
    log.info("[LANDS] %s", "a new character: no hunters until they were 250 m from here" if start.new else "hunters may come")
