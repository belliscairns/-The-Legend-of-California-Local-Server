"""The one door for hurting the player: world.hurt(amount, why, kind) (ds/world/sim.py, ds/world/hurt_door.py).

(a) every path that takes health off the player goes through the door: read in the source, and counted with a
    recording door while the real modules hurt him;
(b) clothing counts the same for a bite and a bullet, and for no kind the game's data excepts;
(c) ALTA_HURT_OLD=1 gives the numbers of before;
(d) one whole server where a bandit shoots a dressed player, who also starves and is hurt by the commands.

Run from alta-local-server: PYTHONPATH=. ALTA_WORLD_PACKETS=24 python tests/test_hurt_door.py [test_name ...]"""
import ast
import logging
import math
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import hurt_door, pelt_bonuses  # noqa: E402
from ds.world.health import PlayerHealth  # noqa: E402
from ds.world.sim import Simulation  # noqa: E402

DS = Path(__file__).resolve().parents[1] / "ds"
COUNTS = ("bullet", "arrow", "blade", "blow", "bite", "blast", "fire", "world")      # READ: DealDamage, the reduction not ignored
NEVER = ("fall", "hunger", "command", "drowning", "bleeding", "cold", "test")
# who hurts the player, and as what: file -> kinds. A new caller has to be put here, and into the note's table.
CALLERS = {"world/bandits.py": {"bullet", "arrow"}, "world/bandit_fight.py": {"bullet", "arrow", "blow"},
           "world/throwing.py": {"blast", "fire"}, "world/commands.py": {"command"}, "world/predators.py": {"bite"},
           "world/health.py": {"fall", "test"}, "world/gameplay.py": {"hunger"}, "world/sim.py": set(),
           "world/lawless_events.py": {"blast"},         # ALTA_LAWLESS: the dynamite at the strongbox
           "world/medical.py": {"bleeding"},             # ALTA_MEDICAL=bleed
           "world/swimming.py": {"drowning"}, "world/knockdown.py": {"world"},     # ALTA_SWIM; ALTA_KNOCKDOWN=tree
           "world/lawless_events.py": {"blast"}}         # ALTA_EVENTS=strongbox
OLD_DOOR = {"world/sim.py", "world/gameplay.py", "world/survival.py", "world/bandit_fire.py"}     # who says apply_damage


class Env:
    def __init__(self, **env):
        self.env = env

    def __enter__(self):
        self.before = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)

    def __exit__(self, *_):
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


class Recording:
    """A recording door: every hurt is written down, and `around` tells of health taken behind the door's back."""

    def __init__(self, world):
        self.world, self.seen, self.around, self._inside = world, [], [], 0
        self._door, self._damage = world.hurt, world.health.damage
        world.hurt, world.health.damage = self.hurt, self.damage

    def hurt(self, amount, why, kind="world", now=None):
        before = self.world.health.current
        self._inside += 1
        try:
            left = self._door(amount, why, kind, now)
        finally:
            self._inside -= 1
        self.seen.append((kind, why, amount, round(before - left, 1)))
        return left

    def damage(self, amount, why, *more):
        if not self._inside:
            self.around.append((amount, why))
        return self._damage(amount, why, *more)

    def kinds(self):
        return {kind for kind, *_ in self.seen}


def _strings(node):
    """The words an expression can be: "bullet", or "arrow" if ... else "bullet"."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value}
    if isinstance(node, ast.IfExp):
        return _strings(node.body) | _strings(node.orelse)
    return {"?"}


def _calls():
    for path in sorted(DS.rglob("*.py")):
        name = path.relative_to(DS).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                yield name, node.func.attr, ast.unparse(node.func.value), node


def test_a_nobody_goes_round_the_door():
    """Read in the source of all of ds/: who says `health.damage`, `apply_damage` and `world.hurt`."""
    straight, old_door, kinds = set(), set(), {}
    for name, word, owner, node in _calls():
        if word == "damage" and (owner == "self" and name == "world/health.py" or owner.split(".")[-1] == "health"):
            straight.add((name, owner))
        elif word == "apply_damage":
            old_door.add(name)
            if len(node.args) >= 3:                              # gameplay.py: starving, with its kind
                kinds.setdefault(name, set()).update(_strings(node.args[2]))
        elif (word == "hurt" and owner.split(".")[-1] == "world") or (word, owner, name) == ("_hurt", "self", "world/health.py"):
            kinds.setdefault(name, set()).update(_strings(node.args[2]))
        elif (word, owner, name) == ("hurt", "self", "world/sim.py"):
            kinds.setdefault(name, set())                        # apply_damage hands its caller's kind on
    assert straight == {("world/hurt_door.py", "health"), ("world/health.py", "self")}, straight
    assert old_door <= OLD_DOOR, old_door - OLD_DOOR
    assert kinds == CALLERS, kinds
    assert all(kind in hurt_door.KINDS for said in kinds.values() for kind in said), kinds
    source = (DS / "world/sim.py").read_text(encoding="utf-8")
    assert "def apply_damage" in source and "self.hurt(amount, why, kind)" in source      # the old door is the door too
    print("nobody in ds/ takes the player's health but through world.hurt, and every kind said is known: OK")


def test_a_the_table_of_kinds():
    assert set(hurt_door.KINDS) == set(COUNTS) | set(NEVER)
    for kind, rule in hurt_door.KINDS.items():
        assert rule.clothing == (kind in COUNTS) and rule.old == (kind in ("bite", "world")), kind
        assert rule.melee == (kind in ("blade", "blow", "bite")) and rule.how.split()[0].rstrip(".:") in ("READ", "OURS"), kind
        with Env(ALTA_HURT_OLD="0"):
            assert hurt_door.counts(kind) == rule.clothing
        for on in ("1", "on", "yes", "true"):
            with Env(ALTA_HURT_OLD=on):
                assert hurt_door.counts(kind) == rule.old, (kind, on)
    faults = []
    handler = logging.Handler()
    handler.emit = lambda record: faults.append(record.getMessage())
    logging.getLogger("ds.hurt").addHandler(handler)
    try:
        with Env(ALTA_HURT_OLD="0"):
            assert hurt_door.counts("a kind nobody knows") and len(faults) == 1 and "nobody knows" in faults[0]
    finally:
        logging.getLogger("ds.hurt").removeHandler(handler)
    print("the kinds: eight the clothing counts against, seven never, a wrong word is said in the log: OK")


def test_a_the_door_alone():
    """A world with nobody dressed: the door takes what is asked, says what is left, and is the old door too."""
    world = Simulation()
    seen = Recording(world)
    assert world.hurt(30.0, "a stone", "blow") == 70.0 and world.health.current == 70.0
    assert world.apply_damage(5.0) == 0.0 and world.health.current == 70.0, "the old door: nothing before a player is in"
    world.spawn_player()                                             # a join begins with full health again
    assert world.apply_damage(5.0) == 95.0 and world.apply_damage(5.0, "starving", "hunger") == 90.0
    assert [(k, w) for k, w, *_ in seen.seen] == [("blow", "a stone"), ("world", "the world"), ("hunger", "starving")]
    assert world.hurt(0.0, "nothing", "blow") == 90.0 and world.hurt(1e6, "the end", "command") == 0.0
    assert world.hurt(10.0, "once more", "bullet") == 0.0 and world.health.deaths == 1 and not seen.around
    # the fall and the test switch are inside health.py: they come through the same door
    with Env(ALTA_HEALTH_HIT="60@1"):
        world = Simulation(health=PlayerHealth())
    seen = Recording(world)
    first = [453, 450, 346, 147, 40, 31, 30, 30]                     # the owner's jump of 22 December (test_health.py)
    for k, z in enumerate(first + [30.0] * 4):
        world.health.feed_location((1000.0 + 50 * k, 5.0, float(z)), 0.25 * k)
    assert seen.kinds() == {"fall", "test"} and not seen.around, (seen.seen, seen.around)
    fall = next(row for row in seen.seen if row[0] == "fall")
    assert fall[1].startswith("fell ") and fall[2] == fall[3] > 5.0, fall
    assert world.health.current == round(100.0 - fall[2] - 60.0, 1), world.health.current
    alone = PlayerHealth()                                           # no world: the health still falls by itself
    for k, z in enumerate(first):
        alone.feed_location((1000.0 + 50 * k, 5.0, float(z)), 0.25 * k)
    assert alone.current == round(100.0 - fall[2], 1)
    print("the door without clothing, the old door, a fall and the test switch: OK")


def test_a_bandits_and_animals_come_through_the_door():
    """The real bandits, the real wolf, the real dynamite and fire, each with a recording door."""
    import test_bandit_fight as BF
    import test_bandits as BS
    import test_predators as PR
    import test_throwing as TH
    from ds.world import predators
    # a man who moves: his gun's stock, then his bullets (bandit_fight.py)
    with BF.at_ease():
        f = BF.Fight(BF.OPEN, ("bandit_pistol_t2", 220, 0, 180))
        f.world.health.current = f.world.health.maximum = 1e6
        seen = Recording(f.world)
        f.go(8)
        assert ("blow", 42.0) in {(k, a) for k, _, a, _ in seen.seen} and not seen.around, seen.seen
        assert all(w.startswith(("struck by", "shot by")) for _, w, *_ in seen.seen), seen.seen
        f = BF.Fight(BF.OPEN, ("bandit_shotgunner_t2", 220, 0, 180))
        f.world.health.current = f.world.health.maximum = 1e6
        seen = Recording(f.world)
        f.go(12)
        assert seen.kinds() == {"bullet"} and len(seen.seen) == f.them.hits > 0 and not seen.around, seen.seen
    # men who stand (bandits.py): a gun is a bullet, a bow an arrow
    for key, kind in (("bandit_carbine_t3", "bullet"), ("bandit_bow", "arrow")):
        with BS.at_ease(ALTA_BANDITS="1"):
            world, _combat, them = BS.fight(f"{key}+@900,0,0,180")
            world.health.current = world.health.maximum = 1e6
            seen = Recording(world)
            for _ in range(40):
                BS.step(world, 1)
                if seen.seen:
                    break
            assert seen.kinds() == {kind} and them.hits and not seen.around, (key, seen.seen, them.shots)
            assert seen.seen[0][1] == f"shot by {key}", seen.seen
    # a wolf (predators.py)
    with PR.at_ease(**PR.ON):
        world, fight, _, _ = PR.game("wolf_tier2+@2200,0,0,180")
        for b in world.things.values():
            b.entity.animal.heights = b.entity.animal.ground = PR.Flat(-math.inf)
            b.entity.animal.roam = False
        pack = predators.Predators(world, fight, random.Random(1))
        world.reports = 1
        world.health.current = world.health.maximum = 1e6
        seen = Recording(world)
        for _ in range(200):
            PR.live(world, 0.1)
            if seen.seen:
                break
        assert pack.bites == 1 and seen.seen == [("bite", "bitten by " + seen.seen[0][1][10:], 54.0, 54.0)], seen.seen
        assert not seen.around
    # his own dynamite, and his own fire (throwing.py)
    with TH.switched():
        world, fight, throw, _said, _, _ = TH.game("bandit_pistol_t2+@9000,0,0,180", carry={"dynamite": 1})
        seen = Recording(world)
        fight.feed_input(-89.0, 0.0)
        throw.feed_input((TH.E,))
        TH.step(world, 3.5)
        assert seen.seen == [("blast", "your own dynamite", 100.0, 100.0)] and not seen.around, seen.seen
        world, fight, throw, _said, _, _ = TH.game("bandit_pistol_t2+@9000,0,0,180", carry={"molotov_t4": 1})
        seen = Recording(world)
        fight.feed_input(-89.0, 0.0)
        throw.feed_input((TH.E,))
        TH.step(world, 3.0)
        assert seen.kinds() == {"fire"} and len(seen.seen) > 4 and not seen.around, seen.seen
    print("a blow, bullets, an arrow, a bite, the own dynamite and fire: all counted at the door, none past it: OK")


def _dress(g, *keys):
    for key in keys:
        g.say("/give " + key)
        g.play(seconds=1.0)
        assert "equipped" in g.say("/use " + key), key


def _left(s):
    """Durability of every worn piece of clothing (a piece nobody looked at yet is whole)."""
    for entity, key in s.equipment.clothing():
        s.durability.track(entity, key)
    return [s.durability.left(entity) for entity, _ in s.equipment.clothing()]


def _lost(world, amount, kind):
    """Health and wear that one hit of `amount` costs a player with full health."""
    s = world._gameplay
    world.health.restore()
    before = _left(s)
    world.hurt(amount, "the test", kind)
    wear = {round(b - a, 6) for b, a in zip(before, _left(s))}
    assert len(wear) == 1, wear
    return round(world.health.maximum - world.health.current, 1), wear.pop()


def test_b_c_clothing_by_kind_and_the_old_numbers():
    from test_gameplay import fresh
    from tests.test_trade_play import Started
    fresh()
    with Started(ALTA_COMBAT="1", ALTA_EQUIPMENT="1", ALTA_DURABILITY="1", ALTA_PELT_BONUSES="1", ALTA_DOWNED="0") as g:
        s = g.server
        world = s.world
        _dress(g, "shirt_t1", "pants_t1", "boots_t1", "gloves_t1")       # the plain set of tier 1: Defense 20
        assert s.equipment.protection() == 20.0 and world._gameplay is s.gameplay and s.gameplay.pelts is not None
        # (b) the same for a bite and a bullet, and for every kind the game deals as damage
        for kind in COUNTS:
            assert _lost(world, 50.0, kind) == (40.0, 1.0), (kind, _lost(world, 50.0, kind))
        for kind in NEVER:
            assert _lost(world, 50.0, kind) == (50.0, 0.0), (kind, _lost(world, 50.0, kind))
        assert _lost(world, 300.0, "bullet")[1] == 4.0                   # READ: a piece wears by at most 4 a hit
        world.health.restore()
        world.apply_damage(50.0)                                         # the old door still is the door
        assert world.health.current == world.health.maximum - 40.0
        world.health.damage(world.health.current, "down")
        worn = _left(s)
        assert world.hurt(50.0, "one who lies there", "bullet") == 0.0
        assert worn == _left(s), "nothing wears on one who lies there"
        # (c) ALTA_HURT_OLD=1: only what came through world.apply_damage (the bite, old callers) is lowered
        with Env(ALTA_HURT_OLD="1"):
            for kind in COUNTS + NEVER:
                want = (40.0, 1.0) if kind in ("bite", "world") else (50.0, 0.0)
                assert _lost(world, 50.0, kind) == want, (kind, _lost(world, 50.0, kind))
        assert _lost(world, 50.0, "bullet") == (40.0, 1.0)               # and back
        # the pelt bonuses have their place in the door: a wolf pelt in the coat, only against Melee (READ)
        _dress(g, "coat_t3")
        coat = s.equipment.wearing("coat")[0]
        assert s.equipment.protection() == 27.0
        assert _lost(world, 50.0, "blow")[0] == _lost(world, 50.0, "bullet")[0] == 36.5, "no pelt noted: as without"
        assert s.gameplay.pelts.note(coat, "wolf_pelt", "Coat")
        assert _lost(world, 50.0, "bullet")[0] == 36.5 and _lost(world, 50.0, "fall")[0] == 50.0
        for kind in ("blow", "bite", "blade"):
            assert _lost(world, 50.0, kind)[0] == round(50.0 * 0.73 * 0.85, 1) == 31.0, kind
        assert s.gameplay.pelts.note(coat, "bear_pelt", "Coat")          # 30 less at full health, against everything
        assert _lost(world, 50.0, "bullet")[0] == round(50.0 * 0.73 * 0.70, 1)
        world.health.restore()
        world.health.damage(10.0, "not full any more")
        world.hurt(50.0, "the test", "bullet")
        assert world.health.current == round(90.0 - 36.5, 1), world.health.current
        assert not g.faults.lines, g.faults.lines
    fresh()
    with Started(ALTA_COMBAT="1", ALTA_EQUIPMENT="1", ALTA_DURABILITY="1") as g:
        assert g.server.gameplay.pelts is None, "without ALTA_PELT_BONUSES nothing of it is there"
    fresh()
    print("Defense 20: 50 becomes 40 for a bite, a bullet, an arrow, a blow, a blast and fire, never for a fall, hunger "
          "or a command; ALTA_HURT_OLD=1: only the bite; a wolf pelt only against blows and bites: OK")


def test_d_a_bandit_shoots_a_dressed_player():
    """A whole server: he starves, hurts himself by command, is shot by the bandits of the start, and is killed."""
    from test_gameplay import fresh
    from tests.test_trade_play import Started
    fresh()
    with Started(ALTA_COMBAT="1", ALTA_EQUIPMENT="1", ALTA_DURABILITY="1", ALTA_SURVIVAL="1", ALTA_BANDITS="1") as g:
        s = g.server
        world, bandits = s.world, s.combat.bandits
        _dress(g, "shirt_t1", "pants_t1", "boots_t1", "gloves_t1")
        seen = Recording(world)
        whole = _left(s)
        # hunger: starving asks at the door as "hunger", which the clothing never lowers. (Each step asks for 1/30 of a
        # health and health.py keeps one decimal, so from a round number nothing goes: that was so before the door.)
        s.survival.load({"hunger": 0.0})
        g.play(seconds=3.0)
        starved = [row for row in seen.seen if row[0] == "hunger"]
        assert len(starved) > 30 and all(w == "starving" and 0 < a < 0.1 for _, w, a, _ in starved), seen.seen[:3]
        assert {kind for kind, *_ in seen.seen} == {"hunger"}
        s.survival.load({"hunger": 30.0})
        # a command
        assert g.say("/damage 10").startswith("Health: ")
        assert seen.seen[-1] == ("command", "the command /damage", 10.0, 10.0), seen.seen[-1]
        assert whole == _left(s), "neither wears the clothes"
        # the bandits of the start see him and shoot
        world.health.restore()
        world.health.current = world.health.maximum = 1000.0             # he lives through more than one bullet
        del seen.seen[:]
        world.reports = 1
        g.play(seconds=0.5)
        assert len(bandits.minds) == 4
        bandits.peace_until = 0.0
        for _ in range(40):
            g.play(seconds=1.0)
            if len(seen.seen) >= 3:
                break
        shots = [row for row in seen.seen if row[0] in ("bullet", "arrow")]
        assert len(shots) >= 3 and bandits.hits >= 3, (seen.seen, bandits.shots, bandits.hits)
        for kind, why, amount, lost in shots:
            assert why.startswith("shot by bandit_") and abs(lost - amount * 0.8) <= 0.051, (kind, why, amount, lost)
        wear = sum(min(4.0, amount * 0.02) for _, _, amount, _ in shots)
        for was, now in zip(whole, _left(s)):
            assert abs(was - now - wear) < 1e-6, "a bullet wears the clothes as a bite does"
        # the same men with ALTA_HURT_OLD=1: every bullet takes all of it, and the clothes are left alone
        del seen.seen[:]
        worn = _left(s)
        with Env(ALTA_HURT_OLD="1"):
            for _ in range(40):
                g.play(seconds=1.0)
                if seen.seen:
                    break
            assert seen.seen and all(abs(lost - amount) <= 0.051 for _, _, amount, lost in seen.seen), seen.seen
            assert worn == _left(s)
        # /kill is never lowered: down at once, as before. A bandit's bullet that is still in the air comes to the door
        # after it (g.say plays 0.4 s more), so the row of /kill is looked for: it is not always the last one. One such
        # bullet is put in the air here, as bandits.fire does it, so that this is so in every run.
        world.at(world.clock + 0.2, lambda: world.hurt(34.0, "shot by a bullet in the air", "bullet"))
        had = world.health.current
        said = g.say("/kill")
        killed = [row for row in seen.seen if row[1] == "the command /kill"]
        assert world.health.current == 0.0 and killed == [("command", "the command /kill", had, had)], (had, seen.seen)
        assert "bleed" in said.lower(), said
        late = seen.seen[seen.seen.index(killed[0]) + 1:]
        assert ("bullet", "shot by a bullet in the air", 34.0, 0.0) in late, late
        assert all(lost == 0.0 for *_, lost in late), ("nothing takes health off one who lies there", late)
        assert not seen.around and not g.faults.lines, (seen.around, g.faults.lines)
    fresh()
    print(f"a whole server: starving and /damage past the clothes, {len(shots)} bullets at four fifths with Defense 20 "
          "and the clothes worn by them, the old numbers behind the switch, /kill kills: OK")


if __name__ == "__main__":
    only = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not only or any(o in name for o in only)):
            test()
    print("ALL OK")
