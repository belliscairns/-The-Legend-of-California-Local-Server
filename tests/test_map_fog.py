"""The cover of the map of the key M (ds/world/map_fog.py, ALTA_MAP_FOG, /explored; map_places.py part `fog`). Offline: no game.

The first tests are small ones on the map's own parts. The `play` tests run the whole server with every switch of
run_everything.bat and a stand-in for the game: a new character, walking, a place, the command, the saved file, another join.
`test_off_is_the_server_of_before` plays one visit in a program of its own, here and in the server from before this file, and
compares every byte of the world messages. The server from before is made from this tree itself: the few lines the feature
wrote into files that were there are put back (PUT_BACK) and map_fog.py cannot be loaded. So the test compares wherever the
tree lies, also after a merge, and it FAILS when it cannot. Where the copy the swarm started from is at hand it is used too.
Since 25 December run_everything.bat sets ALTA_MAP_FOG itself (the four parts by name, each SEEN: note 8 of swarm 12). So
"the start file" is no longer "this feature off": the off base of the comparison is the start file's switches with this
feature's own switch taken out (`visit(..., without=)`), the start file's own line is checked and played as it is, and a
play test that wants the feature off or in part says so itself.
The `no part` tests: without its part of ALTA_MAP_FOG no command makes the server send a form that was never SEEN.
Standalone: PYTHONPATH=. python tests/test_map_fog.py [a word of a test's name ...]"""
import hashlib
import importlib.util
import os
import random
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from ds.world import map_fog as F, map_places as M, outposts, producer, spawns  # noqa: E402
from tests import test_map_places as T  # noqa: E402
from tests.support import run  # noqa: E402

UP = os.path.dirname(HERE)                               # where a worker's copy lies: beside its scratch, under the swarm's folder
BEFORE = (os.path.join(UP, "scratch", "before"), os.path.join(os.path.dirname(UP), "base"))    # copies of the server from before this file
START = spawns.COAST_SPAWN
SEA = (-812_000.0, -812_000.0)                           # the north-west corner of the map: no region


def fresh(**now):
    os.environ.pop(F.SWITCH, None)
    F._warned.clear()
    F._kept.clear()
    return T.fresh(**{"ALTA_MAP_PLACES": "fog", **now})


def said(world):
    """(how many regions the cover names in all, the ones it names as found) as the game is told; None without a cover."""
    cover = world.producer.entities.get(M.FOG_ID)
    if cover is None:
        return None
    values = T.values(cover, M.FOG)
    return len(values[0].items), [int(r) for r in values[1].items] if 1 in values else []


def border(regions, x, y, known=()):
    """A piece of border that runs north to south, land on both sides: (the west edge of the first square of the other region,
    the y of the row, the other region). West of it three squares of the region that holds x, y, east of it six of the other,
    two rows up and down as well. `known`: regions the other one must not be."""
    cell, mine = regions.cell, regions.at(x, y)
    first = (int((x - regions.x0) // cell), int((y - regions.y0) // cell))
    seen, todo = {first}, [first]
    for column, row in todo:                             # every square of the region, from the nearest on
        east = regions.at(regions.x0 + (column + 1.5) * cell, regions.y0 + (row + 0.5) * cell)
        if east is not None and east != mine and east not in known and all(
                regions.at(regions.x0 + (column + 1.5 + a) * cell, regions.y0 + (row + 0.5 + b) * cell) == (mine if a < 0 else east)
                for a in range(-3, 6) for b in range(-2, 3)):
            return regions.x0 + (column + 1) * cell, regions.y0 + (row + 0.5) * cell, east
        for step in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            there = (column + step[0], row + step[1])
            if there not in seen and regions.at(regions.x0 + (there[0] + 0.5) * cell, regions.y0 + (there[1] + 0.5) * cell) == mine:
                seen.add(there)
                todo.append(there)
    raise AssertionError(f"region {mine} has no straight piece of border")


# --- the map's own parts ---------------------------------------------------------------------------------------------------
def test_the_parts():
    assert F.parts("") == F.parts("0") == F.parts("off") == frozenset()
    assert F.parts("1") == F.parts("on") == {"deep", "empty", "shorter", "anew"} == set(F.PARTS)
    assert F.parts(" Deep ") == {"deep"} and F.parts("empty,deep") == {"deep", "empty"} and F.parts("anew, shorter") == {"shorter", "anew"}
    assert set(F.UNSEEN) == set(F.PARTS) - {"deep"}, "every part that lets a form out that was never SEEN says which"
    assert F.parts("depp") == frozenset() and "depp" in F._warned, "a word that is nothing is said once and switches nothing on"
    F._warned.clear()


def test_off_the_hooks_give_what_was_there():
    ds, world, known = fresh()
    made = M.joined(ds)
    dice = random.Random(8)
    for _ in range(3000):
        x, y = dice.uniform(-820_000, 825_000), dice.uniform(-820_000, 825_000)
        found = dice.sample(range(90), dice.randrange(0, 5))
        assert F.here(made.regions, found, x, y) == made.regions.at(x, y)
    assert not F.cover_alone(made, M.FOG_ID) and not F.cover_alone(made, M.OUTLINE_IDS[1])
    assert F.listed(made, (3, 4)) == (3, 4) and F.listed(made, ()) == ()
    for number in (M.FOG_ID, *M.OUTLINE_IDS.values()):   # nothing is noted yet and no thing is there: every list as it comes
        assert F.told(made, number, (3, 4)) == (3, 4) and F.told(made, number, ()) == () and F.needs(made, number, ()) is None
    T.Run(ds).go(3)
    assert made.lists[M.FOG_ID] == (25,) and M.FOG_ID in world.producer.entities
    for longer in ((25,), (25, 3), (7,), tuple(range(90))):                      # as long or longer: as it comes
        assert F.told(made, M.FOG_ID, longer) is longer and F.needs(made, M.FOG_ID, longer) is None
    assert not F._kept and not [e for e in world.producer.entities.values() if e.leaving]


def test_deep_two_squares_inside():
    """READ: ZoneHysteresisTexelDepth 2. Off: at the first square, as before."""
    for deep in (False, True):
        ds, world, known = fresh(**({"ALTA_MAP_FOG": "deep"} if deep else {}))
        made = M.joined(ds)
        run_ = T.Run(ds).go(3)
        assert known.regions == [25], "the first region of a new character opens where he stands, deep or not"
        regions, cell = made.regions, made.regions.cell
        edge, y, other = border(regions, *START[:2])
        opened = None
        for squares in range(-3, 6):                     # from three squares before the border to five behind it
            run_.at = [edge + squares * cell + cell / 2, y]
            run_.go(0.5)
            if opened is None and other in known.regions:
                opened = squares
        assert opened == (2 if deep else 0), (deep, opened)
        assert said(world) == (90, [25, other])
        text = F.command(ds_with_player(ds, (edge + cell / 2, y)), "")
        assert "2 of 90" in text and "is uncovered" in text
    print("   a region opens on its first square without the switch, two squares (16 m) inside with deep")


def test_deep_the_sea_holds_nothing_back():
    ds, world, known = fresh(ALTA_MAP_FOG="deep")
    made = M.joined(ds)
    regions, cell = made.regions, made.regions.cell
    coast = None
    for row in range(40, regions.height - 40, 7):        # a square of land with the sea two squares to its west and no other region near
        for column in range(40, regions.width - 40, 7):
            x, y = regions.x0 + (column + 0.5) * cell, regions.y0 + (row + 0.5) * cell
            mine = regions.at(x, y)
            around = {regions.at(x + a * cell, y + b * cell) for a in range(-2, 3) for b in range(-2, 3)}
            if mine is not None and mine != 25 and around == {mine, None}:
                coast = (x, y, mine)
                break
        if coast:
            break
    assert coast, "no such shore"
    assert F.here(regions, [25], *coast[:2]) == coast[2], "a shore opens its region: the sea is no other region"
    assert F.here(regions, [], *coast[:2]) == coast[2] and F.here(regions, [coast[2]], *coast[:2]) == coast[2]
    assert F.here(regions, [25], regions.x0 + 5 * cell, regions.y0 + 5 * cell) is None, "the open sea is no region"


def ds_with_player(ds, at):
    ds.world.player.position = (at[0], at[1], START[2])
    return ds


def test_empty_the_cover_before_anything_is_found():
    sea = SEA
    for part in ("", "empty"):
        ds, world, known = fresh(**({"ALTA_MAP_FOG": part} if part else {}))
        made = M.joined(ds)
        assert made.regions.at(*sea) is None
        run_ = T.Run(ds, sea).go(3)
        assert known.regions == []
        if not part:
            assert said(world) is None, "as before: no cover while nothing is found, the whole map is open"
            continue
        assert said(world) == (90, []), "all 90 named, none found: all is covered"
        cover = world.producer.entities[M.FOG_ID]
        cover.ds_lost()
        told = cover.ds_data(10_000)
        assert set(next(one["state"]["var_values"] for one in told.told[2] if one["script"] == M.FOG)) == {0}, "member 1 is left out"
        run_.at = list(START[:2])
        run_.go(1)
        assert known.regions == [25] and said(world) == (90, [25]), "the first step on land opens its region"
    ds, world, known = fresh(ALTA_MAP_FOG="empty", ALTA_MAP_PLACES="fog,tiers")
    made = M.joined(ds)
    run_ = T.Run(ds, sea).go(3)
    assert said(world) == (90, []) and not [n for n in M.OUTLINE_IDS.values() if n in world.producer.entities], "an outline of no region is never made"
    run_.at = list(START[:2])
    run_.go(2)
    assert said(world) == (90, [25]) and M.OUTLINE_IDS[made.regions.tiers[25]] in world.producer.entities
    print("   nothing found: no cover without the switch (the map is open), a cover that names no found region with empty")


def test_nothing_found_is_written_by_leaving_the_list_out():
    """An empty list in the place of member 1 says "this member changed and nothing in it did": another form. Never sent."""
    from ds.world.inventory import ListOf
    ds, world, known = fresh(ALTA_MAP_FOG="anew,empty")
    made = M.joined(ds)
    T.Run(ds).go(3)
    every = ListOf(*map(float, made.regions.all))

    def bytes_of(values):
        return spawns.encode_ds_data(made._drawn(M.FOG, values, M.LAYER_FOG), producer.DS_SYNC_REMOTE).to_bytes()
    assert bytes_of({0: every}) != bytes_of({0: every, 1: ListOf()})
    first = world.producer.entities[M.FOG_ID]
    F._shows[made] = ()
    T.Run(ds).go(2)
    cover = world.producer.entities[M.FOG_ID]
    assert cover is not first, "a cover the game has cannot be told an empty list: it left, and this is a new one"
    assert 1 not in T.values(cover, M.FOG)
    cover.ds_lost()
    told = next(one["state"]["var_values"] for one in cover.ds_data(10_001).told[2] if one["script"] == M.FOG)
    assert set(told) == {0}


def test_show_is_a_test_of_the_picture_only():
    ds, world, known = fresh(ALTA_MAP_FOG="shorter,anew,empty")
    made = M.joined(ds)
    ds_with_player(ds, START)
    run_ = T.Run(ds).go(3)
    assert said(world) == (90, [25])
    text = F.command(ds, "show 60")
    assert "60 regions" in text and "(25) last" in text
    run_.go(1)
    total, found = said(world)
    assert total == 90 and len(found) == 60 == len(set(found)) and found[-1] == 25 and known.regions == [25]
    spots = F.middles(made.regions)
    far = [__import__("math").dist(spots[r], START[:2]) for r in found[:-1]]
    assert far == sorted(far) and len(spots) == 90, "the nearest regions, nearest first"
    assert "A test shows 60 regions" in F.command(ds, "") and "1 of 90" in F.command(ds, "")
    F.command(ds, "show 51")
    run_.go(1)
    assert len(said(world)[1]) == 51 and said(world)[1][-1] == 25
    before = world.producer.entities[M.FOG_ID]
    F.command(ds, "show 0")
    run_.go(0.25)
    assert before.leaving, "the cover with 51 regions leaves the world: no message can empty its list"
    run_.go(2)
    anew = world.producer.entities[M.FOG_ID]
    assert anew is not before and not anew.leaving and said(world) == (90, []), "and a new one says: none found"
    assert F.command(ds, "show off").startswith("The test is over") and F.command(ds, "show off") == "No test was on."
    run_.go(1)
    assert world.producer.entities[M.FOG_ID] is anew, "a list that grows goes to the cover that is there"
    assert said(world) == (90, [25]) and known.regions == [25] and known.state()["regions"] == [25]
    second = M.joined(ds)                                # another join: the test of the join before is gone with it
    F.command(ds, "show 3")
    third = M.joined(ds)
    assert F.listed(third, (25,)) == (25,) and second is not third


def test_all_and_none_and_what_cannot_be_done():
    ds, world, known = fresh(ALTA_MAP_PLACES="1", ALTA_MAP_FOG="shorter,anew")
    made = M.joined(ds)
    ds_with_player(ds, START)
    run_ = T.Run(ds).go(3)
    for wrong in ("show", "show 91", "show -1", "show many", "show 3 4", "everything", "all now"):
        try:
            F.command(ds, wrong)
        except ValueError as ex:
            assert "/explored" in str(ex), ex
        else:
            raise AssertionError(wrong)
    assert known.regions == [25] and made not in F._shows
    assert "All 90" in F.command(ds, "all")
    run_.go(2)
    assert known.regions[0] == 25 and sorted(known.regions) == list(range(90)) and said(world) == (90, known.regions)
    assert len([n for n in M.OUTLINE_IDS.values() if n in world.producer.entities]) > 1, "this test wants outlines of more than one danger"
    assert len(known.state()["regions"]) == 90
    place = next(p for p in known.places if p.what == "poi" and made.regions.at(*p.at[:2]) not in (None, 25))
    known.found["poi"].append(place.key)
    assert "1 of 90" in F.command(ds, "none")
    run_.go(2)
    assert known.regions == [25] and said(world) == (90, [25]), "where one stands; a place found elsewhere does not open its region again"
    tier = made.regions.tiers[25]
    gone = [n for t, n in M.OUTLINE_IDS.items() if t != tier and n in world.producer.entities]
    assert not gone and M.OUTLINE_IDS[tier] in world.producer.entities, "the outline of a danger with no open region left the map"
    assert [int(r) for r in T.values(world.producer.entities[M.OUTLINE_IDS[tier]], M.OUTLINE)[0].items] == [25]
    ds_with_player(ds, SEA)
    run_.at = list(ds.world.player.position[:2])
    text = F.command(ds, "none")
    there = made.regions.at(*place.at[:2])
    assert known.regions == [there] and "1 of 90" in text, "in the sea: what the found places tell, as for a save from before"
    assert "no region" in F.command(ds, "")
    for part in ("", "empty"):                           # nothing at all is left: in the sea, and no place was ever found
        ds, world, known = fresh(ALTA_MAP_FOG="anew," + part)
        made = M.joined(ds)
        ds_with_player(ds, START)
        run_ = T.Run(ds).go(3)
        first = world.producer.entities[M.FOG_ID]
        ds_with_player(ds, SEA)
        run_.at = list(SEA)
        text = F.command(ds, "none")
        run_.go(3)
        assert known.regions == [] and "regions" not in known.state()
        if part:
            assert "covered again: 0 of 90" in text and said(world) == (90, []) and world.producer.entities[M.FOG_ID] is not first
        else:
            assert "Nothing is uncovered now" in text and "looks open" in text and said(world) is None, "as with nothing found before"
        ds_with_player(ds, START)
        run_.at = list(START[:2])
        run_.go(3)
        assert known.regions == [25] and said(world) == (90, [25]), "the first region opens where he stands, and the cover is there"
    ds, world, known = fresh(ALTA_MAP_PLACES="places")   # the map without its cover
    M.joined(ds)
    ds_with_player(ds, START)
    for words in ("", "all", "show 5"):
        try:
            F.command(ds, words)
        except ValueError as ex:
            assert "ALTA_MAP_PLACES" in str(ex)
        else:
            raise AssertionError(words)
    assert known.regions == []
    ds, world, known = fresh()
    M.joined(ds)
    ds_with_player(ds, START)
    try:
        F.command(ds, "show 5")                          # before the first look: the cover is not there yet
    except ValueError as ex:
        assert "not on the map now" in str(ex)
    else:
        raise AssertionError("a test before there is a cover")


def things(world):
    return {n: world.producer.entities[n] for n in (M.FOG_ID, *M.OUTLINE_IDS.values()) if n in world.producer.entities}


def outlined(world):
    """{an outline's number: the regions the game is told}. As `said`, it asks the thing for its scripts: look at _due first."""
    return {n: [int(r) for r in T.values(e, M.OUTLINE)[0].items] for n, e in things(world).items() if n != M.FOG_ID}


def refused(ds, words, *parts_named):
    """The command refuses and names exactly these parts; what is found and what is shown stay as they were."""
    known, made = outposts.of(ds.world), F.now(ds.world)
    kept = (list(known.regions), dict(made.lists), F._shows.get(made), dict(things(ds.world)))
    try:
        text = F.command(ds, words)
    except ValueError as ex:
        named = str(ex).split("It needs ", 1)[1].split(" in " + F.SWITCH)[0].split(" and ")
        assert named == list(parts_named) and "Nothing was changed" in str(ex), (words, str(ex))
    else:
        raise AssertionError(f"/explored {words} was done: {text}")
    assert kept == (list(known.regions), dict(made.lists), F._shows.get(made), dict(things(ds.world))), words


def test_no_part_no_form_that_was_never_seen():
    """The checker's fault 1: `/explored none`, `show 0` and a smaller `show` sent a shorter list, a thing that leaves and
    comes anew, and a cover without member 1, with no switch. Now each refuses and nothing is sent: not a bit."""
    for switch in (None, "0", "deep"):
        ds, world, known = fresh(ALTA_MAP_PLACES="fog,tiers", **({} if switch is None else {"ALTA_MAP_FOG": switch}))
        world.producer.produce_frame_bits(2)
        rest = world.producer.produce_frame_bits(4).num_bits + 16         # an empty message, and what test_what_it_costs allows
        made = M.joined(ds)
        ds_with_player(ds, START)
        run_ = T.Run(ds).go(3)
        assert "All 90" in F.command(ds, "all")           # the lists only grow: no part
        run_.go(8)
        assert len(known.regions) == 90 and len(things(world)) == 5 and run_.bits[-1] <= rest
        assert F.after(made, known, *START[:2]) == made.lists, "what the command foresees is what map_places notes"
        before, lists, count = dict(things(world)), dict(made.lists), len(run_.bits)
        refused(ds, "none", "shorter", "anew")           # the cover 90 -> 1, three outlines -> none
        refused(ds, "show 10", "shorter")
        refused(ds, "show 89", "shorter")
        refused(ds, "show 0", "empty", "anew")
        assert F.command(ds, "show off") == "No test was on."
        ds_with_player(ds, SEA)
        run_.at = list(SEA)
        refused(ds, "none", "anew")                      # in the sea: every list would be empty
        run_.go(3)
        assert max(run_.bits[count:]) <= rest and not made._due, "nothing was written to the game: every message is an empty one"
        assert things(world) == before and not [e for e in before.values() if e.leaving] and made.lists == lists
        # the second guard: whatever else makes a list shorter, the thing keeps the list it has
        known.regions[:] = [25]
        run_.go(2)
        assert max(run_.bits[count:]) <= rest and not made._due and made.lists == lists
        assert things(world) == before and not [e for e in before.values() if e.leaving]
        assert F._kept == {(M.FOG_ID, "shorter"), *((n, "shorter" if n == M.OUTLINE_IDS[made.regions.tiers[25]] else "anew")
                                                    for n in M.OUTLINE_IDS.values())}, F._kept
        F._shows[made] = ()                              # and a test of the picture that no command could have set
        run_.go(2)
        assert max(run_.bits[count:]) <= rest and not made._due and things(world) == before and (M.FOG_ID, "anew") in F._kept
        assert said(world) == (90, list(lists[M.FOG_ID])) and {n: tuple(r) for n, r in outlined(world).items()} == {
            n: lists[n] for n in M.OUTLINE_IDS.values()}, "the game has what it had"
    print("   without its part: /explored none, show 0 and a smaller show refuse, and not one bit goes to the game")


def test_each_part_lets_its_own_form_through():
    """shorter: a list with fewer regions, the thing stays. anew: a thing leaves with an empty list. empty: a cover with none."""
    ds, world, known = fresh(ALTA_MAP_PLACES="fog,tiers", ALTA_MAP_FOG="shorter")
    made = M.joined(ds)
    ds_with_player(ds, START)
    run_ = T.Run(ds).go(3)
    F.command(ds, "all")
    run_.go(8)
    before = dict(things(world))
    assert "10 regions" in F.command(ds, "show 10")      # the cover alone gets shorter
    run_.go(2)
    assert things(world) == before and not before[M.FOG_ID].leaving and len(said(world)[1]) == 10, "the same thing, a shorter list"
    refused(ds, "none", "anew")                          # outlines would be emptied
    refused(ds, "show 0", "empty", "anew")
    assert F.command(ds, "show off").startswith("The test is over")              # 10 -> 90: longer
    run_.go(2)
    assert len(said(world)[1]) == 90 and things(world) == before

    ds, world, known = fresh(ALTA_MAP_PLACES="fog,tiers", ALTA_MAP_FOG="shorter,anew")
    made = M.joined(ds)
    ds_with_player(ds, START)
    run_ = T.Run(ds).go(3)
    F.command(ds, "all")
    run_.go(8)
    before, mine = dict(things(world)), M.OUTLINE_IDS[made.regions.tiers[25]]
    refused(ds, "show 0", "empty")
    assert "1 of 90" in F.command(ds, "none")
    run_.go(0.25)
    assert [n for n, e in before.items() if e.leaving] == [n for n in M.OUTLINE_IDS.values() if n != mine], "three outlines leave"
    run_.go(2)
    assert things(world) == {M.FOG_ID: before[M.FOG_ID], mine: before[mine]} and said(world) == (90, [25]) and outlined(world) == {mine: [25]}

    ds, world, known = fresh(ALTA_MAP_PLACES="fog,tiers", ALTA_MAP_FOG="empty")
    made = M.joined(ds)
    ds_with_player(ds, START)
    run_ = T.Run(ds).go(3)
    refused(ds, "show 0", "anew")                        # the cover that is there cannot be told an empty list
    assert "5 regions" in F.command(ds, "show 5")        # 1 -> 5: longer
    assert "3 regions" in F.command(ds, "show 3"), "the game still has the list of one: three is longer"
    assert "5 regions" in F.command(ds, "show 5")
    run_.go(1)
    refused(ds, "show 3", "shorter")                     # now it has five
    refused(ds, "show off", "shorter")                   # 5 -> 1
    assert "A new join ends it" in F.command(ds, "show 6") and "would need shorter" in F.command(ds, "show 6")
    run_.go(2)
    assert len(said(world)[1]) == 6 and known.regions == [25]
    print("   shorter lets a shorter list through, anew a thing that leaves, empty a cover of nothing: each its own, no other")


def test_what_it_costs():
    """MEASURED here; the numbers stand in map_fog.py and in the note."""
    from ds.world.inventory import ListOf
    ds, world, known = fresh()
    world.producer.produce_frame_bits(2)
    empty = world.producer.produce_frame_bits(4).num_bits
    made = M.joined(ds)
    run_ = T.Run(ds).go(10)
    assert run_.bits[-1] <= empty + 16, "at rest the cover costs nothing"
    cover = world.producer.entities[M.FOG_ID]
    thing = producer.WorldStateProducer.build_entity(cover, 9_000, None).num_bits
    every = ListOf(*map(float, made.regions.all))

    def bits(found):
        values = {0: every, **({1: ListOf(*map(float, range(found)))} if found else {})}
        return spawns.encode_ds_data(made._drawn(M.FOG, values, M.LAYER_FOG), producer.DS_SYNC_REMOTE).num_bits
    sizes = {found: bits(found) for found in (0, 1, 2, 10, 51, 90)}
    print(f"   the cover's thing {thing} bits; its scripts by regions found: {sizes}; at rest {run_.bits[-1] - empty} bits more than an empty message")
    assert thing <= 200 and sizes[0] < sizes[1] < sizes[2] < sizes[90] <= M.FOG_BITS
    assert sizes == {0: 6689, 1: 6728, 2: 6796, 10: 7324, 51: 10035, 90: 12609}, "the numbers written in map_fog.py and in the note"
    before = len(run_.bits)
    edge, y, other = border(made.regions, *START[:2])
    run_.at = [edge + 2.5 * made.regions.cell, y]
    run_.go(3)
    grown = max(run_.bits[before:]) - empty
    print(f"   a region opens: the largest message is {grown} bits larger than an empty one, then {run_.bits[-1] - empty} again")
    assert sizes[2] <= grown <= sizes[2] + 1500 and run_.bits[-1] <= empty + 16


# --- the whole server, every switch of run_everything.bat, a stand-in for the game ---------------------------------------------
def started(**more):
    from tests.test_everything import switches
    from tests.test_trade_play import Started
    return Started(**{**switches(), **more})


def faults(g):
    return [x for x in g.faults.lines if "[PARTY]" not in x]            # the stand-in brings no name


def heard(g, seconds):
    """Play on, and say what the real game's packets say: every world message arrived. The stand-in answers for none, so
    without this nothing that was told to leave is ever gone."""
    s = g.server
    for _ in range(round(seconds * 4)):
        g.play(seconds=0.25)
        for message in list({id(m): m for m in s.delivery._message_of.values() if m["open"]}.values()):
            message["open"] = 0
            s._world_message_answer(message["what"], True)
        s.delivery._message_of.clear()


def walk(g, x, y, seconds=1.5):
    w = g.server.world
    w.player.position = (x, y, w.player.position[2])
    g.play(seconds=seconds)


def test_play_a_new_character_walks_and_finds():
    with started(ALTA_MAP_FOG="deep,anew,empty") as g:           # anew, empty: for `/explored show 0` further down
        s, w = g.server, g.server.world
        g.play(seconds=4.0)
        made, known = F.now(w), outposts.of(w)
        assert made is not None and known.regions == [25] and said(w) == (90, [25]), "a new character: all covered but where he stands"
        assert g.say("/explored").startswith("The map: 1 of 90 regions are uncovered. The region you stand in (25) is uncovered.")
        regions, cell = made.regions, made.regions.cell
        edge, y, other = border(regions, *w.player.position[:2])
        walk(g, edge + cell / 2, y)
        assert known.regions == [25] and "still covered: it opens 16 to 30 m inside" in g.say("/explored"), "on the first square: not yet"
        walk(g, edge + 3.5 * cell, y)
        assert known.regions == [25, other] and said(w) == (90, [25, other]), "two squares inside: uncovered"
        # a place of the newly opened region: a "?" first, found when he stands in it
        fresh_marks = {key: mark for key, mark in made.marks.items() if mark[1] == "new"}
        place = next((known.by_key[k] for k in fresh_marks), None)
        if place is None:
            g.play(seconds=6.0)
            place = next(known.by_key[k] for k, mark in made.marks.items() if mark[1] == "new")
        assert regions.at(*place.at[:2]) in known.regions, "READ: a question mark only in a region that is open"
        count = len(known.found[place.what])
        walk(g, place.at[0], place.at[1], seconds=3.0)
        assert place.key in known.found[place.what] and len(known.found[place.what]) > count
        g.play(seconds=3.0)
        assert made.marks.get(place.key, (0, "found"))[1] != "new", "its question mark is gone (the diamond waits for the game's word)"
        # what cannot be done says why, and changes nothing
        for wrong in ("/explored show 200", "/explored show", "/explored half"):
            text = g.say(wrong)
            assert text.startswith("Not done") and "/explored" in text, text
        kept = list(known.regions)
        assert "TEST: the cover lists 60 regions" in g.say("/explored show 60")
        g.play(seconds=1.0)
        assert len(said(w)[1]) == 60 and said(w)[1][-1] == regions.at(*w.player.position[:2]) and known.regions == kept
        first = w.producer.entities[M.FOG_ID]
        assert "TEST: the cover lists 0 regions" in g.say("/explored show 0")
        g.play(seconds=0.5)
        assert w.producer.entities[M.FOG_ID] is first and first.leaving, "it is told to leave; gone when the game has that message"
        heard(g, 2.0)
        assert w.producer.entities.get(M.FOG_ID) not in (None, first) and said(w) == (90, []), "the cover left and a new one came: none found"
        assert g.say("/explored show off").startswith("The test is over")
        heard(g, 1.0)
        assert said(w) == (90, kept) and not w.producer.entities[M.FOG_ID].leaving
        g.say("/window map", 1.0)
        g.say("/window", 0.5)
        g.play(seconds=2.0)
        assert not faults(g), faults(g)
    print("a new character: covered, a region opens two squares inside, a place is found, the command: OK")


def test_play_another_join_in_the_kept_world():
    from tests.test_clicks import in_the_world
    with started(ALTA_MAP_FOG="deep", ALTA_WORLD_START="1") as g:
        s, w = g.server, g.server.world
        g.play(seconds=4.0)
        first, known = F.now(w), outposts.of(w)
        regions = first.regions
        edge, y, other = border(regions, *w.player.position[:2])
        walk(g, edge + 3.5 * regions.cell, y)
        assert known.regions == [25, other]
        g.say("/explored show 10")
        s.end_join()
        for _ in range(8):
            w.step(0.25)
        g.game = in_the_world(s, g.clock)
        assert s.world is w
        g.play(seconds=4.0)
        second = F.now(w)
        assert second is not None and second is not first and outposts.of(w).regions == [25, other]
        assert said(w) == (90, [25, other]), "the cover comes again with what was found; the test of the join before is over"
        edge2, y2, third = border(regions, edge + 3.5 * regions.cell, y, (25, other))
        walk(g, edge2 + 3.5 * regions.cell, y2)
        assert outposts.of(w).regions == [25, other, third] and said(w) == (90, [25, other, third]), "and it follows what is found after it"
        assert not faults(g), faults(g)
    print("a leave and another join in the kept world: the cover is back and goes on: OK")


def test_play_the_file_and_a_new_server():
    """What is uncovered goes through the saved game's own file (one in a temporary folder) and is there in a new server."""
    import tempfile
    from ds.world import persistence
    from tests import test_trade_play as P
    real = P.new_server

    def kept():
        server = real()
        server.keeper = persistence.from_env(server)     # as ds/play.py
        return server
    P.new_server = kept
    try:
        with tempfile.TemporaryDirectory() as folder:
            more = {"ALTA_SAVE": os.path.join(folder, "saved_game.json"), "ALTA_MAP_FOG": "deep,shorter,anew"}    # for /explored none
            with started(**more) as g:
                w = g.server.world
                g.play(seconds=4.0)
                made, known = F.now(w), outposts.of(w)
                edge, y, other = border(made.regions, *w.player.position[:2])
                walk(g, edge + 3.5 * made.regions.cell, y)
                assert known.regions == [25, other]
                places = {what: list(keys) for what, keys in known.found.items()}
                g.say("/explored show 30")               # a test of the picture is not what is found: it must not reach the file
                g.play(seconds=1.0)
                g.game.leave()
                g.server.keeper.close()
            with started(**more) as g:
                w = g.server.world
                g.play(seconds=4.0)
                known = outposts.of(w)
                assert known.regions == [25, other], known.regions
                assert said(w) == (90, [25, other]), "a new server: what was uncovered is uncovered, nothing more"
                assert {what: list(keys) for what, keys in known.found.items()} == places, "no place lost or doubled"
                here = F.now(w).regions.at(*w.player.position[:2])
                assert here is not None and "1 of 90" in g.say("/explored none")
                g.play(seconds=1.0)
                assert known.regions == [here], "covered again but where he stands"
                g.game.leave()
                g.server.keeper.close()
            with started(**more) as g:
                g.play(seconds=4.0)
                assert outposts.of(g.server.world).regions == [here], "and that is kept too"
                assert not faults(g), faults(g)
    finally:
        P.new_server = real
    print("the saved file: uncovered regions come back in a new server, a test of the picture does not: OK")


def test_play_without_its_part_the_command_sends_nothing_unseen():
    """The checker's own steps (check8/probes/play_a.py) with the whole server and the start file's switches. The start file
    names all four parts since 25 December, so the test sets ALTA_MAP_FOG itself: "0" (as the start file was when the checker
    played) and "deep". `/explored all` with the whole server is played here too."""
    for switch in ("0", "deep"):
        F._kept.clear()
        with started(ALTA_MAP_FOG=switch) as g:
            w = g.server.world
            g.play(seconds=4.0)
            made, known = F.now(w), outposts.of(w)
            assert "All 90 regions are found now" in g.say("/explored all") and "opens every one of them" in g.say("/explored all")
            heard(g, 3.0)
            assert len(known.regions) == 90 and "90 of 90" in g.say("/explored")
            assert len(things(w)) == 5 and not made._due, "the cover and four outlines, all written"
            before, lists = dict(things(w)), dict(made.lists)
            assert len(lists[M.FOG_ID]) == 90 and sorted(len(lists[n]) for n in M.OUTLINE_IDS.values()) == [8, 21, 24, 24]

            def same(step):
                heard(g, 1.0)
                assert things(w) == before and not [n for n, e in before.items() if e.leaving], step
                assert made.lists == lists and not made._due and len(known.regions) == 90 and made not in F._shows, step
            for words, parts_named in (("none", "shorter and anew"), ("show 10", "shorter"), ("show 0", "empty and anew")):
                text = g.say("/explored " + words)
                assert text.startswith("Not done") and f"It needs {parts_named} in ALTA_MAP_FOG" in text, text
                same(words)
            w.player.position = (SEA[0], SEA[1], w.player.position[2])
            g.play(seconds=1.0)
            text = g.say("/explored none")               # the checker's step 8: here 9440 to 9444 left and came anew
            assert text.startswith("Not done") and "anew in ALTA_MAP_FOG" in text, text      # with a place found: shorter as well
            same("none in the sea")
            assert g.say("/explored show off") == "No test was on."
            assert said(w) == (90, list(lists[M.FOG_ID])) and {n: len(r) for n, r in outlined(w).items()} == {n: len(lists[n]) for n in M.OUTLINE_IDS.values()}
            assert not [x for x in faults(g) if "[MAP FOG]" not in x], faults(g)
            assert not F._kept, "the command refused first: the second guard had nothing to hold back"
    print("the whole server without the parts: /explored all grows the lists, none and show 0 refuse, no thing leaves: OK")


def test_play_without_the_cover_the_command_says_why():
    with started(ALTA_MAP_PLACES="places") as g:
        g.play(seconds=2.0)
        text = g.say("/explored")
        assert text.startswith("Not done") and "ALTA_MAP_PLACES" in text, text
        assert g.say("/explored all").startswith("Not done") and not faults(g), faults(g)


# --- the start file's own line (since 25 December) ----------------------------------------------------------------------------
SEEN = {"deep": "050820", "shorter": "051636", "anew": "051957", "empty": "052237"}      # part -> the hidden run that showed it (note 8)


def start_file():
    """What run_everything.bat sets ALTA_MAP_FOG to; None when its line is left out (REM in front of it)."""
    from tests.test_everything import switches
    return switches().get(F.SWITCH)


def test_the_start_file_names_the_parts_that_were_seen():
    """Before 25 December the start file had no line for this switch. Now it has one: the parts by their names (not `1`,
    so that a later fifth part does not come on by itself), each of them a part map_fog.py knows and one a hidden run showed."""
    own = start_file()
    if own is None:
        print(f"   the start file leaves {F.SWITCH} out: the map is the one of before this file")
        return
    words = own.split(",")
    F._warned.clear()
    assert F.parts(own) == set(words) and not F._warned, f"the start file's {F.SWITCH}={own}: a word that is no part switches nothing on"
    assert len(words) == len(set(words)) and set(words) <= set(F.PARTS), (own, "the parts by name, each once, no spaces")
    assert set(words) == set(SEEN), f"the start file sets {own}; SEEN in a game: {SEEN}"
    print(f"   the start file sets {F.SWITCH}={own}: {len(words)} parts, each known to map_fog.py and SEEN (runs {', '.join(SEEN[w] for w in words)})")


def test_play_the_start_file_as_it_is():
    """No other play test has the start file's own line: all four parts at once, as the owner's server has them. A border,
    then every form of the command one after the other, as hidden run 052237 and the three before it did."""
    own = start_file()
    if own is None or F.parts(own) != set(F.PARTS):
        print(f"   the start file sets {F.SWITCH}={own}: not the four parts, so the tests above have played what it does")
        return
    from ds.world import gameplay, progression
    progression._last, progression._kept, gameplay._last, gameplay._kept = None, {}, None, {}    # a new run of the server: what
    with started() as g:                                 # the play tests before this one found stays theirs (as tests/test_hooks.py)
        w = g.server.world
        assert os.environ.get(F.SWITCH) == own and F.parts() == set(F.PARTS), "the start file's own line, nothing set over it"
        g.play(seconds=4.0)
        made, known = F.now(w), outposts.of(w)
        assert known.regions == [25] and said(w) == (90, [25])
        regions, cell = made.regions, made.regions.cell
        edge, y, other = border(regions, *w.player.position[:2])
        walk(g, edge + cell / 2, y)
        assert known.regions == [25] and "still covered" in g.say("/explored"), "deep: not on the first square"
        walk(g, edge + 3.5 * cell, y)
        assert known.regions == [25, other] and said(w) == (90, [25, other])
        first = w.producer.entities[M.FOG_ID]
        assert "/explored show off ends it." in g.say("/explored show 60")
        heard(g, 1.0)
        assert len(said(w)[1]) == 60
        assert "/explored show off ends it." in g.say("/explored show 10")                 # shorter
        heard(g, 1.0)
        assert len(said(w)[1]) == 10 and w.producer.entities[M.FOG_ID] is first and not first.leaving, "the same thing, a shorter list"
        assert "the cover lists 0 regions" in g.say("/explored show 0")                    # anew and empty
        heard(g, 2.0)
        assert w.producer.entities.get(M.FOG_ID) not in (None, first) and said(w) == (90, []), "the cover left and came anew: none found"
        assert g.say("/explored show off").startswith("The test is over")
        heard(g, 1.0)
        assert said(w) == (90, [25, other]) and known.regions == [25, other]
        assert "All 90" in g.say("/explored all")
        heard(g, 4.0)
        assert len(known.regions) == 90 and len(said(w)[1]) == 90 and len(things(w)) == 5 and not made._due
        assert "1 of 90" in g.say("/explored none")                                        # shorter and anew
        heard(g, 3.0)
        mine = M.OUTLINE_IDS[regions.tiers[other]]
        assert known.regions == [other] and said(w) == (90, [other]) and sorted(things(w)) == sorted({M.FOG_ID, mine})
        assert outlined(w) == {mine: [other]} and not [e for e in things(w).values() if e.leaving]
        g.say("/window map", 1.0)
        g.say("/window", 0.5)
        g.play(seconds=2.0)
        assert not faults(g) and not F._kept, (faults(g), F._kept)
    print("the start file as it is: a region opens two squares inside, show 60, 10, 0 and off, all, none: OK")


# --- the switch off: the same bytes as the server from before this file ------------------------------------------------------
# What this feature wrote into ds/world/map_places.py, and what stood there before: (now, before). The lines of
# gameplay_commands.py (the command) and of ds/switches.py (the table's row) are found by what they begin with.
PUT_BACK = (
    ('''        from . import map_fog                            # ALTA_MAP_FOG=deep: two squares inside, as the game. Off: as it was
        here = map_fog.here(self.regions, found, x, y)
''', '''        here = self.regions.at(x, y)
'''),
    ('''        from . import map_fog                            # ALTA_MAP_FOG=empty: the cover before anything is found. Off: as it was
        regions = map_fog.told(self, number, regions)    # a shorter or an empty list (/explored) only with its part. Off: as it was
''', ''),
    ('''        if number in self.world.producer.entities or not (regions or map_fog.cover_alone(self, number)):
''', '''        if number in self.world.producer.entities or not regions:
'''),
    ('''        from . import map_fog                            # /explored show: a test of the picture. Nothing found: member 1 is left out
''', ''),
    ('''        return self._show(FOG_ID, map_fog.listed(self, tuple(self._found(known, x, y))), FOG,
                          lambda found: {0: every, **({1: ListOf(*map(float, found))} if found else {})}, LAYER_FOG,
''', '''        return self._show(FOG_ID, tuple(self._found(known, x, y)), FOG, lambda found: {0: every, 1: ListOf(*map(float, found))}, LAYER_FOG,
'''),
)


def source(folder, module):
    with open(os.path.join(folder, *module.split(".")) + ".py", "rb") as file:
        return importlib.util.decode_source(file.read())


def put_back():
    '''{module: [(text now, text before)]} for every file of the server that was there before this feature and that it wrote
    into. An AssertionError when a piece is not found exactly once: then nobody can say what the server was before.'''
    command = re.findall(r'^    @command\("/explored .*?(?=^    @command\(|^class |\Z)', source(HERE, "ds.world.gameplay_commands"), re.S | re.M)
    row = [line for line in source(HERE, "ds.switches").splitlines(True) if line.startswith(f"    ('{F.SWITCH}',")]
    assert len(command) == 1 and "map_fog" in command[0] and len(row) == 1, (len(command), len(row))
    pairs = {"ds.world.map_places": list(PUT_BACK), "ds.world.gameplay_commands": [(command[0], "")], "ds.switches": [(row[0], "")]}
    for module, rows in pairs.items():
        text = source(HERE, module)
        for now, _ in rows:
            assert text.count(now) == 1, f"{module}: {text.count(now)} times, not once: {now[:90]!r}"
    return pairs


def before_text(module, rows):
    text = source(HERE, module)
    for now, before in rows:
        text = text.replace(now, before)
    assert "map_fog" not in text and F.SWITCH not in text, f"{module} still names this feature"
    return text


VISIT = r'''
import hashlib, os, random, sys
sys.path.insert(0, ".")
PUT_BACK, done = %r, []
if PUT_BACK:                                             # the server from before: these files as they were, and no map_fog.py
    import importlib.abc, importlib.machinery, importlib.util
    class Before(importlib.machinery.SourceFileLoader):
        def get_code(self, name):                        # from the file's text, never from a kept .pyc
            text = importlib.util.decode_source(self.get_data(self.get_filename(name)))
            for now, before in PUT_BACK[name]:
                assert text.count(now) == 1, (name, now)
                text = text.replace(now, before)
            done.append(name)
            return compile(text, self.get_filename(name), "exec", dont_inherit=True)
    class Finder(importlib.abc.MetaPathFinder):
        def find_spec(self, name, path, target=None):
            if name == "ds.world.map_fog":
                raise ImportError("the server from before has no ds/world/map_fog.py")
            if name in PUT_BACK:
                spec = importlib.machinery.PathFinder.find_spec(name, path)
                spec.loader = Before(name, spec.origin)
                return spec
    sys.meta_path.insert(0, Finder())
count = [0]
class Dice(random.Random):                               # the same dice in every run (as tests/test_window_registry.py does it)
    def __init__(self, x=None):
        if x is None:
            count[0] += 1
            x = 7919 * count[0]
        super().__init__(x)
random.seed(20261225)
random.Random = random.SystemRandom = Dice
from tests.test_everything import switches
from tests.test_trade_play import Started
from ds.world import map_places as M, outposts
more, edge, y, cell, without = %r
with Started(**{**{k: v for k, v in switches().items() if k not in without}, **more}) as g:
    print("OWN", repr(os.environ.get("ALTA_MAP_FOG")))
    w = g.server.world
    g.play(seconds=4.0)
    z = w.player.position[2]
    for squares in (-1.5, -0.5, 0.5, 1.5, 2.5, 3.5, 40.5):
        w.player.position = (edge + squares * cell, y, z)
        g.play(seconds=1.0)
    g.say("/window map", 1.0)
    g.say("/window", 0.5)
    g.play(seconds=3.0)
    sent = [b["payload"] for b in g.game.bunches() if b["channel"] == 3]
    print("SENT", len(sent), hashlib.sha256(b"".join(sent)).hexdigest(), outposts.of(w).regions)
    print("FOG", "ds.world.map_fog" in sys.modules, sorted(done))
'''


def visit(folder, pairs=None, without=(), **more):
    '''One visit in a program of its own -> [how many world messages, their hash, the regions found]. `pairs` (put_back()):
    the visit is played by the server from before this file, made from this tree. `without`: switches of the start file
    that are taken out before the visit (this feature's own, for the base "off"); `more` is set over what is left.
    The visit says what ALTA_MAP_FOG was while it played, and that is checked: no base is taken on trust.'''
    regions = M.load_regions(fresh()[2])
    edge, y, _ = border(regions, *START[:2])
    out = subprocess.run([sys.executable, "-B", "-c", VISIT % (pairs or {}, (more, edge, y, regions.cell, tuple(without)))],
                         capture_output=True, text=True, cwd=folder,
                         env={**{k: v for k, v in os.environ.items() if not k.startswith("ALTA_") or k == "ALTA_WORLD_PACKETS"},
                              "PYTHONHASHSEED": "0", "PYTHONPATH": ".", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"})
    rows = out.stdout.splitlines()
    line, fog, own = (next((row for row in rows if row.startswith(word)), None) for word in ("SENT", "FOG", "OWN"))
    assert line is not None and fog is not None and own is not None, (out.stdout[-600:], out.stderr[-1500:])
    if pairs:
        assert fog == f"FOG False {sorted(pairs)}", f"the server from before was not the one that played: {fog}"
    if F.SWITCH in more or F.SWITCH in without or folder == HERE:
        want = more.get(F.SWITCH, None if F.SWITCH in without else start_file())
        assert own == f"OWN {want!r}", f"the visit played with {own}, not with {F.SWITCH}={want!r}"
    return line.split(" ", 3)[1:]


def test_off_is_the_server_of_before():
    '''One visit with every switch of run_everything.bat: join, over a border square by square, far on, the map. Each in a
    program of its own (the texts of one game keep their numbers for the next). The server from before this file is always
    there to compare with: this tree with the feature's lines put back. It is never "not compared".
    "Off" is the start file with ALTA_MAP_FOG taken out of it: the start file itself sets the switch since 25 December, and
    as it is it must send what its parts send, byte for byte (of the four only deep changes a byte while no command is given).'''
    own = (F.SWITCH,)
    off = visit(HERE, without=own)
    assert int(off[0]) > 100
    assert visit(HERE, ALTA_MAP_FOG="0") == off and visit(HERE, ALTA_MAP_FOG="") == off
    deep = visit(HERE, ALTA_MAP_FOG="deep")
    assert deep[2] == off[2] and deep[1] != off[1], "deep: the same regions in the end, opened two squares later"
    assert visit(HERE, ALTA_MAP_FOG="empty") == off, "empty changes nothing for somebody who starts on land"
    assert visit(HERE, ALTA_MAP_FOG="shorter,anew") == off, "the command's parts change nothing while no command is given"
    line = start_file()
    as_it_is = visit(HERE)
    assert as_it_is == (deep if "deep" in F.parts(line or "") else off), (
        f"the start file as it is ({F.SWITCH}={line!r}) sends other bytes than its parts do", as_it_is, deep, off)
    pairs = put_back()
    texts = {module: before_text(module, rows) for module, rows in pairs.items()}
    rebuilt = visit(HERE, pairs, without=own)
    assert rebuilt == off, ("the server from before this file sends other bytes", rebuilt, off)
    said_ = f"   {off[0]} world messages, the same bytes as the server from before this file ({off[1][:16]}...): this tree with {sum(map(len, pairs.values()))} pieces in {len(pairs)} files put back"
    said_ += f"; the start file as it is ({F.SWITCH}={line}) sends the bytes of {'deep' if as_it_is == deep else 'off'} ({as_it_is[1][:16]}...)"
    copies = [folder for folder in BEFORE if os.path.isfile(os.path.join(folder, "ds", "world", "map_places.py"))
              and not os.path.exists(os.path.join(folder, "ds", "world", "map_fog.py"))]
    for folder in copies:                                # a worker's copy: the copy of the server the swarm started from
        for module, rows in pairs.items():
            assert texts[module] == source(folder, module), f"{module} with its pieces put back is not the file in {folder}"
    if copies:
        before = visit(copies[0], without=own)           # its own start file may name the switch or not: taken out is off
        assert before == off, ("the copy from before sends other bytes", before, off)
        said_ += f"; and the copy the swarm started from ({len(copies)} at hand: the three files are the same text, one played the visit)"
    print(said_)


if __name__ == "__main__":
    run(globals(), sort=False, end="all passed")
