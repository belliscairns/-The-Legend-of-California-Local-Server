"""Riding so that it looks like riding (24 December 2026). Needs ALTA_MOUNTS=1, whose keys and rules (mounts.py) stay.

  ALTA_RIDE=1           the horse is under the rider, goes at a horse's speed, looks where he looks. Only forms the game has taken before.
  ALTA_RIDE_SIZE=0.65   how big the ridden horse is drawn. 1 = as big as it is.
  ALTA_RIDE_LEAD=0      seconds the horse is drawn further ahead (it runs behind him) or, with a minus, less far ahead (it runs before him).
  ALTA_RIDE_SIT=1       the rider's body sits and the hands ride: words of the animation script (9). The form is SEEN, these words are not.
  ALTA_RIDE_QUIET=1     no footsteps of the rider's own (script 35 loses its bit "a player"). NOT SEEN.
  ALTA_RIDE_PARENT=1    the horse hangs on the rider's body (Movement member 1): no lag at all. NEVER SENT.
  ALTA_RIDE_MOUNTER=1   the horse's own script is told who rides it (118, member 41). NEVER SENT.
  ALTA_RIDE_PART=<bits> the rider's part of the horse's script (936) with these bits, hexadecimal. NEVER SENT. See PART below.
Without ALTA_RIDE all of it is off and mounts.py does what it did, to the byte.

WHAT WAS WRONG ("the view stays beside the horse"). READ in the code: nothing of the ride was ever sent. The rider's own body went on
walking at 600; the horse was put at the place the game reports, 3 to 4 times a second, so it hopped after him; its look followed
only the way he had gone; it played its standing clip; and since ALTA_SOLID a horse pushes him out of itself, 40 units a frame.

HOW IT WORKS NOW. The game moves the rider's body with script 12, which knows no horse. So the rider keeps moving himself, only faster
(member 22, StandingMaxSpeed), and the horse is drawn where he WILL be: the game shows everything of the server's `RewindSeconds` late
(MEASURED: 0.19 s in six of the owner's runs), so a message of frame F has to say where he is at F + 0.19 s. That place is his
own input, added up (62.5 a second), pulled to each report.
  What cannot be hidden this way: at a sudden start, stop or turn the guess is wrong for 0.19 s; at 750 a second up to 140 units.
  Hence the slow start (READ DR_Horse state 357 [10]: 3 s to the full speed) and ALTA_RIDE_PARENT, which has no lag.

SPEEDS (READ DR_Horse states 88 to 91): horse 750, at a sprint 950; mule 650, 850; times the star of its speed, and the shoes at a gallop.
The steps of the start and the size are OURS. THE SIZE: the original lifts the eye (First Person Attachment on GS_HorseMount). With
SEEN forms the eye stays 160 above the ground, which is the back of a full-size horse: one would look out of its neck. At 0.65 its
back is at 101 and its ears at 127, so the view is the original's: down along the neck, between the ears.

THE PART (936, made by DR_Horse state 18 on the rider; 43 bits, 11 members in Simulated form, MEASURED). Bits, one step a run:
  4            only "there is a rider" (bit 2)
  8000000084   and the reins in his right hand at a gallop (READ states 9, 29 to 32: bit 7 the getting on is over, bit 39 HoldReins;
               two ropes to the horse's bit). Bit 39 goes out only while he gallops, as in the game (which keeps it 2 s longer).
               The body and the view stay as they are: this step moves nobody
  64           and what it asks of the mover (5, 6: sit fast on GS_HorseMount, view there): the server then moves the horse
               Bit 6 itself NEVER goes out, whatever the setting says: it is the link "Data" of the mover with a record that is not
               sent (the same link as bit 10 of the glider's 382), and nothing in the script hangs on it. 64 is sent as 24.
  Bit 3 (6c, ec) asks script 9 for the riding words. READ: that script's state 125 has to listen (its bits 112 to 117), which this
  server does not send, so bit 3 is expected to show nothing: ALTA_RIDE_SIT is the way to the sitting pose. Bits 21 to 23, not bit 7,
  give IHorseRiding; only script 903 asks for it, and the body does not carry it.
THE MOUNTER (118, member 41) shows nothing by itself (READ): what asks for it hangs on bit 5 of 118, which is off while he rides, or on
bits that are not sent. The reins at the saddle's horn hang on bit 46 of 118 (sent as "held", so none are drawn).
When it holds the body to the horse the body follows the horse, so then the server moves the horse from the keys (`leads`)."""
from __future__ import annotations

import logging
import math
import os

from . import footing, horses, mounts
from .mounts import DISMOUNTING, MOUNTING, OFF, RIDING
from .. import switches

log = logging.getLogger("ds.saddle")

DT = 0.016                                               # a frame of the game
SPEEDS = {"horse": (750.0, 950.0), "mule": (650.0, 850.0)}            # READ
FASTEST = 1600.0                                         # OURS: whatever the stars and shoes say
STAGES, STAGE_AT, STOOD = (0.45, 0.75, 1.0), (0.0, 0.7, 1.5), 0.25     # OURS: shares of the speed, when, and after what rest anew
WALK_ONLY = 113.5                                        # READ: the walking clip's own speed (/gait walk)
SIZE = 0.65                                              # OURS, see above
MOST_AHEAD = 0.6                                         # seconds the place is guessed ahead at most
TURNS = 240.0                                            # OURS: degrees a second
ASIDE = 170.0                                            # OURS: how far the horse steps away from him who gets off
JUMP, JUMP_UP, GRAVITY = 20, 500.0, 1500.0               # body_anim.JUMP; READ: the player's own jump
SNAP = 1500.0                                            # further off than this he was put somewhere else
DEEP, SHORE = -100.0, -40.0                              # ground so low is sea to swim in; the last ground a horse is left on
MOVER, MOVER_MEMBERS, MAX_SPEED = 12, 38, 22             # DR_CharacterMover, Simulated: StandingMaxSpeed
ANIMATION, ANIMATION_MEMBERS = 9, 67
CHARACTER_STATE, MOVEMENT_STATE, HORSE_MOUNT, HORSE_STATE, ON_HORSE = 5, 14, 10, 11, 62
GALLOP_RATE = 8                                          # of 9, a chaser. READ 936 action 53: Chaser(0.3, 0.5, 1) as the gallop begins
JUMPS_OFF = 700.0                                        # READ 936 action 44: faster than this he gets off on the move
STEPS, STEPS_IS_PLAYER = 35, 1 << 30                     # DR_Footsteps, body_sounds.py
MOUNTER = 41                                             # of 118, Remote
PART, PART_SHAPE, PART_INSTANCE = 936, (43, 11), 1907    # free between gun_arms.py (1902), torch.py (1903 to 1905) and the party (1910)
PART_STATE, PART_SOURCE, PART_COMPLETE = 2, 3, 5         # its MountState, SourceEnt, MountComplete
PART_SEATED, PART_REINS = 1 << 7, 1 << 39                                     # its states 9 "the getting on is over" and 29 "if HoldReins"
PART_NEVER = 1 << 6                                      # the second bit of its state 3: a link with a record behind it, see THE PART
FALLS = 0.5, 0.8                                         # READ: the rider's share of a fall, the horse's
HOOVES = {"gallop": ("AAE_FS_Horse_Gallop_LF", "AAE_FS_Horse_Gallop_RB"),
          "canter": ("AAE_FS_Horse_Canter_LF", "AAE_FS_Horse_Canter_RB")}
NOT_TWICE = 0.16                                         # seconds between two hoof beats: sound.py has few voices

_now: "Saddle | None" = None                             # of this join, for the hook in health.py


def _on(name: str) -> bool:
    return mounts._on(switches.text(name))


def enabled() -> bool:
    return _on("ALTA_RIDE")


def size() -> float:
    try:
        return min(1.5, max(0.3, switches.number("ALTA_RIDE_SIZE", SIZE)))
    except ValueError:
        return SIZE


def more_lead() -> float:
    try:
        return min(0.4, max(-0.4, switches.number("ALTA_RIDE_LEAD", 0.0)))
    except ValueError:
        return 0.0


def part_bits() -> int:
    try:
        return int(switches.text("ALTA_RIDE_PART") or "0", 16) & (1 << PART_SHAPE[0]) - 1
    except ValueError:
        return 0


def wrap(a: float) -> float:
    return (a + 180.0) % 360.0 - 180.0


def smooth(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


class Path:
    """Where the rider is, frame by frame: his keys added up, and pulled to what the game reports."""
    turns = TURNS                                        # horse_rules.py: more with the stars of its agility

    def __init__(self, place, yaw: float, frame: int = 0) -> None:
        self.x, self.y, self.z = place
        self.view = self.yaw = yaw                       # where he looks; where the horse looks
        self.frame, self.late, self.more = frame, 0.19, more_lead()
        self.vx = self.vy = self.turn = 0.0              # smoothed: units and degrees a second
        self.back = False                                # it steps backwards
        self.share = 1.0                                 # how much of what the keys ask for he really gets (a wall: nothing)
        self.above = 0.0                                 # a bridge or a floor above the land
        self.hop_at: int | None = None
        self.leads, self._strayed = False, 0
        self._err = (0.0, 0.0)
        self._asked, self._from, self._moved = [0.0, 0.0], (self.x, self.y), False

    @staticmethod
    def land(x: float, y: float) -> float | None:
        from .terrain import land
        ground = land()
        return None if ground is None or ground.at(x, y) is None else footing.fine(ground, x, y)

    def keys(self, frame: int, view: float, forward: float, right: float, speed: float, late: float, jump: bool) -> None:
        """One input command. forward and right: from -1 to 1."""
        dt = min(0.25, max(1, frame - self.frame) * DT) if self.frame else DT
        self.frame = frame
        if late > 0.0:
            self.late += (min(MOST_AHEAD, late) - self.late) * 0.05
        size_ = max(1.0, math.hypot(forward, right))
        c, s = math.cos(math.radians(view)), math.sin(math.radians(view))
        ax, ay = (forward * c - right * s) / size_ * speed, (forward * s + right * c) / size_ * speed
        moving = bool(forward or right)
        if not moving:
            self.share = 1.0
            self._moved = False
        self._asked[0] += ax * dt
        self._asked[1] += ay * dt
        ax, ay = ax * self.share, ay * self.share
        x, y = self.x + ax * dt, self.y + ay * dt
        if self.leads and not self._may(x, y):
            x, y, ax, ay = self.x, self.y, 0.0, 0.0
        soft = 1.0 - math.exp(-dt / 0.15)
        ex, ey = self._err[0] * soft, self._err[1] * soft
        self._err = self._err[0] - ex, self._err[1] - ey
        self.x, self.y = x + ex, y + ey
        near = 1.0 - math.exp(-dt / 0.08)
        self.vx += (ax - self.vx) * near
        self.vy += (ay - self.vy) * near
        # The way it looks: his view, a little to the side he goes to; backwards it keeps looking ahead.
        self.back = forward < 0
        lean = math.degrees(math.atan2(-right if self.back else right, abs(forward))) if moving else 0.0
        to = wrap(view + max(-45.0, min(45.0, lean)) - self.yaw)
        step = max(-self.turns * dt, min(self.turns * dt, to))
        self.yaw = wrap(self.yaw + step)
        self.turn += (step / dt - self.turn) * near
        self.view = view
        if jump and self.hop_at is None:
            self.hop_at = frame
        elif self.hop_at is not None and (frame - self.hop_at) * DT > 2 * JUMP_UP / GRAVITY:
            self.hop_at = None

    def _may(self, x: float, y: float) -> bool:
        here, there = self.land(self.x, self.y), self.land(x, y)
        far = math.hypot(x - self.x, y - self.y)
        return here is None or (there is not None and there > SHORE and there - here <= max(1.0, 1.2 * far))

    def report(self, place) -> bool:
        """The game says where he is. -> False: he was put somewhere else."""
        x, y, z = place
        rx, ry = x - self._from[0], y - self._from[1]
        asked, whole = tuple(self._asked), self._moved
        self._from, self._asked, self._moved = (x, y), [0.0, 0.0], True
        far = math.hypot(x - self.x, y - self.y)
        if far > SNAP:
            self.x, self.y, self.z, self._err, self.share = x, y, z, (0.0, 0.0), 1.0
            self.vx = self.vy = 0.0
            self._lift(x, y, z, 1.0)
            return False
        self._lift(x, y, z, 0.5)
        if self.leads:                                   # he hangs on the horse, not it on him
            self._strayed = self._strayed + 1 if far > 700.0 else 0
            if self._strayed < 4:
                return True
            log.warning("[SADDLE] the body does not follow the horse: from here on the horse follows the body")
            self.leads = False
        length = math.hypot(*asked)
        if whole and length > 40.0:
            got = (rx * asked[0] + ry * asked[1]) / length ** 2
            self.share += (min(1.0, max(0.0, got if got < 0.85 else 1.0)) - self.share) * 0.6
        self._err = (x - self.x) * 0.6, (y - self.y) * 0.6
        return True

    def _lift(self, x, y, z, much) -> None:
        self.z += (z - self.z) * much
        ground = self.land(x, y)
        if ground is None or (self.hop_at is not None and much < 1.0):
            return
        above = z - ground
        self.above += ((above if abs(above) > 20.0 else 0.0) - self.above) * much

    def at(self, frame: int) -> tuple:
        """(x, y, z of the ground or floor, how high he has jumped, yaw, speed) at this frame of the connection."""
        ahead = (frame - self.frame) * DT
        if ahead > 0.5:                                  # nothing came from the game for so long: it stands there
            ahead, vx, vy, turn = 0.0, 0.0, 0.0, 0.0
        else:
            vx, vy, turn = self.vx, self.vy, self.turn
            ahead = max(-MOST_AHEAD, min(MOST_AHEAD, ahead + (0.0 if self.leads else self.late + self.more)))
        x, y = self.x + vx * ahead, self.y + vy * ahead
        ground = self.land(x, y)
        z = self.z if ground is None else ground + self.above
        hop = 0.0
        if self.hop_at is not None:
            t = (self.frame - self.hop_at) * DT + ahead
            hop = max(0.0, JUMP_UP * t - GRAVITY * t * t / 2)
        left = wrap(self.view - self.yaw)
        more = max(-45.0, min(45.0, turn * ahead))
        yaw = wrap(self.yaw + more) if abs(left) > 1.0 or abs(turn) > 5.0 else self.yaw
        return x, y, z, hop, yaw, math.hypot(vx, vy)


class Saddle(mounts.Riding):
    """mounts.Riding with the horse really under the rider."""
    stage_at = STAGE_AT                                  # horse_rules.py: sooner with the stars of its agility

    def __init__(self, stable, say=None, server=None) -> None:
        super().__init__(stable, say)
        self.server = server
        self.path: Path | None = None
        self.body = None                                 # the entity of the horse that is ridden
        self.stage, self._going, self._stood, self.forward = 0, 0.0, 9.0, True
        self.limit = ""                                  # /gait walk or trot
        self.pace: float | None = None                   # the speed the game was told last (None: never another one)
        self.walk = None                                 # the player's own
        self.reports = None
        self.phase, self._beat, self._beat_at = 0.0, 0, -9.0
        self._start = self._aside = None
        self.hand: int | None = None                     # the weapon slot that comes back
        self.dry = None
        self.sat = False                                 # the words were sent
        self.side = "Right"                              # which side he gets on or off at, or "Moving" (HorseMount)
        self._rate_of_gallop = None                      # GallopRate, from the first gallop of this ride on
        self._steps_bits: int | None = None
        self._whistled = False

    # --- how fast ----------------------------------------------------------------
    def speeds(self) -> tuple[float, float]:
        """(at its normal pace, at a gallop) of the animal he sits on."""
        a = self.stable.animal
        normal, fast = SPEEDS.get(a.kind if a else "horse", SPEEDS["horse"])
        star = horses.SPEED[(a.stats.get("speed", 1) if a else 1) - 1]
        return min(FASTEST, normal * star), min(FASTEST, fast * star * (1.0 + self._gear("HorseTrait_GallopSpeedMulti")))

    def speed(self) -> float:
        if self.state not in (MOUNTING, RIDING):
            return 0.0
        normal, fast = self.speeds()
        if self.limit == "walk":
            return WALK_ONLY
        if self.state == MOUNTING or not self.forward or self.limit == "trot":
            return normal * STAGES[0]
        return fast if self.gait == "gallop" else normal * STAGES[self.stage]

    def _tell_speed(self) -> None:
        """The game's own mover, and what the server reckons his steps with."""
        want = self.speed() if self.state in (MOUNTING, RIDING) else self.walk
        if want is None or want == self.pace or (self.pace is None and self.state == OFF):
            return
        combat = getattr(self.server, "combat", None)
        if self.walk is None:
            self.walk = switches.number("ALTA_WALK_SPEED", 600.0)
            if self.walk <= 0:                           # nothing is told of the mover at all
                self.walk = None
                return
        self.pace = want
        if combat is not None:
            combat.speed = want
        log.info("[SADDLE] speed %.0f (%s)", want, self.gait if self.state == RIDING else self.state)
        self._again()

    def _again(self) -> None:
        """The body's script data has to go out again."""
        anim = getattr(self.server, "body_anim", None)
        if anim is not None:
            anim.version += 1

    # --- keys ----------------------------------------------------------------------
    def _controls(self, buttons, moving, blocked, keeper=None):
        if self.state == RIDING and not blocked:
            fast = 18 in buttons and moving and self.forward and not self.limit
            want = ("gallop" if fast and self.stage == len(STAGES) - 1 else
                    "walk" if not moving or self.limit == "walk" else
                    "trot" if self.stage == 0 or not self.forward or self.limit else "canter")
            if want != self.gait:
                self.gait = want
                log.info("[SADDLE] %s", want)
            # The rest of mounts.controls for a rider is only the key to get off.
            held = mounts.KEYS.intersection(buttons)   # all of them: H held through the ride is no new press after it
            pressed, self._held = held - self._held, held
            if 26 in pressed:
                self._notice(self.dismount())
            self._arms()
            self._tell_speed()
            return
        before = self.state
        super()._controls(buttons, moving, blocked, keeper)
        if before == OFF and self.state == MOUNTING:
            self._tell_speed()

    def feed(self, frame: int, yaw: float, throttle_x: float, throttle_y: float, late: float, buttons=()) -> None:
        """HOOK server._on_client_input: every input command, after the keys were heard."""
        if self.path is None:
            return
        dt = min(0.25, max(1, frame - self.path.frame) * DT) if self.path.frame else DT
        going = bool(throttle_x or throttle_y)
        self.forward = throttle_x >= 0
        if going:
            if self._stood > STOOD:
                self._going, self.stage = 0.0, 0
            self._stood = 0.0
            self._going += dt
        else:
            self._stood += dt
            if self._stood > STOOD:
                self.stage = 0
        while going and self.stage + 1 < len(STAGES) and self._going >= self.stage_at[self.stage + 1]:
            self.stage += 1
        world = self.stable.world
        reports = getattr(world, "reports", 0)
        if reports != self.reports:
            self.reports = reports
            owner = self.stable._owner()
            if owner is not None:
                self.path.report(owner)
        p = self.path
        speed = self.pace or self.walk or 600.0
        p.keys(frame, yaw, throttle_x / 127.0, throttle_y / 127.0, speed, late, JUMP in buttons and self.mounted)
        self.phase = (self.phase + self._rate() * dt) % 1.0
        self._hooves()

    def _arms(self) -> None:
        """READ: at a gallop and while getting on and off nothing is in the hands; at the other gaits one can shoot."""
        anim = getattr(self.server, "body_anim", None)
        if anim is None or not hasattr(anim, "select"):
            return
        busy = self.state in (MOUNTING, DISMOUNTING) or (self.state == RIDING and self.gait == "gallop")
        if busy and anim.wanted:
            self.hand = anim.wanted
            anim.select(0)
        elif not busy and self.hand is not None:
            slot, self.hand = self.hand, None
            down = getattr(getattr(self.stable.world, "health", None), "down", False)      # who lies there gets nothing in his hands
            if not down and not anim.wanted and slot in anim.slots:
                anim.select(slot)

    # --- on and off ------------------------------------------------------------------
    def mount(self) -> str:
        s, a = self.stable, self.stable.animal
        if self.state == OFF:
            health = getattr(getattr(s, "world", None), "health", None)
            if health is not None and health.down:
                return "Not now."
        said = super().mount()
        if self.state != MOUNTING or self.path is not None:
            if self.state == OFF and a is not None:
                self._refuse(said)
            return said
        owner = s._owner()
        self.path = Path(owner, a.yaw, getattr(self.server, "input_seen", 0) or 0)
        self.path._lift(*owner, 1.0)
        self.reports = getattr(s.world, "reports", 0)
        self.stage, self._going, self._stood, self.limit, self.forward = 0, 0.0, 9.0, "", True
        self.dry, self.phase = tuple(a.place), 0.0
        self._start, self._aside = (tuple(a.place), a.yaw), None
        self.side, self._rate_of_gallop = self._side_of(a.yaw, owner[0] - a.place[0], owner[1] - a.place[1]), None    # READ 936 action 38
        self._attach()
        self._arms()
        self._sound("AAE_Foley_Player_Mount_Horse", 0.2)
        self._sound("Play_Npc_Animal_Horse_Vox_Snort_Short", 0.9)
        self._tell_speed()
        self._again()
        return said

    def _refuse(self, said: str) -> None:
        from . import red_message
        red_message.say(said)

    def dismount(self) -> str:
        done = None
        if self.state in (MOUNTING, RIDING) and self.path is not None:
            self._aside = self._free_side()
            if self.state == RIDING:                     # READ 936 actions 44, 48. Which side: the one the horse leaves free
                p = self.path
                self.side = ("Moving" if math.hypot(p.vx, p.vy) > JUMPS_OFF else
                             self._side_of(p.yaw, p.x - self._aside[0], p.y - self._aside[1]))
            if self.state == MOUNTING:                   # half way up: it goes back where it came from
                self._aside = self._start[0]
                done = 1.0 - self._left / max(0.01, float(self.rules.get("mount_seconds", 1.0)))
        said = super().dismount()
        if self.state == DISMOUNTING and self.path is not None:
            self._left = max(0.05, self._left * (1.0 if done is None else done))
            self.path.leads = False                      # his part of the script goes: he walks by himself again
            self._arms()
            self._sound("AAE_Foley_Player_Dismount_Horse")
            self._tell_speed()
            self._again()
        return said

    @staticmethod
    def _side_of(yaw: float, x: float, y: float) -> str:
        """READ: left when what points from the horse to him goes against the horse's right."""
        return "Left" if y * math.cos(math.radians(yaw)) - x * math.sin(math.radians(yaw)) < 0 else "Right"

    def _free_side(self) -> tuple:
        """Where the horse goes when he gets off: to his left, for he gets off on its right (READ: DismountSide "Right"), or
        where the ground is more level."""
        p = self.path
        floor = p.at(p.frame)[2]
        here = p.x, p.y, floor
        best = None
        for n, angle in enumerate((-90.0, 90.0, -150.0, 150.0)):
            a = math.radians(p.yaw + angle)
            x, y, z = footing.beside(here, p.x + ASIDE * math.cos(a), p.y + ASIDE * math.sin(a))
            ground = p.land(x, y)
            cost = n * 15.0 + abs(z - floor) + (10_000.0 if ground is not None and ground < SHORE else 0.0)
            if best is None or cost < best[0]:
                best = cost, (x, y, z)
        return best[1]

    def set_gait(self, gait: str) -> str:
        if self.state != RIDING:
            return "You are not riding."
        if gait not in ("walk", "trot", "canter", "gallop"):
            return "Gaits: walk, trot, canter, gallop."
        self.limit = gait if gait in ("walk", "trot") else ""
        return f"{gait.capitalize()}: Shift gallops." if not self.limit else f"Not faster than a {gait}."

    def _off(self) -> None:
        super()._off()
        if getattr(self, "path", None) is None:
            return
        self._detach()
        self.path = None
        self._arms()
        self._tell_speed()
        self._again()

    # --- the horse in the world ---------------------------------------------------------
    def _thing(self):
        s = self.stable
        thing = getattr(s.world, "things", {}).get(s.number) if s.number is not None else None
        return getattr(thing, "entity", None)

    def _attach(self) -> None:
        """The entity asks us where it is, as long as it is ridden."""
        entity = self._thing()
        if entity is self.body:
            return
        if self.body is not None:
            self._detach()
        animal = getattr(entity, "animal", None)
        if animal is None:
            return
        from .terrain import land
        self.body = entity
        whole = self._whole = animal.size
        movement = type(animal).movement
        animal.ground = land() or (lambda x, y: self.path.z if self.path else entity.position[2])
        animal.at = self.at

        def moved(e, frame, scale=None, with_pose=True):
            k = self._size()
            animal.size = whole * k
            base = scale or (1.0, 1.0, 1.0)
            animal.sent = e.position                     # nobody else gives it a home while it is ridden
            grown = tuple(v * k for v in base) if k != 1.0 or scale else None
            payload = movement(animal, e, frame, grown, with_pose)
            if self.parented:
                return self._hung(e, frame, grown, with_pose, animal)
            return payload
        animal.movement = moved
        path = self.path
        path.leads = bool(part_bits() & 0b1100000)
        self._carry(entity, True)

    def _detach(self) -> None:
        entity, self.body = self.body, None
        animal = getattr(entity, "animal", None)
        if animal is None:
            return
        a = self.stable.animal
        for name in ("at", "movement"):
            animal.__dict__.pop(name, None)
        animal.size, self._size_now, animal.lift = self._whole, 1.0, None
        self._carry(entity, False)
        if a is not None:
            producer = getattr(self.stable.world, "producer", None)
            frame = (getattr(producer, "frame_index", 0) or 0) + getattr(self.stable.world, "frames_ahead", 0)
            entity.position = tuple(a.place)
            animal._settle(a.place, a.yaw, max(1, frame))
            if self.stable.number is not None:
                self.stable._put(a.place, a.yaw)

    def _carry(self, entity, yes: bool) -> None:
        """Nobody is pushed out of the horse he sits on (solid.py)."""
        mover = getattr(entity, "mover", None)
        if mover is None or not hasattr(mover, "carry"):
            return
        values = None
        if _on("ALTA_RIDE_MOUNTER"):
            from .inventory import EntityRef
            values = {MOUNTER: EntityRef(self._me()) if yes else None}
        mover.carry(yes, values)

    def _me(self) -> int:
        return getattr(self.server, "body_entity_id", None) or 3

    _size_now = _whole = 1.0

    def _share(self) -> float:
        """0: it stands by itself, 1: it is under him."""
        if self.state == RIDING:
            return 1.0
        if self.state == MOUNTING:
            return smooth(1.0 - self._left / max(0.01, float(self.rules.get("mount_seconds", 1.0))))
        if self.state == DISMOUNTING:
            return smooth(self._left / max(0.01, float(self.rules.get("dismount_seconds", 1.0))))
        return 0.0

    def _size(self) -> float:
        self._size_now = 1.0 + (size() - 1.0) * self._share()
        return self._size_now

    def _place(self, frame: int) -> tuple:
        """((x, y, z), yaw, speed, hop) of the horse at this frame of the connection."""
        x, y, z, hop, yaw, v = self.path.at(frame)
        share = self._share()
        if share < 1.0:
            (hx, hy, hz), hyaw = (self._aside, self.path.yaw) if self.state == DISMOUNTING and self._aside else self._start
            x, y, z = hx + (x - hx) * share, hy + (y - hy) * share, hz + (z - hz) * share
            yaw = wrap(hyaw + wrap(yaw - hyaw) * share)
            v = max(v, 120.0)                            # it takes steps
        return (x, y, z), yaw, v, hop

    def at(self, frame: int) -> tuple:
        """animals.Animal.at for the ridden horse. `frame` is the world's (kept.py)."""
        frame -= getattr(self.stable.world, "frames_ahead", 0)
        place, yaw, v, hop = self._place(frame)
        animal = self.body.animal
        ground = self.path.land(place[0], place[1])
        # The slope is laid under it by footing.of, which wants to know how far above the land it is.
        animal.lift = None if ground is None else ((place[0], place[1]), place[2] + hop - ground)
        clip = self._clip(v, self.path.turn)
        if clip is None:
            return (place[0], place[1], place[2] + hop), yaw, None, 0.0
        ahead = max(-0.5, min(0.5, (frame - self.path.frame) * DT))
        if clip is animal.gait.get("idle"):
            share = (frame * DT / clip["seconds"]) % 1.0
        else:
            share = (self.phase + self._rate() * ahead) % 1.0
        return (place[0], place[1], place[2] + hop), yaw, clip, share

    def _clip(self, v: float, turn: float = 0.0):
        """What its legs do at this speed; a small horse has to step faster for it."""
        gait = self.body.animal.gait if self.body is not None else {}
        v /= max(0.1, self._size_now)
        name = "idle" if v < 25.0 and abs(turn) < 40.0 else "walk" if v < 210.0 else "trot" if v < 560.0 else "run"
        order = {"run": ("run", "trot", "walk", "idle"), "trot": ("trot", "walk", "idle"), "walk": ("walk", "idle")}
        return next((self._row(gait, k) for k in order.get(name, ("idle",)) if self._row(gait, k)), None)

    @staticmethod
    def _row(gait: dict, name: str):
        row = gait.get(name)
        return row if isinstance(row, dict) and row.get("clip") else None

    def _rate(self) -> float:
        """How many rounds of the clip a second, so that the feet stay on the ground."""
        if self.body is None or self.path is None:
            return 0.0
        v = math.hypot(self.path.vx, self.path.vy)
        if self._share() < 1.0:
            v = max(v, 120.0)
        gait, clip = self.body.animal.gait, self._clip(v, self.path.turn)
        if clip is None or clip is gait.get("idle"):
            return 0.0
        name = next(k for k in ("walk", "trot", "run") if gait.get(k) is clip)
        own = float(clip.get("speed") or gait.get(name + "_speed") or {"walk": 113.5, "trot": 306.5, "run": 1045.0}[name])
        if v < 25.0:                                     # it turns on the spot
            v = own * self._size_now * 0.8
        rate = v / (own * max(0.1, self._size_now)) / clip["seconds"]
        return -rate if self.path.back else rate

    # --- never sent: it hangs on him ---------------------------------------------------------
    @property
    def parented(self) -> bool:
        return self.state == RIDING and _on("ALTA_RIDE_PARENT")

    def _hung(self, entity, frame, scale, with_pose, animal):
        """The Movement payload with ParentTransform: nothing of it is guessed, the game draws it where it draws him."""
        from . import producer as P
        clip = animal._same[2] if animal._same else None
        pose = (P.ds_asset_id(clip), animal._same[3]) if with_pose and clip else None
        pitch, yaw, roll = entity.rotation
        entry = hung_entry(self._me(), (0.0, 0.0, 0.0), (pitch, wrap(self.path.yaw - self.path.view), roll),
                           entity.position, entity.rotation, scale, pose)
        return framed(entry, max(0, frame - entity.moved_frame - animal.TOLD_NEW) if frame != entity.moved_frame else 0)

    # --- the step ----------------------------------------------------------------------------
    def step(self, dt: float) -> None:
        s, a = self.stable, self.stable.animal
        if self.path is None:
            super().step(dt)
            self._whinny()
            return
        if a is None or not a.alive:
            self.say("You are thrown off.")
            self._refuse("Your horse is down")
            self._off()
            return
        health = getattr(s.world, "health", None)
        if health is not None and health.down:           # who falls out of the saddle leaves the horse beside him
            self._leave_it(self._free_side())
            log.info("[SADDLE] the rider is down")
            return
        self._attach()
        frame = self.path.frame
        (x, y, z), yaw, v, _hop = self._place(frame)
        a.place, a.yaw = (x, y, z), yaw
        if self.body is None:                            # a horse without a body of ours (no ALTA_HORSE_WINDOW): as mounts.py does it
            s._put(a.place, yaw)
        ground = self.path.land(self.path.x, self.path.y)
        if ground is None or ground >= SHORE:
            self.dry = a.place
        elif ground < DEEP and self.path.above < 20.0:   # READ: water takes the Mounter off
            self._notice("It does not swim. You are off its back.")
            self._leave_it(self.dry)
            return
        if self.state in (MOUNTING, DISMOUNTING):
            self._left -= dt
            if self._left <= 0.0:
                if self.state == MOUNTING:
                    self.state = RIDING
                    self._arms()
                    self._tell_speed()
                    self._again()
                else:
                    self._leave_it(self._aside)
            return
        moving = v > 25.0
        s.gain_bond((0.08 if self.gait == "gallop" else 0.03) * (1.0 + self._gear("HorseTrait_BondExpMulti")) * dt)      # READ
        if hasattr(s, "gear_moved") and moving:
            s.gear_moved(self.gait, dt)
        self._tell_speed()

    def _leave_it(self, place) -> None:
        a = self.stable.animal
        if place is not None:
            a.place = tuple(place)
        self._off()

    # --- sounds ----------------------------------------------------------------------------------
    def _sound(self, name: str, after: float = 0.0) -> None:
        from . import sound
        sound.play(self.stable.world, name, None, after)

    def _hooves(self) -> None:
        beat = int(self.phase * 2.0)
        if beat == self._beat:
            return
        self._beat = beat
        v, now = math.hypot(self.path.vx, self.path.vy), self.stable.world.clock
        if v < 60.0 or self.path.hop_at is not None or 0.0 <= now - self._beat_at < NOT_TWICE:
            return
        self._beat_at = now
        self._sound(HOOVES["gallop" if v > 600.0 else "canter"][beat])

    def _whinny(self) -> None:
        coming = self.stable._whistle is not None
        if coming and not self._whistled:
            self._sound("Play_Npc_Animal_Horse_Vox_Whinny_3P", 0.8)
        self._whistled = coming

    # --- what the player's own scripts are told -----------------------------------------------------
    def words(self) -> dict[str, int]:
        """READ DR_PlayerAnimation.txt: what the animation of somebody on a horse is told; {member: word}."""
        state = {MOUNTING: "Mount", DISMOUNTING: "Dismount"}.get(self.state) or ("Gallop" if self.gait == "gallop" else "Ride")
        return {CHARACTER_STATE: "RideHorse", MOVEMENT_STATE: "RideHorse", HORSE_STATE: state, HORSE_MOUNT: self.side}

    def live_state(self, net: int, state: dict) -> dict:
        """HOOK server, state_now: script 12 with the speed, 9 with the words, 35 without his own feet."""
        if net == MOVER and state.get("var_members") == MOVER_MEMBERS and self.pace is not None:
            return dict(state, var_values={**(state.get("var_values") or {}), MAX_SPEED: float(self.pace)})
        riding = self.path is not None
        if net == ANIMATION and state.get("var_members") == ANIMATION_MEMBERS and (self.sat or (riding and _on("ALTA_RIDE_SIT"))):
            values = dict(state.get("var_values") or {})
            for member in (HORSE_STATE, HORSE_MOUNT, ON_HORSE, GALLOP_RATE):
                values.pop(member, None)
            self.sat = riding and _on("ALTA_RIDE_SIT")
            if self.sat:
                from .body_anim import dictionary_number
                from .producer import Text
                told = {k: dictionary_number(word) for k, word in self.words().items()}
                if None not in told.values():
                    values.update({k: Text(n) for k, n in told.items()})
                    values[ON_HORSE] = True
                    # Unsent it is 0: a gallop that stands still (INFERRED). It stays after the first gallop, as in the game.
                    if self._rate_of_gallop is None and self.gait == "gallop" and self.state == RIDING:
                        from .chaser import Chaser
                        self._rate_of_gallop = Chaser.towards(max(1, self.path.frame), 0.3, 0.5, 1.0)
                    if self._rate_of_gallop is not None:
                        values[GALLOP_RATE] = self._rate_of_gallop
            return dict(state, var_values=values)
        if net == STEPS and (self._steps_bits is not None or (riding and _on("ALTA_RIDE_QUIET"))):
            bits = state.get("branch_value", 0)
            if riding:
                self._steps_bits = bits if self._steps_bits is None else self._steps_bits
                return dict(state, branch_value=bits & ~STEPS_IS_PLAYER)
            bits, self._steps_bits = self._steps_bits, None
            return dict(state, branch_value=bits)
        return state

    def with_part(self, instances: list, body: int) -> list:
        """HOOK server, wire_instances: ALTA_RIDE_PART. The same list without it."""
        bits = part_bits() & ~PART_NEVER
        if not bits or self.path is None or self.state == DISMOUNTING or self.stable.number is None or self.body is None:
            return instances
        if self.state != RIDING:
            bits &= ~PART_SEATED
        if self.state != RIDING or self.gait != "gallop":
            bits &= ~PART_REINS                          # READ state 28: he holds them at a gallop with nothing in his hands
        from .body_anim import dictionary_number
        from .inventory import EntityRef
        from .producer import Text
        from .weapons import recorded
        shape, word = recorded(PART), dictionary_number("Mounted" if self.state == RIDING else "Mount")     # READ 936 action 41
        if shape is None or word is None or (shape.get("branch_bits"), shape.get("var_members")) != PART_SHAPE \
                or any(i == PART_INSTANCE for i, _, _ in instances):
            return instances
        horse = self.stable.number
        values = {PART_STATE: Text(word), PART_SOURCE: EntityRef(horse), PART_COMPLETE: self.state == RIDING}
        part = dict(shape, link=(body, (horse, 1), (horse, 1)), branch_value=bits, var_values=values)
        return sorted([*instances, (PART_INSTANCE, PART, part)], key=lambda row: row[0])


# --- the Movement entry with a parent -----------------------------------------------------------------------
def hung_entry(parent: int, offset, turn, place, rotation, scale, pose):
    """producer.encode_movement_entry with member 1, ParentTransform: Optional FDSParentTransform (types_live.txt line 1164: Location,
    Rotation, Socket, Parent, bWorldSpaceRotation). `parent` 0: without it, and then the same bits as producer's."""
    from . import producer as P
    from .animals import Vector
    from .inventory import Asker, EntityRef, TAG_OPTN
    s = P.BitWriter()
    s.write_bit(0)                                       # against an entry of defaults
    s.write_bit(1)                                       # the form with type tags
    q = Asker(s)
    q.yes()                                              # the entry, the element
    q.yes()
    q.no()                                               # MovementState
    if parent:
        q.yes(TAG_OPTN)
        q.yes()                                          # its struct
        q.value(Vector(offset))
        q.value(Vector(turn))
        q.no()                                           # Socket
        q.value(EntityRef(parent))
        q.no()                                           # bWorldSpaceRotation: it turns with him
    else:
        q.no()
    if pose is not None:
        q.noes = P._write_pose(s, q.noes, *pose)
    else:
        q.no()
    for three in (place, rotation, scale):
        if three is None:
            q.no()
            continue
        q.yes()
        for v in three:
            q.yes(P.TAG_PRIM)
            P._write_float(s, float(v))
    q.no(P._MV_LAST - P._MV_SCALE)
    P._write_run(s, q.noes)
    return s


def framed(entry, frame_offset: int):
    """producer.encode_movement_bucket's frame round an entry."""
    from . import producer as P
    w = P.BitWriter()
    w.write_bit(1)
    P.write_packed_u32(w, frame_offset)
    P._write_packed_u16(w, entry.num_bits)
    P.append_bits(w, entry)
    return w


# --- hooks ---------------------------------------------------------------------------------------------------
def make(stable, say=None, server=None) -> Saddle:
    global _now
    from . import horse_rules                            # ALTA_HORSE_RULES: Saddle itself without it
    _now = horse_rules.rider_class(Saddle)(stable, say, server)
    log.info("[SADDLE] the horse is under its rider (ALTA_RIDE), drawn at %.2f of its size%s", size(), "".join(
        f", {name}" for name in ("ALTA_RIDE_SIT", "ALTA_RIDE_QUIET", "ALTA_RIDE_PARENT", "ALTA_RIDE_MOUNTER", "ALTA_RIDE_PART")
        if os.environ.get(name, "").strip() not in ("", "0")))
    return _now


def feed(server, command: dict, buttons) -> None:
    """HOOK server._on_client_input. Never raises."""
    ride = getattr(server, "riding", None)
    if not isinstance(ride, Saddle):
        return
    try:
        i = command["Input"]
        ride.feed(command["Frame"]["Value"], i["RotationYaw"] * 360 / 65536, i["ThrottleX"], i["ThrottleY"],
                  command.get("RewindSeconds") or 0.0, buttons)
    except Exception:  # noqa: BLE001 - the player comes first
        log.exception("[SADDLE] an input could not be followed")


def live_state(server, net: int, state: dict) -> dict:
    ride = getattr(server, "riding", None)
    return ride.live_state(net, state) if isinstance(ride, Saddle) else state


def with_part(server, instances: list, body: int) -> list:
    ride = getattr(server, "riding", None)
    return ride.with_part(instances, body) if isinstance(ride, Saddle) else instances


def sat_on(world) -> int | None:
    """HOOK combat.Combat.trace and in_reach: the number of the horse somebody sits on in this world. It is all round him: a shot a
    little downwards met its neck and killed it at once. None: nobody rides, or ALTA_RIDE is off."""
    ride = _now
    return ride.stable.number if ride is not None and ride.path is not None and ride.stable.world is world else None


def fallen(health, damage: float) -> float:
    """HOOK health.PlayerHealth.feed_location: READ: of a fall the rider takes half and the horse 0.8."""
    ride = _now
    if ride is None or not ride.mounted or ride.path is None or getattr(ride.stable.world, "health", None) is not health:
        return damage
    a = ride.stable.animal
    if a is not None and damage > 0:
        ride.stable.hurt(damage / max(1.0, health.maximum) * a.max_health * FALLS[1] * ride.stable.fall_share(), whole=True)
    # a sheep's pelt in the saddle (ALTA_PELT_BONUSES); no other gear has this stat
    return damage * FALLS[0] * max(0.0, 1.0 + ride.stable.gear_stat("HorseTrait_RiderFallingDamageMulti"))
