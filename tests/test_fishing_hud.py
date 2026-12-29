"""The bars of fishing (ds/world/fishing_hud.py, ALTA_FISHING_BARS), in the whole server, every message built for real.
Nothing here is the game: it shows what is sent, not what is seen. Standalone: `python tests/test_fishing_hud.py [part of a name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_fishing_play import AIM, FIRE, SHORE, Play  # noqa: E402 - sets the message size too
from tests import test_everything  # noqa: E402
from ds.world import fishing, fishing_hud as H, producer  # noqa: E402

OURS = {H.PART, *H.WORDS.values()}


class Seen:
    """What with_parts adds to the body, each time the body goes out."""

    def __enter__(self):
        self.rows, self.same, self.old = [], 0, H.with_parts

        def spy(server, instances, body, frame):
            out = self.old(server, instances, body, frame)
            if out is instances:
                self.same += 1
                self.rows.append({})
            else:
                self.rows.append({i: (net, state) for i, net, state in out if 21260 <= i <= 21279})
                producer.encode_ds_payload(out, 2)
            return out
        H.with_parts = spy
        return self

    def __exit__(self, *_):
        H.with_parts = self.old

    now = property(lambda self: self.rows[-1] if self.rows else {})


def announced():
    return OURS & set(producer.ANNOUNCED)


def words(row):
    v = row[1]["var_values"]
    back = {n: w for w, n in H.WORDS.items()}
    return tuple(back[v[k].key.number] if k in v else "" for k in (H.TEXT, H.TEXT_2))


def fight(p):
    """The line is out, a strong fish is on it and the player reels: every run the same."""
    p.click()
    assert p.until(lambda: p.phase == "biting", 30)
    p.f.cast.hooked = {"key": "fish_copper_rockfish", "count": 1, "length": 40.0, "fish": True, "all": {"fish_copper_rockfish": 1}}
    p.click(AIM)
    assert p.phase == "pulling"
    p.g.play(seconds=1.2)


def test_the_layouts_are_the_recorded_ones_and_the_numbers_are_free():
    assert H.why_not() == ""
    assert len(OURS) == len(H.WORDS) + 1 and all(27300 <= n <= 27399 for n in OURS)


def test_off_nothing_changes():
    with Seen() as seen, Play() as p:
        assert p.s.fishing_bars is None
        fight(p)
        assert seen.same == len(seen.rows) > 5 and not announced()
        p.well()


def test_all_of_it_from_the_cast_to_the_end():
    with Seen() as seen, Play(ALTA_FISHING_BARS="1") as p:
        assert seen.same == len(seen.rows) and not announced(), "nothing before the player does something"
        p.g.play(AIM, seconds=0.5)                       # the wind-up
        assert words(seen.now[21264]) == ("Cast", "Left click: cast"), seen.now
        v = seen.now[21264][1]["var_values"][H.VALUE]
        assert v.frames > 0 and v.rate > 0.1 and v.target == 1.0
        p.g.play(AIM, seconds=3.0)
        n = len(seen.rows)
        p.g.play(AIM, seconds=2.0)                       # full: it stands still, nothing goes out for it
        assert p.f.power == 1.0 and len(seen.rows) <= n + 1
        assert abs(p.s.fishing_bars.bars["power"].now(p.world.clock) - 1.0) < 0.05
        p.g.play(seconds=0.8)
        assert not seen.now and not p.s.fishing_bars.bars, "let go: the bar is gone"
        p.click()
        assert p.until(lambda: p.phase == "biting", 30)
        p.g.play(seconds=0.6)
        assert words(seen.now[21266]) == ("A bite!", "Right click: catch"), seen.now
        assert seen.now[21266][1]["var_values"][H.VALUE].target == 0.0, "it runs out"
        p.f.cast.hooked = {"key": "fish_copper_rockfish", "count": 1, "length": 40.0, "fish": True, "all": {"fish_copper_rockfish": 1}}
        p.click(AIM)
        p.g.play(seconds=0.3)
        assert set(seen.now) == {21260, 21261} and words(seen.now[21260]) == ("Tension", "Left click: reel in")
        assert seen.now[21260][0] == 10 and seen.now[21261][0] == H.PART and seen.now[21261][1]["parent"] == 21260
        p.g.play(seconds=1.0)
        p.click()
        p.g.play(seconds=1.0)
        assert p.f.reeling and words(seen.now[21260])[1] == "Left click: stop reeling"
        c = p.f.cast
        c.fighting, c.fight_until, c.tension = True, p.f.clock() + 60.0, 0.1
        c.stamina = 0.9
        p.g.play(seconds=1.0)
        assert words(seen.now[21262])[0] == "Fish Stamina", seen.now
        drawn = p.s.fishing_bars.bars
        assert abs(drawn["tension"].now(p.world.clock) - c.tension) < 0.08 and abs(drawn["stamina"].now(p.world.clock) - c.stamina) < 0.08
        c.stamina = 0.0
        p.g.play(seconds=0.5)
        assert words(seen.now[21262])[0] == "EXHAUSTED" and H.RED not in seen.now[21262][1]["var_values"]
        c.broken_until, c.stamina, c.tension = 0.0, 1.0, 1.0
        c.fighting, c.fight_until = True, p.f.clock() + 60.0
        p.g.play(seconds=0.2)
        v = seen.now[21260][1]["var_values"]
        assert v[H.RED] == 1.0 and H.GREEN not in v, "red at the end of the line"
        assert p.until(lambda: p.f.cast is None, 5)
        p.g.play(seconds=0.5)
        assert not seen.now and announced(), "the words stay a moment"
        p.g.play(seconds=6.0)
        assert not announced()
        p.well()


def test_a_whole_catch_costs_few_messages():
    with Seen() as seen, Play(ALTA_FISHING_BARS="1") as p:
        fight(p)
        n, t = p.s.fishing_bars.sent, p.world.clock
        p.fish_out()
        took = p.world.clock - t
        assert p.f.cast is None and (p.s.fishing_bars.sent - n) / max(1.0, took) <= 2.0, (p.s.fishing_bars.sent - n, took)
        print(f"   {p.s.fishing_bars.sent - n} updates in {took:.0f} s")
        p.well()


def test_the_steps_show_less():
    with Seen() as seen, Play(ALTA_FISHING_BARS="quiet") as p:
        fight(p)
        assert set(seen.now) == {21260}, seen.now
        p.well()
    with Seen() as seen, Play(ALTA_FISHING_BARS="tension") as p:
        p.g.play(AIM, seconds=0.5)
        assert not seen.now
        fight(p)
        p.f.cast.fighting, p.f.cast.fight_until = True, p.f.clock() + 9
        p.g.play(seconds=0.5)
        assert set(seen.now) == {21260, 21261}
        p.well()


def test_the_games_own_holds_have_their_own_words():
    with Seen() as seen, Play(ALTA_FISHING_BARS="1", ALTA_FISHING_GAME_KEYS="1") as p:
        p.g.play(AIM, seconds=1.0)
        p.f.power = p.f._farthest_water(p.f.pole()) / p.f.reach(p.f.pole())
        p.g.play(AIM, FIRE, seconds=0.2)
        assert p.f.cast is not None
        assert p.until(lambda: p.phase in ("biting", None), 30) and p.phase
        p.f.cast.hooked = {"key": "fish_copper_rockfish", "count": 1, "length": 40.0, "fish": True, "all": {"fish_copper_rockfish": 1}}
        p.click(AIM)
        p.g.play(seconds=1.5)
        assert words(seen.now[21260])[1] == "Hold left mouse: reel in"
        p.g.play(FIRE, seconds=0.5)
        assert words(seen.now[21260])[1] == "Let go: rest the line"
        p.well()


def test_no_room_no_bar_and_the_fishing_goes_on():
    with Seen() as seen, Play(ALTA_FISHING_BARS="1") as p:
        bars = p.s.fishing_bars
        fight(p)
        whole = {n: H.Bar(0.5, 0.1, w, H.WHITE, 0.0) for n, w in (("tension", ("Tension", "Left click: stop reeling")),
                                                                  ("stamina", ("Fish Stamina", "")))}
        print(f"   two bars take {bars.cost(whole)} bits, one {bars.cost({'tension': whole['tension']})}")
        assert bars.cost(whole) < 4000
        bars.bars.clear()
        bars._changed()
        kept, p.world.room_bits = p.world.room_bits, 100
        p.g.play(seconds=1.0)
        assert not seen.now and p.phase == "pulling" and bars.full
        p.world.room_bits = kept
        p.g.play(seconds=0.5)
        assert 21260 in seen.now
        assert not [x for x in p.g.faults.lines if "[WILD]" not in x], p.g.faults.lines


def test_a_taken_number_ends_the_bars_only():
    with Seen() as seen, Play(ALTA_FISHING_BARS="1") as p:
        producer.ANNOUNCED[27301] = "somebody else"
        try:
            fight(p)
            assert not seen.now and p.phase == "pulling" and p.s.fishing_bars.failed
        finally:
            producer.ANNOUNCED.pop(27301, None)


def test_walking_away_death_and_the_next_join():
    with Seen() as seen, Play(ALTA_FISHING_BARS="1") as p:
        fight(p)
        assert seen.now
        p.stand(SHORE[0] + 9000, SHORE[1])
        p.g.play(seconds=0.5)
        assert p.f.cast is None and not seen.now
        p.stand(*SHORE)
        p.look(180.0)
        p.g.play(seconds=1.0)
        fight(p)
        old = p.s.fishing_bars
        from types import SimpleNamespace
        again = SimpleNamespace(fishing_bars=old, fishing=SimpleNamespace(show=lambda cast: None), panels=p.s.panels, world=p.world)
        new = H.joined(again)
        assert new is not old and not old.bars and not announced(), "another join starts with nothing"
        fight_on = p.f.cast
        assert fight_on is not None
        p.world.apply_damage(1e4)
        p.g.play(seconds=0.6)
        assert p.f.cast is None and not seen.now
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
