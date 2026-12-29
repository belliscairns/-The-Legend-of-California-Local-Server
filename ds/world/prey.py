"""Animals that run from the player (ALTA_ANIMAL_FLEE=1). Off by default.

A deer that grazes looks out for the player and listens. When it notices them it stops, turns to them, lifts its head and looks.
Then it gallops off, and its herd runs with it. Far enough away it stands and looks back, and half a minute
after it noticed them last it grazes again, there. The game does nothing of this by itself: in the original the server worked it
out as well, and the game drew what it was told.

Marks: READ = from the scripts and settings of the game's own files (project-status/swarm-findings/living-world-design-2026-12-22,
agent 12); OURS = chosen here. Not done: other creatures and people as a danger, trees and walls that hide the player, the cries,
and the big ones that turn on you instead (bison, bull elk, bighorn): those take no notice.

    combat.py  tells it about shots and hits (Combat.on_alarm); without ALTA_COMBAT it works by sight and steps alone
    animals.py knows how an animal turns, looks, runs and stops (Animal.look, plan_run, run, graze)
"""
from __future__ import annotations

import logging
import math
import os
import random
from collections import deque

from . import animals
from .. import switches

log = logging.getLogger("ds.prey")

LOOK = 0.25                               # seconds between two looks (READ for one that is on its guard; the calm ones too, OURS)
# How far it sees, how far to the sides straight ahead and at the edge (degrees), seconds until it is sure, how much slower at the
# edge. READ: STUI_AISightSettings_Skittish, first when it is calm, then when it is on its guard.
CALM_EYE, KEEN_EYE = (4_000.0, 15.0, 45.0, 1.0, 0.25), (7_000.0, 20.0, 75.0, 0.25, 0.5)
AHEAD_CALM = 3 / 5                        # READ: calm it sees what is straight ahead only so far, the edge the whole way
LOSE = 500.0                              # READ: so much farther than it can see is somebody lost whom it knows
FADE = ((0.0, 1.0), (0.2, 1.0), (0.4, 0.9), (1.0, 0.25))        # READ, C_IdleSightFalloff: share of the range -> how fast it notices
EYE_BACK, EYE_HIGH = 200.0, 150.0         # READ: its sight begins so far behind its eyes; how high the eye is
HEARS, SURE = 3_000.0, 0.75               # READ: how far, and how loud a noise has to be to be noticed at once
FADES_AWAY = 0.1                          # READ: what it has half noticed, less each second
STEPS = {"creeps": (300.0, 0.2), "walks": (700.0, 0.5), "sprints": (1_200.0, 1.0), "rides": (2_000.0, 4.0)}
#                                           READ, DR_Footsteps: heard so far, so loud. Creeping and sprinting go by the keys, as in the game
STANDS, CREEPS, WALKS, RIDES = 60.0, 320.0, 700.0, 1_100.0      # OURS: speeds; a walk is 600 (MEASURED). The middle two only without keys
SHOT = 3_000.0, 5.0                       # READ: how far a shot frightens, how loud it is
STARTLE = 1_500.0                         # READ: who comes nearer than that is not looked at for long
NEAR_SEEN, NEAR_HEARD = (0.5, 1.0), (2.0, 5.0)                  # READ: seconds before it runs from somebody so near
REACT = 0.1, 0.3                          # READ: seconds between deciding and running
REMEMBER, REMEMBER_NOISE = 30.0, 5.0      # READ: seconds until somebody is forgotten, and a noise that nothing came of
HERD = 4_000.0                            # OURS: so far the others of its herd see that it is frightened
SAFE, RUNS_LEAST = 9_000.0, 4_000.0       # OURS: how far away it wants to be, how far it runs at least
AGAIN, MOVED = 3.0, 1_000.0               # READ, OURS: it chooses a new way after that long, when the player has moved so far
WOUNDED = 0.75                            # READ, DCR_AIAgent_Quadruped_Prey: with this share of its health or less it only trots
WITH_IT = 75.0                            # OURS: degrees; a herd runs one way, unless that leads one of them towards the player
LEGS, SIDES = (2_500.0, 1_200.0, 500.0), (0, 25, -25, 50, -50, 75, -75, 100, -100, 125, -125)      # OURS: ways that are tried
LEAN = 15.0                               # OURS: degrees; so far a herd fans out
WIDE, BODY = 60.0, 150.0                  # OURS: room it wants beside its way, and around the end of it
# How long it stares before it runs, and what noise it runs from at once, by the game's folder. READ: AlertSeenTimeToSpook,
# AlertLoudnessToSpook. Who is not here does not run.
NATURES = {"Deer": (1.5, 1.25), "Antelope": (1.5, 1.25), "Elk": (2.0, 1.5), "Fox": (2.0, 1.5), "Rabbit": (2.0, 1.5), "Raccoon": (3.0, 2.0)}


def enabled() -> bool:
    return switches.on("ALTA_ANIMAL_FLEE")


def nature_of(creature: dict | None) -> tuple | None:
    """(seconds it stares, loudness it runs from) of a kind that runs from people, else None. A bull elk stands and fights."""
    if not creature or not animals.is_prey(creature) or "Bull" in creature["dcr"]:
        return None
    return NATURES.get(creature["dcr"].split("/")[-2])


def fade(share: float) -> float:
    for (a, va), (b, vb) in zip(FADE, FADE[1:]):
        if share <= b:
            return va + (vb - va) * (share - a) / (b - a)
    return 0.0


def apart(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


def towards(a, b) -> float:
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))


def in_view(place, yaw: float, there, calm: bool, eyes=(CALM_EYE, KEEN_EYE)) -> float:
    """0: it does not see him. Else how fast it notices him; 1 = within the eye's time."""
    far, ahead, aside, _, edge = eyes[0 if calm else 1]
    d = math.dist(place[:2], there[:2])
    if d > far + (0.0 if calm else LOSE):
        return 0.0
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    off = apart(towards((place[0] - EYE_BACK * c, place[1] - EYE_BACK * s), there), yaw)
    if off <= ahead and (not calm or d <= far * AHEAD_CALM):
        return fade(d / (far * AHEAD_CALM)) if calm else 1.0
    return edge * (fade(d / far) if calm else 1.0) if off <= aside else 0.0


def hidden(ground, a, b) -> bool:
    """Is there ground higher than the line between the two eyes? Looked at every 4 metres."""
    n = math.ceil(math.dist(a[:2], b[:2]) / 400.0)
    return any(ground(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) > a[2] + (b[2] - a[2]) * k / n + EYE_HIGH
               for k in range(1, n))


class Mind:
    """What one animal knows of the player. It stays with the animal (Animal.mind) while nobody looks at it."""
    eyes, ears = (CALM_EYE, KEEN_EYE), (HEARS, SURE)

    def __init__(self, now: float, rng: random.Random) -> None:
        self.phase = "calm"                       # calm -> alert -> flee -> recover -> calm
        self.at: float | None = None              # when it noticed them last; None: it knows of nobody
        self.since = self.loud = 0.0
        self.how = ""                             # "seen", "heard", "hurt" or "told" by another
        self.there = (0.0, 0.0)                   # where they were then
        self.hint, self.looked = 0.0, now         # half noticed: 1 is enough
        self.sees = False
        self.bolt: float | None = None            # when it will run
        self.chosen, self.way, self.scare, self.goal = -math.inf, 0.0, (0.0, 0.0), 0.0
        self.hurt = False                         # it cannot gallop any more
        self.react, self.lean = rng.uniform(*REACT), rng.uniform(-LEAN, LEAN)
        self.near_seen, self.near_heard = rng.uniform(*NEAR_SEEN), rng.uniform(*NEAR_HEARD)

    def learn(self, how: str, there, now: float, loud: float = 0.0) -> None:
        if self.at is None:
            self.since, self.how, self.loud = now, how, 0.0
        self.at, self.there = max(now, self.at or 0.0), (there[0], there[1])
        if how == "hurt" or how == "seen" and self.how != "hurt":
            if self.how not in ("seen", "hurt"):
                self.since = now                  # it only heard them until now: from here on it stares
            self.how = how
        self.loud = max(self.loud, loud)

    def forget(self) -> None:
        self.at, self.how, self.loud, self.hint, self.bolt, self.sees = None, "", 0.0, 0.0, None, False


class Prey:
    """All animals of one game that run from the player. predators.py: those that turn on him, with the same senses."""
    TAG = "[PREY]"
    birds = None                                               # birds.Shy
    nature_of = staticmethod(lambda creature: nature_of(creature))

    def _mind(self, mover, nature, now: float) -> Mind:
        return Mind(now, self.rng)

    def __init__(self, world, combat=None, rng: random.Random | None = None) -> None:
        self.world, self.combat, self.rng = world, combat, rng or random.Random()
        self.flights = 0
        self._noises: list = []                   # [(place, how far it is heard, how loud)] since the last look
        self._hits: set[int] = set()
        self._track: deque = deque(maxlen=3)      # (which report, place, when) of the player: the last half second
        self._faults: set = set()
        if combat is not None:
            combat.on_alarm(self._alarm)
        from . import animal_ways
        self.ways = animal_ways.join(world, combat)            # ALTA_ANIMAL_WAYS; None without it
        world.at(world.clock, self._tick)

    def joined(self) -> None:
        """A kept world (ALTA_WORLD_START): the next game is in. What was heard of the one before is not heard of this one.
        Never called without the switch."""
        self._noises, self._hits = [], set()
        self._track.clear()
        if self.birds:
            self.birds.joined()

    def _alarm(self, kind: str, place, number) -> None:
        if kind == "shot":
            self._noises.append((place, *SHOT))
        elif kind == "hit":
            self._hits.add(number)

    def _tick(self) -> None:
        self.world.at(self.world.clock + LOOK, self._tick)
        try:
            self.step()
        except Exception as ex:  # noqa: BLE001 - written down once; the animals go on grazing
            self._fault(ex)

    def _fault(self, ex: Exception) -> None:
        if repr(ex) not in self._faults and len(self._faults) < 20:
            self._faults.add(repr(ex))
            log.error("%s a look could not be worked out: %s: %s", self.TAG, type(ex).__name__, ex)

    def step(self) -> None:
        from . import lineup
        world, now = self.world, self.world.clock
        if world.player is None or not world.reports or animals.own_time.since is not None:        # /freezeai
            self._noises = []                                  # what they do not hear now they do not hear later either
            return
        him = self.combat.feet() if self.combat else world.player.position
        self._steps_heard(him, now)
        noises, hits, self._noises, self._hits = self._noises, self._hits, [], set()
        gone = world.health.current <= 0 or getattr(world.health, "down", False)      # who lies on the ground frightens nobody
        gone = gone or world.health.injury.unseen()            # just woke up after dying: 10 s (death.py)
        self.him, self.gone, self._hurt = him, gone, hits
        if self.ways:
            self.ways.look(now)
        frame, those = max(1, world.producer.frame_index + 1) + getattr(world, "frames_ahead", 0), []
        for number, thing in list(world.things.items()):
            mover = getattr(thing.entity, "animal", None)
            nature = self.nature_of(mover.creature) if mover else None
            if nature is None or mover.dead or lineup.still(thing):      # /test animals: they notice nobody and go nowhere
                continue
            if getattr(mover, "calm", False):                  # trial_area.py: it stays at its stand until it is hit
                if number not in hits:
                    continue
                mover.calm = False
            if mover.mind is None:
                mover.mind = self._mind(mover, nature, now)
            place, yaw = mover.at(frame)[:2]
            those.append((thing, mover, mover.mind, nature, place, yaw))
            if not gone:
                self._notice(mover, mover.mind, place, yaw, him, noises, number in hits, now)
        if self.ways:
            self.ways.fear(self, those, now)
        first_hand = [one for one in those if one[2].at is not None and one[2].how != "told"]
        for one in those:                                      # what one has seen those near it know a moment later
            for other in first_hand:
                mind, theirs = one[2], other[2]
                if (theirs is not mind and now - theirs.since >= LOOK and (mind.at is None or mind.at < theirs.at)
                        and self._mates(one, other)):
                    mind.learn("told", theirs.there, theirs.at)
        for one in those:
            try:
                self._live(one, those, frame, now)
            except Exception as ex:  # noqa: BLE001 - the others live on
                self._fault(ex)

    @staticmethod
    def _mates(one, other) -> bool:
        """Of one herd, and near enough. Those of ALTA_SPAWNS have no herd: of one kind is enough."""
        return (one[1].herd is other[1].herd and one[1].creature["dcr"].split("/")[-2] == other[1].creature["dcr"].split("/")[-2]
                and math.dist(one[4][:2], other[4][:2]) <= HERD)

    # -- noticing --
    def _steps_heard(self, him, now: float) -> None:
        """How the player goes, and how far that is heard."""
        how = self._gait(now)
        if how:
            from . import meals                                # ALTA_MEALS=quiet
            reach, loud = meals.steps(self.world, STEPS[how])
            self._noises.append((him, reach, loud * self.ways.heard if self.ways else loud))

    def _gait(self, now: float) -> str:
        """"creeps", "walks", "sprints", "rides", or "" while they stand. The speed is reckoned over the last two times between
        reports of their place and with the time of the reports: one alone is up to a third wrong."""
        world, track = self.world, self._track
        if not track or track[-1][0] != world.reports:
            if track and math.dist(world.player.position[:2], track[-1][1][:2]) >= 2_000.0:
                track.clear()                                  # they were put there
            track.append((world.reports, world.player.position, world.reported_at))
        took = track[-1][2] - track[0][2]
        if took <= 0 or now - track[-1][2] > 1.5:
            return ""
        speed = sum(math.dist(a[1][:2], b[1][:2]) for a, b in zip(track, list(track)[1:])) / took
        if speed <= STANDS or speed > RIDES:
            return "rides" if speed > RIDES else ""
        anim = getattr(self.combat, "anim", None)
        if anim is None:
            return "creeps" if speed <= CREEPS else "walks" if speed <= WALKS else "sprints"
        return "creeps" if anim.movement == "Crouch" else "sprints" if anim.sprinting else "walks"

    def _notice(self, mover, mind: Mind, place, yaw: float, him, noises, hit: bool, now: float) -> None:
        if self.ways and self.ways.ignores(mover.creature, mind, hit, now):
            mind.looked, mind.hint, mind.sees = now, 0.0, False
            return
        calm, dt = mind.at is None, now - mind.looked
        mind.looked = now
        if dt > 4 * LOOK:                                      # nobody looked at it for a while
            dt, mind.sees = LOOK, False
        mind.hint = max(0.0, mind.hint - FADES_AWAY * dt)
        if hit:
            mind.learn("hurt", him, now, math.inf)
        speed = in_view(place, yaw, him, calm, mind.eyes)
        if speed and hidden(mover.ground, place, him):
            speed = 0.0
        if self.ways and speed:                                # what the player wears: all of it slower, the fading too
            speed, mind.hint = speed * self.ways.seen, mind.hint + FADES_AWAY * dt * (1.0 - self.ways.seen)
        if speed and mind.sees:                                # the first look counts for nothing: who knows how long they were there
            mind.hint += dt * speed / mind.eyes[0 if calm else 1][3]
        mind.sees = speed > 0
        if speed and (not calm or mind.hint >= 1.0):
            mind.learn("seen", him, now)
        for there, reach, loud in noises:
            d = math.dist(place[:2], there[:2])
            if d > min(reach, mind.ears[0]):
                continue
            loud *= fade(d / mind.ears[0]) if calm else 1.0
            mind.hint += loud * LOOK / mind.ears[1]
            if not calm or loud >= mind.ears[1] or mind.hint >= 1.0:
                mind.learn("heard", there, now, loud)

    # -- what it does --
    def _live(self, one, those, frame: int, now: float) -> None:
        thing, mover, mind, nature, place, yaw = one
        if mind.at is not None and now - mind.at > (REMEMBER_NOISE if mind.phase == "alert" and mind.how == "heard" else REMEMBER):
            mind.forget()
        full = float(mover.creature.get("health") or 100.0)
        limps = self.ways.limps_at(mover.creature, WOUNDED) if self.ways else WOUNDED
        hurt = thing.health is not None and thing.health <= limps * full
        if self.ways:
            self.ways.cries(thing, hurt and mind.phase == "flee", now)
        if not mover.can_act(frame) or self.ways and self.ways.more and self.ways.more.burns(thing.number):
            return
        if mind.phase == "calm":
            if mind.at is None:
                return
            mind.phase, mind.bolt = "alert", None
            mover.look(frame, towards(place, mind.there))
            log.info("[PREY] %s (entity %d) has noticed you (%s) at %.0f m", mover.creature.get("name") or thing.key, thing.number,
                     mind.how, math.dist(place[:2], mind.there) / 100)
        if mind.phase == "alert":
            if mind.at is None:
                mind.phase = "calm"
                mover.graze(frame)
                return
            running = any(o[2].phase == "flee" and self._mates(one, o) for o in those if o is not one)
            if mind.bolt is None and (running or self._bolts(mind, nature, math.dist(place[:2], mind.there), now)):
                mind.bolt = now + mind.react
            if mind.bolt is not None and now >= mind.bolt:
                self._flee(one, those, frame, now, hurt)
            else:
                self._face(mover, mind, place, yaw, frame)
        elif mind.phase == "flee":
            near, moved = math.dist(place[:2], mind.there), math.dist(mind.there, mind.scare)
            if hurt and not mind.hurt or (now - mind.chosen >= AGAIN and mind.at is not None and mind.at > mind.chosen
                                          and near < SAFE / 2 and moved > MOVED):
                self._flee(one, those, frame, now, hurt)
            elif mover.own_seconds(frame) + LOOK >= mover.run_ends:
                mind.phase = "recover"
                mover.look(frame, towards(place, mind.there), REMEMBER + 10.0)
            elif 0.0 < mover.run_left(frame) <= 2 * LOOK and math.dist(place[:2], mind.scare) < mind.goal:
                self._leg(mover, mind, place, frame)           # not far enough yet: on without a stop, where there is a way
        elif mind.phase == "recover":
            if mind.at is None:
                mind.phase = "calm"
                mover.graze(frame)
            elif mind.at > mind.chosen and now - mind.chosen >= AGAIN and now - mind.at <= 2 * LOOK \
                    and (mind.how == "hurt" or math.dist(place[:2], mind.there) < SAFE):
                self._flee(one, those, frame, now, hurt)
            else:
                self._face(mover, mind, place, yaw, frame)

    @staticmethod
    def _bolts(mind: Mind, nature: tuple, far: float, now: float) -> bool:
        stare, loud = nature
        return (mind.how == "hurt" or mind.loud > loud
                or mind.how == "seen" and mind.at - mind.since >= (mind.near_seen if far <= STARTLE else stare)
                or mind.how == "heard" and far <= STARTLE and now - mind.since >= mind.near_heard)

    @staticmethod
    def _face(mover, mind: Mind, place, yaw: float, frame: int) -> None:
        """It keeps its eyes on them."""
        to = towards(place, mind.there)
        if apart(to, yaw) > 30.0 and mover.now(frame).clip is (mover.gait.get("alert") or mover.gait.get("idle")):
            mover.look(frame, to)

    def _flee(self, one, those, frame: int, now: float, hurt: bool) -> None:
        thing, mover, mind, _, place, _ = one
        away = towards(mind.there, place)
        others = [o[2] for o in those if o is not one and o[2].phase == "flee" and self._mates(one, o)]
        first = min(others, key=lambda m: m.chosen, default=None)
        mind.way = first.way if first and apart(first.way, away) <= WITH_IT else away
        near = math.dist(place[:2], mind.there)
        mind.scare, mind.goal = mind.there, near + max(SAFE - near, RUNS_LEAST)
        began, mind.hurt, mind.chosen, mind.bolt = mind.phase != "flee", hurt, now, None
        if self._leg(mover, mind, place, frame):
            mind.phase = "flee"
            self.flights += began
            if began:
                from . import sound                            # ALTA_SOUNDS
                sound.cry(self.world, thing, "FleeScream")
                log.info("[PREY] %s (entity %d) runs%s, you are %.0f m away", mover.creature.get("name") or thing.key, thing.number,
                         " as well as it can" if hurt else "", near / 100)
        elif mind.phase != "flee":                             # no way out: it stands and looks, and tries again
            if mind.phase != "recover":
                mover.look(frame, towards(place, mind.there))
            mind.phase = "recover"

    def _leg(self, mover, mind: Mind, place, frame: int) -> bool:
        """The next piece of its run: every one ends farther from the player than it began, and none passes close to them."""
        near = math.dist(place[:2], mind.scare)
        ways = [mind.way] + ([towards(mind.scare, place)] if apart(mind.way, towards(mind.scare, place)) > 20.0 else [])
        for way in ways:
            for far in LEGS:
                for side in SIDES:
                    to = way + mind.lean + side
                    steps = self.ways.limp(mover, mind.hurt, frame, to, far) if self.ways else None
                    steps = steps or mover.plan_run(frame, to, far, mind.hurt)
                    if not steps:
                        return False
                    points = animals.points_of(steps)
                    if (math.dist(points[-1], mind.scare) > near + 0.3 * far
                            and min(math.dist(p, mind.scare) for p in points) > min(0.6 * near, near - 100.0)
                            and self._can_go(mover.ground, points) and (not self.ways or self.ways.clear(points))):
                        mover.run(frame, steps)
                        return True
        return False

    @staticmethod
    def _can_go(ground, points) -> bool:
        """Dry and not too steep all the way, with room beside it and at its end."""
        for (x, y), (x2, y2) in zip(points, points[1:]):
            d = math.dist((x, y), (x2, y2)) or 1.0
            across = -(y2 - y) / d * WIDE, (x2 - x) / d * WIDE
            if any(ground.distance(x2 + across[0] * k, y2 + across[1] * k) == math.inf for k in (0, 1, -1)):
                return False
        x, y = points[-1]
        return all(ground.distance(x + BODY * math.cos(a), y + BODY * math.sin(a)) < math.inf for a in (0.0, 1.57, 3.14, 4.71))


def from_env(world, combat=None) -> Prey | None:
    """The shy animals of this join; None without ALTA_ANIMAL_FLEE."""
    if not enabled() or animals.way() != "wander":
        return None
    prey = Prey(world, combat)
    from . import birds                                        # ALTA_SMALL_GAME: birds that fly away
    prey.birds = birds.from_env(world, combat)
    log.info("[PREY] deer and their like run from you")
    return prey
