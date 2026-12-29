"""Who flinches when he is hit, and what it does to his next shot (ds/world/stagger.py, ALTA_STAGGER), in the whole server with
a stand-in for the game: fists, an axe and bullets on a bandit, on a tier 5 bandit and on animals; what is refused; a second
join; and with the switch off combat.strike does what it did (the bytes of a whole visit: tests/test_swing.py).

Standalone: `python tests/test_stagger.py [test_name ...]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import combat as C, stagger  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

FIRE, KEY_AXE = 0, 6
THINGS = "bandit_pistol+@120,0,0,180|bandit_pistol_t5+@900,300,0,180|wolf_tier1+@1200,300,0|doe+@700,-600,0"
ON = dict(ALTA_BLOWS="1", ALTA_TIERS="1", ALTA_COMBAT_ANIMALS="1", ALTA_STAGGER="1", ALTA_BANDITS="back", ALTA_BANDITS_FIGHT="1",
          ALTA_WILDLIFE="0", ALTA_SPAWNS=THINGS)
AHEAD = (1.0, 0.0, 0.0)                                      # the hit travels east; the bandits look west (180): from the front


def of(g, key, health=5000.0):
    thing = next(t for t in g.server.world.things.values() if t.key == key)
    thing.health = health                                    # he is to live through all of it; his full health stays what it is
    return thing


def playing(thing):
    """(the clip's number, its seconds) he was told to play last, or None."""
    plays = thing.entity.stance._plays
    return plays and plays[:2]


def clips(stance, which):
    return {C.people.clip_number(path) for path, _ in C.FLINCHES[stance][which]}


def shot(g, thing, damage, direction=AHEAD, jerks=True, weapon="pistol_single_action"):
    c = g.server.combat
    c.last_weapon = weapon
    assert c.strike(thing.number, damage, direction=direction, jerks=jerks)
    return getattr(c, "staggers", {}).get(thing.number)        # what the rules keep of him; nothing while they are off


def test_fists_stagger_him_once_in_three_seconds_and_he_cannot_fire():
    with Started(**ON) as g:
        s = g.server
        man = of(g, "bandit")
        a = s.body_anim
        g.play(57, seconds=0.2)                              # the sheathe key: bare hands
        g.play(seconds=1.2)
        assert not a.slot and not a.wanted, (a.slot, a.wanted)
        told, real = [], s.combat.bandits.hurt                # what the rules tell the bandits: for how long he cannot fire
        s.combat.bandits.hurt = lambda number, seconds: (told.append(seconds), real(number, seconds))[1]
        g.play(FIRE, seconds=0.13)                           # a punch: 10 of his 80
        g.play(seconds=0.2)
        st = stagger.state(s.combat, man.number)
        clock = s.world.clock
        assert st.count == 1 and man.health == 4990.0, (st, man.health)
        assert playing(man)[1] == stagger.LIGHT and playing(man)[0] in clips("pistol", 0), playing(man)     # READ: light, 1.1 s
        assert 2.5 < st.immune - clock <= 3.0, st            # READ DR_Unarmed: 3 s
        mind = s.combat.bandits.minds[man.number]
        assert len(told) == 1 and stagger.LIGHT + 0.15 <= told[0] <= stagger.LIGHT + 0.35, told     # READ: 0.15 to 0.35 s after it
        assert mind.may_fire >= st.until + 0.15 - 1e-6, (st, mind.may_fire)  # (waking up may keep him from firing longer)
        assert stagger.staggering(s.combat, man.number)
        g.play(seconds=1.0)
        g.play(FIRE, seconds=0.13)                           # the second punch, 1.3 s later: it hurts, he does not stagger again
        g.play(seconds=0.2)
        assert st.count == 1 and man.health == 4980.0 and told[1:] == [0.0], (st, man.health, told)
        g.play(seconds=2.2)
        assert not stagger.staggering(s.combat, man.number)
        g.play(FIRE, seconds=0.13)                           # after the three seconds
        g.play(seconds=0.2)
        assert st.count == 2 and man.health == 4970.0, (st, man.health)
        assert not g.faults.lines, g.faults.lines
    print("a punch: the light reaction for 1.1 s, no shot until 0.15 to 0.35 s after it, no second stagger within 3 s: OK")


def test_the_axe_hurts_and_does_not_stagger():
    with Started(**ON) as g:
        s = g.server
        man = of(g, "bandit")
        g.play(KEY_AXE, seconds=0.2)
        g.play(seconds=1.4)
        before = playing(man)
        g.play(FIRE, seconds=0.13)
        g.play(seconds=0.8)
        st = stagger.state(s.combat, man.number)
        assert man.health == 4950.0 and st.count == 0 and playing(man) == before, (man.health, st, playing(man))
        assert s.combat.bandits.minds[man.number].alert, "he knows he was hit all the same"
    print("a blow with the axe takes 50 and makes nobody stagger (READ: DoNotStagger): OK")


def test_a_blow_shows():
    """ALTA_BLOW_SHOWS: blood where the axe meets him and a short jerk, and he is no more staggered than before."""
    from ds.world import blow_shows, tracer
    with Started(**ON, ALTA_BLOW_SHOWS="1", ALTA_TRACER="impact") as g:
        s = g.server
        man = of(g, "bandit")
        g.play(KEY_AXE, seconds=0.2)
        g.play(seconds=1.4)
        told, jerks, real = [], [], blow_shows._jerk
        blow_shows._jerk = lambda c, n, t: jerks.append(n) or real(c, n, t)
        burst = tracer.Tracer.burst
        tracer.Tracer.burst = lambda self, spot, effect, what: told.append((spot, effect)) or burst(self, spot, effect, what)
        try:
            g.play(FIRE, seconds=0.13)
            g.play(seconds=1.5)
        finally:
            blow_shows._jerk, tracer.Tracer.burst = real, burst
        assert len(told) == 1, (told, jerks, man.health, tracer.parts(), blow_shows.on())
        (spot, effect), = told
        assert jerks == [man.number] and effect == tracer.BLOOD and man.health == 4950.0
        assert C.math.dist(spot[:2], man.place[:2]) < 60 and 30 < spot[2] - man.place[2] < 180, (spot, man.place)
        assert s.combat.tracer.landed == 1 and stagger.state(s.combat, man.number).count == 0
        stance = C.people.Stance(*C.FLINCHES["pistol"][0][0], 0.0, 1)
        stance.play(*C.FLINCHES["pistol"][0][0], 10)
        blow_shows._ends(stance, stance._plays[0])
        assert not stance.busy(11)


def test_heavy_light_and_from_behind():
    with Started(**ON) as g:
        s = g.server
        man = of(g, "bandit")
        full = s.combat.full_health(man)
        st = shot(g, man, 0.29 * full)                       # READ: below Rand(0.3, 0.5) of the full health it is light
        assert playing(man)[1] == stagger.LIGHT and playing(man)[0] in clips("pistol", 0)
        assert abs(st.immune - s.world.clock - 2.0) < 1e-6   # READ: a hit that names no time starts 2 s
        g.play(seconds=1.3)
        shot(g, man, 0.51 * full)                            # above it: heavy, 1.5 s
        assert playing(man)[1] == stagger.HEAVY and playing(man)[0] in clips("pistol", 1) and st.count == 2
        g.play(seconds=0.4)
        shot(g, man, 0.9 * full)                             # he is staggering already: not the heavy one on top (READ)
        assert playing(man)[1] == stagger.LIGHT and st.count == 3
        g.play(seconds=1.7)
        shot(g, man, 0.1 * full, direction=(-0.5, 0.866, 0.0))        # 60 degrees off his look: the server before said "behind"
        assert playing(man)[0] in clips("pistol", 0), "READ: Back only within 45 degrees"
        g.play(seconds=1.3)
        shot(g, man, 0.1 * full, direction=(-0.8, 0.6, 0.0))          # 37 degrees off: from behind
        assert playing(man)[0] in clips("pistol", 2)
        g.play(seconds=1.3)
        shot(g, man, 0.1 * full, jerks=False)                # a hit that may not: nothing, and no immunity from it
        assert st.count == 5
    print("light below 0.3 of his health, heavy above 0.5 unless he staggers already, Back only within 45 degrees: OK")


def test_a_tier_5_man_is_immune_for_a_while():
    with Started(**ON) as g:
        s = g.server
        man = of(g, "pistol_tier5")
        st = shot(g, man, 20.0)
        left = st.immune - s.world.clock
        assert st.count == 1 and 1.0 <= left <= 3.0, st      # READ: MinPostStaggerImmunity 1 to 3 s
        g.play(seconds=0.5)
        shot(g, man, 20.0)                                   # a bullet inside it: it hurts, he stands
        assert st.count == 1 and man.health == 4960.0, (st, man.health)
        g.play(seconds=3.0)
        shot(g, man, 20.0)
        assert st.count == 2
        other = of(g, "bandit")                              # a man below tier 5: every bullet staggers him
        so = shot(g, other, 5.0)
        g.play(seconds=0.5)
        shot(g, other, 5.0)
        assert so.count == 2
    print("a tier 5 man does not stagger again for 1 to 3 s, also not by a bullet; the others at every bullet: OK")


def test_animals():
    with Started(**ON) as g:
        s = g.server
        wolf, doe = of(g, "wolf_tier1"), of(g, "doe")
        full = s.combat.full_health(wolf)
        mover = wolf.entity.animal
        steps = len(mover.steps)
        st = shot(g, wolf, 0.5 * full, jerks=False, weapon="axe")           # READ: no reaction to a blow that may not stagger
        assert st.count == 0 and len(mover.steps) == steps, (st, len(mover.steps))
        shot(g, wolf, 0.5 * full)                                            # a bullet: its whole body jerks, as before
        assert st.count == 1 and len(mover.steps) == steps + 1
        assert abs(st.locked - s.world.clock - 0.4) < 1e-6
        steps = len(doe.entity.animal.steps)
        sd = shot(g, doe, 1.0, jerks=False, weapon="spear")
        assert sd.count == 0 and len(doe.entity.animal.steps) == steps
        s.combat.kill_facts = {"damage_type": "Trample"}                     # a horse runs it down: that is no blow by hand
        try:
            shot(g, doe, 6.0, jerks=False, weapon="")
        finally:
            s.combat.kill_facts = None
        assert sd.count == 1 and len(doe.entity.animal.steps) == steps + 1
    print("an animal does not react to the axe or the spear, and jerks as before at a bullet or under a horse: OK")


def test_an_animal_has_no_three_seconds_after_a_fist():
    """READ DR_AIAgent_Quadruped_HitReact, action 27 and variable 11: the immunity it asks for is never started, so fists
    make an animal react every time; only the 0.4 s after a reaction of the whole body keep it still."""
    with Started(**ON) as g:
        s = g.server
        c, wolf = s.combat, of(g, "wolf_tier1")
        full, mover = c.full_health(wolf), wolf.entity.animal

        def punch():
            steps = len(mover.steps)
            c.last_weapon = ""                                               # the fists, as combat.blow leaves it
            assert c.strike(wolf.number, 0.5 * full, direction=AHEAD, jerks=C.BLOWS["fists"].jerks and c._may_jerk(wolf.number))
            wolf.health = 5000.0
            return len(mover.steps) > steps
        assert punch()
        st = stagger.state(c, wolf.number)
        assert st.count == 1 and st.immune == 0.0 and abs(st.locked - s.world.clock - 0.4) < 1e-6, st
        g.play(seconds=1.0)
        assert s.world.clock < c._steady[wolf.number], "combat's own 3 s still run: for a person this punch would not stagger"
        assert punch() and st.count == 2 and st.immune == 0.0, st            # the fault: it stood still for 3 s
        g.play(seconds=0.2)
        assert not punch() and st.count == 2, st                             # READ: staggerLockoutSeconds 0.4
        g.play(seconds=1.3)                                                  # its jerk of a second ago is over (animals.Animal.flinch)
        c.sounds_as = ""                                                     # the quick blow, with an axe in the hand
        c.last_weapon = "axe"
        try:
            steps = len(mover.steps)
            assert c.strike(wolf.number, 0.9 * full, direction=AHEAD, jerks=False)
            assert len(mover.steps) == steps + 1 and st.count == 3, st
        finally:
            c.sounds_as = None
        assert not g.faults.lines, g.faults.lines
    print("an animal reacts to every punch and quick blow, 1 s apart; not within 0.4 s of its last reaction: OK")


def test_off_it_is_as_before_and_a_fault_falls_back():
    with Started(**dict(ON, ALTA_STAGGER="0")) as g:
        s = g.server
        man = of(g, "bandit")
        assert stagger.takes(s.combat, man, 5.0, 80.0, AHEAD, True) is False
        shot(g, man, 5.0, direction=(-0.5, 0.866, 0.0))
        assert playing(man)[0] in clips("pistol", 2) and playing(man)[1] == 1.5, "the old way: behind from the rear half, the clip's own length"
        assert not getattr(s.combat, "staggers", None) and not stagger.staggering(s.combat, man.number)
        wolf = of(g, "wolf_tier1")
        steps = len(wolf.entity.animal.steps)
        shot(g, wolf, 40.0, jerks=False, weapon="axe")
        assert len(wolf.entity.animal.steps) == steps + 1, "the old way: an animal jerks whatever hit it"
    with Started(**ON) as g:
        s = g.server
        man = of(g, "bandit")
        real = s.combat._play
        s.combat._play = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("broken"))
        try:
            assert stagger.takes(s.combat, man, 5.0, 80.0, AHEAD, True) is False       # and combat.strike then does the old thing
        finally:
            s.combat._play = real
        assert any("STAGGER" in line for line in g.faults.lines), g.faults.lines
    print("off: the old clips and lengths, nothing kept; a fault in the new rules is logged and the old way goes on: OK")


def test_a_second_join_and_a_clock_that_began_again():
    from tests.test_rejoin import Clock
    from tests.test_world_start import One, Seeded, START
    import tests.test_world_save as S
    with Seeded(), Clock() as clock:
        S.new_process()
        v = One("stagger", clock, ALTA_WORLD_START="1", ALTA_BLOWS="1", ALTA_COMBAT="1", ALTA_PEOPLE="live,pose", ALTA_BANDITS="0",
                ALTA_STAGGER="1", ALTA_SPAWNS="bandit_pistol_t5+@300,0,0,180")
        v.join(START, 2.0)
        c = v.s.combat
        man = next(t for t in v.s.world.things.values() if t.key == "pistol_tier5")
        man.health = 5000.0
        c.last_weapon = "pistol_single_action"
        assert c.strike(man.number, 20.0, direction=AHEAD)
        st = stagger.state(c, man.number)
        assert st.count == 1 and st.immune > v.s.world.clock
        v.leave()
        saved = v.file
        assert "stagger" not in repr(saved).lower()
        v.join(START, 2.0)                                   # the same world and the same Combat; the man still stands
        c2 = v.s.combat
        man = v.s.world.things.get(man.number) or next(t for t in v.s.world.things.values() if t.key == "pistol_tier5")
        man.health = 5000.0
        v.play(None, 3.2)
        c2.last_weapon = "pistol_single_action"
        assert c2.strike(man.number, 20.0, direction=AHEAD)
        assert stagger.state(c2, man.number).count >= 1 and stagger.staggering(c2, man.number)
        st2 = stagger.state(c2, man.number)
        st2.at = st2.immune = v.s.world.clock + 500.0         # as if written by a world whose clock was far ahead
        assert stagger.state(c2, man.number) is not st2 and stagger.state(c2, man.number).immune == 0.0
        v.leave()
    print("a second join of a kept world: he staggers again; times of a clock that is ahead of the world's are dropped: OK")


if __name__ == "__main__":
    run(globals(), sort=False, end="all passed")
