"""Going into land that is harder than you: a red line, and a mark on the map and the compass that leads back (25 December 2026).

  ALTA_LAND_ALERT=line,way      one of these or both (1 = both); off without it
    line   on entering land whose danger is above your tier: "Dangerous land: danger 3 of 4. You are tier 1."
    way    while tips are left and you stand in such land: the mark "Head Back to Safety" at the nearest easier land
`way` needs what the marks of waymarks.py need (ALTA_MAP=1, ALTA_MAP_ZOOM=1, ALTA_MAP_MARKS) and the tutorial; for the compass ALTA_COMPASS.

THE GAME (READ, reader/out/DR_Component_MapDiscovery.txt, part RootScript_ClientOnly). When the danger where you stand gets above your
  tier and the danger before was not, WBP_TierAlertMessage comes up for 5 s with the sound Play_UI_Alert_Zone_HighTierWarning, at most
  once in 60 s. It is client only and works by itself as soon as the body has 857 (ALTA_DISCOVER), 713 (ALTA_HUD_TRACK=area) and an
  IProgression with a tier (ALTA_LEARN_WINDOW): the start file has all three, so the game's own alert MAY show already (INFERRED,
  never looked for). Then `line` would say it twice: look first, and use `line` only when the game shows nothing.
  The mark: DR_NavigationMarker_TutorialReturn (4135), icon MSDF_Job_Icon in green, the title "Head Back to Safety", made by DR_TutorialTips
  while tips are left. Its picture is made in a part "Predicting Client Only", the kind that drew nothing when it was sent (461, SEEN).
OURS: the words of the line; that the danger must be settled for 1 s; the mark in the form of 1656 that was SEEN (waymarks.py), so it is
  not green; its place is chosen on entering and again only when another is 150 m nearer, so that it stands still while you walk.
Nothing is saved: it follows from where you stand. Number 23990: the title."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.land_alert")

SWITCH, PARTS = "ALTA_LAND_ALERT", ("line", "way")
COOLDOWN, SECONDS = 60.0, 5.0                            # READ: Chaser(60, 1, 0); Wait State 5
SETTLED = 1.0
NEARER = 15_000.0
TITLE = (23990, "Head Back to Safety")

_now: "LandAlert | None" = None
_warned: set = set()


def parts() -> frozenset:
    names = {n.strip() for n in switches.text(SWITCH).strip().lower().split(",") if n.strip()} - {"0", "off", "no", "false"}
    if names & {"1", "on", "yes", "true", "all"}:
        return frozenset(PARTS)
    for name in sorted(names - set(PARTS) - _warned):
        _warned.add(name)
        log.warning("%s: nothing is called %r; there are: %s, or 1", SWITCH, name, ", ".join(PARTS))
    return frozenset(names & set(PARTS))


class LandAlert:
    """One for each join; a manager of life.Life (four times a second)."""

    def __init__(self, server, on: frozenset) -> None:
        self.server, self.world, self.on = server, server.world, on
        self._game = getattr(self.world, "things", None)
        self.before: int | None = None                   # the danger one stood in, settled
        self._new: tuple | None = None                   # (danger, since when)
        self._quiet_until = -math.inf
        self.back: tuple | None = None                   # where the mark stands

    def here(self) -> bool:
        return _now is self and getattr(self.world, "things", None) is self._game

    def own_tier(self) -> int:
        tutorial, tiers = getattr(self.server, "tutorial", None), getattr(self.server, "tiers", None)
        return max(1, int(getattr(tutorial, "reached", 1) or 1), int(getattr(tiers, "tier", 1) or 1))

    def danger(self, x: float, y: float) -> int | None:
        from . import outposts
        areas = getattr(outposts.of(self.world), "areas", None)
        return areas.tiers.get(areas.at(x, y)) if areas is not None else None

    def step(self, clock: float, x: float, y: float) -> None:
        if not self.here():
            return
        if "way" in self.on:
            self._way(x, y)
        danger = self.danger(x, y)
        if danger is None or danger == self.before:      # the sea, or a step back over the border
            self._new = None
            return
        if self._new is None or self._new[0] != danger:
            self._new = (danger, clock)
        if clock - self._new[1] < SETTLED:
            return
        before, self.before, self._new = self.before, danger, None
        own = self.own_tier()
        # READ: PreviousLocationTier starts at 0, so somebody who comes in on hard land is warned too
        if "line" in self.on and danger > own and (before or 0) <= own and clock >= self._quiet_until:
            from . import red_message
            if red_message.say(f"Dangerous land: danger {danger} of 4. You are tier {own}.", SECONDS):
                self._quiet_until = clock + COOLDOWN

    def _way(self, x: float, y: float) -> None:
        tutorial = getattr(self.server, "tutorial", None)
        if tutorial is None or not tutorial.on or not tutorial.away or tutorial.current() is None or tutorial.back is None:
            self.back = None
            return
        if self.back is None or math.dist(tutorial.back[:2], (x, y)) + NEARER < math.dist(self.back, (x, y)):
            self.back = tuple(tutorial.back[:2])


def mark(marks) -> dict:
    """{"safety": what Hand.show takes} or {}. HOOK: waymarks.Waymarks.wanted."""
    if _now is None or not _now.here() or _now.back is None or _now.world is not marks.world:
        return {}
    place = marks._ground(*_now.back)
    if place is None:
        return {}
    icon, texts, _, at = marks._row("job", place)        # the game's own picture for it is the job's too
    return {"safety": (icon, {TITLE[0]: TITLE[1], icon: texts[icon]}, TITLE[0], at)}


def joined(server) -> "LandAlert | None":
    """HOOK: ds/server.py _join_windows. None without the switch."""
    global _now
    before, _now = _now, None
    life = getattr(server.world, "life", None)
    if before is not None and life is not None and before in life.managers:
        life.managers.remove(before)
    on = parts()
    if not on or life is None:
        return None
    from . import outposts
    if getattr(outposts.of(server.world), "areas", None) is None:
        log.warning("[LAND ALERT] %s needs ALTA_OUTPOSTS=1 and the map of the areas: nothing is said", SWITCH)
        return None
    _now = LandAlert(server, on)
    life.managers.append(_now)
    log.info("[LAND ALERT] on: %s", ", ".join(sorted(on)))
    return _now
