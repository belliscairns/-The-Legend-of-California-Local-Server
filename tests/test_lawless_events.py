"""The Outlaw Strongbox and the Contraband Caches (ds/world/lawless_events.py) in the whole server, with the switches of run_everything.bat.
Standalone: python tests/test_lawless_events.py"""
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import lawless, lawless_events as L, throwing, world_events as W  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_trade_play import Started, in_the_world  # noqa: E402


def started(**more):
    return Started(**{**switches(), "ALTA_SAVE": "0", "ALTA_OUTPOST_DEFENCE": "0", "ALTA_EVENTS": "strongbox,caches", "ALTA_ZONE_CAMPS": "0",
                      "ALTA_ZONE_ANIMALS": "0", **more})


def go(g, at, seconds=0.5):
    g.server.world.health.current = 100.0
    g.server.world.player_moved(tuple(at[:3]))
    g.play(seconds=seconds)


def faults(g):
    # A test jumps kilometres: the banner's sound gives up when a whole settlement comes in the same second (own_shot.WAITS).
    return [line for line in g.faults.lines if "[PARTY] no frame" not in line and "its helpers did not reach" not in line]


def event_of(g, word):
    return next(e for e in W.of(g.server.world).events if e.word == word)


def safe(g):
    """Nobody there shoots: this is about the box."""
    g.server.world.health.damage = lambda *a, **k: None


def the_box(g):
    """/event strongbox, and the player 3 m from it."""
    go(g, g.server.world.player.position)
    said = g.say("/event strongbox", 0.5)
    e = event_of(g, "strongbox")
    assert "stands at" in said and e.phase == "waits", said
    x, y, z = e.place.at
    safe(g)
    go(g, (x + 300.0, y, z), 2.0)
    assert e.number in g.server.world.things, g.faults.lines
    return e


def press(g, e):
    before = len(g.server.panels.chat.lines)
    g.server.loot.open(e.number)
    return " ".join(list(g.server.panels.chat.lines)[before:])


def test_the_fuse_the_blast_and_the_loot():
    with started() as g:
        e, w = the_box(g), g.server.world
        assert w.town_chests is not None and lawless.at(e.place.at) and e.place.tier >= 2
        assert "strongbox" in W.of(w).marks.wanted
        press(g, e)
        assert e.phase == "burns" and e.box.holds is None
        press(g, e)
        assert e.box.holds is None, "not before it went off"
        e.left = 12.0
        go(g, w.player.position, 11.0)
        assert "last" in e.told
        hurts, real = [], w.hurt
        w.hurt = lambda amount, why, kind="world", now=None: hurts.append((amount, kind)) or 100.0
        g.play(seconds=2.0)
        w.hurt = real
        hurts = [row for row in hurts if row[1] == "blast"]          # the settlement's people shoot as well
        assert e.phase == "ready" and hurts == [(throwing.blast_damage(L.BLAST, math.dist(w.player.position, e.place.at)), "blast")], hurts
        press(g, e)
        assert e.box.holds is None and e.work
        x, y, z = e.place.at                             # who goes away has to begin anew
        go(g, (x + 900.0, y, z), 1.0)
        assert e.work is None
        go(g, (x + 200.0, y, z), 1.0)
        press(g, e)
        bag = g.bag().get(lawless.TOKEN, 0)
        g.play(seconds=12.0)
        assert e.box.holds is not None and (g.bag().get(lawless.TOKEN, 0) - bag >= 12 or e.box.holds.get(lawless.TOKEN)), (e.box.holds, g.bag())
        e.box.holds.clear()
        e.empty = 0.0
        g.play(seconds=58.0)
        assert e.phase
        g.play(seconds=5.0)
        assert not e.phase and "strongbox" not in W.of(w).marks.wanted and not faults(g), faults(g)
        assert W.of(w).turn == "caches" and e.wait >= 1_700.0


def test_they_take_turns():
    with started() as g:
        go(g, g.server.world.player.position, 5.0)       # nothing lives in the first three seconds
        box, caches = event_of(g, "strongbox"), event_of(g, "caches")
        W.of(g.server.world)._played = 100.0
        W.of(g.server.world).turn = "caches"
        box.wait = caches.wait = 1.0
        L.REACH, reach = math.inf, L.REACH
        try:
            g.play(seconds=2.0)
            assert caches.phase == "soon" and not box.phase and box.wait == 1.0, (caches.says(), box.says())
            assert 890 < caches.left <= 900
            caches.stop()
            box.wait = 1.0
            g.play(seconds=2.0)
            assert box.phase == "waits" and not caches.phase
        finally:
            L.REACH = reach


def test_the_caches():
    with started() as g:
        w = g.server.world
        go(g, w.player.position)
        spare = w.life.interest.spare_bits
        said = g.say("/event caches", 0.5)
        e = event_of(g, "caches")
        assert "open at" in said and e.phase == "soon" and e.count >= 3, (said, e.count)
        safe(g)
        x, y, z = e.its.its[0][0]
        go(g, (x + 200.0, y, z), 20.0)
        assert e.phase == "on" and lawless.at((x, y, z)), e.says()
        assert lawless.now()._forced(*e.place.at[:2]) and w.life.interest.spare_bits == spare + L.SPARE
        go(g, (x + 200.0, y, z), 4.0)
        shown = [s for rows in e.its.spots.values() for s in rows if s.number is not None]
        assert 1 <= len(shown) <= L.SHOWN and len(L.town_chests.layouts()) and all(s.box.kind == lawless.CACHE for s in shown)
        first = next(s for s in shown if s.at == (x, y, z))
        full = e.full()
        g.server.loot.open(first.number)
        g.play(seconds=3.0)
        assert g.bag().get(lawless.TOKEN, 0) in (1, 2, 3) and e.full() == full - 1 and first.gone, (g.bag(), e.says())
        e.left = 1.0
        g.play(seconds=2.0)
        assert not e.phase and not lawless.now().forced and w.life.interest.spare_bits == spare and not any(s.number in w.things for s in shown[1:])
        assert not faults(g), faults(g)


def test_a_join_in_the_middle():
    with started(ALTA_WORLD_START="1") as g:
        s, e = g.server, the_box(g)
        w, number = s.world, e.number
        press(g, e)
        e.left = 300.0
        s.end_join()
        for _ in range(8):
            w.step(0.25)
        g.game = in_the_world(s, g.clock)
        e = event_of(g, "strongbox")
        assert e.phase == "burns" and 280 < e.left <= 300, e.says()
        safe(g)
        go(g, (e.place.at[0] + 300.0, *e.place.at[1:]), 10.0)
        assert e.number in s.world.things and e.number in s.loot.boxes
        assert sum(b.name == L.BOX for b in s.loot.boxes.values()) == 1
        assert not faults(g), faults(g)


def test_the_file_and_a_new_server():
    from ds.world import persistence
    from tests import test_trade_play as T
    real = T.new_server

    def kept():
        server = real()
        server.keeper = persistence.from_env(server)
        return server
    T.new_server = kept
    try:
        with tempfile.TemporaryDirectory() as folder:
            more = {"ALTA_SAVE": os.path.join(folder, "saved_game.json")}
            with started(**more) as g:                   # opened, and half of it taken
                e = the_box(g)
                e.phase = "ready"
                e.work = 0.0
                e._working(0.1, 100.0)
                e.box.busy = False
                e.box.holds = {"silver_bar": 7}
                at = e.place.at
                caches = event_of(g, "caches")
                assert caches._announce(caches._rows()[0], 500.0)
                caches._open()
                caches.left, count = 400.0, caches.count
                g.play(seconds=1.0)
                assert "now" in caches.dump() and "now" in e.dump()
                g.game.leave()
                g.server.keeper.close()
            with started(**more) as g:
                e, caches = event_of(g, "strongbox"), event_of(g, "caches")
                assert e.phase == "ready" and math.dist(e.place.at, at) < 1.0 and e.box.holds == {"silver_bar": 7}, e.says()
                assert caches.phase == "on" and 390 < caches.left <= 400 and caches.count == count, caches.says()
                safe(g)
                go(g, (at[0] + 300.0, *at[1:]), 10.0)
                assert sum(b.name == L.BOX for b in g.server.loot.boxes.values()) == 1, "it is there once"
                assert g.server.loot.boxes[e.number].holds == {"silver_bar": 7} and lawless.now().forced
                assert not faults(g), faults(g)
                hub = W.of(g.server.world)
                old = hub.dump()
                old["strongbox"]["now"]["at"] = "nonsense"
                old["caches"]["now"]["seed"] = "1"
                hub.load(old)                            # a damaged one: it begins anew, and the other events go on
                assert not e.phase and not caches.phase
                hub.load({"defence": {"wait": 5}})       # an older save
                g.game.leave()
                g.server.keeper.close()
    finally:
        T.new_server = real


def test_the_words_fit():
    from ds.world import hud_status
    for text in (L.FOUND, L.PRESS, L.LIT, L.LAST, L.OPEN, L.STAY, L.COMING, L.UNDERWAY, L.MINUTE, L.GONE):
        assert hud_status.plain(text) == text, text


def test_without_lawless_land_and_off():
    with started(ALTA_LAWLESS="0") as g:
        go(g, g.server.world.player.position)
        assert "ALTA_LAWLESS" in g.say("/event strongbox")
    with started(ALTA_EVENTS="0") as g:
        assert W.of(g.server.world) is None
    os.environ["ALTA_EVENTS"] = "wagon,nonsense"
    assert L.words() == {"wagon"}
    del os.environ["ALTA_EVENTS"]
    assert L.words() == set()


if __name__ == "__main__":
    want = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not want or name in want):
            test()
            print("ok", name, flush=True)
