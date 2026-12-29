"""Where a claim may be, the location bonus, travelling to one's land, packing the ranch, the company's name (ds/world/ranch_more.py).
Run: PYTHONPATH=. python tests/test_ranch_more.py [part of a name]"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import build_place as BP, building as B, company, daynight, permission, ranch as R, ranch_more as X, rest, shop_window as W, storage  # noqa: E402
from ds.world.placing import Pose  # noqa: E402
from ds.world.trade import Refused  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_company_ranch import Land  # noqa: E402
from tests.test_stagecoach import ON as COACH, cash, ready  # noqa: E402
from tests.test_trade_play import CASH, COINS, Started  # noqa: E402

FREE = {"ALTA_BUILD_MENU": "1", "ALTA_CLAIM_RULES": "0", "ALTA_LAND_CLAIM": "0", "ALTA_TENT": "0"}


def refused(do, words):
    try:
        do()
    except Refused as ex:
        assert words in str(ex), ex
        return
    raise AssertionError("not refused: " + words)


def test_off_the_same():
    with Land(**FREE) as g:
        n = g.ranch()
        assert X.now() is None and company.company_name("Test Rider") == "Test Rider's Company"
        g.open(n)
        assert not [x for x in g.names() if "Pack" in x or "Travel" in x or "Wilderness" in x or "Name the" in x]
        assert X.fare(g.server.world, None, None, 5.0) == 5.0


def test_where_a_claim_may_be():
    with Land(ALTA_RANCH_MORE="where", **FREE) as g:
        w, p = g.server.world, g.server.trade.placing
        me = X.now()
        out = next(q for q in w.outposts.places if q.what == "outpost")
        poi = next(q for q in w.outposts.places if q.what == "poi")
        half = B.data()["claims"]["ranch"]["half"]
        inside = max(0.0, out.reach - 3000.0)
        assert me.forbidden(B.RANCH, (out.at[0] + half + inside + 900, out.at[1])) == permission.OCCUPIED
        assert me.forbidden(B.RANCH, (poi.at[0] + half + 4900, poi.at[1])) == X.TOO_NEAR_POI
        assert me.forbidden("building_tent", (poi.at[0] + 800 + 4900, poi.at[1])) == X.TOO_NEAR_POI
        alone = next(q for q in w.outposts.places if q.what == "poi" and all(o is q or math.dist(o.at[:2], q.at[:2]) > 40000 for o in w.outposts.places))
        assert me.forbidden(B.RANCH, (alone.at[0] + half + 5100 + max(0.0, alone.reach - 3000.0), alone.at[1])) == ""
        assert me.forbidden("furniture_bench", poi.at) == ""
        before = dict(g.up)
        refused(lambda: p.put_up(B.RANCH, pose=Pose((poi.at[0], poi.at[1], poi.at[2]), 0.0)), "Too close")
        assert g.up == before


def test_the_bonus():
    with Land(ALTA_RANCH_MORE="bonus", **FREE) as g:
        n = g.ranch()
        w, me = g.server.world, X.now()
        thing = w.things[n]
        outs = w.outposts.outposts()
        a = outs[0]
        w.move_thing(n, (a.at[0] + 30000.0, a.at[1], thing.place[2]))
        near = me.local_outpost()
        assert near is not None and math.dist(near.at[:2], thing.place[:2]) <= 30001
        other = next(o for o in outs if o.key != near.key)
        third = next(o for o in outs if o.key not in (near.key, other.key))
        assert me.fare(near, other, 5.0) == me.fare(other, near, 5.0) == 0.0 and me.fare(other, third, 5.0) == 5.0
        assert near.name in me.bonus_words()
        far = next((x, y) for x in range(-600000, 600000, 40000) for y in range(-600000, 600000, 40000)
                   if min(math.dist((x, y), o.at[:2]) for o in outs) > 60000)
        w.move_thing(n, (*far, thing.place[2]))
        assert me.local_outpost() is None and "Wilderness" in me.bonus_words() and me.fare(near, other, 5.0) == 5.0


def test_to_your_ranch_and_back():
    on = {**COACH, "ALTA_BUILDING": "1", "ALTA_LAND_CLAIM": "0", "ALTA_CLAIM_RULES": "0", "ALTA_TENT": "0", "ALTA_RANCH_PAGE": "1",
          "ALTA_RANCH_MORE": "bonus,travel"}
    with Started(**on) as g:
        s, w = g.server, g.server.world
        p = s.trade.placing
        g.play(seconds=0.5)
        home = w.player.position
        for more in range(8):
            try:
                p.put_up(B.RANCH, paid=True, pose=Pose((home[0] + 400.0 + 300 * more, home[1], home[2]), 0.0, False, 9000.0))
                break
            except Refused:
                pass
        n = next(k for k, v in p.up.items() if v == B.RANCH)
        me = X.now()
        c, (here, food, horse) = ready(g)
        window = W.current(s.trade)
        page = __import__("ds.world.stagecoach", fromlist=["x"]).CoachPage(window, here, c)
        row = page.lines()[0]
        near = me.local_outpost()
        assert row.name == "Your ranch" and row.price == (0.0 if near is not None and near.key == here.place.key else 5.0)
        assert "ranch" in row.act() and cash(g) == 100 - row.price
        claim = me.claim()
        assert claim.holds(*w.player.position[:2]) and c.ride["name"] == "your ranch"
        g.play(seconds=3.0)
        from tests.test_stagecoach import is_there
        is_there(g, c.ride["at"] if c.ride else w.player.position, 2.0)
        assert c.ride is None and cash(g) == 100 - row.price, "one is there, and nothing came back"
        # from its own stagecoach to an outpost
        x, y, z = w.player.position
        p.put_up(X.COACH, paid=True, pose=Pose((x + 200, y + 200, z), 0.0, False))
        coach = next(k for k, v in p.up.items() if v == X.COACH)
        own = X.OwnCoach(window, coach)
        rows = own.lines()
        assert len(rows) == 3, [r.name for r in rows]
        before = cash(g)
        next(r for r in rows if r.name.startswith(food.place.name[:10])).act()
        assert math.dist(w.player.position[:2], food.arrive[:2]) < 50 and before - cash(g) in (0.0, 5.0)
        g.play(seconds=1.0)
        # the ranch is gone: refused, nothing is paid
        c.ride = None
        w.remove_thing(n), p.near()
        refused(lambda: me.by_coach("ranch"), "")


def test_between_your_claims():
    with Land(ALTA_RANCH_MORE="travel,bonus", ALTA_STAGECOACH="1", ALTA_WILDLIFE="0", ALTA_BANDITS="0", **{**FREE, "ALTA_SPAWNS": "0"}) as g:
        s, w, me = g.server, g.server.world, X.now()
        n = g.ranch()
        t = g.put("building_tent", 9000.0)
        assert me.claim("tent") and me.claim("ranch")
        from tests.test_stagecoach import is_there
        is_there(g, w.player.position, 1.0)
        assert w.move_player(w.things[t].place)
        is_there(g, w.things[t].place, 2.0)
        assert "ranch" in me.between("ranch")
        assert me.claim("ranch").holds(*w.player.position[:2])
        wild = me.local_outpost() is None
        assert abs(me.rest_left() - (1200.0 if wild else 1800.0)) < 1.0
        w.coaches.ride = None
        refused(lambda: me.between("tent"), "again in")
        saved = json.loads(json.dumps(me.dump()))
        again = X.Ranch(s)
        again.load(saved)
        assert abs(again.rest_left() - me.rest_left()) < 1.0
        assert n in g.up


def test_pack_and_unpack():
    more = {**FREE, "ALTA_STORAGE": "1", "ALTA_STATIONS": "1", "ALTA_REST": "1", "ALTA_BUILD_MORE": "objects,left,double,site,undo", "ALTA_BUILD_PIECES": "30",
            "ALTA_SPAWNS": "", "ALTA_WILDLIFE": "0", "ALTA_BANDITS": "0"}
    with Land(ALTA_RANCH_MORE="pack", **more) as g:
        s, w, me, p = g.server, g.server.world, X.now(), g.server.trade.placing
        n = g.ranch()
        s.panels.purse.amounts[COINS] = 500.0
        x, y, z = w.things[n].place
        refused(lambda: me.pack(n), "empty")
        assert s.panels.purse.amounts[COINS] == 500.0

        def at(key, dx, dy, yaw=30.0):
            for k in [k for k in w.things if k not in p.up and not p.building.is_part(k)]:
                w.remove_thing(k)                                    # what the world put there itself
            before = set(p.up)
            p.put_up(key, paid=True, pose=Pose((x + dx, y + dy, z), yaw, False, 9000.0))
            return next(k for k in p.up if k not in before and p.up[k] == key)
        mill = at("building_lumbermill", -2000, 0)
        refused(lambda: me.pack(n), "costs")
        s.panels.purse.amounts[COINS] = 5000.0
        chest, kiln, bed = at("storage_crate", 500, 0), at("processing_station_kiln", 500, 400), at("furniture_bedroll", 500, -400)
        at("kit_piece_foundation_4m", 1500, 500)
        at("kit_piece_wall4m_door_double", 1500, 500)
        at("kit_piece_door_double", 1500, 900)
        store = storage.of(s.trade)
        store.box(chest).put("stone", 7.0, 40)
        from ds.world import stations
        made = stations._kept["stations"]
        made.fire(kiln).slots = {0: ["timber_base", 5.0]}
        rest.now().claimed.add(rest.now()._spot(bed))
        bag = g.bag()
        kinds = sorted(p.up.values())
        places = {k: B.Claim("ranch", (x, y, z), BP.yaw_of(w.things[n])).local(*(getattr(w.things[k_].entity, "home_place", None) or w.things[k_].place)[:2])
                  for k_, k in p.up.items() if k != B.RANCH}
        # one thing refuses: everything stands as before and the coins are back
        take = p.take

        def bad(number):
            if number == mill:
                raise Refused("not this one")
            return take(number)
        p.take = bad
        refused(lambda: me.pack(n), "not this one")
        p.take = take
        assert sorted(p.up.values()) == kinds and s.panels.purse.amounts[COINS] == 5000.0 and g.bag() == bag, sorted(p.up.values())
        chest = next(k for k, v in p.up.items() if v == "storage_crate")
        assert store.box(chest).items() == {"stone": 7.0}
        said = me.pack(n)
        g.play(seconds=1.0)
        assert "packed" in said and not p.up and s.panels.purse.amounts[COINS] == 4000.0 and me.price() == 2000.0
        assert g.bag() == bag, "the materials do not come into the backpack as well"
        saved = json.loads(json.dumps(me.dump()))
        me.load(saved)
        assert me.dump()["packed"] == saved["packed"]
        w.player.position = (x + 20000, y + 5000, z)
        s.trade.yaw = 90.0
        g.play(seconds=0.1)
        w.player.position = (x + 20000, y + 5000, z)
        p.put_up(B.RANCH)
        new = next(k for k, v in p.up.items() if v == B.RANCH)
        me.unpack(new)
        assert not me.packed and sorted(p.up.values()) == kinds, sorted(p.up.values())
        claim = me.claim()
        for k_, k in p.up.items():
            if k != B.RANCH:
                here = claim.local(*(getattr(w.things[k_].entity, "home_place", None) or w.things[k_].place)[:2])
                assert math.dist(here, places[k]) < 1.0, (k, here, places[k])
        chest, kiln, bed = (next(k for k, v in p.up.items() if v == key) for key in ("storage_crate", "processing_station_kiln", "furniture_bedroll"))
        assert store.box(chest).items() == {"stone": 7.0} and made.fire(kiln).slots[0] == ["timber_base", 5.0]
        assert rest.now()._spot(bed) in rest.now().claimed
        refused(lambda: me.unpack(new), "nothing to unpack")
        # no room: what does not fit stays packed
        me.pack(new)
        p.put_up(B.RANCH)
        new = next(k for k, v in p.up.items() if v == B.RANCH)
        many, room = len(me.packed), w.room_bits
        w.room_bits = w.used_bits()
        refused(lambda: me.unpack(new), "no room")
        assert len(me.packed) == many
        w.room_bits = room
        me.unpack(new)
        assert sorted(p.up.values()) == kinds


def test_the_page_and_the_name():
    with Land(ALTA_RANCH_MORE="bonus,travel,pack,name", **FREE) as g:
        n = g.ranch()
        g.open(n)
        g.click("Name the company >", W.LEFT_CLICK)
        g.click("Lone Pine")
        assert X.now().name == "Lone Pine" and company.company_name("Test Rider") == "Lone Pine"
        assert R.name_of_claim(X.now().claim()) == "Lone Pine Ranch"
        g.menu = g.server.trade.placing.building.menu
        g.say("/build name Old Mill Company of the North and more")
        assert X.now().name == "Old Mill Company of the"
        refused(lambda: X.now().call("é"), "plain letters")
        g.play(seconds=1.0)
        if not g.window.open:
            g.open(n)
        g.click("Pack up the ranch >", W.LEFT_CLICK)
        assert any("empty" in x for x in g.names()), g.names()
        g.fine()


if __name__ == "__main__":
    run(globals(), sort=False)
