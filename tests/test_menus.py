"""What is inside the windows that open empty (ds/world/menus.py, ALTA_MENUS): the player's name for the character window,
and the script the list of attributes comes from. Standalone: `python tests/test_menus.py`. No game, no server, no port."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader, BitWriter
from ds.world import menus, producer, script_state, sim, windows

SIM = producer.DS_SYNC_SIMULATED
BODY_EXTRA = "12:c,225:0800000000000000,279:1000000000000000,34:50,9:0,365:0"      # the server's own default


def shape(netid):
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return script_state.state_for(sim.ADIC_RECORDS[netid], SIM)


class Switched:
    """ALTA_MENUS as given, and nothing announced or remembered from another test; all put back afterwards."""

    def __init__(self, text=None):
        self.text = text

    def __enter__(self):
        self.env, self.announced = os.environ.get("ALTA_MENUS"), dict(producer.ANNOUNCED)
        self.names, self.warned = dict(menus._names), set(menus._warned)
        producer.ANNOUNCED.clear(); menus._names.clear(); menus._warned.clear()
        os.environ.pop("ALTA_MENUS", None)
        if self.text is not None:
            os.environ["ALTA_MENUS"] = self.text
        return self

    def __exit__(self, *exc):
        os.environ.pop("ALTA_MENUS", None)
        if self.env is not None:
            os.environ["ALTA_MENUS"] = self.env
        producer.ANNOUNCED.clear(); producer.ANNOUNCED.update(self.announced)
        menus._names.clear(); menus._names.update(self.names)
        menus._warned.clear(); menus._warned.update(self.warned)


def payload(instances):
    w = producer.encode_ds_payload(instances, SIM)
    return w.num_bits, w.to_bytes()


def test_the_numbers_are_the_recorded_ones():
    """Every number in the module against the data the server already trusts (data/script_state.json, script_values.json)."""
    body, stats = shape(menus.BODY), shape(menus.STAT_MANAGER)
    assert body["var_members"] == menus.BODY_MEMBERS == 21 and body["branch_bits"] == 204
    assert body["var_kinds"][menus.PLAYER_NAME] == (16, menus.TEXT_KIND) and menus.TEXT_KIND == script_state.TEXT_KIND
    assert script_state.variable_names(sim.ADIC_RECORDS[menus.BODY], SIM)[menus.PLAYER_NAME] == "PlayerName"
    assert stats["var_members"] == menus.STAT_MEMBERS == 8 and stats["branch_bits"] == 10
    assert script_state.variable_names(sim.ADIC_RECORDS[menus.STAT_MANAGER], SIM)[2:4] == ["AllStats", "AllValues"]
    # the text variable the server already writes in the game (downed.py, run 184311) is of the same kind
    assert shape(9)["var_kinds"][5] == body["var_kinds"][menus.PLAYER_NAME]
    # the conditions above the state that gives the name out (bits 7 and 10 of 976) are on in the server's start value
    from ds.server import BODY_SCRIPT_DEFAULTS
    start = int(BODY_SCRIPT_DEFAULTS["ALTA_BODY_BRANCH"], 16)
    assert start >> 7 & 1 and start >> 10 & 1
    assert menus.NAME_FIRST > 12281 and not {12300, 12302} & set(range(menus.NAME_FIRST, menus.NAME_FIRST + menus.NAME_COUNT))


def test_the_reader_says_the_same():
    """The same numbers in the reader's print of the game's scripts, when that folder is there."""
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "emulator_out", "swarm4", "game-side",
                       "reader", "out")
    if not os.path.isdir(out):
        print("     (no reader output here: skipped)")
        return
    read = lambda name: open(os.path.join(out, name), encoding="utf-8", errors="replace").read()
    body, panel, stat = read("DR_PlayerBody.txt"), read("DR_CharacterPanel.txt"), read("DR_StatManager.txt")
    assert "RootScript   NetId 976 " in body and "sim   5  PlayerName: String" in body
    assert "RootScript   NetId 712 " in panel and "name: Self().IPlayer.Data.PlayerName" in panel
    assert "Self().IStatManager_Client.Stats" in panel
    assert "RootScript   NetId 7 " in stat and "Recipe: DR_StatManager" in body
    assert "Stat: STUI_AltaStat_Health_MaxHealth_DisplayOnly" in body


def test_off_changes_nothing():
    for text in (None, "", "0", "off"):
        with Switched(text):
            assert menus.chosen() == set() and menus.announce("Somebody") == ""
            for netid in (976, 7, 712, 719, 1105, 932, 279):
                assert menus.live_state(netid, shape(netid), "Somebody") is None
            assert menus.body_scripts(BODY_EXTRA) == BODY_EXTRA
            assert producer.ANNOUNCED == {} and menus._names == {}


def test_what_the_switch_means():
    with Switched("1"):
        assert menus.chosen() == {"character"}
    with Switched("Character, STATS"):
        assert menus.chosen() == {"character", "stats"}
    with Switched("1,stats"):
        assert menus.chosen() == {"character", "stats"}
    with Switched("social,ranch,challenges_party,nonsense"):          # not made: named in the log, nothing sent
        assert menus.chosen() == set() and menus._warned == {"social", "ranch", "challenges_party", "nonsense"}
        assert menus.live_state(719, shape(719), "Somebody") is None and producer.ANNOUNCED == {}
    assert set(menus.WHY_NOT) >= {"social", "ranch", "challenges_personal", "challenges_party", "equipment"}
    assert not set(menus.WHY_NOT) & set(menus.KNOWN)
    assert {n for n in menus.WHY_NOT if n != "equipment"} <= set(windows.WINDOWS)


def test_the_name_goes_into_the_body_script():
    with Switched("character"):
        before = dict(shape(976), branch_value=0x4481, var_values={18: True})       # what looks.py and links.py put in stays
        assert menus.live_state(976, before, "Test Rider") is None and producer.ANNOUNCED == {}      # not announced: not sent
        assert menus.announce("Test Rider") == "Test Rider"
        after = menus.live_state(976, before, "Test Rider")
        assert after is not before and before["var_values"] == {18: True}
        assert set(after["var_values"]) == {18, menus.PLAYER_NAME} and after["var_values"][18] is True
        text = after["var_values"][menus.PLAYER_NAME]
        assert isinstance(text, producer.Text) and text.number == menus.NAME_FIRST
        assert producer.ANNOUNCED == {menus.NAME_FIRST: "Test Rider"}
        assert {k: v for k, v in after.items() if k != "var_values"} == {k: v for k, v in before.items() if k != "var_values"}
        assert script_state.fitting_values(after, 976).keys() == after["var_values"].keys()      # the kind fits: it is sent
        with_name, without = payload([(3, 976, after)]), payload([(3, 976, before)])
        assert with_name[0] > without[0]
        # again: the same state, the same number, nothing more announced
        assert menus.announce(" Test Rider ") == "Test Rider"
        again = menus.live_state(976, before, "Test Rider")
        assert again["var_values"][menus.PLAYER_NAME].number == menus.NAME_FIRST and len(producer.ANNOUNCED) == 1
        assert payload([(3, 976, again)]) == with_name


def test_only_the_body_script_in_its_recorded_form():
    with Switched("character,stats"):
        menus.announce("Test Rider")
        announced = dict(producer.ANNOUNCED)
        assert menus.live_state(976, shape(976), "Test Rider") is not None
        for netid in (7, 712, 719, 1105, 932, 279, 9, 34):
            assert menus.live_state(netid, shape(netid), "Test Rider") is None
        assert menus.live_state(976, dict(shape(976), var_members=22), "Test Rider") is None      # not the Simulated form
        other = shape(976)
        other = dict(other, var_kinds=[(16, script_state.NUMBER_KIND)] * len(other["var_kinds"]))
        assert menus.live_state(976, other, "Test Rider") is None
        assert menus.live_state(976, {k: v for k, v in shape(976).items() if k != "var_kinds"}, "Test Rider") is None
        assert menus.live_state(976, shape(976), "Somebody Else") is None      # a name nobody announced
        assert producer.ANNOUNCED == announced


def test_names():
    with Switched("character"):
        assert menus.plain_name(None) == "" and menus.plain_name("  ") == ""
        assert menus.plain_name(" Jos\u00e9 \u2603 Rider\n") == "Jos  Rider"
        assert len(menus.plain_name("x" * 100)) == menus.NAME_LETTERS
        assert menus.announce("") == "" and menus.announce("\u2603") == "" and menus.announce(None) == ""
        assert menus.live_state(976, shape(976), "") is None and menus.live_state(976, shape(976), "\u2603") is None
        assert producer.ANNOUNCED == {}
        one, two = menus.name_number("First"), menus.name_number("Second")
        assert (one, two, menus.name_number("First")) == (menus.NAME_FIRST, menus.NAME_FIRST + 1, menus.NAME_FIRST)
        assert producer.ANNOUNCED == {one: "First", two: "Second"}
        # what is announced can be written and read back as the game's NetId-update block
        w = BitWriter()
        producer.write_announced(w, producer.ANNOUNCED)
        assert producer.read_announced(BitReader(w.to_bytes(), w.num_bits)) == producer.ANNOUNCED
    with Switched("character"):
        producer.ANNOUNCED[menus.NAME_FIRST] = 0x1234            # somebody else took the number: no name, nothing overwritten
        assert menus.announce("First") == "" and menus.live_state(976, shape(976), "First") is None
        assert producer.ANNOUNCED == {menus.NAME_FIRST: 0x1234}
    with Switched("character"):
        for n in range(menus.NAME_COUNT):
            assert menus.name_number(f"name {n}") == menus.NAME_FIRST + n
        assert menus.name_number("one too many") is None and len(producer.ANNOUNCED) == menus.NAME_COUNT


def test_the_stat_script_goes_on_the_body_last():
    with Switched("character"):
        assert menus.body_scripts(BODY_EXTRA) == BODY_EXTRA
    with Switched("stats"):
        assert menus.announce("Test Rider") == "" and menus.live_state(976, shape(976), "Test Rider") is None
        assert menus.body_scripts(BODY_EXTRA) == BODY_EXTRA + ",7"
        assert menus.body_scripts(BODY_EXTRA + ",7") == BODY_EXTRA + ",7" and menus.body_scripts("") == ""
        with_windows = windows.body_scripts(BODY_EXTRA, [n for n, w in windows.WINDOWS.items() if not w.why_not])
        both = menus.body_scripts(with_windows)
        assert both == with_windows + ",7" and both.split(",")[:-1] == with_windows.split(",")      # the others keep their place
        # it is sent as recorded, with no variable and no branch bit of the server's
        state = shape(7)
        assert menus.live_state(7, state, "Test Rider") is None and "var_values" not in state and state["branch_value"] == 0
        assert payload([(9, 7, state)])[0] > 0
        assert producer.ANNOUNCED == {}


def test_beside_the_windows():
    """The hook: menus first, then the windows; a window's script is never touched by menus, the body's never by windows."""
    names = [n for n, w in windows.WINDOWS.items() if not w.why_not]
    numbers = {script: 3 + n for n, script in enumerate([976, 12, 225, 279, 34, 9, 365, 703, 712, 1218, 611, 719, 1105, 932])}
    hooked = lambda netid, st, open_name: (menus.live_state(netid, st, "Test Rider")
                                           or windows.live_state(netid, st, 3, numbers, names, open_name))
    with Switched():
        off = {n: hooked(n, shape(n), "character") for n in numbers}
    with Switched("1"):
        menus.announce("Test Rider")
        on = {n: hooked(n, shape(n), "character") for n in numbers}
        assert off[976] is None and set(on[976]["var_values"]) == {menus.PLAYER_NAME}
        for n in numbers:
            if n != 976:
                assert (on[n] is None) == (off[n] is None)
                if on[n] is not None:
                    assert payload([(numbers[n], n, on[n])]) == payload([(numbers[n], n, off[n])])
        assert on[712]["branch_value"] >> 12 & 1                         # the character window is open in both
        payload([(numbers[n], n, on[n] or shape(n)) for n in sorted(numbers, key=numbers.get)])



# ---- the steps of the evening of 23 December: namebit, statlist, statout, ranchtext, ranchui (ds/world/menu_fill.py) ----
from ds.world import menu_fill, panels  # noqa: E402

NEW_STEPS = ("namebit", "statlist", "statout", "ranchtext", "ranchui")
WINDOW_NAMES = [n for n, w in windows.WINDOWS.items() if not w.why_not]
RANCH_KNOBS = ("ALTA_MENUS_RANCH_BITS", "ALTA_MENUS_RANCH_ROOT_BITS")


class Filled(Switched):
    """Switched, and nothing kept in menu_fill from another test; the two knobs of the ranch part are not set."""

    def __enter__(self):
        super().__enter__()
        self.kept = (menu_fill._server, dict(menu_fill._part), set(menu_fill._warned), {k: os.environ.pop(k, None) for k in RANCH_KNOBS})
        menu_fill._server = None
        menu_fill._part.clear(); menu_fill._warned.clear()
        return self

    def __exit__(self, *exc):
        menu_fill._server = self.kept[0]
        menu_fill._part.clear(); menu_fill._part.update(self.kept[1])
        menu_fill._warned.clear(); menu_fill._warned.update(self.kept[2])
        for k, v in self.kept[3].items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
        super().__exit__(*exc)


class Server:
    """What menu_fill.joined asks a server: the worn clothes and the company's tier."""

    def __init__(self, protection=0.0, tier=1):
        worn = type("Worn", (), {"protection": lambda self: protection})()
        self.gameplay, self.tiers = type("Gameplay", (), {"equipment": worn})(), type("Tiers", (), {"tier": tier})()


def body_instances():
    """The body's scripts as the server lists them with every window on: [(instance number, script, state)]."""
    extra = windows.body_scripts(BODY_EXTRA, WINDOW_NAMES)
    extra = menus.body_scripts(extra)
    scripts = [976] + [int(item.partition(":")[0]) for item in extra.split(",")]
    return [(3 + n, script, shape(script)) for n, script in enumerate(scripts)]


def hooked(instances, open_name):
    """The two hook lines of the note, as panels.py will have them: the part is added last, and each state goes through
    the windows first and through menu_fill last. -> [(number, script, state as it is sent)]"""
    instances = menu_fill.with_copies(instances)
    numbers = {script: number for number, script, _ in instances}
    out = []
    for number, script, state in instances:
        made = menus.live_state(script, state, "Test Rider") or windows.live_state(script, state, 3, numbers, WINDOW_NAMES, open_name)
        out.append((number, script, menu_fill.live_state(script, made, state, 3, numbers, open_name) or state))
    return out


def bits_of(value):
    """A value's own bits, after the yes that it changed."""
    w = BitWriter()
    left = value.write_delta(w)
    return w.num_bits, w.to_bytes(), left


def test_the_new_numbers_are_the_recorded_ones():
    f = menu_fill
    for step in NEW_STEPS[1:]:
        assert f.kinds_fit(step) == "", f.kinds_fit(step)
    stats, ranch, part = shape(f.STAT_MANAGER), shape(f.RANCH), shape(f.RANCH_UI)
    assert (stats["var_members"], stats["branch_bits"]) == (8, 10) and (ranch["var_members"], ranch["branch_bits"]) == (25, 44)
    assert (part["var_members"], part["branch_bits"]) == (1, 12)
    assert script_state.variable_names(sim.ADIC_RECORDS[f.STAT_MANAGER], SIM)[f.ALL_STATS:f.ALL_VALUES + 1] == ["AllStats", "AllValues"]
    names = script_state.variable_names(sim.ADIC_RECORDS[f.RANCH], SIM)
    assert [names[m] for m in (f.R_BUILD_ERROR, f.R_FOUND_TEXT, f.R_RELOCATE_ERROR, f.R_PICKUP_ERROR, f.R_PLACE_ERROR, f.R_TENT_ERROR,
                               f.R_TENT_TEXT, f.R_WIDGET, f.R_BUILD_SHOW, f.R_VALID, f.R_PLACE_SHOW)] == [
        "BuildModeErrorMsg", "FoundRanchText", "RanchFreeRelocateError", "RanchPickupErrorMsg", "RanchPlacementErrorMsg",
        "TentPackUpErrorMessage", "TentPackUpText", "RanchWidget", "BuildModeShow", "PanelValid", "RanchPlacementShow"]
    # the list of assets is of the kind the windows' own list of open windows has, which the game takes (SEEN)
    assert stats["var_kinds"][f.ALL_STATS] == shape(712)["var_kinds"][0]
    # the part and the stat have numbers in the game's dictionary: nothing is announced for them
    assert sim.ADIC_RECORDS[f.RANCH_UI] == producer.ds_asset_id(f.RANCH_PART_PATH)
    assert sim.ADIC_RECORDS[f.DAMAGE_REDUCTION] == producer.ds_asset_id(
        f.DAMAGE_REDUCTION_PATH + "." + f.DAMAGE_REDUCTION_PATH.rsplit("/", 1)[1])
    assert windows.WINDOWS["ranch"].script == f.RANCH and windows.WINDOWS["ranch"].members == f.RANCH_MEMBERS
    assert windows.WINDOWS["ranch"].bits == 1 << 15 and not windows.WINDOWS["ranch"].bits & f.RANCH_CONDITIONS
    # texts: words of the dictionary, or announced out of this piece's own range
    words = {text: n for n, text in enumerate(sim.ADIC_RECORDS) if isinstance(text, str)}
    assert words["GameUI"] == 3 and words["Content"] == 0
    for table, key in list(f.RANCH_TEXTS.values()) + [f.PLACE_LOW_TIER, f.PLACE_NOT_LEADER]:
        assert table in ("GameUI", "Content") and (key in words) != (key in f.ANNOUNCE.values()), key
    assert all(12800 <= n <= 12849 for n in f.ANNOUNCE) and f.ANNOUNCE[f.CONTENT_NUMBER] == "Content"
    assert not set(f.ANNOUNCE) & set(range(menus.NAME_FIRST, menus.NAME_FIRST + menus.NAME_COUNT))
    assert all(t.isascii() and t not in words or t == "Content" for t in f.ANNOUNCE.values())
    assert f.UI_ALLOWED == sum(1 << b for b in range(4, 8)) and f.UI_LINK | f.UI_IN == 0x30


def test_the_reader_says_the_same_of_the_new_steps():
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "emulator_out", "swarm4", "game-side", "reader", "out")
    if not os.path.isdir(out):
        print("     (no reader output here: skipped)")
        return
    read = lambda name: open(os.path.join(out, name), encoding="utf-8", errors="replace").read()
    ranch, stat, body = read("DR_RanchPanel.txt"), read("DR_StatManager.txt"), read("DR_PlayerBody.txt")
    assert "RootScript_Proxy0   NetId 6134   11 states, 13 actions, 12 branch bits" in ranch
    for line in ("sim   9  RanchWidget: NodeHandle", "sim  17  PanelValid: Bool", "sim  22  RanchPlacementShow: Bool",
                 "sim  14  BuildModeShow: Bool", "sim   5  RanchPlacementErrorMsg: Text", "sim   0  ranchHandle: NodeHandle",
                 "[23] Condition State  if !TentClaim  {bit 32}", "if !MainLandClaim.IPlaceable.WhilePlaced  {bit 34}",
                 "[39] Condition State  if !MainLandClaim  {bit 40}", "[37] Condition State  if Self().IPartyMember.Leader != Self()  {bit 39}",
                 "[5] Invoke Procedure Entity State  {bit 17}", "[7] Define State Procedure  {bit 18, inside: part RootScript_Proxy0 NetId 6134}",
                 "[9] ProxyImplementInState (no source text)  {bit 4}", "[0] Procedure In  {bit 5}", "[2] Widget State  {bit 7}",
                 "Widget: WBP_RanchManage", "FoundRanchErrorMsg: ^RanchPlacementErrorMsg"):
        assert line in ranch, line
    assert "{bit 37}" in ranch and "Self().IProgression.Data.Tier.Value < 2" in ranch
    for table, key in list(menu_fill.RANCH_TEXTS.values()) + [menu_fill.PLACE_LOW_TIER, menu_fill.PLACE_NOT_LEADER]:
        assert f'"{key}"' in ranch and (f'Text("{table}", "{key}")' in ranch.replace('",\n', '", ') or key in ranch), key
    assert "sim   2  AllStats: AssetArray" in stat and "sim   3  AllValues: NumberArray" in stat
    assert "[4] Implement Out State  {bit 8}" in stat and "? ^AllStats" in stat and "? ^AllValues" in stat
    assert "[14] Implement Out State  {bit 11}" in body and "PlayerName: PlayerName" in body
    stui = read("all_STUI.txt")
    at = stui.index("#### STUI_AltaStat_DamageReduction ")
    block = stui[at:stui.index("\n#### ", at + 5)]
    assert "NetId 80" in block and "ShowOnPlayerStatPanel: true" in block and "Max: 100" in block


def test_the_new_steps_are_off_without_their_value():
    for text in (None, "", "0", "1", "character,stats"):
        with Filled(text):
            menus.announce("Test Rider")
            announced = dict(producer.ANNOUNCED)
            assert not set(announced) & set(menu_fill.ANNOUNCE) and menu_fill.announce() is False
            instances = body_instances()
            assert menu_fill.with_copies(instances) is instances and menu_fill._part == {}
            numbers = {script: number for number, script, _ in instances}
            for number, script, state in instances + [(99, menu_fill.RANCH_UI, shape(menu_fill.RANCH_UI))]:
                made = windows.live_state(script, state, 3, numbers, WINDOW_NAMES, "ranch")
                assert menu_fill.live_state(script, made, state, 3, numbers, "ranch") is made
                assert menu_fill.live_state(script, None, state, 3, numbers, "ranch") is None
            assert menu_fill.stat_state(shape(7)) is None and menus.live_state(7, shape(7), "Test Rider") is None
            named = menus.live_state(976, dict(shape(976), branch_value=0x4481), "Test Rider")
            assert named is None or named["branch_value"] == 0x4481
            assert producer.ANNOUNCED == announced
    with Filled():                                                   # the same bytes with and without the hooks
        plain = [(n, s, windows.live_state(s, st, 3, {s2: n2 for n2, s2, _ in body_instances()}, WINDOW_NAMES, "ranch") or st)
                 for n, s, st in body_instances()]
        assert payload(hooked(body_instances(), "ranch")) == payload(plain)


def test_what_the_new_values_mean():
    with Filled("namebit"):
        assert menus.chosen() == {"namebit", "character"}
    with Filled("statlist"):
        assert menus.chosen() == {"statlist", "stats"} and menus.body_scripts(BODY_EXTRA) == BODY_EXTRA + ",7"
    with Filled("statout"):
        assert menus.chosen() == {"statout", "statlist", "stats"}
    with Filled("ranchtext"):
        assert menus.chosen() == {"ranchtext"} and menus.body_scripts(BODY_EXTRA) == BODY_EXTRA
    with Filled("ranchui"):
        assert menus.chosen() == {"ranchui", "ranchtext"}
    with Filled("1"):
        assert menus.chosen() == {"character"}                       # what was in use keeps its meaning
    with Filled("ranch,horse,feedback,customization"):               # still not made: named in the log, nothing sent
        assert menus.chosen() == set() and menus._warned == {"ranch", "horse", "feedback", "customization"}
    assert set(NEW_STEPS) <= set(menus.KNOWN) and not set(NEW_STEPS) & set(menus.READY)


def test_namebit():
    before = dict(shape(976), branch_value=0x4481)
    with Filled("character"):
        menus.announce("Test Rider")
        assert menus.live_state(976, before, "Test Rider")["branch_value"] == 0x4481
    with Filled("namebit"):
        assert menus.live_state(976, before, "Test Rider") is None   # not announced yet: neither the name nor the bit
        menus.announce("Test Rider")
        after = menus.live_state(976, before, "Test Rider")
        assert after["branch_value"] == 0x4481 | 1 << 11 and before["branch_value"] == 0x4481
        assert isinstance(after["var_values"][menus.PLAYER_NAME], producer.Text)
        assert payload([(3, 976, after)])[0] > 0


def test_statlist():
    from ds.world.inventory import AssetRef
    with Filled("statlist"):
        state = shape(7)
        made = menus.live_state(7, state, "")
        assert made is not state and "var_values" not in state
        assert set(made["var_values"]) == {menu_fill.ALL_STATS, menu_fill.ALL_VALUES} and made["branch_value"] == 0
        stats, values = made["var_values"][menu_fill.ALL_STATS], made["var_values"][menu_fill.ALL_VALUES]
        assert stats.items == (AssetRef(menu_fill.DAMAGE_REDUCTION),) and values.items == (0.0,)
        assert script_state.fitting_values(made, 7).keys() == made["var_values"].keys()
        nothing_worn = payload([(9, 7, made)])
        assert nothing_worn[0] > payload([(9, 7, state)])[0]
        menu_fill.joined(Server(protection=20.0))
        worn = menus.live_state(7, state, "")
        assert worn["var_values"][menu_fill.ALL_VALUES].items == (20.0,)
        assert 64 <= payload([(9, 7, worn)])[0] - nothing_worn[0] <= 72      # 'Prim', a 0 and the float where a "no" stood
        for value, shown in ((250.0, 100.0), (-5.0, 0.0), (float("nan"), 0.0)):
            menu_fill.joined(Server(protection=value))
            assert menus.live_state(7, state, "")["var_values"][menu_fill.ALL_VALUES].items == (shown,)
        menu_fill.joined(object())                                   # a server that keeps no clothes
        assert menus.live_state(7, state, "")["var_values"][menu_fill.ALL_VALUES].items == (0.0,)
        assert menus.live_state(7, dict(state, var_members=4), "") is None       # not the Simulated form
        assert menus.live_state(976, shape(976), "Test Rider") is None and producer.ANNOUNCED == {}
        # the list of numbers is written by the same list writer as the list of assets ('Arr ', the length, the elements)
        w = BitWriter()
        assert worn["var_values"][menu_fill.ALL_VALUES].write_delta(w) == 0
        raw = BitReader(w.to_bytes(), w.num_bits)
        assert raw.read_bit() == 1 and raw.read_bits(32) == 0x41727220          # "no noes before", then 'Arr '
    with Filled("statout"):
        assert menus.live_state(7, shape(7), "")["branch_value"] == menu_fill.STAT_OUT == 1 << 8
        assert menus.live_state(7, dict(shape(7), branch_value=0x3ff), "")["branch_value"] == 0x3ff


def test_ranchtext():
    from ds.world import challenge_window
    f = menu_fill
    with Filled("ranchtext"):
        assert hooked(body_instances(), "ranch")[0][0] == 3 and producer.ANNOUNCED == {}      # not announced: nothing sent
        numbers = {script: number for number, script, _ in body_instances()}
        made = windows.live_state(f.RANCH, shape(f.RANCH), 3, numbers, WINDOW_NAMES, "ranch")
        assert f.live_state(f.RANCH, made, shape(f.RANCH), 3, numbers, "ranch") is made
        assert menus.announce("Test Rider") == "" and producer.ANNOUNCED == f.ANNOUNCE
        for open_name in ("ranch", "character", None):
            made = windows.live_state(f.RANCH, shape(f.RANCH), 3, numbers, WINDOW_NAMES, open_name)
            filled = f.live_state(f.RANCH, made, shape(f.RANCH), 3, numbers, open_name)
            assert filled is not made and filled["branch_value"] & ~f.RANCH_CONDITIONS == made["branch_value"]
            assert filled["branch_value"] & f.RANCH_CONDITIONS == f.NO_TENT | f.NO_RANCH_PLACED | f.NO_CLAIM | f.LOW_TIER
            assert bool(filled["branch_value"] >> 15 & 1) == (open_name == "ranch")
            assert {m: v for m, v in filled["var_values"].items() if m in made["var_values"]} == made["var_values"]
            new = {m: v for m, v in filled["var_values"].items() if m not in made["var_values"]}
            assert set(new) == {1, 2, 4, 5, 6, 7, f.R_BUILD_SHOW, f.R_VALID, f.R_PLACE_SHOW}       # 3: no reason, 9: no part
            assert all(new[m] is True for m in (f.R_BUILD_SHOW, f.R_VALID, f.R_PLACE_SHOW))
            assert script_state.fitting_values(filled, f.RANCH).keys() >= filled["var_values"].keys()
            assert payload([(numbers[f.RANCH], f.RANCH, filled)])[0] > payload([(numbers[f.RANCH], f.RANCH, made)])[0]
        words = {text: n for n, text in enumerate(sim.ADIC_RECORDS) if isinstance(text, str)}
        found, low = new[f.R_FOUND_TEXT], new[f.R_PLACE_ERROR]
        assert (found.table_number, found.key_number) == (3, words["RanchManage.Btn_FoundRanch.ButtonText"])
        assert (low.table_number, low.key_number) == (f.CONTENT_NUMBER, 12801)
        assert (new[f.R_TENT_ERROR].table_number, new[f.R_TENT_ERROR].key_number) == (12800, words["DR_RanchPanel.TentNoTentError"])
        # the same bits as the Text the challenge window's title is written with
        assert bits_of(found) == bits_of(challenge_window.GameText(found.table_number, found.key_number))
        # from tier 2 on the reason is the missing party, by the script's own rule
        menu_fill.joined(Server(tier=2))
        later = f.live_state(f.RANCH, made, shape(f.RANCH), 3, numbers, None)
        assert later["branch_value"] & f.RANCH_CONDITIONS == f.NO_TENT | f.NO_RANCH_PLACED | f.NO_CLAIM | f.NOT_LEADER
        assert later["var_values"][f.R_PLACE_ERROR].key_number == 12802
        # no part without `ranchui`; other scripts are left alone; the whole body can be written
        instances = body_instances()
        assert f.with_copies(instances) is instances and f._part == {}
        assert f.live_state(f.RANCH_UI, None, shape(f.RANCH_UI), 3, numbers, "ranch") is None
        sent = hooked(body_instances(), "ranch")
        assert [s for _, s, _ in sent] == [s for _, s, _ in instances] and payload(sent)[0] > 0
    with Filled("ranchtext"):                                        # a number that means something else: nothing is sent
        producer.ANNOUNCED[12801] = "something else"
        assert menu_fill.announce() is False and producer.ANNOUNCED == {12801: "something else"}
        made = windows.live_state(f.RANCH, shape(f.RANCH), 3, numbers, WINDOW_NAMES, "ranch")
        assert f.live_state(f.RANCH, made, shape(f.RANCH), 3, numbers, "ranch") is made


def test_ranchui():
    f = menu_fill
    with Filled("ranchui"):
        instances = body_instances()
        assert f.with_copies(instances) is instances                 # before the texts are announced: no part either
        menus.announce("Test Rider")
        more = f.with_copies(instances)
        numbers = {script: number for number, script, _ in more}
        number, script, state = more[-1]
        assert more[:-1] == instances and len(instances) == len(more) - 1
        assert (number, script) == (max(n for n, _, _ in instances) + 1, f.RANCH_UI) and f._part == {f.RANCH_UI: number}
        assert state["parent"] == numbers[f.RANCH] and state["var_members"] == 1 and state["branch_value"] == 0
        handle = lambda v: (v.entity, v.instance, v.node)
        for open_name in ("ranch", "map", None):
            sent = {s: st for _, s, st in hooked(body_instances(), open_name)}
            part, root = sent[f.RANCH_UI], sent[f.RANCH]
            assert part["branch_value"] == (0x30 if open_name == "ranch" else 0) and part["parent"] == numbers[f.RANCH]
            assert handle(part["var_values"][f.UI_HANDLE]) == handle(root["var_values"][f.R_WIDGET]) == (3, number, f.UI_WIDGET)
            assert handle(root["var_values"][8]) == (3, numbers[f.RANCH], 4)          # the frame, as windows.py sends it
            assert not root["branch_value"] & (f.RANCH_CALL | f.RANCH_DEFINE)
            assert script_state.fitting_values(part, f.RANCH_UI).keys() == part["var_values"].keys()
            assert script_state.fitting_values(root, f.RANCH).keys() >= root["var_values"].keys()
        both = hooked(body_instances(), "ranch")
        size, data = payload(both)
        assert size > payload(both[:-1])[0] and len(data) * 8 >= size
        # the knobs: only the bits they are for
        os.environ["ALTA_MENUS_RANCH_BITS"] = "fff"
        assert f.ui_bits() == 0xf0                       # 8 to 11 are refused too (reviewer): 10 is the crash of run 153701
        os.environ["ALTA_MENUS_RANCH_BITS"] = "b0"
        os.environ["ALTA_MENUS_RANCH_ROOT_BITS"] = "ffffffffffff"
        assert f.ui_bits() == 0xb0 and f.root_bits() == f.RANCH_CALL | f.RANCH_DEFINE
        sent = {s: st for _, s, st in hooked(body_instances(), "ranch")}
        assert sent[f.RANCH_UI]["branch_value"] == 0xb0
        assert sent[f.RANCH]["branch_value"] & (f.RANCH_CALL | f.RANCH_DEFINE) == f.RANCH_CALL | f.RANCH_DEFINE
        closed = {s: st for _, s, st in hooked(body_instances(), None)}
        assert closed[f.RANCH]["branch_value"] & (f.RANCH_CALL | f.RANCH_DEFINE) == f.RANCH_DEFINE
        assert closed[f.RANCH_UI]["branch_value"] == 0
        os.environ["ALTA_MENUS_RANCH_BITS"] = "nonsense"
        assert f.ui_bits() == 0x30
    with Filled("ranchui"):                                          # the ranch window is not on the body: no part
        menus.announce("Test Rider")
        bare = [(3, 976, shape(976)), (4, 279, shape(279))]
        assert f.with_copies(bare) is bare and f._part == {}


def test_the_hooks_fit_panels():
    """The lines the note asks for name what panels.py has today; with them in, HudPanels does what `hooked` does here.
    Since 24 December the hooks are declared in window_registry.py and panels.py walks them: the same places as before."""
    from ds.world import window_registry as R
    copies = [part.name for part, _ in R.BUILT["copies"]]
    assert copies[copies.index("job_window") + 1] == "menu_fill"                # the hooks are in since 23 Dec
    windows_only = [(part.name, step.first) for part, step in R.BUILT["live"] if step.on == R.OTHER]
    assert windows_only[-1] == ("menu_fill", False)          # the last one: what it gives is the state
    assert windows_only[0] == ("menus", True)                # the name: its answer is the state, nobody after it is asked
    server = open(os.path.join(os.path.dirname(os.path.abspath(panels.__file__)), "..", "server.py"), encoding="utf-8").read()
    assert "self.panels.player_name = menus.announce(getattr(self.begun_play, \"character_name\", \"\"))" in server
    assert "            hud_status.joined(self)\n" in server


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
