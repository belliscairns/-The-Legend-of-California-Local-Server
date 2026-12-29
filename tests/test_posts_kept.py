"""Who stands where, worked out beforehand (ds/world/posts_kept.py). Run: PYTHONPATH=. python tests/test_posts_kept.py"""
import os
import tempfile
import time
from pathlib import Path

from ds.world import outposts, posts_kept, townsfolk
from tests.support import start_file

os.environ.update({k: v for k, v in start_file().items() if k != "ALTA_SAVE"}, ALTA_SAVE="0", ALTA_OUTPOSTS="1", ALTA_TOWNSFOLK="1")
KINDS = ("PortTown", "MiningComplex", "Saloon", "Outpost_General", "Outpost_Stables", "Farmhouse")      # one of each here, all 416 with ALL=1
PLACES = outposts.make((0.0, 0.0, 0.0)).places
SOME = PLACES if os.environ.get("ALL") else [next(p for p in PLACES if p.kind == kind) for kind in KINDS if any(p.kind == kind for p in PLACES)]


def plain(posts):
    return [(p.what, p.key, p.at, p.yaw, p.number, p.gone) for p in posts]


def with_file(do):
    """`do` with a written file of SOME, as after begin()."""
    real = outposts.make
    with tempfile.TemporaryDirectory() as t:
        file = Path(t) / "x.json"
        outposts.make = lambda *a, **k: type("Known", (), {"places": SOME})()
        try:
            posts_kept._file = None
            assert posts_kept.write(file) == len(SOME)
        finally:
            outposts.make = real
        posts_kept._file, posts_kept._rows, posts_kept._settings = file, None, posts_kept._said()
        try:
            do()
        finally:
            posts_kept._file = posts_kept._rows = None


def test_the_same_as_worked_out_and_at_once():
    def do():
        for place in SOME:
            began = time.perf_counter()
            kept = townsfolk.posts_of(place)
            took = time.perf_counter() - began
            assert posts_kept.of(place) is not None and plain(kept) == plain(townsfolk._worked_out(place)), place.key
            assert place is SOME[0] or took < 0.05, (place.key, took)
        a, b = townsfolk.posts_of(SOME[0]), townsfolk.posts_of(SOME[0])
        assert a[0] is not b[0]                          # nobody shares his post with another list
    with_file(do)


def test_what_does_not_fit_is_worked_out():
    def do():
        place = next(p for p in SOME if p.what != "outpost")
        object.__setattr__(place, "invaded", 4 if place.tier != 4 else 3)
        try:
            assert posts_kept.of(place) is None
        finally:
            object.__setattr__(place, "invaded", None)
        assert posts_kept.of(place) is not None
        os.environ["ALTA_GUARDS_NEAR"] = "17"            # /try in the middle of play
        try:
            assert posts_kept.of(place) is None
        finally:
            os.environ["ALTA_GUARDS_NEAR"] = dict(posts_kept._settings)["ALTA_GUARDS_NEAR"]
        assert posts_kept.of(place) is not None
    with_file(do)


def test_a_broken_file_and_none_at_all():
    assert posts_kept.of(SOME[0]) is None                # as every other test of the server has it
    with tempfile.TemporaryDirectory() as t:
        file = Path(t) / "x.json"
        file.write_text("{", encoding="utf-8")
        posts_kept._file, posts_kept._settings = file, posts_kept._said()
        try:
            assert posts_kept.of(SOME[0]) is None and townsfolk.posts_of(SOME[0])
        finally:
            posts_kept._file = posts_kept._rows = None


def test_the_name_follows_what_it_depends_on():
    one = posts_kept.name()
    assert one == posts_kept.name()
    save, os.environ["ALTA_SAVE"] = os.environ["ALTA_SAVE"], "1"
    assert posts_kept.name() == one
    os.environ["ALTA_SAVE"] = save
    os.environ["ALTA_WORLD_SEED"] = "7"
    try:
        assert posts_kept.name() != one
    finally:
        del os.environ["ALTA_WORLD_SEED"]


def test_off():
    os.environ["ALTA_POSTS_KEPT"] = "0"
    try:
        assert "in play" in posts_kept.begin() and posts_kept._file is None
    finally:
        del os.environ["ALTA_POSTS_KEPT"]


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
