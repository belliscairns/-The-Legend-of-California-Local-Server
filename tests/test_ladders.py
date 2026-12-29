"""Climbing ladders (ds/world/ladders.py), offline: the whole server with the settings of run_everything.bat and a stand-in
for the game that reports its place four times a second, as the game does. NOTHING here was seen in the game.
The stand-in's reports come evenly. The game's do not (97 in 100 are 0.23 to 0.27 s apart, the rest 0.17 to 0.44: MEASURED in
the owner's session), so four tests feed health.py and the watch alone with reports that come unevenly (`Alone`).

Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_ladders.py [name ...]
     `--bytes bare|off|on` prints the check numbers test_switch_off_sends_the_same_bytes compares (it starts them itself)."""
import hashlib
import math
import os
import subprocess
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import body_report, building, hud_scripts, ladders as L, producer, script_state, sim   # noqa: E402
from ds.world.trade import Refused                               # noqa: E402
from tests.test_everything import switches                      # noqa: E402
from tests.test_move_player import entries_of, up               # noqa: E402
from tests.test_rejoin import view_call                         # noqa: E402
from tests.test_trade_play import Started                       # noqa: E402

W, S, CROUCH, SPACE, F = 72, 73, 19, 20, 25
QUIET = {"ALTA_SPAWNS": "", "ALTA_WILDLIFE": "0", "ALTA_LOOT": "0", "ALTA_BEACH": "0", "ALTA_STICKS": "0", "ALTA_ZONES": "0",
         "ALTA_TOWNSFOLK": "0", "ALTA_TIMBER": "0", "ALTA_TOWN_CHESTS": "0", "ALTA_MOUNTS": "0", "ALTA_JOIN_FADE": "0"}
MINE = ("ALTA_LADDER", "ALTA_LADDER_SLIDE", "ALTA_LADDER_SPEED", "ALTA_LADDER_BIT", "ALTA_LADDER_SCRIPT", "ALTA_LADDER_ANIM",
        "ALTA_LADDER_BUILD", "ALTA_LADDER_TURN")
OWNER = {"ALTA_LADDER_BIT": "1", "ALTA_LADDER_SPEED": "1", "ALTA_LADDER": "1", "ALTA_LADDER_SCRIPT": "1", "ALTA_LADDER_ANIM": "1"}
#        what run_everything.bat sets since 25 December (SEEN in hidden direct runs 043922, 044153, 045503; note 5)


def base() -> dict:
    """The owner's start with every ladder switch taken out: the server as it is without this feature. Since 25 December
    run_everything.bat sets five of them (OWNER), so "off" is no longer the start file as it stands."""
    return {name: value for name, value in switches().items() if name not in MINE}


def started(**extra):
    building._data = None                                # it is read once for each run of the server
    producer.ANNOUNCED.clear()
    usual = base()
    assert not [name for name in usual if name.startswith("ALTA_LADDER")], "a ladder switch this file does not know (MINE)"
    return Started(**{**usual, **QUIET, **extra})


class Body:
    """The stand-in game's body. Each step is one report (a quarter second) with these keys held, as the game sends it:
    the first-person eye, 100 lower while crouch is held (SEEN, body_report.py)."""

    def __init__(self, g):
        self.g, self.s = g, g.server
        self.s.body_tracker.heights = self.s.world.heights = body_report.HeightMap(os.path.join(tempfile.mkdtemp(), "h.json"))
        self.at = list(self.s.world.player.position)
        self.hurts, door = [], self.s.health.door         # every hurt that goes through the world's door, with its kind
        assert door is not None, "falls go through world.hurt"

        def through(amount, why, kind, now=None):
            self.hurts.append({"amount": amount, "why": why, "kind": kind})
            return door(amount, why, kind, now)
        self.s.health.door = through
        self.stand(1.0)
        self.ground = self.at[2]

    def step(self, *keys, dx=0.0, dz=0.0):
        self.at[0] += dx
        self.at[2] += dz
        eye = up(self.at)
        self.g.play(*keys, seconds=1 / 30)               # the key is there before the eye moves, as in the game
        self.g.game.call(*view_call(eye[0], eye[1], eye[2] - (2 * body_report.CROUCH_DROP if CROUCH in keys else 0.0)))
        self.g.play(*keys, seconds=0.2)                  # seven frames in all: the game's reports are 0.23 to 0.33 s apart

    def stand(self, seconds, *keys):
        for _ in range(round(seconds * 4)):
            self.step(*keys)

    def climb(self, units, *keys, speed=225.0):
        n = max(1, round(abs(units) / (speed / 4)))
        for _ in range(n):
            self.step(*keys, dz=units / n)

    def fall(self, *keys):
        """A free fall down to the ground it started from, as health.FallWatch wants it. -> the health lost."""
        before, speed = self.s.health.current, 0.0
        while self.at[2] > self.ground:
            self.step(*keys, dz=-min(self.at[2] - self.ground, (speed + 0.125 * 1568) * 0.25))
            speed += 0.25 * 1568
        self.stand(1.0)
        return before - self.s.health.current

    @property
    def watch(self):
        return L._now

    def place(self):
        return tuple(round(v, 1) for v in self.s.world.player.position)


def sent_while(g, do):
    """The body's Movement entries that carry a place or a pose while `do` runs."""
    sent = entries_of(g.server.world)
    do()
    return [e for e in sent if e]


# --- off: nothing is there ----------------------------------------------------------------------------------------------------------
def test_off_nothing_is_there_and_today_a_hanging_body_is_told_a_place():
    values = hud_scripts.mover_var_values(hud_scripts.MOVER_SIM_MEMBERS)
    extra = "12:c,225:0800000000000000,9:0,365:0"
    with started() as g:
        s, b = g.server, Body(g)
        assert L._now is None and s.body_tracker.held is None
        assert L.climbing_scripts(extra) is extra and L.mover_values(values, 38) is values and L.word(s.body_anim, "Walk") == "Walk"
        assert L.seen(s.health, (1.0, 2.0, 3.0), 1234.0, 5.0) == 1234.0 and not L.holding(s) and L.began(s) is None
        assert L.KEY not in building.data()["placed"] and L.MESH_NUMBER not in producer.ANNOUNCED
        assert L.climbing_speed() == 0.0 and L.build() == ""
        try:
            s.trade.placing.row(L.KEY)
            raise AssertionError("a ladder can be put up without the switch")
        except Refused as ex:
            assert "cannot be put up" in str(ex)
        # What happens today (base) to a body on a ladder: after 2 s without moving it is told a place to stand at.
        b.stand(0.25, W), b.climb(450.0, W)
        told = sent_while(g, lambda: b.stand(3.0))
        assert told and s.body_tracker.resting_at(0.5) is not None, "today: a hanging body is taken for a standing one"
        assert not g.faults.lines, g.faults.lines
    print("off: no watch, no row, no number, the hooks give back what they got; today a hanging body is told a place: OK")


# --- the server's half: ALTA_LADDER=1 ---------------------------------------------------------------------------------------------
def test_up_hang_and_off_at_the_top():
    with started(ALTA_LADDER="1") as g:
        s, b = g.server, Body(g)
        foot = b.place()
        assert b.watch is not None and not b.watch.climbing and s.body_tracker.held is not None
        b.stand(0.25, W)                                 # W is held when the body reaches the ladder
        b.step(W, dz=56.0)
        assert not b.watch.climbing, "one step up is not yet a climb"
        b.step(W, dz=56.0)
        assert not b.watch.climbing, "nor are two: a jump has two steps up"
        told = sent_while(g, lambda: b.climb(336.0, W))  # the 4 m ladder, at the game's 225 units a second
        assert b.watch.climbing and math.dist(b.watch.began, foot) < 1.0, ("it began at the foot", b.watch.began, foot)
        assert not told, told
        told = sent_while(g, lambda: b.stand(4.0))       # hangs there: no key, no step
        assert b.watch.climbing and not told, ("a hanging body is told no place and no pose", told)
        assert s.body_tracker.resting_at(0.5) is None and s.body_tracker.to_send() is None
        for _ in range(3):                               # off at the top: a step ahead onto the floor up there
            b.step(W, dx=60.0, dz=10.0)
        assert not b.watch.climbing and b.watch.climbed == 1
        told = sent_while(g, lambda: b.stand(4.0))
        assert told and s.body_tracker.resting_at(0.5) is not None, "standing at the top it is told its place as always"
        assert s.health.current == s.health.maximum and not b.hurts
        assert not g.faults.lines, g.faults.lines
    print("up 4 m with W, hanging 4 s without a place or a pose told, off at the top, then as always: OK")


def test_down_a_slide_and_a_real_fall():
    with started(ALTA_LADDER="1", ALTA_LADDER_SLIDE="1") as g:
        s, b = g.server, Body(g)
        b.stand(0.25, W), b.climb(900.0, W)
        for _ in range(3):
            b.step(W, dx=60.0)
        top = b.place()
        b.stand(1.0)
        assert not b.watch.climbing
        # down with S, at the game's plain 75 units a second
        for _ in range(3):
            b.step(S, dx=-60.0)
        b.climb(-300.0, S, speed=75.0)
        assert b.watch.climbing and b.watch.climbed == 2 and math.dist(b.watch.began, (top[0] - 180.0, top[1], top[2])) < 1.0
        # the slide: crouch held, faster with every report up to the game's 900 a second, to the ground
        for down in (60.0, 158.0, 225.0, 157.0):
            b.step(CROUCH, dz=-down)
        assert abs(b.at[2] - b.ground) < 0.01
        b.stand(1.0)
        assert not b.watch.climbing and s.health.current == s.health.maximum and not b.hurts, (b.hurts, s.health.current)
        # a real fall still hurts: up again, Space (the game's leap), and down freely
        b.stand(0.25, W), b.climb(900.0, W)
        assert b.watch.climbing
        b.step(SPACE)
        lost = b.fall()
        assert not b.watch.climbing and lost > 0 and b.hurts and b.hurts[-1].get("kind") == "fall", (lost, b.hurts)
        assert not g.faults.lines, g.faults.lines
        s.health.restore()
        b.stand(0.25, W), b.climb(300.0, W)              # and a short drop off the ladder, without a key
        short = b.fall()
        assert not b.watch.climbing
    with started() as g:                                 # the same without the switch costs the same: nothing is forgiven
        b = Body(g)
        b.stand(0.25, W), b.climb(900.0, W)
        b.step(SPACE)
        assert abs(b.fall() - lost) < 0.01, (lost, b.hurts)
        g.server.health.restore()
        b.stand(0.25, W), b.climb(300.0, W)
        assert abs(b.fall() - short) < 0.01, (short, b.hurts)
    print(f"down with S, a slide of 6 m that does not hurt, a leap off 9 m that costs {lost:.0f} health as a fall, "
          "the same as without the switch: OK")


def test_the_slide_is_a_fall_without_the_switch():
    with started() as g:
        s, b = g.server, Body(g)
        b.stand(0.25, W), b.climb(600.0, W)
        b.stand(0.5)
        for down in (60.0, 158.0, 225.0, 157.0):
            b.step(CROUCH, dz=-down)
        b.stand(1.0)
        assert b.hurts and b.hurts[-1].get("kind") == "fall", "today the server takes the slide for a fall"
        today = [dict(h) for h in b.hurts]
    with started(ALTA_LADDER="1") as g:                  # ALTA_LADDER alone changes nothing in how a fall is counted
        s, b = g.server, Body(g)
        b.stand(0.25, W), b.climb(600.0, W)
        b.stand(0.5)
        assert b.watch.climbing
        for down in (60.0, 158.0, 225.0, 157.0):
            b.step(CROUCH, dz=-down)
        b.stand(1.0)
        assert b.hurts == today and not b.watch.climbing, (b.hurts, today)
    print(f"without ALTA_LADDER_SLIDE the same slide costs {today[-1].get('amount', 0):.0f} health, with ALTA_LADDER alone too: OK")


def test_what_is_no_climb():
    with started(ALTA_LADDER="1") as g:
        s, b = g.server, Body(g)
        b.step(W, SPACE)                                 # a jump: up and down again within a second
        for dz in (60.0, 30.0, -30.0, -60.0):
            b.step(W, dz=dz)
        assert not b.watch.climbing, "a jump"
        b.stand(1.0)
        for _ in range(6):                               # a steep path: 34 degrees
            b.step(W, dx=150.0, dz=100.0)
        assert not b.watch.climbing, "a slope"
        b.stand(1.0)
        for _ in range(4):                               # lifted without a key: the server's own /tp in steps, an elevator
            b.step(dz=56.0)
        assert not b.watch.climbing, "no key"
        b.step(dz=5000.0)                                # put somewhere else
        b.stand(0.5)
        assert not b.watch.climbing and b.watch.climbed == 0
        b.ground = b.at[2] - 5600.0 + 0.0
        lost = b.fall()                                  # and a fall from there hurts as always
        assert lost > 0 and b.hurts[-1].get("kind") == "fall"
        # riding, gliding and lying down go up and down by other rules
        from ds.world import glider
        s.health.restore()
        b.stand(1.0)
        assert not b.watch._busy()
        for name, busy, free in (("on a horse", lambda: setattr(s, "riding", SimpleNamespace(state="riding")),
                                  lambda: setattr(s, "riding", None)),
                                 ("under a glider", lambda: setattr(glider, "_now", SimpleNamespace(server=s, open=True)),
                                  lambda: setattr(glider, "_now", None))):
            busy()
            try:
                assert b.watch._busy(), name
                b.stand(0.25, W), b.climb(300.0, W)
                assert not b.watch.climbing, name
            finally:
                free()
            b.step(dz=-300.0)
            b.stand(0.5)
        b.stand(0.25, W), b.climb(300.0, W)
        assert b.watch.climbing, "and free again it is a climb"
        s.world.hurt(10_000.0, "the test", "command")
        assert s.health.down and b.watch._busy()
        b.step()
        assert not b.watch.climbing and not L.holding(s), "down: the body is told its place as always"
    print("a jump, a slope, a lift without a key, a move by the server, a ride, a glide, lying down: none is a climb, "
          "and a fall still hurts: OK")


# --- reports that come unevenly: health.py and the watch alone, fed as the server feeds them ------------------------------------
X0, Y0 = 21628.93, -438723.38                            # a place on the land near the start
EVEN, REAL, WIDE = "0.25 s apart", "as the game's come (97 in 100 are 0.23 to 0.27 s, the rest 0.17 to 0.44)", "0.23 to 0.33 s apart"


def _gap(rng, how):
    if how == REAL:
        return rng.uniform(0.23, 0.27) if rng.random() < 0.97 else rng.choice((0.17, 0.21, 0.22, 0.28, 0.29, 0.30, 0.44))
    return rng.uniform(0.23, 0.33) if how == WIDE else 0.25


def _times(rng, how, seconds):
    t, out = rng.uniform(0.0, 0.25), []
    while t < seconds:
        out.append(t)
        t += _gap(rng, how)
    return out


class Alone:
    """`with Alone(ALTA_LADDER="1") as play:` then play(rows) with rows of (seconds, height, keys): each report with the keys
    held just before it. -> what was lost, how many climbs the watch saw, whether it still holds, and at which rows it held."""

    def __init__(self, **env):
        self.env = env

    def __enter__(self):
        self.kept, self.now = dict(os.environ), L._now
        for name in [n for n in os.environ if n.startswith("ALTA_")]:
            del os.environ[name]
        os.environ.update(self.env)
        return self.play

    def __exit__(self, *_):
        L._now = self.now
        os.environ.clear()
        os.environ.update(self.kept)

    def play(self, rows):
        from ds.world import health
        h = health.PlayerHealth()
        L._now = L.Ladders(SimpleNamespace(health=h, riding=None, gameplay=None, body_anim=None)) if L.enabled() else None
        held = []
        for t, z, keys in rows:
            if L._now is not None:
                L._now.feed_input(keys, 127 if W in keys else -127 if S in keys else 0, 0)
            h.feed_location((X0, Y0, z), now=1000.0 + t)
            held.append(bool(L._now is not None and L._now.climbing))
        watch = L._now
        return SimpleNamespace(lost=round(health.MAX_HEALTH - h.current, 2), climbs=watch.climbed if watch else 0,
                               climbing=held[-1], held=held)


def _land():
    from ds.world import terrain
    land = terrain.land()
    assert land is not None and land.at(X0, Y0) is not None, "data/terrain_map.bin: these tests stand on the land's own height"
    return land.at(X0, Y0)


def _a_drop(rng, how, floor, height, keys=(), speed_up=0.0):
    """Stands, then flies freely (speed_up: a jump) and lands on `floor`, then stands."""
    from ds.world.health import GRAVITY as g
    t0, rows, landed = 1.5 + rng.uniform(0.0, 0.25), [], None
    for t in _times(rng, how, 60.0):
        z = floor + height if t < t0 else floor + height + speed_up * (t - t0) - 0.5 * g * (t - t0) ** 2
        if t >= t0 and z <= floor and landed is None and (t - t0) > 0.01:
            landed = t
        rows.append((t, floor if landed is not None else z, keys if t >= t0 - 0.3 and landed is None else ()))
        if landed is not None and t > landed + 2.0:
            break
    return rows


def _up_then(rng, how, foot, height, then, keys=(), hang=1.0):
    """Up a ladder with W at the game's 225 a second, hangs, and then: "fall" freely to the foot with `keys` held, "S" climbs
    down, "slide" with crouch (faster by 900 a second each second up to the game's 900: OURS, how a slide speeds up is UNKNOWN)."""
    from ds.world.health import GRAVITY as g
    t_up, rows, z, v, last = height / 225.0, [], foot + height, 0.0, None
    for t in _times(rng, how, 120.0):
        if t < 1.0:
            rows.append((t, foot, (W,) if t > 0.7 else ()))
        elif t < 1.0 + t_up:
            rows.append((t, foot + 225.0 * (t - 1.0), (W,)))
        elif t < 1.0 + t_up + hang:
            rows.append((t, foot + height, ()))
            last = t
        else:
            dt, last = t - (last if last is not None else t), t
            if then == "fall":
                z = max(foot, foot + height - 0.5 * g * (t - 1.0 - t_up - hang) ** 2)
            elif then == "S":
                z = max(foot, z - 225.0 * dt)
            else:
                v = min(900.0, v + 900.0 * dt)
                z = max(foot, z - v * dt)
            rows.append((t, z, keys if then == "fall" else (S,) if then == "S" else (CROUCH,)))
            if z <= foot:
                break
    end = rows[-1][0]
    return rows + [(end + 0.25 * n, foot, ()) for n in range(1, 9)]


def test_a_fall_costs_the_same_however_the_reports_come():
    """The checker's fault: one report that came 0.04 s early made a plain fall a "climb down" and took its damage away.
    ALTA_LADDER alone never changes what a fall costs, with or without a ladder, with any key held."""
    import random
    land, tried, hurt = _land(), 0, 0
    for floor in (land, land + 400.0, land - 900.0):     # on the land, on a roof, in a mine
        for how in (EVEN, REAL, WIDE):
            rng, falls = random.Random(51), []
            for _ in range(60):
                falls.append(_a_drop(rng, how, floor, rng.uniform(300.0, 3000.0), rng.choice(((), (W,), (CROUCH,), (S,), (W, CROUCH)))))
                falls.append(_up_then(rng, how, floor, rng.uniform(500.0, 1200.0), "fall", rng.choice(((), (SPACE,), (W,)))))
            with Alone() as play:
                before = [play(rows) for rows in falls]
            for env in ({"ALTA_LADDER": "1"}, {"ALTA_LADDER": "1", "ALTA_LADDER_SLIDE": "1"}):
                with Alone(**env) as play:
                    for n, rows in enumerate(falls):
                        now = play(rows)
                        assert now.lost == before[n].lost, (env, how, floor - land, n, before[n].lost, now.lost)
                        assert not now.climbing and now.climbs == n % 2, (env, how, n, "a plain fall is no climb; a way up is one")
            tried, hurt = tried + len(falls), hurt + sum(b.lost > 0 for b in before)
    # one report alone that comes early or late (the checker's own case: 6 m, the second report of the fall 0.21 s after the first)
    from ds.world.health import GRAVITY as g
    for height in (600.0, 1200.0, 2000.0):
        for odd in (0.17, 0.21, 0.22, 0.28, 0.30, 0.44):
            for at in range(5):
                for phase in (0.02, 0.12, 0.22):
                    rows, t = [(0.25 * n, land + height, ()) for n in range(8)], 2.0
                    for gap in [0.25 if n != at else odd for n in range(7)] + [0.25] * 12:
                        rows.append((t, max(land, land + height - 0.5 * g * max(t - 1.75 - phase, 0.0) ** 2), ()))
                        t += gap
                    for keys in ((), (CROUCH,)):
                        rows = [(t, z, keys) for t, z, _k in rows]
                        with Alone() as play:
                            off = play(rows)
                        with Alone(ALTA_LADDER="1", ALTA_LADDER_SLIDE="1") as play:
                            on = play(rows)
                        assert on.lost == off.lost and on.climbs == 0, (height, odd, at, phase, keys, off.lost, on.lost)
                        tried += 1
    assert hurt > tried // 4, "the falls in this test do hurt"
    print(f"{tried} falls, off a ladder and without one, reports {EVEN}, {REAL} and {WIDE}: ALTA_LADDER takes no health "
          "off any of them and adds none: OK")


def test_no_jump_and_no_fall_is_a_climb():
    """The checker's fault: a jump on a floor above the land was called a climb and the body stayed "on a ladder"."""
    import random
    land, tried = _land(), 0
    with Alone(ALTA_LADDER="1") as play:
        for floor in (land, land + 400.0, land - 900.0):
            for how in (EVEN, REAL, WIDE):
                rng = random.Random(52)
                for n in range(150):
                    keys = ((SPACE,), (SPACE, W), (W,), (S,), (W, CROUCH))[n % 5]      # a jump; and thrown up with a walking key held
                    done = play(_a_drop(rng, how, floor, 0.0, keys, speed_up=rng.uniform(420.0, 700.0)))
                    assert done.climbs == 0 and not done.climbing and done.lost == 0, (floor - land, how, n, keys, done.climbs)
                    done = play(_a_drop(rng, how, floor, rng.uniform(100.0, 2500.0), keys[-1:]))
                    assert done.climbs == 0 and not done.climbing, (floor - land, how, n, keys, done.climbs)
                    tried += 2
    print(f"{tried} jumps and drops with W, S, crouch or Space held, on the land, on a roof and in a mine: none is a climb: OK")


def test_a_ladder_under_the_land_and_on_a_floor():
    """The checker's faults: under the land's own height a hanging body was "on the ground" at once; and a way down a ladder
    there was never seen. The land's data knows no mine, cellar or cave (terrain.py)."""
    import random
    land, tried = _land(), 0
    with Alone(ALTA_LADDER="1") as play:
        for foot in (land, land - 900.0, land + 500.0, land - 3500.0):
            for how in (EVEN, REAL, WIDE):
                rng = random.Random(53)
                for n in range(60):
                    height = rng.uniform(300.0, 1200.0)
                    rows = _up_then(rng, how, foot, height, ("S", "slide")[n % 2], hang=2.0)
                    done = play(rows)
                    hangs = [held for (t, z, keys), held in zip(rows, done.held) if z == foot + height and not keys]
                    assert done.climbs >= 1 and all(hangs[1:]), (foot - land, how, n, height, "held all the time it hangs")
                    assert not done.climbing, (foot - land, how, n, "back at the foot it stands")
                    tried += 1
    print(f"{tried} ways up a ladder, hanging 2 s and down again with S or a slide, the foot on the land, 9 and 35 m under it "
          "and 5 m over it: held while it hangs, standing at the foot: OK")
    # and with the whole server: 35 m under the land's height nothing is told to the hanging body
    with started(ALTA_LADDER="1") as g:
        s, b = g.server, Body(g)
        b.step(dz=-3500.0)
        b.stand(1.0)
        b.stand(0.25, W), b.climb(450.0, W)
        told = sent_while(g, lambda: b.stand(3.0))
        assert b.watch.climbing and not told and s.body_tracker.resting_at(0.5) is None, ("under the land", told)
        b.climb(-450.0, S)
        told = sent_while(g, lambda: b.stand(4.0))
        assert not b.watch.climbing and told and s.body_tracker.resting_at(0.5) is not None, "at the foot it is told its place again"
        assert not b.hurts and not g.faults.lines, (b.hurts, g.faults.lines)
    # a jump on a floor high above the land: no climb, and the body is told its place as always
    with started(ALTA_LADDER="1") as g:
        s, b = g.server, Body(g)
        b.step(dz=3500.0)
        b.stand(3.0)
        b.step(W, SPACE)
        for dz in (60.0, 30.0, -30.0, -60.0):
            b.step(W, dz=dz)
        b.stand(6.0)
        assert not b.watch.climbing and b.watch.climbed == 0 and s.body_tracker.resting_at(0.5) is not None
    print("with the whole server: hanging 35 m under the land nothing is told; a jump on a floor above the land is no climb: OK")


def test_down_a_ladder_to_a_floor_the_server_does_not_know():
    """A way down that began at the top has no foot the server knows. On the land its own height ends it. Elsewhere: S or
    crouch held all the time and the body goes no further (it stands), or it walks off."""
    with started(ALTA_LADDER="1") as g:
        s, b = g.server, Body(g)
        b.step(dz=3500.0)                                # an upper floor, far above the land
        b.stand(1.0)
        for _ in range(3):
            b.step(S, dx=-60.0)
        b.step(S, dz=-20.0)
        b.climb(-560.0, S)
        assert b.watch.climbing and b.watch.climbed == 1, "three steady steps down with S are a climb"
        told = sent_while(g, lambda: b.stand(3.0))       # lets go of S half way and hangs
        assert b.watch.climbing and not told, "hanging half way down it is held"
        b.climb(-340.0, S)
        b.step(S)                                        # the floor below: S is still held and it goes no further
        assert b.watch.climbing, "one report alone may be a late one"
        b.step()
        assert not b.watch.climbing, "S was held all the time and the way down stopped: it stands"
        told = sent_while(g, lambda: b.stand(4.0))
        assert told and s.body_tracker.resting_at(0.5) is not None, "standing down there it is told its place as always"
        # up again, and off by walking: that ends it wherever it is
        b.stand(0.25, W), b.climb(300.0, W)
        assert b.watch.climbing and b.watch.climbed == 2
        b.step(W, dx=60.0)
        assert not b.watch.climbing
        assert not b.hurts and not g.faults.lines, (b.hurts, g.faults.lines)
    print("down with S from an upper floor: held while it hangs, standing when S is held and it goes no further: OK")


# --- the sent forms ---------------------------------------------------------------------------------------------------------------
def _mover(mode=2):
    shape = script_state.state_for(sim.asset_of(L.MOVER), mode)
    return dict(shape, branch_value=0xc, var_values=hud_scripts.mover_var_values(shape["var_members"]))


def _bits(rows):
    return producer.encode_ds_payload(rows, producer.DS_SYNC_SIMULATED).num_bits


def test_the_sent_forms_and_what_they_cost():
    heard, real = [], producer.encode_ds_data

    def spy(instances, *a, **k):
        heard.append(list(instances))
        return real(instances, *a, **k)
    costs = {}
    with started(ALTA_LADDER_SPEED="1") as g:
        assert L.climbing_speed() == 75.0
        sim_values = L.mover_values(hud_scripts.mover_var_values(38), 38)
        assert sim_values[L.CLIMBING_MAX_SPEED] == 75.0 and hud_scripts.MOVER_SIM["StandingMaxSpeed"] in sim_values
        assert L.mover_values(hud_scripts.mover_var_values(25), 25)[6] == 75.0, "the Viewed layout's own member number"
        assert L.mover_values({}, 38) == {}, "ALTA_WALK_SPEED=0 sends no speed at all"
        base = _mover()
        costs["speed"] = _bits([(2, L.MOVER, dict(base, var_values=sim_values))]) - _bits([(2, L.MOVER, base)])
    with started(ALTA_LADDER_SPEED="225") as g:
        assert L.climbing_speed() == 225.0
    with started(ALTA_LADDER_SPEED="5000") as g:
        assert L.climbing_speed() == L.SLIDE_SPEED, "never faster than the game's fastest way on a ladder"
    with started(ALTA_LADDER_BIT="1") as g:              # SEEN, run 045711: the bit without the speed holds the body fast on the ladder
        assert L.climbing_scripts("12:c,9:0") == "12:c,9:0", "never the bit alone"
        assert [x for x in g.faults.lines if "ALTA_LADDER_BIT is not sent" in x], "and the log says so"
    with started(ALTA_LADDER_BIT="1", ALTA_LADDER_SPEED="1", ALTA_WALK_SPEED="0") as g:
        assert L.climbing_scripts("12:c,9:0") == "12:c,9:0", "ALTA_WALK_SPEED=0 sends the mover no speed at all: no bit either"
    with started(ALTA_LADDER_BIT="1", ALTA_LADDER_SPEED="1") as g:
        assert L.climbing_scripts("12:c,225:0800000000000000,9:0") == "12:40000c,225:0800000000000000,9:0"
        base = _mover()
        assert base["branch_bits"] > 22
        costs["bit"] = _bits([(2, L.MOVER, dict(base, branch_value=0x40000c))]) - _bits([(2, L.MOVER, base)])
    with started(ALTA_LADDER_SCRIPT="1") as g:
        assert L._fits() and L.climbing_scripts("12:c,9:0") == "12:c,9:0,259:0" and L.climbing_scripts("12:c,259:0") == "12:c,259:0"
        shape = script_state.state_for(sim.asset_of(L.CLIMBING), 2)
        costs["script"] = _bits([(2, L.MOVER, _mover()), (3, L.CLIMBING, dict(shape, branch_value=0))]) - _bits([(2, L.MOVER, _mover())])
    # and the whole server writes them, each alone and all at once
    producer.encode_ds_data = spy
    try:
        for extra in ({"ALTA_LADDER_SPEED": "1"}, {"ALTA_LADDER_BIT": "1"}, {"ALTA_LADDER_SCRIPT": "1"},
                      {"ALTA_LADDER_SPEED": "225", "ALTA_LADDER_BIT": "1", "ALTA_LADDER_SCRIPT": "1", "ALTA_LADDER": "1"}):
            heard.clear()
            with started(**extra) as g:
                g.play(seconds=1.0)
                body = next(rows for rows in heard if any(net == L.MOVER for _n, net, _s in rows))
                mover = next(st for _n, net, st in body if net == L.MOVER)
                part = [st for _n, net, st in body if net == L.CLIMBING]
                assert mover["var_values"].get(12) == (L.climbing_speed() or None), (extra, mover["var_values"])
                both = "ALTA_LADDER_BIT" in extra and "ALTA_LADDER_SPEED" in extra
                assert mover["branch_value"] == (0x40000c if both else 0xc), hex(mover["branch_value"])
                assert len(part) == ("ALTA_LADDER_SCRIPT" in extra), extra
                assert not part or (part[0]["branch_value"] == 0 and not part[0].get("var_values")), part
                assert [net for _n, net, _s in body][:7] == [976, 12, 225, 279, 34, 9, 365], "the others keep their numbers"
                assert not g.faults.lines, (extra, g.faults.lines)
    finally:
        producer.encode_ds_data = real
    assert costs["script"] > 0 and costs["speed"] > 0, costs
    print(f"the speed (+{costs['speed']} bits), the bit ({costs['bit']:+d} bits), the climbing part (+{costs['script']} bits), "
          "each alone and all at once in the whole server: OK")


def test_the_word_climb():
    with started(ALTA_LADDER="1", ALTA_LADDER_ANIM="1") as g:
        s, b = g.server, Body(g)
        anim = s.body_anim
        assert anim is not None and anim.named_values()["Character_State"] == "Locomotion"
        shown = anim.version
        b.stand(0.25, W), b.climb(300.0, W)
        words = anim.named_values()
        assert anim.version > shown, "the body's data goes out again with the new word"
        assert (anim.movement, words["BaseMovementState"], words["Character_State"], words["MovementState"]) == ("Climb",) * 4, words
        assert not anim.still, "no standing pose for a body on a ladder"
        b.stand(1.0)
        assert anim.movement == "Climb", "hanging is climbing too"
        for _ in range(3):
            b.step(W, dx=60.0)
        b.stand(0.5)
        assert anim.movement == "Stand" and anim.named_values()["Character_State"] == "Locomotion"
        assert not g.faults.lines, g.faults.lines
    with started(ALTA_LADDER="1") as g:                  # without its own switch the word stays
        s, b = g.server, Body(g)
        b.stand(0.25, W), b.climb(300.0, W)
        assert b.watch.climbing and s.body_anim.movement != "Climb"
    print("the animation's words are Climb while the body is on a ladder, and the server writes them: OK")


# --- a ladder of one's own --------------------------------------------------------------------------------------------------------
def _flat(g):
    s = g.server
    s.trade.placing.land = SimpleNamespace(at=lambda x, y, z=s.world.player.position[2]: z, slope=lambda x, y: 0.0)


def test_a_ladder_is_put_up_leans_and_comes_down():
    with started(ALTA_LADDER_BUILD="1") as g:
        s = g.server
        _flat(g)
        placing = s.trade.placing
        assert producer.ANNOUNCED[L.MESH_NUMBER] == producer.ds_asset_id(L.MESH) and sim.asset_of(L.MESH_NUMBER) is not None
        assert sim.netid_for_index(L.MESH_NUMBER) is None, "the game's own list has no such number"
        g.say("/clearinventory")
        said = g.say("/place ladder")
        assert "no Ladder" in said or "Not done" in said, said       # the refusal: there is none in the backpack
        assert not placing.up
        assert not g.say("/give ladder 2", 1.0).startswith("Not done")
        s.commands.look(0.0, 30.0)
        s.trade.yaw = s.commands.yaw
        room = s.world.used_bits()
        said = g.say("/place ladder", 1.0)
        assert said.startswith("Ladder is up"), (said, g.faults.lines)
        (number,) = placing.up
        thing = s.world.things[number]
        pitch, yaw, roll = thing.entity.rotation
        assert (pitch, roll) == (0.0, L.LEAN) and abs((yaw - (30.0 + 90.0)) % 360.0) < 0.2, thing.entity.rotation
        x, y, _z = s.world.player.position
        assert abs(math.dist((x, y), thing.place[:2]) - 300.0) < 1.0, "READ: ForwardDistance 300"
        # its top leans away from the player: the local -Y of a roll of -20 looks along the view
        left = math.radians(yaw - 90.0)
        view = math.radians(30.0)
        assert math.cos(left) * math.cos(view) + math.sin(left) * math.sin(view) > 0.99
        cost = s.world.used_bits() - room
        assert g.bag().get("ladder") == 1 and cost == thing.bits > 0
        g.play(seconds=1.0)                              # the whole server writes it
        row = placing.row(L.KEY)
        from ds.world import placing as placing_
        assert not placing_.picture(row)[1] & placing_.SOLID, "not solid without =solid"
        # P takes it down again: it is taken apart, as in the game (READ: 2 to 3 timber)
        assert placing.near() == number
        placing.take(number)
        g.play(seconds=1.0)
        assert number not in s.world.things and g.bag().get("ladder") == 1 and g.bag().get("timber_base") in (2, 3), g.bag()
        assert not [x for x in g.faults.lines if "LADDER" in x or "TRADE" in x or "failed" in x or "refused" in x], g.faults.lines
    announce = producer.BitWriter()
    producer.write_announced(announce, {L.MESH_NUMBER: producer.ds_asset_id(L.MESH)})
    with started(ALTA_LADDER_BUILD="solid") as g:
        _flat(g)
        assert placing_.picture(g.server.trade.placing.row(L.KEY))[1] & placing_.SOLID
        g.say("/give ladder 1", 1.0)
        assert g.say("/place ladder", 1.0).startswith("Ladder is up"), g.faults.lines
        assert not [x for x in g.faults.lines if "failed" in x or "refused" in x], g.faults.lines
    with started(ALTA_LADDER_BUILD="1", ALTA_LADDER_TURN="90") as g:
        s = g.server
        _flat(g)
        g.say("/give ladder 1", 1.0)
        s.commands.look(0.0, 30.0)
        s.trade.yaw = s.commands.yaw
        g.say("/place ladder", 1.0)
        (number,) = s.trade.placing.up
        assert abs((s.world.things[number].entity.rotation[1] - 300.0) % 360.0) < 0.2, "the other way round"
    assert L.MESH.endswith("SM_Generic_Ladder_12m_A.SM_Generic_Ladder_12m_A"), "READ: the mesh of the game's own Ladder"
    print(f"/place ladder: refused without one, up 3 m ahead leaning 20 degrees away ({cost} bits a message, "
          f"the number {announce.num_bits - 1} bits in every message), solid by its own word, taken apart again: OK")


def test_out_of_the_backpack_by_the_right_click():
    from ds.world import build_place, item_moves
    with started(ALTA_LADDER_BUILD="1", ALTA_BUILD_MENU="0") as g:
        s = g.server
        _flat(g)
        g.say("/clearinventory")
        g.say("/give ladder 1", 1.0)
        slot, (entity, key, _n) = next((n, v) for n, v in s.world.bag.slots.items() if v[1] == L.KEY)
        assert item_moves.right_click(key) == "place", "the game's own Ladder is a thing to put up (ITF_IPlaceable)"
        assert s.item_moves.on_place(key, entity, slot) is True
        g.play(seconds=1.0)
        (number,) = s.trade.placing.up
        assert s.world.things[number].entity.rotation[2] == L.LEAN and "ladder" not in g.bag()
        assert not [x for x in g.faults.lines if "failed" in x or "refused" in x], g.faults.lines
    with started(ALTA_LADDER_BUILD="1") as g:            # the owner's start: the build menu shows it first, F puts it up
        s = g.server
        _flat(g)
        g.say("/clearinventory")
        g.say("/give ladder 2", 1.0)
        menu = s.trade.placing.building.menu
        assert menu is not None and menu.can_show(L.KEY)
        slot, (entity, key, _n) = next((n, v) for n, v in s.world.bag.slots.items() if v[1] == L.KEY)
        assert s.item_moves.on_place(key, entity, slot) is False, "shown first: the backpack has not changed yet"
        g.play(seconds=0.6)
        assert menu.shown is not None and g.bag() == {"ladder": 2}, "shown first, nothing taken yet"
        menu.pitch, menu.yaw = -math.degrees(math.atan2(build_place.EYE, 250.0)), 40.0
        menu.shown.moved = -math.inf
        menu._look()
        shown = menu.shown.spot.yaw
        g.play(F, seconds=0.13)
        g.play(seconds=0.5)
        (number,) = s.trade.placing.up
        pitch, yaw, roll = s.world.things[number].entity.rotation
        assert (pitch, roll) == (0.0, L.LEAN) and abs((yaw - shown - 270.0) % 360.0) < 0.2, (shown, yaw)
        assert g.bag() == {"ladder": 1}
        assert not [x for x in g.faults.lines if "failed" in x or "refused" in x], g.faults.lines
    print("a right click on the Ladder in the backpack puts it up, also by the build menu's ghost and F: OK")


# --- saved, loaded, and a new join ------------------------------------------------------------------------------------------------
def test_saved_loaded_and_joined_again():
    from tests.test_world_start import Clock, One
    kept = dict(os.environ)
    env = {**base(), **QUIET, "ALTA_LADDER": "1", "ALTA_LADDER_BUILD": "1", "ALTA_SAVE_WORLD": "1", "ALTA_BUILD_MENU": "0"}
    env.pop("ALTA_SAVE", None)
    try:
        with Clock() as clock:
            building._data = None
            v = One("ladders", clock, **env).join()
            s = v.s
            s.trade.placing.land = SimpleNamespace(at=lambda x, y, z=s.world.player.position[2]: z, slope=lambda x, y: 0.0)
            s.giver.give(L.KEY, 2.0)
            v.play(None, 1.0)
            s.commands.look(0.0, 0.0)
            s.trade.yaw = s.commands.yaw
            assert s._command("/place ladder").startswith("Ladder is up")
            v.play(None, 1.0)
            (number,) = s.trade.placing.up
            stood = (s.world.things[number].place, s.world.things[number].entity.rotation)
            assert stood[1] == (0.0, 90.0, L.LEAN), stood
            # up the ladder, and the game is closed while the body hangs there
            foot = tuple(s.world.player.position)
            v.play(foot, 1.0)
            v.play(foot, 0.25, W)
            for n in range(1, 6):
                v.play((foot[0], foot[1], foot[2] + 56.0 * n), 0.25, W)
            assert L._now.climbing and math.dist(L._now.began, foot) < 1.0
            assert math.dist(s.keeper._where(), foot) < 1.0, "the place that is saved is where the climb began"
            v.play(None, 3.0)
            assert L._now.climbing and math.dist(s.keeper._where(), foot) < 1.0, "also after hanging for a while"
            v.leave()
            v.join(None)                                 # again, into the world that was kept
            v.play(None, 2.0)
            s = v.s
            assert L._now is not None and not L._now.climbing and L._now.server is s
            assert abs(s.world.player.position[2] - foot[2]) < 30.0, ("not in the air", s.world.player.position, foot)
            (number,) = s.trade.placing.up
            assert (s.world.things[number].place, s.world.things[number].entity.rotation) == stood
            assert sum(n for _e, k, n in s.world.bag.slots.values() if k == L.KEY) == 1
            v.leave()
            building._data = None                        # the server is started anew
            v = One("ladders", clock, **env).join(None)
            v.play(None, 2.0)
            s = v.s
            (number,) = s.trade.placing.up
            now = (s.world.things[number].place, s.world.things[number].entity.rotation)
            assert math.dist(now[0], stood[0]) < 1.0 and now[1] == stood[1], (now, stood)
            assert abs(s.world.player.position[2] - foot[2]) < 30.0 and math.dist(s.world.player.position[:2], foot[:2]) < 60.0
            assert sum(n for _e, k, n in s.world.bag.slots.values() if k == L.KEY) == 1
            assert producer.ANNOUNCED.get(L.MESH_NUMBER) == producer.ds_asset_id(L.MESH)
            v.leave()
    finally:
        os.environ.clear()
        os.environ.update(kept)
    print("a ladder and a body on it: saved at the foot, back in the kept world, and after a restart the ladder leans as before: OK")


class Wire:
    """What really goes into the messages, read back: each ladder's place, turn and collision, the announced number that came with it,
    and the bit and the speed of every mover."""

    def __enter__(self):
        self.server, self.ladders, self.movers = None, [], []
        self.real = producer.WorldStateProducer.build_body, producer.encode_ds_data
        body, data = self.real

        def build_body(*a, **k):
            entities = k["entities"] if "entities" in k else a[5]
            for ent in entities:
                if ent.entity_id in self.numbers() and not ent.leaving:
                    self.ladders.append((dict(producer.ANNOUNCED), self.entry(ent, k.get("frame_last", 0))))
            return body(*a, **k)

        def encode(instances, *a, **k):
            for _n, net, state in ((i["id"], i["script"], i["state"]) if isinstance(i, dict) else i for i in instances):
                if net == L.MOVER:
                    self.movers.append((state.get("branch_value", 0), dict(state.get("var_values") or {})))
            return data(instances, *a, **k)
        producer.WorldStateProducer.build_body, producer.encode_ds_data = staticmethod(build_body), encode
        return self

    def __exit__(self, *_):
        producer.WorldStateProducer.build_body, producer.encode_ds_data = staticmethod(self.real[0]), self.real[1]

    def numbers(self):
        placing = getattr(getattr(self.server, "trade", None), "placing", None)
        return [n for n, key in placing.up.items() if key == L.KEY] if placing is not None else []

    @staticmethod
    def entry(ent, frame):
        from ds.unreal.bitio import BitReader
        w = producer.encode_bucket_payload(ent, producer.MOVEMENT_BUCKET, frame)
        r = BitReader(w.to_bytes(), w.num_bits)
        assert r.read_bit()
        producer.read_packed_u32(r)
        size = r.read_bits(8 * (r.read_bit() + 1))
        return producer.read_movement_entry([r.read_bit() for _ in range(size)])


def test_a_solid_ladder_in_the_save_with_the_start_file():
    """The join that was never run (note 5): ALTA_LADDER_BUILD=solid beside every line of the start file, a ladder put up through the
    build menu, saved; the game leaves and joins again; the server is started anew, with its world made before anybody is there."""
    import logging
    from ds.world import build_place, loot, placing as placing_
    level = logging.getLogger().level                    # test_world_start silences the log for good: then no other test here saw a fault
    from tests.test_world_start import Clock, One
    logging.getLogger().setLevel(level)
    kept = dict(os.environ)
    env = {**switches(), **QUIET, "ALTA_LADDER_BUILD": "solid", "ALTA_SAVE_WORLD": "1"}
    env.pop("ALTA_SAVE", None)
    pictures, spawn = [], loot._spawn

    def noted(recipe, part, place, yaw):
        if getattr(getattr(part[2].get(loot.PLACED_MESH), "values", {}).get(0), "netid", None) == L.MESH_NUMBER:
            pictures.append(part[1])
        return spawn(recipe, part, place, yaw)

    def right(wire, stood, what):
        assert wire.ladders, what + ": the ladder was sent"
        for announced, entry in wire.ladders:
            assert announced.get(L.MESH_NUMBER) == producer.ds_asset_id(L.MESH), what + ": the number is told in the same message"
            turned = next(value for name, value in entry.items() if "Rotat" in name)
            assert all(abs(a - b) < 0.1 for a, b in zip(turned, stood[1])), (what, entry, stood)
        assert wire.movers, what
        for bits, values in wire.movers:
            assert bits & L.NOT_DISABLED and values.get(L.CLIMBING_MAX_SPEED) == 225.0, (what, hex(bits), values)
        wire.ladders.clear(), wire.movers.clear()

    loot._spawn = noted
    try:
        with Clock() as clock, Wire() as wire:
            building._data = None
            v = One("solid_ladder", clock, **env).join()
            s = wire.server = v.s
            s.trade.placing.land = SimpleNamespace(at=lambda x, y, z=s.world.player.position[2]: z, slope=lambda x, y: 0.0)
            s.giver.give(L.KEY, 1.0)
            v.play(None, 1.0)
            slot, (entity, key, _n) = next((n, x) for n, x in s.world.bag.slots.items() if x[1] == L.KEY)
            menu = s.trade.placing.building.menu
            s.item_moves.on_place(key, entity, slot)
            v.play(None, 0.6)
            assert menu.shown is not None and pictures and not any(b & placing_.SOLID for b in pictures), "what is only shown pushes nobody"
            pictures.clear()
            menu.pitch, menu.yaw = -math.degrees(math.atan2(build_place.EYE, 250.0)), 40.0
            menu.shown.moved = -math.inf
            menu._look()
            v.play(None, 0.13, F)
            v.play(None, 1.0)
            (number,) = s.trade.placing.up
            stood = (s.world.things[number].place, s.world.things[number].entity.rotation)
            assert stood[1][2] == L.LEAN and pictures and all(b & placing_.SOLID for b in pictures)
            right(wire, stood, "put up")
            v.leave()
            wire.server = None
            v.join(None)                                 # the same server: the world was kept
            wire.server = s = v.s
            v.play(None, 2.0)
            (number,) = s.trade.placing.up
            assert (s.world.things[number].place, s.world.things[number].entity.rotation) == stood and s.world_errors == 0
            right(wire, stood, "joined again")
            v.leave()
            assert [r["key"] for r in _camp(v.file)].count(L.KEY) == 1
            for early in (True, False):                  # ds/play.py starts the world before the first game; a test server does not
                building._data = None
                producer.ANNOUNCED.clear()
                pictures.clear()
                v = One("solid_ladder", clock, **env)
                wire.server = s = v.s
                if early:
                    assert s.start_world_early()
                v.join(None)
                v.play(None, 2.0)
                (number,) = s.trade.placing.up
                thing = s.world.things[number]
                assert math.dist(thing.place, stood[0]) < 1.0 and thing.entity.rotation == stood[1], (early, thing.entity.rotation, stood)
                assert pictures and all(b & placing_.SOLID for b in pictures) and s.world_errors == 0
                right(wire, stood, f"a new start, the world early: {early}")
                v.leave()
            building._data = None                        # the switch taken out again: no fault, no ladder, and it is not forgotten
            producer.ANNOUNCED.clear()
            v = One("solid_ladder", clock, **{**env, "ALTA_LADDER_BUILD": "0"}).join(None)
            v.play(None, 2.0)
            assert not v.s.trade.placing.up and v.s.world_errors == 0 and L.MESH_NUMBER not in producer.ANNOUNCED
            v.leave()
            assert [r for r in _camp(v.file) if r["key"] == L.KEY], "the row stays in the save"
    finally:
        loot._spawn = spawn
        building._data = None
        os.environ.clear()
        os.environ.update(kept)
    print("a solid ladder from the build menu: saved, joined again, a new start with and without an early world, the switch out: OK")


def _camp(file) -> list:
    """Every row of what was put up, wherever the file keeps it."""
    found = []

    def walk(x):
        if isinstance(x, dict):
            found.extend(x.get("camp") or [] if isinstance(x.get("camp"), list) else [])
            for value in x.values():
                walk(value)
        elif isinstance(x, list):
            for value in x:
                walk(value)
    walk(file)
    return found


# --- the switches off: the same bytes as before -------------------------------------------------------------------------------------
def _bare():
    """The server as it was before ladders.py: every hook the other files call gives back what it got."""
    L.joined = lambda server: None
    L.feed_input = lambda *a, **k: None
    L.seen = lambda health, location, speed, now: speed
    L.climbing_scripts = lambda extra: extra
    L.mover_values = lambda values, members: values
    L.word = lambda anim, movement: movement
    L.began = lambda server: None
    L.prepare = lambda data: None


def _a_visit(which: str) -> None:
    """`--bytes bare|off|on`: a join, a walk, a way up and down a ladder; one check number for each part."""
    from tests.test_window_registry import _fixed_dice
    _fixed_dice()
    if which == "bare":
        _bare()
    seen = [0]

    def told(g, word):
        sent = g.server.transport.sent
        check = hashlib.sha256()
        for data, _addr in sent[seen[0]:]:
            check.update(len(data).to_bytes(4, "little") + data)
        print(f"BYTES {word}: {len(sent) - seen[0]} datagrams, {sum(len(d) for d, _ in sent[seen[0]:])} bytes, {check.hexdigest()[:24]}")
        seen[0] = len(sent)
    with started(**({"ALTA_LADDER": "1"} if which == "on" else {})) as g:
        b = Body(g)
        g.play(seconds=2.0)
        told(g, "the join")
        for _ in range(8):
            b.step(W, dx=150.0)
        b.step(W, SPACE)
        for dz in (60.0, 30.0, -30.0, -60.0):
            b.step(W, dz=dz)
        b.stand(3.0)
        g.say("/place ladder", 0.5)
        told(g, "a walk")
        b.stand(0.25, W), b.climb(450.0, W)
        b.stand(3.0)
        b.climb(-450.0, S, speed=75.0)
        b.stand(3.0)
        told(g, "a climb")


def test_switch_off_sends_the_same_bytes():
    """With every ALTA_LADDER switch off the server sends, byte for byte, what it sends with ladders.py taken out of every hook
    (which is base: the other files only call the hooks). ALTA_LADDER=1 alone adds no byte either: until somebody climbs it
    sends the same, and on a ladder it only leaves out what would be told to a standing body."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_LADDER")}
    out = {}
    for which in ("bare", "off", "on"):
        done = subprocess.run([sys.executable, os.path.abspath(__file__), "--bytes", which], env=env, capture_output=True,
                              text=True, timeout=100)
        out[which] = [line for line in done.stdout.splitlines() if line.startswith("BYTES ")]
        assert len(out[which]) == 3, (which, done.stdout[-400:], done.stderr[-1200:])
    assert out["off"] == out["bare"], (out["off"], out["bare"])
    assert out["on"][:2] == out["bare"][:2], "ALTA_LADDER=1 itself sends nothing new"
    assert out["on"][2] != out["bare"][2], "on a ladder it leaves the standing place and pose out"
    print("off: " + "; ".join(line[6:] for line in out["off"]))
    print("the switches off send the same bytes as the server without ladders.py; ALTA_LADDER=1 adds none: OK")


if __name__ == "__main__":
    if "--bytes" in sys.argv:
        _a_visit(sys.argv[sys.argv.index("--bytes") + 1])
    else:
        from tests.support import run
        run(globals(), end="all passed")
