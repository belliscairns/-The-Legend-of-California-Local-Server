"""The world start split with the save work (project-status/swarm-findings/world-split-2026-12-23/PLAN.md).

The W tests: everything saves, the world is still built at every join (stage 1 of the plan). Offline: no port, no game.
Every file is in a throwaway folder. Standalone, from alta-local-server:
    PYTHONPATH=. PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python tests/test_world_start.py [part of a name]

  W1  the register with a key and a fallback (ds/world/progress_save.py)                              step 1
  W2  the Keeper's world register, noted fresh; the copy of an old file; chest rows (persistence.py)   step 2
  W3  used-up trees and rocks are the world's (progression.py)                                         step 3
  cut the cut without moving: new_world + new_player = new_game; the four calls of a join (server.py)  step 4

The K tests: behind ALTA_WORLD_START=1 the world is started once and kept over the joins (stage 2). Offline proof only.
  K1  a second join does not rebuild the world: the same objects, the same numbers                    step 6a, 6b
  K2  a kept thing goes to the second game in full, bit for bit; one that came later is dated right   step 6c
  K3  the first join sends the same bytes with the switch on                                          break 20
  K4  what a join planned and made goes with it; what the world planned stays and runs                step 6a
  K5  a leave in the middle of a craft job; a campfire; the arriving peace; a new run of the server   step 6b
  K6  a world started before anybody is the one a first join makes, and stands still till a visit     step 8
  K7  the world goes on with nobody in, and is written only when it changed                           step 7
  K8  a wrong item and a part that cannot be read stop nothing                                        step 8

The R tests: the review of stage 2 tries to break the kept world (BUILD_LOG.md, "REVIEW OF STAGE 2").
  R1  six joins with everything on: nothing stands twice, nobody listens twice, no wrap on a wrap     break 17
  R2  a second join in the middle of a fight                                                           break 9
  R3  one the first join killed stays dead, and stands again once, dated now                          repair 1
  R4  a thing made or moved with nobody in is dated at that moment; /freezeai over a join             repairs 1, 4
  R5  the numbers of the world step over the player's own (9000 to 9499)                              break 18, repair 2
  R6  W7 and W8 of tests/test_world_save.py with the world kept, and with an early start
  R7  what a job put there to hunt goes with the game that took it                                    break 17, repair 3
  R8  a dropped sack stays, an arrow goes, one part that fails stops nothing
  R9  an early start that fails half-way leaves a whole world to the first join                       step 8
  R10 the player comes back where they were; the end of the server writes the world
"""
import json
import logging
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_rejoin import Clock, Game, new_server, play_a_while, view_call  # noqa: E402 - clears every ALTA_ setting

from ds import normal_start  # noqa: E402
from ds.world import body_report, persistence as P, producer, progress_save  # noqa: E402

FOLDER = Path(tempfile.mkdtemp(prefix="world-start-"))
EYE = body_report.EYE_PIVOT_ABOVE_BODY + body_report.EYE_ARM
START = -282_037.53, -89_212.23, 14.8                    # the usual start
logging.getLogger().setLevel(logging.CRITICAL)
P.AGAIN, P.AT_THE_END = 0.02, 0.3


class Owner:
    """What a ProgressKeeper asks of the Keeper that owns it."""

    def __init__(self, data=None):
        self.data, self.number, self.progress, self.world_parts, self.requested, self.stopped = data or {}, 3, None, None, False, ""

    def stop(self, why):
        self.stopped = self.stopped or why


class One:
    """A server with its file, and the game that is in it (as tests/test_persistence.py)."""

    def __init__(self, name, clock, **more):
        for k in [k for k in os.environ if k.startswith("ALTA_")]:
            del os.environ[k]
        self.path = str(FOLDER / f"{name}.json")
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

    def leave(self):
        self.game.leave()
        self.end()

    def end(self):
        if self.s.keeper.thread:
            self.s.keeper.thread.join(5.0)

    world = property(lambda self: self.s.world)
    file = property(lambda self: P.read(self.path)[1])


# --- W1: the register ----------------------------------------------------------------------------------------------------
def test_w1_a_part_under_world_loads():
    got = {}
    owner = Owner({"world": {"version": 1, "parts": {"fires": {"fuel": 4}, "other": [1]}},
                   "progression": {"version": 1, "parts": {"fires": {"fuel": 99}, "tiers": {"tier": 2}}}})
    w = progress_save.ProgressKeeper("nowhere.json", owner, key="world", fallback="progression")
    w.add("fires", lambda: got["fires"], lambda v: got.__setitem__("fires", v))
    assert w.load() == ["fires"] and got == {"fires": {"fuel": 4}}, "its own value, not the one of the other register"
    assert w.snapshot() == {"version": 1, "parts": {"fires": {"fuel": 4}, "other": [1]}}, "a part nobody registered is kept"
    assert "tiers" not in w._stored, "the character's parts stay the character's"


def test_w1_a_part_only_under_progression_loads_through_the_fallback():
    for world in ({}, None, {"later": 1}, {"version": 1, "parts": {}}):
        got = {}
        data = {"progression": {"version": 1, "parts": {"harvest": {"carcasses": [["doe", 30.0]]}, "tiers": {"tier": 2}}}}
        if world is not None:
            data["world"] = world
        owner = Owner(data)
        w = progress_save.ProgressKeeper("nowhere.json", owner, key="world", fallback="progression")
        w.add("harvest", lambda: got["harvest"], lambda v: got.__setitem__("harvest", v))
        assert w.load() == ["harvest"] and got["harvest"] == {"carcasses": [["doe", 30.0]]}, (world, got)
        got["harvest"]["carcasses"].clear()                                    # a copy: the other register's value is its own
        assert data["progression"]["parts"]["harvest"] == {"carcasses": [["doe", 30.0]]}
        assert set(w.snapshot()["parts"]) == {"harvest"} and not owner.stopped
    # without a fallback, and for the character's own register, nothing is taken from anywhere else
    w = progress_save.ProgressKeeper("nowhere.json", Owner(data), key="world")
    w.add("harvest", lambda: 1, lambda v: 1 / 0)
    assert w.load() == [] and not w.failed_loads


def test_w1_load_part_twice_gives_the_same():
    got = []
    owner = Owner({"world": {"version": 1, "parts": {"sites": {"n": 2}}}, "progression": {"parts": {"late": {"n": 7}}}})
    w = progress_save.ProgressKeeper("nowhere.json", owner, key="world", fallback="progression")
    assert w.load() == []                                                      # read once; nobody is registered yet
    assert w.load_part("sites") is False and not got, "not registered: nothing happens"
    for _ in range(2):                                                         # a new object at every join takes its piece
        mine = {}
        w.add("sites", lambda mine=mine: mine["v"], lambda v, mine=mine: (mine.__setitem__("v", v), got.append(v)))
        assert w.load_part("sites") is True
    assert got == [{"n": 2}, {"n": 2}]
    w.add("late", lambda: {"n": 7}, got.append)                                # added after load(): the fallback is asked then
    assert w.load_part("late") and got[-1] == {"n": 7}
    assert w.load_part("never") is False and w.load_part("sites") is True
    w.add("bad", lambda: 1, lambda v: 1 / 0)
    w._stored["bad"] = {"kept": 1}
    assert w.load_part("bad") is False and w.failed_loads == {"bad"}, "a failure is noted as in load()"
    assert w.snapshot()["parts"]["bad"] == {"kept": 1}, "and its value stays in the file"
    w.add("bad", lambda: {"new": 1}, lambda v: None)                           # the next join's object can take it
    assert w.load_part("bad") is True and not w.failed_loads and w.snapshot()["parts"]["bad"] == {"new": 1}
    w.drop("sites")
    assert "sites" not in w._parts and w.snapshot()["parts"]["sites"] == {"n": 2}, "dropped: its last value stays"


def test_w1_one_world_part_that_fails_stops_nothing():
    """A part that will not dump keeps its last value and stops nothing: a world part, and (since the review of 23 December
    2026) a character part too. Before that the character's register raised, and the Keeper stopped ALL saving of the run."""
    owner = Owner({"world": {"version": 1, "parts": {"bad": {"last": 1}}}})
    w = owner.world_parts = progress_save.ProgressKeeper("nowhere.json", owner, key="world", fallback="progression")
    w.add("bad", lambda: 1 / 0, lambda v: None)
    w.add("not json", lambda: {1, 2}, lambda v: None)
    w.add("good", lambda: {"ok": True}, lambda v: None)
    w.load()
    assert w.snapshot()["parts"] == {"bad": {"last": 1}, "good": {"ok": True}}
    owner.data["progression"] = {"version": 1, "parts": {"bad": {"last": 2}}}
    c = owner.progress = progress_save.ProgressKeeper("nowhere.json", owner)
    c.add("bad", lambda: 1 / 0, lambda v: None)
    c.add("good", lambda: {"ok": 1}, lambda v: None)
    c.load()
    assert c.snapshot()["parts"] == {"bad": {"last": 2}, "good": {"ok": 1}} and c.failed_dumps == {"bad"} and not owner.stopped
    c.add("bad", lambda: {"now": 3}, lambda v: None)                           # it works again: it is saved again
    assert c.snapshot()["parts"]["bad"] == {"now": 3} and not c.failed_dumps
    w.save()                                                                   # asks its owner, writes nothing itself
    assert owner.requested and not os.path.exists("nowhere.json")
    owner.requested = False
    other = progress_save.ProgressKeeper("nowhere.json", owner, key="world")   # not the owner's register: asks for nothing
    other.save()
    assert not owner.requested
    newer = Owner({"world": {"version": 9, "parts": {}}})
    w = progress_save.ProgressKeeper("nowhere.json", newer, key="world")
    assert w.load() == [] and "form 9" in newer.stopped, "a world part of a newer server: nothing is saved over it"


# --- W2: the Keeper's world register ---------------------------------------------------------------------------------------
def _as_an_old_server_wrote_it(path, **more):
    """The file in the form of before 23 December 2026: "world" is an empty slot."""
    number, data = P.read(path)
    data.update({"world": {}, **more})
    P.write(number + 1, json.dumps(data, separators=(",", ":")).encode(), path)
    for end in (".before", ".new"):
        if os.path.exists(path + end):
            os.remove(path + end)
    return Path(path).read_bytes()


def test_w2_a_save_has_the_time_of_the_world_and_its_age_grows():
    with Clock() as clock:
        v = One("age", clock).join(START, 3.0)
        assert v.s.keeper.world_parts is not None and v.s.keeper.age == 0.0
        v.leave()
        world, first = v.file["world"], v.world.clock
        assert world["version"] == 1 and set(world["parts"]) == {"time", "placed"}, world
        assert first > 2.0 and world["parts"]["time"] == {"age": round(first, 1), "saved_at": round(clock.now, 1)}, (first, world)
        v.join(START, 2.0)                                                     # the same server: the clock began at 0 again
        second = v.world.clock
        assert 1.0 < second < first and v.s.keeper.age == first
        v.leave()
        assert v.file["world"]["parts"]["time"]["age"] == round(first + second, 1)
        w = One("age", clock)                                                  # a server that was started again
        assert w.s.keeper.age == round(first + second, 1), "read once, when the Keeper is made"
        w.join(START, 1.0)
        w.leave()
        age = w.file["world"]["parts"]["time"]["age"]
        assert abs(age - (first + second + w.world.clock)) < 0.11, (age, first, second, w.world.clock)
        assert not os.path.exists(w.path + P.BEFORE_SPLIT), "a file that has a world part is not copied"
        text = json.dumps(w.file)
        assert '"clock": 0.0' in text and "frame" not in text, "the file's other keys are as they were"


def test_w2_nobody_noted_writes_no_empty_player():
    with Clock() as clock:
        v = One("nobody", clock)
        k = v.s.keeper
        assert k.noted is None
        k._note_world()
        k._save()                                                              # as a save of the world alone will do (PLAN step 7)
        v.end()
        data = v.file
        assert data["players"] == {} and "1" not in data["players"], data["players"]
        assert data["world"]["parts"]["time"]["age"] == 0.0
        w = One("nobody", clock).join()                                        # and that file is a good one: a new player
        assert not w.s.keeper.stopped and w.s.keeper.here and not w.s.keeper.unsplit
        w.leave()
        assert w.file["players"]["1"]["health"]["now"] == 100.0


def test_w2_an_old_file_loads_and_is_copied_once():
    with Clock() as clock:
        v = One("old", clock).join()
        v.leave()
        had = v.file["players"]["1"]
        old = _as_an_old_server_wrote_it(v.path)
        copies = lambda: sorted(f for f in os.listdir(FOLDER) if f.startswith("old.json" + P.BEFORE_SPLIT))   # noqa: E731
        w = One("old", clock)
        assert w.s.keeper.unsplit and not w.s.keeper.stopped and w.s.keeper.age == 0.0, "no world part: a new world, no error"
        assert not copies(), "nothing is copied before something is written"
        w.join()
        assert {n: (k, c) for n, (_, k, c) in w.world.bag.slots.items()} == {row[0]: (row[1], row[2]) for row in had["bag"]}
        w.leave()
        assert copies() == ["old.json" + P.BEFORE_SPLIT] and (FOLDER / copies()[0]).read_bytes() == old
        for _ in range(2):                                                     # more saves in the same run, and a later run
            w.join()
            w.leave()
        assert "time" in w.file["world"]["parts"]
        w = One("old", clock).join()
        w.leave()
        assert copies() == ["old.json" + P.BEFORE_SPLIT] and (FOLDER / copies()[0]).read_bytes() == old, "once, and never changed"
        # somebody put the old file back: the copy that lies there is not written over
        again = _as_an_old_server_wrote_it(w.path)
        w = One("old", clock).join()
        w.leave()
        assert copies() == ["old.json" + P.BEFORE_SPLIT, "old.json" + P.BEFORE_SPLIT + "2"]
        assert (FOLDER / copies()[0]).read_bytes() == old and (FOLDER / copies()[1]).read_bytes() == again
        # the copy cannot be made: the player is saved all the same
        _as_an_old_server_wrote_it(w.path)
        real = shutil.copyfile
        shutil.copyfile = lambda *a: 1 / 0
        try:
            w = One("old", clock).join()
            w.leave()
        finally:
            shutil.copyfile = real
        assert not w.s.keeper.stopped and "time" in w.file["world"]["parts"] and len(copies()) == 2


def test_w2_the_world_is_noted_fresh_beside_an_older_player():
    """The game fell quiet: the player is written as they were then, the world as it is now (break 4 of the plan)."""
    with Clock() as clock:
        v = One("fresh", clock).join()
        k, fuel = v.s.keeper, [10]
        k.world_parts.add("fire", lambda: {"fuel_left": fuel[0]}, lambda value: None)
        v.s.health.current = 80.0
        k.before = k._snapshot()                                               # what _look takes when the line falls quiet
        assert "world" not in k.before[1], "the world is never in the copy of the player"
        v.s.health.current, fuel[0] = 55.0, 4                                  # and then the world went on
        v.s.heard_at = clock.now - P.QUIET - 1.0
        k._note()
        assert k.noted["health"]["now"] == 80.0 and k.data["world"]["parts"]["fire"] == {"fuel_left": 4}
        v.s.heard_at = clock.now
        k.before = None
        v.leave()
        assert v.file["players"]["1"]["health"]["now"] == 55.0 and v.file["world"]["parts"]["fire"] == {"fuel_left": 4}
        # the next join: the part of the join before is not asked again, and its last value stays in the file
        v.join()
        fuel[0] = 1
        assert "fire" not in k.world_parts._parts and "time" in k.world_parts._parts
        v.leave()
        assert v.file["world"]["parts"]["fire"] == {"fuel_left": 4}


def test_w2_a_world_part_that_fails_does_not_cost_the_player():
    with Clock() as clock:
        v = One("fails", clock).join()
        k = v.s.keeper
        k.world_parts.add("bad", lambda: 1 / 0, lambda value: None)
        k.world_parts.add("not json", lambda: {"a": {1, 2}}, lambda value: None)
        k.world_parts.add("good", lambda: {"ok": 1}, lambda value: None)
        v.s.health.current = 61.0
        v.leave()
        assert not k.stopped and v.file["players"]["1"]["health"]["now"] == 61.0
        assert set(v.file["world"]["parts"]) == {"time", "placed", "good"}, v.file["world"]
        v.join()
        real = k.world_parts.snapshot
        k.world_parts.snapshot = lambda: 1 / 0                                 # the whole register breaks
        v.s.health.current = 47.0
        v.leave()
        k.world_parts.snapshot = real
        assert not k.stopped and v.file["players"]["1"]["health"]["now"] == 47.0 and v.file["world"]["parts"]["good"] == {"ok": 1}
        # a part whose load raises: the join works, the value stays in the file
        number, data = P.read(v.path)
        data["world"]["parts"]["time"] = "not a row"
        P.write(number + 1, json.dumps(data).encode(), v.path)
        w = One("fails", clock).join()
        assert not w.s.keeper.stopped and w.s.keeper.world_parts.failed_loads == {"time"} and w.s.keeper.age == 0.0
        w.leave()
        assert w.file["world"]["parts"]["time"] == "not a row" and w.file["players"]["1"]["health"]["now"] == 47.0
        # a world part of a newer form: nothing is saved over it (as for a newer file)
        data["world"] = {"version": 9, "parts": {"time": {"age": 5.0}}}
        P.write(number + 9, json.dumps(data).encode(), v.path)
        text = Path(v.path).read_bytes()
        w = One("fails", clock).join()
        assert "form 9" in w.s.keeper.stopped and w.world.reports
        w.game.leave()
        w.s.keeper.close()
        assert Path(v.path).read_bytes() == text


def test_w2_a_chest_keeps_its_stats_and_what_is_worn_in_it():
    with Clock() as clock:
        v = One("chest", clock, ALTA_SAVE_WORLD="1").join()
        drops = v.s.loot
        assert drops is not None and v.s.keeper.objects is not None
        a = drops.drop({"potato": 2.0}, (START[0] + 300.0, START[1], START[2]), 0.0, "A sack")
        b = drops.drop({"pickaxe_t1": 1.0}, (START[0] + 500.0, START[1], START[2]), 90.0, "A worn pick")
        drops.boxes[b].stats = {"POI_Enemy_Bandit": 1.0}
        drops.boxes[b].extras = {"pickaxe_t1": {"worn": 0.41, "quality": "Rare"}}
        v.leave()
        rows = {row["name"]: row for row in v.file["local_world"]["containers"]}
        assert rows["A worn pick"]["stats"] == {"POI_Enemy_Bandit": 1.0} and rows["A worn pick"]["extras"] == {
            "pickaxe_t1": {"worn": 0.41, "quality": "Rare"}}
        assert "stats" not in rows["A sack"] and "extras" not in rows["A sack"], "a row without them is as it always was"
        assert "entity" not in json.dumps(rows) and str(b) not in json.dumps(rows["A worn pick"]["place"])
        for again in (False, True):                                            # the same server; one that was started again
            w = One("chest", clock, ALTA_SAVE_WORLD="1") if again else v
            w.join()
            back = {box.name: box for box in w.s.loot.boxes.values()}
            assert back["A worn pick"].stats == {"POI_Enemy_Bandit": 1.0}, again
            assert back["A worn pick"].extras == {"pickaxe_t1": {"worn": 0.41, "quality": "Rare"}}, again
            assert back["A sack"].stats == {} and back["A sack"].extras == {} and back["A sack"].holds == {"potato": 2.0}
            assert sum(1 for box in w.s.loot.boxes.values() if box.name == "A worn pick") == 1, "once"
            w.leave()


# --- W3: used-up trees and rocks are the world's ---------------------------------------------------------------------------
def _use_up(v, seconds=600.0):
    """A rock that is used up and comes back in `seconds`, a tree that is begun; three stones were gathered."""
    from ds.world import gathering
    g = v.s.gather
    assert g is not None, "ALTA_GATHER"
    g.sites[("rock", 5, 7)] = gathering.Site("rock", [], "Rock", back=v.world.clock + seconds)
    g.sites[("tree", 2, 3)] = gathering.Site("tree", [["tree", 40.0, []], ["stump", 10.0, [["wood", 2, {}]]]], "Pine")
    g.counts["stone"] = 3
    g._watch()
    return g


def _left(v, key=("rock", 5, 7)):
    site = v.s.gather.sites.get(key)
    return None if site is None or site.back is None else site.back - v.world.clock


def test_w3_a_used_up_rock_is_the_worlds_and_comes_back_with_the_file():
    with Clock() as clock:
        v = One("sites", clock, ALTA_GATHER="1").join()
        assert "gathering_sites" in v.s.keeper.world_parts._parts
        _use_up(v)
        v.play(None, 2.0)
        left = _left(v)
        assert 590.0 < left < 599.0
        v.leave()
        data = v.file
        mine, whole = data["world"]["parts"]["gathering_sites"], data["progression"]["parts"]["gathering"]
        assert set(mine) == {"sites"} and mine["sites"] == whole["sites"] and whole["counts"] == {"stone": 3}
        rock = next(row for kind, i, j, row in mine["sites"] if (kind, i, j) == ("rock", 5, 7))
        assert abs(rock["back_in"] - left) < 0.01, "seconds left, not a time of the clock"
        for again in (False, True):                                            # the same server; one that was started again
            w = One("sites", clock, ALTA_GATHER="1") if again else v
            w.join(START, 0.5)
            assert set(w.s.gather.sites) == {("rock", 5, 7), ("tree", 2, 3)} and w.s.gather.counts == {"stone": 3}, again
            assert abs(_left(w) + w.world.clock - left) < 0.01, (again, _left(w), left)      # it went on from where it was
            assert w.s.gather.sites[("tree", 2, 3)].steps == [["tree", 40.0, []], ["stump", 10.0, [["wood", 2, {}]]]]
            w.play(None, 1.5)
            left = _left(w)
            w.leave()
        assert w.file["progression"]["parts"]["gathering"]["counts"] == {"stone": 3}


def test_w3_the_worlds_sites_win_and_an_old_file_reads_as_before():
    with Clock() as clock:
        v = One("sites2", clock, ALTA_GATHER="1").join()
        _use_up(v)
        v.leave()
        number, data = P.read(v.path)
        # the two parts say different things: the world's is the one that counts for the sites, the character's for the counts
        data["progression"]["parts"]["gathering"]["sites"] = []
        data["progression"]["parts"]["gathering"]["counts"] = {"stone": 8}
        P.write(number + 1, json.dumps(data).encode(), v.path)
        w = One("sites2", clock, ALTA_GATHER="1").join(START, 0.5)
        assert set(w.s.gather.sites) == {("rock", 5, 7), ("tree", 2, 3)} and w.s.gather.counts == {"stone": 8}
        w.leave()
        # a file from before the split: only the character's part, with everything in it
        number, data = P.read(v.path)
        data["progression"]["parts"]["gathering"]["sites"] = data["world"]["parts"]["gathering_sites"]["sites"][:1]
        data["world"] = {}
        P.write(number + 1, json.dumps(data).encode(), v.path)
        w = One("sites2", clock, ALTA_GATHER="1").join(START, 0.5)
        assert len(w.s.gather.sites) == 1 and w.s.gather.counts == {"stone": 8} and not w.s.keeper.stopped
        w.leave()
        assert len(w.file["world"]["parts"]["gathering_sites"]["sites"]) == 1, "from the first save on it is the world's too"
        # a world part that cannot be read: the character's part stands, the join works, the row stays in the file
        number, data = P.read(v.path)
        data["world"]["parts"]["gathering_sites"] = {"sites": "none"}
        P.write(number + 1, json.dumps(data).encode(), v.path)
        w = One("sites2", clock, ALTA_GATHER="1").join(START, 0.5)
        assert len(w.s.gather.sites) == 1 and w.s.keeper.world_parts.failed_loads == {"gathering_sites"}
        w.leave()
        assert w.file["world"]["parts"]["gathering_sites"] == {"sites": "none"} and not w.s.keeper.stopped
        # gathering switched off for a visit: the world's sites stay in the file
        number, data = P.read(v.path)
        data["world"]["parts"]["gathering_sites"] = {"sites": data["progression"]["parts"]["gathering"]["sites"]}
        P.write(number + 1, json.dumps(data).encode(), v.path)
        w = One("sites2", clock).join(START, 0.5)
        assert w.s.gather is None and "gathering_sites" not in w.s.keeper.world_parts._parts
        w.leave()
        assert len(w.file["world"]["parts"]["gathering_sites"]["sites"]) == 1


def test_w3_without_a_saved_game_nothing_of_it_runs():
    from tests.test_trade_play import Started
    with Started(ALTA_GATHER="1") as s:
        assert s.server.keeper is None and s.server.gather is not None
        assert not [line for line in s.faults.lines if "the world's" in line], s.faults.lines


# --- step 4: the cut without moving ------------------------------------------------------------------------------------------
WORLDS = ("things", "room_bits", "life", "clock", "_plans", "_planned", "_numbers", "_last_scripted")
PLAYERS = ("bag", "reports", "reported_at", "trail", "move_body")


def _used(world):
    """Every one of the thirteen is something else than new."""
    world.things, world.room_bits, world.life, world.clock = {7: "a thing"}, 123, "life", 55.5
    world._plans, world._planned, world._numbers, world._last_scripted = [(1.0, 1, None)], 4, {100, 101}, 9
    world.bag, world.reports, world.reported_at, world.move_body = "a bag", 3, 44.0, print
    world.trail.points.append((1.0, 2.0, 3.0))
    return world


def _plain(world, names):
    return {n: (list(world.trail.points) if n == "trail" else getattr(world, n)) for n in names}


def test_cut_new_world_and_new_player_are_new_game():
    with Clock():
        for k in [k for k in os.environ if k.startswith("ALTA_")]:
            del os.environ[k]
        world = new_server().world
        world.new_game()
        fresh = _plain(world, WORLDS + PLAYERS)
        assert fresh["things"] == {} and fresh["clock"] == 0.0 and fresh["bag"] is None and fresh["trail"] == []
        before = set(vars(world))
        _used(world).new_game()
        assert _plain(world, WORLDS + PLAYERS) == fresh and set(vars(world)) == before
        things, plans, numbers, trail = _used(world).things, world._plans, world._numbers, world.trail
        world.new_player()                                                     # the player's half: the world is not touched
        assert _plain(world, PLAYERS) == _plain_of(fresh, PLAYERS)
        assert world.things is things and world._plans is plans and world._numbers is numbers and world.trail is not trail
        assert (world.clock, world.room_bits, world.life, world._planned, world._last_scripted) == (55.5, 123, "life", 4, 9)
        trail = _used(world).trail
        world.new_world()                                                      # the world's half: the player is not touched
        assert _plain(world, WORLDS) == _plain_of(fresh, WORLDS)
        assert (world.bag, world.reports, world.reported_at, world.move_body, world.trail) == ("a bag", 3, 44.0, print, trail)
        world.new_game()


def _plain_of(row, names):
    return {n: row[n] for n in names}


def test_cut_a_join_is_four_calls_in_the_order_it_always_had():
    from ds.server import DSProtocol
    order = []
    real = {name: getattr(DSProtocol, name) for name in
            ("_join_body", "_join_world", "_join_progress", "_join_windows", "step_world", "send_world_heartbeats")}

    def told(name):
        def call(self, *a, **k):
            order.append((name, bool(self.world_ready)))
            return real[name](self, *a, **k)
        return call
    for name in real:
        setattr(DSProtocol, name, told(name))
    try:
        with Clock() as clock:
            v = One("cut", clock, ALTA_GATHER="1", ALTA_TRADE="1")
            assert not order, "nothing of a join runs before a game is there"
            v.join(START, 0.0)
            first = [name for name, _ in order]
            assert first[:6] == ["_join_body", "_join_world", "_join_progress", "_join_windows",
                                 "send_world_heartbeats", "step_world"], first
            assert [ready for _, ready in order[:6]] == [False, False, False, False, True, True], "ready after the four"
            assert v.s.loot is not None and v.s.trade is not None and v.s.gather is not None and v.s.giver is not None
            assert v.world.room_bits is not None and v.world.things and v.world.bag is not None
            stepped = v.s._stepped_at
            v.play(START, 0.5)
            assert v.s._stepped_at > stepped and v.world.clock > 0.4 and first.count("_join_body") == 1
            assert [name for name, _ in order].count("step_world") == [name for name, _ in order].count("send_world_heartbeats")
            v.leave()
            del order[:]
            v.s.send_world_heartbeats(clock.now + 5.0)                         # nobody is in: the world stands still, as before
            assert [name for name, _ in order] == ["send_world_heartbeats"] and v.s._stepped_at is None
            clock_was = v.world.clock
            v.join(START, 0.0)                                                 # the second join is cut the same way
            assert [name for name, _ in order][1:5] == ["_join_body", "_join_world", "_join_progress", "_join_windows"]
            assert v.world.clock < clock_was, "and the world is still built anew at every join (stage 1)"
            v.leave()
    finally:
        for name, function in real.items():
            setattr(DSProtocol, name, function)


# --- K: the world is started once and kept over the joins (ALTA_WORLD_START=1; stage 2 of the plan) ----------------------
# Offline proof only. Whether the real game takes a kept thing in a second connection is NOT SEEN (PLAN step 9).
KEPT = {"ALTA_WORLD_START": "1"}
WORLD = ("barrel@300,0,0;vendor_outpost+@650,450,0;bandit_bow+@1700,300,0,180;horse@-500,300,0;"
         "loot_container_chest_small@200,200,0")
CAMP = {"ALTA_TRADE": "1", "ALTA_STORAGE": "1", "ALTA_STATIONS": "1", "ALTA_THROW": "1", "ALTA_JOBS": "1", "ALTA_MAIL": "1",
        "ALTA_HARVESTING": "1"}                          # parts that hang on the kept world
FAR = "vendor_outpost+@650,450,0;bandit_bow+@1700,300,0,180"      # nothing stands where a campfire goes
MOVERS = ("bow",)                                        # of WORLD: he strolls, so his place is another at another time


class Records:
    """Every record of every world message as its bits, by connection:
    [(the connection's frame, {entity: (bits, bytes)}, {entities whose script data went in it})]."""

    def __enter__(self):
        self.real, self.by = producer.WorldStateProducer._fit, {}
        seen = self

        def fit(prod, entities, frame, room):
            chosen, records = seen.real(prod, entities, frame, room)
            seen.by.setdefault(id(prod), (prod, []))[1].append(
                (frame, {n: (r.num_bits, r.to_bytes()) for n, r in records.items()}, {e.entity_id for e in prod.sent.data}))
            return chosen, records
        producer.WorldStateProducer._fit = fit
        return self

    def __exit__(self, *_):
        producer.WorldStateProducer._fit = self.real

    def connections(self):
        return [rows for _prod, rows in self.by.values() if len(rows) > 5]      # in the order they came

    @staticmethod
    def of(rows, number):
        """{frame: bits} of one entity, and the frames its script data went in."""
        return {f: r[number] for f, r, _ in rows if number in r}, [f for f, _, data in rows if number in data]


class Seeded:
    """Whoever makes a Random without a seed gets seed 1, 2, 3, ... (as the byte check does): two servers that make the
    same things in the same order then make them alike, down to a shopkeeper's clothes."""

    def __enter__(self):
        import random
        self.real, count = random.Random, [0]

        class Counted(self.real):
            def __init__(me, seed=None):
                if seed is None:
                    count[0] += 1
                    seed = count[0]
                super().__init__(seed)
        random.Random = Counted
        random.seed(7)
        return self

    def __exit__(self, *_):
        import random
        random.Random = self.real


def _alone(v, seconds, step=0.5):
    """Nobody is in: the server's own timer goes on (ds/play.py calls send_world_heartbeats all the time)."""
    for _ in range(int(seconds / step)):
        v.clock.now += step
        assert v.s.send_world_heartbeats() == 0, "nothing is sent to a game that is not there"


def _bag(v):
    out = {}
    for _, key, n in v.world.bag.slots.values():
        out[key] = out.get(key, 0) + n
    return out


def _saved_bag(v):
    out = {}
    for row in v.file["players"]["1"].get("bag", ()):
        out[row[1]] = out.get(row[1], 0) + row[2]
    return out


def test_k1_a_second_join_does_not_rebuild_the_world():
    from ds.world import combat as C, kept, loot as L
    real, made = (L.from_env, C.from_env), []
    L.from_env = lambda *a, **k: (made.append("loot"), real[0](*a, **k))[1]
    C.from_env = lambda *a, **k: (made.append("combat"), real[1](*a, **k))[1]
    try:
        with Clock() as clock:
            v = One("k1", clock, ALTA_SPAWNS=WORLD, ALTA_TRADE="1", **KEPT)
            s, world = v.s, v.world
            assert s.keep_world and not s.world_started and isinstance(world, kept.World)
            v.join()
            assert s.world_started and made == ["loot", "combat"], made

            def parts():
                return (s.loot, s.trade, s.trade.placing, s.trade.shops, s.trade.crafting, s.combat, s.combat.bandits, s.prey)
            first, things, numbers, dict_was = parts(), dict(world.things), set(world._numbers), world.things
            assert all(p is not None for p in first[:7]) and len(things) >= 5, first
            giver, anim, clock_was = s.giver, s.body_anim, world.clock
            v.play(seconds=2.0)
            v.leave()
            for goodbye in (True, False, False):             # after a goodbye, and twice with none at all
                v.join()
                assert s.world is world and made == ["loot", "combat"], "the world is not made a second time"
                assert all(a is b for a, b in zip(parts(), first)), "its parts are the same objects"
                assert all(world.things.get(n) is t for n, t in things.items()), "its things are the same, under the same numbers"
                assert world.things is not dict_was, "a new dict: the windows of the join before know that it is over"
                assert world._numbers >= numbers and world.clock >= clock_was, "no number is given twice, the clock never goes back"
                assert s.giver is not giver and s.body_anim is not anim, "the player's own part is new at every join"
                assert s.loot.giver is s.giver and s.trade.giver is s.giver and s.combat.anim is s.body_anim, "and the world has it"
                assert s.combat.own_shot is None and s.combat.tracer is None, "what a join hangs on the fight is made anew"
                assert world.someone_in and world.visited and world.planning_for is None
                giver, anim, clock_was, dict_was = s.giver, s.body_anim, world.clock, world.things
                v.play(seconds=1.0)
                assert world.clock > clock_was and s.world_errors == 0, s.world_errors
                if goodbye:
                    v.leave()
                    assert not world.someone_in
            v.leave()
    finally:
        L.from_env, C.from_env = real


def _two_joins(name, **env):
    with Clock() as clock, Records() as records:
        v = One(name, clock, ALTA_SPAWNS=WORLD, **env)
        v.join(seconds=2.0)
        v.leave()
        v.join(seconds=3.0)
        things = {n: t.key for n, t in v.world.things.items()}
        assert v.s.world_errors == 0
        v.leave()
        return records.connections(), things


def test_k2_a_kept_thing_goes_to_the_second_game_in_full():
    """The judge of step 6c. What the SECOND game is sent of every kept thing, bit for bit: the same as the first game was
    sent of it at the same frame of its connection, and the same as a server WITHOUT the switch sends after it built the
    world anew (today's proven way). Its script data goes out again, in the same frame."""
    (first, second), things = _two_joins("k2a", **KEPT)
    (_, rebuilt), things_rebuilt = _two_joins("k2b")
    assert things == things_rebuilt and len(things) >= 11, (things, things_rebuilt)
    with_data = 0
    for number, key in sorted(things.items()):
        a, a_data = Records.of(first, number)
        b, b_data = Records.of(second, number)
        c, c_data = Records.of(rebuilt, number)
        assert b and min(b) == min(a) == min(c), (key, "comes in the same frame of its connection", min(a), min(b or [0]), min(c))
        assert sorted(b) == sorted(c), (key, "and in every frame the rebuilt one comes in")
        assert a_data == b_data == c_data, (key, "its script data goes out again, once, in the same frame", a_data, b_data, c_data)
        with_data += bool(b_data)
        if key in MOVERS:
            continue                                         # he walked on while the first game was there: another place
        assert all(b[f][0] == c[f][0] for f in b), (key, "every record as long as the rebuilt one's")
        assert not [f for f in a if a[f] != b[f]], (key, "as the first game got it", [f for f in a if a[f] != b[f]][:5])
        # A person's clothes are drawn when he is made: the kept one has his own, the rebuilt one others (his script data).
        differs = [f for f in b if b[f] != c[f] and f not in b_data]
        assert not differs, (key, "as a world built anew sends it", differs[:5])
    assert with_data >= 8, with_data


def test_k2_a_thing_that_came_later_is_dated_right_in_every_connection():
    """Break 7: a thing that is put into a kept world in its second join is built in the world's frames (kept._Ahead), and
    is shown again in a third. The game must read the same of it as of one that was there from the start: the frames since
    it came, counted from 0 in every connection."""
    from ds.world import spawns

    with Clock() as clock, Records() as records:
        v = One("k2c", clock, ALTA_SPAWNS="barrel@300,0,0", **KEPT)
        v.join(seconds=2.0)
        v.leave()
        v.join(seconds=1.0)
        world = v.world
        assert world.frames_ahead > 100, "the second join: the world's frames are ahead of the connection's"
        one, = spawns.parse_spawns("barrel@900,0,0", world.start)
        came_at = world.producer.frame_index + 1
        late = world.add_thing(one)
        assert late.join is None and late.entity.appear_frame == came_at, (late.entity.appear_frame, came_at)
        v.play(seconds=1.0)
        v.leave()
        assert late.number in world.things, "the world's own thing stays when the game leaves"
        v.join(seconds=2.0)
        assert world.things[late.number] is late and late.entity.appear_frame == 1 and v.s.world_errors == 0
        v.leave()
    _, second, third = records.connections()
    old = min(n for n in second[0][1] if n >= 100)       # the barrel of the start
    for rows, number, came in ((second, old, 1), (second, late.number, came_at), (third, old, 1), (third, late.number, 1)):
        read = _read_all(rows, number)
        assert len(read) > 20 and min(read) - came <= 2, (number, came, min(read))
        for frame, (entity, since, moved) in read.items():
            assert entity == number and since == frame - came, ("frames since it came", number, frame, came, since)
            assert moved is None or 0 <= moved <= since + 1, ("frames since it was put there", number, frame, moved)
    in_2nd_old, in_2nd_late, in_3rd_old, in_3rd_late = (_read_all(rows, n) for rows in (second, third) for n in (old, late.number))
    moved_by_age = {since: moved for _, since, moved in in_2nd_old.values()}
    same = [(since, moved, moved_by_age[since]) for _, since, moved in in_2nd_late.values() if since in moved_by_age]
    assert len(same) > 10 and all(a == b for _, a, b in same), same[:5]
    assert sorted(in_3rd_late) == sorted(in_3rd_old)
    assert all(in_3rd_late[f][1:] == in_3rd_old[f][1:] for f in in_3rd_old), "shown again, both read alike"


def _read_record(record):
    """(entity, frames since it came, frames since it moved or None) of one record without script data, as the game
    reads it (producer.decode_message)."""
    from ds.unreal.bitio import BitReader
    bits, data = record
    r = BitReader(data, bits)
    assert r.read_bit() == 1
    number = r.read_bits(32)
    assert r.read_bit() == 0, "not leaving"
    mask, since, moved = r.read_bits(3), None, None
    if mask & 1:
        since = producer.read_packed_u32(r)
        r.read_bits(r.read_bits(8 * (r.read_bit() + 1)))
    if (mask >> producer.MOVEMENT_BUCKET) & 1 and r.read_bit():
        moved = producer.read_packed_u32(r)
    return number, since, moved


def _read_all(rows, number):
    return {frame: _read_record(records[number]) for frame, records, data in rows if number in records and number not in data}


def _a_first_visit(name, early=False, **env):
    """Everything the server sends in a first visit: walking, a gift, a shot, being hurt and going down."""
    with Seeded(), Clock() as clock:
        v = One(name, clock, **env)
        if early:
            assert v.s.start_world_early() and v.s.world_started and len(v.world.things) >= 2
        clock.random.seed(3)
        v.join(START, 3.0)
        v.s.giver.try_give("potato", 2)
        v.play(None, 1.0, 27)
        for n in range(1, 13):
            v.play((START[0] + 300 * n, START[1], START[2] + 5), 0.4, *(() if n % 4 else (0,)))
        v.world.apply_damage(30.0)
        v.play(None, 1.0)
        v.world.apply_damage(500.0)
        v.play(None, 6.0)
        sent = list(v.s.transport.to(v.game.addr))
        shape = sorted((n, t.key, tuple(round(p) for p in t.place)) for n, t in v.world.things.items())
        assert v.s.world_errors == 0
        v.leave()
        return sent, shape


_visits: dict = {}


def _first_visit_bytes(early=False, **env):
    """(packets, a number for all of them, a number for the things) of _a_first_visit in a process of its own: what a
    server draws by chance (a shopkeeper's clothes) depends on everything that was made in the process before it, so two
    visits can only be compared when each one is the first of its process. The byte check does the same."""
    import hashlib
    import subprocess
    key = json.dumps([early, env], sort_keys=True)
    if key not in _visits:
        out = subprocess.run([sys.executable, os.path.abspath(__file__), "--first-visit", key], capture_output=True, text=True,
                             timeout=110, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"})
        assert out.returncode == 0, out.stderr[-1500:]
        _visits[key] = tuple(out.stdout.split()[-3:])
    return _visits[key]


def _first_visit_main(key):
    import hashlib
    early, env = json.loads(key)
    sent, shape = _a_first_visit("first-visit", early, **env)
    h = hashlib.sha256()
    for data in sent:
        h.update(len(data).to_bytes(4, "little") + data)
    print(len(sent), h.hexdigest()[:24], hashlib.sha256(repr(shape).encode()).hexdigest()[:12])


def test_k3_the_first_join_sends_the_same_bytes_with_the_switch_on():
    """Break 20. Three worlds: the small one of these tests; the normal start with its wildlife, bandits and loot; and
    that with the parts of the camp on. Each time: every packet of the first visit is the same with the switch on."""
    from ds import normal_start as N
    usual = {"ALTA_SPAWNS": N.TEST_THINGS, "ALTA_WILDLIFE": "doe*10", "ALTA_LOOT": "around"}
    for n, env in enumerate(({}, usual, {**usual, **CAMP})):
        off, on = _first_visit_bytes(**env), _first_visit_bytes(**env, **KEPT)
        assert int(off[0]) > 200 and on == off, (n, "packets, their bytes, the things", on, off)


def test_k4_what_a_join_planned_and_made_goes_with_it():
    """Breaks 4 and 17. A plan and a thing made while a join is built are that join's; a plan such a plan makes is too.
    They never run and never stand once the game is gone. What the world planned and made itself stays and runs."""
    from ds.world import spawns
    with Clock() as clock:
        v = One("k4", clock, ALTA_SPAWNS=WORLD, ALTA_TRADE="1", ALTA_JOBS="1", ALTA_MAIL="1", ALTA_THROW="1", ALTA_HORSES="1",
                ALTA_MOUNTS="1", **KEPT)
        v.join()
        s, world = v.s, v.world
        ran, plans_first = [], len(world._plans)
        world_things = {n for n, t in world.things.items() if t.join is None}
        assert len(world_things) >= 11

        def again(who):
            ran.append(who)
            world.at(world.clock + 1.0, lambda: again(who))
        world.planning_for = True                            # as while a join is built
        world.at(world.clock + 2.0, lambda: again("join"))
        one, = spawns.parse_spawns("barrel@1200,0,0", world.start)
        of_join = world.add_thing(one)
        world.planning_for = None
        world.at(world.clock + 2.0, lambda: again("world"))
        own = world.add_thing(spawns.parse_spawns("barrel@1500,0,0", world.start)[0])
        assert of_join.join is True and own.join is None
        v.play(seconds=3.5)
        assert ran.count("join") == 2 and ran.count("world") == 2, ran       # while the game is in, both run
        marked = sum(1 for plan in world._plans if plan[3] is not None)
        assert marked >= 1
        # a thrown tomahawk that lies there is the thrower's: at the leave it is in the saved backpack, not in the world
        from ds.world import throwing as TH
        hawks = _bag(v).get("tomahawk_t1", 0)
        s.throwing._lie("tomahawk_t1", TH.THROWN["tomahawk_t1"], (START[0] + 400.0, START[1], START[2]), None, False)
        (lies,) = s.throwing.lying
        assert lies.number in world.things and world.things[lies.number].join is None
        v.leave()
        assert _saved_bag(v).get("tomahawk_t1", 0) == hawks + 1, (_saved_bag(v), hawks)
        assert lies.number not in world.things and not s.throwing.lying and s.throwing.stale
        assert of_join.number not in world.things and own.number in world.things
        assert not [t.key for t in world.things.values() if t.join is not None], "nothing of the join stands"
        assert not [p for p in world._plans if p[3] is not None], "nothing of the join is planned"
        assert world_things <= set(world.things), "everything of the world stands"
        ran.clear()
        _alone(v, 5.0)
        assert "join" not in ran and ran.count("world") >= 4, ran
        counts = []
        for _ in range(3):                                   # no plan of a join piles up over the joins
            v.join(seconds=1.0)
            counts.append(sum(1 for plan in world._plans if plan[3] is not None))
            v.leave()
        assert counts[0] == counts[1] == counts[2], counts
        assert "join" not in ran and s.world_errors == 0 and plans_first >= 0


def test_k5_a_leave_in_the_middle_costs_nothing_and_doubles_nothing():
    """Breaks 2, 3 and 5. A craft job that was running at the leave: its materials are in the saved backpack once, and no
    product comes later. A campfire that was put up: it stands on, once, and is not in the backpack as well. The next
    game has the peace of one who has only just come. And a new run of the server finds the same in the file."""
    from ds.world import bandits as B
    with Clock() as clock:
        v = One("k5", clock, ALTA_SPAWNS=FAR, ALTA_TRADE="1", **KEPT)
        v.join()
        s, world = v.s, v.world

        def say(text, seconds=0.5):
            said = s._command(text)
            v.play(seconds=seconds)
            return said
        say("/clearinventory")
        for what in ("/give stone 40", "/give timber_base 80"):
            assert not say(what, 1.0).startswith("Not done"), what
        assert say("/craft campfire").startswith("Making 1 Campfire")
        v.play(seconds=12.0)
        assert _bag(v).get("processing_station_campfire") == 1, _bag(v)
        assert say("/place campfire").startswith("Campfire is up")
        (fire,) = s.trade.placing.up
        the_fire, have = world.things[fire], _bag(v)
        assert "processing_station_campfire" not in have
        assert say("/craft campfire").startswith("Making 1 Campfire") and s.trade.crafting.job is not None
        assert _bag(v) != have, "the materials are out of the backpack while it is made"
        crafting = s.trade.crafting
        v.leave()
        assert _saved_bag(v) == have, ("the materials once, and no campfire: it stands", _saved_bag(v), have)
        assert crafting.job is None and s.trade.crafting is crafting
        assert len(v.file["local_world"]["camp"]) == 1, v.file["local_world"]
        _alone(v, 60.0)
        assert world.things.get(fire) is the_fire and list(s.trade.placing.up) == [fire]
        v.join()
        assert _bag(v) == have and list(s.trade.placing.up) == [fire] and world.things.get(fire) is the_fire
        peace = s.combat.bandits.peace_until
        assert peace is not None and peace >= world.joined_at + B.ARRIVING - 1.0, (peace, world.joined_at, world.clock)
        v.play(seconds=15.0)
        assert _bag(v) == have, ("no product of the job of the join before", _bag(v))
        assert sum(1 for t in world.things.values() if t.key == the_fire.key) == 1 and s.world_errors == 0
        # the same in a later join: the trade is the world's own, never "the trade of the game before" (break 2)
        assert say("/craft campfire").startswith("Making 1 Campfire") and _bag(v) != have
        v.leave()
        assert _saved_bag(v) == have, ("the materials of a job in a second join, once", _saved_bag(v), have)
        file_fire = v.file["local_world"]["camp"]
    with Clock() as clock:                                   # a new run of the server, the same file
        v = One("k5", clock, ALTA_SPAWNS=FAR, ALTA_TRADE="1", **KEPT)
        assert v.s.start_world_early()
        assert len(v.s.trade.placing.up) == 1, "the campfire of the file stands before anybody is there"
        v.join()
        assert _bag(v) == have and len(v.s.trade.placing.up) == 1 and v.s.world_errors == 0
        assert sum(1 for t in v.world.things.values() if t.key == the_fire.key) == 1
        v.leave()
        assert len(v.file["local_world"]["camp"]) == len(file_fire) == 1 and _saved_bag(v) == have


def _shape(v):
    return sorted((n, t.key, tuple(round(p) for p in t.place), t.entity.appear_frame, t.entity.ds_data is not None)
                  for n, t in v.world.things.items())


def test_k6_a_world_started_before_anybody_is_the_one_a_first_join_makes():
    """Step 8. Started right after the Keeper, with no game there: the same things under the same numbers, at the same
    places, coming in the same frames as when the first join makes them; and every packet of the first visit is the same
    as without the switch. Before a first visit it stands still and nothing is written."""
    from ds import normal_start as N
    usual = {"ALTA_SPAWNS": N.TEST_THINGS, "ALTA_WILDLIFE": "doe*10", "ALTA_LOOT": "around"}
    more = {**usual, **CAMP}
    with Seeded(), Clock() as clock:
        a = One("k6a", clock, **more, **KEPT)
        assert a.s.start_world_early() and a.s._first_rng is not None
        early, room_early = _shape(a), a.world.room_bits
        assert not os.path.exists(a.path), "nothing is written before anybody was there"
        _alone(a, 30.0)
        assert a.world.clock == 0.0 and not a.world.visited and _shape(a) == early and not os.path.exists(a.path)
        a.join(seconds=0)
        assert a.s._first_rng is None, "the first Random of a join went to its commands"
        assert [row for row in _shape(a) if a.world.things[row[0]].join is None] == early
        room_real = a.world.room_bits
        a.leave()
    with Seeded(), Clock() as clock:
        b = One("k6b", clock, **more, **KEPT)
        b.join(seconds=0)
        in_join = [row for row in _shape(b) if b.world.things[row[0]].join is None]
        b.leave()
    with Seeded(), Clock() as clock:
        c = One("k6c", clock, **more)
        c.join(seconds=0)
        off = _shape(c)
        c.leave()
    assert len(early) >= 15 and early == in_join, [x for x in zip(early, in_join) if x[0] != x[1]][:3]
    assert [row for row in off if row in early] == early, "and they are the things of a server without the switch"
    assert abs(room_early - room_real) <= 1500, ("OWN_BITS_USUAL is the measure of the normal start", room_early, room_real)
    for n, env in enumerate(({}, usual, more)):
        off, on = _first_visit_bytes(**env), _first_visit_bytes(early=True, **env, **KEPT)
        assert int(off[0]) > 200 and on == off, (n, "packets, their bytes, the things", on, off)


def test_k7_the_world_goes_on_with_nobody_in():
    """Step 7. After a visit the world steps by itself: its clock runs, what it planned happens, nothing is sent, the
    seconds somebody was in stand still. It is written only when something of it changed, and the player in the file
    stays byte for byte as they left. A server that hung does not jump."""
    from ds.world.npc import FRAME_SECONDS
    with Clock() as clock:
        v = One("k7", clock, ALTA_SPAWNS="barrel@300,0,0;vendor_outpost+@650,450,0;bandit_bow+@1700,300,0,180", **KEPT)
        v.join()
        s, world, ran = v.s, v.world, []
        world.at(world.clock + 100.0, lambda: ran.append(world.clock))
        v.play(seconds=1.0)
        v.leave()
        number, data = P.read(v.path)
        player, age = json.dumps(data["players"]["1"], sort_keys=True), data["world"]["parts"]["time"]["age"]
        clock_was, watched, sent = world.clock, world.watched, len(s.transport.sent)
        _alone(v, 120.0)
        v.end()
        assert 119.0 <= world.clock - clock_was <= 121.0 and world.watched == watched, (world.clock - clock_was, world.watched)
        assert len(ran) == 1 and len(s.transport.sent) == sent
        assert P.read(v.path)[0] == number, "nothing of the world changed: nothing was written"
        key = next(iter(world.placed))                       # something changes: one of the placed ones dies
        world.thing_died(world.placed[key])
        _alone(v, 61.0)
        v.end()
        number_2, data = P.read(v.path)
        assert number_2 == number + 1, (number, number_2)
        assert 0.0 <= data["world"]["parts"]["placed"][key]["dead_for"] <= 62.0, data["world"]["parts"]["placed"]
        assert json.dumps(data["players"]["1"], sort_keys=True) == player, "the player is as they left"
        assert data["world"]["parts"]["time"]["age"] >= age + 170.0, (age, data["world"]["parts"]["time"])
        before = world.clock
        clock.now += 500.0                                   # the server hung
        s.send_world_heartbeats()
        assert 0.0 < world.clock - before <= 1.0, world.clock - before
        v.join(seconds=1.0)
        assert world.frames_ahead == round(watched / FRAME_SECONDS) and world.watched > watched
        assert world.clock >= before and s.world_errors == 0
        v.leave()
        assert json.loads(json.dumps(v.file["world"]["parts"]["time"]))["age"] >= age + 170.0


def test_k7_a_fire_burns_on_and_the_next_join_does_not_set_it_back():
    """Steps 5a and 7 together. The fuel of a campfire is the world's: it burns with nobody in, the file shows it, and the
    next join (which registers the same Stations again and is handed what the register holds) leaves it as it is."""
    from ds.world import stations
    with Clock() as clock:
        v = One("k7b", clock, ALTA_SPAWNS=FAR, ALTA_TRADE="1", ALTA_STORAGE="1", ALTA_STATIONS="1", **KEPT)
        v.join()
        s = v.s

        def say(text, seconds=0.5):
            said = s._command(text)
            v.play(seconds=seconds)
            return said
        say("/clearinventory")
        for what in ("/give stone 40", "/give timber_base 80"):
            say(what, 1.0)
        assert say("/craft campfire").startswith("Making 1 Campfire")
        v.play(seconds=12.0)
        assert say("/place campfire").startswith("Campfire is up")
        assert say("/camp fuel timber_base 5").startswith("Put 5"), "fuel into the fire"
        fires = stations.of(s.trade)

        def burnt(of):
            (fire,) = of["fires"].values()
            return fire["burnt"], sum(n for _, n in fire["slots"].values())
        bag = _bag(v)
        v.leave()
        at_leave = burnt(v.file["world"]["parts"]["stations"])
        _alone(v, 120.0)
        v.end()
        in_file, live = burnt(v.file["world"]["parts"]["stations"]), burnt(fires.dump())
        assert in_file[0] > at_leave[0] + 1.0, ("the fire burned with nobody in, and the file has it", at_leave, in_file)
        assert live[0] >= in_file[0]
        v.join()
        assert stations.of(s.trade) is fires and _bag(v) == bag
        after = burnt(fires.dump())
        assert after[0] >= live[0] and after[1] == live[1], ("not set back to the file of the leave, no fuel twice", live, after)
        assert s.world_errors == 0
        v.leave()


def test_k8_an_own_entity_with_the_number_of_a_kept_thing_is_left_out():
    """Break 18. The world is made first and takes the numbers from 100; an entity of the player's own that asks for one
    of them (ALTA_EXTRA_ENTITY) is left out of the join, the thing of the world stays."""
    with Clock() as clock:
        v = One("k8b", clock, ALTA_SPAWNS=WORLD, ALTA_EXTRA_ENTITY="100", **KEPT)
        assert v.s.start_world_early() and 100 in v.world.things
        v.join()
        assert v.world.producer.entities[100] is v.world.things[100].entity and v.s.world_errors == 0
        v.play(seconds=1.0)
        v.leave()


def test_k8_a_wrong_item_and_a_part_that_cannot_be_read_stop_nothing():
    """Step 8. One wrong item of ALTA_SPAWNS and one saved part whose load raises: the world starts before anybody is
    there, the join works, the others are saved, and the row that could not be read stays in the file."""
    with Clock() as clock:
        v = One("k8", clock, ALTA_SPAWNS=WORLD, ALTA_TRADE="1", **KEPT)
        v.join()
        key = next(iter(v.world.placed))
        v.world.thing_died(v.world.placed[key])
        v.play(seconds=1.0)
        v.leave()
        was = v.file["world"]["parts"]["placed"]
        assert key in was, was
    from ds.world import kept
    real = kept.World.placed_back
    kept.World.placed_back = lambda self, saved: 1 / 0
    try:
        with Clock() as clock:
            v = One("k8", clock, ALTA_SPAWNS="no_such_thing@1,1,0;" + WORLD, ALTA_TRADE="1", **KEPT)
            assert v.s.start_world_early() and len(v.world.things) >= 11
            assert "placed" in v.s.keeper.world_parts.failed_loads
            v.join()
            v.play(seconds=1.0)
            assert v.s.world_started and not v.s.keeper.stopped and v.world.someone_in
            v.leave()
            assert v.file["world"]["parts"]["placed"] == was, "what could not be read is not written over"
            assert v.file["players"]["1"]["bag"], "and the player is saved"
    finally:
        kept.World.placed_back = real


# --- R: the review of stage 2 tries to break the kept world (23 December 2026). Offline, as the K tests -------------------
def _wrap_depth(function, seen=None, depth=0):
    """How many functions stand behind one another in a wrapped function (a wrap closes over what it wraps)."""
    import types
    seen = set() if seen is None else seen
    function = getattr(function, "__func__", function)
    if id(function) in seen or depth > 50:
        return depth
    seen.add(id(function))
    most = depth
    for cell in getattr(function, "__closure__", None) or ():
        try:
            inner = cell.cell_contents
        except ValueError:
            continue
        if isinstance(inner, (types.FunctionType, types.MethodType)):
            most = max(most, _wrap_depth(inner, seen, depth + 1))
    return most


def _wraps(s):
    """Every function that somebody hung on a part of the kept world, and how deep it is wrapped."""
    import types
    parts = {"world": s.world, "loot": s.loot, "trade": s.trade, "combat": s.combat, "prey": getattr(s, "prey", None),
             "bandits": getattr(s.combat, "bandits", None)}
    for name in ("placing", "crafting", "shops", "storage", "stations"):
        parts[name] = getattr(s.trade, name, None)
    out = {}
    for name, part in parts.items():
        for key, value in (vars(part).items() if part is not None else ()):
            if isinstance(value, (types.FunctionType, types.MethodType)):
                out[f"{name}.{key}"] = _wrap_depth(value)
            elif isinstance(value, list) and value and all(callable(x) for x in value):
                out[f"{name}.{key}[]"] = len(value)
    return out


def test_r1_six_joins_with_everything_on_pile_nothing_up():
    """Break 17 and the wraps. All switches on, the player does a little of everything (tests/test_world_save.py), and then
    comes five more times: with a goodbye, with none, with a minute of nobody in between. Nothing stands twice (job board,
    mailbox, the own animal, what was put up), nobody listens twice, no function is wrapped again, no plan of a join is
    left, the own entities and the things of the world never share a number, and what was saved is what comes back."""
    import collections
    import tests.test_world_save as S
    from ds.world import events
    faults = S.Faults()
    logging.getLogger().addHandler(faults)
    try:
        with Clock() as clock:
            S.new_process()
            v = One("r1", clock, **S.ALL, **KEPT).join()
            s, world = v.s, v.world
            S._everything(v)
            v.play(None, 1.0)
            v.leave()
            first, rows = None, []
            for turn, goodbye in enumerate((True, False, True, True, False)):
                if turn == 3:
                    _alone(v, 60.0)                          # a minute with nobody in
                v.join()
                seen, prod = S._seen(v), world.producer
                own = set(prod.entities) - set(world.things)
                row = {"keys": collections.Counter(t.key for t in world.things.values()),
                       "own": len(own), "listeners": len(events._listeners), "wraps": _wraps(s),
                       "plans": len(world._plans), "managers": len(getattr(world.life, "managers", ()) or ()),
                       "parts": (sorted(s.keeper.world_parts._parts), sorted(s.keeper.progress._parts))}
                assert all(100 <= n < 8000 for n in world.things), sorted(world.things)[-3:]
                assert all(n < 100 or n >= 8000 for n in own), sorted(n for n in own if 100 <= n < 8000)
                assert set(world.things) <= set(prod.entities), "every thing of the world is shown to this game"
                assert not [t.key for t in world.things.values() if t.entity.leaving]
                if first is None:
                    first, first_seen = row, seen
                else:
                    for name in ("own", "listeners", "wraps", "managers", "parts"):
                        assert row[name] == first[name], (turn, name, first[name], row[name])
                    grown = {k: (first["keys"].get(k, 0), n) for k, n in row["keys"].items() if n > first["keys"].get(k, 0)}
                    assert not grown, (turn, "a thing stands that did not stand before", grown)
                    assert row["plans"] <= first["plans"] + 2, (turn, first["plans"], row["plans"])
                    lost = {k: (first_seen[k], seen[k]) for k in seen
                            if seen[k] != first_seen[k] and k not in ("fuel", "carcasses", "placed", "standing")}
                    assert not lost, (turn, lost)
                    assert seen["fuel"] <= first_seen["fuel"] and set(seen["placed"]) == set(first_seen["placed"])
                rows.append(row)
                v.play(None, 2.0)
                assert s.world_errors == 0 and not s.errors, (turn, s.world_errors, s.errors)
                if goodbye:
                    v.leave()
                    assert not [t.key for t in world.things.values() if t.join is not None], "nothing of the join stands"
                    assert not [p for p in world._plans if p[3] is not None], "nothing of the join is planned"
            v.leave()
            S.new_process()
        bad = [line for line in faults.lines if "[HARVEST] off" not in line]
        assert not bad, bad[:5]
    finally:
        logging.getLogger().removeHandler(faults)


def test_r2_a_second_join_in_the_middle_of_a_fight():
    """A bandit is shooting at the player when they go (once with a goodbye, once with none). Nobody is shot at while
    nobody is in, the next game comes in with the health that was saved and with the peace of one who has only just come,
    the bandit is calm, nothing that flew is left, and after the peace the fight works again."""
    from ds.world import bandits as B
    in_the_air = {c for c in B.Bandits.fire.__code__.co_consts if hasattr(c, "co_code")}
    with Seeded(), Clock() as clock:
        v = One("r2", clock, ALTA_SPAWNS="bandit_pistol+@1700,0,0,180;bandit_bow+@1900,-300,0,180", ALTA_BANDITS="1", **KEPT)
        v.join()
        s, world = v.s, v.world
        them = s.combat.bandits
        def fight():
            for _ in range(60):
                if them.shots:
                    break
                v.play(START, 0.5)
            assert them.shots >= 1 and any(m.alert for m in them.minds.values()) and world.health.current > 0, \
                (them.shots, world.health.current, "the fight is on")
        fight()
        static = {n for n, t in world.things.items() if t.key in ("bow", "bandit")}
        assert len(static) == 2
        for goodbye in (True, False):
            shots = them.shots
            if goodbye:
                v.leave()
                saved = v.file["players"]["1"]["health"]["now"]
                things = set(world.things)
                _alone(v, 30.0)
                assert them.shots == shots, "nobody is shot at while nobody is in"
                assert set(world.things) <= things, "and nothing new flies"
            else:                                            # no goodbye, and a bullet is still in the air
                mind = next(m for m in them.minds.values() if m.alert)
                for _ in range(40):
                    if [p for p in world._plans if getattr(p[2], "__code__", None) in in_the_air]:
                        break
                    them.fire(mind, s.combat.feet(), world.clock)
                assert [p for p in world._plans if getattr(p[2], "__code__", None) in in_the_air], "a shot that will hit"
                shots, saved = them.shots, None
            v.join(seconds=0)
            if saved is None:
                saved = v.file["players"]["1"]["health"]["now"]
            assert not [p for p in world._plans if getattr(p[2], "__code__", None) in in_the_air], "it hits nobody"
            assert not any(m.alert for m in them.minds.values()), "who was after the one before has lost them"
            assert them.peace_until is None and s.combat.tracer is None and s.combat.own_shot is None
            assert abs(world.health.current - saved) < 1e-6, ("the health that was saved", world.health.current, saved)
            assert {n for n, t in world.things.items() if t.key in ("bow", "bandit")} == static, "the same two bandits"
            assert not [t.key for t in world.things.values() if "arrow" in t.key.lower()], "no arrow of the game before"
            health = world.health.current
            v.play(START, B.ARRIVING - 2.0)
            assert them.shots == shots and world.health.current == health, \
                ("the peace of one who has only just come", them.shots - shots, health, world.health.current)
            assert them.peace_until is not None and them.peace_until >= world.joined_at + B.ARRIVING - 1.0
            world.health.restore()
            them.shots = 0
            fight()                                          # and then he sees them again
            assert s.world_errors == 0 and not s.errors, (s.world_errors, s.errors)
        v.leave()


def test_r3_one_the_first_join_killed_stays_dead_and_stands_again_once():
    """A placed bandit is killed and the player goes at once. The next game finds the body (shown, dead, nobody's mind),
    it is taken away at its time, the file says for how long he is dead, and when his time is over he stands again ONCE,
    also with nobody in: dated at that moment of the world, not at the last frame of a connection that is over."""
    from ds.world import combat as C, sim
    with Clock() as clock:
        v = One("r3", clock, ALTA_SPAWNS=FAR, **KEPT)
        v.join()
        s, world = v.s, v.world
        key = "bandit_bow+@1700,300,0,180"
        body = world.placed[key]
        assert s.combat.strike(body, 1e4) and body in s.combat.dead
        v.play(seconds=0.5)
        v.leave()
        assert "dead_for" in v.file["world"]["parts"]["placed"][key]
        v.join()
        assert body in world.things and body in s.combat.dead and body in world.producer.entities, "the body lies there"
        assert body not in s.combat.bandits.minds and not s.combat.strike(body, 50.0), "and a dead man stays dead"
        assert sum(1 for t in world.things.values() if t.key == "bow") == 1
        v.play(seconds=C.BODY_STAYS + 2.0)
        assert body not in world.things, "the body is taken away at its time, in the next game too"
        assert key in world.fallen and "dead_for" in world.placed_state()[key]
        v.leave()
        dead_for = v.file["world"]["parts"]["placed"][key]["dead_for"]
        assert C.BODY_STAYS <= dead_for <= C.BODY_STAYS + 10.0, dead_for
        _alone(v, sim.RESPAWN - dead_for - 5.0)
        assert not [t for t in world.things.values() if t.key == "bow"], "not before his time"
        _alone(v, 40.0)
        (again,) = [t for t in world.things.values() if t.key == "bow"]
        assert again.number != body and again.join is None and world.placed[key] == again.number and key not in world.fallen
        assert 0 < again.entity.w_appear - world.frames_ahead <= 8, ("dated now, in the world's frames",
                                                                      again.entity.w_appear, world.frames_ahead)
        _alone(v, 61.0)
        v.end()
        assert key not in v.file["world"]["parts"]["placed"], "he stands unhurt: the file has no row for him"
        v.join(seconds=3.0)
        assert [t.number for t in world.things.values() if t.key == "bow"] == [again.number]
        assert again.number in s.combat.bandits.minds and again.number not in s.combat.dead
        assert again.number in world.producer.entities and s.world_errors == 0 and not s.errors
        v.leave()


def test_r4_a_thing_made_or_moved_with_nobody_in_is_dated_now():
    """After a visit of 20 s the connection's frames are gone and `watched` holds them. What the world makes or moves
    then is dated at that moment (frames_ahead + 1), and the next game is sent it from its own first frames on."""
    from ds.world import spawns
    from ds.world.npc import FRAME_SECONDS
    with Clock() as clock, Records() as records:
        v = One("r4", clock, ALTA_SPAWNS=WORLD, **KEPT)
        v.join(seconds=20.0)
        world = v.world
        v.leave()
        now = round(world.watched / FRAME_SECONDS)
        assert world.frames_ahead == now > 1000 and world.producer.frame_index == 0 and not world.producer.entities
        _alone(v, 5.0)
        barrel = world.add_thing(spawns.parse_spawns("barrel+@1500,0,0", world.start)[0])
        doe = world.add_thing(spawns.parse_spawns("doe+@1500,500,0", world.start)[0])
        for thing in (barrel, doe):
            assert thing.join is None and 0 < thing.entity.w_appear - now <= 12, (thing.key, thing.entity.w_appear, now)
        world.move_thing(barrel.number, (START[0] + 1400.0, START[1], START[2]))
        assert barrel.entity.moved_frame == now + 1, (barrel.entity.moved_frame, now)
        v.join(seconds=3.0)
        assert v.s.world_errors == 0 and not v.s.errors
        rows = records.connections()[-1]
        for thing in (barrel, doe):
            sent, data = Records.of(rows, thing.number)
            assert min(sent) <= thing.entity.appear_frame + 1 and len(data) == 1, (thing.key, min(sent), data)
        # /freezeai: the frames the animals stood still are the world's. The commands of the next join begin with animals
        # that walk, and must not give those frames back: every animal would jump that far along its way.
        from ds.world import animals
        assert animals.own_time.lost == 0 and v.s._command("/freezeai on")
        v.play(seconds=2.0)
        v.leave()
        v.join(seconds=1.0)
        stood = animals.own_time.lost
        assert animals.own_time.since is None and 100 <= stood <= 140, ("they walk again, from where they stood", stood)
        v.leave()
        v.join(seconds=1.0)
        assert animals.own_time.lost == stood and animals.own_time.since is None
        v.leave()
        animals.own_time.__init__()


def test_r5_the_numbers_of_the_world_step_over_the_players_own():
    """Break 18, the long run. A kept world never gives a number twice, so it counts on and on; the player's own entities
    that are made late in a join have fixed numbers from 8000 (given things), 9000 (worn things) and 9100 (letters)."""
    from ds.world import gameplay, give, mail_window, spawns
    with Clock() as clock:
        v = One("r5", clock, ALTA_SPAWNS=WORLD, **KEPT)
        v.join()
        world = v.world
        world._numbers.update(range(100, 7999))              # as after a very long run
        own = set(give.GIVEN_IDS) | set(gameplay.WORN_IDS) | set(mail_window.LETTER_IDS)
        made = [world.add_thing(spawns.parse_spawns(f"barrel@{1500 + 60 * n},0,0", world.start)[0]).number for n in range(3)]
        assert made[0] == 7999 and not set(made) & own and made[1] >= 9500, made
        v.leave()


def test_r7_what_a_job_put_there_to_hunt_goes_with_the_game_that_took_it():
    """Break 17, driven. A job is taken at the board and the player goes to its place: animals to hunt are put there, while
    the game plays (so they carry no mark of a join). At the leave they go; the next game has the job still and gets its
    own, once. The board and the job's own thing stand once in every join."""
    import collections
    import tests.test_world_save as S
    with Seeded(), Clock() as clock:                         # the same three jobs on the board every time
        S.new_process()
        v = One("r7", clock, **S.ALL, ALTA_JOBS_BOARD="1", ALTA_JOB_WINDOW="1", **KEPT).join()
        s, world = v.s, v.world

        def keys():
            return collections.Counter(t.key for t in world.things.values())
        base = keys()
        assert base["job_board"] == 1, base
        bx, by, bz = next(t.place for t in world.things.values() if t.key == "job_board")
        v.play((bx - 120.0, by, bz), 1.0)
        assert S.say(v, "/job take 1").startswith("Job taken"), "a job from the board"
        job = s.jobs.current
        place = (job.middle[0], job.middle[1], world.approximate_ground_height(job.middle[0], job.middle[1]) + 20.0)
        groups = []
        for turn in range(3):
            v.play(place, 8.0)
            hunted = sorted(s.jobs.mine)
            assert hunted and all(n in world.things for n in hunted), "something to hunt stands at the job's place"
            more = keys() - base
            shown = sum(n for key, n in more.items() if key.startswith("job_"))      # the job's own thing, for the HUD
            assert sum(more.values()) == len(hunted) + shown and shown <= 1, (turn, more, hunted)
            groups.append(hunted)
            v.leave()
            assert not [n for n in hunted if n in world.things], "what was put there to hunt is gone with the game"
            assert not keys() - base, (turn, "nothing of the job stands with nobody in", keys() - base)
            v.join()
            assert s.jobs.current is not None and s.jobs.current.title == job.title and keys()["job_board"] == 1
        assert len({n for group in groups for n in group}) == sum(len(group) for group in groups)
        assert s.world_errors == 0 and not s.errors
        v.leave()
        S.new_process()


def test_r8_a_dropped_sack_stays_an_arrow_goes_and_one_part_that_fails_stops_nothing():
    """What the player drops is the world's: the sack lies there with nobody in, is in the file once, and gives its things
    back once (also over a new run of the server). An arrow of the player's that sticks or is on the string goes with
    the game. And a part of the kept world whose joined() or whose leave raises stops neither the others nor the save."""
    from ds.world import loot as L, tracer as T
    with Clock() as clock:
        v = One("r8", clock, ALTA_SPAWNS=FAR, ALTA_TRADE="1", ALTA_TRACER="arrow", **KEPT)
        v.join()
        s, world = v.s, v.world
        assert s._command("/give stone 9").startswith("Given")
        v.play(seconds=1.0)
        slot = next(n for n, row in world.bag.slots.items() if row[1] == "stone")
        stones, boxes = _bag(v)["stone"], set(s.loot.boxes)
        s.item_moves.drop(world.bag, slot)
        (sack,) = set(s.loot.boxes) - boxes
        held = dict(s.loot.boxes[sack].holds)
        assert sum(held.values()) >= 1 and world.things[sack].join is None
        arrows = s.combat.tracer = T.Tracer(s.combat)        # an arrow that sticks, and one on the string
        stuck = arrows._make_arrow("wooden_bow", (START[0] + 300.0, START[1], START[2]), 0.0)
        arrows.arrows.append(stuck.number)
        arrows.nock("wooden_bow", 0.5)
        on_string = arrows.nocked[1]
        assert stuck.number in world.things and on_string in world.things
        v.play(seconds=0.5)
        v.leave()
        assert stuck.number not in world.things and on_string not in world.things, "the arrows went with the game"
        assert _saved_bag(v).get("stone", 0) == stones - held["stone"], "what lies in the sack is not in the backpack as well"
        assert sack in world.things and len(v.file["local_world"]["containers"]) == len(s.loot.boxes)
        _alone(v, 20.0)
        real = L.Loot.joined
        L.Loot.joined = lambda self, *a, **k: 1 / 0          # one part cannot take the next game
        try:
            v.join()
        finally:
            L.Loot.joined = real
        assert s.world_errors == 1 and world.someone_in and s.trade.giver is s.giver, "the others took it, and it is in"
        assert sack in world.things and sack in world.producer.entities and _bag(v).get("stone", 0) == stones - held["stone"]
        s.world_errors = 0
        s.loot.joined(s.giver, getattr(s.panels, "chat", None))
        s.loot.open(sack)                                    # F at the sack: its things come back, once
        v.play(seconds=3.0)
        assert _bag(v).get("stone", 0) == stones, _bag(v)
        world.end_join, real_end = (lambda: 1 / 0), world.end_join          # and one part of the leave fails
        try:
            v.leave()
        finally:
            world.end_join = real_end
        assert s.world_errors == 1 and _saved_bag(v).get("stone", 0) == stones and not s.keeper.stopped
        s._in_join = True
        s.end_join()                                         # (the test ends the join that the fault left open)
        v.join()
        assert _bag(v).get("stone", 0) == stones and s.world_errors == 1
        v.leave()
        containers = len(v.file["local_world"]["containers"])
    with Clock() as clock:                                   # a new run of the server: nothing twice
        v = One("r8", clock, ALTA_SPAWNS=FAR, ALTA_TRADE="1", ALTA_TRACER="arrow", **KEPT)
        assert v.s.start_world_early()
        v.join()
        assert _bag(v).get("stone", 0) == stones and len(v.file["local_world"]["containers"]) == containers
        assert v.s.world_errors == 0
        v.leave()


def test_r9_an_early_start_that_fails_half_way_leaves_a_whole_world_to_the_first_join():
    """Step 8, the fault. The world of a file (a campfire, a sack) is being started before anybody is there and one of
    its parts raises after the camp was put back. The server comes up, the world is empty again, and the first join
    makes it whole: the campfire once, every chest once, the backpack as it was saved."""
    from ds.world import prey
    with Clock() as clock:
        v = One("r9", clock, ALTA_SPAWNS=FAR, ALTA_TRADE="1", **KEPT)
        v.join()
        s = v.s
        for text in ("/give processing_station_campfire", "/give stone 9"):
            assert s._command(text).startswith("Given")
            v.play(seconds=1.0)
        assert s._command("/place campfire").startswith("Campfire is up")
        v.play(seconds=1.0)
        s.item_moves.drop(v.world.bag, next(n for n, row in v.world.bag.slots.items() if row[1] == "stone"))
        v.play(seconds=1.0)
        have, boxes, things = _bag(v), len(s.loot.boxes), len(v.world.things)
        v.leave()
        assert len(v.file["local_world"]["camp"]) == 1 and len(v.file["local_world"]["containers"]) == boxes
    real = prey.from_env
    prey.from_env = lambda *a, **k: 1 / 0
    try:
        with Clock() as clock:
            v = One("r9", clock, ALTA_SPAWNS=FAR, ALTA_TRADE="1", **KEPT)
            assert v.s.start_world_early() is False and not v.s.world_started and not v.world.things
            prey.from_env = real
            v.join()
            s = v.s
            assert s.world_started and len(s.trade.placing.up) == 1 and len(s.loot.boxes) == boxes
            assert len(v.world.things) == things and _bag(v) == have, "not one thing more than before the fault"
            assert s.world_errors == 0 and not s.keeper.stopped
            v.leave()
            assert len(v.file["local_world"]["camp"]) == 1 and len(v.file["local_world"]["containers"]) == boxes
            v.join()
            assert len(s.trade.placing.up) == 1 and len(s.loot.boxes) == boxes and _bag(v) == have
            v.leave()
    finally:
        prey.from_env = real


def test_r10_the_player_comes_back_where_they_were_and_the_end_of_the_server_writes_the_world():
    """The next game into a kept world comes in where the one before stood, hurt as it was. And a server that is closed
    while the world went on with nobody in (less than the minute of the world's own save) writes the world as it is
    then, and the player byte for byte as they left."""
    import math
    with Clock() as clock:
        v = One("r10", clock, ALTA_SPAWNS=FAR, **KEPT)
        v.join()
        s, world = v.s, v.world
        there = (START[0] + 600.0, START[1] - 400.0, START[2])
        v.play(there, 2.0)
        world.apply_damage(30.0)
        v.play(there, 2.0)
        v.leave()
        saved = v.file["players"]["1"]
        assert math.dist(saved["place"][:2], there[:2]) < 50.0 and saved["health"]["now"] == 70.0, saved
        _alone(v, 10.0)
        v.join(seconds=0)
        assert math.dist(world.come_in_at[:2], there[:2]) < 50.0 and world.health.current == 70.0
        v.play(there, 2.0)
        v.leave()
        player = json.dumps(v.file["players"]["1"], sort_keys=True)
        number = P.read(v.path)[0]
        key = next(iter(world.placed))
        world.thing_died(world.placed[key])
        _alone(v, 20.0)
        v.end()
        assert P.read(v.path)[0] == number, "the world's own save comes every minute, not yet"
        assert s.keeper.close()
        v.end()
        data = v.file
        assert 15.0 <= data["world"]["parts"]["placed"][key]["dead_for"] <= 25.0, data["world"]["parts"]["placed"]
        assert json.dumps(data["players"]["1"], sort_keys=True) == player, "the player is as they left"


def test_r6_everything_saves_with_the_world_kept_too():
    """W7 and W8 of tests/test_world_save.py (all switches on, a little of everything, leave and come back; the same over a
    server that was started again) with ALTA_WORLD_START=1, and W8 once more with the world started before anybody."""
    import tests.test_world_save as S
    real_all, real_one = dict(S.ALL), S.One

    class Early(One):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            assert self.s.start_world_early(), "the world of the file stands before anybody is there"
    S.ALL.update(KEPT)
    try:
        S._over("kept7", restart=False)
        S._over("kept8", restart=True)
        S.One = Early
        S._over("kept8early", restart=True)
    finally:
        S.One = real_one
        S.ALL.clear()
        S.ALL.update(real_all)


if __name__ == "__main__":
    import time
    if sys.argv[1:2] == ["--first-visit"]:                   # one visit in a process of its own, see _first_visit_bytes
        try:
            _first_visit_main(sys.argv[2])
        finally:
            shutil.rmtree(FOLDER, ignore_errors=True)
        sys.exit(0)
    bad = 0
    try:
        for name, test in [(n, t) for n, t in list(globals().items())
                           if n.startswith("test_") and (len(sys.argv) < 2 or any(a in n for a in sys.argv[1:]))]:
            t0 = time.perf_counter()
            try:
                test()
                print(f"ok   {name}  ({time.perf_counter() - t0:.1f} s)", flush=True)
            except Exception:
                bad += 1
                print(f"FAIL {name}", flush=True)
                traceback.print_exc()
    finally:
        shutil.rmtree(FOLDER, ignore_errors=True)
    print(f"failed: {bad}")
    sys.exit(1 if bad else 0)
