"""Things between the backpack and an open chest, both ways (ds/world/loot_drag.py: ALTA_LOOT_DRAG, ALTA_LOOT_DRAG_SOUND), in the
whole server with a stand-in game: F, the rows of the list window, and the game's own drag requests as it writes them; a full
backpack, a locked stack, the save and a rejoin, and the switch off. Standalone: `python tests/test_loot_drag.py [part of a name]`.
`python tests/test_loot_drag.py digest [absent]` prints the digest of one visit with the switches off (see the last test)."""
import math
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_item_moves import CONTAINER, action, read_shot                  # noqa: E402
from tests.test_loot_window import BASE, HOLDS, MONEY, WHAT, Chests, full       # noqa: E402
from tests.test_lost_gear import cash, click, names, tap                        # noqa: E402
from tests.test_rejoin import Clock                                             # noqa: E402
from tests.test_world_start import KEPT, One                                    # noqa: E402
from ds.world import hooks, loot_drag as D, loot_window as LW, shop_window as W  # noqa: E402

ON = {"ALTA_LOOT_DRAG": "1", "ALTA_LOOT_DRAG_SOUND": "1", "ALTA_RED_MESSAGES": "1"}
ROWS = ["7 Stone", "$5.00", "2 Potato", D.PUT_IN, "Loot & Close"]


def give(c, *what):
    for text in what:
        assert not c.g.say(f"/give {text}", 1.0).startswith("Not"), text


def slot(c, key):
    return next(n for n, (_, k, _) in sorted(c.s.world.bag.slots.items()) if k == key)


def total(c, key):
    """All of it, wherever it lies: nothing may be lost or made."""
    return c.bag().get(key, 0) + sum(n for b in c.s.loot.boxes.values() for k, n in (b.holds or {}).items() if k == key)


def looted(c):
    return sorted((f["item"], f["count"]) for w, f in c.told if w == "loot")


def test_put_in_by_the_list_and_loot_and_close_takes_all():
    with Chests(**ON) as c:
        give(c, "stone 12", "potato 4", "timber_base 3")
        potato = slot(c, "potato")
        c.s.world.bag.locked.add(potato)                 # the player's lock: it stays out of the list
        before, box = cash(c.s), c.chest()
        tap(c.g)
        assert c.open() and names() == ROWS, names()
        assert type(W._now.page) is D.page(c.s.loot.window) and W._now.page.hint.startswith("Right click: take it")
        c.g.play(seconds=0.6)
        click(c.g, D.PUT_IN)
        assert c.open() and W._now.page.title() == "Into: Hideout Stash" and W._now.page.hint == "Right click: put it in. F: back"
        assert names() == [D.PUT_ALL, "12 Stone", "3 Wood", D.BACK], names()
        assert not [n for n in names() if "Potato" in n], "what is locked is not offered"
        c.g.play(seconds=0.6)
        click(c.g, "12 Stone")
        assert "stone" not in c.bag() and box.holds["stone"] == 19 and box.put_in == {"stone": 12}
        assert c.open() and c.s.loot.window.mine(), "it is still the loot window's own"
        c.g.play(seconds=0.6)
        click(c.g, D.BACK)
        assert names() == ["19 Stone", "$5.00", "2 Potato", D.PUT_IN, "Loot & Close"], names()
        assert not looted(c) and not c.said
        c.g.play(seconds=0.6)
        click(c.g, "Loot & Close", W.LEFT_CLICK)
        assert not c.open()
        c.g.play(seconds=2.5)
        assert c.bag() == {"stone": 19, "potato": 6, "timber_base": 3} and cash(c.s) == before + 5, c.bag()
        assert looted(c) == [(MONEY, 5), ("potato", 2), ("stone", 7)], "what was put in is not looted again"
        assert c.number not in c.s.loot.boxes and c.s.world.bag.locked == {potato}
        c.fine()
    print("the list: put in, back, Loot & Close takes all, nothing lost or made: OK")


def test_everything_at_once_the_hand_and_a_full_box():
    with Chests(**ON) as c:
        give(c, "stone 12", "potato 4", "timber_base 3")
        bag = c.s.world.bag
        held = bag.slots[slot(c, "timber_base")][0]
        bag.in_hands = lambda: [held]
        box = c.chest()
        tap(c.g), c.g.play(seconds=0.6)
        click(c.g, D.PUT_IN), c.g.play(seconds=0.6)
        assert names() == [D.PUT_ALL, "4 Potato", "12 Stone", D.BACK], names()
        c.heard.clear()
        click(c.g, D.PUT_ALL)
        assert c.bag() == {"timber_base": 3} and box.holds == {"stone": 19, MONEY: 5, "potato": 6}, (c.bag(), box.holds)
        assert [n for n, _ in c.heard] == [D.DEPOSIT_ALL], c.heard
        assert names() == ["You have nothing for it", D.BACK], names()
        # a box takes so many stacks and no more
        del bag.in_hands
        c.g.play(seconds=0.6), click(c.g, D.BACK), c.g.play(seconds=0.6), click(c.g, D.PUT_IN)
        assert names() == ["3 Wood", D.BACK], names()
        real, D.SLOTS = D.SLOTS, len(D.BoxSlots(box).slots)
        try:
            c.g.play(seconds=0.6)
            click(c.g, "3 Wood")
            assert c.bag() == {"timber_base": 3} and "timber_base" not in box.holds, "it is full: the wood stays in the backpack"
            assert "is full" in W._now.note, W._now.note
        finally:
            D.SLOTS = real
        # walking away closes it and leaves all where it is
        x, y, z = c.s.world.player.position
        assert c.s.world.move_player((x - 2000, y, z))
        c.g.play(seconds=1.0)
        assert not c.open() and box.holds == {"stone": 19, MONEY: 5, "potato": 6} and c.number in c.s.loot.boxes
        try:
            c.s.loot.window.drag.put(box, ["timber_base"])
            raise AssertionError("put in from afar")
        except ValueError as ex:
            assert "out of reach" in str(ex)
        c.fine()
    print("everything at once, not what is in the hand, a full box, out of reach: OK")


# --- the game's own requests (READ: DR_Component_ItemContainer, exits 0, 5 and 7), written as the game writes them ---
def move(c, source, at, dest, to, mode=0):
    """A drag from slot `at` of `source` dropped on slot `to` of `dest` (None: onto the list). -> the ledger changed."""
    c.n = getattr(c, "n", 0) + 1
    w = action(c.n, 9, CONTAINER, 5, 5 if to is not None else 7, "Move", [
        ("entity", c.s.body_entity_id), ("entity", source), ("entity", dest), ("optional", at), ("optional", to),
        ("number", mode)], (dest, 4, 23))
    done = c.s.item_moves.feed(read_shot(w))
    c.g.play(seconds=1.0)
    return done


def right_click(c, container, at):
    c.n = getattr(c, "n", 0) + 1
    w = action(c.n, 9, CONTAINER, 5, 0, "PrimaryAction", [("entity", c.s.body_entity_id), ("number", at)], (container, 4, 23))
    done = c.s.item_moves.feed(read_shot(w))
    c.g.play(seconds=1.0)
    return done


def test_the_games_drags_in_every_direction():
    with Chests(**ON, ALTA_ITEM_DROP="1") as c:
        give(c, "stone 12", "timber_base 3")
        bag, pack = c.s.world.bag, c.s.world.bag.backpack_id
        before, box = cash(c.s), c.chest()
        tap(c.g)
        assert c.open()
        chest = c.number
        view = lambda: {n: (k, n_) for n, (_, k, n_) in D.BoxSlots(box).slots.items()}     # noqa: E731
        assert view() == {0: ("stone", 7), 1: (MONEY, 5), 2: ("potato", 2)}
        stone, wood = slot(c, "stone"), slot(c, "timber_base")
        # loot -> backpack, onto a stack of the same kind
        assert move(c, chest, 0, pack, stone) and bag.slots[stone][2] == 19 and "stone" not in box.holds
        assert looted(c) == [("stone", 7)]
        # backpack -> the box (the list, no slot): the whole stack
        assert move(c, pack, stone, chest, None) and "stone" not in c.bag() and box.holds["stone"] == 19
        # with Shift: half of it comes back; it lies where the backpack has room
        assert view()[2] == ("stone", 19)
        assert move(c, chest, 2, pack, 20, mode=1) and c.bag()["stone"] == 10 and box.holds["stone"] == 9
        assert looted(c) == [("stone", 7)], "his own stone is no loot"
        # backpack -> onto a slot of the box with something else in it: they change places (whole stacks)
        assert view()[1] == ("potato", 2)
        assert move(c, pack, wood, chest, 1), c.g.faults.lines
        assert c.bag() == {"stone": 10, "potato": 2} and box.holds == {MONEY: 5, "stone": 9, "timber_base": 3}, (c.bag(), box.holds)
        # loot -> onto a slot of the backpack with something else in it: they change places too
        potato = slot(c, "potato")
        assert view()[2] == ("timber_base", 3)
        assert move(c, chest, 2, pack, potato)
        assert c.bag() == {"stone": 10, "timber_base": 3} and box.holds == {MONEY: 5, "stone": 9, "potato": 2}
        # a part of a stack never changes places with another thing; the words have no slot's number in them
        assert not move(c, chest, 1, pack, slot(c, "timber_base"), mode=1) and box.holds["stone"] == 9
        assert c.said[-1] == "Something else lies there", c.said
        # a right click in the box takes that stack (READ: Take); money goes to the purse
        assert right_click(c, chest, 0) and cash(c.s) == before + 5 and MONEY not in box.holds
        assert right_click(c, chest, 1) and c.bag()["potato"] == 2 and "potato" not in box.holds
        for key in ("stone", "potato", "timber_base"):
            assert total(c, key) == {"stone": 19, "potato": 2, "timber_base": 3}[key], key
        # a thing in the box is neither dropped out of it nor locked there: nothing is made twice
        many = len(c.s.world.things)
        for inner, members, asset, source in (
                ("Drop", [("entity", c.s.body_entity_id), ("entity", chest), ("number", 0), ("number", 0)], "DR_PlayerBody_HUD",
                 (c.s.body_entity_id, 4, 62)),
                ("SoftLock", [("entity", c.s.body_entity_id), ("number", 0), ("bool", True)], CONTAINER, (chest, 4, 23))):
            c.n += 1
            assert not c.s.item_moves.feed(read_shot(action(c.n, 9, asset, 5, 0 if inner == "Drop" else 4, inner, members, source)))
        assert len(c.s.world.things) == many and box.holds == {"stone": 9} and not bag.locked
        # what is wrong changes nothing: an empty slot, a box that is not open, a full backpack
        assert not move(c, chest, 7, pack, None) and not move(c, chest, 0, chest, 1) and not move(c, chest + 1, 0, pack, None)
        back = full(c)
        try:
            assert not move(c, chest, 0, pack, None) and box.holds == {"stone": 9}
            assert c.said and c.said[-1] == LW.FULL, c.said
            wood = slot(c, "timber_base")
            assert not move(c, pack, wood, chest, 0, mode=1), "half a stack onto another thing"
            assert bag.slots[wood][2] == 3 and box.holds == {"stone": 9} and not getattr(box, "put_in", {}).get("timber_base")
        finally:
            back()
        x, y, z = c.s.world.player.position
        assert c.s.world.move_player((x - 2000, y, z))
        c.g.play(seconds=1.0)
        assert not c.open() and not move(c, chest, 0, pack, None) and box.holds == {"stone": 9}, "walked away: no container any more"
        c.fine()
    print("the game's requests: out, in, onto a stack, changing places, Shift, a right click, and every refusal: OK")


def test_off_no_row_no_hook_and_the_requests_are_refused():
    with Chests() as c:
        give(c, "stone 12")
        box = c.chest()
        tap(c.g)
        assert c.open() and names() == [r for r in ROWS if r != D.PUT_IN], names()
        assert D.page(c.s.loot.window) is None and type(W._now.page) is LW._page()
        assert not hasattr(c.s.loot.window, "drag")
        items = c.s.item_moves
        for name in ("move", "_container", "use", "lock", "drop"):
            now = getattr(items, name)
            assert not isinstance(now, hooks.Hooks) or not [n for n in now.names() if "loot" in n or "lock" in n], (name, now)
        pack = c.s.world.bag.backpack_id
        assert not move(c, c.number, 0, pack, None) and not move(c, pack, slot(c, "stone"), c.number, None)
        assert box.holds == HOLDS and c.bag() == {"stone": 12} and not hasattr(box, "put_in")
        assert D.found(box, "stone", 7.0) == 7.0, "the loot window counts as before"
        c.fine()
    with Chests(how="0", **ON) as c:                       # without the loot window there is nothing to hang on
        assert c.s.loot.window is None or not hasattr(c.s.loot.window, "drag")
        assert not isinstance(c.s.item_moves.move, hooks.Hooks)
    print("without the switch: the window as before, no hook, the box is no container: OK")


def _saved(name, **env):
    """Put in, the server stops, a new one loads; they leave and come again: the things are in the box, once."""
    on = {**BASE, "ALTA_TRADE": "1", "ALTA_LOOT_WINDOW": "all", "ALTA_SOUNDS": "0", "ALTA_LOOT_SOUNDS": "0", **ON, **env}
    place = None

    def at_the_box(v):
        v.play(seconds=0.5)
        number = next(n for n, t in v.world.things.items() if n in v.s.loot.boxes and math.dist(t.place[:2], place[:2]) < 1)
        x, y, z = v.world.things[number].place
        assert v.world.move_player((x - 150, y, z))
        v.play((x - 150, y, z), seconds=1.0)
        return number, v.s.loot.boxes[number]

    def bag_of(v):
        out = {}
        for _, key, n in v.world.bag.slots.values():
            out[key] = out.get(key, 0) + n
        return out

    with Clock() as clock:
        v = One(name, clock, **on)
        v.join()
        v.s._command("/clearinventory"), v.play(seconds=1.0)
        v.s._command("/give stone 12"), v.play(seconds=1.5)
        x, y, z = v.world.player.position
        place = (x + 900, y, z)
        v.s.loot.add_box("chest_hideout_stash", place)
        number, box = at_the_box(v)
        v.s.loot.open(number)
        v.play(seconds=0.5)
        assert v.s.loot.window.mine() and box.holds, "the window is open"
        had = dict(box.holds)
        assert "12 Stone" in v.s.loot.window.drag.put(box, ["stone"]) and "stone" not in bag_of(v)
        want = had.get("stone", 0) + 12
        assert box.holds["stone"] == want
        assert v.s.keeper.close(), v.s.keeper.error
        row = next(r for r in v.file["local_world"]["containers"] if math.dist(r["place"][:2], place[:2]) < 1)
        assert row["holds"]["stone"] == want and not [r for r in v.file["players"]["1"]["bag"] if r[1] == "stone"], row
    with Clock() as clock:
        v = One(name, clock, **on)
        v.join(place=False, seconds=3.0)
        for _ in range(2):                                   # loaded; and left and come again
            number, box = at_the_box(v)
            assert box.holds["stone"] == want and "stone" not in bag_of(v), (box.holds, bag_of(v))
            v.leave()
            v.join(place=False, seconds=3.0)
        number, box = at_the_box(v)
        v.s.loot.open(number)
        v.play(seconds=0.6)
        assert v.s.loot.window.mine()
        v.s.loot.window.take_all()
        v.play(seconds=4.0)
        assert bag_of(v).get("stone") == want and number not in v.s.loot.boxes, (bag_of(v), box.holds)
        v.leave()
        assert sum(r[2] for r in v.file["players"]["1"]["bag"] if r[1] == "stone") == want
        assert not [r for r in v.file["local_world"]["containers"] if math.dist(r["place"][:2], place[:2]) < 1]
        assert v.s.world_errors == 0


def test_with_all_that_the_owner_has_on():
    """Every switch of run_everything.bat and the five of this swarm: the lock, the chest, in and out.
    How many rows the window has room for is not the same in every run: each outcome is played to its end."""
    import re
    from tests.test_item_moves import lock
    from tests.test_lost_gear import go_to
    from tests.test_move_player import up
    from tests.test_rejoin import view_call
    from tests.test_trade_play import Started
    text = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "switches/base_switches.bat"),
                encoding="utf-8", errors="replace").read()
    env = dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', text, re.M))
    env.pop("ALTA_SAVE", None)
    assert env.get("ALTA_SHOP_WINDOW") == "buy", "the start file has the list window"
    env["ALTA_LOOT_WINDOW"] = "all"                          # off in the start file since 25 December (the player's report)
    mine = {**ON, "ALTA_ITEM_LOCK_SOUND": "1", "ALTA_START_KIT": "test"}
    with Started(**{**env, **mine}) as g:
        s = g.server
        g.game.call(*view_call(*up(s.world.player.position)))
        g.say("/clearinventory", 1.0)
        for what in ("stone 12", "potato 4"):
            assert not g.say(f"/give {what}", 1.0).startswith("Not"), what
        bag = s.world.bag
        at = lambda key: next(n for n, (_, k, _) in sorted(bag.slots.items()) if k == key)      # noqa: E731
        count = lambda key: sum(n for _, k, n in bag.slots.values() if k == key)                  # noqa: E731
        assert hooks.on(s.item_moves, "use").names()[0] == "loot drag: take"
        stone = at("stone")
        assert s.item_moves.feed(read_shot(lock(1, 9, stone, True, who=s.body_entity_id))) and bag.locked == {stone}
        x, y, z = s.world.player.position
        number = None
        for other in [None] + sorted(s.world.things, reverse=True)[:6]:     # the world is full with all that: a thing makes way
            if other is not None:
                s.world.remove_thing(other)
            try:
                number = s.loot.add_box("chest_small", (x + 900, y, z))
                break
            except ValueError:
                continue
        assert number is not None, "no room for a chest even with six things gone"
        g.play(seconds=0.5)
        go_to(g, number)
        tap(g), g.play(seconds=1.0)
        box = s.loot.boxes.get(number)
        room = W._now._room() if W._now is not None else 0

        def find(word):
            """The row with this word; "More >" turns to it where the window has room for few rows."""
            for _ in range(12):
                got = [n for n in names() if word in n]
                if got:
                    return got[0]
                click(g, "More >"), g.play(seconds=0.6)
            raise AssertionError((word, names()))
        if W._now is not None and W._now.open and W._now.page.left_out:
            # the things and "Loot & Close" fill the window exactly (the room moves from second to second): the row is not
            # there, no thing made way for it, and the heading says why
            assert "Loot & Close" in names() and D.PUT_IN not in names() and "More >" not in names(), names()
            assert W._now.page.hint == D.LEFT_OUT
            had = dict(box.holds)
            g.play(seconds=0.6)
            click(g, "Loot & Close", W.LEFT_CLICK), g.play(seconds=6.0)
            left = (s.loot.boxes[number].holds if number in s.loot.boxes else {}).get("potato", 0)
            assert count("potato") + left == had.get("potato", 0) + 4, "nothing went in, nothing was lost"
            shown = f"the window, room for {room} rows: the row was left out and the heading said so"
        elif W._now is not None and W._now.open:
            assert "Loot & Close" in names(), names()
            had = dict(box.holds)
            g.play(seconds=0.6)
            click(g, find(D.PUT_IN)), g.play(seconds=0.6)
            assert W._now.page.title().startswith("Into: ") and D.BACK in names(), names()
            click(g, find("Potato")), g.play(seconds=0.6)
            assert count("potato") == 0 and box.holds["potato"] == had.get("potato", 0) + 4
            seen = set()
            for _ in range(6):                               # every row of the put page: the locked stone is not among them
                seen |= set(names())
                if "More >" not in names():
                    break
                click(g, "More >"), g.play(seconds=0.6)
            assert not [n for n in seen if "Stone" in n], seen
            click(g, D.BACK), g.play(seconds=0.6)
            click(g, "Loot & Close", W.LEFT_CLICK), g.play(seconds=6.0)
            left = (s.loot.boxes[number].holds if number in s.loot.boxes else {}).get("potato", 0)
            assert count("potato") + left == had.get("potato", 0) + 4, "none lost, none made"
            shown = f"the window, room for {room} rows"
        else:                                                # too much is around for the rows: F gave all at once
            assert W._now is None or not W._now.open
            shown = "no room for the rows, all at once"
        assert count("stone") >= 12 and stone in bag.locked
        bad = [x for x in g.faults.lines if "LOOT DRAG" in x or "ITEM LOCK" in x or "LOOT WINDOW] no window" in x
               or "could not" in x and ("ITEM" in x or "LOOT" in x)]
        assert not bad and not s.world_errors, bad
    print(f"with everything the owner has on ({shown}): OK")


def test_saved_stopped_loaded_and_joined_again():
    _saved("drag_new", ALTA_SAVE_WORLD="1")          # the boxes are in the save with this, or with a kept world
    print("what was put in: saved, loaded, joined again, taken back once: OK")


def test_the_same_in_a_kept_world():
    _saved("drag_kept", **KEPT)
    print("what was put in: the same in a kept world: OK")


# --- what the checker of swarm 12 found (emulator_out/swarm12/check6/attack1.py), each as a test --------------------
TWO = [{"item": "stone", "count": 7, "extras": {}}, {"item": "potato", "count": 2, "extras": {}}]
FIVE = TWO + [{"item": "timber_base", "count": 3, "extras": {}}, {"item": "cloth", "count": 1, "extras": {}},
              {"item": MONEY, "count": 5, "extras": {}}]


def shown(room, what, **env):
    """F at a chest of `what` while the messages have room for `room` rows. -> (every page's rows, the heading, the note)."""
    with Chests(what=what, **env) as c:
        real, W.Window._room = W.Window._room, lambda self: room
        try:
            c.chest()
            tap(c.g)
            assert c.open(), "the window is open"
            pages = [names()]
            for _ in range(8):
                if "More >" not in names():
                    break
                c.g.play(seconds=0.6), click(c.g, "More >")
                pages.append(names())
            return pages, W._now.page.hint, W._now.note
        finally:
            W.Window._room = real


def test_the_row_never_takes_the_place_of_a_thing():
    # they fill the window exactly: the same rows as without the switch, and the heading says why the row is not there
    off, on = shown(3, TWO), shown(3, TWO, **ON)
    assert off[0] == on[0] == [["7 Stone", "2 Potato", "Loot & Close"]], (off, on)
    assert (off[1], on[1]) == (D.TAKE_HINT, D.LEFT_OUT) and len(D.LEFT_OUT) <= W.NOTE_LETTERS
    # fewer things than rows: it stands under them
    assert shown(3, TWO[1:], **ON)[:2] == ([["2 Potato", D.PUT_IN, "Loot & Close"]], D.TAKE_HINT)
    # "More >" stands there without it too: the first rows are the same and it is the last one behind it
    off, on = shown(3, list(WHAT)), shown(3, list(WHAT), **ON)
    assert off[0][0] == on[0][0] == ["7 Stone", "More >", "Loot & Close"], (off, on)
    assert [page[0] for page in on[0]] == ["7 Stone", "$5.00", "2 Potato", D.PUT_IN] and on[1] == D.TAKE_HINT, on
    assert [page[0] for page in off[0]] == ["7 Stone", "$5.00", "2 Potato"], off
    # room for two rows: as without the switch, with the window's own words for it
    off, on = shown(2, TWO[1:]), shown(2, TWO[1:], **ON)
    assert off[0] == on[0] == [["2 Potato", "Loot & Close"]] and on[2].startswith("Too much is around you"), (off, on)
    off, on = shown(2, TWO), shown(2, TWO, **ON)
    assert off[0][0] == on[0][0] == ["7 Stone", "More >"], (off, on)
    # where "Loot & Close" stands twice, its upper one makes way: every thing is still there
    off, on = shown(7, FIVE), shown(7, FIVE, **ON)
    things = ["7 Stone", "2 Potato", "3 Wood", "1 Cloth", "$5.00"]
    assert off[0] == [["Loot & Close", *things, "Loot & Close"]], off
    assert on[0] == [[*things, D.PUT_IN, "Loot & Close"]] and on[1] == D.TAKE_HINT, on
    print("the row to put in never takes a thing's place; left out, the heading says so: OK")


def test_with_room_for_one_row_the_way_back_is_that_row():
    """FOUND 25 December with every line of the start file on: the messages had room for ONE row, the page "Into:" had nothing
    left to put in, and its one row was the sentence "You have nothing for it": no way back was to be seen."""
    for room, want in ((1, [D.BACK]), (3, ["You have nothing for it", D.BACK])):
        with Chests(what=TWO, **ON) as c:
            real = W.Window._room
            try:
                c.chest()
                tap(c.g)
                assert c.open()
                c.g.say("/clearinventory", 1.0)
                click(c.g, D.PUT_IN)
                assert names() == ["You have nothing for it", D.BACK], names()
                W.Window._room = lambda self, room=room: room        # the room moves from second to second
                W._now.fill()
                assert names() == want, (room, names())
            finally:
                W.Window._room = real
    print("one row of room: the way back is that row; more room: the sentence and the way back: OK")


def test_f_on_the_put_page_goes_back_and_takes_nothing():
    with Chests(**ON) as c:
        give(c, "stone 12")
        box = c.chest()
        assert hooks.on(c.s.loot.window, "key").names() == ["loot drag: F on the put page"]
        tap(c.g), c.g.play(seconds=0.6)
        click(c.g, D.PUT_IN), c.g.play(seconds=0.6)
        click(c.g, "12 Stone"), c.g.play(seconds=0.6)
        assert W._now.page.putting and box.holds["stone"] == 19 and W._now.page.hint == D.PUT_HINT
        tap(c.g)                                             # F on "Into:": back, and nothing comes out
        c.g.play(seconds=3.0)
        assert c.open() and not W._now.page.putting and c.s.loot.window.mine(), "the window is still open"
        assert names() == ["19 Stone", "$5.00", "2 Potato", D.PUT_IN, "Loot & Close"], names()
        assert not c.bag() and box.holds == {"stone": 19, MONEY: 5, "potato": 2} and c.number in c.s.loot.boxes
        assert W._now.page.hint == D.TAKE_HINT
        tap(c.g)                                             # F on the first page: all of it, as before
        c.g.play(seconds=3.0)
        assert not c.open() and c.bag() == {"stone": 19, "potato": 2} and c.number not in c.s.loot.boxes
        assert looted(c) == [(MONEY, 5), ("potato", 2), ("stone", 7)]
        c.fine()
    print("F on the page 'Into:' goes back and takes nothing; F on the first page takes all: OK")


def test_a_box_is_full_for_every_kind():
    """The checker's fault: more of a kind that lay in the box went in without end."""
    with Chests(what=TWO[:1], **ON) as c:
        give(c, "stone 12", "potato 4")
        bag, pack = c.s.world.bag, c.s.world.bag.backpack_id
        box = c.chest()
        tap(c.g), c.g.play(seconds=0.6)
        real = D.SLOTS, D._most
        D.SLOTS, D._most = 1, lambda key: 10.0               # one place, ten to a stack
        try:
            assert D.stacks(box) == 1 and D.room_for(box, "stone") == 3 and D.room_for(box, "potato") == 0
            drag = c.s.loot.window.drag
            said = drag.put(box, ["stone", "potato"])        # what tops up the stack goes in, the rest stays
            assert said == "Into Hideout Stash: 3 Stone. It is full now.", said
            assert box.holds == {"stone": 10} and c.bag() == {"stone": 9, "potato": 4} and box.put_in == {"stone": 3}
            try:
                drag.put(box, ["stone", "potato"])
                raise AssertionError("more went into a full box")
            except ValueError as ex:
                assert str(ex) == "The box is full: it stays with you", ex
            c.said.clear()
            assert not move(c, pack, slot(c, "stone"), c.number, None) and not move(c, pack, slot(c, "potato"), c.number, 0)
            assert box.holds == {"stone": 10} and c.bag() == {"stone": 9, "potato": 4} and c.said == ["The box is full: it stays with you"] * 2, c.said
            assert total(c, "stone") == 19 and total(c, "potato") == 4
            box.holds["stone"] = 7.0                         # three are taken away by hand. A drag: as much as there is room for
            assert move(c, pack, slot(c, "stone"), c.number, None) and box.holds == {"stone": 10} and c.bag()["stone"] == 6
        finally:
            D.SLOTS, D._most = real
        c.fine()
    print("a full box takes no more of any kind; what tops up a stack goes in, the rest stays: OK")


def test_a_locked_stack_is_not_swapped_away_and_a_worn_tool_keeps_its_wear():
    from ds.world import inventory, loot as L
    with Chests(**ON) as c:
        give(c, "timber_base 3")
        bag, pack = c.s.world.bag, c.s.world.bag.backpack_id
        box = c.chest()
        tap(c.g)
        wood = slot(c, "timber_base")
        bag.locked.add(wood)
        c.said.clear()
        assert not move(c, c.number, 0, pack, wood), "stone out of the box onto the locked wood"
        assert bag.slots[wood][1:] == ("timber_base", 3) and bag.locked == {wood} and box.holds == HOLDS, (bag.slots, box.holds)
        assert c.said == ["That is locked or in your hand"], c.said
        bag.locked.clear()
        # how worn a tool is: the box knows it for ONE of a kind, so a second one is refused while wear is counted
        tool = next(k for k in inventory.ITEMS if "axe" in k and D._most(k) == 1)
        give(c, f"{tool} 1", f"{tool} 1")
        mine = [n for n, (_, k, _) in sorted(bag.slots.items()) if k == tool]
        assert len(mine) == 2

        class Wear:
            state = {bag.slots[mine[0]][0]: {"now": 5.0}, bag.slots[mine[1]][0]: {"now": 9.0}}
            most = staticmethod(lambda key: 10.0)
        real, L.wear_keeper = L.wear_keeper, lambda world: Wear
        try:
            drag = c.s.loot.window.drag
            said = drag.put(box, [tool])
            assert said.endswith("The rest stays with you."), said
            assert box.holds[tool] == 1 and box.extras[tool]["worn"] == 0.5 and [n for n in mine if n in bag.slots] == [mine[1]]
            c.said.clear()
            assert not move(c, pack, mine[1], c.number, None) and c.said == ["It holds one of these already"], c.said
        finally:
            L.wear_keeper = real
        assert drag.put(box, [tool]) and box.holds[tool] == 2, "without wear nothing is lost: both lie in it"
        c.fine()
    print("a locked stack is not swapped into the box; a second worn tool of a kind is refused: OK")


# --- a gun keeps its mods in a chest. FOUND 28 December 2026 (RUN by the recheck of swarm 17): after a closing they were gone ---
GUN = "shotgun_double_barrel"
MODS = {"ALTA_WEAPON_MODS": "1", "ALTA_ITEM_QUALITY": "craft,loot"}


def fit(c, at, quality=0):
    """The gun in this slot of the backpack gets a mod that fits it, and this quality. -> (the thing, [the mod])."""
    from ds.world import gear, weapon_mods
    thing = c.s.world.bag.slots[at][0]
    if quality:
        gear.put_back(thing, GUN, {"q": quality})
    mod = sorted(m for m in weapon_mods.mods() if not weapon_mods.why_not(GUN, [], m, weapon_mods._own(thing)))[0]
    weapon_mods._active.on[thing] = [mod]
    return thing, [mod]


def guns(c):
    """[(quality, mods)] of the guns in the backpack, sorted."""
    from ds.world import gear, weapon_mods
    return sorted((gear.record(e, GUN).get("q", 0), weapon_mods._active.on.get(e) or []) for e, k, _ in c.s.world.bag.slots.values() if k == GUN)


def test_a_gun_keeps_its_mods_in_a_chest_over_a_closing():
    """In, closed, opened, out: with the owner's settings for quality, mods and wear, in the game's own window. Without the mods written
    down beside the kind (D._mods_of giving nothing: the behaviour before 28 December) this fails at the line that looks at the gun
    that came out, with [(2, [])]; what the save holds is looked at only after it."""
    import copy
    import json
    from tests.test_loot_panel import Boxes
    from ds.world import loot_panel as P
    with Boxes(**MODS, ALTA_DURABILITY="1") as c:
        give(c, GUN)
        bag = c.s.world.bag
        thing, mods = fit(c, slot(c, GUN), 2)
        box = c.chest()
        assert c.f() and right_click(c, bag.backpack_id, slot(c, GUN)), c.said
        assert GUN not in c.bag() and box.holds[GUN] == 1
        written = copy.deepcopy(box.extras.get(GUN, {}).get(D.FITTED))      # looked at below: first what the player gets
        assert c.click(P.CLOSE) and not c.open()
        c.g.play(seconds=3.0)                            # the things of the closed box have left the game
        assert c.f(), "opened again"
        assert right_click(c, P._now.container, c.at(GUN)), c.said
        assert bag.slots[slot(c, GUN)][0] != thing, "another thing of the game shows it now"
        assert guns(c) == [(2, mods)] and GUN not in box.holds, (guns(c), box.holds)
        assert D.FITTED not in box.extras.get(GUN, {}), "written down once, used once"
        assert written and len(written) == 1 and written[0][1] == mods and json.loads(json.dumps(written)) == written, ("the save can hold it", written)
        c.fine()
    print("a gun with a mod in a chest, closed, opened, taken out: it has its mod and its quality: OK")


def test_of_two_guns_in_a_chest_each_keeps_its_own():
    """An Epic one without mods and a plain one with a mod: no mod is lost, none is there twice, and none is on the wrong gun."""
    from tests.test_loot_panel import Boxes, move as drop_on
    from ds.world import gear, loot_panel as P, weapon_mods
    for mod_first in (False, True):
        with Boxes(**MODS, ALTA_EQUIPMENT="1") as c:     # without ALTA_DURABILITY: with it a chest takes one of a kind
            give(c, GUN, GUN)
            bag, pack = c.s.world.bag, c.s.world.bag.backpack_id
            one, two = [n for n, row in sorted(bag.slots.items()) if row[1] == GUN]
            best = bag.slots[one][0]
            gear.put_back(best, GUN, {"q": 3})
            plain, mods = fit(c, two)
            want = [(0, mods), (3, [])]
            assert guns(c) == want
            c.chest()
            assert c.f(), c.said
            for at in ((two, one) if mod_first else (one, two)):
                assert right_click(c, pack, at), c.said
            # while it is open each tile is the thing itself: the bare one comes bare, though a mod is written down for its kind
            tiles = {stack.entity: n for n, stack in P._now.stacks().items()}
            assert right_click(c, P._now.container, tiles[best]) and guns(c) == [(3, [])], guns(c)
            # they change places (READ: MoveSlot with AllowSwap), twice: the mod goes out with its gun and in again with it
            tiles = {stack.entity: n for n, stack in P._now.stacks().items()}
            assert drop_on(c, P._now.container, tiles[plain], pack, slot(c, GUN)) and guns(c) == [(0, mods)], (guns(c), c.said)
            tiles = {stack.entity: n for n, stack in P._now.stacks().items()}
            assert drop_on(c, P._now.container, tiles[best], pack, slot(c, GUN)) and guns(c) == [(3, [])], (guns(c), c.said)
            assert right_click(c, pack, slot(c, GUN)) and not guns(c) and c.box.holds[GUN] == 2, c.said
            # closed and opened: the things are new, and what is written down says which is which
            assert c.click(P.CLOSE) and not c.open()
            c.g.play(seconds=3.0)
            assert c.f(), "opened again"
            assert right_click(c, P._now.container, c.at(GUN)) and len(guns(c)) == 1 and guns(c)[0] in want, guns(c)
            assert right_click(c, P._now.container, c.at(GUN)) and guns(c) == want, guns(c)
            assert len([e for e, have in weapon_mods._active.on.items() if have and e in {row[0] for row in bag.slots.values()}]) == 1
            c.fine()
    print("two guns of a kind in a chest, one with a mod: each comes out as it went in, open or closed between: OK")


def test_the_chests_own_gun_does_not_get_the_mods_of_mine():
    """Two parts. THE FIRST IS A GUARD, NO PROOF of the repair of 28 December: while the window stays open my gun is the same thing of the
    game and its mods hang on its number, so this part passes on the behaviour before it too (RUN by the third check of swarm 17, with
    D._mods_of giving nothing). What it guards is the choice of Drag.fitted among the rows that are written down: the chest's own gun,
    taken out first, must leave my row alone (a fitted that gives the first row to the first gun fails here).
    THE SECOND fails on the behaviour before: over a closing both guns come out as new things, and only what is written down says that
    one of them has mods. Mine is Rare, the chest's own plain: without the rows it ends with a Rare gun without mods."""
    from tests.test_loot_panel import Boxes
    from ds.world import loot_panel as P
    with Boxes(what=[{"item": GUN, "count": 1, "extras": {}}], **MODS, ALTA_EQUIPMENT="1") as c:
        give(c, GUN)
        bag = c.s.world.bag
        mine, mods = fit(c, slot(c, GUN))
        c.chest()
        assert c.f() and right_click(c, bag.backpack_id, slot(c, GUN)) and c.box.holds[GUN] == 2, c.said
        its = next(n for n, stack in P._now.stacks().items() if stack.entity != mine)
        assert right_click(c, P._now.container, its) and guns(c) == [(0, [])], guns(c)
        assert right_click(c, P._now.container, c.at(GUN)) and guns(c) == [(0, []), (0, mods)], guns(c)
        c.fine()
    print("a gun the chest had itself comes out without the mods of the one that was put in beside it (open: a guard): OK")
    with Boxes(what=[{"item": GUN, "count": 1, "extras": {}}], **MODS, ALTA_EQUIPMENT="1") as c:
        give(c, GUN)
        bag = c.s.world.bag
        mine, mods = fit(c, slot(c, GUN), 2)
        c.chest()
        assert c.f() and right_click(c, bag.backpack_id, slot(c, GUN)) and c.box.holds[GUN] == 2, c.said
        assert c.click(P.CLOSE) and not c.open()
        c.g.play(seconds=3.0)                            # the things of the closed box have left the game: both guns are new things after it
        assert c.f(), "opened again"
        assert mine not in {stack.entity for stack in P._now.stacks().values()}
        assert right_click(c, P._now.container, c.at(GUN)) and guns(c) in ([(0, [])], [(2, mods)]), guns(c)
        assert right_click(c, P._now.container, c.at(GUN)) and guns(c) == [(0, []), (2, mods)], guns(c)
        assert D.FITTED not in c.box.extras.get(GUN, {}) and GUN not in c.box.holds
        c.fine()
    print("and over a closing: the mods are on mine, the Rare one, and the chest's own is bare: OK")


def test_a_gun_keeps_its_mods_by_the_list_window_too():
    """ALTA_LOOT_DRAG=1, the list: there the thing leaves the game when it is put in, so the mods were gone at once."""
    with Chests(**ON, **MODS) as c:
        give(c, GUN)
        _, mods = fit(c, slot(c, GUN))
        box = c.chest()
        tap(c.g)
        assert c.open() and c.s.loot.window.drag.put(box, [GUN]) and GUN not in c.bag() and box.holds[GUN] == 1
        c.g.play(seconds=0.6)
        click(c.g, "Loot & Close", W.LEFT_CLICK)
        c.g.play(seconds=2.5)
        assert guns(c) == [(0, mods)] and c.number not in c.s.loot.boxes, (guns(c), c.said)
        c.fine()
    print("the same by the list window: OK")


def fit_shown(c, at, quality=2):
    """As /mod add does it (weapon_mods.WeaponMods.add) without the bench and the hand: a mod of the backpack goes into the gun in this slot
    and its slots become things of the game. -> (the gun's thing, [the mod], the mod's thing)."""
    from ds.world import gear, weapon_mods
    keeper, bag = weapon_mods._active, c.s.world.bag
    thing = bag.slots[at][0]
    gear.put_back(thing, GUN, {"q": quality})
    mod = sorted(m for m in weapon_mods.mods() if not weapon_mods.why_not(GUN, [], m, weapon_mods._own(thing)))[0]
    give(c, f"{mod} 1")
    place = next(n for n, row in bag.slots.items() if row[1] == mod)
    mod_thing = bag.slots.pop(place)[0]
    keeper.on.setdefault(thing, []).append(mod)
    keeper._refit(thing)
    keeper._show(thing, GUN, 0, mod_thing)
    c.g.play(seconds=2.0)
    return thing, [mod], mod_thing


def mod_things(c, gun):
    """What the game is told of this gun's mods: (the slot things its own script names, the mod thing its first slot holds). Every one of
    them must be in the game and not on its way out."""
    from ds.world import weapon_mods
    keeper, bag, things = weapon_mods._active, c.s.world.bag, c.s.world.producer.entities
    scripts = bag.live.get(gun, lambda: bag._instances(GUN))()
    owner = [i for i in scripts if i["script"] == weapon_mods.OWNER]
    listed = owner[0]["state"]["var_values"].get(weapon_mods.O_SLOTS) if owner else None
    named = [ref.entity_id for ref in listed.items] if listed is not None else []
    slot = keeper.slot_instances(gun, 0)[0]["state"]["var_values"].get(weapon_mods.S_ITEM) if named else None
    held = slot.entity_id if slot is not None else None
    for number in [*named, *([held] if held is not None else [])]:
        assert number in things and not things[number].leaving, (number, "is named and is not in the game")
    return named, held


def test_a_gun_keeps_the_things_of_its_mods_over_a_chest():
    """ALTA_WEAPON_MODS_SHOW=tooltip, as the owner's start files have it. FOUND 28 December 2026 (RUN by the second check of swarm 17): with
    the gun in a chest each of its slot things raised in every world message, and the gun that came out had none, so its tooltip had
    no mod to show. Here: in, closed, opened, out as a new thing; in and out again while it stays open, as the same thing."""
    from tests.test_loot_panel import Boxes
    from ds.world import loot_panel as P, weapon_mods
    with Boxes(**MODS, ALTA_DURABILITY="1", ALTA_WEAPON_MODS_SHOW="tooltip") as c:
        keeper, bag, things = weapon_mods._active, c.s.world.bag, c.s.world.producer.entities
        assert keeper.here() and keeper.mode == "tooltip"
        give(c, GUN)
        thing, mods, mod_thing = fit_shown(c, slot(c, GUN))
        slots = list(keeper.slot_entity[thing])
        assert len(slots) == 3 and mod_things(c, thing) == (slots, mod_thing), "a Rare gun: three slots, the first holds the mod"
        box = c.chest()
        assert c.f() and right_click(c, bag.backpack_id, slot(c, GUN)), c.said
        assert GUN not in c.bag() and box.holds[GUN] == 1
        # its slots and its mod are no things of the game any more, and nothing asks for their scripts
        assert thing not in keeper.slot_entity and not keeper.mod_entity and not [n for n in slots if n in bag.live]
        assert all(n not in things or things[n].leaving for n in slots), "the slot things leave the game"
        apart = c.room()                                 # with the slots' room free
        assert c.click(P.CLOSE) and not c.open()
        c.g.play(seconds=2 * 2.0 + 1.0)                  # two looks of give.py: the mod's first thing, which was given, is taken out
        assert mod_thing not in things or things[mod_thing].leaving
        assert c.f(), "opened again"
        assert right_click(c, P._now.container, c.at(GUN)), c.said
        c.g.play(seconds=1.0)                            # paper_doll.BEFORE: the slots come a moment after the mod
        new = bag.slots[slot(c, GUN)][0]
        assert new != thing and guns(c) == [(2, mods)], (new, guns(c))
        assert thing not in keeper.on, "the number it went in with has no mods any more"
        named, held = mod_things(c, new)
        assert len(named) == 3 and named == keeper.slot_entity[new] and held == keeper.mod_entity[(new, 0)], (named, held)
        once = c.room()
        assert once < apart, "the new slots and the new mod thing take their room"
        # in and out while it stays open: the same thing comes back, with things for its mods again, and no room is lost by it
        box = c.box
        assert right_click(c, bag.backpack_id, slot(c, GUN)) and new not in keeper.slot_entity and not keeper.mod_entity, c.said
        assert all(n not in things or things[n].leaving for n in named)
        assert c.room() == apart, (c.room(), apart)
        assert right_click(c, P._now.container, c.at(GUN)), c.said
        c.g.play(seconds=1.0)
        assert bag.slots[slot(c, GUN)][0] == new and guns(c) == [(2, mods)]
        again, held = mod_things(c, new)
        assert len(again) == 3 and held is not None and c.room() == once, (again, held, c.room(), once)
        c.g.play(seconds=5.0)
        c.fine()                                         # no world message left a thing out
    print("a gun whose mods are shown, in a chest and out again, closed between or not: no fault, and its mods are things again: OK")


def click_now(c, container, at):
    """right_click without any time going by: the world takes no step and sends no message between this and the next request."""
    c.n = getattr(c, "n", 0) + 1
    w = action(c.n, 9, CONTAINER, 5, 0, "PrimaryAction", [("entity", c.s.body_entity_id), ("number", at)], (container, 4, 23))
    return c.s.item_moves.feed(read_shot(w))


def numbers_left(c) -> int:
    """How many of give.py's numbers for new things this join still has."""
    import copy
    return len(set(copy.deepcopy(c.s.giver._numbers)))


def test_the_numbers_of_mod_things_come_back_when_no_message_had_them():
    """FOUND 28 December 2026 (RUN by the third check of swarm 17): each time a gun came out of a chest with its mods, a number of the
    1000 of a join was used for each mod and each slot, and none came back. They come back where that is safe: a thing that left before
    any message carried it, and a thing that could not be made. One that a message carried is not used again (weapon_mods.py, NUMBERS)."""
    from tests.test_loot_panel import Boxes
    from ds.world import loot_panel as P, weapon_mods
    with Boxes(**MODS, ALTA_DURABILITY="1", ALTA_WEAPON_MODS_SHOW="tooltip") as c:
        keeper, world, bag, things = weapon_mods._active, c.s.world, c.s.world.bag, c.s.world.producer.entities
        give(c, GUN)
        thing, mods, _ = fit_shown(c, slot(c, GUN))
        c.chest()
        assert c.f() and right_click(c, bag.backpack_id, slot(c, GUN)), c.said
        c.g.play(seconds=2 * 2.0 + 1.0)                  # the mod's first thing, which was given, has left the game
        left = numbers_left(c)
        # out, and in again before the world took a step: the new mod thing was in no message, and its number is the next one again
        assert click_now(c, P._now.container, c.at(GUN)), c.said
        fresh = keeper.mod_entity[(thing, 0)]
        assert fresh in things and numbers_left(c) == left - 1
        assert click_now(c, bag.backpack_id, slot(c, GUN)), c.said
        assert fresh not in things and not keeper.mod_entity and numbers_left(c) == left, (numbers_left(c), left)
        c.g.play(seconds=1.0)                            # the slots that were to come 0.6 s later do not: the gun is not there
        assert thing not in keeper.slot_entity and numbers_left(c) == left
        # out for good: a number for the mod (the one that came back) and for each of the three slots
        assert right_click(c, P._now.container, c.at(GUN)), c.said
        assert keeper.mod_entity == {(thing, 0): fresh} and len(keeper.slot_entity[thing]) == 3 and numbers_left(c) == left - 4
        # in again: messages carried those four, so they are NOT the next ones again
        used = [fresh, *keeper.slot_entity[thing]]
        assert right_click(c, bag.backpack_id, slot(c, GUN)), c.said
        assert numbers_left(c) == left - 4 and not set(used) & set(c.s.giver._numbers._back), "a number the game knows is not used again"
        # the messages have no room for a thing more: the gun comes (its tile's own thing), nothing can be made, and no number is gone
        room, world.room_bits = world.room_bits, 0
        assert right_click(c, P._now.container, c.at(GUN)), c.said
        assert guns(c) == [(2, mods)] and not keeper.mod_entity and thing not in keeper.slot_entity and numbers_left(c) == left - 4
        world.room_bits = room
        assert right_click(c, bag.backpack_id, slot(c, GUN)), c.said
        # room for the mod's thing, and none any more when its slots are due 0.6 s later: one number is used, the slot's comes back
        assert click_now(c, P._now.container, c.at(GUN)), c.said
        assert len(keeper.mod_entity) == 1 and numbers_left(c) == left - 5
        world.room_bits = 0
        c.g.play(seconds=1.0)
        assert thing not in keeper.slot_entity or not keeper.slot_entity[thing], keeper.slot_entity
        assert numbers_left(c) == left - 5, (numbers_left(c), left)
        world.room_bits = room
        c.g.play(seconds=3.0)
        c.fine()
    print("the numbers of mod things: given back when no message carried them or the thing could not be made, else used once: OK")


def digest(absent: bool) -> str:
    """One visit with the switches of this swarm OFF (a lock, right clicks, a move, a chest, one row, Loot & Close): a digest
    of every datagram the server sent. `absent`: the two modules do nothing at all, as if they were not there."""
    import hashlib
    import random
    from tests.test_item_moves import lock, move_to, right_click as rmb
    from ds.world import item_lock
    random.seed(7)
    if absent:
        D.joined = item_lock.joined = lambda server: None
        D.page, D.found = (lambda of: None), (lambda box, key, came: came)
    with Chests(how="all", ALTA_RED_MESSAGES="1") as c:
        s = c.s
        give(c, "stone 12", "potato 4")
        stone = slot(c, "stone")
        for n, (make, args) in enumerate(((lock, (stone, True)), (rmb, (stone,)), (move_to, (stone, 9)), (lock, (9, False)),
                                          (rmb, (9,))), 1):
            s.item_moves.feed(read_shot(make(n, 9, *args, who=s.body_entity_id)))
            c.g.play(seconds=0.3)
        c.chest()
        tap(c.g), c.g.play(seconds=0.6)
        rows = names()
        click(c.g, "7 Stone"), c.g.play(seconds=0.6)
        click(c.g, "Loot & Close", W.LEFT_CLICK), c.g.play(seconds=2.5)
        h = hashlib.sha256()
        for data, _ in s.transport.sent:
            h.update(len(data).to_bytes(4, "little")), h.update(data)
        return f"{len(s.transport.sent)} datagrams, rows {rows}, bag {c.bag()}, sha256 {h.hexdigest()}"


def test_off_the_bytes_are_those_without_the_two_files():
    """Kept guard for after the merge: with the switches off the server sends what it sends when loot_drag.py and item_lock.py
    do nothing at all. Each visit in a process of its own, so that no number of a text is left over from the other."""
    got = []
    for mode in ("", "absent"):
        run = subprocess.run([sys.executable, os.path.abspath(__file__), "digest", mode], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=100)
        line = [x for x in run.stdout.splitlines() if x.startswith("DIGEST ")]
        assert run.returncode == 0 and line, (run.returncode, run.stdout[-600:], run.stderr[-600:])
        got.append(line[-1])
    assert got[0] == got[1], got
    assert "datagrams" in got[0] and "'stone': 19" in got[0], got[0]
    print(f"switches off: byte for byte what is sent without the two files ({got[0][7:].split(',')[0]}): OK")


if __name__ == "__main__":
    if sys.argv[1:2] == ["digest"]:
        print("DIGEST " + digest("absent" in sys.argv[2:]))
        sys.exit(0)
    words = sys.argv[1:]
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test) and (not words or any(w in name for w in words)):
            test()
    print("ALL OK")
