"""List every bunch and every decoded call in a recorded run -- no game.

Walks a saved capture (or a pair of them, or a run's wire log) through the
recovered netcode layers and prints, per datagram: the packet header, each
bunch (channel, flags, name, bits) and -- for an Actor channel -- the decoded
call (RPC) name. Long identifiers are never printed raw: names, session text,
net ids and tokens come through as lengths only (the decoders already reduce
them), and a final guard hides any stray JWT or 32+ hex-digit blob.

Sources, in the order a bare argument is resolved:
  1. a path to a `*.capture` file           -> decode just that file
     (direction from the .rx/.tx suffix, or --dir cs|sc to force it)
  2. a run name, e.g. respond-20261221-004041 -> captures/<name>.rx.capture then
     .tx.capture (whichever exist)
  3. a path to a logs/<run> directory         -> its wire-*.jsonl, summarised
     from the stored decode (hex there may be capped, so no re-decode)

The capture record format (little-endian) is
    [8B ts_ns][2B src_port][4B length][length B payload] ... repeated

Loopback only; opens no socket, contacts no host, writes no files.

Usage:
  python tools/decode_run.py respond-20261221-004041
  python tools/decode_run.py captures/respond-20261221-004041.rx.capture
  python tools/decode_run.py captures/foo.tx.capture --dir sc
  python tools/decode_run.py logs/respond-20261221-004041
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from capture.decode import read_capture
from ds.unreal.bitio import BitReader
from ds.unreal.handshake import Handshake
from ds.unreal.packet import PacketCodec, PacketError, PacketFraming
from ds.unreal import bunch as bunch_mod
from ds.unreal import actor as actor_mod
from ds.wirelog import NMT_NAMES, _decode_control

CAPTURES = ROOT / "captures"
LOGS = ROOT / "logs"

_LONGID = re.compile(r"eyJ[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]*"
                     r"|\b[0-9a-fA-F]{32,}\b")


def hide_ids(text: str) -> str:
    return _LONGID.sub(lambda m: f"<id len={len(m.group(0))}>", text)


class Tally:
    def __init__(self) -> None:
        self.packets = 0
        self.handshakes = 0
        self.encrypted = 0
        self.bunches = 0
        self.by_channel: dict[int, int] = {}
        self.calls: dict[str, int] = {}
        self.nmts: dict[str, int] = {}

    def report(self) -> list[str]:
        out = [f"packets={self.packets} handshakes={self.handshakes} "
               f"encrypted={self.encrypted} bunches={self.bunches}"]
        if self.by_channel:
            out.append("  bunches by channel: "
                       + ", ".join(f"ch{c}={n}" for c, n in sorted(self.by_channel.items())))
        if self.nmts:
            out.append("  control messages: "
                       + ", ".join(f"{k}x{v}" for k, v in sorted(self.nmts.items())))
        if self.calls:
            out.append("  decoded calls: "
                       + ", ".join(f"{k}x{v}" for k, v in sorted(self.calls.items())))
        return out


def _detect_aesgcm(records: list[tuple[int, int, bytes]], s2c: bool) -> bool:
    """Return the aesgcm_loaded value under which the first connection packet
    unwraps cleanly. Plain runs leave the marker byte out (-> False)."""
    for _ts, _port, payload in records:
        if not payload or Handshake().parse(payload) is not None:
            continue
        r = BitReader(payload)
        sid, cid = r.read_bits(2), r.read_bits(3)
        for loaded in (False, True):
            f = PacketFraming(session_id=sid, client_id=cid, aesgcm_loaded=loaded)
            try:
                pkt = PacketCodec(f, is_server=not s2c).unwrap_packet(payload, update_state=False)
            except PacketError:
                continue
            if not pkt.is_handshake:
                return loaded
        return True
    return True


def _decode_packet(payload: bytes, s2c: bool, aes: bool, tally: Tally) -> list[str]:
    """Return the decoded lines for one datagram; update tally."""
    parsed = Handshake().parse(payload)
    if parsed is not None:
        tally.handshakes += 1
        return [f"handshake {parsed['stage']} session={parsed['session_id']} "
                f"client={parsed['client_id']}"]
    r = BitReader(payload)
    sid, cid = r.read_bits(2), r.read_bits(3)
    f = PacketFraming(session_id=sid, client_id=cid, aesgcm_loaded=aes)
    try:
        pkt = PacketCodec(f, is_server=not s2c).unwrap_packet(payload, update_state=False)
    except PacketError as ex:
        return [f"packet rejected ({ex})"]
    if pkt.is_handshake:
        tally.handshakes += 1
        return ["handshake (unparsed)"]
    tally.packets += 1
    lines = [f"packet seq={pkt.seq} ack={pkt.acked_seq} payload_bits={pkt.payload_bits}"]
    try:
        bunches = bunch_mod.decode_bunches_ex(BitReader(pkt.payload, pkt.payload_bits))
    except Exception as ex:  # noqa: BLE001
        return lines + [f"  bunch decode stopped ({type(ex).__name__}: {ex})"]
    for b in bunches:
        tally.bunches += 1
        tally.by_channel[b["channel"]] = tally.by_channel.get(b["channel"], 0) + 1
        flags = " ".join(k for k in ("open", "close", "reliable", "partial", "exports") if b[k])
        name = f" {b['name']}" if b["name"] else ""
        chs = f" chseq={b['ch_sequence']}" if b["ch_sequence"] is not None else ""
        lines.append(f"  bunch ch{b['channel']}{name} [{flags}]{chs} bits={b['bits']}")
        lines += ["    " + ln for ln in _decode_bunch_body(b, s2c, tally)]
    return lines


def _decode_bunch_body(b: dict, s2c: bool, tally: Tally) -> list[str]:
    ch, payload, bits = b["channel"], b["payload"], b["bits"]
    if bits == 0:
        return []
    if ch == bunch_mod.CONTROL_CHANNEL_INDEX:
        info, _secret = _decode_control(payload, bits)
        nmt = info.get("nmt_name", "?")
        tally.nmts[nmt] = tally.nmts.get(nmt, 0) + 1
        safe = {k: v for k, v in info.items() if k not in ("nmt", "nmt_name")}
        return [f"control {nmt} {safe}" if safe else f"control {nmt}"]
    if s2c:
        # Server->client bunch: a spawn or a server call; not a client RPC.
        return ["server->client actor bunch (spawn / server call; "
                "not decoded as a client RPC)"]
    call = actor_mod.read_client_call(payload, bits)
    if call is None:
        return [f"call: not understood ({bits} bits)"]
    tally.calls[call.name] = tally.calls.get(call.name, 0) + 1
    extra = ""
    if call.name == "ServerBegunPlay":
        try:
            bp = actor_mod.read_begun_play(call)
            dh = f"{bp.dictionary_hash:08x}" if bp.dictionary_hash is not None else "none"
            extra = (f" [user {len(bp.user_name)}ch, character {len(bp.character_name)}ch, "
                     f"session {len(bp.session_json)}ch, dict_hash {dh}, observer={bp.observer}]")
        except (EOFError, ValueError):
            extra = " [did not fully decode]"
    return [f"call {call.name} (rep_index={call.rep_index}, {call.param_bits} param bits){extra}"]


def decode_capture(path: Path, s2c: bool, tally: Tally, out) -> int:
    records = list(read_capture(path))
    aes = _detect_aesgcm(records, s2c)
    arrow = "S->C" if s2c else "C->S"
    print(f"== {path.name}  ({arrow}, {len(records)} records, "
          f"aesgcm_marker={'present' if aes else 'absent'}) ==", file=out)
    for i, (_ts, port, payload) in enumerate(records):
        lines = _decode_packet(payload, s2c, aes, tally)
        if lines and lines[0].startswith("packet") and len(lines) == 1:
            continue  # header-only keep-alive: skip the noise, it is counted
        print(f"[{i}] {len(payload)}B port={port}", file=out)
        for ln in lines:
            print("   " + hide_ids(ln), file=out)
    return len(records)


def decode_logdir(path: Path, out) -> int:
    jsonls = sorted(path.glob("wire-*.jsonl"))
    if not jsonls:
        print(f"no wire-*.jsonl in {path}", file=out)
        return 0
    n = 0
    for wl in jsonls:
        print(f"== {wl.name} (summarised from stored decode; hex may be capped) ==", file=out)
        for line in wl.read_text(encoding="utf-8").splitlines():
            try:
                o = json.loads(line)
            except json.JSONDecodeError:
                continue
            n += 1
            dec = o.get("decoded", {})
            kind = dec.get("kind")
            head = f"[{o.get('dir')}] {o.get('length')}B {kind}"
            if kind == "handshake":
                head += f" stage={dec.get('stage')}"
            elif kind == "packet":
                bs = dec.get("bunches", [])
                head += f" seq={dec.get('seq')} bunches={len(bs)}"
                nmt = dec.get("nmt")
                if nmt is not None:
                    head += f" nmt={nmt}"
            print("   " + hide_ids(head), file=out)
    return n


def run(target: str, *, dir_override: str | None = None, out=sys.stdout) -> int:
    tally = Tally()
    p = Path(target)

    def s2c_of(path: Path) -> bool:
        if dir_override:
            return dir_override == "sc"
        return path.name.endswith(".tx.capture")

    if p.is_file() and p.suffix == ".capture":
        decode_capture(p, s2c_of(p), tally, out)
    elif p.is_dir():
        n = decode_logdir(p, out)
        print(file=out)
        print(f"{n} line(s) summarised.", file=out)
        return 0
    else:
        rx = CAPTURES / f"{target}.rx.capture"
        tx = CAPTURES / f"{target}.tx.capture"
        found = False
        if rx.exists():
            decode_capture(rx, False, tally, out)
            found = True
        if tx.exists():
            decode_capture(tx, True, tally, out)
            found = True
        if not found:
            ld = LOGS / target
            if ld.is_dir():
                return run(str(ld), out=out)
            print(f"cannot resolve run/target: {target!r} (looked for a .capture file, "
                  f"captures/{target}.rx|tx.capture, and logs/{target}/)", file=out)
            return 1

    print(file=out)
    for ln in tally.report():
        print(ln, file=out)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="list bunches and calls in a recorded run (no game)")
    ap.add_argument("target", help="a .capture file, a run name, or a logs/<run> directory")
    ap.add_argument("--dir", choices=("cs", "sc"), default=None,
                    help="force direction for a single capture (cs=client->server, sc=server->client)")
    args = ap.parse_args()
    return run(args.target, dir_override=args.dir)


if __name__ == "__main__":
    raise SystemExit(main())
