"""Day and night: the game's sky follows the world's clock (ALTA_DAYNIGHT=1; swarm 5, 24 December 2026).

  ALTA_DAYNIGHT=1        the game is told the time of day; a new world begins at 8:18, as the original's does
  ALTA_DAYNIGHT=light    the same, and the player's own faint light by night (script 3256 on the body). Run 030053: no crash,
                         but no light to be seen either. Cause and repair: first_person() below. NOT SEEN since the repair

SEEN 24 December 2026: runs 025751 (all hours, midnight, sunrise) and 030053 (the moon moves by itself; night after a rejoin).

How the game does it, READ in the game's own scripts (emulator_out/swarm4/game-side/reader/out/DR_WorldTime.txt):
  script 5157 DR_WorldTime runs on the main entity (entity 1). Its variable TimeOfDay is a value that moves by itself
  (chaser.py): hours, towards 24. State 2 "Time Of Day State" gives it to the sky; state 1 "Implement Out" gives it to every
  other script (MainEntity().IWorldTime: night lights, the sky colours of the regions, music, campfires of the bandits).
  Daytime 6:36 to 19:30 lasts 3000 s, the night 600 s, so the hours run at two speeds; at 24:00 the hour is set to 0 and the
  day goes up. Twilight ends 8:18 and begins 17:42. All of that is done by the SERVER: the client does not predict the script.
So the server sends it at the join and again when something of it changes (sunrise, 8:18, 17:42, sunset, midnight, /time):
six small updates in an hour. In between the game counts by itself.

Form: 5157 as Viewed or Remote has 7 branch bits (mask 7) and 8 variables, MEASURED data/script_state.json. Bits sent: 0 (the
first of "Implement in") and 2 ("Implement Out"). Bit 1 is a FURTHER bit of an "Implement in": never set, it crashes the game
(READ ghidra/step6/q6branch/NOTES.md 2). Range_Daytime (variable 0, record 717 STU_TimeRange by the game's own log,
run 025751) is not sent: only a world event of the server asks for it (READ DR_WorldEvent.txt line 143).

The world has one clock (Simulation.clock) for everything that burns, grows and is planned. The time of day is that clock plus
`world.day_shift` (habitat.now): /time only moves the shift, always forwards, so no fire goes out and no day comes twice.
Saved with the world as "daytime" (world_save.py): seconds and the moon. While the server is off no time passes."""
from __future__ import annotations

import logging
import os
import re

from . import habitat
from .chaser import Chaser
from .. import switches

log = logging.getLogger("ds.daynight")

SCRIPT, LIGHT = 5157, 3256
HANDS, HANDS_FORM, IN_FIRST_PERSON, SAYS_FIRST_PERSON = 225, (99, 45), 1 << 59, 1 << 60      # DR_WeaponManager, as Simulated
BITS, NEVER = 1 << 0 | 1 << 2, 1 << 1
MEMBERS = 8
TIME, DAY, MOON, PHASE, SCALE, IS_DAY, IS_TWILIGHT = range(1, 8)
SUNRISE, SUNSET = 23_760 / 3600, 70_200 / 3600           # READ Range_Daytime: 6:36 and 19:30
LIGHT_FROM, LIGHT_TO = 29_880 / 3600, 63_720.016 / 3600  # READ Range_Twilight: 8:18 and 17:42
FULL_DAY = habitat.DAY_SECONDS + habitat.NIGHT_SECONDS   # READ Duration_FullCycle 3600 s, Duration_Daytime 3000 s
BY_DAY = (SUNSET - SUNRISE) / habitat.DAY_SECONDS        # hours a second: 0.0043
BY_NIGHT = (24 - SUNSET + SUNRISE) / habitat.NIGHT_SECONDS       # 0.0185
MOONS = 30.0                                             # READ: MoonPhaseOffset = Rand(0, 30) in a new world
APART = 0.02                                             # hours the game may be off before it is told again
WORDS = {"sunrise": SUNRISE, "dawn": SUNRISE, "morning": 8.5, "day": 10.0, "noon": 12.0, "afternoon": 15.0, "evening": 18.5,
         "sunset": SUNSET, "dusk": SUNSET, "night": 22.0, "midnight": 0.0}      # OURS, but for sunrise and sunset


def _said() -> str:
    return switches.text("ALTA_DAYNIGHT").strip().lower()


def enabled() -> bool:
    return _said() in ("1", "on", "yes", "true", "light")


# --- the clock and the hour -------------------------------------------------------------------------------------------------------------
def phase_of(hour: float) -> float:
    """Seconds after sunrise at which it is this hour."""
    if SUNRISE <= hour < SUNSET:
        return (hour - SUNRISE) / BY_DAY
    return habitat.DAY_SECONDS + (hour - SUNSET) % 24 / BY_NIGHT


def hour_of(now: float) -> tuple[float, int]:
    """(hour 0 to 24, number of the day) at habitat.now(world). The number goes up at midnight (READ), from 0."""
    days, phase = divmod(now + habitat.FIRST, FULL_DAY)
    if phase < habitat.DAY_SECONDS:
        return SUNRISE + phase * BY_DAY, int(days)
    hour = SUNSET + (phase - habitat.DAY_SECONDS) * BY_NIGHT
    return (hour - 24, int(days) + 1) if hour >= 24 else (hour, int(days))


def sun_phase(hour: float) -> int:
    """READ state 14: 0 day, 1 evening, 2 night, 3 morning."""
    if not SUNRISE <= hour <= SUNSET:
        return 2
    return 3 if hour <= LIGHT_FROM else 1 if hour >= LIGHT_TO else 0


def new_world(world) -> None:
    """A new world begins when the twilight of its first morning is over (READ action 17: TimeOfDay = Range_Twilight.Min)."""
    world.day_shift, world.moon = 0.0, 0.0
    if enabled():
        import random
        world.day_shift = phase_of(LIGHT_FROM) - habitat.FIRST - world.clock
        world.moon = random.uniform(0.0, MOONS)


def dump(world) -> dict:
    return {"seconds": round(habitat.now(world), 1), "moon": round(getattr(world, "moon", 0.0), 2)}


def load(world, saved) -> None:
    seconds, moon = float(saved["seconds"]), float(saved.get("moon", 0.0))
    if not -habitat.FIRST <= seconds < 1e9 or not 0.0 <= moon <= MOONS:
        raise ValueError(f"no time of day: {saved}")
    world.day_shift, world.moon = seconds - world.clock, moon


# --- what the game is told --------------------------------------------------------------------------------------------------------------
def main_scripts(extra: str) -> str:
    """The scripts on the main entity (server.py ds_for), with the clock behind them."""
    if not enabled() or any(item.split(":")[0].strip() == str(SCRIPT) for item in extra.split(",")):
        return extra
    return ",".join(x for x in (extra, f"{SCRIPT}:{BITS:x}") if x)


def body_scripts(extra: str) -> str:
    """ALTA_DAYNIGHT=light: DR_PlayerTimeOfDay on the body; its one bit is its "Predicting Client Only" part."""
    return ",".join(x for x in (extra, f"{LIGHT}:1") if x) if _said() == "light" else extra


def first_person(net: int, state: dict) -> dict:
    """ALTA_DAYNIGHT=light, HOOK ds/server.py, for each of the body's scripts: the weapon script says that one looks through the
    player's eyes. READ DR_PlayerTimeOfDay.txt: the light burns only while Self().IWeapon1PVisualsHACK.WhileFirstPerson.
    READ DR_WeaponManager.txt: state [42] "first person" is bit 59 and was always sent; state [43], the "Implement Out" that
    tells it to the other scripts, is bit 60 and never was. An "Implement Out" without its bit is seen by no other script.
    The one other reader is the grass: a small round footprint in place of the body's (READ DR_PlayerBody.txt, Proxy2).
    Down or in third person bit 59 is off, and bit 60 goes with it. Without `light`: the very same state."""
    if net != HANDS or _said() != "light" or (state.get("branch_bits"), state.get("var_members")) != HANDS_FORM:
        return state
    bits = state.get("branch_value", 0)
    now = bits | SAYS_FIRST_PERSON if bits & IN_FIRST_PERSON else bits & ~SAYS_FIRST_PERSON
    return state if now == bits else dict(state, branch_value=now)


class Clock:
    """The clock as one connection's game has it."""

    def __init__(self, world) -> None:
        self.world, self.told, self.runs = world, None, None

    def _now(self) -> tuple:
        hour, day = hour_of(habitat.now(self.world))
        return hour, (day, sun_phase(hour))

    def due(self, frame: int) -> bool:
        """The game has to be told again: another part of the day, or its hour is no longer ours (/time)."""
        hour, part = self._now()
        return self.told != part or abs(self.runs.value(frame) - hour) > APART

    def dated(self, instances: list, frame: int) -> list:
        """The main entity's scripts with the time as it is at this frame."""
        hour, part = self._now()
        day, phase = part
        self.told, self.runs = part, Chaser.towards(max(1, frame), hour, BY_NIGHT if phase == 2 else BY_DAY, 24.0)
        values = {TIME: self.runs, DAY: float(day), MOON: float(getattr(self.world, "moon", 0.0)), PHASE: float(phase),
                  SCALE: 1.0, IS_DAY: phase != 2, IS_TWILIGHT: hour <= LIGHT_FROM or hour >= LIGHT_TO}
        log.info("[TIME] sent to the game: %s, day %d, %s", as_text(hour), day, ("day", "evening", "night", "morning")[phase])
        return [(a, net, dict(state, var_values=values) if net == SCRIPT and state.get("var_members") == MEMBERS else state)
                for a, net, state in instances]

    def lost(self) -> None:
        self.told = None


def clock_for(world, instances: list) -> Clock | None:
    """For the main entity's data; None when the script is not among them."""
    return Clock(world) if enabled() and any(net == SCRIPT for _a, net, _s in instances) else None


# --- /time -----------------------------------------------------------------------------------------------------------------------------
def as_text(hour: float) -> str:
    minutes = int(hour * 60 + 1e-6) % 1440
    return f"{minutes // 60}:{minutes % 60:02d}"


def read_hour(text: str) -> float:
    word = text.strip().lower()
    if word in WORDS:
        return WORDS[word]
    m = re.fullmatch(r"(\d{1,2})(?:[:.](\d{2}))?", word)
    if m is None or int(m[1]) > 24 or int(m[2] or 0) > 59 or (int(m[1]) == 24 and int(m[2] or 0)):
        raise ValueError("write /time noon, /time night or /time 18:30")
    return (int(m[1]) + int(m[2] or 0) / 60) % 24


def move_to(server, hour: float) -> None:
    """The next time it is this hour. Never backwards: a day that is over does not come again."""
    world = server.world
    phase = (habitat.now(world) + habitat.FIRST) % FULL_DAY
    world.day_shift = getattr(world, "day_shift", 0.0) + (phase_of(hour) - phase) % FULL_DAY
    jobs = getattr(server, "jobs", None)
    if jobs is not None:
        jobs.day_moved()                                 # its next sunrise was planned for the old one


def tell(world) -> str:
    now = habitat.now(world)
    hour, day = hour_of(now)
    night = habitat.sky(now).night
    text = f"It is {as_text(hour)} on day {day + 1}. The sun {'rises' if night else 'sets'} in {habitat.minutes_left(now)}."
    return text if enabled() else text + " (Only the server's clock: the game's sky does not follow, ALTA_DAYNIGHT is off.)"


def answer(server, rest: str) -> str:
    if rest.strip():
        move_to(server, read_hour(rest))
    return tell(server.world)
