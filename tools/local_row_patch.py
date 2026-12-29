"""Make the Community tab's "Local" row join the local server (127.0.0.1:7777).

Patches AltaClient-Win64-Test.exe, the one client exe we change (until 21 December 2026 this was a
separate copy named AltaClient-LocalBrowser-Win64-Test.exe). Backups go outside the game folder. Run from alta-local-server with the venv python:

    python tools/local_row_patch.py --check     show the current state (changes nothing)
    python tools/local_row_patch.py --apply     back up the exe, then patch it
    python tools/local_row_patch.py --revert    put the original bytes back

How it works (read from the exe, see project-status/07-server-browser/LOCAL_ROW_CONNECT.md).
The game's travel function (0x14839f188 area) handles a travel target:
"###SHELL###", "###DEMO###", "###COMMANDLINE###", or a session id such as
"MockSession3" (what the Local row queues). A session id goes to the online
service, which in this build is a mock that never connects.

1. 0x14839f7b3: the jump "not ###COMMANDLINE### -> session join" becomes a NOP,
   so a session id takes the command-line route instead.
2. 0x14839f8c0: the command-line route read the address from "BrowseServer=" on
   the command line. It now copies the literal "127.0.0.1:7777" (already in the
   exe, at 0x14d7ba060, from the earlier Local-row patch) and carries on. The
   rest is the game's own code: split host:port, add ?EncryptionToken=..., travel.

Side effect: every row in the Community list now joins 127.0.0.1:7777 (the
other rows are the game's fake sample servers and never connected anyway).

--plain-config also writes the two "no encryption" settings into
Engine/Config/ConsoleVariables.ini in the install, so a normal start of
the game, without command-line options, talks plain text to this server.
Those settings apply to both clients in this install.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ds import game_dir                                          # ALTA_GAME_DIR, game_dir.json or beside the server

ROOT = Path(__file__).resolve().parents[2]
GAME = game_dir.game_dir()
EXE = GAME / game_dir.EXE
BACKUP_DIR = ROOT / "client-backup" / "localbrowser-before-local-row"
# The game reads [Startup] of this file at every start (client.log: "Applying CVar
# settings from Section [Startup] File [../../../Engine/Config/ConsoleVariables.ini]")
# and never writes it. The user config Saved/.../Engine.ini is not used: the game
# rewrites that file while it runs and drops [SystemSettings] (seen 21 December).
ENGINE_INI = GAME / "Engine" / "Config" / "ConsoleVariables.ini"
PLAIN_SETTINGS = ("net.AllowEncryption=0", "AltaOnline.RequireGameplayEncryption=0")

FSTRING_FROM_LITERAL = 0x141555200   # FString(const TCHAR*)
LOCAL_ADDRESS = 0x14d7ba060          # L"127.0.0.1:7777"


def rel32(at_next: int, target: int) -> bytes:
    return struct.pack("<i", target - at_next)


def patch_bytes_b() -> bytes:
    start = 0x14839f8c0
    code = bytes.fromhex("488d4dd7")                                   # lea rcx,[rbp-0x29]
    code += b"\x48\x8d\x15" + rel32(start + 4 + 7, LOCAL_ADDRESS)       # lea rdx,[L"127.0.0.1:7777"]
    code += b"\xe8" + rel32(start + 16, FSTRING_FROM_LITERAL)          # call FString ctor
    code += b"\x90" * (0x28 - len(code))                               # up to 0x14839f8e8
    return code


# (virtual address, original bytes, patched bytes)
PATCHES = [
    (0x14839f7b3, bytes.fromhex("0f841a030000"), bytes.fromhex("660f1f440000")),
    # 3. 0x14839f89c: "jnz skip" -> "jmp skip", so no ?EncryptionToken=default is added
    #    (a direct join has none; with it the game never began play, 21 December).
    (0x14839f89c, bytes.fromhex("7516"), bytes.fromhex("eb16")),
    (0x14839f8c0,
     bytes.fromhex("e8ab8630f9" "488bc8" "4c896c2420" "41b101" "4c8d45d7"
                   "488d156db83505" "e8f0fe37f9" "84c0" "0f84b9010000"),
     patch_bytes_b()),
]


def sections(data: bytes):
    pe = struct.unpack_from("<I", data, 0x3c)[0]
    count = struct.unpack_from("<H", data, pe + 6)[0]
    opt = struct.unpack_from("<H", data, pe + 20)[0]
    base = struct.unpack_from("<Q", data, pe + 24 + 24)[0]
    for i in range(count):
        o = pe + 24 + opt + 40 * i
        vsize, va, rsize, raw = struct.unpack_from("<IIII", data, o + 8)
        yield base + va, max(vsize, rsize), raw


def to_offset(data: bytes, va: int) -> int:
    for start, size, raw in sections(data):
        if start <= va < start + size:
            return raw + (va - start)
    raise ValueError(f"{va:#x} is not in the exe")


def state(data: bytes) -> str:
    seen = []
    for va, old, new in PATCHES:
        o = to_offset(data, va)
        cur = data[o:o + len(old)]
        seen.append("original" if cur == old else "patched" if cur == new else "unknown")
    if len(set(seen)) == 1:
        return seen[0]
    return "mixed: " + ", ".join(seen)


def check_literal(data: bytes) -> bool:
    o = to_offset(data, LOCAL_ADDRESS)
    return data[o:o + 30] == "127.0.0.1:7777".encode("utf-16le") + b"\0\0"


def write(data: bytearray, which: int) -> None:
    for va, old, new in PATCHES:
        o = to_offset(data, va)
        data[o:o + len(old)] = (old, new)[which]


def ini_has_plain() -> bool:
    if not ENGINE_INI.is_file():
        return False
    text = ENGINE_INI.read_text(encoding="utf-8", errors="replace")
    return all(s in text for s in PLAIN_SETTINGS)


def add_plain_config() -> None:
    if ini_has_plain():
        print(f"Plain-text settings already in {ENGINE_INI}")
        return
    ENGINE_INI.parent.mkdir(parents=True, exist_ok=True)
    text = ENGINE_INI.read_text(encoding="utf-8", errors="replace") if ENGINE_INI.is_file() else ""
    if ENGINE_INI.is_file():
        shutil.copy2(ENGINE_INI, ENGINE_INI.with_name(ENGINE_INI.name + ".before-plain"))
    block = "\n[Startup]\n" + "\n".join(PLAIN_SETTINGS) + "\n"
    ENGINE_INI.write_text(text.rstrip("\n") + "\n" + block, encoding="utf-8")
    print(f"Added the plain-text settings to {ENGINE_INI}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true")
    g.add_argument("--apply", action="store_true")
    g.add_argument("--revert", action="store_true")
    ap.add_argument("--plain-config", action="store_true",
                    help="also add the no-encryption settings to Engine/Config/ConsoleVariables.ini")
    args = ap.parse_args()

    if not EXE.is_file():
        print(f"The game was not found: {EXE}. Name its folder with tools/setup_pc.py --game, or ALTA_GAME_DIR.")
        return 1
    data = bytearray(EXE.read_bytes())
    now = state(data)
    print(f"Test client: {EXE.name}, {len(data):,} bytes, Local-row connect patch: {now}")
    print(f"Plain-text settings in ConsoleVariables.ini: {'yes' if ini_has_plain() else 'no'}")
    if args.check:
        return 0
    if not check_literal(data):
        print("The 127.0.0.1:7777 text is not where expected; this is not the known test copy. Nothing changed.")
        return 1
    if args.apply and now.startswith("mixed") and "unknown" not in now:
        # An older version of this patch is on: add the missing parts only.
        write(data, 1)
        EXE.write_bytes(data)
        print("Added the newer parts of the patch.")
        now = "patched"
    if args.apply:
        if now == "original":
            BACKUP_DIR.mkdir(parents=True, exist_ok=True)
            backup = BACKUP_DIR / EXE.name
            if not backup.exists():
                shutil.copy2(EXE, backup)
                print(f"Backup: {backup} (sha256 {hashlib.sha256(data).hexdigest()[:16]}...)")
            write(data, 1)
            EXE.write_bytes(data)
            print("Patched. The Local row now joins 127.0.0.1:7777.")
        elif now != "patched":
            print("The bytes are neither original nor patched; nothing changed.")
            return 1
        else:
            print("Already patched.")
        if args.plain_config:
            add_plain_config()
        return 0
    if args.revert:
        if now == "patched":
            write(data, 0)
            EXE.write_bytes(data)
            print("Reverted to the bytes before this patch.")
        elif now != "original":
            print("The bytes are neither original nor patched; nothing changed.")
            return 1
        else:
            print("Not patched; nothing to revert.")
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
