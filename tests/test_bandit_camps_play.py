"""ALTA_BANDIT_CAMPS, ALTA_BANDIT_TACTICS and ALTA_BANDIT_LIGHTS with the whole server and the settings of run_everything.bat.
Run: PYTHONPATH=. python tests/test_bandit_camps_play.py [names]"""
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ds.world import bandit_camps as K, outlanders, townsfolk  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_camps import ON, camps, den, go, guards, kill, started  # noqa: E402

BOTH = {"ALTA_BANDIT_CAMPS": "1", "ALTA_BANDIT_TACTICS": "1", "ALTA_DOOR_FOLK": "1", "ALTA_ZONE_ANIMALS": "0"}


def kinds(g):
    return [getattr(getattr(m.thing.entity.stance, "stroll", None), "kind", "") for m in g.server.combat.bandits.minds.values()]


def test_patrol_in_a_stronghold():
    with started(**BOTH) as g:
        w, folk = g.server.world, g.server.world.townsfolk
        rows = townsfolk.layouts()
        x, y = w.player.position[:2]
        places = sorted((p for p in folk.outposts.places if p.source == "read" and p.what != "outpost" and rows.get(p.kind, {}).get("patrol")
                         and rows[p.kind]["size"] in ("medium", "small")), key=lambda p: math.dist(p.at[:2], (x, y)))
        on = 0
        for place in places[:8]:
            go(g, place.at[0] + 9_000, place.at[1], 1.0)
            g.play(seconds=25.0)
            life = g.server.combat.bandits.camp_life
            here = {p.number for p in guards(folk, place.key) if p.number}
            routes = [r for n, r in life.routes.items() if n in here]
            print(f"  {place.name} ({place.kind}): {len(here)} men, {len(routes)} on patrol past {[len(r.points) for r in routes]} points")
            on += len(routes)
        assert on >= 3 and not g.server.world_errors


def test_ambush_and_cost():
    with started(**{**BOTH, "ALTA_BANDIT_CAMPS": "1,sure"}) as g:
        assert not K.words() - set(K.WORDS)
    with started(**{**BOTH, "ALTA_BANDIT_CAMPS": "patrol,bodies,reinforce,stand,poi,sure"}) as g:
        w, folk = g.server.world, g.server.world.townsfolk
        place = next(p for p in sorted(folk.outposts.places, key=lambda p: math.dist(p.at[:2], w.player.position[:2]))
                     if p.source == "read" and p.what != "outpost" and (outlanders.tier(p) or 1) == 2
                     and townsfolk.layouts().get(p.kind, {}).get("size") == "micro" and len(townsfolk.posts_of(p, None)) >= 2)
        life = g.server.combat.bandits.camp_life
        w.health.maximum = 1e6
        for _ in range(45):
            w.health.current = 1e6
            w.player_moved((place.at[0] + 900, place.at[1], place.at[2]))
            g.play(seconds=1.0)
            if life.groups:
                break
        assert life.groups, life.visits
        men = list(life.groups[0].men)
        steps, begun = 0, time.process_time()
        for _ in range(10):
            w.health.current = 1e6
            g.play(seconds=1.0)
            steps += 62
        spent = 1000 * (time.process_time() - begun) / steps
        alert = sum(m.alert for m in g.server.combat.bandits.minds.values())
        print(f"  {place.name}: {len(men)} more came, {alert} of {len(g.server.combat.bandits.minds)} men fight, {spent:.1f} ms for a step of the whole server")
        assert alert >= 2 and spent < 16
        assert not g.server.world_errors and not g.server.combat.bandits._faults


def test_a_camp_with_reinforcements():
    with started(**{**BOTH, "ALTA_BANDIT_CAMPS": "reinforce,sure", "ALTA_CAMP_HERE": "loggers"}) as g:
        w, c = g.server.world, camps(g)
        c.land.tier = lambda x, y: 2
        g.play(seconds=6.0)
        camp = c.camp
        assert camp and camp.tier == 2
        w.health.maximum = w.health.current = 1e6
        first = list(camp.men)
        go(g, camp.middle[0] + 1_000, camp.middle[1], 1.0)
        w.health.current = 1e6
        for n in first:
            kill(g, n)
        for _ in range(14):
            w.health.current = 1e6
            g.play(seconds=1.0)
        assert len(camp.men) > len(first) and not camp.over
        for n in camp.men[len(first):]:
            if n in w.things and n not in g.server.combat.dead:
                kill(g, n)
        g.play(seconds=2.0)
        assert camp.over
        go(g, camp.middle[0] + 30_000, camp.middle[1], 3.0)
        assert not any(n in w.things for n in camp.men) and not g.server.world_errors


def test_the_quiet_time_is_saved():
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    more = {k: v for k, v in ON.items() if k not in ("ALTA_SPAWNS", "ALTA_LOOT")}
    more.update(ALTA_SAVE_WORLD="1", **BOTH)
    with Clock() as clock:
        v = One("quiet", clock, **more).join(seconds=2.0)
        life = v.s.combat.bandits.camp_life
        assert life.quiet == 0.0
        life.quiet = 1_234.0
        v.leave()
        w = One("quiet", clock, **more).join(seconds=2.0)
        again = w.s.combat.bandits.camp_life
        assert again is not life and 1_200 < again.quiet <= 1_234.0, again.quiet
        w.leave()
        more.pop("ALTA_BANDIT_CAMPS")                    # switched off: the file is read as ever
        u = One("quiet", clock, **more).join(seconds=1.0)
        assert not hasattr(u.s.combat.bandits, "camp_life") and not u.s.world_errors
        u.leave()


def test_a_kept_world_and_a_second_join():
    with started(ALTA_WORLD_START="1", **BOTH) as g:
        s, w = g.server, g.server.world
        place = den(w.townsfolk, 1)
        go(g, place.at[0], place.at[1], 4.0, place.at[2])
        life = s.combat.bandits.camp_life
        life.quiet = 500.0
        s.end_join()
        s.combat.bandits.joined()
        from ds.world import progression
        progression.from_env(s)
        assert s.combat.bandits.camp_life is life and 400 < life.quiet <= 500
        g.play(seconds=2.0)
        assert not s.combat.bandits._faults


def test_lights_in_a_stronghold():
    """With everything else, and what the server really sends to a game that has the men already."""
    from ds.world import bandit_lights as L, habitat
    with started(**BOTH, ALTA_BANDIT_LIGHTS="1") as g:
        w, folk = g.server.world, g.server.world.townsfolk
        while not habitat.sky(habitat.now(w)).night or habitat.sky(habitat.now(w)).left < 300:
            w.day_shift = getattr(w, "day_shift", 0.0) + 60.0
        lights = g.server.combat.bandits.lights
        place = min((p for p in folk.outposts.places if p.source == "read" and p.what != "outpost" and townsfolk.layouts().get(p.kind, {}).get("size") == "medium"),
                    key=lambda p: math.dist(p.at[:2], w.player.position[:2]))
        go(g, place.at[0] + 6_000, place.at[1], 1.0)
        most = 0
        for _ in range(12):
            g.play(seconds=3.0)
            most = max(most, len(lights.lit))
        print(f"  {place.name}: up to {most} lights, {len(g.server.combat.bandits.minds)} men")
        assert most >= 2 and not lights.bad and not g.server.world_errors and not g.server.combat.bandits._faults
        number = next(iter(lights.lit))
        lit = w.things[number].entity
        assert [r["script"] for r in lit.ds_instances].count(L.SCRIPT) == 1
        kill(g, number)
        g.play(seconds=1.0)
        assert number not in lights.lit and not g.server.world_errors


if __name__ == "__main__":
    run(globals())
