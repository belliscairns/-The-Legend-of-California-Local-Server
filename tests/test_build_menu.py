"""The build menu, the thing that is shown before it stands, snapping, doors (ds/world/build_menu.py, build_place.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_build_menu.py"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import build_menu as M, build_place as BP, building as B, shop_window as W  # noqa: E402
from ds.world.local_world import LocalWorld  # noqa: E402
from ds.world.trade import Refused  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

U, F, P, RIGHT, R, E = 46, 25, 84, 1, 2, 15
ON = {"ALTA_BUILDING": "1", "ALTA_BUILD_MENU": "1", "ALTA_SHOP_WINDOW": "buy", "ALTA_SHOP_WINDOW_BITS": "data", "ALTA_SHOP_WINDOW_ROWS": "12",
      "ALTA_WINDOW_PAGES": "1", "ALTA_PROMPTS": "1", "ALTA_BUILD_LOGS": "1", "ALTA_WORLD_PACKETS": "24", "ALTA_SPAWNS": ""}
TENT_TAKES = {"cloth": 15, "timber_base": 50, "sinew": 3, "component_weapon_common_t1_t2": 8}


class Flat:
    """Level land far from any water."""
    def __init__(self, z):
        self.z = z
    at = lambda self, x, y: self.z  # noqa: E731
    slope = lambda self, x, y: 0.0  # noqa: E731


class Built(Started):
    def __init__(self, **extra):
        super().__init__(**{**ON, **extra})

    def __enter__(self):
        super().__enter__()
        s = self.server
        s.trade.placing.land = Flat(s.world.player.position[2])
        for n in list(s.world.things):
            s.world.remove_thing(n)
        self.say("/clearinventory")
        self.menu = s.trade.placing.building.menu
        self.up = s.trade.placing.up
        return self

    def give(self, **items):
        for key, n in items.items():
            self.server.giver.give(key, float(n))
        self.play(seconds=1.0)

    def tap(self, *buttons):
        self.play(*buttons, seconds=0.13)
        self.play(seconds=0.2)

    @property
    def window(self):
        return W.current(self.server.trade)

    def names(self):
        return [W.row_name(shown.row) for shown in self.window.rows]

    def click(self, start, event=W.RIGHT_CLICK):
        for _ in range(12):
            at = next((k for k, name in enumerate(self.names()) if name.startswith(start)), None)
            if at is not None:
                break
            self.play(seconds=0.6)
            self.click("More >")
        assert at is not None, (start, self.names())
        self.play(seconds=0.6)                                       # no double click
        assert W.feed_click(3, W._parts["rows"][at], W.R_ROW, event)
        self.play(seconds=0.5)

    def look(self, x, y):
        """Looks at a spot of the ground, given from where the player stands."""
        px, py, pz = self.server.world.player.position
        self.menu.pitch = -math.degrees(math.atan2(BP.EYE, math.hypot(x, y)))
        self.menu.yaw = math.degrees(math.atan2(y, x))
        shown = self.menu.shown
        shown.moved = -math.inf
        self.menu._look()
        return shown.spot

    def ok(self):
        bad = [x for x in self.faults.lines if "BUILD" in x or "TRADE" in x or "PAGES" in x or "WINDOW" in x or "failed" in x or "refused" in x]
        assert not bad, bad


def test_off_nothing_is_there():
    with Started(ALTA_BUILDING="1", ALTA_SHOP_WINDOW="buy", ALTA_WINDOW_PAGES="1") as g:
        assert g.server.trade.placing.building.menu is None
        keys = [U, F]
        assert M.feed_input(g.server, keys, 0.0, 0.0, False, False) is keys
        assert M.for_panels(g.server, keys) is keys
        g.play(U, seconds=0.13)
        assert g.server.panels.open == "ranch"                       # the game's own empty window, as before
    print("without the switch: nothing: OK")


def test_the_shapes_fit_the_games_plans():
    """The geometry is not guessed: in the game's own 28 plans floors do not overlap and doors stand where FITS puts them."""
    pairs = over = doors = fit = 0
    for plan in B.data()["plans"].values():
        pieces = [BP.Piece(p["kit"], p["at"], p["yaw"], bool(p.get("flip"))) for p in plan["pieces"] if p.get("kit") and "tilt" not in p]
        floors = [p for p in pieces if p.kind == "floor"]
        for i, p in enumerate(floors):
            near = [q for q in floors[i + 1:] if abs(q.at[2] - p.at[2]) < 1]
            pairs += len(near)
            over += sum(p.clashes(q) for q in near)
        for p in pieces:
            if p.key == "kit_piece_door":
                doors += 1
                spots = [(w.spot(0.0, along), w.yaw + turn) for w in pieces if w.kind == "wall" for pat, walls, places in BP.FITS
                         if pat == r"^door$" and BP.re.match(walls, BP.short(w.key)) for along, turn in places]
                fit += any(math.dist(at, p.at[:2]) < 5 and abs((yaw - p.yaw + 180) % 360 - 180) < 1 for at, yaw in spots)
    assert pairs > 10000 and over < pairs * 0.002, (pairs, over)
    assert doors > 20 and fit >= doors * 0.8, (doors, fit)
    print(f"{over} of {pairs} pairs of floors overlap, {fit} of {doors} doors stand where a door is put: OK")


def test_from_the_key_to_a_tent():
    with Built() as g:
        g.give(**{**TENT_TAKES, "stone": 2})
        g.tap(U)
        assert g.window.open and any(n.startswith("No land of yours") for n in g.names()), g.names()
        g.tap(U)
        assert not g.window.open, "U closes it again"
        g.play(seconds=1.5)
        g.tap(U)
        g.play(seconds=3.0)
        assert g.window.open, "the window's own watch does not close a list without a thing"
        g.click("Tent")
        assert "Show it in front of me" in g.names() and any(n.startswith("- 50 ") and "(you have 50)" in n for n in g.names()), g.names()
        g.click("Show it")
        assert not g.window.open and g.menu.shown is not None and not g.up
        ghosts = list(g.menu.shown.numbers)
        assert len(ghosts) == 1 and all(n in g.server.world.things for n in ghosts)      # the tent alone: no made-up posts at its land's corners
        spot = g.look(600, 0)
        assert abs(math.dist(spot.at[:2], g.server.world.player.position[:2]) - 600) < 25
        before = g.menu.shown.spot.yaw
        g.tap(R)
        assert (g.menu.shown.spot.yaw - before) % 360 == 15
        assert g.bag() == {**TENT_TAKES, "stone": 2}, "nothing is taken while it is only shown"
        g.look(600, 0)
        g.tap(F)
        assert list(g.up.values()) == ["building_tent"] and g.bag() == {"stone": 2}, (g.up, g.bag(), g.menu.why)
        assert g.menu.shown is None and not any(n in g.server.world.things for n in ghosts)
        g.tap(F)
        assert list(g.up.values()) == ["building_tent"]
        g.ok()
    print("U, a click, a look, a turn, F: the tent stands and is paid once: OK")


def on_land(g):
    """A ranch, and the player on it."""
    s = g.server
    s.trade.placing.put_up(B.RANCH)
    g.play(seconds=0.3)


def begin(g, key):
    kit = B.data()["kit"][key]
    g.menu.choose(M.Item(key, kit["cost"]))
    g.play(seconds=0.5)
    assert g.menu.shown is not None, key


def put(g, key, x, y, turn=0):
    if g.menu.shown is None or g.menu.item.key != key:
        begin(g, key)
    g.menu.shown.turns = turn
    g.look(x, y)
    before = set(g.up)
    said = g.menu.confirm()
    new = [n for n in g.up if n not in before]
    assert said and len(new) == 1, (key, g.menu.why)
    return g.server.world.things[new[0]], new[0]


def test_a_hut_of_pieces_and_its_door():
    with Built() as g:
        s = g.server
        s.world.player.position = (*s.world.player.position[:2], s.trade.placing.land.z)
        on_land(g)
        g.give(timber_base=300, lumber_base=300, iron_bar=20, stone=300)
        a, na = put(g, "kit_piece_foundation_4m", 500, 0)
        b_, nb = put(g, "kit_piece_foundation_4m", 900, 0)
        one, two = (BP.Piece("kit_piece_foundation_4m", t.place, BP.yaw_of(t)) for t in (a, b_))
        assert abs(math.dist(one.middle(), two.middle()) - 400) < 1 and a.place[2] == b_.place[2], (one.middle(), two.middle())
        wall, nw = put(g, "kit_piece_wall4m_door", 300, 0)
        w = BP.Piece("kit_piece_wall4m_door", wall.place, BP.yaw_of(wall))
        assert all(min(math.dist(c, d) for d in one.corners()) < 2 for c in w.corners()), "the wall stands on the floor's edge"
        top, nt = put(g, "kit_piece_wall4m", 300, 0)
        assert abs(top.place[2] - wall.place[2] - 400) < 1, "a second wall goes on top of the first"
        door, nd = put(g, "kit_piece_door", 300, 0)
        assert abs(math.dist(door.place[:2], wall.place[:2]) - 270) < 1
        begin(g, "kit_piece_door")
        g.look(300, 0)
        assert g.menu.confirm() == "" and "has one already" in g.menu.why, g.menu.why
        g.menu.stop()
        # the door: F opens it, F shuts it, and the save has it shut
        shut = BP.yaw_of(door)
        px, py = s.world.player.position[:2]
        dot = BP.turned(0.0, 70.0, shut)
        mx, my = door.place[0] + dot[0], door.place[1] + dot[1]
        away = 120.0 / math.dist((px, py), (mx, my))
        s.world.player.position = (mx + (px - mx) * away, my + (py - my) * away, s.world.player.position[2])
        g.play(seconds=1.2)
        x, y = s.world.player.position[:2]
        g.menu.pitch, g.menu.yaw = -15.0, math.degrees(math.atan2(my - y, mx - x))
        assert g.menu.door() == nd, "F is for the door he looks at"
        g.menu.swing(nd)
        assert abs((door.entity.rotation[1] - shut + 180) % 360 - 180) in (90.0,) and BP.yaw_of(door) == shut
        g.play(seconds=0.5)
        g.menu.swing(nd)
        assert door.entity.rotation[1] == shut and door.entity.shut_yaw is None
        s.world.player.position = (mx - 185.0, my, s.world.player.position[2])              # the stand-in game looks along X
        g.play(seconds=0.5)
        g.tap(F)
        assert BP.yaw_of(door) == shut and door.entity.rotation[1] != shut, "a tap on F opens it"
        x_, y_ = BP.turned(0.0, 70.0, door.entity.rotation[1])
        s.world.player.position = (door.place[0] + x_ - 185.0, door.place[1] + y_, s.world.player.position[2])
        g.play(seconds=0.5)
        g.tap(F)
        assert door.entity.rotation[1] == shut, "and another one shuts it"
        # all of it comes back
        for n, k in list(g.up.items()):
            if k != B.RANCH:
                g.menu.take(n, k)
        g.play(seconds=0.5)
        assert g.bag() == {"timber_base": 300, "lumber_base": 300, "iron_bar": 20, "stone": 300}, g.bag()
        g.ok()
    print("floors and walls fit together, a door goes into its wall, opens and shuts, all comes back: OK")


def test_refusals_cost_nothing():
    with Built() as g:
        g.give(timber_base=8)
        g.tap(U)
        assert not any("Walls" in n for n in g.names()), "without land there are no walls in the list"
        g.tap(U)
        g.play(seconds=1.5)
        begin(g, "kit_piece_wall4m")
        g.look(300, 0)
        g.tap(F)
        assert not [k for k in g.up.values()] and g.bag() == {"timber_base": 8} and "land claim" in g.menu.why, g.menu.why
        g.tap(U)                                                                     # back to the list, with the reason over it
        assert g.window.open and "land claim" in g.window.note.lower() and g.menu.shown is None, g.window.note
        g.tap(U)
        g.play(seconds=1.5)
        begin(g, "kit_piece_wall4m")
        g.tap(RIGHT)
        assert g.menu.shown is None and not g.server.trade.placing.building.ghosts
        try:
            g.menu.choose(M.Item("kit_piece_wall4m", [["timber_base", 9.0]]))
            raise AssertionError("not refused")
        except Refused as ex:
            assert "lack" in str(ex)
        g.ok()
    print("without land or material nothing stands and nothing is taken: OK")


def test_f_twice_on_a_bad_spot_and_the_reason_stays():
    """The owner's run, 23:28:21.324 and .631 (and twice more): F, and F again a third of a second later. The reason came at the first press.
    At the second it is no new line, so "It cannot stand there: U tells why" was said after all. With ALTA_SMALL_LINES=1 that is a line in the
    same place: it pushed the reason out after 0.6 s and stood there for 8 s. The reason is what stays, with and without that switch."""
    from tests.test_red_message import banner, fresh
    from tests.test_small_lines import OWN, SMALL, Screen
    from ds.world import red_message
    for env in (SMALL, OWN):
        fresh()
        with Built(**env) as g:
            g.give(timber_base=8)
            begin(g, "kit_piece_wall4m")
            see = Screen(g)
            see.play(10.0)                               # the line of keys has had its time
            del see.drawn[:], see.stood[:]
            see.big.clear()
            g.look(300, 0)
            for _ in range(2):
                g.play(F, seconds=0.1)
                see.play(0.2)
            assert "land claim" in g.menu.why and not g.up, g.menu.why
            see.play(1.2)
            g.play(F, seconds=0.1)                       # and once more while it stands there: no second line, no general one
            see.play(12.0)
            (reason,) = see.drawn
            assert "land claim" in reason and see.stood == [(reason, 8.0)] and M.HINT_NO not in see.big, (see.drawn, see.stood, see.big)
            g.play(F, seconds=0.1)                       # when it is gone the reason comes anew
            see.play(1.0)
            assert see.drawn == [reason, reason] and M.HINT_NO not in see.big, see.drawn
            g.tap(U)                                     # and U still tells why, over the list
            assert g.window.open and "land claim" in g.window.note.lower(), g.window.note
            g.tap(U)
            # without ALTA_RED_MESSAGES nothing gives the reason on the HUD: then the general line is what there is
            os.environ["ALTA_RED_MESSAGES"] = "0"
            g.play(seconds=10.0)
            begin(g, "kit_piece_wall4m")
            g.look(300, 0)
            assert g.menu.confirm() == "" and "land claim" in g.menu.why
            assert M.HINT_NO in ([x.text for x in red_message._now.lines] if env is SMALL else [banner()]), (red_message._now.lines, banner())
            g.ok()
    print("F twice on a bad spot: the reason stays, the general line does not push it out: OK")


def test_a_house_and_the_backpack():
    post = "building_trading_post"
    with Built(ALTA_BUILD_PIECES="60") as g:
        on_land(g)
        b = g.server.trade.placing.building
        cost = {k if isinstance(k, str) else k[0]: n for k, n in b.cost(post, True)}
        g.give(**cost, processing_station_campfire=1)
        g.tap(U)
        g.click("Houses and workshops", W.LEFT_CLICK)
        g.click("Trading Post")
        assert g.menu.shown is not None and len(g.menu.shown.numbers) == 5
        g.look(1200, 0)
        g.tap(F)
        house = next(n for n, k in g.up.items() if k == post)
        assert b.drawn[house][0] == 15 and g.bag() == {"processing_station_campfire": 1}, (b.drawn, g.bag(), g.menu.why)
        # another one: only one of each kind, and the refusal takes nothing
        g.give(**cost)
        g.menu.choose(M.Item(post, b.cost(post, True), house=True))
        g.play(seconds=0.5)
        g.look(-1200, 0)
        g.tap(F)
        assert "no place for another" in g.menu.why and g.bag() == {**cost, "processing_station_campfire": 1}, g.menu.why
        g.menu.stop()
        # a right click in the backpack
        slot, (entity, key, _) = next((s, v) for s, v in g.server.world.bag.slots.items() if v[1] == "processing_station_campfire")
        assert g.server.trade.placing.from_bag(key, entity, slot) is False
        g.play(seconds=0.5)
        assert g.menu.shown is not None and g.bag()["processing_station_campfire"] == 1
        g.look(-200, 0)
        g.tap(F)
        assert "processing_station_campfire" not in g.bag() and "processing_station_campfire" in g.up.values(), g.menu.why
        # down again from the list
        g.play(seconds=0.5)
        g.tap(U)
        g.click("Take something down", W.LEFT_CLICK)
        g.click("Campfire")
        back = g.server.trade.placing.gives_back("processing_station_campfire")            # its materials (placing.py's rule)
        assert back and "processing_station_campfire" not in g.up.values()
        assert g.bag() == {k: cost.get(k, 0) + back.get(k, 0) for k in {**cost, **back}}, (g.bag(), back)
        try:
            g.menu.take(next(n for n, k in g.up.items() if k == B.RANCH), B.RANCH)
            raise AssertionError("not refused")
        except Refused as ex:
            assert "buildings" in str(ex)
        g.ok()
    print("a house by the menu, one of a kind, a campfire out of the backpack and back: OK")


def test_saved_and_back():
    with Built() as g:
        s = g.server
        on_land(g)
        g.give(timber_base=100, lumber_base=100, stone=100, iron_bar=10)
        put(g, "kit_piece_foundation_4m", 500, 0)
        put(g, "kit_piece_wall4m_door", 300, 0)
        door, nd = put(g, "kit_piece_door", 300, 0)
        g.menu.stop()
        g.menu.swing(nd)
        shut = BP.yaw_of(door)
        saver = LocalWorld({})
        saver.restore(s.trade, None)
        rows = saver.snapshot()["camp"]
        rows = json.loads(json.dumps(rows))
        assert next(r for r in rows if r["key"] == "kit_piece_door")["yaw"] == shut
        want = sorted((r["key"], tuple(r["place"])) for r in rows)
        for n in list(g.up):
            s.world.remove_thing(n)
        g.up.clear()
        back = LocalWorld({"camp": rows})
        back.restore(s.trade, None)
        assert sorted((k, tuple(s.world.things[n].place)) for n, k in g.up.items()) == want
        g.play(seconds=1.2)
        put(g, "kit_piece_foundation_4m", 900, 0)                    # and one goes on building on the same grid
        g.ok()
    print("what was built comes back at its height, the door shut, and fits on: OK")


def test_every_piece_of_a_house_with_the_two_switches():
    """ALTA_BUILD_MESHES and ALTA_BUILD_FLIP: the forms can be written, and the numbers go when the house goes. NOT SEEN in the game."""
    from ds.world import producer
    with Built(ALTA_BUILD_PIECES="200", ALTA_BUILD_MESHES="1", ALTA_BUILD_FLIP="1") as g:
        on_land(g)
        b = g.server.trade.placing.building
        for key in ("building_house_cabin", "building_house_brick_house_01", "building_mine_entrance_tier3"):
            g.server.trade.placing.put_up(key, ahead=2000.0, paid=True)
            number = next(n for n, k in g.up.items() if k == key)
            drawn, blind, left = b.drawn[number]
            assert drawn > 40 and (blind == 0 or key == "building_mine_entrance_tier3"), (key, b.drawn[number])      # the rest: no room
            print("   ", key, b.drawn[number])
            g.play(seconds=1.5)
            g.ok()
            named = [n for n in producer.ANNOUNCED if B.MESH_FIRST <= n <= B.MESH_LAST]
            assert named or key == "building_mine_entrance_tier3"
            g.server.trade.placing.take(number)
            g.play(seconds=0.5)
            assert not [n for n in producer.ANNOUNCED if B.MESH_FIRST <= n <= B.MESH_LAST]
            g.say("/clearinventory", 1.0)                             # its materials take room in the messages, too
        g.ok()
    print("with the two switches every piece of a house is written: OK")


def test_only_the_meshes_that_are_drawn_are_announced():
    """ALTA_BUILD_MESHES with the 24 pieces of the start file: a number that nothing shows is not told, and those that are told
    have their room; full means left out. Without the two switches no number, no mirrored piece and no roll."""
    from ds.world import producer
    from ds.world.producer import BitWriter
    house = "building_house_spanish_house_01"                        # 26 of its meshes have no number
    ours = lambda: {n for n in producer.ANNOUNCED if B.MESH_FIRST <= n <= B.MESH_LAST}
    with Built(ALTA_BUILD_MESHES="1", ALTA_BUILD_FLIP="1") as g:
        on_land(g)
        b, shown = g.server.trade.placing.building, {}
        plain = b._stand

        def stand(mesh, *a, **k):
            part = plain(mesh, *a, **k)
            if part is not None:
                shown[part] = mesh
            return part
        b._stand = stand
        g.server.trade.placing.put_up(house, ahead=2000.0, paid=True)
        used = {m for m in shown.values() if m >= B.MESH_FIRST}
        assert used and ours() == used, (used, ours())
        assert len(used) < 26, "the others belong to pieces that are left out"
        w = BitWriter()
        producer.write_announced(w, {n: producer.ANNOUNCED[n] for n in used})
        assert w.num_bits <= len(used) * B.NUMBER_BITS + 1, w.num_bits
        world = g.server.world
        for n, mesh in shown.items():
            thing = world.things[n]
            assert thing.bits >= world.THING_BITS + (B.NUMBER_BITS if mesh in used else 0)
        g.play(seconds=1.0)
        g.ok()
        number = next(n for n, k in g.up.items() if k == house)
        g.server.trade.placing.take(number)
        assert not ours()
        # no room: nothing is announced that does not stand
        room, world.room_bits = world.room_bits, world.used_bits() + world.THING_BITS + 40
        shown.clear()
        g.server.trade.placing.put_up(house, ahead=2000.0, paid=True)
        assert not shown and not ours(), (shown, ours())
        world.room_bits = room
        g.ok()
    with Built() as g:
        on_land(g)
        for key in (house, "building_workshop"):
            g.server.trade.placing.put_up(key, ahead=2000.0, paid=True)
            number = next(n for n, k in g.up.items() if k == key)
            parts = [g.server.world.things[n].entity for n in g.server.trade.placing.building.parts[number]]
            assert not ours() and all(not e.rotation or (e.rotation[0], e.rotation[2]) == (0.0, 0.0) for e in parts)
            g.server.trade.placing.take(number)
        g.ok()
    print("only what is drawn is announced, and it has its room: OK")


def test_walking_away_and_the_click_that_chose():
    with Built() as g:
        g.give(**TENT_TAKES)
        g.tap(U)
        g.click("Tent")
        g.click("Show it")
        x, y, z = g.server.world.player.position
        g.menu._since = g.server.world.clock
        g.play(RIGHT, seconds=0.13)
        assert g.menu.shown is not None, "the click on the row does not stop it"
        g.play(seconds=0.5)
        g.tap(U)
        assert g.window.open and g.menu.shown is None
        g.server.world.player.position = (x + 2000, y, z)
        g.play(seconds=2.5)
        if g.server.world.player.position[0] > x + 1000:
            assert not g.window.open and not g.window._watching, "who walks away has it closed"
        g.menu.feed(g.server, (), 0.0, 0.0, False, False)
        g.menu.watched = g.window
        g.menu._who = object()                                       # another join of a kept world
        g.menu.feed(g.server, (), 0.0, 0.0, False, False)
        assert g.menu.watched is None and not g.window._watching
        g.ok()
    print("walking away closes the list, a new join starts afresh: OK")


def test_no_posts_at_the_corners_of_a_claim_that_is_shown():
    from ds.world import building as B
    for key in (B.RANCH, *B.data()["claims_land"]):
        with Built() as g:
            g.menu.choose(M.Item(key))
            g.play(seconds=0.5)
            assert g.menu.shown is not None and g.menu.shown.spot is not None and not g.menu.shown.spot.marks
            assert len(g.menu.shown.numbers) == 1, (key, "the thing itself, nothing at its corners")
            g.menu.stop()
            g.ok()
    print("a ranch or a tent is shown without posts: OK")


def test_a_new_join_ends_what_was_shown():
    with Built() as g:
        on_land(g)
        g.give(timber_base=20)
        begin(g, "kit_piece_wall4m")
        for n in list(g.menu.shown.numbers):
            assert g.server.world.things[n].join is True
            g.server.world.remove_thing(n)
        g.tap()
        assert g.menu.shown is None and not g.server.trade.placing.building.ghosts
        g.ok()
    print("a new join: nothing is left hanging: OK")


def test_a_look_is_cheap():
    """The place is worked out 30 times a second beside everything else."""
    import time
    with Built() as g:
        on_land(g)
        g.server.trade.placing.put_up("building_house_brick_house_01", ahead=2000.0, paid=True)
        g.give(timber_base=100)
        begin(g, "kit_piece_wall4m")
        t = time.perf_counter()
        for i in range(30):
            g.look(400, 10 * i)
        took = (time.perf_counter() - t) / 30
        assert took < 0.02, took
    print(f"a look costs {took * 1000:.1f} ms beside a house of 114 pieces: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
