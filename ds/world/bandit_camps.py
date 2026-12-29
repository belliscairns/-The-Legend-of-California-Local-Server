"""What bandits do at their camps, hideouts and strongholds while they are calm, and who comes when they are attacked (swarm 13, 25 December 2026).
NOT SEEN in the game. Needs ALTA_BANDITS, ALTA_BANDITS_FIGHT and ALTA_BANDITS_WALK.

    ALTA_BANDIT_CAMPS=patrol,bodies,reinforce,stand,poi      (words; 1 = these five; nothing without it)

  patrol     one man of a camp walks round it, and in a stronghold men walk from post to post, with a pause on the way
  bodies     a calm man who sees a dead one goes there and looks at him
  reinforce  when one man or nobody is left of a camp (danger 2 and more), 1 time in 5 others come running from outside
  stand      the men of a camp stand anywhere within 20 m and face its middle; 1 camp in 20 (danger 2 and more) seems empty: they come
             when the player is in the middle of it
  poi        hideouts and small strongholds (danger 2 and more): 3 to 7 visits in 100 are an ambush, in one or more waves, announced by a
             whistle. For 25 to 35 minutes after the player's death the large and the repeated ones are rarer (saved with the character)
  idle       not in 1, new things in the world: a fire and up to three men who stand round it; at a target practice a target and one who
             shoots at it. The fire and the target are one mesh each, as the camp's tents are
  walks      not in 1, clips never sent before: men of the Syndicate (danger 3) and of the Legion (danger 4) with a pistol stand and walk
             in their own way
  sure       a word for a look at it: every one of the chances above comes true

READ (emulator_out/swarm4/game-side/reader/out): DR_AIBehavior_OOC_PatrolSpline, DR_AIBehavior_OOC_InspectDeadBody,
DR_Vignette_Behavior_DynamicLevel, STUI_DataPicker_SpawnBehavior, DR_Vignette_SpawnBehavior_AwayFromPlayers, DR_CombatPoi,
DR_CombatPoi_EventBehavior_Ambush, STUI_DataPicker_POIM_Events and _POI_SML_Events, DCR_POI_Event_Ambush_*, DR_Player_Intensity,
DCR_SOCampfirePoint, the Marksman's behaviour. Each number below says whether it is READ.
OURS: WHERE a patrol goes. The game's routes are splines of the levels and in none of our files; the places where they begin are known
(data/settlements.json "patrol"), so a man goes from there past the other known spots of the place, and round a wild camp in a ring.
UNKNOWN: the clip of looking at a dead man and how long he looks (he stands as one who searches, OURS); how the picker counts a
modifier (weight times 1 + scalar times value, INFERRED)."""
from __future__ import annotations

import logging
import math
import random
from dataclasses import replace

from .. import switches
from . import animals, bandit_moves, bandit_routes as routes, hooks, patrol, people
from .bandits import ASIDE, SEES_CALM, apart

log = logging.getLogger("ds.bandit_camps")

SWITCH = "ALTA_BANDIT_CAMPS"
RULES = ("patrol", "bodies", "reinforce", "stand", "poi")
WORDS = (*RULES, "idle", "walks", "sure")
ORDER = 60                                               # in each hook list that is joined
LOOK = 0.5                                               # OURS: seconds between two thoughts of one man
# --- patrol
LEG, SPEED = (20.0, 120.0), 48.0                         # READ: seconds, units a second (the clip's own speed is the same)
PAUSE, LOOKS, TURNS_AFTER = (0.5, 1.3), 6.7, (5.0, 7.0)  # READ: before and after the look round; at the end of the way
ONE_IN = 3_000.0                                         # READ: one man for each route within this
RING, CORNERS = (800.0, 1_200.0), 8                      # OURS: round a wild camp
AT_POST, FROM_POST, STOPS = 1_500.0, (400.0, 3_500.0), 5 # OURS: whose post is near a route's beginning; from one spot to the next
AGAIN_THERE = 120.0                                      # OURS: seconds until a point that no way led to is tried again
# --- a dead man
STOPS_AT, WITHIN, LONGEST = 150.0, 200.0, 30.0           # READ
STUDIES = 5.0, 9.0                                       # OURS
# --- a camp
RADIUS = 2_000.0                                         # READ (of a vignette)
APART, SPREAD_LEVEL = 200.0, 250.0                       # READ; OURS: how much higher or lower than the middle
HOW = (("none", 15.0), ("centre", 80.0), ("ambush", 5.0))          # READ, the third from danger 2 on
REINFORCED, DELAY = 0.2, (3.0, 10.0)                     # READ
# --- a hideout
POI = {"micro": 2_000.0, "small": 4_000.0}               # READ: InRadius
AWAKE = 5.0                                              # READ: seconds inside before the event is chosen
SLEEPS = 15_000.0                                        # as townsfolk.HIDE: from here on it is a new visit
COOLS = 120.0, 240.0                                     # READ
SMALL, MEDIUM, LARGE, WAVES, BETWEEN, BEFORE = (2, 4), (5, 10), (12, 17), (2, 3), (20.0, 40.0), (3.0, 20.0)            # READ
# READ: (weight, from which danger, how many, how many waves, the scalar of the player's intensity); a small one asks for it at a small
EVENTS = {"micro": ((320.0, 1, None, None, 0.0), (10.0, 2, SMALL, (1, 1), 0.0), (2.0, 2, SMALL, WAVES, 2.0), (1.0, 3, MEDIUM, (1, 1), 2.0),
                    (1.0, 3, MEDIUM, WAVES, 2.0)),
          "small": ((320.0, 1, None, None, 0.0), (10.0, 2, SMALL, (1, 1), 1.0), (2.0, 2, SMALL, WAVES, 2.0), (1.0, 3, MEDIUM, (1, 1), 2.0),
                    (1.0, 3, MEDIUM, WAVES, 2.0), (0.5, 3, LARGE, (1, 1), 2.0), (0.5, 3, LARGE, WAVES, 2.0))}
WHISTLE = "AAE_Npc_Human_Event_Ambush_Whistle"           # READ
QUIET = 25 * 60.0, 35 * 60.0                             # READ: Intensity 0 for so long after he was downed or killed
MOST = 8                                                 # OURS: of one group that comes, for the room in a message
LEFT = 19_500.0                                          # as encounters.LEFT
PART = "quiet_after_death"
# --- idle
SEATS, ROUND_FIRE, WARMS, AGAIN = 3, (180.0, 300.0), (25.0, 60.0), (20.0, 60.0)        # READ 3 and 100 to 300; OURS: seconds
FIRE, TARGET = 2817, 6017                                # numbers of the dictionary: SM_Generic_Campfire_B, SM_Primitive_ArcheryTarget_A
WITH_FIRE = {"camp site": (0.0, 0.0), "loggers": (0.0, 0.0), "trappers": (350.0, 90.0)}      # READ (camp_scenery.CAMPS)
RANGE, WATCHES, SHOOTS = 1_000.0, (500.0, 500.0), (1.0, 3.0)       # READ: before the target; the others; seconds between two shots
_A = "/Game/Alta/Animations/AI/Pistol/"
# MEASURED (clips_pistol.txt, clips_other.txt): seconds and travel. The Legion has no clip of its own that stops: the common one, as READ
_STOP = {"clip": _A + "Patrol/CLP_CHAR_AI_Pistol_Patrol_Walk_Stop", "seconds": 0.9333, "travel": 33.0}
FACTIONS = {
    "Syndicate": {"idle": {"clip": _A + "Factions/Syndicate/CLP_CHAR_AI_Pistol_Patrol_Guard_Syndicate_01", "seconds": 36.3333},
                  "walk_start": {"clip": _A + "Factions/Syndicate/CLP_CHAR_AI_Pistol_Patrol_Walk_Start_Syndicate_01", "seconds": 1.4667, "travel": 129.5},
                  "walk": {"clip": _A + "Factions/Syndicate/CLP_CHAR_AI_Pistol_Patrol_Walk_Loop_Syndicate_01", "seconds": 4.5667, "travel": 579.6},
                  "walk_stop": _STOP, "rate": 1.0},
    "Legion": {"idle": {"clip": _A + "Factions/Legion/CLP_CHAR_AI_Pistol_Patrol_Guard_Idle_Legion_01", "seconds": 32.0},
               "walk_start": {"clip": _A + "Factions/Legion/CLP_CHAR_AI_Pistol_Patrol_Walk_Start_F_Legion", "seconds": 2.5, "travel": 106.0},
               "walk": {"clip": _A + "Factions/Legion/CLP_CHAR_AI_Pistol_Patrol_Walk_F_Legion_01", "seconds": 13.4667, "travel": 768.6},
               "walk_stop": _STOP, "rate": 1.0}}
FACTION_OF = {3: "Syndicate", 4: "Legion", 5: "Legion"}  # READ
IDS = {"Guard_Syndicate_01": 30944862640708, "Start_Syndicate_01": 241275840461292, "Loop_Syndicate_01": 20006329562684,
       "Guard_Idle_Legion_01": 193763617238392, "Start_F_Legion": 254354006590168, "Walk_F_Legion_01": 150721968253736,
       "Patrol_Walk_Stop": 162603533103446}              # MEASURED in the game's files: who does not come out under this number is not sent


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    if switches.is_on(said):
        return frozenset(RULES)
    out = frozenset(w.strip() for w in said.replace("+", ",").split(",")) & frozenset(WORDS)
    return out | (frozenset(RULES) if out == {"sure"} else frozenset())


_faction_moves: dict = {}


def faction_moves(name: str) -> dict | None:
    """The clips of this faction in the form of patrol.moves_of, or None when one would not be sent under its measured number."""
    if name not in _faction_moves:
        line, out = [n / 20 for n in range(21)], {}
        for word, clip in FACTIONS[name].items():
            if isinstance(clip, dict):
                want = next((number for end, number in IDS.items() if clip["clip"].endswith(end)), None)
                if people.clip_number(clip["clip"]) != want:
                    log.warning("[CAMPS] the %s walk as everybody: %s has another number", name, clip["clip"])
                    out = None
                    break
                clip = dict(clip, way=line)              # how its travel is spread over its time was not measured: evenly
            out[word] = clip
        _faction_moves[name] = out
    return _faction_moves[name]


def tier_of(name: str) -> int:
    return int(name.rsplit("_t", 1)[1]) if name[-3:-1] == "_t" and name[-1].isdigit() else 1


class Group:
    """Men who come from outside: reinforcements or an ambush."""

    def __init__(self, middle, near: float, men, post) -> None:
        self.middle, self.near, self.men, self.post = middle, near, list(men), post
        self.sent: set = set()
        self.since = 0.0                                 # seconds since they came: for 5 of them they hear where he is


class Visit:
    """The player at one hideout, from its waking to its sleeping."""

    def __init__(self) -> None:
        self.inside = 0.0
        self.event = None                                # None: not chosen yet; () nothing; (count, waves still to come)
        self.wait, self.cools = 0.0, 0.0


class CampLife:
    def __init__(self, fighters, rng=None) -> None:
        self.them, self.combat, self.world = fighters, fighters.combat, fighters.world
        self.rng = rng or random.Random()
        self.words = words()
        self.next_thought: dict = {}                     # number of a man -> when he looks about again
        self.studied: dict = {}                          # number of a dead man -> who goes to him
        self.routes: dict = {}                           # number of a man -> Route
        self.no_route: dict = {}                         # number of a man -> when he is asked again
        self.seats: dict = {}                            # number of a man -> when he goes to the fire again
        self.groups: list[Group] = []
        self.coming: list = []                           # [seconds left, what is done then, the camp or None]
        self.decided: set = set()                        # camps (id) whose reinforcements were thrown for
        self.waiting: dict = {}                          # camp -> how many wait for the player to come in
        self.visits: dict = {}                           # place key -> Visit
        self.quiet = 0.0                                 # seconds of rest that are left after his death
        self.fell = None                                 # (deaths, down) at the last look
        self.camps = None
        self.fires: dict = {}                            # camp -> (x, y) of its fire
        self.targets: dict = {}                          # camp -> (x, y, direction from the shooter to it)
        self.props: dict = {}                            # camp -> what was put there for it
        self.shooter: dict = {}                          # number -> [rounds, when he fires next]
        self.slow = 0.0

    # -- joining --
    def hang(self) -> None:
        for name, fn, kind in (("step", self.after_step, "after"), ("_stroll", self.stroll, "around")):
            hooks.on(self.them, name, f"bandits.{name}").add(fn, order=ORDER, name="camp life", kind=kind, replace=True)

    sure = property(lambda self: "sure" in self.words)

    def chance(self, part: float) -> bool:
        return self.sure or self.rng.random() < part

    # -- the time that goes by --
    def after_step(self, dt: float) -> None:
        if self.world.player is None or not self.world.reports or animals.own_time.since is not None:
            return
        self._fallen()
        self.quiet = max(0.0, self.quiet - dt)
        self.slow += dt
        if self.slow < 0.25:
            return
        dt, self.slow = self.slow, 0.0
        self._find_camps()
        x, y = self.world.player.position[:2]
        for row in list(self.coming):
            row[0] -= dt
            if row[0] <= 0:
                self.coming.remove(row)
                row[1]()
        if self.camps is not None:
            for camp in list(self.camps.stand):
                self._camp(camp, x, y)
            here = {id(camp) for camp in self.camps.stand}
            for table in (self.waiting, self.fires, self.targets, self.props):
                for camp in [c for c in table if id(c) not in here]:
                    gone = table.pop(camp)
                    if table is self.props:
                        for number in gone:
                            self.world.remove_thing(number)
            self.decided &= here
        if "poi" in self.words:
            self._hideouts(dt, x, y)
        for group in list(self.groups):
            self._lead(group, dt, x, y)
        for table in (self.next_thought, self.routes, self.no_route, self.seats, self.shooter):
            for number in [n for n in table if n not in self.them.minds]:
                del table[number]
        for body, man in list(self.studied.items()):
            if body not in self.world.things:
                del self.studied[body]
            elif man is not None and man not in self.them.minds:
                self.studied[body] = None                # he is dead himself: the next one may go

    def _fallen(self) -> None:
        """READ DR_Player_Intensity: downed or killed, his intensity is 0 for 25 to 35 minutes."""
        health = self.world.health
        now = getattr(health, "deaths", 0), bool(getattr(health, "down", False)) or health.current <= 0
        if self.fell is not None and (now[0] > self.fell[0] or now[1] and not self.fell[1]):
            self.quiet = self.rng.uniform(*QUIET)
            log.info("[CAMPS] the player fell: %.0f quiet minutes", self.quiet / 60)
        self.fell = now

    def intensity(self, tier: int) -> float:
        """READ: the player's, and a quarter for each danger above 2."""
        return (0.0 if self.quiet > 0 else 1.0) + max(0, tier - 2) * 0.25

    def _find_camps(self) -> None:
        from .encounters import Camps
        found = next((m for m in getattr(getattr(self.world, "life", None), "managers", ()) if isinstance(m, Camps)), None)
        if found is None or found is self.camps:
            return
        self.camps = found
        hooks.on(found, "alive", "camps.alive").add(self.alive, order=ORDER, name="camp life", kind="around", replace=True)
        if "stand" in self.words:
            hooks.on(found, "_build", "camps.build").add(self.build, order=ORDER, name="camp life", kind="around", replace=True)

    # -- one calm man --
    def stroll(self, go, mind) -> None:
        go(mind)
        stance, now = mind.thing.entity.stance, self.world.clock
        walk = stance.stroll
        if walk is None or not isinstance(walk, patrol.Stroll):
            return
        number, frame = mind.thing.number, self.them._frame()
        if "walks" in self.words and type(walk) is patrol.Stroll and mind.gun == "pistol" and walk.sent is None:
            self._own_way(mind, walk)
        if isinstance(walk, routes.Errand):
            if walk.kind == "marksman":
                self._practice(mind, walk, frame, now)
            if walk.done:
                stance.stroll = None                     # patrol.py has him again from where he stands
                if walk.kind != "patrol":
                    mind.stays = None
                go(mind)
                return
        due = self.next_thought.get(number)
        if due is None:
            self.next_thought[number] = now + self.rng.uniform(0.0, LOOK)
        elif now >= due:
            self.next_thought[number] = now + LOOK
            self._think(mind, walk, frame, now)

    def _own_way(self, mind, walk) -> None:
        moves = faction_moves(FACTION_OF[tier_of(mind.name)]) if tier_of(mind.name) in FACTION_OF else None
        if moves is not None and walk.moves is not moves:
            first = walk.steps[0]
            walk.moves = moves
            walk.steps = [walk._stand(0.0, first.b, first.yaw_a)]

    def _think(self, mind, walk, frame: int, now: float) -> None:
        busy = isinstance(walk, routes.Errand)
        if "bodies" in self.words and not (busy and walk.kind == "body"):
            body = self._body(mind)
            if body is not None:
                if self._ready(walk, frame):
                    self.studied[body] = mind.thing.number
                    log.info("[CAMPS] %s (entity %d) sees a dead man %.0f m away and goes to him", mind.name, mind.thing.number,
                             math.dist(self.world.things[body].place[:2], mind.thing.place[:2]) / 100)
                    self._goes(mind, walk, frame, "body", self._study(mind, body, now))
                return
        if busy:
            return
        step = walk.steps[-1]
        if not isinstance(step, patrol._Stand) or walk._seconds(frame) < step.start + 1.0:
            return
        number = mind.thing.number
        if "patrol" in self.words and now >= self.no_route.get(number, 0.0):
            route = self.routes.get(number) or self._route(mind)
            if route is not None:
                self.routes[number] = route
                self._goes(mind, walk, frame, "patrol", route.plan(self, mind))
                return
            self.no_route[number] = now + 20.0
        if "idle" in self.words and number not in self.routes:
            self._leisure(mind, walk, frame, now)

    def _ready(self, walk, frame: int) -> bool:
        """He stands; who walks ends his round first."""
        step, t = walk.steps[-1], walk._seconds(frame)
        if isinstance(step, patrol._Walk):
            if t >= step.start:
                step.halt(t - step.start)
            return False
        return True

    def _goes(self, mind, walk, frame: int, kind: str, plan) -> None:
        place, yaw, clip, share = walk.at(frame)
        moves = walk.moves
        errand = routes.Errand(kind, plan, moves, place, yaw, frame, walk.ground, lambda: self._around(mind), walk.size,
                               self.rng.getrandbits(32), share * clip["seconds"] if clip is moves["idle"] else 0.0)
        errand.lift = walk.lift
        mind.thing.entity.stance.stroll = errand

    def _around(self, mind, far: float = 6_000.0) -> list:
        return self.them._spots(mind, far)

    # -- the dead --
    def _body(self, mind) -> int | None:
        """The number of a dead man he sees and nobody has gone to."""
        if not self.combat.dead or mind.alert:
            return None
        x, y, _ = mind.thing.place
        for number in self.combat.dead:
            thing = self.world.things.get(number)
            if thing is None or self.studied.get(number, None) is not None or getattr(thing.entity, "stance", None) is None:
                continue
            far = math.dist(thing.place[:2], (x, y))
            if far <= SEES_CALM and abs(apart(routes.toward((x, y), thing.place), mind.yaw)) <= ASIDE and self.them.sees(mind, thing.place):
                return number
        return None

    def _study(self, mind, body: int, now: float):
        state = {"n": 0}
        place = tuple(self.world.things[body].place[:2])
        alert = (bandit_moves.moves_of(mind.gun) or {}).get("alert")

        def plan(errand, start, here, yaw):
            state["n"] += 1
            far = math.dist(here, place)
            if state["n"] == 1:
                return routes.Stand(start, max(1.0, abs(apart(routes.toward(here, place), yaw)) / patrol.TURNS), errand.moves["idle"], here, yaw,
                                    routes.toward(here, place) if far > 1.0 else None)
            if state["n"] == 2 and far > WITHIN:
                a = math.atan2(here[1] - place[1], here[0] - place[0])
                goal = place[0] + STOPS_AT * math.cos(a), place[1] + STOPS_AT * math.sin(a)
                way, *_ = yield from routes.finding(start, errand.moves, here, yaw, [goal],
                                                    [s for s in errand.around() if math.dist(s[:2], place) > 1.0], errand.ground, errand.size, 50.0)
                if way is not None:
                    way.no_longer_than(LONGEST)          # READ: then he gives it up, and looks from where he is
                    return way
                state["n"] = 2
            if state["n"] <= 3:
                state["n"] = 3
                return routes.Stand(start, self.rng.uniform(*STUDIES), alert or errand.moves["idle"], here, yaw,
                                    routes.toward(here, place) if far > 1.0 else None)
            return None
        return plan

    # -- routes --
    def _route(self, mind):
        """The way this man goes round on, when there is one that nobody has."""
        number, (x, y) = mind.thing.number, mind.thing.place[:2]
        if mind.sniper:
            return None
        for camp in self.camps.stand if self.camps is not None else ():
            if number in camp.men:
                if camp is getattr(self.camps.posse, "camp", None):
                    return None                          # posse.py leads him: a round of his own would leave him behind
                if any(n in self.routes for n in camp.men) or sum(n in self.them.minds for n in camp.men) < 2:
                    return None                          # OURS: one of them, and one who is alone stays
                r, a0 = self.rng.uniform(*RING), self.rng.uniform(0.0, math.tau)
                ring = [(camp.middle[0] + r * math.cos(a0 + math.tau * k / CORNERS), camp.middle[1] + r * math.sin(a0 + math.tau * k / CORNERS))
                        for k in range(CORNERS)]
                return self._made(mind, ring, True)
        folk = getattr(self.world, "townsfolk", None)
        for place in folk.outposts.places if folk is not None else ():
            if math.dist(place.at[:2], (x, y)) > 20_000.0 or not any(p.number == number for p in folk.posts.get(place.key, ())):
                continue
            from .townsfolk import _turned, layouts
            row = layouts().get(place.kind) or {}
            begins = [_turned(place, *spot)[0] for spot in row.get("patrol", ())]
            taken = [route.points[0] for route in self.routes.values()]
            own = min((p for p in begins if all(math.dist(p[:2], q) > ONE_IN for q in taken)), key=lambda p: math.dist(p[:2], (x, y)), default=None)
            if own is None or math.dist(own[:2], (x, y)) > AT_POST:
                return None
            spots = [_turned(place, *spot)[0] for what in ("patrol", "nodes", "posts") for spot in row.get(what, ())]
            return self._made(mind, self._stops(own, spots, place.at), False)
        return None

    def _stops(self, own, spots, middle) -> list:
        """From spot to spot, the nearest first; where there are too few, points round the middle."""
        land, points = self.them.land, []
        out = getattr(land, "way_out", None)

        def open_(p):
            if land.usable(*p[:2]):
                return tuple(p[:2])
            found = out(p) if out is not None and len(p) > 2 else None
            return tuple(found[:2]) if found else None
        at = open_(own)
        if at is None:
            return []
        points.append(at)
        left = [p for p in (open_(spot) for spot in spots) if p is not None]
        while len(points) < STOPS:
            near = [p for p in left if FROM_POST[0] <= math.dist(p, points[-1]) <= FROM_POST[1] and all(math.dist(p, q) >= FROM_POST[0] for q in points)]
            if not near:
                break
            points.append(min(near, key=lambda p: math.dist(p, points[-1])))
        for k in range(12):
            if len(points) >= 3:
                break
            a, r = self.rng.uniform(0.0, math.tau), self.rng.uniform(600.0, 1_600.0)
            p = middle[0] + r * math.cos(a), middle[1] + r * math.sin(a)
            if land.usable(*p) and all(math.dist(p, q) >= FROM_POST[0] for q in points):
                points.append(p)
        return points

    def _made(self, mind, points, round_: bool):
        land = self.them.land
        points = [p for p in points if land.usable(*p)]
        if len(points) < (4 if round_ else 2):
            return None
        log.info("[CAMPS] %s (entity %d) goes on patrol past %d points", mind.name, mind.thing.number, len(points))
        return Route(points, round_, min(range(len(points)), key=lambda k: math.dist(points[k], mind.thing.place[:2])), self.rng)

    # -- a camp --
    def _camp(self, camp, x: float, y: float) -> None:
        far = math.dist(camp.middle, (x, y))
        if "idle" in self.words and camp not in self.props:
            self._furnish(camp)
        count = self.waiting.get(camp)
        if count is not None:
            if count > 0 and far <= RADIUS / 2 and not any(row[2] is camp for row in self.coming):
                log.info("[CAMPS] %s: the player is in the middle of it", camp.name)
                self.coming.append([self.rng.uniform(*DELAY), lambda: self._sprung(camp, count), camp])
            return
        if "reinforce" not in self.words or id(camp) in self.decided or camp.over or camp.tier < 2:
            return
        if sum(n in self.world.things and n not in self.combat.dead for n in camp.men) > 1 or not any(n in self.combat.dead or n not in self.world.things
                                                                                                   for n in camp.men):
            return
        self.decided.add(id(camp))
        if not self.chance(REINFORCED):
            return
        from . import camp_chests, encounters
        count = self.rng.randint(*camp_chests.every_kind(encounters.CAMPS).get(camp.name, (2, 3)))
        log.info("[CAMPS] %s: %d more are on their way", camp.name, count)
        self.coming.append([self.rng.uniform(*DELAY), lambda: self._join_camp(camp, count, 2 * RADIUS), camp])

    def alive(self, go, camp) -> int:
        """Around Camps.alive: nobody says that a camp is empty while others are still to come."""
        there = go(camp)
        if "reinforce" in self.words and there == 0 and camp.men and id(camp) not in self.decided and camp.tier >= 2 and not camp.over:
            return 1                                     # READ: it is not over before that was decided
        return there or int(self.waiting.get(camp, 0) > 0 or any(row[2] is camp for row in self.coming))

    def _join_camp(self, camp, count: int, radius: float) -> None:
        if self.camps is None or camp not in self.camps.stand:
            return
        men = self.bring(camp.middle, radius, count, camp.tier)
        camp.men += men
        if men:
            self.groups.append(Group(camp.middle, 2 * RADIUS, men, lambda: self._post(camp.middle)))

    def _sprung(self, camp, count: int) -> None:
        self.waiting.pop(camp, None)
        self.decided.add(id(camp))                       # OURS: who fell into an ambush meets no reinforcements as well
        self._join_camp(camp, count, 3 * RADIUS)

    def _post(self, middle) -> tuple:
        for _ in range(30):
            a, r = self.rng.uniform(0.0, math.tau), self.rng.uniform(250.0, 900.0)
            p = middle[0] + r * math.cos(a), middle[1] + r * math.sin(a)
            if self.them.land.usable(*p):
                return p
        return tuple(middle[:2])

    def build(self, go, name, middle, tier, places) -> bool:
        """Around Camps._build: how its men stand."""
        row = [r for r in HOW if tier >= 2 or r[0] != "ambush"]
        how = "ambush" if self.sure and tier >= 2 else self.rng.choices([r[0] for r in row], [r[1] for r in row])[0]
        before = self.camps.camp
        made = go(name, middle, tier, self._facing(middle, places) if how == "centre" else [] if how == "ambush" else places)
        camp = self.camps.camp
        if made and how == "ambush" and camp is not None and camp is not before:
            self.waiting[camp] = len(places)
            log.info("[CAMPS] %s seems to be empty: %d wait for the player", name, len(places))
        return made

    def _facing(self, middle, places) -> list:
        """READ: anywhere within the radius, rather near the middle, 2 m from each other, everybody looks at the middle."""
        ground, rows = self.camps.land.ground, []
        level = ground(*middle[:2])
        for _ in range(30 * len(places)):
            a, r = self.rng.uniform(0.0, math.tau), RADIUS * math.sqrt(self.rng.random())
            p = middle[0] + r * math.cos(a), middle[1] + r * math.sin(a)
            if r >= 200.0:
                rows.append((self.rng.random() + 1.0 - r / RADIUS, p))
        out = []
        for _, p in sorted(rows, reverse=True):
            if len(out) == len(places):
                return out
            if all(math.dist(p, q[0][:2]) >= APART for q in out) and self.camps._good(*p) and abs(ground(*p) - level) <= SPREAD_LEVEL:
                out.append(((*p, ground(*p)), routes.toward(p, middle)))
        return places if len(out) < len(places) else out

    # -- who comes from outside --
    def bring(self, middle, radius: float, count: int, tier: int) -> list[int]:
        """New men, away from the player. -> their numbers; fewer where the ground or the messages have no room."""
        from . import spawns
        from .encounters import MEN
        out = []
        for spot in self._outside(middle, radius, min(count, MOST)):
            key = people.find(self.rng.choice(MEN[min(max(tier, 1), max(MEN))]), spawns.RECIPES)
            spawn, = spawns.parse_spawns(key + "+")
            try:
                out.append(self.world.add_thing(replace(spawn, location=(*spot, self.them.land(*spot)), yaw=routes.toward(spot, middle))).number)
            except ValueError as ex:
                if "no room" not in str(ex):
                    raise
                log.info("[CAMPS] no room in a message for one more")
                break
        log.info("[CAMPS] %d men come from outside", len(out))
        return out

    def _outside(self, middle, radius: float, count: int) -> list:
        """READ DR_Vignette_SpawnBehavior_AwayFromPlayers: far from the middle, on one side of it, at least half the radius from the player,
        and rather where he does not see them."""
        me, land, side = self.world.player.position, self.them.land, self.rng.uniform(0.0, math.tau)
        beside = middle[0] + radius * math.cos(side), middle[1] + radius * math.sin(side)
        things, rows = [t.place[:2] for t in self.world.things.values()], []
        for _ in range(60):
            a, r = self.rng.uniform(0.0, math.tau), radius * math.sqrt(self.rng.random())
            p = middle[0] + r * math.cos(a), middle[1] + r * math.sin(a)
            if math.dist(p, me[:2]) < radius / 2 or not self._roomy(p) or any(math.dist(p, q) < APART for q in things):
                continue
            rows.append((self.rng.uniform(0.0, 25.0) + 50.0 * r / radius + 50.0 * max(0.0, 1.0 - math.dist(p, beside) / max(2_000.0, radius)), p))
        rows.sort(reverse=True)
        rows = [(score + (1_000.0 if self._hidden(p) else 0.0), p) for score, p in rows[:16]] + rows[16:]
        out = []
        for _, p in sorted(rows, reverse=True):
            if len(out) < count and all(math.dist(p, q) >= APART for q in out):
                out.append(p)
        return out

    def _roomy(self, p) -> bool:
        from . import foliage
        land = self.them.land
        if not all(land.usable(p[0] + dx, p[1] + dy) for dx, dy in ((0, 0), (90, 0), (-90, 0), (0, 90), (0, -90))):
            return False
        known = foliage.load()
        return known is None or not any(t.kind != "pick" and t.far(*p) < t.radius + 90.0 for t in known.around(*p, 700.0))

    def _hidden(self, p) -> bool:
        """The land or a rock is between him and the player. bandits.sees is asked, as for a man who is after the player."""
        z = self.them.land(*p)

        class Man:
            alert, thing = True, None

            @staticmethod
            def eye():
                return p[0], p[1], z + 160.0
        return not self.them.sees(Man, self.world.player.position)

    def _lead(self, group: Group, dt: float, x: float, y: float) -> None:
        """Whoever is new runs to where the player is said to be, or to the middle. READ: they hear it for 5 seconds."""
        things, dead = self.world.things, self.combat.dead
        group.since += dt
        near = math.dist(group.middle[:2], (x, y))
        for number in list(group.men):
            if number not in things or number in dead:
                group.men.remove(number)
                continue
            mind = self.them.minds.get(number)
            if mind is None or number in group.sent:
                continue
            group.sent.add(number)
            mind.home = group.post()
            hears = near <= group.near and self.world.health.current > 0
            self._sends(mind, "search" if hears else "home", self.combat.feet() if hears else None)
        if not group.men or (near > LEFT and getattr(group, "own", False)):
            for number in group.men:
                self.world.remove_thing(number)
            self.groups.remove(group)
        elif not getattr(group, "own", False) and group.since > 10.0:
            self.groups.remove(group)                    # the camp looks after them

    def _sends(self, mind, phase: str, there) -> None:
        """As outpost_defence.OutpostDefence._goes: bandit_fight.py's own running."""
        if not mind.alert:
            mind.there = there or (*mind.home, mind.thing.place[2])
            self.them.rouse(mind, "was sent")
        mind.phase, mind.until, mind.noticed = phase, 0.0, 0.0
        mind.goal_since = mind.close_since = mind.steers = None
        if there is not None:
            mind.there, mind.seen_at = there, self.world.clock

    # -- hideouts --
    def _hideouts(self, dt: float, x: float, y: float) -> None:
        from . import outlanders
        from .townsfolk import layouts
        folk = getattr(self.world, "townsfolk", None)
        for place in folk.outposts.places if folk is not None else ():
            far = math.dist(place.at[:2], (x, y))
            if far > SLEEPS:
                if place.key in self.visits and self.visits[place.key].cools <= 0:
                    del self.visits[place.key]           # the next visit is a new one
                elif place.key in self.visits:
                    self.visits[place.key].cools -= dt
                continue
            size = (layouts().get(place.kind) or {}).get("size")
            if place.what == "outpost" or place.source != "read" or size not in EVENTS:
                continue
            visit = self.visits.setdefault(place.key, Visit())
            tier = outlanders.tier(place) or 1
            guards = [p for p in folk.posts.get(place.key, ()) if p.what == "guard"]
            if visit.event is None:
                visit.inside = visit.inside + dt if far <= POI[size] else 0.0
                if visit.inside >= AWAKE and guards:
                    visit.event = self._choose(size, tier)
                    visit.wait = self.rng.uniform(*BEFORE)
                    if visit.event:
                        log.info("[CAMPS] %s: an ambush, %d men in %d wave(s)", place.name, *visit.event)
                continue
            if not visit.event:
                continue
            count, waves = visit.event
            alive = sum(p.number is not None for p in guards) + sum(len(g.men) for g in self.groups if getattr(g, "key", None) == place.key)
            if far > POI[size] + 3_000.0 or alive >= max(6, 0.6 * count) or self.world.health.current <= 0:
                continue                                 # READ: he is here, and most of who was here is dead
            visit.wait -= dt
            if visit.wait > 0:
                continue
            men = self.bring(place.at, min(max(4_000.0, POI[size] + 3_000.0), 8_000.0), count, tier)
            if men:
                group = Group(place.at, POI[size] + 3_000.0, men, lambda at=place.at: self._post(at))
                group.own, group.key = True, place.key
                self.groups.append(group)
                from . import sound                      # ALTA_SOUNDS
                sound.play(self.world, WHISTLE, self.world.things[men[0]].place)
            visit.event, visit.wait = ((count, waves - 1) if waves > 1 else ()), self.rng.uniform(*BETWEEN)
            if not visit.event:
                visit.cools = self.rng.uniform(*COOLS)

    def _choose(self, size: str, tier: int) -> tuple:
        rows = [row for row in EVENTS[size] if tier >= row[1] and not (self.sure and row[2] is None and tier >= 2)]
        weights = [row[0] * (1.0 + row[4] * self.intensity(tier)) for row in rows]
        _, _, count, waves, _ = self.rng.choices(rows, weights)[0]
        return () if count is None else (self.rng.randint(*count), self.rng.randint(*waves))

    # -- the fire and the target --
    def _furnish(self, camp) -> None:
        from . import camp_scenery, loot
        self.props[camp] = made = []
        turn = math.radians(random.Random(f"{camp.middle}").uniform(-180.0, 180.0))      # as encounters.Camps._build

        def at(dx, dy):
            return camp.middle[0] + dx * math.cos(turn) - dy * math.sin(turn), camp.middle[1] + dx * math.sin(turn) + dy * math.cos(turn)

        def put(mesh, p, yaw) -> bool:
            try:
                made.append(self.world.add_thing(loot._spawn(loot.BAG_CARRIER, loot.placed(mesh), (*p, self.them.land(*p)), yaw)).number)
                return True
            except Exception as ex:  # noqa: BLE001 - no room: the camp has none
                log.info("[CAMPS] %s without its fire or target: %s", camp.name, ex)
                return False
        if camp.name in WITH_FIRE:
            dx, dy = WITH_FIRE[camp.name]
            if camp_scenery.wanted():
                self.fires[camp] = at(dx, dy)            # it burns there already
            else:                                        # the camp's one chest may stand in the middle: the fire beside it
                p = at(dx - 200.0, dy) if camp.chest is not None else at(dx, dy)
                if self.them.land.usable(*p) and put(FIRE, p, 0.0):
                    self.fires[camp] = p
        elif camp.name == "target practice":
            for k in range(12):
                a = turn + math.tau * k / 12
                p = camp.middle[0] + 1_200.0 * math.cos(a), camp.middle[1] + 1_200.0 * math.sin(a)
                stand = p[0] - RANGE * math.cos(a), p[1] - RANGE * math.sin(a)
                level = self.them.land(*stand)
                if self._roomy(p) and self._roomy(stand) and abs(self.them.land(*p) - level) < 100.0 \
                        and put(TARGET, p, math.degrees(a) + 180.0):
                    self.targets[camp] = (*p, math.degrees(a))
                    break

    def _leisure(self, mind, walk, frame: int, now: float) -> None:
        number = mind.thing.number
        camp = next((c for c in self.camps.stand if number in c.men), None) if self.camps is not None else None
        if camp is None or now < self.seats.get(number, 0.0):
            return
        self.seats[number] = now + self.rng.uniform(*AGAIN)
        at_it = [getattr(getattr(self.them.minds[n].thing.entity.stance, "stroll", None), "kind", "") for n in camp.men if n in self.them.minds and n != number]
        if camp in self.fires and at_it.count("fire") < SEATS:
            fire = self.fires[camp]
            a = routes.toward(fire, mind.thing.place) + self.rng.uniform(-70.0, 70.0)
            r = self.rng.uniform(*ROUND_FIRE)
            goal = fire[0] + r * math.cos(math.radians(a)), fire[1] + r * math.sin(math.radians(a))
            self._goes(mind, walk, frame, "fire", self._stands_at(mind, goal, fire, self.rng.uniform(*WARMS), None))
        elif camp in self.targets:
            x, y, yaw = self.targets[camp]
            c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
            if mind.gun == "pistol" and "marksman" not in at_it:
                aim = bandit_moves.moves_of("pistol")["aim"]
                self.shooter[number] = [mind.magazine, math.inf]
                self._goes(mind, walk, frame, "marksman", self._stands_at(mind, (x - RANGE * c, y - RANGE * s), (x, y), self.rng.uniform(*WARMS), aim))
            elif "marksman" in at_it and at_it.count("watches") < 2:
                back, right = WATCHES[0] + 150.0 * at_it.count("watches"), WATCHES[1]
                self._goes(mind, walk, frame, "watches", self._stands_at(mind, (x - back * c - right * s, y - back * s + right * c),
                                                                         (x - RANGE * c, y - RANGE * s), self.rng.uniform(*WARMS), None))

    def _stands_at(self, mind, goal, look, seconds: float, clip):
        state = {"n": 0}

        def plan(errand, start, here, yaw):
            state["n"] += 1
            if state["n"] == 1 and math.dist(here, goal) > 150.0:
                way, *_ = yield from routes.finding(start, errand.moves, here, yaw, [goal], errand.around(), errand.ground, errand.size)
                return way if way is None or not way.cut else None                # not into the middle of nowhere for a fire
            if state["n"] <= 2:
                state["n"] = 2
                errand.there = start                     # from here on he is where he wanted to be
                return routes.Stand(start, seconds, clip or errand.moves["idle"], here, yaw, routes.toward(here, look))
            return None
        return plan

    def _practice(self, mind, walk, frame: int, now: float) -> None:
        """A shot at the target every 1 to 3 s; nobody is hit by it, and he stops while the player is in the line."""
        row, there = self.shooter.get(mind.thing.number), getattr(walk, "there", None)
        gun = getattr(mind.thing.entity, "gunfire", None)
        if row is None or there is None or walk.done or gun is None:
            return
        if row[1] == math.inf:
            row[1] = now + 2.5
        me = self.world.player.position
        if now < row[1] or row[0] <= 0 or walk._seconds(frame) > walk.steps[-1].start + walk.steps[-1].seconds - 0.5:
            return
        off = abs(apart(routes.toward(mind.thing.place, me), mind.yaw))
        if math.dist(me[:2], mind.thing.place[:2]) < 2 * RANGE and off < 20.0:
            row[1] = now + 1.0
            return
        gun.fire(frame, row[0], mind.magazine, now - mind.fired_at)
        mind.fired_at = now
        row[0], row[1] = row[0] - 1, now + self.rng.uniform(*SHOOTS)

    # -- saved --
    def dump(self) -> dict:
        return {"left": round(self.quiet, 1)}

    def load(self, saved) -> None:
        try:
            self.quiet = min(QUIET[1], max(0.0, float(saved["left"])))
        except (TypeError, KeyError, ValueError):
            pass


class Route:
    def __init__(self, points, round_: bool, begin: int, rng) -> None:
        self.points, self.round, self.next, self.way, self.rng = list(points), round_, begin, 1, rng
        self.failed = 0
        self.shut: dict = {}                             # number of a point that no way led to -> when it is tried again

    def _goals(self, here, now: float) -> tuple:
        """(the numbers of the points of the next leg, the number after them, he is at the end)"""
        long, n, at, goals = self.rng.uniform(*LEG) * SPEED, self.next, here, []
        for _ in range(2 * len(self.points)):
            if long <= 0:
                break
            if not 0 <= n < len(self.points):
                if not self.round:
                    return goals, n, True
                n %= len(self.points)
            if self.shut.get(n, 0.0) <= now and (goals or math.dist(here, self.points[n]) > FROM_POST[0]):       # nearer he is there already
                goals.append(n)
                long, at = long - math.dist(at, self.points[n]), self.points[n]
            n += self.way
        return goals, n, False

    def plan(self, life, mind):
        state = {"pause": 0.0, "turned": False}

        def plan(errand, start, here, yaw):
            if state["pause"]:
                seconds, state["pause"] = state["pause"], 0.0
                return routes.Stand(start, seconds, errand.moves["idle"], here, yaw)
            now, ahead = life.world.clock, self.way
            goals, after, end = self._goals(here, now)
            if end and not goals:                        # he stands at the end already
                self.way, self.next = -ahead, (len(self.points) - 1 if ahead > 0 else 0)
                ahead = self.way
                goals, after, end = self._goals(here, now)
            way, lost, corner = yield from routes.finding(start, errand.moves, here, yaw, [self.points[n] for n in goals], errand.around(),
                                                          errand.ground, errand.size)
            self.shut.update((n, now + AGAIN_THERE) for n in goals if self.points[n] in lost)
            goals = [n for n in goals if self.points[n] not in lost]
            if way is None and corner is not None and not state["turned"]:       # no room for a bend where he stands: he turns first, then he goes
                turn = apart(routes.toward(here, corner), yaw)
                if abs(turn) > 30.0:
                    state["turned"] = True
                    return routes.Stand(start, abs(turn) / patrol.TURNS, errand.moves["idle"], here, yaw, routes.toward(here, corner))
            state["turned"] = False
            left = None
            if way is not None:                          # it may be cut short, or too long round the houses: he stops on the way
                way.no_longer_than(LEG[1])
                left = next((n for n in goals if all(math.dist(at, self.points[n]) > FROM_POST[0] for at, _ in way.points())), None)
            if left is not None:                         # and goes on from there
                end, self.next = False, left
            else:
                if end:                                  # READ: at the end he waits and goes back
                    self.way, after = -ahead, (len(self.points) - 2 if ahead > 0 else 1)
                self.next = after
            if way is None:
                nowhere = len(self.points) - sum(until > now for until in self.shut.values()) < 2        # all that is left is where he stands
                self.failed += 1
                if self.failed > 1 or nowhere:           # no way from here just now: he walks about as the others do (it was 5 times 5 to 7 s of
                    self.failed = 0                      # standing, and then a minute)
                    life.no_route[mind.thing.number] = now + (AGAIN_THERE if nowhere else 20.0)
                    return None
                return routes.Stand(start, self.rng.uniform(*TURNS_AFTER), errand.moves["idle"], here, yaw)
            self.failed = 0
            state["pause"] = 0.0 if way.cut else \
                self.rng.uniform(*TURNS_AFTER) if end else self.rng.uniform(*PAUSE) + LOOKS + self.rng.uniform(*PAUSE)
            return way
        return plan


# --- joining ----------------------------------------------------------------------------
def hang(fighters, rng=None) -> CampLife | None:
    """HOOK combat.from_env, when the bandits are there. None without the switch or without men that move."""
    if not words() or fighters is None:
        return None
    if not hasattr(fighters, "_home_now") or fighters.land is None or not fighters.walks:
        log.warning("[CAMPS] %s needs ALTA_BANDITS_FIGHT=1 and ALTA_BANDITS_WALK=1: nothing of it", SWITCH)
        return None
    life = fighters.camp_life = CampLife(fighters, rng)
    life.hang()
    log.info("[CAMPS] at the camps: %s", ", ".join(sorted(life.words)))
    return life


def join(server, parts) -> None:
    """HOOK progression.from_env, at every join: the quiet time after a death is the character's. Never raises."""
    try:
        life = getattr(getattr(getattr(server, "combat", None), "bandits", None), "camp_life", None)
        if life is not None and "poi" in life.words:
            parts.add(PART, life.dump, life.load)
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[CAMPS] the quiet time is not saved: %s: %s", type(ex).__name__, ex)
