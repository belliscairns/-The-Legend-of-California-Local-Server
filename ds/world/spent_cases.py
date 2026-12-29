"""Spent cases fall out of the player's gun (swarm 13, 25 December 2026). NEVER SENT to the game: off, and not before a hidden run.

  ALTA_SPENT_CASES=reload,pump      (words; 1 = reload)
  reload  the revolvers and the double-barrelled shotgun, as the reload begins
  pump    the pump shotgun, a moment after each shot

READ, DR_PlayerWeapon_Firearm part Proxy3 [1], [9], [10], [13]: each round that was fired waits 2 s at its chamber; when the gun is reloaded
in that time the effect VFX.ReloadEffectPerRound of the gun's recipe plays there, once for each such round. READ all_DCR.txt: the
revolvers have NS_Revolver_Reload, the double-barrelled shotgun NS_Shotgun_Dble_Reload, the others none. Both have a number in the game's
dictionary (3424, 7889: MEASURED in data/Alta.adic). So whoever reloads later than 2 s after his last shot sees none, as in the game.
NS_Shotgun_Pump_Ejection is one of the game's files, but nothing that was read names it (probably the clip of pumping): when it plays
(PUMPED) is OURS, and it needs a number of ours (32100, announced only while it is used).
The form: one helper like those of own_shot.py (recipe DR_OutroVFX, script 2530 as recorded: 5 bits, 5 variables, its second remote action,
the effect in variable 4). That form was SEEN, these effects were not. It stands at the gun, by the eye (OURS: BREECH), not at the
chamber's socket; the effects of several rounds come one after the other in GAP s (the game: all at once). Nothing is saved."""
from __future__ import annotations

import logging

from .. import switches
from . import hooks

log = logging.getLogger("ds.own_shot")

SWITCH, WORDS, ORDER = "ALTA_SPENT_CASES", ("reload", "pump"), 60
ENTITY, NUMBER = 14440, 32100
_V = "/Game/Alta/VFX/Particles/Weapon/"
RELOAD = {"pistol_single_action": _V + "NS_Revolver_Reload", "pistol_double_action": _V + "NS_Revolver_Reload",
          "shotgun_double_barrel": _V + "NS_Shotgun_Dble_Reload"}
PUMP = {"shotgun_pump": _V + "NS_Shotgun_Pump_Ejection"}
COUNTS, GAP, PUMPED, KEEPS = 2.0, 0.05, 0.35, 5.0        # READ [9]; OURS; OURS; OURS: seconds a number of ours stays announced
BREECH = (45.0, 14.0, -16.0)                             # OURS: units ahead of the eye, to the right, above it


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    if switches.is_on(said):
        return frozenset(("reload",))
    return frozenset(w.strip() for w in said.replace("+", ",").split(",")) & frozenset(WORDS)


class Cases:
    """One for each combat; its helper is made anew in each join."""

    def __init__(self, combat) -> None:
        self.combat, self.world = combat, combat.world
        self.gun, self.producer, self.dead = None, None, False
        self.shots: list = []                            # (when, the slot) of the shots of the last seconds
        self.used = 0.0
        self.told = 0

    def hang(self) -> None:
        anim = self.combat.anim
        hooks.on(self.combat, "fire").add(self.fired, order=ORDER, name="spent cases", kind="after", replace=True)
        if hasattr(anim, "_start_reload"):
            hooks.on(anim, "_start_reload").add(lambda go, *a, **k: self.reload(anim, go, *a, **k), order=ORDER, name="spent cases",
                                                kind="around", replace=True)

    def place(self) -> tuple:
        from .combat import _cross, _unit, facing
        c = self.combat
        ahead = facing(c.pitch, c.yaw)
        left = _unit(_cross(ahead, (0.0, 0.0, 1.0)))
        up = _unit(_cross(left, ahead))
        return tuple(e + a * BREECH[0] - l * BREECH[1] + u * BREECH[2] for e, a, l, u in zip(c.eye(), ahead, left, up))

    def _ready(self) -> bool:
        if self.producer is not self.world.producer:
            self.producer, self.gun, self.dead = self.world.producer, None, False
        if self.gun is None and not self.dead:
            from . import own_shot
            recipe, script, members, value, _ = own_shot.PARTS["flash"]
            try:
                self.gun = own_shot.make(self.combat, {"cases": (recipe, script, members, value, ENTITY)}, self.place)["cases"]
            except Exception as ex:  # noqa: BLE001 - the gun is what counts
                log.warning("[SHOT] no spent cases: %s: %s", type(ex).__name__, ex)
                self.dead = True
        return self.gun is not None

    def fired(self, key: str, *_more, **_named) -> None:
        try:
            now, slot = self.world.clock, getattr(self.combat.anim, "slot", 0)
            self.shots = [s for s in self.shots if now - s[0] < COUNTS] + [(now, slot)]
            asked = words()
            if key in RELOAD and "reload" in asked or key in PUMP and "pump" in asked:
                self._ready()                            # the helper is there before it is needed
            if key in PUMP and "pump" in asked:
                self.world.at(now + PUMPED, lambda: self._tell(PUMP[key], 1))
        except Exception:  # noqa: BLE001
            log.exception("[SHOT] a spent case was left out")

    def reload(self, anim, go, *args, **named):
        before = anim.reload
        out = go(*args, **named)
        try:
            effect = RELOAD.get(anim.slots.get(anim.slot, ""))
            if effect and not before and anim.reload and "reload" in words():
                now = self.world.clock
                many = sum(slot == anim.slot and now - when < COUNTS for when, slot in self.shots)
                self.shots = []
                self._tell(effect, many)
        except Exception:  # noqa: BLE001
            log.exception("[SHOT] the spent cases were left out")
        return out

    def _tell(self, path: str, many: int) -> None:
        from . import own_shot, still_piece
        if many <= 0 or not self._ready():
            return
        number = still_piece.announce(NUMBER, path)
        if number is None:
            return
        producer, value = self.producer, own_shot.PARTS["flash"][3]

        def one(left: int) -> None:
            if producer is not self.world.producer:
                return
            from .inventory import AssetRef
            self.gun.values[value] = AssetRef(number)
            self.gun.fire(max(1, producer.frame_index + 1), 0, 0, 0.0)
            self.told += 1
            if left > 1:
                self.world.at(self.world.clock + GAP, lambda: one(left - 1))
        own_shot.when_there(self.world, [ENTITY], lambda: one(many), "the spent cases")
        if number == NUMBER:
            self.used = self.world.clock
            self.world.at(self.used + KEEPS, lambda: self.world.clock - self.used >= KEEPS - 0.01 and still_piece.forget(NUMBER, path))


def join(combat) -> None:
    """combat.from_env and Combat.joined, at their end. Nothing is hung without the switch."""
    if combat is None or not words():
        return
    if getattr(combat, "spent_cases", None) is None:
        combat.spent_cases = Cases(combat)
    combat.spent_cases.hang()
    log.info("[SHOT] spent cases: %s", ", ".join(w for w in WORDS if w in words()))
