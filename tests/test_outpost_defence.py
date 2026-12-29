"""Outpost defence (ds/world/outpost_defence.py, world_events.py) in the whole server, with the switches of run_everything.bat.
Standalone: python tests/test_outpost_defence.py"""
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import hud_status, inventory, loot, outpost_defence as D, outposts, world_events as W  # noqa: E402
from tests.test_everything import switches  # noqa: E402  (sets the room of a message as well)
from tests.test_trade_play import Started  # noqa: E402


def started(**more):
    return Started(**{**switches(), "ALTA_SAVE": "0", "ALTA_ANCIENT_TREES": "0", "ALTA_OUTPOST_DEFENCE": "1", **more})


def go(g, at, seconds=0.5):
    g.server.world.player_moved(tuple(at[:3]))
    g.play(seconds=seconds)


def faults(g):
    return [line for line in g.faults.lines if "[PARTY] no frame" not in line]      # the stand-in game has no name


def event_of(g):
    return W.of(g.server.world).events[0]


def attack(g):
    """/event defence at the nearest outpost, and the player at its middle when it begins."""
    go(g, g.server.world.player.position)
    said = g.say("/event defence", 0.5)
    event = event_of(g)
    assert "will be attacked in 15 seconds" in said and event.phase == "soon", (said, g.faults.lines)
    go(g, event.middle, 5.0)
    g.play(seconds=12.0)
    assert event.phase == "on", event.says()
    return event


def hold(g, event, seconds, kill_after=None, seen=None):
    """The player stands at the middle and cannot die (his health is filled up); whoever came is shot after `kill_after` seconds there."""
    w, since = g.server.world, {}
    w.health.damage = lambda *a, **k: None               # he cannot be hurt until this ends
    try:
        _hold(g, event, seconds, kill_after, seen, w, since)
    finally:
        del w.health.damage


def _hold(g, event, seconds, kill_after, seen, w, since):
    for _ in range(round(seconds * 2)):
        if event.phase != "on":
            return
        w.health.current = 100.0
        go(g, event.middle, 0.5)
        for man in list(event.men):
            if man.number not in w.things:
                continue
            here = math.dist(w.things[man.number].place[:2], event.middle[:2])
            if seen is not None:
                seen.setdefault(man.number, []).append((here, w.things[man.number].place))
            if here <= D.CIRCLE + 500:
                since.setdefault(man.number, w.clock)
                if kill_after is not None and w.clock - since[man.number] >= kill_after:
                    g.server.combat.strike(man.number, 5_000.0)


def men_left(g, numbers):
    return [n for n in numbers if n in g.server.world.things and n not in g.server.combat.dead]


def keepers(g, event_place):
    return [p for p in g.server.world.townsfolk.posts.get(event_place.key, ()) if p.what in ("keeper", "horse") and p.number is not None]


def test_off_without_the_switch():
    with started(ALTA_OUTPOST_DEFENCE="0") as g:
        assert W.of(g.server.world) is None and not W.shut(g.server.world, "x")


def test_the_ground_and_the_words():
    for text in (D.SOON, D.BEGINS, D.TAKING, D.MINUTE, D.WON, D.THANKS, D.LOST, D.CLOSED):
        assert hud_status.plain(text) == text and len(text) <= 60, (text, len(text))
    assert set(D.REWARDS) <= set(D.grounds())
    import random
    rng, known = random.Random(5), set(inventory.ITEMS)
    for word in D.REWARDS.values():
        for tier in (2, 3, 4):
            for _ in range(150):
                items = loot.roll(D.REWARD + word, rng, tier)
                items.pop(D.CASH, 0)
                assert set(items) <= known, (word, tier, set(items) - known)


def test_it_is_held():
    with started() as g:
        s, w = g.server, g.server.world
        spare, ground, land = w.life.interest.spare_bits, s.combat.ground, s.combat.bandits.land
        event = attack(g)
        place, seen, most = event.place, {}, 0
        assert not keepers(g, place) and W.shut(w, place.key), "nobody serves in a fight"
        assert event.word in event.hub.marks.shown, event.hub.marks.fault
        assert s.combat.bandits.land is event._ground
        t0, spent, worst, step = time.perf_counter(), [0.0], [0.0], event.hub.step

        def timed(*args):
            t = time.perf_counter()
            step(*args)
            t = time.perf_counter() - t
            spent[0], worst[0] = spent[0] + t, max(worst[0], t)
        event.hub.step = timed
        for _ in range(16):
            hold(g, event, 20.0, kill_after=4.0, seen=seen)
            most = max(most, w.used_bits())
            assert len(event.men) <= 8
            if event.phase != "on":
                break
        print(f"  {event.waves} waves, {event.came} men, most bits {most} of {w.thing_room}, {time.perf_counter() - t0:.0f} s for 300 s of play, "
              f"of that the event {spent[0]:.2f} s, its longest step {1000 * worst[0]:.0f} ms")
        del event.hub.step
        assert event.phase == "won" and event.waves >= 6, (event.says(), event.waves, g.faults.lines)
        came = [n for n, way in seen.items() if way[-1][0] <= D.CIRCLE + 500]
        assert len(came) >= 0.7 * event.came, (len(came), event.came)
        spots = [at for way in seen.values() for _far, at in way]
        inside = sum(event._ground.house(*at[:2]) for at in spots)
        assert inside <= 0.02 * len(spots), ("through walls", inside, len(spots))      # a corner, a step aside when he is hit
        assert event.owed and event.owed["reward"]["items"]
        numbers, letters = list(seen), len(s.mail.letters)
        g.play(seconds=10.0)
        assert not event.phase and not men_left(g, numbers) and event.word not in event.hub.marks.shown
        assert w.life.interest.spare_bits == spare and s.combat.ground == ground and s.combat.bandits.land is land
        g.say("/time noon", 1.0)
        go(g, place.at, 4.0)
        assert keepers(g, place) and not W.shut(w, place.key), "they are back"
        g.play(seconds=60.0)
        assert len(s.mail.letters) == letters + 1 and s.mail.letters[-1].subject == "Thanks for the help!" and event.owed is None
        g.play(seconds=70.0)
        assert len(s.mail.letters) == letters + 1, "once"
        assert not men_left(g, numbers) and not any(n in w.things for n in numbers), "the bodies are gone too"
        assert not faults(g), faults(g)


def test_it_is_taken():
    with started() as g:
        s, w = g.server, g.server.world
        event = attack(g)
        place = event.place
        for _ in range(12):
            hold(g, event, 20.0)
            if event.phase != "on":
                break
        assert not event.phase and place.key in event.lost and event.owed is None, (event.says(), g.faults.lines)
        w.health.current = 100.0
        g.say("/time noon", 1.0)
        go(g, place.at, 4.0)
        assert not keepers(g, place) and "shut" in g.say("/event")
        hub = event.hub
        saved = hub.dump()
        assert 3_500 < saved["defence"]["lost"][place.key] <= 3_600
        event.lost.clear()
        g.play(seconds=3.0)
        assert keepers(g, place)
        hub.load(saved)
        g.play(seconds=2.0)
        assert not keepers(g, place), "it is still shut after a restart"
        event.lost[place.key] = 0.5
        g.play(seconds=3.0)
        assert not event.lost and keepers(g, place) and not faults(g), faults(g)


def test_nobody_comes_or_he_goes():
    with started() as g:
        w = g.server.world
        event = attack(g)
        g.play(seconds=8.0)
        place, numbers = event.place, [m.number for m in event.men]
        assert numbers
        w.health.current = 100.0
        go(g, (event.middle[0] + 15_000.0, event.middle[1], event.middle[2]), 5.0)
        assert event.phase == "on" and event.alone > 4.0
        g.play(seconds=60.0)                             # they take it, or a minute has gone: lost either way
        assert not event.phase and place.key in event.lost and not men_left(g, numbers) and not faults(g), faults(g)


def test_by_itself():
    with started() as g:
        w = g.server.world
        event, places = event_of(g), outposts.of(w)
        hub = event.hub
        go(g, (w.start[0] + 30_000.0, w.start[1], w.start[2]), 65.0)
        event.wait = 0.0
        g.play(seconds=1.0)
        assert not event.phase and event.wait > 200, "he has found none"
        far = next(p for p in places.outposts() if p.kind == "Outpost_Food" and p.tier == 2)
        first = next(p for p in places.outposts() if p.tier == 1 and event.middle_of(p))
        places.found["outpost"].extend([far.key, first.key])
        event.wait = 0.0
        g.play(seconds=1.0)
        assert event.phase == "soon" and event.place is far and 890 < event.left <= 900, event.says()
        saved = hub.dump()
        event.stop()
        hub.load(saved)
        assert event.phase == "soon" and event.place is far and event.left > 800
        assert not hub.ready(), "one at a time"
        assert event._untold
        g.play(seconds=1.0)
        assert not event._untold, "told once he is in"
        event.stop()
        assert event.wait >= 1_800 and not event.hub.marks.wanted and not faults(g), faults(g)


def test_down_in_the_fight_and_another_join():
    with started(ALTA_WORLD_START="1") as g:
        from tests.test_clicks import in_the_world
        from tests.test_rejoin import Game  # noqa: F401
        s, w = g.server, g.server.world
        spare = w.life.interest.spare_bits
        event = attack(g)
        g.play(seconds=8.0)
        numbers = [m.number for m in event.men]
        assert numbers and event.phase == "on"
        w.health.damage(500.0, "a test")
        g.play(seconds=3.0)
        assert not event.hub.standing() and event.phase == "on" and not faults(g), faults(g)
        hub, wait = W.of(w), None
        assert hub.dump()["defence"]["wait"] == 1_800.0 and "soon" not in hub.dump()["defence"]
        s.end_join()
        for _ in range(8):
            w.step(0.25)
        g.game = in_the_world(s, g.clock)
        assert W.of(w) is hub and sum(m is hub for m in w.life.managers) == 1 and hub.server is s
        assert not event.phase and not men_left(g, numbers) and not W.shut(w, "x"), event.says()
        assert w.life.interest.spare_bits == spare and s.combat.bandits.land is not event._ground
        assert sum(getattr(c, "__self__", None) is event for c in s.combat._alarms) == 1
        go(g, w.player.position, 1.0)
        assert not faults(g), faults(g)


def test_the_file_and_a_new_server():
    """What is lost, what is owed and the night go through the saved game's own file (one in a temporary folder)."""
    import tempfile
    from ds.world import persistence
    from tests import test_trade_play as T
    real = T.new_server

    def kept():
        server = real()
        server.keeper = persistence.from_env(server)     # as ds/play.py
        return server
    T.new_server = kept
    try:
        _through_the_file(tempfile)
    finally:
        T.new_server = real


def _through_the_file(tempfile):
    with tempfile.TemporaryDirectory() as folder:
        more = {"ALTA_SAVE": os.path.join(folder, "saved_game.json"), "ALTA_ANCIENT_TREES": "1", "ALTA_WEAPON_MORE": "1"}
        with started(**more) as g:
            go(g, g.server.world.player.position)
            trees, event = W.of(g.server.world).events
            key = next(p.key for p in outposts.of(g.server.world).outposts() if event.middle_of(p))
            event.lost[key] = 2_000.0
            event.owed = {"left": 50.0, "reward": {"money": {"cash": 7}, "items": [["timber_base", 3]]}, "name": "Somebody"}
            trees.wait = 7_777.0
            g.game.leave()
            g.server.keeper.close()
        with started(**more) as g:
            trees, event = W.of(g.server.world).events
            assert 1_900 < event.lost[key] <= 2_000 and event.owed["left"] <= 50 and 7_600 < trees.wait <= 7_777, (event.lost, event.owed, trees.wait)
            go(g, g.server.world.player.position)
            letters = len(g.server.mail.letters)
            g.play(seconds=60.0)
            assert len(g.server.mail.letters) == letters + 1 and event.owed is None
            g.game.leave()
            g.server.keeper.close()
        with started(**more) as g:
            assert W.of(g.server.world).events[1].owed is None and len(g.server.mail.letters) == letters + 1, "neither lost nor doubled"


def test_both_together():
    with started(ALTA_ANCIENT_TREES="1", ALTA_WEAPON_MORE="1") as g:
        go(g, g.server.world.player.position)
        assert g.say("/event defence").startswith(tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
        assert "there is one already" in g.say("/event ancient")
        assert "ended" in g.say("/event stop")
        assert g.say("/event ancient").startswith("Ancient trees") and "one already" in g.say("/event defence")
        assert "ended" in g.say("/event stop") and "no event" in g.say("/event stop") and "/event" in g.say("/event nonsense")
        assert not faults(g), faults(g)


if __name__ == "__main__":
    names = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not names or name in names):
            test()
            print("ok", name, flush=True)
    print("ALL OK")
