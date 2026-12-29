"""Bandits that walk about (ds/world/patrol.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_patrol.py"""
import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import animals, bandits as B, patrol as W, people, producer as P  # noqa: E402
from test_combat import START, at_ease, game  # noqa: E402

ON = {"ALTA_BANDITS": "back", "ALTA_BANDITS_WALK": "1"}


class Flat:
    def __init__(self, sea=-math.inf):
        self.sea = sea

    def __call__(self, x, y):
        return START[2]

    def usable(self, x, y):
        return x > self.sea


def camp(*spawns, ground=None):
    world, fight, _, _ = game(*spawns)
    world.reports = 1
    fight.bandits = B.Bandits(fight, False, random.Random(1))
    fight.bandits.land = ground or Flat()
    return world, fight, fight.bandits, list(world.things.values())


def live(world, seconds, each=None):
    for _ in range(round(seconds * 25)):
        world.step(0.04)
        world.producer.produce_frame_bits(int(world.clock / animals.FRAME_SECONDS) + 1)
        if each:
            each()


def test_he_walks_and_stands():
    with at_ease(**ON):
        world, _, them, (man, other) = camp("bandit_pistol_t2+@1700,0,0,180", "bandit_bow+@1900,300,0,180")
        homes, far, clips, was, fast = [t.place for t in (man, other)], [0.0], set(), [man.place, 1], [0.0]

        def look():
            far[0] = max(far[0], *(math.dist(t.place[:2], h[:2]) for t, h in zip((man, other), homes)))
            frame = world.producer.frame_index
            if man.entity.stance.stroll and frame > was[1]:
                fast[0] = max(fast[0], math.dist(was[0][:2], man.place[:2]) / (frame - was[1]) / animals.FRAME_SECONDS)
                clips.add(man.entity.stance.stroll.at(frame)[2]["clip"].rsplit("_", 1)[1])
            was[:] = man.place, frame
            assert man.place[2] == START[2]
        live(world, 120.0, look)
        assert 300 < far[0] < 1.3 * W.RADIUS and 40 < fast[0] < 90, (far, fast)
        assert len(clips) == 4 and not them._faults, clips
    print("a bandit walks a few metres, stands, walks again, and stays near his place: OK")


def test_every_clip_goes_out_under_its_own_number():
    """Runs 234505 and 235940 crashed a moment after the game said where the player is: that is when the bandits begin to walk,
    and each clip went out under the number of "CLP_X.CLP_X.CLP_X.CLP_X", which the game has no clip for."""
    file = json.loads(W.MOVES_FILE.read_text(encoding="utf-8"))
    right = set()
    for word, moves in file.items():
        for key in ("idle", "walk_start", "walk", "walk_stop"):
            full = moves[key]["clip"]
            assert full.rsplit(".", 1)[1] == full.rsplit(".", 1)[0].rsplit("/", 1)[1], full
            assert people.clip_number(W.moves_of(word)[key]["clip"]) == P.ds_asset_id(full), (word, key)
            right.add(P.ds_asset_id(full))
            assert {k: v for k, v in W.moves_of(word)[key].items() if k != "clip"} == {k: v for k, v in moves[key].items() if k != "clip"}
    # the rifle's guard pose is the clip a carbine stands in without walking, which the game has shown in every run with bandits
    assert people.clip_number(W.moves_of("carbine")["idle"]["clip"]) == people.clip_number(people.STANDING["carbine"][0])
    assert W._sendable("pistol", {"idle": {"clip": "/Game/Alta/Animations/AI/Pistol/CLP_A.CLP_B", "seconds": 1.0}}) is None
    assert W._sendable("pistol", {"idle": {"clip": "/Game/Alta/Animations/AI/Pistol/CLP_A", "seconds": 1.0}}) is None
    standing = {people.clip_number(path) for path, _ in people.STANDING.values()}
    sent, real = [], P.encode_movement_bucket

    def spy(*args, **more):
        if more.get("pose") is not None:
            sent.append(more["pose"])
        return real(*args, **more)
    for walk in ("1", "0"):
        del sent[:]
        with at_ease(**{**ON, "ALTA_BANDITS_WALK": walk}):
            world, _, them, _ = camp("bandit_pistol_t2+@1700,0,0,180", "bandit_bow+@1900,300,0,180", "bandit_carbine_t3+@1900,-300,0,0",
                                     "bandit_shotgunner_t2+@2100,0,0,90")
            P.encode_movement_bucket = spy
            try:
                live(world, 60.0)
            finally:
                P.encode_movement_bucket = real
            assert not them._faults
        clips = {clip for clip, _ in sent}
        assert sent and all(0.0 <= share < 1.0 for _, share in sent)
        if walk == "1":
            assert clips <= right | standing and len(clips & right) >= 9, [f"{c:012x}" for c in clips - right - standing]
        else:
            assert clips <= standing, "without the switch nobody is sent a walking clip"
    print("walking bandits are sent the game's own clips, each under its own number; none without the switch: OK")


def test_a_shot_ends_it():
    with at_ease(**ON):
        world, fight, them, (man,) = camp("bandit_pistol_t2+@1700,0,0,180")
        while not (man.entity.stance.stroll and man.entity.stance.stroll.sent
                   and isinstance(man.entity.stance.stroll.steps[-1], W._Walk) and world.clock > man.entity.stance.stroll.steps[-1].start + 2):
            live(world, 0.2)
        fight.strike(man.number, 5.0)
        where = man.place
        assert man.entity.stance.stroll is None
        live(world, 6.0, world.health.restore)
        assert man.place == where and them.minds[man.number].alert          # he stands and aims
        live(world, B.FORGETS + 25.0, lambda: setattr(world.player, "position", (START[0] - 90_000.0, *START[1:])))
        assert not them.minds[man.number].alert and man.entity.stance.stroll and man.place != where      # calm again he goes on
        fight.strike(man.number, 1e6)
        where = man.place
        live(world, 20.0)
        assert man.place == where and man.entity.stance.stroll is None      # the dead stay
    print("who is hit stops, aims, and walks on when he has calmed down; the dead lie still: OK")


def test_they_keep_apart():
    """Four in a small place for half an hour: nobody walks through another, through the bear or through what lies about, and all of
    them still walk at the end."""
    with at_ease(**ON, ALTA_ANIMALS="wander"):
        world, _, them, men = camp("bandit_pistol_t2+@1700,0,0,180", "bandit_bow+@1900,300,0,180", "bandit_carbine_t3+@1900,-300,0,0",
                                   "bandit_shotgunner_t2+@2100,0,0,90", "bear+@2800,0,0,180", "barrel+@1500,300,0")
        bear, barrel = men.pop(-2), men.pop()
        nearest, moved = [math.inf, math.inf], {}
        for n in range(1_800):
            world.step(1.0)
            frame = world.producer.frame_index = int(world.clock / animals.FRAME_SECONDS)
            for f in range(frame, frame + 60, 12):
                spots = [m.entity.stance.stroll.at(f)[0] if m.entity.stance.stroll else m.place for m in men]
                nearest[0] = min(nearest[0], *(math.dist(a, b) for i, a in enumerate(spots) for b in spots[:i]))
                nearest[1] = min(nearest[1], *(math.dist(a[:2], barrel.place[:2]) for a in spots))
            for m, spot in zip(men, spots):
                if m.number not in moved or math.dist(moved[m.number][0], spot) > 50:
                    moved[m.number] = spot, world.clock
                m.entity.position = spot
        assert min(nearest) > 0.8 * W.CLEAR, nearest                 # (his way is looked at every 80 units)
        assert all(world.clock - when < 120 for _, when in moved.values()), moved
        assert not them._faults
    print("four bandits keep apart and never stop walking for good: OK")


def test_he_stops_for_the_player():
    with at_ease(**ON):
        world, _, _, (man,) = camp("bandit_pistol_t2+@1700,0,0,180")
        walks = lambda: man.entity.stance.stroll and isinstance(man.entity.stance.stroll.steps[-1], W._Walk) and man.entity.stance.stroll.steps[-1]
        while not (walks() and walks().far > 700 and walks().start + 4 < man.entity.stance.stroll._seconds(world.producer.frame_index)):
            live(world, 0.2)
        was = walks().far
        yaw = math.radians(man.entity.rotation[1])
        x, y, z = man.place
        world.player_moved((x + 100 * math.cos(yaw), y + 100 * math.sin(yaw), z))
        live(world, 3.0)
        assert walks() is False or walks().far < was
        assert 40 < math.dist(man.place[:2], world.player.position[:2]) < 110 or not walks()
    print("he stops when the player steps into his way: OK")


def test_where_he_stays():
    with at_ease(**ON):
        world, _, them, (man,) = camp("bandit_pistol_t2+@1700,0,0,180", ground=Flat(sea=math.inf))
        live(world, 20.0)
        assert man.entity.stance.stroll is None and man.place[:2] == (START[0] + 1700.0, START[1])       # nowhere to go
        world, _, them, (man,) = camp("bandit_pistol_t2+@1700,0,0,180", ground=Flat(sea=START[0] + 1_300.0))
        live(world, 90.0, lambda: man.place[0] > START[0] + 1_300.0 or 1 / 0)
        assert not them._faults
        world.move_thing(man.number, (START[0] + 30_000.0, START[1], START[2]), 0.0)                     # /bring: he lives there now
        live(world, 60.0)
        assert 0 < math.dist(man.place[:2], (START[0] + 30_000.0, START[1])) < 1.3 * W.RADIUS
        world, _, them, (man,) = camp("bandit_pistol_t2+@1700,0,0,180")
        world.move_thing(man.number, (START[0] + 1_700.0, START[1], START[2] + 300.0))                   # on a roof
        live(world, 20.0)
        assert man.place == (START[0] + 1_700.0, START[1], START[2] + 300.0)
    print("not into the sea, not off a roof, and round a new place when he was moved: OK")


def test_frozen_and_off():
    with at_ease(**ON):
        world, _, _, (man,) = camp("bandit_pistol_t2+@1700,0,0,180")
        live(world, 9.0)
        animals.own_time.since = world.producer.frame_index
        try:
            live(world, 1.0)
            was = man.place
            live(world, 20.0)
            assert man.place == was
        finally:
            animals.own_time.since = None
    with at_ease(**{**ON, "ALTA_BANDITS_WALK": "0"}):
        world, _, _, (man,) = camp("bandit_pistol_t2+@1700,0,0,180")
        live(world, 30.0)
        assert man.entity.stance.stroll is None and man.place == (START[0] + 1700.0, START[1], START[2])
    print("frozen he stands, and without the switch he never walks: OK")


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
    print(f"{len(tests)} tests passed")
