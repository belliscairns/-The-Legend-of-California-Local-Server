"""A world message never outgrows what one bunch can hold: newcomers wait a frame and lose nothing."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from ds.unreal.bitio import BitWriter
from ds.world import producer as P

LIMIT = 7935


def entity(eid, size, appear=1):
    e = P.Entity(entity_id=eid, archetype="t", appear_frame=appear)
    asked = []

    def ds(frame):                       # like the real ones: handed out once
        if asked:
            return None
        asked.append(frame)
        w = BitWriter()
        for n in range(size):
            w.write_bit(n * eid & 1)
        return w
    e.ds_data, e.ds_lost = ds, lambda alone=False: asked.clear()
    return e


def run(sizes, frames=8, limit=LIMIT):
    prod = P.WorldStateProducer(controller_id=2)
    for eid, size in sizes.items():
        prod.add_entity(entity(eid, size))
    told, bits = [], []
    for f in range(1, frames + 1):
        bits.append(prod.produce_frame_bits(f, max_bits=limit).num_bits)
        told += prod.failures
    return bits, prod, told


def test_newcomers_wait_and_keep_their_data():
    bits, prod, told = run({3: 4300, 60: 3000, 61: 1500, 62: 5000})
    assert max(bits) <= LIMIT and prod._shown == {3, 60, 61, 62} and not told
    assert bits[0] > 7300 and 6500 < bits[1] < LIMIT and bits[2] < 1000     # 3+60, then 61+62, then nothing new
    assert sum(bits) - 8 * bits[-1] > 13000                                 # every bit of script data went out


def test_small_messages_are_unchanged():
    sizes = {3: 500, 60: 300}
    limited, _, _ = run(sizes)
    free = P.WorldStateProducer(controller_id=2)
    for eid, size in sizes.items():
        free.add_entity(entity(eid, size))
    assert limited == [free.produce_frame_bits(f).num_bits for f in range(1, 9)]


def test_one_that_never_fits_is_not_hidden():
    bits, prod, told = run({3: 9000, 4: 100})
    assert max(bits) <= LIMIT and prod._shown == {4}                        # the others go on
    assert [n for n, _ in told] == [3] and "do not fit" in str(told[0][1])  # and the server names it in the log, once


def test_what_belongs_together_goes_together():
    """The backpack and its items go with the body: all in one message, or none of them yet."""
    prod = P.WorldStateProducer()
    for eid, size in {1: 5000, 3: 2000, 60: 2000}.items():
        prod.add_entity(entity(eid, size))
    prod.entities[60].ds_leader = 3
    got = []
    for f in range(1, 5):
        prod.produce_frame_bits(f, max_bits=LIMIT)
        got.append([e.entity_id for e in prod.sent.data])
    assert got == [[1], [3, 60], [], []], got


def test_one_held_back_for_a_message_is_no_fault():
    """Run 141756: a trader's window made the body's group too big for one message. What was left out went with the next."""
    def group(again):
        prod, got, told = P.WorldStateProducer(), [], []
        for eid, size in {3: 5000, 60: 2000, 70: 2000}.items():
            prod.add_entity(entity(eid, size))
        prod.entities[60].ds_leader = prod.entities[70].ds_leader = 3
        for f in range(1, prod.HELD_MOST + 3):
            prod.produce_frame_bits(f, max_bits=LIMIT)
            got.append([e.entity_id for e in prod.sent.data])
            told += [n for n, _ in prod.failures]
            if again:
                prod.entities[3].ds_lost(), prod.entities[60].ds_lost()
        return got, told, prod
    got, told, prod = group(False)
    assert got[:3] == [[3, 60], [70], []] and not told and not prod._held, (got[:3], told)
    got, told, _ = group(True)                                              # one that waits for good is still named, once
    assert told == [70] and [3, 60] == got[-1], (told, got[-1])


def test_what_was_lost_without_its_leader_goes_again():
    """An update of an item that went out apart from the body's, and was lost: nobody else would repeat it."""
    for leader_too in (True, False):
        once = P.SentOnce()
        once.note(5), once.note(9)
        prod = P.WorldStateProducer()
        for eid in (3, 60):
            prod.add_entity(P.Entity(entity_id=eid))
        item = prod.entities[60]
        item.ds_leader, item.ds_lost = 3, once.lost
        prod._data_frame = {3: 9, 60: 9}
        prod.lost(P.Sent(9, data=[prod.entities[3], item] if leader_too else [item]))
        assert once.due(10) is not leader_too


def test_the_place_is_told_as_often_as_without_script_data():
    """An entity's record is made once a message: making the body's counts as telling the game its resting place."""
    prod, made = P.WorldStateProducer(), []
    e = entity(3, 500)
    e.bucket_mask, e.bucket_payloads = 2, {1: lambda frame: made.append(frame) or BitWriter()}
    prod.add_entity(e)
    for f in range(1, 4):
        prod.produce_frame_bits(f, max_bits=LIMIT)
    assert made == [1, 2, 3]


def test_a_large_message_is_split_and_joined_again():
    from ds.unreal import bunch
    from ds.unreal.bitio import BitReader
    for size in (100, bunch.SPLIT_PIECE_BITS, bunch.SPLIT_PIECE_BITS + 1, 20001):
        w = BitWriter()
        for n in range(size):
            w.write_bit(n * n >> 3 & 1)
        pieces = bunch.split_bunch(w.to_bytes(), w.num_bits, ch_index=3, name="AltaNetwork")
        assert len(pieces) == -(-size // bunch.SPLIT_PIECE_BITS) and all(bits < 8192 for _, bits in pieces)
        joiner, whole = bunch.PartialAssembler(), []
        for data, bits in pieces:
            for b in bunch.decode_bunches_ex(BitReader(data, bits)):
                whole.append(joiner.add(b))
        assert [x is None for x in whole] == [True] * (len(pieces) - 1) + [False]
        r = whole[-1]
        assert r["bits"] == size and r["channel"] == 3 and not r["reliable"] and bytes(r["payload"]) == w.to_bytes()


if __name__ == "__main__":
    test_a_large_message_is_split_and_joined_again()
    test_newcomers_wait_and_keep_their_data(); test_small_messages_are_unchanged()
    test_what_belongs_together_goes_together(); test_what_was_lost_without_its_leader_goes_again()
    test_the_place_is_told_as_often_as_without_script_data()
    test_one_held_back_for_a_message_is_no_fault()
    test_one_that_never_fits_is_not_hidden(); print("message limit: ok")
