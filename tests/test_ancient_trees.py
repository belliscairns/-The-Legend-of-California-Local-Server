"""Ancient trees (ds/world/ancient_trees.py, world_events.py) in the whole server, with the switches of run_everything.bat.
Standalone: python tests/test_ancient_trees.py"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import ancient_trees as A, animals, events, gathering, hud_status, progression, world_events as W  # noqa: E402
from ds.world.body_anim import FIRE  # noqa: E402
from tests.test_everything import switches  # noqa: E402  (sets the room of a message as well)
from tests.test_trade_play import Started  # noqa: E402


def started(**more):
    """A server that has just been started. progression.py keeps what was counted for the next join of the same server run, so the logs and
    the half felled trees of the test before would lie in this one too."""
    progression._last = None
    progression._kept.clear()
    return Started(**{**switches(), "ALTA_SAVE": "0", "ALTA_ANCIENT_TREES": "1", "ALTA_OUTPOST_DEFENCE": "0", "ALTA_WEAPON_MORE": "1", **more})


def go(g, at, seconds=0.5):
    """He is well again at every step: the hunters round an ancient tree are real, and in one run of three they had him down
    before the last log was split (MEASURED 25 December: health 0, two of four logs left)."""
    z = g.server.gather.land.at(*at[:2])
    g.server.world.health.heal(500)
    g.server.world.player_moved((at[0], at[1], at[2] if len(at) > 2 else z))
    g.play(seconds=seconds)


def walk(g, way, far):
    """At a run, 5 m a second, over the land."""
    for _ in range(math.ceil(far / 250.0)):
        x, y, _z = g.server.world.player.position
        go(g, (x + 250.0 * math.cos(way), y + 250.0 * math.sin(way)))


def grove(g):
    """To a night of ancient trees and to the first of them."""
    said = g.say("/event ancient", 1.0)
    assert said.startswith("Ancient trees"), said
    event = W.of(g.server.world).events[0]
    go(g, event.middle, 1.5)
    for n in range(12):
        if event.trees:
            return event
        walk(g, n * 2.0, 1_000.0)
    raise AssertionError((event.says(), g.faults.lines))


def beside(g, tree):
    s = g.server
    go(g, (tree.x - 150.0, tree.y, tree.z), 0.7)
    s.commands.look(0.0, 0.0)
    s.timber.yaw = 0.0


def axe(g, key):
    s = g.server
    if key not in g.bag():
        g.say(f"/give {key}", 1.0)
    at = next(n for n, (_e, k, _c) in s.world.bag.slots.items() if k == key)
    assert s.item_moves.on_equip(key, s.world.bag.slots[at][0], at), key
    g.play(seconds=1.5)


def chop(g, times=1):
    for _ in range(times):
        g.server.world.health.heal(500)
        g.play(FIRE)
        g.play(seconds=1.2)


def test_off_without_the_switch():
    with started(ALTA_ANCIENT_TREES="0") as g:
        assert W.of(g.server.world) is None and "are off" in g.say("/event")
        assert not W.shut(g.server.world, "x")
    with started(ALTA_WEAPON_MORE="0") as g:
        said = g.say("/event ancient", 1.0)
        assert "ALTA_WEAPON_MORE" in said and not W.of(g.server.world).events[0].phase, "nobody could fell them"
    row = gathering.data()["trees"]["Wood_BlueOak_Special"]
    site = gathering.Site("tree", [["log", 60.0, [["plain", 1, {}]]]], "blue oak tree")
    A.dress(site, row)
    assert site.steps[0][2][0][0] == "plain" and site.name == "blue oak tree"


def test_every_kind_has_its_ancient_logs():
    os.environ["ALTA_ANCIENT_TREES"] = "1"
    try:
        for wood in set(A.OF_ZONE.values()):
            row = gathering.data()["trees"][f"Wood_{wood}_Special"]
            site = gathering.Site("tree", [["log", 60.0, [["plain", 1, {}]]]])
            A.dress(site, row)
            assert "Special" in site.steps[0][2][0][0], wood
    finally:
        del os.environ["ALTA_ANCIENT_TREES"]
    for text in (A.SOON, A.NIGHT, A.MORNING, A.THERE.format("north-east")):
        assert hud_status.plain(text) == text and len(text) <= 60, text


def test_from_the_command_to_the_logs():
    told = []
    with started() as g:
        s, w = g.server, g.server.world
        events.listen(lambda what, facts: told.append(facts), "fell")
        event = grove(g)
        tree = event.trees[0]
        assert 2_000 < math.dist(tree.spot[:2], w.player.position[:2]) < 6_000 and s.timber.trees[tree.site][1] in w.things
        assert event.word in event.hub.marks.shown, (event.hub.marks.fault, event.hub.marks.wanted)
        assert w.used_bits() < w.thing_room, (w.used_bits(), w.thing_room)
        kinds = [one.spawn.recipe for one in event.beasts]
        assert any("kettle" in kind for kind in kinds) and any(kind.split("_")[0] in A.HUNTERS for kind in kinds), kinds
        # The hunters come for the player when chance has it: two bites and he is down and fells nothing more. That they are there
        # is checked above; from here on it is about the axe.
        assert g.say("/freezeai on").startswith("The animals stand still") and animals.own_time.since is not None
        beside(g, tree)
        axe(g, "axe_t1")
        beside(g, tree)
        chop(g, 2)
        assert tree.site not in s.gather.sites, "an axe of tier 1 is not strong enough"
        axe(g, "axe_t2")
        beside(g, tree)
        chop(g)
        site = s.gather.sites[tree.site]
        assert site.name.startswith("ancient") and all("Special" in step[2][0][0] for step in site.steps if step[0] == "log"), vars(site)
        logs = sum(step[0] == "log" for step in site.steps)
        for _ in range(80):
            if not any(step[0] in ("tree", "trunk") for step in site.steps):
                break
            go(g, (tree.x - 150.0, tree.y, tree.z), 0.1)
            chop(g)
        assert len(s.timber.logs) == logs > 0, (site.steps, g.faults.lines)
        assert any("Tree_Special" in f.get("object_type", ()) for f in told), told
        for _ in range(60):
            if not s.timber.logs:
                break
            piece = s.timber.logs[0]
            w.health.heal(500)                           # as above: a beast of the grove may have come, and who is down cuts nothing
            go(g, (piece.pos[0] - 60.0, piece.pos[1], piece.pos[2] - 16), 0.7)
            chop(g)
        special = {k: n for k, n in g.bag().items() if k.startswith("timber_special")}
        assert logs <= sum(special.values()) <= 2 * logs, (special, logs, g.bag())      # an axe of tier 2 yields a fifth more
        g.play(seconds=1.0)
        assert s.timber.trees.get(tree.site, (0, 0))[1] in w.things, "the stump stands"
        for _ in range(40):
            if tree not in event.trees:
                break
            beside(g, tree)
            chop(g)
        assert tree not in event.trees and tree.site not in s.gather.sites and event.felled == 1
        assert not g.faults.lines, g.faults.lines
        print("  the kind:", tree.wood, "logs:", logs, special, "bits:", w.used_bits())


def test_morning_and_leaving():
    with started() as g:
        s, w = g.server, g.server.world
        event = grove(g)
        first = event.trees[0]
        beside(g, first)
        axe(g, "axe_t2")
        beside(g, first)
        chop(g)
        assert first.site in s.gather.sites
        far = first.x + 14_500.0, first.y
        go(g, far, 2.0)
        assert first in event.trees and first.site not in s.timber.trees, "begun: it waits for him"
        beside(g, first)
        g.play(seconds=1.0)
        assert first.site in s.timber.trees and s.gather.sites[first.site].steps
        if len(event.trees) < 2:                         # one that nobody touches
            for n in range(12):
                walk(g, n * 2.0, 1_000.0)
                if len(event.trees) > 1:
                    break
        beside(g, first)
        event.forced = 0.0
        event.night = lambda: False
        g.play(seconds=1.0)
        assert event.phase == "ends" and event.trees == [first] and event.word not in event.hub.marks.shown
        event.closes = 0.5
        g.play(seconds=2.0)
        assert not event.phase and not event.trees and not event.beasts and first.site not in s.timber.trees
        assert event.wait >= event.pause[0] and first.site not in s.gather.sites and not g.faults.lines, g.faults.lines


def test_by_itself_in_the_evening():
    with started() as g:
        w = g.server.world
        hub = W.of(w)
        event = hub.events[0]
        g.say("/time 16", 1.0)
        event.wait = 0.0
        go(g, (w.start[0] + 30_000.0, w.start[1]))       # away from the bandits that Started puts there
        g.play(seconds=70.0)
        assert not event.phase, "not before the evening"
        g.say("/time 17:30", 2.0)
        assert event.phase == "soon" and event.count == 0, (event.says(), hub.ready(), g.faults.lines)
        assert 25_000 < math.dist(event.middle[:2], w.start_place()[:2]) and A.WAYS[0] - 1 <= math.dist(event.middle[:2], w.player.position[:2]) <= A.WAYS[1]
        for camps in hub.camps():
            assert camps.quiet_until > w.life_clock
        saved = hub.dump()
        assert saved["ancient"]["phase"] == "soon"
        g.say("/time 22", 2.0)
        assert event.phase == "on"
        go(g, event.middle, 1.0)
        walk(g, 1.0, 1_000.0)
        saved = hub.dump()
        event.stop()
        assert not event.phase and not event.trees
        hub.load(saved)
        assert event.phase == "on" and event.count == saved["ancient"]["count"] and len(event.trees) == len(saved["ancient"]["trees"])
        g.play(seconds=1.0)
        assert all(tree.site in g.server.timber.trees for tree in event.trees)
        g.say("/time 8", 2.0)
        g.play(seconds=2.0)
        assert not event.phase and not event.trees and not g.faults.lines, g.faults.lines


def test_a_join_in_the_middle():
    with started(ALTA_WORLD_START="1") as g:
        s, w = g.server, g.server.world
        event = grove(g)
        tree = event.trees[0]
        old, manager = s.timber, W.of(w)
        s.end_join()
        for _ in range(20):
            w.step(0.25)
        assert manager in w.life.managers and event.trees and s.timber.trees.get(tree.site, (0, None))[1] not in w.things
        assert old is s.timber
        from tests.test_clicks import in_the_world
        g.game = in_the_world(s, g.clock)
        assert W.of(w) is manager and s.timber is not old and sum(m is manager for m in w.life.managers) == 1
        go(g, (tree.x - 1_000.0, tree.y, tree.z), 5.0)   # life.py waits 3 s after a join
        assert event.phase == "on" and tree in event.trees and s.timber.trees[tree.site][1] in w.things, event.says()
        g.play(seconds=5.0)
        assert event.word in manager.marks.shown, manager.marks.fault
        assert not [x for x in g.faults.lines if "[PARTY] no frame" not in x], g.faults.lines


def lone(g):
    return next(e for e in W.of(g.server.world).events if type(e) is A.LoneTrees)


def test_one_by_the_way_on_any_day():
    with started(ALTA_LONE_ANCIENT="1") as g:
        s, w = g.server, g.server.world
        g.say("/time 10", 1.0)
        event = lone(g)
        event.hub._played = 100.0
        rolls = []
        event._lucky = lambda: bool(rolls.append(1))            # not ancient
        event._taken = lambda x, y: (x, y)
        x, y, _z = w.player.position
        assert not event.trees
        at = [x, y]

        def on(far, speed=600.0):
            for _ in range(int(far / speed / 0.25)):
                at[0] += speed * 0.25
                event.step(0.25, *at)
        on(29_000.0)
        assert not rolls, "not before 300 m"
        on(13_000.0)
        assert len(rolls) == 1 and not event.trees and event._missed
        on(10_000.0)
        assert len(rolls) == 1, "nothing more near the one that was not"
        event._out.clear()
        event._lucky = lambda: True
        event._free = lambda *_: True
        event.land.ground.usable, was = (lambda *_: True), event.land.ground.usable
        event.land.ground.slope, old = (lambda *_: 0.0), event.land.ground.slope
        try:
            for _ in range(20):
                on(5_000.0)
                if event.trees:
                    break
        finally:
            event.land.ground.usable, event.land.ground.slope = was, old
        assert len(event.trees) == 1 and not event.phase, vars(event)
        tree = event.trees[0]
        assert 6_000 < math.dist(tree.spot[:2], at) < 14_000 and s.timber.trees[tree.site][1] in w.things
        assert all("kettle" in one.spawn.recipe for one in event.beasts), "no hunters"
        saved = event.dump()
        on(A.LONE_APART + 15_000.0)
        assert not event.trees and tree.site not in s.timber.trees and any(math.dist(o[1:], tree.spot[:2]) < 1 for o in event._out)
        event.load(saved)
        assert [t.id for t in event.trees] == [tree.id]
        event.stop()
        assert not event.trees and not event.beasts and not g.faults.lines, g.faults.lines


def test_a_lone_one_is_felled_like_the_others():
    with started(ALTA_LONE_ANCIENT="1", ALTA_ANCIENT_TREES="0") as g:
        s = g.server
        said = g.say("/event lone", 1.0)
        assert said.startswith("Lone ancient tree") and "axe_t2" in said, said
        g.play(seconds=6.0)                              # the tree and its birds take the room of the first messages
        event = lone(g)
        tree = event.trees[0]
        axe(g, "axe_t2")
        beside(g, tree)
        chop(g)
        site = s.gather.sites[tree.site]
        assert site.name.startswith("ancient") and all("Special" in step[2][0][0] for step in site.steps if step[0] == "log"), vars(site)
        assert not g.faults.lines, g.faults.lines


def test_a_lone_one_needs_a_tree_or_a_wood():
    with started(ALTA_LONE_ANCIENT="1") as g:
        event = lone(g)
        places = event.gather._places()
        known = gathering.data()["trees"]
        if places:
            tree = next(t for t in places.things if t.kind == "tree" and t.thick > A.LONE_THICK and known.get(t.key + "_Special", {}).get("special")
                        and places.known(t.x, t.y))
            got = event._taken(tree.x, tree.y)
            assert got and math.dist(got, (tree.x, tree.y)) <= A.LONE_ROUND
            bare = next(((ax, ay) for ax, ay, _r in places.areas if not places.around(ax, ay, A.LONE_ROUND, "tree")), None)
            assert bare is None or event._taken(*bare) is None


if __name__ == "__main__":
    names = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not names or name in names):
            test()
            print("ok", name, flush=True)
    print("ALL OK")
