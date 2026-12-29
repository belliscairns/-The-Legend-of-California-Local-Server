"""F at a station (ds/world/station_window.py: ALTA_STATION_WINDOW, ALTA_STATION_PAGE, ALTA_MOD_PAGE), in the whole server with every switch of
run_everything.bat and a stand-in game. Offline: NOT SEEN in the game. Standalone: `python tests/test_station_window.py [part of a name]`."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.world import craft_window, learn_window, learning, producer, red_message, script_state, sim, station_window as S, upgrades, weapon_mods, windows  # noqa: E402
from ds.world.crafting import recipes                                           # noqa: E402
from ds.world.inventory import AssetRef                                         # noqa: E402
from ds.world.shop_window import LEFT_CLICK                                     # noqa: E402
from ds.world.panels import ESCAPE                                              # noqa: E402
from tests.test_crafting import craft_shot                                      # noqa: E402
from tests.test_trade_play import F as S_F                                      # noqa: E402
from tests.test_shop_pages_play import Game                                     # noqa: E402

K = windows.WINDOWS["crafting"].key
OFF = {S.WINDOW: "0", S.PAGE: "0", S.MOD_PAGE: "0"}


class Bench(Game):
    def __init__(self, **more):
        super().__init__(**{**OFF, S.WINDOW: "1", **more})

    def __enter__(self):
        self.body, self.said, self.parts, self.tell, self.known = None, [], S.with_parts, red_message.say, learn_window.with_parts

        def spy(instances, entity):
            self.body = self.parts(instances, entity)
            return self.body
        S.with_parts = spy
        red_message.say = lambda text, seconds=3.0: self.said.append(text) or True
        return super().__enter__()

    def __exit__(self, *a):
        S.with_parts, red_message.say = self.parts, self.tell
        super().__exit__(*a)

    def know_all(self):
        learning.now().open.add("")

    def f(self, number):
        self.stand_at(number), self.tap()

    def manager(self):
        (row,) = [row for row in self.body if row[1] == S.MANAGER]
        return row

    def clean(self):
        s = self.server
        bad = [x for x in self.faults.lines if "[PARTY] no frame" not in x]
        assert not s.world_errors and not s.errors and not bad, (s.world_errors, s.errors, bad)

    def craft(self, recipe, amount=1.0):
        s = self.server
        self.shot += 1
        s._on_one_shots([dict(craft_shot(recipes()[recipe]["id"], amount), Frame={"Value": s.input_seen}, Id=self.shot)])
        self.play(seconds=0.3)


def ids(value):
    return [a.netid for a in value.items]


def wire(row):
    """The bits this script takes in a message, as they go out."""
    p = producer.encode_ds_payload([row], 2)
    return p.num_bits, p.to_bytes()


def ids_of(value):
    return [e.entity_id for e in value.items]


def test_the_numbers_are_the_games():
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    for station in S.CONFIGS:
        assert S.config_fits(station), station
    base = "/Game/Alta/Gameplay/Core/Components/Crafting/STUI_TCraftingType_{0}.STUI_TCraftingType_{0}"
    names = {1876: "HandCraft", 5316: "Workbench_Any", 5459: "Workbench_Standard", 1011: "Cooking_Campfire", 1733: "Cooking", 1650: "Smelt",
             2873: "Fire", 4631: "Saw", 2974: "Crush", 2577: "Tanning"}
    for number, name in names.items():
        assert sim.name_to_netid(base.format(name)) == number, name
    assert {n for _, kinds in S.CONFIGS.values() for n in kinds} <= set(names)
    stations = {b for r in recipes().values() for b in r["by"]} - {"hand"}
    assert {b for b in stations if not b.startswith("automation")} == set(S.CONFIGS) | set(S.NO_NUMBER)
    shape = script_state.state_for(sim.ADIC_RECORDS[S.MANAGER], 2)
    assert shape["var_members"] == S.MEMBERS
    print("configs and kinds are the ones of the game's dictionary: OK")


def test_a_workbench():
    with Bench() as g:
        s = g.server
        g.play(K), g.play(), g.play(K), g.play()  # the hand's window once: what it is made of
        assert s.panels.shown == []
        g.play(seconds=1.0)
        hand = g.manager()
        bench = g.up("workbench")
        g.give("timber_base", 40), g.give("stone", 20)
        room, version = s.world.room_bits, s.panels.version
        assert wire(g.manager()) == wire(hand), "at rest"
        g.stand_at(bench)
        g.play(S_F, seconds=0.13)
        assert s.panels.open is None and S._now.number == bench, "first the copy, then the window"
        copy = g.manager()
        assert copy[0] in S.INSTANCES and s.panels.version > version
        g.play(seconds=0.6)
        assert s.panels.shown == ["crafting"], (s.panels.shown, g.faults.lines)
        at, _, state = g.manager()
        assert at == copy[0] and [row[1] for row in g.body].count(S.MANAGER) == 1 and hand[0] not in [r[0] for r in g.body]
        assert [r[0] for r in g.body] == sorted({r[0] for r in g.body}), "every number once, in order"
        values = state["var_values"]
        assert state["creation"] == [(672, (7550, 1), {0: AssetRef(3462)})] and values[16] == AssetRef(3462)
        assert ids(values[8]) == [1876, 5316, 5459] and [values[v].numbers for v in (12, 13, 14)] == [(3, at, 45, 0), (3, at, 32, 0), (3, at, 44, 0)]
        assert set(values) == set(hand[2]["var_values"]) and ids_of(values[9]) == ids_of(hand[2]["var_values"][9]), "nothing the hand's has not; the slot stays"
        assert script_state.fitting_values(state, S.MANAGER).keys() == values.keys()
        shown = ids(values[11])
        assert 3482 in shown and len(shown) == len(set(shown))
        assert all("workbench" in r["by"] and learning.now().known(k) for k, r in recipes().items() if r.get("id") in shown)
        assert room - s.world.room_bits >= S._now.booked >= 0
        print("   recipes of a new character:", len(shown), "bits more:", S._now.booked)
        g.craft("axe_t1", 2.0)
        assert s.trade.crafting.job.left == 2 and s.panels.shown == ["crafting"]
        g.play(seconds=7.0)
        assert g.bag().get("axe_t1", 0) >= 2
        assert not g.faults.lines or not [x for x in g.faults.lines if "STATION" in x]
        g.play(ESCAPE), g.play(seconds=0.3)
        assert not s.panels.shown and g.manager()[0] == at, "the copy stays a moment longer"
        g.play(seconds=1.5)
        assert wire(g.manager()) == wire(hand) and S._now.number is None
        g.play(K, seconds=0.2), g.play(seconds=0.2)
        assert s.panels.shown == ["crafting"] and ids(g.manager()[2]["var_values"][11]) == list(windows.HAND_RECIPES)
        g.play(K), g.play()
        g.f(bench)
        assert s.panels.shown == ["crafting"] and g.manager()[0] != at, "a new copy, a new number"
        g.clean()
    print("a workbench: the copy, the window, two axes, Escape, and the hand's window again: OK")


def test_every_station_and_all_recipes():
    from ds.world.trade import data
    with Bench() as g:
        s = g.server
        g.know_all()
        seen = {}
        for key, station in (("workbench", "workbench"), ("workbench_cabin", "makeshift_workbench"), ("processing_station_kitchen_stove", "stove"),
                             ("processing_station_industrial_furnace", "furnace"), ("processing_station_kiln", "kiln"),
                             ("processing_station_saw_mill", "sawmill"), ("processing_station_stamp_mill", "stamp_mill"),
                             ("processing_station_tanning_rack_large", "tanning_rack"), ("weapon_mod_bench", "weapon_mod_bench"),
                             ("processing_station_campfire", "campfire")):
            assert data()["placed"][key]["station"] == station
            number = g.up(key)
            began = time.perf_counter()
            g.stand_at(number), g.tap()
            assert s.panels.shown == ["crafting"], (key, g.faults.lines)
            state = g.manager()[2]
            assert state["creation"][0][2][0].netid == S.CONFIGS[station][0]
            want = {r["id"] for r in recipes().values() if station in r["by"] and "id" in r}
            listed = ids(state["var_values"][11])
            seen[station] = (len(listed), len(want), S._now.booked, round(time.perf_counter() - began, 2))
            assert set(listed) <= want and len(listed) >= min(5, len(want)), seen
            unlocked = next(r for r in g.body if r[1] == learn_window.RECIPES)[2]["var_values"]
            must = {r["id"] for r in recipes().values() if r.get("id") in listed and r.get("learned")}
            assert not must or must == {n for n in learn_window._now.learned()} and 0 in unlocked, "what must be learned is told as learned"
            g.play(ESCAPE), g.play(seconds=1.6)
            assert S._now.number is None, station
            s.trade.placing.take(number), g.play(seconds=0.3)
        print("   (shown, of all, bits more, seconds):", seen)
        g.clean()
    print("every kind of station with a config opens with its own: OK")


def test_f_again_is_the_upgrades_and_back():
    with Bench() as g:
        s = g.server
        rack = g.up("processing_station_tanning_rack_large")
        g.f(rack)
        assert s.panels.shown == ["crafting"] and "F again: upgrades" in g.said, (g.said, g.faults.lines)
        number = S._now.instance
        g.play(seconds=0.6), g.tap()
        assert s.panels.shown == ["shop"] and "< What it makes" in g.rows(), g.rows()
        for keys, n in upgrades.data()["processing_station_tanning_rack_large"][0]["costs"]:
            left = n
            while left > 0:
                s.giver.give(keys if isinstance(keys, str) else keys[0], float(min(left, 20)))
                left -= 20
                g.play(seconds=0.5)
        g.play(seconds=1.5)
        g.window.fill()
        g.click(g.rows()[0])
        assert upgrades.of(s.trade).level(rack) == 1, (g.rows(), g.heading())
        g.play(seconds=2.0)
        assert S._now.number is None and s.panels.shown == ["shop"]
        g.click("< What it makes")
        assert s.panels.shown == ["crafting"] and S._now.instance != number and S._now.number == rack
        g.play(ESCAPE), g.play(seconds=1.5)
        bench = g.up("workbench")
        g.f(bench)
        g.play(seconds=0.6), g.tap()
        assert s.panels.shown == ["crafting"], "a workbench has a search box and no upgrades: an F there may be a letter"
        g.clean()
    print("F again: the upgrades, one bought, and back: OK")


def test_walking_away_taking_down_and_the_x():
    with Bench() as g:
        s = g.server
        bench = g.up("workbench")
        room = None
        for how in ("walk", "gone", "x", "early"):
            g.stand_at(bench)
            g.play(seconds=1.0)
            if how == "early":                           # away before it opens
                g.play(S_F, seconds=0.13)
                x, y, z = s.world.player.position
                s.world.player.position = (x - 3000, y, z)
                g.play(seconds=0.1)
                s.world.player.position = (x - 3000, y, z)
                g.play(seconds=1.0)
                assert S._now.number is None and not s.panels.shown
                continue
            g.tap()
            assert s.panels.shown == ["crafting"], how
            if how == "walk":
                x, y, z = s.world.player.position
                s.world.player.position = (x - 3000, y, z)
            elif how == "gone":
                s.trade.placing.take(bench)
            else:
                part = s.panels._part(windows.WINDOWS["crafting"].exit, "crafting")
                assert s.panels.feed_exit(*part)
            g.play(seconds=2.0)
            assert not s.panels.shown and S._now.number is None and not S._now.booked, how
            if how == "gone":
                bench = g.up("workbench")
        g.clean()
    print("walking away, taken down, the X: closed and tidy: OK")


def test_k_while_it_is_on_its_way():
    """The key K in the moment between the station's copy and its window: 356 is never exchanged while the window that hangs on it is open."""
    with Bench() as g:
        s = g.server
        bench = g.up("workbench")
        for away in (False, True):
            g.stand_at(bench), g.play(seconds=1.0)
            g.play(S_F, seconds=0.13)
            at = g.manager()[0]
            assert at in S.INSTANCES and not s.panels.shown
            g.play(K, seconds=0.1)
            assert s.panels.shown == ["crafting"]
            if away:
                x, y, z = s.world.player.position
                s.world.player.position = (x - 3000, y, z)
            for _ in range(8):
                g.play(seconds=0.1)
                if s.panels.shown:
                    assert g.manager()[0] == at, "the copy went while its window was open"
            assert (s.panels.shown == []) is away
            g.play(ESCAPE) if not away else None
            g.play(seconds=2.0)
            assert S._now.number is None and not s.panels.shown and g.manager()[0] not in S.INSTANCES
        g.clean()
    print("K while it is on its way: the copy stays until the window is shut: OK")


def test_no_room_and_the_page():
    for page, opens in (("1", "shop"), ("0", None)):
        with Bench(**{S.PAGE: page}) as g:
            s = g.server
            g.know_all()
            bench = g.up("workbench")
            g.give("timber_base", 40), g.give("stone", 20)
            real = S.StationWindow._room
            S.StationWindow._room = lambda self: -1
            try:
                g.f(bench)
                assert s.panels.open == opens and S._now.number is None and g.manager()[0] not in S.INSTANCES, (page, s.panels.shown)
                if page == "0":
                    continue
                rows = g.rows()
                assert rows[0] == "You have what these take:" and "Crude Axe" in rows, rows
                g.click("Crude Axe", LEFT_CLICK)
                assert any(r.startswith("- 5 ") and r.endswith("(you have it)") for r in g.rows()), g.rows()
                g.click("Crude Axe")
                assert s.trade.crafting.job.recipe == "axe_t1" and g.rows()[0] == "Stop making Crude Axe", g.rows()
                g.click("Stop making")
                assert s.trade.crafting.job is None and g.bag()["timber_base"] == 40
                g.click("More >")
                assert s.panels.shown == ["shop"]
                S.StationWindow._room = lambda self: 9000                  # room for a part of them
                g.play(ESCAPE), g.play()
                g.tap()
                assert s.panels.shown == ["crafting"] and 5 <= len(S._now.listed) < 180 and S._now.booked <= 9000
                assert "Not every recipe fits in the list here" in g.said
                assert recipes()["axe_t1"]["id"] in S._now.listed[:20], "what can be made now is among the first"
            finally:
                S.StationWindow._room = real
            assert not s.world_errors and not s.errors
    with Bench(**{S.WINDOW: "0", S.PAGE: "1"}) as g:     # a kind without a number, and the page alone
        for key in ("processing_station_blast_furnace", "processing_station_saw_mill"):
            g.know_all()
            number = g.up(key)
            g.f(number)
            assert g.server.panels.shown == ["shop"] and len(g.rows()) >= 2, g.rows()
            g.play(ESCAPE), g.play(seconds=0.5)
        g.clean()
    print("no room: fewer recipes, or the list window, or as before: OK")


def test_a_campfire_still_cooks():
    with Bench() as g:
        s = g.server
        fire = g.up("processing_station_campfire")
        g.f(fire)
        assert s.panels.shown == ["crafting"], "nothing to cook: the window shows what it could make"
        g.play(ESCAPE), g.play(seconds=1.5)
        meat = next(k for k, r in recipes().items() if "campfire" in r["by"] and len(r["costs"]) == 1)
        keys, n = recipes()[meat]["costs"][0]
        g.give(keys if isinstance(keys, str) else keys[0], n * 2)
        g.f(fire)
        assert s.trade.crafting.job is not None and not s.panels.shown, "one thing to cook: F cooks it, as before"
        S.also(mine := lambda trade, number: number == fire)
        try:
            s.trade.crafting.stop()
            g.bare()
            assert not S.at_thing(s.trade, fire), "the stations' own rules may take F"
        finally:
            S._mine.remove(mine)
    print("a campfire with one thing to cook cooks at once: OK")


def test_weapon_mod_table():
    with Bench(**{S.MOD_PAGE: "1"}) as g:
        s = g.server
        g.know_all()
        table = g.up("weapon_mod_bench")
        anim, mods = s.body_anim, weapon_mods._active
        slot, gun = next((n, k) for n, k in anim.slots.items() if k in weapon_mods.FITS)
        anim.slot = anim.wanted = slot
        mod = next(m for m in weapon_mods.mods() if not weapon_mods.why_not(gun, [], m))
        g.give(mod)
        g.f(table)
        rows = g.rows()
        assert s.panels.shown == ["shop"] and rows[0].endswith("0 of 1 mods") and "Make weapon mods >" in rows, rows
        name = weapon_mods._name(mod)
        g.click(name)
        assert "Yes, put it in" in g.rows() and g.bag().get(mod) == 1, "it asks first"
        g.click("No")
        g.play(seconds=0.6), g.click(name), g.click("Yes, put it in")
        assert mods.on[mods.in_hand()[2]] == [mod] and mod not in g.bag() and f"- {name}" in g.rows(), g.rows()
        g.click("Make weapon mods")
        assert s.panels.shown == ["crafting"] and g.manager()[2]["creation"][0][2][0].netid == 3893
        g.clean()
    print("the Weapon Modification Table: a mod put in, and the window for making them: OK")


def test_a_leave_with_the_window_open_and_what_is_saved():
    from tests.test_rejoin import Clock
    from tests.test_world_start import KEPT, One
    need = {"ALTA_TRADE": "1", "ALTA_WINDOWS": "1", "ALTA_CRAFT_INSIDE": "menu", "ALTA_CRAFT_BUTTON": "slot", "ALTA_LEARN": "1",
            "ALTA_LEARN_WINDOW": "known", "ALTA_SAVE_WORLD": "1", "ALTA_WINDOW_PAGES": "1", "ALTA_SHOP_WINDOW": "sell", S.WINDOW: "1"}
    for name, more in (("station_window_new", {}), ("station_window_kept", KEPT)):
        with Clock() as clock:
            v = One(name, clock, **{**need, **more})
            v.join(seconds=3.0)
            v.s.trade.placing.land = None
            v.s.giver.give("workbench", 1.0)
            v.play(seconds=1.0)
            assert "is up" in v.s._command("/place workbench"), v.s.panels.chat and list(v.s.panels.chat.lines)
            v.play(seconds=1.0)
            for wait in (0.1, 1.5):
                (number,) = [n for n, k in v.s.trade.placing.up.items() if k == "workbench"]
                x, y, z = v.world.things[number].place
                assert v.world.move_player((x - 150, y, z))
                v.play((x - 150, y, z), seconds=1.0)
                assert S.at_thing(v.s.trade, number), S._now and S._now.why_not()
                v.play(seconds=wait)
                assert (v.s.panels.shown == ["crafting"]) is (wait > 1)
                v.leave()
                v.join(place=False, seconds=3.0)
                assert not v.s.panels.shown and S._now.number is None and S._now.trade is v.s.trade
                assert learn_window._now.learned() is not None and S.asked() == windows.HAND_RECIPES
            assert v.s.world_errors == 0
            v.leave()
    print("left while it is on its way and while it is open, and joined again: OK")


def test_off():
    """Without the switches F does what it did, and the list of the body's scripts is the very same one."""
    with Bench(**{S.WINDOW: "0"}) as g:
        s = g.server
        assert S._now is None and S.asked() is windows.HAND_RECIPES
        rows = [(1, S.MANAGER, {})]
        assert g.parts(rows, 3) is rows
        rack = g.up("processing_station_tanning_rack_large")
        g.f(rack)
        assert s.panels.shown == ["shop"] and "< What it makes" not in g.rows()
        g.play(ESCAPE), g.play()
        before = list(producer.ANNOUNCED)
        bench = g.up("workbench")
        g.f(bench)
        assert not s.panels.shown and producer.ANNOUNCED.keys() <= set(before) | set(producer.ANNOUNCED)
        assert not [r for r in g.body if r[0] in S.INSTANCES]
        g.clean()
    with Bench(ALTA_CRAFT_BUTTON="0", ALTA_CRAFT_BAR="0") as g:              # a part it needs is off: F as before, and the log says why
        assert "slot" in S._now.why_not()
        g.f(g.up("workbench"))
        assert not g.server.panels.shown
    print("off: as before: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (len(sys.argv) < 2 or any(a in name for a in sys.argv[1:])):
            test()
