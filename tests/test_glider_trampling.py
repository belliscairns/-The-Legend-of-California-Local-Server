"""The glider and the trampling horse (ds/world/glider.py, trampling.py). Offline.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_glider_trampling.py"""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, glider as G, people, producer, trampling as R  # noqa: E402
from tests.test_trade_play import F, Started  # noqa: E402

SPACE = 20
FLYER = dict(ALTA_GLIDER="1", ALTA_EQUIPMENT="1", ALTA_DURABILITY="1")
RIDER = dict(ALTA_TRAMPLING="1", ALTA_HORSES="1", ALTA_MOUNTS="1", ALTA_COMBAT="1")


def flyer(g, key="glider_t2", now=1000.0):
    """The glider is on; a player who falls: drop(seconds, units a second) -> the health lost."""
    s, worn = g.server, g.server.equipment
    worn.worn["glider"] = (7777, key)
    s.durability.forget(7777)                            # what an earlier test wore down
    made = G._now
    assert made is not None and made.server is s, g.faults.lines
    made.over = lambda place: place[2]                   # flat land at height 0
    at = SimpleNamespace(z=20000.0, now=now)

    def drop(seconds, speed, dt=0.25):
        before = s.health.current
        for _ in range(round(seconds / dt)):
            at.now += dt
            s.world.clock += dt
            at.z = max(0.0, at.z - speed * dt)
            s.health.feed_location((100.0, 0.0, at.z), at.now)
            worn.step(dt)
        return before - s.health.current
    return s, worn, made, at, drop


def tap(s, *keys):
    G.feed_input(s, keys, False)
    G.feed_input(s, (), False)


def test_glider_opens_in_the_air_only_and_lands_softly():
    with Started(**FLYER) as g:
        s, worn, made, at, drop = flyer(g)
        drop(1, 0)
        tap(s, SPACE)
        assert not made.open, "a jump on the ground"
        drop(0.5, 400)
        tap(s, SPACE)
        assert not made.open, "not yet 0.66 s in the air"
        drop(0.5, 700)
        tap(s, SPACE)
        assert made.open and worn.gliding and s.durability.state[7777]["now"] == s.durability.most("glider_t2") - 1
        assert drop(26, 780) == 0 and not made.open and not worn.gliding, "down, unhurt, and closed by itself"
        spent = s.durability.most("glider_t2") - s.durability.state[7777]["now"]
        assert 20 <= spent <= 28, spent


def fall(s, at, drop, height):
    """A real free fall from here down to the ground, as FallWatch wants it."""
    at.z, speed, lost = height, 0.0, 0.0
    drop(0.5, 0)
    while at.z > 0:
        lost += drop(0.25, speed + 0.125 * 1568)
        speed += 0.25 * 1568
    return lost + drop(1.0, 0)


def test_closed_by_hand_the_fall_counts_again():
    with Started(**FLYER) as g:
        s, worn, made, at, drop = flyer(g)
        assert fall(s, at, drop, 1400.0) >= 100 * 0.5, "without opening it hurts"
        s.health.restore()
        at.z = 9000.0
        drop(0.5, 0), drop(1.0, 700)
        tap(s, SPACE)
        assert made.open
        tap(s, F)
        assert made.open, "not within the first half second"
        drop(1, 780)
        tap(s, F)
        assert not made.open and not worn.gliding
        tap(s, SPACE)
        assert not made.open, "half a second of cooldown"
        assert fall(s, at, drop, 1400.0) >= 50


def test_a_broken_one():
    with Started(**FLYER) as g:
        s, worn, made, at, drop = flyer(g)
        s.durability._put(7777, "glider_t2", 3.0, 0.0)
        drop(0.5, 0), drop(1.0, 700)
        tap(s, SPACE)
        assert made.open
        drop(4, 700)
        assert made.open and made.broke and made.numbers() == (0.5, 1500.0)
        while at.z > 300:
            at.z = max(300.0, at.z - 2500)
            drop(0.25, 400)
        lost = drop(2, 700)
        assert 25 < lost < 40 and not made.open, lost
        drop(0.5, 0)
        at.z = 9000.0
        drop(0.5, 0), drop(1.0, 700)
        tap(s, SPACE)
        assert not made.open and "broken" in " ".join(str(x) for x in s.panels.chat.lines), "it says why"


def body_scripts(s):
    e = s.world.producer.entities[s.body_entity_id or 3]
    return e


def test_the_flight_is_off_and_can_be_written():
    from ds.world import panels
    with Started(**FLYER) as g:
        assert G.with_copies([(1, 12, {})]) == [(1, 12, {})] and G.live_state(1872, {}, 3, {1872: 5, 382: 6}) is None
    with Started(ALTA_GLIDER_FLIGHT="1", **FLYER) as g:
        s, worn, made, at, drop = flyer(g)
        numbers = s.panels._instances[1]
        assert {1872, 382} <= set(numbers), "both are on the body from the join on"
        sizes = {}
        for state in ("closed", "open", "closed again"):
            if state == "open":
                drop(0.5, 0), drop(1.0, 700)
                before = s.panels.version
                tap(s, SPACE)
                assert made.open, (made.why_not(), g.faults.lines)
                assert s.panels.version > before, "the body data goes out again"
            if state == "closed again":
                drop(1.0, 700), tap(s, F)
            rows = G.with_copies([(1, 12, {})])
            told = [(n, net, G.live_state(net, st, 3, {1872: 2, 382: 3})) for n, net, st in rows[1:]]
            assert told[1][2]["parent"] == 2
            sizes[state] = producer.encode_ds_payload(told, producer.DS_SYNC_SIMULATED).num_bits
            g.play(seconds=0.6)                          # and the whole server sends it
        assert sizes["open"] > sizes["closed"] == sizes["closed again"], sizes
        assert not [x for x in g.faults.lines if "GLIDER" in x or "refused" in x or "failed" in x], g.faults.lines


def start_file():
    """The switches of run_everything.bat, read here as tests/test_everything.py does."""
    import re
    bat = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "switches/base_switches.bat")
    found = dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', open(bat, encoding="utf-8").read(), re.M))
    assert {"ALTA_POSE", "ALTA_DOWNED_QUIET", "ALTA_WALK_SPEED", "ALTA_EQUIPMENT"} <= set(found)
    return found


def mover_rows(act, **settings):
    """What member 21 of the mover (12) was in every message with the body's scripts: act(g, told)."""
    told, real = [], producer.encode_ds_data

    def spy(instances, *args, **more):
        told.extend((state.get("var_values") or {}).get(G.SCALAR) for _n, net, state in instances
                    if net == G.MOVER and state.get("var_members") == G.MOVER_MEMBERS)
        return real(instances, *args, **more)
    producer.encode_ds_data = spy
    try:
        with Started(**settings) as g:
            act(g, told)
            assert not [x for x in g.faults.lines if "GLIDER" in x or "refused" in x or "failed" in x], g.faults.lines
    finally:
        producer.encode_ds_data = real


def test_only_first_bits_are_sent():
    """The link inside the mover's interface (10) and the trail (12) never go out; the bits of the calls only with "call"."""
    bits = {}
    for word in ("", "call"):
        with Started(ALTA_GLIDER_FLIGHT="1", ALTA_GLIDER_BITS=word, **FLYER) as g:
            s, worn, made, at, drop = flyer(g)
            drop(0.5, 0), drop(1.0, 700)
            tap(s, SPACE)
            assert made.open
            both = {1872: 5, 382: 6}
            bits[word] = [G.live_state(net, {"parent": 0}, 3, both)["branch_value"] for net in (1872, 382)]
    assert bits[""] == [0, 1 << 0 | 1 << 8 | 1 << 9 | 1 << 38]
    assert bits["call"] == [1 << 2, bits[""][1] | 1 << 11 | 1 << 34]
    assert not any(owner & (1 << 10 | 1 << 12) for _root, owner in bits.values()) and G.OWNER_NEVER == 1 << 10


def test_the_movers_factor():
    """The glider's speed while it is open, as the number the mover multiplies with; 1 again after it; not without the flight."""
    from ds.world import run_anim

    def act(g, told):
        s, worn, made, at, drop = flyer(g, "glider_t3")
        g.play(seconds=0.5)
        usual = told[-1]
        assert usual in (None, 1.0), usual
        drop(0.5, 0), drop(1.0, 700)
        tap(s, SPACE)
        g.play(seconds=0.2)
        assert made.open and told[-1] == 2.0, told[-3:]
        s.durability._put(7777, "glider_t3", 0.0, 0.0)       # it breaks in the air: the game is told without a key
        before = s.panels.version
        drop(0.5, 700)                                       # it wears out after the first report; the second one tells it
        assert made.broke and s.panels.version == before + 1, (made.broke, before, s.panels.version)
        drop(0.25, 700)
        assert s.panels.version == before + 1, "once"
        g.play(seconds=0.2)
        assert told[-1] == 0.5, told[-3:]
        made._stop("test")
        g.play(seconds=0.2)
        assert told[-1] == 1.0, told[-3:]
    mover_rows(act, ALTA_GLIDER_FLIGHT="1", **FLYER)

    def off(g, told):
        s, worn, made, at, drop = flyer(g, "glider_t3")
        drop(0.5, 0), drop(1.0, 700)
        tap(s, SPACE)
        g.play(seconds=0.5)
        assert made.open and set(told) <= {None, 1.0}, set(told)
        assert not {1872, 382} & set(s.panels._instances[1])
    mover_rows(off, **FLYER)

    def sprinting(g, told):
        s, worn, made, at, drop = flyer(g)
        state = {"var_members": G.MOVER_MEMBERS, "var_values": {G.SCALAR: 1.0}}
        drop(0.5, 0), drop(1.0, 700)
        tap(s, SPACE)
        s.run_anim = run_anim.Run(s.body_anim)
        s.run_anim.on = True
        assert G.body_state(s, 12, state)["var_values"][G.SCALAR] == 2.0, "1.5 + 1.5 - 1"
        s.run_anim.on = False
        assert G.body_state(s, 12, state)["var_values"][G.SCALAR] == 1.5
        assert G.body_state(s, 9, state) is state and G.body_state(None, 12, state) is state
        made._stop("test")
        last = {**state, "var_values": {G.SCALAR: 1.5}}
        assert G.body_state(s, 12, last)["var_values"][G.SCALAR] == 1.0 and G.body_state(s, 12, last) is last
    mover_rows(sprinting, ALTA_GLIDER_FLIGHT="1", ALTA_RUN="scalar", **FLYER)


def test_it_opens_as_early_as_in_the_game():
    """A real free fall: the reports come four times a second, the 0.66 s are counted from where it began."""
    with Started(**FLYER) as g:
        s, worn, made, at, drop = flyer(g)
        drop(0.5, 0)
        speed, opened = 0.0, None
        for k in range(1, 8):
            drop(0.25, speed + 0.125 * 1568)
            speed += 0.25 * 1568
            if made.why_not() == "" and opened is None:
                opened = 0.25 * k
        assert opened == 0.75, opened


def test_the_flight_beside_everything_in_the_start_file():
    """run_everything.bat (ALTA_POSE, ALTA_DOWNED_QUIET, ALTA_WALK_SPEED=425 ...) with both switches of the glider and the emotes:
    no instance number twice on the body, nothing left out of a message, no fault."""
    from ds.server import DSProtocol
    from tests.test_clicks import prod_of
    many, real, room = [], producer.encode_ds_data, DSProtocol.WORLD_MESSAGE_BITS_MAX
    from tests import test_everything                        # it sets the room of a message to the start file's
    assert test_everything.DSProtocol is DSProtocol
    DSProtocol.WORLD_MESSAGE_BITS_MAX = test_everything.bunch.SPLIT_PIECE_BITS * test_everything.world_packets(
        start_file().get("ALTA_WORLD_PACKETS"))

    def spy(instances, *args, **more):
        if any(net == G.ROOT for _n, net, _s in instances):
            many.append([n for n, _net, _s in instances])
        return real(instances, *args, **more)
    producer.encode_ds_data = spy
    try:
        with Started(**{**start_file(), "ALTA_START_KIT": "test", "ALTA_GLIDER_FLIGHT": "1", "ALTA_EMOTES": "play", **FLYER}) as g:
            s, worn, made, at, drop = flyer(g)
            g.play(seconds=1.0)
            drop(0.5, 0), drop(1.0, 700)
            tap(s, SPACE)
            assert made.open, made.why_not()
            g.play(seconds=0.5)
            s._command("/emote dance")
            g.play(seconds=1.0)
            s._command("/emote stop")
            s.world.hurt(1000.0, "test")
            g.play(seconds=0.5)
            assert not made.open and not worn.gliding, "down or dead closes it"
            assert many and all(len(n) == len(set(n)) for n in many), many[-1]
            prod = prod_of(s, g.game)
            assert not prod.failures and not prod._crowded and not g.faults.lines, (prod.failures, prod._crowded, g.faults.lines)
    finally:
        producer.encode_ds_data, DSProtocol.WORLD_MESSAGE_BITS_MAX = real, room


def test_a_glider_is_given_worn_saved_and_there_after_a_rejoin():
    from tests import test_world_save as W
    kept = dict(os.environ)
    try:
        with W.Clock() as clock:
            settings = dict(W.WORN, ALTA_GIVE_COMMANDS="1", ALTA_GLIDER="1", ALTA_GLIDER_FLIGHT="1")
            v = W.One("glider", clock, **settings).join()
            W.given(v, "glider_t2")
            assert W.bag(v).get("glider_t2") == 1
            worn = v.s.equipment
            assert "no glider_t3" in v.s._command("/gear on glider_t3")
            W.say(v, "/gear on glider_t2")                   # what a right click does, for a run without a mouse
            assert worn.worn["glider"][1] == "glider_t2" and "glider_t2" not in W.bag(v)
            v.s.durability.use(worn.worn["glider"][0], "glider_t2", "melee", 40.0)
            left = W._wear_of(v, "glider_t2")
            assert left < v.s.durability.most("glider_t2") == 200, left
            first = G._now
            first._up = worn.gliding = True                  # the player leaves in the air
            v.play(None, 1.0)
            left = W._wear_of(v, "glider_t2")                # a second in the air more
            v.leave()
            for again in (False, True):                      # the same server; one that was started again
                w = W.One("glider", clock, **settings) if again else v
                w.join()
                assert w.s.equipment.worn["glider"][1] == "glider_t2" and "glider_t2" not in W.bag(w), (again, w.s.equipment.worn)
                assert W._wear_of(w, "glider_t2") == left, (again, left, W._wear_of(w, "glider_t2"))
                assert G._now is not first and not G._now.open and not w.s.equipment.gliding, "closed after a rejoin"
                assert not w.s.errors and not w.s.world_errors, (w.s.errors, w.s.world_errors)
                w.leave()
    finally:
        os.environ.clear()
        os.environ.update(kept)


def rider(g):
    """On a horse that gallops, before two bandits: ride(x) reports the next place."""
    s = g.server
    stable, riding = s.stable, s.riding
    from ds.world.horses import Animal
    x, y, z = s.world.player.position
    stable.animal = Animal(1, "horse", "Horse", (x, y, z), health=100.0, max_health=100.0, stats={"strength": 3})
    riding.state, riding.gait = "Ride", "gallop"
    who = [n for n, t in s.world.things.items() if t.key in ("pistol_tier2", "carbine_tier3", "bow")]
    assert who, [t.key for t in s.world.things.values()]
    return s, stable, riding, who


def test_trampling():
    with Started(**RIDER) as g:
        s, stable, riding, who = rider(g)
        made, c, told = R._now, s.combat, []
        assert made is not None, g.faults.lines
        spot = {n: (s.world.things[n].place) for n in who}
        full = {n: c.full_health(s.world.things[n]) for n in who}
        n, (bx, by, bz) = who[0], spot[who[0]]
        for other in who[1:]:
            c.dead.add(other)
        played = []
        c._play = lambda thing, clip, stays=False: played.append(clip)

        def ride(x, seconds=0.25):
            s.world.clock += seconds
            s.world.player.position = (x, by, bz)
            made.look()
        riding.gait = "trot"
        for k in range(8):
            ride(bx - 1000 + 250 * k)
        assert s.world.things[n].health in (None, full[n]), "a trot runs nobody down"
        riding.gait = "gallop"
        ride(bx - 1000)
        ride(bx - 740), ride(bx - 480)
        assert made.count == 0
        ride(bx - 220), ride(bx + 40), ride(bx + 300), ride(bx + 560)
        hurt = c._felt(n, 75.0)
        assert made.count == 1 and abs(full[n] - s.world.things[n].health - hurt) < 0.01, "once, 30 x 2.5"
        assert abs(100.0 - stable.animal.health - 20.0 * R.self_share(full[n])) < 0.01
        assert played and "Heavy" in played[0][0], "the flinch that was seen"
        s.world.things[n].health = 1.0
        events.listen(lambda what, facts: told.append(facts), "kill")
        ride(bx + 820), ride(bx + 500), ride(bx + 200), ride(bx - 100)
        assert n in c.dead and told[-1]["damage_type"] == "Trample" and c.kill_facts is None, told
        assert not [x for x in g.faults.lines if "TRAMPLE" in x], g.faults.lines


def test_trample_numbers():
    assert [R.self_share(h) for h in (40, 80, 140, 200, 900)] == [1, 1, 1.5, 2, 2]
    assert all(people.clip_number(R._H % (k, k, side)) for k, side in R.SECONDS)
    with Started(ALTA_TRAMPLING_CLIPS="1", **RIDER) as g:
        s, stable, riding, who = rider(g)
        stable.animal.traits, stable.animal.stats = ("MoreTrampleDamage",), {"strength": 1}
        n = who[0]
        full = s.combat.full_health(s.world.things[n])
        R._now.trample(n, (1.0, 0.0, 0.0), s.combat, stable)
        assert abs(full - s.world.things[n].health - s.combat._felt(n, 60.0)) < 0.01, "Brute: twice as much"
        g.play(seconds=1.0)
        assert not [x for x in g.faults.lines if "TRAMPLE" in x or "refused" in x or "failed" in x], g.faults.lines


def test_off():
    with Started(ALTA_EQUIPMENT="1") as g:
        assert G._now is None and R._now is None
        assert G.seen(g.server.health, (0, 0, 0), 1234.0) == 1234.0


if __name__ == "__main__":
    bad = 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print("ok", name)
            except Exception:
                import traceback
                traceback.print_exc(limit=-3)
                print("FAILED", name)
                bad += 1
    sys.exit(bad)
