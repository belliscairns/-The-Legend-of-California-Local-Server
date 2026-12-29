"""The 90 sub zones as the unit of discovery (ds/world/subzones.py, ALTA_SUBZONES), with the real parts of the server and in the
whole server with a stand-in for the game. Standalone: `python tests/test_subzones.py [part of a name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import challenges, discovery, events, hud_track, map_fog, map_places as M, plant_gone, producer, progression, subzones as Z  # noqa: E402
from tests import test_map_places as map_test  # noqa: E402
from tests.test_challenges import On, how_many  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_rejoin import Clock  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402
from tests.test_world_start import KEPT, One  # noqa: E402

COMPANY, OWN = "CRI_Journal_Discovery_4", "CRI_Journal_Player_Exploration_5"      # 80 and 90 sub zones


def begun(**more):
    """The map's part of a server, with this module as the server would add it."""
    ds, world, known = map_test.fresh(ALTA_MAP_PLACES="1", ALTA_MAP_FOG="", ALTA_SUBZONES="1", **more)
    made = Z.joined(ds)
    return ds, world, known, made


def ended():
    os.environ.pop("ALTA_SUBZONES", None)
    os.environ.pop("ALTA_MAP_FOG", None)
    Z._now = None
    events.forget()


def middle(made, region):
    """A place well inside the region."""
    r = made.regions
    for row in range(0, r.height, 4):
        for column in range(0, r.width, 4):
            x, y = r.x0 + (column + 0.5) * r.cell, r.y0 + (row + 0.5) * r.cell
            if r.at(x, y) == region and all(r.at(x + dx * r.cell, y + dy * r.cell) == region for dx in (-2, 0, 2) for dy in (-2, 0, 2)):
                return x, y
    raise AssertionError(region)


def test_off_is_nothing():
    ds, world, known = map_test.fresh(ALTA_MAP_PLACES="1")
    os.environ.pop("ALTA_SUBZONES", None)
    assert Z.joined(ds) is None and len(world.life.managers) == 1
    assert Z.adds([], {"what": "area"}, 0) is None and Z.place_name(world, 0, 0) == "" and Z.number_of("Stockton") is None
    assert not Z.speaks(world) and not any(Z.holds(n) for n in plant_gone.NUMBERS)
    tiers = {r: 3 for r in range(90)}
    was = [(9440 + t, t, tuple(r for r in range(90) if tiers[r] == t)[-24:]) for t in (1, 2, 3, 4)]
    assert Z.outlines(range(90), tiers, 24, M.OUTLINE_IDS) == was


def test_every_region_has_its_own_name():
    try:
        _, _, _, made = begun()
        assert set(made.names) == set(range(90)) and len({n.lower() for n in made.names.values()}) == 90
        assert all(0 < len(n) <= hud_track.LETTERS for n in made.names.values())
        assert sorted(made.by_text.values()) == list(range(23900, 23990))
        assert Z.name_regions(made.regions, made.known.areas) == made.names          # the same at every start
        print("   ", ", ".join(list(made.names.values())[:12]))
    finally:
        ended()


def test_all_90_can_be_counted():
    with On() as g:
        try:
            ds, world, known, made = begun()
            for region in range(90):
                x, y = middle(made, region)
                made.step(region, x, y), made.step(region + 0.5, x, y)               # standing there counts once
                g.t.on_event("discover", {"what": "area", "name": f"an area {region}", "tier": 1})     # the 56 count no more
                assert how_many(g.t, COMPANY, "Discover Subzones") == region + 1
            assert how_many(g.t, OWN, "Discover Subzones") == 90 == len(made.been)
            assert how_many(g.t, OWN, "Discover Outposts") == 0
            assert any("Subzones" in line for line in g.lines), g.lines[:3]
        finally:
            ended()


def test_an_older_count_is_not_doubled():
    with On() as g:
        try:
            for name in ("a", "b", "c", "d"):            # without the switch, as before: 4 areas
                g.t.on_event("discover", {"what": "area", "name": name, "tier": 1})
            assert how_many(g.t, OWN, "Discover Subzones") == 4
            ds, world, known, made = begun()
            known.regions = [1, 2]                       # the save's map: 2 regions
            made.step(0, *middle(made, 1))
            assert made.been == [1, 2] and how_many(g.t, OWN, "Discover Subzones") == 4            # nothing is taken away
            for n, region in enumerate((3, 4, 5)):
                made.step(n, *middle(made, region))
            assert how_many(g.t, OWN, "Discover Subzones") == 5                                    # 5 regions, not 4 + 3
        finally:
            ended()


def test_the_save():
    with On() as g:
        try:
            ds, world, known, made = begun()
            for region in (7, 8):
                made.step(0, *middle(made, region))
            kept = made.dump()
            again = Z._now = Z.SubZones(ds, known, made.regions, made.on)
            again.load(kept)
            again.step(0, *middle(made, 8))
            assert again.been == [7, 8] and how_many(g.t, OWN, "Discover Subzones") == 2
            for wrong in (None, {}, {"been": 3}, {"seed": "7", "been": [1]}, {"seed": "622", "been": ["x", 200, True, 5, 5]}):
                one = Z.SubZones(ds, known, made.regions, made.on)
                one.load(wrong)
                assert one.been == ([5] if wrong and wrong.get("seed") == "622" else []), wrong
            # /explored all opened the whole map of an old save: only where it found a place is taken over
            known.regions = list(range(90))
            place = known.places[0]
            known.found[place.what].append(place.key)
            old = Z.SubZones(ds, known, made.regions, made.on)
            old.take_over()
            assert old.been == [made.regions.at(*place.at[:2])]
        finally:
            ended()


def test_all_regions_keep_their_colour():
    try:
        ds, world, known, made = begun()
        known.regions = list(range(90))
        places = M.joined(ds)
        map_test.Run(ds).go(20)
        e, seen = world.producer.entities, []
        for number, tier, _ in Z.outlines(known.regions, made.regions.tiers, 24, M.OUTLINE_IDS):
            if number in e:
                said = map_test.values(e[number], M.OUTLINE)
                assert said[1].netid == M.TIERS[tier] and 1 <= len(said[0].items) <= 24
                assert all(made.regions.tiers[int(r)] == tier for r in said[0].items)
                seen += map(int, said[0].items)
        assert sorted(seen) == list(range(90)), "each of the 90 once"
        assert {n for n in e if 13320 <= n < 13328} == {13324, 13326} == {n for n in e if Z.holds(n)}
        assert "tiers" in places.on
        lists = map_fog.after(places, known, *map_test.START[:2])
        assert {n: rows for n, rows in lists.items() if rows} == {n: rows for n, rows in places.lists.items() if rows}
        before = {n: places.lists[n] for n in (9443, 13324)}                       # a list only grows: nothing moves to another
        assert before[9443] == tuple(r for r in range(90) if made.regions.tiers[r] == 3)[:24]
        assert not any(Z.holds(n) for n in [n for n in plant_gone.NUMBERS if not Z.holds(n)])
    finally:
        ended()


def on(**more):
    progression._kept.clear()                            # what the server of another test counted
    progression._last = None
    return Started(**{**switches(), "ALTA_SUBZONES": "1", **more})


def test_in_the_whole_server():
    with on() as g:
        g.play(seconds=8.0)
        me, world = Z._now, g.server.world
        region = me.regions.at(*world.player.position[:2])
        name = me.names[region]
        assert me.been == [region]
        assert hud_track._now.area[1] in (name, discovery.place_here(world, *world.player.position[:2]) or "") or hud_track._now.numbers[1] == 23900 + region
        assert how_many(challenges.current, OWN, "Discover Subzones") == 1, (challenges.current.counts, me.been)
        banner = discovery._now
        assert (banner.banner or (0, 0))[1] == 23900 + region or any(q[1] == name for q in banner.queue), (banner.banner, banner.queue)
        assert not [q for q in banner.queue if q[0] == "zone" and q[1] != name]                    # no second banner for the area
        assert all(producer.ANNOUNCED[n] == me.names[n - 23900] for n in producer.ANNOUNCED if Z.is_own(n))
        assert not g.faults.lines and not g.server.world_errors, g.faults.lines
        print("   ", name, "| bits", world.used_bits())


def test_a_rejoin_and_a_new_server():
    kept = dict(os.environ)
    more = {**switches(), **KEPT, "ALTA_SUBZONES": "1", "ALTA_SPAWNS": ""}
    try:
        with Clock() as clock:
            v = One("subzones", clock, **more).join(seconds=5.0)
            first = list(Z._now.been)
            region = (first[0] + 1) % 90
            Z._now.step(1.0, *middle(Z._now, region))
            assert Z._now.been == [first[0], region] and how_many(challenges.current, OWN, "Discover Subzones") == 2
            v.play(seconds=1.0)
            v.leave()
            v.join(place=None, seconds=3.0)
            assert Z._now.been == [first[0], region] and how_many(challenges.current, OWN, "Discover Subzones") == 2
            v.leave()
            assert v.s.keeper.close()
            v = One("subzones", clock, **more).join(place=None, seconds=3.0)
            assert Z._now.been == [first[0], region] and how_many(challenges.current, OWN, "Discover Subzones") == 2
            assert v.s.keeper.close()
    finally:
        os.environ.clear()
        os.environ.update(kept)


if __name__ == "__main__":
    from tests.support import run
    run(globals())
