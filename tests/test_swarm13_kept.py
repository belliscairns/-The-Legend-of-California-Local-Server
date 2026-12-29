"""swarm13_switches.bat on top of run_everything.bat, in the whole server with a stand-in for the game: do the fifteen sections go together?
Written by a checker of the joined work (25 December 2026), not by those who wrote the parts. Nothing here was seen in the game.
Standalone: `python tests/test_swarm13_kept.py [test name ...]`."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import crafting, fight_more, gear, overflow, storage  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_quick_slots import given  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402
from tests.test_use_items import CALM, fill  # noqa: E402

BAT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "switches/swarm13_switches.bat")


def owners(**more) -> dict:
    """The switches as the owner has them with run_everything_new.bat; the lines with REM are off."""
    return {**switches(), **dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', open(BAT, encoding="utf-8").read(), re.M)), **CALM, **more}


def one(g, key):
    return next(row[0] for row in g.server.world.bag.slots.values() if row[1] == key)


def slot_of(g, entity):
    return next(n for n, row in g.server.world.bag.slots.items() if row[0] == entity)


def records(g, key):
    return sorted((repr(gear.record(row[0], row[1])) for row in g.server.world.bag.slots.values() if row[1] == key))


def sacks(g):
    return [b for b in g.server.loot.boxes.values() if b.name == overflow.NAME]


def test_no_part_is_left_out():
    """FOUND: gear.py, use_items.py and meals.py each wanted a number of a hook list that another part of the swarm had taken, and were left
    out of every join with the start file: no quality, no right click on chests, no meals."""
    with Started(**owners()) as g:
        s = g.server
        assert not [line for line in g.faults.lines if "left out" in line or "Clash" in line], g.faults.lines
        assert gear.now() is s.gear is not None
        assert {"letter boxes", "use_items", "carry_moves"} <= set(s.item_moves.use.names())
        assert {"meal: unaware", "fight: more damage", "gear"} <= set(s.combat.strike.names())
        assert {"gear", "fight: a swing", "fight: a blow"} <= set(s.body_anim.on_blow.names())


def test_enchiladas_count_once():
    """ALTA_FIGHT=unaware and ALTA_MEALS=unaware are the same 40%."""
    with Started(**owners()) as g:
        s = g.server
        from ds.world import people, spawns
        key = people.find("bandit", spawns.RECIPES)
        x, y, z = s.world.player.position
        spawn, = spawns.parse_spawns(key + "+")
        import dataclasses
        number = s.world.add_thing(dataclasses.replace(spawn, location=(x + 200, y, z))).number
        thing, eats = s.world.things[number], s.combat._meal_owner
        thing.health = 5000.0
        s.combat.more.aware = lambda n: False
        s.combat.last_weapon = ""

        def blow():
            s.combat._meal_unaware = frozenset({number})
            before = thing.health
            s.combat.strike(number, 100.0, False, (1.0, 0.0, 0.0))
            return before - thing.health
        plain = blow()
        real = type(eats).stat
        eats.meal, was = eats.meal or {"key": "test"}, eats.meal
        type(eats).stat = lambda me, name: 0.4 if name == fight_more.UNAWARE else 0.0
        eats.damage_multi = lambda *a: 1.0
        try:
            more = blow()
        finally:
            type(eats).stat = real
            eats.meal = was
            del eats.damage_multi
        assert plain > 0 and abs(more / plain - 1.4) < 0.02, (plain, more)


def test_quality_through_a_full_backpack():
    """FOUND: with ALTA_CARRY=feet a second good thing went into the sack that lay there, and came out plain."""
    with Started(**owners(ALTA_LEARN="0")) as g:
        s = g.server
        g.say("/clearinventory", 1.0)
        costs = crafting.recipes()["coat_t4_rare"]["costs"]
        given(g, *[f"{keys if isinstance(keys, str) else keys[0]} {n:g}" for keys, n in costs] * 2)
        fill(g)
        s.trade.crafting.start("coat_t4_rare", 2, near=False)
        while s.trade.crafting.job is not None:
            for slot in range(int(s.world.bag.kind["slot_count"])):      # the slots the materials left are taken at once
                s.world.bag.slots.setdefault(slot, (99100 + slot, "bandage_t2", 20.0))
            g.play(seconds=1.0)
        lying = [b for b in sacks(g) if "coat_t4" in b.holds]
        assert sum(b.holds["coat_t4"] for b in lying) == 2, [b.holds for b in sacks(g)]
        assert [r for b in lying for r in b.extras["coat_t4"]["gear"]] == [{"q": 2}, {"q": 2}], [b.extras for b in lying]
        # a rolled one and a plain one never lie together: a sack knows one quality for all of a kind
        over = overflow.now()
        over.drop({"axe_t3": 1})
        over.drop({"axe_t3": 1}, {"axe_t3": {"quality": "Rare"}})
        g.play(seconds=2.0)
        axes = [(b.holds["axe_t3"], b.extras.get("axe_t3")) for b in sacks(g) if "axe_t3" in b.holds]
        assert sorted(axes, key=str) == sorted([(1.0, None), (1.0, {"quality": "Rare"})], key=str), axes
        # no sack can be made: what waits keeps it too
        real, s.loot.drop, over.sack = s.loot.drop, (lambda *a, **k: (_ for _ in ()).throw(ValueError("no room"))), None
        there = gear.before(s.trade)
        s.trade.hand_over({"hat_t4": 1})
        gear.returned(s.trade, there, [["hat_t4", {"q": 3}]])
        assert over.waits == [["hat_t4", 1.0, {"gear": [{"q": 3}]}]], over.waits
        s.loot.drop = real
        g.play(seconds=2.0)
        assert [b.extras["hat_t4"] for b in sacks(g) if "hat_t4" in b.holds] == [{"gear": [{"q": 3}]}]


def test_quality_through_a_chest():
    """The game's own loot window (ALTA_LOOT_PANEL): in and out it stays what it was, and nothing gets better by it."""
    with Started(**owners()) as g:
        s = g.server
        g.play(seconds=4.5)
        g.say("/clearinventory", 1.0)
        given(g, "axe_t4 1")
        mine = one(g, "axe_t4")
        s.gear.put(mine, "axe_t4", {"q": 3})
        x, y, z = s.world.player.position
        number = s.loot.add_box("chest_hideout_stash", (x + 100, y, z))
        box = s.loot.boxes[number]
        box.holds, box.extras = {"axe_t4": 1.0, "stone": 5.0}, {"axe_t4": {"quality": "Uncommon"}}
        s.loot.open(number)
        g.play(seconds=1.5)
        drag = s.loot.window.drag
        assert drag.open_box()[1] is box
        drag.into(box, slot_of(g, mine), None)
        assert box.holds["axe_t4"] == 2 and "axe_t4" not in g.bag()

        def out():
            at = next(n for n, row in drag._slots(box).slots.items() if row[1] == "axe_t4")
            drag.out(box, at, None)
            g.play(seconds=1.2)
        out(), out()
        assert records(g, "axe_t4") == ["{'q': 1}", "{'q': 3}"], records(g, "axe_t4")
        g.say("/clearinventory", 1.0)
        given(g, "axe_t4 1")
        assert records(g, "axe_t4") == ["{}"]
        drag.into(box, slot_of(g, one(g, "axe_t4")), None)       # the chest's good one is out long ago
        out()
        assert records(g, "axe_t4") == ["{}"], records(g, "axe_t4")
        assert not s.world_errors, s.world_errors


def test_store_all_from_the_extra_bag():
    """FOUND: a good tool in the extra bag went into the box as a plain one."""
    from types import SimpleNamespace as NS
    from ds.world import carry_moves, equipment, ranch_more
    with Started(**owners()) as g:
        s = g.server
        given(g, "axe_t4 1")
        mine = one(g, "axe_t4")
        s.gear.put(mine, "axe_t4", {"q": 3})
        x, y, z = s.world.player.position
        number = ranch_more.now()._up("storage_box_common_t1", (x + 300, y, z), 0.0)
        pouch = NS(slots={0: s.world.bag.slots.pop(slot_of(g, mine))}, locked=set())
        store, real = storage.of(s.trade), equipment.now
        equipment.now = lambda: NS(pouch=lambda: pouch)
        try:
            carry_moves.store_all(s.trade, store, number)
        finally:
            equipment.now = real
        assert not pouch.slots and store.box(number).gear == [["axe_t4", {"q": 3}]], store.box(number).gear
        store.take_out(number, "all")
        g.play(seconds=2.0)
        assert records(g, "axe_t4") == ["{'q': 3}"]


def test_a_rejoin_adds_no_second_ear():
    """FOUND: after a second join a good thing out of a chest was made twice, and the second time with the chest's own quality."""
    from ds.world import hooks, loot
    for _ in range(2):
        with Started(**owners()):
            pass
    assert {"scrolls", "gear", "fight: looted mods"} <= set(loot.apply_extras.names())
    assert not isinstance(loot.apply_extras.base, hooks.Hooks) and loot.apply_extras.base.__name__ == "apply_extras"
    assert loot.apply_extras.base.__module__ == loot.__name__


if __name__ == "__main__":
    run(globals())
