"""The words on the map's cards (ds/world/map_cards.py, ALTA_MAP_CARDS): no "Outpost" under what is none. Offline: no game.
Standalone: PYTHONPATH=. python tests/test_map_cards.py [part of a name]"""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import lawless, map_cards as C, map_places as M, producer, waymarks as W, windows, worldmap  # noqa: E402
from ds.world.jobs import Job  # noqa: E402
from tests import test_map_places as map_test  # noqa: E402
from tests.test_move_player import up  # noqa: E402
from tests.test_rejoin import view_call  # noqa: E402
from tests.support import start_file  # noqa: E402
from tests.test_waymarks import clean, on as started  # noqa: E402

EACH = "job,market,unknown,titles,waypoint"
REMOTE, SIMULATED = producer.DS_SYNC_REMOTE, producer.DS_SYNC_SIMULATED


def on(**more):
    """The whole server with every setting of the start file."""
    return started(**start_file(**more))


def told(entity):
    """(mode, {script: state}) of what the entity says now; it is written for real on the way."""
    entity.ds_lost()
    said = entity.ds_data(10_000)
    numbers = [one["id"] for one in said.told[2]]
    assert numbers == sorted(set(numbers)), numbers      # the game counts them up
    assert said.told[0] == entity.sync_mode
    return said.told[0], {one["script"]: one["state"] for one in said.told[2]}


def off():
    os.environ.pop(C.SWITCH, None)
    C._warned.clear()


def places(**now):
    off()
    ds, world, known = map_test.fresh(ALTA_MAP_PLACES="1", **now)
    return ds, world, known, M.joined(ds)


def test_the_layouts_fit():
    off()
    assert all(C.fits(word) for word in C.WORDS) and not C._warned


def test_off_is_as_before():
    off()
    assert C.words() == frozenset() and C.card("unknown", 5, 6)[0] == M.OUTPOST and C.modes() == {}
    assert all(C.mode(script) == REMOTE for script in M.RECIPES) and not set(M.RECIPES) & set(C.RECIPES)


def test_one_is_only_the_form_that_was_seen():
    """"1" never sends a mark as Simulated: that form was not seen for a mark. The others have to be named."""
    for said, want in (("1", {"job", "market"}), ("all", {"job", "market"}), ("1,unknown", {"job", "market", "unknown"}),
                       (EACH, set(C.WORDS))):
        off()
        os.environ[C.SWITCH] = said
        try:
            assert C.words() == want and not C._warned, (said, C.words())
            if "unknown" not in want:
                assert all(C.mode(C.card(what, 5, 6)[0]) == REMOTE for what in ("job", "market", "unknown", "ranch", "waypoint", "event"))
                assert C.modes() == {}
        finally:
            off()


def test_the_places():
    """Every "?" is the game's own; an outpost and a stronghold are what they were."""
    for said, unknown in (("unknown", C.UNKNOWN), ("1", M.OUTPOST), ("titles", M.OUTPOST), ("nonsense", M.OUTPOST)):
        ds, world, known, made = places(ALTA_MAP_CARDS=said)
        prison = next(p for p in known.places if p.kind == "Presidio")
        known.found["poi"].append(prison.key)
        run = map_test.Run(ds, prison.at).go(20)
        kinds = {}
        for key, (number, state, _) in made.marks.items():
            entity = world.producer.entities[number]
            mode, scripts = told(entity)
            place = known.by_key[key]
            want = unknown if state == "new" else M.OUTPOST if place.what == "outpost" else M.STRONGHOLD
            assert want in scripts and entity.quiet, (place.name, state, set(scripts))
            assert mode == (SIMULATED if want == C.UNKNOWN else REMOTE)
            assert {M.ANNOTATION, M.SEEN_BY} <= set(scripts)
            kinds[state, want] = kinds.get((state, want), 0) + 1
            if want == C.UNKNOWN:
                assert entity.archetype == "DR_NavigationMarker_Discoverable"
                assert scripts[M.ANNOTATION]["var_values"][3].netid == M.LAYER_MARKS
                assert [r.entity_id for r in scripts[M.SEEN_BY]["var_values"][0].items] == [3]
        assert ("new", unknown) in kinds and ("found", M.STRONGHOLD) in kinds, kinds
        assert made.on == set(M.STEPS) and max(run.bits) < 121_856
        print(f"   {said}: {kinds}")


def test_a_resting_card_costs_nothing_and_a_lost_one_comes_again():
    ds, world, known, made = places(ALTA_MAP_CARDS="unknown")
    run = map_test.Run(ds)
    run.lose = lambda n: n % 3 == 0
    run.go(20)
    run.lose = lambda n: False
    run.go(4)
    new = [number for number, state, _ in made.marks.values() if state == "new"]
    assert new and set(new) <= world.producer._shown
    quiet = run.bits[-1]
    for number in new:
        world.producer.entities[number].ds_lost()
    run.go(0.2)
    print(f"   {len(new)} of the game's own '?': {max(run.bits[-6:])} bits when all go out at once, {quiet} at rest")
    assert quiet < 1_000 < max(run.bits[-6:]) <= quiet + len(new) * M.FIRST_BITS
    assert not producer.ANNOUNCED


def test_every_other_mark_has_no_word_below():
    """The names the marks had in the run of the owner's note 63: none of them is an outpost."""
    off()
    os.environ[C.SWITCH] = "titles"
    try:
        for name in ("gear", "gear2", "ranch", "tent", "vendor", "prospector", "pickup 2007107546496", "safety", "event", "land"):
            script, values = C.card(name, 5, 6)
            assert script == C.CLAIM and (values[0].number, values[1].netid) == (5, 6), name
    finally:
        off()


def test_the_players_own_marks():
    """In the whole server with the owner's switches: job, ranch, tent, lost gear, waypoint."""
    want = {"job": C.JOB, "gear": C.CLAIM, "ranch": C.CLAIM, "tent": C.CLAIM, "waypoint": C.CLAIM}
    for words, own in ((EACH, set(want)), ("job,market,unknown,titles", set(want) - {"waypoint"}), ("1", {"job"})):
        off()
        with on(ALTA_MAP_CARDS=words) as g:
            s = g.server
            W._now.set(-73128, -100153)
            s.jobs.current = Job(1, "bounty", 1, "Clear the Quarry", "", "Outlander", 3, "Trinidad, Klamath", (-73_000.0, -60_000.0))
            x, y, z = s.world.player.position
            s.lost_gear.rows.append({"place": [x + 3000, y, z], "left": 600.0, "holds": [["stone", 1, {}]]})
            s.trade.placing.building.claims = lambda: [SimpleNamespace(kind="ranch", place=(x, y + 2000, z), holds=lambda *_: False),
                                                       SimpleNamespace(kind="tent", place=(x, y + 4000, z), holds=lambda *_: False)]
            g.play(seconds=6.0)
            marks = W._now.hand.marks
            assert set(marks) == set(want), marks
            for name, (number, (icon, _, title, _), _) in marks.items():
                mode, scripts = told(s.world.producer.entities[number])
                script = want[name] if name in own else M.OUTPOST
                assert script in scripts and (M.OUTPOST in scripts) == (name not in own), (name, set(scripts))
                assert mode == (SIMULATED if script == C.CLAIM else REMOTE)
                assert W.ON_COMPASS in scripts and number in W._now.named, name
                if script == C.CLAIM:
                    said = scripts[C.CLAIM]["var_values"]
                    assert (said[0].number, said[1].netid) == (title, icon), said
                if script == C.JOB:
                    task = scripts[C.TASK]
                    assert task["branch_value"] == C.TASK_BITS and task["var_values"][C.TASK_TITLE].number == title
            clean(g)
    off()


def test_events_and_the_black_market():
    off()
    with on(ALTA_MAP_CARDS="1,titles", ALTA_LAWLESS="1", ALTA_ANCIENT_TREES="1") as g:
        s, prod = g.server, g.server.world.producer
        g.play(seconds=2.0)
        g.game.call(*view_call(*up(s.world.player.position)))
        g.play(seconds=6.0)
        x, y, z = s.world.player.position
        events = s.world.world_events.marks
        events.wanted["near"] = ((x + 9_000, y, z), 3183, "An event")
        g.play(seconds=3.0)
        mode, scripts = told(prod.entities[events.shown["near"][0]])
        assert mode == SIMULATED and C.CLAIM in scripts and M.OUTPOST not in scripts
        hand = lawless.now().marks
        shown = {"m": ("market", (x + 5_000, y, z)), "l": ("land", (x + 7_000, y, z))}
        for key in list(hand.marks):
            hand._remove(key)
        for _ in range(8):                               # its own look would take ours away again: only its hands are asked here
            hand.show(s.world.clock, shown)
        mode, scripts = told(prod.entities[hand.marks["m"][0]])
        assert mode == REMOTE and scripts[C.MARKET]["branch_value"] == C.MARKET_BITS and M.OUTPOST not in scripts
        assert C.CLAIM in told(prod.entities[hand.marks["l"][0]])[1]
        clean(g)
    off()


def test_no_travelling_from_the_cards():
    """The map's window says so on the body, and only with a mark that would offer it."""
    for words, there in ((None, False), ("job,market,unknown", False), ("titles", True), ("waypoint", True), ("1", False)):
        off()
        more = {} if words is None else {"ALTA_MAP_CARDS": words}
        with on(**more) as g:
            state = dict(C._shape(611, 1))
            for opened in (None, "map"):
                said = windows.live_state(611, state, 3, {611: 9}, tuple(g.server.panels.windows), opened)["var_values"]
                assert said[worldmap.WINDOW_MAP].entity_id == worldmap.MAP_ID
                assert [a.netid for a in said[C.MODES].items] == [C.NO_TRAVEL] if there else C.MODES not in said, (words, said)
            g.play(seconds=1.0)
            clean(g)
    off()


def test_another_layout_is_not_sent():
    off()
    os.environ[C.SWITCH] = "unknown,titles"
    real = C.SHAPES[C.UNKNOWN, 1]
    C.SHAPES[C.UNKNOWN, 1] = (4, 6, {})
    try:
        assert C.card("unknown", 5, 6)[0] == M.OUTPOST and C._warned
        assert C.card("ranch", 5, 6)[0] == C.CLAIM
    finally:
        C.SHAPES[C.UNKNOWN, 1] = real
        off()


if __name__ == "__main__":
    part = sys.argv[1] if len(sys.argv) > 1 else ""
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and part in name:
            test()
            print(name, "ok")
    print("all passed")
