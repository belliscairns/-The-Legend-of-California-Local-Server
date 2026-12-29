"""The arms while a gun is reloaded or aimed (ALTA_GUN_ARMS, 23 December 2026). Off unless it is set: NOT SEEN in the game.

  ALTA_GUN_ARMS=1          both          ALTA_GUN_ARMS=reload | aim          only one of them

Why the arms did nothing: the words "ReloadIntro", "ReloadLoop", "ReloadOutro" were sent (script 9), but not HOW FAR each of
them is. READ (reader/out/DR_PlayerWeapon_Firearm.txt, script 97, the weapon's part on the player): its state 11 hands the
animation ReloadIntroProgress, ReloadLoopProgress, ReloadOutroProgress and ADSProgress, each a value that moves by itself
(chaser.py). This server does not run that script, so all four stood at 0. Here the part is on the body while they move, with only
state 11 on: bits 28 and 29 "this is the weapon in the hand" and 36. It is what bow.py does for the drawn bow, for the guns.

INFERRED: the loop's progress goes from the rounds in the gun to one more in each loop (its whole part counts the rounds);
the other two go from 0 to 1. READ for aiming: the camera and the arms also want ADSDesired and ADSProgress on script 9.
OURS: how long the aim takes. Left out: the camera's own zoom (script 596), the empty cases that fall out."""
from __future__ import annotations

import os
import re

from . import aim_zoom                                   # ALTA_AIM_ZOOM: the arms take as long as the view
from .chaser import SECONDS_PER_FRAME, Chaser
from .. import switches

PART, SHAPE = 97, (61, 22)                               # DR_PlayerWeapon_Firearm, Proxy10: branch bits, members (recorded)
INSTANCE = 1902                                          # above the hands and the bow's two (1900, 1901), below the tips (2000)
ON = 1 << 28 | 1 << 29 | 1 << 36
# The spear's part (ALTA_SPEAR_AIM), DR_PlayerWeapon_Throwable, Proxy2, made by root 2806 as 97 is made by 69 (READ): bit 21
# "this is the weapon in the hand", 29 and 30 hand ADSProgress and ADSDesired to the arms (its states 16 and 17).
SPEAR_ROOT, SPEAR_PART, SPEAR_SHAPE, SPEAR_ON = 2806, 2798, (47, 8), 1 << 21 | 1 << 29 | 1 << 30
SPEAR_PROGRESS, SPEAR_DURATION, SPEAR_SOURCE, SPEAR_AIMS = 1, 2, 5, 6
INTRO, LOOP, OUTRO, DURATION, SPEED, SHOTS, SOURCE, AIMS, IS_INTRO, IS_OUTRO = 1, 2, 3, 8, 9, 11, 13, 14, 16, 17
AIM_SECONDS = 0.20                                       # OURS, as bow.py
ANIMATION, ANIMATION_MEMBERS, BODY_PROGRESS, BODY_DESIRED = 9, 67, 0, 48


def parts() -> frozenset:
    said = switches.text("ALTA_GUN_ARMS").strip().lower()
    if said in ("1", "on", "yes", "true"):
        return frozenset(("reload", "aim"))
    return frozenset(w for w in re.split(r"[,+ ]+", said) if w in ("reload", "aim"))


def of(anim) -> "GunArms | None":
    """The arms of these hands (weapons.WeaponAnimation); None without the switch or without weapons."""
    want = parts()
    if not want or not hasattr(anim, "reload") or not hasattr(anim, "slots"):
        return None
    if getattr(anim, "gun_arms", None) is None:
        anim.gun_arms = GunArms(anim)
    anim.gun_arms.want = want
    return anim.gun_arms


class GunArms:
    def __init__(self, hands) -> None:
        self.hands, self.want = hands, frozenset()
        self._phase: tuple | None = None                 # (what is reloaded and since when, its three chasers)
        self._aim: tuple | None = None                   # (slot, aiming, the chaser)

    def _gun(self):
        w = self.hands.held
        return w if w is not None and w.rounds and w.word != "Bow" else None

    def _raised(self):
        """ALTA_SPEAR_AIM: the spear that is held for the throw. With _spear_part, as a gun."""
        return self.hands.held if getattr(self.hands, "raises", False) else None

    def reload(self, frame: int) -> dict:
        """Where the three are. Worked out once for each part of the reload: sent again later they are the same values."""
        h, w = self.hands, self._gun()
        if w is None or not h.reload or "reload" not in self.want:
            self._phase = None
            return {}
        stage = h.reload_stage() if h.reload == "ReloadLoop" else None      # a powder gun: four stages in place of the rounds
        key = h.slot, h.reload, h._phase_at, stage and stage[0]
        if self._phase is None or self._phase[0] != key:
            intro, one, outro, _again = w.reload
            start = max(1, frame - round(max(0.0, h.clock() - h._phase_at) / SECONDS_PER_FRAME))
            still = Chaser.still(frame, 0.0)
            values = {INTRO: still, LOOP: still, OUTRO: still, IS_INTRO: h.reload == "ReloadIntro", IS_OUTRO: h.reload == "ReloadOutro"}
            if h.reload == "ReloadIntro":
                values[INTRO] = Chaser.towards(start, 0.0, 1 / max(intro, 0.01), 1.0)
            elif h.reload == "ReloadOutro":
                values[OUTRO] = Chaser.towards(start, 0.0, 1 / max(outro, 0.01), 1.0)
            elif stage is not None:                                  # READ DR_Lib_PlayerWeapons 99: Chaser(stage, 1/its time, stage + 1)
                n, began, seconds = stage
                values[LOOP] = Chaser.towards(max(1, frame - round(max(0.0, h.clock() - began) / SECONDS_PER_FRAME)), float(n),
                                              1 / max(seconds, 0.01), n + 1.0)
            else:
                have = float(max(0, h.rounds.get(h.slot, 0) - bool(h._round_in)))
                values[LOOP] = Chaser.towards(start, have, 1 / max(one, 0.01), have + 1.0)
            self._phase = key, values
        return self._phase[1]

    def _aim_seconds(self) -> float:
        """The game's own time of this gun with ALTA_GAME_NUMBERS=aim_time (weapons.py), so that picture and shot agree."""
        from . import game_numbers
        return self.hands.aim_seconds() if self._gun() is not None and game_numbers.on("aim_time") else AIM_SECONDS

    def aim(self, frame: int) -> Chaser | None:
        h, w = self.hands, self._gun() or self._raised()
        if getattr(h, "thrown", False) and "aim" in self.want:       # the arm throws: still fully raised
            return Chaser.still(frame, 1.0)
        if w is None or "aim" not in self.want:
            self._aim = None
            return None
        if h.aiming and (self._aim is None or self._aim[:2] != (h.slot, True)):
            self._aim = h.slot, True, Chaser.towards(max(1, frame), 0.0, 1 / aim_zoom.arm_seconds(h, self._aim_seconds()), 1.0)
        elif not h.aiming and self._aim is not None and self._aim[1]:
            there = self._aim[2].value(frame) if self._aim[0] == h.slot else 0.0
            self._aim = h.slot, False, Chaser.towards(max(1, frame), there, 1 / aim_zoom.arm_seconds(h, self._aim_seconds()), 0.0)
        elif self._aim is not None and self._aim[0] != h.slot:
            self._aim = None
        return self._aim[2] if self._aim is not None else None

    def key(self) -> tuple:
        """What weapons._key adds, so that the body goes out again when the next round's loop begins."""
        return (self.hands._phase_at,) if self.hands.reload and "reload" in self.want else ()

    def weapon_values(self) -> dict:
        """For the weapon's own entity (script 69): state 11 reads ADSProgress there."""
        if self._aim is None or self._gun() is None:
            return {}
        return {16: self._aim[2], 66: self._aim[1]}

    def _spear_part(self, out: list, body: int, aim) -> list:
        from .inventory import EntityRef
        from .weapons import asset_script, recorded
        h, w = self.hands, self._raised()
        weapon, shape = h.entity.get(h.slot) if h.items else None, recorded(SPEAR_PART)
        if (w is None or not weapon or shape is None or asset_script(w.recipe) != SPEAR_ROOT
                or (shape.get("branch_bits"), shape.get("var_members")) != SPEAR_SHAPE):
            return out
        source = weapon, 1
        values = {SPEAR_PROGRESS: aim, SPEAR_DURATION: 1.0 / w.rate if w.rate else 1.0, SPEAR_SOURCE: EntityRef(weapon),
                  SPEAR_AIMS: h.aiming}
        out.append((INSTANCE, SPEAR_PART, dict(shape, link=(body, source, source), branch_value=SPEAR_ON, var_values=values)))
        return sorted(out, key=lambda row: row[0])

    def with_pose(self, instances: list, body: int, frame: int) -> list:
        """The body's scripts with the weapon's part among them while a reload or an aim is on."""
        from .inventory import EntityRef
        from .weapons import recorded
        h, w = self.hands, self._gun()
        moving, aim = self.reload(frame), self.aim(frame)
        if (w is None and self._raised() is None and not getattr(h, "thrown", False)) or not (moving or aim is not None):
            return instances
        out = []
        for i, net, state in instances:
            if aim is not None and net == ANIMATION and state.get("var_members") == ANIMATION_MEMBERS:
                state = dict(state, var_values={**(state.get("var_values") or {}), BODY_PROGRESS: aim, BODY_DESIRED: h.aiming})
            out.append((i, net, state))
        if w is None:
            return self._spear_part(out, body, aim)
        weapon, shape = h.entity.get(h.slot) if h.items else None, recorded(PART)
        if (not (moving or h.aiming) or not weapon or shape is None
                or (shape.get("branch_bits"), shape.get("var_members")) != SHAPE):
            return out
        source = weapon, 1
        values = {DURATION: 1.0 / w.rate if w.rate else 1.0, SPEED: 1.0, SHOTS: float(h.shots), SOURCE: EntityRef(weapon),
                  AIMS: h.aiming, **moving}
        out.append((INSTANCE, PART, dict(shape, link=(body, source, source), branch_value=ON, var_values=values)))
        return sorted(out, key=lambda row: row[0])
