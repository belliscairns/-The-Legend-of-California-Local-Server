"""The seedling harvest (ds/world/seedlings.py) in the whole server, with a stand-in for the game. Offline: no port, no game.

Standalone, from alta-local-server:
    PYTHONPATH=. PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python tests/test_seedlings.py [part of a name]

The switches are those of run_everything.bat (in the first test all of them; in the others without wildlife and bandits,
which are not asked about here). The seedlings are made up, in a file of this test's own throwaway folder: never the
owner's data/foliage_places.json. F is a tap of 0.13 s. The stand-in always looks level, along +x.

  harvest   F at a seedling: Wood in the backpack, the game's sound and its two effects told at the seedling, the room they
            take in a message; F again: the line under the compass, nothing more
  refused   too far, land that was not read, one that is harvested, no gathering; no room for the effect costs no Wood
  told      F at a harvested one, pressed many times: the line comes every time and takes two of the red line's 49 numbers;
            without the word told: the line the server had before, "Nothing is left here", once for each seedling
  take      /seedling take is refused where the key F does nothing: a window, F belonging to something else, the player down
  wide      a wide one is in reach at its edge with ALTA_SEEDLING=aim, and what lies at the feet is still picked up
  claim     on a land claim it is back after 24 to 48 hours
  kept      over a leave and a join (the kept world), over a new run of the server, and back when its time is over
  bytes     with the three switches off every packet of a visit is the one the server sent before this work
  settings  how the three settings are read
"""
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CHANGED = ("gathering", "progression", "gameplay_commands")      # ds/world files this work changed, besides ds/switches.py


def _use_old(folder: str) -> None:
    """From here on the files this work changed are loaded from another copy of the server (the one from before the work),
    and the new file is not there at all. Everything else is this copy's, which is the same in both."""
    import importlib.abc
    import importlib.util
    old = {"ds.world." + n: Path(folder, "ds", "world", n + ".py") for n in CHANGED}
    old["ds.switches"] = Path(folder, "ds", "switches.py")
    assert all(p.is_file() for p in old.values()), old

    class Old(importlib.abc.MetaPathFinder):
        def find_spec(self, name, path=None, target=None):
            if name == "ds.world.seedlings":
                raise ImportError("the server from before has no ds/world/seedlings.py")
            return importlib.util.spec_from_file_location(name, old[name]) if name in old else None
    sys.meta_path.insert(0, Old())


if sys.argv[1:2] == ["--visit"] and json.loads(sys.argv[2]).get("old"):
    _use_old(json.loads(sys.argv[2])["old"])                 # before anything of the server is loaded

from tests.test_world_start import FOLDER, START, Clock, One, _alone, _bag  # noqa: E402 - clears every ALTA_ setting

from ds.server import DSProtocol, world_packets  # noqa: E402
from ds.unreal import bunch  # noqa: E402
from ds.world import events, foliage, spawns  # noqa: E402

BAT = dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', (ROOT / "switches/base_switches.bat").read_text(encoding="utf-8"), re.M))
assert {"ALTA_GATHER", "ALTA_SOUNDS", "ALTA_PROMPTS", "ALTA_RED_MESSAGES", "ALTA_WORLD_START", "ALTA_BUILDING"} <= set(BAT), BAT
# The server reads this one when it is loaded, and the tests clear all switches then: so it is set here (test_everything.py).
DSProtocol.WORLD_MESSAGE_BITS_MAX = bunch.SPLIT_PIECE_BITS * world_packets(BAT.get("ALTA_WORLD_PACKETS"))
MINE = ("ALTA_SEEDLING", "ALTA_SEEDLING_SOUND", "ALTA_SEEDLING_LEAVES")
# The start file sets these three itself since 25 December (SEEN in hidden runs 050927, 051514, 052704). "Off" here is the start
# file without them; a test says itself which of them it has on.
REST = {k: v for k, v in BAT.items() if k not in MINE}
QUIET = {**REST, "ALTA_WILDLIFE": "0", "ALTA_BANDITS": "0", "ALTA_GATHER_SEED": "7"}
ALL_ON = {"ALTA_SEEDLING": "1", "ALTA_SEEDLING_SOUND": "1", "ALTA_SEEDLING_LEAVES": "burst,crown"}
assert tuple(ALL_ON) == MINE
F, TAP = 25, 0.14                                            # the Interact button; 4 inputs of 1/30 s: 0.13 s
WOOD = "timber_base"
SUMAC, OAK, TWIG = "skunkbrush_sumac_lrg_03", "cali_scrub_oak_lrg_02", "sculpted_trunk_twigs_01"
X, Y, Z = START[0] + 20000.0, START[1] + 20000.0, START[2]   # 280 m inland of the start: nothing of the shore lies there
A = (X + 1000.0, Y, Z)                                       # a small one, for the first harvest
B = (X + 3000.0, Y, Z)                                       # a wide one: its box is 2.9 m to each side
C = (X + 1000.0, Y + 3000.0, Z)                              # a small one
D = (X + 1000.0, Y - 3000.0, Z)                              # a small one with a twig at the player's feet
D_TWIG = (D[0] - 100.0, D[1] + 80.0, Z)
E = (X - 3000.0, Y + 3000.0, Z)                              # two small ones, where the claim of the claim test lies
E2 = (X - 3000.0, Y + 3600.0, Z)
UNREAD = (X + 70000.0, Y, Z)                                 # outside the read circle
FILE = FOLDER / "made-up-foliage.json"
FILE.write_text(json.dumps({
    "version": 1, "seed": 622, "areas": [[X, Y, 30000.0, 7, "made up"]],
    "meshes": {SUMAC: {"kind": "pick", "recipe": "DCR_ResourceNode_Seedling", "guessed": False, "extent": [79.4, 68.0, 84.6]},
               OAK: {"kind": "pick", "recipe": "DCR_ResourceNode_Seedling", "guessed": False, "extent": [269.0, 270.7, 250.8]},
               TWIG: {"kind": "pick", "recipe": "DCR_ResourceNode_Branch", "guessed": False, "extent": [38.6, 191.9, 48.5]}},
    "places": {SUMAC: [[*A, 0.81], [*C, 0.81], [*D, 0.81], [*E, 0.81], [*E2, 0.81]], OAK: [[*B, 1.068]], TWIG: [[*D_TWIG, 0.785]]},
}), encoding="utf-8")
foliage.FILE = FILE                                          # never the owner's real file


def before(spot, far=100.0):
    """Where the player stands to have this one `far` units straight ahead."""
    return spot[0] - far, spot[1], spot[2]


def tap(v, place, after=2.0):
    """One tap of F there, and what the server does in the seconds after it -> how much Wood came."""
    had = _bag(v).get(WOOD, 0)
    v.play(place, TAP, F)
    v.play(place, after)
    return _bag(v).get(WOOD, 0) - had


def site_of(v, spot, mesh=SUMAC):
    return v.s.gather.sites.get(("pick", f"{mesh}@{round(spot[0])},{round(spot[1])},{round(spot[2])}", 0))


def left(v, spot, mesh=SUMAC):
    site = site_of(v, spot, mesh)
    return None if site is None or site.back is None else site.back - v.world.clock


def red(v) -> list:
    """The lines under the compass of this join, the newest last."""
    from ds.world import red_message
    return [text for text, _when in sorted(red_message._now.told.items(), key=lambda row: row[1])]


class Told:
    """What the server told the game about effects (script 2530) while this is open: every instance that carried an
    action, as it went into a message."""

    def __enter__(self):
        self.real, self.effects, self.sizes = spawns.encode_ds_data, [], []       # sizes: (with an action, bits of its script data)

        def spy(instances, *args, **more):
            self.effects += [(i["actions"], dict(i["state"]["var_values"])) for i in instances
                             if i["script"] == 2530 and i.get("actions")]
            written = self.real(instances, *args, **more)
            self.sizes += [(bool(i.get("actions")), written.num_bits) for i in instances if i["script"] == 2530]
            return written
        spawns.encode_ds_data = spy
        return self

    def __exit__(self, *_):
        spawns.encode_ds_data = self.real


# --- the harvest, from the key to the backpack --------------------------------------------------------------------------------
def test_harvest_from_the_key_to_the_backpack_with_everything_on():
    from ds.world import seedlings, sound
    from ds.world.inventory import AssetRef
    heard, played = [], []
    real_play = sound.Speaker.play

    def play(self, name, place=None):
        ok = real_play(self, name, place)
        played.append((name, place, ok))
        return ok
    with Clock() as clock, Told() as told:
        v = One("harvest", clock, **REST, **ALL_ON)           # every switch of the start file, wildlife and bandits too
        v.join(before(A), 2.0)
        s, world = v.s, v.world
        part = s.seedlings
        assert isinstance(part, seedlings.Seedlings) and part is s.gather.seedlings and part.gather is s.gather
        assert s.commands.answer("/seedling").startswith("The nearest seedling is 1.0 m away, 1.4 m tall: it stands. 6 are known")
        events.listen(lambda what, facts: heard.append((what, facts)))
        sound.Speaker.play = play
        room, used = world.room_bits, world.used_bits(wild=False)
        try:
            won = tap(v, before(A))
        finally:
            sound.Speaker.play = real_play
        # what the game gives: one roll of the branch table, 1 to 2 Wood (READ, WIKI)
        assert won in (1, 2), won
        assert [(w, f["item"], f["count"], f["tool"], f["source"]) for w, f in heard if w == "gather"] == [("gather", WOOD, won, "", "ground")]
        assert 240.0 - 3.0 <= left(v, A) <= 360.0, left(v, A)
        assert part.harvested == 1 and part.refused == 0
        # the sound: the game's own, at the seedling, told once
        assert played == [("AAE_Obj_Seedling_Harvest", A, True)], played
        speaker = world._speaker
        teller = [h for h in speaker.helpers if h.gun.values.get(sound.SOUND) == AssetRef(5886)]
        assert len(teller) == 1 and teller[0].place == A and not teller[0].of_player and teller[0].announced is None
        # the leaves: two helpers of the flash's form, each told once, at the foot and in the crown
        leaves = part._leaves
        assert leaves.told == 2 and not leaves.failed
        assert told.effects == [((2, (1,)), {4: AssetRef(7601)}), ((2, (1,)), {4: AssetRef(5885)})] or \
            told.effects == [((2, (1,)), {4: AssetRef(5885)}), ((2, (1,)), {4: AssetRef(7601)})], told.effects
        burst, crown = (world.producer.entities[n] for n in (10380, 10381))
        assert tuple(burst.position) == A and burst.archetype == "DR_OutroVFX"
        height = foliage.load().around(A[0], A[1], 10.0, "pick")[0].height
        assert tuple(crown.position) == (A[0], A[1], A[2] + 0.5 * height) and 130.0 < height < 140.0
        # the room: two things more in every message (own_shot.make takes THING_BITS for each off the room), beside the
        # sound's own helpers, which this first sound of the join brought, and the Wood; all of it fitted
        took = room - world.room_bits
        assert took >= 2 * world.THING_BITS and world.room_bits - world.used_bits(wild=False) > 0, (room, world.room_bits)
        # What a helper really writes into a message, MEASURED here by writing it: its record at rest (number, two buckets,
        # the two closing bits) must lie inside what own_shot.make set aside for it; its script data comes on top in the
        # one message that brings it and in the one that tells the effect (the producer gives script data what is left).
        producer, frame = world.producer, world.producer.frame_index + 1
        rest = [producer.build_record(e, frame).num_bits + producer.RECORD_END_BITS for e in (burst, crown)]
        assert all(0 < bits <= world.THING_BITS for bits in rest), (rest, world.THING_BITS)
        came, acted = sorted({bits for act, bits in told.sizes if not act}), sorted({bits for act, bits in told.sizes if act})
        assert came and acted and max(acted) < 1000, (came, acted)
        print(f"     room in a message before the harvest {room} bits, things {used}; the harvest set aside {took} (for the two "
              f"effect helpers 2 x {world.THING_BITS} = {2 * world.THING_BITS}, a fixed number of own_shot.make, not a "
              f"measurement; the rest is not this module's: the sound's helpers, the Wood); "
              f"left {world.room_bits - world.used_bits(wild=False)}")
        print(f"     MEASURED: one effect helper writes {rest[0]} bits into a message at rest; its script data is {came} bits "
              f"more in the message that brings it and {acted} bits more in the one that tells the effect")
        # F again: nothing more, and the HUD says why and about when: a fixed sentence, never the seconds
        assert tap(v, before(A), 1.5) == 0 and part.harvested == 1 and part.refused == 1
        assert red(v)[-1] == "This seedling is harvested: it grows back in a few minutes", red(v)
        assert leaves.told == 2 and len(played) == 1 and len(told.effects) == 2, "nothing is told for a refusal"
        said = s.commands.answer("/seedling")
        assert re.search(r"1\.0 m away, 1\.4 m tall: harvested, back in [456] min\. 6 are known in the read land, 1 of them "
                         r"harvested; 1 by you in this visit\.$", said), said
        v.leave()


# --- what is refused ----------------------------------------------------------------------------------------------------------
def test_refused_too_far_unread_land_used_up_and_no_room():
    with Clock() as clock, Told() as told:
        v = One("refused", clock, **QUIET, **ALL_ON)
        v.join(before(C, 600.0), 2.0)
        s, world, part = v.s, v.world, v.s.seedlings
        # 6 m before it: out of every reach
        assert tap(v, before(C, 600.0), 1.0) == 0 and not s.gather.sites and part.harvested == 0
        assert s.commands.answer("/seedling take").startswith("Not done: no seedling is within reach: The nearest seedling is 6.0 m")
        # land that was not read: the server knows no seedling there, and says so when asked
        v.play(UNREAD, 2.0)
        assert tap(v, UNREAD, 1.0) == 0 and not s.gather.sites
        assert s.commands.answer("/seedling").startswith("This land was not read: the server knows no seedling here (6 elsewhere")
        assert s.commands.answer("/seedling take").startswith("Not done: no seedling is within reach")
        # no room in the messages for the effect: the Wood comes all the same, the sound too, and nothing is half-made
        v.play(before(C), 2.0)
        from ds.world import own_shot
        real_make, asked = own_shot.make, []

        def no_room(combat, parts, where=None):
            asked.append(list(parts))
            raise ValueError("the messages have no room for 1 more things")
        own_shot.make = no_room
        try:
            assert tap(v, before(C)) in (1, 2) and part.harvested == 1
        finally:
            own_shot.make = real_make
        assert asked == [["burst"], ["crown"]] and part._leaves.failed == {"burst", "crown"} and not part._leaves.guns
        assert not told.effects and 10380 not in world.producer.entities and 10381 not in world.producer.entities
        # harvested: by the key (the line), and by the command
        assert tap(v, before(C), 1.0) == 0 and part.refused == 1
        assert red(v)[-1] == "This seedling is harvested: it grows back in a few minutes", red(v)
        assert re.fullmatch(r"Not done: that seedling is harvested already: it grows back in [456] min",
                            s.commands.answer("/seedling take"))
        # the command harvests as F does, and goes to one that stands
        said = s.commands.answer("/seedling go")
        assert "A seedling 1.4 m tall stands 2.1 m ahead of you: F harvests it." in said, said
        v.play(before(A, 214.0), 2.0)                        # the game went where it was moved to
        assert s.commands.answer("/seedling take") == "The seedling 2.1 m from you is harvested, as F does it."
        assert part.harvested == 2 and left(v, A) is not None
        assert s.commands.answer("/seedling nonsense") == "Not done: say /seedling, /seedling go, /seedling take or /seedling grow"
        v.leave()
    with Clock() as clock:                                   # without gathering there is nothing to ask
        v = One("refused-off", clock, **{**QUIET, "ALTA_GATHER": "0"}, **ALL_ON)
        v.join(before(A), 1.0)
        assert v.s.seedlings is None and tap(v, before(A), 1.0) == 0
        assert v.s.commands.answer("/seedling") == "Not done: gathering is off (ALTA_GATHER=1): the server knows no seedling"
        v.leave()


# --- aim: a wide one, and what lies at the feet --------------------------------------------------------------------------------
def test_wide_one_is_in_reach_at_its_edge_and_the_twig_at_the_feet_still_comes():
    with Clock() as clock:
        v = One("wide", clock, **QUIET)
        v.join(before(B, 400.0), 2.0)
        s, part = v.s, v.s.seedlings
        wide = foliage.load().around(B[0], B[1], 10.0, "pick")[0]
        assert 280.0 < wide.radius < 300.0, wide.radius      # its edge is 1.1 m ahead, its stem 4 m
        assert tap(v, before(B, 400.0), 1.0) == 0 and not s.gather.sites, "before this work: the stem is out of reach"
        os.environ["ALTA_SEEDLING"] = "told,claim"
        assert tap(v, before(B, 400.0), 1.0) == 0 and not s.gather.sites, "and so it is without the word aim"
        os.environ["ALTA_SEEDLING"] = "aim"
        assert part.looked_at(foliage.load()) is wide
        assert tap(v, before(B, 400.0)) in (1, 2) and left(v, B, OAK) is not None
        # 6 m before its stem the look ends before its box
        v.play(before(C, 600.0), 2.0)
        assert part.looked_at(foliage.load()) is None and tap(v, before(C, 600.0), 1.0) == 0
        # D: the seedling ahead comes first; the twig at the feet comes at the next press, as it did before
        v.play(before(D), 2.0)
        assert tap(v, before(D)) in (1, 2) and left(v, D) is not None and site_of(v, D_TWIG, TWIG) is None
        assert tap(v, before(D)) in (1, 2) and site_of(v, D_TWIG, TWIG) is not None, "the twig"
        from ds.world import red_message
        lines, made = len(red(v)), red_message._now.shown
        assert tap(v, before(D), 1.0) == 0 and part.refused == 0, "told is off: the old answer, not this module's"
        assert not [t for t in red(v)[lines:] if "seedling" in t]
        # the old answer IS a line under the compass (the start file has ALTA_RED_MESSAGES=1, ALTA_RED_LINE=own)
        assert red(v)[-1] == "Nothing is left here" and red_message._now.shown == made + 1, red(v)
        v.leave()


# --- the land claim -----------------------------------------------------------------------------------------------------------
def test_claim_a_seedling_on_your_land_takes_a_day_or_two():
    with Clock() as clock:
        v = One("claim", clock, **QUIET, ALTA_SEEDLING="claim,told")
        v.join(before(E), 2.0)
        s, part = v.s, v.s.seedlings
        assert not part.on_claim(*E[:2])
        # A claim of the player's, as building.py knows them: its own list is what its claim_at reads. (Founding one by
        # /build ranch asks for the real ground under the feet, and this stand-in stands at a made-up height.)
        from ds.world.building import Claim
        building = s.trade.placing.building
        claim, real = Claim("tent", (E[0], E[1] + 300.0, 0.0), 0.0), building.claims
        building.claims = lambda: [*real(), claim]
        assert building.claim_at(*E[:2]) is claim
        assert part.on_claim(*E[:2]) and part.on_claim(*E2[:2]) and not part.on_claim(*A[:2])
        assert tap(v, before(E)) in (1, 2)
        assert 86400.0 - 3.0 <= left(v, E) <= 172800.0, left(v, E)          # READ: 24 to 48 hours
        assert tap(v, before(E), 1.0) == 0
        assert red(v)[-1] == "This seedling is harvested: it takes many hours to grow back", red(v)
        assert re.search(r"harvested, back in (2[4-9]|3\d|4[0-8]) h\. ", s.commands.answer("/seedling")), s.commands.answer("/seedling")
        os.environ["ALTA_SEEDLING"] = "told"                 # without the word claim: the usual 4 to 6 minutes
        v.play(before(E2), 2.0)
        assert tap(v, before(E2)) in (1, 2) and 237.0 <= left(v, E2) <= 360.0
        v.leave()


# --- harvested stays harvested --------------------------------------------------------------------------------------------------
def test_kept_over_a_rejoin_and_a_new_server_and_back_when_its_time_is_over():
    with Clock() as clock, Told() as told:
        v = One("kept", clock, **QUIET, **ALL_ON)
        assert QUIET["ALTA_WORLD_START"] == "1"
        v.join(before(A), 2.0)
        s, world, first = v.s, v.world, v.s.seedlings
        assert tap(v, before(A)) in (1, 2) and len(told.effects) == 2
        wood, was = _bag(v)[WOOD], left(v, A)
        v.leave()
        saved = v.file["world"]["parts"]["gathering_sites"]["sites"]
        assert len(saved) == 1 and json.dumps(saved).count(f"{SUMAC}@{round(A[0])},{round(A[1])},{round(A[2])}") == 1, saved
        _alone(v, 10.0)
        # the next game into the kept world
        v.join(before(A), 2.0)
        part = s.seedlings
        assert part is not first and v.world is world and part.harvested == 0
        assert was - 20.0 <= left(v, A) < was, (was, left(v, A))
        assert tap(v, before(A), 1.0) == 0 and _bag(v)[WOOD] == wood and part.refused == 1
        assert red(v)[-1] == "This seedling is harvested: it grows back in a few minutes", red(v)
        # another one in this join: the helpers are made anew for this connection, and told
        v.play(before(C), 2.0)
        assert tap(v, before(C)) in (1, 2) and len(told.effects) == 4 and part._leaves.told == 2
        assert {10380, 10381} <= set(world.producer.entities)
        v.leave()
        assert s.keeper.close()
        v.end()
    with Clock() as clock:                                   # a new run of the server, the same file
        v = One("kept", clock, **QUIET, **ALL_ON)
        v.join(before(A), 2.0)
        s, part = v.s, v.s.seedlings
        assert left(v, A) is not None and left(v, C) is not None and left(v, D) is None
        assert was - 40.0 <= left(v, A) < was
        assert tap(v, before(A), 1.0) == 0 and part.refused == 1
        # its time is over (the test moves it there), but the player stands before it: READ, nobody within 50 m
        site_of(v, A).back = v.world.clock + 1.0
        v.play(before(A), 3.0)
        assert left(v, A) is not None and left(v, A) <= 0.0
        assert "harvested, back when you are 50 m away" in s.commands.answer("/seedling")
        assert tap(v, before(A), 1.0) == 0 and red(v)[-1] == "This seedling is harvested: it grows back when you leave"
        # 60 m away it is back, and gives Wood again
        v.play(before(A, 6000.0), 3.0)
        assert site_of(v, A) is None, "it stands again"
        v.play(before(A), 2.0)
        assert tap(v, before(A)) in (1, 2) and part.harvested == 1
        v.leave()


# --- told: the line under the compass, and the red line's 49 numbers ----------------------------------------------------------
def test_told_says_a_fixed_line_every_time_and_takes_two_of_the_red_lines_numbers():
    """red_message gives every different text one of 49 announced numbers and keeps it for as long as the server runs.
    A line that named the seconds left used all 49 up in one long look at a harvested seedling (the checker of swarm 12)."""
    from ds.world import red_message, seedlings as S
    pool = red_message.LAST - red_message.FIRST + 1
    red_message._numbers.clear()                             # what earlier tests of this process took is not asked about here
    # the server before, and still without the word told: "Nothing is left here", once for each seedling in a join
    with Clock() as clock:
        v = One("told-off", clock, **QUIET)
        v.join(before(A), 2.0)
        assert (QUIET["ALTA_RED_MESSAGES"], QUIET["ALTA_RED_LINE"]) == ("1", "own"), "the start file's own settings"
        assert tap(v, before(A)) in (1, 2) and red_message._now.shown == 0
        for _ in range(4):
            assert tap(v, before(A), 3.0) == 0
        assert red_message._now.shown == 1 and red(v) == ["Nothing is left here"], red(v)
        v.play(before(C), 1.0)
        assert tap(v, before(C)) in (1, 2) and tap(v, before(C), 3.0) == 0
        assert red_message._now.shown == 2 and red(v) == ["Nothing is left here"] and v.s.seedlings.refused == 0
        assert list(red_message._numbers) == ["Nothing is left here"], red_message._numbers
        v.leave()
    red_message._numbers.clear()
    with Clock() as clock:
        v = One("told", clock, **QUIET, ALTA_SEEDLING="told")
        v.join(before(A), 2.0)
        part = v.s.seedlings
        assert tap(v, before(A)) in (1, 2)
        site_of(v, A).back = v.world.clock + 100.0           # its last 100 seconds, and the player presses F all the while
        presses = lines = 0
        while presses < 60:
            made = red_message._now.shown
            assert tap(v, before(A), 1.6) == 0               # a press about every 1.75 s
            presses += 1
            lines += red_message._now.shown - made
        assert left(v, A) <= 0.0, "pressed on until its time was over and only the player kept it away"
        assert lines == presses == part.refused == 60, (presses, lines, part.refused)        # every press is told
        mine = [t for t in red_message._numbers if "seedling" in t]
        assert mine == [S.SAID[0][1], S.SAID_AWAY] == red(v), (mine, red(v))
        assert len(red_message._numbers) == 2 and pool == 49, red_message._numbers
        # so the others keep theirs: a new text of another module still gets a number and is a red line
        made = red_message._now.shown
        assert red_message.say("Test: some other refusal of the server") and red_message._now.shown == made + 1
        assert red_message.number_for("Test: one more of another module") is not None
        v.leave()
    # all that told can ever say: four sentences, whatever the time left, each short enough for the banner too
    every = {S.said_for(seconds / 4) for seconds in range(-8, 4 * 172800 + 8, 3)} | {S.said_for(1e9), S.said_for(0.001)}
    assert every == {S.SAID_AWAY, *(text for _most, text in S.SAID)} and len(every) == 4, every
    from ds.world import hud_status
    assert all(len(text) <= hud_status.LETTERS and not re.search(r"\d", text) for text in every), every
    assert [S.said_for(x) for x in (0.0, 1.0, 360.0, 600.0, 601.0, 5400.0, 5401.0, 86400.0, 172800.0)] == [
        S.SAID_AWAY, *[S.SAID[0][1]] * 3, *[S.SAID[1][1]] * 2, *[S.SAID[2][1]] * 3]


# --- /seedling take: where F does nothing, it does nothing ----------------------------------------------------------------------
def test_take_is_refused_where_the_key_does_nothing():
    with Clock() as clock:
        v = One("take", clock, **QUIET, **ALL_ON)
        v.join(before(C), 2.0)
        s, world, part = v.s, v.world, v.s.seedlings

        def both(why: str) -> None:
            """F and the command, in the state the test has made: neither harvests, and the command says why."""
            wood = _bag(v).get(WOOD, 0)
            assert tap(v, before(C), 1.0) == 0, "the key itself does nothing here"
            assert s.commands.answer("/seedling take") == "Not done: " + why, s.commands.answer("/seedling take")
            v.play(before(C), 1.5)
            assert _bag(v).get(WOOD, 0) == wood and left(v, C) is None and part.harvested == 0 and not s.gather.sites
        assert part.key_kept(0.0) == ""
        # a window is open
        s.panels.open = "inventory"
        both("a window is open: close it first, F does nothing in it")
        s.panels.open = None
        # F belongs to a chest first (the chests' own question, answered by the test)
        real = s.loot.nearest
        s.loot.nearest = lambda yaw=None: 7
        try:
            both("F is for something else here: a chest, a shopkeeper or a campfire is in reach")
        finally:
            s.loot.nearest = real
        # a dead animal in reach: F is for skinning it (gathering's own question, answered by the test)
        real = s.gather.body
        s.gather.body = lambda: 99
        try:
            both("F is for the dead animal beside you here")
        finally:
            s.gather.body = real
        assert part.key_kept(0.0) == ""
        # the player is down
        world.hurt(10_000.0, "the test", "fall")
        v.play(before(C), 1.0)
        assert world.health.down and world.health.current <= 0
        both("you are down, get up first (/respawn)")
        assert s.commands.answer("/seedling").startswith("The nearest seedling is 1.0 m away, 1.4 m tall: it stands."), "asking is free"
        v.leave()
    with Clock() as clock:                                   # and with nothing in the way it harvests, as before
        v = One("take-free", clock, **QUIET, **ALL_ON)
        v.join(before(C), 2.0)
        assert v.s.commands.answer("/seedling take") == "The seedling 1.0 m from you is harvested, as F does it."
        v.play(before(C), 1.5)
        assert _bag(v).get(WOOD, 0) in (1, 2) and left(v, C) is not None and v.s.seedlings.harvested == 1
        v.leave()


# --- with the switches off: every byte as before ---------------------------------------------------------------------------------
def _visit(v) -> int:
    """A visit with two seedlings harvested, a twig picked up, two presses at harvested ones and one before the wide one
    (which is a third harvest with the word aim) -> the Wood it gave."""
    v.join(before(A), 2.0)
    had = _bag(v).get(WOOD, 0)
    tap(v, before(A))
    tap(v, before(A), 1.0)
    v.play(before(B, 400.0), 1.0)
    tap(v, before(B, 400.0), 1.0)
    v.play(before(D), 1.0)
    for _ in range(3):
        tap(v, before(D), 1.0)
    won = _bag(v).get(WOOD, 0) - had
    v.leave()
    return won


def _visit_main(key: str) -> None:
    import random
    what = json.loads(key)
    real = random.Random

    class Seeded(real):                                      # what the server draws by chance is the same in every visit:
        def __init__(self, seed=None):                       # many parts make a random.Random() of their own
            super().__init__(5 if seed is None else seed)
    random.Random = Seeded
    random.seed(5)
    with Clock() as clock:
        v = One("visit", clock, **{**QUIET, "ALTA_WEATHER_SEED": "5"}, **what["env"])
        won = _visit(v)
        sent = [data for data, _addr in v.s.transport.sent]
    h = hashlib.sha256()
    for data in sent:
        h.update(len(data).to_bytes(4, "little") + data)
    import ds.world.gathering as g
    old = "ds.world.seedlings" not in sys.modules
    assert old == bool(what.get("old")) and (not old or Path(g.__file__).parent != ROOT / "ds" / "world"), g.__file__
    part = None if old else v.s.seedlings
    did = 0 if old else part.refused                         # what this module did: F at a harvested one, told by it
    assert old or part.harvested == (3 if "aim" in what["env"].get("ALTA_SEEDLING", "") or what["env"].get("ALTA_SEEDLING") == "1"
                                     else 2), "the harvests of the visit went through this module's question"
    if what.get("keep"):                                     # for looking at two visits that differ
        Path(what["keep"]).write_text("\n".join(data.hex() for data in sent), encoding="ascii")
    print(len(sent), h.hexdigest()[:32], int(won), did)


def _visit_bytes(old: str = "", **env) -> tuple:
    """(packets, a number for all their bytes, the Wood, how often this module told a refusal) of _visit in a process of its
    own: what a server draws by chance depends on everything made in the process before (tests/test_world_start.py)."""
    key = json.dumps({"old": old, "env": env}, sort_keys=True)
    out = subprocess.run([sys.executable, os.path.abspath(__file__), "--visit", key], capture_output=True, text=True, timeout=100,
                         env={**os.environ, "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"})
    assert out.returncode == 0, out.stderr[-2500:]
    return tuple(out.stdout.split()[-4:])


def _the_server_before() -> str:
    """The copy of the server from before this work: beside the worker's copy, or under the project's emulator_out."""
    for folder in (ROOT.parent.parent / "base", ROOT.parent / "emulator_out" / "swarm12" / "base"):
        if (folder / "ds" / "world" / "gathering.py").is_file() and not (folder / "ds" / "world" / "seedlings.py").exists():
            return str(folder)
    return ""


def test_bytes_with_the_switches_off_are_those_of_the_server_before():
    off = _visit_bytes()
    assert int(off[0]) > 300 and int(off[2]) >= 3 and off[3] == "0", off         # three rolls of Wood; this module did nothing
    assert _visit_bytes(**{name: "0" for name in MINE}) == off, "an off word is as good as no word"
    before_work = _the_server_before()
    if before_work:
        was = _visit_bytes(old=before_work)
        assert was == off, ("packets, their bytes, the Wood", was, off)
        print(f"     {off[0]} packets, the same bytes as with the four changed files of {before_work}")
    else:
        print("     NOT COMPARED with the server from before: emulator_out/swarm12/base is not there")
    theirs = {k: BAT[k] for k in MINE if k in BAT}           # the start file as it is: known names, words that were seen
    assert all(theirs[k] == {"ALTA_SEEDLING": "aim,told", "ALTA_SEEDLING_SOUND": "1", "ALTA_SEEDLING_LEAVES": "burst"}[k] for k in theirs), \
        (theirs, "another value than the one that was seen: name its run here")
    if len(theirs) == 3:
        owner = _visit_bytes(**theirs)
        assert owner[1] != off[1] and int(owner[3]) == 2, ("the start file's three lines do what they say", owner, off)
    on = _visit_bytes(**ALL_ON)
    assert on[1] != off[1] and int(on[3]) == 2, ("the check sees a difference when there is one", on, off)


# --- the settings ---------------------------------------------------------------------------------------------------------------
def test_settings_are_read_as_the_file_says():
    from ds import switches
    from ds.world import seedlings as S
    kept = {k: os.environ.pop(k, None) for k in MINE}
    try:
        assert not S.any_on() and S.rules() == frozenset() and not S.sounds() and S.leaves() == frozenset()
        for word, want in (("1", {"aim", "told", "claim"}), ("on", {"aim", "told", "claim"}), ("aim", {"aim"}), (" Told , claim ", {"told", "claim"}),
                           ("0", set()), ("off", set()), ("aim,0", set()), ("", set()), ("nonsense", set()), ("aim,nonsense", {"aim"})):
            os.environ[S.SWITCH] = word
            assert S.rules() == want and S.any_on() == bool(want), (word, S.rules())
        del os.environ[S.SWITCH]
        for word, want in (("1", {"burst"}), ("burst", {"burst"}), ("burst,crown", {"burst", "crown"}), ("crown", {"crown"}),
                           ("1,crown", {"burst", "crown"}), ("0", set()), ("leaves", set())):
            os.environ[S.LEAVES_SWITCH] = word
            assert S.leaves() == want, (word, S.leaves())
        del os.environ[S.LEAVES_SWITCH]
        for word, want in (("1", True), ("yes", True), ("0", False), ("", False), ("sound", False)):
            os.environ[S.SOUND_SWITCH] = word
            assert S.sounds() is want, word
        known = {row[0]: row for row in switches.SWITCHES}
        assert all(name in known and known[name][1] in ("", "off") and known[name][3] == "ds/world/seedlings.py" for name in MINE), \
            [known.get(name) for name in MINE]
        assert not switches.unlisted & set(MINE)
        assert [S.when(s) for s in (0.2, 40, 89, 90, 241, 300, 5399, 5400, 86400, 172800)] == \
            ["1 s", "40 s", "89 s", "2 min", "5 min", "5 min", "90 min", "2 h", "24 h", "48 h"]
        assert all(S.ENTITIES[n] in range(10380, 10400) for n in S.ENTITIES) and set(S.ENTITIES) == set(S.EFFECTS)
    finally:
        for k, value in kept.items():
            os.environ.pop(k, None)
            if value is not None:
                os.environ[k] = value


if __name__ == "__main__":
    if sys.argv[1:2] == ["--visit"]:                         # one visit in a process of its own, see _visit_bytes
        try:
            _visit_main(sys.argv[2])
        finally:
            shutil.rmtree(FOLDER, ignore_errors=True)
        sys.exit(0)
    bad = 0
    try:
        for name, test in [(n, t) for n, t in list(globals().items())
                           if n.startswith("test_") and (len(sys.argv) < 2 or any(a in n for a in sys.argv[1:]))]:
            t0 = time.perf_counter()
            try:
                test()
                print(f"ok   {name}  ({time.perf_counter() - t0:.1f} s)", flush=True)
            except Exception:
                bad += 1
                print(f"FAIL {name}", flush=True)
                traceback.print_exc()
    finally:
        shutil.rmtree(FOLDER, ignore_errors=True)
    print(f"failed: {bad}")
    sys.exit(1 if bad else 0)
