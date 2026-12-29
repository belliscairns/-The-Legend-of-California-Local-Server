"""Animals that live around the player and wander about. ALTA_WILDLIFE="doe*16" (or "doe*12|horse*4"): a name of
data/creatures.json and how many live within 500 metres of the player (250 until 24 December 2026). "1" is DEFAULT. Off by default.

Body, clips, speeds and the walking itself are those of animals.py; where they stand comes from the game's own height map
(terrain.py)."""
from __future__ import annotations

import logging
import math
import random

from . import animals, terrain
from .interest import SHOW, SPARE_BITS
from .life import Life, Resident
from .npc import FRAME_SECONDS
from .population import REST, WIDE, Population, room_between
from .producer import try_out

log = logging.getLogger("ds.wildlife")

# No horses since 23 December (the owner: a horse is bought at the stables). They stand there: townsfolk.py.
# Four of the kind of the region: deer on the two coasts, elk in the north and the Sierra Nevada, antelope in the Central Valley and
# the Mojave (READ, habitat.KINDS). One at a time and far apart, so that a hunt is a hunt (the owner, 24 December).
DEFAULT = "doe*4;elk_cow_tier1*4;antelope_tier1*4"
# With ALTA_ANIMAL_ATTACK (predators.py): at most so many of each, where and when the game has them (READ, habitat.KINDS): coyotes from the
# start on, by night only in the calmest areas; boars in the woods; wolves by night and bears by day from danger 2 on, cougars in the
# mountains from 3 on. The numbers are ours: about one hunter for two large prey (READ, encounters.py).
HUNTERS = "coyote_tier1*1;boar_tier1*2;wolf_tier2*2;bear_tier2*1;cougar_tier3*1"
MOST = 500                                # of one kind
# Born together, by the game's folder. The original makes every large prey one at a time (READ: MinCount and MaxCount 1).
HERDS = {"Horse": (2, 5)}
PACKS = {("Coyote", 3): (1, 2), ("Coyote", 4): (1, 4), ("Wolf", 3): (1, 2), ("Wolf", 4): (1, 3)}       # READ DCR_AIPack_*, by tier
HERD_SPREAD = 1_000.0


class Roamer(animals.Animal):
    """An animal that goes farther than the one of ALTA_SPAWNS, which is made to be watched for a moment."""
    RADIUS = 2_500.0

    def __init__(self, home, yaw, gait, seed, start_frame, ground, creature=None, size=1.0) -> None:
        self.FIRST_STAND = random.Random(seed).uniform(1.0, 15.0)          # a herd does not set off in step
        super().__init__(home, yaw, gait, seed, start_frame, roam=animals.way() == "wander", heights=ground,
                         creature=creature, size=size)


def parse(item: str) -> tuple[object, int]:
    """(spawns.Spawn, how many) for one kind, "doe*16"."""
    from . import people, spawns
    name, _, count = item.partition("*")
    count = count.strip() or "16"
    if "@" in name or "~" in name or not count.isdecimal() or not 0 < int(count) <= MOST:
        raise ValueError(f"one kind is a name and a whole number from 1 to {MOST}, like doe*16; put ; between two kinds")
    spawn, = spawns.parse_spawns(name if "+" in name else name.strip() + "+")
    recipe = spawns.RECIPES[spawn.recipe]
    if recipe.guid in people.table()["by_guid"]:
        raise ValueError("people cannot live in the wild yet: they have no walk")
    if animals.way() == "off":
        raise ValueError("ALTA_ANIMALS is off")
    if animals.scripts(recipe) is None:
        raise ValueError("it has no body that can be drawn (animals.py)")
    return spawn, int(count)


def home_of(name: str, start, night=None) -> object:
    """home(x, y): does this kind live there? By region, danger, forest, snow and so on, from habitat.KINDS. None: no maps, or no row for
    it. `night()`: is it night now? With it the hour counts as well."""
    from . import habitat, zones
    kind, areas = habitat.kind_of(name), zones.Zones.load(start)
    if kind is None or areas is None:
        return None
    marks = habitat.Marks.load(zones.DATA / "habitat_map.bin")
    of_place = {"zone", "tier", "biome", "waterside"} | ({"night"} if night else set())        # height and slope are the ground's business
    rows = [r for r in habitat.KINDS[kind].rows if r.factor == 0.0 and {f for f, *_ in r.when} <= of_place]

    def home(x: float, y: float) -> bool:
        facts = {**areas.facts(x, y), **(marks.facts(x, y) if marks else {}), **({"night": night()} if night else {})}
        return "zone" in facts and not any(all(f in facts and habitat.TESTS[test](facts[f], value) for f, test, value in r.when)
                                           for r in rows)
    return home


def populate(life: Life, spawn, count: int, ground, seed: int = 0, home=None, hunts: bool = False) -> Population:
    """Let `count` of this kind live around the player, on this ground (terrain.Terrain). `home(x, y)`: only there. `hunts`: it attacks, so
    it is never born in sight, also not at the start, and goes when its hour is over."""
    from . import spawns
    recipe, rng = spawns.RECIPES[spawn.recipe], random.Random(f"{seed} {spawn.recipe}")
    creature = animals.creature_of(recipe)
    gait, posed = animals.gait_of(creature), animals.posed(recipe)
    herd = HERDS.get(creature["dcr"].split("/")[-2], (1, 1))

    def suits(x: float, y: float) -> bool:
        """All round this home there is ground to walk on."""
        return all(ground.usable(x + r * math.cos(a), y + r * math.sin(a)) for r, n in ((0.0, 1), (Roamer.RADIUS, 8))
                   for a in (math.tau * k / n for k in range(n)))

    def make(x: float, y: float, clock: float) -> list[Resident]:
        out, together = [], object()
        for _ in range(rng.randint(*herd)):
            r, a = HERD_SPREAD * math.sqrt(rng.random()), rng.uniform(0.0, math.tau)
            hx, hy = x + r * math.cos(a), y + r * math.sin(a)
            if suits(hx, hy):
                mover = Roamer((hx, hy, ground(hx, hy)), rng.uniform(-180.0, 180.0), gait, rng.getrandbits(32),
                               int(clock / FRAME_SECONDS), ground, creature, animals.size_of(creature, spawn))
                mover.herd = together
                out.append(Resident(spawn, mover, creature.get("health"), posed))
        return out
    usable = ground.usable if home is None else lambda x, y: ground.usable(x, y) and home(x, y)
    try_out(spawns.build_entities([spawn]))           # what is wrong with it shows now, not when one is due
    inner = SHOW + Roamer.RADIUS + HERD_SPREAD

    def leaves(resident) -> bool:
        """Its hour is over, and it is not after anybody."""
        mind = resident.mover.mind
        return (mind is None or mind.phase == "calm") and not home(*resident.mover.home)
    population = Population(life.grid, count, make, usable, rng=rng, first_inner=inner if hunts else 2_000.0,
                            inner=inner, radius=WIDE, leaves=leaves if hunts and home else None,
                            apart=room_between(count, sum(herd) / 2), rest=REST)
    life.managers.append(population)
    return population


def settle(world, text: str, to_come: int = 0, seed: int = 0) -> str:
    """Let everything an ALTA_WILDLIFE text names live in the world (Simulation), and give the names back for the log.
    `to_come`: bits of every message that are promised to things that appear later. A wrong name is left out."""
    from . import habitat, predators, spawns
    from .settled import wilds
    ground, settled = wilds(terrain.land()), []
    if ground is None:
        raise FileNotFoundError("the ground heights are missing or damaged; run emulator_out/recovered/tools/extract_heights.py once")
    life = Life(world, SPARE_BITS + to_come)
    normal = text.lower() in ("1", "on", "yes", "true")         # what somebody names himself lives wherever he is
    beasts = predators.enabled() and animals.way() == "wander"
    of_day = lambda: habitat.sky(habitat.now(world)).night  # noqa: E731
    from . import bear_country                               # ALTA_BEAR_TIERS: the bear of the area's own danger. The same without it
    from . import animal_lands                               # ALTA_ANIMAL_LANDS: the game's own tables in the place of the two lists
    by_lands = normal and animal_lands.enabled() and animals.way() == "wander"
    if by_lands:
        try:
            settled += animal_lands.settle(life, ground, world.start or world.player.position, seed)
        except Exception as ex:  # noqa: BLE001 - then the two lists, as without it
            log.warning("[WILD] not by the game's tables: %s: %s", type(ex).__name__, ex)
            by_lands = False
    for item in () if by_lands else spawns.split_spawns(DEFAULT + (";" + bear_country.hunters(HUNTERS) if beasts else "") if normal else text):
        try:
            spawn, count = parse(item)
            hunts = predators.enabled() and predators.nature_of(animals.creature_of(spawns.RECIPES[spawn.recipe])) is not None
            populate(life, spawn, count, ground, seed, bear_country.at_home(spawn.recipe, home_of(
                spawn.recipe, world.start or world.player.position, of_day if hunts else None) if normal else None,
                world.start or world.player.position), hunts)
            settled.append(f"{count} {spawn.recipe}")
        except Exception as ex:  # noqa: BLE001 - a wrong name or number, a missing data file
            log.warning("[WILD] %r is left out: %s: %s", item, type(ex).__name__, ex)
    from . import birds, small_game
    if birds.enabled() and normal and animals.way() == "wander":           # ALTA_SMALL_GAME: rabbits, foxes, birds
        try:
            settled += small_game.settle(life, ground, world.start or world.player.position, seed)
        except Exception as ex:  # noqa: BLE001 - the others live on
            log.warning("[WILD] no small game: %s: %s", type(ex).__name__, ex)
    if by_lands:
        from . import animals_near                          # ALTA_ANIMALS_NEAR: as many near the player as the game makes. [] without it
        settled += animals_near.settle(life, world.animal_lands, getattr(life, "small_game", None), seed)
    if settled:
        world.life = life
    return " and ".join(settled) or "none"
