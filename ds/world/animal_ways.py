"""How animals behave beyond "it sees you and comes" (swarm 13, worker 2; 25 December 2026). NOT SEEN in the game yet.

    ALTA_ANIMAL_WAYS=stalk,camp,repel,gear,around,wounded,rider,fear,hunt,feed,clips
    words; 1 = all of them but `clips` (1,clips = really all); nothing without it. Needs ALTA_ANIMAL_FLEE and / or ALTA_ANIMAL_ATTACK, whose minds it adds to.

  stalk    a hunter that has noticed you creeps up instead of running in at once. READ BehaviorFSM_Combat_Cat and the recipes: the wolf one
           time in three, coyote, cougar and jaguar always, the bobcat never (its state is named "Stalk - Disabled"); boar and bear have no
           such state. It ends 15 to 17.5 m from you, at a hit, at a shot that passes within 4 m, and a wolf's when you aim at it for 0.1 to 3 s.
           From farther than 30 m it first runs nearer (READ GetToNeighborhood 3000)
  camp     READ DR_AIBehavior_OOC_QuadrupedWander: ten kinds within 30 m of a player who went down less than 10 s ago stay 120 to 150 s
           (bull elk 65 to 105) and walk about 20 to 35 m round that place, where the coffin lies
  repel    READ DR_LandClaim 51 to 58, DR_CritterRepellent: round a claim, sqrt(2) times its half side + 5 m (tent 16 m, ranch 62 m), no
           animal is born and a predator that is after nobody runs out. A tent only while its owner is on it and 60 s after
  gear     READ DR_IgnoredByEnemiesOfType: with the Bear Head Hat bears, with the Nightfang Cloak wolves and coyotes do not notice you, unless
           one of them is within 12.5 m, or is hit or shot past: then not for 20 s. DR_AITarget: the Shadow Stalker's Tunic halves how fast
           ANY enemy notices you by sight (a third less again at night) and how loud your steps are
  around   ways past trunks, rocks and the player's own buildings; no bite through a rock or a wall. OURS: how much room they want
  wounded  READ DR_CritterWounded, DR_AIBehavior_IC_PreyFlee: hurt prey cries every 4 to 6 s while it flees; fox, rabbit and raccoon limp too;
           stag, antelope and cow elk of tier 2 from 90 % of their health on, the white stag from 30 %
  rider    READ DismountHorseRiders: a charge or ram that lands throws a rider off; the leash is 70 m against a rider
  fear, hunt, feed     animal_hunt.py: prey runs from predators, predators hunt prey, and eat what they killed
  clips    the creeping clips of wolf, coyote and cats and the eating clips of wolf and boar. Their names are READ (the game's file list), how
           long they last is UNKNOWN here, so they may play too fast or too slow. NEVER SENT: without this word they creep with the walking
           clip at the creeping speed and stand at the kill, all of it clips that are sent already
Nothing new is sent without `clips`: it is all another choice of clips and places in the Movement entry of every animal.

HOOKS: prey.Prey and predators.Predators hold one Ways (join) and ask it at the lines marked `ways`; population.py, animals.Animal._next,
bandits.py and bandit_fight.py ask the functions at the end. Not saved: no animal is; a rejoin begins calm.
Marks: READ = the game's scripts and recipes (emulator_out/swarm4/game-side/reader/out), INFERRED, OURS = chosen here."""
from __future__ import annotations

import logging
import math
import random

from .. import switches
from . import animals

log = logging.getLogger("ds.animal_ways")

SWITCH = "ALTA_ANIMAL_WAYS"
WORDS = ("stalk", "camp", "repel", "gear", "around", "wounded", "rider", "fear", "hunt", "feed")
MORE = ("clips",)                                        # only when it is named: a form that was never sent
MINE = ("camp", "repelled", "hunt", "feed")              # phases of a mind that is after no player

# --- stalk ---
CREEPS = {"Wolf": 1 / 3, "Coyote": 1.0, "Cougar": 1.0, "Jaguar": 1.0}      # READ: the share that creeps; who is not here never does
CREEP_SPEED = {"Wolf": 89.9, "Coyote": 80.0, "Cougar": 120.0, "Jaguar": 120.0}      # READ STUI_AIGait_*_Stalk
CREEP_ENDS, FAR_AWAY = (1_500.0, 1_750.0), 3_000.0       # READ
CREEP_MOST = 25.0                                        # OURS (the design of 22 December): seconds; then it comes anyway
CREEP_LEG, AIMS_ANEW = 700.0, 1.0                        # OURS; READ: SecondsPerUpdate 1
AIMED_AT = 0.1, 3.0                                      # READ StalkBreakOnAimedAt, the wolf's alone
WHIZZ, IN_SIGHTS = 400.0, 120.0                          # READ (a shot that passed within 400); OURS: so near the line of the aim is "aimed at"
# --- camp ---
CAMPS = {**dict.fromkeys(("Bear", "BigHornSheep", "Bison", "Boar", "Bobcat", "Cougar", "Coyote", "Jaguar", "Wolf"), (120.0, 150.0)),
         "Elk": (65.0, 105.0)}                           # READ CampVictimDeathBagTimeRange
CAMP_NEAR, CAMP_FRESH, CAMP_RING, CAMP_RESTS = 3_000.0, 10.0, (2_000.0, 3_500.0), (10.0, 15.0)      # READ
# --- repel ---
BUFFER, GRACE = 500.0, 60.0                              # READ CritterRepellentExtraBuffer; ResidentGrace
OUTSIDE = 1_000.0                                        # OURS: so far beyond the edge it runs
# --- gear ---
TAGS = {"Bear": "Bears", "Wolf": "Canines", "Coyote": "Canines"}           # READ StaticRejectTargetTags of the recipes
NOTICED_ANYWAY = 20.0                                    # READ _EffectDisabledDuration
# --- around ---
ROOM = 40.0                                              # OURS; READ CollisionRadius 30
# --- wounded ---
CRIES = 4.0, 6.0                                         # READ PreyFlee 19
LIMPS = {"Fox": "trot", "Rabbit": "walk", "Raccoon": "walk"}               # READ BlockGaitsWhileWounded: what is left to them
LIMPS_AT = {"Antelope_Tier2": 0.9, "Deer_Stag_Tier2": 0.9, "Elk_Cow_Tier2": 0.9, "Deer_WhiteStag_RareSpawn": 0.3}      # READ
# --- rider ---
# READ true: boar, bison, bighorn, bull elk; false: cougar. The base of the cats and wolves is not in our print: the cougar alone takes it
# back, so it is on for the others (INFERRED). The rammers throw with the standing blow too, the others only out of a run.
THROWS, RAMS = frozenset(("Boar", "Bison", "BigHornSheep", "Elk", "Wolf", "Coyote", "Bobcat", "Jaguar")), frozenset(("Bison", "BigHornSheep", "Elk"))
RIDER_LEASH = 7_000.0                                    # READ OnHorseLeashDist
THROWN = "You were thrown off your horse"
# --- clips --- names READ (game-side/05/names.txt); "seconds" UNKNOWN, taken from the walk (None) or a guess
_W = "/Game/Alta/Animations/Wildlife/"
CREEP_CLIPS = {"Wolf": "Wolf/CLP_WILD_Canine_Wolf_Stalk", "Coyote": "Coyote/CLP_WILD_Canine_Coyote_Stalk",
               "Cougar": "Cats/Cougar/CLP_WILD_Cougar_Stalk_F", "Jaguar": "Cats/Cougar/CLP_WILD_Cougar_Stalk_F"}
EAT_CLIPS = {"Wolf": ("Wolf/CLP_WILD_Canine_Wolf_Idle_Eat", 4.0), "Boar": ("Boar/New/CLP_WILD_Boar_Fidget_Eating", 4.0)}

_clips: dict = {}
_now: "Ways | None" = None                               # of the newest world, for those who know no world (settled.py, animals.py)


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    named = frozenset(w.strip() for w in said.split(","))
    return named & frozenset(WORDS + MORE) | (frozenset(WORDS) if any(switches.is_on(w) for w in named) else frozenset())


def folder(creature: dict | None) -> str:
    """The game's folder of a kind: "Wolf" (dire wolves too), "Coyote", "Deer" ..."""
    return creature["dcr"].split("/")[-2] if creature else ""


def hunts(creature: dict) -> bool:
    """READ: its recipe comes from DCR_AIAgent_Quadruped_Predator: wolf, coyote, cats and bear. Not the boar and not those that ram."""
    return any("DCR_AIAgent_Quadruped_Predator" in c for c in creature.get("chain") or ())


def _towards(a, b) -> float:
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))


def _apart(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


def _clip(name: str, seconds: float) -> dict:
    path = _W + name
    return _clips.setdefault((name, seconds), {"clip": f"{path}.{path.rsplit('/', 1)[-1]}", "seconds": seconds})


def slow_clip(mover, speed: float) -> dict | None:
    """The walking clip at another speed: a round of it takes as long as its own way needs, so the feet stay where they are put."""
    walk, own = mover.gait.get("walk"), mover.gait.get("walk_speed")
    if not walk or not own:
        return None
    return _clips.setdefault((walk["clip"], speed), {"clip": walk["clip"], "seconds": walk["seconds"] * own / speed})


def go(mover, frame: int, to: float, far: float, clip: dict, speed: float) -> list:
    """Like Animal.plan_run, for a slow way: no clip that sets off or stops. Nothing is changed yet, see Animal.run."""
    before, t = mover.now(frame), mover.own_seconds(frame)
    here, yaw, _ = before.pose(t - before.start)
    stride, v, first = speed * clip["seconds"] * mover.size, 0.0, 0.0
    if isinstance(before, animals._Run) and before.clip is clip:
        v, first = speed, (before.first + before.gone(t - before.start)) % stride
    radius = speed / math.radians(mover.gait.get("turn_rate", 90.0))
    return [animals._Run(t, here, yaw, animals._wrap_degrees(to - yaw), far, speed, clip, stride, radius, first, v, 0.0)]


class Own:
    """What this module keeps with one animal's mind."""

    def __init__(self) -> None:
        self.creeps = False                              # it will creep when it is near enough
        self.near = self.until = self.aimed_at = 0.0     # where a creep ends, when at the latest, and the aim it stands
        self.aimed = 0.0                                 # seconds somebody has aimed at it
        self.turned = -math.inf                          # when it chose its way last
        self.camp: tuple | None = None                   # (place, until)
        self.rests = 0.0                                 # it stands until then
        self.scent: dict = {}                            # animal_hunt.py: a prey -> how far it is noticed, 1 is enough
        self.quarry: int | None = None
        self.busy, self.side = 0.0, 0
        self.meal: tuple | None = None                   # (number of the body, until)
        self.full = -math.inf                            # not hungry before that
        self.told: tuple | None = None                   # (number of a prey, when it hears of it): animal_more.py, its pack


def own(mind) -> Own:
    if getattr(mind, "own", None) is None:
        mind.own = Own()
    return mind.own


class Ways:
    """One for each world, shared by prey.py, predators.py and birds.py."""

    def __init__(self, world, combat, chosen: frozenset) -> None:
        from .cover import Cover
        self.world, self.combat, self.words = world, combat, chosen
        self.rng = random.Random()
        self.cover = Cover(combat)                       # only asked what stands where; ALTA_COVER is about shots
        if "around" in chosen:                           # read now, at the join: half a second in the middle of the game would be felt
            from . import foliage, settlement_ground
            foliage.load(), settlement_ground.ground()
            self.cover.near((0.0, 0.0), (0.0, 0.0))      # and how big each rock is: once for all of them
        self.seen = self.heard = 1.0                     # how fast the player is noticed, how loud they walk
        self.hunters, self.prey = [], []                 # [(thing, mover, place)] of now
        self.victim: tuple | None = None                 # (where they went down, when)
        self._down = False
        self._looked = -math.inf
        self._ignored, self._anyway = {}, {}             # {"Bears": distance}; until when that does not hold
        self._shots: list = []                           # [(when, eye, direction)] of the last look
        self._zones: tuple = (-math.inf, ())
        self._home_until = -math.inf                     # a tent counts until then
        self._cry: dict = {}
        self.stalks = self.camped = self.repelled = self.hunts = self.kills = self.meals = 0      # counted, for the tests and the log
        if combat is not None and hasattr(combat, "on_alarm"):
            combat.on_alarm(self._alarm)
        from . import animal_more
        try:
            self.more = animal_more.join(self)           # ALTA_ANIMAL_MORE; None without it
        except Exception as ex:  # noqa: BLE001 - the world has to begin
            self.more = None
            log.warning("[ANIMAL] ALTA_ANIMAL_MORE is left out: %s: %s", type(ex).__name__, ex)

    # -- once in every look --
    def _alarm(self, kind: str, place, number) -> None:
        if kind == "shot" and self.combat is not None:
            from .combat import facing
            self._shots.append((self.world.clock, self.combat.eye(), facing(self.combat.pitch, self.combat.yaw)))

    def look(self, now: float) -> None:
        """Who is where, what the player wears, whether they went down. Prey and predators both ask; one look is enough."""
        if now == self._looked:
            return
        self._looked, world = now, self.world
        self._shots = [s for s in self._shots if now - s[0] <= 0.3]
        down = world.health.current <= 0 or bool(getattr(world.health, "down", False))
        if down and not self._down:
            self.victim = tuple(world.player.position), now
        self._down = down
        from . import lineup, prey
        frame = max(1, world.producer.frame_index + 1) + getattr(world, "frames_ahead", 0)
        self.hunters, self.prey = [], []
        for thing in list(world.things.values()):
            mover = getattr(thing.entity, "animal", None)
            if mover is None or mover.dead or mover.creature is None or lineup.still(thing):      # /test animals
                continue
            if hunts(mover.creature):
                self.hunters.append((thing, mover, mover.at(frame)[0]))
            elif prey.nature_of(mover.creature) is not None:
                self.prey.append((thing, mover, mover.at(frame)[0]))
        if "gear" in self.words:
            self._gear(now)
        if self.more:
            self.more.look(now)

    def line_to(self, line, place) -> float:
        """How near this line of sight or flight passes the animal's middle; endless behind the player."""
        eye, way = line
        d = tuple(p - e for p, e in zip((place[0], place[1], place[2] + 60.0), eye))
        along = sum(a * b for a, b in zip(d, way))
        return math.inf if along <= 0 else math.sqrt(max(0.0, sum(a * a for a in d) - along * along))

    def whizzed(self, place) -> bool:
        return any(self.line_to(line, place) <= WHIZZ for _, *line in self._shots)

    def aimed_at(self, place) -> bool:
        anim = getattr(self.combat, "anim", None)
        if anim is None or not getattr(anim, "aiming", False):
            return False
        from .combat import facing
        return self.line_to((self.combat.eye(), facing(self.combat.pitch, self.combat.yaw)), place) <= IN_SIGHTS

    # -- gear --
    def _worn(self):
        return getattr(getattr(self.world, "_gameplay", None), "equipment", None)

    def _gear(self, now: float) -> None:
        worn = self._worn()
        self._ignored = worn.ignored_by() if worn is not None else {}
        self.seen = sight_share(self.world)
        self.heard = max(0.0, 1.0 + (worn.stat("FootstepVolumeMulti") if worn is not None else 0.0))
        if not self._ignored:
            return
        him = self.world.player.position
        for thing, mover, place in self.hunters:
            tag = TAGS.get(folder(mover.creature))
            if tag in self._ignored and (math.dist(place[:2], him[:2]) <= self._ignored[tag] or self.whizzed(place)):
                self._anyway[tag] = now + NOTICED_ANYWAY

    def ignores(self, creature, mind, hit: bool, now: float) -> bool:
        """This animal takes no notice of the player for what they wear. Whom it knows already it does not forget."""
        tag = TAGS.get(folder(creature))
        if "gear" not in self.words or tag not in self._ignored:
            return False
        if hit:
            self._anyway[tag] = now + NOTICED_ANYWAY
        return mind.at is None and now >= self._anyway.get(tag, -math.inf)

    # -- repel --
    def zones(self) -> tuple:
        """[(x, y, radius)] where no animal is born and no predator stays."""
        if "repel" not in self.words:
            return ()
        now = self.world.clock
        if 0.0 <= now - self._zones[0] < 1.0:
            return self._zones[1]
        building, out = getattr(getattr(self.world, "placing", None), "building", None), []
        player = self.world.player
        try:
            for claim in building.claims() if building is not None else ():
                if claim.kind == "tent":                 # READ CritterSuppressionRequiresResident: the tent alone
                    if player is not None and claim.holds(*player.position[:2]):
                        self._home_until = now + GRACE
                    if now > self._home_until:
                        continue
                out.append((claim.place[0], claim.place[1], math.sqrt(2.0) * claim.half + BUFFER))
        except Exception as ex:  # noqa: BLE001 - the animals live on
            log.warning("[WAYS] the claims could not be read: %s: %s", type(ex).__name__, ex)
        self._zones = now, tuple(out)
        return self._zones[1]

    def zone_at(self, x: float, y: float) -> tuple | None:
        return next((z for z in self.zones() if math.dist((x, y), z[:2]) < z[2]), None)

    # -- around --
    def clear(self, points, room: float = ROOM) -> bool:
        """No trunk, rock or building of the player on this way. A trunk or a building it stands in already does not count.
        A rock is its whole box, turned as the rock is (cover.Cover.rocks; READ, the mesh's own box), where the file's row names its turn.
        No row does today (28 December 2026): so far every rock is the circle that lies in its box at any turn, and its ends can still be
        run through. (Before that it was a circle of 0.6 of its longer half, and the large rocks were no rocks at all.) One that stands in a rock
        already (or within `room` of it) may go any way on which it is never deeper in the rock than it is now: out of it, not on
        through the rest of it (OURS; until then such a way was not looked at). How deep: 0 at the rock's middle, 1 at its edge."""
        if "around" not in self.words or len(points) < 2:
            return True
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        a, b, begin = (min(xs), min(ys)), (max(xs), max(ys)), points[0]
        pieces, near = list(zip(points, points[1:])), self.cover.near(a, b, room * 1.5)    # 1.5: the corner of a box with room round it
        for thing, radius, *_ in self.cover._standing("tree", a, b, near):
            r = radius + room
            if not (a[0] - r <= thing.x <= b[0] + r and a[1] - r <= thing.y <= b[1] + r) or math.dist(begin, (thing.x, thing.y)) <= r:
                continue
            if any(_near(p, q, (thing.x, thing.y)) < r for p, q in pieces):
                return False
        for _thing, x, y, half_x, half_y, turn in self.cover.rocks(a, b, near):
            r = half_x + room if turn is None else math.hypot(half_x + room, half_y + room)
            if not (a[0] - r <= x <= b[0] + r and a[1] - r <= y <= b[1] + r):
                continue
            if turn is None:                             # its turn is not known: the circle that lies in its box at any turn
                first, least = math.dist(begin, (x, y)) / r, min(_near(p, q, (x, y)) for p, q in pieces) / r
            else:
                box, sides = (x, y, turn, None), (half_x + room, half_y + room)
                first = _out(_local(box, begin), _local(box, begin), *sides)
                least = min(_out(_local(box, p), _local(box, q), *sides) for p, q in pieces)
            if least < 1.0 and (first > 1.0 or least < first - 1e-3):
                return False
        for box in self._buildings():
            if not _inside(box, begin, room) and any(_crosses(box, p, q, room) for p, q in zip(points, points[1:])):
                return False
        return self.more is None or self.more.house_free(points)

    def _buildings(self) -> list:
        building = getattr(getattr(self.world, "placing", None), "building", None)
        if building is None:
            return []
        return [(x, y, yaw, box) for kind, x, y, yaw, box in building.footprints() if kind != "Camp"]      # a tent's floor is open

    def walled(self, place, him) -> bool:
        """A rock or a wall stands between the two: it cannot bite him there."""
        if "around" not in self.words:
            return False
        if any(_inside(box, place) != _inside(box, him) or _crosses(box, place, him) and not _inside(box, place) for box in self._buildings()):
            return True
        a, b = (place[0], place[1], place[2] + 80.0), (him[0], him[1], him[2] + 80.0)
        return self.cover.meets(a, b, frozenset(("rocks", "houses"))) is not None

    # -- wounded --
    def limps_at(self, creature, usual: float) -> float:
        if "wounded" not in self.words:
            return usual
        name = creature["dcr"].rsplit("/", 1)[-1].partition(".")[0].removeprefix("DCR_AIAgent_")
        return LIMPS_AT.get(name, usual)

    def limp(self, mover, hurt: bool, frame: int, to: float, far: float) -> list:
        """The way of a hurt fox, rabbit or raccoon; [] for all others, who have a limping trot of their own."""
        word = LIMPS.get(folder(mover.creature)) if hurt and "wounded" in self.words else None
        clip, speed = mover.gait.get(word), mover.gait.get(f"{word}_speed")
        return go(mover, frame, to, far, clip, float(speed)) if clip and speed else []

    def cries(self, thing, fleeing: bool, now: float) -> None:
        """Hurt and on the run: it can be followed by its cries."""
        if "wounded" not in self.words:
            return
        if not fleeing:
            self._cry.pop(thing.number, None)
            return
        rng = self.rng
        when = self._cry.setdefault(thing.number, now + rng.uniform(*CRIES))
        if now >= when:
            self._cry[thing.number] = now + rng.uniform(*CRIES)
            from . import sound                          # ALTA_SOUNDS
            sound.cry(self.world, thing, "FleeScream")

    # -- rider --
    def _riding(self):
        ride = getattr(getattr(self.world, "_gameplay", None), "riding", None)
        from .mounts import RIDING
        return ride if ride is not None and getattr(ride, "state", None) == RIDING else None

    def landed(self, creature, leapt: bool) -> bool:
        """A strike landed on the player. True: it threw them off their horse."""
        kind, ride = folder(creature), self._riding() if "rider" in self.words else None
        if ride is None or kind not in THROWS or not (leapt or kind in RAMS):
            return False
        try:
            ride.dismount()
            from . import red_message
            red_message.say(THROWN)
            log.info("[WAYS] the %s throws you off your horse", kind.lower())
            return True
        except Exception as ex:  # noqa: BLE001 - the bite itself has landed
            log.warning("[WAYS] nobody was thrown off: %s: %s", type(ex).__name__, ex)
            return False

    # -- fear (animal_hunt.py) --
    def fear(self, herd, those, now: float) -> None:
        if "fear" in self.words and herd.TAG == "[PREY]":
            from . import animal_hunt
            animal_hunt.fear(self, those, now, self.hunters)
            if self.more:
                self.more.fear(those, now)

    # -- a predator's look: True when it was dealt with here --
    def live(self, beasts, one, frame: int, now: float, hurt: bool) -> bool:
        thing, mover, mind, nature, place, yaw = one
        mine, kind, phase = own(mind), folder(mover.creature), mind.phase
        clips = animals.strikes_of(mover.creature)
        if phase == "strike" and now < mind.until:
            return False
        if mind.at is not None and mind.how == "told" and phase in ("calm", *MINE) and self.ignores(mover.creature, _Nobody, False, now):
            mind.forget()                                # what another one told it: it takes no notice either
        if mind.at is not None:
            if phase in MINE:                            # the player comes before everything else (OURS)
                mind.phase, mine.quarry, mine.meal, mine.creeps = "calm", None, None, False
                return False
            if "rider" in self.words and phase not in ("calm", "return") and self._riding() and math.dist(place[:2], mind.start) > RIDER_LEASH:
                beasts._turn_back(one, frame, now)
                return True
            return "stalk" in self.words and self._creeping(beasts, one, clips, kind, frame, now, hurt)
        if phase == "stalk":
            mind.phase = "chase"                         # it lost him: predators.py sends it back
            return False
        if "camp" in self.words and self._camping(beasts, one, kind, frame, now):
            return True
        if not hunts(mover.creature):
            return False
        if phase in ("calm", "return", "repelled", "feed") and self._leaving(beasts, one, frame, now):
            return True
        if ("hunt" in self.words and self.combat is not None) and phase in ("calm", "hunt", "feed"):
            from . import animal_hunt
            return animal_hunt.live(self, beasts, one, clips, frame, now)
        return False

    def _way(self, beasts, mover, frame: int, to: float, far: float, clip, speed: float) -> bool:
        """It goes slowly this way, or a little beside it where something is in the way."""
        from .predators import SIDES
        for side in SIDES:
            steps = go(mover, frame, to + side, far, clip, speed)
            points = animals.points_of(steps)
            if beasts._way_there(mover.ground, points) and self.clear(points):
                mover.run(frame, steps)
                return True
        return False

    def creep(self, beasts, mover, mine: Own, to: float, far: float, frame: int, now: float) -> bool:
        """One more second of creeping towards something. False: there is no way."""
        kind = folder(mover.creature)
        step = mover.now(frame)
        speed = CREEP_SPEED[kind]
        clip = slow_clip(mover, speed)
        if "clips" in self.words:
            clip = _clip(CREEP_CLIPS[kind], (mover.gait.get("stalk") or mover.gait["walk"])["seconds"])
        if clip is None:
            return False
        if isinstance(step, animals._Run) and step.clip is clip and now - mine.turned < AIMS_ANEW and mover.run_left(frame) > 0.6:
            return True
        mine.turned = now
        return self._way(beasts, mover, frame, to, max(150.0, min(CREEP_LEG, far)), clip, speed)

    # -- stalk --
    def _creeping(self, beasts, one, clips, kind: str, frame: int, now: float, hurt: bool) -> bool:
        thing, mover, mind, _, place, _ = one
        mine, phase, far = own(mind), mind.phase, math.dist(place[:2], mind.there)
        if phase == "threat" and now >= mind.until and not hurt:
            mine.creeps = far > CREEP_ENDS[1] and beasts.rng.random() < CREEPS.get(kind, 0.0)
        elif phase not in ("chase", "stalk"):
            if phase in ("strike", "hold", "return"):
                mine.creeps = False
            return False
        if hurt or self.whizzed(place):
            mine.creeps = False
        if phase != "stalk":
            if not mine.creeps or far <= CREEP_ENDS[1] or far > FAR_AWAY:
                return False                             # predators.py: it runs in, or runs nearer first
            beasts._go(mind, "stalk", now)
            mine.near, mine.until, mine.aimed = beasts.rng.uniform(*CREEP_ENDS), now + CREEP_MOST, 0.0
            mine.aimed_at, mine.turned = beasts.rng.uniform(*AIMED_AT), -math.inf
            self.stalks += 1
            log.info("[WAYS] %s (entity %d) creeps up on you from %.0f m", mover.creature.get("name") or thing.key, thing.number, far / 100)
        from .prey import LOOK
        mine.aimed = mine.aimed + LOOK if kind == "Wolf" and self.aimed_at(place) else 0.0
        from .predators import LEASH
        if math.dist(place[:2], mind.start) > LEASH:
            mind.phase = "chase"                         # predators.py sends it back
            return False
        if not mine.creeps or far <= mine.near or now >= mine.until or mine.aimed >= mine.aimed_at \
                or not self.creep(beasts, mover, mine, _towards(place, mind.there), far, frame, now):
            mine.creeps = False
            beasts._chase(one, clips, frame, now)
        return True

    # -- camp --
    def _camping(self, beasts, one, kind: str, frame: int, now: float) -> bool:
        thing, mover, mind, _, place, _ = one
        mine = own(mind)
        if mine.camp is None:
            if self.victim is None or not self._down or now - self.victim[1] > CAMP_FRESH or kind not in CAMPS \
                    or math.dist(place[:2], self.victim[0][:2]) > CAMP_NEAR:
                return False
            mine.camp, mine.rests, mine.quarry, mine.meal = (self.victim[0], now + beasts.rng.uniform(*CAMPS[kind])), 0.0, None, None
            self.camped += 1
            log.info("[WAYS] %s (entity %d) stays where you fell", mover.creature.get("name") or thing.key, thing.number)
        if now >= mine.camp[1]:
            mine.camp = None
            if mind.phase == "camp":
                mover.graze(frame)
                beasts._go(mind, "calm", now)
            return False
        middle, begins = mine.camp[0], mind.phase != "camp"
        if begins:
            beasts._go(mind, "camp", now)
        elif mover.own_seconds(frame) < mover.run_ends:
            return True                                  # on its way
        elif mine.rests <= 0.0:                          # it got there
            mine.rests = now + beasts.rng.uniform(*CAMP_RESTS)
            mover.look(frame, _towards(place, middle), clip=mover.gait.get("idle"))
            return True
        elif now < mine.rests:
            return True
        mine.rests = 0.0
        turn = _towards(middle, place) if math.dist(middle[:2], place[:2]) > 1.0 else beasts.rng.uniform(-180.0, 180.0)
        walk, speed = mover.gait.get("walk"), mover.gait.get("walk_speed")
        for _ in range(12) if walk and speed else ():
            a, r = math.radians(turn + beasts.rng.uniform(-90.0, 90.0)), beasts.rng.uniform(*CAMP_RING)
            goal = middle[0] + r * math.cos(a), middle[1] + r * math.sin(a)
            far = math.dist(place[:2], goal)
            if far < 300.0:
                continue
            steps = go(mover, frame, _towards(place, goal), far, walk, float(speed))
            points = animals.points_of(steps)
            if beasts._way_there(mover.ground, points) and self.clear(points):
                mover.run(frame, steps)
                return True
        mine.rests = now + CAMP_RESTS[0]                 # nowhere to go: it stands and looks
        mover.look(frame, _towards(place, middle), clip=mover.gait.get("idle"))
        return True

    # -- repel --
    def _leaving(self, beasts, one, frame: int, now: float) -> bool:
        thing, mover, mind, _, place, _ = one
        if mind.phase == "repelled" and mover.own_seconds(frame) + 0.25 < mover.run_ends:
            return True
        zone = self.zone_at(*place[:2])
        if zone is None:
            if mind.phase == "repelled":
                mover.graze(frame)
                beasts._go(mind, "calm", now)
            return False
        from .predators import SIDES
        mine = own(mind)
        far = math.dist(place[:2], zone[:2])
        away = _towards(zone, place) if far > 1.0 else beasts.rng.uniform(-180.0, 180.0)
        for side in SIDES:
            steps = mover.plan_run(frame, away + side, max(600.0, zone[2] - far + OUTSIDE))
            points = animals.points_of(steps) if steps else ()
            if points and math.dist(points[-1], zone[:2]) > far + 100.0 and beasts._way_there(mover.ground, points) and self.clear(points):
                if mind.phase != "repelled":
                    self.repelled += 1
                    log.info("[WAYS] %s (entity %d) leaves the claimed land", mover.creature.get("name") or thing.key, thing.number)
                mine.quarry, mine.meal = None, None
                mover.run(frame, steps)
                beasts._go(mind, "repelled", now)
                return True
        if mind.phase == "repelled":                     # no way out from here: it stays where it is until there is one
            beasts._go(mind, "calm", now)
        return False


class _Nobody:
    at = None                                            # a mind that knows of nobody, for `ignores`


# --- lines and boxes -------------------------------------------------------------------------------------------------------------
def _near(p, q, c) -> float:
    """How near the piece p-q comes to c."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    size = dx * dx + dy * dy
    t = 0.0 if not size else min(1.0, max(0.0, ((c[0] - p[0]) * dx + (c[1] - p[1]) * dy) / size))
    return math.hypot(p[0] + dx * t - c[0], p[1] + dy * t - c[1])


def _local(box, p) -> tuple:
    x, y, yaw, _ = box
    a, dx, dy = math.radians(yaw), p[0] - x, p[1] - y
    return dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)


def _out(p, q, half_x: float, half_y: float) -> float:
    """How far out of a box the piece p-q stays where it is deepest in it: 0 at the box's middle, 1 at its edge, more outside. p and q
    in the box's own measure (_local), the box half_x and half_y to each side of its middle. That is the larger of |x| / half_x and
    |y| / half_y, and along a straight piece it is least at an end, or where one of the two is nothing, or where the two are the same."""
    u, v, du, dv = p[0] / half_x, p[1] / half_y, (q[0] - p[0]) / half_x, (q[1] - p[1]) / half_y
    spots = [0.0, 1.0]
    for at, by in ((u, du), (v, dv), (u - v, du - dv), (u + v, du + dv)):
        if abs(by) > 1e-12 and 0.0 < -at / by < 1.0:
            spots.append(-at / by)
    return min(max(abs(u + du * t), abs(v + dv * t)) for t in spots)


def _inside(box, p, room: float = 0.0) -> bool:
    (u, v), (x0, y0, x1, y1) = _local(box, p), box[3]
    return x0 - room <= u <= x1 + room and y0 - room <= v <= y1 + room


def _crosses(box, p, q, room: float = 0.0) -> bool:
    """Does the piece p-q touch the turned box? (the slab rule)"""
    (u0, v0), (u1, v1), (x0, y0, x1, y1) = _local(box, p), _local(box, q), box[3]
    low, high = 0.0, 1.0
    for a, b, least, most in ((u0, u1, x0 - room, x1 + room), (v0, v1, y0 - room, y1 + room)):
        if abs(b - a) < 1e-9:
            if not least <= a <= most:
                return False
            continue
        s, t = sorted(((least - a) / (b - a), (most - a) / (b - a)))
        low, high = max(low, s), min(high, t)
    return low <= high


# --- the ways in -----------------------------------------------------------------------------------------------------------------
def join(world, combat) -> Ways | None:
    """For prey.Prey (and what is built on it): the Ways of this world, one for all of them; None without the switch."""
    global _now
    chosen = words()
    if not chosen:
        if _now is not None and _now.world is not world:
            _now = None
        return None
    if _now is None or _now.world is not world or _now.combat is not combat or _now.words != chosen:
        _now = Ways(world, combat, chosen)
        log.info("[WAYS] animals: %s", ", ".join(w for w in WORDS + MORE if w in chosen))
    return _now


def _current() -> Ways | None:
    return _now if _now is not None and switches.text(SWITCH) else None              # the next world may have the switch off


def no_birth(x: float, y: float) -> bool:
    """HOOK population.py: this is land of the player where no wild animal is born. Walking there stays allowed (READ: prey may)."""
    ways = _current()
    return ways is not None and ways.zone_at(x, y) is not None


def blocked(a, b) -> bool:
    """HOOK animals.Animal._next: a trunk, a rock or a building of the player stands on the way a-b of one that wanders."""
    ways = _current()
    return ways is not None and not ways.clear((a, b))


def sight_share(world) -> float:
    """HOOK bandits.py, bandit_fight.py: how fast an enemy notices the player by sight; 1.0 without `gear`. READ DR_AITarget 14, 16;
    that the two numbers multiply is INFERRED."""
    if "gear" not in words():
        return 1.0
    worn = getattr(getattr(world, "_gameplay", None), "equipment", None)
    if worn is None:
        return 1.0
    share = 1.0 + worn.stat("AISightAcquireScalar")
    dark = worn.stat("AISightAcquireScalarNight")
    if dark:
        from . import habitat
        if habitat.sky(habitat.now(world)).night:
            share *= 1.0 + dark
    return max(0.0, share)
