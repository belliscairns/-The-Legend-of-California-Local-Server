"""Learning recipes (ds/world/learning.py): scrolls, what is known, the filter, saving, the switch. No game, no port.

Run from alta-local-server:
    PYTHONPATH=. PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python tests/test_learning.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, learning  # noqa: E402

# A small list in the form of data/trade.json, so the test does not hang on the game's files.
RECIPES = {
    "axe_t1": {"id": 3482, "item": "axe_t1", "by": ["hand", "workbench"], "starter": True},
    "axe_t2": {"id": 4661, "item": "axe_t2", "tier": 2, "by": ["workbench"], "learned": True},
    "axe_t4": {"id": 5456, "item": "axe_t4", "tier": 4, "by": ["workbench"], "learned": True},
    "axe_t4_rare": {"id": 5240, "item": "axe_t4", "tier": 4, "by": ["workbench"], "learned": True},
    "rifle": {"id": 5001, "item": "rifle_lever_action", "tier": 3, "by": ["workbench"], "learned": True},
    "gunpowder": {"id": 5002, "item": "gunpowder", "tier": 2, "by": ["workbench"]},
    "metal_bronze": {"id": 2638, "item": "bronze_bar", "tier": 3, "by": ["furnace"], "learned": True},
    "great_bison_revolver": {"id": 5003, "item": "great_bison_revolver", "tier": 4, "by": ["workbench"], "learned": True},
    "workbench_cabin": {"id": 3335, "item": "workbench_cabin", "tier": 1, "by": ["hand"], "learned": True},
    "food_stew": {"id": 5131, "item": "cooked_meal_stew", "tier": 1, "by": ["stove"]},
    "food_preserves": {"id": 5132, "item": "preserves", "tier": 2, "by": ["stove"], "learned": True},
}
SCROLLS = ["crafting_recipe_axe_t2", "crafting_recipe_axe_t4", "crafting_recipe_lever_action_rifle",
           "crafting_recipe_piano", "crafting_recipe_food_stew", "crafting_recipe_food_preserves", "horn_great_bison"]
NAMES = {"axe_t2": "Rugged Axe", "crafting_recipe_axe_t2": "Recipe: Rugged Axe", "rifle_lever_action": "Lever Action Rifle"}


class Bag:
    def __init__(self, *keys):
        self.slots = {n: (100 + n, key, 1.0) for n, key in enumerate(keys)}
        self.locked = set()


class Tier:
    def __init__(self, tier=1):
        self.tier = tier


def make(tier=None, on=True):
    events.forget()
    os.environ.pop(learning.WINDOW_SWITCH, None)
    if on:
        os.environ[learning.SWITCH] = "1"
    else:
        os.environ.pop(learning.SWITCH, None)
    said, heard, sent = [], [], []
    part = learning.Learning(say=said.append, tier=tier, changed=lambda: sent.append(1), recipes=RECIPES, scrolls=SCROLLS,
                             name=lambda key: NAMES.get(key, key.replace("_", " ")))
    learning._now = part
    events.listen(lambda what, facts: heard.append(facts), "learn")
    return part, said, heard, sent


def refused(do) -> str:
    try:
        do()
    except ValueError as ex:
        return str(ex)
    raise AssertionError("it was not refused")


def test_which_recipe_a_scroll_teaches():
    assert learning.teacher("crafting_recipe_axe_t2") == (("axe_t2",), True)
    assert learning.teacher("crafting_recipe_lever_action_rifle") == (("rifle",), True)                 # OTHER_NAME
    assert learning.teacher("crafting_recipe_piano") == (("piano", "piano_bench"), True)                # ALSO
    assert learning.teacher("crafting_recipe_axe_t4", "rare") == (("axe_t4_rare",), True)               # its own quality
    assert learning.teacher("crafting_recipe_axe_t4", "legendary") == (("axe_t4",), True)               # there is none: falls back
    assert learning.teacher("crafting_recipe_axe_t2", "rare") == (("axe_t2",), True)                    # no quality recipes
    assert learning.teacher("crafting_recipe_sa_pistol", "STUI_EQuality_Epic") == (("pistol_epic",), True)
    assert learning.teacher("horn_great_bison") == (("great_bison_revolver",), False)                   # examined, not used up
    assert learning.teacher("stone") is None and learning.teacher("crafting_recipe_") is None and learning.teacher(None) is None
    assert refused(lambda: learning.quality_number("shiny")) and learning.quality_number(2) == 2
    print("ok which recipe a scroll teaches")


def test_known_from_the_start_and_what_needs_a_scroll():
    part, *_ = make()
    assert part.known("axe_t1") and part.known("gunpowder") and part.known("food_stew")     # no tier keeper: no tier rule
    assert not part.known("axe_t2") and "Recipe: Rugged Axe" in part.why_not("axe_t2")
    assert not part.known("great_bison_revolver") and "examine" in part.why_not("great_bison_revolver")
    assert not part.known("axe_t4_rare")                                                   # only a rare scroll teaches it
    assert part.known("metal_bronze") and part.known("workbench_cabin")                    # OURS: nothing teaches them here
    assert part.known("no_such_recipe")                                                    # not ours to refuse
    assert part.known("food_preserves") and not part.needs_scroll("food_preserves")       # OURS: the molcajete's, PROVIDED
    assert part.taught_by("food_preserves") == ["crafting_recipe_food_preserves"]          # its scroll can be read all the same
    assert set(part.filter(RECIPES)) == {"axe_t1", "gunpowder", "metal_bronze", "workbench_cabin", "food_stew", "food_preserves"}
    assert part.taught_by("rifle") == ["crafting_recipe_lever_action_rifle"] and part.taught_by("metal_bronze") == []
    print("ok known from the start and what needs a scroll")


def test_the_tier_rule():
    tier = Tier(1)
    part, *_ = make(tier)
    assert part.known("axe_t1") and part.known("food_stew") and not part.known("gunpowder")
    assert "tier 2" in part.why_not("gunpowder") and "tier 1" in part.why_not("gunpowder")
    tier.tier = 2
    assert part.known("gunpowder") and not part.known("axe_t2")          # the tier alone never opens a learned recipe
    part.learn_recipes(["axe_t4"])
    assert part.known("axe_t4")                                          # learned: the tier is not asked (READ)
    tier.tier = 1
    part.learn_recipes(["gunpowder"])
    assert not part.known("gunpowder")                                   # open by tier: reading does not open it (READ [44])
    tier.tier = 2
    part._tier = lambda: 1 / 0
    assert part.known("gunpowder")                                       # a keeper that fails locks nothing
    print("ok the tier rule")


def test_reading_a_scroll_uses_it_up_and_tells():
    part, said, heard, sent = make()
    bag = Bag("stone", "crafting_recipe_axe_t2", "crafting_recipe_axe_t2")
    bag.locked.add(1)
    line = part.learn("crafting_recipe_axe_t2", bag)
    assert line.startswith("You learned to make Rugged Axe.") and "workbench" in line.lower(), line
    assert 1 not in bag.slots and 1 not in bag.locked and 2 in bag.slots and sent == [1]
    assert part.known("axe_t2") and part.book() == {"axe_t2": 0}
    assert heard == [{"item": "axe_t2", "recipe": "axe_t2", "quality": "common", "source": "crafting_recipe_axe_t2",
                      "count": 1, "first": True}]
    why = refused(lambda: part.learn("crafting_recipe_axe_t2", bag))     # the second one stays
    assert "already" in why and 2 in bag.slots and len(heard) == 1 and sent == [1]
    assert "teaches nothing" in refused(lambda: part.learn("stone", bag))
    assert "you have no" in refused(lambda: part.learn("crafting_recipe_axe_t4", bag))
    assert "teaches nothing" in refused(lambda: part.learn("crafting_recipe_not_in_the_list", bag))
    print("ok reading a scroll uses it up and tells")


def test_examine_stays_and_additional_recipes():
    part, said, heard, sent = make()
    bag = Bag("horn_great_bison", "crafting_recipe_piano")
    part.learn("horn_great_bison", bag)
    assert 0 in bag.slots and sent == [1] and part.known("great_bison_revolver")     # told again: the window's list
    line = part.learn("crafting_recipe_piano", bag)
    assert part.book()["piano"] == 0 and part.book()["piano_bench"] == 0 and 1 not in bag.slots
    assert "no recipe for it yet" in line and [f["recipe"] for f in heard] == ["great_bison_revolver", "piano", "piano_bench"]
    assert heard[1]["item"] == ""                                        # no recipe of ours: the event still counts
    print("ok examine stays and additional recipes")


def test_qualities():
    part, said, heard, _ = make()
    assert part.learn_recipes(["axe_t4_rare"], "rare") == ["axe_t4_rare"] and part.known("axe_t4_rare")
    assert not part.known("axe_t4")                                      # another recipe: the rare scroll does not teach it
    assert part.learn_recipes(["axe_t4_rare"], "uncommon") == [] and part.book()["axe_t4_rare"] == 2    # lower: known already
    assert part.learn_recipes(["axe_t4_rare"], "epic") == ["axe_t4_rare"] and heard[-1]["first"] is False
    bag = Bag("crafting_recipe_axe_t4")
    assert "(rare)" not in part.learn("crafting_recipe_axe_t4", bag) and part.book()["axe_t4"] == 0
    part.learn_recipes(["workbench_cabin"])
    assert all(f["recipe"] != "workbench_cabin" for f in heard)          # SuppressLearnCredit: no CRD_Learn
    print("ok qualities")


def test_right_click_hook():
    part, said, heard, sent = make()
    bag = Bag("crafting_recipe_axe_t2", "stone", "crafting_recipe_axe_t2")
    assert learning.teaches("crafting_recipe_axe_t2") and not learning.teaches("stone")
    assert learning.use(bag, 0) == "crafting_recipe_axe_t2 in slot 0 was read" and said[-1].startswith("You learned")
    assert learning.use(bag, 2) is None and said[-1].startswith("You know how to make Rugged Axe already") and 2 in bag.slots
    part._say = lambda text: 1 / 0                                       # a chat that fails does not undo the learning
    assert learning.use(Bag("horn_great_bison"), 0) and part.known("great_bison_revolver")
    print("ok right click hook")


def test_chat_commands():
    part, said, heard, _ = make()
    bag = Bag("stone", "crafting_recipe_axe_t2", "crafting_recipe_lever_action_rifle", "horn_great_bison")
    assert "Nothing in your backpack" in part.command("", Bag("stone"))
    assert "Recipe: Rugged Axe" in part.command("", bag)
    assert part.command("rugged axe", bag).startswith("You learned to make Rugged Axe") and 1 not in bag.slots
    assert part.command("lever action", bag).startswith("You learned to make Lever Action Rifle") and 2 not in bag.slots
    assert "nothing in your backpack that teaches" in refused(lambda: part.command("banjo", bag))
    assert "nothing in your backpack teaches" in refused(lambda: part.command("axe", Bag("stone")))
    two = Bag("crafting_recipe_axe_t2", "crafting_recipe_axe_t4")
    part.books = {}
    assert "can be" in refused(lambda: part.command("axe", two)) and len(two.slots) == 2
    assert part.command("axe t4", two).startswith("You learned") and 1 not in two.slots
    assert part.recipes_command("") is None and part.recipes_command("axe") is None
    assert "axe t4" in part.recipes_command("learned")
    locked = part.recipes_command("locked")
    assert "Rugged Axe" in locked and "axe t1" not in locked
    assert part.recipes_command("locked", {"axe_t1": RECIPES["axe_t1"]}) == "Nothing here is locked."
    assert "Rugged Axe" in part.recipes_command("locked rugged") and "is locked" in part.recipes_command("locked gunpowder")
    assert part.recipes_command("learned axe") is None
    before = len(heard)
    assert part.command("all").startswith("Learned ") and part.known("axe_t4_rare") and part.known("rifle") and len(heard) == before
    assert part.command("forget").startswith("Forgot ") and not part.known("rifle")
    assert "no recipe yet" in part.recipes_command("learned")
    print("ok chat commands")


def test_crafting_hooks_and_off_changes_nothing():
    part, *_ = make()
    assert set(learning.allowed(RECIPES)) == set(part.filter(RECIPES))
    assert "not learned" in refused(lambda: learning.refuse("axe_t2")) or "have not learned" in refused(lambda: learning.refuse("axe_t2"))
    learning.refuse("axe_t1")
    assert learning.note("axe_t2") == " [not learned]" and learning.note("axe_t1") == ""
    part._tier = lambda: 1
    assert learning.note("gunpowder") == " [tier 2]"
    os.environ.pop(learning.SWITCH)                                      # off: the same objects come back, nothing is refused
    assert learning.now() is None and learning.allowed(RECIPES) is RECIPES and learning.refuse("axe_t2") is None
    assert learning.note("axe_t2") == "" and not learning.teaches("crafting_recipe_axe_t2")
    bag = Bag("crafting_recipe_axe_t2")
    assert learning.use(bag, 0) is None and 0 in bag.slots
    made = {"var_values": {11: object()}}
    assert learning.window_state(learning.MANAGER, made) is made
    assert learning.from_env() is None and learning._now is None
    print("ok crafting hooks, and off changes nothing")


def test_the_window_list():
    from ds.world.inventory import AssetRef, ListOf
    part, *_ = make()
    made = {"var_members": 26, "var_values": {8: "kept", 11: ListOf(*map(AssetRef, (3482, 4661, 3335, 9999)))}}
    assert learning.window_state(learning.MANAGER, made) is made         # ALTA_LEARN_WINDOW is off
    os.environ[learning.WINDOW_SWITCH] = "1"
    out = learning.window_state(learning.MANAGER, made)
    assert [i.netid for i in out["var_values"][11].items] == [3482, 3335, 9999] and out["var_values"][8] == "kept"
    assert [i.netid for i in made["var_values"][11].items] == [3482, 4661, 3335, 9999]       # the given one is not changed
    assert learning.window_state(1250, made) is made and learning.window_state(learning.MANAGER, None) is None
    assert learning.window_state(learning.MANAGER, {"var_values": {}})== {"var_values": {}}
    part.learn_recipes(["axe_t2"])
    assert learning.window_state(learning.MANAGER, made) is made         # all known: the same object
    os.environ.pop(learning.WINDOW_SWITCH)
    print("ok the window's list")


def test_saving_through_the_register():
    from ds.world import progress_save
    part, *_ = make()
    part.learn_recipes(["axe_t2"])
    part.learn_recipes(["axe_t4_rare"], "rare")
    kept = part.dump()
    assert kept == {"version": 1, "known": {"": {"axe_t2": 0, "axe_t4_rare": 2}},
                    "counted": {"": {"axe_t2": 0, "axe_t4_rare": 2}}} and json.dumps(kept)
    with tempfile.TemporaryDirectory() as folder:
        keeper = progress_save.ProgressKeeper(os.path.join(folder, "progression.json"))
        keeper.add(learning.PART, part.dump, part.load)
        keeper.save()
        again, *_ = make()
        keeper2 = progress_save.ProgressKeeper(os.path.join(folder, "progression.json"))
        keeper2.add(learning.PART, again.dump, again.load)
        assert keeper2.load() == [learning.PART]
        assert again.known("axe_t2") and again.book() == {"axe_t2": 0, "axe_t4_rare": 2} and not again.known("rifle")
    for bad in (None, [], {"known": []}, {"version": 99, "known": {"": {"rifle": 0}}}):
        again.open, again.not_ours = set(), None
        again.load(bad)
        assert again.is_open() and again.known("rifle")                  # not read: nothing is locked, and a newer form is not lost
        assert again.dump() == (bad if again.not_ours else {**again.dump(), "open": [""]}) and bool(again.not_ours) == (
            isinstance(bad, dict) and bad.get("version") == 99)
        assert again.book() == {"axe_t2": 0, "axe_t4_rare": 2} and again.load_problem
    again.not_ours = None
    again.load({"version": 1, "known": {"": {"rifle": 0, "bad": "x", "worse": 9, 5: 1, "flag": True}, 7: {"x": 0}}})
    assert again.books == {"": {"rifle": 0}}
    print("ok saving through the register")


def test_forgotten_and_read_again_counts_once():
    """Else a cheap schematic, or a trophy that is examined and never used up, counts for Higher Learning as often as one likes."""
    part, said, heard, _ = make()
    bag = Bag("horn_great_bison", "crafting_recipe_axe_t2", "crafting_recipe_axe_t2", "crafting_recipe_axe_t4")
    part.learn("horn_great_bison", bag)
    part.learn("crafting_recipe_axe_t2", bag)
    part.command("forget")
    kept = json.loads(json.dumps(part.dump()))
    part, said, heard2, _ = make()                                       # also after leaving and coming back
    part.load(kept)
    assert not part.known("axe_t2")
    part.learn("horn_great_bison", bag)
    part.learn("crafting_recipe_axe_t2", bag)
    assert len(heard) == 2 and not heard2 and part.known("axe_t2") and part.known("great_bison_revolver")
    part.learn("crafting_recipe_axe_t4", bag)
    assert [f["recipe"] for f in heard2] == ["axe_t4"]                   # what never counted does
    part.command("all")
    part.command("forget")
    part.learn_recipes(["rifle"])
    assert heard2[-1]["recipe"] == "rifle"                               # "all" was no reading, so the real one counts
    part.load({"version": 1, "known": {}, "counted": [1]})
    assert part.counted == {}
    print("ok forgotten and read again counts once")


def test_an_old_save_keeps_everything():
    """A save from before: nothing gets locked, scrolls still count, and it stays so. A new character is locked."""
    from ds.world import progress_save

    def keeper(folder, part, owner=None):
        k = progress_save.ProgressKeeper(os.path.join(folder, "progression.json"))
        k.owner = owner
        if part is not None:
            k.add(learning.PART, part.dump, part.load)
        return k

    with tempfile.TemporaryDirectory() as folder:
        part, said, heard, _ = make(Tier(1))
        k = keeper(folder, part)
        assert k.load() == [] and not learning.old_save(part, k) and not part.known("axe_t2")          # nobody was saved
        assert learning.old_save(part, type("K", (), {"_stored": {}, "owner": type("O", (), {"noted": {"bag": []}})()})())
        old = keeper(folder, None)
        old.add("tiers", lambda: {"tier": 1}, lambda kept: None)
        old.save()                                                       # as a server without ALTA_LEARN wrote it
        part, said, heard, _ = make(Tier(1))
        k = keeper(folder, part)
        k.load()
        assert not part.known("axe_t2") and learning.old_save(part, k) and len(said) == 1
        assert all(part.known(r) for r in RECIPES) and not part.book()   # also what needs a higher tier
        bag = Bag("crafting_recipe_axe_t2")
        assert learning.use(bag, 0) and not bag.slots and heard[-1]["recipe"] == "axe_t2"              # it still counts
        k.save()
        part, said, *_ = make(Tier(1))
        k = keeper(folder, part)
        k.load()
        assert part.known("rifle") and part.book() == {"axe_t2": 0} and not learning.old_save(part, k) and not said
        assert "locked from now on" in part.command("forget") and not part.known("axe_t2") and not part.known("rifle")
        k.save()
        part, *_ = make(Tier(1))
        k = keeper(folder, part)
        k.load()
        assert not learning.old_save(part, k) and not part.known("rifle")                              # a part is there: new rules
    assert not learning.old_save(None, None) and not learning.old_save(part, None)
    print("ok an old save keeps everything")


def test_open_counts_and_locks_nothing():
    part, said, heard, _ = make(Tier(1))
    os.environ[learning.SWITCH] = "open"
    assert learning.enabled() and all(part.known(r) for r in RECIPES)
    learning.refuse("rifle")
    bag = Bag("crafting_recipe_axe_t2", "crafting_recipe_axe_t2")
    assert learning.use(bag, 0) and heard[-1]["item"] == "axe_t2" and 0 not in bag.slots
    assert learning.use(bag, 1) is None and 1 in bag.slots and "already" in said[-1]
    kept = part.dump()
    assert kept["open"] == [""] and kept["known"] == {"": {"axe_t2": 0}}
    os.environ[learning.SWITCH] = "1"
    part.load(kept)
    assert part.known("rifle")                                           # what was played open stays open
    os.environ[learning.SWITCH] = "something"
    assert not learning.enabled() and learning.now() is None
    print("ok open: counted, nothing locked")


def test_the_banner():
    from ds.world import hud_status, producer
    part, *_ = make()
    shown, others = [], dict(hud_status._numbers)
    before, hud_status._now = hud_status._now, type("H", (), {"say": lambda self, text: shown.append(text) or True})()
    try:
        part.learn_recipes(["axe_t2"])
        assert shown == ["Learned: Rugged Axe"] and hud_status._numbers["Learned: Rugged Axe"] == 14001
        part.learn_recipes(["axe_t4"], credit=False)
        assert len(shown) == 1                                           # /recipes learn all: no banner
        plans = []
        part.world = type("W", (), {"clock": 0.0, "at": lambda self, when, do: plans.append(do)})()
        part.panels = type("P", (), {"open": "inventory"})()
        part.learn_recipes(["rifle"])
        assert len(shown) == 1 and len(plans) == 1                       # behind the window nobody would see it
        part.panels.open = None
        plans.pop()()
        assert shown[-1] == "Learned: Lever Action Rifle" and not plans
        for n in range(60):
            assert learning.banner(f"text {n}")
        assert shown[-1] == learning.LEARNED and hud_status._numbers[learning.LEARNED] == 14000
        assert all(14000 <= n <= 14049 for t, n in hud_status._numbers.items() if t not in others)
    finally:
        hud_status._now = before
        hud_status._numbers.clear()
        hud_status._numbers.update(others)
    assert not learning.banner("x")                                      # no banner in this game: the chat line is all
    print("ok the banner")


def test_78_the_small_line_does_not_wait_for_the_windows():
    """Note 78 of 28 December 2026: read with the backpack open, the "Learned" line came only when the windows were closed. The banner lies
    behind them and waits as before; the small line is the game's own message for it and comes at the moment of learning."""
    from ds.world import hud_status, sound
    from tests.support import with_env
    part, *_ = make()
    shown, plans, played, others = [], [], [], dict(hud_status._numbers)
    before, hud_status._now = hud_status._now, type("H", (), {"say": lambda self, text: shown.append(text) or True})()
    real, sound.play = sound.play, lambda world, name, *a, **k: played.append(name) or True
    part.world = type("W", (), {"clock": 0.0, "at": lambda self, when, do: plans.append(do)})()
    part.panels = type("P", (), {"open": "inventory"})()
    try:
        part.learn_recipes(["axe_t2"])
        assert not shown and len(plans) == 1, "the banner waits for the windows, as before"
        del plans[:]
        with_env(lambda: part.learn_recipes(["rifle"]), ALTA_SMALL_LINES="1", ALTA_RED_LINE="own")
        assert shown == ["Learned: Lever Action Rifle"] and not plans, (shown, plans)      # at once, the backpack still open
        assert not played, "no sound without its switch"
        with_env(lambda: part.learn_recipes(["axe_t4"]), ALTA_SMALL_LINES="1", ALTA_RED_LINE="line")
        assert len(shown) == 1 and len(plans) == 1, "ALTA_SMALL_LINES needs ALTA_RED_LINE=own: else it is the banner"
        del plans[:]
        with_env(lambda: part.learn_recipes(["metal_bronze"]), ALTA_SMALL_LINES="1", ALTA_RED_LINE="own", ALTA_LEARN_SOUND="1")
        assert len(shown) == 2 and played == [learning.LEARN_SOUND] and not plans, (shown, played)
        assert sound.table()["names"].get(learning.LEARN_SOUND), "the game has this sound"
        hud_status._now = type("H", (), {"say": lambda self, text: False})()
        with_env(lambda: part.learn_recipes(["great_bison_revolver"]), ALTA_SMALL_LINES="1", ALTA_RED_LINE="own", ALTA_LEARN_SOUND="1")
        assert len(played) == 1, "no text, no sound"
    finally:
        sound.play = real
        hud_status._now = before
        hud_status._numbers.clear()
        hud_status._numbers.update(others)
    print("ok 78: the small line comes with the backpack open, the banner waits")


def test_78_with_the_owners_switches_the_line_is_sent_while_the_backpack_is_open():
    """The same in the whole server with what run_server.bat sets: a scroll is read with the backpack open, and the game's own line with the
    words is on the wire before the window closes. Offline: whether the game draws it over the backpack was not seen."""
    from ds.world import banner_rules, red_message as M
    from tests.test_new_start_file import FILES, LEAVE_OUT, sets
    from tests.test_red_message import fresh
    from tests.test_trade_play import Started
    env = {}
    for name in FILES:
        env.update(sets(name))
    for name in LEAVE_OUT:
        env.pop(name, None)
    assert env.get("ALTA_SMALL_LINES") == "1" and env.get("ALTA_RED_LINE") == "own" and env.get("ALTA_LEARN") == "1", "the owner's start files"
    fresh()
    kept = learning._now
    try:
        with Started(**{**env, "ALTA_SAVE": "0", "ALTA_START_KIT": "test", "ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", "ALTA_SMALL_GAME": "0"}) as g:
            s = g.server
            g.play(seconds=14.0)                         # what the join itself tells is over
            g.say("/clearinventory")
            assert g.say("/give crafting_recipe_hat_t2 1", 1.0).startswith("Given")
            g.play(seconds=10.0)
            words = "Learned: Wrangler's Hat"
            assert not [x for x in M._now.lines if x.text == words]
            s.panels.open = "inventory"
            g.play(seconds=0.5)
            bag = s.world.bag
            slot = next(n for n, row in sorted(bag.slots.items()) if row[1] == "crafting_recipe_hat_t2")
            s.item_moves._try("test", lambda: s.item_moves.use(bag, slot))
            g.play(seconds=0.3)
            assert s.panels.open == "inventory", "the backpack is still open"
            assert "crafting_recipe_hat_t2" not in g.bag() and learning.now().known("hat_t2"), g.faults.lines
            line = next((x for x in M._now.lines if x.text == words), None)
            assert line is not None, ([x.text for x in M._now.lines], g.faults.lines)
            assert line.instance in {row[0] for row in M._now.parts(3)[1:]}, "it is named in the body's message now"
            assert banner_rules.critical(line.type()), "in the place above the windows: the other one lies behind them"
            assert not [f for f in g.faults.lines if "LEARN" in f or "RED" in f or "HUD" in f], g.faults.lines
    finally:
        learning._now = kept
    print("ok 78: with the owner's switches the line is sent while the backpack is open")


def test_the_window_is_told():
    from ds.world import learn_window as W, producer, trade, windows
    os.environ.pop(learning.WINDOW_SWITCH, None)
    part, *_ = make(Tier(1))
    try:
        part._recipes = trade.data()["recipes"]
    except Exception as ex:  # noqa: BLE001
        print(f"-- the real lists are not read ({type(ex).__name__}): skipped")
        return
    part._scrolls = None
    body = [(1, 976, dict(W_shape(976))), (4, 356, dict(W_shape(356)))]
    assert W.joined(None) is None and W.with_parts(body) is body
    os.environ[learning.WINDOW_SWITCH] = "known"
    assert W.fits() == "" and W.joined(None)
    ids = {r["id"]: k for k, r in part.recipes().items() if r.get("id")}
    known = lambda: {ids[n] for n in W._now.learned()}
    assert known() == {"workbench_cabin"} and W._now.tier() == 1
    bits = lambda: producer.encode_ds_data(W.with_parts(body), 2).num_bits - producer.encode_ds_data(body, 2).num_bits
    few = bits()
    part.learn_recipes(["fishing_bait_basic", "axe_t2"])
    assert known() == {"workbench_cabin", "fishing_bait_basic"} and few < bits()
    part.open.add("")
    assert len(known()) == 8 and W._now.tier() == 2                      # every one of the window's is shown as known
    assert bits() <= W.ROOM, bits()
    rows = W.with_parts(body)
    assert [r[0] for r in rows] == [1, 4, 1930, 1931, 1932] and {r[1] for r in rows} == {976, 356, 1858, 1489, 2}
    assert not rows[2][2]["branch_value"] & ~3 and not rows[3][2]["branch_value"] & 0b11010 and not rows[4][2]["branch_value"] & 2
    assert W.with_parts(body[:1]) == body[:1]                            # without the window's script nothing is sent
    print(f"ok the window is told: {few} bits, {bits()} with all")
    os.environ.pop(learning.WINDOW_SWITCH)


def W_shape(netid):
    from ds.world import party_frame
    return party_frame.shape_of(netid)


def test_the_first_plans_and_every_way_to_a_recipe():
    """MEASURED in the game's tables: every recipe of tier 1 and 2 that has to be learned is in a shop, and nothing but
    learning.NO_SOURCE is without any source."""
    import re
    try:
        from ds.world import loot, trade
        data, tables = trade.data(), json.dumps(loot.data()["tables"])
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "progression_rewards.json"),
                  encoding="utf-8") as f:
            rewards = f.read()
    except Exception as ex:  # noqa: BLE001
        print(f"-- the real lists are not read ({type(ex).__name__}): skipped")
        return
    import random
    part, *_ = make()
    part._recipes, part._scrolls, part._taught_by = data["recipes"], None, None
    given = set(re.findall(r'"item": "([^"]+)"', tables)) | set(re.findall(r'"(crafting_recipe_[a-z0-9_]+)"', rewards))
    none = {k for k, r in data["recipes"].items() if r.get("learned") and k not in learning._PROVIDED and part.taught_by(k)
            and not any(t in given for t in part.taught_by(k))}
    assert none == set(learning.NO_SOURCE), none
    rng, sold = random.Random(4), {learning.SCROLL + "fishing_pole_t1"}  # that one by first_plans, below
    for name, shop in data["shops"].items():
        if name == "wandering_vendor":
            continue
        for _ in range(60):
            for group in shop["groups"]:
                for table in group["tables"]:
                    for tier in (2, 3):
                        sold |= {k for k in loot.roll(table, rng, tier) if k in data["prices"]}
    rest = {k for k, r in data["recipes"].items() if (r.get("tier") or 0) <= 2 and part.needs_scroll(k)
            and not any(t in sold for t in part.taught_by(k))}
    assert rest <= {"food_biscuits"} and "crafting_recipe_food_biscuits" in rewards, rest

    class Row:
        def __init__(self, key):
            self.key = key

    # whatever the tier of its area, a shop always has its plans of tier 1 and 2 (the only gun store may stand in a tier 3 area)
    always = {}
    for name, shop in data["shops"].items():
        for tier in (2, 3, 4):
            for group in shop["groups"]:
                if group["limited"]:
                    rows = []
                    learning.first_plans(group, rows, Row)
                    assert not rows                                      # what runs out stays as it was rolled
                    continue
                rolls = [{k for t in group["tables"] for k in loot.roll(t, random.Random(n), tier) if k.startswith(learning.SCROLL)}
                         for n in range(20)]
                assert all(r == rolls[0] for r in rolls), (name, group["title"], tier)     # the same with any dice
                rows = [Row(k) for k in sorted(rolls[0])]
                learning.first_plans(group, rows, Row)
                learning.first_plans(group, rows, Row)                   # asked again: nothing twice
                keys = [r.key for r in rows]
                assert len(keys) == len(set(keys)) and set(keys) >= rolls[0]
                always.setdefault((name, tier), set()).update(k[len(learning.SCROLL):] for k in keys)
    for tier in (2, 3, 4):
        assert {"fishing_pole_t1", "bone_tomahawk", "ammo_arrows_tier2", "ammo_fishing_bait_basic"} <= always["general_store", tier]
        assert {"ammo_pistol_tier2", "ammo_rifle_tier2", "ammo_shotgun_tier2", "sa_pistol"} <= always["gun_store", tier]
        assert {"boots_t2", "gloves_t2", "pants_t2", "shirt_t2", "skinning_knife_t2"} <= always["clothing_store", tier]
        assert "saddle_t2" in always["stables", tier] and "axe_t2" in always["wood_store", tier]
    assert "ammo_pistol_tier3" in always["gun_store", 3] and "ammo_pistol_tier3" not in always["gun_store", 2]
    os.environ.pop(learning.SWITCH)
    rows = []
    for group in data["shops"]["general_store"]["groups"]:
        learning.first_plans(group, rows, Row)
    assert not rows                                                      # off: the shelves as before
    print("ok every recipe of tier 1 and 2 has a way")


def test_from_env_and_a_reward():
    events.forget()

    class Trade:
        def __init__(self):
            self.said, self.sent = [], 0

        def say(self, text):
            self.said.append(text)

        def changed(self):
            self.sent += 1

    class Chat:
        def __init__(self):
            self.lines = []

    os.environ.pop(learning.SWITCH, None)
    assert learning.from_env(Trade(), Chat(), Tier()) is None
    os.environ[learning.SWITCH] = "1"
    trade, chat = Trade(), Chat()
    part = learning.from_env(trade, None, Tier(3))
    assert part is learning.now() and part.tier() == 3
    part._recipes, part._scrolls = RECIPES, SCROLLS
    heard = []
    events.listen(lambda what, facts: heard.append(facts), "learn")
    events.tell("reward", source="a test", reward={"recipes": ["rifle", "no_such"]}, way="mail")
    assert not part.known("rifle")                                       # still in the letter
    events.tell("reward", source="a test", reward={"recipes": ["rifle", "no_such"]}, way="now")
    assert part.known("rifle") and "no_such" not in part.book() and heard[-1]["source"] == "reward"
    assert len(trade.said) == 1 and trade.said[0].startswith("You learned to make ")     # the name is the game's own here
    events.tell("reward", source="broken", reward=None, way="now")       # never raises
    bag = Bag("crafting_recipe_axe_t2")
    assert learning.use(bag, 0) and trade.sent == 2 and 0 not in bag.slots      # once for the reward, once for this
    with_chat = learning.from_env(None, chat, None)                      # no trade: the line goes to the chat itself
    with_chat._recipes, with_chat._scrolls = RECIPES, SCROLLS
    assert with_chat.tier() is None and with_chat is not part and not with_chat.book()
    assert learning.use(Bag("crafting_recipe_axe_t2"), 0) and len(chat.lines) == 1 and chat.lines[0].startswith("You learned")
    os.environ.pop(learning.SWITCH)
    events.forget()
    print("ok from_env and a reward")


def test_the_real_lists_when_they_are_there():
    """MEASURED against data/trade.json and data/item_catalog.json (game data, not in Git): skipped without them."""
    events.forget()
    try:
        from ds.world import item_catalog, trade
        recipes, rows = trade.data()["recipes"], item_catalog.rows()
    except Exception as ex:  # noqa: BLE001
        print(f"-- the real lists are not read ({type(ex).__name__}): skipped")
        return
    if not recipes or not rows:
        print("-- the real lists are not there: skipped")
        return
    part = learning.Learning()
    scrolls = [k for k in part.scrolls() if k.startswith(learning.SCROLL)]
    assert len(scrolls) == 171, len(scrolls)
    assert all(k in rows for k in learning.EXAMINE), [k for k in learning.EXAMINE if k not in rows]
    assert all(learning.SCROLL + k in rows for k in (*learning.OTHER_NAME, *learning.QUALITY, *learning.ALSO))
    taught = {r for k in part.scrolls() for q in range(4) for r in learning.teacher(k, q)[0]}
    in_trade = taught & set(recipes)
    assert len(taught) == 238 and len(in_trade) == 214, (len(taught), len(in_trade))
    wrong = sorted(k for k in in_trade if not recipes[k].get("learned"))
    assert wrong == ["food_empanadas", "food_flapjacks", "food_roast", "food_stew"], wrong     # open by tier, a scroll exists too
    locked = [k for k in recipes if not part.known(k)]
    orphans = sorted(k for k, r in recipes.items() if r.get("learned") and not part.taught_by(k))
    assert len(locked) == 205 and len(orphans) == 22, (len(locked), len(orphans))
    assert all(part.known(k) for k in orphans) and all(recipes[k].get("learned") for k in locked)
    provided = {r for rs in learning.PROVIDED.values() for r in rs}
    assert provided <= set(recipes) and all(part.known(k) for k in provided) and provided - set(orphans) == {"food_preserves"}
    station = {r for rs in learning.STATION_TEACHES.values() for r in rs}
    assert station <= set(orphans) and all(k in recipes for k in learning.NO_CREDIT)
    assert all(recipes[k].get("starter") is None or part.known(k) for k in recipes)          # every starter recipe is open
    part.learn_recipes(sorted(taught), 3, credit=False)
    assert all(part.known(k) for k in recipes)
    print(f"ok the real lists: 171 scrolls and 6 examined things teach {len(taught)} recipes, {len(in_trade)} of them ours; "
          f"{len(locked)} of {len(recipes)} recipes are locked at the start, {len(orphans) + 1} learned ones stay open")


def main():
    tests = [v for k, v in globals().items() if k.startswith("test_") and callable(v)]
    for test in tests:
        test()
    events.forget()
    os.environ.pop(learning.SWITCH, None)
    os.environ.pop(learning.WINDOW_SWITCH, None)
    learning._now = None
    print(f"--- all {len(tests)} learning tests passed ---")


if __name__ == "__main__":
    main()
