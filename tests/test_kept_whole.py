"""The three switches of 28 December that take single things out of "only what changed" again (ds/world/changes.py):

ALTA_CONTAINER_ALONG          for the line "(Backpack bug) ... (Value: Optional (unset))" of the game's own log (row A of that day)
ALTA_BODY_WHOLE, ALTA_ANIM_LISTED   for the shadow of the player's own body after joining (note 66)

What they do in the game is NOT SEEN: these tests only say what goes out. The owner's switches are those of tests.support.start_file()
with the six lines of switches/swarm17_switches.bat on top (start_file does not read that file).
Standalone: `python tests/test_kept_whole.py [part of a name]`. No game and no port."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader  # noqa: E402
from ds.world import body_anim, changes, inventory, looks, producer as P  # noqa: E402
from tests import test_changes as T  # noqa: E402
from tests.test_message_room import Owner  # noqa: E402
from tests.test_move_player import up  # noqa: E402
from tests.test_rejoin import view_call  # noqa: E402

NEW = ("ALTA_CONTAINER_ALONG", "ALTA_BODY_WHOLE", "ALTA_ANIM_LISTED")
SWARM17 = {**T.ALL, "ALTA_HEAL_EVERY": "0.25"}           # switches/swarm17_switches.bat, its six lines
BAG, ROOT, ANIM = inventory.NETID_COMPONENT_ITEM_CONTAINER, looks.BODY_SCRIPT, body_anim.ANIMATION_NETID


def _with(make, **on):
    """make() with exactly these of the switches of changes.py; afterwards each is what it was."""
    before = {k: os.environ.pop(k, None) for k in (*SWARM17, *NEW)}
    os.environ.update(on)
    try:
        return make()
    finally:
        for k, v in before.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


def _state(value: int) -> dict:
    return {"branch_bits": 40, "branch_value": value}


def _backpack(ledger: int) -> list:
    """Four scripts as the backpack has them (item, item component, backpack, container); only the container's bits change."""
    return [(1, 356, _state(1)), (2, 932, _state(2)), (3, 1046, _state(3)), (4, BAG, _state(ledger))]


def _body(pose: int, word: int = 5, other: int = 7) -> list:
    """The root with the pose switch, the animation script, and eight more (the real body has 77 scripts)."""
    return [(1, ROOT, _state(pose)), (6, ANIM, _state(word)), (22, 356, _state(other))] + [(n, 932, _state(n)) for n in range(30, 37)]


def _short(ds) -> bool:
    """Does this update name a first frame (the game's form for "only what changed")?"""
    r = BitReader(ds.to_bytes(), ds.num_bits)
    assert r.read_bit() == 1
    r.read_bits(2)
    P.read_small(r)
    return bool(r.read_bit())


class Listed:
    """Which scripts the short updates list, in the order they were made."""

    def __enter__(self):
        self.rows, self.real = [], changes.encode
        changes.encode = lambda mode, offset, end, base, rows, ended: self.rows.append(list(rows)) or self.real(mode, offset, end, base, rows, ended)
        return self

    def __exit__(self, *_):
        changes.encode = self.real

    @property
    def last(self) -> list:
        return [i for i, _ in self.rows[-1]]


def _told(first: list, bound: bool = False, **on):
    """A game that has confirmed one whole update of entity 7."""
    told = _with(changes.Told, **on)
    ds = told.shorten(7, bound, P.encode_ds_data(first, 2, 0), 100)
    assert not _short(ds)
    told.arrived({7: told.note(7, ds)})
    return told


def _next(told, rows: list, frame: int, bound: bool = False):
    """-> (the update as it was made whole, what goes out in its place)."""
    ds = P.encode_ds_data(rows, 2, 0)
    out = told.shorten(7, bound, ds, frame)
    if out is not None:
        told.arrived({7: told.note(7, out)})
    return ds, out


def test_the_numbers_are_the_scripts_own():
    assert (changes.CONTAINER, changes.ANIMATION, changes.BODY_ROOT) == (BAG, ANIM, ROOT)
    assert _with(changes.kept) == (False, False, False), "off unless set"


# --- row A: the backpack ---------------------------------------------------------------------------------------------------
def test_a_container_goes_along_with_the_body():
    """ALTA_CARRIED_CHANGED leaves the unchanged backpack out of the body's update. With the switch it goes along, as before swarm 17."""
    told = _told(_backpack(1), bound=True, **SWARM17)
    assert _next(told, _backpack(1), 150, bound=True)[1] is None
    with Listed() as listed:
        told = _told(_backpack(1), bound=True, **SWARM17, ALTA_CONTAINER_ALONG="1")
        ds, out = _next(told, _backpack(1), 150, bound=True)
        assert out is not None and _short(out) and listed.last == [] and out.num_bits < 64, "it is there, and nothing in it is said again"
        ds, out = _next(told, _backpack(2), 190, bound=True)
        assert _short(out) and listed.last == [4]
    told = _told(_backpack(1), bound=True, ALTA_CARRIED_CHANGED="1", ALTA_CONTAINER_ALONG="1")       # without the game's short form
    ds, out = _next(told, _backpack(1), 150, bound=True)
    assert out is ds
    plain = [(1, 356, _state(1)), (2, 932, _state(2))]                   # what is in the backpack has no container: still left out
    told = _told(plain, bound=True, **SWARM17, ALTA_CONTAINER_ALONG="1")
    assert _next(told, plain, 150, bound=True)[1] is None


# --- note 66: the body -----------------------------------------------------------------------------------------------------
def test_a_body_goes_out_whole():
    """As measured on 28 December: at a pose switch the short update lists the body's root alone. With the switch all of it goes."""
    with Listed() as listed:
        told = _told(_body(0), ALTA_CHANGES_ONLY="1")
        ds, out = _next(told, _body(1), 150)
        assert _short(out) and listed.last == [1]
    with Listed() as listed:
        told = _told(_body(0), ALTA_CHANGES_ONLY="1", ALTA_BODY_WHOLE="1")
        for pose, frame in ((1, 150), (0, 190), (0, 230)):
            ds, out = _next(told, _body(pose), frame)
            assert out is ds and not _short(out)
        assert not listed.rows
        told = _told(_backpack(1), ALTA_CHANGES_ONLY="1", ALTA_BODY_WHOLE="1")       # not a body: as it was
        assert _short(_next(told, _backpack(2), 150)[1])


def test_the_animation_scripts_are_listed_every_time():
    """With the switch a body's short update has the animation script and the root, word for word as a whole update has them."""
    with Listed() as listed:
        told = _told(_body(0), ALTA_CHANGES_ONLY="1")
        for rows, want in ((_body(1), [1]), (_body(1, other=8), [22]), (_body(1, word=6, other=8), [6]), (_body(1, word=6, other=8), [])):
            ds, out = _next(told, rows, 150 + 40 * len(listed.rows))
            assert _short(out) and listed.last == want, (listed.last, want)
    with Listed() as listed:
        told = _told(_body(0), ALTA_CHANGES_ONLY="1", ALTA_ANIM_LISTED="1")
        for rows, want in ((_body(1), [1, 6]), (_body(1, other=8), [1, 6, 22]), (_body(1, word=6, other=8), [1, 6]), (_body(1, word=6, other=8), [1, 6])):
            ds, out = _next(told, rows, 150 + 40 * len(listed.rows))
            assert _short(out) and listed.last == want, (listed.last, want)
            whole = changes.scripts_of(ds.payload)
            assert all(one == whole[i] for i, one in listed.rows[-1]), "the bits of the whole update"
            assert out.num_bits < ds.num_bits
        told = _told(_backpack(1), ALTA_CHANGES_ONLY="1", ALTA_ANIM_LISTED="1")      # not a body: as it was
        assert _short(_next(told, _backpack(2), 150)[1]) and listed.last == [4]


# --- a game that loses messages still ends with what the server means -----------------------------------------------------
def test_a_game_that_loses_messages_has_the_same_with_the_three():
    """The stand-in game of test_changes.py, one message in eight lost. Its things have the scripts 356, 1046 and 932: for this test
    they count as the container, the animation script and the root."""
    numbers = changes.CONTAINER, changes.ANIMATION, changes.BODY_ROOT
    plain = [T._run(seed, ALTA_CHANGES_ONLY="1", ALTA_CARRIED_CHANGED="1") for seed in range(6)]
    changes.CONTAINER, changes.ANIMATION, changes.BODY_ROOT = 356, 1046, 932
    try:
        for name, on in (("the container along", NEW[:1]), ("the body whole", NEW[1:2]), ("the animation listed", NEW[2:]), ("all three", NEW)):
            try:
                rows = [T._run(seed, ALTA_CHANGES_ONLY="1", ALTA_CARRIED_CHANGED="1", **{k: "1" for k in on}) for seed in range(6)]
            finally:
                for k in NEW:                                            # _run leaves what it was given
                    os.environ.pop(k, None)
            bits, short = (sum(r[k] for r in rows) for k in (0, 1))
            print(f"   {name}: {bits} bits and {short} short updates; without them {sum(r[0] for r in plain)} and {sum(r[1] for r in plain)}")
            assert bits > sum(r[0] for r in plain), name
            before = sum(r[1] for r in plain)
            assert {NEW[:1]: short > before, NEW[1:2]: short < before}.get(on, short > 0), name
    finally:
        changes.CONTAINER, changes.ANIMATION, changes.BODY_ROOT = numbers


# --- the real server with the owner's switches ----------------------------------------------------------------------------
class Watch:
    """What became of every update the server made: (entity, has a container, is a body, "whole" / "short" / "left out", listed, wanted)."""

    def __enter__(self):
        self.rows, self.real, watch = [], changes.Told.shorten, self
        self.listed = Listed().__enter__()

        def shorten(told, entity, bound, ds, frame):
            made = len(watch.listed.rows)
            out = watch.real(told, entity, bound, ds, frame)
            scripts = getattr(getattr(ds, "update", None), "scripts", {})
            kinds = {one[0] for one in scripts.values()}
            form = "left out" if out is None else "whole" if out is ds else "short"
            always = sorted(i for i, one in scripts.items() if one[0] in (ANIM, ROOT))
            listed = [i for i, _ in watch.listed.rows[-1]] if form == "short" and len(watch.listed.rows) > made else None
            watch.rows.append((entity, BAG in kinds, ANIM in kinds, form, listed, always))
            return out
        changes.Told.shorten = shorten
        return self

    def __exit__(self, *_):
        changes.Told.shorten = self.real
        self.listed.__exit__()

    def forms(self, box=None, body=None) -> list:
        return [r[3] for r in self.rows if (box is None or r[1] == box) and (body is None or r[2] == body)]


def _session(**on) -> Watch:
    """The owner joins, gets things into the backpack, opens and shuts the inventory and stands (the pose comes and the body says so)."""
    with Watch() as watch, Owner(ALTA_WILDLIFE="0", **SWARM17, **on) as g:
        eyes, stop = T._reading(g)
        try:
            g.again()                                    # joins anew, so that all of it was read
            g.game.call(*view_call(*up(g.server.world.player.position)))
            g.play(seconds=2.0)
            for word in ("guns", "clothes"):
                g.say("/kit " + word, 2.0)
            for _ in range(2):
                g.say("/window inventory", 1.0)
            g.server.world.health.damage(20.0, "the test")
            g.play(seconds=2.0)
            assert not eyes.wrong(), eyes.wrong()[:4]
            assert not g.server.world_errors, g.server.world_errors
            watch.short = eyes.short
        finally:
            stop()
    return watch


def test_the_owners_session_as_it_is_and_with_the_whole_ones():
    as_it_is = _session()
    box, body = as_it_is.forms(box=True), as_it_is.forms(body=True)
    print(f"   as it is: containers {len(box)} updates, {box.count('short')} short, {box.count('left out')} left out; the body {len(body)}, {body.count('short')} short")
    assert "short" in box and "left out" in box and "short" in body, "what the session of 28 December had"
    whole = _session(ALTA_BODY_WHOLE="1")
    box, body = whole.forms(box=True), whole.forms(body=True)
    print(f"   whole: containers {len(box)} updates, {box.count('whole')} whole, {box.count('left out')} left out; the body {len(body)}, {body.count('whole')} whole; {whole.short} short ones read")
    assert "short" not in body and body.count("whole") > 3
    assert "short" in box and "left out" in box, "the containers as before"
    others = set(whole.forms(box=False, body=False))
    assert "left out" in others and others == set(as_it_is.forms(box=False, body=False)), "everything else as before"


def test_the_owners_session_with_the_container_along_and_the_animation_listed():
    along = _session(ALTA_CONTAINER_ALONG="1", ALTA_ANIM_LISTED="1")
    box = along.forms(box=True)
    print(f"   along: containers {len(box)} updates, {box.count('short')} short, {box.count('whole')} whole")
    assert "left out" not in box and "short" in box
    assert "left out" in along.forms(box=False, body=False), "what has no container is left out as before"
    bodies = [r for r in along.rows if r[2] and r[3] == "short"]
    assert len(bodies) > 3 and all(r[5] and set(r[5]) <= set(r[4]) for r in bodies), [r for r in bodies if not set(r[5]) <= set(r[4])][:3]
    assert any(len(r[4]) == len(r[5]) for r in bodies), "also when nothing but the two is listed"


if __name__ == "__main__":
    wanted = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not wanted or any(w in name for w in wanted)):
            test()
            print("ok", name)
