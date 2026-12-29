"""Which regions of the map are hatched (ds/world/map_land.py: ALTA_MAP_LAND). Offline: no game.
Standalone: `python tests/test_map_land.py [part of a name]`."""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import lawless, map_land as L, map_places as M, producer  # noqa: E402
from tests.test_map_places import START, Run, fresh, values  # noqa: E402


def started(**now):
    os.environ.pop(L.SWITCH, None)
    L._warned.clear()
    ds, world, known = fresh(ALTA_MAP_PLACES="tiers", **now)
    return ds, world, known, M.joined(ds)


def shown(world) -> dict:
    """{number: (danger's asset, its regions)} of the outlines in the game."""
    out = {}
    for number, entity in world.producer.entities.items():
        if number in M.OUTLINE_IDS.values() and not entity.leaving:
            said = values(entity, M.OUTLINE)
            out[number] = (said[1].netid, tuple(int(r) for r in said[0].items))
    return out


def land(world, regions):
    """Lawless land as lawless.now() gives it."""
    part = SimpleNamespace(regions={r: None for r in regions})
    real, lawless.now = lawless.now, lambda: part
    return lambda: setattr(lawless, "now", real)


def test_off_keeps_the_last_24_of_a_danger():
    for now in ({}, {"ALTA_MAP_LAND": "0"}, {"ALTA_MAP_LAND": "nonsense"}):
        _, world, known, made = started(**now)
        known.regions[:] = made.regions.all
        Run(SimpleNamespace(world=world)).go(6)
        for tier, number in M.OUTLINE_IDS.items():
            assert shown(world)[number] == (M.TIERS[tier], tuple(r for r in made.regions.all if made.regions.tiers[r] == tier)[-24:])
        assert len(shown(world)) == 4
    print("off: as before: OK")


def test_hatch_only_lawless_land():
    _, world, known, made = started(ALTA_MAP_LAND="hatch")
    mine = made.regions.all[::6]
    back = land(world, mine)
    try:
        known.regions[:] = made.regions.all[:60]
        Run(SimpleNamespace(world=world)).go(6)
        said = {r: tier for tier, rows in shown(world).values() for r in rows}
        assert said == {r: M.TIERS[made.regions.tiers[r]] for r in mine if r in known.regions}, said
    finally:
        back()
    _, world, known, made = started(ALTA_MAP_LAND="hatch")
    known.regions[:] = made.regions.all
    Run(SimpleNamespace(world=world)).go(6)              # no lawless land: as before
    assert sorted(len(rows) for _, rows in shown(world).values()) == [8, 21, 24, 24]
    print("hatch: lawless land alone, and only what was found: OK")


if __name__ == "__main__":
    from tests.support import run
    run(globals(), sort=False, end="all passed")
