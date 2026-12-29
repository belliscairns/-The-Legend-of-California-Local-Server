"""The game's own shop window (ds/world/shop_window.py, ALTA_SHOP_WINDOW). Offline: nothing here was seen in the game.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_shop_window.py"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import mail_window, panels, producer, shop_window as W, sim, windows  # noqa: E402
from ds.world.trade import Refused, name_of  # noqa: E402
from tests.test_windows import PLAYER, shape  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "emulator_out")
READER = os.path.join(OUT, "swarm4", "game-side", "reader")
NAMES = (W.SWITCH, W.BITS_SWITCH, W.NOTE_SWITCH, W.ROWS_SWITCH)
BODY = "12,225,279,34,9,0,365,650,703"
KEEPER = 77


class switches:
    """The settings of this file for one test, and as they were afterwards."""

    def __init__(self, window="", bits="", note="", rows=""):
        self.now = dict(zip(NAMES, (window, bits, note, rows)))

    def __enter__(self):
        self.before, self.joined, self.parts = {k: os.environ.get(k) for k in NAMES}, W._now, dict(W._parts)
        self.announced, self.texts = dict(producer.ANNOUNCED), dict(W._texts)
        self.names = (dict(windows.WINDOWS), dict(panels.PANEL_ASSET))
        for k in NAMES:
            os.environ.pop(k, None)
        os.environ.update({k: v for k, v in self.now.items() if v})
        W._now = None
        W._parts.clear(), W._texts.clear()

    def __exit__(self, *_):
        W._now = self.joined
        W._parts.clear(), W._parts.update(self.parts)
        W._texts.clear(), W._texts.update(self.texts)
        producer.ANNOUNCED.clear(), producer.ANNOUNCED.update(self.announced)
        windows.WINDOWS.clear(), windows.WINDOWS.update(self.names[0])
        panels.PANEL_ASSET.clear(), panels.PANEL_ASSET.update(self.names[1])
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def part(file, name):
    """(states + actions, bits, {variable name: its member as Simulated}, the text) of one part, from the reader's print."""
    text = open(os.path.join(READER, "out", file + ".txt"), encoding="utf-8").read()
    block = re.search(r"^======== %s : %s   .*?(?=^========|\Z)" % (file, re.escape(name)), text, re.S | re.M)[0]
    head = re.search(r"(\d+) states, (\d+) actions, (\d+) branch bits", block)
    members = {m[2]: int(m[1]) for m in re.finditer(r"^  v\d+ .*? sim +(\d+)  \^*(\w+):", block, re.M)}
    return int(head[1]) + int(head[2]), int(head[3]), members, block


def body():
    """The body's script instances as the server puts them together, with the hooks of the note in."""
    extra = W.body_scripts(BODY)
    instances = [(3 + n, int(s.partition(":")[0]), shape(int(s.partition(":")[0])) or {}) for n, s in enumerate(extra.split(","))
                 if int(s.partition(":")[0])]
    instances = W.with_copies(instances)
    return instances, {netid: number for number, netid, _ in instances}


class Row:
    def __init__(self, key, price, pieces=1.0, money="coins", left=None):
        self.key, self.price, self.pieces, self.money, self.left = key, price, pieces, money, left


class Shops:
    def __init__(self):
        self.shelf = [Row("animal_fat", 15.0, 10.0), Row("bone", 3.0, 10.0), Row("clay", 2.5, 1.0, "cash", 3)]
        self.bought, self.sold, self.refuse = [], [], ""

    def keeper(self, number):
        return "general_store" if number == KEEPER else None

    def near(self):
        return KEEPER

    def closed(self, number):
        return None

    def rows(self, number):
        return self.shelf

    def title(self, number):
        return "General Store"

    def buy(self, text, portions=1):
        if self.refuse:
            raise Refused(self.refuse)
        self.bought.append(text)
        return f"Bought {text}."

    def sell(self, text, count=None):
        if self.refuse:
            raise Refused(self.refuse)
        self.sold.append((text, count))
        return f"Sold {text}."


class Thing:
    place = (0.0, 0.0, 0.0)


class Player:
    entity_id, position = PLAYER, (100.0, 0.0, 0.0)


class World:
    def __init__(self):
        self.things, self.player, self.clock, self.plans, self.bag = {KEEPER: Thing()}, Player(), 0.0, [], None

    def at(self, when, do):
        self.plans.append((when, do))

    def run(self, seconds):
        self.clock += seconds
        due, self.plans = [p for p in self.plans if p[0] <= self.clock], [p for p in self.plans if p[0] > self.clock]
        for _, do in due:
            do()


class Trade:
    def __init__(self):
        self.world, self.panels, self.shops, self.said = World(), panels.HudPanels(), Shops(), []

    def awake(self):
        pass

    def say(self, text):
        self.said.append(text)


def bits(w):
    return [w.to_bytes()[i >> 3] >> (i & 7) & 1 for i in range(w.num_bits)]


def states(trade=None):
    """{script or ("row", n): its state} as the hooks give them now, and the whole body's script data in bits."""
    instances, numbers = body()
    out, told = {}, []
    for number, netid, state in instances:
        made = W.live_state(netid, state, PLAYER, numbers) or state
        told.append((number, netid, made))
        out[("row", state["shop_row"]) if "shop_row" in state else netid] = made
    return out, producer.encode_ds_payload(told, producer.DS_SYNC_SIMULATED).num_bits


# Their 14,5xx to 14,8xx are the numbers of things, not of announced texts: two lists of their own (ANNOUNCING_NUMBERS.md)
THINGS = ("burning_body.py", "craft_boxes.py", "job_window.py", "outpost_ruin.py", "place_signs.py", "station_looks.py", "vendor_mark.py")


def test_the_numbers_are_the_games():
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    vendor = "/Game/Alta/Gameplay/Core/Components/DR_Component_Vendor.DR_Component_Vendor:"
    lib = "/Game/Alta/Gameplay/Systems/Vendor/DR_Lib_Vendor.DR_Lib_Vendor:"
    for path, netid in ((vendor + "RootScript", W.VENDOR), (vendor + "RootScript_InteractorsUI", W.UI),
                        (lib + "RootScript_Proxy0", W.IFACE), (lib + "RootScript_Proxy1", W.GROUP),
                        (lib + "RootScript_EachVendorRow", W.ROW)):
        assert sim.name_to_netid(path + "_Compiled") == netid, path
    index = open(os.path.join(READER, "index.tsv"), encoding="utf-8").read()
    for name, netid in (("STUI_EVendor", W.PANEL), ("STUI_EInventoryPanel", W.INVENTORY_PANEL),
                        ("STUI_ItemFilterGroup_Crafting", W.FILTER_GROUP)):
        assert re.search(r"^%s\t%d\t" % (name, netid), index, re.M), name
    assert (W.PANEL, W.INVENTORY_PANEL) == (W.PANEL, panels.PANEL_ASSET["inventory"])
    assert (W.HUD, W.HUD_PANEL_LAYER, W.HUD_VISIBLE, W.INVENTORY, W.INV_VISIBLE) == (
        panels.HUD, panels.HUD_PANEL_LAYER, panels.HUD_VISIBLE, panels.INVENTORY, panels.INV_VISIBLE)

    nodes, nbits, members, block = part("DR_Component_Vendor", "RootScript")
    assert (nodes, nbits) == (W.VENDOR_NODES, 19) and (members["Interactors"], members["PanelEnum"]) == (W.V_INTERACTORS, W.V_PANEL_ENUM)
    for line in ("[0] Implement in State  {bits 0-1}", "[1] Implement Out State  {bit 2}",
                 "[5] Condition State  if Self().IVendor.IsAvailable  {bit 12}",
                 "[%d] For Each Target State  {bit 13, inside: part RootScript_InteractorsUI}" % W.EACH_INTERACTOR,
                 "[4] Stack Variable  PanelEnum = STUI_EVendor"):
        assert line in block, line
    assert (W.V_IN, W.V_OUT, W.V_AVAILABLE, W.V_EACH) == (1, 4, 1 << 12, 1 << 13)

    nodes, nbits, members, block = part("DR_Component_Vendor", "RootScript_InteractorsUI")
    assert nbits == 23 and [members[n] for n in ("VisiblePanels", "TEMP_Name", "panelsWidget", "panelWidget", "VendorWidget",
                                                 "src", "HasPlayerData")] == [
        W.U_VISIBLE, W.U_TITLE, W.U_PANELS_WIDGET, W.U_PANEL_WIDGET, W.U_VENDOR_WIDGET, W.U_SRC, W.U_HAS_DATA]
    for line in ("[14] ProxyImplementInState (no source text)  {bit 0}", "[0] Condition State  if src  {bit 1}",
                 "[3] Condition State  if HasPlayerData  {bit 4}",
                 "[4] Condition State  if VisiblePanels.Any(Val => Val == ^PanelEnum)  {bit 5}",
                 "[%d] Widget State  {bit 18}" % W.U_FRAME, "[10] Invoke Procedure Entity State  {bits 20-21}",
                 "Title: TEMP_Name", "<- %d.%s" % (W.U_FRAME, W.X_BUTTON), "Widget: WBP_StandardPanel"):
        assert line in block, line
    assert (W.U_LINK, W.U_SRC_BIT, W.U_DATA_BIT, W.U_OPEN, W.U_FRAME_BIT, W.U_CALLS) == (1, 2, 16, 32, 1 << 18, 1 << 20)
    ui_block = part("DR_Component_Vendor", "RootScript_InteractorsUI")[3]
    assert "[10] Invoke Procedure Entity State  {bits 20-21}" in ui_block and W.U_CALL_DATA == 1 << 21
    assert re.search(r"\[13\] Override Widget Parent Params State   <- 10\.Data\n\s+Widget: VendorWidget", ui_block), \
        "the vendor part is put into the frame by the state that hangs on the call's Data"

    nodes, nbits, members, block = part("DR_Lib_Vendor", "RootScript_Proxy0")
    assert (nodes, nbits) == (W.IFACE_NODES, 23)
    assert [members[n] for n in ("VendorLists", "VendorLists_Filtered", "MainWidget", "Func_FilterResults", "FilterGroup",
                                 "SelectedRowIdx", "SelectedGroupIdx", "Vendor")] == [
        W.I_LISTS, W.I_FILTERED, W.I_WIDGET, W.I_FILTER, W.I_FILTER_GROUP, W.I_ROW, W.I_GROUP, W.I_VENDOR]
    for line in ("[0] Procedure In  {bits 0-1}", "[%d] Widget State  {bit 2}" % W.I_MAIN,
                 "[%d] For Each Index State  {bit 3, inside: part RootScript_Proxy1 NetId 2560}" % W.I_EACH_GROUP,
                 "[5] Condition State  if BuybackItemContainer.IItemContainer.IsEmpty  {bit 4}", "<- 5.WhileFalse",
                 "[15] Procedure Out  {bit 22}", "[%d] action Set Variable Action     <- 1.WhileActive" % W.I_FILTER_STATE,
                 "<- %d.%s" % (W.I_MAIN, W.BUY_BUTTON), "FilterGroup = STUI_ItemFilterGroup_Crafting",
                 "Panel: STUI_EInventoryPanel", "Interface: ITF_IVendor_Procedure_BuyItem"):
        assert line in block, line
    assert (W.I_IN, W.I_WIDGET_BIT, W.I_EACH, W.I_NO_BUYBACK, W.I_OUT) == (1, 4, 8, 16, 1 << 22)

    nodes, nbits, members, block = part("DR_Lib_Vendor", "RootScript_Proxy1")
    assert (nodes, nbits) == (W.GROUP_NODES, 4)
    assert [members[n] for n in ("List", "FilteredResultIndicies", "GroupWidget", "idx")] == [W.G_LIST, W.G_INDICES, W.G_WIDGET, W.G_IDX]
    for line in ("[5] ProxyImplementInState (no source text)  {bit 0}", "[1] Condition State  if List.Results.Any()  {bit 1}",
                 "[%d] Widget State  {bit 2}" % W.G_HEADER, "Name: List.Title",
                 "[%d] For Each Value State  {bit 3, inside: part RootScript_EachVendorRow}" % W.G_EACH_ROW,
                 "Array: FilteredResultIndicies"):
        assert line in block, line

    nodes, nbits, members, block = part("DR_Lib_Vendor", "RootScript_EachVendorRow")
    assert nbits == 3 and [members[n] for n in ("Stack", "BuyCost", "ItemName", "RowWidget", "idx")] == [
        W.R_STACK, W.R_COST, W.R_NAME, W.R_WIDGET, W.R_IDX]
    for line in ("[5] ProxyImplementInState (no source text)  {bit 0}", "[%d] Widget State  {bit 1}" % W.R_ROW, "Name: ItemName",
                 "<- %d.%s" % (W.R_ROW, W.LEFT_CLICK), "<- %d.%s" % (W.R_ROW, W.RIGHT_CLICK), "^^Buy = true"):
        assert line in block, line
    commands = open(os.path.join(READER, "out", "DR_Component_PlayerCommands.txt"), encoding="utf-8").read()
    assert "Entities: ^Player.HUDPanels.Data.ActiveContainer" in commands and "Interface: ITF_IVendor_Procedure_SellItem" in commands

    types = json.load(open(os.path.join(OUT, "ghidra", "out", "step6", "i1items", "global_types.json")))
    for number, count, member, name in ((W.GROUP_RESULT, W.GROUP_RESULT_MEMBERS, W.GR_TITLE, "Title"),
                                        (W.ITEM_STACK, W.ITEM_STACK_MEMBERS, W.IS_COUNT, "Count"),
                                        (W.ITEM_COST, W.ITEM_COST_MEMBERS, W.IC_COUNT, "Count"),
                                        (W.ITEM_COST, W.ITEM_COST_MEMBERS, W.IC_CURRENCY, "CurrencyType")):
        rows = types[str(number)]["members"]
        assert len(rows) == count and rows[member][0] == name, (number, name)
    assert types[str(W.GROUP_RESULT)]["members"][W.GR_TITLE][2] == W.STRING, "the group's title is a String, not a Text"
    live = open(os.path.join(OUT, "ghidra", "out", "step6", "types_live.txt"), encoding="utf-8", errors="replace").read()
    assert "T 5f378d05 Alta::FDSStateForEachTargetData kind=14d3946a0 members=0 parent=Alta::FDSStateProxyData" in live
    reader = open(os.path.join(OUT, "ghidra", "out", "step6", "shopwindow", "1472c5e50.c"), encoding="utf-8").read()
    assert "0x12b955d0" in reader and "T 12b955d0 Alta::FDSPropertyValue_FDSNumber" in live
    for step in W.STEPS:
        assert W.kinds_fit(step) == "", W.kinds_fit(step)
    taken = open(os.path.join(HERE, "..", "..", "project-status", "05-entity-sync", "ANNOUNCING_NUMBERS.md"), encoding="utf-8").read()
    assert (W.TEXT_FIRST, W.TEXT_LAST) == (14500, 14999)
    used = {int(n) for n in re.findall(r"\b(1[2-9]\d\d\d)\b", taken.split("## In plain words")[0])}
    used -= set(range(W.TEXT_FIRST, W.TEXT_LAST + 1)) if "shop_window.py" in taken else set()     # its own row, once hook 9 is in
    assert not used & set(range(W.TEXT_FIRST, W.TEXT_LAST + 1)), used
    for name in os.listdir(os.path.join(HERE, "..", "ds", "world")):
        if name.endswith(".py") and name != "shop_window.py" and name not in THINGS:
            text = open(os.path.join(HERE, "..", "ds", "world", name), encoding="utf-8").read()
            # The fourth entry of each cooking ingredient is a source line, not a text ID.
            if name == "survival.py":
                import ast
                tree = ast.parse(text)
                for node in tree.body:
                    if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "INGREDIENTS" for t in node.targets):
                        for row in node.value.values:
                            if isinstance(row, ast.Tuple) and len(row.elts) == 4 and isinstance(row.elts[3], ast.Constant):
                                row.elts[3].value = 0
                text = ast.unparse(tree)
            assert not {int(n) for n in re.findall(r"\b(14[5-9]\d\d)\b", text)}, name
    assert max(len(sim.ADIC_RECORDS), 12281) <= W.TEXT_FIRST and W.TEXT_LAST < 1 << 16
    assert W.ROW_ROOM >= 950 + 48 + 8 * W.NAME_LETTERS, "a row and its announced name"
    print("the numbers are the game's own (dictionary, reader, layouts, record list, the decompile): OK")


def test_off_changes_nothing():
    with switches():
        assert W.level() == "" and W.body_scripts(BODY) == BODY
        instances = [(3, 279, shape(279)), (4, W.VENDOR, shape(W.VENDOR))]
        assert W.with_copies(instances) is instances and not W._parts
        for netid in (W.VENDOR, W.UI, W.IFACE, W.GROUP, W.ROW, 279, 703):
            assert W.live_state(netid, shape(netid), PLAYER, {279: 5}) is None
        trade = Trade()
        made = {"branch_value": 1, "var_values": {3: "x"}}
        assert W.show(trade, KEEPER) is None and W._now is None and trade.panels.open is None
        assert W.beside(279, made, None) is made and W.beside(279, made, W.NAME) is made
        assert not W.feed_click(PLAYER, 9, W.R_ROW, W.RIGHT_CLICK) and W.primary(object(), 0) is None
        assert all(W.command(trade, word) is None for word in ("open", "close", "more", "gun store", ""))
        assert W.NAME not in windows.WINDOWS and W.NAME not in panels.PANEL_ASSET
        assert not [n for n in producer.ANNOUNCED if W.TEXT_FIRST <= n <= W.TEXT_LAST] and not trade.said
    for word, step in (("1", "frame"), ("frame", "frame"), ("SELL", "sell"), ("nonsense", ""), ("0", "")):
        assert W.level(word) == step
    with switches("frame"):
        assert W.body_scripts("12,225") == "12,225", "without the HUD script there is nothing to put it in"
        assert W.body_scripts(BODY) == BODY + ",%d" % W.VENDOR
    print("off: no script, no copy, no state, no window name, no number, the chat line as before: OK")


def test_the_list_of_copies_over_numbers():
    alone = producer.BitWriter()
    producer._write_int16_delta(alone, 21)
    head = 1 + alone.num_bits + 1                        # one more, the number, "the value changed"
    theirs, mine = bits(mail_window.entity_copies([(21, 5)])), bits(W.number_copies([(21, 5)]))
    assert mine[:head] == theirs[:head]
    tag = "".join(str(producer.TAG_PRIM >> i & 1) for i in range(32))
    at, their_at = "".join(map(str, mine)).find(tag), "".join(map(str, theirs)).find(tag)
    yes = theirs[head + (at - head):their_at]            # the one question more: an entity is a struct with a member Data,
    assert at > head and yes and mine[head:at] == yes * 3 and theirs[head:their_at] == yes * 4      # a Number is the float itself
    five, number = producer.BitWriter(), producer.BitWriter()
    producer._write_float(five, 5.0)
    producer._write_int_delta(number, 5)
    assert mine[at + 32:at + 32 + five.num_bits] == bits(five)
    assert mine[at + 32 + five.num_bits:] == theirs[their_at + 32 + number.num_bits:], "and the same end"
    assert bits(W.number_copies([])) == [0]
    zero = bits(W.number_copies([(21, 0)]))
    assert tag not in "".join(map(str, zero)) and len(zero) < len(mine), "row 0: its Value is the default, nothing follows"
    two = bits(W.number_copies([(21, 0), (22, 1)]))
    assert two[:len(zero) - 1] == zero[:-1] and two[-1] == 0
    print("the copies of a for-each over numbers: the entity form with a float: OK")


def test_the_steps():
    grown = {}
    with switches():
        instances = [(3 + n, int(s), shape(int(s)) or {}) for n, s in enumerate(BODY.split(",")) if int(s)]
        before = producer.encode_ds_payload(instances, producer.DS_SYNC_SIMULATED).num_bits
    wanted = {"frame": {W.UI}, "shelf": {W.UI, W.IFACE, W.GROUP}, "stock": {W.UI, W.IFACE, W.GROUP, "rows"}}
    for step in W.STEPS:
        with switches(step, rows="3"):
            made, size = states()
            assert set(W._parts) == wanted.get(step, wanted["stock"]), step
            instances, numbers = body()
            parents = {netid: state.get("parent") for _, netid, state in instances}
            assert parents[W.UI] == numbers[W.VENDOR]
            closed = made[W.VENDOR]
            assert closed["branch_value"] == W.V_AVAILABLE and "custom_data" not in closed
            assert closed["var_values"][W.V_PANEL_ENUM].netid == W.PANEL and W.V_INTERACTORS not in closed["var_values"]
            assert made[W.UI]["branch_value"] == W.U_LINK and W.U_VISIBLE not in made[W.UI]["var_values"]
            if step != "frame":
                assert parents[W.IFACE] == W._parts[W.UI] and parents[W.GROUP] == W._parts[W.IFACE]
                assert made[W.IFACE]["branch_value"] == 0 and made[W.GROUP]["branch_value"] == W.G_LINK
                assert bits(made[W.IFACE]["custom_data"][W.I_EACH_GROUP]) == bits(mail_window.index_copies([(W._parts[W.GROUP], 0)]))
            if step not in ("frame", "shelf"):
                assert len(W._parts["rows"]) == 3 and all(made[("row", k)]["branch_value"] == 0 for k in range(3))
                assert bits(made[W.GROUP]["custom_data"][W.G_EACH_ROW]) == [0], "closed: no row is told"
            grown[step] = [size - before]

            trade = Trade()
            assert W.show(trade, KEEPER) == "" and trade.panels.open == W.NAME
            assert windows.WINDOWS[W.NAME].asset == W.PANEL == panels.PANEL_ASSET[W.NAME]
            made, size = states()
            grown[step].append(size - before)
            root, ui = made[W.VENDOR], made[W.UI]
            assert root["var_values"][W.V_INTERACTORS].items[0].entity_id == PLAYER
            assert ui["branch_value"] == W.U_LINK | W.U_SRC_BIT | W.U_DATA_BIT | W.U_OPEN
            shown = [a.netid for a in ui["var_values"][W.U_VISIBLE].items]
            assert shown == ([W.PANEL, W.INVENTORY_PANEL] if step == "sell" else [W.PANEL])
            title = ui["var_values"][W.U_TITLE].number
            assert producer.ANNOUNCED[title] == "General Store" and W.TEXT_FIRST <= title <= W.TEXT_LAST
            frame = ui["var_values"][W.U_PANEL_WIDGET]
            assert (frame.entity, frame.instance, frame.node) == (PLAYER, W._parts[W.UI], W.U_FRAME)
            layer = ui["var_values"][W.U_PANELS_WIDGET]
            assert (layer.instance, layer.node) == (numbers[W.HUD], W.HUD_PANEL_LAYER)
            assert ui["var_values"][W.U_SRC].entity_id == PLAYER and ui["var_values"][W.U_HAS_DATA] is True
            if step == "frame":
                assert W.U_VENDOR_WIDGET not in ui["var_values"] and W.IFACE not in made
                continue
            iface, group = made[W.IFACE], made[W.GROUP]
            assert iface["branch_value"] == W.I_IN | W.I_NO_BUYBACK
            assert len(iface["var_values"][W.I_LISTS].items) == 1 and iface["var_values"][W.I_ROW] == -1.0
            assert iface["var_values"][W.I_LISTS].items[0].values[W.GR_TITLE].number == title
            assert group["var_values"][W.G_LIST].values[W.GR_TITLE].number == title
            if step == "shelf":
                assert group["branch_value"] == W.G_LINK | W.G_ANY and W.G_INDICES not in group["var_values"]
                assert not [n for n in producer.ANNOUNCED if W.TEXT_FIRST <= n <= W.TEXT_LAST and n != title]
                continue
            assert group["branch_value"] == W.G_LINK | W.G_ANY and group["var_values"][W.G_INDICES].items == (0.0, 1.0, 2.0)
            assert bits(group["custom_data"][W.G_EACH_ROW]) == bits(W.number_copies([(n, k) for k, n in enumerate(W._parts["rows"])]))
            names = [producer.ANNOUNCED[made[("row", k)]["var_values"][W.R_NAME].number] for k in range(3)]
            assert names == ["10 Animal Fat", "10 Bone", "Clay (3 left)"], names
            assert names[0] == "10 " + name_of("animal_fat")
            third = made[("row", 2)]
            assert third["branch_value"] == W.R_LINK and third["var_values"][W.R_IDX] == 2.0
            cost = third["var_values"][W.R_COST].values
            assert cost[W.IC_COUNT].amount == 2.5 and cost[W.IC_CURRENCY].netid == 771, "2.50 of cash, as the chat says"
            assert made[("row", 0)]["var_values"][W.R_COST].values[W.IC_CURRENCY].netid == 849
            assert made[("row", 0)]["var_values"][W.R_STACK].values == {W.IS_COUNT: 10.0}
    for value, step, wanted in (("", "shelf", 0), ("data", "frame", 0), ("data", "shelf", W.U_CALLS | W.U_CALL_DATA),
                                ("all", "shelf", W.U_CALLS | W.U_CALL_DATA | W.U_FRAME_BIT)):
        with switches(step, bits=value):
            trade = Trade()
            closed, _ = states()
            assert closed[W.UI]["branch_value"] == W.U_LINK, "closed: the call's bits are off"
            assert W.show(trade, KEEPER) == ""
            assert states()[0][W.UI]["branch_value"] & (W.U_CALLS | W.U_CALL_DATA | W.U_FRAME_BIT) == wanted, (value, step)
    with switches("frame"):                              # ds/server.py hands each state back in as it was made the time before
        trade = Trade()
        instances, numbers = body()
        number, netid, state = next(row for row in instances if row[1] == W.VENDOR)
        assert W.show(trade, KEEPER) == ""
        state = W.live_state(netid, state, PLAYER, numbers)
        assert W.V_INTERACTORS in state["var_values"]
        W._now.hide()
        state = W.live_state(netid, state, PLAYER, numbers)
        assert W.V_INTERACTORS not in state["var_values"] and state["branch_value"] == W.V_AVAILABLE, "closed: nobody is at the shop"
    with switches("stock", bits="all", note="entity", rows="2"):
        trade = Trade()
        made, _ = states()
        assert W.show(trade, KEEPER) == ""
        made, size = states()
        assert made[W.VENDOR]["branch_value"] == W.V_AVAILABLE | W.V_IN | W.V_OUT | W.V_EACH
        assert bits(made[W.VENDOR]["custom_data"][W.EACH_INTERACTOR]) == bits(mail_window.entity_copies([(W._parts[W.UI], PLAYER)]))
        assert made[W.UI]["branch_value"] & (W.U_FRAME_BIT | W.U_CALLS | W.U_CALL_DATA) == W.U_FRAME_BIT | W.U_CALLS | W.U_CALL_DATA
        assert made[W.IFACE]["branch_value"] & W.I_OUT and made[("row", 1)]["branch_value"] == W.R_LINK | W.R_WIDGET_BIT
        assert len(W._now.rows) == 2 and ("row", 2) not in made, "two rows only: ALTA_SHOP_WINDOW_ROWS"
        assert W.command(trade, "more") == "From row 3 on." and [s.row.key for s in W._now.rows] == ["clay"]
    with switches("stock", rows="3"):
        trade = Trade()
        trade.world.room_bits, trade.world.used_bits = 20000, lambda wild=True: 20000 - W.FRAME_ROOM - 2 * W.ROW_ROOM
        states()
        assert W.show(trade, KEEPER) == "" and len(W._now.rows) == 2, "no more rows than the messages have room for"
    print("the steps: bits the body's script data grows by, closed and open:", grown, "OK")
    return grown


def test_the_mouse():
    with switches("buy", rows="4"):
        trade = Trade()
        states()
        assert W.command(trade, "open") == "The shop window is open." and trade.panels.open == W.NAME
        rows, iface = W._parts["rows"], W._parts[W.IFACE]
        version = trade.panels.version
        assert W.feed_click(PLAYER, rows[1], W.R_ROW, W.LEFT_CLICK) and W._now.selected == 1.0 and not trade.shops.bought
        assert trade.panels.version > version, "the chosen row goes out"
        assert states()[0][W.IFACE]["var_values"][W.I_ROW] == 1.0
        assert W.feed_click(PLAYER, iface, W.I_MAIN, W.BUY_BUTTON) and trade.shops.bought == ["2"]
        assert W.feed_click(PLAYER, rows[2], W.R_ROW, W.RIGHT_CLICK) and trade.shops.bought == ["2", "3"]
        assert trade.said == ["Bought 2.", "Bought 3."]
        assert W.feed_click(PLAYER, rows[3], W.R_ROW, W.RIGHT_CLICK) and trade.shops.bought == ["2", "3"], "a row that shows nothing"
        assert not W.feed_click(PLAYER + 1, rows[0], W.R_ROW, W.RIGHT_CLICK) and not W.feed_click(PLAYER, rows[0], 0, W.RIGHT_CLICK)
        trade.shops.refuse = "that costs 3.00 coins and you have 0.00 coins"
        assert W.feed_click(PLAYER, rows[0], W.R_ROW, W.RIGHT_CLICK) and trade.said[-1] == trade.shops.refuse
        trade.shops.refuse = ""
        trade.shops.shelf.insert(0, Row("coal", 1.0))    # the shelf is another one than the window shows
        W._now.rows[0].row = Row("bone", 3.0)
        assert W.feed_click(PLAYER, rows[0], W.R_ROW, W.RIGHT_CLICK) and trade.said[-1] == "the shelf has changed, look again"
        assert [s.row.key for s in W._now.rows] == ["coal", "animal_fat", "bone", "clay"], "and it is read again"
        trade.shops.near = lambda: KEEPER + 1             # another keeper is in front: shops.buy would take HIS shelf
        bought = list(trade.shops.bought)
        assert W.feed_click(PLAYER, rows[1], W.R_ROW, W.RIGHT_CLICK) and trade.shops.bought == bought
        assert "another shopkeeper" in trade.said[-1]
        trade.shops.near = lambda: KEEPER
        assert W.primary(trade.world.bag, 0) is None, "selling with the mouse is the next step"
        assert W.feed_click(PLAYER, W._parts[W.UI], W.U_FRAME, W.X_BUTTON) and trade.panels.open is None
        assert not [n for n in producer.ANNOUNCED if W.TEXT_FIRST <= n <= W.TEXT_LAST], "closed: no text is told any more"
        assert not W.feed_click(PLAYER, rows[1], W.R_ROW, W.RIGHT_CLICK)
    with switches("stock"):
        trade = Trade()
        states()
        W.show(trade, KEEPER)
        assert W.feed_click(PLAYER, W._parts["rows"][0], W.R_ROW, W.RIGHT_CLICK) and not trade.shops.bought, "stock only lists"
        W._now.hide(), W.show(trade, KEEPER), W._now.hide(), W.show(trade, KEEPER)
        assert len(trade.world.plans) == 1, "closed and opened again: still one look a second"
        trade.world.player.position = (2000.0, 0.0, 0.0)
        trade.world.run(W.WATCH)
        assert trade.panels.open is None, "who walks away has the window closed"
        assert not trade.world.plans and W.show(trade, KEEPER) == "" and len(trade.world.plans) == 1
    with switches("sell"):
        trade = Trade()
        states()
        W.show(trade, KEEPER)

        class Bag:
            slots = {4: (61, "animal_fat", 7.0)}
        trade.world.bag = Bag()
        assert W.primary(Bag(), 4) is None, "another container than the backpack"
        assert W.primary(trade.world.bag, 9) is None, "an empty slot"
        assert W.primary(trade.world.bag, 4) == "Sold animal fat." and trade.shops.sold == [("animal fat", 7.0)]
        trade.shops.refuse = "nobody pays for Animal Fat"
        assert W.primary(trade.world.bag, 4) == "" and trade.said[-1] == trade.shops.refuse
        hud = {"branch_value": 5, "var_values": {W.HUD_VISIBLE: "one", 9: "kept"}}
        made = W.beside(W.HUD, hud, W.NAME)
        assert [a.netid for a in made["var_values"][W.HUD_VISIBLE].items] == [W.PANEL, W.INVENTORY_PANEL]
        assert made["var_values"][9] == "kept" and made["branch_value"] == 5 and hud["var_values"][W.HUD_VISIBLE] == "one"
        inv = W.beside(W.INVENTORY, {"branch_value": 0, "var_values": {}}, W.NAME)
        assert inv["branch_value"] == 1 and len(inv["var_values"][W.INV_VISIBLE].items) == 2
        assert W.beside(W.HUD, hud, "inventory") is hud and W.beside(611, hud, W.NAME) is hud
        trade.panels._frame = (PLAYER, 11, 2)
        assert W.feed_click(PLAYER, 11, 2, W.X_BUTTON) and trade.panels.open is None, "the X of the inventory beside it"
        assert W.primary(trade.world.bag, 4) is None, "closed: a right click uses the thing as before"
    print("the mouse: choose, Buy, right click buys, refusals into the chat, X, walking away, right click sells: OK")


def test_the_real_shelf():
    """The rows against the real shops.Row: the same name, pieces, price and money as the chat line."""
    from ds.world import shops
    from ds.world.trade import data
    key = next(k for k, p in data()["prices"].items() if p["pieces"] > 1)
    row = shops.Row(key, 2)
    said = row.text(1)
    assert said.startswith("1. " + W.row_name(row).removesuffix(" (2 left)")), (said, W.row_name(row))
    assert shops.money_text(row.price, row.money) in said and W.row_name(row).endswith("(2 left)")
    from ds.world.purse import CURRENCY
    assert set(CURRENCY) >= {p["money"] for p in data()["prices"].values()}
    print("a row says what the chat says:", W.row_name(row), "/", said, "OK")


if __name__ == "__main__":
    test_the_numbers_are_the_games()
    test_off_changes_nothing()
    test_the_list_of_copies_over_numbers()
    test_the_steps()
    test_the_mouse()
    test_the_real_shelf()
    print("ALL OK")
