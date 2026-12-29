"""Music when you come into new land (25 December 2026).

  ALTA_MUSIC_MORE=zone   on finding a new area the game's explore music starts at once. Off without it. It needs ALTA_MUSIC=1.
  ALTA_MUSIC_MORE=ranch  (swarm 13, second round) coming home: RanchReturnSkip, member 11, and HasVisitedRanch, member 9, from the second time on.
                         READ: it is only looked at while ILandClaimOwner.WhileAtOwnMainRanch, so nothing is heard without ALTA_OWN_LAND=1 (body_forms.py)
  ALTA_MUSIC_MORE=coach  StagecoachSkip, member 12, when a ride begins. READ: the music itself wants IStagecoachPassenger, which only the coach's own
                         thing gives and which no server here sends: expect silence. Each word has to be said; "1" is zone alone, as before.

THE GAME (READ, reader/out/DR_PlayerMusic.txt; all of it runs on the player's own machine, script 298 on the body):
  explore  the piece for the day (8 to 18:30) or the night (19 to 6:30) plays when ExploreTimer has passed 290, a clock that starts when
           nothing plays: so after nearly five quiet minutes. ExploreSkip (variable 37 of the root, member 8 here) puts it to 290.
  zone     5 s of CurrentZoneMusic when ILocationManager.Zone becomes another THING; then not for 240 s. We have no thing for a zone (713
           never names one), so this piece cannot play. `zone` is a stand-in: the day's or night's piece, at the same moment, with the same 240 s.
  combat   needs a thing with IPoi and ICombatPoi within 50 m whose stats say large, medium or small. Script 400 with 61 variables and a list of
           stats: no such thing was ever sent. FiredAtCount, KillCount and the targeters only raise the intensity of music that plays
           already, so sending them alone changes nothing. NOT BUILT.
  mine, ranch, stagecoach, event   ask IPlayerMiner.WhileInMine, ILandClaimOwner.WhileAtOwnMainRanch, IStagecoachPassenger (80 s of riding) and a call
           of IPlayerMusic from the event's own thing. None of them is on the body or in the world here. NOT BUILT.
FORM: member 8 is a plain true/false like MusicEnabled (member 10, sent since run of 24 December), but it was never sent itself: a hidden run
  first. It is true for 1.5 s (READ: the game's own cheat holds it 1 s), then false. Nothing is saved."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.music_more")

SWITCH = "ALTA_MUSIC_MORE"
MUSIC, MEMBERS, EXPLORE_SKIP = 298, 13, 8
VISITED, RANCH_SKIP, COACH_SKIP = 9, 11, 12              # READ: the numbers of v12, v15 and v16 as Simulated
OURS_WORDS = ("ranch", "coach")
HOLD, COOLDOWN = 1.5, 240.0
BOOL_KIND = "14d447728"

_now: "More | None" = None


def words() -> frozenset:
    said = {w.strip() for w in switches.text(SWITCH).strip().lower().split(",")}
    out = {"zone"} if said & {"zone", "1", "on", "yes", "true", "all"} else set()
    return frozenset(out | said & set(OURS_WORDS)) if switches.on("ALTA_MUSIC") else frozenset()


def on() -> bool:
    return "zone" in words()


class More:
    """One for each join."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self._game = getattr(self.world, "things", None)
        self.until: float | None = None                  # ExploreSkip is true until then
        self.sent = False                                # it was sent once: from then on false has to be sent too
        self._next = -math.inf
        self.words = words()
        self.skips: dict[int, float | None] = {}         # member 11 or 12 -> true until then; None: it was sent and is false again
        self.home, self.rides, self.visited, self._home_next = False, False, False, -math.inf
        self.listener = self.heard

    def here(self) -> bool:
        return _now is self and getattr(self.world, "things", None) is self._game

    def heard(self, what: str, facts: dict) -> None:
        clock = self.world.clock
        if not self.here() or "zone" not in self.words or facts.get("what", facts.get("sort")) not in ("area", "subzone") or clock < self._next:
            return
        self._next, self.until, self.sent = clock + COOLDOWN, clock + HOLD, True
        log.info("[MUSIC] new land: the explore music is asked for")
        self._changed()

    def step(self, clock: float, x: float, y: float) -> None:
        if self.here() and self.until is not None and clock >= self.until:
            self.until = None
            self._changed()
        if self.here() and self.words & set(OURS_WORDS):
            self._skips(clock)

    def _skips(self, clock: float) -> None:
        """ranch, coach: each is true for HOLD when one comes home, or when a ride begins."""
        changed = False
        if "ranch" in self.words:
            from . import body_forms
            was, self.home = self.home, body_forms.at_own_ranch(self.server)
            if self.home and not was and clock >= self._home_next:
                self._home_next, self.skips[RANCH_SKIP], changed = clock + COOLDOWN, clock + HOLD, True
            elif was and not self.home and not self.visited:
                self.visited = changed = True            # READ [191]: the game notes it itself, but on its side only
        if "coach" in self.words:
            from . import stagecoach
            was, self.rides = self.rides, bool(getattr(stagecoach.of(self.world), "ride", None))
            if self.rides and not was:
                self.skips[COACH_SKIP], changed = clock + HOLD, True
        for member, until in self.skips.items():
            if until is not None and clock >= until:
                self.skips[member], changed = None, True
        if changed:
            self._changed()

    def dump(self) -> dict:
        return {"visited_ranch": self.visited}

    def load(self, saved) -> None:
        self.visited = bool((saved or {}).get("visited_ranch"))

    def _changed(self) -> None:
        changed = getattr(getattr(self.server, "panels", None), "_changed", None)
        if callable(changed):
            changed()                                    # the body's scripts go out again


def with_skip(netid: int, state: dict) -> dict:
    """HOOK: ds/server.py, state_now. The same object for every other script, without the switch and until the first new land."""
    if netid != MUSIC or state.get("var_members") != MEMBERS or _now is None or not _now.here():
        return state
    more = {EXPLORE_SKIP: _now.until is not None} if _now.sent else {}
    more.update((member, until is not None) for member, until in _now.skips.items())
    if _now.visited:
        more[VISITED] = True
    return dict(state, var_values={**(state.get("var_values") or {}), **more}) if more else state


def misfit() -> str:
    from . import producer, script_state, sim
    asset = sim.asset_of(MUSIC)
    shape = (script_state.state_for(asset, producer.DS_SYNC_SIMULATED) if asset is not None else None) or {}
    kinds = shape.get("var_kinds") or []
    return "" if len(kinds) == MEMBERS and all(tuple(kinds[n]) == (1, BOOL_KIND) for n in (EXPLORE_SKIP, VISITED, RANCH_SKIP, COACH_SKIP)) else "script 298 has another layout"


def joined(server) -> "More | None":
    """HOOK: ds/server.py _join_windows."""
    global _now
    from . import events
    before, _now = _now, None
    life = getattr(server.world, "life", None)
    if before is not None:
        events.forget(before.listener)
        if life is not None and before in life.managers:
            life.managers.remove(before)
    if not words() or life is None:
        return None
    why = misfit()
    if why:
        log.warning("[MUSIC] %s is left out: %s", SWITCH, why)
        return None
    _now = More(server)
    events.listen(_now.listener, "discover")
    life.managers.append(_now)
    if "ranch" in _now.words:
        from . import progress_save
        progress_save.keep(progress_save.character_register(server), "music_more", _now.dump, _now.load)
    return _now
