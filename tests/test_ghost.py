"""The green or red of what is shown before it is put up (ds/world/ghost.py, ALTA_GHOST).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_ghost.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import build_menu as M, building as B, ghost as G, loot, placing, producer as P, spawns  # noqa: E402
from tests.test_build_menu import BP, F, RIGHT, Built, on_land  # noqa: E402

CHAIR, CHAIR_MESH = "furniture_rocking_chair", 8183


def begin(g, key=CHAIR, own=True):
    g.give(**{key: 1})
    g.menu.choose(M.Item(key, own=own))
    g.play(seconds=0.5)
    assert g.menu.shown is not None


def wait(g, x, y):
    """Looks there, 0.3 s after the rules were asked last (the stand-in game's own look points ahead, so it is set again)."""
    g.play(seconds=0.3)
    g.menu.shown.ghost.asked -= G.ASK_MOVED
    g.look(x, y)


def row_of(g, script):
    rows = g.server.world.things[g.menu.shown.numbers[0]].entity.ds_instances
    return next((r for r in rows if r["script"] == script), None)


def ok(g):
    assert not [x for x in g.faults.lines if "GHOST" in x], g.faults.lines
    g.ok()


def test_off_the_bytes_are_as_before():
    with Built() as g:
        on_land(g)
        begin(g)
        shown = g.menu.shown
        entity = g.server.world.things[shown.numbers[0]].entity
        plain = loot._spawn(loot.BAG_CARRIER, placing.picture(g.server.trade.placing.row(CHAIR)), shown.spot.at, shown.spot.yaw)
        form = entity.ds_form
        how = form["mode"], 0, form.get("guid_index"), form.get("guid_count")
        old = spawns.encode_ds_data(spawns.with_links(plain.ds["instances"], entity.entity_id), *how)
        assert spawns.encode_ds_data(entity.ds_instances, *how).to_bytes() == old.to_bytes()
        assert shown.ghost is None and G.PART_NUMBER not in P.ANNOUNCED
        ok(g)
    print("without the switch the picture is the old one, byte for byte: OK")


def coloured(test):
    """The rules and the colour are tested with the step `tint`, which no game may get (ghost.SAFE_TINT)."""
    def run():
        G.SAFE_TINT = True
        try:
            test()
        finally:
            G.SAFE_TINT = False
    return run


def test_tint_never_reaches_a_game():
    """Bits 1 and 2 of script 468 are further bits of its "Implement in": such a bit closed the game (runs 153701, 184850)."""
    with Built(ALTA_GHOST="tint", ALTA_LAND_CLAIM="1") as g:
        on_land(g)
        begin(g)
        assert g.menu.shown.ghost is None and row_of(g, loot.CHEST_LOOKS) is None and row_of(g, loot.PLACEABLE) is not None
        ok(g)
    print("tint is not sent, the plain picture stays: OK")


@coloured
def test_tint_green_red_and_the_chair():
    with Built(ALTA_GHOST="tint", ALTA_LAND_CLAIM="1") as g:
        on_land(g)
        assert not getattr(g.server.world, "ghost_room", 0)
        begin(g)
        wait(g, 0, 290)
        row = row_of(g, loot.CHEST_LOOKS)
        assert row["state"]["branch_value"] == 0b111 and row["state"]["var_values"][4].netid == G.GREEN, (G.refusal(g.menu.shown), row)
        assert row["state"]["var_values"][1].values[0].netid == CHAIR_MESH
        assert G.PART_NUMBER not in P.ANNOUNCED
        # something stands there: red, and F refuses for the same reason
        spot = g.menu.shown.spot.at
        stone = g.server.world.add_thing(spawns.Spawn("stone", spot)).number
        wait(g, 0, 290)
        assert row_of(g, loot.CHEST_LOOKS)["state"]["var_values"][4].netid == G.RED
        why = G.refusal(g.menu.shown)
        assert g.menu.confirm() == "" and g.menu.why == why, (g.menu.why, why)
        assert g.bag() == {CHAIR: 1}
        g.server.world.remove_thing(stone)
        wait(g, 0, 290)
        assert row_of(g, loot.CHEST_LOOKS)["state"]["var_values"][4].netid == G.GREEN
        ghost = g.menu.shown.numbers[0]
        g.look(0, 290)
        assert g.menu.confirm(), g.menu.why
        assert ghost not in g.server.world.things and CHAIR in g.up.values() and not g.bag()
        ok(g)
    print("tint: green, red, green, and the chair stands: OK")


def test_own_moves_with_the_look_and_the_number_goes():
    with Built(ALTA_GHOST="own", ALTA_LAND_CLAIM="1") as g:
        world = g.server.world
        on_land(g)
        assert G.PART_NUMBER not in P.ANNOUNCED, "nothing before a thing is chosen"
        begin(g)
        assert P.ANNOUNCED[G.PART_NUMBER] == P.ds_asset_id(G.PART) == 0xd3a851f7f394cf66
        wait(g, 0, 290)
        entity = world.things[g.menu.shown.numbers[0]].entity
        state = row_of(g, G.PART_NUMBER)["state"]
        values = state["var_values"]
        assert (state["branch_bits"], state["var_members"], state["branch_value"]) == (11, 10, 0b1001)
        assert values[1].xyz == g.menu.shown.spot.at and values[2].xyz == (0.0, g.menu.shown.spot.yaw, 0.0) and values[9] is False
        assert isinstance(values[3], P.NodeHandle) and (values[3].entity, values[3].node) == (entity.entity_id, 19)
        assert values[3].instance == row_of(g, G.PART_NUMBER)["id"]
        g.look(-150, 200)
        assert row_of(g, G.PART_NUMBER)["state"]["var_values"][1].xyz == g.menu.shown.spot.at != values[1].xyz
        assert entity.ds_data(world.producer.frame_index + 1) is not None, "it goes out again"
        g.play(seconds=0.3)
        assert entity.ds_data(world.producer.frame_index + 1) is None, "and once only, while nothing moves"
        form = entity.ds_form
        bits = spawns.encode_ds_data(entity.ds_instances, form["mode"], 0, form.get("guid_index"), form.get("guid_count")).num_bits
        print("    one move:", bits, "bits; the number:", G._number_bits(), "bits a message")
        entity.ds_lost(True)
        assert entity.ds_data(world.producer.frame_index + 1) is not None, "a lost message goes again"
        g.tap(RIGHT)
        assert g.menu.shown is None and G.PART_NUMBER in P.ANNOUNCED
        begin(g)
        g.play(seconds=6.0)
        assert G.PART_NUMBER in P.ANNOUNCED, "the second one still needs it"
        g.tap(RIGHT)
        g.play(seconds=6.0)
        assert G.PART_NUMBER not in P.ANNOUNCED and world.ghost_room == world.ghost_users == 0
        room = world.room_bits                               # (the server measures it anew with the body, so only side by side)
        G._announce(world)
        assert world.room_bits == room - G._number_bits()
        G._release(world)
        world.clock += G.KEEP                                # what was planned for then comes with the next step
        world.step(0.0)
        assert world.room_bits == room and G.PART_NUMBER not in P.ANNOUNCED
        ok(g)
    print("own: moves, goes again when lost, and the number is taken back: OK")


def test_no_room_a_strange_shape_and_a_taken_number_keep_the_old_picture():
    for case in ("room", "shape", "taken"):
        with Built(ALTA_GHOST="own", ALTA_LAND_CLAIM="1") as g:
            on_land(g)
            g.give(**{CHAIR: 1})
            world, shape, room = g.server.world, G.PART_SHAPE, g.server.world.room_bits
            try:
                if case == "shape":
                    G.PART_SHAPE = (12, 10)
                elif case == "taken":
                    P.ANNOUNCED[G.PART_NUMBER] = "something else"
                else:
                    world.room_bits = room = int((world.used_bits() + world.THING_BITS + 200) / (world.thing_room / world.room_bits))
                g.menu._begin(M.Item(CHAIR, own=True), None)
                shown = g.menu.shown
                assert shown is not None and shown.ghost is None and row_of(g, loot.PLACEABLE) is not None, case
                assert world.room_bits == room, (case, world.room_bits, room)
                assert (G.PART_NUMBER in P.ANNOUNCED) == (case == "taken")
                assert any("GHOST" in x for x in g.faults.lines), case
                g.tap(RIGHT)
                assert g.bag() == {CHAIR: 1}
            finally:
                G.PART_SHAPE = shape
                P.ANNOUNCED.pop(G.PART_NUMBER, None)
    print("no room, another shape, a taken number: the old picture: OK")


def test_a_house_keeps_its_picture_and_a_new_join_starts_clean():
    with Built(ALTA_GHOST="own") as g:
        on_land(g)
        world = g.server.world
        shown = BP.Preview(g.server.trade.placing.building, "building_house_cabin", lambda pose: "")
        assert G.bring(shown, g.server.trade.placing.row("building_house_cabin"), (0, 0, 0), 0.0) is None
        begin(g)
        for n in list(g.menu.shown.numbers):                 # the join ends, the world is kept (kept.py)
            world.remove_thing(n)
        g.tap()
        assert g.menu.shown is None and world.ghost_users == 0
        P.ANNOUNCED[G.PART_NUMBER] = P.ds_asset_id(G.PART)   # another world of the same server had no time to take it back
        world.ghost_room = 0
        G.fresh(world)
        assert G.PART_NUMBER not in P.ANNOUNCED
        ok(g)
    print("a house keeps its picture, a new join has nothing of the old one: OK")


def test_leaving_with_a_ghost_tells_the_next_game_nothing():
    from tests.test_mine import QUIET, switches
    from tests.test_world_start import Clock, One
    was, real, seen = dict(os.environ), P.write_announced, []
    try:
        for start in ("1", "0"):                         # the world is kept over the joins, or made anew
            env = {**switches(), **QUIET, "ALTA_GHOST": "own", "ALTA_SAVE_WORLD": "1", "ALTA_WORLD_START": start}
            with Clock() as clock:
                B._data = None
                v = One(f"ghost{start}", clock, **{k: x for k, x in env.items() if k != "ALTA_SAVE"}).join()

                def choose():
                    v.s.trade.giver.give(CHAIR, 1.0)
                    v.play(None, 1.0)
                    v.s.trade.placing.building.menu.choose(M.Item(CHAIR, own=True))
                    v.play(None, 0.5)
                    assert v.s.trade.placing.building.menu.shown.ghost is not None and G.PART_NUMBER in P.ANNOUNCED
                v.s.trade.placing.put_up(B.RANCH)
                choose()
                v.leave()
                seen.clear()
                P.write_announced = lambda w, said, *more: (seen.append(G.PART_NUMBER in said), real(w, said, *more))[1]
                v.join(None)
                assert not any(seen), "nothing of it at a join"
                P.write_announced = real
                choose()                                 # and the next one works, and goes as ever
                v.s.trade.placing.building.menu.stop()
                v.play(None, 6.0)
                assert G.PART_NUMBER not in P.ANNOUNCED and not v.world.ghost_room and not v.world.ghost_users
                v.leave()
    finally:
        P.write_announced = real
        os.environ.clear()
        os.environ.update(was)
    print("he leaves with a ghost shown: the next join hears nothing of it: OK")


@coloured
def test_not_saved_and_walking_away():
    from ds.world.local_world import LocalWorld
    with Built(ALTA_GHOST="tint", ALTA_LAND_CLAIM="1") as g:
        on_land(g)
        begin(g)
        saver = LocalWorld({})
        saver.restore(g.server.trade, None)
        assert [r["key"] for r in saver.snapshot()["camp"]] == [B.RANCH], "what is only shown is not saved"
        x, y, z = g.server.world.player.position
        g.server.world.player.position = (x + 60000.0, y, z)       # off the claim
        for _ in range(15):
            g.play(seconds=0.1)
        if g.menu.b.claim_at(*g.server.world.player.position[:2]) is None:
            assert row_of(g, loot.CHEST_LOOKS)["state"]["var_values"][4].netid == G.RED
        g.tap(F)
        assert CHAIR not in g.up.values() and g.bag() == {CHAIR: 1}
    print("not saved; off the claim it is red and F takes nothing: OK")


if __name__ == "__main__":
    for name in sys.argv[1:] or [n for n in list(globals()) if n.startswith("test_")]:
        globals()[name]()
