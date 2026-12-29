"""Choosing the kind of ammunition with R (ds/world/ammo_wheel.py, ALTA_AMMO_KEY, ALTA_AMMO_WHEEL). Nothing here is the game.
Standalone: `python tests/test_ammo_wheel.py [part of a name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_everything import switches  # noqa: E402 - sets the message size too
from tests.test_trade_play import Started  # noqa: E402
from tests.test_weapons_ammo_tools import _count, _gun  # noqa: E402
from tests.test_weapons import _wait  # noqa: E402
from ds.world import ammo_wheel as W, producer, red_message  # noqa: E402

FIRE, R, NEXT, BACK = 0, 2, 13, 14
T2, T3, T4 = ("ammo_pistol_tier2", "ammo_pistol_tier3", "ammo_pistol_tier4")
GUN = "pistol_single_action"


class Table:
    """A pistol in the hand and a backpack, without a server."""

    def __init__(self, *stacks, gun=GUN, **env):
        self.env = env or {"ALTA_AMMO_KEY": "1"}
        self.kept = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)
        self.c, self.a, self.bag = _gun(gun, *stacks)
        self.a.ammo_pick = None
        self.full = False
        self.said, self.old = [], W._line
        W._line = self.said.append

        def give(kind, count):
            if self.full:
                raise ValueError("no room")
            self.bag.slots[max(self.bag.slots, default=0) + 1] = (99, kind, float(count))
        self.a.give_rounds = give

    def __enter__(self):
        return self

    def __exit__(self, *_):
        W._line = self.old
        for k, v in self.kept.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    slot = property(lambda self: self.a.slot)

    def hold(self, seconds, *buttons, window=False):
        for _ in range(max(1, round(seconds * 30))):
            self.c.t = getattr(self.c, "t", 0.0) + 1 / 30
            self.a.feed_input(buttons, 0, 0, window)

    def load(self, rounds, kind=T2):
        self.a.rounds[self.slot], self.a.loaded[self.slot] = rounds, kind

    def total(self, kind):
        return _count(self.bag, kind) + (self.a.rounds[self.slot] if self.a.loaded.get(self.slot) == kind else 0)


def test_off_r_is_what_it_was():
    with Table((T2, 20), (T3, 20), ALTA_AMMO_KEY="0") as t:
        t.load(1)
        t.hold(0.03, R)
        assert t.a.reload == "ReloadIntro" and t.a.ammo_pick is None and not t.said
        pressed, buttons = frozenset((R, NEXT)), [R, NEXT]
        got = W.keys(t.a, pressed, pressed, buttons, False)
        assert got[0] is pressed and got[1] is buttons


def test_a_tap_reloads_when_it_is_let_go():
    with Table((T2, 20), (T3, 20)) as t:
        t.load(1)
        t.hold(0.13, R)
        assert not t.a.reload
        t.hold(0.03)
        assert t.a.reload == "ReloadIntro" and t.a._loading == T2 and not t.said


def test_held_and_turned_another_kind_goes_in_and_nothing_is_lost():
    for way in ((R, NEXT), (R, FIRE)):
        with Table((T2, 20), (T3, 20), (T4, 3)) as t:
            t.load(4)
            shots = t.a.shots
            t.hold(0.4, R)
            assert t.a.ammo_pick.kinds == [T2, T3, T4, W.UNLOAD] and len(t.said) == 1
            t.hold(0.1, *way)
            t.hold(0.1, R)
            assert t.said[-1] == W.words(T3) and t.slot == t.a.wanted and t.a.shots == shots
            t.hold(0.03)
            assert t.a.reload and t.a._loading == T3 and t.a.rounds[t.slot] == 0
            _wait(t.c, t.a, 25.0)
            assert t.a.loaded[t.slot] == T3 and t.a.rounds[t.slot] > 1
            assert (t.total(T2), t.total(T3), t.total(T4)) == (24, 20, 3), t.bag.slots


def test_the_wheel_goes_round_both_ways_and_unload_only_unloads():
    with Table((T2, 20), (T3, 20)) as t:
        t.load(4)
        t.hold(0.4, R)
        t.hold(0.05, R, BACK)
        assert t.said[-1] == "Let R go: unload"
        t.hold(0.03, R)
        t.hold(0.2)
        assert t.a.rounds[t.slot] == 0 and not t.a.reload and t.total(T2) == 24
        t.hold(0.1, R)
        t.hold(0.03)
        assert t.a.reload, "and R loads it again"


def test_held_and_not_turned_is_a_plain_reload():
    with Table((T2, 20), (T3, 20)) as t:
        t.load(2)
        t.hold(0.6, R)
        t.hold(0.03)
        assert t.a.reload and t.a._loading == T2 and t.a.rounds[t.slot] == 2


def test_no_room_keeps_the_rounds_in_the_gun():
    with Table((T2, 20), (T3, 20)) as t:
        t.load(4)
        t.full = True
        t.hold(0.4, R)
        t.hold(0.05, R, NEXT)
        t.hold(0.1)
        assert t.a.rounds[t.slot] == 4 and t.a.loaded[t.slot] == T2 and not t.a.reload and t.total(T2) == 24
        assert t.said[-1].startswith("No room") and T3 not in t.a.ammo_choice.values()


def test_a_window_or_another_weapon_ends_it():
    with Table((T2, 20), (T3, 20)) as t:
        t.load(4)
        t.hold(0.4, R)
        t.hold(0.05, R, NEXT)
        t.hold(0.1, R, window=True)
        t.hold(0.1)
        assert t.a.ammo_pick is None and t.a.rounds[t.slot] == 4 and not t.a.reload
        t.hold(0.4, R)
        t.hold(0.05, R, NEXT)
        t.a.select(0)
        t.hold(0.1, R)
        t.hold(1.0)
        assert t.a.ammo_pick is None and _count(t.bag, T2) == 20 and t.a.rounds[3] == 4 and not t.a.reload


def test_nothing_that_fits_is_said_at_once_and_a_bow_has_no_unload():
    with Table() as t:
        t.a.rounds[t.slot] = 0
        t.a.loaded.pop(t.slot, None)
        t.hold(0.03, R)
        assert t.a.ammo_pick is None and any("No ammunition" in s for s in t.a.said), t.a.said
    with Table(("arrows_tier1", 9), ("arrows_tier2", 9), gun="wooden_bow") as t:
        t.load(1, "arrows_tier1")
        t.hold(0.4, R)
        assert t.a.ammo_pick.kinds == ["arrows_tier1", "arrows_tier2"]
        t.hold(0.05, R, NEXT)
        t.hold(0.03)
        _wait(t.c, t.a, 4.0)
        assert t.a.loaded[t.slot] == "arrows_tier2" and t.total("arrows_tier1") == 10 and t.total("arrows_tier2") == 9


# --- in the whole server ---------------------------------------------------------------------------------------------------
class Play:
    def __init__(self, **more):
        self.g = Started(**{**switches(), **more})

    def __enter__(self):
        self.g.__enter__()
        g, self.s, self.a = self.g, self.g.server, self.g.server.body_anim
        g.play(seconds=2.0)
        g.say("/clearinventory", 1.0)
        for what in (GUN, f"{T2} 20", f"{T3} 20"):
            said = g.say("/give " + what, 1.0)
            assert said.startswith("Given"), said
        at = next(n for n, (_e, k, _c) in self.s.world.bag.slots.items() if k == GUN)
        self.s.item_moves.use(self.s.world.bag, at)
        g.play(seconds=2.0)
        assert self.a.slots[self.a.slot] == GUN
        self.rows, self.old = [], W.with_parts

        def spy(server, instances, body):
            out = self.old(server, instances, body)
            self.rows.append({i: row for i, *row in out if 21260 <= i <= 21279} if out is not instances else {})
            producer.encode_ds_payload(out, 2)
            return out
        W.with_parts = spy
        return self

    def __exit__(self, *a):
        W.with_parts = self.old
        self.g.__exit__(*a)

    def well(self):
        bad = [x for x in self.g.faults.lines if "[WILD]" not in x]
        assert not bad, bad

    def rounds(self, kind):
        a = self.a
        return self.g.bag().get(kind, 0) + (a.rounds[a.slot] if a.loaded.get(a.slot) == kind else 0)


def test_in_the_server_by_the_key_alone():
    with Play(ALTA_AMMO_KEY="1") as p:
        g, a = p.g, p.a
        before = p.rounds(T2), p.rounds(T3)
        g.play(R, seconds=0.6)
        g.play(R, NEXT, seconds=0.1)
        assert a.ammo_pick.open and any(x.text.startswith("Let R go") for x in red_message._now.lines), red_message._now.lines
        assert W.FIRST_WORD <= red_message._now.lines[-1].number <= W.LAST_WORD
        kind = a.ammo_pick.kinds[a.ammo_pick.mark]
        g.play(seconds=20.0)
        assert a.loaded[a.slot] == kind and a.rounds[a.slot] > 0
        assert (p.rounds(T2), p.rounds(T3)) == before, (before, g.bag(), a.rounds, a.loaded)
        assert not any(p.rows) and p.s.ammo_shown is None and not {W.WHEEL, W.SLOT} & set(producer.ANNOUNCED)
        g.play(seconds=10.0)
        assert not [n for n in producer.ANNOUNCED if W.FIRST_WORD <= n <= W.LAST_WORD]
        p.well()


def test_off_in_the_server():
    with Play() as p:
        p.g.play(R, seconds=0.6)
        p.g.play(R, NEXT, seconds=0.1)
        p.g.play(seconds=1.0)
        assert not any(p.rows) and p.s.ammo_shown is None and getattr(p.a, "ammo_pick", None) is None
        p.well()


def test_the_games_wheel():
    assert W.why_not() == ""
    with Play(ALTA_AMMO_WHEEL="1") as p:
        g, a, s = p.g, p.a, p.s
        assert s.ammo_shown is not None and not {W.WHEEL, W.SLOT} & set(producer.ANNOUNCED), "nothing at the join"
        before = p.rounds(T2), p.rounds(T3)
        g.play(R, seconds=0.6)
        now = p.rows[-1]
        kinds = s.ammo_shown.up[0]
        assert set(now) == {21270, 21271} | {21272 + n for n in range(len(kinds))} and T3 in kinds, now
        assert now[21271][1]["parent"] == 21270 and now[21272][1]["parent"] == 21271
        things = s.world.producer.entities
        assert all(e in things for e in s.ammo_shown.up[1]), "a slot names a thing the game has"
        print(f"   the wheel with {len(kinds)} kinds takes {s.ammo_shown.bits(s.ammo_shown.up)} bits")
        n = 21272 + kinds.index(T3)
        assert not s.panels.feed_click(3, n, 0, W.SELECTED), "another state is not it"
        assert s.panels.feed_click(3, n, 2, W.SELECTED) and a.ammo_pick.moved
        g.play(R, seconds=0.2)
        g.play(seconds=0.2)
        assert a._loading == T3 and not p.rows[-1] and s.ammo_shown.up is None
        assert not s.panels.feed_click(3, n, 2, W.SELECTED), "it is gone"
        g.play(seconds=20.0)
        assert a.loaded[a.slot] == T3 and (p.rounds(T2), p.rounds(T3)) == before
        assert not {W.WHEEL, W.SLOT} & set(producer.ANNOUNCED)
        g.play(R, seconds=0.6)                           # Unload with a click
        assert s.panels.feed_click(3, 21271, 4, W.NOW)
        g.play(seconds=2.0)
        assert a.rounds[a.slot] == 0 and (p.rounds(T2), p.rounds(T3)) == before
        g.play(R, seconds=0.6)                           # chosen and left again: only a reload
        assert s.ammo_shown.up and s.panels.feed_click(3, 21272, 2, W.SELECTED)
        s.panels.feed_click(3, 21272, 2, W.DESELECTED)
        assert not a.ammo_pick.moved
        old = s.ammo_shown                               # a join while it is open
        new = W.joined(s)
        assert new is not old and old.up is None and new.up is None and a.ammo_pick is None
        p.well()


def test_no_room_no_wheel_the_key_still_works():
    with Play(ALTA_AMMO_WHEEL="1") as p:
        p.s.world.room_bits = 100
        p.g.play(R, seconds=0.6)
        assert p.s.ammo_shown.up is None and p.a.ammo_pick.open and not any(p.rows)
        p.g.play(R, NEXT, seconds=0.1)
        p.g.play(seconds=0.3)
        assert p.a.reload
        p.well()


if __name__ == "__main__":
    import traceback
    part, wrong = (sys.argv[1:] or [""])[0], 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and part in name:
            try:
                test()
                print("ok  ", name)
            except Exception:  # noqa: BLE001
                wrong += 1
                print("FAIL", name)
                traceback.print_exc()
    sys.exit(1 if wrong else 0)
