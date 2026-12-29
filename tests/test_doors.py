"""Doors that open and shut (ds/world/doors.py), in the whole server with a stand-in for the game.
Standalone: python tests/test_doors.py [part of a name]"""
import hashlib
import logging
import math
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import doors as D, hooks, loot as L, prompts as P, sound, spawns  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

F = 25
ON = {"ALTA_OUTPOSTS": "1", "ALTA_DOORS": "1", "ALTA_PROMPTS": "1", "ALTA_SPAWNS": "0", "ALTA_WILDLIFE": "0"}
MESHES = {"wood_1": 940, "wood_2": 1235, "wood_3": 3599, "wood_4": 4861, "spanish": 2677, "primitive": 3097, "jail": 4130,
          "ship_1": 7443, "ship_2": 8041, "saloon_a": 7814, "saloon_b": 7816}          # MEASURED in data/Alta.adic


class Said(logging.Handler):
    """What the server's log says of doors and sounds while a part of a test runs."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())

    def __enter__(self):
        self.was = logging.getLogger("ds").level
        logging.getLogger("ds").setLevel(logging.INFO)
        logging.getLogger("ds").addHandler(self)
        return self

    def __exit__(self, *_):
        logging.getLogger("ds").removeHandler(self)
        logging.getLogger("ds").setLevel(self.was)


def go(g, at, seconds=0.6):
    from ds.world.life import START_SECONDS
    g.server.world.player_moved(tuple(at))
    g.play(seconds=max(seconds, START_SECONDS + 0.5 - g.server.world.life_clock))      # nothing comes in the first seconds of a join


def find(doors, kind=None, swings=False, facing=180.0, place_kind=None, within=4.0):
    """(place, key) of the door whose leaf stands most squarely across the stand-in game's look: it always looks along +X.
    facing 180: the player stands on the side the door does not swing to."""
    best = None
    for place in doors.places:
        if place_kind and place.kind != place_kind:
            continue
        for door in doors._make(place):
            if door.swings != swings or (kind and door.kind != kind):
                continue
            off = abs(D._norm(door.shut - facing))
            if best is None or off < best[0]:
                best = (off, place, door.key, door.at)
    assert best is not None and best[0] < within, best
    return best[1:]


def before(g, door, back=170.0, seconds=0.6):
    """The player stands before the door's button and looks at it."""
    button = P.shown(g.server.world, door.number) if door.number is not None else None
    dot = button.place() if button is not None else door.middle(door.part)
    go(g, (dot[0] - back, dot[1], door.at[2]), seconds)


def a_door(g, **which):
    """A door that stands in the game, the player before it."""
    doors = g.server.world.doors
    place, key, at = find(doors, **which)
    go(g, (at[0] - 200.0, at[1], at[2]), 1.5)
    door = next(d for d in doors.rows[place.key] if d.key == key)
    assert door.number is not None and door.number in g.server.world.things, "the nearest door is in the game"
    before(g, door)
    return door


def tap(g, seconds=0.4):
    g.play(F, seconds=0.13)                              # a tap, as a finger does it
    g.play(seconds=seconds)


def turned(g, door) -> float:
    """How far the leaf is turned from its shut place, as the game is told."""
    return D._norm(g.server.world.things[door.number].entity.rotation[1] - door.shut)


def bits(writer):
    return None if writer is None else (writer.num_bits, writer.to_bytes())


def ok(g):
    assert not g.faults.lines, g.faults.lines


# ---- the data ------------------------------------------------------------------------------------------------------
def test_the_data_is_the_games_own():
    data = D.layouts()
    assert sum(len(rows) for rows in data["places"].values()) == 1587 and len(data["places"]) == 84
    assert {key: D.mesh_of(row) for key, row in data["kinds"].items()} == MESHES
    for key, row in data["kinds"].items():
        for word in ("open", "push", "close"):
            if key.startswith("saloon") and word != "open":
                continue
            found = sound.number_of(row[word])
            assert found is not None and found[1] is None, (key, word, "a sound of the game's own dictionary: nothing is announced")
    assert all(row[0] in data["kinds"] and len(row) == 5 for rows in data["places"].values() for row in rows)
    assert P.KINDS[D.SHUT].word == (P.GAME, "DR_Door.InteractPrompt.Open") and P.KINDS[D.OPEN].word == (P.GAME, "DR_Door.InteractPrompt.Close")
    assert P.KINDS[D.SHUT].dot == (0.1, 67.8, 122.9), "the socket UI_Interact"
    print(f"1587 doors in 84 kinds of places, 11 meshes and 28 sounds with numbers of the game's own: OK")


def test_the_leaf_is_where_the_game_has_it():
    """READ DR_Door: from the hinge to +Y, and it opens to -X (sign +1) by a quarter."""
    door = D.Door("x", "wood_2", {"sort": "door", "angle": 90.0}, (100.0, 200.0, 0.0), 0.0)
    assert door.leaf(0.0) == ((100.0, 200.0), (100.0, 335.6))
    hinge, end = door.leaf(1.0)
    assert abs(end[0] - (100.0 - 135.6)) < 1e-6 and abs(end[1] - 200.0) < 1e-6
    kit = D.Door("k", "built", {"sort": "door", "angle": 90.0}, (0.0, 0.0, 0.0), 0.0, sign=-1.0)
    assert abs(kit.leaf(1.0)[1][0] - 135.6) < 1e-6, "a kit piece opens to the other side (OpenCounterClockwise)"
    assert D._cross((50.0, 250.0), (150.0, 250.0), *door.leaf(0.0)) == 0.5
    assert D._cross((50.0, 400.0), (150.0, 400.0), *door.leaf(0.0)) is None, "past its free end"


# ---- off -----------------------------------------------------------------------------------------------------------
def test_off_nothing_is_there():
    with Started(**{**ON, "ALTA_DOORS": "0", "ALTA_BANDITS": "1"}) as g:
        s, w = g.server, g.server.world
        assert getattr(w, "doors", None) is None
        keys = [F]
        assert D.feed_input(s, keys, 0.0, False) is keys
        assert not isinstance(s.combat.trace, hooks.Hooks) and not isinstance(s.combat.in_reach, hooks.Hooks)
        assert not isinstance(s.combat.bandits.sees, hooks.Hooks)
        many = len(w.things)
        place = next(p for p in w.outposts.places if p.kind == "WesternTown")
        go(g, place.at, 2.0)
        assert len(w.things) == many and "doors are off" in g.say("/door")
        ok(g)
    with Started(**ON) as g:                             # on, but none of the further switches: no list is hung into the fight
        s = g.server
        assert s.world.doors is not None and not isinstance(s.combat.trace, hooks.Hooks)
    print("without the switch: no doors, no key, no hook: OK")


SESSION = '''
import hashlib, os, sys
sys.path.insert(0, ".")
from tests.test_trade_play import Started
from tests.test_town_chests import go
import random
random.seed(7)
with Started(ALTA_OUTPOSTS="1", ALTA_PROMPTS="1", ALTA_SOUNDS="1", ALTA_SPAWNS="0", ALTA_WILDLIFE="0", ALTA_BUILDING="1",
             ALTA_BUILD_MENU="1", **{more!r}) as g:
    s, w = g.server, g.server.world
    place = next(p for p in w.outposts.places if p.kind == "WesternTown")
    go(g, place.at, 2.0)
    g.play(25, seconds=0.13)
    g.play(seconds=0.5)
    go(g, (place.at[0] + 900.0, place.at[1], place.at[2]), 1.0)
    g.play(25, seconds=0.13)
    s.combat.fire("pistol_single_action", aiming=True)
    g.play(seconds=1.0)
    sent = [b["payload"] for b in g.game.bunches() if b["channel"] == 3]
    print("SENT", len(sent), len(w.things), hashlib.sha256(b"".join(sent)).hexdigest())
'''


def session(root, **more):
    out = subprocess.run([sys.executable, "-B", "-c", SESSION.replace("{more!r}", repr(more))], capture_output=True, text=True, cwd=str(root),
                         env={**{k: v for k, v in os.environ.items() if not k.startswith("ALTA_") or k == "ALTA_WORLD_PACKETS"},
                              "PYTHONHASHSEED": "0", "PYTHONPATH": str(root), "PYTHONDONTWRITEBYTECODE": "1"})
    line = next((x for x in out.stdout.splitlines() if x.startswith("SENT")), None)
    assert line is not None, out.stderr[-1500:]
    return line.split()[1:]


def base_folder():
    """What every copy of swarm 12 started from: beside the worker's folder, or under the project when the work is merged."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        for found in (parent / "base", parent / "emulator_out" / "swarm12" / "base"):
            if (found / "ds" / "server.py").is_file() and not (found / "ds" / "world" / "doors.py").exists():
                return found
    return None


def test_off_the_same_bytes_as_before():
    """A walk into a town, F, a shot: every byte the game is sent is the same as from the server this work started from. Each
    in a program of its own. And with the doors on the bytes are others: the walk does meet doors."""
    mine = Path(__file__).resolve().parents[1]
    off = session(mine)
    assert int(off[0]) > 100
    assert session(mine, ALTA_DOORS="0", ALTA_DOOR_SWING="0", ALTA_DOOR_SOUNDS="0", ALTA_DOOR_SOLID="0", ALTA_DOOR_SHOTS="0",
                   ALTA_DOOR_FOLK="0", ALTA_DOOR_NOISE="0", ALTA_DOOR_SALOON="0", ALTA_DOOR_BUILT="0",
                   ALTA_DOOR_COLLIDES="0") == off
    on = session(mine, ALTA_DOORS="1")
    assert on != off and int(on[1]) > int(off[1]), (on, off)
    base = base_folder()
    if base is None:
        print("     (the folder emulator_out/swarm12/base is not there: compared with the switches written out as off only)")
        return
    was = session(base)
    assert was == off, (was, off)
    print(f"off: {off[0]} messages, the same bytes as from {base.name} ({off[2][:12]}); on they differ: OK")


START_FILE = '''
import hashlib, json, math, random, re, sys
sys.path.insert(0, ".")
random.seed(7)
_R, _n = random.Random, [0]
class Seeded(_R):                                        # every generator the server makes for itself: the same dice in each program
    def __init__(self, x=None):
        if x is None:
            _n[0] += 1
            x = 1000 + _n[0]
        super().__init__(x)
random.Random = random.SystemRandom = Seeded
bat = dict(re.findall(r'^set "(ALTA_\\w+)=([^"]*)"', open({bat!r}, encoding="utf-8").read(), re.M))
for name in {less!r}:                                    # the lines taken out of the start file for this visit
    bat.pop(name, None)
bat["ALTA_START_KIT"] = "test"
from ds.unreal import bunch
from ds.server import DSProtocol, world_packets
DSProtocol.WORLD_MESSAGE_BITS_MAX = bunch.SPLIT_PIECE_BITS * world_packets(bat.get("ALTA_WORLD_PACKETS"))
from tests.test_persistence import One
from tests.test_rejoin import Clock
from ds.world.townsfolk import _turned
rows = json.load(open({doors!r}, encoding="utf-8"))["places"]["WesternTown"]
with Clock() as clock:
    v = One("", clock, **{**bat, **{more!r}}).join(seconds=4.0)
    s, w = v.s, v.world
    place = next(p for p in w.outposts.places if p.kind == "WesternTown" and p.source == "read")
    for kind, x, y, z, yaw in rows[:6]:                  # to six doors: F, through the doorway and back, F
        at, t = _turned(place, x, y, z, yaw)
        r = math.radians(t)
        mx, my, ax, ay = at[0] - 67.8 * math.sin(r), at[1] + 67.8 * math.cos(r), math.cos(r), math.sin(r)
        v.play((at[0] - 200 * ax, at[1] - 200 * ay, at[2]), 1.5)
        v.play((mx - 60 * ax, my - 60 * ay, at[2]), 0.6)
        v.play(None, 0.13, 25)
        v.play(None, 0.5)
        v.play((mx + 60 * ax, my + 60 * ay, at[2]), 0.3)
        v.play((mx - 60 * ax, my - 60 * ay, at[2]), 0.3)
        v.play(None, 0.13, 25)
        v.play(None, 0.4)
    s.combat.fire("pistol_single_action", aiming=True)
    v.play(None, 1.0)
    here = w.player.position
    v.game.leave()
    v.join(seconds=1.0)
    v.play(here, 3.0)
    v.play(None, 0.13, 25)
    v.play(None, 1.0)
    sent = [d for d, a in s.transport.sent]
    print("SENT", len(sent), len(w.things), hashlib.sha256(b"|".join(sent)).hexdigest())
'''


OWN = ("ALTA_DOORS", D.SHOWN, D.SWING, D.SOUNDS, D.SOLID, D.SHOTS, D.FOLK, D.NOISE, D.SALOON, D.BUILT, D.COLLIDES, D.NAME, D.AIM)


def test_off_the_same_bytes_with_the_start_file():
    """The same with every switch of run_everything.bat: a visit to six doors of a town, F at each, a walk through each doorway,
    a shot, a leave and a join. Every datagram to the game is the same as from the server this work started from. The dice are
    seeded: unseeded, two runs of the SAME server differ (the checker of swarm 12: 7,019 and 7,025 datagrams from base).
    Since 25 December the start file sets the doors' own switches, and those of the sixteen other groups of swarm 12, which
    the server this work started from does not know (MEASURED: with them 6,920 datagrams, without them 6,919). So "off" is
    the start file with the doors' own lines taken out, and it is proven in two steps:
    1. today's whole start file: the doors' lines taken out, or written out as off, are the same bytes; as it is, or with
       ALTA_DOORS=1 alone, they are others;
    2. today's start file without the lines that came after the base, played by the base's server and by this one with the
       doors written out as off: the same bytes."""
    mine = Path(__file__).resolve().parents[1]
    today = mine / "switches/base_switches.bat"
    if not today.is_file():
        print("     (no run_everything.bat beside the tests: not compared)")
        return
    program = START_FILE.replace("{doors!r}", repr(str(D.FILE))).replace("{bat!r}", repr(str(today)))
    names = tuple(name for name in OWN if name != D.SHOWN)               # a number, not a switch: "0" is no word for it

    def played(root, less=(), **more):
        out = subprocess.run([sys.executable, "-B", "-c", program.replace("{less!r}", repr(sorted(less))).replace("{more!r}", repr(more))],
                             capture_output=True, text=True, cwd=str(root),
                             env={**{k: v for k, v in os.environ.items() if not k.startswith("ALTA_") or k == "ALTA_WORLD_PACKETS"},
                                  "PYTHONHASHSEED": "0", "PYTHONPATH": str(root), "PYTHONDONTWRITEBYTECODE": "1"})
        line = next((x for x in out.stdout.splitlines() if x.startswith("SENT")), None)
        assert line is not None, out.stderr[-1500:]
        return line.split()[1:]
    zeros = {name: "0" for name in names}
    off = played(mine, less=OWN)                         # the start file without the doors' own lines
    assert int(off[0]) > 1000
    assert played(mine, **zeros) == off, "written out as off is the same as not written"
    from ds import switches
    bat = start_file()
    word = bat.get(D.SWITCH, "").strip().lower()
    if word in ("stand", "button") or switches.is_on(word):
        assert played(mine) != off, "the start file as it is has the doors on: the same visit meets doors"
    elif not any(switches.is_on(bat.get(name, ""), other=True) for name in names):
        assert played(mine) == off, "the start file as it is: no door switch is on in it"
    on = played(mine, **{**zeros, "ALTA_DOORS": "1"})
    assert on != off, "with the doors on the same visit meets doors"
    base = base_folder()
    if base is None:
        print("     (the folder emulator_out/swarm12/base is not there: compared with the switches written out as off only)")
        return
    later = sorted(set(bat) - set(start_file(base / "run_everything.bat")))          # the base's server does not know these
    assert not set(OWN) & (set(bat) - set(later)), "the start file this work started from has no line of the doors"
    was, now = played(base, less=later), played(mine, less=later, **zeros)
    assert int(was[0]) > 1000 and was == now, (was, now)
    print(f"the start file, doors off: {off[0]} datagrams, taken out or written out as off; without the {len(later)} lines that came "
          f"after {base.name}: {now[0]} datagrams, the same bytes as from {base.name} ({now[2][:12]}); on they differ: OK")


# ---- they stand ----------------------------------------------------------------------------------------------------
def test_they_come_near_the_player_and_go():
    with Started(**ON) as g:
        w = g.server.world
        doors = w.doors
        place = next(p for p in doors.places if p.kind == "WesternTown")
        far, room = len(w.things), w.used_bits()
        go(g, place.at, 3.0)
        rows = doors.rows[place.key]
        assert len(rows) == 53, "every door of the town is known"
        shown = [d for d in rows if d.number is not None]
        assert 0 < len(shown) <= D.MOST and len(w.things) >= far + len(shown)
        assert w.used_bits() - room >= len(shown) * w.THING_BITS
        me = w.player.position
        assert all(math.dist(d.at, me) <= D.SHOW for d in shown)
        hidden = [d for d in rows if d.number is None and math.dist(d.at, me) <= D.SHOW]
        assert len(shown) == D.MOST or not hidden, "all that are near, or as many as may be there"
        if hidden:
            assert max(math.dist(d.at, me) for d in shown) <= min(math.dist(d.at, me) for d in hidden) + D.NEARER
        for door in shown:
            thing = w.things[door.number]
            assert thing.key == L.BAG_CARRIER and thing.place == door.at and thing.entity.rotation[1] == door.shut
            at = next(f for f in range(thing.entity.appear_frame, thing.entity.appear_frame + 8) if thing.entity.ds_data(f) is not None)
            like = spawns.build_entity(L._spawn(L.BAG_CARRIER, L.placed(MESHES[door.kind]), door.at, door.shut), door.number, at)
            assert thing.entity.archetype == like.archetype and bits(thing.entity.ds_data(at)) == bits(like.ds_data(at)), "the form of a put-up tent"
            button = P.shown(w, door.number)
            assert (button is None) == door.swings and (door.swings or button.kind == D.SHUT and button.live)
        numbers = [d.number for d in shown]
        go(g, (place.at[0] + 60_000.0, place.at[1], place.at[2]), 1.0)
        assert not doors.by_number and not any(n in w.things for n in numbers) and place.key in doors.rows
        assert w.used_bits() == room and len(w.things) == far
        go(g, (place.at[0] + 60_000.0, place.at[1], place.at[2]), D.SLEEPS_AFTER)
        assert place.key not in doors.rows, "and the place is forgotten when he stays away"
        ok(g)
    print(f"{len(shown)} of the 53 doors of a town stand near the player, each {w.THING_BITS} bits, and go when he leaves: OK")


def test_how_many_is_a_setting():
    with Started(ALTA_DOORS_SHOWN="3", **ON) as g:
        doors = g.server.world.doors
        place = next(p for p in doors.places if p.kind == "WesternTown")
        go(g, place.at, 3.0)
        assert len(doors.by_number) == 3
        first = set(doors.by_number.values())
        other = max(doors.rows[place.key], key=lambda d: math.dist(d.at, place.at))
        go(g, (other.at[0] - 200.0, other.at[1], other.at[2]), 2.0)
        assert len(doors.by_number) == 3 and other.number is not None and first != set(doors.by_number.values()), "the nearest ones"
        ok(g)


def test_no_room_is_no_error():
    with Started(**ON) as g:
        w = g.server.world
        w.room_bits = w.used_bits() + 2_000
        place = next(p for p in w.doors.places if p.kind == "WesternTown")
        go(g, place.at, 3.0)
        assert len(w.doors.by_number) <= 2 and not g.faults.lines, g.faults.lines


def test_stand_is_only_the_meshes():
    with Started(**{**ON, "ALTA_DOORS": "stand"}) as g:
        w = g.server.world
        place, key, at = find(w.doors)
        go(g, (at[0] - 200.0, at[1], at[2]), 1.5)
        door = next(d for d in w.doors.rows[place.key] if d.key == key)
        assert door.number in w.things and P.shown(w, door.number) is None
        before(g, door)
        tap(g)
        assert not door.open and turned(g, door) == 0.0
        assert g.say("/door use") == "That door does not open now."
        ok(g)


def form(thing, number, mesh, more: int = 0):
    """(what the game was sent for this thing, what a put-up mesh with these further bits of script 36 is)."""
    at = next(f for f in range(thing.entity.appear_frame, thing.entity.appear_frame + 8) if thing.entity.ds_data(f) is not None)
    script, branch, values = L.placed(mesh)
    like = spawns.build_entity(L._spawn(L.BAG_CARRIER, (script, branch | more, values), thing.place, thing.entity.rotation[1]), number, at)
    return bits(thing.entity.ds_data(at)), bits(like.ds_data(at))


def test_button_is_the_meshes_and_the_button_and_no_f():
    """ALTA_DOORS=button, the step between stand and 1: the button is there, F is not heard."""
    with Started(**{**ON, "ALTA_DOORS": "button"}) as g:
        w = g.server.world
        door = a_door(g)
        sign = g.server._aim.sign
        assert sign.at is not None and sign.at[0] == door.number and sign.number is not None and P.shown(w, door.number).kind == D.SHUT
        tap(g)
        assert not door.open and turned(g, door) == 0.0 and P.shown(w, door.number).kind == D.SHUT
        assert g.say("/door use") == "That door does not open now."
        assert D.level() == "button"
        ok(g)


def test_the_buttons_form_is_a_chests_without_the_name():
    """What the report must not call SEEN: script 6 goes out with its three bits and NO member. A chest's has the name in member 0."""
    from ds.world import sim
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    door, chest = P.sign_scripts(D.SHUT, None), P.sign_scripts("chest", (P.CONTENT, "LootContainer_Chest_AmmoCrate.Name"))
    assert [s["script"] for s in door] == [s["script"] for s in chest] == [P.THING, P.NAME, P.SPOT]
    assert [s["state"]["branch_value"] for s in door] == [s["state"]["branch_value"] for s in chest], "the same bits"
    assert sorted(door[0]["state"]["var_values"]) == sorted(chest[0]["state"]["var_values"]), "the same members of script 10"
    assert door[1]["state"]["var_values"] == {} and sorted(chest[1]["state"]["var_values"]) == [0], "and no name"
    assert P.KINDS[D.SHUT].name is None and P.KINDS[D.OPEN].name is None
    from ds.world.body_anim import dictionary_number
    assert dictionary_number("DR_Door.InteractPrompt.Open") == 452 and dictionary_number("DR_Door.InteractPrompt.Close") == 874
    assert not [r for r in sim.ADIC_RECORDS if isinstance(r, str) and "door" in r.lower() and r.endswith(".Name")], "the game has no name text for a door"


def test_the_games_own_collision_has_its_switch():
    """ALTA_DOOR_COLLIDES: bit 47 of script 36, the bit ALTA_PLACE_SOLID sends for what a player puts up. Without it: as before."""
    from ds.world import placing
    assert D.HAS_COLLISION == placing.SOLID == 1 << 47
    for word, more in (("1", D.HAS_COLLISION), ("0", 0)):
        with Started(ALTA_DOOR_COLLIDES=word, **ON) as g:
            w = g.server.world
            place = next(p for p in w.doors.places if p.kind == "WesternTown")
            go(g, place.at, 3.0)
            shown = [d for d in w.doors.rows[place.key] if d.number is not None]
            assert shown
            for door in shown:
                sent, like = form(w.things[door.number], door.number, MESHES[door.kind], 0 if door.swings else more)
                assert sent == like, (word, door.kind)
                plain = form(w.things[door.number], door.number, MESHES[door.kind])[1]
                assert (sent != plain) == bool(more and not door.swings) and sent[0] == plain[0], "one bit more, and not one bit longer"
            ok(g)
    print("ALTA_DOOR_COLLIDES sends bit 47 of script 36 and nothing else; without it the form of a put-up tent: OK")


# ---- /door ---------------------------------------------------------------------------------------------------------
TP = re.compile(r"/tp (-?\d+) (-?\d+) (-?\d+), looking to (-?\d+) degrees and (-?\d+) down")


def off_the_middle(eye, dot, pitch, yaw) -> float:
    p, t = math.radians(pitch), math.radians(yaw)
    ahead, to = (math.cos(p) * math.cos(t), math.cos(p) * math.sin(t), math.sin(p)), tuple(d - e for d, e in zip(dot, eye))
    return math.degrees(math.acos(max(-1.0, min(1.0, sum(a * b for a, b in zip(ahead, to)) / math.hypot(*to)))))


def test_door_names_one_place_from_which_both_buttons_show():
    """The place and the look /door gives, for every door with a key of a town, shut and open, landed and as /tp puts him
    (10 above the floor): the dot is within the game's 200 units of the head and 15 degrees of the middle of the picture, and the
    server's own choice (prompts.Aim) is this door."""
    with Started(**ON) as g:
        s, w = g.server, g.server.world
        doors = w.doors
        place = next(p for p in doors.places if p.kind == "WesternTown")
        go(g, place.at, 3.0)
        rows = [d for d in doors.rows[place.key] if not d.swings]
        farthest, most_off, kinds, checked = 0.0, 0.0, set(), 0
        for door in rows:
            sort = "/door bars" if door.bars else "/door"
            go(g, doors.stand(door, 200.0), 1.5)
            if doors.nearest(doors.sort_of(door))[1] is not door:
                continue                                 # another doorway is nearer to this spot
            assert door.number is not None and not door.open, door.key
            lines = [g.say(sort)]
            assert "shut" in lines[0] and "not in the game" not in lines[0] and "%.0f %.0f %.0f" % door.at in lines[0], lines[0]
            for state in ("shut", "open"):
                x, y, z, yaw, down = (float(v) for v in TP.search(lines[-1]).groups())
                assert (x, y, z) == tuple(float("%.0f" % v) for v in (*doors.stand(door)[:2], door.at[2] + D.LIFT))
                for lift in (0.0, D.LIFT):
                    go(g, (x, y, door.at[2] + lift), 0.3)
                    aim = P.aim(s)
                    dot = P.shown(w, door.number).place()
                    assert math.dist(dot, doors.dot(door)) < 1e-6, "the dot /door looks at is the button's"
                    far, off = math.dist(aim.eye(), dot), off_the_middle(aim.eye(), dot, -down, yaw)
                    assert far <= P.REACH - 15.0 and off <= P.CONE - 5.0, (door.key, state, lift, far, off)
                    assert aim.target(-down, yaw) == door.number, (door.key, state, lift)
                    farthest, most_off = max(farthest, far), max(most_off, off)
                if state == "shut":
                    assert g.say(sort + " use", 0.6) == "The door is open."
                    lines.append(g.say(sort))
                    assert "open" in lines[1] and TP.search(lines[1]).groups()[:3] == TP.search(lines[0]).groups()[:3], "the same place"
                    assert TP.search(lines[1]).groups()[3:] != TP.search(lines[0]).groups()[3:], "and another look"
            assert g.say(sort + " use", 0.6) == "The door is shut."
            kinds.add(door.kind)
            checked += 1
        assert len(kinds) >= 3 and "jail" in kinds and checked >= len(rows) - 4, (kinds, checked, len(rows))
        ok(g)
    assert abs(math.hypot(D.STAND - D.DOT[0], P.HEAD - D.DOT[2]) - 97.3) < 0.5, "the shut leaf's dot from the head"
    print(f"/door: one place for the shut and the open leaf of {checked} doors of {len(kinds)} kinds; the dot is at most {farthest:.0f} of 200 units "
          f"from the head and {most_off:.1f} of 15 degrees off the look it names: OK")


def test_door_is_for_a_door_with_a_key_and_finds_one_from_anywhere():
    with Started(**ON) as g:
        s, w = g.server, g.server.world
        doors = w.doors
        assert not doors.rows, "at the world's start no place with doors is awake"
        said = g.say("/door")
        found = doors.nearest()
        assert found is not None and found[2] is not None and found[2].name in said and "sleeps until you are there" in said, said
        assert "not in the game now" in said and TP.search(said), "and it says where to go"
        assert "go within 4 m" in g.say("/door use") and not doors.rows, "asking wakes nothing"
        x, y, z = (float(v) for v in TP.search(said).groups()[:3])
        go(g, (x, y, z - D.LIFT), 2.0)
        again = g.say("/door")
        assert "sleeps" not in again and "not in the game" not in again and "is 0.9 m away and shut" in again, again
        assert TP.search(again).groups() == TP.search(said).groups(), "the same door, the same place"
        # in the middle of a town the nearest door is a saloon's leaf: /door is for one F opens
        place = next(p for p in doors.places if p.kind == "WesternTown")
        go(g, place.at, 3.0)
        rows = doors.rows[place.key]
        me = w.player.position
        nearest = min(rows, key=lambda d: math.dist(d.at, me))
        assert nearest.swings, "the checker's place: a leaf of the saloon is the nearest door"
        said = g.say("/door")
        assert "door with a key" in said and "swings by itself" not in said and doors.nearest()[1].kind not in ("saloon_a", "saloon_b", "jail")
        assert "leaf of a saloon (saloon_" in g.say("/door saloon") and "door of bars (jail)" in g.say("/door bars")
        assert "Not done" in g.say("/door open") and "Not done" in g.say("/door go use")
        ok(g)


def test_door_look_turns_the_view_in_a_test_run():
    with Started(ALTA_TEST_VIEW="1", **ON) as g:
        s, w = g.server, g.server.world
        door = a_door(g)
        go(g, w.doors.stand(door))
        pitch, yaw = w.doors.looks(door, w.player.position)
        assert g.say("/door look", 0.0).startswith("The view is turned to") and s._steer["to"] == (round(pitch, 1), round(yaw, 1))
        assert abs(pitch + 22.4) < 0.2 and s._steer["aim"]() == s._steer["to"] and s._steer["thing"]()
        assert g.say("/door through", 0.0).startswith("The view is turned to 0 up") and s._steer["to"][0] == 0.0
        s._steer = None
    with Started(**ON) as g:
        door = a_door(g)
        go(g, g.server.world.doors.stand(door))
        said = g.say("/door look")
        assert "pitch -22, yaw " in said and "ALTA_TEST_VIEW=1" in said and getattr(g.server, "_steer", None) is None, said


# ---- F -------------------------------------------------------------------------------------------------------------
def test_f_opens_it_and_f_shuts_it():
    with Started(**ON) as g, Said() as said:
        w = g.server.world
        door = a_door(g)
        sign = g.server._aim.sign
        assert sign.at is not None and sign.at[0] == door.number and sign.number is not None, "the game's button is on the door he looks at"
        assert P.shown(w, door.number).kind == D.SHUT
        tap(g)
        assert door.open and turned(g, door) == 90.0 * door.sign and P.shown(w, door.number).kind == D.OPEN, "one tap: open, and the word is Close"
        assert any("opens (F)" in x for x in said.lines)
        g.play(seconds=1.0)
        assert door.open, "it stays open"
        before(g, door)                                  # the button went with the leaf
        tap(g)
        assert not door.open and turned(g, door) == 0.0 and P.shown(w, door.number).kind == D.SHUT
        before(g, door)
        g.play(F, seconds=1.5)                           # held down: once
        assert door.open
        g.play(seconds=0.3)
        ok(g)
    print("a tap on F opens the door a quarter, the button says Close, a tap shuts it; a held key counts once: OK")


def test_the_button_has_a_name_with_its_switch():
    """ALTA_DOOR_NAME: script 6 carries the game's own word for doors, as a chest's button carries the chest's (SEEN there)."""
    for word, name in (("1", D.CALLED), ("0", None)):
        with Started(**ON, ALTA_DOOR_NAME=word) as g:
            w = g.server.world
            door = a_door(g)
            assert P.shown(w, door.number).name == name
            values = P.sign_scripts(D.SHUT, P.shown(w, door.number).name)[1]["state"]["var_values"]
            assert sorted(values) == ([0] if name else [])
            assert g.server._aim.sign.number is not None and not g.server._aim.sign.broken, "the button is in the game"
            tap(g)
            assert door.open and P.shown(w, door.number).kind == D.OPEN and P.shown(w, door.number).name == name
            assert not g.server._aim.sign.broken
            ok(g)


def test_f_anywhere_on_the_leaf():
    """ALTA_DOOR_AIM: the look meets the leaf beside the dot, farther than 15 degrees from it: F opens the door with it, and not
    without. Past the leaf, or from too far, F is for nobody. The stand-in game always looks along +X."""
    for word in ("1", "0"):
        with Started(**ON, ALTA_DOOR_AIM=word) as g:
            w, aim = g.server.world, g.server._aim
            door = a_door(g)
            x, y, z = w.player.position
            go(g, (door.at[0] - 110.0, y, z))                # near enough for the whole leaf: REACH is 2 m from the head
            feet = w.player.position
            (hx, hy), (ex, ey) = door.leaf(0.0)
            ox, oy, oz = aim.eye()
            dot = w.doors.dot(door)

            def at(share, up):
                """What F is for when he looks at this place of the leaf: 0 its hinge, 1 its free end."""
                tx, ty, tz = hx + (ex - hx) * share, hy + (ey - hy) * share, door.at[2] + up
                pitch = math.degrees(math.atan2(tz - oz, math.hypot(tx - ox, ty - oy)))
                yaw = math.degrees(math.atan2(ty - oy, tx - ox))
                return aim.target(pitch, yaw), off_the_middle((ox, oy, oz), dot, pitch, yaw), (tx, ty, tz)
            assert at(0.5, 122.9)[0] == door.number and P.shown(w, door.number).met is None, "at the dot: as before"
            for share, up in ((0.5, 215.0), (0.05, 122.9), (0.95, 122.9)):
                found, off, place = at(share, up)
                assert off > P.CONE, (share, up, off)
                assert found == (door.number if word == "1" else None), (word, share, up, found)
                if word == "1":
                    assert math.dist(P.shown(w, door.number).place(), place) < 1.0, "the button is where he looks"
            for share, up in ((1.4, 122.9), (-0.4, 122.9), (0.5, 330.0)):
                assert at(share, up)[0] != door.number, (share, up, "past the leaf")
            assert w.doors.met(door, (ox, oy, oz), (-1.0, 0.0, 0.0)) is None, "away from it"
            assert w.player.position == feet
            ok(g)


def test_f_elsewhere_is_not_for_the_door():
    with Started(**ON) as g:
        door = a_door(g)
        x, y, z = g.server.world.player.position
        go(g, (x - 400.0, y, z))                         # too far: REACH is 2 m from the head
        tap(g)
        assert not door.open
        go(g, (door.at[0] + 170.0, y, z))                # behind it, looking away
        tap(g)
        assert not door.open
        ok(g)


def test_not_twice_in_a_third_of_a_second():
    with Started(**ON) as g:
        door = a_door(g)
        assert g.say("/door use", 0.1) == "The door is open."
        assert g.say("/door use", 0.1) == "Not so fast." and door.open
        g.play(seconds=0.4)
        assert g.say("/door use") == "The door is shut." and not door.open
        said = g.say("/door")
        assert "is 1." in said or "is 2." in said or "is 0." in said, said
        assert "shut" in said and "/tp " in said
        ok(g)


def test_it_swings_in_steps():
    with Started(ALTA_DOOR_SWING="1", **ON) as g:
        w = g.server.world
        door = a_door(g)
        used = w.used_bits()
        seen = [abs(turned(g, door))]
        for n in range(14):                              # a tap of four messages, then nothing
            g.play(*([F] if n < 4 else []), seconds=1 / 30)
            seen.append(abs(turned(g, door)))
        assert seen[0] == 0.0 and seen[-1] == 90.0 and sorted(seen) == seen and sorted(set(seen)) == [0.0, 18.0, 36.0, 54.0, 72.0, 90.0], seen
        assert seen.index(90.0) in (7, 8, 9), "READ: 360 degrees a second, so a quarter of a second for the quarter turn"
        assert door.open and P.shown(w, door.number).kind == D.OPEN, "the word changes at once"
        assert w.used_bits() == used <= w.thing_room, "a leaf that turns takes no more of a message than one that stands"
        before(g, door)
        g.play(F, seconds=1 / 30)
        g.play(seconds=1 / 30)
        assert 0.0 < abs(turned(g, door)) < 90.0 and not door.open
        g.play(seconds=0.5)
        assert turned(g, door) == 0.0
        ok(g)
    print(f"with ALTA_DOOR_SWING the leaf goes {sorted(set(round(v) for v in seen))} degrees, 18 every 0.05 s: OK")


def test_it_swings_softly():
    """ALTA_DOOR_SWING=smooth: a new direction for every message, no jump of 18 degrees, there after half a second."""
    with Started(**{**ON, "ALTA_DOOR_SWING": "smooth"}) as g:
        door, seen = a_door(g), []
        for n in range(30):
            g.play(*([F] if n < 4 else []), seconds=1 / 30)
            seen.append(abs(turned(g, door)))
        assert seen[-1] == 90.0 and sorted(seen) == seen and max(b - a for a, b in zip(seen, seen[1:])) < 13.0, seen
        assert len({v for v in seen if 0.0 < v < 90.0}) >= 11 and seen.index(90.0) <= 20, seen
        ok(g)


def test_the_sounds_of_the_door():
    with Started(ALTA_SOUNDS="1", ALTA_DOOR_SOUNDS="1", **ON) as g, Said() as said:
        door = a_door(g)
        tap(g, 1.0)
        opened = [x for x in said.lines if x.startswith("[SOUND] Play_Obj_Door")]
        assert len(opened) == 1 and door.row["open"] in opened[0] and "at %.0f, %.0f" % door.at[:2] in opened[0], said.lines
        before(g, door)
        tap(g, 1.5)
        heard = [x.split()[1] for x in said.lines if x.startswith("[SOUND] Play_Obj_Door")]
        assert heard == [door.row["open"], door.row["push"], door.row["close"]], heard
        ok(g)
    with Started(ALTA_SOUNDS="1", **ON) as g, Said() as said:
        door = a_door(g)
        tap(g, 1.0)
        assert door.open and not [x for x in said.lines if "Play_Obj_Door" in x], "without its switch: no sound"
    print("open, push and close are told at the hinge with the door's own sounds: OK")


# ---- solid ---------------------------------------------------------------------------------------------------------
def test_a_shut_door_stops_the_body_and_an_open_one_does_not():
    """With the game's own report of where the body is (the stand-in's view call), and the server's own way of putting it back."""
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    more = {**ON, "ALTA_PEOPLE": "0", "ALTA_SPAWNS": ""}
    with Clock() as clock:
        v = One("", clock, ALTA_DOOR_SOLID="1", **more).join(seconds=4.0)
        w, tracker = v.world, v.s.body_tracker
        door = near_door(v)
        mx, my, _ = door.middle(0.0)
        here, there = (mx - 60.0, my, door.at[2]), (mx + 60.0, my, door.at[2])
        v.play(here, 0.6)
        assert w.player.position == here and tracker.teleports == 0
        v.play(there, 0.1)                               # the game says he walked through it
        assert w.player.position == here and w.doors.stopped == 1, (w.player.position, here)
        assert tracker.teleports == 1 and tracker.put_at == here, "the game is told with a new TeleportIndex"
        v.play(there, 0.2)                               # the game has not taken it yet: not a second time at once
        assert w.doors.stopped == 1 and w.player.position == here
        v.play(here, 0.8)                                # it has
        assert tracker.jumping is None
        past = math.copysign(200.0, door.at[1] - my)     # past the hinge: the wall there is the map's, not ours
        v.play((mx - 60.0, my + past, door.at[2]), 0.3)
        v.play((mx + 60.0, my + past, door.at[2]), 0.3)
        assert w.doors.stopped == 1 and w.player.position == (mx + 60.0, my + past, door.at[2])
        v.play((mx - 60.0, my + past, door.at[2]), 0.3)
        v.play(here, 0.3)
        assert v.s._command("/door use") == "The door is open."
        v.play(there, 0.3)
        assert w.player.position == there and w.doors.stopped == 1 and tracker.teleports == 1, "open: through"
        v.play(here, 0.5)
        assert v.s._command("/door use") == "The door is shut."
        v.play((here[0], here[1], here[2] + 400.0), 0.3)                 # a floor above it
        v.play((there[0], there[1], there[2] + 400.0), 0.3)
        assert w.doors.stopped == 1
        v.game.leave()
        v = One("", clock, **more).join(seconds=4.0)
        w = v.world
        door = near_door(v)
        mx, my, _ = door.middle(0.0)
        v.play((mx - 60.0, my, door.at[2]), 0.6)
        v.play((mx + 60.0, my, door.at[2]), 0.3)
        assert w.player.position == (mx + 60.0, my, door.at[2]) and w.doors.stopped == 0 and v.s.body_tracker.teleports == 0, \
            "without its switch nobody is put back"
        v.game.leave()
    print("through a shut door: put back, once; through an open one, past it, above it or without the switch: not: OK")


def test_the_servers_own_moves_are_no_walk():
    """The checker's fault: /tp across a shut door was taken back, again and again. A place the SERVER gives comes with a new
    TeleportIndex and is no walk: /tp, and world.move_player as sim.respawn calls it for a bed behind a shut door."""
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    with Clock() as clock, Said() as said:
        v = One("", clock, ALTA_DOOR_SOLID="1", **{**ON, "ALTA_PEOPLE": "0", "ALTA_SPAWNS": ""}).join(seconds=4.0)
        w, tracker = v.world, v.s.body_tracker
        door = near_door(v)
        mx, my, _ = door.middle(0.0)
        here, there = (mx - 100.0, my, door.at[2]), tuple(float("%.0f" % c) for c in (mx + 300.0, my, door.at[2]))     # as /tp reads it
        v.play(here, 0.6)
        assert w.doors.blocks((*here[:2], here[2] + D.BODY), (*there[:2], there[2] + D.BODY), bars=True) is door, "the shut door is between"
        assert "You are moved 4 m" in v.s._command("/tp %.0f %.0f %.0f" % there)
        for n in range(8):                               # the checker's 4 seconds: the game reports itself where it was put
            v.play(there if n else None, 0.5)
            assert w.player.position == there and w.doors.stopped == 0 and tracker.teleports == 1, (n, w.player.position)
        assert tracker.jumping is None
        assert w.move_player(here)                       # waking up on the other side
        for n in range(4):
            v.play(here if n else None, 0.5)
            assert w.player.position == here and w.doors.stopped == 0 and tracker.teleports == 2, n
        assert "You are moved" in v.s._command("/door go")           # and /door go, which is a /tp
        spot = w.player.position
        for n in range(4):
            v.play(spot if n else None, 0.5)
        assert w.player.position == spot and w.doors.stopped == 0 and tracker.teleports == 3 and tracker.jumping is None
        assert spot == tuple(float("%.0f" % c) for c in (*w.doors.stand(door)[:2], door.at[2] + D.LIFT))
        v.play((mx - 60.0, my, door.at[2]), 0.3)         # on his feet he still does not get through
        v.play((mx + 60.0, my, door.at[2]), 0.1)
        assert w.doors.stopped == 1 and w.player.position == (mx - 60.0, my, door.at[2]) and tracker.teleports == 4
        assert not [x for x in said.lines if "is shut: the player is put back" in x][1:], said.lines
        v.game.leave()
    print("a /tp, a waking up and a /door go across a shut door are not taken back; a walk through it still is: OK")


def test_who_lies_down_is_not_put_back():
    """The checker's fault: a falling body that slides across the door line got a new TeleportIndex, which /tp refuses him."""
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    with Clock() as clock:
        v = One("", clock, ALTA_DOOR_SOLID="1", **{**ON, "ALTA_PEOPLE": "0", "ALTA_SPAWNS": ""}).join(seconds=4.0)
        w, tracker = v.world, v.s.body_tracker
        door = near_door(v)
        mx, my, _ = door.middle(0.0)
        here, there = (mx - 40.0, my, door.at[2]), (mx + 60.0, my, door.at[2])
        v.play(here, 0.6)
        w.hurt(10_000.0, "a test of the doors", "test")
        v.play(None, 0.5)
        assert w.health.current <= 0 and w.doors._lies() and "you are down" in v.s._command("/tp 1")
        v.play(there, 0.5)                               # the body slides through the doorway
        assert w.player.position == there and w.doors.stopped == 0 and tracker.teleports == 0, "he lies where the game says"
        v.play(here, 0.5)                                # and back
        assert w.player.position == here and w.doors.stopped == 0 and tracker.teleports == 0
        v.game.leave()


def bandit(g, door, beyond=250.0, back=150.0):
    """A bandit behind the door, the player before it."""
    s, w = g.server, g.server.world
    mx, my, _ = door.middle(0.0)
    go(g, (mx - back, my, door.at[2]))
    have = set(w.things)
    said = g.say(f"/spawn bandit@{back + beyond:.0f},0")
    (number,) = [n for n in w.things if n not in have and w.things[n].kind == "npc"]
    assert abs(w.things[number].place[0] - (mx + beyond)) < 5.0, (said, w.things[number].place, mx)
    w.move_thing(number, (mx + beyond, my, door.at[2]), 180.0)          # on the floor of the house, not on the land under it
    g.play(seconds=0.3)
    return number


def hurt(g, number) -> bool:
    return number in g.server.combat.dead or g.server.world.things[number].health is not None


def test_a_shut_door_stops_shots_blows_and_looks():
    with Started(ALTA_DOOR_SHOTS="1", ALTA_BANDITS="1", **ON) as g, Said() as said:
        s, w = g.server, g.server.world
        assert isinstance(s.combat.trace, hooks.Hooks) and s.combat.trace.listed() == [(70, "doors", "around")]
        door = a_door(g)
        number = bandit(g, door)
        s.combat.bandits._count()
        mind = s.combat.bandits.minds[number]
        feet = s.combat.feet()
        assert not s.combat.bandits.sees(mind, feet), "he does not see through it"
        s.combat.fire("pistol_single_action", aiming=True)
        g.play(seconds=0.5)
        assert not hurt(g, number) and w.doors.shots_stopped == 1 and any("a shot stops at" in x for x in said.lines)
        from ds.world.bandits import BODY, HEAD
        assert s.combat.trace(mind.eye(), (-1.0, 0.0, 0.0), mind.shot, [(0, feet, (HEAD, BODY))])[0] is None, "nor does his shot go through"
        assert g.say("/door use") == "The door is open."
        assert s.combat.bandits.sees(mind, feet), "open: he sees"
        assert s.combat.trace(mind.eye(), (-1.0, 0.0, 0.0), mind.shot, [(0, feet, (HEAD, BODY))])[0] is not None
        stopped = w.doors.shots_stopped
        s.combat.fire("pistol_single_action", aiming=True)
        g.play(seconds=0.5)
        assert hurt(g, number) and w.doors.shots_stopped == stopped, "open: the shot hits"
        ok(g)
    with Started(ALTA_DOOR_SHOTS="1", **ON) as g:
        s, w = g.server, g.server.world
        door = a_door(g)
        number = bandit(g, door, beyond=40.0, back=60.0)                # an arm's length apart, the leaf between them
        from ds.world import combat as C
        assert s.combat.in_reach(C.BLOWS["fists"], (1.0, 0.0, 0.0)) == [], "no fist through a shut door"
        g.say("/door use")
        assert s.combat.in_reach(C.BLOWS["fists"], (1.0, 0.0, 0.0)) == [number]
        g.say("/door use", 0.5)
        assert not hurt(g, number) and s.combat.strike(number, 10.0) and hurt(g, number), "what is no shot and no blow (a command) is not stopped"
        ok(g)
    with Started(ALTA_BANDITS="1", **ON) as g:
        s, w = g.server, g.server.world
        door = a_door(g)
        number = bandit(g, door)
        s.combat.bandits._count()
        assert s.combat.bandits.sees(s.combat.bandits.minds[number], s.combat.feet()), "without its switch a door hides nobody"
    print("shut: no shot, no fist, no look and no shot of a bandit through it; open: all of them: OK")


def test_the_bandits_who_move_in_a_fight_do_not_see_through_it_either():
    """run_everything.bat has ALTA_BANDITS_FIGHT=1: another class of bandits, the same list."""
    with Started(ALTA_DOOR_SHOTS="1", ALTA_BANDITS="back", ALTA_BANDITS_FIGHT="1", **ON) as g:
        s, w = g.server, g.server.world
        them = s.combat.bandits
        assert type(them).__name__ != "Bandits" and isinstance(them.sees, hooks.Hooks) and them.sees.listed() == [(70, "doors", "around")]
        door = a_door(g)
        number = bandit(g, door)
        them._count()
        mind = them.minds[number]
        assert not them.sees(mind, s.combat.feet())
        g.say("/door use")
        assert them.sees(mind, s.combat.feet())
        ok(g)


def test_bars_stop_the_body_only():
    with Started(ALTA_DOOR_SHOTS="1", ALTA_DOOR_SOLID="1", ALTA_BANDITS="1", **ON) as g:
        s, w = g.server, g.server.world
        door = a_door(g, kind="jail")
        number = bandit(g, door)
        s.combat.bandits._count()
        assert s.combat.bandits.sees(s.combat.bandits.minds[number], s.combat.feet()), "one sees through bars"
        mx, my, _ = door.middle(0.0)
        a, b = (mx - 60.0, my, door.at[2] + 90.0), (mx + 60.0, my, door.at[2] + 90.0)
        assert w.doors.blocks(a, b) is None and w.doors.blocks(a, b, bars=True) is door, "and does not walk through them"
        s.combat.fire("pistol_single_action", aiming=True)
        g.play(seconds=0.5)
        assert hurt(g, number) and w.doors.shots_stopped == 0, "a shot goes through bars"
        ok(g)


# ---- people --------------------------------------------------------------------------------------------------------
def test_it_opens_for_the_people_of_the_place():
    with Started(ALTA_DOOR_FOLK="1", **ON) as g, Said() as said:
        s, w = g.server, g.server.world
        door = a_door(g)
        number = bandit(g, door, beyond=600.0)
        g.play(seconds=1.0)
        assert not door.open, "he is 6 m away"
        mx, my, _ = door.middle(0.0)
        w.move_thing(number, (mx + 100.0, my, door.at[2]), 180.0)
        g.play(seconds=0.6)
        assert door.open and door.auto and turned(g, door) == 90.0 * door.sign and any("for somebody of the place" in x for x in said.lines)
        w.move_thing(number, (mx - 100.0, my, door.at[2]), 180.0)     # through it
        g.play(seconds=0.6)
        assert door.open
        w.move_thing(number, (mx - 700.0, my + 500.0, door.at[2]), 180.0)
        g.play(seconds=0.6)
        assert door.open, "not before a second has gone by"
        g.play(seconds=1.0)
        assert not door.open and not door.auto and turned(g, door) == 0.0, "it shuts behind him"
        # one the player opened stays open, whoever comes and goes
        before(g, door)
        tap(g)
        assert door.open and not door.auto
        w.move_thing(number, (mx + 100.0, my, door.at[2]), 180.0)
        g.play(seconds=0.6)
        w.move_thing(number, (mx - 700.0, my + 500.0, door.at[2]), 180.0)
        g.play(seconds=2.0)
        assert door.open
        before(g, door)
        tap(g)
        assert not door.open
        # he dies in the doorway: it stays open
        w.move_thing(number, (mx + 100.0, my, door.at[2]), 180.0)
        g.play(seconds=0.6)
        assert door.open and door.auto
        s.combat.strike(number, 10_000.0)
        g.play(seconds=3.0)
        assert door.open and not door.auto, "READ: a requester who died leaves it open"
        ok(g)
    print("a door opens for one of the place who comes to it, shuts a second behind him, and stays open when he dies there: OK")


def test_who_stands_before_a_door_does_not_hold_it():
    """A guard whose post is before a door: the player can shut it, and it opens when he walks."""
    with Started(**{**ON, "ALTA_DOOR_FOLK": "1", "ALTA_BANDITS": ""}) as g:
        s, w = g.server, g.server.world
        door = a_door(g)
        w.doors._folk()
        mx, my, _ = door.middle(0.0)
        number = bandit(g, door, beyond=100.0)
        w.move_thing(number, (mx + 100.0, my, door.at[2]), 180.0)
        if door.open:                                    # he came: now as if he had been there before the player
            w.doors.swing(door, False)
        w.doors._walks.clear()
        g.play(seconds=3.0)
        assert math.dist(w.things[number].place[:2], (mx, my)) < 150.0 and not door.open, "he stands there: it stays shut"
        before(g, door)
        tap(g)
        assert door.open and not door.auto
        before(g, door)
        tap(g)
        g.play(seconds=2.0)
        assert not door.open, "and the player can shut it beside him"
        w.move_thing(number, (mx + 70.0, my, door.at[2]), 180.0)
        g.play(seconds=0.6)
        assert door.open and door.auto, "he walks: it opens"
        g.play(seconds=3.0)
        assert door.open, "and does not shut on him while he stands in it"
        ok(g)


def test_folk_beside_the_whole_start_file():
    """run_everything.bat and swarm13_switches.bat together, with and without ALTA_DOOR_FOLK: no fault, what it costs, and the
    man of the place comes through the door."""
    import time
    from tests.test_rejoin import Clock
    new = dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', (Path(__file__).resolve().parents[1] / "switches/swarm13_switches.bat").read_text(encoding="utf-8"), re.M))
    spent = {}
    for word in ("0", "1"):
        with StartFilesRoom(), Clock() as clock, Said() as said:
            v, door, guest = a_run_with_commands(clock, **{**new, "ALTA_BANDITS": "back", "ALTA_DOOR_FOLK": word})
            w = v.world
            mx, my, _ = door.middle(0.0)
            from ds.world import animals
            animals.own_time.since = w.clock             # nobody walks by himself while this is looked at
            try:
                w.move_thing(guest, (mx + 90.0, my, door.at[2]), 180.0)
                v.play(None, 0.8)
                assert door.open == (word == "1")
                w.move_thing(guest, (mx + 900.0, my + 900.0, door.at[2]), 180.0)
                v.play(None, 2.5)
                assert not door.open
            finally:
                animals.own_time.since = None
            began = time.perf_counter()
            for _ in range(400):
                w.doors._folk()
            spent[word] = (time.perf_counter() - began) / 400 * 1000, w.used_bits(), len(w.doors.by_number)
            assert not v.s.world_errors and not [x for x in said.lines if "[DOOR]" in x and "Error" in x]
            v.game.leave()
    print(f"beside the whole start file: a look at {spent['1'][2]} doors takes {spent['1'][0]:.2f} ms, four times a second; "
          f"bits in use {spent['0'][1]} without, {spent['1'][1]} with: OK")
    assert spent["1"][0] < 5.0


def test_bandits_hear_a_door():
    for word, hears in (("1", True), ("0", False)):
        with Started(ALTA_DOOR_NOISE=word, **ON) as g:
            s, w = g.server, g.server.world
            door = a_door(g)
            near = bandit(g, door, beyond=600.0)
            mx, my, _ = door.middle(0.0)
            have = set(w.things)
            g.say("/spawn bandit@1600,0")
            (far,) = [n for n in w.things if n not in have and w.things[n].kind == "npc"]
            w.move_thing(far, (mx + 600.0, my + 3_000.0, door.at[2]), 0.0)       # beyond the 10 m, and beyond a warning (25 m)
            g.play(seconds=0.5)
            them = s.combat.bandits
            them._count()
            assert not them.minds[near].alert and not them.minds[far].alert, "ALTA_BANDITS=back: they shoot back only"
            before(g, door)
            tap(g)
            assert door.open and them.minds[near].alert == hears and not them.minds[far].alert
            ok(g)
    print("a bandit within 10 m takes up his gun when the player opens a door; farther away, or without the switch, not: OK")


def start_file(path=None) -> dict:
    """What run_everything.bat sets; `path`: another start file than the one beside the tests."""
    found = dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', Path(path or Path(__file__).resolve().parents[1] / "switches/base_switches.bat").read_text(encoding="utf-8"), re.M))
    found["ALTA_START_KIT"] = "test"
    return found


class StartFilesRoom:
    """The room of a message as run_everything.bat sets it (ALTA_WORLD_PACKETS). The server reads that once, when it is loaded, and
    these tests clear all switches then (tests/test_everything.py does the same): with the smaller room of the tests, the people and
    the animals of the start file leave none for a door."""

    def __enter__(self):
        from ds.server import DSProtocol, world_packets
        from ds.unreal import bunch
        self.was = DSProtocol.WORLD_MESSAGE_BITS_MAX
        DSProtocol.WORLD_MESSAGE_BITS_MAX = bunch.SPLIT_PIECE_BITS * world_packets(start_file().get("ALTA_WORLD_PACKETS"))

    def __exit__(self, *_):
        from ds.server import DSProtocol
        DSProtocol.WORLD_MESSAGE_BITS_MAX = self.was


def a_run_with_commands(clock, **more):
    """As a hidden run begins: the start file's switches and chat commands only. -> the server's visit, the door, the bandit behind it."""
    from tests.test_persistence import One
    v = One("", clock, **{**start_file(), "ALTA_DOORS": "1", "ALTA_BANDITS": "back", **more}).join(seconds=4.0)
    s, w = v.s, v.world
    place, key, at = find(w.doors, place_kind="FlouringMill")        # one the stand-in game looks squarely at: it always looks along +X
    v.play((at[0] - 300.0, at[1], at[2]), 2.0)
    assert "You are moved" in s._command("/door go")
    door = w.doors.nearest()[1]
    assert door.key == key and s.body_tracker.teleports == 1
    v.play(w.player.position, 1.5)                       # the game reports itself where it was put
    assert door.number is not None and not door.open
    have = set(w.things)
    assert "on its floor" in s._command("/door bandit")
    (guest,) = [n for n in w.things if n not in have]
    feet = w.things[guest].place
    assert w.things[guest].kind == "npc" and feet[2] == door.at[2], "on the floor of the house, not on the land under it"
    assert abs(math.dist(feet[:2], door.middle(0.0)[:2]) - D.BEYOND) < 1e-6 and w.doors.blocks(w.player.position, feet) is door
    v.play(None, 0.5)
    return v, door, guest


def test_hidden_run_noise_as_it_is_worded():
    """The checker's fault: the run's bandit stood under the floor, and a shot before the F had roused everybody. Here: the
    start file, ALTA_DOORS=1, ALTA_DOOR_NOISE=1, ALTA_BANDITS=back; /door go, /door bandit, /door use."""
    from tests.test_rejoin import Clock
    with StartFilesRoom(), Clock() as clock, Said() as said:
        v, door, guest = a_run_with_commands(clock, ALTA_DOOR_NOISE="1")
        s, them = v.s, v.s.combat.bandits
        them._count()
        assert type(them).__name__ == "Fighters" and not them.minds[guest].alert, "the start file has ALTA_BANDITS_FIGHT=1"
        assert s._command("/door use") == "The door is open."
        v.play(None, 0.6)
        heard = [x for x in said.lines if x.startswith("[BANDIT]") and "hears a door" in x]
        assert them.minds[guest].alert and any(f"(entity {guest}) hears a door and looks round" in x for x in heard), said.lines[-12:]
        own = [x for x in heard if f"(entity {guest})" not in x]
        v.game.leave()
    print(f"hidden run, noise: the bandit behind the door hears the F and looks round; so do {len(own)} of the place's own people: OK")


def test_hidden_run_shots_as_it_is_worded():
    """The start file, ALTA_DOORS=1, ALTA_DOOR_SHOTS=1, ALTA_BANDITS=back; /door go, /door bandit, a shot, /door use, a shot."""
    from tests.test_rejoin import Clock
    with StartFilesRoom(), Clock() as clock, Said() as said:
        v, door, guest = a_run_with_commands(clock, ALTA_DOOR_SHOTS="1")
        s, w = v.s, v.world
        s.combat.fire("pistol_single_action", aiming=True)
        v.play(None, 0.8)
        assert any("[DOOR] a shot stops at %s, which is shut" % door.key in x for x in said.lines) and w.doors.shots_stopped >= 1
        assert not hurt_one(s, guest) and not [x for x in said.lines if x.startswith("[HIT]") and "(entity" in x], "nobody is hit"
        assert s._command("/door use") == "The door is open."
        v.play(None, 0.6)
        stopped = w.doors.shots_stopped
        s.combat.fire("pistol_single_action", aiming=True)
        v.play(None, 0.8)
        assert hurt_one(s, guest) and w.doors.shots_stopped == stopped, "open: the shot hits him"
        assert any(x.startswith("[HIT]") and f"(entity {guest})" in x for x in said.lines)
        v.game.leave()
    print("hidden run, shots: the shot stops at the shut door, and hits the bandit behind the open one: OK")


def hurt_one(server, number) -> bool:
    return number in server.combat.dead or server.world.things[number].health is not None


def test_what_the_start_file_sets_of_the_doors_the_module_knows():
    """Since 25 December run_everything.bat has lines of the doors (SEEN in the hidden runs 073509, 074214, 074818). Whatever
    the owner leaves in or takes out: each line is a name this module reads, with a word it knows, and what it needs is on as
    well. A typing mistake there is silently "off" (ds/switches.py only warns)."""
    from ds import switches
    assert {row[0] for row in switches.SWITCHES if row[3] == "ds/world/doors.py"} == set(OWN), "every switch of the doors, and no other"
    bat = start_file()
    lines = {name: word.strip().lower() for name, word in bat.items() if name.startswith("ALTA_DOOR")}
    assert set(lines) <= set(OWN), sorted(set(lines) - set(OWN))
    no = switches.OFF_WORDS + ("",)                      # set "ALTA_X=" takes a setting away
    yes_no = switches.ON_WORDS + no
    for name, word in lines.items():
        if name == D.SWITCH:
            assert word in ("stand", "button") + yes_no, (name, word)
        elif name == D.SHOWN:
            assert word.isdigit() and 1 <= int(word) <= 40, (name, word)
        else:
            assert word in yes_no, (name, word)
    on = sorted(name for name, word in lines.items() if name == D.SHOWN or word not in no)
    stand = lines.get(D.SWITCH, "") in ("stand", "button") + switches.ON_WORDS
    if stand:
        assert switches.is_on(bat.get("ALTA_OUTPOSTS", "")), "without ALTA_OUTPOSTS no place of a door is known"
    if lines.get(D.SWITCH, "") in ("button",) + switches.ON_WORDS:
        assert switches.is_on(bat.get("ALTA_PROMPTS", "")), "without ALTA_PROMPTS a door has no button"
    if switches.is_on(lines.get(D.SOUNDS, "")):
        assert switches.is_on(bat.get("ALTA_SOUNDS", "")), "without ALTA_SOUNDS no sound is told"
    for name in (D.SHOWN, D.SWING, D.SOUNDS, D.SOLID, D.SHOTS, D.FOLK, D.NOISE, D.SALOON, D.COLLIDES, D.NAME, D.AIM):
        assert name not in on or stand, (name, "does nothing while the doors of the settlements do not stand")
    print(f"the start file's lines of the doors ({', '.join(f'{n}={bat[n]}' for n in on) or 'none is on'}): names and words the module knows: OK")


def test_the_start_file_as_it_is_f_opens_a_door():
    """The start file with nothing of the doors set by this test, and the game's own key: all the other lines of swarm 12 are on
    with it (the seedling's F, the coffin's, the tent's, the chest's row, the lock's clicks). F at a door is the door's and
    nobody else's, the leaf does what the start file's lines say, and the log names no error. ALTA_BANDITS=back as in the
    hidden runs: nobody shoots a player who has not come to the door yet."""
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    from tests.test_trade_play import Faults
    from ds import switches
    bat = start_file()
    if not switches.is_on(bat.get(D.SWITCH, "")):
        print("     (the start file does not open its doors with F now: not played)")
        return
    warned = Faults()
    with StartFilesRoom(), Clock() as clock, Said() as said:
        logging.getLogger("ds").addHandler(warned)
        v = One("", clock, **{**bat, "ALTA_BANDITS": "back"}).join(seconds=4.0)
        s, w = v.s, v.world
        assert D.level() == "all" and w.doors is not None and w.doors.places
        door = near_door(v, place_kind="FlouringMill")
        leaf = w.things[door.number].entity
        assert s._aim.sign.at is not None and s._aim.sign.at[0] == door.number and P.shown(w, door.number).kind == D.SHUT
        bag, heard = dict(v.rows), len(said.lines)
        v.play(None, 0.13, F)                            # a tap, as a finger does it
        way = abs(D._norm(leaf.rotation[1] - door.shut))
        assert door.open and P.shown(w, door.number).kind == D.OPEN, "one tap of the game's F opens it"
        assert 0.0 < way < 90.0 if switches.is_on(bat.get(D.SWING, "")) else way == 90.0, way
        v.play(None, 0.5)
        assert door.open and abs(D._norm(leaf.rotation[1] - door.shut)) == 90.0
        assert not s.panels.in_window and dict(v.rows) == bag, "this F was for nobody else: no window, nothing taken"
        told = [x for x in said.lines[heard:] if x.startswith("[SOUND] Play_Obj_Door")]
        if switches.is_on(bat.get(D.SOUNDS, "")):
            assert len(told) == 1 and door.row["open"] in told[0], told
        else:
            assert not told, told
        assert any(x == f"[DOOR] {door.key} opens (F)" for x in said.lines[heard:])
        v.game.leave()
        logging.getLogger("ds").removeHandler(warned)
        wrong = [x for x in said.lines if re.search(r"[a-z]Error\b|Exception|Traceback", x)] + [x for x in warned.lines if "DOOR" in x]
        assert not wrong and not w.doors.said, (wrong, "or not every door could be there")
    print(f"the start file as it is: F opens the door, the leaf {'turns in steps' if 0.0 < way < 90.0 else 'stands open at once'}, "
          f"{len(told)} sound, no window, no error in {len(said.lines)} lines of the log: OK")


def test_the_saloons_leaves_swing_away_and_back():
    with Started(ALTA_DOOR_SALOON="1", ALTA_DOOR_SWING="1", **ON) as g:
        w = g.server.world
        doors = w.doors
        place, key, at = find(doors, swings=True, place_kind="Saloon", within=360.0)
        go(g, (at[0] - 600.0, at[1], at[2]), 2.5)
        a, b = sorted((d for d in doors.rows[place.key] if d.swings), key=lambda d: d.kind)
        assert a.number is not None and b.number is not None and P.shown(w, a.number) is None, "no key for a saloon's door"
        assert abs(math.dist(a.at, b.at) - 140.5) < 2.0 and a.shut == b.shut
        assert turned(g, a) == 0.0 and turned(g, b) == 0.0, "6 m away: they hang still"
        turn = math.radians(a.shut)
        ahead = (math.cos(turn), math.sin(turn))         # the doorway's own X

        def spot(x):
            return (a.at[0] + b.at[0]) / 2 + x * ahead[0], (a.at[1] + b.at[1]) / 2 + x * ahead[1], a.at[2]

        def end(door):                                   # how far the leaf's free end is in front of the doorway
            x, y = door.leaf(door.part)[1]
            return (x - door.at[0]) * ahead[0] + (y - door.at[1]) * ahead[1]
        assert abs(end(a)) < 1e-6 and abs(end(b)) < 1e-6 and math.dist(a.leaf(0.0)[1], b.leaf(0.0)[1]) < 3.0, "shut, the two leaves meet"
        go(g, spot(250.0), 1.5)
        ta, tb = turned(g, a), turned(g, b)
        assert abs(ta) == 120.0 and tb == -ta and end(a) < -30.0 and end(b) < -30.0, (ta, tb, end(a), end(b))
        go(g, spot(-250.0), 1.5)                         # through: now they swing the other way
        assert turned(g, a) == -ta and turned(g, b) == -tb and end(a) > 30.0 and end(b) > 30.0
        tap(g)                                           # F is not for them
        said = g.say("/door saloon")
        assert said.count("swings by itself") == 1 and g.say("/door saloon use") == "It swings by itself.", said
        assert "leaf of a saloon" in said and "saloon" not in g.say("/door"), "/door alone names a door F is for"
        go(g, spot(-900.0), 1.5)
        assert turned(g, a) == 0.0 and turned(g, b) == 0.0, "back when he is gone"
        go(g, spot(250.0), 1.5)
        assert abs(turned(g, a)) == 120.0
        go(g, spot(4_600.0), 1.0)                        # put 46 m away at once: out of the game while it stood open
        assert a.number is None and b.number is None
        go(g, spot(250.0), 2.5)                          # FOUND 25 December: then it came back shut and stayed shut
        assert abs(turned(g, a)) == 120.0 and turned(g, b) == -turned(g, a), "it swings away again"
        ok(g)
    with Started(**ON) as g:
        doors = g.server.world.doors
        place, key, at = find(doors, swings=True, place_kind="Saloon", within=360.0)
        go(g, (at[0] - 250.0, at[1], at[2]), 2.5)
        leaf = next(d for d in doors.rows[place.key] if d.key == key)
        assert leaf.number is not None and turned(g, leaf) == 0.0, "without its switch they stand"
    print("the saloon's two leaves swing 120 degrees away from the player on either side, and back: OK")


# ---- joins ---------------------------------------------------------------------------------------------------------
def near_door(v, **more):
    doors = v.world.doors
    place, key, at = find(doors, **more)
    v.play((at[0] - 200.0, at[1], at[2]), 1.5)
    door = next(d for d in doors.rows[place.key] if d.key == key)
    assert door.number is not None
    dot = P.shown(v.world, door.number).place()
    v.play((dot[0] - 170.0, dot[1], door.at[2]), 0.6)
    return door


def test_a_kept_world_has_it_as_it_stood_after_a_rejoin():
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    with Clock() as clock:
        v = One("", clock, ALTA_WORLD_START="1", ALTA_PEOPLE="0", **{**ON, "ALTA_SPAWNS": ""}).join(seconds=4.0)
        doors = v.world.doors
        door = near_door(v)
        v.play(None, 0.13, F)
        v.play(None, 0.5)
        assert door.open
        number, yaw, first = door.number, v.world.things[door.number].entity.rotation[1], v.world.producer
        here = v.world.player.position
        v.game.leave()
        v.join(seconds=1.0)                              # the join begins at the world's start
        v.play(here, 3.0)
        assert v.world.doors is doors and sum(isinstance(m, D.Doors) for m in v.world.life.managers) == 1
        assert door.open and door.number == number and v.world.things[number].entity.rotation[1] == yaw, "open as he left it"
        assert number in v.world.producer.entities and v.world.producer is not first, "the new connection is sent the same thing"
        assert P.shown(v.world, number).kind == D.OPEN
        dot = P.shown(v.world, number).place()
        v.play((dot[0] - 170.0, dot[1], door.at[2]), 1.0)
        v.play(None, 0.13, F)
        v.play(None, 0.5)
        assert not door.open, "and the new game's F shuts it"
        v.game.leave()
    print("a kept world: the door stands open for the next join, with its button, and F shuts it: OK")


def test_a_rejoin_far_from_the_place_finds_them_shut():
    """What the report must say of a rejoin: the door is as he left it only when he comes in AT the place (a saved player,
    ALTA_SAVE) or is back within SLEEPS_AFTER. A hidden run does not save: its join stands at the world's start, the place
    sleeps, and its doors are shut when he arrives."""
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    with Clock() as clock:
        v = One("", clock, ALTA_WORLD_START="1", ALTA_PEOPLE="0", **{**ON, "ALTA_SPAWNS": ""}).join(seconds=4.0)
        doors = v.world.doors
        door = near_door(v)
        v.play(None, 0.13, F)
        v.play(None, 0.5)
        assert door.open
        here, key = v.world.player.position, door.key
        v.game.leave()
        v.join(seconds=0.0, place=None)
        start = v.world.player.position
        assert math.dist(start, here) > 100_000.0, "the join of a player who is not saved begins at the world's start"
        v.play(start, D.SLEEPS_AFTER + 10.0)
        assert v.world.doors is doors and not doors.rows, "the place sleeps"
        v.play(here, 3.0)
        again = next(d for rows in doors.rows.values() for d in rows if d.key == key)
        assert again is not door and not again.open and again.number is not None
        assert "and shut." in v.s._command("/door")
        v.game.leave()


def test_a_world_that_is_not_kept_begins_again():
    """Without ALTA_WORLD_START a join is a new world: new doors, shut, and the old ones touch nothing of it."""
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    with Clock() as clock:
        v = One("", clock, ALTA_PEOPLE="0", **{**ON, "ALTA_SPAWNS": ""}).join(seconds=4.0)
        doors = v.world.doors
        door = near_door(v)
        v.play(None, 0.13, F)
        v.play(None, 0.5)
        assert door.open
        here, key = v.world.player.position, door.key
        v.game.leave()
        v.join(seconds=1.0)
        v.play(here, 3.0)
        now = v.world.doors
        assert now is not doors and sum(isinstance(m, D.Doors) for m in v.world.life.managers) == 1
        again = next(d for rows in now.rows.values() for d in rows if d.key == key)
        assert again is not door and not again.open and now.there(again) and not doors.there(door)
        assert all(now.there(d) for d in now.by_number.values())
        v.game.leave()


def test_a_new_start_of_the_server_has_them_shut():
    """READ DR_Door: nothing of a door is saved, and the doors of a place start shut."""
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    more = {**ON, "ALTA_PEOPLE": "0", "ALTA_SPAWNS": ""}
    with Clock() as clock:
        v = One("doors", clock, **more).join(seconds=4.0)
        door = near_door(v)
        v.play(None, 0.13, F)
        v.play(None, 0.5)
        assert door.open
        key, at = door.key, door.at
        assert not v.s.trade.placing.up if getattr(v.s, "trade", None) else True
        v.leave()
        assert "door" not in open(v.path, encoding="utf-8").read().lower(), "the file knows nothing of doors"
        w = One("doors", clock, **more).join(seconds=4.0)
        w.play((at[0] - 200.0, at[1], at[2]), 1.5)
        again = next(d for rows in w.world.doors.rows.values() for d in rows if d.key == key)
        assert again is not door and again.number is not None and not again.open
        assert w.world.things[again.number].entity.rotation[1] == again.shut
        w.leave()
    print("after a new start of the server every door is shut, and the save has no door in it: OK")


def test_leaving_the_place_shuts_them():
    """READ DR_Door state 39: when the place wakes again its doors are as at the start."""
    with Started(**ON) as g:
        doors = g.server.world.doors
        place, key, at = find(doors)
        door = a_door(g)
        tap(g)
        assert door.open
        go(g, (at[0] - 3_500.0, at[1], at[2]), 1.0)      # out of sight, still in the place
        go(g, (at[0] - 200.0, at[1], at[2]), 1.5)
        assert door.open and door.number is not None and turned(g, door) == 90.0 * door.sign, "only out of sight: as he left it"
        go(g, (at[0] - 60_000.0, at[1], at[2]), 2.0)     # away for a moment (a join begins at the world's start): no leaving
        go(g, (at[0] - 200.0, at[1], at[2]), 1.5)
        assert door.open and door.number is not None and turned(g, door) == 90.0 * door.sign
        go(g, (at[0] - 60_000.0, at[1], at[2]), D.SLEEPS_AFTER + 0.5)
        go(g, (at[0] - 200.0, at[1], at[2]), 1.5)
        again = next(d for d in doors.rows[place.key] if d.key == key)
        assert again is not door and not again.open and turned(g, again) == 0.0
        ok(g)


# ---- what a player builds -----------------------------------------------------------------------------------------
def hut(g):
    from tests import test_build_menu as T
    s = g.server
    s.world.player.position = (*s.world.player.position[:2], s.trade.placing.land.z)
    T.on_land(g)
    g.give(timber_base=300, lumber_base=300, iron_bar=20, stone=300)
    T.put(g, "kit_piece_foundation_4m", 500, 0)
    T.put(g, "kit_piece_wall4m_door", 300, 0)
    door, number = T.put(g, "kit_piece_door", 300, 0)
    g.menu.stop()
    g.play(seconds=1.2)
    return door, number


def test_a_built_door_by_the_games_rules():
    from tests import test_build_menu as T
    from ds.world import build_place as BP
    from ds.world.local_world import pose
    with T.Built(ALTA_DOOR_BUILT="1", ALTA_DOOR_SOLID="1", ALTA_DOOR_SHOTS="1", ALTA_DOOR_SOUNDS="1", ALTA_SOUNDS="1") as g, Said() as said:
        s, w = g.server, g.server.world
        assert w.doors is not None
        thing, number = hut(g)
        shut = BP.yaw_of(thing)
        sides = []
        for side in (-1.0, 1.0):                         # from either side of it
            x_, y_ = BP.turned(side * 120.0, 70.0, shut)
            s.world.player.position = (thing.place[0] + x_, thing.place[1] + y_, s.world.player.position[2])
            g.play(seconds=0.5)
            assert g.menu.swing(number) == "The door is open."
            sides.append(D._norm(thing.entity.rotation[1] - shut))
            assert BP.yaw_of(thing) == shut and pose(thing)["yaw"] == shut, "the save keeps it shut, as before"
            g.play(seconds=0.5)
            assert g.menu.swing(number) == "The door is shut." and thing.entity.rotation[1] == shut and thing.entity.shut_yaw is None
            g.play(seconds=0.5)
        assert sides == [-90.0, -90.0], "READ: OpenCounterClockwise, always to the same side, whoever stands where"
        door = w.doors.built[number]
        assert door.built and door.sign == -1.0
        heard = [x.split()[1] for x in said.lines if x.startswith("[SOUND] Play_Obj_Door")]
        assert heard[:3] == ["Play_Obj_Door_Wood_Knob_Open", "Play_Obj_Door_Wood_Knob_Push", "Play_Obj_Door_Wood_Knob_Close"], heard
        mx, my, _ = door.middle(0.0)
        ax, ay = BP.turned(-60.0, 0.0, shut)
        here, there = (mx + ax, my + ay, thing.place[2]), (mx - ax, my - ay, thing.place[2])
        assert w.doors.blocks((*here[:2], here[2] + 90.0), (*there[:2], there[2] + 90.0), bars=True) is door, "shut: solid for the server"
        g.menu.swing(number)
        assert w.doors.blocks((*here[:2], here[2] + 90.0), (*there[:2], there[2] + 90.0), bars=True) is None
        g.play(seconds=0.5)
        g.menu.swing(number)
        # taken down: it is forgotten
        g.menu.take(number, "kit_piece_door")
        g.play(seconds=0.6)
        assert number not in w.doors.built
        g.ok()
    print("a built door: always to the same side, with its sounds, shut for the server's body and shots, shut in the save: OK")


def test_a_built_door_without_the_switch_is_build_menus():
    from tests import test_build_menu as T
    from ds.world import build_place as BP
    with T.Built() as g:
        s, w = g.server, g.server.world
        assert getattr(w, "doors", None) is None
        thing, number = hut(g)
        shut, sides = BP.yaw_of(thing), []
        for side in (-1.0, 1.0):
            x_, y_ = BP.turned(side * 120.0, 70.0, shut)
            s.world.player.position = (thing.place[0] + x_, thing.place[1] + y_, s.world.player.position[2])
            g.play(seconds=0.5)
            g.menu.swing(number)
            sides.append(D._norm(thing.entity.rotation[1] - shut))
            g.menu.swing(number)
        assert sorted(sides) == [-90.0, 90.0], "as before: away from the player"
        g.ok()


def test_a_door_asks_nobody_whose_it_is():
    """As in the game: whoever stands before a door opens it, on somebody else's land too."""
    from tests import test_build_menu as T
    from ds.world import permission
    with T.Built(ALTA_DOOR_BUILT="1", ALTA_PERMISSION="1", ALTA_RED_MESSAGES="1", ALTA_RED_LINE="own", ALTA_HUD_STATUS="1") as g:
        s, w = g.server, g.server.world
        thing, number = hut(g)
        assert g.menu.swing(number) == "The door is open.", "on his own land"
        g.play(seconds=0.5)
        claim = s.trade.placing.building.claim_at(*thing.place[:2])
        permission.OWNERS[claim.number] = 4_000          # somebody else's land now
        try:
            assert g.menu.swing(number) == "The door is shut." and not w.doors.built[number].open
            g.play(seconds=0.5)
        finally:
            permission.OWNERS.pop(claim.number, None)
        g.ok()
    print("a door on somebody else's land opens as in the game: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or any(word in name for word in sys.argv[1:])):
            test()
            print("ok", name)
