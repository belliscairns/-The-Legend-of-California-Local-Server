"""Compile proto/*.proto into the altaproto/ package.

Uses the protoc bundled in grpcio-tools, so no system protoc is needed.
Run:  python scripts/build_protos.py
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROTO_DIR = ROOT / "proto"
OUT_DIR = ROOT / "altaproto"


def main() -> int:
    protos = sorted(p.name for p in PROTO_DIR.glob("*.proto"))
    if not protos:
        print(f"no .proto files in {PROTO_DIR}", file=sys.stderr)
        return 1
    OUT_DIR.mkdir(exist_ok=True)
    cmd = [
        sys.executable, "-m", "grpc_tools.protoc",
        f"-I{PROTO_DIR}",
        f"--python_out={OUT_DIR}",
        *protos,
    ]
    print("compiling", len(protos), "protos ->", OUT_DIR)
    r = subprocess.run(cmd)
    if r.returncode == 0:
        generated = sorted(p.name for p in OUT_DIR.glob("*_pb2.py"))
        print("generated", len(generated), "modules:", ", ".join(generated))
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
