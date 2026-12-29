"""The wild animals over a restart (ds/world/animals_kept.py). Standalone: python tests/test_animals_kept.py [name]"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import animals_kept as K, birds, predators  # noqa: E402
from test_open_faults import Clock, One  # noqa: E402

LAND = {"ALTA_ZONES": "1", "ALTA_ZONE_CAMPS": "0", "ALTA_SMALL_GAME": "1", "ALTA_ANIMAL_ATTACK": "1", "ALTA_LOOT": "", "ALTA_SPAWNS": ""}
TABLES = {**LAND, "ALTA_ZONES": "0", "ALTA_WILDLIFE": "1", "ALTA_ANIMAL_LANDS": "1", "ALTA_HERD_SHARE": "1"}


def those(v):
    """{recipe and place: health} of everybody who is kept"""
    return {(r[1], r[2], r[3]): r[5] for r in K.dump(v.world.life)["animals"]}


def near(a, b):
    """How many of a are in b, less than 60 m away: they have walked about since."""
    left, n = dict(b), 0
    for key, x, y in a:
        found = min((k for k in left if k[0] == key), key=lambda k: math.dist(k[1:], (x, y)), default=None)
        if found is not None and math.dist(found[1:], (x, y)) < 6_000:
            n += 1
            del left[found]
    return n


def test_they_are_there_again():
    for name, land in (("zones", LAND), ("tables", TABLES)):
        for on, start in (("1", "0"), ("1", "1"), ("0", "0")):
            called = f"wild{name}{on}{start}"
            with Clock() as clock:
                v = One(called, clock, **{**land, "ALTA_ANIMALS_KEPT": on, "ALTA_WORLD_START": start, "ALTA_WORLD_SEED": "5"}).join(seconds=5.0)
                x, y, z = v.world.player.position
                v.play((x + 25_000.0, y, z), 3.0)        # so that the ones here are not simply dealt again by the same seed
                life = v.world.life
                hurt = next(r for p in K.populations(life) for r in p.members if r.health and predators.nature_of(r.mover.creature) is None
                            and not isinstance(r.mover, birds.Bird) and r not in life.interest.numbers)
                hurt.health = 7.5
                before = those(v)
                assert len(before) >= 5, before
                v.leave()
                kept = v.file["world"]["parts"].get("animals")
                assert (kept is not None) == (on == "1")
                w = One(called, clock, **{**land, "ALTA_ANIMALS_KEPT": on, "ALTA_WORLD_START": start, "ALTA_WORLD_SEED": "5"}).join(seconds=5.0)
                after = those(w)
                same = near(before, after)
                print(called, len(before), "before,", len(after), "after,", same, "the same")
                wounded = [k for k, h in after.items() if h == 7.5]
                if on == "0":
                    assert not wounded and same < len(before) / 2, (before, after)
                    continue
                at = w.world.player.position[:2]
                gone = [k for k in before if "wolf" in k[0] or "bear" in k[0] or "coyote" in k[0] or "boar" in k[0]]
                assert same >= len(before) - len(gone) and len(wounded) == 1 and wounded[0][0] == hurt.spawn.recipe, (before, after)
                assert all(math.dist(r.where(w.world.life_clock)[0][:2], at) > K.SAFE - 3_000 for p in K.populations(w.world.life) for r in p.members
                           if predators.nature_of(r.mover.creature))
                many = len(after)
                w.leave()
                w.join(seconds=5.0)                      # a second join doubles nothing
                assert len(those(w)) <= many + 4 and sum(h == 7.5 for h in those(w).values()) == 1, (many, len(those(w)))
                assert not w.s.world_errors and not w.s.errors


def test_what_cannot_be_read():
    with Clock() as clock:
        v = One("odd", clock, **LAND, ALTA_ANIMALS_KEPT="1").join(seconds=5.0)
        life = v.world.life
        good, n = K.dump(life), len(K.populations(life)[0].members)
        x, y = v.world.player.position[:2]
        for saved in (None, 3, {}, {**good, "seed": "another"}, {**good, "managers": 99}):          # an older file, another world
            life.animals_read, life.animals_to_come = False, None
            K.load(life, saved)
            assert life.animals_to_come is None
        life.animals_read = False
        K.load(life, {**good, "animals": [["x"], [0, "no_such_animal", x, y, 0, 5, 0, 0], [0, "doe", math.nan, y, 0, 5, 0, 0], [99, "doe", x, y, 0, 5, 0, 0],
                                          [0, "deer_doe_tier1", x + 9e6, y, 0, 5, 0, 0], [0, "deer_doe_tier1", x, y, 0, -1, 0, 0]]})
        assert K.dump(life) is life.animals_to_come       # until it was put back the file stays as it is
        K.put_back(life)
        assert len(K.populations(life)[0].members) == n and life.animals_to_come is None
        assert not v.s.world_errors


def test_off_nothing_is_written():
    with Clock() as clock:
        v = One("off", clock, **LAND).join(seconds=5.0)
        v.leave()
        assert "animals" not in v.file["world"]["parts"]


if __name__ == "__main__":
    asked = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not asked or any(a in name for a in asked)):
            test()
            print("ok", name)
    print("ALL OK")
