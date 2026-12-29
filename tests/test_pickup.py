"""The notice and the sound of a thing picked up (ds/world/pickup.py, ALTA_PICKUP). Offline.
Run: PYTHONPATH=. python tests/test_pickup.py"""
import heapq
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import give, inventory, item_catalog, panels as panels_module, pickup as K, producer, purse, script_state, sim  # noqa: E402

sim.load_adic(sim.DEFAULT_ADIC_PATH)
BODY = 3


class World:
    def __init__(self):
        self.clock, self.things, self._plans, self._n = 0.0, {}, [], 0
        self.bag = SimpleNamespace(slots={}, kind={"slot_count": 20})

    def at(self, when, do):
        self._n += 1
        heapq.heappush(self._plans, (when, self._n, do))

    def step(self, dt):
        end = self.clock + dt
        while self.clock < end:
            self.clock = min(end, self.clock + 1 / 60)
            while self._plans and self._plans[0][0] <= self.clock:
                heapq.heappop(self._plans)[2]()


def start(what="notice", money=None):
    os.environ[K.SWITCH] = what
    K._numbers.clear()
    server = SimpleNamespace(world=World(), panels=SimpleNamespace(version=0, purse=purse.Purse(money or {"cash": 5})))
    return K.joined(server), server.world, server.panels


def netid(key):
    return K._known().get(inventory.ITEMS[key]["asset_id"])


def shape(number, **more):
    return dict(script_state.state_for(sim.ADIC_RECORDS[number], 2), **more)


def scripts():
    return K.with_copies([(1, 976, shape(976)), (2, K.CONTAINERS, shape(K.CONTAINERS))])


def test_the_games_own_numbers():
    number = K.part_number()
    assert number is not None and sim.ADIC_RECORDS[number] == producer.ds_asset_id(K.PART)
    assert (netid("cloth"), K.MONEY[771][1]) == (359, purse.ITEMS[4678])
    for name in set(K._sounds or K.sound_of("cloth") and K._sounds.values()):
        assert name.startswith("AAE_")
    assert K.sound_of("cloth") == "AAE_UI_Pickup_Cloth_Small"
    announced = [n for n in {*K._sounds.values(), K.ADDED} if producer.ds_asset_id(K.sound_path(n)) not in K._known()]
    assert len(announced) <= K.FIRST_RECIPE - K.FIRST, announced


def test_off_is_nothing():
    pick, world, panels = start("")
    assert pick is None and not K.tells(world)
    before = scripts()
    assert [r[1] for r in before] == [976, K.CONTAINERS] and "custom_data" not in before[1][2]
    K.came(world, "cloth", 1, 60, True)
    assert not world._plans and not panels.version


def test_the_map_on_the_wire():
    """The body's scripts with two notices are written, and the server's reader finds the part, its parent and the list."""
    pick, world, _ = start()
    world.bag.slots = {0: (61, "cloth", 7.0)}
    pick.got("cloth", 2, 61, True)
    rows = scripts()
    assert rows[-1][:2] == (3, K.part_number()) and rows[-1][2]["parent"] == 2
    empty = producer.encode_ds_data(rows, 2).num_bits
    numbers = {net: i for i, net, _ in rows}
    now = [(i, net, K.live_state(net, st, BODY, numbers) or st) for i, net, st in rows]
    one = producer.encode_ds_data(now, 2).num_bits
    bare = producer.encode_ds_data([(1, 976, shape(976)), (2, K.CONTAINERS, shape(K.CONTAINERS))], 2).num_bits
    print(f"  the part: {empty - bare} bits; one notice: {one - empty} bits")
    assert 0 < one - empty < 700
    r = producer.BitReader(producer.encode_ds_data(rows, 2).to_bytes())
    r.read_bit()
    got = producer.decode_ds_data(r)["instances"]
    print("  read back:", got[-1])
    assert "custom_data" in str(got[1])


def test_equal_things_are_added_up_and_end():
    pick, world, panels = start()
    world.bag.slots = {0: (61, "cloth", 7.0)}
    pick.got("cloth", 2, 61, True)
    world.step(1.0)
    pick.got("cloth", 3, 61, True)
    n = netid("cloth")
    assert list(pick.notices) == [n] and pick.notices[n].count == 5
    pick.at = (BODY, 9)
    value = {"Value": {"key": inventory.ITEMS["cloth"]["asset_id"]}}
    assert not pick.feed_exit(BODY, 8, K.LOG_STATE, value)
    assert pick.feed_exit(BODY, 9, K.LOG_STATE, value) and not pick.notices
    world.step(K.AGAIN + 0.1)
    assert pick.notices[n].count == 3, "the 3 came while the old notice was fading: a new one"
    world.step(1.0)
    before = panels.version
    assert pick.feed_exit(BODY, 9, K.LOG_STATE, value) and not pick.notices and panels.version == before + 1
    pick.got("cloth", 1, 61, True)
    world.step(K.LASTS + 1)
    assert not pick.notices, "without a word from the game it ends by itself"


def test_a_new_stack_waits_for_the_ledger():
    pick, world, _ = start()
    pick.got("cloth", 4, 77, False)
    world.step(0.3)
    assert not pick.notices
    world.bag.slots = {0: (77, "cloth", 4.0)}
    world.step(0.6)
    assert pick.notices[netid("cloth")].entity == 77


def test_money_is_seen_wherever_it_comes_from():
    pick, world, panels = start()
    world.step(1.0)
    assert not pick.notices, "what is there at the join is not told"
    panels.purse.amounts[771] += 12.5
    world.step(0.2)
    assert pick.notices[299].count == 12.5
    panels.purse.amounts[771] -= 10
    panels.purse.amounts[849] = 3.0
    world.step(0.2)
    assert pick.notices[299].count == 12.5 and pick.notices[350].count == 3


def test_a_recipe_without_a_number_is_announced_and_goes_again():
    pick, world, _ = start()
    key = next(k for k, v in inventory.ITEMS.items() if v["asset_id"] not in K._known() and not k.startswith("slot_"))
    world.bag.slots = {0: (61, key, 1.0)}
    before = dict(producer.ANNOUNCED)
    pick.got(key, 1, 61, True)
    new = {n: v for n, v in producer.ANNOUNCED.items() if n not in before}
    assert new == {K.FIRST_RECIPE: inventory.ITEMS[key]["asset_id"]}
    world.step(K.LASTS + 6)
    assert producer.ANNOUNCED == before


def test_the_games_own_word_that_a_notice_is_over():
    """The bits the game sent in run 021645 (two notices, shirt and pants), read to their end; before, the whole message was
    given up on, sent again without end, and no notice ever went."""
    from ds.world.input_decode import read_input_packet
    pkt = read_input_packet(bytes.fromhex(
        "43060b0a047c4403be05000000000000000000000000000000a4573a101fce1670311570024e688011cf406642e7352acdd16be445ac390fda68a07a13"
        "00c0339099d0798d4a73f41a79116b4ea2f9024c27000010"), 677)
    assert pkt.problem is None and len(pkt.one_shots) == 1
    exits = pkt.one_shots[0]["ClientOnlyExitInputs"]
    assert [K._known()[e["Data"]["Value"]["key"]] for e in exits] == [netid("shirt_t0"), netid("pants_t0")]
    assert all(e["SourceNodeId"]["Data"] == {"EntityId": BODY, "InstanceId": 51, "NodeIndex": K.LOG_STATE} for e in exits)
    pick, world, _ = start()
    pick.at = (BODY, 51)
    for key in ("shirt_t0", "pants_t0"):
        pick.got(key, 1, 0, True)
    world.step(3.0)
    assert len(pick.notices) == 2 and all(pick.feed_exit(BODY, 51, K.LOG_STATE, e["Data"]) for e in exits) and not pick.notices


def test_what_a_new_character_wears_is_not_told():
    pick, world, _ = start()
    with K.quietly():
        K.came(world, "cloth", 1, 0, True)
    assert not pick.notices
    K.came(world, "cloth", 1, 0, True)
    assert len(pick.notices) == 1


def test_the_next_join_starts_empty():
    pick, world, _ = start()
    world.bag.slots = {0: (61, "cloth", 7.0)}
    pick.got("cloth", 2, 61, True)
    other, _, _ = start()
    assert not other.notices and not pick.here()


def test_the_same_thing_right_after_a_notice_went():
    pick, world, _ = start()
    n = netid("cloth")
    pick._show(n, 1, 0, "cloth")
    pick._end(n)
    pick._show(n, 2, 0, "cloth")
    pick._show(n, 3, 0, "cloth")
    assert not pick.notices, "the game has to see that the old one is gone"
    world.step(K.AGAIN + 0.05)
    assert pick.notices[n].count == 5


def test_a_join_takes_back_what_the_last_one_announced():
    pick, world, _ = start()
    keys = [k for k, v in inventory.ITEMS.items() if v["asset_id"] not in K._known() and not k.startswith("slot_")]
    before = dict(producer.ANNOUNCED)
    pick._add(keys[0], 1, 0)
    assert producer.ANNOUNCED != before
    K.joined(SimpleNamespace(world=World(), panels=SimpleNamespace(version=0, purse=None)))
    assert producer.ANNOUNCED == before


def test_when_the_numbers_are_used_up_the_chat_tells_again():
    pick, world, _ = start()
    keys = [k for k, v in inventory.ITEMS.items() if v["asset_id"] not in K._known() and not k.startswith("slot_")]
    before = dict(producer.ANNOUNCED)
    for key in keys[:K.LAST - K.FIRST_RECIPE + 3]:
        assert K.tells(world) or len(K._numbers) == K.LAST - K.FIRST_RECIPE + 1
        pick._add(key, 1, 0)
    assert not K.tells(world) and len(pick.notices) == K.LAST - K.FIRST_RECIPE + 1
    producer.ANNOUNCED.clear(); producer.ANNOUNCED.update(before)
    K._numbers.clear()


def test_giving_nothing_is_no_error():
    os.environ[K.SWITCH] = ""
    g = give.Giver.__new__(give.Giver)
    g.world, g.panels, g.waiting = World(), SimpleNamespace(version=0, purse=None), []
    assert g.give("cloth", 0).startswith("Given: 0")


if __name__ == "__main__":
    kept = dict(os.environ)
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
    os.environ.clear(); os.environ.update(kept)
