"""Stations that are seen and heard at work (ds/world/station_looks.py) and the cabinet in the crafting window (craft_boxes.py), in the
whole server. Offline. `python tests/test_station_looks.py [part of a name]`"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import crafting as C, producer as P, sound, station_looks as L, station_work as S, still_looks  # noqa: E402
from tests.support import run, shape  # noqa: E402
from tests.test_rest import Home, away  # noqa: E402

FURNACE, STOVE, MILL = "processing_station_industrial_furnace", "processing_station_stove", "processing_station_stamp_mill"
RECIPE = "metal_iron_bar"


class Shop(Home):
    def __init__(self, **more):
        super().__init__(**{"ALTA_STATION_WORK": "queue,boxes", "ALTA_STORAGE": "1", **more})

    def __enter__(self):
        super().__enter__()
        away(self)
        return self

    def helpers(self):
        prod = self.server.world.producer
        return {n: prod.entities[n] for n in L.NUMBERS if n in prod.entities and not prod.entities[n].leaving}

    def works(self, key, dx, recipe=None, times=1):
        """A station with one piece in it, as if its materials had been given."""
        n = self.put(key, dx, 0)
        part = S.of(self.server.trade)
        recipe = recipe or next(r for r in part.makes(n) if not C.recipes()[r].get("table"))
        part.machine(n).queue.append([recipe, [{"stone": 1.0}] * times])
        return n, part.machine(n)


def told(entity):
    entity.ds_lost(True)                                 # it went out already
    data = entity.ds_data(entity.appear_frame + 1)
    return data.told[2]


def test_a_furnace_burns_smokes_and_goes_out():
    with Shop(ALTA_STATION_LOOKS="1") as g:
        n, machine = g.works(FURNACE, 300, RECIPE)
        g.play(seconds=1.5)
        up = sorted((told(e) for e in g.helpers().values()), key=len)
        assert len(up) == 2, (g.faults.lines, L._now.up)
        smoke, fire = up
        assert [r[1] for r in smoke] == [2530] and smoke[0][2]["branch_value"] == 3 and smoke[0][2]["var_values"][4].netid == 32600 + L.PATHS.index(L.BIG)
        assert [r[1] for r in fire] == [2530, 132, 113] and fire[0][2]["var_values"][4].netid == 3671
        assert fire[1][2]["var_values"][2].netid == 32600 and fire[2][2]["parent"] == 2
        lamp = fire[2][2]["var_values"][0]
        assert (lamp.values[3], lamp.values[5], lamp.values[11]) == (10000.0, 800.0, 2500.0)
        assert {32600, 32600 + L.PATHS.index(L.BIG)} <= set(P.ANNOUNCED)
        place = g.server.world.things[n].place
        assert max(e.position[2] for e in g.helpers().values()) == place[2] + 300
        g.play(seconds=C.recipes()[RECIPE]["seconds"] + 2)
        assert not machine.lanes and machine.out.slots
        (left,) = g.helpers().values()                   # something is ready: a thin smoke alone
        assert told(left)[0][2]["var_values"][4].netid == 32600 + L.PATHS.index(L.THIN) and 32600 not in P.ANNOUNCED
        machine.out.slots.clear()
        g.play(seconds=1.0)
        assert not g.helpers() and not set(range(32600, 32700)) & set(P.ANNOUNCED)
        assert not g.faults.lines, g.faults.lines


def test_the_layout_is_the_recorded_one():
    """Every script of a helper has the game's recorded bits and members, and its values fit their kinds."""
    from ds.world import script_state
    with Shop(ALTA_STATION_LOOKS="1"):
        for effect, light, loop in ((3671, still_looks.lamp(), 32600), (32601, None, None), (None, still_looks.lamp(), None), (None, None, 32600)):
            rows = still_looks.parts(effect, light, loop)
            for _, script, state in rows:
                real = shape(script, 0)
                assert (state["branch_bits"], state["var_members"], state["var_kinds"]) == (real["branch_bits"], real["var_members"], real["var_kinds"])
                assert state["branch_value"] < 1 << real["branch_bits"]
                assert len(script_state.fitting_values(state, script)) == len(state["var_values"])
            assert P.encode_ds_data(rows, P.DS_SYNC_REMOTE).num_bits > 0
        assert still_looks.parts() == []


def test_every_station_and_every_word():
    for word in ("furnace", "kiln", "blast_furnace", "stove", "stamp_mill", "kitchen_mill", "sawmill", "pedal_saw"):
        kind = L.kind_of("processing_station_x", word)
        assert L.helpers(kind, "work", frozenset(L.WORDS)), word
        assert L.helpers(kind, "work", frozenset()) == []
    assert L.kind_of("processing_station_tanning_rack_large", "tanning_rack") is None
    assert L.kind_of(FURNACE + "_lootable", "furnace") is L.KINDS[FURNACE]
    names = lambda: sound.table()["names"]
    for path in (*L.PATHS, L.TORCH):
        name = path.rsplit("/", 1)[1]
        assert name.startswith("NS_") or names()[name] == path, path
    for once in L.ONCE.values():
        assert once in names()


def test_what_it_sounds_like_to_begin():
    """The seen form: one sound when the work begins, not at every look and not again at a rejoin."""
    heard, play = [], sound.play
    sound.play = lambda world, name, place=None, after=0.0: heard.append(name) or True
    try:
        with Shop(ALTA_STATION_SOUND="1", ALTA_SOUNDS="1") as g:
            heard.clear()
            n, _ = g.works(STOVE, 300)
            g.play(seconds=2.0)
            assert heard.count("Play_Obj_Stove_Cooking_Start") == 1, heard
            assert not g.helpers()
            L.joined(g.server)
            g.play(seconds=1.0)
            assert heard.count("Play_Obj_Stove_Cooking_Start") == 1
    finally:
        sound.play = play


def test_far_away_and_the_room():
    with Shop(ALTA_STATION_LOOKS="loop,smoke") as g:
        world = g.server.world
        n, _ = g.works(FURNACE, 300, RECIPE, 30)
        g.play(seconds=1.0)
        up = len(g.helpers())
        room = world.room_bits + up * world.THING_BITS
        assert up == 2
        world.player.position = (g.home[0] + 40000.0, *g.home[1:])
        L._now.show()
        assert not L._now.pieces.up and world.room_bits == room and not L._now.numbers.used


def test_off_is_nothing():
    with Shop() as g:
        g.works(FURNACE, 300, RECIPE)
        g.play(seconds=1.5)
        assert L._now is None and not g.helpers() and not set(range(32600, 32700)) & set(P.ANNOUNCED)


if __name__ == "__main__":
    run(globals())
