"""The game's own challenge windows (ds/world/challenge_window.py, ALTA_CHALLENGE_WINDOW): the personal title and what the
chat box says when a window opens. Standalone: `python tests/test_challenge_window.py`. No game, no server, no port."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader, BitWriter
from ds.world import challenge_window as cw
from ds.world import events, producer, script_state, sim, windows
from ds.world.inventory import AssetRef

SIM = producer.DS_SYNC_SIMULATED
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "emulator_out")


def shape(netid):
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return script_state.state_for(sim.ADIC_RECORDS[netid], SIM)


def panel(which=cw.PERSONAL, more=None):
    """The script's state as windows.live_state leaves it: it is told which window it is."""
    return dict(shape(cw.PANEL), var_values={cw.PANEL_ENUM: AssetRef(which), **(more or {})})


class Switched:
    """ALTA_CHALLENGE_WINDOW as given, nothing announced or remembered from another test; all put back afterwards."""

    def __init__(self, text=None):
        self.text = text

    def __enter__(self):
        self.env, self.announced = os.environ.get("ALTA_CHALLENGE_WINDOW"), dict(producer.ANNOUNCED)
        self.warned, self.source = set(cw._warned), cw._source
        producer.ANNOUNCED.clear(); cw._warned.clear(); cw.use(None)
        os.environ.pop("ALTA_CHALLENGE_WINDOW", None)
        if self.text is not None:
            os.environ["ALTA_CHALLENGE_WINDOW"] = self.text
        return self

    def __exit__(self, *exc):
        os.environ.pop("ALTA_CHALLENGE_WINDOW", None)
        if self.env is not None:
            os.environ["ALTA_CHALLENGE_WINDOW"] = self.env
        producer.ANNOUNCED.clear(); producer.ANNOUNCED.update(self.announced)
        cw._warned.clear(); cw._warned.update(self.warned); cw.use(self.source)


class Counted:
    """Stands for ds/world/challenges.py: an object with .listing()."""

    def __init__(self, entries):
        self.entries = entries

    def listing(self):
        return self.entries


LISTING = [
    {"name": "Hunt deer", "set": "personal", "tier": 1, "done": False,
     "objectives": [{"text": "Deer", "have": 2, "need": 5.0}]},
    {"name": "First fire", "set": "personal", "tier": 1, "state": "done"},
    {"name": "Supply the outpost", "set": "company", "tier": 2, "done": False, "have": 1, "need": 3},
    {"name": "Clear the road", "set": "company", "tier": 1, "done": True},
]


def payload(instances):
    w = producer.encode_ds_payload(instances, SIM)
    return w.num_bits, w.to_bytes()


def test_the_numbers_are_the_recorded_ones():
    """Every number in the module against the data the server already trusts (data/script_state.json, script_values.json,
    Alta.adic, windows.py)."""
    state = shape(cw.PANEL)
    assert state["var_members"] == cw.PANEL_MEMBERS == 9 and state["branch_bits"] == 19
    assert tuple(state["var_kinds"][cw.TITLE]) == (cw.TITLE_BYTES, cw.STRUCT_KIND) == (40, script_state.STRUCT_KIND)
    names = script_state.variable_names(sim.ADIC_RECORDS[cw.PANEL], SIM)
    assert names[cw.TITLE] == "Title" and names[cw.PANEL_ENUM] == "PanelEnum" and names[8] == "ChallengeManager"
    for name, asset in (("challenges_personal", cw.PERSONAL), ("challenges_party", cw.PARTY)):
        w = windows.WINDOWS[name]
        assert (w.script, w.members, w.enum, w.asset) == (cw.PANEL, cw.PANEL_MEMBERS, cw.PANEL_ENUM, asset)
        assert name in cw.WINDOW_SETS
    assert set(cw.WINDOW_SETS.values()) == {"personal", "company"}          # the two sets of events.py
    assert "personal" in events.__doc__ and "company" in events.__doc__
    # announced numbers: above the fixed list, and not one of those written down as taken
    taken = {12300, 12302, 12340, 12341, *range(12400, 12432)}
    assert min(cw.FILE_NUMBER, cw.KEY_NUMBER) > 12281 and not {cw.FILE_NUMBER, cw.KEY_NUMBER} & taken
    assert cw.TEXT_FILE.isascii() and cw.TEXT_KEY.isascii()


def test_the_game_files_say_the_same():
    """The same facts in the reader's print, the game's own type list and its text table, when those folders are there."""
    reader = os.path.join(OUT, "swarm4", "game-side", "reader", "out")
    types = os.path.join(OUT, "ghidra", "out", "step6", "types_live.txt")
    table = os.path.join(OUT, "swarm4", "downed", "hud", "GameUI.utf8.csv")
    if not (os.path.isdir(reader) and os.path.isfile(types) and os.path.isfile(table)):
        print("     (the game-side files are not here: skipped)")
        return
    read = lambda path: open(path, encoding="utf-8", errors="replace").read()
    script, body = read(os.path.join(reader, "DR_Player_ChallengesPanel.txt")), read(os.path.join(reader, "DR_PlayerBody.txt"))
    assert "RootScript   NetId 932 " in script and "sim   1  Title: Text" in script
    assert "sim   6  PanelEnum: Asset" in script and "sim   8  ChallengeManager: Entity" in script
    assert f'PanelTitle: Text("{cw.TEXT_FILE}","{cw.TEXT_KEY}")' in body
    assert "PanelEnum: STUI_EHudPanel_Challengees_Personal" in body
    assert f'"{cw.TEXT_KEY}","Personal Progress"' in read(table)
    lines = read(types).splitlines()
    at = next(i for i, line in enumerate(lines) if line.startswith("T 9fa422b2 Alta::FDSText "))
    assert "members=3" in lines[at]
    text_kind, bool_kind = script_state.TEXT_KIND, script_state.BOOL_KIND
    assert lines[at + 1].startswith("  M 0 FileId @0x0 size=0x10 kind=" + text_kind)
    assert lines[at + 2].startswith("  M 1 StringKey @0x10 size=0x10 kind=" + text_kind)
    assert lines[at + 3].startswith("  M 2 IsFormattedString @0x20 size=0x1 kind=" + bool_kind)
    # the struct reader has a form of its own for four types only, and FDSText is none of them
    visitor = os.path.join(OUT, "ghidra", "out", "step5", "visitor", "149e94cc0.c")
    special = [os.path.join(OUT, "ghidra", "out", "step6", "i1items", n) for n in ("149e8e490.c", "149e8e4e0.c", "149e8e530.c")]
    if os.path.isfile(visitor) and all(map(os.path.isfile, special)):
        ids = {"289f540d"} | {t for path in special for t in ("6fb8c8fb", "2b0cc7f3", "e792650e") if "0x" + t in read(path)}
        assert ids == {"289f540d", "6fb8c8fb", "2b0cc7f3", "e792650e"} and "0x289f540d" in read(visitor)
        assert "9fa422b2" not in read(visitor)


def test_off_changes_nothing():
    for text in (None, "", "0", "off", "no"):
        with Switched(text):
            cw.use(Counted(LISTING))
            said = []
            assert cw.chosen() == set() and cw.announce() is False
            for netid in (cw.PANEL, 976, 279, 712, 1046):
                state = shape(netid)
                assert cw.live_state(netid, state) is None
            assert cw.live_state(cw.PANEL, panel()) is None
            assert cw.opened("challenges_personal", said) == [] and said == []
            assert producer.ANNOUNCED == {} and cw.state() == {}


def test_what_the_switch_means():
    with Switched("1"):
        assert cw.chosen() == {"chat", "title"}
    with Switched(" Title "):
        assert cw.chosen() == {"title"}
    with Switched("chat,list,rewards"):                  # the lists are not made: named in the log, nothing else
        assert cw.chosen() == {"chat"} and cw._warned == {"list", "rewards"}
        assert cw.announce() is False and cw.live_state(cw.PANEL, panel()) is None and producer.ANNOUNCED == {}


def test_a_game_text_is_two_announced_texts_member_by_member():
    """The bits of the title, written out by hand: FileId changed + 'Str ' + there is a text + its number, the same for
    StringKey, and IsFormattedString left as it is (one "no" handed back to the caller)."""
    mine, by_hand = BitWriter(), BitWriter()
    assert cw.GameText(cw.FILE_NUMBER, cw.KEY_NUMBER).write_delta(mine) == 1
    for number in (cw.FILE_NUMBER, cw.KEY_NUMBER):
        producer._write_run(by_hand, 0)
        by_hand.write_bits(producer.TAG_STR, 32)
        by_hand.write_bit(1)
        producer.write_netid(by_hand, number)
    assert (mine.num_bits, mine.to_bytes()) == (by_hand.num_bits, by_hand.to_bytes())
    # each of the two members is exactly what a String variable is (producer.Text, SEEN in run 184311)
    one = BitWriter()
    producer._write_run(one, 0)
    assert producer.Text(cw.FILE_NUMBER).write_delta(one) == 0
    assert mine.to_bytes()[:one.num_bits // 8] == one.to_bytes()[:one.num_bits // 8]
    formatted = BitWriter()
    assert cw.GameText(cw.FILE_NUMBER, cw.KEY_NUMBER, True).write_delta(formatted) == 0
    assert formatted.num_bits > mine.num_bits


def test_the_title_goes_into_the_personal_window():
    with Switched("title"):
        before = panel(more={2: producer.NodeHandle(7, 5, 5)})
        assert cw.live_state(cw.PANEL, before) is None and producer.ANNOUNCED == {}      # not announced: not sent
        assert cw.announce() is True
        assert producer.ANNOUNCED == {cw.FILE_NUMBER: cw.TEXT_FILE, cw.KEY_NUMBER: cw.TEXT_KEY}
        after = cw.live_state(cw.PANEL, before)
        assert after is not before and set(before["var_values"]) == {cw.PANEL_ENUM, 2}
        assert set(after["var_values"]) == {cw.PANEL_ENUM, 2, cw.TITLE}
        title = after["var_values"][cw.TITLE]
        assert isinstance(title, cw.GameText) and (title.file_number, title.key_number, title.formatted) == \
            (cw.FILE_NUMBER, cw.KEY_NUMBER, False)
        assert {k: v for k, v in after.items() if k != "var_values"} == {k: v for k, v in before.items() if k != "var_values"}
        assert script_state.fitting_values(after, cw.PANEL).keys() == after["var_values"].keys()     # the kind fits: sent
        with_title, without = payload([(5, cw.PANEL, after)]), payload([(5, cw.PANEL, before)])
        assert with_title[0] > without[0]
        assert cw.announce() is True and payload([(5, cw.PANEL, cw.live_state(cw.PANEL, before))]) == with_title
        # what is announced can be written and read back as the game's NetId-update block
        w = BitWriter()
        producer.write_announced(w, producer.ANNOUNCED)
        assert producer.read_announced(BitReader(w.to_bytes(), w.num_bits)) == producer.ANNOUNCED


def test_the_title_through_the_windows_module():
    """As the server does it: windows.live_state first (open and closed), then this module on what it made."""
    with Switched("title"):
        assert cw.announce()
        instances = {windows.HUD: 2, cw.PANEL: 5}
        for names, open_name, titled in ((["inventory", "challenges_personal"], "challenges_personal", True),
                                         (["inventory", "challenges_personal"], None, True),
                                         (["inventory", "challenges_personal", "challenges_party"], "challenges_party", False),
                                         (["inventory", "challenges_party"], None, False)):
            made = windows.live_state(cw.PANEL, shape(cw.PANEL), 7, instances, names, open_name)
            mine = cw.live_state(cw.PANEL, made)
            assert (mine is not None) == titled, (names, open_name)
            if mine:
                assert mine["branch_value"] == made["branch_value"]
                assert {k: v for k, v in mine["var_values"].items() if k != cw.TITLE} == made["var_values"]
                payload([(5, cw.PANEL, mine)])


def test_only_the_panel_in_its_recorded_form():
    with Switched("title"):
        assert cw.announce()
        announced = dict(producer.ANNOUNCED)
        for netid in (976, 279, 712, 719, 1105, 1046, 629):
            assert cw.live_state(netid, dict(shape(netid), var_values={cw.PANEL_ENUM: AssetRef(cw.PERSONAL)})) is None
        assert cw.live_state(cw.PANEL, None) is None and cw.live_state(cw.PANEL, shape(cw.PANEL)) is None    # not told which
        assert cw.live_state(cw.PANEL, panel(cw.PARTY)) is None
        assert cw.live_state(cw.PANEL, dict(panel(), var_members=1)) is None                 # not the Simulated form
        other = panel()
        other["var_kinds"] = [(16, script_state.TEXT_KIND)] * len(other["var_kinds"])
        assert cw.live_state(cw.PANEL, other) is None
        assert cw.live_state(cw.PANEL, {k: v for k, v in panel().items() if k != "var_kinds"}) is None
        assert cw.live_state(cw.PANEL, panel(more={cw.TITLE: "somebody else's"})) is None       # never written over
        assert producer.ANNOUNCED == announced
    with Switched("title"):
        producer.ANNOUNCED[cw.KEY_NUMBER] = "something else"         # the number is taken: no title, nothing overwritten
        assert cw.announce() is False and cw.live_state(cw.PANEL, panel()) is None
        assert producer.ANNOUNCED == {cw.KEY_NUMBER: "something else"}
    with Switched("chat"):                               # the chat alone never touches the game's data
        assert cw.announce() is False and cw.live_state(cw.PANEL, panel()) is None and producer.ANNOUNCED == {}


def test_the_chat_says_what_was_counted():
    with Switched("chat"):
        cw.use(Counted(LISTING))
        said = []
        assert cw.opened("challenges_personal", said) == said == [
            "Personal challenges: 1 of 2 done.", "Hunt deer: Deer 2/5"]
        company = []
        assert cw.opened("challenges_party", company) == [
            "Company challenges: 1 of 2 done (tier 1 to 2).", "Supply the outpost: 1/3"]
        for name in ("inventory", "map", "ranch", None, "nonsense"):
            assert cw.opened(name, said) == [] and len(said) == 2
        assert cw.opened("challenges_personal", None) == []                  # no chat box
        assert producer.ANNOUNCED == {}


def test_the_chat_with_odd_listings():
    with Switched("chat"):
        many = [{"name": f"Task {n}", "set": "personal", "done": False} for n in range(cw.LINES + 3)]
        lines = cw.digest(many, "personal")
        assert lines[0] == f"Personal challenges: 0 of {cw.LINES + 3} done." and lines[-1] == "... and 3 more."
        assert len(lines) == cw.LINES + 2 and lines[1] == "Task 0"
        assert cw.digest([], "personal") == [] and cw.digest(LISTING, "nothing") == []
        assert cw.digest(["Hunt deer 2/5"], "company") == ["Company challenges: 0 of 1 done.", "Hunt deer 2/5"]
        assert cw.digest([{"set": "personal", "objectives": ["two deer", {"text": "Fire"}, {"have": 1, "need": 2}]}],
                         "personal")[1] == "?: two deer, Fire, 1/2"
        long_name = [{"name": "x" * 700, "set": "personal"}]
        cw.use(Counted(long_name))
        said = []
        from ds.world.chat import LONGEST
        assert cw.opened("challenges_personal", said) and all(len(line) <= LONGEST for line in said)

        class Broken:
            def listing(self):
                raise RuntimeError("counting fault")
        cw.use(Broken())
        assert cw.opened("challenges_personal", said := []) == [] and said == []
        cw.use(object())                                 # nothing to ask
        assert cw.opened("challenges_party", said) == []


def test_a_listing_that_is_a_text_or_a_dict():
    """The reviewer's: jobs.py and crafting.py give listing() as one text; a text must not be taken letter by letter."""
    with Switched("chat"):
        cw.use(Counted("Challenges: 2 of 170 done.\nHunt deer 2/5\n\nFirst fire: done"))
        said = []
        assert cw.opened("challenges_personal", said) == said == [
            "Challenges: 2 of 170 done.", "Hunt deer 2/5", "First fire: done"]
        cw.use(Counted(""))
        assert cw.opened("challenges_personal", said := []) == [] and said == []
        cw.use(Counted({"Hunt deer": {"set": "personal", "have": 2, "need": 5},
                        "Old name": {"name": "First fire", "set": "personal", "done": True},
                        "Clear the road": {"set": "company", "tier": 1}}))
        assert cw.opened("challenges_personal", said := []) == [
            "Personal challenges: 1 of 2 done.", "Hunt deer: 2/5"]
        assert cw.opened("challenges_party", said := []) == ["Company challenges: 0 of 1 done (tier 1).", "Clear the road"]
        cw.use(Counted(None))
        assert cw.opened("challenges_personal", said := []) == []


def test_the_same_telling_is_not_queued_twice():
    """The reviewer's: L pressed five times while the chat box still holds the first telling must not pile up lines;
    once the box has shown them (or the count changed) it is said again."""
    with Switched("chat"):
        entries = [dict(e) for e in LISTING]
        cw.use(Counted(entries))
        said = []
        first = cw.opened("challenges_personal", said)
        assert first and cw.opened("challenges_personal", said) == [] and said == first
        assert cw.opened("challenges_party", said) and len(said) == len(first) + 2       # the other window: its own
        entries[1]["state"] = "open"                     # the count changed: a new telling
        assert cw.opened("challenges_personal", said)[0] == "Personal challenges: 0 of 2 done."
        del said[:]                                      # the chat box showed them all
        assert cw.opened("challenges_personal", said) == said != []


def test_off_the_hook_in_panels_gives_the_same_bytes():
    """The reviewer's: the hook proposed for panels.py (`challenge_window.live_state(netid, made) or made`) hands on the
    very object windows.live_state made when the switch is off or is chat only, also after a title was announced."""
    instances = {windows.HUD: 2, cw.PANEL: 5}
    names = ["inventory", "challenges_personal", "challenges_party"]
    for text in (None, "0", "chat", "list"):
        with Switched(text):
            producer.ANNOUNCED.update({cw.FILE_NUMBER: cw.TEXT_FILE, cw.KEY_NUMBER: cw.TEXT_KEY})   # left from before
            for open_name in (None, "challenges_personal", "challenges_party"):
                made = windows.live_state(cw.PANEL, shape(cw.PANEL), 7, instances, names, open_name)
                hooked = cw.live_state(cw.PANEL, made) or made
                assert hooked is made and cw.TITLE not in made["var_values"]
            assert cw.live_state(976, None) is None and (cw.live_state(976, None) or None) is None
    with Switched("title"):                              # and with it on, the party window's bytes stay as they were
        assert cw.announce()
        made = windows.live_state(cw.PANEL, shape(cw.PANEL), 7, instances, ["challenges_party"], "challenges_party")
        assert (cw.live_state(cw.PANEL, made) or made) is made


def test_nothing_is_counted_here():
    assert cw.state() == {} and cw.restore({"anything": 1}) is None and cw.restore(None) is None
    heard = []
    events.listen(lambda what, facts: heard.append(what))
    try:
        with Switched("1"):
            cw.use(Counted(LISTING))
            cw.announce(); cw.opened("challenges_personal", [])
        assert heard == []                               # this module tells no event: challenges.py does
    finally:
        events.forget(events._listeners[-1][0])


if __name__ == "__main__":
    failed = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print(f"ok   {name}")
            except Exception:  # noqa: BLE001
                import traceback
                failed += 1
                print(f"FAIL {name}")
                traceback.print_exc()
    print("all passed" if not failed else f"{failed} failed")
    sys.exit(1 if failed else 0)
