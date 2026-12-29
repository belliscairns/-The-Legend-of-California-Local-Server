"""Outposts on the map and the compass, and the banner (ds/world/outpost_marks.py, ALTA_OUTPOST_MARKS). Offline: no game.
Standalone: PYTHONPATH=. .venv/Scripts/python tests/test_outpost_marks.py"""
import json
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader  # noqa: E402
from ds.world import outpost_marks as M, outposts, producer, script_state, sim, spawns, zones  # noqa: E402
from ds.world.inventory import AssetRef, EntityRef  # noqa: E402

START = spawns.COAST_SPAWN
DATA = outposts.table()
HERE = os.path.dirname(os.path.abspath(__file__))
READER = os.path.join(HERE, "..", "..", "emulator_out", "swarm4", "game-side", "reader", "out")
NAMES = (M.SWITCH, M.MOST_SWITCH, M.BITS_SWITCH, "ALTA_OUTPOSTS", "ALTA_MAP", "ALTA_MAP_ZOOM")
BODY_LIST = "12:c,225:0800000000000000,279:1000000000000000,34:50,9:0,365:0"


class switches:
    """The settings of this file for one test, and everything as it was afterwards."""

    def __init__(self, marks=None, **more):
        self.now = {**({M.SWITCH: marks} if marks is not None else {}), **more}

    def __enter__(self):
        self.before = {k: os.environ.get(k) for k in NAMES}
        self.kept = (M._now, dict(M._texts), set(M._warned), dict(producer.ANNOUNCED))
        for k in NAMES:
            os.environ.pop(k, None)
        os.environ.update(self.now)
        M._now = None
        M._texts.clear()
        producer.ANNOUNCED.clear()

    def __exit__(self, *_):
        M._now = self.kept[0]
        for mine, was in ((M._texts, self.kept[1]), (M._warned, self.kept[2]), (producer.ANNOUNCED, self.kept[3])):
            mine.clear()
            mine.update(was)
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def world_with_outposts(room=None):
    """A world as the server has it after progression.from_env: a producer, somebody who looks, and the outposts."""
    lines = []
    known = outposts.Outposts(DATA, zones.Zones.load(START), START, "622", lines.append)
    world = SimpleNamespace(producer=producer.WorldStateProducer(), things={}, room_bits=room, clock=0.0, outposts=known,
                            player=SimpleNamespace(position=START, entity_id=3), start=START,
                            life=SimpleNamespace(managers=[known]))
    world.used_bits = lambda wild=True: 0
    return world, known


def joined(world):
    hud = SimpleNamespace(version=0)
    hud._changed = lambda: setattr(hud, "version", hud.version + 1)
    return M.from_env(world, 3, hud._changed), hud


def look(world, clock, at=None):
    """One look of life.Life: every manager in its order."""
    x, y = (at or world.player.position)[:2]
    for manager in list(world.life.managers):
        manager.step(clock, x, y)


def deliver(world):
    """A message carried everything that is in the world."""
    world.producer._shown.update(world.producer.entities)


def shape(netid, mode=producer.DS_SYNC_SIMULATED):
    return M._shape(netid, mode)


def reader(name):
    path = os.path.join(READER, name)
    return open(path, encoding="utf-8").read() if os.path.isfile(path) else None


def test_off_without_the_switch():
    with switches():
        world, _ = world_with_outposts()
        assert M.steps() == frozenset() and M.ready() == frozenset()
        assert M.body_scripts(BODY_LIST) == BODY_LIST
        made, hud = joined(world)
        assert made is None and M.of_now() is None and len(world.life.managers) == 1
        assert M.live_state(M.COMPASS, shape(M.COMPASS)) is None and M.live_state(M.BANNER, shape(M.BANNER)) is None
        look(world, 5.0)
        assert not world.producer.entities and not producer.ANNOUNCED and not M._texts and hud.version == 0
    for text in ("0", "off", "no", "false", " "):
        assert M.steps(text) == frozenset(), text


def test_the_steps():
    assert M.steps("marks") == {"marks"} and M.steps("banner") == {"banner"}
    assert M.steps("name") == {"marks", "name"} and M.steps("compass") == {"marks", "compass"}
    assert M.steps("1") == M.steps("on") == set(M.STEPS)
    assert M.steps("Marks, Banner") == {"marks", "banner"} and M.steps("nonsense") == frozenset()
    with switches(**{M.MOST_SWITCH: "99"}):
        assert M.most() == M.MOST_LIMIT
    with switches(**{M.MOST_SWITCH: "x"}):
        assert M.most() == M.MOST
    with switches(**{M.BITS_SWITCH: "1c0"}):
        assert M.banner_bits() == 0x1c0
    with switches():
        assert M.banner_bits() == M.BANNER_BITS == 0xc0


def test_the_numbers_are_the_games():
    """Every number of outpost_marks.py against the game's recorded layouts, its fixed list, and the reader's text."""
    for step in M.STEPS:
        assert M.kinds_fit(step) == "", (step, M.kinds_fit(step))
    folder = "/Game/Alta/Gameplay/Core/Navigation/"
    script = lambda path: sim.name_to_netid(f"{path}.{path.rsplit('/', 1)[1]}:RootScript_Compiled")
    assert script(folder + "NavigationMarkers/Outpost/DR_NavigationMarker_Outpost") == M.MARK == 1656
    assert script(folder + "Map/DR_Component_MapAnnotation") == M.ANNOTATION
    assert script(folder + "Map/DR_Component_MapAnnotation_SpatiallyRelevant") == M.SEEN_BY
    assert script(folder + "Compass/DR_Component_CompassAnnotation") == M.ON_COMPASS
    assert script("/Game/Alta/UI/HUD/Compass/DR_Compass") == M.COMPASS
    assert script("/Game/Alta/Gameplay/Core/Components/DR_Component_MapDiscovery") == M.BANNER
    assert sim.name_to_netid(folder + "Map/STUI_EMapLayer_AnnotationsDefault.STUI_EMapLayer_AnnotationsDefault") == M.LAYER_DEFAULT
    # the mark's recipe is the script's own file: the same low 48 bits as the script's number in the fixed list
    assert producer.ds_asset_id(M.MARK_RECIPE) == sim.ADIC_RECORDS[M.MARK] & (1 << 48) - 1
    remote = producer.DS_SYNC_REMOTE
    assert script_state.variable_names(sim.ADIC_RECORDS[M.MARK], remote)[:3] == ["DestroyedChaser", "Name", "Icon"]
    assert script_state.variable_names(sim.ADIC_RECORDS[M.ANNOTATION], remote) == ["DefaultLayer", "GroupByKey"]
    assert script_state.variable_names(sim.ADIC_RECORDS[M.SEEN_BY], remote) == ["AllViewers"]
    assert script_state.variable_names(sim.ADIC_RECORDS[M.ON_COMPASS], remote) == ["AllViewers"]
    assert script_state.variable_names(sim.ADIC_RECORDS[M.COMPASS], 2) == ["ValidTargets"]
    names = script_state.variable_names(sim.ADIC_RECORDS[M.BANNER], 2)
    assert (names[M.BANNER_ZONE], names[M.BANNER_SUBZONE], names[M.BANNER_TIER], names[M.BANNER_IS_SUB]) == (
        "CurrentGlobalZoneString", "CurrentSubZoneString", "CurSubZoneTier", "IsSubZoneDiscovery")
    # a list of entities is the same kind in all three places it is written to
    assert shape(M.SEEN_BY, remote)["var_kinds"][0] == shape(M.ON_COMPASS, remote)["var_kinds"][0] == shape(M.COMPASS)["var_kinds"][0]
    # the icon is the same kind as the layer, which the player's arrow sends (SEEN)
    assert shape(M.MARK, remote)["var_kinds"][M.MARK_ICON] == shape(M.ANNOTATION, remote)["var_kinds"][M.LAYER]
    # the icons of the data file are assets of the game's fixed list with the names the file gives
    decode = json.load(open(os.path.join(HERE, "..", "data", "decode_names.json"), encoding="utf-8"))["assets"]
    for kind, facts in DATA["kinds"].items():
        assert decode[str(facts["icon_number"])] == facts["map_icon"], kind
    assert decode[str(M.ICON_OF_GENERAL)] == "MSDF_Outpost_GeneralStore_Icon"
    assert decode[str(M.LAYER_DEFAULT)] == "STUI_EMapLayer_AnnotationsDefault"
    bits = {row[2]: row[0] for row in json.load(open(os.path.join(HERE, "..", "data", "decode_names.json"),
                                                     encoding="utf-8"))["scripts"][str(M.BANNER)]["bits"]}
    assert M.BANNER_BITS == 1 << bits[9] | 1 << bits[10], "Power state 9 and Defer state 10"
    text = reader("DR_NavigationMarker_Outpost.txt")
    if text is not None:
        assert "RootScript   NetId 1656" in text and "4 branch bits" in text
        assert "DefaultLayer: STUI_EMapLayer_AnnotationsDefault" in text and "VisibleRange: 50000" in text
        assert "TEMP_Size: Self().IDiscoveryManager.TEMP_DevOptions.OutpostSize" in text
        assert "Title = ^^Name" in text and 'Subtitle = "Outpost"' in text
        assert "[13] Widget State  {bit 8}" in reader("DR_Component_MapDiscovery.txt")
        assert "ZoneName: CurrentGlobalZoneString" in reader("DR_Component_MapDiscovery.txt")
        assert "Recipe: DR_Compass" in reader("DR_PlayerBody_HUD.txt") and "Recipe: DR_Component_MapDiscovery" in reader("DR_PlayerBody_HUD.txt")
        assert ".Except(Player)" in reader("DR_NavigationMarker_Player.txt")
        assert "Sender -> ValidTargets" in reader("DR_Compass.txt")
    # the numbers this module announces are its own range, and nobody else in the notes has them
    assert (M.TEXT_FIRST, M.TEXT_FIRST + M.TEXT_COUNT - 1) == (12650, 12699)
    assert all(n < 40 for n in M.MARK_IDS) and min(M.MARK_IDS) > 3 and len(set(M.MARK_IDS)) == len(M.MARK_IDS) == 20
    # the things' numbers are nobody else's (the review found the challenge sets on 24 to 39)
    from ds.world import challenge_list, craft_window, worldmap
    others = set(challenge_list.ENTITY_IDS) | set(craft_window.SLOT_IDS) | {worldmap.MAP_ID, worldmap.ARROW_ID} | {1, 2, 3}
    assert not others & set(M.MARK_IDS), sorted(others & set(M.MARK_IDS))
    # the reader's own bits of the banner's script: Power state 9 is bit 6, Defer state 10 is bit 7
    if os.path.isdir(READER):
        text = reader("DR_Component_MapDiscovery.txt")
        assert "[9] Power  {bit 6}" in text and "[10] Defer State  {bit 7}" in text
        assert M.BANNER_BITS == 1 << 6 | 1 << 7


def test_the_first_mark_comes_at_the_join():
    with switches("marks", ALTA_OUTPOSTS="1"):
        world, known = world_with_outposts()
        made, hud = joined(world)
        assert made is not None and made.on == {"marks"} and world.life.managers == [known, made]
        look(world, 3.0)
        first = known.starter()
        assert made.marks == {first.key: M.MARK_IDS[0]}, "the starter outpost is shown before it is found"
        e = world.producer.entities[M.MARK_IDS[0]]
        assert (e.archetype, e.sync_mode, e.ds_leader) == ("DR_NavigationMarker_Outpost", producer.DS_SYNC_REMOTE, 0)
        assert e.position == first.at and e.bucket_mask == 1 << producer.REPLICATION_DESIRE_BUCKET | 1 << producer.MOVEMENT_BUCKET
        told = e.ds_data(e.appear_frame).told
        assert told[0] == producer.DS_SYNC_REMOTE and [i["script"] for i in told[2]] == [M.MARK, M.ANNOTATION, M.SEEN_BY]
        mark, layer, seen = (i["state"] for i in told[2])
        assert mark["branch_value"] == 0 and set(mark["var_values"]) == {M.MARK_ICON}, "no name without the step `name`"
        assert isinstance(mark["var_values"][M.MARK_ICON], AssetRef)
        assert mark["var_values"][M.MARK_ICON].netid == DATA["kinds"][first.kind]["icon_number"]
        assert layer["var_values"][M.LAYER].netid == 722 and seen["var_values"][0].items == (EntityRef(3),)
        for inst in told[2]:
            state = inst["state"]
            assert script_state.fitting_values(state, inst["script"]).keys() == state["var_values"].keys(), inst["script"]
        assert e.ds_data(e.appear_frame + 1) is None, "once"
        assert not producer.ANNOUNCED and hud.version == 0, "marks alone announce nothing and leave the body alone"
        whole = world.producer.build_entity(made.mark_entity(39, first, 5), 5, made.mark_entity(39, first, 5).ds_data(5))
        assert M.MARK_ROOM < whole.num_bits <= M.MARK_FIRST, whole.num_bits
        later = made.mark_entity(39, first, 5)
        later.ds_data(5)
        assert world.producer.build_entity(later, 200, later.ds_data(200)).num_bits <= M.MARK_ROOM, "in every message after"
        look(world, 9.0)
        assert len(world.producer.entities) == 1, "nothing new while nothing is found"


def test_the_mark_is_the_arrows_form():
    """Bit for bit the player's arrow (SEEN drawn, run 003449) with other numbers: the same writer, the same order."""
    from ds.world import worldmap
    with switches("marks", ALTA_OUTPOSTS="1"):
        world, known = world_with_outposts()
        made, _ = joined(world)
        mine = made.mark_scripts(known.starter())
        arrow = worldmap.WorldMap(3, lambda: ((0.0, 0.0, 0.0), 0.0)).arrow_scripts()
        assert [(i["id"], sorted(i)) for i in mine] == [(i["id"], sorted(i)) for i in arrow]
        assert [i["script"] for i in mine[1:]] == [i["script"] for i in arrow[1:]] == [137, 159]
        for a, b in zip(mine[1:], arrow[1:]):
            assert {k: v for k, v in a["state"].items() if k != "var_values"} == {k: v for k, v in b["state"].items() if k != "var_values"}
        assert spawns.encode_ds_data(mine[2:], 0).to_bytes() == spawns.encode_ds_data(arrow[2:], 0).to_bytes()
        r = BitReader(spawns.encode_ds_data(mine, 0).to_bytes(), 1 << 20)
        assert r.read_bit() == 1 and r.read_bits(2) == producer.DS_SYNC_REMOTE


def test_found_outposts_get_marks_and_the_nearest_stay():
    with switches("marks", ALTA_OUTPOSTS="1", **{M.MOST_SWITCH: "2"}):
        world, known = world_with_outposts()
        made, _ = joined(world)
        look(world, 3.0)
        first = known.starter()
        others = sorted((p for p in known.outposts() if p is not first), key=lambda p: (p.at[0] - START[0]) ** 2 + (p.at[1] - START[1]) ** 2)
        near, far = others[0], others[-1]
        look(world, 6.0, far.at)                         # the player comes to a far outpost
        assert far.key in known.found["outpost"]
        look(world, 9.0, far.at)
        assert set(made.marks) == {first.key, far.key}, made.marks
        assert first.key not in known.found["outpost"], "the first outpost keeps its mark until somebody has been there"
        look(world, 12.0, near.at)
        look(world, 15.0, near.at)
        assert near.key in made.marks and len(made.marks) == 2, "at most two: a nearer one took the place of the farthest"
        gone = [n for n in M.MARK_IDS[:3] if n not in world.producer.entities or world.producer.entities[n].leaving]
        assert len(gone) == 1 and sorted(made.marks.values()) == [n for n in M.MARK_IDS[:3] if n not in gone]
        assert len(set(M.MARK_IDS) - set(made._ids)) == 3, "a number is used once in a join"


def test_no_room_no_mark():
    with switches("marks", ALTA_OUTPOSTS="1"):
        world, known = world_with_outposts(room=M.MARK_FIRST - 1)
        made, _ = joined(world)
        look(world, 3.0)
        assert not made.marks and not world.producer.entities
        world.room_bits = M.MARK_FIRST
        look(world, 6.0)
        assert len(made.marks) == 1 and world.room_bits == M.MARK_FIRST - M.MARK_ROOM


def test_the_name_is_announced_before_it_is_used():
    with switches("name", ALTA_OUTPOSTS="1"):
        world, known = world_with_outposts()
        made, _ = joined(world)
        assert made.on == {"marks", "name"} and not producer.ANNOUNCED, "nothing is announced before there is a mark"
        look(world, 3.0)
        first = known.starter()
        assert producer.ANNOUNCED == {12650: first.name}
        mark = world.producer.entities[M.MARK_IDS[0]].ds_data(world.producer.entities[M.MARK_IDS[0]].appear_frame).told[2][0]["state"]
        assert isinstance(mark["var_values"][M.MARK_NAME], producer.Text) and mark["var_values"][M.MARK_NAME].number == 12650
        assert script_state.fitting_values(mark, M.MARK).keys() == mark["var_values"].keys()
        assert M.text_number(first.name) == 12650, "the same text keeps its number"
        assert M.text_number("") is None and M.plain("Caf\u00e9 \u2603 Store") == "Caf  Store"
        for n in range(M.TEXT_COUNT + 5):
            M.text_number(f"Place {n}")
        assert max(producer.ANNOUNCED) == 12699 and len(producer.ANNOUNCED) == 50 and M.text_number("One more") is None
        w = producer.BitWriter()
        producer.write_announced(w, producer.ANNOUNCED)
        assert w.num_bits > 0


def test_a_number_taken_by_somebody_else_is_never_used():
    with switches("name", ALTA_OUTPOSTS="1"):
        producer.ANNOUNCED[12650] = "somebody else's"
        assert M.text_number("Mine") is None


def test_the_compass():
    with switches("compass", ALTA_OUTPOSTS="1"):
        assert M.body_scripts(BODY_LIST) == BODY_LIST + ",756"
        assert M.body_scripts(BODY_LIST + ",756") == BODY_LIST + ",756" and M.body_scripts("") == ""
        assert M.body_scripts("12:c,225") == "12:c,225", "no HUD script, no compass"
        world, known = world_with_outposts()
        made, hud = joined(world)
        state = shape(M.COMPASS)
        empty = M.live_state(M.COMPASS, state)
        assert empty["branch_value"] == M.COMPASS_BITS and empty["var_values"] == {}
        look(world, 3.0)
        number = M.MARK_IDS[0]
        told = world.producer.entities[number].ds_data(world.producer.entities[number].appear_frame).told
        assert [i["script"] for i in told[2]] == [M.MARK, M.ANNOTATION, M.SEEN_BY, M.ON_COMPASS]
        assert told[2][3]["state"]["var_values"][0].items == (EntityRef(3),) and told[2][3]["state"]["branch_value"] == 0
        assert hud.version == 0 and M.live_state(M.COMPASS, state)["var_values"] == {}, "not named before a message carried it"
        deliver(world)
        look(world, 3.25)
        assert hud.version == 1
        now = M.live_state(M.COMPASS, empty)
        assert now["var_values"][M.COMPASS_TARGETS].items == (EntityRef(number),)
        assert script_state.fitting_values(now, M.COMPASS).keys() == now["var_values"].keys()
        producer.encode_ds_payload([(9, M.COMPASS, now)], producer.DS_SYNC_SIMULATED)
        look(world, 3.5)
        assert hud.version == 1, "told once"
        world.producer.remove_entity(number)             # a mark that leaves is not named any more
        look(world, 3.75)
        assert hud.version == 2 and M.live_state(M.COMPASS, now)["var_values"] == {}
        assert M.live_state(M.COMPASS, shape(M.COMPASS, producer.DS_SYNC_REMOTE)) is None, "only the Simulated layout"
        assert M.live_state(M.BANNER, shape(M.BANNER)) is None, "the banner is another step"


def test_the_banner():
    with switches("banner", ALTA_OUTPOSTS="1"):
        assert M.body_scripts(BODY_LIST) == BODY_LIST + ",857"
        world, known = world_with_outposts()
        made, hud = joined(world)
        state = shape(M.BANNER)
        look(world, 3.0)
        assert not world.producer.entities, "the banner alone makes no marks"
        assert known.found["area"] and hud.version == 0 and made.banner is None, "the area of the join is not told"
        quiet = M.live_state(M.BANNER, state)
        assert quiet["branch_value"] == 0 and quiet["var_values"] == {}
        first = known.starter()
        look(world, 4.0, first.at)                       # the player comes to the first outpost
        assert first.key in known.found["outpost"] and hud.version == 1 and made.banner is not None
        up = M.live_state(M.BANNER, quiet)
        assert up["branch_value"] == M.BANNER_BITS
        values = up["var_values"]
        assert producer.ANNOUNCED[values[M.BANNER_SUBZONE].number] == first.name
        assert values[M.BANNER_TIER] == 1.0 and values[M.BANNER_IS_SUB] is True
        assert script_state.fitting_values(up, M.BANNER).keys() == values.keys()
        producer.encode_ds_payload([(9, M.BANNER, up)], producer.DS_SYNC_SIMULATED)
        look(world, 4.0 + M.BANNER_SECONDS - 0.5, first.at)
        assert hud.version == 1 and made.banner is not None
        look(world, 4.0 + M.BANNER_SECONDS, first.at)
        assert hud.version == 2 and made.banner is None
        down = M.live_state(M.BANNER, up)
        assert down["branch_value"] == 0 and down["var_values"] == {}, "everything of the banner is set back"
        # a new area: its name and its region
        areas = known.areas
        other = next(p for p in known.outposts() if areas.at(*p.at[:2]) not in known.found["area"] and areas.at(*p.at[:2])
                     and ", " in areas.name(*p.at[:2]))
        away = (other.at[0] + other.reach + 5000.0, other.at[1])
        if areas.at(*away) == areas.at(*other.at[:2]):
            look(world, 30.0, away)
            sub, _, region = areas.name(*away).partition(", ")
            assert made.banner is not None and hud.version == 3
            values = M.live_state(M.BANNER, down)["var_values"]
            assert producer.ANNOUNCED[values[M.BANNER_SUBZONE].number] == M.plain(sub)
            assert producer.ANNOUNCED[values[M.BANNER_ZONE].number] == M.plain(region)
            assert values[M.BANNER_TIER] == float(areas.tiers[areas.at(*away)])
    with switches("banner", ALTA_OUTPOSTS="1", **{M.BITS_SWITCH: "1c0"}):
        world, known = world_with_outposts()
        made, _ = joined(world)
        look(world, 3.0)
        look(world, 4.0, known.starter().at)
        assert M.live_state(M.BANNER, shape(M.BANNER))["branch_value"] == 0x1c0


def test_what_was_found_before_the_join_is_not_told_again():
    with switches("1", ALTA_OUTPOSTS="1"):
        world, known = world_with_outposts()
        first = known.starter()
        known.restore({"seed": "622", "source": known.source, "outposts": [first.key], "areas": []})
        made, hud = joined(world)
        assert made.on == set(M.STEPS)
        look(world, 3.0)
        assert made.banner is None and not made._banners and first.key in made.marks, "a mark, but no banner"
        e = made.mark_entity(39, first, 5)
        assert world.producer.build_entity(e, 5, e.ds_data(5)).num_bits <= M.MARK_FIRST, "with name and compass too"
        assert M.body_scripts(BODY_LIST) == BODY_LIST + ",756,857"


def test_a_second_join_takes_the_first_one_out():
    with switches("marks", ALTA_OUTPOSTS="1"):
        world, known = world_with_outposts()
        one, _ = joined(world)
        two, _ = joined(world)
        assert world.life.managers == [known, two] and M.of_now() is two
        world.things = {}                                # sim.new_game: the join is over
        look(world, 3.0)
        assert not world.producer.entities and M.live_state(M.COMPASS, shape(M.COMPASS)) is None
        os.environ.pop(M.SWITCH)
        assert M.from_env(world, 3) is None and world.life.managers == [known], "switched off: the old one is taken out too"


def test_without_the_outposts_nothing_is_marked():
    with switches("1"):
        world, known = world_with_outposts()
        world.outposts = None
        made, _ = joined(world)
        assert made is None and M.live_state(M.COMPASS, shape(M.COMPASS)) is None
        assert M.body_scripts(BODY_LIST) == BODY_LIST, "without ALTA_OUTPOSTS no never-sent script goes on the body"


class hooked:
    """The three hook lines of the note, put in by hand for one test (ds/server.py is not this module's to edit):
    the body's list of scripts, the body's states when they go out again, and the start after progression.from_env."""

    def __enter__(self):
        from ds.world import downed, weapons
        self.mods, self.real = (weapons, downed), (weapons.body_scripts, downed.live_state)
        weapons.body_scripts = lambda anim, extra: M.body_scripts(self.real[0](anim, extra))

        def live_state(net, st, health):
            st = M.live_state(net, st) or st
            return self.real[1](net, st, health) or st
        downed.live_state = live_state

    def __exit__(self, *_):
        self.mods[0].body_scripts, self.mods[1].live_state = self.real


def test_in_a_whole_server():
    """Two joins' worth of what the hooks do in the real server: the scripts are on the body, the first mark goes out, the
    compass names it once a message carried it, the banner comes and goes, and nothing warns."""
    from tests.test_trade_play import Started
    bodies, real = [], producer.encode_ds_data

    def spy(instances, *args, **more):
        if any(net == 9 for _, net, _ in instances):     # the animation script: this is the player's body
            bodies.append(list(instances))
        return real(instances, *args, **more)
    kept = (M._now, dict(M._texts), dict(producer.ANNOUNCED))
    producer.encode_ds_data = spy
    try:
        with hooked(), Started(ALTA_OUTPOSTS="1", ALTA_OUTPOST_MARKS="1", ALTA_MAP="1", ALTA_MAP_ZOOM="1") as g:
            s = g.server
            body = s.body_entity_id or 3
            made = M.from_env(s.world, body, s.panels._changed)
            assert made is not None and made.on == set(M.STEPS) and made in s.world.life.managers
            assert bodies and {M.COMPASS, M.BANNER} <= {net for _, net, _ in bodies[-1]}, "both scripts are on the body"
            known = outposts.of(s.world)
            first = known.starter()
            g.play(seconds=6.0)
            number = made.marks[first.key]
            prod = s.world.producer
            assert number in prod.entities and number in prod._shown, "the mark went out in a message"
            assert producer.ANNOUNCED[12650] == first.name
            compass = [st for _, net, st in bodies[-1] if net == M.COMPASS][0]
            assert compass["branch_value"] == M.COMPASS_BITS and compass["var_values"][M.COMPASS_TARGETS].items == (EntityRef(number),)
            quiet = [st for _, net, st in bodies[-1] if net == M.BANNER][0]
            assert quiet["branch_value"] == 0 and not quiet.get("var_values")
            s.world.player_moved((first.at[0], first.at[1], first.at[2] + 100.0))
            g.play(seconds=1.5)
            assert first.key in known.found["outpost"] and made.banner is not None
            up = [st for _, net, st in bodies[-1] if net == M.BANNER][0]
            assert up["branch_value"] == M.BANNER_BITS and producer.ANNOUNCED[up["var_values"][M.BANNER_SUBZONE].number] == first.name
            g.play(seconds=M.BANNER_SECONDS + 1.0)
            down = [st for _, net, st in bodies[-1] if net == M.BANNER][0]
            assert made.banner is None and down["branch_value"] == 0 and not down["var_values"], (made.banner, made._banners, down, s.world.clock)
            assert len([n for n in prod.entities if n in M.MARK_IDS]) == 1, "found: it keeps the one mark it had"
            mine = [line for line in g.faults.lines if "MARKS" in line or "outpost_marks" in line]
            assert not mine and not s.world_errors, (mine, s.world_errors, g.faults.lines)
    finally:
        producer.encode_ds_data = real
        M._now = kept[0]
        for mine, was in ((M._texts, kept[1]), (producer.ANNOUNCED, kept[2])):
            mine.clear()
            mine.update(was)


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
                print("FAIL", name, type(ex).__name__, ex)
                traceback.print_exc()
    print("failed:", failed)
    sys.exit(1 if failed else 0)
