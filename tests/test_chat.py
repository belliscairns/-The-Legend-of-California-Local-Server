"""The chat box (script 1335), the bar with the panel names and the money's encoders. Offline."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds import hud
from ds.unreal.bitio import BitReader, BitWriter
from ds.world import chat, panels, producer, purse, script_state, sim

NUMBERS = {279: 4, 650: 8, 703: 9, 1335: 10, 880: 11}      # script -> its instance on the body


def _shape(netid):
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return script_state.state_for(sim.ADIC_RECORDS[netid], producer.DS_SYNC_SIMULATED)


def _encodes(netid, state):
    assert script_state.fitting_values(state, netid).keys() == state["var_values"].keys()    # no value of a wrong kind
    producer.encode_ds_payload([(NUMBERS[netid], netid, state)], producer.DS_SYNC_SIMULATED)


def test_the_box_opens_to_type_and_shuts():
    p = panels.HudPanels()
    assert p.body_scripts("12:c,279:1000").endswith(",1335:7") and p.body_scripts("12:c") == "12:c"
    p.feed_input([chat.CHAT_KEY])
    assert not p.chat.typing                                # no box in the game yet
    p.feed_input([])
    shut = p.live_state(1335, _shape(1335), 3, NUMBERS)
    assert shut["branch_value"] == 7 and set(shut["var_values"]) == {0, 4}
    _encodes(1335, shut)
    p.feed_input([chat.CHAT_KEY])
    typing = p.live_state(1335, shut, 3, NUMBERS)
    assert p.in_window and p.open is None                   # a click in the chat throws no punch
    assert p.version == 1 and typing["branch_value"] == 7 | chat.TYPING_BIT and set(typing["var_values"]) == {0, 2, 4}
    _encodes(1335, typing)
    p.feed_input([])
    p.feed_input([panels.INVENTORY_KEY])                    # a letter typed in the chat opens no panel
    assert p.open is None
    assert p.feed_click(3, 10, 10, "OnDesireChanged", ['"false"']) and not p.chat.typing and not p.in_window
    assert p.feed_click(3, 10, 10, "OnDesireChanged", ['"true"']) and p.chat.typing      # the quote marks are the game's
    assert p.feed_click(3, 10, 10, "OnDesireChanged", ['"false"']) and not p.chat.typing
    again = p.live_state(1335, typing, 3, NUMBERS)
    assert again["branch_value"] == 7 and set(again["var_values"]) == {0, 4}


def test_what_was_typed():
    w = BitWriter()
    for text in ("Channel", "hello there"):
        hud._text_param(w, text, True)
    assert chat.read_message(w.to_bytes(), w.num_bits) == ("Channel", "hello there")
    hud.build_chat_message("x" * chat.LONGEST, sender_display_name="y" * 40)       # raises when too long for one call


def test_the_first_line_comes_once():
    now = [0.0]
    c = chat.Chat(clock=lambda: now[0])
    c.live_state(1335, _shape(1335), 3, NUMBERS)
    assert c.hello() == ""
    now[0] = chat.HELLO_AFTER + 1
    assert c.hello() and c.hello() == ""


def test_the_bar_with_the_panel_names():
    p = panels.HudPanels()
    p.live_state(279, _shape(279), 3, NUMBERS)
    assert p.feed_click(3, 4, 77, "Inventory") and p.open == "inventory"
    assert not p.feed_click(3, 4, 77, "Map") and p.open == "inventory"
    assert p.feed_click(3, 4, 77, "CloseAll") and p.open is None and not p.feed_click(3, 4, 77, "CloseAll")


def test_money_encodes():
    state = purse.Purse({"cash": 125, "coins": 20.5}).live_state(880, _shape(880), 3, NUMBERS)
    _encodes(880, state)
    w = BitWriter()
    purse.FunctionRef(3, 11, 9).write_delta(w)
    assert w.num_bits > 3 * 32


def test_the_currency_library_carries_its_two_tables():
    shape = _shape(4915)
    assert shape["branch_bits"] == 3 and shape["var_members"] == 2       # recorded in run 142232
    state = purse.library_state(4915, shape)
    assert script_state.fitting_values(state).keys() == {0, 1}
    producer.encode_ds_payload([(3, 4915, state)], producer.DS_SYNC_SIMULATED)
    assert purse.library_state(520, _shape(520)) == _shape(520), "the item library is left as it was"
    os.environ["ALTA_MONEY"] = "125"
    try:
        assert purse.library_scripts() == (4915,) and purse.from_env().amounts == {771: 125.0}
    finally:
        del os.environ["ALTA_MONEY"]
    assert purse.library_scripts() == () and purse.from_env() is None


def test_one_copy_per_currency_for_the_money_line():
    body = [(n, netid, _shape(netid)) for netid, n in NUMBERS.items()]
    out = purse.Purse({"cash": 125}).with_copies(body)
    assert [row[:2] for row in out[-2:]] == [(12, 801), (13, 801)] and len(out) == len(body) + 2
    cash, coins = out[-2][2], out[-1][2]
    assert cash["parent"] == coins["parent"] == 9 and (cash["branch_value"], coins["branch_value"]) == (3, 1)
    assert script_state.fitting_values(cash, 801).keys() == {0, 1} and coins["var_values"].keys() == {1}
    panel = next(state for _, netid, state in out if netid == 703)
    # the list, read back the way the game does (1472c86f0): one more, the number, the asset as 8 raw bytes
    told = panel["custom_data"][4]
    r, number, seen = BitReader(told.to_bytes(), told.num_bits), 0, []
    while r.read_bit():
        assert r.read_bit() == 0 and r.read_bit() == 0      # 4 bits follow, not negative
        number += r.read_bits(4)
        assert r.read_bit() == 1 and [producer._read_run(r) for _ in range(4)] == [0] * 4
        assert r.read_bits(32) == producer.TAG_DSAS
        seen.append((number, r.read_bits(32) | r.read_bits(32) << 32))
        assert producer._read_run(r) == 0
    assert seen == [(12, sim.ADIC_RECORDS[771]), (13, sim.ADIC_RECORDS[849])] and r._pos == told.num_bits
    # and in the script data, with the state's number and the copy's parent in front (148b07e50, 148b0ad80)
    plain = [(n, netid, {k: v for k, v in state.items() if k != "var_values"}) for n, netid, state in out]
    w = producer.encode_ds_data(plain, producer.DS_SYNC_SIMULATED)
    r = BitReader(w.to_bytes(), w.num_bits)
    assert r.read_bit() == 1
    back = {i["id"]: i for i in producer.decode_ds_data(r)["instances"]}
    assert back[12]["parent"] == 9 and "parent" not in back[9] and list(back[9]["custom_data"]) == [4]
    producer.encode_ds_payload(out, producer.DS_SYNC_SIMULATED)
    assert purse.Purse({"cash": 1}).with_copies(body[:2]) == body[:2]        # no inventory panel, no copies


def test_the_servers_own_messages_can_be_off():
    from ds.world import hud_status
    said, kept, hint = [], chat._messages, hud_status.hint
    hud_status.hint = lambda text: said.append(text) or True
    try:
        now = [0.0]
        c = chat.Chat(clock=lambda: now[0])
        c._since = 0.0
        now[0] = 60.0
        chat.show_messages(False)
        c.lines.append("+2 stone")
        c.lines.extend(["You work on a Pine", "A bite! Pull now: right mouse button, or /fish pull."])
        assert c.lines == [] and said == ["A bite! Click the right mouse button"]
        c.lines.answer(["second line of /help"])
        assert c.hello() == "second line of /help" and c.hello() == ""       # an answer comes, the greeting does not
        chat.show_messages(True)
        c.lines.append("+2 stone")
        assert c.hello() == "+2 stone" and len(said) == 1
        for line, short in (("Dead doe: hold F for 5 seconds to skin it.", "Hold F for 5 seconds to skin it"),
                            ("Skinning the doe: keep F held for 5 seconds.", "Hold F for 5 seconds to skin it"),
                            ("You need a skinning knife to skin it.", "You need a skinning knife"),
                            ("Stronghold Chest: defeat 3 more of its guards first", "Locked: defeat its guards first"),
                            ("Small Chest: 2 stone stays in it, no room", "Your backpack could not take all of it"),
                            ("That costs 5 coins and you have 1 coin", "You cannot pay for that"), ("+2 stone", None)):
            assert chat.hint_for(line) == short, line
        assert all(hud_status.plain(short) == short for _, short in chat.HINTS) and len({s for _, s in chat.HINTS}) < 45
    finally:
        chat._messages, hud_status.hint = kept, hint


def test_the_start_has_them_off():
    kept = os.environ.pop("ALTA_CHAT_MESSAGES", None), chat._messages
    try:
        chat._messages = None
        assert chat.messages_on()
        os.environ["ALTA_CHAT_MESSAGES"] = "0"
        assert not chat.messages_on()
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        assert 'setdefault("ALTA_CHAT_MESSAGES", "0")' in open(os.path.join(root, "ds", "play.py"), encoding="utf-8").read()
        assert 'set "ALTA_CHAT_MESSAGES=0"' in open(os.path.join(root, "switches/base_switches.bat"), encoding="utf-8").read()
    finally:
        chat._messages = kept[1]
        os.environ.pop("ALTA_CHAT_MESSAGES", None)
        if kept[0] is not None:
            os.environ["ALTA_CHAT_MESSAGES"] = kept[0]


if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn(); n += 1; print("ok", name)
    print(n, "tests passed")
