"""The boxes of the small camps and on the shore (ds/world/camp_chests.py), with the whole server and the settings of
run_everything.bat. Standalone: python tests/test_camp_chests.py [part of a name]"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ds.world import camp_chests as C, encounters as E, events, loot, producer, town_chests  # noqa: E402
from tests.test_camps import LAND, camps, go, kill, started  # noqa: E402

MID = (-300_000.0, -130_800.0)


def one(g, name, first=0):
    """A camp of this kind beside the player."""
    c = camps(g)
    for n in range(first, first + 30):
        go(g, MID[0] + n * 2_500, MID[1], 0.3)
        if c.beside(name, *g.server.world.player.position[:2]):
            return c.camp
    raise AssertionError(f"no ground for {name}")


def test_off_is_as_before():
    assert not C.level() and C.kinds(None, E.CAMPS, 0, 0) is E.CAMPS and C.every_kind(E.CAMPS) is E.CAMPS
    with started(ALTA_BANDITS="0", ALTA_CAMP_CHESTS="") as g:
        camp = one(g, "camp site")
        box = g.server.loot.boxes[camp.chest]
        assert box.kind == E.CHEST and not camp.boxes and not camp.stands and box.ident is None
        assert getattr(g.server.world, "shore_chests", None) is None


def test_every_camp_has_its_boxes():
    """On even ground, not in one another, not on a man, turned with the camp; and all of it goes when he leaves."""
    with started(ALTA_BANDITS="0", ALTA_CAMP_CHESTS="1") as g:
        w, c, many = g.server.world, camps(g), {}
        for name in C.every_kind(E.CAMPS):
            before = w.used_bits()
            camp = one(g, name)
            boxes = [w.things[n] for n in camp.boxes]
            assert camp.chest is None and boxes and not camp.stands
            kinds = [c.loot.boxes[n].kind for n in camp.boxes]
            assert any(kind.startswith("chest") for kind in kinds), kinds
            for n, thing in enumerate(boxes):
                x, y, z = thing.place
                assert abs(z - LAND(x, y)) < 12.0 and c._good(x, y), (name, thing.place, camp.middle, LAND(x, y), c.land.ground.slope(x, y), c.land.ground.usable(x, y))
                assert all(math.dist(thing.place[:2], w.things[m].place[:2]) >= C.CLEAR_OF_MEN - 1 for m in camp.men)
            many[name] = len(boxes), w.used_bits() - before, kinds
            g.play(seconds=0.5)
            numbers = [*camp.men, *camp.boxes]
            go(g, MID[0] - 60_000, MID[1], 3.0)
            assert not any(n in w.things or n in c.loot.boxes for n in numbers), "left behind"
            c.quiet_until = 0.0
        print(many)
        assert not g.server.world_errors and not g.faults.lines, g.faults.lines


def test_only_what_a_game_has_taken():
    """=1: Camp Supplies, the lootable fire and the Ore Bucket are in no log of a run; =kinds is the step for them."""
    import os
    for word, new in (("1", False), ("kinds", True)):
        os.environ["ALTA_CAMP_CHESTS"] = word
        try:
            kinds = {row["kind"] for name in C.layouts() for n in range(80) for row in C.choose(name, random.Random(n), lambda box: tuple(box["at"]))}
            assert (C.NEVER_SENT <= kinds) is new and (new or not C.NEVER_SENT & kinds), (word, kinds)
            assert not any("on" in row for name in C.layouts() for row in C.choose(name, random.Random(1), lambda box: tuple(box["at"])))
        finally:
            del os.environ["ALTA_CAMP_CHESTS"]


def test_what_the_layout_says():
    """The counts and distances of the game over many camps; the place of a box is that of the layout, turned."""
    import os
    os.environ["ALTA_CAMP_CHESTS"] = "stands"
    try:
        for name, layouts in C.layouts().items():
            for n in range(60):
                rows = C.choose(name, random.Random(n), lambda box: tuple(box["at"]))
                generic = [r for r in rows if r["kind"] == "generic"]
                other = [r for r in rows if r["kind"] not in ("generic", "camp_supplies", C.FIRE)]
                assert len(generic) <= 2 and len(other) <= 2 and len(rows) <= 6
                assert sum(r["kind"] == C.FIRE for r in rows) <= 1
                assert all(math.dist(a["place"], b["place"]) >= 500 for a in generic for b in generic if a is not b)
        kinds = {b["kind"] for rows in C.layouts().values() for row in rows for b in row["boxes"]} - {"generic"}
        assert all(kind in loot.boxes() or kind in loot.stations() for kind in kinds), kinds
    finally:
        del os.environ["ALTA_CAMP_CHESTS"]


def test_the_games_own_counts_and_distances():
    """ALTA_GAME_NUMBERS: target_practice_chest (0 or 1 generic chest; 2 were asked for, and its layout has room for 1) and camp_box_distance (500 units, it was 600)."""
    import os
    os.environ["ALTA_CAMP_CHESTS"] = "stands"
    flat = lambda box: tuple(box["at"])                                     # noqa: E731
    try:
        plain = {(name, n): C.choose(name, random.Random(n), flat) for name in C.layouts() for n in range(300)}
        found = {}
        for word in ("", "target_practice_chest", "camp_box_distance"):
            os.environ["ALTA_GAME_NUMBERS"] = word
            rows = {(name, n): C.choose(name, random.Random(n), flat) for name, n in plain}
            chests = {sum(r["kind"] == "generic" for r in row) for (name, n), row in rows.items() if name == C.TARGETS}
            others = [[r["place"] for r in row if r["kind"] not in ("generic", "camp_supplies", C.FIRE)] for row in rows.values()]
            nearest = min(math.dist(o[0], o[1]) for o in others if len(o) == 2)
            found[word] = chests, nearest
            same = {key for key in plain if rows[key] == plain[key]}
            assert len(same) == len(plain) if not word else True
            if word == "target_practice_chest":
                assert all(key in same for key in plain if key[0] != C.TARGETS)
        print(found)
        assert found[""][0] == {1} and found["target_practice_chest"][0] == {0, 1} and found["camp_box_distance"][0] == {1}
        assert found[""][1] >= 600 and found["target_practice_chest"][1] >= 600 and 500 <= found["camp_box_distance"][1] < 600
    finally:
        del os.environ["ALTA_CAMP_CHESTS"]
        os.environ.pop("ALTA_GAME_NUMBERS", None)


def test_a_target_practice_camp_without_a_chest():
    """With the word a camp may come without a generic chest: then none is put in its middle, and the camp is whole."""
    with started(ALTA_BANDITS="0", ALTA_CAMP_CHESTS="1", ALTA_GAME_NUMBERS="target_practice_chest") as g:
        w, c, seen = g.server.world, camps(g), set()
        for n in range(24):
            camp = one(g, C.TARGETS, n)
            idents = [c.loot.boxes[number].ident for number in camp.boxes]
            assert camp.men and camp.chest is None and not any(i.endswith("/middle") for i in idents), idents
            seen.add(any(c.loot.boxes[number].kind.startswith("chest") for number in camp.boxes))
            if len(seen) == 2:
                break
            g.play(seconds=0.3)
            go(g, MID[0] - 60_000, MID[1], 3.0)
            c.quiet_until = 0.0
        print(seen)
        assert seen == {True, False} and not g.server.world_errors and not g.faults.lines, g.faults.lines


def test_the_ammo_box_stands_on_its_crate():
    """ALTA_CAMP_CHESTS=stands: the owner's picture. The mesh is announced, the box as high over it as in the layout."""
    with started(ALTA_BANDITS="0", ALTA_CAMP_CHESTS="stands") as g:
        w, c, seen = g.server.world, camps(g), 0
        for n in range(12):
            camp = one(g, "target practice", n)
            for number in camp.boxes:
                box, (x, y, z) = c.loot.boxes[number], w.things[number].place
                if z - LAND(x, y) > 60:
                    under = min(math.dist((x, y), w.things[s].place[:2]) for s in camp.stands)
                    assert under < 65 and box.of_town, (box.name, under)
                    seen += box.kind == "chest_ammo_crate"
            g.play(seconds=0.5)
            go(g, MID[0] - 60_000, MID[1], 3.0)
            if seen:
                break
        assert seen, "no ammo box in twelve camps"
        mine = {n: v for n, v in producer.ANNOUNCED.items() if C.FIRST_NUMBER <= n <= C.LAST_NUMBER}
        assert mine and not g.server.world_errors and not g.faults.lines, (mine, g.faults.lines)


def test_opened_and_counted_once():
    with started(ALTA_CAMP_CHESTS="1", ALTA_BANDITS="0") as g:
        s, heard = g.server, []

        def ear(what, facts):
            if what == "open":
                heard.append(facts["id"])
        events.listen(ear, "open")
        camp = one(g, "camp site")
        for number in camp.men:
            kill(g, number)
        for number in camp.boxes:
            s.loot.open(number)
            g.play(seconds=0.6)
        assert len(set(heard)) == len(heard) >= len(camp.boxes) - 1 and all(str(i).startswith("camp:") for i in heard), heard
        assert not any(row.get("kind") == C.FIRE for row in rows_saved(s))


def rows_saved(s):
    keeper = getattr(s, "keeper", None)
    snap = getattr(getattr(keeper, "local", None), "snapshot", None)
    return snap()["containers"] if snap else []


def test_no_room_brings_what_fits():
    with started(ALTA_CAMP_CHESTS="1", ALTA_BANDITS="0") as g:
        c, add, made = camps(g), g.server.loot.add_box, []

        def full(kind, *a):
            if len(made) >= 1:
                raise RuntimeError("no room")
            made.append(kind)
            return add(kind, *a)
        c.loot.add_box = full
        camp = one(g, "moonshiners")
        assert len(camp.boxes) == 1
        go(g, MID[0] - 60_000, MID[1], 3.0)
        made += [1]
        men = len(g.server.world.things)
        assert not c.beside("moonshiners", *MID) and len(g.server.world.things) == men, "all of it or nothing"


def shore(g):
    return g.server.world.shore_chests


def a_find(g):
    """Goes along the coast until a find lies there."""
    s = shore(g)
    for i in range(-40, 40):
        for j in range(-40, 40):
            if (i, j) not in s.squares:
                s.squares[(i, j)] = found = s._find(i, j)
                if found:
                    s.places.append(found)
                    if s.filled(found):
                        return found
    raise AssertionError("no find")


def test_finds_on_the_shore():
    with started(ALTA_CAMP_CHESTS="1", ALTA_BANDITS="0", ALTA_ZONE_CAMPS="1") as g:
        s, w = shore(g), g.server.world
        place = a_find(g)
        assert s._find(*map(int, place.key[6:].split(","))).at == place.at, "the same in every run"
        go(g, place.at[0] + 900, place.at[1], 4.0)
        up = [spot for spot in s.spots[place.key] if spot.number is not None]
        assert up and all(abs(spot.at[2] - LAND(*spot.at[:2])) < 1.0 for spot in up)
        print(place.at, [spot.box.name for spot in up])
        spot = up[0]
        go(g, spot.at[0] + 170, spot.at[1], 0.5)
        g.server.loot.open(spot.number)
        g.play(seconds=0.5)
        assert spot.opened() or spot.n == 1, "opened, or emptied at once"
        saved = s.dump()
        assert saved["places"][place.key][spot.key]
        again = C.Shore(w, g.server.loot, s.land, s.seed)
        again.load(saved)
        again.places.append(place)
        again._make(place, again.clock())
        twin = next(one for one in again.spots[place.key] if one.key == spot.key)
        assert twin.n == spot.n or twin.box is None
        class Up:
            up = {next(iter(w.things)): "ranch"}
        there, keep = w.things[next(iter(Up.up))].place, w.placing
        w.placing = Up
        assert s._stands_on(town_chests.Spot("x", "other", None, there, 0.0), (0.0, 0.0, 0.0)), "not into his ranch"
        w.placing = keep
        assert twin.opened() == bool(spot.box and spot.box.holds)
        go(g, place.at[0] + 40_000, place.at[1], 4.0)
        assert not any(one.number for one in s.spots[place.key])
        assert not g.server.world_errors and not g.faults.lines, g.faults.lines


def test_how_many_are_shown():
    with started(ALTA_CHESTS_SHOWN="14") as g:
        assert g.server.world.town_chests.most() == 14
    with started(ALTA_CHESTS_SHOWN="") as g:
        assert g.server.world.town_chests.most() == town_chests.MOST == 8


if __name__ == "__main__":
    asked, bad = sys.argv[1:], 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not asked or any(part in name for part in asked)):
            try:
                test()
                print("ok", name, flush=True)
            except Exception:  # noqa: BLE001
                import traceback
                bad += 1
                print("FAILED", name, flush=True)
                traceback.print_exc()
    sys.exit(bool(bad))
