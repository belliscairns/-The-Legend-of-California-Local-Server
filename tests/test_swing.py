"""The swing of an axe by the game's own times (ds/world/swing.py, ALTA_SWING and its three helpers), in the whole server with a
stand-in for the game: the key, the click, the words the arms are told, when the blow lands, the sounds; what is refused;
a kept world, its file and a second join; and with the switches off every byte as in the tree the work began from.

Standalone: `python tests/test_swing.py [test_name ...]`. Times are counted in the game's messages, 30 a second."""
import json
import logging
import math
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import combat as C, foliage, producer, sound, swing, weapons  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

FIRE, SPRINT, KEY_AXE = 0, 18, 6
MAN = "bandit_pistol+@120,0,0,180"                           # in reach of the axe, straight ahead
ON = dict(ALTA_BLOWS="1", ALTA_TIERS="1", ALTA_SWING="1", ALTA_BANDITS="0", ALTA_WILDLIFE="0", ALTA_SPAWNS=MAN)
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The tree the work began from: emulator_out/swarm12/base while the copy lives beside it. After the merge there is none
# there: name one with SWING_BASE=<folder with ds and tests> (not an ALTA_ setting: it is this test's own, read here only).
BASE = os.environ.get("SWING_BASE") or os.path.join(os.path.dirname(os.path.dirname(HERE)), "base")


def axe_out(g, health=5000.0):
    """The axe comes into the hands (key 4); the man in front gets health for many blows. -> (the weapons, the man)."""
    g.play(KEY_AXE, seconds=0.2)
    g.play(seconds=1.4)
    a = g.server.body_anim
    assert a.held.word == "Axe" and a.ready, (a.slot, a.slots)
    man = next((t for t in g.server.world.things.values() if t.key == "bandit"), None)
    if man is not None:
        man.health = health
    return a, man


def watch(g, frames, down=lambda i: (), man=None, each=None):
    """So many messages; `down(i)` gives the buttons of message i. -> one row for each: (hand word, way, swings, his health)."""
    a, rows = g.server.body_anim, []
    for i in range(frames):
        if each:
            each(i)
        g.play(*down(i), seconds=1 / 30)
        rows.append((a.named_values().get("HandState", "Idle"), a.more_values()["MeleeSwingDirection"], a.shots,
                     man.health if man is not None else None))
    return rows


def runs(rows, upto=None):
    """[(hand word, way, how many messages it stayed)] in order."""
    out = []
    for hand, way, *_ in rows[:upto]:
        if out and tuple(out[-1][:2]) == (hand, way):
            out[-1][2] += 1
        else:
            out.append([hand, way, 1])
    return [tuple(r) for r in out]


def hits(rows):
    """The messages in which he lost health, and how much."""
    return [(i, rows[i - 1][3] - rows[i][3]) for i in range(1, len(rows)) if rows[i][3] < rows[i - 1][3]]


def between(n, low, high):
    return low <= n <= high


def test_one_click_is_the_first_swing_and_it_lands_in_its_window():
    with Started(**ON) as g:
        a, man = axe_out(g)
        shots = a.shots
        rows = watch(g, 45, lambda i: (FIRE,) if i < 4 else (), man)             # a finger: 0.13 s
        seen = runs(rows)
        assert [r[:2] for r in seen] == [("AttackWindup", "AttackHorizR"), ("Attack", "AttackHorizR"), ("Idle", "AttackHorizR")], seen
        assert between(seen[0][2], 11, 12) and between(seen[1][2], 16, 17), seen      # READ: 10/30 + 0.034 s, then 16/30 s
        assert a.shots == shots + 1, "one click, one swing"
        (when, lost), = hits(rows)
        assert lost == 50.0 and between(when, 14, 16), (when, lost)                    # READ: from 0.467 s; the server before: 13/30
        assert not g.faults.lines, g.faults.lines
    print("one click: the wind-up 0.37 s, the attack 0.53 s from the right, the blow lands 0.47 s after the click: OK")


def test_the_window_of_the_first_swing_shuts_again():
    for turns_at, lands in ((18, True), (22, False)):                           # READ: it can hit until 0.667 s after the click
        with Started(**ON) as g:
            a, man = axe_out(g)
            real, away = g.server.combat.feed_input, [True]
            g.server.combat.feed_input = lambda pitch, yaw, *more, **kw: real(pitch, yaw + (120.0 if away[0] else 0.0), *more, **kw)
            g.play(seconds=0.1)

            def each(i):
                away[0] = i < turns_at
            rows = watch(g, 40, lambda i: (FIRE,) if i < 4 else (), man, each)
            assert bool(hits(rows)) is lands, (turns_at, hits(rows))
    print("the first swing hits who comes in front 0.6 s after the click and not who comes after 0.73 s: OK")


def test_a_button_held_down_swings_right_left_right():
    with Started(**ON) as g:
        a, man = axe_out(g)
        rows = watch(g, 100, lambda i: (FIRE,) if i < 70 else (), man)
        seen = runs(rows)
        words = [r[:2] for r in seen]
        assert words[:5] == [("AttackWindup", "AttackHorizR"), ("Attack", "AttackHorizR"), ("Attack", "AttackHorizL"),
                             ("AttackWindup", "AttackHorizR"), ("Attack", "AttackHorizR")], seen
        assert ("AttackWindup", "AttackHorizL") not in words, "the game has no wind-up from the left"
        assert between(seen[2][2], 25, 26), seen                                 # READ: the second swing is 25/30 s
        first, second, third = [i for i, _ in hits(rows)][:3]
        begins = seen[0][2] + seen[1][2]                                         # the message in which the second began
        assert between(second - begins, 15, 17), (second, begins, seen)          # READ: it hits 15/30 s into it
        assert all(lost == 50.0 for _, lost in hits(rows))
        assert rows[-1][0] == "Idle" and a.shots >= 3
    print("held: wind-up and swing from the right, a swing from the left without a wind-up (0.83 s, it hits at 0.5 s), again: OK")


def test_the_second_swing_has_a_short_window():
    for turns_at, lands in ((38, True), (48, False)):                           # the second begins at message 28; READ: 15/30 to 18/30 s
        with Started(**ON) as g:
            a, man = axe_out(g)
            real, away = g.server.combat.feed_input, [True]
            g.server.combat.feed_input = lambda pitch, yaw, *more, **kw: real(pitch, yaw + (120.0 if away[0] else 0.0), *more, **kw)
            g.play(seconds=0.1)

            def each(i):
                away[0] = i < turns_at
            rows = watch(g, 56, lambda i: (FIRE,) if i < 40 else (), man, each)
            assert ("Attack", "AttackHorizL") in [r[:2] for r in runs(rows)]
            assert bool([h for h in hits(rows) if h[0] < 54]) is lands, (turns_at, hits(rows))
    print("the second swing hits who is in front 0.33 s into it and not who comes 0.67 s into it: OK")


def test_what_is_refused():
    with Started(**ON) as g:
        a, man = axe_out(g)
        # a press before the recovery, let go before it: no second swing (READ MeleeSwing [14], [15])
        rows = watch(g, 50, lambda i: (FIRE,) if i < 4 or 10 <= i < 17 else (), man)
        assert [r[:2] for r in runs(rows)] == [("AttackWindup", "AttackHorizR"), ("Attack", "AttackHorizR"), ("Idle", "AttackHorizR")]
        assert len(hits(rows)) == 1
        # a press in the recovery, let go before the swing ends: the second swing still comes, and then no third
        rows = watch(g, 70, lambda i: (FIRE,) if i < 4 or 22 <= i < 25 else (), man)
        assert [r[:2] for r in runs(rows)] == [("AttackWindup", "AttackHorizR"), ("Attack", "AttackHorizR"), ("Attack", "AttackHorizL"),
                                              ("Idle", "AttackHorizL")], runs(rows)
        assert len(hits(rows)) == 2
        # the button goes down while the axe is still coming out of the belt and stays down: nothing begins by itself
        g.play(3, seconds=0.2)                                                   # the pistol
        g.play(seconds=1.4)
        shots = a.shots
        g.play(KEY_AXE, seconds=0.1)
        rows = watch(g, 60, lambda i: (FIRE,), man)
        assert a.held.word == "Axe" and a.ready and a.shots == shots and not hits(rows), (a.shots, shots, runs(rows))
        rows = watch(g, 40, lambda i: () if i < 3 else (FIRE,) if i < 7 else (), man)   # let go, and a new press
        assert a.shots == shots + 1 and len(hits(rows)) == 1
        assert not g.faults.lines, g.faults.lines
    print("no second swing for an early press, one for a press in the recovery, none for a button that only stays down: OK")


def tree_ahead(g, far=120.0):
    """One pine of the game's own kind `far` in front of the player, and the land around read (as tests/test_gathering.py)."""
    x, y, z = g.server.world.player.position
    mesh = "yellow_pine_med_01"
    g.server.gather.places = foliage.Places({
        "version": 1, "seed": 1, "areas": [[x, y, 20000.0, 5, "2026-12-24 12:00:00"]],
        "meshes": {mesh: {"kind": "tree", "recipe": "DCR_ResourceNode_Wood_YellowPine", "guessed": False, "extent": [300.0, 300.0, 800.0]}},
        "places": {mesh: [[x + far, y, z, 1.0]]}})


def test_a_tree_in_front_is_chopped_at_the_games_pace():
    on = dict(ON, ALTA_GATHER="1", ALTA_TRADE="1", ALTA_SWING_CHOP="1", ALTA_SPAWNS="")
    with Started(**on) as g:
        s = g.server
        assert s.gather is not None and s.body_anim.swing_gather is s.gather
        a, _ = axe_out(g)
        tree_ahead(g)
        g.say("/give axe 1", 0.3)
        worked = []
        real = s.gather.work_thing
        s.gather.work_thing = lambda *args, **kw: (worked.append(len(rows_now)), real(*args, **kw))[1]
        rows_now = []
        a_ = s.body_anim
        for i in range(86):                                                      # two chops; the second ends at message 80
            g.play(*((FIRE,) if i < 50 else ()), seconds=1 / 30)
            rows_now.append((a_.named_values().get("HandState", "Idle"), a_.more_values()["MeleeSwingDirection"], a_.shots, None))
        seen = runs(rows_now)
        assert [r[:2] for r in seen[:4]] == [("AttackWindup", "AttackHorizR"), ("AttackHit", "Horizontal"),
                                             ("AttackWindup", "AttackHorizR"), ("AttackHit", "Horizontal")], seen
        assert ("AttackWindup", "Horizontal") not in [r[:2] for r in seen] and ("AttackHit", "AttackHorizR") not in [r[:2] for r in seen]
        assert between(seen[0][2] + seen[1][2], 39, 40), seen                    # READ: 39/30 s for each chop while the button is down
        assert between(seen[0][2], 10, 11), seen                                 # READ: the hit word the moment the wind-up ends, 10/30 s
        assert len(worked) == 2 and between(worked[0], 12, 13) and between(worked[1] - worked[0], 39, 40), worked   # READ: 0.4 s
        # the button was up when the second chop ended: 19/30 s of recovery, a press in it is lost, one after it counts
        shots = a.shots
        watch(g, 8, lambda i: (FIRE,) if i < 4 else ())
        assert a.shots == shots, "a press in the recovery"
        g.play(seconds=0.3)
        watch(g, 6, lambda i: (FIRE,) if i < 4 else ())
        assert a.shots == shots + 1
        assert not g.faults.lines, g.faults.lines
    with Started(**dict(on, ALTA_SWING_CHOP="0")) as g:                          # without its switch: the plain swing, never "AttackHit"
        a, _ = axe_out(g)
        tree_ahead(g)
        rows = watch(g, 40, lambda i: (FIRE,) if i < 4 else ())
        assert [r[:2] for r in runs(rows)] == [("AttackWindup", "AttackHorizR"), ("Attack", "AttackHorizR"), ("Idle", "AttackHorizR")]
    print("a tree in front: wind-up, the chop word, the wood worked 0.4 s after the click, 1.3 s a chop; off: the plain swing: OK")


def rock_ahead(g, far=120.0):
    """One rock of the game's own kind `far` in front of the player, and the land around read."""
    with open(os.path.join(HERE, "data", "foliage_places.json"), encoding="utf-8") as f:
        mesh, row = next((k, v) for k, v in json.load(f)["meshes"].items() if v.get("kind") == "rock")
    x, y, z = g.server.world.player.position
    g.server.gather.places = foliage.Places({
        "version": 1, "seed": 1, "areas": [[x, y, 20000.0, 5, "2026-12-24 12:00:00"]],
        "meshes": {mesh: row}, "places": {mesh: [[x + far, y, z, 1.0]]}})


def pickaxe_out(g):
    said = g.server._command("/equip pickaxe")
    g.play(seconds=2.0)
    a = g.server.body_anim
    assert a.held is not None and a.held.word == "Pickaxe" and a.ready, (said, a.slot, a.slots)
    return a


def test_the_pickaxe_at_a_rock_keeps_its_own_way():
    """READ Tool_Pick: the mining hit is "AttackHit" and the way stays AttackHorizR ("Horizontal" is the axe's at a tree);
    the rock is hurt the moment the pick meets it, as the wind-up ends; 31/30 s a hit while the button is down."""
    on = dict(ON, ALTA_GATHER="1", ALTA_TRADE="1", ALTA_SWING_CHOP="1", ALTA_SPAWNS="")
    with Started(**on) as g:
        s = g.server
        a = pickaxe_out(g)
        rock_ahead(g)
        worked, rows = [], []
        real = s.gather.work_thing
        s.gather.work_thing = lambda *args, **kw: (worked.append(len(rows)), real(*args, **kw))[1]
        for i in range(80):
            g.play(*((FIRE,) if i < 40 else ()), seconds=1 / 30)
            rows.append((a.named_values().get("HandState", "Idle"), a.more_values()["MeleeSwingDirection"], a.shots, None))
        seen = runs(rows)
        assert [r[:2] for r in seen[:4]] == [("AttackWindup", "AttackHorizR"), ("AttackHit", "AttackHorizR"),
                                             ("AttackWindup", "AttackHorizR"), ("AttackHit", "AttackHorizR")], seen
        assert not [r for r in seen if r[1] in ("Horizontal", "Vertical")], seen
        assert swing._made("chop", "Pickaxe", 0.0).way == "AttackHorizR" and swing._made("chop", "Axe", 0.0).way == "Horizontal"
        assert between(seen[0][2], 10, 11) and between(seen[0][2] + seen[1][2], 31, 32), seen
        assert len(worked) == 2 and between(worked[0], 10, 11) and between(worked[1] - worked[0], 31, 32), worked
        assert not g.faults.lines, g.faults.lines
    print("the pickaxe at a rock: wind-up, the hit word with its own way AttackHorizR, the rock worked as the wind-up ends, 1.03 s a hit: OK")


def test_the_pickaxes_second_swing_has_no_delay():
    """READ Tool_Pick [92] and [25]: its second swing hits 14/30 s into it (the axe's 15/30) and is 24/30 s long."""
    with Started(**ON) as g:
        a = pickaxe_out(g)
        man = next(t for t in g.server.world.things.values() if t.key == "bandit")
        man.health = 5000.0
        rows = watch(g, 70, lambda i: (FIRE,) if i < 40 else (), man)
        seen = runs(rows)
        assert [r[:2] for r in seen[:3]] == [("AttackWindup", "AttackHorizR"), ("Attack", "AttackHorizR"), ("Attack", "AttackHorizL")], seen
        assert between(seen[0][2], 10, 11) and between(seen[1][2], 16, 17) and between(seen[2][2], 24, 25), seen
        first, second = [i for i, _ in hits(rows)][:2]
        begins = seen[0][2] + seen[1][2]
        assert between(second - begins, 14, 16), (second, begins, seen)
        plan = swing._made("second", "Pickaxe", 0.0)
        assert abs(plan.opens - 14 / 30) < 1e-9 and abs(plan.end - 24 / 30) < 1e-9, plan
        plan = swing._made("second", "Axe", 0.0)
        assert abs(plan.opens - 15 / 30) < 1e-9 and abs(plan.end - 25 / 30) < 1e-9, plan
    print("the pickaxe's second swing: 0.8 s, it hits 0.47 s into it; the axe's 0.83 s and 0.5 s: OK")


def log_or_stump(g, stage):
    """The tree in front is worked down to this stage of it ("log", "stump"), as if the chops before had been made."""
    s = g.server
    thing = next(iter(s.gather.places.around(*s.world.player.position[:2], 500.0, "tree")))
    site = s.gather.sites[("tree", thing.id, 0)]
    site.steps[:] = [step for step in site.steps if step[0] == stage]
    for step in site.steps:
        step[1] = 5000.0                                                         # it is to last through the test
    assert site.steps, stage
    return site


def test_a_log_and_a_stump_are_chopped_from_above_only_with_its_own_value():
    """READ Tool_Axe [158]-[160], [134]: "Vertical" at a lying log and a stump, and in the wind-up of the chop queued after
    such a one. Never sent before: only ALTA_SWING_CHOP=vertical sends it; with =1 the word is "Horizontal" there too."""
    for value, stage, want, far in (("vertical", "stump", "Vertical", 116.0), ("vertical", "log", "Vertical", 117.0),
                                    ("1", "stump", "Horizontal", 118.0)):
        on = dict(ON, ALTA_GATHER="1", ALTA_TRADE="1", ALTA_SWING_CHOP=value, ALTA_SPAWNS="")
        with Started(**on) as g:
            a, _ = axe_out(g)
            tree_ahead(g, far)                                                   # each its own tree: what is chopped is remembered
            g.say("/give axe 1", 0.3)
            rows = watch(g, 60, lambda i: (FIRE,) if i < 4 else ())               # one chop at the tree that stands
            assert [r[:2] for r in runs(rows)][:2] == [("AttackWindup", "AttackHorizR"), ("AttackHit", "Horizontal")], runs(rows)
            log_or_stump(g, stage)
            rows = watch(g, 130, lambda i: (FIRE,) if i < 60 else ())             # two chops, the second queued
            words = [r[:2] for r in runs(rows)]
            winds = "Vertical" if want == "Vertical" else "AttackHorizR"
            assert words[:4] == [("AttackWindup", "AttackHorizR"), ("AttackHit", want), ("AttackWindup", winds), ("AttackHit", want)], runs(rows)
            assert ("AttackHit", "Horizontal" if want == "Vertical" else "Vertical") not in words, runs(rows)
            assert not g.faults.lines, g.faults.lines
    with Started(**dict(ON, ALTA_GATHER="1", ALTA_TRADE="1", ALTA_SWING_CHOP="vertical", ALTA_SPAWNS="")) as g:
        a = pickaxe_out(g)                                                       # the pickaxe has no swing from above
        rock_ahead(g)
        rows = watch(g, 80, lambda i: (FIRE,) if i < 40 else ())
        assert not [r for r in runs(rows) if r[1] in ("Horizontal", "Vertical")], runs(rows)
        assert ("AttackHit", "AttackHorizR") in [r[:2] for r in runs(rows)], runs(rows)
    print("a stump and a log: Vertical with ALTA_SWING_CHOP=vertical, also in the queued wind-up; Horizontal with =1; never for the pickaxe: OK")


def test_no_swing_that_was_asked_for_begins_in_an_open_window():
    """OURS: a tap in the recovery asks for the second swing; when a window is open as the first ends, none begins."""
    with Started(**ON) as g:
        a, man = axe_out(g)
        shots = a.shots
        rows = watch(g, 22, lambda i: (FIRE,) if i < 4 else (), man)
        rows += watch(g, 3, lambda i: (FIRE,), man)                              # the tap in the recovery
        assert swing.plan(a).asked
        real = a.feed_input
        a.feed_input = lambda buttons, x, y, in_window=False: real(buttons, x, y, True)      # the backpack is open from now on
        try:
            rows += watch(g, 40, lambda i: (), man)
        finally:
            a.feed_input = real
        assert ("Attack", "AttackHorizL") not in [r[:2] for r in runs(rows)] and a.shots == shots + 1, (runs(rows), a.shots - shots)
        rows = watch(g, 50, lambda i: (FIRE,) if 5 <= i < 9 else (), man)        # shut again: a new press swings
        assert a.shots == shots + 2 and runs(rows)[1][:2] == ("AttackWindup", "AttackHorizR"), runs(rows)
    print("a second swing that was asked for does not begin while a window is open; after it a new press swings: OK")


def test_a_click_at_a_sprint():
    for sprint, want in (("1", "SprintAttack"), ("0", "AttackHorizR")):
        with Started(**dict(ON, ALTA_SWING_SPRINT=sprint)) as g:
            a, man = axe_out(g)
            a.feed_input((SPRINT,), 0, 127)                                      # he runs: the throttle and the sprint key
            a.feed_input((SPRINT, FIRE), 0, 127)
            rows = watch(g, 40, lambda i: (), man)
            seen = runs(rows)
            assert seen[0][:2] == ("AttackWindup", want), seen
            (when, lost), = hits(rows)
            if sprint == "1":
                # READ: 0.4 s of wind-up, then 0.366667 s of attack: the tools hand on no delay (Tool_Axe [7])
                assert between(seen[0][2], 11, 12) and seen[1][:2] == ("Attack", "SprintAttack") and between(seen[1][2], 11, 12), seen
                assert seen[2][:2] == ("Idle", "AttackHorizR"), seen             # READ Tool_Axe [214]: the way goes back
                assert lost == 60.0 and between(when, 11, 13), (when, lost)      # READ: 60 for the first axe, from 0.4 s
                plan = swing._made("sprint", "Axe", 0.0)
                assert abs(plan.opens - 0.4) < 1e-9 and abs(plan.lasts - 0.366667) < 1e-9 and abs(plan.end - 0.766667) < 1e-9, plan
            else:
                assert lost == 50.0
    print("a click at a sprint: 0.4 s wind-up, SprintAttack, 60 damage from 0.4 s; without its switch the plain swing: OK")


def test_the_sprint_swing_reaches_as_far_to_the_side_as_the_plain_one():
    """READ SprintMeleeData of every axe and pickaxe: SearchHalfAngleInDegrees 30, the plain swing's. Not 10."""
    assert swing.SPRINT_HALF == C.BLOWS["axe"].half == 30.0
    for turned, lands in ((35.0, True), (75.0, False)):
        with Started(**dict(ON, ALTA_SWING_SPRINT="1")) as g:
            a, man = axe_out(g)
            c = g.server.combat
            real = c.feed_input
            c.feed_input = lambda pitch, yaw, *more, **kw: real(pitch, yaw + turned, *more, **kw)
            g.play(seconds=0.1)
            ahead = C.facing(c.pitch, c.yaw)
            wide, narrow = C.BLOWS["axe"], C.Blow(50.0, 150.0, 10.0, 0.0, 0.2, False)
            assert bool(c.in_reach(wide, ahead)) is lands and not c.in_reach(narrow, ahead), (turned, "the test's own angle")
            a.feed_input((SPRINT,), 0, 127)
            a.feed_input((SPRINT, FIRE), 0, 127)
            assert swing.plan(a).kind == "sprint"
            rows = watch(g, 40, lambda i: (), man)
            assert ([lost for _, lost in hits(rows)] == [60.0]) is lands, (turned, hits(rows))
    print("out of a sprint the axe hits a man 35 degrees to the side, whom 10 degrees would miss, and not one 75 degrees off: OK")


class Heard:
    """What sound.play is asked for, and what melee_sound tells, with the world's clock."""

    def __init__(self, g):
        self.g, self.names, self.real = g, [], sound.play
        self.t0 = g.server.world.clock

        def play(world, name, place=None, after=0.0):
            if name and (name.startswith("AAE_Wpn_") or name.startswith("AAE_VO_Player_Attack")):
                self.names.append((round(world.clock - self.t0 + after, 2), name))
            return self.real(world, name, place, after)
        sound.play = play
        self.log = logging.Handler()
        self.log.emit = lambda record: self.names.append((round(g.server.world.clock - self.t0, 2), record.getMessage().split(": ")[1])) \
            if record.getMessage().startswith("[BLOW] sound: AAE_Wpn") else None
        logging.getLogger("ds.combat").addHandler(self.log)
        logging.getLogger("ds.combat").setLevel(logging.INFO)

    def over(self):
        sound.play = self.real
        logging.getLogger("ds.combat").removeHandler(self.log)
        return sorted(set(self.names))


def test_the_sounds_come_in_the_games_moments():
    on = dict(ON, ALTA_SOUNDS="1", ALTA_MELEE_SOUND="1", ALTA_SPAWNS="")
    for voice in ("1", "0"):
        producer.ANNOUNCED.clear()
        sound.MORE.clear()
        with Started(**dict(on, ALTA_SWING_VOICE=voice)) as g:
            a, _ = axe_out(g)
            heard = Heard(g)
            try:
                told = set()                                                     # a number is announced while a helper names it
                watch(g, 100, lambda i: (FIRE,) if i < 60 else (), each=lambda i: told.update(producer.ANNOUNCED))   # first, second, first
                got = heard.over()
            finally:
                heard.over()
            first = {}
            for t, n in got:
                first.setdefault(n, []).append(t)
            wind, right, left = first["AAE_Wpn_Axe_WindUp"], first["AAE_Wpn_Axe_Swing_R2L"], first["AAE_Wpn_Axe_Swing_L2R"]
            assert len(wind) == 2 and wind[0] == 0.0 and between(wind[1], 1.7, 1.85), got      # READ: the second swing has no wind-up
            # the first swish of a game waits for its two helpers (melee_sound.py, as before); the later ones are in time
            assert between(right[0], 0.33, 0.7) and between(right[-1], 2.05, 2.25) and len(right) == 2, got   # READ: as the attack begins
            assert len(left) == 1 and between(left[0], 1.15, 1.33), got          # READ: 0.3 s into the second (it begins at 0.9 s)
            names = [n for _, n in got]
            if voice == "1":
                assert between(first["AAE_VO_Player_AttackLight"][0], 0.33, 0.47), got
                assert between(first["AAE_VO_Player_AttackMedium"][0], 1.15, 1.33), got
                assert sound.number_of("AAE_VO_Player_AttackLight")[1] is None, "the dictionary has this one"
                assert sound.MORE["AAE_VO_Player_AttackMedium"] == 21000 and 21000 in told and 21001 not in told, sorted(told)
                assert sound.number_of("AAE_VO_Player_AttackHeavy")[1] is None, "the dictionary has this one too (5369)"
                assert list(swing.VOICES.items()) == [("AAE_VO_Player_AttackMedium", 21000)], swing.VOICES
            else:
                assert not [n for n in names if "VO_Player" in n], got
                assert not [n for n in told if 21000 <= n < 21100], "no number of this work without its switch"
            assert not g.faults.lines, g.faults.lines
    print("the wind-up sound with each wind-up only, the swish R2L with the first attack and L2R 0.3 s into the second; the grunts with their switch: OK")


def test_the_sounds_of_a_click_at_a_sprint():
    """READ Tool_Axe [110], [111], [112]: the wind-up sound and the heavy grunt at the click, the swish with the attack.
    Tool_Pick [15], [120], [121]: no wind-up sound; the medium grunt and the swish with the attack, 0.4 s after the click."""
    on = dict(ON, ALTA_SOUNDS="1", ALTA_SWING_SPRINT="1", ALTA_SWING_VOICE="1", ALTA_SPAWNS="")
    for tool in ("Axe", "Pickaxe"):
        producer.ANNOUNCED.clear()
        sound.MORE.clear()
        with Started(**on) as g:
            a = axe_out(g)[0] if tool == "Axe" else pickaxe_out(g)
            heard = Heard(g)
            try:
                a.feed_input((SPRINT,), 0, 127)
                a.feed_input((SPRINT, FIRE), 0, 127)
                assert swing.plan(a).kind == "sprint" and swing.plan(a).tool == tool
                watch(g, 40, lambda i: ())
            finally:
                got = {}
                for t, n in heard.over():                                        # when each was asked for (a later one is told again
                    got.setdefault(n, t)                                         # when its moment has come: the earliest counts)
            if tool == "Axe":
                assert got == {"AAE_Wpn_Axe_WindUp": 0.0, "AAE_VO_Player_AttackHeavy": 0.0, "AAE_Wpn_Axe_Swing_R2L": 0.4}, got
            else:
                assert got == {"AAE_VO_Player_AttackMedium": 0.4, "AAE_Wpn_Axe_Swing_R2L": 0.4}, got
            assert not g.faults.lines, g.faults.lines
    print("at a sprint: the axe's wind-up sound and heavy grunt at the click, its swish at 0.4 s; the pickaxe's grunt and swish at 0.4 s, no wind-up sound: OK")


def test_a_fault_in_here_leaves_the_swing_as_it_was():
    """OURS: whatever fails in swing.py is written in the log, and the server swings as it did without the switch."""
    with Started(**ON) as g:
        a, man = axe_out(g)
        real = swing._made

        def broken(*args):
            raise KeyError("a tool this file does not know")
        swing._made = broken
        try:
            shots = a.shots
            rows = watch(g, 45, lambda i: (FIRE,) if i < 4 else (), man)
        finally:
            swing._made = real
        seen = runs(rows)
        assert a.shots == shots + 1 and getattr(a, "swing_plan", None) is None, (a.shots, shots)
        assert any("SWING" in line and "begins" in line for line in g.faults.lines), g.faults.lines
    with Started(**dict(ON, ALTA_SWING="0")) as g:                               # the same click without the switch
        a, man = axe_out(g)
        old = watch(g, 45, lambda i: (FIRE,) if i < 4 else (), man)
        assert not g.faults.lines, g.faults.lines
    assert seen == runs(old) and hits(rows) == hits(old) and len(hits(old)) == 1, (seen, runs(old), hits(rows), hits(old))
    assert seen[0][:2] == ("AttackWindup", "AttackHorizR") and seen[1][2] == 13, seen     # 13/30 s of attack, not the game's 16/30
    print("a fault in the new swing is logged, and the swing is the old one: wind-up 10/30 s, attack 13/30 s, the blow lands: OK")


def _visit(tree, *words):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}
    env.update(PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1", ALTA_WORLD_PACKETS="24")
    out = subprocess.run([sys.executable, os.path.join(HERE, "tests", "swing_visit.py"), tree, *words], env=env, capture_output=True,
                         text=True, timeout=100)
    line = [x for x in out.stdout.splitlines() if x.startswith("BYTES ")]
    assert out.returncode == 0 and line, (out.stdout[-800:], out.stderr[-1500:])
    return line[0]


def test_a_hit_holds_the_swing_a_moment():
    """ALTA_SWING_FREEZE: 0.1 s, once in each swing, only when it meets somebody."""
    length = {}
    for freeze in ("0", "1"):
        for there in (True, False):
            with Started(**{**ON, **({} if there else {"ALTA_SPAWNS": ""}), "ALTA_SWING_FREEZE": freeze}) as g:
                a, man = axe_out(g)
                seen = runs(watch(g, 60, lambda i: (FIRE,) if i < 30 else (), man))
                assert [r[0] for r in seen[:3]] == ["AttackWindup", "Attack", "Attack"], seen
                length[freeze, there] = seen[1][2], seen[2][2]
                assert not g.faults.lines, g.faults.lines
    print("  messages of the first and the second swing:", length)
    assert length["1", False] == length["0", False] and length["0", True] == length["0", False]
    assert all(between(a - b, 2, 4) for a, b in zip(length["1", True], length["0", True])), length


def test_off_every_byte_is_as_before():
    off = _visit(HERE)
    zero = _visit(HERE, "ALTA_SWING=0", "ALTA_SWING_CHOP=1", "ALTA_SWING_SPRINT=1", "ALTA_SWING_VOICE=1", "ALTA_SWING_FREEZE=1", "ALTA_STAGGER=0")
    assert off == zero, "the three helpers do nothing without ALTA_SWING"
    if os.path.isdir(os.path.join(BASE, "ds")):
        assert _visit(BASE) == off, "two visits full of swings and hits: not the bytes of the tree the work began from"
        assert _visit(BASE, "kept") == _visit(HERE, "kept"), "the same in a kept world (ALTA_WORLD_START=1)"
        print("off: two visits send the same bytes as emulator_out/swarm12/base, to the last one: OK   ", off)
    else:
        print("off: the same bytes with the switches unset and set to 0. NOT COMPARED with the tree the work began from: there is "
              "none at", BASE, "(name one with SWING_BASE=...)   ", off)


def test_on_the_visit_differs_and_nothing_is_refused():
    assert _visit(HERE, "ALTA_SWING=1") != _visit(HERE), "the visit does not reach the swing at all"


def test_a_kept_world_its_file_and_the_second_join():
    from tests.test_rejoin import Clock
    from tests.test_world_start import One, Seeded, START
    import tests.test_world_save as S
    files = {}
    for name, more in (("on", dict(ALTA_SWING="1", ALTA_SWING_CHOP="1", ALTA_SWING_SPRINT="1", ALTA_STAGGER="1")), ("off", {})):
        with Seeded(), Clock() as clock:
            S.new_process()
            v = One("swing-" + name, clock, ALTA_WORLD_START="1", ALTA_BLOWS="1", ALTA_COMBAT="1", ALTA_PEOPLE="live,pose",
                    ALTA_BANDITS="0", ALTA_SPAWNS=MAN, **more)
            v.join(START, 2.0)
            a = v.s.body_anim
            v.play(None, 0.4, KEY_AXE)
            v.play(None, 1.4)
            v.play(None, 1.2, FIRE)                                              # he leaves in the middle of the second swing
            if more:
                assert swing.plan(a) is not None and swing.plan(a).kind == "second"
            v.leave()
            files[name] = v.file
            if not more:
                continue
            v.join(START, 2.0)                                                   # the same world, a new game
            b = v.s.body_anim
            assert b is not a and swing.plan(b) is None and getattr(b, "swing_plan", None) is None
            v.play(None, 0.4, KEY_AXE)
            v.play(None, 1.4)
            shots = b.shots
            v.play(None, 0.13, FIRE)
            plan = swing.plan(b)
            assert b.shots == shots + 1 and plan.kind == "first" and b.named_values()["HandState"] == "AttackWindup", plan
            v.play(None, 0.5)                                                    # again he leaves in the middle of a swing
            v.leave()
            S.new_process()
            env = {k: x for k, x in os.environ.items() if k.startswith("ALTA_") and k != "ALTA_SAVE"}
            w = One("swing-" + name, clock, **env)                               # the server is started again on that file
            w.join(START, 2.0)
            c = w.s.body_anim
            assert swing.plan(c) is None
            w.play(None, 0.4, KEY_AXE)
            w.play(None, 1.4)
            shots = c.shots
            w.play(None, 0.13, FIRE)
            assert c.shots == shots + 1 and swing.plan(c).kind == "first" and c.named_values()["HandState"] == "AttackWindup"
            w.leave()

    def shape(x):
        return {k: shape(v) for k, v in x.items()} if isinstance(x, dict) else type(x).__name__
    assert shape(files["on"]) == shape(files["off"]), "nothing of a swing or a stagger is written to the world's file"
    assert "swing" not in repr(files["on"]).lower() and "stagger" not in repr(files["on"]).lower()
    print("a kept world: its file has the same shape with and without; the next join and a server started again begin with a first swing: OK")


def arms_parts(g):
    """Every message with the body's scripts from now on: {script: (instance, state)}, newest last."""
    rows = []

    def spy(server, instances, body):
        out = keep(server, instances, body)
        rows.append({net: (i, st) for i, net, st in out})
        return out
    keep, swing.with_speed = swing.with_speed, spy
    return rows, lambda: setattr(swing, "with_speed", keep)


def test_the_arms_get_their_speed():
    """The owner's note 38: without the weapon's part the game's arms stop 0.1 s into the sweep of every "Attack" (THE SPEED)."""
    from ds.world.gun_arms import INSTANCE
    from tests.layout import follows
    for key, tool in ((KEY_AXE, "axe"), (KEY_AXE + 1, "pickaxe_t2"), (KEY_AXE + 1, "pickaxe_legendary_thrown")):
        env = dict(ON, ALTA_SWING_SPEED="1", ALTA_SWING_SECOND="windup", ALTA_WEAPON="rifle_lever_action," + tool, ALTA_WEAPON_MORE="1", ALTA_WEAPON_STAND_IN="1")
        with Started(**env) as g:
            rows, back = arms_parts(g)
            try:
                a = g.server.body_anim
                slot = next(n for n, k in a.slots.items() if k == tool)
                g.play({v: k for k, v in weapons.SLOT_KEYS.items()}[slot], seconds=0.2)
                g.play(seconds=1.6)
                assert a.held.word in swing.TOOLS and a.ready, (tool, a.slots, a.slot)
                part = 2798 if "thrown" in tool else 120
                first = len(rows)
                seen = runs(watch(g, 60, lambda i: (FIRE,) if i < 40 else ()))
                assert [r[:2] for r in seen[:3]] == [("AttackWindup", "AttackHorizR"), ("Attack", "AttackHorizR"), ("Attack", "AttackHorizL")], seen
                told = rows[first - 1:]
                assert len(told) >= 4 and all(part in r for r in told), (tool, "in every message, or the arms stop in the middle")
                number, state = told[-1][part]
                follows(part, state)
                body, weapon = g.server.body_entity_id or 3, (a.entity[slot], 1)
                assert state["link"] == (body, weapon, weapon) and state["var_values"][5].entity_id == a.entity[slot]
                # READ in both scripts: the state that ties the part to its weapon, "this is the weapon in the hand" under it, the arms' speed under that
                assert state["branch_value"] == ((1 << 20 | 1 << 21 | 1 << 29) if part == 2798 else (1 << 4 | 1 << 5 | 1 << 12))
                assert number == swing.SPEED_INSTANCE != INSTANCE and len({repr(r[part]) for r in told}) == 1, "never another value"
                g.play({v: k for k, v in weapons.SLOT_KEYS.items()}[1], seconds=0.2)
                g.play(seconds=1.6)
                assert a.held.word == "LeverAction" and part not in rows[-1], "with a gun in the hand it is gone"
                assert not g.faults.lines, g.faults.lines
            finally:
                back()
    with Started(**ON) as g:
        rows, back = arms_parts(g)
        try:
            axe_out(g)
            assert rows and not any(120 in r for r in rows), "off by default"
        finally:
            back()
    print("the axe's and the pickaxe's part that gives the arms their speed stands on the body with every message; off: not there: OK")


def test_the_speed_part_has_a_place_of_its_own():
    """Swarm 18, finding 67. The part stood at instance 1908 of the body, which is the fishing rod's part's too. Now it has a number
    nothing else has, it never goes where something stands already, and with ALL the owner's switches (and the lines of
    swarm17_switches.bat, which tests.support.start_file() does not read) it is on the body through a held button's swings: in the server's
    list each time, and in the game, which with ALTA_CHANGES_ONLY is told of it once and then only of what changed. For that the game here has
    to confirm what it gets (test_clothing_look.confirming): one that does not is always told everything. Offline only."""
    import re
    from ds.world import bow, buffs, changes, company, fishing_cast, gun_arms, party_frame, saddle, torch
    from tests.support import start_file
    from tests.test_clothing_look import confirming
    taken = {"bow": bow.POSE_INSTANCE, "arrow": bow.ARROW_INSTANCE, "gun arms": gun_arms.INSTANCE, "torch": torch.PART_AT,
             "lamp": torch.LAMP_AT, "torch mesh": torch.MESH_AT, "saddle": saddle.PART_INSTANCE, "fishing rod": fishing_cast.INSTANCE,
             "party": party_frame.FIRST, "party 2": party_frame.FIRST + 1, "company": company.ON_BODY, "buffs": buffs.ON_BODY}
    assert swing.SPEED_INSTANCE not in taken.values(), [k for k, v in taken.items() if v == swing.SPEED_INSTANCE]
    assert gun_arms.INSTANCE < swing.SPEED_INSTANCE < party_frame.FIRST, "among the arms' parts, below the party's"
    with open(os.path.join(HERE, "switches", "swarm17_switches.bat"), encoding="utf-8", errors="replace") as f:
        newest = dict(re.findall(r'(?m)^\s*set "(ALTA_\w+)=(.*)"\s*$', f.read()))
    # what this test is about is set here, whatever the owner's file says about it today
    env = start_file(**{**newest, "ALTA_CHANGES_ONLY": "1", "ALTA_CARRIED_CHANGED": "1", "ALTA_SWING_SPEED": "1", "ALTA_FISHING_CAST": "arms",
                        "ALTA_WEAPON": "rifle_lever_action,axe", "ALTA_BANDITS": "0", "ALTA_WILDLIFE": "0"})
    lists, has, went = [], {}, []                        # has: the body's scripts as the game has them; went: (whole?, was the part written?)

    def encode(mode, offset, end, base, listed, ended):
        short = real_encode(mode, offset, end, base, listed, ended)
        short.wrote = dict(listed), set(ended)
        return short

    def note(told, entity, ds):
        now = getattr(ds, "update", None)
        if now is not None and entity == (g.server.body_entity_id or 3):
            wrote, ended = (now.scripts, set(has) - set(now.scripts)) if now.whole else ds.wrote
            has.update(wrote)
            for i in ended:
                has.pop(i, None)
            went.append((now.whole, swing.SPEED_INSTANCE in wrote))
        return real_note(told, entity, ds)

    def spy(server, instances, body):
        out = keep(server, instances, body)
        lists.append(out)
        return out
    with confirming()(**env) as g:
        keep, swing.with_speed = swing.with_speed, spy
        real_encode, changes.encode = changes.encode, encode
        real_note, changes.Told.note = changes.Told.note, note
        try:
            a = g.server.body_anim
            slot = next(n for n, k in a.slots.items() if k == "axe")
            g.play({v: k for k, v in weapons.SLOT_KEYS.items()}[slot], seconds=0.2)
            g.play(seconds=1.6)
            assert a.held.word == "Axe" and a.ready, (a.slots, a.slot)
            first, sent, there = len(lists), len(went), []
            words = watch(g, 60, lambda i: (FIRE,) if i < 40 else (), each=lambda i: there.append(has.get(swing.SPEED_INSTANCE)))
            told = lists[first:]
            assert any(w[0] == "Attack" for w in words)
            assert there[0] is not None and there[0][0] == 120 and all(one == there[0] for one in there), "the game has it, unchanged, all along"
            assert any(not whole and not part for whole, part in went[sent:]), ("a short message left it out", went[sent:])
            assert len(told) >= 4, "the body goes out while the arms swing"
            for out in told:
                numbers = [i for i, _net, _state in out]
                assert len(set(numbers)) == len(numbers) and numbers == sorted(numbers), numbers
                assert [i for i, net, _state in out if net == 120] == [swing.SPEED_INSTANCE], "there in every one, at its own number"
            assert len({repr(next(st for _i, net, st in out if net == 120)) for out in told}) == 1, "and never another value"
            # never where something stands already (the rod's part, or anything else, at this number): the list stays as it is
            there = [(swing.SPEED_INSTANCE, 333, {"branch_bits": 79})]
            assert swing._with_speed(a, there, g.server.body_entity_id or 3) is there
            g.play({v: k for k, v in weapons.SLOT_KEYS.items()}[1], seconds=0.2)
            g.play(seconds=1.6)
            assert a.held.word == "LeverAction" and swing.SPEED_INSTANCE not in has, "with a gun in the hand the game is told that it ended"
            assert not g.faults.lines, g.faults.lines
        finally:
            swing.with_speed, changes.encode, changes.Told.note = keep, real_encode, real_note
    print("the part of the arms' speed: a number of its own (not the fishing rod's), never over something else, there with the owner's switches: OK")


if __name__ == "__main__":
    run(globals(), sort=False, end="all passed")
