"""The decode log (ds/decode_log.py): the stand-in game of test_rejoin.py and test_world_changes.py joins the real server,
which writes down what it gets and sends. All names, ids and tokens in here are made up.
Standalone: `python tests/test_decode_log.py`."""
import json
import logging
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests import test_rejoin as R, test_world_changes as W          # removes every ALTA_ variable
from tests.test_clicks import message as input_with_clicks, one_shot
from ds import console, decode_log as D
from ds.server import DSProtocol
from ds.unreal import actor, bunch, control
from ds.unreal.bitio import BitReader, BitWriter
from ds.world import producer as P

logging.getLogger("ds").setLevel(logging.INFO)               # as the launcher does
SECRETS = ("Zebulon Quartz", "tok-1f2e3d4c", "0002aabbccddeeff", "meet me at the mill", "Prudence Ashdown")


class Server(D.Decoded, DSProtocol):
    pass


def new_server(folder=None):
    server = Server(log_level="off")
    server.transport = R.Transport()
    server.handshake.secret = bytes(64)
    if folder is not None:
        server.start_decode(folder)
    return server


def having(frame, packet):
    """The same input message of a game that has worked on the world message of this frame."""
    r, w = BitReader(*packet), BitWriter()
    bunch.read_serialize_int_packed(r)
    bunch.write_serialize_int_packed(w, frame)
    for _ in range(r.bits_left):
        w.write_bit(r.read_bit())
    return w.to_bytes(), w.num_bits


class World(W.World):
    """The world of test_world_changes, with a server that writes down what happens."""

    def __init__(self, clock, folder, **more):
        old, W.new_server = W.new_server, lambda: new_server(folder)
        try:
            super().__init__(clock, **more)
        finally:
            W.new_server = old


def read(folder, name):
    lines = [json.loads(line) for f in sorted(Path(folder).glob(f"{name}*.jsonl")) if f.name.split(".")[0] == name
             for line in f.read_text(encoding="utf-8").splitlines()]
    assert lines and "started" in lines[0], name
    return [r for r in lines if "started" not in r]


def test_a_run_from_the_join_to_a_key():
    with tempfile.TemporaryDirectory() as t, R.Clock() as clock:
        w = World(clock, t)
        w.ticks(1.0)
        w.tick(False, R.I_KEY)
        w.ticks(0.5)
        summary = w.server.end_decode()
        got, sent, actions, there = (read(t, n) for n in ("received", "sent", "actions", "entities"))
        kinds = [r["kind"] for r in got]
        assert kinds[:5] == ["Hello", "Login", "Join", "ServerBegunPlay", "ServerPlayerWorldReady"], kinds[:6]
        assert set(kinds[5:]) == {"input"} and len(kinds) == w.server.input_tracker.decoded + 5
        assert not any(r.get("left") or r.get("problem") for r in got)
        begun = got[3]
        assert begun["args"]["InNetIdDictionaryHash"] == f"{actor.ALTA_ADIC_HASH:08x}" and begun["args"]["InAltaUserNameOverride"] == "<text, 6 characters>"
        by_number = {r["n"]: r for r in sent if "n" in r}
        assert [by_number[n]["kind"] for n in begun["sent"]] == ["ClientSendGameParams"]
        params = by_number[begun["sent"][0]]
        assert params["because"] == begun["n"] and params["args"]["Params"]["Seed"] == actor.REAL_SESSION_SEED and "left" not in params
        assert [r["kind"] for r in sent[:4]] == ["Challenge", "Welcome", "new actor", "new actor"]
        press = next(r for r in actions if "press" in r)
        assert press["press"] == ["Inventory"] and press["keys"] == ["I"]
        handled = got[press["received"] - 1]
        assert handled["keys"] == ["Inventory"] and any("inventory opened" in d for d in handled["did"]), handled
        worlds = [r for r in sent if r.get("kind") == "world"]
        assert len(worlds) == w.server.heartbeats_sent and all(r["packets"] >= 1 and r["bytes"] > 20 for r in worlds)
        body = next(s for s in worlds[0]["scripts"] if s["entity"] == 3)
        assert body["mode"] == "Simulated" and {"DR_PlayerBody", "DR_PlayerBody_HUD"} <= {c["script"] for c in body["changed"]}
        # What the key changed: the HUD's script, by the name of its variable, and nothing that was as before.
        after = next(r for r in worlds if r["t"] >= press["t"] and any(s["entity"] == 3 for s in r.get("scripts", ())))
        change = {c["script"]: c for s in after["scripts"] if s["entity"] == 3 for c in s["changed"]}
        assert "VisiblePanels" in change["DR_PlayerBody_HUD"]["values"], change
        assert not any(c.get("new") for name, c in change.items() if name == "DR_PlayerBody")
        assert any(r.get("answer_to") == after["n"] and r["arrived"] for r in sent)
        assert {1, 3} <= {e["id"] for e in there[0]["changed"]} and there[0]["in the world"] == len(w.prod.entities)
        assert any("DR_PlayerBody" in line for line in summary) and not w.server.decode
        assert "error in the log" not in "\n".join(summary), summary[-3:]
        assert Path(t, "decode_summary.txt").read_text(encoding="utf-8").count("ServerBegunPlay") == 1


def test_the_log_says_what_is_on_the_wire():
    """The scripts, their branch bits and which entities, as a reader finds them in the bits."""
    with tempfile.TemporaryDirectory() as t, R.Clock() as clock:
        made, old = [], P.WorldStateProducer.finish_record
        P.WorldStateProducer.finish_record = staticmethod(lambda e, rec, ds: (made.append((e.entity_id, ds)), old(e, rec, ds))[1])
        try:
            w = World(clock, t)
            w.ticks(0.3)
        finally:
            P.WorldStateProducer.finish_record = staticmethod(old)
        w.server.end_decode()
        first = next(r for r in read(t, "sent") if r.get("kind") == "world")
        assert first["entities"] == len(w.prod.entities)
        told = {s["entity"]: s for s in first["scripts"]}
        carried = {i: ds for i, ds in made[:first["entities"]] if ds is not None}
        assert set(told) == set(carried) and {1, 3} <= set(told)
        names, read_back = D.Names(), 0
        for entity, ds in carried.items():
            r = BitReader(ds.to_bytes(), ds.num_bits)
            assert r.read_bit() == 1 and D.MODES[r.read_bits(2)] == told[entity]["mode"]
            r = BitReader(ds.to_bytes(), ds.num_bits)
            r.read_bit()
            try:
                wire = P.decode_ds_data(r)
            except P.BucketPayloadUnknown:                   # the reader of the tests knows few kinds of variables
                continue
            read_back += 1
            assert [names.script(i["script"]) for i in wire["instances"]] == [c["script"] for c in told[entity]["changed"]]
            for i, c in zip(wire["instances"], told[entity]["changed"]):
                assert names.bits(i["script"], i.get("branch_value", 0)) == c.get("on", []), c
        print(f"     {read_back} of {len(carried)} entities could be read back")


def test_lost_messages():
    with tempfile.TemporaryDirectory() as t, R.Clock() as clock:
        w = World(clock, t, lost=3)
        w.ticks(1.0)
        summary = "\n".join(w.server.end_decode())
        sent = read(t, "sent")
        lost = [r["answer_to"] for r in sent if r.get("arrived") is False]
        first = next(r for r in sent if r.get("kind") == "world")
        assert first["n"] in lost and first["scripts"]
        again = [r for r in sent if r.get("kind") == "world" and r["n"] > first["n"] and any(s["entity"] == 3 for s in r.get("scripts", ()))]
        assert again and any(r.get("answer_to") == again[-1]["n"] and r["arrived"] for r in sent)
        assert f"{len(lost)} lost" in summary and "never arrived since" not in summary, summary


def test_what_the_game_has_worked_on():
    """The stand-in game always names frame 1; the change after the key is in a later one."""
    with tempfile.TemporaryDirectory() as t, R.Clock() as clock:
        w = World(clock, t)
        w.ticks(1.0)
        w.tick(False, R.I_KEY)
        w.ticks(0.5)
        time.sleep(0.3)                                      # until the log's thread has written what is there
        assert "new: 1 worked on by the game, 1 that arrived" in "\n".join(w.server.decode.summary())
        change = [r for r in read(t, "sent") if r.get("kind") == "world" and "scripts" in r][-1]
        w.game.say(*having(change["frame"], R.input_packet(w.frame + 1)), channel=3, name="AltaNetwork", index=None, reliable=False)
        assert "new: 2 worked on by the game, 0 that arrived" in "\n".join(w.server.end_decode())
        assert [r["taken_in"] for r in read(t, "sent") if "taken_in" in r][-1] == change["n"]


def login():
    w = BitWriter()
    w.write_bits(control.NMT_Login, 8)
    control.write_fstring(w, "")
    control.write_fstring(w, f"127.0.0.1?Name={SECRETS[0]}?EncryptionToken={SECRETS[1]}")
    return w.to_bytes(), w.num_bits


def begun_play():
    p = BitWriter()
    for text in (SECRETS[2], SECRETS[4]):
        p.write_bit(1)
        bunch._write_fstring(p, text)
    p.write_bit(1)
    p.write_uint32(actor.ALTA_ADIC_HASH)
    p.write_bit(0)
    p.write_bit(1)
    bunch._write_fstring(p, json.dumps({"Data": {"CharacterName": SECRETS[4], "AccountId": SECRETS[2]}}))
    p.write_bit(0)
    return actor.build_server_call(117, p.num_bits, p.to_bytes())


def chat():
    p = BitWriter()
    for text in ("Global", SECRETS[3]):
        p.write_bit(1)
        bunch._write_fstring(p, text)
    return actor.build_server_call(140, p.num_bits, p.to_bytes(), index_bits=8)


def test_nothing_private_is_written():
    with tempfile.TemporaryDirectory() as t, R.Clock() as clock:
        server = new_server(t)
        game = R.Game(server, 50001).connect()
        for m in (R._hello_bits(), login(), R._join_bits()):
            game.say(*m)
        game.call(*begun_play())
        game.call(*R.WORLD_READY)
        R.play_a_while(server, game, clock, 26, seconds=0.2)
        game.call(*chat())
        at = {"Data": {"EntityId": 3, "InstanceId": 10, "NodeIndex": 10}}
        server.decode.put("shot", 9, {"Id": 1, "Frame": {"Value": 60}, "UserWidgetInputs": [
            {"NodeId": at, "PulseName": "OnMessageSent", "Parameters": [SECRETS[3]]}], "ClientOnlyExitInputs": [
            {"SourceNodeId": at, "LinkIndex": 2, "Data": {"Type": "00", "Name": "_+Window+OutLink0", "Value": {"Out": {
                "Type": "01", "Name": "STU_Rename", "Value": {"To": SECRETS[3], "Slot": 4}}}}}]})
        logging.getLogger("ds.server").warning("[TEST] something about %s and %s", SECRETS[4], SECRETS[2])
        server.note_error("a test", ValueError(f"{SECRETS[4]} is not a number"))
        server.end_decode()
        assert any(r["kind"] == "ServerSendChatMessage" and r["args"]["Message"] == f"<text, {len(SECRETS[3])} characters>"
                   for r in read(t, "received"))
        assert any("[TEST] something about <private> and <private>" == r.get("server") for r in read(t, "actions"))
        rename = next(r for r in read(t, "actions") if r.get("what") == "Rename")
        assert rename["value"] == {"To": "<text, 19 characters>", "Slot": 4} and rename["exit"] == 2
        for name in ("received.jsonl", "sent.jsonl", "actions.jsonl", "entities.jsonl", "decode_summary.txt"):
            text = Path(t, name).read_text(encoding="utf-8")
            for secret in SECRETS:
                assert secret not in text, (name, secret)


def test_a_name_in_a_line_about_the_message_that_tells_it():
    """The server's words while it handles Login and ServerBegunPlay come before the log has read the names in them."""
    class Talking(Server):
        def _drive_control(self, *args):
            logging.getLogger("ds.server").info("[TEST] login of %s with %s", SECRETS[0], SECRETS[1])
            return super()._drive_control(*args)

        def _drive_actor_channel(self, *args):
            logging.getLogger("ds.server").info("[TEST] play of %s, %s", SECRETS[4], SECRETS[2])
            self._note_unknown(f"test {SECRETS[4]}", f"a value of {SECRETS[2]}")
            return super()._drive_actor_channel(*args)

    with tempfile.TemporaryDirectory() as t, R.Clock():
        old, globals()["Server"] = Server, Talking
        try:
            server = new_server(t)
        finally:
            globals()["Server"] = old
        game = R.Game(server, 50001).connect()
        for m in (R._hello_bits(), login(), R._join_bits()):
            game.say(*m)
        game.call(*begun_play())
        server.end_decode()
        lines = [r["server"] for r in read(t, "actions") if "[TEST]" in r.get("server", "")]
        assert "[TEST] login of <private> with <private>" in lines and "[TEST] play of <private>, <private>" in lines, len(lines)
        assert "test <private>" in Path(t, "decode_summary.txt").read_text(encoding="utf-8")


def test_only_what_is_new_and_whose_work_it_is():
    """A call the server sends on its own is not the work of the last message of the game; the money list, which goes along
    every time, is told once; nothing moves before it is there (the barrel comes after a second)."""
    with tempfile.TemporaryDirectory() as t, R.Clock() as clock:
        w = World(clock, t, ALTA_MONEY="125", ALTA_SPAWNS="barrel@500,0~1-3|stone+@300,0")
        w.ticks(1.0)
        server, notes = w.server, w.server.decode
        assert not notes.handling
        before = notes.received
        server._send_bunch(w.game.addr, b"\x01", 8, ch_index=11, name="Actor", name_index=None)
        alone = notes.out
        w.tick(False, R.I_KEY)
        w.ticks(1.0)
        summary = server.end_decode()
        assert notes.received > before and not any(alone in r.get("sent", ()) for r in read(t, "received"))
        sent = [r for r in read(t, "sent") if r.get("kind") == "world"]
        told = [c for r in sent for s in r.get("scripts", ()) for c in s["changed"] if "notes of states" in c]
        assert len(told) == 1, told
        assert any("moved" in r for r in sent)
        there = set()
        for r in sent:
            there |= set(r.get("new", ()))
            assert {int(i) for i in r.get("moved", {})} <= there, r["n"]
        assert "error in the log" not in "\n".join(summary) and "the decode log, a world message" not in "\n".join(summary)


def test_the_summary_is_there_when_the_game_leaves():
    """The server's window is often just closed: then there is no end at which it could be written."""
    with tempfile.TemporaryDirectory() as t, R.Clock() as clock:
        w = World(clock, t)
        w.ticks(0.5)
        time.sleep(0.3)                                      # past the first summary
        w.game.say(b"", 0, close=True)
        time.sleep(0.4)
        text = Path(t, "decode_summary.txt").read_text(encoding="utf-8")
        w.server.end_decode()
        assert "goodbye" in text, text[:80]


def test_the_home_folder_is_not_written():
    """Its name is the player's Windows name, and paths are logged before the game has told any name (seen in a run)."""
    home = str(Path.home())
    with tempfile.TemporaryDirectory() as t, R.Clock() as clock:
        server = new_server(t)
        for path in (home + r"\logs\a.jsonl", repr(home + r"\logs\a.jsonl"), Path.home().as_posix() + "/logs/a.jsonl", home.lower()):
            logging.getLogger("ds.server").info("[TEST] wire log: %s", path)
        server.note_error("a test", OSError(2, "No such file", home + r"\logs\a.jsonl"))
        server.end_decode()
        lines = [r["server"] for r in read(t, "actions") if "wire log" in r.get("server", "")]
        assert len(lines) == 4 and all("~" in line for line in lines), len(lines)
        written = sorted(p.name for p in Path(t).iterdir())
        assert {"actions.jsonl", "decode_summary.txt"} <= set(written), written
        for name in written:
            assert Path.home().name.lower() not in Path(t, name).read_text(encoding="utf-8").lower(), name


def test_clicks_have_names():
    with tempfile.TemporaryDirectory() as t, R.Clock() as clock:
        w = World(clock, t)
        w.ticks(0.3)
        w.game.say(*input_with_clicks(90, (), [one_shot(1, 90, (3, 4, 77, "Character")), one_shot(2, 90, action=True)]),
                   channel=3, name="AltaNetwork", index=None, reliable=False)
        w.server.end_decode()
        clicks = [r for r in read(t, "actions") if "click" in r]
        assert [c["what"] for c in clicks][0] == "Character" and len(clicks) == 2, clicks
        assert clicks[0]["on"].startswith("entity 3, DR_PlayerBody_HUD (4), state 77 Widget W_NavBar"), clicks[0]


def test_the_game_gets_the_same_bytes():
    """With the log on and without it."""
    out = []
    for on in (False, True):
        with tempfile.TemporaryDirectory() as t, R.Clock() as clock:
            server = new_server(t if on else None)
            assert bool(server.decode) is on
            game = R.second_game(server, clock, 50002)
            out.append(server.transport.to(game.addr))
            server.end_decode()
    assert len(out[0]) > 60 and out[0] == out[1]


def test_off_writes_nothing():
    os.environ["ALTA_DECODE"] = "off"
    try:
        with tempfile.TemporaryDirectory() as t, R.Clock() as clock:
            server = new_server(t)
            R.Game(server, 50001).join()
            assert server.decode is None and server.end_decode() == []
            assert not [f for f in os.listdir(t) if f.startswith(("received", "sent", "actions", "entities", "decode"))]
    finally:
        del os.environ["ALTA_DECODE"]


def test_the_story():
    """tools/story.py: a key, what the server did, what it sent, and that it arrived; also from an older run's lines."""
    from tools import story
    with tempfile.TemporaryDirectory() as t, R.Clock() as clock:
        w = World(clock, t)
        w.ticks(1.0)
        w.tick(False, R.I_KEY)
        w.ticks(0.5)
        w.server.end_decode()
        began, events, answers = story.from_decode_log(Path(t))
        assert began == 1000.0
        rows = [" -> ".join(steps) for _, steps in story.stories(events, answers)]
        row = next(r for r in rows if r.startswith("I pressed"))
        steps = ("I pressed (Inventory)", "panel: inventory opened", "DR_PlayerBody_HUD (", "VisiblePanels", "it reached the game after")
        at = [row.find(s) for s in steps]
        assert -1 not in at and at == sorted(at), row
        assert rows[0].startswith("a new game connects")
    with tempfile.TemporaryDirectory(prefix="respond-20261222-100000") as t:
        Path(t, "events.txt").write_text(
            "10:00:01.000 RX #1 from=x bytes=3\n10:00:02.000 ds.server: [M1] handshake\n"
            "10:00:05.500 ds.server: [INPUT] decoded: frame 9, buttons 27 (Inventory), throttle x+0 y+0 z+0, look\n"
            "10:00:05.501 ds.panels: [PANEL] inventory opened\n10:00:09.000 ds.server: [CLICK] 1 (frame 40): Close on entity 3\n")
        _, events, answers = story.from_events_txt(Path(t))
        rows = [(at, " -> ".join(steps)) for at, steps in story.stories(events, answers)]
        assert rows == [(3.5, "Inventory pressed -> panel: inventory opened"), (7.0, "click 1 (frame 40): Close on entity 3")], rows


def test_full_files_are_put_aside():
    with tempfile.TemporaryDirectory() as t:
        part = D.Part(Path(t), "sent", 2000, {"started": 0})
        for n in range(400):
            part.add({"n": n, "text": "x" * 40})
            part.flush()
        part.close()
        names = sorted(p.name for p in Path(t).iterdir())
        assert "sent.1.jsonl" in names and "sent.jsonl" in names and "sent.2.jsonl" not in names, names
        assert len(names) <= D.KEEP_PARTS + 2 and part.dropped > 3
        assert json.loads(Path(t, "sent.1.jsonl").read_text().splitlines()[1])["n"] == 0
        assert '"n":399' in Path(t, "sent.jsonl").read_text()


def test_a_full_queue_drops_lines_and_says_so():
    with tempfile.TemporaryDirectory() as t:
        old, D.MOST_WAITING = D.MOST_WAITING, 5
        try:
            log = D.DecodeLog(t)
            log.thread.join(0.0)
            for _ in range(500):
                log.put("line", 0, "INFO", "x")
            log.close()
            assert log.dropped and f"{log.dropped} left out" in "\n".join(log.summary())
        finally:
            D.MOST_WAITING = old


def test_without_the_table_there_are_numbers():
    names = D.Names("no such file")
    assert names.script(279) == "script 279" and names.state(279, 4) == "4" and names.bits(279, 5) == ["bit 0", "bit 2"]
    assert names.variable(279, 2, 3) == "variable 3" and names.asset(9) == "asset 9"


def test_the_table():
    names = D.Names()
    assert names.script(279) == "DR_PlayerBody_HUD" and names.variable(279, 2, 3) == "VisiblePanels"
    assert names.bits(279, 1 << 60) == [names.state(279, 32)]
    assert names.state(279, 32).startswith("32 Condition Self().IControllable")      # as the running game's own tree has it
    layouts = json.loads((D.NAMES_FILE.parent / "script_state.json").read_text())
    values = json.loads((D.NAMES_FILE.parent / "script_values.json").read_text())
    checked = 0
    for key, e in values.items():
        row = names.scripts.get(e["netid"])
        if row and row["bits"] and key in layouts:
            assert max(b[0] + b[1] for b in row["bits"]) <= layouts[key]["branch_bits"][2], (e["script"], "bits past the end")
            assert all(0 <= b[2] < len(row["states"]) for b in row["bits"]), e["script"]
            checked += 1
    assert checked > 500, checked


def test_the_launcher():
    """ds.play's server writes the log without being asked, and its summary at the end."""
    from ds import play
    with tempfile.TemporaryDirectory() as t:
        server = play.RecordingDS(Path(t), Path(t) / "capture")
        server.transport = R.Transport()
        R.Game(server, 50001).join()
        lines = server.end_decode()
        server.close()
        assert any("ServerPlayerWorldReady" in line for line in lines) and Path(t, "decode_summary.txt").exists()
        assert [r["kind"] for r in read(t, "received")][-1] == "ServerPlayerWorldReady"
    assert "LogDeclareRecipe Verbose" in play.log_arg("scripts") and "LogCommonUI" in play.log_arg("ui")
    assert play.log_arg("trace") == play.log_arg(True) == f'-LogCmds="{play.LOG_CMDS}{play.TRACE_CMDS}" ' and play.log_arg("off") == ""


def test_the_console_stays_calm():
    said, old = [], console.say
    console.say = said.append
    try:
        c = console.FriendlyConsole()
        for text in ("frame 2, buttons none, throttle x+0 y+0 z+0, look pitch +0.0 yaw +0.0",
                     "frame 9, buttons none, throttle x+0 y+0 z+0, look pitch +0.0 yaw +7.0",
                     "frame 12, buttons 27 (Inventory), throttle x+0 y+0 z+0, look pitch +0.0 yaw +7.0",
                     "frame 14, buttons none, throttle x+0 y+0 z+0, look pitch +0.0 yaw +9.0"):
            c.emit(logging.LogRecord("ds.server", logging.INFO, "", 0, "[INPUT] decoded: " + text, (), None))
    finally:
        console.say = old
    assert len(said) == 3 and "Inventory" in said[1], said


if __name__ == "__main__":
    only = sys.argv[1] if len(sys.argv) > 1 else "test_"
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn) and only in name:
            began = time.perf_counter()
            try:
                fn()
                print(f"ok   {name}  {time.perf_counter() - began:.1f} s")
            except Exception as ex:                          # noqa: BLE001 - show every one that fails
                failed += 1
                import traceback
                at = traceback.extract_tb(ex.__traceback__)[-1]
                print("FAIL", name, "-", type(ex).__name__, f"{Path(at.filename).name}:{at.lineno}", str(ex)[:500])
    print("all passed" if not failed else f"{failed} failed")
    sys.exit(bool(failed))
