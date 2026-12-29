"""The game's own plaques (ds/world/world_plaque.py: ALTA_WORLD_PLAQUE), in
the whole server with the switches of run_everything.bat and a stand-in game. Standalone: python tests/test_world_plaque.py [part of a name]"""
import math
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import hud_status, inventory, lawless, loot, outlanders, producer, red_message, spawns, town_chests, treasure, world_events as W, world_plaque as P  # noqa: E402
from ds.world.chaser import Chaser                                              # noqa: E402
from tests.test_everything import switches                                      # noqa: E402  (sets the room of a message as well)
from tests.test_trade_play import F, Started                                    # noqa: E402


def started(**more):
    return Started(**{**switches(), "ALTA_SAVE": "0", "ALTA_ANCIENT_TREES": "0", "ALTA_OUTPOST_DEFENCE": "1", **more})


def go(g, at, seconds=0.5):
    g.server.world.player_moved(tuple(at[:3]))
    g.play(seconds=seconds)


def faults(g):
    return [x for x in g.faults.lines if any(w in x for w in ("PLAQUE", "CACHES", "EVENT", "LAWLESS", "DEFENCE", "BUNKER", "WORLD]"))] + (["errors in the world"] if g.server.world_errors else [])


def event_of(g, word):
    return next(e for e in W.of(g.server.world).events if e.word == word)


def plaques(g):
    return g.server.world.plaques


def ours(g):
    return sorted(n for n, e in g.server.world.producer.entities.items() if n in P.IDS and not e.leaving)


def told(g):
    """{script: (bits, values)} as the thing says it now."""
    one = plaques(g).shown
    return {script: (bits, values) for script, bits, values in one.want.rows(max(1, g.server.world.producer.frame_index))}


def bits_of(g):
    one = plaques(g).shown
    return spawns.encode_ds_data([{"id": n, "script": s, "state": dict(P._shape(s), branch_value=b, var_values=v)}
                                  for n, (s, b, v) in enumerate(one.want.rows(max(1, g.server.world.producer.frame_index)), 1)], 0).num_bits


def left(g, chaser):
    return chaser.value(g.server.world.producer.frame_index)


def places(g):
    chests = g.server.world.town_chests
    return [p for p in chests.places if chests.size[p.kind] == "medium" and (outlanders.tier(p) or 1) > 1]


# --- the event ---------------------------------------------------------------------------------------------------------------
def begin_caches(g):
    said = g.say("/event caches", 0.5)
    event = event_of(g, "caches")
    assert "in 15 seconds" in said and event.phase == "soon", (said, faults(g))
    event.left = 15.0
    return event


# --- the plaque --------------------------------------------------------------------------------------------------------------
def test_caches_plaque():
    with started(ALTA_EVENTS="caches", ALTA_WORLD_PLAQUE="caches") as g:
        w = g.server.world
        w.health.damage = lambda *a, **k: None
        go(g, w.player.position, 6.0)
        event = begin_caches(g)
        event.left = 40.0
        assert not ours(g), "nothing until he is there"
        go(g, event.place.at, 1.0)
        assert len(ours(g)) == 1 and not faults(g), faults(g)
        (bits, values), = told(g).values()
        assert bits == 0 and set(values) == {P.C_START} and abs(left(g, values[P.C_START]) - event.left) < 0.5
        event.left = 0.2
        g.play(seconds=1.0)
        (bits, values), = told(g).values()
        print("   bits of the script data", bits_of(g))
        assert event.phase == "on" and values[P.C_READY] is True and abs(left(g, values[P.C_LEFT]) - event.left) < 0.5
        assert not plaques(g).shown.due, "told again"
        number = ours(g)[0]
        at = event.place.at
        go(g, (at[0] + P.HIDE + 500.0, at[1], at[2]), 1.0)
        assert not ours(g), "he walked away"
        go(g, at, 1.0)
        assert ours(g) and ours(g) != [number], "a number is not used again at once"
        g.say("/event stop", 1.0)
        assert not ours(g) and not plaques(g).fault and not faults(g), faults(g)


def test_outpost_plaque():
    with started(ALTA_WORLD_PLAQUE="1") as g:
        w = g.server.world
        w.health.damage = lambda *a, **k: None
        go(g, w.player.position, 6.0)
        g.say("/event defence", 0.5)
        event = event_of(g, "defence")
        go(g, event.middle, 1.0)
        (bits, values), = told(g).values()
        assert bits == P.D_FAILED and set(values) == {P.D_START}
        first = bits_of(g)
        for _ in range(60):
            g.play(seconds=1.0)
            if event.phase == "on" and event.trend[1] >= 2:
                break
        assert event.trend[1] >= 2, event.says()
        g.play(seconds=1.5)
        _, values = told(g)[P.DEFENCE]
        assert values[P.D_READY] is True and values[P.D_COUNT] == plaques(g).shown.want.version[1]
        assert abs(left(g, values[P.D_LEFT]) - event.left) < 0.5 and abs(left(g, values[P.D_BAR]) - event.taken) < 0.05
        assert first < P.ROOM and bits_of(g) < P.ROOM
        print("   bits of the script data: soon", first, "running", bits_of(g))
        event.taken = 1.0
        g.play(seconds=1.5)
        assert not event.phase and not ours(g) and not faults(g), faults(g)


def test_bar():
    up, back, still = P._bar(100, 0.25, 0.05), P._bar(100, 0.25, -0.2), P._bar(100, 0.25, 0.0)
    a = 100 + round(1 / 0.016)
    assert abs(up.value(a) - 0.30) < 0.01 and abs(back.value(a) - 0.05) < 0.01 and still.value(a) == 0.25
    assert back.value(a * 10) == 0.0 and up.value(100_000) == 1.0 and P._bar(5, 1.0, 0.1).rate == 0.0
    assert isinstance(P._down(1, -3.0), Chaser) and P._down(1, -3.0).value(50) == 0.0


def test_bunker_plaque():
    with started(ALTA_WORLD_PLAQUE="bunker") as g:
        w = g.server.world
        w.health.damage = lambda *a, **k: None
        b = w.bunker
        go(g, w.player.position, 6.0)
        for _ in range(3):
            b.add_intel()
        for _ in range(40):
            g.play(seconds=1.0)
            if b.stage:
                break
        assert b.stage == 1, faults(g)
        go(g, b.middle, 1.0)
        assert b.stage == 2 and not ours(g), "nothing before a charge is set"
        b._planted(b.charges[0])
        g.play(seconds=1.0)
        (bits, values), = told(g).values()
        assert bits == P.D_FAILED and abs(left(g, values[P.D_LEFT]) - (b.hold() - b.charges[0].since)) < 0.5
        b.charges[0].since = b.hold()
        g.play(seconds=1.0)
        assert not ours(g) and not faults(g), faults(g)


def test_stronghold_plaque():
    with started(ALTA_WORLD_PLAQUE="stronghold") as g:
        w, chests = g.server.world, g.server.world.town_chests
        w.health.damage = lambda *a, **k: None
        go(g, w.player.position, 6.0)
        place = next(p for p in places(g) if "main" in town_chests.layouts()[p.kind])
        go(g, place.at, 2.0)
        need = chests.needs(place)
        assert need > 0 and ours(g), faults(g)
        (bits, poi), (name_bits, named) = told(g)[P.COMBAT_POI], told(g)[P.POI]
        assert bits == P.POI_BITS and name_bits == P.NAME_BITS and poi[P.P_NEEDS] == need and poi[P.P_KILLS] == 0
        assert poi[P.P_GROUP].netid == P.GROUPS[outlanders.tier(place)] and named[P.N_RADIUS] == 8_000.0
        number = named[P.N_NAME].number
        assert number in P.TEXT_NUMBERS and P._texts[hud_status.plain(place.name)] == number
        g.play(seconds=P.TEXT_SECONDS + 2.0)
        assert number not in producer.ANNOUNCED, "no room is lost for good"
        print("   bits of the script data", bits_of(g))
        chests.kills[place.key] = need
        g.play(seconds=1.5)
        assert told(g)[P.COMBAT_POI][1][P.P_KILLS] == need
        main = next(s for s in chests.spots[place.key] if s.sort == "main")
        main.gone = True
        g.play(seconds=1.0)
        assert P.P_LOOTED in told(g)[P.COMBAT_POI][1], "the game lets it fade"
        g.play(seconds=P.GOES + 1.5)
        assert not ours(g)
        g.play(seconds=2.0)
        assert not ours(g) and not faults(g), faults(g)


def test_bare_steps_and_count():
    with started(ALTA_EVENTS="caches", ALTA_WORLD_PLAQUE="bare,caches,poi0,count") as g:
        w, said, real = g.server.world, [], red_message.say
        w.health.damage = lambda *a, **k: None
        red_message.say = lambda text, *a, **k: said.append(text) or True
        try:
            go(g, w.player.position, 6.0)
            place = next(p for p in places(g) if "main" in town_chests.layouts()[p.kind])
            go(g, place.at, 2.0)
            need = w.town_chests.needs(place)
            line = treasure.defeat(need, outlanders.tier(place))
            assert said.count(line) == 1, said
            assert told(g) == {P.COMBAT_POI: (0, {}), P.POI: (0, {})}
            g.play(seconds=3.0)
            assert said.count(line) == 1, "once for each coming"
        finally:
            red_message.say = real
        event = begin_caches(g)
        go(g, event.place.at, 1.0)
        assert told(g) == {P.CACHES: (P.C_OVER, {})} and not faults(g), faults(g)


def test_test_plaque_and_no_room():
    with started(ALTA_WORLD_PLAQUE="caches", ALTA_WORLD_PLAQUE_TEST="8") as g:
        go(g, g.server.world.player.position, 5.0)
        assert not ours(g)
        g.play(seconds=6.0)
        assert ours(g) and set(told(g)[P.CACHES][1]) == {P.C_START}
        g.play(seconds=31.0)
        assert told(g)[P.CACHES][1][P.C_READY] is True and 40.0 < left(g, told(g)[P.CACHES][1][P.C_LEFT]) < 60.0
        g.play(seconds=62.0)
        assert not ours(g) and not faults(g), faults(g)
    with started(ALTA_WORLD_PLAQUE="outpost", ALTA_WORLD_PLAQUE_TEST="1") as g:
        room, g.server.world.room_bits = g.server.world.room_bits, 100
        go(g, g.server.world.player.position, 9.0)
        assert not ours(g) and not plaques(g).fault, "no room: it waits"
        g.server.world.room_bits = room
        g.play(seconds=1.0)
        assert ours(g)


def test_lost_and_rejoin():
    with started(ALTA_WORLD_PLAQUE="caches", ALTA_WORLD_PLAQUE_TEST="1") as g:
        go(g, g.server.world.player.position, 8.0)
        one, prod = plaques(g).shown, g.server.world.producer
        e, frame = prod.entities[one.number], prod.frame_index + 1
        for _ in range(200):
            assert e.ds_data(frame) is None or _ < 100
            frame += 1
        e.ds_lost()
        data = e.ds_data(frame)
        assert data is not None and data.told[2][0]["state"]["var_values"][P.C_START].frames == frame, "with the time of now"
        made = plaques(g)
        P.joined(g.server)                               # another join of the kept world
        assert plaques(g) is made and made.shown is None and g.server.world.life.managers.count(made) == 1


def test_a_fault_ends_only_the_plaque():
    with started(ALTA_WORLD_PLAQUE="caches", ALTA_WORLD_PLAQUE_TEST="1") as g:
        P.C_OVER, real = "no number", P.C_OVER
        try:
            os.environ["ALTA_WORLD_PLAQUE"] = "bare,caches"
            P.joined(g.server)
            go(g, g.server.world.player.position, 8.0)
            assert plaques(g).fault and not ours(g) and not g.server.world_errors
        finally:
            P.C_OVER = real


def test_a_challenges_reward_has_the_games_small_notice():
    """Checklist "Challenge completed banner": the start file has ALTA_PICKUP=notice, and that is the game's own popup."""
    from ds.world import pickup
    with started() as g:
        go(g, g.server.world.player.position, 6.0)
        made = pickup._now
        given = g.server.rewards.grant({"items": [["cloth", 2]], "money": {"coins": 5.0}}, "a challenge")
        g.play(seconds=1.5)
        cloth, coins = made.notices.get(pickup._known().get(inventory.ITEMS["cloth"]["asset_id"])), made.notices.get(350)
        assert given["items"] and cloth and cloth.count == 2 and coins and coins.count == 5.0, (given, made.notices)


def visit(words) -> str:
    """Every message of a visit with a stronghold and an attack in it, as one hash. In a process of its own: numbers are given out once for
    each process. All that chance decides is the same each time. (25 December 2026: the code before this file gave the same hash.)"""
    import hashlib
    import random
    out, real, chance = [], producer.WorldStateProducer.produce_frame_bits, random.Random

    class Fixed(chance):
        def __init__(self, seed=5):
            super().__init__(seed)

    def keep(self, *a, **k):
        w = real(self, *a, **k)
        out.append((w.num_bits, bytes(w.to_bytes())))
        return w
    random.seed(1)
    random.Random = random.SystemRandom = Fixed
    producer.WorldStateProducer.produce_frame_bits = keep
    with started(ALTA_WEATHER_SEED="5", **dict(word.split("=", 1) for word in words)) as g:
        g.play(seconds=3.0)
        go(g, places(g)[0].at, 4.0)
        g.say("/event defence", 0.5)
        g.play(seconds=6.0)
    return f"{len(out)} {hashlib.md5(repr(out).encode()).hexdigest()}"


def test_off_is_nothing():
    def run(*words):
        got = subprocess.run([sys.executable, os.path.abspath(__file__), "--visit", *words], capture_output=True, text=True, timeout=180,
                             env={**os.environ, "PYTHONHASHSEED": "0"})
        assert got.returncode == 0, got.stderr[-2000:]
        return got.stdout.split("VISIT ")[1].strip()
    plain = run()
    assert int(plain.split()[0]) > 100
    assert run("ALTA_WORLD_PLAQUE=0", "ALTA_EVENTS=0", "ALTA_WORLD_PLAQUE_TEST=1") == plain
    assert run("ALTA_WORLD_PLAQUE=1", "ALTA_WORLD_PLAQUE_TEST=1") != plain, "the comparison sees a plaque"


if __name__ == "__main__" and sys.argv[1:2] == ["--visit"]:
    print("VISIT", visit(sys.argv[2:]))
elif __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (len(sys.argv) < 2 or any(w in name for w in sys.argv[1:])):
            test()
            print("OK", name, flush=True)
