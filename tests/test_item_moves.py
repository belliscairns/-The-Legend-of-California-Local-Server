"""What the player does with items: read from the game's bits, checked, done, and told to the game.
Standalone: `python tests/test_item_moves.py`."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader, BitWriter
from ds.world import input_decode, inventory, item_moves, sim, window_actions
from ds.world.item_moves import Refused, move, sort, split_count
from ds.world.panels import TAB
from tests.test_clicks import (Changes, PLAYER, frame_number, in_the_world, one_shot, play, sent_ack)
from tests.test_inventory import _STACK_SHAPE, _round_trip
from tests.test_rejoin import Clock, new_server

PACK, OTHER = 60, 77
# Recorded: one right click on the second slot (the potatoes), from the one-shot's first bit to its last. Runs 141703, 141223.
TAIL = "1110011110101011100000001100011100001100000100110001111110011101101000100101100110000001101001"
RECORDED = {
    (1, 662): "0111001000000011100011010010100000001100100001111000011110010000100000110011101000111001111011010010110010111110"
              "111010010100101111110100001101000100110011110" + TAIL,
    (3, 712): "0111001100000011100000100110100000001100100001111000011110010000100000110011101000111001111011010010110010111110"
              "111010010100101111110100001101000100110011110" + TAIL}

# The same on the first slot (run 160104, after the fix of slot 0). Slot 0 is "unchanged": the number is not in the bits.
FIRST_SLOT = ("0111001000000011100110001001100000001100100001111000011110010000100000110011101000111001111011010010"
              "1100101111101110100101001011111101000011010001001100111101110011110101011100000001100011100001100000"
              "100110001111110011101101000100101100110000000001")

# Recorded with the mouse: the potatoes dragged from slot 1 to slot 21 (run 161301, click 4), with Shift held from slot 21 to
# slot 0 (161301, click 12), and the first slot's stack out of the window (162441, click 11). Each also ends the drag.
DRAGGED = ("0111000010000011100001010100100000001100010001111000011110010000100000110011101000111001111010001101011111000101"
           "1101011101001111010011010011010000001100110101110011110100111011001010010001001101110111001010000000101101010111"
           "0110010011001100000011010100110000001111000011110010000100000110011101000111001111010100111111001101010110000100"
           "1001101001101011101010000101100110001110011110111010010000101001100001000001011111001100111000101100001001000101"
           "100110000001100001111001100001111001110101111101010010100101000001")
SPLIT = ("0111000011000011100100111010110000001100010001111000011110010000100000110011101000111001111010100111111001101010"
         "1100001001001101001101011101010000101100110001110011110111010010000101001100001000001011111001100111000101100001"
         "0010001011001100000011000011110011000011110011111010100110110101001010000011110000111100100001000001100111010001"
         "1100111101000110101111100010111010111010011110100110100110100000011001101011100111101001110110010100100010011011"
         "101110010100000001011010101110110010011001100000011110101001100110000001")
DROPPED = ("0111001101000011100001010001110000001100010001111001100000010000100000110001111100111001111010010000010111101011"
           "0011000000000100001000110110010110100011111101110011110111001001110101111110010011110001000101101001111100100011"
           "0111000011001100000011000011110000111100001111001000010000011001110100011100111101000110101111100010111010111010"
           "0111101001101001101000000110011010111001111010011101100101001000100110111011100101000000010110101011101100100110"
           "0110000000100110000001")


def read(bits: str) -> dict:
    w = BitWriter()
    for b in bits:
        w.write_bit(int(b))
    return read_shot(w)


def read_shot(w: BitWriter) -> dict:
    r = BitReader(w.to_bytes(), w.num_bits)
    shot = input_decode._Reader(r).value(input_decode.ONE_SHOT, input_decode._default(input_decode.ONE_SHOT))
    assert r.bits_left == 0, "every bit is used"
    return shot


# --- the game's writer, for the actions no recording has yet: the same forms as in the recorded one ---
def typed(c, name, members):
    """A value of one of the game's own types: changed, its type changed, store 1, the type's number; then its members."""
    key = int(window_actions.type_key(name), 16)
    c.changed(), c.changed(), c.changed()
    c.raw("001" "1110" "1")                                  # a number with the top bit set goes as minus the rest
    c.w.write_bits((1 << 64) - key, 64)
    for kind, value in members:
        if kind == "optional":                               # set or unset is itself one question
            if value is None:
                c.same()
                continue
            c.changed()
            kind = "number"
        if not value:
            c.same()
        elif kind == "number":
            c.changed(), c.raw("0"), c.w.write_bits(struct.unpack("<I", struct.pack("<f", value))[0], 32)
        elif kind == "entity":
            c.changed(), c.number(value)
        elif kind == "bool":
            c.changed(), c.raw("1")
        else:
            typed(c, kind, value)


def action(number, frame, asset, part, link, inner, members, source=(PACK, 4, 23)) -> BitWriter:
    c = Changes()
    c.changed(), c.changed(), c.number(number), c.changed(), c.number(frame)
    c.same()                                                 # no UserWidgetInputs
    c.changed(), c.changed(), c.raw("00"), c.w.write_bits(1, 4), c.same()
    c.changed(), c.changed(), c.changed()
    c.number(source[0]), c.number(source[1]), c.number(source[2], 16)
    typed(c, f"_+{asset}+RootScript_Proxy{part}+OutLink{link}", [("STU_ItemContainer_Request" + inner, members)])
    c.number(link) if link else c.same()
    c.changed()                                              # one last yes ends every value
    return c.w


CONTAINER = "DR_Component_ItemContainer"


def drag(n, frame, link, slot, who=PLAYER):
    return action(n, frame, CONTAINER, 5, link, "Drag", [("entity", who), ("number", slot)])


def move_to(n, frame, slot, to, mode=0, who=PLAYER, source=PACK, dest=PACK):
    return action(n, frame, CONTAINER, 5, 5 if to is not None else 7, "Move", [
        ("entity", who), ("entity", source), ("entity", dest), ("optional", slot), ("optional", to), ("number", mode)])


def right_click(n, frame, slot, who=PLAYER):
    return action(n, frame, CONTAINER, 5, 0, "PrimaryAction", [("entity", who), ("number", slot)])


def lock(n, frame, slot, on, who=PLAYER):
    return action(n, frame, CONTAINER, 5, 4, "SoftLock", [("entity", who), ("number", slot), ("bool", on)])


def drop(n, frame, slot, mode=0, who=PLAYER):
    return action(n, frame, "DR_PlayerBody_HUD", 5, 0, "Drop", [
        ("entity", who), ("entity", PACK), ("number", slot), ("number", mode)], (PLAYER, 4, 62))


def bag_of(*contents):
    return inventory.Bag(contents)


def rows(bag):
    return {n: (key, count) for n, (_, key, count) in sorted(bag.slots.items())}


class Settings:
    def __init__(self, **values):
        self.values = values

    def __enter__(self):
        self.before = {k: os.environ.get(k) for k in self.values}
        os.environ.update(self.values)

    def __exit__(self, *_):
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.update({k: v})


def table(*contents, **settings):
    """(world, ItemMoves, a list that grows with every change that has to be sent)"""
    with Settings(**settings):
        world, told = sim.Simulation(), []
        world.bag = bag_of(*contents)
        return world, item_moves.ItemMoves(world, lambda: told.append(1), PLAYER), told


def refused(do, words=""):
    try:
        do()
    except Refused as ex:
        assert words in str(ex), ex
        return
    raise AssertionError("it was done")


# --- reading ---
def test_the_recorded_right_clicks_read_to_the_last_bit():
    for (number, frame), bits in RECORDED.items():
        shot = read(bits)
        act, = shot["ClientOnlyExitInputs"]
        assert (shot["Id"], shot["Frame"]["Value"], act["LinkIndex"]) == (number, frame, 0)
        assert act["SourceNodeId"]["Data"] == {"EntityId": 60, "InstanceId": 4, "NodeIndex": 23}
        assert window_actions.exit_of(act["Data"]) == (CONTAINER, 5, 0)
        assert window_actions.content(act["Data"]) == ("ItemContainer_RequestPrimaryAction", {"Instigator": 3, "Slot": 1.0})
        assert "ItemContainer_RequestPrimaryAction {Instigator 3, Slot 1}" in input_decode.describe_one_shot(shot)
    act, = read(FIRST_SLOT)["ClientOnlyExitInputs"]
    assert window_actions.content(act["Data"]) == ("ItemContainer_RequestPrimaryAction", {"Instigator": 3, "Slot": 0.0})


def test_the_recorded_drags_read_to_the_last_bit():
    for bits, want in ((DRAGGED, [drag(1, 9, 3, 1), move_to(1, 9, 1, 21)]),
                       (SPLIT, [move_to(1, 9, 21, 0, 1), drag(1, 9, 3, 21)]),
                       (DROPPED, [drop(1, 9, 0), drag(1, 9, 3, 0)])):
        assert read(bits)["ClientOnlyExitInputs"] == [read_shot(w)["ClientOnlyExitInputs"][0] for w in want]
    world, items, told = table(("stone", 3), ("potato", 5), ALTA_ITEM_DROP="1")
    world.spawn_player(PLAYER)
    assert items.feed(read(DRAGGED)) and rows(world.bag) == {0: ("stone", 3), 21: ("potato", 5)}
    assert not items.feed(read(SPLIT)), "the stone is in slot 0: half a stack does not change places with it"
    assert items.feed(read(DROPPED)) and rows(world.bag) == {21: ("potato", 5)}
    assert items.feed(read(SPLIT)) and rows(world.bag) == {0: ("potato", 3), 21: ("potato", 2)} and len(told) == 3


def test_the_test_writer_writes_what_the_game_wrote():
    """The same right click, written here: read, it is the recorded one (the game takes shorter forms of the numbers)."""
    assert read_shot(right_click(1, 662, 1))["ClientOnlyExitInputs"] == read(RECORDED[1, 662])["ClientOnlyExitInputs"]


def test_every_action_reads_back():
    content = lambda w: window_actions.content(read_shot(w)["ClientOnlyExitInputs"][0]["Data"])
    assert content(move_to(1, 9, 1, 7, 2)) == ("ItemContainer_RequestMove", {
        "Instigator": 3, "SourceContainer": 60, "DestinationContainer": 60, "SourceSlot": 1.0, "DestinationSlot": 7.0,
        "SplitMode": 2.0})
    zero = content(move_to(1, 9, 0, 0))[1]
    assert (zero["SourceSlot"], zero["DestinationSlot"]) == (0.0, 0.0), "slot 0 is a slot, not 'none'"
    assert content(move_to(1, 9, 4, None))[1]["DestinationSlot"] is None
    assert content(lock(1, 9, 3, True)) == ("ItemContainer_RequestSoftLock", {"Instigator": 3, "Slot": 3.0, "Locked": True})
    assert content(drag(1, 9, 3, 2)) == ("ItemContainer_RequestDrag", {"Player": 3, "Slot": 2.0})
    assert content(drop(1, 9, 5, 1)) == ("ItemContainer_RequestDrop", {
        "Instigator": 3, "Container": 60, "Slot": 5.0, "SplitMode": 1.0})


def test_an_unknown_type_is_still_left_alone():
    known = dict(window_actions.TYPES)
    try:
        window_actions.TYPES.clear()
        window_actions.TYPES["x"] = ("x", [])                # not empty, so it is not read again
        read(RECORDED[1, 662])
        raise AssertionError("it was read")
    except input_decode.InputDecodeError as ex:
        assert "866e9e816b44165b" in str(ex)
    finally:
        window_actions.TYPES.clear()
        window_actions.TYPES.update(known)


# --- the rules ---
def test_moving_and_swapping():
    bag = bag_of(("stone", 3), ("potato", 5))
    entities = {n: e for n, (e, _, _) in bag.slots.items()}
    move(bag, 1, bag, 7)
    assert rows(bag) == {0: ("stone", 3), 7: ("potato", 5)} and bag.slots[7][0] == entities[1]
    move(bag, 0, bag, 7, swap=True)
    assert rows(bag) == {0: ("potato", 5), 7: ("stone", 3)} and bag.slots[0][0] == entities[1]
    refused(lambda: move(bag, 0, bag, 7), "something else")
    refused(lambda: move(bag, 0, bag, 7, count=2, swap=True), "something else")
    refused(lambda: move(bag, 3, bag, 4), "empty")
    refused(lambda: move(bag, 0, bag, 0), "already")
    assert rows(bag) == {0: ("potato", 5), 7: ("stone", 3)}


def test_splitting_and_stacking():
    bag = bag_of(("potato", 15), ("potato", 12))
    move(bag, 0, bag, 1)                                     # 20 fit in one slot
    assert rows(bag) == {0: ("potato", 7), 1: ("potato", 20)}
    refused(lambda: move(bag, 0, bag, 1), "full")
    move(bag, 0, bag, 5, count=3)
    assert rows(bag) == {0: ("potato", 4), 1: ("potato", 20), 5: ("potato", 3)} and bag.slots[0][0] == bag.slots[5][0]
    move(bag, 5, bag, 0)
    assert rows(bag) == {0: ("potato", 7), 1: ("potato", 20)}
    move(bag, 1, bag)                                        # "somewhere": the first free slot, not onto the other stack
    assert rows(bag) == {0: ("potato", 7), 2: ("potato", 20)}
    assert [split_count(5, m) for m in range(5)] == [5, 3, 1, 1, 4] and split_count(1, 1) == 1 and split_count(1, 4) == 1
    refused(lambda: split_count(5, 7)), refused(lambda: split_count(5, float("nan")))


def test_a_second_container():
    bag, chest = bag_of(("potato", 15), ("wooden_bow", 1)), bag_of(("potato", 12), ("wooden_bow", 1))
    move(bag, 0, chest)
    assert rows(bag) == {1: ("wooden_bow", 1)} and rows(chest) == {0: ("potato", 20), 1: ("wooden_bow", 1), 2: ("potato", 7)}
    move(bag, 1, chest)
    assert rows(chest)[3] == ("wooden_bow", 1), "bows do not stack"
    full = bag_of()
    full.slots = {n: (90, "stone", 1.0) for n in range(30)}
    refused(lambda: move(chest, 0, full), "no more space")
    assert rows(chest)[0] == ("potato", 20)


def test_sorting():
    bag = bag_of(("stone", 3), ("potato", 15), ("wooden_bow", 1), ("potato", 12), ("wooden_bow", 1), ("stone", 9))
    move(bag, 0, bag, 20)
    sort(bag)
    assert rows(bag) == {0: ("potato", 20), 1: ("potato", 7), 2: ("stone", 12), 3: ("wooden_bow", 1), 4: ("wooden_bow", 1)}
    assert bag.slots[3][0] != bag.slots[4][0]
    refused(lambda: sort(bag), "already")
    bag.locked.add(1)
    move(bag, 0, bag, 9)
    sort(bag)
    assert rows(bag)[1] == ("potato", 7) and rows(bag)[0] == ("potato", 20) and bag.locked == {1}


# --- what is asked for is checked ---
def test_wrong_requests_change_nothing():
    world, items, told = table(("stone", 3), ("potato", 5))
    before = rows(world.bag)
    for w in (move_to(1, 9, 1, 30), move_to(1, 9, 1, -1), move_to(1, 9, 1.5, 3), move_to(1, 9, float("nan"), 3),
              move_to(1, 9, 1, float("inf")), move_to(1, 9, 9, 3), move_to(1, 9, None, 3), move_to(1, 9, 1, 3, 9),
              move_to(1, 9, 1, 3, who=4), move_to(1, 9, 1, 3, source=OTHER), move_to(1, 9, 1, 3, dest=OTHER),
              right_click(1, 9, 8), right_click(1, 9, 0), right_click(1, 9, 1, who=0), lock(1, 9, 8, True), drop(1, 9, 1),
              one_shot(1, 9, (60, 9, 3, "SortItems")), one_shot(1, 9, (PLAYER, 9, 3, "WidgetClicked"))):
        assert not items.feed(read_shot(w))
    assert rows(world.bag) == before and not told and not world.bag.locked


def test_the_switch():
    world, items, told = table(("stone", 3), ("potato", 5), ALTA_ITEM_MOVES="0")
    assert not items.feed(read_shot(move_to(1, 9, 1, 3))) and not told
    world.bag = None
    items.on = True
    assert not items.feed(read_shot(move_to(1, 9, 1, 3)))


def test_moves_from_the_game():
    world, items, told = table(("stone", 3), ("potato", 5))
    assert items.feed(read_shot(move_to(1, 9, 1, 0))) and rows(world.bag) == {0: ("potato", 5), 1: ("stone", 3)}
    assert items.feed(read_shot(move_to(1, 9, 0, 6, 1))) and rows(world.bag)[6] == ("potato", 3)      # with Shift
    assert items.feed(read_shot(lock(1, 9, 6, True))) and world.bag.locked == {6}
    assert items.feed(read_shot(move_to(1, 9, 6, 8))) and world.bag.locked == {8}, "the lock goes along"
    assert not items.feed(read_shot(one_shot(1, 9, (PLAYER, 9, 3, "SortItems")))), "in order already: nothing to send"
    assert items.feed(read_shot(move_to(1, 9, 1, 12)))
    assert items.feed(read_shot(one_shot(1, 9, (PLAYER, 9, 3, "SortItems"))))
    assert rows(world.bag) == {0: ("potato", 2), 1: ("stone", 3), 8: ("potato", 3)} and len(told) == 6
    assert not items.feed(read_shot(drag(1, 9, 1, 8))) and items.dragged == {8: PLAYER}
    assert not items.feed(read_shot(drag(1, 9, 3, 8))) and items.dragged == {}


def test_a_right_click_eats_or_equips():
    world, items, told = table(("potato", 2), ("wooden_bow", 1), ("arrows_tier1", 40), ("stone", 1))
    assert [item_moves.right_click(k) for k in ("potato", "wooden_bow", "arrows_tier1", "stone", "shirt_t0")] == [
        "eat", "equip", None, None, "equip"]
    assert not items.feed(read(RECORDED[1, 662])), "slot 1 is the bow, and nothing equips it yet"
    asked = []
    items.on_equip = lambda key, entity, slot: asked.append((key, entity, slot)) or True
    assert items.feed(read(RECORDED[1, 662])) and asked == [("wooden_bow", 62, 1)] and len(told) == 1
    items.feed(read_shot(right_click(1, 9, 0))), items.feed(read_shot(right_click(2, 9, 0)))
    assert rows(world.bag)[0] == ("potato", 2), "eating takes a moment"
    world.step(1.0)
    items.feed(read_shot(move_to(3, 9, 0, 9)))               # moved while eating
    world.step(1.0)
    assert rows(world.bag)[9] == ("potato", 1) and len(told) == 3
    items.feed(read_shot(right_click(4, 9, 9)))
    world.step(2.0)
    assert 9 not in world.bag.slots and len(told) == 4


def test_dropping():
    world, items, told = table(("stone", 3), ("potato", 5), ALTA_ITEM_DROP="1")
    assert not items.feed(read_shot(drop(1, 9, 1))) and rows(world.bag)[1] == ("potato", 5), "no player: the item stays"
    world.spawn_player(PLAYER)
    assert items.feed(read_shot(drop(1, 9, 1, 2))) and rows(world.bag)[1] == ("potato", 4)
    assert items.feed(read_shot(drop(2, 9, 1))) and 1 not in world.bag.slots
    assert [(t.key, t.amount) for t in world.things.values()] == [("potato", 1), ("potato", 4)]


def test_no_room_in_the_messages():
    world, items, told = table(("stone", 3), ("potato", 5))
    world.room_bits = 400
    assert not items.feed(read_shot(move_to(1, 9, 1, 6, 1))) and rows(world.bag) == {0: ("stone", 3), 1: ("potato", 5)}
    assert items.feed(read_shot(move_to(1, 9, 1, 6))), "a whole stack takes no more room"
    world.room_bits = 500
    assert items.feed(read_shot(move_to(1, 9, 6, 1, 1))) and world.room_bits == 50
    assert items.feed(read_shot(move_to(1, 9, 1, 6))) and world.room_bits == 500, "and given back when they are one again"
    one, two = bag_of(("potato", 5)), bag_of(("potato", 5))
    move(two, 0, two, 29, count=2)
    two.locked = {29}
    size = lambda bag: bag._entity(60, "backpack_small", 1).ds_data(1).num_bits
    assert 0 < size(two) - size(one) < item_moves.ROW_BITS


def test_the_order_list():
    world, items, told = table(("stone", 3), ("potato", 5), ALTA_ITEM_TEST="1:move 1 7,2:split 7 9 2,3:lock 9,4:sort,x,5:move 1,"
                               "6:use 0,-1:sort,7:move 0 99")
    seen = []
    for _ in range(9):
        world.step(1.0)
        seen.append(rows(world.bag))
    assert seen[0] == {0: ("stone", 3), 7: ("potato", 5)} and seen[1][7] == ("potato", 3) and seen[1][9] == ("potato", 2)
    assert seen[3] == {0: ("potato", 3), 1: ("stone", 3), 9: ("potato", 2)} and seen[-1][0] == ("potato", 2)


# --- and the game is told ---
def ledger_read_back(bag):
    """What the game reads in the backpack's variables."""
    values = bag._container_values()
    ledger, = _round_trip([("map", _STACK_SHAPE)], {0: values[9]})
    return {n: (s[0], s[1], s[4]) for n, s in ledger.items()}


def test_a_changed_ledger_reads_back():
    bag = bag_of(("stone", 3), ("potato", 5))
    first = bag._entity(60, "backpack_small", 1)
    before = first.ds_data(1).to_bytes()
    move(bag, 1, bag, 29, count=2)
    bag.locked.add(29)
    assert ledger_read_back(bag) == {0: (61, 3.0, False), 1: (62, 3.0, False), 29: (62, 2.0, True)}
    bag.with_body(9)
    assert first.ds_data(9).to_bytes() != before, "the same entity sends the new ledger, not its first one"


def test_a_move_goes_out_with_the_players_next_update_and_is_confirmed():
    with Clock() as clock, Settings(ALTA_BAG="stone*3,potato*5"):
        server = new_server()
        game = in_the_world(server, clock)
        play(server, game, clock, [TAB])
        play(server, game, clock)
        bag, sent = server.world.bag, []
        plain = bag._container_values
        bag._container_values = lambda: sent.append(rows(bag)) or plain()
        now, version = frame_number(server), server.panels.version
        shots = [(1, move_to(1, now, 1, 8)), (2, move_to(2, now + 1, 8, 3, 1))]
        assert play(server, game, clock, shots=shots) == [] and sent_ack(server, game) == 2
        assert server.panels.version == version + 2 and server.panels.open == "inventory"
        want = {0: ("stone", 3), 3: ("potato", 3), 8: ("potato", 2)}
        assert rows(bag) == want and sent[-1] == want, "the ledger went out after the last move"
        count = len(sent)
        play(server, game, clock)
        assert len(sent) == count, "and only once"
        assert play(server, game, clock, shots=[(3, drag(3, now + 30, 1, 3))]) == [] and len(sent) == count
        play(server, game, clock, [TAB])
        assert server.panels.open is None


def test_the_recorded_right_click_eats_a_potato_through_the_whole_server():
    with Clock() as clock, Settings(ALTA_BAG="stone*3,potato*5"):
        server = new_server()
        game = in_the_world(server, clock)
        play(server, game, clock, [TAB])
        play(server, game, clock)
        recorded = BitWriter()
        for b in RECORDED[1, 662]:
            recorded.write_bit(int(b))
        bag, sent = server.world.bag, []
        plain = bag._container_values
        bag._container_values = lambda: sent.append(rows(bag)) or plain()
        assert play(server, game, clock, shots=[(1, recorded)]) == [] and rows(bag)[1] == ("potato", 5) and not sent
        play(server, game, clock, seconds=2.0)
        assert rows(bag) == {0: ("stone", 3), 1: ("potato", 4)} == sent[-1]
        sort_it = one_shot(2, frame_number(server), (PLAYER, server.panels._frame[1], 3, "SortItems"))
        assert play(server, game, clock, shots=[(2, sort_it)]) == []
        assert rows(bag) == {0: ("potato", 4), 1: ("stone", 3)} == sent[-1] and server.panels.open == "inventory"


def test_eating_calls_the_hook_or_heals():
    world, items, told = table(("potato", 4))
    world.spawn_player()
    world.health.damage(40, "test")

    def eat(number):
        items.feed(read_shot(right_click(number, 9, 0)))
        world.step(2.0)
    with Settings(ALTA_EAT_HEALS="0"):
        eat(1)
    assert rows(world.bag)[0] == ("potato", 3) and world.health.current == 60, "switched off: eating does nothing"
    got = []
    items.on_eaten = lambda key, count: got.append((key, count))
    eat(2)
    assert got == [("potato", 1)] and world.health.current == 60, "the hook decides, nothing else happens"
    items.on_eaten = None
    os.environ.pop("ALTA_EAT_HEALS", None)
    eat(3)
    assert rows(world.bag)[0] == ("potato", 1) and world.health.current == 65, "no switch: the potato's own HealAmount 5"


def test_a_right_click_uses_a_bandage_and_the_heal_key_too():
    """healing.py through the whole right click: the use time, the stack, the health over time."""
    world, items, told = table(("potato", 2), ("bandage_t2", 2))
    world.spawn_player()
    said = []
    items.say = said.append
    refused(lambda: items.use(world.bag, 1), "full health")
    assert rows(world.bag)[1] == ("bandage_t2", 2) and "full health" in said[-1]
    world.health.damage(70, "test")
    assert items.feed(read_shot(right_click(1, 9, 1))) is False and items.healing.busy == "bandage_t2"
    refused(lambda: items.use(world.bag, 0), "still eating")              # busy hands eat nothing
    world.step(2.9)
    assert rows(world.bag)[1] == ("bandage_t2", 2) and world.health.current == 30, "3 s first"
    world.step(0.2)
    assert rows(world.bag)[1] == ("bandage_t2", 1) and len(told) == 1
    world.step(1.5)
    assert 55 <= world.health.current <= 65, world.health.current       # half of the 60 after half of the 3 s
    world.step(2.0)
    assert world.health.current == 90 and abs(items.healing.healed - 60) < 1e-6
    items.feed_input([16])                                                # Q
    items.feed_input([16, 0])                                             # and a shot: broken off, nothing used
    world.step(4.0)
    assert rows(world.bag)[1] == ("bandage_t2", 1) and world.health.current == 90 and "broken off" in said[-1]
    items.feed_input([]), items.feed_input([16])
    world.step(3.1), world.step(3.1)
    assert 1 not in world.bag.slots and world.health.current == 100
    with Settings(ALTA_HEAL_ITEMS="0"):
        world2, items2, _ = table(("bandage_t2", 1))
        refused(lambda: items2.use(world2.bag, 0), "equipped")


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as ex:                          # noqa: BLE001 - show every one that fails
                import traceback
                failed += 1
                print("FAIL", name, "-", type(ex).__name__, str(ex)[:300], "line",
                      [f.lineno for f in traceback.extract_tb(ex.__traceback__) if f.filename == __file__][-1:])
    print("all passed" if not failed else f"{failed} failed")
    sys.exit(bool(failed))
