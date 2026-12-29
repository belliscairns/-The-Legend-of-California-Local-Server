"""Saving (ds/world/persistence.py) through the whole server: a stand-in game joins, plays, leaves and joins again, on the same server and
on one that was started again. Offline, no port. Standalone: python tests/test_persistence.py [part of a name]"""
import hashlib
import json
import logging
import math
import os
import random
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_rejoin import Clock, Game, new_server, play_a_while, view_call  # noqa: E402 - clears every ALTA_ setting

from ds import normal_start  # noqa: E402
from ds.world import body_report, inventory, persistence as P, producer, purse, respawn, terrain  # noqa: E402
from ds.world.body_anim import CROUCH  # noqa: E402

FOLDER = Path(tempfile.mkdtemp(prefix="saving-"))
EYE = body_report.EYE_PIVOT_ABOVE_BODY + body_report.EYE_ARM
START = -282_037.53, -89_212.23, 14.8                    # the usual start
CASH = purse.CURRENCY["cash"]
logging.getLogger().setLevel(logging.CRITICAL)
P.AGAIN, P.AT_THE_END = 0.02, 0.3


class One:
    """A server with its file, and the game that is in it."""

    def __init__(self, name, clock, **more):
        for k in [k for k in os.environ if k.startswith("ALTA_")]:
            del os.environ[k]
        self.path = str(FOLDER / f"{name}.json") if name else ""
        # Nobody else walks about: with bandits and wild animals each visit takes ten times as long.
        os.environ.update({"ALTA_SAVE": self.path, "ALTA_WILDLIFE": "0", "ALTA_LOOT": "around", "ALTA_LOOT_SEED": "4",
                           "ALTA_SPAWNS": "vendor_outpost+@650,450,0", **more})
        normal_start.apply()
        producer.ANNOUNCED.clear()
        self.clock, self.port = clock, 50000
        self.s = new_server()
        self.s.keeper = P.from_env(self.s)                                     # as ds/play.py
        self.s.body_tracker.heights = self.s.world.heights = body_report.HeightMap(FOLDER / f"h{id(self)}.json")

    def join(self, place=START, seconds=2.0):
        self.port += 1
        self.frame = 26
        self.game = Game(self.s, self.port).join()
        if seconds:
            self.play(place or self.s.world.player.position, seconds)
        return self

    def play(self, place=None, seconds=1.0, *buttons):
        if place:
            self.game.call(*view_call(place[0], place[1], place[2] + EYE))
        play_a_while(self.s, self.game, self.clock, self.frame, *buttons, seconds=seconds)
        self.frame += round(seconds * 60)

    def walk(self, x, y, speed=600.0):
        """A report four times a second, on the ground of the map."""
        at, ground = self.s.world.player.position, terrain.land()
        n = max(1, round(math.dist(at[:2], (x, y)) / speed * 4))
        for k in range(1, n + 1):
            a, b = at[0] + (x - at[0]) * k / n, at[1] + (y - at[1]) * k / n
            z = ground.at(a, b) if ground else None
            self.play((a, b, at[2] if z is None else z + 2.0), 0.25)

    def leave(self):
        self.game.leave()
        self.end()

    def end(self):
        if self.s.keeper.thread:
            self.s.keeper.thread.join(5.0)

    world = property(lambda self: self.s.world)
    hands = property(lambda self: self.s.body_anim)
    money = property(lambda self: self.s.panels.purse.amounts)
    rows = property(lambda self: {n: (key, count) for n, (_, key, count) in self.s.world.bag.slots.items()})
    saved = property(lambda self: P.read(self.path)[1]["players"]["1"])

    def count(self, key):
        return sum(n for k, n in self.rows.values() if k == key)


def has_map():
    if terrain.land() is None:
        print("     (without data/terrain_map.bin: the heights are flat)")


def test_off_is_off_and_a_first_visit_is_as_before():
    """Not one byte to the game is different, switched off or with nobody in the file yet."""
    out = []
    for name in ("", "first"):
        random.seed(3)
        with Clock() as clock:
            v = One(name, clock, ALTA_PEOPLE="0", ALTA_SPAWNS="").join()
            assert (v.s.keeper is None) == (not name)
            v.walk(START[0] + 1500, START[1])
            v.world.apply_damage(30.0)
            v.play(None, 1.0, 0)
            sent = v.s.transport.to(v.game.addr)
            out.append((len(sent), hashlib.sha256(b"|".join(sent)).hexdigest()))
            if name:
                v.leave()
                assert v.saved["health"]["now"] == 70.0
            else:
                v.game.leave()
    assert out[0] == out[1] and out[0][0] > 100, out
    assert not [f for f in os.listdir(FOLDER) if not f.startswith(("first", "h"))], os.listdir(FOLDER)


def test_back_as_they_left():
    has_map()
    with Clock() as clock:
        v = One("back", clock).join()
        home = v.world.start
        v.walk(START[0] + 30_000, START[1])
        v.play(v.world.player.position, 2.0)                                   # stands still
        assert "Not" not in v.s.giver.try_give("potato", 3)
        v.play(None, 1.0)
        bag = v.world.bag
        del bag.slots[next(n for n, (_, key, _) in bag.slots.items() if key == "stone")]
        bag.locked.add(next(n for n, (_, key, _) in bag.slots.items() if key == "potato"))
        v.world.apply_damage(37.0)
        v.hands.select(1)
        v.play(None, 1.0)
        v.hands.rounds[1] = 2
        v.money[CASH] = 42.5
        had = v.rows, set(bag.locked), dict(v.hands.slots), dict(v.hands.rounds), v.hands.slot, dict(v.money), v.s.health.current
        stood, trail = v.world.player.position, list(v.world.trail.points)
        assert trail, "a point of the way is left every 75 m"
        v.leave()
        assert os.path.getsize(v.path) < 4000
        for again in (False, True):                                            # the same server; one that was started again
            w = One("back", clock) if again else v
            w.join(None, 0.2)
            assert (w.rows, set(w.world.bag.locked), dict(w.hands.slots), dict(w.hands.rounds), w.hands.slot, dict(w.money),
                    w.s.health.current) == had
            at = w.world.player.position
            assert math.dist(at, stood) < 1.0 and math.dist(w.s.body_location, at) < 0.1, (at, stood)
            assert w.world.trail.points[:len(trail)] == [tuple(round(c, 1) for c in p) for p in trail]
            w.play(at, 4.0)
            assert w.s.health.current == had[6], "no fall"
            assert w.world.start == home and not w.s.world_errors and not w.s.errors
            w.leave()
        text = Path(v.path).read_text()
        assert set(json.loads(text.split("\n")[1])["players"]) == {"1"} and "tester" not in text, "no name in it"


def test_moving_when_they_leave():
    """In the middle of a run: near the last report, and never under the ground."""
    with Clock() as clock:
        v = One("moving", clock).join()
        v.walk(START[0] + 6_000, START[1])
        x, y, z = v.world.player.position
        v.play((x + 100, y, z - 400.0), 0.2)                                   # a height that cannot be right
        v.leave()
        ground = terrain.land() and terrain.land().at(x + 100, y)
        assert math.dist(v.saved["place"][:2], (x + 100, y)) < 1 and (ground is None or v.saved["place"][2] >= ground), v.saved["place"]


def test_crouched_or_on_the_way():
    """Crouched the game's report is lower, and how much is not certain in first person: then the last certain place counts,
    also while a crouch is under way. Nobody may come back in the ground."""
    land = terrain.land()
    with Clock() as clock:
        for floor in (0.0, 600.0):                                             # on the ground; on a roof
            for under_way in (False, True):
                v = One(f"crouched{floor:.0f}{under_way}", clock).join()
                v.walk(START[0] + 3_000, START[1])
                x, y, z = v.world.player.position
                v.play((x + 100, y, z + floor), 0.5)
                tracker = v.s.body_tracker
                low = 100.0 if tracker.first_person else 50.0
                v.play((x + 100, y, z + floor), 0.1, CROUCH)
                v.play((x + 300, y, z + floor - (20.0 if under_way else low)), 0.1, CROUCH)
                assert tracker.settled() != under_way and tracker.place_known() == (not under_way and not tracker.first_person)
                v.leave()
                at = v.saved["place"]
                ground = land.at(at[0], at[1]) if land else z
                assert at[2] >= ground, (at, ground)
                if floor:
                    assert abs(at[2] - z - floor) < 1.0, (at, z + floor)
                    assert at[0] == round(x + (300 if tracker.place_known() else 100), 2)      # the last place that was certain
        v = One("jump", clock).join()
        v.play(START, 1.0)
        there = START[0] + 9_000, START[1], 700.0
        assert v.world.move_player(there)
        v.play(START, 0.2)                                                     # the game is still at the old place
        v.leave()
        assert v.saved["place"] == [round(c, 2) for c in there]


def test_the_game_crashed():
    """No goodbye. What was given and not yet in the bag is there; what bandits did to the empty body is not."""
    with Clock() as clock:
        v = One("crash", clock).join()
        stones = v.count("stone")
        v.s.giver.try_give("bandage_t2", 2)
        assert v.s.giver.waiting
        v.join(None, 0.5)                                                      # the next game is there at once
        assert v.count("bandage_t2") == 2 and v.count("stone") == stones
        v.play(START, 11.0)
        v.end()
        assert v.saved["health"]["now"] == 100.0, "saved while playing"
        for n in range(8):                                                     # the game is silent for 8 seconds, the server goes on
            clock.now += 1.0
            v.s.send_world_heartbeats()
            if n in (1, 6):                                                    # also in the first seconds, when nobody knows it yet
                v.world.apply_damage(30.0)
        v.join(None, 0.5)
        assert v.s.health.current == 100.0 and v.count("bandage_t2") == 2 and not v.s.health.down
        # Silent, but only for a while: everything counts again.
        for n in range(8):
            clock.now += 1.0
            v.s.send_world_heartbeats()
        v.world.apply_damage(20.0)
        v.play(START, 1.0)
        for n in range(8):                                                     # and then it did crash
            clock.now += 1.0
            v.s.send_world_heartbeats()
        v.world.apply_damage(30.0)
        v.join(None, 0.5)
        v.leave()
        assert v.saved["health"]["now"] == 80.0


def test_the_computer_stopped():
    """Nothing is written any more: what there is is at most 10 seconds old."""
    with Clock() as clock:
        v = One("stop", clock).join()
        v.money[CASH] = 64.0
        v.play(START, 11.0)
        v.end()
        v.world.apply_damage(20.0)
        w = One("stop", clock).join()
        assert w.s.health.current == 100.0 and w.rows == v.rows and w.money[CASH] == 64.0


def test_down_or_dead_they_wake_up():
    with Clock() as clock:
        for mode, far in (("", 0), ("start", 0), ("near", 1)):
            v = One("down" + mode, clock, ALTA_RESPAWN=mode).join()
            v.walk(START[0] + 24_000, START[1])
            body, bag = v.world.player.position, v.rows
            v.world.apply_damage(500.0)
            v.play(body, 3.0)
            assert v.s.health.downed.phase == "bleeding"
            v.leave()
            assert v.saved["health"]["phase"] == "bleeding"
            v = One("down" + mode, clock, ALTA_RESPAWN=mode).join(None, 0.2)
            at, h = v.world.player.position, v.s.health
            assert h.current == 100.0 and not h.down and v.rows == bag
            away = math.dist(at, body)
            if not mode:
                assert away < 60, away                                         # gets up where they lie, as without saving
            elif mode == "start":
                assert math.dist(at, v.world.start) < 1
            else:
                assert respawn.RANGE[0] <= away <= respawn.RANGE[1], away
            v.play(at, 1.0)
            v.leave()
            assert v.saved["health"] == {"now": 100.0, "phase": "up"}


def test_leaves_at_once():
    """Quit before the game has said where the player is: nothing is forgotten."""
    with Clock() as clock:
        v = One("quick", clock).join()
        v.walk(START[0] + 5_000, START[1])
        v.play(v.world.player.position, 2.0)
        v.leave()
        first = v.saved
        for _ in range(2):
            v.join(None, 0)
            v.leave()
        assert v.saved == first, (first, v.saved)
        v.join(None, 0.2)
        assert math.dist(v.world.player.position, first["place"]) < 1


def test_only_the_things():
    """ALTA_SAVE_PLACE=start"""
    with Clock() as clock:
        v = One("things", clock).join()
        v.money[CASH] = 7.0
        v.walk(START[0] + 5_000, START[1])
        v.leave()
        v = One("things", clock, ALTA_SAVE_PLACE="start").join(None, 0.2)
        assert math.dist(v.world.player.position, v.world.start) < 1 and v.money[CASH] == 7.0


def test_damaged_files():
    with Clock() as clock:
        v = One("bad", clock).join()
        v.money[CASH] = 5.0
        v.leave()
        v.join()
        v.money[CASH] = 6.0
        v.leave()
        with open(v.path, "r+b") as f:
            f.truncate(200)
        Path(v.path + ".new").write_bytes(b"half")
        w = One("bad", clock).join()
        assert w.money[CASH] == 5.0 and os.path.exists(v.path + ".damaged"), "the one before it"
        w.leave()
        assert w.saved["money"]["cash"] == 5.0
        for end in ("", ".before"):
            Path(v.path + end).write_bytes(b'{"alta-world": 1, "save": 3}\n{}')
        w = One("bad", clock).join()                                           # none is good: a new player, and both are still there
        assert w.money[CASH] == 125.0 and os.path.exists(v.path + ".damaged2") and os.path.exists(v.path + ".before.damaged")


def test_begin_anew():
    """The file deleted means a new player. The save before it is not taken, and not lost either."""
    with Clock() as clock:
        v = One("anew", clock)
        for cash in (1.0, 2.0):
            v.join()
            v.money[CASH] = cash
            v.leave()
        os.remove(v.path)
        v = One("anew", clock).join()
        assert v.money[CASH] == 125.0 and P.read(v.path + ".before.old")[1]["players"]["1"]["money"]["cash"] == 1.0
        v.leave()
        assert v.saved["money"]["cash"] == 125.0


def test_the_newest_save_counts():
    """Somebody has the file open, it is marked read-only, or the computer stops between the two renames."""
    with Clock() as clock:
        v = One("newest", clock).join()
        v.money[CASH] = 1.0
        v.leave()
        v.join()
        v.money[CASH] = 3000.0
        with open(v.path, "rb"):                                               # Windows: then it cannot be renamed
            v.leave()
            assert not v.s.keeper.error and v.s.keeper.last_words() == "The player is saved."
        if os.name == "nt":
            assert v.saved["money"]["cash"] == 1.0 and os.path.exists(v.path + ".new")
        v = One("newest", clock).join()
        assert v.money[CASH] == 3000.0
        v.leave()
        assert v.saved["money"]["cash"] == 3000.0 and not os.path.exists(v.path + ".new")
        os.chmod(v.path, 0o444)
        for cash in (4.0, 5.0, 6.0):
            v.join()
            v.money[CASH] = cash
            v.leave()
            assert v.saved["money"]["cash"] == cash and not v.s.keeper.error
        os.replace(v.path, v.path + ".new")                                    # stopped between the renames
        v = One("newest", clock)
        real, P.os.fsync = P.os.fsync, lambda _: 1 / 0                         # and once more in the middle of the next save
        try:
            v.join()
            v.money[CASH] = 7.0
            v.leave()
            assert "ZeroDivisionError" in v.s.keeper.error and not v.s.keeper.close()
        finally:
            P.os.fsync = real
        assert One("newest", clock).join().money[CASH] == 6.0


def test_a_new_game_right_after_a_crash():
    """What the player had is on the disk at once, and not only 10 s after the next game has loaded."""
    with Clock() as clock:
        v = One("again", clock).join()
        v.money[CASH] = 88.0
        v.join(None, 0)
        v.end()
        assert v.saved["money"]["cash"] == 88.0
    assert new_server().keeper is None, "tools that make a server of their own (replay_capture.py) save nothing"


def test_injury_and_safe_places():
    """death.py, respawn.py: the injury goes on after a new start of the server, and the safe places are still known."""
    import time
    on = {"ALTA_INJURY": "1"}
    with Clock() as clock:
        v = One("injured", clock, **on).join()
        v.world.trail.safe = [(1000.0, 2000.0, 30.0)]
        v.world.health.injury.until = time.monotonic() + 200.0
        v.leave()
        v = One("injured", clock, **on).join()
        assert v.world.trail.safe == [(1000.0, 2000.0, 30.0)]
        assert 170 <= v.world.health.injury.left() <= 210, v.world.health.injury.left()
        v.leave()
        number, data = P.read(v.path)                    # a file made by hand: what is wrong in it stops nothing
        data["players"]["1"]["safe_places"], data["players"]["1"]["health"]["injured"] = 5, "long"
        P.write(number + 1, json.dumps(data).encode(), v.path)
        v = One("injured", clock, **on).join()
        assert not v.s.keeper.stopped and not v.world.trail.safe and not v.world.health.injury.left()
        v.world.health.injury.until = time.monotonic() + 200.0
        v.leave()
        on.clear()                                       # the switch is off now: nobody is injured
        assert not One("injured", clock, **on).join().world.health.injury.left()


def test_left_while_dead_and_enemies_there():
    """Who left while dead does not come in beside the bandits of a world that was kept (SEEN run 031835)."""
    from ds.world import respawn
    with Clock() as clock:
        v = One("deadleft", clock, ALTA_RESPAWN="near").join()
        x, y, z = START[:3]
        k, was = v.s.keeper, respawn.dangers
        k.noted = {"place": [x, y, z], "health": {"now": 0, "phase": "dead"}, "trail": [[x + 10_000.0, y, z], [x + 20_000.0, y, z]]}
        assert k._comes_in_at()[0] == x + 20_000
        try:
            respawn.dangers = lambda world: [(x + 20_000.0, y, z)]
            assert k._comes_in_at()[0] == x + 10_000
            respawn.dangers = lambda world: 1 / 0        # a fault in it stops nothing
            assert k._comes_in_at()[0] == x + 20_000
        finally:
            respawn.dangers = was


def test_values_that_cannot_be():
    """A file made by hand: the player gets in, and what is good in it counts."""
    with Clock() as clock:
        v = One("odd", clock).join()
        v.leave()
        number, data = P.read(v.path)
        p = data["players"]["1"]
        p["hands"]["slots"] = [[99, "axe", 1], ["1", "axe", 1], [None, "axe", 1], *p["hands"]["slots"]]
        p["bag"] += [[25, "potato", 1e40, False, None], [26, "potato", -1, False, None]]
        p["place"], p["money"]["cash"] = [1e300, 0, 0], 55.0
        P.write(number + 1, json.dumps(data).encode(), v.path)
        v = One("odd", clock).join()
        assert v.money[CASH] == 55.0 and v.world.reports and not v.s.keeper.stopped and not v.s.world_errors and not v.s.errors
        assert set(v.hands.slots) <= {1, 2, 3, 4, 5, 6} and math.dist(v.s.body_location, v.world.start) < 1


def test_under_the_ground():
    """Killed while the body falls through the ground: they come in on it. In a cave: where they last stood in it."""
    land = terrain.land()
    if land is None:
        return has_map()
    with Clock() as clock:
        v = One("falls", clock).join()
        x, y = START[0] + 3_000, START[1]
        v.walk(x, y)
        for depth in range(500, 6000, 500):
            v.play((x, y, land.at(x, y) - depth), 0.25)
        for _ in range(8):
            clock.now += 1.0
            v.s.send_world_heartbeats()
        v.end()
        assert land.at(x, y) <= v.saved["place"][2] < land.at(x, y) + 20, v.saved["place"]
        v = One("cave", clock).join()
        v.walk(x, y)
        floor = land.at(x, y) - 900.0
        v.play((x, y, floor), 2.0)
        stood = v.world.player.position
        for n in range(1, 9):
            v.play((x + 100 * n, y, floor), 0.25)
        v.leave()
        assert math.dist(v.saved["place"], stood) < 0.1, (v.saved["place"], stood)
        v.join(None, 0.2)                                                      # and there again, before they stood anywhere
        for n in range(1, 9):
            v.play((x + 100 * n, y, floor), 0.25)
        v.leave()
        assert math.dist(v.saved["place"], stood) < 0.1, (v.saved["place"], stood)


def test_the_backpack_cannot_be_made():
    """The rest is given back, and the backpack stays in the file."""
    with Clock() as clock:
        v = One("nobag", clock).join()
        v.money[CASH] = 21.0
        v.leave()
        had, real = v.saved["bag"], inventory.bag_from_env
        inventory.bag_from_env = lambda *a: 1 / 0
        try:
            v = One("nobag", clock).join()
        finally:
            inventory.bag_from_env = real
        assert v.world.bag is None and v.money[CASH] == 21.0
        v.money[CASH] = 22.0
        v.leave()
        assert v.saved["bag"] == had and v.saved["money"]["cash"] == 22.0
        v = One("nobag", clock)                                                # it breaks after everything was given back

        def breaks_later():
            bag = real()
            bag.entities = lambda *a: 1 / 0
            return bag
        inventory.bag_from_env = breaks_later
        try:
            v.join()
        finally:
            inventory.bag_from_env = real
        v.leave()
        assert v.s.keeper.stopped and v.saved["bag"] == had


def test_nothing_stands_where_they_come_in():
    """A chest does not come down on them, and their waking point is not up in the air."""
    from ds.world import loot
    with Clock() as clock:
        v = One("chest", clock, ALTA_LOOT="around").join()
        place = next(iter(v.s.loot.boxes))
        x, y, z = v.world.things[place].place[:3]
        v.walk(x, y)
        v.play(None, 2.0)
        v.leave()
        v = One("chest", clock, ALTA_LOOT="around").join(None, 0.5)
        at = v.world.player.position
        assert math.dist(at[:2], (x, y)) < 5 and v.s.loot.boxes
        assert all(math.dist(v.world.things[n].place[:2], at[:2]) >= loot.FREE for n in v.s.loot.boxes)
        number, data = P.read(v.path)
        data["players"]["1"]["place"][2] += 2000.0
        P.write(number + 5, json.dumps(data).encode(), v.path)
        v = One("chest", clock, ALTA_RESPAWN="near").join(None, 12.0)          # hangs there while the ground is loaded
        assert not [p for p in v.world.trail.points if p[2] > z + 1000], v.world.trail.points


def test_a_file_that_cannot_be_used():
    """Then nothing is saved in this run, and the file stays as it is."""
    with Clock() as clock:
        old = P.WAIT
        P.WAIT = 0.0001
        try:
            os.makedirs(FOLDER / "folder.json")                                # Windows: "access denied", as for a file in use
            v = One("folder", clock).join()
            assert v.s.keeper.stopped and v.rows and v.money[CASH] == 125.0
            v.game.leave()
            assert not v.s.keeper.close() and not os.listdir(FOLDER / "folder.json")
        finally:
            P.WAIT = old
        body = b'{"players":{}}'
        text = json.dumps({"alta-world": 9, "save": 1, "bytes": len(body), "check": P._check(9, 1, body)}).encode() + b"\n" + body
        (FOLDER / "newer.json").write_bytes(text)
        v = One("newer", clock).join()
        assert "newer" in v.s.keeper.stopped
        v.game.leave()
        v.s.keeper.close()
        assert (FOLDER / "newer.json").read_bytes() == text
        # Something in the server breaks while the things are given back: the player is in the world, the file is not touched.
        v = One("breaks", clock).join()
        v.leave()
        text, real = Path(v.path).read_bytes(), P._bag_back
        P._bag_back = lambda *a: 1 / 0
        try:
            v = One("breaks", clock).join()
        finally:
            P._bag_back = real
        assert v.s.keeper.stopped and v.rows and v.world.reports
        v.game.leave()
        v.s.keeper.close()
        assert Path(v.path).read_bytes() == text


def test_the_disk_says_no():
    """The file is held by somebody for some time: the next try saves it."""
    with Clock() as clock:
        v, real = One("held", clock).join(), P.write

        def no(*_):
            raise PermissionError("in use")
        P.write = no
        try:
            v.play(START, 11.0)
            v.s.keeper.thread.join(0.2)
            assert v.s.keeper.error and not os.path.exists(v.path)
            v.money[CASH] = 777.0
            v.game.leave()                                                     # nobody is there any more, and it is still tried
            assert not v.s.keeper.close() and "NOT SAVED: PermissionError" in v.s.keeper.last_words()
            v.s.keeper.ending = False
            v.s.keeper._save("bye")
        finally:
            P.write = real
        v.end()
        assert v.saved["money"]["cash"] == 777.0 and not v.s.keeper.error and v.s.keeper.last_words() == "The player is saved."
        assert v.s.keeper.last_words() == ""


def test_things_the_server_does_not_know():
    """They stay in the file, and come back when there is a server that knows them and a slot."""
    with Clock() as clock:
        v = One("strange", clock).join()
        v.leave()
        number, data = P.read(v.path)
        p = data["players"]["1"]
        p["bag"] += [[20, "thing_of_tomorrow", 4, False, None], [21, "potato", 2, False, None]]
        p["hands"]["slots"].append([9, "ray_gun", 77])
        p["money"]["gold"] = 3.0
        p["hunger"] = 12
        data["world"] = {"later": 1}
        P.write(number + 1, json.dumps(data).encode(), v.path)
        potatoes = sum(row[2] for row in p["bag"] if row[1] == "potato")
        for _ in range(2):
            v = One("strange", clock).join()
            assert v.count("potato") == potatoes and v.world.bag.slots[21][1] == "potato"
            v.leave()
            p = v.saved
            assert [[row[1], row[2], row[4]] for row in p["lost"]] == [["thing_of_tomorrow", 4, None], ["ray_gun", 1.0, 77]], p["lost"]
            world = P.read(v.path)[1]["world"]                                 # since the world start split it has parts too
            assert p["money"]["gold"] == 3.0 and p["hunger"] == 12 and world["later"] == 1 and "time" in world["parts"], world


def test_parts_that_are_switched_off():
    """A visit without a backpack, weapons and money does not cost them."""
    with Clock() as clock:
        v = One("parts", clock).join()
        v.money[CASH] = 11.0
        had = v.rows, dict(v.hands.slots), dict(v.hands.rounds)
        v.leave()
        v = One("parts", clock, ALTA_BAG="0", ALTA_WEAPON="0", ALTA_WEAPON_ITEM="0", ALTA_MONEY="0", ALTA_LOOT="0").join()
        assert v.world.bag is None and not v.s.keeper.stopped
        v.leave()
        v = One("parts", clock).join()
        assert (v.rows, dict(v.hands.slots), dict(v.hands.rounds)) == had and v.money[CASH] == 11.0


def test_a_weapon_changed_with_the_bag():
    """The one in the bag keeps its rounds, whatever numbers the things get at the next join."""
    with Clock() as clock:
        v = One("gun", clock).join()
        bag, hands = v.world.bag, v.hands
        for gun in ("rifle_repeater", "shotgun_pump"):                         # the second finds both long slots taken
            hands.select(1)
            v.play(None, 2.0)
            hands.rounds[1] = 3
            was = hands.slots[1]
            assert v.s.item_moves.use(bag, next(n for n, (_, key, _) in bag.slots.items() if key == gun)) == "equipped"
            v.play(None, 2.0)
        old = next(e for e, key, _ in bag.slots.values() if key == was)
        assert set(hands.slots.values()) >= {"rifle_repeater", "shotgun_pump"} and hands.put_away[old] == 3
        now = dict(hands.slots), dict(hands.rounds), v.rows
        v.leave()
        v = One("gun", clock).join()
        assert (dict(v.hands.slots), dict(v.hands.rounds), v.rows) == now
        assert v.hands.put_away[next(e for e, key, _ in v.world.bag.slots.values() if key == was)] == 3
        v.leave()
        v = One("gun", clock, ALTA_WEAPON="0").join()                          # a visit without weapons in the hands
        v.leave()
        assert [row[4] for row in v.saved["bag"] if row[1] == was] == [3]
        v = One("gun", clock).join()
        numbers = [e for e, _, _ in v.world.bag.slots.values()] + list(v.hands.entity.values())
        assert len(numbers) == len(set(numbers)) and not v.s.world_errors


def test_full_backpack():
    with Clock() as clock:
        v = One("full", clock).join()
        v.leave()
        number, data = P.read(v.path)
        room = inventory.ITEMS["backpack_small"]["slot_count"]
        data["players"]["1"]["bag"] = [[n, "potato", 20, False, None] for n in range(room)]
        data["players"]["1"]["lost"] = [[None, "stone", 2, False, None]]
        P.write(number + 1, json.dumps(data).encode(), v.path)
        v = One("full", clock).join()
        assert len(v.world.bag.slots) == room and not v.s.world_errors
        del v.world.bag.slots[4]
        v.leave()
        assert v.saved["lost"] == [[None, "stone", 2, False, None]]
        v = One("full", clock).join()
        assert v.rows[4] == ("stone", 2)                                       # there is a slot now
        v.leave()
        assert "lost" not in v.saved


def test_what_was_put_up_comes_back():
    """At the next join the world is new. So the campfire's materials and those of the unfinished work are in the backpack."""
    from ds.world import trade
    if not trade.data()["placed"]:
        return print("     (left out: no data/trade.json)")
    with Clock() as clock:
        v = One("camp", clock, ALTA_TRADE="1").join()
        t = v.s.trade
        costs = {k if isinstance(k, str) else k[0]: n for k, n in trade.data()["recipes"]["campfire"]["costs"]} \
            if "campfire" in trade.data()["recipes"] else {}
        key = next(k for k, row in trade.data()["placed"].items() if row.get("station") and "mesh" in row)
        back = t.placing.gives_back(key)
        before = {k: v.count(k) for k in {*back, *costs, "stone"}}
        t.placing.up[v.world.add_thing(_picture(t, key)).number] = key         # as put_up, wherever the ground is
        from ds.world.crafting import Job
        t.crafting.job = Job("x", 2, 60.0, [{"stone": 2.0}, {"stone": 2.0}])
        v.leave()
        v = One("camp", clock, ALTA_TRADE="1").join()
        for k in before:
            assert v.count(k) == before[k] + back.get(k, 0) + (4 if k == "stone" else 0), (k, before, back, v.rows)
        assert not v.s.trade.placing.up and v.s.trade.crafting.job is None
        had = v.count("stone")
        assert had == before["stone"] + back.get("stone", 0) + 4
        v.join()                                                               # and once only
        assert v.count("stone") == had
        v.s.trade.crafting.job, real = Job("x", 1, 60.0, [{"stone": 5.0}]), trade.from_env
        trade.from_env = lambda *a: 1 / 0                                      # the join breaks off before there is a new trade
        try:
            v.join(None, 0)
        except ZeroDivisionError:
            pass
        finally:
            trade.from_env = real
        v.join()
        assert v.count("stone") == had + 5, "not once more from the old one"


def _picture(t, key):
    from ds.world import loot, placing, trade
    return loot._spawn(loot.BAG_CARRIER, placing.picture(trade.data()["placed"][key]), t.world.player.position, 0.0)


def test_the_end_of_the_server():
    """Ctrl+C with the game still in the world; and a server that nobody joined leaves the file alone."""
    with Clock() as clock:
        v = One("end", clock).join()
        v.money[CASH] = 9.0
        assert v.s.keeper.close() and v.saved["money"]["cash"] == 9.0
        before = Path(v.path).read_bytes()
        v = One("end", clock)
        assert not v.s.keeper.close() and Path(v.path).read_bytes() == before


def test_the_switch():
    class Server:
        class world:
            clock = 0.0
        body_location = START
    for text in ("", "0", "off", "No"):
        os.environ["ALTA_SAVE"] = text
        assert P.from_env(Server) is None
    os.environ["ALTA_SAVE"] = str(FOLDER / "some" / "where.json")
    assert P.from_env(Server).path.endswith("where.json")
    P.write(1, b"{}", FOLDER / "some" / "where.json")                          # the folder is made
    assert "ALTA_SAVE" not in normal_start.NORMAL, "off until it was seen in the game"


if __name__ == "__main__":
    import time
    bad = 0
    for name, test in [(n, t) for n, t in list(globals().items()) if n.startswith("test_") and (len(sys.argv) < 2 or any(a in n for a in sys.argv[1:]))]:
        t0 = time.perf_counter()
        try:
            test()
            print(f"ok   {name}  ({time.perf_counter() - t0:.1f} s)", flush=True)
        except Exception:
            bad += 1
            print("FAIL", name)
            traceback.print_exc()
    shutil.rmtree(FOLDER, ignore_errors=True)
    print("failed:", bad)
    sys.exit(bool(bad))
