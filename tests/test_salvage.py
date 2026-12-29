"""The salvage and the research station (ds/world/salvage.py, research.py). Offline.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_salvage.py"""
import json
import logging
import math
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import durability, inventory as inv, learning, research as R, salvage as S, shop_pages, shop_window as W, trade as T  # noqa: E402
from ds.world.progress_save import ProgressKeeper  # noqa: E402
from tests.test_commands import at_work, step  # noqa: E402
from tests.test_crafting import bag, refused, shop_game  # noqa: E402
from tests.test_upgrades import env  # noqa: E402

SALVAGE, RESEARCH = "salvage_station", "research_station"
ON = dict(ALTA_SALVAGE="1", ALTA_RESEARCH="1")


def standing(*items, key=SALVAGE, **more):
    """-> (server, commands, trade, the bench, the station's number)"""
    ds, c, t = shop_game(((key, 1), *items))
    for k, v in more.items():
        setattr(ds, k, v)
    S.joined(ds), R.joined(ds)
    part = S.of(t) if key == SALVAGE else R.of(t)
    number = put_up(t, key)
    return ds, c, t, part, number


def put_up(t, key):
    said = t.placing.put_up(key)
    assert "is up" in said, said
    return next(n for n, k in t.placing.up.items() if k == key)


def everything(ds, part):
    out = bag(ds)
    for entity, key, n in getattr(ds.giver, "waiting", ()):
        out[key] = out.get(key, 0) + n
    for m in part.machines.values():
        for rows in ([(p.key, p.count) for p in m.inputs.values()], m.out.items().items(), m.over.items()):
            for key, n in rows:
                out[key] = out.get(key, 0) + n
    return out


def test_the_data():
    d = S.data()
    assert sum("salvage" in r for r in d["items"].values()) > 150 and sum("research" in r for r in d["items"].values()) > 100
    for key, row in d["items"].items():
        assert all(k in inv.ITEMS and n > 0 for k, n in row.get("salvage", ())), key
        if "research" in row:
            scroll = row["research"]["scroll"]
            assert scroll in inv.ITEMS and learning.teacher(scroll)[0] and row["research"]["table"] in d["tables"], key
    assert not {"timber_base", "arrows_tier1", "food_charred_meat", "bandage"} & set(d["items"])
    assert "salvage" in d["items"]["axe_t2"] and "research" not in d["items"]["boots_t0"]


def test_the_arithmetic():
    """The game's own test of it (DR_Component_Salvager's automation): never under 10 %, never over what it took."""
    costs = dict(S.data()["items"]["axe_t2"]["salvage"])
    whole, worn = dict(S.shares("axe_t2", 1, 1.0, 10, 75)), dict(S.shares("axe_t2", 1, 0.0, 10, 75))
    assert all(abs(whole[k] - 0.75 * n) < 1e-9 and abs(worn[k] - 0.1 * n) < 1e-9 for k, n in costs.items())
    never, always = SimpleNamespace(random=lambda: 0.999999), SimpleNamespace(random=lambda: 0.0)
    assert S.rolled(whole.items(), never) == {"iron_bar": 6, "timber_base": 18, "component_tool_common_t2_t3": 7}
    assert S.rolled(whole.items(), always)["component_tool_rare_t2"] == 1 and S.rolled([("stone", 0.0)], always) == {}
    keeper = durability.Durability()
    most = keeper.most("axe_t2")
    assert most > 0 and S.condition_of(keeper, "axe_t2", most, 2 * most) == 1.0 == S.condition_of(keeper, "axe_t2", None, None)
    assert abs(S.condition_of(keeper, "axe_t2", 0, most) - 1 / 3) < 0.01 and S.condition_of(None, "axe_t2", 1, 1) == 1.0


def test_off():
    with at_work():
        ds, c, t = shop_game((("stone", 1),))
        use = t.placing.use
        assert S.joined(ds) is None and R.joined(ds) is None and t.placing.use == use
        assert "ALTA_SALVAGE" in c.answer("/salvage") and "ALTA_RESEARCH" in c.answer("/research")


def test_ten_seconds_and_the_parts():
    with at_work(), env(**ON):
        ds, c, t, part, number = standing(("axe_t2", 1), ("stone", 5))
        assert S.joined(ds) is part, "asked twice: the same one"
        assert "nothing" in c.answer("/salvage") and "put something in" in c.answer("/salvage start").lower()
        assert "Not done" in c.answer("/salvage put stone") or "carry" in c.answer("/salvage put stone")
        assert "is in the" in c.answer("/salvage put axe") and "axe_t2" not in bag(ds)
        step(ds.world, 12)
        assert part.machine(number).inputs, "it does not begin by itself"
        assert "10 s" in c.answer("/salvage start")
        step(ds.world, 8)
        assert not part.machine(number).out.slots
        assert "stop first" in c.answer("/salvage back axe")
        refused(lambda: t.placing.take(number), "take everything out")
        step(ds.world, 4)
        machine = part.machine(number)
        assert not machine.inputs and not machine.running and machine.out.items()["iron_bar"] == 6
        got = machine.out.items()
        assert c.answer("/salvage take").startswith("Taken"), c.answer("/salvage take")
        step(ds.world, 1)
        assert machine.empty() and all(bag(ds)[k] == n for k, n in got.items())
        assert "is down" in t.placing.take(number) and not part.machines


def test_stop_and_back_keep_the_thing():
    keeper = durability.Durability()
    with at_work(), env(**ON):
        ds, c, t, part, number = standing(("axe_t2", 1), durability=keeper)
        entity = next(e for e, k, _ in t.bag.slots.values() if k == "axe_t2")
        keeper._put(entity, "axe_t2", 7.0, 3.0)
        c.answer("/salvage put axe"), c.answer("/salvage start")
        assert entity not in keeper.state
        step(ds.world, 6)
        assert "Stopped" in c.answer("/salvage stop") and part.machine(number).done == 0
        step(ds.world, 20)
        assert "back in your backpack" in c.answer("/salvage back axe")
        step(ds.world, 1)
        entity = next(e for e, k, _ in t.bag.slots.values() if k == "axe_t2")
        assert (keeper.state[entity]["now"], keeper.state[entity]["life"]) == (7.0, 3.0), "with the wear it had"
        c.answer("/salvage put axe"), c.answer("/salvage start"), step(ds.world, 12)
        assert part.machine(number).out.items().get("iron_bar", 0) < 3, "a worn one gives less"


def test_a_full_bag():
    with at_work(), env(**ON):
        ds, c, t, part, number = standing(("axe_t2", 1))
        c.answer("/salvage put axe"), c.answer("/salvage start"), step(ds.world, 12)
        there = dict(part.machine(number).out.items())
        for _ in range(60):
            try:
                ds.giver.give("axe_t1", 1)
            except ValueError:
                break
        step(ds.world, 1)
        before = everything(ds, part)
        assert "full" in c.answer("/salvage take"), "the reason is said"
        assert part.machine(number).out.items() == there and everything(ds, part) == before
        slot = next(s for s, row in t.bag.slots.items() if row[1] == "axe_t1")
        del t.bag.slots[slot]
        said = c.answer("/salvage take")
        step(ds.world, 1)
        after = everything(ds, part)
        assert "no room" in said and {k: n for k, n in after.items() if k in there} == there, (said, after)
        assert sum(bag(ds).get(k, 0) for k in there) > 0


def test_a_fault_midway():
    with at_work(), env(**ON):
        ds, c, t, part, number = standing(("axe_t2", 1))
        c.answer("/salvage put axe"), c.answer("/salvage start")
        results = part.results
        for broken in (lambda piece: 1 / 0, lambda piece: {"no_such_thing": 1.0}):
            part.results = broken
            part.machine(number).running = True
            logging.disable(logging.CRITICAL)
            step(ds.world, 12)
            logging.disable(logging.NOTSET)
            machine = part.machine(number)
            assert [p.key for p in machine.inputs.values()] == ["axe_t2"] and not machine.out.slots and not machine.running
        part.results = results
        c.answer("/salvage start"), step(ds.world, 12)
        assert not machine.inputs and machine.out.items()["iron_bar"] == 6
        give = ds.giver.give                             # the backpack fails after the first kind
        calls = []

        def once(key, count):
            calls.append(key)
            if len(calls) > 1:
                raise RuntimeError("broken")
            return give(key, count)
        before = everything(ds, part)
        ds.giver.give = once
        c.answer("/salvage take")
        ds.giver.give = give
        assert everything(ds, part) == before


def test_a_full_output():
    with at_work(), env(**ON):
        ds, c, t, part, number = standing(("axe_t2", 1), ("pickaxe_t2", 1))
        machine = part.machine(number)
        machine.out.slots = {s: ["axe_t1", 1.0] for s in range(17)}
        c.answer("/salvage put axe"), c.answer("/salvage put pickaxe"), c.answer("/salvage start"), step(ds.world, 40)
        assert len(machine.inputs) == 1 and machine.over and not machine.running, "nothing new before the rest is in"
        assert "output is full" in c.answer("/salvage start")
        saved = json.loads(json.dumps(part.dump()))
        again = S.Machine.load(SALVAGE, next(iter(saved["machines"].values())))
        assert again.dump() == machine.dump() and again.over == machine.over
        machine.out.slots = {}
        assert "10 s" in c.answer("/salvage start") and not machine.over


def test_saving():
    with at_work(), env(**ON):
        ds, c, t, part, number = standing(("axe_t2", 1))
        c.answer("/salvage put axe"), c.answer("/salvage start"), step(ds.world, 5)
        saved, place = json.loads(json.dumps(part.dump())), ds.world.things[number].place
        ds2, c2, t2 = shop_game((("stone", 1),))
        S.joined(ds2)
        again = S.of(t2)
        again.load(saved)
        assert again.dump() == saved
        step(ds2.world, 8)                               # it works on, though nobody stands there
        from ds.world import loot, placing
        t2.placing.up[ds2.world.add_thing(loot._spawn(loot.BAG_CARRIER, placing.picture(t2.placing.row(SALVAGE)), place, 0.0)).number] = SALVAGE
        assert again.machine(next(iter(t2.placing.up))).out.items()["iron_bar"] == 6
        for bad in ([], {"machines": 3}, {"machines": {"a": {"in": {"0": ["axe_t2", "x", None, None, []]}}}}):
            try:
                again.load(bad)
            except (ValueError, TypeError, KeyError, AttributeError):
                continue
            raise AssertionError(bad)


def test_a_kept_world():
    """ALTA_WORLD_START=1: the trade stays, what the join planned is gone, and the file is older than the station."""
    with at_work(), env(**ON):
        ds, c, t, part, number = standing(("axe_t2", 1))
        ds.keeper = SimpleNamespace(world_parts=ProgressKeeper.__new__(ProgressKeeper))
        parts = ds.keeper.world_parts
        parts._parts, parts._stored, parts.stopped, parts.failed_loads, parts.fallback, parts.owner = {}, {"salvage": {"machines": {}}}, "", set(), None, None
        c.answer("/salvage put axe"), c.answer("/salvage start"), step(ds.world, 3)
        ds.world._plans.clear()                          # kept.World does it at the leave
        step(ds.world, 60)
        assert part.machine(number).inputs
        assert S.joined(ds) is part and part.machine(number).inputs, "the older value of the file does not undo it"
        step(ds.world, 2)
        assert part.machine(number).out.items()["iron_bar"] == 6
        S.joined(ds), step(ds.world, 3)
        assert len([p for p in ds.world._plans if "again" in getattr(p[2], "__qualname__", "") or "_look" in getattr(p[2], "__qualname__", "")]) <= 2


def test_research():
    with at_work(), env(**ON):
        ds, c, t, part, number = standing(("axe_t2", 2), key=RESEARCH)
        assert "is in the" in c.answer("/research put axe") and bag(ds)["axe_t2"] == 1
        assert "no room" in c.answer("/research put axe"), "one slot"
        assert "2 h 0 min" in c.answer("/research start")
        part.rng = SimpleNamespace(random=lambda: 0.349)
        step(ds.world, 60)
        ds.world.clock += 7100
        step(ds.world, 2)
        assert not part.machine(number).out.slots
        step(ds.world, 60)
        assert part.machine(number).out.items() == {"crafting_recipe_axe_t2": 1}
        assert learning.teacher("crafting_recipe_axe_t2")[0] == ("axe_t2",)
        c.answer("/research take"), step(ds.world, 1)
        assert bag(ds)["crafting_recipe_axe_t2"] == 1
        import random
        part.rng, seen = random.Random(5), {}
        for key in ("axe_t2", "rifle_lever_action", "weapon_mod_rifle_scope"):
            for _ in range(4000):
                (got,) = part.results(S.Piece(key, 1))
                assert got in inv.ITEMS, got
                seen.setdefault(key, {})[got] = seen.get(key, {}).get(got, 0) + 1
        assert 0.32 < seen["axe_t2"]["crafting_recipe_axe_t2"] / 4000 < 0.38
        rest = 4000 - seen["axe_t2"]["crafting_recipe_axe_t2"]
        assert abs(seen["axe_t2"]["timber_base"] / rest - 25 / 44) < 0.05
        own = S.data()["items"]["rifle_lever_action"]["research"]["scroll"]
        assert 0.22 < seen["rifle_lever_action"][own] / 4000 < 0.28 and seen["rifle_lever_action"][R.COMPONENT] > 800
        assert "weapon_mod_rifle_scope" in seen["rifle_lever_action"] and "bronze_bar" not in seen["rifle_lever_action"]
        assert len(seen["weapon_mod_rifle_scope"]) == 1
        assert part.results(S.Piece("rifle_lever_action", 1, mods=["weapon_mod_rifle_scope"]))["weapon_mod_rifle_scope"] >= 1


def test_the_places():
    rows = S.places()
    assert len(rows) == 11 and len({r[0] for r in rows}) == 11, rows
    with at_work(), env(**ON):
        ds, c, t = shop_game((("axe_t2", 1),))
        part = S.joined(ds)
        name, x, y, z, yaw = rows[0]
        ds.world.player.position = (x - 200, y, z)
        step(ds.world, 2)
        assert not part.standing, "its own switch"
        os.environ[S.PLACES_SWITCH] = "1"
        try:
            step(ds.world, 2)
            (number,) = part.standing
            t.yaw = 0.0
            assert t.placing.near() == number and "Salvage Station" in t.placing.greeting(number)
            refused(lambda: t.placing.take(number), "belongs to this place")
            c.answer("/salvage put axe"), c.answer("/salvage start"), step(ds.world, 3)
            ds.world.player.position = (x - 30000, y, z)
            assert "m away" in c.answer("/salvage")
            step(ds.world, 12)
            assert not part.standing and number not in ds.world.things
            ds.world.player.position = (x - 200, y, z)
            step(ds.world, 2)
            assert "Iron" in c.answer("/salvage"), "it worked on"
        finally:
            os.environ.pop(S.PLACES_SWITCH)


def test_a_place_has_one_station():
    """ALTA_SALVAGE_PLACES beside ALTA_STATIONS_MOST, which knows the same spots: one station, not two in each other. And a full
    world keeps nobody's button away. The spots are made up: the layouts are not in every copy."""
    before, S._places = S._places, [("Test 1", 1000.0, 2000.0, 50.0, 90.0), ("Test 2", 1000.0, 9000.0, 50.0, 0.0)]
    try:
        with at_work(), env(**ON, ALTA_SALVAGE_PLACES="1"):
            ds, c, t = shop_game()
            part = S.joined(ds)
            ds.world.player.position = (900.0, 2000.0, 50.0)
            from ds.world import loot
            from ds.world.placing import picture
            other = ds.world.add_thing(loot._spawn(loot.BAG_CARRIER, picture(T.data()["placed"][SALVAGE]), (1000.0, 2000.0, 50.0), 90.0))
            key_of, part.key_of = part.key_of, lambda n: SALVAGE if n == other.number else key_of(n)      # as stations.py says of its own
            step(ds.world, 3)
            assert sorted(part.standing.values()) == ["Test 2"], part.standing
            ds.world.remove_thing(other.number)
            step(ds.world, 2)
            assert sorted(part.standing.values()) == ["Test 1", "Test 2"], "it comes when the other is gone"
            for n in list(part.standing):
                ds.world.remove_thing(n)
            step(ds.world, 1)
            seen, buttons = [], part._buttons
            part._buttons = lambda: (seen.append(1), buttons())
            ds.world.room_bits = 0
            for n in list(part.standing):
                ds.world.remove_thing(n)
            step(ds.world, 3)
            assert not part.standing and len(seen) >= 2, "the buttons are looked after in a full world too"
            ds.world.room_bits = None
            step(ds.world, 2)
            assert len(part.standing) == 2
    finally:
        S._places = before


# --- the whole server: every message is really built ------------------------------------------------------------------
SETTINGS = dict(ON, ALTA_SHOP_WINDOW="buy", ALTA_SHOP_WINDOW_BITS="data", ALTA_WINDOW_PAGES="1", ALTA_SHOP_WINDOW_ROWS="12", ALTA_PROMPTS="1",
                ALTA_WEAPON_MODS="1", ALTA_LEARN="1", ALTA_EQUIPMENT="1")


def test_from_the_key_to_the_parts():
    from tests.test_trade_play import F, Started
    with Started(**SETTINGS) as g:
        s = g.server
        part = S.of(s.trade)
        assert part is not None and R.of(s.trade) is not None, g.faults.lines
        g.say("/clearinventory"), g.say("/give salvage_station", 1.0), g.say("/give axe_t2", 1.0)
        assert "is up" in g.say("/place salvage station", 1.5), g.faults.lines
        number = next(n for n, k in s.trade.placing.up.items() if k == SALVAGE)
        x, y, _ = s.world.things[number].place
        s.commands.look(0.0, math.degrees(math.atan2(y - s.world.player.position[1], x - s.world.player.position[0])))
        s.trade.yaw = s.commands.yaw
        g.play(seconds=0.4)
        s.trade.feed_input((F,), s.trade.yaw)
        from ds.world import prompts
        assert prompts.shown(s.world, number).kind == "station", "the game shows its F there"
        window = W._now
        assert window is not None and window.open and isinstance(window.page, S.StationPage), (g.faults.lines, list(s.panels.chat.lines)[-3:])

        def names():
            return [W.row_name(shown.row) for shown in window.rows]

        def click(name, event=W.RIGHT_CLICK):
            g.play(seconds=0.8)
            at = next(n for n, t in enumerate(names()) if t.startswith(name))
            assert W.feed_click(s.world.player.entity_id, W._parts["rows"][at], W.R_ROW, event), name
            g.play(seconds=0.4)
        assert "It is empty" in names(), names()
        click("Put something in", W.LEFT_CLICK)
        assert any(n.startswith("Put in") for n in names()), names()
        click("Put in", W.LEFT_CLICK)
        assert any(n.startswith("- about 6 Iron") for n in names()), names()
        click("Put in")
        assert "axe_t2" not in g.bag()
        click("< Back")
        click("Start")
        assert part.machine(number).running
        g.play(seconds=12.0)
        assert any(n.startswith("Take 6 Iron") for n in names()), names()
        click("Take everything")
        g.play(seconds=1.0)
        assert g.bag()["iron_bar"] == 6 and part.machine(number).empty(), g.bag()
        assert not [x for x in g.faults.lines if "failed" in x or "SALVAGE" in x or "PAGES" in x or "refused" in x or "PROMPT" in x], g.faults.lines


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
            except Exception:
                import traceback
                traceback.print_exc(limit=-3)
                print("FAILED", name)
                continue
            print("ok", name)
