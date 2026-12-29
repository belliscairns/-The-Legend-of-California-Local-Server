import asyncio, socket, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import altaproto  # noqa
import transport_pb2 as tp
import websockets
from gateway.server import GatewayServer
from ds.server import DSProtocol
from ds.login import LoginAuthority
from ds.unreal.handshake import Handshake

async def test_ds_handshake():
    loop = asyncio.get_running_loop()
    tr, proto = await loop.create_datagram_endpoint(DSProtocol, local_addr=("127.0.0.1", 7777))
    # client sends a v4 InitialPacket (versioned handshake, zeroed cookie)
    client_hs = Handshake()
    initial = client_hs.build_initial(("127.0.0.1", 7777))
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("127.0.0.1", 0))
    s.setblocking(False)
    s.sendto(initial, ("127.0.0.1", 7777))
    await asyncio.sleep(0.2)
    data, _ = s.recvfrom(4096)   # should be the Challenge
    hs = Handshake(proto.handshake.framing)
    # the DS used its own secret; just confirm the reply parses as a challenge (has cookie)
    parsed = proto.handshake.parse(data)
    assert parsed and parsed["stage"] == "challenge", parsed
    print("DS handshake: InitialPacket -> Challenge OK")
    tr.close(); s.close()

async def test_m2_login_relay():
    gw = GatewayServer()
    async with websockets.serve(gw.handle, "127.0.0.1", 5100):
        auth = LoginAuthority()
        auth_task = asyncio.create_task(auth.run())
        await asyncio.sleep(0.3)   # let it connect+subscribe
        async with websockets.connect("ws://127.0.0.1:5100/ws-proto") as cli:
            # client subscribes to its response channel
            env = tp.ClientEnvelope(protocol_version=1, request_id=1)
            env.pubsub_subscribe.channel = "login-resp:player-1"
            await cli.send(env.SerializeToString()); await cli.recv()
            # client publishes a login_request on the server's login channel
            env = tp.ClientEnvelope(protocol_version=1, request_id=2)
            pub = env.pubsub_publish; pub.channel = "login:local-0001"
            lr = pub.login_request; lr.user_id = "player-1"; lr.request_serial = 42
            lr.response_channel = "login-resp:player-1"
            await cli.send(env.SerializeToString()); await cli.recv()  # publish ack
            # expect a LoginReady relayed back
            got = None
            for _ in range(5):
                raw = await asyncio.wait_for(cli.recv(), 2)
                ev = tp.ServerEnvelope(); ev.ParseFromString(raw)
                if ev.WhichOneof("payload") == "pubsub_event" and ev.pubsub_event.WhichOneof("payload") == "login_ready":
                    got = ev.pubsub_event.login_ready; break
            assert got and got.request_serial == 42 and len(got.encryption_token) == 32, got
            print("M2 login relay: login_request -> LoginReady token(%dB) server=%s OK" % (len(got.encryption_token), got.server_id))
        auth_task.cancel()

async def main():
    await test_ds_handshake()
    await test_m2_login_relay()
    print("\nintegration OK")

asyncio.run(main())
