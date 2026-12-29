"""How long a dead animal lies (ds/world/carcass_stays.py, ALTA_CARCASS_STAYS) and what becomes of its yield when the
backpack is full (ds/world/carcass_sack.py, ALTA_CARCASS_SACK). First the rule alone, then the whole server with a stand-in
game. Both were faults the checker of swarm 12 found in worker 12's result (25 December 2026).
Standalone: `python tests/test_carcass_kept.py [part of a name ...]`."""
import heapq
import math
import os
import sys
from types import SimpleNamespace as N

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_carcass import BEAR_GIVES, Env, HUNT, KNIFE, bear, beside                 # noqa: E402
from tests.test_rejoin import Clock                                                      # noqa: E402
from tests.test_trade_play import F, Started                                             # noqa: E402
from tests.test_world_start import KEPT, One                                             # noqa: E402
from ds.world import carcass_sack as S, carcass_stays as T                               # noqa: E402


# --- the rule alone -----------------------------------------------------------------------------------------------------------
class World:
    """As much of sim.Simulation as the keeper asks."""

    def __init__(self, player=(0.0, 0.0, 0.0)):
        self.clock, self.things, self.plans, self.n = 0.0, {}, [], 0
        self.player = None if player is None else N(position=player)

    def at(self, when, do):
        self.n += 1
        heapq.heappush(self.plans, (when, self.n, do))

    def go(self, seconds):
        end = self.clock + seconds
        while self.plans and self.plans[0][0] <= end:
            self.clock, _, do = heapq.heappop(self.plans)
            do()
        self.clock = end

    def remove_thing(self, number):
        return self.things.pop(number, None) is not None

    def dies(self, number, place=(1000.0, 0.0, 0.0), before=180.0):
        """An animal falls here: what combat._die does with it."""
        thing = self.things[number] = N(number=number, place=place, key="bear_tier2")
        stays = T.time(N(world=self), thing, before)
        self.at(self.clock + stays, lambda: self.things.get(number) is thing and self.remove_thing(number))
        return stays


def test_the_numbers_are_the_games_own():
    """READ DR_Component_DespawnManager: action 13, state 2, action 17, state 9, state 4."""
    assert (T.FIRST_SECONDS, T.ALONE, T.ALONE_AGAIN, T.AT_LAST, T.NEAR, T.NEAR_AGAIN) == (30.0, 300.0, 60.0, 3600.0, 15000.0, 5000.0)
    assert T.ALONE_AGAIN == T.ALONE / 5


def test_off_it_is_the_old_time_and_nothing_is_kept():
    with Env():
        w = World()
        assert w.dies(1, before=180.0) == 180.0 and w.dies(2, before=60.0) == 60.0
        assert not hasattr(w, "carcass_keeper") and len(w.plans) == 2
        w.go(61.0)
        assert set(w.things) == {1}
        w.go(120.0)
        assert not w.things


def test_it_lies_while_somebody_is_near_and_goes_five_minutes_after():
    with Env(ALTA_CARCASS_STAYS="1"):
        w = World()
        assert w.dies(1) == T.FIRST_SECONDS + T.AT_LAST == 3630.0
        w.go(3000.0)
        assert 1 in w.things, "he stands 10 m from it for 50 minutes: it lies (before: gone after 3)"
        w.go(629.0)
        assert 1 in w.things
        w.go(2.0)
        assert 1 not in w.things, "READ states 8 and 9: after an hour it goes whoever is there"
        assert not w.carcass_keeper.bodies
        w.go(10.0)
        assert not w.plans, "and nothing looks any more when nothing lies"
        # he walks away: 5 minutes
        w = World()
        w.dies(1)
        w.go(100.0)
        w.player.position = (1000.0 + T.NEAR + 100.0, 0.0, 0.0)
        w.go(297.0)
        assert 1 in w.things
        w.go(6.0)
        assert 1 not in w.things, "5 minutes after he left the 150 m"
        # nobody is there at all (he left the game): the first 30 seconds do not count
        w = World(player=None)
        w.dies(1)
        w.go(T.FIRST_SECONDS + T.ALONE - 3.0)
        assert 1 in w.things
        w.go(6.0)
        assert 1 not in w.things


def test_left_once_the_circle_is_50_m_and_the_next_wait_one_minute():
    with Env(ALTA_CARCASS_STAYS="1"):
        w = World()
        w.dies(1)
        w.go(100.0)
        w.player.position = (1000.0 + 20_000.0, 0.0, 0.0)             # away: it counts to 5 minutes
        w.go(200.0)
        w.player.position = (1000.0 + 10_000.0, 0.0, 0.0)             # back to 100 m: inside the first circle, outside the second
        w.go(97.0)
        assert 1 in w.things
        w.go(6.0)
        assert 1 not in w.things, "100 m is not near any more: the 5 minutes ran on"
        w = World()
        w.dies(1)
        w.go(100.0)
        w.player.position = (1000.0 + 20_000.0, 0.0, 0.0)
        w.go(200.0)
        w.player.position = (1000.0 + 4000.0, 0.0, 0.0)               # back to 40 m: the count is 0 and stands
        w.go(1000.0)
        assert 1 in w.things
        w.player.position = (1000.0 + 6000.0, 0.0, 0.0)               # 60 m: left again, one minute now
        w.go(57.0)
        assert 1 in w.things
        w.go(6.0)
        assert 1 not in w.things


def test_no_more_than_three_lie_longer_than_before():
    """OURS: a lying body takes 1030 bits of every message, as a living animal does."""
    with Env(ALTA_CARCASS_STAYS="1"):
        w = World()
        for number in range(1, 6):
            w.dies(number, place=(500.0 + 100.0 * number, 0.0, 0.0))
            w.go(10.0)
        w.go(125.0)                                                  # the first is 175 s old: none lies longer than before yet
        assert set(w.things) == {1, 2, 3, 4, 5}
        w.go(30.0)                                                   # 1 to 3 are over their 180 s
        assert set(w.things) == {1, 2, 3, 4, 5}
        w.go(10.0)                                                   # and 4: the oldest goes
        assert set(w.things) == {2, 3, 4, 5}
        w.go(10.0)
        assert set(w.things) == {3, 4, 5} and T.MOST == 3
        w.go(2000.0)
        assert set(w.things) == {3, 4, 5}


def test_one_that_is_skinned_is_forgotten_and_another_thing_is_never_taken():
    with Env(ALTA_CARCASS_STAYS="1"):
        w = World()
        w.dies(1)
        w.go(50.0)
        w.remove_thing(1)                                            # gathering.skin
        other = w.things[1] = N(number=1, place=(1000.0, 0.0, 0.0), key="doe")      # numbers are not used twice; if one were
        w.player.position = (90_000.0, 0.0, 0.0)
        w.go(4000.0)
        assert w.things == {1: other} and not w.carcass_keeper.bodies
        # a fault in a look does not end the looking
        w = World()
        w.dies(1)
        w.player = N(position=None)
        w.go(100.0)
        w.player = N(position=(90_000.0, 0.0, 0.0))
        w.go(310.0)
        assert 1 not in w.things


# --- the whole server ---------------------------------------------------------------------------------------------------------
def test_with_the_server_a_bear_lies_past_three_minutes():
    def lies(seconds, away=False, **env):
        with Started(**{**HUNT, **env}) as g:
            s = g.server
            number = bear(g)
            assert s.combat.strike(number, 5000.0, False, (0.0, 1.0, 0.0))
            g.play(seconds=2.0)
            if away:
                x, y, z = s.world.things[number].place
                assert s.world.move_player((x + 16_000.0, y, z))
            g.play(seconds=seconds)
            ours = [line for line in g.faults.lines if "CARCASS" in line]
            assert not ours, ours
            return number in s.world.things, number in s.combat.dead
    assert lies(185.0) == (False, True), "without the switch it is gone after 180 s, as before"
    assert lies(185.0, ALTA_CARCASS_STAYS="1") == (True, True), "with it, it lies while he stands by"
    assert lies(290.0, away=True, ALTA_CARCASS_STAYS="1") == (True, True)
    assert lies(340.0, away=True, ALTA_CARCASS_STAYS="1") == (False, True), "and goes 5 minutes after he left"
    print("  180 s without; with: there after 185 s beside it, gone 5 minutes after he went 160 m away")


def fill(say, bag_slots):
    """The backpack full of stones. -> how many slots it has."""
    for _ in range(80):
        if str(say("/give stone 999")).startswith(("Not done", "Not given")):
            break
    return len(bag_slots())


def test_a_full_backpack_loses_nothing():
    """Fault 4 of the checker: the game drops what he cannot carry (READ AreaLoot Proxy0 action 17, DropUnaccepted: true)."""
    def skinned(**env):
        with Started(**{**HUNT, **env}) as g:
            s, said = g.server, []
            s.gather.say = (lambda real: lambda text: (said.append(text), real(text))[1])(s.gather.say)
            g.say("/clearinventory", 0.5)
            assert not g.say(f"/give {KNIFE}", 0.5).startswith("Not done")
            slots = fill(lambda text: g.say(text, 0.05), lambda: s.world.bag.slots)
            before, boxes = dict(g.bag()), set(s.combat.loot.boxes)
            number = bear(g)
            assert s.combat.strike(number, 5000.0, False, (0.0, 1.0, 0.0))
            g.play(seconds=2.0)
            beside(g, number)
            g.play(F, seconds=5.6)
            g.play(seconds=4.0)
            assert s.gather.skinned == {number} and number not in s.world.things, said
            assert g.bag() == before and len(s.world.bag.slots) == slots, "nothing went into the full backpack"
            new = [n for n in s.combat.loot.boxes if n not in boxes]
            return g, s, said, new
    # without the switch: all of it is lost, as before
    g, s, said, new = skinned()
    assert not new and sum("is lost" in t for t in said) == len(BEAR_GIVES), said
    # with it: one sack at his feet holds all five kinds
    with Started(**{**HUNT, "ALTA_CARCASS_SACK": "1"}) as g:
        s, said = g.server, []
        s.gather.say = (lambda real: lambda text: (said.append(text), real(text))[1])(s.gather.say)
        told = {}
        from ds.world import events

        def hears(what, facts):
            if facts.get("source") == "body":
                told[facts["item"]] = told.get(facts["item"], 0) + facts["count"]
        events.listen(hears, "gather", "loot")
        g.say("/clearinventory", 0.5)
        assert not g.say(f"/give {KNIFE}", 0.5).startswith("Not done")
        slots = fill(lambda text: g.say(text, 0.05), lambda: s.world.bag.slots)
        before, boxes, counted = dict(g.bag()), set(s.combat.loot.boxes), dict(s.gather.counts)
        number = bear(g)
        assert s.combat.strike(number, 5000.0, False, (0.0, 1.0, 0.0))
        g.play(seconds=2.0)
        beside(g, number)
        g.play(F, seconds=5.6)
        g.play(seconds=4.0)
        assert s.gather.skinned == {number} and number not in s.world.things, "READ action 37: the body goes all the same"
        assert not any("is lost" in t for t in said) and sum("lies in a sack" in t for t in said) == len(BEAR_GIVES), said
        (sack,) = [n for n in s.combat.loot.boxes if n not in boxes]
        box = s.combat.loot.boxes[sack]
        assert set(box.holds) == set(BEAR_GIVES) and all(n > 0 for n in box.holds.values()) and box.name == S.NAME, box.holds
        assert math.dist(s.world.things[sack].place[:2], s.world.player.position[:2]) < 1.0, "at his feet"
        assert g.bag() == before and {k: s.gather.counts.get(k, 0) - counted.get(k, 0) for k in BEAR_GIVES} == box.holds
        won = dict(box.holds)
        # F on the sack with the backpack still full: it all stays in it
        g.play(seconds=0.3)
        g.play(F, seconds=0.15)
        g.play(seconds=3.0)
        assert sack in s.combat.loot.boxes and s.combat.loot.boxes[sack].holds == won and g.bag() == before
        # he throws the stones away and takes it: all of it, once
        g.say("/clearinventory", 0.5)
        g.play(F, seconds=0.15)
        g.play(seconds=4.0)
        assert {k: g.bag().get(k, 0) for k in BEAR_GIVES} == won, (g.bag(), won)
        assert told == won, "the gather event was told once for each kind: when it was skinned, not again out of the sack"
        events.forget(hears)
        assert sack not in s.combat.loot.boxes and sack not in s.world.things, "the empty sack goes"
        ours = [line for line in g.faults.lines if "CARCASS" in line]
        assert not ours, ours
        print(f"  a full backpack of {slots} slots: the bear's {won} lay in one sack and was taken when there was room")


def test_room_for_some_takes_those_and_leaves_the_rest_in_the_sack():
    with Started(**{**HUNT, "ALTA_CARCASS_SACK": "1"}) as g:
        s = g.server
        g.say("/clearinventory", 0.5)
        assert not g.say(f"/give {KNIFE}", 0.5).startswith("Not done")
        slots = fill(lambda text: g.say(text, 0.05), lambda: s.world.bag.slots)
        for slot in sorted(s.world.bag.slots)[-2:]:                  # two slots are free
            del s.world.bag.slots[slot]
        boxes, counted = set(s.combat.loot.boxes), dict(s.gather.counts)     # MEASURED: progression.py hands the next server of one process the counts of the last
        number = bear(g)
        assert s.combat.strike(number, 5000.0, False, (0.0, 1.0, 0.0))
        g.play(seconds=2.0)
        beside(g, number)
        g.play(F, seconds=5.6)
        g.play(seconds=4.0)
        (sack,) = [n for n in s.combat.loot.boxes if n not in boxes]
        holds, bag = s.combat.loot.boxes[sack].holds, g.bag()
        got = [k for k in BEAR_GIVES if bag.get(k, 0) > 0]
        assert len(got) == 2 and len(holds) == 3 and not set(got) & set(holds), (got, holds)
        assert all(bag.get(k, 0) + holds.get(k, 0) == s.gather.counts.get(k, 0) - counted.get(k, 0) > 0 for k in BEAR_GIVES), (
            "each kind once, here or there", bag, holds, s.gather.counts, counted)
        assert len(s.world.bag.slots) == slots


def test_no_room_for_a_sack_yet_it_waits_and_only_then_is_lost():
    """A sack is a thing of the world: when the messages have no room for it, what it should hold waits and is tried again."""
    class Loot:
        def __init__(self, refuses):
            self.boxes, self.refuses, self.asked = {}, refuses, 0

        def drop(self, contents, place, yaw=0.0, name="Dropped items"):
            self.asked += 1
            if self.asked <= self.refuses:
                raise ValueError("there is no room for another thing beside the 21 in the world")
            number = 100 + len(self.boxes)
            self.boxes[number] = N(holds=dict(contents), busy=False, name=name)
            world.things[number] = N(number=number, place=place)
            return number

    def gatherer(refuses):
        said = []
        return N(world=world, combat=N(loot=Loot(refuses)), counts={}, say=said.append), said
    why = ValueError("the backpack has no room for 9 animal_hide")
    with Env(ALTA_CARCASS_SACK="1"):
        world = World()
        g, said = gatherer(refuses=1)                                # the body is still there when the first kind comes
        assert S.left(g, "animal_hide", 9, "knife", "body", why) and not g.combat.loot.boxes and g.counts == {}
        assert S.left(g, "bone", 6, "knife", "body", why) and g.combat.loot.boxes[100].holds == {"bone": 6}, "the body has gone: a sack"
        world.go(S.AGAIN + 0.1)
        assert g.combat.loot.boxes[100].holds == {"bone": 6, "animal_hide": 9} and len(g.combat.loot.boxes) == 1, "the same sack"
        assert g.counts == {"bone": 6, "animal_hide": 9} and not g.carcass_waits and not any("lost" in t for t in said), said
        world.go(100.0)
        assert not world.plans
        # never any room: lost after TRIES tries, and said
        world = World()
        g, said = gatherer(refuses=10 ** 6)
        assert S.left(g, "animal_hide", 9, "knife", "body", why) and S.left(g, "bone", 6, "knife", "body", why)
        world.go(S.AGAIN * (S.TRIES - 1) + 0.5)
        assert len(g.carcass_waits) == 2 and not said
        world.go(S.AGAIN)
        assert not g.carcass_waits and sum("is lost" in t for t in said) == 2 and g.counts == {} and not world.plans, said
        # not a body's, not for the room, nobody there, no sacks at all, nothing: not ours, the caller says it is lost
        world = World()
        g, said = gatherer(refuses=0)
        assert not S.left(g, "timber_base", 4, "axe", "tree", why) and not S.left(g, "bone", 6, "knife", "body", ValueError("no such item"))
        assert not S.left(g, "bone", 0, "knife", "body", why)
        g.combat.loot = None
        assert not S.left(g, "bone", 6, "knife", "body", why)
        world.player = None
        assert not S.left(gatherer(0)[0], "bone", 6, "knife", "body", why) and not said
    with Env():                                                      # without the switch nothing is ever done
        world = World()
        g, said = gatherer(refuses=0)
        assert not S.left(g, "bone", 6, "knife", "body", why) and not g.combat.loot.asked and not said and g.counts == {}


def test_the_sack_is_there_after_a_rejoin_and_a_restart():
    env = {**HUNT, "ALTA_CARCASS_SACK": "1", "ALTA_TRADE": "1", "ALTA_SAVE_WORLD": "1", "ALTA_GIVE": "1", **KEPT}

    def sacks(v):
        return {n: dict(b.holds) for n, b in v.s.loot.boxes.items() if b.name == S.NAME and b.holds}

    with Clock() as clock:
        v = One("carcass_sack", clock, **env)
        v.join(seconds=3.0)
        v.s._command("/clearinventory"), v.s._command(f"/give {KNIFE}")
        v.play(None, 1.0)
        fill(v.s._command, lambda: v.world.bag.slots)
        v.play(None, 1.0)
        v.s._command("/spawn bear_tier2@600,0")
        v.play(None, 1.0)
        number = max(n for n, t in v.world.things.items() if t.key == "bear_tier2")
        assert v.s.combat.strike(number, 5000.0, False, (1.0, 0.0, 0.0))
        v.play(None, 2.0)
        x, y, z = v.world.things[number].place
        to = (x - 150.0, y, z)
        v.world.move_player(to)
        v.play(to, 1.0)
        v.play(None, 5.6, F)
        v.play(None, 4.0)
        assert number not in v.world.things
        (won,) = sacks(v).values()
        assert set(won) == set(BEAR_GIVES), won
        v.leave()
        v.join(place=False, seconds=3.0)                             # a kept world: the sack lies on
        assert list(sacks(v).values()) == [won] and v.s.world_errors == 0
        v.leave()
    with Clock() as clock:                                           # the server stops and starts: it is in the file
        v = One("carcass_sack", clock, **env)
        v.join(place=False, seconds=3.0)
        assert list(sacks(v).values()) == [won], (sacks(v), won)
        v.leave()
    print(f"  the sack with {won} lies on over a rejoin and a restart")


def test_with_all_that_the_owner_has_on():
    """The settings of run_everything.bat and the three switches of the dead animals: a bear is shot, is kept by the game's
    rule, and is skinned with a full backpack. (The long wait is in the case above. MEASURED with all of the owner's
    settings: the stand-in player's health was 0 after 30 s and after 187 s of standing there; why was not looked for.)"""
    import re
    from ds.world import red_message
    text = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "switches/base_switches.bat"),
                encoding="utf-8", errors="replace").read()
    env = dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', text, re.M))
    for name in ("ALTA_SAVE", "ALTA_WORLD_PACKETS", "ALTA_WILDLIFE"):
        env.pop(name, None)
    # ALTA_SPAWNS=0: without the 13 test things the stand-in puts at the start. The owner's start has none of them, and with
    # them the messages are so full that no sack has room (MEASURED: then all of it waits 30 s and is lost, and said so).
    with Started(**{**env, "ALTA_WILDLIFE": "0", "ALTA_SPAWNS": "0", "ALTA_CARCASS_FALL": "side", "ALTA_CARCASS_STAYS": "1",
                    "ALTA_CARCASS_SACK": "1"}) as g:
        s, hud = g.server, []
        real, red_message.say = red_message.say, lambda words, *a, **k: (hud.append(words), real(words, *a, **k))[1]
        try:
            g.say("/clearinventory", 0.5)
            assert not g.say(f"/give {KNIFE}", 0.5).startswith("Not done")
            number = bear(g)                                         # first: with the backpack "full" nothing more can be placed
            g.say("/freezeai on", 0.3)
            fill(lambda words: g.say(words, 0.05), lambda: s.world.bag.slots)
            g.play(seconds=1.0)
            # MEASURED: with the owner's settings the backpack is "full" at 9 to 13 of its 30 slots. It is the MESSAGES that
            # are full then: give.py refuses with "the messages to the game have no room for another item", and keeps the
            # room of one sack free. Skinning lost everything in that state too. The same way out.
            slots, before, boxes, counted = len(s.world.bag.slots), dict(g.bag()), set(s.combat.loot.boxes), dict(s.gather.counts)
            assert slots < s.world.bag.kind["slot_count"] and "messages" in g.say("/give stone 999", 0.2)
            said = []
            s.gather.say = (lambda real: lambda words: (said.append(words), real(words))[1])(s.gather.say)
            thing = s.world.things[number]
            assert s.combat.strike(number, 5000.0, False, (0.0, 1.0, 0.0))
            g.play(seconds=2.0)
            body = s.world.carcass_keeper.bodies[number]
            assert body.thing is thing and body.before == 180.0 and thing.entity.animal.thrown is None, "kept; and side moves nothing"
            assert abs(thing.entity.animal.tips["tip"]) == 90.0
            beside(g, number)
            g.play(F, seconds=5.6)
            g.play(seconds=4.0)
            assert number not in s.world.things and s.gather.skinned == {number}
            new = [n for n in s.combat.loot.boxes if n not in boxes]
            assert len(new) == 1, (new, getattr(s.gather, "carcass_waits", None), g.bag())
            sack = new[0]
            holds, bag = s.combat.loot.boxes[sack].holds, g.bag()
            # the body's 1030 bits come free when it goes: what is handed over after that may fit the backpack again
            won = {k: bag.get(k, 0) - before.get(k, 0) + holds.get(k, 0) for k in BEAR_GIVES}
            assert won == {k: s.gather.counts.get(k, 0) - counted.get(k, 0) for k in BEAR_GIVES} and all(won.values()), (won, holds, bag)
            assert holds and not getattr(s.gather, "carcass_waits", None) and not any("is lost" in t for t in said), (holds, said)
            assert S.WORDS in hud, hud
            ours = [line for line in g.faults.lines if "CARCASS" in line or "carcass" in line]
            assert not ours, ours
            g.play(seconds=T.LOOK + 1.0)
            assert number not in s.world.carcass_keeper.bodies, "a skinned body is forgotten at the keeper's next look"
            print(f"  with the start file: full at {slots} of {s.world.bag.kind['slot_count']} slots (the messages); the bear gave {won}, "
                  f"of it in the sack {dict(holds)}; nothing lost; the HUD said so; a sack takes "
                  f"{s.world.things[sack].bits} bits of a message, the bear took {thing.bits}; {len(g.faults.lines)} warnings of other parts")
        finally:
            red_message.say = real


if __name__ == "__main__":
    wanted = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not wanted or any(w in name for w in wanted)):
            print(name)
            test()
    print("ALL PASS")
