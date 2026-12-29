"""The character's look over a new saved game (ds/world/kept_look.py, join_db.look; swarm 18, the default man of 28 December 2026).
With the real server and the test game of tests/test_rejoin.py, made-up records in a temporary folder: never the game's own file,
never the owner's saved game.   python tests/test_kept_look.py [part of a name]"""
import json
import logging
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tests.test_rejoin as R  # noqa: E402 - clears every ALTA_ setting
from tests.test_rejoin import Clock, Game, new_server, play_a_while  # noqa: E402

from ds import join_db, normal_start  # noqa: E402
from ds.world import animals, body_report, kept_look, looks, persistence as P, producer, sim  # noqa: E402
from tests.support import run  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FOLDER = Path(tempfile.mkdtemp(prefix="kept-look-"))
logging.getLogger().setLevel(logging.CRITICAL)
P.AGAIN, P.AT_THE_END = 0.02, 0.3
_UI = "/Game/Alta/UI/Widgets/Character/"
# A look that is not the default man's. Each name is READ in the game's scripts (all_STUI.txt) and picked here: no character's look was read for it.
LOOK = {"Head": looks._asset(_UI + "Heads/STUI_CharacterHead_Knox"),
        "SkinTone": looks._asset(_UI + "SkinTones/STUI_CharacterSkinTone_5"),
        "Hair": looks.DEFAULT_LOOK["Hair"], "HairColor": looks.DEFAULT_LOOK["HairColor"],
        "FacialHair_Beard": looks.DEFAULT_LOOK["FacialHair_Beard"], "FacialHair_Mustache": looks.DEFAULT_LOOK["FacialHair_Mustache"]}
OTHER = dict(LOOK, Head=looks._asset(_UI + "Heads/STUI_CharacterHead_Rosa"))


def session(look=None, name=""):
    """The session text of a join: after Character Create with a look and a name, by Enter World with neither (READ, DR_MainMenu)."""
    members = {"$type": "DeclareStruct'/Game/Alta/Gameplay/Player/STU_PlayerLookSettings.STU_PlayerLookSettings'",
               **{k: "None" for k in ("Head", "SkinTone", "Hair", "FacialHair", "HairColor", "Gender", "FacialHair_Beard",
                                      "FacialHair_Mustache")}, **(look or {})}
    return json.dumps({"Data": {"DesiredName": name, "LookSettings": {"Value": {"Data": members}}}})


def games_file(folder, records, last, name="STUI_Key_ServerJoinDB.json"):
    """The game's list of characters as the game writes it (PLAYER_PERSISTENCE.md): `records` is [(server, look or None)]."""
    pairs = []
    for server, look in records:
        members = {"$type": "DeclareStruct'/Game/Alta/Gameplay/Player/STU_PlayerLookSettings.STU_PlayerLookSettings'",
                   **{k: "None" for k in ("Head", "SkinTone", "Hair", "FacialHair", "HairColor", "Gender", "FacialHair_Beard",
                                          "FacialHair_Mustache")}, **(look or {})}
        record = {"$type": "STU_ServerJoinRecord", "ServerId": server, "LastConnected": "", "CharacterName": "Test Rider",
                  "CharacterTier": "", "LookSettings": {"$type": "Alta::FDSStruct", "Data": members}, "Apparel": [],
                  "CharacterConfirmed": True}
        pairs += [server, {"$type": "Alta::FDSPropertyGenericValue", "Data": ["TUniquePtr<...>", {
            "$type": "TWrapper", "Field": {"$type": "Alta::FDSStruct", "Data": record}}]}]
    db = {"JoinRecords": pairs, "LastNameUsed": "Test Rider", "LastServerIdJoined": last, "FavoriteServerIds": []}
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(db, indent="\t").replace("\n", "\r\n").encode("utf-8"))
    return path


def start_switches() -> dict:
    """What run_server.bat sets, in its order (round2 calls never_sent at its end; swarm17 is the last), without the saved game."""
    found = {}
    for name in ("base", "swarm13", "swarm14", "swarm15", "round2", "never_sent", "playtest", "swarm17"):
        text = (ROOT / "switches" / f"{name}_switches.bat").read_text(encoding="utf-8", errors="replace")
        found.update(re.findall(r'(?m)^\s*set "(ALTA_\w+)=([^"]*)"', text))
    assert found["ALTA_KEEP_LOOK"] == "1", "the owner plays with the look kept"
    return {k: v for k, v in found.items() if k not in ("ALTA_SAVE", "ALTA_GAME_EXE", "ALTA_DATA") and "%" not in v}


class One:
    """A server with its saved game and the test game in it, as tests/test_open_faults.py has it. `said`: the session text of the
    join (None: the test game's own, which has no look). `games`: the game's list of characters, as only ds.play gives a server."""

    def __init__(self, name, clock, games=None, save=True, **more):
        for k in [k for k in os.environ if k.startswith("ALTA_")]:
            del os.environ[k]
        self.path = str(FOLDER / f"{name}.json")
        os.environ.update({"ALTA_WILDLIFE": "0", "ALTA_KEEP_LOOK": "1", **more, "ALTA_SAVE": self.path if save else "0"})
        normal_start.apply()
        producer.ANNOUNCED.clear()
        animals.own_time.__init__()
        self.clock, self.port, self.bodies = clock, 50000, []
        self.s = new_server()
        self.s.keeper = P.from_env(self.s)
        self.s.body_tracker.heights = self.s.world.heights = body_report.HeightMap(FOLDER / f"h{id(self)}.json")
        if games is not None:
            self.s.join_db_file = games

    def join(self, said=None, seconds=1.0):
        """A join, as Game.enter() makes it. `said`: the session text of ServerBegunPlay; it is set on the server after the test
        game's own short call, since the real one comes in two pieces (project-status/03-player/BEGUN_PLAY_CAPTURE.md).
        -> the look the body was sent at this join: {member: number in the game's dictionary}."""
        real, self.bodies = producer.encode_ds_data, []

        def data(instances, mode, *args, **kw):
            for _i, net, state in instances:
                if net == looks.BODY_SCRIPT and looks.LOOK_VARIABLE in (state.get("var_values") or {}):
                    self.bodies.append(dict(state["var_values"][looks.LOOK_VARIABLE].assets))
            return real(instances, mode, *args, **kw)

        producer.encode_ds_data = data
        try:
            self.port += 1
            self.game = Game(self.s, self.port).connect()
            for message in (R._hello_bits(), R._login_bits(), R._join_bits()):
                self.game.say(*message)
            self.game.call(*R.begun_play_call())
            if said is not None:
                self.s.begun_play.session_json = said
            self.game.call(*R.WORLD_READY)
            play_a_while(self.s, self.game, self.clock, 26, seconds=seconds)
        finally:
            producer.encode_ds_data = real
        assert self.bodies, "the body's own data went out with a look in it"
        members = looks.load_type()["members"]
        return {members[i]: number for i, number in self.bodies[0].items()}

    def leave(self):
        self.game.leave()
        if self.s.keeper is not None and self.s.keeper.thread:
            self.s.keeper.thread.join(5.0)

    look_file = property(lambda self: kept_look.file_of(self.s))


def numbers(look: dict) -> dict:
    return {k: sim.name_to_netid(v) for k, v in look.items()}


# --- the game's own record --------------------------------------------------------------------------------------------------
def test_the_games_record_of_the_last_server():
    with tempfile.TemporaryDirectory() as d:
        path = games_file(d, [("aaa", OTHER), ("bbb", LOOK)], last="bbb")
        before = path.read_bytes()
        assert join_db.look(path) == LOOK, "the look of the server joined last: paths only, no $type and no 'None'"
        assert join_db.look(games_file(d, [("aaa", OTHER), ("bbb", LOOK)], last="aaa", name="a.json")) == OTHER
        assert join_db.look(games_file(d, [("aaa", OTHER)], last="", name="b.json")) == {}, "no server was joined yet"
        assert join_db.look(games_file(d, [("aaa", OTHER)], last="zzz", name="c.json")) == {}, "no record of that server"
        assert join_db.look(games_file(d, [("aaa", None)], last="aaa", name="e.json")) == {}, "a record without a look"
        assert path.read_bytes() == before and sorted(os.listdir(d)) == ["STUI_Key_ServerJoinDB.json", "a.json", "b.json", "c.json", "e.json"]
        assert join_db.look(Path(d) / "none.json") == {}
        for n, bad in enumerate(("", "not json", "[]", '{"JoinRecords": 5, "LastServerIdJoined": "aaa"}',
                                 '{"JoinRecords": ["aaa", {"Data": []}, "aaa", 7], "LastServerIdJoined": "aaa"}',
                                 '{"JoinRecords": ["aaa", {"Data": [0, {"Field": {"Data": {"ServerId": "aaa", "LookSettings": 3}}}]}], '
                                 '"LastServerIdJoined": "aaa"}')):
            (Path(d) / f"bad{n}.json").write_text(bad, encoding="utf-8")
            assert join_db.look(Path(d) / f"bad{n}.json") == {}, bad


# --- the fault of 28 December: a new saved game had no look, and the join by Enter World brings none ---------------------------------
def test_a_new_saved_game_keeps_the_look():
    assert all(n is not None for n in numbers({**LOOK, **OTHER, **looks.DEFAULT_LOOK}).values()), "the test's looks are the game's"
    with Clock() as clock:
        v = One("anew", clock)
        v.join()
        v.s.begun_play.session_json = session(LOOK, "Test Rider")              # as if this join came from Character Create
        kept_look.joined(v.s)
        v.leave()
        assert kept_look.read(v.look_file) == LOOK and v.look_file.name == "kept_look.anew.json"
        assert "Test Rider" not in v.look_file.read_text(encoding="utf-8") and "Test Rider" not in Path(v.path).read_text()
        for name in os.listdir(FOLDER):                                        # a new saved game: the old one is moved away, as on 27 December
            if name.startswith("anew.json"):
                os.remove(FOLDER / name)
        w = One("anew", clock)
        assert w.s.keeper.noted is None, "nobody is in the saved game yet"
        assert w.join(session()) == numbers(LOOK), "Enter World brings no look: the body is the player's own, not the default man"
        assert kept_look.found(w.s) == (LOOK, "file")
        w.leave()
        x = One("anew", clock, ALTA_KEEP_LOOK="0")
        assert x.join(session()) == numbers(looks.DEFAULT_LOOK), "without the switch: the default man, as before"


def test_a_look_that_a_join_brings_counts_and_is_kept():
    with Clock() as clock:
        v = One("brings", clock)
        assert v.join(session(LOOK, "Test Rider")) == numbers(LOOK)
        assert kept_look.found(v.s) == (LOOK, "join") and kept_look.read(v.look_file) == LOOK
        v.leave()
        w = One("brings", clock)
        assert w.join(session(OTHER, "Test Rider")) == numbers(OTHER), "a new character from Character Create"
        assert kept_look.read(w.look_file) == OTHER
        w.leave()
        x = One("brings", clock)
        assert x.join(session()) == numbers(OTHER) and kept_look.found(x.s)[1] == "file"
        assert not [n for n in os.listdir(FOLDER) if n.endswith(".part")]


def test_start_over_leaves_the_look():
    with Clock() as clock:
        v = One("over", clock)
        assert v.join(session(LOOK, "Test Rider")) == numbers(LOOK)
        play_a_while(v.s, v.game, clock, 60, seconds=1.0)
        assert "Done at the next start" in v.s._command("/startover character yes")
        v.leave()
        assert P.read(v.path)[1]["progression"]["parts"]["look"] == LOOK, "the saved game had it, as before"
        w = One("over", clock)                                                 # the start of the server after /startover
        assert w.s.keeper.noted is None and "look" not in w.s.keeper.data["progression"]["parts"], "the new character's saved game has none"
        assert w.join(session()) == numbers(LOOK), "a new character of the server is still the game's same character"
        assert kept_look.found(w.s)[1] == "file" and not w.s.errors
        w.leave()


# --- the look of the game's own record, for a saved game that has none -----------------------------------------------------------
def test_the_games_record_fills_a_saved_game_without_a_look():
    with Clock() as clock, tempfile.TemporaryDirectory() as d:
        games = games_file(d, [("aaa", OTHER), ("bbb", LOOK)], last="bbb")
        before = games.read_bytes()
        v = One("record", clock, games=games)
        assert v.join(session()) == numbers(LOOK), "the look of the character the game's menu holds"
        assert kept_look.found(v.s) == (LOOK, "game") and kept_look.read(v.look_file) == LOOK, "and it is kept from now on"
        v.leave()
        assert games.read_bytes() == before, "the game's file is only read"
        games_file(d, [("aaa", OTHER), ("bbb", LOOK)], last="aaa")              # the game joined another server since
        w = One("record", clock, games=games)
        assert w.join(session()) == numbers(LOOK) and kept_look.found(w.s)[1] == "file", "the server's own file comes first"
        w.leave()
        os.remove(w.look_file)                                                 # a saved game from before 28 December: the look in it
        x = One("record", clock, games=games)
        assert x.join(session()) == numbers(LOOK) and kept_look.found(x.s)[1] == "save"
        assert kept_look.read(x.look_file) == LOOK
        x.leave()


def test_whose_record_it_is():
    with Clock() as clock, tempfile.TemporaryDirectory() as d:
        games = games_file(d, [("bbb", LOOK)], last="bbb")
        v = One("hidden", clock, games=games, save=False)
        assert v.join(session()) == numbers(looks.DEFAULT_LOOK), "a run without a saved game is never the owner's character"
        assert v.look_file is None and not [n for n in os.listdir(FOLDER) if n.startswith("kept_look.hidden")]
        v.leave()
        w = One("off", clock, games=games, ALTA_KEEP_LOOK="0")
        assert w.join(session()) == numbers(looks.DEFAULT_LOOK) and not w.look_file.exists(), "without the switch nothing is read or kept"
        w.leave()
        first = NS(keeper=NS(path=str(FOLDER / "a.json"), data={}), join_db_file=games, begun_play=None)
        second = NS(keeper=NS(path=str(FOLDER / "two" / "a.json"), data={}), join_db_file=games, begun_play=None)
        first.front = second.front = NS(first=first, second=second)
        os.environ["ALTA_KEEP_LOOK"] = "1"
        assert kept_look.found(first) == (LOOK, "game") and kept_look.found(second) == ({}, ""), "a second player's game is another one"
        nobody = One("nobody", clock, games=Path(d) / "none.json")
        assert nobody.join(session()) == numbers(looks.DEFAULT_LOOK) and not nobody.look_file.exists(), "no record, no look: the default man"


def test_a_look_file_that_is_broken():
    with Clock() as clock:
        v = One("broken", clock)
        v.look_file.write_text("{ not json", encoding="utf-8")
        assert v.join(session()) == numbers(looks.DEFAULT_LOOK) and v.look_file.read_text(encoding="utf-8") == "{ not json"
        v.leave()
        v.look_file.write_text(json.dumps({"look": {"Head": 5, "Hair": "C:/x", "SkinTone": LOOK["SkinTone"]}}), encoding="utf-8")
        w = One("broken", clock)
        assert w.join(session()) == numbers(looks.DEFAULT_LOOK), "only names of the game's own files count, and a look needs a head"
        assert not kept_look.write(w.look_file, {"Hair": LOOK["Hair"]}), "no head, no look"
        assert not kept_look.write(w.look_file / "under" / "a file.json", LOOK) and w.look_file.read_text(encoding="utf-8").startswith('{"look"')
        assert kept_look.write(FOLDER / "new" / "folder" / "x.json", LOOK) and kept_look.read(FOLDER / "new" / "folder" / "x.json") == LOOK
        assert not [n for n in os.listdir(FOLDER / "new" / "folder") if n != "x.json"]


# --- tools/kept_look.py: a look out of an older saved game ---------------------------------------------------------------------
def test_the_tool_brings_a_look_back_from_a_backup():
    import contextlib
    import io
    from tools import kept_look as tool

    def said(*words):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tool.main([str(w) for w in words])
        assert "/Game/" not in out.getvalue(), "what a part is, is never printed"
        return code, out.getvalue()

    with Clock() as clock, tempfile.TemporaryDirectory() as d:
        old = One("old", clock)
        assert old.join(session(LOOK, "Test Rider")) == numbers(LOOK)
        old.leave(), old.s.keeper.close()
        backup = Path(d) / "backup" / "saved_game.json"
        backup.parent.mkdir()
        shutil.copyfile(old.path, backup)
        new = One("new", clock)
        new.join(session()), new.leave(), new.s.keeper.close()                 # a new saved game: no look in it, none kept
        nothing, before = Path(d) / "none.json", (backup.read_bytes(), Path(new.path).read_bytes())
        assert not new.look_file.exists()
        code, text = said("--save", new.path, "--game", nothing)
        assert code == 0 and "nowhere: the default head" in text and not new.look_file.exists(), "asking changes nothing"
        assert said("--from", new.path, "--save", new.path, "--game", nothing)[0] == 1 and not new.look_file.exists(), "no look in that one"
        assert said("--from", Path(d) / "no.json", "--save", new.path, "--game", nothing)[0] == 1 and not new.look_file.exists()
        code, text = said("--from", backup, "--save", new.path, "--game", nothing)
        assert code == 0 and "6 parts" in text and "takes it from: the look file" in text, text
        assert kept_look.read(new.look_file) == LOOK and (backup.read_bytes(), Path(new.path).read_bytes()) == before
        assert "Nothing to do" in said("--from", backup, "--save", new.path, "--game", nothing)[1]
        kept_look.write(new.look_file, OTHER)
        assert said("--from", backup, "--save", new.path, "--game", nothing)[0] == 0
        assert kept_look.read(new.look_file) == LOOK and kept_look.read(str(new.look_file) + ".before") == OTHER
        again = One("new", clock)
        assert again.join(session()) == numbers(LOOK), "and the next join by Enter World has the old look"
        again.leave()
        games = games_file(d, [("bbb", OTHER)], last="bbb")
        os.remove(new.look_file)
        assert "takes it from: the saved game" in said("--save", new.path, "--game", games)[1], "that join put it into the saved game too"
        assert "takes it from: the game's own record" in said("--save", Path(d) / "fresh.json", "--game", games)[1]
        assert sorted(os.listdir(d)) == ["STUI_Key_ServerJoinDB.json", "backup"], "asking writes nothing"


# --- with everything the owner plays with -------------------------------------------------------------------------------------
def test_with_the_owners_switches():
    with Clock() as clock, tempfile.TemporaryDirectory() as d:
        games = games_file(d, [("bbb", LOOK)], last="bbb")
        v = One("owner", clock, games=games, **start_switches())
        assert v.join(session(), seconds=2.0) == numbers(LOOK), "a new saved game, the way in by Enter World, all the start files"
        assert kept_look.read(v.look_file) == LOOK and not v.s.errors and not v.s.world_errors
        v.leave()
        w = One("owner", clock, **start_switches())
        assert w.join(session(), seconds=2.0) == numbers(LOOK) and not w.s.errors and not w.s.world_errors
        w.leave()


if __name__ == "__main__":
    try:
        run(globals())
    finally:
        shutil.rmtree(FOLDER, ignore_errors=True)
