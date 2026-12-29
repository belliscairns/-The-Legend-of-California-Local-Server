"""Flame and light on the player who burns (ds/world/burning_body.py, ALTA_BURNING_BODY), in the whole server. Offline.
`python tests/test_burning_body.py [part of a name]`"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import burning_body as B, producer as P, script_state, throwing  # noqa: E402
from tests.support import moved_dates, run, shape  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402


def there(g):
    e = g.server.world.producer.entities.get(B.NUMBER)
    return e if e is not None and not e.leaving else None


def test_he_burns_and_it_goes_with_him():
    with Started(ALTA_BURNING_BODY="1") as g:
        w = g.server.world
        g.play(seconds=1.0)
        room = w.room_bits
        B.burns(w, 2.0)
        e = there(g)
        assert e is not None and w.room_bits == room - w.THING_BITS, g.faults.lines
        e.ds_lost(True)
        rows = e.ds_data(e.appear_frame + 1).told[2]
        e.ds_lost(True)
        g.play(seconds=0.3)
        x, y, z = w.player.position
        w.player.position = (x + 500.0, y, z)
        e.bucket_payloads[P.MOVEMENT_BUCKET](w.producer.frame_index + 1)
        assert e.position == (x + 500.0, y, z + B.CHEST)
        assert {B.FIRST, B.FIRST + 1} <= set(P.ANNOUNCED)
        B.burns(w, 2.0)                                  # still in the flames: the same one
        assert there(g) is e
        g.play(seconds=2.0)
        assert there(g) is e
        g.play(seconds=1.2)
        assert there(g) is None and w.room_bits == room and not {B.FIRST, B.FIRST + 1} & set(P.ANNOUNCED)
        assert not w.producer.failures and not [f for f in g.faults.lines if "FIRE" in f or "NOT sent" in f], g.faults.lines
        assert [r[1] for r in rows] == [2530, 132, 113]


def test_who_stands_still_is_not_told_again():
    """ALTA_OWN_STILL: the place keeps its date, so the record can stay out."""
    for on in ("0", "1"):
        with Started(ALTA_BURNING_BODY="1", ALTA_OWN_STILL=on) as g:
            w = g.server.world
            g.play(seconds=1.0)
            B.burns(w, 2.0)
            dates = moved_dates(there(g), w.producer.frame_index + 1, 300)
            assert len(set(dates[150:])) == (1 if on == "1" else 150), dates[-3:]
            x, y, z = w.player.position
            w.player.position = (x + 50.0, y, z)
            assert moved_dates(there(g), 5_000, 1) == [5_000], "a step: at once"


def test_the_layout_and_the_fire_reaches_it():
    with Started(ALTA_BURNING_BODY="1") as g:
        w, seen = g.server.world, []
        from ds.world import still_looks
        for _, script, state in still_looks.parts(B.FIRST, still_looks.lamp(intensity=22000.0), B.FIRST + 1):
            real = shape(script, 0)
            assert (state["branch_bits"], state["var_kinds"]) == (real["branch_bits"], real["var_kinds"])
            assert len(script_state.fitting_values(state, script)) == len(state["var_values"])
        real, B.burns = B.burns, lambda world, seconds: seen.append(seconds)
        try:
            thrower = throwing.Throwing.__new__(throwing.Throwing)
            thrower.world, thrower.combat, thrower.burning = w, g.server.combat, {"you": (w.clock + 3.0, 10.0, "x")}
            thrower._scorch("you", 1.0, "x")
        finally:
            B.burns = real
        assert seen == [3.0]


def test_off_is_nothing():
    with Started() as g:
        B.burns(g.server.world, 2.0)
        assert B._now is None and there(g) is None and B.FIRST not in P.ANNOUNCED


if __name__ == "__main__":
    run(globals())
