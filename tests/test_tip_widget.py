"""The game's own tutorial box (ds/world/tip_widget.py, ALTA_TIP_WIDGET): what goes on the body at each step, read back with a
reader that asks the questions in the game's order. Standalone: `python tests/test_tip_widget.py`. No game, no server, no port."""
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader, BitWriter
from ds.world import producer, script_state, sim, tip_widget as tw, tutorial
from ds.world.inventory import TAG_ARR, TAG_DSAS
from ds.world.producer import TAG_DSTC, TAG_PRIM, TAG_STR

SIM = producer.DS_SYNC_SIMULATED
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
OUT = os.path.join(ROOT, "emulator_out")
NAMES = ("ALTA_TIP_FADE", "ALTA_TIP_AGAIN", tw.SWITCH, tw.AWAY_SWITCH, tw.CONTENT_SWITCH)
BODY, HUD_AT, TIPS_AT = 3, 7, 21                         # the body's entity, and where the two scripts sit on it


def shape(netid):
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return script_state.state_for(sim.ADIC_RECORDS[netid], SIM)


class World:
    """Stands for sim.World: a clock and what is planned."""

    def __init__(self):
        self.clock, self.plans = 0.0, []

    def at(self, when, do):
        self.plans.append((when, do))

    def run(self, seconds):
        end = self.clock + seconds
        while self.plans and min(self.plans, key=lambda p: p[0])[0] <= end:
            plan = min(self.plans, key=lambda p: p[0])
            self.plans.remove(plan)
            self.clock = plan[0]
            plan[1]()
        self.clock = end


class Panels:
    version = 0

    def _changed(self):
        self.version += 1


class Live:
    """Stands for tutorial.Tutorial: what tip_widget reads of it."""

    def __init__(self):
        self.tips = tutorial.data()["tips"]
        self.on, self.stopped, self.away, self.done = True, False, False, []
        self.counts = {tip["key"]: [0] * len(tip["objectives"]) for tip in self.tips}

    def current(self):
        return next((tip for tip in self.tips if tip["key"] not in self.done), None)


class Switched:
    """The switches as given, nothing announced or remembered from another test; all put back afterwards."""

    def __init__(self, text=None, live=None, **more):
        self.text, self.live, self.more = text, live, more

    def __enter__(self):
        self.env = {n: os.environ.get(n) for n in NAMES}
        self.announced, self.nodes = dict(producer.ANNOUNCED), dict(producer.DS_NODES)
        self.before = (tw._now, tutorial._live, set(tw._warned))
        producer.ANNOUNCED.clear()
        tw._now, tutorial._live = None, self.live
        for n in NAMES:
            os.environ.pop(n, None)
        if self.text is not None:
            os.environ[tw.SWITCH] = self.text
        for name, value in self.more.items():
            os.environ[name] = value
        return self

    def __exit__(self, *exc):
        for n, value in self.env.items():
            os.environ.pop(n, None)
            if value is not None:
                os.environ[n] = value
        producer.ANNOUNCED.clear(); producer.ANNOUNCED.update(self.announced)
        producer.DS_NODES.clear(); producer.DS_NODES.update(self.nodes)
        tw._now, tutorial._live = self.before[0], self.before[1]
        tw._warned.clear(); tw._warned.update(self.before[2])


def joined(world=None, panels=None):
    """What ds/server.py does at a join, in its order: the script list, the instances, then the copies last."""
    extra = tw.body_scripts(f"12:c,{tw.HUD}:1000000000000000,34:50", world, panels)
    instances = [(1, 976, shape(976)), (HUD_AT, tw.HUD, shape(tw.HUD))]
    if extra.endswith(f",{tw.TIPS}"):
        instances.append((TIPS_AT, tw.TIPS, shape(tw.TIPS)))
    return extra, tw.with_tip(instances, BODY)


def by_script(instances):
    out = {}
    for number, script, state in instances:
        out.setdefault(script, []).append((number, state))
    return out


# ---- a reader that asks the questions the way the game does (149e91bf0): run codes, tags, values ------------------
class Asked:
    def __init__(self, w: BitWriter):
        self.r, self.end, self.noes = BitReader(w.to_bytes(), w.num_bits), w.num_bits, None

    def ask(self) -> bool:
        if self.noes is None:
            self.noes = producer._read_run(self.r)
        if self.noes:
            self.noes -= 1
            return False
        self.noes = None
        return True

    def must(self, what):
        assert self.ask(), f"expected a yes: {what}"

    def tag(self, tag):
        got = self.r.read_bits(32)
        assert got == tag, f"tag {got:x}, expected {tag:x}"

    def count(self):                                     # 146f1df60
        if not self.r.read_bit():
            width = 4
        elif not self.r.read_bit():
            width = 8
        elif self.r.read_bit():
            return 0
        else:
            width = 32
        sign = self.r.read_bit()
        value = self.r.read_bits(width)
        return -value if sign else value

    def type_ref(self):
        self.tag(TAG_DSTC)
        if self.r.read_bit():
            assert (self.r.read_bit(), self.r.read_bit()) == (1, 1)
            store = 0
        else:
            assert self.r.read_bit() == 0
            store = self.r.read_bit()
        if self.r.read_bit():
            assert (self.r.read_bit(), self.r.read_bit()) == (0, 0)
            return store, self.r.read_bits(16)
        assert self.r.read_bit() == 0
        return store, self.r.read_bits(8)

    def value(self, kind):
        r = self.r
        if kind == "bool":
            self.tag(TAG_PRIM)
            return bool(r.read_bit())
        if kind == "number":
            self.tag(TAG_PRIM)
            assert r.read_bit() == 0                     # 32 raw bits follow
            return struct.unpack("<f", struct.pack("<I", r.read_bits(32)))[0]
        if kind == "string":
            self.tag(TAG_STR)
            assert r.read_bit() == 1
            return producer.read_netid(r)
        if kind == "asset":
            self.must("the asset in it")
            self.tag(TAG_DSAS)
            return producer.read_netid(r)
        if kind == "text":                               # FDSText: FileId, StringKey, IsFormattedString
            return [self.value(k) if self.ask() else None for k in ("string", "string", "bool")]
        if kind == "handle":                             # FDSNodeHandle: NodeId, its Data, then three numbers
            self.must("NodeId"); self.must("its Data")
            out = []
            for k in range(3):
                if not self.ask():
                    out.append(0)
                    continue
                self.tag(TAG_PRIM)
                out.append(self.int16() if k == 2 else producer._read_int_delta(r))
            return out
        if isinstance(kind, tuple) and kind[0] == "list":
            if not self.ask():
                assert not self.ask()
                return []
            self.tag(TAG_ARR)
            n = self.count()
            assert not self.ask(), "an element compared from the far end"
            return [self.value(kind[1]) if self.ask() else None for _ in range(n)]
        if isinstance(kind, tuple) and kind[0] == "record":
            self.must("its Data"); self.must("its type")
            store, number = self.type_ref()
            assert (store, number) == (1, kind[1]), (store, number)
            return {k: self.value(member) for k, member in enumerate(kind[2]) if self.ask()}
        raise AssertionError(kind)

    def int16(self):                                     # 148c96b10
        r = self.r
        if not r.read_bit():
            width = 4
        elif not r.read_bit():
            width = 8
        elif r.read_bit():
            return 0
        else:
            width = 16
        sign = r.read_bit()
        value = r.read_bits(width)
        return -value if sign else value


OBJECTIVE = ("record", tw.OBJECTIVE, (None, "text", "text", "number", "number", "bool", "bool", "asset"))
STATUS = ("record", tw.STATUS, (None, "text", "text", "bool", ("list", OBJECTIVE), "asset", None))
KINDS = {tw.TIPS: (("list", "asset"), ("list", "asset"), "asset", "bool"),
         tw.TIP_NUMBER: (STATUS, "handle", "asset", "bool"),
         tw.OBJECTIVE_NUMBER: (OBJECTIVE, "number")}


def read_variables(script, state):
    """The state's variables as the game would read them: {member: value}. Fails when a bit is left over or missing."""
    w = BitWriter()
    producer.write_variable_scope(w, state["var_type"], state["var_members"],
                                  values=script_state.fitting_values(state, script))
    q = Asked(w)
    assert q.r.read_bit() == 1
    for what in ("the struct", "element 0", "Variables", "its type"):
        q.must(what)
    assert q.type_ref() == (0, state["var_type"])
    out = {m: q.value(kind) for m, kind in enumerate(KINDS[script]) if q.ask()}
    q.must("the end of the members")
    assert q.r._pos == q.end, f"{q.end - q.r._pos} bits left over"
    return out


def read_index_copies(w):
    """As 1472c5b40 reads: [(instance number, index)]."""
    q, out, before = Asked(w), [], 0
    while q.r.read_bit():
        before += q.count()
        out.append((before, producer.read_small(q.r)))
    assert q.r._pos == q.end
    return out


def read_asset_copies(w):
    """As 1472c86f0 reads: [(instance number, the asset's 64 bits)]."""
    q, out, before = Asked(w), [], 0
    while q.r.read_bit():
        before += q.count()
        assert q.r.read_bit() == 1
        for what in ("the struct", "element 0", "Value"):
            q.must(what)
        q.must("the asset"); q.tag(TAG_DSAS)
        raw = q.r.read_bits(32) | q.r.read_bits(32) << 32
        q.must("the end")
        out.append((before, raw))
    assert q.r._pos == q.end
    return out


def bits_of(instances):
    return producer.encode_ds_data(instances, SIM).num_bits


# ---- the tests ---------------------------------------------------------------------------------------------------
def test_off_changes_nothing():
    for text in (None, "", "0", "off", "nonsense"):
        with Switched(text):
            extra, instances = joined(World(), Panels())
            assert extra == f"12:c,{tw.HUD}:1000000000000000,34:50", extra
            assert [row[1] for row in instances] == [976, tw.HUD]
            assert not producer.ANNOUNCED and tw._now is None
            same = [(1, 976, {}), (2, 12, {})]
            assert tw.with_tip(same, BODY) is same and tw.without_tip(same) is same
    print("ok  off: no script, no number, the same list")


def test_the_files_say_what_the_module_says():
    with Switched():
        assert tw.kinds_fit("rows") == "", tw.kinds_fit("rows")
        records, table = sim.ADIC_RECORDS, tutorial.data()
        assert f"{producer.ds_asset_id(tw.EACH_TIP):016x}" == "e3ebab77281d16a0"
        assert f"{producer.ds_asset_id(tw.EACH_OBJECTIVE):016x}" == "1d04ab77281d16a0"
        assert records[tw.TIP_NUMBER] == producer.ds_asset_id(tw.EACH_TIP) and tw.TIP_NUMBER == 1325
        assert records[tw.OBJECTIVE_NUMBER] == producer.ds_asset_id(tw.EACH_OBJECTIVE) and tw.OBJECTIVE_NUMBER == 3208
        assert producer.ds_asset_id(tw._PATH + "RootScript_ReturnToTier1_Compiled") not in records      # the game's alone
        assert records[0] == tw.TEXT_TABLE
        tips = table["tips"]
        assert len(tips) == 11 and sum(len(t["objectives"]) for t in tips) == 27
        for tip in tips:
            assert sim.name_to_netid(f"{tip['asset']}.{tip['asset'].rsplit('/', 1)[1]}") == tip["netid"], tip["key"]
            assert records[records.index(tip["name_key"])] == tip["name_key"]
            assert tw.text_of(tip["name_key"]) is not None
            assert all(tw.text_of(o["text_key"]) is not None for o in tip["objectives"]), tip["key"]
        # the print of the script: how many states and actions, which bit is which condition
        text = open(os.path.join(OUT, "swarm4", "game-side", "reader", "out", "DR_TutorialTips.txt"), encoding="utf-8").read()
        assert f"RootScript   NetId {tw.TIPS}   17 states, 7 actions, 11 branch bits" in text
        assert "RootScript_EachTip   NetId none   13 states, 3 actions" in text
        assert re.search(r"\[0\] Condition State\s+\{bit 0\}", text) and "{bit 3, inside: part RootScript_EachTip}" in text
        assert re.search(r"\[5\] Condition State  if AllTips.Except\(CompletedTips\).Count\(\) > 0  \{bit 4\}", text)
        assert re.search(r"\[7\] Condition State  if AwayFromStarterZone  \{bit 5\}", text)
        # the two record types, from the running game's own list
        path = os.path.join(OUT, "ghidra", "out", "step6", "i1items", "global_types.json")
        types = json.load(open(path, encoding="utf-8"))
        assert [m[0] for m in types[str(tw.STATUS)]["members"]] == [
            "CriteriaGuid", "Name", "Description", "IsComplete", "ObjectiveStatus", "StaticCriteriaAsset", "CompletedUnixSeconds"]
        assert [m[0] for m in types[str(tw.OBJECTIVE)]["members"]] == [
            "ObjectiveGuid", "Text", "Description", "CountComplete", "CountTotal", "IsOptional", "IsComplete", "Trigger"]
        assert types[str(tw.STATUS)]["members"][1][1:3] == [8, "14d394fa0"] and types[str(tw.STATUS)]["members"][2][1] == 48
        # nobody else has the numbers
        note = open(os.path.join(ROOT, "project-status", "05-entity-sync", "ANNOUNCING_NUMBERS.md"), encoding="utf-8").read()
        for line in note.splitlines():                   # the range is this module's: no row of another file names it
            assert not re.search(r"\b126[0-4]\d\b", line) or "tip_widget" in line, line
    print("ok  the dictionary, the layouts, the script's print and the record types say what the module says")


def test_step_away():
    with Switched("away"):
        world, panels = World(), Panels()
        extra, instances = joined(world, panels)
        assert extra.endswith(f",{tw.TIPS}") and not producer.ANNOUNCED
        found = by_script(instances)
        assert set(found) == {976, tw.HUD, tw.TIPS}
        number, state = found[tw.TIPS][0]
        assert number == TIPS_AT and state["branch_value"] == tw.SHOWN_BIT | tw.LEFT_BIT and "custom_data" not in state
        got = read_variables(tw.TIPS, state)
        assert len(got[tw.ALL_TIPS]) == 11 and got[tw.ALL_TIPS][0] == 4569 and got[tw.CURRENT_TIP] == 4569
        assert tw.COMPLETED_TIPS not in got and tw.AWAY not in got
        plain = bits_of([row for row in instances if row[1] != tw.TIPS])
        print(f"ok  away: script {tw.TIPS} with bits {state['branch_value']:x}, {bits_of(instances) - plain} bits more on the body")
    with Switched("away", **{tw.AWAY_SWITCH: "1"}):
        _, instances = joined(World(), Panels())
        state = by_script(instances)[tw.TIPS][0][1]
        assert state["branch_value"] == tw.SHOWN_BIT | tw.LEFT_BIT | tw.AWAY_BIT
        assert read_variables(tw.TIPS, state)[tw.AWAY] is True
    print("ok  away, forced: bit 5 and the variable")


def test_steps_box_to_rows():
    sizes = {}
    for step in ("box", "title", "list", "rows", "1"):
        with Switched(step):
            _, instances = joined(World(), Panels())
            lvl = tw.level()
            named = lvl != "box"                         # from step title on the table's name is announced, nothing else
            assert producer.ANNOUNCED == ({tw.CONTENT_NUMBER: "Content"} if named else {}), producer.ANNOUNCED
            table = tw.CONTENT_NUMBER
            found = by_script(instances)
            numbers = [row[0] for row in instances]
            assert numbers == sorted(numbers) and len(set(numbers)) == len(numbers)
            root = found[tw.TIPS][0][1]
            first, box = found[tw.TIP_NUMBER][0]
            assert first == tw.FIRST_INSTANCE and len(found[tw.TIP_NUMBER]) == 1
            assert root["nodes"] == 24 and list(root["custom_data"]) == [tw.EACH_STATE]
            assert read_asset_copies(root["custom_data"][tw.EACH_STATE]) == [(first, sim.ADIC_RECORDS[4569])]
            assert box["parent"] == TIPS_AT and box["branch_value"] == 0b10011 and box["branch_bits"] == 11
            got = read_variables(tw.TIP_NUMBER, box)
            assert got[tw.TIP_WIDGET] == [BODY, first, tw.TIP_WIDGET_STATE] and got[tw.TIP_ASSET] == 4569
            status = got[tw.TIP_STATUS]
            assert status[tw.S_ASSET] == 4569 and tw.S_COMPLETE not in status
            if lvl == "box":
                assert set(status) == {tw.S_ASSET}
            else:
                assert status[tw.S_NAME] == [table, sim.ADIC_RECORDS.index("TutorialTip_LootBeachDebris.Name"), None]
            if lvl in ("list", "rows"):
                (only,) = status[tw.S_OBJECTIVES]
                assert only[tw.O_TEXT][:2] == [table, sim.ADIC_RECORDS.index("TutorialTip_LootBeachDebris.Objectives.0.OverrideText")]
                assert only[tw.O_TOTAL] == 3.0 and tw.O_HAVE not in only and tw.O_COMPLETE not in only
            else:
                assert tw.S_OBJECTIVES not in status
            if lvl == "rows":
                assert box["nodes"] == 16 and read_index_copies(box["custom_data"][tw.TIP_ROWS_STATE]) == [(first + 1, 0)]
                (number, row), = found[tw.OBJECTIVE_NUMBER]
                assert number == first + 1 and row["parent"] == first and row["branch_value"] == 1
                assert read_variables(tw.OBJECTIVE_NUMBER, row)[tw.OBJECTIVE_RECORD][tw.O_TOTAL] == 3.0
            else:
                assert "custom_data" not in box and tw.OBJECTIVE_NUMBER not in found
            sizes[step] = bits_of(instances) - bits_of([r for r in instances if r[1] in (976, tw.HUD)])
    print("ok  box, title, list, rows: only the table's name is announced, from title on; bits on the body", sizes)


def test_follows_the_tutorial():
    live = Live()
    with Switched("rows", live):
        world, panels = World(), Panels()
        _, instances = joined(world, panels)
        world.run(2.0)
        assert panels.version == 0                       # nothing was counted: nothing goes out again
        live.done.append("TutorialTip_LootBeachDebris")  # tip 2, Craft a Spear: 4 objectives, wood 2 of 5
        live.counts["TutorialTip_Spear"][2] = 2
        world.run(1.0)
        assert panels.version == 1
        instances = tw.with_tip(tw.without_tip(instances), BODY)        # as the server's update does
        found = by_script(instances)
        root = found[tw.TIPS][0][1]
        got = read_variables(tw.TIPS, root)
        assert got[tw.COMPLETED_TIPS] == [4569] and got[tw.CURRENT_TIP] == 4632
        first, box = found[tw.TIP_NUMBER][0]
        assert first == tw.FIRST_INSTANCE + tw.PER_TIP   # another tip: numbers of its own
        assert read_asset_copies(root["custom_data"][tw.EACH_STATE]) == [(first, sim.ADIC_RECORDS[4632])]
        status = read_variables(tw.TIP_NUMBER, box)[tw.TIP_STATUS]
        rows = status[tw.S_OBJECTIVES]
        assert [r.get(tw.O_TOTAL) for r in rows] == [1.0, 1.0, 5.0, 1.0] and rows[2][tw.O_HAVE] == 2.0
        assert [bool(r.get(tw.O_OPTIONAL)) for r in rows] == [False, True, True, True]
        assert read_index_copies(box["custom_data"][tw.TIP_ROWS_STATE]) == [(first + 1 + i, i) for i in range(4)]
        lines = found[tw.OBJECTIVE_NUMBER]
        assert [n for n, _ in lines] == [first + 1 + i for i in range(4)]
        assert [read_variables(tw.OBJECTIVE_NUMBER, s).get(tw.OBJECTIVE_INDEX, 0.0) for _, s in lines] == [0.0, 1.0, 2.0, 3.0]
        size = bits_of(instances) - bits_of([r for r in instances if r[1] in (976, tw.HUD)])
        live.counts["TutorialTip_Spear"][2] = 5          # the same tip: the same numbers, the count moves
        world.run(1.0)
        again = tw.with_tip(tw.without_tip(instances), BODY)
        assert panels.version == 2 and by_script(again)[tw.TIP_NUMBER][0][0] == first
        done = read_variables(tw.TIP_NUMBER, by_script(again)[tw.TIP_NUMBER][0][1])[tw.TIP_STATUS][tw.S_OBJECTIVES][2]
        assert done[tw.O_HAVE] == 5.0 and done[tw.O_COMPLETE] is True
        live.away = True                                 # in a harder area: the tip hides, the game shows its own box
        world.run(1.0)
        away = by_script(tw.with_tip(tw.without_tip(again), BODY))
        assert away[tw.TIPS][0][1]["branch_value"] == tw.SHOWN_BIT | tw.LEFT_BIT | tw.AWAY_BIT
        assert away[tw.TIP_NUMBER][0][1]["branch_value"] & tw.TIP_AWAY
        live.away, live.on = False, False                # /tutorial off: the setting, nothing is shown
        world.run(1.0)
        off = tw.with_tip(tw.without_tip(again), BODY)
        assert set(by_script(off)) == {976, tw.HUD, tw.TIPS}
        state = by_script(off)[tw.TIPS][0][1]
        assert state["branch_value"] == tw.LEFT_BIT and "custom_data" not in state and "nodes" not in state
        live.on, live.done = True, [tip["key"] for tip in live.tips]     # all eleven done
        world.run(1.0)
        end = by_script(tw.with_tip(off, BODY))
        assert set(end) == {976, tw.HUD, tw.TIPS} and end[tw.TIPS][0][1]["branch_value"] == tw.SHOWN_BIT
        assert len(read_variables(tw.TIPS, end[tw.TIPS][0][1])[tw.COMPLETED_TIPS]) == 11
        assert panels.version == 5
    print(f"ok  it follows the tutorial: next tip, counts, away, off, all done; tip 2 with four rows is {size} bits on the body")


def test_made_anew_when_the_loading_is_over():
    tw._now = None
    tw.again()                                           # off: nothing
    with Switched("rows", Live(), ALTA_TIP_AGAIN="1"):
        world, panels = World(), Panels()
        _, instances = joined(world, panels)
        tw.again()
        assert panels.version == 1
        found = by_script(tw.with_tip(tw.without_tip(instances), BODY))
        assert [n for n, _ in found[tw.TIP_NUMBER]] == [tw.FIRST_INSTANCE + tw.PER_TIP]
        assert [n for n, _ in found[tw.OBJECTIVE_NUMBER]] == [tw.FIRST_INSTANCE + tw.PER_TIP + 1]
    print("ok  the box is made anew when the loading is over")


def test_a_completed_tip_is_ticked_then_fades():
    live = Live()
    with Switched("rows", live, ALTA_TIP_FADE="1"):
        world, panels = World(), Panels()
        _, instances = joined(world, panels)
        world.run(2.0)
        tip = live.tips[0]
        live.counts[tip["key"]] = [3]
        live.done.append(tip["key"])
        for fading in (False, True):
            live.closing = lambda fading=fading: (tip, fading)
            world.run(1.0)
            instances = tw.with_tip(tw.without_tip(instances), BODY)
            found = by_script(instances)
            first, box = found[tw.TIP_NUMBER][0]
            got = read_variables(tw.TIP_NUMBER, box)
            assert first == tw.FIRST_INSTANCE and got[tw.TIP_STATUS][tw.S_COMPLETE] is True
            assert got[tw.TIP_STATUS][tw.S_OBJECTIVES][0][tw.O_COMPLETE] is True and bool(got.get(tw.TIP_FADE)) is fading
            root = read_variables(tw.TIPS, found[tw.TIPS][0][1])
            assert root[tw.CURRENT_TIP] == tip["netid"] and tw.COMPLETED_TIPS not in root
        assert panels.version == 2
        live.closing = lambda: None
        world.run(1.0)
        found = by_script(tw.with_tip(tw.without_tip(instances), BODY))
        assert found[tw.TIP_NUMBER][0][0] == tw.FIRST_INSTANCE + tw.PER_TIP and panels.version == 3
    print("ok  a completed tip is ticked, fades, and then the next one comes")


def test_every_tip_can_be_written():
    live = Live()
    with Switched("rows", live):
        world, panels = World(), Panels()
        _, instances = joined(world, panels)
        most = 0
        for k, tip in enumerate(live.tips):
            live.done = [t["key"] for t in live.tips[:k]]
            instances = tw.with_tip(tw.without_tip(instances), BODY)
            found = by_script(instances)
            status = read_variables(tw.TIP_NUMBER, found[tw.TIP_NUMBER][0][1])[tw.TIP_STATUS]
            assert status[tw.S_ASSET] == tip["netid"] and status[tw.S_NAME][2] is None
            assert len(status[tw.S_OBJECTIVES]) == len(found[tw.OBJECTIVE_NUMBER]) == len(tip["objectives"])
            assert producer.encode_ds_data(instances, SIM).num_bits > 0      # it can be put into a message
            most = max(most, bits_of(instances) - bits_of([r for r in instances if r[1] in (976, tw.HUD)]))
    print(f"ok  all eleven tips are written and read back; the largest is {most} bits on the body")


def test_what_is_not_right_is_left_out():
    with Switched("title"):
        producer.ANNOUNCED[tw.CONTENT_NUMBER] = "something else"
        extra, instances = joined(World(), Panels())
        assert not extra.endswith(str(tw.TIPS)) and tw._now is None and tw.TIPS not in by_script(instances)
    with Switched("rows"):
        assert tw.body_scripts("12:c,34:50") == "12:c,34:50"            # no HUD script: nowhere to hang the box
    with Switched("title"):
        _, instances = joined(World(), Panels())
        assert producer.ANNOUNCED[tw.CONTENT_NUMBER] == "Content"
        box = by_script(instances)[tw.TIP_NUMBER][0][1]
        assert read_variables(tw.TIP_NUMBER, box)[tw.TIP_STATUS][tw.S_NAME][0] == tw.CONTENT_NUMBER
    with Switched("rows", **{tw.CONTENT_SWITCH: "dictionary"}):          # the knob: nothing announced, table number 0
        _, instances = joined(World(), Panels())
        assert not producer.ANNOUNCED
        box = by_script(instances)[tw.TIP_NUMBER][0][1]
        assert read_variables(tw.TIP_NUMBER, box)[tw.TIP_STATUS][tw.S_NAME][0] == 0
    with Switched("box", ALTA_TIP_WIDGET_BITS="c"):                      # the old knob is gone: the Criteria State stays 0
        _, instances = joined(World(), Panels())
        assert by_script(instances)[tw.TIP_NUMBER][0][1]["branch_value"] == 0b10011
    os.environ.pop("ALTA_TIP_WIDGET_BITS", None)
    with Switched("rows"):
        _, instances = joined(World(), Panels())
        os.environ[tw.SWITCH] = "0"                      # switched off while it runs
        plain = tw.with_tip(instances, BODY)
        assert set(by_script(plain)) == {976, tw.HUD, tw.TIPS} and "custom_data" not in by_script(plain)[tw.TIPS][0][1]
    with Switched("rows"):                               # a second join takes over; the first one's clock stops
        first_world, panels = World(), Panels()
        joined(first_world, panels)
        joined(World(), Panels())
        first_world.run(5.0)
        assert not first_world.plans
    print("ok  a taken number, no HUD script, the knobs for a test run, switching off, a second join")


def test_step_rowbits():
    """The sixth step (added after the runs of 23 December): rows, and three more bits. "1" and rows stay what they were."""
    with Switched("rows"):
        _, plain = joined(World(), Panels())
    with Switched("1"):
        assert tw.level() == "rows"
    with Switched("rowbits"):
        assert tw.level() == tw.MORE_BITS and tw.kinds_fit(tw.MORE_BITS) == ""
        assert all(tw._at(tw.MORE_BITS, step) for step in tw.LEVELS)
        _, more = joined(World(), Panels())
        assert producer.ANNOUNCED == {tw.CONTENT_NUMBER: "Content"}
        found = by_script(more)
        (first, box), = found[tw.TIP_NUMBER]
        assert box["branch_value"] == 0b11010011 and box["branch_bits"] == 11       # link, [0], [2], widget [4], for each [5]
        assert all(row["branch_value"] == 0b11 and row["branch_bits"] == 6 for _, row in found[tw.OBJECTIVE_NUMBER])
        assert found[tw.TIPS][0][1]["branch_value"] == by_script(plain)[tw.TIPS][0][1]["branch_value"]
        assert read_index_copies(box["custom_data"][tw.TIP_ROWS_STATE]) == [(first + 1, 0)]
    assert [(n, s) for n, s, _ in plain] == [(n, s) for n, s, _ in more] and bits_of(plain) == bits_of(more)
    print("ok  rowbits: rows, with bits 6 and 7 of the box's copy and bit 1 of each row's copy; the same size")


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
    print("all tests passed")
