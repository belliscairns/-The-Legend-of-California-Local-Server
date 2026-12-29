"""A harvested plant goes from the picture and comes back (ds/world/plant_gone.py), with a stand-in for the game. Offline.

    PYTHONPATH=. PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python tests/test_plant_gone.py [part of a name]

The plants are those of test_seedlings.py (made up), and so is the file of the grids: never the owner's data files."""
import json
import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests import test_seedlings as T  # noqa: E402 - clears every ALTA_ setting
from ds.world import plant_gone, producer  # noqa: E402

KEY, KEY2 = (172, 233, -1, 5, 0x379C3095, 0xDCD23492), (173, 233, 0, 0, 5, 300)
SUMS = (0x80000001, 77)
GRIDS = T.FOLDER / "made-up-grids.json"


def _write(grids):
    GRIDS.write_text(json.dumps({"version": 1, "seed": 622, "grids": grids}), encoding="utf-8")


_write([{"key": KEY, "mesh": T.SUMAC, "sums": SUMS, "bits": 0b111, "at": [[*T.C], [T.A[0] + 0.4, T.A[1], T.A[2] - 0.4], [*T.D]]},
        {"key": KEY2, "mesh": T.TWIG, "sums": (0, 0), "bits": 1, "at": [[*T.D_TWIG]]}])
plant_gone.FILE = GRIDS
ON = {**T.QUIET, **T.ALL_ON, "ALTA_PLANT_GONE": "seedling"}


def said(entity, frame=None):
    """What the thing's record says, read as the game does."""
    now = frame if frame is not None else entity.appear_frame
    w = entity.bucket_payloads[2](now)
    r = producer.BitReader(w.to_bytes(), w.num_bits)
    offset = producer.read_packed_u32(r)
    n = r.read_bits(8 * (r.read_bit() + 1))
    assert r._pos + n == w.num_bits
    return offset, producer.read_spawn_grid_entry([r.read_bit() for _ in range(n)])


def rests(v, thing, place) -> bool:
    """The stand-in confirms nothing by itself: here the game confirms the newest message, and the next ones leave the thing out."""
    prod = v.world.producer
    assert thing.entity_id in prod.sent.entities, "until it is confirmed it is in every message"
    prod.arrived(prod.sent)
    v.play(place, 0.2)
    return thing.entity_id not in prod.sent.entities


def test_the_list_reads_back_as_it_was_written():
    for key in (KEY, KEY2, (0, 0, 0, 0, 0, 0), (-300, 15, 16, 255, 0xFFFFFFFF, 0), (1, 0, 0, 0, 0, 1)):
        for count, bits in ((1, 0), (1, 1), (3, 0b101), (32, 0xFFFFFFFF), (33, 1 << 32), (70, (1 << 70) - 1)):
            for sums in ((0, 0), SUMS, (0, 9), (9, 0)):
                w = producer.encode_spawn_grid_entry(key, count, bits, sums)
                r = producer.BitReader(w.to_bytes(), w.num_bits)
                got = producer.read_spawn_grid_entry([r.read_bit() for _ in range(w.num_bits)])
                assert got == {"count": count, "bits": bits, "key": key, "sums": sums}, (got, key, count, bits, sums)
    for wrong in ((KEY[:5], 1, 1), (KEY, 1, 2), (KEY, 0, 0), ((40000, *KEY[1:]), 1, 1)):
        try:
            producer.encode_spawn_grid_entry(*wrong)
        except producer.BucketPayloadUnknown:
            continue
        raise AssertionError(wrong)


def test_a_harvested_one_goes_takes_no_room_after_and_comes_back():
    with T.Clock() as clock:
        v = T.One("gone", clock, **ON)
        v.join(T.before(T.A), 2.0)
        part, prod = v.s.gather.gone, v.world.producer
        assert not part.made
        assert T.tap(v, T.before(T.A)) in (1, 2)
        (thing, bits), = part.made.values()
        assert bits == 0b101 and said(thing)[1] == {"count": 3, "bits": 0b101, "key": KEY, "sums": SUMS}
        assert said(thing, thing.moved_frame + 40)[0] == 40, "the list keeps the frame of the change"
        assert rests(v, thing, T.before(T.A))
        # a second one in the same grid: the same thing says so, and rests again
        v.play(T.before(T.C), 2.0)
        assert T.tap(v, T.before(T.C)) in (1, 2) and len(part.made) == 1
        assert said(thing)[1]["bits"] == 0b100
        assert prod._known[thing.entity_id][0] < thing.moved_frame, "what the game confirmed is the list before"
        assert rests(v, thing, T.before(T.C))
        # F at the twig: picked up, but only seedlings were asked for
        v.play(T.D_TWIG, 2.0)
        T.tap(v, T.before(T.D))                              # the seedling D ahead comes first (the word aim), then the twig
        T.tap(v, T.before(T.D))
        assert T.site_of(v, T.D_TWIG, T.TWIG) is not None and len(part.made) == 1 and said(thing)[1]["bits"] == 0
        # away, and their time is over: both stand again
        v.play((T.X + 20000.0, T.Y, T.Z), 2.0)
        for site in v.s.gather.sites.values():
            site.back = v.world.clock
        v.play((T.X + 20000.0, T.Y, T.Z), 40.0)
        assert not [t for t in (T.A, T.C, T.D) if T.left(v, t) is not None]
        assert said(thing)[1]["bits"] == 0b111 and rests(v, thing, (T.X + 20000.0, T.Y, T.Z))
        v.leave()


def test_the_file_in_another_order_hides_the_same_plant():
    """read_land.bat writes the file anew while somebody plays: the rows may stand elsewhere, be gone, or have other checksums."""
    text = GRIDS.read_text(encoding="utf-8")
    one, two = json.loads(text)["grids"]
    more = {"key": (9, 9, 0, 0, 1, 1), "mesh": T.TWIG, "sums": (0, 0), "bits": 1, "at": [[1.0, 2.0, 3.0]]}
    try:
        with T.Clock() as clock:
            v = T.One("gone-order", clock, **ON)
            v.join(T.before(T.A), 2.0)
            assert T.tap(v, T.before(T.A)) in (1, 2)
            part = v.s.gather.gone
            (thing, bits), = part.made.values()
            frame = thing.moved_frame
            assert bits == 0b101 and list(part.made) == [0]
            _write([more, two, one])                     # the same grid, two rows further down
            part.look()
            assert part.made == {2: (thing, 0b101)} and thing.moved_frame == frame, "nothing is new: nothing is told"
            _write([more, two])                          # not read this time
            part.look()
            assert not part.made and said(thing)[1]["bits"] == 0b101, "it goes on saying what it said"
            assert len([n for n in v.world.producer.entities if n in plant_gone.NUMBERS]) == 1
            _write([dict(one, sums=(5, 6)), more])       # back, and changed: told anew by the same thing
            v.play(T.before(T.A), 0.5)
            part.look()
            assert part.made == {0: (thing, 0b101)} and said(thing)[1] == {"count": 3, "bits": 0b101, "key": KEY, "sums": (5, 6)}
            assert thing.moved_frame > frame
            v.leave()
            _write([two, more, one])                     # and from the save, at a join
            v.join(T.before(T.A), 2.0)
            (thing, bits), = v.s.gather.gone.made.values()
            assert bits == 0b101 and said(thing)[1]["key"] == KEY
            v.leave()
    finally:
        GRIDS.write_text(text, encoding="utf-8")


def test_it_is_gone_after_a_rejoin_and_off_nothing_is_made():
    with T.Clock() as clock:
        v = T.One("gone-kept", clock, **ON)
        v.join(T.before(T.A), 2.0)
        assert T.tap(v, T.before(T.A)) in (1, 2)
        v.leave()
        v.join(T.before(T.A), 2.0)
        (thing, bits), = v.s.gather.gone.made.values()
        assert bits == 0b101 and thing.entity_id in v.world.producer._shown
        assert v.world.producer.entities[thing.entity_id] is thing
        v.leave()
    with T.Clock() as clock:
        v = T.One("gone-off", clock, **{**ON, "ALTA_PLANT_GONE": ""})
        v.join(T.before(T.A), 2.0)
        assert T.tap(v, T.before(T.A)) in (1, 2) and v.s.gather.gone is None
        assert not [n for n in v.world.producer.entities if n in plant_gone.NUMBERS]
        v.leave()


def test_the_words():
    for said_, want in (("1", {"seedling"}), ("", set()), ("0", set()), ("tree, rock", {"tree", "rock"}), ("pick,nonsense", {"pick"})):
        os.environ["ALTA_PLANT_GONE"] = said_
        assert plant_gone.words() == want, said_
    os.environ.pop("ALTA_PLANT_GONE")


if __name__ == "__main__":
    part, bad = (sys.argv[1:] or [""])[0], 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and part in name:
            try:
                test()
                print("ok  ", name)
            except Exception:  # noqa: BLE001
                bad += 1
                print("FAIL", name)
                traceback.print_exc()
    sys.exit(bool(bad))
