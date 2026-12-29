"""Shops (ds/world/shops.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_shops.py"""
import logging
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import inventory as inv, shops as H, spawns as S, trade as T  # noqa: E402
from tests.test_commands import START, at_work, step  # noqa: E402
from tests.test_crafting import bag, refused, shop_game  # noqa: E402

CASH, COINS = 771, 849


def keeper(ds, name="vendor_stable", at="250,0,0"):
    from ds.world import people
    key = people.find(name, S.RECIPES)
    return ds.world.add_thing(S.parse_spawns(f"{key}+@{at}", START)[0]).number


def test_who_has_a_shop():
    with at_work():
        ds, c, t = shop_game()
        assert t.shops.near() is None and "no shopkeeper" in c.answer("/shop") and "no shopkeeper" in c.answer("/buy 1")
        n = keeper(ds)
        ds.world.add_thing(S.parse_spawns("barrel@200,50,0", START)[0])
        assert t.shops.near() == n and t.shops.title(n) == "Stables"
        c.look(0.0, 180.0)
        assert "no shopkeeper" in c.answer("/shop")                  # the player looks the other way
        c.look(0.0, 0.0)
        assert c.answer("/shop").startswith("Stables: ")
        ds.world.player.position = (START[0] - 300, START[1], START[2])
        assert "no shopkeeper" in c.answer("/shop")
    print("the shopkeeper in front of the player is the shop: OK")


def test_f_shows_the_shelves():
    with at_work():
        ds, c, t = shop_game()
        n, said = keeper(ds), ds.panels.chat.lines
        t.feed_input([], 0.0)
        assert said == ["Stables: press F"]
        t.feed_input([], 0.0), t.feed_input([25], 0.0), t.feed_input([25], 0.0)
        assert said[1].startswith("Stables: ") and "/buy 3" in " ".join(said) and " ".join(said).count("/buy 3") == 1, said
        many = len(said)
        t.feed_input([], 0.0), t.feed_input([25], 0.0, in_window=True)
        assert len(said) == many and max(map(len, said)) <= 300
        ds.world.remove_thing(n)
        t.feed_input([], 0.0), t.feed_input([25], 0.0)
        assert len(said) == many
    print("F shows what there is, once for each press: OK")


def test_every_shop_can_be_stocked():
    with at_work():
        ds, c, t = shop_game()
        n = keeper(ds, "vendor_outpost")
        assert t.shops.title(n) == "General store"
        for shop in T.data()["shops"]:
            t.shops.kinds[n] = shop
            for _ in range(20):
                t.shops._stock.clear()
                for group, rows in t.shops.stock(n):
                    for row in rows:
                        assert row.key in inv.ITEMS and row.price > 0 and row.pieces >= 1 and (row.left is None) != group["limited"], row.key
            print(f"    {shop}: " + ", ".join(f"{g['title']} {len(rows)}" for g, rows in t.shops.stock(n)))
        t.shops.kinds[n] = "general_store"
        shown = c.answer("/shop")
        assert "/shop just for you" not in shown and "Just For You" not in shown and "Not done" not in c.answer(shown.split("\n")[1].split(" shows")[0])
        assert c.answer("/shop gun store").startswith("Gun store") and t.shops.title(n) == "Gun store"
        assert re.search(r"\d+\. .* \$", c.answer("/shop ammo")) and "has no 'banana'" in c.answer("/shop banana")
        ds.world.remove_thing(n)
        keeper(ds)
        assert "only an outpost" in c.answer("/shop gun store")
    print("all shops have goods with prices: OK")


def shelf(t, n, limited, money="cash"):
    """The number and the row of something this shop has."""
    at = 0
    for group, rows in t.shops.stock(n):
        for row in rows:
            at += 1
            if group["limited"] == limited and row.money == money:
                return at, row
    raise AssertionError("nothing of the kind")


def test_buy():
    with at_work():
        ds, c, t = shop_game(cash=1000.0, coins=1000.0)
        n = keeper(ds)
        at, row = shelf(t, n, False)
        version = ds.panels.version
        said = c.answer(f"/buy {at} 2")
        assert said.startswith("Bought ") and ds.panels.purse.amounts[CASH] == round(1000 - 2 * row.price, 2), said
        step(ds.world, 1)
        assert bag(ds)[row.key] == 2 * row.pieces and ds.panels.version > version and row.left is None
        ds.panels.purse.amounts[CASH] = 0.01
        assert "you have $0.01" in c.answer(f"/buy {at}") and ds.panels.purse.amounts[CASH] == 0.01
        assert "no number 999" in c.answer("/buy 999") and "sold out" not in c.answer("/buy 999")
        assert "no 'banana'" in c.answer("/buy banana")
        assert "0" in c.answer("/buy 0")
    print("money goes, things come: OK")


def test_what_runs_out():
    with at_work():
        ds, c, t = shop_game(cash=9999.0, coins=9999.0)
        n = keeper(ds, "vendor_outpost")
        at, row = shelf(t, n, True, "coins")
        there, row.left = row.left, 2
        assert "only 2" in c.answer(f"/buy {at} 3")
        assert c.answer(f"/buy {at} 2").startswith("Bought") and row.left == 0
        assert "sold out" in c.answer(f"/buy {at}") and "(sold out)" in row.text(1)
        same = t.shops.stock(n)
        ds.world.at(ds.world.clock + H.DAY, lambda: None)
        ds.world.clock += H.DAY                                      # a day later
        fresh = t.shops.stock(n)
        assert fresh is not same and there and all(r.left is None or r.left > 0 for _, rows in fresh for r in rows)
        keep = [rows for g, rows in same if not g["limited"]]
        assert [rows for g, rows in fresh if not g["limited"]] == keep           # the others stay as they are
    print("limited goods run out, and are there again the next day: OK")


def words(text):
    from unittest.mock import patch
    return patch.dict(os.environ, {"ALTA_GAME_NUMBERS": text})


def test_the_shop_day_turns_at_midnight():
    """Old: a shop day of a new world begins with it, at 8:18. ALTA_GAME_NUMBERS=shop_midnight: at the game's midnight."""
    from ds.world import daynight, habitat
    for text, at_midnight in (("", False), ("shop_midnight", True), ("all,-shop_midnight", False)):
        with at_work(), words(text):
            ds, c, t = shop_game(cash=9999.0, coins=9999.0)
            world = ds.world

            def go(clock):
                world.at(clock, lambda: None)
                world.clock = clock
            world.day_shift = daynight.phase_of(daynight.LIGHT_FROM) - habitat.FIRST - world.clock      # as daynight.new_world
            shops = t.shops = H.Shops(t)
            n, begin = keeper(ds, "vendor_outpost"), world.clock
            first = shops.stock(n)
            midnight = next(s for s in range(3600) if daynight.hour_of(habitat.now(world) + s)[1] == 1)
            sunrise = next(s for s in range(3600) if habitat.sky(habitat.now(world) + s).night
                           and not habitat.sky(habitat.now(world) + s + 1).night) + 1
            assert midnight < sunrise < H.DAY - 60
            go(begin + midnight - 1)
            assert shops.stock(n) is first
            go(begin + midnight + 1)
            assert (shops.stock(n) is not first) == at_midnight, text
            go(begin + sunrise + 1)
            seen = shops.stock(n)
            assert (seen is not first) == at_midnight, text
            # a save and a new join at the same hour fill nothing again, and the next day still does
            saved, again = shops.dump(), H.Shops(t)
            again.load(saved)
            assert [[(r.key, r.left) for r in rows] for _, rows in again.stock(n)] == [[(r.key, r.left) for r in rows] for _, rows in seen]
            go(begin + H.DAY + 1)
            assert (shops.stock(n) is seen) == at_midnight, text                   # the old day turns only now
            kept, today = again.stock(n), again.today()
            go(begin + 2 * H.DAY + 1)
            assert again.today() == today + 1 and again.stock(n) is not kept
    print("the shop day turns when the world's first day comes round, or at midnight: OK")


def test_the_wandering_vendor_is_not_filled_again():
    for text, filled in (("", True), ("wandering_stock", False)):
        with at_work(), words(text):
            ds, c, t = shop_game()
            n, other = keeper(ds, "vendor_wandering"), keeper(ds, "vendor_outpost", "2000,0,0")
            had, others = t.shops.stock(n), t.shops.stock(other)
            assert any(g["limited"] for g, _ in had)
            ds.world.at(ds.world.clock + H.DAY, lambda: None)
            ds.world.clock += H.DAY
            assert (t.shops.stock(n) is not had) == filled, text
            assert t.shops.stock(other) is not others                              # every other shop is
    print("the wandering vendor's limited goods come back, or with the word not: OK")


def test_no_room_for_it():
    with at_work():
        ds, c, t = shop_game([("stone", 1)] * 30, cash=1000.0)
        n = keeper(ds)
        at, row = shelf(t, n, False)
        said = c.answer(f"/buy {at}")
        (sack,) = ds.loot.boxes.values()
        assert "at your feet" in said and sack.holds == {row.key: row.pieces}, said
        t.loot = None
        have = ds.panels.purse.amounts[CASH]
        assert "no room" in c.answer(f"/buy {at}") and ds.panels.purse.amounts[CASH] == have       # nothing is paid for nothing
        ds.panels.purse = None
        assert "switched off" in c.answer(f"/buy {at}") and "switched off" in c.answer("/sell stone")
        assert bag(ds)["stone"] == 30
    print("what has no room lies at the feet; without money or room nothing happens: OK")


def test_sell_and_back():
    with at_work():
        ds, c, t = shop_game([("animal_fat", 50), ("animal_fat", 20), ("spear", 1)], cash=5.0)
        keeper(ds)
        price = T.data()["prices"]["animal_fat"]
        assert price["sell"] == round(price["buy"] / price["pieces"] * 0.2, 4)
        assert "70 " in c.answer("/sell") and "coins" in c.answer("/sell")
        said = c.answer("/sell animal_fat 30")
        assert said == "Sold 30 Animal Fat for 9.00 coins.", said
        assert bag(ds)["animal_fat"] == 40 and ds.panels.purse.amounts == {CASH: 5.0, COINS: 9.0}
        assert "you have 40" in c.answer("/sell animal_fat 41")
        ds.world.bag.locked.add(0)
        assert c.answer("/sell animal fat") != said and bag(ds)["animal_fat"] <= 40
        back = c.answer("/buyback")
        step(ds.world, 1)
        assert "is yours again" in back, back
        c.answer("/buyback")
        step(ds.world, 1)
        assert bag(ds)["animal_fat"] == 70 and ds.panels.purse.amounts[COINS] == 0 and "sold nothing" in c.answer("/buyback")
        refused(lambda: t.shops.sell("stone"), "no 'stone'")
    print("a fifth of the price in coins, and back for the same: OK")


# --- 23 December 2026: the two missing shops, what a line costs, the outpost's own shop, the window's groups ---------------
def with_env(do, **env):
    before = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        return do()
    finally:
        for k, v in before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def test_the_fishing_store_and_the_black_market():
    shops = T.data()["shops"]
    assert [g["title"] for g in shops["fishing_store"]["groups"]] == ["Limited Time Only!", "Bait and Tackle", "Recipes", "Other Goods"]
    assert [g["title"] for g in shops["black_market"]["groups"]] == [
        "Weapons - Limited Time!", 'Rare "Finds" - Limited Time!', "Syndicate Specials", "Ammo"]
    assert all(g["takes"] == ["fish_head"] for g in shops["fishing_store"]["groups"])        # the lists' own rule
    assert all(g["takes"] == ["pv_p_token"] for g in shops["black_market"]["groups"])        # the keeper's rule
    assert not any("takes" in g for name, s in shops.items() if name not in ("fishing_store", "black_market") for g in s["groups"])
    prices = T.data()["prices"]                                      # the game's numbers (all_DCR.txt AlternateBuyPrices)
    assert prices["fishing_bait_basic"]["other"] == {"fish_head": 3.0} and prices["fish_caviar"]["other"] == {"fish_head": 6.0, "pv_p_token": 3.0}
    assert prices["inventory_expansion_pv_p"]["other"] == {"pv_p_token": 30.0} and prices["inventory_expansion_pv_p"]["buy"] == 60.0
    assert H.cost_of("fish_caviar", ["fish_head"]) == ("fish_head", 6.0) and H.cost_of("fish_caviar", ["pv_p_token"]) == ("pv_p_token", 3.0)
    assert H.cost_of("fish_caviar") is None and H.cost_of("stone", ["fish_head"]) is None
    with at_work():
        ds, c, t = shop_game([("fish_head", 20), ("pv_p_token", 40)], cash=500.0, coins=500.0)
        n = keeper(ds, "vendor_fishing")
        assert t.shops.keeper(n) == "fishing_store" and t.shops.title(n) == "Fishing store"     # no chat line needed
        groups = t.shops.groups(n)
        assert [g["title"] for g in groups] == ["Limited Time Only!", "Bait and Tackle", "Recipes", "Other Goods"]
        assert [g["limited"] for g in groups] == [True, False, False, True] and all(g["takes"] == ["fish_head"] for g in groups)
        flat = [r for g in groups for r in g["rows"]]
        assert [r["number"] for r in flat] == list(range(1, len(flat) + 1)) and groups[1]["first"] == len(groups[0]["rows"]) + 1
        assert [r["key"] for r in flat] == [r.key for r in t.shops.rows(n)]
        bait = next(r for r in flat if r["key"] == "fishing_bait_basic")
        assert (bait["pay_item"], bait["pay_count"], bait["money"], bait["price"], bait["pieces"], bait["currency"], bait["left"]) == (
            "fish_head", 3.0, "cash", 10.0, 10.0, CASH, None), bait
        assert "3 Fish Head" in bait["cost"] and "3 Fish Head" in c.answer("/shop bait")
        said = c.answer(f"/buy {bait['number']} 2")
        step(ds.world, 1)
        assert said == "Bought 20 Basic Bait for 6 Fish Head.", said
        assert bag(ds)["fish_head"] == 14 and bag(ds)["fishing_bait_basic"] == 20 and ds.panels.purse.amounts[CASH] == 500.0
        assert "you have 14 Fish Head" in c.answer(f"/buy {bait['number']} 5") and bag(ds)["fish_head"] == 14
        ds.world.remove_thing(n)
        m = keeper(ds, "vendor_pvp")
        assert t.shops.keeper(m) == "black_market" and t.shops.title(m) == "Black market"
        rows = t.shops.rows(m)
        pouch = next(k + 1 for k, r in enumerate(rows) if r.key == "inventory_expansion_pv_p")
        assert rows[pouch - 1].pay == ("pv_p_token", 30.0) and rows[pouch - 1].left is not None      # "Syndicate Specials" runs out
        assert all(r.pay and r.pay[0] == "pv_p_token" for r in rows if "pv_p_token" in T.data()["prices"][r.key].get("other", {}))
        assert all(r.pay is None for r in rows if "other" not in T.data()["prices"][r.key])           # those cost their money
        rows[pouch - 1].left = 3
        said = c.answer(f"/buy {pouch}")
        step(ds.world, 1)
        assert said.endswith("for 30 Contraband.") and bag(ds)["pv_p_token"] == 10 and bag(ds)["inventory_expansion_pv_p"] == 1, said
        assert "you have 10 Contraband" in c.answer(f"/buy {pouch}")

    print("the fishing store takes fish heads, the black market contraband, by the game's own prices: OK")


def test_an_outposts_keeper_has_its_shop():
    from types import SimpleNamespace as NS
    with at_work():
        ds, c, t = shop_game()
        n = keeper(ds, "vendor_outpost")
        assert t.shops.keeper(n) == "general_store"                  # no outposts known: as before
        at = ds.world.things[n].place
        for shop, key in (("gun store", "gun_store"), ("clothing store", "clothing_store"), ("food store", "food_store"),
                          ("mining store", "mining_store"), ("wood store", "wood_store"), ("general store", "general_store"),
                          ("fishing store", "fishing_store"), ("stables", "stables")):
            place = NS(shop=shop, at=(at[0] + 900.0, at[1] - 400.0, at[2]), reach=3000.0)
            ds.world.outposts = NS(nearest=lambda x, y, place=place: place)
            t.shops._at.clear()
            assert t.shops.keeper(n) == key and t.shops.title(n) == T.data()["shops"][key]["title"], shop
        assert c.answer("/shop").startswith("Stables")               # F and /shop show that shop, with no word said
        far = NS(shop="gun store", at=(at[0] + 9000.0, at[1], at[2]), reach=3000.0)
        ds.world.outposts = NS(nearest=lambda x, y: far)
        t.shops._at.clear()
        assert t.shops.keeper(n) == "general_store"                  # the nearest outpost is 90 m away: not his
        assert c.answer("/shop gun store").startswith("Gun store") and t.shops.keeper(n) == "gun_store"     # the word still wins
        ds.world.outposts = NS(nearest=lambda x, y: 1 / 0)
        t.shops._at.clear(), t.shops.kinds.clear()
        assert t.shops.keeper(n) == "general_store"                  # a fault there never takes the shop away
        with_real = ds.world.outposts = __import__("ds.world.outposts", fromlist=["x"]).make(START)
        if with_real is not None and with_real.outposts():           # the real list: every outpost's shop is one we have
            assert {p.shop.replace(" ", "_") for p in with_real.outposts()} <= set(T.data()["shops"])
    print("the keeper of an outpost has the shop of that outpost: OK")


def test_what_the_game_sells_worn_is_worn():
    from types import SimpleNamespace as NS
    from ds.world import durability
    with at_work():
        ds, c, t = shop_game(cash=5000.0, coins=5000.0)
        n = keeper(ds, "vendor_prospector")
        row = at = None
        for _ in range(200):                                         # a pickaxe is on the shelf one time in five or so
            t.shops._stock.clear()
            at, row = next(((k + 1, r) for k, r in enumerate(t.shops.rows(n)) if r.key.startswith("pickaxe")), (None, None))
            if row is not None:
                break
        assert row is not None and 0.35 <= row.extras["worn"] <= 0.9 and "(worn)" in row.text(at), row and row.extras
        assert t.shops.groups(n)[0]["rows"][at - 1]["extras"] == row.extras
        wear = durability.Durability()
        ds.world._gameplay = NS(durability=wear)
        assert c.answer(f"/buy {at}").startswith("Bought 1 ")
        (entity, state), = wear.state.items()
        assert state["key"] == row.key and state["now"] == round(wear.most(row.key) * row.extras["worn"]) < wear.most(row.key)
    print("a worn pickaxe from the prospector is worn in the backpack: OK")


def test_closed_at_night():
    with at_work():
        ds, c, t = shop_game()
        n, said = keeper(ds), ds.panels.chat.lines
        assert t.shops.closed(n) is None
        dusk = 2400.0 + 60.0
        ds.world.at(dusk, lambda: None)
        ds.world.clock = dusk
        for line in ("/shop", "/buy 1", "/sell stone 1", "/shop window"):
            assert "closed" in c.answer(line), (line, c.answer(line))
        assert "9 minutes" in c.answer("/shop")
        before = len(said)
        t.feed_input([], 0.0), t.feed_input([], 0.0)
        assert len(said) == before + 1 and "closed" in said[-1]
        t.feed_input([25], 0.0)
        assert "closed" in said[-1], said[-1]                          # the chat does not write the same line twice in a row
        ds.world.remove_thing(n)
        keeper(ds, "vendor_wandering")
        assert "closed" not in c.answer("/shop"), "the wandering one sells by night"
        ds.world.remove_thing(t.shops.near())
        ds.world.clock = 3000.0
        keeper(ds)
        assert c.answer("/shop").startswith("Stables")
    print("shops are shut by night, the wandering vendor is not: OK")


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
