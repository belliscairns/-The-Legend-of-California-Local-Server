"""ALTA_SWING_WHOLE (ds/world/whole_swing.py): a pickaxe that meets the world shows the whole hit; no sprint cuts into a swing; the blow
lands when it did. Whole server, offline. Standalone: python tests/test_whole_swing.py [test_name ...]"""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import swing, whole_swing as W                         # noqa: E402
from ds.world import body_anim, chips, producer                       # noqa: E402
from tests.test_swing import FIRE, MAN, ON, SPRINT, axe_out, log_or_stump, pickaxe_out, rock_ahead, runs, tree_ahead, watch   # noqa: E402
from tests.test_trade_play import Started                           # noqa: E402

ALL = dict(ON, ALTA_GATHER="1", ALTA_TRADE="1", ALTA_SWING_CHOP="1", ALTA_SWING_SPRINT="1", ALTA_SPAWNS="", ALTA_SOUNDS="1")


def look(g, pitch):
    g.server.combat.pitch = pitch
    g.server.gather._aim = lambda: (g.server.combat.eye(), __import__("ds.world.foliage", fromlist=["x"]).facing(pitch, 0.0))


def one(tool, pitch, **more):
    """One click. -> (the runs of the hand's words, when the gathering lands, the plan)."""
    with Started(**{**ALL, **more}) as g:
        a = pickaxe_out(g) if tool == "pickaxe" else axe_out(g)[0]
        look(g, pitch)
        s, landed, rows = g.server, [], []
        real = s.gather._land
        s.gather._land = lambda *x: (landed.append(len(rows)), real(*x))[1]
        for i in range(45):
            g.play(*((FIRE,) if i < 3 else ()), seconds=1 / 30)
            rows.append((a.named_values().get("HandState", "Idle"), a.more_values()["MeleeSwingDirection"], a.shots, None))
        assert a.shots == rows[0][2], "one swing"
        assert not [x for x in g.faults.lines if "SWING" in x], g.faults.lines
        return runs(rows), landed


def test_the_pickaxe_strikes_the_ground():
    whole, landed = one("pickaxe", -70.0, ALTA_SWING_WHOLE="1")
    plain, before = one("pickaxe", -70.0)
    air, _ = one("pickaxe", 30.0, ALTA_SWING_WHOLE="1")
    assert [r[0] for r in whole[:3]] == ["AttackWindup", "AttackHit", "Idle"] and whole[1][1] == "AttackHorizR", whole
    assert 30 <= whole[0][2] + whole[1][2] <= 32, whole
    assert [r[0] for r in plain[:3]] == ["AttackWindup", "Attack", "Idle"] and plain[0][2] + plain[1][2] < 28, plain
    assert air == plain, "into thin air: the plain swing"
    assert landed == before and landed, (landed, before)
    print("a pickaxe at the ground: the whole hit, 1.03 s; it lands when it did; into the air as before: OK")


def test_the_axe_and_the_words():
    assert one("axe", -70.0, ALTA_SWING_WHOLE="1") == one("axe", -70.0), "READ: the axe never asks for the world"
    for off in ({"ALTA_SWING_WHOLE": "0"}, {"ALTA_SWING_WHOLE": "run"}, {"ALTA_SWING_WHOLE": "1", "ALTA_SWING_CHOP": "0"}):
        assert [r[0] for r in one("pickaxe", -70.0, **off)[0][:2]] == ["AttackWindup", "Attack"], off
    print("the axe as before; without the word, or without the chop, the pickaxe too: OK")


def test_somebody_in_reach_comes_first():
    with Started(**{**ALL, "ALTA_SPAWNS": MAN, "ALTA_SWING_WHOLE": "1"}) as g:
        a = pickaxe_out(g)
        man = next(t for t in g.server.world.things.values() if t.key == "bandit")
        man.health = 5000.0
        rows = watch(g, 40, lambda i: (FIRE,) if i < 3 else (), man)
        assert runs(rows)[1][0] == "Attack" and man.health < 5000.0
        assert W.meets(a) == ""
    print("a man in reach: the plain swing, and it hurts him: OK")


def sprint_swing(**more):
    """He runs, clicks and stops at once; 0.3 s after the swing he runs again. -> [(hand, movement, sprinting)] a message."""
    with Started(**{**ALL, **more}) as g:
        a, _ = axe_out(g)
        look(g, 30.0)
        a.feed_input((SPRINT,), 127, 0)
        a.feed_input((SPRINT, FIRE), 127, 0)
        rows, versions = [], []
        for i in range(60):
            g.play(seconds=1 / 30)
            a.feed_input((SPRINT,) if i > 30 else (), 127 if i > 30 else 0, 0)
            v = a.named_values()
            rows.append((v["HandState"], v["MovementState"], v["IsSprinting"]))
            versions.append(a.version)
        for i in range(1, 60):
            assert rows[i] == rows[i - 1] or versions[i] != versions[i - 1], ("the game is not told", i, rows[i - 1:i + 1])
        assert not [x for x in g.faults.lines if "SWING" in x], g.faults.lines
    return rows


def test_no_sprint_cuts_into_it():
    rows, old = sprint_swing(ALTA_SWING_WHOLE="run"), sprint_swing()
    wind = [r for r in rows if r[0] == "AttackWindup"]
    assert len(wind) >= 10 and all(r[1:] == ("Sprint", True) for r in wind), wind
    assert all(r[1] == "Stand" for r in old if r[0] == "AttackWindup"), "before: the word changed in the middle"
    again, before = next(i for i, r in enumerate(rows) if i > 25 and r[2]), next(i for i, r in enumerate(old) if i > 25 and r[2])
    assert before <= 32 and 44 <= again <= 47, (before, again)         # READ: 0.767 s of swing and 0.75 s of rest
    assert not any(r[2] for r in rows if r[0] == "Attack")
    print("the wind-up keeps the sprint, the attack and 0.75 s after it have none: OK")


def chop(words, far=120.0, tool=axe_out, ahead=tree_ahead, each=None, stage="", **more):
    """One click at a tree or a rock. -> (the runs of the hand's words, how often it was worked, the sounds, the plan)."""
    with Started(**{**ALL, "ALTA_SWING_WHOLE": words, "ALTA_TREES": "steady,fall,reach", **more}) as g:
        ahead(g, far)
        tool(g)
        s, worked, heard = g.server, [], []
        look(g, 0.0)
        if stage:
            watch(g, 60, lambda i: (FIRE,) if i < 3 else ())
            log_or_stump(g, stage)
        real, play = s.gather._work, __import__("ds.world.sound", fromlist=["x"]).play
        s.gather._work = lambda *x: (worked.append(1), real(*x))[1]
        sound = __import__("ds.world.sound", fromlist=["x"])
        sound.play = lambda world, name, *a, **k: (heard.append(name), play(world, name, *a, **k))[1]
        try:
            rows = watch(g, 50, lambda i: (FIRE,) if i < 3 else (), None, (lambda i: each(g, i)) if each else None)
        finally:
            sound.play = play
        assert not [x for x in g.faults.lines if "SWING" in x or "CHIPS" in x], g.faults.lines
        return runs(rows), len(worked), heard, s.body_anim.swing_plan


def test_a_tree_that_is_cut_is_chopped_at():
    seen = 0
    for far in (120.0, 180.0, 200.0, 220.0, 240.0, 260.0, 300.0):
        (old, cut, _h, _p), (new, cut_too, _i, _q) = chop("world", far), chop("wood", far)
        assert cut == cut_too, "what is cut stays the same"
        assert new[1][0] == ("AttackHit" if cut else "Attack"), (far, cut, new)
        seen += bool(cut and old[1][0] == "Attack")
    assert seen, "before: a tree that was cut, and the plain swing"
    print("whatever is cut is also chopped at, at every distance: OK")


def test_the_look_when_the_wind_up_ends():
    def turn(at, pitch):
        return lambda g, i: look(g, pitch) if i == at else None
    away, cut, _h, p = chop("late", each=turn(4, 89.0))
    assert away[1][0] == "Attack" and not cut and p.kind == "first", away
    stays, cut, _h, p = chop("wood", each=turn(4, 89.0))
    assert stays[1][0] == "AttackHit" and not cut, "without the word: the chop at nothing"

    def comes(g, i):
        look(g, 89.0 if i < 4 else 0.0)
    now, cut, _h, p = chop("late", each=comes)
    assert now[1][0] == "AttackHit" and cut == 1 and p.kind == "chop" and 38 <= now[0][2] + now[1][2] <= 40, now
    calm, _c, _h, _p = chop("late")
    assert calm == chop("wood")[0], "who does not turn sees no difference"
    print("the tree is looked for as the wind-up ends; who turns away swings on, who turns to it chops: OK")


def test_the_ways_of_the_axe():
    for stage, way, far in (("", "HorizontalChopRegion", 111.0), ("log", "Vertical", 112.0), ("stump", "Vertical", 113.0)):
        got = chop("wood,late", far, stage=stage,                       # each its own tree: what is chopped is remembered
                    ALTA_SWING_CHOP="vertical,ring")[0]
        assert got[1][:2] == ("AttackHit", way), (stage, got)
    assert chop("wood,late", 114.0, ALTA_SWING_CHOP="vertical")[0][1][1] == "Horizontal"
    with switched(ALTA_SWING="1", ALTA_SWING_CHOP="vertical,ring"):
        assert swing.way_at("Axe", "trunk") == "Vertical" and swing.way_at("Pickaxe", "rock") == "AttackHorizR"
    print("the ring at a tree, from above at a log, a stump and a trunk: OK")


class switched:
    def __init__(self, **values):
        self.values = values

    def __enter__(self):
        self.before = {k: os.environ.get(k) for k in self.values}
        os.environ.update(self.values)

    def __exit__(self, *_):
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.update({k: v})


def strikes(words, pitch, ahead=None, kind="ground"):
    """A pickaxe swung there. -> (the effects told, the sounds of the world, the messages until the effect)."""
    with Started(**{**ALL, "ALTA_SWING_WHOLE": words}) as g:
        if ahead:
            ahead(g, 120.0)
        pickaxe_out(g)
        look(g, pitch)
        from ds.world import foliage, sound
        play, heard, when, load = sound.play, [], [], foliage.load
        if ahead:
            foliage.load = lambda *_: g.server.gather.places             # cover.py asks the file itself
        sound.play = lambda world, name, *a, **k: (k.get("after") or heard.append(name), play(world, name, *a, **k))[1]
        try:
            for i in range(40):
                g.play(*((FIRE,) if i < 3 else ()), seconds=1 / 30)
                when += [i] if chips._now is not None and chips._now.told and not when else []
        finally:
            sound.play, foliage.load = play, load
        assert not [x for x in g.faults.lines if "SWING" in x or "CHIPS" in x], g.faults.lines
        told = [] if chips._now is None else chips._now.told
        turned = None if chips._now is None or "world" not in chips._now.looks else chips._now.looks["world"].pitch
        return told, heard.count(W.SOUND), when, turned


def test_a_felled_trunk_along_its_length():
    """The trunk's foot is 3 m to the side: the blow counts all along it, so the arms chop there too, from above."""
    for tool, words, want in (("axe", "wood", ("AttackHit", "Vertical")), ("axe", "world", ("Attack", "AttackHorizR")),
                              ("pickaxe", "world", ("AttackHit", "AttackHorizR"))):
        with Started(**{**ALL, "ALTA_SWING_WHOLE": words, "ALTA_SWING_CHOP": "vertical,ring", "ALTA_TIMBER": "1",
                        "ALTA_TREES": "steady,fall,reach"}) as g:
            a = pickaxe_out(g) if tool == "pickaxe" else axe_out(g)[0]
            t, s = g.server.timber, g.server
            assert t is not None and "reach" in t.on
            x, y, z = s.world.player.position
            tree_ahead(g, 131.0)
            real = next(iter(s.gather.places.around(x, y, 500.0, "tree")))
            thing = copy.copy(real)
            thing.y = y - 300.0
            key = ("tree", thing.id, 0)
            s.gather.sites[key], _why = s.gather._real(thing, {"tier": 1, "damage": 10})
            s.gather.sites[key].steps[:] = [["trunk", 5000.0, []]]
            t.scan, t.trees[key], t.falls[key] = (lambda: None), (thing, None), (s.world.clock - 30.0, 90.0)
            s.gather.places = None
            low = t.ground((x, y, z))[2]
            t.ground = lambda p, lift=0: (p[0], p[1], low + lift)
            look(g, -45.0 if tool == "axe" else -30.0)
            rows = watch(g, 45, lambda i: (FIRE,) if i < 3 else ())
            assert runs(rows)[1][:2] == want, (tool, words, runs(rows))
            assert (s.gather.sites[key].steps[0][1] < 5000.0) == (tool == "axe"), "what is cut is as it was"
    print("a felled trunk, 3 m from its foot: chopped from above, and the pickaxe strikes it: OK")


def test_dust_where_the_pickaxe_strikes():
    told, sounds, when, turned = strikes("world,sound,late,dust", -70.0)
    assert [t[:2] for t in told] == [("world", chips.effect_of_rock("soil"))] and sounds == 1 and turned == 90.0, (told, sounds, turned)
    assert 13 <= when[0] <= 18, when                                    # READ: 10/30 s and 0.15 s behind it
    told, sounds, _w, turned = strikes("world,sound,late,dust", 0.0, tree_ahead)
    assert [t[:2] for t in told] == [("world", chips.SPLINTER[0])] and sounds == 1 and turned == 0.0, (told, sounds)
    assert strikes("world,sound,late,dust", 60.0)[:2] == ([], 0), "into the air: nothing"
    assert strikes("world,sound,late", -70.0)[:2] == ([], 1), "without the word: the sound alone"
    assert strikes("world,sound,dust", -70.0)[1] == 1 and strikes("world,sound,dust", -70.0)[0], "without late too"
    print("earth from the ground, splinters from a trunk, once each and 0.15 s behind the sound: OK")


def test_a_tool_that_is_too_weak_is_heard():
    def weak(words, tool, ahead, name):
        def refuse(g, i):
            if i == 0:
                g.server.gather._real = lambda thing, t: (None, f"{name} not strong enough: x")
        return chop(words, tool=tool, ahead=ahead, each=refuse)[2]
    assert "AAE_Imp_Pickaxe_Bedrock" in weak("weak", axe_out, tree_ahead, "Axe")
    assert "AAE_Imp_Pickaxe_Bedrock" not in weak("wood", axe_out, tree_ahead, "Axe")
    assert len(weak("weak", pickaxe_out, rock_ahead, "Pickaxe")) > len(weak("wood", pickaxe_out, rock_ahead, "Pickaxe"))
    print("a tool that is too weak is heard: OK")


def test_the_quick_melee_moves_the_arms():
    def words(chosen, armed):
        with Started(**{**ALL, "ALTA_SWING_WHOLE": chosen}) as g:
            if armed:
                axe_out(g)
            a, out = g.server.body_anim, []
            for i in range(120):
                g.play(*((body_anim.MELEE,) if i in (0, 60) else ()), seconds=1 / 30)
                word = a.named_values().get("HandState", "Idle")
                told = {n for n in W.BASH_NUMBERS if n in producer.ANNOUNCED}
                assert word not in body_anim.BASHES or body_anim.dictionary_number(word) in told
                out.append(word)
            assert not told and not any(w in body_anim._numbers for w in body_anim.BASHES), "nothing stays behind"
            assert not g.faults.lines, g.faults.lines
            return out
    for armed in (True, False):
        out = words("bash", armed)
        assert 4 <= out.count("QuickMelee1") <= 6 and 4 <= out.count("QuickMelee2") <= 6, out
        assert out.index("QuickMelee1") < 3 and out.index("QuickMelee2") >= 60
        assert set(words("world", armed)) == {"Idle"}
    print("the two quick melees in turn, 0.15 s each, with the axe and with bare hands: OK")


def test_off():
    assert W.words() == frozenset()
    with Started(**ALL) as g:
        a = pickaxe_out(g)
        a._attack(a.clock())
        p, values = swing.plan(a), {"MovementState": "Sprint", "IsSprinting": True}
        W.legs(a, values)
        assert W.struck(a, p) is p and W.key(a) == () and values == {"MovementState": "Sprint", "IsSprinting": True}
    print("off: the same plan, the same key, the same words: OK")


if __name__ == "__main__":
    from tests.support import run
    run(globals())
