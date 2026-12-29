"""The hidden-game instrument for the ground (tools/ground_probe.py): its list, its steps and its reading of a run. No game and no
server is started here, and the game's files are not needed: the made-up runs are written by the server's own body tracker
(ds/world/body_report.py) in the form ds/play.py gives events.txt, and some lines are copied from real runs of 28 December 2026.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_ground_probe.py"""
import logging
import math
import os
import struct
import sys
import tempfile
import types
import zlib
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds import play, switches  # noqa: E402
from ds.world import body_report as B, commands as K, sim, view_test  # noqa: E402
from tools import ground_probe as G, hidden_run as H  # noqa: E402

EYE = B.eye_offset((0.0, 0.0, 0.0))                      # looking level, first person: 320 above the body


class Made:
    """A made-up run. The lines of the body are written by the server's own tracker, with a clock of our own."""

    def __init__(self) -> None:
        self.lines, self.now = [], 36000.0               # 10:00:00
        self.folder = tempfile.TemporaryDirectory()
        self.tracker = B.BodyTracker(B.HeightMap(Path(self.folder.name) / "heights.json"))       # never data/terrain_heights.json
        self.handler = logging.Handler(logging.INFO)
        self.handler.emit = lambda record: self.lines.append(f"{self.clock()} {play._told(record)}")
        logging.getLogger("ds.server").addHandler(self.handler)
        logging.getLogger("ds.server").setLevel(logging.INFO)

    def clock(self) -> str:
        whole = int(self.now)
        return f"{whole // 3600 % 24:02d}:{whole // 60 % 60:02d}:{whole % 60:02d}.{int((self.now - whole) * 1000):03d}"

    def say(self, text: str) -> None:
        self.lines.append(f"{self.clock()} {text}")

    def sees(self, body, seconds: float = 0.4) -> None:
        """The game reports the body there, every 0.4 s for so long, and the server looks whether it rests."""
        for _ in range(max(1, round(seconds / 0.4))):
            self.now += 0.4
            self.tracker.feed_camera(tuple(a + b for a, b in zip(body, EYE)), self.now, (0.0, 0.0, 0.0))
            self.tracker.to_send(self.now)
            if self.tracker.linked_frame is None and self.tracker.jumping is None:
                self.tracker.linked_frame = 1            # server.py: the game's view is at the body again

    def join(self, at) -> None:
        self.say(f"ds.server: [M6] world ready -> channel-3 heartbeat on (62.5 Hz frames, one message per tick), entities: player body 3 with "
                 f"recipe DR_PlayerBody, Movement at {at[0]:.0f},{at[1]:.0f},{at[2]:.0f}, controller 2")
        self.tracker.new_join()
        self.tracker.note_sent(at)
        self.sees(at, 3.0)

    def put(self, place: dict, lands_at=None, loads_after: float = 0.4, walks: float = 150.0, walks_to=None, then: str = "",
            drifts: float = 0.0) -> None:
        """/tp to a place of the list. lands_at None: the ground never loads, the body hangs where it was put; drifts: the key moves it so far all the same."""
        x, y, put = place["x"], place["y"], place["put"]
        assert self.tracker.jump((x, y, put), self.now)
        if then:
            self.say(then)
        self.sees((x, y, put), loads_after)
        if lands_at is None:
            self.sees((x, y, put), 6.0)
            if drifts:
                self.sees((x + drifts / 2, y, put))
                self.sees((x + drifts, y, put), 4.0)
            return
        for part in (0.3, 0.7, 1.0):                     # it falls
            self.sees((x, y, put + (lands_at - put) * part))
        self.sees((x, y, lands_at), 3.2)
        self.say("ds.commands: [COMMAND] /coords: x 1, y 2, height 3; 500 m from the start, looking east (yaw 0, pitch 0)")
        if walks:
            end = lands_at if walks_to is None else walks_to
            for part in (0.5, 1.0):
                self.sees((x + walks * part, y, lands_at + (end - lands_at) * part))
            self.sees((x + walks, y, end), 3.2)

    def close(self) -> list:
        logging.getLogger("ds.server").removeHandler(self.handler)
        self.tracker.close()
        self.folder.cleanup()
        return self.lines


def flat(height: float):
    return lambda x, y: height


def place(name: str, x: int, feet: float, expect: str = G.OLD_FEET, group: str = "control") -> dict:
    return {"name": name, "x": x, "y": 5000, "put": int(feet) + 150, "drop": 150, "grounds": {G.OLD_FEET: feet, G.FILES: feet + 0.2},
            "expect": expect, "within": 5.0, "what": "made up", "set": group}


def test_the_list_of_places():
    sets = G.places()
    assert list(sets) == list(G.SETS) and len(sets["control"]) == 12 and len(sets["wreck"]) == 3
    kinds = {p["name"].split("-")[0] for p in sets["outposts"]}
    assert kinds == {"armor", "fishing", "food", "general", "horse", "prospector", "weapons", "woodworking"}       # one outpost of each of the 8 kinds
    assert {p["name"][:7] for p in sets["clumps"]} == {f"clump-{c}" for c in "ABCDEFGH"}                         # every left-over clump
    everything = [p for some in sets.values() for p in some]
    assert len({p["name"] for p in everything}) == len(everything)
    for n, p in enumerate(everything):
        known = p["grounds"].values()
        assert isinstance(p["x"], int) and isinstance(p["y"], int) and isinstance(p["put"], int)                 # the server writes whole units: so a visit is found again
        sure = p["grounds"].get(p["expect"] or G.OLD_FEET)
        assert 150 <= p["put"] - sure <= 300, p["name"]                                                          # the plan: 150 to 300 above the ground expected there
        assert p["name"].startswith("wreck") or G.DROP_SURE <= p["put"] - max(known) < G.DROP_UNSURE + 1.0, p["name"]      # and above every other ground known
        assert p["put"] - min(known) <= G.FALL_MOST < sim.Simulation.THROUGH, p["name"]                             # a right landing is never taken for a fall through
        assert all(abs(p["x"] - q["x"]) > 1 or abs(p["y"] - q["y"]) > 1 for q in everything[:n]), p["name"]      # no two places are mistaken for each other
        assert p["expect"] in ("", *p["grounds"])
    for p in sets["control"]:                            # where the game's files and the old feet already agree
        assert p["expect"] == G.OLD_FEET and abs(p["grounds"][G.OLD_FEET] - p["grounds"][G.FILES]) <= 1.0
    off = [abs(p["grounds"][G.OLD_FEET] - p["grounds"][G.LAND]) for p in sets["control"]]
    assert sum(o >= 15.0 for o in off) >= G.TELLING == 4                                                         # these tell the 8 m map from the fine ground
    here = [(p["x"], p["y"]) for p in sets["control"]]
    assert min(math.dist(a, b) for n, a in enumerate(here) for b in here[:n]) > 5000.0                           # spread over the walked land, 50 m apart at the least
    assert all(p["expect"] == G.PAD and p["within"] == G.PAD_WITHIN for p in sets["outposts"]) and all(p["expect"] == "" for p in sets["clumps"])
    assert all(p["grounds"][G.LAND] - p["grounds"][G.OLD_FEET] >= 100.0 for p in sets["wreck"])                   # where the sacks hung: the map lies metres above the feet
    text = G.PLACES.read_text(encoding="utf-8")
    assert "@" not in text and "private" not in text and "Users" not in text                                     # places and heights only
    print(f"the list: {len(everything)} places in {len(sets)} sets, each put 150 to 300 above the ground expected there: OK")


def test_the_steps_are_hidden_runs_own():
    some = G.chosen("control")
    steps = G.steps(some)
    assert steps[0] == "/god" and len(steps) == 1 + 5 * len(some)
    assert steps[1] == f"/tp {some[0]['x']} {some[0]['y']} {some[0]['put']}" and steps[2] == "until 60 [BODY] standing still at"
    known = {*K.Commands.names(), *view_test.WORDS}
    for one in steps:
        kind = one.split(" ")[0]
        assert kind[1:] in known if kind.startswith("/") else kind in H.STEPS, one
    program = next(s for s in steps if s.startswith("program "))
    assert f'"{sys.executable}"' in program and "ground_probe.py" in program and program.endswith("--tap W 0.25")
    asked = G.run_arguments(some, ["ALTA_FINE_GROUND=1"], 900.0, Path("r.json"))
    pairs = [asked[n + 1] for n, word in enumerate(asked) if word == "--set"]
    assert pairs == ["ALTA_SAVE=0", "ALTA_TEST_VIEW=1", "ALTA_WALK_SPEED=600", "ALTA_FINE_GROUND=1"]      # never the owner's character; /game needs the test view
    assert all(switches.described(pair.split("=")[0]) is not None for pair in pairs[:3]) and G.WALK_SPEED * G.WALK_SECONDS == 150.0
    assert asked[asked.index("--longest") + 1] == str(G.JOIN_SECONDS + G.PLACE_SECONDS * 12) and "--visible" not in asked and "--window" not in asked
    assert "--port 5111" in G.run_arguments(some, [], 0.0, Path("r.json"), slot=2)[-2]
    for bad in (["ALTA_SAVE=1"], ["ALTA_SAVE=data/saved_game.json"], ["ALTA_POI_FILTER=0,0,0,5000"]):
        try:
            G.run_arguments(some, bad, 0.0, Path("r.json"))
            raise AssertionError(f"{bad} was let through")
        except ValueError:
            pass
    with tempfile.TemporaryDirectory() as folder, patch.object(H, "take_slot", lambda *a, **k: "a game is open"):  # hidden_run's own reading of them
        result = Path(folder) / "r.json"
        assert H.main(G.run_arguments(some, [], 0.0, result)) == 1 and '"started": false' in result.read_text(encoding="utf-8")
    print(f"the steps: {len(steps)} for {len(some)} places, all of them steps and commands hidden_run and the server know: OK")


def test_the_key_is_held_in_the_game():
    said, slept = [], []
    with patch.object(H, "ask", lambda words: said.append(words) or "The game was told"), patch.object(G.time, "sleep", slept.append), \
            patch.object(H.mcp, "PORT", H.mcp.PORT):
        assert G.tap("W", 0.25, 5111).startswith("W held 0.25 s")
        assert H.mcp.PORT == 5111
    assert said == ["/game Input.+key W", "/game Input.-key W"] and slept == [0.25]
    said.clear()

    def lost(words):                                     # the game got the key, the answer did not come back in time
        said.append(words)
        if "+key" in words:
            raise TimeoutError
    with patch.object(H, "ask", lost), patch.object(G.time, "sleep", slept.append):
        try:
            G.tap("W", 0.25)
            raise AssertionError("a fault in the tap was not told")
        except TimeoutError:
            pass
    assert said[-1] == "/game Input.-key W"              # it is let go all the same: else it walks through all the places after this one
    print("the walk: the key goes down and up in the game itself, a quarter of a second apart: OK")


def test_a_made_up_run_is_read():
    good, hangs, high, unseen, back = place("a", 1000, 500.0), place("b", 20000, 800.0), place("c", 40000, 300.0), place("d", 60000, 100.0), place("e", 80000, 900.0)
    run = Made()
    run.join((0.0, 0.0, 15.0))
    run.put(good, lands_at=500.3, walks_to=512.0)        # the ground is where the old feet were
    run.put(hangs)                                       # the ground there never loads
    run.put(high, lands_at=340.0, walks=0.0)             # the body lands 40 above what was expected
    assert run.tracker.jump((back["x"], back["y"], back["put"]), run.now)       # it falls through, and the server puts it back 50 higher (sim._falls_through)
    run.sees((back["x"], back["y"], back["put"]), 0.4)
    run.sees((back["x"], back["y"], back["put"] - 700.0), 0.4)
    run.put(dict(back, put=back["put"] + 50), lands_at=901.0, walks=0.0, then="ds.sim: [WORLD] the player fell through the ground: put back 50 higher (1)")
    lines = run.close()
    assert sum(G.STANDS in line for line in lines) == 4                  # the words the steps wait for are the tracker's own: a landed, walked; c; e
    visits, more = G.read_log(lines)
    assert more["view"] == "first-person eye, 320 above the body" and more["ready"] == 1 and visits[0].join and len(visits) == 5
    live = {f"{G.LAND} (Terrain)": lambda x, y: 510.0 + (x - 1000) / 150.0 if x < 10000 else 300.0}
    one = G.judge(good, G.visit_of(good, visits), live)
    assert one["measured"] and one["verdict"].startswith("AS EXPECTED") and "fell 149.7" in one["stood"] and "0.0 aside" in one["stood"]
    assert [(name, round(off, 1)) for name, off, _ in one["rows"]] == [(G.OLD_FEET, 0.3), (G.FILES + " (as the list keeps them)", 0.1), (f"{G.LAND} (Terrain)", -9.7)]
    assert [(name, round(off, 1)) for name, off, _ in one["walk"]] == [(f"{G.LAND} (Terrain)", 1.0)] and "150 units on" in one["walk_stood"]
    assert "looking east (yaw 0, pitch 0)" in one["notes"]
    two = G.judge(hangs, G.visit_of(hangs, visits), live)
    assert not two["measured"] and "no standing line" in two["why"] and not two["rows"] and not two["verdict"]
    three = G.judge(high, G.visit_of(high, visits), live)
    assert three["measured"] and three["verdict"] == f"DIFFERS from {G.OLD_FEET} by +40.0" and three["walk_why"] == "no standing line after the walk"
    four = G.judge(unseen, G.visit_of(unseen, visits), live)
    assert not four["measured"] and four["why"] == "the run did not put the body there"
    five = G.judge(back, G.visit_of(back, visits), live)
    assert five["measured"] and five["verdict"].startswith("AS EXPECTED") and "put back 1 time(s), at last at 1100" in five["notes"][0]

    text, code = G.report([good, hangs, high, unseen, back], visits, more, live, ["a ground that is missing"])
    assert code == 2 and "5 places: 3 measured, 2 not measured; of 3 with something expected: 2 as expected, 1 differ" in text
    assert any(line.strip() == "measured: difference    +0.3  against the old feet (500.0)" for line in text)
    assert sum("not measured: " in line and "after the walk" not in line for line in text) == 2 and "cannot be asked here: a ground that is missing" in text
    assert f"against {G.OLD_FEET}: n 3, median 1.0, worst 40.0, within 5: 2 of 3" in text
    assert G.report([good, hangs], visits, more, live, [])[1] == 3       # nothing differs, but one place was not measured: that is not "good"
    lines_both, code = G.report([good, back], visits, more, {**live, G.FILES: flat(511.0)}, [])
    assert code == 3 and "after the walk: 1 of 2 measured, 1 not measured; of 2 of the control set: 1 as expected, 0 differ" in lines_both      # e never walked
    assert G.report([good], visits, more, {G.FILES: flat(511.0)}, [])[1] == 0
    lines_gate, code = G.report([good], visits, more, live, [], gate=True)
    assert code == 2 and f"the gate, on the spot: {G.LAND} is within 5 of the body at 0 of 1 places of the control set" in lines_gate       # the 8 m map is 9.7 off there
    assert lines_gate[-1] == "THE GATE IS NOT PASSED"
    fine = lambda x, y: 500.0 + (x - 1000) * 12.0 / 150.0                # the ground as it is: 500 at the place, 512 where the walk ends
    lines_gate, code = G.report([good], visits, more, {G.FILES: fine, f"{G.LAND} (FineTerrain)": fine}, [], gate=True)
    assert code == 0 and lines_gate[-1] == "THE GATE IS PASSED" and f"the gate, after the walk: {G.LAND} is within 5 of the body at 1 of 1 places of the control set" in lines_gate
    assert G.report([good], visits, more, {G.FILES: fine}, [], gate=True)[1] == 3     # the server's land could not be asked: the gate is not passed
    assert G.report([good], visits, more, {f"{G.LAND} (FineTerrain)": fine}, [], gate=True)[1] == 3       # nor without the files after the walk
    print("a made-up run: the place that loaded is measured, the one that hung and the one never reached are not, the one 40 too high differs: OK")


def test_the_reading_after_the_walk_counts():
    """The review of 29 December: a body 80 off after the walk, or with no reading there, ended with 0 and a passed gate."""
    spot, second = place("a", 1000, 500.0), place("b", 20000, 500.0)
    land = f"{G.LAND} (FineTerrain)"

    def told(live: dict, gate: bool, some: dict = spot, **how) -> tuple:
        run = Made()
        run.join((0.0, 0.0, 15.0))
        run.put(some, **how)
        visits, more = G.read_log(run.close())
        return G.report([some], visits, more, live, [], gate)
    both = {G.FILES: flat(500.0), land: flat(500.0)}
    for gate in (False, True):
        text, code = told(both, gate, lands_at=500.0)
        assert code == 0 and any(line.strip().startswith("after the walk: AS EXPECTED (within 5 of the game's 1 m files") for line in text)
        text, code = told(both, gate, lands_at=500.0, walks_to=420.0)
        assert code == 2 and any(line.startswith("    after the walk: DIFFERS from the game's 1 m files by -80.0") for line in text)
        assert "after the walk: 1 of 1 measured, 0 not measured; of 1 of the control set: 0 as expected, 1 differ" in text
        assert f"    AS EXPECTED (within 5 of {G.OLD_FEET})" in text                    # the spot itself was right: that no longer hides the walk
        assert not gate or text[-1] == "THE GATE IS NOT PASSED"
        text, code = told(both, gate, lands_at=500.0, walks=0.0)
        assert code == 3 and "after the walk: 0 of 1 measured, 1 not measured; of 1 of the control set: 0 as expected, 0 differ" in text
        assert not gate or text[-1] == "THE GATE IS NOT PASSED"
    slope = {G.FILES: flat(500.0), land: lambda x, y: 500.0 + (x - 1000) / 5.0}         # the server's land is right at the place and 30 off after the walk
    assert told(slope, False, lands_at=500.0)[1] == 0 and told(slope, True, lands_at=500.0)[1] == 2       # today's map may differ, the gate's land may not
    assert told({land: flat(500.0)}, False, lands_at=500.0)[1] == 3                     # without the game's files nothing is held against the walk: not good
    other = place("c", 1000, 500.0, group="clumps")
    text, code = told({G.FILES: flat(500.0)}, False, other, lands_at=500.0, walks_to=420.0)
    assert code == 0 and not any("after the walk: DIFFERS" in line for line in text)       # nothing is sure there: the reading is told, no verdict
    assert f"after the walk, against {G.FILES}: n 1, median 80.0, worst 80.0, within 5: 0 of 1" in text
    assert told({G.FILES: flat(500.0)}, False, other, lands_at=500.0, walks=0.0)[1] == 3   # but a missing reading is never good, in any set

    run = Made()                                         # the ground never loads, and the key moves the hanging body all the same
    run.join((0.0, 0.0, 15.0))
    run.put(spot, drifts=150.0)
    run.put(second, lands_at=500.0)
    visits, more = G.read_log(run.close())
    assert [round(s[3]) for s in visits[1].stands] == [650]                             # the tracker does write a line for it, at the put height
    one = G.judge(spot, G.visit_of(spot, visits), both)
    assert not one["measured"] and not one["walk"] and not one["walk_verdict"] and "it may still hang" in one["walk_why"]
    text, code = G.report([spot], visits, more, both, [])
    assert code == 3 and not any("measured: difference" in line for line in text)       # no number of it is told at all
    assert G.judge(second, G.visit_of(second, visits), both)["walk_verdict"].startswith("AS EXPECTED")
    head = "10:00:00.000 ds.server: [BODY] jump 1: from 1800, 5000, 500 to 1000, 5000, 650 (8 m)"
    never = [head, "10:01:01.000 ds.server: WARNING [BODY] jump 1: the game did not go there in 61 s, what it reports counts again",
             "10:01:05.000 ds.server: [BODY] standing still at 1800.0, 5000.0, 500.0 (from the game's own report): told the game"]
    one = G.judge(spot, G.visit_of(spot, G.read_log(never)[0]), both)
    assert not one["walk"] and "did not go there" in one["walk_why"]                    # it stands where it was before: not this place's walk
    slid = [head, "10:00:04.000 ds.server: [BODY] standing still at 1030.0, 5000.0, 520.0 (from the game's own report): told the game",
            "10:00:09.000 ds.server: [BODY] standing still at 1000.0, 5000.0, 500.0 (from the game's own report): told the game"]
    one = G.judge(spot, G.visit_of(spot, G.read_log(slid)[0]), both)
    assert one["measured"] and one["walk_why"] == "no standing line after the walk"     # what came before the rest at the place is no walk
    print("after the walk: 80 off ends with 2, no reading with 3, a hanging body that drifts gives no number: OK")


def test_every_way_it_looks_is_read():
    head = "10:00:00.000 ds.server: [BODY] jump 1: from 0, 0, 15 to 1000, 5000, 650 (51 m)"
    for n, way in enumerate(K.WAYS):
        line = f"10:00:06.000 ds.commands: [COMMAND] /coords: x 1, y 2, height 3; 500 m from the start, looking {way} (yaw {n * 45}, pitch -3)"
        assert G.read_log([head, line])[0][0].looks == f"looking {way} (yaw {n * 45}, pitch -3)"
    assert len(K.WAYS) == 8
    print("/coords: all eight ways it can look are read: OK")


def test_what_is_not_a_landing_is_not_measured():
    spot = place("a", 1000, 500.0)
    head = "10:00:00.000 ds.server: [BODY] jump 1: from 0, 0, 15 to 1000, 5000, 650 (51 m)"
    hangs = [head, "10:00:05.000 ds.server: [BODY] standing still at 1000.0, 5000.0, 648.0 (from the game's own report): told the game"]
    one = G.judge(spot, G.visit_of(spot, G.read_log(hangs)[0]), {})
    assert not one["measured"] and "the height it was put at" in one["why"]                 # a line, but no fall: it hangs, or stands on something
    never = [head, "10:01:01.000 ds.server: WARNING [BODY] jump 1: the game did not go there in 61 s, what it reports counts again",
             "10:01:05.000 ds.server: [BODY] standing still at 1000.0, 5000.0, 500.0 (from the game's own report): told the game"]
    one = G.judge(spot, G.visit_of(spot, G.read_log(never)[0]), {})
    assert not one["measured"] and "did not go there" in one["why"]
    aside = [head, "10:00:05.000 ds.server: [BODY] standing still at 1016.0, 5031.0, 470.0 (from the game's own report): told the game"]
    one = G.judge(spot, G.visit_of(spot, G.read_log(aside)[0]), {"files": flat(469.0)})
    assert not one["measured"] and "35 aside" in one["why"] and [round(off, 1) for _, off, _ in one["walk"]] == [1.0]      # a reading of that other spot only
    near = [head, "10:00:05.000 ds.server: [BODY] standing still at 1012.0, 5009.0, 500.0 (from the game's own report): told the game"]
    one = G.judge(spot, G.visit_of(spot, G.read_log(near)[0]), {"files": flat(499.0)})
    assert one["measured"] and one["verdict"] == f"not compared with {G.OLD_FEET}" and [name for name, _, _ in one["rows"]] == ["files"]
    assert G.report([spot], G.read_log(near)[0], {"view": "", "refused": [], "ready": 0}, {"files": flat(499.0)}, [])[1] == 3
    up = ["04:53:33.387 ds.server: [BODY] jump 1: from -282038, -89212, 15 to -311648, -241500, 8020 (1553 m)",      # real: run 045256 of 28 December
          "04:53:33.830 ds.server: [BODY] jump 1: the game reports itself there after 0.4 s",
          "04:53:41.290 ds.server: [BODY] standing still at -311648.0, -241500.0, 8124.0 (from the game's own report): told the game"]
    there = {"name": "up", "x": -311648, "y": -241500, "put": 8020, "grounds": {}, "expect": ""}
    one = G.judge(there, G.visit_of(there, G.read_log(up)[0]), {"files": flat(7451.2)})
    assert not one["measured"] and "ABOVE the height it was put at (8020)" in one["why"] and not one["rows"]   # it came up out of something: no ground
    late = [head, "10:00:04.000 ds.server: [BODY] standing still at 1000.0, 5000.0, 648.0 (from the game's own report): told the game",
            "10:00:50.000 ds.server: [BODY] standing still at 1000.0, 5000.0, 500.4 (from the game's own report): told the game",
            "10:00:55.000 ds.server: [M6] world ready -> x, Movement at 0,0,15, controller 2",
            "10:00:59.000 ds.server: [BODY] standing still at 1000.0, 5000.0, 480.0 (from the game's own report): told the game"]
    one = G.judge(spot, G.visit_of(spot, G.read_log(late)[0]), {})
    assert one["measured"] and "stood at 500.4, 50.0 s after" in one["stood"]                 # hung first, landed then; what a new join says is not this place's
    refused = ["10:00:00.000 ds.commands: [COMMAND] /tp: Not done: the game cannot move you right now: you are not in the world yet, or the last move is not over"]
    visits, more = G.read_log(refused)
    text, code = G.report([spot], visits, more, {}, [])
    assert code == 3 and any(line.startswith("a /tp was refused: Not done: the game cannot move you") for line in text)
    midnight = ["23:59:58.000 ds.server: [BODY] jump 1: from 0, 0, 15 to 1000, 5000, 650 (51 m)",
                "00:00:03.500 ds.server: [BODY] standing still at 1000.0, 5000.0, 500.0 (from the game's own report): told the game"]
    assert G.read_log(midnight)[0][0].stands == [(5.5, 1000.0, 5000.0, 500.0)]
    print("a body that hangs, that the game never moved, or that came to rest aside is not measured; a late landing is: OK")


# Copied from real runs of 28 December 2026 (logs/respond-20261228-045502 and -044502, hidden runs; -154851, the owner's play): only the
# lines of the body; the join line and the /teleport line are cut short. In 045502 the body was put 45 above the ground and settled on it
# by itself.
REAL = """04:55:59.847 ds.server: [M6] world ready -> channel-3 heartbeat on (62.5 Hz frames, one message per tick), entities: player body 3 with recipe DR_PlayerBody (asset id 00002bc196561353), Movement at -282038,-89212,15, controller 2
04:56:00.349 ds.server: [BODY] the game reports its first-person eye, 320 above the body
04:56:00.354 ds.server: [BODY] the game reports its view at the body (frame 32): position sent for 30 more frames
04:56:08.212 ds.server: [BODY] jump 1: from -282038, -89212, 15 to -123684, -242212, 17386 (2209 m)
04:56:12.316 ds.server: [BODY] jump 1: the game reports itself there after 4.1 s
04:56:12.368 ds.server: [BODY] the game reports its view at the body (frame 783): position sent for 30 more frames
04:56:17.311 ds.server: [BODY] standing still at -123684.0, -242212.0, 17341.1 (from the game's own report): told the game
04:45:32.250 ds.server: [BODY] jump 1: from -282038, -89212, 15 to -304800, 15200, 4702 (1070 m)
04:45:32.250 ds.commands: [COMMAND] /tp: You are moved 1070 m. The ground there can take some seconds. /tp back returns you.
04:45:32.523 ds.server: [BODY] jump 1: the game reports itself there after 0.3 s
04:45:37.364 ds.server: [BODY] standing still at -304800.0, 15200.0, 4690.6 (from the game's own report): told the game
04:45:59.000 ds.server: [BODY] standing still at -306915.7, 15267.3, 4677.0 (from the game's own report): told the game
15:57:13.236 ds.server: [BODY] jump 2: from -211017, -81152, 680 to -228155, -167480, 1308 (880 m)
15:57:13.236 ds.commands: [COMMAND] /teleport: You are at Lewis's Saloon (danger 1). It is 42 m to the east; you look east. The ground can take some seconds. /teleport back returns you.
15:57:13.710 ds.server: [BODY] jump 2: the game reports itself there after 0.5 s
15:57:53.771 ds.server: [BODY] standing still at -222985.1, -167861.3, 1527.9 (from the game's own report): told the game"""


def test_real_lines_are_read():
    visits, more = G.read_log(REAL.splitlines())
    assert more == {"view": "first-person eye, 320 above the body", "refused": [], "ready": 1} and [v.join for v in visits] == [True, False, False, False]
    there = {"name": "mccarthy", "x": -123684, "y": -242212, "put": 17386, "grounds": {G.FILES: 17341.1}, "expect": G.FILES, "what": "a real run"}
    one = G.judge(there, G.visit_of(there, visits), {G.FILES: flat(17341.1)})
    assert one["measured"] and one["verdict"].startswith("AS EXPECTED") and one["stood"] == "stood at 17341.1, 9.1 s after it was put at 17386 (fell 44.9); 0.0 aside"
    assert visits[1].there == 4.1 and visits[2].to == (-304800.0, 15200.0, 4702.0) and visits[2].rest()[3] == 4690.6
    assert visits[2].walked() is None and round(visits[2].aside(visits[2].stands[1])) == 2117      # 21 m on: he walked away, that is no walk of the probe
    assert visits[3].rest() is None and visits[3].walked() is None                                 # the owner's play: he walked 52 m before he stood
    text = G.stands_report(visits, more, {"flat": flat(17000.0)}, [])
    assert text[-1] == "1 join(s), 3 times the body was put somewhere, 4 standing lines"
    assert any("stood at -123684.0, -242212.0, 17341.1, 9.1 s later, 0 from there: measured: difference +341.1 against flat" in line for line in text)
    print("real lines of 28 December: the body put 45 above the ground stood 44.9 lower 9.1 s later, and is read so: OK")


def test_the_games_ground_is_read_as_the_files_have_it():
    side = G.GameFiles.SIDE
    cells = bytearray(side * side * 2)
    for (i, j), value in {(0, 0): 1000, (1, 0): 2000, (0, 1): 3000, (1, 1): 5000}.items():
        struct.pack_into("<H", cells, (j * side + i) * 2, value)
    packed = zlib.compress(bytes(cells))
    table = struct.pack("<IIQ", len(packed), len(cells), 0) + bytes(8 * 16)                        # the 1 m level first, then 8 coarser ones (left empty here)
    raw = b"head" + b"CDVA" + bytes(8) + packed + table + b"CDVA" + b"tail"                        # the levels begin 12 after the first tag

    class Game:
        files = {G.GameFiles.FOLDER + "SVD_AltaCalifornia_0_0_0.uasset": 7, G.GameFiles.FOLDER + "SVD_AltaCalifornia_1_0_0.uasset": 8}
        read = staticmethod(lambda number: raw if number == 7 else b"a sea tile of another form")

    files = object.__new__(G.GameFiles)
    files.game, files.tiles = Game, {}
    height = lambda number: -2045.0 + number * 74100.0 / 65535.0
    corner = G.GameFiles.CORNER
    assert abs(files.at(corner, corner) - height(1000)) < 1e-6 and abs(files.at(corner + 100, corner + 100) - height(5000)) < 1e-6
    assert abs(files.at(corner + 50, corner + 50) - height(3000)) < 1e-6                           # on the line from corner (0,0) to (1,1)
    assert abs(files.at(corner + 80, corner + 20) - height(1000 + 0.8 * 1000 + 0.2 * 3000)) < 1e-6  # the triangle under it
    assert abs(files.at(corner + 20, corner + 80) - height(1000 + 0.8 * 2000 + 0.2 * 2000)) < 1e-6  # the triangle over it
    assert files.at(corner - 1, corner) is None and files.at(corner + 102400 + 50, corner) is None  # off the map; a tile that is not of this form
    assert files.at(corner + 102399 + 0.5, corner) is None                                         # a cell that needs that other tile
    with patch.object(G, "project_folder", lambda given=None: None), patch.dict(G.os.environ):
        live, missing = G.grounds(None, ["ALTA_SAVE=0"])
        assert dict(G.os.environ).get("ALTA_SAVE") == "0" and G.FILES not in live and missing[0].startswith(G.FILES)
        assert any(name.startswith(G.LAND + " (") for name in live) and G.KNOWN in live             # the server's own land is still asked
        assert {name: G.os.environ[name] for name in G.SITE_SWITCHES} == G.site_switches() == {"ALTA_PLACE_GROUND": "1", "ALTA_GROUND_SPOTS": "1"}      # as the start file
        assert G.grounds(None, ["ALTA_GROUND_SPOTS=0"]) and G.os.environ["ALTA_GROUND_SPOTS"] == "0"       # what the run was given wins
        made = lambda height: ("natural", "made up", lambda land: flat(height))
        yard = types.SimpleNamespace(GROUNDS={"map": made(1.0), "low": made(2.0), "smooth": made(3.0)})    # the yardstick (tools/ground_check.py), as far as it is asked here
        import tools
        with patch.dict(sys.modules, {"tools.ground_check": yard}), patch.object(tools, "ground_check", yard, create=True):
            live, missing = G.grounds(None, [], ["ds.world.sim:terrain_height", "ds.world.sim:not_there"])
        assert live["the yardstick's 'smooth'"](0, 0) == 3.0 and not any("'map'" in name or "'low'" in name for name in live)
        assert live["ds.world.sim:terrain_height"](0.0, 0.0) is not None and any(m.startswith("ds.world.sim:not_there: AttributeError") for m in missing)
        with patch.dict(sys.modules, {"tools.ground_check": None}):                                # a tree without the yardstick: said, and the rest goes on
            if hasattr(tools, "ground_check"):
                del tools.ground_check
            live, missing = G.grounds(None)
            assert G.KNOWN in live and any("tools/ground_check.py is not in this tree yet" in m for m in missing)
    print("the game's 1 m ground: two triangles a cell, nothing made up where a file is of another form: OK")


def test_the_way_in():
    with tempfile.TemporaryDirectory() as folder, patch.object(G, "project_folder", lambda given=None: None), patch.dict(G.os.environ):
        run = Path(folder) / "respond-made-up"
        run.mkdir()
        some = G.chosen("wreck")
        made = Made()
        made.join((-282038.0, -89212.0, 15.0))
        made.put(some[0], lands_at=some[0]["grounds"][G.OLD_FEET] + 0.2)
        made.put(some[1])
        (run / "events.txt").write_text("\n".join(made.close()) + "\n", encoding="utf-8")
        said = []
        with patch("builtins.print", lambda *a, **k: said.append(" ".join(str(x) for x in a))):
            assert G.main(["--read", str(run), "--of", "wreck"]) == 3        # one measured and as expected, one hung, one never reached
            assert G.main(["--read", str(run)]) == 3                         # without a set: the places the run went to
            assert G.main(["--stands", str(run)]) == 0
            assert G.main(["--show", "control+wreck"]) == 0 and G.main(["--show", "nowhere"]) == 1 and G.main(["--set", "SAVE=1"]) == 1
            assert G.main([]) == 0
        text = "\n".join(said)
        assert "3 places: 1 measured, 2 not measured; of 1 with something expected: 1 as expected, 0 differ" in text
        assert "2 places: 1 measured, 1 not measured" in text and f"AS EXPECTED (within 5 of {G.OLD_FEET})" in text
        assert "without --of: only the 2 places of the list this run went to are told" in text
        assert "the switches: ALTA_SAVE=0 ALTA_TEST_VIEW=1 ALTA_WALK_SPEED=600" in text
        assert "it is run by: python tools/ground_probe.py --run control+wreck" in text and "there is no set nowhere" in text
        with patch.object(H, "main", lambda arguments: Path(arguments[arguments.index("--result") + 1]).write_text('{"run": "%s"}' % run.as_posix()) and 0), \
                patch.object(G, "ROOT", Path(folder)), patch("builtins.print", lambda *a, **k: said.append(" ".join(str(x) for x in a))):
            assert G.main(["--run", "wreck"]) == 3                           # a run is read at once; hidden_run itself is not started here
        with patch.object(H, "main", lambda arguments: 1), patch.object(G, "ROOT", Path(folder)), patch("builtins.print", lambda *a, **k: said.append(str(a[0]))):
            assert G.main(["--run", "wreck"]) == 1 and "nothing was measured" in said[-1]
    print("the way in: --read, --stands, --show and --run say what was measured and end with 0, 2 or 3: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("all ground probe tests passed")
