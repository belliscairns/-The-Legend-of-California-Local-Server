"""The top right of the HUD (ds/world/hud_track.py, ALTA_HUD_TRACK): the area's names on script 713, pinned challenges as
boxes of tip_widget.py and in the challenge window's record, the warning. Everything that goes on the body is read back
with test_tip_widget.py's reader, which asks the questions in the game's order.
Standalone: `python tests/test_hud_track.py`. No game, no server, no port."""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import test_tip_widget as t                              # its stand-ins and its reader
from ds.unreal.bitio import BitWriter
from ds.world import challenges, hud_status, hud_track as ht, producer, script_state, sim, tip_widget as tw, tutorial, zones
from ds.world.inventory import AssetRef, ListOf, StructOf

SIM = producer.DS_SYNC_SIMULATED
OUT = os.path.join(HERE, "..", "..", "emulator_out")
READER = os.path.join(OUT, "swarm4", "game-side", "reader")
NAMES = (ht.SWITCH, ht.PIN_SWITCH, ht.PART_SWITCH, tw.SWITCH, tw.AWAY_SWITCH, tw.CONTENT_SWITCH)
EXTRA = f"12:c,{ht.HUD}:1000000000000000,34:50"
HUNTER = "CRI_Journal_Player_Animals_Small_1"            # "Critter Hunter I": three rows, 5, 5 and 2


class Player:
    def __init__(self, place):
        self.position = place


class World(t.World):
    """Stands for sim.World: a clock, what is planned, the player's place, the things of this game."""

    def __init__(self, place=None):
        super().__init__()
        self.start, self.things = None, {}
        self.player = Player(place or (*sim.SPAWN_XY, 0.0))


class Switched:
    """The switches as given, nothing announced, pinned or remembered from another test; all put back afterwards."""

    def __init__(self, text=None, tracker=None, **more):
        self.text, self.tracker, self.more = text, tracker, more

    def __enter__(self):
        self.env = {n: os.environ.get(n) for n in NAMES}
        self.announced, self.nodes = dict(producer.ANNOUNCED), dict(producer.DS_NODES)
        self.before = (ht._now, tw._now, tutorial._live, challenges.current, hud_status._now, dict(ht._texts), list(ht._pins),
                       set(ht._warned), set(tw._warned))
        producer.ANNOUNCED.clear()
        ht._now = tw._now = tutorial._live = hud_status._now = None
        challenges.current = self.tracker
        ht._texts.clear(); ht._pins.clear(); ht._rows = None
        for n in NAMES:
            os.environ.pop(n, None)
        if self.text is not None:
            os.environ[ht.SWITCH] = self.text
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
        ht._now, tw._now, tutorial._live, challenges.current, hud_status._now = self.before[:5]
        ht._texts.clear(); ht._texts.update(self.before[5])
        ht._pins[:] = self.before[6]
        ht._warned.clear(); ht._warned.update(self.before[7])
        tw._warned.clear(); tw._warned.update(self.before[8])
        ht._rows = None


def encodes(script, state):
    """The state's variables are all of the recorded kinds and can be written. -> how many bits."""
    values = script_state.fitting_values(state, script)
    assert set(values or {}) == set(state.get("var_values") or {}), "a value does not fit its member"
    w = BitWriter()
    producer.write_variable_scope(w, state["var_type"], state["var_members"], values=values)
    return w.num_bits


def tip_join(world, panels):
    """What ds/server.py does at a join for the tutorial's script, in its order (as test_tip_widget.joined)."""
    extra = tw.body_scripts(ht.body_scripts(EXTRA), world, panels)
    instances = [(1, 976, t.shape(976)), (t.HUD_AT, tw.HUD, t.shape(tw.HUD))]
    if f",{tw.TIPS}" in extra:
        instances.append((t.TIPS_AT, tw.TIPS, t.shape(tw.TIPS)))
    return extra, instances


def count_key(o):
    return f"{o.source[0]}|{o.source[1]}" if o.kind == "ObjectiveProgress" and o.source else o.key


# ---- the tests ---------------------------------------------------------------------------------------------------
def test_off_changes_nothing():
    for text in (None, "", "0", "off", "nonsense"):
        with Switched(text):
            assert not ht.chosen() and ht.body_scripts(EXTRA) == EXTRA
            assert ht.joined(world=World()) is None and ht._now is None
            assert ht.live_state(ht.LOCATION, t.shape(ht.LOCATION)) is None
            made = {"var_members": ht.PANEL_MEMBERS, "var_values": {ht.PANEL_ENUM: AssetRef(ht.PERSONAL_WINDOW)}}
            assert ht.panel_state(ht.PANEL, made) is made and ht.panel_state(5, None) is None
            assert ht.boxes() == [] and ht.box_level() == "" and tw.pin_level() == "" and not ht.say_warning("x")
            extra, instances = tip_join(World(), t.Panels())
            assert extra == EXTRA and tw.with_tip(instances, t.BODY) is instances
            assert not producer.ANNOUNCED and not ht._texts
            try:
                ht.command(None, "pin", "1")
                raise AssertionError("pinning answered while it is off")
            except ValueError as ex:
                assert "ALTA_HUD_TRACK=pin" in str(ex)
    print("ok  off: no script, no number, no state, the same objects")


def test_the_files_say_what_the_module_says():
    with Switched():
        assert ht.area_fits() == "", ht.area_fits()
        records = sim.ADIC_RECORDS
        place = t.shape(ht.LOCATION)
        assert (place["var_members"], place["branch_bits"], place["branch_value"]) == (33, 45, 0)
        with open(os.path.join(READER, "out", "DR_Player_LocationManager.txt"), encoding="utf-8") as f:
            text = f.read()
        root = text[:text.index("RootScript_ClientData   NetId")]
        assert "RootScript   NetId 713 " in root
        for member, name in ((15, "TEMP_SubZoneName: String"), (16, "TEMP_ZoneName: String"), (17, "TEMP_ZoneTags: AssetArray")):
            assert re.search(rf"sim +{member}  {re.escape(name)}", root), name
        assert "[4] Predicting Client Only  {bit 8, inside: part RootScript_ClientData}" in root
        assert "TEMP_ZoneName = GetZoneName(ZoneHyst)  {SERVER ONLY}" in root
        part = text[text.index("RootScript_ClientData   NetId"):text.index("RootScript_BreadCrumb   NetId")]
        for line in ('WidgetName: "LocationPanel"', "ZoneName: DisplayedZoneName", "TierColor: DisplayedSubZoneColor",
                     "^TEMP_ZoneTags.First(t => t.ETier)", "Tier.DifficultyData.Color"):
            assert line in part, line
        with open(os.path.join(READER, "index.tsv"), encoding="utf-8") as f:
            index = dict(line.split("\t")[:2] for line in f if line.startswith("STUI_ETier_"))
        assert {int(k[-1]): int(v) for k, v in index.items() if k[-1] in "1234" and v} == ht.TIERS
        # the challenge window's record, and its member that names what is tracked
        with open(os.path.join(OUT, "ghidra", "out", "step6", "i1items", "global_types.json"), encoding="utf-8") as f:
            kinds = json.load(f)
        members = kinds[str(ht.STATE_TYPE)]["members"]
        assert len(members) == ht.STATE_MEMBERS and members[ht.TRACKED][0] == "TrackedChallengeCriteria"
        assert members[ht.BY_SET][0] == "GroupByChallengeSet"
        assert members[ht.TRACKED][2] == t.shape(ht.HUD)["var_kinds"][3][1], "not a list of assets"
        panel = t.shape(ht.PANEL)
        assert panel["var_members"] == ht.PANEL_MEMBERS and tuple(panel["var_kinds"][ht.PANEL_STATE]) == (112, script_state.STRUCT_KIND)
        with open(os.path.join(READER, "out", "DR_Player_ChallengesPanel.txt"), encoding="utf-8") as f:
            window = f.read()
        assert "Array: ^InterfaceState.TrackedChallengeCriteria" in window and "sim   0  InterfaceState: Record" in window
        # the warning: what is there and what is missing
        with open(os.path.join(READER, "out", "DR_Component_AttackType_Tool_Axe.txt"), encoding="utf-8") as f:
            assert 'Text("Content","Script_LumberJacking_WeakAxeError")' in f.read()
        assert "Script_LumberJacking_WeakAxeError" not in records
        each = producer.ds_asset_id("/Game/Alta/UI/HUD/SystemMessage/DR_SystemMessageHandler.DR_SystemMessageHandler"
                                    ":RootScript_1_EachMessage_Compiled")
        assert records[994] == each
        # every text of every challenge is of the table "Content"
        with open(os.path.join(ht.DATA, "challenges.json"), encoding="utf-8") as f:
            rows = json.load(f)["challenges"]
        keys = [e["key"] for r in rows.values() for e in [r.get("name"), *(o.get("text") for o in r.get("objectives") or [])]
                if e and e.get("key")]
        assert keys and all(k.startswith("Content:") for k in keys)
        can = [k for k in ht._table() if not ht.why_not(k)]
        assert HUNTER in can and len(can) > 200, len(can)
        assert all(n in range(12850, 12900) for n in (*ht.ZONE_NUMBERS, *ht.SUB_NUMBERS))
        assert not set(ht.ZONE_NUMBERS) & set(ht.SUB_NUMBERS)
    print(f"ok  the layouts, the script's print, the tiers, record 182 and the dictionary say what the module says; "
          f"{len(can)} of {len(ht._table())} challenges can be pinned")


def test_area0_is_the_script_alone():
    with Switched("area0"):
        extra = ht.body_scripts(EXTRA)
        assert extra == f"{EXTRA},{ht.LOCATION}" and ht.body_scripts(extra) == extra
        assert ht.body_scripts("12:c,34:50") == "12:c,34:50"             # no HUD script: nowhere to draw
        world = World()
        assert ht.joined(world=world) is not None and not world.plans
        assert ht.live_state(ht.LOCATION, t.shape(ht.LOCATION)) is None
        assert not producer.ANNOUNCED
        bits = producer.encode_ds_data([(9, ht.LOCATION, t.shape(ht.LOCATION))], SIM).num_bits
    print(f"ok  area0: script 713 as recorded at the end of the list, nothing announced ({bits} bits on the body)")


def test_area_names_follow_the_player():
    with Switched("area"):
        panels, world = t.Panels(), World()
        areas = zones.Zones.load(world.player.position)
        assert ht.body_scripts(EXTRA).endswith(f",{ht.LOCATION}")
        shape = t.shape(ht.LOCATION)
        assert ht.live_state(ht.LOCATION, shape) is None             # before the join: as recorded
        now = ht.joined(world=world, changed=panels._changed)
        zone, sub, tier = ht.names_of(areas, *world.player.position[:2])
        assert zone and sub and tier == 1 and now.area == (zone, sub, tier), now.area
        assert zone == zone.title() and panels.version == 1 and len(world.plans) == 1
        first = dict(producer.ANNOUNCED)
        assert sorted(first.values()) == sorted([zone, sub]) and set(first) <= {ht.ZONE_NUMBERS[0], ht.SUB_NUMBERS[0]}
        state = ht.live_state(ht.LOCATION, shape)
        values = state["var_values"]
        assert state["branch_value"] == 0 and set(values) == {ht.ZONE_NAME, ht.SUB_ZONE_NAME, ht.ZONE_TAGS}
        assert (values[ht.ZONE_NAME].number, values[ht.SUB_ZONE_NAME].number) == (ht.ZONE_NUMBERS[0], ht.SUB_NUMBERS[0])
        assert [a.netid for a in values[ht.ZONE_TAGS].items] == [ht.TIERS[1]]
        size = encodes(ht.LOCATION, state)
        world.run(5)                                             # standing still: nothing goes out again
        assert panels.version == 1 and len(world.plans) == 1
        # another area of another region and tier
        here = areas.at(*world.player.position[:2])
        other = next(n for n, a in areas.areas.items() if a["region"] != areas.areas[here]["region"] and a["names"]
                     and areas.tiers[n] != 1 and areas.at(*a["middle"]) == n)
        world.player.position = (*areas.areas[other]["middle"], 0.0)
        world.run(1.5)
        zone2, sub2, tier2 = ht.names_of(areas, *world.player.position[:2])
        assert panels.version == 2 and now.area == (zone2, sub2, tier2) and zone2 != zone and tier2 == areas.tiers[other]
        state = ht.live_state(ht.LOCATION, shape)
        values = state["var_values"]
        assert (values[ht.ZONE_NAME].number, values[ht.SUB_ZONE_NAME].number) == (ht.ZONE_NUMBERS[1], ht.SUB_NUMBERS[1])
        assert [a.netid for a in values[ht.ZONE_TAGS].items] == [ht.TIERS[tier2]]
        assert sorted(producer.ANNOUNCED.values()) == sorted([zone2, sub2]), "the old names are still announced"
        encodes(ht.LOCATION, state)
        # back: the same numbers as the first time (a text keeps its number)
        world.player.position = (*sim.SPAWN_XY, 0.0)
        world.run(1.5)
        assert producer.ANNOUNCED == first or ht.live_state(ht.LOCATION, shape) and producer.ANNOUNCED == first
        # the sea: the last names stay
        world.player.position = (9e9, 9e9, 0.0)
        world.run(1.5)
        assert now.area == (zone, sub, tier) and panels.version == 3
        # a number that means something else is never used
        world.player.position = (*areas.areas[other]["middle"], 0.0)
        producer.ANNOUNCED[ht._texts[zone2]] = "something else"
        world.run(1.5)
        values = ht.live_state(ht.LOCATION, shape)["var_values"]
        assert ht.ZONE_NAME not in values and values[ht.SUB_ZONE_NAME].number == ht.SUB_NUMBERS[1]
        assert producer.ANNOUNCED[ht._texts[zone2]] == "something else"
        # the knob, and a second join ends the first one's looking
        os.environ[ht.PART_SWITCH] = "1"
        assert ht.live_state(ht.LOCATION, shape)["branch_value"] == ht.CLIENT_PART_BIT
        second = World()
        ht.joined(world=second, changed=panels._changed)
        world.run(5)
        assert not world.plans and len(second.plans) == 1
    with Switched("area"):                                       # the pools: after 36 places the line stays
        for k in range(len(ht.SUB_NUMBERS)):
            assert ht.number_of(f"Place {k}", ht.SUB_NUMBERS) == ht.SUB_NUMBERS[k]
        assert ht.number_of("One More", ht.SUB_NUMBERS) is None and ht.number_of("Place 3", ht.SUB_NUMBERS) == ht.SUB_NUMBERS[3]
        assert ht.number_of("A Region", ht.ZONE_NUMBERS) == ht.ZONE_NUMBERS[0] and ht.number_of("", ht.ZONE_NUMBERS) is None
        assert ht.plain("  Caf\u00e9  del   Mar ") == "Cafe del Mar" and ht.plain("La Ca\u00f1ada") == "La Canada"
    print(f"ok  area: {zone} / {sub} tier 1, then {zone2} / {sub2} tier {tier2}; two texts announced at a time; "
          f"{size} bits of variables")


def test_pinned_boxes():
    tracker = challenges.Challenges()
    with Switched("pin", tracker):
        world, panels = World(), t.Panels()
        extra, instances = tip_join(world, panels)
        assert extra == f"{EXTRA},{tw.TIPS}" and tw.level() == "" and tw.pin_level() == "list"
        assert producer.ANNOUNCED == {tw.CONTENT_NUMBER: "Content"}
        ht.joined(world=world, changed=panels._changed)
        plain = tw.with_tip(instances, t.BODY)                   # nothing pinned: script 2886 with nothing on
        found = t.by_script(plain)
        assert set(found) == {976, tw.HUD, tw.TIPS} and found[tw.TIPS][0][1]["branch_value"] == 0
        assert "custom_data" not in found[tw.TIPS][0][1]
        assert ht.command(tracker, "pin", "") .startswith("Nothing is pinned")
        said = ht.command(tracker, "pin", "critter hunter i")
        assert "is pinned" in said and ht.pinned() == [HUNTER] and panels.version == 1
        one = ht.box(HUNTER)
        assert [o["count"] for o in one["objectives"]] == [5, 5, 2] and one["counts"] == [0, 0, 0] and not one["done"]
        assert one["name_key"] == "Journal_Player_Animals_Small_1.Name" and one["objectives"][0]["text_key"] == "General.KillRabbits"
        world.run(0.6)                                           # tip_widget's own look sees the pin too
        assert panels.version == 2
        out = tw.with_tip(instances, t.BODY)
        found = t.by_script(out)
        numbers = [row[0] for row in out]
        assert numbers == sorted(numbers) and len(set(numbers)) == len(numbers)
        root = found[tw.TIPS][0][1]
        assert root["branch_value"] == tw.SHOWN_BIT | tw.LEFT_BIT and root["nodes"] == 24
        (first, box), = found[tw.TIP_NUMBER]
        assert first == tw.PIN_FIRST and t.read_asset_copies(root["custom_data"][tw.EACH_STATE]) == [(first, sim.ADIC_RECORDS[one["netid"]])]
        got = t.read_variables(tw.TIPS, root)
        assert got[tw.ALL_TIPS][-1] == one["netid"] and len(got[tw.ALL_TIPS]) == 12 and tw.COMPLETED_TIPS not in got
        assert box["parent"] == t.TIPS_AT and box["branch_value"] == 0b10011
        status = t.read_variables(tw.TIP_NUMBER, box)[tw.TIP_STATUS]
        word = sim.ADIC_RECORDS.index
        assert status[tw.S_NAME][:2] == [tw.CONTENT_NUMBER, word("Journal_Player_Animals_Small_1.Name")]
        assert status[tw.S_ASSET] == one["netid"] and tw.S_COMPLETE not in status
        rows = status[tw.S_OBJECTIVES]
        assert [r[tw.O_TOTAL] for r in rows] == [5.0, 5.0, 2.0] and rows[0][tw.O_TEXT][:2] == [tw.CONTENT_NUMBER, word("General.KillRabbits")]
        assert tw.OBJECTIVE_NUMBER not in found and "custom_data" not in box      # pin: no rows
        size = t.bits_of(out) - t.bits_of(instances)
        # a second and a fourth
        assert not ht.pin("CRI_Journal_Player_Animals_Small_2") and ht.pin(HUNTER) == "it is pinned already"
        ht._pins.append("x")
        assert "pinned already" in ht.pin("CRI_Journal_Player_Animals_Small_3")
        ht._pins.remove("x")
        found = t.by_script(tw.with_tip(instances, t.BODY))
        assert [n for n, _ in found[tw.TIP_NUMBER]] == [tw.PIN_FIRST + 16 * tw.PIN_MOST, tw.PIN_FIRST + 16 * tw.PIN_MOST + 16]
        assert "no longer pinned" in ht.command(tracker, "unpin", "critter hunter ii")
        assert ht.command(tracker, "unpin", "") == "Nothing is pinned any more." and not ht.pinned()
        found = t.by_script(tw.with_tip(instances, t.BODY))
        assert tw.TIP_NUMBER not in found and found[tw.TIPS][0][1]["branch_value"] == 0
        os.environ[ht.SWITCH] = ""                               # switched off in a running server: the plain script
        ht._pins.append(HUNTER)
        assert set(t.by_script(tw.with_tip(instances, t.BODY))) == {976, tw.HUD, tw.TIPS}
    with Switched("pinrows", tracker, **{ht.PIN_SWITCH: "Critter Hunter I, nobody"}):
        world, panels = World(), t.Panels()
        extra, instances = tip_join(world, panels)
        ht.joined(world=world, changed=panels._changed)
        assert ht.pinned() == [HUNTER] and tw.pin_level() == "rows"
        hunter = tracker.challenges[HUNTER]
        tracker.counts[count_key(hunter.objectives[0])] = 3
        tracker.counts[count_key(hunter.objectives[2])] = 7      # more than asked: 2 of 2
        found = t.by_script(tw.with_tip(instances, t.BODY))
        (first, box), = found[tw.TIP_NUMBER]
        assert box["nodes"] == 16 and t.read_index_copies(box["custom_data"][tw.TIP_ROWS_STATE]) == [(first + 1, 0), (first + 2, 1), (first + 3, 2)]
        lines = [t.read_variables(tw.OBJECTIVE_NUMBER, row)[tw.OBJECTIVE_RECORD] for _, row in found[tw.OBJECTIVE_NUMBER]]
        assert [(r.get(tw.O_HAVE, 0.0), r[tw.O_TOTAL], r.get(tw.O_COMPLETE, False)) for r in lines] == [(3.0, 5.0, False), (0.0, 5.0, False), (2.0, 2.0, True)]
        assert all(row["parent"] == first and row["branch_value"] == 1 for _, row in found[tw.OBJECTIVE_NUMBER])
        before = panels.version
        tracker.counts[count_key(hunter.objectives[1])] = 1
        world.run(0.6)
        assert panels.version == before + 1                      # a count moved: the body's scripts go out again
        tracker.done.add(HUNTER)
        status = t.read_variables(tw.TIP_NUMBER, t.by_script(tw.with_tip(instances, t.BODY))[tw.TIP_NUMBER][0][1])[tw.TIP_STATUS]
        assert status[tw.S_COMPLETE] is True and all(r[tw.O_COMPLETE] for r in status[tw.S_OBJECTIVES])
        tracker.done.discard(HUNTER)
        rows_size = t.bits_of(tw.with_tip(instances, t.BODY)) - t.bits_of(instances)
        os.environ[tw.SWITCH] = "rowbits"                        # the second try of the rows: three more bits
        assert tw.pin_level() == "rowbits"
    with Switched("pin", tracker, **{tw.SWITCH: "list", ht.PIN_SWITCH: HUNTER}):      # beside the tutorial's own box
        world, panels = World(), t.Panels()
        extra, instances = tip_join(world, panels)
        ht.joined(world=world, changed=panels._changed)
        found = t.by_script(tw.with_tip(instances, t.BODY))
        root = found[tw.TIPS][0][1]
        assert [n for n, _ in found[tw.TIP_NUMBER]] == [tw.FIRST_INSTANCE, tw.PIN_FIRST]
        assert [n for n, _ in t.read_asset_copies(root["custom_data"][tw.EACH_STATE])] == [tw.FIRST_INSTANCE, tw.PIN_FIRST]
        got = t.read_variables(tw.TIPS, root)
        assert len(got[tw.ALL_TIPS]) == 12 and got[tw.CURRENT_TIP] == 4569
    print(f"ok  pin: a box with the title and the record ({size} bits on the body); pinrows: three rows 3/5, 0/5, 2/2 "
          f"({rows_size} bits); beside the tutorial's box; the chat command")


def test_rowbits_is_rows_and_three_bits():
    with t.Switched("rows"):
        _, plain = t.joined(t.World(), t.Panels())
    with t.Switched("rowbits"):
        assert tw.level() == "rowbits" and tw.kinds_fit("rowbits") == ""
        _, more = t.joined(t.World(), t.Panels())
        assert producer.ANNOUNCED == {tw.CONTENT_NUMBER: "Content"}
    with t.Switched("1"):
        assert tw.level() == "rows"                              # "1" still means rows
    assert len(plain) == len(more)
    for (n1, s1, a), (n2, s2, b) in zip(plain, more):
        assert (n1, s1) == (n2, s2)
        extra = {tw.TIP_NUMBER: tw.TIP_WIDGET_BIT | tw.TIP_ROWS_BIT, tw.OBJECTIVE_NUMBER: tw.OBJECTIVE_WIDGET_BIT}.get(s1, 0)
        assert b.get("branch_value", 0) == a.get("branch_value", 0) | extra
        assert b["branch_value"] < 1 << b["branch_bits"] if extra else True
        assert {k: v for k, v in a.items() if k not in ("branch_value", "var_values", "custom_data")} == \
               {k: v for k, v in b.items() if k not in ("branch_value", "var_values", "custom_data")}
    assert t.bits_of(plain) == t.bits_of(more)
    print("ok  rowbits: the same as rows, and bits 6 and 7 of the box's copy and bit 1 of each row's")


def test_tracked_names_the_challenges_in_the_window():
    with Switched("tracked", **{ht.PIN_SWITCH: HUNTER}):
        ht.joined(world=World())
        assert ht.pinned() == [HUNTER] and ht.boxes() == [] and tw.pin_level() == ""
        netid = ht._netid(ht._table()[HUNTER])
        shape = t.shape(ht.PANEL)
        bare = dict(shape, var_values={ht.PANEL_ENUM: AssetRef(ht.PERSONAL_WINDOW)})
        made = ht.panel_state(ht.PANEL, bare)
        record = made["var_values"][ht.PANEL_STATE]
        assert (record.type_id, record.members) == (182, 5) and record.values[ht.BY_SET] is True
        assert [a.netid for a in record.values[ht.TRACKED].items] == [netid]
        size = encodes(ht.PANEL, made)
        theirs = StructOf(182, 5, {0: AssetRef(1066), ht.BY_SET: True})          # what challenge_list.py made
        made = ht.panel_state(ht.PANEL, dict(bare, var_values={**bare["var_values"], ht.PANEL_STATE: theirs}))
        record = made["var_values"][ht.PANEL_STATE]
        assert record is not theirs and ht.TRACKED not in theirs.values
        assert record.values[0].netid == 1066 and [a.netid for a in record.values[ht.TRACKED].items] == [netid]
        party = dict(shape, var_values={ht.PANEL_ENUM: AssetRef(1719)})          # the company's window: left alone
        assert ht.panel_state(ht.PANEL, party) is party
        odd = dict(bare, var_values={**bare["var_values"], ht.PANEL_STATE: StructOf(183, 4, {})})
        assert ht.panel_state(ht.PANEL, odd) is odd and ht.panel_state(ht.LOCATION, bare) is bare
        ht.unpin()
        assert ht.panel_state(ht.PANEL, bare) is bare
    print(f"ok  tracked: member 2 of record 182 in the window's member 0 names the challenge ({size} bits of variables)")


def test_warning_goes_to_the_banner():
    class Banner:
        said = []

        def say(self, text):
            self.said.append(text)
            return True

    with Switched("warning"):
        assert not ht.say_warning()                              # hud_status is off: say it in the chat
        hud_status._now = Banner()
        assert ht.say_warning() and ht.say_warning("Pickaxe not strong enough")
        assert Banner.said == [ht.WEAK_AXE, "Pickaxe not strong enough"]
    with Switched("area"):
        hud_status._now = Banner()
        assert not ht.say_warning() and len(Banner.said) == 2
    print("ok  say_warning: through hud_status.py's banner, only with the word warning")


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
    print("all tests passed")
