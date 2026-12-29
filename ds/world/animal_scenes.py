"""Small scenes with animals, in the place of a camp or at one (swarm 13, round 2, worker 1; 25 December 2026). NOT SEEN in the game yet.

    ALTA_ANIMAL_SCENES=feast,birds,trappers      words; 1 = all; nothing without it. Needs ALTA_ZONES=1 with its camps

  feast      READ DCR_Vignette_PredatorParty: a dead deer, elk, antelope (1 each), bighorn or bison (0.5) lies there and beasts of prey stand round
             it and eat: by day one to four coyotes (1), a bear (0.05 in danger 2, 0.15 above), or two to four vultures that circle (0.5); by night two
             to four wolves (1, from danger 2) or one to three dire wolves (0.1, from danger 3); at any time a bobcat (0.5), a mountain lion or a
             jaguar (0.1). It counts as much as one kind of camp (weight 1 beside 1 for each). READ DR_AIBehavior_OOC_CritterFeastOnLeash: who
             has fought does not go back to eating. Needs ALTA_ANIMAL_WAYS with feed and hunt. The body can be skinned like any other
  birds      READ DCR_Vignette_BirdParty: two to four eagles sit within 3 m of a heap of bones; they fly off as any bird does. The bones give 3 or 4 bone
             (READ LootTable_ResourceNode_Bone_Large). UNKNOWN which table of the game asks for it: by day, with half a camp's weight, is OURS.
             Needs ALTA_SMALL_GAME
  trappers   READ APM_Vignette_AnimalTrappers: an animal of CritterSpawnTable_Placed_New in a cage. The cage is a form that was never sent, so it is left
             out; OURS: the animal is tied up where the cage would stand: it cannot run, and is free when the last trapper is dead.
             Only prey (OURS: nobody ties up a bear)
OURS: which danger has which kind is habitat.py's list (a bobcat from danger 2), and a scene ends as a camp does: 195 m away (encounters.LEFT).
Not made: the eating sound (a loop nothing could stop), the cage, its door and lock. Not saved, like a posse.
No new form: animals, bodies, a mesh on the ground (script 36, SEEN) and loot. /event feast, birds or trappers makes one near the player."""
from __future__ import annotations

import logging
import math
import random
from dataclasses import replace

from . import animals
from .encounters import Camp
from .npc import FRAME_SECONDS
from .world_events import Event
from .. import switches

log = logging.getLogger("ds.events.animals")

SWITCH, WORDS = "ALTA_ANIMAL_SCENES", ("feast", "birds", "trappers")
DAY, NIGHT, ANY = 0, 1, None
#          recipe word   weight  when  dangers  how many      READ
PARTY = (("coyote", 1.0, DAY, (1, 9), (1, 4)), ("bear", 0.05, DAY, (2, 2), (1, 1)), ("bear", 0.15, DAY, (3, 9), (1, 1)),
         ("jaguar", 0.1, ANY, (3, 9), (1, 1)), ("cougar", 0.1, ANY, (3, 9), (1, 1)), ("bobcat", 0.5, ANY, (2, 9), (1, 1)),
         ("dire_wolf", 0.1, NIGHT, (3, 9), (1, 3)), ("wolf", 1.0, NIGHT, (2, 9), (2, 4)), ("vulture", 0.5, DAY, (1, 9), (2, 4)))
CARCASS = {"deer": 1.0, "elk": 1.0, "antelope": 1.0, "bighorn": 0.5, "bison": 0.5}                 # READ
CAUGHT = {"deer": (1, 1), "antelope": (1, 1), "raccoon": (1, 2), "rabbit": (2, 3), "fox": (1, 2), "tortoise": (1, 1), "elk": (1, 1)}      # READ, 1 each
SITS = 160.0                                             # OURS: how far from the middle of the body they stand (animal_hunt.REACHES 190)
EAGLES, ROUND, BONES, BONE_MESH = (2, 4), (120.0, 300.0), (3, 4), 10064          # READ; the mesh is SM_Gameplay_Bones_A of the dictionary
BIRDS_WEIGHT = 0.5                                       # OURS
CAGE = 200.0, 200.0                                      # READ: where the cage stands in the trappers' camp
LAIN = 8.0                                               # seconds: so long ago it fell, for whoever comes


def words() -> frozenset:
    named = frozenset(w.strip() for w in switches.text(SWITCH).lower().split(","))
    return frozenset(WORDS) if any(switches.is_on(w) for w in named) else named & frozenset(WORDS)


class Tied(animals.Animal):
    """One that cannot leave its place while `tied`; all else is as ever."""
    tied = True

    def plan_run(self, *a, **k) -> list:
        return [] if self.tied else super().plan_run(*a, **k)


class Scene(Event):
    """One at a time of each sort. In the place of a camp it is a camp to encounters.Camps, which takes it away again."""
    exclusive = False

    def __init__(self, hub) -> None:
        super().__init__(hub)
        self.camp: Camp | None = None

    combat = property(lambda self: getattr(self.hub.server, "combat", None))
    phase = property(lambda self: "on" if self.camp is not None else "", lambda self, value: None)

    def _camps(self):
        return next(iter(self.hub.camps()), None)

    def missing(self) -> str:
        return "" if self._camps() is not None else f"the {self.name} needs ALTA_ZONES=1 and its camps"

    def joined(self) -> None:
        camps = self._camps()
        if camps is not None and self not in camps.scenes:
            camps.scenes.append(self)

    # -- HOOK encounters.Camps._make --
    def weight(self, facts: dict) -> float:
        return 0.0

    def takes(self, camps, x: float, y: float, tier: int, kinds: int) -> bool:
        """The dice of DataPicker_Vignette: is it this one and not one of so many kinds of camps? And there it stands."""
        if self.camp is not None or self.missing():
            return False
        facts = self.facts(camps, x, y)
        mine = self.weight(facts)
        return mine > 0 and camps.rng.random() * (mine + kinds) < mine and self._build(camps, (x, y), facts)

    def _build(self, camps, middle: tuple, facts: dict) -> bool:
        raise NotImplementedError

    def facts(self, camps, x: float, y: float) -> dict:
        from . import habitat
        return camps.land.facts(x, y, habitat.now(self.world))

    # -- its animals --
    def frame(self) -> int:
        return max(1, self.world.producer.frame_index + 1) + getattr(self.world, "frames_ahead", 0)

    def animal(self, camps, key: str, x: float, y: float, yaw: float, herd=None, make=None, dead: bool = False) -> int:
        """One of this recipe there -> its number. ValueError: no room."""
        from . import birds
        from .encounters import _animal
        from .life import Resident
        spawn, creature, gait, posed = _animal(key)
        ground, frame = camps.land.ground, self.frame()
        born = max(1, frame - int(2 * LAIN / FRAME_SECONDS)) if dead else frame
        where, seed, size = (x, y, ground(x, y)), camps.rng.getrandbits(32), animals.size_of(creature, spawn)
        bird = birds.maker(creature)
        mover = (bird(where, yaw, gait, seed, born, False, ground, creature, size) if bird
                 else (make or animals.Animal)(where, yaw, gait, seed, born, False, ground, creature, size))
        mover.herd = herd
        if dead:
            mover.die(max(1, frame - int(LAIN / FRAME_SECONDS)))
        thing = self.world.add_thing(replace(spawn, location=mover.at(frame)[0], yaw=yaw), health=None if dead else creature.get("health"))
        Resident(spawn, mover, None, posed).drive(thing.entity)
        if dead:
            thing.health = 0.0
            if self.combat is not None:
                self.combat.dead.add(thing.number)
        return thing.number

    def _stands(self, camps, name: str, middle: tuple, those: list, scenery: list, chest=None) -> bool:
        # Danger 1 in the camp's own row: bandit_camps.py sends nobody to help where the danger is 1
        self.camp = camp = Camp(name, middle, 1, those, chest)
        camp.over_says, camp.scenery = "", scenery
        camps.camp = camp
        camps.stand.append(camp)
        return True

    def _give_back(self, numbers) -> bool:
        for number in numbers:
            self.world.remove_thing(number)
        return False

    # -- four times a second --
    def step(self, dt: float, x: float, y: float) -> None:
        camps = self._camps()
        if self not in camps.scenes:
            camps.scenes.append(self)
        if self.camp is not None and self.camp not in camps.stand:           # left behind: Camps took it out of the world
            self.camp = None
        if self.camp is not None:
            self._look(camps)

    def _look(self, camps) -> None:
        pass

    def stop(self) -> None:
        camps, camp, self.camp = self._camps(), self.camp, None
        if camp is None:
            return
        for number in (*camp.men, *camp.scenery, camp.chest):
            if number is not None and self.world.remove_thing(number) and camps is not None and camps.loot is not None:
                camps.loot.boxes.pop(number, None)
        if camps is not None and camp in camps.stand:
            camps.stand.remove(camp)
            if camps.camp is camp:
                camps._pause(getattr(self.world, "life_clock", self.world.clock))

    def start(self, x: float, y: float) -> str:
        """/event: one on the first good ground from 60 m on."""
        camps = self._camps()
        if self.camp is not None or camps.camp is not None:
            raise ValueError("there is a camp or a scene near you already: go 200 m away from it first")
        for far in range(6_000, 14_000, 1_000):
            for n in range(12):
                p = x + far * math.cos(math.tau * n / 12), y + far * math.sin(math.tau * n / 12)
                if not camps._why_not(*p) and self._build(camps, p, self.facts(camps, *p)):
                    from .outposts import way
                    return f"{self.says()} {far / 100:.0f} m to the {way((x, y), p)}."
        raise ValueError(f"there is no good place for a {self.name} near you now")

    def dump(self) -> dict:
        return {}                                        # like a posse: it is not kept

    def load(self, saved: dict) -> None:
        pass


def _named(key: str) -> str:
    from .animals import creature_of
    from .spawns import RECIPES
    return str((creature_of(RECIPES[key]) or {}).get("name") or key).split(" (")[0]


class Feast(Scene):
    name, word = "predator feast", "feast"

    def __init__(self, hub) -> None:
        super().__init__(hub)
        self.body, self.fought = 0, set()

    def missing(self) -> str:
        from . import animal_ways
        why = super().missing()
        return why or ("" if self.combat is not None and {"hunt", "feed"} <= animal_ways.words() else
                       "beasts at a carcass need ALTA_ANIMAL_WAYS with hunt and feed, and ALTA_COMBAT")

    def rows(self, facts: dict) -> dict:
        """{(recipe, least, most): weight} of who may eat here."""
        from . import birds, habitat, spawns
        tier, night, out = facts.get("tier", 1), bool(facts.get("night")), {}
        for word, weight, when, (low, high), many in PARTY:
            if when is not ANY and when != night or not low <= tier <= high:
                continue
            if word == "vulture":
                key = "vulture_kettle"
                if birds.maker(animals.creature_of(spawns.RECIPES[key])) is None:
                    continue
            else:
                kind = word.replace("dire_", "")
                key = f"{word}_tier{tier}"
                if key not in spawns.RECIPES or habitat.fit(kind, facts).score <= 0:
                    continue
            out[(key, *many)] = weight
        return out

    def bodies(self, facts: dict) -> dict:
        from . import habitat
        return {habitat.recipe(kind, facts): w for kind, w in CARCASS.items() if habitat.fit(kind, facts).score > 0}

    def weight(self, facts: dict) -> float:
        return 1.0 if self.rows(facts) and self.bodies(facts) else 0.0

    def _build(self, camps, middle: tuple, facts: dict) -> bool:
        rows, bodies, rng = self.rows(facts), self.bodies(facts), camps.rng
        if not rows or not bodies:
            return False
        key, least, most = rng.choices(list(rows), list(rows.values()))[0]
        carcass, count, turn, made = rng.choices(list(bodies), list(bodies.values()))[0], rng.randint(least, most), rng.uniform(0.0, math.tau), []
        herd = object()
        try:
            made.append(self.animal(camps, carcass, *middle, rng.uniform(-180.0, 180.0), dead=True))
            for n in range(count):
                a = turn + math.tau * n / count
                r = SITS if key != "vulture_kettle" else rng.uniform(0.0, 1_500.0)
                p = middle[0] + r * math.cos(a), middle[1] + r * math.sin(a)
                made.append(self.animal(camps, key, *p, (math.degrees(a) + 360.0) % 360.0 - 180.0, herd))
        except Exception as ex:  # noqa: BLE001 - no room: fewer of them; nobody at all is no scene
            log.info("[SCENE] %d of %d have room at the carcass: %s: %s", max(0, len(made) - 1), count, type(ex).__name__, ex)
            if len(made) < 2:
                return self._give_back(made)
        self.body, self.fought, self.kind = made[0], set(), (_named(key), _named(carcass), len(made) - 1)
        log.info("[SCENE] %d %s at a dead %s at %.0f, %.0f", len(made) - 1, key, carcass, *middle)
        return self._stands(camps, self.name, middle, made[1:], [made[0]])

    def _look(self, camps) -> None:
        """Who knows of nobody eats; animal_hunt.py does the eating."""
        from .animal_ways import own
        things = self.world.things
        if self.body not in things or self.body not in self.combat.dead:
            return                                       # skinned: they are wild animals like any other
        for number in self.camp.men:
            mover = getattr(things[number].entity, "animal", None) if number in things else None
            mind = getattr(mover, "mind", None)
            if mind is None or mover.dead or not hasattr(mind, "began") or number in self.fought:
                continue
            if mind.phase not in ("calm", "feed") or mind.at is not None:
                self.fought.add(number)                  # READ: once in combat it does not go on
            elif mind.phase == "calm":
                own(mind).meal = self.body, math.inf
                mind.phase, mind.began = "feed", self.world.clock

    def says(self) -> str:
        if self.camp is None:
            return "Beasts at a carcass: none now; they come in the place of a camp."
        beast, body, count = self.kind
        return f"Beasts at a carcass: {count} x {beast} at a dead {body}."


class Birds(Scene):
    name, word = "bird gathering", "birds"

    def missing(self) -> str:
        from . import birds, spawns
        why = super().missing()
        return why or ("" if birds.maker(animals.creature_of(spawns.RECIPES["eagle_stationary_new"])) is not None
                       else "the gathering of birds needs ALTA_SMALL_GAME=1")

    def weight(self, facts: dict) -> float:
        from . import habitat
        return BIRDS_WEIGHT if habitat.fit("eagle", facts).score > 0 else 0.0

    def _build(self, camps, middle: tuple, facts: dict) -> bool:
        from . import loot, prompts
        if not self.weight(facts):
            return False
        ground, rng, made, bones = camps.land.ground, camps.rng, [], None
        try:
            place = (*middle, ground(*middle))
            spawn, yaw = loot._spawn(loot.BAG_CARRIER, loot.placed(BONE_MESH), place, rng.uniform(-180.0, 180.0)), rng.uniform(0.0, math.tau)
            if camps.loot is None:
                made.append(self.world.add_thing(spawn).number)
            else:
                bones = camps.loot._add(spawn, loot.Box("Bones", holds={"bone": rng.randint(*BONES)}))
                camps.loot.boxes[bones].of_camp = True
                camps.loot.boxes[bones].untouched = dict(camps.loot.boxes[bones].holds)      # local_world.py: not saved while it is
                prompts.show(self.world, bones, "body")
                made.append(bones)
            count = rng.randint(*EAGLES)
            for n in range(count):
                a, r = yaw + math.tau * (n + rng.uniform(-0.2, 0.2)) / count, rng.uniform(*ROUND)
                p = middle[0] + r * math.cos(a), middle[1] + r * math.sin(a)
                made.append(self.animal(camps, "eagle_stationary_new", *p, (math.degrees(a) + 360.0) % 360.0 - 180.0))
        except Exception as ex:  # noqa: BLE001
            log.info("[SCENE] no more room at the bones for %d birds: %s: %s", len(made) - 1, type(ex).__name__, ex)
            if len(made) < 2:
                if bones is not None:
                    camps.loot.boxes.pop(bones, None)
                return self._give_back(made)
        log.info("[SCENE] %d eagles at a heap of bones at %.0f, %.0f", len(made) - 1, *middle)
        return self._stands(camps, self.name, middle, made[1:], [] if bones is not None else made[:1], bones)

    def _look(self, camps) -> None:
        frame = self.frame()
        for number in self.camp.men:
            thing = self.world.things.get(number)
            mover = getattr(thing.entity, "animal", None) if thing is not None else None
            if mover is not None and mover.over(frame):  # it has flown away
                self.world.remove_thing(number)

    def says(self) -> str:
        if self.camp is None:
            return "A gathering of birds: none now; it comes in the place of a camp."
        return f"A gathering of birds: {sum(n in self.world.things for n in self.camp.men)} eagles at a heap of bones."


class Trappers(Scene):
    name, word = "trappers' catch", "trappers"

    def __init__(self, hub) -> None:
        super().__init__(hub)
        self.seen: dict = {}                             # id of a camp -> (the camp, the numbers of what they have caught)

    camp = property(lambda self: next((c for c, those in self.seen.values() if those), None) if hasattr(self, "seen") else None,
                    lambda self, value: None)

    def step(self, dt: float, x: float, y: float) -> None:
        camps = self._camps()
        for mark in [m for m, (camp, _) in self.seen.items() if camp not in camps.stand]:
            del self.seen[mark]
        for camp in camps.stand:
            if camp.name == "trappers" and id(camp) not in self.seen:
                self.seen[id(camp)] = camp, self._tie(camps, camp) if camp.men else []
            elif id(camp) in self.seen and (camp.over or not camps.alive(camp)):
                self._free(camp)

    def joined(self) -> None:
        """Camps does not have to ask: the trappers are a kind of camp already."""

    def _tie(self, camps, camp) -> list:
        from . import habitat
        turn = math.radians(random.Random(f"{camp.middle}").uniform(-180.0, 180.0))        # as encounters.Camps._build
        x = camp.middle[0] + CAGE[0] * math.cos(turn) - CAGE[1] * math.sin(turn)
        y = camp.middle[1] + CAGE[0] * math.sin(turn) + CAGE[1] * math.cos(turn)
        facts = self.facts(camps, x, y)
        kinds = [k for k in CAUGHT if habitat.fit(k, {**facts, "night": k == "raccoon"}).score > 0]
        if not kinds or not camps._good(x, y):
            return []
        kind, those, herd = camps.rng.choice(kinds), [], object()
        for n in range(camps.rng.randint(*CAUGHT[kind])):
            try:
                a = camps.rng.uniform(0.0, math.tau)
                key = habitat.recipe(kind, facts)
                if kind == "fox":
                    from .small_game import fox_of
                    key = fox_of(facts)
                those.append(self.animal(camps, key, x + 50.0 * n * math.cos(a), y + 50.0 * n * math.sin(a), math.degrees(a) % 360.0 - 180.0, herd, Tied))
            except Exception as ex:  # noqa: BLE001 - no room: the trappers have caught nothing
                log.info("[SCENE] no room for what the trappers caught: %s: %s", type(ex).__name__, ex)
                break
        camp.scenery = camp.scenery + those              # it goes with the camp
        if those:
            log.info("[SCENE] the trappers have caught %d x %s", len(those), kind)
        return those

    def _free(self, camp) -> None:
        for number in self.seen[id(camp)][1]:
            thing = self.world.things.get(number)
            mover = getattr(thing.entity, "animal", None) if thing is not None else None
            if isinstance(mover, Tied) and mover.tied:
                mover.tied = False
                log.info("[SCENE] nobody holds the %s (entity %d) any more", thing.key, number)

    def stop(self) -> None:
        for camp, those in self.seen.values():
            for number in those:
                self.world.remove_thing(number)
                if number in camp.scenery:
                    camp.scenery.remove(number)
            those.clear()

    def start(self, x: float, y: float) -> str:
        camps = self._camps()
        if camps.camp is not None:
            raise ValueError("somebody has a camp near you already: go 200 m away from it first")
        if not camps.beside("trappers", x, y):
            raise ValueError("there is no good ground for the trappers near you")
        self.step(0.0, x, y)
        return self.says()

    def says(self) -> str:
        camp = self.camp
        return f"The trappers have caught {len(self.seen[id(camp)][1])} animal(s)." if camp is not None else "No trappers with a catch now."


SCENES = {"feast": Feast, "birds": Birds, "trappers": Trappers}


def kinds() -> list:
    """For world_events.joined: [(is it on, the event)]"""
    chosen = words()
    return [(word in chosen, SCENES[word]) for word in WORDS]
