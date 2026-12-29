"""Player-start candidates: loading the recorded table and picking a start.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_player_starts.py"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import player_starts as S  # noqa: E402


def _table(rows):
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    json.dump({"player_starts": rows}, f)
    f.close()
    return f.name


def test_pick_forms():
    path = _table([[0.0, 0.0, 10.0, 90.0], [1000.0, 0.0, 20.0, -45.0], [-273000.0, -93000.0, 5.0, 12.5]])
    try:
        assert S.load(path) == [(0.0, 0.0, 10.0, 90.0), (1000.0, 0.0, 20.0, -45.0), (-273000.0, -93000.0, 5.0, 12.5)]
        # "start": the candidate nearest the old fixed spot, lifted above its own height
        assert S.pick("start", path) == ((-273000.0, -93000.0, 5.0 + S.DEFAULT_LIFT), 12.5)
        assert S.pick("START:1", path, lift=0) == ((1000.0, 0.0, 20.0), -45.0)
        assert S.pick("start:4", path, lift=0) == ((1000.0, 0.0, 20.0), -45.0)          # wraps round
        assert S.pick("start@900,50", path, lift=100) == ((1000.0, 0.0, 120.0), -45.0)
        assert S.nearest(10, 10, path) == (0.0, 0.0, 10.0, 90.0)
    finally:
        os.unlink(path)


def test_not_a_start_spec_or_no_table():
    path = _table([[0.0, 0.0, 10.0, 90.0]])
    try:
        assert S.pick("1,2,3", path) is None
        assert S.pick("startx", path) is None
    finally:
        os.unlink(path)
    missing = os.path.join(tempfile.gettempdir(), "no_such_player_starts.json")
    assert S.load(missing) == []
    assert S.pick("start", missing) is None and S.nearest(0, 0, missing) is None


def test_server_takes_a_start_as_the_body_location():
    from ds.server import DSProtocol
    path = _table([[0.0, 0.0, 10.0, 90.0], [-273000.0, -93000.0, 5.0, 12.5]])
    old = {k: os.environ.get(k) for k in ("ALTA_BODY_LOCATION", "ALTA_PLAYER_STARTS")}
    try:
        os.environ["ALTA_PLAYER_STARTS"] = path
        os.environ["ALTA_BODY_LOCATION"] = "start:0"
        # The server takes the lift off again, less 0.1: the body starts where it rests (no drop, no bounce).
        x, y, z = DSProtocol(log_level="off").body_location
        assert (x, y) == (0.0, 0.0) and abs(z - 10.1) < 1e-6, (x, y, z)
        os.environ["ALTA_BODY_LOCATION"] = "start"
        x, y, z = DSProtocol(log_level="off").body_location
        assert (x, y) == (-273000.0, -93000.0) and abs(z - 5.1) < 1e-6, (x, y, z)
        os.environ.pop("ALTA_BODY_LOCATION")                # the default is a player start too
        x, y, z = DSProtocol(log_level="off").body_location
        assert (x, y) == (-273000.0, -93000.0) and abs(z - 5.1) < 1e-6, (x, y, z)
        os.environ["ALTA_BODY_LOCATION"] = "-273642,-93569,1500"     # an exact spot still works
        assert DSProtocol(log_level="off").body_location == (-273642.0, -93569.0, 1500.0)
        os.environ["ALTA_BODY_LOCATION"] = "start"
        # no table recorded: falls back to the fixed spot
        os.environ["ALTA_PLAYER_STARTS"] = path + ".missing"
        assert DSProtocol(log_level="off").body_location == (-273642.0, -93569.0, 1500.0)
    finally:
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        os.unlink(path)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all passed")
