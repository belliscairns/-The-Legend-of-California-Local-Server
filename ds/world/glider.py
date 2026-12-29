"""The glider flies (24 December 2026): Space in the air opens it, F or the ground closes it, no harm at the landing.
NOT SEEN in the game: tested offline only. Off without its switch, and then no byte changes.

  ALTA_GLIDER=1          the server's half: it knows that the wearer is in the air, takes the keys, counts the wear and the
                         landing speed. By itself the game still lets the body drop like a stone: only the fall does no harm
  ALTA_GLIDER_FLIGHT=1   (with ALTA_GLIDER) the game's half, NEVER SENT before, a form of our own reading: the scripts 1872 and
                         382 go out on the body, so that the game falls slowly, and the mover (12) gets the glider's speed.
                         OFF until a hidden run has shown it: a kind of data the game does not know CRASHES it. The two are
                         on the body, asleep, from the join on: a wrong layout shows there already, before anybody jumps
  ALTA_GLIDER_BITS=call  (with ALTA_GLIDER_FLIGHT) also the bits of the "for each" state and of the two calls whose answer is
                         one bit (speed, footsteps). Only if the flight alone is no crash and falls like a stone
  ALTA_GLIDER_BITS=copies  also names the part 382 in a list on the "for each" state 2 (both words: call,copies). A guess: no
                         such list was ever SEEN on a state of this kind. The weapon's script 69 runs 97 by the same kind of
                         state [49] without one, and that works in the game; the lists that were SEEN (purse.py, party_frame.py)
                         are on "for each value" states
Needs ALTA_EQUIPMENT=1 (the glider slot, a right click puts one on). Wear only with ALTA_DURABILITY=1.

WHO FLIES. READ, reader/out/DR_Glider.txt: the glider's part GliderOwner runs on the wearer. While it is on, it hands the
body's mover (DR_CharacterMover, script 12, state 14) other numbers for the air, forces the throttle forward [15] and scales the
speed [16]. The mover runs in the player's own game and is what moves the body (this server takes the place the game reports and
never pulls it back: body_report.py). So the flight is the game's, once it has the part; the server cannot fly for it.
READ, the rules:
  * opens [0 to 4, 43, 71]: 0.66 s in the air, nothing within 2 m under the feet, IA_Jump pressed, cooldown over, not broken;
  * costs 1 durability when it opens and 1 each second (RootScript [5], [13]): equipment.glide and equipment.step do that;
  * closes [9 to 12]: on the ground, dead or bleeding out, or IA_Interact pressed after half a second; that one makes a cooldown
    of half a second;
  * falls at most at TerminalVelocity: 800, 550, 300 units/s for tier 2, 3, 4; broken 1500. Speed x1.5, x2, x2.5; broken x0.5.
    C_FallDamage begins at 1000, so whoever lands with a whole glider is not hurt; with one that broke in the air it is 31 %.
  * pitch: IA_WeaponSlot9 and 10 tilt it by up to 70, which multiplies the fall by up to 11 and lets it gain speed. That is worked
    out in the game's part; the server does NOT count it (a dive into the ground does no harm here).
WHICH BITS (25 December 2026, corrected before the first run; READ unless said otherwise):
  * a copy its maker has linked has its ProxyImplementIn bit: 38 here. Three of the four parts of this kind that were SEEN have
    it (711, 97, 4050; the spear's 2798 runs without). It was missing.
  * an "Invoke State" has one bit of its own and one for each WHILE link the interface hands out (MEASURED over the reader's
    text: so in 1,248 of 1,474, the others have more; ITF_IMovement 1 bit, ITF_ICharacterMoverData 2: it has a link "Data").
    Bit 10 is that link of the mover, with a record in it that is not sent. The further bits of an "Implement in" state,
    which are links too, close the game (run 153701, challenge_list.py). That those of an Invoke State do as well is INFERRED;
    in the forms that were SEEN I found none set. It was set; now only bit 9 is. A single first bit was SEEN (711 bit 2,
    2798 bit 30).
  * bit 12, "if ^Active", starts the trail [18] at sockets of a mesh that is not sent. It was set; now it is not.
  * the root's bit 3, "if Active", holds only the wear and the game's telemetry: the server counts the wear. Not sent any more.
    Its bit 2, "for each owner": party_frame.py's list of the same kind was SEEN with it at 0. Only with ALTA_GLIDER_BITS=call.
  * the speed [16] is a link INTO the mover, and the mover's factor (member 21) is a variable the server sends: SEEN, the game
    uses the number sent (run 035059, ALTA_RUN). So the glider's speed goes there: body_state(), a SEEN form. The falling
    numbers [14] are values the mover asks for by itself (TerminalVelocityOverride), so only 382 can give them.
OURS:
  * the server hears of the place about four times a second and knows the land's height, but no roof, rock or bridge. "In the
    air" is therefore: at least 2 m over the land AND sinking faster than somebody walks downhill (SINKING). The 0.66 s are
    counted from where a free fall as fast as this one began, not from the report that showed it (that was up to 0.5 s late);
  * the ground is: no longer sinking, or less than half a metre over the land.
NOT DONE: the start from the ground of Condor's Wing II (Apply Movement Impulse 3000 upward, DR_Glider_Legendary_VerticalBoost):
it is an action in the game's own part of another script, whose layout was never recorded. /gear launch is still only the cost.
The glider's picture on the back, its sound and trail, the arms on its bar and the game's own key hints are states of 382 that
are left off: a first flight shows only that one falls slowly and forward."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.glider")

SWITCH, FLIGHT, BITS_SWITCH = "ALTA_GLIDER", "ALTA_GLIDER_FLIGHT", "ALTA_GLIDER_BITS"
JUMP, USE = 20, 25                                       # button bits, input_actions.json: IA_Jump, IA_Interact
AIR_SECONDS, UNDER, COOLDOWN, CLOSABLE = 0.66, 200.0, 0.5, 0.5       # READ
SINKING = 250.0                                          # OURS: units a second downward
GROUND = 50.0
BROKEN_FALL, BROKEN_SPEED = 1500.0, 0.5                  # READ
JUMPED = 3000.0                                          # units in one report: the player was put somewhere else

ROOT, OWNER = 1872, 382                                  # NetIds of DR_Glider's RootScript and of its part GliderOwner
ROOT_MEMBERS, OWNER_MEMBERS, ROOT_NODES = 10, 10, 15     # Simulated form
R_OWNER, R_SPEED, R_SPEED_IN, R_FALL, R_FALL_IN, R_ACTIVE = 4, 5, 6, 7, 8, 9
O_PITCH, O_PITCH_MIN, O_PITCH_SPEED, O_SINKS, O_SRC = 2, 3, 5, 6, 7
EACH = 2                                                 # RootScript state 2, "for each owner": it names its copy
ROOT_BITS, ROOT_CALLS = 0, 1 << 2                        # for each owner: see WHICH BITS
#            power [6]  VelocityZ < 0 [13]  mover data [14]  linked [53]
OWNER_BITS = 1 << 0 | 1 << 8 | 1 << 9 | 1 << 38
OWNER_CALLS = 1 << 11 | 1 << 34                          # speed [16], footsteps [39]
OWNER_NEVER = 1 << 10                                    # the link "Data" of [14]: see WHICH BITS
MOVER, MOVER_MEMBERS, SCALAR = 12, 38, 21                # DR_CharacterMover: MovementScalarFinal (run_anim.py, SEEN)

_now = None                                              # the Glider of the newest join


def _on(name: str) -> bool:
    return switches.on(name, other=True)


def enabled() -> bool:
    return _on(SWITCH)


def calls() -> bool:
    return "call" in _words()


def _words() -> set:
    return {w.strip() for w in switches.text(BITS_SWITCH).lower().split(",")}


class Glider:
    def __init__(self, server) -> None:
        self.server, self.world, self.worn = server, server.world, server.equipment
        self._held, self._last, self._air_since, self._opened, self._ready = frozenset(), None, None, 0.0, 0.0
        self.sinking, self._flat = 0.0, 0
        self._told = None                                # the mover's factor while it is open, as last sent
        self._told_broke = False                         # the game knows that it broke in the air
        self._up = False                                 # it was opened and is not closed: also when it broke meanwhile

    clock = property(lambda self: self.world.clock)
    open = property(lambda self: self._up)
    broke = property(lambda self: self._up and not self.worn.gliding)      # equipment.step closes it at 0 durability

    def over(self, location) -> float | None:
        """Units between the feet and the land; None: not known."""
        placing = getattr(getattr(self.server, "trade", None), "placing", None)
        land = getattr(placing, "land", None)
        known = land.at(location[0], location[1]) if land else None
        return None if known is None else location[2] - known

    # -- where the player is: health.PlayerHealth.feed_location --
    def seen(self, location, speed: float | None) -> float | None:
        """Each place the game reports, with the landing speed health.py worked out (None: no landing). -> the speed that
        counts. While it is open the fall begins anew with every report, so only what is fallen after closing it counts."""
        now, last = self.clock, self._last
        if last is not None and now - last[1] < 0.05:
            return speed
        self._last = (tuple(location), now)
        if last is None or max(abs(a - b) for a, b in zip(location, last[0])) > JUMPED or tuple(location) == (0.0, 0.0, 0.0):
            self._stop("put somewhere else")
            self._air_since = None
            return speed
        self.sinking = (last[0][2] - location[2]) / (now - last[1])
        above = self.over(location)
        low = above is not None and above < GROUND
        if self.sinking >= SINKING and (above is None or above > UNDER):
            if self._air_since is None:                  # READ mover [14]: gravity; the speed is that of the middle of the step
                from .health import GRAVITY
                self._air_since = (last[1] + now) / 2 - min(self.sinking / GRAVITY, 1.0)
        elif self.sinking < 20.0 or low:
            self._air_since = None
        if not self._up:
            return speed
        if self.broke and not self._told_broke:          # it broke in the air: other numbers for the game's part
            self._told_broke = True
            self._changed()
        most = BROKEN_FALL if self.broke else float(self.worn.fall_speed() or BROKEN_FALL)
        self._flat = self._flat + 1 if self.sinking < 20.0 else 0
        self.world.health.falls._reset(location[2])
        if speed is None and self._flat < 2 and not low:
            return None
        self._stop("landed")
        self._air_since = None
        return most if speed is None else min(most, speed)

    # -- the keys --
    def why_not(self) -> str:
        """"" when Space opens it now."""
        riding = getattr(self.server, "riding", None)
        if "glider" not in self.worn.worn:
            return "no glider"
        if self._up:
            return "open already"
        if self.clock < self._ready:
            return "cooldown"
        if riding is not None and riding.state != "off":
            return "riding"
        if self._air_since is None or self.clock - self._air_since < AIR_SECONDS:
            return "not in the air"
        return ""

    def feed_input(self, buttons, blocked: bool = False) -> None:
        held = frozenset(buttons)
        pressed, self._held = held - self._held, held
        if self._up:
            if self.world.health.current <= 0:
                self._stop("down")
            elif USE in pressed and not blocked and self.clock - self._opened >= CLOSABLE:
                self._stop("closed by hand")
                self._ready = self.clock + COOLDOWN
            return
        if JUMP not in pressed or blocked or self.why_not():
            return
        try:
            said = self.worn.glide()
        except ValueError as ex:
            if "broken" in str(ex):
                self._say("Your glider is broken.")      # READ: GliderBroken; chat.HINTS has a banner for "Your ... is broken."
            return
        self._up, self._opened, self._flat, self._told_broke = True, self.clock, 0, False
        log.info("[GLIDER] open at %.0f units/s down: %s", self.sinking, said)
        self._changed()

    def _stop(self, why: str) -> None:
        if not self._up:
            return
        self.worn.gliding = self._up = False
        log.info("[GLIDER] closed after %.1f s: %s", self.clock - self._opened, why)
        self._changed()

    def _changed(self) -> None:
        changed = getattr(getattr(self.server, "panels", None), "_changed", None)
        if callable(changed) and _on(FLIGHT):            # only then is anything of it in the body's data
            changed()

    def _say(self, text: str) -> None:
        lines = getattr(getattr(getattr(self.server, "panels", None), "chat", None), "lines", None)
        if lines is not None:
            lines.append(text)

    # -- the game's half --
    def numbers(self) -> tuple[float, float]:
        """(speed, fastest fall) for the game's part."""
        if self.broke:
            return BROKEN_SPEED, BROKEN_FALL
        return float((self.worn.glider() or {}).get("speed_multi") or 1.0), float(self.worn.fall_speed() or BROKEN_FALL)

    def body_state(self, state: dict) -> dict:
        """The mover's state with the glider's speed. The state it gets is the one sent last, so it is set back here too."""
        values = state.get("var_values") or {}
        from . import run_anim
        run = run_anim.of(self.server)
        sprint = run is not None and run.on and "scalar" in run_anim.shows()
        if self._up and _on(FLIGHT):                     # READ mover [46]: the sum of the factors, less one for each beyond the first
            self._told = self.numbers()[0] + (run_anim.FACTOR - 1.0 if sprint else 0.0)
            return dict(state, var_values={**values, SCALAR: self._told})
        told, self._told = self._told, None
        if told is not None and not sprint and values.get(SCALAR) == told:       # nobody set it back meanwhile
            return dict(state, var_values={**values, SCALAR: 1.0})
        return state


# --- the hooks --------------------------------------------------------------------------------------------------------
def feed_input(server, buttons, blocked: bool) -> None:
    """HOOK ds/server.py, with every input command."""
    if _now is not None and _now.server is server:
        try:
            _now.feed_input(buttons, blocked)
        except Exception:  # noqa: BLE001 - the player's other keys come first
            log.exception("[GLIDER] a key could not be answered")


def seen(health, location, speed):
    """HOOK health.PlayerHealth.feed_location: the landing speed that counts."""
    if _now is None or getattr(_now.world, "health", None) is not health:
        return speed
    try:
        return _now.seen(location, speed)
    except Exception:  # noqa: BLE001 - then the fall counts as always
        log.exception("[GLIDER] a place could not be followed")
        return speed


def body_state(server, net: int, state: dict) -> dict:
    """HOOK ds/server.py state_now, last of all: after run_anim.py and downed.py, which write the same number. Never raises.
    Not named live_state: that one is panels.py's."""
    if net != MOVER or _now is None or _now.server is not server or state.get("var_members") != MOVER_MEMBERS:
        return state
    try:
        return _now.body_state(state)
    except Exception:  # noqa: BLE001 - then the body keeps its pace
        log.exception("[GLIDER] the speed was not told")
        return state


def with_copies(instances: list) -> list:
    """HOOK panels.HudPanels.with_copies: the two scripts at the end of the body's list, asleep until it opens."""
    if not (enabled() and _on(FLIGHT)) or any(net == ROOT for _, net, _ in instances):
        return instances
    from .shop_window import _shape
    root, owner = _shape(ROOT), _shape(OWNER)
    if not root or not owner or (root["var_members"], owner["var_members"]) != (ROOT_MEMBERS, OWNER_MEMBERS):
        log.warning("[GLIDER] the layouts of 1872 and 382 are not the recorded ones: the flight is not sent")
        return instances
    number = max(n for n, _, _ in instances) + 1
    return [*instances, (number, ROOT, root), (number + 1, OWNER, dict(owner, parent=number))]


def live_state(netid: int, state: dict, entity: int, instances: dict) -> dict | None:
    """HOOK panels.HudPanels.live_state. None: not ours."""
    if netid not in (ROOT, OWNER) or not (enabled() and _on(FLIGHT)) or not {ROOT, OWNER} <= set(instances):
        return None
    from .inventory import EntityRef
    from .mail_window import entity_copies
    if _now is None or not _now.open:
        return {**{k: v for k, v in state.items() if k not in ("custom_data", "nodes")}, "branch_value": 0, "var_values": {}}
    speed, fall = _now.numbers()
    if netid == ROOT:
        told = {"nodes": ROOT_NODES, "custom_data": {EACH: entity_copies([(instances[OWNER], entity)])}} if "copies" in _words() else {}
        return dict(state, branch_value=ROOT_BITS | (ROOT_CALLS if calls() else 0), **told,
                    var_values={R_OWNER: EntityRef(entity), R_SPEED: speed, R_SPEED_IN: speed, R_FALL: fall, R_FALL_IN: fall, R_ACTIVE: True})
    return dict(state, branch_value=OWNER_BITS | (OWNER_CALLS if calls() else 0),
                var_values={O_PITCH: 0.0, O_PITCH_MIN: -70.0, O_PITCH_SPEED: 1.0, O_SINKS: -fall, O_SRC: EntityRef(entity)})


def joined(server) -> Glider | None:
    """For ds/server.py, by name, after the equipment is made."""
    global _now
    _now = None
    if not enabled():
        return None
    if getattr(server, "equipment", None) is None:
        log.warning("[GLIDER] off: nothing is worn on this server (ALTA_EQUIPMENT=1)")
        return None
    _now = Glider(server)
    log.info("[GLIDER] on: Space in the air opens it, F closes it; the flight itself is %s", "sent (NEVER SEEN)" if _on(FLIGHT) else "not sent")
    return _now
