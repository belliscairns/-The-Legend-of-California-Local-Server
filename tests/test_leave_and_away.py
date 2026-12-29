"""ALTA_LOGOUT_WAIT (ds/world/logout_wait.py) and ALTA_AWAY (ds/world/away.py), in the real server with a saved game. Offline.
Run: PYTHONPATH=. python tests/test_leave_and_away.py"""
import os
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import away, building, crafting as C, hud_status, logout_wait as L, station_work as S  # noqa: E402
from tests.support import with_env  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_logout import menu_command  # noqa: E402
from tests.test_station_work import FURNACE, ON, put_up  # noqa: E402
from tests.test_world_start import KEPT, Clock, One  # noqa: E402

HOUR = 3600.0


class Kept:
    """The settings of the process come back after it."""

    def __enter__(self):
        self.was = dict(os.environ)
        return self

    def __exit__(self, *_):
        os.environ.clear()
        os.environ.update(self.was)


def shown():
    now = hud_status._now
    return next((t for t, n in hud_status._numbers.items() if n == now.active), None)


def start(name, clock, **more):
    more = {**switches(), "ALTA_SPAWNS": "", "ALTA_WILDLIFE": "0", "ALTA_LOGOUT_WAIT": "1", **more}
    more.pop("ALTA_SAVE", None)                          # the file of this test, not the one of the usual start
    v = One(name, clock, **more).join()
    v.play(None, 7.0)
    return v


# --- the countdown -------------------------------------------------------------------------------------------------------
def test_leaving_takes_twenty_seconds():
    with Kept(), Clock() as clock:
        v = start("wait", clock)
        menu_command(v, "AltaGame.Logout")
        v.play(None, 0.5)
        assert v.s.world_ready and shown() == "Logging out in 20 s. Walk to stay", shown()
        health = v.world.health.current
        v.play(None, 5.0)
        assert shown() == "Logging out in 15 s. Walk to stay", shown()
        v.world.hurt(5.0, "a test", "test")
        assert v.world.health.current < health, "the body can be hurt meanwhile"
        assert v.s._command("/logout").startswith("Logging out in 15 s"), "asking again does not begin anew"
        v.play(None, 13.5)
        assert v.s.world_ready
        v.play(None, 1.5)
        assert not v.s.world_ready and any(b["close"] and b["channel"] == 0 for b in v.game.bunches())
        v.join(None)
        v.play(None, 25.0)
        assert v.s.world_ready and getattr(v.s, "leaving", None) is None, "the wish to leave does not go over a join"
        v.leave()


def test_walking_and_falling_stop_it():
    with Kept(), Clock() as clock:
        v = start("stop", clock)
        assert v.s._command("/logout") == "Logging out in 20 s. Walk to stay."
        v.play(None, 3.0)
        x, y, z = v.world.player.position
        v.play((x + 60, y, z), 1.0)
        assert v.s.leaving is not None, "a push is not a walk"
        v.play((x + 260, y, z), 1.0)
        assert v.s.leaving is None and shown() == L.STAYS, shown()
        v.play(None, 25.0)
        assert v.s.world_ready
        v.s._command("/logout")
        v.play(None, 1.0)
        v.world.hurt(500.0, "a test", "test")
        v.play(None, 1.0)
        assert v.s.leaving is None and v.s.world_ready and v.s._command("/logout").startswith(L.FELL)
        v.leave()


def test_at_home_and_without_the_switch_at_once():
    with Kept(), Clock() as clock:
        v = start("home", clock)
        number, placing = 990001, v.s.trade.placing
        thing = SimpleNamespace(place=tuple(v.world.player.position), entity=SimpleNamespace(rotation=None))
        building_ = placing.building
        real, building_.claims = building_.claims, lambda: [building.Claim("ranch", thing.place, 0.0, number)]
        assert L.asked(v.s, v.game.addr) is None, "READ: no wait on one's own ranch"
        building_.claims = lambda: [building.Claim("tent", thing.place, 0.0, number)]
        assert L.asked(v.s, v.game.addr)
        v.s.leaving, building_.claims = None, real
        os.environ["ALTA_LOGOUT_WAIT"] = "0"
        assert v.s._command("/logout") == "Saved and logged out." and not v.s.world_ready


def test_a_failed_save_keeps_the_player():
    from unittest.mock import patch
    from ds.world import persistence as P
    with Kept(), Clock() as clock:
        v = start("full", clock)
        v.s._command("/logout")
        with patch.object(P, "write", side_effect=OSError("full")):
            v.play(None, 21.0)
            assert v.s.world_ready and v.s.leaving is None and shown() == L.NOT_SAVED, shown()
        v.leave()


# --- the hours away ------------------------------------------------------------------------------------------------------
def later(hours):
    """The computer's clock, so many hours on."""
    return SimpleNamespace(time=lambda: time.time() + hours * HOUR)


def test_the_cap():
    for text, hours in (("", 0), ("0", 0), ("1", 8), ("on", 8), ("4", 4), ("2.5", 2.5), ("-3", 0), ("nan", 0), ("999", 0), ("soon", 0)):
        assert with_env(away.cap, ALTA_AWAY=text) == hours * HOUR, text


def test_the_hours_are_given_once():
    seconds = C.recipes()["metal_iron_bar"]["seconds"]
    more = {**KEPT, "ALTA_TRADE": "1", **ON, "ALTA_MAIL": "1", "ALTA_POST": "wait", "ALTA_LOST_GEAR": "1", "ALTA_PROGRESSION": "1", "ALTA_HUD_STATUS": "banner"}
    real = away.time

    def again(name, clock, **extra):
        building._data = None
        S._last = S._now = None
        v = One(name, clock, **{**more, **extra}).join(None)
        v.play(None, 2.0)
        return v
    try:
        for switch, gone in (("4", 6.0), ("0", 6.0), ("4", 0.0), ("4", -5.0)):
            with Kept(), Clock() as clock:
                name = f"away{switch}{gone:g}"
                away.time = real
                v = again(name, clock, ALTA_AWAY=switch)
                t = v.s.trade
                for key, count in ((FURNACE, 1), ("iron_ore", 40)):
                    t.giver.give(key, count)
                v.play(None, 1.0)
                n = put_up(t, FURNACE)
                S.of(t).start(n, "metal_iron_bar", 6)
                v.s.mail.send("A", "B", {"money": {"cash": 1}})
                v.s.lost_gear.rows.append({"place": [90000.0, 90000.0, 0.0], "left": 5 * HOUR, "holds": [["cloth", 1.0, {}]]})
                v.s.lost_gear.rows.append({"place": [90000.0, 90000.0, 0.0], "left": 2 * HOUR, "holds": [["cloth", 1.0, {}]]})
                v.play(None, 2.0)
                day = t.shops.today()
                assert v.s.mail.pending
                v.leave()
                away.time = later(gone)
                v = again(name, clock, ALTA_AWAY=switch)
                t = v.s.trade
                machine = next(iter(S.of(t).machines.values()))
                given = switch == "4" and gone > 0
                assert (machine.out.count("iron_bar") == 6) is given, (switch, gone, machine.dump())
                assert (not v.s.mail.pending) is given and len(v.s.mail.letters) == given
                left = [round(row["left"] / HOUR, 1) for row in v.s.lost_gear.rows]
                assert left == ([1.0, 1.0] if given else [5.0, 2.0]), left
                assert (t.shops.day_began >= 4 * HOUR - 60) is given, t.shops.day_began
                if given:
                    v.play(None, 8.0)
                    assert shown() == "4 hours went by while you were away", shown()
                    for row in v.s.lost_gear.rows:
                        row["left"] = 5 * HOUR
                    began = t.shops.day_began
                    v.leave()
                    v.join(None)
                    v.play(None, 1.0)
                    assert v.s.trade.shops.day_began == began, "once in a run"
                    assert v.s.lost_gear.rows[0]["left"] > 5 * HOUR - 60
                    v.leave()
                    for _ in range(600):                 # the server runs on, nobody is in
                        clock.now += 1.0
                        v.s.step_world(clock.now)
                    v.join(None)
                    v.play(None, 1.0)
                    assert 5 * HOUR - 660 < v.s.lost_gear.rows[0]["left"] < 5 * HOUR - 590, v.s.lost_gear.rows[0]["left"]
                assert day == 0
                v.leave()
    finally:
        away.time = real


def test_a_fire_burns_and_a_saw_waits():
    from tests import test_station_work as X
    from ds.world import stations
    with X.at_work(), X.env(ALTA_STATIONS="1", **ON):
        fuel = next(k for k, f in stations.FUELS.items() if stations.fits(X.P + "campfire", k))
        ds, _c, t, _part, n = X.standing(key=X.P + "campfire", fuel=True)
        X.fresh()
        fire = t.stations.fire(n)
        assert fire.spec.always
        fire.put(fuel, 3)
        burn = stations.FUELS[fuel].burn / fire.spec.idle
        away.stations(ds, 1.5 * burn)
        assert fire.count() == 1.0 and fire.active, (fire.dump(), burn)
        away.stations(ds, 10 * burn)
        assert fire.empty() and fire.active is None
    with X.at_work(), X.env(**ON):
        ds, _c, _t, part, n = X.standing(("log", 5), key=X.PEDAL)
        X.fresh()
        part.start(n, "manual_processed_lumber_log", 1)
        before = part.machine(n).dump()
        assert before["lanes"] or before["queue"]
        assert away.stations(ds, 8 * HOUR) == 0
        after = part.machine(n).dump()
        assert not after.get("out") and sum(part.machine(n).left().values()) == 1, after


if __name__ == "__main__":
    from tests.support import run
    run(globals())
