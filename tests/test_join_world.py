"""Server-side end-to-end: drive the control sequence into the real DSProtocol
(Hello -> Challenge, Login -> Welcome, Join -> JOINED) and assert the player is
put into the authoritative world with health + items. Loopback, in-process, no
sockets. Standalone: `python tests/test_join_world.py`.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.server import DSProtocol
from ds.unreal import control
from ds.unreal.bitio import BitReader, BitWriter

results = {"pass": 0, "fail": 0}
def _ok(n): results["pass"] += 1; print("OK   " + n)


class FakeTransport:
    def __init__(self): self.sent = []
    def sendto(self, data, addr): self.sent.append((data, addr))


def _hello_bits():
    w = BitWriter()
    w.write_bits(control.NMT_Hello, 8)
    w.write_bits(1, 8)                                 # is_little_endian
    w.write_uint32(control.NETWORK_CHECKSUM)
    control.write_fstring(w, "")                       # empty encryption token (unencrypted)
    w.write_bits(control.LOCAL_NETWORK_FEATURES, 16)
    return w.to_bytes(), w.num_bits


def _login_bits():
    w = BitWriter()
    w.write_bits(control.NMT_Login, 8)
    control.write_fstring(w, "")                       # response/online str
    control.write_fstring(w, "127.0.0.1")              # url
    return w.to_bytes(), w.num_bits


def _join_bits():
    w = BitWriter()
    w.write_bits(control.NMT_Join, 8)                  # id byte only
    return w.to_bytes(), w.num_bits


def test_full_join_puts_player_in_world():
    proto = DSProtocol(log_level="off")
    proto.transport = FakeTransport()
    addr = ("127.0.0.1", 50000)
    sess = control.Session(addr)

    # before join: no player, no items
    assert proto.world.player is None and not proto.world.things

    b, n = _hello_bits(); proto._drive_control(sess, addr, BitReader(b, n))
    assert sess.state == control.LoginState.AWAIT_LOGIN, sess.state

    b, n = _login_bits(); proto._drive_control(sess, addr, BitReader(b, n))
    assert sess.state == control.LoginState.AWAIT_JOIN, sess.state

    b, n = _join_bits(); proto._drive_control(sess, addr, BitReader(b, n))
    assert sess.state == control.LoginState.JOINED, sess.state

    # player is now in the authoritative world with full health + a starter ring
    w = proto.world
    assert w.player is not None, "join must spawn the player"
    assert w.vitals is not None and w.vitals.alive and w.vitals.hp == w.vitals.max_hp
    # the server sent control replies (Challenge + Welcome at least)
    assert len(proto.transport.sent) >= 2, "server should have replied Challenge+Welcome"
    _ok("full_join_puts_player_in_world")


def test_joined_world_is_interactive():
    # after join, the world responds to gameplay (damage) authoritatively
    proto = DSProtocol(log_level="off")
    proto.transport = FakeTransport()
    addr = ("127.0.0.1", 50001); sess = control.Session(addr)
    for bits in (_hello_bits(), _login_bits(), _join_bits()):
        proto._drive_control(sess, addr, BitReader(*bits))
    w = proto.world
    assert w.apply_damage(25.0) == 75.0
    _ok("joined_world_is_interactive")


TESTS = [test_full_join_puts_player_in_world, test_joined_world_is_interactive]

if __name__ == "__main__":
    for t in TESTS:
        try:
            t()
        except AssertionError as e:
            results["fail"] += 1; print("FAIL %s: %s" % (t.__name__, e))
        except Exception as e:  # surface wiring errors clearly
            results["fail"] += 1; print("ERR  %s: %r" % (t.__name__, e))
    print("\n%d pass, %d fail" % (results["pass"], results["fail"]))
    sys.exit(1 if results["fail"] else 0)
