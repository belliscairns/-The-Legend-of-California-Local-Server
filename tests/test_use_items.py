"""Right click on what the game calls a consumable (ds/world/use_items.py), the full backpack (overflow.py), the candle on E
(candle.py), and the knife's place, in the whole server with a stand-in for the game. Nothing here says that anybody saw it.
Standalone: `python tests/test_use_items.py [test name ...]`. `--bytes [--tree FOLDER]`: a visit with every switch of swarm 13's worker 8 off,
one check number (test_switches_off_same_bytes_as_base runs it here and in the tree every copy began from)."""
import hashlib
import logging
import math
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TREE = sys.argv[sys.argv.index("--tree") + 1] if "--tree" in sys.argv else HERE
sys.path.insert(0, TREE)
BASE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "base", "alta-local-server")


def _a_visit() -> None:
    """Things in and out of the backpack, a chest used, a camp and a box put up, the inventory: with none of the new switches."""
    from tests.test_window_registry import _fixed_dice
    _fixed_dice()
    from tests.test_everything import switches
    from tests.test_trade_play import Started
    with Started(**{**switches(), "ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", "ALTA_SMALL_GAME": "0"}) as g:
        s = g.server
        g.play(seconds=2)
        for text in ("/clearinventory", "/give stone 20", "/give bandage_t2 5", "/give backpack_upgrade_t3 1", "/give storage_box_common_t1 1", "/give stone 600",
                     "/place storage_box_common_t1", "/store stone 5", "/give map_fragment 3", "/give candle 2", "/slots", "/inventory"):
            g.say(text, 0.8)
        for key in ("backpack_upgrade_t3", "bandage_t2", "map_fragment"):
            slot = next((n for n, row in sorted(s.world.bag.slots.items()) if row[1] == key), None)
            if slot is not None:
                s.item_moves._try("test", lambda slot=slot: s.item_moves.use(s.world.bag, slot))
            g.play(seconds=1.0)
        for key in (15, 16, 33, 54):
            g.play(key, seconds=0.14)
            g.play(seconds=0.5)
        check = hashlib.sha256()
        for data, _addr in s.transport.sent:
            check.update(len(data).to_bytes(4, "little") + data)
        print(f"BYTES {len(s.transport.sent)} datagrams, {sum(len(d) for d, _ in s.transport.sent)} bytes, {check.hexdigest()}, {sorted(g.bag().items())}")


if "--bytes" in sys.argv:
    logging.disable(logging.CRITICAL)
    _a_visit()
    sys.exit(0)

from ds.world import bunker, healing, inventory, item_catalog, item_moves, learning, loot, overflow, candle, use_items as U  # noqa: E402
from ds.world import quick_slots as Q, red_message  # noqa: E402
from ds.world.item_moves import Refused  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_quick_slots import at, given, right_click  # noqa: E402
from tests.test_rejoin import Clock  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402
from tests.test_world_start import One  # noqa: E402

NEW = dict(ALTA_USE_ITEMS="1", ALTA_CARRY="feet", ALTA_CARRY_MOVES="1", ALTA_CABINETS="1", ALTA_CANDLE="1", ALTA_KNIFE_PLACE="1")
CALM = dict(ALTA_WILDLIFE="0", ALTA_ZONES="0", ALTA_SMALL_GAME="0", ALTA_SPAWNS="")


def started(**more):
    return Started(**{**switches(), **CALM, **NEW, **more})


class Red:
    """What the red lines said."""

    def __enter__(self):
        self.lines, self._real = [], (red_message.refused, red_message.say)
        red_message.refused = lambda why, *a, **k: (self.lines.append(str(why)), self._real[0](why, *a, **k))[1]
        red_message.say = lambda text, *a, **k: (self.lines.append(str(text)), self._real[1](text, *a, **k))[1]
        return self

    def __exit__(self, *_):
        red_message.refused, red_message.say = self._real


def quiet(g):
    lines = [line for line in g.faults.lines if "none of" not in line]
    assert not lines, lines


def fill(g, leave=0):
    """Every slot but so many is taken by something else."""
    bag = g.server.world.bag
    for slot in range(int(bag.kind["slot_count"])):
        if len(bag.slots) >= int(bag.kind["slot_count"]) - leave:
            break
        if slot not in bag.slots:
            bag.slots[slot] = (99000 + slot, "bandage_t1" if "bandage_t1" in inventory.ITEMS else "bandage_t2", 20.0)


def test_the_table_is_whole():
    """Every item of the list with the game's Consumable interface does something at a right click."""
    from ds.world import spawns
    missing = []
    for key in inventory.ITEMS:
        if "consumable" not in key and key not in ("backpack_upgrade_t2", "backpack_upgrade_t3", "map_fragment", "lore_base", "fishing_recipe_in_a_bottle"):
            continue
        if key in U.ITEMS or healing.kind(key) or learning.teaches(key) or item_moves.right_click(key):
            continue
        if spawns.interface_count(inventory.ITEMS[key]["guid_bytes"]):
            missing.append(key)
    assert [k for k in missing if not k.startswith(("dummy", "test")) and not k.endswith("_base")] == [], missing
    assert all(k in inventory.ITEMS for k in U.ITEMS)
    tables = loot.data()["tables"]
    assert all(row.what in tables for row in U.ITEMS.values() if row.how == "loot"), [r.what for r in U.ITEMS.values() if r.how == "loot" and r.what not in tables]


def test_a_bigger_backpack():
    with started() as g, Red() as red:
        s = g.server
        kind = inventory.ITEMS                           # the item list's own row stays as it is
        given(g, "backpack_upgrade_t2 1", "backpack_upgrade_t3 2")
        assert s.world.bag.kind["slot_count"] == 30
        assert right_click(g, "backpack_upgrade_t3") is False
        g.play(seconds=2.0)
        assert s.world.bag.kind["slot_count"] == 30 and g.bag()["backpack_upgrade_t3"] == 2, "it takes five seconds"
        right_click(g, "backpack_upgrade_t3")
        assert "still busy" in red.lines[-1], red.lines
        g.play(seconds=3.5)
        assert s.world.bag.kind["slot_count"] == 42 and g.bag()["backpack_upgrade_t3"] == 1, g.faults.lines
        right_click(g, "backpack_upgrade_t3")
        assert "already upgraded" in red.lines[-1]
        right_click(g, "backpack_upgrade_t2")
        assert "already upgraded" in red.lines[-1] and g.bag()["backpack_upgrade_t2"] == 1
        g.say("/clearinventory", 1.0)
        for n in range(42):                              # the twelve new slots are used, and the message with them is built for real
            said = g.say("/give backpack_upgrade_t2 1", 0.1)
            if not said.startswith("Given"):
                break
        g.play(seconds=2.0)
        print("   slots that went in:", len(s.world.bag.slots), said, "room left in the message:", s.world.room_bits)
        assert len(s.world.bag.slots) > 30, (len(s.world.bag.slots), said)
        assert kind is inventory.ITEMS
        quiet(g)


def test_the_medium_backpack_is_as_big_as_the_first_one():
    with started() as g, Red() as red:
        given(g, "backpack_upgrade_t2 1")
        right_click(g, "backpack_upgrade_t2")
        assert "already upgraded" in red.lines[-1]


def test_moved_while_it_is_used():
    with started() as g, Red() as red:
        given(g, "consumable_purchaseable_pv_p_chest 1")
        right_click(g, "consumable_purchaseable_pv_p_chest")
        bag = g.server.world.bag
        slot = at(g, "consumable_purchaseable_pv_p_chest")
        row = bag.slots.pop(slot)
        g.play(seconds=5.5)
        assert "moved it" in red.lines[-1] and not g.bag()
        bag.slots[slot] = row
        assert g.server.item_moves._eating is False
        g.server.health.current = 0                      # down before it is over: nothing is used up
        right_click(g, "consumable_purchaseable_pv_p_chest")
        assert "down" in red.lines[-1] and g.bag()


def test_carried_chests():
    with started() as g:
        for key, row in U.ITEMS.items():
            if row.how != "loot":
                continue
            given(g, f"{key} 2")
            right_click(g, key)
            g.play(seconds=row.seconds + 1.5)
            bag = g.bag()
            assert bag.pop(key) == 1 and bag, (key, bag, g.faults.lines[-3:])
        quiet(g)


def test_a_chest_with_a_full_backpack():
    with started(ALTA_CARRY="") as g, Red() as red:
        s = g.server
        given(g, "consumable_purchaseable_pv_p_chest 2")
        fill(g)
        before, boxes = g.bag(), set(s.loot.boxes)
        right_click(g, "consumable_purchaseable_pv_p_chest")
        g.play(seconds=6.5)
        new = [b for n, b in s.loot.boxes.items() if n not in boxes and b.name == overflow.NAME]
        assert len(new) == 1 and new[0].holds, "it lies at the feet, whatever ALTA_CARRY says"
        after = g.bag()
        assert after.pop("consumable_purchaseable_pv_p_chest") == 1
        before.pop("consumable_purchaseable_pv_p_chest")
        assert all(after.get(k, 0) >= n for k, n in before.items())
        assert any("no room" in line for line in red.lines) and overflow.DROPPED in red.lines
        quiet(g)


def test_map_fragments():
    with started(ALTA_BUNKER="1") as g, Red() as red:
        given(g, "map_fragment 7")
        right_click(g, "map_fragment")
        assert "full stack" in red.lines[-1] and g.bag()["map_fragment"] == 7
        given(g, "map_fragment 8")
        right_click(g, "map_fragment")
        g.play(seconds=1.0)
        b = bunker._now
        assert b.credits >= bunker.INTEL or b.stage, g.faults.lines
        assert "map_fragment" not in g.bag()
        g.play(seconds=3.0)
        print("   the bunker's stage:", b.stage, b.middle)
        assert b.stage >= 1
        given(g, "map_fragment 8")
        right_click(g, "map_fragment")
        assert "already on this mission" in red.lines[-1] and g.bag()["map_fragment"] == 8
        quiet(g)
    with started(ALTA_BUNKER="0") as g, Red() as red:
        given(g, "map_fragment 8")
        right_click(g, "map_fragment")
        assert "no hidden base" in red.lines[-1] and g.bag()["map_fragment"] == 8


def test_what_cannot_be_done_is_said():
    with started() as g, Red() as red:
        given(g, "lore_base 1", "consumable_bivouac 1")
        right_click(g, "lore_base")
        assert "nothing written" in red.lines[-1]
        right_click(g, "consumable_bivouac")
        assert "while you climb" in red.lines[-1] and g.bag()["consumable_bivouac"] == 1 == g.bag()["lore_base"]


def test_gathering_with_a_full_backpack():
    """What the world gives: as much as fits goes in, the rest lies at the feet with two red lines; nothing doubled, nothing lost."""
    with started() as g, Red() as red:
        s = g.server
        given(g, "stone 1")
        most = item_moves.most("stone")
        s.world.bag.slots[at(g, "stone")] = (*s.world.bag.slots[at(g, "stone")][:2], float(most - 3))
        fill(g)
        assert isinstance(s.gather.giver, overflow.Feet)
        s.gather.giver.give("stone", 10)
        g.play(seconds=1.0)
        sacks = [b for b in s.loot.boxes.values() if b.name == overflow.NAME]
        assert g.bag()["stone"] == most and [b.holds for b in sacks] == [{"stone": 7.0}], (g.bag().get("stone"), [b.holds for b in sacks])
        assert red.lines == ["the backpack has no room", "Your backpack is full", overflow.DROPPED]
        s.trade.hand_over({"stone": 5, "wood_softwood": 2} if "wood_softwood" in inventory.ITEMS else {"stone": 5})
        assert sacks[0].holds["stone"] == 12.0, "the same sack takes more"
        s.fishing.give("stone", 3)
        assert sacks[0].holds["stone"] == 15.0
        g.say("/clearinventory", 1.0)
        s.gather.giver.give("stone", 10)
        g.play(seconds=1.0)
        assert g.bag()["stone"] == 10 and sacks[0].holds["stone"] == 15.0
        quiet(g)


def test_nothing_is_lost_when_no_sack_can_be_made():
    with started() as g:
        s, over = g.server, overflow.now()
        given(g, "stone 1")
        fill(g)
        real = s.loot.drop
        s.loot.drop = lambda *a, **k: (_ for _ in ()).throw(ValueError("no room for one more thing"))
        over.give("tough_meat" if "tough_meat" in inventory.ITEMS else "stone", 5000)
        waits = sum(n for _, n, _ in over.waits)
        assert waits > 0 and over.dump()
        g.play(seconds=2.5)
        assert sum(n for _, n, _ in over.waits) == waits
        s.loot.drop = real
        g.play(seconds=1.5)
        assert not over.waits and sum(sum(b.holds.values()) for b in s.loot.boxes.values() if b.name == overflow.NAME) == waits


def test_no_extra_bag_is_worn():
    with started(ALTA_CARRY="bag") as g:
        assert overflow.now() is not None and not isinstance(g.server.gather.giver, overflow.Feet)
        given(g, "stone 5")
        assert g.bag()["stone"] == 5                     # none is worn: as before
        quiet(g)


def test_the_candle():
    with started() as g:
        s = g.server
        given(g, "candle 3")
        right_click(g, "candle")
        q = Q.now()
        assert q.key("aux") == "candle" and q.count("aux") == 3, (q.held, g.faults.lines)
        s.commands.look(0.0, 180.0)
        try:
            s.throwing.throw()
        except ValueError as ex:
            assert "surface" in str(ex)
        else:
            raise AssertionError("straight ahead there is no ground within five metres")
        assert q.count("aux") == 3
        many = len(s.world.things)
        s.commands.look(-35.0, 180.0)
        assert s.throwing.throw().startswith("Candle is up") and q.count("aux") == 2 and len(s.world.things) == many + 1, g.faults.lines
        number = next(n for n, k in s.trade.placing.up.items() if k == "candle")
        far = math.dist(s.world.things[number].place[:2], s.world.player.position[:2])
        assert 120 < far <= candle.REACH, far
        g.play(seconds=1.0)
        s.trade.placing.take(number)
        assert q.count("aux") == 3, "it comes back into its slot"
        s.commands.look(-35.0, 180.0)
        real = s.commands.look
        s.commands.look = lambda *_: None                # the stand-in looks straight ahead in every message
        g.play(15, seconds=0.14)                         # the key E itself
        g.play(seconds=1.0)
        s.commands.look = real
        assert q.count("aux") == 2 and "candle" in s.trade.placing.up.values(), (q.held, g.faults.lines)
        quiet(g)


def test_the_knife_has_a_place():
    with started() as g:
        s = g.server
        knife = next(k for k in inventory.ITEMS if Q.slot_of(k) == "knife")
        given(g, f"{knife} 1")
        right_click(g, knife)
        assert Q.now().key("knife") == knife and knife not in g.bag(), (Q.now().held, g.faults.lines)
        assert s.gather.knife() if hasattr(s.gather, "knife") else True
        assert "nothing" not in g.say("/slots off k", 0.5).lower() and g.bag()[knife] == 1
        quiet(g)
    with started(ALTA_KNIFE_PLACE="0") as g:
        assert Q.slot_of(knife) is None and Q.knife() is None


def test_the_birds_nest():
    """The nests are the game's own (data/foliage_places.json, SM_Gameplay_Birdnest_A): F at one gives what its table says, once in a while."""
    from tests.test_move_player import up
    from tests.test_rejoin import view_call
    with started() as g:
        s = g.server
        from ds.world import foliage
        places = foliage.load()
        if places is None:
            print("   (no data/foliage_places.json: not tried)")
            return
        nest = next(t for t in places.around(-276356.0, -89964.0, 200.0, "pick") if t.key == "BirdNest")
        given(g, "stone 1")
        g.game.call(*view_call(*up((nest.x + 60.0, nest.y, nest.z + 5.0))))
        g.play(seconds=1.0)
        before = g.bag()
        for _ in range(2):                               # the second time it is empty
            s.gather.pick()
            g.play(seconds=2.0)
        site = next(v for k, v in s.gather.sites.items() if k[0] == "pick" and v.what == "BirdNest")
        got = {k: n - before.get(k, 0) for k, n in g.bag().items() if n > before.get(k, 0)}
        print("   out of the nest:", got)
        assert got and 800 <= site.back - s.world.clock <= 1200, (got, site.back)


def of(v):
    from types import SimpleNamespace
    return SimpleNamespace(server=v.s, faults=SimpleNamespace(lines=[]), play=lambda *b, seconds=0.4: v.play(None, seconds, *b),
                           say=lambda t, seconds=0.4: (v.s._command(t), v.play(None, seconds))[0],
                           bag=lambda: {k: sum(n for _, kk, n in v.s.world.bag.slots.values() if kk == k) for _, k, _ in v.s.world.bag.slots.values()})


def test_left_rejoined_and_restarted():
    env = {k: v for k, v in {**switches(), **CALM, **NEW, "ALTA_SAVE_WORLD": "1"}.items() if k != "ALTA_SAVE"}
    kept = dict(os.environ)
    try:
        with Clock() as clock:
            v = One("use-items", clock, **env).join()
            g = of(v)
            given(g, "backpack_upgrade_t3 1")
            right_click(g, "backpack_upgrade_t3")
            g.play(seconds=6.0)
            bag = v.world.bag
            assert bag.kind["slot_count"] == 42, bag.kind["slot_count"]
            given(g, "stone 5")
            slot = at(g, "stone")
            bag.slots[40] = bag.slots.pop(slot)          # it lies in one of the new slots
            over = overflow.now()
            over._into_sack = lambda: False
            over.drop({"stone": 3})
            v.play(None, 1.0)
            for again in ("rejoin", "restart"):
                v.leave()
                if again == "restart":
                    v = One("use-items", clock, **env)
                v.join(None)
                v.play(None, 2.0)
                bag = v.world.bag
                assert bag.kind["slot_count"] == 42 and bag.slots[40][1:] == ("stone", 5.0), (again, bag.kind["slot_count"], bag.slots)
                stones = sum(b.holds.get("stone", 0) for b in v.s.loot.boxes.values() if isinstance(b.holds, dict) and b.name == overflow.NAME)
                assert stones == 3 and not overflow.now().waits, (again, stones, overflow.now().waits)
            v.leave()
            v = One("use-items", clock, **{**env, "ALTA_USE_ITEMS": ""}).join(None)     # without the switch: nothing is lost
            v.play(None, 1.5)
            assert v.world.bag.kind["slot_count"] == 30
            v.leave()
            v = One("use-items", clock, **env).join(None)
            v.play(None, 2.0)
            assert v.world.bag.kind["slot_count"] == 42
            assert sum(n for _, k, n in v.world.bag.slots.values() if k == "stone") == 5, v.world.bag.slots
            v.leave()
    finally:
        os.environ.clear()
        os.environ.update(kept)


def test_what_it_costs():
    out = {}
    for name, more in (("without", {k: "" for k in NEW}), ("with", {})):
        with started(**more) as g:
            given(g, "stone 20", "bandage_t2 5")
            g.play(seconds=1.0)
            start = time.perf_counter()
            g.play(seconds=5.0)
            out[name] = (g.server.world.used_bits(), round(1000 * (time.perf_counter() - start) / 300, 2))
    print("   bits of a message, ms of a step:", out)


def owners_files(**more) -> dict:
    """What run_server.bat's own start files set, later ones winning, without his saved game."""
    from tests.test_new_start_file import FILES, LEAVE_OUT, sets
    env = {}
    for name in FILES:
        env.update(sets(name))
    for name in LEAVE_OUT:
        env.pop(name, None)
    return {**env, "ALTA_SAVE": "0", "ALTA_START_KIT": "test", **more}


def test_d_the_large_backpack_without_its_word_says_so():
    """Row D of the play session of 28 December 2026: the start file has every word of ALTA_USE_ITEMS but `backpack`. Three right clicks on the
    Large Backpack did nothing and said nothing. Now the click says why; what has no use at all (a stone) stays quiet."""
    from ds.world import red_texts
    assert "backpack" not in owners_files()["ALTA_USE_ITEMS"].split(","), "the start file has the word now: this test is about the time before"
    for words in (owners_files()["ALTA_USE_ITEMS"], ""):                  # the owner's words; and none at all (no hook of use_items.py)
        with started(ALTA_USE_ITEMS=words, ALTA_RED_MESSAGES="1") as g, Red() as red:
            given(g, "backpack_upgrade_t3 1", "stone 3")
            del red.lines[:]
            assert right_click(g, "backpack_upgrade_t3") is False
            assert red.lines == [U.NOT_YET, U.NOT_YET], (words, red.lines)    # refused with it, and said under the compass
            assert red_texts.words_for(U.NOT_YET) is None and red_texts.sentence(U.NOT_YET) == U.NOT_YET, "it is shown as it stands"
            assert len(U.NOT_YET) <= red_texts.LONGEST
            g.play(seconds=6.0)
            assert g.server.world.bag.kind["slot_count"] == 30 and g.bag()["backpack_upgrade_t3"] == 1, "and nothing is used up"
            del red.lines[:]
            right_click(g, "stone")
            assert len(red.lines) == 1 and "nothing to do on a right click" in red.lines[0], red.lines      # refused, and not said
            assert red_texts.words_for(red.lines[0]) == ""
            quiet(g)
    with started() as g:                                                 # with the word nothing of this is asked
        assert U.not_yet("backpack_upgrade_t3") == "" and U.not_yet("stone") == ""


def test_d_the_large_backpack_with_the_owners_start_files():
    """The whole way with what the owner plays with and the word `backpack` on top: 5 s, 30 to 42 slots, what the game is sent about it, and
    a thing in one of the twelve new slots. Offline: that the game takes a backpack of 42 was never seen."""
    words = owners_files()["ALTA_USE_ITEMS"]
    env = owners_files(ALTA_USE_ITEMS="backpack," + words, **CALM)
    with Started(**env) as g, Red() as red:
        s = g.server
        g.play(seconds=3.0)
        given(g, "backpack_upgrade_t3 1", "stone 5")
        bag = s.world.bag
        sent = lambda: {name: getattr(bag._container_values()[inventory._IC_SIMULATED[name]], "value", None)
                        for name in ("AvailableSlotCount", "BaseSlotCount", "SlotCount")}
        assert bag.mode == inventory.producer.DS_SYNC_SIMULATED and sent() == {"AvailableSlotCount": 28.0, "BaseSlotCount": 30.0, "SlotCount": 30.0}
        assert right_click(g, "backpack_upgrade_t3") is False and not red.lines, red.lines
        g.play(seconds=4.0)
        assert bag.kind["slot_count"] == 30 and g.bag()["backpack_upgrade_t3"] == 1, "READ: UseTime 5"
        g.play(seconds=1.5)
        assert bag.kind["slot_count"] == 42 and "backpack_upgrade_t3" not in g.bag(), (bag.kind["slot_count"], g.faults.lines)
        assert sent() == {"AvailableSlotCount": 41.0, "BaseSlotCount": 42.0, "SlotCount": 42.0}, sent()
        assert inventory.ITEMS is not None and inventory.MOST_ITEMS == 30, "the list's own number is untouched"
        slot = at(g, "stone")
        moved = s.item_moves._try("test", lambda: s.item_moves.move(bag, slot, bag, 41))
        assert moved and bag.slots[41][1:] == ("stone", 5.0), bag.slots
        before = len(s.transport.sent)
        g.play(seconds=2.0)
        ledger = bag._container_values()[inventory._IC_SIMULATED["Ledger"]]
        assert len(s.transport.sent) > before and 41 in ledger.slots, "the message with the slot 41 in it was built"
        given(g, "backpack_upgrade_t3 1")
        right_click(g, "backpack_upgrade_t3")
        assert "already upgraded" in red.lines[-1], red.lines
        assert not [line for line in g.faults.lines if "none of" not in line], g.faults.lines


def test_switches_off_same_bytes_as_base():
    if not os.path.isdir(os.path.join(BASE, "ds")):
        print("   (no base beside this tree: not compared)")
        return
    out = []
    for tree in (BASE, HERE):
        env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}
        env.update(PYTHONPATH=tree, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        got = subprocess.run([sys.executable, os.path.abspath(__file__), "--bytes", "--tree", tree], cwd=tree, env=env,
                             capture_output=True, text=True, timeout=250)
        out.append([line for line in got.stdout.splitlines() if line.startswith("BYTES")])
        assert len(out[-1]) == 1, (tree, got.stdout[-600:], got.stderr[-1500:])
    assert out[0] == out[1], out
    print("   the same in both trees:", out[0][0][:150])


if __name__ == "__main__":
    logging.getLogger("ds").setLevel(logging.ERROR)
    from tests.support import run
    run(globals())
