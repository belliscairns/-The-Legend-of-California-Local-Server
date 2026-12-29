"""The game's own challenge lists (ds/world/challenge_list.py, ALTA_CHALLENGE_LIST). Offline: nothing here was seen in the game.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_challenge_list.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import challenge_list as L, challenges, events, panels, producer, script_state, sim  # noqa: E402
from ds.world.inventory import TAG_VRNT, AssetRef, EntityRef  # noqa: E402
from ds.world.sim import Simulation  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(HERE, "..", "..", "emulator_out", "swarm4", "game-side", "reader", "index.tsv")
NAMES = [L.SWITCH] + [L.SWITCH + tail for tail in ("_GROUPS", "_SETS", "_LATER", "_BITS", "_WRAPPER_BITS", "_COPY_BITS", "_MOST",
                                                    "_SELECT")] + [
    "ALTA_CHALLENGES", "ALTA_WINDOWS"]
PLAYER = 3
BODY = "12,225,279,34,9,0,365,650,703"


class switches:
    """The settings of this file for one test, and as they were afterwards."""

    def __init__(self, **now):
        self.now = now

    def __enter__(self):
        self.before = {k: os.environ.get(k) for k in NAMES}
        self.joined, self.announced, self.listeners = L._now, dict(producer.ANNOUNCED), list(events._listeners)
        self.tracker, self.shown = challenges.current, L._shown_group
        for k in NAMES:
            os.environ.pop(k, None)
        os.environ.update({k: v for k, v in self.now.items()})

    def __exit__(self, *_):
        L._now, challenges.current, L._shown_group = self.joined, self.tracker, self.shown
        producer.ANNOUNCED.clear()
        producer.ANNOUNCED.update(self.announced)
        events._listeners[:] = self.listeners
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def shape(netid, mode=producer.DS_SYNC_SIMULATED):
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return script_state.state_for(sim.ADIC_RECORDS[netid], mode)


def _plain_bits(w):
    r = producer.BitReader(w.to_bytes(), w.num_bits)
    return "".join(str(r.read_bit()) for _ in range(w.num_bits))


def tag(number):
    return "".join(str(number >> i & 1) for i in range(32))


def world_with(changed=None):
    world = Simulation()
    world.player = type("P", (), {"position": (0.0, 0.0, 0.0), "entity_id": PLAYER})()
    return world, L.joined(world, PLAYER, changed)


def test_off_changes_nothing():
    with switches():
        assert L.level() == 0 and L.body_scripts(BODY + ",932") == BODY + ",932"
        made, state = {"x": 1}, shape(L.MANAGER)
        assert L.live_state(L.MANAGER, made, state, PLAYER) is made and L.live_state(L.MANAGER, None, state, PLAYER) is None
        before = dict(producer.ANNOUNCED)
        world = Simulation()
        assert L.joined(world, PLAYER) is None and not world.producer.entities and producer.ANNOUNCED == before
    with switches(**{L.SWITCH: "nonsense"}):
        assert L.level() == 0
    for text, want in (("manager", 1), ("wrappers", 2), ("status", 3), ("1", 3), ("0", 0), ("off", 0)):
        assert L.level(text) == want


def test_the_layouts_are_the_recorded_ones():
    assert L.kinds_fit() == "", L.kinds_fit()
    copy = L._copy_shape()
    assert (copy["var_members"], copy["branch_bits"]) == (1, 5)
    assert shape(L.WRAPPER, producer.DS_SYNC_REMOTE)["branch_bits"] == 8


def test_the_numbers_are_the_games():
    """Every set, group and criteria asset is in the game's dictionary under the number this file sends."""
    if not os.path.exists(INDEX):
        print("   (reader/index.tsv is not here: the set numbers were not compared)")
        return
    rows = {}
    with open(INDEX, encoding="utf-8") as f:
        for line in f:
            cells = line.rstrip("\n").split("\t")
            rows[cells[0]] = (cells[1], cells[-1])
    wanted = dict(L.SETS, STUI_ChallengeSetGroup_PlayerChallenges=1066, STUI_ChallengeSetGroup_PlayerAchivements=1836,
                  STUI_ChallengeSetGroup_Ranch=2526, STUI_ChallengeManager_PanelInterfaceType_Personal=1898)
    for name, number in wanted.items():
        assert rows[name][0] == str(number), (name, rows[name])
        assert sim.name_to_netid(f"{rows[name][1]}.{name}") == number, name
    assert sim.ADIC_RECORDS[L.WRAPPER] == producer.ds_asset_id(L.WRAPPER_RECIPE + ":RootScript_Compiled")
    assert sim.ADIC_RECORDS[L.COPY_NUMBER] == producer.ds_asset_id(L.COPY_SCRIPT)      # the part has a number: no announcing
    assert L.copy_number() == L.COPY_NUMBER == 8


def test_the_table():
    t = L.table()
    names = t.sets_of(["personal", "achievements"])
    assert len(names) == 11 and len(t.sets_of(["company"])) == 4
    assert sum(len(t.sets[n]) for n in names) == 183 and sum(len(t.sets[n]) for n in t.sets_of(["company"])) == 55
    for row in t.rows.values():
        assert row["name"] and all(o["text"] for o in row["objectives"]), "a name is no word of the dictionary"
        assert isinstance(sim.ADIC_RECORDS[row["netid"]], int)
    words = sim.ADIC_RECORDS
    some = t.rows["CRI_Achievement_Bear_1"]
    assert (words[some["name"][0]], words[some["name"][1]]) == ("Content", "Achievement_Bear_1.Name")
    print(f"   {len(t.rows)} challenges; texts with no word in the dictionary (left out): {t.left_out}")


def test_the_forms():
    # a true/false in a map's box: changed (run of 0 noes), 'Vrnt', kind 0 as 111, changed, 'Prim', the bit
    run0 = _plain_bits(_run(0))
    got, left = _plain_bits(_written(L.Box(L.BOX_BOOL, L.Flag(False)))), 0
    assert got == run0 + tag(TAG_VRNT) + "111" + run0 + tag(producer.TAG_PRIM) + "0", got
    got = _plain_bits(_written(L.Box(L.BOX_BOOL, L.Flag(True))))
    assert got.endswith(tag(producer.TAG_PRIM) + "1")
    # the same bits purse.py writes for a kind it sends already (SEEN): only the kind's number differs
    from ds.world import purse
    ours, theirs = _plain_bits(_written(L.Box(28, AssetRef(771)))), _plain_bits(_written(purse._Box(AssetRef(771))))
    assert ours == theirs
    ours = _plain_bits(_written(L.AssetMap({771: L.Box(28, AssetRef(299))})))
    assert ours == _plain_bits(_written(purse.AssetMap({771: AssetRef(299)})))
    # an entity in the box: kind 24 = `10`, sign 0, 8 bits
    got = _plain_bits(_written(L.Box(L.BOX_ENTITY, EntityRef(30))))
    assert got.startswith(run0 + tag(TAG_VRNT) + "10" + "0" + "00011000"), got
    # the copies of a "for each index"
    w = L.copies_list([(2, 0), (3, 1), (4, 16)])
    r = producer.BitReader(w.to_bytes(), w.num_bits)
    seen, at = [], 0
    while r.read_bit():
        at += _int16(r)
        if not r.read_bit():
            index = r.read_bits(4)
        elif not r.read_bit():
            index = r.read_bits(8)
        elif not r.read_bit():
            index = r.read_bits(32)
        else:
            index = 0
        seen.append((at, index))
    assert seen == [(2, 0), (3, 1), (4, 16)] and r._pos == w.num_bits if hasattr(r, "_pos") else seen


def _int16(r):
    if not r.read_bit():
        width = 4
    elif not r.read_bit():
        width = 8
    elif not r.read_bit():
        width = 16
    else:
        return 0
    sign = r.read_bit()
    v = r.read_bits(width)
    return -v if sign else v


def _run(noes):
    w = producer.BitWriter()
    producer._write_run(w, noes)
    return w


def _written(value):
    w = producer.BitWriter()
    value.write_delta(w)
    return w


def hooked(p, netid, state, numbers):
    """What panels.HudPanels.live_state gives once the hook is in (see the note)."""
    return L.live_state(netid, p.live_state(netid, state, PLAYER, numbers, 60), state, PLAYER)


def test_step_manager():
    with switches(**{L.SWITCH: "manager", "ALTA_WINDOWS": "challenges_personal,challenges_party"}):
        p = panels.HudPanels()
        text = L.body_scripts(p.body_scripts(BODY))
        assert text.endswith(f",{L.PANEL},{L.MANAGER}") and L.body_scripts(text) == text
        assert L.body_scripts(BODY) == BODY                  # without the window's script there is nobody to ask
        scripts = [int(s.partition(":")[0]) for s in text.split(",")]
        numbers = {script: 3 + n for n, script in enumerate(scripts)}
        world, lists = world_with()
        assert lists.level == 1 and not world.producer.entities and not producer.ANNOUNCED
        manager = hooked(p, L.MANAGER, shape(L.MANAGER), numbers)
        values = manager["var_values"]
        assert [a.netid for a in values[L.GROUPS].items] == [1066, 1836] and values[L.PANEL_TYPE].netid == 1898
        assert L.WRAPPERS not in values and manager["branch_value"] == 0
        assert script_state.fitting_values(manager, L.MANAGER).keys() == values.keys()
        p.feed_input([35])                                   # L
        p.feed_input([])
        assert p.open == "challenges_personal"
        window = hooked(p, L.PANEL, shape(L.PANEL), numbers)
        assert window["var_values"][L.PANEL_MANAGER] == EntityRef(PLAYER)
        assert script_state.fitting_values(window, L.PANEL).keys() == window["var_values"].keys()
        producer.encode_ds_payload([(numbers[L.MANAGER], L.MANAGER, manager), (numbers[L.PANEL], L.PANEL, window)],
                                   producer.DS_SYNC_SIMULATED)
        p.feed_input([36])                                   # J: the party window asks a party
        p.feed_input([])
        assert p.open == "challenges_party"
        assert L.PANEL_MANAGER not in hooked(p, L.PANEL, shape(L.PANEL), numbers)["var_values"]
    with switches(**{L.SWITCH: "manager", L.SWITCH + "_GROUPS": "company,personal", L.SWITCH + "_BITS": "1b"}):
        manager = L.live_state(L.MANAGER, None, shape(L.MANAGER), PLAYER)
        assert [a.netid for a in manager["var_values"][L.GROUPS].items] == [1066] and manager["branch_value"] == 0x1b
    with switches(**{L.SWITCH: "manager", L.SWITCH + "_BITS": "7ff"}):      # the two bits that crash are never sent
        assert L.live_state(L.MANAGER, None, shape(L.MANAGER), PLAYER)["branch_value"] == 0x7ff & ~(1 << 2 | 1 << 6)


def test_step_wrappers():
    told = []
    with switches(**{L.SWITCH: "wrappers", L.SWITCH + "_LATER": "0"}):
        world, lists = world_with(lambda: told.append(1))
        prod = world.producer
        assert lists.level == 2 and len(lists.wrappers) == 11 and not lists.rows_wanted
        assert not producer.ANNOUNCED
        assert sorted(prod.entities) == sorted(L.ENTITY_IDS[:11])
        manager = L.live_state(L.MANAGER, None, shape(L.MANAGER), PLAYER)
        assert L.WRAPPERS not in manager["var_values"]       # the game does not have the things yet: nobody is named
        first = lists.wrappers["STUI_ChallengeSet_PlayerChallenges_Exploration"]
        instances = first.instances()
        assert len(instances) == 1 and instances[0][1] == L.WRAPPER and "custom_data" not in instances[0][2]
        assert instances[0][2]["branch_value"] == 7 and instances[0][2]["var_values"][L.SET] == AssetRef(1689)
        assert len(instances[0][2]["var_values"][L.COMPLETE].values) == len(first.keys)
        # without rows it is bit for bit what spawns.py writes for the map's arrow (SEEN): one script, no recipe entry
        from ds.world import spawns
        theirs = spawns.encode_ds_data([{"id": 1, "script": L.WRAPPER, "state": instances[0][2]}], producer.DS_SYNC_REMOTE)
        assert _plain_bits(theirs) == _plain_bits(first.data())
        prod.produce_frame_bits(5, max_bits=91_000)
        assert not prod.failures, prod.failures
        assert set(L.ENTITY_IDS[:11]) <= set(prod._shown)
        most = max(prod.build_record(e, 6).num_bits + prod.RECORD_END_BITS for e in prod.entities.values())
        assert most <= L.RECORD_ROOM, most
        for frame in range(6, 6 + L.NAME_AFTER):             # the game has had them for a while: the map may name them
            assert not told and L.WRAPPERS not in L.live_state(L.MANAGER, None, shape(L.MANAGER), PLAYER)["var_values"]
            prod.produce_frame_bits(frame, max_bits=91_000)
        prod.produce_frame_bits(frame + 1, max_bits=91_000)
        assert len(told) == 11, "the body's scripts were not asked to go out again"
        manager = L.live_state(L.MANAGER, None, shape(L.MANAGER), PLAYER)
        named = manager["var_values"][L.WRAPPERS].values
        assert sorted(named) == sorted(L.SETS[n] for n in lists.wrappers)
        assert named[1689].kind == 24 and named[1689].value == EntityRef(first.number)
        assert script_state.fitting_values(manager, L.MANAGER).keys() == manager["var_values"].keys()
        producer.encode_ds_payload([(9, L.MANAGER, manager)], producer.DS_SYNC_SIMULATED)
    with switches(**{L.SWITCH: "wrappers", L.SWITCH + "_LATER": "0", L.SWITCH + "_SETS": "1"}):
        world, lists = world_with()
        assert list(lists.wrappers) == ["STUI_ChallengeSet_PlayerChallenges_Exploration"]
    with switches(**{L.SWITCH: "wrappers", L.SWITCH + "_LATER": "3"}):
        world, lists = world_with()
        assert not lists.wrappers
        for _ in range(80):
            world.step(0.05)
        assert len(lists.wrappers) == 11


def test_step_status_and_live_counts():
    with switches(**{L.SWITCH: "status", L.SWITCH + "_LATER": "0", "ALTA_CHALLENGES": "1"}):
        tracker = challenges.from_env(say=lambda text: None)
        assert tracker is not None
        world, lists = world_with()
        prod = world.producer
        assert lists.rows_wanted and not producer.ANNOUNCED          # nothing is announced in any step
        assert any(f == lists.heard for f, _ in events._listeners)
        sizes = {}
        for name, w in lists.wrappers.items():
            instances = w.instances()
            assert len(instances) == 1 + len(w.keys) and instances[0][2]["nodes"] == 15
            assert set(instances[0][2]["custom_data"]) == {L.EACH_CHALLENGE}
            for number, script, state in instances[1:]:
                assert script == L.COPY_NUMBER and state["parent"] == 1 and state["branch_value"] == 0x19
                assert script_state.fitting_values(state, script).keys() == {L.COPY_STATUS}
            sizes[name] = w.data().num_bits
            assert sizes[name] <= L.most() or w.texts == 0, (name, sizes[name])
            assert sizes[name] < 7616 * 12 - 8000, "a set that no message has room for"
        print("   bits of script data per set: " + ", ".join(f"{n.rsplit('_', 1)[-1]} {b}" for n, b in sizes.items()))
        print("   texts kept (2 all, 1 no descriptions, 0 names only): " + ", ".join(
            f"{n.rsplit('_', 1)[-1]} {w.texts}" for n, w in lists.wrappers.items()))
        frame = 5
        for _ in range(40):                                  # the sets go out one after the other, as room allows
            frame += 1
            prod.produce_frame_bits(frame, max_bits=91_000)
            if set(w.number for w in lists.wrappers.values()) <= set(prod._shown) and not prod.failures:
                break
        assert set(w.number for w in lists.wrappers.values()) <= set(prod._shown), "a set never fitted in a message"
        print(f"   all {len(lists.wrappers)} sets were in the messages after {frame - 5} of them")
        achievements = lists.wrappers["STUI_ChallengeSet_PlayerAchievements_All"]
        entity = prod.entities[achievements.number]
        assert entity.ds_data(frame + 1) is None             # told once
        # the server counts: a bear is killed -> the achievement's row changes -> the game is told again
        bear = tracker.challenges["CRI_Achievement_Bear_1"]
        before = achievements.now()
        tracker.counts[bear.objectives[0].key] = 1
        tracker._look(quiet=True)
        events.tell("kill", who="bear", kind="animal")       # what challenges.py hears; this module hears it too
        assert achievements.now() != before
        again = entity.ds_data(frame + 2)
        assert again is not None and entity.ds_data(frame + 3) is None
        at = achievements.keys.index("CRI_Achievement_Bear_1")
        done, parts = achievements.told[at]
        assert done and parts == ((1.0, 1.0, True),)
        record = achievements.instances()[1 + at][2]["var_values"][L.COPY_STATUS]
        assert record.values[L.S_COMPLETE] is True and record.values[L.S_ASSET].netid == lists.table.rows[bear.key]["netid"]
        assert record.values[L.S_WHEN] is not None
        objective = record.values[L.S_OBJECTIVES].items[0]
        assert (objective.values[L.O_HAVE], objective.values[L.O_NEED], objective.values[L.O_COMPLETE]) == (1.0, 1.0, True)
        complete = achievements.instances()[0][2]["var_values"][L.COMPLETE].values
        assert complete[record.values[L.S_ASSET].netid].value.value is True
        # a count that is not counted by an event is found too, a little later
        other = tracker.challenges[achievements.keys[0 if at else 1]]
        tracker.counts[other.objectives[0].key] = 0.5 if (other.objectives[0].target or 1) > 1 else 0
        assert entity.ds_data(frame + 4) is None
        tracker.done.add(other.key)
        assert entity.ds_data(frame + 4 + L.LOOK_EVERY) is not None
        # lost on the way: all of it again
        entity.ds_lost()
        assert entity.ds_data(frame + 5 + L.LOOK_EVERY) is not None
    with switches(**{L.SWITCH: "status", L.SWITCH + "_LATER": "0"}):       # without challenges.py: every count is 0
        world, lists = world_with()
        w = lists.wrappers["STUI_ChallengeSet_PlayerAchievements_All"]
        assert all(not done and all(have == 0 for have, _, _ in parts) for done, parts in w.now())
        assert w.data().num_bits > 0


def test_a_second_join():
    with switches(**{L.SWITCH: "status", L.SWITCH + "_LATER": "0"}):
        world, first = world_with()
        heard = first.heard
        world2, second = world_with()
        assert second is not first and not any(f == heard for f, _ in events._listeners)
        assert len(second.wrappers) == 11 and not first.here() or first.world is not world2


# ---- steps 4 to 6: the window's own record InterfaceState (the repair of 23 December 2026) -----------------------------
def window_of(p=None, **more):
    """The state of script 932 for the open personal window, as the hooked panels give it."""
    p = p or panels.HudPanels()
    text = L.body_scripts(p.body_scripts(BODY))
    numbers = {int(s.partition(":")[0]): 3 + n for n, s in enumerate(text.split(","))}
    if p.open != "challenges_personal":
        p.feed_input([35])
        p.feed_input([])
    assert p.open == "challenges_personal"
    window = hooked(p, L.PANEL, shape(L.PANEL), numbers)
    assert script_state.fitting_values(window, L.PANEL).keys() == window["var_values"].keys()
    producer.encode_ds_payload([(numbers[L.PANEL], L.PANEL, window)], producer.DS_SYNC_SIMULATED)      # it can be written
    return window, numbers, p


def test_the_new_steps_hold_status():
    for text, want in (("state", 1), ("chosen", 2), ("follow", 3)):
        assert L.level(text) == 3 and L.choice(text) == want
    for text in ("manager", "wrappers", "status", "1", "", "0", "nonsense"):
        assert L.choice(text) == 0
    assert L.kinds_fit(4) == ""                              # member 0 of 932 is a record, as the copy's record is
    # the old steps send what they sent: no member 0, and the very same dictionary when the others gave the manager
    for old in ("manager", "wrappers", "status", "1"):
        with switches(**{L.SWITCH: old, "ALTA_WINDOWS": "challenges_personal"}):
            window, _, _ = window_of()
            assert L.PANEL_STATE not in window["var_values"] and L.interface_state() is None
            assert not L.feed({"ClientOnlyExitInputs": [{"Data": {"Name": L.STATE_NAME, "Value": {"SelectedGroup": 5}}}]})
            made = dict(shape(L.PANEL), var_values={L.PANEL_ENUM: AssetRef(L.PERSONAL_WINDOW), L.PANEL_MANAGER: EntityRef(9)})
            assert L.live_state(L.PANEL, made, shape(L.PANEL), PLAYER) is made


def test_step_state():
    with switches(**{L.SWITCH: "state", "ALTA_WINDOWS": "challenges_personal,challenges_party"}):
        window, numbers, p = window_of()
        record = window["var_values"][L.PANEL_STATE]
        assert (record.type_id, record.members, record.values) == (182, 5, {L.I_BY_SET: True})
        assert window["var_values"][L.PANEL_MANAGER] == EntityRef(PLAYER)
        # the form is the one of a record that is SEEN (the item stack 497 with one true/false): only the number differs
        from ds.world.inventory import StructOf
        ours, seen = _plain_bits(_written(record)), _plain_bits(_written(StructOf(497, 9, {4: True})))
        mine, theirs = producer.BitWriter(), producer.BitWriter()
        producer._write_type_ref(mine, 182, 1)
        producer._write_type_ref(theirs, 497, 1)
        assert ours.replace(_plain_bits(mine), "T", 1)[:40] == seen.replace(_plain_bits(theirs), "T", 1)[:40]
        p.feed_input([36])                                   # J: the party window gets neither a manager nor a record
        p.feed_input([])
        other = hooked(p, L.PANEL, shape(L.PANEL), numbers)["var_values"]
        assert L.PANEL_STATE not in other and L.PANEL_MANAGER not in other
        # the game's choice is logged and not answered in this step
        assert not L.feed(M_shot(L._asset64(1836)))


def test_step_chosen():
    from ds.world.inventory import AnyValue, StructOf
    with switches(**{L.SWITCH: "chosen", "ALTA_WINDOWS": "challenges_personal"}):
        t = L.table()
        record = window_of()[0]["var_values"][L.PANEL_STATE]
        assert record.values[L.I_GROUP] == AssetRef(1066) and record.values[L.I_BY_SET] is True
        boxes = record.values[L.I_PER_GROUP].values
        assert sorted(boxes) == [1066, 1836] and all(isinstance(b, AnyValue) for b in boxes.values())
        for group, netid in (("personal", 1066), ("achievements", 1836)):
            inner = boxes[netid].value
            assert (inner.type_id, inner.members) == (183, 4)
            assert inner.values == {L.G_SET: AssetRef(L.SETS[t.sets_of([group])[0]])}
        assert boxes[1066].value.values[L.G_SET].netid == 1689               # Exploration: the game's own first set
        # the map is the purse's map (asset keys, SEEN) with the inventory's box of a record (SEEN) as its values
        got = _plain_bits(_written(L.AssetMap({1066: boxes[1066]})))
        key = _plain_bits(_written(L.AssetMap({1066: L.Box(28, AssetRef(299))})))
        box = _plain_bits(_written(boxes[1066]))
        at = got.index(box)                                  # the record's box stands in the map where the purse's value stands
        start = _plain_bits(_run(0)) + tag(TAG_VRNT)
        assert got[:at] == key[:at] and at > 40 and key[at:].startswith(start) and box.startswith(start)
        assert box == _plain_bits(_written(AnyValue(StructOf(183, 4, {1: AssetRef(1689)}))))
    with switches(**{L.SWITCH: "chosen", "ALTA_WINDOWS": "challenges_personal", L.SWITCH + "_SELECT": "weapons"}):
        record = window_of()[0]["var_values"][L.PANEL_STATE]
        assert record.values[L.I_GROUP] == AssetRef(1066)
        assert record.values[L.I_PER_GROUP].values[1066].value.values[L.G_SET] == AssetRef(1779)
    with switches(**{L.SWITCH: "chosen", "ALTA_WINDOWS": "challenges_personal", L.SWITCH + "_SELECT": "achievements"}):
        record = window_of()[0]["var_values"][L.PANEL_STATE]
        assert record.values[L.I_GROUP] == AssetRef(1836)
        assert record.values[L.I_PER_GROUP].values[1836].value.values[L.G_SET] == AssetRef(1765)
    with switches(**{L.SWITCH: "chosen", "ALTA_WINDOWS": "challenges_personal", L.SWITCH + "_SELECT": "summary"}):
        record = window_of()[0]["var_values"][L.PANEL_STATE]
        inner = record.values[L.I_PER_GROUP].values[1066].value.values
        assert (inner[L.G_SUMMARY].type_id, inner[L.G_SUMMARY].values) == (185, {L.SUM_SELECTED: True})
        assert L.G_SUMMARY not in record.values[L.I_PER_GROUP].values[1836].value.values
    with switches(**{L.SWITCH: "chosen", "ALTA_WINDOWS": "challenges_personal", L.SWITCH + "_SELECT": "banana"}):
        assert window_of()[0]["var_values"][L.PANEL_STATE].values[L.I_GROUP] == AssetRef(1066)
    # `all` is the achievements' set (..._PlayerAchievements_All), not the first set because "PlayerChallenges" holds "all"
    with switches(**{L.SWITCH: "chosen", "ALTA_WINDOWS": "challenges_personal", L.SWITCH + "_SELECT": "all"}):
        record = window_of()[0]["var_values"][L.PANEL_STATE]
        assert record.values[L.I_GROUP] == AssetRef(1836)
        assert record.values[L.I_PER_GROUP].values[1066].value.values[L.G_SET] == AssetRef(1689)


class Changes:
    """Writes a value the way the game does: "changed?" answers as run-length codes (input_decode._Q reads them). A copy
    of the writer in tests/test_clicks.py (the forms of the recorded right click): importing that file clears every ALTA_
    setting."""
    RUNS = {1: "01", 3: "001", 2: "0001", 5: "00001", 4: "000001"}       # so many times unchanged, then changed

    def __init__(self):
        self.w, self.unchanged = producer.BitWriter(), 0
        self.raw("0")                                        # not tagged

    def raw(self, bits):
        for b in bits:
            self.w.write_bit(int(b))

    def same(self, times=1):
        self.unchanged += times

    def changed(self):
        self.raw(self.RUNS[self.unchanged] if self.unchanged else "1")
        self.unchanged = 0

    def number(self, value, wide=32):
        self.changed()
        self.raw("1100")                                     # the longest form of a difference, plus
        self.w.write_bits(value, wide)


def M_shot(group, changed_map=False, number=4, frame=900, source=(PLAYER, 17, 6)):
    """The game's "Exit to Server" of the window as input_decode reads it from the game's bits (written here with the test
    writer above). `changed_map`: PerGroup is changed and what follows is no map the game writes (since 24 December 2026
    input_decode reads a real one, tests/test_input_decode.py): then the one-shot is what the tracker gives for a message
    read in part."""
    from ds.world import input_decode, window_actions

    def typed(c, name, members):
        key = int(window_actions.type_key(name), 16)
        c.changed(), c.changed(), c.changed()
        c.raw("001" "1110" "1")
        c.w.write_bits((1 << 64) - key, 64)
        for kind, value in members:
            if not value:
                c.same()
            elif kind == "asset":
                c.changed(), c.changed(), c.w.write_bits(value & 0xffffffff, 32), c.w.write_bits(value >> 32, 32)
            elif kind == "bool":
                c.changed(), c.raw("1")
            elif kind == "map":
                c.changed(), c.raw("1011001110001111")           # no map: read as an entry in a box of kind 7, refused
            else:
                typed(c, kind, value)
    c = Changes()
    c.changed(), c.changed(), c.number(number), c.changed(), c.number(frame)
    c.same()                                                 # no UserWidgetInputs
    c.changed(), c.changed(), c.raw("00"), c.w.write_bits(1, 4), c.same()
    c.changed(), c.changed(), c.changed()
    c.number(source[0]), c.number(source[1]), c.number(source[2], 16)
    typed(c, "_+DR_Player_ChallengesPanel+RootScript_Proxy0+OutLink0",
          [(L.STATE_NAME, [("asset", group), ("map", changed_map), ("list", 0), ("text", 0), ("bool", True)])])
    c.same()
    c.changed()
    r = producer.BitReader(c.w.to_bytes(), c.w.num_bits)
    try:
        shot = input_decode._Reader(r).value(input_decode.ONE_SHOT, input_decode._default(input_decode.ONE_SHOT))
        assert not changed_map and r.bits_left == 0
        return shot
    except input_decode._READ_ERRORS as e:
        assert changed_map and isinstance(e.partial, dict)
        return dict(e.partial, Unread="0101")


def test_step_follow():
    told = []
    with switches(**{L.SWITCH: "follow", "ALTA_WINDOWS": "challenges_personal", L.SWITCH + "_LATER": "0"}):
        world, lists = world_with(lambda: told.append(1))
        window, numbers, p = window_of()
        assert window["var_values"][L.PANEL_STATE].values[L.I_GROUP] == AssetRef(1066)
        whole = M_shot(L._asset64(1836))
        assert whole["ClientOnlyExitInputs"][0]["Data"]["Value"]["InterfaceState"]["Value"]["GroupByChallengeSet"] == 1
        assert not L.feed(M_shot(L._asset64(1066))) and not told             # its own first choice: nothing new
        assert L.feed(whole) and told == [1]                                 # the tab "Achievements"
        record = window_of(p)[0]["var_values"][L.PANEL_STATE]
        assert record.values[L.I_GROUP] == AssetRef(1836) and sorted(record.values[L.I_PER_GROUP].values) == [1066, 1836]
        assert not L.feed(whole) and told == [1]                             # the same again
        half = M_shot(L._asset64(1066), changed_map=True)                    # read in part: the group is still there
        assert half.get("Unread") and L.feed(half) and told == [1, 1]
        assert window_of(p)[0]["var_values"][L.PANEL_STATE].values[L.I_GROUP] == AssetRef(1066)
        for junk in ({}, {"ClientOnlyExitInputs": None}, {"ClientOnlyExitInputs": [{"Data": {"Name": L.STATE_NAME, "Value": {}}}]},
                     M_shot(12345), M_shot(L._asset64(2526))):               # a group that is not shown is not followed
            assert not L.feed(junk)
        assert told == [1, 1]
        world_with()                                                         # a new join begins with the first choice
        assert window_of()[0]["var_values"][L.PANEL_STATE].values[L.I_GROUP] == AssetRef(1066)


if __name__ == "__main__":
    import logging
    logging.disable(logging.WARNING)
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, test in tests:
        test()
        print("ok", name)
    print(f"all {len(tests)} challenge list tests passed")
