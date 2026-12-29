"""The Sangre Elite and their invasions (ds/world/invasion.py) in the whole server, with the switches of run_everything.bat.
Standalone: python tests/test_invasion.py"""
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, hud_status, invasion as I, outlanders, town_chests as C, world_events as W  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_trade_play import Started, in_the_world  # noqa: E402

NOW = [1_000_000.0]
I._clock = lambda: NOW[0]


def started(**more):
    return Started(**{**switches(), "ALTA_SAVE": "0", "ALTA_OUTPOST_DEFENCE": "0", "ALTA_INVASION": "1", "ALTA_ZONE_CAMPS": "0",
                      "ALTA_ZONE_ANIMALS": "0", **more})


def go(g, at, seconds=0.5):
    g.server.world.health.current = 100.0
    g.server.world.player_moved(tuple(at[:3]))
    g.play(seconds=seconds)


def faults(g):
    return [line for line in g.faults.lines if "[PARTY] no frame" not in line and "its helpers did not reach" not in line]


def event_of(g):
    return next(e for e in W.of(g.server.world).events if e.word == "invasion")


def begin(g, size="medium", least=4):
    """An invasion of one of this size, and the player at its middle, unhurt."""
    w = g.server.world
    go(g, w.player.position, 4.0)
    e = event_of(g)
    place = next(p for p in w.town_chests.places if w.town_chests.size[p.kind] == size and p.tier >= least)
    return e, place


def shown(g, e):
    return [p for p in g.server.world.townsfolk.posts[e.key] if p.what == "guard" and p.number in g.server.world.things]


def test_the_rules_of_its_men():
    with started() as g:
        e, place = begin(g)
        w, c = g.server.world, g.server.combat
        w.health.damage = lambda *a, **k: None
        go(g, place.at, 4.0)
        before = shown_at(g, place)
        assert before and not w.elites and c._felt(before[0].number, 100.0) == 25.0
        e._begin(place)
        assert outlanders.tier(place) == 5 and place.tier == 4
        go(g, place.at, 4.0)
        men = shown(g, e)
        assert men and not any(p in men for p in before) and set(p.number for p in men) <= set(w.elites)
        post = next(p for p in men if "pistol" in p.key)
        thing, mind = w.things[post.number], c.bandits.minds[post.number]
        assert thing.key == "pistol_tier4" and w.elites[post.number] == "pistol_tier5", "looks like danger 4, counts as theirs"
        assert abs(c._felt(post.number, 100.0) - 10.0) < 1e-6 and c._table_for(thing)[1] == 5
        row = 160.0 * I.BONUS
        plain = __import__("ds.world.bandits", fromlist=["x"]).Mind(thing, mind.row, mind.hold)
        assert abs(mind.shot.damage - plain.shot.damage * 1.6) < 1e-6 and abs(mind.blow - row) < 1e-6
        g.play(seconds=2.0)
        assert abs(mind.shot.damage - plain.shot.damage * 1.6) < 1e-6, "once, not in every look"
        told = []
        events.listen(lambda what, facts: told.append(facts), "kill")
        assert c.strike(post.number, 5_000.0)
        assert told[0]["who"] == "pistol_tier5"
        g.play(seconds=5.0)
        assert w.town_chests.kills.get(place.key) == 1 and not faults(g), faults(g)


def shown_at(g, place):
    return [p for p in g.server.world.townsfolk.posts.get(place.key, ()) if p.what == "guard" and p.number in g.server.world.things]


def test_the_chest_once_in_each_invasion():
    with started() as g:
        e, place = begin(g)
        w, chests = g.server.world, g.server.world.town_chests
        w.health.damage = lambda *a, **k: None
        spot = e._main(place)
        spot.gone, chests.kills[place.key] = True, 99    # it was looted long ago
        e._begin(place)
        assert not spot.gone and chests.kills.get(place.key) is None
        assert chests.needs(place) == min(30, sum(p.what == "guard" for p in w.townsfolk.posts[place.key])) > 0
        other = next(p for p in chests.places if p.key != place.key and chests.size[p.kind] == "medium")
        assert chests.needs(other) == C.TownChests.needs(chests, other)
        go(g, (spot.at[0] + 300.0, *spot.at[1:]), 6.0)
        assert spot.number in w.things and spot.box.name == I.CHEST and spot.box.ident.endswith("invasion 1") and spot.box.tier == 5
        g.server.loot.open(spot.number)
        assert spot.box.holds is None, "its guards stand"
        chests.kills[place.key] = chests.needs(place)
        g.server.loot.open(spot.number)
        box = spot.box
        assert box.holds, "it opens"
        g.play(seconds=8.0)                              # what has room is in the backpack; the rest is thrown away here
        assert not box.busy
        box.holds.clear()
        if spot.box is not None:
            spot.emptied(chests.clock())
        g.play(seconds=1.0)
        assert spot.gone, "once"
        e.stop()
        assert spot.gone and chests.kills[place.key] == 99 and outlanders.tier(place) == 4 and "needs" not in vars(chests)
        g.play(seconds=1.0)
        assert not e.key and e.word not in e.hub.marks.wanted
        e._begin(place)
        assert not spot.gone and e.count == 2
        assert not faults(g), faults(g)


def test_when_it_comes_and_goes():
    with started() as g:
        w = g.server.world
        w.health.damage = lambda *a, **k: None           # he stands about for hours
        go(g, w.player.position, 70.0)
        e = event_of(g)
        assert not e.key and 14_000 < e.due - NOW[0] <= 14_400
        NOW[0] += 14_500.0
        g.play(seconds=1.0)
        assert e.key, (e.says(), e.hub._played, e.hub.standing(), e._rules(), len(e._places(4)))
        assert e.place.tier == 4 and w.town_chests.size[e.place.kind] in I.SIZES
        assert math.dist(e.place.at[:2], w.player.position[:2]) >= I.FROM_HIM
        NOW[0] += I.LASTS - 10.0
        g.play(seconds=1.0)
        assert e.key
        NOW[0] += 20.0
        g.play(seconds=1.0)
        assert not e.key and e.due - NOW[0] == 14_400.0, "nobody was near: it is over"
        NOW[0] += 25 * I.DAY
        assert e._rules() == (3, 7_200.0)
        NOW[0] += 24 * I.DAY
        assert e._rules() == (2, 3_600.0)
        said = g.say("/event invasion", 0.5)
        assert "The Sangre Elite hold" in said and "there is one already" in g.say("/event invasion")
        place = e.place
        w.health.damage = lambda *a, **k: None
        NOW[0] += I.LASTS + 5.0
        go(g, place.at, 1.0)
        assert e.key, "he is there: it waits"
        NOW[0] += I.LONGER
        g.play(seconds=1.0)
        assert not e.key and not faults(g), faults(g)


def test_a_join_and_the_file():
    from ds.world import persistence
    from tests import test_trade_play as T
    with started(ALTA_WORLD_START="1") as g:
        e, place = begin(g)
        s, w = g.server, g.server.world
        w.health.damage = lambda *a, **k: None
        e._begin(place)
        go(g, place.at, 4.0)
        post = shown(g, e)[0]
        s.combat.strike(post.number, 5_000.0)
        g.play(seconds=2.0)
        s.end_join()
        for _ in range(8):
            w.step(0.25)
        g.game = in_the_world(s, g.clock)
        assert event_of(g) is e and e.key == place.key and w.townsfolk.posts[place.key] is e._posts and post.number is None, "who is dead stays dead"
        assert w.town_chests.kills[place.key] == 1 and outlanders.tier(e.place) == 5 and not faults(g), faults(g)
    real = T.new_server

    def kept():
        server = real()
        server.keeper = persistence.from_env(server)
        return server
    T.new_server = kept
    try:
        with tempfile.TemporaryDirectory() as folder:
            more = {"ALTA_SAVE": os.path.join(folder, "saved_game.json")}
            with started(**more) as g:
                e, place = begin(g)
                g.server.world.town_chests.kills[place.key] = 5
                e._begin(place)
                g.server.world.town_chests.kills[place.key] = 2
                key, until = e.key, e.until
                g.play(seconds=1.0)
                g.game.leave()
                g.server.keeper.close()
            NOW[0] += 600.0
            with started(**more) as g:
                go(g, g.server.world.player.position, 4.0)
                e = event_of(g)
                assert e.key == key and e.until == until and e.was["kills"] == 5 and outlanders.tier(e.place) == 5, e.says()
                assert g.server.world.town_chests.kills[key] == 2 and e.word in e.hub.marks.wanted
                g.game.leave()
                g.server.keeper.close()
            NOW[0] += 100_000.0
            with started(**more) as g:                   # it ended while nobody was in
                go(g, g.server.world.player.position, 5.0)
                e = event_of(g)
                assert not e.key and g.server.world.town_chests.kills[key] == 5 and not faults(g), (e.says(), faults(g))
                e.hub.load({"invasion": {"now": {"key": 3}}})
                g.play(seconds=1.0)
                assert not e.key
                e.hub.load({"invasion": {"now": {"key": "no such place", "until": NOW[0] + 50}}})
                g.play(seconds=1.0)
                assert not e.key
                g.game.leave()
                g.server.keeper.close()
    finally:
        T.new_server = real


def test_their_own_bodies():
    with started(ALTA_INVASION="men") as g:
        e, place = begin(g)
        g.server.world.health.damage = lambda *a, **k: None
        e._begin(place)
        go(g, place.at, 4.0)
        keys = {g.server.world.things[p.number].key for p in shown(g, e)}
        assert keys and keys <= {"pistol_tier5", "carbine_tier5"} and not faults(g), (keys, faults(g))
        assert abs(g.server.combat._felt(shown(g, e)[0].number, 100.0) - 10.0) < 1e-6


def test_the_words_and_off():
    for text in (I.COMES, I.LEAVES, I.HERE):
        assert hud_status.plain(text) == text and len(text) <= 60
    with started(ALTA_INVASION="0") as g:
        w = g.server.world
        go(g, w.player.position, 4.0)
        assert W.of(w) is None and not hasattr(w, "elites") and not any(outlanders.tier(p) == 5 for p in w.town_chests.places)

        class Thing:
            number, key = 5, "pistol_tier4"
        assert I.known_as(w, Thing) == "pistol_tier4" and I.tier_of(w, Thing, 4) == 4
    with started(ALTA_TOWN_CHESTS="0") as g:
        go(g, g.server.world.player.position, 4.0)
        assert "ALTA_TOWN_CHESTS" in g.say("/event invasion") and not faults(g)[1:], faults(g)


if __name__ == "__main__":
    want = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not want or name in want):
            test()
            print("ok", name, flush=True)
