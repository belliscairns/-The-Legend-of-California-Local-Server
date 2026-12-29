"""Lawless land (ds/world/lawless.py). Offline: no game. Standalone: python tests/test_lawless.py [part of a name]"""
import math
import os
import random
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, habitat, lawless as X, loot as L, map_places, outposts, producer, shop_pages, stagecoach, town_chests as C  # noqa: E402
from tests.test_trade_play import F, Started  # noqa: E402

ON = {"ALTA_LAWLESS": "1", "ALTA_OUTPOSTS": "1", "ALTA_TOWN_CHESTS": "1", "ALTA_CHALLENGES": "1", "ALTA_SPAWNS": "0", "ALTA_WILDLIFE": "0",
      "ALTA_MAP": "1", "ALTA_MAP_ZOOM": "1", "ALTA_MAP_PLACES": "1", "ALTA_JOBS": "1", "ALTA_WORLD_PACKETS": "24"}
TOKEN = X.TOKEN


def go(g, at, seconds=1.5):
    from ds.world.life import START_SECONDS
    g.server.world.player_moved(tuple(at))
    g.play(seconds=max(seconds, START_SECONDS + 0.5 - g.server.world.life_clock))


def look_at(g, at):
    x, y, _ = g.server.world.player.position
    yaw = math.degrees(math.atan2(at[1] - y, at[0] - x))
    g.server.trade.yaw = yaw
    g.server.commands.look(0.0, yaw)


def inside(part):
    """A place in lawless land where a man can stand, the same one at every call."""
    return next(spot for region in part.regions.values() if (spot := part._spot(region, random.Random(1))) is not None)


def beside(at, far=150.0):
    return at[0] - far, at[1], at[2]                                   # the stand-in game looks along yaw 0


def chat(g):
    return " ".join(map(str, g.server.panels.chat.lines))


def test_a_job_with_a_named_place_is_counted():
    from types import SimpleNamespace as N
    real = X.now, X.at
    try:
        X.now, X.at = (lambda: N()), (lambda place: place[0] > 0)
        assert X.with_place({"place": "Trinidad, Klamath"}, lambda: (5.0, 0.0)) == {"place": "Trinidad, Klamath", "pvp": True}
        assert X.with_place({"place": "Trinidad, Klamath"}) == {"place": "Trinidad, Klamath"}
        assert X.with_place({"place": (-5.0, 0.0)})["pvp"] is False
    finally:
        X.now, X.at = real


def test_off_is_nothing():
    with Started(**{**ON, "ALTA_LAWLESS": "0"}) as g:
        assert not hasattr(g.server.world, "lawless") and X.now() is None
        part = g.server.world.town_chests.places[0]
        assert not X.at(part.at) and not X.active() and X.stats(part.at) == {} and X.with_place({"place": part.at}) == {"place": part.at}
        row = L.boxes()["chest_pv_p"]
        assert X.drawn("chest_pv_p", row) is row
        assert "ALTA_LAWLESS" in g.say("/lawless")
        t = g.server.challenges
        assert any("contraband caches" in t.missing(o) for c in t.challenges.values() for o in c.objectives)


def test_the_land():
    with Started(**ON) as g:
        part, known = X.now(), g.server.world.outposts
        assert part is g.server.world.lawless
        source, every = X._regions(known)
        land = sum(len(r.cells) for r in every)
        share = sum(len(r.cells) for r in part.regions.values()) / land
        assert len(every) == 90 and 0.15 <= share <= 0.18, share
        assert all(r.tier > 1 for r in part.regions.values()), "READ: never where the danger is 1"
        assert not X.at(known.start) and not X.at(known.starter().at)
        assert sorted(r.number for r in X.deal(every, set(), "622")) == sorted(r.number for r in X.deal(every, set(), "622"))
        assert [r.number for r in X.deal(every, set(), "7")] != [r.number for r in X.deal(every, set(), "622")]
        for p in known.outposts():
            assert not X.at(p.at), "an outpost is safe"
        print("   ", len(part.regions), "regions", Counter(r.tier for r in part.regions.values()), f"{share:.1%}")
        assert X.at(inside(part)) and not hasattr(part, "caches"), "no caches in the open: the game has none there"
        x, y = min(part.regions.values(), key=lambda r: r.number).middle
        X.force("event", known.start, 3000.0)
        assert X.at(known.start) and X.stats(known.start) == {"PvP_Active": 1.0}
        X.unforce("event")
        assert not X.at(known.start) and X.at((x, y, 0.0))
        assert not g.faults.lines, g.faults.lines


def test_in_and_out():
    with Started(**ON) as g:
        s, part = g.server, X.now()
        home, there = s.world.player.position, inside(part)
        go(g, home, 6.0)
        go(g, there, 2.0)
        assert not part.active and "entering lawless land" in chat(g)
        g.play(seconds=X.ENTER)
        assert X.active()
        assert "who is lawless" in stagecoach.Coaches.not_you(FakeCoach(s))
        go(g, home, 10.0)
        assert X.active(), "15 s after leaving"
        g.play(seconds=7.0)
        assert not X.active() and "left lawless land" in chat(g)
        assert not g.faults.lines, g.faults.lines


class FakeCoach:
    ride = None

    def __init__(self, server):
        self.server, self.world = server, server.world

    def _hunted(self):
        return False


def test_the_hints_are_short():
    from ds.world import chat as c, hud_status
    for words in ("You are entering lawless land: contraband lies here, and who dies here loses it", "You have left lawless land"):
        assert c.hint_for(words) and len(c.hint_for(words)) <= hud_status.LETTERS


def pvp_counts(g):
    t = g.server.challenges
    return {o.key: t.progress(o) for c in t.challenges.values() for o in c.objectives
            if "DCR_LootContainer_Chest_PvP" in str(o.conditions)}


def test_a_cache_with_the_key():
    with Started(**ON) as g:
        s, part = g.server, X.now()
        at = inside(part)
        go(g, beside(at), 9.0)
        number = s.loot.add_box(X.CACHE, at, 0.0)                    # as town_chests.py puts one up at a stronghold
        s.loot.boxes[number].stats = X.stats(at)
        g.play(seconds=1.0)
        assert number in s.world.things and s.loot.boxes[number].name == "Contraband Cache"
        assert L.box_spawn(X.drawn("chest_pv_p", L.boxes()["chest_pv_p"]), at).recipe == s.world.things[number].key \
            == L._recipe(L.boxes()["chest_medium"]), "a look the game has seen"
        look_at(g, at)
        was, had = pvp_counts(g), g.bag().get(TOKEN, 0)
        s.loot.feed_input([], s.trade.yaw)
        s.loot.feed_input([F], s.trade.yaw)                          # a tap
        s.loot.feed_input([], s.trade.yaw)
        g.play(seconds=2.0)
        got = g.bag().get(TOKEN, 0) - had
        assert 1 <= got <= 3, got
        assert was and any(n > was[k] for k, n in pvp_counts(g).items()), "the challenges count it"
        t = s.challenges
        assert not any("contraband" in t.missing(o) or "pvp" in t.missing(o) for c in t.challenges.values() for o in c.objectives)
        said = s.commands.answer("/lawless")
        assert "Contraband" in said and "in the open" not in said, said
        assert not g.faults.lines, g.faults.lines


def test_a_strongholds_dice():
    with Started(**ON) as g:
        import random
        towns = [p for p in g.server.world.town_chests.places if X.at(p.at)]
        assert towns
        kinds = Counter(C._generic(random.Random(n), 3, X.stats(towns[0].at)) for n in range(2000))
        assert 0.05 < kinds["chest_pv_p"] / 2000 < 0.11, kinds
        assert not Counter(C._generic(random.Random(n), 3) for n in range(2000))["chest_pv_p"]
        print("   ", len(towns), "strongholds and hideouts in lawless land:", Counter(p.kind for p in towns).most_common(5))


def day(g):
    """Until the sun is up."""
    w = g.server.world
    for _ in range(80):
        if not habitat.sky(habitat.now(w)).night:
            return
        g.play(seconds=10.0)
    raise AssertionError("no day")


def to_the_market(g):
    part = X.now()
    go(g, g.server.world.player.position)
    day(g)
    go(g, beside(part.trader["at"], 200.0), 2.0)
    assert part.number is not None, (part.trader, g.faults.lines)
    look_at(g, part.trader["at"])
    return part


def test_the_black_market():
    with Started(**ON) as g:
        s = g.server
        part = to_the_market(g)
        assert X.at(part.trader["at"]) and part.trader["until"] - part.clock() > 79_000
        shops, n = s.trade.shops, part.number
        assert shops.keeper(n) == "black_market" and shops.near() == n and not s.jobs._is_giver(n)
        rows = shops.rows(n)
        want = next(k for k, r in enumerate(rows) if r.pay and r.pay[0] == TOKEN and r.left)
        cost, left, key = rows[want].pay[1], rows[want].left, rows[want].key
        assert "you have" in g.say(f"/buy {want + 1}"), "a refusal: no contraband"
        assert rows[want].left == left
        assert not g.say(f"/give {TOKEN} {int(cost) + 3}", 1.0).startswith("Not done")
        said = g.say(f"/buy {want + 1}", 1.0)
        assert said.startswith("Bought") and "Contraband" in said, said
        assert g.bag()[TOKEN] == 3 and rows[want].left == left - 1
        assert "Sold" not in g.say("/sell contraband 1") and g.bag()[TOKEN] == 3, "no price in money"
        # away and back: what is sold out stays so, and he is still the black market
        at = part.trader["at"]
        shelf = [(r.key, r.left) for r in shops.rows(n)]
        go(g, beside(at, 12_000.0), 2.0)
        assert part.number is None and n not in s.world.things and shops.dump()["keepers"]
        go(g, beside(at, 200.0), 2.0)
        assert part.number not in (None, n) and shops.keeper(part.number) == "black_market"
        assert [(r.key, r.left) for r in shops.rows(part.number)] == shelf, key
        # his time is over: he waits until nobody is near, then he stands elsewhere
        part.trader["until"] = part.clock()
        g.play(seconds=1.0)
        assert part.number is not None
        go(g, beside(at, 12_000.0), 2.0)
        assert part.number is None and part.trader["at"] is None and 1_100 < part.trader["back"] - part.clock() <= 2_400
        assert not [w for w in shops.dump()["keepers"] if w.endswith("@%d,%d" % (round(at[0]), round(at[1])))]
        part.trader["back"] = part.clock()
        g.play(seconds=1.0)
        assert part.trader["at"] not in (None, at) and X.at(part.trader["at"])
        assert not g.faults.lines, g.faults.lines


def test_the_shop_page():
    from types import SimpleNamespace
    with Started(**ON) as g:
        part = to_the_market(g)
        turned = []
        window = SimpleNamespace(trade=g.server.trade, keeper=part.number, turn=turned.append)
        row, = X._at_keeper(window)
        row.go()
        page, = turned
        words = [line.name for line in page.lines() + page.fixed()]
        assert page.title() == "Lawless land" and all(len(w) <= shop_pages.LETTERS for w in words), words
        print("   ", words)


def test_the_marks_on_the_map():
    with Started(**ON) as g:
        s, part = g.server, X.now()
        go(g, inside(part), 4.0)
        e = {n for n in s.world.producer.entities if n in X.MARK_IDS}
        assert len(e) >= 1 and len(part.found) == 1 and part.marks.marks, (e, part.found)
        part.found = list(part.regions)
        g.play(seconds=10.0)
        assert sum(k != "market" for k in part.marks.marks) == len(part.regions) and "market" in part.marks.marks
        g.play(seconds=8.0)
        assert not [n for n in producer.ANNOUNCED if X.TEXT_FIRST <= n <= X.TEXT_LAST], "the game has them by now"
        assert not g.faults.lines, g.faults.lines


def test_what_a_death_takes():
    from ds.world import lost_gear
    with Started(**ON) as g:
        s, part = g.server, X.now()
        g.say(f"/give {TOKEN} 7", 1.0)
        here, there = s.world.player.position, inside(part)
        assert X._lost(s, here) == [], "only in lawless land"
        parts = [p for p in lost_gear.what_drops(s, there) if p.key == TOKEN]
        assert [p.count for p in parts] == [7]
        parts[0].take()
        g.play(seconds=0.5)
        assert TOKEN not in g.bag()
        try:
            parts[0].take()
            raise AssertionError("twice")
        except ValueError:
            pass
        g.say(f"/give {TOKEN} 7", 1.0), g.say(f"/give {X.SATCHEL} 1", 1.0)
        assert X.SATCHEL in g.bag() and [p.count for p in X._lost(s, there)] == [7], "a satchel takes no contraband (READ), so it keeps none"


def test_a_death_and_the_way_back():
    """With the real box of the dead: every piece of contraband is in one place at every moment."""
    from tests import test_lost_gear as T
    with Started(**{**T.ON, **ON}) as g:
        s, part = g.server, X.now()
        g.say(f"/give {TOKEN} 7", 1.0)
        boxed = lambda: sum(h[1] for row in s.lost_gear.rows for h in row["holds"] if h[0] == TOKEN)  # noqa: E731
        assert g.bag()[TOKEN] == 7 and boxed() == 0
        T.die(g), T.wake(g)
        assert g.bag().get(TOKEN) == 7 and boxed() == 0, "not in lawless land"
        s.lost_gear.give_up(s.lost_gear.rows[0])
        go(g, beside(inside(part), 1500.0), 7.0)
        assert X.active()
        T.die(g)
        assert g.bag().get(TOKEN, 0) == 0 and boxed() == 7
        g.play(seconds=1.0)
        T.wake(g)
        assert g.bag().get(TOKEN, 0) == 0 and boxed() == 7, (g.bag(), s.lost_gear.rows)
        row, = s.lost_gear.rows
        go(g, (row["place"][0] - 150, *row["place"][1:]), 3.0)
        number, = s.lost_gear.things
        T.go_to(g, number)
        T.tap(g)
        g.play(seconds=1.0)
        T.click(g, "Take everything")
        g.play(seconds=1.0)
        assert g.bag().get(TOKEN) == 7 and boxed() == 0 and not s.lost_gear.rows
        T.tap(g)
        assert g.bag().get(TOKEN) == 7, "once"
        # a full backpack: it stays in the box
        T.die(g), T.wake(g)
        row = s.lost_gear.rows[-1]
        assert boxed() == 7
        slots, size = s.world.bag.slots, s.world.bag.kind["slot_count"]
        kept, k = dict(slots), 0
        for n in range(size):
            slots.setdefault(n, (900_000 + n, "stone", 1))
        s.lost_gear.take(row)
        assert boxed() == 7 and TOKEN not in [key for _, key, _ in slots.values()]
        slots.clear(), slots.update(kept)
        s.lost_gear.take(row)
        g.play(seconds=1.0)
        assert boxed() == 0 and g.bag().get(TOKEN) == 7


def test_a_kept_world_keeps_it():
    from ds.world import progression
    with Started(ALTA_WORLD_START="1", **ON) as g:
        s, part = g.server, X.now()
        go(g, beside(inside(part)), 9.0)
        assert part.active
        s.end_join()
        progression.from_env(s)
        assert X.now() is part and not part.active and sum(isinstance(m, X.Lawless) for m in s.world.life.managers) == 1
        assert part.marks is None and part.trader


def test_the_file_keeps_it():
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    more = {**ON, "ALTA_PEOPLE": "0", "ALTA_TRADE": "1"}
    with Clock() as clock:
        v = One("lawless", clock, **more).join(seconds=4.0)
        part = X.now()
        v.play(beside(inside(part)), 5.0)
        found, trader = list(part.found), dict(part.trader)
        v.leave()
        w = One("lawless", clock, **more).join(seconds=0.5)
        again = X.now()
        assert again is not part and again.found == found and found
        assert math.dist(again.trader["at"], trader["at"]) < 1 and abs((again.trader["until"] - again.clock()) - (trader["until"] - part.clock())) < 5
        again.load({"seed": "622", "found": [], "market": None})
        assert again.found == found, "what lives is newer than the file"
        w.leave()


def test_another_world():
    with Started(ALTA_WORLD_SEED="7", **ON) as g:
        part = X.now()
        assert part is not None and part.regions and not X.at(g.server.world.outposts.start)
        go(g, inside(part), 9.0)
        assert X.active()


def test_with_the_owners_settings():
    """All switches of run_everything.bat: the key at a cache, then the key at the black market opens the window and a click buys."""
    import re
    from ds import server as SV
    from ds.world import shop_window as W
    text = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "switches/base_switches.bat"), encoding="utf-8", errors="replace").read()
    env = {k: v for k, v in re.findall(r'^set "(ALTA_\w+)=([^"]*)"', text, re.M) if "SAVE" not in k and "LOG" not in k}
    was = SV.DSProtocol.WORLD_MESSAGE_BITS_MAX
    SV.DSProtocol.WORLD_MESSAGE_BITS_MAX = SV.bunch_mod.SPLIT_PIECE_BITS * SV.world_packets(env["ALTA_WORLD_PACKETS"])    # read at the import
    try:
        with Started(**{**env, "ALTA_LAWLESS": "1", "ALTA_LOST_GEAR": "1"}) as g:
            part = X.now()
            tap = lambda: (g.play(seconds=0.3), g.play(F, seconds=0.13), g.play(seconds=2.0))  # noqa: E731
            go(g, beside(inside(part)), 9.0)
            g.server.loot.add_box(X.CACHE, inside(part), 0.0)
            g.play(seconds=1.0)
            tap()
            if env.get("ALTA_LOOT_WINDOW", "0") == "all":                # the first F shows what is in it, the second takes it
                assert not g.bag().get(TOKEN)
                tap()
            assert 1 <= g.bag().get(TOKEN, 0) <= 3 and part.marks.marks, g.faults.lines
            to_the_market(g)
            g.say(f"/give {TOKEN} 60", 1.0)
            had = g.bag()[TOKEN]
            tap()
            window = W._now
            names = [W.row_name(shown.row) for shown in window.rows]
            assert window.open and "Lawless land >" in names and any("Contraband" in n for n in names), names
            row = next(k for k, shown in enumerate(window.rows) if getattr(shown.row, "pay", None) and shown.row.pay[1] <= 30)
            cost = window.rows[row].row.pay[1]
            g.play(seconds=1.0)
            assert W.feed_click(window._body(), W._parts["rows"][row], W.R_ROW, W.RIGHT_CLICK)
            g.play(seconds=1.0)
            assert g.bag()[TOKEN] == had - cost, (had, cost, g.bag(), window.note)
            assert not [x for x in g.faults.lines if "LAWLESS" in x or "failed" in x] and not g.server.world_errors, g.faults.lines
    finally:
        SV.DSProtocol.WORLD_MESSAGE_BITS_MAX = was


if __name__ == "__main__":
    word = sys.argv[1] if len(sys.argv) > 1 else ""
    for name, test in list(globals().items()):
        if name.startswith("test_") and word in name:
            test()
            print("ok", name)
