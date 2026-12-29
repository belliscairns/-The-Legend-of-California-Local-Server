"""The hours in which nobody played, given to the world when somebody comes in again (swarm 13, second round). Rules only, NOT SEEN in a game.

  ALTA_AWAY=8     at most so many hours at a time ("1", "on": 8). Off without it: while the server is off no time passes at all. The owner's choice.

The game's own server runs day and night (READ: DR_DeathBox counts 86400 s, DR_ProcessingStation and DR_Mail count in the server's time). This one is off
most of the day. So at the first join of a run the time since the file was written (`saved_at` of the world's part "time") is given to:
  * the stations of station_work.py: they go on with their queue, lanes, speed and fuel as if somebody had stood by; the pedal saw does not (it needs one)
  * the fires that burn always (campfires, stations.py): their fuel goes
  * the shops: the shop day goes on, so shelves that were bought out are filled again
  * the post: a letter that was on its way comes
  * the box of lost gear: its 24 hours run. OURS: it always keeps LEAST, so that nothing goes that he had no chance to fetch
The last two also stand still while the server runs and the player is out; they get those hours at every join.
NOT given: the player's own body (hunger, buffs), animals, plants and rocks, seedlings, the time of day and the weather: each goes on where it was.
A second player's own post and box get nothing. Nothing is made twice: the hours are given once in a run, and what they made is saved with the world."""
from __future__ import annotations

import logging
import math
import time

from .. import switches

log = logging.getLogger("ds.away")

SWITCH, PART = "ALTA_AWAY", "away"
HOURS = 8.0                                              # OURS: what "1" means
LONGEST = 168.0                                          # OURS: a week, whatever is asked for
LEAST = 3600.0                                           # OURS
CHUNK = 60.0                                             # seconds a station takes at a time
TELL_AFTER = 8.0                                         # seconds after the join


def cap() -> float:
    """Seconds; 0: off."""
    text = switches.text(SWITCH).strip().lower()
    if not text or not switches.is_on(text, other=True):
        return 0.0
    if switches.is_on(text):
        return HOURS * 3600.0
    try:
        hours = float(text)
    except ValueError:
        hours = math.nan
    if not 0.0 < hours <= LONGEST:
        log.warning("[AWAY] %s=%r is not a number of hours from 1 to %g: off", SWITCH, text, LONGEST)
        return 0.0
    return hours * 3600.0


class Away:
    """One for each run of the server (`server.away`)."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.last: float | None = None                   # the world's clock when somebody was last in
        self.alone = 0.0                                 # from the file: how long the world had then run with nobody in
        self.turn = 0

    def dump(self) -> dict:
        """Read only by a later run. How long the character has been out when the world was written."""
        return {"alone": 0.0 if self.last is None or self.server.world_ready else round(max(0.0, self.world.clock - self.last), 1),
                "age": round(self._age() + float(self.world.clock), 1)}

    def _age(self) -> float:
        return float(getattr(getattr(self.server, "keeper", None), "age", 0.0) or 0.0)

    def load(self, saved) -> None:
        """An absence counts only for the next visit: when the world has run on since this was written (a visit without the switch), it is over."""
        saved = saved if isinstance(saved, dict) else {}
        number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and 0.0 <= v < math.inf  # noqa: E731
        alone, age = saved.get("alone"), saved.get("age")
        self.alone = float(alone) if number(alone) and (not number(age) or abs(self._age() - age) <= 5.0) else 0.0

    def note(self, turn: int) -> None:
        if turn == self.turn:
            self.last = self.world.clock
            self.world.at(self.world.clock + 1.0, lambda: self.note(turn))


def _off(server, now: float) -> float:
    """Seconds since the world's part of the file was written that its clock has not run since."""
    written = getattr(getattr(server, "keeper", None), "saved_at", None)
    if not isinstance(written, (int, float)) or not 0.0 < written <= now:
        return 0.0                                       # no file, an older one, or the computer's clock was set back
    return max(0.0, now - written - max(0.0, float(server.world.clock)))


# --- what gets the hours ----------------------------------------------------------------------------------------------
def stations(server, seconds: float) -> int:
    """-> how many of them finished something."""
    from . import station_work
    trade = getattr(server, "trade", None)
    work, fuel, clock, busy = station_work.of(trade), getattr(trade, "stations", None), server.world.clock, 0
    numbers = list(work.numbers()) if work is not None and station_work.has("queue") else []
    more = [n for n in (*trade.placing.up, *getattr(fuel, "standing", ())) if n not in numbers] if fuel is not None and hasattr(fuel, "fire") else []
    for number in (*numbers, *more):
        try:
            fire = fuel.fire(number) if fuel is not None and hasattr(fuel, "fire") else None
            machine = work.machines.get(work._where(number)) if number in numbers else None
            if machine is not None and work.spec(number).by_hand:
                machine = None                           # it stands still without somebody beside it
            left, done = seconds, False
            while left > 0:
                step = min(CHUNK, left)
                left -= step
                if machine is not None and (machine.lanes or machine.queue and not machine.over):
                    done |= work._run(machine, number, step)
                    continue                             # its fuel, if it has any, was counted by the work
                if fire is None or not fire.spec.always:
                    break                                # nothing more happens here
                fire.seen = clock - step
                fire.busy_until = min(fire.busy_until, fire.seen)      # nothing was being made at it then
                fire.advance(clock)
                if fire.active is None and not fire.slots and machine is None:
                    break
            busy += bool(done)
        except Exception as ex:  # noqa: BLE001 - the others go on
            log.warning("[AWAY] the station %s gets no time: %s: %s", number, type(ex).__name__, ex)
    return busy


def shops(server, seconds: float) -> None:
    have = getattr(getattr(server, "trade", None), "shops", None)
    if have is not None and hasattr(have, "day_began"):
        have.day_began += seconds


def post(server, seconds: float) -> None:
    for row in getattr(getattr(server, "mail", None), "pending", None) or ():
        row[1] -= seconds                                # post.Post.step hands over what is due


def lost_gear(server, seconds: float) -> None:
    for row in getattr(getattr(server, "lost_gear", None), "rows", None) or ():
        row["left"] = max(min(row["left"], LEAST), row["left"] - seconds)


def words(seconds: float) -> str:
    hours = math.floor(seconds / 3600.0 + 1e-6)
    return f"{hours} hour{'s' * (hours != 1)} went by while you were away" if hours else ""


def joined(server) -> Away | None:
    """HOOK: ds/server.py _join_windows, by name, after all that is given time here."""
    most = cap()
    front = getattr(server, "front", None)
    if not most or front is not None and getattr(front, "second", None) is server:
        return None
    from . import progress_save
    me, first = getattr(server, "away", None), False
    if me is None:
        me, first = Away(server), True
        server.away = me
    off = _off(server, time.time()) if first else 0.0
    out = 0.0 if first or me.last is None else max(0.0, server.world.clock - me.last)      # the world ran on, the player was out
    progress_save.keep(progress_save.world_register(server), PART, me.dump, me.load if first else lambda _saved: None)
    if first:
        out = me.alone + (float(server.world.clock) if off else 0.0)
    world, own = min(off, most), min(off + out, most)
    me.turn += 1
    me.note(me.turn)
    for name, seconds, give in (("stations", world, stations), ("shops", world, shops), ("post", own, post), ("lost gear", own, lost_gear)):
        if seconds >= 1.0:
            try:
                give(server, seconds)
            except Exception as ex:  # noqa: BLE001 - the player comes first
                log.warning("[AWAY] %s get no time: %s: %s", name, type(ex).__name__, ex)
    if own >= 1.0:
        log.info("[AWAY] %.0f s go to the stations and shops, %.0f s to the post and the lost gear (at most %.0f)", world, own, most)
    text = words(world)
    if text:
        from . import hud_status
        server.world.at(server.world.clock + TELL_AFTER, lambda: hud_status.hint(text))
    return me
