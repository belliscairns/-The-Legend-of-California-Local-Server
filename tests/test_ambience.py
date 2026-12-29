"""The server-side mood of ds/world/ambience.py (ALTA_AMBIENCE). Standalone, no pytest, no port, no game.

Run from alta-local-server:  PYTHONPATH=. PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe tests/test_ambience.py
It uses the real ambience and daynight; the world, the fight and the places are small stand-ins that keep only the parts
ambience touches (world.clock/day_shift/things/health/player, combat.on_alarm, outposts.of)."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ds.world import ambience, daynight, habitat   # noqa: E402
from ds.world import outposts as outposts_mod       # noqa: E402
from ds.world import sound as sound_mod             # noqa: E402


class FakeCombat:
    def __init__(self) -> None:
        self.listeners: list = []

    def on_alarm(self, cb) -> None:
        self.listeners.append(cb)

    def shoot(self) -> None:
        for cb in self.listeners:
            cb("shot", (0.0, 0.0, 0.0), None)


class FakeDowned:
    def __init__(self, down: bool) -> None:
        self.screen, self.down = object(), down


def world_at(hour: float, down: bool | None = None, player_xy=(0.0, 0.0)):
    w = SimpleNamespace()
    w.day_shift = 0.0
    w.clock = daynight.phase_of(hour) - habitat.FIRST       # habitat.now -> this hour of the day
    w.things = object()
    w.player = SimpleNamespace(position=(player_xy[0], player_xy[1], 0.0))
    w.health = SimpleNamespace(downed=FakeDowned(down)) if down is not None else None
    w.life = SimpleNamespace(managers=[])
    return w


def check(name: str, got, want) -> None:
    assert got == want, f"{name}: got {got!r}, want {want!r}"
    print("ok:", name)


def test_chosen() -> None:
    check("off empty", ambience.chosen(""), frozenset())
    check("off word", ambience.chosen("off"), frozenset())
    check("on all", ambience.chosen("1"), frozenset(ambience.PARTS))
    check("parts", ambience.chosen("mood, cue"), frozenset({"mood", "cue"}))
    check("one part", ambience.chosen("cue"), frozenset({"cue"}))


def test_night_vs_day() -> None:
    amb_day = ambience.Ambience(world_at(12.0), on=frozenset({"mood"}))
    check("noon is explore", amb_day.current(), ambience.EXPLORE)
    amb_night = ambience.Ambience(world_at(22.0), on=frozenset({"mood"}))
    check("ten pm is night", amb_night.current(), ambience.NIGHT)


def test_combat_hold() -> None:
    w, fight = world_at(12.0), FakeCombat()
    amb = ambience.Ambience(w, combat=fight, on=frozenset({"mood"}))
    check("quiet is explore", amb.current(w.clock), ambience.EXPLORE)
    fight.shoot()
    check("a shot is combat", amb.current(w.clock), ambience.COMBAT)
    check("still combat before the hold", amb.current(w.clock + ambience.COMBAT_HOLD - 1.0), ambience.COMBAT)
    check("explore after the hold", amb.current(w.clock + ambience.COMBAT_HOLD + 1.0), ambience.EXPLORE)


def test_priority_dead_over_combat() -> None:
    w, fight = world_at(22.0, down=True), FakeCombat()     # night + a fight + down: dead wins
    amb = ambience.Ambience(w, combat=fight, on=frozenset({"mood"}))
    fight.shoot()
    check("dead beats combat/night", amb.current(w.clock), ambience.DEAD)


def test_settlement(monkeypatched=None) -> None:
    w = world_at(12.0, player_xy=(10.0, 10.0))
    place = SimpleNamespace(at=(0.0, 0.0, 0.0), reach=1000.0, name="Stockton")
    saved = getattr(outposts_mod, "of", None)
    outposts_mod.of = lambda world: SimpleNamespace(places=[place])
    try:
        amb = ambience.Ambience(w, on=frozenset({"mood"}))
        check("inside a place is settlement", amb.current(), ambience.SETTLEMENT)
        w.player.position = (9000.0, 9000.0, 0.0)
        check("far away is explore", amb.current(), ambience.EXPLORE)
    finally:
        outposts_mod.of = saved


def test_step_logs_and_default_off() -> None:
    # default off: step does nothing, nothing is heard
    w, fight = world_at(12.0), FakeCombat()
    off = ambience.Ambience(w, combat=fight, on=frozenset())
    off.step(w.clock)
    check("off: no listener", len(fight.listeners), 0)
    check("off: still explore", off.mood, ambience.EXPLORE)
    # on: step moves the mood as the fight starts
    w2, fight2 = world_at(12.0), FakeCombat()
    amb = ambience.Ambience(w2, combat=fight2, on=frozenset({"mood"}))
    amb.step(w2.clock)
    check("on: explore at first", amb.mood, ambience.EXPLORE)
    fight2.shoot()
    amb.step(w2.clock)
    check("on: combat after a shot", amb.mood, ambience.COMBAT)


def test_cue_only_with_part() -> None:
    plays: list = []
    saved = sound_mod.play
    sound_mod.play = lambda world, name, place=None, after=0.0: plays.append(name) or True
    try:
        # "mood" only: no cue sent on entering combat
        w, fight = world_at(12.0), FakeCombat()
        amb = ambience.Ambience(w, combat=fight, on=frozenset({"mood"}))
        fight.shoot()
        amb.step(w.clock)
        check("mood only: no cue", plays, [])
        # "mood,cue": the one confirmed one-shot is offered
        w2, fight2 = world_at(12.0), FakeCombat()
        amb2 = ambience.Ambience(w2, combat=fight2, on=frozenset({"mood", "cue"}))
        fight2.shoot()
        amb2.step(w2.clock)
        check("cue on: combat one-shot", plays, [ambience.COMBAT_CUE])
    finally:
        sound_mod.play = saved


def test_new_game_stops() -> None:
    w, fight = world_at(12.0), FakeCombat()
    amb = ambience.Ambience(w, combat=fight, on=frozenset({"mood"}))
    w.things = object()                                   # a new game: this join is over
    check("here() false after a new game", amb.here(), False)
    fight.shoot()
    amb.step(w.clock)
    check("no mood change after the join is over", amb.mood, ambience.EXPLORE)


def main() -> None:
    for fn in (test_chosen, test_night_vs_day, test_combat_hold, test_priority_dead_over_combat, test_settlement,
               test_step_logs_and_default_off, test_cue_only_with_part, test_new_game_stops):
        fn()
    print("ALL OK")


if __name__ == "__main__":
    main()
