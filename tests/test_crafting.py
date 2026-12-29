"""Crafting (ds/world/crafting.py) and what it shares with shops and placing (trade.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_crafting.py"""
import logging
import os
import random
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import commands as K, crafting as C, inventory as inv, purse, trade as T, trade_commands as TC  # noqa: E402
from tests.test_commands import START, at_work, game, step  # noqa: E402


class Commands(K.Commands, *(() if issubclass(K.Commands, TC.TradeCommands) else (TC.TradeCommands,))):
    pass


def shop_game(items=(), loot=True, **money):
    """-> (what the server has, the commands, the trade). `items` [(item, how many)], money cash=, coins=."""
    ds, _ = game(items or (("stone", 1),))
    ds.panels.chat = SimpleNamespace(lines=[])
    ds.panels.purse = purse.Purse(money or {"cash": 125.0})
    ds.trade = T.Trade(ds.world, ds.giver, ds.panels, ds.loot if loot else None, ds.item_moves, random.Random(3))
    return ds, Commands(ds, random.Random(2)), ds.trade


def bag(ds):
    out = {}
    for _, key, n in ds.world.bag.slots.values():
        out[key] = out.get(key, 0) + n
    return out


def refused(do, *words):
    try:
        said = do()
    except T.Refused as ex:
        assert all(w in str(ex) for w in words), str(ex)
        return
    raise AssertionError(f"not refused: {said}")


def test_the_lists():
    d, recipes = T.data(), C.recipes()
    assert len(recipes) > 250 and len(d["prices"]) > 700 and len(d["shops"]) == 11 and len(d["placed"]) > 90
    assert not [k for k in recipes if "test" in k]
    stations = {p.get("station") for p in d["placed"].values()}
    for name, r in recipes.items():
        assert r["item"] in inv.ITEMS or r["item"] in d["placed"], name
        assert set(r["by"]) - {b for b in r["by"] if b.startswith(C.TESTS)} <= stations | {"hand"}, name     # every station can be put up
        for keys, n in r["costs"]:
            assert n > 0 and all(k in inv.ITEMS for k in ([keys] if isinstance(keys, str) else keys)), name
    axe = recipes["axe_t1"]
    assert (axe["item"], axe["costs"], "hand" in axe["by"]) == ("axe_t1", [["timber_base", 5.0], ["stone", 2.0]], True)
    print(f"{len(recipes)} recipes, all of things the server has, every station can be put up: OK")


def test_names():
    keys = ["axe_t1", "axe", "pickaxe_t1", "ammo_rifle_tier2", "ammo_rifle_tier3", "stone"]
    assert T.find("stone", keys) == "stone" and T.find("Stones", keys) == "stone" and T.find("pickaxe_t1", keys) == "pickaxe_t1"
    refused(lambda: T.find("rifle", keys), "can be")
    refused(lambda: T.find("banana", keys), "no 'banana'")
    assert T.find("crude axe", ["axe_t1", "pickaxe_t1"]) == "axe_t1"                 # an axe is no pickaxe
    with at_work():
        ds, c, t = shop_game((("timber_base", 90), ("stone", 30)))
        assert C.recipes()[t.crafting.find("axe")]["item"] == "axe_t1", "with bare hands there is only this one"
        assert C.recipes()[t.crafting.find("Balanced Axe")]["item"] == "axe_t3" and "needs Workbench" in c.answer("/craft balanced axe")
        assert c.answer("/craft axe 2").startswith("Making 2 Crude Axe")
        refused(lambda: t.crafting.find("bench"), "can be")
    print("things are found by name, and an unclear name is told: OK")


def test_costs():
    b = inv.Bag((("stone", 5), ("meat_venison", 3), ("stone", 2), ("meat_bear", 1)))
    assert T.have(b, "stone") == 7 and T.have(b, ["meat_bear", "meat_venison"]) == 4
    take, short = T.plan(b, [["stone", 4]])
    assert take == {2: 2, 0: 2} and not short            # the small stack first
    b.locked.add(2)
    assert T.plan(b, [["stone", 4]])[0] == {0: 4}        # what is locked last
    take, short = T.plan(b, [[["meat_bear", "meat_venison"], 1], ["meat_bear", 1]])
    assert take == {3: 1, 1: 1} and not short            # the line that wants bear gets it
    take, short = T.plan(b, [["stone", 8], ["cloth", 1]])
    assert short == [(["stone"], 1), (["cloth"], 1)] and "Stone" in T.missing(short)
    assert T.take_out(b, {2: 2, 0: 1}) == {"stone": 3} and b.slots[0][2] == 4 and 2 not in b.slots and not b.locked
    print("costs are taken from the right stacks: OK")


def test_make_something():
    with at_work():
        ds, c, t = shop_game((("timber_base", 40), ("stone", 9)))
        version = ds.panels.version
        said = c.answer("/craft axe_t1 2")
        assert said.startswith("Making 2 ") and "6 seconds" in said, said
        assert bag(ds) == {"timber_base": 30, "stone": 5} and ds.panels.version > version        # taken at once
        step(ds.world, 2.8)
        assert "axe_t1" not in bag(ds)
        step(ds.world, 1.5)
        assert bag(ds)["axe_t1"] == 1 and not ds.panels.chat.lines
        assert c.answer("/craft axe_t1").startswith("Making 2 ")                                  # one more of the same
        assert "still making" in c.answer("/craft campfire")                                     # and nothing else
        step(ds.world, 7)
        assert bag(ds) == {"timber_base": 25, "stone": 3, "axe_t1": 3} and t.crafting.job is None
        assert ds.panels.chat.lines[-1].startswith("Made 3 "), ds.panels.chat.lines
        assert "you still need 40 " in c.answer("/craft axe_t1 13") or "still need" in c.answer("/craft axe_t1 13")
        assert "There is no" in c.answer("/craft banana").replace("there", "There") and "whole number" not in c.answer("/craft")
    print("materials go at once, the pieces come one by one: OK")


def test_stop():
    with at_work():
        ds, c, t = shop_game((("timber_base", 40), ("stone", 9)))
        c.answer("/craft axe_t1 3")
        step(ds.world, 4)
        said = c.answer("/craft stop")
        assert said.startswith("Stopped."), said
        step(ds.world, 8)
        assert bag(ds) == {"timber_base": 35, "stone": 7, "axe_t1": 1}, bag(ds)                  # one was made, two come back
        assert "not making" in c.answer("/craft stop") and t.crafting.job is None
    print("stopping gives back what was not used: OK")


def test_a_station_is_needed():
    with at_work():
        ds, c, t = shop_game((("tough_meat", 4), ("timber_base", 60), ("stone", 40)))
        said = c.answer("/craft food_charred_meat")
        assert "needs Campfire" in said and "near you" in said, said
        assert t.crafting.start("campfire").startswith("Making 1 Campfire")
        step(ds.world, 4)
        assert c.answer("/place campfire").startswith("Campfire is up") and set(t.crafting.stations()) == {"campfire"}
        assert "Campfire" in c.answer("/recipes")
        said = c.answer("/craft food_charred_meat")
        assert said.startswith("Making"), said
        ds.world.player.position = (START[0] - 900, START[1], START[2])
        assert not t.crafting.stations() and "near you" in c.answer("/craft food_charred_meat 1")
        step(ds.world, 60)
        assert any(k.startswith("food_charred") or "charred" in k for k in bag(ds)), bag(ds)
    print("a campfire has to stand near: OK")


def test_a_rolled_result():
    with at_work():
        ds, c, t = shop_game((("stone", 50),))
        t.placing.up[ds.loot.drop({"stone": 1}, START)] = "processing_station_stamp_mill"
        said = c.answer("/craft crush stone 2")
        assert said.startswith("Making 2 Crush Stone"), said
        step(ds.world, 2 * C.recipes()["crush_stone"]["seconds"] + 2)
        assert "Out came" in " ".join(ds.panels.chat.lines) and set(bag(ds)) - {"stone"}, (ds.panels.chat.lines, bag(ds))
    print("what comes out of crushed stone is rolled: OK")


def test_no_room():
    with at_work():
        ds, c, t = shop_game([("timber_base", 50)] * 29 + [("stone", 30)])
        t.crafting.start("axe_t1")
        step(ds.world, 5)
        (sack,) = ds.loot.boxes.values()
        assert sack.holds == {"axe_t1": 1} and "at your feet" in ds.panels.chat.lines[-1], ds.panels.chat.lines
        ds, c, t = shop_game([("cloth", 40), ("timber_base", 100), ("sinew", 9), ("component_weapon_common_t1_t2", 9)])
        os.environ["ALTA_PLACE_PAINTED"] = "1"
        try:
            assert "one Tent at a time" in c.answer("/craft tent 2") or "still need" in c.answer("/craft tent 2")
            del os.environ["ALTA_PLACE_PAINTED"]
            before = bag(ds)
            assert "cannot show" in c.answer("/craft tent") and bag(ds) == before and t.crafting.job is None     # nothing is taken
            os.environ["ALTA_PLACE_PAINTED"] = "1"
            said = c.answer("/craft tent")
            assert said.startswith("Making 1 "), said
            step(ds.world, 11)
            assert list(t.placing.up.values()) == ["building_tent"], ds.panels.chat.lines        # it goes up by itself
            ds, c, t = shop_game([("cloth", 15), ("timber_base", 50), ("sinew", 3), ("component_weapon_common_t1_t2", 8)])
            before = bag(ds)
            c.answer("/craft tent"), step(ds.world, 5)
            t.placing.up.update({ds.loot.drop({"stone": 1}, START): "stone" for _ in range(40)})                 # no more room for it now
            step(ds.world, 6)
            assert bag(ds) == before and "The materials are back" in " ".join(ds.panels.chat.lines), (bag(ds), ds.panels.chat.lines)
        finally:
            del os.environ["ALTA_PLACE_PAINTED"]
    print("no room: at the player's feet; a tent goes up at once: OK")


def test_lists_for_the_chat():
    with at_work():
        ds, c, t = shop_game((("timber_base", 40), ("stone", 9)))
        said = c.answer("/recipes")
        assert "Campfire" in said.split("\n")[0] and "/craft axe" in said, said
        said = c.answer("/recipes campfire")
        assert "15 " in said and "5 Stone" in said and "by hand" in said, said
        assert "no recipe" in c.answer("/recipes banana") and len(c.answer("/recipes a").split("\n")) == 13
        ds.trade = None
        assert "switched off" in c.answer("/craft axe") and "switched off" in c.answer("/shop")
    print("the lists can be read: OK")


def craft_shot(recipe, amount, body=3):
    from ds.world import window_actions as A
    name = "STU_GetCraftingInterface_ClientRequest_Craft"
    inner = {"Name": name, "Type": "c74216b08ed45603", "TypeStore": 0, "Value": {"Crafter": body, "Recipe": purse.asset_id(recipe),
             "Amount": amount, "ExtraRecipeManagers": [], "SpecificItems": [], "Manager": body, "Slot": 0}}
    leaving = {"Name": "_+DR_Component_CraftingManager+RootScript_Proxy5+OutLink7", "Type": "efd9ee38717fa51f", "TypeStore": 0,
               "Value": {"ClientRequest_Craft": inner}}
    assert A.exit_of(leaving) == C.CRAFT_EXIT and A.content(leaving)[1]["Amount"] == amount
    return {"UserWidgetInputs": [], "ClientOnlyExitInputs": [{"SourceNodeId": {"Data": {"EntityId": body, "InstanceId": 9, "NodeIndex": 16}},
                                                              "Data": leaving, "LinkIndex": 7}]}


def test_the_button_of_the_window():
    with at_work():
        ds, c, t = shop_game((("timber_base", 40), ("stone", 9)))
        assert t.crafting.feed(craft_shot(3482, 2.0)) and t.crafting.job.recipe == "axe_t1" and t.crafting.job.left == 2
        assert not t.crafting.feed(craft_shot(3482, 50.0)) and "still need" in ds.panels.chat.lines[-1]
        assert not t.crafting.feed(craft_shot(24, 1.0)) and "not in the list" in ds.panels.chat.lines[-1]
        assert not t.crafting.feed({"UserWidgetInputs": []})
    print("the game's own button does the same: OK")


def test_the_click_is_read():
    """As the game writes it (149e9e190): one question for the file, then its 64-bit number."""
    import struct
    from ds.unreal.bitio import BitReader
    from ds.world.input_decode import CLIENT_ONLY_EXIT, _default, _Reader
    from tests.test_clicks import Changes
    raw, extra = purse.asset_id(3482), purse.asset_id(3442)
    c = Changes()

    def typed(low, high):
        c.changed(), c.changed(), c.changed()            # it, its own data, its type
        c.raw("111" "1110" "0"), c.w.write_bits(low, 32), c.w.write_bits(high, 32)

    def file(number):
        c.changed(), c.changed(), c.w.write_bits(number & 0xFFFFFFFF, 32), c.w.write_bits(number >> 32, 32)

    c.changed(), c.changed()                             # whole, element
    c.changed(), c.changed(), c.number(3), c.number(9), c.number(16, 16)      # who asks
    typed(0x717FA51F, 0xEFD9EE38), typed(0x8ED45603, 0xC74216B0)
    c.changed(), c.number(3)                             # Crafter: the wrapper's question, then its own
    c.changed(), c.changed(), c.raw("0" "0"), c.w.write_bits(1, 4), c.same(), c.changed(), c.number(59)       # one more recipe manager
    c.changed(), c.number(3)                             # Manager
    file(raw)                                            # Recipe
    c.changed(), c.raw("0"), c.w.write_bits(struct.unpack("<I", struct.pack("<f", 2.0))[0], 32)                # Amount
    c.changed(), c.changed(), c.raw("0" "0"), c.w.write_bits(2, 4), c.same()                                   # two items of its choice
    file(extra), file(raw)
    c.same()                                             # Slot: none
    c.number(7), c.raw("1")                              # LinkIndex, the end
    w = c.end()
    got = _Reader(BitReader(w.to_bytes(), w.num_bits)).value(CLIENT_ONLY_EXIT, _default(CLIENT_ONLY_EXIT))
    from ds.world import window_actions as A
    what, v = A.content(got["Data"])
    assert what == "GetCraftingInterface_ClientRequest_Craft" and got["LinkIndex"] == 7
    assert v == {"Crafter": 3, "ExtraRecipeManagers": [59], "Manager": 3, "Recipe": raw, "Amount": 2.0, "SpecificItems": [extra, raw],
                 "Slot": 0}, v
    assert C.by_asset()[raw] == "axe_t1" and A.words(got["Data"])
    print("the click on the button can be read to its end: OK")


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
