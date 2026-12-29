"""Hold aim to draw a bow. Only a new fire press during a draw releases the arrow."""
import logging
import os

from . import gun_arms, tracer
from .chaser import Chaser
from .weapons import AIM, FIRE, NEXT_SLOT, PREVIOUS_SLOT, SHEATHE, SLOT_KEYS
from .. import switches

DRAW_SECONDS = 0.5
ADS_SECONDS = 0.20
ANIM_PART = 97  # DR_PlayerWeapon_Firearm, Proxy10. State 11 drives the arms and bow string.
ARROW_SCRIPT = 1660  # DR_PlayerWeapon_PlayerScript_Bows, state 2 uses the animated arrow_socket.
POSE_INSTANCE = 1900  # below tip_widget.FIRST_INSTANCE and above the hands and health bar
ARROW_INSTANCE = POSE_INSTANCE + 1
# ALTA_BOW_SOUND=1 (25 December 2026, the owner: "bow no draw sound"): nothing ever asked for the player's own draw. READ the names in
# data/sounds.json. The game's two loops (Draw_Lp, Draw_Pull_Lp) are left out: a sound that is started this way cannot be stopped.
DRAW_START, DRAW_FULL, DRAW_END = "AAE_Wpn_Bow_Draw_Start", "AAE_Wpn_Bow_Draw_FullPower", "AAE_Wpn_Bow_Draw_End"
# ALTA_BOW_ARMS=1: the bow stays up while the aim button is held, the string and the reload arm take the game's own time. NOT SEEN.
# (25 December 2026, the owner: "bow no draw animation".) The draw was sent, but it was cut
# short: any click ended it, the aim and the string took OURS 0.2 and 0.5 s, at the shot the arms fell back at once, and the arm that
# fetches the next arrow stood still (gun_arms.py leaves the bow out). READ, now used:
# - DCR_Weapon_WoodenBow: ZoomInDuration and ZoomOutDuration 0.833333, ChargeDuration 1, AllowReloadWhileADS.
# - DR_Lib_PlayerWeapons 11 and 12: ADSProgress goes up while the aim button is held and comes down over the same time.
# - DR_PlayerWeapon_Firearm 109 and 111: ChargeProgress goes up over ChargeDuration and back twice as fast. 36 to 42: the aim
#   button counts during the reload too, as long as an arrow is on the string or in the backpack.
# - The same script 97, state 11: ReloadLoopProgress, for a bow as for a gun.
# The scripts and their members are those that are sent today; only the values differ. Left out: what mods do to the aim's time.
ZOOM_SECONDS = 0.833333
# ALTA_BOW_ARROW=1 (27 December 2026, the owner: "loading and shooting arrows animation works but bugged with the arrow and consecutive
# reloads"): the arrow and the bow's part stay on the body as long as the bow is in the hand. NOT SEEN.
# MEASURED (offline, with his switches and the times of his run 232043): the arrow was sent only while the string was drawn. It was missing
# at rest, and from the shot to the end of the reload: the arm fetched nothing, and the arrow then stood on the string at once. Script 97
# left the body at rest too. INFERRED: that this is what he saw.
# READ, now used:
# - DR_PlayerWeapon_PlayerScript_Bows 0 to 2: the arrow is on the bow while one is loaded or in the backpack, drawn or not. Only during the
#   shot's recovery and the reload is it hidden, until the clip that is played says "ShowArrow".
# - The clips of the bow (their PuVisibilityTriggerEvent): only CLP_WEAP_P1P_Bow_ADS_Arrow_Nock says it, from its first frame to its last.
#   The bow's graph (AGV_Bow_Weapon_1P_Default) plays that one for a reload with the aim held, and Hip_Idle_Arrow_Nock, which does not
#   say it, for one from the hip. So: with the aim held the arrow comes with the reload, from the hip when the reload is over.
# - The same graph has a pose for "no arrow left" (TotalAmmoRemaining 0), which script 97 tells it: without 97 it is always 0.
# OURS: the server works out when the arrow is hidden and takes bit 0 of 1660 away. The game does it by itself from the bow's own values
# (script 69, "Implement Out", bit 20), which were never sent. Both scripts, their members and bit 0 are those that are sent today.
SWITCH = set(SLOT_KEYS) | {NEXT_SLOT, PREVIOUS_SLOT, SHEATHE}
log = logging.getLogger("ds.bow")


def from_env(combat):
    if combat is not None and switches.on("ALTA_BOW_DRAW"):
        return BowDraw(combat)


def arms_on() -> bool:
    return switches.on("ALTA_BOW_ARMS")


def arrow_on() -> bool:
    return switches.on("ALTA_BOW_ARROW")


def _go(chaser, up: bool, rate: float, frame: int):
    """This value on its way to 1 or to 0 from where it is now. None: it was never raised."""
    if chaser is None and not up:
        return None
    if chaser is not None and chaser.target == float(up):
        return chaser
    return Chaser.towards(max(1, frame), min(1.0, max(0.0, chaser.value(frame))) if chaser is not None else 0.0, rate, float(up))


class _Reload(gun_arms.GunArms):
    """How far the reload is, worked out as for the guns."""
    def _gun(self):
        w = self.hands.held
        return w if w is not None and w.word == "Bow" else None


class BowDraw:
    def __init__(self, combat):
        self.combat = combat
        combat.anim.bow_draw = self
        self.pose = switches.on("ALTA_BOW_POSE", True)
        self.aim = self.pull = None
        self.started = None
        self.buttons = frozenset()
        self.visual = None
        self.raised = False                              # ALTA_BOW_ARMS: the aim button counts, also while the next arrow is fetched
        self.nocked = False                              # ALTA_BOW_ARROW: what the game was told last, see _on_bow
        self.fetch = _Reload(combat.anim)
        self.fetch.want = frozenset(("reload",))

    def _arms(self, drawing: bool, frame: int) -> dict | None:
        """Moves aim and string on. -> the reload's values for script 97, or None: nothing moves."""
        hands = self.combat.anim
        w = hands.held
        if w is None or not hands.ready or hands.slots.get(hands.slot) not in tracer.ARROWS:
            self.aim = self.pull = None
            return None
        self.aim = _go(self.aim, self.raised, 1 / ZOOM_SECONDS, frame)
        self.pull = _go(self.pull, drawing, (1 if drawing else 2) / self.draws, frame)
        if self.aim is not None and not self.raised and not self.aim.value(frame):
            self.aim = None                              # all the way down
        if self.pull is not None and not drawing and not self.pull.value(frame):
            self.pull = None
        fetching = self.fetch.reload(frame)
        return fetching if fetching or self.aim is not None or self.pull is not None else None

    @property
    def draws(self) -> float:
        """How long the string takes: the bow's own ChargeDuration when the arms follow it (ALTA_BOW_ARMS) or the strength does."""
        hands = self.combat.anim
        if arms_on() and hands.held is not None and hands.held.charge:
            return hands.held.charge
        from . import fight_more                         # ALTA_FIGHT=pull: as long as the pull takes, with ALTA_BOW_PULL
        return fight_more.draw_seconds(hands, DRAW_SECONDS)

    def _has_arrow(self) -> bool:
        """One is on the string or in the backpack (or arrows are not counted)."""
        hands = self.combat.anim
        return bool(hands.rounds.get(hands.slot) or not hands._counts_ammo(hands.slots.get(hands.slot))
                    or hands.ammo_for(hands.slot)[0])

    def _on_bow(self) -> bool:
        """ALTA_BOW_ARROW=1: the arrow is on the bow all the time, and in the hand that brings the next one; hidden after a shot."""
        hands = self.combat.anim
        if not self._has_arrow():
            return False
        if hands.reload:
            return self.raised
        return bool(hands.rounds.get(hands.slot)) or hands.clock() >= hands._attack_until       # else it was just shot

    def with_pose(self, instances, body, frame):
        """Animate the same draw as the arrow. Keep the start frame across unrelated HUD updates."""
        from .inventory import AssetRef, EntityRef
        from .producer import NodeHandle
        from .weapons import MESH_SCRIPT, MESH_STATE, recorded
        hands = self.combat.anim
        if not self.pose:
            return instances
        drawing = (self.started is not None and hands.aiming and hands.ready and not hands.reload
                   and hands.slots.get(hands.slot) in tracer.ARROWS and hands.rounds.get(hands.slot))
        raised, moving = True, {}
        stays = (arrow_on() and hands.held is not None and hands.slots.get(hands.slot) in tracer.ARROWS and not hands.fallen
                 and any(net == MESH_SCRIPT for _, net, _ in instances))
        if arms_on():
            moving = self._arms(drawing, frame)
            if moving is None:
                if not stays:
                    return instances
                moving = {}
            raised = self.raised
        elif not drawing:
            self.aim = self.pull = None
            if not stays:
                return instances
            raised = False
        elif self.aim is None:
            start = max(1, frame)
            self.aim = Chaser.towards(start, 0.0, 1 / ADS_SECONDS, 1.0)
            self.pull = Chaser.towards(start, 0.0, 1 / self.draws, 1.0)
        out = []
        for i, net, state in instances:
            if net == 9 and state.get("var_members") == 67 and self.aim is not None:
                # PlayerAnimation state 87 reads ADSDesired AND ADSProgress > 0.
                state = dict(state, var_values={**state["var_values"], 0: self.aim, 48: raised})
            out.append((i, net, state))
        weapon = hands.entity.get(hands.slot) if hands.items else None
        part = recorded(ANIM_PART)
        if (weapon and part and (part["branch_bits"], part["var_members"]) == (61, 22)
                and not any(i == POSE_INSTANCE for i, _, _ in out)):
            # Only the existing weapon's animation output. Its mesh is already on the body.
            source = (weapon, 1)
            state = dict(part, link=(body, source, source), branch_value=(1 << 28) | (1 << 29) | (1 << 36),
                         var_values={8: DRAW_SECONDS, 9: 1.0, 11: float(hands.shots), 13: EntityRef(weapon), 14: raised, **moving})
            out.append((POSE_INSTANCE, ANIM_PART, state))
        if stays or self.visual and drawing:
            mesh = next((i for i, net, _ in instances if net == MESH_SCRIPT), None)
            shape = recorded(ARROW_SCRIPT)
            if (mesh is not None and shape and (shape["branch_bits"], shape["var_members"]) == (2, 3)
                    and not any(i == ARROW_INSTANCE for i, _, _ in out)):
                # Use the current bow mesh instance, which changes every time it is equipped.
                # The client resolves the socket every animation frame in both camera views.
                from .people import number_of
                asset = number_of(tracer.ARROWS[hands.slots[hands.slot]])
                if asset is not None:
                    values = {0: NodeHandle(body, mesh, MESH_STATE), 1: AssetRef(asset)}
                    if weapon:
                        values[2] = EntityRef(weapon)
                    seen = not stays or self._on_bow()
                    out.append((ARROW_INSTANCE, ARROW_SCRIPT, dict(shape, branch_value=int(seen), var_values=values)))
        out.sort(key=lambda row: row[0])
        return out

    def weapon_values(self):
        # Firearm state 11 reads ADSProgress and ChargeProgress on the weapon's root.
        if arms_on():
            return {**({16: self.aim, 66: self.raised} if self.aim else {}), **({24: self.pull} if self.pull else {})}
        return {16: self.aim, 24: self.pull, 66: True} if self.aim else {}

    def _sounds(self, name, after=0.0):
        """`after`: only if the same draw is still on then."""
        if not switches.on("ALTA_BOW_SOUND"):
            return
        from . import sound
        world, began = self.combat.world, self.started
        if after:
            world.at(world.clock + after, lambda: self.started == began and sound.play(world, name))
        else:
            sound.play(world, name)

    def feed(self, buttons, blocked):
        held = frozenset(buttons)
        pressed, self.buttons = held - self.buttons, held
        hands = self.combat.anim
        key = hands.slots.get(hands.slot)
        bow = key in tracer.ARROWS
        if arms_on() or self.raised:
            raised = (arms_on() and bow and not blocked and AIM in held and not pressed & SWITCH and hands.ready
                      and self._has_arrow())
            if raised != self.raised:
                self.raised = raised
                hands.version += 1                       # the body's scripts go out again: hands.aiming is off during a reload
        nocked = arrow_on() and bow and self._on_bow()
        if nocked != self.nocked:
            self.nocked = nocked
            hands.version += 1
        if (not bow or blocked or AIM not in held or pressed & SWITCH or not hands.ready
                or hands.reload or not hands.rounds.get(hands.slot)):
            if self.started is not None:
                if not arms_on():
                    self.aim = self.pull = None
                if hands.rounds.get(hands.slot) and bow:     # let down: an arrow that was loosed is not on the string any more
                    self._sounds(DRAW_END)
                if self.visual and not self.pose:
                    self.visual.lower()
                self.started = self.visual = None
            if bow or hands.slots.get(hands.wanted) in tracer.ARROWS:
                return held - {FIRE, AIM}
            return buttons

        now = hands.clock()
        drawing = self.started is not None
        if not drawing:
            self.started = now
            self._sounds(DRAW_START)
            self._sounds(DRAW_FULL, after=self.draws)
            if "arrow" in tracer.parts():
                if getattr(self.combat, "tracer", None) is None:
                    self.combat.tracer = tracer.Tracer(self.combat)
                self.visual = self.combat.tracer
        if self.visual and not self.pose:  # legacy world-space preview only when the animated pose is disabled
            try:
                self.visual.nock(key, min(1.0, (now - self.started) / self.draws))
                if self.visual.nocked is None:
                    self.visual = None  # no space, try again on the next draw
            except Exception:
                log.exception("Could not display the nocked arrow")
                self.visual.lower()
                self.visual = None
        return held if drawing and FIRE in pressed else held - {FIRE}
