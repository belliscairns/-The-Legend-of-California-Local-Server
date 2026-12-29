"""A second player on the same port (ds/world/second_player.py, ALTA_SECOND_PLAYER; stage 1: two worlds, two saves).

Two stand-in games (tests/test_rejoin.py) talk to the real server parts, with the switches of run_everything.bat. Every save is in a
temporary folder. No socket, except the last test: a free port of this PC. Standalone, from alta-local-server:
    PYTHONPATH=. PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python tests/test_second_player.py [part of a name]

The watchman (test_watchman_*) reads the code of ds/world: a module variable that code changes has to be in second_player.SEAT_STATE
(it is one player's) or in second_player.SHARED (it is right for both). It names the ones that are in neither."""
import ast
import asyncio
import contextlib
import hashlib
import importlib
import json
import logging
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import types
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_rejoin import WORLD_READY, Clock, Game, Transport, view_call  # noqa: E402 - clears every ALTA_ setting

from ds import normal_start  # noqa: E402
from ds.server import DSProtocol, world_packets  # noqa: E402
from ds.unreal import actor, bunch, control  # noqa: E402
from ds.unreal.bitio import BitReader, BitWriter  # noqa: E402
from ds.unreal.handshake import Handshake  # noqa: E402
from ds.unreal.packet import PacketError  # noqa: E402
from ds.world import body_report, persistence as P, producer, second_player as S  # noqa: E402
from tests.test_join_world import _hello_bits, _join_bits  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FOLDER = Path(tempfile.mkdtemp(prefix="second-player-"))
OWNER, OTHER, THIRD = "Test Rider", "Test Rider Two", "Test Rider Three"
START = -282_037.53, -89_212.23, 14.8                    # the usual start
EYE = body_report.EYE_PIVOT_ABOVE_BODY + body_report.EYE_ARM
I_KEY, FIRE = 27, 0
P.AGAIN = 0.02
BAT = dict(re.findall(r'^set "(ALTA_\w+)=([^"%]*)"', (ROOT / "switches/base_switches.bat").read_text(encoding="utf-8", errors="replace"), re.M))
BAT["ALTA_START_KIT"] = ""                               # the test gear: stones to count and a gun to fire
assert {"ALTA_TRADE", "ALTA_WORLD_START", "ALTA_WINDOW_PAGES"} <= set(BAT)
# The server reads this one when it is loaded, and test_rejoin clears all switches then: so it is set here.
DSProtocol.WORLD_MESSAGE_BITS_MAX = bunch.SPLIT_PIECE_BITS * world_packets(BAT.get("ALTA_WORLD_PACKETS"))


# --- two games ---------------------------------------------------------------------------------------------------------
def login_bits(name):
    """The login as the game sends it: in the join address a Name that is the PC's own; None: without one."""
    w = BitWriter()
    w.write_bits(control.NMT_Login, 8)
    control.write_fstring(w, "")
    control.write_fstring(w, "" if name is None else f"?Name={pc(name)}")
    return w.to_bytes(), w.num_bits


def pc(name):
    return "TESTPC-" + hashlib.md5(name.encode()).hexdigest().upper()


def begun_play(_name=None):
    """ServerBegunPlay as "Enter World" sends it: the character's name in it is empty."""
    p = BitWriter()
    p.write_bit(1)
    bunch._write_fstring(p, "tester")
    p.write_bit(0)
    p.write_bit(1)
    p.write_uint32(actor.ALTA_ADIC_HASH)
    p.write_bit(0)
    p.write_bit(1)
    bunch._write_fstring(p, json.dumps({"Data": {"DesiredName": ""}}))
    p.write_bit(0)
    return actor.build_server_call(117, p.num_bits, p.to_bytes())


_now_second = [False]                                    # what the test itself does now is the second game's


class Dice:
    """The clock and the chances of a test. Whoever makes a Random without a seed gets seed 1, 2, 3 ..., and the second player
    has a row of their own: so what one of them does changes nothing in the other's dice, and bytes can be compared."""

    def __enter__(self):
        self.clock = Clock().__enter__()
        mine, count = [self.clock.random, random.Random(11)], [0, 100_000]
        which = lambda: int(_now_second[0] or getattr(S._speaks, "second", False))      # noqa: E731
        os.urandom = lambda n: bytes(mine[which()].randrange(256) for _ in range(n))
        self.real, self.uniform = random.Random, random.uniform
        lots = [self.real(7), self.real(8)]

        class Counted(self.real):
            def __init__(me, seed=None):
                if seed is None:
                    count[which()] += 1
                    seed = count[which()]
                super().__init__(seed)
        random.Random, random.uniform = Counted, lambda a, b: lots[which()].uniform(a, b)      # uniform: daynight.py, the moon
        return self.clock

    def __exit__(self, *_):
        random.Random, random.uniform = self.real, self.uniform
        self.clock.__exit__()


class Player(Game):
    def __init__(self, two, port, name, client_id=1):
        super().__init__(two.front, port, client_id)
        self.two, self.name, self.frame = two, name, 26
        self.second = port >= 50100                      # only for the dice: which row of chances its packets draw from

    def give(self, data):
        before, _now_second[0] = _now_second[0], self.second
        try:
            super().give(data)
        finally:
            _now_second[0] = before

    def login(self):
        """As far as the control channel goes: what comes next is ServerBegunPlay."""
        before, _now_second[0] = _now_second[0], self.second
        try:
            self.connect()
        finally:
            _now_second[0] = before
        for message in (_hello_bits(), login_bits(self.name), _join_bits()):
            self.say(*message)
        return self

    def join(self, seconds=1.0):
        self.login()
        self.call(*begun_play(self.name))
        self.call(*WORLD_READY)
        if seconds and self.server_ is not None:
            self.call(*view_call(START[0], START[1], START[2] + EYE))
            self.two.play(seconds)
        return self

    @property
    def server_(self):
        """The server that has this game; None: no one."""
        hall = getattr(self.two.front, "hall", None)
        return next((s for s in (*self.two.servers, *([hall] if hall else [])) if self.addr in s.hs_done), None)

    inside = property(lambda self: self.server_ is not None and self.addr in self.server_.world_ready)

    def was_sent_away(self):
        return any(b["channel"] == 0 and b["close"] for b in self.bunches())


class Two:
    """The server as ds/play.py makes it, and time that goes on for everybody."""

    def __init__(self, folder=None, front=True, full=True, **more):
        self.folder = Path(folder or tempfile.mkdtemp(dir=FOLDER))
        self.env = {**(BAT if full else {"ALTA_WILDLIFE": "0", "ALTA_SPAWNS": "barrel@500,0"}), "ALTA_SAVE": str(self.folder / "saved_game.json"),
                    "ALTA_SAVE_WORLD": "1", **({S.SWITCH: "1"} if front else {}), **more}
        self.want_front = front

    def __enter__(self):
        self.kept = dict(os.environ)
        for k in [k for k in os.environ if k.startswith("ALTA_")]:
            del os.environ[k]
        os.environ.update(self.env)
        normal_start.apply()
        fresh_modules()
        self.dice = Dice()
        self.clock = self.dice.__enter__()
        self.lines = Lines()
        logging.getLogger().addHandler(self.lines)
        self.first = DSProtocol(log_level="off")
        self.first.handshake.secret = bytes(64)
        self.first.body_tracker.heights = self.first.world.heights = body_report.HeightMap(self.folder / "heights.json")
        self.first.keeper = P.from_env(self.first)
        if self.first.keep_world:
            self.first.start_world_early()
        self.front = S.front(self.first, self.folder / "run", self.folder / "capture") if self.want_front is None else self.first
        self.transport = Transport()
        self.servers = [self.first]
        if self.want_front:
            self.front = S.Front(self.first, lambda: DSProtocol(log_level="off"))
            self.second = self.front.second
            self.servers += [self.second] if self.second else []
        for s in {id(s): s for s in (self.front, *self.servers)}.values():
            s.transport = self.transport
        self.players = []
        self.clock.random.seed(3)
        return self

    def __exit__(self, *_):
        for s in self.servers:
            if s.keeper and s.keeper.thread:
                s.keeper.thread.join(5)
        logging.getLogger().removeHandler(self.lines)
        self.dice.__exit__()
        os.environ.clear()
        os.environ.update(self.kept)
        fresh_modules()

    def game(self, name, port=None, **how):
        g = Player(self, port or (50001 if name == OWNER else 50101 if name == OTHER else 50102), name, **how)
        self.players.append(g)
        return g

    def play(self, seconds=1.0, **keys):
        """30 rounds a second, as ds/play.py: each game's input, each server's world message; keep-alives 5 times a second.
        keys: owner=(I_KEY,), other=(...)."""
        for n in range(round(seconds * 30)):
            self.clock.now += 1 / 30
            for g in self.players:
                if g.inside and not getattr(g, "mute", False):
                    held = keys.get("owner" if g.name == OWNER else "other", ())
                    g.keys(g.frame, *held)
                    g.frame += 2
            self.first.send_world_heartbeats()
            if self.front is not self.first:
                self.front.tick()
            if n % 6 == 5:
                self.first.send_keepalives()
                if self.front is not self.first:
                    self.front.keepalive_second()
        return self

    def say(self, n, text):
        """A chat command of the first (0) or the second (1) player."""
        with self.front._as(n):
            return self.servers[n]._command(text)

    def saved(self):
        for s in self.servers:
            if s.keeper and s.keeper.thread:
                s.keeper.thread.join(5)

    def bag(self, n):
        return bag(self.servers[n])


class Lines(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self.all, self.bad = [], []

    def emit(self, record):
        line = record.getMessage()
        self.all.append(line)
        if record.levelno >= logging.WARNING:
            self.bad.append(line[:300])


def bag(server):
    out = {}
    for _, key, n in server.world.bag.slots.values():
        out[key] = out.get(key, 0) + n
    return out


def purse(server):
    return dict(server.panels.purse.amounts)


def rows_of(path):
    out = {}
    for row in P.read(path)[1]["players"]["1"]["bag"]:
        out[row[1]] = out.get(row[1], 0) + row[2]
    return out


def fresh_modules():
    """As in a new process: what the test before left in the modules is another server's."""
    for key, make in S.SEAT_STATE.items():
        stem, name = key.split(".")
        module = importlib.import_module("ds.world." + stem)
        setattr(module, name, make(module))


def one_players_values():
    out = {}
    for key in S.SEAT_STATE:
        stem, name = key.split(".")
        out[key] = getattr(sys.modules["ds.world." + stem], name)
    return out


# --- 1, 2, 3: the first player's bytes -----------------------------------------------------------------------------------
def visit(mode):
    """One visit of the owner in a process of its own. "plain": the server alone; "off": through second_player.front without the
    switch; "on": with it, nobody else comes; "two": and a second player joins, plays, shops, leaves and comes back meanwhile."""
    front = {"plain": False, "off": None, "on": True, "two": True}[mode]
    with Two(front=front, ALTA_WEATHER_SEED="5") as t:       # the weather asks the computer itself for its dice, not `random`
        assert (t.front is t.first) == (mode in ("plain", "off")), mode
        a = t.game(OWNER).join(2.0)
        if mode == "two":
            b = t.game(OTHER).join(0.0)
            assert b.server_ is t.second and b.inside and a.inside
        t.play(1.0, owner=(I_KEY,))
        for n in range(1, 5):
            a.call(*view_call(START[0] + 200 * n, START[1], START[2] + EYE + 5))
            t.play(0.4, owner=(FIRE,) if n % 2 else ())
            if mode == "two":
                _now_second[0] = True
                t.say(1, ("/give stone 20", "/fire 1", "/window map", "/freezeai")[n - 1])
                _now_second[0] = False
        t.first.giver.try_give("potato", 2)
        t.play(0.5, other=(I_KEY,))                      # the same pieces of time in every mode: the keep-alives go by them
        if mode == "two":
            b.leave()
        t.play(0.5)
        if mode == "two":
            b = t.game(OTHER, 50103).join(0.0)
        t.play(1.0)
        assert mode != "two" or b.inside and t.second.panels.open is None and t.bag(1)["stone"] == 23
        t.first.world.apply_damage(30.0)
        t.play(2.0)
        assert t.first.errors == 0 and all(s.errors == 0 for s in t.servers), t.lines.bad
        sent = t.transport.to(a.addr)
        h = hashlib.sha256()
        for data in sent:
            h.update(len(data).to_bytes(4, "little") + data)
        print(len(sent), sum(map(len, sent)), h.hexdigest()[:24])


_visits: dict = {}


def visits():
    if not _visits:
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "PYTHONHASHSEED": "0"}
        for mode in ("plain", "off", "on", "two"):
            out = subprocess.run([sys.executable, os.path.abspath(__file__), "--visit", mode], capture_output=True, text=True, timeout=100, env=env)
            assert out.returncode == 0, (mode, out.stderr[-2500:])
            _visits[mode] = out.stdout.split()[-3:]
        print("     packets, bytes, check:", _visits)
        assert int(_visits["plain"][0]) > 500
    return _visits


def test_bytes_switch_off_is_the_same_object_and_the_same_bytes():
    ds = object()
    assert not S.on() and S.front(ds, "nowhere", "nowhere") is ds
    assert visits()["off"] == visits()["plain"]


def test_bytes_one_player_with_the_switch_on():
    assert visits()["on"] == visits()["plain"]


def test_bytes_of_the_first_while_a_second_plays():
    assert visits()["two"] == visits()["plain"]


# --- 3 to 6: two at a time ------------------------------------------------------------------------------------------------
def test_two_worlds_two_saves_and_no_packet_to_the_wrong_one():
    with Two() as t:
        a, b = t.game(OWNER).join(), t.game(OTHER, client_id=2).join()
        t.play(2.0)
        assert a.server_ is t.first and b.server_ is t.second and a.inside and b.inside
        assert t.first.world is not t.second.world and t.first.keeper is not t.second.keeper
        assert t.first.keeper.path != t.second.keeper.path and t.second.keeper.here and t.first.keeper.here
        for mine, other in ((a, b), (b, a)):
            packets = [d for d in t.transport.to(mine.addr) if mine.hs.parse(d) is None]
            assert len(packets) > 60 and mine.calls().count(actor.CLIENT_SEND_GAME_PARAMS) == 1      # .calls() reads every one
            for data in packets[:50]:
                try:
                    other.codec.unwrap_packet(data, update_state=False)
                except PacketError:
                    continue
                raise AssertionError("the other game could read it")
        assert not t.first.errors and not t.second.errors, t.lines.bad
        assert any(line.startswith("[2] ") for line in t.lines.all)


def state_of(server):
    """All that would be saved of this player and world, and the clock-free rest."""
    k = server.keeper
    player, extra = k._snapshot()
    return json.dumps([player, extra, sorted(server.world.things), purse(server), server.panels.open], sort_keys=True, default=repr)


def test_what_one_does_changes_nothing_of_the_other():
    with Two() as t:
        a, b = t.game(OWNER).join(), t.game(OTHER).join()
        t.play(1.0)

        def alone(seconds):                              # only this one's world goes on: whatever changes in the other is damage
            for _ in range(round(30 * seconds)):
                t.clock.now += 1 / 30
                t.first.send_world_heartbeats() if me == 0 else t.front.tick()
        for me, him in ((1, 0), (0, 1)):
            with t.front._as(him):
                before, announced, values = state_of(t.servers[him]), dict(producer.ANNOUNCED), one_players_values()
                ids, listeners = {k: id(v) for k, v in values.items()}, len(values["events._listeners"])
            had, tables = t.bag(me), table_values()
            assert not t.say(me, "/give stone 20").startswith("Not done")
            assert not t.say(me, "/give timber_base 40").startswith("Not done")
            t.say(me, "/money 500")
            alone(1.0)
            said = t.say(me, "/craft campfire")
            assert said.startswith("Making"), said
            assert "off" not in t.say(me, "/try beam")
            assert t.say(me, "/fire 2").startswith("Pulled"), t.lines.bad
            with t.front._as(me):
                from ds.world import events
                events.tell("kill", kind="deer", key="doe", place=START)
                t.servers[me].world.apply_damage(10.0)
            t.say(me, "/window map")
            alone(13.0)
            assert t.bag(me).get("processing_station_campfire", 0) == had.get("processing_station_campfire", 0) + 1, t.bag(me)
            with t.front._as(him):
                assert dict(producer.ANNOUNCED) == announced and state_of(t.servers[him]) == before
                now = one_players_values()
                assert {k: id(v) for k, v in now.items()} == ids and len(now["events._listeners"]) == listeners
            changed = [k for k, v in table_values().items() if tables.get(k, v) != v]      # one that is read only now is no change
            assert len(tables) > 10 and not changed, changed
        assert not t.first.errors and not t.second.errors, t.lines.bad


def table_values():
    """The shared tables that come from files: nobody's play may change what is in them."""
    out = {}
    for key in S.SHARED:
        stem, name = key.split(".")
        value = getattr(sys.modules.get("ds.world." + stem), name, None)
        if name in ("_data", "_table", "_layouts", "_grounds", "_foods", "_recipes", "SIGNS", "ORDER") and value:
            out[key] = hashlib.sha256(repr(value).encode()).hexdigest()
    return out


def test_one_leaves_the_other_plays_on_and_comes_back():
    with Two() as t:
        a, b = t.game(OWNER).join(), t.game(OTHER).join()
        t.say(0, "/give stone 3"), t.say(1, "/give stone 9")
        stones = [t.bag(n)["stone"] for n in (0, 1)]
        for n, name, stays in ((0, OWNER, b), (1, OTHER, a), (1, OTHER, a), (0, OWNER, b)):
            gone = next(g for g in reversed(t.players) if g.name == name)
            stays = next(g for g in reversed(t.players) if g.name != name)
            gone.leave()
            many = len(t.transport.to(stays.addr))
            t.play(1.0)
            assert not gone.server_ and stays.inside and len(t.transport.to(stays.addr)) > many + 25
            back = t.game(name, gone.addr[1] + 10).join()
            assert back.inside and back.server_ is t.servers[n] and t.bag(n)["stone"] == stones[n], (name, t.bag(n))
        for g in t.players:
            if g.server_:
                g.leave()
        t.play(1.0)
        assert not t.first.hs_done and not t.second.hs_done
        # with both gone, the second comes first: by way of the first server, to their own
        b = t.game(OTHER, 50190).join()
        assert b.server_ is t.second and t.bag(1)["stone"] == stones[1]
        a = t.game(OWNER, 50090).join()
        assert a.server_ is t.first and t.bag(0)["stone"] == stones[0]
        assert not t.first.errors and not t.second.errors, t.lines.bad


# --- 7 to 9: who is who ---------------------------------------------------------------------------------------------------
@contextlib.contextmanager
def files_opened():
    """The names of the files that are opened, by whomever."""
    import builtins
    import io
    real, names = builtins.open, []

    def spy(file, *args, **kw):
        names.append(os.path.abspath(os.fspath(file)) if isinstance(file, (str, os.PathLike)) else "")
        return real(file, *args, **kw)
    builtins.open = io.open = spy
    try:
        yield names
    finally:
        builtins.open = io.open = real


def test_the_owners_save_is_not_touched_when_the_second_comes_first():
    for together in (False, True):                       # also when the name and "world ready" come in one packet
        with Two() as t:
            t.game(OWNER).join()
            t.say(0, "/give stone 7")
            t.play(1.0)
            t.players[0].leave()
            t.play(0.5), t.saved()
            folder = t.folder
        files = {p: p.read_bytes() for p in folder.iterdir() if p.is_file() and p.name != "heights.json"}
        stamps = {p: p.stat().st_mtime_ns for p in files}
        assert folder / "saved_game.json" in files and folder / S.KNOWN in files
        for p in (folder / S.KNOWN,):
            assert pc(OWNER).encode() not in files[p], "no names in it"
        with Two(folder) as t:
            with files_opened() as names:
                b = t.game(OTHER, 50150)
                if together:
                    b.login()
                    call = [bunch.encode_bunch(*c, ch_index=11, ch_sequence=n + 1, name="Actor", b_reliable=True,
                                               name_index=bunch.NAME_ACTOR_HARDCODED_INDEX)
                            for n, c in enumerate((begun_play(OTHER), WORLD_READY))]
                    w = BitWriter()
                    for data, bits in call:
                        r = BitReader(data, bits)
                        for _ in range(bits):
                            w.write_bit(r.read_bit())
                    b.sequence[11] = 2
                    b.give(b.codec.wrap_control(w.to_bytes(), w.num_bits))
                    b.call(*view_call(START[0], START[1], START[2] + EYE))
                else:
                    b.join(0.0)
                assert b.server_ is t.second and b.inside and not t.first.hs_done and not t.first.world_ready
                t.say(1, "/give stone 1")
                t.play(13.0)
                assert t.second.keeper.number > 0, "it was saved while they played"
                b.leave()
                t.play(0.5), t.saved()
            own = {str(p) for p in files if p.name != S.KNOWN}
            assert not own & set(names) and any(S.FOLDER in n for n in names), sorted(own & set(names))
            changed = [p.name for p, body in files.items() if p.name != S.KNOWN and (p.read_bytes() != body or p.stat().st_mtime_ns != stamps[p])]
            assert not changed, changed
            second = rows_of(folder / S.FOLDER / "saved_game.json")
            assert second["stone"] == rows_of(folder / "saved_game.json")["stone"] - 7 + 1, "their own things, not the owner's"
            a = t.game(OWNER).join()
            assert a.server_ is t.first and a.inside and t.bag(0) == rows_of(folder / "saved_game.json")
            assert not t.first.errors and not t.second.errors, t.lines.bad


def test_the_moved_connection_goes_on():
    with Two() as t:
        t.game(OWNER).join(), t.players[0].leave(), t.play(0.3)
        b = t.game(OTHER, 50150).login()
        assert b.server_ is t.first, "nobody knows yet who it is"
        b.call(*begun_play(OTHER))
        assert b.server_ is t.second and not t.first.hs_done and not t.first.sessions and t.first.begun_play is None
        assert b.calls().count(actor.CLIENT_SEND_GAME_PARAMS) == 1 and t.second.join_fade.server is t.second
        t.play(0.5)
        b.call(*WORLD_READY)
        b.call(*view_call(START[0], START[1], START[2] + EYE))
        t.play(1.0)
        t.play(0.2, other=(I_KEY,))
        assert b.inside and t.second.panels.open == "inventory" and t.first.panels.open is None, "its keys are understood"
        world = [x for x in b.bunches() if x["channel"] == 3]
        assert len(world) > 30, "world messages arrive"
        sequence = [x["packet"].seq for x in b.bunches()]
        assert all(0 <= (q - p) & 0x3FFF < 50 for p, q in zip(sequence, sequence[1:])), "the packet numbers go on"
        assert t.second.codec.framing is t.second.wirelog.framing and t.first.codec is not t.second.codec
        assert t.first.joins == 1 and t.second.joins == 1 and not t.first.errors and not t.second.errors, t.lines.bad


def test_two_that_load_at_once_change_places():
    with Two() as t:
        t.game(OWNER).join(), t.players[0].leave(), t.play(0.3)
        b, a = t.game(OTHER, 50150).login(), t.game(OWNER, 50050, client_id=2).login()
        assert b.server_ is t.first and a.server_ is t.second
        a.call(*begun_play(OWNER))                       # the owner is known first; who sits on their place is not
        assert a.server_ is t.first and b.server_ is t.second
        b.call(*begun_play(OTHER))
        for g in (a, b):
            g.call(*WORLD_READY)
            g.call(*view_call(START[0], START[1], START[2] + EYE))
        t.play(1.0)
        assert a.inside and b.inside and a.server_ is t.first and b.server_ is t.second and not a.was_sent_away() and not b.was_sent_away()
        assert not t.first.errors and not t.second.errors, t.lines.bad


def test_the_same_character_twice_no_name_and_a_third():
    with Two() as t:
        a = t.game(OWNER).join(8.0)                      # a new character's clothes are on by then
        held = t.bag(0)
        again = t.game(OWNER, 50060)
        again.join(0.0)
        assert again.was_sent_away() and not again.server_ and a.inside and not a.was_sent_away(), "the first stays"
        nobody = t.game(None, 50061)
        nobody.join(0.0)
        assert nobody.was_sent_away() and not nobody.server_
        silent = t.game(OTHER, 50062).login()
        silent.call(*WORLD_READY)                        # without ServerBegunPlay
        assert silent.was_sent_away() and not silent.server_ and t.second.keeper.noted is None
        b = t.game(OTHER).join()
        assert b.inside
        third = t.game(THIRD, 50063)
        many = len(t.transport.sent)
        for _ in range(3):
            third.give(third.hs.build_initial(third.addr))
        assert len(t.transport.sent) == many, "both places are taken: no answer"
        assert sum("a third game" in line for line in t.lines.all) == 1
        b.leave(), t.play(0.3)
        third.join(0.0)
        assert third.was_sent_away() and not third.server_, "a third character gets nobody's save"
        a.mute = True                                    # it crashes: no goodbye
        t.play(P.SILENT + 1.0)
        back = t.game(OWNER, 50064).join()
        assert back.inside and back.server_ is t.first and t.bag(0) == held, (held, t.bag(0))
        assert not t.first.errors and not t.second.errors, t.lines.bad
        text = "\n".join(t.lines.all)
        assert pc(OWNER) not in text and pc(OTHER) not in text and all(v not in text for v in t.front.known.data.values() if v), "no names and no check numbers in the log"


def test_a_silent_game_makes_room_but_not_while_it_loads():
    with Two() as t:
        a, b = t.game(OWNER).join(), t.game(OTHER, 50110).login()
        a.mute = False
        b.call(*begun_play(OTHER))
        b.mute = True
        t.play(30.0)                                     # the second loads and says nothing
        third = t.game(THIRD, 50111).join(0.0)
        assert third.was_sent_away() and not third.server_ and b.server_ is t.second, "it may still be loading"
    with Two() as t:                                     # one that never said who it is
        a, b = t.game(OWNER).join(), t.game(OTHER, 50110).login()
        b.mute = True
        t.play(S.LOADING + 1.0)
        x = t.game(OTHER, 50112).join(1.0)
        assert x.inside and x.server_ is t.second and a.inside and not b.server_


def test_with_both_in_a_game_killed_while_it_loads_comes_back():
    """FOUND in the last check: with both places taken, a game that was killed while it loaded got no answer for 45 seconds."""
    for name, seat in ((OTHER, 1), (OWNER, 0)):
        with Two(full=False) as t:
            first = t.game(OWNER, 50001 if seat else 50002)
            if seat:
                first.join()
                dead = t.game(OTHER, 50110).login()
            else:
                first.join(), t.game(OTHER, 50110).join()
                first.mute = True
                t.play(P.SILENT + 1.0)
                dead = t.game(OWNER, 50003, client_id=2).login()
            dead.call(*begun_play(name))
            dead.mute = True
            t.play(7.0)
            back = t.game(name, 50120, client_id=3).join(1.0)
            assert back.inside and back.server_ is (t.first, t.second)[seat] and not dead.server_, (name, t.lines.bad)
            assert not t.first.errors and not t.second.errors, t.lines.bad


def test_a_list_that_cannot_be_read_lets_nobody_in():
    folder = Path(tempfile.mkdtemp(dir=FOLDER))
    (folder / S.KNOWN).write_text('{"salt": "x"')
    with Two(folder, full=False) as t:
        a = t.game(OWNER)
        a.join(0.0)
        assert a.was_sent_away() and not a.server_ and not (folder / "saved_game.json").exists()
        assert (folder / S.KNOWN).read_text() == '{"salt": "x"', "it is left alone"


def visited_by_both():
    """A folder in which both are known and have a save: the owner with 7 stones more than at the start, the second with 1."""
    with Two(full=False) as t:
        for n, name, stones in ((0, OWNER, 7), (1, OTHER, 1)):
            t.game(name).join()
            t.say(n, f"/give stone {stones}")
        t.play(1.0)
        for g in t.players:
            g.leave()
        t.play(0.5), t.saved()
        assert t.bag(0)["stone"] == t.bag(1)["stone"] + 6
        return t.folder


def test_without_a_second_server_nobody_gets_the_owners_save():
    """FOUND by review: front() gave the plain first server back then, and the second player played with the owner's things."""
    folder = visited_by_both()
    shutil.rmtree(folder / S.FOLDER)
    (folder / S.FOLDER).write_text("a file where the folder should be")
    before = rows_of(folder / "saved_game.json")
    for renamed in (False, True):                        # the folder cannot be made; a module variable is not there any more
        if renamed:
            S.SEAT_STATE["buffs._gone"] = lambda m: None
        try:
            with contextlib.ExitStack() as after:
                t = Two(folder, full=False, front=False, **{S.SWITCH: "1"})
                real = S.SEAT_STATE.pop("buffs._gone", None)     # fresh_modules of the test itself goes by the list too
                t.__enter__()
                after.push(t.__exit__)
                if renamed:
                    S.SEAT_STATE["buffs._gone"] = real
                t.front = S.front(t.first, folder / "run", folder / "capture")
                S.SEAT_STATE.pop("buffs._gone", None)
                assert t.front is not t.first and t.front.second is None
                t.front.transport = t.transport
                asyncio.run(t.front.messages())          # these four are called by ds/play.py
                t.front.logout_second(), t.front.save(), t.front.keepalive_second()
                b = t.game(OTHER).join(0.0)
                assert b.was_sent_away() and not b.server_ and t.first.keeper.noted and not t.first.keeper.here
                a = t.game(OWNER).join()
                assert a.inside and a.server_ is t.first and t.bag(0) == before
                b = t.game(OTHER, 50140).join(0.0)       # with the owner in: from the hall
                assert b.was_sent_away() and not b.server_ and a.inside
                a.mute = True                            # the owner's game crashes, and they come back
                t.play(P.SILENT + 1.0)
                a = t.game(OWNER, 50040).join()
                assert a.inside and a.server_ is t.first and t.bag(0) == before and not t.first.errors, t.lines.bad
                a.leave(), t.play(0.3), t.saved(), t.front.close()
        finally:
            S.SEAT_STATE.pop("buffs._gone", None)
        assert rows_of(folder / "saved_game.json") == before


@contextlib.contextmanager
def in_use(path):
    """Windows: another program has the file open and lets nobody in."""
    import ctypes
    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.CreateFileW(str(path), 0x80000000, 0, None, 3, 0, None)
    assert handle not in (None, ctypes.c_void_p(-1).value)
    closed = []

    def close():
        if not closed:
            closed.append(kernel.CloseHandle(handle))
    try:
        yield close
    finally:
        close()


def test_who_is_who_is_written_again_when_the_file_was_in_use():
    if os.name != "nt":
        return
    for at_the_end in (False, True):
        folder = Path(tempfile.mkdtemp(dir=FOLDER))
        part = folder / (S.KNOWN + ".part")
        part.write_text("")
        with Two(folder, full=False) as t, in_use(part) as close:
            a = t.game(OWNER).join()
            t.say(0, "/give stone 7")
            assert a.inside and not (folder / S.KNOWN).exists() and t.front.known.unwritten
            t.play(3.0)
            assert sum("who is who could not be written" in line for line in t.lines.bad) == 1, "said once"
            close()
            t.front.save() if at_the_end else t.play(1.5)
            assert (folder / S.KNOWN).exists() and not t.front.known.unwritten
            a.leave(), t.play(0.3), t.saved()
        with Two(folder, full=False) as t:
            b, a = t.game(OTHER, 50150).join(), t.game(OWNER).join()
            assert b.server_ is t.second and a.server_ is t.first and t.bag(0)["stone"] == t.bag(1)["stone"] + 7


def test_a_list_in_use_at_the_start_is_read_later():
    if os.name != "nt":
        return
    folder = visited_by_both()
    text = (folder / S.KNOWN).read_bytes()
    kept, P.TRIES_AT_START = P.TRIES_AT_START, 3
    try:
        with in_use(folder / S.KNOWN) as close, Two(folder, full=False) as t:
            a = t.game(OWNER).join(0.0)
            assert a.was_sent_away() and not a.server_
            (line,) = [line for line in t.lines.bad if "not let in" in line]
            assert "Do not delete" in line and "Delete that file" not in line, line
            close()
            b, a = t.game(OTHER, 50150).join(), t.game(OWNER, 50010).join()
            assert a.server_ is t.first and b.server_ is t.second and t.bag(0)["stone"] == t.bag(1)["stone"] + 6
        import threading
        P.TRIES_AT_START = 200                           # held for a moment only: the start waits for it
        with in_use(folder / S.KNOWN) as close:
            threading.Timer(0.3, close).start()
            known = S.Known(folder / S.KNOWN)
        assert not known.broken and known.data["first"] and (folder / S.KNOWN).read_bytes() == text
    finally:
        P.TRIES_AT_START = kept


def test_nobody_loses_their_place_to_a_game_that_is_not_let_in():
    with Two() as t:
        a, b = t.game(OWNER).join(), t.game(OTHER).join()
        t.play(0.5)
        a.mute = True                                    # a hitch of the owner's game, and a third character comes
        t.play(P.SILENT + 0.3)
        third = t.game(THIRD).join(0.0)
        assert third.was_sent_away() and not third.server_
        a.mute = False
        t.play(0.5)
        assert a.inside and b.inside and not a.was_sent_away()
        a.mute = b.mute = True                           # the second's game crashed and comes again, while the owner's hitches
        t.play(P.SILENT + 0.3)
        again = t.game(OTHER, 50120).login()
        assert again.server_ is t.front.hall
        t.play(1.0)                                      # it loads, and hears the keep-alives
        assert again.server_ is t.front.hall and len(t.transport.to(again.addr)) > 6
        again.call(*begun_play(OTHER)), again.call(*WORLD_READY)
        a.mute = False
        t.play(1.0, other=(I_KEY,))
        assert again.inside and again.server_ is t.second and a.inside and a.server_ is t.first and not b.server_
        assert t.second.panels.open == "inventory" and not t.front.hall.hs_done
        assert not t.first.errors and not t.second.errors and not t.front.hall.errors, t.lines.bad


def test_the_owner_alone_comes_back_after_a_crash():
    """As without the switch: the newest game of a character counts, when the one before is silent."""
    for loading, wait in ((True, 20.0), (True, 2.0), (False, 2.0), (False, 7.0)):
        with Two(full=False) as t:
            a = t.game(OWNER)
            if loading:
                a.login(), a.call(*begun_play(OWNER))
            else:
                a.join()
                t.say(0, "/give stone 7")
            a.mute = True
            t.play(wait)
            stones = 0 if loading else t.bag(0)["stone"]
            back = t.game(OWNER, 50002, client_id=2)
            back.join(0.0)
            if wait <= P.SILENT:
                assert back.server_ is t.second and not back.inside and not back.was_sent_away(), "it waits: is the other one dead?"
                t.play(P.SILENT - wait + 0.5)
            assert back.inside and back.server_ is t.first and not a.server_ and not t.second.hs_done, (loading, wait, t.lines.bad)
            assert loading or t.bag(0)["stone"] == stones
            assert not t.first.errors and not t.second.errors, t.lines.bad
    with Two(full=False) as t:                           # the other one was only slow: it stays
        a = t.game(OWNER).join()
        a.mute = True
        t.play(2.0)
        back = t.game(OWNER, 50002).join(0.0)
        a.mute = False
        t.play(0.5)
        assert back.was_sent_away() and not back.server_ and a.inside


# --- 10, 11: saving, errors ------------------------------------------------------------------------------------------------
def test_save_and_a_new_start():
    with Two() as t:
        a, b = t.game(OWNER).join(), t.game(OTHER).join()
        t.say(0, "/give stone 5"), t.say(1, "/give stone 11"), t.say(1, "/money 77")
        for n in (0, 1):                                 # a text with a number of its own, for the list beside the save
            with t.front._as(n):
                from ds.world import shop_window
                assert shop_window.text_number(f"only {n} says this")
        t.play(11.0)
        want, money = [t.bag(n) for n in (0, 1)], [purse(s) for s in t.servers]
        assert want[0]["stone"] + 6 == want[1]["stone"] and money[0] != money[1]
        assert t.first.keeper.last_words() == "The player is saved."
        t.front.save()
        t.front.close(), t.front.close()
        folder = t.folder
        lists = [set(p.read_text().split("\n")) for p in (folder / shop_window.TEXTS_FILE, folder / S.FOLDER / shop_window.TEXTS_FILE)]
        assert all(lists) and lists[0] != lists[1]
    assert rows_of(folder / "saved_game.json") == want[0] and rows_of(folder / S.FOLDER / "saved_game.json") == want[1]
    with Two(folder) as t:
        b = t.game(OTHER, 50150).join()
        a = t.game(OWNER).join()
        assert [t.bag(n) for n in (0, 1)] == want and [purse(s) for s in t.servers] == money
        assert a.server_ is t.first and b.server_ is t.second and not t.first.errors and not t.second.errors, t.lines.bad


def test_an_error_in_the_second_leaves_the_first_alone():
    with Two(full=False) as t:
        a, b = t.game(OWNER).join(), t.game(OTHER).join()
        before, save = {k: id(v) for k, v in one_players_values().items()}, os.environ["ALTA_SAVE"]
        try:
            with t.front.seat.active():
                assert id(producer.ANNOUNCED) != before["producer.ANNOUNCED"] and os.environ["ALTA_SAVE"] == t.second.keeper.path
                with t.front.seat.active():              # one inside the other: still the second's, also afterwards
                    pass
                assert id(producer.ANNOUNCED) != before["producer.ANNOUNCED"]
                raise RuntimeError("test")
        except RuntimeError:
            pass
        assert {k: id(v) for k, v in one_players_values().items()} == before and os.environ["ALTA_SAVE"] == save
        real = t.second.world.step
        t.second.world.step = lambda *_: 1 / 0
        t.play(0.5)
        t.second.datagram_received = lambda *_: 1 / 0
        t.play(0.5)
        del t.second.datagram_received
        t.second.world.step = real
        assert t.second.errors > 5 and t.first.errors == 0 and a.inside
        assert {k: id(v) for k, v in one_players_values().items()} == before and os.environ["ALTA_SAVE"] == save
        assert not getattr(S._speaks, "second", False)
        t.play(1.0)
        assert b.inside and a.inside


def test_the_seconds_stop_ends_only_their_game():
    with Two(full=False) as t:
        a, b = t.game(OWNER).join(), t.game(OTHER).join()
        t.first.ends_as = t.second.ends_as = ""
        t.say(1, "/stop")
        assert t.second.ends_as == "stop" and t.first.ends_as == ""
        t.play(2.0)
        assert b.was_sent_away() and not b.server_ and t.second.ends_as == "" and a.inside
        b = t.game(OTHER, 50120).join()
        assert b.inside
        t.front.logout_second()
        assert not b.server_ and a.inside


def test_the_seconds_stop_without_a_save():
    for how in ("off", "stopped"):
        with Two(full=False, **({"ALTA_SAVE": "0"} if how == "off" else {})) as t:
            a, b = t.game(OWNER).join(), t.game(OTHER).join()
            if how == "stopped":
                t.second.keeper.stop("a test")
            t.first.ends_as = t.second.ends_as = ""
            said = t.say(1, "/stop")
            t.play(2.0)
            if how == "stopped":                         # ds/typed.py refuses it and says why, as for the first player
                assert said.startswith("Not done") and b.inside
            else:
                assert b.was_sent_away() and not b.server_ and a.inside and t.second.ends_as == ""
                b = t.game(OTHER, 50120).join()
                assert b.inside
            t.front.logout_second()                      # the first player's /stop
            assert not b.server_ and b.was_sent_away() and a.inside and not t.second.errors, t.lines.bad


def test_the_ground_of_one_is_not_the_others():
    """What the second stands on (a roof of their own world) was a height in the first's world too, and in their file."""
    with Two() as t:
        t.first.body_tracker.heights.add(START[0] + 5000, START[1], 77.0)
        t.first.body_tracker.heights.save()
    folder = t.folder
    with Two(folder) as t:
        t.game(OWNER).join(0.5)
        b = t.game(OTHER).join(0.5)
        spot = START[0] + 400, START[1] + 250
        before = t.first.world.approximate_ground_height(*spot)
        assert t.second.world.approximate_ground_height(START[0] + 5000, START[1]) == 77.0, "what the first knew is known"
        for _ in range(6):
            b.call(*view_call(*spot, START[2] + 300 + EYE))
            t.play(0.5)
        assert abs(t.second.world.approximate_ground_height(*spot) - START[2] - 300) < 1, "the test does what it should"
        assert t.first.world.approximate_ground_height(*spot) == before
        t.second.body_tracker.heights.save(), t.front.close()
        t.first.body_tracker.heights.added = 1
        t.first.body_tracker.heights.save()
        cells = json.loads((folder / "heights.json").read_text(encoding="utf-8"))["cells"]
        assert ",".join(map(str, body_report.HeightMap.cell(*spot))) not in cells and len(cells) >= 1


def test_the_first_goes_on_while_the_seconds_world_is_built():
    """With the PC's own clock. The first's game wants a message at least every 30 frames (0.48 s)."""
    gaps = {}
    with Two() as t:
        a = t.game(OWNER).join(2.0)
        t.game(OTHER).login().call(*begun_play(OTHER))
        for port in (50101, 50120, 50121):
            b = next(g for g in reversed(t.players) if g.name == OTHER)
            values, stamps = one_players_values(), []
            real, send, clock = time.monotonic, t.first._send_world_message, time.perf_counter
            began, now = clock(), t.clock.now
            time.monotonic = lambda: now + clock() - began       # noqa: B023

            def spy(addr, t0, prod, at):
                assert {k: id(v) for k, v in one_players_values().items()} == {k: id(v) for k, v in values.items()}     # noqa: B023
                assert not getattr(S._speaks, "second", False) and os.environ["ALTA_SAVE"] == t.first.keeper.path
                done = send(addr, t0, prod, at)          # noqa: B023
                if done:
                    stamps.append(clock())               # noqa: B023
                return done
            t.first._send_world_message = spy
            try:
                b.call(*WORLD_READY)
            finally:
                time.monotonic = real
                del t.first._send_world_message
            ended = clock()
            t.clock.now += ended - began
            points = [began, *stamps, ended]
            gaps[port] = round((ended - began) * 1000), round(max(y - x for x, y in zip(points, points[1:])) * 1000), len(stamps)
            assert b.inside and b.server_ is t.second and len(stamps) >= 3, gaps
            assert "update_frame" not in vars(t.first)
            from ds.world import progression
            assert not hasattr(progression.from_env, "__wrapped__"), "the functions are the modules' own again"
            t.play(1.0, owner=(I_KEY,))
            assert t.first.panels.open == "inventory" and a.inside, "its keys count"
            t.play(0.3), t.play(0.3, owner=(I_KEY,))
            b.leave(), t.play(0.3)
            t.game(OTHER, {50101: 50120, 50120: 50121}.get(port, 50122)).login().call(*begun_play(OTHER))
        assert not t.first.errors and not t.second.errors, t.lines.bad
    print("     join: ms in all, longest wait of the first, its messages:", gaps)
    # The middle one of three: the PC may be busy with something else for a moment (SEEN: 567 ms once, with 1062 for the whole join).
    assert sorted(longest for _, longest, _ in gaps.values())[1] < 400, gaps


def test_keys_that_are_not_read_yet_are_not_undone():
    with Two(full=False) as t:
        t.game(OWNER).join(1.0)
        t.game(OTHER).login().call(*begun_play(OTHER))
        t.front.seat                                     # the second's server is there
        seen, asked = t.first.input_seen, []
        with t.front.seat.active():
            t.front._build(lambda addr: asked.extend(t.first.update_frame(seen + n) for n in (5, 31, 200)), None)
        assert asked[0] is not None and asked[1:] == [None, None] and t.first.update_frame(seen + 200) == seen + 200, asked


def test_the_window_is_closed():
    """Windows' own call cannot be made here; what the handler asks the loop for, and its wait, are."""
    if os.name != "nt":
        return
    import ctypes
    with Two(full=False) as t:
        t.game(OWNER).join(), t.game(OTHER).join()
        t.say(1, "/give stone 4")
        have, asked = t.bag(1), []

        class Loop:
            call_soon_threadsafe = staticmethod(lambda f: f())
        kernel = ctypes.windll.kernel32
        try:
            t.front.when_the_window_closes(Loop)
            told = t.front.told
            time.monotonic, was = t.clock and time.perf_counter, time.monotonic
            asked.append(told(2))
            time.monotonic = was
        finally:
            kernel.SetConsoleCtrlHandler(t.front.told, False)
        assert asked == [0] and rows_of(t.second.keeper.path) == have


# --- 12, 13: the watchman -------------------------------------------------------------------------------------------------
CHANGES = {"append", "add", "update", "clear", "pop", "setdefault", "extend", "remove", "discard", "insert", "popitem", "appendleft",
           "popleft", "move_to_end", "sort", "reverse", "rotate", "__init__"}


def changed_variables() -> dict:
    """{"module.name": where} of every module variable of ds/world that code in a function changes: `global`, a call that changes
    it, an item or a member set, also from another module or under an imported name. Reads the code, runs nothing."""
    files = {p.stem: ast.parse(p.read_text(encoding="utf-8-sig")) for p in sorted((ROOT / "ds" / "world").glob("*.py")) if p.stem != "__init__"}
    others = [(p.stem, ast.parse(p.read_text(encoding="utf-8-sig"))) for p in sorted((ROOT / "ds").glob("*.py"))]
    own = {stem: {y.id for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign))
                  for x in (n.targets if isinstance(n, ast.Assign) else [n.target]) for y in ast.walk(x) if isinstance(y, ast.Name)}
           for stem, tree in files.items()}
    out: dict = {}

    def root(x):
        """a, a[1], a.b[2].c -> the name at the front and whether something of it was meant."""
        while isinstance(x, (ast.Attribute, ast.Subscript)):
            x = x.value
        return x.id if isinstance(x, ast.Name) else None

    def look(stem, tree, names):
        modules, values = {}, {}
        for n in ast.walk(tree):
            if isinstance(n, (ast.ImportFrom, ast.Import)):
                for a in n.names:
                    if a.name in files and (isinstance(n, ast.ImportFrom)):
                        modules[a.asname or a.name] = a.name
                    elif isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[-1] in files and a.name in own[n.module.split(".")[-1]]:
                        values[a.asname or a.name] = f"{n.module.split('.')[-1]}.{a.name}"
        for f in ast.walk(tree):
            if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue
            inside = list(ast.walk(f))
            told = {name for n in inside if isinstance(n, ast.Global) for name in n.names}
            local = {n.id for n in inside if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} | {n.arg for n in inside if isinstance(n, ast.arg)}
            for name in told & names:
                out.setdefault(f"{stem}.{name}", set()).add(f"{stem}:{f.lineno}")
            for n in inside:
                x = None
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in CHANGES:
                    x = n.func.value
                elif isinstance(n, (ast.Attribute, ast.Subscript)) and isinstance(n.ctx, (ast.Store, ast.Del)):
                    x = n if isinstance(n, ast.Attribute) else n.value
                if x is None:
                    continue
                front, key = root(x), None
                if front in modules and front not in local:
                    y = x
                    while isinstance(y, (ast.Attribute, ast.Subscript)) and not (isinstance(y, ast.Attribute) and isinstance(y.value, ast.Name)):
                        y = y.value
                    if isinstance(y, ast.Attribute) and (y.attr in own[modules[front]] or isinstance(n, ast.Attribute)):
                        key = f"{modules[front]}.{y.attr}"
                elif front in values and front not in local - told:
                    key = values[front]
                elif front in names and front not in local - told:
                    key = f"{stem}.{front}"
                if key:
                    out.setdefault(key, set()).add(f"{stem}:{n.lineno}")
    for stem, tree in files.items():
        look(stem, tree, own[stem])
    for stem, tree in others:
        look("ds/" + stem, tree, set())
    return out


def test_watchman_every_variable_that_changes_has_an_owner():
    found = changed_variables()
    assert len(found) > 100 and {"producer.ANNOUNCED", "events._listeners", "buffs._now", "animals.own_time", "worn_look._next"} <= set(found)
    nobodys = {k: sorted(v)[:3] for k, v in sorted(found.items()) if k not in S.SEAT_STATE and k not in S.SHARED}
    assert not nobodys, ("each of these is changed by code. Put it into second_player.SEAT_STATE when it is one player's, or into SHARED "
                         "when it is right for both", nobodys)
    both = set(S.SEAT_STATE) & S.SHARED
    gone = sorted(k for k in [*S.SEAT_STATE, *S.SHARED] if not hasattr(importlib.import_module("ds.world." + k.split(".")[0]), k.split(".")[1]))
    assert not both and not gone, (both, "no longer there:", gone)


def test_watchman_nothing_holds_a_players_variable_by_its_value():
    """`from .producer import ANNOUNCED` at the top of a module would go on meaning the first player's."""
    bad = []
    for p in (ROOT / "ds").rglob("*.py"):
        for n in ast.parse(p.read_text(encoding="utf-8-sig")).body:
            if isinstance(n, ast.ImportFrom):
                bad += [f"{p.name}:{n.lineno} {a.name}" for a in n.names if f"{(n.module or '').split('.')[-1]}.{a.name}" in S.SEAT_STATE]
    assert not bad, bad
    found = {f"{p.name}:{no}" for p in (ROOT / "ds" / "world").glob("*.py") if p.stem != "second_player"
             for no, line in enumerate(p.read_text(encoding="utf-8-sig").split("\n"), 1) if re.search(r"environ\[[^\]]+\] = |environ\.(setdefault|update|pop)\(|putenv", line)}
    assert {f.split(":")[0] for f in found} <= {"trade_commands.py"}, ("a setting that is changed while the server runs: see seat_settings", found)


def test_watchman_objects_at_the_top_of_modules():
    """An object of one of our own classes that can be changed, at the top of a module: somebody has to have said whose it is."""
    import dataclasses
    for p in (ROOT / "ds" / "world").glob("*.py"):
        if p.stem != "__init__":
            importlib.import_module("ds.world." + p.stem)
    bad = []
    for name, module in sorted(sys.modules.items()):
        if name.startswith("ds.world.") and module is not None:
            for k, v in vars(module).items():
                kind = type(v)
                if not kind.__module__.startswith("ds.") or isinstance(v, (type, types.FunctionType, tuple)):
                    continue
                if dataclasses.is_dataclass(kind) or f"{name[9:]}.{k}" in S.SEAT_STATE or f"{name[9:]}.{k}" in S.SHARED:
                    continue                             # rows of tables: Spec, Blow, Nature, OwnState
                if f"{kind.__module__}.{kind.__name__}" == "ds.world.shop_pages.Page":
                    continue
                bad.append(f"{name[9:]}.{k}: {kind.__name__}")
    assert not bad, bad


def test_watchman_the_new_values_are_those_of_a_new_server():
    code = """if 1:
        import importlib, json, pathlib
        from ds.world import second_player as S
        for p in pathlib.Path("ds/world").glob("*.py"):
            if p.stem != "__init__":
                importlib.import_module("ds.world." + p.stem)
        for key, make in S.SEAT_STATE.items():
            stem, name = key.split(".")
            module = importlib.import_module("ds.world." + stem)
            has, new = getattr(module, name), make(module)
            if key == "animals.own_time":
                has, new = (type(has), vars(has)), (type(new), vars(new))
            assert has == new and type(has) is type(new), (key, has, new)
        print("same", len(S.SEAT_STATE))"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60, env={**env, "PYTHONPATH": str(ROOT)})
    assert out.returncode == 0 and out.stdout.startswith("same"), out.stderr[-1500:]


def test_watchman_while_the_second_plays():
    """The same by looking: after the second's join and play every variable of every module is what it was for the first, but SHARED."""
    def look():
        out = {}
        for name, module in sorted(sys.modules.items()):
            if name.startswith("ds.") and module is not None:
                for k, v in vars(module).items():
                    if not k.startswith("__") and not isinstance(v, (types.ModuleType, types.FunctionType, type)):
                        out[name.removeprefix("ds.world.") + "." + k] = (id(v), repr(v) if isinstance(v, (dict, list, set, tuple, str, int, float, bool)) else "")
        return out
    with Two() as t:
        t.game(OWNER).join()
        before = look()
        t.game(OTHER).join()
        for text in ("/give stone 20", "/give timber_base 40", "/craft campfire", "/fire 2", "/window map", "/window", "/freezeai", "/debuginfo on",
                     "/spawn bandit", "/spawn deer", "/time night"):
            t.say(1, text)
            with t.front._as(0):
                for _ in range(15):
                    t.clock.now += 1 / 30
                    t.front.tick()
        after = look()
        # a module that was not loaded before has nothing of the first
        changed = {k for k in before if after.get(k) != before[k]} - S.SHARED
        assert not changed, changed
        assert not t.second.errors, t.lines.bad


# --- 14: ds/play.py's parts and a real port --------------------------------------------------------------------------------
class Wire:
    """What Game needs of a server: a socket of its own, and the answers taken off it."""

    def __init__(self, home):
        self.transport, self.answers, self.home = self, [], home
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.setblocking(False)

    def datagram_received(self, data, addr):
        self.sock.sendto(data, self.home)

    async def listen(self, rounds=20):
        for _ in range(rounds):
            await asyncio.sleep(0.005)
            with contextlib.suppress(BlockingIOError):
                while True:
                    self.answers.append(self.sock.recv(4096))

    def to(self, addr):
        return self.answers


async def join_by_wire(home, name):
    wire = Wire(home)
    g = Game(wire, wire.sock.getsockname()[1])
    g.give(g.hs.build_initial(g.addr))
    await wire.listen()
    challenge = g.hs.parse(wire.answers[-1])
    g.give(g.hs.build_response(challenge))
    await wire.listen()
    theirs, ours = Handshake.initial_sequences(challenge["cookie"])
    g.codec.restart((ours - 1) & 0x3FFF, (theirs - 1) & 0x3FFF)
    for message in (_hello_bits(), login_bits(name), _join_bits()):
        g.say(*message)
    for call in (begun_play(name), WORLD_READY):
        g.call(*call)
    await wire.listen()
    return g


@contextlib.contextmanager
def on_its_own(**settings):
    """Settings and modules as in a new process, and as they were afterwards. The ground's heights are not the server's file."""
    made, kept, heights = Path(tempfile.mkdtemp(dir=FOLDER)), dict(os.environ), body_report.HEIGHTS_FILE
    os.environ.update({S.SWITCH: "1", "ALTA_SAVE": str(made / "saved_game.json"), "ALTA_MCP": "0", **settings})
    body_report.HEIGHTS_FILE = made / "heights.json"
    fresh_modules()
    try:
        yield made
    finally:
        body_report.HEIGHTS_FILE = heights
        os.environ.clear()
        os.environ.update(kept)
        fresh_modules()


def test_over_a_real_port():
    """RecordingDS as ds/play.py makes it, the Front on a free port, two sockets."""
    from ds import play

    async def main(made):
        loop = asyncio.get_running_loop()
        run = made / "run"
        run.mkdir()
        ds = play.RecordingDS(run, made / "capture")
        ds.join_db_file = None                           # never the game's own save
        ds.keeper = P.from_env(ds)
        handler = play._EventHandler(ds)
        logging.getLogger().addHandler(handler)
        front = S.front(ds, run, made / "capture")
        assert front is not ds and type(front.second) is play.RecordingDS and (run / "player2").is_dir()
        front.second.join_db_file = None
        transport, protocol = await loop.create_datagram_endpoint(lambda: front, local_addr=("127.0.0.1", 0))
        home = transport.get_extra_info("sockname")
        assert home[0] == "127.0.0.1" and protocol is front
        worker = asyncio.create_task(front.messages())
        a, b = await join_by_wire(home, OWNER), await join_by_wire(home, OTHER)
        assert list(ds.world_ready) == [a.addr] and list(front.second.world_ready) == [b.addr]
        many = len(b.server.answers)
        for _ in range(5):
            ds.world_tick(), front.keepalive_second()
            await a.server.listen(), await b.server.listen()
        assert len(b.server.answers) > many + 10, "the second's world messages come by themselves"
        b.leave()
        await a.server.listen()
        assert not front.second.hs_done and list(ds.world_ready) == [a.addr]
        worker.cancel()
        front.close()
        ds.close()
        logging.getLogger().removeHandler(handler)
        transport.close()
        for g in (a, b):
            g.server.sock.close()
        assert ds.errors == front.second.errors == 0
        text = (run / "events.txt").read_text(encoding="utf-8")
        assert "[2] [M1] the game has left" in text and pc(OWNER) not in text
        assert (run / "player2" / "events.txt").stat().st_size > 1000 and (made / S.FOLDER / "saved_game.json").exists()
        if front.told is not None:
            import ctypes
            ctypes.windll.kernel32.SetConsoleCtrlHandler(front.told, False)
    with on_its_own() as made:
        asyncio.run(main(made))


def test_the_decode_logs_hold_their_own_player_only():
    """Without the input lines, which the decode log leaves out: "[2] " in front of them hid them from it."""
    from ds.decode_log import DecodeLog
    made = Path(tempfile.mkdtemp(dir=FOLDER))
    logs = [DecodeLog(made / name) for name in ("one", "two") if (made / name).mkdir() is None]
    try:
        with Two(front=None, full=False) as t:
            class Kind(DSProtocol):
                decode = logs[1]
            t.first.decode = logs[0]
            t.front = S.Front(t.first, lambda: Kind(log_level="off"))
            t.second, t.front.transport, t.front.second.transport = t.front.second, t.transport, t.transport
            t.servers.append(t.second)
            t.game(OWNER).join(), t.game(OTHER).join()
            t.play(0.5, owner=(I_KEY,), other=(FIRE,))
            assert any(line.startswith("[2] [INPUT] decoded") for line in t.lines.all), "the test does what it should"
    finally:
        for log in logs:
            log.close()
    texts = ["".join(p.read_text(encoding="utf-8") for p in (made / name).glob("*.jsonl")) for name in ("one", "two")]
    assert not any("[INPUT] decoded" in text for text in texts) and "[2] " not in texts[0]     # [1]: what is said while it is made has it
    assert "[SECOND]" in texts[0] and texts[0].count("[M6] world ready") == texts[1].count('"[M6] world ready') == 1


def test_ds_play_with_two():
    """ds.play.run itself, from the start to the end, on a free port and with no gateway: with the switch and without it."""
    from ds import join_db, play

    def free_port():                                     # another one for each run: Python lets go of the last one late
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            assert probe.getsockname()[1] not in (7777, 5100, 5110)
            return probe.getsockname()[1]
    kept, seen = (play.PORT, join_db.AUTO_CONFIRM, play.stay_responsive), {}

    async def main(made, both):
        server = asyncio.create_task(play.run(6.0, no_game=True, gateway=False, logs_root=made / "logs", captures_root=made / "captures"))
        await asyncio.sleep(0.8)
        home = "127.0.0.1", play.PORT
        a = await join_by_wire(home, OWNER)
        b = await join_by_wire(home, OTHER) if both else None
        for g in filter(None, (a, b)):
            many = len(g.server.answers)
            await g.server.listen(100)
            seen[g.addr] = len(g.server.answers) - many
        assert await server == 0
        for g in filter(None, (a, b)):
            g.server.sock.close()
            assert seen[g.addr] > 10, "world messages by themselves"
    join_db.AUTO_CONFIRM, play.stay_responsive = False, lambda: "as it is"
    try:
        for both in (True, False):
            play.PORT = free_port()
            with on_its_own(ALTA_WORLD_START="1", **({} if both else {S.SWITCH: "0"})) as made:
                asyncio.run(main(made, both))
                (run,) = (made / "logs").iterdir()
                assert (run / "player2").exists() == both and (made / S.FOLDER / "saved_game.json").exists() == both
                assert (made / "saved_game.json").exists() and (made / S.KNOWN).exists() == both
                summary = (run / "summary.txt").read_text(encoding="utf-8")
                assert "Handling errors: 0" in summary and "Games that connected: 1" in summary, summary[:900]
                events = (run / "events.txt").read_text(encoding="utf-8")
                assert ("[2] " in events) == both and "[SECOND] there is no second" not in events
                assert len(list((made / "captures").iterdir())) == (4 if both else 2)
    finally:
        play.PORT, join_db.AUTO_CONFIRM, play.stay_responsive = kept


if __name__ == "__main__":
    logging.getLogger().setLevel(logging.INFO)
    logging.lastResort = None
    try:
        if sys.argv[1:2] == ["--visit"]:
            visit(sys.argv[2])
            sys.exit(0)
        failed, part = 0, sys.argv[1] if len(sys.argv) > 1 else ""
        for name, fn in list(globals().items()):
            if name.startswith("test_") and callable(fn) and part in name:
                began = time.perf_counter()
                try:
                    fn()
                    print(f"ok   {name}  {time.perf_counter() - began:.1f} s", flush=True)
                except Exception as ex:                      # noqa: BLE001 - show every one that fails
                    import traceback
                    failed += 1
                    print("FAIL", name, "-", type(ex).__name__, str(ex)[:1500], traceback.format_exc()[-900:], flush=True)
        print("failed:", failed)
        sys.exit(1 if failed else 0)
    finally:
        shutil.rmtree(FOLDER, ignore_errors=True)
