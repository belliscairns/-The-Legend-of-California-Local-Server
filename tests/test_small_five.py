"""Five small things of the play session of 28 December 2026 (swarm 18, group "small"), each with the owner's own switches where the
whole server is needed:
  C  a broken skinning knife does not skin; the game's red line says so; the next whole knife is used (gathering.py, gameplay.py)
  E  a sentence of the trade that is said again within 3 seconds is still written to the log, and comes again after 3 s (trade.py)
  F  the list "Your things" does not open with the chat key down, nor while the chat is open (carry_moves.py)
  K  the sacks of /kit lie as much higher or lower than the map says as the player stands himself (commands.py, kit.py)
  S  ALTA_ROOM_WAITS: one line in the log for what waited a second or more for room in a message (producer.py)
Standalone: PYTHONPATH=. python tests/test_small_five.py [part of a name]"""
import logging
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.support import run, start_file                                                # noqa: E402
from tests.test_carcass import bear, beside                                              # noqa: E402
from tests.test_move_player import up                                                    # noqa: E402
from tests.test_rejoin import Clock, view_call                                           # noqa: E402
from tests.test_trade_play import F, Started                                             # noqa: E402

CHAT, DELETE = 30, 54                                    # button bits: IA_Chat, IA_Delete (Delete and Backspace)
T1, T2 = "skinning_knife_t1", "skinning_knife_t2"


def owners(**more) -> dict:
    """The switches the owner plays with: run_server.bat's files in their order, swarm17_switches.bat too (support.start_file() does not
    read that one). No animals or people of the world's own: the tests put theirs there."""
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "switches", "swarm17_switches.bat"),
              encoding="utf-8", errors="replace") as f:
        last = dict(re.findall(r'(?m)^\s*set "(ALTA_\w+)=(.*)"\s*$', f.read()))
    assert last.get("ALTA_ROOM_WAITS") == "1", "swarm17_switches.bat is not what this test was written for"
    return start_file(**{**last, "ALTA_WILDLIFE": "0", "ALTA_SPAWNS": "0", **more})


class Heard(logging.Handler):
    """Every line the server writes to its log."""

    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())

    def __enter__(self):
        self.level_before = logging.getLogger("ds").level
        logging.getLogger("ds").setLevel(logging.INFO)
        logging.getLogger("ds").addHandler(self)
        return self

    def __exit__(self, *_):
        logging.getLogger("ds").removeHandler(self)
        logging.getLogger("ds").setLevel(self.level_before)


def see(g):
    g.game.call(*view_call(*up(g.server.world.player.position)))
    g.play(seconds=1.0)


def dead_doe(g):
    s = g.server
    number = bear(g, key="doe")
    assert s.combat.strike(number, 5000.0, False, (0.0, 1.0, 0.0)) and number in s.combat.dead
    g.play(seconds=2.0)
    beside(g, number)
    assert s.gather.body() == number
    return number


# --- C: the skinning knife ------------------------------------------------------------------------------------------------
def test_c_a_broken_knife_skins_nothing():
    """What the owner saw, 16:11:17, 16:17:15 and 16:20:50: F held for 5 seconds at a dead animal, the knife broken since 16:08:29."""
    with Started(**owners()) as g, Heard() as log:
        s = g.server
        see(g)
        g.say("/clearinventory", 1.0)
        assert g.say(f"/give {T2}", 1.5).startswith("Given")
        s.quick_slots.put(next(n for n, row in s.world.bag.slots.items() if row[1] == T2))
        g.play(seconds=0.5)
        wear, thing = s.gameplay.durability, s.quick_slots.held["knife"][0]
        for number in (thing, s.gameplay.own_number(T2)):                # broken, under whichever number its wear is kept
            wear._put(number, T2, 0.0, 70.0)
        number = dead_doe(g)
        g.play(F, seconds=5.6)
        g.play(seconds=3.0)
        assert number in s.world.things and number not in s.gather.skinned, "a broken knife skinned the doe"
        assert not g.bag(), g.bag()
        assert "[RED] Rugged Skinning Knife is broken" in log.lines, [x for x in log.lines if "RED" in x]
        assert "[RED] What you were using is broken" not in log.lines and "[RED] You need a skinning knife" not in log.lines
    print("C: F held 5 seconds with a broken knife in its place: nothing is skinned, 'Rugged Skinning Knife is broken': OK")


def test_c_a_broken_knife_does_not_skin_and_the_next_whole_one_is_used():
    from ds.world import red_message
    from ds.world.purse import CURRENCY
    with Started(**owners()) as g, Heard() as log:
        s = g.server
        see(g)
        wear, gather = s.gameplay.durability, s.gather
        assert wear is not None and red_message.on() and s.quick_slots is not None, "the owner plays with wear, red lines and the knife's place"
        g.say("/clearinventory", 1.0)
        assert g.say(f"/give {T2}", 1.5).startswith("Given")
        slot = next(n for n, row in s.world.bag.slots.items() if row[1] == T2)
        s.quick_slots.put(slot)                          # a right click: into its place in the character window (ALTA_KNIFE_PLACE)
        g.play(seconds=0.5)
        thing = s.quick_slots.held["knife"][0]
        assert T2 not in g.bag() and gather._knives() == [(thing, T2)] and gather.knife() == T2
        # a whole knife skins, and the very thing wears: one for each thing it gave (READ DR_Component_Harvestable 21)
        first = dead_doe(g)
        g.play(F, seconds=5.6)
        g.play(seconds=4.0)
        gave = sum(n for k, n in g.bag().items())
        assert first not in s.world.things and gave > 0, g.bag()
        own = s.gameplay.own_number(T2)
        assert own not in wear.state, "it wore under the number of its kind, where nobody looked for it"
        assert wear.left(thing) == wear.most(T2) - gave, (wear.left(thing), gave)
        # broken: F does nothing but say so, in the game's own words
        wear.state[thing]["now"] = 0.0
        second = dead_doe(g)
        log.lines.clear()
        g.play(F, seconds=5.6)
        g.play(seconds=2.0)
        assert second in s.world.things and second not in gather.skinned and gather._skin is None
        assert sum(g.bag().values()) == gave, "a broken knife gave something"
        assert "[RED] Rugged Skinning Knife is broken" in log.lines, [x for x in log.lines if "RED" in x or "GATHER" in x]
        assert not [x for x in log.lines if "[SKIN] begins" in x or ") is skinned:" in x], "it began although the knife is broken"
        assert gather.knife() == T2, "he has a knife: the button and the hints stay as they are"
        # not by another way either
        gather.skin(second)
        assert second in s.world.things and second not in gather.skinned
        # broken in the backpack as in its place: the wear is the thing's own
        s.quick_slots.take_off("knife")
        g.play(seconds=0.5)
        assert gather._knives() == [(thing, T2)] and gather._knife() == (T2, thing, False)
        # a whole knife of a lesser kind beside it: that one is used, and that one wears
        assert g.say(f"/give {T1}", 1.5).startswith("Given")
        other = next(row[0] for row in s.world.bag.slots.values() if row[1] == T1)
        assert gather._knife() == (T1, other, True) and gather.knife() == T1
        beside(g, second)
        before = sum(g.bag().values())
        log.lines.clear()
        g.play(F, seconds=5.6)
        g.play(seconds=4.0)
        more = sum(g.bag().values()) - before
        assert second not in s.world.things and more > 0
        assert wear.left(other) == wear.most(T1) - more and wear.left(thing) == 0.0
        assert not [x for x in log.lines if "is broken" in x], [x for x in log.lines if "is broken" in x]
        # it can be mended: the trader's repair page has it now that it lies in the backpack, and /repair finds it beside a whole twin
        from ds.world import gear, gear_page
        assert (thing, T2) in [row[1:] for row in gear_page._things(gear.now())] and wear.repair_cost(thing) is not None
        assert g.say(f"/give {T2}", 1.5).startswith("Given")
        twin = next(row[0] for row in s.world.bag.slots.values() if row[1] == T2 and row[0] != thing)
        assert gather._knife() == (T2, twin, True) and twin not in wear.state, "a look at a whole knife began a row for it"
        s.panels.purse.amounts[CURRENCY["cash"]] = 1000.0
        assert "repaired by" in g.say(f"/repair {T2} cash", 1.0) and wear.left(thing) == wear.most(T2)
        assert not s.world_errors and not [x for x in g.faults.lines if "GATHER" in x or "GAMEPLAY" in x], g.faults.lines
    print("C: whole it skins and wears; broken it says 'Rugged Skinning Knife is broken' and skins nothing; the Crude one beside it is used: OK")


# what the saved game, the knife's place, the wear and the skinning need
KNIFE_AND_FILE = dict(ALTA_SAVE_WORLD="1", ALTA_TRADE="1", ALTA_QUICK_SLOTS="1", ALTA_KNIFE_PLACE="1", ALTA_WINDOWS="character", ALTA_PAPER_DOLL="1",
                      ALTA_EQUIPMENT="1", ALTA_WEAPON_ITEM="1", ALTA_COMBAT="1", ALTA_DURABILITY="1", ALTA_GIVE_COMMANDS="1", ALTA_GATHER="1",
                      ALTA_GATHER_SQUARES="0", ALTA_SKINNING="1", ALTA_COMBAT_ANIMALS="1", ALTA_ANIMALS="wander", ALTA_ANIMAL_GROUND="1",
                      ALTA_ANIMAL_ATTACK="0", ALTA_ANIMAL_FLEE="0")


def old_file(name, clock, own_row=None, **more):
    """A saved game as the server wrote it until that day: a T2 knife in its place, its wear under "key" (the number of its kind), at 0.
    `own_row`: (now, life) that the knife has under its own number too, from its time in the backpack."""
    from tests.test_persistence import One
    v = One(name, clock, **{**KNIFE_AND_FILE, **more}).join()
    v.s.giver.give(T2, 1.0)
    v.play(None, 1.0)
    q, wear = v.s.quick_slots, v.s.gameplay.durability
    q.put(next(n for n, row in v.world.bag.slots.items() if row[1] == T2))
    wear.state.pop(q.held["knife"][0], None)
    if own_row is not None:
        wear._put(q.held["knife"][0], T2, *own_row)
    wear._put(v.s.gameplay.own_number(T2), T2, 0.0, 70.0)
    v.play(None, 1.0)
    v.leave()
    saved = parts(v)
    assert ["key", None, T2, 0.0, 70] in [list(row) for row in saved["durability"]["at"]], saved["durability"]
    assert saved["quick_slots"]["slots"]["knife"] == [T2, 1.0, *(own_row or ())], saved["quick_slots"]
    return v


def parts(one) -> dict:
    from ds.world import persistence
    return persistence.read(one.path)[1]["progression"]["parts"]


def doe_of(w) -> int:
    w.s._command("/spawn doe@300,0")
    w.play(None, 1.0)
    doe = max(n for n, t in w.world.things.items() if t.key == "doe")
    assert w.s.combat.strike(doe, 5000.0, False, (0.0, 1.0, 0.0)) and doe in w.s.combat.dead
    w.play(None, 1.0)
    return doe


def test_c_the_wear_a_saved_game_keeps_for_the_kind_is_the_knifes_own():
    """The owner's file of 28 December: the knife lies in its place, its wear stands under "key", at 0."""
    from tests.test_persistence import One
    with Clock() as clock:
        old_file("small_knife", clock, own_row=(20.0, 65.0))         # the more worn of the two counts
        for again in (1, 2):                             # the file from before; then the file this server writes
            w = One("small_knife", clock, **KNIFE_AND_FILE).join()
            q, wear, gather = w.s.quick_slots, w.s.gameplay.durability, w.s.gather
            thing = q.held["knife"][0]
            # at the join, before anybody looks at a dead animal: it is broken, and it can be repaired as itself
            assert wear.left(thing) == 0.0 and wear.state[thing]["life"] == 65.0, (again, wear.state)
            assert w.s.gameplay.own_number(T2) not in wear.state and wear.repair_cost(thing) is not None
            assert w.s.gameplay.entity_of(T2) == thing, "a knife in its place is no thing without a number"
            doe = doe_of(w)
            gather.skin(doe)
            w.play(None, 1.0)
            assert doe in w.world.things and doe not in gather.skinned, (again, "the knife of the file is broken, and it skinned")
            assert gather._knife() == (T2, thing, False), (again, gather._knife(), wear.state)
            w.play(None, 1.0)
            w.leave()
            saved = parts(w)
            assert saved["quick_slots"]["slots"]["knife"] == [T2, 1.0, 0.0, 65], (again, saved["quick_slots"])
            assert not [row for row in saved["durability"]["at"] if row[2] == T2], (again, saved["durability"])
    print("C: a knife that a saved game has as broken under its kind is broken, in this join and in the next: OK")


def test_c_a_new_knife_does_not_get_the_wear_of_the_old_one():
    """The same file, and he puts a new knife in the place of the old one and gets rid of that, before he is at a dead animal."""
    from tests.test_persistence import One
    with Clock() as clock:
        old_file("small_new_knife", clock)
        w = One("small_new_knife", clock, **KNIFE_AND_FILE).join()
        q, wear, gather, bag = w.s.quick_slots, w.s.gameplay.durability, w.s.gather, w.world.bag
        old = q.held["knife"][0]
        w.s.giver.give(T2, 1.0)
        w.play(None, 1.0)
        q.put(next(n for n, row in bag.slots.items() if row[1] == T2))
        new = q.held["knife"][0]
        at = next(n for n, row in bag.slots.items() if row[0] == old)
        assert new != old and wear.broken(old) and not wear.broken(new), wear.state
        del bag.slots[at]
        doe = doe_of(w)
        assert gather._knife() == (T2, new, True), ("the new knife has the wear of the old one", gather._knife(), wear.state)
        gather.skin(doe)
        w.play(None, 1.0)
        assert doe in gather.skinned and 0.0 < wear.left(new) < wear.most(T2), wear.state
        w.leave()
        # a file in which the knife itself is gone: its row belongs to nobody, and the next knife is a whole one
        w = old_file("small_no_knife", clock)
        w = One("small_no_knife", clock, **KNIFE_AND_FILE)
        del w.s.keeper.data["progression"]["parts"]["quick_slots"]["slots"]["knife"]
        w.join()
        wear, gather = w.s.gameplay.durability, w.s.gather
        assert not gather._knives() and not wear.state.get(w.s.gameplay.own_number(T2)), wear.state
        w.s.giver.give(T2, 1.0)
        w.play(None, 1.0)
        assert gather._knife()[2] is True
        w.leave()
        w = One("small_no_knife", clock, **KNIFE_AND_FILE).join()
        assert w.s.gather._knife()[2] is True, "the next join gave the new knife the wear of one that is gone"
        w.leave()
    print("C: a new knife put in the place of the broken one of an old file is whole and skins: OK")


# --- E: a sentence of the trade said again ----------------------------------------------------------------------------------
def test_e_a_sentence_said_again_is_in_the_log_and_comes_again_after_three_seconds():
    with Started(**owners()) as g, Heard() as log:
        trade = g.server.trade
        see(g)
        text = "The test keeper has nothing of that for you"
        shown = lambda: log.lines.count("[TRADE] " + text)                                   # noqa: E731
        again = lambda: log.lines.count("[TRADE] " + text + " (said again, not shown)")      # noqa: E731
        trade.say(text)
        assert (shown(), again()) == (1, 0)
        g.play(seconds=2.0)
        trade.say(text)                                  # 2 s after it was shown: not in the chat, but in the log
        assert (shown(), again()) == (1, 1), [x for x in log.lines if "TRADE" in x]
        g.play(seconds=1.5)
        trade.say(text)                                  # 3.5 s after it was SHOWN, 1.5 s after the try in between: shown again
        assert (shown(), again()) == (2, 1), "a try in between moved the clock: who tries every 2 s never reads it again"
        trade.say(text)
        trade.say("Another sentence of the test")
        trade.say(text)                                  # another sentence in between: it is not the same again
        assert (shown(), again()) == (3, 2)
    # and the chat has what the log calls shown, no more (the owner plays with the server's own messages off: here they are on)
    with Started(ALTA_CHAT_MESSAGES="1") as g:
        trade, lines = g.server.trade, g.server.panels.chat.lines
        g.play(seconds=1.0)
        for wait in (0.0, 2.0, 1.5):
            g.play(seconds=wait) if wait else None
            trade.say(text)
        assert sum(1 for line in lines if line == text) == 2, list(lines)
    print("E: said again within 3 s it is in the log and not in the chat; 3 s after it was shown it comes again: OK")


# --- F: the list "Your things" and the chat key -----------------------------------------------------------------------------
def test_f_the_list_does_not_open_with_the_chat_key_nor_while_the_chat_is_open():
    with Started(**owners()) as g, Heard() as log:
        s = g.server
        see(g)
        chat = s.panels.chat
        opened = lambda: sum("the page 'Your things'" in x for x in log.lines)               # noqa: E731
        assert chat._box is not None and not chat.typing and s.panels.open is None
        g.play(CHAT, DELETE, seconds=0.13)               # 16:05:24.007 "buttons 30,54 (Chat, Delete)": one frame
        g.play(seconds=0.5)
        assert chat.typing and opened() == 0 and s.panels.open is None, (chat.typing, s.panels.open)
        g.play(DELETE, seconds=0.13)                     # Backspace is this key too: he takes back a letter
        g.play(seconds=0.5)
        assert chat.typing and opened() == 0 and s.panels.open is None
        g.play(CHAT, seconds=0.13)                       # done typing
        g.play(seconds=0.5)
        assert not chat.typing
        g.play(DELETE, seconds=0.13)                     # the key alone is what it was
        g.play(seconds=0.5)
        assert opened() == 1 and s.panels.open == "shop" and not chat.typing
        g.play(CHAT, seconds=0.13)                       # long after: the chat over the list, as he chose it
        g.play(seconds=0.5)
        assert chat.typing and s.panels.open == "shop"
        g.play(CHAT, seconds=0.13)
        g.play(seconds=0.2)
        s.panels._show(None)
        g.play(seconds=1.5)
        assert s.panels.open is None and not chat.typing
        # the same finger, the two keys one frame apart: the list that came first is shut again
        g.play(DELETE, seconds=0.02)
        assert opened() == 2 and s.panels.open == "shop"
        g.play(DELETE, CHAT, seconds=0.05)
        g.play(seconds=0.5)
        assert chat.typing and s.panels.open is None, (chat.typing, s.panels.open)
        assert not s.world_errors and not [x for x in g.faults.lines if "CARRY" in x], g.faults.lines
    print("F: Delete with the chat key, and Backspace in the chat, open no list; Delete alone does; a frame apart it is shut again: OK")


# --- K: the sacks of /kit -----------------------------------------------------------------------------------------------------
def test_k_the_sacks_of_kit_lie_as_high_as_he_stands():
    with Started(**owners()) as g:
        s = g.server
        see(g)
        land = s.commands._land()
        x, y, _z = s.world.player.position
        low = (x, y, land.at(x, y) - 250.0)              # the map is 2.5 m too high where he stands (MEASURED near the start, 15:54:00)
        assert not s.commands._unread(land, x, y) and s.world.move_player(low)
        for _ in range(3):
            g.game.call(*view_call(*up(low)))
            g.play(seconds=0.4)
        feet = s.world.player.position
        assert abs(feet[2] - low[2]) < 1.0, feet
        assert "kinds of things are in your backpack" in g.say("/kit", 3.0)
        sacks = [t for n, t in s.world.things.items() if n in s.loot.boxes and s.loot.boxes[n].name.startswith("Kit: ")]
        assert len(sacks) >= 8, len(sacks)
        for t in sacks:
            off = t.place[2] - land.at(*t.place[:2])
            assert abs(off - (feet[2] - land.at(*feet[:2]))) < 0.2, (t.place, off)       # with the map's slope, at his height
            assert abs(t.place[2] - feet[2]) < 100.0, "a sack hangs over his head, or lies under the ground he stands on"
        # every other thing a command puts down keeps to the map, as before
        assert s.commands._spot(300.0, 0.0)[2] == round(land.at(*s.commands._spot(300.0, 0.0)[:2]), 1)
    print(f"K: {len(sacks)} sacks of /kit, each 2.5 m under the map's height, as he stands: OK")


# --- S: what waits for room ---------------------------------------------------------------------------------------------------
def test_s_what_waited_a_second_for_room_is_one_line_in_the_log():
    from ds.world import producer as P
    from tests import test_changes as C
    seconds = lambda line: [float(x) for x in re.findall(r": (\d+\.\d) s", line)]             # noqa: E731

    def crowd(**switch):
        """300 things with 20,000 bits of script data each, a message every 2 frames (30 a second): -> the frame each was told in."""
        prod = C.with_switches(lambda: C._share_producer(300, far=lambda n: 1_000.0 + 50.0 * (n * 37 % 300)), **switch)
        data = {n: C.Once(20_000) for n in range(100, 400)}
        for n, d in data.items():
            prod.entities[n].ds_data, prod.entities[n].ds_lost = d.data, d.lost
        first = {}
        for turn in range(150):
            frame = 1 + 2 * turn
            assert prod.produce_frame_bits(frame, max_bits=C.MESSAGE).num_bits <= C.MESSAGE and not prod.failures
            for e in prod.sent.data:
                first.setdefault(e.entity_id, frame)
            prod.arrived(prod.sent)
        assert set(first) >= set(data)
        return prod, first
    with Heard() as log:
        prod, first = crowd(ALTA_ROOM_WAITS="1")
        lines = [x for x in log.lines if x.startswith("[ROOM]")]
        late = {n: f for n, f in first.items() if f - 1 >= P.LATE}
        assert late and lines, (len(late), lines)
        assert sum(int(x.split()[1]) for x in lines) == len(late), (lines, len(late))    # each that waited a second, once; nobody else
        assert all(t >= P.LATE * P.FRAME - 0.05 for x in lines for t in seconds(x)) and all(seconds(x) for x in lines), lines
        worst = max(late, key=late.get)
        assert any(f"entity {worst} (DCR_Prop_OS_Generic_WoodenBarrel_A), it is new: {(late[worst] - 1) * P.FRAME:.1f} s" in x for x in lines), (worst, lines)
        assert all("its script data" in x or "it is new" in x for x in lines) and not prod._late and not prod._late_notes
        assert len(lines) <= (max(first.values()) + P.LATE) // P.LATE + 1, "more than a line a second"
        # what still waits after ten seconds is said once, and how long it was in the end
        log.lines.clear()
        prod = C.with_switches(lambda: C._share_producer(1), ALTA_ROOM_WAITS="1")
        for frame in range(1, 800, 2):
            prod._say_late({100: "its script data"}, set(), frame)
        prod._say_late({}, {100}, 801)
        prod._say_late({}, set(), 801 + P.LATE)          # nothing new: no line
        prod._say_late({101: "where it is"}, set(), 900)
        prod._say_late({}, {101}, 902)                   # it waited two frames: no line
        lines = [x for x in log.lines if x.startswith("[ROOM]")]
        assert len(lines) == 2 and "entity 100" in lines[0] and "and it still waits" in lines[0] and "its script data" in lines[0], lines
        assert seconds(lines[0]) == [round(P.LATE * P.STILL * P.FRAME, 1)], lines              # 9.9 s: ten times LATE
        assert f"{800 * P.FRAME:.1f} s" in lines[1] and "still waits" not in lines[1], lines
        # without the switch the producer keeps no such book, and few things with room for all make no line
        log.lines.clear()
        prod, _first = crowd()
        assert not prod.waits and not prod._late and not [x for x in log.lines if x.startswith("[ROOM]")]
        prod = C.with_switches(lambda: C._share_producer(20), ALTA_ROOM_WAITS="1")
        for turn in range(100):
            prod.produce_frame_bits(1 + 2 * turn, max_bits=C.MESSAGE)
            prod.arrived(prod.sent)
        assert prod.waits and not [x for x in log.lines if x.startswith("[ROOM]")], log.lines
    print(f"S: {len(late)} of 300 things waited a second or more for room and each is named once; nothing waits, nothing is written: OK")


if __name__ == "__main__":
    run(globals())
