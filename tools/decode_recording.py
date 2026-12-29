"""Runs what the game sent in older recordings through the decode log, and prints the summary: what is in them, and every
kind and bit that is still not decoded. Without the server: so no "what the server did" and nothing on what was sent.

Usage (from the server's folder, or work/): decode_recording.py <file.rx.capture> [more] [--keep folder]
The lines go to a temporary folder that is deleted again, or to --keep. Reads only; no network."""
import collections, os, re, sys, tempfile
from pathlib import Path
sys.path.insert(0, os.getcwd())
from ds import decode_log as D
from ds.unreal import bunch
from ds.unreal.bitio import BitReader
from ds.unreal.handshake import Handshake
from ds.unreal.packet import PacketCodec, PacketError, PacketFraming
from ds.world.input_decode import InputTracker

ROLES = {10: "gamestate", 11: "pc"}              # the channels the server opens (server.FIRST_ACTOR_CHANNEL)


def records(path):
    data, p = Path(path).read_bytes(), 0
    while p + 14 <= len(data):
        size = int.from_bytes(data[p + 10:p + 14], "little")
        yield int.from_bytes(data[p:p + 8], "little") / 1e9, data[p + 14:p + 14 + size]
        p += 14 + size


def run(path, log, strange):
    """One recording into `log`."""
    clock, aes, parts, tracker = [0.0], None, bunch.PartialAssembler(), InputTracker()
    log.now = lambda: round(clock[0], 3)
    start = None
    for at, data in records(path):
        start = at if start is None else start
        clock[0] = at - start
        if Handshake().parse(data) is not None:
            if aes is not None:                  # another game connects
                aes, parts, tracker = None, bunch.PartialAssembler(), InputTracker()
                log.put("game")
            continue
        head = BitReader(data)
        framing = dict(session_id=head.read_bits(2), client_id=head.read_bits(3))
        packet = None
        for loaded in (False, True) if aes is None else (aes,):
            try:
                packet = PacketCodec(PacketFraming(aesgcm_loaded=loaded, **framing), is_server=True).unwrap_packet(data, update_state=False)
            except (PacketError, EOFError, ValueError) as ex:
                problem = f"packet not read: {type(ex).__name__}: {re.sub('[0-9]+', '#', str(ex))[:80]}"
                continue
            aes = loaded
            break
        if packet is None:
            strange[problem] += 1
            continue
        found = []
        try:
            bunch.decode_bunches_ex(BitReader(packet.payload, packet.payload_bits), found)
        except Exception as ex:  # noqa: BLE001
            strange[f"messages of a packet not read to the end: {type(ex).__name__}"] += 1
        for piece in found:
            b = parts.add(piece)
            if b is None:
                continue
            newest = None
            if b["channel"] == 3 and not b["open"] and not b["close"]:
                newest = (tracker.feed(b["payload"], b["bits"]) and tracker.newest)
            log.received += 1
            while len(log.queue) > 5000:
                D.time.sleep(0.01)
            log.put("received", log.received, b, ROLES.get(b["channel"]), newest, [], [], 0.0, "")


def main():
    args = sys.argv[1:]
    keep = args[args.index("--keep") + 1] if "--keep" in args else None
    files = [a for a in args if a.endswith(".capture")]
    strange, temp = collections.Counter(), tempfile.TemporaryDirectory()
    log = D.DecodeLog(keep or temp.name)
    for path in files:
        run(path, log, strange)
        log.put("game")
    log.close()
    print(f"{len(files)} recordings, {log.received} messages")
    lines = log.summary()
    print("\n".join(lines[1:lines.index("Messages to the game:")] + lines[lines.index("Keys pressed:"):lines.index("Scripts sent or changed:")]
                    + lines[lines.index("Not decoded by this log:"):lines.index("Arrival:")] + lines[-3:]))
    for kind, count in strange.most_common():
        print(f"  {count:>8}  {kind}")
    temp.cleanup()


if __name__ == "__main__":
    main()
