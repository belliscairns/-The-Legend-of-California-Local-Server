"""Bandits that move in a fight (ALTA_BANDITS_FIGHT=1; needs ALTA_BANDITS and ALTA_PEOPLE=live,pose). Off without it.

Why they seemed to be away from the keyboard (session of 24 December, the Barn of Stockton): bandits.py only turns them on the spot and fires,
and patrol.py leaves who belongs to a settlement alone, because the server did not know the ground there (settlement_ground.py now does).
And the hit was decided when they fired, not when the arrow arrived, so walking aside never helped.

READ in the game's own scripts and recipes (printed in emulator_out/swarm4/game-side/reader/out; the table with the states is
project-status/swarm-findings/game-side-2026-12-22/04-bandit-behaviour.md): DR_AIHumanoidPerception, DR_AIBehavior_IC_HumanoidAggro, _IC_Open,
_IC_PointBlank, _PostCombat, DR_AIMoveService, and the men's recipes in all_DCR.txt:
  noticing     within 18 m and 30 degrees to each side in a quarter of a second, within 6 m and 80 degrees in 0.4 s, within 30 m and 100 degrees
               in 1.5 s; a shot within 30 m is heard, and steps within 10 m (states 16 to 22; the last two since 27 December 2026, bug 58)
  startled     0.66 s, then 0.25 to 0.5 s; the first shot 0.2 to 0.5 s after he sees and faces his man
  calling      1.25 to 1.85 s after his fight begins, everybody within 25 m; who is called looks there and fights only when he sees the player
  going        he picks another spot, 10 to 30 m from where he is and near the player; sideways is every fourth way of a bow man and a
               shotgunner, every second with a pistol, three of four with a rifle, else nearer or back. He walks with the gun up and fires as he goes; from 18 m on he may run (half
               of the times at 30 m, nine of ten at 60 m). There he waits 1 to 2 s. A shotgun comes close. A sniper never walks
  near         within 5 m (single-action pistol 3 m; a shotgunner has none of this): a blow with the gun (MELEE), reach 1.5 m and 25 degrees to each side while the clip's
               event EnableMeleeSweep lasts, the next one up to 5 s later; he shoots four times as slowly at first, and up to speed in 5 s
  aim          at where the player IS, not where he will be, unless he rides: who keeps going sideways is missed
  lost         2 to 3 s of fire at the place where he saw him last, then he goes there, looks round 3 to 5 s and goes home
OURS: the distances each gun likes (BANDS), how far from home he goes (LEASH), how he goes round things, that the bow man stands to shoot
(his clip of shooting has no walking in it) and that nobody uses cover yet: which wall hides him is not known to the server.

Not here: cover, creeping, stairs and the insides of houses. Who stands on an upper floor or a tower stays there and shoots."""
from __future__ import annotations

import logging
import math
import os
from collections import deque

from . import animal_ways, animals, bandit_moves, finish_off, foliage, game_numbers, patrol, people, settlement_ground
from .bandits import AHEAD, ASIDE, FACES, NOTICES_AFTER, ASIDE_SPEED, ARRIVING, RISING, HEARS, WARNS, SEES_ALERT, SEES_CALM, Bandits, Mind, apart, dealt
from .bandits import table
from .combat import BODY, HEAD, HEAD_TIMES
from .. import switches

log = logging.getLogger("ds.bandits")

WELL, STRAIGHT = 1_800.0, 2.0                        # READ: so near he sees at once who is before him; AcquireTargetScalar of that cone
BESIDE, BESIDE_ASIDE, BESIDE_SPEED = 600.0, 80.0, 4 * ASIDE_SPEED            # READ: state 19, the cone of who comes near him from the side
STEPS_NEAR, STEPS_TRIGGER, STEPS_WALL = 1_000.0, 2.0, 0.25           # READ: SenseRadius, OutOfCombatHearingTrigger, OcclusionCutScalar
STEPS_LOOK, STEPS_KEPT, STEPS_LOST, STEPS_MOST = 0.5, 0.25, 1.0, 6.0         # READ: SecondsPerUpdate, SustainPowerTime, PowerLossPerSecond, MaxPower
STARTLED, GATHERS, AIMS = 0.66, (0.25, 0.5), (0.2, 0.5)          # READ
CALLS = 1.25, 1.85                                   # READ
WAITS = 1.0, 2.0                                     # READ: between two ways
SIDEWAYS = {"bow": 0.25, "shotgun": 0.25, "pistol": 0.5, "carbine": 0.75, "breech": 0.75}      # READ (StrafeMovementPercent)
BANDS = {"bow": (700.0, 1_800.0), "pistol": (600.0, 1_500.0), "carbine": (900.0, 2_200.0), "breech": (900.0, 2_200.0),
         "shotgun": (250.0, 700.0)}                  # OURS: nearer than the first he backs off, farther than the second he comes
WALKS_UP, RUNS_HALF, RUNS_MOST = 1_800.0, 3_000.0, 6_000.0       # READ: the chance to walk with a raised gun: 1, 0.5, 0.1
ROUNDS = 2, 5                                        # rounds of 1.7 m of one way. READ would be 6 to 18; he looks again more often (OURS)
CLOSE, STRIKES_AT = 500.0, 250.0                     # READ
REACH, WIDE, TALL = 150.0, 25.0, 150.0               # READ but the last
# READ, MeleeDamage of each recipe. The shotgunners' recipes have no DR_AIBehavior_IC_PointBlank: they do not strike.
MELEE = {"bandit_bow": 50.0, "bandit_breech": 50.0, "bandit_breech_t2": 60.0, "bandit_sapistol": 50.0, "bandit_sapistol_t2": 60.0,
         "bandit_pistol": 50.0, "bandit_pistol_t2": 42.0, "bandit_pistol_t3": 80.0, "bandit_pistol_t4": 160.0, "bandit_pistol_t5": 160.0,
         "bandit_carbine": 50.0, "bandit_carbine_t2": 42.0, "bandit_carbine_t3": 80.0, "bandit_carbine_t4": 160.0, "bandit_carbine_t5": 160.0,
         "bandit_sniper_t4": 160.0, "bandit_sniper_t5": 160.0}
BODY_WIDE = 35.0                                     # OURS: the player's own body adds that much to the reach
AGAIN, AFTER_BLOW = (1.0, 5.0), (0.75, 1.25)         # READ (0.1 to 5; OURS: a second at least)
CADENCE, QUICKENS = (0.3, 0.75), 5.0                 # READ: the pause within 5 m, divided by a quarter that grows to 1 in so many seconds
SNIPER_AIMS = 2.0, 1.5                               # READ (sniper_aim): AimTime before each shot; the second in tier 5
SNIPER_RELOAD = 0.9, 0.9, 0.5                        # READ: ReloadIntro 0.9 and ReloadOutro 0.5; between them the Recovery of 27/30 after a shot
SUPPRESSES = 2.0, 3.0                                # READ
LOOKS, FORGETS = (3.0, 5.0), 60.0                    # READ
CALLED_LOOKS = 6.0, 9.0                              # OURS
LEASH = 7_500.0                                      # OURS: so far from where he belongs he does not go
NEAR_HIM = 70.0                                      # OURS
ROOM, SIDE = 95.0, 45.0                              # OURS: how far from other things his way goes, and how wide it is
AROUND = 0, 35, -35, 70, -70, 105, -105              # OURS: ways round something when he runs
GIVES_UP = 4.0                                       # OURS: seconds without a way


def enabled() -> bool:
    return switches.on("ALTA_BANDITS_FIGHT")


class Fighter(Mind):
    def __init__(self, thing, row: dict, hold, gun: str) -> None:
        super().__init__(thing, row, hold)
        self.gun, self.legs = gun, None
        self.phase = ""                              # look, fight, search or home while he is alert
        self.until = 0.0
        self.there = None                            # where he saw or heard the player last
        self.move_at = self.strike_at = self.aims_from = 0.0
        self.close_since = None
        self.sight, self.looked_at = False, -1.0
        self.steps, self.steps_at = 0.0, 0.0         # what he has heard of the player's steps, and when he listened last
        self.goal_since = None
        self.turned = 0.0
        self.runs_to, self.runs_until = math.inf, 0.0
        self.steers = None                           # (when, the direction he runs in)
        self.moves_first = False                     # the bow man goes a few steps before his next arrow
        self.sniper = "sniper" in self.name
        self.blow = MELEE.get(self.name)             # None: he does not strike, and does nothing else when you are near
        if self.blow is not None:
            self.blow *= dealt(self.name)            # READ: DR_AIAgent 12, DR_Attributes 4: the bonus is the man's, not his gun's
        elite = self.name.endswith("_t5")
        self.slow_aim = SNIPER_AIMS[elite] if self.sniper and game_numbers.on("sniper_aim") else 0.0
        if self.slow_aim:
            self.magazine = self.rounds = 1
            self.row = {**self.row, "reload": SNIPER_RELOAD}
        self.close = 0.0 if self.blow is None else 300.0 if "sapistol" in self.name else CLOSE       # READ (EnterRange)


class Fighters(Bandits):
    def __init__(self, combat, see: bool = True, rng=None, ground=None) -> None:
        super().__init__(combat, see, rng)
        if ground is not None:
            self.land = ground
        elif self.land is not None or patrol.enabled():
            self.land = settlement_ground.ground()
        self._track: deque = deque(maxlen=3)         # as prey.Prey has it: (which report, place, when) of the player

    # -- who is here --
    def _count(self) -> None:
        before = set(self.minds)
        super()._count()
        for number in self.minds.keys() - before:
            old = self.minds[number]
            person = people.table()["people"][old.name]
            gun = "breech" if person["gun"] == "named" and person["stance"] == "carbine" else person["stance"]
            new = self.minds[number] = Fighter(old.thing, old.row, old.hold, gun)
            new.home = tuple(old.thing.place[:2])

    def step(self, dt: float) -> None:
        now, health = self.world.clock, self.world.health
        if self.world.player is None or not self.world.reports:
            return
        if self.peace_until is None:
            self.peace_until = now + ARRIVING
        self._count()
        down = (health.current <= 0 or getattr(health, "down", False)) and not finish_off.goes_on(health)
        if down:
            self.peace_until = now + RISING
            for mind in self.minds.values():
                self.calm(mind, "you are down")
        if animals.own_time.since is not None:       # /freezeai
            return
        loud = self._loud(now) if self.see and not down else None
        for mind in list(self.minds.values()):
            self._live(mind, dt, now, down)
            if not mind.alert:
                self._listens(mind, loud, now)

    # -- one bandit, one step --
    def _live(self, mind: Fighter, dt: float, now: float, down: bool = False) -> None:
        feet = self.combat.feet()
        x, y, _ = mind.thing.place
        to_him = math.degrees(math.atan2(feet[1] - y, feet[0] - x))
        far, off = math.dist(feet, mind.thing.place), abs(apart(to_him, mind.yaw))
        visible = not down and self._sees(mind, feet, off, now)
        if not mind.alert:
            if self.walks and not mind.sniper:
                self._stroll(mind)
            if self._notices(mind, dt, now, visible and self.see, far, off):
                self.rouse(mind, "sees you")
            return
        if mind.phase in ("look", "home", "search") and visible:
            # who was called or only looks for him: he has to notice him first, as when he was calm, but in half the time
            if mind.phase == "search" or self._notices(mind, 2 * dt, now, True, far, off):
                self._begins(mind, now, "sees you")
        stance, frame = mind.thing.entity.stance, self._frame()
        if visible:
            mind.seen_at, mind.there = now, feet
            if now >= mind.aims_from:                # while he is startled his aim gets no better
                mind.aimed += dt
        elif mind.slow_aim:                          # out of his sight: he has to aim anew
            mind.may_fire = max(mind.may_fire, now + mind.slow_aim)
        if stance.busy(frame):                       # he flinches
            mind.move_at = max(mind.move_at, now + 0.2)
            return
        legs = self._legs(mind, frame)
        if legs is None:                             # nobody knows how he moves: he turns and fires, as ever
            return self._on_the_spot(mind, dt, now, feet, to_him, visible)
        look = getattr(self, "_on_" + (mind.phase or "fight"))(mind, legs, now, feet, to_him, far, visible)
        if mind.alert and stance.stroll is legs:
            legs.step(dt, frame, look)

    def _sees(self, mind: Fighter, feet, off: float, now: float) -> bool:
        """`sees` looks over the land in between, which takes its time: ten times a second is enough."""
        if off > ASIDE:
            return False
        if now - mind.looked_at >= 0.1 or now < mind.looked_at:
            mind.sight, mind.looked_at = self.sees(mind, feet), now
        return mind.sight

    # -- the player's steps --
    def _loud(self, now: float):
        """(how far, how loud) the player's steps are just now, or None: he stands."""
        from . import meals, prey
        how = prey.Prey._gait(self, now)             # it wants the world, the combat and the track, no more
        if not how:
            return None
        reach, loud = meals.steps(self.world, prey.STEPS[how])                   # ALTA_MEALS=quiet
        worn = getattr(getattr(self.world, "_gameplay", None), "equipment", None)
        if worn is not None and "gear" in animal_ways.words():                   # ALTA_ANIMAL_WAYS: what he wears, as for the animals
            loud *= max(0.0, 1.0 + worn.stat("FootstepVolumeMulti"))
        return reach, loud

    def _listens(self, mind: Fighter, loud, now: float) -> None:
        """READ states 21 and 22: a calm man hears somebody come within 10 m, through a wall a quarter of it, and looks there. INFERRED, as in
        prey.py: what he hears adds up, so much a second; who walks is noticed after 4 s, who sprints after 2, who creeps after 10."""
        dt = now - mind.steps_at
        if 0 <= dt < STEPS_LOOK:
            return
        mind.steps_at = now
        dt = STEPS_LOOK if not 0 <= dt <= 4 * STEPS_LOOK else dt                 # nobody asked him for a while
        feet = self.combat.feet()
        if loud is None or now < self.peace_until or math.dist(mind.thing.place, feet) > min(loud[0], STEPS_NEAR):
            mind.steps = max(0.0, mind.steps - STEPS_LOST * max(0.0, dt - STEPS_KEPT))
            return
        mind.steps = min(STEPS_MOST, mind.steps + dt * loud[1] * (1.0 if self.sees(mind, feet) else STEPS_WALL))
        if mind.steps >= STEPS_TRIGGER:
            mind.steps, mind.there = 0.0, tuple(feet)
            self.rouse(mind, "hears your steps")

    def _notices(self, mind: Fighter, dt: float, now: float, visible: bool, far: float, off: float) -> bool:
        if not visible or now < self.peace_until or far > SEES_CALM * (2.0 if mind.phase else 1.0):
            mind.noticed = 0.0
            return False
        more = 2.0 if mind.phase else 1.0
        speed = (STRAIGHT if off <= AHEAD and far <= WELL * more else BESIDE_SPEED if off <= BESIDE_ASIDE and far <= BESIDE * more
                 else ASIDE_SPEED)
        mind.noticed += dt * speed * animal_ways.sight_share(self.world)
        return mind.noticed >= NOTICES_AFTER

    def _legs(self, mind: Fighter, frame: int):
        stance = mind.thing.entity.stance
        if mind.legs is not None and stance.stroll is mind.legs:
            return mind.legs
        moves = bandit_moves.moves_of(mind.gun)
        if moves is None:
            return None
        place = mind.thing.place
        mind.legs = legs = bandit_moves.Legs(moves, place, mind.yaw, frame, self.land if self._on_the_ground(place) else None, mind.size)
        legs.stand("alert" if mind.phase == "look" else "aim")
        stance.stroll = legs
        return legs

    def _on_the_ground(self, place) -> bool:
        return self.land is not None and abs(place[2] - self.land(*place[:2])) <= patrol.OFF_THE_GROUND

    def _on_the_spot(self, mind, dt, now, feet, to_him, visible) -> None:
        if not visible and now - mind.seen_at > LOOKS[1]:
            return Bandits.calm(self, mind, "has lost you")
        most = 270.0 * dt
        yaw = mind.yaw + max(-most, min(most, apart(to_him, mind.yaw)))
        if yaw != mind.yaw:
            self.world.move_thing(mind.thing.number, mind.thing.place, (yaw + 180.0) % 360.0 - 180.0)
        if visible and now >= mind.may_fire and abs(apart(to_him, yaw)) <= FACES and math.dist(mind.eye(), feet) <= mind.shot.far:
            self.fire(mind, feet, now)

    # -- what he is about --
    def _on_look(self, mind, legs, now, feet, to_him, far, visible) -> float:
        """He was called, or heard a shot: he looks there."""
        if now >= mind.until:
            self._home_now(mind, "sees nobody")
        x, y, _ = mind.thing.place
        return math.degrees(math.atan2(mind.there[1] - y, mind.there[0] - x)) if mind.there else mind.yaw

    def _begins(self, mind: Fighter, now: float, why: str) -> None:
        """His fight begins, or goes on."""
        was, mind.phase = mind.phase, "fight"
        wait = mind.slow_aim or self.rng.uniform(*AIMS)
        if was != "search":
            wait += STARTLED + self.rng.uniform(*GATHERS)
            mind.aims_from = now + wait
            mind.aimed = 0.0
            when = now + self.rng.uniform(*CALLS)
            self.world.at(when, lambda: self._call(mind))
        mind.there, mind.seen_at, mind.noticed = self.combat.feet(), now, 0.0
        mind.may_fire = max(mind.may_fire, now + wait)
        mind.move_at = max(mind.move_at, now + wait + self.rng.uniform(0.0, 1.0))
        mind.strike_at = max(mind.strike_at, now + wait)
        mind.until = now + self.rng.uniform(*SUPPRESSES)
        mind.goal_since = mind.close_since = mind.steers = None
        if mind.legs is not None:
            mind.legs.stand("aim")
        log.info("[BANDIT] %s (entity %d) %s and takes aim", mind.name, mind.thing.number, why)

    def _on_fight(self, mind, legs, now, feet, to_him, far, visible) -> float:
        there = feet if visible else mind.there or feet
        x, y, _ = mind.thing.place
        look = math.degrees(math.atan2(there[1] - y, there[0] - x))
        if visible:
            mind.until = 0.0
        elif not mind.until:                         # just lost: he fires on for a moment where he was
            mind.until = now + self.rng.uniform(*SUPPRESSES)
        elif now >= mind.until:
            if legs.doing != "act":
                mind.phase, mind.goal_since, mind.steers, mind.until = "search", None, None, 0.0
                log.info("[BANDIT] %s (entity %d) has lost sight of you and goes to look", mind.name, mind.thing.number)
            return look
        mind.close_since = (mind.close_since or now) if far <= mind.close else None
        if legs.doing == "act":
            return look
        if visible and far <= mind.close and now >= mind.strike_at and not mind.sniper and abs(apart(look, mind.yaw)) <= WIDE:
            if far <= STRIKES_AT and legs.doing in ("stand", "walk"):
                self._strike(mind, legs, now, far)
                return look
            if legs.still and legs.ground is not None and self._may_go(mind, look, min(170.0, far - 100.0)):
                legs.walk("ahead", 1)
        may = now >= mind.may_fire and abs(apart(look, mind.yaw)) <= FACES and math.dist(mind.eye(), there) <= mind.shot.far
        if may and not visible:                      # READ: he keeps a fifth of his rounds; a bow and a single shot are not wasted
            may = mind.magazine > 1 and mind.rounds > mind.magazine * 0.2
        if mind.moves_first and legs.still and visible:
            mind.moves_first = False
            self._move(mind, legs, now, look, far)
            if not legs.still:
                mind.may_fire = max(mind.may_fire, now + (legs.rounds + 1 if legs.doing == "walk" else 0.0) + self.rng.uniform(*AIMS))
                return look
        if may and legs.doing in ("stand", "walk"):
            if mind.gun != "bow" or legs.still:
                self.fire(mind, there, now)
                return look
            legs.halt()                              # the bow man ends his step first
        if legs.doing == "run":
            return self._runs(mind, legs, now, there, far)
        if legs.still and visible and now >= mind.move_at and not (mind.gun == "bow" and now >= mind.may_fire - 0.3):
            self._move(mind, legs, now, look, far)
        return look

    def _move(self, mind, legs, now, look: float, far: float) -> None:
        """He goes somewhere else, if there is somewhere."""
        mind.move_at = now + self.rng.uniform(*WAITS)
        if mind.sniper or legs.ground is None:
            return
        if mind.gun == "shotgun" and far > 2 * BANDS["shotgun"][1] / 1.5 and far <= WALKS_UP:
            walks = 0.4                              # OURS. READ: he charges from 20 m on
        elif far > WALKS_UP:
            walks = 1.0 - 0.5 * (far - WALKS_UP) / (RUNS_HALF - WALKS_UP) if far < RUNS_HALF else max(
                0.1, 0.5 - 0.4 * (far - RUNS_HALF) / (RUNS_MOST - RUNS_HALF))
        else:
            walks = 1.0
        if walks < 1.0:
            if self.rng.random() > walks and self._inside(mind, mind.there):
                mind.goal_since = mind.steers = None
                mind.runs_to = self.rng.uniform(*BANDS[mind.gun])
                mind.runs_until = now + self.rng.uniform(2.5, 3.5)       # READ
                legs.run()
                return
        near, wide = BANDS[mind.gun]
        side = ["left", "right"]
        self.rng.shuffle(side)
        if far < near:
            ways = ["back", *side]
        elif far > wide:
            ways = ["ahead", *side]
        elif self.rng.random() < SIDEWAYS.get(mind.gun, 0.5):
            ways = [*side, "ahead" if far > (near + wide) / 2 else "back"]
        else:
            ways = ["ahead" if far > (near + wide) / 2 else "back", *side]
        most = self.rng.randint(*ROUNDS)
        for rounds in dict.fromkeys((most, max(1, most // 2), 1)):
            for way in ways:
                if way == "ahead" and far - 170.0 * rounds < min(near, 400.0):
                    continue
                if self._may_go(mind, look + bandit_moves.SIDEWAYS[way], 170.0 * rounds * mind.size, far if way in side else 0.0):
                    legs.walk(way, rounds)
                    mind.move_at = now + rounds + self.rng.uniform(*WAITS)
                    return

    def _runs(self, mind, legs, now, there, far: float) -> float:
        """Towards the player with the gun at the hip, round what is in the way."""
        if far <= mind.runs_to or now >= mind.runs_until and far <= WALKS_UP or not self._inside(mind, mind.thing.place):
            legs.halt()
        turn = self._steer(mind, there, now)
        if turn is None:
            legs.halt()
            return mind.yaw
        return turn

    def _on_search(self, mind, legs, now, feet, to_him, far, visible) -> float:
        """To where he saw him last; there he looks round, and then he goes home."""
        x, y, _ = mind.thing.place
        if mind.until:                               # he is there and looks round
            if now >= mind.until:
                self._home_now(mind, "does not find you")
            elif legs.still and now >= mind.move_at:
                mind.turned, mind.move_at = mind.yaw + self.rng.choice((-1, 1)) * self.rng.uniform(60.0, 120.0), now + 1.6
            return mind.turned
        left = math.dist((x, y), mind.there[:2]) if mind.there else 0.0
        turn = None
        if legs.doing == "act":
            return mind.yaw
        if left > 250.0 and legs.ground is not None and not mind.sniper and now - mind.seen_at < FORGETS and self._inside(mind, mind.there):
            turn = self._steer(mind, mind.there, now)
        if turn is None and (mind.goal_since is None or now - mind.goal_since > GIVES_UP or left <= 250.0):
            mind.until, mind.turned, mind.move_at = now + self.rng.uniform(*LOOKS), mind.yaw, now + 0.5
            legs.stand("alert")
            return mind.yaw
        if turn is None:
            legs.halt()
            return mind.yaw
        return self._run_or_turn(legs, mind, turn)

    def _on_home(self, mind, legs, now, feet, to_him, far, visible) -> float:
        x, y, _ = mind.thing.place
        if legs.doing == "act":
            return mind.yaw
        left = math.dist((x, y), mind.home)
        if left <= patrol.RADIUS or legs.ground is None or mind.sniper:
            legs.halt()
            if legs.still:
                Bandits.calm(self, mind, "is back where he belongs")
                mind.phase, mind.legs, mind.stays = "", None, None
            return mind.yaw
        turn = self._steer(mind, mind.home, now)
        if turn is None:
            legs.halt()
            if now - mind.goal_since > GIVES_UP and legs.still:
                mind.home = x, y                     # no way back: he stays here
            return mind.yaw
        return self._run_or_turn(legs, mind, turn)

    def _run_or_turn(self, legs, mind, turn: float) -> float:
        if legs.still and abs(apart(turn, mind.yaw)) < 50.0:
            legs.run()
        elif legs.doing == "run":
            legs.run()
        return turn

    def _home_now(self, mind, why: str) -> None:
        mind.phase, mind.until, mind.noticed = "home", 0.0, 0.0
        mind.goal_since = mind.close_since = mind.steers = None
        log.info("[BANDIT] %s (entity %d) gives up: he %s", mind.name, mind.thing.number, why)

    # -- ways --
    def _inside(self, mind, place) -> bool:
        return place is not None and math.dist(place[:2], mind.home) <= LEASH

    def _spots(self, mind, far: float) -> list[tuple]:
        """[(x, y, how far he keeps from there)] of what stands or goes near him."""
        x, y, _ = mind.thing.place
        him = self.world.player.position[:2] if self.world.player is not None else None
        out = [(a, b, NEAR_HIM if (a, b) == tuple(him or ()) else min(clear, ROOM)) for a, b, clear in patrol.keeps_from(self.world, mind.thing)
               if math.dist((a, b), (x, y)) <= far + 300.0]
        places = foliage.load()
        if places is not None:
            # The large rocks too (foliage.BOULDER, 28 December 2026): shots stop at them. They reach up to 5.5 m from their own point
            out += [(t.x, t.y, t.radius + SIDE) for t in places.around(x, y, far + max(300.0, places.widest + SIDE)) if t.kind != "pick"]
        return out

    def _free(self, points, spots, start) -> bool:
        """Dry, not steep, nothing built and nobody there. Away from what he stands close to he may go."""
        near = [(x, y, min(clear, math.dist((x, y), start) - 1.0)) for x, y, clear in spots]
        last = start
        for x, y in points:
            c, s = x - last[0], y - last[1]
            size = math.hypot(c, s) or 1.0
            c, s, last = c / size * SIDE, s / size * SIDE, (x, y)
            if any(math.dist((x, y), spot[:2]) < spot[2] for spot in near):
                return False
            if not (self.land.usable(x, y) and self.land.usable(x - s, y + c) and self.land.usable(x + s, y - c)):
                return False
        return True

    def _may_go(self, mind, turn: float, length: float, round_him: float = 0.0) -> bool:
        """So far in that direction, or (`round_him`: how far the player is) sideways in a bow round him."""
        x, y, _ = mind.thing.place
        n = max(1, math.ceil(length / 60.0))
        points, way = [], turn
        step = length / n
        hand = math.copysign(1.0, apart(turn, mind.yaw))
        for _ in range(n):
            x, y = x + step * math.cos(math.radians(way)), y + step * math.sin(math.radians(way))
            points.append((x, y))
            if round_him > 100.0:                    # going to his right he turns to his left, to keep looking at him
                way -= hand * math.degrees(step / round_him)
        return self._inside(mind, points[-1]) and self._free(points, self._spots(mind, length), mind.thing.place[:2])

    def _steer(self, mind, goal, now: float) -> float | None:
        """The direction to run in to get there; None: there is no way just now. Kept for a quarter of a second."""
        if mind.goal_since is None:
            mind.goal_since = now
        kept = mind.steers
        if kept is not None and 0 <= now - kept[0] < 0.25:
            return kept[1]
        x, y, _ = mind.thing.place
        straight, far = math.degrees(math.atan2(goal[1] - y, goal[0] - x)), math.dist((x, y), goal[:2])
        length = min(500.0, max(120.0, far))
        spots = self._spots(mind, length)
        found = None
        order = sorted(AROUND, key=lambda a: abs(a) + (0 if kept is None or kept[1] is None else 0.4 * abs(apart(straight + a, kept[1]))))
        for turn in order:
            way = math.radians(straight + turn)
            points = [(x + d * math.cos(way), y + d * math.sin(way)) for d in range(60, int(length) + 1, 60)]
            if self._free(points, spots, (x, y)):
                found = straight + turn
                break
        if found is not None:
            mind.goal_since = now
        mind.steers = now, found
        return found

    # -- noticing and telling --
    def rouse(self, mind: Fighter, why: str, warn: bool = True) -> None:
        now = self.world.clock
        knows = why in ("sees you", "is hit")
        if mind.alert:
            if knows and mind.phase != "fight":
                self._begins(mind, now, why)
            return
        mind.alert, mind.legs = True, None
        mind.thing.entity.stance.stand(*mind.hold.aim)
        from . import sound                                    # ALTA_SOUNDS
        sound.play(self.world, "Play_VO_NPC_Alert_Short", mind.eye())
        if knows:
            self._begins(mind, now, why)
            return
        mind.phase, mind.noticed, mind.until = "look", 0.0, now + self.rng.uniform(*CALLED_LOOKS)
        mind.there = mind.there or self.combat.feet()
        log.info("[BANDIT] %s (entity %d) %s and looks round", mind.name, mind.thing.number, why)

    def _call(self, mind: Fighter) -> None:
        if self.minds.get(mind.thing.number) is not mind or mind.thing.number in self.combat.dead or mind.phase != "fight":
            return
        for other in list(self.minds.values()):
            if other is not mind and not other.alert and math.dist(other.thing.place, mind.thing.place) <= WARNS:
                other.there = mind.there
                self.rouse(other, "was called")

    def calm(self, mind: Fighter, why: str) -> None:
        """He has nobody to fight any more: he goes home first."""
        if mind.alert and mind.phase != "home":
            self._home_now(mind, "leaves it: " + why)

    def joined(self) -> None:
        for mind in self.minds.values():             # nobody there who could see him go home
            if mind.alert:
                Bandits.calm(self, mind, "the one he was after is gone")
                mind.phase, mind.legs, mind.there = "", None, None
            mind.steps = 0.0
        self._track.clear()
        super().joined()

    def heard(self, place) -> None:
        self._count()
        for mind in list(self.minds.values()):
            if math.dist(mind.thing.place, place) <= HEARS:
                if not mind.alert:
                    mind.there = tuple(place)
                self.rouse(mind, "hears your shot")

    def hurt(self, number: int, seconds: float) -> None:
        self._count()
        mind = self.minds.get(number)
        if mind:
            self.rouse(mind, "is hit")
            mind.may_fire = max(mind.may_fire, self.world.clock + seconds)

    # -- shooting and striking --
    def fire(self, mind: Fighter, feet, now: float) -> None:
        """He shoots at that place. Whether it hits is decided when it arrives, by where the player is then."""
        self.shots += 1
        if mind.rounds <= 0:
            mind.rounds = mind.magazine
        ways, start = self.directions(mind, feet), mind.eye()
        after = math.dist(start, feet) / mind.shot.speed
        self.world.at(now + after, lambda: self._lands(mind, start, ways))       # Bandits.joined takes this lambda away
        frame = self._frame()
        rate, pause = mind.row["rate"], self.rng.uniform(*mind.row["pause"])
        if mind.close_since is not None and mind.magazine > 1:
            pause = self.rng.uniform(*CADENCE)
            if not game_numbers.on("close_pause"):
                pause /= min(1.0, 0.25 + 0.75 * (now - mind.close_since) / QUICKENS)
        mind.may_fire = now + max(1.0 / rate if rate else mind.hold.least, pause)
        gun = getattr(mind.thing.entity, "gunfire", None)
        if gun:
            gun.fire(frame, mind.rounds, mind.magazine, now - mind.fired_at)
            from . import barrel                               # ALTA_GUN_BARREL: the streak of his bullet
            if ways and "streak" in barrel.parts():
                barrel.bandit(self.combat, mind.thing.number, gun, start, ways[0], mind.shot.speed,
                              self.combat.trace(start, ways[0], mind.shot, [(0, feet, (HEAD, BODY))])[0])
        mind.fired_at = now
        mind.rounds -= 1
        mind.moves_first = mind.gun in ("bow", "breech", "shotgun") and self.rng.random() < 0.7        # OURS
        clips = [mind.hold.fire] if mind.hold.fire else []
        if mind.rounds <= 0:
            begin, rounds, end = mind.hold.reload
            own = mind.row["reload"] or (None, None, None)
            clips += [(clip[0], seconds or clip[1]) for clip, seconds in
                      [(begin, own[0])] + [(rounds[n % len(rounds)], own[1]) for n in range(mind.magazine)] + [(end, own[2])] if clip]
        if not clips:
            return
        seconds = sum(s for _, s in clips)
        if mind.rounds <= 0:
            mind.may_fire = max(mind.may_fire, now + seconds + (mind.slow_aim or self.rng.uniform(*AIMS)))
        legs = mind.legs
        if legs is not None and mind.thing.entity.stance.stroll is legs:
            legs.act([({"clip": clip, "seconds": s}, s, 0.0) for clip, s in clips])
        else:
            when = now
            for clip, s in clips:
                self.world.at(when, lambda c=clip, t=s: self._show(mind, c, t))
                when += s

    def _lands(self, mind: Fighter, start, ways) -> None:
        feet = self.combat.feet()
        found = [self.combat.trace(start, d, mind.shot, [(0, feet, (HEAD, BODY))]) for d in ways]
        hits = [hit for hit, _ in found if hit]
        damage = sum(h.damage / (HEAD_TIMES if h.head else 1.0) for h in hits)      # only a player's hit in the head counts twice
        misses = [miss[0] for _, miss in found if miss]
        log.info("[BANDIT] %s (entity %d) shoots from %.0f m: %s", mind.name, mind.thing.number, math.dist(start, feet) / 100,
                 f"{damage:.0f} damage" if hits else "missed" + (f" by {min(misses) / 100:.1f} m" if misses else ""))
        if hits:
            self.hits += 1
            if self.world.health.current > 0:                  # not for one who lies there
                from . import sound                            # ALTA_SOUNDS
                sound.hurt(self.world, "arrow" if "bow" in mind.name.lower() else "bullet")
            from . import hurt_marks                           # ALTA_HURT_MARKS: where it came from
            hurt_marks.by(self.world, mind.thing.number)
            self.world.hurt(damage, f"shot by {mind.name}", "arrow" if "bow" in mind.name.lower() else "bullet")

    def _strike(self, mind: Fighter, legs, now: float, far: float) -> None:
        clip = legs.moves.get("melee")
        if clip is None:
            mind.strike_at = math.inf
            return
        goes = max(0.0, min(1.0, (far - 90.0) / clip["travel"]))
        ground = legs.ground is not None and self._may_go(mind, mind.yaw, clip["travel"] * goes) if goes else False
        legs.act([(clip, clip["seconds"], goes if ground else 0.0)])
        begin, end = clip["hits"]
        blow = {"done": False}
        n = max(1, round((end - begin) / 0.03))
        for k in range(n + 1):
            self.world.at(now + begin + (end - begin) * k / n, lambda: self._touch(mind, legs, clip, blow))
        mind.strike_at = now + clip["seconds"] + self.rng.uniform(*AGAIN)
        mind.may_fire = max(mind.may_fire, now + clip["seconds"] + self.rng.uniform(*AFTER_BLOW))
        mind.move_at = max(mind.move_at, now + clip["seconds"])
        log.info("[BANDIT] %s (entity %d) strikes at you from %.1f m", mind.name, mind.thing.number, far / 100)

    def _touch(self, mind: Fighter, legs, clip, blow: dict) -> None:
        """A moment of the blow: he is still in the clip, near enough, and it goes his way."""
        if blow["done"] or legs.clip is not clip or mind.thing.entity.stance.stroll is not legs or mind.thing.number in self.combat.dead:
            return
        feet, (x, y, z) = self.combat.feet(), mind.thing.place
        far = math.dist((x, y), feet[:2])
        wide = WIDE + math.degrees(math.atan2(BODY_WIDE, max(far, 1.0)))
        if far > REACH + BODY_WIDE or abs(feet[2] - z) > TALL or abs(apart(math.degrees(math.atan2(feet[1] - y, feet[0] - x)), mind.yaw)) > wide:
            return
        blow["done"] = True
        damage = mind.blow
        log.info("[BANDIT] %s (entity %d) hits you with a blow: %.0f damage", mind.name, mind.thing.number, damage)
        if self.world.health.current > 0:
            from . import sound                                # ALTA_SOUNDS
            sound.hurt(self.world, "blow")                     # ALTA_BLOW_HEARD: the blow, else the voice only
        from . import hurt_marks                               # ALTA_HURT_MARKS
        hurt_marks.by(self.world, mind.thing.number)
        self.world.hurt(damage, f"struck by {mind.name}", "blow")


def from_env(combat, see: bool) -> Fighters:
    """Called by bandits.from_env when the switch is on."""
    fighters = Fighters(combat, see)
    ground = fighters.land
    if combat.ground is not None and hasattr(ground, "bullet"):
        combat.ground = ground.bullet                # shots know the settlements' ground as well
    log.info("[BANDIT] they move in a fight (ALTA_BANDITS_FIGHT); the ground of the settlements is %s",
             "known" if hasattr(ground, "bullet") else "not known")
    from . import outlanders                         # ALTA_OUTLANDER_ARROWS, _DRAW, _TURNS, _STRING: nothing is hung without
    outlanders.join(fighters)
    return fighters
