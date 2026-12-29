"""ALTA_SHOP_RULES (ds/world/trading.py) and ALTA_WANDERERS (ds/world/wanderers.py) in the whole server, with a stand-in for the
game that taps F and clicks rows (test_shop_pages_play.Game), and with a saved game (test_post.World)."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import habitat, shop_pages, shop_window as W, storage, trading, wanderers  # noqa: E402
from ds.world.item_moves import Refused as NoMove  # noqa: E402
from ds.world.purse import CURRENCY  # noqa: E402
from ds.world.trade import Refused, data  # noqa: E402
from tests.support import run, with_env  # noqa: E402
from tests.test_post import World  # noqa: E402
from tests.test_shop_pages_play import COINS, Game  # noqa: E402

TOKEN = "pv_p_token"


def test_off_is_as_before():
    kept, shop_pages.KEEPERS[:] = list(shop_pages.KEEPERS), []
    try:
        with Game() as g:
            s = g.server
            assert s.trading is None and s.wanderers is None and "_regular" not in s.world.__dict__
            g.stand_at(g.keeper), g.tap()
            assert not [r for r in g.rows() if r.startswith(("Buy several", "Travelling"))]
            assert "first_tier" not in s.trade.shops.dump()
            s.trade.shops.kinds[g.keeper] = "general_store"
            assert s.trade.shops.tier(g.keeper) >= 2
            s.panels.purse.amounts.update({n: 1e6 for n in CURRENCY.values()})
            row = next(n for n, r in enumerate(s.trade.shops.rows(g.keeper), 1) if r.left is None and not r.pay)
            assert s.trade.shops.buy(str(row), 21).startswith("Bought")
    finally:
        shop_pages.KEEPERS[:] = kept


def test_the_first_tier():
    with Game(ALTA_SHOP_RULES="tier", ALTA_SPAWNS="outpost_vendor+@3000,0,0,180") as g:
        shops, k = g.server.trade.shops, g.keeper
        shops.rows(k)
        real, danger = shops._zones, [1]
        shops._zones = type("Z", (), {"facts": lambda self, x, y: {"tier": danger[0]} if danger[0] else {}, "__bool__": lambda self: True})()
        assert shops.tier(k) == 1
        shops.kinds[k] = "gun_store"
        assert shops.tier(k) == 2, "a gun store has no first tier"
        shops.kinds[k] = "general_store"
        danger[0] = 0
        assert shops.tier(k) == 2, "where the danger is not known it is as before"
        danger[0] = 3
        assert shops.tier(k) == 3
        # a shop that was filled with the second tier's goods before the switch was on
        danger[0] = 2
        shops._stock.clear(), shops.first_tier.clear()
        old = {r.key for r in shops.rows(k) if r.left is None}
        saved = shops.dump()
        assert "first_tier" not in saved
        danger[0] = 1
        shops.load(saved)
        shops._stock.clear()
        new = {r.key for r in shops.rows(k) if r.left is None}
        assert new and new != old and not any(x.endswith(("_t2", "_tier2")) for x in new - old), sorted(new - old)
        saved = shops.dump()
        assert len(saved["first_tier"]) == 1
        shops.load(saved)
        shops._stock.clear()
        limited = [(r.key, r.left) for r in shops.rows(k)]
        shops.load(saved)
        shops._stock.clear()
        assert [(r.key, r.left) for r in shops.rows(k)] == limited, "it is not dealt again at every start"
        assert any(x.startswith(("ammo", "arrows", "bandage")) or "food" in x for x in new), sorted(new)


def test_twenty_at_once():
    with Game(ALTA_SHOP_RULES="many") as g:
        s, shops = g.server, g.server.trade.shops
        s.panels.purse.amounts.update({n: 1e5 for n in CURRENCY.values()})
        g.stand_at(g.keeper), g.tap()
        rows = shops.rows(g.keeper)
        row = next(r for r in rows if r.left is None and not r.pay and r.pieces == 1)
        g.click("Buy several at once")
        from ds.world.trade import name_of
        name = name_of(row.key)
        while not any(r.startswith(name) for r in g.rows()):
            g.click("More >")
        before, have = s.panels.purse.amounts[CURRENCY[row.money]], g.bag().get(row.key, 0)
        g.click(name)
        g.play(seconds=0.6)
        assert len([r for r in g.rows() if not r.startswith("<")]) == 4, g.rows()
        g.click(g.rows()[1])                             # five of it
        g.play(seconds=1.0)
        assert s.panels.purse.amounts[CURRENCY[row.money]] == round(before - round(5 * row.price, 2), 2), g.heading()
        assert g.bag().get(row.key, 0) == have + 5, (g.heading(), g.bag())
        number = str(rows.index(row) + 1)
        for n, said in ((21, "at most 20"), (0, "at least one")):
            try:
                shops.buy(number, n)
                raise AssertionError(n)
            except Refused as ex:
                assert said in str(ex)
        s.panels.purse.amounts[CURRENCY[row.money]] = 0.0
        bag = g.bag()
        g.click(g.rows()[0])
        assert g.bag() == bag and "you have" in g.heading(), g.heading()
        g.fine()


def test_the_sell_page_says_it_in_words():
    with Game(ALTA_SHOP_RULES="sell") as g:
        g.give("stone", 50)
        g.stand_at(g.keeper), g.tap()
        g.click("Sell your things", W.LEFT_CLICK)
        paid = round(50 * data()["prices"]["stone"]["sell"], 2)
        assert f"50 Stone, for {paid:.2f} coins" in g.rows(), g.rows()
        assert all(not getattr(r.row, "price", 0) for r in g.window.rows if "Stone" in r.row.name), "no price that is drawn red"
        coins = g.money(COINS)
        g.click("50 Stone")
        assert g.money(COINS) == round(coins + paid, 2)
        g.fine()


def test_the_bin_is_fetched_in_the_morning():
    with World("trading_bin", ALTA_SHOP_RULES="bin", ALTA_POST="wait") as w:
        s, v = w.s, w.v
        s.trade.placing.land = None
        s.trade.placing.spot = lambda *a, **k: tuple(s.world.player.position)
        s.trade.placing.put_up(storage.BIN)
        store = storage.of(s.trade)
        number = next(n for n, k in s.trade.placing.up.items() if k == storage.BIN)
        store.box(number).put("stone", 30, 18)
        try:
            store.ship(number)
            raise AssertionError("sold on the spot")
        except Refused as ex:
            assert "morning" in str(ex)
        v.play(None, 2.0)
        assert store.box(number).items() == {"stone": 30} and not s.mail.pending
        coins = s.panels.purse.amounts.get(CURRENCY["coins"], 0.0)
        s.world.day_shift = getattr(s.world, "day_shift", 0.0) + habitat.sky(habitat.now(s.world)).left + 5.0
        v.play(None, 2.0)                                # it is night
        assert habitat.sky(habitat.now(s.world)).night and not s.mail.pending
        s.world.day_shift += habitat.sky(habitat.now(s.world)).left + 5.0
        v.play(None, 2.0)                                # the sun is up
        assert not store.box(number).items()
        (letter, left), = s.mail.pending
        paid = round(30 * data()["prices"]["stone"]["sell"], 2)
        assert letter.money == {"coins": paid} and letter.subject == "Shipping Bin Received" and letter.sender and left > 590
        v.play(None, 3.0)
        assert len(s.mail.pending) == 1 and s.panels.purse.amounts.get(CURRENCY["coins"], 0.0) == coins
        # a sunrise while the player is away
        store.box(number).put("stone", 7, 18)
        s.world.day_shift += habitat.DAY_SECONDS + habitat.NIGHT_SECONDS
        s = w.again()
        v.play(None, 3.0)
        store = storage.of(s.trade)
        number = next(n for n, k in s.trade.placing.up.items() if k == storage.BIN)
        subjects = [one.subject for one in [*(row[0] for row in s.mail.pending), *s.mail.letters]]
        assert not store.box(number).items() and subjects.count("Shipping Bin Received") == 2, (store.box(number).items(), subjects)
        # a letter that cannot be written: nothing is taken out
        store.box(number).put("stone", 3, 18)
        s.mail.send = lambda *a, **k: 1 / 0
        try:
            s.trading.fetch()
        except ZeroDivisionError:
            pass
        assert store.box(number).items() == {"stone": 3}


def test_a_letter_box():
    with Game(ALTA_SHOP_RULES="boxes", ALTA_LEARN="1") as g:
        s, bag = g.server, g.server.world.bag
        for key in trading.LETTER_BOXES:
            g.bare(), g.give(key)
            slot = next(n for n, row in bag.slots.items() if row[1] == key)
            bag.locked.add(slot)
            try:
                s.item_moves.use(bag, slot)
                raise AssertionError("a locked box was opened")
            except NoMove:
                bag.locked.discard(slot)
            assert "was opened" in s.item_moves.use(bag, slot)
            g.play(seconds=1.0)
            (got, n), = g.bag().items()
            assert got.startswith("crafting_recipe_") and n == 1, g.bag()
        g.bare(), g.give(trading.LETTER_BOXES[0])
        slot = next(iter(bag.slots))
        real, s.trade.giver.give = s.trade.giver.give, lambda *a: 1 / 0
        try:
            s.item_moves.use(bag, slot)
            raise AssertionError("opened without room")
        except NoMove:
            pass
        finally:
            s.trade.giver.give = real
        assert g.bag() == {trading.LETTER_BOXES[0]: 1}


def test_buying_with_contraband():
    """The black market takes Contraband and no money: a click pays it, one too few is refused and nothing goes."""
    with Game(ALTA_SPAWNS="outpost_vendor+@3000,0,0,180", ALTA_SHOP_RULES="many") as g:
        shops = g.server.trade.shops
        shops.kinds[g.keeper] = "black_market"
        rows = shops.rows(g.keeper)
        row = next(r for r in rows if r.pay and "ammo" in r.key or r.pay and r.pay[1] <= 60)
        token, cost = row.pay
        g.give(token, cost - 1)
        g.stand_at(g.keeper)
        try:
            shops.buy(str(rows.index(row) + 1))
            raise AssertionError("bought for too little")
        except Refused as ex:
            assert "that costs" in str(ex)
        assert g.bag() == {token: cost - 1}
        g.give(token, 1)
        assert "Bought" in shops.buy(str(rows.index(row) + 1))
        g.play(seconds=1.0)
        assert token not in g.bag() and g.bag().get(row.key) == row.pieces, g.bag()


def _road(w):
    """The trader's manager and the player beside a man's spot."""
    made = w.s.wanderers
    w.v.play(None, 1.5)
    return made


def test_the_two_on_the_road():
    more = dict(ALTA_WANDERERS="1", ALTA_TOWNSFOLK="0", ALTA_STAGECOACH="0", ALTA_LAWLESS="0", ALTA_OUTPOST_DEFENCE="0")
    with World("wanderers", **more) as w:
        s, made = w.s, _road(w)
        vendor, prospector = made.men["vendor"], made.men["prospector"]
        stops = made.stops()
        assert len(stops) > 20 and vendor.stop in stops and prospector.stop in stops and vendor.stop != prospector.stop
        at, _ = made.spot(stops[vendor.stop])
        player, home = s.world.player, tuple(s.world.player.position)
        assert vendor.number is None or math.dist(at[:2], home[:2]) < wanderers.HIDE

        def there(place):
            s.world.player.position = place
            made.step(made.clock(), *place[:2])
        there((at[0] - 150.0, at[1], at[2]))
        assert vendor.number is not None, w.v.s.world_errors
        shops = s.trade.shops
        assert shops.keeper(vendor.number) == "wandering_vendor" and shops.rows(vendor.number)
        s.world.day_shift = getattr(s.world, "day_shift", 0.0) + habitat.sky(habitat.now(s.world)).left + 5.0
        assert habitat.sky(habitat.now(s.world)).night and shops.closed(vendor.number) is None
        there((at[0] - 150.0, at[1], at[2]))
        assert vendor.number is not None, "Salvador trades by night"
        if s.jobs is not None:
            assert not s.jobs._is_giver(vendor.number)
        row = next(r for r in shops.rows(vendor.number) if r.left)
        row.left, key = 0.0, row.key
        pat, _ = made.spot(stops[prospector.stop])
        there((pat[0] - 150.0, pat[1], pat[2]))
        assert prospector.number is None and vendor.number is None, "by night the prospector is away; Salvador is far off"
        s.world.day_shift += habitat.sky(habitat.now(s.world)).left + 5.0
        there((pat[0] - 150.0, pat[1], pat[2]))
        assert shops.keeper(prospector.number) == "prospector" and shops.rows(prospector.number)
        there((at[0] - 150.0, at[1], at[2]))
        assert next(r for r in shops.rows(vendor.number) if r.key == key).left == 0, "bought out stays bought out"
        assert any("Salvador" in x for x in made.words(*at[:2]))
        stop, left = vendor.stop, vendor.until - made.clock()
        s.world.player.position = home
        s = w.again(restart=True)
        now = _road(w).men["vendor"]
        assert s.wanderers is not made and now.stop == stop and left - 60 < now.until - s.wanderers.clock() <= left
        # his time is over: he waits while the player is with him, then he is away and comes again at another stop
        made, place = s.wanderers, s.wanderers.stops()[stop]
        at, _ = made.spot(place)
        now.until, now.next = made.clock() - 1.0, made.clock() + 50.0
        s.world.player.position = (at[0] - 150.0, at[1], at[2])
        made.step(made.clock(), *at[:2])
        assert now.stop == stop
        s.world.player.position = home
        far = (at[0] + 50_000.0, at[1])
        made.step(made.clock(), *far)
        assert now.stop is None and now.number is None and not [r for r in s.trade.shops._saved.values() if r.get("shop") == "wandering_vendor"]
        assert any("on the road" in x for x in made.words(*far))
        made.step(made.clock() + 60.0, *far)
        assert now.stop not in (None, stop)
        away = math.dist(made.stops()[now.stop].at[:2], place.at[:2])
        assert wanderers.STEP[0] <= away <= wanderers.STEP[1], away


def test_salvador_sits_on_his_wagon():
    """The owner's note 43: "looks like should be sat down but floating", and no button when he was aimed at."""
    from ds.world import loot, prompts
    more = dict(ALTA_WANDERERS="vendor", ALTA_WANDERERS_LOOKS="1", ALTA_PROMPTS="1", ALTA_TOWNSFOLK="0", ALTA_STAGECOACH="0", ALTA_LAWLESS="0",
                ALTA_OUTPOST_DEFENCE="0")
    for wagon in ("", "1"):
        with World("wagon", ALTA_WANDERERS_WAGON=wagon, **more) as w:
            s, made = w.s, _road(w)
            man, world = made.men["vendor"], s.world
            place = made.stops()[man.stop]
            at, yaw = made.spot(place, "vendor")
            before = set(world.things)
            # beside the wagon, 175 from him: 29 outside its wheel. The test puts him there; the wagon itself stops nobody (it is only
            # drawn unless ALTA_WANDERERS_WAGON=solid). Or 1.7 m before him where there is no wagon
            side = math.radians(yaw + (90.0 if wagon else 0.0))
            low = at[2] - (wanderers.SEAT[1] if wagon else 0.0)
            world.player.position = (at[0] + 175.0 * math.cos(side), at[1] + 175.0 * math.sin(side), low)
            made.step(made.clock(), *at[:2])
            him = world.things[man.number]
            assert him.place == at
            # the button: he looks at his face, his chest and his hands, not over his head
            button = prompts.shown(world, man.number)
            eye = (*world.player.position[:2], world.player.position[2] + prompts.HEAD)
            for height in (40.0, 70.0, 100.0):
                look = [a - b for a, b in zip((at[0], at[1], at[2] + height), eye)]
                pitch, turn = math.degrees(math.atan2(look[2], math.hypot(*look[:2]))), math.degrees(math.atan2(look[1], look[0]))
                assert prompts.Aim(s).target(pitch, turn) == man.number, (wagon, height, button.dot, math.dist(eye, button.place()))
            assert s.trade.shops.keeper(man.number) == "wandering_vendor"
            s.trade.yaw = math.degrees(side) + 180.0
            assert s.trade.shops.near() == man.number, "F reaches him up there"
            if not wagon:
                assert man.wagon is None and set(world.things) - before == {man.number}
                continue
            thing = world.things[man.wagon]
            (wx, wy, wz), front = made.wagon(place, "vendor")
            assert front == yaw and thing.place == (wx, wy, wz) and wz == low
            assert abs((thing.entity.rotation[1] - (yaw - 90.0) + 180.0) % 360.0 - 180.0) < 0.01, "the model looks along its y"
            ahead = (at[0] - wx) * math.cos(math.radians(yaw)) + (at[1] - wy) * math.sin(math.radians(yaw))
            assert abs(ahead - wanderers.SEAT[0]) < 0.1 and abs(math.dist(at[:2], (wx, wy)) - ahead) < 0.1 and abs(at[2] - wz - wanderers.SEAT[1]) < 0.1
            assert prompts._mesh(thing.entity.ds["instances"] if getattr(thing.entity, "ds", None) else
                                 loot._spawn(loot.BAG_CARRIER, loot.placed(wanderers.WAGON_MESH), (0, 0, 0), 0.0).ds["instances"])[0] == 8246
            number = man.wagon
            made.step(made.clock(), at[0] + 20_000.0, at[1])
            assert man.wagon is None and number not in world.things and man.number is None, "it goes with him"
            made.step(made.clock(), *at[:2])
            world.remove_thing(man.number)               # he was shot
            made.step(made.clock(), *at[:2])
            assert man.wagon is None and man.number is None
            add, calls = world.add_thing, []

            def full(spawn, *a, **k):                    # room for the wagon and not for him
                calls.append(spawn)
                if len(calls) == 2:
                    raise ValueError("no room")
                return add(spawn, *a, **k)
            world.add_thing, man.not_before = full, 0.0
            made.step(made.clock(), *at[:2])
            world.add_thing = add
            assert len(calls) == 2 and man.number is None and man.wagon is None, "no empty wagon"
            assert not [t for t in world.things.values() if t.place == (wx, wy, wz)]


def test_a_test_run_stands_beside_the_wagon():
    """/see seated: at 110 west of him, as for everybody else, the player was inside the wagon and 161 above the ground."""
    from ds.world import prompts, view_test
    more = dict(ALTA_WANDERERS="vendor", ALTA_WANDERERS_LOOKS="1", ALTA_PROMPTS="1", ALTA_TOWNSFOLK="0", ALTA_STAGECOACH="0", ALTA_LAWLESS="0",
                ALTA_OUTPOST_DEFENCE="0")
    for wagon in ("", "1"):
        with World("beside", ALTA_WANDERERS_WAGON=wagon, **more) as w:
            s, made = w.s, _road(w)
            world, man, told, turned = s.world, made.men["vendor"], [], []
            kept = view_test.game, view_test.turn
            view_test.game, view_test.turn = lambda ds, words: told.append(words), lambda ds, *to: turned.append(to) or "turned"
            world.move_player = lambda place: setattr(world.player, "position", place) or True
            try:
                world.player.position = (0.0, 0.0, 0.0)  # far from him: he is found all the same
                made.step(made.clock(), 0.0, 0.0)
                for key in sorted(made.stops()):         # at every stop of the map
                    man.stop, man.number = key, None
                    place = made.stops()[key]
                    (x, y, z), yaw = made.spot(place, "vendor")
                    low = z - (wanderers.SEAT[1] if wagon else 0.0)
                    for far in (180.0, 550.0):
                        assert view_test.run(s, "see", f"seated {far:.0f}", 0.0).startswith("beside Salvador"), key
                        px, py, pz = world.player.position
                        c, d = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
                        ahead, side = (px - x) * c + (py - y) * d + (wanderers.SEAT[0] if wagon else 0.0), (py - y) * c - (px - x) * d
                        assert pz == low + 20.0 and abs(math.dist((px, py), (x, y)) - far) < 0.1
                        assert not (-228 - 30 < ahead < 385 + 30 and abs(side) < 146 + 30), (key, far, ahead, side, "in the wagon")
                assert "not there yet" in view_test.run(s, "see", "seated 550", 0.0) and not turned
                view_test.run(s, "see", "seated", 0.0)
                x, y, z = world.player.position
                world.player.position = (x, y, z - 20.0)  # he has come down on the ground
                made.step(made.clock(), x, y)
                assert man.number is not None
                assert "turned" in view_test.run(s, "see", "seated", 0.0), "the second time he is looked at"
                (pitch, yaw, *_), = turned
                assert prompts.Aim(s).target(pitch, yaw) == man.number, "and from there the button shows"
                man.stop = None
                assert "on the road" in view_test.run(s, "see", "seated", 0.0)
            finally:
                view_test.game, view_test.turn = kept


def test_the_wagon_has_room_at_every_stop():
    """Its whole length is clear of houses, of what the game puts there and of the coach's driver and passengers, and it stands level."""
    import json
    from types import SimpleNamespace
    from ds.world import outpost_defence
    from ds.world.stagecoach import STANDS
    assert set(wanderers.WAGONS) == set(STANDS)
    points = json.loads((outpost_defence.GROUND_FILE.parent / "poi_placements.json").read_text(encoding="utf-8"))
    points = points.get("points", points)
    for kind, (x, y, yaw) in wanderers.WAGONS.items():
        ground = outpost_defence.Ground(SimpleNamespace(at=lambda x, y: 0.0), SimpleNamespace(kind=kind, at=(0.0, 0.0, 0.0), yaw=0.0))
        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))

        def on_it(px, py, room):
            ahead, side = (px - x) * c + (py - y) * s, (py - y) * c - (px - x) * s
            return -228 - room <= ahead <= 385 + room and abs(side) <= 146 + room       # READ: the model's own box
        for ahead in range(-280, 441, 40):
            for side in range(-200, 201, 40):
                assert not ground.house(x + ahead * c - side * s, y + ahead * s + side * c), (kind, ahead, side)
        for wheel in ((90, 130), (90, -130), (-150, 130), (-150, -130)):
            assert ground._share(x + wheel[0] * c - wheel[1] * s, y + wheel[0] * s + wheel[1] * c) > 0.9, (kind, wheel)
        (dx, dy, _), arrives = STANDS[kind]
        assert not on_it(dx, dy, 150) and not on_it(*arrives, 150), kind
        for name, px, py, pz, *_ in points[kind]:
            if pz < 450 and not any(word in name for word in ("Perch", "Exclusion", "VFX")):
                assert not on_it(px, py, 50), (kind, name)


def test_the_wagon_stands_on_its_wheels():
    """At every outpost of the map, and from both sides the button is within reach: the ground falls away at the edge of the levelled one."""
    from ds.world import prompts, terrain, true_ground
    with World("wheels", ALTA_WANDERERS="vendor", ALTA_WANDERERS_LOOKS="1", ALTA_WANDERERS_WAGON="1", ALTA_PLACE_GROUND="1") as w:
        made, ground = _road(w), true_ground.Ground(terrain.land())
        assert len(made.stops()) > 20
        for place in made.stops().values():
            (x, y, z), yaw = made.wagon(place, "vendor")
            c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))

            def low(ahead, side):
                return ground.low(x + ahead * c - side * s, y + ahead * s + side * c)
            for wheel in ((90, 130), (90, -130), (-150, 130), (-150, -130)):
                assert abs(low(*wheel) - z) <= 6.0, (place.name, wheel, low(*wheel) - z)
            for side in (181.0, -181.0):                 # 181 beside him: just outside a wheel (the wagon stops nobody unless ALTA_WANDERERS_WAGON=solid)
                eye = low(wanderers.SEAT[0], side) + prompts.HEAD
                assert math.hypot(side, z + wanderers.SEAT[1] + prompts.SITS[2] - eye) < prompts.REACH - 5.0, (place.name, side)


def test_every_stop_is_clear():
    """He stands within the 2 m that were measured clear around the arriving passengers, and not on them."""
    from ds.world.stagecoach import STANDS
    for (dx, dy, _), (ax, ay) in STANDS.values():
        far = math.dist((dx, dy), (ax, ay))
        spot = ax + wanderers.BESIDE * (ax - dx) / far, ay + wanderers.BESIDE * (ay - dy) / far
        assert 100 <= math.dist(spot, (ax, ay)) <= 200 and math.dist(spot, (dx, dy)) > far


if __name__ == "__main__":
    run(globals())
