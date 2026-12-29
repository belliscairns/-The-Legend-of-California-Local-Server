"""The windows behind the bar with the panel names: keys, clicks on the bar, from one to the next, the X of each, and the
script data the game gets for them. Standalone: `python tests/test_windows.py`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import panels, producer, script_state, sim, windows
from ds.world.panels import CANCEL, CLOSE_ALL, ESCAPE, HUD, HUD_BAR, HUD_OPEN_BITS, HUD_VISIBLE, INVENTORY, TAB
from ds.world.windows import WINDOWS
from tests.test_clicks import PLAYER, Changes, frame_number, in_the_world, one_shot, play
from tests.test_rejoin import Clock, new_server

READY = [n for n, w in WINDOWS.items() if not w.why_not]
# Recorded in run 155220: what the player did with the bar, in order. A number is the I key going down in that frame, a name
# is the click on the bar. (The inventory was closed and opened by hand between the clicks: nothing answered them then.)
RECORDED = [(3770, 27), (7461, "Character"), (8740, 27), (8856, 27), (8920, "Craft"), (8968, 27), (9079, 27),
            (9145, "Challenges_Party"), (9193, 27), (9306, 27), (9370, "Map"), (9418, 27), (9531, 27), (10179, 27),
            (10282, 27), (10354, "Challenges_Personal"), (10386, 27), (10490, 27), (10562, "Ranch"), (10594, 27),
            (10697, 27), (10767, "Social"), (10800, 27), (10902, 27), (10973, "Inventory")]


def with_windows(text):
    """A HudPanels as the server makes it with ALTA_WINDOWS=text, that knows where its scripts run."""
    before = os.environ.get("ALTA_WINDOWS")
    os.environ["ALTA_WINDOWS"] = text
    try:
        p = panels.HudPanels()
    finally:
        os.environ.pop("ALTA_WINDOWS") if before is None else os.environ.update(ALTA_WINDOWS=before)
    scripts = [int(s.partition(":")[0]) for s in p.body_scripts("12,225,279,34,9,0,365,650,703").split(",")]
    return p, {script: 3 + n for n, script in enumerate(scripts)}


def shape(netid):
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return script_state.state_for(sim.ADIC_RECORDS[netid], producer.DS_SYNC_SIMULATED)


def press(p, *keys):
    p.feed_input(keys)
    p.feed_input([])
    return p.open


def bar(p, numbers, event):
    p.live_state(HUD, shape(HUD), PLAYER, numbers)
    p.feed_click(PLAYER, numbers[HUD], HUD_BAR, event)
    return p.open


def test_the_table_fits_the_game():
    """The numbers of the table against the game's own dictionary of assets, buttons and recorded layouts."""
    import json
    from pathlib import Path
    assert shape(HUD)
    folder = "/Game/Alta/UI/HUD/Panels/"
    for name, asset in {"inventory": folder + "Inventory/STUI_EInventoryPanel.STUI_EInventoryPanel",
                        "character": folder + "Character/STUI_ECharacterPanel.STUI_ECharacterPanel",
                        "social": folder + "Social/STUI_ESocialPanel.STUI_ESocialPanel",
                        "ranch": folder + "Ranch/STUI_ERanchPanel.STUI_ERanchPanel",
                        "horse": folder + "Horse/STUI_EHorsePanel.STUI_EHorsePanel",
                        "map": "/Game/Alta/Gameplay/Core/Navigation/Map/UI/STUI_EHudPanel_Map.STUI_EHudPanel_Map",
                        "crafting": "/Game/Alta/Gameplay/Core/Components/Crafting/STUI_EPanel_CraftingPersonal."
                                    "STUI_EPanel_CraftingPersonal"}.items():
        assert sim.name_to_netid(asset) == WINDOWS[name].asset, name
    actions = json.loads((Path(windows.__file__).parent / "input_actions.json").read_text(encoding="utf-8"))["actions"]
    assert {n: actions[str(w.key)] for n, w in WINDOWS.items() if w.key >= 0} == {
        "inventory": "IA_Inventory", "character": "IA_Character", "crafting": "IA_Crafting", "map": "IA_Map",
        "social": "IA_Social", "ranch": "IA_Build", "challenges_personal": "IA_Challenges_Personal",
        "challenges_party": "IA_Challenges_Party", "horse": "IA_HorsePanel"}
    assert actions[str(CLOSE_ALL)] == "IA_CloseAll"
    for name, w in WINDOWS.items():
        if w.script:
            assert shape(w.script)["var_members"] == w.members and w.bits >> shape(w.script)["branch_bits"] == 0, name


def test_only_the_inventory_without_the_setting():
    p, numbers = with_windows("")
    assert p.windows == ["inventory"] and p.body_scripts("12,279,703").startswith("12,279,703,1335:")    # 1335: the chat box
    assert not {str(WINDOWS[n].script) for n in READY[1:]} & {s.partition(":")[0] for s in p.body_scripts("279").split(",")}
    for name in READY[1:]:
        assert press(p, WINDOWS[name].key) is None and bar(p, numbers, WINDOWS[name].event) is None, name
        assert p.live_state(WINDOWS[name].script, shape(WINDOWS[name].script), PLAYER, numbers) is None
    assert p.version == 0 and press(p, TAB) == "inventory"
    assert bar(p, numbers, "Character") == "inventory", "as in run 155220: nothing behind that name"


def test_which_windows_are_on():
    assert windows.chosen("1") == windows.chosen("all") == READY
    assert windows.chosen("map, Character,horse,nonsense") == ["inventory", "character", "map"]
    assert windows.chosen("0") == windows.chosen("") == ["inventory"]
    p, numbers = with_windows("1")
    more = p.body_scripts("12,279,703").split(",")
    assert more[4:] == ["712", "1218", "611", "719", "1105", "932"], "last, and the challenges' script once, for both"
    assert p.body_scripts("12,703") == "12,703", "no HUD script, no windows"
    assert bar(p, numbers, "Horse") is None


def test_keys():
    p, _ = with_windows("1")
    for name in READY:
        assert press(p, WINDOWS[name].key) == name and press(p, WINDOWS[name].key) is None, name
        for shut in (ESCAPE, CANCEL, TAB, CLOSE_ALL):
            assert press(p, WINDOWS[name].key) == name and press(p, shut) is None, (name, shut)
    version = p.version
    for name in READY + ["inventory"]:                       # from one to the next: one change each
        version += 1
        assert press(p, WINDOWS[name].key) == name and p.version == version and p.in_window
    p.feed_input([WINDOWS["map"].key])
    p.feed_input([WINDOWS["map"].key])                       # still held
    assert p.open == "map" and p.version == version + 1
    p.feed_input([])
    assert press(p, ESCAPE) is None and press(p, ESCAPE) is None and p.version == version + 2 and not p.in_window


def test_the_bar():
    p, numbers = with_windows("1")
    assert press(p, TAB) == "inventory"
    for name in READY[1:] + ["inventory"]:
        assert bar(p, numbers, WINDOWS[name].event) == name
    assert bar(p, numbers, "Inventory") is None              # its own name closes it (SEEN, run 145210)
    assert bar(p, numbers, "Map") == "map" and bar(p, numbers, "Horse") == "map", "not ready: nothing changes"
    assert bar(p, numbers, "CloseAll") is None and not p.feed_click(PLAYER, numbers[HUD], HUD_BAR, "CloseAll")
    for wrong in ((PLAYER, numbers[HUD] + 1, HUD_BAR), (PLAYER, numbers[HUD], HUD_BAR + 1), (60, numbers[HUD], HUD_BAR)):
        assert not p.feed_click(*wrong, "Map") and p.open is None


def test_the_recorded_clicks():
    p, numbers = with_windows("1")
    seen = [press(p, what) if isinstance(what, int) else bar(p, numbers, what) for _frame, what in RECORDED]
    assert seen[:4] == ["inventory", "character", "inventory", None], "the I key goes from the character to the inventory"
    for at, (_frame, what) in enumerate(RECORDED):           # every name on the bar brings its own window
        if isinstance(what, str) and what != "Inventory":
            assert WINDOWS[seen[at]].event == what, (at, what)


def test_the_x():
    p, numbers = with_windows("1")
    for name in READY:
        w = WINDOWS[name]
        for script in (INVENTORY, w.script):
            if script:
                p.live_state(script, shape(script), PLAYER, numbers)
        assert press(p, w.key) == name
        own = numbers[w.script or INVENTORY]
        part = (PLAYER, own, 2 if name == "inventory" else w.frame if w.exit < 0 else w.exit)
        for wrong in ((60,) + part[1:], (PLAYER, own + 100, part[2]), (PLAYER, own, part[2] + 1)):
            assert not p.feed_click(*wrong, w.x) and not p.feed_exit(*wrong) and p.open == name, (name, wrong)
        assert not p.feed_click(*part, "WidgetClicked")
        if w.exit < 0:
            assert not p.feed_exit(*part) and p.feed_click(*part, w.x), name
        else:
            assert not p.feed_click(*part, "OnClosed") and p.feed_exit(*part), name
        assert p.open is None and not p.feed_click(*part, w.x) and not p.feed_exit(*part), "shut already"


def test_script_data():
    p, numbers = with_windows("1")
    scripts = sorted({w.script for n, w in WINDOWS.items() if n in READY and w.script} | {HUD, INVENTORY})
    states = {s: shape(s) for s in scripts}
    states[HUD] = dict(states[HUD], branch_value=1 << 60, var_values={33: 100.0})

    def now():
        for s in scripts:
            states[s] = p.live_state(s, states[s], PLAYER, numbers, 60)
            kept = script_state.fitting_values(states[s], s)
            assert kept.keys() == states[s]["var_values"].keys(), f"script {s}: a value of the wrong kind"
        producer.encode_ds_payload([(numbers[s], s, states[s]) for s in scripts], producer.DS_SYNC_SIMULATED)
    now()
    shut = {s: states[s]["branch_value"] for s in scripts}
    assert shut == {s: 1 << 60 if s == HUD else 0 for s in scripts}
    for name in READY:
        w = WINDOWS[name]
        press(p, w.key)
        now()
        assert states[HUD]["branch_value"] == 1 << 60 | HUD_OPEN_BITS and states[HUD]["var_values"][33] == 100.0
        assert [a.netid for a in states[HUD]["var_values"][HUD_VISIBLE].items] == [w.asset]
        for s in scripts:                                    # only the open window's conditions are true
            if s != HUD:
                assert states[s]["branch_value"] == (w.bits or 1 if s == INVENTORY and name == "inventory" else
                                                     w.bits if s == w.script else 0), (name, s)
        if w.script:
            values = states[w.script]["var_values"]
            assert values[w.enum].netid == w.asset and all(values[m] is True for m in w.yes)
            links = {m: (values[m].entity, values[m].instance, values[m].node) for m, _ in w.own}
            assert links == {m: (PLAYER, numbers[w.script], node) for m, node in w.own}
            if w.layer >= 0:
                assert (values[w.layer].instance, values[w.layer].node) == (numbers[HUD], 25)
    press(p, ESCAPE)
    now()
    assert {s: states[s]["branch_value"] for s in scripts} == shut and HUD_VISIBLE not in states[HUD]["var_values"]
    assert not any(states[w.script]["var_values"].get(m) for w in WINDOWS.values() if w.script in states for m in w.yes)


def test_other_values_of_a_script_stay():
    p, numbers = with_windows("1")
    state = dict(shape(719), var_values={7: 2.0}, branch_value=1 << 20)
    for keys, on in (([], 0), ([WINDOWS["social"].key], 1), ([ESCAPE], 0)):
        press(p, *keys)
        state = p.live_state(719, state, PLAYER, numbers)
        assert state["var_values"][7] == 2.0 and state["branch_value"] == 1 << 20 | on << 12, keys


def test_the_inside_of_the_crafting_window():
    p, _ = with_windows("crafting")
    assert "356" not in p.body_scripts("279").split(","), "off without its own setting"
    os.environ["ALTA_CRAFT_INSIDE"] = "1"
    try:
        assert "356" not in with_windows("map")[0].body_scripts("279").split(",")
        p, numbers = with_windows("crafting")
        state = p.live_state(356, shape(356), PLAYER, numbers)
        kinds = shape(356)["var_kinds"]
        assert [kinds[m][0] for m in (8, 11, 12, 13, 14, 16, 25)] == [16, 16, 12, 12, 16, 8, 1]
        assert shape(880)["var_kinds"][3] == kinds[12], "the same kind as the purse's function, which works (run 145804)"
        assert script_state.fitting_values(state, 356).keys() == state["var_values"].keys()
        plain = producer.encode_ds_payload([(numbers[356], 356, state)], producer.DS_SYNC_SIMULATED)
        os.environ["ALTA_CRAFT_INSIDE"] = "menu"
        with_menu = producer.encode_ds_payload([(numbers[356], 356, p.live_state(356, shape(356), PLAYER, numbers))],
                                               producer.DS_SYNC_SIMULATED)
        w = producer.BitWriter()
        producer.write_creation(w, windows.craft_creation())
        r = producer.BitReader(w.to_bytes(), w.num_bits)
        assert [r.read_bit(), r.read_bit(), producer.read_netid(r), r.read_bit()] == [1, 0, windows.CRAFTING_CONFIG, 0]
        assert state["creation"] == [] and with_menu.num_bits == plain.num_bits + w.num_bits - 2, "only that is added"
    finally:
        os.environ.pop("ALTA_CRAFT_INSIDE")
    assert sim.name_to_netid("/Game/Alta/Gameplay/Core/Components/Crafting/CraftingConfigs/STUI_CraftingConfig_Handcraft."
                             "STUI_CraftingConfig_Handcraft") == windows.HAND_CONFIG


# The only exits those two parts have (READ from the assets, ds/world/window_actions.json): the number of the value's type.
CRAFT_X, MAP_X = 0xd610cd0bbf28e360, 0xc62e194c84f54b3d    # nothing in it; {ShowMap: false}
UNREADABLE = 0x866e9e816b44165b


def leaves(number, frame, entity, instance, state, kind, members=0):
    """The game's report of a signal that left a part only it runs, with a value of the type `kind`, its members all 0."""
    c = Changes()
    c.changed(), c.changed()
    c.number(number)
    c.changed(), c.number(frame)
    c.same()                                                 # UserWidgetInputs
    c.changed(), c.changed()                                 # ClientOnlyExitInputs, its length
    c.raw("00")
    c.w.write_bits(1, 4)
    c.same()
    c.changed(), c.changed(), c.changed()                    # element, SourceNodeId, Data
    c.number(entity), c.number(instance), c.number(state, 16)
    c.changed(), c.changed(), c.changed()                    # Data, its own data, its type
    c.raw("111" "1110" "0")
    c.w.write_bits(kind, 64)
    if kind == UNREADABLE:
        c.w.write_bits(0x5a5a5a5a, 32)
    c.same(members + 1)                                      # the members, LinkIndex
    return c.end()


def test_in_the_running_server():
    os.environ["ALTA_WINDOWS"] = "1"
    try:
        with Clock() as clock:
            server = new_server()
            game = in_the_world(server, clock)
            play(server, game, clock, [WINDOWS["character"].key])
            assert server.panels.open == "character"
            play(server, game, clock)
            instances = server.panels._instances[1]
            number = 0

            def once(make, *more):
                nonlocal number
                number += 1
                play(server, game, clock, shots=[(number, make(number, frame_number(server), *more))])
                return server.panels.open
            hud = lambda event: (PLAYER, instances[HUD], HUD_BAR, event)
            for name in READY[2:]:
                assert once(one_shot, hud(WINDOWS[name].event)) == name
            assert once(one_shot, hud("Map")) == "map"
            assert once(leaves, PLAYER, instances[611], 6, MAP_X, 1) is None, "the X of the map"
            assert once(one_shot, hud("Map")) == "map"
            assert once(leaves, PLAYER, instances[611], 6, UNREADABLE) is None, "also with a value that cannot be read"
            assert once(one_shot, hud("Craft")) == "crafting"
            assert once(leaves, PLAYER, instances[1218], 5, CRAFT_X) is None, "the X of the crafting window"
            assert once(one_shot, hud("Social")) == "social"
            assert once(one_shot, (PLAYER, instances[719], 3, "Close")) is None
            play(server, game, clock, [TAB])
            assert server.panels.open == "inventory"
    finally:
        os.environ.pop("ALTA_WINDOWS")


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as ex:                          # noqa: BLE001 - show every one that fails
                import traceback
                failed += 1
                print("FAIL", name, "-", type(ex).__name__, str(ex)[:300], traceback.format_exc().splitlines()[-3])
    print("all passed" if not failed else f"{failed} failed")
    sys.exit(bool(failed))
