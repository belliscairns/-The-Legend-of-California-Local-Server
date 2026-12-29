"""Cross-check: recovered wire structs vs the spec docs vs our python codecs.

Offline and read-only. It reads the project-status/ docs, proto/*.proto and the
generated *_pb2 descriptors, and drives ds/unreal codecs with bytes built
independently from the spec. It contacts nothing.

Checks (each reports MATCH, MISMATCH or PENDING-DECOMP):
  G1 ClientAuthRequest  doc (PROTOCOL_GATEWAY) == .proto == pb2 descriptor
  G2 AuthAck            doc field list == .proto == pb2 descriptor
  G3 LoginReady         doc == .proto == pb2 {u64 request_serial, bytes encryption_token, string server_id}
  N1 Hello              CONTROL_SPEC reader order u8,u32,FString,u16 == control.parse_control_message
  N2 EncryptionAck      id 21 in CONTROL_SPEC == control.NMT_EncryptionAck; id byte only, no payload
  N3 AESGCM marker      PACKET_FRAMING 0x00 marker == packet.encode/unwrap; non-zero marker rejected
  P* PENDING-DECOMP     semantics static evidence cannot settle (decompiled C refines them)

Usage (from alta-local-server/):
    .venv/Scripts/python.exe -m capture.crosscheck_structs          # human report, exit 1 on MISMATCH
    .venv/Scripts/python.exe -m capture.crosscheck_structs --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent           # alta-local-server/
REPO = ROOT.parent                                      # repo root (has project-status/)
DOCS = REPO / "project-status"
sys.path.insert(0, str(ROOT))

MATCH, MISMATCH, PENDING = "MATCH", "MISMATCH", "PENDING-DECOMP"


@dataclass
class Check:
    id: str
    name: str
    status: str
    detail: str


# --------------------------------------------------------------------------- helpers
def _read(rel: str) -> str:
    p = DOCS / rel
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def _proto_text() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "proto").glob("*.proto")))


def proto_message_fields(text: str, message: str) -> list[tuple[str, int, str]]:
    """[(name, number, type)] of a message from .proto text (top-level fields only)."""
    m = re.search(r"message\s+%s\s*\{(.*?)\n\}" % re.escape(message), text, re.S)
    if not m:
        return []
    out = []
    for ftype, fname, num in re.findall(
            r"^\s*(?:optional\s+|repeated\s+)?([\w.<>, ]+?)\s+(\w+)\s*=\s*(\d+)\s*;", m.group(1), re.M):
        out.append((fname, int(num), ftype.strip()))
    return out


_PB_TYPES = {1: "double", 2: "float", 3: "int64", 4: "uint64", 5: "int32", 8: "bool", 9: "string",
             12: "bytes", 13: "uint32", 14: "enum", 11: "message"}


def pb2_fields(descriptor) -> list[tuple[str, int, str]]:
    out = []
    for f in descriptor.fields:
        t = _PB_TYPES.get(f.type, str(f.type))
        if t == "message":
            t = f.message_type.name
        elif t == "enum":
            t = f.enum_type.name
        out.append((f.name, f.number, t))
    return out


def _norm_type(t: str) -> str:
    return t.split(".")[-1]


def _compare(a, b, with_types=True) -> list[str]:
    da = {n: (num, _norm_type(t)) for n, num, t in a}
    db = {n: (num, _norm_type(t)) for n, num, t in b}
    diffs = []
    for n in sorted(set(da) | set(db)):
        if n not in da or n not in db:
            diffs.append(f"{n}: only in {'A' if n in da else 'B'}")
        elif da[n][0] != db[n][0] or (with_types and da[n][1] != db[n][1]):
            diffs.append(f"{n}: {da[n]} vs {db[n]}")
    return diffs


def doc_brace_struct(doc: str, message: str) -> list[tuple[str, int, str]]:
    """Parse `Message { type name = N; ... }` as written in the spec docs."""
    m = re.search(r"`%s\s*\{([^}]*)\}`" % re.escape(message), doc)
    if not m:
        return []
    return [(n, int(num), t) for t, n, num in re.findall(r"([\w.]+)\s+(\w+)\s*=\s*(\d+)", m.group(1))]


def doc_numbered_list(doc: str, message: str) -> list[tuple[str, int]]:
    """Parse `Message { name 1, name 2 (Type), ... }` (AuthAck style)."""
    m = re.search(r"`%s\s*\{(.*?)\}`" % re.escape(message), doc, re.S)
    if not m:
        return []
    return [(n, int(num)) for n, num in re.findall(r"(\w+)\s+(\d+)", m.group(1))]


def _pb2():
    import altaproto  # noqa: F401  (puts generated modules on sys.path)
    import auth_pb2
    import pubsub_pb2
    return auth_pb2, pubsub_pb2


# --------------------------------------------------------------------------- gateway structs
def check_gateway() -> list[Check]:
    doc = _read("06-gateway-login/PROTOCOL_GATEWAY.md")
    proto = _proto_text()
    auth_pb2, pubsub_pb2 = _pb2()
    out: list[Check] = []

    # G1 ClientAuthRequest
    d = doc_brace_struct(doc, "ClientAuthRequest")
    p = proto_message_fields(proto, "ClientAuthRequest")
    g = pb2_fields(auth_pb2.ClientAuthRequest.DESCRIPTOR)
    diffs = _compare(d, p) + _compare(p, g)
    out.append(Check("G1", "ClientAuthRequest{id 1, token 2, namespace 3, launch_id 4}",
                     MATCH if d and not diffs else MISMATCH,
                     "doc==proto==pb2" if d and not diffs else f"doc={len(d)} fields; {diffs}"))

    # G2 AuthAck (doc lists name+number only)
    dn = doc_numbered_list(doc, "AuthAck")
    p = proto_message_fields(proto, "AuthAck")
    g = pb2_fields(auth_pb2.AuthAck.DESCRIPTOR)
    num_diffs = [f"{n}: doc {num} vs proto {dict((a, b) for a, b, _ in p).get(n)}"
                 for n, num in dn if dict((a, b) for a, b, _ in p).get(n) != num]
    if len(dn) != len(p):
        num_diffs.append(f"field count doc {len(dn)} vs proto {len(p)}")
    diffs = num_diffs + _compare(p, g)
    out.append(Check("G2", f"AuthAck ({len(p)} fields, eos_deployment_id = 7)",
                     MATCH if dn and not diffs else MISMATCH,
                     "doc==proto==pb2" if dn and not diffs else str(diffs)))

    # G3 LoginReady
    d = doc_brace_struct(doc, "LoginReady")
    p = proto_message_fields(proto, "LoginReady")
    g = pb2_fields(pubsub_pb2.LoginReady.DESCRIPTOR)
    want = [("request_serial", 1, "uint64"), ("encryption_token", 2, "bytes"), ("server_id", 3, "string")]
    diffs = _compare(d, p) + _compare(p, g) + _compare(want, g)
    token_32 = "32 bytes" in doc or "32B" in doc
    out.append(Check("G3", "LoginReady{u64 request_serial 1, bytes encryption_token 2, string server_id 3}",
                     MATCH if d and not diffs else MISMATCH,
                     ("doc==proto==pb2; encryption_token length 32B is a runtime value (doc: "
                      f"{'SEEN in logs' if token_32 else 'not stated'}), not a schema constraint")
                     if d and not diffs else str(diffs)))
    return out


# --------------------------------------------------------------------------- UE control/packet
def _fstring(w, s: str) -> None:
    """Independent FString writer straight from CONTROL_SPEC §1.4 (not control.write_fstring)."""
    if not s:
        w.write_int32(0)
        return
    data = s.encode("ascii") + b"\x00"
    w.write_int32(len(data))
    w.write_bytes(data)


def check_control() -> list[Check]:
    from ds.unreal import control
    from ds.unreal.bitio import BitReader, BitWriter
    spec = _read("04-network-protocol/CONTROL_SPEC.md")
    out: list[Check] = []

    # N1 Hello: reader order in the doc, then a spec-built Hello through the codec
    order_ok = bool(re.search(r"reads\s+`u8,\s*u32,\s*FString,\s*u16`", spec))
    w = BitWriter()
    w.write_bits(0, 8)                       # NMT_Hello per CONTROL_SPEC id table
    w.write_bits(1, 8)                       # u8 IsLittleEndian
    w.write_uint32(1198459802)               # u32 NetworkVersion = checksum
    _fstring(w, "TOKENVALUE0123456789")      # FString EncryptionToken (synthetic)
    w.write_bits(1, 16)                      # u16 NetworkFeatures
    r = BitReader(w.to_bytes(), w.num_bits)
    mtype, h = control.parse_control_message(r)
    probs = []
    if not order_ok:
        probs.append("CONTROL_SPEC no longer states reader order u8,u32,FString,u16")
    if control.NMT_Hello != 0 or mtype != 0:
        probs.append(f"NMT_Hello={control.NMT_Hello}")
    if (h.is_little_endian, h.network_version, h.encryption_token, h.network_features) != (
            1, 1198459802, "TOKENVALUE0123456789", 1):
        probs.append("field values differ after decode")
    if r.bits_left:
        probs.append(f"{r.bits_left} bits left unread")
    if control.NETWORK_CHECKSUM != 1198459802:
        probs.append(f"NETWORK_CHECKSUM={control.NETWORK_CHECKSUM}")
    if "TOKENVALUE" in repr(h):
        probs.append("encryption_token leaks via repr")
    if not control.hello_compatible(h):
        probs.append("hello_compatible() rejects a spec-valid Hello")
    out.append(Check("N1", "Hello{u8 IsLE, u32 NetworkVersion(=1198459802), FString EncryptionToken, u16 features}",
                     MISMATCH if probs else MATCH, "; ".join(probs) or "spec order == codec; token not in repr"))

    # N2 EncryptionAck
    row = re.search(r"\|\s*EncryptionAck\s*\|\s*\**(\d+)\**\s*\|", spec)
    probs = []
    if not row or int(row.group(1)) != 21:
        probs.append(f"CONTROL_SPEC id = {row.group(1) if row else 'missing'}")
    if control.NMT_EncryptionAck != 21:
        probs.append(f"control.NMT_EncryptionAck={control.NMT_EncryptionAck}")
    if "reads no payload" not in spec:
        probs.append("CONTROL_SPEC no longer says the client reads no payload")
    build = getattr(control, "build_encryption_ack", None)
    if build is None or build() != bytes([21]):
        probs.append("build_encryption_ack() != b'\\x15'")
    r = BitReader(bytes([21]), 8)
    mtype, body = control.parse_control_message(r)
    if mtype != 21 or body is not None or r.bits_left:
        probs.append("parse of id-only EncryptionAck consumed a payload")
    out.append(Check("N2", "EncryptionAck = NMT 21, id byte only (client case 21 reads no payload)",
                     MISMATCH if probs else MATCH, "; ".join(probs) or "spec == codec"))
    return out


def check_aesgcm() -> list[Check]:
    from ds.unreal.bitio import BitReader
    from ds.unreal.packet import AESGCM_PLAIN_MARKER, PacketCodec, PacketError, PacketFraming
    spec = _read("04-network-protocol/PACKET_FRAMING.md")
    probs = []
    if "0x00" not in spec or "AESGCM" not in spec:
        probs.append("PACKET_FRAMING no longer documents the 0x00 AESGCM marker")
    if AESGCM_PLAIN_MARKER != 0:
        probs.append(f"AESGCM_PLAIN_MARKER={AESGCM_PLAIN_MARKER}")
    codec = PacketCodec(PacketFraming(session_id=0, client_id=0))
    data = codec.encode(seq=1, acked_seq=0, history=[0], jitter_ms=1023, has_server_frame_time=False)
    if data != bytes.fromhex("000000000100000000c0ff0d"):
        probs.append(f"worked example differs: {data.hex()}")
    r = BitReader(data)
    r.read_bits(6)                             # SessionID 2 + ClientID 3 + bHandshake 1
    if r.read_bits(8) != 0:
        probs.append("marker byte after the 6-bit prefix is not 0x00")
    try:
        codec.unwrap_packet(data, update_state=False)
    except Exception as ex:  # noqa: BLE001
        probs.append(f"plaintext packet rejected: {ex}")
    enc = bytearray(data)
    enc[0] |= 0x40                             # set marker bit 0 (bit 6 of byte 0)
    try:
        codec.unwrap_packet(bytes(enc), update_state=False)
        probs.append("non-zero marker accepted as plaintext")
    except PacketError:
        pass
    return [Check("N3", "AESGCM framing: marker byte 0x00 = plaintext, non-zero = encrypted (rejected)",
                  MISMATCH if probs else MATCH, "; ".join(probs) or "spec == codec (worked example bit-exact)")]


def pending_decomp() -> list[Check]:
    """Points the static docs tag INFERRED; the lead's decompiled C settles them."""
    items = [
        ("P1", "AuthAck.eos_deployment_id compared to the client's configured EOSDeploymentId "
               "(AuthAckDeployCheck RVA 0x53891D0, FATAL on mismatch): which other AuthAck fields are required"),
        ("P2", "ClientAuthRequest.id/.token semantics (PUID / EOS Connect ID token) at ClientAuthSender RVA 0x538D120"),
        ("P3", "LoginReady.encryption_token: client use of the 32 bytes (travel ?EncryptionToken= vs AESGCM key)"),
        ("P4", "Hello u16 NetworkFeatures = 1 means Iris (NetDriver+0x891) at HelloEncTokenWriter RVA 0x4B5E254"),
        ("P5", "Encrypted marker path: AESGCMComponent RVA 0x9F46300 IV/tag sizes (not needed while plaintext)"),
    ]
    return [Check(i, n, PENDING, "needs decompiled C (lead fold-in)") for i, n in items]


def run_all() -> list[Check]:
    checks: list[Check] = []
    for fn in (check_gateway, check_control, check_aesgcm):
        try:
            checks += fn()
        except Exception as ex:  # noqa: BLE001  (a broken module is itself a mismatch)
            checks.append(Check(fn.__name__, fn.__name__, MISMATCH, f"check crashed: {ex!r}"))
    return checks + pending_decomp()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="cross-check wire structs vs specs vs codecs")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    checks = run_all()
    if a.json:
        print(json.dumps([asdict(c) for c in checks], indent=2))
    else:
        for c in checks:
            print(f"[{c.status:14}] {c.id:3} {c.name}\n{'':19}{c.detail}")
    return 1 if any(c.status == MISMATCH for c in checks) else 0


if __name__ == "__main__":
    raise SystemExit(main())
