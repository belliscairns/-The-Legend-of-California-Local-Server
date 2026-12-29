"""Riding (ds/world/saddle.py, ALTA_RIDE), played in the whole server with the switches of run_everything.bat and a stand-in for the
game that walks as the game does: at the speed it was told, and says where it is 4 times a second.
Standalone: `python tests/test_saddle.py`."""
import hashlib
import math
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import footing, gameplay, producer as P, saddle, solid  # noqa: E402
from ds.world.terrain import land  # noqa: E402
from tests.test_clicks import frame_number, message, prod_of  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_rejoin import Game  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

Z, Y, SHIFT, JUMP = 26, 51, 18, 20
LATE = 0.19
ON = {"ALTA_RIDE": "1", "ALTA_SAVE": "", "ALTA_SPAWNS": "", "ALTA_ZONES": "0", "ALTA_WILDLIFE": "0"}


class Rider(Started):
    """`go` plays the game: the keys, the way he looks, his body, and what the game draws of the horse."""

    def __init__(self, **more):
        super().__init__(**{**switches(), **ON, **more})

    def __enter__(self):
        gameplay._last = None                            # what the test before left in this process
        gameplay._kept.clear()
        super().__enter__()
        s = self.server
        self.keys, self.view, self.pushed, self.wall = (0, 0), 0.0, 0.0, False
        self.body = list(self.flat())
        self.report_at, self.drawn, self.was, self.told, self.sent = 0.0, [], [], 425.0, []
        self.wire_keys()
        self.real_part = saddle.with_part

        def told(server, instances, body):
            out = self.real_part(server, instances, body)
            self.sent.append(out)
            return out
        saddle.with_part = told
        s.world.player_moved(tuple(self.body))
        self.go(0.5)
        return self

    def wire_keys(self):
        """The stand-in's messages hold only buttons: the rest of his hands is put in here."""
        tracker = self.server.input_tracker
        real = tracker.feed

        def feed(payload, bits):
            pkt, fresh, lines, err = real(payload, bits)
            for c in fresh:
                c["Input"].update(ThrottleX=self.keys[0], ThrottleY=self.keys[1], RotationYaw=int(self.view * 65536 / 360))
                c["RewindSeconds"] = LATE
            return pkt, fresh, lines, err
        tracker.feed = feed

    def __exit__(self, *what):
        saddle.with_part = self.real_part
        super().__exit__(*what)

    def flat(self):
        """The most level ground of the map: 22 units up and down within 30 metres."""
        return 44800.0, 176000.0, footing.fine(land(), 44800.0, 176000.0)

    def go(self, seconds, *buttons, keys=None, view=None):
        s = self.server
        self.keys = self.keys if keys is None else keys
        for _ in range(round(seconds * 30)):
            self.clock.now += 1 / 30
            if view is not None:
                self.view = view
            dt = 1 / 30
            speed = getattr(s.riding, "pace", None) or 425.0
            f, r = self.keys[0] / 127, self.keys[1] / 127
            n = max(1.0, math.hypot(f, r))
            a = math.radians(self.view)
            if not self.wall:
                self.body[0] += (f * math.cos(a) - r * math.sin(a)) / n * speed * dt
                self.body[1] += (f * math.sin(a) + r * math.cos(a)) / n * speed * dt
            if land() is not None:
                self.body[2] = footing.fine(land(), self.body[0], self.body[1])
            self.was.append((self.clock.now, *self.body))
            if self.clock.now >= self.report_at:
                self.report_at = self.clock.now + 0.27
                s.world.player_moved(tuple(self.body))
            self.game.say(*message(frame_number(s), buttons, []), channel=3, name="AltaNetwork", index=None, reliable=False)
            s.send_world_heartbeats()
            if self.horse is not None:
                self.drawn.append((self.clock.now + LATE, *self.horse.position, (self.horse.rotation or (0, 0, 0))[1]))

    @property
    def horse(self):
        thing = self.server.world.things.get(self.server.stable.number)
        return thing.entity if thing else None

    def off(self, since):
        """How far the drawn horse is from the rider, for each picture after this moment."""
        out = []
        for t, x, y, _z, _yaw in self.drawn:
            if t < since:
                continue
            at = next((w for w in self.was if w[0] >= t - 1e-6), None)
            if at is not None:
                out.append(math.dist((x, y), at[1:3]))
        return out

    def owns(self, kind="horse"):
        s = self.server
        s.stable.near_keeper, s.stable._night = (lambda: True), (lambda: False)
        s.panels.purse.amounts[771] = 5000.0
        assert "bought" in s.stable.buy(kind), s.stable.buy(kind)
        self.go(0.5)
        assert self.horse is not None

    def mounted(self, kind="horse"):
        self.owns(kind)
        self.go(0.14, Z)
        assert self.server.riding.state == "Mount", self.server.riding.state
        self.go(1.4)
        assert self.server.riding.state == "Ride"
        return self.server.riding

    def of_body(self, net):
        """The newest state of this script on the body, as it went out."""
        for told in reversed(self.sent):
            for row in told:
                if row[1] == net:
                    return row[2]


def test_the_whole_ride():
    with Rider() as g:
        r, s = g.mounted(), g.server
        horse = g.horse
        assert solid.HORSE_HAS_AN_OWNER & horse.mover.instances[horse.mover.at]["state"]["branch_value"] == 0, "nobody is pushed out"
        assert max(g.off(g.clock.now - 0.1)) < 5, "it stands under him"
        assert r.gait == "walk" and r.pace == 750 * 0.45 * star(r)
        g.go(4.0, keys=(127, 0))
        assert r.gait == "canter" and r.pace == 750 * star(r) == s.combat.speed
        assert g.of_body(12)["var_values"][22] == r.pace, "the game's own mover has the horse's speed"
        steady = g.off(g.clock.now - 1.5)
        assert len(steady) > 30 and max(steady) < 45, max(steady)
        assert horse.animal.at(prod_of(s, g.game).frame_index)[2] is horse.animal.gait["run"]
        g.go(1.0, SHIFT)
        assert r.gait == "gallop" and r.pace == 950 * star(r) and s.body_anim.wanted == 0
        g.go(1.2, view=60.0)                              # it turns with the view
        assert abs(saddle.wrap(horse.rotation[1] - 60)) < 3, horse.rotation
        g.go(0.6)
        assert r.gait == "canter"
        g.go(1.5, keys=(0, 0))
        assert r.gait == "walk" and r.pace == 750 * 0.45 * star(r) and max(g.off(g.clock.now - 0.3)) < 5
        g.go(2.0, view=-100.0)
        assert abs(saddle.wrap(horse.rotation[1] + 100)) < 3
        g.go(0.14, Z)
        assert r.state == "Dismount" and r.pace == 425
        g.go(1.5)
        far = math.dist(horse.position[:2], g.body[:2])
        assert r.state == "off" and 150 < far < 190 and s.combat.speed == 425, far
        assert abs(horse.position[2] - footing.fine(land(), *horse.position[:2])) < 25
        assert solid.HORSE_HAS_AN_OWNER & horse.mover.instances[horse.mover.at]["state"]["branch_value"], "one bumps into it again"
        assert "at" not in horse.animal.__dict__ and "movement" not in horse.animal.__dict__ and horse.animal.size == 1.0
        assert g.of_body(12)["var_values"][22] == 425
        still = horse.position
        g.go(1.0, keys=(127, 0))
        assert math.dist(still, horse.position) < 1, "it stays where he got off"
        assert not g.faults.lines, g.faults.lines
    print("get on, trot, canter, gallop, turn, stop, get off: OK")


def star(r):
    from ds.world import horses
    return horses.SPEED[r.stable.animal.stats.get("speed", 1) - 1]


def test_how_far_it_is_off_at_a_start_a_stop_and_a_turn():
    with Rider() as g:
        r = g.mounted()
        t = g.clock.now
        g.go(1.0, keys=(127, 0))
        start = max(g.off(t))
        g.go(3.0)
        t = g.clock.now
        g.go(1.5, keys=(0, 0))
        stop, rest = max(g.off(t)), max(g.off(g.clock.now - 0.4))
        g.go(3.0, keys=(127, 0))
        t = g.clock.now
        for k in range(30):
            g.go(1 / 30, view=k * 4.0)                    # 120 degrees a second
        turn = max(g.off(t))
        g.wall = True
        g.go(3.0)
        wall = max(g.off(g.clock.now - 1.0))
        print(f"  off by at most: start {start:.0f}, stop {stop:.0f} (at rest {rest:.0f}), turn {turn:.0f}, against a wall {wall:.0f}")
        assert start < 110 and stop < 190 * star(r) and rest < 5 and turn < 90 and wall < 80
        assert not g.faults.lines, g.faults.lines


def test_the_feet_keep_up_and_the_size():
    with Rider() as g:
        r = g.mounted()
        g.go(3.0, keys=(127, 0))
        a, prod = g.horse.animal, prod_of(g.server, g.game)
        assert abs(a.size - 0.65) < 1e-6
        rate, clip = r._rate(), a.gait["run"]
        assert abs(rate * clip["seconds"] * a.gait["run_speed"] * 0.65 - r.pace) < 15
        f = prod.frame_index
        one, two = a.at(f)[3], a.at(f + 5)[3]
        assert abs((two - one) % 1.0 - rate * 5 * 0.016) < 1e-6
        g.go(1.0, keys=(-127, 0))
        assert r.path.back and r._rate() < 0 and r.pace == 750 * 0.45 * star(r), "backwards slowly, the feet the other way"
        g.go(0.5, JUMP, keys=(0, 0))
    print("feet: OK")


def test_refusals_mule_and_the_gait_word():
    with Rider() as g:
        s = g.server
        assert "own no" in s.riding.mount()
        g.owns("mule")
        x, y, _ = s.stable.animal.place
        g.body[0] += 900
        g.go(0.6)
        g.go(0.14, Z)
        assert s.riding.state == "off" and "too far" in s.riding.mount()
        g.body[0] -= 900
        g.go(0.6)
        g.go(0.14, Z)
        g.go(1.4)
        r = s.riding
        assert r.state == "Ride" and r.speeds() == (650.0, 850.0)
        assert "Not faster" in r.set_gait("walk")
        g.go(1.0, SHIFT, keys=(127, 0))
        assert r.pace == 113.5 and r.gait == "walk"
        r.set_gait("gallop")
        g.go(3.0, SHIFT)
        assert r.pace == 850
        g.go(12.0, SHIFT)
        assert r.gait == "gallop" and r.pace == 850, "a horse does not tire (READ)"
        g.go(0.14, Z)
        g.go(0.3)
        assert r.state == "Dismount"
        g.go(1.0)
        assert r.state == "off" and not g.faults.lines, g.faults.lines
    print("refusals, mule, breath: OK")


def test_half_way_up_and_down_again():
    with Rider() as g:
        g.owns()
        was = g.horse.position
        g.go(0.14, Z)
        g.go(0.3)
        g.go(0.14, Z)
        assert g.server.riding.state == "Dismount"
        g.go(1.2)
        assert g.server.riding.state == "off" and math.dist(was[:2], g.horse.position[:2]) < 2


def test_death_of_the_horse_the_rider_and_the_fall():
    with Rider() as g:
        r, s = g.mounted(), g.server
        damage = saddle.fallen(s.world.health, 40.0)
        assert damage == 20.0 and s.stable.animal.health == s.stable.animal.max_health * (1 - 0.32)
        s.stable.hurt(1e6)
        g.go(0.5, keys=(127, 0))
        assert r.state == "off" and r.path is None and r.pace == 425 and s.stable.number is None
        assert saddle.fallen(s.world.health, 40.0) == 40.0
        s.stable.animal.dead_for = 0.01
        g.go(1.0, keys=(0, 0))
        s.stable._put(tuple(g.body[:2]) + (g.body[2],))
        g.go(0.3)
        g.go(0.14, Z)
        g.go(1.4)
        assert r.state == "Ride"
        s.health.damage(1e4, "test")
        g.go(0.5)
        assert r.state == "off" and g.horse is not None and math.dist(g.horse.position[:2], g.body[:2]) > 100
        assert not g.faults.lines, g.faults.lines
    print("falling off: OK")


def test_nobody_shoots_the_horse_he_sits_on():
    """It is all round the rider: a shot 20 degrees downwards met its head and killed it at once (found by the checker)."""
    from ds.world import combat
    with Rider(ALTA_COMBAT_ANIMALS="1") as g:
        g.owns()
        s = g.server
        a, c = s.stable.animal, s.combat
        assert s.stable.number in {n for n, *_ in c.targets()} and saddle.sat_on(s.world) is None
        g.go(0.14, Z)
        for moment in (0.4, 1.2):                         # while he gets on, and in the saddle
            g.go(moment)
            for pitch in (0.0, -10.0, -20.0, -30.0, -60.0, -85.0):
                c.pitch, c.yaw = pitch, 0.0
                c.fire("rifle_lever_action")
                for blow in combat.BLOWS.values():
                    assert s.stable.number not in c.in_reach(blow, combat.facing(pitch, 0.0))
            g.go(0.3)
            assert a.health == a.max_health and s.riding.mounted, a.health
        g.go(0.14, Z)
        g.go(1.6)
        assert s.riding.state == "off" and saddle.sat_on(s.world) is None, "a horse beside him can be hit as before"
        assert not g.faults.lines, g.faults.lines


def test_who_goes_down_at_a_gallop_gets_no_weapon_back():
    with Rider() as g:
        r, s = g.mounted(), g.server
        s.body_anim.select(3)
        g.go(4.0, SHIFT, keys=(127, 0))
        assert r.gait == "gallop" and s.body_anim.wanted == 0 and r.hand == 3
        s.health.damage(1e4, "test")
        swaps = s.body_anim.swaps
        g.go(0.5, keys=(0, 0))
        assert r.state == "off" and s.body_anim.wanted == 0 and s.body_anim.swaps == swaps, "nothing is drawn while he lies there"


def test_the_first_hidden_run():
    """The commands of hidden run 1. At 300,150 the horse stands 351 away and nobody can get on it (mount_reach 300)."""
    with Rider() as g:
        for line in ("/money 900", "/spawn horse@200,100", "/horse window", "/horse window buy", "/horse mount"):
            said = g.server._command(line)
            g.go(2.0)
        assert "You get on" in said and g.server.riding.state == "Ride", said
        g.server._command("/horse dismount")
        g.go(1.5)
        assert g.server.riding.state == "off" and not g.faults.lines, g.faults.lines


def test_the_sea():
    with Rider() as g:
        r = g.mounted()
        real = saddle.Path.__dict__["land"]
        saddle.Path.land = staticmethod(lambda x, y: -300.0)
        try:
            g.go(0.3)
        finally:
            saddle.Path.land = real
        assert r.state == "off", "it does not swim"


def test_saved_and_back():
    with Rider() as g:
        r, s = g.mounted(), g.server
        g.go(2.0, keys=(127, 0))
        horse, ride = s.stable.dump(), r.dump()
        s.gameplay.leave()
        assert s.stable.number is None
        s.stable.load(horse)
        r.load(ride)
        assert r.state == "off" and r.path is None and s.stable.animal.kind == "horse"
        assert math.dist(s.stable.animal.place[:2], g.body[:2]) < 400
        g.go(0.5, keys=(0, 0))
        assert not g.faults.lines, g.faults.lines


def test_put_somewhere_else():
    with Rider() as g:
        r = g.mounted()
        g.body[0] += 4000
        g.go(1.0)
        assert r.state == "Ride" and max(g.off(g.clock.now - 0.2)) < 5


def test_other_settings():
    """Without the switches that the ride leans on, and as big as the horse is."""
    for window in ("1", "0"):                            # "0": the bare horse, which has no body of ours to move
        with Rider(ALTA_SOLID="0", ALTA_WORLD_START="0", ALTA_ANIMAL_GROUND="0", ALTA_SOUNDS="0", ALTA_RIDE_SIZE="1", ALTA_HORSE_WINDOW=window) as g:
            r = g.mounted()
            g.go(3.0, keys=(127, 0))
            off = max(g.off(g.clock.now - 1.0))
            assert off < 60 and r.gait == "canter", (window, off)
            assert window == "0" or g.horse.animal.size == 1.0
            g.go(0.14, Z, keys=(0, 0))
            g.go(1.5)
            assert r.state == "off" and not g.faults.lines, g.faults.lines


def test_in_the_second_join_of_a_kept_world():
    """Things of a kept world count another kind of frames (kept.py)."""
    with Rider() as g:
        g.mounted()
        g.go(1.0, keys=(127, 0))
        s = g.server
        g.game = Game(s, 50002, 2).join()
        g.keys = (0, 0)
        for _ in range(30):
            g.clock.now += 1 / 30
            s.world.player_moved(tuple(g.body))
            s.send_world_heartbeats()
        assert s.world.frames_ahead > 0 and s.riding.state == "off" and s.riding.pace is None and s.combat.speed == 425
        g.go(0.2)
        g.wire_keys()
        g.go(1.0)
        assert s.stable.animal is not None and s.stable.number in s.world.things, "it is still his"
        assert "at" not in g.horse.animal.__dict__
        s.stable._put(tuple(g.body))
        g.go(0.3)
        g.go(0.14, Z)
        g.go(1.4)
        assert s.riding.state == "Ride", s.riding.state
        g.go(3.0, keys=(127, 0))
        assert max(g.off(g.clock.now - 1.0)) < 45, max(g.off(g.clock.now - 1.0))
        assert not [x for x in g.faults.lines if "[PARTY]" not in x], g.faults.lines       # (the stand-in has no name)


def everything_sent(**more):
    """All that the game is sent in a short game with the horse, and nobody gets on."""
    random.seed(5)
    with Rider(**more) as g:
        g.owns()
        g.go(1.0, keys=(127, 0))
        sent = [b["payload"] for b in g.game.bunches() if b["channel"] == 3]
        return type(g.server.riding).__name__, len(sent), hashlib.sha256(b"".join(sent)).hexdigest()


def test_off_nothing_changes():
    """Each in a program of its own: what the texts of one game are numbered is kept for the next one."""
    def of(**more):
        code = f"import sys; sys.path.insert(0, '.'); from tests import test_saddle as T; print('SENT', *T.everything_sent(**{more!r}))"
        out = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, env={**os.environ, "PYTHONHASHSEED": "0"},
                             cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).stdout
        return next(line for line in out.splitlines() if line.startswith("SENT")).split()[1:]
    off = of(ALTA_RIDE="0", ALTA_WEATHER="0")
    on = of(ALTA_WEATHER="0", ALTA_RIDE="1", ALTA_RIDE_SIT="1", ALTA_RIDE_QUIET="1", ALTA_RIDE_PARENT="1", ALTA_RIDE_PART="ec", ALTA_RIDE_MOUNTER="1")
    assert (off[0], on[0]) == ("Riding", "Saddle") and off[1:] == on[1:] and int(off[1]) > 20, (off, on)


def test_the_words_of_the_rider():
    with Rider(ALTA_RIDE_SIT="1", ALTA_RIDE_QUIET="1") as g:
        r = g.mounted()
        g.go(4.0, SHIFT, keys=(127, 0))
        v = g.of_body(9)["var_values"]
        word = {k: list(vars(v[k]).values())[0] for k in (5, 14, 11, 10)}
        assert v[62] is True
        assert word == {5: 1832, 14: 1832, 11: 2513, 10: {"Left": 2738, "Right": 2949}[r.side]}, word
        rate = v[saddle.GALLOP_RATE]                     # READ 936 action 53; unsent it would be 0
        assert (rate.start, rate.rate, rate.target) == (0.3, 0.5, 1.0) and 1 <= rate.frames <= r.path.frame, rate
        assert rate.value(r.path.frame) == 1.0, "3 s into the gallop"
        assert not g.of_body(35)["branch_value"] & saddle.STEPS_IS_PLAYER
        g.go(0.14, Z, keys=(0, 0))
        g.go(1.5)
        v = g.of_body(9)["var_values"]
        assert not {8, 10, 11, 62} & set(v) and g.of_body(35)["branch_value"] & saddle.STEPS_IS_PLAYER
        assert not g.faults.lines, g.faults.lines
    print("the rider's words: OK")


def test_the_side_he_gets_on_and_off():
    """READ DR_Horse, part 936, actions 38, 44, 48: left when he stands at the horse's left, "Moving" when it goes fast."""
    of = saddle.Saddle._side_of                          # the game's axes: x ahead, y to the right at yaw 0
    assert [of(0.0, 0.0, y) for y in (50.0, -50.0)] == ["Right", "Left"]
    assert [of(90.0, x, 0.0) for x in (-50.0, 50.0)] == ["Right", "Left"]
    from ds.world import weapons
    from ds.world.body_anim import dictionary_number
    weapons.recorded(9)
    assert None not in [dictionary_number(w) for w in ("Left", "Right", "Moving")]
    with Rider(ALTA_RIDE_SIT="1") as g:
        r = g.mounted()
        g.go(0.14, Z)
        assert r.state == "Dismount" and r.side in ("Left", "Right")
        p = r.path
        horse_right = -math.sin(math.radians(p.yaw)), math.cos(math.radians(p.yaw))
        away = (r._aside[0] - p.x) * horse_right[0] + (r._aside[1] - p.y) * horse_right[1]
        assert (away < 0) == (r.side == "Right"), "the horse steps away from the side he gets off at"
        g.go(1.5)
        g.server.stable._put(tuple(g.body))
        g.go(0.3)
        g.go(0.14, Z)
        g.go(1.4)
        g.go(4.0, SHIFT, keys=(127, 0))
        g.go(0.14, SHIFT, Z)
        assert (r.state, r.side) == ("Dismount", "Moving"), (r.state, r.side)
        assert not g.faults.lines, g.faults.lines


def test_the_reins_at_a_gallop():
    """ALTA_RIDE_PART=8000000084: only the reins. The body goes on moving itself; the bit goes out at a gallop alone."""
    with Rider(ALTA_RIDE_PART="8000000084") as g:
        r = g.mounted()
        assert g.of_body(936)["branch_value"] == 0x84 and not r.path.leads
        g.go(4.0, SHIFT, keys=(127, 0))
        assert r.gait == "gallop" and g.of_body(936)["branch_value"] == 0x8000000084
        assert not g.server.body_anim.wanted, "nothing else in the hands"
        g.go(1.5, keys=(127, 0))
        assert r.gait != "gallop" and g.of_body(936)["branch_value"] == 0x84
        assert max(g.off(g.clock.now - 1.0)) < 45
        g.go(0.14, Z, keys=(0, 0))
        g.go(1.5)
        assert not [1 for row in g.sent[-1] if row[1] == 936] and not g.faults.lines, g.faults.lines


def test_the_forms_never_sent():
    place, turn, scale, pose = (100.0, -20.5, 3000.0), (1.0, 90.0, -2.0), (0.65, 0.65, 0.65), (P.ds_asset_id("/Game/A.A"), 0.25)
    for sc in (None, scale):
        for po in (None, pose):
            mine = saddle.framed(saddle.hung_entry(0, (0, 0, 0), (0, 0, 0), place, turn, sc, po), 3)
            theirs = P.encode_movement_bucket(place, 3, rotation=turn, scale=sc, pose=po)
            assert (mine.num_bits, mine.to_bytes()) == (theirs.num_bits, theirs.to_bytes()), "without a parent: the known form"
    with Rider(ALTA_RIDE_PARENT="1", ALTA_RIDE_MOUNTER="1") as g:
        r = g.mounted()
        g.go(1.0, keys=(127, 0))
        assert r.parented
        inst = g.horse.mover.instances[g.horse.mover.at]
        assert inst["state"]["var_values"][41].entity_id == (g.server.body_entity_id or 3)
        g.go(0.14, Z, keys=(0, 0))
        g.go(1.5)
        assert 41 not in g.horse.mover.instances[g.horse.mover.at]["state"]["var_values"] and not g.faults.lines, g.faults.lines
    with Rider(ALTA_RIDE_PART="64") as g:
        r = g.mounted()
        part = g.of_body(936)
        assert part["branch_value"] == 0x24 and part["link"][1] == (g.server.stable.number, 1)
        assert r.path.leads
        g.go(0.14, Z)
        g.go(1.5)
        assert g.of_body(936) is None or g.sent[-1] and not [1 for row in g.sent[-1] if row[1] == 936]
        assert not g.faults.lines, g.faults.lines
    with Rider(ALTA_RIDE_PART="ec") as g:                # bit 6 is a link whose record is not sent: it stays at home whatever is asked
        g.mounted()
        assert g.of_body(936)["branch_value"] == 0xAC and not g.faults.lines, g.faults.lines
    print("the forms never sent can be written: OK")


def test_what_it_costs():
    """Bits of a world message for the ridden horse, at rest and on the way."""
    with Rider() as g:
        g.owns()
        prod = prod_of(g.server, g.game)

        def bits():
            return prod.build_record(g.horse, prod.frame_index).num_bits
        rest = bits()
        g.go(0.14, Z)
        g.go(1.4)
        g.go(3.0, keys=(127, 0))
        way, sends = bits(), len(g.sent)
        g.go(3.0)
        print(f"  the horse: {rest} bits standing, {way} ridden; the body's data went out {len(g.sent) - sends} times in 3 s of riding")
        assert way < rest + 400 and len(g.sent) - sends < 4


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not sys.argv[1:] or name in sys.argv[1:]):
            test()
            print("ok", name)
