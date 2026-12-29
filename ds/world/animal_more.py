"""More of how animals behave, on top of animal_ways.py (swarm 13, round 2, worker 1; 25 December 2026). NOT SEEN in the game yet.

    ALTA_ANIMAL_MORE=birth,fire,houses,people,horse,pack      words; 1 = all; nothing without it. Needs ALTA_ANIMAL_WAYS and what that needs.

  birth    small game (small_game.py) is not born on claimed land either (with `repel`). Birds that circle high above still are (OURS)
  fire     READ DR_AIBehavior_CritterOnFire: whoever burns (throwing.burning) and is an animal on legs gallops to a place 10 to 30 m away and
           chooses a new one every 2 s, for as long as it burns; before everything else it does (priority 6, score 999). READ
           DR_CritterAudioControl 58, 59: its pain cry when that begins. OURS: it does not choose a place it cannot get to
  houses   with `around`: the houses of settlements, forts and barns are in the way too (what settlement_ground.py knows to be built, as
           cover.py does it: THROUGH units of it in one piece; a fence or a cart is none)
  people   READ DCR_AIAgent_Quadruped_Predator, DesireHostileTargetInterfaces: people, prey, the player. With `hunt`: bandits are hunted and
           bitten; with `fear`: prey runs from people too (READ _Prey: people, predators, the player). OURS: who is hunted, or sees it from
           near, turns to the beast and shoots at it with his own gun, aim, magazine and pauses (bandits.py); when it is over he
           lowers the gun. A bandit who knows of the player goes on with the player. Nobody's death here is the player's
  horse    the player's own horse or mule (horses.py), while nobody rides it, is prey too. It takes the bite through Stable.hurt, so its
           saddle, its stars and its way back work as ever. OURS: it runs 40 m off at the first bite (needs ALTA_HORSE_RULES)
  pack     READ DR_AIPackMember state 4: every living one of a pack of wolves or coyotes tells the others whom it sees, 0.25 s later and
           however far off they are. So those that are not busy go after the same prey, or come for the player (Predators._mates).
           Each runs straight at it and eats for itself; the followers walk with their leader through animal_lands.py
No kind of clip, script or number is sent that was not sent before. Nothing is saved: a rejoin begins calm.
Shared lines: animal_ways.py, animal_hunt.py, prey.py, predators.py, small_game.py, throwing.py; each asks here and gets "no" without the switch."""
from __future__ import annotations

import logging
import math
import random

from .. import switches
from . import animals

log = logging.getLogger("ds.animal_more")

SWITCH = "ALTA_ANIMAL_MORE"
WORDS = ("birth", "fire", "houses", "people", "horse", "pack")
RUNS, ANEW = (1_000.0, 3_000.0), 2.0                     # READ: MinDistance, MaxDistance; SecondsPerUpdate
TRIES = 12                                               # OURS: places looked at
THROUGH, PIECE = 300.0, 50.0                             # as cover.py: so much house in one piece; looked at so often
WARY, BESIDE = 2_500.0, 800.0                            # OURS: a man sees to a beast from here; from there without having looked at it
PACKS, TOLD = frozenset(("Wolf", "Coyote")), 0.25       # READ: DCR_AIPack_*; SightSharingDelaySeconds
ORDER = 62                                               # in the hook list of bandits._live: outside camp life and tactics


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    named = frozenset(w.strip() for w in said.split(","))
    return frozenset(WORDS) if any(switches.is_on(w) for w in named) else named & frozenset(WORDS)


def no_birth(x: float, y: float) -> bool:
    """HOOK small_game.py."""
    from . import animal_ways
    return "birth" in words() and animal_ways.no_birth(x, y)


def join(ways):
    """For animal_ways.Ways: a More, or None without the switch."""
    chosen = words()
    if not chosen:
        return None
    log.info("[MORE] animals: %s", ", ".join(w for w in WORDS if w in chosen))
    return More(ways, chosen)


class Man:
    """A bandit as animal_hunt.py sees its prey (it asks an animals.Animal the same things)."""
    creature = mind = None

    def __init__(self, combat, thing) -> None:
        self.combat, self.thing = combat, thing

    @property
    def dead(self) -> bool:
        return self.thing.number in self.combat.dead

    def at(self, frame: int) -> tuple:
        stroll = getattr(getattr(self.thing.entity, "stance", None), "stroll", None)
        return (stroll.at(frame)[0] if stroll is not None else self.thing.place), 0.0, None, 0.0

    def bitten(self, ways, beast, damage: float) -> bool:
        """-> is he dead"""
        combat, thing, world = self.combat, self.thing, ways.world
        full = combat.full_health(thing)
        if full <= 0 or self.dead:
            return True
        left = thing.health = max(0.0, (full if thing.health is None else thing.health) - damage)
        from . import people, sound
        from .combat import FLINCHES, HARD
        from .spawns import RECIPES
        sound.struck(world, thing, "", damage / full, left <= 0)
        log.info("[HUNT] %s (entity %d) bites %s (entity %d) for %.0f, %.0f of %.0f health left", beast.key, beast.number,
                 people.name_of(thing.key), thing.number, damage, left, full)
        if left <= 0:
            combat._die(thing, "front", mine=False)
            return True
        clip = combat.rng.choice(FLINCHES[people.person_of(RECIPES[thing.key])["stance"]][1 if damage >= HARD * full else 0])
        combat._play(thing, clip)
        mind = combat.bandits.minds.get(thing.number) if combat.bandits else None
        if mind is not None:
            mind.may_fire = max(mind.may_fire, world.clock + clip[1])
        ways.more.warned[thing.number] = beast.number
        return False


class Owned:
    """The player's own horse, the same way."""
    creature = mind = None

    def __init__(self, stable, thing) -> None:
        self.stable, self.thing = stable, thing

    @property
    def dead(self) -> bool:
        a = self.stable.animal
        return a is None or not a.alive or self.stable.number != self.thing.number

    def at(self, frame: int) -> tuple:
        return tuple(self.stable.animal.place) if self.stable.animal else self.thing.place, 0.0, None, 0.0

    def bitten(self, ways, beast, damage: float) -> bool:
        from . import red_message, sound
        a, first = self.stable.animal, self.thing.number not in ways.more.horses
        full, place = a.health >= a.max_health, tuple(a.place)
        left = self.stable.hurt(damage)
        sound.cry(ways.world, self.thing, "Pain" if left > 0 else "Death")
        log.info("[HUNT] %s (entity %d) bites %s for %.0f, %.0f health left", beast.key, beast.number, a.name, damage, left)
        if first or full:
            ways.more.horses.add(self.thing.number)
            red_message.say(f"A {beast_name(beast)} is after {a.name}" if left > 0 else f"{a.name} is down")
            run_off = getattr(self.stable, "run_off", None)          # horse_rules.MoreStable
            if run_off is not None and left > 0:
                mover = getattr(beast.entity, "animal", None)
                run_off(mover.at(ways.more.frame())[0] if mover else place, 4_000.0)
        elif left <= 0:
            red_message.say(f"{a.name} is down")
        return left <= 0


def beast_name(thing) -> str:
    from .animal_ways import folder
    kind = folder(getattr(getattr(thing.entity, "animal", None), "creature", None))
    return {"Cougar": "mountain lion"}.get(kind, kind.lower() or "beast")


class More:
    """One for each Ways, so one for each world."""

    def __init__(self, ways, chosen: frozenset) -> None:
        self.ways, self.world, self.combat, self.words = ways, ways.world, ways.combat, chosen
        self.rng = random.Random()
        self.burning: dict = {}                          # entity number -> [when it chose its place last]
        self.warned: dict = {}                           # a bandit's number -> the beast that bit him
        self.fights: dict = {}                           # a bandit's number -> the beast he sees to
        self.horses: set = set()                         # numbers of the own horse that were bitten already
        self.people: list = []                           # [(thing, Man, place)] of now
        self.fled = self.shots = 0          # counted, for the tests and the log
        self._land = None
        if "houses" in chosen:
            from . import settlement_ground
            self._land = settlement_ground.ground()
        them = getattr(self.combat, "bandits", None)
        if "people" in chosen and them is not None:
            from . import hooks
            hooks.on(them, "_live", "bandits._live").add(self.live_man, order=ORDER, name="beasts", kind="around", replace=True)

    def frame(self) -> int:
        return max(1, self.world.producer.frame_index + 1) + getattr(self.world, "frames_ahead", 0)

    # -- once in every look (animal_ways.Ways.look) --
    def look(self, now: float) -> None:
        world, frame = self.world, self.frame()
        self.people = []
        if "people" in self.words and self.combat is not None:
            for number, thing in world.things.items():
                if getattr(thing.entity, "stance", None) is not None and number not in self.combat.dead and self.combat.full_health(thing) > 0:
                    man = Man(self.combat, thing)
                    self.people.append((thing, man, man.at(frame)[0]))
            minds = getattr(self.combat.bandits, "minds", None) or {}
            self.ways.prey += [one for one in self.people if one[0].number in minds]          # townsfolk are left alone (OURS)
            self._see_to(frame, minds)
        stable = self.stable() if "horse" in self.words else None
        if stable is not None:
            thing, a = world.things.get(stable.number), stable.animal
            if thing is not None and a is not None and a.alive and not a.away and not stable.ridden:
                self.ways.prey.append((thing, Owned(stable, thing), tuple(a.place)))
        if "fire" in self.words:
            self._fire(frame, now)

    def stable(self):
        return getattr(getattr(getattr(self.world, "_gameplay", None), "riding", None), "stable", None)

    # -- fire --
    def burns(self, number: int) -> bool:
        """HOOK prey.py, predators.py: it only runs, whatever it knows."""
        return number in self.burning

    def _fire(self, frame: int, now: float) -> None:
        from . import animal_ways, birds, lineup, sound
        lit = getattr(getattr(self.world, "throwing", None), "burning", None) or {}
        stable = self.stable()
        for number in [n for n in self.burning if n not in lit or n not in self.world.things]:
            del self.burning[number]
            thing = self.world.things.get(number)
            mover = getattr(thing.entity, "animal", None) if thing is not None else None
            if mover is not None and not mover.dead:     # out: it stands where it is, and whoever it knows it finds again
                mover.graze(frame)
        for number in lit:
            thing = self.world.things.get(number)
            mover = getattr(thing.entity, "animal", None) if thing is not None else None
            if mover is None or mover.dead or mover.creature is None or isinstance(mover, birds.Bird) or number == getattr(stable, "number", None) \
                    or lineup.still(thing):              # /test animals: it burns and stays
                continue
            first = number not in self.burning
            if first:
                self.burning[number] = -math.inf
                self.fled += 1
                sound.cry(self.world, thing, "Pain")
                log.info("[MORE] %s (entity %d) burns and runs", thing.key, number)
                if mover.mind is not None:
                    mover.mind.phase, mover.mind.bolt = "calm", None
                    mine = animal_ways.own(mover.mind)
                    mine.quarry = mine.meal = mine.camp = None
                    mine.creeps = False
            # the first time also out of the jerk of the first flame: it would stand in the fire until that is over
            if first or mover.can_act(frame) and (now - self.burning[number] >= ANEW or mover.own_seconds(frame) + 0.25 >= mover.run_ends):
                self._bolt(mover, number, frame, now)

    def _bolt(self, mover, number: int, frame: int, now: float) -> None:
        place, turn = mover.at(frame)[0], self.rng.uniform(-180.0, 180.0)
        for n in range(TRIES):
            far = self.rng.uniform(*RUNS) if n < TRIES - 3 else RUNS[0]
            steps = mover.plan_run(frame, turn + 360.0 * n / TRIES, far)
            if not steps:
                return                                   # this kind has no run
            points = animals.points_of(steps)
            if all(mover.ground.distance(x, y) < math.inf for x, y in points[1:]) and self.ways.clear(points):
                mover.run(frame, steps)
                self.burning[number] = now
                return

    # -- houses --
    def house_free(self, points) -> bool:
        """No house on this way (animal_ways.Ways.clear). The one it stands in already does not count."""
        from . import settlement_ground
        inside = getattr(self._land, "_inside", None)
        if inside is None:
            return True
        run, begins = 0.0, True
        for p, q in zip(points, points[1:]):
            n = max(1, math.ceil(math.dist(p, q) / PIECE))
            for k in range(n):
                x, y = p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n
                there = inside(x, y)
                if there is None or there[0] is None or not settlement_ground.solid(*there[:3]):
                    run, begins = 0.0, False
                elif not begins:
                    run += math.dist(p, q) / n
                    if run >= THROUGH:
                        return False
        return True

    # -- pack --
    def one_pack(self, mover, other) -> bool:
        from .animal_ways import folder
        kind = folder(mover.creature)
        return ("pack" in self.words and kind in PACKS and mover.herd is not None and other.herd is mover.herd and folder(other.creature) == kind)

    def tell(self, mover, number: int, now: float) -> None:
        """HOOK animal_hunt._begin: this one goes after a prey, and the others of its pack hear of it."""
        from .animal_ways import own
        for _, other, _ in self.ways.hunters:
            if other is not mover and other.mind is not None and self.one_pack(mover, other):
                own(other.mind).told = number, now + TOLD

    # -- the men --
    def _see_to(self, frame: int, minds: dict) -> None:
        """Who of them has a beast to see to now."""
        from .animal_ways import own
        beasts = {}
        for thing, mover, place in self.ways.hunters:
            mind = mover.mind
            if mind is not None and mind.phase == "hunt" and own(mind).quarry in minds:
                beasts[thing.number] = place
        self.warned = {man: beast for man, beast in self.warned.items() if beast in beasts and man in minds}
        fights = {}
        for number, mind in minds.items():
            if mind.alert or not beasts:
                continue
            x, y, _ = mind.thing.place
            near = sorted((math.dist((x, y), there[:2]), n) for n, there in beasts.items())
            for far, beast in near:
                there = beasts[beast]
                off = abs((math.degrees(math.atan2(there[1] - y, there[0] - x)) - mind.yaw + 180.0) % 360.0 - 180.0)
                if (self.warned.get(number) == beast or number in self.fights and far <= WARY or far <= BESIDE
                        or far <= WARY and off <= 60.0) and self.combat.bandits.sees(mind, there):
                    fights[number] = beast
                    break
        for number, beast in fights.items():
            if number not in self.fights:
                mind = minds[number]
                mind.aimed, mind.may_fire = 0.0, max(mind.may_fire, self.world.clock + self.rng.uniform(0.75, 1.5))       # OURS
                if getattr(mind, "legs", None) is None:
                    mind.thing.entity.stance.stand(*mind.hold.aim)
                from . import sound
                sound.play(self.world, "Play_VO_NPC_Alert_Short", mind.eye())
                log.info("[MORE] %s (entity %d) sees to the %s (entity %d)", mind.name, number, self.world.things[beast].key, beast)
        for number in self.fights.keys() - fights.keys():
            mind = minds.get(number)
            if mind is not None and not mind.alert:
                self._at_ease(mind)
        self.fights = fights

    @staticmethod
    def _at_ease(mind) -> None:
        from . import people
        mind.aimed = 0.0
        if hasattr(mind, "legs"):
            mind.legs = None
        mind.stays = None
        mind.thing.entity.stance.stand(*people.clip_of(people.table()["people"][mind.name]))

    def live_man(self, go, mind, dt: float, now: float, *rest):
        """Around bandits._live: who sees to a beast does nothing else, until he knows of the player."""
        beast = self.world.things.get(self.fights.get(mind.thing.number)) if not mind.alert else None
        if beast is None or beast.number in self.combat.dead:
            return go(mind, dt, now, *rest)
        try:
            self._defend(mind, beast, dt, now)
        except Exception as ex:  # noqa: BLE001 - then he is as he was without this
            log.warning("[MORE] %s could not see to a beast: %s: %s", mind.name, type(ex).__name__, ex)
            self.fights.pop(mind.thing.number, None)
            return go(mind, dt, now, *rest)
        return None

    def _defend(self, mind, beast, dt: float, now: float) -> None:
        them, frame = self.combat.bandits, self.frame()
        stance = mind.thing.entity.stance
        if stance.busy(frame):                           # he flinches
            return
        mind.aimed += dt
        x, y, _ = mind.thing.place
        there = beast.entity.animal.at(frame)[0]
        to = math.degrees(math.atan2(there[1] - y, there[0] - x))
        off = (to - mind.yaw + 180.0) % 360.0 - 180.0
        legs = them._legs(mind, frame) if hasattr(them, "_legs") else None
        if legs is not None:
            if legs.doing != "act":
                legs.stand("aim")
            legs.step(dt, frame, to)
            if legs.doing != "stand":
                return
        elif abs(off) > 1.0:
            self.world.move_thing(mind.thing.number, mind.thing.place, (mind.yaw + max(-270.0 * dt, min(270.0 * dt, off)) + 180.0) % 360.0 - 180.0)
        if now >= mind.may_fire and abs(off) <= 10.0 and math.dist(mind.eye(), there) <= mind.shot.far:
            self._shoot(mind, beast, there, now)

    def _shoot(self, mind, beast, there, now: float) -> None:
        """bandits.Bandits.fire, at an animal."""
        from .bandits import CHEST
        them, combat = self.combat.bandits, self.combat
        self.shots += 1
        if mind.rounds <= 0:
            mind.rounds = mind.magazine
        ways = them.directions(mind, (there[0], there[1], there[2] + 50.0 - CHEST))
        aims = [t for t in combat.targets(mind.shot) if t[0] == beast.number]
        found = [combat.trace(mind.eye(), way, mind.shot, aims) for way in ways]
        hits = [hit for hit, _ in found if hit]
        damage, frame = sum(h.damage for h in hits), self.frame()
        if hits:
            self.world.at(now + min(h.after for h in hits), lambda: self.shot(beast, damage))
        log.info("[MORE] %s (entity %d) shoots at the %s from %.0f m: %s", mind.name, mind.thing.number, beast.key,
                 math.dist(mind.eye(), there) / 100, f"{damage:.0f} damage" if hits else "missed")
        rate, legs = mind.row["rate"], getattr(mind, "legs", None)
        mind.may_fire = now + max(1.0 / rate if rate else mind.hold.least, self.rng.uniform(*mind.row["pause"]))
        gun = getattr(mind.thing.entity, "gunfire", None)
        if gun:                                          # ALTA_GUNFIRE, ALTA_GUN_BARREL
            gun.fire(frame, mind.rounds, mind.magazine, now - mind.fired_at)
            from . import barrel
            barrel.bandit(combat, mind.thing.number, gun, mind.eye(), ways[0], mind.shot.speed, found[0][0])
        mind.fired_at = now
        mind.rounds -= 1
        clips = [mind.hold.fire] if mind.hold.fire else []
        if mind.rounds <= 0:                             # as bandit_fight.Fighters.fire
            begin, rounds, end = mind.hold.reload
            own = mind.row["reload"] or (None, None, None)
            clips += [(clip[0], seconds or clip[1]) for clip, seconds in [(begin, own[0])] + [
                (rounds[n % len(rounds)], own[1]) for n in range(mind.magazine)] + [(end, own[2])] if clip]
            mind.may_fire = max(mind.may_fire, now + sum(s for _, s in clips))
        if legs is not None and mind.thing.entity.stance.stroll is legs:
            legs.act([({"clip": clip, "seconds": s}, s, 0.0) for clip, s in clips])
        else:
            when = now
            for clip, s in clips:
                self.world.at(when, lambda c=clip, n=s: them._show(mind, c, n))
                when += s

    def shot(self, beast, damage: float) -> None:
        """A man's bullet lands in an animal: nobody's mark, nobody's kill."""
        combat, world = self.combat, self.world
        mover = getattr(beast.entity, "animal", None)
        full = combat.full_health(beast)
        if world.things.get(beast.number) is not beast or beast.number in combat.dead or full <= 0 or mover is None:
            return
        left = beast.health = max(0.0, (full if beast.health is None else beast.health) - damage)
        from . import sound
        sound.cry(world, beast, "Pain" if left > 0 else "Death")
        if left <= 0:
            combat._die(beast, "front", mine=False)
        else:
            mover.flinch(self.frame(), "front", damage / full)

    def fear(self, those, now: float) -> None:
        """HOOK animal_ways.Ways.fear: prey sees people as it sees predators."""
        if self.people:
            from . import animal_hunt
            animal_hunt.fear(self.ways, those, now, self.people, "people")
