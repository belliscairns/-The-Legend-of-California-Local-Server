"""Putting things up and taking them down (ds/world/placing.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_placing.py"""
import logging
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import inventory as inv, loot as L, placing as P, spawns as S, trade as T  # noqa: E402
from ds.world.producer import try_out  # noqa: E402
from tests.test_commands import START, at_work, step  # noqa: E402
from tests.test_crafting import bag, refused, shop_game  # noqa: E402

FIRE = "processing_station_campfire"


class env:
    def __init__(self, **values):
        self.values = values

    def __enter__(self):
        os.environ.update(self.values)

    def __exit__(self, *_):
        for k in self.values:
            os.environ.pop(k, None)


def test_every_picture_can_be_sent():
    """What goes out for each of them is written once; only the picture differs from the dropped sack the game was SEEN to draw."""
    sack = L.bag_spawn(START).ds["instances"]
    with env(ALTA_PLACE_PAINTED="1"):
        for key, row in T.data()["placed"].items():
            spawn = L._spawn(L.BAG_CARRIER, P.picture(row), START, 90.0)
            try_out([S.build_entity(spawn, 100)])
            mine = spawn.ds["instances"]
            assert [i["script"] for i in mine] == [i["script"] for i in sack] and mine[1]["state"]["branch_value"] == sack[1]["state"]["branch_value"], key
    painted = [k for k, r in T.data()["placed"].items() if "mesh" not in r]
    refused(lambda: P.picture(T.data()["placed"]["building_tent"]), "cannot show")
    assert "building_tent" in painted and len(painted) < 15
    with env(ALTA_PLACE_SOLID="1"):
        assert P.picture(T.data()["placed"][FIRE])[1] == L.PLACED_BITS | 1 << 47
    print(f"{len(T.data()['placed'])} things can be put up, {len(painted)} of them only with ALTA_PLACE_PAINTED: OK")


def test_put_up_and_take_down():
    with at_work():
        ds, c, t = shop_game(((FIRE, 1), ("storage_box_common_t1", 2)))
        assert "Campfire" in c.answer("/place") and "you have no " in c.answer("/place kiln")
        assert c.answer("/place campfire").startswith("Campfire is up")
        (fire, key), = t.placing.up.items()
        x, y, z = ds.world.things[fire].place
        assert key == FIRE and FIRE not in bag(ds) and math.dist((x, y), START[:2]) == P.AHEAD and abs(z - START[2]) < 40
        assert "stands there already" in c.answer("/place storage_box_common_t1") and bag(ds) == {"storage_box_common_t1": 2}
        said = ds.panels.chat.lines
        t.feed_input([], 0.0), t.feed_input([84], 180.0)                    # P, but it is behind the player
        assert fire in ds.world.things and not said
        t.feed_input([], 0.0), t.feed_input([25], 0.0)
        assert "Charred Meat" in said[-2], said
        t.feed_input([], 0.0), t.feed_input([84], 0.0)
        assert fire not in ds.world.things and not t.placing.up and "Campfire is down" in said[-1]
        step(ds.world, 1)
        assert bag(ds) == {"storage_box_common_t1": 2, "timber_base": 15, "stone": 5}          # a campfire gives its materials back
        c.answer("/place storage_box_common_t1")
        t.feed_input([], 0.0), t.feed_input([84], 0.0)
        step(ds.world, 1)
        assert bag(ds)["storage_box_common_t1"] == 2                        # other things come back as they are
    print("up, F, and down again with P: OK")


def test_right_click_in_the_backpack():
    with at_work():
        ds, c, t = shop_game(((FIRE, 1), ("stone", 3)))
        t.feed_input([], 45.0)
        version = ds.panels.version
        assert ds.item_moves._try("test", lambda: ds.item_moves.use(ds.world.bag, 0))
        assert len(t.placing.up) == 1 and 0 not in ds.world.bag.slots and ds.panels.version > version
        (number,) = t.placing.up
        x, y, _ = ds.world.things[number].place
        assert abs(math.degrees(math.atan2(y - START[1], x - START[0])) - 45) < 1
        ds.item_moves.on_place = None
        ds.world.bag.slots[0] = (61, FIRE, 1.0)
        assert not ds.item_moves._try("test", lambda: ds.item_moves.use(ds.world.bag, 0)) and 0 in ds.world.bag.slots
    print("a right click puts it up where the player looks: OK")


def test_where_it_cannot_stand():
    with at_work():
        ds, c, t = shop_game(((FIRE, 3),))
        up = t.placing

        class Land:
            height, steep = staticmethod(lambda x, y: 100.0), 5.0
            at = lambda self, x, y: self.height(x, y)  # noqa: E731
            slope = lambda self, x, y: self.steep  # noqa: E731
        up.land = Land()
        fire, tent = T.data()["placed"][FIRE], T.data()["placed"]["building_tent"]
        up.land.steep = 20.0
        assert up.spot(fire)[2] == 100.0
        refused(lambda: up.spot(tent), "too steep")
        up.land.steep = 41.0
        refused(lambda: up.spot(fire), "too steep")
        up.land.steep, up.land.height = 0.0, lambda x, y: -39.0 if x < START[0] + 350 else -50.0
        refused(lambda: up.spot(fire), "too near the water")
        assert up.spot({})[2] == -39.0                                      # other things may stand near it
        up.land.height = lambda x, y: 900.0
        refused(lambda: up.spot(fire), "too far up or down")
        up.land.height = lambda x, y: 100.0
        assert "is up" in c.answer("/place campfire") and "stands there already" in c.answer("/place campfire") and bag(ds)[FIRE] == 2
        up.up.update({-n: "stone" for n in range(1, P.MOST_UP)})
        refused(lambda: up.put_up(FIRE), "take one down first")
        assert up.near() is not None and len(up.up) == 1                    # what is gone from the world is forgotten
    print("not on a slope, in the water or inside another: OK")


def test_not_inside_a_barrel():
    """Run 231544: the campfire's ring of stones lay round the foot of a barrel."""
    with at_work():
        ds, c, t = shop_game(((FIRE, 1),))
        ds.world.add_thing(S.parse_spawns("barrel@330,20,0", START)[0])
        assert "turn a little" in c.answer("/place campfire") and bag(ds) == {FIRE: 1}
        c.look(0.0, 90.0)
        ds.world.add_thing(S.parse_spawns("doe@0,300,0", START)[0])         # she walks on
        assert "is up" in c.answer("/place campfire")
    print("nothing goes up inside something else: OK")


def test_one_press_does_one_thing():
    """Run 231544: F opened a chest, and the same press showed the shop behind it."""
    with at_work():
        ds, c, t = shop_game(((FIRE, 1),))
        c.answer("/place campfire")
        box = ds.loot.drop({"stone": 1}, (START[0] + 150, START[1], START[2]))
        said = ds.panels.chat.lines
        for buttons in ([], [25]):                                          # the order of server.py: the chests first
            ds.loot.feed_input(buttons, 0.0), t.feed_input(buttons, 0.0)
        assert not any("Charred Meat" in line for line in said), said
        step(ds.world, 2)
        assert box not in ds.world.things
        for buttons in ([], [25]):
            ds.loot.feed_input(buttons, 0.0), t.feed_input(buttons, 0.0)
        assert any("Charred Meat" in line for line in said), said           # the next press is for the campfire
    print("one press of F does one thing: OK")


def test_f_cooks():
    """Run 231544: F was pressed seven times at a campfire, with meat in the backpack, and only the same list came."""
    with at_work():
        ds, c, t = shop_game(((FIRE, 1), ("tough_meat", 2)))
        c.answer("/place campfire")
        said = ds.panels.chat.lines
        for _ in range(3):
            t.feed_input([], 0.0), t.feed_input([25], 0.0)
        assert bag(ds) == {} and t.crafting.job.left == 2, (bag(ds), said)
        assert sum("Making" in line for line in said) == 2 and sum("Charred Meat, Fish" in line for line in said) == 1, said
        for _ in range(5):
            t.feed_input([], 0.0), t.feed_input([25], 0.0)                  # nothing left to cook: told once
        assert sum("Charred Meat, Fish" in line for line in said) == 1
        step(ds.world, 2 * 60)
        assert bag(ds) == {"cooked_food_charred_meat": 2}
        t.feed_input([], 0.0), t.feed_input([25], 0.0)
        assert sum("Charred Meat, Fish" in line for line in said) == 2      # later it is told again
        ds, c, t = shop_game((("workbench", 1), ("timber_base", 80), ("stone", 40)))
        c.answer("/place workbench")
        t.feed_input([], 0.0), t.feed_input([25], 0.0)
        assert t.crafting.job is None and "you have what it takes for" in " ".join(ds.panels.chat.lines)          # the player says which
        ds, c, t = shop_game((("workbench", 1), ("timber_base", 15), ("stone", 5)))
        c.answer("/place workbench")
        t.crafting.most = lambda recipe: recipe == "campfire"
        t.feed_input([], 0.0), t.feed_input([25], 0.0)
        assert t.crafting.job is None and bag(ds) == {"timber_base": 15, "stone": 5}, "also when there is only one: nothing is used up unasked"
    print("F at a campfire cooks, at a bench it asks which: OK")


def test_not_while_down():
    with at_work():
        ds, c, t = shop_game(((FIRE, 1),))
        ds.world.health = type("Down", (), {"down": True})()
        assert "you are down" in c.answer("/place campfire") and not ds.item_moves._try("test", lambda: ds.item_moves.use(ds.world.bag, 0))
        assert bag(ds) == {FIRE: 1} and not t.placing.up
        ds.world.health.down = False
        assert "is up" in c.answer("/place campfire")
    print("nothing goes up while the player is down: OK")


def test_what_is_outside_the_backpack():
    """For the saved game: together with the backpack it is always all that the player owns, and asking changes nothing."""
    with at_work():
        ds, c, t = shop_game(((FIRE, 1), ("storage_box_common_t1", 1), ("timber_base", 50), ("stone", 20)))
        assert t.outside() == {}
        c.answer("/place campfire")
        assert t.outside() == {"timber_base": 15, "stone": 5}
        t.yaw = 120.0
        t.placing.place("storage_box_common_t1")
        assert t.outside() == {"timber_base": 15, "stone": 5, "storage_box_common_t1": 1}
        c.answer("/craft axe 3")                                            # 5 wood and 2 stone each
        assert t.outside() == {"timber_base": 30, "stone": 11, "storage_box_common_t1": 1} == t.outside() and len(t.placing.up) == 2
        step(ds.world, 4)                                                   # one of the three is made and in the backpack
        assert t.outside()["timber_base"] == 25 and bag(ds)["axe_t1"] == 1
        step(ds.world, 8)
        fire, box = t.placing.up
        ds.world.remove_thing(box)                                          # /despawn: that is gone for good
        assert t.outside() == {"timber_base": 15, "stone": 5}
        before = bag(ds)
        t.placing.take(fire)
        step(ds.world, 1)
        assert t.outside() == {} and bag(ds)["timber_base"] == before["timber_base"] + 15 and bag(ds)["stone"] == before["stone"] + 5
    print("what is being made and what stands still belongs to the player: OK")


def test_off_without_the_setting():
    with at_work():
        ds, c, t = shop_game()
        assert T.from_env(ds.world, ds.giver, ds.panels) is None
        with env(ALTA_TRADE="1"):
            made = T.from_env(ds.world, ds.giver, ds.panels, ds.loot, ds.item_moves)
        assert made is not None and ds.item_moves.on_place == made.placing.from_bag
        made.feed_input([25, 84], 0.0), made.feed_input([], 0.0), made.feed_input([25, 84], 0.0)       # nothing near: nothing happens
        assert not ds.panels.chat.lines
    print("off without ALTA_TRADE: OK")


def test_nothing_put_up_is_lost_when_it_is_taken_down():
    """Found by the saving session: the three campfires that no recipe makes gave back nothing."""
    from ds.world import inventory, placing
    from ds.world.trade import data
    for key in data()["placed"]:
        back = placing.Placing.gives_back(key)
        assert back or key not in inventory.ITEMS, key
        assert all(n > 0 for n in back.values()), (key, back)
    print("whatever is taken down gives something back: OK")


def test_building_and_claims_are_off_by_default():
    """building.py hangs on this module: without ALTA_BUILDING and ALTA_LAND_CLAIM it is not there, and a storage box,
    which the game wants on a land claim, still goes up anywhere (tests/test_building.py has the rest)."""
    was = {k: os.environ.pop(k) for k in ("ALTA_BUILDING", "ALTA_LAND_CLAIM", "ALTA_PLACE_OWN") if k in os.environ}
    try:                                                 # "off" is asked here, whatever this run was started with
        with at_work():
            ds, c, t = shop_game((("storage_box_common_t1", 1),))
            assert t.placing.building is None and "is up" in c.answer("/place storage_box_common_t1")
            refused(lambda: t.placing.row("building_house_cabin"), "cannot be put up")
            refused(lambda: P.picture({"own": "SM_x"}), "cannot show")
            assert P.Placing.gives_back("storage_box_common_t1") == {"storage_box_common_t1": 1}
    finally:
        os.environ.update(was)
    with at_work(), env(ALTA_LAND_CLAIM="1"):
        ds, c, t = shop_game((("storage_box_common_t1", 1),))
        assert "land claim" in c.answer("/place storage_box_common_t1") and not t.placing.up
    print("no building and no claim rules without their switches: OK")


TACK, NO_PICTURE = "horse_tack", "This cannot be put up yet: the server has no picture"


def test_a_thing_without_a_picture_says_so_on_the_hud():
    """The owner's play of 28 December: a right click on Horse Tack, then "place" in its menu twice, about 2 s apart. The first try
    said "The server cannot show that one yet" in the chat, which is off for him, and red_texts.py kept it off the HUD; the other two
    were the same sentence within 3 s and trade.say dropped them. Now each try stands on the HUD. Every switch of his start file."""
    from ds.world import red_texts
    from tests.test_tent import Heard
    from tests.test_tent_and_ranch_owner import Owner
    with Owner(ALTA_HORSE_TACK="0") as g, Heard() as h:
        s = g.server
        g.give(TACK)
        slot = next(n for n, (_, key, _n) in s.world.bag.slots.items() if key == TACK)
        for _ in range(3):
            del h.red[:]
            assert not s.item_moves._try("test", lambda: s.item_moves.use(s.world.bag, slot))
            assert h.red and set(h.red) == {(NO_PICTURE, True)}, h.red      # the first try twice: the chat line's row and the refusal
            g.play(seconds=2.0)
        assert s.world.bag.slots[slot][1] == TACK and TACK not in g.placing.up.values() and g.menu.shown is None, "it is still in the backpack"
        try:
            g.placing.put_up(TACK)
            raise AssertionError("it stands")
        except T.Refused as ex:
            assert str(ex) == "Horse Tack cannot be put up yet: the server has no picture of it", ex
        g.fine()
    assert red_texts.words_for("Horse Tack cannot be put up yet: " + P.NO_PICTURE) == NO_PICTURE and len(NO_PICTURE) <= red_texts.LONGEST
    assert red_texts.words_for("the server cannot show that one yet") == "", "who only asks keeps quiet, as before"
    print("a thing without a picture: one line on the HUD at every try: OK")


def test_the_horse_tack_has_its_own_mesh_behind_its_switch():
    """ALTA_HORSE_TACK=1: the table's own mesh, announced by its path as furnish.py's Icebox is. READ: DCR_HorseTack names the mesh, the
    game's file list its folder. A right click shows it where he looks (the build menu), the game's own rules say where it may stand,
    F puts it up. Off: the row is what data/building.json says, and nothing is announced. Every switch of the owner's start file."""
    from ds import switches
    from ds.world import building as B, furnish, producer
    from tests.test_tent import Heard
    from tests.test_tent_and_ranch_owner import F, Owner
    assert dict((row[0], row[1]) for row in switches.SWITCHES)["ALTA_HORSE_TACK"] == "off"
    with Owner(ALTA_HORSE_TACK="0") as g:
        row = g.placing.row(TACK)
        assert "own" in row and "prop" not in row and "mesh" not in row and P.TACK_MESH not in furnish._numbers
        assert not g.menu.can_show(TACK)
    with Owner(ALTA_HORSE_TACK="1") as g, Heard() as h:
        s, placing = g.server, g.placing
        row = placing.row(TACK)
        assert row.get("prop") == P.TACK_MESH and "own" not in row and "own" in B.data()["placed"][TACK], "the file's row is not touched"
        assert g.menu.can_show(TACK) and P.TACK_MESH not in furnish._numbers, "a list announces nothing"
        # a right click: it is shown where he looks, and it is still his
        g.give(TACK)
        slot = next(n for n, (_, key, _n) in s.world.bag.slots.items() if key == TACK)
        s.item_moves._try("test", lambda: s.item_moves.use(s.world.bag, slot))
        g.play(seconds=0.6)
        assert g.menu.shown is not None and g.menu.item.key == TACK and s.world.bag.slots[slot][1] == TACK, (g.menu.why, h.red)
        number = furnish._numbers[P.TACK_MESH]
        assert number in furnish.NUMBERS and producer.ANNOUNCED[number] == producer.ds_asset_id(P.TACK_MESH)
        script, bits, values = P.picture(row)
        spawn = L._spawn(L.BAG_CARRIER, (script, bits, values), START, 90.0)     # the dropped sack's form with another mesh number:
        try_out([S.build_entity(spawn, 100)])                                   # it can be written
        assert [i["script"] for i in spawn.ds["instances"]] == [i["script"] for i in L.bag_spawn(START).ds["instances"]]
        # on bare land the game's own rule speaks (READ: RequireLandClaim, MainBase), not the missing picture
        del h.red[:]
        g.look(400), g.key(F)
        assert TACK not in placing.up.values() and h.red and "picture" not in h.red[-1][0] and "ranch" in h.red[-1][0], h.red
        # where the rules let it stand, F puts it up with that mesh, and it leaves the backpack
        check, placing.building.check = placing.building.check, lambda *a, **k: None
        try:
            g.look(400), g.key(F)
        finally:
            placing.building.check = check
        n, = [n for n, k in placing.up.items() if k == TACK]
        mesh = next(i for i in s.world.things[n].entity.ds_instances if i["script"] == L.PLACEABLE)["state"]["var_values"][L.PLACED_MESH]
        assert mesh.values[0].netid == number, mesh.values
        assert TACK not in [key for _, key, _n in s.world.bag.slots.values()], "the one that stands is the one he had"
        g.fine()
    print("ALTA_HORSE_TACK: a right click shows the table, the rules place it, it stands with its own mesh; off: as the file says: OK")


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
