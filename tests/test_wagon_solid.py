"""Salvador's wagon and the body (ds/world/wanderers.py, ALTA_WANDERERS_WAGON), in the whole server with a saved game (test_post.World).

Without the word `solid` the wagon is only drawn: the player walks through it (the recheck of swarm 17: the report said the opposite).
ALTA_WANDERERS_WAGON=solid sends the bit that stops the body, the bytes of a thing put up with ALTA_PLACE_SOLID. Nothing here was in a game.
The solid wagon never comes up round the player: it waits while he stands in its place (as build_solid.py's put_up() refuses)."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import loot, placing, spawns, view_test, wanderers  # noqa: E402
from tests.support import run, with_env  # noqa: E402
from tests.test_post import World  # noqa: E402

BIT = 1 << 47
MORE = dict(ALTA_WANDERERS="vendor", ALTA_WANDERERS_LOOKS="1", ALTA_PROMPTS="1", ALTA_TOWNSFOLK="0", ALTA_STAGECOACH="0", ALTA_LAWLESS="0",
            ALTA_OUTPOST_DEFENCE="0")


def test_the_words():
    assert BIT == placing.SOLID and not loot.PLACED_BITS & BIT
    for word, on, solid in (("", False, False), ("0", False, False), ("off", False, False), ("1", True, False), ("on", True, False),
                            ("solid", True, True), (" Solid ", True, True), ("solidly", False, False), ("2", False, False)):
        got = with_env(lambda: (wanderers.wagon_on(), wanderers.wagon_solid()), ALTA_WANDERERS_WAGON=word)
        assert got == (on, solid), (word, got)
    os.environ.pop("ALTA_WANDERERS_WAGON", None)
    assert not wanderers.wagon_on() and not wanderers.wagon_solid(), "off when it is not set"


def wire(ds: dict) -> bytes:
    """A thing's script data as it goes to the game (as entity 5000: the links to its own states have its number in them)."""
    return spawns.encode_ds_data(spawns.with_links(ds["instances"], 5000), ds["mode"]).to_bytes()


def data_of(part: tuple) -> dict:
    return loot._spawn(loot.BAG_CARRIER, part, (0, 0, 0), 0.0).ds


def _visit(word: str, **more):
    """-> (the parts the wagon was made of, its script data, the server's faults) with this word for the wagon."""
    made_of, real = [], loot._spawn

    def spy(recipe, part, place, yaw):
        if part[2][loot.PLACED_MESH].values[0].netid == wanderers.WAGON_MESH:
            made_of.append(part)
        return real(recipe, part, place, yaw)
    loot._spawn = spy
    try:
        with World("wagon_" + (word or "none"), ALTA_WANDERERS_WAGON=word, **{**MORE, **more}) as w:
            s, made = w.s, w.s.wanderers
            w.v.play(None, 1.5)
            man, world = made.men["vendor"], s.world
            at, _ = made.spot(made.stops()[man.stop], "vendor")
            world.player.position = (at[0] + 600.0, at[1], at[2])    # 6 m from him: outside the wagon's box wherever it looks
            made.step(made.clock(), *world.player.position[:2])
            w.v.play(None, 1.0)
            assert man.number is not None, "he is there"
            said = world.things[man.wagon].spawn.ds if man.wagon is not None else None
            return made_of, said, s.world_errors
    finally:
        loot._spawn = real


def test_the_wagon_is_only_drawn():
    """ALTA_WANDERERS_WAGON=1: the bit of the mesh and not the bit of the collision. So one walks through it."""
    parts, said, faults = _visit("1")
    assert len(parts) >= 1 and faults == 0
    script, bits, values = parts[-1]
    assert (script, bits) == (loot.PLACEABLE, loot.PLACED_BITS) and not bits & BIT, "no collision"
    assert wire(said) == wire(data_of(loot.placed(wanderers.WAGON_MESH))), "the bytes it had before the word `solid` came"
    assert [i["state"]["branch_value"] for i in said["instances"] if i["script"] == loot.PLACEABLE] == [loot.PLACED_BITS]


def test_solid_is_its_own_word():
    """ALTA_WANDERERS_WAGON=solid: the same wagon with bit 47, as a thing put up with ALTA_PLACE_SOLID has it."""
    parts, said, faults = _visit("solid")
    assert len(parts) >= 1 and faults == 0
    script, bits, values = parts[-1]
    plain = loot.placed(wanderers.WAGON_MESH)
    assert (script, bits, sorted(values)) == (plain[0], plain[1] | BIT, sorted(plain[2])), "only the bit is new"
    like = with_env(lambda: placing._picture({"mesh": wanderers.WAGON_MESH}), ALTA_PLACE_SOLID="1")
    assert like[:2] == (script, bits)
    assert wire(said) == wire(data_of(like)), "the bytes of a solid thing that was put up"
    assert wire(said) != wire(data_of(plain)) and len(wire(said)) == len(wire(data_of(plain))), "and one bit other than the wagon that is only drawn"
    assert [i["state"]["branch_value"] for i in said["instances"] if i["script"] == loot.PLACEABLE] == [loot.PLACED_BITS | BIT]


def _stand(w, ahead: float, side: float, seconds: float = 1.2):
    """The player stands so far ahead of the wagon's middle and so far to its side, on its ground, and the server runs on (the look of
    wanderers.py comes every 0.5 s by itself, with the place the player really has). -> the man, the server's wanderers."""
    made, world = w.s.wanderers, w.s.world
    man = made.men["vendor"]
    (x, y, z), yaw = made.wagon(made.stops()[man.stop], "vendor")
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    world.player.position = (x + ahead * c - side * s, y + ahead * s + side * c, z)
    if seconds:
        w.v.play(None, seconds)
    return man, made


class Wagons:
    """with Wagons() as made: every wagon the server makes from here on, as the bits of its script 36."""

    def __enter__(self) -> list:
        made, self.real = [], loot._spawn

        def spy(recipe, part, place, yaw):
            if part[2][loot.PLACED_MESH].values[0].netid == wanderers.WAGON_MESH:
                made.append(part[1])
            return self.real(recipe, part, place, yaw)
        loot._spawn = spy
        return made

    def __exit__(self, *_) -> None:
        loot._spawn = self.real


def test_the_solid_wagon_waits_for_a_free_place():
    """ALTA_WANDERERS_WAGON=solid: no wagon and no Salvador while the player stands where the wagon comes up; both are there once he has
    stepped out, and the wagon has its bit. Before, it was made round him (the recheck's probe: distance 0.0, bit 47)."""
    behind, ahead, wide = wanderers.BOX
    assert (behind, ahead, wide) == (-228.0, 385.0, 146.0) and 0.0 < wanderers.HALF_A_BODY < view_test.BESIDE - wide
    with World("wagon_waits", ALTA_WANDERERS_WAGON="solid", **MORE) as w, Wagons() as wagons:
        world = w.s.world
        w.v.play(None, 1.5)                              # he is at a stop now, wherever the player is
        man, made = _stand(w, 0.0, 0.0, 0.0)
        made._hide(man)                                  # ... and whatever came up before the player stood here is taken away
        del wagons[:]
        place = made.stops()[man.stop]
        inside = ((0.0, 0.0), (wanderers.SEAT[0], 0.0), (ahead + 20.0, 0.0), (behind - 20.0, 0.0), (0.0, wide + 20.0), (ahead, -wide),
                  (ahead + 20.0, wide + 20.0))
        for spot in inside:
            man, made = _stand(w, *spot)
            assert man.number is None and man.wagon is None and man.waits and not wagons, (spot, "nothing comes up round him")
            assert made.in_its_way(place, "vendor", *world.player.position[:2]), spot
        # where the view test puts him: 180 beside Salvador, 34 outside the box (view_test.BESIDE). That place is free
        man, made = _stand(w, wanderers.SEAT[0], view_test.BESIDE)
        assert not made.in_its_way(place, "vendor", *world.player.position[:2])
        assert man.number is not None and man.wagon is not None and not man.waits, "he steps out: both come"
        assert wagons == [loot.PLACED_BITS | BIT], "one wagon, with the bit"
        said, wagon = world.things[man.wagon].spawn.ds, man.wagon
        assert [i["state"]["branch_value"] for i in said["instances"] if i["script"] == loot.PLACEABLE] == [loot.PLACED_BITS | BIT]
        man, made = _stand(w, 0.0, 0.0)                  # he walks back in (if the mesh lets him): what stands is not taken away again
        assert man.wagon == wagon and man.number is not None and len(wagons) == 1 and w.s.world_errors == 0
        for spot in ((ahead + 40.0, 0.0), (behind - 40.0, 0.0), (0.0, wide + 40.0), (0.0, -wide - 40.0), (ahead + 40.0, wide + 40.0)):
            _stand(w, *spot, seconds=0.0)
            assert not made.in_its_way(place, "vendor", *world.player.position[:2]), (spot, "free just outside")


def test_the_drawn_wagon_waits_for_nobody():
    """ALTA_WANDERERS_WAGON=1: as before. It stops nobody, so it comes up with the player in its middle too."""
    with World("wagon_no_wait", ALTA_WANDERERS_WAGON="1", **MORE) as w, Wagons() as wagons:
        w.v.play(None, 1.5)
        man, made = _stand(w, 0.0, 0.0, 0.0)
        made._hide(man)
        del wagons[:]
        man, made = _stand(w, 0.0, 0.0)
        assert not made.in_its_way(made.stops()[man.stop], "vendor", *w.s.world.player.position[:2])
        assert man.number is not None and man.wagon is not None and not man.waits and w.s.world_errors == 0
        assert wagons == [loot.PLACED_BITS], "at once, and without the bit"


def test_each_waiting_is_said_in_the_log():
    """ALTA_WANDERERS_WAGON=solid: "... waits with his solid wagon" comes once for each waiting, not once for ever. The mark of it
    (man.waits) is put back when the player goes far and when the man leaves (the second recheck of swarm 17: it was not)."""
    import logging
    lines = []

    class Ear(logging.Handler):
        def emit(self, record):
            if "waits with his solid wagon" in record.getMessage():
                lines.append(record.getMessage())
    ear, before = Ear(), wanderers.log.level
    wanderers.log.addHandler(ear)
    wanderers.log.setLevel(logging.INFO)
    try:
        with World("wagon_says", ALTA_WANDERERS_WAGON="solid", **MORE) as w, Wagons() as wagons:
            w.v.play(None, 1.5)
            man, made = _stand(w, 0.0, 0.0, 0.0)
            made._hide(man)
            del wagons[:], lines[:]
            man, made = _stand(w, 0.0, 0.0, 2.0)         # four looks of wanderers.py: said once
            assert man.waits and len(lines) == 1 and not wagons, lines
            man, made = _stand(w, wanderers.SHOW + 2000.0, 0.0)              # too far for him to be shown at all
            assert not man.waits and man.number is None and len(lines) == 1 and not wagons
            man, made = _stand(w, 0.0, 0.0)              # back in its place: he waits again, and the log says so again
            assert man.waits and len(lines) == 2 and not wagons, lines
            made._leave(man, made.clock())               # he goes on to the next stop
            assert not man.waits and man.stop is None and w.s.world_errors == 0
    finally:
        wanderers.log.removeHandler(ear)
        wanderers.log.setLevel(before)


def test_no_wagon_without_its_switches():
    for word, more in (("", {}), ("0", {}), ("solid", {"ALTA_WANDERERS_LOOKS": "0"}), ("1", {"ALTA_WANDERERS_LOOKS": "0"})):
        parts, said, faults = _visit(word, **more)
        assert parts == [] and said is None and faults == 0, (word, more)


if __name__ == "__main__":
    run(globals())
