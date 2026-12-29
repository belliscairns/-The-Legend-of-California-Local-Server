"""Character, crafting and inventory side by side (ALTA_WINDOWS_TOGETHER) and what is in the character window (ALTA_PAPER_DOLL),
with the switches of run_everything.bat and the player's own key messages.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_windows_together.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import paper_doll as D, windows  # noqa: E402
from ds.world.item_moves import Refused  # noqa: E402
from ds.world.panels import CLOSE_ALL, ESCAPE, HUD, HUD_BAR, HUD_VISIBLE, TAB, HudPanels  # noqa: E402
from ds.world.windows import WINDOWS  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

THREE = ["character", "inventory", "crafting"]


def press(p, *buttons):
    p.feed_input(buttons)
    p.feed_input([])
    return p.shown


def test_which_key_opens_what():
    os.environ.update(ALTA_WINDOWS="1", ALTA_WINDOWS_TOGETHER="1")
    try:
        p, key = HudPanels(), {n: w.key for n, w in WINDOWS.items()}
        assert press(p, TAB) == THREE and p.open == "crafting"
        for closing in (TAB, ESCAPE, CLOSE_ALL):
            assert press(p, closing) == [] and press(p, TAB) == THREE
        assert press(p, key["inventory"]) == ["character", "crafting"], "its own key takes it out"
        assert press(p, key["inventory"]) == ["character", "crafting", "inventory"]
        for other in ("map", "social", "challenges_personal"):
            assert press(p, key[other]) == [other], "stands alone"
            assert press(p, key["character"]) == ["character"] and press(p, key["crafting"]) == ["character", "crafting"]
        p._show("mail")
        assert p.shown == ["mail"] and press(p, ESCAPE) == []
        press(p, TAB)
        numbers = {HUD: 4, 703: 9, 712: 10, 1218: 11}
        p._instances, p._frame, p._bar = (3, numbers), (3, 9, 2), (3, 4, HUD_BAR)
        assert p.feed_click(3, 10, 3, "Close") and p.shown == ["inventory", "crafting"], "the X of the character"
        assert p.feed_exit(3, 11, 5) and p.shown == ["inventory"], "the X of the crafting window"
        assert p.feed_click(3, 4, HUD_BAR, "Craft") and p.shown == ["inventory", "crafting"], "the name on the bar"
        assert p.feed_click(3, 9, 2, "OnClosed") and p.shown == ["crafting"], "the X of the inventory"
        assert p.feed_click(3, 4, HUD_BAR, "CloseAll") and p.shown == []
        os.environ["ALTA_WINDOWS_TOGETHER"] = "0"
        assert press(p, TAB) == ["inventory"] and press(p, key["crafting"]) == ["crafting"], "off: one at a time"
    finally:
        for name in ("ALTA_WINDOWS", "ALTA_WINDOWS_TOGETHER"):
            os.environ.pop(name, None)
    print("which key opens and closes what: OK")


def test_in_the_game():
    settings = {**switches(), "ALTA_WILDLIFE": "0", "ALTA_WINDOWS_TOGETHER": "1", "ALTA_PAPER_DOLL": "1", "ALTA_CLOTHING_ICONS": "1",
                "ALTA_WORN_LOOK": "1", "ALTA_MENUS": "character",
                "ALTA_MENUS_NAME": "Test Rider"}
    with Started(**settings) as g:
        s = g.server
        g.play(seconds=8)
        doll, worn, bag = s.paper_doll, s.equipment, s.world.bag
        assert doll is not None and len(doll.named()) == 17, g.faults.lines
        assert {"shirt", "pants"} <= set(worn.worn), worn.worn
        shirt = worn.worn["shirt"][0]
        assert doll.item_in("slot_shirt") == shirt in s.world.producer.entities, "what is worn stays in the game"
        assert doll.item_in("slot_primary1") == 41 and doll.item_in("slot_hat") is None
        g.play(TAB)
        g.play()
        assert s.panels.shown == THREE
        entity, numbers = s.panels._instances
        assert {712, 1218, 703, HUD, D.OWNER, windows.CRAFTER} <= set(numbers)
        from ds.world.script_state import state_for
        from ds.world import sim
        now = lambda n: s.panels.live_state(n, state_for(sim.ADIC_RECORDS[n], 2), entity, numbers, bag.backpack_id)
        assert [a.netid for a in now(HUD)["var_values"][HUD_VISIBLE].items] == [WINDOWS[n].asset for n in THREE]
        assert now(712)["branch_value"] == 1 << 12 and now(703)["branch_value"] == 1
        assert [e.entity_id for e in now(D.OWNER)["var_values"][D.O_SLOTS].items] == list(range(D.FIRST, D.FIRST + 17))
        # by the mouse: off with the shirt, on with it again, and what cannot be done
        at = {place: D.FIRST + n for n, place in enumerate(D.PLACES)}
        drag = lambda src, slot, dst, to: D.answer(s.item_moves, "Move", {"SourceContainer": src, "SourceSlot": slot,
                                                   "DestinationContainer": dst, "DestinationSlot": to}, 0)
        free = next(n for n in range(30) if n not in bag.slots)
        assert drag(at["slot_shirt"], 0, bag.backpack_id, free) and bag.slots[free][0] == shirt and "shirt" not in worn.worn
        for wrong in (at["slot_hat"], at["slot_light"], at["slot_primary1"]):
            try:
                drag(bag.backpack_id, free, wrong, 0)
                raise AssertionError(f"a shirt went into {doll.place(wrong)}")
            except Refused:
                pass
        assert drag(bag.backpack_id, free, at["slot_shirt"], 0) and worn.worn["shirt"][0] == shirt and free not in bag.slots
        assert D.answer(s.item_moves, "PrimaryAction", {"Slot": 0}, at["slot_shirt"]) and "shirt" not in worn.worn
        assert D.answer(s.item_moves, "PrimaryAction", {"Slot": 0}, bag.backpack_id) is None, "the backpack's own"
        g.play(seconds=3)
        # a pickaxe out of the backpack onto its place, by the mouse: it shows at once
        slot = next(n for n, (_, key, _) in bag.slots.items() if key.startswith("pickaxe"))
        pick = bag.slots[slot][0]
        full = lambda place: bool(doll.instances(place)[0]["state"]["branch_value"] & D.FULL_BITS)
        assert not full("slot_tool_mining")
        assert drag(bag.backpack_id, slot, at["slot_tool_mining"], 0) and doll.item_in("slot_tool_mining") == pick
        assert full("slot_tool_mining") and slot not in bag.slots
        # a thing of a saved game: it has a number of the server's only, and is made for the game
        worn.worn["hat"] = (9001, "hat_t2")
        worn._told()
        assert doll.instances("slot_hat")[0]["state"]["branch_value"] & D.EMPTY_BITS, "not named before it is there"
        g.play(seconds=1)
        assert 9001 in s.world.producer.entities and doll.instances("slot_hat")[0]["state"]["branch_value"] & D.FULL_BITS
        g.play(ESCAPE)
        assert s.panels.shown == []
        count = lambda e: e.ds_data(s.world.producer.frame_index + 1)
        bits = {p: bag._entity(n, p, 1).ds_data(1).num_bits for p, n in at.items()}
        print(f"the 17 places: {sum(bits.values())} bits of script data, an empty one {bits['slot_light']}, a full one {bits['slot_primary1']}; "
              f"all the world now: {s.world.used_bits(wild=False)} used, room {s.world.room_bits}")
        assert not s.world_errors and not s.errors and not g.faults.lines, g.faults.lines
    print("all three open in the running server, and the places round the body: OK")


def test_numbers_of_their_own():
    """The places had 9100 to 9116, out of the letters' range (found by the check). No harm was seen: a letter steps over a
    number that is in the game. But each file is to have numbers of its own."""
    from ds.world import gameplay, give, mail_window
    own = set(range(D.FIRST, D.FIRST + len(D.PLACES)))
    assert not own & (set(mail_window.LETTER_IDS) | set(gameplay.WORN_IDS) | set(give.GIVEN_IDS))
    assert own <= set(range(9000, 9500)), "a kept world steps over them (kept.py)"
    assert D.PaperDoll.place(None, None) is None, "a move that names no target"
    print("the places have numbers of their own: OK")


def test_again_after_a_leave_and_a_death():
    """A hat that is worn, a death, a letter, a leave, a second join of the kept world, and a new run of the server out of the file."""
    from ds.world import mail_window
    from tests.test_world_review import ALL, Clock, One, given, new_process, say
    with Clock() as clock:
        new_process()
        settings = {**ALL, **switches(), "ALTA_WILDLIFE": "0", "ALTA_MENUS_NAME": "Test Rider"}
        for name in ("ALTA_SAVE", "ALTA_SPAWNS"):
            settings.pop(name, None)
        v = One("doll", clock, **settings).join(seconds=8.0)
        v.play(None, 1.0)
        at = next((n for n, row in v.world.bag.slots.items() if row[1] == "hat_t2"), None)
        if at is None:
            given(v, "hat_t2 1")
            at = next(n for n, row in v.world.bag.slots.items() if row[1] == "hat_t2")
        v.s.equipment.equip(at)
        v.play(None, 4.0)

        def right(when):
            doll, s = v.s.paper_doll, v.s
            assert doll is not None and doll.here() and len(doll.named()) == 17, when
            hat = s.equipment.worn["hat"][0]
            made = s.world.producer.entities
            assert hat in made and doll.item_in("slot_hat") == hat, when
            assert doll.instances("slot_hat")[0]["state"]["branch_value"] & D.FULL_BITS, when
            numbers = [e for e, *_ in s.world.bag.slots.values()] + [e for e, _ in s.equipment.worn.values()]
            assert len(numbers) == len(set(numbers)), (when, numbers)
            assert not s.world_errors and not s.errors, (when, s.world_errors, s.errors)
            return [made[n] for n in range(D.FIRST, D.FIRST + 17)]
        places = right("worn")
        say(v, "/mail test")
        say(v, "/mail open")
        v.play(None, 3.0)
        assert v.s.panels.shown == ["mail"], v.s.panels.shown
        letters = [n for n in v.world.producer.entities if n in mail_window.LETTER_IDS]
        assert letters and right("a letter came") == places, (letters, "a letter must not take a place")
        v.play(None, 0.5, ESCAPE)
        v.play(None, 0.5)
        v.play(None, 0.5, TAB)
        assert v.s.panels.shown == THREE, v.s.panels.shown
        say(v, "/kill")
        v.play(None, 2.0)
        say(v, "/respawn")
        v.play(None, 3.0)
        right("after a death")
        rooms, wraps = [], []
        for n in range(3):
            v.leave()
            v.join(seconds=8.0)
            v.play(None, 3.0)
            right(f"join {n + 2}")
            assert v.s.panels.shown == []
            rooms.append(v.world.room_bits)
            wraps.append(len(v.s.equipment.listeners))
        assert max(rooms) - min(rooms) < 3000 and len(set(wraps)) == 1, (rooms, wraps)
        v.leave()
        assert not v.s.keeper.stopped, v.s.keeper.stopped
        new_process()
        v = One("doll", clock, **settings).join(seconds=8.0)
        v.play(None, 3.0)
        right("a new run of the server")
        v.leave()
    print("after a letter, a death, three more joins and a new run of the server the places are right: OK")


def test_off_changes_nothing():
    os.environ.pop("ALTA_PAPER_DOLL", None)
    assert D.body_scripts("279,703") == "279,703" and D.joined(None) is None
    from ds.world import clothing_icons as I
    os.environ.pop(I.SWITCH, None)
    assert I.values("hat_t2", 2) == {}
    os.environ[I.SWITCH] = "1"
    assert list(I.values("hat_t2", 2)) == [9] and I.values("stone", 2) == {} == I.values("hat_t2", 1)
    os.environ.pop(I.SWITCH)
    print("off: nothing is added: OK")


if __name__ == "__main__":
    test_which_key_opens_what()
    test_off_changes_nothing()
    test_numbers_of_their_own()
    test_in_the_game()
    test_again_after_a_leave_and_a_death()
