"""The inventory panel: which keys open and close it, and the script data the game gets for it."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.world import panels, producer, script_state, sim
from ds.world.panels import ESCAPE, HUD, HUD_OPEN_BITS, INVENTORY, INVENTORY_KEY, TAB, HudPanels


def test_keys():
    p = HudPanels()
    p.feed_input([ESCAPE])
    assert (p.open, p.version) == (None, 0)                  # Escape alone is the game menu's
    p.feed_input([INVENTORY_KEY])
    p.feed_input([INVENTORY_KEY])                            # still held: one press, one change
    assert (p.open, p.version) == ("inventory", 1)
    p.feed_input([])
    p.feed_input([ESCAPE])
    assert (p.open, p.version) == (None, 2)
    p.feed_input([TAB])
    assert p.open == "inventory"
    p.feed_input([])
    p.feed_input([INVENTORY_KEY])
    assert p.open is None


def test_script_data():
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    assert sim.name_to_netid("/Game/Alta/UI/HUD/Panels/Inventory/STUI_EInventoryPanel.STUI_EInventoryPanel") == \
        panels.PANEL_ASSET["inventory"]
    shape = {n: script_state.state_for(sim.ADIC_RECORDS[n], producer.DS_SYNC_SIMULATED) for n in (HUD, INVENTORY)}
    shape[HUD] = dict(shape[HUD], branch_value=1 << 60, var_values={33: 100.0})
    numbers, p = {HUD: 4, INVENTORY: 9}, HudPanels()
    now = lambda n, st: p.live_state(n, st, 3, numbers, 60)
    shut = {n: now(n, shape[n]) for n in shape}
    assert shut[HUD]["branch_value"] == 1 << 60 and shut[HUD]["var_values"] == {33: 100.0}
    assert shut[INVENTORY]["branch_value"] == 0 and panels.INV_VISIBLE not in shut[INVENTORY]["var_values"]
    p.feed_input([INVENTORY_KEY])
    seen = {n: now(n, shut[n]) for n in shape}
    assert seen[HUD]["branch_value"] == 1 << 60 | HUD_OPEN_BITS and seen[HUD]["var_values"][33] == 100.0
    assert seen[INVENTORY]["branch_value"] == 1
    for n, st in seen.items():                               # nothing is dropped as the wrong kind, and it encodes
        assert script_state.fitting_values(st, n).keys() == st["var_values"].keys()
        producer.encode_ds_payload([(numbers[n], n, st)], producer.DS_SYNC_SIMULATED)
    p.feed_input([])
    p.feed_input([INVENTORY_KEY])
    again = {n: now(n, seen[n]) for n in shape}
    assert again[HUD]["branch_value"] == 1 << 60 and again[HUD]["var_values"] == {33: 100.0}
    assert again[INVENTORY]["branch_value"] == 0
    assert now(12, {"var_members": 38}) is None


def test_an_update_is_dated_at_the_key_press():
    from ds.server import DSProtocol as Server
    s = Server.__new__(Server)
    assert s.update_frame(100) == 100                                       # no input yet: now
    s.input_seen, s.input_changed = 103, 102
    assert s.update_frame(101) is None                                      # the server is not there yet
    assert s.update_frame(103) is None                                      # nor is the game surely past it
    s.input_seen = 104
    assert s.update_frame(103) == 102 and s.update_frame(104) == 102        # the frame of the press itself
    s.input_seen = 300
    assert s.update_frame(299) == 297                                       # nothing pressed lately
    assert s.update_frame(400) == 400                                       # the game is paused


if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn(); n += 1; print("ok", name)
    print(n, "tests passed")
