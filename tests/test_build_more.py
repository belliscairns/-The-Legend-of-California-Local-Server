"""Undo, double doors, the buildings' own things, Workshop Ingenuity, building sites, leftovers, won furnishings (ds/world/build_more.py).
Run: PYTHONPATH=. python tests/test_build_more.py"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import build_menu as M, build_more as X, build_place as BP, building as B, producer, prompts  # noqa: E402
from ds.world.local_world import LocalWorld  # noqa: E402
from ds.world.trade import Refused  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_build_menu import Built as Plain, begin, on_land, put  # noqa: E402


class Built(Plain):
    def __enter__(self):
        super().__enter__()
        s = self.server
        s.world.player.position = (*s.world.player.position[:2], s.trade.placing.land.z)
        self.placing, self.b = s.trade.placing, s.trade.placing.building
        return self

    def house(self, key, ahead=2000.0):
        before = set(self.up)
        self.placing.put_up(key, ahead=ahead, paid=True)
        return next(n for n in self.up if n not in before and self.up[n] == key)


def refused(do, words):
    try:
        do()
    except Refused as ex:
        assert words in str(ex), ex
        return
    raise AssertionError("not refused: " + words)


def test_off_nothing_changes():
    with Built() as g:
        on_land(g)
        assert getattr(g.menu, "more", None) is None and B.kit_row(X.DOUBLE)["mesh"] == 1891 and "shown" not in B.kit_row(X.DOUBLE)
        n = g.house(X.MILL_HOUSE)
        assert X.MILL not in g.up.values() and not g.b._stand.__name__.startswith("more")
        page = M.Main(g.menu, 0)
        assert not [ln.name for ln in page.lines() if "again" in ln.name or "Won" in ln.name or "Put back" in ln.name]
        item = M.Item(X.MILL_HOUSE, g.b.cost(X.MILL_HOUSE, True), house=True)
        assert not [ln.name for ln in M.Choice(g.menu, 0, page, item).lines() if "site" in ln.name]
        assert n in g.up
        g.ok()


def test_undo_and_redo():
    with Built(ALTA_BUILD_MORE="undo") as g:
        on_land(g)
        g.give(timber_base=300, stone=100, lumber_base=100)
        start = g.bag()
        a, na = put(g, "kit_piece_foundation_4m", 500, 0)
        w, nw = put(g, "kit_piece_wall4m", 300, 0)
        g.menu.stop()
        paid, at = g.bag(), tuple(w.place)
        g.play(seconds=0.5)
        g.tap(46)
        g.click("Take down again: Wall")
        assert nw not in g.up and na in g.up, g.up
        assert g.bag()["timber_base"] > paid["timber_base"]
        g.play(seconds=0.6)
        g.click("Put back: Wall")
        new = next(n for n, k in g.up.items() if k == "kit_piece_wall4m")
        assert tuple(g.server.world.things[new].place) == at and g.bag() == paid
        g.menu.more.undo()
        g.menu.more.undo()
        assert list(g.up.values()) == [B.RANCH] and g.bag() == start
        refused(g.menu.more.undo, "nothing to take down")
        g.say("/clearinventory")
        refused(g.menu.more.redo, "lack")
        assert len(g.menu.more.undone) == 2 and list(g.up.values()) == [B.RANCH], "a refusal keeps the step"
        g.ok()


def test_a_double_door_of_two_leaves():
    with Built(ALTA_BUILD_MORE="double", ALTA_BUILD_SOLID="1") as g:
        s = g.server
        on_land(g)
        g.give(timber_base=300, stone=100)
        put(g, "kit_piece_foundation_4m", 500, 0)
        wall, _ = put(g, "kit_piece_wall4m_door_double", 300, 0)
        begin(g, X.DOUBLE)
        door, n = put(g, X.DOUBLE, 300, 0)
        g.menu.stop()
        w = BP.Piece("kit_piece_wall4m_door_double", wall.place, BP.yaw_of(wall))
        right = g.b.parts[n][0]
        leaves = [s.world.things[k] for k in (n, right)]
        ends = []
        for t in leaves:
            dx, dy = BP.turned(0.0, 135.6, BP.yaw_of(t))
            ends.append((t.place[0] + dx, t.place[1] + dy))
        assert abs(math.dist(leaves[0].place[:2], leaves[1].place[:2]) - 280) < 1 and math.dist(*ends) < 12, "they meet in the middle"
        assert math.dist(X.home(door)[:2], w.spot(0.0, -400.0)) < 1
        assert sorted(g.menu.doors()) == sorted([n, right])
        g.play(seconds=1.2)
        assert all(prompts.shown(s.world, k) is not None for k in (n, right))
        shut = [BP.yaw_of(t) for t in leaves]
        for k in (n, right):
            g.menu.swing(k)
        turned_ = [(t.entity.rotation[1] - y + 180) % 360 - 180 for t, y in zip(leaves, shut)]
        assert abs(turned_[0]) == abs(turned_[1]) == 90 and turned_[0] == -turned_[1], turned_
        # a second one does not go into the same wall
        begin(g, X.DOUBLE)
        g.look(300, 0)
        assert g.menu.confirm() == "" and "already" in g.menu.why
        g.menu.stop()
        # saved: at its own zero point, shut; and back as two leaves
        saver = LocalWorld({})
        saver.restore(s.trade, None)
        rows = json.loads(json.dumps(saver.snapshot()["camp"]))
        row = next(r for r in rows if r["key"] == X.DOUBLE)
        assert math.dist(row["place"][:2], w.spot(0.0, -400.0)) < 1 and row["yaw"] == shut[0]
        for k in list(g.up):
            s.world.remove_thing(k)
        g.up.clear()
        g.b.tidy()
        LocalWorld({"camp": rows}).restore(s.trade, None)
        g.b.tidy()
        n2 = next(k for k, key in g.up.items() if key == X.DOUBLE)
        assert s.world.things[n2].place == door.place and len(g.b.parts[n2]) == 1
        before = g.bag().get("timber_base", 0)
        part = g.b.parts[n2][0]
        g.menu.take(n2, X.DOUBLE)
        g.play(seconds=0.5)
        assert part not in s.world.things and g.bag()["timber_base"] == before + 4
        g.ok()


def test_the_doors_of_the_shed():
    with Built(ALTA_BUILD_MORE="double", ALTA_BUILD_PIECES="60") as g:
        on_land(g)
        n = g.house("building_storage_shed")
        assert len(g.menu.doors()) == 2, g.menu.doors()
        known = list(g.b.parts[n])
        g.play(seconds=1.5)
        g.b.tidy()
        assert g.b.parts[n] == known, "only once"
        g.placing.take(n)
        assert not [k for k in known if k in g.server.world.things]
        g.ok()


def test_the_mill_and_the_sign():
    with Built(ALTA_BUILD_MORE="objects") as g:
        on_land(g)
        n = g.house(X.MILL_HOUSE)
        mill = X.mill_of(g.b, n)
        assert mill in g.up and g.up[mill] == X.MILL and X.house_of(g.b, mill) == n
        refused(lambda: g.placing.take(mill), "Lumber Mill")
        saver = LocalWorld({})
        saver.restore(g.server.trade, None)
        rows = json.loads(json.dumps(saver.snapshot()["camp"]))
        for k in list(g.up):
            g.server.world.remove_thing(k)
        g.up.clear()
        g.b.tidy()
        LocalWorld({"camp": rows}).restore(g.server.trade, None)
        g.b.tidy()
        assert list(g.up.values()).count(X.MILL) == 1, "the saved one is the one"
        house = next(k for k, key in g.up.items() if key == X.MILL_HOUSE)
        back = g.placing.gives_back(X.MILL_HOUSE)
        g.say("/clearinventory")
        want = {}
        real = g.server.trade.hand_over
        g.server.trade.hand_over = lambda items, keep=False: want.update(items) or ""
        g.placing.take(house)
        g.server.trade.hand_over = real
        assert want == back, (want, back)
        assert X.MILL not in g.up.values(), "the mill came with the house and gives nothing"
        post = g.house(X.POST_HOUSE)
        assert post in g.b._signed
        g.ok()


def test_workshop_ingenuity():
    with Built(ALTA_BUILD_MORE="workshop") as g:
        on_land(g)
        kiln = g.house("processing_station_kiln", 450.0)
        from ds.world.crafting import Job, recipes
        name, r = next((k, r) for k, r in recipes().items() if "kiln" in r["by"])
        job = Job(name, 1, 12.0)
        assert X.speed(g.server.trade, job, 12.0) == 12.0
        g.house("building_workshop", 2000.0)
        assert X.ingenuity(g.server.world, kiln) and abs(X.speed(g.server.trade, job, 12.0) - 10.0) < 1e-9
        other = next(k for k, r in recipes().items() if "campfire" in r["by"] and "kiln" not in r["by"])
        assert X.speed(g.server.trade, Job(other, 1, 12.0), 12.0) == 12.0
        os.environ["ALTA_BUILD_MORE"] = "undo"
        assert X.speed(g.server.trade, job, 12.0) == 12.0
        g.ok()


def test_workshop_ingenuity_counts_once():
    """Both marks of it at once: build_more.py (what one makes oneself) and station_work.py (a station's own queue)."""
    with Built(ALTA_BUILD_MORE="workshop", ALTA_STATIONS="1", ALTA_STATION_WORK="1", ALTA_WINDOW_PAGES="1", ALTA_SHOP_WINDOW="buy") as g:
        on_land(g)
        from ds.world import station_work, stations, upgrades
        from ds.world.crafting import recipes
        trade, part = g.server.trade, station_work.of(g.server.trade)
        kiln = g.house("processing_station_kiln", 450.0)
        g.house("building_workshop", 2000.0)
        part._houses = lambda place: ["Workshop"]
        assert X.ingenuity(g.server.world, kiln) and station_work.WORKSHOP in part.buffs(kiln)
        name, r = next((k, r) for k, r in recipes().items() if set(r["by"]) == {"kiln"} and not part.locked(k, kiln))
        for key, count in r["costs"]:
            trade.giver.give(key if isinstance(key, str) else key[0], count * 2)
        g.play(seconds=1.0)
        fire = stations._kept["stations"].fire(kiln)
        fire.slots = {0: [next(k for k, f in stations.FUELS.items() if f.faster == 0.0 and stations.fits("processing_station_kiln", k)), 50.0]}
        asked = []
        real, upgrades.piece = upgrades.piece, lambda t, job: asked.append(job) or real(t, job)
        taken = g.server.trade.stations.take_fuel
        g.server.trade.stations.take_fuel = lambda *a, **k: asked.append(a) or taken(*a, **k)
        try:
            trade.crafting.start(name, 1)
            lane = part.machine(kiln)
            assert lane.lanes or lane.queue, "/craft gives it to the station's own queue"
            part._fill(lane, kiln)
            before, part._clock = lane.lanes[0].done, g.server.world.clock
            part._run(lane, kiln, 5.0)
            assert abs(lane.lanes[0].done - before - 6.0) < 1e-6, (lane.lanes[0].done, before)
            assert abs(fire.burnt - 4.5 * (1.0 + station_work.FUEL_BASE.get("processing_station_kiln", 0.0))) < 1e-6 and not asked, (fire.burnt, asked)
        finally:
            upgrades.piece = real
        g.ok()


def test_less_fuel():
    with Built(ALTA_BUILD_MORE="workshop", ALTA_STATIONS="1") as g:
        on_land(g)
        from ds.world import stations
        made = stations._kept["stations"]
        kiln = g.house("processing_station_kiln", 450.0)
        fire = made.fire(kiln)
        seen = []
        work = fire.work
        fire.work = lambda seconds, now: seen.append(seconds) or work(seconds, now)
        fire.slots = {0: ["timber_base", 5.0]}
        took = made.take_fuel(kiln, 10.0)
        assert seen == [10.0] and took == 10.0
        g.house("building_workshop", 2000.0)
        fire.busy_until = 0.0
        took = made.take_fuel(kiln, 10.0)
        assert abs(seen[1] - 9.0) < 1e-9 and abs(took - 10.0) < 1e-6
        g.ok()


def test_a_building_site():
    post = X.POST_HOUSE
    with Built(ALTA_BUILD_MORE="site") as g:
        s = g.server
        on_land(g)
        cost = {k if isinstance(k, str) else k[0]: n for k, n in g.b.cost(post, True)}
        half = {k: max(1.0, n // 2) for k, n in cost.items()}
        g.give(**half)
        g.play(seconds=0.5)
        g.tap(46)
        g.click("Houses and workshops", 1 if False else __import__("ds.world.shop_window", fromlist=["x"]).LEFT_CLICK)
        g.click("Trading Post", __import__("ds.world.shop_window", fromlist=["x"]).LEFT_CLICK)
        g.click("Mark a building site")
        assert g.menu.shown is not None, g.menu.why
        g.look(1200, 0)
        assert g.menu.confirm(), g.menu.why
        sites = g.menu.more.sites
        site, = sites.sites
        assert post not in g.up.values() and g.bag() == half and site.number in s.world.things
        refused(lambda: sites.begin(post, site.pose), "already")
        s.world.player.position = (site.place[0] - 200, site.place[1], s.world.player.position[2])
        g.play(seconds=0.4)
        g.tap(25)
        assert g.window.open and g.window.page.title().startswith("Building site"), g.window.page
        g.click("Put in what I have")
        assert g.bag() == {} and site.given == half and sites.lacks(site), site.given
        g.play(seconds=0.6)
        g.click("Put in what I have")
        assert g.bag() == {} and "nothing" in g.window.note.lower(), g.window.note
        # saved and back
        rows = json.loads(json.dumps(sites.dump()))
        fresh = X.Sites(g.b)
        fresh.load(rows)
        assert fresh.dump() == rows
        # a ranch with a site on it stays
        ranch = next(n for n, k in g.up.items() if k == B.RANCH)
        refused(lambda: g.placing.take(ranch), "building site")
        g.give(**{k: n - half[k] + 3 for k, n in cost.items()})
        g.click("Put in what I have")
        assert post in g.up.values() and not sites.sites and site.number not in s.world.things and not g.b.ghosts
        assert g.bag() == {k: 3.0 for k in cost}, g.bag()
        # given up: all comes back
        house = next(n for n, k in g.up.items() if k == post)
        pose = site.pose
        g.placing.take(house)
        g.play(seconds=0.5)
        have = g.bag()
        sites.begin(post, pose)
        s.world.player.position = (*sites.sites[0].place[:2], s.world.player.position[2])
        sites.sites[0].given = {"timber_base": 2.0}
        sites.stop(sites.sites[0])
        g.play(seconds=0.5)
        assert g.bag() == {**have, "timber_base": have.get("timber_base", 0) + 2} and not sites.sites
        g.ok()


def test_leftovers():
    with Built(ALTA_BUILD_MORE="left", ALTA_LOOT="drops") as g:
        s = g.server
        on_land(g)
        house = g.house(X.POST_HOUSE)
        origin, yaw = g.b.origin(X.POST_HOUSE, s.world.things[house])
        x0, y0, x1, y1 = B.data()["plans"]["TradingPost"]["box"]
        from ds.world.placing import Pose
        g.placing.put_up("processing_station_campfire", pose=Pose(g.b._at(origin, yaw, ((x0 + x1) / 2, (y0 + y1) / 2, 0.0)), 0.0, False, 9000.0))
        g.placing.put_up("processing_station_campfire", pose=Pose((s.world.player.position[0] - 400, *s.world.player.position[1:]), 0.0, False))
        g.placing.take(house)
        assert list(g.up.values()).count("processing_station_campfire") == 1, "the one outside stands"
        box = next(b for b in s.trade.loot.boxes.values() if b.name == "Leftovers")
        assert box.holds == g.placing.gives_back("processing_station_campfire")
        g.ok()


def test_a_drafting_table_opens_the_menu():
    with Built(ALTA_BUILD_MORE="draft") as g:
        on_land(g)
        g.house("drafting_table", 150.0)
        g.play(seconds=0.4)
        g.tap(25)
        assert g.window.open and isinstance(g.window.page, M.Main), g.window.page
        g.ok()


def test_won_by_a_challenge():
    from ds.world import challenges
    with Built(ALTA_BUILD_MORE="unlocks", ALTA_CHALLENGES="1") as g:
        B._data = None
        try:
            on_land(g)
            g.b.placing.row("prop_tools_saw_a")
            _, Won = X._pages()
            page = Won(g.menu, 0, M.Main(g.menu, 0))
            assert all(ln.name.startswith("- ") for ln in page.lines()) and "Woodcutter III" in page.lines()[3].name
            assert not [n for n in producer.ANNOUNCED if 23700 <= n <= 23799]
            challenges.current.done.add("CRI_Journal_Player_Woodcutter_3")
            assert sum(ln.act is not None for ln in page.lines()) == 4
            g.give(iron_bar=1)
            g.menu.choose(M.Item("prop_tools_saw_a", B.data()["furnish"]["prop_tools_saw_a"]["costs"], made=1.0))
            g.play(seconds=0.5)
            assert 23703 in producer.ANNOUNCED
            g.look(200, 200)
            assert g.menu.confirm(), g.menu.why
            n = next(k for k, key in g.up.items() if key == "prop_tools_saw_a")
            assert g.bag() == {}
            said = g.menu.take(n, "prop_tools_saw_a")
            g.play(seconds=2.0)
            assert g.bag() == {"iron_bar": 1}, (g.bag(), said, [b.holds for b in g.server.trade.loot.boxes.values()] if g.server.trade.loot else 0)
            g.ok()
        finally:
            B._data = None
            for n in range(23700, 23800):
                producer.ANNOUNCED.pop(n, None)


if __name__ == "__main__":
    run(globals(), sort=False)
