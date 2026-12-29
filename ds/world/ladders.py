"""Climbing ladders (swarm 12, worker 5, 24 December 2026). NOT SEEN in the game: built from the game's scripts, tested offline.
Everything is off without its switch, and then no byte and no rule changes.

  ALTA_LADDER=1          the server's half, no new byte: it knows from the game's own reports that the body climbs, and then
                         tells it no place and no pose (nothing pulls it off the ladder), takes no ground height from it, and
                         saves the place the climb began at. It changes nothing in how a fall is counted
  ALTA_LADDER_SLIDE=1    (with ALTA_LADDER) on a ladder, with crouch held, a way down is the game's slide and no fall. The one
                         part that changes how a fall is counted. How a slide looks in the reports is UNKNOWN
  ALTA_LADDER_SPEED=1    the mover's ClimbingMaxSpeed goes out with the walking speeds: 75, the game's own number. A number
                         instead of 1 is sent as it is (225 is the game's speed ON a ladder). One more number of a SEEN form
  ALTA_LADDER_BIT=1      branch bit 22 of the mover (script 12): "climbing is not disabled". SEEN. Only sent when the speed goes out
                         too (ALTA_LADDER_SPEED, and the walking speeds not off): alone it holds the body fast on the ladder (run 045711)
  ALTA_LADDER_SCRIPT=1   the game's climbing part DR_Climbing (script 259) on the body, asleep (no bit). NEVER SENT
  ALTA_LADDER_ANIM=1     (with ALTA_LADDER) while the body climbs the animation's word is "Climb", the game's own. NEVER SENT
  ALTA_LADDER_BUILD=1    (with ALTA_BUILDING=1) the Ladder out of the backpack can be put up: a right click or /place ladder.
                         It leans as the game leans it. =solid: one can also bump into it and climb it (bit 47). NEVER SENT
  ALTA_LADDER_TURN=270   degrees a new ladder is turned from "facing the player" before it leans; 90 leans it towards the
                         player, 0 and 180 to a side. The build menu's ghost shows it upright and not yet turned

WHAT THE GAME DOES (READ, emulator_out/swarm4/game-side/reader/out):
  * Climbing is a state of the body's own mover, DR_CharacterMover (12): [28] "Climbing Movement State" under [27]
    "if !ClimbingDisabled" (branch bit 22, ghidra/out/step6/dsscript/move_tree.txt). Its speed is the variable ClimbingMaxSpeed
    (Simulated member 12, Viewed member 6) = max(.1, (1 + stat ClimbingSpeed) x 75) [64][65]. A player gets on from the ground
    (AllowGroundedClimbEntries). The mover runs in the player's own game; the server never moves the body (body_report.py).
    The server sent neither the bit nor the speed until now (ghidra/out/step6/b2mover/NOTES.md names both as what climbing lacks).
  * DR_Climbing (259), made for players by the mover [49]: stamina (.085 a second, a tenth of it hanging still; NONE on a
    surface "Wood_Ladder" or "Metal_Ladder" [38][39], and the stat ClimbingSpeed + 2 there [40]: three times 75 = 225);
    the hints W up, S down, Space leap, crouch slide [9 to 12]; the weapon is put away [3]; "Climb ladder" with F at a
    ladder's top (its own part Proxy0). Slide: at most 900 units a second.
  * A fall hurts by the landing speed (mover [76] to [79], curve C_FallDamage: nothing up to 1000). A slide ends at 900 at
    most, so it never hurts in the game. That is why a slide is no fall with ALTA_LADDER_SLIDE.
  * The animation (script 9) [60][61]: BaseMovementState "Climb" makes Character_State "Climb". The word has the number 2659.
  * Ladders in settlements, mines and strongholds are meshes of the map (SM_Generic_Ladder_..., SM_Mining_Machine_Ladder_...),
    known to the game alone: the server has no list of them. The item Ladder (DCR_Ladder, recipe 5696: 8 lumber, 1 iron bar,
    1 leather strap make 2, workbench, tier 2; mesh SM_Generic_Ladder_12m_A, a rigid body the player collides with) is
    placed by DR_OverridePlacement_Ladder: up to 300 units ahead, at most 40 degrees of slope, and it LEANS:
    Rot(currentRotation.Yaw, 0, LEAN_ROLL) with LEAN_ROLL = -20. That the third number is the roll is INFERRED from the
    constant's name: the script's text does not say which number is which axis. Picked up it is taken apart: 2 to 3 timber.
OURS:
  * "The body climbs" is worked out from the reports (4 a second, unevenly) and the keys: THREE steps in a row that go much
    more up or down than sideways (STEEP), no faster than the game climbs, steady, with a walking key held; for the way up
    no jump just before, for the way down not on the land and not speeding up. A jump has two steps up at most and loses 98
    units a report, a free fall gains 98 a report: neither is steady for three reports, however unevenly they come.
    It ends when the body walks off sideways, stands on the ground (the land's own height, or the height the way up began
    at; a climb that began under the land's height, in a mine or a cellar, has only its foot), holds the way-down key and
    goes no further, falls as a free fall does, or health.py reports a landing.
  * ALTA_LADDER alone never changes what a fall costs: health.py's fall watch is not touched and its landing speed is
    passed on as it came. A steady climb is no fall for health.py anyway (MEASURED). Only ALTA_LADDER_SLIDE touches it:
    while the body climbs and crouch is held, a report that goes down no faster than a slide and does not gain as a free
    fall does ends the fall the watch may have thought of (nothing else of the watch is touched). A way down with two
    reports that gain as a free fall does is a fall, crouch or not. It can only take a fall away, never add one.
    The price (MEASURED offline): who really falls off a ladder with crouch held is not hurt when the fall is short or the
    reports come unevenly, and a slide whose reports come very unevenly can still be taken for a fall. How the game's slide
    looks in the reports is UNKNOWN. So it is a switch of its own, off.
  * A built ladder is NOT the game's own Ladder recipe (DCR_Ladder with DR_Component_Climbable, DR_Component_Dismantleable
    and DR_OverridePlacement_Ladder). It is a placed thing like a campfire (script 36 on the plain item recipe) with the
    Ladder's own mesh, the 12 m one (READ: DCR_Ladder), which has no number in the game's list and is announced as 21200.
    Whether the game lets a body climb it is UNKNOWN. Taken down it is taken apart as in the game (READ:
    DismantlesOnPickup, 2 to 3 timber). Its direction: the -20 is READ; that it is a roll, and that the ladder has to
    stand across the player's view for a roll to lean it away from him, are INFERRED.
NOT DONE: the stamina ring and the hints of 259 (the server would have to know what the surface is made of), F at a ladder's
top, the game's own ghost while placing. See project-status/swarm-findings/swarm12-2026-12-24/5-ladders.md."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.ladders")

MOVER, CLIMBING, CLIMBING_BITS, CLIMBING_MEMBERS = 12, 259, 44, 19      # READ: script numbers; 259's Simulated layout
NOT_DISABLED = 1 << 22                                   # READ: mover state 27, "if !ClimbingDisabled"
CLIMBING_MAX_SPEED = 12                                  # READ: the mover's Simulated member; hud_scripts turns it into the Viewed one
BASE_SPEED, LADDER_SPEED, SLIDE_SPEED = 75.0, 225.0, 900.0      # READ: units a second
CROUCH, JUMP, FORWARD, BACKWARD = 19, 20, 72, 73         # button bits, input_actions.json: IA_Crouch, IA_Jump, IA_MoveForward, IA_MoveBackward
WORD = "Climb"                                           # READ: script 9 [60]

REPORT = 0.25                                            # seconds between two reports (health.REPORT_SECONDS)
STEEP = 1.8                                              # OURS: so many times more up or down than sideways. A slope one walks is 1 at most
SLOWEST = 6.0                                            # OURS: units a report. The game's slowest climb is 75 a second: 19 a report
CLIMBS = 1.5                                             # OURS: room over the game's climbing speed for a report that comes late
FASTEST = SLIDE_SPEED * REPORT * 1.35                    # READ and OURS: a slide's 225 a report, with room for a late report
SIDEWAYS = 30.0                                          # OURS: units a report sideways, and not steep: walked off
GROUND = 40.0                                            # OURS: so near the land's height or the foot of the ladder is "on the ground"
FALLS_FASTER = (75.0, 125.0)                             # health.SPEED_UP: how much a free fall gains from report to report
SPEEDS_UP = 15.0                                         # health.FallWatch: from so much more a report on, a fall may have begun
LANDED = 700.0                                           # health.feed_location: a landing slower than this is a hop
AFTER_JUMP = 4                                           # OURS: reports after Space in which going up is a jump
STEPS = 3                                                # OURS: steps in a row before it is a climb. A jump has two up at most
RISES = 0.6                                              # OURS: seconds those steps up take at least: a jump has stopped rising sooner
STEADY = 0.35                                            # OURS: a step that differs more than this from the one before is not steady
FELL = 2                                                 # OURS: reports that gain as a free fall does: two in a row, it fell off;
#                                                          two in one way down, that way down is no slide (ALTA_LADDER_SLIDE)
RESTS = 2                                                # OURS: reports in a row with the way-down key held and no way down: it stands
STALLS = 0.5                                             # OURS: the way down fell to less than this of the step before, the key held
NEAR_FOOT = 150.0                                        # OURS: the last level place this near is where the climb began
MOVED = 3000.0                                           # units in one report: the player was put somewhere else

KEY = "ladder"                                           # item_catalog: DCR_Ladder
MESH_NUMBER = 21200                                      # announced; worker 5's numbers are 21200 to 21299
MESH = "/Game/Alta/Environments/Props/Generic/SM_Generic_Ladder_12m_A.SM_Generic_Ladder_12m_A"    # READ: DCR_Ladder's StaticMesh
BACK, BACK_COUNT = "timber_base", (2, 3)                 # READ: STUI_LootTable_Ladder_Dismantle, DCR_Timber_Base, 2 to 3
LEAN, TILT = -20.0, 40.0                                 # READ: LEAN_ROLL, MaxTiltDegrees
#                                                          INFERRED: placing.py turns a thing to the player; a roll leans it across that,
#                                                          so a new one is turned by 270 (that is -90) first (ALTA_LADDER_TURN)

_now: "Ladders | None" = None                            # this player's (second_player.SEAT_STATE)


def enabled() -> bool:
    return switches.on("ALTA_LADDER")


def slide() -> bool:
    """ALTA_LADDER_SLIDE (with ALTA_LADDER): the one part that changes how a fall is counted."""
    return enabled() and switches.on("ALTA_LADDER_SLIDE")


def climbing_speed() -> float:
    """What ALTA_LADDER_SPEED asks for, in units a second; 0: nothing is sent."""
    word = switches.text("ALTA_LADDER_SPEED").strip().lower()
    if switches.is_on(word):
        return BASE_SPEED
    try:
        speed = float(word)
    except ValueError:
        return 0.0
    return min(SLIDE_SPEED, speed) if speed >= 1.0 else 0.0


def turn() -> float:
    """Degrees a new ladder is turned from "facing the player" (ALTA_LADDER_TURN; 90 leans it the other way)."""
    return float(switches.number("ALTA_LADDER_TURN", 270))


def build() -> str:
    """"" (off), "1" or "solid": what ALTA_LADDER_BUILD asks for. Nothing without ALTA_BUILDING."""
    word = switches.text("ALTA_LADDER_BUILD").strip().lower()
    if not switches.on("ALTA_BUILDING", other=True):
        return ""
    return "solid" if word == "solid" else "1" if switches.is_on(word) else ""


class Ladders:
    """What the server knows of one player's climbing."""

    def __init__(self, server) -> None:
        self.server = server
        self.climbing = False
        self.began: tuple | None = None                  # the place the climb began at: one they stood at
        self.climbed = 0                                 # how many climbs it has seen, for the log and the tests
        self._last: tuple | None = None                  # (place, when) of the report before
        self._down = 0.0                                 # the last step down, units a report
        self._steps, self._way, self._from = 0, 0, None  # steps in a row that look like a climb, up (1) or down (-1), from where
        self._since = 0.0                                # ... and since when
        self._size = 0.0                                 # the size of the last of those steps
        self._level: tuple | None = None                 # the last place it stood or walked level at
        self._fell = 0                                   # reports in a row that got faster as a fall does
        self._gained = 0                                 # ... and how many of this way down did, in a row or not
        self._rest = 0                                   # reports in a row with the way-down key held and no way down
        self._stalled = False                            # the way down stopped short in the last report though its key was held
        self._held: frozenset = frozenset()
        self._walks = False
        self._down_key = False                           # S or crouch is held now: the two ways down a ladder (READ: 259 [10][12])
        self._let_go = False                             # ... and was not held all the time since the report before
        self._crouched = False                           # crouch was held at some time since the report before
        self._since_jump = AFTER_JUMP

    # -- the keys: ds/server.py, with every input command --
    def feed_input(self, buttons, throttle_x: int, throttle_y: int) -> None:
        held = frozenset(buttons)
        if JUMP in held and JUMP not in self._held:
            self._since_jump = 0
        self._held = held
        self._walks = bool(throttle_x or throttle_y or held & {FORWARD, BACKWARD})
        self._down_key = bool(CROUCH in held or BACKWARD in held or throttle_x < 0)
        self._let_go = self._let_go or not self._down_key
        self._crouched = self._crouched or CROUCH in held

    # -- the places: health.PlayerHealth.feed_location --
    def seen(self, location, speed, now: float):
        """Each place the game reports, with the landing speed health.py worked out. -> the speed that counts. It is the speed
        that came in, always, but for a slide with ALTA_LADDER_SLIDE: nothing else here changes how a fall is counted."""
        location = tuple(float(v) for v in location)
        last, self._last = self._last, (location, now)
        self._since_jump += 1
        crouched, self._crouched = self._crouched or CROUCH in self._held, False
        pressed, self._let_go = self._down_key and not self._let_go, False
        if location == (0.0, 0.0, 0.0):                  # a join begins: the game does not know its place yet
            self._stop("a new join")
            self._last = None
            return speed
        if last is None or max(abs(a - b) for a, b in zip(location, last[0])) > MOVED or self._busy():
            self._stop("put somewhere else, riding or gliding")
            self._steps, self._down, self._fell, self._gained, self._rest = 0, 0.0, 0, 0, 0
            self._stalled, self._level = False, None
            return speed
        reports = max(round((now - last[1]) / REPORT), 1)            # they arrive unevenly: whole reports only, as health.py has it
        up = (location[2] - last[0][2]) / reports
        side = math.dist(location[:2], last[0][:2]) / reports
        before, self._down = self._down, -up
        faster = -up - before
        falls = up < 0 and FALLS_FASTER[0] <= faster <= FALLS_FASTER[1]
        if not self.climbing:
            self._look_for(last, location, up, side, faster, now)
            if not self.climbing and abs(up) < SLOWEST:
                self._level = location
            return speed
        self._fell = self._fell + 1 if falls else 0
        self._gained = 0 if -up < SLOWEST else self._gained + falls
        if self._fell >= FELL or abs(up) > FASTEST:      # it gains as a free fall does, or is faster than anything on a ladder
            self._stop("fell off", location)
            return speed                                 # health.py counts it, as it does without this file
        slides = crouched and up <= 0                    # READ: the slide is the crouch key; it ends at 900 a second and never hurts
        if slides and slide():
            if not falls and self._gained < FELL:        # (a report that gains as a fall does is left alone: two of them are a fall)
                self._slid()
                speed = None
        elif speed is not None and speed >= LANDED and not slides:
            self._stop("fell off", location)             # health.py saw a free flight and its landing: it is not on the ladder
            return speed
        if side >= SIDEWAYS and not (abs(up) >= SLOWEST and abs(up) >= STEEP * side):
            self._stop("on the ground" if self._stands(location) else "at the top", location)       # it walked off
            return speed
        stalled, self._stalled = self._stalled, pressed and before >= SLOWEST and 0.0 <= -up < STALLS * before
        if up <= 0 and abs(up) < SLOWEST:                # it goes no further
            self._rest = self._rest + 1 if pressed else 0
            if self._stands(location):
                self._stop("on the ground", location)
            elif stalled or self._rest >= RESTS:         # S or crouch was held all the time and the way down stopped: a floor
                self._stop("it stands: the way-down key was held and it went no further", location)
        else:
            self._rest = 0
        return speed

    def _look_for(self, before, location, up: float, side: float, faster: float, now: float) -> None:
        """Is this a climb? Three steps in a row that only a body on a ladder or a wall makes, with a walking key held:
        steep, no faster than the game climbs, and steady. A jump or a throw loses 98 units of its step with every report,
        has two steps up at most and rises for less than RISES; a free fall gains 98 with every report. Neither is steady
        for three reports."""
        way, size = (1 if up > 0 else -1), abs(up)
        most = max(LADDER_SPEED, climbing_speed()) * REPORT * CLIMBS
        fits = SLOWEST <= size <= most and size >= STEEP * side and self._walks
        if fits and way > 0:
            fits = self._since_jump > AFTER_JUMP
        elif fits:
            fits = faster < SPEEDS_UP and not self._on_land(location)
        if not fits:
            self._steps = 0
            return
        if self._steps and (way != self._way or abs(self._size - size) >= max(SPEEDS_UP, STEADY * max(self._size, size))):
            self._steps = 0                              # the other way, or not steady (a throw slows, a fall speeds up): anew
        if not self._steps:
            (self._from, self._since), self._way = before, way
        self._steps, self._size = self._steps + 1, size
        if self._steps >= STEPS and (way < 0 or now - self._since >= RISES):
            near = self._level is not None and math.dist(self._level[:2], self._from[:2]) < NEAR_FOOT \
                and abs(self._level[2] - self._from[2]) < NEAR_FOOT
            self.climbing, self.began, self._steps, self._fell, self._rest = True, self._level if near else self._from, 0, 0, 0
            self._stalled, self._gained = False, 0
            self.climbed += 1
            log.info("[LADDER] the body climbs %s from %.0f, %.0f, %.0f: no place and no pose is told to it",
                     "up" if way > 0 else "down", *self.began)

    def _slid(self) -> None:
        """ALTA_LADDER_SLIDE: this report was a slide. The fall health.py's watch may have thought of is over, and nothing
        else of it is touched: where its fall would begin stays where it has it. So this can only ever take a fall away,
        never add one or make one bigger, and a real fall that follows is counted from as high as without this."""
        watch = self.server.health.falls
        watch._falling, watch._ended = False, None

    def _stop(self, why: str, location=None) -> None:
        if not self.climbing:
            return
        self.climbing, self._rest, self._fell, self._gained, self._stalled = False, 0, 0, 0, False
        if location is not None and self.began is not None:
            log.info("[LADDER] the climb is over, %s: %.0f units %s than where it began", why, abs(location[2] - self.began[2]),
                     "higher" if location[2] >= self.began[2] else "lower")
        else:
            log.info("[LADDER] the climb is over: %s", why)

    def _busy(self) -> bool:
        """On a horse, under an open glider or down, the body goes up and down by other rules."""
        riding = getattr(self.server, "riding", None) or getattr(getattr(self.server, "gameplay", None), "riding", None)
        if riding is not None and getattr(riding, "state", "off") != "off":
            return True
        if getattr(self.server.health, "down", False):
            return True                                  # down: the body lies or falls as the game lets it
        from . import glider
        made = getattr(glider, "_now", None)
        return bool(made is not None and made.server is self.server and made.open)

    @staticmethod
    def _land(place) -> float | None:
        """The land's own height there (terrain.py: the natural ground; it knows no building, cave, mine or cellar)."""
        from . import terrain
        try:
            land = terrain.land()
            return land.at(place[0], place[1]) if land else None
        except Exception:  # noqa: BLE001 - no map: only the foot counts
            return None

    def _on_land(self, place) -> bool:
        """At the land's own height, a little above or below: it stands on the land. Far under it (a mine, a cellar, a cave)
        and far above it the land's height says nothing."""
        ground = self._land(place)
        return ground is not None and abs(place[2] - ground) < GROUND

    def _stands(self, location) -> bool:
        """On the ground, as far as the server can know: back at the height the way up began at, or on the land. A climb
        that began under the land's height is in a place the land's data does not know: there only the foot counts."""
        if self._way > 0 and self.began is not None and location[2] - self.began[2] < GROUND:
            return True
        if not self._on_land(location):
            return False
        ground = self._land(self.began) if self.began is not None else None
        return ground is None or self.began[2] >= ground - GROUND

    # -- a ladder that was put up leans --
    def _ladders(self):
        """(placing, [the numbers of the ladders that stand and do not lean yet], in the order they were put up)."""
        placing = getattr(getattr(self.server, "trade", None), "placing", None)
        if placing is None:
            return None, []
        things = self.server.world.things
        return placing, [n for n, key in placing.up.items() if key == KEY and n in things
                         and not getattr(things[n].entity, "ladder_leans", False)]

    def lean(self, fresh: int | None = None) -> None:
        """READ: the game leans a ladder by -20 (a roll: INFERRED from the name LEAN_ROLL). One that stood before (out of
        the save) only gets the roll: its direction was saved as it stood. `fresh`, the one put up just now, was turned to
        the player (placing.py, and the build menu's ghost too) and is turned across his view first, so that its top leans
        away from him and not to his side. Both happen before the game has seen the thing."""
        placing, numbers = self._ladders()
        for number in numbers:
            entity = self.server.world.things[number].entity
            yaw = float((entity.rotation or (0.0, 0.0, 0.0))[1])
            if number == fresh:
                yaw = round((yaw + turn()) % 360.0, 1)
            entity.rotation = (0.0, yaw, LEAN)
            entity.ladder_leans = True
            log.info("[LADDER] the ladder (entity %d) leans %.0f degrees, direction %.0f", number, -LEAN, yaw)

    def heard(self, what: str, facts: dict) -> None:
        """events "place": placing.put_up has just put one up (the newest in its list)."""
        if facts.get("item") != KEY or not build():
            return
        placing, numbers = self._ladders()
        if numbers and numbers[-1] == next(reversed(placing.up)):
            self.lean(fresh=numbers[-1])
        else:
            self.lean()


# --- the hooks ------------------------------------------------------------------------------------------------------------------
def joined(server) -> Ladders | None:
    """HOOK ds/server.py, by name, at every join, after the trade and what was saved are there."""
    global _now
    from . import events
    old, _now = _now, None
    if old is not None:
        events.forget(old.heard)
    if not (enabled() or build()):
        return None
    _now = Ladders(server)
    tracker = getattr(server, "body_tracker", None)
    if tracker is not None and enabled():
        tracker.held = lambda: holding(server)
    if build() and announce() is not None:
        events.listen(_now.heard, "place")
        _now.lean()                                      # what the save put up again
    log.info("[LADDER] on:%s%s%s", " a climbing body is told no place and no pose" if enabled() else "",
             " and its slide with crouch is no fall" if slide() else "",
             f" the Ladder can be put up ({build()})" if build() else "")
    return _now


def feed_input(server, buttons, throttle_x: int = 0, throttle_y: int = 0) -> None:
    """HOOK ds/server.py, with every input command."""
    if _now is not None and _now.server is server:
        try:
            _now.feed_input(buttons, throttle_x, throttle_y)
        except Exception:  # noqa: BLE001 - the player's other keys come first
            log.exception("[LADDER] a key could not be followed")


def seen(health, location, speed, now: float):
    """HOOK health.PlayerHealth.feed_location, after the glider: the landing speed that counts (None: no landing). It is the
    speed that came in, but for a slide with ALTA_LADDER_SLIDE."""
    if _now is None or not enabled() or getattr(_now.server, "health", None) is not health:
        return speed
    try:
        return _now.seen(location, speed, now)
    except Exception:  # noqa: BLE001 - then the fall counts as always
        log.exception("[LADDER] a place could not be followed")
        return speed


def holding(server) -> bool:
    """HOOK body_report.BodyTracker (to_send, resting_at) through its `held`: True while this player's body climbs."""
    return bool(_now is not None and _now.server is server and _now.climbing and enabled())


def began(server) -> tuple | None:
    """HOOK persistence.Keeper._where: the place the climb began at while the body is on the ladder, else None."""
    return _now.began if holding(server) else None


def word(anim, movement: str) -> str:
    """HOOK body_anim.BodyAnimation.tick: "Climb" while this body climbs (ALTA_LADDER_ANIM), else what it was."""
    if _now is None or not _now.climbing or getattr(_now.server, "body_anim", None) is not anim:
        return movement
    return WORD if switches.on("ALTA_LADDER_ANIM") and enabled() else movement


def mover_values(values: dict, members: int) -> dict:
    """HOOK ds/server.py, the mover's variables: ClimbingMaxSpeed beside the walking speeds (ALTA_LADDER_SPEED)."""
    speed = climbing_speed()
    if not speed or not values:
        return values
    from . import hud_scripts
    if members == hud_scripts.MOVER_SIM_MEMBERS:
        member = CLIMBING_MAX_SPEED
    elif members == hud_scripts.MOVER_VIEWED_MEMBERS:
        member = hud_scripts.mover_viewed_member(CLIMBING_MAX_SPEED)
    else:
        return values
    return values if member is None or member in values else {**values, member: speed}


def _speed_goes_out() -> bool:
    """The mover is sent with a ClimbingMaxSpeed above 0. With the walking speeds off ds/server.py sends the mover none at all."""
    return climbing_speed() > 0.0 and switches.number("ALTA_WALK_SPEED", 600.0) > 0.0


def _fits() -> bool:
    """Script 259's recorded Simulated layout is the one this was written for."""
    from . import script_state, sim
    asset = sim.asset_of(CLIMBING)
    shape = script_state.state_for(asset, 2) if asset is not None else None
    return bool(shape and shape.get("branch_bits") == CLIMBING_BITS and shape.get("var_members") == CLIMBING_MEMBERS)


def climbing_scripts(extra: str) -> str:
    """HOOK ds/server.py, after all the others of the body's script list (Simulated), so that they keep their numbers.
    ALTA_LADDER_BIT: the mover's "12:c" becomes "12:40000c". ALTA_LADDER_SCRIPT: "259:0" at the end, asleep."""
    bit, part = switches.on("ALTA_LADDER_BIT"), switches.on("ALTA_LADDER_SCRIPT")
    if bit and not _speed_goes_out():                    # SEEN, run 045711: the body gets on the ladder and cannot go up or down
        log.warning("[LADDER] ALTA_LADDER_BIT is not sent: without a climbing speed (ALTA_LADDER_SPEED=1) the body sticks to the ladder")
        bit = False
    if not extra or not (bit or part):
        return extra
    items = [x.strip() for x in extra.split(",") if x.strip()]
    if bit:
        for at, item in enumerate(items):
            net, _, bits = item.partition(":")
            if net.strip() == str(MOVER):
                items[at] = f"{net.strip()}:{int(bits or '0', 16) | NOT_DISABLED:x}"
    if part and not any(x.partition(":")[0].strip() == str(CLIMBING) for x in items):
        if _fits():
            items.append(f"{CLIMBING}:0")
        else:
            log.warning("[LADDER] the layout of script 259 is not the recorded one: it is not sent")
    return ",".join(items)


def announce() -> int | None:
    """The ladder's mesh has no number in the game's list: 21200 means it from now on. None: the number is taken."""
    from . import producer
    asset = producer.ds_asset_id(MESH)
    if producer.ANNOUNCED.setdefault(MESH_NUMBER, asset) == asset:
        return MESH_NUMBER
    log.error("[LADDER] the number %d is taken by something else: no ladder can be put up", MESH_NUMBER)
    return None


def gives_back() -> dict:
    """HOOK placing.Placing.gives_back: what taking a Ladder down gives (READ: it is taken apart, 2 to 3 timber)."""
    import random
    return {BACK: random.randint(*BACK_COUNT)}


def prepare(data: dict) -> None:
    """HOOK building.data(), once, before anything is put up (a saved ladder too): the row placing.py puts a Ladder up by.
    placing.picture reads "solid" (bit 47 for this thing alone)."""
    how = build()
    if not how:
        return
    mesh = announce()
    if mesh is None:
        return
    data["placed"][KEY] = {"base": "item", "mesh": mesh, "tilt": TILT, **({"solid": True} if how == "solid" else {})}
