"""Changes the game's server list: no mock servers in Official, and "Local" only when a local server answers.

Patches AltaClient-Win64-Test.exe, on top of local_row_patch.py. The name stays; --apply first copies the present exe to
client-backup/before-server-list-check/. Run from alta-local-server with the venv python, with the game closed:

    python tools/server_list_patch.py --check          show the state (changes nothing)
    python tools/server_list_patch.py --backup         only make the backup
    python tools/server_list_patch.py --write FILE     write a patched copy to FILE; the game's own exe is not touched
    python tools/server_list_patch.py --apply          back up, then patch the exe
    python tools/server_list_patch.py --revert         put the original bytes back

How it works (READ from the exe, see project-status/07-server-browser/SERVER_LIST_CHECK.md). The game's mock online client
makes the rows in one loop (0x148cf5895 to 0x148cf5e9f): edi counts from 0 to r13d - 1, r13d is
alta.ServerBrowser.MockSessionCount (4). Rows 0, 1 and 2 are "Mock Server 1" to "3" (Official), row 3 is "Local".

1. 0x148cf584c: "is there any row to make" (test, jle) becomes a jump to new code.
2. 0x14bf74e6c: the new code, in the unused end of the program section. It sends 8 bytes to 127.0.0.1:7777 and waits up to
   250 ms for the server's 8 bytes (ds/list_answer.py). With the answer the loop starts at row 3, so only "Local" is made,
   with the same number, id and tab as before. Without it no row is made.

Since 29 December 2026 also what the row says (it was the mock's own arithmetic: 59 ms, Oceania, 21 players):

3. 0x148cf5b63: the ping is -1, the game's own "not known". The menu has no words for that: it writes any number as "{0} ms".
4. 0x141644572: so, where the game reads a text table, a jump to more new code. In the table that has the line
   ServerBrowser_Row.PingMs it makes "{0} ms" to "N/A", in memory; the game's files stay as they are. It looks at one fixed
   place and changes nothing when the text there is another one.
5. 0x14d7ba2e0: the region of row 3 is "eu" ("Europe" in the menu), no longer "oce".
6. 0x148cf5e3c: the number of players is the one the server sent with its answer. The highest number stays the mock's 60.

An exe with only 1 and 2 (25 December) is brought up to date by --apply, and --revert takes everything out.
The server needs ALTA_LIST_ANSWER=1, or "Local" never shows."""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import local_row_patch as row
from ds.list_answer import QUESTION_2, YES_2

BACKUP_DIR = row.ROOT / "client-backup" / "before-server-list-check"
BACKUP_DIR_2 = row.ROOT / "client-backup" / "before-ping-region-players"      # of an exe with the change of 25 December
HOOK = 0x148cf584c
HOOK_OLD = bytes.fromhex("4585ed" "0f8e71060000")      # test r13d,r13d; jle 0x148cf5ec6
LOOP = 0x148cf5855                                     # the loop's preparation
NO_ROWS = 0x148cf5ec6                                  # behind the loop
CAVE = 0x14bf74e6c                                     # .text ends here in memory; its last page goes on to 0x14bf75000
CAVE_END = 0x14bf75000
LOCAL_ROW = 3
WAIT_MS = 250
PORT = 7777
PING, PING_OLD, PING_NEW = 0x148cf5b63, bytes.fromhex("83c114"), bytes.fromhex("83c9ff")        # add ecx,14h -> or ecx,-1
PLAYERS = 0x148cf5e3c                                  # inc ecx; imul eax,edi,7; cdq; idiv ecx -> mov edx,[rsp+140h]; nop
PLAYERS_OLD, PLAYERS_NEW = bytes.fromhex("ffc1" "6bc707" "99" "f7f9"), bytes.fromhex("8b942440010000" "90")
REGION, OCE, EU = 0x14d7ba2e0, 0x14d7ba300, 0x14c861b2c   # the fourth of the five region words
TABLE_CALL, TABLE_READER = 0x141644572, 0x141788a20    # FStringTable::ImportStrings gives the file's text to the CSV reader
PING_TEXT = 8029                                       # where {0} ms begins in FrontEndStringTable.csv, in letters
EARLIER = (318, "33777f95b83b3c80616d424d850d8c874eaf9dc6947436e641122992df0570eb")      # the new code of 25 December
# The game's own import table of WS2_32.dll, by name or number.
WANTED = {"WSAPoll": "poll", 3: "closesocket", 4: "connect", 10: "ioctlsocket", 16: "recv", 19: "send", 23: "socket"}


def imports(data: bytes) -> dict[str, int]:
    """The addresses of the places that hold the socket functions, read from the exe's import table."""
    pe = struct.unpack_from("<I", data, 0x3c)[0]
    base = struct.unpack_from("<Q", data, pe + 24 + 24)[0]
    at = row.to_offset(data, base + struct.unpack_from("<I", data, pe + 24 + 112 + 8)[0])
    text = lambda rva: data[(o := row.to_offset(data, base + rva)):data.index(b"\0", o)].decode("ascii")
    while True:
        names, _, _, dll, table = struct.unpack_from("<5I", data, at)
        if not dll:
            raise ValueError("the exe does not import WS2_32.dll")
        if text(dll).lower() == "ws2_32.dll":
            break
        at += 20
    found, i = {}, 0
    while (entry := struct.unpack_from("<Q", data, row.to_offset(data, base + names) + 8 * i)[0]):
        key = entry & 0xffff if entry >> 63 else text(entry + 2)
        if key in WANTED:
            found[WANTED[key]] = base + table + 8 * i
        i += 1
    if len(found) != len(WANTED):
        raise ValueError(f"socket functions missing in the exe: {sorted(set(WANTED.values()) - set(found))}")
    return found


class Code:
    """A few bytes of machine code with jumps to names."""

    def __init__(self, start: int):
        self.start, self.out, self.names, self.jumps = start, bytearray(), {}, []

    def add(self, hexed: str, tail: bytes = b"") -> None:
        self.out += bytes.fromhex(hexed) + tail

    def relative(self, hexed: str, target: int) -> None:
        self.add(hexed)
        self.out += row.rel32(self.start + len(self.out) + 4, target)

    def jump(self, op: str, name: str) -> None:
        self.add(op + "00000000")
        self.jumps.append((len(self.out), name))

    def name(self, name: str) -> None:
        self.names[name] = len(self.out)

    def done(self) -> bytes:
        for at, name in self.jumps:
            self.out[at - 4:at] = struct.pack("<i", self.names[name] - at)
        return bytes(self.out)


def cave_code(iat: dict[str, int], start: int = CAVE, loop: int = LOOP, no_rows: int = NO_ROWS, port: int = PORT) -> bytes:
    """rsp is a multiple of 16 here. rbx and rdi are free: the loop sets rbx, and both are restored behind it.
    [rsp+20h] address, [rsp+30h] pollfd, [rsp+40h] the 8 bytes, [rsp+50h] a number. [rsp+1a0h] is the game's own [rsp+140h],
    which its function does not use: the number of players waits there for the row."""
    c = Code(start)
    call = lambda name: c.relative("ff15", iat[name])
    c.add("4883ec60")                                   # sub rsp,60h
    c.add("31ff")                                       # xor edi,edi            no answer yet
    c.add("b902000000" "ba02000000" "41b811000000")     # AF_INET, SOCK_DGRAM, IPPROTO_UDP
    call("socket")
    c.add("4883f8ff")                                   # cmp rax,-1
    c.jump("0f84", "done")
    c.add("4889c3")                                     # mov rbx,rax
    c.add("c744245001000000")                           # mov dword [rsp+50h],1
    c.add("4889d9" "ba7e660480" "4c8d442450")           # rcx=socket, edx=FIONBIO, r8=&1: never wait in recv
    call("ioctlsocket")
    c.add("48b8", struct.pack("<H", 2) + struct.pack(">H", port) + bytes((127, 0, 0, 1)))    # mov rax,sockaddr_in
    c.add("4889442420" "48c744242800000000")            # mov [rsp+20h],rax; mov qword [rsp+28h],0
    c.add("4889d9" "488d542420" "41b810000000")
    call("connect")
    c.add("85c0")
    c.jump("0f85", "close")
    c.add("48b8", QUESTION_2)
    c.add("4889442440")                                 # mov [rsp+40h],rax
    c.add("4889d9" "488d542440" "41b808000000" "4531c9")
    call("send")
    c.add("83f808")
    c.jump("0f85", "close")
    c.add("48895c2430" "48c744243800010000")            # pollfd: the socket, events POLLRDNORM (100h), revents 0
    c.add("488d4c2430" "ba01000000" "41b8", struct.pack("<I", WAIT_MS))
    call("poll")
    c.add("85c0")
    c.jump("0f8e", "close")                               # nothing came in time
    c.add("4889d9" "488d542440" "41b810000000" "4531c9")
    call("recv")                                        # a closed port gives an error here
    c.add("83f808")
    c.jump("0f85", "close")
    c.add("817c2440", YES_2)                            # cmp dword [rsp+40h],"ALT2"
    c.jump("0f85", "close")
    c.add("8b442444" "898424a0010000")                  # mov eax,[rsp+44h]; mov [rsp+1a0h],eax     the players
    c.add("ffc7")                                       # inc edi                a local server is there
    c.name("close")
    c.add("4889d9")
    call("closesocket")
    c.name("done")
    c.add("4883c460")                                   # add rsp,60h
    c.add("85ff")
    c.jump("0f84", "none")
    c.add("4183fd", bytes((LOCAL_ROW + 1,)))            # cmp r13d,4             the list has room for r13d rows
    c.jump("0f8c", "none")
    c.add("41bd", struct.pack("<I", LOCAL_ROW + 1))     # mov r13d,4
    c.add("bf", struct.pack("<I", LOCAL_ROW))           # mov edi,3
    c.relative("e9", loop)
    c.name("none")
    c.relative("e9", no_rows)
    return c.done()


def text_code(start: int, reader: int = TABLE_READER, place: int = PING_TEXT) -> bytes:
    """rdx: the file's text (where, how many letters), rcx: the reader; both go on to it. "{0} ms","" becomes "N/A","   "."""
    letters = lambda text: text.encode("utf-16le")
    c = Code(start)
    c.add("4c8b02")                                     # mov r8,[rdx]
    c.add("817a08", struct.pack("<I", place + 12))      # cmp dword [rdx+8],...    a shorter table
    c.add("7c00")
    short = len(c.out)
    c.add("4981c0", struct.pack("<I", 2 * place))       # add r8,...
    c.add("48b8", letters("{0} "))
    c.add("493900" "7500")                              # cmp [r8],rax; jne
    other = len(c.out)
    c.add("48b8", letters('N/A"'))
    c.add("498900")                                     # mov [r8],rax
    c.add("48b8", letters(',"  '))
    c.add("49894008" "6641c740102000")                  # mov [r8+8],rax; mov word [r8+10h]," "
    for at in (short, other):
        c.out[at - 1] = len(c.out) - at
    c.relative("e9", reader)
    return c.done()


def patches(data: bytes) -> list[tuple[int, bytes, bytes]]:
    """(address, original bytes, patched bytes)"""
    code = cave_code(imports(data))
    text = CAVE + len(code)
    code += text_code(text)
    if CAVE + len(code) > CAVE_END:
        raise ValueError("the new code does not fit")
    return [(CAVE, bytes(len(code)), code),
            (HOOK, HOOK_OLD, b"\xe9" + row.rel32(HOOK + 5, CAVE) + b"\x90" * 4),
            (PING, PING_OLD, PING_NEW),
            (PLAYERS, PLAYERS_OLD, PLAYERS_NEW),
            (REGION, struct.pack("<Q", OCE), struct.pack("<Q", EU)),
            (TABLE_CALL, b"\xe8" + row.rel32(TABLE_CALL + 5, TABLE_READER), b"\xe8" + row.rel32(TABLE_CALL + 5, text))]


def state(data: bytes, todo) -> str:
    """"original", "patched", "earlier" (only the change of 25 December), or "mixed"/"unknown": then nothing is changed."""
    size, digest = EARLIER
    o = row.to_offset(data, CAVE)
    if hashlib.sha256(data[o:o + size]).hexdigest() == digest and not any(data[o + size:o + CAVE_END - CAVE]):
        return "earlier" if state_of(data, todo[1:2]) == "patched" and state_of(data, todo[2:]) == "original" else "mixed"
    return state_of(data, todo)


def state_of(data: bytes, todo) -> str:
    seen = set()
    for va, old, new in todo:
        o = row.to_offset(data, va)
        now = data[o:o + len(old)]
        seen.add("original" if now == old else "patched" if now == new else "unknown")
    return seen.pop() if len(seen) == 1 else "mixed"


def changed(data: bytes, todo, which: int) -> bytes:
    out = bytearray(data)
    for patch in todo:
        o = row.to_offset(data, patch[0])
        out[o:o + len(patch[1])] = patch[which]
    return bytes(out)


def backup(data: bytes, folder: Path = BACKUP_DIR) -> None:
    """The present exe under its own name; a backup that is already there is never overwritten."""
    target = folder / row.EXE.name
    digest = hashlib.sha256(data).hexdigest()
    if not target.exists():
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(row.EXE, target)
    if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
        raise SystemExit(f"The backup {target} is not the same as the present exe. Nothing changed.")
    print(f"Backup: {target} (sha256 {digest[:16]}...), checked: the same as the present exe.")


RIOT = ("league", "riot", "vgtray", "vgc.", "valorant")            # how the names of its programs begin


def riot_open(listing: str | None = None, driver: str | None = None) -> str:
    """What is open of Riot's: a game, the client, or its anti-cheat Vanguard with its driver; "" when nothing is. No exe is changed
    and no game's memory is touched beside it (25 December 2026). `listing` is tasklist's answer and `driver` that of "sc query vgk"
    (for a test). No answer from tasklist counts as open."""
    def said(*command) -> str:
        return subprocess.run(command, capture_output=True, text=True, timeout=20,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    try:
        listing = said("tasklist", "/FO", "CSV", "/NH") if listing is None else listing
        driver = said("sc", "query", "vgk") if driver is None else driver
    except (OSError, subprocess.SubprocessError) as ex:
        return f"not known: {ex}"
    names = [line.split(",")[0].strip().strip('"') for line in listing.splitlines()]
    if not any(names):
        return "not known: tasklist gave no answer"
    found = next((n for n in names if n.lower().startswith(RIOT)), "")
    return found or ("Vanguard's driver vgk" if "RUNNING" in driver else "")


def replace(data: bytes) -> None:
    """Beside the exe first, then swapped in one step: a stopped run never leaves half an exe."""
    beside = riot_open()
    if beside:
        raise SystemExit(f"A program of Riot's is open ({beside}). Nothing changed.")
    new = row.EXE.with_name(row.EXE.name + ".new")
    try:
        new.write_bytes(data)
        os.replace(new, row.EXE)
    except PermissionError:
        raise SystemExit("The game's exe is in use. Close the game and try again. Nothing changed.") from None
    finally:
        new.unlink(missing_ok=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    for name in ("--check", "--backup", "--apply", "--revert"):
        g.add_argument(name, action="store_true")
    g.add_argument("--write", type=Path, metavar="FILE")
    args = ap.parse_args()

    if not row.EXE.is_file():
        print(f"The game was not found: {row.EXE}. Name its folder with tools/setup_pc.py --game, or ALTA_GAME_DIR.")
        return 1
    data = row.EXE.read_bytes()
    todo = patches(data)
    now = state(data, todo)
    print(f"Server list patch (Local only when a server answers; ping N/A, Europe, the real players): {now}")
    folder = BACKUP_DIR_2 if now == "earlier" else BACKUP_DIR
    if args.check:
        return 0
    if args.backup:
        backup(data, folder)
        return 0
    if args.revert:
        if now not in ("patched", "earlier"):
            print("Not patched; nothing changed.")
            return int(now != "original")
        replace(changed(data, todo, 1))
        print("The original bytes are back.")
        return 0
    if now == "patched":
        print("Already patched; nothing changed.")
        return 0
    if now not in ("original", "earlier") or row.state(data) != "patched":
        print("These are not the expected bytes, or local_row_patch.py is not applied; nothing changed.")
        return 1
    if args.write:
        if args.write.exists():
            print(f"{args.write} is there already; nothing written.")
            return 1
        args.write.write_bytes(changed(data, todo, 2))
        print(f"Patched copy: {args.write}")
        return 0
    backup(data, folder)
    replace(changed(data, todo, 2))
    print("Patched. Restart a server that is running: the game asks a new question now. The server needs ALTA_LIST_ANSWER=1, or the Local row never shows.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
