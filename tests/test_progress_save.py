"""Tests for ds.world.progress_save: the ProgressKeeper that saves progression beside the saved game.

Run from alta-local-server:
    PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe tests/test_progress_save.py

Everything runs in a throwaway temp folder; no port is bound and the game is never started. The keeper takes an
explicit path, so these tests never touch the real data/ folder. The safe-write and damaged/newer handling come from
persistence.py (reused), so the round trip, the atomic file and the put-aside are exercised for real on the disk.
"""
import json
import os
import tempfile

os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

from ds.world import progress_save, persistence


def _path(folder: str) -> str:
    return os.path.join(folder, progress_save.NAME)


def test_round_trip_of_two_parts():
    with tempfile.TemporaryDirectory() as folder:
        path = _path(folder)
        k1 = progress_save.ProgressKeeper(path)
        k1.add("challenges", lambda: {"done": ["first_blood", "ten_pelts"]}, lambda v: None)
        k1.add("tiers", lambda: {"tier": 2}, lambda v: None)
        k1.save()

        got = {}
        k2 = progress_save.ProgressKeeper(path)
        k2.add("challenges", lambda: None, lambda v: got.__setitem__("challenges", v))
        k2.add("tiers", lambda: None, lambda v: got.__setitem__("tiers", v))
        restored = k2.load()

        assert sorted(restored) == ["challenges", "tiers"], restored
        assert got["challenges"] == {"done": ["first_blood", "ten_pelts"]}, got
        assert got["tiers"] == {"tier": 2}, got
    print("ok round_trip_of_two_parts")


def test_failing_dump_does_not_stop_the_other():
    with tempfile.TemporaryDirectory() as folder:
        path = _path(folder)

        def boom():
            raise RuntimeError("this part cannot be dumped")

        k = progress_save.ProgressKeeper(path)
        k.add("bad", boom, lambda v: None)
        k.add("good", lambda: {"ok": True}, lambda v: None)
        k.save()                                         # must not raise, and must still write "good"

        number, data = persistence.load(path)
        assert "bad" not in data["parts"], data
        assert data["parts"]["good"] == {"ok": True}, data
    print("ok failing_dump_does_not_stop_the_other")


def test_failing_load_does_not_stop_the_other():
    with tempfile.TemporaryDirectory() as folder:
        path = _path(folder)
        seed = progress_save.ProgressKeeper(path)
        seed.add("bad", lambda: {"x": 1}, lambda v: None)
        seed.add("good", lambda: {"y": 2}, lambda v: None)
        seed.save()

        got = {}

        def boom(_v):
            raise RuntimeError("this part cannot be loaded")

        k = progress_save.ProgressKeeper(path)
        k.add("bad", lambda: None, boom)
        k.add("good", lambda: None, lambda v: got.__setitem__("good", v))
        restored = k.load()

        assert restored == ["good"], restored                 # "bad" raised, so it is not reported restored
        assert got["good"] == {"y": 2}, got
    print("ok failing_load_does_not_stop_the_other")


def test_damaged_file_is_put_aside_and_treated_as_empty():
    with tempfile.TemporaryDirectory() as folder:
        path = _path(folder)
        with open(path, "wb") as f:
            f.write(b"this is not a valid progression file")

        got = []
        k = progress_save.ProgressKeeper(path)
        k.add("challenges", lambda: None, lambda v: got.append(v))
        restored = k.load()

        assert restored == [], restored
        assert got == [], got
        assert not os.path.exists(path), "the damaged file was not moved out of the way"
        assert os.path.exists(path + ".damaged"), "the damaged file was not kept aside"
    print("ok damaged_file_is_put_aside_and_treated_as_empty")


def test_newer_file_is_left_untouched():
    with tempfile.TemporaryDirectory() as folder:
        path = _path(folder)
        body = json.dumps({"version": progress_save.VERSION + 1,
                           "parts": {"challenges": {"done": ["future"]}}}).encode()
        persistence.write(7, body, path)                 # a valid file, but a newer form number inside
        before = open(path, "rb").read()

        got = []
        k = progress_save.ProgressKeeper(path)
        k.add("challenges", lambda: {"done": []}, lambda v: got.append(v))
        restored = k.load()

        assert restored == [], restored
        assert got == [], "a newer file must not be loaded"
        assert k.stopped, "a newer file must stop the saving"
        k.save()                                         # must be a no-op while stopped
        assert open(path, "rb").read() == before, "the newer file was changed"
    print("ok newer_file_is_left_untouched")


def test_unregistered_part_survives_a_save():
    with tempfile.TemporaryDirectory() as folder:
        path = _path(folder)
        seed = progress_save.ProgressKeeper(path)
        seed.add("tutorial", lambda: {"tips": ["move"]}, lambda v: None)
        seed.add("mail", lambda: {"waiting": [1, 2]}, lambda v: None)
        seed.save()

        # This run only knows "tutorial"; "mail" is not registered but must not be dropped.
        k = progress_save.ProgressKeeper(path)
        k.add("tutorial", lambda: {"tips": ["move", "look", "jump"]}, lambda v: None)
        k.load()
        k.save()

        _number, data = persistence.load(path)
        assert data["parts"]["tutorial"] == {"tips": ["move", "look", "jump"]}, data
        assert data["parts"]["mail"] == {"waiting": [1, 2]}, data
    print("ok unregistered_part_survives_a_save")


def test_nothing_is_written_when_the_switch_is_off():
    was = os.environ.pop("ALTA_SAVE", None)
    try:
        assert progress_save.from_env() is None
    finally:
        if was is not None:
            os.environ["ALTA_SAVE"] = was
    print("ok nothing_is_written_when_the_switch_is_off")


def test_from_env_puts_the_file_beside_the_saved_game():
    with tempfile.TemporaryDirectory() as folder:
        was = os.environ.get("ALTA_SAVE")
        os.environ["ALTA_SAVE"] = os.path.join(folder, "saved_game.json")
        try:
            keeper = progress_save.from_env()
            assert keeper is not None
            assert keeper.path == os.path.join(folder, progress_save.NAME), keeper.path
        finally:
            if was is None:
                os.environ.pop("ALTA_SAVE", None)
            else:
                os.environ["ALTA_SAVE"] = was
    print("ok from_env_puts_the_file_beside_the_saved_game")


def test_no_temporary_file_is_left_behind():
    with tempfile.TemporaryDirectory() as folder:
        path = _path(folder)
        k = progress_save.ProgressKeeper(path)
        k.add("jobs", lambda: {"taken": ["deliver_crates"]}, lambda v: None)
        k.save()
        leftovers = [n for n in os.listdir(folder) if n.endswith(".part")]
        assert leftovers == [], f"a temporary file was left behind: {leftovers}"
        assert os.path.exists(path), "the save was not written"
    print("ok no_temporary_file_is_left_behind")


if __name__ == "__main__":
    test_round_trip_of_two_parts()
    test_failing_dump_does_not_stop_the_other()
    test_failing_load_does_not_stop_the_other()
    test_damaged_file_is_put_aside_and_treated_as_empty()
    test_newer_file_is_left_untouched()
    test_unregistered_part_survives_a_save()
    test_nothing_is_written_when_the_switch_is_off()
    test_from_env_puts_the_file_beside_the_saved_game()
    test_no_temporary_file_is_left_behind()
    print("\nall progress_save tests passed")
