"""How bandits fight beyond bandit_fight.py: fanning the hammer, charging, cover, keeping their heads down, doors (swarm 13, 25 December 2026).
NOT SEEN in the game. Needs ALTA_BANDITS_FIGHT. No new clip, script or number: everything is what bandit_fight.py already shows.

    ALTA_BANDIT_TACTICS=fan,charge,cover,suppress,doors      (words; 1 = these five; nothing without it; 1,burn = the five and burn)

  fan       a man with a single-action pistol and a full cylinder empties it at three and a half times the speed, wide of the mark
  charge    within 20 m a shotgunner shouts and runs at the player, stops for his shots from 14 m on, and comes on; the man with the
            single-action pistol does so once, then not for half a minute
  cover     men with a pistol, rifle or shotgun go behind a thick trunk, a house or a big rock that the server knows (cover.py), wait, step
            out to the side, shoot, step back and reload there. Not snipers and bow men (READ). A trunk stops the shots, it does not
            hide the man. Rocks: of the 1,225 known ones 4 are as high as a man, so it is trunks and houses in fact
  suppress  a shot of the player that passes within 4 m counts; after two of them the man goes behind cover at once, and stays there while
            more come; where there is none he moves on at once
  doors     who looks for the player goes to the shut door nearest to where he saw them last, opens it and looks in; it shuts behind him.
            Needs ALTA_DOOR_FOLK=1 (doors.py). Only doors with open ground before them that the server knows: about one in five
  burn      who is on fire stops fighting and runs about (burning_men.py). Has to be named, 1 does not mean it
  crouch    behind his cover the man with a pistol crouches (bandit_crouch.py; with cover). Has to be named. Its clips were never sent

READ (emulator_out/swarm4/game-side/reader/out: DR_AIBehavior_IC_Chase, _IC_Cover, script 138 and the recipes): the numbers marked so.
OURS: which rock or house he takes and how he gets there; that he stands behind it (the clips of crouching are not loaded); that he stops
to shoot in his charge (in the game he fires as he runs, and whether these clips allow it is UNKNOWN). The clip FanHammer is named in the
game's files but was not measured, so his arm keeps the pose of aiming."""
from __future__ import annotations

import logging
import math
import random

from .. import switches
from . import bandit_crouch, foliage, hooks
from .bandit_routes import apart, toward
from .bandits import EYE, FACES, _cross, _unit

log = logging.getLogger("ds.bandit_tactics")

SWITCH, WORDS = "ALTA_BANDIT_TACTICS", ("fan", "charge", "cover", "suppress", "doors")
MORE = ("burn", "crouch")                                         # never meant by "1": each has to be named, also beside it ("1,burn")
ORDER = 60
# --- fan the hammer (READ)
FASTER, HOLDS_FIRST, RINGS = 3.5, 0.3, ((1, 0.5), (2, 1.5), (3, 3.0))
FANS_WITHIN = 2_000.0, 3_000.0
# --- the charge (READ but the last two)
TRIGGER, WAITS, GOAL = 2_000.0, (0.8, 1.2), (150.0, 500.0)
FROM, PISTOL_FROM, PISTOL_CLOSE, GOES_ON, RESTS = 1_400.0, 1_800.0, 1_300.0, (3.0, 5.0), 30.0
SHOUT = "Play_VO_Enemy_AttackCharge"
TOO_NEAR, ENDS = 700.0, 12.0                             # OURS: from here he does not begin one; seconds until he gives it up
# --- cover
SEARCH, KEEPS = 3_000.0, 750.0                           # READ: how far he looks; not nearer to the player than this
COMES_OUT, SA_OUT = (1.5, 3.0), (2.0, 5.0)               # READ: seconds he shows himself
HIDES = 3.0, 6.0                                         # READ for the single-action pistol; OURS for the others
HIDES_FAR = {"pistol": (8.0, 16.0), "shotgun": (15.0, 25.0)}, (5.0, 12.0)          # READ: when the player is farther than he likes
LIKES = {"pistol": 3_500.0, "shotgun": 3_000.0}, 8_000.0                           # READ: the far end of the distance he likes
BLOWN, MANY = 3.0, {"pistol": (8, 16), "carbine": (4, 8), "breech": (4, 8), "shotgun": (2, 6)}      # READ: seconds seen; shots, then another one
AIMS, BEFORE_RELOAD = (0.2, 0.5), (0.75, 1.5)            # READ
LOW, HIGH, BEHIND, TRUNK = 60.0, 150.0, 65.0, 25.0       # OURS: how wide and high a rock must be; how far behind it he stands; the least trunk
STEP, FARTHEST = 170.0, 450.0                            # READ in the clip: one round of walking; OURS: behind a trunk he stands so far at most
FIRST, NEXT = (2.0, 5.0), (6.0, 12.0)                    # OURS: seconds into the fight; after he found none or left one
TREES = 1_500.0                                          # OURS: so far he looks for a trunk (there are many)
LONGEST, SIDESTEPS = 9.0, (1, 2, 3)                      # OURS: seconds on his way to it; rounds of 1.7 m
HOUSE_WAYS, HOUSE_FAR = 12, (400.0, 800.0, 1_300.0)      # OURS: places that are tried round him in a settlement
# --- suppression (READ)
CLOSE, EACH, MOST, KEPT, FALLS, HIDES_AT = 400.0, 0.5, 3.0, 3.0, 1.0, 1.0
# --- doors
DOOR_NEAR, BEFORE_IT, THERE = 1_200.0, (105.0, 135.0, 165.0, 200.0), 70.0      # OURS: from the last sight of the player; from the leaf
REACHES = 260.0                                          # OURS: a step is 1.7 m, so he may end so far from the middle of the leaf
WAITS_THERE = 2.0


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    if switches.is_on(said):
        return frozenset(WORDS)
    named = frozenset(w.strip() for w in said.replace("+", ",").split(","))
    return named & frozenset(WORDS + MORE) | frozenset(WORDS if "1" in named else ())


def _kinds() -> frozenset:
    from . import cover
    return cover.words()


class State:
    """What one man has in mind besides what bandit_fight.Fighter knows."""

    def __init__(self, rng) -> None:
        self.fan = None                                  # which shot of the cylinder comes next, while he fans
        self.turns = [0.0] * len(RINGS)
        self.within = rng.uniform(*FANS_WITHIN)
        self.charge = None                               # None, "waits", "runs"
        self.charge_at = self.rests = self.ends = 0.0
        self.goal = 0.0
        self.stress = self.felt = 0.0
        self.cover = None
        self.cover_at = None                             # when he looks for one
        self.shots = 0
        self.door = None                                 # (the door, where he stands before it, until when he goes there)
        self.asked = False                               # he has looked for a door in this search


class Hiding:
    def __init__(self, spot, until: float, shots: int, trunk=None) -> None:
        self.trunk, self.turn = trunk, None              # the tree or rock he hides behind, None: a house; where his last step goes
        self.stage, self.spot, self.until, self.shots = "to", spot, until, shots
        self.side, self.rounds, self.blown, self.reloads = "", 0, None, None
        self.asked = -math.inf                           # when he was asked last: a fight that ended leaves no hiding behind


class Tactics:
    def __init__(self, fighters, rng=None) -> None:
        self.them, self.combat, self.world = fighters, fighters.combat, fighters.world
        self.rng, self.words = rng or random.Random(), words()
        self.states: dict = {}

    def hang(self) -> None:
        rows = [("fire", self.fire), ("_on_fight", self.on_fight)]
        if "fan" in self.words:
            rows.append(("directions", self.directions))
        if "charge" in self.words:
            rows += [("_move", self.move), ("_runs", self.runs)]
        if "doors" in self.words:
            rows.append(("_on_search", self.on_search))
        for name, fn in rows:
            hooks.on(self.them, name, f"bandits.{name}").add(fn, order=ORDER, name="tactics", kind="around", replace=True)
        if "suppress" in self.words:
            hooks.on(self.combat, "directions", "combat.directions").add(self.passed, order=ORDER, name="suppression", kind="around", replace=True)
        if "burn" in self.words:
            try:
                from . import burning_men
                burning_men.Burning(self.them, self.rng).hang()
            except Exception as ex:  # noqa: BLE001 - the other words stay
                log.warning("[TACTICS] burn is left out: %s: %s", type(ex).__name__, ex)
        try:
            crouches = "crouch" in self.words and "cover" in self.words and bandit_crouch.hang(self)
        except Exception as ex:  # noqa: BLE001
            crouches = False
            log.warning("[TACTICS] crouch is left out: %s: %s", type(ex).__name__, ex)
        if not crouches:
            self.words -= {"crouch"}

    def of(self, mind) -> State:
        """His state; a new one for every fight."""
        number = mind.thing.number
        row = self.states.get(number)
        if row is None or row[0] is not mind:
            if len(self.states) > 200:
                self.states = {n: r for n, r in self.states.items() if self.them.minds.get(n) is r[0]}
            row = self.states[number] = mind, State(self.rng)
        return row[1]

    # -- shooting --
    def fire(self, go, mind, feet, now: float) -> None:
        st, single = self.of(mind), "sapistol" in mind.name
        if (single and st.charge is None and mind.legs is not None and mind.legs.still
                and self._may_charge(mind, st, mind.legs, now, math.dist(mind.thing.place, feet))):
            st.charge, st.charge_at = "waits", now + self.rng.uniform(*WAITS)
            mind.move_at, mind.may_fire = st.charge_at, st.charge_at + 0.5       # READ: he needs all his rounds for it, so he does not shoot first
            return
        if "fan" in self.words and single and st.fan is None:
            full = mind.rounds <= 0 or mind.rounds >= mind.magazine
            if full and mind.seen_at == now and math.dist(mind.thing.place, feet) <= st.within:      # READ
                st.fan, st.turns = 0, [self.rng.uniform(0.0, 360.0) for _ in RINGS]
                mind.may_fire = now + HOLDS_FIRST
                from . import sound                      # ALTA_SOUNDS
                sound.play(self.world, "Play_VO_NPC_Alert_Short", mind.eye())
                log.info("[BANDIT] %s (entity %d) fans the hammer", mind.name, mind.thing.number)
                return
        go(mind, feet, now)
        st.shots += 1
        if st.fan is not None:
            st.fan += 1
            if mind.rounds > 0:
                mind.may_fire = now + 1.0 / ((mind.row["rate"] or 1.0) * FASTER)
            else:
                st.fan, st.within = None, self.rng.uniform(*FANS_WITHIN)
        if st.charge == "runs":
            mind.moves_first, mind.move_at = False, now
            if single and st.rests <= now and math.dist(mind.thing.place, feet) <= PISTOL_CLOSE:      # READ: a few seconds more, then he rests
                st.ends = min(st.ends, now + self.rng.uniform(*GOES_ON))
                st.rests = now + RESTS

    def directions(self, go, mind, feet) -> list:
        out = go(mind, feet)
        st = self.of(mind)
        if st.fan is None or not out:
            return out
        n, ring = st.fan, 0
        while ring < len(RINGS) - 1 and n >= RINGS[ring][0]:
            n, ring = n - RINGS[ring][0], ring + 1
        count, degrees = RINGS[ring]
        size, angle = math.tan(math.radians(degrees)), math.radians(360.0 / count * n + st.turns[ring])
        ahead = out[0]
        left = _unit(_cross(ahead, (0.0, 0.0, 1.0)))
        up = _unit(_cross(left, ahead))
        return [_unit(tuple(f + size * (math.cos(angle) * l + math.sin(angle) * u) for f, l, u in zip(ahead, left, up)))]

    # -- the charge --
    def _charges(self, mind) -> bool:
        return mind.gun == "shotgun" or "sapistol" in mind.name

    def _may_charge(self, mind, st, legs, now, far: float) -> bool:
        ready = mind.gun == "shotgun" or now >= st.rests and mind.rounds in (0, mind.magazine)
        return ("charge" in self.words and self._charges(mind) and ready and TOO_NEAR < far <= TRIGGER and st.cover is None and legs.ground is not None
                and self.stress(st) < HIDES_AT and self.them._inside(mind, mind.there))

    def move(self, go, mind, legs, now, look: float, far: float) -> None:
        st = self.of(mind)
        if not self._charges(mind) or mind.sniper or legs.ground is None or st.cover is not None:
            return go(mind, legs, now, look, far)
        if st.charge == "runs":
            if far > st.goal + 60.0 and now < st.ends and self.them._inside(mind, mind.there):
                return self._sets_off(mind, legs, st, now)
            self._over(mind, st, now)
        if self._may_charge(mind, st, legs, now, far):
            if st.charge is None:
                st.charge, st.charge_at = "waits", now + self.rng.uniform(*WAITS)
            if now < st.charge_at:
                mind.move_at = st.charge_at
                return None
            st.charge, st.goal, st.ends = "runs", self.rng.uniform(*GOAL), now + ENDS
            if mind.gun == "shotgun":                    # READ: only his recipe has the shout
                from . import sound
                sound.play(self.world, SHOUT, mind.eye())
            log.info("[BANDIT] %s (entity %d) charges from %.0f m", mind.name, mind.thing.number, far / 100)
            return self._sets_off(mind, legs, st, now)
        if st.charge is not None:
            self._over(mind, st, now)
        return go(mind, legs, now, look, far)

    def _over(self, mind, st, now) -> None:
        st.charge = None
        if mind.gun != "shotgun":                        # READ: the shotgunner never rests
            st.rests = max(st.rests, now + RESTS)

    def _sets_off(self, mind, legs, st, now) -> None:
        mind.goal_since = mind.steers = None
        mind.runs_to, mind.runs_until = st.goal, st.ends
        mind.move_at = now + 0.2
        legs.run()

    def runs(self, go, mind, legs, now, there, far: float) -> float:
        st = self.of(mind)
        look = go(mind, legs, now, there, far)
        if st.charge == "runs":
            reach = FROM if mind.gun == "shotgun" else PISTOL_FROM
            if far <= reach and now >= mind.may_fire and mind.seen_at == now:
                legs.halt()                              # he ends his step, fires, and `fire` lets him go on
            if now >= st.ends:
                self._over(mind, st, now)
                legs.halt()
        return look

    # -- keeping his head down --
    def passed(self, go, shot, wide) -> list:
        """Around combat.directions: the player's shots, and whom they pass."""
        out = go(shot, wide)
        try:
            start, now = self.combat.eye(), self.world.clock
            for mind in self.them.minds.values():
                if mind.alert and not mind.sniper and mind.gun != "bow" and any(self._near(start, way, mind) for way in out):
                    st = self.of(mind)
                    st.stress, st.felt = min(MOST, self.stress(st) + EACH), now
                    if st.stress >= HIDES_AT:
                        mind.move_at = min(mind.move_at, now)
                        if "cover" in self.words and st.cover is None:
                            st.cover_at = min(now if st.cover_at is None else st.cover_at, now)
        except Exception as ex:  # noqa: BLE001 - a shot must never fail for this
            log.warning("[BANDIT] nobody felt the shot: %s: %s", type(ex).__name__, ex)
        return out

    @staticmethod
    def _near(start, way, mind) -> bool:
        x, y, z = mind.thing.place
        d = x - start[0], y - start[1], z + 100.0 - start[2]
        along = sum(a * b for a, b in zip(d, way))
        return 0.0 < along < 10_000.0 and math.sqrt(max(0.0, sum(a * a for a in d) - along * along)) <= CLOSE

    def stress(self, st) -> float:
        return max(0.0, st.stress - FALLS * max(0.0, self.world.clock - st.felt - KEPT))

    # -- cover --
    def _can(self, mind, legs) -> bool:
        return ("cover" in self.words and mind.gun != "bow" and not mind.sniper and legs.ground is not None
                and getattr(self.combat, "cover", None) is not None)

    def on_fight(self, go, mind, legs, now, feet, to_him, far, visible) -> float:
        st = self.of(mind)
        if not self._can(mind, legs):
            return go(mind, legs, now, feet, to_him, far, visible)
        if st.cover is not None and not 0.0 <= now - st.cover.asked <= 6.0:
            st.cover = None
        if st.cover is None:
            if st.cover_at is None:
                st.cover_at = now + self.rng.uniform(*FIRST)
            pressed = self.stress(st) >= HIDES_AT
            wants = pressed or st.charge is None and (mind.gun != "shotgun" or far > TRIGGER)
            if now >= st.cover_at and wants and far > KEEPS and legs.doing in ("stand", "walk", "run") and st.fan is None:
                st.cover_at = now + self.rng.uniform(*NEXT)
                spot = self._find(mind, feet if visible else mind.there or feet)
                if spot is not None:
                    st.cover, st.charge = Hiding(spot[0], now + LONGEST, st.shots + self.rng.randint(*MANY[mind.gun]), spot[1]), None
                    st.cover.asked = now
                    mind.goal_since = mind.steers = None
                    log.info("[BANDIT] %s (entity %d) goes behind cover %.0f m away", mind.name, mind.thing.number,
                             math.dist(mind.thing.place[:2], spot[0]) / 100)
            if st.cover is None:
                return go(mind, legs, now, feet, to_him, far, visible)
        return self._hides(go, mind, legs, st, now, feet, to_him, far, visible)

    def _leaves(self, mind, st, now, legs) -> None:
        st.cover, st.cover_at = None, now + self.rng.uniform(*NEXT)
        bandit_crouch.rise(legs)
        mind.until, mind.move_at = 0.0, now
        legs.halt()

    def _hides(self, go, mind, legs, st, now, feet, to_him, far, visible) -> float:
        hide, there = st.cover, feet if visible else mind.there or feet
        hide.asked = now
        look = toward(mind.thing.place, there)
        if legs.doing == "act":
            return look
        if far <= KEEPS * 0.8 or now - mind.seen_at > 30.0:       # he is upon him, or has gone
            self._leaves(mind, st, now, legs)
            return go(mind, legs, now, feet, to_him, far, visible)
        single = "sapistol" in mind.name
        if hide.stage == "to":
            left = math.dist(mind.thing.place[:2], hide.spot)
            if hide.turn is not None or left <= 200.0:
                legs.halt()
                if not legs.still:
                    return mind.yaw if hide.turn is None else hide.turn
                if self._hidden(mind.thing.place, there, bandit_crouch.tall(self, mind)):
                    hide.stage, hide.until = "hide", now + self._time(mind, far)
                    return look
                if hide.turn is None:                    # a run ends where its round ends: one step puts him right behind it
                    hide.turn, hide.until = self._last_step(mind, hide, there), now + 4.0
                elif abs(apart(hide.turn, mind.yaw)) < 2.0:
                    legs.walk("ahead", 1)
                    hide.until = now + 1.5
                    return hide.turn
                if hide.turn is None or now >= hide.until:
                    self._leaves(mind, st, now, legs)
                    return look
                return hide.turn
            if now >= hide.until:
                self._leaves(mind, st, now, legs)
                return look
            turn = self.them._steer(mind, hide.spot, now)
            if turn is None:
                legs.halt()
                if now - mind.goal_since > 1.5:
                    self._leaves(mind, st, now, legs)
                return mind.yaw
            return self.them._run_or_turn(legs, mind, turn)
        if hide.stage in ("hide", "back"):
            if hide.stage == "back":
                if not legs.still:
                    return look
                hide.stage, hide.until = "hide", now + self._time(mind, far)
            hide.blown = None if not visible or self._hidden(mind.thing.place, feet, bandit_crouch.tall(self, mind)) else hide.blown or now
            if hide.blown is not None:                   # seen where he hides: he shoots, and does not stay
                bandit_crouch.rise(legs)
                if now - hide.blown > BLOWN:
                    self._leaves(mind, st, now, legs)
                    return go(mind, legs, now, feet, to_him, far, visible)
                self._shoots(mind, look, feet, now)
                return look
            bandit_crouch.lower(self, mind, legs)
            if mind.magazine > 1 and mind.rounds <= 0.4 * mind.magazine and legs.still:
                if hide.reloads is None:
                    hide.reloads = now + self.rng.uniform(*BEFORE_RELOAD)
                elif now >= hide.reloads:
                    hide.reloads = None
                    self._reloads(mind, legs, now)
                    hide.until = max(hide.until, mind.may_fire)
                return look
            if now < hide.until or self.stress(st) >= HIDES_AT or not legs.still:
                return look
            bandit_crouch.rise(legs)
            if st.shots >= hide.shots or not self._steps_out(mind, legs, hide, there, look, far):
                self._leaves(mind, st, now, legs)
                return go(mind, legs, now, feet, to_him, far, visible)
            hide.stage = "out"
            hide.until = now + hide.rounds + self.rng.uniform(*(SA_OUT if single else COMES_OUT))
            mind.may_fire = max(mind.may_fire, now + self.rng.uniform(*AIMS))
            return look
        # he is out
        if visible and self._shoots(mind, look, feet, now):
            return look
        if legs.still and (now >= hide.until and st.fan is None or self.stress(st) >= HIDES_AT or mind.magazine > 1 and mind.rounds <= 1 and st.fan is None):
            back = "left" if hide.side == "right" else "right"
            if not self.them._may_go(mind, look + (-90.0 if back == "left" else 90.0), 170.0 * hide.rounds * mind.size, far):
                self._leaves(mind, st, now, legs)
                return look
            legs.walk(back, hide.rounds)
            hide.stage = "back"
        return look

    def _time(self, mind, far: float) -> float:
        if far <= LIKES[0].get(mind.gun, LIKES[1]):
            return self.rng.uniform(*HIDES)
        return self.rng.uniform(*HIDES_FAR[0].get(mind.gun, HIDES_FAR[1]))

    def _shoots(self, mind, look: float, feet, now: float) -> bool:
        if now < mind.may_fire or abs(apart(look, mind.yaw)) > FACES or math.dist(mind.eye(), feet) > mind.shot.far:
            return False
        self.them.fire(mind, feet, now)
        return True

    def _reloads(self, mind, legs, now: float) -> None:
        """The clips of bandit_fight.fire's reloading, for the rounds that are missing."""
        begin, rounds, end = mind.hold.reload
        own = mind.row["reload"] or (None, None, None)
        clips = [(clip[0], seconds or clip[1]) for clip, seconds in
                 [(begin, own[0])] + [(rounds[n % len(rounds)], own[1]) for n in range(mind.magazine - max(0, mind.rounds))] + [(end, own[2])] if clip]
        if not bandit_crouch.reloads(legs, sum(s for _, s in clips)):
            legs.act([({"clip": clip, "seconds": s}, s, 0.0) for clip, s in clips])
        mind.rounds, self.of(mind).fan = mind.magazine, None
        mind.may_fire = max(mind.may_fire, now + sum(s for _, s in clips) + self.rng.uniform(*AIMS))

    def _hidden(self, p, there, size: float = 1.0) -> bool:
        a = p[0], p[1], self.them.land(*p[:2]) + EYE * size
        return self.combat.cover.meets(a, (there[0], there[1], there[2] + EYE), _kinds()) is not None

    def _last_step(self, mind, hide, there) -> float | None:
        """The direction of one step (1.7 m) that ends in the shadow of his trunk, or None."""
        t, (x, y, _) = hide.trunk, mind.thing.place
        if t is None:
            return None
        away, step = toward(there, (t.x, t.y)), STEP * mind.size
        c, s = math.cos(math.radians(away)), math.sin(math.radians(away))
        along, aside = (x - t.x) * c + (y - t.y) * s, -(x - t.x) * s + (y - t.y) * c
        if abs(aside) >= step:
            return None
        lean = math.degrees(math.asin(-aside / step))
        for turn in sorted((lean, 180.0 - lean), key=lambda a: abs(along + step * math.cos(math.radians(a)) - t.radius - 150.0)):
            end = along + step * math.cos(math.radians(turn))
            if t.radius + 45.0 < end < t.radius + FARTHEST and self.them._may_go(mind, away + turn, step):
                return away + turn
        return None

    def _find(self, mind, there) -> tuple | None:
        """(the nearest place behind something that hides him from there, the trunk or rock, None: a house), or None."""
        from . import cover
        kinds, land, (x, y), tall = cover.words(), self.them.land, mind.thing.place[:2], bandit_crouch.tall(self, mind)
        me, far, rows = there[:2], math.dist(there[:2], (x, y)), []
        places = foliage.load()
        if "rocks" in kinds and places is not None:
            for t in places.around(x, y, SEARCH, "rock"):
                radius = t.radius * cover.SOLID
                if radius < LOW or t.z + t.height / 2 * cover.SOLID < land(t.x, t.y) + HIGH * tall / mind.size:
                    continue
                a = math.radians(toward(me, (t.x, t.y)))
                back = t.radius + BEHIND                 # outside its whole box, where bandit_fight.py lets him go
                rows.append(((t.x + back * math.cos(a), t.y + back * math.sin(a)), t))
        if "trees" in kinds and places is not None:
            for t in places.around(x, y, TREES, "tree"):
                if t.radius >= TRUNK:
                    a = math.radians(toward(me, (t.x, t.y)))
                    back = t.radius + 150.0              # so that a step in any direction still ends behind it
                    rows.append(((t.x + back * math.cos(a), t.y + back * math.sin(a)), t))
        inside = getattr(land, "_inside", None)
        if "houses" in kinds and inside is not None and inside(x, y) is not None:
            rows += [((x + r * math.cos(math.tau * k / HOUSE_WAYS), y + r * math.sin(math.tau * k / HOUSE_WAYS)), None)
                     for r in HOUSE_FAR for k in range(HOUSE_WAYS)]
        good = []
        for p, t in rows:
            off, gap = math.dist(p, (x, y)), math.dist(p, me)
            if gap >= KEEPS and off <= SEARCH and gap > far - 1_500.0 and self.them._inside(mind, p):
                good.append((off + max(0.0, far - gap), p, t))
        for _, p, t in sorted(good, key=lambda row: row[0]):
            if (all(land.usable(p[0] + dx, p[1] + dy) for dx, dy in ((0, 0), (60, 0), (-60, 0), (0, 60), (0, -60)))
                    and all(math.dist(p, (a, b)) >= clear for a, b, clear in self._others(mind)) and self._hidden(p, there, tall)):
                return p, t
        return None

    def _others(self, mind) -> list:
        """Whoever goes or stands there already, and where the others hide."""
        spots = [(*t.place[:2], 90.0) for t in self.world.things.values() if t is not mind.thing]
        return spots + [(*st.cover.spot, 120.0) for other, st in self.states.values()
                        if other is not mind and st.cover is not None and self.them.minds.get(other.thing.number) is other]

    def _steps_out(self, mind, legs, hide, there, look: float, far: float) -> bool:
        """To the side from which he sees the player, by as few steps as will do."""
        sides = [("right", 90.0), ("left", -90.0)]
        self.rng.shuffle(sides)
        x, y, _ = mind.thing.place
        for rounds in SIDESTEPS:
            for side, turn in sides:
                a, long = math.radians(look + turn), 170.0 * rounds * mind.size
                p = x + long * math.cos(a), y + long * math.sin(a)
                if self._hidden(p, there, mind.size) or not self.them._may_go(mind, look + turn, long, far):
                    continue
                hide.side, hide.rounds = side, rounds
                legs.walk(side, rounds)
                return True
        return False

    # -- doors --
    def on_search(self, go, mind, legs, now, feet, to_him, far, visible) -> float:
        st = self.of(mind)
        if mind.until or legs.ground is None or mind.sniper:
            if mind.until:
                st.asked, st.door = False, None
            return go(mind, legs, now, feet, to_him, far, visible)
        if not st.asked:
            st.asked, st.door = True, self._door(mind, now)
        if st.door is None or legs.doing == "act":
            return go(mind, legs, now, feet, to_him, far, visible)
        door, spot, until, came = st.door
        here = mind.thing.place[:2]
        left, middle = math.dist(here, spot), door.middle(0.0)
        if came is not None:                             # he stands before it, has opened it and looks in
            if now - came < WAITS_THERE:
                door.alone = now                         # doors._folk shuts it when nobody has been at it for a second
                return toward(here, middle)
        elif math.dist(here, middle[:2]) <= REACHES:
            legs.halt()
            if not legs.still or abs(apart(toward(here, middle), mind.yaw)) > 30.0:
                return toward(here, middle)
            st.door = door, spot, until, now
            opens = switches.on("ALTA_DOOR_FOLK") and not door.open and self.world.doors.there(door)
            log.info("[BANDIT] %s (entity %d) is at the door %s%s", mind.name, mind.thing.number, door.key, " and opens it" if opens else "")
            if opens:
                self.world.doors.swing(door, True, auto=True)
                door.alone = now
            return toward(here, middle)
        elif now < until and left > THERE:
            turn = self.them._steer(mind, spot, now)
            if turn is not None:
                if left < 340.0 and legs.doing != "run":     # the last steps with the gun up: a run ends anywhere
                    if legs.still and abs(apart(turn, mind.yaw)) < 12.0:
                        legs.walk("ahead", 1)
                    return turn
                if left < 340.0:
                    legs.halt()
                    return turn
                return self.them._run_or_turn(legs, mind, turn)
            legs.halt()
            if now - mind.goal_since < 2.0:
                return mind.yaw
        st.door, mind.there = None, (*here, mind.thing.place[2])     # he looks round here, and then goes home
        return go(mind, legs, now, feet, to_him, far, visible)

    def _door(self, mind, now: float) -> tuple | None:
        doors, there, land = getattr(self.world, "doors", None), mind.there, self.them.land
        rows = []
        for door in list(doors.by_number.values()) if doors is not None and there is not None else ():
            if door.swings or door.bars or door.built or door.open:
                continue
            mx, my, _ = door.middle(0.0)
            far = math.dist((mx, my), there[:2])
            if far > DOOR_NEAR or not self.them._inside(mind, (mx, my)):
                continue
            for side in (0.0, 180.0):                    # the leaf lies along +Y: before and behind it is along +X
                a = math.radians(door.shut + side)
                spot = next(((mx + d * math.cos(a), my + d * math.sin(a)) for d in BEFORE_IT
                             if land.usable(mx + d * math.cos(a), my + d * math.sin(a))), None)
                if spot is not None:
                    rows.append((far, math.dist(spot, mind.thing.place[:2]), spot, door))
        if not rows:
            return None
        far, _, spot, door = min(rows, key=lambda row: row[:2])
        log.info("[BANDIT] %s (entity %d) goes to look at the door %s, %.0f m from where he saw you", mind.name, mind.thing.number, door.key, far / 100)
        return door, spot, now + 20.0, None


def hang(fighters, rng=None) -> Tactics | None:
    """HOOK combat.from_env, behind cover.hook: his cover is what cover.py knows. None without the switch."""
    if not words() or fighters is None:
        return None
    if not hasattr(fighters, "_home_now"):
        log.warning("[BANDIT] %s needs ALTA_BANDITS_FIGHT=1: nothing of it", SWITCH)
        return None
    made = fighters.tactics = Tactics(fighters, rng)
    made.hang()
    if "cover" in made.words and getattr(fighters.combat, "cover", None) is None:
        log.warning("[BANDIT] nobody takes cover: ALTA_COVER is off")
    if "doors" in made.words and not switches.on("ALTA_DOOR_FOLK"):
        log.warning("[BANDIT] nobody opens a door: ALTA_DOOR_FOLK is off")
    log.info("[BANDIT] tactics: %s", ", ".join(w for w in WORDS + MORE if w in made.words))
    return made
