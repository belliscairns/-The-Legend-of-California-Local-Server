"""The saved join database helper (ds/join_db.py) and the server's confirm step. Uses made-up records in a
temporary folder; never the game's real save."""
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

from ds import join_db
from ds.server import DSProtocol


def _record(server_id, name, confirmed=False):
    return {"$type": "Alta::FDSPropertyGenericValue", "Data": ["TUniquePtr<...>", {"$type": "TWrapper", "Field": {
        "$type": "Alta::FDSStruct", "Data": {"$type": "STU_ServerJoinRecord", "ServerId": server_id,
                                             "LastConnected": "", "CharacterName": name, "CharacterTier": "",
                                             "CharacterConfirmed": confirmed}}}]}


def _write(folder, records, last, bom=False):
    pairs = []
    for sid, name, conf in records:
        pairs += [sid, _record(sid, name, conf)]
    db = {"$type": "STU_ServerJoinDatabase", "JoinRecords": pairs, "LastNameUsed": "x",
          "LastServerIdJoined": last, "FavoriteServerIds": []}
    text = json.dumps(db, indent="\t").replace("\n", "\r\n")
    path = Path(folder) / "STUI_Key_ServerJoinDB.json"
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))
    return path


def test_confirms_only_the_last_joined_record_and_keeps_the_layout():
    with tempfile.TemporaryDirectory() as d:
        path = _write(d, [("aaa", "Tester", False), ("bbb", "Other", False)], last="bbb")
        before = path.read_bytes()
        changed = join_db.confirm(path)
        assert [r.server_id for r in changed] == ["bbb"]
        recs = {r.server_id: r for r in join_db.read(path)}
        assert recs["bbb"].confirmed and not recs["aaa"].confirmed and recs["bbb"].last_joined
        after = path.read_bytes()
        assert after == before.replace(b'"CharacterConfirmed": false', b'"CharacterConfirmed": true', 2).replace(
            b'"CharacterConfirmed": true', b'"CharacterConfirmed": false', 1)      # only the second flag
        assert b"\r\n" in after and b"\t" in after and not list(Path(d).glob("*.tmp"))
        assert join_db.confirm(path) == []                                         # second time: nothing to do
        assert path.read_bytes() == after


def test_name_must_match_and_empty_names_are_skipped():
    with tempfile.TemporaryDirectory() as d:
        path = _write(d, [("aaa", "Tester", False), ("bbb", "", False)], last="aaa", bom=True)
        before = path.read_bytes()
        assert join_db.confirm(path, name="SomeoneElse") == [] and path.read_bytes() == before
        assert join_db.confirm(path, server_id="bbb") == []                        # no character there
        assert [r.server_id for r in join_db.confirm(path, name="Tester")] == ["aaa"]
        assert path.read_bytes().startswith(b"\xef\xbb\xbf")                       # BOM kept
        assert [r.server_id for r in join_db.confirm(path, every=True)] == []


def test_every_and_session_name():
    with tempfile.TemporaryDirectory() as d:
        path = _write(d, [("aaa", "A", False), ("bbb", "B", True), ("ccc", "C", False)], last="")
        assert join_db.confirm(path) == []                                         # no last server: nothing
        assert sorted(r.server_id for r in join_db.confirm(path, every=True)) == ["aaa", "ccc"]
        assert all(r.confirmed for r in join_db.read(path))
    assert join_db.session_name('{"Data": {"DesiredName": "Tester", "LookSettings": {}}}') == "Tester"
    assert join_db.session_name("not json") is None and join_db.session_name("{}") is None


def test_server_confirms_after_begun_play_only_when_given_a_file():
    with tempfile.TemporaryDirectory() as d:
        path = _write(d, [("aaa", "Tester", False)], last="aaa")
        bp = SimpleNamespace(session_json='{"Data": {"DesiredName": "Tester"}}')
        proto = DSProtocol.__new__(DSProtocol)                 # only the confirm step is exercised
        proto._confirm_character(bp)                           # no join_db_file: must not write
        assert not join_db.read(path)[0].confirmed
        proto.join_db_file = path
        proto._confirm_character(SimpleNamespace(session_json='{"Data": {"DesiredName": "Wrong"}}'))
        assert not join_db.read(path)[0].confirmed
        proto._confirm_character(bp)
        assert join_db.read(path)[0].confirmed
        proto.join_db_file = Path(d) / "missing.json"
        proto._confirm_character(bp)                           # a missing file is reported, not raised


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
