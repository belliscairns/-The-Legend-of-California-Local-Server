"""Selling by the mouse, buying back, the full price for half an hour and the words (ds/world/shop_sale.py), in the whole server
with every switch of run_everything.bat and a stand-in for the game. Nothing here opens a port or writes the save.
Standalone: `python tests/test_shop_sale.py [name]`."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import item_moves, loot, producer, shop_pages as P, shop_sale as S, shop_window as W, shops as H  # noqa: E402
from ds.world.panels import ESCAPE  # noqa: E402
from ds.world.trade import Refused, data  # noqa: E402
from tests.test_rejoin import prod_of  # noqa: E402
from tests.test_shop_pages_play import BODY, Game as Page_  # noqa: E402
from tests.test_trade_play import CASH, COINS  # noqa: E402

SELL = {"ALTA_SHOP_WINDOW": "sell"}
ALL = {**SELL, S.BUYBACK: "group", S.SELLBACK: "1", S.WORDS: "1"}
STONE = data()["prices"]["stone"]["sell"]
GUN = next(k for k in ("weapon_mod_repeater_carbine_bayonet", "shotgun_pump") if k in data()["prices"])
TOOL = "pickaxe_t2" if "pickaxe_t2" in data()["prices"] else next(k for k in data()["prices"] if k.startswith("pickaxe"))


class Game(Page_):
    def __init__(self, **more):
        super().__init__(**more)
        self.states = {}                                 # instance -> its last state, as the server wrote it

    def __enter__(self):
        real, me = S.with_parts, self

        def spy(instances, entity):
            out = real(instances, entity)
            numbers = [row[0] for row in out]
            assert numbers == sorted(set(numbers))
            me.states = {}
            for number, netid, state in out:
                if netid in (W.UI, W.IFACE, W.GROUP, W.ROW):
                    me.states.setdefault(netid, {})[state.get("shop_row", -1), number >= S.PARTS_FIRST] = state
            return out
        self.real_parts, S.with_parts = real, spy
        return super().__enter__()

    def __exit__(self, *_):
        S.with_parts = self.real_parts
        super().__exit__(*_)

    def group_sent(self):
        """The numbers of the group's parts in the body's last script data."""
        return sorted(at for rows in self.states.values() for at, extra in rows if extra)

    def sent(self):
        """The first group as test_shop_pages_play asks for it; the second one has its own test."""
        assert self.states.get(W.GROUP) and self.window.view()[0]

    def shop(self):
        self.stand_at(self.keeper), self.tap()
        assert self.server.panels.open == "shop", self.faults.lines
        return self.window

    def slots(self, key):
        return sorted(n for n, row in self.server.world.bag.slots.items() if row[1] == key)

    def right_click(self, slot, wait=0.8):
        """A right click on a thing of the backpack, as window_actions.py reads it."""
        moves, bag = self.server.item_moves, self.server.world.bag
        moves._try("PrimaryAction", lambda: moves._answer("PrimaryAction", {"Instigator": BODY, "Slot": float(slot)}, bag.backpack_id, 1))
        self.play(seconds=wait)

    def back(self):
        return [producer.ANNOUNCED[s.number] for s in self.window.back]

    def click_back(self, at, event=W.RIGHT_CLICK):
        self.report(W._parts[S.BACK_ROWS][at], W.R_ROW, event)

    def over(self):
        view = self.window.view()
        return producer.ANNOUNCED[view[4]] if len(view) > 4 else None

    @property
    def shops(self):
        return self.server.trade.shops

    def drop_known(self, *parts):
        self.faults.lines[:] = [x for x in self.faults.lines if not any(p in x for p in parts)]


def refused(do):
    try:
        do()
    except Refused as ex:
        return str(ex)
    raise AssertionError("it was not refused")


def test_the_mouse_sells_that_stack_and_never_a_locked_one():
    with Game(**SELL) as g:
        s = g.server
        bag = s.world.bag
        g.give("stone", 50)
        first, = g.slots("stone")
        s.item_moves._try("split", lambda: s.item_moves.move(bag, first, bag, 9, count=20.0))
        bag.locked.add(9)
        g.shop()
        coins, before = g.money(COINS), dict(bag.slots)
        assert g.over() == "Right click your own things to sell them"
        hud = g.server.panels.live_state(W.HUD, {"var_members": 42, "var_values": {}, "branch_value": 0}, BODY, {W.HUD: 9, W.INVENTORY: 4})
        assert [a.netid for a in hud["var_values"][W.HUD_VISIBLE].items] == [W.PANEL, W.INVENTORY_PANEL]
        assert [a.netid for a in g.states[W.UI][-1, False]["var_values"][W.U_VISIBLE].items] == [W.PANEL, W.INVENTORY_PANEL]
        g.right_click(9)
        assert dict(bag.slots) == before and g.money(COINS) == coins and 9 in bag.locked, "a locked stack, and no other in its place"
        assert g.heading() == "That is locked: unlock it first" == g.over(), g.heading()
        g.right_click(first)
        assert first not in bag.slots and bag.slots[9] == before[9], "that stack alone"
        assert g.money(COINS) == round(coins + 30 * STONE, 2) and list(g.shops.sold) == [("stone", 30.0, round(30 * STONE, 2))]
        assert g.over().startswith("Sold 30 Stone for"), g.over()
        said = list(g.faults.lines)
        assert W.primary(bag, first) in ("", None) and g.faults.lines == said
        # what is in the hand
        held, real = bag.slots[9][0], bag.in_hands
        bag.locked.clear()
        bag.in_hands = lambda: [*real(), held]
        g.right_click(9)
        assert 9 in bag.slots and g.heading() == "That is in your hands"
        bag.in_hands = real
        # nothing is worth something, no purse, another keeper
        for change, words in ((("near", lambda: g.keeper + 1), "another shopkeeper"),):
            kept = getattr(g.shops, change[0])
            setattr(g.shops, change[0], change[1])
            g.shops.closed = lambda n: None
            g.right_click(9)
            setattr(g.shops, change[0], kept)
            del g.shops.closed
            assert 9 in bag.slots and words in g.heading().lower(), g.heading()
        g.say("/buyback")
        g.play(seconds=1.0)
        assert g.bag()["stone"] == 50 and g.money(COINS) == coins
        g.play(ESCAPE), g.play()
        assert s.panels.open is None and W.primary(bag, 9) is None, "closed: a right click uses the thing"
        g.fine()
    print("a right click sells that stack; locked, in the hand, another keeper: not; buying back: OK")


def test_other_pages_have_no_inventory_and_sell_nothing():
    with Game(**SELL) as g:
        g.give("stone", 50)
        box = g.up("storage_box_common_t1")
        g.stand_at(box), g.tap()
        assert g.window.open and g.window.page is not None and g.window.page.title() != "Sell your things"
        assert [a.netid for a in g.states[W.UI][-1, False]["var_values"][W.U_VISIBLE].items] == [W.PANEL]
        made = {"branch_value": 0, "var_values": {}}
        assert W.beside(W.INVENTORY, made, W.NAME) is made
        assert W.primary(g.server.world.bag, g.slots("stone")[0]) is None and g.bag()["stone"] == 50
        g.play(ESCAPE), g.play()
        g.shop()
        g.click("What they pay")
        assert W.beside(W.INVENTORY, made, W.NAME) is not made and any(r.startswith("50 Stone") for r in g.rows())
        g.fine()
    print("a storage box has no inventory beside it and sells nothing: OK")


def test_wear_and_mods_come_back():
    from ds.world import weapon_mods
    with Game(ALTA_DURABILITY="1", **SELL) as g:
        g.give(TOOL), g.give("shotgun_pump")
        bag, wear = g.server.world.bag, loot.wear_keeper(g.server.world)
        assert wear is not None and weapon_mods._active is not None
        (slot,), (gun,) = g.slots(TOOL), g.slots("shotgun_pump")
        thing, other = bag.slots[slot][0], bag.slots[gun][0]
        wear.track(thing, TOOL)
        wear.state[thing].update(now=7.0, life=11.0)
        weapon_mods._active.on[other] = ["weapon_mod_x"]
        g.shop(), g.right_click(slot), g.right_click(gun)
        assert thing not in wear.state and other not in weapon_mods._active.on and TOOL not in g.bag()
        json.dumps(g.shops.dump_sold())
        g.shops.load_sold(json.loads(json.dumps(g.shops.dump_sold())))      # the save in between
        g.say("/buyback", 1.0), g.say("/buyback", 1.0)
        thing, other = (bag.slots[g.slots(k)[0]][0] for k in (TOOL, "shotgun_pump"))
        assert (wear.state[thing]["now"], wear.state[thing]["life"]) == (7.0, 11.0), "selling and buying back mends nothing"
        assert weapon_mods._active.on[other] == ["weapon_mod_x"]
        weapon_mods._active.on.clear()
        g.fine()
    print("what was worn is worn, the mods are in the gun: OK")


def test_a_failure_loses_nothing():
    with Game(**{S.BUYBACK: "1"}) as g:
        g.give(TOOL), g.give("stone", 20)
        g.shop()
        shops, bag = g.shops, g.server.world.bag
        shops.sell("stone"), shops.sell(TOOL.replace("_", " "))
        coins, sold = g.money(COINS), list(shops.sold)
        real, g.server.giver.give = g.server.giver.give, lambda *a: (_ for _ in ()).throw(ValueError("the backpack has no room for it"))
        assert "no room" in refused(shops.buyback) and (g.money(COINS), list(shops.sold)) == (coins, sold), "a tool is not laid down"
        dropped, g.server.loot.drop = g.server.loot.drop, lambda *a: 1 / 0
        assert "did not work" in refused(lambda: shops.buyback() if shops.sold[-1][0] == "stone" else S.buyback(shops, shops.sold[0]))
        assert (g.money(COINS), list(shops.sold)) == (coins, sold)
        g.server.loot.drop, g.server.giver.give = dropped, real
        g.server.panels.purse.amounts[COINS] = 0.0
        assert "costs" in refused(shops.buyback) and list(shops.sold) == sold
        gone = shops.sold[0]
        g.server.panels.purse.amounts[COINS] = coins
        S.buyback(shops, gone)
        assert "not there any more" in refused(lambda: S.buyback(shops, gone)), "one sale is had back once"
        locked, = g.slots("stone") or [None]
        g.play(seconds=1.0)
        for slot in g.slots("stone"):
            bag.locked.add(slot)
        assert refused(lambda: S.sell_taken(shops, "stone", {g.slots("stone")[0]: 1.0})) == "that is locked: unlock it first"
        g.drop_known("buying back failed")
        g.fine()
    print("no room, no money, a fault, twice: nothing is lost or doubled: OK")


def test_the_page_of_ten():
    with Game(**{S.BUYBACK: "1"}) as g:
        g.shop()
        assert not [r for r in g.rows() if r.startswith("Buy back")], "nothing sold: no row"
        for n in range(1, 13):
            g.give("stone", n)
            g.shops.sell("stone")
        assert len(g.shops.sold) == 10
        g.window.fill(), g.play(seconds=0.6)
        g.click("Buy back >", W.LEFT_CLICK)
        assert g.window.page.title() == "Buy back" and g.rows()[0] == "12 Stone" and g.over() == "Right click: buy it back"
        g.click("10 Stone")
        g.play(seconds=1.0)
        assert g.bag()["stone"] == 10 and [r[1] for r in g.shops.sold] == [3, 4, 5, 6, 7, 8, 9, 11, 12]
        assert not W._parts.get(S.BACK) and "10 Stone" not in g.rows(), "=1 puts nothing more on the body"
        g.click("< Back to the shop")
        assert g.window.page is None
        g.fine()
    print("the page: ten sales, the newest first, any of them: OK")


def buy_one(g, key, group="Goods", **price):
    """Puts one thing on the shelf and buys it. -> its slot."""
    row = H.Row(key, None)
    for name, value in price.items():
        setattr(row, name, value)
    g.shops.stock(g.keeper)[0][1].insert(0, row)
    g.server.panels.purse.amounts.update({CASH: 500.0, COINS: 500.0})
    g.shops.buy("1")
    g.play(seconds=1.0)
    return g.slots(key)[-1]


def test_the_full_price_for_half_an_hour():
    price = data()["prices"][TOOL]
    which = CASH if price["money"] == "cash" else COINS
    with Game(**{S.SELLBACK: "1", **SELL}) as g:
        g.shop()
        slot = buy_one(g, TOOL)
        had = g.money(which)
        g.right_click(slot)
        assert g.money(which) == round(had + price["buy"], 2), "all of it, in the money it was bought with"
        g.say("/buyback", 1.0)
        assert g.money(which) == had
        # the save: by its slot, seconds left
        saved = json.loads(json.dumps(g.shops.dump_sold()))
        assert saved["fresh"] and saved["fresh"][0][1] == TOOL and 1700 < saved["fresh"][0][5] < 1800, saved
        g.shops.fresh.clear()
        g.shops.load_sold(saved)
        slot, = g.slots(TOOL)
        thing = g.server.world.bag.slots[slot][0]
        assert S.fresh_of(g.shops, thing, TOOL) and not S.fresh_of(g.shops, thing, "stone"), "another thing with its number has no such price"
        g.window.turn(P.Sell(g.window, g.keeper)), g.play(seconds=0.6)
        assert any("full price" in r for r in g.rows()), g.rows()
        g.shops.fresh[thing] = (*g.shops.fresh[thing][:4], g.server.world.clock)
        coins = g.money(COINS)
        g.window.turn(None), g.play(seconds=0.6)
        g.right_click(slot)
        assert g.money(COINS) == round(coins + price["sell"], 2), "half an hour is over: a fifth"
        # what stacks has no such price
        g.shops.fresh.clear()
        slot = buy_one(g, "stone")
        assert not g.shops.fresh
        # paid with a thing: that thing comes back
        g.give("fish_head", 10)
        slot = buy_one(g, TOOL, pay=("fish_head", 6.0))
        assert g.bag()["fish_head"] == 4
        g.right_click(slot)
        assert g.bag()["fish_head"] == 10 and g.shops.sold[-1].more["pay"] == ["fish_head", 6.0]
        g.say("/buyback", 1.0)
        assert g.bag()["fish_head"] == 4 and TOOL in g.bag()
        g.drop_known("no window")
        g.fine()
    print("the full price for half an hour, in cash, coins or fish heads, and after a save: OK")


def test_the_words():
    with Game(**{S.WORDS: "1"}) as g:
        g.give("stone", 50)
        g.shop()
        g.click("Sell your things")
        assert g.over() == "Right click: sell (or BUY)"
        row = g.rows().index(f"50 Stone, pays {50 * STONE:.2f} coins")
        assert g.window.rows[row].row.price == 0.0, "no price: nothing is drawn red"
        g.click("50 Stone")
        assert "stone" not in g.bag()
        long = P.Line("W" * 60, 1234.5, "coins", gain=True)
        assert len(long.name) == P.LETTERS and long.name.endswith(", pays 1,234.50 coins")
        g.fine()
    assert P.Line("x", 5.0, "cash", gain=True).price == 5.0, "off: a price as before"
    print("what one gets is a word, the button is named: OK")


def test_the_group_under_the_shelf():
    with Game(**ALL) as g:
        s, shops = g.server, None
        assert W._parts[S.BACK] and len(W._parts[S.BACK_ROWS]) == S.GROUP_ROWS
        assert [W._parts[S.BACK], *W._parts[S.BACK_ROWS]] == [21080, 21081, 21082, 21083]
        g.play(seconds=0.5)
        assert not g.group_sent(), "nothing of it at the join"
        g.shop()
        assert not g.group_sent() and not g.back(), "nothing sold: no group"
        one = g.states[W.IFACE][-1, False]
        assert len(one["var_values"][W.I_LISTS].items) == 1
        for n in (5, 6):
            g.give("stone", n)
            g.right_click(g.slots("stone")[0])
        assert g.back() == ["6 Stone", "5 Stone"], g.back()
        assert not [r for r in g.rows() if r.startswith("Buy back")], "the group is there: no row for the page"
        two, group = g.states[W.IFACE][-1, False], g.states[W.GROUP][-1, True]
        assert len(two["var_values"][W.I_LISTS].items) == 2 and two["branch_value"] == one["branch_value"]
        first = g.states[W.GROUP][-1, False]
        assert group["branch_value"] == first["branch_value"] and set(group["var_values"]) == set(first["var_values"]) | {W.G_IDX}
        record = group["var_values"][W.G_LIST]
        assert record.values[S.DISPLAY_INDEX] == 999.0 and producer.ANNOUNCED[record.values[W.GR_TITLE].number] == "Buy back"
        assert group["var_values"][W.G_WIDGET].__dict__ != first["var_values"][W.G_WIDGET].__dict__
        row, like = g.states[W.ROW][1, True], g.states[W.ROW][1, False]
        assert row["branch_value"] == like["branch_value"] == W.R_LINK and set(row["var_values"]) == set(like["var_values"])
        assert g.group_sent() == [-1, 0, 1], "two rows, two parts"
        assert group["parent"] == W._parts[W.IFACE] and row["parent"] == 21080
        g.click_back(1, W.LEFT_CLICK)
        two = g.states[W.IFACE][-1, False]["var_values"]
        assert (two[W.I_ROW], two[W.I_GROUP]) == (1.0, 1.0) and g.window.selected == -1.0
        coins = g.money(COINS)
        g.report(W._parts[W.IFACE], W.I_MAIN, W.BUY_BUTTON)
        assert g.bag() and g.bag().get("stone") == 5 and g.money(COINS) == round(coins - round(5 * STONE, 2), 2) and g.back() == ["6 Stone"]
        g.report(W._parts[W.IFACE], W.I_MAIN, W.BUY_BUTTON)
        assert g.back() == ["6 Stone"], "nothing is chosen any more"
        g.click_back(0)
        g.play(seconds=1.0)
        assert g.bag()["stone"] == 11 and not g.back() and not g.group_sent()
        for n in range(4):
            g.give("wood" if "wood" in data()["prices"] else "clay", 2 + n)
            g.shops.sell("wood" if "wood" in data()["prices"] else "clay")
        g.window.fill(), g.play(seconds=0.6)
        assert len(g.back()) == 3 and g.back()[-1] == "All you sold >"
        g.click_back(2, W.LEFT_CLICK)
        assert g.window.page.title() == "Buy back" and not g.back() and len(g.shops.sold) == 4
        g.click("< Back to the shop")
        # less and less room: the page's row in place of the group
        room = s.world.room_bits
        for rows in (12, 7, 6, 3):
            s.world.room_bits = s.world.used_bits(wild=False) + W.FRAME_ROOM + 800 + rows * (W.ROW_ROOM + 64) + 10
            g.window.fill()
            assert len(g.window.back) == max(0, min(3, rows - 6)) and len(g.window.rows) + (len(g.window.back) + 1 if g.window.back else 0) <= rows
            assert g.window.back or any("Buy back >" == W.row_name(r.row) for r in g.window.rows) or rows == 3, rows
        s.world.room_bits = room
        g.window.fill(), g.play(seconds=0.5)
        assert g.back()
        x, y, z = s.world.player.position
        s.world.move_thing(g.keeper, (x + 5000, y, z))
        g.play(seconds=1.5)
        assert s.panels.open is None and not g.group_sent()
        assert not [n for n in producer.ANNOUNCED if W.TEXT_FIRST <= n <= W.PAGES_LAST]
        g.drop_known("rows only")
        g.fine()
    print("the group: two copies, its rows, the button, no room, walking away: OK")


def test_what_was_chosen_is_not_another_thing_after_a_sale():
    """Chosen with the left button, then the rows change: BUY must not hit the thing that has come into that place."""
    with Game(**ALL) as g:
        for n in (5, 6):
            g.give("stone", n)
            g.shop(), g.right_click(g.slots("stone")[0])
        assert g.back() == ["6 Stone", "5 Stone"]
        buy = lambda: g.report(W._parts[W.IFACE], W.I_MAIN, W.BUY_BUTTON)
        g.click_back(0, W.LEFT_CLICK)                    # "6 Stone" is chosen
        g.give("bone", 50), g.right_click(g.slots("bone")[0])
        assert g.back()[0] == "50 Bone"
        sold, coins = len(g.shops.sold), g.money(COINS)
        buy()
        assert (len(g.shops.sold), g.money(COINS)) == (sold, coins), "BUY took the bones back, the stones were chosen"
        g.give("clay", 3), g.give("bone", 40), g.give("stone", 7)
        g.click("What they pay")
        g.play(seconds=0.6)
        g.click("40 Bone", W.LEFT_CLICK)
        g.right_click(g.slots("bone")[0])                # sold in the inventory beside it: the next row is in its place
        g.play(seconds=0.6)
        had = dict(g.bag())
        buy()
        assert g.bag() == had, "BUY sold another thing than the chosen one"
        g.fine()
    print("what was chosen is not another thing after a sale: OK")


def test_a_save_read_without_the_switches():
    """What was sold for fish heads or dollars has no price in coins: without the switches it must not be had back for nothing."""
    saved = {"sold": [["stone", 5.0, 1.0], [TOOL, 1.0, 0.0], [TOOL, 1.0, 4.0]],
             "more": [{}, {"pay": ["fish_head", 6.0]}, {"money": "cash"}], "fresh": []}
    with Game() as g:
        g.shops.load_sold(json.loads(json.dumps(saved)))
        assert [tuple(row) for row in g.shops.sold] == [("stone", 5.0, 1.0)], list(g.shops.sold)
        g.shops.load_sold({"sold": saved["sold"]})
        assert len(g.shops.sold) == 3, "a file from before is read as before"
    with Game(**{S.BUYBACK: "1"}) as g:
        g.shops.load_sold(json.loads(json.dumps(saved)))
        assert len(g.shops.sold) == 3 and g.shops.sold[1].more["pay"] == ["fish_head", 6.0]
        g.shops.fresh = {77: (TOOL, 9.0, "coins", None, 1e9)}
        t = g.server.trade
        t.joined(t.giver, t.panels)
        assert not g.shops.fresh, "a kept world: another thing can have that number in the next join"
    print("a save with fish heads read without the switches: OK")


def test_a_second_join_with_the_group_open():
    from tests.test_rejoin import Game as Client
    with Game(**ALL) as g:
        s = g.server
        g.give("stone", 5), g.shop(), g.right_click(g.slots("stone")[0])
        assert g.back() == ["5 Stone"]
        g.game.leave()
        g.game = Client(s, 50002).join()
        g.play(seconds=2.0)
        assert s.panels.open is None and not g.group_sent(), "closed at the new join"
        g.keeper = next(n for n in s.world.things if g.shops.keeper(n))
        g.shop()
        assert list(g.shops.sold)[-1][0] == "stone" and g.back() == ["5 Stone"]
        had = g.bag().get("stone", 0)
        s.panels.purse.amounts[COINS] = 10.0             # no save here: the new join has the test money
        g.click_back(0)
        g.play(seconds=1.0)
        assert g.bag().get("stone") == had + 5 and not g.back()
        g.fine()
    print("a second join: the group opens again: OK")


def test_the_room_of_the_longest_window():
    """The biggest message with twelve rows, the group and the inventory beside; and that it costs nothing before."""
    from tests import test_shop_window as T
    grown = {}

    def bits():
        instances, numbers = T.body()
        told = [(n, script, W.live_state(script, state, T.PLAYER, numbers) or state) for n, script, state in instances]
        return producer.encode_ds_payload(S.with_parts(told, T.PLAYER), producer.DS_SYNC_SIMULATED).num_bits
    for name in ("", "group"):
        with T.switches("buy", rows="12", bits="data"):
            os.environ.update({P.SWITCH: "1", S.BUYBACK: name} if name else {P.SWITCH: "1"})
            for n in [n for n in producer.ANNOUNCED if W.TEXT_FIRST <= n <= W.PAGES_LAST]:
                del producer.ANNOUNCED[n]                # an earlier test's texts; its own numbers begin anew here
            try:
                trade = T.Trade()
                trade.shops.sold = []
                T.states()
                closed = bits()
                W.show(trade, T.KEEPER)
                opened = bits()
                trade.shops.sold = [("stone", 5.0 + n, 1.0) for n in range(3)]
                W._now.fill()
                more = bits()
                grown[name] = closed, opened, more, len(W._now.back)
            finally:
                os.environ.pop(P.SWITCH, None), os.environ.pop(S.BUYBACK, None)
    asleep, group = grown["group"][0] - grown[""][0], grown["group"][2] - grown["group"][1]
    print("  bits asleep", asleep, "; the group with", grown["group"][3], "rows", group, grown)
    assert grown["group"][3] == 3 and asleep == 0 and group <= 4 * W.ROW_ROOM, "the group is booked as its rows and one more"
    with Game(**ALL) as g:
        for n in (5, 6, 7):
            g.give("stone", n), g.stand_at(g.keeper), g.shops.sell("stone")
        for key in [k for k in data()["prices"] if k.startswith("crafting_recipe_")][:60]:
            try:
                g.server.giver.give(key, 1.0)
            except ValueError:
                break
        g.play(seconds=2.0)
        g.shop()
        prod, sizes = prod_of(g.server, g.game), []
        real = prod.produce_frame_bits

        def spy(*a, **k):
            out = real(*a, **k)
            sizes.append((out[0] if isinstance(out, tuple) else out).num_bits)
            return out
        prod.produce_frame_bits = spy
        g.window.fill(), g.play(seconds=2.0)
        print("  largest message", max(sizes), "of", g.server.WORLD_MESSAGE_BITS_MAX, "rows", len(g.window.rows), "+", len(g.window.back))
        assert max(sizes) < g.server.WORLD_MESSAGE_BITS_MAX
        g.fine()
    print("the room: OK")


def test_off():
    """Without the switches: plain sales, the same save, no part, no other word. (The bytes against the server before: see the note.)"""
    with Game() as g:
        assert not S.rules()
        assert S.BACK not in W._parts and (g.window is None or g.window.world is not g.server.world)
        g.give("stone", 5), g.give(TOOL)
        g.shop()
        g.click("Sell your things")
        assert "5 Stone" in g.rows() and g.over() == "Right click: sell"
        g.click("5 Stone")
        assert type(g.shops.sold[-1]) is tuple and g.shops.dump_sold() == {"sold": [["stone", 5.0, round(5 * STONE, 2)]]}
        assert "Buy back 5 Stone" in g.rows() and not getattr(g.shops, "fresh", None)
        assert W.primary(g.server.world.bag, g.slots(TOOL)[0]) is None, "=buy: a right click in the backpack is no sale"
        g.fine()
    print("off: as before: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or name in sys.argv[1:]):
            test()
