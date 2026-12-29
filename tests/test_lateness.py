"""The server keeps up with the game: the lateness meter, and the whole-byte bit code against a bit-by-bit one."""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.play import Lateness
from ds.unreal.bitio import BitReader, BitWriter


def test_lateness_is_read_off_the_games_own_clock():
    m = Lateness()
    lines = [m.feed(5000.0 + i * 16, (300 + i * 16) % 1000) for i in range(400)]        # handled at once
    assert not any(lines) and m.worst < 1.0
    # from here on the server needs 24 ms for each 16 ms packet
    lines = [m.feed(5000.0 + 400 * 16 + i * 24, (300 + (400 + i) * 16) % 1000) for i in range(200)]
    assert 1500 < m.now < 1700 and m.late_packets > 100, m.now
    said = [x for x in lines if x]
    assert len(said) == 1 and "[LATE]" in said[0], said


def test_a_long_silence_while_the_game_loads_is_not_lateness():
    m = Lateness()
    m.feed(0.0, 0)
    m.feed(16700.0, 700)
    assert m.now < 1.0
    assert m.feed(16716.0, None) is None and m.feed(16716.0, 1023) is None          # packets without the clock


def test_bits_are_written_and_read_as_one_by_one():
    rnd = random.Random(7)
    for _ in range(500):
        w, bits = BitWriter(), []
        for _ in range(rnd.randrange(1, 10)):
            n, v = rnd.randrange(0, 70), rnd.randrange(-2 ** 40, 2 ** 70)
            w.write_bits(v, n)
            bits += [(v >> i) & 1 for i in range(n)]
            if rnd.random() < 0.3:
                w.write_bit(1)
                bits.append(1)
        want = bytearray((len(bits) + 7) >> 3)
        for i, b in enumerate(bits):
            want[i >> 3] |= b << (i & 7)
        assert w.to_bytes() == bytes(want) and w.num_bits == len(bits)
        r, at = BitReader(bytes(want), len(bits)), 0
        while at < len(bits):
            n = min(rnd.randrange(1, 40), len(bits) - at)
            assert r.read_bits(n) == sum(b << i for i, b in enumerate(bits[at:at + n]))
            at += n
        for read in (lambda: r.read_bits(1), lambda: r.read_bytes(1), r.read_bit):
            try:
                read()
            except EOFError:
                continue
            raise AssertionError("read past the end")


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
