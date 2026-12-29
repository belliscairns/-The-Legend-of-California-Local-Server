"""The time of day (ALTA_DAYNIGHT, ds/world/daynight.py). Offline; what the game does with it: emulator_out/swarm5/daynight/NOTES.md."""
import contextlib
import logging
import math
import os
import random
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ds.world import daynight as D, habitat, producer, script_state, sim  # noqa: E402


@contextlib.contextmanager
def env(**kw):
    was = {k: os.environ.get(k) for k in kw}
    os.environ.update({k: v for k, v in kw.items()})
    try:
        yield
    finally:
        for k, v in was.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


def world(clock=0.0, shift=0.0):
    return SimpleNamespace(clock=clock, day_shift=shift, moon=3.0)


if not sim.ADIC_RECORDS:
    sim.load_adic(sim.DEFAULT_ADIC_PATH)


def test_the_hours():
    assert D.hour_of(-habitat.FIRST) == (D.SUNRISE, 0)
    for hour in (0.0, 3.0, 6.5, 6.6, 8.3, 12.0, 17.7, 19.49, 19.5, 22.0, 23.99):
        now = D.phase_of(hour) - habitat.FIRST
        assert math.isclose(D.hour_of(now)[0], hour, abs_tol=1e-6), hour
        assert habitat.sky(now + 0.001).night == (not D.SUNRISE <= hour < D.SUNSET), hour
        assert D.hour_of(now)[1] == (1 if hour < D.SUNRISE else 0), "the day goes up at midnight"
    assert math.isclose(D.phase_of(D.SUNSET), 3000.0) and [D.sun_phase(h) for h in (3, 7, 12, 18, 22)] == [2, 3, 0, 1, 2]
    before = -1.0
    for t in range(0, 8000, 7):                          # evenly, and never backwards
        hour, day = D.hour_of(t)
        assert 0 < day * 24 + hour - before < 1.01 + 24 * (t == 0) + 24, t
        before = day * 24 + hour


def test_only_when_something_changes():
    with env(ALTA_DAYNIGHT="1"):
        w = world()
        c = D.Clock(w)
        told, shape = [], script_state.state_for(sim.asset_of(D.SCRIPT), 1)
        rows = [(1, 3964, {}), (3, D.SCRIPT, shape)]
        for step in range(0, 3600 * 4):                  # an hour, four times a second
            w.clock, frame = step / 4, 1 + int(step / 4 * 62.5)
            if c.due(frame):
                told.append(D.as_text(D.hour_of(w.clock)[0]))
                c.dated(rows, frame)
        assert told == ["9:10", "17:42", "19:30", "0:00", "6:36", "8:18"], told
        w.day_shift = 100.0
        assert c.due(frame), "/time"
        c.dated(rows, frame)
        assert not c.due(frame + 1)
        c.lost()
        assert c.due(frame + 1)


def test_what_is_sent():
    assert D.main_scripts("5577:1") == "5577:1", "off: as it was"
    with env(ALTA_DAYNIGHT="1"):
        assert D.main_scripts("5577:1") == "5577:1,5157:5" and D.BITS & D.NEVER == 0 and D.body_scripts("9") == "9"
        for mode in (0, 1):
            shape = script_state.state_for(sim.asset_of(D.SCRIPT), mode)
            assert (shape["branch_bits"], shape["var_members"]) == (7, D.MEMBERS)
            shape["branch_value"] = D.BITS
            rows = D.Clock(world(clock=2000.0)).dated([(3, D.SCRIPT, shape)], 500)
            values = rows[0][2]["var_values"]
            assert values[D.TIME].frames == 500 and values[D.TIME].target == 24.0 and values[D.IS_DAY] is True
            assert script_state.fitting_values(rows[0][2], D.SCRIPT) == values, "every value is of the recorded kind"
            data = producer.encode_ds_data(rows, mode)
            print("   bits of the clock alone, mode", mode, ":", data.num_bits)


def test_time_moves_forwards():
    calls = []
    server = SimpleNamespace(world=world(clock=1000.0), jobs=SimpleNamespace(day_moved=lambda: calls.append(1)))
    last = habitat.now(server.world)
    for word, says in (("noon", "12:00"), ("night", "22:00"), ("18:30", "18:30"), ("6", "6:00"), ("midnight", "0:00"), ("24:00", "0:00")):
        text = D.answer(server, word)
        assert text.startswith(f"It is {says} "), text
        assert habitat.now(server.world) >= last and server.world.clock == 1000.0
        last = habitat.now(server.world)
    assert len(calls) == 6 and "does not follow" in D.answer(server, "")
    for wrong in ("25:00", "12:60", "yesterday", "24:30", "-3"):
        try:
            D.answer(server, wrong)
        except ValueError:
            continue
        raise AssertionError(wrong)


def test_new_and_saved_world():
    w = sim.Simulation()
    assert w.day_shift == 0.0 and habitat.now(w) == 0.0
    with env(ALTA_DAYNIGHT="1"):
        w = sim.Simulation()
        assert D.as_text(D.hour_of(habitat.now(w))[0]) == "8:18" and 0 <= w.moon <= 30
        w.clock += 9000.0
        saved, was = D.dump(w), D.hour_of(habitat.now(w))
        w.new_game()
        D.load(w, saved)
        again = D.hour_of(habitat.now(w))
        assert abs(again[0] - was[0]) < 0.01 and again[1] == was[1] == 2
        for bad in ({"seconds": -9999}, {"seconds": float("nan")}, {"seconds": 1, "moon": 99}):
            try:
                D.load(w, bad)
            except ValueError:
                continue
            raise AssertionError(bad)


def test_jobs_follow():
    from ds.world import jobs
    plans, said = [], []
    w = world(clock=100.0)
    j = object.__new__(jobs.Jobs)
    j.world, j.day_seconds, j.offers, j.closed, j.rest_until, j.say = w, 3600.0, {1: 2}, False, -1, said.append
    w.at = lambda when, do: plans.append((when, do))
    j.day = j._today()
    j._plan_sunrise()
    assert plans[-1][0] == 3000.0
    D.move_to(SimpleNamespace(world=w, jobs=j), 22.0)
    assert j.is_night() and j.day == 0 and not said and math.isclose(plans[-1][0], 100.0 + habitat.sky(habitat.now(w)).left)
    w.clock = 3000.0
    plans[0][1]()
    assert len(plans) == 2, "the old sunrise does nothing"
    w.clock = plans[1][0]
    plans[1][1]()
    assert j.day == 1 and said and len(plans) == 3


class Told(logging.Handler):
    """What the game was told, as the log has it."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.lines = []

    def emit(self, record):
        if "[TIME]" in record.getMessage():
            self.lines.append(record.getMessage().split(": ", 1)[1])


@contextlib.contextmanager
def told():
    ear, log = Told(), logging.getLogger("ds.daynight")
    was = log.level
    log.setLevel(logging.INFO)
    log.addHandler(ear)
    try:
        yield ear.lines
    finally:
        log.removeHandler(ear)
        log.setLevel(was)


def test_a_whole_game():
    """The real server with a made-up game: told at the join, then only when something changes, and at once after /time."""
    from tests.test_trade_play import Started
    with told() as lines, Started(ALTA_DAYNIGHT="1") as g:
        g.play(seconds=5.0)
        assert lines and set(x.split(",")[0] for x in lines) == {"8:18"}, lines
        many = len(lines)
        g.play(seconds=5.0)
        assert len(lines) == many, "nothing changed: nothing is sent"
        assert g.server._command("/time night").startswith("It is 22:00")
        g.play(seconds=2.0)
        assert len(lines) == many + 1 and lines[-1].startswith("22:00, day 0, night"), lines
        assert not g.faults.lines, g.faults.lines


def test_it_goes_on_over_a_join_and_a_restart():
    from tests import test_world_start as T
    was = dict(os.environ)
    try:
        for name, more in (("saved", {}), ("kept", {"ALTA_WORLD_START": "1"})):
            with T.Clock() as clock, told() as lines:
                v = T.One("day_" + name, clock, ALTA_DAYNIGHT="1", **more)
                v.s.start_world_early()
                v.join(T.START, 2.0)
                v.s._command("/time 18:30")
                v.play(T.START, 2.0)
                hour, moon = D.hour_of(habitat.now(v.world)), v.world.moon
                v.leave()
                assert v.file["world"]["parts"]["daytime"]["moon"] == round(moon, 2)
                del lines[:]
                v.join(T.START, 2.0)                     # the same server
                assert lines[-1].startswith("18:3"), (name, lines)
                again = D.hour_of(habitat.now(v.world))
                assert again[1] == hour[1] and 0 <= again[0] - hour[0] < 0.1, (name, hour, again)
                v.leave()
                w = T.One("day_" + name, clock, ALTA_DAYNIGHT="1", **more)       # the server started again
                w.s.start_world_early()
                del lines[:]
                w.join(T.START, 2.0)
                last = D.hour_of(habitat.now(w.world))
                assert last[1] == hour[1] and 0 <= last[0] - again[0] < 0.1 and lines[-1].startswith("18:3"), (name, again, last)
                w.leave()
    finally:
        os.environ.clear()
        os.environ.update(was)


def test_a_kept_world_is_not_written_for_the_time_alone():
    """With nobody in, the hour that went on is no change of the world (as its age): else the file is written every minute."""
    from tests import test_world_start as T
    was = dict(os.environ)
    try:
        with T.Clock() as clock:
            v = T.One("day_alone", clock, ALTA_DAYNIGHT="1", ALTA_WORLD_START="1")
            v.s.start_world_early()
            v.join(T.START, 2.0)
            v.leave()
            number = v.s.keeper.number
            T._alone(v, 130.0)
            v.end()
            assert v.s.keeper.number == number, "nothing of the world changed: nothing is written"
            before = habitat.now(v.world)
            v.join(T.START, 1.0)
            assert habitat.now(v.world) >= before, "the time that went on with nobody in is not taken back"
            v.leave()
    finally:
        os.environ.clear()
        os.environ.update(was)


def test_the_first_shop_day_is_a_whole_one():
    """A new world begins at 8:18, before habitat.now 0: the shelves must not be filled again three minutes later."""
    from ds.world import shops
    for switch in ("0", "1"):
        with env(ALTA_DAYNIGHT=switch):
            w = sim.Simulation()
            s = shops.Shops(SimpleNamespace(world=w))
            days = []
            for w.clock in (0.0, 300.0, 3599.0, 3601.0):
                days.append(s.today())
            assert days == [0, 0, 0, 1], (switch, days)
            assert math.isclose(s.dump()["day_seconds"], 1.0, abs_tol=0.11)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
