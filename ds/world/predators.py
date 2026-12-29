"""Animals that attack the player (ALTA_ANIMAL_ATTACK=1). Off by default.

Wolves, coyotes, bobcats, cougars, jaguars and boars come for the player as soon as they are sure of them; a bear warns for a moment first. A
bison, a bighorn and a bull elk do not hunt: they stand and warn whoever comes near, and charge who stays. All of them have the senses
of prey.py, with their own ranges. The strike is the game's own clip, and the damage lands when its jaws, paw or horns do.

    calm -> threat -> chase -> strike -> hold -> chase ...        hunters
    calm -> warn -> chase -> strike -> hold -> chase ...          bear, bison, bighorn, bull elk
    any -> search (out of sight) -> return -> calm                forgotten, too far from where it began, no way there, or the player is down

Marks: READ = from the scripts and settings of the game's own files (project-status/swarm-findings/game-side-2026-12-22/
03-animal-behaviour.md; clips, hit times and damage: data/animal_strikes.json); OURS = chosen here. Not done: creeping up, other animals
and bandits as their prey, the horse under a rider, being thrown over by a ram, poison, bites that go on bleeding.

A hit that makes the animal jerk before its strike has landed stops that strike (READ: "a creature can be stunned out of the behavior
before the damage takes place")."""
from __future__ import annotations

import logging
import math
import os
from typing import NamedTuple

from . import animals, game_numbers
from .prey import LOOK, REMEMBER, STARTLE, Mind, Prey, apart, hidden, towards
from .. import switches

log = logging.getLogger("ds.predators")

AGGRO, STARTLED = 2.0, 0.5                # READ: seconds from being sure of somebody to setting off; when they are near already, or shot at it
RING_WAITS, TOO_NEAR = 2.0, 700.0         # READ: seconds before the ring of a warning grows; nearer than that it charges at once
LANDS = 0.25                              # READ: seconds between the touch and the damage
OFFSET, HIM = 100.0, 35.0                 # READ: a strike is measured from a point so far ahead of it; OURS: how thick the player is
STEPS_UP = 200.0                          # OURS: who stands so much higher or lower cannot be reached
AIMS_ANEW, SEEN = 0.5, 0.6                # OURS: seconds between two new ways while it chases; how long ago it has to have seen him to strike
GIVE_UP = 3.0                             # READ: seconds without a way to him
LEASH, LEASH_BACK, LEASH_REST = 10_000.0, 8_000.0, 1_500.0      # READ: how far it follows from where it began, a hit moves that; near enough to be home
AT_ONCE = 0.1                             # READ: one strike in ten is followed by the next without a pause
SIDEWAYS = 45.0                           # READ, NoOrientHalfAngle: farther round than that it has to turn first
STRETCH = 1.5                             # OURS: so much farther than its clip goes a strike may carry it
LEAD = 200.0                              # OURS: so far ahead of one who runs it aims at most
SIDES = (0, 30, -30, 60, -60, 90, -90)    # OURS: ways round something

EYES = (4_000.0, 20.0, 75.0, 1.0, 0.25), (7_000.0, 20.0, 75.0, 0.25, 0.5)       # READ, the sight of the predators: calm, then after somebody
BIG, LAZY = ((2_500.0, *EYES[0][1:]), (4_000.0, *EYES[1][1:])), ((1_750.0, *EYES[0][1:]), (4_000.0, *EYES[1][1:]))


class Nature(NamedTuple):
    ring: tuple | None                    # a warning: (from how far, to how far, in how many seconds) it charges who is inside; None: it hunts
    run_in: float                         # it strikes out of a run from here on
    spot: float                           # and from the spot from here on
    far: tuple                            # the strike out of a run: (reach, how wide in degrees)
    near: tuple                           # the one from the spot
    stops: float                          # OURS: so far in front of him a strike ends
    hold: tuple                           # seconds between two strikes
    eyes: tuple = EYES
    ears: tuple = (1_500.0, 0.5)          # how far it hears, how loud something has to be


HUNTER = Nature(None, 550.0, 450.0, (115.0, 100.0), (220.0, 120.0), 120.0, (1.5, 4.0))
# By the game's folder. READ, but `stops`; the bison's ring takes 18 seconds, the others' 25.
RAM = dict(run_in=750.0, spot=500.0, far=(400.0, 60.0), near=(350.0, 120.0), stops=170.0, hold=(1.0, 2.0))
NATURES = {**dict.fromkeys(("Wolf", "Coyote", "Bobcat", "Cougar", "Jaguar"), HUNTER),
           "Boar": HUNTER._replace(spot=350.0, near=(115.0, 100.0)),
           "Bear": Nature((2_000.0, 5_000.0, 4.0), 500.0, 350.0, (350.0, 360.0), (350.0, 360.0), 180.0, (1.25, 1.25)),
           "Bison": Nature((1_000.0, 4_000.0, 18.0), eyes=LAZY, ears=(2_000.0, 2.0), **RAM),
           "BigHornSheep": Nature((1_000.0, 4_000.0, 25.0), eyes=BIG, ears=(2_000.0, 2.0), **RAM),
           "Elk": Nature((1_000.0, 4_000.0, 25.0), eyes=BIG, ears=(2_000.0, 2.0), **RAM)}


# ALTA_GAME_NUMBERS. READ: so near it goes over from the gallop to the charge; so the calm ones of the big kinds see and hear
CHARGES = {"Bear": 1_200.0, "Boar": 550.0, "BigHornSheep": 750.0, "Elk": 750.0}
SIDE_SIGHT = 0.5                          # predator_side_sight
RAM_SIGHT, RAM_EARS = (15.0, 45.0), (2_500.0, 0.75)       # ram_senses; the bison keeps its ears


def senses_of(nature: Nature) -> tuple:
    """(eyes, ears) of this nature, with the corrected numbers that are on."""
    calm, keen = nature.eyes
    ears = nature.ears
    if nature.eyes is EYES:
        if game_numbers.on("predator_side_sight"):
            calm = (*calm[:4], SIDE_SIGHT)
    elif game_numbers.on("ram_senses"):
        calm = (calm[0], *RAM_SIGHT, *calm[3:])
        ears = RAM_EARS if nature.eyes is BIG else ears
    return (calm, keen), ears


def enabled() -> bool:
    return switches.on("ALTA_ANIMAL_ATTACK")


def nature_of(creature: dict | None) -> Nature | None:
    """How a kind that attacks people does it, else None. A cow elk has no strike of her own, so she is not one of them."""
    if not creature or animals.strikes_of(creature) is None:
        return None
    return NATURES.get(creature["dcr"].split("/")[-2])


class Fight(Mind):
    """What an animal that attacks knows and does. `phase`: see above."""

    def __init__(self, now: float, rng, nature: Nature, home) -> None:
        super().__init__(now, rng)
        self.eyes, self.ears = senses_of(nature)
        self.began = now                          # this phase
        self.until = 0.0                          # what it does now is over
        self.start = home                         # where it was when it noticed him: the leash
        self.stuck: float | None = None           # since when it has found no way
        self.aimed = -math.inf
        self.side = 0                             # which of its strikes from the spot is next


class Predators(Prey):
    """All animals of one game that attack the player."""
    TAG = "[BEAST]"
    nature_of = staticmethod(nature_of)

    def __init__(self, world, combat=None, rng=None) -> None:
        super().__init__(world, combat, rng)
        self.strikes = self.bites = 0

    def _mind(self, mover, nature, now: float) -> Fight:
        return Fight(now, self.rng, nature, mover.home)

    def _mates(self, one, other) -> bool:
        """Those of a pack tell each other however far off they are (ALTA_ANIMAL_MORE=pack, READ)."""
        more = getattr(self.ways, "more", None)
        return bool(more and more.one_pack(one[1], other[1])) or Prey._mates(one, other)

    def joined(self) -> None:
        super().joined()
        for thing in self.world.things.values():               # nobody starts a game in the middle of a fight
            mind = getattr(getattr(thing.entity, "animal", None), "mind", None)
            if isinstance(mind, Fight):
                mind.forget()

    # -- what it does --
    def _go(self, mind: Fight, phase: str, now: float, seconds: float = 0.0) -> None:
        mind.phase, mind.began, mind.until = phase, now, now + seconds

    def _live(self, one, those, frame: int, now: float) -> None:
        thing, mover, mind, nature, place, yaw = one
        clips = animals.strikes_of(mover.creature)
        if mind.at is not None and (self.gone or now - mind.at > REMEMBER):
            mind.forget()
        if not mover.can_act(frame) or self.ways and self.ways.more and self.ways.more.burns(thing.number):
            return
        phase, hurt = mind.phase, thing.number in self._hurt
        if hurt:
            mind.start = place[:2]                             # READ: a hit moves the leash, so a hunter can lead it away
        if self.ways and self.ways.live(self, one, frame, now, hurt):
            return
        phase = mind.phase
        if phase == "calm":
            if mind.at is not None:
                self._wake(one, clips, frame, now)
            return
        if phase == "return":
            self._home(one, clips, frame, now, hurt)
            return
        if phase == "strike" and now < mind.until:
            return
        if mind.at is None or math.dist(place[:2], mind.start) > LEASH:
            self._turn_back(one, frame, now)
            return
        far = math.dist(place[:2], mind.there)
        if phase == "warn":
            self._warn(one, clips, far, frame, now, hurt)
        elif phase == "threat":
            if now >= mind.until or hurt:
                self._chase(one, clips, frame, now)
            elif now - mind.began > 1.0:
                self._face(one, clips, frame)
        elif phase == "strike":
            self._go(mind, "hold", now, 0.0 if self.rng.random() < AT_ONCE and nature.ring is None else self.rng.uniform(*nature.hold))
            self._face(one, clips, frame)
        elif phase == "hold":
            if now >= mind.until:
                self._chase(one, clips, frame, now)
            else:
                self._face(one, clips, frame)
        elif phase == "search":
            if now - mind.at <= SEEN:
                self._chase(one, clips, frame, now)
        else:
            self._chase(one, clips, frame, now)

    def _wake(self, one, clips, frame: int, now: float) -> None:
        """It has noticed him."""
        thing, mover, mind, nature, place, _ = one
        far, mind.start, mind.stuck = math.dist(place[:2], mind.there), place[:2], None
        warns = nature.ring is not None and mind.how != "hurt"
        self._go(mind, "warn" if warns else "threat", now, STARTLED if far <= STARTLE or mind.how == "hurt" else AGGRO)
        mover.look(frame, towards(place, mind.there), clip=clips["menace"], first=clips.get("threat"))
        from . import sound                                    # ALTA_SOUNDS
        sound.cry(self.world, thing, "AggroStart")
        log.info("[BEAST] %s (entity %d) has noticed you (%s) at %.0f m and %s", mover.creature.get("name") or thing.key, thing.number,
                 mind.how, far / 100, "warns you" if warns else "is coming")

    def _warn(self, one, clips, far: float, frame: int, now: float, hurt: bool) -> None:
        """READ, StandoffWarn: a ring round it grows; whoever is inside is charged. Beyond the ring's end nothing happens."""
        thing, mover, mind, nature, *_ = one
        least, most, seconds = nature.ring
        grown = now - mind.began - RING_WAITS
        ring = least + (most - least) * min(1.0, grown / seconds) if grown > 0 else TOO_NEAR
        if hurt or now - mind.at <= SEEN and far <= max(ring, TOO_NEAR):
            log.info("[BEAST] %s (entity %d) charges, you are %.0f m away", mover.creature.get("name") or thing.key, thing.number, far / 100)
            self._chase(one, clips, frame, now)
        else:
            self._face(one, clips, frame)

    def _face(self, one, clips, frame: int) -> None:
        """It stands and keeps its eyes on him."""
        _, mover, mind, _, place, yaw = one
        step, to = mover.now(frame), towards(place, mind.there)
        if step.clip is clips["menace"] and apart(to, yaw) <= 30.0 or step.clip is clips.get("threat"):
            return
        if isinstance(step, animals._Lunge):
            return
        mover.look(frame, to, clip=clips["menace"])

    def _aim(self, seconds: float) -> tuple:
        """Where he will be then, if he goes on as he does."""
        x, y = self.him[:2]
        if len(self._track) >= 2 and self.world.clock - self._track[-1][2] < 1.0:
            (_, a, t), (_, b, u) = self._track[0], self._track[-1]
            if u > t:
                dx, dy = (b[0] - a[0]) / (u - t) * seconds, (b[1] - a[1]) / (u - t) * seconds
                k = min(1.0, LEAD / max(1.0, math.hypot(dx, dy)))
                return x + dx * k, y + dy * k
        return x, y

    def _chase(self, one, clips, frame: int, now: float) -> None:
        _, mover, mind, nature, place, yaw = one
        if mind.phase != "chase":
            self._go(mind, "chase", now)
            mind.aimed = -math.inf
        far, sees = math.dist(place[:2], mind.there), now - mind.at <= SEEN
        if not sees and far <= 300.0:                          # it is where he was last
            self._go(mind, "search", now)
            mover.look(frame, yaw, clip=clips["menace"])
            return
        running = isinstance(mover.now(frame), animals._Run)
        if sees and far <= (nature.run_in if running else nature.spot):
            if abs(self.him[2] - place[2]) > STEPS_UP or hidden(mover.ground, place, self.him) or self.ways and self.ways.walled(place, self.him):
                self._no_way(one, clips, frame, now)
            elif apart(towards(place, self.him), yaw) > SIDEWAYS and far > 150.0:
                mover.look(frame, towards(place, self.him), clip=clips["menace"])           # it turns to him first
            else:
                self._strike(one, clips, running, frame, now)
            return
        if running and now - mind.aimed < AIMS_ANEW and mover.run_left(frame) > 2 * LOOK:
            return
        charge = clips.get("charge")
        if charge and game_numbers.on("animal_charge") and far > CHARGES.get(mover.creature["dcr"].split("/")[-2], math.inf):
            charge = None                                      # still too far for that: it gallops
        for side in SIDES:
            length = max(400.0, far if side == 0 else min(far, 1_200.0))
            steps = mover.plan_run(frame, towards(place, mind.there) + side, length, charge=charge)
            if not steps:
                break
            points = [p for p in animals.points_of(steps) if math.dist(p, place[:2]) <= max(300.0, far - 100.0)]
            if (side == 0 or math.dist(points[-1], mind.there) < far - 100.0) and self._way_there(mover.ground, points) \
                    and (not self.ways or self.ways.clear(points)):
                mover.run(frame, steps)
                mind.aimed, mind.stuck = now, None
                return
        self._no_way(one, clips, frame, now)

    @staticmethod
    def _way_there(ground, points) -> bool:
        """Dry and not too steep. It needs less room than a herd that flees: he got there as well."""
        return all(ground.distance(x, y) < math.inf for x, y in points[1:])

    def _no_way(self, one, clips, frame: int, now: float) -> None:
        """It cannot get at him: it stands and threatens, and after a while it goes."""
        mind = one[2]
        mind.stuck = now if mind.stuck is None else mind.stuck
        if now - mind.stuck > GIVE_UP:
            self._turn_back(one, frame, now)
        else:
            self._face(one, clips, frame)

    # -- the strike --
    def _strike(self, one, clips, running: bool, frame: int, now: float) -> None:
        thing, mover, mind, nature, place, _ = one
        far = math.dist(place[:2], self.him[:2])
        leaps = running and far > min(nature.spot, 350.0) or not clips["near"]
        if leaps:
            clip, (reach, wide) = clips["far"][0], nature.far
        else:
            clip, (reach, wide) = clips["near"][mind.side % len(clips["near"])], nature.near
            mind.side += 1
        begin, end = clip.get("hits") or (0.1, clip["seconds"])                # the boar's clip does not say when: all of it
        there = self._aim(begin)
        long = clip["path"][-1][0] * mover.size * (1.0 if leaps else STRETCH) if clip.get("path") else 0.0
        step = mover.strike(frame, clip, towards(place, there), max(0.0, min(long, math.dist(place[:2], there) - nature.stops)), clips["menace"])
        self._go(mind, "strike", now, clip["seconds"])
        mind.stuck = None
        self.strikes += 1
        from . import animal_voice, sound                      # ALTA_SOUNDS; ALTA_ANIMAL_VOICE "attack": False without it
        animal_voice.strike(self.world, thing) or sound.cry(self.world, thing, "CombatStart")
        self._touch(thing, mover, step, now + begin, now + end, reach, wide)

    def _touch(self, thing, mover, step, when: float, end: float, reach: float, wide: float) -> None:
        """From `when` to `end` its jaws can touch him: looked at ten times a second."""
        def look() -> None:
            clock = self.world.clock
            if not self._goes_on(thing, mover, step):
                return
            frame = max(1, self.world.producer.frame_index + 1) + getattr(self.world, "frames_ahead", 0)
            place, yaw = mover.at(frame)[:2]
            if self._reaches(place, yaw, reach, wide):
                self.world.at(clock + LANDS, lambda: self._land(thing, mover, step))
            elif clock + 0.1 <= end:
                self.world.at(clock + 0.1, look)
        self.world.at(when, look)

    def _reaches(self, place, yaw: float, reach: float, wide: float) -> bool:
        him = self.combat.feet() if self.combat else self.world.player.position
        if abs(him[2] - place[2]) > STEPS_UP:
            return False
        a = math.radians(yaw)
        ahead = place[0] + OFFSET * math.cos(a), place[1] + OFFSET * math.sin(a)
        near = math.dist(place[:2], him[:2]) <= OFFSET          # under its nose
        return math.dist(ahead, him[:2]) <= reach + HIM and (near or apart(towards(place, him), yaw) <= max(45.0, wide / 2))

    def _goes_on(self, thing, mover, step) -> bool:
        world = self.world
        return (world.player is not None and world.things.get(thing.number) is thing and not mover.dead and step.seconds >= step.whole
                and animals.own_time.since is None and world.health.current > 0 and not getattr(world.health, "down", False)
                and not world.health.injury.unseen())

    def _land(self, thing, mover, step) -> None:
        if not self._goes_on(thing, mover, step):
            return
        damage = animals.strikes_of(mover.creature)["damage"]
        from . import hurt_marks                              # ALTA_HURT_MARKS: where it came from
        hurt_marks.by(self.world, thing.number)
        left = self.world.hurt(damage, f"bitten by {mover.creature.get('name') or thing.key}", "bite")
        self.bites += 1
        if self.ways:
            self.ways.landed(mover.creature, step.clip in animals.strikes_of(mover.creature)["far"])
        from . import sound                                    # ALTA_SOUNDS
        sound.hurt(self.world, "bite")
        log.info("[BEAST] %s (entity %d) hits you for %.0f before clothing, you have %.0f health left",
                 mover.creature.get("name") or thing.key, thing.number, damage, left)

    # -- back again --
    def _turn_back(self, one, frame: int, now: float) -> None:
        """It lets him be and goes back to where it was."""
        thing, mover, mind, _, place, _ = one
        mind.forget()
        mind.stuck = None
        self._go(mind, "return", now, GIVE_UP)
        log.info("[BEAST] %s (entity %d) lets you be", mover.creature.get("name") or thing.key, thing.number)
        if math.dist(place[:2], mind.start) > LEASH_REST:
            for side in SIDES:
                steps = mover.plan_run(frame, towards(place, mind.start) + side, math.dist(place[:2], mind.start) - LEASH_REST / 2)
                points = animals.points_of(steps) if steps else ()
                if steps and self._way_there(mover.ground, points) and (not self.ways or self.ways.clear(points)):
                    mover.run(frame, steps)
                    return
        mover.graze(frame)
        self._go(mind, "calm", now)

    def _home(self, one, clips, frame: int, now: float, hurt: bool) -> None:
        _, mover, mind, _, place, _ = one
        near_home = max(math.dist(place[:2], mind.start), math.dist(mind.there, mind.start)) <= LEASH_BACK
        if hurt or mind.at is not None and now >= mind.until and now - mind.at <= SEEN and near_home:
            self._chase(one, clips, frame, now)
        elif mover.own_seconds(frame) + LOOK >= mover.run_ends:
            mind.forget()
            mover.graze(frame)
            self._go(mind, "calm", now)


def from_env(world, combat=None) -> Predators | None:
    """The animals of this join that attack; None without ALTA_ANIMAL_ATTACK."""
    if not enabled() or animals.way() != "wander":
        return None
    beasts = Predators(world, combat)
    log.info("[BEAST] wolves, bears and their like attack you")
    return beasts
