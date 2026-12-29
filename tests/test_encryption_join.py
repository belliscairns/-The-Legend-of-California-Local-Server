"""cc-5 (completed by lead after the worker timed out): AES-GCM packet framing +
the unencrypted local join.

Standalone (no pytest in the repo venv): `python tests/test_encryption_join.py`.
The encrypted-path test SKIPs cleanly when `cryptography` is absent (it is not
required: the client accepts the 0x00-marker plaintext path with no key).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.aesgcm import AESGCMComponent, AESGCMError, PLAIN_MARKER, _HAVE_CRYPTO
from ds.unreal import control
from ds.unreal.bitio import BitReader, BitWriter

results = {"pass": 0, "skip": 0, "fail": 0}


def _ok(n): results["pass"] += 1; print("OK   " + n)
def _skip(n, why): results["skip"] += 1; print("SKIP %s: %s" % (n, why))


def test_plaintext_roundtrip_no_key():
    comp = AESGCMComponent()                  # no key -> plaintext
    assert not comp.encrypting
    pkt = b"\x09\xC0\xFF\x0D some netconnection bytes"
    wire = comp.outgoing(pkt)
    assert wire[0] == PLAIN_MARKER == 0x00, "plaintext must carry a 0x00 marker"
    assert wire[1:] == pkt
    assert comp.incoming(wire) == pkt, "plaintext decode must strip the marker, no key"
    _ok("plaintext_roundtrip_no_key")


def test_encrypted_marker_without_key_is_dropped():
    comp = AESGCMComponent()
    try:
        comp.incoming(b"\x7f" + os.urandom(40))   # non-zero marker, no key
    except AESGCMError:
        _ok("encrypted_marker_without_key_is_dropped")
        return
    raise AssertionError("a non-zero marker with no key must be dropped")


def test_bad_key_length_rejected():
    try:
        AESGCMComponent(key=b"\x01" * 16)          # not 32 bytes
    except AESGCMError:
        _ok("bad_key_length_rejected")
        return
    raise AssertionError("a non-32-byte key must be rejected")


def test_encrypted_roundtrip_if_available():
    if not _HAVE_CRYPTO:
        return _skip("encrypted_roundtrip_if_available", "cryptography not installed (plaintext is the accepted path)")
    key = os.urandom(32)
    comp = AESGCMComponent(key=key)
    assert comp.encrypting
    pkt = b"encrypted netconnection payload \x00\x01\x02"
    wire = comp.outgoing(pkt)
    assert wire[0] != 0x00, "encrypted datagram's first byte (IV[0]) must be non-zero"
    assert comp.incoming(wire) == pkt
    # a different key must fail the GCM auth tag
    try:
        AESGCMComponent(key=os.urandom(32)).incoming(wire)
    except AESGCMError:
        pass
    else:
        raise AssertionError("decrypt with the wrong key must fail the auth tag")
    _ok("encrypted_roundtrip_if_available")


def test_unencrypted_join_hello_compatible():
    # The local DS runs the UNENCRYPTED join: the client's Hello carries an empty
    # EncryptionToken and must be compatible, so the server skips NMT_EncryptionAck.
    hw = BitWriter()
    hw.write_bits(control.NMT_Hello, 8)
    hw.write_bits(1, 8)                                # is_little_endian
    hw.write_uint32(control.NETWORK_CHECKSUM)
    control.write_fstring(hw, "")                      # empty encryption token
    hw.write_bits(control.LOCAL_NETWORK_FEATURES, 16)
    mtype, msg = control.parse_control_message(BitReader(hw.to_bytes(), hw.num_bits))
    assert mtype == control.NMT_Hello
    assert control.hello_compatible(msg)
    assert msg.encryption_token == "", "empty token => unencrypted local join"
    _ok("unencrypted_join_hello_compatible")


TESTS = [test_plaintext_roundtrip_no_key, test_encrypted_marker_without_key_is_dropped,
         test_bad_key_length_rejected, test_encrypted_roundtrip_if_available,
         test_unencrypted_join_hello_compatible]

if __name__ == "__main__":
    for t in TESTS:
        try:
            t()
        except AssertionError as e:
            results["fail"] += 1; print("FAIL %s: %s" % (t.__name__, e))
    print("\n%d pass, %d skip, %d fail" % (results["pass"], results["skip"], results["fail"]))
    sys.exit(1 if results["fail"] else 0)
