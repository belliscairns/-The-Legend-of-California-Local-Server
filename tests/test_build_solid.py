"""What the player builds is solid, and a wall stops shots (ds/world/build_solid.py, ALTA_BUILD_SOLID).
Run: PYTHONPATH=. python tests/test_build_solid.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import build_place as BP, build_solid as S, building as B, doors, loot, placing  # noqa: E402
from ds.world.trade import Refused  # noqa: E402
from tests.support import env, run  # noqa: E402
from tests.test_build_menu import Built, begin, on_land, put  # noqa: E402

BIT = 1 << 47


def level(g):
    s = g.server
    s.world.player.position = (*s.world.player.position[:2], s.trade.placing.land.z)


def test_the_form_is_the_seen_doors_form():
    """Run 073115 SAW the door's bit stop the body: the bits sent for a placed thing are the very same."""
    row = {"base": "item", "mesh": 1235}
    with env(ALTA_BUILD_SOLID="things"):
        mine = placing.picture(row)
    with env(ALTA_PLACE_SOLID="1"):
        old = placing.picture(row)
    script, bits, values = loot.placed(1235)
    assert BIT == doors.HAS_COLLISION == placing.SOLID
    assert mine[0] == old[0] == script and mine[1] == old[1] == bits | BIT and set(mine[2]) == set(values)
    said = [str(vars(p[2][loot.PLACED_MESH])) if hasattr(p[2][loot.PLACED_MESH], "__dict__") else repr(p[2][loot.PLACED_MESH]) for p in (mine, old)]
    assert said[0] == said[1]


def watch(world):
    """The branch bits of script 36 of everything that is put into the world."""
    seen, spawn = [], loot._spawn

    def spy(recipe, part, place, yaw):
        seen.append(part[1])
        return spawn(recipe, part, place, yaw)
    loot._spawn = spy
    return seen, lambda: setattr(loot, "_spawn", spawn)


def test_off_and_on():
    for words, things, pieces in (("", False, False), ("0", False, False), ("things", True, False), ("pieces", False, True), ("1", True, True)):
        with Built(**({"ALTA_BUILD_SOLID": words} if words else {})) as g:
            level(g)
            seen, back = watch(g.server.world)
            try:
                p = g.server.trade.placing
                p.put_up("building_tent")
                p.building.tidy()
                assert seen[0] & BIT == 0, "the tent has a switch of its own: tests/test_tent_and_ranch_owner.py"
                g.server.world.player.position = (g.server.world.player.position[0] + 20000, *g.server.world.player.position[1:])
                p.put_up(B.RANCH)
                p.building.tidy()
                del seen[:]
                p.put_up("processing_station_campfire", ahead=600.0)
                assert bool(seen[-1] & BIT) == things, words
                p.building.tidy()
                del seen[:]
                p.put_up("building_trading_post", ahead=2000.0, paid=True)
                assert len(seen) > 10 and {bool(b & BIT) for b in seen} == {pieces}, (words, seen)
                del seen[:]
                g.give(timber_base=50)
                del seen[:]
                begin(g, "kit_piece_wall4m")
                assert seen and not any(b & BIT for b in seen), "what is only shown is not solid"
                g.menu.stop()
                g.ok()
            finally:
                back()


def test_nobody_is_walled_in():
    with Built(ALTA_BUILD_SOLID="1") as g:
        level(g)
        on_land(g)
        g.give(timber_base=100, stone=100)
        x, y, z = g.server.world.player.position
        p = g.server.trade.placing
        wall = "kit_piece_wall4m"
        for pose in (placing.Pose((x + 10, y + 200, z), 0.0),):
            try:
                p.put_up(wall, pose=pose)
                raise AssertionError("not refused")
            except Refused as ex:
                assert "in its way" in str(ex)
        assert list(p.up.values()) == [B.RANCH]
        p.put_up("kit_piece_wall4m_door", pose=placing.Pose((x + 10, y + 200, z), 0.0))         # he stands in its doorway
        try:
            p.put_up("kit_piece_foundation_4m", pose=placing.Pose((x - 200, y + 200, z + 100), 0.0))
            raise AssertionError("not refused")
        except Refused as ex:
            assert "in its way" in str(ex)
        p.put_up("kit_piece_foundation_4m", pose=placing.Pose((x - 200, y + 200, z + 20), 0.0))
        g.ok()


class Mind:
    def __init__(self, at):
        self.at = at

    def eye(self):
        return self.at


def test_a_wall_stops_shots_and_looks():
    with Built(ALTA_BUILD_SOLID="1") as g:
        level(g)
        on_land(g)
        s = g.server
        assert s.combat is not None and s.built_walls is not None
        g.give(timber_base=100, stone=100)
        put(g, "kit_piece_foundation_4m", 500, 0)
        wall, n = put(g, "kit_piece_wall4m_window", 300, 0)
        g.menu.stop()
        w = BP.Piece("kit_piece_wall4m_window", wall.place, BP.yaw_of(wall))
        W = s.built_walls

        def through(v, up):
            (ax, ay), (bx, by) = (BP.turned(u, v, w.yaw) for u in (-300.0, 300.0))
            return (w.at[0] + ax, w.at[1] + ay, w.at[2] + up), (w.at[0] + bx, w.at[1] + by, w.at[2] + up)
        assert W.met(*through(-50.0, 150.0))[1].key == w.key and W.met(*through(-200.0, 50.0)) is not None
        assert W.met(*through(-200.0, 150.0)) is None, "through the window"
        assert W.met(*through(-200.0, 450.0)) is None and W.met(*through(60.0, 150.0)) is None, "over it, beside it"
        a, b = through(-50.0, 150.0)
        assert W.met((*a[:2], w.at[2] + 300), (*a[:2], w.at[2] - 100)) is not None or W.met((*b[:2], w.at[2] + 300), (*b[:2], w.at[2] - 100)) is not None, "a floor"

        class Shot:
            speed = 20000.0

        class Hit:
            after = 600.0 / 20000.0
        way = tuple((q - p) / 600.0 for p, q in zip(a, b))
        go = lambda *_: (Hit, None)  # noqa: E731
        assert W.trace(go, a, way, Shot, []) == (None, None) and W.stopped == 1
        c, d = through(-200.0, 150.0)
        assert W.trace(go, c, way, Shot, []) == (Hit, None)
        assert not W.sees(lambda *_: True, Mind(a), (*b[:2], b[2] - S.HEAD)) and W.sees(lambda *_: True, Mind(c), (*d[:2], d[2] - S.HEAD))
        # it hangs in the real lists, and a wall that is taken down stops nothing
        from ds.world import hooks
        assert hooks.on(s.combat, "trace").has("walls") and hooks.on(s.combat.bandits, "sees").has("walls")
        g.menu.take(n, w.key)
        assert W.met(a, b) is None
        g.ok()
    with Built() as g:
        assert g.server.built_walls is None


def solid(thing) -> bool:
    """The collision bit of script 36 as this thing's script data says it now."""
    return bool(next(i for i in thing.entity.ds_instances if i["script"] == loot.PLACEABLE)["state"]["branch_value"] & BIT)


def test_a_sled_that_stands_is_solid_and_one_that_moves_is_not():
    """The owner's note 79, "log sled no hitbox": the sleds were never solid. READ: neither recipe has DisableCollision. With
    ALTA_SLED_SOLID a sled has the bit while it stands and loses it while it is pulled by hand or hitched to a horse."""
    from ds.world import big_sled
    from tests.test_big_sled import horse
    from tests.test_company_ranch import Land
    F = 25
    with Land(ALTA_BIG_SLED="1", ALTA_BUILD_SOLID="1", ALTA_SLED_SOLID="1") as g:
        s, t, things = g.server, g.server.timber, g.server.world.things
        small, big = g.put("log_sled"), g.put(big_sled.KEY, 2000.0)
        assert solid(things[small]) and solid(things[big]), "put up, it stands: solid"
        sent, lost = [], things[small].entity.ds_lost
        things[small].entity.ds_lost = lambda alone=False: (sent.append(alone), lost(alone))[1]
        g.play(seconds=0.6)
        assert not sent, "nothing goes out again while nothing changes"
        # by hand: F pulls it, and it is solid no more; the whole of its script data goes once more
        g.before(small, 200.0), g.tap(F)
        assert t.tow == small
        g.play(seconds=0.4)
        assert not solid(things[small]) and solid(things[big]) and sent == [True], sent
        x, y, z = things[small].place
        for far in range(300, 1500, 100):                # he walks on and it comes after him: never solid on the way
            s.world.player.position = (x - far, y, z)
            g.play(seconds=0.1)
            assert not solid(things[small])
        assert things[small].place[0] < x - 500, "it was pulled"
        # he walks back onto it and lets it go there: it waits until he has stepped off (OURS), then it stands and is solid
        s.world.player.position = tuple(things[small].place)
        g.tap(F)
        assert t.tow is None
        g.play(seconds=0.6)
        assert not solid(things[small]), "nothing solid comes up round the body"
        s.world.player.position = (things[small].place[0] - 400.0, y, z)
        g.play(seconds=0.6)
        assert solid(things[small]) and sent == [True, True], sent
        # behind a horse
        a = horse(g)
        x, y, z = things[big].place
        s.stable._put((x + 250.0, y + 250.0, z))
        g.before(big, 330.0), g.tap(F)
        assert t.hitched == (big, a.id)
        g.play(seconds=0.4)
        assert not solid(things[big]) and solid(things[small])
        g.before(big, 330.0), g.tap(F)
        assert t.hitched is None
        g.play(seconds=0.6)
        assert solid(things[big]), "unhitched: it stands"
        # what is only shown, and where he stands
        assert S.shown(placing.picture(s.trade.placing.row("log_sled")))[1] & BIT == 0
        assert placing.picture(s.trade.placing.row("log_sled"))[1] & BIT == 0, "it comes up without the bit: Sleds.step gives it"
        s.trade.placing.take(small)
        g.fine()
    with Land(ALTA_BIG_SLED="1", ALTA_BUILD_SOLID="1") as g:      # without its switch: as it was, whatever the other words say
        small, big = g.put("log_sled"), g.put(big_sled.KEY, 2000.0)
        g.play(seconds=0.6)
        assert S._sleds is None and not solid(g.server.world.things[small]) and not solid(g.server.world.things[big])
        assert not S.in_the_way(g.server.trade.placing.building, "log_sled", placing.Pose(tuple(g.server.world.player.position), 0.0))
        g.fine()
    print("ALTA_SLED_SOLID: a sled that stands is solid, one that is pulled or hitched is not; off: as it was: OK")


def test_no_sled_turns_solid_round_him():
    """FOUND by the review of swarm 18: a big sled put up 80 cm from him was solid at once, though it is drawn at twice the size. However
    a sled comes (put up, out of a save, in a kept world he joins again) it is not solid while he is on it, and is once he has stepped off."""
    from ds.world import big_sled
    from ds.world.local_world import LocalWorld
    from tests.test_company_ranch import Land
    with Land(ALTA_BIG_SLED="1", ALTA_BUILD_SOLID="1", ALTA_SLED_SOLID="1") as g:
        s, things, up = g.server, g.server.world.things, g.up
        x, y, z = s.world.player.position

        def comes(make, off, clear):
            """He stands `off` from its middle when it comes; `clear` from it he is off it."""
            s.world.player.position = (x, y, z)
            for n in [n for n, t in things.items() if n not in up and abs(t.place[0] - x) < 1000 and abs(t.place[1] - y) < 1000]:
                s.world.remove_thing(n)                  # what the world put there is not asked here
            there, bits = set(up), []
            spawn = loot._spawn
            loot._spawn = lambda recipe, part, *rest: (bits.append(part[1] & BIT), spawn(recipe, part, *rest))[1]
            try:
                make((x + off, y, z))
            finally:
                loot._spawn = spawn
            number, = (n for n in up if n not in there)
            assert bits == [0] and not solid(things[number]), "never in the message that brings it"
            g.play(seconds=1.0)
            s.world.player.position = (x, y, z)
            assert not solid(things[number]), f"{up[number]} is solid {off} from its middle"
            s.world.player.position = (x + off - clear - 10.0, y, z)
            g.play(seconds=0.4)
            assert solid(things[number]), "he stepped off: it stops the body"
            return number
        for key, clear in ((big_sled.KEY, 300.0), ("log_sled", 150.0)):
            for off in (80.0, 0.0, clear - 10.0):
                s.trade.placing.take(comes(lambda at: s.trade.placing.put_up(key, paid=True, pose=placing.Pose(at, 0.0)), off, clear))
        saved = LocalWorld({})
        saved.placing = s.trade.placing
        number = comes(lambda at: saved._place({"key": big_sled.KEY, "place": at, "yaw": 0.0}), 80.0, 300.0)
        # he walks up to it: it stays solid, nothing takes the bit away under his hands
        s.world.player.position = (things[number].place[0] - 120.0, y, z)
        g.play(seconds=0.6)
        assert solid(things[number])
        # he joins a kept world on it: the sled is still the solid one of before, and is not when the game is told of it
        S.joined(s)
        assert not solid(things[number])
        g.play(seconds=0.6)
        assert not solid(things[number])
        s.world.player.position = (things[number].place[0] - 400.0, y, z)
        g.play(seconds=0.6)
        assert solid(things[number])
        g.fine()
    print("ALTA_SLED_SOLID: no sled turns solid round him, however it comes up: OK")


if __name__ == "__main__":
    run(globals())
