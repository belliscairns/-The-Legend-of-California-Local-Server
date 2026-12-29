"""The body's words of ALTA_GAME_NUMBERS (ds/world/game_numbers.py): the old number and the new one for each. No game, no port.
Run: PYTHONPATH=. python tests/test_game_numbers_body.py [name ...]"""
import os
import sys
from contextlib import contextmanager
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import combat, downed, health, healing, inventory, medical, run_anim, sim, survival, vitals  # noqa: E402

FRAME = 1 / 30                                           # a step of the running server


@contextmanager
def words(said, **more):
    values = {"ALTA_GAME_NUMBERS": said, **more}
    before = {k: os.environ.get(k) for k in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for k, v in before.items():
            os.environ.pop(k, None) if v is None else os.environ.update({k: v})


def a_world(hurt=0.0):
    world = sim.Simulation()
    world.bag = inventory.Bag([("bandage_t2", 3)])
    world.spawn_player()
    if hurt:
        world.health.damage(hurt, "test")
    return world


# --- wounded_edge
def test_wounded_edge():
    def lines(current):
        h = health.PlayerHealth(100.0, current)
        return h.wounded, h.critical
    for said in ("", "all"):                             # beside the edge nothing changes
        with words(said):
            assert [lines(c) for c in (100.0, 50.1, 49.9, 25.1, 24.9)] == [
                (False, False), (False, False), (True, False), (True, False), (True, True)], said
    with words(""):
        assert lines(50.0) == (False, False) and lines(25.0) == (True, False)
    with words("wounded_edge"):
        assert lines(50.0) == (True, False) and lines(25.0) == (True, True)
        # now both rules of the server agree: the bits of the health part (healthy 6, wounded 7, critical 8)
        for current in (100.0, 50.1, 50.0, 49.9, 25.1, 25.0, 24.9):
            h = health.PlayerHealth(100.0, current)
            bits = health.component_branch(h)
            assert h.wounded == bool(bits >> 7 & 1) and h.critical == bool(bits >> 8 & 1), current


def test_wounded_edge_heals_and_shows():
    def at_fifty():
        world = a_world(50.0)
        s = survival.Survival(world)
        s.step(1.0)
        return world.health.current
    with words(""):
        assert at_fifty() == 65.0                        # exactly at half it went up by itself
    with words("wounded_edge"):
        assert at_fifty() == 50.0                        # READ DR_Hunger [25]: only WhileHealthy

    def red(current):
        h = health.PlayerHealth(100.0, current)
        h.downed = downed.Downed(30.0, 3.0, 5.0)
        netid, members = downed.SCREEN, downed.MEMBERS[downed.SCREEN]
        out = downed.live_state(netid, {"var_members": members, "branch_value": 0, "var_values": {}}, h)
        return out["var_values"][downed.IS_LOW_HEALTH]
    with words(""):
        assert [red(c) for c in (50.1, 50.0, 49.9)] == [False, False, True]
    with words("wounded_edge"):
        assert [red(c) for c in (50.1, 50.0, 49.9)] == [False, True, True]


# --- starving
def starve(seconds, start=100.0, floor=0.0):
    world = a_world(100.0 - start)
    lost = []
    direct = SimpleNamespace(health=world.health, heal=world.heal,
                             apply_damage=lambda n: (lost.append(n), world.apply_damage(n, "starving", "hunger")))
    s = survival.Survival(direct, starve_floor=floor)
    s.hunger.current = 0.0
    for _ in range(round(seconds / FRAME)):
        s.step(FRAME)
    return world, s, lost


def test_starving():
    with words(""):
        world, _, lost = starve(60)
        assert world.health.current == 100.0 and len(lost) == 1800       # asked for 1800 times and never lost
    with words("starving"):
        world, s, lost = starve(60.1)
        assert world.health.current == 40.0 and lost == [2.0] * 30 and world.health.hits == 0
        for _ in range(5):                               # eaten: it ends, and what was owed is forgotten
            s.step(FRAME)
        s.hunger.current = 10.0
        s.step(FRAME)
        assert s._starve_owed == 0.0
        world, _, _ = starve(110)
        assert world.health.current == 0.0 and world.health.deaths == 1
        assert starve(110, floor=5.0)[0].health.current == 5.0
        world, _, _ = starve(1.9)
        assert world.health.current == 100.0
        world, _, _ = starve(30, start=33.3)
        assert world.health.current == 3.3


# --- hunger_rate
def test_hunger_rate():
    def after(seconds, dt):
        h = vitals.Hunger(current=30.0)
        for _ in range(round(seconds / dt)):
            h.step(dt)
        return h.current
    with words(""):
        assert abs(after(600, FRAME) - 19.2) < 0.01      # 10.8 instead of 10 in ten minutes
        assert abs(after(600, 1.0) - 19.98) < 0.01
    with words("hunger_rate"):
        for dt in (FRAME, 1 / 62.5, 1.0):
            assert abs(after(600, dt) - 20.0) < 1e-6, dt
        h = vitals.Hunger(current=0.0001)
        h.step(1.0)
        assert h.current == 0.0 and h.state == 3


# --- heal_broken
def bandage(world, hurt_with=None):
    """A bandage at 20 health; one second into its healing `hurt_with` takes 5."""
    healer = healing.Healing(world)
    slot, (entity, key, _) = next(iter(world.bag.slots.items()))
    healer.use(world.bag, slot, entity, key)
    for n in range(28):
        world.step(0.25)
        if n == 15 and hurt_with:
            world.hurt(5.0, "test", hurt_with)
    return world.health.current


def test_heal_broken():
    with words(""):
        assert bandage(a_world(80.0)) == 80.0
        assert bandage(a_world(80.0), "bullet") == 75.0          # it healed on
    with words("heal_broken"):
        assert bandage(a_world(80.0)) == 80.0
        broken = bandage(a_world(80.0), "bullet")
        assert 20.0 < broken < 60.0, broken                      # what was given stays, the rest is lost
        assert bandage(a_world(80.0), "fall") == broken
        assert bandage(a_world(80.0), "hunger") == 75.0          # starving is no damage in the game
        world = a_world(80.0)
        bandage(world, "bullet")
        now = world.health.current
        assert bandage(world) == min(100.0, now + 60.0)          # the next bandage heals whole


# --- log_no_sprint and true_pace
def a_server(sprinting=True, movement="Walk", down=False, critical=False, log=None):
    anim = SimpleNamespace(sprinting=sprinting, movement=movement, version=0)
    world = sim.Simulation()
    world.spawn_player()
    c = combat.Combat(world, anim)
    c.speed = 425.0
    return SimpleNamespace(body_anim=anim, world=world, combat=c, body_tracker=None, timber=SimpleNamespace(hand=log),
                           health=SimpleNamespace(down=down, critical=critical))


def test_log_no_sprint():
    with words("", ALTA_RUN="scalar"):
        s = a_server(log=object())
        run_anim.feed(s, 127)
        assert s.run_anim.on
    with words("log_no_sprint", ALTA_RUN="scalar"):
        s = a_server(log=object())
        run_anim.feed(s, 127)
        assert not s.run_anim.on and s.run_anim.why == "carries a log"
        s.timber.hand = None
        run_anim.feed(s, 127)
        assert s.run_anim.on
        s.timber = None                                  # ALTA_TIMBER off
        run_anim.feed(s, 127)
        assert s.run_anim.on


def walked(server):
    """How far combat.py thinks the player went in a quarter of a second straight on."""
    server.combat._report, server.combat._ahead = server.world.reports, [0.0, 0.0]
    run_anim.feed(server, 127)
    for _ in range(round(0.25 * combat.INPUTS_A_SECOND)):
        server.combat.feed_input(0.0, 0.0, 127, 0)
    return server.combat._ahead[0] / (round(0.25 * combat.INPUTS_A_SECOND) / combat.INPUTS_A_SECOND)


def test_true_pace():
    cases = (("walk", a_server(sprinting=False), 425.0), ("sprint", a_server(), 637.5),
             ("crouch", a_server(sprinting=False, movement="Crouch"), 215.0),
             ("crawl", a_server(down=True), 106.25), ("badly hurt, Shift held", a_server(critical=True), 425.0))
    with words("", ALTA_RUN="scalar"):
        for name, server, _ in cases:
            assert abs(walked(server) - 425.0) < 0.01, name
    with words("true_pace", ALTA_RUN="scalar"):
        for name, server, speed in cases:
            assert abs(walked(server) - speed) < 0.01, (name, walked(server))
        bandaging, before = a_server(sprinting=False), medical._now
        medical._now = SimpleNamespace(server=bandaging, _slowed=True)
        try:
            assert abs(walked(bandaging) - 425.0 * 0.35) < 0.01
        finally:
            medical._now = before
    with words("true_pace", ALTA_RUN=""):                # no sprint is sent: the game walks on at its pace
        assert abs(walked(a_server()) - 425.0) < 0.01
    with words("true_pace", ALTA_RUN="scalar"):
        server = a_server()
        run_anim.feed(server, 127)
        assert server.combat.pace == 1.5
        os.environ["ALTA_GAME_NUMBERS"] = ""
        run_anim.feed(server, 127)
        assert server.combat.pace == 1.0


if __name__ == "__main__":
    named = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not named or name in named):
            test()
            print("ok", name)
