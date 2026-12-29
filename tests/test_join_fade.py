"""The black screen of a join (ds/join_fade.py). Standalone: `python tests/test_join_fade.py`."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds import join_fade as J  # noqa: E402
from ds.unreal import actor, rpc_table  # noqa: E402
from ds.unreal.bitio import BitReader  # noqa: E402
from ds.world import producer  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

# Packets per half second after "world ready" in the two joins of run 145133.
FIRST = [1, 1, 4, 1, 7, 0, 2, 4, 19, 12, 8, 0, 0, 0, 3, 41, 49, 37, 32, 30, 35]
# Run 004441 (a direct start): with the old rule it opened at 4.8 s, and at 6.5 s the ground was still white.
WHITE = [3, 5, 5, 2, 0, 0, 4, 14, 24, 26, 24, 41, 24, 38, 21, 27, 44, 47, 48, 45]
# Run 20261226-004503, a game held at 30 pictures a second: "done waiting on voxels" at 2.8 s, black for the whole 20 s with the older rules.
THIRTY = [9, 1, 1, 7, 4, 8, 18, 17, 17, 17, 17, 17, 17, 16, 17, 17, 17, 17, 17, 17, 17, 16, 17, 17, 17, 16, 17, 17, 17, 16, 17, 17]
# Run 20261226-003655, beside another heavy program: the pauses at 6.5 s and at 9 to 10 s must not open it.
STARVED = [3, 0, 1, 4, 7, 2, 0, 0, 4, 2, 8, 7, 12, 8, 18, 24, 30, 8, 0, 0, 23, 28, 25, 38, 45, 32, 39, 30, 31, 34, 37]
SECOND = [1, 1, 5, 0, 3, 1, 0, 2, 2, 1, 6, 5, 27, 30, 32, 41, 36, 40]


class Server:
    def __init__(self):
        self.sent = []

    def _send_bunch(self, addr, payload, bits, **more):
        self.sent.append((payload, bits, more["ch_index"]))


def test_the_call():
    assert J.CLIENT_SET_CAMERA_FADE == 45
    payload, bits = J.build_fade(1.0, 0.0, 2.0, False)
    r = BitReader(payload, bits)
    assert (r.read_bit(), r.read_bit()) == (0, 1)
    size = 1 + 1 + 1 + 128 + 1 + 32 + 1 + 1              # each parameter: see HUD_RPC_WIRE.md
    plain, plain_bits = actor.build_server_call(45, size, bytes(21))
    assert bits == plain_bits
    body = [r.read_bit() for _ in range(r.bits_left)][-size:]
    raw = lambda a, n: bytes(sum(body[a + 8 * i + k] << k for k in range(8)) for i in range(n))
    assert body[:3] == [1, 0, 1] and struct.unpack("<dd", raw(3, 16)) == (1.0, 0.0)
    assert body[131] == 1 and struct.unpack("<f", raw(132, 4)) == (2.0,) and body[-2:] == [0, 0]
    print("the call has the parameters of the game's own table: OK")


def opened(counts, ends=30.0):
    server = Server()
    fade, now, at = J.JoinFade(server, "game", 11), 100.0, None
    assert len(server.sent) == 1 and server.sent[0][2] == 11
    packets = sorted(100.0 + 0.5 * i + 0.5 * (k + 0.5) / n for i, n in enumerate(counts) for k in range(n))
    while now < 100.0 + ends and at is None:
        while packets and packets[0] <= now:
            fade.packet(packets.pop(0))
        fade.step(now)
        at = now - 100.0 if fade.open else None
        now += 1 / 62.5
    for _ in range(50):
        fade.step(now)
    assert len(server.sent) == 2                         # it opens once
    return at


def test_it_opens_when_the_game_runs_smoothly():
    first, second, never = opened(FIRST), opened(SECOND), opened([5] * 60)
    white, slow = opened(WHITE), opened([4] * 6 + [30] * 40)
    assert 8.0 <= first <= 9.5, first                    # the short burst at 4 s was not the end of it
    assert 7.0 <= second <= 9.1, second                  # "done waiting on voxels" was at 6.0 s
    assert 8.0 <= white <= 9.6, white                    # full speed begins at 7 s, after the last dip
    assert 6.5 <= slow <= 7.2, slow                      # a game held at 60 pictures a second does not wait for the 20 s
    thirty, starved = opened(THIRTY), opened(STARVED)
    assert 7.0 <= thirty <= 8.6, thirty                  # five steady seconds, and not 20
    assert starved >= 11.5, starved
    assert abs(never - J.LONGEST) < 0.1, never
    print(f"it opens {first:.1f} s and {second:.1f} s after the world in the two measured joins, and after 20 s in any case: OK")


def test_in_the_whole_server():
    with Started() as g:
        assert g.server.join_fade is None
    with Started(ALTA_JOIN_FADE="1") as g:
        fade = g.server.join_fade
        assert fade is not None and not fade.open
        g.play(seconds=J.LONGEST + 1.0)                  # this stand-in sends 30 packets a second: it opens by the time
        assert fade.open and not [x for x in g.faults.lines if "FADE" in x or "black" in x], g.faults.lines
    print("off without the switch; with it black at the start of the join, and open again: OK")


def test_the_loading_script():
    seen, real = [], producer.encode_ds_data

    def spy(instances, *more, **named):
        for _inst, net, state in instances:
            if net == J.LOADING:
                seen.append((state["branch_value"], state["var_values"][J.DO_FIRST_LOAD]))
        return real(instances, *more, **named)
    places = [m for m in list(sys.modules.values()) if getattr(m, "encode_ds_data", None) is real]
    for m in places:
        m.encode_ds_data = spy
    try:
        with Started(ALTA_JOIN_FADE="1") as g:
            assert not seen                              # the black alone: the script is not sent
        with Started(ALTA_JOIN_FADE="screen") as g:
            assert seen and set(seen) == {(1, False)}, seen[:4]
            g.play(seconds=J.LONGEST + 1.0)
            assert g.server.join_fade.open and seen[-1] == (5, False), seen[-3:]
            first = seen.index((5, False))
            assert set(seen[:first]) == {(1, False)} and set(seen[first:]) == {(5, False)}      # once, and it stays
            assert not g.faults.lines, g.faults.lines
    finally:
        for m in places:
            m.encode_ds_data = real
    print("the loading script says 'loading' until the picture opens, and 'loaded' from then on: OK")


if __name__ == "__main__":
    test_the_call(); test_it_opens_when_the_game_runs_smoothly(); test_in_the_whole_server(); test_the_loading_script()
