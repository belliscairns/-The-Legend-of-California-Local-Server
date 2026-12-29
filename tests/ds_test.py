import asyncio, socket, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.listener import CaptureProtocol, HOST, PORT

async def main():
    loop = asyncio.get_running_loop()
    tr, proto = await loop.create_datagram_endpoint(lambda: CaptureProtocol(False), local_addr=(HOST, PORT))
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.sendto(bytes.fromhex("deadbeef0102030405"), (HOST, PORT))
    await asyncio.sleep(0.2)
    tr.close()
    assert proto.n == 1, proto.n
    print("DS LISTENER OK (received %d packet)" % proto.n)

asyncio.run(main())
