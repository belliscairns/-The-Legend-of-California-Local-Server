"""Smaller world messages (ALTA_WORLD_SKIP=still, ALTA_WORLD_SHARE=1) in the whole server with every line of the start file.

The stand-in game here has eyes: it reads each world message off the wire, loses packets when told to, and keeps what it was told
of every entity, as the real one does (READ 148c28590: it forgets one only at its Leaving record). `Eyes.wrong()` compares that
with what the server's records say now, so a thing that would stand still on the screen, stay after it is gone, or be missing
is named. Standalone: `python tests/test_world_still.py [part of a name]`. No game and no port."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.server import DSProtocol, world_packets  # noqa: E402
from ds.unreal import bunch  # noqa: E402
from ds.unreal.bitio import BitReader  # noqa: E402
from ds.world import producer as P, spawns as S  # noqa: E402
from tests.test_clicks import frame_number, message  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_lost_gear import go_to, tap, wake  # noqa: E402
from tests.test_move_player import up  # noqa: E402
from tests.test_rejoin import Game, prod_of, view_call  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402
from tests.test_world_changes import _listed, _share_producer, _skip_producer, _skip_script_data  # noqa: E402

# test_world_changes.py makes the messages small when it is loaded; here they are as large as the start file has them.
DSProtocol.WORLD_MESSAGE_BITS_MAX = bunch.SPLIT_PIECE_BITS * world_packets(switches().get("ALTA_WORLD_PACKETS"))
STILL, SHARE = {"ALTA_WORLD_SKIP": "still"}, {"ALTA_WORLD_SHARE": "1"}
F = 25
# Where the chest of a visit stands, from the start: (forward, to the right) in units. Until 28 December 2026 it stood 9 m in front
# of the start, and he stood 10 m in front of the four bandits of the test things (ds/normal_start.py TEST_THINGS: 17 m ahead,
# looking at the start). MEASURED offline that day, 12 visits with the merged code of swarm 17: they saw him 6.3 s after he came
# to the chest (their 10 s of peace were over) and shot him down 2.2 to 4.9 s later in every one of them, and the server then
# shut the window, which is right (READ loot_window.LootWindow.there: nobody loots who is down; tests/test_loot_window.py has
# that on purpose). The second look into the chest comes 9.3 s after he came: whoever fell before that failed the visit, by the
# bandits' dice alone. With the bandits' code of before swarm 17 that was 2 of 48 visits, since then 5 of 30: a bandit now
# notices who stands before him in a quarter of a second and not in half of one (READ bandit_fight.STRAIGHT, the game's
# AcquireTargetScalar 2; with 1.0 put back in memory they saw him at 6.57 s again, as before).
# So the chest stands where they do not see him, 35 m to the left of the start. MEASURED there, 4 visits that stayed 23 s and
# 8 whole visits: no bandit fought and no shot fell; the nearest was 38 to 40 m away when the 4 ended, and a calm bandit sees
# 30 m (READ bandits.SEES_CALM). `_left_alone` says so if that changes one day. The z is the start's, as it always was.
CHEST = -500.0, -3500.0


def _number(bits) -> int:
    return sum(b << n for n, b in enumerate(bits))


class Eyes(Started):
    """The whole server and a game that looks. `lose(n)`: is the n-th packet lost on the way?"""

    def __init__(self, **more):
        super().__init__(**{**switches(), **more})
        self.lose, self.packets, self.lost, self.has, self.records = (lambda n: False), 0, 0, {}, {}
        self.parts, self.bits, self.skipped = bunch.PartialAssembler(), 0, 0

    def __enter__(self):
        self.real = P.WorldStateProducer._fit
        eyes = self

        def fit(prod, entities, frame, room):
            records, build = {}, prod.build_record

            def keep(ent, at):
                records[ent.entity_id] = ent, build(ent, at), at
                return records[ent.entity_id][1]
            prod.build_record = keep
            try:
                out = eyes.real(prod, entities, frame, room)
            finally:
                del prod.build_record
            eyes.records, eyes.skipped = records, len(prod.skipped)
            return out
        P.WorldStateProducer._fit = fit
        try:
            return super().__enter__()
        except BaseException:
            P.WorldStateProducer._fit = self.real
            raise

    def __exit__(self, *_):
        P.WorldStateProducer._fit = self.real
        super().__exit__(*_)

    prod = property(lambda self: prod_of(self.server, self.game))

    def listen(self) -> None:
        sent = self.server.transport.sent
        new = [data for data, addr in sent if addr == self.game.addr]
        sent.clear()
        self.bits = 8 * sum(map(len, new))
        old, P.decode_ds_data = P.decode_ds_data, _skip_script_data
        try:
            for data in new:
                self.packets += 1
                if self.game.hs.parse(data) is not None:
                    continue
                if self.lose(self.packets):
                    self.lost, self.parts = self.lost + 1, bunch.PartialAssembler()
                    continue
                p = self.game.codec.unwrap_packet(data)
                for piece in bunch.decode_bunches_ex(BitReader(p.payload, p.payload_bits)):
                    b = self.parts.add(piece)
                    if b and b["channel"] == 3:
                        r = BitReader(b["payload"], b["bits"])
                        assert r.read_bit() == 1
                        n = b["bits"] - 1
                        self.told(P.decode_message(r.read_bits(n).to_bytes((n + 7) // 8, "little"), n).bodies[0])
        finally:
            P.decode_ds_data = old

    def told(self, body) -> None:
        for e in body.entities:
            if e.leaving:
                self.has.pop(e.entity_id, None)
                continue
            mine = self.has.setdefault(e.entity_id, {})
            if e.desire is not None:
                mine[0] = body.frame_last - e.desire_frame_offset
            if e.movement_bits is not None:
                mine[1] = body.frame_last - e.movement_frame_offset, _number(e.movement_bits)
            if e.grid_bits is not None:
                mine[2] = body.frame_last - e.grid_frame_offset, _number(e.grid_bits)

    def play(self, *buttons, shots=(), seconds=0.4):
        left = []
        for _ in range(round(seconds * 30)):
            self.clock.now += 1 / 30
            left = [s for n, s in shots if n > self.prod.oneshot_ack]
            self.game.say(*message(frame_number(self.server), buttons, left), channel=3, name="AltaNetwork", index=None, reliable=False)
            self.server.send_world_heartbeats()
            self.listen()
        return left

    def wrong(self) -> list:
        """What the game has otherwise than the server means it, after the newest message."""
        prod = self.prod
        out = [(i, "still there") for i in self.has if i not in prod.entities]
        for i, (ent, record, frame) in self.records.items():
            if ent.leaving or i in prod.waited:
                continue
            said, has = prod._dated(ent, record, frame), self.has.get(i)
            if has is None:
                out.append((i, "never told", ent.archetype))
                continue
            for bucket, *rest in (said or ())[1:]:
                mine = has.get(bucket)
                if bucket == 0 and mine != rest[0] or bucket and rest[0] is not None and mine != (rest[0], rest[2]):
                    out.append((i, ("recipe", "place", "plants")[bucket], ent.archetype, mine, rest[0]))
        return out

    def fine(self, what: str) -> None:
        self.lose = lambda n: False
        self.play(seconds=2.0)
        assert not self.wrong(), (what, self.wrong()[:5])
        assert not self.server.world_errors, (what, self.faults.lines)

    def go(self, x, y, z=None, seconds=1.0) -> None:
        from tests.test_camps import LAND
        w = self.server.world
        for _ in range(max(1, round(seconds))):
            w.health.current = 100.0
            w.player_moved((x, y, LAND(x, y) if z is None else z))
            self.play(seconds=1.0)

    def again(self) -> None:
        """He leaves and comes back into the kept world: a new game, which knows nothing."""
        self.game.leave()
        self.has.clear()
        self.server.transport.sent.clear()
        self.game, self.parts = Game(self.server, self.game.addr[1] + 1), bunch.PartialAssembler()
        self.game.join()
        self.play(seconds=3.0)


def _left_alone(g) -> None:
    """At the chest nobody fights him (see CHEST): else whether its window is still open is a matter of the bandits' dice."""
    fights = sorted(m.thing.number for m in g.server.combat.bandits.minds.values() if m.alert)
    assert not fights and not g.server.health.down, (
        f"the visit's chest stands where bandits fight him (entities {fights}, he is down: {g.server.health.down}): put CHEST elsewhere")


def _a_visit(**more) -> tuple:
    """A settlement, a door, things that come and go, a kill, a death with its box, far away and back, a rejoin: every packet
    but one in 37 arrives while something happens. -> (whole bits, sent bits) of the last message at the settlement."""
    from ds.world import loot_panel, outposts, plant_gone
    with Eyes(**more) as g:
        s, w = g.server, g.server.world
        g.game.call(*view_call(*up(w.player.position)))  # the game says where it is: then the server can move it
        g.fine("the join")
        lossy = lambda n: n % 37 == 0                   # noqa: E731
        g.lose = lossy
        g.lose = lossy
        x, y, z = w.player.position                      # the game's own loot window: four things of its own come and go again
        box = s.loot.add_box("chest_hideout_stash", (x + CHEST[0], y + CHEST[1], z))
        g.play(seconds=0.5)
        go_to(g, box)
        for _ in range(2):
            g.lose = lossy
            tap(g)
            g.play(seconds=2.0)
            _left_alone(g)
            assert s.panels.open == loot_panel.NAME and any(n in w.producer.entities for n in loot_panel.NUMBERS), s.panels.open
            g.fine("the loot window")
            s.panels.feed_click(s.body_entity_id, loot_panel.INSTANCE, loot_panel.P_BOX, loot_panel.CLOSE)
            g.fine("the loot window is shut")
        g.lose = lossy
        town = outposts.of(w).nearest(*w.start[:2])
        g.go(*town.at[:2], town.at[2], 5.0)
        g.fine("the settlement")
        size = sum(r.num_bits for _, r, _ in g.records.values()), g.bits

        doors = [d for row in w.doors.rows.values() for d in row if d.number is not None]
        if doors:
            for _ in range(2):                           # it swings open, and shut again
                g.lose = lossy
                w.doors.use(doors[0])
                g.play(seconds=1.0)
                g.fine("a door")
        assert doors, "the settlement has doors"
        part = s.gather.gone                             # harvested plants: one thing says a list, then another one
        grids = plant_gone.load() if part is not None else None
        if grids is None:
            print("   no grids of plants beside this server: that part is left out")
        else:
            row = next(n for n, one in enumerate(grids.rows) if one[2] > 3)
            whole_list = grids.rows[row][3]
            for bits in (whole_list & ~1, whole_list & ~3, whole_list):
                g.lose = lossy
                part._tell(row, grids.rows[row], bits, part.made.get(row), grids.spots[row])
                g.play(seconds=1.0)
                g.fine("harvested plants")
                assert g.has[part.made[row][0].entity_id][2][0] == part.made[row][0].moved_frame
        for _ in range(3):                               # comes, is moved, goes, and another comes with much the same to say
            g.lose = lossy
            thing = w.add_thing(S.parse_spawns("barrel+@300,0", w.player.position)[0])
            g.play(seconds=0.3)
            w.move_thing(thing.number, (thing.place[0] + 50.0, *thing.place[1:]), yaw=30.0)
            g.play(seconds=0.2)
            w.move_thing(thing.number, (thing.place[0] - 50.0, *thing.place[1:]), yaw=0.0)
            g.play(seconds=0.3)
            w.remove_thing(thing.number)
            g.play(seconds=0.1)
        g.fine("barrels")
        g.lose = lossy
        said = g.say("/spawn bandit")
        g.say("/kill all")
        g.play(seconds=4.0)
        g.fine("a dead bandit " + said)
        g.lose = lossy
        downed = s.health.downed
        if not s.health.down:                            # the people of the place may have been quicker
            g.say("/kill")
        if downed.phase == "bleeding":
            downed.die(downed.clock(), "the test")
        assert downed.phase == "dead"
        g.play(seconds=2.0)
        wake(g)
        g.fine("his own death and the box")
        there = w.player.position
        g.lose = lossy
        g.go(there[0] + 60_000.0, there[1], None, 3.0)
        g.fine("far away")
        g.lose = lossy
        g.go(*there, 4.0)
        g.fine("back again")
        g.again()
        g.fine("the rejoin")
        if doors and doors[0].number is not None:
            w.doors.use(doors[0])
            g.fine("a door after the rejoin")
        assert g.lost > 20, g.lost
    return size


def test_the_eyes_see_what_is_wrong():
    """The check itself: a record that is held back, and a goodbye that is not said, are found."""
    with Eyes(ALTA_WILDLIFE="0", **STILL) as g:
        g.fine("the join")
        w = g.server.world
        number = w.add_thing(S.parse_spawns("barrel@300,0", w.player.position)[0]).number
        g.play(seconds=0.5)
        g.has[number][1] = (1, 0)
        assert [x[:2] for x in g.wrong()] == [(number, "place")], g.wrong()
        g.has[4711] = {}
        assert (4711, "still there") in g.wrong()


def test_still_a_whole_visit():
    whole, sent = _a_visit(**STILL)
    print(f"   a settlement: {whole} bits of records, {sent} bits sent")
    assert sent < 0.8 * whole


def test_share_a_whole_visit():
    whole, sent = _a_visit(**SHARE)
    print(f"   a settlement: {whole} bits of records, {sent} bits sent")
    assert sent < 0.8 * whole


def test_off_the_eyes_find_nothing_either():
    whole, sent = _a_visit()
    assert sent > whole, "without the switches everything is in every message"


# --- the repairs of 25 December 2026 -------------------------------------------------------------------------------------
class Once:
    """Script data that goes out once, and again when it is lost."""

    def __init__(self, bits):
        self.bits, self.due, self.got = bits, True, False

    def data(self, frame):
        if not self.due:
            return None
        self.due = False
        w = P.BitWriter()
        w.write_bit(1)
        w.write_bits(0, self.bits)
        return w

    def lost(self, alone=False):
        self.due = True


def test_share_when_everything_is_due_again():
    """MEASURED before the repair: 40 things with script data, their records 19,519 bits together, all of it lost. With
    12,000 bits a message each one was too big and NONE went out any more; with 20,000 no script data ever went out."""
    for limit in (30_000, 20_000, 12_000, 8_000):
        prod = _share_producer(40)
        every = {e.entity_id: Once(400) for e in prod.entities.values() if e.entity_id >= 100}
        for number, one in every.items():
            prod.entities[number].ds_data, prod.entities[number].ds_lost = one.data, one.lost
        sents = []
        for _ in range(60):
            prod.produce_frame_bits(max_bits=limit)
            sents.append(prod.sent)
        for sent in sents:
            prod.lost(sent)
        assert all(one.due for one in every.values())
        for _ in range(40):
            assert prod.produce_frame_bits(max_bits=limit).num_bits <= limit, limit
            assert not prod.failures, prod.failures
            prod.arrived(prod.sent)
            for e in prod.sent.data:
                every[e.entity_id].got = True
        assert all(one.got for one in every.values()), (limit, [n for n, one in every.items() if not one.got])


def test_share_leaves_the_windows_their_room():
    """Some twenty features ask "used_bits() + mine > room_bits?". Things that take turns must not shut the windows."""
    with Eyes(**SHARE) as g:
        w = g.server.world
        message = g.server.WORLD_MESSAGE_BITS_MAX        # all of the player's own and the things: two messages (sim.set_room)
        assert 2 * (w.room_bits - message) <= w.thing_room < w.room_bits < 2 * message, (w.thing_room, w.room_bits, message)
        assert w.used_bits() == sum(thing.bits for thing in w.things.values())
        n = 0
        while w.used_bits() <= w.thing_room - 5_000:     # nearly all there is
            n += 1
            w.add_thing(S.parse_spawns(f"barrel@{400 + 20 * n},{300 * (n % 7)}", w.player.position)[0])
        assert w.room_bits - w.used_bits() > 40_000, "and the windows have theirs"
        g.fine("many barrels")
        from ds.world import red_message
        assert red_message.say("No room?")
        said = g.say("/entities")
        assert "% of the room" in said and "-" not in said.split(";")[-1], said
        print("  ", said)
        try:
            for n in range(400):
                w.add_thing(S.Spawn("barrel", w.player.position))
            raise AssertionError("there is an end to it")
        except ValueError as ex:
            assert "no room" in str(ex)
        g.lose = lambda n: n % 53 == 0
        g.play(seconds=1.0)
        g.fine("full")
        many = len(w.things)
        g.again()                                        # a full world is shown to a game that knows nothing, with losses
        g.lose = lambda n: n % 53 == 0
        g.play(seconds=8.0)
        g.fine("a rejoin into a full world")
        assert len(w.things) > 0.9 * many and not g.prod.waited, (many, len(w.things), len(g.prod.waited))


def test_share_off_the_room_is_as_it_was():
    with Eyes() as g:
        w = g.server.world
        assert w.thing_room == w.room_bits
        assert w.used_bits() == sum(thing.bits for thing in w.things.values())


def test_still_everything_is_said_again_now_and_then():
    """A net under it: what the game confirmed and yet dropped comes back, a few things a message."""
    prod = _skip_producer("still")
    for n in range(103, 110):
        prod.add_entity(S.build_entity(S.Spawn("barrel", (float(n), 2.0, 3.0)), n, appear_frame=1, hold_frames=0))
    _listed(prod)
    quiet = [sorted(_listed(prod)[0]) for _ in range(P.SAY_AGAIN - 1)]
    assert quiet == [[3]] * (P.SAY_AGAIN - 1)
    got = [sorted(_listed(prod)[0]) for _ in range(4)]
    assert got == [[3, 100, 101, 102, 103], [3, 104, 105, 106, 107], [3, 108, 109], [3]], got
    prod = _share_producer(10)
    for n in range(3):
        _listed(prod)
    seen = [set(_listed(prod)[0]) - {3} for _ in range(P.SAY_AGAIN + 3)]
    assert set().union(*seen) == set(range(100, 110)) and max(map(len, seen)) <= P.SAY_AT_ONCE, seen
    prod = _skip_producer("2")
    assert [sorted(_listed(prod)[0]) for _ in range(4)][1::2] == [[3], [3]], "the other mode is as it was"


if __name__ == "__main__":
    wanted = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not wanted or any(w in name for w in wanted)):
            test()
            print("ok", name)
