"""Fanning, charging, cover, suppression and doors (ds/world/bandit_tactics.py), over the real land.
Run: PYTHONPATH=. python tests/test_bandit_tactics.py [names]"""
import math
import os
import random
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import bandit_tactics as T, bandits as B, cover as C, doors as D, foliage, hooks, sound  # noqa: E402
from support import run  # noqa: E402
from test_bandit_fight import FRAME, OPEN, Fight, feet_hold  # noqa: E402
from test_combat import at_ease  # noqa: E402


def fight(words, *men, at=OPEN, seed=1, cover=""):
    os.environ[T.SWITCH] = words
    os.environ["ALTA_COVER"] = cover
    f = Fight(at, *men, seed=seed)
    f.world.health.current = f.world.health.maximum = 1e6
    C.hook(f.combat)
    f.t = T.hang(f.them, random.Random(seed))
    f.fired = []
    was = f.them.fire
    f.them.fire = lambda mind, feet, now: (n := f.them.shots, was(mind, feet, now), f.them.shots > n and f.fired.append((mind.thing.number, now, mind.legs.doing)))
    return f


def test_fan():
    with at_ease():
        f = fight("fan", ("bandit_sapistol_t2", 1500, 0, 180))
        f.go(18)
        times = [t for _, t, _ in f.fired]
        gaps = [b - a for a, b in zip(times, times[1:])]
        first = gaps[:5]
        print("  the first cylinder:", [round(g, 2) for g in first], "s, then", round(gaps[5], 1), "s")
        assert len(times) >= 7 and all(0.34 < g < 0.42 for g in first) and gaps[5] > 6, "six rounds, then he reloads"
        ways = []
        f.t.of(f.mind()).fan = 0
        f.mind().aimed = 99.0
        for n in range(6):
            f.t.of(f.mind()).fan = n
            f.t.of(f.mind()).turns = [10.0, 20.0, 30.0]
            f.them.rng = SimpleNamespace(uniform=lambda a, b: 0.0)
            ways.append(f.them.directions(f.mind(), f.me)[0])
        f.t.of(f.mind()).fan = None
        middle = f.them.directions(f.mind(), f.me)[0]
        wide = [math.degrees(math.acos(min(1.0, sum(a * b for a, b in zip(w, middle))))) for w in ways]
        assert [round(w, 1) for w in wide] == [0.5, 1.5, 1.5, 3.0, 3.0, 3.0], wide
        f = fight("fan", ("bandit_sapistol_t2", 3600, 0, 180))
        f.go(0.1)
        f.them.rouse(f.mind(), "is hit")
        f.go(5)
        times = [t for _, t, _ in f.fired]
        assert all(b - a > 1.0 for a, b in zip(times, times[1:]) if math.dist(f.men[0].place, f.me) > 3_000), "too far for it"
        f = fight("fan", ("bandit_pistol_t2", 1500, 0, 180))
        f.go(10)
        assert f.t.of(f.mind()).fan is None and len(f.fired) > 3, "only the single-action pistol"


def test_charge():
    with at_ease():
        said, was = [], sound.play
        sound.play = lambda world, name, *a, **k: said.append((name, world.clock))
        try:
            f = fight("charge", ("bandit_shotgunner_t2", 1900, 0, 180))
            f.go(14)
            t = f.track[f.men[0].number]
            near = min(math.dist(p[0][:2], f.me[:2]) for p in t)
            shouts = [c for n, c in said if n == T.SHOUT]
            print(f"  the shotgunner came as near as {near / 100:.1f} m, fired {len(f.fired)} times, shouted {len(shouts)} times")
            assert near < 650 and len(f.fired) >= 2 and len(shouts) == 1 and feet_hold(t) < 0.5
            assert sum(when > shouts[0] for _, when, _ in f.fired) >= 2, "he shoots on his way"
            said.clear()
            f = fight("charge", ("bandit_pistol_t2", 1900, 0, 180), ("bandit_sapistol_t2", 1900, 400, 180))
            f.go(14)
            assert not any(n == T.SHOUT for n, _ in said), "only the shotgunner shouts"
            single = f.t.of(f.mind(1))
            assert single.rests > f.world.clock and f.t.of(f.mind(0)).charge is None, "then he rests for half a minute"
        finally:
            sound.play = was


def trunk_places():
    """Thick trunks in open land: (the tree, the player's place, the bandit's)."""
    places = foliage.load()
    from ds.world import settlement_ground
    land = settlement_ground.ground()
    for t in sorted(places.around(0.0, 0.0, 1e6, "tree"), key=lambda t: -t.radius)[::60]:
        for k in range(6):
            a = math.tau * (k + t.x % 1.0) / 6
            me = t.x + 1_600 * math.cos(a), t.y + 1_600 * math.sin(a)
            him = t.x + 600 * math.cos(a + 1.2), t.y + 600 * math.sin(a + 1.2)
            line = [(t.x + d * math.cos(a), t.y + d * math.sin(a)) for d in range(-500, 1_700, 100)]
            if all(land.usable(*p) for p in [*line, him]) and abs(land(*me) - land(t.x, t.y)) < 150 and abs(land(*him) - land(*me)) < 200:
                yield t, me, him
                break


def hides(f, seconds=60):
    """-> (the stages he went through, seconds hidden)"""
    stages, hidden = [], 0
    for _ in range(seconds * 4):
        f.go(0.25)
        st = f.t.of(f.mind()).cover
        stage = st.stage if st else ""
        if not stages or stages[-1] != stage:
            stages.append(stage)
        hidden += stage == "hide" and f.t._hidden(f.men[0].place, f.me)
    return stages, hidden / 4


def test_cover():
    with at_ease():
        found = tried = 0
        for t, me, him in trunk_places():
            tried += 1
            f = fight("cover,suppress", ("bandit_pistol_t2", him[0] - me[0], him[1] - me[1], math.degrees(math.atan2(me[1] - him[1], me[0] - him[0]))),
                      at=me, cover="1")
            stages, hidden = hides(f)
            print(f"  a trunk of {t.radius / 50:.1f} m: {'>'.join(s or '-' for s in stages[:9])}, hidden {hidden:.0f} s of 60, {len(f.fired)} shots")
            if "out" in stages and "back" in stages:
                found += 1
                assert hidden > 8 and len(f.fired) >= 2 and feet_hold(f.track[f.men[0].number]) < 0.5
            if tried == 6:
                break
        assert found >= 3, f"{found} of {tried} took cover"
    print("behind a trunk, out to the side, back again: OK")


def test_house_cover():
    """At a place of the game whose houses are known."""
    from ds.world import settlement_ground
    with at_ease():
        land, found, rng = settlement_ground.ground(), 0, random.Random(5)
        spots = [one for rows in land._squares.values() for one in rows if settlement_ground.kind(one[0]) is not None]
        for _ in range(4_000):
            _, x, y, *_ = rng.choice(spots)
            me = x + rng.uniform(-3_000, 3_000), y + rng.uniform(-3_000, 3_000)
            a = rng.uniform(0, math.tau)
            him = me[0] + 1_600 * math.cos(a), me[1] + 1_600 * math.sin(a)
            if not land.usable(*me) or not land.usable(*him):
                continue
            f = fight("cover", ("bandit_carbine_t2", him[0] - me[0], him[1] - me[1], math.degrees(a) + 180.0), at=me, cover="houses")
            if f.t._find(_mind(f), f.me) is None:
                continue
            stages, hidden = hides(f, 40)
            print(f"  behind a house: {'>'.join(s or '-' for s in stages[:9])}, hidden {hidden:.0f} s of 40, {len(f.fired)} shots")
            found += hidden > 3
            if found == 2:
                return
        raise AssertionError(found)


def _mind(f):
    f.go(FRAME)
    f.mind().legs = None
    return f.mind()


def test_no_cover_no_change():
    with at_ease():
        f = fight("cover", ("bandit_bow", 1500, 0, 180), ("bandit_sniper_t4", 1500, 500, 180), cover="1")
        f.go(15)
        assert all(f.t.of(m).cover is None and f.t.of(m).cover_at is None for m in f.them.minds.values()), "bow men and snipers have none"
        f = fight("cover", ("bandit_pistol_t2", 1500, 0, 180), cover="")
        f.go(10)
        assert f.t.of(f.mind()).cover_at is None and f.fired, "without ALTA_COVER nobody knows of any"


def test_suppression():
    with at_ease():
        f = fight("suppress", ("bandit_pistol_t2", 1500, 0, 180), ("bandit_pistol_t2", 1500, 1500, 180), cover="1")
        f.go(3)
        a, b = f.t.of(f.mind(0)), f.t.of(f.mind(1))
        x, y, z = f.men[0].place
        f.combat.yaw = math.degrees(math.atan2(y - f.me[1], x - f.me[0])) + 6.0      # past him, by a metre and a half
        f.combat.pitch = 0.0
        shot = f.combat.shot_of("pistol_single_action")
        out = f.combat.directions(shot, 1.0)
        assert len(out) == 1 and f.t.stress(a) == T.EACH and f.t.stress(b) == 0.0
        f.combat.directions(shot, 1.0)
        assert f.t.stress(a) == 1.0
        for _ in range(9):
            f.combat.directions(shot, 1.0)
        assert f.t.stress(a) == T.MOST
        f.go(T.KEPT - 0.2)
        assert f.t.stress(a) == T.MOST
        f.go(1.2)
        assert 1.8 < f.t.stress(a) < 2.2
        f.go(3)
        assert f.t.stress(a) == 0.0


def test_door():
    """He runs to the door nearest to where he saw the player, opens it, looks in, and it shuts behind him."""
    with at_ease():
        os.environ["ALTA_DOOR_FOLK"], os.environ["ALTA_DOORS"] = "1", "1"
        f = fight("doors", ("bandit_pistol_t2", 1500, 0, 180))
        x, y = OPEN[0] + 1500, OPEN[1] - 1300
        door = D.Door("house", "house", {}, (x, y, f.ground(x, y)), 90.0)
        door.number, door.thing = 990, SimpleNamespace(place=(x, y, f.ground(x, y)), kind="prop")
        swings = []
        made = D.Doors(f.world)
        made.server, made.by_number, f.world.doors = SimpleNamespace(combat=f.combat), {990: door}, made
        made.there = lambda d: True
        made._turn_to = lambda d, target, *a: setattr(d, "part", target)
        made._dress = lambda d: None
        was = made.swing
        made.swing = lambda d, opened, **k: (swings.append((opened, f.world.clock, math.dist(f.men[0].place[:2], d.middle(0.0)[:2]))), was(d, opened, **k))
        f.go(1)
        mind = f.mind()
        f.them.sees = lambda mind, feet: False
        f.them.rouse(mind, "is hit")
        f.go(0.2)                                        # what he saw a moment ago is forgotten
        mind.phase, mind.there, mind.seen_at, mind.until = "search", (x + 200, y - 300, f.ground(x, y)), f.world.clock, 0.0
        for _ in range(100):
            f.go(0.25)
            made._folk()
        print("  the door:", [(o, round(t, 1), round(d)) for o, t, d in swings])
        assert [o for o, _, _ in swings] == [True, False] and swings[0][2] <= T.REACHES and swings[1][1] - swings[0][1] >= T.WAITS_THERE
        assert not mind.alert or mind.phase == "home"
        os.environ["ALTA_DOOR_FOLK"] = ""
        swings.clear()
        mind.phase, mind.there, mind.seen_at, mind.until = "search", (x + 200, y - 300, f.ground(x, y)), f.world.clock, 0.0
        mind.alert = True
        f.go(12)
        assert not swings


def burning(words="burn", *men, seconds=6.0, seed=1):
    """A fight in which the first man stands in a fire bomb's flames after 4 s and burns for so long."""
    from ds.world import throwing
    f = fight(words, *(men or (("bandit_pistol_t2", 1300, 0, 180),)), seed=seed)
    f.throw = throwing.Throwing(f.world, f.combat, rng=random.Random(seed))
    was, throwing._joined = throwing._joined, f.throw
    try:
        f.go(4)
        f.shots_before = len(f.fired)
        n, f.t0 = f.men[0].number, f.world.clock
        f.men[0].health = f.combat.full_health(f.men[0])
        while f.world.clock < f.t0 + seconds:
            f.throw.burning[n] = f.world.clock + 0.6, 4.0, "fire_bomb"
            if not f.throw._ticking:
                f.throw._ticking = True
                f.world.at(f.world.clock, f.throw._burn)
            f.men[0].health = f.combat.full_health(f.men[0])
            f.go(0.5)
        f.t1 = f.world.clock
        f.go(8)
    finally:
        throwing._joined = was
    return f


def test_burning():
    with at_ease():
        said, was = [], sound.play
        sound.play = lambda world, name, *a, **k: said.append((name, world.clock))
        os.environ["ALTA_SOUNDS"] = "1"
        try:
            ran = stood = 0
            for seed in range(1, 7):
                said.clear()
                f = burning(seed=seed, seconds=9.0)
                mine = [t for n, t, _ in f.fired]
                assert not any(f.t0 + 0.1 < t < f.t1 + 1.0 for t in mine), "who burns does not shoot"
                assert any(t > f.t1 + 1.0 for t in mine), "then he fights on"
                part = f.track[f.men[0].number][round(4 / FRAME):round(13 / FRAME)]
                gone = max(math.dist(part[0][0][:2], p[0][:2]) for p in part)
                ran, stood = ran + (gone > 500), stood + (gone < 300)
                assert feet_hold(f.track[f.men[0].number]) < 0.5
                heavy = [t for n, t in said if n == "Play_VO_Enemy_PainHeavy" and t > f.t0]
                assert 4 <= len(heavy) <= 6 and all(b - a >= 1.9 for a, b in zip(heavy, heavy[1:])), heavy
                assert not any(n == "Play_VO_Enemy_PainLight" and t > f.t0 for n, t in said)
            print(f"  of 6 burning men {ran} ran, {stood} stayed; none shot")
            assert ran >= 2
            f = burning(seconds=2.0)
            thing = f.men[0]
            f.throw.burning[thing.number] = f.world.clock + 1.0, 4.0, "fire_bomb"
            f.combat.last_weapon = "revolver"
            said.clear()
            sound.struck(f.world, thing, "revolver", 0.1, False)
            assert any(n == "Play_VO_Enemy_PainLight" for n, _ in said), "a bullet sounds as ever, also while he burns"
        finally:
            sound.play = was
            os.environ.pop("ALTA_SOUNDS", None)


def test_burning_has_to_be_named():
    with at_ease():
        for said, there in (("1", False), ("fan", False), ("1,burn", True), ("burn", True)):
            os.environ[T.SWITCH] = said
            assert ("burn" in T.words()) == there and (said == "fan" or set(T.WORDS) <= T.words()) or said == "burn"
        f = burning("1", seconds=5.0)
        assert not isinstance(f.them._live, hooks.Hooks)
        assert any(f.t0 + 0.7 < t < f.t1 for _, t, _ in f.fired), "without the word he shoots on, as before"


def test_crouch():
    from ds.world import bandit_crouch as K, people
    assert K.known() and all(people.clip_number(c["clip"]) in K.IDS.values() for c in K.LOW.values())
    low = set(K.IDS.values())

    def clips(f):
        return {row[2] for row in f.track[f.men[0].number]}
    with at_ease():
        found = tried = 0
        for t, me, him in trunk_places():
            tried += 1
            turn = math.degrees(math.atan2(me[1] - him[1], me[0] - him[0]))
            f = fight("cover,suppress,crouch", ("bandit_pistol_t2", him[0] - me[0], him[1] - me[1], turn), at=me, cover="1")
            boxes, stages = set(), set()
            for _ in range(240):
                f.go(0.25)
                st, legs = f.t.of(f.mind()).cover, f.mind().legs
                stages.add(st.stage if st else "")
                box = f.combat._target_of(f.men[0])[1]
                boxes.add(round(box[0][1]))
                if legs is not None and K.down(f.men[0]):
                    assert st is not None and st.stage == "hide" and round(box[0][1]) == round(166 * K.SHARE * f.mind().size), st and st.stage
            if {"out", "back"} <= stages:
                found += 1
                assert low & clips(f) and len(boxes) == 2 and len(f.fired) >= 2, (boxes, len(f.fired))
                assert feet_hold([row for row in f.track[f.men[0].number]]) < 0.5
            if tried == 5:
                break
        assert found >= 2, (found, tried)
        t, me, him = next(iter(trunk_places()))
        for words, key in (("cover,suppress", "bandit_pistol_t2"), ("1", "bandit_pistol_t2"), ("cover,crouch", "bandit_carbine_t2")):
            f = fight(words, (key, him[0] - me[0], him[1] - me[1], math.degrees(math.atan2(me[1] - him[1], me[0] - him[0]))), at=me, cover="1")
            f.go(40)
            assert not low & clips(f), (words, key)
    print(f"  {found} of {tried} went down behind their trunk and got up to shoot")


def test_off_is_as_before():
    def track(words):
        f = fight(words, ("bandit_sapistol_t2", 1300, 0, 180), ("bandit_shotgunner_t2", 1300, 500, 180))
        assert (f.t is None) == (not words)
        assert words or not any(isinstance(getattr(f.them, n), hooks.Hooks) for n in ("_on_fight", "_move", "_runs", "_on_search")) \
            and not isinstance(f.combat.directions, hooks.Hooks)
        f.go(15)
        return [f.track[m.number] for m in f.men]
    with at_ease():
        assert track("") == track("")
        assert track("") != track("1")
        os.environ[T.SWITCH] = "nonsense"
        assert not T.words()


def main():
    keep = {k: os.environ.get(k) for k in (T.SWITCH, "ALTA_COVER", "ALTA_DOOR_FOLK", "ALTA_DOORS")}
    try:
        run(globals())
    finally:
        for k, v in keep.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


if __name__ == "__main__":
    main()
