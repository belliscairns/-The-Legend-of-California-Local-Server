"""The trail behind an arrow (ALTA_ARROW_TRAIL, ds/world/arrow_trail.py). Offline: the whole server with a stand-in for the game;
nothing here says that the game shows it. Standalone: `python tests/test_arrow_trail.py [names]`."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import arrow_trail as A, barrel, people, producer, sim, weapons  # noqa: E402
from tests.test_barrel import PLAYED, _Heard  # noqa: E402
from tests.test_clicks import play  # noqa: E402
from tests.test_weapons import _run  # noqa: E402

BOW = {**PLAYED, "ALTA_WEAPON": "wooden_bow", "ALTA_BOW_DRAW": "0"}


def streaks(heard):
    return [t for t in heard.told if t[0] == barrel.BULLET]


def test_the_words_and_the_games_names():
    before = os.environ.get(A.SWITCH)
    try:
        for said, want in (("", set()), ("0", set()), ("1", {"mine", "theirs"}), ("mine", {"mine"}), ("theirs, x", {"theirs"})):
            os.environ[A.SWITCH] = said
            assert A.words() == want, said
    finally:
        os.environ.pop(A.SWITCH, None)
        if before is not None:
            os.environ[A.SWITCH] = before
    weapons.recorded(barrel.BULLET)
    assert people.number_of(A.TRAIL) == 212
    assert [sim.ADIC_RECORDS[barrel._word(w)] for w in (A.MY_SOCKET, A.THEIR_SOCKET)] == ["barrel_end", "sound_default"]


def test_the_players_arrow_has_a_trail():
    """Ready before the shot, from the bow in the hand, with the arrow all the way, off after it stuck, and again."""
    with _Heard() as heard:
        def act(server, game, clock):
            play(server, game, clock, seconds=2.0)
            entities = server.world.producer.entities
            assert set(A.NUMBERS) <= set(entities), "ready before the first shot"
            assert 212 in server.combat.barrel.warmed, "the effect is loaded"
            for _ in range(2):
                del heard.told[:]
                server.combat.pitch = -4.0
                server.combat.fire("wooden_bow")
                (arrow,) = [server.world.things[n] for n in server.combat.tracer.arrows[-1:]]
                one = max(server.combat.arrow_trails.helpers, key=lambda h: h.began)
                far, seen = 0.0, 0
                for _ in range(12):
                    play(server, game, clock, seconds=1 / 30)
                    if one.bits == barrel.FLIES:
                        seen += 1
                        far = max(far, math.dist(entities[one.number].position, arrow.entity.position))
                assert seen >= 3 and far < 30.0 + 6000 / 30 * 1.5, ("it stays with the arrow", seen, far)
                play(server, game, clock, seconds=4.0)
                fly, hit, gone = streaks(heard)
                assert (fly[2], hit[2], gone[2]) == (barrel.FLIES, barrel.LANDED, 0) and hit[3][barrel.HIT] is True
                hand, handle = server.body_anim, fly[3][barrel.HANDLE]
                assert (handle.entity, handle.instance) == (hand.mesh_owner, hand.mesh_instance) and hand.mesh_instance
                assert fly[3][barrel.DATA].values[barrel.TRAIL].netid == 212
                assert one.way is None and not one.bits
            assert server.world_errors == 0
            print("   bits of a message:", fly[4], hit[4], gone[4])
        _run({**BOW, A.SWITCH: "1"}, act)


def test_off_nothing_is_there():
    for more in ({}, {A.SWITCH: "0"}, {A.SWITCH: "theirs"}):
        with _Heard() as heard:
            def act(server, game, clock):
                play(server, game, clock, seconds=1.0)
                server.combat.fire("wooden_bow")
                play(server, game, clock, seconds=1.0)
                assert not set(A.NUMBERS) & set(server.world.producer.entities) and not streaks(heard)
                assert server.combat.tracer.flown == 1
            _run({**BOW, **more}, act)


def test_off_the_bytes_are_as_before():
    """The same visit with a bow shot, switch off, and with every hook of this file taken out: the same world messages."""
    import hashlib
    import random
    real = {n: getattr(A, n) for n in ("look", "mine", "draws", "theirs", "ends")}

    def visit() -> tuple:
        out = []

        def act(server, game, clock):
            play(server, game, clock, seconds=1.0)
            server.combat.fire("wooden_bow")
            play(server, game, clock, seconds=2.0)
            sent = [b for b in game.bunches() if b["channel"] == 3]
            out.append((len(sent), hashlib.sha256(b"".join(bytes(b["payload"]) for b in sent)).hexdigest()))
        random.seed(5)
        _run({**BOW, A.SWITCH: "0"}, act)
        return out[0]
    off = visit()
    try:
        for name in real:
            setattr(A, name, lambda *_: None)
        without = visit()
    finally:
        for name, one in real.items():
            setattr(A, name, one)
    print("   ", *off)
    assert off == without and off[0] > 50


def test_no_room_no_trail_and_the_arrow_flies():
    def act(server, game, clock):
        server.world.room_bits = server.world.used_bits(wild=False) + 1000       # the messages are nearly full
        os.environ[A.SWITCH] = "1"                       # _run puts it back
        play(server, game, clock, seconds=0.5)
        trails = server.combat.arrow_trails
        assert not trails.helpers and not set(A.NUMBERS) & set(server.world.producer.entities)
        server.world.room_bits = None
        server.combat.fire("wooden_bow")
        assert server.combat.tracer.flown == 1 and server.world_errors == 0
        play(server, game, clock, seconds=A.ASKS_AGAIN + 0.5)
        assert trails.helpers and not trails.dead, "with room again they come (bug 59: it was for good)"
    _run({**BOW, A.SWITCH: "0"}, act)


def test_the_outlanders_arrows_have_one():
    """In a whole server: from the bow in his hands, at his place and not across the land, cut short where it meets the player;
    and after a second join of the game again."""
    import test_world_start as K
    from ds.world import bandits as B
    with _Heard() as heard, K.Seeded(), K.Clock() as clock:
        v = K.One("arrow-trail", clock, ALTA_SPAWNS="bandit_bow+@1700,0,0,180", ALTA_BANDITS="1", ALTA_BANDITS_FIGHT="1",
                  ALTA_SOUNDS="1", ALTA_SOLID="1", ALTA_PEOPLE="live", **{**K.KEPT, **PLAYED, "ALTA_OUTLANDER_ARROWS": "fly,hold",
                                                      "ALTA_OUTLANDER_DRAW": "1", A.SWITCH: "theirs"})
        for _ in range(2):
            v.join()
            s, world = v.s, v.world
            world.health.current = world.health.maximum = 1e6
            band = s.combat.bandits.outlanders
            flown, struck = band.flown, band.struck
            del heard.told[:]
            shows, wrong = 0, 0
            for _ in range(round((B.ARRIVING + 25.0) * 30)):
                v.play(K.START, 1 / 30)
                trails = getattr(s.combat, "arrow_trails", None)
                for h in trails.helpers if trails else ():
                    if h.bits == barrel.FLIES:
                        shows += 1
                        at = world.producer.entities[h.number].position
                        tips = [a.way.shown(world.clock - a.began) for a in band.arrows.values()]
                        wrong += min((math.dist(at, t) for t in tips), default=1e9) > 400
            up = [t for t in streaks(heard) if t[2] == barrel.FLIES]
            n = band.flown - flown
            print(f"   {n} arrows, {len(up)} trails, {band.struck - struck} in the player, {shows} looks at one in flight")
            assert n >= 2 and len(up) >= n - 1 and shows >= 2 * len(up) and not wrong, (n, len(up), shows, wrong)
            men = {m.thing.number for m in s.combat.bandits.minds.values()}
            assert all(t[3][barrel.HANDLE].entity in men and t[3][barrel.SHOOTER].entity_id in men for t in up)
            assert all(not h.bits for h in trails.helpers if h.way is None)
            assert not band.failed and not s.world_errors and not s.errors
            v.leave()


def test_a_full_message_costs_no_trail():
    """Bug 59, "outlaws have no arrow tracers": in the owner's run the messages were full, the arrow found no room, and with it went its trail."""
    import test_world_start as K
    from ds.world import bandits as B
    with _Heard() as heard, K.Seeded(), K.Clock() as clock:
        v = K.One("arrow-trail-full", clock, ALTA_SPAWNS="bandit_bow+@1700,0,0,180", ALTA_BANDITS="1", ALTA_BANDITS_FIGHT="1",
                  ALTA_SOLID="1", ALTA_PEOPLE="live", **{**K.KEPT, **PLAYED, "ALTA_OUTLANDER_ARROWS": "fly", A.SWITCH: "theirs"}).join()
        s, world = v.s, v.world
        world.health.current = world.health.maximum = 1e6
        band = s.combat.bandits.outlanders
        v.play(K.START, 1.0)
        assert s.combat.arrow_trails.helpers, "a bow man is near: all is ready before he draws"
        world.room_bits = world.used_bits(wild=False)    # and now nothing more finds room
        shots, had = s.combat.bandits.shots, len(world.things)
        v.play(K.START, B.ARRIVING + 20.0)
        up = [t for t in streaks(heard) if t[2] == barrel.FLIES]
        shots = s.combat.bandits.shots - shots
        print(f"   {shots} shots in a full world, {band.flown} arrows to see, {len(up)} trails, {band.struck} in the player")
        assert shots >= 2 and band.flown == 0 and band.failed >= 2 and len(world.things) == had
        assert len(up) >= shots - 1 and band.struck >= 1, "every one has its trail, and it ends in the player"
        world.health.current = 0.0
        v.play(K.START, 8.0)
        assert not band.arrows and not s.world_errors and not s.errors
        v.leave()


def test_an_animal_makes_way_for_the_arrow():
    """All of the start file again: the animals fill the messages, and the farthest of them is hidden for an arrow, not the arrow for it."""
    from tests.test_everything import switches
    from tests.test_trade_play import Started
    with Started(**{**switches(), A.SWITCH: "1"}) as g:
        g.play(seconds=6.0)
        world, band = g.server.world, g.server.combat.bandits.outlanders
        interest = world.life.interest
        there = dict(interest.numbers)
        assert len(there) >= 2, "no animals near: nothing to see here"
        world.room_bits -= world.thing_room - world.used_bits()                  # full to the last bit
        x, y, z = world.player.position
        thing = band._make((x + 500.0, y, z + 150.0), 0.0)
        gone = [r for r in there if r not in interest.numbers]
        print(f"    {len(there)} animals, {len(gone)} made way")
        assert thing is not None and thing.number in world.things and not band.failed
        assert 1 <= len(gone) <= 2 and world.used_bits() <= world.thing_room
        far = {r: math.dist(r.where(getattr(world, "life_clock", world.clock))[0][:2], (x, y)) for r in there}
        assert min(far[r] for r in gone) >= max(far[r] for r in there if r not in gone) - 1.0, "the farthest"


def test_no_animal_goes_for_an_arrow_that_does_not_fit():
    """What is not an animal fills the messages: the arrow would find no room without any of them either, so all of them stay."""
    from tests.test_everything import switches
    from tests.test_trade_play import Started
    with Started(**{**switches(), A.SWITCH: "1"}) as g:
        g.play(seconds=6.0)
        world, band = g.server.world, g.server.combat.bandits.outlanders
        there = dict(world.life.interest.numbers)
        assert len(there) >= 2, "no animals near: nothing to see here"
        world.room_bits -= world.thing_room - world.used_bits(wild=False)
        x, y, z = world.player.position
        assert band._make((x + 500.0, y, z + 150.0), 0.0) is None and world.life.interest.numbers == there


def test_with_the_whole_start_file():
    """All of the start file (switches/base_switches.bat) at once, a bow in the hand: the helpers find room and no message has a fault."""
    from tests.test_everything import switches
    from tests.test_trade_play import Started
    with _Heard() as heard, Started(**{**switches(), "ALTA_WEAPON": "wooden_bow", A.SWITCH: "1"}) as g:
        g.play(seconds=3.0)
        combat = g.server.combat
        print("    room", combat.world.room_bits, "used", combat.world.used_bits(wild=False))
        assert combat.arrow_trails.helpers and not combat.arrow_trails.dead
        del heard.told[:]                                # until now: the helpers, still quiet
        combat.fire("wooden_bow")
        g.play(seconds=5.0)
        told = [t[2] for t in streaks(heard)]
        assert told[0] == barrel.FLIES and told[-1] == 0 and set(told) <= {barrel.FLIES, barrel.LANDED, 0}, told
        assert not g.faults.lines, g.faults.lines


if __name__ == "__main__":
    os.environ.setdefault("ALTA_WORLD_PACKETS", "24")
    names = sys.argv[1:] or [n for n in list(globals()) if n.startswith("test_")]
    for name in names:
        globals()[name]()
        print("OK ", name)
