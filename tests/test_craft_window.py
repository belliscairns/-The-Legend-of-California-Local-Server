"""The button of the game's own crafting window: what it needs (ds/world/craft_window.py, ALTA_CRAFT_BUTTON) and that a click
on it makes the thing (crafting.Crafting.feed). Offline: nothing here was seen in the game.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_craft_window.py"""
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import craft_window as W, crafting as C, producer, script_state, sim, windows  # noqa: E402
from ds.world.inventory import EntityRef, ListOf  # noqa: E402
from tests.test_commands import at_work, step  # noqa: E402
from tests.test_crafting import bag, craft_shot, shop_game  # noqa: E402
from tests.test_windows import PLAYER, shape, with_windows  # noqa: E402

READER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "emulator_out", "swarm4", "game-side", "reader", "out")
NAMES = ("ALTA_CRAFT_BUTTON", "ALTA_CRAFT_BUTTON_LATER", "ALTA_CRAFT_INSIDE", "ALTA_CRAFT_CREATION")


class switches:
    """The settings of this file for one test, and as they were afterwards."""

    def __init__(self, **now):
        self.now = now

    def __enter__(self):
        self.before, self.joined = {k: os.environ.get(k) for k in NAMES}, W._now
        for k in NAMES:
            os.environ.pop(k, None)
        os.environ.update({f"ALTA_CRAFT_{k.upper()}": v for k, v in self.now.items()})

    def __exit__(self, *_):
        W._now = self.joined
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def hooked(p, netid, state, numbers, backpack=60):
    """What panels.HudPanels.live_state gives once the hook is in (see the note): windows first, then the button's parts."""
    return W.live_state(netid, p.live_state(netid, state, PLAYER, numbers, backpack), state, backpack)


def written(netid, state, number=9):
    w = producer.encode_ds_payload([(number, netid, state)], producer.DS_SYNC_SIMULATED)
    return w.num_bits, w.to_bytes()


def bits_of(netid, state, number=9) -> int:
    return written(netid, state, number)[0]


def test_the_numbers_are_the_games():
    """Every number of craft_window.py, against the game's recorded layouts and (where the folder is there) the reader's text."""
    assert W.kinds_fit() == "", W.kinds_fit()
    storage, manager, slot = shape(W.STORAGE), shape(W.MANAGER), shape(W.SLOT_SCRIPT)
    assert (storage["var_members"], storage["branch_bits"]) == (4, 4) and W.STORAGE_BITS < 1 << storage["branch_bits"]
    assert (slot["var_members"], slot["branch_bits"]) == (19, 18) and W.SLOT_BITS < 1 << slot["branch_bits"]
    assert slot["start_values"] == {18: 1.0}, "SpeedScalar starts at 1 and is sent so"
    a_list = storage["var_kinds"][W.IN_STORAGES]
    assert storage["var_kinds"][W.VIEW_STORAGES] == a_list == manager["var_kinds"][W.MANAGER_SLOTS] == slot["var_kinds"][1]
    assert storage["var_kinds"][1] != a_list, "IsRemote is a list of another kind and is left alone"
    assert sim.name_to_netid(W.SLOT_RECIPE) is None, "the slot's recipe has no short number: it goes by its long one"
    assert producer.ds_asset_id(W.SLOT_RECIPE)
    if not os.path.isdir(READER):
        print("the numbers fit the recorded layouts (the reader's text is not here): OK")
        return

    def text(name):
        with open(os.path.join(READER, name + ".txt"), encoding="utf-8") as f:
            return [" ".join(line.split()) for line in f]
    acc = text("DR_Component_StorageAccessor")
    assert any("RootScript NetId 1250 3 states, 0 actions, 4 branch bits" in line for line in acc)
    assert any(line.startswith("v0 rem 0 view 0 sim 0 InStorages: EntityArray") for line in acc)
    assert any(line.startswith("v2 rem 2 view 2 sim 2 ViewStorages: EntityArray") for line in acc)
    assert "[0] Implement in State {bits 0-2} <- start" in acc and "[2] Implement Out State {bit 3} <- 1.WhileActive" in acc
    man = text("DR_Component_CraftingManager")
    assert any(line.startswith("v9 rem 4 view 4 sim 9 Slots: EntityArray") for line in man)
    assert any("RootScript_Proxy5 NetId none" in line for line in man)
    assert "Out.Pulses[7].Data[0].Value: ClientRequest_Craft" in man, "the eighth value that leaves part 5 is the click"
    assert "HasAvailableSlotForRecipe = (SelectedSlot ? SelectedSlot : ^^Slots)" in man
    made = text("DR_CraftingSlot")
    assert any("RootScript NetId 346 26 states, 36 actions, 18 branch bits" in line for line in made)
    assert "[0] Implement in State {bits 0-1} <- start" in made and "[1] Implement Out State {bit 2} <- 0.WhileActive" in made
    assert made[0].startswith("#### DR_CraftingSlot /Game/Alta/Gameplay/Core/Components/Crafting/DR_CraftingSlot ")
    assert any(line == "Recipe: DR_CraftingSlot" for line in man), "script 356 makes its slots of this recipe"
    assert C.CRAFT_EXIT == ("DR_Component_CraftingManager", 5, 7)
    print("every number is in the game's own text: OK")


def test_off_changes_nothing():
    with switches(), at_work():
        assert W.level() == "" and W.body_scripts("279,1218,356") == "279,1218,356"
        ds, _, t = shop_game((("timber_base", 40),))
        before = set(ds.world.producer.entities)
        assert t.crafting.button.level == "" and not t.crafting.button.armed and t.crafting.button.slot is None
        t.crafting.with_body(7, 2)
        step(ds.world, 1)
        assert set(ds.world.producer.entities) == before
        state = shape(W.STORAGE)
        made = {"anything": 1}
        assert W.live_state(W.STORAGE, None, state, 60) is None and W.live_state(W.MANAGER, made, state, 60) is made
    with switches(button="banana"):
        assert W.level() == "" and W.body_scripts("279,356") == "279,356"
    with switches(inside="menu"), at_work():             # the list alone, as before: the same bits with and without this file
        p, numbers = with_windows("crafting")
        ds, _, t = shop_game((("timber_base", 40),))
        plain = __import__("ds.world.windows", fromlist=["x"]).live_state(W.MANAGER, shape(W.MANAGER), PLAYER, numbers, p.windows, p.open)  # the plain form: the hook is in panels.py now
        assert written(W.MANAGER, hooked(p, W.MANAGER, shape(W.MANAGER), numbers)) == written(W.MANAGER, plain)
        assert W.MANAGER_SLOTS not in plain["var_values"] and plain["creation"]
        assert str(W.STORAGE) not in W.body_scripts(p.body_scripts("279")).split(",")
    print("without the switch nothing is added: OK")


def test_the_storage():
    with switches(button="storage", inside="menu"), at_work():
        assert W.body_scripts("279,1218") == "279,1218", "only next to the crafting manager"
        assert W.body_scripts("279,1218,356") == "279,1218,356,1250" == W.body_scripts("279,1218,356,1250")
        ds, _, t = shop_game((("timber_base", 40),))
        button, backpack = t.crafting.button, ds.world.bag.backpack_id
        assert button.level == "storage" and button.armed and button.slot is None
        empty = shape(W.STORAGE)
        state = W.live_state(W.STORAGE, None, empty, backpack)
        assert state["branch_value"] == 0b1001 and set(state["var_values"]) == {0, 2}
        assert all(isinstance(v, ListOf) and v.items == (EntityRef(backpack),) for v in state["var_values"].values())
        assert script_state.fitting_values(state, W.STORAGE).keys() == state["var_values"].keys()
        assert bits_of(W.STORAGE, state) > bits_of(W.STORAGE, empty)
        assert W.live_state(W.STORAGE, None, empty, 0) is None, "no backpack: nothing to name"
        p, numbers = with_windows("crafting")
        plain = p.live_state(W.MANAGER, shape(W.MANAGER), PLAYER, numbers, backpack)
        assert written(W.MANAGER, hooked(p, W.MANAGER, shape(W.MANAGER), numbers, backpack)) == written(W.MANAGER, plain), \
            "no slot at this level"
    print("the backpack is named as the storage: OK")


def test_the_slot():
    with switches(button="slot", inside="menu"), at_work():
        ds, _, t = shop_game((("timber_base", 40),))
        button, prod, version = t.crafting.button, ds.world.producer, ds.panels.version
        assert button.armed and button.slot == W.SLOT_IDS[0] and button.slot in prod.entities
        e = prod.entities[button.slot]
        assert (e.sync_mode, e.ds_leader, e.archetype) == (producer.DS_SYNC_SIMULATED, 3, "DR_CraftingSlot")
        told = e.ds_data(e.appear_frame).told
        assert told[0] == producer.DS_SYNC_SIMULATED and [i["script"] for i in told[2]] == [W.SLOT_SCRIPT]
        assert told[2][0]["state"]["branch_value"] == 0b101 and told[2][0]["state"]["var_values"] == {}
        assert e.ds_data(e.appear_frame + 1) is None, "once"
        t.crafting.with_body(e.appear_frame + 9, 3)      # the body's data goes out again: the slot's with it
        again = e.ds_data(e.appear_frame + 9)
        assert again is not None and again.told[1] == 3 and e.ds_data(e.appear_frame + 10) is None
        producer.try_out([button.slot_entity(W.SLOT_IDS[1], 5)])
        whole = prod.build_entity(button.slot_entity(W.SLOT_IDS[1], 5), 5, button.slot_entity(W.SLOT_IDS[1], 5).ds_data(5))
        assert whole.num_bits <= W.SLOT_ROOM, whole.num_bits
        p, numbers = with_windows("crafting")
        plain = __import__("ds.world.windows", fromlist=["x"]).live_state(W.MANAGER, shape(W.MANAGER), PLAYER, numbers, p.windows, p.open)  # the plain form: the hook is in panels.py now
        state = hooked(p, W.MANAGER, shape(W.MANAGER), numbers)
        assert state["var_values"][W.MANAGER_SLOTS].items == (EntityRef(button.slot),)
        without = dict(state, var_values={k: v for k, v in state["var_values"].items() if k != W.MANAGER_SLOTS})
        assert written(W.MANAGER, without) == written(W.MANAGER, plain), "nothing else of script 356 changes"
        assert script_state.fitting_values(state, W.MANAGER).keys() == state["var_values"].keys()
        assert bits_of(W.MANAGER, state) > bits_of(W.MANAGER, plain)
        # a second one in the same world: the next free number
        other = W.Button(ds.world)
        assert other.slot == W.SLOT_IDS[1] and ds.panels.version == version
        # the join is over (the world was emptied), or the slot left: its name is not sent any more
        prod.entities[button.slot].leaving = True
        assert W.MANAGER_SLOTS not in hooked(p, W.MANAGER, shape(W.MANAGER), numbers)["var_values"]
        prod.entities[button.slot].leaving = False
        assert W.MANAGER_SLOTS in hooked(p, W.MANAGER, shape(W.MANAGER), numbers)["var_values"]
        ds.world.things = {}
        assert W.MANAGER_SLOTS not in hooked(p, W.MANAGER, shape(W.MANAGER), numbers)["var_values"]
        assert W.live_state(W.STORAGE, None, shape(W.STORAGE), 60) is None
    with switches(button="1"), at_work():                # nothing free: the list still comes, the button stays dead
        ds, _, t = shop_game((("timber_base", 40),))
        for n in W.SLOT_IDS:
            ds.world.producer.entities.setdefault(n, ds.world.producer.entities[t.crafting.button.slot])
        late = W.Button(ds.world)
        assert late.armed and late.slot is None
    print("one empty crafting place is in the world and script 356 names it: OK")


def test_later():
    with switches(button="slot", button_later="2"), at_work():
        ds, _, t = shop_game((("timber_base", 40),))
        button, version, before = t.crafting.button, ds.panels.version, set(ds.world.producer.entities)
        assert button.level == "slot" and not button.armed and W.body_scripts("279,356").endswith(",1250")
        empty = shape(W.STORAGE)
        assert W.live_state(W.STORAGE, None, empty, 60) is None, "on the body, with nothing in it"
        step(ds.world, 1.5)
        assert not button.armed and set(ds.world.producer.entities) == before and ds.panels.version == version
        step(ds.world, 1)
        assert button.armed and button.slot in ds.world.producer.entities
        assert ds.panels.version == version + 1, "the body's scripts go out again"
        assert W.live_state(W.STORAGE, None, empty, 60)["branch_value"] == W.STORAGE_BITS
    print("for a test run both can come later: OK")


def test_the_whole_body_can_be_written():
    """All the body's window scripts as the game would get them with the list, the storage and the slot."""
    with switches(button="slot", inside="menu"), at_work():
        ds, _, t = shop_game((("timber_base", 40),))
        p = with_windows("crafting")[0]
        scripts = [int(s.partition(":")[0]) for s in W.body_scripts(p.body_scripts("12,225,279,34,9,0,365,650,703")).split(",")]
        assert scripts[-2:] == [W.MANAGER, W.STORAGE]
        numbers = {script: 3 + n for n, script in enumerate(scripts)}
        p.feed_input([windows.WINDOWS["crafting"].key])
        p.feed_input([])
        assert p.open == "crafting"
        mine = [(numbers[n], n, hooked(p, n, shape(n), numbers, ds.world.bag.backpack_id) or shape(n))
                for n in (279, 1218, W.MANAGER, W.STORAGE)]
        assert mine[2][2]["var_values"][W.MANAGER_SLOTS].items == (EntityRef(t.crafting.button.slot),)
        assert mine[2][2]["creation"] and mine[3][2]["branch_value"] == W.STORAGE_BITS
        assert producer.encode_ds_payload(mine, producer.DS_SYNC_SIMULATED).num_bits > 0
    print("the body's scripts with all three parts can be written: OK")


def setting_shot(link, body=3):
    """One of the seven other values that leave the window (a filter, "show locked"): the same shape, another exit."""
    leaving = {"Name": f"_+DR_Component_CraftingManager+RootScript_Proxy5+OutLink{link}", "Type": "0", "TypeStore": 0,
               "Value": {"ClientRequest": {"Name": "STU_GetCraftingInterface_ClientRequest", "Type": "adf1e13dcf84533e",
                                           "TypeStore": 0, "Value": {"Crafter": body, "Recipes": [], "CraftingMedium": body}}}}
    return {"UserWidgetInputs": [], "ClientOnlyExitInputs": [{"SourceNodeId": {"Data": {"EntityId": body, "InstanceId": 9,
                                                              "NodeIndex": 16}}, "Data": leaving, "LinkIndex": link}]}


def test_a_click_makes_the_thing():
    with switches(button="slot", inside="menu"), at_work():
        ds, _, t = shop_game((("timber_base", 40), ("stone", 9)))
        craft, lines = t.crafting, ds.panels.chat.lines
        for link in range(7):                            # the window's own settings: read, no answer, nothing made
            assert not craft.feed(setting_shot(link))
        assert craft.clicks == 0 and not lines and craft.job is None
        assert craft.feed(craft_shot(3482, 2.0)) and craft.clicks == 1         # 3482 = the crude axe, as the window names it
        assert bag(ds) == {"timber_base": 30, "stone": 5} and lines[-1].startswith("Making 2 ")
        step(ds.world, 4.3)                              # 3 s for the first, and the moment a given thing takes to arrive
        assert bag(ds)["axe_t1"] == 1
        step(ds.world, 3.5)
        assert bag(ds) == {"timber_base": 30, "stone": 5, "axe_t1": 2} and craft.job is None
        assert lines[-1].startswith("Made 2 "), lines
        assert not craft.feed(craft_shot(3482, 1.0, body=77)) and "not for you" in lines[-1] and craft.job is None
        odd = craft_shot(3482, 1.0)                      # a number that is none
        odd["ClientOnlyExitInputs"][0]["Data"]["Value"]["ClientRequest_Craft"]["Value"]["Amount"] = float("nan")
        assert not craft.feed(odd) and craft.job is None
        assert not craft.feed(craft_shot(3482, 1e9)) and craft.job is None
        assert bag(ds) == {"timber_base": 30, "stone": 5, "axe_t1": 2}, "a refused click takes nothing"
        assert craft.clicks == 4
        ds.world.health._dead_at = 1.0                   # down: the game's own button is dead then, and so is ours
        try:
            assert not craft.feed(craft_shot(3482, 1.0)) and "down" in lines[-1] and craft.job is None
        finally:
            ds.world.health._dead_at = None
    with switches(), at_work():                          # every recipe the window lists by hand can be clicked
        ds, _, t = shop_game((("timber_base", 1),))
        from ds.world import inventory, purse
        from ds.world.trade import data
        for number in windows.HAND_RECIPES:
            key = C.by_asset().get(purse.asset_id(number))
            assert key and "hand" in C.recipes()[key]["by"], number
            item = C.recipes()[key]["item"]
            assert item in inventory.ITEMS or item in data()["placed"], item
    print("a click on the window's button takes the materials and makes the thing: OK")


def creation_with_the_hook(p, interfaces):
    """producer.write_creation as it is with the hook of the note: one line is another."""
    for interface, (record, members), values in interfaces:
        p.write_bit(1)
        p.write_bit(0)
        producer.write_netid(p, interface)
        p.write_bit(0)
        W.write_struct(p, record, members, 1, values)
    p.write_bit(0)
    p.write_bit(0)


def test_the_form_of_creation_data():
    """Creation data is written as a script's variables are: FDSStruct and FDSVariableScopeSummary both have one member of
    the same kind (READ, types_live.txt). With the hook in or not, the bits are the same; only ALTA_CRAFT_CREATION=short,
    which is not for a run, leaves one out."""
    from ds.world.inventory import AssetRef
    values = {0: AssetRef(windows.HAND_CONFIG)}
    scope, now, short = producer.BitWriter(), producer.BitWriter(), producer.BitWriter()
    producer.write_variable_scope(scope, 7550, 1, 1, values)
    with switches():
        W.write_struct(now, 7550, 1, 1, values)
    with switches(creation="scope"):                     # the first version's word for the long form: still the long form
        old = producer.BitWriter()
        W.write_struct(old, 7550, 1, 1, values)
    with switches(creation="short"):
        W.write_struct(short, 7550, 1, 1, values)
    assert (now.num_bits, now.to_bytes()) == (scope.num_bits, scope.to_bytes()) == (old.num_bits, old.to_bytes())
    a = producer.BitReader(scope.to_bytes(), scope.num_bits)
    assert [a.read_bit() for _ in range(5)] == [1] * 5 and a.read_bits(32) == producer.TAG_DSTC
    assert short.num_bits == scope.num_bits - 1
    with switches(inside="menu"):                        # in a whole entry: the same bits as producer.write_creation
        w, plain = producer.BitWriter(), producer.BitWriter()
        creation_with_the_hook(w, windows.craft_creation())
        producer.write_creation(plain, windows.craft_creation())
        assert (w.num_bits, w.to_bytes()) == (plain.num_bits, plain.to_bytes())
        r = producer.BitReader(w.to_bytes(), w.num_bits)
        assert [r.read_bit(), r.read_bit(), producer.read_netid(r), r.read_bit()] == [1, 0, windows.CRAFTING_CONFIG, 0]
        assert [r.read_bit() for _ in range(5)] == [1] * 5 and r.read_bits(32) == producer.TAG_DSTC
    types = os.path.join(READER, "..", "..", "..", "..", "ghidra", "out", "step6", "types_live.txt")
    if os.path.isfile(types):
        with open(types, encoding="utf-8", errors="replace") as f:
            lines = [" ".join(line.split()) for line in f]
        kinds = {}
        for i, line in enumerate(lines):
            if line.startswith(("T 6331d15f ", "T 09f1f751 ")):
                assert line.endswith("members=1"), line
                kinds[line.split()[1]] = lines[i + 1].split("kind=")[1].split()[0]
        assert len(kinds) == 2 and len(set(kinds.values())) == 1, kinds
    print("creation data is written as a script's variables are, hook or no hook: OK")


# --- 23 December 2026: the clicks as the game writes them, what the window should show, the provider ---
# Two of the six clicks of run respond-20261223-013116 (client_clicks.jsonl, "Unread"): the player picked the short bow, then
# the shirt. The bits of a click from its first bit to the end of the message.
PICKED_BOW = ("0111001000000011100111010010100000001100100001111001100000010001001000110000001000111001111010001101101000001000"
              "1111110010111100000000110001100000000000011101110011110101000011001101011101111000001100010000110111100001110000"
              "010010101100110000000110010000111011011110000001011010100101011000111111000001000000000000000000001")
PICKED_SHIRT = ("0111000110000011100011000110010000001100100001111001100000010001001000110000001000111001111010001101101000001000"
                "1111110010111100000000110001100000000000011101110011110101000011001101011101111000001100010000110111100001110000"
                "010010101100110000000110010000111001001101101111110000010000101111011101001010110000000000000000001")


class Bits:
    """Writes a click by the rules input_decode reads one with, a file's number with its two answers (crafting.read_again).
    That it writes as the game does is shown on a real click, bit for bit (test_the_clicks_of_the_run)."""
    RUN = {1: "01", 3: "001", 2: "0001", 5: "00001", 4: "000001"}     # so many "unchanged", then "changed"

    def __init__(self):
        self.text, self.run = "", 0

    def q(self, changed=True):
        if not changed:
            self.run += 1
        else:
            self.text, self.run = self.text + (self.RUN[self.run] if self.run else "1"), 0
        return self

    def raw(self, value, width):
        assert not self.run and 0 <= value < 1 << width
        self.text += format(value, f"0{width}b")[::-1] if width else ""
        return self

    def number(self, value, widths):                     # a difference from 0: the shortest of the forms the reader knows
        for n, width in enumerate(widths):
            if abs(value) < 1 << width:
                return self.raw((1 << n) - 1, n + 1).raw(value < 0, 1).raw(abs(value), width)
        raise AssertionError(value)

    def int32(self, value):
        return self.q().number(value, (8, 16, 32))

    def int16(self, value):
        return self.q().number(value, (4, 8, 16))

    def entity(self, value):
        return self.q(False) if not value else self.q().q().number(value, (8, 16, 32))

    def asset(self, value):
        return self.q(False) if not value else self.q().q().raw(value, 64)

    def many(self, values, one):
        if not values:
            return self.q(False)
        self.q().q().number(len(values), (4, 8, 32)).q(False)            # the list, its length, nothing from the end
        for v in values:
            one(v)
        return self

    def amount(self, value):
        self.q()
        if value == 1.0:
            return self.raw(0b0101, 4)
        if value == int(value) and -128 <= value < 128:
            return self.raw(0b11, 2).raw(int(value) + 128, 8)
        import struct
        return self.raw(0, 1).raw(struct.unpack("<I", struct.pack("<f", value))[0], 32)

    def typed(self, name):
        from ds.world import window_actions as A
        number = int(A.type_key(name), 16)
        # its own answer and the two of the value; type store 1; the type, a 64-bit number with its top bit set: below zero
        return self.q().q().q().raw(0b100, 3).raw(0b0111, 4).raw(1, 1).raw((1 << 64) - number, 64)

    def click(self, number, frame, instance, link, inner, members):
        """One click that leaves part 5 of the crafting manager through exit `link`."""
        self.raw(0, 1).q().q().int32(number).q().int32(frame).q(False)   # Id, Frame, no events of a window
        self.q().q().number(1, (4, 8, 32)).q(False).q()                  # one value that leaves a part
        self.q().q().int32(3).int32(instance).int16(16)                  # from the body, script instance, state 16
        self.typed(f"_+DR_Component_CraftingManager+RootScript_Proxy5+OutLink{link}").typed(inner)
        members(self)
        self.q(False) if not link else self.int32(link)
        return self.q().text                             # the end counts as "changed"


def half_read(bits):
    """The click as the server hands it on when input_decode could not read it to its end (InputTracker._new_one_shots)."""
    from ds.world import input_decode as d
    r = producer.BitReader(int(bits[::-1], 2).to_bytes((len(bits) + 7) // 8, "little"), len(bits))
    try:
        return d._Reader(r).value(d.ONE_SHOT, d._default(d.ONE_SHOT)), True
    except d._READ_ERRORS as ex:
        return dict(ex.partial, Unread=bits), False


def craft_bits(recipe, amount, picked=(), number=7, frame=2000):
    from ds.world import inventory, purse
    return Bits().click(number, frame, 18, 7, "STU_GetCraftingInterface_ClientRequest_Craft", lambda b: (
        b.entity(3).many([], None).entity(0).asset(purse.asset_id(recipe)).amount(amount)
        .many([inventory.ITEMS[k]["asset_id"] for k in picked], b.asset).entity(0)))


class heard:
    """The lines of ds.craft while it is open."""

    def __enter__(self):
        self.lines, self.log = [], logging.getLogger("ds.craft")
        self.handler = logging.Handler()
        self.handler.emit = lambda record: self.lines.append(record.getMessage())
        self.before = (self.log.level, self.log.disabled, logging.root.manager.disable, self.log.propagate)
        self.log.propagate = False
        logging.disable(logging.NOTSET)
        self.log.disabled = False
        self.log.setLevel(logging.INFO)
        self.log.addHandler(self.handler)
        return self.lines

    def __exit__(self, *_):
        self.log.removeHandler(self.handler)
        self.log.setLevel(self.before[0])
        self.log.disabled = self.before[1]
        logging.disable(self.before[2])
        self.log.propagate = self.before[3]


def test_the_clicks_of_the_run():
    """MEASURED: the six clicks of run 013116 name recipes of the hand's list once the second answer is read."""
    from ds.world import purse, window_actions as A
    for bits, recipe, number in ((PICKED_BOW, "bow", 3531), (PICKED_SHIRT, "shirt_t1", 3532)):
        shot, whole = half_read(bits)
        again = C.read_again(shot)
        act = again["ClientOnlyExitInputs"][0]
        assert "Unread" not in again and act["LinkIndex"] == 0 and A.exit_of(act["Data"]) == C.PICK_EXIT
        at = act["SourceNodeId"]["Data"]
        assert (at["EntityId"], at["InstanceId"], at["NodeIndex"]) == (3, 18, 16)
        name, value = A.content(act["Data"])
        assert name == C.PICK_REQUEST and value["Crafter"] == 3 and value["Recipes"] == [purse.asset_id(number)]
        assert C.recipe_named(value["Recipes"][0]) == recipe and number in windows.HAND_RECIPES
        if not whole:                                    # input_decode as it stands: one bit out of step, and undone
            wrong = A.content(shot["ClientOnlyExitInputs"][0]["Data"])[1]["Recipes"][0]
            assert wrong == purse.asset_id(number) << 1 | 1 and C.recipe_named(wrong) == recipe
            assert C.by_asset().get(wrong) is None
        else:
            assert again == shot, "input_decode is repaired: both read the same"
    assert C.read_again({"Id": 4}) == {"Id": 4} and C.read_again({"Unread": "0101"}) == {"Unread": "0101"}
    assert C.recipe_named(None) is None and C.recipe_named(0) is None and C.recipe_named(True) is None
    # the writer of this file writes the real click, bit for bit: so what it writes for Craft is in the game's form
    mine = Bits().click(1, 663, 18, 0, "STU_GetCraftingInterface_ClientRequest", lambda b: (
        b.entity(3).q(False).many([purse.asset_id(3531)], b.asset).entity(0).asset(0)))
    assert mine == PICKED_BOW, (mine, PICKED_BOW)
    print("the six clicks of the run name recipes when a file's number is read with two answers: OK")


def test_what_the_window_should_show():
    with switches(button="slot", inside="menu"), at_work():
        ds, _, t = shop_game((("timber_base", 60), ("stone", 10), ("sinew", 3), ("fish_guts", 4), ("tough_meat", 3),
                              ("meat_fish_poor", 2)))
        craft = t.crafting
        assert craft.window_count("axe_t1") == 5 and craft.window_count("bow") == 3 and craft.window_count("spear_wood") == 12
        assert craft.window_count("torch") == 0 and craft.window_count("tent") == 0
        # "one of these": each kind by itself, rounded down, then added (READ: the row's rule). most() mixes the kinds.
        assert craft.window_count("fishing_bait_improved") == 2 and craft.most("fishing_bait_improved") == 2
        assert craft.window_count("fishing_bait_improved", ["fish_guts", "tough_meat"]) == 1
        assert craft.window_count("fishing_bait_improved", ["meat_fish_poor"]) == 1
        said = craft.window_says("bow")
        assert "(3)" in said and "60/10" in said and "3/1" in said and "lit" in said, said
        said = craft.window_says("torch")
        assert "(no number)" in said and "0/3" in said and "grey: missing ingredients" in said, said
        said = craft.window_says("fishing_bait_improved")
        assert "a + to pick one of 2 kinds" in said and "grey until one is picked" in said, said
        rows = craft.window_rows()
        assert "(5)" in rows and "(12)" in rows and "(3)" in rows and "Torch" not in rows, rows
        with heard() as lines:
            assert not craft.feed(half_read(PICKED_BOW)[0]) and not craft.feed(half_read(PICKED_SHIRT)[0])
        assert craft.picks == 2 and craft.clicks == 0 and craft.job is None and not ds.panels.chat.lines
        assert len(lines) == 3 and "should have these numbers" in lines[0] and "picked bow" in lines[1], lines
        assert "60/10" in lines[1] and "picked shirt_t1" in lines[2] and "missing ingredients" in lines[2], lines
        with heard() as lines:                           # a recipe the server does not know: a line, no fault
            odd = C.read_again(half_read(PICKED_BOW)[0])
            odd["ClientOnlyExitInputs"][0]["Data"]["Value"]["ClientRequest"]["Value"]["Recipes"] = [12345 << 1]
            assert not craft.feed(odd) and "not in the server's list" in lines[0], lines
        assert C.narrowed([["a", 1], [["a", "b", "c"], 2], [["c", "d"], 1]], ["a", "c", None, "c"]) == [["a", 1], ["c", 2], ["c", 1]]
        assert C.narrowed([["a", 1], [["b", "c"], 2]], ["a", "x"]) == [["a", 1], [["b", "c"], 2]], "an unknown name changes nothing"
        from ds.world import inventory
        assert C.item_named(inventory.ITEMS["tough_meat"]["asset_id"]) == "tough_meat" and C.item_named(0) is None
    with switches(), at_work():                          # an empty backpack: the log says why the button is grey
        ds, _, t = shop_game((("potato", 5),))
        assert "none" in t.crafting.window_rows()
    print("what the window should show for a recipe is put into the log: OK")


def test_a_click_on_craft_from_its_bits():
    """The click on Craft as the game would write it, read from its bits: the recipe, the number and the picked kind arrive."""
    from ds.world import inventory, purse, window_actions as A
    with switches(button="slot", inside="menu"), at_work():
        ds, _, t = shop_game((("timber_base", 40), ("stone", 9), ("fish_guts", 4), ("tough_meat", 3), ("meat_fish_poor", 2)))
        craft, lines = t.crafting, ds.panels.chat.lines
        shot, whole = half_read(craft_bits(3482, 2.0, ("timber_base", "stone")))
        again = C.read_again(shot)
        act = again["ClientOnlyExitInputs"][0]
        assert A.exit_of(act["Data"]) == C.CRAFT_EXIT and act["LinkIndex"] == 7
        value = A.content(act["Data"])[1]
        assert value == {"Crafter": 3, "ExtraRecipeManagers": [], "Manager": 0, "Recipe": purse.asset_id(3482), "Amount": 2.0,
                         "SpecificItems": [inventory.ITEMS["timber_base"]["asset_id"], inventory.ITEMS["stone"]["asset_id"]],
                         "Slot": 0}, value
        with heard() as said:
            assert craft.feed(shot) and craft.clicks == 1, lines
        assert bag(ds)["timber_base"] == 30 and bag(ds)["stone"] == 5 and lines[-1].startswith("Making 2 ")
        assert any("the window's button: axe_t1, 2 times" in x for x in said) and not any("out of step" in x for x in said), said
        step(ds.world, 8)
        assert bag(ds)["axe_t1"] == 2 and craft.job is None
        # the picked kind: 2 tough meat go, the fish stays (by itself the server would take the smaller stack, the fish)
        assert craft.feed(half_read(craft_bits(3666, 1.0, ("fish_guts", "tough_meat")))[0]), lines
        assert bag(ds)["tough_meat"] == 1 and bag(ds)["meat_fish_poor"] == 2 and bag(ds)["fish_guts"] == 2
        step(ds.world, 4)
        assert craft.job is None
        assert not craft.feed(half_read(craft_bits(3666, 1.0, ("fish_guts", "tough_meat")))[0]) and "still need" in lines[-1]
        assert bag(ds)["tough_meat"] == 1 and bag(ds)["meat_fish_poor"] == 2, "nothing else is taken in its place"
        assert craft.feed(half_read(craft_bits(3666, 1.0, ("fish_guts", "meat_fish_poor")))[0])
        assert "meat_fish_poor" not in bag(ds) and bag(ds)["tough_meat"] == 1
        step(ds.world, 4)
        # read to its end by input_decode, but one bit out of step (it cannot be told from here whether that happens with a
        # real click): the recipe is found all the same, one piece is made, and the log says so
        wrong = craft_shot(3527, 1.0)
        inner = wrong["ClientOnlyExitInputs"][0]["Data"]["Value"]["ClientRequest_Craft"]["Value"]
        inner.update(Recipe=purse.asset_id(3527) << 1 | 1, Amount=77.0, SpecificItems=[5])
        with heard() as said:
            assert craft.feed(wrong) and craft.job.left == 1, lines
        assert any("out of step" in x for x in said), said
        if not whole:
            print("  (input_decode still reads a file's number with one answer: the hook of the note is not in)")
    print("a click on Craft, written as the game writes it, makes the thing with the picked kind: OK")


def test_the_provider():
    """ALTA_CRAFT_BUTTON=provider: storage, slot, and script 1149 as one more script of the backpack. Never sent to a game."""
    from ds.world import spawns
    assert W.provider_fits() == "", W.provider_fits()
    assert W.has("storage", "provider") and W.has("slot", "provider") and W.has("slot", "slot") and not W.has("provider", "slot")
    assert not W.has("slot", "storage") and not W.has("storage", "")
    if os.path.isdir(READER):
        with open(os.path.join(READER, "DR_Component_StorageProvider.txt"), encoding="utf-8") as f:
            text = [" ".join(line.split()) for line in f]
        assert any("RootScript NetId 1149 12 states, 0 actions, 8 branch bits" in line for line in text)
        assert any(line.startswith("v0 rem 0 view 0 sim 0 AccessingEntities: EntityArray") for line in text)
        assert "[0] Implement in State {bit 0} <- start" in text and "[2] Invoke State {bit 2} <- 1.WhileTrue" in text
        assert "[1] Condition State if Self().IItemContainer {bit 1} <- 0.WhileActive" in text
        with open(os.path.join(READER, "DR_Backpack.txt"), encoding="utf-8") as f:
            assert any(" ".join(line.split()) == "Recipe: DR_Component_StorageProvider" for line in f)
    with switches(button="slot", inside="menu"), at_work():
        ds, _, t = shop_game((("timber_base", 40),))
        assert not t.crafting.button.provider and ds.world.bag.backpack_id not in ds.world.bag.live, "slot: the backpack as it was"
        plain_bits = spawns.encode_ds_data(ds.world.bag._instances("backpack_small"), producer.DS_SYNC_SIMULATED).num_bits
    with switches(button="provider", inside="menu"), at_work():
        assert W.level() == "provider" and W.body_scripts("279,1218,356") == "279,1218,356,1250"
        ds, _, t = shop_game((("timber_base", 40),))
        button, sack = t.crafting.button, ds.world.bag
        assert button.level == "provider" and button.armed and button.provider and button.slot == W.SLOT_IDS[0]
        scripts, plain = sack.live[sack.backpack_id](), sack._instances("backpack_small")
        assert [i["script"] for i in scripts] == [i["script"] for i in plain] + [W.PROVIDER]
        assert [i["id"] for i in scripts] == [1, 2, 3, 4, 5] and scripts[-1]["interfaces"] == plain[-1]["interfaces"]
        mine = scripts[-1]["state"]
        assert mine["branch_value"] == 0b111 and mine["var_values"][W.ACCESSING].items == (EntityRef(3),)
        assert script_state.fitting_values(mine, W.PROVIDER).keys() == {W.ACCESSING}
        with_it = spawns.encode_ds_data(scripts, producer.DS_SYNC_SIMULATED).num_bits
        assert 0 < with_it - plain_bits <= W.PROVIDER_ROOM, with_it - plain_bits
        entity = ds.world.producer.entities.get(sack.backpack_id) or sack._entity(sack.backpack_id, "backpack_small", 1)
        told = entity.ds_data(entity.appear_frame)
        assert told is not None and [i["script"] for i in told.told[2]][-1] == W.PROVIDER, "the backpack goes out with it"
        # the other two parts are as at level slot
        assert W.live_state(W.STORAGE, None, shape(W.STORAGE), sack.backpack_id)["branch_value"] == W.STORAGE_BITS
        p, numbers = with_windows("crafting")
        assert hooked(p, W.MANAGER, shape(W.MANAGER), numbers)["var_values"][W.MANAGER_SLOTS].items == (EntityRef(button.slot),)
        other = W.Button(ds.world)                       # a second one in the same world: not a second script
        assert other.provider and [i["script"] for i in sack.live[sack.backpack_id]()].count(W.PROVIDER) == 1
        ds.world.things = {}                             # the join is over
        assert [i["script"] for i in sack.live[sack.backpack_id]()] == [i["script"] for i in plain]
    with switches(button="provider", button_later="30"), at_work():      # the provider never comes later
        ds, _, t = shop_game((("timber_base", 40),))
        assert t.crafting.button.provider and not t.crafting.button.armed
    with switches(button="provider"), at_work():         # the backpack is in the game already: storage and slot only
        ds, _, t = shop_game((("timber_base", 40),))
        ds.world.bag.live.pop(ds.world.bag.backpack_id)
        ds.world.producer._shown.add(ds.world.bag.backpack_id)
        late = W.Button(ds.world)
        assert not late.provider and late.armed and ds.world.bag.backpack_id not in ds.world.bag.live
    print("at level provider the backpack hands itself to the body with script 1149: OK")


class Hooks:
    """The hooks of the note, put in for the time of a test: the files they belong in are not this worker's."""

    def __enter__(self):
        from ds.world import inventory, panels
        self.kept = (panels.HudPanels.body_scripts, panels.HudPanels.live_state, inventory.Bag.with_body)
        self.creation, producer.write_creation = producer.write_creation, creation_with_the_hook
        scripts, live, with_body = self.kept
        self.seen = seen = {}

        def body_scripts(p, extra):
            return W.body_scripts(scripts(p, extra))

        def live_state(p, netid, state, entity, instances, backpack=0):
            out = W.live_state(netid, live(p, netid, state, entity, instances, backpack), state, backpack)
            seen[netid] = out
            return out

        def bag_with_body(bag, frame, back=0):           # stands for the line in ds/server.py next to world_map.with_body
            with_body(bag, frame, back)
            if W._now is not None:
                W._now.with_body(frame, back)
        panels.HudPanels.body_scripts, panels.HudPanels.live_state, inventory.Bag.with_body = body_scripts, live_state, bag_with_body
        return self

    def __exit__(self, *_):
        from ds.world import inventory, panels
        panels.HudPanels.body_scripts, panels.HudPanels.live_state, inventory.Bag.with_body = self.kept
        producer.write_creation = self.creation


def test_in_the_whole_server():
    """A join with the list, the storage and the slot; K; a click on the button; the axe is in the backpack. And the same
    start without the switch sends what it sent before."""
    from tests.test_trade_play import Started
    K = windows.WINDOWS["crafting"].key
    joined = W._now
    try:
        with Hooks() as h, Started(ALTA_CRAFT_INSIDE="menu", ALTA_CRAFT_BUTTON="slot") as g:
            s = g.server
            button = s.trade.crafting.button
            assert button.armed and button.slot == W.SLOT_IDS[0], g.faults.lines
            for what in ("/give stone 20", "/give timber_base 40"):
                g.say(what, 1.0)
            g.play(K, seconds=0.3), g.play(seconds=0.5)
            assert s.panels.open == "crafting", g.faults.lines
            assert button.slot in s.world.producer._shown, "the slot went out"
            assert h.seen[W.STORAGE]["branch_value"] == W.STORAGE_BITS
            assert h.seen[W.STORAGE]["var_values"][W.IN_STORAGES].items == (EntityRef(s.world.bag.backpack_id),)
            assert h.seen[W.MANAGER]["var_values"][W.MANAGER_SLOTS].items == (EntityRef(button.slot),)
            assert h.seen[W.MANAGER]["creation"], "the list's own part is there too"
            shot = dict(craft_shot(3482, 1.0), Frame={"Value": s.input_seen}, Id=1)
            s._on_one_shots([shot])
            assert s.trade.crafting.clicks == 1 and s.trade.crafting.job is not None, list(s.panels.chat.lines)
            g.play(seconds=20.0)
            assert g.bag().get("axe_t1") == 1, (g.bag(), g.faults.lines)
            assert not s.world.producer.failures, s.world.producer.failures
            bad = [x for x in g.faults.lines if "CRAFT" in x or "failed" in x or "could not" in x or "NOT sent" in x]
            assert not bad, bad
        with Hooks() as h, Started(ALTA_CRAFT_INSIDE="menu", ALTA_CRAFT_BUTTON="provider") as g:
            s = g.server                                 # the new level, and the click as the game writes it, read in part
            button, sack = s.trade.crafting.button, s.world.bag
            assert button.provider and button.armed and button.slot == W.SLOT_IDS[0], g.faults.lines
            for what in ("/give stone 20", "/give timber_base 40"):
                g.say(what, 1.0)
            g.play(K, seconds=0.3), g.play(seconds=0.5)
            assert s.panels.open == "crafting" and sack.backpack_id in s.world.producer._shown, g.faults.lines
            assert [i["script"] for i in sack.live[sack.backpack_id]()][-1] == W.PROVIDER
            assert h.seen[W.STORAGE]["var_values"][W.IN_STORAGES].items == (EntityRef(sack.backpack_id),)
            shot = half_read(craft_bits(3482, 1.0, ("timber_base", "stone"), number=1, frame=s.input_seen))[0]
            s._on_one_shots([shot])
            assert s.trade.crafting.clicks == 1 and s.trade.crafting.job is not None, list(s.panels.chat.lines)
            g.play(seconds=20.0)
            assert g.bag().get("axe_t1") == 1, (g.bag(), g.faults.lines)
            assert not s.world.producer.failures, s.world.producer.failures
            bad = [x for x in g.faults.lines if "CRAFT" in x or "failed" in x or "could not" in x or "NOT sent" in x]
            assert not bad, bad
        with Hooks() as h, Started(ALTA_CRAFT_INSIDE="menu") as g:           # the hooks are in, the switch is off
            s = g.server
            g.play(K, seconds=0.3), g.play(seconds=0.5)
            assert s.panels.open == "crafting" and W.STORAGE not in h.seen and h.seen[W.MANAGER]["creation"]
            assert W.MANAGER_SLOTS not in h.seen[W.MANAGER]["var_values"]
            assert not set(W.SLOT_IDS) & set(s.world.producer.entities)
            assert s.world.bag.backpack_id not in s.world.bag.live, "the backpack as it was"
    finally:
        W._now = joined
    print("in the whole server: the parts go out, a click makes the axe; off, nothing of it is there: OK")


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
