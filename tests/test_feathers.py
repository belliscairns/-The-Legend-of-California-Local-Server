"""The owner's notes 51 and 53 of 26 December 2026, "cant/ give feather" and "cant get feathers": /give takes a name that is nearly right, what is
got lies in the backpack and not unseen in the worn extra bag, and every way the game gives feathers gives them. Offline: no game.
Standalone: `python tests/test_feathers.py [part of a name]`"""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import (chat, equipment, extra_count, foliage, gathering, give, hud_status, inventory, item_catalog as cat, loot, overflow, pickup,  # noqa: E402
                      red_message, red_texts, spawns)
from tests.test_trade_play import Started  # noqa: E402

BAG = "inventory_expansion_hunting_bag_t4"               # the one the owner wore
ON = {"ALTA_CARRY": "feet,bag", "ALTA_EQUIPMENT": "1", "ALTA_GIVE_COMMANDS": "1", "ALTA_PICKUP": "notice,sound", "ALTA_GATHER": "1",
      "ALTA_SPAWNS": "0", "ALTA_WILDLIFE": "0", "ALTA_BEACH": "0", "ALTA_SMALL_GAME": "1", "ALTA_PLACES_MORE": "1"}


def quiet(g):
    bad = [line for line in g.faults.lines if "left out" in line or "Error" in line or "Traceback" in line or "could not" in line]
    assert not bad, bad


def wear(g):
    """The extra bag is worn, the backpack is empty."""
    g.say("/clearinventory")
    worn = equipment.now()
    if worn.pouch() is None:
        g.say(f"/give {BAG} 1", 1.0)
        worn.equip(next(n for n, row in g.server.world.bag.slots.items() if row[1] == BAG))
    pouch = worn.pouch()
    pouch.slots.clear(), pouch.locked.clear(), getattr(pouch, "by_hand", set()).clear()
    return worn


def fill(g, leave=0):
    """Every slot of the backpack but `leave` holds something."""
    bag = g.server.world.bag
    n = int(bag.kind["slot_count"]) - len(bag.slots) - leave
    g.say(f"/give wooden_bow {n}", 1.0)
    assert len(bag.slots) == bag.kind["slot_count"] - leave, (len(bag.slots), g.faults.lines)


def inside(worn, key="feather"):
    return sum(row[2] for row in worn.pouch().slots.values() if row[1] == key)


# --- /give ---------------------------------------------------------------------------------------------------------------------
def test_a_name_that_is_nearly_right():
    want = {"feather": ("feather", "Feather", "feathers", "FEATHERS", "a feather", "feathre", "feahter", "fether", "fethers"),
            "rare_feather_raptor": ("raptor feather", "raptor feathers", "Raptor-Feathers"),
            "leather": ("leather", "lether"), "leather_strap": ("leather straps",), "arrows_tier1": ("arrow", "arrows"), "potato": ("potatos", "potatoes"),
            "timber_base": ("wood", "woods"), "fishing_pole_t1": ("fishing rod", "Fishing Rods", "fishing pole"), "animal_hide": ("hides",),
            "horse_equipment_saddle_tier2": ("saddle", "saddles"), "horse_equipment_shoes_tier1": ("horse shoes", "horseshoes"),
            "crafting_recipe_saddle_t2": ("saddle recipe",), "inventory_expansion_fishing_bag_t2": ("bag",), "pickaxe_t1": ("pick axe", "pickaxes"), "wooden_bow": ("short bows", "shortbow"),
            "rifle_lever_action": ("leveraction",), "hat_fishing_01": ("angers hat",), "pants_t0": ("pants",), "slot_pants": ("slot_pants",)}
    for key, words in want.items():
        assert [cat.meant(w, inventory.ITEMS) for w in words] == [key] * len(words), (key, [(w, cat.meant(w, inventory.ITEMS)) for w in words])
    for wrong in ("", " ", "a", "xyzzy", "no such thing", "grather leapes", "rock", "rocks", "water", "horseshoe rack", "sand", "beam", "floor",
                  "stables", "stamp"):                                   # not a Rockfish, a Waterlogged Chest, horse shoes, a Sanddab, a recipe
        assert cat.meant(wrong, inventory.ITEMS) is None, (wrong, cat.meant(wrong, inventory.ITEMS))
    for word, near in (("ropes", "grapes"), ("rocks", "fish_black_rockfish"), ("water", "consumable_randomized_fishing_chest"),
                       ("stables", "crafting_recipe_stables")):          # not sure enough: offered, not taken
        assert near in cat.no_such(word, inventory.ITEMS), cat.no_such(word, inventory.ITEMS)
    for key in inventory.ITEMS:                                          # a right name is that thing as before
        assert cat.meant(key, inventory.ITEMS) == key
        assert cat.find(name := cat.rows().get(key, {}).get("name", ""), inventory.ITEMS) in (None, cat.meant(name, inventory.ITEMS)) or key.startswith("slot_"), key


def test_how_many():
    said = {"feather": ("feather", 1), "feathers 5": ("feathers", 5), "5 feathers": ("feathers", 5), "5x feather": ("feather", 5),
            "short bow x2": ("short bow", 2), "short bow*2": ("short bow", 2), "arrows_tier1 40": ("arrows_tier1", 40)}
    assert {text: give.read_order(text) for text in said} == said


def test_give_feathers():
    with Started(**ON) as g:
        worn = wear(g)
        for text, many in (("/give feathers", 1), ("/give fethers", 2), ("/give 5 feathers", 7), ("/give feather 3", 10)):
            assert "Feather" in g.say(text, 1.0) and g.bag().get("feather") == many, (text, g.bag(), worn.pouch().slots)
        quiet(g)


def test_given_and_left_at_once_is_there_once():
    """FOUND on the way: left before the ledger named it and in again within 0.6 s, a given thing was there twice."""
    from tests.test_persistence import Clock, One
    with Clock() as clock:
        v = One(f"feathers{os.getpid()}/player", clock, ALTA_GIVE_COMMANDS="1", ALTA_BAG="1", ALTA_WORLD_START="1").join(None, 2.0)
        v.s._command("/give feather 5")
        v.leave()
        v.join(None, 2.0)
        assert v.count("feather") == 5, v.rows
        v.leave()


# --- the backpack, not the bag nobody sees ---------------------------------------------------------------------------------------
def test_what_is_got_is_in_the_backpack():
    with Started(**ON) as g:
        s, worn = g.server, wear(g)
        told = pickup._now.told
        g.say("/give feather 2", 1.0)
        assert g.bag() == {"feather": 2} and not worn.pouch().slots, (g.bag(), worn.pouch().slots)
        assert all(row[0] in s.world.producer.entities for row in s.world.bag.slots.values()), "a thing of the game for each slot"
        s.gather._win({"feather": 1, "animal_hide": 4, "sinew": 2}, "", "ground")
        g.play(seconds=3.0)
        assert g.bag() == {"feather": 3, "animal_hide": 4, "sinew": 2} and not worn.pouch().slots
        assert pickup._now.told == told + 4, "the game's notice for each"
        quiet(g)


def test_a_full_backpack_uses_the_extra_bag_and_says_so():
    lines, real = [], red_message.refused
    red_message.refused = lambda why, *a, **k: lines.append(str(why))
    try:
        with Started(**ON) as g:
            s, worn = g.server, wear(g)
            g.say("/give feather 98", 1.0)
            fill(g)
            told = pickup._now.told
            assert "Hunt" in g.say("/give feather 5", 1.0) and pickup._now.told > told and len(lines) == 1, lines
            assert g.bag()["feather"] == 100 and inside(worn) == 3                      # onto the stack first
            g.say("/give feather", 1.0)
            assert inside(worn) == 4 and len(worn.pouch().slots) == 1 and len(lines) == 1, "said once, not each time"
            boxes = len(s.loot.boxes)
            s.gather._win({"stone": 1}, "", "ground")                                   # what the bag does not take: to the feet, as before
            g.play(seconds=1.0)
            assert len(s.loot.boxes) == boxes + 1 and not inside(worn, "stone")
            g.play(seconds=5.0)
            assert inside(worn) == 4, "still full"
            bag = s.world.bag
            del bag.slots[next(n for n, row in bag.slots.items() if row[1] == "wooden_bow")]     # ONE slot is room (see the test below)
            told = pickup._now.told
            g.play(seconds=5.0)
            assert g.bag()["feather"] == 104 and not worn.pouch().slots, (g.bag(), worn.pouch().slots)
            assert pickup._now.told == told, "it is no find"
            assert all(row[0] in s.world.producer.entities for row in bag.slots.values())
            quiet(g)
    finally:
        red_message.refused = real


def test_no_room_in_the_messages():
    with Started(**ON) as g:
        s, worn = g.server, wear(g)
        g.play(seconds=4.0)                              # the helpers of the sounds have their place
        kept, s.world.room_bits = s.world.room_bits, 0
        assert "Given: 2 Feather" in g.say("/give feather 2", 1.0) and inside(worn) == 2 and "feather" not in g.bag()
        overflow.now().come_back()
        assert inside(worn) == 2
        s.world.room_bits = kept
        g.play(seconds=overflow.REFUSED + 4.0)
        assert not worn.pouch().slots and g.bag()["feather"] == 2
        quiet(g)


def test_a_refusal_uses_no_numbers_up():
    """FOUND by the review: with full messages every look into the extra bag took numbers for new things, and after 26 minutes none were left."""
    with Started(**ON) as g:
        s, worn = g.server, wear(g)
        g.play(seconds=4.0)
        pouch, numbers = worn.pouch(), s.giver._numbers
        worn_bag = worn.worn["bag"][0]                   # its own number is passed over once: it is in use
        left = lambda: len(set(copy.deepcopy(numbers)) - {worn_bag})  # noqa: E731
        keys = [k for k in inventory.ITEMS if pouch.accepts(k) and extra_count.by_itself(k)][:10]
        pouch.slots.update({n: (99001 + n, key, 5.0) for n, key in enumerate(keys)})
        kept, s.world.room_bits, before = s.world.room_bits, 0, left()
        tries, real = [], give.Giver._add_entities
        give.Giver._add_entities = lambda self, bag, key, stacks: (tries.append(key) if stacks else None, real(self, bag, key, stacks))[1]
        try:
            for _ in range(5):
                s.world.clock += overflow.REFUSED
                assert overflow.now().come_back() == {}
            assert len(tries) == 5, "after one refusal nothing new is tried in that look"
        finally:
            give.Giver._add_entities = real
        assert "Not given" in g.say("/give stone 1", 0.2) and "Not given" in g.say("/give wooden_bow 3", 0.2)
        assert left() == before, (before, left())
        fresh = next(k for k in inventory.ITEMS if pouch.accepts(k) and extra_count.by_itself(k) and k not in keys)
        assert "Given" in g.say(f"/give {fresh} 1", 0.2) and left() == before - 1, "one, for its place in the extra bag"
        s.world.room_bits = kept
        g.play(seconds=overflow.REFUSED + 4.0)
        assert not pouch.slots and set(g.bag()) == {*keys, fresh}, (g.bag(), pouch.slots)
        there = [row[0] for row in s.world.bag.slots.values()]
        assert len(set(there)) == len(there) and set(there) <= set(s.world.producer.entities), "no number twice"
        quiet(g)


def test_it_says_which_of_the_two_is_full():
    """The messages and not the backpack: the player must not read that his empty backpack is full. FOUND 28 December 2026 (RUN by the recheck
    of swarm 17): the chat's line was turned into "Your backpack could not take all of it", and /gear take said "there is no more space"."""
    lines, every, real, real_say = [], [], red_message.refused, red_message.say
    red_message.refused = lambda why, *a, **k: lines.append(str(why))
    red_message.say = lambda text, *a, **k: every.append((text, bool(k.get("calm")))) or True
    try:
        with Started(**ON, ALTA_RED_MESSAGES="1") as g:  # overflow.py tells its lines only with it, as the refusals
            s, worn = g.server, wear(g)
            g.play(seconds=4.0)
            every.clear()
            says = _Calm(every)                          # the calm ones are overflow.py's; the red ones are what the chat's answers ask for
            told = []
            overflow.now()._chat = told.append
            kept, s.world.room_bits = s.world.room_bits, 0
            said = g.say("/give feather 200", 1.0)
            assert "messages to the game are full, not the backpack" in said and inside(worn) == 200, said
            assert len(told) == 1 and "backpack has free slots" in told[0] and "messages to the game are full" in told[0] and "backpack is full" not in told[0], told
            assert red_texts.words_for(told[0]) is None, "the chat's table would name the backpack"
            assert not lines and says == [(overflow.SAY_UNTIL, True)], (lines, says)
            assert "backpack" not in overflow.SAY_UNTIL and "messages" in overflow.SAY_UNTIL
            g.say("/give feather 2", 1.0)
            assert inside(worn) == 202 and len(told) == 1 and len(says) == 1, "said once, not for every thing"
            took = g.say("/gear take 0", 0.5)                                           # the backpack is empty: it is the messages
            assert took == f"Not done: {overflow.MESSAGES_FULL}. It stays in the extra bag" and inside(worn) == 202 and not g.bag(), took
            s.world.room_bits = kept
            worn.pouch().slots.clear()
            fill(g)
            said = g.say("/give feather 3", 1.0)
            assert "the backpack is full" in said and told[-1].startswith("Your backpack is full") and len(told) == 2, (said, told)
            assert lines == ["the backpack has no room"] and says[1:] == [(overflow.in_bag(True), True)], (lines, says)
            took = g.say("/gear take 0", 0.5)
            assert took == f"Not done: {overflow.BACKPACK_FULL}. It stays in the extra bag" and inside(worn) == 3, took
            assert "no more space" not in took and len(says) == 2, "the answer in the chat needs no line of overflow.py's"
            bag = s.world.bag
            del bag.slots[next(n for n, row in bag.slots.items() if row[1] == "wooden_bow")]
            took = g.say("/gear take 0 2", 1.5)
            assert "2 feather from slot 0" in took and inside(worn) == 1 and g.bag().get("feather") == 2, (took, g.bag(), worn.pouch().slots)
            quiet(g)
    finally:
        red_message.refused, red_message.say = real, real_say


class _Calm:
    """Of all that was asked of red_message.say, the calm lines, as a list that is read anew at every look."""

    def __init__(self, every: list) -> None:
        self.every = every

    def now(self) -> list:
        return [row for row in self.every if row[1]]

    def __eq__(self, other) -> bool:
        return self.now() == other

    def __len__(self) -> int:
        return len(self.now())

    def __getitem__(self, at):
        return self.now()[at]

    def __repr__(self) -> str:
        return repr(self.every)


# READ: the owner's start files. With ALTA_WORLD_SHARE a small line may use the whole room of a message (red_message.Red._free)
TELLING = {"ALTA_CHAT_MESSAGES": "0", "ALTA_RED_MESSAGES": "1", "ALTA_RED_LINE": "own", "ALTA_CALM_LINES": "1", "ALTA_WORLD_SHARE": "1"}


def room_for_a_line(g, text=None) -> int:
    """So much room that one small line of our own words fits and a thing more does not: the owner's case, in which the line was drawn
    (RUN by the second check of swarm 17 with all his files: his world used 27,390 bits, the line took 3,040). This world has nothing
    around, so some chests are put there first: only what is around makes a thing more find no room."""
    from ds.world import banner_rules
    world, text = g.server.world, text or overflow.SAY_UNTIL
    line = red_message.Line(text, "", red_message.number_for(text, more=True), 1, red_message.ONE_FIRST, banner_rules.calm_type(), None, None)
    room = red_message.cost([line]) + 40
    while world.used_bits(wild=False) + world.THING_BITS + give.ROW_BITS <= room:
        assert "There is now" in g.say("/spawn stash", 0.5)
    return room


def on_the_screen():
    """The small lines under the compass as the server has them: (text, red or not) of what stands there, and the texts that wait for room."""
    red = red_message._now
    return [(x.text, x.type() == red_message.ERROR) for x in red.lines], [w[0] for w in red.waiting]


def test_the_owner_reads_it_as_a_small_line():
    """With the owner's switches the server's lines in the chat never come: what he must know is a small line, once. The real lines are looked at."""
    with Started(**ON, **TELLING) as g:
        s, worn = g.server, wear(g)
        g.play(seconds=10.0)                             # what the join itself said is gone
        red, over = red_message._now, overflow.now()
        assert red is not None and red.level == "own" and not chat.messages_on() and over is not None, "the owner's way of telling"
        assert s.world.producer.share, "a line may use the whole room"
        for text in (overflow.SAY_MESSAGES, overflow.SAY_UNTIL, overflow.SAY_OUT, *(overflow.in_bag(c) for c in (True, False, None))):
            assert len(text) <= hud_status.LETTERS and hud_status.plain(text) == text, text
        # the messages are full for a thing more, the backpack is empty: the line STANDS there, it does not only wait for room
        kept, s.world.room_bits = s.world.room_bits, room_for_a_line(g)
        s.gather._win({"feather": 1}, "", "ground")
        g.play(seconds=1.0)
        assert inside(worn) == 1 and not g.bag()
        up, waiting = on_the_screen()
        assert up == [(overflow.SAY_UNTIL, False)] and not waiting, (up, waiting)
        assert not any("backpack" in text.lower() and "full" in text.lower() for text, _ in up), "his backpack is empty"
        told = dict(red.told)
        s.gather._win({"feather": 1}, "", "ground")
        g.play(seconds=1.0)
        assert inside(worn) == 2 and red.told.get(overflow.SAY_UNTIL) == told[overflow.SAY_UNTIL], "once, not for every thing"
        assert on_the_screen() == (up, []), on_the_screen()
        # room again: it comes out by itself, and that is said
        s.world.room_bits = kept
        g.play(seconds=overflow.REFUSED + 4.0)
        assert g.bag() == {"feather": 2} and not worn.pouch().slots, (g.bag(), worn.pouch().slots)
        assert overflow.SAY_OUT in red.told and overflow.SAY_OUT not in told, sorted(red.told)
        assert overflow.SAY_OUT in over._line_said, "it stood there"
        # the backpack is full: the game's own line, and where the thing is
        g.say("/clearinventory")
        fill(g)
        s.world.clock += overflow.HIDDEN_SAID
        g.play(seconds=10.0)
        s.gather._win({"feather": 2}, "", "ground")
        g.play(seconds=1.0)
        up, waiting = on_the_screen()
        assert inside(worn) == 2 and up == [("Your backpack is full", True), (overflow.in_bag(True), False)] and not waiting, (up, waiting)
        assert not any("bag" in str(text) or "backpack" in str(text) for text in s.panels.chat.lines), "nothing of it came by the chat"
        quiet(g)


def test_one_free_slot_is_room():
    """FOUND 28 December 2026 (RUN by the second check of swarm 17 with all the owner's start files): the line said "it comes out when
    there is room", and with 1, 2 or 3 free slots nothing came for 23 s each: only with 4, because 3 slots were kept free (a number of
    OURS that nothing needed). The owner's case: a full backpack, feathers gathered, ONE slot freed. And with two kinds in the extra
    bag one free slot brings one of them; the other waits for the next slot, or for a stack of its kind."""
    with Started(**ON, **TELLING) as g:
        s, worn = g.server, wear(g)
        g.play(seconds=10.0)                             # what the join itself said is gone
        red, bag = red_message._now, s.world.bag
        fill(g)
        s.gather._win({"feather": 2}, "", "ground")
        g.play(seconds=1.0)
        up, _ = on_the_screen()
        assert inside(worn) == 2 and "feather" not in g.bag() and (overflow.in_bag(True), False) in up, (up, g.bag())
        assert overflow.in_bag(True) == "It is in your extra bag: it comes out when there is room"
        g.play(seconds=3 * overflow.BACK_EVERY)
        assert inside(worn) == 2, "no slot is free: it waits"
        del bag.slots[next(n for n, row in bag.slots.items() if row[1] == "wooden_bow")]         # he frees one slot
        g.play(seconds=overflow.BACK_EVERY + 1.0)        # the next look
        assert g.bag().get("feather") == 2 and not worn.pouch().slots, ("one free slot, and it did not come", g.bag(), worn.pouch().slots)
        assert overflow.SAY_OUT in red.told, sorted(red.told)
        assert all(row[0] in s.world.producer.entities for row in bag.slots.values()), "a thing of the game for it"
        assert len(bag.slots) == bag.kind["slot_count"], "the backpack is full again"
        # two kinds wait: one free slot brings one of them, a second slot the other
        s.gather._win({"animal_hide": 3, "sinew": 2}, "", "ground")
        g.play(seconds=1.0)
        assert inside(worn, "animal_hide") == 3 and inside(worn, "sinew") == 2
        del bag.slots[next(n for n, row in bag.slots.items() if row[1] == "wooden_bow")]
        g.play(seconds=overflow.BACK_EVERY + 1.0)
        out = {key: g.bag().get(key, 0) for key in ("animal_hide", "sinew")}
        assert sorted(out.values()) in ([0, 2], [0, 3]) and len(worn.pouch().slots) == 1, (out, worn.pouch().slots)
        g.play(seconds=3 * overflow.BACK_EVERY)
        assert len(worn.pouch().slots) == 1, "the other one waits: nothing is thrown out for it"
        del bag.slots[next(n for n, row in bag.slots.items() if row[1] == "wooden_bow")]
        g.play(seconds=overflow.BACK_EVERY + 1.0)
        assert (g.bag().get("animal_hide"), g.bag().get("sinew")) == (3, 2) and not worn.pouch().slots, (g.bag(), worn.pouch().slots)
        # more of a kind that has a stack with room needs no free slot at all
        s.gather._win({"feather": 1}, "", "ground")
        g.play(seconds=overflow.BACK_EVERY + 1.0)
        assert g.bag()["feather"] == 3 and not worn.pouch().slots
        quiet(g)


def test_a_line_that_was_never_drawn_does_not_count_as_told():
    """FOUND 28 December 2026 (RUN by the second check of swarm 17): with no room at all the line waits 6 s and is dropped, and it counted as
    told for two minutes all the same. Now the next thing asks for it again; and a line that was drawn late, after its wait, counts."""
    with Started(**ON, **TELLING) as g:
        s, worn = g.server, wear(g)
        g.play(seconds=10.0)
        red, over, for_a_line = red_message._now, overflow.now(), room_for_a_line(g)
        kept, s.world.room_bits = s.world.room_bits, 0   # no room for a line either
        s.gather._win({"feather": 1}, "", "ground")
        g.play(seconds=1.0)
        assert inside(worn) == 1 and on_the_screen() == ([], [overflow.SAY_UNTIL]), on_the_screen()
        g.play(seconds=red_message.HOLD + 2.0)
        assert on_the_screen() == ([], []) and overflow.MESSAGES_FULL not in over._line_said, "dropped, and not counted as told"
        s.gather._win({"feather": 1}, "", "ground")      # the next thing: asked for again, and it waits again
        g.play(seconds=2.0)
        assert inside(worn) == 2 and on_the_screen() == ([], [overflow.SAY_UNTIL]), on_the_screen()
        s.world.room_bits = for_a_line                   # room for the line, not for a thing: it is drawn late
        g.play(seconds=1.0)
        assert on_the_screen() == ([(overflow.SAY_UNTIL, False)], []) and inside(worn) == 2, on_the_screen()
        assert overflow.MESSAGES_FULL not in over._line_said, "nobody has looked yet"
        g.play(seconds=red_message.HOLD)                 # the look a second after its wait
        assert overflow.MESSAGES_FULL in over._line_said, over._line_said
        told = dict(red.told)
        s.world.clock += 20.0                            # the line is long gone
        g.play(seconds=1.0)
        s.gather._win({"feather": 1}, "", "ground")
        g.play(seconds=1.0)
        assert inside(worn) == 3 and red.told == told and on_the_screen() == ([], []), "it was read once: not for every thing"
        s.world.room_bits = kept
        quiet(g)


def test_without_the_red_messages_no_line_is_made_of_it():
    """FOUND 28 December 2026 (RUN by the second check of swarm 17): the new sentences went by red_message.say, which does not ask
    ALTA_RED_MESSAGES, and with the banner of ALTA_HUD_STATUS they came as the big message in the middle of the screen, where the
    refusals they stand for said nothing. The game's "Items have been dropped" is told as before this work."""
    calls, real = [], red_message.say

    def say(text, *a, **k):
        calls.append(text)
        return real(text, *a, **k)
    red_message.say = say
    try:
        with Started(**ON, ALTA_HUD_STATUS="banner,tier,gained,bars") as g:
            s, worn = g.server, wear(g)
            g.play(seconds=8.0)
            over, ours = overflow.now(), {overflow.SAY_MESSAGES, overflow.SAY_UNTIL, overflow.SAY_OUT, *(overflow.in_bag(c) for c in (True, False, None))}
            assert not red_message.on() and hud_status._now is not None
            calls.clear()
            kept, s.world.room_bits = s.world.room_bits, 0
            s.gather._win({"feather": 1}, "", "ground")  # the messages are full
            g.play(seconds=1.0)
            try:
                give.Giver.give(s.giver, "stone", 1.0)
                raise AssertionError("the messages took it")
            except ValueError as ex:
                why = ex
            s.world.room_bits = kept
            assert inside(worn) == 1
            g.play(seconds=overflow.REFUSED + 4.0)       # it comes out
            assert g.bag() == {"feather": 1}, g.bag()
            fill(g)
            s.gather._win({"animal_hide": 2}, "", "ground")      # the backpack is full
            g.play(seconds=1.0)
            assert inside(worn, "animal_hide") == 2
            over.drop({"stone": 2}, None, why)           # at the feet, for the messages
            g.play(seconds=1.0)
            assert calls == [overflow.DROPPED], calls
            assert not ours & set(hud_status._numbers), "none of it was a banner"
            quiet(g)
    finally:
        red_message.say = real


def test_at_the_feet_it_names_the_messages_too():
    """What the extra bag does not take lies at the feet. When that was for the messages, the game's "Inventory full" would be wrong."""
    lines, says, real, real_say = [], [], red_message.refused, red_message.say
    red_message.refused = lambda why, *a, **k: lines.append(str(why))
    red_message.say = lambda text, *a, **k: says.append(text) or True
    try:
        with Started(**ON, ALTA_RED_MESSAGES="1") as g:  # overflow.py tells its own line only with it
            s, worn = g.server, wear(g)
            g.play(seconds=4.0)
            over, boxes = overflow.now(), len(s.loot.boxes)
            says.clear()
            try:
                kept, s.world.room_bits = s.world.room_bits, 0
                give.Giver.give(s.giver, "stone", 1.0)
                raise AssertionError("the messages took it")
            except ValueError as ex:
                why = ex
            finally:
                s.world.room_bits = kept
            assert overflow.reason(why) == overflow.MESSAGES_FULL and overflow.reason("the backpack has no room") == overflow.BACKPACK_FULL
            over.drop({"stone": 2}, None, why)
            assert says == [overflow.SAY_MESSAGES, overflow.DROPPED] and not lines, (says, lines)
            s.world.clock += overflow.SAID
            over.drop({"stone": 1})
            assert says[2:] == [overflow.DROPPED] and lines == ["the backpack has no room"], (says, lines)
            g.play(seconds=1.0)
            assert len(s.loot.boxes) == boxes + 1 and not inside(worn, "stone") and not over.waits
    finally:
        red_message.refused, red_message.say = real, real_say


def test_what_a_saved_game_has_in_the_extra_bag_comes_out():
    """The owner's own save: feathers, hide and bone lie there from before."""
    with Started(**ON) as g:
        s, worn = g.server, wear(g)
        pouch = worn.pouch()
        pouch.slots.update({0: (99001, "feather", 7.0), 1: (99002, "bone", 4.0), 2: (99003, "sinew", 5.0), 3: (99004, "animal_fat", 2.0)})
        pouch.locked.add(3)
        g.say("/give sinew 3", 1.0)
        slot = next(n for n, row in s.world.bag.slots.items() if row[1] == "sinew")
        worn.stow(slot)
        assert inside(worn, "sinew") == 8 and pouch.by_hand == {"sinew"}
        saved = worn.dump()
        g.play(seconds=7.0)
        assert g.bag() == {"feather": 7, "bone": 4} and inside(worn, "sinew") == 8 and inside(worn, "animal_fat") == 2, (g.bag(), pouch.slots)
        assert all(row[0] in s.world.producer.entities for row in s.world.bag.slots.values())
        assert extra_count.count(s.world.bag, ("sinew",)) == 8
        assert "sinew" in worn.answer("/gear take 2")
        g.play(seconds=1.0)
        assert g.bag()["sinew"] == 8 and not pouch.by_hand
        assert all(row[0] in s.world.producer.entities for row in s.world.bag.slots.values()), "/gear take: the slot is not empty for the game"
        again = equipment.Equipment(inventory.Bag(()), rules=worn.rules, filters=worn.filters, items=worn.items)
        again.load(saved)
        assert again.pouch().by_hand == {"sinew"} and again.dump() == saved
        quiet(g)


def test_arrows_are_made_of_them():
    """Note 53: the crafting window counts the backpack alone."""
    with Started(**ON) as g:
        wear(g)
        g.say("/give wood 6", 1.0)
        g.say("/give feathers 2", 1.0)
        there = {key: sum(row[2] for row in g.server.world.bag.slots.values() if row[1] == key) for key in ("feather", "timber_base")}
        assert there == {"feather": 2, "timber_base": 6}
        assert "Making" in g.say("/craft arrows", 4.0) and g.bag().get("arrows_tier1", 0) >= 1, g.bag()


# --- where the game has them ------------------------------------------------------------------------------------------------------
def test_feathers_and_nests_lie_in_the_land():
    """READ: DCR_ResourceNode_Feather gives 1, DCR_ResourceNode_BirdNest 1 to 3 and an egg one time in five."""
    with Started(**ON) as g:
        s, worn = g.server, wear(g)
        places = foliage.load()
        if places is None:
            print("   no data/foliage_places.json: not looked at")
            return
        near = {key: [t for t in places.things if t.kind == "pick" and t.key == key and places.known(t.x, t.y)] for key in ("Feather", "BirdNest")}
        print("   known:", {k: len(v) for k, v in near.items()}, "feathers within 500 m of where note 53 was written:",
              sum(t.far(-297745.0, -184181.0) < 50_000.0 for t in near["Feather"]))
        assert len(near["Feather"]) > 1000 and len(near["BirdNest"]) > 20
        for key, least, most in (("Feather", 1, 1), ("BirdNest", 1, 3)):
            for thing in near[key][:4]:
                had = g.bag().get("feather", 0)
                s.world.player_moved((thing.x, thing.y, thing.z + 90.0))
                s.gather.pick(thing)
                g.play(seconds=2.0)
                assert least <= g.bag().get("feather", 0) - had <= most, (key, had, g.bag(), g.faults.lines)
        assert not worn.pouch().slots


def test_birds_give_them():
    """READ: the skinning tables: every bird 100 in 100, 1 or 2 (birds of prey 1 to 3)."""
    with Started(**ON) as g:
        s, _worn = g.server, wear(g)
        g.say("/give skinning_knife_t1", 1.0)
        for key, most in (("crow_stationary", 2), ("crow_flock_member", 2), ("gull_stationary", 2), ("vulture_stationary", 3), ("hawk_stationary", 3)):
            assert key in spawns.RECIPES, key
            x, y, z = s.world.player.position
            had = g.bag().get("feather", 0)
            thing = s.world.add_thing(spawns.Spawn(key, (x + 100.0, y, z)))
            g.play(seconds=0.5)
            s.combat._die(thing, "front")
            g.play(seconds=1.0)
            s.gather.skin(thing.number)
            g.play(seconds=3.0)
            assert 1 <= g.bag().get("feather", 0) - had <= most, (key, had, g.bag(), g.faults.lines)


def test_the_tables_name_them():
    tables = loot.data()["tables"]
    skins = gathering.data()["skinning"]
    assert tables["LootTable_ResourceNode_ConsolationFeather"]["all"][0]["item"] == "feather"
    assert any(row["item"] == "feather" for row in tables["LootTable_LootContainer_BirdsNest"]["one"])
    assert "LootTable_Skinning_Generic_Bird" in str(skins)


if __name__ == "__main__":
    import traceback
    part, wrong = (sys.argv[1:] or [""])[0], 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and part in name:
            try:
                test()
                print("ok  ", name)
            except Exception:  # noqa: BLE001
                wrong += 1
                print("FAIL", name)
                traceback.print_exc()
    sys.exit(1 if wrong else 0)
