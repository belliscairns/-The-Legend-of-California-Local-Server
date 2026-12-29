"""A world that changes after the start: things come, move and go, and what the game must be told is told again when a
message is lost. The stand-in game of test_rejoin.py joins the real DSProtocol; here it also reads the world messages
and answers for the packets it got, as the real one does.
Standalone: `python tests/test_world_changes.py`."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_rejoin import Clock, Game, I_KEY, new_server, prod_of          # removes every ALTA_ variable
from ds import play
from ds.unreal import bunch
from ds.unreal.bitio import BitReader
from ds.unreal.packet import Delivery, UnwrappedPacket
from ds.world import producer as P, spawns as S
from ds.world.sim import Simulation

from ds.server import DSProtocol
DSProtocol.WORLD_MESSAGE_BITS_MAX = 4 * bunch.SPLIT_PIECE_BITS          # small messages, so that things do not all fit at once


def _skip_script_data(r):
    """Reads past an entity's script data, which holds more kinds of values than the test reader knows."""
    mode, back = r.read_bits(2), P.read_small(r)
    if r.read_bit():                     # built on an earlier update (changes.py)
        P.read_small(r)
    P.read_small(r)
    assert not r.read_bit()
    r.read_bits(P.read_netid(r))
    return {"mode": mode, "back": back}


class Listener(Game):
    """A game that reads what it is sent. listen() returns the entities of each world message that reached it;
    `lose(n)`: is the n-th packet of this listen() lost on the way?"""

    heard = 0

    def listen(self, lose=lambda n: False):
        new, out = self.server.transport.to(self.addr)[self.heard:], []
        self.heard += len(new)
        parts = getattr(self, "parts", None) or bunch.PartialAssembler()
        self.parts = parts
        old, P.decode_ds_data = P.decode_ds_data, _skip_script_data
        try:
            for n, data in enumerate(new):
                if self.hs.parse(data) is not None or lose(n):
                    self.parts = parts = bunch.PartialAssembler() if lose(n) else parts
                    continue
                p = self.codec.unwrap_packet(data)
                for piece in bunch.decode_bunches_ex(BitReader(p.payload, p.payload_bits)):
                    b = parts.add(piece)
                    if b and b["channel"] == 3:
                        r = BitReader(b["payload"], b["bits"])
                        assert r.read_bit() == 1                       # Inline
                        bits = b["bits"] - 1
                        out.append(P.decode_message(r.read_bits(bits).to_bytes((bits + 7) // 8, "little"), bits))
        finally:
            P.decode_ds_data = old
        return [{e.entity_id: e for e in m.bodies[0].entities} for m in out]


def read(game, data):
    p = game.codec.unwrap_packet(data, update_state=False)
    return bunch.decode_bunches_ex(BitReader(p.payload, p.payload_bits))


class World:
    """A server with one game in it. tick(): a thirtieth of a second goes by, the server sends, the game answers.
    `lost`: so many ticks after the join, and the first message, never reach the game."""

    def __init__(self, clock, lost=0, **switches):
        os.environ.update(switches)
        try:
            self.clock, self.server, self.frame = clock, new_server(), 26
            self.game = Listener(self.server, 50001).join()
        finally:
            for name in switches:
                del os.environ[name]
        self.first = self.game.listen(lambda n: lost > 0)
        for _ in range(lost):
            self.tick(lose=True)

    @property
    def prod(self):
        return prod_of(self.server, self.game)

    def tick(self, lose=False, *buttons):
        self.clock.now += 1 / 30
        self.server.send_world_heartbeats()
        got = self.game.listen(lose if callable(lose) else lambda n: lose)
        self.frame += 2
        self.game.keys(self.frame, *buttons)
        return got[0] if got else None

    def ticks(self, seconds):
        return [self.tick() for _ in range(round(seconds * 30))]


def test_numbers_of_given_items_stay_free():
    """Animals that come and go use up numbers, a new one each time. They step over the ones kept for given items."""
    from ds.world import give, spawns
    from ds.world.sim import Simulation
    world = Simulation()
    world._numbers.update(range(100, give.GIVEN_IDS[0]))
    thing = world.add_thing(spawns.parse_spawns("barrel@300,0")[0])
    assert thing.number == give.GIVEN_IDS[-1] + 1, thing.number


def test_wild_animals_beside_a_full_world():
    """Animals of their own beside things at fixed places: when the messages are full of those the log says so."""
    import logging
    said = []
    heard = logging.Handler(logging.WARNING)
    heard.emit = lambda record: said.append(record.getMessage())
    logging.getLogger("ds").addHandler(heard)
    try:
        for spawns_text, told in (("0", True), ("|".join(f"barrel@{300 + 50 * n},0" for n in range(60)), False)):
            said.clear()
            with Clock() as clock:
                w = World(clock, ALTA_SPAWNS=spawns_text, ALTA_WILDLIFE="doe*40")
                w.ticks(4.0)
                assert bool(w.server.world.life.interest.numbers) == told, (spawns_text[:20], said[:2])
                assert any("no room for even one" in s for s in said) != told, said[-2:]
                assert not any("'0' is left out" in s for s in said)
    finally:
        logging.getLogger("ds").removeHandler(heard)


def test_a_thing_comes_and_goes():
    """ALTA_SPAWNS="barrel@300,0~5-8": the message shows it as leaving, then no longer lists it."""
    with Clock() as clock:
        w = World(clock, ALTA_SPAWNS="barrel@300,0~5-8")
        others = sorted(w.first[0])
        assert others == [1, 3, 59, 60, 61, 62] and not w.server.world.things
        got = w.ticks(12.0)
        shown = [n for n, m in enumerate(got) if 100 in m]
        assert abs(shown[0] / 30 - 5.0) < 0.1 and abs(shown[-1] / 30 - 8.0) < 0.1, (shown[0], shown[-1])
        assert shown == list(range(shown[0], shown[-1] + 1))
        assert [n for n in shown if got[n][100].leaving] == [shown[-1]], "marked once, in the last message that names it"
        thing = got[shown[0]][100]
        assert thing.desire["guid"] == S.RECIPES["barrel"].guid_bytes and thing.desire_frame_offset <= 2
        assert all(sorted(set(m) - {100}) == others for m in got), "the player and the backpack are in every message"
        assert not w.server.world.things and 100 not in w.prod.entities and 100 not in w.prod._shown


def test_a_lost_goodbye_is_said_again():
    with Clock() as clock:
        w = World(clock)
        number = w.server.world.add_thing(S.Spawn("barrel", (1.0, 2.0, 3.0))).number
        assert not w.tick()[number].leaving
        assert w.server.world.remove_thing(number) and not w.server.world.remove_thing(number)
        for _ in range(3):
            assert w.tick(lose=True) is None             # never reaches the game
        got = w.ticks(1.0)                               # the first one that arrives shows that those before it did not
        assert [n for n, m in enumerate(got) if number in m] == [1] and got[1][number].leaving
        assert number not in w.prod.entities


def test_the_game_answers_late():
    """Until the answer the mark is not repeated: a second one would end the entity a second time."""
    with Clock() as clock:
        w = World(clock)
        number = w.server.world.add_thing(S.Spawn("barrel", (1.0, 2.0, 3.0))).number
        w.tick()
        w.server.world.remove_thing(number)
        marks = 0
        for _ in range(60):
            clock.now += 1 / 30
            w.server.send_world_heartbeats()
            marks += sum(m[number].leaving for m in w.game.listen() if number in m)
        assert marks == 1 and number in w.prod.entities
        w.game.keys(200)
        assert number not in w.prod.entities


def test_lost_script_data_goes_out_again():
    with Clock() as clock:
        w = World(clock)
        w.ticks(0.5)
        number = w.server.world.add_thing(S.parse_spawns("stone+@300,0")[0]).number
        while w.prod._data_frame.get(number) is None:
            w.tick(lose=True)
        got = [m[number].has_ds_data for m in w.ticks(1.0)]
        assert [n for n, has in enumerate(got) if has] == [1], got


def _with_data(world):
    return sorted(e.entity_id for e in world.prod.entities.values() if callable(e.ds_data))


def test_what_was_lost_goes_out_again_in_pieces_that_fit():
    """After a loss everything is due again at once, and that can be more than a message holds (the review of
    22 December 2026: 17 turned barrels, 40 lost messages, 30,550 bits where 30,464 fit, and all of it was dropped)."""
    barrels = "|".join(["barrel+@300,0,50,45"] * 18)
    for lost in (0, 40):
        with Clock() as clock:
            w = World(clock, lost=lost, ALTA_SPAWNS=barrels)
            got = (w.first if not lost else []) + w.ticks(5.0)
            want = _with_data(w)
            assert len(want) == 18 + 6 and {1, 3, 59, 100, 117} <= set(want), want
            told = {n: [i for i, m in enumerate(got) if m and n in m and m[n].has_ds_data] for n in want}
            assert all(told.values()), (lost, "never sent again", [n for n in want if not told[n]])
            assert all(len(at) == 1 for at in told.values()), "and once is enough"
            assert told[1] == told[3] and (not lost or max(told.values()) > told[1]), "the player first, in two messages"
            assert None not in got[2:] and w.server.world_errors == 0


def test_a_key_press_in_the_middle_of_a_repeat_is_not_lost():
    """18 things came while nothing arrived, and the inventory opens just as all of that is due again."""
    for early in (7, 9, 10):                             # ticks from the key press to the end of the loss
        with Clock() as clock:
            w = World(clock)
            w.ticks(2.0)
            for _ in range(18):
                w.server.world.add_thing(S.parse_spawns("barrel+@300,0,50,45")[0])
            for n in range(60, 0, -1):
                w.tick(True, *([I_KEY] if n <= early else []))
            got = [w.tick(False, I_KEY) for _ in range(30)]
            assert None not in got and w.server.world_errors == 0
            missing = [n for n in (3, 60, *range(100, 118)) if not any(m[n].has_ds_data for m in got)]
            assert not missing, (early, missing)


def test_turned_things_leave_room_for_the_player():
    """As many things as are let in, all turned afterwards: every message fits, and so does the opened inventory."""
    for bag, scale in (("", None), ("", (1.1, 1.2, 1.3)), ("none", (1.1, 1.2, 1.3))):
        with Clock() as clock:
            w = World(clock, **({"ALTA_BAG": bag} if bag else {}))
            world = w.server.world
            try:
                for _ in range(99):
                    world.add_thing(S.Spawn("barrel", (-281000.0, -89000.0, 60.0), scale=scale))
            except ValueError as ex:
                assert "no room" in str(ex)
            assert 12 < len(world.things) < 40, len(world.things)    # with the 4 packets of this file; 8 is the default
            w.ticks(1.0)
            for number, thing in world.things.items():
                world.move_thing(number, thing.place, yaw=45.0)
            assert None not in w.ticks(1.0)
            if bag:
                continue
            got = [w.tick(False, I_KEY) for _ in range(30)]
            assert None not in got and sum(m[3].has_ds_data for m in got) == 1 and w.server.world_errors == 0


def test_script_data_without_room_is_told_and_waits():
    """Data that cannot fit beside what is in the world: said once, everything else goes on, and it goes out when
    something leaves."""
    prod = P.WorldStateProducer()
    plain, big = (S.build_entities([S.Spawn("barrel", (1.0, 2.0, 3.0))], first_id=n)[0] for n in (100, 101))
    given = P.SentOnce()

    def data(frame):
        if not given.due(frame):
            return None
        given.note(frame)
        w = P.BitWriter()
        w.write_bits((1 << 900) - 1, 900)
        return w
    prod.add_entity(plain), prod.add_entity(big)
    size = lambda bits=None: prod.produce_frame_bits(max_bits=bits).num_bits
    size(5000)
    big.ds_data, big.ds_lost = data, given.lost
    errors = []
    for _ in range(5):
        assert size(1800) <= 1800 and not prod.sent.data
        errors += prod.failures
    assert [n for n, _ in errors] == [101] and "901" not in str(errors[0][1]) and "do not fit" in str(errors[0][1])
    prod.remove_entity(100)
    assert size(1800) <= 1800 and [e.entity_id for e in prod.sent.data] == [101]      # with the goodbye of the other


def test_a_thing_put_there_while_the_game_loads():
    """Between the join and `world ready` the game has no world messages yet: the thing is in the first one."""
    with Clock() as clock:
        server = new_server()
        for port in (50001, 50002):
            start, added = server._start_world_heartbeat, []

            def ready(addr):
                if not added:
                    added.append(server.world.add_thing(S.Spawn("barrel", (1.0, 2.0, 3.0))).number)
                start(addr)
            server._start_world_heartbeat = ready
            g = Listener(server, port).join()
            server._start_world_heartbeat = start
            assert added == [100] and list(server.world.things) == [100]
            assert g.listen()[0][100].movement_frame_offset is not None, "on the first join and on the second"
            clock.now += 60.0


def test_a_long_message_needs_all_its_packets():
    """The first message (the body and the backpack) is split over packets: one of them lost is all of it lost."""
    with Clock() as clock:
        server = new_server()
        g = Listener(server, 50001).join()
        world = [n for n, data in enumerate(server.transport.to(g.addr)) if g.hs.parse(data) is None
                 and any(b["channel"] == 3 for b in read(g, data))]
        assert len(world) > 1 and g.listen(lose=lambda n: n == world[-1]) == []
        w = World.__new__(World)
        w.clock, w.server, w.frame, w.game = clock, server, 26, g
        g.keys(26)
        got = w.ticks(1.0)
        body = [n for n, m in enumerate(got) if m[3].has_ds_data]
        assert body and body[0] <= 2 and got[body[0]][60].has_ds_data and got[body[0]][1].has_ds_data, body
        assert len(body) == 1, "and once is enough"


def test_a_lost_update_of_the_player_goes_out_again():
    """The inventory opens: the body's data and the backpack's, together, dated at the same key press."""
    with Clock() as clock:
        w = World(clock)
        w.ticks(1.0)
        sent, w.prod._data_frame[3] = w.prod._data_frame[3], 0
        lost = 0
        for _ in range(60):                              # everything is lost from the key press until the update is out
            w.tick(True, I_KEY)
            lost += 1
            if w.prod._data_frame[3]:
                break
        assert w.prod._data_frame[3] > sent and lost < 60
        got = [w.tick(False, I_KEY) for _ in range(30)]
        data = [n for n, m in enumerate(got) if m[3].has_ds_data]
        assert len(data) == 1, data
        m = got[data[0]]
        assert m[60].has_ds_data and m[3].ds["back"] == m[60].ds["back"] > 0


def test_things_in_the_list():
    with Clock() as clock:
        w = World(clock)
        world = w.server.world
        potato = world.add_thing(S.Spawn("potato", (1.0, 2.0, 3.0), yaw=90.0), amount=5)
        doe = world.add_thing(S.Spawn("doe", (4.0, 5.0, 6.0)), health=60.0)
        assert [(t.number, t.key, t.kind, t.place, t.amount, t.health) for t in world.things.values()] == [
            (100, "potato", "item", (1.0, 2.0, 3.0), 5, None), (101, "doe", "animal", (4.0, 5.0, 6.0), 1, 60.0)]
        w.ticks(4.0)                                     # long enough for its place not to be news any more
        assert w.tick()[100].movement_frame_offset > 0
        world.move_thing(100, (7.0, 8.0, 9.0))
        m = w.tick()[100]
        entry = P.read_movement_entry(m.movement_bits)
        assert m.movement_frame_offset == 0 and entry["TransformLocation"] == (7.0, 8.0, 9.0)
        assert entry["TransformRotator"] == (0.0, 90.0, 0.0) and potato.place == (7.0, 8.0, 9.0)
        world.remove_thing(100)
        w.ticks(0.5)
        assert world.add_thing(S.Spawn("barrel", (0.0, 0.0, 0.0))).number == 102, "a number is used once"
        for bad in (lambda: world.add_thing(S.Spawn("dragon", (0, 0, 0))), lambda: world.move_thing(100, (0, 0, 0)),
                    lambda: world.add_thing(S.Spawn("stone", (0, 0, 0)), amount=0),
                    lambda: world.add_thing(S.Spawn("stone", (0, 0, float("nan")))),
                    lambda: world.add_thing(S.Spawn("stone", (0, 0, 0), entity_id=100)),
                    lambda: world.add_thing(S.Spawn("doe", (0, 0, 0)), health=0.0),
                    lambda: world.move_thing(101, (0, 0, float("inf")))):
            try:
                bad()
            except (KeyError, ValueError):
                continue
            raise AssertionError("it was accepted")
        assert sorted(world.things) == [101, 102] and world.things[101].place == (4.0, 5.0, 6.0)
        world.room_bits = 3 * world.THING_BITS + world.SCALE_BITS - 1
        assert world.add_thing(S.Spawn("stone", (0, 0, 0))) and world.remove_thing(103), "without a size of its own"
        try:
            world.add_thing(S.Spawn("barrel", (0, 0, 0), scale=(1.0, 2.0, 1.0)))
        except ValueError as ex:
            assert "no room" in str(ex)
        else:
            raise AssertionError("more things than there is room for")


def test_gone_before_the_game_heard_of_it():
    with Clock() as clock:
        w = World(clock)
        number = w.server.world.add_thing(S.Spawn("barrel", (1.0, 2.0, 3.0))).number
        w.server.world.remove_thing(number)
        assert all(number not in m for m in w.ticks(0.5)) and number not in w.prod.entities


def test_one_error_does_not_stop_the_rest():
    with Clock() as clock:
        w = World(clock)
        world, server = w.server.world, w.server
        number = world.add_thing(S.Spawn("barrel", (1.0, 2.0, 3.0))).number
        w.tick()
        world.things[number].entity.bucket_payloads[P.MOVEMENT_BUCKET] = lambda frame: 1 / 0
        done = []
        world.at(world.clock, lambda: 1 / 0)
        world.at(world.clock, lambda: done.append(1))
        got = w.ticks(1.0)
        assert done == [1] and all(3 in m and number not in m for m in got) and len(got) == 30
        assert server.world_errors == 30
        step, world.step = world.step, lambda dt: 1 / 0  # the step itself
        assert all(3 in m for m in w.ticks(0.5))
        world.step = step
        make, w.prod.build_message = w.prod.build_message, lambda *a: 1 / 0            # and the message as a whole
        assert w.ticks(0.2) == [None] * 6
        del w.prod.build_message
        assert 3 in w.tick()


def test_a_goodbye_survives_a_message_that_failed():
    with Clock() as clock:
        w = World(clock)
        number = w.server.world.add_thing(S.Spawn("barrel", (1.0, 2.0, 3.0))).number
        w.tick()
        w.server.world.remove_thing(number)
        w.prod.build_message = lambda *a: 1 / 0
        w.tick()
        del w.prod.build_message
        assert w.tick()[number].leaving and number not in w.tick()


def test_the_same_error_is_told_once():
    import logging
    lines = []
    handler = logging.Handler()
    handler.emit = lambda record: lines.append(record.getMessage())
    logging.getLogger("ds.unknown").addHandler(handler)
    try:
        with Clock() as clock:
            w = World(clock)
            w.server.world.step = lambda dt: 1 / 0
            w.ticks(9.0)
            told = [x for x in lines if "error in the game step" in x]
            assert len(told) == 1 and "ZeroDivisionError" in told[0] and "test_world_changes.py:" in told[0], told
            assert w.server.world_errors == w.server.errors == 270            # and each of them is counted
    finally:
        logging.getLogger("ds.unknown").removeHandler(handler)


def test_the_next_game_finds_a_new_world():
    with Clock() as clock:
        w = World(clock, ALTA_SPAWNS="barrel@300,0")
        world = w.server.world
        world.at(3.0, lambda: 1 / 0)
        assert list(world.things) == [100]
        w.ticks(2.0)
        os.environ["ALTA_SPAWNS"] = "barrel@300,0~2-3"
        try:
            w.game = Listener(w.server, 50002).join()
        finally:
            del os.environ["ALTA_SPAWNS"]
        assert not world.things and world.clock == 0.0
        w.game.listen()
        got = w.ticks(4.0)
        assert [n for n, m in enumerate(got) if 100 in m][0] in (58, 59, 60) and w.server.world_errors == 0
        w.game.leave()
        clock.now += 50.0
        assert w.server.send_world_heartbeats() == 0 and world.clock < 5.0, "the world stands still while nobody is in it"


def test_the_sending_task_goes_on():
    class Server:
        WORLD_MESSAGES_HZ, ticks, errors = 1000.0, 0, 0

        def world_tick(self):
            self.ticks += 1
            if self.ticks < 4:
                raise OSError("no space left")

        def note_error(self, where, ex):
            self.errors += 1

    async def main():
        task = asyncio.create_task(play.world_messages(server))
        await asyncio.sleep(0.3)
        assert not task.done()
        task.cancel()
    server = Server()
    asyncio.run(main())
    assert server.errors == 3 and server.ticks > 5


def test_times_in_the_text():
    one = S.parse_spawns("barrel@500,0~5-12|barrel@500,0~2.5|barrel@500,0~-12|barrel@500,0")
    assert [(s.after, s.until) for s in one] == [(5.0, 12.0), (2.5, None), (0.0, 12.0), (0.0, None)]
    for bad in ("barrel@500,0~5-5", "barrel@500,0~9-3", "barrel@500,0~x", "barrel@500,0~nan-3"):
        try:
            S.parse_spawns(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_one_list_of_items():
    """What can lie in the backpack can lie on the ground, from the same table."""
    from ds.world.inventory import ITEMS
    for key, item in ITEMS.items():
        if not key.startswith("slot_"):
            assert (S.RECIPES[key].guid_bytes, S.RECIPES[key].recipe_asset) == (item["guid_bytes"], item["base_recipe_id"])
    world = Simulation()
    for old in ("items", "spawn_item", "pickup_item"):
        assert not hasattr(world, old)


def test_which_packets_arrived():
    """The packet numbers as the game writes them: the newest one it has, and a bit for each before it."""
    d = Delivery(16382)
    d.sent([16383], "a")
    d.sent([0, 1], "b")                                  # the numbers go round at 16384
    d.sent([2, 3], "c")
    d.sent([4], "d")
    heard = lambda ack, *words: d.heard(UnwrappedPacket(acked_seq=ack, history=list(words)))
    assert heard(16383, 1) == [("a", True)] and heard(16383, 1) == []
    assert heard(0, 0b11) == []                          # one of the two
    assert heard(2, 0b111) == [("b", True)]
    assert heard(4, 0b10111) == [("c", True), ("d", True)]
    d.sent([5, 6], "e")
    d.sent([7], "f")
    assert heard(7, 0b1101) == [("e", False), ("f", True)]
    d.sent([8], "g")
    assert heard(8 + 40, 0) == [("g", False)] and not d._message_of      # older than its history
    for n in range(d.KEEP + 10):
        d.sent([n & 0x3FFF], n)
    assert len(d._message_of) == d.KEEP


def _main_entity_data(**env):
    """What a joining game is sent as entity 1's script instances: ({number: (NetId, state)}, the last number)."""
    real, sent = P.encode_ds_data, []

    def spy(instances, mode=1, frame_offset=0, main_entity_value=None):
        if main_entity_value is not None:
            sent.append(({i: (net, st) for i, net, st in instances}, main_entity_value))
        return real(instances, mode, frame_offset=frame_offset, main_entity_value=main_entity_value)
    P.encode_ds_data = spy
    os.environ.update(env)
    try:
        with Clock() as c:
            server = new_server()
            game = Game(server, 50001).join()
            c.now += 0.1
            server.send_world_heartbeats(now=c.now)
            assert server.world_errors == 0 and game
    finally:
        P.encode_ds_data = real
        for k in env:
            os.environ.pop(k)
    return sent[0]


def test_every_script_can_find_the_shared_functions():
    """Entity 1 carries the script with the game's shared functions, switched on, and its data ends with the number of
    that instance: without it each call gives nothing and a placed thing has no mesh."""
    from ds.world.sim import name_to_netid
    instances, last = _main_entity_data()
    net, state = instances[last]
    assert net == name_to_netid(P.SHARED_FUNCTIONS_SCRIPT) == 5577
    assert state["branch_bits"] == 1 and state["branch_value"] == 1 and state["var_type"] == -1
    # Something in front of it moves its number, and the last number goes with it.
    instances, moved = _main_entity_data(ALTA_MAIN_EXTRA_SCRIPTS="12,5577:1")
    assert moved == last + 1 and instances[moved][0] == 5577
    # Left out on purpose: the join still works, and the number says "none".
    instances, none = _main_entity_data(ALTA_MAIN_EXTRA_SCRIPTS="")
    assert none == 0 and [n for n, _ in instances.values()] == [3964]


def test_the_work_counts_as_part_of_the_turn():
    """20 ms of work in turns of 50 ms: 20 messages a second, not 14. And after a long stall no burst."""
    import asyncio
    import time
    from ds import play

    class Server:
        WORLD_MESSAGES_HZ = 20.0

        def __init__(self):
            self.at = []

        def world_tick(self):
            self.at.append(time.perf_counter())
            time.sleep(0.3 if len(self.at) == 25 else 0.02)

    async def run(server):
        task = asyncio.create_task(play.world_messages(server))
        await asyncio.sleep(2.0)
        task.cancel()
    server = Server()
    asyncio.run(run(server))
    at = server.at
    assert 17.5 < 20 / (at[20] - at[0]) < 21.5, 20 / (at[20] - at[0])
    assert at[29] - at[25] > 0.14, [b - a for a, b in zip(at, at[1:])]


# --- ALTA_WORLD_SKIP: records that say nothing new stay out (02-CHANGES-ONLY-MESSAGES.md) --------------------------------
def _skip_producer(mode):
    """A producer made with ALTA_WORLD_SKIP=mode (or unset), the player's body (3) and three still barrels (100-102)."""
    old = os.environ.pop("ALTA_WORLD_SKIP", None)
    if mode is not None:
        os.environ["ALTA_WORLD_SKIP"] = mode
    try:
        prod = P.WorldStateProducer(controller_id=2)
    finally:
        os.environ.pop("ALTA_WORLD_SKIP", None)
        if old is not None:
            os.environ["ALTA_WORLD_SKIP"] = old
    prod.add_entity(P.Entity(entity_id=3))
    for n in (100, 101, 102):
        prod.add_entity(S.build_entity(S.Spawn("barrel", (float(n), 2.0, 3.0)), n, appear_frame=1, hold_frames=0))
    return prod


def _listed(prod, arrive=True):
    """One message: {entity: decoded record}. `arrive`: the game confirms it (False: it was lost)."""
    bits = prod.produce_frame_bits(max_bits=200_000)
    m = P.decode_message(bits.to_bytes(), bits.num_bits)
    (prod.arrived if arrive else prod.lost)(prod.sent)
    return {e.entity_id: e for e in m.bodies[0].entities}, bits


def test_skip_off_writes_the_same_bits():
    """Unset (or an unknown value): every message lists everything, bit for bit as before."""
    plain, odd = _skip_producer(None), _skip_producer("sometimes")
    assert plain.skip == "" and odd.skip == ""
    for _ in range(5):
        (a, bits_a), (b, bits_b) = _listed(plain), _listed(odd)
        assert sorted(a) == [3, 100, 101, 102] and bits_a.to_bytes() == bits_b.to_bytes()
        assert not plain.skipped


def test_skip_2_leaves_still_things_out_of_every_second_message():
    prod = _skip_producer("2")
    seen = [sorted(_listed(prod)[0]) for _ in range(6)]
    assert seen[0] == [3, 100, 101, 102]                      # new: all of them
    assert seen[1] == [3] and seen[2] == [3, 100, 101, 102] and seen[3] == [3], seen
    # One moves: it is in the next message whichever turn it is; the others stay out of the second ones.
    S.put(prod.entities[101], (500.0, 2.0, 3.0), None, prod.frame_index + 1)
    seen = [sorted(_listed(prod)[0]) for _ in range(2)]
    assert 101 in seen[0] or 101 in seen[1]
    assert sorted(set(seen[0]) | set(seen[1])) == [3, 100, 101, 102]
    # A newcomer goes out at once, a leaving mark goes out once and in its own turn.
    prod.add_entity(S.build_entity(S.Spawn("barrel", (9.0, 9.0, 9.0)), 103, appear_frame=prod.frame_index + 1,
                                   hold_frames=0))
    assert 103 in _listed(prod)[0] or 103 in _listed(prod)[0]
    assert prod.remove_entity(100)
    marks = []
    for _ in range(4):
        got = _listed(prod)[0]
        marks += [got[100].leaving] if 100 in got else []
    assert marks == [True] and 100 not in prod.entities


def test_skip_still_leaves_out_what_the_game_has():
    prod = _skip_producer("still")
    first = _listed(prod, arrive=False)[0]                     # the first message is lost
    assert sorted(first) == [3, 100, 101, 102]
    assert sorted(_listed(prod)[0]) == [3, 100, 101, 102]      # so everything goes out again, and arrives
    for _ in range(3):
        assert sorted(_listed(prod)[0]) == [3]                  # the player only: the barrels are known
        assert sorted(prod.skipped) == [100, 101, 102]
    S.put(prod.entities[102], (7.0, 7.0, 7.0), None, prod.frame_index + 1)
    assert sorted(_listed(prod, arrive=False)[0]) == [3, 102]   # moved, and that message is lost
    assert sorted(_listed(prod)[0]) == [3, 102]                 # not known yet: again
    assert sorted(_listed(prod)[0]) == [3]
    assert prod.remove_entity(101)
    got = _listed(prod)[0]
    assert sorted(got) == [3, 101] and got[101].leaving
    assert sorted(_listed(prod)[0]) == [3] and 101 not in prod.entities


def test_skip_still_a_lost_message_brings_them_back():
    """A loss makes the game's copy uncertain: what that message carried goes out again, whether or not it changed."""
    prod = _skip_producer("still")
    _listed(prod)
    assert sorted(_listed(prod)[0]) == [3]
    S.put(prod.entities[100], (1.0, 1.0, 1.0), None, prod.frame_index + 1)
    _listed(prod)                                               # arrives: 100 is known in its new place
    lost_one = prod.sent
    assert sorted(_listed(prod)[0]) == [3]
    prod.lost(P.Sent(lost_one.frame, said={n: None for n in (100, 101, 102)}))
    assert sorted(_listed(prod)[0]) == [3, 100, 101, 102]


# --- ALTA_WORLD_SHARE: more things than one message holds take turns -----------------------------------------------------
def _share_producer(count, far=lambda n: 2_000.0 + 100.0 * n):
    """A producer with ALTA_WORLD_SHARE, the player's body at (0, 0) and `count` barrels that move in every message."""
    os.environ["ALTA_WORLD_SHARE"] = "1"
    try:
        prod = P.WorldStateProducer(controller_id=2)
    finally:
        os.environ.pop("ALTA_WORLD_SHARE", None)
    prod.add_entity(P.Entity(entity_id=3))
    for n in range(count):
        e = S.build_entity(S.Spawn("barrel", (far(n), 0.0, 0.0)), 100 + n, appear_frame=1, hold_frames=0)
        e.shares = True
        prod.add_entity(e)
    return prod


def _turns(prod, messages, bits, moving=True, lose=lambda n: False):
    """-> per message: the entities in it. Every message must keep to `bits`."""
    out = []
    for n in range(messages):
        if moving:
            for e in prod.entities.values():
                if e.entity_id >= 100 and not e.leaving:
                    S.put(e, (e.position[0], float(prod.frame_index + n), 0.0), None, prod.frame_index + 1)
        m = prod.produce_frame_bits(max_bits=bits)
        assert m.num_bits <= bits, (m.num_bits, bits)
        assert not prod.failures, prod.failures
        out.append([e.entity_id for e in P.decode_message(m.to_bytes(), m.num_bits).bodies[0].entities])
        (prod.lost if lose(n) else prod.arrived)(prod.sent)
    return out


def test_share_off_nothing_waits():
    prod = _skip_producer(None)
    assert not prod.share and not prod.waited and prod.skip == ""


def test_share_everyone_gets_a_turn_and_the_near_ones_every_time():
    # 3 of 40 stand within 15 m, the others 60 m to 200 m away; a message holds about 12.
    prod = _share_producer(40, lambda n: 500.0 * (n + 1) if n < 3 else 6_000.0 + 380.0 * (n - 3))
    got = _turns(prod, 200, 8_000)[60:]                         # the first ones bring the newcomers
    assert len(prod._shown) == 41
    assert all({3, 100, 101, 102} <= set(one) for one in got)
    for n in range(103, 140):
        when = [k for k, one in enumerate(got) if n in one]
        gaps = [b - a for a, b in zip(when, when[1:])]
        assert when and max(gaps) <= 14, (n, gaps)
    often = lambda n: sum(n in one for one in got)              # noqa: E731
    assert often(103) > 1.5 * often(139), (often(103), often(139))


def test_share_still_things_take_no_room():
    prod = _share_producer(40)
    _turns(prod, 30, 8_000, moving=False)
    assert _turns(prod, 3, 8_000, moving=False) == [[3]] * 3 and not prod.waited


def test_share_lost_messages_come_again():
    """Every third message is lost: at the end the game has the newest place of every thing."""
    prod = _share_producer(40)
    _turns(prod, 120, 8_000, lose=lambda n: n % 3 == 0)
    _turns(prod, 30, 8_000, moving=False)
    assert all(prod._known[n][1] == prod._dated(prod.entities[n], prod.build_record(prod.entities[n], prod.frame_index),
                                                prod.frame_index) for n in range(100, 140))


def test_share_script_data_and_leaving_go_before_what_moves():
    prod = _share_producer(40)
    _turns(prod, 60, 8_000)
    far, given = prod.entities[139], []

    def data(frame):
        if given:
            return None
        given.append(frame)
        w = P.BitWriter()
        w.write_bit(1)
        w.write_bits(0, 64)
        return w
    far.ds_data = data
    assert prod.remove_entity(138)
    prod.produce_frame_bits(max_bits=8_000)
    assert [e.entity_id for e in prod.sent.data] == [139] and [e.entity_id for e in prod.sent.leaving] == [138]
    prod.arrived(prod.sent)
    assert 138 not in prod.entities


def test_share_a_dead_or_frozen_animal_is_told_once():
    from ds.world import animals as A
    os.environ["ALTA_WORLD_SHARE"] = "1"
    try:
        beast = A.Animal((0.0, 0.0, 0.0), 0.0, {}, 7, 1, False)
        e = P.Entity(entity_id=7, bucket_mask=0b10)
        beast.at = lambda frame: ((1.0, 2.0, 3.0), 90.0, None, 0.0)
        e.bucket_payloads[P.MOVEMENT_BUCKET] = lambda frame: beast.movement(e, frame)
        dated = lambda f: P.WorldStateProducer._dated(e, P.WorldStateProducer.build_record(e, f), f)   # noqa: E731
        early, late = dated(10), [dated(f) for f in (200, 300, 400)]
        assert late[0] == late[1] == late[2] and early[1][1] == 10 and late[0][1][1] == 135
        beast.at = lambda frame: ((1.0, 2.0, 4.0), 90.0, None, 0.0)
        assert dated(500)[1][1] == 500                          # it moves again: told as new
    finally:
        os.environ.pop("ALTA_WORLD_SHARE", None)


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as ex:                      # noqa: BLE001 - show every one that fails
                import traceback
                failed += 1
                print("FAIL", name, "-", type(ex).__name__, str(ex)[:300])
                traceback.print_exc()
    print("all passed" if not failed else f"{failed} failed")
    sys.exit(1 if failed else 0)
