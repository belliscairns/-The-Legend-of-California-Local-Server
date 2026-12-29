"""The outposts and finding them (ds/world/outposts.py, data/outposts.json). Standalone: `python tests/test_outposts.py`.
Offline: no game. The last test puts the module into a whole server the way the two hook lines of the note would."""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, outposts, spawns, zones

START = spawns.COAST_SPAWN
DATA = dict(outposts.table(), outposts={}, points={}, seed=None)      # a world nobody has read: the server deals its own places
_table = outposts.table                                                # the real places of world 622: test_townsfolk.py
outposts.table = lambda path=None: DATA if path is None else _table(path)


class setting:
    def __init__(self, **values):
        self.values = values

    def __enter__(self):
        self.before = {k: os.environ.get(k) for k in self.values}
        for k, v in self.values.items():
            os.environ.pop(k, None) if v is None else os.environ.update({k: v})

    def __exit__(self, *_):
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.update({k: v})


class told:
    """What events.py was told while it is open."""

    def __enter__(self):
        self.rows = []
        # events.tell cannot take a fact called "what" yet (see outposts._discover): then it comes as "sort"
        self.listener = lambda what, facts: self.rows.append(
            (what, {"what": facts["sort"], **{k: v for k, v in facts.items() if k != "sort"}} if "sort" in facts else facts))
        events.listen(self.listener, "discover")
        return self.rows

    def __exit__(self, *_):
        events.forget(self.listener)


def made(data=None, start=START, seed="622"):
    lines = []
    return outposts.Outposts(DATA if data is None else data, zones.Zones.load(start), start, seed, lines.append), lines


def test_the_data_is_the_games():
    assert len(DATA["candidates"]) == 2953 and all(len(row) == 6 for row in DATA["candidates"])
    assert DATA["limits"]["outposts_most"] == outposts.MOST == 37
    assert DATA["discovery"]["reach"] == outposts.FOUND_WITHIN == 3000
    kinds = DATA["kinds"]
    assert len(kinds) == 8 and set(kinds) >= {"Outpost_General", "Outpost_Horse", "Outpost_Fishing"}
    assert [k for k, v in kinds.items() if 1 in v["tiers"]] == ["Outpost_General"], "only a general store stands where the danger is 1"
    for kind, facts in kinds.items():
        stands = facts["stands"]
        assert stands["vendor"]["recipe"] in ("DCR_OutpostVendor", "DCR_StableVendor", "DCR_FishingVendor"), kind
        assert "graveyard" in stands and stands["mailbox"] is None and stands["bank"] is None, kind
        assert ("job_board" in stands) == ("stagecoach" in stands) == (kind != "Outpost_Fishing"), kind
        assert isinstance(facts["icon_number"], int) and facts["map_icon"].startswith("MSDF_"), kind
    assert kinds["Outpost_Horse"]["stands"]["horse_spawners"] == 9
    assert len(DATA["names"]) >= 90 and any(n["form"] == "{0} Mercantile" for n in DATA["names"])
    placed = DATA["placed"]
    assert placed["seed"] == 622 and sum(placed["outposts"].values()) == 38 and placed["outposts"]["Outpost_General"] == 8
    assert not DATA["outposts"] or DATA["seed"] is not None, "real places always carry the world's number"
    # the shopkeeper's spot in the data file is the one people.py already uses
    posts = json.loads((zones.DATA / "people.json").read_text(encoding="utf-8"))["posts"]
    for kind, rows in posts.items():
        assert [round(v) for v in rows[0][1:5]] == [round(v) for v in kinds[kind]["stands"]["vendor"]["at"]], kind


def test_off_without_the_switch():
    class World:
        start, life, player = START, None, None
    with setting(ALTA_OUTPOSTS=None):
        assert not outposts.wanted() and outposts.from_env(World) is None
        assert World.life is None and not hasattr(World, "outposts")
        assert outposts.with_shopkeepers("doe+@600", START) == "doe+@600" and outposts.state(World) is None

        class Ds:
            world = World
        assert outposts.command(Ds) == outposts.OFF
    with setting(ALTA_OUTPOSTS="1", ALTA_OUTPOST_KEEPERS=None):
        assert outposts.with_shopkeepers("doe+@600", START) == "doe+@600", "the keepers have a switch of their own"


def test_the_servers_own_outposts():
    one, _ = made()
    two, _ = made()
    assert one.source == "own" and [p.key for p in one.places] == [p.key for p in two.places], "the same world, the same outposts"
    assert [p.name for p in one.places] == [p.name for p in two.places] and len({p.name for p in one.places}) == len(one.places)
    assert len(one.places) == 38 and all(p.what == "outpost" and p.source == "own" for p in one.places)
    candidates = {(row[0], row[1]) for row in DATA["candidates"]}
    assert all((round(p.at[0]), round(p.at[1])) in candidates for p in one.places), "only places the game's table names"
    counts = {}
    for p in one.places:
        counts[p.kind] = counts.get(p.kind, 0) + 1
        assert p.tier in (1, 2, 3, 4) and (p.tier in DATA["kinds"][p.kind]["tiers"] or not DATA["kinds"][p.kind]["tiers"]), p
        assert outposts.FOUND_WITHIN < p.reach < 6000 and "{" not in p.name
    assert counts == DATA["placed"]["outposts"]
    first = one.starter()
    assert first.kind == "Outpost_General" and first.tier == 1
    assert 300 < math.dist(first.at[:2], START[:2]) / 100 < 320, "the 311 m the earlier notes measured"
    assert first is one.nearest(*START[:2])
    assert min(math.dist(a.at[:2], b.at[:2]) for a in one.places for b in one.places if a is not b) >= 60_000
    other, _ = made(seed="7")
    assert [p.key for p in other.places] != [p.key for p in one.places] and other.starter().key != "" and len(other.places) == 37, \
        "another world's number: another dealing, and without a log of it the game's most (37 general stores)"


def test_words():
    assert outposts.way((0, 0), (100, 0)) == "east" and outposts.way((0, 0), (0, 100)) == "south"
    assert outposts.way((0, 0), (-100, -100)) == "north-west" and outposts.way((0, 0), (100, -100)) == "north-east"
    assert outposts.far((0, 0), (31_100, 0)) == "311 m" and outposts.far((0, 0), (250_000, 0)) == "2.5 km"


def test_finding():
    one, lines = made()
    first = one.starter()
    with told() as rows:
        one.step(0.0, *START[:2])
        assert [r[1]["what"] for r in rows] == ["area"], "the area the player starts in is found at once, without a line"
        assert rows[0][1]["tier"] == 1 and rows[0][1]["name"] and not lines
        one.step(outposts.HELLO_AFTER + 1, *START[:2])
        assert len(lines) == 1 and first.name in lines[0] and "311 m to the north-west" in lines[0], lines
        one.step(20.0, first.at[0] + first.reach + 100, first.at[1])
        assert len(rows) == 1 or all(r[1]["what"] == "area" for r in rows), "outside its reach nothing is found"
        before = len(rows)
        one.step(21.0, first.at[0] + first.reach - 100, first.at[1])
        new = [r[1] for r in rows[before:] if r[1]["what"] == "outpost"]
        assert len(new) == 1 and new[0] == {"what": "outpost", "name": first.name, "kind": first.kind, "tier": 1, "place": first.at}
        assert lines[-1] == f"Discovered {first.name}: general store. Outposts found: 1 of 38.", lines
        many = len(rows), len(lines)
        for clock in (22.0, 23.0):
            one.step(clock, *first.at[:2])
        assert (len(rows), len(lines)) == many, "found once"
    assert one.found["outpost"] == [first.key] and one.found["area"]
    # another area: told, and said by this module when zones.py's border is not there to say it
    far_one = max(one.places, key=lambda p: math.dist(p.at[:2], START[:2]))
    with told() as rows:
        one.step(30.0, *far_one.at[:2])
        assert {r[1]["what"] for r in rows} == {"area", "outpost"}
        assert any(line.startswith("Discovered ") and "Areas found: " in line for line in lines[-2:]), lines[-2:]

    class Border:
        pass

    class World:
        class life:
            managers = [Border()]
    one.world = World
    said = len(lines)
    third = next(p for p in one.places if one.areas.at(*p.at[:2]) not in one.found["area"])
    with told() as rows:
        one.step(40.0, third.at[0] + third.reach + 500, third.at[1])
        area = [r for r in rows if r[1]["what"] == "area"]
        assert (len(area) == 1 and len(lines) == said) or not area, "with the border on, the area is told and not said twice"


def test_a_listener_that_fails_stops_nothing():
    one, lines = made()

    def broken(what, facts):
        raise RuntimeError("a counting fault")
    events.listen(broken, "discover")
    try:
        one.step(0.0, *one.starter().at[:2])
    finally:
        events.forget(broken)
    assert one.found["outpost"] and lines


def test_saving():
    one, _ = made()
    first = one.starter()
    one.step(0.0, *first.at[:2])
    kept = json.loads(json.dumps(one.state()))
    assert kept == {"version": 1, "seed": "622", "source": "own", "outposts": [first.key], "points": [], "areas": one.found["area"]}
    two, lines = made()
    with told() as rows:
        two.restore(kept)
        assert two.found == one.found and not rows and not lines, "what was found before is not found again"
        two.step(0.0, *first.at[:2])
        two.step(outposts.HELLO_AFTER + 1, *first.at[:2])
        assert not rows and not lines
    three, _ = made()
    for bad in (None, [], {"seed": "7", "outposts": [first.key]}, {"seed": "622", "outposts": ["Outpost_General@1,2", 5], "areas": ["x", 999]},
                {"seed": "622", "source": "read", "outposts": [first.key]}):
        three.restore(bad)
        assert three.found == {"outpost": [], "poi": [], "area": []}, bad


def test_the_command():
    one, _ = made()
    first = one.starter()
    said = one.answer("", *START[:2])
    assert said.startswith(f"The nearest outpost: {first.name} (general store, danger 1 of 4), 311 m to the north-west; not found yet.")
    assert "own trading place" in said
    assert "stables" in one.answer("stables", *START[:2]) and "no outpost of the kind 'bank'" in one.answer("bank", *START[:2])
    assert one.answer("list", *START[:2]).startswith("Outposts found: 0 of 38. Areas found: 0 of 56.")
    one.step(0.0, *first.at[:2])
    assert "you have been there" in one.answer("", *first.at[:2])
    assert first.name not in one.answer("new", *first.at[:2]) and "not found yet" in one.answer("new", *first.at[:2])
    assert first.name in one.answer("list", *START[:2]) and "/outpost new" in one.answer("help", 0, 0)
    empty, _ = made(data={"kinds": {}})
    assert empty.answer("", 0, 0).startswith("No outposts are known") and empty.starter() is None
    empty.step(0.0, *START[:2])
    empty.step(100.0, *START[:2])


def test_places_read_from_a_running_game():
    data = dict(DATA, seed=622, outposts={"Outpost_General": [[START[0] + 40_000, START[1], 250.0, 90.0]],
                                          "Outpost_Horse": [[START[0], START[1] - 90_000, 120.0, 0.0]]},
                points={"Prison": [[START[0] - 50_000, START[1], 10.0, 0.0]]})
    one, lines = made(data)
    assert one.source == "read" and len(one.outposts()) == 2 and len(one.places) == 3
    general = one.nearest(*START[:2])
    assert general.kind == "Outpost_General" and general.at == (START[0] + 40_000, START[1], 250.0)
    said = one.answer("", *START[:2])
    assert "400 m to the east" in said and "own trading place" not in said
    # the shopkeeper stands where the game's own list puts him in that kind of outpost, turned with the outpost
    (key, at, yaw, place), = one.keepers(1)
    dx, dy, dz, turn = DATA["kinds"]["Outpost_General"]["stands"]["vendor"]["at"]
    assert key == "vendor_outpost" and place is general
    assert math.dist(at, (general.at[0] - dy, general.at[1] + dx, 250.0 + dz)) < 1.0 and abs(yaw - (turn + 90.0)) < 0.1
    text = one.spawn_text(2)
    rows = [spawns.parse_spawns(item, START)[0] for item in spawns.split_spawns(text)]
    assert [r.recipe for r in rows] == ["outpost_vendor", "stable_vendor"], "the names spawns.py knows them by"
    assert math.dist(rows[0].location[:2], at[:2]) < 1.0, (rows[0].location, at)
    with told() as told_rows:
        one.step(0.0, START[0] - 50_000, START[1])
        assert [r[1]["what"] for r in told_rows if r[1]["what"] != "area"] == ["poi"]
        assert lines[-1].startswith("Discovered Prison") and "Places found: 1 of 1" in lines[-1], lines
    other, _ = made(data, seed="7")
    assert other.source == "own", "places of world 622 are of no use in world 7"
    with setting(ALTA_OUTPOSTS="1", ALTA_OUTPOST_KEEPERS="1"):
        added = outposts.with_shopkeepers("doe+@600", START)
        assert added.startswith("doe+@600|vendor_outpost+@") and outposts.with_shopkeepers("", START).startswith("vendor_outpost+@")
        own = spawns.parse_spawns(outposts.with_shopkeepers("none", START), START)[0]
        assert own.recipe == "outpost_vendor" and 250 < math.dist(own.location[:2], START[:2]) / 100 < 340


def test_in_a_whole_server():
    from tests.test_trade_play import Started
    with Started(ALTA_OUTPOSTS="1") as g:
        s = g.server
        assert outposts.of(s.world) is not None, "ds/server.py starts it through progression.py since 23 Dec"
        one = outposts.from_env(s.world, s.panels.chat)             # once more by hand: the one before is taken out
        assert one is not None and one in s.world.life.managers and outposts.of(s.world) is one
        heard, to_chat = [], one.say                                # the chat box takes each line out again as it sends it
        one.say = lambda text: (heard.append(text), to_chat(text))
        with told() as rows:
            g.play(seconds=outposts.HELLO_AFTER + 4)       # the world looks after its managers from second 3
            assert any("The nearest outpost: " in line for line in heard), heard
            assert [r[1]["what"] for r in rows] == ["area"], rows
            first = one.starter()
            assert "not found yet" in outposts.command(s)
            s.world.player_moved((first.at[0], first.at[1], first.at[2] + 100.0))
            g.play(seconds=1.0)
            assert [r[1]["name"] for r in rows if r[1]["what"] == "outpost"] == [first.name]
            assert any(line.startswith(f"Discovered {first.name}") for line in heard), heard
            assert "you have been there" in outposts.command(s)
        kept = outposts.state(s.world)
        assert kept["outposts"] == [first.key]
        outposts.restore(s.world, {"seed": "622", "source": "own", "outposts": [], "areas": []})
        assert outposts.state(s.world)["outposts"] == []
        assert not g.faults.lines, g.faults.lines


# --- added by the reviewer (review-outposts-and-discovery) ---------------------------------
def test_where_the_danger_is_1_only_a_general_store_stands():
    """The stables have NO list of tiers in the game's data (STUI_EOutpostType_Stables): the dealing took that for "anywhere"
    and put two stables where the danger is 1, against the one rule that was READ."""
    assert DATA["kinds"]["Outpost_Horse"]["tiers"] == [], "if the game's data now gives the stables tiers, look at the rule again"
    for seed in ("622", "7", "1234"):
        one, _ = made(seed=seed)
        wrong = [(p.name, p.kind) for p in one.places if p.tier == 1 and p.kind != "Outpost_General"]
        assert not wrong, (seed, wrong)
        assert all(p.tier != 1 or 1 in DATA["kinds"][p.kind]["tiers"] for p in one.places)
    one, _ = made()
    counts = {}
    for p in one.places:
        counts[p.kind] = counts.get(p.kind, 0) + 1
    assert counts == DATA["placed"]["outposts"], "still as many of each kind as the game placed"


def test_a_join_after_a_save_tells_nothing_twice():
    """The order that matters for persistence.py: the saved list must be given back AFTER from_env made this join's outposts.
    Given back before (where Keeper._give_back runs, long before the world is ready) there is nothing to take it, and then
    every outpost is found, told and said a second time: a challenge would count it twice."""
    class World:
        start, life, player = START, object(), None            # a life that is there already: none is made
    World.life = type("Life", (), {"managers": []})()
    with setting(ALTA_OUTPOSTS="1"):
        first = outposts.from_env(World)
        place = first.starter()
        first.step(0.0, *place.at[:2])
        kept = json.loads(json.dumps(outposts.state(World)))
        assert kept["outposts"] == [place.key]
        # the next join in the same run: a new game, the life is new, world.outposts is still the old one until from_env
        World.life = type("Life", (), {"managers": []})()
        second = outposts.from_env(World)
        assert second is not first and outposts.of(World) is second and World.life.managers == [second]
        assert outposts.state(World)["outposts"] == [], "new until the saved list is given back"
        with told() as rows:
            outposts.restore(World, kept)                      # after from_env: right
            second.step(0.0, *place.at[:2])
            second.step(outposts.HELLO_AFTER + 1, *place.at[:2])
            assert not rows, rows
        assert outposts.state(World) == kept
    # and the wrong order, as a warning: before from_env nothing is taken
    class Other:
        start, life, player = START, type("Life", (), {"managers": []})(), None
    outposts.restore(Other, kept)
    assert outposts.state(Other) is None
    with setting(ALTA_OUTPOSTS="1"):
        third = outposts.from_env(Other)
        with told() as rows:
            third.step(0.0, *place.at[:2])
            assert [r[1]["what"] for r in rows].count("outpost") == 1, "given back too early, it is found again"


def test_a_damaged_save_never_raises():
    one, _ = made()
    first = one.starter()
    for bad in ({"seed": "622", "outposts": 5, "points": "abc", "areas": 7}, {"seed": "622", "areas": [True, 1.0, None, [1]]},
                {"seed": 622, "source": "own", "outposts": {first.key: 1}, "areas": {"1": 2}}, {"outposts": first.key}):
        one.restore(bad)
        assert one.found == {"outpost": [], "poi": [], "area": []}, bad
    one.restore({"seed": 622, "source": "own", "outposts": [first.key, first.key], "areas": []})
    assert one.found["outpost"] == [first.key], "a number for the seed is as good as its text, and nothing counts twice"
    json.dumps(one.state())


def test_the_tool_reads_what_it_says():
    """The data file's mailbox and bank are looked for (they were written as "none" without looking), and the world's number
    of the counted levels is the log's own line."""
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "emulator_out/swarm4/progression/make_outposts.py"
    spec = importlib.util.spec_from_file_location("make_outposts", path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    rows = [["/Game/X/DCR_OutpostVendor.DCR_OutpostVendor", 1.0, 2.0, 3.0, 4.0], ["/Game/X/DCR_Mailbox_Tier1.DCR_Mailbox_Tier1", 5.0, 6.0, 7.0, 8.0]]
    stands = tool.stands(rows)
    assert stands["mailbox"] == {"recipe": "DCR_Mailbox_Tier1", "at": [5.0, 6.0, 7.0, 8.0]} and stands["bank"] is None
    assert stands["vendor"]["recipe"] == "DCR_OutpostVendor"
    placements = json.loads(tool.PLACEMENTS.read_text(encoding="utf-8"))
    for kind in tool.KIND_TYPE:
        assert tool.stands(placements[kind]) == DATA["kinds"][kind]["stands"], kind


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
