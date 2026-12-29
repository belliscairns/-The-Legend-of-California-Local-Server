"""Read a run's private capture of game messages (client_calls.private.jsonl) and
print what the game sent: each kind of message, how often, its sizes, and any
text found inside it.

Text is shown as lengths unless --show-text is given (it can hold your
character's name or chat). The report goes to the screen only; it writes nothing
except with --from-wire.

  --from-wire   build the capture for an older run from its wire log first
                (wire-*.jsonl in the run folder), using the same code the server
                uses live. Writes client_calls.private.jsonl into that run folder.

Usage (from alta-local-server):
  .venv\\Scripts\\python.exe tools\\calls_report.py respond-20261221-112922
  .venv\\Scripts\\python.exe tools\\calls_report.py respond-20261221-112922 --from-wire
  .venv\\Scripts\\python.exe tools\\calls_report.py <run> --kind "channel 3 stream" --show-hex
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ds.client_capture import FILE_NAME, SUMMARY_NAME, ClientCapture
from ds.unreal.bitio import BitReader
from ds.unreal.packet import PacketCodec, PacketError, PacketFraming
from ds.unreal import bunch as bunch_mod, actor as actor_mod

LOGS = ROOT / "logs"
# Channels the server opens for the game (server.py): 10 game state, 11 player controller.
ACTOR_CHANNELS = {10: "gamestate", 11: "pc"}
ALTA_NETWORK_CHANNEL = 3


def run_dir(name: str) -> Path:
    p = Path(name)
    return p if p.is_dir() else LOGS / name


def from_wire(folder: Path) -> int:
    wires = sorted(folder.glob("wire-*.jsonl"))
    if not wires:
        print(f"no wire log in {folder}")
        return 0
    out = folder / FILE_NAME
    if out.exists():
        out.unlink()
    cap = ClientCapture(folder)
    now = [0.0]
    cap.clock = lambda: now[0]                       # message times from the wire log
    asm = bunch_mod.PartialAssembler()
    n = 0
    for wl in wires:
        for line in open(wl, encoding="utf-8"):
            rec = json.loads(line)
            if rec.get("dir") != "rx":
                continue
            now[0] = rec.get("ts", 0) / 1000.0
            try:
                data = bytes.fromhex(rec["hex"])
            except (KeyError, ValueError):
                continue
            r = BitReader(data)
            sid, cid = r.read_bits(2), r.read_bits(3)
            pkt = None
            for aes in (False, True):
                try:
                    pkt = PacketCodec(PacketFraming(session_id=sid, client_id=cid, aesgcm_loaded=aes),
                                      is_server=True).unwrap_packet(data, update_state=False)
                    break
                except PacketError:
                    pkt = None
            if pkt is None or pkt.is_handshake:
                continue
            for piece in bunch_mod.decode_bunches_ex(BitReader(pkt.payload, pkt.payload_bits)):
                b = asm.add(piece)
                if b is None or not b["bits"]:
                    continue
                ch = b["channel"]
                n += 1
                if ch in ACTOR_CHANNELS:
                    call = actor_mod.read_client_call(b["payload"], b["bits"])
                    if call is None:
                        cap.undecoded(ch, ACTOR_CHANNELS[ch], b)
                    else:
                        cap.call(ch, ACTOR_CHANNELS[ch], call, bunch=b)
                elif ch == ALTA_NETWORK_CHANNEL and not b["open"] and not b["close"]:
                    cap.stream(ch, b)
                elif ch != bunch_mod.CONTROL_CHANNEL_INDEX:
                    cap.other(ch, b)
    cap.close()
    print(f"built {out.name} from {len(wires)} wire log(s): {n} messages")
    return n


def report(folder: Path, show_text: bool, kind: str | None, show_hex: bool) -> None:
    path = folder / FILE_NAME
    if not path.exists():
        print(f"no {FILE_NAME} in {folder} (try --from-wire)")
        return
    recs = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    counts = {}
    sp = folder / SUMMARY_NAME
    if sp.exists():
        counts = json.loads(sp.read_text(encoding="utf-8")).get("kinds", {})
    by = defaultdict(list)
    for r in recs:
        by[r["kind"]].append(r)
    print(f"{folder.name}: {len(recs)} saved records, {len(by)} kinds of message\n")
    print(f"{'kind':42s} {'total':>7s} {'distinct':>8s} {'saved':>6s}  bits (min-max)  first at")
    for k, rs in sorted(by.items(), key=lambda kv: kv[1][0]["t"]):
        c = counts.get(k, {})
        bits = [r["bits"] for r in rs]
        print(f"{k[:42]:42s} {c.get('total', '?'):>7} {c.get('distinct', '?'):>8} {len(rs):>6}  "
              f"{min(bits)}-{max(bits):<10} +{rs[0]['t']:.1f}s")
    for k, rs in sorted(by.items(), key=lambda kv: kv[1][0]["t"]):
        if kind and k != kind:
            continue
        texts = [(r["distinct_no"], t) for r in rs for t in r.get("texts", [])]
        if not texts and not (kind and show_hex):
            continue
        print(f"\n== {k}")
        seen = set()
        for no, t in texts:
            key = (t["bit"], t["text"])
            if key in seen:
                continue
            seen.add(key)
            shown = t["text"] if show_text else f"<{len(t['text'])} chars>"
            print(f"   #{no} text at bit {t['bit']}: {shown}")
            if len(seen) >= 40:
                print("   ...")
                break
        if kind and show_hex:
            for r in rs[:20]:
                print(f"   #{r['distinct_no']} +{r['t']:.2f}s {r['bits']} bits: {r['hex'][:160]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--from-wire", action="store_true")
    ap.add_argument("--show-text", action="store_true", help="print found text (may hold names)")
    ap.add_argument("--kind", help="only this kind in the detail part")
    ap.add_argument("--show-hex", action="store_true", help="with --kind: print saved payloads")
    a = ap.parse_args()
    folder = run_dir(a.run)
    if a.from_wire:
        from_wire(folder)
    report(folder, a.show_text, a.kind, a.show_hex)


if __name__ == "__main__":
    main()
