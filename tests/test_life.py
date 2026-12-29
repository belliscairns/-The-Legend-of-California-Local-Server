"""What lives in the world by itself: the grid, what the game is told of it, how many there are, and the animals; at the
end with the whole server and the stand-in game of test_world_changes.py, which reads every world message.
Standalone (no pytest): `python tests/test_life.py`. The ground is made up here; the real height map is only looked at
when it is there."""
import math
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tests.test_rejoin  # noqa: F401 - removes every ALTA_ variable before the server's code reads them
from ds.world import animals, terrain, wildlife
from ds.world.grid import Grid
from ds.world.interest import HIDE, SHOW, Interest
from ds.world.life import Life, Resident
from ds.world.npc import FRAME_SECONDS
from ds.world.population import FORGET, Population
from ds.world.producer import read_movement_entry
from ds.world.sim import Simulation
from ds.world.spawns import COAST_SPAWN, RECIPES, Spawn

STEP = 1 / 30


def ground(height=lambda i, j: 0.5, cells=64, cell=5_000.0):
    """A small map around (0, 0); `height` gives 0 to 1 for a cell: 0 is 1,000 under the sea, 0.5 is 5,000 up."""
    half = -cells * cell / 2
    head = struct.pack(terrain.HEADER, terrain.MAGIC, cells, cells, -1_000.0, 11_000.0, half, half, cell)
    values = [round(65535 * height(i, j)) for j in range(cells) for i in range(cells)]
    return terrain.Terrain(head + struct.pack(f"<{len(values)}H", *values))


def world_at(x=0.0, y=0.0, room=None):
    world = Simulation()
    world.start = (x, y, 0.0)
    world.spawn_player()
    world.room_bits = room
    return world


def run(world, seconds, dx=0.0, look=None):
    for _ in range(round(seconds / STEP)):
        x, y, z = world.player.position
        world.player.position = (x + dx * STEP, y, z)
        world.step(STEP)
        world.producer.frame_index += 2
        if look:
            look()


def stand(x, y=0.0, kind="doe"):
    return Resident(Spawn(kind, (0, 0, 0)), animals.Animal((x, y, 0.0), 0.0, {}))


def test_the_grid_finds_what_is_near():
    rng, grid, places = random.Random(1), Grid(1_000.0), {}
    for n in range(400):
        places[n] = (rng.uniform(-9e3, 9e3), rng.uniform(-9e3, 9e3))
        grid.put(n, *places[n])
    for n in range(0, 400, 3):                                 # some move, some go
        places[n] = (rng.uniform(-9e3, 9e3), rng.uniform(-9e3, 9e3))
        grid.put(n, *places[n])
    for n in range(0, 400, 7):
        assert grid.remove(n) and not grid.remove(n)
        del places[n]
    for _ in range(50):
        x, y, r = rng.uniform(-9e3, 9e3), rng.uniform(-9e3, 9e3), rng.uniform(0, 6e3)
        want = sorted((math.dist((x, y), p), n) for n, p in places.items() if math.dist((x, y), p) <= r)
        assert [n for _, n in grid.near(x, y, r)] == [n for _, n in want]
    for n in list(places):
        grid.remove(n)
    assert len(grid) == 0 and not grid._cells, "nothing is left behind"


def test_heights():
    land = ground(lambda i, j: i / 64)                         # rises 187.5 every 5,000 to the east
    assert abs(land.at(0.0, 0.0) - 5_000) < 1 and abs(land.at(2_500.0, 777.0) - 5_093.75) < 1
    assert land.at(1e9, 0.0) is None and land.at(0.0, float(-1e9)) is None and land.slope(1e9, 0.0) is None
    assert abs(land.slope(0.0, 0.0) - math.degrees(math.atan(187.5 / 5_000))) < 0.05
    real = terrain.Terrain.load()
    if real is None:
        print("     (the real height map is not here)")
    else:
        assert abs(real.at(*COAST_SPAWN[:2]) - COAST_SPAWN[2]) < 30, "the player's start stands on the ground"


def test_a_damaged_height_map_is_no_height_map():
    """Placed things ask for the ground too: a cut-off file must not take them all away."""
    import logging
    import tempfile
    from pathlib import Path
    said, listen, file, kept = [], logging.Handler(logging.WARNING), terrain.FILE, list(terrain._land)
    listen.emit = lambda record: said.append(record.getMessage())
    logging.getLogger("ds").addHandler(listen)
    load = terrain.Terrain.load
    try:
        with tempfile.TemporaryDirectory() as folder:
            terrain.FILE = Path(folder) / "terrain_map.bin"
            terrain.Terrain.load = classmethod(lambda cls, path=None: load(path or terrain.FILE))
            whole = struct.pack(terrain.HEADER, terrain.MAGIC, 2, 2, 0.0, 1.0, 0.0, 0.0, 800.0) + bytes(8)
            for damaged in (b"", whole[:10], whole[:-1], whole[:-2], b"XXXX" + whole[4:]):
                terrain.FILE.write_bytes(damaged)
                terrain._land.clear()
                said.clear()
                assert terrain.land() is None and terrain.land() is None
                assert len(said) == 1 and "extract_heights.py" in said[0][:100], said
            terrain.FILE.write_bytes(whole)
            terrain._land.clear()
            assert terrain.land().at(100.0, 100.0) == 0.0
    finally:
        terrain.FILE, terrain.Terrain.load, terrain._land[:] = file, load, kept
        logging.getLogger("ds").removeHandler(listen)


def test_only_what_is_near_goes_to_the_game():
    world = world_at()
    seen, grid = Interest(world, Grid()), None
    grid = seen.grid
    a, b, c = stand(1_000), stand(SHOW + 1_000), stand(90_000)
    for r in (a, b, c):
        grid.put(r, *r.where(0)[0][:2])
    seen.update(0, 0)
    assert list(seen.numbers) == [a] and len(world.things) == 1
    seen.update(2_000, 0)
    assert set(seen.numbers) == {a, b}
    seen.update(HIDE + 900, 0)
    assert set(seen.numbers) == {a, b}, "it stays a while after it is out of the first circle"
    old = seen.numbers[a]
    seen.update(HIDE + 1_100, 0)
    assert set(seen.numbers) == {b} and old not in world.things and a in grid, "it lives on, untold"
    seen.update(0, 0)
    assert seen.numbers[a] != old, "a number is never used twice"


def test_the_nearest_get_the_room():
    world = world_at(room=5_000 + 3 * Simulation.THING_BITS)
    seen = Interest(world, Grid())
    for n in range(10):
        r = stand(1_000 + n * 1_200)
        seen.grid.put(r, *r.where(0)[0][:2])
    seen.update(0, 0)
    assert sorted(world.things[n].place[0] for n in seen.numbers.values()) == [1_000, 2_200, 3_400]
    assert world.used_bits() <= world.room_bits
    before = dict(seen.numbers)
    seen.update(1_300, 0)                                      # the fourth is a little nearer than the first now
    assert seen.numbers == before, "no changing places for a little"
    seen.update(11_000, 0)
    assert min(world.things[n].place[0] for n in seen.numbers.values()) > 7_000
    world.add_thing(Spawn("barrel", (0, 0, 0)))                # something else needs room: it comes first
    seen.update(11_000, 0)
    assert len(seen.numbers) == 2 and len(world.things) == 3


def test_no_room_at_all_is_said_once():
    """SEEN on 22 December 2026: beside everything of the normal start there was room for no animal, and nothing said so."""
    import logging
    said, listen = [], logging.Handler(logging.WARNING)
    listen.emit = lambda record: said.append(record.getMessage())
    logging.getLogger("ds").addHandler(listen)
    try:
        world = world_at(room=5_043)
        seen = Interest(world, Grid())
        seen.update(0, 0)
        assert not said, "nobody is near"
        seen.grid.put(stand(1_000), 1_000, 0)
        for _ in range(5):
            seen.update(0, 0)
        assert not world.things and len(said) == 1 and "ALTA_WORLD_PACKETS" in said[0][:100], said
    finally:
        logging.getLogger("ds").removeHandler(listen)


def test_what_is_killed_does_not_come_back():
    world = world_at()
    seen = Interest(world, Grid())
    a = stand(1_000)
    a.health = 80.0
    seen.grid.put(a, 1_000, 0)
    seen.update(0, 0)
    world.things[seen.numbers[a]].health = 30.0
    seen.update(50_000, 0)
    assert a.health == 30.0, "it keeps its wounds while nobody looks"
    seen.update(0, 0)
    assert world.things[seen.numbers[a]].health == 30.0
    world.remove_thing(seen.numbers[a])
    seen.update(0, 0)
    assert not seen.numbers and a not in seen.grid and not world.things


def test_a_dead_one_does_not_come_back():
    """Health 0 while the game has it, then the player walks away and comes back."""
    world = world_at()
    seen = Interest(world, Grid())
    dead, hurt = stand(1_000), stand(2_000)
    for r in (dead, hurt):
        r.health = 100.0
        seen.grid.put(r, *r.where(0)[0][:2])
    assert not seen.update(0, 0) and len(seen.numbers) == 2
    world.things[seen.numbers[dead]].health, world.things[seen.numbers[hurt]].health = 0.0, 40.0
    assert not seen.update(50_000, 0) and not world.things and dead not in seen.grid and hurt in seen.grid
    assert not seen.update(0, 0) and list(seen.numbers) == [hurt] and world.things[seen.numbers[hurt]].health == 40.0


def test_one_that_fails_does_not_stop_the_others():
    """A creature, a newborn and a manager that raise an error: the rest lives on, and the error is still told."""
    class Broken:
        def step(self, *_):
            raise RuntimeError("a manager")

    world = world_at()
    life = world.life = Life(world)
    herds = wildlife.populate(life, *wildlife.parse("doe*200"), ground(), seed=622)
    herds.rest = 0.0                                           # else one birth in half a minute
    run(world, 4.0)
    shown, living = set(life.interest.numbers), len(life.grid)
    assert len(shown) > 5
    bad = next(iter(shown))
    number = life.interest.numbers[bad]
    bad.mover.at = lambda frame: 1 / 0
    told = []

    def on(seconds):
        for _ in range(round(seconds / STEP)):
            try:
                run(world, STEP)
            except (RuntimeError, ZeroDivisionError) as ex:
                told.append(str(ex))
    on(1.0)
    assert told == ["division by zero"], told
    assert number not in world.things and bad not in life.grid and shown - {bad} <= set(life.interest.numbers)
    fine = stand(300)
    fine.drive = lambda entity: 1 / 0                          # one that fails while it is shown
    life.grid.put(fine, 300, 0)
    before, told[:] = len(world.things), []
    on(0.5)
    assert told == ["division by zero"] and fine not in life.grid and len(world.things) == before, told
    life.managers.insert(0, Broken())
    told.clear()
    for r in list(life.grid)[:living // 2]:                    # half are gone: the other manager still makes new ones
        life.interest.hide_one(r)
        life.grid.remove(r)
    on(4.0)
    assert told and set(told) == {"a manager"} and len(herds.members) >= 0.8 * living and len(life.managers) == 2


def test_a_population_keeps_its_number():
    grid, born = Grid(), []

    def make(x, y, clock):
        born.append((x, y))
        return [stand(x, y)]
    people = Population(grid, 40, make, lambda x, y: True, inner=17_500.0, rng=random.Random(3))
    people.step(0.0, 0.0, 0.0)
    assert len(people.members) == 40 and min(math.hypot(*p) for p in born) < 10_000 < 17_500, "at the start all of it"
    assert all(2_000 <= math.hypot(*p) <= 25_000 for p in born)
    clock, x = 0.0, 0.0
    for _ in range(300):
        clock, x, start = clock + 1.0, x + 600.0, len(born)
        people.step(clock, x, 0.0)
        assert all(17_499 <= math.dist(p, (x, 0.0)) <= 25_001 for p in born[start:]), "never in sight"
        assert 32 <= len(people.members) <= 40 and len(grid) == len(people.members)
        assert all(d <= 25_000 * FORGET for d, _ in grid.near(x, 0.0, 1e6))
    start = len(born)
    people.step(clock + 1, x + 500_000.0, 0.0)                 # far away in one second: a new start
    assert len(people.members) == 40 and min(math.dist(p, (x + 500_000.0, 0.0)) for p in born[start:]) < 12_000
    assert all(math.dist(p, (x + 500_000.0, 0.0)) >= 7_999 for p in born[start:]), "nobody appears next to somebody who wakes up"


def test_fewer_where_there_is_sea():
    grid = Grid()
    people = Population(grid, 40, lambda x, y, c: [stand(x, y)] if x > 0 else [], lambda x, y: x > 0,
                        inner=17_500.0, rng=random.Random(3))
    people.step(0.0, 0.0, 0.0)
    assert 18 <= len(people.members) <= 22, len(people.members)
    none = Population(Grid(), 40, lambda x, y, c: [], lambda x, y: False, inner=17_500.0)
    none.step(0.0, 0.0, 0.0)
    assert not none.members


def test_animals_walk_on_the_ground():
    land = ground(lambda i, j: 0.5 + 0.01 * math.sin(i) * math.cos(j) if i > 32 else 0.0)      # sea in the west
    life = Life(world_at())
    herds = wildlife.populate(life, *wildlife.parse("doe*200"), land, seed=3)
    herds.step(0.0, 0.0, 0.0)
    homes = [resident.mover.home for resident in herds.members]
    assert 60 < len(homes) < 140 and all(x > wildlife.Roamer.RADIUS for x, _ in homes), "half of it is sea"
    clips = set()
    for resident in list(herds.members)[:40]:
        last = None
        for frame in range(0, 8_000, 12):
            (x, y, z), yaw, clip, phase = resident.mover.at(frame)
            assert abs(z - land.at(x, y)) < 0.01 and land.usable(x, y), "on the ground, and dry"
            assert math.dist((x, y), resident.mover.home) < wildlife.Roamer.RADIUS + 300
            if last is not None:
                far = math.dist((x, y), last)
                assert far <= 150.0 * 12 * FRAME_SECONDS + 0.01, "no jumps"
                walk = resident.mover.gait["walk"]
                assert far < 0.01 or walk is clip or walk is before, "it moves only in the walking clip"
            last, before = (x, y), clip
            clips.add(clip["clip"])
    assert len(clips) == 3, "it stands, eats and walks"


def test_a_steep_way_rather_than_the_sea():
    """A home on the shore of a rough coast: it does not take the level way through the water."""
    class Shore:
        """For x > 0 dry and so rough that nearly every way counts as steep; beside it a level sea."""
        def __call__(self, x, y):
            return 400.0 * math.sin(x / 90) * math.cos(y / 70) if x > 0 else 0.0

        def distance(self, x, y):
            return 0.0 if x >= 0 else math.inf

    gait, wet = animals.gait_of(animals.creature_of(RECIPES["doe"])), 0
    for seed in range(60):
        animal = animals.Animal((5.0, 0.0, 0.0), 0.0, gait, seed, 0, True, Shore())
        animal._next()
        wet += animal.steps[-1].b[0] < 0
    assert wet == 0, f"{wet} of 60 went into the sea"


def test_standing_animals_stand():
    """ALTA_ANIMALS=pose or stand says that none of them walks, also not the wild ones."""
    try:
        for way, moves in (("wander", True), ("pose", False), ("stand", False)):
            os.environ["ALTA_ANIMALS"] = way
            life = Life(world_at())
            wildlife.populate(life, *wildlife.parse("doe*40"), ground(), seed=5).step(0.0, 0.0, 0.0)
            assert len(life.grid) > 20
            assert any(r.mover.at(0)[0] != r.mover.at(4_000)[0] for r in life.grid) == moves, way
            assert all(r.posed == (way != "stand") for r in life.grid), way
    finally:
        os.environ["ALTA_ANIMALS"] = "wander"


def test_the_whole_of_it():
    world = world_at(room=20_000)
    life = Life(world)
    spawn, count = wildlife.parse("doe*60")
    wildlife.populate(life, spawn, count, ground(), seed=622).rest = 0.0       # many come here, to see that none comes in sight
    world.life = life
    run(world, 2.5)
    assert not world.things, "the player comes first"
    run(world, 1.0)
    assert 48 <= len(life.grid) <= 60 and 5 <= len(world.things) < len(life.grid)
    before = {r: r.where(world.clock)[0] for r in life.grid}
    seen, moved = set(world.things), []

    def look():
        assert world.used_bits() + 5_000 <= world.room_bits and len(life.grid) <= 60
        for number, thing in world.things.items():
            if number not in seen:                             # a new one: not in front of the player's nose
                seen.add(number)
                moved.append(math.dist(thing.place[:2], world.player.position[:2]))
    run(world, 5.0)
    assert any(r.where(world.clock)[0] != p for r, p in before.items()), "they move"
    run(world, 60.0, dx=900.0, look=look)
    assert len(seen) > 12 and min(moved) > 4_000, (len(seen), min(moved))     # 60 within 500 m, not 250
    world.new_game()
    assert world.life is None
    world.step(STEP)


def test_the_setting():
    world = world_at()
    assert wildlife.parse("horse*4")[1] == 4 and wildlife.parse("doe")[1] == 16
    assert wildlife.parse("doe")[0].ds, "it brings its body without being asked"
    for wrong in ("stone*3", "doe*0", "doe*9999", "doe@500,0*3", "doe~5*3", "unicorn*3", "doe*x"):
        try:
            wildlife.parse(wrong)
        except (ValueError, KeyError):
            continue
        raise AssertionError(wrong)
    for wrong, why in (("doe*8,horse*2", "put ; between"), ("doe*1.5", "whole number"), ("doe*-3", "whole number"),
                       ("dog*8", "no body"), ("bandit_bow*3", "no walk"), ("bandit*3", "no walk")):
        try:
            wildlife.parse(wrong)
        except ValueError as ex:
            assert why in str(ex), (wrong, str(ex))
        else:
            raise AssertionError(wrong)
    assert wildlife.parse("doe* 8")[1] == 8 and wildlife.parse("doe+36:1f,15:0*8")[1] == 8, "commas belong to scripts"
    real = terrain.land
    try:
        terrain.land = lambda: None
        try:
            wildlife.settle(world, "1")
            raise AssertionError("without heights there can be no animals")
        except FileNotFoundError:
            assert world.life is None
        terrain.land = ground
        assert wildlife.settle(world, "doe*8|unicorn*3|horse*4") == "8 doe and 4 horse" and len(world.life.managers) == 2
        del os.environ["ALTA_ANIMALS"]
        assert animals.way() == "off"
        os.environ["ALTA_WILDLIFE"] = "doe*8"
        assert animals.way() == "wander", "wildlife switches the animals on"
        os.environ["ALTA_ANIMALS"] = "off"
        assert wildlife.settle(world_at(), "doe*8") == "none", "nothing to draw"
    finally:
        terrain.land = real
        os.environ["ALTA_ANIMALS"] = "wander"
        os.environ.pop("ALTA_WILDLIFE", None)


def test_the_game_is_told():
    """A walk of 20 seconds through more animals than a message has room for, and one packet in ten gets lost."""
    import logging
    from tests.test_world_changes import Clock, World
    wrong, rng, real = [], random.Random(7), terrain.land
    trouble = logging.Handler(logging.WARNING)
    trouble.emit = lambda record: wrong.append(record.getMessage())
    land = ground(cells=200)
    terrain.land = lambda: land
    logging.getLogger("ds").addHandler(trouble)
    try:
        with Clock() as clock:
            w = World(clock, ALTA_WILDLIFE="doe*400|horse*40")
            world, always = w.server.world, set(w.first[0])
            assert world.life and not world.things
            (x, y, _), known, goodbyes, most, data = world.player.position, {}, [], 0, set()
            for n in range(600):
                world.player_moved((x + n * 30.0, y, 5_000.0))
                gone = {i for i in range(20) if rng.random() < 0.1}
                m = w.tick(lose=lambda i: i in gone)
                if m is None:
                    continue
                assert always <= set(m), "the player and the backpack are in every message"
                most = max(most, len(m) - len(always))
                for number, e in m.items():
                    if number in always:
                        continue
                    if e.leaving:
                        goodbyes.append(number)
                        known.pop(number, None)
                        continue
                    if e.has_ds_data:
                        data.add(number)
                    entry = read_movement_entry(e.movement_bits)
                    here = entry["TransformLocation"]
                    assert "AnimationState" in entry, sorted(entry)
                    assert math.dist(here[:2], (x + n * 30.0, y)) < HIDE + 500 and abs(here[2] - 5_000.0) < 1
                    if number in known:
                        last, at = known[number]
                        assert math.dist(here[:2], last) <= 150.0 * (n - at) / 30 + 5, "it walks, it does not jump"
                    known[number] = (here[:2], n)
            assert most >= 9 and len(goodbyes) >= 5, (most, len(goodbyes))
            assert len(goodbyes) == len(set(goodbyes)), "one goodbye each"
            assert set(known) and set(known) <= data, "each brought its script data: its body"
            assert not wrong, wrong[:3]
    finally:
        terrain.land = real
        logging.getLogger("ds").removeHandler(trouble)


os.environ["ALTA_ANIMALS"] = "wander"                       # animals have a body and walk (animals.way)

def test_the_normal_ones_live_where_the_game_has_them():
    """Few, one by one, and of the three large prey only the one of the region (READ, habitat.KINDS)."""
    from ds.world import zones
    start = (-281_000.0, -90_000.0, 0.0)
    areas = zones.Zones.load(start)
    homes = {item: wildlife.home_of(wildlife.parse(item)[0].recipe, start) for item in wildlife.DEFAULT.split(";")}
    found = set()
    for area in areas.areas.values():
        x, y = area["middle"]
        if "zone" in areas.facts(x, y):                        # a middle may lie in a bay
            here = [item for item, home in homes.items() if home(x, y)]
            assert len(here) <= 1, (area["region"], here)      # none: a river, a lake
            found.update((areas.facts(x, y)["zone"], item.split("_")[0].split("*")[0]) for item in here)
    assert found == {("central_coast", "doe"), ("south_coast", "doe"), ("klamath", "elk"), ("modoc", "elk"), ("sierra_nevada", "elk"),
                     ("central_valley", "antelope"), ("mojave_desert", "antelope")}, found
    assert not any(home(-815_999.0, -815_999.0) for home in homes.values()), "nobody lives in the sea"
    assert wildlife.home_of("no_such_animal", start) is None


TESTS = [f for name, f in list(globals().items()) if name.startswith("test_")]


if __name__ == "__main__":
    failed = 0
    for t in TESTS:
        try:
            t()
            print("OK   " + t.__name__[5:])
        except Exception as ex:  # noqa: BLE001
            failed += 1
            import traceback
            traceback.print_exc()
            print("FAIL " + t.__name__[5:], ex)
    print(f"{len(TESTS) - failed} passed, {failed} failed")
    sys.exit(bool(failed))
