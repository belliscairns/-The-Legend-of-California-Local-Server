"""Prey fears predators, predators hunt prey and eat it: the words `fear`, `hunt` and `feed` of ALTA_ANIMAL_WAYS (animal_ways.py).

READ: DCR_AIAgent_Quadruped_Prey wants to flee from people, players and PREDATORS (ITF_IAITarget_Predator); DCR_AIAgent_Quadruped_Predator goes
for people, players and PREY, but never for the tortoise (DR_AITarget_PredatorIgnoredPrey). Both with the same eyes as for the player
(DR_CritterPerception). A predator's fight is the same state machine whoever it is after: creep, run in, strike.
READ DR_AIBehavior_OOC_CritterFeastOnLeash: an animal stands with its head to a carcass and plays its "Eating" idles; the game hangs that script on
animals of prepared scenes. That one also eats what it has killed itself is OURS, and so are:
- only prey that runs is hunted (prey.NATURES): bison, bighorn and bull elk would turn on the wolf, which nobody has built
- no threatening pose first; a hunt ends after HUNT_MOST seconds or as far from its start as a fight with the player (READ LEASH)
- after a kill it is not hungry for FULL seconds: wild animals are few here, and the player's deer shall not all go to the wolves
- a player it notices comes first, at any moment
- the kill is nobody's: no job, challenge or experience counts it. The body lies as long as any other and can be skinned
People and the owned horse as prey: animal_more.py. A pack tells each other of its prey: animal_more.py too. Not done: prey that hears a running predator, the eating sound (a loop
nothing could stop). Seen by nobody yet."""
from __future__ import annotations

import logging
import math

from . import animals
from .prey import FADES_AWAY, LOOK, hidden, in_view, towards

log = logging.getLogger("ds.animal_hunt")

HUNT_MOST, FULL = 30.0, 600.0                            # OURS: seconds
MEAL = 120.0, 150.0                                      # OURS: as long as the game lets it stay at a player's body (READ)
AT_TABLE, REACHES = 130.0, 190.0                         # OURS: so far from the body's middle it stands; nearer than that is near enough
LOOKS_AT = 4                                             # OURS: the nearest so many prey are looked at
AIMS_ANEW = 0.5                                          # as predators.py


def fear(ways, those, now: float, dangers, whom: str = "") -> None:
    """Prey that sees a predator learns of it as of the player; the nearer danger is the one it runs from. `dangers`: ways.hunters, or
    people (animal_more.py), whose dread is counted apart under the name `whom`."""
    if not dangers:
        return
    word = "dread" + whom
    for thing, mover, mind, _, place, yaw in those:
        calm, sees, near = mind.at is None, 0.0, None
        for hunter, _, there in dangers:
            d = math.dist(place[:2], there[:2])
            if near is not None and d >= near[0]:
                continue
            speed = in_view(place, yaw, there, calm, mind.eyes)
            if speed and not hidden(mover.ground, place, there):
                sees, near = max(sees, speed), (d, there, hunter)
        dread = max(0.0, getattr(mind, word, 0.0) - FADES_AWAY * LOOK)
        if near is not None:
            dread = min(1.0, dread + LOOK * sees / mind.eyes[0 if calm else 1][3])
        setattr(mind, word, dread)
        if near is None or calm and dread < 1.0:
            continue
        if calm:
            log.info("[HUNT] %s (entity %d) has seen the %s (entity %d) at %.0f m", mover.creature.get("name") or thing.key, thing.number,
                     near[2].key, near[2].number, near[0] / 100)
        if mind.at != now or near[0] < math.dist(place[:2], mind.there):
            mind.learn("seen", near[1], now)


def live(ways, beasts, one, clips, frame: int, now: float) -> bool:
    """A predator that knows of no player. True: it is busy with its prey."""
    from .animal_ways import own
    mine, phase = own(one[2]), one[2].phase
    if phase == "feed":
        return _eat(ways, beasts, one, mine, frame, now)
    if phase == "hunt":
        return _hunt(ways, beasts, one, mine, clips, frame, now)
    if mine.told is not None and now >= mine.told[1]:
        number, mine.told = mine.told[0], None
        seen = next(((t, there) for t, _, there in ways.prey if t.number == number), None)
        if seen is not None and now >= mine.full and not beasts.gone and ways.zone_at(*seen[1][:2]) is None:
            return _begin(ways, beasts, one, mine, seen[0], math.dist(one[4][:2], seen[1][:2]), now)
    return now >= mine.full and not beasts.gone and _look_out(ways, beasts, one, mine, now)


def _look_out(ways, beasts, one, mine, now: float) -> bool:
    _, mover, mind, _, place, yaw = one
    near = sorted(((math.dist(place[:2], there[:2]), t.number, t, m, there) for t, m, there in ways.prey), key=lambda r: r[:2])[:LOOKS_AT]
    scent = {}
    for d, number, prey, _, there in near:
        speed = in_view(place, yaw, there, True, mind.eyes)
        if not speed or hidden(mover.ground, place, there) or ways.zone_at(*there[:2]) is not None:
            continue
        scent[number] = mine.scent.get(number, 0.0) + LOOK * speed / mind.eyes[0][3]
        if scent[number] >= 1.0:
            if ways.more:                                # ALTA_ANIMAL_MORE=pack
                ways.more.tell(mover, number, now)
            return _begin(ways, beasts, one, mine, prey, d, now)
    mine.scent = scent
    return False


def _begin(ways, beasts, one, mine, prey, d: float, now: float) -> bool:
    from .animal_ways import CREEP_ENDS, CREEPS, folder
    thing, mover, mind, _, place, _ = one
    mine.scent, mine.quarry, mine.busy, mine.turned, mine.told = {}, prey.number, 0.0, -math.inf, None
    mine.creeps = d > CREEP_ENDS[1] and beasts.rng.random() < CREEPS.get(folder(mover.creature), 0.0)
    mine.near, mine.until = beasts.rng.uniform(*CREEP_ENDS), now + HUNT_MOST
    mind.start = place[:2]
    beasts._go(mind, "hunt", now)
    ways.hunts += 1
    log.info("[HUNT] %s (entity %d) goes after the %s (entity %d), %.0f m away", mover.creature.get("name") or thing.key, thing.number,
             prey.key, prey.number, d / 100)
    return True


def _over(beasts, one, mine, frame: int, now: float) -> bool:
    mine.quarry, mine.meal, mine.creeps = None, None, False
    one[1].graze(frame)
    beasts._go(one[2], "calm", now)
    return True


def _hunt(ways, beasts, one, mine, clips, frame: int, now: float) -> bool:
    from .predators import LEASH, SIDES
    thing, mover, mind, nature, place, yaw = one
    if now < mine.busy:                                  # it strikes
        return True
    prey = next(((t, m, there) for t, m, there in ways.prey if t.number == mine.quarry), None)
    if prey is None or now >= mine.until or math.dist(place[:2], mind.start) > LEASH:
        mine.full = max(mine.full, now + 20.0)           # out of breath: not the next one at once (OURS)
        return _over(beasts, one, mine, frame, now)
    game, runs, there = prey
    far, to = math.dist(place[:2], there[:2]), towards(place, there)
    if mine.creeps and far > mine.near and getattr(runs.mind, "phase", "calm") == "calm" and ways.creep(beasts, mover, mine, to, far, frame, now):
        mine.until = max(mine.until, now + HUNT_MOST / 2)          # the run is still to come
        if now - mind.began < 2 * HUNT_MOST:
            return True
    if mine.creeps:
        mine.creeps, mine.turned = False, -math.inf
    running = isinstance(mover.now(frame), animals._Run)
    if far <= (nature.run_in if running else nature.spot) and not ways.walled(place, there):
        _strike(ways, beasts, one, mine, clips, game, runs, running, frame, now)
        return True
    if running and now - mine.turned < AIMS_ANEW and mover.run_left(frame) > 2 * LOOK:
        return True
    ahead = runs.at(frame + int(min(1.0, far / 1_200.0) / animals.FRAME_SECONDS))[0]          # where it will be soon: it cuts the corner
    to, far = towards(place, ahead), max(1.0, math.dist(place[:2], ahead[:2]))
    for side in SIDES:
        length = max(400.0, far if side == 0 else min(far, 1_200.0))
        steps = mover.plan_run(frame, to + side, length, charge=clips.get("charge"))
        points = [p for p in animals.points_of(steps) if math.dist(p, place[:2]) <= max(300.0, far - 100.0)] if steps else ()
        if points and beasts._way_there(mover.ground, points) and ways.clear(points):
            mover.run(frame, steps)
            mine.turned = now
            return True
    mine.full = max(mine.full, now + 20.0)
    return _over(beasts, one, mine, frame, now)          # no way there


def _strike(ways, beasts, one, mine, clips, game, runs, running: bool, frame: int, now: float) -> None:
    from .predators import LANDS, STRETCH
    thing, mover, mind, nature, place, _ = one
    leaps = running and math.dist(place[:2], runs.at(frame)[0][:2]) > min(nature.spot, 350.0) or not clips["near"]
    clip = clips["far"][0] if leaps else clips["near"][mine.side % len(clips["near"])]
    mine.side += not leaps
    reach, _wide = nature.far if leaps else nature.near
    begin, end = clip.get("hits") or (0.1, clip["seconds"])
    there = runs.at(frame + int(begin / animals.FRAME_SECONDS))[0]
    far = math.dist(place[:2], there[:2])
    long = clip["path"][-1][0] * mover.size * (1.0 if leaps else STRETCH) if clip.get("path") else 0.0
    step = mover.strike(frame, clip, towards(place, there), max(0.0, min(long, far - nature.stops)), clips["menace"])
    mine.busy, mine.turned = now + clip["seconds"], -math.inf
    from . import animal_voice, sound                    # ALTA_SOUNDS; ALTA_ANIMAL_VOICE "attack"
    animal_voice.strike(ways.world, thing) or sound.cry(ways.world, thing, "CombatStart")
    world = ways.world

    def goes_on() -> bool:
        return (world.things.get(thing.number) is thing and world.things.get(game.number) is game and not mover.dead and not runs.dead
                and step.seconds >= step.whole and animals.own_time.since is None)

    def look() -> None:
        if not goes_on():
            return
        at = max(1, world.producer.frame_index + 1) + getattr(world, "frames_ahead", 0)
        here, yaw = mover.at(at)[:2]
        a, prey = math.radians(yaw), runs.at(at)[0]
        jaws = here[0] + 100.0 * math.cos(a), here[1] + 100.0 * math.sin(a)
        if math.dist(jaws, prey[:2]) <= reach + 60.0 and abs(here[2] - prey[2]) <= 200.0:       # OURS: 60, how thick a deer is
            world.at(world.clock + LANDS, lambda: goes_on() and bite(ways, one, mine, game, runs, clips["damage"]))
        elif world.clock + 0.1 <= now + end:
            world.at(world.clock + 0.1, look)
    world.at(now + begin, look)


def bite(ways, one, mine, game, runs, damage: float) -> None:
    """The bite lands: like combat.strike, but it is not the player's hit, so there is no mark, no hit sound and no kill for them."""
    thing, mover, mind, *_ = one
    combat, world = ways.combat, ways.world
    if hasattr(runs, "bitten"):                          # animal_more.py: a bandit, or the player's own horse
        if runs.bitten(ways, thing, damage):
            mine.full, mine.quarry = world.clock + FULL, None
        return
    full = combat.full_health(game) or float(runs.creature.get("health") or 100.0)
    if game.number in combat.dead:
        return
    left = max(0.0, (full if game.health is None else game.health) - damage)
    game.health = left
    from . import sound
    sound.cry(world, game, "Pain" if left > 0 else "Death")
    log.info("[HUNT] %s (entity %d) bites the %s (entity %d) for %.0f, %.0f of %.0f health left", mover.creature.get("name") or thing.key,
             thing.number, game.key, game.number, damage, left, full)
    if left > 0:
        runs.flinch(max(1, world.producer.frame_index + 1) + getattr(world, "frames_ahead", 0), "back", damage / full)
        if runs.mind is not None:
            runs.mind.learn("hurt", thing.place, world.clock, math.inf)
        return
    combat._die(game, "front", mine=False)
    ways.kills += 1
    mine.full, mine.quarry = world.clock + FULL, None
    if "feed" in ways.words and mind.phase == "hunt" and mind.at is None:
        from .animal_ways import own
        own(mind).meal = game.number, world.clock + ways.rng.uniform(*MEAL)
        mind.phase, mind.began = "feed", world.clock
        ways.meals += 1


def _eat(ways, beasts, one, mine, frame: int, now: float) -> bool:
    from .animal_ways import EAT_CLIPS, _clip, folder
    _, mover, _, _, place, yaw = one
    body = ways.world.things.get(mine.meal[0]) if mine.meal else None
    if body is None or now >= mine.meal[1]:              # eaten, skinned or taken away
        return _over(beasts, one, mine, frame, now)
    if now < mine.busy or mover.own_seconds(frame) + LOOK / 2 < mover.run_ends:
        return True
    far, to = math.dist(place[:2], body.place[:2]), towards(place, body.place)
    walk = mover.gait.get("walk")
    if far > REACHES and walk and mover.gait.get("walk_speed"):
        if ways._way(beasts, mover, frame, to, far - AT_TABLE, walk, float(mover.gait["walk_speed"])):
            return True
    eats = mover.gait.get("eat")
    if "clips" in ways.words and folder(mover.creature) in EAT_CLIPS:
        eats = _clip(*EAT_CLIPS[folder(mover.creature)])
    eats = eats or mover.gait.get("idle")
    step = mover.now(frame)
    if step.clip is not eats or abs((to - yaw + 180.0) % 360.0 - 180.0) > 30.0 and not isinstance(step, animals._Carried):
        mover.look(frame, to, clip=eats)
    return True
