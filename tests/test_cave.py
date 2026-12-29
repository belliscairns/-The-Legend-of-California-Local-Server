"""The trial cave (ds/world/cave.py, ALTA_CAVE, /cave): the form bit by bit, the command in the whole server with a stand-in for the
game, a refusal, no room, leaving and joining again, the ground's heights, and the switch off. Offline: no game.
Standalone: `python tests/test_cave.py [part of a name]`."""
import hashlib
import os
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader, BitWriter  # noqa: E402
from ds.world import body_report, cave as C, producer as P, script_state, spawns, terrain  # noqa: E402
from tests import support  # noqa: E402
from tests.test_looks import Asker  # noqa: E402
from tests.test_waymarks import Answered  # noqa: E402

WANT = {0, 3, 4, 7, 10}


def caves(g):
    return [e for n, e in g.server.world.producer.entities.items() if n in C.NUMBERS and not e.leaving]


def fine(g):
    bad = [x for x in g.faults.lines if "CAVE" in x or "NOT sent" in x or "failed" in x]
    assert not bad and not g.server.world_errors and not g.server.world.producer.failures, bad


def number(r):
    assert r.read_bits(32) == P.TAG_PRIM and r.read_bit() == 0       # 149e8e580: 0 = 32 raw bits follow
    return struct.unpack("<f", r.read_bits(32).to_bytes(4, "little"))[0]


def type_ref(r):
    """(store, number): 149e8ec10, as tests/test_looks.py reads it."""
    assert r.read_bits(32) == P.TAG_DSTC
    if r.read_bit():
        assert r.read_bit() and r.read_bit()
        store = 0
    else:
        assert not r.read_bit()
        store = r.read_bit()
    wide = r.read_bit()
    assert not (wide and r.read_bit()) and not r.read_bit()
    return store, r.read_bits(16 if wide else 8)


def assets(r, q, count_only=False):
    from ds.world.inventory import TAG_ARR
    assert q.ask() and r.read_bits(32) == TAG_ARR and r.read_bit() == 0 and r.read_bit() == 0      # length: small, plus
    n = r.read_bits(4)
    assert not q.ask()                                       # nothing compared from the far end
    return n if count_only else [asset(r, q) for _ in range(n)]


def asset(r, q):
    assert q.ask() and q.ask() and r.read_bits(32) == P.TAG_DSAS
    return P.read_netid(r)


def read(state):
    """The game's walk over the variables of script 1785, written apart from the writer: {member: value}."""
    w = BitWriter()
    P.write_variable_scope(w, state["var_type"], state["var_members"], values=script_state.fitting_values(state, C.MINE))
    r, out = BitReader(w.to_bytes(), w.num_bits), {}
    q = Asker(r)
    assert r.read_bit() and q.ask() and q.ask() and q.ask() and q.ask() and type_ref(r) == (0, C.MINE_TYPE)
    for i in range(state["var_members"]):
        if not q.ask():
            continue
        if i == 0:
            assert q.ask()                                   # Location, then its three numbers
            out[i] = tuple(number(r) if q.ask() else 0.0 for _ in range(3))
            assert not any(q.ask() for _ in range(4))        # Rotation, Socket, Parent, bWorldSpaceRotation
        elif i == 3:
            out[i] = assets(r, q)
        elif i == 4:
            n, rows = assets(r, q, True), []
            for _ in range(n):
                assert q.ask() and q.ask() and q.ask()       # the element, its Data, its type
                kind = type_ref(r)
                rows.append((kind, asset(r, q)))
                assert not any(q.ask() for _ in range(3))    # Count, BonusChanceAsset, Payloads
            out[i] = rows
        elif i == 7:
            out[i] = tuple(number(r) if q.ask() else 0.0 for _ in range(3))
        else:
            out[i] = number(r)
    assert q.ask() and r._pos == w.num_bits, (r._pos, w.num_bits)
    return out


def test_the_form_is_the_games():
    with Answered(ALTA_CAVE="1") as g:
        assert C.misfit() == ""
        cave = C.Cave(g.server.world, 3, "rooms", (-282000.5, 1500.25, 250.0), 240.5)
        rows = cave.scripts()
        assert [i["script"] for i in rows] == [1656, 137, 159, 1785]
        state = rows[3]["state"]
        assert set(state["var_values"]) == WANT == set(script_state.fitting_values(state, C.MINE)), "each fits its recorded kind"
        assert read(state) == {0: (-282000.5, 1500.25, 250.0), 3: [1561, 2060], 4: [((1, 289), 4898)], 7: (3.0, 3.0, 3.0), 10: 240.5}
        assert state["branch_value"] == 0b01101 and state["branch_value"] & ~0x3F731FF == 0, "only bits of the recorded Remote mask"
        assert not state["branch_value"] & (1 << 1 | 1 << 4 | 1 << 5), "no component without a record, no outcome of the mine state"
        cave.step = "form"
        assert cave.scripts()[3]["state"]["branch_value"] == 0
        # the first three are the outposts' mark, bit for bit
        from ds.world import outpost_marks as M
        from types import SimpleNamespace
        marks = SimpleNamespace(on=frozenset(("marks",)), body=3, _outposts=lambda: SimpleNamespace(kinds={}))
        seen = M.Marks.mark_scripts(marks, SimpleNamespace(kind="", name=""))
        assert spawns.encode_ds_data(rows[:3], 0).to_bytes() == spawns.encode_ds_data(seen, 0).to_bytes()


def test_another_layout_is_refused():
    with Answered(ALTA_CAVE="1") as g:
        kinds, C.MINE_KINDS = C.MINE_KINDS, C.MINE_KINDS[:-1]
        try:
            assert "layout" in g.say("/cave rooms") and not caves(g)
        finally:
            C.MINE_KINDS = kinds
        was = C.ASSETS[4898]
        C.ASSETS[4898] = "MineralPlacements/AMDT_Test"
        try:
            assert "is not number 4898" in g.say("/cave rooms") and not caves(g)
        finally:
            C.ASSETS[4898] = was


def test_the_command():
    with Answered(ALTA_CAVE="1") as g:
        g.play(seconds=1.0)
        w = g.server.world
        assert not caves(g), "nothing before the command"
        room = w.room_bits
        assert g.say("/cave") == "There is no cave." == g.say("/cave off") and "say /cave form" in g.say("/cave deep")
        for step in ("form", "rooms"):
            said = g.say(f"/cave {step}", 1.0)
            assert said.startswith(f"A trial cave ({step}) is sent"), said
            [e] = caves(g)
            assert set(C.NUMBERS) <= w._numbers, "no thing of the world gets a cave's number"
            assert e.entity_id in w.producer._shown and w.room_bits == room - C.ROOM
            assert abs(e.position[2] - terrain.land().at(*e.position[:2])) < 0.01 and C.standing(w).top <= e.position[2]
            assert "already" in g.say("/cave rooms") and len(caves(g)) == 1
            assert "entrance at" in g.say("/cave")
            assert g.say("/cave off", 1.0) == "The cave is taken away." and not caves(g) and w.room_bits == room
        assert len(w.producer.cave_numbers) == 2, "a number is used once in a join"
        fine(g)


def test_what_it_costs():
    """In real messages of the server: what a cave adds to one that brings it, and to those after it."""
    sizes = []
    with Answered(ALTA_CAVE="1") as g:
        cave = C.Cave(g.server.world, 3, "rooms", (-282000.5, 101500.25, 1250.7), 1240.5)
        for with_it in (False, True):
            p = P.WorldStateProducer()
            for _ in range(3):
                p.produce_frame_bits()
            if with_it:
                p.add_entity(cave.entity(C.NUMBERS[0], p.frame_index + 1))
            sizes.append([p.produce_frame_bits().num_bits for _ in range(40)])
        more = [b - a for a, b in zip(*sizes)]
        print(f"the message that brings it: {max(more)} bits more; the last of 40: {more[-1]}, the least {min(more)}, the usual {sorted(more)[20]}")
        assert max(more) <= C.FIRST and sorted(more)[36] <= C.ROOM


def test_no_room():
    with Answered(ALTA_CAVE="1") as g:
        w = g.server.world
        w.room_bits = w.used_bits() + C.FIRST - 1
        left = w.room_bits
        assert "no room" in g.say("/cave rooms") and not caves(g) and w.room_bits == left
        fine(g)


def test_a_new_join_has_none():
    with Answered(ALTA_CAVE="1") as g:
        g.say("/cave rooms", 1.0)
        assert caves(g) and C.standing(g.server.world) is not None
        g.server.world.producer = P.WorldStateProducer()     # as ds/server.py at every join, also in a kept world
        assert C.standing() is None and C.standing(g.server.world) is None and not caves(g)
        assert C.command(g.server, "", 0.0) == "There is no cave."


def test_a_place_in_the_cave_is_no_height_of_the_ground():
    with Answered(ALTA_CAVE="1") as g:
        x, y = g.server.world.player.position[:2]
        ground = terrain.land().at(x, y)
        deep, top = (x, y, ground - 400.0), (x, y, ground + 1.0)
        assert not C.below(deep), "without a cave everything is as before"
        g.say("/cave rooms", 0.4)
        assert C.below(deep) and not C.below(top) and not C.below((x + 2 * C.NEAR, y, -9999.0))
        for place, kept in ((deep, False), (top, True)):
            t = body_report.BodyTracker(body_report.HeightMap(os.devnull + ".none"))
            t.heights.save = lambda *_, **__: None
            t.feed({"x": place[0], "y": place[1], "z": place[2], "mode": body_report.WALKING}, now=5.0)
            assert (t.heights.at(x, y, reach=0) is not None) == kept
        g.say("/cave off", 0.4)
        assert not C.below(deep)


def visit(which):
    """`--bytes bare|off|on`: a join and a walk; one check number over every datagram."""
    from tests.test_window_registry import _fixed_dice
    _fixed_dice()
    if which == "bare":
        C.below = lambda place: False                        # body_report.py as it was in base
    with Answered(**({"ALTA_CAVE": "1"} if which == "on" else {})) as g:
        g.play(seconds=3.0)
        g.say("/tp back", 2.0)
        out = g.server.transport.sent
        check = hashlib.sha256()
        for data, _addr in out:
            check.update(len(data).to_bytes(4, "little") + data)
        print(f"BYTES {len(out)} datagrams, {check.hexdigest()}")


def test_off():
    """Off, and on without the command: the same bytes as with the hook taken out of body_report.py."""
    env, out = {k: v for k, v in os.environ.items() if k != "ALTA_CAVE"}, {}
    for which in ("bare", "off", "on"):
        done = subprocess.run([sys.executable, os.path.abspath(__file__), "--bytes", which], env=env, capture_output=True, text=True, timeout=100)
        out[which] = [line for line in done.stdout.splitlines() if line.startswith("BYTES ")]
        assert len(out[which]) == 1, (which, done.stdout[-400:], done.stderr[-1200:])
    assert out["bare"] == out["off"] == out["on"], out
    print(out["off"][0])
    with Answered() as g:
        assert not C.enabled() and "caves are off (ALTA_CAVE=1)" in g.server._command("/cave form") and not caves(g)
        assert not hasattr(g.server.world.producer, "cave_numbers"), "nothing was touched"


if __name__ == "__main__":
    if "--bytes" in sys.argv:
        visit(sys.argv[sys.argv.index("--bytes") + 1])
    else:
        support.run(globals())
