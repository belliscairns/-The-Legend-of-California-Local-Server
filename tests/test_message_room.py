"""How much the messages to the game have room for, with the switches the owner plays with (bugs 60, 61 and 64 of 26 December 2026).

MEASURED in run 20261226-232043: a message holds 182,784 bits. The player's own data, with a full backpack 112,000 to 160,000 bits, was
taken off ONE message, and all things of the world had to live in what was left: at a stronghold 620 bits. A chest kept its things ("Too
much is around you"), its window did not open, no camp and no animal came. Standalone: `python tests/test_message_room.py [part of a name]`.
No game and no port."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.server import DSProtocol, world_packets  # noqa: E402
from ds.unreal import bunch  # noqa: E402
from ds.world import big_chests, build_far, loot, loot_panel, producer as P, sim, spawns as S  # noqa: E402
from tests.test_build_far import BASE, Land, walls  # noqa: E402
from tests.test_lost_gear import go_to, tap  # noqa: E402
from tests.test_move_player import up  # noqa: E402
from tests.test_quick_slots import right_click  # noqa: E402
from tests.test_rejoin import view_call  # noqa: E402
from tests.test_trade_play import F  # noqa: E402
from tests.test_world_changes import _share_producer  # noqa: E402
from tests.test_world_still import Eyes, Once  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MESSAGE = 24 * bunch.SPLIT_PIECE_BITS                    # ALTA_WORLD_PACKETS=24
REFUSED = {"ammo_powder_weapons_tier2": 2.0, "pants_t1": 1.0, "crafting_recipe_ammo_fishing_bait_basic": 1.0}      # what stayed in the chest of bug 60


def start_file() -> dict:
    """What run_server.bat sets, in its order."""
    out = {}
    for name in ("base", "swarm13", "swarm14", "swarm15", "round2", "never_sent", "playtest"):
        with open(os.path.join(HERE, "switches", f"{name}_switches.bat"), encoding="utf-8") as f:
            out.update(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', f.read(), re.M))
    assert out["ALTA_WORLD_SHARE"] == "1"
    return {k: v for k, v in out.items() if "SAVE" not in k and "%" not in v}


class Owner(Eyes):
    """The owner's session: a full backpack with more slots, some 80 things around, and it is kept which script data arrived."""

    def __init__(self, **more):
        super().__init__(**{**start_file(), "ALTA_SPAWNS": "off", **more})
        self.arrived, self.largest = set(), 0

    def __enter__(self):
        DSProtocol.WORLD_MESSAGE_BITS_MAX = bunch.SPLIT_PIECE_BITS * world_packets(self.extra["ALTA_WORLD_PACKETS"])
        super().__enter__()
        real = self.prod.arrived

        def arrived(sent):
            self.arrived.add(sent.frame)
            return real(sent)
        self.prod.arrived = arrived
        self.game.call(*view_call(*up(self.server.world.player.position)))
        self.play(seconds=2.0)
        self.largest = 0
        return self

    def listen(self):
        super().listen()
        self.largest = max(self.largest, self.bits)

    def full_backpack(self, free: int = 4) -> None:
        """Clothes, the largest there is to carry (MEASURED: 2,400 bits each): one of each kind worn, and the backpack full but for `free`."""
        s = self.server
        bag, worn = s.world.bag, s.gameplay.equipment
        self.say("/kit clothes", 4.0)
        for key in ("hat_t4", "shirt_t4", "pants_t4", "coat_t4", "gloves_t4", "boots_t4"):
            slot = next((n for n, row in bag.slots.items() if row[1] == key), None)
            if slot is not None:
                worn.equip(slot)
        s.panels.version += 1
        for word in ("clothes", "guns"):
            self.say("/kit " + word, 4.0)
        for number in sorted(bag.slots)[bag.kind["slot_count"] - free:]:
            del bag.slots[number]
        s.panels.version += 1
        self.play(seconds=5.0)                           # give._tidy counts anew
        assert len(bag.slots) == bag.kind["slot_count"] - free and len(worn.worn) >= 6, (len(bag.slots), worn.worn)

    def own(self) -> int:
        """What the player's own data is counted with."""
        messages = sim.Simulation.WAITS_ROOM if self.prod.waits else sim.Simulation.SHARE_ROOM
        return MESSAGE * messages - self.server.world.room_bits

    def others(self) -> int:
        w = self.server.world
        return sum(t.bits for n, t in w.things.items() if n not in w.life.interest.numbers.values())

    def as_in_the_log(self, own: int, things: int) -> None:
        """The player's own data and the things as large as that run's log told them: what the backpack here does not take (there
        the doll and the open windows did) is taken off as those take it, and stones lie around for the rest."""
        w = self.server.world
        w.room_bits -= max(0, own - self.own())          # a second session in one process counts 8,500 bits more by itself
        n = 0
        for _ in range(4):                               # a find of the beach may go meanwhile
            while self.others() <= things - w.THING_BITS:
                w.add_thing(S.parse_spawns(f"stone@{900 + 60 * (n % 9)},{300 + 90 * (n // 9)}", w.player.position)[0])
                n += 1
            self.play(seconds=1.0)

    def unheard(self) -> list:
        """What the game has not been told of the script data, or not in a message that arrived."""
        prod, frame = self.prod, self.prod.frame_index
        out = [n for n, at in prod._data_frame.items() if n in prod.entities and at not in self.arrived and at < frame - 5]
        has = {n for n, rows in prod.scripts._sent.items() if any(u.known and u.scripts == rows[-1].scripts for u in rows)}
        out = [n for n in out if n not in has]           # ALTA_CARRIED_CHANGED: word for word what the game confirmed before
        out += [n for n, e in prod.entities.items() if e.ds_data is not None and n not in prod._data_frame and e.appear_frame < frame - 5
                and prod.script_data(e, frame) is not None]
        return sorted({*out, *prod._held, *prod._crowded, *(n for n, k in getattr(prod, '_waits', {}).items() if k)})


# --- the arithmetic ------------------------------------------------------------------------------------------------------
def _world(share: bool, own: int) -> sim.Simulation:
    world = sim.Simulation(P.WorldStateProducer())
    world.producer.share = share
    world.set_room(MESSAGE, own)
    return world


def test_the_players_own_data_does_not_take_the_things_their_room():
    """The numbers of the notes: 620 bits were left at bug 60, 270 at bug 35."""
    for own in (57_000, 151_839, 176_444):               # at the join; bug 60; bug 35
        world = _world(True, own)
        assert world.thing_room >= MESSAGE - 40_000, (own, world.thing_room)
        assert world.room_bits - 61_270 >= 40 * 3_000 or own > 170_000 and world.room_bits - 61_270 >= 30 * 3_000, "and things to carry have theirs"
    world = _world(True, 120_000)
    assert world.thing_room < MESSAGE, "all things together: in one message with the records of the player's own"
    world.room_bits = 100
    assert world.thing_room == 100, "whoever sets less gets less"
    assert _world(True, 3 * MESSAGE).room_bits == 0


def test_nobody_gets_less_than_before():
    """Until 27 December the things had twice what one message has left. FOUND in the review: with little carried that was more, 311
    stones against 205. And whatever is picked up in a world that is as full as it may be finds room."""
    for own in range(20_000, 2 * MESSAGE, 7_000):
        world, before = _world(True, own), 2 * max(0, MESSAGE - own)
        assert world.thing_room >= before, (own, world.thing_room, before)
        assert world.room_bits - world.thing_room >= min(own, sim.Simulation.OWN_RECORDS_BITS, world.room_bits - MESSAGE + 33_000), own
    world = _world(True, 57_000)
    full = world.thing_room
    world.room_bits -= 100_000                           # the backpack fills up
    assert world.room_bits > world.thing_room and world.thing_room == MESSAGE - 33_000 < full


def test_a_large_ranch_makes_room_when_the_backpack_fills():
    """Who carries little sees more of his ranch; what he picks up later still finds room, because pieces farther off go to sleep."""
    with Land(ALTA_BUILD_FAR="1", ALTA_WORLD_SHARE="1", **BASE) as g:
        w = g.server.world
        w.set_room(MESSAGE, 57_000)
        walls(g, 300)
        build_far._now.step()
        many = w.used_bits()
        assert many > MESSAGE, (many, w.thing_room)
        w.room_bits -= 100_000
        build_far._now.step()
        print(f"   {many} bits of a ranch with little carried, {w.used_bits()} with 100,000 bits more; {w.room_bits - w.used_bits()} are free")
        assert w.used_bits() <= w.thing_room and w.room_bits - w.used_bits() > 33_000, (w.used_bits(), w.room_bits)


def test_without_share_it_is_as_it_was():
    world = _world(False, 57_000)
    assert world.room_bits == world.thing_room == MESSAGE - 57_000
    world.room_bits = None
    assert world.thing_room is None


# --- the session ---------------------------------------------------------------------------------------------------------
def _open_and_empty(g, kind: str, seconds: float, holds: dict) -> None:
    """He walks up to a chest nobody opened yet. A big one: F is held for `seconds`, its window shows, and he takes all. A small
    one (0): a tap, and it gives all by itself."""
    s, w = g.server, g.server.world
    bits = sum(t.bits for t in w.things.values())
    print(f"   {len(w.things)} things of {bits} bits; room for things {w.thing_room}, the player's own {g.own()}; largest message {g.largest}")
    number = s.loot.add_box(kind, tuple(a + b for a, b in zip(w.player.position, (900, 0, 0))))
    box = s.loot.boxes[number]
    box.locked = None                                    # its guards are dead
    go_to(g, number)
    before, real = g.bag(), loot.roll_full
    # the dice of the note's run: what it held, once
    loot.roll_full = lambda *_: [{"item": k, "count": n, "extras": {}} for k, n in holds.items()]
    try:
        if seconds:
            g.play(F, seconds=seconds - 0.7)
            assert box.holds is None and s.panels.open is None, "not before its time"
            g.play(F, seconds=1.2)
            g.play(seconds=0.3)
        else:
            tap(g)
    finally:
        loot.roll_full = real
    g.play(seconds=1.5)
    if seconds:
        assert box.holds == holds, (box.holds, holds)
        assert s.panels.open == loot_panel.NAME, (s.panels.open, g.faults.lines[-3:])
        s.panels.feed_click(s.body_entity_id, loot_panel.INSTANCE, loot_panel.P_BOX, loot_panel.LOOT_ALL)
    g.play(seconds=6.0)
    assert box.holds == {}, (box.holds, g.faults.lines[-3:])
    after = g.bag()
    assert all(after.get(k, 0) - before.get(k, 0) == n for k, n in holds.items()), after


def test_bug_60_a_stronghold_chest_opens_after_five_seconds_and_gives_all():
    with Owner(ALTA_WILDLIFE="0") as g:
        s = g.server
        g.full_backpack()
        g.as_in_the_log(own=151_839, things=60_540)      # the log: 61,270 of 61,890 bits, with the chest
        _open_and_empty(g, "poi_main_chest", big_chests.SECONDS, REFUSED)
        for name in ("map", "inventory"):                # and the windows
            assert "is open" in g.say("/window " + name, 1.0)
            g.say("/window " + name, 1.0)
        assert not s.world_errors and not [x for x in g.faults.lines if "room" in x], g.faults.lines
        g.fine("the chest")
        assert not g.unheard(), g.unheard()


def test_bug_61_a_small_chest_gives_its_recipe():
    """23:59:03: the Small Chest kept crafting_recipe_bone_tomahawk."""
    with Owner(ALTA_WILDLIFE="0") as g:
        g.full_backpack()
        g.as_in_the_log(own=151_839, things=60_540)
        _open_and_empty(g, "chest_small", 0, {"crafting_recipe_bone_tomahawk": 1.0})
        assert not g.server.world_errors and not [x for x in g.faults.lines if "room" in x], g.faults.lines
        g.fine("the small chest")
        assert not g.unheard(), g.unheard()


def test_a_loss_of_everything_still_recovers():
    with Owner(ALTA_WILDLIFE="0") as g:
        g.full_backpack()
        g.as_in_the_log(own=151_839, things=60_000)
        g.play(seconds=2.0)
        prod = g.prod
        for one in list(prod.entities.values()):         # everything is due again at once, and for two seconds nothing arrives
            if callable(one.ds_lost):
                one.ds_lost(True)
        g.lose = lambda n: True
        g.server.panels.version += 1
        g.play(seconds=2.0)
        g.lose = lambda n: False
        assert len(g.unheard()) > 40 or prod.scripts.carried, "what was lost is known"      # with that switch hardly any of it goes out again
        due = sum(1 for e in prod.entities.values() if e.ds_data is not None)
        for tenth in range(100):
            g.play(seconds=0.1)
            if not g.unheard():
                break
        print(f"   {due} entities with script data, all told after {(tenth + 1) / 10:.1f} s; largest message {g.largest} bits")
        assert not g.unheard(), g.unheard()
        assert tenth < 30, "within three seconds"
        g.fine("after the loss")


def test_bug_64_animals_come_where_the_player_is():
    """The place of bug 64, nearly two kilometres from the start: 24 animals were born in five minutes there and none was shown."""
    with Owner() as g:
        w = g.server.world
        g.full_backpack()
        g.go(-328730.0, -277437.0, None, 2.0)
        g.as_in_the_log(own=152_867, things=46_670)      # the log: 46,670 of 59,834 bits
        seen = 0
        for _ in range(60):
            w.health.current = 100.0
            g.play(seconds=1.0)
            shown = len(w.life.interest.numbers)
            seen = max(seen, shown)
        near = [d for d, _r in w.life.grid.near(*w.player.position[:2], 15_000.0)]
        print(f"   {len(w.life.grid)} live here, {len(near)} within 150 m, shown {len(w.life.interest.numbers)}, at most {seen}; "
              f"{sum(t.bits for t in w.things.values())} of {w.thing_room} bits")
        assert near and seen >= 3 and len(w.life.interest.numbers) >= len(near) - 1, (seen, len(near))


# --- nobody waits for ever ----------------------------------------------------------------------------------------------
class Always(Once):
    """The body's data while health comes back: due in every message."""

    def data(self, frame):
        self.due = True
        return super().data(frame)


def _with_own(own_bits, items, things=30):
    prod = _share_producer(things)
    body = Always(own_bits)
    prod.entities[3].ds_data, prod.entities[3].ds_lost = body.data, body.lost
    data = {}
    for n in range(items):
        e = P.Entity(entity_id=8000 + n, appear_frame=1)
        e.ds_leader, data[e.entity_id] = 3, Always(3_000)
        e.ds_data, e.ds_lost = data[e.entity_id].data, data[e.entity_id].lost
        prod.add_entity(e)
    for n in sorted(i for i in prod.entities if 100 <= i < 8000):
        data[n] = Once(3_000)
        prod.entities[n].ds_data, prod.entities[n].ds_lost = data[n].data, data[n].lost
    return prod, data


def test_nothing_starves_while_the_body_is_due_in_every_message():
    """MEASURED in the log: 60 messages in a row with the body's data, 169,000 bits each, while health came back. The things'
    script data (a hit, a death, a newcomer) and the last of the carried things have to go out all the same."""
    for own, items in ((40_000, 25), (40_000, 60)):      # the player's own fits one message; it does not
        prod, data = _with_own(own, items)
        bodies, last = 0, {n: 0 for n in data}
        for turn in range(1, 121):
            assert prod.produce_frame_bits(max_bits=MESSAGE).num_bits <= MESSAGE
            assert not prod.failures, prod.failures
            prod.arrived(prod.sent)
            told = {e.entity_id for e in prod.sent.data}
            bodies += 3 in told
            for n in told & set(last):
                last[n] = turn
        things = [n for n in data if n < 8000]
        carried = [n for n in data if n >= 8000]
        assert all(last[n] for n in things), (own, items, [n for n in things if not last[n]])
        assert min(last[n] for n in carried) > 120 - 12, (own, items, sorted(last[n] for n in carried)[:5])
        assert bodies > 100, (bodies, "the body itself hardly ever waits")


if __name__ == "__main__":
    wanted = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not wanted or any(w in name for w in wanted)):
            test()
            print("ok", name)
