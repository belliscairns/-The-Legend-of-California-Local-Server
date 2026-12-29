"""Clicks in the game's windows: read, answered, confirmed, and never in the way of the keys.

Until 22 December 2026 one click inside the inventory made the server throw away every later message of the game: the
inventory could not be closed any more, and no key did anything (SEEN, run 133100).
Standalone: `python tests/test_clicks.py`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal import bunch
from ds.unreal.bitio import BitReader, BitWriter
from ds.world import producer
from ds.world.input_decode import InputTracker, decode_input_packet, read_input_packet
from ds.world.body_anim import FIRE
from ds.world.panels import TAB
from tests.test_rejoin import Clock, Game, input_packet, new_server, prod_of

PLAYER, FRAME_STATE, GRID_STATE = 3, 2, 3
# Recorded: the game's message after a click in the backpack, one on the tile below and one on the X (run 140234).
RECORDED = (1300, "191ee912047c1a0fbe05000000800000000000020010000070150aaefd848375b0b9e60f05980cf970b6640152002280087022013414c091143"
            "2c03470020e4dc18467200999355c01a40190019c019401d0010c01b001a4018c01ac0194019001a02370b20a263c0349c8ace10a200d800ce00ca"
            "00c800e6008800d200d600c600da00c800c009d81237530e119484264084f006e0043006c006f0073006500640008")


class Changes:
    """Writes a value the way the game does: "changed?" answers as run-length codes (input_decode._Q reads them)."""
    RUNS = {1: "01", 3: "001", 2: "0001", 5: "00001", 4: "000001"}       # so many times unchanged, then changed

    def __init__(self):
        self.w, self.unchanged = BitWriter(), 0
        self.raw("0")                                        # not tagged

    def raw(self, bits):
        for b in bits:
            self.w.write_bit(int(b))

    def same(self, times=1):
        self.unchanged += times

    def changed(self):
        self.raw(self.RUNS[self.unchanged] if self.unchanged else "1")
        self.unchanged = 0

    def number(self, value, wide=32):
        self.changed()
        self.raw("1100")                                     # the longest form of a difference, plus
        self.w.write_bits(value, wide)

    def end(self):
        if self.unchanged:
            self.changed()                                   # the "then changed" is never asked for
        return self.w


def one_shot(number, frame, *events, action=False):
    """One Alta::FPendingOneShotInputs; events are (entity, script instance, state, name). action: an item was right-clicked.
    Its value is of a type the server does not know, so the message cannot be read past it."""
    c = Changes()
    c.changed(), c.changed()                                 # whole, element
    c.number(number)
    c.changed(), c.number(frame)
    if events:
        c.changed(), c.changed()                             # UserWidgetInputs, its length
        c.raw("00")
        c.w.write_bits(len(events), 4)
        c.same()                                             # no tail to compare with
        for entity, instance, state, name in events:
            c.changed(), c.changed(), c.changed()            # element, NodeId, Data
            c.number(entity), c.number(instance), c.number(state, 16)
            c.changed()                                      # PulseName, a text with an 8 bit length
            c.raw("10")
            c.w.write_bits(len(name), 8)
            c.w.write_bytes(name.encode("utf-16-le"))
            c.same()                                         # Parameters
    else:
        c.same()
    if action:
        c.changed(), c.changed()                             # ClientOnlyExitInputs, its length
        c.raw("00")
        c.w.write_bits(1, 4)
        c.same()
        c.changed(), c.changed(), c.changed()
        c.number(60), c.number(4), c.number(23, 16)
        c.changed(), c.changed(), c.changed()                # Data, its own data, its type
        c.raw("111" "1110" "0")                              # the store, then the type's number in 64 bits
        c.w.write_bits(0x066e9e816b44165b, 64)
        c.w.write_bits(0x5a5a5a5a, 32)                       # the value
    else:
        c.same()
    return c.end()


def message(frame, buttons, shots):
    """The game's channel-3 message: one input command and these one-shots."""
    data, bits = input_packet(frame, buttons)
    r = BitReader(data, bits)
    bunch.read_serialize_int_packed(r), bunch.read_serialize_int_packed(r)
    w = BitWriter()
    for _ in range(r.bits_left - 8):                         # without the "no one-shots" at its end
        w.write_bit(r.read_bit())
    bunch.write_serialize_int_packed(w, len(shots))
    for shot in shots:
        producer.append_bits(w, shot)
    out = BitWriter()
    bunch.write_serialize_int_packed(out, 1)
    bunch.write_serialize_int_packed(out, w.num_bits)
    producer.append_bits(out, w)
    return out.to_bytes(), out.num_bits


def click(n, frame):
    return one_shot(n, frame, (PLAYER, 9, GRID_STATE, "WidgetClicked"))


def in_the_world(server, clock):
    game = Game(server, 50001).join()
    play(server, game, clock, seconds=1.0)
    return game


def frame_number(server, seconds_from_now=0.0):
    """The game's frame now: it runs along with the server's."""
    import time
    (t0, _prod), = server.world_ready.values()
    return 1 + int((time.monotonic() + seconds_from_now - t0) * server.HEARTBEAT_HZ)


def play(server, game, clock, buttons=(), shots=(), seconds=0.3):
    """The game's messages and the server's, 30 a second. Like the game, it repeats every one-shot not yet confirmed."""
    for _ in range(round(seconds * 30)):
        clock.now += 1 / 30
        confirmed = prod_of(server, game).oneshot_ack
        left = [s for n, s in shots if n > confirmed]
        game.say(*message(frame_number(server), buttons, left), channel=3, name="AltaNetwork", index=None, reliable=False)
        server.send_world_heartbeats()
    return left if shots else []


def sent_ack(server, game):
    """OneShotAck (P4) in the newest world message, read back from the wire."""
    last = [b for b in game.bunches() if b["channel"] == 3][-1]
    r = BitReader(last["payload"], last["bits"])
    assert r.read_bit() == 1
    producer.read_packed_u32(r)
    for _ in range(3):
        producer.read_packed_u32(r)
    producer.read_packed_i32(r)
    return producer.read_packed_u32(r)


def panel_instance(server):
    return server.panels._frame[1]


def test_a_recorded_click_reads_to_the_last_bit():
    p = decode_input_packet(bytes.fromhex(RECORDED[1]), RECORDED[0])
    assert p.leftover_bits == 0 and [s["Id"] for s in p.one_shots] == [1, 2, 3]
    at = [(e["NodeId"]["Data"]["EntityId"], e["NodeId"]["Data"]["NodeIndex"], e["PulseName"])
          for s in p.one_shots for e in s["UserWidgetInputs"]]
    assert at == [(3, GRID_STATE, "WidgetClicked")] * 2 + [(3, FRAME_STATE, "OnClosed")]


def test_an_unreadable_action_costs_neither_the_keys_nor_its_number():
    data, bits = message(500, [TAB], [click(1, 490), one_shot(2, 495, action=True)])
    p = read_input_packet(data, bits)
    assert p.problem and p.part == "one-shot" and [s["Id"] for s in p.one_shots] == [1]
    t = InputTracker(clock=lambda: 0.0)
    pkt, fresh, _lines, err = t.feed(data, bits)
    assert err and [c["Frame"]["Value"] for c in fresh] == [500] and t.last_one_shot == 2
    assert [s["Id"] for s in pkt.new_one_shots] == [1, 2]
    pkt, fresh, _lines, _err = t.feed(data, bits)            # the game repeats it
    assert fresh == [] and pkt.new_one_shots == []


def test_a_command_the_server_cannot_read_whole_costs_neither_its_key_nor_the_click_behind_it():
    """A command with ImguiInputEvents changed, a member the server has no reading for: its frame, keys and look stand in
    front of that member. Until 24 December 2026 the command was dropped and its frame never confirmed, so the game sent
    it again in front of everything else: this TAB was never heard, the click behind it never read. Now the key counts,
    the frame is confirmed, and the click comes with the first message without that command. The trouble is logged once,
    however often the game repeats the message."""
    import logging
    from tests.test_input_decode import NOT_KNOWN, command, message as built
    lines, handler = [], logging.Handler()
    handler.emit = lambda record: lines.append(record.getMessage())
    with Clock() as clock:
        server = new_server()
        game = in_the_world(server, clock)
        play(server, game, clock)
        prod, repeats = prod_of(server, game), 0
        assert server.panels.open is None and prod.oneshot_ack == 0
        logging.getLogger("ds.unknown").addHandler(handler)
        try:
            stopped = frame_number(server, 1 / 30)
            for n in range(12):
                clock.now += 1 / 30
                if n < 5 or prod.last_ack < stopped:         # the confirmation is 5 messages on its way; never, before
                    data, bits = built([command(stopped, [TAB], unchanged=11, behind=NOT_KNOWN)], [click(1, stopped)])
                    repeats += 1
                else:
                    data, bits = message(frame_number(server), [], [] if prod.oneshot_ack else [click(1, stopped)])
                game.say(data, bits, channel=3, name="AltaNetwork", index=None, reliable=False)
                server.send_world_heartbeats()
        finally:
            logging.getLogger("ds.unknown").removeHandler(handler)
        assert server.panels.open == "inventory", "the TAB of the command that was read in part"
        assert repeats == 5 and prod.last_ack >= stopped, "its frame is confirmed: the game stops sending it"
        assert prod.oneshot_ack == 1 == sent_ack(server, game), "the click behind it, one message later"
        about = [line for line in lines if "ImguiInputEvents" in line]
        assert len(about) == 1 and "are used" in about[0], lines
        counts = [n for kind, n in server._unknown_log().counts.items() if "ImguiInputEvents" in kind]
        assert counts == [5], server._unknown_log().counts


def test_an_unreadable_action_costs_only_what_stands_behind_it_in_its_own_one_shot():
    """One one-shot holds a click and an action the server cannot read; a second click stands behind it. The click in the
    same one-shot stands in front of the action and counts at once. The second click cannot be found in this message (no
    member says how long it is); the game sends it again once the first is confirmed, and then it counts."""
    t = InputTracker(clock=lambda: 0.0)
    both = one_shot(1, 495, (PLAYER, 9, GRID_STATE, "WidgetClicked"), action=True)
    pkt, fresh, _lines, err = t.feed(*message(500, [TAB], [both, click(2, 496)]))
    assert err and [c["Frame"]["Value"] for c in fresh] == [500] and pkt.part == "one-shot"
    half, = pkt.new_one_shots
    assert half["Id"] == 1 == t.last_one_shot and half["Unread"]
    assert [(e["NodeId"]["Data"]["NodeIndex"], e["PulseName"]) for e in half["UserWidgetInputs"]] == [(GRID_STATE, "WidgetClicked")]
    assert len(half["ClientOnlyExitInputs"]) == 1 and half["ClientOnlyExitInputs"][0]["SourceNodeId"]["Data"]["EntityId"] == 60
    pkt, _fresh, _lines, err = t.feed(*message(501, [], [click(2, 496)]))        # 1 is confirmed and gone
    assert err is None and [s["Id"] for s in pkt.new_one_shots] == [2]


def test_a_wrong_number_far_ahead_does_not_silence_the_clicks_after_it():
    t = InputTracker(clock=lambda: 0.0)
    ids = lambda frame, *shots: [s["Id"] for s in t.feed(*message(frame, [], list(shots)))[0].new_one_shots]
    assert ids(100, click(70, 99)) == [70], "the first after a join may be any: the game goes on counting"
    assert ids(101, click(2 * 10 ** 9, 100)) == [] and t.last_one_shot == 70
    assert ids(102, one_shot(2 * 10 ** 9, 100, action=True)) == [] and t.last_one_shot == 70
    assert ids(103, click(71, 102)) == [71]


def test_the_inventory_still_closes_after_clicks():
    with Clock() as clock:
        server = new_server()
        game = in_the_world(server, clock)
        play(server, game, clock, [TAB])
        assert server.panels.open == "inventory"
        now = frame_number(server)
        shots = [(1, click(1, now)), (2, click(2, now + 1)), (3, one_shot(3, now + 2, action=True))]
        assert play(server, game, clock, shots=shots) == [], "confirmed: the game stops repeating them"
        assert sent_ack(server, game) == 3
        assert server.panels.open == "inventory"             # a click on the grid does not close it
        for n in range(4):                                   # shut, open, shut, open
            play(server, game, clock, [TAB])
            assert server.panels.open == (None if n % 2 == 0 else "inventory"), n
            play(server, game, clock)


def test_a_double_click_in_the_inventory_throws_no_punch():
    with Clock() as clock:
        server = new_server()
        game = in_the_world(server, clock)
        play(server, game, clock, [TAB])
        play(server, game, clock, [FIRE], seconds=1.0)       # how the game reports a double click's second press (run 141223)
        play(server, game, clock, [FIRE, TAB])               # shut while the button is still down
        play(server, game, clock, [FIRE], seconds=1.0)
        assert server.panels.open is None and server.body_anim.attacks == 0
        play(server, game, clock)
        play(server, game, clock, [FIRE])
        assert server.body_anim.attacks == 1


def test_the_x_closes_the_inventory():
    with Clock() as clock:
        server = new_server()
        game = in_the_world(server, clock)
        play(server, game, clock, [TAB])
        play(server, game, clock)
        own, before = panel_instance(server), server.panels.version
        assert server.panels.open == "inventory" and own != 0
        pressed = frame_number(server, 1 / 30)
        x = (1, one_shot(1, pressed, (PLAYER, own, FRAME_STATE, "OnClosed")))
        play(server, game, clock, shots=[x], seconds=1 / 30)
        assert server.panels.open is None and server.input_changed == pressed
        play(server, game, clock)
        assert server.panels.version == before + 1
        play(server, game, clock, [TAB])
        assert server.panels.open == "inventory", "and it opens again"
        late = (2, one_shot(2, 10 ** 9, (PLAYER, own, FRAME_STATE, "OnClosed")))
        play(server, game, clock, shots=[late])
        assert server.panels.open is None and server.input_changed <= server.input_seen + 8, "a wrong frame number"
        play(server, game, clock, [TAB])
        assert server.panels.open == "inventory"


def test_only_the_x_of_this_window_closes_it():
    with Clock() as clock:
        server = new_server()
        game = in_the_world(server, clock)
        play(server, game, clock, [TAB])
        own = panel_instance(server)
        for event in ((PLAYER, own, GRID_STATE, "OnClosed"), (PLAYER, own + 1, FRAME_STATE, "OnClosed"),
                      (60, own, FRAME_STATE, "OnClosed"), (PLAYER, own, FRAME_STATE, "WidgetClicked")):
            assert not server.panels.feed_click(*event), event
        assert server.panels.open == "inventory"
        play(server, game, clock), play(server, game, clock, [TAB])
        assert server.panels.open is None and not server.panels.feed_click(PLAYER, own, FRAME_STATE, "OnClosed")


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
    sys.exit(bool(failed))
