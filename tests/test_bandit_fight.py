"""Bandits that move in a fight (ds/world/bandit_fight.py, bandit_moves.py, settlement_ground.py), over the real land.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_bandit_fight.py"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import bandit_fight as F, bandit_moves as M, bandits as B, people, producer as P, settlement_ground as G, terrain  # noqa: E402
from test_combat import at_ease, game  # noqa: E402

FRAME = 0.016
OPEN = (-229_672.0, -95_030.0)                     # the wild land where the game begins


class Fight:
    def __init__(self, at, *men, seed=1, see=True):
        """men: (key, ahead, right, yaw)"""
        self.world, self.combat, *_ = game(*[f"{key}+@{x},{y},0,{yaw}" for key, x, y, yaw in men])
        self.ground = G.ground()
        z = self.ground(*at)
        self.world.player.position = self.me = (at[0], at[1], z)
        self.them = self.combat.bandits = F.Fighters(self.combat, see, random.Random(seed), self.ground)
        self.combat.ground = getattr(self.ground, "bullet", self.ground)
        for (key, x, y, yaw), thing in zip(men, self.world.things.values()):
            p = at[0] + x, at[1] + y
            self.world.move_thing(thing.number, (*p, self.ground(*p)), yaw)
        self.men = list(self.world.things.values())
        self.world.reports = 1
        self.combat.feed_input(0.0, 0.0)
        self.them.peace_until = 0.0
        self.track = {t.number: [] for t in self.men}

    def go(self, seconds, walk=None):
        for _ in range(round(seconds / FRAME)):
            if walk:
                x, y = self.me[0] + walk[0] * FRAME, self.me[1] + walk[1] * FRAME
                self.me = self.world.player.position = (x, y, self.ground(x, y))
                self.combat._ahead = [0.0, 0.0]
            self.world.step(FRAME)
            self.world.producer.frame_index += 1
            frame = self.world.producer.frame_index
            for thing in self.men:
                if thing.number not in self.world.things:
                    continue
                pose = people._walked(thing.entity, frame) or thing.entity.stance.at(frame)
                self.track[thing.number].append((thing.place, (thing.entity.rotation or (0.0, 0.0, 0.0))[1], *pose))

    def mind(self, n=0):
        return self.them.minds[self.men[n].number]


def far(track):
    return sum(math.dist(a[0][:2], b[0][:2]) for a, b in zip(track, track[1:]))


def feet_hold(track):
    """The feet do not slide: between two frames in the same clip he goes as far, and that way, as the clip itself carries him."""
    clips = {}
    for stance in ("pistol", "carbine", "bow", "shotgun", "breech"):
        for word, c in M.moves_of(stance).items():
            if isinstance(c, dict):
                clips[people.clip_number(c["clip"])] = c
    worst = 0.0
    for (p, yaw, clip, share), (q, yaw2, clip2, share2) in zip(track, track[1:]):
        gone = math.dist(p[:2], q[:2])
        c = clips.get(clip)
        if clip != clip2 or c is None or not c.get("travel") and not c.get("side") or "way" in c:
            assert gone < 12.0, gone
            continue
        part = (share2 - share) % 1.0
        if part > 0.5:
            continue
        a = math.radians(yaw2)
        ahead, side = c.get("travel", 0.0) * part, c.get("side", 0.0) * part
        want = ahead * math.cos(a) - side * math.sin(a), ahead * math.sin(a) + side * math.cos(a)
        worst = max(worst, math.dist(want, (q[0] - p[0], q[1] - p[1])))
    return worst


def test_clips():
    for stance in ("pistol", "carbine", "bow", "shotgun", "breech"):
        row = M.moves_of(stance)
        assert row, stance
        for clip in (c for c in row.values() if isinstance(c, dict)):
            assert people.clip_number(clip["clip"]) == P.ds_asset_id(clip["clip"])
        a, b = row["melee"]["hits"]
        assert 0 < a < b < row["melee"]["seconds"]
    print("every clip is one of the game's, under its own number: OK")


def test_they_move_and_shoot():
    with at_ease():
        for key, x in (("bandit_bow", 1200), ("bandit_pistol_t2", 1200), ("bandit_carbine_t2", 1500), ("bandit_breech_t2", 1500), ("bandit_shotgunner_t2", 1500)):
            f = Fight(OPEN, (key, x, 0, 180))
            f.world.health.current = f.world.health.maximum = 1e6
            f.go(30)
            t = f.track[f.men[0].number]
            slid = feet_hold(t)
            left = math.dist(f.men[0].place, f.me)
            print(f"  {key}: went {far(t) / 100:.0f} m in 30 s, {f.them.shots} shots, {f.them.hits} hit, now {left / 100:.0f} m away, slid {slid:.2f}")
            assert far(t) > 500 and f.them.shots >= 3 and slid < 0.5, key
            assert all(abs(p[2] - f.ground(*p[:2])) < 1 for p, *_ in t)
            assert max(math.dist(a[0][:2], b[0][:2]) for a, b in zip(t, t[1:])) < 12
    print("each of them walks, shoots and keeps his feet on the ground: OK")


def test_walking_aside_helps():
    with at_ease():
        hits = {}
        for name, walk in (("standing", None), ("walking aside", (0.0, 400.0))):
            shots = hit = 0
            for seed in range(6):
                f = Fight(OPEN, ("bandit_bow", 1500, 0, 180), seed=seed)
                f.world.health.current = f.world.health.maximum = 1e6
                f.go(20, walk)
                shots, hit = shots + f.them.shots, hit + f.them.hits
            hits[name] = hit / shots
            print(f"  {name}: {hit} of {shots} arrows hit")
        assert hits["walking aside"] < 0.35 < hits["standing"]
    print("who walks aside is missed by most arrows: OK")


def test_he_strikes():
    with at_ease():
        f = Fight(OPEN, ("bandit_pistol_t2", 220, 0, 180))
        f.world.health.current = f.world.health.maximum = 1e6
        why = []
        was = f.world.health.damage
        f.world.health.damage = lambda n, w, *a: (why.append((n, w)), was(n, w))
        f.go(8)
        assert any("struck" in w and n == 42 for n, w in why), why       # READ: DCR_AIAgent_Pistol_Tier2
        assert min(math.dist(p[:2], f.me[:2]) for p, *_ in f.track[f.men[0].number]) > 60
        f = Fight(OPEN, ("bandit_shotgunner_t2", 220, 0, 180))
        f.world.health.current = f.world.health.maximum = 1e6
        why.clear()
        f.world.health.damage = lambda n, w, *a: why.append((n, w))
        f.go(12)
        assert why and not any("struck" in w for _, w in why), why
        assert {n for n in B.table() if "shotgunner" not in n} == set(F.MELEE), "who strikes, by the recipes"
    print("near enough he strikes with the gun as hard as his recipe says; a shotgunner never does: OK")


def test_called_and_goes_home():
    with at_ease():
        f = Fight(OPEN, ("bandit_bow", 1500, 0, 180), ("bandit_bow", 2100, 900, 0))
        f.world.health.current = f.world.health.maximum = 1e6
        f.go(1.0)
        assert f.mind(0).phase == "fight" and not f.mind(1).alert
        f.go(2.0)
        assert f.mind(1).phase in ("look", "fight"), "he was called"
        home = [m.thing.place for m in f.them.minds.values()]
        away = f.me[0] - 40_000.0, f.me[1]
        f.me = f.world.player.position = (*away, f.ground(*away))
        f.go(45)
        for mind in f.them.minds.values():
            assert not mind.alert and math.dist(mind.thing.place[:2], mind.home) < 2_100, (mind.phase, mind.thing.place)
            assert feet_hold(f.track[mind.thing.number]) < 0.5
        assert max(math.dist(p[:2], home[0][:2]) for p, *_ in f.track[f.men[0].number]) < F.LEASH + 1000
    print("the others are called after a second or two; when you are gone they look for you and go home: OK")


def test_down_and_joined():
    with at_ease():
        f = Fight(OPEN, ("bandit_pistol_t2", 1000, 0, 180))
        f.go(3)
        f.world.health.current = 0
        f.go(2)
        shots = f.them.shots
        f.go(5)
        assert f.them.shots == shots and f.mind().phase in ("home", "")
        f = Fight(OPEN, ("bandit_pistol_t2", 1000, 0, 180))
        f.go(3)
        f.them.joined()
        assert not f.mind().alert
        f.go(1)
    print("nobody shoots at who lies there, and a new game finds them calm: OK")


def test_the_barn():
    """The place where they stood still on 24 December."""
    from ds.world import outposts, townsfolk
    ground = G.ground()
    if not isinstance(ground, G.Ground):
        return print("the settlements are not known here: skipped")
    x, y, z, yaw = min((outposts.table()["points"]["Barn"]), key=lambda p: math.dist(p[:2], (-211_923, -79_935)))[:4]
    assert abs(ground(x - 100, y - 1_100) - 671) < 15, "the pad (the owner's feet were at 674)"
    assert terrain.land()(x + 700, y + 700) != ground(x + 700, y + 700)
    out = ground.way_out((-211_923.0, -79_935.0, 716.0))
    assert out and ground.usable(*out[:2])
    with at_ease():
        f = Fight((x - 1_500, y - 800), ("bandit_bow", 100, 100, 180), ("bandit_bow", 100, 100, 180))
        a, b = f.men
        f.world.move_thing(a.number, out, 0.0)
        two = ground.way_out((-211_855.0, -79_493.0, 1_086.0), [out], high=600.0)
        f.world.move_thing(b.number, two, 0.0)
        f.world.health.current = f.world.health.maximum = 1e6
        f.them.heard(f.me)
        f.go(40)
        for man in f.men:
            t = f.track[man.number][1:]
            print(f"  went {far(t) / 100:.0f} m, {f.them.shots} shots")
            assert far(t) > 300 and feet_hold(t) < 0.5
            assert all(ground._inside(*p[:2])[0].free(*ground._inside(*p[:2])[1:3]) for p, *_ in t), "through a wall"
    print("the guards of the barn stand before it, walk round it and never through it: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("ALL OK")
