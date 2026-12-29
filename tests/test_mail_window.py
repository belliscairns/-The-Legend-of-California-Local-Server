"""The game's own mail window (ds/world/mail_window.py, ALTA_MAIL_WINDOW, ALTA_MAILBOX). Offline. SEEN in a game are only
the steps icon and frame (runs 093213, 094230); what this file checks is the form of what is sent, not what the game draws.
Hooks 8 to 10 of the note (producer.py, server.py) are put in by this file for the time of a test.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_mail_window.py"""
import inspect
import json
import logging
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import mail, mail_window as W, panels, producer, purse, script_state, sim, windows  # noqa: E402
from ds.world.inventory import EntityRef  # noqa: E402
from tests.test_windows import PLAYER, shape  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "emulator_out")
READER = os.path.join(OUT, "swarm4", "game-side", "reader")
NAMES = (W.SWITCH, W.BOX_SWITCH, W.BITS_SWITCH, W.LINK_SWITCH)
HOOK_8_AT = ('        parent = state.get("parent")\n'
             '        if parent:                       # 148b0ad80: reference 0 is this entity, instance 0\n')
HOOK_8 = ('        parent = state.get("parent")\n'
          '        link = state.get("link")         # a procedure\'s part: its two ends (mail_window.write_link, ALTA_MAIL_WINDOW)\n'
          '        if link:\n'
          '            from .mail_window import write_link\n'
          '            write_link(p, link)\n'
          '        elif parent:                     # 148b0ad80: reference 0 is this entity, instance 0\n')


class Producer:
    """Hook 8 of the note put into producer.encode_ds_payload for the time of a test, by its own two anchor lines: so the
    test also says that the hook still fits the file. Does nothing when the hook is in already."""

    def __enter__(self):
        self.kept, self.known = producer.encode_ds_payload, list(W._link_hook)
        source = inspect.getsource(producer.encode_ds_payload)
        if 'state.get("link")' not in source:
            assert source.count(HOOK_8_AT) == 1, "hook 8 no longer fits ds/world/producer.py"
            exec(compile(source.replace(HOOK_8_AT, HOOK_8), producer.__file__, "exec"), producer.__dict__)
        W._link_hook.clear()
        return self

    def __exit__(self, *_):
        producer.encode_ds_payload = self.kept
        W._link_hook[:] = self.known


class Paged:
    """Hooks 9 and 10 of the note for the time of a test: ds/server.py calls mail_window.with_page right after each
    tip_widget.with_tip. `last` is the body's list of instances as it went out last."""

    def __enter__(self):
        from ds.world import tip_widget
        self.kept, self.paged, self.last = tip_widget.with_tip, W._paged, []

        def with_tip(instances, entity):
            self.last = W.with_page(self.kept(instances, entity), entity)
            return self.last
        tip_widget.with_tip = with_tip
        return self

    def __exit__(self, *_):
        from ds.world import tip_widget
        tip_widget.with_tip, W._paged = self.kept, self.paged
BODY = "12,225,279,34,9,0,365,650,703"


class switches:
    """The settings of this file for one test, and as they were afterwards."""

    def __init__(self, window="", box="", bits="", link=""):
        self.now = {W.SWITCH: window, W.BOX_SWITCH: box, W.BITS_SWITCH: bits, W.LINK_SWITCH: link}

    def __enter__(self):
        self.before, self.joined, self.parts = {k: os.environ.get(k) for k in NAMES}, W._now, dict(W._parts)
        self.announced = dict(producer.ANNOUNCED)
        for k in NAMES:
            os.environ.pop(k, None)
        os.environ.update({k: v for k, v in self.now.items() if v})
        W._now = None
        W._parts.clear()

    def __exit__(self, *_):
        W._now = self.joined
        W._parts.clear(), W._parts.update(self.parts)
        producer.ANNOUNCED.clear(), producer.ANNOUNCED.update(self.announced)
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def part(name):
    """(states, actions, bits, {variable name: its member as Simulated}) of one part of DR_Player_Mail, from the reader's print."""
    text = open(os.path.join(READER, "out", "DR_Player_Mail.txt"), encoding="utf-8").read()
    block = re.search(r"^======== DR_Player_Mail : %s   .*?(?=^========|\Z)" % re.escape(name), text, re.S | re.M)[0]
    head = re.search(r"(\d+) states, (\d+) actions, (\d+) branch bits", block)
    members = {m[2]: int(m[1]) for m in re.finditer(r"^  v\d+ .*? sim +(\d+)  \^*(\w+):", block, re.M)}
    return int(head[1]), int(head[2]), int(head[3]), members, block


def body(step):
    """The body's script instances as the server puts them together, with the hooks of the note in."""
    extra = W.body_scripts(BODY)
    instances = [(3 + n, int(s.partition(":")[0]), shape(int(s.partition(":")[0])) or {}) for n, s in enumerate(extra.split(","))
                 if int(s.partition(":")[0])]
    instances = W.with_copies(instances)
    numbers = {netid: number for number, netid, _ in instances}
    return instances, numbers


def test_the_numbers_are_the_games():
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    base = "/Game/Alta/Gameplay/Player/DR_Player_Mail.DR_Player_Mail:"
    for name, netid in (("RootScript", W.PLAYER_MAIL), ("RootScript_Cheats", W.CHEATS), ("RootScript_Proxy1", W.INBOX),
                        ("RootScript_EachInbox", W.EACH_INBOX), ("RootScript_EachMail", W.EACH_MAIL)):
        assert sim.name_to_netid(base + name + "_Compiled") == netid, name
    assert sim.name_to_netid("/Game/Alta/Gameplay/Systems/Mail/DR_MailManager.DR_MailManager:RootScript_Compiled") == W.MANAGER
    assert sim.name_to_netid("/Game/Alta/Gameplay/Systems/Mail/DR_Mail.DR_Mail:RootScript_Compiled") == W.LETTER
    assert sim.name_to_netid("/Game/Alta/Gameplay/Systems/Jobs/STUI_EMail.STUI_EMail") == W.PANEL
    states, actions, bits, members, block = part("RootScript")
    assert (states + actions, bits, members["MailManagers"]) == (W.PLAYER_MAIL_NODES, 4, W.MANAGERS)
    for bit, line in ((0, "[0] Create Component State  {bit 0}"), (1, "[2] Condition State    {bit 1}"),
                      (2, "[3] Widget State  {bit 2}"), (3, "if Self().ICheats.WhileEnabled  {bit 3}")):
        assert line in block, line
    assert (W.MANAGER_MADE, W.UNREAD, W.ICON, W.CHEATS_ON) == (1, 2, 4, 8)
    assert "[%d] For Each Index State  {inside: part RootScript_Cheats}" % W.EACH_CHEAT in block and "Count: 1" in block
    states, actions, bits, members, block = part("RootScript_Cheats")
    assert bits == 23 and [members[n] for n in ("VisiblePanels", "panelWidget", "panelsWidget", "MailboxWidget", "PanelEnum",
                                                "SelectedMail", "TEMP_ShowFromConsole")] == [
        W.C_VISIBLE, W.C_PANEL_WIDGET, W.C_PANELS_WIDGET, W.C_MAILBOX_WIDGET, W.C_ENUM, W.C_SELECTED, W.C_SHOWN]
    assert "[15] Condition State    {bit 8}" in block and "[%d] Widget State  {bit 21}" % W.C_FRAME in block
    assert "[18] Invoke Procedure Entity State  {bit 22}" in block and "PanelOff: <- %d.%s" % (W.C_FRAME, W.X_BUTTON) in block
    assert 'Title: Text("GameUI","PanelHeader.Mail")' in block and "^PanelEnum" not in block      # it reads only its own
    states, actions, bits, members, block = part("RootScript_Proxy1")
    assert (states + actions, bits) == (W.INBOX_NODES, 13)
    assert [members[n] for n in ("VisibleMail", "StickyMail", "DisplayedMail", "MailboxWidget")] == [
        W.I_VISIBLE, W.I_STICKY, W.I_DISPLAYED, W.I_WIDGET]
    for line in ("[0] Procedure In  {bit 0}", "[%d] Widget State  {bit 3}" % W.I_MAILBOX, "[13] Named Child Widget State  {bit 4}",
                 "[%d] For Each Value State  {bit 8, inside: part RootScript_EachInbox}" % W.I_EACH_INBOX,
                 "[25] Procedure Out  {bit 12}"):
        assert line in block, line
    states, actions, bits, members, block = part("RootScript_EachInbox")
    assert (states + actions, bits) == (W.EACH_INBOX_NODES, 3)
    assert [members[n] for n in ("MailListFiltered", "InboxWidget", "Manager")] == [W.E_LIST, W.E_WIDGET, W.E_MANAGER]
    assert "[%d] Widget State  {bit 1}" % W.E_LIST_WIDGET in block
    assert "[%d] For Each Value State  {bit 2, inside: part RootScript_EachMail}" % W.E_EACH_MAIL in block
    states, actions, bits, members, block = part("RootScript_EachMail")
    assert bits == 2 and members["Mail"] == W.M_MAIL and "[%d] Widget State  {bit 1}" % W.M_ROW in block
    assert "<- %d.%s" % (W.M_ROW, W.CLICKED) in block and "Title: Mail.IMail.Info.Title" in block
    manager = open(os.path.join(READER, "out", "DR_MailManager.txt"), encoding="utf-8").read()
    for line in ("sim   1  Mail: EntityArray", "sim   3  Owners: EntityArray", "[0] Implement in State  {bit 0}",
                 "[1] Implement Out State  {bit 1}", "[4] Condition State  if Owners  {bit 5}"):
        assert line in manager, line
    letter = open(os.path.join(READER, "out", "DR_Mail.txt"), encoding="utf-8").read()
    for line in ("rem   0 view   0 sim   0  Info: Record = MailInfo", "[0] Implement in State  {bits 0-1}",
                 "[2] Implement Out State  {bit 2}"):
        assert line in letter, line
    types = json.load(open(os.path.join(OUT, "ghidra", "out", "step6", "i1items", "global_types.json")))
    names = [m[0] for m in types[str(W.MAIL_INFO)]["members"]]
    assert len(names) == W.MAIL_INFO_MEMBERS and names[W.TITLE] == "Title" and names[W.SENDER_NAME] == "SenderNameOverride"
    trade = open(os.path.join(HERE, "..", "data", "trade.json"), encoding="utf-8").read()
    assert '"mailbox_tier1":{"base":"item","mesh":%d,' % W.MAILBOX_MESH in trade
    for step in W.STEPS:
        assert W.kinds_fit(step) == "", W.kinds_fit(step)
    assert sim.name_to_netid("/Game/Alta/Gameplay/Systems/Mail/DR_Mail.DR_Mail:RootScript_Proxy2_Compiled") == W.PAGE
    states, actions, bits, members, block = part("RootScript_Proxy1")
    assert (members["SelectedMailWidget"], members["SelectedMail"]) == (W.I_SELECTED_WIDGET, W.I_SELECTED)
    assert "[20] Condition State  if SelectedMail  {bit 9}" in block and "[21] Invoke Procedure Entity State  {bit 10}" in block
    assert "^MailManagers" in block, "it reads the variables of the script that defines it"
    page = re.search(r"^======== DR_Mail : RootScript_Proxy2   .*?(?=^========)", letter, re.S | re.M)[0]
    for line in ("NetId %d   6 states, 5 actions, 5 branch bits" % W.PAGE, "sim   %d  MailWidget: NodeHandle" % W.P_WIDGET,
                 "sim   %d  procSrc: Entity" % W.P_SRC, "[0] Procedure In  {bit 0}", "if !^Info.IsDraft  {bit 1}",
                 "[%d] Widget State  {bit 2}" % W.P_MAIL, "[3] Predicting Client Only  {bit 3", "[5] Procedure Out  {bit 4}",
                 "<- %d.%s" % (W.P_MAIL, W.TAKE_ALL), "Title: ^Info.Title", "Container: procSrc"):
        assert line in page, line
    for line in ("rem   %d view   1 sim   2  CachedAttachments: RecordArray" % W.L_ATTACHED,
                 "rem   %d view   4 sim   5  ReadBy: EntityArray" % W.L_READ_BY, "Item: Attachment.Item", "Count: Attachment.Stack.Count"):
        assert line in letter, line
    assert (names[W.BODY], names[W.IS_DRAFT]) == ("Body", "IsDraft")
    for (number, count), wanted in ((W.CACHED_ITEM, ["Item", "Stack"]), (W.ITEM_INFO, ["DCR", "Quality"])):
        assert [m[0] for m in types[str(number)]["members"]] == wanted and count == len(wanted)
    stack = [m[0] for m in types[str(W.ITEM_STACK[0])]["members"]]
    assert len(stack) == W.ITEM_STACK[1] and (stack[W.IS_COUNT], stack[W.IS_PICKED_UP]) == ("Count", "HasBeenPickedUp")
    from ds.world import inventory
    assert W.ITEM_STACK == (inventory.ITEM_STACK_TYPE, inventory.ITEM_STACK_MEMBERS), "the record the backpack is made of (SEEN)"
    taken = open(os.path.join(HERE, "..", "..", "project-status", "05-entity-sync", "ANNOUNCING_NUMBERS.md"), encoding="utf-8").read()
    rows = [line for line in taken.splitlines() if line.startswith("| 12")]
    mine = [line for line in rows if "mail_window.py" in line]
    assert len(mine) <= 1 and all(line.startswith("| %d to %d |" % (W.TEXT_FIRST, W.TEXT_LAST)) for line in mine), mine
    used = {int(n) for line in rows if line not in mine for n in re.findall(r"\b(12[3-9]\d\d)\b", line.split("|")[1])}
    spans = [tuple(map(int, re.findall(r"\d+", line.split("|")[1])[:2])) for line in rows if line not in mine]
    assert not used & set(range(W.TEXT_FIRST, W.TEXT_LAST + 1)), used
    assert not [span for span in spans if len(span) == 2 and span[0] <= W.TEXT_LAST and span[1] >= W.TEXT_FIRST], spans
    assert max(len(sim.ADIC_RECORDS), 12281) <= W.TEXT_FIRST
    print("the numbers are the game's own (dictionary, reader, layouts, record list): OK")


def test_off_changes_nothing():
    with switches():
        assert W.level() == "" and W.body_scripts(BODY) == BODY
        instances = [(3, 279, shape(279)), (4, W.PLAYER_MAIL, shape(W.PLAYER_MAIL))]
        assert W.with_copies(instances) is instances and not W._parts
        for netid in (W.PLAYER_MAIL, W.CHEATS, W.INBOX, 279, 703):
            assert W.live_state(netid, shape(netid), PLAYER, {279: 5}) is None
        assert W.joined(object()) is None and W._now is None
        assert not W.feed_click(PLAYER, 9, 0, W.CLICKED) and W.command("take 3") is None
        assert W.command("open") is None and W.command("test") is None, "off: /mail answers as before"
        W.feed_input([25])
        assert W.NAME not in windows.WINDOWS and W.NAME not in panels.PANEL_ASSET
        assert not [n for n in producer.ANNOUNCED if W.TEXT_FIRST <= n <= W.TEXT_LAST]
        assert W.with_page(instances, PLAYER) is instances, "off: hooks 9 and 10 give the list back as it is"
    for word, step in (("1", "icon"), ("frame", "frame"), ("LETTERS", "letters"), ("page", "page"), ("tiles", "tiles"),
                       ("nonsense", ""), ("0", "")):
        assert W.level(word) == step
    with switches("icon"):
        assert W.body_scripts("12,225") == "12,225", "without the HUD script there is nothing to put it in"
    print("off: no script, no copy, no state, no window name, no number: OK")


def bits(w):
    return [w.to_bytes()[i >> 3] >> (i & 7) & 1 for i in range(w.num_bits)]


def test_the_lists_of_copies():
    """The index form bit by bit, and the entity form against the money lines' (the same reader, another value type)."""
    one = bits(W.index_copies([(21, 0)]))
    alone = producer.BitWriter()
    producer._write_int16_delta(alone, 21)
    assert one == [1] + bits(alone) + [1, 1, 1] + [0]
    assert bits(W.index_copies([])) == [0]
    two = bits(W.index_copies([(21, 0), (23, 5)]))
    step = producer.BitWriter()
    producer._write_int16_delta(step, 2)
    assert two == [1] + bits(alone) + [1, 1, 1] + [1] + bits(step) + [0] + [1, 0, 1, 0] + [0]
    money = bits(purse.copies_list([(21, 771)], purse.asset_id))
    mine = bits(W.entity_copies([(21, 9100)]))
    head = 1 + len(bits(alone)) + 1                      # one more, the number, "the value changed"
    assert mine[:head] == money[:head]
    tag = [producer.TAG_PRIM >> i & 1 for i in range(32)]
    dsas = [0x44534173 >> i & 1 for i in range(32)]
    at, theirs = "".join(map(str, mine)).find("".join(map(str, tag))), "".join(map(str, money)).find("".join(map(str, dsas)))
    assert at == theirs > head, "the same questions before the value: the struct, element 0, Value, and the value's own"
    number = producer.BitWriter()
    producer._write_int_delta(number, 9100)
    assert mine[at + 32:at + 32 + number.num_bits] == bits(number)
    assert mine[at + 32 + number.num_bits:] == money[theirs + 32 + 64:], "and the same end"
    print("the lists of copies: the index form as READ, the entity form as the money lines' with a number for the asset: OK")


def test_each_step_can_be_written():
    """What each step puts on the body, written as the game would get it, and how many bits it adds (MEASURED)."""
    sizes = {}
    at = ("",) + W.STEPS
    for step in at:
        with switches(step), Producer():
            instances, numbers = body(step)
            scripts = [netid for _, netid, _ in instances]
            assert (W.PLAYER_MAIL in scripts) == bool(step)
            assert (W.CHEATS in scripts) == (at.index(step) >= at.index("frame"))
            assert (W.INBOX in scripts) == (at.index(step) >= at.index("inbox"))
            assert (scripts.count(W.EACH_INBOX), scripts.count(W.EACH_MAIL), scripts.count(W.MANAGER)) == (
                (1, W.SLOTS, 1) if at.index(step) >= at.index("letters") else (0, 0, 0))
            assert W.PAGE not in scripts, "the page is only there while a letter is chosen"
            assert ("page" in W._parts) == (step in ("page", "tiles"))
            if "page" in W._parts:
                assert W._parts[W.EACH_INBOX] < W._parts["page"] < min(W._parts["rows"]) and W._parts["page"] not in numbers.values()
            assert [n for n, _, _ in instances] == sorted({n for n, _, _ in instances}), "numbers go up, none twice"
            made = [(n, netid, W.live_state(netid, state, PLAYER, numbers) or state) for n, netid, state in instances]
            for _, netid, state in made:
                assert script_state.fitting_values(state, netid).keys() == (state.get("var_values") or {}).keys() \
                    if state.get("var_values") else True, netid
            sizes[step] = producer.encode_ds_payload(made, producer.DS_SYNC_SIMULATED).num_bits
            by = {netid: state for _, netid, state in made}
            if step:
                assert by[W.PLAYER_MAIL]["branch_value"] == {"icon": 0}.get(step, W.CHEATS_ON), "no envelope; conditions only"
            if at.index(step) >= at.index("frame"):
                assert by[W.PLAYER_MAIL]["nodes"] == W.PLAYER_MAIL_NODES and list(by[W.PLAYER_MAIL]["custom_data"]) == [W.EACH_CHEAT]
                cheats = by[W.CHEATS]
                assert cheats["parent"] == numbers[W.PLAYER_MAIL] and cheats["branch_value"] == 0, "closed"
                assert cheats["var_values"][W.C_ENUM].netid == W.PANEL and W.C_VISIBLE not in cheats["var_values"]
                frame = cheats["var_values"][W.C_PANEL_WIDGET]
                assert (frame.entity, frame.instance, frame.node) == (PLAYER, numbers[W.CHEATS], W.C_FRAME)
                layer = cheats["var_values"][W.C_PANELS_WIDGET]
                assert (layer.instance, layer.node) == (numbers[279], W.HUD_PANEL_LAYER)
            if at.index(step) >= at.index("inbox"):
                assert "parent" not in by[W.INBOX] and by[W.INBOX]["branch_value"] == 0
                assert by[W.INBOX]["link"] == (PLAYER, (PLAYER, numbers[W.CHEATS]), (PLAYER, numbers[W.PLAYER_MAIL])), \
                    "called by the frame's part, defined by DR_Player_Mail"
                with switches(step, link="swap"):
                    again, _ = body(step)
                    turned = W.live_state(W.INBOX, next(st for _, net, st in again if net == W.INBOX), PLAYER, numbers)
                    assert turned["link"] == (PLAYER, (PLAYER, numbers[W.PLAYER_MAIL]), (PLAYER, numbers[W.CHEATS]))
                box = by[W.CHEATS]["var_values"][W.C_MAILBOX_WIDGET]
                assert (box.instance, box.node) == (numbers[W.INBOX], W.I_MAILBOX)
            if at.index(step) >= at.index("letters"):
                assert by[W.MANAGER]["branch_value"] == W.G_OWNED, "the condition alone"
                with switches(step, bits="all"):
                    again, _ = body(step)
                    full = {netid: W.live_state(netid, state, PLAYER, numbers) or state for _, netid, state in again}
                    assert full[W.MANAGER]["branch_value"] == W.G_BITS
                    assert full[W.PLAYER_MAIL]["branch_value"] == W.CHEATS_ON | W.MANAGER_MADE
                assert os.environ.get(W.SWITCH) == step and W.BITS_SWITCH not in os.environ and W._parts.get("rows")
                assert by[W.MANAGER]["var_values"][W.G_OWNERS].items == (EntityRef(PLAYER),)
                assert by[W.PLAYER_MAIL]["var_values"][W.MANAGERS].items == (EntityRef(PLAYER),)
                assert by[W.INBOX]["nodes"] == W.INBOX_NODES and list(by[W.INBOX]["custom_data"]) == [W.I_EACH_INBOX]
    assert sizes[""] < sizes["icon"] < sizes["frame"] < sizes["inbox"] < sizes["letters"] == sizes["page"] == sizes["tiles"]
    print("each step can be written; the body's script data grows by %s bits: OK" % ", ".join(
        f"{step} {sizes[step] - sizes['']}" for step in W.STEPS))


def test_the_two_ends_of_a_procedures_part():
    """write_link bit by bit (READ 148b0ad80), and beside the form the money lines are sent in (SEEN)."""
    def told(link):
        w = producer.BitWriter()
        W.write_link(w, link)
        return bits(w)

    def number(n):
        w = producer.BitWriter()
        producer._write_int_delta(w, n)
        return bits(w)

    def packed(n):
        from ds.world.inventory import write_int_packed
        w = producer.BitWriter()
        write_int_packed(w, n)
        return bits(w)
    # a copy of a "for each": played by instance 5 of this entity, and that is its source too
    assert told((3, (3, 5), (3, 5))) == [0] + [1] + number(5) + [0] + [1, 0] + [1, 0]
    with Producer():
        old = producer.encode_ds_payload([(6, W.EACH_MAIL, {"parent": 5})], producer.DS_SYNC_SIMULATED)
        new = producer.encode_ds_payload([(6, W.EACH_MAIL, {"link": (3, (3, 5), (3, 5))})], producer.DS_SYNC_SIMULATED)
        assert old.to_bytes() == new.to_bytes() and old.num_bits == new.num_bits, "the SEEN form is this form's simplest case"
        assert W.links_known()
    # the mailbox procedure: called by instance 21, defined by instance 20, all on this entity
    assert told((3, (3, 21), (3, 20))) == [0] + [1] + number(21) + [0] + [1, 0] + [1, 1] + number(20)
    # the page of a letter: called by instance 22 of this entity, defined by instance 1 of thing 9100
    assert told((3, (3, 22), (9100, 1))) == [0] + [1] + number(22) + [0] + [1, 1] + packed(9100) + [1, 1] + number(1)
    # and turned round (ALTA_MAIL_WINDOW_LINK=swap): played by the letter, its source is the caller
    assert told((3, (9100, 1), (3, 22))) == [1] + packed(9100) + [1] + number(1) + [0] + [1, 1] + packed(3) + [1, 1] + number(22)
    assert packed(9100) == [1, 0, 0, 1, 1, 0, 0, 0] + [0, 1, 1, 1, 0, 0, 0, 1], "12 with 'more', then 71: 71 * 128 + 12"
    for bad in ((3, (0, 0), (3, 1)), (0, (3, 5), (3, 1))):
        try:
            told(bad)
            raise AssertionError("a part that nobody called was written")
        except ValueError:
            pass
    print("the two ends of a procedure's part: as READ; the money lines' form is its simplest case: OK")


def test_without_hook_8_the_inside_is_left_out():
    """ds/world/producer.py as it is today: the steps from `inbox` on add nothing; frame and icon are as they were SEEN."""
    kept = (producer.encode_ds_payload, list(W._link_hook))
    if 'state.get("link")' in inspect.getsource(producer.encode_ds_payload):
        print("hook 8 is in ds/world/producer.py: nothing is left out: OK")
        return
    try:
        W._link_hook.clear()
        sizes = {}
        for step in ("frame", "inbox", "tiles"):
            with switches(step):
                instances, numbers = body(step)
                assert [n for _, n, _ in instances].count(W.CHEATS) == 1 and W.INBOX not in numbers and W.MANAGER not in numbers
                assert not W.has("inbox") and not W.has("page") and W.has("frame")
                made = [(n, netid, W.live_state(netid, state, PLAYER, numbers) or state) for n, netid, state in instances]
                assert W.C_MAILBOX_WIDGET not in dict((net, st) for _, net, st in made)[W.CHEATS]["var_values"]
                sizes[step] = producer.encode_ds_payload(made, producer.DS_SYNC_SIMULATED).to_bytes()
        assert sizes["frame"] == sizes["inbox"] == sizes["tiles"], "the same bytes as the step that was SEEN"
        with switches("letters", link="child"):          # the form of before, which needs no hook
            instances, numbers = body("letters")
            assert W.has("letters") and not W.has("page")
            inbox = next(st for _, net, st in instances if net == W.INBOX)
            assert inbox["parent"] == numbers[W.CHEATS]
            assert "link" not in W.live_state(W.INBOX, inbox, PLAYER, numbers)
    finally:
        producer.encode_ds_payload = kept[0]
        W._link_hook[:] = kept[1]
    print("without hook 8: `inbox` and later add nothing, the bytes are those of `frame`; LINK=child is the old form: OK")


class Hooks:
    """The hooks of the note, put in for the time of a test: the files they belong in are not this worker's."""

    def __enter__(self):
        from ds.world import trade_commands
        P, T = panels.HudPanels, trade_commands.TradeCommands
        self.kept = (P.body_scripts, P.with_copies, P.live_state, P.feed_click, T.cmd_mail)
        scripts, copies, live, click, mail = self.kept
        self.seen = seen = {}

        def body_scripts(p, extra):
            return W.body_scripts(scripts(p, extra))

        def with_copies(p, instances):
            return W.with_copies(copies(p, instances))

        def live_state(p, netid, state, entity, instances, backpack=0):
            p._instances = (entity, instances)
            out = W.live_state(netid, state, entity, instances) or live(p, netid, state, entity, instances, backpack)
            if netid == W.EACH_MAIL:
                seen.setdefault("rows", {})[state.get("mail_row")] = out
            else:
                seen[netid] = out
            return out

        def feed_click(p, entity, instance, state, event, texts=()):
            return W.feed_click(entity, instance, state, event) or click(p, entity, instance, state, event, texts)

        def cmd_mail(c, rest):
            opened = W.command(rest)
            return opened if opened is not None else mail(c, rest)
        cmd_mail.usage, cmd_mail.what = mail.usage, mail.what
        P.body_scripts, P.with_copies, P.live_state, P.feed_click, T.cmd_mail = body_scripts, with_copies, live_state, feed_click, cmd_mail
        return self

    def __exit__(self, *_):
        from ds.world import trade_commands
        P, T = panels.HudPanels, trade_commands.TradeCommands
        P.body_scripts, P.with_copies, P.live_state, P.feed_click, T.cmd_mail = self.kept


def row_click(server, slot):
    """The game's own report of a click on a row of the list, as input_decode gives it to the server."""
    return {"Frame": {"Value": server.input_seen}, "Id": 1, "ClientOnlyExitInputs": [], "UserWidgetInputs": [
        {"NodeId": {"Data": {"EntityId": server.body_entity_id, "InstanceId": W._parts["rows"][slot], "NodeIndex": W.M_ROW}},
         "PulseName": W.CLICKED, "Parameters": []}]}


def test_in_the_whole_server():
    """A join with every step on and a mailbox: a letter comes, the envelope lights, the window opens, the letter is a row,
    a click takes it. And with the hooks in and the switch off nothing of it is there."""
    from tests.test_trade_play import Started
    kept = (W._now, dict(W._parts), dict(windows.WINDOWS), dict(panels.PANEL_ASSET), dict(producer.ANNOUNCED), dict(W._texts))
    try:
        with Producer(), Hooks() as h, Started(ALTA_MAIL="1", ALTA_MAIL_WINDOW="letters", ALTA_MAILBOX="1", ALTA_MONEY="5",
                                               ALTA_MAIL_WINDOW_BITS="all") as g:
            s = g.server
            assert s.mail is not None, g.faults.lines
            w = W.joined(s)                              # stands for the line in ds/server.py after the progression
            assert w is not None and w.box in s.world.things, g.faults.lines
            g.play(seconds=0.5)
            assert h.seen[W.PLAYER_MAIL]["branch_value"] == W.CHEATS_ON | W.MANAGER_MADE, "no letter yet: no envelope"
            assert h.seen[W.CHEATS]["branch_value"] == 0 and h.seen[W.INBOX]["branch_value"] == 0
            room = s.world.room_bits
            s.mail.send("The Company", "A reward for the first job", {"money": {"cash": 30}, "items": [["potato", 2]]}, "Well done.")
            g.play(seconds=0.5)
            assert h.seen[W.PLAYER_MAIL]["branch_value"] & (W.UNREAD | W.ICON) == W.UNREAD | W.ICON, "the envelope"
            (slot, number, texts, cost), = w.rows.values()
            assert slot == 0 and number == W.LETTER_IDS[0] and number in s.world.producer._shown, "the letter went out"
            first = number
            assert s.world.room_bits == room - cost and cost >= W.LETTER_ROOM
            w._drop_row(next(iter(w.rows)))              # and its room comes back when it goes
            assert s.world.room_bits == room
            w.sync()
            (slot, number, texts, cost), = w.rows.values()
            g.play(seconds=0.5)
            assert [producer.ANNOUNCED[n] for n in texts] == ["A reward for the first job", "The Company"]
            assert texts == (W.TEXT_FIRST, W.TEXT_FIRST + 1)
            whole = s.world.producer.build_entity(w.letter_entity(9399, texts, 5), 5, w.letter_entity(9399, texts, 5).ds_data(5))
            assert whole.num_bits <= W.LETTER_ROOM, whole.num_bits     # with its script data, which goes once
            again = s.world.producer.build_entity(w.letter_entity(9399, texts, 5), 9, None)
            assert again.num_bits <= W.LETTER_ROOM, again.num_bits
            sizes = (whole.num_bits, again.num_bits)
            assert h.seen[W.MANAGER]["var_values"][W.G_MAIL].items == (EntityRef(number),)
            assert s.panels.open is None and W.NAME not in windows.WINDOWS
            assert g.say("/mail open").startswith("The mail window is open"), g.faults.lines
            g.play(seconds=0.5)
            assert s.panels.open == W.NAME
            assert h.seen[279]["var_values"][panels.HUD_VISIBLE].items[0].netid == W.PANEL, "the HUD's list of open windows"
            cheats, inbox, each = h.seen[W.CHEATS], h.seen[W.INBOX], h.seen[W.EACH_INBOX]
            assert cheats["branch_value"] == W.C_OPEN | W.C_FRAME_BIT | W.C_CALLS and cheats["var_values"][W.C_SHOWN] is True
            assert cheats["var_values"][W.C_VISIBLE].items[0].netid == W.PANEL
            assert inbox["branch_value"] == W.I_IN | W.I_WIDGET_BIT | W.I_SEARCH | W.I_EACH | W.I_OUT
            assert inbox["var_values"][W.I_DISPLAYED].items == (EntityRef(number),)
            assert each["var_values"][W.E_LIST].items == (EntityRef(number),) and each["var_values"][W.E_MANAGER] == EntityRef(PLAYER_ID(s))
            assert each["custom_data"][W.E_EACH_MAIL].num_bits == W.entity_copies([(W._parts["rows"][0], number)]).num_bits
            rows = h.seen["rows"]
            assert rows[0]["var_values"] == {W.M_MAIL: EntityRef(number)} and rows[0]["branch_value"] == W.M_LINK | W.M_ROW_BIT
            assert all(rows[k]["branch_value"] == 0 and not rows[k]["var_values"] for k in range(1, W.SLOTS))
            os.environ.pop(W.BITS_SWITCH)                # the default: only what was SEEN taken from the server
            s.panels._changed()
            g.play(seconds=0.5)
            assert h.seen[W.PLAYER_MAIL]["branch_value"] == W.CHEATS_ON | W.UNREAD, "conditions: cheats, unread"
            assert h.seen[W.CHEATS]["branch_value"] == W.C_OPEN and h.seen[W.INBOX]["branch_value"] == W.I_IN
            assert h.seen[W.EACH_INBOX]["branch_value"] == W.E_LINK and h.seen[W.MANAGER]["branch_value"] == W.G_OWNED
            assert h.seen["rows"][0]["branch_value"] == W.M_LINK and h.seen["rows"][1]["branch_value"] == 0
            assert h.seen[W.CHEATS]["var_values"][W.C_VISIBLE].items[0].netid == W.PANEL, "the values are the same in both"
            assert not s.world.producer.failures, s.world.producer.failures
            os.environ[W.BITS_SWITCH] = "all"
            s.panels._changed()
            g.play(seconds=0.3)
            before = dict(g.bag())
            s._on_one_shots([row_click(s, 0)])
            g.play(seconds=3.0)
            assert g.bag().get("potato", 0) == before.get("potato", 0) + 2, (g.bag(), g.faults.lines)
            assert s.panels.purse.amounts[purse.CURRENCY["cash"]] == 35.0
            assert not w.rows, w.rows
            assert not h.seen[W.MANAGER]["var_values"][W.G_MAIL].items and number not in dict(w.listed()).values()
            assert s.world.producer.entities.get(number) is None or s.world.producer.entities[number].leaving
            assert not [n for n in producer.ANNOUNCED if W.TEXT_FIRST <= n <= W.TEXT_LAST], "its texts are told no longer"
            assert h.seen[W.PLAYER_MAIL]["branch_value"] & (W.UNREAD | W.ICON) == 0, "read: the envelope goes"
            entity, instance, state = s.panels._part(W.C_FRAME)
            assert (instance, state) == (W._parts[W.CHEATS], W.C_FRAME)
            assert s.panels.feed_click(entity, instance, state, W.X_BUTTON) and s.panels.open is None, "the X closes it"
            g.play(seconds=0.3)
            assert h.seen[W.CHEATS]["branch_value"] == 0 and h.seen[W.INBOX]["branch_value"] == 0
            thing = s.world.things[w.box]
            s.world.player.position = (thing.place[0] - 100.0, thing.place[1], thing.place[2])
            W.feed_input([], 0.0, False)
            W.feed_input([25], 0.0, True)                # a window is open: the key is not for the mailbox
            assert s.panels.open is None
            W.feed_input([], 0.0, False)
            W.feed_input([25], 0.0, False)               # stands for the line in ds/server.py beside progression.feed_input
            assert s.panels.open == W.NAME, "F at the mailbox opens it"
            assert g.say("/mail close") == "The mail window is closed." and s.panels.open is None
            assert g.say("/mail").startswith("No mail"), "the chat command still answers"
            assert g.say("/mail test").startswith("Letter 2 is in your mail") and len(w.rows) == 1
            g.play(seconds=0.5)
            assert not s.world.producer.failures, s.world.producer.failures
            bad = [x for x in g.faults.lines if "MAIL" in x or "failed" in x or "could not" in x or "NOT sent" in x]
            assert not bad, bad
        with Hooks() as h, Started(ALTA_MAIL="1") as g:  # the hooks are in, both switches are off
            s = g.server
            assert W.joined(s) is None
            s.mail.send("The Company", "A reward", {"items": [["potato", 1]]})
            g.play(seconds=0.5)
            assert not {W.PLAYER_MAIL, W.CHEATS, W.INBOX, W.EACH_INBOX, W.MANAGER, "rows"} & set(h.seen) and not W._parts
            assert g.say("/mail open").startswith("Say /mail") and s.panels.open is None, "off: the old answer"
            assert not [n for n in s.world.producer.entities if n in W.LETTER_IDS]
            assert not [n for n in producer.ANNOUNCED if W.TEXT_FIRST <= n <= W.TEXT_LAST]
    finally:
        W._now = kept[0]
        for now, was in ((W._parts, kept[1]), (windows.WINDOWS, kept[2]), (panels.PANEL_ASSET, kept[3]),
                         (producer.ANNOUNCED, kept[4]), (W._texts, kept[5])):
            now.clear(), now.update(was)
    print("in the whole server: envelope, window, row, click, X, mailbox; off, nothing of it is there; a letter is "
          "%d bits with its script data and %d after: OK" % sizes)


def PLAYER_ID(server):
    return server.body_entity_id or 3


def click(server, instance, state, event):
    return {"Frame": {"Value": server.input_seen}, "Id": 1, "ClientOnlyExitInputs": [], "UserWidgetInputs": [
        {"NodeId": {"Data": {"EntityId": server.body_entity_id, "InstanceId": instance, "NodeIndex": state}},
         "PulseName": event, "Parameters": []}]}


def test_the_page_of_a_letter():
    """Step `tiles` in the whole server, hooks 8 to 10 in: the window opens with the newest letter chosen, its page hangs on
    its thing, Take All takes, a click on another row chooses that one, a second click takes."""
    from tests.test_trade_play import Started
    kept = (W._now, dict(W._parts), dict(windows.WINDOWS), dict(panels.PANEL_ASSET), dict(producer.ANNOUNCED), dict(W._texts))
    try:
        with Producer(), Hooks() as h, Paged() as sent, Started(ALTA_MAIL="1", ALTA_MAIL_WINDOW="tiles", ALTA_MONEY="5") as g:
            s = g.server
            me = PLAYER_ID(s)
            w = W.joined(s)
            assert w is not None and W._paged and W._parts.get("page"), g.faults.lines
            del s.mail.letters[:]                        # whatever an earlier start left in the inbox
            s.mail.send("The Company", "First", {"items": [["potato", 2]]}, "Well done.")
            s.mail.send("The Company", "Second", {"money": {"cash": 30}, "items": [["stone", 1]]}, "More of it.")
            first, second = s.mail.letters
            g.play(seconds=0.5)
            assert len(w.rows) == 2 and w.selected is None and not [r for r in sent.last if r[1] == W.PAGE]
            assert all(len(row[2]) == 2 for row in w.rows.values()), "no text of a letter is told before it is chosen"
            assert h.seen[W.PLAYER_MAIL]["branch_value"] & W.UNREAD
            assert W.I_SELECTED not in h.seen[W.INBOX]["var_values"]
            old = w.rows[second.id][1]
            assert g.say("/mail open").startswith("The mail window is open"), g.faults.lines
            assert w.selected == second.id and second.read and not first.read, "the newest is chosen, and read"
            thing = w.rows[second.id][1]
            assert thing != old and old not in dict(w.listed()).values(), "its thing was made anew, with its text"
            assert producer.ANNOUNCED[w.rows[second.id][2][2]] == "More of it. Holds: 30 cash, 1 stone. " + W.PAGE_HOW
            g.play(seconds=1.0)
            (number, _, page), = [r for r in sent.last if r[1] == W.PAGE]
            assert number == W._parts["page"] and [r[0] for r in sent.last] == sorted(r[0] for r in sent.last)
            assert page["link"] == (me, (me, W._parts[W.INBOX]), (thing, 1)), "called by the mailbox part, defined by the letter"
            assert page["branch_value"] == W.P_IN | W.P_NOT_DRAFT and page["var_values"][W.P_SRC] == EntityRef(thing)
            widget = page["var_values"][W.P_WIDGET]
            assert (widget.entity, widget.instance, widget.node) == (me, number, W.P_MAIL)
            inbox = h.seen[W.INBOX]
            assert inbox["branch_value"] == W.I_IN | W.I_HAS_SELECTED and inbox["var_values"][W.I_SELECTED] == EntityRef(thing)
            assert inbox["var_values"][W.I_SELECTED_WIDGET].instance == number
            assert inbox["link"] == (me, (me, W._parts[W.CHEATS]), (me, h_number(sent, W.PLAYER_MAIL)))
            whole = producer.encode_ds_payload(sent.last, producer.DS_SYNC_SIMULATED)
            without = producer.encode_ds_payload([r for r in sent.last if r[1] != W.PAGE], producer.DS_SYNC_SIMULATED)
            page_bits = whole.num_bits - without.num_bits
            scripts = w.letter_scripts(w.rows[second.id][2], second)[0]["state"]["var_values"]
            (tile,) = scripts[W.L_ATTACHED].items
            assert tile.type_id == W.CACHED_ITEM[0] and tile.values[W.CI_ITEM].values[W.II_DCR].netid == sim.name_to_netid(
                "/Game/Alta/Gameplay/WorldObjects/Items/Components/DCR_Item_Stone.DCR_Item_Stone")
            assert tile.values[W.CI_STACK].values[W.IS_COUNT] == 1.0
            assert scripts[W.L_READ_BY].items == (EntityRef(me),) and isinstance(scripts[W.L_INFO].values[W.IS_DRAFT], W.Unset)
            assert W.L_READ_BY not in w.letter_scripts(w.rows[first.id][2], first)[0]["state"]["var_values"]
            assert not s.world.producer.failures, s.world.producer.failures
            full = mail.Letter(99, "The Company", "S" * 60, "x" * 300, {"cash": 3},
                               [[k, 2] for k in ("stone", "potato", "cloth", "stone", "potato", "cloth")], [], read=True)
            assert len(W.tiles_of(full)) == W.TILES and W.tiles_of(mail.Letter(98, "", "", "", {}, [["no such thing", 1]], [])) == []
            entity = w.letter_entity(9399, (W.TEXT_FIRST, W.TEXT_FIRST + 1, W.TEXT_FIRST + 2), 5, full)
            most = s.world.producer.build_entity(entity, 5, entity.ds_data(5)).num_bits
            assert most <= W.LETTER_ROOM + W.PAGE_ROOM + W.TILE_ROOM * W.TILES, most     # the room that is booked for it
            before = dict(g.bag())
            s._on_one_shots([click(s, number, W.P_MAIL, W.TAKE_ALL)])
            g.play(seconds=1.0)
            assert g.bag().get("stone", 0) == before.get("stone", 0) + 1 and s.panels.purse.amounts[purse.CURRENCY["cash"]] == 35.0
            assert w.selected == second.id and [r for r in sent.last if r[1] == W.PAGE], "its page stays"
            assert h.seen[W.PLAYER_MAIL]["branch_value"] & W.UNREAD, "the other letter is still unread"
            hung = w.rows[second.id][1]
            assert w.hung == hung and not w.parked
            s._on_one_shots([row_click(s, w.rows[first.id][0])])
            assert w.selected == first.id and second.id not in w.rows
            assert [one[0] for one in w.parked] == [hung] and not s.world.producer.entities[hung].leaving, \
                "the thing the body's page still hangs on stays until the body went out without that page"
            g.play(seconds=1.0)
            gone = s.world.producer.entities.get(hung)
            assert not w.parked and (gone is None or gone.leaving), "and then it goes"
            assert w.selected == first.id and first.read and second.id not in w.rows, "read and empty: it leaves the list"
            (number, _, page), = [r for r in sent.last if r[1] == W.PAGE]
            assert page["link"][2] == (w.rows[first.id][1], 1)
            assert not h.seen[W.PLAYER_MAIL]["branch_value"] & W.UNREAD, "all read: the envelope goes"
            assert [producer.ANNOUNCED[n] for n in w.rows[first.id][2]] == ["First", "The Company", "Well done. Holds: 2 potato. " + W.PAGE_HOW]
            before = dict(g.bag())
            s._on_one_shots([row_click(s, w.rows[first.id][0])])     # a second click on the chosen row takes
            g.play(seconds=1.0)
            assert g.bag().get("potato", 0) == before.get("potato", 0) + 2, g.faults.lines
            assert g.say("/mail close") == "The mail window is closed."
            g.play(seconds=0.5)
            assert not [r for r in sent.last if r[1] == W.PAGE] and h.seen[W.INBOX]["branch_value"] == 0
            assert W.I_SELECTED not in h.seen[W.INBOX]["var_values"]
            assert not s.world.producer.failures, s.world.producer.failures
            bad = [x for x in g.faults.lines if "MAIL" in x or "failed" in x or "could not" in x or "NOT sent" in x]
            assert not bad, bad
        # (the case 'hooks 9 and 10 are not in ds/server.py' is gone: they are in since 23 Dec)
    finally:
        W._now = kept[0]
        for now, was in ((W._parts, kept[1]), (windows.WINDOWS, kept[2]), (panels.PANEL_ASSET, kept[3]),
                         (producer.ANNOUNCED, kept[4]), (W._texts, kept[5])):
            now.clear(), now.update(was)
    print("the page of a letter: chosen at the opening, hung on the letter's thing, Take All, another row, a second click; "
          "the page is %d bits of the body's script data, the fullest letter %d bits in its first message: OK" % (page_bits, most))


class Heard(logging.Handler):
    """What ds/world/mail_window.py writes into the log, for the time of a test."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())
        if record.levelno >= logging.WARNING:            # the warnings go on to whoever listens above (Started.faults)
            self.log.parent.handle(record)

    def __enter__(self):
        self.log = logging.getLogger("ds.mail_window")
        self.kept = (self.log.level, self.log.propagate)
        self.log.addHandler(self), self.log.setLevel(logging.INFO)
        self.log.propagate = False                       # its plain lines are for this test only
        return self

    def __exit__(self, *_):
        self.log.removeHandler(self), self.log.setLevel(self.kept[0])
        self.log.propagate = self.kept[1]


def said(server, words):
    return [line for line in server.panels.chat.lines if words in line]


def test_the_clicks_of_28_december():
    """The owner's play of 28 December (note 75; events.txt 16:06:40 to 16:06:51 and 16:18:34 to 16:18:41), step `tiles`,
    ALTA_MAIL_CONTAINER off: the first click on the letter the window chose by itself takes nothing; a letter keeps its row
    when it is chosen; a click on an empty letter says so once and is in the log each time; every opening chooses the
    newest letter of the default list anew."""
    from tests.test_trade_play import Started
    kept = (W._now, dict(W._parts), dict(windows.WINDOWS), dict(panels.PANEL_ASSET), dict(producer.ANNOUNCED), dict(W._texts))
    try:
        with Producer(), Hooks(), Paged() as sent, Heard() as heard, \
                Started(ALTA_MAIL="1", ALTA_MAIL_WINDOW="tiles", ALTA_MONEY="5") as g:
            s = g.server
            w = W.joined(s)
            assert w is not None and W._paged and not getattr(w, "boxed", False), g.faults.lines
            del s.mail.letters[:]
            s.mail.send("The Company", "First", {"items": [["potato", 2]]}, "Well done.")
            s.mail.send("The Company", "Second", {"money": {"cash": 30}, "items": [["stone", 1]]}, "More of it.")
            first, second = s.mail.letters
            g.play(seconds=0.5)
            assert (w.rows[first.id][0], w.rows[second.id][0]) == (0, 1)
            assert g.say("/mail open").startswith("The mail window is open"), g.faults.lines
            g.play(seconds=1.0)
            assert w.selected == second.id and w.rows[second.id][0] == 1
            # 16:06:48: his first click, on the letter that was chosen for him, took everything
            before, cash = dict(g.bag()), s.panels.purse.amounts[purse.CURRENCY["cash"]]
            s._on_one_shots([row_click(s, 1)])
            g.play(seconds=1.0)
            assert g.bag() == before and s.panels.purse.amounts[purse.CURRENCY["cash"]] == cash, "the first click takes nothing"
            assert second.items == [["stone", 1.0]] and second.money and w.selected == second.id
            assert len(said(s, "click it once more")) == 1 and [x for x in heard.lines if "the first click on letter %d" % second.id in x]
            s._on_one_shots([row_click(s, 1)])           # the second one is his own: it takes, as Take All does
            g.play(seconds=1.0)
            assert g.bag().get("stone", 0) == before.get("stone", 0) + 1 and not second.has_attachments()
            assert s.panels.purse.amounts[purse.CURRENCY["cash"]] == cash + 30
            # 16:18:39 to 16:18:40: nine clicks on the emptied letter, and no word of it anywhere
            heard.lines.clear()
            for _ in range(3):
                s._on_one_shots([row_click(s, 1)])
            g.play(seconds=0.5)
            assert len(said(s, "Nothing is in it.")) == 1, said(s, "Nothing is in it.")
            assert len([x for x in heard.lines if "a click on letter %d: nothing is in it" % second.id in x]) == 3, heard.lines
            s._on_one_shots([click(s, W._parts["page"], W.P_MAIL, W.TAKE_ALL)])      # the game's own button: the same
            assert len(said(s, "Nothing is in it.")) == 1 and len([x for x in heard.lines if "nothing is in it" in x]) == 4
            # 16:18:35: the letter that is chosen moved up into the row the emptied one left
            s._on_one_shots([row_click(s, 0)])
            g.play(seconds=1.0)
            assert w.selected == first.id and w.clicked == first.id and second.id not in w.rows
            assert w.rows[first.id][0] == 0
            s.mail.send("The Company", "Third", {"items": [["cloth", 3]]}, "And this.")
            third = s.mail.letters[-1]
            g.play(seconds=0.5)
            assert w.rows[third.id][0] == 1
            s._on_one_shots([row_click(s, 0)])           # he chose `first` himself: this click takes it
            g.play(seconds=1.0)
            assert g.bag().get("potato", 0) == before.get("potato", 0) + 2 and not first.has_attachments()
            s._on_one_shots([row_click(s, 1)])           # and now the other one: `first` leaves the list, row 0 is free
            g.play(seconds=1.0)
            assert w.selected == third.id and first.id not in w.rows
            assert w.rows[third.id][0] == 1, "the chosen letter keeps its row"
            (number, _, page), = [r for r in sent.last if r[1] == W.PAGE]
            assert page["link"][2] == (w.rows[third.id][1], 1)
            s._on_one_shots([row_click(s, 1)])
            g.play(seconds=1.0)
            assert g.bag().get("cloth", 0) == before.get("cloth", 0) + 3, "a second click on the row he chose takes"
            # 16:18:34: at the next opening the emptied letter was still the chosen one, and the new letter below it
            assert g.say("/mail close") == "The mail window is closed." and w.selected == third.id
            s.mail.send("The Company", "Fourth", {"items": [["stone", 2]]}, "The last.")
            fourth = s.mail.letters[-1]
            g.play(seconds=0.5)
            assert g.say("/mail open").startswith("The mail window is open")
            g.play(seconds=1.0)
            assert w.selected == fourth.id and third.id not in w.rows, "every opening chooses the newest of the default list"
            assert w.clicked is None and not w.said
            stones = g.bag().get("stone", 0)
            s._on_one_shots([row_click(s, w.rows[fourth.id][0])])
            g.play(seconds=0.5)
            assert g.bag().get("stone", 0) == stones and fourth.items, "and again the first click takes nothing"
            assert len(said(s, "click it once more")) == 2
            s._on_one_shots([click(s, W._parts["page"], W.P_MAIL, W.TAKE_ALL)])      # the game's own button takes at once
            g.play(seconds=1.0)
            assert g.bag().get("stone", 0) == stones + 2 and not fourth.items
            assert g.say("/mail close") == "The mail window is closed."
            assert g.say("/mail open").startswith("The mail window is open")
            assert w.selected is None and not w.rows, "nothing unread and nothing to take: no letter is chosen"
            assert getattr(w, "held", None) is None and not [e for e in s.world.producer.entities.values()
                                           if e.archetype == "DR_Mail" and e.sync_mode != producer.DS_SYNC_REMOTE]
            assert not s.world.producer.failures, s.world.producer.failures
            bad = [x for x in g.faults.lines if "MAIL" in x or "failed" in x or "could not" in x or "NOT sent" in x]
            assert not bad, bad
    finally:
        W._now = kept[0]
        for now, was in ((W._parts, kept[1]), (windows.WINDOWS, kept[2]), (panels.PANEL_ASSET, kept[3]),
                         (producer.ANNOUNCED, kept[4]), (W._texts, kept[5])):
            now.clear(), now.update(was)
    print("the clicks of 28 December: the first click on the letter the window chose takes nothing, the chosen letter keeps "
          "its row, an empty letter says so once and is logged, every opening chooses the newest: OK")


def ask(server, kind, values, source):
    """A request of the game for a thing in a container, from where input_decode has read it (item_moves.ItemMoves.feed)."""
    items = server.item_moves
    return items._try(kind, lambda: items._answer(kind, values, source, 0))


def opened(g, w):
    """The chosen letter's container, as soon as it is in the game: loot_panel.BEFORE seconds after its things at most."""
    for _ in range(20):
        if w.held is not None:
            break
        assert w.coming is not None and w.page_of() is None, g.faults.lines
        g.play(seconds=0.05)
    return w.held


def owner_switches(**more):
    """The settings the owner plays with, all seven files (support.start_file does not read the last). ALTA_POST off: a letter
    is there at once."""
    from tests import support, test_everything  # noqa: F401  (test_everything: the size of a message)
    env = support.start_file()
    with open(os.path.join(HERE, "..", "switches", "swarm17_switches.bat"), encoding="utf-8", errors="replace") as f:
        env.update(re.findall(r'(?m)^\s*set "(ALTA_\w+)=(.*)"\s*$', f.read()))
    assert env["ALTA_CHAT_MESSAGES"] == "0" and env["ALTA_MAIL_WINDOW"] == "tiles"
    return {**env, "ALTA_POST": "0", **more}


def with_the_owners_switches(do, **more):
    """do(g, w, heard) in the whole server as the owner starts it; every module is afterwards as it was, the letters that
    progression.py keeps from one join to the next too."""
    from ds.world import progression
    from tests.test_trade_play import Started
    last, progress = progression._last, dict(progression._kept)
    kept = (W._now, dict(W._parts), dict(windows.WINDOWS), dict(panels.PANEL_ASSET), dict(producer.ANNOUNCED), dict(W._texts))
    try:
        with Heard() as heard, Started(**owner_switches(**more)) as g:
            w = W._now
            assert w is not None and w.pages(), g.faults.lines
            del g.server.mail.letters[:]
            g.play(seconds=3.0)                          # the start kit and what the join says are over
            do(g, w, heard)
            assert not g.server.world.producer.failures, g.server.world.producer.failures
            bad = [x for x in g.faults.lines if "MAIL" in x]
            assert not bad, bad
    finally:
        W._now, progression._last = kept[0], last
        for now, was in ((W._parts, kept[1]), (windows.WINDOWS, kept[2]), (panels.PANEL_ASSET, kept[3]),
                         (producer.ANNOUNCED, kept[4]), (W._texts, kept[5]), (progression._kept, progress)):
            now.clear(), now.update(was)


def test_the_owner_is_told_how_to_take():
    """With the owner's own start file the chat drops the server's lines (ALTA_CHAT_MESSAGES=0): how a letter is taken, and that
    nothing is in it any more, stands on the letter's page and is a line on the HUD."""
    from ds.world import chat, red_message

    def do(g, w, heard):
        s = g.server
        assert not chat.messages_on()
        red = red_message._now
        on_hud = lambda text: [x for x in red.lines if x.text == text and producer.ANNOUNCED.get(x.number) == text]
        page = lambda letter: producer.ANNOUNCED[w.rows[letter.id][2][2]]
        s.mail.send("The Company", "First", {"items": [["animal_hide", 1], ["sinew", 2]]}, "Well done.")
        letter = s.mail.letters[-1]
        g.play(seconds=0.5)
        assert g.say("/mail open").startswith("The mail window is open")
        g.play(seconds=1.0)
        assert w.selected == letter.id and page(letter) == "Well done. Holds: 1 animal_hide, 2 sinew. Click its row twice to take it."
        slot = w.rows[letter.id][0]
        s._on_one_shots([row_click(s, slot)])
        g.play(seconds=0.2)
        assert letter.items == [["animal_hide", 1.0], ["sinew", 2.0]] and on_hud(W.HUD_PLAIN), [x.text for x in red.lines]
        s._on_one_shots([row_click(s, slot)])
        g.play(seconds=1.0)
        assert not letter.items and w.selected == letter.id and w.rows[letter.id][0] == slot
        assert page(letter) == "Well done. Nothing is in it any more.", "its page is made anew when it was emptied"
        thing = s.world.producer.entities[w.rows[letter.id][1]]
        assert thing.sync_mode == producer.DS_SYNC_REMOTE and w.page_of() == thing.entity_id, "and shown"
        cached = w.letter_scripts(w.rows[letter.id][2], letter)[0]["state"]["var_values"][W.L_ATTACHED].items
        assert [t.values[W.CI_STACK].values[W.IS_COUNT] for t in cached] == [1.0, 2.0], "what was in it: grey tiles, as before"
        entity = w.rows[letter.id][1]
        s._on_one_shots([row_click(s, slot)])
        g.play(seconds=0.2)
        assert on_hud(W.HUD_EMPTY), [x.text for x in red.lines]
        for _ in range(9):
            s._on_one_shots([row_click(s, slot)])
            g.play(seconds=0.1)
        assert len(on_hud(W.HUD_EMPTY)) == 1 and w.rows[letter.id][1] == entity, "nothing is made anew for a click"
        assert len([x for x in heard.lines if "nothing is in it" in x]) == 10
        assert not [x for x in s.panels.chat.lines if letter.subject in x], "the chat had none of it"
        assert all(len(t) <= 60 for t in (W.HUD_PLAIN, W.HUD_HELD, W.HUD_EMPTY, W.HUD_LEFT))
        long = mail.Letter(97, "The Company", "Long", "word " * 60, {"cash": 3}, [["stone", 1]], [])
        w.selected = long.id
        assert w._texts_of(long)[2].endswith(" " + W.PAGE_HOW) and len(w._texts_of(long)[2]) <= W.BODY_LETTERS, "the hint is never cut off"
        w.selected = letter.id
    with_the_owners_switches(do)
    print("the owner's start file: the page and the HUD say how a letter is taken and that it is empty: OK")


def test_a_letter_never_goes_out_with_an_empty_container():
    """ALTA_MAIL_CONTAINER with the owner's start file. READ DR_Mail [7], [8], [9], [13]: the game takes the container of a sent
    letter away when it is empty. So the letter goes out with it only when the ledger names its things. And a letter with more
    stacks than its ten tiles is emptied tile by tile; one whose container cannot be sent says how it is taken."""
    from ds.world import inventory
    told, scripts = [], W.Held.scripts

    def noted(held, info, read_by, every=False):
        out = scripts(held, info, read_by, every)
        if not every and held.window.held is held:       # (the thing of a letter that is left goes in a moment)
            told.append(out[1]["state"]["var_values"][inventory._IC_SIMULATED["OccupiedSlotCount"]])
        return out

    def do(g, w, heard):
        s = g.server
        g.say("/clearinventory")
        assert w.boxed
        s.mail.send("The Company", "First", {"items": [["potato", 2], ["stone", 1]]}, "Well done.")
        letter = s.mail.letters[-1]
        g.play(seconds=0.5)
        plain = w.rows[letter.id][1]
        s._command("/mail open")
        assert w.held is None and w.coming is not None and w.rows[letter.id][1] == plain, "the plain letter stays until then"
        assert s.world.producer.entities[plain].sync_mode == producer.DS_SYNC_REMOTE
        held = opened(g, w)
        g.play(seconds=1.0)
        assert held is not None and w.coming is None and w.page_of() == held.entity != plain
        assert told and set(told) == {2.0}, told
        s._on_one_shots([row_click(s, w.rows[letter.id][0])])
        g.play(seconds=0.2)
        from ds.world import red_message
        assert W.HUD_HELD in [x.text for x in red_message._now.lines] and len(letter.items) == 2
        # closed while the things are on their way: they leave again, and the letter keeps everything
        g.say("/mail close")
        g.play(seconds=2.0)
        s._command("/mail open")
        made = [stack.entity for stack in w.coming.tiles.values()]
        s._command("/mail close")
        g.play(seconds=2.0)
        assert w.coming is None and w.held is None and len(letter.items) == 2
        assert not [n for n in made if n in s.world.producer.entities and not s.world.producer.entities[n].leaving]
        # twelve stacks in ten tiles: every right click on the first tile takes a stack, until nothing is left
        from ds.world.item_moves import most
        many = most("potato")
        s.mail.send("The Company", "Second", {"items": [["potato", 12 * many]]}, "Many.")
        big = s.mail.letters[-1]
        g.play(seconds=0.5)
        g.say("/mail open")
        held = opened(g, w)
        assert held.letter is big and len(held.tiles) == W.C_SLOTS
        g.play(seconds=1.0)
        me = PLAYER_ID(s)
        for left in (11, 10):
            assert ask(s, "PrimaryAction", {"Instigator": me, "Slot": 0.0}, held.entity)
            g.play(seconds=1.5)
            assert big.items == [["potato", left * many]] and len(held.tiles) == 10
            assert held.named() and all(stack.entity for stack in held.tiles.values()), "the tile has a thing again"
        assert ask(s, "PrimaryAction", {"Instigator": me, "Slot": 0.0}, held.entity)
        g.play(seconds=1.5)
        assert big.items == [["potato", 9 * many]] and sorted(held.tiles) == list(range(1, 10))
        assert 0.0 not in told, told
        g.say("/mail close")
        # it cannot be sent: the plain letter, and its page says how it is taken
        s.mail.send("The Company", "Third", {"items": [["stone", 1]]}, "One.")
        third = s.mail.letters[-1]
        entity, W.Window.held_entity = W.Window.held_entity, None
        try:
            g.say("/mail open")
            g.play(seconds=2.0)
        finally:
            W.Window.held_entity = entity
        assert w.selected == third.id and w.held is None and w.coming is None and w.plain == third.id
        assert producer.ANNOUNCED[w.rows[third.id][2][2]] == "One. Holds: 1 stone. " + W.PAGE_HOW and w.page_of() is not None
        assert len([x for x in g.faults.lines if "has no item container" in x]) == 1
        g.faults.lines[:] = [x for x in g.faults.lines if "has no item container" not in x]
    W.Held.scripts = noted
    try:
        with_the_owners_switches(do, ALTA_MAIL_CONTAINER="1")
    finally:
        W.Held.scripts = scripts
    print("the letter goes out with its container only when that names its things; more than ten stacks are taken tile by tile: OK")


def test_more_letters_than_rows():
    """Six letters, four rows: every opening chooses a letter that has a row, or the window shows no page (found 29 December 2026)."""
    from tests.test_trade_play import Started
    kept = (W._now, dict(W._parts), dict(windows.WINDOWS), dict(panels.PANEL_ASSET), dict(producer.ANNOUNCED), dict(W._texts))
    try:
        with Producer(), Hooks(), Paged(), Heard(), Started(ALTA_MAIL="1", ALTA_MAIL_WINDOW="tiles", ALTA_MONEY="5") as g:
            s = g.server
            w = W.joined(s)
            del s.mail.letters[:]
            for n in range(6):
                s.mail.send("The Company", f"Letter {n}", {"items": [["potato", 1]]}, "Well done.")
            letters = list(s.mail.letters)
            g.play(seconds=0.5)
            for _ in range(2):
                g.say("/mail open")
                g.play(seconds=0.5)
                assert len(w.rows) == W.SLOTS and w.selected in w.rows, (w.selected, w.rows)
                g.say("/mail close")
                g.play(seconds=0.5)
            assert w.selected == letters[W.SLOTS - 1].id
            letters[1].items, letters[1].read = [], True     # one is done with: the fifth gets its row and is the newest of them
            g.say("/mail open")
            g.play(seconds=0.5)
            assert w.selected == letters[4].id and w.selected in w.rows and letters[1].id not in w.rows, (w.selected, w.rows)
    finally:
        W._now = kept[0]
        for now, was in ((W._parts, kept[1]), (windows.WINDOWS, kept[2]), (panels.PANEL_ASSET, kept[3]),
                         (producer.ANNOUNCED, kept[4]), (W._texts, kept[5])):
            now.clear(), now.update(was)
    print("six letters in four rows: every opening chooses one that has a row: OK")


def test_the_letters_item_container():
    """ALTA_MAIL_CONTAINER=1 in the whole server (a form that was in no game: what is checked is what is sent and what the
    server does with the game's requests). The chosen letter is a Simulated thing with the item container as its second
    script while the window is open; a click on its row takes nothing; a right click on a tile, a drag onto the backpack
    and Take All take, each thing as the thing it is; what was taken is a grey record; nothing goes into a letter; empty
    or closed, the letter is the plain thing again."""
    from ds.world import hooks, inventory, loot_panel
    from tests.test_trade_play import Started
    kept = (W._now, dict(W._parts), dict(windows.WINDOWS), dict(panels.PANEL_ASSET), dict(producer.ANNOUNCED), dict(W._texts))
    try:
        with Producer(), Hooks(), Paged() as sent, Heard() as heard, \
                Started(ALTA_MAIL="1", ALTA_MAIL_WINDOW="tiles", ALTA_MONEY="5", ALTA_MAIL_CONTAINER="1") as g:
            s = g.server
            me, prod, bag = PLAYER_ID(s), s.world.producer, s.world.bag
            g.say("/clearinventory")
            w = W.joined(s)
            assert w is not None and W._paged and w.boxed and not W.held_fit(), g.faults.lines
            for method in ("_container", "use", "move", "drop", "lock"):
                (mine,) = [order for order, name, kind in hooks.on(s.item_moves, method).listed() if name.startswith("mail: ")]
                assert mine == 3 == min(order for order, _, _ in hooks.on(s.item_moves, method).listed()), method
            del s.mail.letters[:]
            s.mail.send("The Company", "First", {"items": [["potato", 2]]}, "Well done.")
            s.mail.send("The Company", "Second", {"money": {"cash": 30}, "items": [["stone", 1], ["cloth", 3]]}, "More of it.")
            first, second = s.mail.letters
            g.play(seconds=0.5)
            mails = lambda: {e.entity_id: e.sync_mode for e in prod.entities.values() if e.archetype == "DR_Mail" and not e.leaving}
            assert w.held is None and set(mails().values()) == {producer.DS_SYNC_REMOTE}, "closed: the plain things"
            assert g.say("/mail open").startswith("The mail window is open"), g.faults.lines
            assert opened(g, w).letter is second, "its things are made first"
            held = w.held
            assert held is not None and held.letter is second and w.selected == second.id and w.rows[second.id][0] == 1
            thing = prod.entities[held.entity]
            assert held.entity == w.rows[second.id][1] and thing.sync_mode == producer.DS_SYNC_SIMULATED and thing.ds_leader == me
            assert mails()[w.rows[first.id][1]] == producer.DS_SYNC_REMOTE, "only the chosen letter has it"
            assert [(n, t.key, t.count) for n, t in held.tiles.items()] == [(0, "stone", 1.0), (1, "cloth", 3.0)]
            stone, cloth = held.tiles[0].entity, held.tiles[1].entity
            assert {stone, cloth} <= set(loot_panel.NUMBERS) and all(prod.entities[n].ds_leader == me for n in (stone, cloth))
            assert w.rows[second.id][3] == held.cost > W.LETTER_ROOM
            assert producer.ANNOUNCED[w.rows[second.id][2][2]] == "More of it. Holds: 30 cash, 1 stone, 3 cloth.", "Take All needs no word"
            g.play(seconds=1.5)
            assert held._ready == {stone, cloth}, "the game has them: the ledger names them"
            letter, box = held.scripts(w._info(w.rows[second.id][2], second), None)
            assert (letter["id"], letter["script"], box["id"], box["script"]) == (1, W.LETTER, 2, W.CONTAINER)
            assert (letter["state"]["var_members"], box["state"]["var_members"]) == (9, 29) and letter["state"]["branch_value"] == 0
            values = letter["state"]["var_values"]
            assert values[W.LS_INFO] is values[W.LS_INIT] and values[W.LS_INFO].type_id == W.MAIL_INFO
            in_ledger = box["state"]["var_values"][inventory._IC_SIMULATED["Ledger"]]
            assert box["state"]["branch_value"] == inventory._IC_BRANCH_SIMULATED
            assert box["state"]["var_values"][inventory._IC_SIMULATED["GridBased"]] is True
            assert box["state"]["var_values"][inventory._IC_SIMULATED["OccupiedSlotCount"]] == 2.0
            cached = values[W.LS_ATTACHED].items
            assert [c.values[W.CI_STACK].values[0] for c in cached] == [EntityRef(stone), EntityRef(cloth)], \
                "the cached list names what is in the ledger with the ledger's own record"
            assert [c.values[W.CI_STACK].values[W.IS_COUNT] for c in cached] == [1.0, 3.0]
            (number, _, page), = [r for r in sent.last if r[1] == W.PAGE]
            assert page["var_values"][W.P_SRC] == EntityRef(held.entity) and page["link"][2] == (held.entity, 1)
            assert not prod.failures, prod.failures
            # a click on the chosen row only chooses (READ EachMail [3]): nothing is taken, the chat says how
            cash = s.panels.purse.amounts[purse.CURRENCY["cash"]]
            for _ in range(2):
                s._on_one_shots([row_click(s, 1)])
            g.play(seconds=0.5)
            assert not g.bag() and second.items == [["stone", 1.0], ["cloth", 3.0]] and len(said(s, "a right click on a thing")) == 1
            # nothing goes into a letter, and what lies in it is neither locked nor dropped
            s.giver.give("timber_base", 1)
            g.play(seconds=1.0)
            assert g.bag() == {"timber_base": 1}, g.bag()
            (slot,) = bag.slots
            assert not ask(s, "Move", {"Instigator": me, "SourceContainer": bag.backpack_id, "DestinationContainer": held.entity,
                                       "SourceSlot": float(slot), "DestinationSlot": 5.0, "SplitMode": 0.0}, held.entity)
            assert not ask(s, "SoftLock", {"Instigator": me, "Slot": 0.0, "Locked": True}, held.entity)
            assert not ask(s, "Drop", {"Instigator": me, "Container": held.entity, "Slot": 0.0, "SplitMode": 0.0}, held.entity)
            assert not ask(s, "PrimaryAction", {"Instigator": me, "Slot": 7.0}, held.entity), "an empty slot of the letter"
            assert g.bag() == {"timber_base": 1} and len(held.tiles) == 2
            # a right click on the stone (READ: Take): it goes over as the thing it is, the money with it
            assert ask(s, "PrimaryAction", {"Instigator": me, "Slot": 0.0}, held.entity)
            g.play(seconds=1.0)
            assert g.bag() == {"timber_base": 1, "stone": 1} and stone in {row[0] for row in bag.slots.values()}, bag.slots
            assert s.panels.purse.amounts[purse.CURRENCY["cash"]] == cash + 30
            assert second.items == [["cloth", 3.0]] and second.taken == [["stone", 1.0]] and not second.money
            assert w.held is held and list(held.tiles) == [1] and stone not in held._bits and prod.entities[held.entity] is thing
            letter, box = held.scripts(w._info(w.rows[second.id][2], second), None)
            cached = letter["state"]["var_values"][W.LS_ATTACHED].items
            assert cached[0].values[W.CI_STACK].values[0] == EntityRef(cloth)
            assert 0 not in cached[1].values[W.CI_STACK].values and cached[1].values[W.CI_STACK].values[W.IS_COUNT] == 1.0, \
                "what was taken is a record without a thing: grey"
            assert box["state"]["var_values"][inventory._IC_SIMULATED["OccupiedSlotCount"]] == 1.0
            # Take All, the game's own button: the cloth goes over as the thing it is; the empty letter is the plain thing again
            s._on_one_shots([click(s, W._parts["page"], W.P_MAIL, W.TAKE_ALL)])
            assert w.held is None and not second.items and second.taken == [["stone", 1.0], ["cloth", 3.0]]
            g.play(seconds=1.5)
            assert g.bag() == {"timber_base": 1, "stone": 1, "cloth": 3} and cloth in {row[0] for row in bag.slots.values()}
            assert w.selected == second.id and w.rows[second.id][0] == 1, "it stays chosen, in its row"
            assert mails()[w.rows[second.id][1]] == producer.DS_SYNC_REMOTE and held.entity not in mails()
            greys = w.letter_scripts(w.rows[second.id][2], second)[0]["state"]["var_values"][W.L_ATTACHED].items
            assert [(0 in t.values[W.CI_STACK].values, t.values[W.CI_STACK].values[W.IS_COUNT]) for t in greys] == [(False, 1.0), (False, 3.0)]
            (number, _, page), = [r for r in sent.last if r[1] == W.PAGE]
            assert page["link"][2] == (w.rows[second.id][1], 1), "and its page hangs on that thing"
            # the other letter: chosen by a click, its container comes; a drag onto slot 9 of the backpack lays it there
            s._on_one_shots([row_click(s, 0)])
            held = opened(g, w)
            assert held is not None and held.letter is first and w.rows[first.id][0] == 0 and second.id not in w.rows
            g.play(seconds=1.5)
            potato = held.tiles[0].entity
            assert held._ready == {potato}
            assert ask(s, "Move", {"Instigator": me, "SourceContainer": held.entity, "DestinationContainer": bag.backpack_id,
                                   "SourceSlot": 0.0, "DestinationSlot": 9.0, "SplitMode": 0.0}, bag.backpack_id)
            g.play(seconds=1.5)
            assert g.bag() == {"timber_base": 1, "stone": 1, "cloth": 3, "potato": 2} and not first.items and w.held is None
            assert bag.slots[9] == (potato, "potato", 2.0), bag.slots
            # closing: nothing of a container is left in the game, and no thing of a letter is Simulated
            s.mail.send("The Company", "Third", {"items": [["stone", 2]]}, "And this.")
            third = s.mail.letters[-1]
            assert g.say("/mail close") == "The mail window is closed."
            assert g.say("/mail open").startswith("The mail window is open")
            held = opened(g, w)
            assert held is not None and held.letter is third and w.selected == third.id
            lone = held.tiles[0].entity
            assert g.say("/mail close") == "The mail window is closed." and w.held is None and third.items == [["stone", 2.0]]
            g.play(seconds=2.5)
            assert lone not in prod.entities or prod.entities[lone].leaving, "what was in the container left the game"
            assert set(mails().values()) == {producer.DS_SYNC_REMOTE}
            assert not prod.failures, prod.failures
            bad = [x for x in g.faults.lines if "MAIL" in x or "failed" in x or "could not" in x or "NOT sent" in x]
            assert not bad, bad
    finally:
        W._now = kept[0]
        for now, was in ((W._parts, kept[1]), (windows.WINDOWS, kept[2]), (panels.PANEL_ASSET, kept[3]),
                         (producer.ANNOUNCED, kept[4]), (W._texts, kept[5])):
            now.clear(), now.update(was)
    print("the letter's item container: a Simulated letter with script 24 and its ledger, the row click takes nothing, a "
          "right click, a drag and Take All take each thing as it is, taken is grey, nothing goes in, closed it is gone: OK")


def h_number(sent, script):
    return next(r[0] for r in sent.last if r[1] == script)


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
