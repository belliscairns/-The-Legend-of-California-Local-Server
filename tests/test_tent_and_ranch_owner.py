"""What the owner met on 26 December 2026 (run 232043): a tent one walks through and a work bench that would not stand (note 49), U that opened
the build menu's empty list in place of the ranch window (note 57). The whole server, a stand-in game, and every switch of run_server.bat.
Offline: no port, no game, no save. Standalone: `python tests/test_tent_and_ranch_owner.py [part of a name ...]`"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds import switches  # noqa: E402
from ds.world import build_place as BP, build_solid as S, build_menu as M, building as B, designs, ghost, inventory, loot, placing, producer  # noqa: E402
from ds.world import ranch_more, ranch_panel as R, red_texts, station_work, tent as T  # noqa: E402
from ds.world.local_world import LocalWorld  # noqa: E402
from ds.world.trade import Refused, have  # noqa: E402
from tests.support import env, run  # noqa: E402
from tests.test_build_menu import Built, TENT_TAKES  # noqa: E402
from tests.test_new_start_file import FILES, LEAVE_OUT, sets  # noqa: E402
from tests.test_ranch_panel import F, Ranch, U, words  # noqa: E402
from tests.test_tent import Heard  # noqa: E402

BIT, TENT, BENCH, SMALL = 1 << 47, "building_tent", "workbench", "workbench_cabin"


def owners() -> dict:
    out = {}
    for name in FILES:
        out.update(sets(name))
    return {k: v for k, v in out.items() if k not in LEAVE_OUT}


class Owner(Ranch):
    """The switches the owner plays with, on level land far from the shop."""
    def __init__(self, **more):
        super().__init__(**{**owners(), "ALTA_SPAWNS": "stable_vendor+@3000,0,0,180", "ALTA_START_KIT": "test", **more})

    def __enter__(self):
        super().__enter__()
        free = lambda x, y: not any(ranch_more.now().forbidden(TENT, (x + dx, y)) for dx in range(-3000, 3001, 500))  # noqa: E731
        x, y, z = self.home                              # ALTA_RANCH_MORE=where: no road, no place of the map near him
        self.home = next((x - 5000.0 * i, y + 5000.0 * j, z) for i in range(12) for j in range(-6, 7) if free(x - 5000.0 * i, y + 5000.0 * j))
        self.go(0, 0)
        self.say("/clearinventory", 5.0)
        assert TENT in inventory.ITEMS and self.server.world.producer.share, "as he plays: the tent is an item, the things take turns"
        return self

    def tent(self) -> int:
        return next(n for n, k in self.placing.up.items() if k == TENT)

    def refused(self, key, x=300.0, y=0.0) -> str:
        """He stands where he is and would put it there. -> what the red line says."""
        px, py, pz = self.server.world.player.position
        try:
            self.placing.put_up(key, pose=placing.Pose((px + x, py + y, self.level), 0.0))
        except Refused as ex:
            self.last = str(ex)
            return red_texts.words_for(str(ex)) or red_texts.sentence(str(ex))
        raise AssertionError(f"{key} stands")

    def fill(self) -> None:
        """Things of the world, until no more goes in: the world as it was at the tent."""
        w, n = self.server.world, 0
        w.room_bits = min(w.room_bits, 61_542)           # as in run 232043: what the player carried and had open left no more
        for _ in range(20):                              # the animals make room, and then there is some again
            try:
                while True:
                    far, way = 1500.0 + 20.0 * n, 0.35 * n
                    w.add_thing(loot._spawn(loot.BAG_CARRIER, loot.placed(1235),
                                            (self.home[0] + far * math.cos(way), self.home[1] + far * math.sin(way), self.level), 0.0))
                    n += 1
            except ValueError as ex:
                assert "no room" in str(ex), ex
            self.play(seconds=0.5)
            if w.used_bits(wild=False) + R.ROOM > w.room_bits:
                break
        assert w.used_bits(wild=False) + R.ROOM > w.room_bits and n > 20, "as full as it was then"


class Tents:
    """The branch bits of script 36 of every tent that comes into the world while it is open, the shown ones too, oldest first."""
    def __enter__(self):
        self.bits, self.real = [], loot._spawn
        mesh = repr(loot.placed(B.data()["placed"][TENT]["mesh"])[2][loot.PLACED_MESH].values)

        def spy(recipe, part, place, yaw):
            if part[0] == loot.PLACEABLE and repr(getattr(part[2].get(loot.PLACED_MESH), "values", None)) == mesh:
                self.bits.append(bool(part[1] & BIT))
            return self.real(recipe, part, place, yaw)
        loot._spawn = spy
        return self

    def __exit__(self, *_):
        loot._spawn = self.real


# --- the tent stops the body ------------------------------------------------------------------------------------------
def test_the_tent_has_collision():
    """Bit 47 of script 36, only with ALTA_TENT_SOLID, also without ALTA_BUILD_SOLID; the ghost never has it."""
    assert dict((row[0], row[1]) for row in switches.SWITCHES)[S.TENT_SWITCH] == "off"
    for more, solid in (({}, False), ({"ALTA_BUILD_SOLID": "1"}, False), ({"ALTA_TENT_SOLID": "1"}, True), ({"ALTA_BUILD_SOLID": "1", "ALTA_TENT_SOLID": "1"}, True)):
        with env(**more):
            row = S.mark(B.data()["placed"][TENT], TENT)
            part, plain = placing.picture(row), loot.placed(row["mesh"])
            assert part[0] == plain[0] and part[1] == plain[1] | (BIT if solid else 0) and set(part[2]) == set(plain[2]), more
            assert not S.shown(part)[1] & BIT, "the ghost"
            rug = S.mark({"base": "item", "mesh": 1235}, "furniture_rug_bear")
            box = S.mark({"base": "item", "mesh": 1235}, "processing_station_campfire")
            assert not placing.picture(rug)[1] & BIT and bool(placing.picture(box)[1] & BIT) == ("ALTA_BUILD_SOLID" in more), "nothing else changed"
    print("the tent's bit, alone and with the others, never on its ghost: OK")


def test_the_tent_on_the_real_way():
    """/give, U, Tent, F, as he did it: what stands has the bit, what was shown had not; a tent out of the saved game has it, too."""
    with Owner(ALTA_TENT_SOLID="1") as g, Tents() as tents:
        g.give(TENT)
        g.key(U)
        assert words(g.body()[1105][1]["var_values"][7]) == R.T_UNPACK and 6 not in g.body()[1105][1]["var_values"], "the tent is in the backpack"
        assert g.press("PackUpClicked") and g.menu.shown is not None
        assert True not in tents.bits, "what is only shown"
        g.look(700), g.key(F)
        assert g.tent() and tents.bits[-1] and tents.bits.count(True) == 1 and have(g.server.trade.bag, TENT) == 0
        g.placing.take(g.tent())
        LocalWorld({"camp": [{"key": TENT, "place": [g.home[0] + 700.0, g.home[1], g.level], "yaw": 90.0}]}).restore(g.server.trade, None)
        assert g.tent() and tents.bits[-1] and tents.bits.count(True) == 2, "the owner's tent stands in his save"
        g.fine()
    with Owner(ALTA_TENT_SOLID="0") as g, Tents() as tents:
        g.put(TENT, 700, 0)
        assert g.tent() and tents.bits == [False], "off: as before"
    print("the tent out of the backpack is solid, its ghost is not: OK")


def test_nobody_stands_in_the_canvas():
    """The game keeps the body out of a solid thing, so it does not come up round one who would be in a side of it; in its middle one may be.
    MEASURED: the spots are held against the cut triangles of the tent's collision shape; the front canvas lies at y 150 to 170, not at 95 to 130."""
    for yaw in (0.0, 90.0, 215.0):
        def there(u, v, at=(1000.0, 2000.0, 50.0)):
            dx, dy = BP.turned(u, v, yaw)
            return S.in_canvas(at, yaw, at[0] + dx, at[1] + dy, 50.0)
        assert there(230, 0) and there(-230, 0) and there(0, -190), "the sides, the back"
        assert there(-230, 180) and there(150, 180) and there(-150, 180) and there(230, 200), "10 to 23 from the canvas beside the opening"
        assert not any(there(x, y) for x in range(-80, 81, 10) for y in range(-120, 301, 10)), "from the middle out through the opening: 160 wide"
        assert not there(150, 80) and not there(330, 0) and not there(0, -300), "inside beside the opening there is room, and outside"
    with Built(ALTA_TENT_SOLID="1") as g:                # without ALTA_BUILD_SOLID
        p = g.server.trade.placing
        x, y, _ = g.server.world.player.position
        z = p.land.z
        g.server.world.player.position = (x, y, z)
        try:
            p.put_up(TENT, pose=placing.Pose((x + 230, y, z), 0.0))
            raise AssertionError("round him")
        except Refused as ex:
            assert "in its way" in str(ex) and not p.up
        assert "is up" in p.put_up(TENT, pose=placing.Pose((x, y, z), 0.0)), "he is in its middle"
        g.ok()
    print("nobody is put into the canvas: OK")


# --- what the work bench needs ----------------------------------------------------------------------------------------
def test_the_work_bench_says_what_it_needs():
    """READ: the Workbench needs the ranch and a building, the Makeshift Workbench a tent. He read "It has to stand on your land claim" on
    his own land claim, and before that "put up a tent first" for a thing that no tent takes."""
    with Owner() as g:
        first = g.refused(BENCH)
        assert "ranch" in first and "Makeshift Workbench" in first and "put up a tent first" not in g.last, (first, g.last)
        assert "land claim" in g.refused(SMALL) and "put up a tent first" in g.last
        g.put(TENT, 700, 0)
        g.go(200, 0)
        said = g.refused(BENCH)
        assert said == "Needs a ranch. At a tent use the Makeshift Workbench" and "land claim" not in said, said
        assert "needs a ranch" in g.last and g.last.endswith("At a tent there is the Makeshift Workbench"), g.last
        assert g.refused("drafting_table") == "This cannot be placed on this claim: it needs a ranch"
        assert g.refused(SMALL, x=-600.0) == "This cannot be placed outside of your claim"
        g.go(-3000, 0)
        assert "go there" in g.refused(SMALL) and "go to your tent" in g.last, "he has a tent: no second one"
        g.go(200, 0)
        x, y, _ = g.server.world.player.position
        assert "is up" in g.placing.put_up(SMALL, pose=placing.Pose((x, y + 400.0, g.level), 0.0)), "and this one does stand there"
        assert g.refused(SMALL, y=-400.0) == "Your land claim has no place for one more"
    for line, *_ in red_texts._ROWS:
        assert len(line) <= red_texts.LONGEST, line
    print("each refusal says its own reason, and the bench for a tent stands at it: OK")


def test_who_has_a_tent_is_not_told_to_put_one_up():
    """Off his claim the list, the ghost, the designs and the chat all said "put up a tent first", and only one tent may stand."""
    go, first = "You must be on your land claim to place this: go there", "You must be on a land claim: put up a tent first"

    def free(key):                                       # a piece of furniture without a pattern to read first
        try:
            station_work.ask_blueprint(key)
        except Refused:
            return False
        return key in inventory.ITEMS and key.startswith("furniture_")
    for tent, line in ((False, first), (True, go)):
        with Owner() as g, Heard() as h:
            if tent:
                g.put(TENT, 700, 0)
                g.go(-3000, 0)
            # furniture out of the list, F, as the reviewer did it
            chair = next(r["item"] for r in B.data()["furnish"].values() if free(r["item"]))
            g.menu._begin(M.Item(chair, [], made=1), None)
            assert g.menu.shown is not None, (g.menu.why, h.red)
            g.play(seconds=1.0)                          # the click on the row is no click for the thing
            h.red.clear()
            g.look(400), g.key(F)
            assert "furnishing is done on your land claim" in g.menu.why and {text for text, _ in h.red} == {line}, (g.menu.why, h.red)
            assert ("put up a tent" in g.menu.why) != tent and ghost.refusal(g.menu.shown) == g.menu.why, "the ghost's reason, too"
            g.menu.stop()
            # a design, and the two chat lines
            kit = "kit_piece_wall4m"
            design = {"name": "one", "pieces": [{"key": kit, "at": (0.0, 0.0, 0.0), "yaw": 0.0}]}
            x, y, z = g.server.world.player.position
            tool = designs.Designs(g.server)
            for ask in (lambda: tool.ask(design, placing.Pose((x + 400.0, y, z), 0.0)),
                        lambda: g.placing.put_up(kit, pose=placing.Pose((x + 400.0, y, z), 0.0)),
                        lambda: g.b.furnish(chair)):
                try:
                    ask()
                    raise AssertionError("it stands")
                except Refused as ex:
                    assert red_texts.words_for(str(ex)) == line, ex
            g.fine()
    assert red_texts.words_for("it has to stand on your land claim") == "You must be on your land claim to place this", "a sentence that says no more"
    print("who has a tent is sent to it, who has none puts one up: OK")


# --- Move Tent ----------------------------------------------------------------------------------------------------------
def test_move_tent_where_the_tent_is_an_item():
    """In run 232043 F took the tent down, the backpack had no room for it in the messages, and no tent stood any more."""
    with Owner(ALTA_TENT_SOLID="1") as g, Heard() as h, Tents() as tents:
        first = g.put(TENT, 700, 0)
        g.fill()
        for n in [n for n, t in g.server.world.things.items() if math.dist(t.place[:2], g.home[:2]) > 3000.0 and t.kind != "animal"][:3]:
            g.server.world.remove_thing(n)               # one place for what is shown, as there was; none for an item of the backpack
        old = tuple(g.server.world.things[first].place)
        g.key(U)
        assert g.server.panels.open == "ranch" and words(g.body()[1105][1]["var_values"][7]) == R.T_MOVE
        assert g.press("PackUpClicked") and g.menu.shown is not None, (g.menu.why, h.red)
        # where he stands in its canvas it is not put up, and the old one has not moved
        x, y, z = g.server.world.player.position
        try:
            g.menu.shown.do(placing.Pose((x, y + 190.0, z), 0.0))
            raise AssertionError("round him")
        except Refused as ex:
            assert "in its way" in str(ex) and g.tent() == first and T.now().folded == 0
        g.look(-900), g.key(F)
        now = [n for n, k in g.placing.up.items() if k == TENT and n in g.server.world.things]
        assert len(now) == 1 and g.server.world.things[now[0]].place[0] < old[0] - 1000, (now, h.red)
        assert T.now().folded == 0 and have(g.server.trade.bag, TENT) == 0 and tents.bits[-1], "one tent, nowhere a second"
        assert not any("folded tent" in text for text, _ in h.red[-1:]), h.red
        g.fine()
    print("Move Tent with the tent as an item, in a full world: OK")


def test_move_tent_takes_the_camp_along_as_the_owner_plays():
    """28 December 2026, note 74: his workbench, bedroll, box and furnace stayed 300 m behind the tent. The tests of
    tests/test_ranch_panel.py, played with every switch of his start file (the tent is an item, the things are solid)."""
    from tests import test_ranch_panel as P
    P.test_move_tent_takes_the_camp_along(Owner)
    P.test_move_tent_leaves_what_cannot_be_taken_down(Owner)
    P.test_move_tent_loses_nothing_that_can_stand_nowhere(Owner)


# --- U in a full world --------------------------------------------------------------------------------------------------
def test_u_opens_the_ranch_window_in_a_full_world():
    """The window is the player's own data: it goes out in the next messages, whole, and what stands in the world stays."""
    with Owner() as g:
        s, w = g.server, g.server.world
        g.fill()
        there = {n for n, t in w.things.items() if t.kind != "animal"}
        sent, kind = [], producer.WorldStateProducer
        fit = kind._fit

        def spy(self, entities, frame, room):
            out = fit(self, entities, frame, room)
            if room is not None:
                sent.append((s.body_entity_id in [e.entity_id for e in self.sent.data], room, sum(b.num_bits for b in out[1].values()), g.server.panels.open))
            return out
        kind._fit = spy
        try:
            g.key(U)
        finally:
            kind._fit = fit
        assert s.panels.open == "ranch" and not g.listed(), "it was the build menu's list"
        body = g.body()
        assert body[R.ROOT][1]["branch_value"] & R.CALL and R.UI in body
        told = [row for row in sent if row[0] and row[3] == "ranch"]
        assert told and all(row[2] <= row[1] for row in sent), sent[:5]
        assert not there - set(w.things), "nothing went away for it"
        g.key(U)
        g.play(seconds=1.5)
        assert s.panels.open is None and R._now.booked == 0
        # its Build Mode, and the list alone: with rows
        g.key(U)
        assert g.press("BuildModeClicked") and g.listed() and len(g.window.rows) >= 3, len(g.window.rows)
        g.fine()
    print("U in a full world: the ranch window, whole, and Build Mode with its rows: OK")


def test_a_ghost_without_room_says_so():
    """What is shown is a thing of the world and may find no place in a full one: "It cannot stand there" was the wrong reason."""
    said = []
    with Built() as g:
        g.give(**TENT_TAKES)
        w = g.server.world

        def full(*_, **__):
            raise ValueError("there is no room for another thing beside the 58 in the world")
        w.add_thing, g.menu._hint = full, said.append
        g.menu._begin(M.Item(TENT), None)
        assert g.menu.shown is None and said[-1] == M.NO_ROOM, said
    print("no room for what is shown: OK")


def test_an_empty_list_is_never_opened():
    """Where the things take no turns a full world does leave no room: then it is said, and no window without a row comes up."""
    with Ranch() as g, Heard() as h:
        s = g.server
        room, s.world.room_bits = s.world.room_bits, s.world.used_bits(wild=False) + 1000
        g.key(U)
        assert s.panels.open is None and not g.listed() and h.shown(M.NO_ROOM), (s.panels.open, h.red)
        s.world.room_bits = room
        g.key(U)
        assert s.panels.open == "ranch"
        g.fine()
    print("no room for a row: said, not shown: OK")


if __name__ == "__main__":
    run(globals())
