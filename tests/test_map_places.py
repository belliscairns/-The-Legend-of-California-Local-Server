"""What is drawn on the map (ds/world/map_places.py, ALTA_MAP_PLACES) and producer.Entity.quiet. Offline: no game.
Standalone: PYTHONPATH=. python tests/test_map_places.py"""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import map_places as M, outpost_marks, outposts, producer, spawns, zones  # noqa: E402

START = spawns.COAST_SPAWN
NAMES = (M.SWITCH, M.MOST_SWITCH, "ALTA_MAP", "ALTA_MAP_ZOOM", "ALTA_OUTPOSTS", "ALTA_OUTPOST_MARKS", "ALTA_WORLD_SKIP",
         "ALTA_WORLD_SHARE")


def fresh(**now):
    for name in NAMES:
        os.environ.pop(name, None)
    os.environ.update({"ALTA_MAP": "1", "ALTA_MAP_ZOOM": "1", "ALTA_OUTPOSTS": "1", **now})
    producer.ANNOUNCED.clear()
    M._texts.clear()
    M._warned.clear()
    known = outposts.Outposts(outposts.table(), zones.Zones.load(START), START, "622", lambda text: None)
    world = SimpleNamespace(producer=producer.WorldStateProducer(), things={}, room_bits=60_000, outposts=known,
                            player=SimpleNamespace(position=START, entity_id=3), start=START, life=SimpleNamespace(managers=[known]))
    world.used_bits = lambda wild=True: 0
    ds = SimpleNamespace(world=world, body_entity_id=3)
    return ds, world, known


class Run:
    """The server's loop: four looks and some thirty messages a second; every message arrives unless `lose` says no."""

    def __init__(self, ds, at=START):
        self.ds, self.at, self.clock, self.bits, self.lose = ds, list(at[:2]), 0.0, [], lambda n: False

    def go(self, seconds):
        world = self.ds.world
        for n in range(round(seconds * 28)):
            if n % 7 == 0:
                for manager in list(world.life.managers):
                    manager.step(self.clock, *self.at)
            self.clock += 1 / 28
            message = world.producer.produce_frame_bits(world.producer.frame_index + 2, max_bits=121_856)
            assert not world.producer.failures, world.producer.failures
            self.bits.append(message.num_bits)
            (world.producer.lost if self.lose(n) else world.producer.arrived)(world.producer.sent)
        return self


def values(entity, script):
    entity.ds_lost()
    told = entity.ds_data(10_000).told
    return next(one["state"]["var_values"] for one in told[2] if one["script"] == script)


def test_off_is_nothing():
    ds, world, _ = fresh()
    assert M.joined(ds) is None and len(world.life.managers) == 1 and not producer.ANNOUNCED


def test_layouts_fit():
    assert [M.misfit(step) for step in M.STEPS] == ["", "", ""]


def test_first_minute():
    ds, world, known = fresh(ALTA_MAP_PLACES="1")
    made = M.joined(ds)
    run = Run(ds).go(20)
    e = world.producer.entities
    assert all(9440 <= n <= 9479 for n in e)
    states = [mark[1] for mark in made.marks.values()]
    assert made.marks[known.starter().key][1] == "found" and "new" in states
    for key, (_, state, _) in made.marks.items():        # READ: a "?" only where the region is open
        assert state == "found" or made.regions.at(*known.by_key[key].at[:2]) in known.regions, key
    here = made.regions.at(*START[:2])
    assert here == 25 and known.regions == [here]        # MEASURED run 030454
    said = values(e[9440], M.FOG)
    assert said[1].items == (25.0,) or list(said[1].items) == [25.0]
    assert len(said[0].items) == 90
    tier = made.regions.tiers[here]
    said = values(e[9440 + tier], M.OUTLINE)
    assert list(said[0].items) == [25.0] and said[1].netid == M.TIERS[tier]
    print(f"   start: {len(made.marks)} marks; quiet message {run.bits[-1]} bits, largest {max(run.bits)}")
    assert not producer.ANNOUNCED                        # the game has them all by now


def test_the_regions():
    _, _, known = fresh()
    regions = M.load_regions(known)
    assert regions.all == tuple(range(90)) and regions.at(-800_000, 0) is None and regions.at(9e9, 0) is None
    assert set(regions.tiers) == set(range(90)) and set(regions.tiers.values()) == {1, 2, 3, 4}
    print("   regions of danger 1 to 4:", [list(regions.tiers.values()).count(t) for t in (1, 2, 3, 4)])
    known.seed = "7"
    assert M.load_regions(known) is None


def test_another_world_has_no_fog():
    ds, world, known = fresh(ALTA_MAP_PLACES="1")
    known.seed = "7"
    made = M.joined(ds)
    assert made.on == {"places"}
    Run(ds).go(8)
    assert 9440 not in world.producer.entities and len(made.marks) > 3 and "regions" not in known.state()


def test_quiet_costs_nothing():
    ds, world, known = fresh(ALTA_MAP_PLACES="1")
    known.regions = list(range(90))                      # all found: the largest cover there is
    world.producer.produce_frame_bits(2)
    empty = world.producer.produce_frame_bits(4).num_bits
    made = M.joined(ds)
    assert Run(ds).go(20).bits[-1] <= empty + 16
    mark = world.producer.entities[next(n for n, state, _ in made.marks.values() if state == "new")]
    one = producer.WorldStateProducer.build_entity(mark, 9_000, None).num_bits
    mark.ds_lost()
    whole = producer.WorldStateProducer.build_entity(mark, 9_002, mark.ds_data(9_002)).num_bits
    cover, outline = world.producer.entities[9440], world.producer.entities[9444]
    cover.ds_lost(), outline.ds_lost()
    sizes = cover.ds_data(9_002).num_bits, outline.ds_data(9_002).num_bits
    print(f"   a mark: {one} bits, {whole} with its scripts; the largest cover {sizes[0]}, the largest outline {sizes[1]}")
    assert whole <= M.FIRST_BITS and sizes[0] <= M.FOG_BITS and sizes[1] <= M.OUTLINE_BITS


def test_another_region_and_finding():
    ds, world, known = fresh(ALTA_MAP_PLACES="1")
    made = M.joined(ds)
    run = Run(ds).go(20)
    before = set(made.marks)
    prison = next(p for p in known.places if p.kind == "Presidio")
    region = made.regions.at(*prison.at[:2])
    run.at = [prison.at[0] + 20_000, prison.at[1]]
    assert made.regions.at(*run.at) == region
    run.go(20)
    assert known.regions == [25, region] and list(values(world.producer.entities[9440], M.FOG)[1].items) == [25.0, float(region)]
    assert set(made.marks) - before and made.marks[prison.key][1] == "new"
    run.at = list(prison.at[:2])
    run.go(5)
    number, state, _ = made.marks[prison.key]
    assert state == "found" and world.producer.entities[number].archetype == "DR_NavigationMarker_CombatPoi"
    info = world.producer.entities[values(world.producer.entities[number], M.STRONGHOLD)[4].entity_id]
    said = values(info, M.INFO)
    assert said[2].netid == M.TIERS[prison.tier] and said[1].netid == M.SIZE_NUMBER["medium"]


def test_lost_messages_and_long_walk():
    ds, world, known = fresh(ALTA_MAP_PLACES="1", ALTA_MAP_PLACES_MOST="25")
    made = M.joined(ds)
    run = Run(ds)
    run.lose = lambda n: n % 3 == 0
    for place in known.places[::12]:
        run.at = list(place.at[:2])
        run.go(6)
        assert len(made.marks) <= 25 and made.on == set(M.STEPS)
        numbers = [mark[0] for mark in made.marks.values()]
        assert len(set(numbers)) == len(numbers) and not set(numbers) & set(made._free)
        assert sum(9440 <= n <= 9479 for n in world.producer.entities) <= 40
    run.lose = lambda n: False
    run.go(12)
    assert len(made.marks) == 25 and {mark[0] for mark in made.marks.values()} <= world.producer._shown
    print(f"   largest message {max(run.bits)} bits, names used {len(M._texts)}")


def test_the_nearest_always_have_a_mark():
    """Checker, 24 December: with all marks used, the places nearest to the player were the ones left without."""
    ds, world, known = fresh(ALTA_MAP_PLACES="1")
    known.regions = list(range(90))
    made = M.joined(ds)
    run = Run(ds).go(15)
    for place in known.places[::60]:
        run.at = list(place.at[:2])
        run.go(12)
        for _ in range(3):
            run.at[0] += 15_000
            run.go(5)
            nearest = [p.key for p, _ in made.wanted(known, *run.at)[:M.MOST - M.SLACK]]
            assert set(nearest) <= set(made.marks) and len(made.marks) <= M.MOST


def test_a_diamond_waits_for_what_it_names():
    """Checker: the message with the size and the danger gets lost; the mark that names it must not go out before it."""
    ds, world, known = fresh(ALTA_MAP_PLACES="places")
    made = M.joined(ds)
    prison = next(p for p in known.places if p.kind == "Presidio")
    known.found["poi"].append(prison.key)
    run = Run(ds, prison.at)
    run.lose = lambda n: True
    run.go(3)
    assert made.infos and prison.key not in made.marks
    run.lose = lambda n: False
    run.go(4)
    assert prison.key in made.marks


def test_a_join_that_ends_early_leaves_no_texts():
    ds, world, _ = fresh(ALTA_MAP_PLACES="1")
    M.joined(ds)
    Run(ds).go(1)
    assert producer.ANNOUNCED
    M.joined(ds)
    assert not producer.ANNOUNCED


def test_letters_the_game_cannot_be_sent():
    fresh()
    assert M.MapPlaces._text("House of La Cañada") == M.TEXT_FIRST and "House of La Canada" in M._texts


def test_numbers_are_ours_alone():
    from ds.world import gameplay, give, mail_window
    ours = {M.FOG_ID, *M.OUTLINE_IDS.values(), *M.INFO_IDS, *M.MARK_IDS}
    assert not ours & {*gameplay.WORN_IDS, *mail_window.LETTER_IDS, *give.GIVEN_IDS}


def test_kept_in_the_save():
    ds, world, known = fresh(ALTA_MAP_PLACES="1")
    base = {"version": 1, "seed": "622", "source": known.source, "outposts": [], "points": [], "areas": [1]}
    known.restore({**base, "regions": [3, 4, 4, "x", 700]})
    assert known.state()["regions"] == [3, 4]
    M.joined(ds)
    Run(ds).go(3)
    assert known.regions == [3, 4, 25] == known.state()["regions"]
    ds, world, known = fresh(ALTA_MAP_PLACES="1")        # a save from before: the found places tell
    place = next(p for p in known.places if p.what == "poi")
    known.restore({**base, "points": [place.key]})
    assert "regions" not in known.state()
    made = M.joined(ds)
    Run(ds).go(3)
    assert known.regions == [made.regions.at(*place.at[:2]), 25]


def test_takes_over_and_rejoins():
    ds, world, _ = fresh(ALTA_MAP_PLACES="1", ALTA_OUTPOST_MARKS="marks,banner")
    old = outpost_marks.from_env(world, 3)
    first = M.joined(ds)
    assert old.on == {"banner"}
    second = M.joined(ds)
    assert first not in world.life.managers and second in world.life.managers


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
