"""The game's own window of an animal for sale (ds/world/horse_window.py, ALTA_HORSE_WINDOW). Offline.
Run: PYTHONPATH=. <python> tests/test_horse_window.py"""
import os
import sys
from dataclasses import replace
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import horse_window as W, horses, panels, producer, script_state, sim, spawns, windows  # noqa: E402
from ds.world.purse import CURRENCY  # noqa: E402
from tests.test_shop_window import BODY, PLAYER, World, part  # noqa: E402
from tests.test_windows import shape  # noqa: E402

CASH = CURRENCY["cash"]
F = 25


class switch:
    def __init__(self, value):
        self.value = value

    def __enter__(self):
        self.before = os.environ.get(W.SWITCH)
        os.environ[W.SWITCH] = self.value
        W._now = None
        W._parts.clear()

    def __exit__(self, *_):
        os.environ.pop(W.SWITCH) if self.before is None else os.environ.__setitem__(W.SWITCH, self.before)
        W._now = None
        W._parts.clear()
        W.forget()
        windows.WINDOWS.pop(W.NAME, None)
        panels.PANEL_ASSET.pop(W.NAME, None)


class Things(World):
    def __init__(self):
        super().__init__()
        self.things, self.next = {}, 9560

    def add_thing(self, spawn):
        self.next += 1
        e = spawns.build_entity(spawn, self.next)
        self.things[self.next] = SimpleNamespace(number=self.next, entity=e, health=None, key=spawn.recipe, place=e.position)
        return self.things[self.next]

    def remove_thing(self, number, slowly=False):
        return self.things.pop(number, None) is not None


def server(kind, cash, offer=None):
    world, purse, lines = Things(), SimpleNamespace(amounts={CASH: cash}), []
    spawn, = spawns.parse_spawns(kind + "+")
    thing = world.add_thing(replace(spawn, location=(300.0, 0.0, 0.0), yaw=90.0, offer=offer))
    stable = horses.Stable(world, lambda: purse, say=lines.append, near_keeper=lambda: False)
    return SimpleNamespace(world=world, panels=panels.HudPanels(), stable=stable, purse=purse, lines=lines, thing=thing)


def body():
    extra = W.body_scripts(BODY)
    out = W.with_copies([(3 + n, int(s), shape(int(s)) or {}) for n, s in enumerate(extra.split(",")) if int(s)])
    return out, {net: number for number, net, _ in out}


def told():
    """The window's parts as they go out now, and the bits of the whole body."""
    instances, numbers = body()
    rows = [(n, net, W.live_state(net, st, PLAYER, numbers) or st) for n, net, st in instances]
    rows = [r for r in rows if r[2].get("var_values") or "shop_row" not in r[2]]
    for _, net, st in rows:
        if net in W.SHAPES:
            assert (script_state.fitting_values(st, net) or {}).keys() == st["var_values"].keys(), net
            assert st["branch_value"].bit_length() <= st["branch_bits"]
    return [r for r in rows if r[1] in W.SHAPES], producer.encode_ds_payload(rows, producer.DS_SYNC_SIMULATED).num_bits


def test_the_numbers_are_the_games():
    own = "/Game/Alta/Gameplay/Vehicles/Horse/DR_HorseOwner.DR_HorseOwner:"
    sale = "/Game/Alta/Gameplay/Vehicles/Horse/DR_Horse_Neutral.DR_Horse_Neutral:"
    assert not W.wrong_shape()
    for path, net in ((sale + "RootScript", W.ROOT), (sale + "RootScript_Proxy0", W.UI), (own + "RootScript_Proxy0", W.SHOP),
                      (own + "RootScript_EachShopStat", W.STAT), (own + "RootScript_EachShopStatShoe", W.STAR),
                      (own + "RootScript_Proxy5", W.TRAIT)):
        assert sim.name_to_netid(path + "_Compiled") == net, path
    nodes, bits, members, block = part("DR_HorseOwner", "RootScript_Proxy0")
    assert (nodes, bits) == (W.SHOP_NODES, 9)
    assert [members[n] for n in ("Stats", "PreventPurchaseReasons", "WidgetHandle", "HorseStatsGroupWidget", "HorseStatsTraitsWidget",
                                 "Horse", "Cost", "procSrc")] == list(range(8))
    for line in ("[3] Widget State", "[5] Named Child", "[6] For Each Index", "[8] Named Child", "[9] For Each Value", "<- 3.BuyClicked"):
        assert line in block, line
    nodes, _, members, block = part("DR_HorseOwner", "RootScript_EachShopStat")
    assert nodes == W.STAT_NODES and "[%d] For Each Index" % W.STAT_EACH in block
    nodes, bits, members, block = part("DR_Horse_Neutral", "RootScript_Proxy0")
    assert bits == 30 and "[16] ProxyImplementInState (no source text)  {bit 14}" in block and "{bit 15}" in block
    assert [members[n] for n in ("VisiblePanels", "PanelsWidget", "PanelWidget", "StatsWidget", "src")] == [0, 1, 2, 3, 4]


def test_off_changes_nothing():
    spawn, = spawns.parse_spawns("horse+")
    with switch("0"):
        assert W.body_scripts(BODY) == BODY
        same = [(1, 2, {})]
        assert W.with_copies(same) is same and W.live_state(W.ROOT, {}, 3, {}) is None
        assert W.feed_input(SimpleNamespace(world=1), (F,), 0.0, False) == (F,)
        e = spawns.build_entity(spawn, 9570)
        assert not hasattr(e, "offer")
        off = e.ds_data(1)
    with switch("1"):
        assert spawns.build_entity(spawn, 9570).ds_data(1) != off
    with switch("0"):
        again = spawns.build_entity(spawn, 9570).ds_data(1)
        assert (again.to_bytes(), again.num_bits) == (off.to_bytes(), off.num_bits)


def test_f_opens_it_and_the_reasons_follow_the_money():
    with switch("1"):
        s = server("mule", 10.0)
        rows, closed = told()
        assert [net for _, net, _ in rows] == [W.ROOT]
        assert W.feed_input(s, (), 0.0, False) == ()                     # nothing pressed
        assert W.feed_input(s, (F, 3), 180.0, False) == (F, 3)           # looks away
        W.feed_input(s, (), 0.0, False)
        assert W.feed_input(s, (F, 3), 0.0, False) == [3] and s.panels.open == W.NAME
        rows, opened = told()
        by = {net: st for _, net, st in rows}
        assert [net for _, net, _ in rows].count(W.STAR) == 20 and W.TRAIT not in by
        assert W.S_REASONS in by[W.SHOP]["var_values"] and by[W.SHOP]["var_values"][W.S_COST] == 50.0
        s.purse.amounts[CASH] = 50.0
        assert W.S_REASONS not in {net: st for _, net, st in told()[0]}[W.SHOP]["var_values"]
        print(f"   closed {closed} bits, open with a mule {opened} (+{opened - closed})")


def test_the_click_buys_that_very_horse():
    with switch("1"):
        offer = W.Offer("horse", dict(speed=3, agility=1, strength=2, health=5), 520.0, "Palomino", ("RoadSpeed", "Wild"))
        s = server("horse", 600.0, offer)
        body()
        window = W.window_of(s)
        assert window.show(s.thing.number)
        rows, opened = told()
        assert [net for _, net, _ in rows].count(W.TRAIT) == 2
        shop = W._parts[W.SHOP]
        assert not W.feed_click(PLAYER, shop, 4, W.BUY) and s.stable.animal is None
        assert W.feed_click(PLAYER, shop, W.S_MAIN, W.BUY)
        a = s.stable.animal
        assert (a.look, a.traits, a.stats, a.place, a.yaw) == ("Palomino", ("RoadSpeed", "Wild"), offer.stats, (300.0, 0.0, 0.0), 90.0)
        assert s.purse.amounts[CASH] == 80.0 and s.panels.open is None
        assert s.thing.number not in s.world.things and s.stable.number in s.world.things      # one stands there, his own
        assert window.for_sale(s.stable.number) is None
        assert s.stable.gear_stats()["HorseTrait_RoadSpeedMulti"] == 0.15
        assert horses.Animal.load(a.dump()) == a
        print(f"   open with a horse of two traits {opened} bits")


def test_no_money_and_a_second_animal():
    with switch("1"):
        s = server("mule", 10.0)
        body()
        window = W.window_of(s)
        window.show(s.thing.number)
        assert "costs" in window.buy() and s.stable.animal is None and s.panels.open == W.NAME
        s.purse.amounts[CASH] = 200.0
        assert "bought" in window.buy()
        other = s.world.add_thing(replace(spawns.parse_spawns("horse+")[0], location=(200.0, 0.0, 0.0)))
        assert window.show(other.number) and window.reasons() == [W.OWNS_ONE]
        assert "already own" in window.buy() and s.purse.amounts[CASH] == 150.0


def test_x_and_walking_away_close_it():
    with switch("1"):
        s = server("mule", 60.0)
        body()
        window = W.window_of(s)
        window.show(s.thing.number)
        assert W.feed_click(PLAYER, W._parts[W.UI], W.U_FRAME, W.X_BUTTON) and s.panels.open is None
        s.world.run(2)
        assert W.TEXT_FIRST not in producer.ANNOUNCED
        window.show(s.thing.number)
        s.world.player = SimpleNamespace(entity_id=PLAYER, position=(2000.0, 0.0, 0.0))
        s.world.run(2)
        assert s.panels.open is None


def test_after_a_new_join_in_the_kept_world():
    with switch("1"):
        s = server("mule", 60.0)
        body()
        W.feed_input(s, (), 0.0, False)
        assert W.window_of(s).show(s.thing.number)
        s.panels = panels.HudPanels()                                    # the same world, the next join's panels
        assert not W._window() and [net for _, net, _ in told()[0]] == [W.ROOT]
        W.feed_input(s, (), 0.0, False)
        assert W.feed_input(s, (F,), 0.0, False) == [] and s.panels.open == W.NAME
        s.world.run(1)                                                   # the watch of the join before leaves its texts alone
        assert producer.ANNOUNCED.get(W.TEXT_FIRST) == W.CONTENT and s.panels.open == W.NAME


def test_the_press_that_opened_a_chest_and_the_fall():
    with switch("1"):
        s = server("mule", 60.0)
        body()
        boxes = [7]
        s.loot = SimpleNamespace(nearest=lambda yaw: boxes[0] if boxes else None)
        W.feed_input(s, (), 0.0, False)
        boxes.clear()                                                    # loot.py opened it with this very press
        assert W.feed_input(s, (F,), 0.0, False) == (F,) and s.panels.open is None
        W.feed_input(s, (), 0.0, False)
        assert W.feed_input(s, (F,), 0.0, False) == [] and s.panels.open == W.NAME
        s.health = SimpleNamespace(down=True)
        assert "not for sale" in W.window_of(s).buy() and s.stable.animal is None
        s.world.run(1)
        assert s.panels.open is None


def test_the_bought_one_stays_where_its_record_is():
    before = os.environ.get("ALTA_ANIMALS")
    os.environ["ALTA_ANIMALS"] = "wander"
    try:
        with switch("1"):
            from ds.world.terrain import land
            x, y = 71154.0, -235004.0                                    # a stall of Topaz Horse Market, its floor at 403
            low = land().at(x, y)
            for kind in ("horse", "mule"):
                for z, want in ((403.0, 403.0), (low + 40.0, low)):
                    one = replace(spawns.parse_spawns(kind + "+")[0], location=(x, y, z), offer=W.Offer(kind, owned=True))
                    e = spawns.build_entity(one, 9571)
                    for frame in (1, 600, 6000):
                        e.bucket_payloads[producer.MOVEMENT_BUCKET](frame)
                        assert e.position[:2] == (x, y) and abs(e.position[2] - want) < 0.01, (kind, frame, e.position)
                    spawns.put(e, (x + 500.0, y, 900.0), None, 6001)     # called, led or ridden to another height
                    e.bucket_payloads[producer.MOVEMENT_BUCKET](6002)
                    assert e.position == (x + 500.0, y, 900.0)
    finally:
        os.environ.pop("ALTA_ANIMALS") if before is None else os.environ.__setitem__("ALTA_ANIMALS", before)


def test_which_places_sell_what():
    from ds.world import townsfolk

    def sold(kind, tier):
        place = SimpleNamespace(kind=kind, tier=tier, at=(0.0, 0.0, 0.0), yaw=0.0, what="outpost", source="read")
        return [p.key for p in townsfolk.posts_of(place) if p.what == "horse"]
    with switch("1"):
        assert sold("Outpost_General", 1) == ["mule"] and sold("Outpost_General", 2) == []
        assert sold("Outpost_Horse", 3) == ["horse"] * 8 + ["mule"]
    with switch("0"):
        assert sold("Outpost_General", 2) == ["horse"] and sold("Outpost_Horse", 3) == ["horse"] * 9


def test_the_horses_are_rolled_as_the_game_does():
    table = W.looks_file()["traits"]
    for n in range(300):
        offer = W.roll("horse", n)
        assert offer == W.roll("horse", n) and offer.look in W.looks_file()["looks"] and offer.price >= 100
        bad = sum(bool(table[t].get("bad")) for t in offer.traits)
        assert bad <= 1 and 1 <= len(offer.traits) - bad <= 2
        groups = [table[t]["one_of"] for t in offer.traits if table[t].get("one_of")]
        assert len(groups) == len(set(groups))
    assert W.roll("mule", 1) == W.Offer("mule", dict.fromkeys(horses.STATS, 1), 50.0)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
