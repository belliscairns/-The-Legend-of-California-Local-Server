"""A calm bandit goes his rounds between the houses, and notices who comes near him (bug 58, "bandit just standing still there with torch, only when
close tried to use bow"). Offline. Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_bandit_idle.py [names]"""
import math
import os
import random
import sys
from collections import Counter
from types import SimpleNamespace as N

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import bandit_routes as R, patrol, place_ground as P, settlement_ground as G      # noqa: E402
from tests.support import env, run                                                             # noqa: E402
from test_bandit_fight import FRAME, OPEN, Fight                                               # noqa: E402
from test_combat import at_ease                                                                # noqa: E402

YARD = (-311_647.5, -243_883.5)                          # the Frontier Lumber Co. of the bug note
STANDS = (-312_900.0, -239_900.0, 8_265.0)               # where the owner took a chest while the man with the torch stood 17 m away
PLACES = dict(ALTA_TOWNSFOLK="1", ALTA_OUTPOSTS="1", ALTA_HIDEOUTS="1", ALTA_OUTLANDER_PLACES="1", ALTA_BANDITS="1", ALTA_BANDITS_WALK="1",
              ALTA_BANDITS_FIGHT="1", ALTA_BANDIT_CAMPS="1", ALTA_PLACE_WALLS="1", ALTA_PLACE_GROUND="1", ALTA_GROUND_SPOTS="1",
              ALTA_TRUE_GROUND="1", ALTA_COVER="1", ALTA_GUARDS_NEAR="1", ALTA_SPAWNS="")


def ground(*walls):
    """Flat land with boxes on it: (x0, y0, x1, y1)."""
    return N(usable=lambda x, y: not any(a <= x <= c and b <= y <= d for a, b, c, d in walls))


def test_a_way_round_the_houses():
    """Two walls that one corner does not get round: until now he stayed where he was."""
    moves = patrol.moves_of("bow")
    land = ground((800, -2_000, 1_000, 600), (1_800, -600, 2_000, 2_000), (-600, -400, 2_600, -300))
    way, lost = R.find(0.0, moves, (0.0, 0.0), 90.0, [(2_800.0, 0.0)], [], land, 1.0)
    assert way is not None and not lost and R.free(way, [], land)
    assert math.dist(way.b, (2_800.0, 0.0)) <= 0.51 * moves["walk"]["travel"] + R.BESIDE * R.METRE, way.b
    shut = ground((800, -9_000, 1_000, 9_000))
    way, lost = R.find(0.0, moves, (0.0, 0.0), 90.0, [(2_800.0, 0.0)], [], shut, 1.0)
    assert way is None and lost == 1, "no way through a wall"


def test_as_far_as_there_is_room():
    """The net of 1 m knows a way, but it slips past a thin fence that he does not: he goes as far as he can, not nowhere."""
    moves, land = patrol.moves_of("bow"), ground((1_510, -9_000, 1_590, 9_000))
    way, lost = R.find(0.0, moves, (0.0, 0.0), 0.0, [(3_000.0, 0.0)], [], land, 1.0)
    assert way is not None and way.cut and not lost and R.free(way, [], land), (way, lost)
    assert 1_000.0 < way.b[0] < 1_510.0 and way.seconds > 0


def test_no_look_for_a_way_holds_up_the_world():
    """Behind a wall without an end nothing is found, and that takes many points; he looks at them a little at a time and stands on meanwhile."""
    asked, spots = [0], [(1_000.0 * k, 3_000.0, 95.0) for k in range(20)]

    def usable(x, y):
        asked[0] += 1
        return not 800 <= x <= 1_000
    land = N(usable=usable)
    looks = R.finding(0.0, patrol.moves_of("bow"), (0.0, 0.0), 0.0, [(2_800.0, 0.0), (0.0, -6_000.0)], spots, land, 1.0)
    most, steps = 0, 0
    while True:
        asked[0] = 0
        try:
            next(looks)
        except StopIteration as found:
            way, lost, _ = found.value
            break
        finally:
            most, steps = max(most, asked[0]), steps + 1
    print("   ", steps, "steps,", most, "questions to the ground at most in one")
    assert way is not None and lost == [(2_800.0, 0.0)] and steps > 20 and most < 1_500
    way = None

    def plan(errand, start, here, yaw):
        nonlocal way
        if way is not None:
            return None
        way, *_ = yield from R.finding(start, errand.moves, here, yaw, [(0.0, -6_000.0)], [], ground((0, -2_000, 9_000, -1_000)), 1.0)
        return way
    errand = R.Errand("patrol", plan, patrol.moves_of("bow"), (0.0, 0.0, 0.0), 0.0, 0, OnFlat(), lambda: [], 1.0, 1, 7.0)
    share = [errand.at(f)[3] * errand.moves["idle"]["seconds"] for f in range(12)]
    assert all(b > a for a, b in zip(share, share[1:])), "one clip that goes on while he looks"
    for f in range(12, 600):
        errand.at(f)
    assert way in errand.steps and way.start > 0.3 and errand._seconds(600) > way.start, "and then he goes"


class OnFlat:
    def __call__(self, x, y):
        return 0.0

    def usable(self, x, y):
        return True


ROUNDS = "LumberYard", "HillTown", "Hacienda", "Mission", "Farmhouse", "PoultryHouse", "Shipyard", "RailwayOffice"


def test_the_rounds_of_other_strongholds():
    """The men of the patrols of eight places for 100 s each. Before, MEASURED with one place of each kind: 7 % of the time on their way."""
    from ds.world import bandit_camps as C, townsfolk as T
    from ds.world.npc import FRAME_SECONDS
    from test_place_men import ON, guards, places
    with env(**ON):
        land, shares, real = G.ground(), {}, G.ground().usable
        asked, most = [0], 0

        def usable(x, y):
            asked[0] += 1
            return real(x, y)
        for kind in ROUNDS:
            place, row = next(iter(places(None, (kind,)))), T.layouts()[kind]
            men = guards(place)
            spots = [T._turned(place, *spot)[0] for what in ("patrol", "nodes", "posts") for spot in row.get(what, ())]
            for n, spot in enumerate(row.get("patrol", ())[:4]):
                own = T._turned(place, *spot)[0]
                man = min(men, key=lambda p: math.dist(p.at[:2], own[:2]))
                rng = random.Random(n)
                life = N(them=N(land=land), rng=rng, no_route={}, world=N(clock=0.0))
                points = [p for p in C.CampLife._stops(life, own, spots, place.at) if land.usable(*p)]
                if abs(man.at[2] - land(*man.at[:2])) > patrol.OFF_THE_GROUND or not land.usable(*man.at[:2]) or len(points) < 2:
                    continue                             # he sits on a roof
                near = [(*p.at[:2], patrol.CLEAR) for p in men if p is not man and math.dist(p.at[:2], man.at[:2]) < 5_000.0]
                route, at, yaw, errand, walks, looks = C.Route(points, False, 0, rng), man.at, man.yaw, None, 0, 0
                land.usable = usable
                try:
                    for frame in range(6, round(100 / FRAME_SECONDS), 6):
                        life.world.clock, asked[0], looks = frame * FRAME_SECONDS, 0, looks + 1
                        if errand is None and life.no_route.get(1, 0.0) <= life.world.clock:
                            errand = R.Errand("patrol", route.plan(life, N(thing=N(number=1))), patrol.moves_of("bow"), at, yaw, frame, land,
                                              lambda: near, 1.0, n)
                        if errand is not None:
                            at, yaw, _, _ = errand.at(frame)
                            walks, most = walks + (not errand.standing()), max(most, asked[0])
                            errand = None if errand.done else errand
                finally:
                    del land.usable
                shares.setdefault(kind, []).append(round(walks / looks, 2))
        every = [one for row in shares.values() for one in row]
        print("   on their way:", shares, "- questions to the ground at most at a time:", most)
        assert len(every) >= 15 and sum(every) / len(every) > 0.7 and sum(one < 0.1 for one in every) <= 0.15 * len(every)
        assert most < 2_500, "about 0.05 s at 20 microseconds each"


def test_somebody_stands_at_the_goal():
    """The points of a patrol are the posts of others: he comes as near as he can."""
    moves, spots = patrol.moves_of("bow"), [(3_000.0, 0.0, 95.0)]
    way, lost = R.find(0.0, moves, (0.0, 0.0), 0.0, [(3_000.0, 0.0)], spots, ground(), 1.0)
    assert way is not None and not lost and 95.0 <= math.dist(way.b, (3_000.0, 0.0)) < 800.0


def test_the_patrol_of_the_lumber_yard():
    """The whole server at the place of the bug note. Before, MEASURED in eight runs: they walked 0.31 to 0.46 of the time in
    the mean, their strolls between two tries of a round among it; now 0.84 to 0.97."""
    from tests.test_trade_play import Started
    with Started(**PLACES) as g:
        w, them = g.server.world, g.server.combat.bandits
        w.room_bits, walks, all_ = None, Counter(), Counter()
        life = them.camp_life
        for _ in range(4 * 60):
            w.player.position, w.reports, them.peace_until = STANDS, max(1, w.reports), 1e9
            g.play(seconds=0.25)
            for number, mind in them.minds.items():
                stroll = mind.thing.entity.stance.stroll
                if number in life.routes and stroll is not None:
                    all_[number] += 1
                    walks[number] += isinstance(stroll.steps[-1], patrol._Walk)
        shares = sorted(walks[n] / all_[n] for n in all_ if all_[n] > 100)
        print("   share of a minute in which each man of the patrol walks:", *("%.2f" % s for s in shares))
        assert len(shares) >= 2 and sum(shares) / len(shares) > 0.65, shares
        assert not g.server.world_errors


def come(f, start, speed, seconds, way="Stand", stop=600.0):
    """The player comes along x towards the man, until `stop` from him. -> seconds until he is roused, or None."""
    f.combat.anim.movement, f.combat.anim.sprinting = way, way == "Sprint"
    f.go(FRAME)
    mind, x, began = f.mind(), start, f.world.clock
    for n in range(round(seconds / FRAME)):
        if f.men[0].place[0] - x > stop:
            x += speed * FRAME
        f.me = f.world.player.position = (x, OPEN[1], f.ground(x, OPEN[1]))
        f.combat._ahead = [0.0, 0.0]
        if n % 6 == 0:
            f.world.reports += 1
            f.world.reported_at = f.world.clock
        f.go(FRAME)
        if mind.alert:
            return f.world.clock - began
    return None


def test_steps_behind_him():
    """READ DR_Footsteps and DR_AIHumanoidPerception 21, 22: he hears who comes within 10 m, and looks there."""
    with at_ease():
        def man():
            return Fight(OPEN, ("bandit_bow", 1_500, 0, 0))     # he looks away from the player
        far = OPEN[0] - 1_500
        runs, creeps, stands = come(man(), far + 1_500, 300.0, 8.0, "Sprint", 100.0), come(man(), far, 250.0, 14.0, "Crouch", 500.0), \
            come(man(), OPEN[0] + 1_000, 0.0, 10.0)
        print("   who sprints up behind him is heard after", runs, "s; who creeps:", creeps, "; who stands:", stands)
        assert runs is not None and creeps is None and stands is None
        f = man()
        come(f, far + 1_500, 300.0, 8.0, "Sprint", 100.0)
        assert f.mind().phase == "look" and f.mind().there is not None, "he looks there; he fights when he sees him"
        f.world.health.current = f.world.health.maximum = 1e6
        f.go(3.0)
        assert f.mind().phase == "fight"


def test_who_is_beside_him():
    """READ state 19: within 6 m and 80 degrees four times as quickly as at the edge of his sight; straight ahead in a quarter of a second."""
    with at_ease():
        after = {}
        for name, x, yaw in (("beside", 500, 120.0), ("ahead", 1_500, 180.0), ("far aside", 2_500, 120.0)):
            f = Fight(OPEN, ("bandit_bow", x, 0, yaw))
            f.them.walks = False
            f.go(FRAME)
            began = f.world.clock
            while not f.mind().alert and f.world.clock - began < 4.0:
                f.go(FRAME)
            after[name] = f.world.clock - began
        print("   noticed after", {k: round(v, 2) for k, v in after.items()})
        assert after["beside"] < 0.5 and after["ahead"] < 0.35 and 1.3 < after["far aside"] < 1.8


def test_two_in_one_house():
    """The pictures of the places show roofs, not rooms: a man on the floor of the mill did not see who stood before him. With the real walls
    of the place (true_walls.py, ALTA_PLACE_WALLS with its data file) the pictures are not asked there at all, and the walls answer."""
    from ds.world import true_walls
    man, places = (-311_918.0, -240_147.0, 8_534.0 + 160.0), {k: v for k, v in PLACES.items() if k != "ALTA_SPAWNS"}
    beside = man[0] + 450.0, man[1] + 100.0, man[2]
    below, outside = (beside[0], beside[1], man[2] - 350.0), (man[0], man[1] - 2_500.0, man[2] - 300.0)
    with env(**{**places, "ALTA_PLACE_WALLS": "0"}):     # the guesses, where the real walls are not known
        land = G.ground()
        assert P.shut_in(land, *man[:2]) is False
        assert not P.between(land, man, beside), "on one floor, 4.6 m away"
        assert P.between(land, man, (man[0] + 1_000.0, man[1], man[2])), "10 m away: there may be walls"
        assert P.between(land, man, below), "on another floor"
        assert P.between(land, man, outside), "outside"
    with env(**places):
        land = G.ground()
        if true_walls.whole(man, beside):                # the real walls: nothing is guessed in this place
            assert not P.between(land, man, beside) and true_walls.meets(man, beside) is None, "on one floor, 4.6 m away"
            assert true_walls.meets(man, below) is not None, "on another floor"
            assert true_walls.meets(man, outside) is not None, "outside"


if __name__ == "__main__":
    run(globals())
