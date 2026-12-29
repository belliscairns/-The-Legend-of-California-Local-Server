"""Health on the server: falls found in the game's own reports, damage, and the update sent to the game."""
from ds.world import health as H, producer, script_state, sim

import os


def _registry():
    if not sim.ADIC_RECORDS:
        from ds.server import DSProtocol
        DSProtocol(log_level="off")                  # finds and loads Alta.adic


def fall(watch, top, height, gap=0.25, late=0.0):
    """Landing speeds found for one free fall: one report per 0.25 s of game time, arriving every `gap` s; the
    player leaves the ledge `late` s after a report."""
    out = []
    for k in range(30):
        z = max(top - height, top - 0.5 * H.GRAVITY * max(0.25 * k - late, 0.0) ** 2)
        got = watch.feed((1000.0 + 50 * k, 0.0, z), 10.0 + gap * k)
        if got is not None:
            out.append(got)
    return out


def test_a_fall_is_found_once_with_its_landing_speed():
    for height in (350.0, 420.0, 700.0, 1280.0, 3000.0):
        want = (2 * H.GRAVITY * height) ** 0.5
        for late in (0.0, 0.05, 0.1, 0.15, 0.2, 0.24):
            for gap in (0.25, 0.01):                 # evenly spaced, and arriving in one bunch
                got = fall(H.FallWatch(), 5000.0, height, gap, late)
                assert len(got) == 1 and abs(got[0] - want) < 0.02 * want, (height, late, gap, got, want)


def test_the_drop_of_run_022845():
    """The body started 700 above the beach: the heights and times as the game reported them."""
    w = H.FallWatch()
    got = [w.feed((1000.0, 5.0, float(z)), t) for t, z in ((1.59, 714), (1.87, 714), (2.14, 689), (2.40, 513),
           (2.68, 233), (2.93, -5), (3.20, 15), (3.46, 15))]
    got = [v for v in got if v is not None]
    assert len(got) == 1 and abs(got[0] - (2 * H.GRAVITY * 700) ** 0.5) < 30, got


def test_uneven_arrival_does_not_split_a_fall():
    """Run 021202: a fall of 12 m counted twice, once in the air, when reports came 0.23 to 0.28 s apart."""
    w, now, got = H.FallWatch(), 0.0, []
    for k in range(12):
        now += (0.28, 0.23, 0.25, 0.27, 0.22)[k % 5]
        v = w.feed((1000.0, 5.0, max(0.0, 1200.0 - 0.5 * H.GRAVITY * (0.25 * k) ** 2)), now)
        got += [] if v is None else [v]
    assert len(got) == 1 and abs(got[0] - 1940) < 40, got


def test_the_owners_jump_of_22_december():
    """Run 022109: two falls of about 4.2 m that the first version called harmless or missed. Heights as reported."""
    p = H.PlayerHealth()
    first = [453, 450, 346, 147, 40, 31, 30, 30]
    second = [459, 438, 321, 107, 40, 31, 30, 30]
    for k, z in enumerate(first + [30, 60, 120, 200, 280, 350, 400, 430] + second):
        p.feed_location((1000.0 + 50 * k, 5.0, float(z)), 0.25 * k)
        if k == len(first) - 1:
            assert 85 < p.current < 95 and p.version == 1, p.current
    assert 75 < p.current < 85 and p.version == 2, p.current


def test_slopes_the_spawn_and_teleports_are_not_falls():
    w = H.FallWatch()
    assert all(w.feed((150.0 * k, 0.0, 5000.0 - 150.0 * k), 0.25 * k) is None for k in range(30))
    w = H.FallWatch()                                # the view goes from the world origin to the body
    for k, at in enumerate([(0.0, 0.0, 0.0), (-282037.5, -89212.2, -900.0), (-282037.5, -89212.2, -900.0)]):
        assert w.feed(at, 0.25 * k) is None
    w = H.FallWatch()
    for k, at in enumerate([(0.0, 5.0, 9000.0), (5000.0, 5.0, 10.0), (5000.0, 5.0, 10.0)]):
        assert w.feed(at, 0.25 * k) is None


def test_damage_and_states():
    # The game's own curve (C_FallDamage): its points, one between them, and past its end.
    assert [H.fall_damage(v) for v in (0, 1000, 1400, 1800, 2100, 5000, 9000)] == [0, 0, 25, 50, 100, 100, 100]
    p = H.PlayerHealth()
    assert not p.wounded and p.version == 0
    p.damage(60, "test")
    assert p.wounded and not p.critical and p.version == 1
    p.damage(78, "test", now=10.0)
    assert p.current == 0 and p.version == 2
    p.damage(5, "test")                              # already down
    assert p.version == 2
    p.feed_location((1.0, 1.0, 1.0), 14.0)
    assert p.current == 0
    p.feed_location((1.0, 1.0, 1.0), 15.0)
    assert p.current == 100 and p.version == 3


def test_the_records_carry_the_new_number():
    _registry()
    p = H.PlayerHealth()
    state = script_state.state_for(sim.ADIC_RECORDS[279], 2)
    full = p.hud_values()
    p.damage(78.2, "test")
    vals = H.live_values(279, state, p)
    assert vals == {33: 100.0, 34: 21.8, 35: 100.0, 39: True, 40: True}, vals
    assert H.live_values(12, state, p) == {}
    assert H.live_values(45, script_state.state_for(sim.ADIC_RECORDS[45], 2), p)[14] == 21.8
    a, b = (producer.encode_ds_data([(1, 279, dict(state, var_values=v))], 2) for v in (full, vals))
    assert (a.num_bits, bytes(a.to_bytes())) != (b.num_bits, bytes(b.to_bytes()))


def test_the_server_sends_health_once_per_change():
    """The real path: a client that is in the world, with what the server hands the encoder recorded."""
    from ds.server import DSProtocol
    for k in [k for k in os.environ if k.startswith("ALTA_")]:
        del os.environ[k]
    seen, real = [], producer.encode_ds_data

    def spy(instances, mode=1, frame_offset=0, main_entity_value=None):
        if any(i[1] == 279 for i in instances):
            hud = next(i[2] for i in instances if i[1] == 279)["var_values"]
            seen.append((hud[34], frame_offset, [i[1] for i in instances]))
        return real(instances, mode, frame_offset=frame_offset, main_entity_value=main_entity_value)

    producer.encode_ds_data = spy
    try:
        p = DSProtocol(log_level="off")
        p.transport = type("T", (), {"sent": [], "sendto": lambda s, d, a: s.sent.append(d)})()
        p.codec.framing.aesgcm_loaded = False
        addr = ("127.0.0.1", 50000)
        p._start_world_heartbeat(addr)
        t0 = p.world_ready[addr][0]
        del seen[:1]                                     # asked how much room it takes, before the first message
        for n in range(1, 6):
            p.send_world_heartbeats(now=t0 + n)
        assert [s[:2] for s in seen] == [(100.0, 0)], seen
        p.health.damage(78.2, "fell 12.8 m")
        for n in range(6, 12):
            p.send_world_heartbeats(now=t0 + n)
    finally:
        producer.encode_ds_data = real
    assert [s[:2] for s in seen] == [(100.0, 0), (21.8, 0)], seen
    assert seen[0][2] == seen[1][2] and 976 in seen[1][2]     # the whole body again, not just the HUD
    assert max(len(d) for d in p.transport.sent) < 1200


def test_the_test_hit():
    os.environ["ALTA_HEALTH_HIT"] = "60@14"
    try:
        p = H.PlayerHealth()
    finally:
        del os.environ["ALTA_HEALTH_HIT"]
    p.feed_location((0.0, 0.0, 0.0), 0.0)
    p.feed_location((5.0, 5.0, 5.0), 10.0)
    p.feed_location((5.0, 5.0, 5.0), 23.0)
    assert p.current == 100
    p.feed_location((5.0, 5.0, 5.0), 24.0)
    p.feed_location((5.0, 5.0, 5.0), 40.0)
    assert p.current == 40 and p.wounded and p.version == 1


def test_the_component_the_bar_follows():
    from ds.world import vitals
    p = H.PlayerHealth()
    p.damage(60, "test")
    kinds = {n: k for n, k, _ in vitals.COMPONENT_HEALTH_VARS}
    assert kinds["HealthCurrent"] == kinds["HealthMax"] == kinds["HealthMaxFinal"] == "number"
    sent = H.component_values(18, p)
    assert (sent[4], sent[5], sent[6], sent[7], sent[17]) == (40.0, 0.4, 100.0, 100.0, True)
    assert H.component_values(23, p)[7] == 40.0
    # the branch bits: ready (4), then healthy (6), wounded (7), wounded and critical (7, 8)
    assert [H.component_branch(H.PlayerHealth(current=c)) for c in (100, 51, 50, 30, 25, 0)] == [
        0x50, 0x50, 0x90, 0x90, 0x190, 0x190]
    assert H.component_values(5, p) == {}


def test_recipes_can_be_named():
    from ds.server import DSProtocol
    from ds.world.producer import ds_asset_id
    path = "/Game/Alta/Gameplay/Core/Components/Life/DR_Component_Health"
    os.environ["ALTA_EXTRA_RECIPES"] = path
    try:
        p = DSProtocol(log_level="off")
        p.transport = type("T", (), {"sendto": lambda s, d, a: None})()
        p.codec.framing.aesgcm_loaded = False
        p._start_world_heartbeat(("127.0.0.1", 50000))
    finally:
        del os.environ["ALTA_EXTRA_RECIPES"]
    named = [e for e in p.world_ready[("127.0.0.1", 50000)][1].entities.values() if e.entity_id == 90]
    assert len(named) == 1 and named[0].ds_data is None
    assert ds_asset_id(path + ".DR_Component_Health")


def test_the_health_component_goes_out_and_follows_the_damage():
    from ds.server import DSProtocol, BODY_SCRIPT_DEFAULTS
    from ds.world import script_state, sim, producer
    p = DSProtocol(log_level="off")
    if script_state.state_for(sim.ADIC_RECORDS[34], 2) is None:
        return                                    # the game's own shapes are not on this machine
    seen, real = [], producer.encode_ds_data
    producer.encode_ds_data = lambda i, *a, **k: seen.append({n: s for _x, n, s in i}) or real(i, *a, **k)
    assert ",34:50" in BODY_SCRIPT_DEFAULTS["ALTA_BODY_EXTRA_SCRIPTS"]      # on by default
    try:
        p.transport = type("T", (), {"sendto": lambda s, d, a: None})()
        p.codec.framing.aesgcm_loaded = False
        p._start_world_heartbeat(("127.0.0.1", 50000))
        p.health.damage(60, "test")
        p.world_ready[("127.0.0.1", 50000)][1].entities[3].ds_data(500)
    finally:
        producer.encode_ds_data = real
    ours = [s[34] for s in seen if 34 in s]
    assert (ours[0]["branch_bits"], ours[0]["branch_value"], ours[0]["var_values"][4]) == (27, 0x50, 100.0)
    assert (ours[-1]["branch_value"], ours[-1]["var_values"][4]) == (0x90, 40.0)


def test_death_and_respawn_behind_the_switch():
    os.environ.pop("ALTA_DOWNED", None)
    off = H.PlayerHealth()
    off.damage(100, "test", now=1.0)
    assert not off.death and not off.dead and not off.down, "switched off: the refill of before, see test_damage_and_states"
    os.environ["ALTA_PLAYER_DEATH"] = "1"
    try:
        world = sim.Simulation(health=H.PlayerHealth())
    finally:
        del os.environ["ALTA_PLAYER_DEATH"]
    world.start = (10.0, 20.0, 30.0)
    world.spawn_player()
    died = []
    world.on_player_died(lambda: 1 / 0)                  # one listener that fails does not stop the next
    world.on_player_died(lambda: died.append(1))
    world.player.position = far = (500.0, 500.0, 40.0)
    p = world.health
    p.damage(100, "test", now=10.0)
    assert p.current == 0 and p.dead and p.down and died == [1] and p.deaths == 1
    p.damage(5, "test", now=11.0)
    assert died == [1] and world.heal(50) == 0, "nothing hurts or heals the dead"
    p.feed_location(far, 10.0 + H.RESPAWN_SECONDS - 0.1)
    assert p.current == 0 and p.dead and world.respawns == 0, "no refill while dead"
    p.feed_location(far, 10.0 + H.RESPAWN_SECONDS)
    assert p.current == p.maximum and not p.dead and not p.down
    assert world.player.position == (10.0, 20.0, 30.0) and world.respawns == 1 and died == [1]
    p.damage(100, "test", now=40.0)
    assert died == [1, 1] and p.deaths == 2


for name, fn in list(globals().items()):
    if name.startswith("test_"):
        fn()
        print("ok", name)
