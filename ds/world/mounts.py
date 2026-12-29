"""Mounting, riding and dismounting the owned animal of horses.py.

Switch: ALTA_MOUNTS=1 (from_env returns None without it). A second switch, ALTA_MOUNTS_WIRE=1, only makes
wire_plan() answer; this module itself sends NOTHING of it. NOT SEEN IN THE GAME.

READ (reader/out):
  DR_Horse (118)        v59 Mounter (Remote member 41, Entity, saved), v63 Passenger (43), v79 DisableMounting,
                        v83 IsDowned (54), v91 ShouldSprint (58), v81 HoldReins (53). The part that runs on the
                        rider says its state: "Mount", "Dismount", "Gallop" (ShouldSprint and weapon slot 0), else
                        "Ride"; DismountSide "Right". Action 299: a trait can make the horse refuse.
                        Bond grows .08 a second galloping, .03 ridden, 0 otherwise (actions 245 to 247).
                        There is NO stamina variable in DR_Horse: a horse gallops as long as one likes.
  DR_HorseOwner (903)   v5 RidingHorse (Remote member 1, Entity), v10 Riding.
  DR_Component_MountableObject (1075, part 8203)  seats of carts and benches: State "SittingDown", "Seated",
                        "MovingOut", "StandingUp"; the rider is attached to the seat and its movement is not predicted.
  While riding, the game moves the HORSE with the rider's keys (the horse script runs on the rider's game), and
  the rider's body is attached to it. So the place the game reports for the body is the animal's place.
OURS: reach, the seconds of getting on and off, the speeds of trot and gallop (walk 113.5 is READ from
  data/creatures.json). All in data/horses.json under "ours".

HORSE GEAR (23 December 2026, with horses.py's ALTA_HORSE_GEAR=1; without it nothing here changes):
  READ  horseshoes give HorseTrait_GallopSpeedMulti 0.1, the unique saddle HorseTrait_BondExpMulti 0.2: `speed`
        and the bond of a ridden second count them (INFERRED: as a share added to 1, like the game's other Multi
        stats; where DR_Horse reads them was not followed).
  READ  DR_Component_HorseEquipment: gear wears only at a gallop (.025) or a canter (.01). The server has the gaits
        walk, trot and gallop; "trot" is not the game's canter, so only the gallop wears (OURS: no fourth gait).
THE J PROMPT AND THE SEAT, what is known and what is missing (nothing of it was ever SEEN):
  READ  DR_Horse state 8: the prompt "Mount" (text key DR_Horse.InteractPrompt.Mount, input IA_Interact) is made BY
        THE HORSE'S OWN SCRIPT in the game, while it has no Mounter and DisableMounting is false. So the prompt
        needs the horse to be sent as an entity that runs script 118 with its interaction part, OwnerEntity (member
        42) = the player's body and Summoned (member 59 Remote) true. Today the animal is a bare creature spawn.
  (24 December 2026: 118 CAN be sent with values, SEEN with horse_window.py in runs 033218, 034845, 035413, 040808, members 24 and 55 and
  bits 50, 58, 177; so (1) below is out of date. What is built since then is in saddle.py, ALTA_RIDE.)
  MISSING  (1) a recorded start of script 118 and of its parts (7849 is one of them): the horse has over 90 variables
        and none of their start values was ever recorded from a real server; sending guesses is the kind of
        unknown form that crashes the game. (2) the answer to the key: the game sends an interaction request and
        the server has to set PendingMounter, then Mounter (member 41) on the horse and RidingHorse (903 member 1)
        on the rider; `wire_plan` says exactly these two, and no run has shown that the rider then sits.
        (3) the rider's animation part (HorseState "Mount", "Ride", "Gallop", "Dismount") and the attach to the seat.

What works today without new script data: the state machine here, the animal's thing following the reported
place of the rider, bond, stamina, chat lines. What needs a game run by the master: the rider sitting on the
animal and the game moving it (Mounter and RidingHorse on the wire, wire_plan()).
"""
from __future__ import annotations

import logging
import math
import os

from . import horses
from .. import switches

log = logging.getLogger("ds.mounts")

OFF, MOUNTING, RIDING, DISMOUNTING = "off", "Mount", "Ride", "Dismount"      # READ: the rider's HorseState names
GAITS = ("walk", "trot", "gallop")
HORSE, OWNER = 118, 903                                  # NetIds of DR_Horse and DR_HorseOwner
MOUNTER, RIDING_HORSE = 41, 1                            # Remote member numbers (READ)
# Button bits, ds/world/input_actions.json. READ in the game's key settings (IA_UtilityItem.uasset): the key H is named
# "Summon Mount". Y is its "Horse Overview" window, which the server cannot draw (windows.py), so Y calls the animal too.
GET_ON, CALL = 26, frozenset((17, 51))                   # IA_AlternateInteract (Z); IA_UtilityItem (H), IA_HorsePanel (Y)
KEYS = CALL | {GET_ON}
F_KEY, F_AFTER = 25, 2.5                                 # IA_Interact; READ script 936, state 9
# READ DR_HorseOwner.txt (903; the script itself is not sent, so the game does nothing at H by itself):
#   [23][24] the key is dead while swimming, riding or sitting in a stagecoach (swimming is not looked at here);
#   [46][50] nobody to call: the message NoActiveMount; [45][52] RespawnTimer above 0: MountInjured (horses.Stable.call says both);
#   [7] to [11] the whistle takes 35/30 s: the arm (IsWhistling, script 9 [26][27] HandState "Whistle") when the hands are free,
#   else only the voice AAE_VO_Player_WhistleCall; [12] to [21] after one more second the animal comes, or is put 500 to 4000 away.
# NOT DONE: [44][54] CannotCallInMine, and the weapon is not put away for the whistle. The whistle is NOT SEEN in the game.
SUMMON, WHISTLE_WORD, WHISTLE_VOICE = 17, "Whistle", "AAE_VO_Player_WhistleCall"


def _on(value: str) -> bool:
    return switches.is_on(value)


class Riding:
    def __init__(self, stable: horses.Stable, say=None) -> None:
        self.stable, self.rules = stable, stable.rules
        self.say = say or (lambda line: None)
        self.state, self.gait = OFF, "walk"
        self.server = None                       # from_env: where the body's animation is (the arm of the whistle)
        self._left = 0.0                         # seconds left of getting on or off
        self._last: tuple | None = None
        self._held = set(KEYS)
        self._offer = None
        self._hint = ""
        self._f_held, self._rides_since, self._f_chest = True, 0.0, None      # f_gets_off

    def _notice(self, text, banner=True):
        from . import hud_status
        log.info("[MOUNT] %s", text)
        self.say(text)
        if banner and hud_status._now is not None:
            hud_status._now.say(text)

    def f_gets_off(self, buttons, blocked) -> bool:
        """ALTA_RIDE_F=1: F gets the rider off too. READ script 936, states 9, 17 and 18: IA_Interact, from 2.5 s after getting on.
        OURS: not while F is for something else, a thing that has the button (prompts.py), a chest in reach (also one that
        this press just opened), a shopkeeper, or a box or station that trade.py finds in its wider view."""
        held, clock = F_KEY in buttons, self.stable.world.clock
        pressed, self._f_held = held and not self._f_held, held
        if self.state != RIDING:
            self._rides_since = clock if self.state == MOUNTING else self._rides_since
            return False
        if not switches.on("ALTA_RIDE_F"):
            return False
        world, loot, trade = self.stable.world, getattr(self.server, "loot", None), getattr(self.server, "trade", None)
        yaw = getattr(trade, "yaw", None)
        before, self._f_chest = self._f_chest, loot.nearest(yaw) if loot is not None and yaw is not None else None
        if not pressed or blocked or clock - self._rides_since < F_AFTER:
            return False
        if getattr(world, "aimed", None) not in (None, self.stable.number) or before is not None or self._f_chest is not None:
            return False
        if trade is not None:                            # trade.py has had this F already
            from . import prompts
            up = trade.placing.near()
            if trade.shops.near() is not None or up is not None and (not prompts.on() or prompts.shown(world, up) is not None):
                return False
        self._notice(self.dismount())
        return True

    def controls(self, buttons, moving, blocked, keeper=None):
        if not self.f_gets_off(buttons, blocked):
            self._controls(buttons, moving, blocked, keeper)

    def _controls(self, buttons, moving, blocked, keeper=None):
        """Z is alternate interact. Leave F free for vendors, loot and campfires. H calls the animal (so does Y)."""
        held = KEYS.intersection(buttons)
        pressed, self._held = held - self._held, held
        s = self.stable
        if blocked or s._owner() is None:
            self._offer = None
            return
        if self.state != OFF:
            if 26 in pressed and self.mounted:
                self._notice(self.dismount())
            elif self.state == RIDING:
                wanted = "walk" if not moving else "gallop" if 18 in buttons else "trot"
                if self.gait != wanted:
                    self.set_gait(wanted)
                    log.info("[MOUNT] gait %s", self.gait)
            return
        if s.animal is None:
            if SUMMON in pressed:                        # READ [46][50]: H with nobody to call says so (Y is the window's key)
                self._notice(s.call())
            if keeper is None or not horses.quick_buy():
                self._offer = None
                if getattr(s.world, "aimed", None) is None:      # ALTA_PROMPTS: he only looks at another thing beside the keeper
                    self._hint = ""
                return
            kind, key = ("mule", "Shift+Z") if 18 in buttons else ("horse", "Z")
            price, currency = s.price(kind)
            now = s.world.clock
            if self._hint != "buy":
                self._hint = "buy"
                from . import prompts                    # its button stands where the banner would (SEEN, run 032108)
                self._notice("Stable  |  Z for horse, Shift+Z for mule", banner=not prompts.on())
            if 26 in pressed:
                offer = keeper, kind, price, currency
                if self._offer and self._offer[0] == offer and now <= self._offer[1]:
                    self._offer = None
                    message = s.buy(kind)
                    self._notice(f"{kind.title()} purchased  |  H to call it" if s.animal else message)
                else:
                    self._offer = offer, now + 5
                    self._notice(f"{kind.title()} for {price:g} {currency}  |  Press {key} again within 5s")
            return
        if CALL & pressed:
            self._notice(s.call())
            if s._whistle == horses.WHISTLE_SECONDS:     # it was called just now (call() refuses a hurt or ridden one)
                self._whistles()
        if s.number is None or not s._in_reach(self.rules["mount_reach"]):
            self._hint = ""
        elif 26 in pressed:
            self._notice(self.mount() + " Shift to gallop, Z to get off.")
        elif self._hint != "ride":
            self._hint = "ride"
            from . import box_panel, prompts         # as above (SEEN, run 035528)
            keys = "F to mount  |  Z for its bags" if prompts.on() and box_panel.bags_on() else "Z to mount"      # ALTA_BAGS_PANEL
            self._notice(keys + "  |  H to call your horse", banner=not prompts.on())

    def _whistles(self) -> None:
        """The player is seen or heard whistling, see SUMMON. Never raises: the call itself has happened."""
        try:
            anim = getattr(self.server, "body_anim", None)
            if anim is not None and hasattr(anim, "hand") and anim.hand(WHISTLE_WORD, horses.WHISTLE_SECONDS):
                return
            from . import sound
            sound.play(self.stable.world, WHISTLE_VOICE)
        except Exception as ex:  # noqa: BLE001
            log.error("[MOUNT] the whistle could not be shown: %s: %s", type(ex).__name__, ex)

    mounted = property(lambda self: self.state in (MOUNTING, RIDING))

    def _gear(self, stat: str) -> float:
        try:
            return float(self.stable.gear_stat(stat))
        except Exception:  # noqa: BLE001 - a stable without gear
            return 0.0

    def speed(self) -> float:
        if self.state != RIDING:
            return 0.0
        fast = self.stable.animal.stats.get("speed", 1) if self.stable.animal is not None else 1
        speed = float(self.rules["speed"][self.gait]) * horses.SPEED[fast - 1]          # READ: C_HorseStat_Speed; on which gaits is ours: all
        return speed * (1.0 + self._gear("HorseTrait_GallopSpeedMulti")) if self.gait == "gallop" else speed

    # --- getting on and off ----------------------------------------------------
    def mount(self) -> str:
        s, a = self.stable, self.stable.animal
        if self.state != OFF:
            return "You are already on it."
        if a is None:
            return "You own no animal."
        if not a.alive:
            return f"{a.name} is down."                  # READ: IsDowned stops mounting
        owner = s._owner()
        if owner is None or s.number is None or s._far(a.place, owner) > self.rules.get("mount_reach", 300.0):
            return f"{a.name} is too far away."
        self.state, self._left, self.gait = MOUNTING, float(self.rules.get("mount_seconds", 1.0)), "walk"
        s.ridden, a.following, self._last = True, False, owner
        return f"You get on {a.name}."

    def dismount(self) -> str:
        if self.state not in (MOUNTING, RIDING):
            return "You are not riding."
        self.state, self._left = DISMOUNTING, float(self.rules.get("dismount_seconds", 1.0))
        return "You get off."

    def set_gait(self, gait: str) -> str:
        if self.state != RIDING:
            return "You are not riding."
        if gait not in GAITS:
            return "Gaits: " + ", ".join(GAITS) + "."
        self.gait = gait
        return f"{gait.capitalize()}."

    def _off(self) -> None:
        self.state, self.gait, self.stable.ridden = OFF, "walk", False

    # --- the step --------------------------------------------------------------
    def step(self, dt: float) -> None:
        s, a = self.stable, self.stable.animal
        if self.state == OFF:
            return
        if a is None or not a.alive:             # it died under the rider, or was taken away: the rider stands
            self._off()
            self.say("You are thrown off.")
            from . import knockdown                      # ALTA_KNOCKDOWN=horse
            knockdown.horse_down(self)
            return
        rider = s._owner()
        if self.state in (MOUNTING, DISMOUNTING):
            self._left -= dt
            if self._left <= 0.0:
                if self.state == MOUNTING:
                    self.state = RIDING
                else:                            # READ: DismountSide "Right"; the animal stays where it was ridden to
                    self._off()
            return
        if rider is not None:                    # the animal is where the game says the rider is
            if self._last is not None and s._far(rider, self._last) > 1.0:
                yaw = math.degrees(math.atan2(rider[1] - self._last[1], rider[0] - self._last[0]))
            else:
                yaw = None
            s._put(rider, yaw)
            self._last = rider
        gain = (0.08 if self.gait == "gallop" else 0.03) * (1.0 + self._gear("HorseTrait_BondExpMulti"))   # READ
        s.gain_bond(gain * dt)
        if hasattr(s, "gear_moved"):
            s.gear_moved(self.gait, dt)

    # --- chat ------------------------------------------------------------------
    def answer(self, text: str) -> str | None:
        words = text.strip().lower().split()
        if not words or words[0] not in ("/mount", "/dismount", "/gait"):
            return None
        if words[0] == "/mount":
            return self.mount()
        if words[0] == "/dismount":
            return self.dismount()
        return self.set_gait(words[1] if len(words) > 1 else "")

    # --- saving: leaving the game always ends the ride, the animal stays where it stood ---
    def dump(self) -> dict:
        return {}

    def load(self, saved: dict) -> None:
        self._off()

    # --- NOT SEEN IN THE GAME --------------------------------------------------
    def wire_plan(self, rider_entity: int) -> dict | None:
        """What a game run would have to put on the wire, as plain facts for the master; nothing is sent here.
        Both members are of kind Entity: check data/script_state.json holds that layout for 118 and 903 first."""
        if not _on(switches.text("ALTA_MOUNTS_WIRE")) or self.stable.number is None:
            return None
        on = self.mounted
        return {"not_seen_in_the_game": True,
                "horse": {"entity": self.stable.number, "script": HORSE,
                          "members": {MOUNTER: rider_entity if on else None}},
                "owner": {"entity": rider_entity, "script": OWNER,
                          "members": {RIDING_HORSE: self.stable.number if on else None}}}


def from_env(stable: horses.Stable | None, say=None, server=None) -> Riding | None:
    if stable is None or not _on(switches.text("ALTA_MOUNTS")):
        return None
    log.info("[MOUNT] riding is on (ALTA_MOUNTS)")
    from . import saddle                         # ALTA_RIDE: the same keys, with the horse really under the rider
    if saddle.enabled():
        return saddle.make(stable, say, server)
    from . import horse_rules                    # ALTA_HORSE_RULES: Riding itself without it
    riding = horse_rules.rider_class(Riding)(stable, say)
    riding.server = server
    return riding
