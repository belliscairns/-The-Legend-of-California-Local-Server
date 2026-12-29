"""The death coffin (ds/world/coffin.py, the ALTA_COFFIN_... switches) in the whole server with a stand-in game.
Standalone: `python tests/test_coffin.py [part of a name]`. No game and no port.

`--bytes ROOT` is what the last test starts: one death and its box with the settings of run_everything.bat WITHOUT this
file's six switches (the start file sets them since 25 December), in the copy of the server at ROOT, and a check number
for every part of it. With a copy of the server from before this file beside it (emulator_out/swarm12/base) the test
compares the two: switches off, the bytes are the same. `--bytes ROOT on`: the same death with the start file as it is."""
import hashlib
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BYTES = sys.argv[1:2] == ["--bytes"]
sys.path.insert(0, sys.argv[2] if BYTES and len(sys.argv) > 2 else HERE)

from tests.test_lost_gear import ON, boxed, cash, clean, click, die, go_to, names, tap, wake      # noqa: E402
from tests.test_move_player import up                                     # noqa: E402
from tests.test_rejoin import Clock, view_call                            # noqa: E402
from tests.test_trade_play import Started                                 # noqa: E402
from tests.test_world_start import KEPT, One                              # noqa: E402
from ds.world import loot as LT, lost_gear as L, producer, prompts, shop_window as W, sound    # noqa: E402

if not BYTES:
    from ds.world import coffin as C                                      # noqa: E402

    ALL = {C.MODEL: "1", C.PROMPT: "1", C.WINDOW: "1", C.SOUNDS: "1", C.MARKS: "1", C.ABANDON: "1"}
    MINE = {**ON, "ALTA_LOOT_WINDOW": "all", "ALTA_SOUNDS": "1", "ALTA_LOOT_SOUNDS": "1", **ALL}
BASE = os.path.normpath(os.path.join(HERE, "..", "..", "base"))            # the server before this file, when it is there
OWN = "ALTA_COFFIN_"                                     # how this file's switches begin, and no other's (checked below)


class Heard:
    """Every sound that is asked for, every line for the HUD, and the mesh of every thing drawn in the sack's form."""

    def __enter__(self):
        from ds.world import hud_status, red_message
        self.real, self.sounds, self.said, self.meshes = (sound.play, red_message.say, hud_status.hint, LT.placed), [], [], []
        LT.placed = lambda mesh: (self.meshes.append(mesh), self.real[3](mesh))[1]

        def play(world, name, place=None, after=0.0):
            self.sounds.append((name, place))
            return self.real[0](world, name, place, after)
        sound.play = play
        red_message.say = lambda text, *a, **k: (self.said.append(text), self.real[1](text, *a, **k))[1]
        hud_status.hint = lambda text: (self.said.append(text), self.real[2](text))[1]
        return self

    def __exit__(self, *_):
        from ds.world import hud_status, red_message
        sound.play, red_message.say, hud_status.hint, LT.placed = self.real


def shown() -> bool:
    """The list window of THIS game is open (the one of the test before may still say so)."""
    return W._now is not None and W._now.here() and bool(W._now.open)


def coffins(s):
    return {n: b for n, b in s.loot.boxes.items() if isinstance(b, C.CoffinBox)}


def unsaid():
    """The stand-in game is a new one each time: what the game before was told of this file's is forgotten."""
    producer.ANNOUNCED.pop(C.MESH_NUMBER, None)


def texts() -> int:
    """The bits of the death box's texts that are announced now (ALTA_COFFIN_PROMPT): in every message."""
    return sum(C.bits(n, t) for n, t in producer.ANNOUNCED.items() if t in ("Content", C.WORD[1], C.TITLE[1]))


def lies(g):
    """They die and stand up again: (the box's entity, its row, what the death cost)."""
    s = g.server
    before = cash(s)
    die(g)
    g.play(seconds=2.0)
    wake(g)
    (number,), row = [n for n, r in s.lost_gear.things.items() if r is s.lost_gear.rows[-1]], s.lost_gear.rows[-1]
    return number, row, before - cash(s)


# --- the play-through: death, the coffin, F, the game's window, back ----------------------------------------------------------
def test_death_coffin_key_window_and_back():
    unsaid()
    with Heard() as heard, Started(**MINE) as g:
        s = g.server
        assert type(s.lost_gear) is C.Coffins
        before, room = cash(s), s.world.room_bits
        die(g)
        body = tuple(s.world.player.position)
        g.play(seconds=2.0)
        assert not s.lost_gear.things and C.MESH_NUMBER not in producer.ANNOUNCED, "nothing before they are up"
        wake(g)
        (number,), (row,) = s.lost_gear.things, s.lost_gear.rows
        cost = before - cash(s)
        thing = s.world.things[number]
        assert cost in L.COSTS and boxed(s) == cost
        assert math.dist(thing.place, body) < 1, "where the body lay"
        # the game's coffin: its mesh by an announced number, in the form of the sack
        assert producer.ANNOUNCED[C.MESH_NUMBER] == producer.ds_asset_id(C.MESH)
        assert C.MESH.endswith("DeathBag/SM_Gameplay_Coffin_A.SM_Gameplay_Coffin_A")
        said = producer.BitWriter()
        producer.write_announced(said, {C.MESH_NUMBER: producer.ANNOUNCED[C.MESH_NUMBER]})
        assert said.num_bits == C.bits(C.MESH_NUMBER, producer.ANNOUNCED[C.MESH_NUMBER]) == 85
        assert sorted(t for t in producer.ANNOUNCED.values() if isinstance(t, str) and t.startswith("DR_DeathBox.")) == [
            C.WORD[1], C.TITLE[1]], "the texts of the button are told when the box is drawn, not when it is first aimed at"
        assert texts() == 629, texts()                         # MEASURED: "Content" 95, the word 247, the name 287
        assert room - s.world.room_bits == 85 + 629, (room, s.world.room_bits, "every bit that is told is off the room")
        assert thing.key == LT.BAG_CARRIER and thing.bits == s.world.used_bits() == type(s.world).THING_BITS
        assert heard.meshes == [LT.BAG_MESH, C.MESH_NUMBER], "lost_gear.py's sack is made, and the coffin is sent in its place"
        assert thing.entity.rotation is None, "they looked along yaw 0"
        assert thing.entity.prompt.kind == C.KIND and prompts.KINDS[C.KIND].word == ("GameUI", "DR_DeathBox.InteractPrompt")
        assert prompts.KINDS[C.KIND].hold == 4.0 and thing.join is True
        box = coffins(s)[number]
        assert box.holds == {L.CASH: cost} and box.row is row and box.stays and box.of_death and not getattr(box, "of_town", False)
        x, y, z = thing.place                                  # they woke where they died; 30 m off F is for nothing
        assert s.world.move_player((x - 3000, y, z))
        g.game.call(*view_call(*up((x - 3000, y, z))))
        g.play(seconds=0.5)
        tap(g)
        assert not shown() and "looted" not in row and not heard.sounds
        go_to(g, number)
        tap(g)
        g.play(seconds=1.0)
        assert W._now is not None and W._now.open, g.faults.lines
        assert names() == [f"${cost:.2f}", "Loot & Close"], names()
        assert W._now.page.title() == "Lost Gear"
        assert cash(s) == before - cost and row["looted"] is True, "opening it takes nothing"
        assert heard.sounds[0] == (C.OPENED, tuple(thing.place)) and heard.sounds[1][0] == "AAE_UI_Panel_Pack_Open", heard.sounds
        click(g, names()[0])
        assert cash(s) == before and not s.lost_gear.rows, "back, in the same step as it left the row"
        g.play(seconds=1.0)
        assert number not in s.world.things and not coffins(s) and not W._now.open
        tap(g)
        assert cash(s) == before, "a second time there is nothing"
        clean(g)
        assert not [x for x in g.faults.lines if "COFFIN" in x or "LOOT" in x], g.faults.lines
    print("death, coffin, F, the game's window, back: OK")


def test_the_first_f_gives_all_and_what_has_no_room_stays():
    """ALTA_LOOT_WINDOW=1, the game's rule: the owner's first F gives everything; the window is for what found no room."""
    with Heard() as heard, Started(**{**MINE, "ALTA_LOOT_WINDOW": "1"}) as g:
        s = g.server
        before = cash(s)
        number, row, cost = lies(g)
        row["holds"].append(["stone", 3.0, {}])              # as a thing lost in lawless land
        give, had = s.giver.give, g.bag().get("stone", 0)
        s.giver.give = lambda key, count: (_ for _ in ()).throw(ValueError(f"the backpack has no room for {count:g} {key}"))
        g.play(seconds=1.2)
        assert coffins(s)[number].holds == {L.CASH: cost, "stone": 3.0}, "the box shows what the row has"
        go_to(g, number)
        tap(g)
        g.play(seconds=1.0)
        assert cash(s) == before and row["holds"] == [["stone", 3.0, {}]], "the cash came, the stone has no room"
        assert not shown() and number in s.world.things and coffins(s)[number].holds == {"stone": 3.0}
        assert "Your backpack could not take all of it" in heard.said, heard.said      # chat.HINTS has that line already
        tap(g)                                                 # the second time: the window, with what is left
        g.play(seconds=1.0)
        assert W._now.open and names()[0].endswith("Stone") and names()[-1] == "Loot & Close", names()
        tap(g)                                                 # F in the window: Loot & Close, and still no room
        g.play(seconds=1.5)
        assert row["holds"] == [["stone", 3.0, {}]] and g.bag().get("stone", 0) == had and number in s.world.things
        assert "Your backpack is full" in heard.said, heard.said
        s.giver.give = give
        tap(g)
        g.play(seconds=1.0)
        tap(g)
        g.play(seconds=2.5)
        assert g.bag().get("stone") == had + 3 and not s.lost_gear.rows and number not in s.world.things and not coffins(s)
        assert cash(s) == before
        clean(g)
    print("the first F gives all, no room, the window, room: OK")


def test_down_nothing_and_two_stacks_of_one_kind():
    with Started(**MINE) as g:
        s = g.server
        before, had = cash(s), g.bag().get("stone", 0)
        number, row, cost = lies(g)
        row["holds"] += [["stone", 2.0, {}], ["stone", 5.0, {"worn": 0.5}]]
        g.play(seconds=1.2)
        go_to(g, number)
        g.say("/kill")                                         # down beside it: F is not for the box
        tap(g)
        assert cash(s) == before - cost and "looted" not in row and not shown()
        wake(g)                                                # up again without having died: no second box
        assert s.lost_gear.rows == [row] and list(s.lost_gear.things) == [number]
        go_to(g, number)
        tap(g)
        g.play(seconds=1.0)
        assert W._now.open and names() == [f"${cost:.2f}", "2 Stone", "Loot & Close"], (names(), g.faults.lines)
        tap(g)                                                 # F in the window: Loot & Close
        g.play(seconds=3.0)
        assert row["holds"] == [["stone", 5.0, {"worn": 0.5}]] and g.bag().get("stone", 0) == had + 2 and cash(s) == before
        assert number in s.world.things, "it has more: the second stack of the same thing"
        assert coffins(s)[number].holds == {"stone": 5.0} and coffins(s)[number].extras == {"stone": {"worn": 0.5}}
        tap(g)
        g.play(seconds=1.0)
        assert W._now.open and names() == ["5 Stone", "Loot & Close"], names()
        click(g, names()[0])
        g.play(seconds=1.0)
        assert g.bag().get("stone", 0) == had + 7 and not s.lost_gear.rows and number not in s.world.things and not coffins(s)
        assert cash(s) == before, "no coin twice, none lost"
        clean(g)
    print("down, two stacks of one kind: OK")


def test_without_the_loot_window_and_with_four_seconds_of_holding():
    unsaid()
    with Started(**{**MINE, "ALTA_LOOT_WINDOW": "0", "ALTA_LOOT_SOUNDS": "0"}) as g:     # loot.py alone: F gives all
        s = g.server
        before = cash(s)
        number, row, cost = lies(g)
        assert s.loot.window is None and number in coffins(s)
        go_to(g, number)
        tap(g)
        g.play(seconds=2.0)
        assert cash(s) == before and not s.lost_gear.rows and number not in s.world.things and not coffins(s) and not shown()
        clean(g)
    for more, seconds in (({}, 4.0), ({C.PROMPT: "0"}, 0.0)):  # READ: Duration 4 s. prompts.py counts them (tests/test_prompts.py)
        with Started(**{**MINE, "ALTA_F_HOLD": "1", **more}) as g:
            number, row, cost = lies(g)
            assert prompts.aim(g.server).seconds(number) == seconds, (more, prompts.aim(g.server).seconds(number))
            clean(g)
    print("without the loot window all at once; with ALTA_F_HOLD four seconds: OK")


def test_holds_write_through():
    """The dictionary loot.py sees, without a server: every way of taking is the row's own."""
    class Of:
        count = 0

        def taken(self):
            self.count += 1
    row = {"holds": [["stone", 4.0, {}], [L.CASH, 5.0, {}], ["stone", 2.0, {"worn": 0.5}]]}
    box = C.CoffinBox(Of(), row)
    assert box.holds == {"stone": 4.0, L.CASH: 5.0} and box.extras == {}
    box.holds["stone"] = 3.0                                   # a part of the stack found room
    assert row["holds"][0] == ["stone", 3.0, {}] and box.coffins.count == 1
    box.holds["stone"] = 0.0
    assert [h[0] for h in row["holds"]] == [L.CASH, "stone"], "gone from the row at once, the other stack is untouched"
    del box.holds["stone"]
    assert row["holds"] == [[L.CASH, 5.0, {}], ["stone", 2.0, {"worn": 0.5}]] and "stone" not in box.holds
    assert box.holds.pop(L.CASH) == 5.0 and row["holds"] == [["stone", 2.0, {"worn": 0.5}]] and not box.holds
    box.holds.fill()
    assert box.holds == {"stone": 2.0} and box.extras == {"stone": {"worn": 0.5}}
    box.holds["stone"] = 0.0                                   # emptied, and something is put back before the key is deleted
    box.holds["stone"] = 1.0
    assert row["holds"] == [["stone", 1.0, {"worn": 0.5}]], "never a stack that is in the box and not in the row"
    box.holds["potato"] = 2.0                                  # what another module puts in is kept like the rest
    box.extras["potato"] = {"worn": 0.1}
    assert box.holds.setdefault("potato", 9.0) == 2.0 and box.holds.setdefault("rope", 1.0) == 1.0
    box.holds.update({"rope": 3.0})
    box.holds.fill()
    assert row["holds"] == [["stone", 1.0, {"worn": 0.5}], ["potato", 2.0, {"worn": 0.1}], ["rope", 3.0, {}]], row
    assert box.holds.popitem() == ("rope", 3.0)
    box.holds.clear()
    assert not row["holds"] and not box.holds
    print("the holds of a box are its row: OK")


# --- the marks, giving up, the command ------------------------------------------------------------------------------------
def test_every_box_is_marked_and_one_given_up_is_not():
    from ds.world import waymarks
    from tests.test_waymarks import on
    with on(**ALL, ALTA_WILDLIFE="0") as g:
        s = g.server
        assert "Nothing of yours lies anywhere" in g.say("/lostgear")
        x, y, z = s.world.player.position
        rows = [{"place": [x + 3000.0 * n, y, z], "left": 7300.0 * n, "holds": [[L.CASH, 5.0, {}]]} for n in (1, 2, 3, 4)]
        s.lost_gear.rows.extend(rows)
        g.play(seconds=6.0)
        marks = waymarks._now.hand.marks
        assert {n: tuple(m[1][3]) for n, m in marks.items()} == {
            "gear": tuple(rows[3]["place"]), "gear2": tuple(rows[2]["place"]), "gear3": tuple(rows[1]["place"])}, marks
        assert all(marks[n][0] in waymarks._now.named for n in marks), "all three are on the compass"
        told = g.say("/lostgear")
        assert told.startswith("4 box(es) of lost gear. 30 m to the east: $5.00, 2 more hours;"), told
        asked = g.say("/lostgear abandon")
        assert asked.startswith("Give up the box 30 m to the east") and len(s.lost_gear.rows) == 4, asked
        assert g.say("/lostgear abandon yes").startswith("You gave it up. It lies there"), "the nearest one"
        assert rows[0]["abandoned"] is True and len(s.lost_gear.rows) == 4, "READ: it is not destroyed"
        assert ", given up" in g.say("/lostgear")
        rows[3]["abandoned"] = True
        g.play(seconds=6.0)
        marks = waymarks._now.hand.marks
        assert {n: tuple(m[1][3]) for n, m in marks.items()} == {"gear": tuple(rows[2]["place"]), "gear2": tuple(rows[1]["place"])}
        assert "Say /lostgear" in g.say("/lostgear take")
        assert [n for n, r in s.lost_gear.things.items() if r is rows[0]], "the one that was given up still lies there"
        s.lost_gear.rows.clear()
        g.play(seconds=3.0)
        assert not waymarks._now.hand.marks and not s.lost_gear.things and not coffins(s)
        bad = [x for x in g.faults.lines if "WAYMARKS" in x or "COFFIN" in x or "LOST" in x or "failed" in x]
        assert not bad and not s.world_errors, bad
    with on(**{**ALL, C.ABANDON: "0", C.MARKS: "0"}, ALTA_WILDLIFE="0") as g:
        s = g.server
        x, y, z = s.world.player.position
        s.lost_gear.rows.extend({"place": [x + 3000.0 * n, y, z], "left": 600.0, "holds": [[L.CASH, 5.0, {}]]} for n in (1, 2))
        g.play(seconds=6.0)
        assert set(waymarks._now.hand.marks) == {"gear"}, "without the switch only the newest, as before"
        assert g.say("/lostgear abandon yes") == "You gave it up." and len(s.lost_gear.rows) == 1, "and it goes at once"
    with Started(**{**ON, "ALTA_LOST_GEAR": "0"}) as g:
        assert "ALTA_LOST_GEAR=1" in g.say("/lostgear")
    print("three marks, one given up, the command: OK")


def test_given_up_it_still_opens_until_its_time_is_over():
    """READ Proxy5: Abandon does not destroy it. With the game's rule for F: no longer all at once, it is nobody's."""
    with Heard() as heard, Started(**{**MINE, "ALTA_LOOT_WINDOW": "1"}) as g:
        s = g.server
        before = cash(s)
        number, row, cost = lies(g)
        assert g.say("/lostgear abandon yes").startswith("You gave it up. It lies there")
        assert row["abandoned"] is True and number in s.world.things and number in coffins(s)
        go_to(g, number)
        tap(g)
        g.play(seconds=1.0)
        assert W._now.open and names() == [f"${cost:.2f}", "Loot & Close"] and cash(s) == before - cost, names()
        tap(g)
        g.play(seconds=2.0)
        assert cash(s) == before and not s.lost_gear.rows and number not in s.world.things
        number, row, cost = lies(g)
        row["left"] = 1.5                                      # its day is nearly over
        g.play(seconds=3.0)
        assert not s.lost_gear.rows and number not in s.world.things and not coffins(s), "gone with what was in it"
        assert cash(s) == before - cost and C.BACK not in heard.said
        number, row, more = lies(g)                            # and one that is the owner's: the first F gives it all
        go_to(g, number)
        tap(g)
        g.play(seconds=1.0)
        assert cash(s) == before - cost and not shown() and not s.lost_gear.rows and number not in s.world.things
        assert heard.said[-1] == C.BACK, heard.said
        clean(g)
    print("given up, opened, the time over, and all at once: OK")


def test_the_hud_line_is_the_first_f_of_the_window_alone():
    """Checker 7, A: "You have your lost gear back" came with ANY of the six switches. With ALTA_LOST_GEAR=take (F gives
    all at once, lost_gear.py's own way) each switch alone, and all but the window, say what lost_gear.py itself says."""
    def heard_with(**more):
        with Heard() as heard, Started(**{**ON, "ALTA_LOST_GEAR": "take", **more}) as g:
            s = g.server
            before = cash(s)
            number, row, cost = lies(g)
            go_to(g, number)
            tap(g)
            g.play(seconds=1.0)
            assert cash(s) == before and not s.lost_gear.rows, more
            return type(s.lost_gear), heard.said
    kind, plain = heard_with()
    assert kind is L.LostGear and C.BACK not in plain and plain, plain
    for name in ALL:
        unsaid()
        kind, said = heard_with(**{name: "1"})
        assert kind is C.Coffins and said == plain, (name, said, plain)
    unsaid()
    kind, said = heard_with(**{**ALL, C.WINDOW: "0"}, ALTA_LOOT_WINDOW="1", ALTA_SOUNDS="1", ALTA_LOOT_SOUNDS="1")
    assert kind is C.Coffins and said == plain, (said, plain)
    unsaid()
    with Heard() as heard, Started(**{**ON, C.WINDOW: "1", "ALTA_LOOT_WINDOW": "1"}) as g:      # the one that gives all at once
        s = g.server
        before = cash(s)
        number, row, cost = lies(g)
        go_to(g, number)
        tap(g)
        g.play(seconds=1.0)
        assert cash(s) == before and not s.lost_gear.rows and heard.said.count(C.BACK) == 1, heard.said
        clean(g)
    print("the HUD line comes with the first F of ALTA_COFFIN_WINDOW and with nothing else: OK")


def test_the_command_while_they_lie_dead():
    """Checker 7, F: the death has taken the cash already, the box is not drawn before they are up."""
    with Started(**{**ON}) as g:                               # no switch of this file: the command is lost_gear.py's
        s = g.server
        before = cash(s)
        assert "no death has cost you anything" in g.say("/lostgear")
        die(g)
        cost = before - cash(s)
        assert cost in L.COSTS and s.lost_gear.fresh is s.lost_gear.rows[0] and not s.lost_gear.things
        told = g.say("/lostgear")
        assert told == f"This death cost you ${cost:.2f}: it will lie where you died once you are up again.", told
        for words in ("/lostgear abandon", "/lostgear abandon yes"):
            assert "does not lie there yet: stand up first" in g.say(words), g.say(words)
        assert len(s.lost_gear.rows) == 1 and boxed(s) == cost, "nothing was given up"
        wake(g)
        g.play(seconds=1.0)
        assert g.say("/lostgear").startswith("1 box(es) of lost gear. 0 m to the "), g.say("/lostgear")
        die(g)                                                 # a second death, the first box lies there
        told = g.say("/lostgear")
        assert told.startswith("1 box(es) of lost gear. ") and told.endswith("once you are up again.") and "This death cost you $" in told, told
        assert g.say("/lostgear abandon").startswith("Give up the box 0 m to the "), "the one that lies there can be given up"
        wake(g)
        clean(g)
    print("/lostgear while dead says what the death took: OK")


# --- saved: stopped, started, left, joined again ------------------------------------------------------------------------------
def _kept(name, **env):
    """Opened but not emptied; the server stops; a new one; they leave and come twice: one coffin, one box, the same row."""
    settings = {**MINE, **env}
    with Clock() as clock:
        v = One(name, clock, **settings)
        v.join()
        all_of_it = cash(v.s)
        v.s._command("/kill")
        v.s.health.downed.die(v.s.health.downed.clock(), "the test")
        v.s.lost_gear.rows[-1]["holds"].append(["stone", 3.0, {"worn": 0.25}])
        v.s.lost_gear.rows[-1]["yaw"] = 37.5
        v.s.lost_gear.rows[-1]["looted"] = True
        v.s.lost_gear._changed()
        cost = boxed(v.s)
        assert v.s.keeper.close(), v.s.keeper.error
        saved = v.file["progression"]["parts"]["lost_gear"]["boxes"]
        assert len(saved) == 1 and saved[0]["yaw"] == 37.5 and saved[0]["looted"] is True, saved
    with Clock() as clock:
        v = One(name, clock, **settings)
        v.join(place=False, seconds=4.0)
        (row,) = v.s.lost_gear.rows
        assert row["yaw"] == 37.5 and row["looted"] is True and "abandoned" not in row
        assert row["holds"] == [[L.CASH, cost, {}], ["stone", 3.0, {"worn": 0.25}]]
        for _ in range(2):
            v.leave()
            file = v.file
            assert len(file["progression"]["parts"]["lost_gear"]["boxes"]) == 1
            assert not [r for r in file.get("local_world", {}).get("containers", ())
                        if math.dist(r["place"][:2], row["place"][:2]) < 1], "in the character's file only"
            v.join(place=False, seconds=4.0)
            (row,) = v.s.lost_gear.rows
            (number,) = v.s.lost_gear.things
            assert list(coffins(v.s)) == [number], "one box of loot.py, not one more for each join"
            assert [n for n, t in v.world.things.items() if math.dist(t.place[:2], row["place"][:2]) < 1] == [number]
            assert v.world.things[number].entity.rotation is not None, "turned as they looked"
        box = coffins(v.s)[number]
        del box.holds[L.CASH]                                  # as loot_window.take after purse.take_in
        v.s.panels.purse.add("cash", cost)
        assert v.s.keeper.close()                              # and it stops in that moment
        file = v.file
        assert file["progression"]["parts"]["lost_gear"]["boxes"][0]["holds"] == [["stone", 3.0, {"worn": 0.25}]]
        assert file["players"]["1"]["money"]["cash"] == all_of_it and v.s.world_errors == 0
    with Clock() as clock:
        v = One(name, clock, **{**ON, **env})                  # and without the switches: lost_gear.py reads the same file
        v.join(place=False, seconds=3.0)
        assert type(v.s.lost_gear) is L.LostGear and cash(v.s) == all_of_it
        assert v.s.lost_gear.rows[0]["holds"] == [["stone", 3.0, {"worn": 0.25}]] and not coffins(v.s)
        v.leave()


def test_saved_stopped_and_joined_again():
    _kept("coffin_new")
    print("stop, load, join again: OK")


def test_the_same_in_a_kept_world():
    _kept("coffin_kept", **KEPT)
    print("stop, load, join again, in a kept world: OK")


def _rooms(name, kept, **more):
    """The room of the messages: at the join, with the box drawn, with it drawn after a rejoin, in a join whose box is
    gone before it could be drawn; then what is left with the six off."""
    out = {}
    with Clock() as clock:
        v = One(name, clock, **{**MINE, **dict.fromkeys(ALL, "0"), **kept, **more})
        v.join()
        out["join"] = v.world.room_bits
        v.s._command("/kill")
        v.s.health.downed.die(v.s.health.downed.clock(), "the test")
        v.play(None, 1.0)
        v.s._command("/respawn")
        v.play(v.world.player.position, 4.0)
        assert len(v.s.lost_gear.things) == 1 and not v.s.health.down
        out["box"], out["told"] = v.world.room_bits, C.MESH_NUMBER in producer.ANNOUNCED
        for again in ("rejoin", "third join"):
            v.leave()
            v.join(place=False, seconds=4.0)
            assert len(v.s.lost_gear.things) == 1 and v.s.world_errors == 0
            out[again] = v.world.room_bits
        out["told at the end"], out["texts"] = C.MESH_NUMBER in producer.ANNOUNCED, texts()
        (row,) = v.s.lost_gear.rows
        row["left"] = 0.5                                      # its day is over in the first second of the next join
        v.s.lost_gear._changed()
        v.leave()
        v.join(place=False, seconds=4.0)
        assert not v.s.lost_gear.rows and not v.s.lost_gear.things and v.s.world_errors == 0
        out["no box"], out["told with no box"] = v.world.room_bits, C.MESH_NUMBER in producer.ANNOUNCED
        for name_ in ALL:                                      # as /try or the MCP between two games: all six off
            os.environ[name_] = "0"
        v.leave()
        v.join(place=False, seconds=4.0)
        out["off"] = (type(v.s.lost_gear).__name__, C.MESH_NUMBER in producer.ANNOUNCED, len(coffins(v.s)), len(v.s.lost_gear.things))
        out["room off"] = v.world.room_bits
        v.leave()
    return out


def test_the_room_counts_what_is_announced_at_every_join():
    """Checker 7, D and the bits of ALTA_COFFIN_PROMPT: ds/server.py sets world.room_bits anew at every join, and an
    announced number is in every message for as long as it is in producer.ANNOUNCED. The room must be smaller by exactly
    those bits whenever a box is drawn: in the first join and in every later one."""
    for kept in ({}, KEPT):
        word = "kept" if kept else "new"
        off = _rooms(f"coffin_room_off_{word}", kept)
        assert off["told"] is False and off["texts"] == 0, off
        for more, mesh, said in (({C.MODEL: "1"}, 85, 0), ({C.PROMPT: "1"}, 0, 629), ({C.MODEL: "1", C.PROMPT: "1"}, 85, 629),
                                 (ALL, 85, 629)):
            on = _rooms(f"coffin_room_{word}_{len(more)}_{mesh}", kept, **more)
            assert on["join"] == off["join"], "nothing is told before a box is drawn"
            assert on["told"] is on["told at the end"] is bool(mesh) and on["texts"] == said, (more, on)
            for when in ("box", "rejoin", "third join"):
                assert off[when] - on[when] == mesh + said, (word, more, when, off[when] - on[when], mesh + said)
            # no box is drawn in the fourth join, and the six are off in the fifth: the mesh is not told then, but the two
            # texts of the button are in every message for as long as the server runs (prompts.py), and the room knows it
            left = said and 247 + 287
            assert on["told with no box"] is False and off["no box"] - on["no box"] == left, (word, more, off["no box"] - on["no box"])
            assert on["off"] == off["off"] == ("LostGear", False, 0, 0), ("with the six off again no box of this file is left", on["off"])
            assert off["room off"] - on["room off"] == left, (word, more, off["room off"] - on["room off"], left)
    print("the room of the messages knows the mesh (85 bits) and the texts (629 bits) at every join: OK")


def test_as_lost_gear_itself_saves():
    """lost_gear.py's own test of saving, with every switch of this file on."""
    from tests import test_lost_gear
    test_lost_gear._saves("coffin_as_lost", **{k: v for k, v in MINE.items() if k not in ON})
    test_lost_gear._saves("coffin_as_lost_kept", **{k: v for k, v in MINE.items() if k not in ON}, **KEPT)
    print("lost_gear.py's own saving test with the switches on: OK")


def test_a_row_of_the_file():
    class S:
        class world:
            clock = 0.0
    made = C.Coffins(S)
    good = {"place": [1, 2, 3], "left": 5, "holds": [[L.CASH, 5, {}]], "yaw": 12, "looted": True, "abandoned": "yes", "more": 1}
    made.load({"boxes": [good, {"place": "?"}, {**good, "yaw": "east"}]})
    assert made.rows == [{"place": [1.0, 2.0, 3.0], "left": 5.0, "holds": [[L.CASH, 5.0, {}]], "yaw": 12.0, "looted": True},
                         {"place": [1.0, 2.0, 3.0], "left": 5.0, "holds": [[L.CASH, 5.0, {}]], "looted": True}]
    assert {"place": "?"} in json.loads(json.dumps(made.dump()))["boxes"]
    print("a row of the file: OK")


# --- off ----------------------------------------------------------------------------------------------------------------
def test_each_switch_alone():
    """One switch does its one thing."""
    for name in ALL:
        unsaid()
        with Heard() as heard, Started(**{**MINE, **dict.fromkeys(ALL, "0"), name: "1"}) as g:
            s = g.server
            before = cash(s)
            number, row, cost = lies(g)
            thing = s.world.things[number]
            assert type(s.lost_gear) is C.Coffins
            assert (C.MESH_NUMBER in producer.ANNOUNCED) == (name == C.MODEL), name
            assert heard.meshes[-1] == (C.MESH_NUMBER if name == C.MODEL else LT.BAG_MESH), name
            assert thing.entity.prompt.kind == (C.KIND if name == C.PROMPT else "sack"), name
            assert bool(coffins(s)) == (name == C.WINDOW), name
            go_to(g, number)
            tap(g)
            g.play(seconds=1.0)
            assert W._now.open and cash(s) == before - cost
            assert (names()[0] == f"${cost:.2f}") == (name == C.WINDOW), names()
            assert (names()[-1] == "Leave it for good >") == (name != C.WINDOW), names()
            assert ((C.OPENED, tuple(thing.place)) in heard.sounds) == (name == C.SOUNDS), heard.sounds
            assert s.lost_gear.more_marks(None) == [] and (s.lost_gear.more_marks(row) == []), "one box: no second mark"
            assert s.lost_gear.give_up(row).startswith("You gave it up")
            assert (row in s.lost_gear.rows) == (name == C.ABANDON), name
            clean(g)
    print("each switch alone: OK")


def test_off_it_is_lost_gear_itself():
    unsaid()
    with Heard() as heard, Started(**{**MINE, **dict.fromkeys(ALL, "0")}) as g:
        s = g.server
        number, row, cost = lies(g)
        assert type(s.lost_gear) is L.LostGear and C.maker() is L.LostGear
        assert C.MESH_NUMBER not in producer.ANNOUNCED and not coffins(s) and number not in s.loot.boxes
        assert s.world.things[number].entity.prompt.kind == "sack" and heard.meshes == [LT.BAG_MESH]
        go_to(g, number)
        tap(g)
        g.play(seconds=1.0)
        assert names()[0] == f"Take ${cost:.2f}" and set(row) == {"place", "left", "holds"} and C.OPENED not in dict(heard.sounds)
        clean(g)
    print("off: lost_gear.py's own class, sack, page and row: OK")


def test_a_full_place_still_gets_its_box():
    """FOUND 25 December with every line of the start file on: the numbers of the coffin and its words were taken off the room
    of the messages first, then the box itself had none, and nothing lay where the player died. The room is made tighter step
    by step: wherever lost_gear.py's own sack fits a box is drawn, with less and less to it, and what was taken back is free."""
    looks = set()
    for spare in (4000, 500, 150, 60, 0, -1):
        unsaid()
        with Started(**MINE) as g:
            s, w = g.server, g.server.world
            row = {"place": [float(v) for v in w.player.position], "left": 3600.0, "holds": {"cloth": 2.0}}
            sack = L.LostGear._spawn(s.lost_gear, row)
            need = w.bits_of(sack)
            w.room_bits = room = w.used_bits() + need + spare
            assert w.thing_room == room, "ALTA_WORLD_SHARE is off here: the room for things is that of one message"
            told = set(producer.ANNOUNCED)
            made = s.lost_gear._spawn(row)
            new = set(producer.ANNOUNCED) - told
            if spare < 0:                                # not even the sack fits: nothing may be announced for it
                assert not new and w.room_bits == room, (new, room, w.room_bits)
                continue
            w.add_thing(made)                            # raises when there is no room: then nothing lay there
            looks.add((C.MESH_NUMBER in new, len(new)))
            assert C.MESH_NUMBER in new or not new, (spare, new, "words of the coffin without the coffin")
            assert w.used_bits() <= w.thing_room
    assert (False, 0) in looks and any(mesh for mesh, _ in looks), (looks, "both the coffin and the plain sack were met")
    unsaid()
    print(f"a full place: a box is drawn wherever the sack fits, met {sorted(looks)}: OK")


def _fixed_dice():
    """As tests/test_window_registry.py: the same dice in every run."""
    import random
    count = [0]

    class Dice(random.Random):
        def __init__(self, x=None):
            if x is None:
                count[0] += 1
                x = 7919 * count[0]
            super().__init__(x)
    random.seed(20261225)
    random.Random = random.SystemRandom = Dice


def _a_death() -> None:
    """`--bytes ROOT`: run_everything.bat's settings without this file's own; a death, up again, F at the box, a click
    in its list. `--bytes ROOT on`: with the start file as it is, and one line more: what the box is."""
    _fixed_dice()
    from tests.test_everything import switches
    as_it_is = sys.argv[3:4] == ["on"]
    settings = {**{k: v for k, v in switches().items() if as_it_is or not k.startswith(OWN)}, "ALTA_WILDLIFE": "0"}
    seen = [0]

    def told(g, word):
        sent = g.server.transport.sent
        check = hashlib.sha256()
        for data, _addr in sent[seen[0]:]:
            check.update(len(data).to_bytes(4, "little") + data)
        print(f"BYTES {word}: {len(sent) - seen[0]} datagrams, {sum(len(d) for d, _ in sent[seen[0]:])} bytes, {check.hexdigest()[:24]}")
        seen[0] = len(sent)
    with Started(**settings) as g:
        s = g.server
        g.play(seconds=3)
        told(g, "the join")
        before = cash(s)
        die(g)
        g.play(seconds=2.0)
        told(g, "the death")
        wake(g)
        g.play(seconds=2.0)
        told(g, "up again, the box lies there")
        (number,) = s.lost_gear.things
        if as_it_is:
            from ds.world import coffin
            print(f"LOOK {coffin.MESH_NUMBER in producer.ANNOUNCED} {s.world.things[number].entity.prompt.kind} "
                  f"{type(s.loot.boxes.get(number)).__name__} {s.lost_gear.boxed()}")
        go_to(g, number)
        told(g, "beside it")
        tap(g)
        g.play(seconds=1.0)
        told(g, "F at the box")
        click(g, names()[0])
        g.play(seconds=3.0)
        told(g, "a click on its first row")
        g.say("/waypoint here", 1.0)
        told(g, "the end")
        print(f"BYTES state: {type(s.lost_gear).__name__} {before - cash(s):g} {len(s.lost_gear.rows)} {len(g.faults.lines)} "
              f"{bool(s.world_errors)} {bool(s.errors)}")


def test_off_the_bytes_are_those_of_before():
    """Every switch of run_everything.bat, none of this file: each datagram is what the server of before sends.
    Without that server beside this one (after the merge) only the first half is tested: twice the same."""
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}, "PYTHONHASHSEED": "0", "PYTHONIOENCODING": "utf-8",
           "PYTHONDONTWRITEBYTECODE": "1", "ALTA_WORLD_PACKETS": os.environ.get("ALTA_WORLD_PACKETS", "24")}
    before = os.path.isfile(os.path.join(BASE, "ds", "world", "lost_gear.py")) and not os.path.exists(os.path.join(BASE, "ds", "world", "coffin.py"))
    roots = [HERE, BASE if before else HERE]
    runs = [subprocess.Popen([sys.executable, os.path.abspath(__file__), "--bytes", root], cwd=root, env={**env, "PYTHONPATH": root},
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for root in roots]
    said = []
    for run in runs:
        try:
            said.append(run.communicate(timeout=95 if not said else 10)[0].decode("utf-8", "replace"))
        except subprocess.TimeoutExpired:
            run.kill()
            said.append("TOO SLOW " + run.communicate()[0].decode("utf-8", "replace"))
    lines = [[line.strip() for line in text.splitlines() if line.startswith("BYTES ")] for text in said]
    assert all(run.returncode == 0 for run in runs) and len(lines[0]) == 8, (said[0][-800:], said[1][-800:])
    assert lines[0][-1] == "BYTES state: LostGear 0 0 0 False False", lines[0][-1]
    assert sum(int(line.split(": ")[1].split()[0]) for line in lines[0][:-1]) > 300, lines[0]
    assert lines[0] == lines[1], [(a, b) for a, b in zip(*lines) if a != b]
    print("off, the bytes of a death and its box: the same as " + ("the server before this file" if before else "a second run (no base beside it)") + ": OK")
    return lines[0]


if __name__ == "__main__":
    if BYTES:
        _a_death()
        sys.exit(0)
    wanted, failed = sys.argv[1:], 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not wanted or any(w in name for w in wanted)):
            try:
                out = test()
                for line in out or ():
                    print("     ", line)
            except Exception as ex:                          # noqa: BLE001 - show every one that fails
                import traceback
                failed += 1
                print("FAIL", name, "-", type(ex).__name__, str(ex)[:1500], traceback.format_exc().splitlines()[-3])
    sys.exit(1 if failed else 0)
