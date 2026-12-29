"""Only what changed goes out, nothing is refused as full, and what is urgent goes first (changes.py, producer.py, health.py).

The stand-in game here reads script data as the real one does (READ: 148b065c0, 148b04ec0, 148b07e50, 148c28590): an update with a first
frame is taken only when the one it builds on was unpacked, what is not listed stays, what is listed as not active ends. It loses
messages at random, its answers come late, and what it has is compared with what the server meant after every single message.
Standalone: `python tests/test_changes.py [part of a name]`. No game and no port."""
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader, BitWriter  # noqa: E402
from ds.world import changes, health, loot_panel, producer as P, sim, spawns as S  # noqa: E402
from tests.test_lost_gear import go_to, tap  # noqa: E402
from tests.test_message_room import MESSAGE, REFUSED, Always, Owner  # noqa: E402
from tests.test_move_player import up  # noqa: E402
from tests.test_rejoin import view_call  # noqa: E402
from tests.test_world_changes import _share_producer  # noqa: E402
from tests.test_world_still import Once  # noqa: E402

ALL = {"ALTA_CHANGES_ONLY": "1", "ALTA_CARRIED_CHANGED": "1", "ALTA_NUMBERS_ONCE": "1", "ALTA_OWN_STILL": "1", "ALTA_ROOM_WAITS": "1"}


def with_switches(make, **more):
    old = {k: os.environ.pop(k, None) for k in ALL}
    os.environ.update(more)
    try:
        return make()
    finally:
        for k, v in old.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


# --- the game's side -----------------------------------------------------------------------------------------------------
class Refused(AssertionError):
    pass


class Scripts:
    """One entity's scripts in the game."""

    def __init__(self) -> None:
        self.has, self.frames, self.waiting = {}, [], []

    def take(self, at: int, ds: dict) -> bool:
        """-> was it unpacked? `at`: the message's frame."""
        end = at - ds["frame_offset"]
        base = end - ds["first_offset"] if "first_offset" in ds else 0
        if base > 0 and base - 1 not in self.frames:
            if any(end <= f for f in self.frames):
                raise Refused("older than what it has: dropped")
            self.waiting.append((at, ds))
            return False
        if base <= 0:
            self.has = {}
        for one in ds["instances"]:
            one = dict(one)
            if one.pop("active"):
                self.has[one.pop("id")] = one
            else:
                self.has.pop(one["id"], None)
        self.frames.append(end)
        return True


class GameSide:
    def __init__(self) -> None:
        self.entities: dict[int, Scripts] = {}

    def read(self, bits: BitWriter):
        """-> the entities whose scripts it unpacked from this message."""
        body = P.decode_message(bits.to_bytes(), bits.num_bits).bodies[0]
        told = set()
        for e in body.entities:
            if e.leaving:
                self.entities.pop(e.entity_id, None)
            elif e.ds is not None:
                assert self.entities.setdefault(e.entity_id, Scripts()).take(body.frame_last, e.ds), "it builds on something the game does not have"
                told.add(e.entity_id)
        return told


# --- the server's side: things whose scripts change at random ------------------------------------------------------------
class Changing:
    """Script data that goes out when it changed, and again when it was lost, as the server's own does. The two encoders by turns."""

    def __init__(self, entity: P.Entity, luck: random.Random, other: bool) -> None:
        self.e, self.luck, self.other = entity, luck, other
        self.now = {i: self.fresh() for i in luck.sample(range(1, 400), luck.randint(4, 12))}
        self.due, self.changed, self.asked, self.pulse = True, 0, None, None
        entity.ds_data, entity.ds_lost = self.data, self.lost

    def fresh(self):
        return self.luck.choice((356, 1046, 932, 70_000)), self.luck.choice((8, 40, 200)), self.luck.randrange(256)

    def step(self, frame: int) -> None:
        luck = self.luck
        if luck.random() < 0.6:
            return
        self.due, self.changed = True, frame
        if luck.random() < 0.3:                          # only said again
            return
        for _ in range(luck.randint(1, 3)):
            i = luck.choice(list(self.now) or [7])
            what = luck.random()
            if what < 0.55:
                script, bits, value = self.now.get(i, self.fresh())
                self.now[i] = script, bits, (value + 1) % 3          # few values: it often changes back
            elif what < 0.75:
                self.now.pop(i, None)
            elif what < 0.9:
                self.now[luck.randint(1, 400)] = self.fresh()
            else:
                self.now[i] = self.fresh()               # another script under the same number

    def data(self, frame):
        if not self.due:
            return None
        self.due, self.asked = False, frame
        back = min(max(0, frame - self.changed), 6)
        rows = [(i, script, {"branch_bits": bits, "branch_value": value}) for i, (script, bits, value) in sorted(self.now.items())]
        mode = P.DS_SYNC_SIMULATED
        if self.other:
            return S.encode_ds_data([{"id": i, "script": s, "state": state} for i, s, state in rows], mode, back)
        return P.encode_ds_data(rows, mode, back)

    def lost(self, alone=False):
        self.due = True

    def meant(self) -> dict:
        return {i: {"script": s, "branch_bits": b, "branch_value": v} for i, (s, b, v) in self.now.items()}


def _run(seed: int, turns: int = 500, late: int = 4, loss: float = 0.12, **on) -> tuple:
    """-> (bits, bits of the same with whole records, how many updates were short)."""
    luck = random.Random(seed)
    prod = with_switches(lambda: _share_producer(3), **on)
    game, things, answers, sizes, short = GameSide(), {}, [], [0, 0], 0

    def add(number, leader=0):
        e = P.Entity(entity_id=number, appear_frame=prod.frame_index + 1)
        e.ds_leader = leader
        prod.add_entity(e)
        things[number] = Changing(e, luck, number % 2 == 1)
    body = things[3] = Changing(prod.entities[3], luck, False)
    for n in range(8000, 8006):
        add(n, leader=3)
    for n in (500, 501):
        add(n)
    gone, blackout = {}, 0
    for turn in range(turns):
        for t in list(things.values()):
            t.step(prod.frame_index + 2)
        if body.due:                                     # what goes with the body is due with it (server.with_body)
            for n, t in things.items():
                if n >= 8000:
                    t.due = True
        if turn % 97 == 50:                              # one leaves, and its number comes back as something else
            prod.remove_entity(501)
            things.pop(501, None)
            gone[501] = turn + 12
        for n in [n for n, at in gone.items() if turn >= at and n not in prod.entities]:
            del gone[n]
            add(n)
        whole_before = sum(1 for _ in prod.entities)
        bits = prod.produce_frame_bits(prod.frame_index + 2, max_bits=200_000)
        assert not prod.failures, prod.failures
        sent, meant = prod.sent, {n: t.meant() for n, t in things.items()}
        sizes[0] += bits.num_bits
        short += sum(not u.whole for u in sent.updates.values())
        blackout = 8 if turn % 150 == 100 else max(0, blackout - 1)
        arrives = not blackout and luck.random() > loss
        if arrives:
            for n in game.read(bits):                    # each update brings it to the whole state, whatever was lost before
                assert game.entities[n].has == meant[n], (seed, turn, n, game.entities[n].has, meant[n])
        answers.append((turn + luck.randint(0, late), arrives and luck.random() > 0.02, sent))        # now and then: it arrived, but the answer says lost
        while answers and answers[0][0] <= turn:
            _, ok, one = answers.pop(0)
            (prod.arrived if ok else prod.lost)(one)
        assert whole_before
    for _ in range(12):                                  # quiet: all is answered, all arrives
        bits = prod.produce_frame_bits(prod.frame_index + 2, max_bits=200_000)
        game.read(bits)
        answers.append((0, True, prod.sent))
        while answers:
            _, ok, one = answers.pop(0)
            (prod.arrived if ok else prod.lost)(one)
    for n, t in things.items():
        assert not t.due and game.entities[n].has == t.meant(), (seed, "at the end", n)
    return sizes[0], short


def test_a_game_that_loses_messages_ends_with_the_same_as_with_whole_records():
    saved = []
    for seed in range(25):
        whole, none = _run(seed)
        changed, short = _run(seed, ALTA_CHANGES_ONLY="1")
        both, _ = _run(seed, ALTA_CHANGES_ONLY="1", ALTA_CARRIED_CHANGED="1")
        assert none == 0 and short > 500, (seed, none, short)
        saved.append((whole, changed, both))
    a, b, c = (sum(row[k] for row in saved) for k in range(3))
    print(f"   25 games of 500 messages, one in eight lost: whole {a}, changes only {b} ({100 * b // a}%), and what is carried left out {c}")
    assert c < b < 0.8 * a


def test_the_carried_things_alone_without_the_new_form():
    for seed in range(25):
        assert _run(seed, ALTA_CARRIED_CHANGED="1")[1] == 0


def test_the_stand_in_game_finds_a_wrong_server():
    """The check itself: a server that compares with the newest update only, or builds on one that is not confirmed, is caught."""
    def newest(self, entity, bound, ds, frame, real=changes.Told.shorten):
        rows = self._sent.get(entity)
        if rows:
            self._sent[entity] = [u for u in rows if u.known][-1:] + rows[-1:] if any(u.known for u in rows) else rows
        return real(self, entity, bound, ds, frame)

    def any_one(self, entity, rows):
        return rows[-1] if rows and entity not in self._gone else None
    for name, wrong in (("shorten", newest), ("_base", any_one)):
        right = getattr(changes.Told, name)
        setattr(changes.Told, name, wrong)
        caught = 0
        try:
            for seed in range(12):
                try:
                    _run(seed, ALTA_CHANGES_ONLY="1")
                except AssertionError:
                    caught += 1
        finally:
            setattr(changes.Told, name, right)
        print(f"   {name}: caught in {caught} of 12 games")
        assert caught, name


def test_the_short_form_bit_by_bit():
    """What the game reads, in its order: header with a first frame, one changed script, one ended, the record of the frame."""
    told = with_switches(changes.Told, ALTA_CHANGES_ONLY="1")
    rows = [(5, 356, {"branch_bits": 40, "branch_value": 3}), (9, 932), (12, 1046)]
    first = told.shorten(7, False, P.encode_ds_data(rows, 2, 1), 100)
    assert "first_offset" not in P.decode_ds_data(_after(first))
    told.arrived({7: told.note(7, first)})
    assert told.shorten(7, False, P.encode_ds_data(rows, 2, 0), 120) is not None
    second = told.shorten(7, False, P.encode_ds_data([(5, 356, {"branch_bits": 40, "branch_value": 4}), (9, 932)], 2, 0), 150)
    assert second.num_bits < first.num_bits
    got = P.decode_ds_data(_after(second))
    assert got["first_offset"] == 150 - (99 + 1) and got["acked_offset"] == 1, "the first frame is the one after the update it builds on (100 - 1)"
    assert [(i["id"], i["active"], i.get("branch_value")) for i in got["instances"]] == [(5, True, 4), (12, False, None)]
    settled = with_switches(changes.Told, ALTA_CHANGES_ONLY="1")
    settled.note(7, settled.shorten(7, False, P.encode_ds_data(rows, 2, 0), 100))
    again = settled.shorten(7, False, P.encode_ds_data(rows, 2, 0), 150)
    assert "first_offset" not in P.decode_ds_data(_after(again)), "nothing is confirmed: whole"
    settled.arrived({7: settled.note(7, again)})
    assert "first_offset" in P.decode_ds_data(_after(settled.shorten(7, False, P.encode_ds_data(rows, 2, 0), 160)))
    assert "first_offset" not in P.decode_ds_data(_after(settled.shorten(7, False, P.encode_ds_data(rows, 2, 10), 160))), "the same date again"
    assert "first_offset" not in P.decode_ds_data(_after(settled.shorten(7, False, P.encode_ds_data(rows, 1, 0), 160))), "another mode"
    assert "first_offset" not in P.decode_ds_data(_after(settled.shorten(7, False, P.encode_ds_data(rows, 2, 0), 150 + 3_000))), "now and then whole"


def _after(ds: BitWriter) -> BitReader:
    r = BitReader(ds.to_bytes(), ds.num_bits)
    assert r.read_bit() == 1
    return r


def test_a_shot_is_never_taken_for_the_same_as_before():
    told = with_switches(changes.Told, **ALL)
    shot = [{"id": 5, "script": 356, "actions": (2, (0,))}, {"id": 6, "script": 932}]
    told.arrived({7: told.note(7, told.shorten(7, True, S.encode_ds_data(shot, 2, 0), 100))})
    listed, real = [], changes.encode
    changes.encode = lambda mode, offset, end, base, rows, ended: listed.append([i for i, _ in rows]) or real(mode, offset, end, base, rows, ended)
    try:
        assert told.shorten(7, True, S.encode_ds_data(shot, 2, 0), 110) is not None
    finally:
        changes.encode = real
    assert listed == [[5]], listed


# --- the plain savings ---------------------------------------------------------------------------------------------------
def test_returning_health_is_told_four_times_a_second_and_a_hit_at_once():
    os.environ.pop("ALTA_HEAL_EVERY", None)
    h = health.PlayerHealth()
    h.current = 50.0
    told, frame, sent = [h.version, h.rises, 0], 0, []
    h.heal(0.5)
    assert not h.waits(tuple(told[:2]), 0), "not set: every step, as before"
    os.environ["ALTA_HEAL_EVERY"] = "0.25"
    try:
        _health(h, told, frame, sent)
        os.environ["ALTA_HEAL_EVERY"] = "0"
        h.heal(0.5)
        assert not h.waits(tuple(told[:2]), 0), "0: as before"
    finally:
        del os.environ["ALTA_HEAL_EVERY"]


def _health(h, told, frame, sent):

    def look():
        if h.version != told[0] and not h.waits(tuple(told[:2]), frame - told[2]):
            told[:] = h.version, h.rises, frame
            sent.append((frame, h.current))
    while h.current < h.maximum:
        frame += 2
        h.heal(0.5)
        look()
    assert sent[-1][1] == h.maximum and sent[-1][0] == frame, "full: at once"
    assert len(sent) <= frame / 62.5 * 4 + 2, len(sent)
    assert max(b[0] - a[0] for a, b in zip(sent, sent[1:])) <= 17
    h.current = 60.0
    h.heal(0.5)
    look()
    frame += 2
    h.heal(0.5)
    look()
    waiting = len(sent)
    h.damage(5.0, "the test")
    look()
    assert len(sent) == waiting + 1 and sent[-1] == (frame, h.current), "a hit: at once"
    frame += 1
    h.heal(0.5)
    look()
    assert len(sent) == waiting + 1
    frame += 16
    look()
    assert len(sent) == waiting + 2 and sent[-1][1] == h.current, "nothing is forgotten when it stops before it is full"


def test_the_numbers_go_until_they_are_confirmed_and_with_all_script_data():
    P.ANNOUNCED[26_998] = 12345
    prod = with_switches(lambda: _share_producer(1), ALTA_NUMBERS_ONCE="1")

    def say(arrives=True):
        prod.produce_frame_bits(max_bits=200_000)
        (prod.arrived if arrives else prod.lost)(prod.sent)
    say(False)
    say()
    assert prod.sent.numbers == P.ANNOUNCED, "lost: again"
    say()
    assert not prod.sent.numbers
    thing = Once(100)
    prod.entities[100].ds_data, prod.entities[100].ds_lost = thing.data, thing.lost
    say()
    assert prod.sent.data and prod.sent.numbers == P.ANNOUNCED, "with script data all of them"
    say()
    assert not prod.sent.numbers
    number = 26_999
    assert number not in P.ANNOUNCED
    P.ANNOUNCED[number] = "a text"
    try:
        say()
        assert list(prod.sent.numbers) == [number], "a new one alone"
    finally:
        del P.ANNOUNCED[number], P.ANNOUNCED[26_998]


# --- nothing is refused, the urgent goes first ---------------------------------------------------------------------------
def test_what_does_not_fit_waits_and_the_urgent_goes_first():
    prod = with_switches(lambda: _share_producer(300, far=lambda n: 1_000.0 + 50.0 * (n * 37 % 300)), ALTA_ROOM_WAITS="1")
    data = {n: Once(3_000) for n in range(100, 400)}                 # 1.1 million bits: six whole messages
    for n, d in data.items():
        prod.entities[n].ds_data, prod.entities[n].ds_lost = d.data, d.lost
    body = Always(20_000)
    prod.entities[3].ds_data, prod.entities[3].ds_lost = body.data, body.lost
    first, bodies = {}, []
    for turn in range(40):
        if turn == 4:                                    # a window opens in the middle of it
            e = P.Entity(entity_id=9_000, appear_frame=1)
            window = Once(9_000)
            e.ds_data, e.ds_lost = window.data, window.lost
            prod.add_entity(e)
        assert prod.produce_frame_bits(max_bits=MESSAGE).num_bits <= MESSAGE and not prod.failures, prod.failures
        for e in prod.sent.data:
            first.setdefault(e.entity_id, turn)
        bodies.append(any(e.entity_id == 3 for e in prod.sent.data))
        (prod.lost if turn % 9 == 7 else prod.arrived)(prod.sent)
        if turn == 0:
            told = [e.entity_id for e in prod.sent.data if e.entity_id != 3]
            assert max(prod.entities[n].position[0] for n in told) < min(prod.entities[n].position[0] for n in data if n not in told), "near first"
    assert first[9_000] == 4, "the window goes with the very next message"
    assert set(first) >= set(data) and max(first.values()) < 40, "and all came, in " + str(max(first.values()))
    assert all(any(bodies[n:n + 3]) for n in range(len(bodies) - 3)), "the player's own never waits more than two messages"
    print(f"   300 things of 3,000 bits: all told after {max(first.values()) + 1} messages")


def test_a_loss_slows_the_pace_and_quiet_brings_it_back():
    prod = with_switches(lambda: _share_producer(300), ALTA_ROOM_WAITS="1")
    for n in range(100, 400):
        d = Always(3_000)
        prod.entities[n].ds_data, prod.entities[n].ds_lost = d.data, d.lost
    size = lambda: prod.produce_frame_bits(max_bits=MESSAGE).num_bits                        # noqa: E731
    at_first = size()
    for _ in range(6):
        prod.lost(prod.sent)
        slow = size()
    assert at_first <= P.PACE_MOST + 6_000 and slow <= P.PACE_LEAST + 6_000, (at_first, slow)
    for _ in range(120):
        prod.arrived(prod.sent)
        back = size()
    assert back > at_first - 6_000 and prod.pace == P.PACE_MOST


# --- the whole server ----------------------------------------------------------------------------------------------------
class Reads:
    """Reads the script data of real messages off the wire. Values of variables cannot be decoded without the game's type list, so a script's
    bits are recognised by what the encoders ever wrote for that number; the frame of the message comes from _fit."""

    def __init__(self, owner) -> None:
        self.g, self.known, self.game, self.unpacked, self.short, self.left_out = owner, {}, {}, 0, 0, 0
        owner.told, self.told = self._told, owner.told
        real = changes.scripts_of

        def scripts_of(payload):
            out = real(payload)
            for i, (script, size, bits, once) in out.items():
                self.known.setdefault(i, {}).setdefault(size, set()).add(bits)
            return out
        self.real, changes.scripts_of = real, scripts_of

    def close(self) -> None:
        changes.scripts_of = self.real

    def ds(self, r) -> dict:
        out = {"mode": r.read_bits(2), "frame_offset": P.read_small(r), "instances": []}
        if r.read_bit():
            out["first_offset"] = P.read_small(r)
        P.read_small(r)
        assert not r.read_bit()
        length = P.read_netid(r)
        end, number = r._pos + length, 0
        assert not r.read_bits(2)
        while r.read_bit():
            number += P._read_int_delta(r)
            at = r._pos
            for size in sorted(self.known.get(number, ()), reverse=True):
                if at + size <= end:
                    r._pos = at
                    bits = r.read_bits(size)
                    if bits in self.known[number][size]:
                        out["instances"].append({"id": number, "active": True, "bits": (size, bits)})
                        break
            else:
                r._pos = at
                assert not r.read_bit()
                P.read_netid(r)
                assert not r.read_bits(3 + (out["mode"] == 2)), "not active: nothing more about it"
                out["instances"].append({"id": number, "active": False})
        r._pos = end
        return out

    def _told(self, body) -> None:
        self.told(body)
        for e in body.entities:
            if e.leaving:
                self.game.pop(e.entity_id, None)
            elif e.ds is not None:
                assert self.game.setdefault(e.entity_id, Scripts()).take(body.frame_last, e.ds), (e.entity_id, "builds on what never came")
                self.unpacked += 1
                self.short += "first_offset" in e.ds

    def wrong(self) -> list:
        """Entities whose scripts in the game are not what the server wrote last."""
        out = []
        for n, rows in self.g.prod.scripts._sent.items():
            if n in self.g.prod.entities and rows:
                meant = {i: (size, bits) for i, (_s, size, bits, _o) in rows[-1].scripts.items()}
                has = {i: one["bits"] for i, one in self.game[n].has.items()} if n in self.game else None
                if meant != has:
                    out.append((n, len(meant), has and len(has)))
        return out


def _reading(g):
    import tests.test_world_still as still
    eyes = Reads(g)
    old, still._skip_script_data = still._skip_script_data, eyes.ds
    return eyes, lambda: (setattr(still, "_skip_script_data", old), eyes.close())


def test_the_owners_session_with_everything_on():
    """A full backpack, windows, a chest, hits and returning health, one packet in 23 lost: the game has the scripts the server means."""
    with Owner(ALTA_WILDLIFE="0", **ALL) as g:
        eyes, stop = _reading(g)
        try:
            s, w = g.server, g.server.world
            g.again()                                    # joins anew, so that all of it was read
            g.game.call(*view_call(*up(w.player.position)))
            g.play(seconds=1.0)
            g.full_backpack()
            assert not eyes.wrong(), eyes.wrong()[:4]
            lossy = lambda n: n % 23 == 0                # noqa: E731
            box = s.loot.add_box("poi_main_chest", tuple(a + b for a, b in zip(w.player.position, (900, 0, 0))))
            s.loot.boxes[box].locked, s.loot.boxes[box].holds = None, dict(REFUSED)
            go_to(g, box)
            tap(g)
            g.play(seconds=1.5)
            assert s.panels.open == loot_panel.NAME, (s.panels.open, g.faults.lines[-3:])
            s.panels.feed_click(s.body_entity_id, loot_panel.INSTANCE, loot_panel.P_BOX, loot_panel.LOOT_ALL)
            for part in range(4):
                g.lose = lossy
                g.say("/window " + ("map", "inventory")[part % 2], 0.6)
                w.health.damage(30.0, "the test")
                g.play(seconds=1.5)
                g.say("/window " + ("map", "inventory")[part % 2], 0.6)
                w.add_thing(S.parse_spawns(f"bandit@{1500 + 300 * part},900", w.player.position)[0])
                g.play(seconds=1.0)
                g.fine(f"part {part}")
                w.health.current = w.health.maximum
                g.play(seconds=1.0)
                assert not eyes.wrong(), (part, eyes.wrong()[:4])
            assert not s.loot.boxes[box].holds if box in s.loot.boxes else True
            unsure = [n for n, rows in g.prod.scripts._sent.items() if rows and not any(u.known and u.scripts == rows[-1].scripts for u in rows)]
            assert not unsure and not g.prod._held and not any(g.prod._waits.values()), (unsure, g.prod._held, g.prod._waits)
            assert not s.world_errors and not [x for x in g.faults.lines if "room" in x], g.faults.lines
            print(f"   {eyes.unpacked} updates read, {eyes.short} of them short, {g.lost} packets lost, largest message {g.largest}")
            assert eyes.short > 40 and g.lost > 10
        finally:
            stop()


def test_a_loss_of_everything_recovers_with_everything_on():
    """Two seconds in which nothing arrives while all of it is due and a set of clothes comes. What is left out afterwards is only what the game confirmed before, bit by bit."""
    with Owner(ALTA_WILDLIFE="0", **ALL) as g:
        eyes, stop = _reading(g)
        try:
            g.again()
            g.game.call(*view_call(*up(g.server.world.player.position)))
            g.play(seconds=1.0)
            prod = g.prod
            for one in list(prod.entities.values()):
                if callable(one.ds_lost):
                    one.ds_lost(True)
            g.lose = lambda n: True
            g.say("/kit clothes", 2.0)
            g.lose = lambda n: False
            missing = len(eyes.wrong())
            assert missing > 10, missing
            for tenth in range(30):
                g.play(seconds=0.1)
                if not eyes.wrong() and not prod._held and not any(prod._waits.values()):
                    break
            assert not eyes.wrong(), eyes.wrong()[:4]
            unsure = [n for n, rows in prod.scripts._sent.items() if rows and not any(u.known and u.scripts == rows[-1].scripts for u in rows)]
            assert not unsure and tenth < 29, (unsure, tenth)
            print(f"   {missing} entities behind; the game has all of it after {(tenth + 1) / 10:.1f} s")
            g.fine("after the loss")
        finally:
            stop()


def test_a_helper_that_stays_where_it_is_is_quiet():
    """The lamp on the hat, the flames on the body, the sound of a thrown thing: a new date only when they moved."""
    old = os.environ.pop("ALTA_OWN_STILL", None)
    try:
        for on in (False, True):
            if on:
                os.environ["ALTA_OWN_STILL"] = "1"
            e, dates = P.Entity(entity_id=5, appear_frame=1), []
            for frame in range(10, 700):
                place = (100.0 * (frame >= 400), 0.0, 0.0), (0.0, 0.0, 0.0)
                dates.append(frame - P.record_moved(e, place, frame))
                assert (e.position, e.rotation) == place
            assert dates[390] == 400, "it moved: at once"
            assert len(set(dates[130:380])) == (1 if on else 250) and len(set(dates[520:])) == (1 if on else 170), "then the same date"
    finally:
        os.environ.pop("ALTA_OWN_STILL", None)
        if old is not None:
            os.environ["ALTA_OWN_STILL"] = old


def test_what_stands_still_does_not_keep_the_animals_away():
    """The arithmetic: 250 walls, then as many people as one message holds."""
    from types import SimpleNamespace as Row
    for waits in (False, True):
        world = sim.Simulation(P.WorldStateProducer())
        world.producer.share, world.producer.waits = True, waits
        world.set_room(MESSAGE, 60_000)
        near = world.near_room
        assert world.free_for_life() == near
        world.things.update({n: Row(bits=730, moves=False) for n in range(250)})
        assert world.free_for_life() == (near if waits else near - 250 * 730)
        world.things.update({n: Row(bits=1_030, moves=True) for n in range(300, 340)})
        assert world.free_for_life() == near - 40 * 1_030 - (0 if waits else 250 * 730)
        assert world.free_for_life(range(300, 340)) == near - (0 if waits else 250 * 730), "those make way"
        world.things.update({n: Row(bits=730, moves=False) for n in range(400, 400 + (world.thing_room - world.used_bits()) // 730)})
        assert world.free_for_life() < 730, "but there is an end to the whole world"
    world.room_bits = None
    assert world.free_for_life() == float("inf")


def test_animals_come_beside_a_large_ranch():
    """The place of bug 64 with 250 more things that stand still: until 28 December 2026 "no room for even one animal"."""
    with Owner(**ALL) as g:
        s, w = g.server, g.server.world
        g.full_backpack()
        g.go(-328730.0, -277437.0, None, 2.0)
        for n in range(250):
            w.add_thing(S.parse_spawns(f"stone@{900 + 130 * (n % 25)},{300 + 130 * (n // 25)}", w.player.position)[0])
        assert w.used_bits(wild=False) > w.near_room, "by the old count there is none left"
        seen = 0
        for _ in range(40):
            w.health.current = w.health.maximum
            g.play(seconds=1.0)
            seen = max(seen, len(w.life.interest.numbers))
            if seen >= 3:
                break
        near = [d for d, _r in w.life.grid.near(*w.player.position[:2], 15_000.0)]
        print(f"   {len(w.things)} things of {w.used_bits()} bits, {len(near)} animals within 150 m, {seen} shown")
        assert seen >= 3 and len(w.life.interest.numbers) >= len(near) - 1, (seen, len(near))
        assert not s.world_errors, s.world_errors
        g.fine("animals beside 250 stones")


def test_far_more_things_than_a_message_holds():
    """Nothing says "full": 500 things around, and the player's own still goes out at once."""
    with Owner(ALTA_WILDLIFE="0", **ALL) as g:
        s, w = g.server, g.server.world
        for n in range(500):
            w.add_thing(S.parse_spawns(f"stone@{900 + 130 * (n % 25)},{300 + 130 * (n // 25)}", w.player.position)[0])
        t = time.perf_counter()
        g.play(seconds=6.0)
        took = (time.perf_counter() - t) / 180
        assert not g.unheard(), len(g.unheard())
        assert w.used_bits() > MESSAGE and w.used_bits() < w.thing_room, (w.used_bits(), w.thing_room)
        assert not s.world_errors, g.faults.lines
        g.fine("500 stones")
        g.play(seconds=1.0)
        print(f"   {len(w.things)} things of {w.used_bits()} bits; {1000 * took:.1f} ms a message; standing {g.bits} bits; largest {g.largest}")


if __name__ == "__main__":
    wanted = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not wanted or any(w in name for w in wanted)):
            test()
            print("ok", name)
