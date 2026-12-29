"""The player's marks on the map, the ticks and the compass (ds/world/waymarks.py), in the whole server with a stand-in for the
game and the switches of run_everything.bat. Standalone: `python tests/test_waymarks.py [part of a name]`."""
import math
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader, BitWriter  # noqa: E402
from ds.world.jobs import Job  # noqa: E402
from ds.world import input_decode as I, map_places as M, producer, waymarks as W, window_actions as A  # noqa: E402
from tests import test_map_places as map_test  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_move_player import up  # noqa: E402
from tests.test_rejoin import Clock, view_call  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402
from tests.test_world_start import KEPT, One  # noqa: E402

MINE = {"ALTA_MAP_MARKS": "1", "ALTA_MAP_TICKS": "1", "ALTA_COMPASS": "1", "ALTA_LOST_GEAR": "1"}
# Four clicks of the owner on his map, as the game wrote them (run 20261223-145133): number, place, bits.
SAME = "10010000110010000111100010011001001000000010001001110011110100001111011010000110010100011110101101010000111101011011011110101110011110110000101100110000100110101010001111001111101011100110010110110001100110000001"
A_MAP = 50                                               # the map's own thing (worldmap.MAP_ID)
CLICKS = [
    (29, (-189073.9375, -102263.3203125), None,
     "100011111000100101000111000001001110100101011101110111100011111000110001"),
    (30, (-208754.421875, -115383.625), None, "101101100100111011110100100001001110000010111101101010000111111000110001"),
    (31, (-195087.421875, -112103.5546875), None, "101101101111000001011111000001001110111000111100111101011011111000110001"),
    (32, (-73128.3984375, -100153.5859375), None, "101100110000101011011100011110001110110100110011100111000011111000110001")]
HEADS = {29: "01110010111000111001101110001", 30: "01110001111000111001011011001", 31: "01110011111000111001001010101",
         32: "01110000000100111001101111100"}


def recorded(number):
    """The bits of one of them, as a one-shot to send."""
    tail = next(c[3] for c in CLICKS if c[0] == number)
    w = BitWriter()
    for c in HEADS[number] + SAME[1:] + tail:
        w.write_bit(c == "1")
    assert w.num_bits == 312, w.num_bits
    return w


class Answered(Started):
    """The stand-in for the game confirms no message, and without that nothing is known to it: here each has arrived."""

    def __enter__(self):
        self.real = producer.WorldStateProducer.produce_frame_bits

        def answered(prod, *args, **more):
            out = self.real(prod, *args, **more)
            prod.arrived(prod.sent)
            return out
        producer.WorldStateProducer.produce_frame_bits = answered
        return super().__enter__()

    def __exit__(self, *what):
        producer.WorldStateProducer.produce_frame_bits = self.real
        super().__exit__(*what)


def on(**more):
    return Answered(**{**switches(), **MINE, **more})


def clean(g):
    bad = [x for x in g.faults.lines if "WAYMARKS" in x or "MAP PLACES" in x or "failed" in x or "left out" in x]
    assert not bad and not g.server.world_errors and not g.server.world.producer.failures, bad


def press(g, number):
    left = g.play(shots=[(number, recorded(number))], seconds=0.5)
    assert not left, "the click was not confirmed"
    g.play(seconds=1.5)


def scripts(entity):
    entity.ds_lost()
    return {one["script"]: one["state"] for one in entity.ds_data(10_000).told[2]}


def listed(g):
    """What the body's compass script says now: the numbers in its list."""
    state = W.live_state(W.COMPASS, {"var_members": 1, "branch_bits": 2})
    return [ref.entity_id for ref in state["var_values"][0].items] if state["var_values"] else []


def test_the_clicks_are_read():
    for number, place, *_ in CLICKS:
        w = recorded(number)
        r = BitReader(w.to_bytes(), w.num_bits)
        shot = I._Reader(r).value(I.ONE_SHOT, I._default(I.ONE_SHOT))
        leaving = shot["ClientOnlyExitInputs"][0]
        name, members = A.content(leaving["Data"])
        assert (shot["Id"], r._pos, A.exit_of(leaving["Data"]), name) == (number, 312, ("DR_Map", 0, 0), "Map_ClientRequest_Waypoint")
        assert (members["Location"]["X"], members["Location"]["Y"]) == place


def test_a_click_sets_moves_and_removes():
    with on() as g:
        s = g.server
        g.play(seconds=2.0)                              # nobody looks at the world in the first three seconds of a join
        press(g, 29)
        assert W._now.waypoint[:2] == CLICKS[0][1], g.faults.lines
        number, what, _ = W._now.hand.marks["waypoint"]
        entity = s.world.producer.entities[number]
        assert 9940 <= number <= 9959 and entity.position[:2] == CLICKS[0][1] and entity.quiet
        assert abs(entity.position[2]) < 100_000
        said = scripts(entity)
        assert set(said) == {M.OUTPOST, M.ANNOTATION, M.SEEN_BY, W.ON_COMPASS} and said[W.ON_COMPASS]["branch_value"] == 0
        press(g, 30)                                     # elsewhere: it moves
        assert W._now.waypoint[:2] == CLICKS[1][1] and W._now.hand.marks["waypoint"][0] != number
        press(g, 31)                                     # 137 m from it: moved, not taken away
        assert W._now.waypoint[:2] == CLICKS[2][1]
        W._now.set(CLICKS[3][1][0] + 9_000, CLICKS[3][1][1])
        W._now._clicked = s.world.clock + 1.0
        press(g, 32)                                     # a double click is one click
        assert W._now.waypoint is not None
        W._now._clicked = s.world.clock - 1.0
        W._now.click(*CLICKS[3][1])                      # 90 m beside it: gone
        g.play(seconds=1.5)
        assert W._now.waypoint is None and "waypoint" not in W._now.hand.marks
        clean(g)


def test_the_command_and_its_refusals():
    with on() as g:
        assert g.say("/waypoint").startswith("There is no waypoint")
        assert "m from you" in g.say("/waypoint -73128 -100153", 1.0) and W._now.waypoint[0] == -73128
        for wrong in ("/waypoint 5", "/waypoint a b", "/waypoint 9e9 0", "/waypoint nan nan"):
            assert "waypoint" in g.say(wrong) or "not on the map" in g.say(wrong), wrong
            assert W._now.waypoint[0] == -73128, wrong
        assert g.say("/waypoint off") == "The waypoint is gone." and W._now.waypoint is None
        clean(g)
    with on(ALTA_MAP_MARKS="0", ALTA_COMPASS="0") as g:
        assert "waypoints are off" in g.say("/waypoint 1 1")


def test_job_box_and_ranch():
    with on() as g:
        s = g.server
        W._now.set(-73128, -100153)
        job = Job(1, "bounty", 1, "Clear the Quarry", "", "Outlander", 3, "Trinidad, Klamath", (-73_000.0, -60_000.0))
        s.jobs.current = job
        x, y, z = s.world.player.position
        s.lost_gear.rows.append({"place": [x + 3000, y, z], "left": 600.0, "holds": [["stone", 1, {}]]})
        real = s.trade.placing.building.claims
        s.trade.placing.building.claims = lambda: [SimpleNamespace(kind="ranch", place=(x, y + 2000, z), holds=lambda *_: False),
                                                   SimpleNamespace(kind="tent", place=(x, y + 4000, z), holds=lambda *_: False)]
        g.play(seconds=6.0)
        marks = W._now.hand.marks
        assert set(marks) == {"waypoint", "job", "gear", "ranch", "tent"}, marks
        said = scripts(s.world.producer.entities[marks["ranch"][0]])[M.OUTPOST]["var_values"]
        assert "3183" in repr(vars(said[2])), vars(said[2])
        assert job.title[:20] in str(marks["job"][1][1].values())
        for name in marks:                               # all five are on the compass, however far
            assert marks[name][0] in W._now.named, (name, W._now.named)
        assert len(W._now.named) <= W.MOST
        s.jobs.current = None
        s.lost_gear.rows.clear()
        s.trade.placing.building.claims = real
        g.play(seconds=3.0)
        assert set(marks) == {"waypoint"}
        clean(g)


def test_the_compass_names_only_what_is_there():
    with on() as g:
        s, prod = g.server, g.server.world.producer
        g.play(seconds=12.0)
        x, y = s.world.player.position[:2]
        for number in W._now.named:                      # nothing of the player's yet: all are within 500 m
            assert math.dist(prod.entities[number].position[:2], (x, y)) <= W.RANGE_OUT and number in prod._known
        s._command("/waypoint -73128 -100153")
        g.play(seconds=3.0)
        mine = W._now.hand.marks["waypoint"][0]
        assert mine in W._now.named and mine in listed(g)
        version = s.panels.version
        W._now.clear()
        for _ in range(12):                              # the list never names one that has left
            g.play(seconds=1 / 30)
            assert all(n in prod.entities and not prod.entities[n].leaving for n in listed(g))
        g.play(seconds=2.0)
        assert mine not in W._now.named and s.panels.version > version
        clean(g)


def test_events_and_lawless_land():
    with on(ALTA_LAWLESS="1", ALTA_ANCIENT_TREES="1", ALTA_OUTPOST_DEFENCE="1") as g:
        s, prod = g.server, g.server.world.producer
        g.play(seconds=2.0)
        g.game.call(*view_call(*up(s.world.player.position)))        # the events wait until the player has said where they are
        g.play(seconds=6.0)
        x, y, z = s.world.player.position
        events = s.world.world_events.marks
        events.wanted["near"] = ((x + 9_000, y, z), 3183, "An event")
        events.wanted["far"] = ((x + 90_000, y, z), 3183, "An event")
        g.play(seconds=5.0)
        near, far = events.shown["near"][0], events.shown["far"][0]
        assert near in W._now.named and far not in W._now.named, (near, far, W._now.named)
        assert W.ON_COMPASS in scripts(prod.entities[near])
        events.wanted["near"] = ((x + 52_000, y, z), 3183, "An event")       # a new mark, too far to come on
        g.play(seconds=5.0)
        assert near not in W._now.named and events.shown["near"][0] not in W._now.named
        clean(g)


def test_the_steps():
    for step, want in (("empty", 0), ("one", 1)):
        with on(ALTA_COMPASS=step) as g:
            s = g.server
            s._command("/waypoint -73128 -100153")
            W._now._next = 0.0
            s.lost_gear.rows.append({"place": [*s.world.player.position], "left": 600.0, "holds": [["stone", 1, {}]]})
            g.play(seconds=6.0)
            assert len(W._now.named) == want, (step, W._now.named)
            assert not want or W._now.named == (W._now.hand.marks["waypoint"][0],)
            assert (W.ON_COMPASS in scripts(s.world.producer.entities[W._now.hand.marks["gear"][0]])) == bool(want)
            clean(g)


def light(**now):
    """A small server whose messages are answered (the big one's stand-in never answers, so nothing comes to rest there)."""
    ds, world, known = map_test.fresh(ALTA_MAP_PLACES="1", **now)
    ds.panels = SimpleNamespace(version=0)
    ds.panels._changed = lambda: setattr(ds.panels, "version", ds.panels.version + 1)
    world._numbers, world.town_chests = set(), SimpleNamespace(spots={}, saved={})
    places = M.joined(ds)
    return ds, world, known, places, W.joined(ds)


def forget():
    for name in (*MINE, "ALTA_MAP_PLACES"):
        os.environ.pop(name, None)
    W._now = None


def test_ticks():
    ds, world, known, made, mine = light(ALTA_MAP_TICKS="1")
    assert mine is None                                  # the ticks are map_places.py's own
    prison = next(p for p in known.places if p.kind == "Presidio")
    run = map_test.Run(ds, prison.at).go(20)
    number, state, _ = made.marks[prison.key]
    assert state == "found" and 0 not in map_test.values(world.producer.entities[number], M.STRONGHOLD)
    spot = SimpleNamespace(once=True, gone=False, box=SimpleNamespace(holds={}), opened=lambda: False)
    world.town_chests.spots[prison.key] = [SimpleNamespace(once=False, gone=True), spot]
    run.go(4)
    assert made.marks[prison.key][0] == number, "not opened yet; and another chest does not count"
    # READ DR_Individual_LootContainer, RootScript_Proxy3 [2] to [6]: FlagLootedBy comes with the loot, at the opening
    spot.opened, spot.box.holds = lambda: True, {"stone": 1}
    run.go(6)
    number, state, _ = made.marks[prison.key]
    said = map_test.values(world.producer.entities[number], M.STRONGHOLD)
    assert state == "cleared" and [r.entity_id for r in said[0].items] == [3] and {1, 4} <= set(said)
    world.town_chests.spots.clear()
    world.town_chests.saved[prison.key] = {"main": {"n": 1, "gone": True, "again": 0.0}}      # after a restart
    run.go(4)
    assert made.marks[prison.key] == (number, state, made.marks[prison.key][2])
    os.environ["ALTA_MAP_TICKS"] = "0"
    run.go(6)
    assert made.marks[prison.key][1] == "found"
    forget()


def test_what_the_checker_found():
    # another chest of the place that is gone is not the stronghold's own, also in what was saved
    world = SimpleNamespace(town_chests=SimpleNamespace(spots={}, saved={"a": {"generic:3": {"gone": True}, "main": {"gone": False}}}))
    assert not W.cleared(world, "a")
    world.town_chests.saved["a"]["main"]["gone"] = True
    assert W.cleared(world, "a")
    world.town_chests.saved["a"] = {"stash": {"gone": False, "holds": {"stone": 1}}}       # opened, something was left in it
    assert W.cleared(world, "a")
    world.town_chests.saved["a"] = {"stash": {"gone": False, "holds": {}}, "generic:3": {"gone": True, "holds": {"stone": 1}}}
    assert not W.cleared(world, "a")
    with on() as g:
        s = g.server
        s.jobs.current = Job(1, "bounty", 1, "Clear the Quarry", "", "Outlander", 3, "Trinidad", (-73_000.0, -60_000.0))
        # the box of this very death follows the body: no mark before it lies
        x, y, z = s.world.player.position
        row = {"place": [x, y, z], "left": 600.0, "holds": [["stone", 1, {}]]}
        s.lost_gear.rows.append(row)
        s.lost_gear.fresh = row
        assert "gear" not in W._now.wanted()
        s.lost_gear.fresh = None
        assert "gear" in W._now.wanted()
        # where the height of the ground is not known the job's mark does not follow the player
        from ds.world import terrain
        real, terrain.land = terrain.land, lambda: None
        try:
            before = W._now.wanted()["job"]
            s.world.player.position = (x + 500, y, z + 300)
            assert W._now.wanted()["job"] == before
            # a click with nobody in the world, and one that says nonsense, never reach the input path
            data = I._Reader(BitReader(recorded(29).to_bytes(), 312)).value(I.ONE_SHOT, I._default(I.ONE_SHOT))["ClientOnlyExitInputs"][0]["Data"]
            me, s.world.player = s.world.player, None
            assert W.feed_exit(A_MAP, data)
            s.world.player = me
        finally:
            terrain.land = real
        assert W._now.waypoint is None
        g.faults.lines.clear()                           # the click above was told, as it should be


def test_saved_and_back():
    with on() as g:
        W._now.set(-73128, -100153)
        kept = W._now.dump()
        W._now.waypoint = None
        W._now.load(kept)
        assert W._now.waypoint[:2] == (-73128, -100153)
        W._now.load({}), W._now.load(None)
        assert W._now.waypoint is None and W._now.dump() == {}


def test_a_restart_and_a_second_join():
    for name, more in (("way_new", {}), ("way_kept", KEPT)):
        with Clock() as clock:
            now = {"ALTA_MAP": "1", "ALTA_MAP_ZOOM": "1", "ALTA_OUTPOSTS": "1", "ALTA_MAP_PLACES": "1", **MINE, **more}
            v = One(name, clock, **now).join()
            v.s._command("/waypoint -73128 -100153")
            v.play(seconds=2.0)
            v.leave()
            v.join(place=None, seconds=6.0)              # the same server again
            assert W._now.waypoint[:2] == (-73128, -100153) and "waypoint" in W._now.hand.marks, name
            assert len([m for m in v.world.life.managers if isinstance(m, W.Waymarks)]) == 1
            v.leave()
            assert v.s.keeper.close()
            v = One(name, clock, **now).join(place=None, seconds=6.0)      # and a new one with its file
            assert W._now.waypoint[:2] == (-73128, -100153) and "waypoint" in W._now.hand.marks, name
            v.s._command("/waypoint off")
            v.leave()
            assert v.s.keeper.close()
            v = One(name, clock, **now).join(place=None)
            assert W._now.waypoint is None, name
            assert v.s.keeper.close()


def test_off_is_as_before():
    with on(ALTA_MAP_MARKS="0", ALTA_MAP_TICKS="0", ALTA_COMPASS="0") as g:
        s = g.server
        press(g, 29)                                     # the click is read now, and nothing comes of it
        assert W._now is None and not [m for m in s.world.life.managers if isinstance(m, W.Waymarks)]
        assert W.body_scripts("12:c,279") == "12:c,279" and W.live_state(756, {"var_members": 1}) is None and not W.on_compass(3)
        assert not [n for n in s.world.producer.entities if 9940 <= n <= 9959]
        assert not [n for n in producer.ANNOUNCED if 19800 <= n <= 19899]
        assert all(state != "cleared" for m in s.world.life.managers if isinstance(m, M.MapPlaces) for _, state, _ in m.marks.values())
        clean(g)


def test_what_it_costs():
    ds, world, known, made, mine = light(**MINE)
    run, prod = map_test.Run(ds).go(20), world.producer
    before = run.bits[-1]
    mine.set(-73128, -100153)
    run.go(12)
    number = mine.hand.marks["waypoint"][0]
    assert number in prod._known and number not in prod.sent.entities, "at rest it is in no message"
    assert abs(run.bits[-1] - before) <= 16, (before, run.bits[-1])
    assert not [n for n in producer.ANNOUNCED if 19800 <= n <= 19899], "a text is only told while it is new"
    version = ds.panels.version
    run.go(20)
    assert ds.panels.version == version and number in mine.named, "nothing changes, nothing is sent"
    mark = prod.entities[number]
    mark.ds_lost()
    whole = prod.build_entity(mark, 9_002, mark.ds_data(9_002)).num_bits
    os.environ["ALTA_COMPASS"] = "0"
    mark.ds_lost()
    plain = prod.build_entity(mark, 9_002, mark.ds_data(9_002)).num_bits
    assert whole <= M.FIRST_BITS, whole
    print(f"   a mark with its scripts {whole} bits once, {plain} without the compass; a message at rest {before} and {run.bits[-1]} bits")
    # messages that get lost: the mark still comes, and it is still told
    mine.clear()
    run.go(3)
    run.lose = lambda n: n % 3 != 0
    mine.set(-70000, -100153)
    run.go(12)
    assert mine.hand.marks["waypoint"][0] in prod._known
    forget()


if __name__ == "__main__":
    part = sys.argv[1] if len(sys.argv) > 1 else ""
    for name, test in list(globals().items()):
        if name.startswith("test_") and part in name:
            test()
            print(name, "OK")
