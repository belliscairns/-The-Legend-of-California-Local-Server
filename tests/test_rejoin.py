"""Leaving and joining again on the same server run: every join has to be like the first one.

A stand-in game (Game) talks to the real DSProtocol in the game's own packet format: handshake, login, join, begin
play, world ready, keys. No sockets except in the last test, which uses free ports of this PC. The clock and the
random bytes are the test's own, so the answers of two servers can be compared byte for byte.
Standalone: `python tests/test_rejoin.py`."""
import asyncio
import os
import random
import socket
import struct
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _name in [k for k in os.environ if k.startswith("ALTA_")]:
    del os.environ[_name]                                    # the defaults, whatever this window has set

from ds import console, play
from ds.server import DSProtocol
from ds.unreal import actor, bunch, control
from ds.unreal.bitio import BitReader, BitWriter
from ds.unreal.handshake import Handshake
from ds.unreal.packet import PacketCodec
from ds.world import producer
from tests.test_join_world import _hello_bits, _join_bits, _login_bits

I_KEY, FIRE = 27, 0
WORLD_READY = actor.build_server_call(131, param_bits=1, index_bits=8)      # ServerPlayerWorldReady, no settings


class Clock:
    """Stands in for time.monotonic, time.time and os.urandom."""

    def __init__(self):
        self.now, self.random = 1000.0, random.Random(5)

    def __enter__(self):
        self.old = time.monotonic, time.time, os.urandom
        time.monotonic = time.time = lambda: self.now
        os.urandom = lambda n: bytes(self.random.randrange(256) for _ in range(n))
        return self

    def __exit__(self, *_):
        time.monotonic, time.time, os.urandom = self.old


class Transport:
    def __init__(self):
        self.sent = []

    def sendto(self, data, addr):
        self.sent.append((data, addr))

    def to(self, addr):
        return [d for d, a in self.sent if a == addr]


def new_server():
    server = DSProtocol(log_level="off")
    server.transport = Transport()
    server.handshake.secret = bytes(64)                      # two servers give the same cookies
    return server


def input_packet(frame, buttons=()):
    """The game's channel-3 message with one input command: this frame number, these buttons held."""
    w = BitWriter()
    w.write_bit(0)                                           # not compressed
    bunch.write_serialize_int_packed(w, 1)                   # one command
    for b in (0, 1, 1,  1, 1,  1, 1, 0, 0):                  # value, whole, element; Frame, Value; int32, 32-bit form
        w.write_bit(b)
    w.write_bits(frame, 32)
    w.write_bit(1)                                           # Input changed
    for b in (1, 1):                                         # Buttons changed, and their number
        w.write_bit(b)
    w.write_bits(96, 32)
    for word in range(3):
        w.write_bits(sum(1 << b % 32 for b in buttons if b // 32 == word), 32)
    for b in (0, 0, 0, 0, 0, 0, 1, 1, 1, 1):                 # the other 14 members: unchanged, then the end
        w.write_bit(b)
    bunch.write_serialize_int_packed(w, 0)                   # no one-shot inputs
    out = BitWriter()
    bunch.write_serialize_int_packed(out, 1)
    bunch.write_serialize_int_packed(out, w.num_bits)
    producer.append_bits(out, w)
    return out.to_bytes(), out.num_bits


def begun_play_call():
    p = BitWriter()
    for text in ("tester", ""):
        p.write_bit(1 if text else 0)
        if text:
            bunch._write_fstring(p, text)
    p.write_bit(1)
    p.write_uint32(actor.ALTA_ADIC_HASH)
    p.write_bit(0)
    p.write_bit(1)
    bunch._write_fstring(p, '{"Data": {}}')
    p.write_bit(0)
    return actor.build_server_call(117, p.num_bits, p.to_bytes())


def view_call(x, y, z):
    """ServerSetSpectatorLocation: where the game says the player is (0,0,0 = it does not know yet)."""
    p = BitWriter()
    p.write_bit(1)
    p.write_bytes(struct.pack("<3d", x, y, z))
    for b in (0, 0, 0, 0):
        p.write_bit(b)
    return actor.build_server_call(80, p.num_bits, p.to_bytes())


class Game:
    """One run of the game: its own port, its own client id, its own packet numbers."""

    def __init__(self, server, port, client_id=1):
        self.server, self.addr = server, ("127.0.0.1", port)
        self.hs = Handshake()
        self.hs.client_id = client_id
        self.codec = PacketCodec(is_server=False)
        self.codec.framing.client_id, self.codec.framing.aesgcm_loaded = client_id, False
        self.sequence = {}

    def give(self, data):
        self.server.datagram_received(data, self.addr)

    def challenge(self):
        """The first packet; returns the server's answer, read."""
        self.give(self.hs.build_initial(self.addr))
        answer = self.hs.parse(self.server.transport.to(self.addr)[-1])
        assert answer["stage"] == "challenge", answer
        return answer

    def connect(self, challenge=None):
        challenge = challenge or self.challenge()
        self.response = self.hs.build_response(challenge)
        self.give(self.response)
        ack = self.hs.parse(self.server.transport.to(self.addr)[-1])
        assert ack["stage"] == "ack" and ack["cookie"] == challenge["cookie"], ack
        self.first_sequence, client = Handshake.initial_sequences(challenge["cookie"])
        self.codec.restart((client - 1) & 0x3FFF, (self.first_sequence - 1) & 0x3FFF)
        return self

    def say(self, payload, bits, channel=0, name="Control", index=bunch.NAME_CONTROL_HARDCODED_INDEX, reliable=True, close=False):
        n = self.sequence[channel] = self.sequence.get(channel, 0) + 1
        self.give(self.codec.wrap_control(*bunch.encode_bunch(payload, bits, ch_index=channel, ch_sequence=n, name=name,
                                                              name_index=index, b_reliable=reliable, b_close=close)))

    def call(self, payload, bits):
        self.say(payload, bits, channel=11, name="Actor", index=bunch.NAME_ACTOR_HARDCODED_INDEX)

    def join(self):
        self.connect()
        return self.enter()

    def enter(self):
        for message in (_hello_bits(), _login_bits(), _join_bits()):
            self.say(*message)
        self.call(*begun_play_call())
        self.call(*WORLD_READY)
        return self

    def keys(self, frame, *buttons):
        self.say(*input_packet(frame, buttons), channel=3, name="AltaNetwork", index=None, reliable=False)

    def leave(self):
        self.say(b"", 0, close=True)                         # as the real game does (21 recordings)

    # -- what came back --
    def bunches(self):
        reader = PacketCodec(is_server=False)
        reader.framing = self.codec.framing
        out = []
        for data in self.server.transport.to(self.addr):
            if self.hs.parse(data) is None:
                p = reader.unwrap_packet(data, update_state=False)
                out += [dict(b, packet=p) for b in bunch.decode_bunches_ex(BitReader(p.payload, p.payload_bits))]
        return out

    def calls(self):
        """The numbers of the calls the server made on the player controller."""
        read = (actor.read_client_call(b["payload"], b["bits"]) for b in self.bunches()
                if b["channel"] == 11 and not b["open"])
        return [c.rep_index for c in read]


def play_a_while(server, game, clock, frame, *buttons, seconds=1.0):
    """Keys and world messages, 30 a second, from this input frame on."""
    for n in range(int(seconds * 30)):
        clock.now += 1 / 30
        game.keys(frame + 2 * n, *buttons)
        server.send_world_heartbeats()
    server.send_keepalives()


def prod_of(server, game):
    return server.world_ready[game.addr][1]


def use_up(server, clock, port=50001, client_id=1):
    """A first game that leaves everything behind it changed: long played, hurt, inventory open, fist up."""
    a = Game(server, port, client_id).join()
    a.call(*view_call(-282000.0, -89200.0, 160.0))
    play_a_while(server, a, clock, 26)
    assert server.body_tracker.linked_frame is not None      # its place is known
    server.world.apply_damage(60.0)
    play_a_while(server, a, clock, 5000, I_KEY, FIRE)
    assert server.panels.open == "inventory" and server.body_anim.attacks and server.health.current == 40.0
    assert prod_of(server, a).last_ack > 5000
    a.keys(5100, I_KEY, FIRE)                                # received and not acknowledged yet
    assert server.codec.pending_acks
    return a


def second_game(server, clock, port, client_id=1):
    clock.random.seed(9)
    b = Game(server, port, client_id).connect()
    server.send_keepalives()                                 # goes out before the game has said anything
    b.enter()
    play_a_while(server, b, clock, 26, seconds=2.0)
    b.call(*view_call(0.0, 0.0, 0.0))
    play_a_while(server, b, clock, 150, I_KEY, seconds=2.0)
    return b


def test_the_second_join_is_answered_like_a_first_one():
    """Byte for byte what a server that was just started would send, in every message."""
    with Clock() as clock:
        used, fresh = new_server(), new_server()
        use_up(used, clock)
        start = clock.now = round(clock.now) + 100.0
        b = second_game(used, clock, 50002)
        clock.now = start
        c = second_game(fresh, clock, 50002)
    again, first = used.transport.to(b.addr), fresh.transport.to(c.addr)
    assert len(first) > 60 and len(again) == len(first), (len(again), len(first))
    for n, (x, y) in enumerate(zip(again, first)):
        assert x == y, f"message {n} of {len(first)} differs"


def test_what_the_second_game_gets():
    with Clock() as clock:
        server = new_server()
        a = use_up(server, clock)
        b = Game(server, 50002).join()
        assert a.calls().count(actor.CLIENT_SEND_GAME_PARAMS) == 1
        assert b.calls().count(actor.CLIENT_SEND_GAME_PARAMS) == 1, "the world settings, for each join"
        assert sorted(a.calls()) == sorted(b.calls())        # and the greeting
        assert server.panels.open is None and server.health.current == 100.0 and server.body_anim.attacks == 0
        b.keys(26, I_KEY)                                    # a low frame number: the new game counts from its start
        assert server.input_tracker.last_frame == 26 and prod_of(server, b).last_ack == 26
        assert server.panels.open == "inventory", "its keys work at once"


def test_the_first_game_gets_nothing_more():
    with Clock() as clock:
        server = new_server()
        a = use_up(server, clock)
        b = Game(server, 50002, client_id=1).join()          # the same client id: only the address tells them apart
        before = len(server.transport.to(a.addr))
        expects = server.codec.in_seq
        a.codec.out_seq = expects + 5                        # a packet of its that comes late and looks like the next one
        a.keys(9000, FIRE)
        assert server.codec.in_seq == expects and server.input_tracker is None, "it must not reach the new connection"
        play_a_while(server, b, clock, 26)
        assert len(server.transport.to(a.addr)) == before
        assert list(server.world_ready) == [b.addr] and server.hs_done == {b.addr}


def test_the_same_port_again():
    """The game was closed without a goodbye, and the new one happens to get the same port."""
    with Clock() as clock:
        for client_id in (1, 6):                             # also when the client id is the same by chance
            server = new_server()
            use_up(server, clock, port=50001, client_id=1)
            b = Game(server, 50001, client_id)
            b.join()
            assert server.sessions[b.addr].state == control.LoginState.JOINED
            b.keys(26, I_KEY)
            assert server.input_tracker.last_frame == 26 and server.panels.open == "inventory"


def test_a_probe_does_not_disturb_the_player():
    """SEEN in 14 recordings: while the player is in the world something else sends one first packet and junk."""
    with Clock() as clock:
        server = new_server()
        a = Game(server, 50001).join()
        play_a_while(server, a, clock, 26)
        probe = Game(server, 50009)
        probe.challenge()
        probe.give(b"\xff" * 37)
        probe.give(b"\x00" * 37)
        a.keys(900, I_KEY)
        assert server.hs_done == {a.addr} and prod_of(server, a).last_ack == 900 and server.panels.open == "inventory"


def test_a_repeated_answer_does_not_restart_the_join():
    """The game repeats its first packet after a second without an answer, so a slow server can get two answers to
    two challenges. The game goes by the first Ack."""
    for before in (False, True):                             # on a new server, and after another game
        with Clock() as clock:
            server = new_server()
            if before:
                use_up(server, clock)
            g = Game(server, 50002)
            one = g.challenge()
            clock.now += 1.0
            two = g.challenge()
            assert one["cookie"] != two["cookie"]
            g.connect(one)
            out, joins = server.codec.out_seq, server.joins
            for again in (g.response, g.hs.build_response(two)):
                sent = len(server.transport.sent)
                g.give(again)
                assert len(server.transport.sent) == sent + 1, "the first Ack can have been lost: it goes out again"
                ack = g.hs.parse(server.transport.to(g.addr)[-1])
                assert ack["stage"] == "ack" and ack["cookie"] == one["cookie"]
                assert server.codec.out_seq == out and server.joins == joins
            g.enter()
            g.give(g.response)                               # and a late one, in the middle of the game
            assert server.sessions[g.addr].state == control.LoginState.JOINED and server.joins == joins
            for client_id in (6, 2):                         # another client id is another game, whatever was heard so far
                clock.now += 1.0
                Game(server, 50002, client_id).connect()
                joins += 1
                assert server.joins == joins and server.sessions[g.addr].state != control.LoginState.JOINED


def test_goodbye():
    with Clock() as clock:
        server = new_server()
        a = use_up(server, clock)
        a.leave()
        before = len(server.transport.sent)
        play_a_while(server, a, clock, 9000)                 # nothing goes to a game that has left
        assert len(server.transport.sent) == before
        assert not server.hs_done and not server.world_ready and not server.sessions
        b = Game(server, 50002).join()
        b.keys(26, I_KEY)
        assert server.panels.open == "inventory" and server.health.current == 100.0


def test_a_goodbye_during_the_login():
    server = new_server()
    g = Game(server, 50001).connect()
    g.say(*_hello_bits())
    g.leave()
    assert not server.hs_done and not server.sessions
    Game(server, 50001).join()                               # the same port, straight away
    assert len(server.world_ready) == 1


def test_a_bad_item_does_not_stop_the_player():
    good = [1, 3, 59, 60, 61, 62]                            # main, body, library, backpack, stone, potato
    broken = "barrel@1e39,0|stone+36:1f:5=#99999999@300,0|barrel@nan,0|barrel@500,0,0,inf"      # seen when written
    for name, text, ids in (("ALTA_BAG", "stone*3,potatoe*5", good[:5]), ("ALTA_BAG", "stone*x,potato*5", good[:5]),
                            ("ALTA_BAG", "shirt_t99,potato*5", good[:5]), ("ALTA_BAG", "stone*3,potato*1e39", good[:5]),
                            ("ALTA_BAG", ",".join(["stone"] * 31), good[:4] + list(range(61, 91))),
                            ("ALTA_SPAWNS", "barel@500,0", good), ("ALTA_SPAWNS", broken, good),
                            ("ALTA_SPAWNS", f"barel@500,0|barrel@600,x|{broken}|barrel@700,0", good + [100])):
        os.environ[name] = text
        try:
            server = new_server()
            g = Game(server, 50001).join()
            assert sorted(prod_of(server, g).entities) == ids, (text, sorted(prod_of(server, g).entities))
            assert server.send_world_heartbeats(now=time.monotonic() + 1) == 1
        finally:
            del os.environ[name]
    from ds.world import inventory                           # a data file with the wrong contents
    entity, inventory.Bag._library = inventory.Bag._library, lambda *a: 1 / 0
    try:
        server = new_server()
        g = Game(server, 50001).join()
        assert sorted(prod_of(server, g).entities) == [1, 3] and server.world.bag is None
        assert server.send_world_heartbeats(now=time.monotonic() + 1) == 1
    finally:
        inventory.Bag._library = entity


def test_as_many_things_as_are_let_in_also_fit():
    """All data goes out again when the inventory opens or the health changes, late in the game, in one message."""
    def many(n, what):
        return ",".join([what] * n) if "@" not in what else "|".join([what] * n)
    for items, spawned in ((31, 99), (2, 99), (10, 99), (0, 99)):
        os.environ["ALTA_BAG"], os.environ["ALTA_SPAWNS"] = many(items, "stone*3") or "none", many(spawned, "barrel@500,0")
        try:
            with Clock() as clock:
                server = new_server()
                g = Game(server, 50001).join()
                n = len(prod_of(server, g).entities)
                clock.now += 5000.0                          # frame numbers that take the most room
                play_a_while(server, g, clock, 300_000)
                sent, before = server.heartbeats_sent, server.transport.to(g.addr)
                play_a_while(server, g, clock, 300_100, I_KEY)
                server.world.apply_damage(5.0)
                play_a_while(server, g, clock, 300_200)
                assert server.heartbeats_sent - sent == 60, (items, n, server.heartbeats_sent - sent)
                assert not server.world_errors and n > 18, (items, n)
        finally:
            del os.environ["ALTA_BAG"], os.environ["ALTA_SPAWNS"]


def test_the_test_hits_are_there_for_every_join():
    """run_health_test.bat: 60 health, 15 seconds after the player is in the world. In every game."""
    os.environ["ALTA_HEALTH_HIT"] = "60@15"
    try:
        with Clock() as clock:
            server = new_server()
            for port, seconds, left in ((50001, 10, 100.0), (50002, 14, 100.0), (50003, 16, 40.0), (50004, 16, 40.0)):
                Game(server, port).join()
                for _ in range(seconds * 2 + 1):
                    server.world.player_moved((-282000.0, -89200.0, 160.0))
                    clock.now += 0.5
                assert server.health.current == left, (port, server.health.current)
    finally:
        del os.environ["ALTA_HEALTH_HIT"]


def test_what_the_window_says():
    with Clock() as clock:
        server = new_server()
        server.rx, server.errors = 1, 0
        line = lambda: console.status_line(server, 5.0)
        assert "trying to connect" in line()
        a = Game(server, 50001).join()
        assert "in the world" in line()
        a.keys(5000)
        a.keys(5002)
        assert "2 input messages from the game; 2 decoded, input frame 5002" in line(), line()
        a.leave()
        assert "has left" in line() and "in the world" not in line(), line()
        b = Game(server, 50002).connect()
        assert "logging in" in line(), line()
        b.say(*_hello_bits())
        b.say(*_login_bits())
        b.say(*_join_bits())
        assert "has joined" in line() and "in the world" not in line() and "input" not in line(), line()
        b.keys(26)
        assert "1 input messages from the game; 1 decoded, input frame 26" in line(), line()


def test_the_window_tells_every_join():
    import logging
    said, old = [], console.say
    console.say = said.append
    handler = console.FriendlyConsole()
    root = logging.getLogger("ds")
    level = root.level
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    try:
        server = new_server()
        Game(server, 50001).join().leave()
        first = len(said)
        Game(server, 50002).join()
    finally:
        console.say = old
        root.removeHandler(handler)
        root.setLevel(level)
    joined = [s for s in said if s.startswith("Handshake done")]
    settings = [s for s in said if s.startswith("Sent the world settings")]
    worlds = [s for s in said if s.startswith("First world update sent")]
    assert len(joined) == len(settings) == len(worlds) == 2, said
    assert any("has left" in s for s in said[:first]) and not any(s.startswith("Problem") for s in said), said


def test_lateness_starts_again_with_a_new_game():
    for told in (True, False):
        m = play.Lateness()
        for i in range(50):
            m.feed(5000.0 + i * 16, (300 + i * 16) % 1000)
        if told:
            m.new_game()
        warned = [m.feed(6600.0 + i * 16, (100 + i * 16) % 1000) for i in range(50)]       # another clock: not late
        assert (m.worst < 1.0 and not any(warned)) == told
    with tempfile.TemporaryDirectory() as folder:            # and the launcher's server says so to it
        server = play.RecordingDS(Path(folder), Path(folder) / "capture")
        server.transport = Transport()
        Game(server, 50001).join()
        server.lateness.feed(5000.0, 300)
        assert server.lateness.prev is not None
        Game(server, 50002).connect()
        assert server.lateness.prev is None
        server.close()


def test_how_far_it_came():
    """The stage in the summary is that of the whole run; the regular line tells about the connected game."""
    with tempfile.TemporaryDirectory() as folder:
        server = play.RecordingDS(Path(folder), Path(folder) / "capture")
        server.transport = Transport()
        a = Game(server, 50001).connect()
        for message in (_hello_bits(), _login_bits(), _join_bits()):
            a.say(*message)
        a.leave()
        assert server.stage().startswith("joined") and "has left" in server.stage(now=True)
        Game(server, 50004).connect()                        # a later game that comes less far does not lower it
        assert server.stage().startswith("joined") and "joined" not in server.stage(now=True), server.stage(now=True)
        b = Game(server, 50002).join()
        assert server.stage() == server.stage(now=True) and "begun play" in server.stage()
        b.leave()
        Game(server, 50003).connect()
        assert "begun play" in server.stage() and "begun play" not in server.stage(now=True), server.stage(now=True)
        server.close()


def test_the_games_own_log_is_told_for_every_join():
    said, old = [], console.say
    console.say = said.append
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "client.log"
            tail = console.GameLogTail(path)
            for _ in range(2):
                with path.open("a", encoding="utf-8") as f:
                    f.write("LogNet: Browse: 127.0.0.1:7777/Game/X\nLogNet: Welcomed by server\nLogNet: Welcomed by server\n")
                tail.poll()
    finally:
        console.say = old
    assert said == ["Game: connecting to the server", "Game: the server welcomed us"] * 2, said


def test_over_real_ports():
    """The game's port is closed (it crashed, no goodbye) while the server goes on sending: the server must still hear
    the next one. On Windows each of those packets comes back as an error on the server's own socket."""
    async def main():
        loop = asyncio.get_running_loop()
        transport, server = await loop.create_datagram_endpoint(lambda: DSProtocol(log_level="off"),
                                                                local_addr=("127.0.0.1", 0))
        home = transport.get_extra_info("sockname")

        class Wire:
            """What Game needs of a server: the answers, taken off a real socket."""
            def __init__(self):
                self.transport, self.answers = self, []
                self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self.sock.bind(("127.0.0.1", 0))
                self.sock.setblocking(False)
                self.port = self.sock.getsockname()[1]

            def datagram_received(self, data, addr):
                self.sock.sendto(data, home)

            async def listen(self):
                for _ in range(20):
                    await asyncio.sleep(0.005)
                    try:
                        while True:
                            self.answers.append(self.sock.recv(4096))
                    except BlockingIOError:
                        pass

            def to(self, addr):
                return self.answers

        async def join():
            wire = Wire()
            g = Game(wire, wire.port)
            wire.datagram_received(g.hs.build_initial(g.addr), g.addr)
            await wire.listen()
            challenge = g.hs.parse(wire.answers[-1])
            wire.datagram_received(g.hs.build_response(challenge), g.addr)
            await wire.listen()
            theirs, ours = Handshake.initial_sequences(challenge["cookie"])
            g.codec.restart((ours - 1) & 0x3FFF, (theirs - 1) & 0x3FFF)
            for message in (_hello_bits(), _login_bits(), _join_bits()):
                g.say(*message)
            g.call(*begun_play_call())
            g.call(*WORLD_READY)
            await wire.listen()
            return wire, g

        first, _ = await join()
        assert len(server.world_ready) == 1
        first.sock.close()
        for _ in range(20):
            server.send_keepalives()
            await asyncio.sleep(0.005)
        second, g = await join()
        assert list(server.world_ready) == [g.addr] and g.calls().count(actor.CLIENT_SEND_GAME_PARAMS) == 1
        second.sock.close()
        transport.close()

    asyncio.run(main())


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as ex:                          # noqa: BLE001 - show every one that fails
                failed += 1
                print("FAIL", name, "-", type(ex).__name__, str(ex)[:300])
    print("all passed" if not failed else f"{failed} failed")
    sys.exit(1 if failed else 0)
