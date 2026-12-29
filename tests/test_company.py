"""The company progress window's party thing (ds/world/company.py, ALTA_COMPANY). Offline: nothing here was seen in the game.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_company.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import challenge_list as L, challenges, company as C, events, panels, producer, script_state, sim  # noqa: E402
from ds.world.inventory import AnyValue, AssetRef, EntityRef  # noqa: E402
from ds.world.sim import Simulation  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(HERE, "..", "..", "emulator_out", "swarm4", "game-side", "reader", "index.tsv")
NAMES = [C.SWITCH] + [C.SWITCH + tail for tail in ("_CHOICE", "_SELECT", "_TITLE", "_TIER", "_LATER", "_SETS", "_PARTY_BITS",
                                                    "_BITS", "_TIER_BITS", "_PARTY_VALUES", "_LOCKS")] + [
    L.SWITCH, L.SWITCH + "_GROUPS", L.SWITCH + "_WRAPPER_BITS", L.SWITCH + "_COPY_BITS", L.SWITCH + "_MOST", "ALTA_CHALLENGES",
    "ALTA_WINDOWS", "ALTA_CHALLENGE_WINDOW", "ALTA_MENUS"]
PLAYER = 3
BODY = "12,225,279,34,9,0,365,650,703"
WHO = "Test Rider"                                       # a made-up name: no player's name is in this file


class switches:
    """The settings of this file for one test, and as they were afterwards."""

    def __init__(self, **now):
        self.now = now

    def __enter__(self):
        self.before = {k: os.environ.get(k) for k in NAMES}
        self.joined, self.theirs, self.announced = C._now, L._now, dict(producer.ANNOUNCED)
        self.listeners, self.tracker, self.texts = list(events._listeners), challenges.current, dict(C._texts)
        for k in NAMES:
            os.environ.pop(k, None)
        os.environ.update(self.now)
        C._fits.clear()

    def __exit__(self, *_):
        C._now, L._now, challenges.current = self.joined, self.theirs, self.tracker
        producer.ANNOUNCED.clear()
        producer.ANNOUNCED.update(self.announced)
        C._texts.clear()
        C._texts.update(self.texts)
        events._listeners[:] = self.listeners
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


class Tier:
    def __init__(self, tier=1):
        self.tier = tier


def shape(netid, mode=producer.DS_SYNC_SIMULATED):
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return script_state.state_for(sim.ADIC_RECORDS[netid], mode)


def _plain_bits(w):
    r = producer.BitReader(w.to_bytes(), w.num_bits)
    return "".join(str(r.read_bit()) for _ in range(w.num_bits))


def _written(value):
    w = producer.BitWriter()
    value.write_delta(w)
    return w


def world_with(changed=None, tier=1, **more):
    world = Simulation()
    world.player = type("P", (), {"position": (0.0, 0.0, 0.0), "entity_id": PLAYER})()
    return world, C.joined(world=world, body=PLAYER, changed=changed, tiers=Tier(tier), player=WHO, **more)


def run(world, first, count):
    for frame in range(first, first + count):
        world.producer.produce_frame_bits(frame, max_bits=91_000)
    assert not world.producer.failures, world.producer.failures
    return first + count


def window_of(p=None, key=36):
    """The window's script as panels gives it with both hooks in, J pressed (see the note)."""
    p = p or panels.HudPanels()
    text = p.body_scripts(BODY)
    numbers = {int(s.partition(":")[0]): 3 + n for n, s in enumerate(text.split(","))}
    if p.open is None:
        p.feed_input([key])
        p.feed_input([])
    state = shape(C.PANEL)
    made = p.live_state(C.PANEL, state, PLAYER, numbers, 60)
    return C.live_state(C.PANEL, made, state, PLAYER), p


def test_off_changes_nothing():
    with switches(ALTA_WINDOWS="challenges_party"):
        assert C.level() == 0 and C.choice() == 0 and C.title_mode() == ""
        before = dict(producer.ANNOUNCED)
        world = Simulation()
        assert C.joined(world=world, body=PLAYER, player=WHO) is None
        assert not world.producer.entities and producer.ANNOUNCED == before and not C._texts
        made = {"var_members": C.PANEL_MEMBERS, "var_values": {C.PANEL_ENUM: AssetRef(C.PARTY_WINDOW)}}
        assert C.live_state(C.PANEL, made, shape(C.PANEL), PLAYER) is made
        assert C.live_state(C.PANEL, None, shape(C.PANEL), PLAYER) is None
        window, p = window_of()
        assert p.open == "challenges_party" and C.PANEL_MANAGER not in window["var_values"]
    with switches(**{C.SWITCH: "nonsense"}):
        assert C.level() == 0
    for text, want in (("party", 1), ("manager", 2), ("sets", 3), ("status", 4), ("1", 4), ("0", 0), ("off", 0)):
        assert C.level(text) == want
    with switches(**{C.SWITCH: "status"}):
        assert C.choice() == 2                           # without the record there are no rows (run 093554)
    with switches(**{C.SWITCH: "manager"}):
        assert C.choice() == 1                           # no set's thing yet: no choice
    with switches(**{C.SWITCH: "1"}):
        assert C.choice() == 2
    with switches(**{C.SWITCH: "1", C.SWITCH + "_CHOICE": "0"}):
        assert C.choice() == 0
    with switches(**{C.SWITCH: "party", C.SWITCH + "_CHOICE": "chosen", C.SWITCH + "_TITLE": "plain"}):
        assert C.choice() == 0 and C.title_mode() == ""  # step 1 touches nothing on the body


def test_the_layouts_are_the_recorded_ones():
    with switches():
        for step in (1, 2, 3, 4):
            assert C.fits(step) == "", C.fits(step)
    party = shape(C.PARTY, producer.DS_SYNC_REMOTE)
    assert (party["var_members"], party["branch_bits"]) == (14, 30)
    assert shape(C.MANAGER, producer.DS_SYNC_REMOTE)["var_members"] == 6 and shape(C.TIER, producer.DS_SYNC_REMOTE)["var_members"] == 3


def test_the_numbers_are_the_games():
    assert sim.ADIC_RECORDS[C.PARTY] == producer.ds_asset_id(C.PARTY_RECIPE + ":RootScript_Compiled")
    assert [L.SETS[n] for n in C.SET_NAMES] == [2637, 2653, 3126, 3182] and C.GROUP == L.GROUP["company"]
    assert set(C.ENTITY_IDS) <= set(L.ENTITY_IDS) and not set(C.ENTITY_IDS) & set(L.ENTITY_IDS[:11])
    assert (C.STATE_TYPE, C.PER_GROUP_TYPE, C.SUMMARY_TYPE) == (L.STATE_TYPE, L.PER_GROUP_TYPE, L.SUMMARY_TYPE)
    if not os.path.exists(INDEX):
        print("   (reader/index.tsv is not here: the numbers were not compared)")
        return
    rows = {}
    with open(INDEX, encoding="utf-8") as f:
        for line in f:
            cells = line.rstrip("\n").split("\t")
            rows[cells[0]] = (cells[1], cells[-1])
    wanted = {"DR_Party": C.PARTY, "DR_Component_ChallengeManager": C.MANAGER, "DR_Component_Tier": C.TIER,
              "DR_Player_ChallengesPanel": C.PANEL, "STUI_ChallengeSetGroup_Ranch": C.GROUP,
              "STUI_ChallengeManager_PanelInterfaceType_Party": C.PARTY_PANEL, "STUI_EHudPanel_Challengees_Party": C.PARTY_WINDOW,
              **{f"STUI_ETier_{n}": number for n, number in C.TIERS.items()}}
    for name, number in wanted.items():
        assert rows[name][0] == str(number), (name, rows[name])
    for name in ("STUI_ChallengeSetGroup_Ranch", "STUI_ChallengeManager_PanelInterfaceType_Party", "STUI_ETier_2"):
        assert sim.name_to_netid(f"{rows[name][1]}.{name}") == wanted[name], name
    assert rows["DR_Party"][1] + ".DR_Party" == C.PARTY_RECIPE


def test_step_party():
    told = []
    with switches(**{C.SWITCH: "party", C.SWITCH + "_LATER": "0", "ALTA_WINDOWS": "challenges_party"}):
        world, company = world_with(lambda: told.append(1))
        prod = world.producer
        assert company.level == 1 and company.number == 24 and sorted(prod.entities) == [24] and not company.wrappers
        assert producer.ANNOUNCED == {C.TEXT_FIRST: "Test Rider's Company"}
        e = prod.entities[24]
        assert (e.archetype, e.sync_mode) == ("DR_Party", producer.DS_SYNC_REMOTE)
        instances = company.party_instances()
        assert [(i, s) for i, s, _ in instances] == [(1, C.PARTY)]
        state = instances[0][2]
        assert state["branch_value"] == 3 and state["var_values"][C.P_LEADER] == EntityRef(PLAYER)
        assert state["var_values"][C.P_MEMBERS].items == (EntityRef(PLAYER),)
        assert state["var_values"][C.P_DEFAULT_NAME].number == C.TEXT_FIRST
        assert script_state.fitting_values(state, C.PARTY).keys() == state["var_values"].keys()
        # one script, no recipe entry: the form spawns.py writes for a Remote thing (the map's arrow, SEEN)
        from ds.world import spawns
        theirs = spawns.encode_ds_data([{"id": 1, "script": C.PARTY, "state": state}], producer.DS_SYNC_REMOTE)
        assert _plain_bits(theirs) == _plain_bits(producer.encode_ds_data(instances, producer.DS_SYNC_REMOTE, 0))
        frame = run(world, 5, 1)
        assert 24 in prod._shown
        assert prod.build_record(e, frame).num_bits + prod.RECORD_END_BITS <= C.RECORD_ROOM
        run(world, frame, C.NAME_AFTER + 2)
        assert company.known and told == []              # step 1: the body's scripts do not go out again for it
        window, p = window_of()                          # step 1 does not point the window at the party
        assert p.open == "challenges_party" and C.PANEL_MANAGER not in window["var_values"]
    with switches(**{C.SWITCH: "party", C.SWITCH + "_LATER": "0", C.SWITCH + "_PARTY_BITS": "0", C.SWITCH + "_PARTY_VALUES": "0"}):
        world, company = world_with()                    # the knobs for finding a crash: the bare thing
        state = company.party_instances()[0][2]
        assert state["branch_value"] == 0 and state["var_values"] == {}
        run(world, 5, 3)
        assert 24 in world.producer._shown
        bare = world.producer.entities[24].ds_data(0)    # nothing is told a second time
        assert bare is None
        os.environ[C.SWITCH + "_PARTY_VALUES"] = "1"     # (a switch that changes while it runs: the party is told again)
        assert world.producer.entities[24].ds_data(9) is not None
    with switches(**{C.SWITCH: "party", C.SWITCH + "_LATER": "3"}):
        world, company = world_with()
        assert company.number is None and not world.producer.entities
        for _ in range(80):
            world.step(0.05)
        assert company.number == 24 and 24 in world.producer.entities
    with switches(**{C.SWITCH: "party", C.SWITCH + "_LATER": "0"}):      # another join: the old one's things are not ours
        world, company = world_with()
        world2, company2 = world_with()
        assert C._now is company2 and company2.number == 24 and 24 in world2.producer.entities
        assert C.company_name("") == "Company" and C.company_name("x\u00e9y") == "xy's Company"


def test_step_manager():
    told = []
    with switches(**{C.SWITCH: "manager", C.SWITCH + "_LATER": "0", "ALTA_WINDOWS": "challenges_personal,challenges_party"}):
        world, company = world_with(lambda: told.append(1), tier=2)
        instances = company.party_instances()
        assert [(i, s) for i, s, _ in instances] == [(1, C.PARTY), (2, C.MANAGER), (3, C.TIER)]
        manager, tier = instances[1][2], instances[2][2]
        assert [a.netid for a in manager["var_values"][C.M_GROUPS].items] == [2526]
        assert manager["var_values"][C.M_PANEL_TYPE] == AssetRef(3274) and C.M_WRAPPERS not in manager["var_values"]
        assert manager["branch_value"] == 0 and tier["branch_value"] == 5
        assert tier["var_values"] == {C.T_BASE: AssetRef(178), C.T_TIER: AssetRef(107)}
        for script, state in ((C.MANAGER, manager), (C.TIER, tier)):
            assert script_state.fitting_values(state, script).keys() == state["var_values"].keys()
        window, p = window_of()
        assert C.PANEL_MANAGER not in window["var_values"]   # the game does not have the party yet
        frame = run(world, 5, C.NAME_AFTER + 3)
        assert company.known and told == [1] and company.party_there() == 24
        window, p = window_of(p)
        values = window["var_values"]
        assert values[C.PANEL_MANAGER] == EntityRef(24) and values[C.PANEL_ENUM] == AssetRef(C.PARTY_WINDOW)
        assert values[C.PANEL_STATE].values == {C.I_BY_SET: True} and C.PANEL_TITLE not in values
        assert script_state.fitting_values(window, C.PANEL).keys() == values.keys()
        producer.encode_ds_payload([(9, C.PANEL, window)], producer.DS_SYNC_SIMULATED)
        p.feed_input([35])                               # L: the personal window is not this file's
        p.feed_input([])
        assert p.open == "challenges_personal"
        made = p.live_state(C.PANEL, shape(C.PANEL), PLAYER, {C.PANEL: 9, 279: 5}, 60)
        assert C.live_state(C.PANEL, made, shape(C.PANEL), PLAYER) is made
        company.tiers.tier = 3                           # the company climbs: the party goes out again
        data = world.producer.entities[24].ds_data(frame + 1)
        assert data is not None and company.party_instances()[2][2]["var_values"][C.T_TIER] == AssetRef(227)
        assert world.producer.entities[24].ds_data(frame + 2) is None
        world.producer.entities[24].ds_lost()            # a lost message: all of it again
        assert world.producer.entities[24].ds_data(frame + 3) is not None
    with switches(**{C.SWITCH: "manager", C.SWITCH + "_LATER": "0", C.SWITCH + "_TIER": "0", C.SWITCH + "_BITS": "7ff",
                     C.SWITCH + "_TIER_BITS": "7"}):
        world, company = world_with()
        instances = company.party_instances()
        assert [s for _, s, _ in instances] == [C.PARTY, C.MANAGER]
        assert instances[1][2]["branch_value"] == 0x7ff & ~(1 << 2 | 1 << 6)     # the two bits that crash are never sent
        assert C._hex(C.SWITCH + "_TIER_BITS", 5, 3, C.TIER_NEVER) == 5


def test_the_choice_and_the_title():
    with switches(**{C.SWITCH: "manager", C.SWITCH + "_LATER": "0", C.SWITCH + "_CHOICE": "state",
                     "ALTA_WINDOWS": "challenges_party"}):
        world, company = world_with()
        run(world, 5, C.NAME_AFTER + 3)
        record = window_of()[0]["var_values"][C.PANEL_STATE]
        assert (record.type_id, record.members, record.values) == (182, 5, {C.I_BY_SET: True})
    with switches(**{C.SWITCH: "manager", C.SWITCH + "_LATER": "0", C.SWITCH + "_CHOICE": "chosen",
                     "ALTA_WINDOWS": "challenges_party"}):
        world, company = world_with(tier=2)
        run(world, 5, C.NAME_AFTER + 3)
        window, p = window_of()
        record = window["var_values"][C.PANEL_STATE]
        assert record.values[C.I_GROUP] == AssetRef(2526) and record.values[C.I_BY_SET] is True
        box = record.values[C.I_PER_GROUP].values[2526]
        assert isinstance(box, AnyValue) and (box.value.type_id, box.value.members) == (183, 4)
        assert box.value.values == {C.G_SET: AssetRef(2653)}                 # tier 2: its own set
        assert script_state.fitting_values(window, C.PANEL).keys() == window["var_values"].keys()
        producer.encode_ds_payload([(9, C.PANEL, window)], producer.DS_SYNC_SIMULATED)
        # bit for bit the record the personal window's step `chosen` writes, with this group and set
        from ds.world.inventory import StructOf
        theirs = StructOf(*L.STATE_TYPE, {L.I_BY_SET: True, L.I_GROUP: AssetRef(2526), L.I_PER_GROUP: L.AssetMap({
            2526: AnyValue(StructOf(*L.PER_GROUP_TYPE, {L.G_SET: AssetRef(2653)}))})})
        assert _plain_bits(_written(record)) == _plain_bits(_written(theirs))
        os.environ[C.SWITCH + "_SELECT"] = "tier4"
        assert C.choice_record(1).values[C.I_PER_GROUP].values[2526].value.values[C.G_SET] == AssetRef(3182)
        os.environ[C.SWITCH + "_SELECT"] = "summary"
        inner = C.choice_record(1).values[C.I_PER_GROUP].values[2526].value.values
        assert inner[C.G_SET] == AssetRef(2637) and inner[C.G_SUMMARY].values == {C.SUM_SELECTED: True}
        assert C.selected(9)[0] == C.SET_NAMES[3] and C.selected(0)[0] == C.SET_NAMES[0]
    with switches(**{C.SWITCH: "manager", C.SWITCH + "_LATER": "0", C.SWITCH + "_TITLE": "plain", "ALTA_WINDOWS": "challenges_party"}):
        world, company = world_with()
        assert sorted(producer.ANNOUNCED.values()) == ["Test Rider's Company", "Test Rider's Company Progress"]
        assert all(C.TEXT_FIRST <= n <= C.TEXT_LAST for n in producer.ANNOUNCED)
        run(world, 5, C.NAME_AFTER + 3)
        window, p = window_of()
        title = window["var_values"][C.PANEL_TITLE]
        assert producer.ANNOUNCED[title.number] == "Test Rider's Company Progress"
        producer.encode_ds_payload([(9, C.PANEL, window)], producer.DS_SYNC_SIMULATED)
    with switches(**{C.SWITCH: "manager", C.SWITCH + "_LATER": "0", C.SWITCH + "_TITLE": "game", "ALTA_WINDOWS": "challenges_party"}):
        world, company = world_with()
        run(world, 5, C.NAME_AFTER + 3)
        title = window_of()[0]["var_values"][C.PANEL_TITLE]
        words = sim.ADIC_RECORDS
        named = [words[n] if n < len(words) else producer.ANNOUNCED[n] for n in (title.file_number, title.key_number)]
        assert named == [C.TITLE_FILE, C.TITLE_KEY]
        assert company.title_words()[0] == 3             # "GameUI" is a word of the dictionary
        print("   the game's title text: the table is word 3, the key is",
              "a word too" if company.title_words()[1] is not None else f"announced as {title.key_number}")


def test_a_click_on_a_tab():
    """The shot as input_decode gave it until 24 December 2026: the group is read, the map is left as bits, with the assets'
    names in them. And as it gives it since: the map read, no bits. With both, the map counts."""
    def shot(*sets, group=2526):
        bits = lambda n: "".join(str(sim.ADIC_RECORDS[n] >> i & 1) for i in range(64))        # noqa: E731
        unread = "0110" + bits(group) + "1111" + "01" * 63 + "".join(bits(n) + "1111" for n in sets) + "00111"
        return {"Parameters": [{"Name": L.STATE_NAME, "Value": {"SelectedGroup": sim.ADIC_RECORDS[group]}}], "Unread": unread}
    told = []
    with switches(**{C.SWITCH: "sets", C.SWITCH + "_LATER": "0", "ALTA_WINDOWS": "challenges_party"}):
        world, company = world_with(lambda: told.append(1), tier=2)
        run(world, 5, C.NAME_AFTER + 3)
        told.clear()
        assert C.picked_set(shot(2637, 2653)["Unread"]) == C.SET_NAMES[0] and C.picked_set("0101") == "" == C.picked_set(None)
        assert C.feed(shot(2637, 2653)) and told == [1] and company.picked == C.SET_NAMES[0]
        assert window_of()[0]["var_values"][C.PANEL_STATE].values[C.I_PER_GROUP].values[2526].value.values == {C.G_SET: AssetRef(2637)}
        assert not C.feed(shot(2637, 2653)) and told == [1]                  # the same once more: nothing goes out
        group, tier2 = sim.ADIC_RECORDS[2526], sim.ADIC_RECORDS[2653]        # the map read whole (since 24 December): no bits
        read = {"Parameters": [{"Name": L.STATE_NAME, "Value": {"SelectedGroup": group, "PerGroup": {
            group: {"Name": "STU_ChallengeManagerInterfaceState_PerGroup", "Value": {"SelectedSet": tier2}}}}}]}
        assert C.feed(read) and told == [1, 1] and company.picked == C.SET_NAMES[1] and not C.feed(read)
        assert C.feed(shot(2637, 2653)) and company.picked == C.SET_NAMES[0] and told == [1, 1, 1]      # the older way still
        both = shot(2637, 2653)                              # half read, with the map's entry AND bits that name tier 1:
        both["Parameters"][0]["Value"]["PerGroup"] = read["Parameters"][0]["Value"]["PerGroup"]         # the map counts
        assert C.feed(both) and company.picked == C.SET_NAMES[1] and told == [1, 1, 1, 1]
        assert not C.feed(shot(2653, group=L.GROUP["personal"])) and not C.feed({}) and not C.feed({"Parameters": 5})
    with switches():
        assert not C.feed(shot(2637))


def test_the_locks():
    from ds.world import party_frame
    with switches(**{C.SWITCH: "manager", C.SWITCH + "_LATER": "0", C.SWITCH + "_LOCKS": "body", "ALTA_WINDOWS": "challenges_party"}):
        world, company = world_with(tier=2)
        parts = company.party_instances()
        assert [s for _, s, _ in parts] == [C.PARTY, C.MANAGER, C.TIER, C.GIVES_PARTY] and parts[3][2]["branch_value"] == 3
        body = [(5, 279, {}), *party_frame.Frame(12700).parts(PLAYER)]
        assert C.with_parts(body, PLAYER) is body            # the game does not have the party yet
        run(world, 5, C.NAME_AFTER + 3)
        made = C.with_parts(body, PLAYER)
        assert [row[0] for row in made] == [5, 1910, 1911, C.ON_BODY] and made[3][1] == C.GIVES_BODY
        state = made[1][2]
        assert state["var_values"][C.MEMBER_PARTY] == EntityRef(24) and state["branch_value"] == 1 << 36
        assert C.MEMBER_PARTY not in body[1][2]["var_values"] and script_state.fitting_values(state, 1366).keys() == state["var_values"].keys()
        producer.encode_ds_payload(made[1:], producer.DS_SYNC_SIMULATED)
        assert C.with_parts([(5, 279, {})], PLAYER) == [(5, 279, {})]        # ALTA_PARTY_FRAME is off
    with switches(**{C.SWITCH: "manager", C.SWITCH + "_LATER": "0", C.SWITCH + "_LOCKS": "party"}):
        world, company = world_with()
        run(world, 5, C.NAME_AFTER + 3)
        assert company.party_instances()[3][1] == C.GIVES_PARTY and C.with_parts(body, PLAYER) is body
    with switches(**{C.SWITCH: "manager", C.SWITCH + "_LATER": "0"}):
        world, company = world_with()
        assert len(company.party_instances()) == 3 and C.locks() == 0 and C.with_parts(body, PLAYER) is body


def test_step_sets():
    with switches(**{C.SWITCH: "sets", C.SWITCH + "_LATER": "0"}):
        world, company = world_with()
        prod = world.producer
        assert sorted(prod.entities) == [24, 25, 26, 27, 28] and list(company.wrappers) == list(C.SET_NAMES)
        assert not company.rows_wanted and not company.there()
        first = company.wrappers[C.SET_NAMES[0]]
        instances = first.instances()
        assert len(instances) == 1 and instances[0][1] == L.WRAPPER and instances[0][2]["var_values"][L.SET] == AssetRef(2637)
        assert len(first.keys) == 10                     # the owner's picture: TIER 1 ... 0/10
        frame = run(world, 5, C.NAME_AFTER + 3)
        assert set(C.ENTITY_IDS) <= set(prod._shown)
        assert company.there() == {2637: 25, 2653: 26, 3126: 27, 3182: 28}
        run(world, frame, 2)                             # the party said so in the message after
        manager = company.party_instances()[1][2]
        named = manager["var_values"][C.M_WRAPPERS].values
        assert sorted(named) == [2637, 2653, 3126, 3182] and named[2637].kind == L.BOX_ENTITY and named[2637].value == EntityRef(25)
        assert script_state.fitting_values(manager, C.MANAGER).keys() == manager["var_values"].keys()
        assert company.told[2] == tuple(sorted(company.there().items()))
    with switches(**{C.SWITCH: "sets", C.SWITCH + "_LATER": "0", C.SWITCH + "_SETS": "1"}):
        world, company = world_with()
        assert sorted(world.producer.entities) == [24, 25] and list(company.wrappers) == [C.SET_NAMES[0]]
    with switches(**{C.SWITCH: "sets", C.SWITCH + "_LATER": "0", L.SWITCH: "wrappers", L.SWITCH + "_LATER": "0"}):
        world = Simulation()                             # with the personal sets: 16 things, no number twice
        world.player = type("P", (), {"position": (0.0, 0.0, 0.0), "entity_id": PLAYER})()
        lists = L.joined(world, PLAYER)
        company = C.joined(world=world, body=PLAYER, tiers=Tier(), player=WHO)
        assert len(lists.wrappers) == 11 and len(company.wrappers) == 4 and len(world.producer.entities) == 16
        run(world, 5, C.NAME_AFTER + 4)
        assert len(company.there()) == 4 and len(lists.there()) == 11
        assert not set(company.there()) & set(lists.there())


def test_step_status():
    with switches(**{C.SWITCH: "status", C.SWITCH + "_LATER": "0", "ALTA_CHALLENGES": "1"}):
        world = Simulation()
        world.player = type("P", (), {"position": (0.0, 0.0, 0.0), "entity_id": PLAYER})()
        try:
            challenges.current = challenges.from_env(world) if hasattr(challenges, "from_env") else None
        except Exception:  # noqa: BLE001 - the counter needs more than a bare world: then every count is 0
            challenges.current = None
        company = C.joined(world=world, body=PLAYER, tiers=Tier(), player=WHO)
        assert company.level == 4 and company.rows_wanted and len(company.wrappers) == 4
        first = company.wrappers[C.SET_NAMES[0]]
        instances = first.instances()
        assert len(instances) == 11 and all(number == L.COPY_NUMBER for _, number, _ in instances[1:])
        record = instances[1][2]["var_values"][L.COPY_STATUS]
        assert (record.type_id, record.members) == L.STATUS_TYPE and record.values[L.S_ASSET] == AssetRef(first.rows[0]["netid"])
        sizes = {name: w.data().num_bits for name, w in company.wrappers.items()}
        assert max(sizes.values()) <= L.most(), sizes
        frame = run(world, 5, C.NAME_AFTER + 4)
        assert set(C.ENTITY_IDS) <= set(world.producer._shown) and len(company.there()) == 4
        print("   bits of the four sets with rows:", ", ".join(str(sizes[n]) for n in C.SET_NAMES))
        names = [sim.ADIC_RECORDS[row["name"][1]] for row in first.rows]
        print("   tier 1:", ", ".join(n.split(".")[0] for n in names[:4]), "...")
    with switches(**{C.SWITCH: "1", C.SWITCH + "_LATER": "0", "ALTA_WINDOWS": "challenges_party"}):
        world, company = world_with()
        run(world, 5, C.NAME_AFTER + 4)
        values = window_of()[0]["var_values"]            # `1` = status and the server's choice
        assert values[C.PANEL_MANAGER] == EntityRef(24) and values[C.PANEL_STATE].values[C.I_GROUP] == AssetRef(2526)


def test_a_layout_that_does_not_fit_sends_nothing():
    with switches(**{C.SWITCH: "status", C.SWITCH + "_LATER": "0"}):
        C._fits.update({1: "", 2: "", 3: "the test says no", 4: "the test says no"})
        world, company = world_with()
        assert company.level == 2 and sorted(world.producer.entities) == [24]
        C._fits.clear()
        C._fits.update({n: "the test says no" for n in (1, 2, 3, 4)})
        world, company = world_with()
        assert company.level == 0 and not world.producer.entities
        made = {"var_members": C.PANEL_MEMBERS, "var_values": {C.PANEL_ENUM: AssetRef(C.PARTY_WINDOW)}}
        assert C.live_state(C.PANEL, made, shape(C.PANEL), PLAYER) is made
        C._fits.clear()


if __name__ == "__main__":
    import logging
    logging.disable(logging.WARNING)
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, test in tests:
        test()
        print("ok", name)
    print(f"all {len(tests)} company tests passed")
