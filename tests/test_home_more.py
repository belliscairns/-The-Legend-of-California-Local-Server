"""Beds one makes, public beds, trophies, signs, comfort that is seen (ds/world/home_more.py).
Run: PYTHONPATH=. python tests/test_home_more.py [part of a name]"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import build_menu, building as B, fishing, home_more as H, inventory, loot, ranch_more as X, rest, shop_window as W  # noqa: E402
from ds.world.placing import Pose  # noqa: E402
from ds.world.trade import Refused, have  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_company_ranch import Land  # noqa: E402
from tests.test_trade_play import CASH, COINS  # noqa: E402

BASE = {"ALTA_BUILD_MENU": "1", "ALTA_REST": "1", "ALTA_CLAIM_RULES": "0", "ALTA_LAND_CLAIM": "0", "ALTA_TENT": "0", "ALTA_SPAWNS": "", "ALTA_WILDLIFE": "0",
        "ALTA_BANDITS": "0"}


class Home(Land):
    def __init__(self, **more):
        super().__init__(**{**BASE, **more})

    def __enter__(self):
        B._data = None                                   # its rows are read once in a run, with the words of the switch
        return super().__enter__()

    def __exit__(self, *a):
        super().__exit__(*a)
        B._data = None

    def at(self, key, dx, dy, yaw=0.0):
        s = self.server
        p, (x, y, z) = s.trade.placing, self.home
        for k in [k for k in s.world.things if k not in p.up and not p.building.is_part(k)]:
            s.world.remove_thing(k)                      # what the world put there itself
        before = set(p.up)
        p.put_up(key, paid=True, pose=Pose((x + dx, y + dy, z), yaw, False, 9000.0))
        return next(k for k in p.up if k not in before and p.up[k] == key)

    def house(self):
        self.server.trade.placing.building.building_at = lambda *a, **k: ["House"]

    def give(self, key, n=1):
        self.server.trade.giver.give(key, float(n))
        self.play(seconds=2.0)


def refused(do, words):
    try:
        do()
    except Refused as ex:
        assert words in str(ex), ex
        return
    raise AssertionError("not refused: " + words)


def slot_of(g, key):
    return next(n for n, row in g.server.trade.bag.slots.items() if row[1] == key)


def test_off_the_same():
    with Home() as g:
        menu = g.server.trade.placing.building.menu
        assert H.now() is None and not menu.can_show(H.SINGLE) and not menu.can_show(H.BLANK)
        assert "stand_in" not in str(B.data()["placed"].get(H.SINGLE))
        assert not [x for x in build_menu.Main(menu).lines() if "Comfort" in x.name]
        n = g.at("furniture_piano", 500, 0)
        assert not hasattr(g.server.trade.placing, "_home_hooked") and n in g.up


def test_the_numbers_are_the_games():
    for key in H._arms:
        assert key in inventory.ITEMS, key
    for names in H.HEAD_VALUES.values():
        for name in names:
            assert "trophy_head_" + name in inventory.ITEMS, name
    assert H.worth(H.HEADS, "trophy_head_deer_stag") == 6 and H.worth(H.HEADS, "trophy_head_nightfang") == 15
    assert H.worth(H.ARMS, "rifle_bolt_action") == 3 and H.worth(H.ARMS, "trophy_head_boar") is None and H.worth(H.HEADS, "rope") is None
    fish = next(iter(fishing.data()["fish"]))
    assert H.worth(H.FISH, fish) >= 0 and H.worth(H.FISH, "rope") is None
    from ds.world.outposts import FILE
    for kind in json.loads(FILE.read_text())["kinds"].values():
        assert kind["stands"]["bed"]["recipe"] in H.MESHES


def test_a_single_bed_is_made():
    with Home(ALTA_HOME="beds,comfort") as g:
        g.ranch()
        menu, bag = g.server.trade.placing.building.menu, g.server.trade.bag
        item = next(i for i in menu.furniture()["Beds and seats"] if i.key == H.SINGLE)
        assert sorted(map(tuple, item.costs)) == [("cloth", 30.0), ("feather", 10.0), ("lumber_base", 75.0)]
        page = build_menu.Choice(menu, 0, None, item)
        assert "- Sleep: 45 min well rested, +10 comfort" in [x.name for x in page.lines()]
        n = g.at(H.SINGLE, 500, 0)
        me = rest.now()
        assert me.is_bed(n) and me.length(n) == 2700
        me.claimed.add(me._spot(n))
        g.server.trade.placing.take(n)
        g.play(seconds=2.0)
        assert have(bag, H.SINGLE) == 1, "it comes back as itself"


def test_trophies():
    with Home(ALTA_HOME="trophies,comfort", ALTA_DURABILITY="1") as g:
        g.ranch(), g.house()
        p, me, r, bag = g.server.trade.placing, H.now(), rest.now(), g.server.trade.bag
        n = g.at(H.HEADS, 500, 0)
        assert r.comfort() == 1 and "+1 comfort" in g.red, g.red
        g.before(n)
        g.give("trophy_head_deer_stag"), g.give("trophy_head_nightfang")
        page = H._pages()["plaque"](W.current(g.server.trade), n)
        rows = page.lines()
        assert [x.name[-3:] for x in rows] == ["+15", " +6"], [x.name for x in rows]
        old = rows[0].act
        assert "hangs there now" in rows[0].act() and r.comfort() == 16 and have(bag, "trophy_head_nightfang") == 0
        refused(old, "take down what hangs")
        saved = json.loads(json.dumps(me.dump()))
        assert page.lines()[0].name.startswith("Take down")
        page.lines()[0].act()
        g.play(seconds=2.0)
        assert r.comfort() == 1 and have(bag, "trophy_head_nightfang") == 1 and not me.trophies
        # a weapon keeps its wear
        w = g.at(H.ARMS, 500, 400)
        g.before(w)
        g.give("axe_t3")
        keeper = loot.wear_keeper(g.server.world)
        slot = slot_of(g, "axe_t3")
        entity = bag.slots[slot][0]
        keeper.track(entity, "axe_t3")
        keeper.state[entity]["now"] = 7.0
        me.hang(w, slot, "axe_t3")
        assert have(bag, "axe_t3") == 0 and r.comfort() == 1 + 3
        assert "again" in p.take(w), "with the plaque comes what hung there"
        g.play(seconds=2.0)
        assert have(bag, "axe_t3") == 1 and have(bag, H.ARMS) == 1 and not me.trophies
        assert keeper.state[bag.slots[slot_of(g, "axe_t3")][0]]["now"] == 7.0
        # saved and read again; what cannot be read changes nothing
        me.load({"trophies": {me.spot(n): {"key": "trophy_head_nightfang"}}})
        assert r.comfort() == 16 and saved["signs"] == {}
        try:
            me.load({"trophies": {"x": {"key": "a", "now": math.inf}}})
        except ValueError:
            pass
        assert r.comfort() == 16


def test_given_back_when_the_world_is_not_saved():
    with Home(ALTA_HOME="trophies") as g:
        g.ranch()
        me, trade = H.now(), g.server.trade
        n = g.at(H.HEADS, 500, 0)
        me.trophies[me.spot(n)] = {"key": "trophy_head_boar"}
        assert trade.outside(refund_placed=True).get("trophy_head_boar") == 1 and "trophy_head_boar" not in trade.outside(refund_placed=False)
        assert me.refunded() == (not me.dump()["trophies"]), "either in the world or in the backpack, never both"


def test_signs():
    with Home(ALTA_HOME="signs") as g:
        s, me = g.server, H.now()
        g.ranch()
        menu = s.trade.placing.building.menu
        assert any(i.key == H.BLANK for i in menu.furniture()["Decoration"])
        n = g.at(H.BLANK, 1000, 0)
        g.before(n)
        assert "Black Creek" in g.say("/build sign Black Creek, keep out!")
        assert me.words(n) == "Black Creek, keep out!"
        g.play(seconds=1.0)
        assert "Sign: Black Creek, keep out!" in g.red
        seen = len(g.red)
        g.play(seconds=2.0)
        assert len(g.red) == seen, "once, not all the time"
        g.open(n)
        assert "Welcome" in g.names(), g.names()
        g.click("Welcome")
        assert me.words(n) == "Welcome" and me.dump()["signs"]
        again = H.Home(s)
        again.load(json.loads(json.dumps(me.dump())))
        assert again.words(n) == "Welcome"
        s.trade.placing.take(n)
        assert not me.signs and s.trade.placing.gives_back(H.BLANK) == {"timber_base": 20.0}
        g.fine()


def test_the_bar_and_the_list():
    with Home(ALTA_HOME="1") as g:
        g.ranch(), g.house()
        menu = g.server.trade.placing.building.menu
        assert H.bar(0, 200) == "[..........]" and H.bar(100, 200) == "[|||||.....]" and H.bar(400, 200) == "[||||||||||]"
        main = build_menu.Main(menu)
        assert [x.name for x in main.lines() if x.name.startswith("Comfort")] == ["Comfort [..........] 0 of 200 >"]
        g.at("furniture_piano", 500, 0)
        assert "+12 comfort" in g.red
        g.at("furniture_piano", 500, 600)
        assert "No more comfort: you have better things" in g.red
        names = [x.name for x in H._comfort()(menu, 0, main).lines()]
        assert "- Your ranch: +12" in names and any("iano +12" in x for x in names), names
        assert all(len(x) <= 44 for x in names)


def test_public_beds():
    with Home(ALTA_HOME="public") as g:
        s, w, me, r = g.server, g.server.world, H.now(), rest.now()
        assert me.beds, "no outposts in this world"
        bed = next(iter(me.beds.values()))
        assert bed.number is None
        x, y, z = bed.at
        w.player.position = (x - 200.0, y, z)
        s.trade.yaw = s.commands.yaw = 0.0
        g.play(seconds=1.2)
        w.player.position = (x - 200.0, y, z)
        assert bed.number in w.things and w.used_bits() > 0
        assert s.trade.placing.near() == bed.number
        purse = s.panels.purse.amounts
        purse[CASH] = 0.0
        refused(lambda: me.rent(bed), "that costs")
        purse[CASH] = 150.0
        price = me.price(bed)
        assert price in (5.0, 20.0, 50.0, 100.0)
        w.health.current = 40.0
        row = H._pages()["bed"](W.current(s.trade), bed.number).lines()[0]
        assert row.price == price
        row.act()
        assert purse[CASH] == 150.0, "paid when it is over"
        w.player.position = (x - 3000.0, y, z)
        g.play(seconds=2.3)
        assert r.left == 0 and purse[CASH] == 150.0 and w.health.current < 100, "who walks off pays nothing"
        w.player.position = (x - 200.0, y, z)
        me.rent(bed)
        g.play(seconds=2.3)
        assert r.left > 800 and purse[CASH] == 150.0 - price and w.health.current >= 100
        refused(lambda: s.trade.placing.take(bed.number), "belongs to the outpost")
        w.player.position = (x - 20000.0, y, z)
        g.play(seconds=1.2)
        assert bed.number is None


def test_a_packed_ranch_takes_them_along():
    with Home(ALTA_HOME="1", ALTA_RANCH_MORE="pack") as g:
        n = g.ranch()
        s, me = g.server, H.now()
        s.panels.purse.amounts[COINS] = 5000.0
        a, b = g.at(H.HEADS, 500, 0), g.at(H.BLANK, 500, 400)
        me.trophies[me.spot(a)] = {"key": "trophy_head_boar"}
        me.signs[me.spot(b)] = "Home"
        X.now().pack(n)
        g.play(seconds=2.0)
        assert not me.trophies and not me.signs and have(s.trade.bag, "trophy_head_boar") == 0
        n = g.put(B.RANCH, 3000.0)
        X.now().unpack(n)
        assert [r["key"] for r in me.trophies.values()] == ["trophy_head_boar"] and list(me.signs.values()) == ["Home"]
        assert all(me.spot(k) in (*me.trophies, *me.signs) for k, v in g.up.items() if v in (H.HEADS, H.BLANK))


if __name__ == "__main__":
    run(globals())
