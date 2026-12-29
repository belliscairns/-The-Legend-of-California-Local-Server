"""The hand that reaches at a pick-up (ds/world/pickup_hand.py) and sprinting with Shift (ds/world/run_anim.py), in the whole
server with a stand-in for the game: the settings of run_everything.bat, F and Shift over the wire, what goes to the game read
where the server writes it. No game, no port.

Standalone: PYTHONPATH=. python tests/test_pickup_hand_run.py [test_name ...]
The last test starts this file five times more (`--bytes <folder> [ALTA_X=value ...]`, about 4 s each): the same visit with the
switches off, in this folder and in the one it was copied from, must send the same bytes. The folder it was copied from is
emulator_out/swarm12/base beside a worker's copy; from anywhere else (after the merge) SWARM12_BASE=<that folder> names it.

The stand-in game cannot write a walking throttle into its input, so the test puts it into what the server has read of the
input (Wire.throttle); the keys themselves come over the wire."""
import hashlib
import logging
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = ROOT
if "--bytes" in sys.argv:                                    # the same visit with the server of another folder
    ROOT = os.path.abspath(sys.argv[sys.argv.index("--bytes") + 1])
sys.path.insert(0, ROOT)

from ds.world import input_decode, producer  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_trade_play import F, Started  # noqa: E402

FIRE, SPRINT, CROUCH = 0, 18, 19
GATHER1, GATHER2, IDLE, SPRINT_WORD, WALK = 2837, 2805, 47, 370, 56      # numbers of the words in data/Alta.adic
HAND, MOVEMENT, ANIM_SPRINTING = 9, 14, 58                   # members of script 9
SCALAR, MAX_SPEED, MOVER_SPRINTING = 21, 22, 35              # members of script 12
# The folder this one was copied from: emulator_out/swarm12/base beside a worker's copy. After the merge that place is
# another one: SWARM12_BASE=<folder with ds and tests> names it then, or the last test compares only unset with 0.
BASE = os.environ.get("SWARM12_BASE") or os.path.join(os.path.dirname(os.path.dirname(HERE)), "base")
BAD = ("PICKUP_HAND", "RUN", "BEACH", "WORLD", "failed", "PRODUCER", "message", "dictionary")


class Wire:
    """What the server writes for the body ({script: state} for each message with script 9 in it, and its size in bits), and
    the walking throttle the game would have sent."""

    def __init__(self):
        self.sent, self.bits, self.throttle = [], [], 0

    def __enter__(self):
        self.old = producer.encode_ds_data, input_decode.read_input_packet

        def spy(instances, *args, **more):
            out = self.old[0](instances, *args, **more)
            if any(net == 9 for _, net, _ in instances):
                self.sent.append({net: state for _, net, state in instances})
                self.bits.append(out.num_bits)
            return out

        def read(*args, **more):
            packet = self.old[1](*args, **more)
            for c in packet.commands:
                c["Input"]["ThrottleX"] = self.throttle
            return packet
        producer.encode_ds_data, input_decode.read_input_packet = spy, read
        return self

    def __exit__(self, *_):
        producer.encode_ds_data, input_decode.read_input_packet = self.old

    def value(self, script, member, back=-1):
        v = self.sent[back][script].get("var_values", {}).get(member)
        return getattr(v, "number", v)

    def words(self, since=0):
        return [getattr(m[9]["var_values"].get(HAND), "number", None) for m in self.sent[since:]]


OWN = ("ALTA_PICKUP_HAND", "ALTA_PICKUP_HAND_SECONDS", "ALTA_RUN")
SEEN = {"ALTA_PICKUP_HAND": "bare,armed", "ALTA_RUN": "scalar"}      # the start file since 25 December: runs 034507, 034627, 035059


def started(**more):
    """The start file's settings without this file's own switches, then `more`: "off" is off whatever the start file sets."""
    return Started(**{**{k: v for k, v in switches().items() if k not in OWN}, **more})


def faults(g):
    return [x for x in g.faults.lines if any(w in x for w in BAD)]


def empty_hands(g):
    g.server.body_anim.select(0)
    g.play(seconds=1.5)
    assert g.server.body_anim.hands_free, g.server.body_anim


def a_find(g):
    b = g.server.beach
    find = next(f for f in b.finds if f.number is not None)
    x, y, z = find.place
    g.server.world.player.position = (x - 100, y, z)
    g.play(seconds=0.1)
    return find


def press_f(g):
    """A finger on F: 0.13 s, then the server's next messages."""
    g.play(F, seconds=0.13)
    g.play(seconds=0.07)


# --- the hand ----------------------------------------------------------------------------------------------------------
def test_the_start_file_as_it_is_reaches_and_runs():
    """run_everything.bat sets this feature itself since 25 December: exactly what the hidden runs showed (a line taken out
    with REM is the owner's choice), and with the whole start file on one F is one reach and nothing faults."""
    from ds import switches as S
    bat = switches()
    mine = {k: v for k, v in bat.items() if k in OWN}
    assert all(SEEN.get(k) == v for k, v in mine.items()), (mine, "another value than the one that was seen: name its run here")
    assert {row[0] for row in S.SWITCHES if row[3] in ("ds/world/pickup_hand.py", "ds/world/run_anim.py")} == set(OWN)
    if mine != SEEN:
        return
    with Wire() as w, Started(**bat) as g:
        empty_hands(g)
        a_find(g)
        press_f(g)
        g.play(seconds=1.0)
        words = w.words()
        assert (GATHER1 in words) and GATHER2 not in words and words[-1] not in (GATHER1, GATHER2), words
        assert not faults(g), faults(g)


def test_off_without_the_switches():
    with Wire() as w, started() as g:
        s = g.server
        empty_hands(g)
        find = a_find(g)
        press_f(g)
        g.play(seconds=1.0)
        assert find.number is None or find.number not in s.world.things, "F picked it up, as before"
        w.throttle = 127
        g.play(SPRINT, seconds=1.0)
        g.play(seconds=0.5)
        assert "pickup_hand" not in s.__dict__ and "run_anim" not in s.__dict__
        assert not {GATHER1, GATHER2} & set(w.words()), w.words()
        assert SPRINT_WORD in [getattr(m[9]["var_values"].get(MOVEMENT), "number", None) for m in w.sent], "the word went before too"
        assert {m[12]["var_values"].get(SCALAR) for m in w.sent} == {1.0}
        assert not any(MOVER_SPRINTING in m[12]["var_values"] for m in w.sent)
        assert not faults(g), g.faults.lines
    print("    without ALTA_PICKUP_HAND and ALTA_RUN: no word for the hand, the mover is told nothing, %d body messages" % len(w.sent))


def test_f_at_a_thing_and_the_hand_reaches():
    with Wire() as w, started(ALTA_PICKUP_HAND="bare") as g:
        s = g.server
        g.say("/clearinventory", 1.0)
        empty_hands(g)
        seen, cost = [], []
        for n in range(1, 4):
            find, mark = a_find(g), len(w.sent)
            number = find.number
            press_f(g)
            assert number not in s.world.things, g.faults.lines
            word = GATHER1 if n % 2 else GATHER2
            assert w.value(9, HAND) == word, (n, w.words(mark), g.faults.lines)
            with_word = w.bits[-1]
            g.play(seconds=0.2)
            assert w.value(9, HAND) == IDLE, (n, w.words(mark))
            cost.append(with_word - w.bits[-1])
            assert s.body_anim.work is None
            told = [x for x in w.words(mark) if x in (GATHER1, GATHER2)]
            seen.append((len(w.sent) - mark, len(told)))
            g.play(seconds=1.5)                              # the next kinds of thing of this pick: no second reach
            assert s.pickup_hand.count == n and w.value(9, HAND) == IDLE
        assert sum(g.bag().values()) >= 3, g.bag()
        assert max(abs(c) for c in cost) <= 16, ("the word costs what Idle costs, but for the length of its number", cost)
        assert not faults(g), g.faults.lines
    print("    three picks: Gather1, Gather2, Gather1; body messages for each (all, with the word): %s; a body message is %d to %d bits,"
          " with the word %s bits more than with Idle" % (seen, min(w.bits), max(w.bits), cost))


def test_one_pick_is_one_reach_and_what_is_not_picked_up_is_none():
    """gathering.py's own way into the backpack (_win), called as its F calls it: once for a thing, whatever it gives."""
    from ds.world import events
    with Wire() as w, started(ALTA_PICKUP_HAND="bare") as g:
        s = g.server
        empty_hands(g)
        hand, gather = s.pickup_hand, s.gather
        assert gather is not None and gather._win.listed() == [(40, "pickup hand", "before")], "the hook hangs in gathering's list"
        assert s.beach.pick.listed() == [(40, "pickup hand", "after")]
        told = []
        events.listen(lambda what, facts: told.append(facts["item"]), "gather")
        gather._win({"stone": 1, "timber_base": 1, "bone": 1}, "", "ground")       # three kinds of thing of one pick, 0.3 s apart
        g.play(seconds=1.2)
        assert hand.count == 1 and len(told) == 3, (hand.count, told, g.faults.lines)
        for tool, source in (("axe_t1", "tree"), ("", "body"), ("pickaxe_t1", "rock"), ("knife", "ground")):
            gather._win({"stone": 1}, tool, source)          # a blow, skinning: no hand of this kind
            g.play(seconds=0.6)
        assert hand.count == 1 and hand.refused == 0 and len(told) == 7
        for what, facts in (("gather", dict(item="stone", count=1, tool="", source="ground")),      # what is only TOLD is no pick
                            ("gather", dict(item="", count=0, tool="", source="debris")),
                            ("harvest", dict(what="DCR_ResourceNode_Plant", id="1", place=(0, 0, 0))),
                            ("loot", dict(item="x", count=1, source="chest"))):
            events.tell(what, **facts)
            g.play(seconds=0.6)
        assert hand.count == 1 and hand.refused == 0
        gather._win({"beans": 1}, "", "bush")
        g.play(seconds=0.1)
        assert hand.count == 2 and w.value(9, HAND) == GATHER2
        assert not faults(g), g.faults.lines


def test_quick_picks_are_each_one_reach():
    """The checker's two cases (25 December 2026): F at the next thing 0.43 s later, and five plants of two kinds every
    0.7 s. Until the repair everything within 0.45 s of the last hand-over was one pick: 1 reach for 3, 1 for 5."""
    with Wire() as w, started(ALTA_PICKUP_HAND="bare") as g:
        s = g.server
        g.say("/clearinventory", 1.0)
        empty_hands(g)
        hand = s.pickup_hand
        for n in range(3):                                   # a finger on F, the next thing 0.43 s after the first
            find = a_find(g)
            number = find.number
            g.play(F, seconds=0.13)
            assert number not in s.world.things
            g.play(seconds=0.2)
        g.play(seconds=2.0)
        assert hand.count == 3 and hand.refused == 0 and s.body_anim.work is None, (hand.count, hand.refused)
    for every, shown in ((0.7, "0.3"), (0.4, "0.3"), (0.7, "3")):
        with Wire() as w, started(ALTA_PICKUP_HAND="bare", ALTA_PICKUP_HAND_SECONDS=shown) as g:
            s = g.server
            empty_hands(g)
            hand, mark = s.pickup_hand, len(w.sent)
            for n in range(5):                               # each plant gives two kinds of thing, 0.3 s apart
                s.gather._win({"beans": 1, "stone": 1}, "", "bush")
                assert hand.count == n + 1 and s.body_anim.work.word == ("Gather1", "Gather2")[n % 2], (every, shown, n)
                g.play(seconds=every)
            words = [x for x in w.words(mark) if x in (GATHER1, GATHER2)]
            turns = [x for i, x in enumerate(words) if i == 0 or x != words[i - 1]]
            assert hand.count == 5 and hand.refused == 0, (every, shown, hand.count, hand.refused)
            assert turns == [GATHER1, GATHER2, GATHER1, GATHER2, GATHER1], (every, shown, words)
            g.play(seconds=4.0)
            assert s.body_anim.work is None and w.value(9, HAND) == IDLE, "the last reach ends like any other"
            assert not faults(g), g.faults.lines
    print("    F at three things 0.43 s apart: 3 reaches; five plants of two kinds every 0.7 s and every 0.4 s: 5 reaches each, the"
          " words by turns; the same while a word is held for 3 s (each pick begins the reach anew)")


def test_f_at_a_real_thing_of_the_land():
    """gathering.py with the game's own things read (tests/test_gathering.py's stand-in): F at a branch is one reach, F at
    the used-up branch and a blow at a rock are none."""
    from types import SimpleNamespace
    from ds.world import body_anim, pickup_hand as H
    from tests import test_gathering as TG
    try:
        gather, world, said, told, combat = TG.real((5000.0, 5000.0))        # a branch lies 1 m off
        anim = body_anim.BodyAnimation(clock=lambda: world.clock)
        server = SimpleNamespace(body_anim=anim, world=world, health=SimpleNamespace(down=False), gather=gather)
        os.environ["ALTA_PICKUP_HAND"] = "bare"
        H.feed(server)
        hand = server.pickup_hand
        gather.feed_input((), 0.0)
        gather.feed_input((F,), 0.0)
        assert hand.count == 1 and isinstance(anim.work, H.Reach) and anim.work.word == "Gather1"
        assert anim.work.words == {"HandState": "Gather1"}   # the server writes the body's data: the 0.3 s count from here
        world.step(1.0)
        assert 1 <= gather.giver.got["timber_base"] <= 2 and anim.work is None
        gather.feed_input((), 0.0)
        gather.feed_input((F,), 0.0)                         # the same one again: nothing is left of it
        world.step(1.0)
        assert hand.count == 1 and any("Nothing is left" in line for line in said)
        world.go((500.0, 5900.0))                            # a rock, three blows of a pickaxe
        combat.yaw = 90.0
        TG.swing(gather, world, "pickaxe", 3)
        world.step(1.0)
        assert gather.giver.got.get("stone") and hand.count == 1 and hand.refused == 0
        H.feed(server)                                       # the next input: the hook is there once
        assert gather._win.listed() == [(H.ORDER, H.HOOK, "before")]
    finally:
        os.environ.pop("ALTA_PICKUP_HAND", None)
        os.environ["ALTA_GATHER_SQUARES"] = "1"              # as tests/test_gathering.py leaves it


def test_nothing_taken_is_no_reach():
    """A full backpack: the find stays on the sand, at the first F and at every later one, and no hand reaches."""
    with Wire() as w, started(ALTA_PICKUP_HAND="bare") as g:
        s = g.server
        empty_hands(g)
        g.play(seconds=3.0)                                  # the clothes of the start have left the backpack by now
        for _ in range(3):                                   # full, and still full a moment later
            for _ in range(80):
                if g.say("/give stone 999", 0.05).startswith("Not"):
                    break
            else:
                raise AssertionError("the backpack did not fill")
            g.play(seconds=1.0)
        hand, before = s.pickup_hand, dict(g.bag())
        for n in range(3):
            a_find(g)
            mark = len(w.sent)
            press_f(g)
            g.play(seconds=1.0)
            assert hand.count == 0 and g.bag() == before and not {GATHER1, GATHER2} & set(w.words(mark)), (n, hand.count)
        g.say("/clearinventory", 1.0)
        find = a_find(g)
        press_f(g)
        assert hand.count == 1 and w.value(9, HAND) == GATHER1, "with room again it is a pick like any other"


def test_who_goes_down_while_the_hand_reaches_shows_no_hand():
    """The checker's case: the word held 3 s (hidden runs 1 and 2), shot down after the reach began. Until the repair the
    word went on to the game while the player lay there."""
    with Wire() as w, started(ALTA_PICKUP_HAND="bare", ALTA_PICKUP_HAND_SECONDS="3") as g:
        s = g.server
        empty_hands(g)
        a_find(g)
        press_f(g)
        assert s.body_anim.work is not None and w.value(9, HAND) == GATHER1
        mark = len(w.sent)
        s.world.hurt(1000.0, "the test", "command")
        g.play(seconds=0.5)
        assert s.health.down and len(w.sent) > mark, "the body's data went out again at the fall"
        assert not {GATHER1, GATHER2} & set(w.words(mark)), w.words(mark)
        assert s.body_anim.work is None, "and the slot is free with the next input"
        g.play(seconds=4.0)
        assert not {GATHER1, GATHER2} & set(w.words(mark)) and s.pickup_hand.count == 1
        assert not faults(g), g.faults.lines
    from types import SimpleNamespace                        # and between the fall and the next input: the word is not written
    from ds.world import body_anim, pickup_hand as H
    clock = [0.0]
    anim = body_anim.BodyAnimation(clock=lambda: clock[0])
    health = SimpleNamespace(down=False)
    world = SimpleNamespace(clock=0.0, at=lambda when, what: None)
    server = SimpleNamespace(body_anim=anim, world=world, health=health)
    os.environ["ALTA_PICKUP_HAND"] = "bare,pose"
    try:
        H.feed(server)
        anim.posing = True
        assert server.pickup_hand.reach() == "Gather1" and anim.work.words == {"HandState": "Gather1"}
        standing = body_anim.BodyAnimation(clock=lambda: clock[0]).pose()[0]
        assert anim.pose()[0] != standing, "the body bends"
        health.down = True
        assert anim.work.words == {} and anim.pose()[0] == standing, "no word and no bend while down, before any input"
        H.feed(server)
        assert anim.work is None
    finally:
        del os.environ["ALTA_PICKUP_HAND"]


def test_refused():
    with Wire() as w, started(ALTA_PICKUP_HAND="bare") as g:
        s = g.server
        hand, anim = s.pickup_hand, s.body_anim
        assert anim.held is not None, "the start kit has a weapon in the hand"
        assert hand.reach() == "" and hand.refused == 1 and anim.work is None
        g.play(seconds=0.3)
        assert not {GATHER1, GATHER2} & set(w.words())
        os.environ["ALTA_PICKUP_HAND"] = "armed"
        empty_hands(g)
        assert hand.reach() == "" and hand.refused == 2, "armed alone: not with empty hands"
        os.environ["ALTA_PICKUP_HAND"] = "bare"
        from ds.world import skinning
        anim.work = skinning.Work(anim.clock, 5.0)
        assert hand.reach() == "" and hand.refused == 3 and isinstance(anim.work, skinning.Work)
        anim.work = None
        g.play(seconds=0.2)
        assert hand.reach() == "Gather1"
        g.play(FIRE, seconds=0.1)                            # a punch goes first, as in the game's chain
        assert w.value(9, HAND) in (941, 958), w.words()[-4:]
        g.play(seconds=1.5)
        assert anim.work is None and w.value(9, HAND) == IDLE
        s.world.hurt(1000.0, "the test", "command")
        g.play(seconds=0.5)
        assert s.health.down and hand.reach() == "" and hand.refused == 4
        assert not faults(g), g.faults.lines


def test_with_a_weapon_in_the_hand():
    with Wire() as w, started(ALTA_PICKUP_HAND="bare,armed") as g:
        s = g.server
        anim = s.body_anim
        g.play(seconds=1.0)
        assert anim.held is not None and not anim.hands_free
        find = a_find(g)
        number, mark = find.number, len(w.sent)
        press_f(g)
        assert number not in s.world.things and w.value(9, HAND) == GATHER1, (w.words(mark), g.faults.lines)
        assert anim.held is not None, "the weapon stays in the hand (READ: the game does not put it away)"
        g.play(seconds=0.4)
        assert w.value(9, HAND) == IDLE and anim.work is None
        assert s.pickup_hand.reach() == "Gather2"
        g.play(FIRE, seconds=0.1)                            # a shot goes first
        assert w.value(9, HAND) not in (GATHER1, GATHER2), w.words()[-4:]
        assert not faults(g), g.faults.lines


def test_the_body_bends_where_the_server_sends_the_pose():
    from ds.world import pickup_hand as H
    from ds.world.producer import ds_asset_id
    clip = ds_asset_id(H.CLIP[0] + "." + H.CLIP[0].rsplit("/", 1)[1])
    with Wire() as w, started(ALTA_PICKUP_HAND="bare,pose", ALTA_PICKUP_HAND_SECONDS="0.3") as g:
        s = g.server
        anim, hand = s.body_anim, s.pickup_hand
        empty_hands(g)
        standing = anim.pose()[0]
        assert standing != clip
        assert hand.reach() == "Gather1" and anim.pose()[0] == standing, "no pose is sent (first person): the body is left alone"
        g.play(seconds=1.0)
        assert anim.work is None
        anim.posing = True                                   # as with ALTA_POSE=1 while the body rests
        assert hand.reach() == "Gather2" and anim.work.bend
        g.play(seconds=0.1)
        asset, at = anim.pose()
        assert asset == clip and 0.0 < at < 0.2, (asset, at)
        assert w.value(9, HAND) == GATHER2
        g.play(seconds=0.4)
        assert w.value(9, HAND) == IDLE and anim.work is not None and anim.pose()[0] == clip, "the word is over, the body still bends"
        g.play(seconds=1.0)
        assert anim.work is None and anim.pose()[0] == standing
        assert not faults(g), g.faults.lines


def test_the_seconds():
    from ds.world import pickup_hand as H
    for said, means in (("", 0.3), ("0.45", 0.45), ("0.01", 0.1), ("60", 5.0), ("soon", 0.3)):
        os.environ["ALTA_PICKUP_HAND_SECONDS"] = said
        try:
            assert H.seconds() == means, (said, H.seconds())
        finally:
            del os.environ["ALTA_PICKUP_HAND_SECONDS"]


# --- Shift ---------------------------------------------------------------------------------------------------------------
def test_shift_forwards_and_the_mover_is_told():
    with Wire() as w, started(ALTA_RUN="scalar,flag") as g:
        s = g.server
        g.play(seconds=0.5)
        w.throttle = 127
        g.play(seconds=0.5)
        assert w.value(9, MOVEMENT) == WALK and w.value(12, SCALAR) == 1.0 and MOVER_SPRINTING not in w.sent[-1][12]["var_values"]
        mark = len(w.sent)
        g.play(SPRINT, seconds=0.13)                         # a tap is enough to begin
        assert s.run_anim.on and w.value(12, SCALAR) == 1.5 and w.value(12, MOVER_SPRINTING) is True, g.faults.lines
        assert w.value(9, MOVEMENT) == SPRINT_WORD and w.value(9, ANIM_SPRINTING) is True
        assert w.value(12, MAX_SPEED) == 425.0, "the top speed itself stays"
        g.play(SPRINT, seconds=1.0)
        assert len(w.sent) - mark == 1, "held: nothing more is sent"
        g.play(seconds=0.2)                                  # let go
        assert not s.run_anim.on and w.value(12, SCALAR) == 1.0 and w.value(12, MOVER_SPRINTING) is False
        assert w.value(9, MOVEMENT) == WALK and w.value(9, ANIM_SPRINTING) is False
        assert len(w.sent) - mark == 2 and s.run_anim.times == 1
        assert not faults(g), g.faults.lines
    print("    Shift while walking forwards: factor 1.5 and IsSprinting to the mover, one body message at the start and one at the end"
          " (as before), %d to %d bits" % (min(w.bits), max(w.bits)))


def test_no_sprint_where_the_game_has_none():
    with Wire() as w, started(ALTA_RUN="scalar,flag") as g:
        s = g.server
        g.play(seconds=0.5)

        def never(why):
            assert not s.run_anim.on and s.run_anim.why == why, (why, s.run_anim.why)
            assert w.value(12, SCALAR) == 1.0 and not w.value(12, MOVER_SPRINTING), why
            assert w.value(9, MOVEMENT) != SPRINT_WORD and not w.value(9, ANIM_SPRINTING), (why, w.value(9, MOVEMENT))
        w.throttle = -127                                    # backwards
        g.play(SPRINT, seconds=0.5)
        never("not forwards")
        assert w.value(9, MOVEMENT) == WALK
        w.throttle = 0                                       # Shift while standing
        g.play(SPRINT, seconds=0.3)
        never("no Shift")
        w.throttle = 127
        g.play(SPRINT, CROUCH, seconds=0.3)                  # crouched
        never("no Shift")
        g.play(seconds=0.3)
        s.world.hurt(s.health.current - 20.0, "the test", "command")
        g.play(SPRINT, seconds=0.5)
        assert s.health.critical
        never("badly hurt")
        s.world.hurt(1000.0, "the test", "command")
        g.play(SPRINT, seconds=0.5)
        assert s.health.down and not s.run_anim.on
        assert w.value(12, SCALAR) in (0.25, 0.0), "who lies there keeps the factor of downed.py"
        assert not faults(g), g.faults.lines


def test_another_word_is_left_alone():
    """A rider's word, the word of somebody who lies there: only body_anim's own "Sprint" is taken back."""
    from types import SimpleNamespace
    from ds.world import run_anim as R, sim
    from ds.world.producer import Text
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)                 # the game's dictionary, as the server reads it at its start
    os.environ["ALTA_RUN"] = "scalar,flag"
    try:
        anim = SimpleNamespace(sprinting=True, movement="Walk")
        server = SimpleNamespace(body_anim=anim, health=SimpleNamespace(down=False), run_anim=R.Run(anim))
        ride = {"var_members": 67, "var_values": {MOVEMENT: Text(1832), ANIM_SPRINTING: True}}
        assert R.live_state(server, 9, ride) is ride
        own = {"var_members": 67, "var_values": {MOVEMENT: Text(SPRINT_WORD), ANIM_SPRINTING: True}}
        out = R.live_state(server, 9, own)["var_values"]
        assert out[MOVEMENT].number == WALK and out[ANIM_SPRINTING] is False
        server.run_anim.on = True
        assert R.live_state(server, 9, own) is own
        mover = {"var_members": 38, "var_values": {SCALAR: 1.0, MAX_SPEED: 600.0}}
        assert R.live_state(server, 12, mover)["var_values"] == {SCALAR: 1.5, MAX_SPEED: 600.0, MOVER_SPRINTING: True}
        server.health.down = True                            # shot down between two inputs
        assert R.live_state(server, 12, dict(mover, var_values={SCALAR: 0.25, MAX_SPEED: 600.0})) ["var_values"][SCALAR] == 0.25
        assert R.live_state(server, 12, {"var_members": 25, "var_values": {}}) == {"var_members": 25, "var_values": {}}, "another form"
    finally:
        del os.environ["ALTA_RUN"]


def test_sprinting_ends_when_the_player_goes_down():
    with Wire() as w, started(ALTA_RUN="scalar,flag") as g:
        s = g.server
        g.play(seconds=0.5)
        w.throttle = 127
        g.play(SPRINT, seconds=0.5)
        assert s.run_anim.on and w.value(12, SCALAR) == 1.5
        s.world.hurt(1000.0, "the test", "command")
        g.play(SPRINT, seconds=0.5)
        assert s.health.down and not s.run_anim.on and w.value(12, SCALAR) in (0.25, 0.0) and w.value(12, MOVER_SPRINTING) is False


def test_the_other_ways():
    with Wire() as w, started(ALTA_RUN="speed") as g:        # the top speed in the place of the factor
        s = g.server
        g.play(seconds=0.5)
        w.throttle = 127
        g.play(SPRINT, seconds=0.5)
        assert s.run_anim.on and w.value(12, MAX_SPEED) == 637.5 and w.value(12, SCALAR) == 1.0
        assert MOVER_SPRINTING not in w.sent[-1][12]["var_values"]
        g.play(seconds=0.3)
        assert w.value(12, MAX_SPEED) == 425.0
        g.play(SPRINT, seconds=0.3)
        assert w.value(12, MAX_SPEED) == 637.5
        g.play(seconds=0.3)
        assert w.value(12, MAX_SPEED) == 425.0 and not faults(g), g.faults.lines
    with Wire() as w, started(ALTA_RUN="flag") as g:         # the mover's word alone
        g.play(seconds=0.5)
        w.throttle = 127
        g.play(SPRINT, seconds=0.5)
        assert w.value(12, MOVER_SPRINTING) is True and w.value(12, SCALAR) == 1.0 and w.value(12, MAX_SPEED) == 425.0
    with Wire() as w, started(ALTA_RUN="scalar,anydir") as g:        # a hidden run holds Shift and cannot press W
        g.play(seconds=0.5)
        w.throttle = -127
        g.play(SPRINT, seconds=0.5)
        assert g.server.run_anim.on and w.value(12, SCALAR) == 1.5


def test_the_hidden_look_at_the_ordinary_run_and_at_the_sprint():
    """tools/hidden_run.py --keys with ALTA_QA_AIM=1: "press Sprint 3" holds Shift on the server's side and tells the body's
    animation that it runs forward (tests/hidden_keys.py aim_at_the_nearest); the game's own input says it stands. With
    ALTA_RUN=flag the rule "forwards" says no: the words of the ORDINARY run go out. With anydir: those of the sprint.
    Either way the body does not count as standing, so no pose is sent and the game's own graph shows the legs."""
    from ds.world import weapons
    move = weapons.WeaponAnimation.feed_input

    def run(self, buttons, throttle_x, throttle_y, *more, **named):      # as hidden_keys.py does it
        move(self, buttons, 127 if SPRINT in buttons else throttle_x, throttle_y, *more, **named)
    weapons.WeaponAnimation.feed_input = run
    try:
        for ways, word, sprinting, factor in (("flag", WALK, False, 1.0), ("scalar,flag,anydir", SPRINT_WORD, True, 1.5)):
            with Wire() as w, started(ALTA_RUN=ways) as g:
                anim = g.server.body_anim
                assert isinstance(anim, weapons.WeaponAnimation), "the start file's body is the one hidden_keys.py wraps"
                g.play(seconds=0.5)
                assert anim.still and w.throttle == 0
                g.play(SPRINT, seconds=1.0)                  # the game's own throttle stays 0
                assert not anim.still, "no pose goes out: the game's graph has the legs"
                assert w.value(9, MOVEMENT) == word and w.value(9, 3) == WALK, (ways, w.value(9, MOVEMENT), w.value(9, 3))
                assert bool(w.value(9, ANIM_SPRINTING)) is sprinting and bool(w.value(12, MOVER_SPRINTING)) is sprinting
                assert w.value(12, SCALAR) == factor and w.value(12, MAX_SPEED) == 425.0
                g.play(seconds=0.5)
                assert anim.still and w.value(9, MOVEMENT) not in (WALK, SPRINT_WORD) and w.value(12, SCALAR) == 1.0
                assert not bool(w.value(12, MOVER_SPRINTING)) and not faults(g), g.faults.lines
    finally:
        weapons.WeaponAnimation.feed_input = move


def test_a_button_held_while_a_hidden_run_films():
    """tools/hold_key.py writes the order that tests/hidden_keys.py reads, and does not wait for its end."""
    import importlib
    import shutil
    import tempfile
    import time
    from pathlib import Path
    from tools import hold_key
    folder = Path(tempfile.mkdtemp(prefix="w2_hold_key_"))
    orders = folder / "logs" / "keys.txt"
    try:
        began = time.time()
        line = hold_key.order("Sprint", 6.0, orders)
        assert time.time() - began < 1.0 and line.split()[1] == str(SPRINT) and float(line.split()[0]) > began + 5.0
        hold_key.order(str(CROUCH), 1.0, orders, now=began - 10.0)       # an order that is over
        assert hold_key.main(["NoSuchButton", "1"]) == 1 and hold_key.main([]) == 1
        os.environ["ALTA_QA_KEYS"] = str(orders)
        sys.modules.pop("tests.hidden_keys", None)
        keys = importlib.import_module("tests.hidden_keys")
        assert keys.held() == {SPRINT}, keys.held()
    finally:
        os.environ.pop("ALTA_QA_KEYS", None)
        sys.modules.pop("tests.hidden_keys", None)
        shutil.rmtree(folder, ignore_errors=True)


def test_the_log_says_how_fast():
    from types import SimpleNamespace
    from ds.world import run_anim as R
    lines = []

    class Heard(logging.Handler):
        def emit(self, record):
            lines.append(record.getMessage())
    heard = Heard(logging.INFO)
    R.log.addHandler(heard)
    level = R.log.level
    R.log.setLevel(logging.INFO)
    try:
        tracker = SimpleNamespace(latest={"pos": (0.0, 0.0, 0.0), "at": 10.0})
        server, run = SimpleNamespace(body_tracker=tracker), R.Run(None)
        R._measure(server, run, "walk")
        tracker.latest = {"pos": (1800.0, 0.0, 0.0), "at": 13.0}
        R._measure(server, run, "sprint")
        tracker.latest = {"pos": (1800.0 + 1800.0, 0.0, 0.0), "at": 15.0}
        R._measure(server, run, None)
        assert [(k, round(v)) for k, _, v in run.measured] == [("walk", 600), ("sprint", 900)], run.measured
        assert any("ran 3.0 s" in x and "about 600" in x for x in lines) and any("sprinted 2.0 s" in x and "about 900" in x for x in lines)
        R._measure(server, run, "sprint")                    # a stretch too short to measure says nothing
        tracker.latest = {"pos": (9000.0, 0.0, 0.0), "at": 15.4}
        R._measure(server, run, None)
        assert len(run.measured) == 2
        R._measure(SimpleNamespace(), run, "walk")           # no tracker: nothing, and no fault
        assert run.leg is None
    finally:
        R.log.removeHandler(heard)
        R.log.setLevel(level)


# --- leaving, the file, coming back ---------------------------------------------------------------------------------------
def test_saved_left_and_back():
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    on = dict(ALTA_BEACH="1", ALTA_PICKUP_HAND="bare,armed", ALTA_RUN="scalar,flag", ALTA_GIVE_COMMANDS="1")

    def pick(v):
        """F at the nearest thing on the shore -> the words for the hand that went to the game in the second after it. In this
        stand-in the game's frame numbers run ahead, so the body's data (and the word with it) follows the key by 0.3 s."""
        s = v.s
        find = next(f for f in s.beach.finds if f.number is not None)
        x, y, z = find.place
        v.play((x - 100, y, z), 0.3)
        mark = len(w.sent)
        v.play(None, 0.13, F)
        v.play(None, 0.9)
        assert find.number is None
        return [x for x in w.words(mark) if x != IDLE]

    with Wire() as w, Clock() as clock:
        v = One("pickup_hand_run", clock, **on).join()
        assert v.hands is not None and v.s.beach is not None
        told = pick(v)
        hand = v.s.pickup_hand
        assert hand.count == 1 and told and set(told) == {GATHER1} and w.value(9, HAND) == IDLE, told
        v.play(None, 2.0)
        have = sum(n for _, n in v.rows.values())
        assert have >= 1
        w.throttle = 127
        v.play(None, 0.5, SPRINT)
        assert v.s.run_anim.on and w.value(12, SCALAR) == 1.5
        v.leave()                                            # with Shift held: nothing of it may stay
        text = open(v.path, encoding="utf-8").read()
        assert "pickup_hand" not in text and "run_anim" not in text and "Gather" not in text, "nothing of either is saved"
        # the same server, the next join
        w.throttle, mark = 0, len(w.sent)
        v.join()
        mover = [m[12]["var_values"] for m in w.sent[mark:]]
        assert mover, "the body went to the new game"
        assert sum(n for _, n in v.rows.values()) == have, "what was picked up is still there"
        from ds.world import run_anim as R
        assert R.of(v.s) is None or not R.of(v.s).on, "a new join does not begin sprinting"
        assert all(x.get(SCALAR, 1.0) == 1.0 and not x.get(MOVER_SPRINTING) for x in mover), mover
        told = pick(v)
        assert v.s.pickup_hand is not hand and v.s.pickup_hand.count == 1 and hand.count == 1, "a new join has its own, the old one hears nothing more"
        assert told and set(told) == {GATHER1}, told
        row = v.s.beach.pick._row
        assert [(h.order, h.name, h.kind) for h in row] == [(40, "pickup hand", "after")] and row[0].fn.__self__ is v.s.pickup_hand, "one hook, the new join's"
        v.play(None, 1.0)
        w.throttle = 127
        v.play(None, 0.4, SPRINT)
        assert R.of(v.s).on and w.value(12, SCALAR) == 1.5
        v.play(None, 0.3)
        assert w.value(12, SCALAR) == 1.0
        w.throttle = 0
        have = sum(n for _, n in v.rows.values())
        v.leave()
        # a new server reads the file
        x = One("pickup_hand_run", clock, **on).join()
        assert sum(n for _, n in x.rows.values()) == have, (x.rows, have)
        told = pick(x)
        assert x.s.pickup_hand.count == 1 and told and set(told) == {GATHER1}, told
        x.play(None, 1.0)
        x.leave()
        # and with the switches off again the file is read as before
        off = {k: v for k, v in on.items() if k not in ("ALTA_PICKUP_HAND", "ALTA_RUN")}
        y = One("pickup_hand_run", clock, **off).join()
        assert "pickup_hand" not in y.s.__dict__ and "run_anim" not in y.s.__dict__
        assert sum(n for _, n in y.rows.values()) >= have
        y.leave()
    try:
        os.remove(v.path)
    except OSError:
        pass


# --- the same bytes with the switches off ------------------------------------------------------------------------------
def _fixed_dice():
    """The same dice in every run: random.Random() and SystemRandom() without a seed take theirs from the system."""
    import random
    count = [0]

    class Dice(random.Random):
        def __init__(self, x=None):
            if x is None:
                count[0] += 1
                x = 7919 * count[0]
            super().__init__(x)
    random.seed(20261224)
    random.Random = random.SystemRandom = Dice


def _a_visit(settings: list) -> None:
    """`--bytes <folder> [ALTA_X=value ...]`: a join, F at a thing on the shore, Shift forwards and backwards; one check number."""
    _fixed_dice()
    more = dict(x.split("=", 1) for x in settings)
    with Wire() as w, started(**more) as g:
        s = g.server
        g.play(seconds=2.0)
        s.body_anim.select(0)
        g.play(seconds=1.5)
        for _ in range(2):
            a_find(g)
            press_f(g)
            g.play(seconds=1.5)
        w.throttle = 127
        g.play(seconds=0.5)
        g.play(SPRINT, seconds=1.0)
        g.play(seconds=0.3)
        w.throttle = -127
        g.play(SPRINT, seconds=0.5)
        w.throttle = 0
        g.play(seconds=0.5)
        check = hashlib.sha256()
        for data, _addr in s.transport.sent:
            check.update(len(data).to_bytes(4, "little") + data)
        import ds
        print(f"BYTES {len(s.transport.sent)} datagrams, {sum(len(d) for d, _ in s.transport.sent)} bytes, {check.hexdigest()[:32]}")
        print(f"FROM {os.path.dirname(os.path.abspath(ds.__file__))}, {len(w.sent)} body messages, faults {len(g.faults.lines)}")


def _visit(folder: str, *settings: str) -> tuple[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_") or k == "ALTA_WORLD_PACKETS"}
    env.update(PYTHONPATH=folder, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run([sys.executable, os.path.abspath(__file__), "--bytes", folder, *settings], cwd=folder, env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=100)
    lines = [x for x in done.stdout.splitlines() if x.startswith(("BYTES", "FROM"))]
    assert done.returncode == 0 and len(lines) == 2, (done.returncode, done.stdout[-600:], done.stderr[-1200:])
    assert os.path.normcase(os.path.join(folder, "ds")) == os.path.normcase(lines[1].split(",")[0][5:]), (folder, lines[1])
    return lines[0], lines[1]


def test_the_same_bytes_with_the_switches_off():
    plain, where = _visit(HERE)
    assert "faults 0" in where, where
    assert _visit(HERE)[0] == plain, "the visit itself must be the same twice, or this test says nothing"
    assert _visit(HERE, "ALTA_PICKUP_HAND=0", "ALTA_RUN=0", "ALTA_PICKUP_HAND_SECONDS=2")[0] == plain, "switched off by a 0"
    on, where_on = _visit(HERE, "ALTA_PICKUP_HAND=bare", "ALTA_RUN=scalar,flag")
    assert on != plain and "faults 0" in where_on, "with them on the game is sent something else: the visit does use them"
    if os.path.isdir(os.path.join(BASE, "ds")) and os.path.normcase(BASE) != os.path.normcase(HERE):
        before, where_before = _visit(BASE)
        assert before == plain, (before, plain, where_before)
        print("    the same bytes as the folder it was copied from: " + plain[6:])
    else:
        print("    (the folder it was copied from is not there: compared only with the switches unset and set to 0) " + plain[6:])


if __name__ == "__main__":
    if "--bytes" in sys.argv:
        _a_visit(sys.argv[sys.argv.index("--bytes") + 2:])
    else:
        from tests.support import run
        run(globals(), end="all passed")
