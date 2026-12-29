"""Bandits that notice the player, turn to him, aim and shoot (ALTA_BANDITS; needs ALTA_COMBAT and ALTA_PEOPLE=live,pose).

    ALTA_BANDITS=1       they begin when they see him, hear his gun or are hurt, as in the game's own settings
    ALTA_BANDITS=back    they only shoot back: seeing him is not enough

The game decides nothing about them, it only draws what it is told: the server says "this moment of the aiming clip, turned
this way" through the pose it sends anyway (people.Stance), and takes the health off the player (health.py), which the game's
health bar follows.

READ (22 December 2026; printed scripts in emulator_out/swarm2/combat/src, numbers in data/bandits.json, made by
emulator_out/swarm2/npcs/tools/make_shooting.py): damage, bullet speed, how the damage falls with the distance, the pause
between shots and how the aim narrows, for every bandit; how far they see and in what angle (STUI_AISightSettings_Humanoid); that a
bandit warns the others within 25 m; that his hits in the head do not count twice (only a player's do); that a pistol holds 6
rounds, a carbine 5 and a shotgun 2 (AmmoMax of DR_AI_Pistol, DR_AI_Carbine, DR_AI_Shotgun).
INFERRED: that the aim is off by anything up to its half angle; that a shot is heard within 30 m (what the bandits' own guns are heard at).
MADE here: everything marked so below. They walk about near their place with ALTA_BANDITS_WALK (patrol.py) while they are calm, but
do not take cover, come nearer or flee yet.

The flash and the sound are a switch of their own (ALTA_GUNFIRE, gunfire.py). Not shown yet: the bullet. Only the bow man moves when he shoots: for the guns the game has
nothing but clips that are laid over another one (JOLTS), and the server can name one clip at a time."""
from __future__ import annotations

import json
import logging
import math
import os
import random
from dataclasses import dataclass
from pathlib import Path

from . import animal_ways, animals, finish_off, lineup, patrol, people, terrain
from .combat import BODY, GRAVITY, GROUND_GIVES, HEAD, HEAD_TIMES, Shot, _cross, _unit, facing
from .. import switches

log = logging.getLogger("ds.bandits")

DATA = Path(__file__).resolve().parents[2] / "data" / "bandits.json"

SEES_CALM, SEES_ALERT = 3000.0, 25000.0      # units
AHEAD, ASIDE = 30.0, 100.0                   # degrees to each side while calm: sees well, sees at all
ASIDE_SPEED = 0.33                           # how fast he notices somebody at the side
NOTICES_AFTER = 0.5                          # seconds in sight
HEARS, WARNS = 3000.0, 2500.0
FIRST_SHOT = (0.15, 0.35)                    # seconds between "ready" and the first shot

EYE, CHEST = 160.0, 110.0                    # above the feet: where he shoots from and at (MADE: the chest)
READY = 0.5                                  # MADE: seconds from noticing to the gun being up
TURN = 270.0                                 # MADE: degrees a second
FACES = 8.0                                  # MADE: he fires when he is turned to the player this well
FORGETS = 10.0                               # MADE: seconds without seeing him
ARRIVING, RISING = 10.0, 10.0                # MADE: seconds of peace after coming into the world, and after being down
ELITE = 1.6                                  # READ: DamageDealtBonusPercent 60 of the four recipes of tier 5 (Sangre Elite), no other has one

_AI = "/Game/Alta/Animations/AI/"
_P, _C, _B, _S, _W = (_AI + part for part in (
    "Pistol/CLP_CHAR_AI_Pistol_", "Rifle/Carbine/CLP_CHAR_Ai_Carbine_Reload_", "Rifle/Breech/CLP_CHAR_AI_Rifle_Breech_Reload_",
    "Rifle/Shotgun/CLP_CHAR_AI_Shotgun_DblBrl_Reload_", "Bow/CLP_CHAR_AI_Bow_"))
_RIFLE = _AI + "Rifle/CLP_CHAR_AI_Rifle_ADS_"
_LONG = (_RIFLE + "Idle", 1.6667), None
# Clips that hold only the jolt of a shot (READ: AdditiveType 2 in their files), to be laid over another clip. A pose from the server
# is one clip alone: played like that the arms hang out wide (SEEN in run 185440, the rifle man after every shot).
JOLTS = {_RIFLE + "Firing", _P + "ADD_Firing_ADS", _W + "ADD_ADS_Fire"}


@dataclass(frozen=True)
class Hold:
    """How a gun is held: the clip of aiming, the one of firing (None: there is none), and those of reloading as
    (begin, one round each, end), every clip with its seconds."""
    aim: tuple
    fire: tuple | None
    reload: tuple
    rounds: int
    least: float = 0.0                       # seconds from one shot to the next at least, when his recipe does not say it


# The clips and their seconds are READ (emulator_out/swarm2/animals/tools/clip_len.py).
HOLDS = {
    "pistol": Hold((_P + "ADS_Idle", 1.6667), None,
                   ((_P + "Reload_Enter", 1.0), ((_P + "Reload_Loop", 0.8667),), (_P + "Reload_Exit", 0.5)), 6),
    "carbine": Hold(*_LONG, ((_C + "Enter", 1.1), ((_C + "Loop", 1.0),), (_C + "Exit", 0.5)), 5, 0.9),
    "breech": Hold(*_LONG, ((_B + "Enter", 1.5333), ((_B + "Loop", 1.0),), (_B + "Exit", 1.4667)), 1),
    "shotgun": Hold(*_LONG, ((_S + "Enter", 1.3333), ((_S + "Empty01", 0.6667), (_S + "Empty02", 0.6667)), (_S + "Exit", 1.0)), 2),
    "bow": Hold((_W + "ADS_Idle", 1.6667), (_W + "ADS_Fire", 0.4), (None, ((_W + "Reload", 1.6667),), None), 1),
}
COMMON_AIM = (4.0, 1.5, 3.0, 1.0, 2.0, 1.0)  # STUI_AIAccuracy_HumanoidCommon; the snipers' own is not in their files
# The nine pellets of a shotgun bandit, in parts of his Spread: (left, up).
PELLETS = ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (0.75, 0.75), (-0.75, 0.75), (0.75, -0.75), (-0.75, -0.75))

_table: dict = {}


def word() -> str:
    """What ALTA_BANDITS asks for: "" (off), "see" or "back"."""
    text = switches.text("ALTA_BANDITS", "0").strip().lower()
    return {"1": "see", "on": "see", "yes": "see", "true": "see", "back": "back"}.get(text, "")


def table() -> dict:
    if not _table:
        _table.update(json.loads(DATA.read_text(encoding="utf-8")))
    return _table


def apart(a: float, b: float) -> float:
    """From direction b to direction a the short way, in degrees."""
    return (a - b + 180.0) % 360.0 - 180.0


def dealt(name: str) -> float:
    """What the damage he does is multiplied by. Only ALTA_BUNKER_MEN=5 (or a spawn that names him) brings men of tier 5."""
    return ELITE if name.endswith("_t5") else 1.0


class Mind:
    """What one bandit is doing."""

    def __init__(self, thing, row: dict, hold: Hold) -> None:
        self.thing, self.row, self.hold = thing, row, hold
        self.name = people.name_of(thing.key)
        self.home = self.stays = None                         # what he walks about near; where he cannot walk (patrol.py)
        self.shot = Shot(row["damage"] * dealt(self.name), row["speed"], row["near"], row["far"], at_far=row["at_far"])
        self.magazine = row["magazine"] or hold.rounds
        self.rounds = self.magazine
        self.alert = False
        self.noticed = 0.0                   # how much of NOTICES_AFTER has gone by
        self.aimed = 0.0                     # seconds the aim has been narrowing
        self.seen_at = 0.0
        self.may_fire = 0.0                  # not before this time
        self.fired_at = -math.inf            # his last shot

    @property
    def size(self) -> float:
        return self.thing.entity.stance.size

    @property
    def yaw(self) -> float:
        return (self.thing.entity.rotation or (0.0, 0.0, 0.0))[1]

    def eye(self) -> tuple:
        x, y, z = self.thing.place
        return x, y, z + EYE * self.size

    def half_angles(self) -> tuple[float, float]:
        yaw, yaw_least, pitch, pitch_least, yaw_speed, pitch_speed = self.row["aim"] or COMMON_AIM
        return max(yaw_least, yaw - yaw_speed * self.aimed), max(pitch_least, pitch - pitch_speed * self.aimed)


class Bandits:
    """All bandits of one game. `combat` tells it about the player's shots and hits, and knows how a bullet flies."""

    def __init__(self, combat, see: bool = True, rng: random.Random | None = None) -> None:
        self.combat, self.world, self.see = combat, combat.world, see
        self.rng = rng or random.Random()
        self.minds: dict[int, Mind] = {}
        self.peace_until: float | None = None                 # None: the player has not come yet
        self.shots = self.hits = 0
        self._last, self._faults = self.world.clock, set()
        self.walks, self.land = patrol.enabled(), terrain.land() if patrol.enabled() else None
        self.world.at(self.world.clock, self._tick)

    def joined(self) -> None:
        """A kept world (ALTA_WORLD_START): the next game is in, and has the peace of one who has only just come. Who was
        after the player before has lost them. Never called without the switch."""
        self.peace_until = None
        for mind in self.minds.values():
            if mind.alert:
                self.calm(mind, "the one he was after is gone")
        forget = getattr(self.world, "forget_plans", None)
        if forget is not None:                               # a bullet that was still in the air when the game before went
            shots = {c for c in type(self).fire.__code__.co_consts if hasattr(c, "co_code")}       # (the lambda in fire)
            gone = forget(shots)                             # does not land on the one who has only just come (review of
            if gone:                                         # stage 2: it took 30 to 45 health in the arriving peace)
                log.info("[BANDIT] %d shot(s) at the one before were still in the air: they hit nobody", gone)

    # -- the time that goes by --
    def _tick(self) -> None:
        """Every game step. A fault is written down once and does not stop the others, or the next step."""
        self.world.at(self.world.clock, self._tick)           # what is due now comes with the next step
        dt, self._last = self.world.clock - self._last, self.world.clock
        try:
            self.step(dt)
        except Exception as ex:  # noqa: BLE001
            if repr(ex) not in self._faults:
                self._faults.add(repr(ex))
                log.error("[BANDIT] a step could not be worked out: %s: %s", type(ex).__name__, ex)

    def step(self, dt: float) -> None:
        now, health = self.world.clock, self.world.health
        if self.world.player is None or not self.world.reports:
            return
        if self.peace_until is None:
            self.peace_until = now + ARRIVING
        self._count()
        if (health.current <= 0 or getattr(health, "down", False)) and not finish_off.goes_on(health):
            self.peace_until = now + RISING
            for mind in self.minds.values():
                self.calm(mind, "you are down")
            return
        if animals.own_time.since is not None:                # /freezeai
            return
        for mind in self.minds.values():
            self._live(mind, dt, now)

    def _count(self) -> None:
        """Who is here: bandits come (/spawn), die and are taken away."""
        for number in [n for n in self.minds if n not in self.world.things or n in self.combat.dead]:
            del self.minds[number]
        for number, thing in self.world.things.items():
            if number in self.minds or number in self.combat.dead or getattr(thing.entity, "stance", None) is None or lineup.still(thing):
                continue                                      # (lineup.py: /test npcs, they only stand there)
            row = table().get(people.name_of(thing.key))
            if row and self.combat.full_health(thing):
                person = people.table()["people"][people.name_of(thing.key)]
                gun = "breech" if person["gun"] == "named" and person["stance"] == "carbine" else person["stance"]
                self.minds[number] = Mind(thing, row, HOLDS[gun])

    def _live(self, mind: Mind, dt: float, now: float) -> None:
        feet = self.combat.feet()
        x, y, _ = mind.thing.place
        to_him = math.degrees(math.atan2(feet[1] - y, feet[0] - x))
        off = abs(apart(to_him, mind.yaw))
        visible = off <= ASIDE and self.sees(mind, feet)
        if not mind.alert:
            if self.walks:
                self._stroll(mind)
            if not self.see or not visible or now < self.peace_until:
                mind.noticed = 0.0
                return
            mind.noticed += dt * (1.0 if off <= AHEAD else ASIDE_SPEED) * animal_ways.sight_share(self.world)
            if mind.noticed < NOTICES_AFTER:
                return
            self.rouse(mind, "sees you")
        if visible:
            mind.seen_at = now
            mind.aimed += dt
        elif now - mind.seen_at > FORGETS:
            self.calm(mind, "has lost you")
            return
        most = TURN * dt
        yaw = mind.yaw + max(-most, min(most, apart(to_him, mind.yaw)))
        if yaw != mind.yaw:
            self.world.move_thing(mind.thing.number, mind.thing.place, (yaw + 180.0) % 360.0 - 180.0)
        if visible and now >= mind.may_fire and abs(apart(to_him, yaw)) <= FACES and math.dist(mind.eye(), feet) <= mind.shot.far:
            self.fire(mind, feet, now)

    def _stroll(self, mind: Mind) -> None:
        """He has nothing to do: he walks about, and begins anew after somebody disturbed him."""
        stance, frame = mind.thing.entity.stance, self.world.producer.frame_index + 1 + getattr(self.world, "frames_ahead", 0)
        if stance.stroll is not None:
            stance.stroll.give_way(frame, [self.combat.feet()] + [t.place for t in self.world.things.values()
                                                                  if getattr(t.entity, "animal", None) is not None])
        if stance.stroll is not None or stance.busy(frame) or mind.stays == mind.thing.place:
            return
        x, y, _ = mind.thing.place
        if mind.home is None or math.dist(mind.home, (x, y)) > 2 * patrol.RADIUS:
            mind.home = x, y                                  # here he was put
        stance.stroll = patrol.begin(self.world, mind.thing, people.table()["people"][mind.name]["stance"], mind.home, self.land,
                                     self.rng.getrandbits(32))
        mind.stays = None if stance.stroll else mind.thing.place      # no way to go from here: not asked again

    # -- noticing --
    def sees(self, mind: Mind, feet) -> bool:
        """Near enough, and no hill in between."""
        a, b = mind.eye(), (feet[0], feet[1], feet[2] + EYE)
        far = math.dist(a, b)
        if far > (SEES_ALERT if mind.alert else SEES_CALM):
            return False
        ground, steps = self.combat.ground, int(far / 200.0)
        for n in range(1, steps + 1) if ground else ():
            x, y, z = (p + (q - p) * n / (steps + 1) for p, q in zip(a, b))
            low = ground(x, y)
            if low is not None and z < low - GROUND_GIVES:
                return False
        return True

    def rouse(self, mind: Mind, why: str, warn: bool = True) -> None:
        """He takes up his gun, and warns the others near him."""
        if mind.alert:
            return
        now = self.world.clock
        mind.alert, mind.seen_at, mind.aimed = True, now, 0.0
        mind.may_fire = max(mind.may_fire, now + READY + self.rng.uniform(*FIRST_SHOT))
        mind.thing.entity.stance.stand(*mind.hold.aim)
        log.info("[BANDIT] %s (entity %d) %s and takes aim", mind.name, mind.thing.number, why)
        from . import sound                                    # ALTA_SOUNDS
        sound.play(self.world, "Play_VO_NPC_Alert_Short", mind.eye())
        if warn:
            for other in self.minds.values():
                if other is not mind and math.dist(other.thing.place, mind.thing.place) <= WARNS:
                    self.rouse(other, "was warned", warn=False)

    def calm(self, mind: Mind, why: str) -> None:
        if not mind.alert:
            return
        mind.alert, mind.noticed, mind.aimed = False, 0.0, 0.0
        mind.thing.entity.stance.stand(*people.clip_of(people.table()["people"][mind.name]))
        log.info("[BANDIT] %s (entity %d) lowers the gun: %s", mind.name, mind.thing.number, why)

    def heard(self, place) -> None:
        """The player's gun went off there."""
        self._count()
        for mind in list(self.minds.values()):
            if math.dist(mind.thing.place, place) <= HEARS:
                self.rouse(mind, "hears your shot")

    def hurt(self, number: int, seconds: float) -> None:
        """The player hit him, and he flinches for so long."""
        self._count()
        mind = self.minds.get(number)
        if mind:
            mind.may_fire = max(mind.may_fire, self.world.clock + seconds)
            self.rouse(mind, "is hit")

    # -- shooting --
    def directions(self, mind: Mind, feet) -> list[tuple]:
        start, chest = mind.eye(), (feet[0], feet[1], feet[2] + CHEST)
        flight = math.dist(start, chest) / mind.shot.speed
        dx, dy, dz = (q - p for p, q in zip(start, chest))
        dz += GRAVITY * flight * flight / 2                    # he allows for the fall of the bullet
        wide, high = mind.half_angles()
        ahead = facing(math.degrees(math.atan2(dz, math.hypot(dx, dy))) + high * self.rng.uniform(-1, 1),
                       math.degrees(math.atan2(dy, dx)) + wide * self.rng.uniform(-1, 1))
        spread = mind.row["spread"]
        if not spread:
            return [ahead]
        left = _unit(_cross(ahead, (0.0, 0.0, 1.0)))
        up = _unit(_cross(left, ahead))
        return [_unit(tuple(f + spread * (a * l + b * u) for f, l, u in zip(ahead, left, up))) for a, b in PELLETS]

    def fire(self, mind: Mind, feet, now: float) -> None:
        self.shots += 1
        if mind.rounds <= 0:                                   # he has reloaded: before that he may not fire
            mind.rounds = mind.magazine
        ways = self.directions(mind, feet)
        found = [self.combat.trace(mind.eye(), d, mind.shot, [(0, feet, (HEAD, BODY))]) for d in ways]
        hits = [hit for hit, _ in found if hit]
        damage = sum(h.damage / (HEAD_TIMES if h.head else 1.0) for h in hits)      # only a player's hit in the head counts twice
        if hits:
            self.hits += 1
            from . import sound                                # ALTA_SOUNDS; before the damage, and not for one who lies there
            self.world.at(now + min(h.after for h in hits), lambda: self.world.health.current > 0 and sound.hurt(
                self.world, "arrow" if "bow" in mind.name.lower() else "bullet"))
            self.world.at(now + min(h.after for h in hits), lambda: self.world.hurt(
                damage, f"shot by {mind.name}", "arrow" if "bow" in mind.name.lower() else "bullet"))
        misses = [miss[0] for _, miss in found if miss]
        log.info("[BANDIT] %s (entity %d) shoots from %.0f m: %s", mind.name, mind.thing.number, math.dist(mind.eye(), feet) / 100,
                 f"{damage:.0f} damage" if hits else "missed" + (f" by {min(misses) / 100:.1f} m" if misses else ""))
        frame = self._frame()
        if mind.hold.fire:
            mind.thing.entity.stance.play(*mind.hold.fire, frame)
        rate = mind.row["rate"]
        mind.may_fire = now + max(1.0 / rate if rate else mind.hold.least, self.rng.uniform(*mind.row["pause"]))
        gun = getattr(mind.thing.entity, "gunfire", None)
        if gun:                                                # ALTA_GUNFIRE: the flash and the bang
            gun.fire(frame, mind.rounds, mind.magazine, now - mind.fired_at)
            from . import barrel                               # ALTA_GUN_BARREL: the streak of his bullet
            barrel.bandit(self.combat, mind.thing.number, gun, mind.eye(), ways[0], mind.shot.speed, found[0][0])
        mind.fired_at = now
        mind.rounds -= 1
        if mind.rounds <= 0:
            mind.may_fire = max(mind.may_fire, self.reload(mind, now + (mind.hold.fire[1] if mind.hold.fire else 0.3)))

    def reload(self, mind: Mind, when: float) -> float:
        """Plans the clips of reloading. -> when he is done."""
        begin, rounds, end = mind.hold.reload
        own = mind.row["reload"] or (None, None, None)         # his recipe's own seconds, else the clips' own
        clips = [(begin, own[0])] + [(rounds[n % len(rounds)], own[1]) for n in range(mind.magazine)] + [(end, own[2])]
        for clip, seconds in clips:
            if clip:
                seconds = seconds or clip[1]
                self.world.at(when, lambda c=clip[0], s=seconds: self._show(mind, c, s))
                when += seconds
        return when

    def _show(self, mind: Mind, clip: str, seconds: float) -> None:
        if self.minds.get(mind.thing.number) is mind and mind.thing.number not in self.combat.dead:       # a dead man stays down
            mind.thing.entity.stance.play(clip, seconds, self._frame())

    def _frame(self) -> int:
        return max(1, self.world.producer.frame_index + 1) + getattr(self.world, "frames_ahead", 0)


def from_env(combat) -> Bandits | None:
    """The bandits of this join; None without ALTA_BANDITS."""
    asked = word()
    if not asked:
        return None
    if not {"live", "pose"} <= people.words():
        log.warning("[BANDIT] ALTA_BANDITS needs ALTA_PEOPLE=live,pose: they stay peaceful")
        return None
    log.info("[BANDIT] bandits shoot %s", "at who they see" if asked == "see" else "back when they are shot at")
    from . import bandit_fight
    if bandit_fight.enabled():                             # ALTA_BANDITS_FIGHT: they move in a fight
        return bandit_fight.from_env(combat, asked == "see")
    return Bandits(combat, asked == "see")
