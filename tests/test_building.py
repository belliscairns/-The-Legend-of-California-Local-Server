"""Land claims, whole buildings, kit pieces, furnish recipes and beds (ds/world/building.py, data/building.json).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_building.py"""
import math
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import building as B, events, inventory as inv, loot as L, placing as P, respawn, spawns as S, trade as T  # noqa: E402
from ds.world.producer import try_out  # noqa: E402
from tests.test_commands import START, at_work, step  # noqa: E402
from tests.test_crafting import bag, refused, shop_game  # noqa: E402
from tests.test_placing import env  # noqa: E402

BOTH = {"ALTA_BUILDING": "1", "ALTA_LAND_CLAIM": "1", "ALTA_BUILDING_ITEMS": "1"}
TENT, BOX, POST_OFFICE = "building_tent", "storage_box_common_t1", "building_trading_post"
POST_COST = (("lumber_base", 84), ("iron_bar", 20), ("component_building_common", 5), ("stone", 4), ("timber_base", 21))


class Flat:
    """Level land far from any water: the real start is on the coast, where the game allows no ranch either."""
    at = lambda self, x, y: START[2]  # noqa: E731
    slope = lambda self, x, y: 0.0  # noqa: E731


def play(items):
    ds, c, t = shop_game(items)
    t.placing.land = Flat()
    return ds, c, t


def walk(ds, t, x: float, y: float, yaw: float = 0.0) -> None:
    ds.world.player.position = (START[0] + x, START[1] + y, t.placing._ground(START[0] + x, START[1] + y))
    t.yaw = yaw


def test_the_numbers_are_the_games():
    d = B.data()
    tent, ranch = d["claims"]["tent"], d["claims"]["ranch"]
    assert (tent["half"], tent["cap"], tent["most"], tent["radius"]) == (800.0, 50, 1, 1181.2)        # all_STUI.txt:52244
    assert (ranch["half"], ranch["cap"], ranch["radius"]) == (4000.0, 450, 6656.0) and ranch["slots"]["House"] == 1
    assert d["world"]["DistanceFromWater"] == 1000.0 and d["world"]["DistanceFromOtherLandClaims"] == 200.0
    assert d["claims_land"] == {TENT: "tent"}
    cabin = d["buildings"]["building_house_cabin"]
    assert cabin["plan"] == "StarterCabin_Tier1_A" and cabin["type"] == "House" and cabin["cost"][0][1] == 15.0
    assert len(d["plans"]["StarterCabin_Tier1_A"]["pieces"]) == 73
    assert d["kit"]["kit_piece_wall4m"]["cost"] == [["timber_base", 8.0]]       # its cost table's default, not the old inline cost
    assert d["asks"]["furniture_bed_double"] == {"claim": True, "building": ["House"]} and d["asks"][BOX] == {"claim": True}
    assert d["asks"]["drafting_table"] == {"claim": True, "most": 1, "on": ["ranch"]}
    assert set(d["beds"]) >= {"furniture_bedroll", "furniture_bed_double"} and len(d["furnish"]) == 232
    whole = [n for n, p in d["plans"].items() if p["with_number"] == len(p["pieces"]) and len(p["pieces"]) > 1]
    assert {"TradingPost", "StorageShed", "StarterStable", "Sawmill", "LogCabin_01"} <= set(whole)
    print(f"{len(d['buildings'])} buildings, {len(d['plans'])} plans ({len(whole)} with a picture for every piece), "
          f"{len(d['kit'])} kit pieces, {len(d['asks'])} things with a claim rule: OK")


def test_off_by_default():
    with at_work():
        ds, c, t = shop_game(((BOX, 1),))
        assert t.placing.building is None and not hasattr(ds.world, "beds")
        refused(lambda: t.placing.row("building_house_cabin"), "cannot be put up")
        assert "mesh" not in t.placing.row(TENT)
        assert "is up" in c.answer("/place storage_box_common_t1")                  # no claim is asked for
        assert B.row(TENT, {"painted": 3333}) == {"painted": 3333} and B.back_for("kit_piece_window") is None
        assert B.attach(t.placing) is None and B.beds_of(ds.world) == []
        assert B.RANCH not in T.data()["placed"] and "mesh" not in T.data()["placed"][TENT] and not B._shared
    print("nothing of it without the switches: OK")


def test_every_piece_can_be_sent():
    """Each kit piece goes out exactly as the dropped sack the game was SEEN to draw; only the mesh number differs."""
    sack = L.bag_spawn(START).ds["instances"]
    numbers = {p["n"] for plan in B.data()["plans"].values() for p in plan["pieces"] if p["n"] is not None} | {B.POST}
    numbers |= {r["mesh"] for r in B.data()["placed"].values() if "mesh" in r} | {k["mesh"] for k in B.data()["kit"].values() if k.get("mesh")}
    for n in sorted(numbers):
        spawn = L._spawn(L.BAG_CARRIER, L.placed(n), START, 90.0)
        try_out([S.build_entity(spawn, 100)])
        mine = spawn.ds["instances"]
        assert [i["script"] for i in mine] == [i["script"] for i in sack] and mine[1]["state"]["branch_value"] == sack[1]["state"]["branch_value"]
    with env(ALTA_BUILDING="1"):
        for key, row in B.data()["placed"].items():
            if "own" in row or "plan" in row and B.first_piece(row["plan"]) is None:
                refused(lambda: P.picture(row), "cannot show")               # only with ALTA_PLACE_OWN, never sent; the mine: no piece has a number
            else:
                assert P.picture(B.row(key, T.data()["placed"].get(key)))[0] == L.PLACEABLE, key
        with env(ALTA_PLACE_OWN="1"):
            script, bits, values = P.picture(B.data()["placed"]["furniture_couch"])
            assert bits == L.PLACED_BITS and L.PLACED_MESH not in values and values[L.IS_PLACED] is True
    print(f"{len(numbers)} pictures of pieces, posts and stand-ins can be sent: OK")


def test_a_tent_claims_the_land():
    with at_work(), env(**BOTH):
        ds, c, t = play(((BOX, 60), ("furniture_icebox", 2), ("drafting_table", 1), ("furniture_bed_double", 1)))
        b = t.placing.building
        assert TENT in inv.ITEMS and b is not None
        refused(lambda: t.placing.put_up(BOX), "on your land claim", "tent")
        said = t.placing.put_up(TENT)
        assert "is up" in said and "8 m around it is your claim" in said, said
        (tent,) = t.placing.up
        claim, = b.claims()
        assert claim.kind == "tent" and claim.half == 800.0 and claim.holds(START[0] + 300 + 790, START[1]) and not claim.holds(START[0] + 300 + 810, START[1])
        assert len(b.parts[tent]) == 1                                        # its mailbox, 2.15 m forward and 2.7 m to the side
        box = ds.world.things[b.parts[tent][0]].place
        assert abs(math.dist(box[:2], ds.world.things[tent].place[:2]) - math.hypot(215, 270)) < 1
        refused(lambda: t.placing.put_up(TENT), "tent already")
        walk(ds, t, 0, 300)
        assert "is up" in t.placing.put_up(BOX)
        refused(lambda: t.placing.put_up("drafting_table"), "needs a ranch")
        refused(lambda: t.placing.put_up("furniture_bed_double"), "in a House")
        assert "is up" in t.placing.put_up("furniture_icebox", ahead=450) if "mesh" in t.placing.row("furniture_icebox") else True
        walk(ds, t, 1000, 600, 0.0)                                           # on the claim, but 3 m ahead is outside it
        refused(lambda: t.placing.put_up(BOX), "outside your claim")
        walk(ds, t, 3000, 0)
        refused(lambda: t.placing.put_up(BOX), "on your land claim")
        walk(ds, t, 0, 300)
        used, limit = b.cap(claim)
        assert limit == 50 and used == len(t.placing.up) - 1
        B.data()["claims"]["tent"]["cap"] = used                              # placing.MOST_UP (40) comes before the game's 50
        try:
            refused(lambda: t.placing.put_up(BOX, ahead=500), "claim is full")
        finally:
            B.data()["claims"]["tent"]["cap"] = 50
        assert "your claim, 16 m by 16 m" in b.use(tent, TENT)
        walk(ds, t, 0, 0)
        t.feed_input([], 0.0), t.feed_input([84], 0.0)                        # P at the tent
        step(ds.world, 1)
        assert tent not in ds.world.things and not b.claims() and bag(ds)[TENT] == 1 and box not in [x.place for x in ds.world.things.values()]
    print("a tent claims 16 m by 16 m, and the rules ask for it: OK")


def test_claims_keep_apart_and_from_water():
    with at_work(), env(**BOTH):
        ds, c, t = play(((BOX, 1),))
        b = t.placing.building
        t.placing.put_up(TENT)
        walk(ds, t, 4000, 0)
        refused(lambda: b.command("ranch"), "over your other claim")
        walk(ds, t, 9000, 0)
        assert "80 m by 80 m" in b.command("ranch") and {x.kind for x in b.claims()} == {"tent", "ranch"}
        refused(lambda: b.command("ranch"), "ranch already")
        assert "Ranch: 80 m by 80 m" in b.command("claim") and "Tent: 16 m by 16 m" in b.command("claim")
        one, two = B.Claim("tent", (0, 0, 0), 0.0), B.Claim("tent", (2000, 0, 0), 45.0)
        assert not one.overlaps(two) and one.overlaps(B.Claim("tent", (1900, 0, 0), 45.0))

        class Land:
            at = lambda self, x, y: -50.0 if x > START[0] + 20000 + 1500 else 100.0  # noqa: E731
            slope = lambda self, x, y: 0.0  # noqa: E731
        ds2, c2, t2 = shop_game(((BOX, 1),))
        t2.placing.land = Land()
        ds2.world.player.position = (START[0] + 20000, START[1], 100.0)
        refused(lambda: t2.placing.put_up(TENT), "22 m from the water")
        ds2.world.player.position = (START[0] + 17000, START[1], 100.0)
        assert "is up" in t2.placing.put_up(TENT)
    print("claims do not overlap and keep their distance from the water: OK")


def test_a_house_from_its_plan():
    told = []
    events.listen(lambda what, facts: told.append((what, facts)), "build")
    try:
        with at_work(), env(**BOTH):
            ds, c, t = play((("stone", 1),))
            b = t.placing.building
            b.command("ranch")
            walk(ds, t, 0, 500)
            assert "Trading Post" in b.command("") and "15 pieces, 15 of them with a picture" in b.command("cost trading post")
            refused(lambda: b.command("trading post"), "you lack", "84 Lumber")
            for item, n in (*POST_COST, ("log", 10), ("stone", 50), ("timber_base", 50)):
                ds.giver.give(item, n)
            step(ds.world, 1)
            before = len(ds.world.things)
            said = b.command("trading post")
            assert "is up" in said and "15 of its 15 pieces are drawn" in said, said
            house = next(n for n, k in t.placing.up.items() if k == POST_OFFICE)
            assert len(b.parts[house]) == 14 and len(ds.world.things) == before + 15
            assert bag(ds) == {"stone": 51, "log": 10, "timber_base": 50}, bag(ds)             # the recipe and the 15 pieces
            origin, yaw = b.origin(POST_OFFICE, ds.world.things[house])
            roof = B.data()["plans"]["TradingPost"]["pieces"][-1]
            assert any(math.dist(x.place, b._at(origin, yaw, roof["at"])) < 1 for x in ds.world.things.values())
            assert told and told[-1][1] == {"item": POST_OFFICE, "type": "TradingPost"}
            refused(lambda: b.command("trading post"), "no place for another")
            walk(ds, t, 0, 0)
            refused(lambda: t.placing.take(next(n for n, k in t.placing.up.items() if k == B.RANCH)), "building stands on the ranch")
            walk(ds, t, 0, 500)
            assert "Trading Post is down" in t.placing.take(house)
            step(ds.world, 1)
            assert len(ds.world.things) == before and bag(ds)[POST_OFFICE] == 1                # folded into the item
            slot = next(s for s, (_, k, _) in ds.world.bag.slots.items() if k == POST_OFFICE)
            assert t.placing.from_bag(POST_OFFICE, 0, slot)                                    # unfolding costs the unpack recipe
            assert bag(ds) == {"stone": 1}, bag(ds)
            # a save puts only the first piece back (local_world.py): the rest comes by itself
            house = next(n for n, k in t.placing.up.items() if k == POST_OFFICE)
            for part in b.parts.pop(house):
                ds.world.remove_thing(part)
            b._seen = frozenset()
            t.placing.near()
            assert len(b.parts[house]) == 14
        with at_work(), env(ALTA_BUILDING="1", ALTA_BUILD_PIECES="5"):
            ds, c, t = play(POST_COST)
            said = t.placing.building.command("trading post")                                  # no claim rules without ALTA_LAND_CLAIM
            assert "5 of its 15 pieces are drawn" in said and "10 are left out" in said, said
    finally:
        events.forget()
    print("a house stands as its kit pieces, costs what the game's files say, folds and unfolds: OK")


def test_things_stand_in_a_house_and_beds_wake():
    with at_work(), env(**BOTH):
        ds, c, t = play((("furniture_bed_double", 1), ("furniture_bedroll", 1), *POST_COST, ("log", 30), ("stone", 200), ("timber_base", 200)))
        b = t.placing.building
        b.command("ranch")
        walk(ds, t, 0, 600)
        b.placing.put_up("building_house_log_cabin_01", paid=True)
        refused(lambda: t.placing.put_up("building_house_log_cabin_01", paid=True), "no place for another")
        walk(ds, t, 100, 700)
        assert "House" in b.building_at(START[0] + 400, START[1] + 700)
        assert "is up" in t.placing.put_up("furniture_bed_double")                             # between the floor pieces of the house
        assert ds.world.beds() == b.beds() and len(b.beds()) == 1
        bed = b.beds()[0]
        number = next(n for n, k in t.placing.up.items() if k == "furniture_bed_double")
        assert "your bed" in b.use(number, "furniture_bed_double")
        assert respawn.choose((bed[0] + 500, bed[1], bed[2]), [], beds=B.beds_of(ds.world)) == (bed, "their bed")
    print("furniture stands inside a house, and a bed there is a wake-up place: OK")


def test_kit_pieces_and_furnish():
    with at_work(), env(**BOTH):
        ds, c, t = play((("timber_base", 10), ("lumber_base", 200), ("component_building_common", 5)))
        b = t.placing.building
        assert "kit pieces have a picture" in b.command("piece")
        refused(lambda: b.command("piece wall4m"), "on your land claim")
        refused(lambda: b.command("furnish dining chair"), "on your land claim")
        t.placing.put_up(TENT)
        walk(ds, t, 0, 300)
        key = "kit_piece_wall4m"
        assert key in B.data()["kit"] and "is up" in b.command("piece wall4m")
        cost = dict(B.data()["kit"][key]["cost"])
        assert bag(ds)["timber_base"] == 10 - cost["timber_base"]
        t.placing.take(next(n for n, k in t.placing.up.items() if k == key))
        step(ds.world, 1)
        assert bag(ds)["timber_base"] == 10                                                   # P gives the material back
        assert "takes" in b.command("furnish dining chair cost")
        chair = B.data()["furnish"]["dining_chair"] if "dining_chair" in B.data()["furnish"] else None
        made = b.command("furnish dining chair")
        step(ds.world, 1)
        assert made.startswith("Made 1 ") and any(k.startswith("furniture_dining_chair") for k in bag(ds)), (made, bag(ds), chair)
        refused(lambda: b.command("furnish piano"), "you lack")
    with at_work(), env(ALTA_LAND_CLAIM="1"):                                                   # the rules alone, no building
        ds, c, t = play(((BOX, 1),))
        refused(lambda: t.placing.put_up(BOX), "on your land claim")
        refused(lambda: t.placing.building.command(""), "switched off")
    print("single kit pieces and the furnish recipes: OK")


def test_solid_is_the_whole_house_and_never_the_ghost():
    from ds.world import build_place
    made, spawn = [], L._spawn
    L._spawn = lambda recipe, part, place, yaw: made.append(bool(part[1] & P.SOLID)) or spawn(recipe, part, place, yaw)
    try:
        for word in ("0", "1"):
            with at_work(), env(ALTA_BUILDING="1", ALTA_PLACE_SOLID=word):
                ds, c, t = play(POST_COST)
                b = t.placing.building
                b.command("ranch")
                walk(ds, t, 0, 500)
                made.clear()
                assert "15 of its 15 pieces" in b.command("trading post")
                assert made == [word == "1"] * 15, ("all of its pieces, or none", made)
                for key in (TENT, "kit_piece_wall4m", BOX):       # what the build menu shows before F moves with the look
                    made.clear()
                    shown = build_place.Preview(b, key, lambda pose: "")
                    shown.spot = build_place.Spot((START[0] + 900.0, START[1], START[2]), 0.0, "", ())
                    shown._bring()
                    assert made == [False], (key, made)
                    shown.end()
    finally:
        L._spawn = spawn
    print("ALTA_PLACE_SOLID: every piece of a house has the bit, the thing that is only shown never: OK")


def test_one_wakes_up_beside_a_solid_bed():
    with at_work(), env(ALTA_BUILDING="1"):
        ds, c, t = play((("furniture_bed_double", 1), (BOX, 1)))
        t.placing.put_up("furniture_bed_double")
        (bed,) = t.placing.up
        at = tuple(ds.world.things[bed].place)
        assert B.beds_of(ds.world) == [at], "as before"
        with env(ALTA_PLACE_SOLID="1"):
            (wakes,) = B.beds_of(ds.world)
            assert abs(math.dist(wakes[:2], at[:2]) - B.BESIDE) < 0.2 and wakes[2] == at[2]
            ds.world.add_thing(L.bag_spawn(wakes))                              # something lies there: the other side
            (other,) = B.beds_of(ds.world)
            assert math.dist(other[:2], wakes[:2]) > 200.0 and abs(math.dist(other[:2], at[:2]) - B.BESIDE) < 0.2
    print("with ALTA_PLACE_SOLID one wakes up beside the bed, not in it: OK")


def test_nothing_stands_at_the_corners_of_a_claim():
    """The four made-up posts are gone (26 December 2026), also for an old start file that still names their switch."""
    with at_work(), env(ALTA_BUILDING="1", ALTA_CLAIM_MARKS="1"):
        ds, c, t = play(())
        b = t.placing.building
        t.placing.put_up(TENT, paid=True)
        (tent,) = t.placing.up
        assert len(b.parts[tent]) == 1, "its mailbox"
        walk(ds, t, 0, 20_000)
        before = set(ds.world.things)
        b.command("ranch")
        ranch = next(n for n, k in t.placing.up.items() if k == B.RANCH)
        assert b.parts[ranch] == [] and set(ds.world.things) - before == {ranch}, "its own flag and nothing else"
        assert [c.kind for c in b.claims()] == ["tent", "ranch"] and len(b.claims()[-1].corners()) == 4, "the land is claimed as before"
        t.placing.take(ranch)
        assert ranch not in b.parts and len(b.claims()) == 1
    print("a ranch stands with its flag alone, its land claimed, gone when it is taken down: OK")


def test_a_folded_building_asks_the_rules_without_land_claim():
    """ALTA_BUILDING_ITEMS alone: a house out of the backpack still needs the ranch, and there is one tent."""
    cabin = "building_house_cabin"
    kept = {k: inv.ITEMS.pop(k) for k in list(B.data()["buildings"]) if k in inv.ITEMS}
    try:
        with at_work(), env(ALTA_BUILDING="1", ALTA_BUILDING_ITEMS="1"):
            ds, c, t = play(((BOX, 1), ("log", 1), ("stone", 50), ("timber_base", 50)))
            assert "is up" in t.placing.put_up(BOX), "ALTA_LAND_CLAIM is off: other things stand anywhere"
            walk(ds, t, 0, 3000)
            refused(lambda: t.placing.put_up(TENT) and t.placing.put_up(TENT), "tent already")
            refused(lambda: t.placing.spot(t.placing.row(cabin), key=cabin), "needs a ranch")
            pose = P.Pose((START[0] + 900.0, START[1] + 3000.0, START[2]), 0.0, rules=False)
            refused(lambda: t.placing.spot(t.placing.row(cabin), key=cabin, pose=pose), "ranch")
    finally:
        for k in list(B.data()["buildings"]):
            inv.ITEMS.pop(k, None)
        inv.ITEMS.update(kept)
    print("a folded house needs a ranch and a second tent is refused, also without ALTA_LAND_CLAIM: OK")


def test_a_folded_house_is_unpacked_with_logs_that_lie_ready():
    """A log never comes into the backpack: with ALTA_BUILD_LOGS the logs near count, as for a new house; else a folded house is lost."""
    cabin = "building_house_cabin"
    kept = {k: inv.ITEMS.pop(k) for k in list(B.data()["buildings"]) if k in inv.ITEMS}
    try:
        with at_work(), env(ALTA_BUILDING="1", ALTA_BUILDING_ITEMS="1"):
            ds, c, t = play((("stone", 60), ("timber_base", 60)))
            t.placing.building.command("ranch")
            walk(ds, t, 0, 500)
            ds.giver.give(cabin, 1)
            step(ds.world, 1)
            x, y, z = ds.world.player.position
            logs, hidden = [SimpleNamespace(pos=(x + 50.0 * n, y, z), step=["log", 10, []]) for n in range(12)], []
            t.placing.timber = SimpleNamespace(logs=logs, hand=None, tow=None, hide=hidden.append, load_of=lambda n: [])
            refused(lambda: t.placing.put_up(cabin), "you lack 10 of")
            with env(ALTA_BUILD_LOGS="1"):
                kept_logs, logs[:] = logs[:], logs[:9]
                refused(lambda: t.placing.put_up(cabin), "you lack 1 of")
                assert len(logs) == 9 and not hidden and bag(ds)["stone"] == 60, "refused: nothing is taken"
                logs[:] = kept_logs
                assert "Cabin is up" in t.placing.place("cabin")
            step(ds.world, 1)
            assert len(logs) == 2 and len(hidden) == 10 and bag(ds) == {"stone": 10, "timber_base": 10}, (len(logs), bag(ds))
            t.placing.take(next(n for n, k in t.placing.up.items() if k == cabin))
            step(ds.world, 1)
            assert bag(ds) == {"stone": 10, "timber_base": 10, cabin: 1}, "folded again: one house, and its unpacking is spent"
    finally:
        for k in list(B.data()["buildings"]):
            inv.ITEMS.pop(k, None)
        inv.ITEMS.update(kept)
    print("a folded house is unpacked with the logs that lie ready, each once: OK")


def test_without_the_items_switch_and_with_crafting():
    """Review: crafting.py reads trade.json's "placed" for whatever stands; and a building as a backpack item was never sent."""
    kept = {k: inv.ITEMS.pop(k) for k in list(B.data()["buildings"]) if k in inv.ITEMS}       # as in a server without the switch
    try:
        with at_work(), env(ALTA_BUILDING="1", ALTA_LAND_CLAIM="1"):
            ds, c, t = play((*POST_COST, ("timber_base", 8)))
            b = t.placing.building
            assert b.items == [] and not set(B.data()["buildings"]) & set(inv.ITEMS)
            assert T.data()["placed"][TENT]["mesh"] == 4567 and B.RANCH in T.data()["placed"]  # crafting's own look-up sees them
            b.command("ranch")
            assert t.crafting.stations() == {} and "Not done" not in c.answer("/recipes campfire")
            walk(ds, t, 0, 500)
            assert "15 of its 15 pieces" in b.command("trading post") and bag(ds) == {"timber_base": 8}
            walk(ds, t, 0, 1200)
            assert "is up" in b.command("piece wall4m")
            assert t.crafting.stations() == {} and isinstance(t.crafting.open_here(), dict)
            house = next(n for n, k in t.placing.up.items() if k == POST_OFFICE)
            assert "gives its materials back" in b.use(house, POST_OFFICE)
            walk(ds, t, 0, 500)
            t.placing.take(house)
            step(ds.world, 1)
            assert bag(ds) == dict(POST_COST), bag(ds)                                          # no item to fold it into
        with at_work():
            ds, c, t = shop_game(((BOX, 1),))                                                   # the next join without the switch
            assert B.RANCH not in T.data()["placed"] and "mesh" not in T.data()["placed"][TENT] and not B._shared
    finally:
        inv.ITEMS.update(kept)
    print("no building is an item without ALTA_BUILDING_ITEMS, and crafting goes on beside a house: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
