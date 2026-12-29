"""Small scenes with animals (ds/world/animal_scenes.py) in the whole server, with the switches of run_everything.bat.
Standalone: python tests/test_animal_scenes.py [name]"""
import math
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import animal_scenes as S, birds, encounters as E, habitat, world_events as W  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

PLAIN = -300_000.0, -130_800.0
BASE = {"ALTA_SAVE": "0", "ALTA_OUTPOST_DEFENCE": "0", "ALTA_ZONE_ANIMALS": "0", "ALTA_ANIMAL_WAYS": "1", "ALTA_CARCASS_STAYS": "1"}


def started(words="1", **more):
    return Started(**{**switches(), **BASE, "ALTA_ANIMAL_SCENES": words, **more})


def go(g, x, y, seconds=0.5):
    from ds.world.terrain import land
    g.server.world.player_moved((x, y, (land().at(x, y) or 0.0)))
    g.play(seconds=seconds)


def camps(g):
    return next(m for m in g.server.world.life.managers if isinstance(m, E.Camps))


def event_of(g, word):
    return next(e for e in W.of(g.server.world).events if e.word == word)


def faults(g):
    return [line for line in g.faults.lines if "[PARTY] no frame" not in line]


def quiet(g):
    c = camps(g)
    go(g, *PLAIN, 1.0)
    c.next_try = c.quiet_until = 1e9
    c.rng = random.Random(3)
    return c


def made(g, e, facts, far=9_000):
    """This scene with these facts, on the first good ground about 90 m away."""
    c = quiet(g)
    for f in range(far, far + 4_000, 500):
        for n in range(12):
            p = PLAIN[0] + f * math.cos(n), PLAIN[1] + f * math.sin(n)
            if not c._why_not(*p) and e._build(c, p, {**e.facts(c, *p), **facts}):
                return c
    raise AssertionError("no ground")


def only(rows, word):
    """The dice give this one."""
    return lambda facts: {k: w for k, w in rows(facts).items() if k[0].startswith(word)}


def phase(g, number):
    return g.server.world.things[number].entity.animal.mind.phase


def test_who_eats_when():
    with started("feast") as g:
        e, c = event_of(g, "feast"), quiet(g)
        here = e.facts(c, *PLAIN)
        assert [e.word for e in c.scenes] == ["feast"]

        def names(**facts):
            return {k[0].rsplit("_tier", 1)[0] for k in e.rows({**here, "biome": frozenset(), **facts})}
        day1, day2, night2, night3 = names(tier=1, night=False), names(tier=2, night=False), names(tier=2, night=True), names(tier=3, night=True)
        assert day1 == {"coyote", "vulture_kettle"}, day1
        assert {"coyote", "bobcat", "vulture_kettle"} <= day2 and "wolf" not in day2, day2
        assert "wolf" in night2 and "coyote" not in night2 and "dire_wolf" not in night2 and "vulture_kettle" not in night2, night2
        assert {"wolf", "dire_wolf"} <= night3, night3
        assert not e.rows({**here, "tier": 1, "night": True}) and e.weight({**here, "tier": 1, "night": True}) == 0
        assert e.weight({**here, "tier": 2, "night": True}) == 1.0


def test_wolves_eat_and_then_come():
    with started("feast") as g:
        e, w = event_of(g, "feast"), g.server.world
        e.rows = only(e.rows, "wolf")
        c = made(g, e, {"tier": 2, "night": True, "biome": frozenset()})
        wolves, body = e.camp.men, e.body
        assert 2 <= len(wolves) <= 4 and c.camp is e.camp and w.things[body].health == 0 and body in g.server.combat.dead
        print(f"{len(wolves)} wolves and a {w.things[body].key}: {sum(w.things[n].bits for n in (*wolves, body))} bits of {w.thing_room}")
        lies = w.things[body].entity.animal.at(w.producer.frame_index + 1)[0]
        g.play(seconds=8.0)
        assert w.things[body].entity.animal.at(w.producer.frame_index + 1)[0] == lies          # it lay there from the first message on
        for n in wolves:
            assert phase(g, n) == "feed", phase(g, n)
            assert math.dist(w.things[n].place[:2], w.things[body].place[:2]) < 300
        began = time.perf_counter()
        for _ in range(4 * 200):
            e.step(0.25, *PLAIN)
        print(f"{(time.perf_counter() - began) / 800 * 1000:.3f} ms a look")
        # the player comes: they leave the body and go for them, and who has fought does not go back to it
        hurt, real = [], w.hurt
        w.hurt = lambda amount, why="", kind="", **k: hurt.append(kind) or 100.0
        x, y = w.things[wolves[0]].place[:2]
        for _ in range(60):
            go(g, x + 900.0, y, 1.0)
            if "bite" in hurt:
                break
        assert "bite" in hurt and e.fought, (hurt, [phase(g, n) for n in wolves])
        w.hurt = real
        go(g, *PLAIN, 45.0)
        assert all(phase(g, n) != "feed" for n in e.fought), [phase(g, n) for n in wolves]
        # the body is skinned like any other
        s = g.server.gather if hasattr(g.server, "gather") else g.server.combat.gather
        x, y, _ = w.things[body].place
        assert s._animal(body) is not None
        s.skin(body)
        g.play(seconds=1.0)
        assert body not in w.things and not e.camp.over
        # left behind, all of it goes, and the next one may come
        go(g, PLAIN[0] - 60_000, PLAIN[1], 2.0)
        assert e.camp is None and not any(n in w.things for n in wolves) and c.camp is None and not faults(g), g.faults.lines


def test_in_the_place_of_a_camp():
    with started("feast") as g:
        e, c = event_of(g, "feast"), quiet(g)
        e.facts, real = lambda c, x, y: {**real(c, x, y), "tier": 2, "night": False}, e.facts
        n, build = 0, e._build
        e._build = lambda *a: True
        for _ in range(4000):
            n += e.takes(c, *PLAIN, 2, 5)
        assert abs(n / 4000 - 1 / 6) < 0.03, n
        e._build = build
        c.rng.random, spots = lambda: 0.0, len(c.spots)      # the dice say: the beasts
        for k in range(30):
            c._make(100.0, *PLAIN, float(k * 12))
            if c.camp:
                break
        assert e.camp is not None and c.camp is e.camp and len(c.spots) == spots + 1 and c.camp.chest is None
        g.play(seconds=3.0)
        assert not e.takes(c, *PLAIN, 2, 5) and not faults(g), g.faults.lines
        for number in list(e.camp.men):
            g.server.combat.strike(number, 5000.0)
        lines = len(getattr(g.server.panels.chat, "lines", [])) if getattr(g.server, "panels", None) else 0
        g.play(seconds=2.0)
        assert e.camp.over and lines == (len(getattr(g.server.panels.chat, "lines", [])) if getattr(g.server, "panels", None) else 0)
        assert W.of(g.server.world).answer("").count("carcass") == 1
        W.of(g.server.world).answer("stop")
        assert e.camp is None and c.camp is None and not c.stand


def test_vultures_circle():
    with started("feast") as g:
        e, w = event_of(g, "feast"), g.server.world
        e.rows = only(e.rows, "vulture")
        made(g, e, {"tier": 1, "night": False, "biome": frozenset()})
        g.play(seconds=10.0)
        frame = w.producer.frame_index + 1
        for n in e.camp.men:
            mover = w.things[n].entity.animal
            assert isinstance(mover, birds.Bird) and mover.flies(frame) and w.things[n].place[2] > w.things[e.body].place[2] + 400
        assert not faults(g), g.faults.lines


def test_eagles_at_the_bones():
    with started("birds") as g:
        e, w = event_of(g, "birds"), g.server.world
        c = made(g, e, {"night": False, "zone": "north_coast", "biome": frozenset()})
        birds_there, bones = list(e.camp.men), e.camp.chest
        assert 2 <= len(birds_there) <= 4 and 3 <= c.loot.boxes[bones].holds["bone"] <= 4
        print(f"{len(birds_there)} eagles and bones: {sum(w.things[n].bits for n in (*birds_there, bones))} bits")
        g.play(seconds=6.0)
        assert all(math.dist(w.things[n].place[:2], e.camp.middle) <= 310 for n in birds_there)
        x, y = w.things[birds_there[0]].place[:2]
        for _ in range(45):
            go(g, x + 500.0, y, 1.0)
        assert not any(n in w.things for n in birds_there) and bones in w.things, birds_there          # they flew away, the bones are left
        go(g, PLAIN[0] - 60_000, PLAIN[1], 2.0)
        assert bones not in w.things and bones not in c.loot.boxes and e.camp is None and not faults(g), g.faults.lines


def test_the_trappers_catch():
    with started("trappers") as g:
        e, w, c = event_of(g, "trappers"), g.server.world, quiet(g)
        assert not c.scenes                                  # no other scene: the dice of the camps are as ever
        assert "caught" in W.of(w).answer("trappers")
        camp = c.camp
        caught = e.seen[id(camp)][1]
        assert camp.name == "trappers" and caught and set(caught) <= set(camp.scenery)
        g.play(seconds=2.0)
        first = {n: w.things[n].place[:2] for n in caught}
        x, y = first[caught[0]]
        w.hurt = lambda *a, **k: 100.0
        for _ in range(10):
            go(g, x + 700.0, y, 1.0)
        assert all(math.dist(first[n], w.things[n].place[:2]) < 60 for n in caught), "it is tied up"
        for number in list(camp.men):
            g.server.combat.strike(number, 5000.0)
        for _ in range(15):
            go(g, x + 700.0, y, 1.0)
        assert any(n not in w.things or math.dist(first[n], w.things[n].place[:2]) > 300 for n in caught), "it is free"
        go(g, PLAIN[0] - 60_000, PLAIN[1], 2.0)
        assert not any(n in w.things for n in caught) and not e.seen and not faults(g), g.faults.lines


def test_off_nothing_is_there():
    assert S.words() == frozenset()
    with started("") as g:
        w = g.server.world
        assert camps(g).scenes == [] and not any(isinstance(e, S.Scene) for e in getattr(W.of(w), "events", ()))
    with started("feast", ALTA_ANIMAL_WAYS="") as g:         # without what it needs: it says so and never comes
        e, c = event_of(g, "feast"), quiet(g)
        assert "ALTA_ANIMAL_WAYS" in e.missing() and not e.takes(c, *PLAIN, 2, 0)


if __name__ == "__main__":
    asked = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not asked or any(a in name for a in asked)):
            test()
            print("ok", name)
    print("ALL OK")
