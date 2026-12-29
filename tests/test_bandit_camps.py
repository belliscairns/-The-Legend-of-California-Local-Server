"""What bandits do at their camps while they are calm, and who comes (ds/world/bandit_camps.py, bandit_routes.py), over the real land.
Run: PYTHONPATH=. python tests/test_bandit_camps.py [names]"""
import math
import os
import random
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import bandit_camps as K, bandit_routes as R, encounters as E, patrol, people  # noqa: E402
from ds.world.life import Life  # noqa: E402
from support import run, with_env  # noqa: E402
from test_bandit_fight import FRAME, OPEN, Fight  # noqa: E402
from test_combat import at_ease  # noqa: E402


def camp_fight(words, *men, away=(0.0, -6_000.0), tier=2, name="camp site", seed=3, walks="1"):
    """The men of `men` are a camp round OPEN; the player stands `away` from it."""
    os.environ[K.SWITCH] = words
    os.environ["ALTA_BANDITS_WALK"] = walks
    f = Fight(OPEN, *men, seed=seed)
    f.them.walks = walks == "1"
    f.me = f.world.player.position = (OPEN[0] + away[0], OPEN[1] + away[1], f.ground(OPEN[0] + away[0], OPEN[1] + away[1]))
    f.combat._ahead = [0.0, 0.0]
    f.life = K.hang(f.them, random.Random(seed))
    f.world.life = f.world.life or Life(f.world)
    land = SimpleNamespace(ground=f.ground, marks=None, tier=lambda x, y: tier)
    f.camps = E.Camps(f.world, land, random.Random(seed))
    f.said = []
    f.camps.say = f.said.append
    f.camp = E.Camp(name, OPEN, tier, [t.number for t in f.men], None)
    f.camps.camp = f.camp
    f.camps.stand.append(f.camp)
    f.world.life.managers.append(f.camps)
    return f


def play(f, seconds, until=None):
    for _ in range(round(seconds * 4)):
        for thing in f.world.things.values():            # who came later is drawn as well: a man goes where his messages say
            if thing.number not in f.track and getattr(thing.entity, "stance", None) is not None:
                f.men.append(thing)
                f.track[thing.number] = []
        f.go(0.25)
        f.camps._look_after(f.world.clock, *f.world.player.position[:2])
        if until is not None and until():
            return True
    return until is None


def kill(f, number):
    thing = f.world.things[number]
    thing.health = 0.0
    f.combat._die(thing, "front")


def calm_feet(track):
    """No step longer than the walk is fast, no turn quicker than a turn on the spot."""
    return max((math.dist(a[0][:2], b[0][:2]) for a, b in zip(track, track[1:])), default=0.0)


def test_a_way_goes_where_it_should():
    moves = patrol.moves_of("pistol")
    rng = random.Random(4)
    for _ in range(200):
        goals = [(rng.uniform(-4000, 4000), rng.uniform(-4000, 4000)) for _ in range(3)]
        way = R.Way(0.0, moves, (0.0, 0.0), rng.uniform(-180, 180), goals, 1.0)
        line = [way.point(d)[0] for d in range(0, int(way.long), 20)]
        for goal in goals[:-1]:
            assert min(math.dist(goal, p) for p in line) < 60, "past every point"
        assert math.dist(way.point(way.long)[0], goals[-1]) < R.NEAR      # a point so near the one before is left out
        assert abs(way.far - way.long) <= 0.51 * moves["walk"]["travel"] or way.parts[1][1] == 1
        poses = [way.pose(k * FRAME) for k in range(0, int(way.seconds / FRAME))]
        assert max(math.dist(a[0], b[0]) for a, b in zip(poses, poses[1:])) < 2.0, "never faster than the clip"
        assert max(abs(R.apart(a[1], b[1])) for a, b in zip(poses, poses[1:])) < 2.0


def test_patrol():
    with at_ease():
        f = camp_fight("patrol", ("bandit_pistol_t2", 300, 0, 0), ("bandit_pistol_t2", -300, 200, 90), away=(0.0, -15_000.0))
        play(f, 240)
        on = [n for n in (0, 1) if getattr(f.men[n].entity.stance.stroll, "kind", "") == "patrol"]
        assert len(on) == 1, "one of the two"
        t, other = f.track[f.men[on[0]].number], f.track[f.men[1 - on[0]].number]
        from test_bandit_fight import far
        print(f"  the one on patrol went {far(t) / 100:.0f} m, the other {far(other) / 100:.0f} m")
        assert far(t) > 4_000 and calm_feet(t) < 2.0
        angles = {round(math.atan2(p[0][1] - OPEN[1], p[0][0] - OPEN[0]) / (math.pi / 4)) % 8 for p in t if math.dist(p[0][:2], OPEN) > 500}
        assert len(angles) >= 5, angles
        stood = sum(1 for a, b in zip(t, t[1:]) if math.dist(a[0][:2], b[0][:2]) < 1e-6) * FRAME
        assert 10 < stood < 160
        f.them.rouse(f.mind(on[0]), "is hit")
        assert f.men[on[0]].entity.stance.stroll is None, "he fights like the others"
        play(f, 1)
        assert f.mind(on[0]).phase
    print("one man walks round the camp, pauses, and leaves it when there is a fight: OK")


def test_one_man_stays():
    with at_ease():
        f = camp_fight("patrol", ("bandit_pistol_t2", 300, 0, 0), away=(0.0, -15_000.0))
        play(f, 60)
        assert not f.life.routes and type(f.men[0].entity.stance.stroll) is patrol.Stroll


def test_dead_man():
    with at_ease():
        f = camp_fight("bodies", ("bandit_pistol_t2", 0, 0, 0), ("bandit_pistol_t2", 1000, 0, 180), ("bandit_bow", 1200, 700, 180), away=(0.0, -15_000.0))
        play(f, 3)
        body, place = f.men[0].number, f.men[0].place
        kill(f, body)
        assert play(f, 60, lambda: f.life.studied.get(body) is not None)
        who = f.life.studied[body]
        f.track[who].clear()
        assert play(f, 60, lambda: getattr(f.world.things[who].entity.stance.stroll, "kind", "") != "body")
        near = min(math.dist(p[0][:2], place[:2]) for p in f.track[who])
        print(f"  he came as near as {near / 100:.1f} m")
        assert 90 < near < 390
        clip = people.clip_number(__import__("ds.world.bandit_moves", fromlist=["x"]).moves_of(f.them.minds[who].gun)["alert"]["clip"])
        looks = [p for p in f.track[who] if p[2] == clip]
        assert looks and abs(R.apart(R.toward(looks[-1][0], place), looks[-1][1])) < 5
        assert not any(m.alert for m in f.them.minds.values())
        assert list(f.life.studied.values()) == [who], "one for each dead man"
        play(f, 5)
        assert f.life.studied.get(body) == who and getattr(f.world.things[who].entity.stance.stroll, "kind", "") == ""


def test_dead_man_unseen():
    with at_ease():
        f = camp_fight("bodies", ("bandit_pistol_t2", 0, 0, 0), ("bandit_pistol_t2", 6000, 0, 180), away=(0.0, -15_000.0))
        play(f, 2)
        kill(f, f.men[0].number)
        play(f, 40)
        assert not f.life.studied


def test_reinforcements():
    with at_ease():
        f = camp_fight("reinforce,sure", ("bandit_pistol_t2", 0, 0, 0), ("bandit_pistol_t2", 400, 0, 180), away=(0.0, -3_000.0))
        f.world.health.current = f.world.health.maximum = 1e6
        play(f, 2)
        assert not f.life.coming
        for man in list(f.men):
            kill(f, man.number)
        assert play(f, 14, lambda: len(f.camp.men) > 2), "3 to 10 s"
        new = f.camp.men[2:]
        places = {n: f.world.things[n].place for n in new}
        assert 2 <= len(new) <= 3 and not f.said and not f.camp.over
        for p in places.values():
            assert math.dist(p[:2], f.me[:2]) >= K.RADIUS and math.dist(p[:2], OPEN) <= 2 * K.RADIUS + 1
        before = {n: math.dist(p[:2], f.me[:2]) for n, p in places.items()}
        play(f, 15)
        now = {n: math.dist(f.world.things[n].place[:2], f.me[:2]) for n in new}
        print("  they came from", [round(before[n] / 100) for n in new], "m to", [round(now[n] / 100) for n in new], "m in 15 s")
        assert all(f.them.minds[n].alert for n in new) and sum(before.values()) - sum(now.values()) > 300 * len(new), "they come"
        for n in list(new):
            kill(f, n)
        assert play(f, 5, lambda: f.said), "now it is over"
        play(f, 20)
        assert len(f.camp.men) == 2 + len(new), "once"


def test_no_reinforcements():
    with at_ease():
        for tier, words in ((1, "reinforce,sure"), (2, "reinforce")):
            f = camp_fight(words, ("bandit_pistol_t2", 0, 0, 0), ("bandit_pistol_t2", 400, 0, 180), tier=tier)
            f.life.rng.random = lambda: 0.5              # more than one in five
            play(f, 1)
            for man in f.men:
                kill(f, man.number)
            assert play(f, 3, lambda: f.said) and not f.life.coming and len(f.camp.men) == 2


def test_how_they_stand():
    with at_ease():
        f = camp_fight("stand", ("bandit_pistol_t2", 0, 0, 0))
        f.life._find_camps()
        places = f.camps._places(*OPEN, 3)
        f.camps._good = lambda x, y: f.ground.usable(x, y)
        out = f.life._facing(OPEN, places)
        assert len(out) == 3 and out != places
        for (x, y, z), yaw in out:
            assert math.dist((x, y), OPEN) <= K.RADIUS and abs(R.apart(yaw, R.toward((x, y), OPEN))) < 1e-6 and abs(z - f.ground(x, y)) < 1e-6
        assert all(math.dist(a[0][:2], b[0][:2]) >= K.APART for a in out for b in out if a is not b)


def test_ambush_in_a_camp():
    with at_ease():
        f = camp_fight("stand,sure", ("bandit_pistol_t2", 9_000, 9_000, 0), away=(0.0, -5_000.0))
        f.world.health.current = f.world.health.maximum = 1e6
        f.life._find_camps()
        f.camps.stand.clear()
        middle = (OPEN[0], OPEN[1])
        assert f.camps._build("camp site", middle, 2, f.camps._places(*OPEN, 3))
        camp = f.camps.camp
        assert camp.men == [] and f.life.waiting[camp] == 3
        play(f, 15)
        assert not camp.men and not camp.over and not f.said, "nobody comes, and nobody says that it is empty"
        f.me = f.world.player.position = (*OPEN, f.ground(*OPEN))
        f.combat._ahead = [0.0, 0.0]
        assert play(f, 12, lambda: camp.men) and len(camp.men) == 3
        assert all(math.dist(f.world.things[n].place[:2], OPEN) >= 1.5 * K.RADIUS for n in camp.men)
        play(f, 3)
        assert all(f.them.minds[n].alert for n in camp.men)


def folk_at(f, size="micro", tier=2):
    """A hideout with two men whose place is OPEN."""
    from ds.world import townsfolk
    kind = next(k for k, row in townsfolk.layouts().items() if row.get("size") == size and row.get("patrol"))
    place = SimpleNamespace(key="den", kind=kind, at=(*OPEN, f.ground(*OPEN)), yaw=0.0, tier=tier, what="bandits", source="read", name="Test Den", reach=2000.0)
    posts = []
    for man in f.men:
        post = townsfolk.Post("guard", "x", man.place, 0.0)
        post.number = man.number
        posts.append(post)
    f.world.townsfolk = SimpleNamespace(outposts=SimpleNamespace(places=[place]), posts={"den": posts})
    f.camps.stand.clear()
    return place


def test_ambush_at_a_hideout():
    with at_ease():
        f = camp_fight("poi,sure", ("bandit_pistol_t2", 0, 0, 0), ("bandit_pistol_t2", 400, 0, 180), away=(0.0, -9_000.0))
        f.world.health.current = f.world.health.maximum = 1e6
        folk_at(f)
        play(f, 20)
        assert f.life.visits["den"].event is None, "nothing while he is not there"
        f.me = f.world.player.position = (OPEN[0], OPEN[1] - 1_500, f.ground(OPEN[0], OPEN[1] - 1_500))
        f.combat._ahead = [0.0, 0.0]
        assert play(f, 40, lambda: f.life.groups), "5 s and then 3 to 20"
        group = f.life.groups[0]
        assert 2 <= len(group.men) <= 4
        play(f, 3)
        assert all(f.them.minds[n].alert for n in group.men if n in f.them.minds)
        men = list(group.men)
        f.me = f.world.player.position = (OPEN[0] + 30_000, OPEN[1], f.ground(OPEN[0] + 30_000, OPEN[1]))
        f.world.townsfolk.posts["den"].clear()
        play(f, 2)
        assert not any(n in f.world.things for n in men), "they go when he has left"
        assert not f.life.groups


def test_weights_and_quiet():
    with at_ease():
        f = camp_fight("poi", ("bandit_pistol_t2", 0, 0, 0))

        def share(size, tier):
            rows = [f.life._choose(size, tier) for _ in range(20_000)]
            return sum(bool(r) for r in rows) / len(rows), sum(bool(r) and (r[0] > 4 or r[1] > 1) for r in rows) / len(rows)
        assert share("micro", 1) == (0.0, 0.0)
        loud = share("micro", 3)
        play(f, 1)
        f.world.health.deaths += 1
        play(f, 1)
        assert 25 * 60 - 2 < f.life.quiet <= 35 * 60
        calm = share("micro", 3)
        print(f"  danger 3: an ambush in {100 * loud[0]:.1f} of 100 visits, large ones {100 * loud[1]:.1f}; after a death {100 * calm[0]:.1f} and {100 * calm[1]:.1f}")
        assert 0.0 < calm[1] < loud[1] * 0.75 and 0.03 < calm[0] < loud[0] < 0.09
        kept = f.life.dump()
        other = K.CampLife(f.them)
        other.load(kept)
        assert abs(other.quiet - f.life.quiet) < 0.1
        for bad in (None, {}, {"left": "x"}, {"left": 1e9}):
            other.load(bad)
        assert other.quiet <= K.QUIET[1]
        was, clock = f.life.quiet, f.world.clock
        play(f, 10)
        assert abs(was - f.life.quiet - (f.world.clock - clock)) < 0.1


def test_fire_and_target():
    with at_ease():
        f = camp_fight("idle", ("bandit_pistol_t2", 900, 0, 0), ("bandit_pistol_t2", -900, 200, 90), ("bandit_bow", 100, 900, 90), ("bandit_bow", 100, -900, 90),
                       away=(0.0, -15_000.0))
        things = len(f.world.things)
        play(f, 1)
        assert len(f.world.things) == things + 1 and f.camp in f.life.fires
        fire, most = f.life.fires[f.camp], 0
        for _ in range(240):
            play(f, 0.5)
            at_it = [m for m in f.men if getattr(m.entity.stance.stroll, "kind", "") == "fire"]
            most = max(most, len(at_it))
        assert 1 <= most <= K.SEATS, most
        assert any(min(math.dist(p[0][:2], fire) for p in f.track[m.number]) < 450 for m in f.men)
        f.camps.stand.clear()
        play(f, 1)
        assert len(f.world.things) == things, "the fire goes with the camp"
        f = camp_fight("idle", ("bandit_sapistol_t2", 200, 0, 0), ("bandit_breech_t2", -300, 200, 90), away=(0.0, -15_000.0), name="target practice")
        shots = []
        f.men[0].entity.gunfire = SimpleNamespace(fire=lambda *a: shots.append(a), due=lambda frame: False)
        play(f, 120)
        assert f.camp in f.life.targets, "a target stands there"
        assert len(shots) >= 3 and f.them.shots == 0, len(shots)
        assert all(1 <= rounds <= 6 for _, rounds, _, _ in shots)


def test_faction_walks():
    with at_ease():
        for name in K.FACTIONS:
            moves = K.faction_moves(name)
            assert moves and all(people.clip_number(c["clip"]) in K.IDS.values() for c in moves.values() if isinstance(c, dict)), name
        f = camp_fight("walks", ("bandit_pistol_t3", 0, 0, 0), ("bandit_pistol_t4", 1500, 0, 0), ("bandit_pistol_t2", 0, 1500, 0), ("bandit_carbine_t4", 0, -1500, 0),
                       away=(0.0, -15_000.0), tier=4)
        play(f, 60)
        own = [bool({p[2] for p in f.track[m.number]} & (set(K.IDS.values()) - {K.IDS["Patrol_Walk_Stop"]})) for m in f.men]
        assert own == [True, True, False, False], own
        assert all(calm_feet(f.track[m.number]) < 3.0 for m in f.men)


def test_off_is_as_before():
    def track(words):
        f = camp_fight(words, ("bandit_pistol_t2", 300, 0, 0), ("bandit_bow", -300, 200, 90), away=(0.0, -2_500.0))
        assert (f.life is None) == (not words) and hasattr(f.them, "camp_life") == bool(words)
        from ds.world import hooks
        assert words or not isinstance(f.them.step, hooks.Hooks) and not isinstance(f.camps._build, hooks.Hooks)
        f.go(20)
        return [f.track[m.number] for m in f.men]
    with at_ease():
        assert track("") == track("")
        os.environ[K.SWITCH] = "nonsense"
        assert not K.words()
        os.environ[K.SWITCH] = "1"
        assert K.words() == set(K.RULES)
        os.environ[K.SWITCH] = "sure"
        assert K.words() == {*K.RULES, "sure"}
        f = camp_fight("patrol", ("bandit_pistol_t2", 300, 0, 0), walks="")
        assert f.life is None, "needs ALTA_BANDITS_WALK"


def main():
    keep = {k: os.environ.get(k) for k in (K.SWITCH, "ALTA_BANDITS_WALK")}
    try:
        run(globals())
    finally:
        for k, v in keep.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


if __name__ == "__main__":
    main()
