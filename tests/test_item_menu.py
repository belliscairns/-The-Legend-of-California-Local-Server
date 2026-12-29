"""The menu of a thing in the backpack (ds/world/item_menu.py, ALTA_ITEM_MENU): the form, read back by a stand-in for the game's reader, and every
entry in the whole server, from the game's request to the backpack. Nothing here says that a game took it.
Standalone: `python tests/test_item_menu.py [test name ...]`."""
import logging
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import carry_moves, inventory, item_menu as M, item_moves, producer, weapons, window_actions  # noqa: E402
from ds.unreal.bitio import BitReader, BitWriter  # noqa: E402
from tests import test_inventory  # noqa: E402
from tests.test_clicks import Changes  # noqa: E402
from tests.test_item_moves import lock, read_shot, right_click, typed  # noqa: E402
from tests.test_quick_slots import at, given  # noqa: E402
from tests.test_use_items import Red, fill, quiet, started  # noqa: E402

ON = dict(ALTA_ITEM_MENU="1", ALTA_ITEM_SELECT="1")


class _Game(test_inventory._Game):
    def read(self, shape):
        if shape[0] != "procedure":
            return super().read(shape)
        if not self.ask():
            return None
        script = super().read(("asset",))
        assert self.ask() and self.ask()                 # NodeId, its Data
        entity, instance = super().read(("int",)), super().read(("int",))
        assert self.ask()
        self.tag(producer.TAG_PRIM)
        first = self.r.read_bit()
        assert not (first and self.r.read_bit())
        assert self.r.read_bit() == 0                    # plus
        return script, entity, instance, self.r.read_bits(8 if first else 4)


def _procedure(c, script, entity, instance, node):
    c.changed(), c.changed(), c.changed()                # the member, Script and the number in it
    c.w.write_bits(script & 0xFFFFFFFF, 32), c.w.write_bits(script >> 32, 32)
    c.changed(), c.changed(), c.number(entity), c.number(instance), c.number(node, 16)


def _text(c, text):
    c.changed(), c.raw("1" "0"), c.w.write_bits(len(text), 8)
    for letter in text:
        c.w.write_bits(ord(letter), 16)


def _number(c, value):
    c.changed(), c.raw("0"), c.w.write_bits(struct.unpack("<I", struct.pack("<f", value))[0], 32)


def entry(n, frame, word, container, slot, body, instance=M.COMMANDS_AT, node=None):
    """A click on an entry of the menu, as the game would write it: READ, no recording has one."""
    part, _, state = M.ROWS[word]
    script = producer.ds_asset_id(M.PATH.format(part))
    where = script, body, instance, state if node is None else node
    c = Changes()
    c.changed(), c.changed(), c.number(n), c.changed(), c.number(frame)
    c.same()
    c.changed(), c.changed(), c.raw("00"), c.w.write_bits(1, 4), c.same()
    c.changed(), c.changed(), c.changed()
    c.number(body), c.number(M.MANAGER_AT), c.number(2, 16)
    typed(c, "_+DR_Component_CommandManager+RootScript_Proxy2+OutLink0", [("STU_ExecuteCommandRequest", [
        ("STU_ItemReference", [("entity", container), ("number", slot)])])])
    _procedure(c, *where)                                # CommandGenerator
    typed(c, "STU_Command", [])
    c.changed(), c.changed(), c.w.write_bits(77, 32), c.w.write_bits(0, 32)       # TriggeringInput
    c.changed(), c.raw("1")                              # Visible
    _procedure(c, script, body, 5, 3)                    # Execute
    c.same()                                             # CanExecuteFunc
    c.same()                                             # CanExecuteProcedure
    c.changed(), _text(c, "Content"), _text(c, "Command.Any"), c.same()           # Name
    _procedure(c, *where)                                # Generator
    _number(c, 80.0)                                     # Priority
    c.same()                                             # CanBePrimary
    c.changed(), c.raw("1")                              # DismissTooltipOnExecute
    c.same()                                             # LinkIndex 0
    c.changed()
    return c.w


class Menu:
    def __init__(self, g):
        self.g, self.s, self.n = g, g.server, 0
        self.s.item_moves.on = True

    def click(self, word, slot, container=None, wait=0.5, **more):
        self.n += 1
        items = self.s.item_moves
        done = items.feed(read_shot(entry(self.n, 9, word, container or self.s.world.bag.backpack_id, slot, items.body, **more)))
        self.g.play(seconds=wait)
        return done


def test_the_form_reads_back():
    assert M.why_not(tuple(M.ROWS)) == ""
    menu = M.Menu.__new__(M.Menu)
    menu.words = M.GAME
    manager, commands = menu.rows(3)
    listed = manager[2]["var_values"][M.GENERATORS]
    w = BitWriter()
    producer.write_variable_scope(w, 13, 3, values={M.GENERATORS: listed})
    r = BitReader(w.to_bytes(), w.num_bits)
    assert r.read_bit() == 1
    g = _Game(r)
    assert all(g.ask() for _ in range(4))
    g.tag(producer.TAG_DSTC)
    assert r.read_bits(3) == 7 and r.read_bits(2) == 0 and r.read_bits(8) == 13
    assert not g.ask() and not g.ask()
    got = g.read(("list", ("procedure",)))
    assert g.skip == 0 and g.ask() and r._pos == w.num_bits
    assert got == [(M.ROWS[word][1], 3, M.COMMANDS_AT, M.ROWS[word][2]) for word in M.GAME]
    assert commands[:2] == (M.COMMANDS_AT, M.COMMANDS) and commands[2]["var_values"] == {}
    bits = producer.encode_ds_payload([manager, commands], 2).num_bits
    print(f"  {bits} bits for {len(got)} entries")
    assert bits < 2500


def test_a_request_reads_to_its_last_bit():
    act, = read_shot(entry(1, 9, "drop", 60, 4, 3))["ClientOnlyExitInputs"]
    assert window_actions.exit_of(act["Data"]) == M.EXIT
    name, values = window_actions.content(act["Data"])
    assert name == "ExecuteCommandRequest" and values["ItemRef"]["Value"] == {"Container": 60, "Slot": 4.0}
    assert values["CommandGenerator"]["NodeId"]["Data"] == {"EntityId": 3, "InstanceId": M.COMMANDS_AT, "NodeIndex": 5}
    command = values["Command"]["Value"]
    assert command["Name"]["StringKey"] == "Command.Any" and command["Priority"] == 80 and command["DismissTooltipOnExecute"]
    assert command["Generator"] == values["CommandGenerator"]


def test_it_is_there_only_with_the_inventory():
    with started(**ON) as g:
        s = g.server
        menu, body = s.item_moves.item_menu, s.item_moves.body
        rows = [(1, 5, {}), (99999, 6, {})]
        s.world.room_bits = 10 ** 6
        assert M.with_parts(s, rows, body) is rows
        s.panels._show("inventory")
        s.world.room_bits = 10 ** 6
        assert [r[:2] for r in M.with_parts(s, rows, body)] == [(1, 5), (M.MANAGER_AT, M.MANAGER), (M.COMMANDS_AT, M.COMMANDS), (99999, 6)]
        wrote, real = [], M.Menu.rows
        M.Menu.rows = lambda self, entity: wrote.append(entity) or real(self, entity)
        try:
            s.panels.version += 1
            g.play(seconds=1.0)
        finally:
            M.Menu.rows = real
        assert wrote and set(wrote) == {body}            # the body's own message wrote it, not only this test
        quiet(g)
        s.panels.close("inventory")
        assert M.with_parts(s, rows, body) is rows and menu.up is None
        s.panels._show("inventory")
        s.world.room_bits = 0                            # no room: it stays away until the next time
        assert M.with_parts(s, rows, body) is rows
        s.world.room_bits = 10 ** 6
        assert M.with_parts(s, rows, body) is rows


def test_lock_drop_and_split():
    with started(**ON) as g, Red() as red:
        s, m = g.server, Menu(g)
        given(g, "stone 7")
        bag, slot = s.world.bag, at(g, "stone")
        assert m.click("lock", slot) and slot in bag.locked
        assert m.click("lock", slot) and slot not in bag.locked
        # the middle button may ask both ways: the tile's request, then the menu's, is one press
        body = s.item_moves.body
        tile = lambda on: read_shot(lock(50, 9, slot, on, who=body))
        assert s.item_moves.feed(tile(True)) and slot in bag.locked
        assert not m.click("lock", slot) and slot in bag.locked
        assert m.click("lock", slot, wait=0) and slot not in bag.locked       # half a second later it is a new one
        assert not s.item_moves.feed(tile(True)) and slot not in bag.locked   # the same, the other way round
        g.play(seconds=0.5)
        assert s.item_moves.feed(tile(True)) and s.item_moves.feed(tile(False)) and slot not in bag.locked    # the tile's own two are two
        g.play(seconds=0.5)
        carry_moves._now.words = frozenset()             # without the page: half at once
        assert m.click("split", slot)
        assert sorted(n for _, k, n in bag.slots.values() if k == "stone") == [3, 4]
        s.item_moves.drop_on = True
        assert m.click("drop", slot) and slot not in bag.slots and g.bag()["stone"] == 3
        slot = at(g, "stone")
        fill(g)
        red.lines.clear()
        assert not m.click("split", slot) and any("split" in line.lower() for line in red.lines), red.lines
        quiet(g)


def test_split_opens_the_page():
    with started(**ON) as g:
        m = Menu(g)
        given(g, "stone 9")
        assert not m.click("split", at(g, "stone"))
        from ds.world import shop_window
        page = shop_window._now.page
        assert isinstance(page, carry_moves.Thing) and page.split == 4 and g.bag()["stone"] == 9
        quiet(g)


def test_use_equip_and_unload():
    with started(**ON, ALTA_AMMO="1") as g:
        s, m = g.server, Menu(g)
        given(g, "food_charred_meat 2")
        food, = g.bag()
        assert "food_charred_meat" in food
        assert not m.click("use", at(g, food), wait=3.0) and g.bag()[food] == 1
        anim, asked = s.body_anim, []
        real, s.item_moves.on_equip = s.item_moves.on_equip, lambda key, entity, slot: asked.append(key) or True
        key = next(k for k in anim.slots.values() if anim._counts_ammo(k))
        item = next(k for k in inventory.ITEMS if weapons.weapon_of(k) == key)
        given(g, f"{item} 1")
        slot = at(g, item)
        entity = s.world.bag.slots[slot][0]
        assert m.click("equip", slot) and asked == [item]
        s.item_moves.on_equip = real
        anim.put_away[entity] = 3
        kind, count = carry_moves.rounds_in(anim, entity, item)
        have = g.bag().get(kind, 0)
        assert m.click("unload", slot, wait=1.5) and anim.put_away[entity] == 0 and count == 3
        assert g.bag().get(kind, 0) == have + 3, (kind, g.bag(), [b.holds for b in s.loot.boxes.values()])
        assert not m.click("unload", slot)               # nothing in it any more
        quiet(g)


def test_what_is_refused():
    with started(**ON) as g, Red() as red:
        s, m = g.server, Menu(g)
        given(g, "stone 7")
        slot, before = at(g, "stone"), dict(s.world.bag.slots)
        assert not m.click("lock", slot, container=4321)                      # nobody's container
        assert not m.click("lock", 29 if 29 not in before else 28)            # an empty slot
        assert not m.click("lock", 400)
        assert not m.click("lock", slot, node=14)                             # Trade
        assert not m.click("lock", slot, instance=7)                          # another script's procedure
        assert not m.click("take", slot)                                      # not on the list
        assert s.item_moves.item_menu.word(None) is None
        assert s.world.bag.slots == before and not s.world.bag.locked
        quiet(g)


def test_a_right_click_on_a_stone_does_nothing_and_says_nothing():
    """The owner's note 27, as in the game."""
    from ds.world import red_message, red_texts
    with started(**ON) as g:
        s = g.server
        s.item_moves.on = True
        given(g, "stone 7")
        said, real = [], red_message.say
        red_message.say = lambda text, *a, **k: said.append(text) or True
        try:
            assert not s.item_moves.feed(read_shot(right_click(70, 9, at(g, "stone"), who=s.item_moves.body)))
            assert Menu(g).click("lock", at(g, "stone"))
        finally:
            red_message.say = real
        assert said == [] and red_texts.words_for("stone has nothing to do on a right click") == ""


def test_off_is_as_before():
    for off in ({}, {"ALTA_ITEM_MENU": "0"}, {"ALTA_ITEM_MENU": "hide"}):
        with started(**{k: v for k, v in ON.items() if k != "ALTA_ITEM_MENU"}, **off) as g:
            s = g.server
            assert not hasattr(s.item_moves, "item_menu")
            assert "item menu" not in getattr(s.item_moves.feed, "names", lambda: [])()
            s.panels._show("inventory")
            rows = [(1, 5, {})]
            assert M.with_parts(s, rows, 3) is rows


if __name__ == "__main__":
    logging.getLogger("ds").setLevel(logging.ERROR)
    from tests.support import run
    run({k: v for k, v in globals().items() if getattr(v, "__module__", "") == "__main__"} | {"__file__": __file__})
