"""The areas and their danger (ds/world/zones.py), and the animals and bandits that come by it (ds/world/encounters.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_zones.py"""
import logging
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tests.test_rejoin  # noqa: E402,F401 - removes every ALTA_ variable before the server's code reads them
from ds import normal_start  # noqa: E402
from ds.world import animals, encounters as E, habitat, loot, people, population, spawns as S, terrain, zones  # noqa: E402
from ds.world.sim import Simulation  # noqa: E402

START = S.COAST_SPAWN
AREAS = zones.Zones.load(START)
GROUND = terrain.land()
INLAND = math.radians(0.0)


def on(**more):
    for name in [n for n in os.environ if n.startswith("ALTA_")]:
        del os.environ[name]
    os.environ.update({"ALTA_ZONES": "1", "ALTA_PEOPLE": "live,pose", "ALTA_ANIMALS": "wander", **more})


def world(room=80_000, **more):
    on(**more)
    w = Simulation()
    w.start = START
    w.spawn_player()
    w.room_bits = room
    return w


def go(w, seconds, speed=600.0, way=INLAND, look=None, dt=0.25):
    for _ in range(round(seconds / dt)):
        x, y, _ = w.player.position
        x, y = x + speed * dt * math.cos(way), y + speed * dt * math.sin(way)
        w.player.position = (x, y, GROUND(x, y))
        w.step(dt)
        w.producer.frame_index += 8
        if look:
            look()


def manager(w, kind):
    return next(m for m in w.life.managers if isinstance(m, kind))


def test_the_tiers():
    assert zones.shares(56) == [3, 12, 20, 21] and zones.shares(1)[0] == 1 and all(sum(zones.shares(n)) == n for n in range(1, 60))
    assert len(AREAS.areas) == 56 and AREAS.first == 21 and AREAS.tiers[21] == 1
    steps = AREAS.steps()
    assert max(steps.values()) < 10                                # every area can be walked to
    for area, tier in AREAS.tiers.items():                         # nobody gets anywhere harder without passing something easier
        if steps[area]:
            assert min(AREAS.tiers[n] for n in AREAS.areas[area]["next"] if steps[n] < steps[area]) <= tier
    assert [min(steps[a] for a, t in AREAS.tiers.items() if t == tier) for tier in (1, 2, 3, 4)] == [0, 1, 3, 4]
    far = zones.Zones.load((250_000.0, 500_000.0, 0.0))            # another start: it is easy there instead
    assert far.first != 21 and far.tiers[far.first] == 1 and far.tiers[21] > 1


def test_places():
    assert AREAS.facts(*START[:2]) == {"zone": "central_coast", "tier": 1} and AREAS.name(*START[:2]) == "Bay Delta, Central Coast"
    for x, y in ((-815_999.0, -815_999.0), (9e9, 0.0), (math.nan, 0.0), (math.inf, 1.0)):
        assert AREAS.at(x, y) == 0 and AREAS.facts(x, y) == {} and AREAS.name(x, y) == "the sea"
    good = sum(AREAS.at(*place[1:3]) in (n, *area["next"]) for n, area in AREAS.areas.items() for place in area["names"])
    assert good > 0.97 * sum(len(a["names"]) for a in AREAS.areas.values())       # the labels lie where the map says
    assert {a["region"] for a in AREAS.areas.values()} == set(habitat.ZONES)


def test_every_kind_can_be_made():
    """No name in the tables that the server cannot send, for no tier."""
    on()
    for kind, one in habitat.KINDS.items():
        if kind in ("bandit", "livestock"):
            continue
        for tier in (1, 2, 3, 4):
            spawn, creature, gait, posed = E._animal(habitat.recipe(kind, {"tier": tier}))
            assert creature and posed and "idle" in gait and spawn.ds, (kind, tier)
    for tier in (1, 2, 3, 4):
        assert E._animal(f"deer_stag_tier{tier}")[1]
        for name in E.MEN[tier]:
            person = people.table()["people"][name]
            assert person["kind"] == "npc" and people.find(name, S.RECIPES) in S.RECIPES
            assert f"Tier{tier}" in person["dcr"] or tier == 1, name
    assert E.CHEST in loot.boxes()


def test_which_animal_where():
    w = world()
    E.from_env(w)
    wild = manager(w, E.Wildlife)
    place = {"height": 500.0, "slope": 3.0, "waterside": "", "water": False, "biome": frozenset(), "zone": "central_coast", "night": False}

    def drawn(**more):
        return {wild.choose({**place, **more}) for _ in range(4000)}
    group = lambda kinds: {habitat.KINDS[k].group for k in kinds}
    wild.careful = True
    assert "predators" not in group(drawn(tier=4)) and "deer" in drawn(tier=1)
    wild.careful = False
    easy, hard = drawn(tier=1), drawn(tier=3)
    assert "coyote" in easy and not {"boar", "wolf", "bear", "bobcat", "cougar", "jaguar", "bison"} & easy
    assert {"bear", "bobcat", "bison"} <= hard and not {"wolf", "cougar", "jaguar", "bighorn", "tortoise"} & hard
    forest, mountain, arid = (drawn(tier=3, biome=frozenset([b])) for b in ("forest", "mountain", "arid"))       # READ, each one
    assert {"boar", "jaguar"} <= forest and not {"coyote", "bison", "cougar"} & forest
    assert {"cougar", "bighorn"} <= mountain and "bison" not in mountain and "tortoise" in arid and "bison" not in arid
    assert "jaguar" not in drawn(tier=3, biome=frozenset(["forest", "snow"])) and "boar" in drawn(tier=1, biome=frozenset(["forest"]))
    assert "wolf" in drawn(tier=2, night=True) and "wolf" not in drawn(tier=1, night=True)
    for zone in habitat.ZONES:                                     # READ: every region has one of the three and only one
        own = "deer" if "coast" in zone else "antelope" if zone in ("central_valley", "mojave_desert") else "elk"
        assert {"deer", "elk", "antelope"} & drawn(tier=1, zone=zone) == {own}, zone
    assert wild.choose({**place, "tier": 1, "height": -500.0}) is None
    share = sum(habitat.KINDS[wild.choose({**place, "tier": 1})].group == "predators" for _ in range(6000)) / 6000
    assert 0.18 < share < 0.29                                     # 1 of 4.3


def test_a_walk_inland():
    """Three kilometres: easy animals first, harder ones later; nobody is born in sight; camps fit the area, one at a time."""
    w = world()
    said = E.from_env(w, loot.Loot(w))
    assert said == "14 animals and camps of bandits by zone"
    camps, wild, border = (manager(w, k) for k in (E.Camps, E.Wildlife, E.Border))
    lines, met, known, tiers = [], [], set(), {}
    border.say = lines.append

    def look():
        x, y, _ = w.player.position
        for r in w.life.grid:
            if r not in known:
                known.add(r)
                px, py = r.where(w.clock)[0][:2]
                creature = animals.creature_of(S.RECIPES[r.spawn.recipe])
                if known and w.clock > 10:
                    assert math.dist((px, py), (x, y)) > 14_000, "born in sight"
                if creature.get("tier") and len(habitat.KINDS[habitat.kind_of(r.spawn.recipe) or "deer"].recipes) > 1:   # the fox has one
                    tiers.setdefault(AREAS.facts(px, py).get("tier", 1), []).append(creature["tier"])
        assert len(camps.stand) <= 2
        if camps.camp and camps.camp not in met:
            camp = camps.camp
            met.append(camp)
            assert 10_900 < math.dist(camp.middle, (x, y)) < 15_100 and camp.tier == AREAS.facts(*camp.middle)["tier"]
            assert math.dist(START[:2], (x, y)) > E.FIRST_WAY and w.clock > 20
            things = [w.things[n] for n in camp.men]
            assert 1 <= len(things) <= 5 and {people.name_of(t.key) for t in things} <= set(E.MEN[camp.tier])
            assert all(abs(GROUND(*t.place[:2]) - t.place[2]) < 1 and GROUND.usable(*t.place[:2]) for t in things)
            assert all(math.dist(t.place[:2], camp.middle) < 460 for t in things)
            assert w.things[camp.chest].key and camps.loot.boxes[camp.chest].tier == camp.tier
    go(w, 520, look=look)
    assert len(met) >= 3 and {c.tier for c in met} >= {1, 2}, [c.tier for c in met]
    for a, b in zip(met, met[1:]):
        assert math.dist(a.middle, b.middle) >= E.ROOM
    for tier in (1, 2):                                            # a herd born at a border stands on both sides of it
        assert tiers[tier].count(tier) > 0.85 * len(tiers[tier]), {k: (v.count(k), len(v)) for k, v in tiers.items()}
    assert lines[0] == "Bay Delta, Central Coast: danger 1 of 4, easy" and any("danger 2 of 4, medium" in line for line in lines)
    assert w.used_bits() <= w.room_bits and not wild.careful
    left = {n for c in met for n in (*c.men, c.chest)} - {n for c in camps.stand for n in (*c.men, c.chest)}
    assert not left & set(w.things) and not left & set(camps.loot.boxes)      # what was left behind is gone


def test_nothing_while_he_stands_at_the_start():
    w = world()
    E.from_env(w, loot.Loot(w))
    go(w, 120, speed=0.0)
    camps, wild = manager(w, E.Camps), manager(w, E.Wildlife)
    assert camps.camp is None and wild.careful and 8 < len(list(w.life.grid)) <= E.ANIMALS
    kinds = {habitat.KINDS[habitat.kind_of(r.spawn.recipe) or "deer"].group for r in w.life.grid}
    assert "predators" not in kinds


def test_a_cleared_camp():
    w = world()
    box = loot.Loot(w)
    E.from_env(w, box)
    camps = manager(w, E.Camps)
    while camps.camp is None:
        go(w, 1)
        assert w.clock < 200
    camp = camps.camp
    for number in camp.men[:-1]:
        w.things[number].health = 0.0
    go(w, 1, speed=0.0)
    assert not camp.over and camps.camp is camp
    w.things[camp.men[-1]].health = 0.0
    w.player.position = (*camp.middle, 0.0)                        # he stands in it: still the one camp there is
    go(w, 5, speed=0.0)
    assert camp.over and camps.camp is camp and camp.chest in w.things
    go(w, 6)                                                       # 36 m off: over, but the chest is still there
    assert camps.camp is None and camp in camps.stand and camp.chest in w.things and camps.quiet_until > w.clock + 20
    go(w, 40)                                                      # and out of sight it goes too
    assert camp not in camps.stand and camp.chest not in w.things and camp.chest not in box.boxes


def test_no_room():
    """A full world: no half camps, and no fault either."""
    w = world(room=16_000)
    E.from_env(w, loot.Loot(w))
    w.life.interest.spare_bits = 0                                 # the animals take everything
    logging.getLogger("ds.encounters").setLevel(logging.ERROR)
    go(w, 150)
    logging.getLogger("ds.encounters").setLevel(logging.WARNING)
    camps = manager(w, E.Camps)
    standing = {n for c in camps.stand for n in c.men}
    assert {n for n, t in w.things.items() if t.kind == "npc"} == standing and w.used_bits() <= w.room_bits


def test_a_jump_is_no_walk():
    w = world()
    E.from_env(w)
    camps = manager(w, E.Camps)
    go(w, 10)
    assert abs(camps.heading()) < 1
    x, y, z = w.player.position
    w.player.position = (x + 300_000.0, y, z)
    go(w, 1)
    assert camps.heading() is None
    go(w, 6, speed=200.0)
    assert camps.heading() is None                                 # too slow to be on his way


def test_everything_is_read_at_the_join():
    """Files that are read when the first animal of a kind comes hold up the whole world for that step."""
    E._animals.clear()
    w = world()
    E.from_env(w, loot.Loot(w))
    read = set(E._animals)
    assert len(read) > 40 and {"doe", "deer_stag_tier4"} <= read
    go(w, 400)
    assert set(E._animals) == read, set(E._animals) - read


def test_switches():
    w = world(ALTA_ZONES="0")
    assert E.from_env(w) == "" and w.life is None
    w = world(ALTA_ZONE_CAMPS="0", ALTA_ZONE_ANIMALS="5")
    assert E.from_env(w) == "5 animals by zone" and not any(isinstance(m, E.Camps) for m in w.life.managers)
    w = world(ALTA_ZONE_ANIMALS="0", ALTA_PEOPLE="look")
    logging.disable(logging.WARNING)
    assert E.from_env(w) == ""                                     # bandits need their scripts and a pose
    w = world(ALTA_ZONE_ANIMALS="many")
    assert E.from_env(w).startswith("14 animals")
    logging.disable(logging.NOTSET)


def test_the_game_is_told():
    """The whole server with the stand-in game of test_world_changes.py, which reads every world message, on the plain start with the
    two switches: a run of a kilometre inland, one packet in twenty lost. Animals and bandits arrive, whole, and are taken away again."""
    from ds.server import DSProtocol
    normal = DSProtocol.WORLD_MESSAGE_BITS_MAX
    from tests.test_world_changes import Clock, World
    DSProtocol.WORLD_MESSAGE_BITS_MAX = normal                     # that module makes the messages small
    wrong, rng = [], random.Random(7)
    trouble = logging.Handler(logging.WARNING)
    trouble.emit = lambda record: wrong.append(record.getMessage())
    logging.getLogger("ds").addHandler(trouble)
    on(ALTA_SOLID="1")
    normal_start.apply(os.environ)
    for name in ("ALTA_MCP", "ALTA_DECODE", "ALTA_LOOT"):          # no door, no files, no chests but those of the camps
        os.environ[name] = {"ALTA_LOOT": "chest_small@450,0"}.get(name, "0")
    try:
        with Clock() as clock:
            w = World(clock)
            sim, always = w.server.world, set(w.first[0])
            camps, wild = manager(sim, E.Camps), manager(sim, E.Wildlife)
            x0, y0, _ = sim.player.position
            known, data, gone, met, most = set(), set(), set(), set(), 0
            for n in range(1500):
                x = x0 + n * 60.0
                sim.player_moved((x, y0, GROUND(x, y0)))
                lost = {i for i in range(20) if rng.random() < 0.05}
                m = w.tick(lose=lambda i: i in lost)
                met |= {number for camp in camps.stand for number in (*camp.men, camp.chest)}
                for number, e in (m or {}).items():
                    if number in always:
                        continue
                    if e.leaving:
                        gone.add(number)
                        known.discard(number)
                        continue
                    known.add(number)
                    if e.has_ds_data:
                        data.add(number)
                most = max(most, len(known))
            assert len(met) >= 3 and met <= known | gone, (len(met), met - known - gone)
            assert met & gone and known <= data | set(range(100, 104)), sorted(known - data)
            assert most >= 5 and not wild.careful, most                 # nothing is placed by hand any more
            assert not wrong, wrong[:3]
    finally:
        logging.getLogger("ds").removeHandler(trouble)


def test_the_normal_start():
    plain, zoned = {}, {"ALTA_ZONES": "1"}
    normal_start.apply(plain), normal_start.apply(zoned)
    assert plain == normal_start.NORMAL and "ALTA_ZONES" not in plain
    assert zoned == {**normal_start.NORMAL, **normal_start.WITH_ZONES, "ALTA_ZONES": "1"} and "ALTA_SPAWNS" not in zoned
    kept = {"ALTA_ZONES": "1", "ALTA_SPAWNS": "barrel@100"}
    normal_start.apply(kept)
    assert kept["ALTA_SPAWNS"] == "barrel@100"


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
