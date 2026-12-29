"""The tutorial (ds/world/tutorial.py, ALTA_TUTORIAL): the game's tips counted from events and told in the chat.

Standalone: `python tests/test_tutorial.py`. The last test starts the whole server with a stand-in for the game."""
import json
import logging
import math
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, tutorial as T  # noqa: E402

CATALOG = {  # as data/item_catalog.json has them
    "spear": {"kind": "weapon", "sort": "spear", "tier": "1"},
    "timber_base": {"kind": "material"}, "timber_oak": {"kind": "material", "parents": ["timber_base"]},
    "cloth": {"kind": "material"}, "bandage_t2": {"kind": "healing"},
    "axe_t1": {"kind": "tool", "sort": "axe", "tier": "1"}, "pickaxe_t1": {"kind": "tool", "sort": "pickaxe", "tier": "1"},
    "skinning_knife_t1": {"kind": "tool", "sort": "skinning knife"},
    "processing_station_campfire": {"kind": "crafting station"}, "cooked_food_charred_meat": {"kind": "food"},
    "wooden_bow": {"kind": "weapon", "sort": "bow"}, "arrows_tier1": {"kind": "ammo", "sort": "arrows", "tier": "1"},
    "shirt_t0": {"kind": "clothing", "sort": "shirt", "tier": "0"}, "shirt_t1": {"kind": "clothing", "sort": "shirt", "tier": "1"},
    "pants_t2": {"kind": "clothing", "sort": "pants", "tier": "2"}, "building_tent": {"kind": "building"},
}


class World:
    def __init__(self):
        self.clock, self.plans, self.start = 0.0, [], (0.0, 0.0, 0.0)
        self.player = types.SimpleNamespace(position=(0.0, 0.0, 0.0))

    def at(self, when, do):
        self.plans.append((when, do))

    def run(self, seconds):
        end = self.clock + seconds
        while self.clock < end:
            self.clock = round(self.clock + 0.1, 3)
            due = [p for p in self.plans if p[0] <= self.clock]
            self.plans = [p for p in self.plans if p[0] > self.clock]
            for _, do in due:
                do()


class Areas:
    """Area 1 (tier 1) west of x = 50 000, area 2 (tier 3) east of it up to 200 000, then the sea."""
    tiers = {1: 1, 2: 3}
    areas = {1: {"middle": [0, 0]}, 2: {"middle": [100000, 0]}}

    def at(self, x, y):
        return 1 if x < 50000 else 2 if x < 200000 else 0


def make(areas=None, panels=None):
    said, world = [], World()
    t = T.Tutorial(world, panels, said.append, areas, catalog=CATALOG)
    return t, said, world


def test_the_table_is_the_games_own():
    d = T.data()
    names = [t["name"] for t in d["tips"]]
    assert names == ["Loot Debris", "Craft a Spear", "Heal Yourself", "Equip an Axe", "Skin an Animal", "Eat Something", "Gear Up",
                     "Fight the Outlanders", "Establish Camp", 'Open Challenges Panel <action id="Journal"/>', "Complete Tier I"], names
    objectives = [o for t in d["tips"] for o in t["objectives"]]
    assert (len(objectives), sum(not o["optional"] for o in objectives)) == (27, 15)
    assert len({t["netid"] for t in d["tips"]}) == 11 and all(isinstance(t["netid"], int) for t in d["tips"])
    last = d["tips"][-1]["objectives"]
    assert len(last) == 1 and last[0]["count"] == 7 and last[0]["server"]["challenge"] == {"set": "company", "tier": 1}
    assert all(t["objectives"] and any(not o["optional"] for o in t["objectives"]) for t in d["tips"])
    for o in objectives:                                 # every objective can be reached by something this module hears or sees
        assert o["server"].get("panel") or set(o["server"]["events"]) <= set(T.HEARD), o
    assert d["return"]["name"] == "Head Back to Safety" and d["script"]["netid"] == 2886
    assert T.plain('Open the Personal Progress Panel <action id="Challenges_Personal"/>', {"IA_Challenges_Personal": "L"}) \
        == "Open the Personal Progress Panel (key L)"
    assert T.plain('Open Challenges Panel <action id=""Journal""/>', {}) == "Open Challenges Panel"
    print("the table: 11 tips in the game's order, 27 objectives, 15 that count: OK")


def test_the_tips_in_order():
    t, said, world = make()
    assert t.current()["key"] == "TutorialTip_LootBeachDebris" and "Tip 1 of 11, Loot Debris: Loot Debris from the beach 0/3." in t.tip()
    t.heard("loot", {"item": "cloth", "count": 2, "source": "chest"})          # a chest is no debris
    assert t.counts["TutorialTip_LootBeachDebris"] == [0] and t.counts["TutorialTip_Heal"] == [0, 2, 0]
    for _ in range(3):
        t.heard("loot", {"item": "timber_oak", "count": 2, "source": "debris"})
    assert t.done == ["TutorialTip_LootBeachDebris"] and said[0] == "Tip complete: Loot Debris."
    assert said[1].startswith("Tip 2 of 11, Craft a Spear: Equip a Spear. On the way: Open the Crafting Panel, Craft a Spear."), said[1]   # the wood is there
    assert t.counts["TutorialTip_Spear"][2] == 5         # oak is wood: 3 times 2, and no more than is asked for
    del said[:]
    t.heard("craft", {"item": "spear", "count": 1})
    assert said == ["Done: Craft a Spear. Still to do: Equip a Spear."], said
    t.heard("equip", {"item": "axe_t1", "slot": "slot_tool_wood"})             # a later tip, fulfilled early: complete without a word
    assert "TutorialTip_Axe" in t.done and len(said) == 1
    t.heard("equip", {"item": "pickaxe_t1", "slot": "x"})
    t.heard("equip", {"item": "spear", "slot": "slot_primary1"})
    assert said[1] == "Tip complete: Craft a Spear." and said[2].startswith("Tip 3 of 11, Heal Yourself: Equip a Bandage."), said
    assert "Gather Cloth 2/4" in said[2]
    t.heard("equip", {"item": "bandage_t2"})
    assert said[-1].startswith("Tip 5 of 11, Skin an Animal"), said[-1]            # the axe was done already
    t.heard("kill", {"who": "doe", "kind": "animal"})
    t.heard("gather", {"item": "hide", "count": 1, "tool": "skinning_knife_t1", "source": "body"})
    assert said[-1].startswith("Tip 6 of 11, Eat Something: Eat Food.")
    t.heard("eat", {"item": "cooked_food_charred_meat", "count": 1})
    assert said[-1].startswith("Tip 7 of 11, Gear Up: Equip a Bow, Craft Arrows 0/5, Equip a Frontier Shirt, Equip Frontier Pants."), said[-1]
    t.heard("equip", {"item": "shirt_t0"})                                     # the survivor's shirt is tier 0
    assert t.counts["TutorialTip_GearUp"] == [0, 0, 0, 0]
    for what, item in (("equip", "wooden_bow"), ("craft", "arrows_tier1"), ("equip", "shirt_t1"), ("equip", "pants_t2")):
        t.heard(what, {"item": item, "count": 5})
    assert said[-1].startswith("Tip 8 of 11, Fight the Outlanders: Kill Outlanders 0/3.")
    t.heard("kill", {"who": "bandit_carbine_t3", "kind": "person", "tier": 3})  # the game asks for tier 1 ones
    t.heard("kill", {"who": "doe", "kind": "animal", "tier": 1})
    assert t.counts["TutorialTip_KillLoot"] == [0]
    for _ in range(3):
        t.heard("kill", {"who": "bandit_bow", "kind": "person", "tier": 1, "weapon": "spear", "head": False})
    assert said[-1].startswith("Tip 9 of 11, Establish Camp: Place a Tent. On the way: Craft a Tent.")
    t.heard("place", {"item": "processing_station_campfire"})
    t.heard("place", {"item": "building_tent"})
    assert "Open the Personal Progress Panel (key L), Open the Company Progress Panel (key J)" in said[-1], said[-1]
    t.panels = types.SimpleNamespace(open="challenges_personal")
    t.look()
    assert said[-1] == "Done: Open the Personal Progress Panel (key L). Still to do: Open the Company Progress Panel (key J)."
    t.panels.open = "challenges_party"
    t.look()
    assert said[-1] == "Tip 11 of 11, Complete Tier I: Complete Company Challenges 0/7."
    told = []
    events.listen(lambda what, facts: told.append(facts), "tutorial")
    try:
        t.heard("challenge", {"name": "x", "set": "personal", "tier": 1, "state": "done"})
        t.heard("challenge", {"name": "x", "set": "company", "tier": 2, "state": "done"})
        for n in range(7):
            assert t.current() is not None
            t.heard("challenge", {"name": f"c{n}", "set": "company", "tier": 1, "state": "done"})
    finally:
        events.forget()
    assert t.current() is None and said[-1] == "That was the last tip: the tutorial is complete." and len(t.done) == 11
    assert told == [{"name": "TutorialTips_CompleteCompanyChallenges", "state": "done", "left": 0}], told
    assert t.tip() == "The tutorial is complete."
    print("the eleven tips in the game's order, an early one without a word: OK")


def test_js_own_page_in_the_shop_window_counts():
    """J opens the server's Company Progress page in the shop window (ALTA_COMPANY_PAGE): it is the panel the tip asks for."""
    from ds.world import company_page
    t, _lines, _world = make()
    kept, seen = company_page.shown, []
    t._credit = lambda match, _n: seen.append(match({"panel": "challenges_party"}))
    try:
        for page, want in ((True, 1), (False, 0)):
            company_page.shown, seen[:] = lambda name, page=page: page and name == "challenges_party", []
            t.panels = types.SimpleNamespace(open="shop")
            t.look()
            assert sum(map(bool, seen)) == want, (page, seen)
    finally:
        company_page.shown = kept
    print("J with our own page in the shop window is the Company Progress Panel: OK")


def test_the_crafting_window_and_the_first_line():
    panels = types.SimpleNamespace(open=None)
    t, said, world = make(panels=panels)
    T._live = t
    os.environ["ALTA_TUTORIAL"] = "1"
    try:
        world.at(0.5, t._tick)
        world.run(7.0)
        assert not said
        world.run(2.0)
        assert len(said) == 1 and said[0].startswith("Tip 1 of 11, Loot Debris") and "/tip off" in said[0]
        panels.open = "crafting"
        world.run(1.0)
        assert t.counts["TutorialTip_Spear"] == [0, 1, 0, 0] and len(said) == 1    # not the current tip: no word
        os.environ["ALTA_TUTORIAL"] = "0"
        world.run(1.0)
        assert t.stopped and not world.plans
    finally:
        os.environ.pop("ALTA_TUTORIAL", None)
        T._live = None
    print("the open window counts, the first tip comes after 8 seconds, the switch ends it: OK")


def test_off_skip_and_reset():
    t, said, _ = make()
    assert "off" in t.command("off") and not t.on
    t.heard("equip", {"item": "spear"})
    assert not any(any(row) for row in t.counts.values()) and "switched off" in t.tip()
    assert t.command("on").startswith("The tutorial is on. Tip 1 of 11")
    t.heard("equip", {"item": "spear"})                  # the second tip, behind the current one
    assert t.done == ["TutorialTip_Spear"]
    assert t.command("skip").startswith("Passed: Loot Debris. Tip 3 of 11, Heal Yourself")
    assert t.command("").startswith("Tutorial on: 2 of 11 tips complete (Loot Debris, Craft a Spear)")
    assert t.command("reset").startswith("The tutorial begins anew. Tip 1 of 11") and not t.done
    try:
        t.command("sideways")
    except ValueError as ex:
        assert "off, on, skip and reset" in str(ex)
    else:
        raise AssertionError("an unknown word was taken")
    print("/tutorial off, on, skip, reset: OK")


def test_saving():
    t, _, _ = make()
    t.heard("loot", {"item": "cloth", "count": 3, "source": "debris"})
    t.heard("equip", {"item": "axe_t1"})
    t.heard("tier", {"tier": 2})
    kept = json.loads(json.dumps(t.state()))
    assert kept == {"version": 1, "on": True, "done": ["TutorialTip_Axe", "TutorialTips_CompleteCompanyChallenges"], "reached": 2,
                    "counts": {"TutorialTip_LootBeachDebris": [1], "TutorialTip_Heal": [0, 3, 0]}}, kept
    other, said, _ = make()
    other.restore(kept)
    assert other.state() == kept and other.current()["key"] == "TutorialTip_LootBeachDebris"
    other.restore({"done": ["TutorialTip_Axe", "gone", "TutorialTip_Axe"], "counts": {"TutorialTip_Heal": [9, "x", True, 4], "gone": [1]},
                   "reached": "many", "on": 0})
    assert other.done == ["TutorialTip_Axe"] and other.counts["TutorialTip_Heal"] == [1, 0, 0] and other.reached == 1 and not other.on
    other.restore(None)
    other.restore({})
    assert other.on and not other.done
    print("state() and restore(), also with a file that is not as it was written: OK")


def test_the_way_back():
    t, said, world = make(areas=Areas())
    t.walked(0.0, 40000.0, 0.0)
    assert not t.away and not said
    t.walked(1.0, 60000.0, 0.0)
    t.walked(2.0, 60000.0, 0.0)
    assert not t.away and not said                        # a border is walked along: not before 3 seconds
    world.player.position = (60000.0, 0.0, 0.0)
    t.walked(4.5, 60000.0, 0.0)
    assert t.away and said == ["Head Back to Safety: this area is danger 3 of 4 and you have reached tier 1. "
                               "Return to a Tier 1 area: 133 m to the west."], said     # 100 m to the border, 30 m in, 3 m from the halving
    x, y = t.back
    assert y == 0 and 50000 - T.INWARD - 500 <= x <= 50000 - T.INWARD, t.back      # 30 m inside the border, found by halving
    assert t.tip().startswith("Head Back to Safety") and "Tip 1 of 11" in t.tip()
    t.walked(5.0, 60000.0, 80000.0)
    assert t.back[0] < 50000 and math.dist(t.back, (60000.0, 80000.0)) < 25000 and len(said) == 1    # it follows, without a word
    t.heard("loot", {"item": "x", "count": 1, "source": "debris"})
    t.walked(6.0, 300000.0, 0.0)                         # the sea: nothing
    t.walked(7.0, 45000.0, 0.0)
    t.walked(10.5, 45000.0, 0.0)
    assert not t.away and said[-1].startswith("Back in a Tier 1 area. Tip 1 of 11, Loot Debris: Loot Debris from the beach 1/3."), said[-1]
    t.heard("tier", {"tier": 3})
    t.walked(11.0, 60000.0, 0.0)
    t.walked(15.0, 60000.0, 0.0)
    assert not t.away and len(said) == 2                 # tier 3 is reached: no warning any more
    t.command("off")
    t.reached = 1
    t.walked(16.0, 60000.0, 0.0)
    t.walked(20.0, 60000.0, 0.0)
    assert t.away and len(said) == 2                     # off: it knows, and says nothing
    print("the warning in a harder area, the way back by the game's rule, quiet when the tier is reached: OK")


def test_the_real_areas():
    from ds.world import zones
    start = (-492961.0, -483027.0)
    areas = zones.Zones.load(start)
    if areas is None:
        print("the real areas: no data/area_map.bin here, left out")
        return
    t, said, _ = make(areas=areas)
    inside = [a for a in areas.tiers if areas.tiers[a] > 1 and areas.at(*areas.areas[a]["middle"][:2]) == a]
    assert inside
    hard = max(inside, key=lambda a: (areas.tiers[a], a))
    x, y = areas.areas[hard]["middle"][:2]
    t.walked(0.0, x, y)
    t.walked(4.0, x, y)
    assert t.away and t.back is not None and areas.tiers[areas.at(*t.back)] == 1, (t.back, said)
    assert "Return to a Tier 1 area:" in said[0] and " m to the " in said[0]
    print(f"the real areas: from the middle of a tier {areas.tiers[hard]} area the way back ends in tier 1 ({said[0].split(': ')[-1]}): OK")


def test_off_without_the_switch():
    os.environ.pop("ALTA_TUTORIAL", None)
    events.forget()
    world = World()
    assert T.from_env(world, None) is None and not events._listeners and not world.plans
    os.environ["ALTA_TUTORIAL"] = "1"
    try:
        lines = []
        panels = types.SimpleNamespace(open=None, chat=types.SimpleNamespace(lines=lines))
        first = T.from_env(world, panels)
        assert first is not None and len(events._listeners) == 1 and len(world.plans) == 1
        events.tell("equip", item="spear", slot="slot_primary1")
        assert first.done == ["TutorialTip_Spear"]
        events.tell("barrel", item="spear")              # a kind it never asked for
        second = T.from_env(World(), panels)             # the next join goes on from there
        assert second.done == ["TutorialTip_Spear"] and first.stopped and len(events._listeners) == 1
        os.environ.pop("ALTA_TUTORIAL")
        assert T.from_env(World(), panels) is None and not events._listeners and second.stopped
    finally:
        os.environ.pop("ALTA_TUTORIAL", None)
        events.forget()
        T._live = None
    print("off without ALTA_TUTORIAL: nobody listens, nothing is planned; a second join goes on: OK")


def test_in_the_whole_server():
    from tests.test_trade_play import Started
    with Started(ALTA_TUTORIAL="1") as g:
        server = g.server
        # the line the main session puts into ds/server.py (see the note's hooks):
        server.tutorial = T.from_env(server.world, server.panels)
        try:
            assert server.tutorial is not None
            g.play(seconds=9.5)
            chat = server.panels.chat
            seen = list(chat.lines)
            server.tutorial._say("probe")
            assert chat.lines[-1] == "probe"
            chat.lines.remove("probe")
            assert server.tutorial._greeted, (server.world.clock, seen)
            events.tell("loot", item="timber_base", count=1, source="debris")
            events.tell("loot", item="timber_base", count=1, source="debris")
            events.tell("loot", item="timber_base", count=1, source="debris")
            g.play(seconds=1.0)
            assert server.tutorial.done == ["TutorialTip_LootBeachDebris"]
            assert server.tutorial.current()["key"] == "TutorialTip_Spear"
            assert "Tip 2 of 11" in server.tutorial.tip()
            assert json.loads(json.dumps(server.tutorial.state()))["done"] == ["TutorialTip_LootBeachDebris"]
            assert not [line for line in g.faults.lines if "TUTORIAL" in line or "tutorial" in line], g.faults.lines
        finally:
            events.forget()
            T._live = None
    print("in the whole server: the first tip is said, events count, no fault: OK")


# -- added by the review (review-tutorial) --
def test_review_nothing_is_told_twice_and_no_fact_raises():
    told = []
    events.forget()
    events.listen(lambda what, facts: told.append(facts["name"]), "tutorial")
    try:
        t, said, _ = make()
        for facts in ({}, {"item": None}, {"item": 7, "count": "many"}, {"item": ["spear"], "source": ["debris"]},
                      {"item": "spear", "count": float("nan")}, {"kind": {}, "tier": "x"}, {"tier": None, "set": [], "state": 1}):
            for what in T.HEARD:                         # whatever a teller gets wrong: no listener of ours may raise
                t.heard(what, dict(facts))
        assert t.done == ["TutorialTip_Spear"] and told == ["TutorialTip_Spear"], (t.done, told)    # the one with item "spear"
        t.heard("equip", {"item": "spear"})
        t.heard("equip", {"item": "axe_t1"})
        t.heard("equip", {"item": "axe_t1"})
        assert told == ["TutorialTip_Spear", "TutorialTip_Axe"], told                       # once each, however often it happens
        kept = json.loads(json.dumps(t.state()))
        other, _, _ = make()
        other.restore(kept)
        other.restore(kept)
        other.heard("equip", {"item": "spear"})
        other.heard("equip", {"item": "axe_t1"})
        other.look()
        assert told == ["TutorialTip_Spear", "TutorialTip_Axe"] and other.state() == kept, told     # restore() tells nothing again
        other.heard("equip", {"item": "bandage_t2"})
        assert told[2:] == ["TutorialTip_Heal"]
    finally:
        events.forget()
    print("review: junk facts raise nothing, a tip is told once, and not again after restore(): OK")


def test_review_the_sea_while_away():
    t, said, world = make(areas=Areas())
    world.player.position = (60000.0, 0.0, 0.0)
    t.walked(0.0, 60000.0, 0.0)
    t.walked(4.0, 60000.0, 0.0)
    assert t.away and "danger 3 of 4" in t.tip()
    world.player.position = (300000.0, 0.0, 0.0)         # swum out: no area there, and still away
    t.walked(5.0, 300000.0, 0.0)
    assert t.away and "None" not in t.tip() and t.tip().startswith("Head Back to Safety"), t.tip()
    t.world = None                                       # and with nobody in the world
    assert "None" not in t.tip(), t.tip()
    print("review: /tip in the sea while away names no 'danger None': OK")


def test_review_tier_two_is_the_way_out_whenever_it_is_looked_at():
    t, said, _ = make()
    t.command("off")
    t.heard("tier", {"tier": 2})                         # reached while the tips were off: nothing is counted then
    assert t.reached == 2 and "TutorialTips_CompleteCompanyChallenges" not in t.done
    t.command("on")
    t.look()
    assert "TutorialTips_CompleteCompanyChallenges" in t.done, t.done      # no tier 1 challenge may be left to do it with
    t.command("reset")
    assert not t.done
    t.look()
    assert t.done == ["TutorialTips_CompleteCompanyChallenges"], t.done
    other, _, _ = make()
    other.restore({"reached": 3, "done": []})
    other.look()
    assert other.done == ["TutorialTips_CompleteCompanyChallenges"]
    print("review: with tier 2 reached the last tip never waits for tier 1 challenges (after on, reset, restore): OK")


def test_review_a_debris_pile_counts_once():
    """READ: STUI_TWorldObjectType_BeachDebris is carried by DCR_ResourceNode_DebrisPile and _DebrisWood (reader/index.tsv), the
    piles gathering.py picks up. It tells one "gather" for each KIND of item won: with source "debris" on those, one pile with
    three kinds would be all three of the tip. So the pile is told once by itself (the line is in the review's hooks)."""
    t, said, _ = make()
    for item in ("timber_base", "cloth", "stone"):       # what one pile gave, told as gathering.py tells it today
        t.heard("gather", {"item": item, "count": 1, "tool": "", "source": "ground"})
    assert t.counts["TutorialTip_LootBeachDebris"] == [0]
    t.heard("gather", {"item": "", "count": 0, "tool": "", "source": "debris"})         # the pile itself, once
    assert t.counts["TutorialTip_LootBeachDebris"] == [1] and t.counts["TutorialTip_Spear"][2] == 1    # wood: 1, not 2
    print("review: a debris pile told once by itself counts once, whatever it gave: OK")


def test_the_backpack_is_what_counts_gathering():
    """READ: CRD_ItemEntersInventory. Whatever way wood comes in, once; not what was there at the join, nor an event besides."""
    t, _, world = make()
    world.bag = types.SimpleNamespace(slots={0: (1, "timber_base", 3.0), 1: (2, "stone", 1.0)})
    row = t.counts["TutorialTip_Spear"]
    t.look()
    assert row[2] == 0                                   # it was there already
    t.heard("gather", {"item": "timber_base", "count": 2, "source": "ground"})
    world.bag.slots[4] = (9, "timber_oak", 2.0)
    t.look()
    assert row[2] == 2                                   # the event and the wood are one thing
    world.bag.slots.pop(0)                               # used up, and moved about: nothing
    world.bag.slots[7] = world.bag.slots.pop(4)
    t.look()
    assert row[2] == 2
    world.bag = types.SimpleNamespace(slots={0: (1, "timber_base", 50.0)})       # another backpack (a new join)
    t.look()
    assert row[2] == 2
    t.heard("skin", {"who": "doe", "tool": "skinning_knife_t1"})
    assert "TutorialTip_SkinAnimal" in t.done
    print("what enters the backpack counts, once; skinning counts: OK")


def test_a_completed_tip_stays_for_two_seconds():
    t, _, world = make()
    for _ in range(3):
        t.heard("gather", {"item": "", "count": 0, "source": "debris"})
    assert t.current()["key"] == "TutorialTip_Spear"
    tip, fading = t.closing()
    assert tip["key"] == "TutorialTip_LootBeachDebris" and not fading
    world.clock += 1.2
    assert t.closing()[1] is True
    world.clock += 1.0
    assert t.closing() is None and t.ending is None
    t.command("skip")
    assert t.closing() is None                           # passed is not done
    print("a completed tip stays for two seconds: OK")


def test_the_way_to_the_debris():
    t, _, world = make()
    t.beach = types.SimpleNamespace(finds=[types.SimpleNamespace(kind="Rock", place=(100, 0, 0), back=None),
                                           types.SimpleNamespace(kind="DebrisPile", place=(-52000, 0, 0), back=None)])
    assert "520 m to the west" in t.tip()
    world.player.position = (-50000.0, 0.0, 0.0)
    assert "nearest debris" not in t.tip()
    t.command("skip")
    world.player.position = (0.0, 0.0, 0.0)
    assert "nearest debris" not in t.tip()               # another tip needs none
    print("the way to the debris is told from far away: OK")


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)
    only = sys.argv[1:]
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test) and (not only or name in only):
            test()
