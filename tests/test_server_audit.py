"""The fixes of the server audit (22 December 2026). Run: python tests/test_server_audit.py"""
from __future__ import annotations

import logging
import os
import random
import sys
from types import SimpleNamespace
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
for name in [k for k in os.environ if k.startswith("ALTA_")]:
    del os.environ[name]

from ds import console, normal_start                 # noqa: E402
from ds.play import RecordingDS                      # noqa: E402
from ds.unreal import actor                          # noqa: E402

from ds.unreal.bitio import BitWriter                # noqa: E402
from ds.world import producer                        # noqa: E402


def test_append_bits_copies_every_bit():
    rng = random.Random(7)
    for _ in range(400):
        fast, slow = BitWriter(), BitWriter()
        for _part in range(rng.randrange(1, 5)):
            src = BitWriter()
            for _b in range(rng.choice((0, 1, 7, 8, 9, 31, 64, rng.randrange(300)))):
                src.write_bit(rng.getrandbits(1))
            producer.append_bits(fast, src)
            data = src.to_bytes()
            for i in range(src.num_bits):
                slow.write_bit(data[i >> 3] >> (i & 7) & 1)
        assert (fast.to_bytes(), fast.num_bits) == (slow.to_bytes(), slow.num_bits)
        fast.write_bit(1), slow.write_bit(1)              # what comes after it lands in the right place
        assert fast.to_bytes() == slow.to_bytes()


ADDR = ("127.0.0.1", 50000)


class Lines(logging.Handler):
    """Collects what the server logs."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.lines = []

    def emit(self, record):
        self.lines.append((record.levelno, record.getMessage()))

    def __enter__(self):
        logging.getLogger().addHandler(self)
        logging.getLogger().setLevel(logging.INFO)
        return self

    def __exit__(self, *_):
        logging.getLogger().removeHandler(self)

    def having(self, text):
        return [m for _, m in self.lines if text in m]


class FakeTransport:
    def __init__(self):
        self.sent = []

    def sendto(self, data, addr):
        self.sent.append(data)


def _server():
    folder = Path(tempfile.mkdtemp(prefix="alta_audit_"))
    ds = RecordingDS(folder, folder / "raw")
    ds.transport = FakeTransport()
    ds.codec.framing.aesgcm_loaded = False
    ds.hs_done.add(ADDR)
    ds.actor_channels[11] = "pc"
    return ds, folder


def _call(index, *texts):
    """The bunch of one call with text parameters, as the game writes it."""
    w = BitWriter()
    for text in texts:
        w.write_bit(1 if text else 0)
        if text:
            actor._write_fstring(w, text)
    payload, bits = actor.build_server_call(index, w.num_bits, w.to_bytes(), index_bits=8)     # as in run 160104
    return dict(payload=payload, bits=bits, reliable=1, open=0, close=0, partial=0, exports=0, name="Actor")


class Giver:
    commands = True

    def try_give(self, name, count):
        return f"Given: {count:g} {name}"


def _typed(ds, *texts, index=139):
    """What the server puts in the chat for a typed line."""
    from ds import hud
    said, real = [], hud.build_chat_message
    hud.build_chat_message = lambda **line: said.append(line["message"]) or real(**line)
    try:
        ds._drive_actor_channel(ADDR, 11, _call(index, *texts))
    finally:
        hud.build_chat_message = real
    return said


def test_a_typed_command_is_answered():
    ds, _ = _server()
    assert actor.PLAYER_CONTROLLER_RPCS[139] == "ServerScriptSlashCommandExec"
    from ds.world.commands import Commands
    assert _typed(ds, "give stone") == ["The world is not ready yet."]
    ds.giver, ds.world.player = Giver(), SimpleNamespace(position=(0.0, 0.0, 0.0))
    ds.commands = Commands(ds)
    with Lines() as log:
        assert _typed(ds, "give rifle bolt action") == ["Given: 1 rifle bolt action"]    # the text of run 160104
        assert _typed(ds, "Fly now") == ["There is no command /fly. /help lists them all."]
        assert _typed(ds, "") == []
        ds.giver.commands = False
        assert "ALTA_GIVE_COMMANDS=1" in _typed(ds, "give stone")[0]
        ds.giver.commands = True
        assert len(_typed(ds, "x" * 900)[0]) <= 300
    assert not log.having("Fly") and not log.having("xxx") and not ds.errors     # of what is typed only known commands are logged
    assert _typed(ds, "", "hello", index=140) == ["hello"]       # a line without a slash, as before
    bad = _call(139, "give stone")
    bad["payload"] = bytes(bad["payload"][:4]) + b"\xff" * (len(bad["payload"]) - 4)
    ds._drive_actor_channel(ADDR, 11, bad)                       # nonsense does no harm
    ds.close()


def test_a_dead_game_is_noticed():
    ds, _ = _server()
    ds._start_world_heartbeat(ADDR)
    assert ds.send_keepalives() == 1 and ds.world_ready
    ds.heard_at = time.monotonic() - ds.GAME_TIMEOUT + 5         # a long silence, but not too long
    assert ds.send_keepalives() == 1
    old = time.monotonic() - ds.GAME_TIMEOUT - 1
    ds.heard_at = old
    ds.datagram_received(b"\x01" * 100, ("127.0.0.1", 50001))    # somebody else's packet is no sign of life
    assert ds.heard_at == old
    ds.datagram_received(b"\x01" * 100, ADDR)                    # any packet of the game is: a living game is never dropped
    assert time.monotonic() - ds.heard_at < 5 and ds.send_keepalives() == 1
    ds.heard_at = old
    with Lines() as log:
        assert ds.send_keepalives() == 0
    assert not ds.world_ready and not ds.hs_done and log.having("nothing heard from the game")
    before = len(ds.transport.sent)
    ds.send_keepalives(), ds.world_tick()
    assert len(ds.transport.sent) == before                      # nothing more goes to it
    ds.new_connection()                                          # the next game starts with a fresh clock
    ds.hs_done.add(ADDR)
    assert ds.send_keepalives() == 1
    ds.heard_at, ds.GAME_TIMEOUT = 0, 0                          # 0: never
    assert ds.send_keepalives() == 1
    ds.close()


def test_recordings_have_an_end():
    ds, folder = _server()
    ds.RECORD_MB = 0.02
    for _ in range(60):
        ds._sendto(b"\x01" * 100, ADDR, connected=True)
        ds.datagram_received(b"\x01" * 100, ADDR)
    assert not ds.recording and len(ds.transport.sent) >= 60     # the sending goes on
    size = sum(f.stat().st_size for f in folder.iterdir())
    for _ in range(60):
        ds._sendto(b"\x01" * 100, ADDR, connected=True)
        ds.datagram_received(b"\x01" * 100, ADDR)
    ds.event("still written")
    grown = sum(f.stat().st_size for f in folder.iterdir()) - size
    assert grown < 400, grown
    events = (folder / "events.txt").read_text(encoding="utf-8")
    assert "[RECORD]" in events and "still written" in events
    assert ds._client_capture() is None
    ds.close()


def test_a_wrong_packet_number():
    from ds.server import world_packets
    logging.disable(logging.WARNING)
    try:
        assert [world_packets(t) for t in (None, "", "8", "99", "0", "10,ALTA_WILDLIFE=1", "ten", "1.5")] == [12, 12, 8, 32, 1, 12, 12, 12]
    finally:
        logging.disable(logging.NOTSET)


def test_normal_start():
    env = {"ALTA_MONEY": "0", "PATH": "x"}
    added = normal_start.apply(env)
    assert env["ALTA_MONEY"] == "0" and "ALTA_MONEY" not in added and "ALTA_SPAWNS" not in env
    assert normal_start.apply({"ALTA_NORMAL_START": "0"}) == []
    assert "PATH" not in normal_start.described(env) and "ALTA_MONEY=0" in normal_start.described(env)
    # The whole set, on this server: nothing of it is left out, and nothing waits for want of room in the messages.
    try:
        assert normal_start.apply() == list(normal_start.NORMAL)
        ds, _ = _server()
        with Lines() as log:
            ds._start_world_heartbeat(ADDR)
            t0 = ds.world_ready[ADDR][0]
            for n in range(1, 120):
                ds.send_world_heartbeats(now=t0 + n / 30)
        trouble = [m for level, m in log.lines if level >= logging.WARNING]
        if not (Path(__file__).parents[1] / "ds" / "world" / "animals.py").is_file():
            trouble = [m for m in trouble if "is left out" not in m]        # all items and the animals are later additions
        assert not trouble, trouble
        assert not ds.errors and not ds.world_errors
        assert log.having("backpack is entity")
        prod = ds.world_ready[ADDR][1]
        assert not prod._crowded, prod._crowded
        # More than one message is no fault: what does not fit goes with the next one (producer._fit).
        print("   ", len(prod.entities), "entities; all their data would take", prod.full_bits(), "bits, a message has", ds.WORLD_MESSAGE_BITS_MAX)
        assert ds.world.bag and ds.panels
        ds.close()
    finally:
        for name in normal_start.NORMAL:
            os.environ.pop(name, None)


def test_the_games_own_start():
    """ALTA_START_KIT=game: an empty backpack, bare hands that can take a weapon, a purse with nothing in it; and /testkit after that."""
    from ds.world import weapons
    from ds.world.commands import CASH
    from tests.test_trade_play import Started
    env = {"ALTA_START_KIT": "game", "ALTA_MONEY": "7"}
    normal_start.apply(env)
    assert env["ALTA_BAG"] == env["ALTA_WEAPON"] == "empty" and env["ALTA_MONEY"] == "7" and env["ALTA_COMBAT"] == "1"
    with Started(ALTA_START_KIT="game", ALTA_SPAWNS="", ALTA_WILDLIFE="0") as g:
        ds = g.server
        bag, purse = ds.world.bag, ds.panels.purse
        assert bag is not None and not bag.slots and purse.amounts[CASH] == 0.0
        assert isinstance(ds.body_anim, weapons.WeaponAnimation) and not ds.body_anim.slots and ds.body_anim.items
        kit = [i.partition("*") for i in normal_start.TEST_KIT.split(",")]
        said = ds.commands.answer("/testkit")
        assert said.startswith(f"The test gear is in your backpack: {len(kit)} kinds of things and 125 cash"), said
        g.play(seconds=2.0)
        carried = {}
        for _, key, count in bag.slots.values():
            carried[key] = carried.get(key, 0) + count
        assert carried == {{"axe": "axe_t1"}.get(k, k): float(n or 1) for k, _, n in kit} and purse.amounts[CASH] == 125.0, carried
        assert "out of your backpack" in ds.commands.answer("/equip axe")
        assert ds.commands.answer("/testkit now").startswith("Not done")
        for _ in range(3):                                  # until it is full: said, no fault
            said = ds.commands.answer("/testkit")
            g.play(seconds=1.0)
        assert "left out" in said and len(bag.slots) <= 30, said
        assert not ds.errors and not ds.world_errors


def test_play_switches_it_on():
    """ds.play's main() sets the normal values before the server is made, and not with ALTA_NORMAL_START=0."""
    import asyncio
    from ds import play
    real_run, real_argv, seen = play.run, sys.argv, []

    async def run(*_args, **_named):
        seen.append(normal_start.described())
        return 0

    try:
        play.run, sys.argv = run, ["play", "--no-game"]
        for bare in ("1", "0"):
            os.environ["ALTA_NORMAL_START"] = bare
            try:
                play.main()
            except SystemExit as ex:
                assert not ex.code
            for name in normal_start.NORMAL:
                os.environ.pop(name, None)
    finally:
        play.run, sys.argv = real_run, real_argv
        os.environ.pop("ALTA_NORMAL_START", None)
        asyncio.set_event_loop(None)
    assert "ALTA_LOOT=drops" in seen[0] and seen[1] == "ALTA_CHAT_MESSAGES=0, ALTA_NORMAL_START=0", seen


def test_console_sentences():
    say = console.describe_server
    assert say("[M3] Join from ('127.0.0.1', 5) -> JOINED: health 100 of 100 at 1,2,3") == \
        "The game joined: the player is in the world with 100 of 100 health"
    assert "120 seconds" in say("[M1] nothing heard from the game for 120 s: it is gone")
    assert say("[BAG] backpack is entity 60; slot 0: 3 stone (entity 61)").startswith("In the backpack: slot 0: 3 stone")
    assert say("[PANEL] inventory opened") == "The player's window: inventory opened"
    assert say("[PANEL] closed") == "The player's window: closed"
    assert say("[PANEL] map opened, character closed") == "The player's window: map opened"
    assert say("[PANEL] sent to the game: inventory") is None
    assert "command" in say("[M4] client call on channel 11: ServerScriptSlashCommandExec (217 parameter bits)")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all passed")
