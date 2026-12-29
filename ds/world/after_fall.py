"""Going down in the middle of something (swarm 13, second round). Rules only, no new form. NOT SEEN in a game.

  ALTA_AFTER_FALL=line,weapon   (or 1: both). Off without it.
    line     whoever goes down while a bandage, a poultice, a salve or a tonic is used stops using it at once and nothing is used up; "Bandaging..."
             goes off the screen with it. It stayed about 4 s (SEEN, run 072309), and somebody up again within the use time got the bandage's
             healing after all
    weapon   on their feet again the weapon is in the hand that was there before. Until now it stayed in its slot (SEEN, run 072309)

READ, reader/out/DR_HealthDeathReive_Common.txt [22]: while the health is not that of somebody well the game OVERRIDES the wish for a weapon
(ITF_IWeaponManager.OverrideActiveWeaponSlotDesired, DesiredSlot -1). An override ends by itself, so the weapon of before comes back; DR_Bandage [15]
does it in the same way. The weapon "of before" is also the one that a bandage, a log, a horse, a light or the skinning knife had put away: each of
them gives none back to who lies there (medical.py, timber.py, saddle.py, torch.py, skinning.py).
A weapon that a death took is not there any more: the hands stay empty then. A weapon the player had put away himself stays away."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.after_fall")

SWITCH, WORDS = "ALTA_AFTER_FALL", ("line", "weapon")
LOOK = 0.1                                               # OURS: seconds between two looks

_now: "AfterFall | None" = None


def chosen() -> frozenset:
    said = {w.strip() for w in switches.text(SWITCH).strip().lower().split(",")} - {""}
    return frozenset(WORDS) if any(switches.is_on(w) for w in said) else frozenset(said & set(WORDS))


def _clear(starts: tuple) -> None:
    """These short lines go off the screen, and out of what waits for it."""
    from . import hud_status
    part = hud_status._now
    if part is None:
        return
    ours = {n for text, n in hud_status._numbers.items() if text.startswith(starts)}
    part.queue[:] = [n for n in part.queue if n not in ours]
    if part.active in ours:
        part.over()


class AfterFall:
    """One for each join; it looks ten times a second."""

    def __init__(self, server, words: frozenset) -> None:
        self.server, self.world, self.words = server, server.world, words
        self._game = getattr(self.world, "things", None)
        self.slot, self.lies, self.waiting = 0, False, False       # the weapon he had, or had put away for something

    def here(self) -> bool:
        return _now is self and getattr(self.world, "things", None) is self._game

    def _had(self, anim) -> int:
        """The slot in the hand, or the one that something else holds back at the moment."""
        s = self.server
        if anim.wanted:
            return anim.wanted
        gather, ride, light = getattr(s, "gather", None), getattr(s, "riding", None), getattr(getattr(s, "quick_slots", None), "torch", None)
        return next((slot for slot in (getattr(getattr(s, "medical", None), "put_away", 0), getattr(getattr(s, "timber", None), "slot", None),
                                       getattr(gather, "_weapon_down", 0), getattr(ride, "hand", None),
                                       getattr(light, "_before", 0) if getattr(light, "lit", False) else 0) if slot), 0)

    def _free(self) -> bool:
        """Nothing else wants the hands empty now."""
        from . import swimming
        s, health = self.server, self.world.health
        menu = getattr(getattr(getattr(self.world, "placing", None), "building", None), "menu", None)
        moves = getattr(s, "item_moves", None)
        busy = getattr(getattr(moves, "healing", None), "busy", "")
        return not (getattr(getattr(s, "timber", None), "hand", None) or getattr(getattr(s, "riding", None), "state", "off") != "off" or busy
                    or getattr(menu, "shown", None) is not None or getattr(health.downed, "rising", False)
                    or getattr(self.world.player, "movement_state", None) == swimming.SUBMERGED)

    def look(self) -> None:
        if not self.here():
            return
        self.world.at(self.world.clock + LOOK, self.look)
        health, anim = self.world.health, getattr(self.server, "body_anim", None)
        lies = bool(health.down or health.current <= 0 or getattr(health.downed, "reeling", False))
        was, self.lies = self.lies, lies
        if lies and not was and "line" in self.words:
            self._stop()
        if anim is None or "weapon" not in self.words or not hasattr(anim, "select"):
            return
        if lies:
            self.waiting = True                          # and `slot` stays what it was
        elif not self.waiting:
            self.slot = self._had(anim)
        elif anim.wanted or self._free():
            self.waiting = False
            if self.slot in anim.slots and not anim.wanted:
                anim.select(self.slot)
                log.info("[FALL] on their feet again: the weapon of slot %d is back in the hand", self.slot)

    def _stop(self) -> None:
        from . import healing
        healer = getattr(getattr(self.server, "item_moves", None), "healing", None)
        if healer is not None and healer.busy:
            word = healing.ITEMS[healer.busy]["doing"]
            healer.stop("down")
            _clear((f"{word}...", f"{word} was broken off"))


def joined(server) -> "AfterFall | None":
    """HOOK: ds/server.py _join_windows, by name."""
    global _now
    _now, words = None, chosen()
    if not words:
        return None
    _now = AfterFall(server, words)
    server.world.at(server.world.clock + LOOK, _now.look)
    return _now
