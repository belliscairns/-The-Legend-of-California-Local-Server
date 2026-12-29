"""Two words more for the body's animation script: the small idle movements and "Looting" (swarm 13 round 2, 25 December 2026).
OFF BY DEFAULT. NOTHING HERE WAS IN A GAME.

  ALTA_FIDGET=1            who stands still with quiet hands for 25 s gets one small movement, and so on every 25 s
  ALTA_FIDGET=5            the same after 5 s (1 to 600): for a test run
  ALTA_LOOTING_BODY=1      while the window of a box is open (ALTA_LOOT_WINDOW, ALTA_LOOT_PANEL) the body kneels at it

READ (emulator_out/swarm4/game-side/reader/out/DR_PlayerAnimation.txt, script 9 on the body, already sent):
- [72] HandState "Idle" and MovementState "Stand" -> FidgetTimer 25; [74] after it FidgetPermutation = RandInt(0,3); [76] after
  0.1 s it is 0 again. The animation is handed FidgetPermutation (line 133) and nothing of the timer. The authors' own note says
  this way is to go, and [77] "Idle Break Anim Controller" (FidgetSeed, 25 to 50 s) stands beside it: it may be that alone that
  moves the body by now. Then this shows nothing and does no harm.
- [6] IsLooting while F is held at a thing with the tag Lootable; [54][55] Character_State = "Looting", [115][116] MovementState =
  "Looting" while IsLooting or ILooter.Data.LootTarget. The clips are in the game: 1P and 3P System_GroundLoot_Enter, _Loop, _Exit.
MEASURED: FidgetPermutation is member 38 (a number), IsLooting member 56 (a flag) of the 67; "Looting" has a number in the
game's dictionary (2388).
OURS: 1, 2, 3 by turns, never the 0 that a RandInt(0,3) may give; the looting for the whole time the window is open.
A riding, sitting, lying player gets neither. Nothing is saved.

Hooks: ds/server.py _join_windows (joined); body_anim.tick, _key and live_state ask `anim.more_words`, None when all is off."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.body_words")

FIDGET_SWITCH, LOOTING_SWITCH = "ALTA_FIDGET", "ALTA_LOOTING_BODY"
FIDGETS, AFTER, LASTS = 3, 25.0, 0.1
NEVER_TOLD = 2.0                                         # a value that was not written for the game by then is given up
FIDGET, IS_LOOTING = "FidgetPermutation", "IsLooting"
LOOTING = "Looting"


def after() -> float:
    """Seconds of standing still before a movement; 0: off."""
    text = switches.text(FIDGET_SWITCH).strip()
    try:
        seconds = float(text)
    except ValueError:
        seconds = 1.0 if switches.is_on(text) else 0.0
    return AFTER if seconds == 1.0 else min(600.0, seconds) if seconds > 1.0 else 0.0


class More:
    def __init__(self, server, anim) -> None:
        self.server, self.anim = server, anim
        self.after, self.loots = after(), switches.on(LOOTING_SWITCH)
        self.since: float | None = None                  # standing still since
        self.count, self.fidget = 0, 0                   # how many there were; the one that is shown now
        self.began = 0.0
        self.told: float | None = None                   # when it was first written for the game: its time counts from there
        self.looting = False

    def _busy(self) -> bool:
        anim, world = self.anim, self.server.world
        if anim.fallen or anim.work is not None:
            return True
        from . import emotes, saddle
        shown = emotes._live()                           # sitting.py sits with an emote too
        return saddle.sat_on(world) is not None or (shown is not None and shown.playing is not None)

    def step(self) -> None:
        """With every tick of the body."""
        now = self.anim.clock()
        self.looting = self.loots and self._box() and not self._busy()
        if not self.after:
            return
        still = self.anim.movement == "Stand" and self.anim.named_values()["HandState"] == "Idle" and not self.looting and not self._busy()
        if not still:
            self.since, self.fidget = None, 0
        elif self.since is None:
            self.since = now
        elif self.fidget:
            if now - self.told >= LASTS - 1e-6 if self.told is not None else now - self.began >= NEVER_TOLD:
                self.since, self.fidget = now, 0
        elif now - self.since >= self.after:
            self.fidget, self.count = self.count % FIDGETS + 1, self.count + 1
            self.began, self.told = now, None
            log.info("[BODY WORDS] small movement %d", self.fidget)

    def _box(self) -> bool:
        window = getattr(getattr(self.server, "loot", None), "window", None)
        return window is not None and window.page is not None and window.mine()

    def key(self) -> tuple:
        return self.fidget, self.looting

    def values(self) -> dict:
        """What goes over the body's own words."""
        out = {}
        if self.after:
            out[FIDGET] = float(self.fidget)
            if self.fidget and self.told is None:
                self.told = self.anim.clock()
        if self.loots:
            out[IS_LOOTING] = self.looting
        if self.looting:
            out.update(Character_State=LOOTING, MovementState=LOOTING)
        return out


def joined(server) -> More | None:
    """At each join, by name in ds/server.py _join_windows."""
    anim = getattr(server, "body_anim", None)
    if anim is None:
        return None
    anim.more_words = None
    if not after() and not switches.on(LOOTING_SWITCH):
        return None
    if switches.on(LOOTING_SWITCH):
        from .body_anim import dictionary_number
        if dictionary_number(LOOTING) is None:
            log.warning("[BODY WORDS] the word %s has no number in the game's dictionary: it is not sent", LOOTING)
    anim.more_words = More(server, anim)
    log.info("[BODY WORDS] small movements after %.0f s (0: none), looting: %s", anim.more_words.after, anim.more_words.loots)
    return anim.more_words
