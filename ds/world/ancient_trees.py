"""Ancient trees: a night on which big old trees stand in one place, with hunters round them (ALTA_ANCIENT_TREES=1, off without it).
NOT SEEN in the game yet: offline only (tests/test_ancient_trees.py). It needs ALTA_GATHER=1, ALTA_TIMBER=1
and ALTA_WEAPON_MORE=1: the axes of tier 2 and better are behind that one, and it has not been seen in the game either.

READ (reader/out: DR_Component_WorldEvent_SpecialTrees, DR_SpecialHarvestable_Instigator, DR_HarvestableTree, STUI_CritterSpawnTable_WorldEvent_
SpecialTrees; numbers there in metres or units):
  * every two to four hours of play; told at 17:00, begins when night falls, over in the morning. Not in the Sierra Nevada
  * whoever walks about in that place finds one: after 30 to 50 m, 10 to 50 m apart; it goes again when he is 135 m away
  * the tree is of tier 2: an axe of tier 1 is not strong enough. Every log of it is a special log ("Ancient Oak Log")
  * hunters come by the table's weights: wolves 50, boar 50, coyotes 50 (danger 1 only), bobcat 15, bear, cougar, jaguar 10 each
  * two or three birds circle over it, it glows golden and hums
OURS:
  * the place is no whole region but a circle of GROVE round a mark on the map, 400 to 1000 m from the player: a night is ten minutes long
  * the form. The original makes a tree of the drawn world special; its glow and its script (NetIds 7630, 7719, 8116 ...) were never sent. So the
    tree is timber.py's own big cottonwood (SEEN), taller, on free ground; what it is made of follows the trees round it or the region. No golden
    glow, no hum. ALTA_ANCIENT_TREE_FORM=own sends the game's own recipe instead: NEVER SENT, off, try it alone
  * at most MOST in a night and TOGETHER at once; one that was begun when the sun comes up may be finished

  ALTA_LONE_ANCIENT=1       off without it, needs what the night needs. On every other day too a big tree on the way is an ancient one now and then.
READ (DR_SpecialHarvestable_Instigator, which DR_PlayerBody state 115 gives to every player):
  * after 300 to 400 m from the last one, moving faster than 3 m/s: every 10 s a tree within 30 m of the point 100 m ahead is taken
  * one time in five it is ancient. If not, the land 250 m round it is out for 600 s, and nothing more until the player is 250 m away
  * it goes when nobody is within 250 m; felled, its land is out for 600 s too. Two or three birds circle over it, no hunters
OURS: the form as above (a tree of its own beside the one that was taken), and a line that says where it stands, for the glow is missing. Where the
trees of the land were not read (foliage.Places.known) a wood is enough.
What it wins is the player's own: logs and wood are saved by timber.py and gathering.py; the fall counts for the "Ancient Arborist" challenges."""
from __future__ import annotations

import logging
import math
import os

from . import foliage, habitat
from .world_events import Event
from .. import switches

log = logging.getLogger("ds.events.trees")

SWITCH, FORM = "ALTA_ANCIENT_TREES", "ALTA_ANCIENT_TREE_FORM"
EVENING = 17.0                                           # READ Hours(17)
WAYS = 40_000.0, 100_000.0                               # OURS: units from the player to the middle
GROVE = 20_000.0                                         # OURS: the circle's radius
WALKED, AHEAD = (3_000.0, 5_000.0), (3_000.0, 5_500.0)   # READ DisplaceRange; OURS: how far from the player it stands
APART, GOES = 5_000.0, 13_500.0                          # READ Footprint, the distance at which it goes
MOST, TOGETHER = 8, 2                                    # OURS
SIZE, STEEP = 1.1, 25.0                                  # OURS: against timber's 0.76; degrees
LONE = "ALTA_LONE_ANCIENT"
LONE_AFTER, LONE_AHEAD, LONE_ROUND = (30_000.0, 40_000.0), 10_000.0, 3_000.0       # READ DisplaceRange, LookaheadDistance, SearchRadius
LONE_CHANCE, LONE_LOOKS, LONE_APART, LONE_REST = 0.2, 10.0, 25_000.0, 600.0        # READ SpawnPct, SecondsPerUpdate, Footprint, Duration
LONE_SPEED, LONE_FOR = 300.0, 2.0                        # READ SpeedThreshold, SecondsInCone
LONE_THICK = 32.4                                        # READ: thinner trees are not taken
FINISH = 300.0                                           # OURS: seconds after sunrise for one that was begun
JUMP = 4_000.0                                           # units a second: faster is no walking
HUNTERS = {"wolf": 50.0, "bear": 10.0, "cougar": 10.0, "jaguar": 10.0, "boar": 50.0, "coyote": 50.0, "bobcat": 15.0}       # READ
FROM_TREE, FROM_HIM = (2_000.0, 4_500.0), 5_000.0        # OURS
NO_HUNTERS = 25_000.0                                    # READ DR_SuppressInitialPredators: so near the first place nobody hunts
BIRDS = ("vulture_kettle", "hawk_kettle")                # READ STUI_CritterSpawnTable_BirdKettles names them
OF_ZONE = {"central_coast": "BlueOak", "central_valley": "BlueOak", "klamath": "CoastalRedwood", "modoc": "Juniper", "mojave_desert": "JoshuaTree",
           "south_coast": "Eucalyptus", "sierra_nevada": "MountainHemlock"}      # OURS
WORDS = {"Oak": "oak", "Redwood": "redwood", "Eucalyptus": "eucalyptus", "Joshua": "joshua", "Juniper": "juniper", "Cypress": "cypress", "Hemlock": "hemlock"}
RECIPES = {"BlueOak": "734e516bd8b2d94787cac9525f38e3f7", "Eucalyptus": "e5956a6e570d8b41a80467009ce868e7", "JoshuaTree": "a1ccc3c9cf76bc4da420efaf68b1a677",
           "Juniper": "42b3709ce09c444dafe8c4123e3dede0", "MountainHemlock": "99dc1065dd63c34ba15819268a1721bf"}         # READ all_DCR.txt
NODES = "/Game/Alta/Gameplay/WorldObjects/ResourceNodes/"
ICON = 6839                                              # the round icon of the wood store, as the outposts' marks have it
SOON, NIGHT, MORNING = "Ancient trees stand near you tonight: open your map", "Night falls: the ancient trees are there", "The ancient trees are gone"
THERE = "An ancient tree stands to the {}"


def wanted() -> bool:
    return switches.on(SWITCH)


def lone_wanted() -> bool:
    return switches.on(LONE)


def tonight(world, x: float, y: float) -> bool:
    """Do ancient trees stand in this place tonight?"""
    events = getattr(getattr(world, "world_events", None), "events", ())
    return any(type(e) is AncientTrees and e.phase == "on" and math.dist(e.middle[:2], (x, y)) <= GROVE for e in events)


def own_form() -> bool:
    return switches.text(FORM).strip().lower() == "own"


def strong_axe() -> bool:
    """Can the player hold an axe that fells one?"""
    from . import weapons
    return any(not weapons.why_not(key) for key in ("axe_t2", "axe_t3", "axe_t4"))


def dress(site, row: dict) -> None:
    """For gathering.py, when a special tree is begun: its logs are ancient ones (READ: SpecialLog of its LogTypes), its stump is as ever."""
    if not (wanted() or lone_wanted()) or not row.get("special"):
        return
    from . import gathering
    data = gathering.data()
    kind = str(row.get("logs") or "")
    special = data.get("log_types", {}).get(kind, {}).get("SpecialLog")
    table = data.get("logs", {}).get(special, {}).get("table")
    if not table:
        return
    for step in site.steps:
        if step[0] == "log":
            step[2] = [[table, 1, {}]]
    site.name = f"ancient {WORDS.get(kind, 'tree')}"


class Tree(foliage.Thing):
    """One ancient tree. timber.py keeps its thing in the world like that of its own trees, but never takes it away by itself (`stays`)."""
    __slots__ = ("wood",)
    stays = True

    def __init__(self, wood: str, place) -> None:
        super().__init__("AncientTree", {"kind": "tree", "recipe": f"DCR_ResourceNode_Wood_{wood}_Special", "extent": (200.0, 200.0, 1456.0)},
                         (*place, SIZE))
        self.wood = wood

    site = property(lambda self: ("tree", self.id, 0))           # its key in gathering.py and timber.py
    spot = property(lambda self: (self.x, self.y, self.z))


class AncientTrees(Event):
    name, word = "ancient trees", "ancient"
    goes = GOES

    def __init__(self, hub) -> None:
        super().__init__(hub)
        self.middle: tuple | None = None
        self.trees: list[Tree] = []
        self.count = self.felled = 0
        self.beasts: list = []                           # life.Resident
        self.closes = 0.0                                # seconds left for one that was begun
        self.forced = 0.0                                # /event: seconds it runs whatever the hour is
        self._at: tuple | None = None
        self._walked, self._next = 0.0, 0.0
        self._land = None
        self._axe: bool | None = None

    # -- what it works with --
    timber = property(lambda self: getattr(self.hub.server, "timber", None))
    gather = property(lambda self: getattr(self.hub.server, "gather", None))

    def missing(self) -> str:
        if self.timber is None or self.gather is None:
            return "ancient trees need ALTA_GATHER=1 and ALTA_TIMBER=1"
        if self._axe is None:
            self._axe = strong_axe()                     # asked once: missing() is called at every step
        if not self._axe:
            return "ancient trees need ALTA_WEAPON_MORE=1: without it no axe of tier 2 can be taken in the hand, and no other fells them"
        return "" if self.land is not None else "ancient trees need the maps of the land and its areas"

    @property
    def land(self):
        """encounters.Land: height, slope, area, danger and what grows there."""
        if self._land is None:
            from . import encounters, settled, terrain, zones
            ground = settled.wilds(terrain.land())
            areas = zones.Zones.load(self.world.start or self.world.player.position)
            if ground is None or areas is None:
                return None
            self._land = encounters.Land(ground, habitat.Marks.load(zones.DATA / "habitat_map.bin"), areas)
        return self._land

    def night(self) -> bool:
        return self.forced > 0 or habitat.sky(habitat.now(self.world)).night

    def evening(self) -> bool:
        from . import daynight
        return not self.night() and daynight.hour_of(habitat.now(self.world))[0] >= EVENING

    def joined(self) -> None:
        self._at = None

    # -- four times a second --
    def step(self, dt: float, x: float, y: float) -> None:
        self._walk(dt, x, y)
        self.forced = max(0.0, self.forced - dt)
        if not self.phase:
            self.wait -= dt
            if self.wait <= 0 and self.evening() and self.hub.ready():
                middle = self._choose(x, y)
                if middle is None:
                    self.wait = 600.0                    # no good place near here: the next evening, or elsewhere
                else:
                    self._begin(middle, "soon")
                    self.hub.tell(SOON, loud=True)
            return
        if self.phase == "soon":
            if self.night():
                self.phase = "on"
                self.hub.tell(NIGHT, loud=True)
            elif not self.evening():
                self._over()                             # somebody moved the clock
            return
        if self.phase == "on" and not self.night():
            self._morning()
        if self.phase == "ends":
            self.closes -= dt
        self._look_after(x, y)
        self._look_after_beasts(x, y)
        if self.phase == "on":
            self._more(x, y)
        elif self.phase == "ends" and not self.trees:
            self._over()

    def _walk(self, dt: float, x: float, y: float) -> None:
        if self._at is not None:
            far = math.dist(self._at, (x, y))
            if far <= JUMP * max(dt, 0.25):
                self._walked += far
        self._at = x, y

    # -- the place --
    def _good(self, x: float, y: float) -> dict | None:
        """What is known of the place when a grove may be there."""
        land = self.land
        facts = land.facts(x, y)
        if "tier" not in facts or facts.get("zone") == "sierra_nevada" or not land.ground.usable(x, y) or not self.hub.clear_of_camps(x, y, GROVE + 9_000.0):
            return None
        ring = [(x + 0.6 * GROVE * math.cos(a), y + 0.6 * GROVE * math.sin(a)) for a in (math.tau * k / 8 for k in range(8))]
        return facts if sum(land.ground.usable(*p) for p in ring) >= 6 else None

    def _choose(self, x: float, y: float) -> tuple | None:
        found = []
        for _ in range(40):
            a, far = self.rng.uniform(0.0, math.tau), self.rng.uniform(*WAYS)
            p = x + far * math.cos(a), y + far * math.sin(a)
            facts = self._good(*p) if math.dist(p, self.world.start_place()[:2]) > NO_HUNTERS else None
            if facts:
                found.append(("forest" in facts.get("biome", ()), self.rng.random(), (*p, self.land.ground(*p))))
        return max(found)[2] if found else None          # a wood before a bare hill

    def _begin(self, middle: tuple, phase: str) -> None:
        self.middle, self.phase, self.count, self.felled = tuple(middle), phase, 0, 0
        self._walked, self._next = 0.0, 0.0              # the first one stands when he gets there
        self.hub.marks.wanted[self.word] = self.middle, ICON, "Ancient trees"
        log.info("[TREES] ancient trees round %.0f, %.0f (%s, danger %d)", *middle[:2], self.land.areas.name(*middle[:2]), self.land.tier(*middle[:2]))

    # -- the trees --
    def _more(self, x: float, y: float) -> None:
        if self.count >= MOST or len(self.trees) >= TOGETHER or self._walked < self._next or math.dist(self.middle[:2], (x, y)) > GROVE:
            return
        spot = self._spot(x, y)
        if spot is None:
            return
        tree = Tree(self._wood(*spot[:2]), spot)
        if not self._stand(tree):
            return                                       # no room in a message just now
        self.trees.append(tree)
        self.count += 1
        self._walked, self._next = 0.0, self.rng.uniform(*WALKED)
        from .outposts import way
        self.hub.tell(THERE.format(way((x, y), spot)))
        log.info("[TREES] %d of %d: an ancient %s, %.0f thick, at %.0f, %.0f, %.0f", self.count, MOST, tree.wood, tree.thick, *spot)
        for what in (self._birds, self._hunters):
            try:
                what(spot, x, y)
            except Exception as ex:  # noqa: BLE001 - the tree stands without them
                log.warning("[TREES] a tree without its %s: %s: %s", what.__name__.strip("_"), type(ex).__name__, ex)

    def _spot(self, x: float, y: float) -> tuple | None:
        """Free, level ground near the player."""
        ground, places = self.land.ground, self.gather._places()
        for _ in range(24):
            a, far = self.rng.uniform(0.0, math.tau), self.rng.uniform(*AHEAD)
            px, py = x + far * math.cos(a), y + far * math.sin(a)
            if math.dist((px, py), self.middle[:2]) > GROVE + 3_000.0 or not ground.usable(px, py) or (ground.slope(px, py) or 0.0) > STEEP:
                continue
            if any(math.dist((px, py), t.spot[:2]) < APART for t in self.trees):
                continue
            if self._free(px, py, places):
                return px, py, ground(px, py)
        return None

    def _free(self, px: float, py: float, places) -> bool:
        if places and (places.around(px, py, 440.0, "tree") or places.around(px, py, 350.0, "rock")):
            return False
        if any(math.dist((px, py), thing.place[:2]) < 500.0 for thing in self.world.things.values()):
            return False
        return not any(math.dist((px, py), site[:2]) < 500.0 for site in self.timber.sites())      # one of timber.py's own comes there when he goes near

    def _wood(self, x: float, y: float) -> str:
        """Which kind it is: that of the nearest tree there which has an ancient one, else the region's."""
        from . import gathering
        known, places = gathering.data().get("trees", {}), self.gather._places()
        for near in places.around(x, y, 5_000.0, "tree") if places else ():
            if known.get(near.key + "_Special", {}).get("special"):
                return near.key.removeprefix("Wood_")
        wood = OF_ZONE.get(self.land.facts(x, y).get("zone"), "BlueOak")
        return wood if f"Wood_{wood}_Special" in known else "BlueOak"

    def _stand(self, tree: Tree) -> bool:
        """The tree, or what is left of it, comes into the world, as timber.Timber.add_tree does it for its own."""
        from . import timber as T
        timber, site = self.timber, self.gather.sites.get(tree.site)
        stage = site.steps[0][0] if site is not None and site.steps else "tree"
        if stage == "stump":
            number = timber.spawn(T.LOG, tree.spot, scale=(2.0, 2.0, 0.18))
        elif own_form() and tree.wood in RECIPES:
            number = self._own(tree)
        else:
            number = timber.spawn(T.TREE, tree.spot, scale=(SIZE,) * 3)
        if number is None:
            return False
        timber.trees[tree.site] = tree, number
        if stage == "trunk":                             # it lay there already
            timber.falls[tree.site] = self.world.clock - 3.0, timber.pending.get(tree.id, 0.0)
        return True

    def _own(self, tree: Tree) -> int | None:
        """ALTA_ANCIENT_TREE_FORM=own: the game's own recipe, by name and place alone. NEVER SENT."""
        from . import spawns
        key = f"ancient_{tree.wood.lower()}"
        if key not in spawns.RECIPES:
            spawns.RECIPES[key] = spawns._r(key, "prop", f"{NODES}DCR_ResourceNode_Wood_{tree.wood}_Special", NODES + "DR_HarvestableTree",
                                            RECIPES[tree.wood], (NODES + f"DCR_ResourceNode_Wood_{tree.wood}", NODES + "DCR_ResourceNode_Wood_Base"),
                                            "never sent")
        try:
            number = self.world.add_thing(spawns.Spawn(key, tree.spot)).number
        except ValueError as ex:
            if "no room" not in str(ex):
                raise
            return None
        self.world.things[number].join = True            # as timber's own: it belongs to this join's Timber
        return number

    def _take(self, tree: Tree) -> None:
        """Out of the world, not out of the list."""
        timber = self.timber
        there = timber.trees.pop(tree.site, None) if timber is not None else None
        if there is not None:
            timber.falls.pop(tree.site, None)
            self.world.remove_thing(there[1])

    def _drop(self, tree: Tree) -> None:
        """Gone for good; what was chopped of it so far is forgotten."""
        self._take(tree)
        self.trees.remove(tree)
        gather, timber = self.gather, self.timber
        if gather is not None:
            gather.sites.pop(tree.site, None)
        if timber is not None:
            timber.pending.pop(tree.id, None)

    def _look_after(self, x: float, y: float) -> None:
        for tree in list(self.trees):
            site, far = self.gather.sites.get(tree.site), tree.far(x, y)
            if site is not None and site.back is not None:
                self.felled += 1
                log.info("[TREES] an ancient %s is used up, %d in this night", tree.wood, self.felled)
                self._drop(tree)
            elif far > self.goes:
                if site is None or self.phase == "ends":
                    self._drop(tree)
                else:
                    self._take(tree)                     # begun: it is there again when he comes back
            elif self.phase == "ends" and (site is None or self.closes <= 0):
                self._drop(tree)
            elif self.timber.trees.get(tree.site, (None, None))[1] not in self.world.things:
                self._take(tree)
                self._stand(tree)

    # -- who is there too --
    def _put(self, resident) -> None:
        self.beasts.append(resident)
        self.world.life.grid.put(resident, *resident.where(getattr(self.world, "life_clock", self.world.clock))[0][:2])

    def _birds(self, spot: tuple, x: float, y: float) -> None:
        """Two or three of them circle over it, when birds are on (ALTA_SMALL_GAME). SEEN form: birds.py's own circles."""
        from . import small_game
        game = next((getattr(m.make, "__self__", None) for m in self.world.life.managers if isinstance(m, small_game.Groups)
                     and isinstance(getattr(m.make, "__self__", None), small_game.SmallGame)), None)          # animal_lands.py has Groups too
        if game is None:
            return
        clock, herd, name = getattr(self.world, "life_clock", self.world.clock), object(), self.rng.choice(BIRDS)
        for _ in range(self.rng.randint(2, 3)):
            one = game._resident(name, spot[0] + self.rng.uniform(-800.0, 800.0), spot[1] + self.rng.uniform(-800.0, 800.0), clock, herd)
            if one is not None:
                self._put(one)

    def _hunters(self, spot: tuple, x: float, y: float) -> None:
        """One pack or one alone, near the tree and not beside the player."""
        from . import animals, predators
        from .encounters import _animal
        from .life import Resident
        from .npc import FRAME_SECONDS
        from .wildlife import PACKS, Roamer
        if not predators.enabled() or animals.way() != "wander" or math.dist(self.world.start_place()[:2], spot[:2]) < NO_HUNTERS:
            return
        ground, tier = self.land.ground, self.land.tier(*spot[:2])
        clock, herd = getattr(self.world, "life_clock", self.world.clock), object()
        lands = getattr(self.world, "animal_lands", None)
        if lands is not None and lands.in_grove(*spot[:2]):              # ALTA_GROVE_RARES
            made = [lands._made[name] for name in lands.grove_party(*spot[:2]) if name in lands._made]
        else:
            made = self._pack(tier, PACKS, _animal, animals)
        count = 0
        for spawn, creature, gait, posed in made:
            for _ in range(12):
                a, far = self.rng.uniform(0.0, math.tau), self.rng.uniform(*FROM_TREE)
                px, py = spot[0] + far * math.cos(a), spot[1] + far * math.sin(a)
                if not ground.usable(px, py) or math.dist((px, py), (x, y)) < FROM_HIM:
                    continue
                mover = Roamer((px, py, ground(px, py)), self.rng.uniform(-180.0, 180.0), gait, self.rng.getrandbits(32), int(clock / FRAME_SECONDS),
                               ground, creature, animals.size_of(creature, spawn))
                mover.herd = herd
                self._put(Resident(spawn, mover, creature.get("health"), posed))
                count += 1
                break
        log.info("[TREES] %d %s (danger %d) near the tree", count, made[0][0].recipe if made else "hunters", tier)

    def _pack(self, tier: int, PACKS, _animal, animals) -> list:
        """Who comes without ALTA_GROVE_RARES: [(spawn, creature, gait, posed)], one row for each animal."""
        row = {kind: weight for kind, weight in HUNTERS.items() if kind in habitat.KINDS and (kind != "coyote" or tier == 1)
               and min(habitat.KINDS[kind].recipes) <= tier + 1}      # OURS: no jaguar of tier 3 where the danger is 1
        kind = self.rng.choices(list(row), list(row.values()))[0]
        one = _animal(habitat.recipe(kind, {"tier": tier}))
        return [one] * self.rng.randint(*PACKS.get((one[1]["dcr"].split("/")[-2], tier), (1, 1)))

    def _look_after_beasts(self, x: float, y: float, all_of_them: bool = False) -> None:
        """Birds that have flown off, and whoever the player has left far behind, are forgotten. The dead lie as long as others do."""
        life = self.world.life
        clock = getattr(self.world, "life_clock", self.world.clock)
        from .npc import FRAME_SECONDS
        here = set(life.grid)
        for one in list(self.beasts):
            if one not in here:
                self.beasts.remove(one)                  # killed, or given up by somebody else
                continue
            over = getattr(one.mover, "over", None)
            if all_of_them or math.dist(one.where(clock)[0][:2], (x, y)) > 18_000.0 or over is not None and over(int(clock / FRAME_SECONDS)):
                life.interest.hide_one(one)
                life.grid.remove(one)
                self.beasts.remove(one)

    # -- the end --
    def _morning(self) -> None:
        self.phase, self.closes = "ends", FINISH
        self.hub.marks.wanted.pop(self.word, None)
        self.hub.tell(MORNING)
        log.info("[TREES] the night is over: %d stood there, %d were felled", self.count, self.felled)

    def _over(self) -> None:
        self.stop()

    def stop(self) -> None:
        self.hub.marks.wanted.pop(self.word, None)
        for tree in list(self.trees):
            self._drop(tree)
        if self.world.life is not None:
            self._look_after_beasts(0.0, 0.0, all_of_them=True)
        self.phase, self.middle, self.forced, self.closes = "", None, 0.0, 0.0
        self.wait = self.rng.uniform(*self.pause)

    # -- the command --
    def start(self, x: float, y: float) -> str:
        facts = self._good(x, y)
        middle = (x, y, self.land.ground(x, y)) if facts else self._choose(x, y)
        if middle is None:
            raise ValueError("there is no good place for them near here: no town, no camp, no steep ground")
        self.forced = habitat.NIGHT_SECONDS
        self._begin(middle, "on")
        self.hub.tell(NIGHT, loud=True)
        far = math.dist(middle[:2], (x, y))
        if far < 1.0:
            return "Ancient trees round you for ten minutes: the first one stands 30 to 55 m from you. You need an axe of tier 2 (/give axe_t2)."
        from .outposts import way
        return f"Ancient trees for ten minutes, {far / 100:.0f} m to the {way((x, y), middle)}. You need an axe of tier 2 (/give axe_t2)."

    def says(self) -> str:
        if not self.phase:
            return f"Ancient trees: an evening after {max(0.0, self.wait) / 60:.0f} more minutes of play."
        if self.phase == "ends":
            return "Ancient trees: the night is over."
        here = self.world.player.position if self.world.player is not None else self.middle
        from .outposts import far, way
        when = "tonight" if self.phase == "soon" else "now"
        return f"Ancient trees: {when}, {far(here, self.middle)} to the {way(here, self.middle)}; {self.count} stood there, {self.felled} felled."

    # -- saving --
    def dump(self) -> dict:
        out = super().dump()
        if self.phase in ("soon", "on") and not self.forced:
            out.update(phase=self.phase, middle=[round(v, 1) for v in self.middle], count=self.count, felled=self.felled,
                       trees=[[tree.wood, *tree.spot] for tree in self.trees])
        return out

    def load(self, saved: dict) -> None:
        """The same night goes on. Another hour ends it by itself with the first step."""
        super().load(saved)
        if saved.get("phase") not in ("soon", "on") or self.missing():
            return
        middle = tuple(float(v) for v in saved["middle"])
        trees = [Tree(str(wood), (float(x), float(y), float(z))) for wood, x, y, z in saved.get("trees") or ()]
        self._begin(middle, saved["phase"])
        self.trees, self.count, self.felled = trees, int(saved.get("count", 0)), int(saved.get("felled", 0))
        self._next = WALKED[0] if self.count else 0.0


class LoneTrees(AncientTrees):
    """ALTA_LONE_ANCIENT: one ancient tree by the way, on any day. It has no `phase`: nothing is announced and nothing waits for it."""
    name, word = "lone ancient tree", "lone"
    exclusive = False
    goes = LONE_APART                                    # READ DespawnDistance + 5000

    def __init__(self, hub) -> None:
        super().__init__(hub)
        self._from: tuple | None = None                  # where the way to the next one is counted from
        self._need = self.rng.uniform(*LONE_AFTER)
        self._missed: tuple | None = None                # the tree that was not ancient, until the player is far from it
        self._out: list = []                             # (seconds left, x, y): land that is out
        self._track: list = []                           # (seconds, x, y) of the last steps
        self._time = self._look = 0.0

    def joined(self) -> None:
        super().joined()
        self._track.clear()

    def step(self, dt: float, x: float, y: float) -> None:
        self._time += dt
        self._out = [(left - dt, *at) for left, *at in self._out if left > dt]
        before = list(self.trees)
        for tree in before:
            if tree.far(x, y) > self.goes:
                self._drop(tree)                         # a begun one too: there it is a plain tree again
        self._look_after(x, y)
        self._look_after_beasts(x, y)
        for tree in before:
            if tree not in self.trees:
                self._out.append((LONE_REST, tree.x, tree.y))
                self._from = None
        way = self._way(x, y)
        if self.trees:
            return
        if self._missed is not None:
            if math.dist(self._missed, (x, y)) <= LONE_APART:
                return
            self._missed = self._from = None
        if self._from is None:
            self._from, self._need = (x, y), self.rng.uniform(*LONE_AFTER)
        if math.dist(self._from, (x, y)) < self._need or way is None or self._time < self._look:
            return
        self._look = self._time + LONE_LOOKS
        if self.hub.settled(60.0) and self.hub.standing() and not tonight(self.world, x, y):
            self._try(x + LONE_AHEAD * math.cos(way), y + LONE_AHEAD * math.sin(way), x, y)

    def _way(self, x: float, y: float) -> float | None:
        """Where the player is going, in radians; None: they are slower than 3 m/s."""
        if self._track and math.dist(self._track[-1][1:], (x, y)) > JUMP:
            self._track.clear()
        self._track.append((self._time, x, y))
        while len(self._track) > 2 and self._time - self._track[1][0] >= LONE_FOR:
            self._track.pop(0)
        t, x0, y0 = self._track[0]
        gone = self._time - t
        return math.atan2(y - y0, x - x0) if gone >= LONE_FOR and math.dist((x0, y0), (x, y)) > LONE_SPEED * gone else None

    def _try(self, ax: float, ay: float, x: float, y: float) -> None:
        taken = self._taken(ax, ay)
        if taken is None or any(math.dist(taken, at) < LONE_APART for _left, *at in self._out):
            return
        if not self._lucky():
            self._missed = taken
            self._out.append((LONE_REST, *taken))
            return
        self._grow(taken, x, y)

    def _lucky(self) -> bool:
        return self.rng.random() < LONE_CHANCE

    def _taken(self, ax: float, ay: float) -> tuple | None:
        """The place of a tree there that has an ancient kind."""
        from . import gathering
        places = self.gather._places()
        if places and places.known(ax, ay):
            known = gathering.data().get("trees", {})
            good = [t for t in places.around(ax, ay, LONE_ROUND, "tree") if t.thick > LONE_THICK and known.get(t.key + "_Special", {}).get("special")]
            return (lambda t: (t.x, t.y))(self.rng.choice(good)) if good else None
        return (ax, ay) if self.land.ground.usable(ax, ay) and "forest" in self.land.facts(ax, ay).get("biome", ()) else None

    def _grow(self, near: tuple, x: float, y: float) -> bool:
        ground, places = self.land.ground, self.gather._places()
        for _ in range(24):
            a, far = self.rng.uniform(0.0, math.tau), self.rng.uniform(500.0, LONE_ROUND)
            px, py = near[0] + far * math.cos(a), near[1] + far * math.sin(a)
            if ground.usable(px, py) and (ground.slope(px, py) or 0.0) <= STEEP and self._free(px, py, places):
                break
        else:
            return False
        tree = Tree(self._wood(px, py), (px, py, ground(px, py)))
        if not self._stand(tree):
            return False                                 # no room in a message just now
        self.trees.append(tree)
        self.count += 1
        from .outposts import way
        self.hub.tell(THERE.format(way((x, y), tree.spot)))
        log.info("[TREES] a lone ancient %s, %.0f m from the player, at %.0f, %.0f, %.0f", tree.wood, tree.far(x, y) / 100, *tree.spot)
        try:
            self._birds(tree.spot, x, y)
        except Exception as ex:  # noqa: BLE001 - the tree stands without them
            log.warning("[TREES] a lone tree without its birds: %s: %s", type(ex).__name__, ex)
        return True

    def stop(self) -> None:
        super().stop()
        self._missed = self._from = None

    def start(self, x: float, y: float) -> str:
        if self.trees:
            raise ValueError(f"there is one already: {self.says()}")
        for n in range(8):
            a = n * math.tau / 8
            if self._grow((x + 5_000.0 * math.cos(a), y + 5_000.0 * math.sin(a)), x, y):
                return f"{self.says()} You need an axe of tier 2 (/give axe_t2)."
        raise ValueError("there is no free place for one near here")

    def says(self) -> str:
        if not self.trees or self.world.player is None:
            return "Lone ancient tree: none now."
        from .outposts import far, way
        here, tree = self.world.player.position, self.trees[0]
        return f"Lone ancient tree: {far(here, tree.spot)} to the {way(here, tree.spot)}."

    def dump(self) -> dict:
        return {"wait": 0.0, "trees": [[tree.wood, *tree.spot] for tree in self.trees]}

    def load(self, saved: dict) -> None:
        if not self.missing():
            self.trees = [Tree(str(wood), (float(x), float(y), float(z))) for wood, x, y, z in saved.get("trees") or ()]
