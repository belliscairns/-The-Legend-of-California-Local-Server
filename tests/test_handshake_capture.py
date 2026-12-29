"""Handshake layout against bytes captured from the real client (2026-12-20,
captures/respond-20261220-232411.rx.capture), plus a full exchange through the
real DSProtocol. Standalone: `python tests/test_handshake_capture.py`.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ds.server import DSProtocol
from ds.unreal.handshake import Handshake
from ds.unreal.packet import _strip_terminator

# Three consecutive InitialPackets as the game sent them (resends 0, 1, 2).
# Zero timestamp, zero cookie, random filler: nothing private in them.
REAL_INITIALS = [
    "b401020000cd85b7230000000000000000000000000000000000000000000000000000000000005430ef649cde1028d201",
    "b401028000cd85b7230000000000000000000000000000000000000000000000000000000000006aae1854241aed6a7f0b7c3501",
    "b401020001cd85b723000000000000000000000000000000000000000000000000000000000000e395ac256e7ebbd301",
]


class FakeTransport:
    def __init__(self): self.sent = []
    def sendto(self, data, addr): self.sent.append(data)


def test_real_initial_packets_parse():
    hs = Handshake()
    for count, text in enumerate(REAL_INITIALS):
        p = hs.parse(bytes.fromhex(text))
        assert p is not None, "real InitialPacket must parse"
        assert p["stage"] == "initial" and p["sent_count"] == count, p
        assert (p["session_id"], p["client_id"]) == (0, 5), p        # client logged CachedClientID 5
        assert (p["remote_min_version"], p["remote_cur_version"]) == (3, 4), p
        assert p["remote_network_version"] == 1198459802, p
        assert p["remote_network_features"] == 0 and p["timestamp"] == 0.0, p
        assert p["cookie"] == bytes(20) and not p["restart"], p
    print("OK   real InitialPackets parse (ids, versions, checksum, resend count)")


def test_built_packets_match_real_shape():
    hs = Handshake()
    real = bytes.fromhex(REAL_INITIALS[0])
    for _ in range(50):
        built = hs._build(0, 0.0, bytes(20), peer=hs.parse(real))
        assert built[:39] == real[:39], "first 312 bits must be identical to the real packet"
        assert 48 <= len(built) <= 56 and built[-1] == 0x01, (len(built), built[-1])
    print("OK   built InitialPacket is bit-identical to the real one up to the filler")


def test_full_exchange_through_server():
    proto = DSProtocol(log_level="off")
    proto.transport = FakeTransport()
    addr = ("127.0.0.1", 56635)
    client = Handshake()

    proto.datagram_received(bytes.fromhex(REAL_INITIALS[0]), addr)
    assert len(proto.transport.sent) == 1, "server must answer a real InitialPacket"
    ch = client.parse(proto.transport.sent[0])
    assert ch["stage"] == "challenge" and ch["timestamp"] > 0, ch
    assert (ch["session_id"], ch["client_id"]) == (0, 5), "must echo the client's ids"
    assert ch["remote_network_version"] == 1198459802 and ch["cookie"] != bytes(20)
    _strip_terminator(proto.transport.sent[0], len(proto.transport.sent[0]) * 8)

    client.session_id, client.client_id = 0, 5
    proto.datagram_received(client.build_response(ch), addr)
    assert len(proto.transport.sent) == 2 and addr in proto.hs_done, "response must be accepted"
    ack = client.parse(proto.transport.sent[1])
    assert ack["stage"] == "ack" and ack["timestamp"] < 0 and ack["cookie"] == ch["cookie"], ack
    assert ack["orig_cookie"] is None and (ack["session_id"], ack["client_id"]) == (0, 5)

    server_seq, client_seq = Handshake.initial_sequences(ch["cookie"])
    assert proto.codec.out_seq == (server_seq - 1) & 0x3FFF
    assert proto.codec.in_seq == (client_seq - 1) & 0x3FFF
    assert (proto.codec.framing.session_id, proto.codec.framing.client_id) == (0, 5)
    print("OK   Initial -> Challenge -> Response -> Ack; ids and sequences carried over")


def test_bad_cookie_rejected():
    proto = DSProtocol(log_level="off")
    proto.transport = FakeTransport()
    addr = ("127.0.0.1", 56635)
    client = Handshake()
    proto.datagram_received(bytes.fromhex(REAL_INITIALS[0]), addr)
    ch = client.parse(proto.transport.sent[0])
    ch["cookie"] = bytes(reversed(ch["cookie"]))
    proto.datagram_received(client.build_response(ch), addr)
    assert len(proto.transport.sent) == 1 and addr not in proto.hs_done
    print("OK   wrong cookie is ignored")


# The game's first two packets after the handshake (client id 6 in that run):
# it opens its own "AltaNetwork" channel, then opens-and-closes the control channel.
REAL_PACKETS = [
    "18009c8e2e37000000c0ff4d03bc8c01000020888d2ecca98ceeee4d6e0d0000000000000c",
    "18009c8e2f37000000c0751d04c0cbff0500c0",
]


def test_real_packets_and_bunches_decode():
    from ds.unreal.packet import PacketCodec
    from ds.unreal.bitio import BitReader, BitWriter
    from ds.unreal import bunch
    codec = PacketCodec()
    codec.framing.client_id = 6
    first = codec.unwrap_packet(bytes.fromhex(REAL_PACKETS[0]), update_state=False)
    second = codec.unwrap_packet(bytes.fromhex(REAL_PACKETS[1]), update_state=False)
    assert (first.seq, first.acked_seq) == (14126, 9127), (first.seq, first.acked_seq)
    assert second.seq == 14127
    # each payload is exactly one bunch with no data: every bit must be consumed
    for pkt, channel in ((first, 3), (second, 0)):
        r = BitReader(pkt.payload, pkt.payload_bits)
        got = bunch.decode_bunches(r)
        assert got == [(channel, b"", 0)], got
        assert r.bits_left == 0, f"{r.bits_left} bits left over on channel {channel}"
    # SerializeInt early stop: Max 15 takes 3 bits for 7, 4 bits otherwise
    for value, bits in ((0, 4), (6, 4), (7, 3), (14, 4)):
        w = BitWriter(); w.write_int_wrapped(value, 15)
        assert w.num_bits == bits and BitReader(w.to_bytes(), bits).read_int_wrapped(15) == value
    print("OK   real post-handshake packets decode to the last bit")


# The game's hello with encryption switched off (client id 0, first sequence 12050):
# no AESGCM marker byte, so the packet is one byte shorter.
REAL_PLAIN_HELLO = "00c069122f000000c0ff4d004cfc5f000c0004682ebc1d0100000000000c"


def test_real_plain_hello_is_read_and_answered():
    from ds.unreal import control
    proto = DSProtocol(log_level="off")
    proto.transport = FakeTransport()
    addr = ("127.0.0.1", 61545)
    proto.hs_done.add(addr)
    proto.sessions[addr] = control.Session(addr=addr, state=control.LoginState.AWAIT_HELLO)
    proto.codec.framing.session_id, proto.codec.framing.client_id = 0, 0
    proto.codec.in_seq, proto.codec.out_seq = 12049, 6768
    proto.ctrl_out_reliable = 6769 & 0x3FF
    proto.datagram_received(bytes.fromhex(REAL_PLAIN_HELLO), addr)
    assert proto.codec.framing.aesgcm_loaded is False, "marker byte must be detected as absent"
    assert proto.sessions[addr].state == control.LoginState.AWAIT_LOGIN, proto.sessions[addr].state
    assert len(proto.transport.sent) == 1, "exactly one reply (Challenge), no EncryptionAck"
    reply = proto.codec.__class__()
    reply.framing.client_id, reply.framing.aesgcm_loaded = 0, False
    pkt = reply.unwrap_packet(proto.transport.sent[0], update_state=False)
    assert (pkt.seq, pkt.acked_seq) == (6769, 12050), (pkt.seq, pkt.acked_seq)
    print("OK   real plain-text hello is read and answered with a Challenge")


for test in (test_real_plain_hello_is_read_and_answered, test_real_packets_and_bunches_decode, test_real_initial_packets_parse, test_built_packets_match_real_shape,
             test_full_exchange_through_server, test_bad_cookie_rejected):
    test()
print("handshake capture tests passed")
