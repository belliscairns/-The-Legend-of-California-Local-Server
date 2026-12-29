"""Leftovers with a mark and a seal, everything within 5 m down and back, designs, far furniture (build_tools.py, designs.py, build_far.py).
Run: PYTHONPATH=. python tests/test_build_tools.py [part of a name]"""
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import build_far as F, build_menu as M, build_place as BP, build_tools as T, building as B, designs as D, producer, storage, waymarks, word_filter  # noqa: E402
from ds.world.placing import Pose  # noqa: E402
from ds.world.trade import Refused, have  # noqa: E402
from tests.support import run, with_env  # noqa: E402
from tests.test_build_menu import begin, put  # noqa: E402
from tests.test_company_ranch import Land  # noqa: E402

BASE = {"ALTA_BUILD_MENU": "1", "ALTA_CLAIM_RULES": "0", "ALTA_LAND_CLAIM": "0", "ALTA_TENT": "0", "ALTA_SPAWNS": "", "ALTA_WILDLIFE": "0", "ALTA_BANDITS": "0"}


def refused(do, words):
    try:
        do()
    except Refused as ex:
        assert words in str(ex), ex
        return
    raise AssertionError("not refused: " + words)


class Yard(Land):
    """A ranch, and things put up at a place given from where one began."""

    def __init__(self, **more):
        super().__init__(**{**BASE, **more})

    def __enter__(self):
        super().__enter__()
        s = self.server
        self.placing, self.b, self.w = s.trade.placing, s.trade.placing.building, s.world
        x, y, z = self.home
        self.at(B.RANCH, 1500, 1500)
        return self

    def at(self, key, dx, dy, yaw=0.0, dz=0.0):
        p, (x, y, z) = self.placing, self.home
        for k in [k for k in self.w.things if k not in p.up and not self.b.is_part(k)]:
            self.w.remove_thing(k)
        before = set(p.up)
        p.put_up(key, paid=True, pose=Pose((x + dx, y + dy, z + dz), yaw, False, 9e9))
        return next(k for k in p.up if k not in before and p.up[k] == key)

    def go(self, dx, dy):
        x, y, z = self.home
        self.w.player.position = (x + dx, y + dy, z)

    def spots(self):
        return sorted((k, *(round(v) for v in self.w.things[n].place), round(BP.yaw_of(self.w.things[n]))) for n, k in self.up.items())


def test_off_the_same():
    with Yard(ALTA_BUILD_MORE="left") as g:
        assert T.now() is None and D.now() is None and not hasattr(g.b.menu, "_tools_hooked") and not hasattr(g.b.menu, "_designs_hooked")
        g.at("furniture_piano", 200, 0)
        page = M.Main(g.b.menu)
        assert not [ln.name for ln in page.lines() if "design" in ln.name or "Put back" in ln.name]
        assert not [ln.name for ln in M.Down(g.b.menu).lines() if "within" in ln.name]
        assert T.marks(waymarks._now) == {} if waymarks._now else True


def test_leftovers_are_marked_and_sealed():
    with Yard(ALTA_BUILD_MORE="left", ALTA_BUILD_TOOLS="mark", ALTA_MAP="1", ALTA_MAP_ZOOM="1", ALTA_MAP_MARKS="gear") as g:
        house = g.at("building_house_cabin", 600, 0)
        origin, _ = g.b.origin("building_house_cabin", g.w.things[house])
        plan = B.data()["plans"][B.data()["buildings"]["building_house_cabin"]["plan"]]["box"]
        mx, my, _ = g.b._at(origin, g.b.origin("building_house_cabin", g.w.things[house])[1], ((plan[0] + plan[2]) / 2, (plan[1] + plan[3]) / 2, 0))
        g.at("furniture_piano", mx - g.home[0], my - g.home[1])
        said = g.placing.take(house)
        assert "in a sack" in said, said
        number, box = next((n, b) for n, b in g.server.loot.boxes.items() if b.name == T.LEFTOVERS)
        assert box.holds.get("furniture_piano") == 1
        drag = g.server.loot_window.drag if hasattr(g.server, "loot_window") and hasattr(g.server.loot_window, "drag") else None
        assert not T.sealed(g.w, box)
        g.play(seconds=11.0)
        assert T.sealed(g.w, box), "nothing can be put in after 10 s"
        if drag is not None:
            assert not drag.takes(box)
        rows = waymarks._now.wanted()
        mark = rows[f"leftovers{number}"]
        assert mark[1][T.MARK_TITLE] == "Leftovers" and math.dist(mark[3], g.w.things[number].place) < 1
        g.play(seconds=2.0)
        assert f"leftovers{number}" in waymarks._now.hand.marks, "it is a mark of the world now"
        waymarks._now.step_ = "all"
        assert any(r and r[2] == waymarks._now.hand.marks[f"leftovers{number}"][0] and not r[3] for r in waymarks._now._rows(*g.home[:2])), "and on the compass"
        box.holds.clear()                                # it was emptied: taking has never had to wait
        assert not T.marks(waymarks._now)


def test_all_within_five_metres_and_back():
    with Yard(ALTA_BUILD_TOOLS="area", ALTA_STORAGE="1", ALTA_HOME="signs", ALTA_REST="1") as g:
        from ds.world import home_more as H
        g.go(0, 0)
        g.at("kit_piece_foundation_4m", 0, 0)
        g.at("kit_piece_wall4m", 0, 0)
        g.at("furniture_piano", 200, 200)
        full = g.at("storage_box_common_t1", -200, 200)
        g.at("kit_piece_wall4m", 0, 2000)
        g.go(0, 0)
        g.w.things and g.server.trade.storage.box(full).put("stone", 5, 10)
        was, start = g.spots(), g.bag()
        page = M.Down(g.b.menu)
        first = page.lines()[0]
        assert first.name == "Take down all within 5 m: 4", first.name
        said = first.act()
        g.play(seconds=2.0)
        assert "3 things are down" in said and "1 stay" in said, said
        assert full in g.up and g.server.trade.storage.box(full).count("stone") == 5 and sum(k == "kit_piece_wall4m" for k in g.up.values()) == 1
        got = {k: n - start.get(k, 0) for k, n in g.bag().items() if n != start.get(k, 0)}
        want = {}
        for key in ("kit_piece_foundation_4m", "kit_piece_wall4m"):
            for item, n in B.data()["kit"][key]["cost"]:
                want[item] = want.get(item, 0) + n
        assert got == {**want, "furniture_piano": 1}, (got, want)
        row = next(ln for ln in M.Main(g.b.menu).lines() if ln.name.startswith("Put back all"))
        assert row.name == "Put back all 3 things"
        gone = g.bag()
        g.say("/clearinventory")
        refused(row.act, "you lack")
        assert len(T.now().steps) == 1 and len(g.up) == 3, "a refusal changes nothing"
        for k, n in gone.items():
            g.server.giver.give(k, float(n))
        g.play(seconds=2.0)
        row.act()
        g.play(seconds=1.0)
        assert g.spots() == was and g.bag() == start, "as it was, nothing lost and nothing won"
        refused(T.now().back, "nothing to put back")
        # the land itself is never taken, and nobody loses a thing where nothing stands
        g.go(1500, 1500)
        refused(T.now().take_all, "nothing of yours")


def test_a_sign_keeps_its_words():
    with Yard(ALTA_BUILD_TOOLS="area", ALTA_HOME="signs", ALTA_REST="1") as g:
        from ds.world import home_more as H
        B._data = None
        g.b.menu.can_show(H.BLANK)
        n = g.at(H.BLANK, 100, 0)
        g.go(0, 0)
        H.now().write(n, "Keep out")
        T.now().take_all()
        g.play(seconds=1.5)
        assert not H.now().signs
        T.now().back()
        assert [H.now().words(k) for k in g.up if g.up[k] == H.BLANK] == ["Keep out"]
    B._data = None


def hut(g, x=0, y=0):
    g.at("kit_piece_foundation_4m", x, y)
    g.at("kit_piece_foundation_4m", x + 400, y)
    g.at("kit_piece_wall4m", x, y)
    g.at("kit_piece_wall4m", x + 400, y - 400, 90.0)
    g.at("furniture_piano", x + 200, y - 200)


def test_a_design_kept_and_put_up():
    with Yard(ALTA_BUILD_TOOLS="designs") as g:
        g.go(0, 0)
        hut(g)
        page = next(ln for ln in M.Main(g.b.menu).lines() if ln.name.startswith("My designs"))
        assert page is not None
        said = D.now().keep()
        assert said == "Kept as Design 1: 5 pieces.", said
        design = D.now().all[0]
        assert design["pieces"][0]["at"] == [0.0, 0.0, 0.0] and design["pieces"][0]["key"] == "kit_piece_foundation_4m"
        assert json.loads(json.dumps(D.now().dump())) == D.now().dump()
        g.say("/clearinventory")
        mine = D._pages()(g.b.menu).lines()
        one = D._pages().lines and mine[1]
        assert one.name.startswith("Design 1, 5 pieces")
        x, y, z = g.home
        pose = Pose((x - 1500, y + 300, z), 90.0)
        before = g.spots()
        refused(lambda: D.now().put_up(design, pose), "you lack")
        assert g.spots() == before
        for keys, n in D.now().costs(design):
            g.server.giver.give(keys if isinstance(keys, str) else keys[0], float(n))
        g.play(seconds=3.0)
        # through the menu: shown first, then F
        from ds.world.build_menu import Item
        item = Item(D.KEY, D.now().costs(design), house=True)
        item.design = design
        g.b.menu._begin(item, None)
        assert isinstance(g.b.menu.shown, D.Shown) and len(g.b.menu.shown.numbers) == 5, "the corner piece and four posts"
        ghosts = list(g.b.menu.shown.numbers)
        g.b.menu.shown.spot = BP.Spot(pose.at, pose.yaw)
        said = g.b.menu.confirm()
        assert said == "Design 1 stands: 5 pieces.", (said, g.b.menu.why)
        assert not [n for n in ghosts if n in g.w.things] and g.b.menu.shown is None
        g.play(seconds=0.5)
        assert not g.bag(), g.bag()
        new = [r for r in g.spots() if r not in before]
        assert len(new) == 5
        want = sorted((p["key"], *(round(v) for v in g.b._at(pose.at, 90.0, p["at"]))) for p in design["pieces"])
        assert sorted(r[:4] for r in new) == want, (new, want)
        refused(lambda: D.now().ask(design, pose), "a piece of yours")
        refused(lambda: D.now().ask(design, Pose((x + 9000, y, z), 0.0)), "edge of your land")


def test_a_design_all_or_nothing():
    with Yard(ALTA_BUILD_TOOLS="designs") as g:
        hut(g)
        D.now().keep()
        design = D.now().all[0]
        for keys, n in D.now().costs(design):
            g.server.giver.give(keys if isinstance(keys, str) else keys[0], float(n))
        g.play(seconds=3.0)
        bag, before, things = g.bag(), g.spots(), len(g.w.things)
        x, y, z = g.home
        add, count = g.w.add_thing, [0]

        def few(spawn, *a, **k):
            count[0] += 1
            if count[0] > 3:
                raise ValueError("no room")
            return add(spawn, *a, **k)
        g.w.add_thing = few
        try:
            refused(lambda: D.now().put_up(design, Pose((x - 1500, y + 300, z), 0.0)), "no room")
        finally:
            g.w.add_thing = add
        assert g.bag() == bag and g.spots() == before and len(g.w.things) == things
        # saved, damaged and full
        dump = D.now().dump()
        D.now().load(json.loads(json.dumps(dump)))
        assert D.now().dump() == dump
        try:
            D.now().load([{"name": "x", "pieces": [{"key": "kit_piece_wall4m", "at": [0, 0], "yaw": 0}]}])
        except ValueError:
            pass
        assert D.now().dump() == dump, "a list that cannot be read changes nothing"
        for _ in range(D.MOST - 1):
            D.now().keep()
        assert len({d["name"] for d in D.now().all}) == D.MOST
        refused(D.now().keep, "forget one first")
        assert "is forgotten" in D.now().forget(D.now().all[0])


def test_furniture_and_boxes_sleep():
    with Yard(ALTA_BUILD_FAR="1", ALTA_FAR_THINGS="1", ALTA_STORAGE="1") as g:
        store = g.server.trade.storage
        for i in range(60):
            g.at("furniture_piano", 3500 + 300 * (i % 10), 300 * (i // 10))
            if i % 10 == 9:
                F._now.step()
        box = g.at("storage_box_common_t1", 3500, 2500)
        store.box(box).slots.clear()                     # the box of the test before waits for the next of its kind (storage.py)
        store.box(box).put("stone", 7, 10)
        fire = g.at("processing_station_campfire", 3500, 3100)
        assert len(g.up) == 63, "40 was the end"
        was = g.spots()
        saved = store.dump_boxes()
        full = g.w.used_bits()
        g.go(40000, 0)
        F._now.step()
        assert box in F._now.asleep and fire not in F._now.asleep and len(F._now.asleep) == 61, len(F._now.asleep)
        slept = g.w.used_bits()
        assert full - slept > 60 * 600, (full, slept)
        assert g.spots() == was and store.dump_boxes() == saved, "it is saved while it sleeps"
        g.go(3500, 2000)
        for _ in range(12):
            t = time.perf_counter()
            F._now.step()
            took = time.perf_counter() - t
            g.go(3500, 2000)
        assert not F._now.asleep and g.spots() == was and took < 0.05, (len(F._now.asleep), took)
        new = next(n for n, k in g.up.items() if k == "storage_box_common_t1")
        assert new != box and store.box(new).items() == {"stone": 7}, "what is in it goes along"
        assert store.dump_boxes() == saved
        print(f"{full - slept} bits free while 61 things sleep, a step {took * 1000:.1f} ms")


def test_many_things_fit():
    with Yard(ALTA_BUILD_FAR="1", ALTA_FAR_THINGS="1") as g:
        for i in range(400):
            g.at("furniture_piano", 3500 + 300 * (i % 20), 300 * (i // 20))
            if i % 10 == 9:
                F._now.step()
        assert g.w.used_bits() <= g.w.thing_room, "the messages keep their room"
        for i in range(39):                              # and the post of the ranch
            g.at("processing_station_campfire", -400 * (i % 8), 3000 + 400 * (i // 8))
        refused(lambda: g.at("processing_station_campfire", -4000, 9000), "40 things stand already")
        for i in range(10):
            g.at("furniture_piano", -3000 - 300 * i, 0)
        refused(lambda: g.at("furniture_piano", -9000, 0), "450 things")


def test_without_the_word_forty_is_the_end():
    with Yard(ALTA_BUILD_FAR="1") as g:
        for i in range(39):
            g.at("furniture_piano", 3500 + 300 * i, 0)
        refused(lambda: g.at("furniture_piano", 0, 0), "40 things stand already")
        g.go(60000, 0)
        F._now.step()
        assert not F._now.asleep


def test_hard_words():
    import codecs
    bad = codecs.decode("fuvg", "rot13")
    assert word_filter.clean(f"No {bad} here") == f"No {bad} here", "off: the same"

    def go():
        assert word_filter.clean(f"No {bad} here") == "No **** here" and word_filter.clean(bad.upper() + "ty") == "******"
        for fine in ("Scunthorpe grass, Dickens, class, assassin", "chinking, spicy, prickly pear", "Keep out", ""):
            assert word_filter.clean(fine) == fine
        assert word_filter.clean(bad.replace("i", "1")) == "****"
    with_env(go, ALTA_WORD_FILTER="1")


if __name__ == "__main__":
    run(globals())
