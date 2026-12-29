"""Two forms that no game was ever sent: the fish held up (ds/world/fishing_show.py) and the blood of a hurt animal (ds/world/blood_trail.py).
The bytes are read back here by the rules of the format. Standalone: python tests/test_forms_fish_blood.py [name]"""
import math
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader  # noqa: E402
from ds.world import animals, blood_trail as B, fishing, fishing_show as F, producer as P, script_state, sim, spawns  # noqa: E402
from ds.world.inventory import TAG_ARR, TAG_DSAS, TAG_PRIM  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_fishing_play import Play  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402


# --- blood ---------------------------------------------------------------------------------------------------------------------------
def test_the_script_follows_the_recorded_layout():
    for pool in (False, True):
        (one,) = B.script(pool)
        state, asset = one["state"], sim.ADIC_RECORDS[191]
        shape = script_state.load()[f"{asset:016x}"]
        assert one["script"] == 191 and state["branch_bits"] == shape["branch_bits"][0] == 6
        assert state["branch_value"] & ~int(shape["branch_masks"][0], 16) == 0, "only what the game takes in Remote mode"
        assert state["var_type"] == shape["abbreviated"][0] and state["var_members"] == 11
        assert script_state.fitting_values(state, 191) == state["var_values"], "every value fits the recorded kind of its member"
        sizes = [size for size, _ in state["var_kinds"]]
        assert sizes == [112] * 5 + [16, 16, 8, 4, 1, 1]          # five ranges, two lists, an asset, a number, two yes or no
        values = {B.MEMBERS[n]: v for n, v in state["var_values"].items()}
        for name in B.RANGES:
            assert values[name].type_id == 631 and values[name].members == 2          # MEASURED, worldmap.py
        assert values.get("DoDeathDecal", False) == pool and values.get("DoBleedDecals", False) != pool
        assert [a.netid for a in values["DecalAssets"].items] == [307, 305, 308, 310]
        raw = spawns.encode_ds_data([one], 0)
        print("blood" if not pool else "pool", raw.num_bits, "bits once")
    names = __import__("json").load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "decode_names.json"), encoding="utf-8"))["assets"]
    assert [names[str(n)] for n in (*B.DROPS, *B.POOLS, B.CURVE)] == ["MI_Decal_Blood_Droplet_01", "MI_Decal_Blood_Droplet_02", "MI_Decal_Blood_Droplet_03",
                                                                     "MI_Decal_Blood_Droplet_04", "MI_Blood_Pool_01", "C_BleedFrequencyScalar"]


def test_the_values_read_back():
    """The numbers of the message itself: after the type and the count of members the first range, 150 to 200 s, in its place."""
    (one,) = B.script(True)
    w = P.BitWriter()
    P.write_variable_scope(w, one["state"]["var_type"], one["state"]["var_members"], values=one["state"]["var_values"])
    text = "".join(str(b) for b in _bits(w))
    order = []
    for value in (150.0, 200.0, 70.0, 95.0, 10.0, 20.0, 100.0, 150.0, 0.1, 0.3, 10.0):
        bits = "".join(str(int.from_bytes(struct.pack("<f", value), "little") >> n & 1) for n in range(32))
        at = text.find(bits, order[-1] + 32 if order else 0)
        assert at >= 0, value
        order.append(at)
    assets = text.count("".join(str(TAG_DSAS >> n & 1) for n in range(32)))
    lists = text.count("".join(str(TAG_ARR >> n & 1) for n in range(32)))
    assert assets == 6 and lists == 2, (assets, lists)            # one pool, four drops, the curve; two lists
    assert text.count("".join(str(TAG_PRIM >> n & 1) for n in range(32))) >= 12          # ten ends of ranges, the number, the yes


def _bits(w) -> list:
    r = BitReader(w.getvalue() if hasattr(w, "getvalue") else w.to_bytes(), w.num_bits)
    return [r.read_bit() for _ in range(w.num_bits)]


def there(prod, numbers) -> list:
    """Those of the numbers that stand in the world. One that leaves stays listed until the game has said that it knows."""
    return [n for n in numbers if n in prod.entities and not prod.entities[n].leaving]


def known(prod) -> None:
    """What the game's packet numbers say in play and the stand-in's do not: it has the last message, and what left is gone."""
    for n in [n for n, e in prod.entities.items() if e.leaving]:
        assert n in prod._parting, "its leaving went out"
        prod.arrived(P.Sent(prod.frame_index, leaving=[prod.entities[n]]))


def hunt(words, **more):
    return Started(**{**switches(), "ALTA_SAVE": "0", "ALTA_ZONES": "0", "ALTA_SMALL_GAME": "0", "ALTA_LOOT": "", "ALTA_SPAWNS": "doe+@4000,0,0,180|wolf_tier2+@5500,900,0,0",
                      "ALTA_BLOOD_TRAIL": words, **more})


def test_a_hurt_doe_bleeds():
    with hunt("1") as g:
        w, combat, prod = g.server.world, g.server.combat, g.server.world.producer
        g.play(seconds=2.0)
        trail = w.blood_trail
        doe, wolf = (next(n for n, t in w.things.items() if t.key.startswith(k)) for k in ("doe", "wolf"))
        assert not trail.bleeding
        full = combat.full_health(w.things[doe])
        w.things[doe].health = 0.8 * full
        w.things[wolf].health = 0.3 * combat.full_health(w.things[wolf])
        g.play(seconds=1.0)
        assert not trail.bleeding, "above three quarters, and a wolf does not (READ: only prey)"
        w.things[doe].health = 0.7 * full
        g.play(seconds=1.0)
        assert set(trail.bleeding) == {doe} and set(trail.bleeding.values()) <= set(B.NUMBERS)
        e = prod.entities[trail.bleeding[doe]]
        mover = w.things[doe].entity.animal
        steps = mover.plan_run(prod.frame_index + 1, 90.0, 3_000.0)
        mover.run(prod.frame_index + 1, steps)
        began = e.position
        for _ in range(6):
            g.play(seconds=0.5)
            assert math.dist(e.position, mover.at(prod.frame_index)[0]) < 60.0, "it is where she is"
        assert math.dist(began, e.position) > 500.0
        frame = prod.frame_index
        print("every message:", sum(p(frame).num_bits for p in e.bucket_payloads.values()), "bits for one that bleeds")
        combat.strike(doe, 5000.0)
        g.play(seconds=0.5)
        assert not trail.bleeding and not trail.pools
        g.play(seconds=1.5)
        assert list(trail.pools) == [doe]
        pool = prod.entities[trail.pools[doe][0]]
        assert math.dist(pool.position[:2], w.things[doe].place[:2]) < 100
        g.play(seconds=8.0)
        assert not trail.pools and not there(prod, B.NUMBERS), "one pool, once"
        clock = time.perf_counter()
        for _ in range(200):
            trail.look()
        print(f"{(time.perf_counter() - clock) / 200 * 1000:.3f} ms a look")
        assert not g.faults.lines, g.faults.lines


def test_without_the_words():
    for words, bleeds, pools in (("", False, False), ("trail", True, False), ("pool", False, True)):
        with hunt(words) as g:
            w = g.server.world
            g.play(seconds=2.0)
            doe = next(n for n, t in w.things.items() if t.key.startswith("doe"))
            w.things[doe].health = 0.5 * g.server.combat.full_health(w.things[doe])
            g.play(seconds=1.5)
            assert bool(there(w.producer, B.NUMBERS)) == bleeds, words
            g.server.combat.strike(doe, 5000.0)
            g.play(seconds=2.0)
            assert bool(there(w.producer, B.NUMBERS)) == pools, words
            assert words or getattr(w, "blood_trail", None) is None


# --- the fish ------------------------------------------------------------------------------------------------------------------------
def test_every_fish_has_a_body():
    with Play(pole=False, bait=0, ALTA_FISH_SHOWN="1"):
        assert {"fish_" + key for key in F.SKINS} == set(fishing.data()["fish"])
        mine = F.own_numbers()
        assert len(mine) == 65 and min(mine.values()) >= F.FIRST and max(mine.values()) <= F.LAST and len(set(mine.values())) == 65
        alone = []
        for key in F.SKINS:
            spawn, told, clip = F.spawn_of("fish_" + key)
            state = spawn.ds["instances"][0]["state"]
            assert spawn.ds["instances"][0]["script"] == animals.AGENT
            assert script_state.fitting_values(state, animals.AGENT) == {**state.get("start_values", {}), **state["var_values"]}, key
            assert set(state["var_values"]) >= {animals.MESH, animals.GRAPH, animals.SCALE, 12} and animals.HIT_VOLUMES not in state["var_values"]
            assert len(told) <= 3 and all(mine.get(p) in told or p not in mine for p in F.parts("fish_" + key)[:3])
            assert "Catch_P4" in clip
            if not told:
                alone.append(key)
        print("need no number of ours:", alone)
        assert {"widow_rockfish", "smallmouth_bass", "starry_flounder_flatfish"} <= set(alone)
    paths = "/home/user/Project-1/emulator_out/swarm5/hudbars/allpaths.txt"
    if os.path.exists(paths):                                     # the game's own list of files
        files = {"/Game/" + line.strip().split("Content/", 1)[1][:-7] for line in open(paths, encoding="utf-8") if line.strip().endswith(".uasset") and "Content/" in line}
        missing = {p for key in F.SKINS for p in F.parts(key) if p.rsplit(".", 1)[0] not in files}
        assert not missing, missing


def test_it_is_held_up_and_goes():
    with Play(ALTA_FISH_SHOWN="1") as p:
        prod, seen = p.world.producer, []
        real = F._now.show
        F._now.show = lambda key: seen.append((key, real(key))) or seen[-1][1]
        things = len(p.world.things)
        p.catch()
        assert seen and seen[-1][0].startswith("fish_"), seen
        p.g.play(seconds=6.0)
        assert not there(prod, F.NUMBERS) and not any(F.FIRST <= n <= F.LAST for n in P.ANNOUNCED)
        for key in ("fish_white_sturgeon", "fish_widow_rockfish"):
            known(prod)
            number = real(key)
            told = {n for n in P.ANNOUNCED if F.FIRST <= n <= F.LAST}
            assert len(told) == (3 if "sturgeon" in key else 0)
            p.g.play(seconds=1.0)
            e, eye = prod.entities[number], p.world.player.position
            assert 60 < math.dist(e.position[:2], eye[:2]) < 90
            frame = prod.frame_index
            print(key, sum(b(frame).num_bits for b in e.bucket_payloads.values()), "bits in every message")
            p.g.play(seconds=1.5)
            assert number in prod.entities and not e.leaving
            p.g.play(seconds=1.5)
            assert number not in prod.entities or e.leaving
            p.g.play(seconds=1.5)
            assert not any(F.FIRST <= n <= F.LAST for n in P.ANNOUNCED) and len(p.world.things) >= things
        known(prod)
        first = real("fish_white_sturgeon")                       # two right after each other: the numbers of the second stay
        p.g.play(seconds=0.3)
        assert real("fish_white_sturgeon") != first
        p.g.play(seconds=1.5)
        assert {n for n in P.ANNOUNCED if F.FIRST <= n <= F.LAST} == set(F._now.told) and F._now.told
        p.g.play(seconds=4.0)
        p.well()


def test_off_no_fish():
    with Play(pole=False, bait=0) as p:
        assert F._now is None
        from ds.world import events
        events.tell("fish", item="fish_widow_rockfish", fish=True, count=1, length=5.0)
        assert not there(p.world.producer, F.NUMBERS)


if __name__ == "__main__":
    asked = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not asked or any(a in name for a in asked)):
            test()
            print("ok", name)
    print("ALL OK")
