import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import altaproto  # noqa
import transport_pb2 as tp
import websockets
from gateway.server import GatewayServer

async def main():
    gw = GatewayServer()
    async with websockets.serve(gw.handle, "127.0.0.1", 5100):
        async with websockets.connect("ws://127.0.0.1:5100/ws-proto") as ws:
            # auth
            req = tp.ClientEnvelope(protocol_version=1, request_id=1)
            req.auth.client.id = "player-1"; req.auth.client.namespace = "alta"
            await ws.send(req.SerializeToString())
            env = tp.ServerEnvelope(); env.ParseFromString(await ws.recv())
            assert env.WhichOneof("payload") == "auth_ack" and env.request_id == 1
            print("  <- auth_ack  token=%r ns=%r" % (env.auth_ack.token, env.auth_ack.namespace))
            # server_query
            req = tp.ClientEnvelope(protocol_version=1, request_id=2); req.server_query.SetInParent()
            await ws.send(req.SerializeToString())
            env = tp.ServerEnvelope(); env.ParseFromString(await ws.recv())
            s = env.server_query.servers[0]
            print("  <- server_query  %r @ %s  hash=%d" % (s.server_name, s.server_address, s.version_hash))
            # cloudsave
            req = tp.ClientEnvelope(protocol_version=1, request_id=3); req.cloudsave_load.key = "p"
            await ws.send(req.SerializeToString())
            env = tp.ServerEnvelope(); env.ParseFromString(await ws.recv())
            print("  <- cloudsave_load  found=%s" % env.cloudsave_load.found)
    print("LIVE ROUND-TRIP OK")

asyncio.run(main())
