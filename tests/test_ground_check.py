"""tools/ground_check.py, the yardstick for the ground (28 December 2026, swarm 18): the frozen file of the player's feet holds places and
nothing private, today's 8 m land gives the numbers the judge of the ground plan measured (outside sites n=3981, median 6.57, 90% 31.45,
worst 157.0), a worse ground ends with an error, and who is judged. No game, no live server. `python tests/test_ground_check.py`"""
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import ground_check as G  # noqa: E402

# MEASURED 28 December 2026, with the start file's switches: of the 12 kinds of site the player walked in, the server says it knows the height
# of these 8 (true_ground.Ground.sure), and of the 4 others the walls only. When a kind gets its height (the plan's step 9) it moves from
# the second list to the first, and its numbers are frozen anew: python tools/ground_check.py --fine off --ground low --freeze
KNOWN = ("LumberYard", "AbandonedMine", "Saloon", "Stable", "Outpost_Woodworking", "Barn", "Hacienda", "GeneralStore")
WALLS_ONLY = ("CottageC", "ShipwreckC", "WesternHouseD", "WesternHouseB")


_land: list = []


def old_land():
    """The 8 m land, also once the fine land is the default (ALTA_FINE_GROUND is the plan's switch for it)."""
    if not _land:
        from tests.support import with_env
        from ds.world import terrain
        land = with_env(terrain.land, ALTA_FINE_GROUND="0")
        assert type(land) is terrain.Terrain, "data/terrain_map.bin is not here, or ALTA_FINE_GROUND=0 does not give the 8 m map"
        _land.append(land)
    return _land[0]


def lifted(x, y):
    """A ground 40 too high everywhere: for --ground tests.test_ground_check:lifted."""
    z = old_land().at(x, y)
    return None if z is None else z + 40.0


def said(*words):
    """(the exit code, what was printed) of the tool."""
    lines = []
    return G.main(list(words), out=lines.append), "\n".join(lines)


def row(text, name):
    """The numbers of one group's line of the print: n, median, 90%, 99%, worst, within 5."""
    found = re.search(r"^  " + re.escape(name) + r" +n=(\d+) +median +([\d.]+) +90% +([\d.]+) +99% +([\d.]+) +worst +([\d.]+) +within 5: +([\d.]+)%", text, re.M)
    assert found, (name, text)
    return (int(found.group(1)),) + tuple(float(v) for v in found.groups()[1:])


# --- the file of places ---
def test_the_file_holds_places_runs_and_how_they_were_recorded_and_nothing_private():
    rows = G.places()
    kinds = G.site_kinds()
    assert kinds and len(kinds) == 102, "data/poi_places.json: the kinds of site of world 622"
    assert G.vet(rows, kinds) == []
    assert len(rows) == 6112 and sum(r["how"] == "stand" for r in rows) == 377 and sum(r["how"] == "walk" for r in rows) == 5735
    assert sorted({r["run"] for r in rows}) == ["respond-20261226-232043", "respond-20261227-001255", "respond-20261228-044502",
                                                "respond-20261228-044639", "respond-20261228-154851"]
    words = {v for r in rows for v in r.values() if isinstance(v, str)}              # every text in the whole file
    assert words <= {r["run"] for r in rows} | set(G.HOWS) | set(G.REGIONS) | kinds, words
    assert {k for r in rows for k in r} <= set(G.KEYS)
    raw = G.TRUTH.read_text(encoding="utf-8")
    assert "@" not in raw and not re.search(r"(?i)token|account|player|name|steam|mail|password|[0-9a-f]{16}", raw)
    assert all(v is not None for r in rows for v in r.values())


def test_vet_refuses_what_is_not_a_place():
    good = {"x": -1.0, "y": 2.0, "z": 3.5, "run": "respond-20261228-154851", "how": "walk", "t": 1.0, "region": "near", "place": "Barn",
            "outside_m": 12, "built": False, "slope": 3.0}
    assert G.vet([good], {"Barn"}) == [] and G.vet([good]) == []
    for change in ({"player": "somebody"}, {"account": 12345}, {"run": "respond-20261228-154851 of somebody"}, {"run": "C:/Users/x/logs"},
                   {"how": "ride"}, {"region": "town"}, {"place": "Somebody's house"}, {"x": "here"}, {"z": math.nan}, {"built": 1},
                   {"x": 2_000_000.0}, {"reports": 2.5}, {"place": None, "region": "place"}):
        bad = {**good, **change}
        if change.get("place", 0) is None:
            del bad["place"]
        assert G.vet([bad], {"Barn"}), change
    assert G.vet([{k: v for k, v in good.items() if k != "slope"}]), "a line without its slope"
    assert G.vet([{**good, "place": "Saloon"}], {"Barn"}) and not G.vet([{**good, "place": "Saloon"}]), "a kind the server's data does not name"
    assert G.vet([good, {**good, "token": "x"}])[0].startswith("line 2:")


def test_take_checks_before_it_writes_and_leaves_out_what_is_not_kept():
    line = {"x": -331456.1, "y": -125342.4, "z": 5037.8, "run": "respond-20261226-232043", "how": "stand", "t": 84131.72, "secs": 14.64,
            "reports": 55, "first_person": True, "pitch": -13.7, "zspread": 0.5, "map": 5030.1, "err": -7.7, "low": 5030.1, "built": False,
            "slope": 7.9, "rough": 111.9, "region": "wild", "sure": 0.9, "speed": None, "place": None}
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder) / "truth.jsonl", Path(folder) / "kept.jsonl"
        source.write_text(json.dumps(line) + "\n" + json.dumps({**line, "how": "walk", "speed": 300}) + "\n", encoding="utf-8")
        told = G.take(source, target)
        kept = G.places(target)
        assert len(kept) == 2 and "2 places of 1 runs" in told and "map (2)" in told and "first_person (2)" in told
        assert set(kept[0]) == {"x", "y", "z", "run", "how", "t", "secs", "reports", "zspread", "region", "built", "slope"}
        assert kept[1]["speed"] == 300 and "speed" not in kept[0]
        source.write_text(json.dumps(line) + "\n" + json.dumps({**line, "run": "respond of somebody"}) + "\n", encoding="utf-8")
        target.unlink()
        try:
            G.take(source, target)
        except ValueError as ex:
            assert "line 2" in str(ex)
        else:
            raise AssertionError("a line with another text as its run was taken")
        assert not target.exists(), "something was written although a line was wrong"


# --- the measuring ---
def test_a_percentage_value_is_an_entry_of_the_list_as_in_the_judges_script():
    values = [float(n) for n in range(1, 11)]
    assert (G.rank(values, .5), G.rank(values, .9), G.rank(values, .99), G.rank(values, 0)) == (6.0, 10.0, 10.0, 1.0)
    assert G.rank([7.0], .5) == 7.0
    line = G.spread([-3.0, 1.0, None, 4.0, -10.0])
    assert (line.n, line.silent, line.median, line.worst, line.within, line.lean) == (5, 1, 4.0, 10.0, 75.0, 1.0)
    assert G.spread([None, None]).silent == 2 and math.isnan(G.spread([None]).median)


def test_worse_is_more_than_the_slack_above_one_frozen_number():
    frozen = (100, 6.0, 30.0, 150.0)
    line = lambda median, p90, worst, n=100, silent=0: G.Line(n, silent, median, p90, 0.0, worst, 0.0, 0.0)
    assert G.verdict(line(6.0, 30.0, 150.0), frozen) == "same"
    assert G.verdict(line(6.9, 30.9, 150.9), frozen) == "no worse"                   # within the slack of a centimetre
    assert G.verdict(line(0.1, 0.7, 104.7), frozen) == "better"
    assert G.verdict(line(0.1, 0.7, 151.1), frozen) == "WORSE"                       # one number is enough
    assert G.verdict(line(7.1, 30.0, 150.0), frozen) == "WORSE" and G.verdict(line(6.0, 31.1, 150.0), frozen) == "WORSE"
    assert G.verdict(line(6.0, 30.0, 150.0, n=99), frozen) == "OTHER PLACES"
    assert G.verdict(line(6.0, 30.0, 150.0, silent=1), frozen) == "NO ANSWER"
    assert G.verdict(line(6.0, 30.0, 150.0), None) == "NOT FROZEN"
    assert G.SLACK == 1.0


def test_who_is_judged():
    assert G.unjudged(G.OUTSIDE, G.NATURAL, None) == "" and G.unjudged(G.OUTSIDE, G.LAYERS, None) == ""
    assert G.unjudged(G.MIXED, G.LAYERS, [True]) and G.unjudged(G.MIXED, G.NATURAL, None)
    assert G.unjudged(G.KIND, G.NATURAL, [True, True]), "the land alone is not judged inside a site"
    assert G.unjudged(G.KIND, G.LAYERS, [True, True]) == ""
    assert "does not know" in G.unjudged(G.KIND, G.LAYERS, [False, False])
    assert "1 of 2" in G.unjudged(G.KIND, G.LAYERS, [True, False])
    assert G.unjudged(G.KIND, G.LAYERS, None), "nobody said what the server knows: no kind is judged"


def test_the_groups_are_those_of_the_frozen_numbers():
    made = G.groups(G.places())
    names = [name for name, _, _ in made]
    assert names[:9] == ["outside sites", "wild land", "near a site", "standing only", "beach", "steep", "inside sites",
                         "inside sites, open ground", "inside sites, built on"]
    assert sorted(names[9:]) == sorted("inside " + kind for kind in KNOWN + WALLS_ONLY)
    for against in (G.NATURAL, G.LAYERS):
        assert list(G.FROZEN[against]) == names, against
        assert [G.FROZEN[against][name][0] for name, _, _ in made] == [len(numbers) for _, _, numbers in made], against
    sizes = {name: len(numbers) for name, _, numbers in made}
    assert (sizes["outside sites"], sizes["wild land"], sizes["near a site"], sizes["standing only"], sizes["beach"], sizes["steep"],
            sizes["inside sites"]) == (3981, 2716, 1265, 241, 259, 369, 2131)
    assert sizes["wild land"] + sizes["near a site"] == sizes["outside sites"] and sizes["outside sites"] + sizes["inside sites"] == 6112
    assert sizes["inside sites, open ground"] + sizes["inside sites, built on"] == sizes["inside sites"]
    assert sum(sizes["inside " + kind] for kind in KNOWN + WALLS_ONLY) == sizes["inside sites, open ground"]
    assert G.FROZEN[G.NATURAL]["outside sites"][:3] == (3981, 6.57, 31.45) and round(G.FROZEN[G.NATURAL]["outside sites"][3], 1) == 157.0


# --- with the server's own land ---
def test_todays_land_gives_the_numbers_of_the_plan():
    """Done when (the plan's step 1): outside sites n=3981, median 6.57, 90% 31.45, worst 157.0; the judge's other numbers beside them."""
    code, text = said("--fine", "off")
    assert code == 0, text
    assert "land     : ds.world.terrain.Terrain, one height every 8 m" in text and "NO JUDGED GROUP IS WORSE" in text and "WORSE AND NOT JUDGED" not in text
    assert row(text, "outside sites") == (3981, 6.57, 31.45, 86.88, 157.0, 42.6)
    assert row(text, "standing only") == (241, 6.45, 30.20, 75.51, 111.2, 41.1)
    assert row(text, "beach")[0] == 259 and row(text, "beach")[4] == 5.2             # READ in the research: worst 5.2 on the beach
    assert "(6 groups judged, 15 only printed)" in text
    for kind in KNOWN + WALLS_ONLY:
        assert re.search(r"inside " + kind + r" .*not judged: the land alone knows no site", text), kind


def test_the_land_with_the_sites_over_it_is_as_frozen_and_only_what_the_server_knows_is_judged():
    code, text = said("--fine", "off", "--ground", "low")
    assert code == 0, text
    assert "ALTA_PLACE_GROUND=1, ALTA_GROUND_SPOTS=1" in text, "the start file's switches for the sites' ground"
    for kind in KNOWN:
        assert re.search(r"inside " + kind + r" .*  same$", text, re.M), kind
    for kind in WALLS_ONLY:
        assert re.search(r"inside " + kind + r" .*not judged: the server does not know this kind's height", text), kind
    assert row(text, "inside LumberYard")[:3] == (414, 4.85, 19.32) and row(text, "inside Outpost_Woodworking")[:3] == (69, 2.30, 12.68)
    assert "(14 groups judged, 7 only printed)" in text
    # MEASURED: without the two switches the open ground of the 8 known kinds is the same (it comes from data/settlement_ground.json and the
    # outposts), and of a kind without a picture the server then takes only 20 m round the middle as not known: said, and not judged
    code, text = said("--fine", "off", "--ground", "low", "--switches", "here", "--set", "ALTA_PLACE_GROUND=0", "--set", "ALTA_GROUND_SPOTS=0")
    assert code == 0 and "those of this process" in text and "ALTA_PLACE_GROUND=0, ALTA_GROUND_SPOTS=0" in text, text
    assert re.search(r"inside CottageC .*not judged: the server knows the height at \d+ of 139 places only", text)
    assert "(14 groups judged, 7 only printed, 2 of those worse: see above)" in text, "the two mixed groups with a house or wall in them"
    # another world: the server lays no site at all and says it knows the ground everywhere. Then every kind is judged, and is worse
    code, text = said("--fine", "off", "--ground", "low", "--set", "ALTA_WORLD_SEED=1")
    assert code == 1 and "ALTA_WORLD_SEED=1" in text and "THIS GROUND DOES NOT PASS (" in text, text
    assert "\n  inside LumberYard: median 339.47 against the frozen 4.85" in text and "\n  inside Outpost_Woodworking: median 166.21 against the frozen 2.30" in text
    assert "outside sites: " not in text.split("THIS GROUND DOES NOT PASS")[1], "outside sites it is the same land"


def test_a_worse_ground_ends_with_an_error():
    land = old_land()
    lines, faults = G.check(lifted, G.NATURAL)
    assert [fault.split(":")[0] for fault in faults] == ["outside sites", "wild land", "near a site", "standing only", "beach", "steep"], faults
    assert faults[0] == "outside sites: median 39.73 against the frozen 6.57, 90% 59.13 against the frozen 31.45, worst 159.63 against the frozen 156.99"
    code, text = said("--fine", "off", "--ground", "tests.test_ground_check:lifted", "--against", "natural")
    assert code == 1 and "THIS GROUND DOES NOT PASS (" in text and "\n  beach: " in text and "NO JUDGED GROUP IS WORSE" not in text
    # held against the numbers with the sites, with nobody asked what the server knows: only the six outside are judged
    lines, faults = G.check(lifted, G.LAYERS)
    assert len(faults) == 6 and sum(1 for *_, why in lines if not why) == 6
    # a ground that has no answer somewhere is not good either
    lines, faults = G.check(lambda x, y: None if x < -330000 else land.at(x, y), G.NATURAL)
    assert any("has no answer at" in fault for fault in faults), faults
    # today's land does not pass the gate of the fine land
    code, text = said("--fine", "off", "--gate")
    assert code == 1 and "the gate: wild land, median 6.86, at most 0.2 is asked" in text and "the gate: standing only, worst 111.21, at most 5 is asked" in text
    # the same ground is no worse than itself, and a ground a hair's breadth higher is within the slack
    assert G.check(land.at, G.NATURAL)[1] == [] and G.check(lambda x, y: land.at(x, y) + 0.5, G.NATURAL)[1] == []


def test_the_fine_land_is_never_said_where_the_8_m_map_was_measured():
    from ds.world import terrain
    code, text = said("--fine", "on")
    assert code == 0 and "land     : ds.world.terrain.FineTerrain, one height every metre" in text and "known at all 6112 places" in text, text
    kept = list(terrain._land)
    try:                                                 # the files of the metres are not here
        terrain._land[:] = [old_land(), None]
        code, text = said("--fine", "on")
        assert code == 2 and "the fine land is not in this server, or its files" in text and "median" not in text
        # and without the northern 7 rows of tiles: where the 8 m map answered instead is said, and it does not pass the gate
        terrain._land[:] = [old_land()]
        fine = terrain.FineTerrain.over(old_land())
        fine._where[:7 * 16] = [None] * (7 * 16)
        terrain._land.append(fine)
        code, text = said("--fine", "on", "--gate")
        assert code == 1 and re.search(r"NOT KNOWN at \d+ of the 6112 places, the 8 m map answered there", text), text
    finally:
        terrain._land[:] = kept
    code, text = said("--ground", "nothing")
    assert code == 2 and "module:function" in text
    code, text = said("--ground", "ds.world.terrain:land")
    assert code == 2 and "--against" in text
    code, text = said("--set", "PLACE_GROUND")
    assert code == 2 and "ALTA_NAME=VALUE" in text
    code, text = said("--truth", os.path.join(os.path.dirname(__file__), "no_such_file.jsonl"))
    assert code == 2 and "cannot be read" in text


def test_a_ground_file_no_feet_were_on_is_missed_too():
    """The feet lie in 9 of the 256 tiles, in the files 05 to 08: with the other 12 files away every number is the same (the review of 29
    December 2026 measured it, and the gate was met). So the tiles themselves are asked for."""
    from ds.world import terrain
    walked = {(math.floor((r["y"] + 816000.0) / 102400.0), math.floor((r["x"] + 816000.0) / 102400.0)) for r in G.places()}
    assert len(walked) == 9 and {row for row, _ in walked} == {5, 6, 7, 8}, walked
    kept = list(terrain._land)

    def told(change, *words):
        fine = terrain.FineTerrain.over(old_land())
        change(fine)
        terrain._land[:] = [old_land(), fine]
        return said("--fine", "on", *words)

    def without(fine):
        for row in (0, 1, 2, 3, 4, 9, 10, 11, 12, 13, 14, 15):
            fine._where[row * 16:(row + 1) * 16] = [None] * 16

    def damaged(fine):                                   # one tile of land whose stream is not one: the head of the file is good
        n = next(n for n in range(12 * 16, 13 * 16) if type(fine._where[n]) is tuple)
        fine._where[n] = fine._where[n][0] + 7, fine._where[n][1] - 7
    try:
        for ground in ("map", "low"):
            code, text = told(without, "--gate", "--ground", ground)
            assert "known at all 6112 places" in text and row(text, "outside sites")[1] == 0.08, "the numbers do not show it"
            assert code == 1 and "THIS GROUND DOES NOT PASS (1)" in text and "the gate is met" not in text, text
            assert "192 of the 256 tiles of the 1 m ground are not known" in text and "ground_1m_12.bin (all 16)" in text and "ground_1m_05" not in text
        code, text = told(without)
        assert code == 1 and "the fine land is not whole" in text, "without --gate too"
        code, text = told(damaged, "--gate")
        assert code == 1 and "1 of the 256 tiles of the 1 m ground are not known, the 8 m map answers there: ground_1m_12.bin (1)" in text, text
    finally:
        terrain._land[:] = kept
    assert G.tiles_not_known(old_land()) == [], "the 8 m map has no tiles to miss"


def test_what_is_worse_and_not_judged_is_named_at_the_end():
    code, text = said("--fine", "on", "--ground", "low")
    named = text.split("WORSE AND NOT JUDGED (6;")[1].split("NO JUDGED GROUP IS WORSE")[0]
    assert code == 0 and "\n  inside CottageC: 90% 205.49 against the frozen 147.35, worst 252.34 against the frozen 177.97\n" in named, text
    assert all("\n  inside " + kind + ": " in named for kind in WALLS_ONLY) and not any("inside " + kind + ":" in named for kind in KNOWN), named
    assert "(14 groups judged, 7 only printed, 6 of those worse: see above)." in text
    # what fails is not said a second time as what does not
    lines, faults = G.check(lifted, G.NATURAL)
    assert len(faults) == 6 and not any(one.split(":")[0] in {f.split(":")[0] for f in faults} for one in G.worse_unjudged(lines))


def test_the_fine_land_meets_the_gate_and_no_judged_group_is_worse():
    """Done when (the plan's step 4): wild land median at most 0.2, standing places all within 5, no group worse than the frozen numbers."""
    code, text = said("--fine", "on", "--gate")
    assert code == 0 and "and the gate is met" in text and "all 256 tiles can be read" in text, text
    assert row(text, "outside sites") == (3981, 0.08, 0.68, 22.69, 104.7, 97.2)      # the judge's numbers for a cell as two triangles
    assert row(text, "wild land")[:3] == (2716, 0.08, 0.88) and row(text, "standing only") == (241, 0.03, 0.12, 1.95, 4.8, 100.0)
    code, text = said("--fine", "on", "--ground", "low")
    assert code == 0 and "(14 groups judged, 7 only printed" in text, text
    code, text = said("--fine", "on", "--ground", "smooth")
    assert code == 0 and row(text, "beach")[4] == 0.9, "nothing is bent any more: with the 8 m map the worst of the beach is 14.6"


def test_the_switches_are_the_start_files_and_this_process_keeps_its_own():
    with tempfile.TemporaryDirectory() as folder:
        server = Path(folder)
        (server / "switches").mkdir()
        (server / "run_server.bat").write_text('@echo off\nREM set "ALTA_NOT=1"\ncall "%~dp0switches\\one.bat"\ncall "%~dp0switches\\two.bat"\n'
                                               'if not defined ALTA_SAVE set "ALTA_SAVE=1"\ncall "%~dp0switches\\not_there.bat"\n', encoding="utf-8")
        (server / "switches" / "one.bat").write_text('set "ALTA_A=1"\nset "ALTA_B=old"\nREM set "ALTA_C=1"\nset "ALTA_GAME_EXE=C:\\x"\n', encoding="utf-8")
        (server / "switches" / "two.bat").write_text('set "ALTA_B=new"\ncall "%~dp0three.bat"\nset "ALTA_D=kinds,out"\n', encoding="utf-8")
        (server / "switches" / "three.bat").write_text('set "ALTA_E="\nset "ALTA_D=first"\ncall "%~dp0two.bat"\n', encoding="utf-8")
        assert G.start_file(server) == {"ALTA_A": "1", "ALTA_B": "new", "ALTA_E": "", "ALTA_D": "kinds,out"}
    real = G.start_file()
    assert len(real) > 400 and real.get("ALTA_PLACE_GROUND") == "1" and real.get("ALTA_GROUND_SPOTS") == "1" and not set(G.NOT_TAKEN) & set(real)
    from tests.support import with_env
    before = {k: v for k, v in os.environ.items() if k.startswith("ALTA_")}

    def measured():
        code, _ = said("--fine", "off", "--set", "ALTA_GROUND_CHECK_OTHER=2")
        assert code == 0
        return {k: v for k, v in os.environ.items() if k.startswith("ALTA_")}
    after = with_env(measured, ALTA_GROUND_CHECK_MINE="7", ALTA_PLACE_GROUND="mine")
    assert after == {**before, "ALTA_GROUND_CHECK_MINE": "7", "ALTA_PLACE_GROUND": "mine"}
    assert {k: v for k, v in os.environ.items() if k.startswith("ALTA_")} == before


if __name__ == "__main__":
    from tests.support import run
    run(globals())
