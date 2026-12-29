"""The chests of the settlements (ds/world/town_chests.py). Standalone: python tests/test_town_chests.py [part of a name]"""
import json
import math
import os
import random
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import camp_chests, events, loot as L, outposts, town_chests as C, townsfolk  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

ON = {"ALTA_OUTPOSTS": "1", "ALTA_TOWN_CHESTS": "1", "ALTA_CHALLENGES": "1", "ALTA_SPAWNS": "0", "ALTA_WILDLIFE": "0"}
START = (-282_037.5, -89_212.2, 14.8)


def places():
    return [p for p in outposts.make(START).places if p.kind in C.layouts()]


def size(place):
    return townsfolk.layouts()[place.kind].get("size", "micro")


def go(g, at, seconds=1.5):
    from ds.world.life import START_SECONDS
    g.server.world.player_moved(tuple(at))
    g.play(seconds=max(seconds, START_SECONDS + 0.5 - g.server.world.life_clock))      # nothing comes in the first seconds of a join


def a_place(g, kind):
    return next(p for p in g.server.world.town_chests.places if p.kind == kind)


def test_off_without_the_switch():
    with Started(ALTA_OUTPOSTS="1") as g:
        assert not hasattr(g.server.world, "town_chests")


def test_the_spots_follow_the_games_rules():
    for place in places():
        spots, wide = C.spots_of(place, size(place), "622"), size(place)
        kinds = Counter(s.sort for s in spots)
        many = (C.VISITORS if place.tier == 1 else C.COUNTS)[wide]
        assert kinds["generic"] <= many[0][1] and kinds["other"] <= many[1][1], (place.key, kinds)
        assert kinds["stash"] == (wide == "micro" and "generic" in C.layouts()[place.kind]), place.key
        assert kinds["main"] == ("main" in C.layouts()[place.kind]) and (kinds["main"] == 1) == (wide != "micro"), place.key
        for sort in ("generic", "other"):
            at = [s.at for s in spots if s.sort == sort]
            assert all(math.dist(a, b) >= C.APART[sort] for i, a in enumerate(at) for b in at[:i]), place.key
        assert len({s.key for s in spots}) == len(spots)
        again = C.spots_of(place, wide, "622")
        assert [(s.key, s.at) for s in again] == [(s.key, s.at) for s in spots], "the same in every run"
        assert not any(s.sort == "fires" for s in spots)
        assert all(s.fixed is None or s.fixed in L.boxes() for s in spots)
        assert all(C._generic(random.Random(n), place.tier) for n in range(5))


def test_enough_for_treasure_hunter_in_every_tier():
    """The world has what the four challenges ask for (data/challenges.json): stashes and Stronghold Chests count once a settlement."""
    have = {n: Counter() for n in (1, 2, 3, 4)}
    for place in places():
        for spot in C.spots_of(place, size(place), "622"):
            kind = spot.fixed or C._generic(random.Random(f"622 {place.key} {spot.key} 0"), place.tier)
            for tier in range(1, place.tier + 1):
                have[tier][kind] += 1
    rows = json.loads((C.FILE.parent / "challenges.json").read_text(encoding="utf-8"))["challenges"]
    names = {"CampSupplies": "camp_supplies", "HideoutStash": C.STASH, "PoIChest": C.MAIN, "DCR_LootContainer_Chest_Small": "chest_small",
             "DCR_LootContainer_Chest_Medium": "chest_medium"}
    for tier in (1, 2, 3, 4):
        for o in rows[f"CRI_Journal_Loot_{tier}"]["objectives"]:
            if o["trigger"] == "CRD_Interact":
                v = next(c["values"] for c in o["conditions"] if c["kind"] == "WorldObject")
                what = names[v.get("Specific") or v["Types"][0].rsplit("_", 1)[1]]
                if what == "camp_supplies":                                  # READ: the game has them at its small camps, never in a settlement
                    assert any(b["kind"] == what for rows in camp_chests.layouts().values() for one in rows for b in one["boxes"])
                    continue
                assert have[tier][what] >= o["count"], (tier, what, have[tier][what], o["count"])
    print("   ", {t: {k: c[k] for k in names.values()} for t, c in have.items()})


def test_they_come_and_go_few_at_once():
    with Started(**ON) as g:
        w = g.server.world
        town, home = a_place(g, "WesternTown"), w.player.position
        go(g, town.at, 4.0)
        chests = w.town_chests
        shown = [s for s in chests.spots[town.key] if s.number is not None]
        assert len(shown) == C.MOST and all(s.number in w.things and s.number in g.server.loot.boxes for s in shown)
        far = max(math.dist(s.at, town.at) for s in shown)
        hidden = [math.dist(s.at, town.at) for s in chests.spots[town.key] if s.number is None]
        assert min(hidden) >= far - C.NEARER, "the nearest ones"
        for s in shown:
            assert math.dist(w.things[s.number].place, s.at) < 0.1, "at the game's own height"
        go(g, home)
        assert not any(s.number for s in chests.spots[town.key]) and not g.server.loot.boxes
        assert not g.faults.lines, g.faults.lines


def beside(spot):
    return spot.at[0] + 180.0, spot.at[1], spot.at[2]


def standing(g, place, sort, fits=lambda spot: True):
    """The first spot of this sort, with the player beside it."""
    chests = g.server.world.town_chests
    go(g, place.at)
    spot = next(s for s in chests.spots[place.key] if s.sort == sort and not s.gone and not s.again and fits(s))
    go(g, beside(spot))
    assert spot.number is not None
    return spot


def count(g, tier, index):
    t = g.server.challenges
    return t.progress(t.challenges[f"CRI_Journal_Loot_{tier}"].objectives[index])


def test_opened_stays_opened():
    with Started(**ON) as g:
        s, w = g.server, g.server.world
        place = a_place(g, "SpanishRuinsB")
        home = w.player.position
        spot = standing(g, place, "stash")
        was = count(g, 1, 3)
        s.loot.open(spot.number)
        g.play(seconds=2.0)
        assert spot.gone and spot.number is None and count(g, 1, 3) == was + 1, "it is looted once, and counted"
        spot = standing(g, place, "generic")
        s.loot.open(spot.number)
        g.play(seconds=2.0)
        assert spot.n == 1 and spot.again > 0 and spot.number is None
        go(g, home)
        go(g, beside(spot))
        assert spot.number is None, "walking away does not bring it back"
        w.town_chests.step(spot.again + 1.0, *spot.at[:2])
        assert spot.number is not None and spot.box.ident.endswith("#1")
        assert not g.faults.lines, g.faults.lines


def test_what_is_left_in_it_stays():
    with Started(**ON) as g:
        s, w = g.server, g.server.world
        spot = standing(g, a_place(g, "SpanishRuinsB"), "generic")
        home = START
        giver, s.loot.giver = s.loot.giver, None         # nothing fits into the backpack
        s.loot.open(spot.number)
        holds = dict(s.loot.boxes[spot.number].holds) or {"stone": 3}
        s.loot.boxes[spot.number].holds = dict(holds)
        go(g, home)
        assert spot.number is None and spot.box.holds == holds
        saved = json.loads(json.dumps(w.town_chests.dump()))
        go(g, beside(spot))
        assert s.loot.boxes[spot.number].holds == holds
        other = C.TownChests(w, s.loot, w.outposts, "622")               # the next start of the server
        other.load(saved)
        assert json.loads(json.dumps(other.dump())) == saved, "also when nobody comes near"
        place = next(p for p in other.places if p.key == next(iter(saved["places"])))
        other._make(place, other.clock())
        back = next(x for x in other.spots[place.key] if x.key == spot.key)
        assert back.box.holds == holds and back.box.kind == spot.box.kind
        assert json.loads(json.dumps(other.dump()))["places"] == saved["places"]
        s.loot.giver = giver


def test_times_are_saved_as_seconds_left():
    with Started(**ON) as g:
        chests = g.server.world.town_chests
        spot = standing(g, a_place(g, "SpanishRuinsB"), "generic")
        spot.box.holds = {}
        row = chests.dump()["places"][a_place(g, "SpanishRuinsB").key][spot.key]
        assert row == {"n": 1, "gone": False, "again": C.AGAIN}, "emptied, and still in the world at this moment"


def test_the_stronghold_chest_waits_for_its_guards():
    with Started(ALTA_TOWNSFOLK="1", **ON) as g:
        s, chests = g.server, g.server.world.town_chests
        place = next(p for p in chests.places if size(p) == "small" and p.tier == 1)
        spot = standing(g, place, "main")
        need = chests.needs(place)
        assert 1 <= need <= 3
        was, before = count(g, 1, 5), len(s.panels.chat.lines)
        s.loot.open(spot.number)
        assert s.loot.boxes[spot.number].holds is None and "guards" in " ".join(list(s.panels.chat.lines)[before:])
        for n in range(need):
            events.tell("kill", who="bandit_bow", kind="person", place=place.at, number=n)
        s.loot.open(spot.number)
        assert s.loot.boxes[spot.number].holds or s.giver.waiting, "it always holds something (which comes over in the same step)"
        assert count(g, 1, 5) == was + 1
        saved = chests.dump()
        assert saved["kills"][place.key] == need


def test_treasure_hunter_counts_by_tier():
    with Started(**ON) as g:
        chests, s = g.server.world.town_chests, g.server
        place = next(p for p in chests.places if size(p) == "micro" and p.tier == 3)
        was = [count(g, t, i) for t, i in ((1, 3), (2, 2), (3, 1), (4, 1))]
        spot = standing(g, place, "stash")
        s.loot.open(spot.number)
        assert [count(g, t, i) - n for (t, i), n in zip(((1, 3), (2, 2), (3, 1), (4, 1)), was)] == [1, 1, 1, 0]

def test_no_room_is_no_error():
    with Started(**ON) as g:
        w = g.server.world
        w.room_bits = w.used_bits() + 2_000
        go(g, a_place(g, "WesternTown").at, 3.0)
        assert len(g.server.loot.boxes) <= 2 and not g.faults.lines, g.faults.lines


def test_a_settlements_chest_is_not_saved_twice():
    from ds.world.local_world import LocalWorld
    with Started(**ON) as g:
        standing(g, a_place(g, "SpanishRuinsB"), "generic")
        state = LocalWorld({})
        state.loot = g.server.loot
        assert g.server.loot.boxes and state.snapshot()["containers"] == []


def test_a_kept_world_keeps_them():
    from ds.world import progression
    with Started(ALTA_WORLD_START="1", **ON) as g:
        s, w = g.server, g.server.world
        spot = standing(g, a_place(g, "SpanishRuinsB"), "stash")
        chests = w.town_chests
        chests.kills["x"] = 2
        s.loot.open(spot.number)
        g.play(seconds=2.0)
        assert spot.gone
        s.end_join()
        progression.from_env(s)
        assert w.town_chests is chests and spot.gone and chests.kills["x"] == 2
        assert sum(isinstance(m, C.TownChests) for m in w.life.managers) == 1
        events.tell("kill", who="bandit_bow", kind="person", place=a_place(g, "Barn").at)
        assert chests.kills[a_place(g, "Barn").key] == 1, "one listener, not two"


def test_the_file_keeps_them_over_a_new_start_of_the_server():
    """The real save file, two servers one after the other."""
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    more = {**ON, "ALTA_PEOPLE": "0"}
    with Clock() as clock:
        v = One("townchests", clock, **more).join(seconds=4.0)
        place = next(p for p in v.world.town_chests.places if p.kind == "SpanishRuinsB")
        v.play(place.at, 1.5)
        chests = v.world.town_chests
        spot = next(s for s in chests.spots[place.key] if s.sort == "stash")
        v.play(spot.at, 1.5)
        v.s.loot.open(spot.number)
        v.play(None, 2.0)
        assert spot.gone
        v.leave()
        w = One("townchests", clock, **more).join(seconds=4.0)
        assert w.world.town_chests is not chests
        w.play(spot.at, 2.0)
        back = next(s for s in w.world.town_chests.spots[place.key] if s.sort == "stash")
        assert back.gone and back.number is None
        w.leave()


def test_guards_that_are_really_shot_open_it():
    """combat.py's own death of the guards who stand there, not a told event."""
    with Started(ALTA_TOWNSFOLK="1", **ON) as g:
        s, w = g.server, g.server.world
        chests = w.town_chests
        place = next(p for p in chests.places if size(p) == "small" and p.tier == 1)
        spot, dead = standing(g, place, "main"), 0
        g.play(seconds=2.0)
        for post in w.townsfolk.posts[place.key]:
            thing = w.things.get(getattr(post, "number", None))
            if post.what == "guard" and thing is not None and chests._locked(place):
                s.combat._die(thing, "front")
                dead += 1
        assert dead == chests.needs(place) and not chests._locked(place), (dead, chests.kills)
        s.loot.open(spot.number)
        assert s.loot.boxes[spot.number].holds or s.giver.waiting


def test_none_comes_where_the_player_stands():
    with Started(**ON) as g:
        s, chests = g.server, g.server.world.town_chests
        spot = standing(g, a_place(g, "SpanishRuinsB"), "generic")
        s.loot.open(spot.number)
        g.play(seconds=2.0)
        spot.again = chests.clock() + 0.5
        go(g, spot.at, 2.0)
        assert spot.number is None and chests.clock() > spot.again, "it is solid: not into the player"
        go(g, beside(spot), 1.0)
        assert spot.number is not None


def test_emptied_in_the_moment_the_player_goes():
    """The last thing is out and loot.py has not taken the box away yet: no empty chest stands there later, no stash comes back."""
    with Started(**ON) as g:
        s, chests = g.server, g.server.world.town_chests
        for sort in ("generic", "stash"):
            spot = standing(g, a_place(g, "SpanishRuinsB"), sort)
            s.loot.open(spot.number)
            spot.box.holds.clear()
            chests._hide(spot)
            assert spot.box is None and spot.n == 1 and spot.again > 0 and spot.gone == (sort == "stash"), sort


def test_a_guard_who_ran_after_the_player_counts_for_his_home():
    """bandit_fight.LEASH is 75 m, a small settlement's radius 40 m."""
    with Started(ALTA_TOWNSFOLK="1", **ON) as g:
        s, w = g.server, g.server.world
        chests = w.town_chests
        place = next(p for p in chests.places if size(p) == "small")
        standing(g, place, "main")
        g.play(seconds=2.0)
        post = next(p for p in w.townsfolk.posts[place.key] if p.what == "guard" and p.number is not None)
        w.move_thing(post.number, (place.at[0] + 7_000.0, place.at[1], place.at[2]))
        s.combat._die(w.things[post.number], "front")
        assert chests.kills == {place.key: 1}, chests.kills


def test_every_box_of_treasure_hunter_counts_in_every_tier():
    """All objectives that ask for a box, in all four tiers, by opening one that stands in a settlement of just that danger; and one
    danger lower does not count."""
    from ds.world import progression
    progression._last = None                             # what the tests before this one opened is not counted again
    progression._kept.clear()
    with Started(**ON) as g:
        s, chests = g.server, g.server.world.town_chests
        names = {"CampSupplies": "camp_supplies", "HideoutStash": C.STASH, "PoIChest": C.MAIN, "DCR_LootContainer_Chest_Small": "chest_small",
                 "DCR_LootContainer_Chest_Medium": "chest_medium"}
        def find(kind, danger):
            for place in chests.places:
                for spot in C.spots_of(place, size(place), "622") if place.tier == danger else ():
                    if kind == (spot.fixed or C._generic(random.Random(f"622 {place.key} {spot.key} 0"), danger)) and not (place.key, spot.key) in used:
                        used.add((place.key, spot.key))
                        return place, spot
            raise AssertionError((kind, danger))
        used, done = set(), 0
        for tier in (1, 2, 3, 4):
            for n, o in enumerate(s.challenges.challenges[f"CRI_Journal_Loot_{tier}"].objectives):
                if o.trigger != "CRD_Interact":
                    continue
                v = next(c["values"] for c in o.conditions if c["kind"] == "WorldObject")
                kind = names[v.get("Specific") or v["Types"][0].rsplit("_", 1)[1]]
                if kind == "camp_supplies":                                  # never in a settlement (READ): one as camp_chests.py puts it at a camp
                    for danger in (tier - 1, tier):
                        if danger:
                            box, was = s.loot.boxes[s.loot.add_box(kind, (0.0, 0.0, 0.0), 0.0)], count(g, tier, n)
                            box.tier, box.ident = danger, f"camp:{danger}/{tier}"
                            s.loot.open(next(k for k, v in s.loot.boxes.items() if v is box))
                            assert count(g, tier, n) - was == (danger == tier), (tier, danger)
                            done += danger == tier
                    continue
                for danger in (tier - 1, tier):
                    if not danger:
                        continue
                    place, like = find(kind, danger)
                    spot, was = standing(g, place, like.sort, lambda x: x.key == like.key), count(g, tier, n)
                    assert spot.box.kind == kind
                    s.loot.open(spot.number)
                    assert count(g, tier, n) - was == (danger == tier), (tier, kind, danger, was, spot.box.holds, list(s.panels.chat.lines)[-3:])
                    done += danger == tier
        assert done == 17 and not g.faults.lines, (done, g.faults.lines)


def test_loot_after_a_rejoin_takes_no_number_of_what_is_worn():
    """SEEN run 122814: the second join's first loot was called Survivor's Pants."""
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    with Clock() as clock:
        v = One("", clock, ALTA_START_CLOTHES="1", ALTA_EQUIPMENT="1", ALTA_WORLD_START="1", ALTA_PEOPLE="0").join(seconds=6.0)
        v.game.leave()
        v.join(seconds=6.0)
        v.s.giver.try_give("cloth", 3)
        v.play(None, 2.0)
        worn = {n for n, _ in v.s.equipment.worn.values()} if hasattr(v.s, "equipment") else {n for n, _ in v.world.equipment.worn.values()}
        assert worn and not worn & {row[0] for row in v.world.bag.slots.values()}


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or sys.argv[1] in name):
            test()
            print("ok", name)
