"""The test area (ds/world/trial_area.py, /area) and the start file for it: the whole server with a stand-in game.
python tests/test_trial_area.py [part of a name]"""
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.support import run  # noqa: E402
from tests.test_open_faults import One  # noqa: E402 - clears every ALTA_ setting
from tests.test_rejoin import Clock  # noqa: E402

from ds.server import DSProtocol  # noqa: E402
from ds.unreal import bunch  # noqa: E402
from ds.world import hud_status, prompts, sign_text, trial_area as T  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DSProtocol.WORLD_MESSAGE_BITS_MAX = bunch.SPLIT_PIECE_BITS * 24      # as the start file says; read when the module was imported


def played(*files) -> dict:
    out = {}
    for name in files or ("switches/base_switches.bat",):
        for line in (ROOT / name).read_text(encoding="utf-8", errors="replace").splitlines():
            if m := re.match(r'\s*set "(ALTA_\w+)=(.*)"\s*$', line):
                out[m[1]] = m[2]
    return out


ALL = ("switches/base_switches.bat", "switches/swarm13_switches.bat", "switches/swarm14_switches.bat", "switches/swarm15_switches.bat", "switches/round2_switches.bat")


def started(clock, folder=T.FOLDER, files=ALL, **more):
    save = Path(tempfile.mkdtemp(prefix="area-")) / folder / "saved_game.json"
    save.parent.mkdir()
    v = One("area", clock, **{**played(*files), "ALTA_SPAWNS": "", "ALTA_LOOT": "drops", "ALTA_SAVE": str(save), **more})
    v.path = str(save)
    v.join()
    v.world.move_body = lambda place: True               # the stand-in game does not follow a move
    return v


def go(v, word):
    said = v.say(f"/area go {word}")
    v.play(None, 1.2)
    return said


def test_not_in_the_owners_game():
    with Clock() as clock:
        v = started(clock, "data")
        things = set(v.world.things)
        said = v.say("/area")
        assert said.startswith("Not done") and "run_test_area.bat" in said, said
        assert v.say("/area off").startswith("Not done") and set(v.world.things) == things
        assert getattr(v.world, "test_area", None) is None


def test_every_stand_is_filled_labelled_and_new_again():
    hints, was = [], hud_status.hint
    hud_status.hint = lambda text: hints.append(text) or True
    try:
        for files in (("switches/base_switches.bat",), ALL):
            with Clock() as clock:
                v = started(clock, files=files)
                said = v.say("/area")
                assert said.startswith("The test area is laid out") and "No place for" not in said, said
                v.play(None, 1.0)
                area = v.world.test_area
                listed = " ".join([v.say("/area list"), *map(str, v.s.panels.chat.lines)])
                assert listed.count(": ") >= len(T.STANDS)
                for s in T.STANDS:
                    hints.clear()
                    area.told = None
                    assert go(v, s.word).startswith(s.label), s.word
                    made = area.up[s.word]
                    assert len(made) == len(s.things) and set(made) <= set(v.world.things), (s.word, area.failed)
                    assert hints == [s.label] and len(s.label) <= hud_status.LETTERS, (s.word, hints)
                    # nobody is put beside a beast, and nothing stands under the ground
                    land = v.s.commands._land()
                    assert all(abs(v.world.things[n].place[2] - land.at(*v.world.things[n].place[:2])) < 60 for n in made), s.word
                assert not area.failed, area.failed
                # what is far away is empty, and full again when they come back
                assert "bear" in area.up and "shops" not in area.up
                go(v, "shops")
                assert "shops" in area.up and "bear" not in area.up
                assert v.say("/area off") == "The test area is gone." and v.world.test_area is None
                left = set(v.world.things)
                v.play(None, 1.0)
                assert not v.s.trade.placing.up and not [n for n in left if n in area.numbers()]
                assert not v.s.world_errors and not v.s.errors
    finally:
        hud_status.hint = was


def test_the_benches_and_chests_work_and_nothing_is_saved():
    with Clock() as clock:
        v = started(clock)
        v.say("/area")
        v.play(None, 1.0)
        go(v, "benches")
        area = v.world.test_area
        keys = [v.s.trade.placing.up[n] for n in area.up["benches"]]
        assert keys == ["workbench", "weapon_mod_bench", "carpenter_bench"]
        assert all(prompts.shown(v.world, n) is not None for n in area.up["benches"]), "F has a button at each"
        chest = area.up["chests"][0]
        v.s.loot.open(chest)                             # opened: a chest of the world would be saved now
        v.play(None, 0.5)
        v.leave()
        saved = json.loads(json.dumps(v.file))
        assert not saved["local_world"].get("camp") and not saved["local_world"].get("containers"), saved["local_world"]
        v.join()                                         # the kept world: the street is there still
        v.world.move_body = lambda place: True
        assert v.world.test_area is area
        go(v, "chests")
        assert set(area.up["chests"]) - {chest} <= set(v.world.things) and not v.s.world_errors and not v.s.errors


def test_a_looted_chest_is_back_after_a_visit_to_any_stand_beyond_the_street():
    for away in T.WILD:                                  # the hidden run of 25 December 2026: not after the bandits
        with Clock() as clock:
            v = started(clock)
            v.say("/area")
            go(v, "chests")
            area = v.world.test_area
            before = list(area.up["chests"])
            v.s.loot.open(before[0])
            v.play(None, 0.5)
            go(v, away)
            assert "chests" not in area.up, away
            go(v, "chests")
            now = area.up["chests"]
            assert len(now) == 5 and set(now) <= set(v.world.things) and not set(now) & set(before), away


def test_the_street_is_flat_and_whole_rows_are_in_view():
    with Clock() as clock:                               # the hidden run 001729: the stove on a slope, the outer chests beside the picture
        v = started(clock)
        v.say("/area")
        area, land = v.world.test_area, v.s.commands._land()
        for s in T.STREET:
            at, spots = area.places[s.word]
            for x, y in spots:
                heights = [land.at(x + 100 * math.cos(n), y + 100 * math.sin(n)) for n in range(7)]
                assert max(heights) - min(heights) <= T.FLAT + 2, s.word
            half = max(math.dist(at, p) for p in spots)
            assert math.dist(area.before(s), at) >= half + 100, s.word


def test_the_peaceful_animals_stay_until_one_is_hit():
    with Clock() as clock:
        v = started(clock)
        v.say("/area")
        go(v, "animals")
        numbers = v.world.test_area.up["animals"]
        movers = [v.world.things[n].entity.animal for n in numbers]
        v.play(None, 20.0)
        assert all(m.calm and m.mind is None for m in movers), "nobody has noticed him"
        v.s.prey._alarm("hit", v.world.things[numbers[1]].place, numbers[1])
        v.play(None, 1.0)
        assert not movers[1].calm and movers[1].mind is not None and movers[1].mind.how == "hurt"
        assert movers[2].calm and not v.s.world_errors


def test_bandits_wait_until_they_are_told():
    with Clock() as clock:
        v = started(clock)
        assert v.s.combat.bandits.see
        v.say("/area")
        go(v, "bandits")
        v.play(None, 12.0)
        assert not any(m.alert for m in v.s.combat.bandits.minds.values()) and v.world.health.current == 100
        assert "begin by themselves" in v.say("/area fight on") and v.s.combat.bandits.see
        assert "only shoot back" in v.say("/area fight off") and not v.s.combat.bandits.see
        v.say("/area off")
        assert v.s.combat.bandits.see, "as the start file says"


def test_the_nearest_stand_gets_the_room():
    with Clock() as clock:
        v = started(clock)
        v.say("/area")
        v.play(None, 1.0)
        area = v.world.test_area
        go(v, "shops")
        others = v.world.used_bits() - sum(v.world.things[n].bits for n in area.numbers())
        v.world.room_bits = others + 9 * v.world.THING_BITS        # far too little for all of them
        go(v, "animals")
        v.play(None, 6.0)
        assert "animals" in area.up and len(area.up["animals"]) == 3, {k: len(n) for k, n in area.up.items()}
        assert all(area.up.values()), "no stand is half there"


def test_boards_are_off_and_can_be_written():
    with Clock() as clock:
        v = started(clock)
        v.say("/area")
        v.play(None, 1.0)
        assert not [t for t in v.world.things.values() if (t.spawn.ds or {}).get("sign_text")]
    with Clock() as clock:
        v = started(clock, **{T.SIGNS: "1"})
        v.say("/area")
        v.play(None, 1.0)
        area = v.world.test_area
        words = {t.spawn.ds["sign_text"] for t in v.world.things.values() if (t.spawn.ds or {}).get("sign_text")}
        assert words == set(area.up) and not area.failed and not v.s.world_errors, (words, area.failed)
        assert len(T.STANDS) <= sign_text.TEXTS


def test_wrong_words():
    with Clock() as clock:
        v = started(clock)
        assert "write only /area" in v.say("/area list")
        v.say("/area")
        for wrong in ("/area go", "/area go moon", "/area fight", "/area what"):
            assert v.say(wrong).startswith("Not done"), wrong
        first = v.world.test_area
        v.say("/area")                                   # once more: it is there once
        v.play(None, 1.0)
        assert v.world.test_area is not first and not first.up


def test_look_turns_him_to_a_stand_in_test_runs_only():
    with Clock() as clock:
        v = started(clock)
        v.say("/area")
        assert v.say("/area look chests").startswith("Not done")
        assert getattr(v.s, "_steer", None) is None
    with Clock() as clock:
        v = started(clock, ALTA_TEST_VIEW="1")
        v.say("/area")
        for word in ("chests", "treasure"):
            v.say(f"/area go {word}")
            assert v.say(f"/area look {word}").startswith("The view is turned")
            (x, y), (px, py) = v.world.test_area.places[word][0], v.world.player.position[:2]
            way = math.radians(v.s._steer["to"][1])
            assert math.dist((math.cos(way), math.sin(way)), ((x - px) / math.dist((x, y), (px, py)), (y - py) / math.dist((x, y), (px, py)))) < 0.01


def test_the_start_file_never_touches_the_owners_save():
    text = (ROOT / "test tools/run_test_area.bat").read_text(encoding="ascii")
    assert r'set "ALTA_SAVE=%CD%\data\test-area\saved_game.json"' in text
    commands = [line.strip().lower() for line in text.splitlines() if not line.strip().lower().startswith(("rem", "echo"))]
    assert not [line for line in commands if re.match(r"(del|erase|rd|rmdir|copy|move|xcopy|robocopy)\b", line)]
    assert all("test-area" in line for line in commands if "data\\" in line)
    for name in ("switches/base_switches.bat", "run_server.bat", *ALL):
        text = re.sub(r"(?im)^\s*rem.*$", "", (ROOT / name).read_text(encoding="utf-8", errors="replace"))
        text = text.replace('if not defined ALTA_SAVE set "ALTA_SAVE=1"', "")        # leaves the test area's own save alone
        assert "ALTA_SAVE=" not in text, name


if __name__ == "__main__":
    run(globals(), end="all passed")
