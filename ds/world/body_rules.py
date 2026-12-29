"""Small rules of the player's body. Switch: ALTA_BODY=1 (all of them) or words: starve, edge, wolf, killer, graveyard, launch. Off:
every number and byte as before. Rules only: nothing new in form is sent. NOT SEEN in the game.

  starve     THE FAULT: who starves lost nothing. A step of the server takes 1/30 of a health, and health is kept to one place
             behind the point, so each loss was rounded away. Now the losses are saved up and one whole health goes each second
             (READ DR_Hunger [17]: 1 a second).
  edge       at exactly 50 and exactly 25 the health bar was told "wounded" and "critical" while the rules said no. READ
             DR_Component_Health conditions 11 and 12: at or below. The rules now say the same as the bar.
  wolf       READ DR_IReviveDefault [50] to [52]: at the fall, without an injury from before, the stat DirewolfPeltRecoveryChance (a dire
             wolf pelt in the coat 0.33, high quality 0.66) is the chance to get up by oneself when the bleeding is over, or at
             once with Give Up; with half of 100 health (READ DR_HealthDeathReive_Common [102]). A red line says so (OURS; the
             game's bar says "Recovering"). With it the albino bear's pelt: BleedoutDurationMulti makes the bleeding longer,
             BleedOutMoveSpeedMulti the crawl faster. Needs ALTA_PELT_BONUSES, and a coat that holds the pelt: NO RECIPE OF THIS SERVER
             PUTS ONE IN YET (pelt_bonuses.py, join 1), so nobody has it by playing.
  killer     READ DR_HealthDeathReive_Common [138] to [140]: the game tells who brought the player down, and again who killed them, in
             a line of its own (the kind DeathLog, never sent here). In its place the red line, SEEN; the words are OURS.
  graveyard  READ DR_Player_LocationManager [Proxy4]: the nearest safe place is the graveyard of an outpost one has found. Where it stands
             in each kind of outpost is in data/outposts.json, where the outposts are too. Without the word it is the spot where one
             stood when the outpost was found.
  launch     READ DR_Glider_Legendary_VerticalBoost: Condor's Wing II starts from the ground once in 3 seconds. The push is an action of
             the game's own part that was never recorded: nothing here lifts the player, so no key asks for it (/gear launch only).

NOTHING gives a major injury in this build: DR_InjuryManager AddInjury always gives the minor one, its ForceMajorInjury is never
read, and the console's own word for it ends in the minor one too. So there is no rule to build.
Saved: nothing (who leaves while bleeding wakes up as before). HOOKS: survival.step, health.wounded, critical and tick, Downed.fall and
_go, downed.live_state, hurt_door.through, sim.wakes_up_at, equipment.launch; server.py joins it by name."""
from __future__ import annotations

import logging
import math
import random
import re

from .. import switches

log = logging.getLogger("ds.body_rules")

SWITCH, WORDS = "ALTA_BODY", ("starve", "edge", "wolf", "killer", "graveyard", "launch")
WHOLE = 1.0                                              # OURS: so much health goes at once; READ is only "1 a second"
RECOVERY, LONGER, FASTER = "DirewolfPeltRecoveryChance", "BleedoutDurationMulti", "BleedOutMoveSpeedMulti"
REVIVED = 50.0                                           # READ: MaxHealth_Base / 2
OF_AN_OUTPOST = 10_000.0                                 # OURS: a place noted this near a found outpost was that outpost's
LAUNCH_AGAIN = 3.0                                       # READ


def on(word: str) -> bool:
    said = {w for w in switches.text(SWITCH).strip().lower().replace(" ", ",").split(",") if w}
    return word in said or any(switches.is_on(w) for w in said)


# --- starving, and the edges --------------------------------------------------------------------------------------------------
def starving(survival, loss: float, have: float) -> float:
    """HOOK survival.step: what goes now of what hunger takes in this step."""
    if not on("starve"):
        return loss
    owed = getattr(survival, "_owed", 0.0) + loss
    if owed + 1e-9 < min(WHOLE, have):
        survival._owed = owed
        return 0.0
    survival._owed = 0.0
    return min(round(owed, 1), have)


def at_edge(current: float, line: float) -> bool:
    """HOOK health.wounded, health.critical: exactly on the line counts as below it."""
    return current == line and on("edge")


# --- lying there ----------------------------------------------------------------------------------------------------------------
_BY = re.compile(r"^(shot|struck|bitten|trampled) by (.+)$")
_SELF = (("fell ", "a fall"), ("drowned", "drowning"), ("your own dynamite", "your own dynamite"), ("fire", "fire"), ("starving", "hunger"),
         ("bleeding", "bleeding"), ("a falling tree", "a falling tree"))


def killer(why: str, kind: str = "") -> str:
    """Who or what that was, in the player's words; "" when nobody needs to be told (a command, a test)."""
    by = _BY.match(why)
    if by is None:
        return next((said for start, said in _SELF if why.startswith(start)), "hunger" if kind == "hunger" else "")
    name = re.sub(r"[_ ](t|tier) ?\d+\b", "", re.sub(r"\(.*?\)", "", by[2]).strip().lower()).replace("_", " ").strip()
    if name.startswith("bandit"):
        name = "bandit"                                  # few different lines: each one takes a number (red_message.py)
    return f"{'an' if name[:1] in 'aeiou' else 'a'} {name}" if name else ""


class Rules:
    """One join. Downed.rules is this one while ALTA_BODY has a word that needs it."""

    def __init__(self, server, rng: random.Random | None = None) -> None:
        self.server, self.world, self.health = server, server.world, server.world.health
        self.rng = rng or random.Random()
        self.usual = None                                # Downed.bleed_seconds without a pelt
        self.by = ""                                     # who brought them down this time

    # -- the fall --
    def fell(self, downed) -> None:
        """HOOK Downed.fall, before the bleeding begins."""
        downed.recovering, downed.crawls = False, 1.0
        self.usual = downed.bleed_seconds if self.usual is None else self.usual
        downed.bleed_seconds = self.usual
        if not on("wolf"):
            return
        from .body_moves import stat
        downed.bleed_seconds = self.usual * max(0.1, 1.0 + stat(self.server, LONGER))
        downed.crawls = max(0.0, 1.0 + stat(self.server, FASTER))
        chance = stat(self.server, RECOVERY)
        if chance > 0:                                   # no die without a pelt
            downed.recovering = chance > self.rng.random()
            log.info("[BODY] the dire wolf pelt: %s (chance %.0f%%)", "gets up by oneself" if downed.recovering else "not this time",
                     chance * 100)

    def went(self, downed, phase: str, why: str) -> None:
        """HOOK Downed._go: the phase is another one."""
        if phase == "dead" and self.by and why in ("gave up", "bled out", "finished off"):
            self._say(f"Killed by {self.by}")
        if phase != "bleeding":
            self.by = ""
            downed.recovering = False

    def up(self, downed, now: float) -> bool:
        """HOOK PlayerHealth.tick, before the time down is looked at. -> True when they got up by themselves just now."""
        if not downed.recovering or downed.phase != "bleeding":
            return False
        gave_up = downed.held_from is not None and now - downed.held_from >= downed.give_up_seconds
        if not gave_up and now - downed.since < downed.bleed_seconds:
            return False
        self.health.restore(min(REVIVED, self.health.maximum))
        self._say("You are back on your feet")
        return True

    def struck(self, why: str, kind: str) -> None:
        """This hit took the last health."""
        downed = self.health.downed
        bleeding = downed is not None and downed.phase == "bleeding"
        who = killer(why, kind) if on("killer") else ""
        self.by = who if bleeding else ""
        if who:
            self._say(f"Brought down by {who}" if bleeding else f"Killed by {who}")
        if bleeding and downed.recovering:
            self._say("Your coat will bring you back on your feet")

    @staticmethod
    def _say(text: str) -> None:
        from . import red_message
        red_message.say(text)


def struck(world, why: str, kind: str, before: float) -> None:
    """HOOK hurt_door.through, after the health went. Never raises."""
    me = getattr(world.health, "rules", None)
    if me is None or before <= 0 or world.health.current > 0:
        return
    try:
        me.struck(why, kind)
    except Exception:  # noqa: BLE001 - falling down goes on whatever is wrong with a line
        log.exception("[BODY] who did it could not be told")


# --- waking up -------------------------------------------------------------------------------------------------------------------
def graveyard(place, table: dict) -> tuple | None:
    """Where the graveyard of this outpost (outposts.Place) stands."""
    row = (((table.get("kinds") or {}).get(place.kind) or {}).get("stands") or {}).get("graveyard")
    if not row or place.source != "read":                # the server's own dealing has no buildings
        return None
    dx, dy, dz = (float(v) for v in row["at"][:3])
    c, s = math.cos(math.radians(place.yaw)), math.sin(math.radians(place.yaw))      # as people.shopkeepers
    x, y, z = place.at[0] + dx * c - dy * s, place.at[1] + dx * s + dy * c, place.at[2] + dz
    from . import terrain
    land = terrain.land()
    ground = land.at(x, y) if land is not None else None
    return x, y, z if ground is None else max(z, ground)


def safe_places(world) -> list:
    """HOOK sim.wakes_up_at: Trail.safe, or the graveyards of the outposts that were found."""
    noted = world.trail.safe
    posts = getattr(world, "outposts", None)
    if posts is None or not on("graveyard"):
        return noted
    try:
        found = [p for p in posts.outposts() if p.key in posts.found["outpost"]]
        graves = [(p, at) for p in found for at in [graveyard(p, posts.data)] if at is not None]
        return [at for _p, at in graves] + [s for s in noted if all(math.dist(s[:2], p.at[:2]) > OF_AN_OUTPOST for p, _at in graves)]
    except Exception:  # noqa: BLE001 - waking up must not fail on it
        log.exception("[BODY] the graveyards could not be looked for")
        return noted


# --- Condor's Wing II ---------------------------------------------------------------------------------------------------------------
def launches(worn) -> str:
    """HOOK equipment.launch. -> why not, or "" (and the time runs)."""
    clock = getattr(worn, "launch_clock", None)
    if clock is None or not on("launch"):
        return ""
    clock = clock()
    left = getattr(worn, "_launched_at", -LAUNCH_AGAIN) + LAUNCH_AGAIN - clock
    if left > 1e-6:
        return f"not again so soon: {left:.0f} s"
    worn._launched_at = clock
    return ""


def joined(server) -> Rules | None:
    """HOOK ds/server.py, by name, at every join."""
    health = server.world.health
    old = getattr(health, "rules", None)
    if old is not None and old.usual is not None and health.downed is not None:
        health.downed.bleed_seconds = old.usual          # a kept world: a pelt's longer time was for that fall
    health.rules = me = Rules(server) if on("wolf") or on("killer") else None
    if health.downed is not None:
        health.downed.rules = me
    worn = getattr(getattr(server, "gameplay", None), "equipment", None)
    if worn is not None:
        worn.launch_clock = lambda: server.world.clock
    if me is not None:
        log.info("[BODY] on: %s", ", ".join(w for w in WORDS if on(w)))
    return me
