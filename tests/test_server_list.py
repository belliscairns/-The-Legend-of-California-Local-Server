"""The game's server list asks whether a local server is there (ds/list_answer.py, tools/server_list_patch.py).

    python tests/test_server_list.py

The game is not started and its exe is not needed: the new machine code is run by itself, with a small frame round it,
against ports of this test."""
import ctypes
import os
import socket
import struct
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "tools")]

import server_list_patch as tool
from ds import list_answer
from ds.server import DSProtocol
from ds.world import second_player

ADDR = ("127.0.0.1", 50123)
YES = list_answer.YES_2 + struct.pack("<I", 7)


class FakeTransport:
    def __init__(self): self.sent = []
    def sendto(self, data, addr): self.sent.append((data, addr))


class TheServer(unittest.TestCase):
    def ask(self, setting, data):
        with patch.dict(os.environ, {"ALTA_LIST_ANSWER": setting}):
            ds = DSProtocol(log_level="off")
            ds.transport = FakeTransport()
            ds.datagram_received(data, ADDR)
        return ds

    def test_answers_and_nobody_joined(self):
        ds = self.ask("1", list_answer.QUESTION)
        self.assertEqual(ds.transport.sent, [(list_answer.ANSWER, ADDR)])
        self.assertFalse(ds.hs_done or ds.sessions or ds._strangers)

    def test_the_new_question_gets_the_number_of_players(self):
        ds = self.ask("1", list_answer.QUESTION_2)
        self.assertEqual(ds.transport.sent, [(b"ALT2" + bytes(4), ADDR)])
        ds.world_ready[ADDR] = (0.0, None)
        self.assertEqual(ds.players_here(), 1)
        ds.heard_at -= 60                                                     # killed: it said no goodbye
        self.assertEqual(ds.players_here(), 0)

    def test_two_games_on_the_port_are_both_counted(self):
        ds = DSProtocol(log_level="off")
        ds.transport = FakeTransport()
        front = second_player.Front.__new__(second_player.Front)
        other = SimpleNamespace(players_here=lambda: 1, hs_done=())
        ds.world_ready[ADDR] = (0.0, None)
        front.first, front.servers = ds, {0: ds, 1: other}
        with patch.dict(os.environ, {"ALTA_LIST_ANSWER": "1"}):
            front.datagram_received(list_answer.QUESTION_2, ("127.0.0.1", 50999))
        self.assertEqual(ds.transport.sent, [(b"ALT2" + struct.pack("<I", 2), ("127.0.0.1", 50999))])

    def test_silent_without_the_switch_and_to_anything_else(self):
        self.assertEqual(self.ask("0", list_answer.QUESTION).transport.sent, [])
        self.assertEqual(self.ask("1", list_answer.QUESTION + b"x").transport.sent, [])


@unittest.skipUnless(sys.platform == "win32", "the code is for Windows")
class TheNewCode(unittest.TestCase):
    """-> (first row, number of rows), or None for "make no row". self.players: what the row's code finds then."""

    def run_code(self, port, rows=4):
        k, ws = ctypes.WinDLL("kernel32"), ctypes.WinDLL("ws2_32")
        k.VirtualAlloc.restype = ctypes.c_void_p
        k.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]
        k.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
        at = k.VirtualAlloc(None, 4096, 0x3000, 0x40)
        names = {"poll": "WSAPoll", "ioctlsocket": "ioctlsocket", "socket": "socket", "connect": "connect",
                 "send": "send", "recv": "recv", "closesocket": "closesocket"}
        iat = {name: at + 0x800 + 8 * i for i, name in enumerate(names)}
        for name, place in iat.items():
            ctypes.memmove(place, struct.pack("<Q", ctypes.cast(getattr(ws, names[name]), ctypes.c_void_p).value), 8)
        leave = bytes.fromhex("415d5f5bc3")                                   # pop r13; pop rdi; pop rbx; ret
        leave = bytes.fromhex("4881c460010000") + leave                       # the function's own frame, as in the game: 160h
        seen = tool.PLAYERS_NEW + b"\x48\xb9" + struct.pack("<Q", at + 0xf00) + b"\x89\x11"      # as in the row; mov [rcx],edx
        parts = {0x000: bytes.fromhex("53574155" "4189cd" "4881ec60010000") + b"\xe9" + struct.pack("<i", 0x200 - 19),
                 0x040: seen + bytes.fromhex("89f8c1e0084409e8") + leave,     # eax = edi * 256 + r13d
                 0x0a0: bytes.fromhex("b8ffffffff") + leave,
                 0x200: tool.cave_code(iat, at + 0x200, at + 0x040, at + 0x0a0, port)}
        for where, code in parts.items():
            ctypes.memmove(at + where, code, len(code))
        try:
            got = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int)(at)(rows)
            self.players = ctypes.c_uint32.from_address(at + 0xf00).value
        finally:
            k.VirtualFree(at, 0, 0x8000)
        return None if got == -1 else divmod(got, 256)

    def with_server(self, reply, rows=4):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind(("127.0.0.1", 0))
            s.settimeout(2)
            heard = []

            def serve():
                data, addr = s.recvfrom(100)
                heard.append(data)
                if reply:
                    s.sendto(reply, addr)
            t = threading.Thread(target=serve)
            t.start()
            got = self.run_code(s.getsockname()[1], rows)
            t.join()
        self.assertEqual(heard, [list_answer.QUESTION_2])
        return got

    def test_a_local_server_gives_the_local_row_only(self):
        self.assertEqual(self.with_server(YES), (3, 4))
        self.assertEqual(self.players, 7)
        self.assertEqual(self.with_server(YES, rows=50), (3, 4))

    def test_no_room_for_the_row(self):
        self.assertIsNone(self.with_server(YES, rows=2))

    def test_another_program_on_the_port(self):
        self.assertIsNone(self.with_server(None))
        self.assertIsNone(self.with_server(b"NOTALTA!"))
        self.assertIsNone(self.with_server(list_answer.ANSWER))               # a server from before 29 December

    def test_nothing_on_the_port(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.assertIsNone(self.run_code(port))

    def test_it_fits(self):
        size = len(tool.cave_code(dict.fromkeys(tool.WANTED.values(), tool.CAVE))) + len(tool.text_code(tool.CAVE))
        self.assertLessEqual(tool.CAVE + size, tool.CAVE_END)


@unittest.skipUnless(sys.platform == "win32", "the code is for Windows")
class ThePingText(unittest.TestCase):
    LINE = '"ServerBrowser_Row.PingMs","{0} ms",""\r\n"Next","one",""\r\n'

    def read(self, table: str) -> str:
        """What the game's reader is given for this file."""
        k = ctypes.WinDLL("kernel32")
        k.VirtualAlloc.restype = ctypes.c_void_p
        k.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]
        k.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
        at = k.VirtualAlloc(None, 4096, 0x3000, 0x40)
        text = ctypes.create_unicode_buffer(table)
        string = ctypes.create_string_buffer(struct.pack("<Qii", ctypes.addressof(text), len(table) + 1, len(table) + 1))
        ctypes.memmove(at, b"\x48\x89\xc8\xc3", 4)                           # the reader: mov rax,rcx; ret
        code = tool.text_code(at + 0x100, at)
        ctypes.memmove(at + 0x100, code, len(code))
        try:
            call = ctypes.CFUNCTYPE(ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint64)(at + 0x100)
            self.assertEqual(call(12345, ctypes.addressof(string)), 12345)    # the reader gets its own first word
        finally:
            k.VirtualFree(at, 0, 0x8000)
        return text.value

    def test_only_the_ping_changes(self):
        before = "x" * (tool.PING_TEXT - self.LINE.index("{0}"))
        self.assertEqual(self.read(before + self.LINE), before + self.LINE.replace('"{0} ms",""', '"N/A","   "'))

    def test_every_other_table_stays(self):
        for table in ("", "short", "x" * (tool.PING_TEXT + 11), "x" + "y" * 20000, "x" * tool.PING_TEXT + "{0} "):
            self.assertEqual(self.read(table), table)


class TheExe(unittest.TestCase):
    """Made up: only the places the tool looks at."""

    def setUp(self):
        self.todo = [(tool.CAVE, bytes(395), b"n" * 395), (1, b"a", b"b"), (2, b"c", b"d")]
        self.data = bytearray(1000)
        self.data[1:3] = b"ac"
        place = patch.object(tool.row, "to_offset", side_effect=lambda _, va: 500 if va == tool.CAVE else va)
        place.start()
        self.addCleanup(place.stop)

    def test_the_states_and_the_way_back(self):
        first = bytes(self.data)
        new = tool.changed(first, self.todo, 2)
        self.assertEqual((tool.state(first, self.todo), tool.state(new, self.todo)), ("original", "patched"))
        old = bytearray(first)
        old[500:818], old[1:2] = b"o" * 318, b"b"
        with patch.object(tool, "EARLIER", (318, tool.hashlib.sha256(b"o" * 318).hexdigest())):
            self.assertEqual(tool.state(bytes(old), self.todo), "earlier")
            self.assertEqual(tool.changed(bytes(old), self.todo, 2), new)
            self.assertEqual(tool.changed(bytes(old), self.todo, 1), first)
            old[2:3] = b"d"
            self.assertEqual(tool.state(bytes(old), self.todo), "mixed")


class BesideRiot(unittest.TestCase):
    def test_its_programs_and_driver_count_and_others_do_not(self):
        for name in ("LeagueClient.exe", "RiotClientServices.exe", "vgtray.exe", "vgc.exe"):
            self.assertEqual(tool.riot_open(f'"{name}","1","Console","1","9 K"\n', ""), name)
        steam = '"steam.exe","1","Console","1","9 K"\n'
        self.assertEqual(tool.riot_open(steam, "STATE : 1  STOPPED"), "")
        self.assertIn("driver", tool.riot_open(steam, "STATE : 4  RUNNING"))
        self.assertIn("not known", tool.riot_open("", ""))

    def test_the_exe_is_not_touched(self):
        with patch.object(tool, "riot_open", return_value="LeagueClient.exe"), patch.object(tool.os, "replace") as swap:
            with self.assertRaises(SystemExit):
                tool.replace(b"")
        swap.assert_not_called()


if __name__ == "__main__":
    unittest.main()
