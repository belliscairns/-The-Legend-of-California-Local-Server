"""Quality, material and wear of a thing (ds/world/gear.py) and its pages in the list window (gear_page.py), in the whole server
with a stand-in for the game. No port, no real save. Standalone: `python tests/test_gear.py [name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import crafting, gear, gear_page, weapon_mods, weapons  # noqa: E402
from ds.world.purse import CURRENCY  # noqa: E402
from ds.world.trade import Refused  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_shop_pages_play import Game as _Game  # noqa: E402

CASH = CURRENCY["cash"]
ON = {"ALTA_ITEM_QUALITY": "1", "ALTA_PELT_BONUSES": "1", "ALTA_DURABILITY": "1", "ALTA_GEAR_PAGE": "1", "ALTA_LEARN": "0",
      "ALTA_HORSE_GEAR": "1", "ALTA_SAVE": "0"}


class Game(_Game):
    def __enter__(self):
        from ds.world import gameplay
        gameplay._last = None                            # without a save the clothes of the join before are kept in the run:
        gameplay._kept.clear()                           # here each test begins with a new character
        return super().__enter__()


def one(g, key):
    """The thing of this kind in the backpack."""
    return next(row[0] for row in g.server.world.bag.slots.values() if row[1] == key)


def pay(g, recipe, extra=()):
    for keys, n in crafting.recipes()[recipe]["costs"]:
        g.give(keys if isinstance(keys, str) else keys[0], n)
    for key in extra:
        g.give(key)


def make(g, recipe, picked=(), extra=()):
    pay(g, recipe, extra)
    g.server.trade.crafting.start(recipe, 1, near=False, picked=list(picked))
    g.play(seconds=20.0)
    return one(g, crafting.recipes()[recipe]["item"])


def refused(do, *what):
    try:
        do()
    except ValueError as ex:
        assert all(w in str(ex) for w in what), ex
        return str(ex)
    raise AssertionError("it was not refused")


def test_off_is_nothing():
    with Game(ALTA_SAVE="0") as g:
        s = g.server
        assert s.gear is None and gear.now() is None
        for name in ("strike", "in_reach", "blow"):
            hooks_ = getattr(getattr(s.combat, name), "has", None)
            assert hooks_ is None or not hooks_("gear"), name
        assert s.equipment.quality is None and s.equipment.more is None
        w = weapons.WEAPONS["pistol_double_action"]
        assert gear.weapon(s.body_anim, 1, w) is w and gear.quality_of(5) is None and gear.worth(5, "coat_t4") == 1.0
        r = crafting.recipes()["coat_t4"]
        assert gear.with_pelt(r, ["bear_pelt"]) is r, "a pelt in the click takes nothing"
        number = g.up("workbench")
        g.stand_at(number), g.tap()
        assert g.window is None or not g.window.open, "a workbench has no page of its own"
        box = g.server.trade.storage.box(g.up(next(iter(__import__("ds.world.storage", fromlist=["x"]).BOXES))))
        assert "gear" not in box.dump() and set(s.trade.shops.dump_sold()) == {"sold"}
        g.fine()


def test_a_recipe_makes_a_good_thing_and_it_counts():
    with Game(**ON) as g:
        s = g.server
        coat = make(g, "coat_t4_rare")
        assert s.gear.quality(coat) == 2 and s.gear.shown(coat, "coat_t4") == "Rare"
        slot = next(n for n, row in s.world.bag.slots.items() if row[0] == coat)
        before = s.equipment.protection()                # the clothes of a new character
        s.equipment.equip(slot)
        after = s.equipment.protection()
        assert after - before == 12.0, ("10 of the coat and 2 of its quality", before, after, s.equipment.worn, s.gear.rec)
        assert s.durability.most_of(coat, "coat_t4") == 400, "clothing has no durability curve"
        gun = make(g, "darevolver_epic")
        assert s.gear.quality(gun) == 3 and s.durability.most_of(gun, "pistol_double_action") == 224    # 140 x 1.6
        s.durability.use(gun, "pistol_double_action", "shot")
        assert s.durability.left(gun) == 223
        assert weapon_mods._own(gun) == 3 and weapon_mods.slots_of("pistol_double_action", weapon_mods._own(gun)) == 3
        g.give("pistol_double_action")
        plain = next(r[0] for r in s.world.bag.slots.values() if r[1] == "pistol_double_action" and r[0] != gun)
        assert s.gear.quality(plain) == 0 and weapon_mods.slots_of("pistol_double_action", weapon_mods._own(plain)) == 1
        from ds.world.combat import SHOTS
        s.body_anim.slots[3], s.body_anim.entity[3] = "pistol_double_action", gun
        s.body_anim.slot = s.body_anim.wanted = 3
        base = SHOTS["pistol_double_action"]
        assert abs(gear.shot(s.combat, "pistol_double_action", base).damage - base.damage * 3.0) < 1e-6
        s.body_anim.entity[3] = plain
        assert gear.shot(s.combat, "pistol_double_action", base) is base
        g.fine()


def test_what_a_good_tool_yields():
    with Game(**ON) as g:
        s = g.server
        for slot, name, key, had, wanted in ((1, "axe_t4_epic", "axe_t4", {"Lumberjacking_WoodYield": 0.6, "Lumberjacking_LogYield": 0.2}, {"Lumberjacking_WoodYield": 1.2, "Lumberjacking_LogYield": 0.4}),
                                             (2, "pickaxe_t4_epic", "pickaxe_t4", {"MiningYield": 0.5}, {"MiningYield": 1.0})):
            tool = make(g, name)
            s.body_anim.slots[slot], s.body_anim.entity[slot] = key, tool
            s.body_anim.slot = s.body_anim.wanted = slot
            got = gear.yields(dict(had), key)
            assert {n: round(v, 3) for n, v in got.items()} == wanted, got


def test_a_blow():
    with Game(**ON) as g:
        s = g.server
        axe = make(g, "axe_t4_epic")
        s.gear.put(axe, "axe_t4", {"q": 3, "m": ["timber_special_eucalyptus", "Tool_Axe"]})
        g.give("hat_t4")
        hat = one(g, "hat_t4")
        s.gear.put(hat, "hat_t4", {"m": ["coyote_pelt", "Hat"]})
        s.equipment.equip(next(n for n, r in s.world.bag.slots.items() if r[0] == hat))
        s.body_anim.slots[1], s.body_anim.entity[1] = "axe_t4", axe
        s.body_anim.slot = s.body_anim.wanted = 1
        got = []
        hits = s.combat.strike
        hits.add(lambda go, number, damage, *m, **n: got.append(damage) or True, order=26, name="test", kind="around")
        s.body_anim.on_blow.base = None                  # only what hears of the swing
        s.body_anim.on_blow("axe_t4")
        s.combat.in_reach(__import__("ds.world.combat", fromlist=["x"]).BLOWS["fists"], (1.0, 0.0, 0.0))
        number = g.keeper
        s.combat.strike(number, 100.0, direction=(1.0, 0.0, 0.0), jerks=True)
        s.combat.strike(number, 100.0, direction=(1.0, 0.0, 0.0), jerks=True)
        first, second = got
        assert abs(first / second - 2.0) < 1e-6, (first, second)       # the coyote's next hit, once in 10 seconds
        assert abs(second - 100.0 * 2.0 * 1.4) < 1e-6, second
        s.combat.strike(number, 100.0, False, (1.0, 0.0, 0.0), 1)      # a shot in the same moment
        assert got[-1] == 100.0


def test_a_pelt_goes_in_and_gives_what_it_should():
    with Game(**ON) as g:
        s = g.server
        hat = make(g, "hat_t4", ["elk_pelt"], ["elk_pelt", "rabbit_pelt"])
        assert s.gear.rec[hat]["m"] == ["elk_pelt", "Hat"] and g.bag().get("elk_pelt") is None and g.bag()["rabbit_pelt"] == 1
        s.equipment.equip(next(n for n, r in s.world.bag.slots.items() if r[0] == hat))
        assert s.equipment.stats()["Weapon_ReloadSpeedMulti"] == 0.2
        g.play(seconds=1.0)
        w = weapons.WEAPONS["pistol_double_action"]
        fast = gear.weapon(s.body_anim, 3, w)
        assert abs(fast.reload[1] - w.reload[1] / 1.2) < 1e-9 and fast.rate == w.rate
        # a pelt that gives a hat nothing is not taken; without the pelt in the backpack nothing is made
        r = crafting.recipes()["hat_t4"]
        assert gear.with_pelt(r, ["rabbit_pelt"]) == r and gear.with_pelt(crafting.recipes()["pants_t4"], ["bear_pelt"]) == crafting.recipes()["pants_t4"]
        pay(g, "coat_t4")
        before = g.bag()
        refused(lambda: s.trade.crafting.start("coat_t4", 1, near=False, picked=["bear_pelt"]), "still need")
        assert g.bag() == before
        # stopped: the pelt is back too
        g.give("bear_pelt")
        s.trade.crafting.start("coat_t4", 1, near=False, picked=["bear_pelt"])
        assert g.bag().get("bear_pelt") is None
        s.trade.crafting.stop()
        g.play(seconds=1.0)
        assert g.bag()["bear_pelt"] == 1
        coat = make(g, "coat_t4", ["bear_pelt"])
        s.equipment.equip(next(n for n, r in s.world.bag.slots.items() if r[0] == coat))
        s.world.health.current = s.world.health.maximum
        assert s.gear.pieces() and s.gameplay.pelts.reduction(s.gear.pieces(), 1.0, False) == 30.0
        g.fine()


def test_a_special_timber():
    with Game(**ON) as g:
        s = g.server
        for keys, n in crafting.recipes()["axe_t4"]["costs"]:
            g.give(keys if isinstance(keys, str) else "timber_special_juniper", n)
        s.trade.crafting.start("axe_t4", 1, near=False, picked=["timber_special_juniper"])
        g.play(seconds=8.0)
        axe = one(g, "axe_t4")
        assert s.gear.rec[axe]["m"] == ["timber_special_juniper", "Tool"]
        assert s.durability.most_of(axe, "axe_t4") == 550 and s.durability.life_of(axe, "axe_t4") == 1100, "READ: twice the maximum, whatever the stat says"
        g.fine()


def test_the_bench_and_its_rows():
    with Game(**ON) as g:
        s = g.server
        bench = g.up("workbench")
        g.give("coat_t4")
        coat = one(g, "coat_t4")
        s.durability.track(coat, "coat_t4")
        s.durability.state[coat]["now"] = 100.0
        g.stand_at(bench), g.tap()
        assert g.rows() == ["Repair your gear >", "Make a piece with a pelt >", "Your gear >"], g.rows()
        from ds.world import shop_pages
        other = lambda window, number: shop_pages.Told(window, number, "Somebody else's page")  # noqa: E731
        shop_pages.also(thing=other)
        g.window.fill(), g.play()
        assert g.rows()[0] == "Make things here >"
        g.click("Make things here")
        assert g.rows() == ["Somebody else's page"]
        shop_pages.THINGS.remove(other)
        g.play(__import__("ds.world.panels", fromlist=["x"]).ESCAPE), g.play(), g.tap()
        g.click("Your gear")
        assert "Hacendado Coat 25%" in g.rows(), g.rows()
        g.fine()


def test_repair_for_materials_and_for_cash():
    with Game(**ON) as g:
        s = g.server
        purse = s.panels.purse
        g.give("coat_t4"), g.give("axe_t4")
        coat, axe = one(g, "coat_t4"), one(g, "axe_t4")
        for e, key in ((coat, "coat_t4"), (axe, "axe_t4")):
            s.durability.track(e, key)
            s.durability.state[e]["now"] = s.durability.most(key) / 2
        purse.amounts[CASH] = 0.0
        g.stand_at(g.keeper), g.tap(), g.click("Repair your gear")
        assert len(g.rows()) == 4 and "Repair all of it" in g.rows(), g.rows()
        g.click("Repair all of it")
        assert g.heading() and s.durability.left(coat) == 200, "no money, nothing mended"
        purse.amounts[CASH] = 500.0
        g.click("Hacendado Coat")
        assert s.durability.left(coat) == 400 and purse.amounts[CASH] == 410.0, purse.amounts     # half of 180
        assert not any(r.startswith("Hacendado Coat") for r in g.rows())
        s.durability.state[coat]["now"] = 0.0
        g.window.fill()
        g.play()
        assert g.rows()[0] == "Hacendado Coat broken", g.rows()
        g.click("Repair all of it")
        assert s.durability.left(coat) == 400 and s.durability.left(axe) == 275 and purse.amounts[CASH] == 155.0, purse.amounts
        assert g.rows()[0] == "Nothing you have needs a repair"
        g.play(__import__("ds.world.panels", fromlist=["x"]).ESCAPE), g.play()
        # materials, at the makeshift bench too; a good thing asks for more
        s.gear.put(coat, "coat_t4", {"q": 2, "w": [200.0, 800.0]})
        assert s.durability.repair_cost(coat)["materials"] == {"leather_t4": 15}
        bench = g.up("workbench_cabin")
        g.stand_at(bench), g.tap()
        assert "Repair your gear >" in g.rows(), g.rows()
        g.click("Repair your gear"), g.click("Rare Hacendado Coat")
        assert s.durability.left(coat) == 200 and g.heading()
        g.give("leather_t4", 16)
        g.click("Rare Hacendado Coat")
        assert s.durability.left(coat) == 400 and g.bag()["leather_t4"] == 1, g.bag()
        g.fine()


def test_it_goes_with_the_thing():
    """Into a storage box and out, sold and bought back, laid down and picked up: the same thing, once."""
    from ds.world import storage
    with Game(**ON) as g:
        s = g.server
        g.give("coat_t4"), g.give("coat_t4")
        coat = one(g, "coat_t4")
        rec = {"q": 2, "m": ["bear_pelt", "Coat"], "w": [150.0, 300.0]}
        s.gear.put(coat, "coat_t4", rec)

        def specials():
            return [s.gear.record(r[0], r[1]) for r in s.world.bag.slots.values() if r[1] == "coat_t4" and s.gear.record(r[0], r[1])]
        assert specials() == [rec]
        box = g.up(next(iter(storage.BOXES)))
        for out in ("page", "command"):
            s.trade.storage.put(box, "coat_t4 all")
            kept = s.trade.storage.box(box)
            assert kept.gear == [["coat_t4", rec]] and specials() == []
            again = storage.Box(kept.key)
            again.load(__import__("json").loads(__import__("json").dumps(kept.dump())))
            assert again.gear == kept.gear and again.slots == kept.slots
            if out == "page":
                g.stand_at(box), g.tap(), g.click("2 Hacendado Coat")
                g.play(__import__("ds.world.panels", fromlist=["x"]).ESCAPE)
            else:
                s.trade.storage.take_out(box, "all")
            g.play(seconds=1.0)
            assert specials() == [rec] and g.bag()["coat_t4"] == 2 and not kept.gear, (out, specials(), kept.gear)
        g.stand_at(g.keeper)
        coins = CURRENCY["coins"]
        before = s.panels.purse.amounts.get(coins, 0.0)
        s.trade.shops.sell("coat_t4", 2)
        each = __import__("ds.world.trade", fromlist=["x"]).data()["prices"]["coat_t4"]["sell"]
        assert abs(s.panels.purse.amounts[coins] - before - round(each * (1 + 2.2 * (0.3 + 0.7 * 450 / 1200)), 2)) < 1e-6      # a new one, and a worn rare one
        saved = s.trade.shops.dump_sold()
        s.trade.shops.load_sold(saved)
        s.trade.shops.buyback()
        g.play(seconds=1.0)
        assert specials() == [rec] and g.bag()["coat_t4"] == 2
        slot = next(n for n, r in s.world.bag.slots.items() if s.gear.record(r[0], r[1]))
        before = set(s.loot.boxes)
        s.item_moves.drop(s.world.bag, slot)
        sack, = set(s.loot.boxes) - before
        assert s.loot.boxes[sack].extras["coat_t4"]["gear"] == [rec] and specials() == []
        from ds.world import loot
        first = len(s.giver.waiting)
        loot.give_with(s.world, s.giver, "coat_t4", 1, s.loot.boxes[sack].extras["coat_t4"])
        assert len(s.giver.waiting) == first + 1
        loot.give_with(s.world, s.giver, "coat_t4", 1, s.loot.boxes[sack].extras["coat_t4"])       # the record is given once
        g.play(seconds=1.0)
        assert specials() == [rec]
        g.fine()


def test_no_room_for_it():
    """What is made or bought back with a full backpack lies in a sack, and is there what it was."""
    with Game(**ON) as g:
        s = g.server
        pay(g, "coat_t4_rare")
        g.give("hat_t4")
        hat = one(g, "hat_t4")
        s.gear.put(hat, "hat_t4", {"q": 3})
        g.stand_at(g.keeper)
        s.trade.shops.sell("hat_t4", 1)
        s.trade.crafting.start("coat_t4_rare", 1, near=False)
        while True:
            try:
                s.giver.give("axe_t1", 1)
            except ValueError:
                break
        before = set(s.loot.boxes)
        s.trade.shops.buyback()
        g.play(seconds=20.0)
        got = {key: more["gear"] for n in set(s.loot.boxes) - before for key, more in s.loot.boxes[n].extras.items()}
        assert got == {"hat_t4": [{"q": 3}], "coat_t4": [{"q": 2}]}, got


def test_loot_rolls_a_quality():
    from ds.world import loot
    with Game(**ON) as g:
        s = g.server
        loot.give_with(s.world, s.giver, "rifle_repeater", 1, {"quality": "Rare", "worn": 0.5})
        loot.give_with(s.world, s.giver, "axe_t1", 1, {"quality": "Rare"})
        g.play(seconds=1.0)
        gun = one(g, "rifle_repeater")
        assert s.gear.quality(gun) == 2 and s.gear.quality(one(g, "axe_t1")) == 0
        assert s.durability.most_of(gun, "rifle_repeater") == 175 and 86 <= s.durability.left(gun) <= 89
        g.fine()


def test_a_saddle_and_its_lining():
    with Game(**ON) as g:
        s = g.server
        stable, key = s.stable, "horse_equipment_saddle_tier4"
        from ds.world.horses import BOND_MAX, Animal
        here = s.world.player.position
        stable.animal = Animal(1, "horse", "Molly", tuple(here), 0.0, 100.0, 100.0, [], 8, BOND_MAX)
        stable._in_reach = lambda *_a: True
        saddle = make(g, "saddle_t4_uncommon", ["bison_pelt"], ["bison_pelt"])
        rec = s.gear.record(saddle, key)
        assert rec == {"q": 1, "m": ["bison_pelt", "Saddle"]}, rec
        assert "wears the" in stable.wear(key)
        plain = s.durability.items[key]["stats"]["DamageReduction"]
        assert stable.gear_stat("DamageReduction") == plain + 6 and stable.gear_stat("HorseTrait_DamageToHorseFromTramplingMulti") == -0.5
        stable.animal = Animal.load(__import__("json").loads(__import__("json").dumps(stable.animal.dump())))
        assert stable.gear_stat("HorseTrait_DamageToHorseFromTramplingMulti") == -0.5
        stable._wear_down("saddle", 100.0)
        assert "is off" in stable.strip("saddle")
        g.play(seconds=1.0)
        again = one(g, key)
        assert s.gear.quality(again) == 1 and s.durability.left(again) == 300 and s.gear.rec[again]["m"][0] == "bison_pelt"
        stable.wear(key)
        assert stable.animal.gear["saddle"]["now"] == 300
        assert stable.gear_stat("HorseTrait_DamageToHorseFromTramplingMulti") == -0.5
        g.fine()


def test_the_hud_says_when_it_wears_out():
    from ds.world import red_message
    with Game(**ON) as g:
        s, said = g.server, []
        real, red_message.say = red_message.say, lambda text, *a: said.append(text) or True
        try:
            g.give("pistol_double_action")
            gun = one(g, "pistol_double_action")
            s.durability.track(gun, "pistol_double_action")
            s.durability.state[gun]["now"] = 30.0
            for _ in range(30):
                assert s.gameplay._wear("pistol_double_action", "shot")
            assert said == ["Wellington Double Action is almost worn out", "Wellington Double Action is broken: repair it"], said
            assert not s.gameplay._wear("pistol_double_action", "shot") and len(said) == 3
        finally:
            red_message.say = real


def test_saved_and_back():
    """Out of the game and in again, with the thing in the backpack, on the body and in the hand; then a server with the switches
    off, and on again."""
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    more = {**{k: v for k, v in ON.items() if k != "ALTA_SAVE"}, "ALTA_TRADE": "1", "ALTA_EQUIPMENT": "1", "ALTA_PEOPLE": "0",
            "ALTA_WORLD_START": "1", "ALTA_WEAPON_ITEM": "1"}

    def state(one_):
        s = one_.s
        return sorted((where, key, tuple(sorted((k, tuple(v) if isinstance(v, list) else v) for k, v in s.gear.record(e, key).items())))
                      for where, _slot, e, key, _n in s.gear.held() if s.gear.record(e, key))
    with Clock() as clock:
        v = One("gear", clock, **more).join(seconds=3.0)
        s = v.s
        for key in ("coat_t4", "hat_t4", "pistol_double_action", "axe_t4"):
            s.giver.give(key, 1)
        v.play(None, 1.0)
        thing = {r[1]: (n, r[0]) for n, r in s.world.bag.slots.items()}
        s.gear.put(thing["coat_t4"][1], "coat_t4", {"q": 1, "m": ["wolf_pelt", "Coat"], "w": [90.0, 200.0]})
        s.gear.put(thing["hat_t4"][1], "hat_t4", {"q": 3})
        s.gear.put(thing["pistol_double_action"][1], "pistol_double_action", {"q": 3, "w": [200.0, 440.0]})
        s.gear.put(thing["axe_t4"][1], "axe_t4", {"q": 2, "m": ["timber_special_juniper", "Tool"], "w": [600.0, 900.0]})
        s.equipment.equip(thing["coat_t4"][0])
        s.item_moves.use(s.world.bag, thing["pistol_double_action"][0])
        v.play(None, 2.0)
        was = state(v)
        assert {w for w, _k, _r in was} == {"bag", "worn", "hand"} and len(was) == 4, was
        v.leave()
        w = One("gear", clock, **more).join(seconds=3.0)
        assert state(w) == was, (state(w), was)
        w.leave()
        x = One("gear", clock, **{**more, "ALTA_ITEM_QUALITY": "0", "ALTA_PELT_BONUSES": "0", "ALTA_DURABILITY": "0"}).join(seconds=3.0)
        assert x.s.gear is None
        x.leave()
        y = One("gear", clock, **more).join(seconds=3.0)
        assert state(y) == was, (state(y), was)
        y.leave()


def test_an_old_file():
    """A file from before: the wear of the weapon in the hand was kept by its kind."""
    with Game(**ON) as g:
        s = g.server
        s.gear.load(None), s.gear.load({"at": [["bag", 0, "nothing"], 5, ["bag", 99, "coat_t4", {"q": 2}]]})
        assert not s.gear.rec
        slots = s.body_anim.slots
        slot, key = next(iter(slots.items()))
        s.gameplay._wear_load({"at": [["key", None, weapons.item_of(key), 7.0, 9.0]]})
        assert s.durability.left(s.body_anim.entity[slot]) == 7.0 and s.gameplay.entity_of(weapons.item_of(key)) == s.body_anim.entity[slot]


def test_the_pelt_page():
    with Game(**ON) as g:
        s = g.server
        bench = g.up("workbench")
        pay(g, "coat_t3", ["wolf_pelt"])
        g.stand_at(bench), g.tap(), g.click("Make a piece with a pelt")
        name = __import__("ds.world.trade", fromlist=["x"]).name_of("coat_t3")
        for _ in range(8):
            if any(r.startswith(name) for r in g.rows()):
                break
            g.click("More")
        g.click(name)
        assert g.rows()[0].startswith("With ") and "15% less melee damage" in g.rows()[1], g.rows()
        g.click("With ")
        g.play(seconds=12.0)
        assert s.gear.rec[one(g, "coat_t3")]["m"] == ["wolf_pelt", "Coat"] and "wolf_pelt" not in g.bag()
        g.fine()


def test_the_games_own_signs():
    """ALTA_GEAR_SHOW: both scripts can be written, on a thing of the backpack and on the weapon in the hand; without it nothing."""
    from ds.world import gear_show
    from ds.world.producer import decode_ds_data
    for asked in ("0", "1"):
        with Game(**ON, ALTA_GEAR_SHOW=asked) as g:
            s = g.server
            g.give("coat_t4")
            coat = one(g, "coat_t4")
            s.gear.put(coat, "coat_t4", {"q": 2, "w": [100.0, 500.0]})
            data = s.world.bag._entity(coat, "coat_t4", 1).ds_data(1)
            slot, key = next(iter(s.body_anim.slots.items()))
            made = s.body_anim.item_instances(s.body_anim.entity[slot], key, 3)
            print("     bits of a coat:", data.num_bits, [i["script"] for i in made])
            if asked == "0":
                plain = data.num_bits
                assert not {17, 82} & {i["script"] for i in made}
            else:
                assert 0 < data.num_bits - plain < 1000 and 82 in {i["script"] for i in made}
                got = gear_show.with_scripts(coat, "coat_t4", [{"id": 1, "script": 216, "interfaces": 2}])
                assert [(i["id"], i["script"]) for i in got] == [(1, 216), (2, 82), (3, 17)]
                assert got[1]["state"]["var_values"] == {7: 100.0, 10: 500.0, 11: 800.0, 13: 400.0} and got[2]["state"]["var_values"][3].netid == 2616
            assert decode_ds_data
            g.fine()


def test_words():
    from tests.support import with_env
    assert with_env(gear.words, ALTA_ITEM_QUALITY="craft") == {"craft"} and with_env(gear.words, ALTA_ITEM_QUALITY="0") == frozenset()
    assert gear_page._words("x: Weapon_ReloadSpeedMulti +0.2, 15% less melee damage") == "+20% reload speed, 15% less melee damage"
    assert Refused


if __name__ == "__main__":
    run(globals())
