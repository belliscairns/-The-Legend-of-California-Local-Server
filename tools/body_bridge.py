"""Body bridge: reads the player's body out of the running game's memory and reports it to the local server.

Read-only on the game. It finds the game's FSharedMovementJob (vtable 14d750ff8), follows its state table
(+0x48, 800-byte FSharedMovementState rows: Location +0x0, Velocity +0x48, movement mode +0x288) and sends the
row of the body entity about 30 times a second as JSON to 127.0.0.1:<port> (ds/world/body_report.py).
Loopback only. Started by ds/play.py; stops when the game closes.

Usage: python tools/body_bridge.py [--pid N] [--port 5101] [--entity 3]"""
import argparse, ctypes, ctypes.wintypes as wt, json, socket, struct, subprocess, sys, time

EXE_NAME = "AltaClient-Win64-Test.exe"
STATIC_BASE = 0x140000000
VT_SHARED_MOVEMENT_JOB = 0x14d750ff8
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)
k32.OpenProcess.restype = wt.HANDLE
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                  ctypes.POINTER(ctypes.c_size_t)]
k32.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
k32.VirtualQueryEx.restype = ctypes.c_size_t
k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]


class MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
                ("AllocationProtect", wt.DWORD), ("PartitionId", wt.WORD), ("RegionSize", ctypes.c_size_t),
                ("State", wt.DWORD), ("Protect", wt.DWORD), ("Type", wt.DWORD)]


def find_pid():
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE_NAME}", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if parts and parts[0].lower() == EXE_NAME.lower():
            return int(parts[1])
    return None


class Game:
    def __init__(self, pid):
        self.h = k32.OpenProcess(0x10 | 0x400 | 0x100000, False, pid)     # read, query, wait
        if not self.h:
            raise SystemExit(f"cannot open the game process {pid}: error {ctypes.get_last_error()}")
        self.slide = None

    def alive(self):
        return k32.WaitForSingleObject(self.h, 0) != 0

    def find_base(self):
        mods = (wt.HMODULE * 1024)()
        need = wt.DWORD()
        if not psapi.EnumProcessModulesEx(self.h, mods, ctypes.sizeof(mods), ctypes.byref(need), 3):
            return False
        name = ctypes.create_unicode_buffer(260)
        for m in mods[: need.value // ctypes.sizeof(wt.HMODULE)]:
            psapi.GetModuleBaseNameW(self.h, wt.HMODULE(m), name, 260)
            if name.value.lower() == EXE_NAME.lower():
                self.slide = m - STATIC_BASE
                return True
        return False

    def read(self, addr, n):
        buf = ctypes.create_string_buffer(n)
        got = ctypes.c_size_t()
        if not addr or not k32.ReadProcessMemory(self.h, ctypes.c_void_p(addr), buf, n, ctypes.byref(got)) or got.value != n:
            return None
        return buf.raw

    def q(self, addr):
        b = self.read(addr, 8)
        return struct.unpack("<Q", b)[0] if b else None

    def scan(self, value):
        """Addresses of 8-aligned qwords equal to value, in the game's private read-write memory."""
        pat, out, addr, mbi = struct.pack("<Q", value), [], 0, MBI()
        while k32.VirtualQueryEx(self.h, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)):
            base, size = mbi.BaseAddress or 0, mbi.RegionSize
            if mbi.State == 0x1000 and mbi.Type == 0x20000 and mbi.Protect in (0x04, 0x40) and size < (1 << 31):
                for off in range(0, size, 1 << 24):
                    chunk = self.read(base + off, min(1 << 24, size - off))
                    i = chunk.find(pat) if chunk else -1
                    while i != -1:
                        if (base + off + i) % 8 == 0:
                            out.append(base + off + i)
                        i = chunk.find(pat, i + 1)
            addr = base + size
        return out


def body_row(g, job, entity):
    """Address of the entity's 800-byte state row, or None."""
    table = g.q(job + 0x48)
    head = g.read(table, 0x30) if table else None
    if not head:
        return None
    col, ids = struct.unpack_from("<Q", head, 0)[0], struct.unpack_from("<Q", head, 0x28)[0]
    chunks = g.q(col + 8) if col else None
    for i in range(256):
        id_chunk = g.q(ids + (i >> 8) * 8) if ids else None
        raw_id = g.read(id_chunk + (i & 0xff) * 4, 4) if id_chunk else None
        if not raw_id:
            return None
        if struct.unpack("<I", raw_id)[0] == entity:
            row_chunk = g.q(chunks + (i >> 8) * 8) if chunks else None
            return row_chunk + (i & 0xff) * 800 if row_chunk else None
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, default=0)
    ap.add_argument("--port", type=int, default=5101)
    ap.add_argument("--entity", type=int, default=3)
    a = ap.parse_args()
    pid = a.pid or find_pid()
    if not pid:
        raise SystemExit("game is not running")
    g = Game(pid)
    out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    target = ("127.0.0.1", a.port)
    print(f"bridge: game process {pid}, reporting to {target[0]}:{target[1]}", flush=True)
    job = row = None
    sent = 0
    while g.alive():
        if job is None or row is None:
            if g.slide is None and not g.find_base():
                time.sleep(2); continue
            t0 = time.time()
            for cand in g.scan(VT_SHARED_MOVEMENT_JOB + g.slide):
                r = body_row(g, cand, a.entity)
                if r:
                    job, row = cand, r
                    print(f"bridge: body {a.entity} found after a {time.time() - t0:.0f}s search", flush=True)
                    break
            else:
                time.sleep(3)
            continue
        raw = g.read(row, 800)
        if raw is None or body_row(g, job, a.entity) != row:
            job = row = None                    # the world changed: search again
            continue
        x, y, z = struct.unpack_from("<3f", raw, 0)
        vx, vy, vz = struct.unpack_from("<3f", raw, 0x48)
        out.sendto(json.dumps({"e": a.entity, "x": x, "y": y, "z": z, "vx": vx, "vy": vy, "vz": vz,
                               "mode": raw[0x288]}).encode(), target)
        sent += 1
        if sent in (1, 300) or sent % 3000 == 0:
            print(f"bridge: {sent} reports, body at {x:.1f}, {y:.1f}, {z:.1f}, mode {raw[0x288]}", flush=True)
        time.sleep(0.033)
    print("bridge: the game has closed", flush=True)


if __name__ == "__main__":
    main()
