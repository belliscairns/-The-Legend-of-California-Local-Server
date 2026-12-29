"""Animals and camps keep out of settlements; what stands in a camp. Standalone: python tests/test_settled.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import camp_scenery as C, encounters, settled as S, terrain  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

ON = {"ALTA_OUTPOSTS": "1", "ALTA_TOWNSFOLK": "1"}


def test_out_of_the_houses():
    with Started(ALTA_WILDLIFE="doe*150", **ON) as g:          # many: the normal four are seldom in sight
        land = S.wilds(terrain.land())
        shop, farm = (-313200.0, -130800.0), (-257862.4, -220641.8)
        assert land is not terrain.land() and not land.usable(*shop) and not land.usable(*farm)
        assert land(*shop) == terrain.land()(*shop) and land.settled.no_camp(farm[0] + 9_000, farm[1])
        g.server.world.player_moved((*shop, 2300.0))
        g.play(seconds=20.0)
        wild = g.server.world.life.interest.numbers
        at = [r.where(g.server.world.clock)[0][:2] for r in wild]
        assert at and not any(land.settled.animals_stay_out(*p) for p in at), "not one among the houses"
        assert not g.faults.lines, g.faults.lines


def test_off_without_the_switch():
    with Started():
        assert S.wilds(terrain.land()) is terrain.land() and not C.wanted()


def test_a_camp_has_its_tents():
    for name in C.CAMPS:
        with Started(ALTA_ZONES="1", ALTA_WILDLIFE="0", ALTA_ZONE_ANIMALS="0", ALTA_CAMP_SCENERY="1", ALTA_CAMP_HERE=name, **ON) as g:
            w = g.server.world
            g.play(seconds=4.0)
            camps = next(m for m in w.life.managers if isinstance(m, encounters.Camps))
            assert camps.camp and camps.camp.name == name and len(camps.camp.scenery) >= 3, (name, g.faults.lines)
            kinds = [w.things[n].key for n in camps.camp.scenery]
            assert C.KEY in kinds and not g.faults.lines and not g.server.world_errors, g.faults.lines
            gone = camps.camp.scenery
            w.player_moved((w.start[0] + 60_000, w.start[1] - 60_000, 3000.0))
            g.play(seconds=2.0)
            assert not any(n in w.things for n in gone), "left behind, all of it goes"


def test_the_numbers_of_the_camps():
    """A layout or a mesh with a wrong number would crash the game: every one is that of the game's own dictionary."""
    from ds.world import people
    folder = "/Game/Alta/Gameplay/WorldObjects/Vignette/Levels/APM_Vignette_"
    names = {"camp site": "Campsite", "moonshiners": "Moonshine", "loggers": "LoggingCamp", "trappers": "AnimalTrappers",
             "target practice": "TargetPractice"}
    assert set(names) == set(C.CAMPS)
    for camp, leaf in names.items():
        assert C.CAMPS[camp][0] == people.number_of(f"{folder}{leaf}.APM_Vignette_{leaf}"), camp
        assert {row[0] for row in C.CAMPS[camp][2]} <= {C.FIRE, C.TENT, C.TENT_CLOSED, C.TENT_OPEN}, camp


def test_one_piece_alone():
    with Started(ALTA_ZONES="1", ALTA_WILDLIFE="0", ALTA_ZONE_ANIMALS="0", ALTA_CAMP_SCENERY="one", ALTA_CAMP_HERE="camp site", **ON) as g:
        w = g.server.world
        g.play(seconds=4.0)
        camps = next(m for m in w.life.managers if isinstance(m, encounters.Camps))
        assert [w.things[n].key for n in camps.camp.scenery] == [C.KEY] and not g.faults.lines, g.faults.lines


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
