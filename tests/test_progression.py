"""The parts of the progression started together on a whole server (ds/world/progression.py): challenges counted, the
tier climbed, the reward handed out or mailed, and nothing counted twice after leaving and coming in again."""
from __future__ import annotations

from ds.world import events, progression
from tests.test_trade_play import Started

ALL = {"ALTA_CHALLENGES": "1", "ALTA_PROGRESSION": "1", "ALTA_REWARDS": "1", "ALTA_MAIL": "1", "ALTA_JOBS": "1",
       "ALTA_GATHER": "1", "ALTA_TUTORIAL": "1", "ALTA_OUTPOSTS": "1", "ALTA_COMBAT": "1"}


def fresh():
    progression._last, progression._kept = None, {}
    events.forget()


def test_off_is_nothing():
    fresh()
    with Started() as g:
        assert g.server.progression is None and not events._listeners      # the server started it by itself: nothing
        assert "off" in g.say("/challenges") and "off" in g.say("/mail") and "no jobs" in g.say("/job")
        assert not g.faults.lines, g.faults.lines
    print("no switch: nothing starts, nothing listens, the commands say so: OK")


def test_seven_challenges_climb_a_tier_and_a_second_join_counts_nothing_again():
    fresh()
    with Started(**ALL) as g:
        s = g.server
        p = s.progression                                # started by ds/server.py when the world was ready
        assert p is not None and set(p.parts) >= {"tiers", "mail", "rewards", "challenges", "jobs", "gathering", "tutorial"}, p.parts
        heard = []
        events.listen(lambda what, facts: heard.append((what, facts.get("name") or facts.get("tier"))), "challenge", "tier")
        assert g.say("/challenges").startswith("Tier 1 company challenges: 0 of 10 done"), g.say("/challenges")
        assert "tier 1" in g.say("/challenges show 1").lower()
        for n in range(1, 8):
            said = g.say(f"/challenges done {n}")
            assert "Not done" not in said, said
        done = [name for what, name in heard if what == "challenge"]
        assert len(done) == len(set(done)) == 7 and ("tier", 2) in heard, heard
        assert s.tiers.tier == 2 and "2" in g.say("/challenges tier"), g.say("/challenges tier")
        assert isinstance(g.say("/mail"), str) and isinstance(g.say("/tip"), str) and isinstance(g.say("/job"), str)
        assert isinstance(g.say("/outpost"), str) and isinstance(g.say("/outpost land"), str)
        assert not g.faults.lines, g.faults.lines

        again = progression.from_env(s)                  # the player left and came in again, the same run of the server
        heard2 = []
        events.listen(lambda what, facts: heard2.append(what), "challenge", "tier", "reward")
        g.play(seconds=1.0)
        assert again is not p and s.tiers.tier == 2 and not heard2, heard2
        assert "7 of 10 done" in g.say("/challenges 1"), g.say("/challenges 1")
        g.say(f"/challenges done {done[0]}")             # already done: nothing is told a second time
        assert not heard2, heard2
        assert not g.faults.lines, g.faults.lines
    print("seven challenges: tier 2, once; after a second join everything is back and nothing is told again: OK")


def test_a_recipe_that_waited_in_a_letter_is_there_after_the_next_join():
    """The mail is loaded before the book of recipes: what the letter teaches must not be overwritten by the saved book."""
    fresh()
    with Started(**ALL, ALTA_LEARN="1") as g:
        s = g.server
        assert s.learning is not None and s.mail is not None
        key = "a_recipe_from_a_letter"
        s.mail.learned = [key]                           # taken while nobody could teach it
        progression.from_env(s)
        assert key in s.learning.book("") and not s.mail.learned, (s.mail.learned, s.learning.book(""))
        assert not g.faults.lines, g.faults.lines
    print("a recipe that waited in a letter is in the book after the next join: OK")


def main():
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
    fresh()


if __name__ == "__main__":
    main()
