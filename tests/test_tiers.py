"""Company tiers: counting challenges, climbing, unlocks, saving. Plain script, no pytest.

Run from alta-local-server:
    PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe tests/test_tiers.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, tiers  # noqa: E402

# A small, known table so the test does not depend on the owner's figures or claude-code-3's file.
TABLE = {
    "tiers": [
        {"tier": 1, "name": "Outlanders", "challenges": 10, "needed": 7, "unlocks": []},
        {"tier": 2, "name": "Settlers", "challenges": 17, "needed": 14, "unlocks": ["ranch"]},
        {"tier": 3, "name": "Builders", "challenges": 14, "needed": 11, "unlocks": ["stronghold"]},
        {"tier": 4, "name": "Barons", "challenges": 14, "needed": None, "unlocks": []},
    ],
}


class Heard:
    """Counts "tier" events and remembers the last tier told."""

    def __init__(self) -> None:
        self.count = 0
        self.last = None

    def __call__(self, what, facts):
        self.count += 1
        self.last = facts.get("tier")


def fresh(heard=None) -> tiers.Tiers:
    events.forget()
    if heard is not None:
        events.listen(heard, "tier")
    return tiers.Tiers(TABLE)


def test_starts_at_one():
    t = fresh()
    assert t.tier == 1, t.tier
    assert t.status() == "Tier 1 Outlanders: 0 of 7", t.status()
    print("ok starts at tier 1")


def test_seventh_tier1_challenge_climbs_once():
    heard = Heard()
    t = fresh(heard)
    for i in range(6):
        t.on_event("challenge", {"name": f"c{i}", "set": "company", "tier": 1, "state": "done"})
    assert t.tier == 1, t.tier
    assert heard.count == 0, heard.count
    # the seventh one crosses the threshold
    t.on_event("challenge", {"name": "c6", "set": "company", "tier": 1, "state": "done"})
    assert t.tier == 2, t.tier
    assert heard.count == 1, heard.count
    assert heard.last == 2, heard.last
    print("ok the seventh tier-1 challenge climbs and tells once")


def test_a_repeat_counts_once():
    heard = Heard()
    t = fresh(heard)
    for _ in range(10):
        t.on_event("challenge", {"name": "same", "set": "company", "tier": 1, "state": "done"})
    assert t._count(1) == 1, t._count(1)
    assert t.tier == 1, t.tier
    assert heard.count == 0, heard.count
    print("ok a repeated challenge counts once")


def test_a_personal_challenge_does_not_count():
    t = fresh()
    for i in range(9):
        t.on_event("challenge", {"name": f"p{i}", "set": "personal", "tier": 1, "state": "done"})
    assert t._count(1) == 0, t._count(1)
    assert t.tier == 1, t.tier
    # a non-done state does not count either
    t.on_event("challenge", {"name": "x", "set": "company", "tier": 1, "state": "taken"})
    assert t._count(1) == 0, t._count(1)
    print("ok personal (and not-done) challenges do not count")


def test_later_tier_does_not_count_early_and_climbs_when_reached():
    heard = Heard()
    t = fresh(heard)
    # one tier-2 challenge arrives while still tier 1: it must not count toward tier 1
    t.on_event("challenge", {"name": "ahead", "set": "company", "tier": 2, "state": "done"})
    for i in range(7):
        t.on_event("challenge", {"name": f"a{i}", "set": "company", "tier": 1, "state": "done"})
    assert t.tier == 2, t.tier                 # climbed on the seven tier-1 ones only
    assert t._count(2) == 1, t._count(2)       # the early tier-2 one is now counted at tier 2
    # finish tier 2 (needs 14; one already in)
    for i in range(13):
        t.on_event("challenge", {"name": f"b{i}", "set": "company", "tier": 2, "state": "done"})
    assert t.tier == 3, t.tier
    print("ok a later tier does not count early, then counts once reached")


def test_a_batch_can_climb_several_tiers():
    heard = Heard()
    t = fresh(heard)
    # load-like: lots of done challenges across tiers arrive before any climb check settles
    for i in range(7):
        t.on_event("challenge", {"name": f"t1_{i}", "set": "company", "tier": 1, "state": "done"})
    for i in range(14):
        t.on_event("challenge", {"name": f"t2_{i}", "set": "company", "tier": 2, "state": "done"})
    assert t.tier == 3, t.tier                 # 1 -> 2 -> 3
    assert heard.count == 2, heard.count       # told once per step
    print("ok a batch climbs several tiers, one 'tier' told per step")


def test_tier_four_is_the_end():
    t = fresh()
    t.tier = 4
    before = t.tier
    for i in range(50):
        t.on_event("challenge", {"name": f"z{i}", "set": "company", "tier": 4, "state": "done"})
    assert t.tier == before == 4, t.tier
    assert t.status() == "Tier 4 Barons: 50 done (top tier)", t.status()
    print("ok tier 4 is the end")


def test_ranch_locked_at_one_open_at_two():
    t = fresh()
    assert not t.unlocked("ranch"), "ranch should be locked at tier 1"
    assert not t.unlocked("Ranch"), "case should not matter"
    t.tier = 2
    assert t.unlocked("ranch"), "ranch should be open at tier 2"
    assert not t.unlocked("stronghold"), "stronghold is a tier-3 unlock"
    t.tier = 3
    assert t.unlocked("stronghold"), "stronghold should be open at tier 3"
    print("ok ranch locked at tier 1, open at tier 2")


def test_dump_and_load_keep_everything():
    t = fresh()
    for i in range(7):
        t.on_event("challenge", {"name": f"c{i}", "set": "company", "tier": 1, "state": "done"})
    for i in range(3):
        t.on_event("challenge", {"name": f"d{i}", "set": "company", "tier": 2, "state": "done"})
    saved = t.dump()
    back = tiers.Tiers(TABLE)
    back.load(saved)
    assert back.tier == t.tier == 2, (back.tier, t.tier)
    assert back.done == t.done, (back.done, t.done)
    assert back._count(2) == 3, back._count(2)
    assert back.status() == t.status(), (back.status(), t.status())
    print("ok dump and load keep tier and counts")


def test_a_fault_never_raises():
    t = fresh()
    # garbage facts, missing keys, wrong types: none of this may raise
    for bad in ({}, {"set": "company"}, {"set": "company", "state": "done"},
                {"name": "n", "set": "company", "state": "done", "tier": "oops"},
                {"name": None, "set": "company", "state": "done", "tier": 1}):
        t.on_event("challenge", bad)
    t.on_event("not-a-challenge", {"anything": 1})
    t.load({"tier": "nonsense", "done": "nonsense"})   # a bad save is swallowed too
    assert t.tier >= 1, t.tier
    print("ok a fault in facts or a bad save never raises")


def test_switch_off_gives_none_on_gives_a_tiers():
    os.environ.pop("ALTA_PROGRESSION", None)
    assert tiers.from_env(TABLE) is None, "off must give None"
    os.environ["ALTA_PROGRESSION"] = "1"
    try:
        events.forget()
        heard = Heard()
        events.listen(heard, "tier")
        t = tiers.from_env(TABLE)
        assert t is not None, "on must give a Tiers"
        # it registered itself: seven tier-1 challenges climb it through the event bus
        for i in range(7):
            events.tell("challenge", name=f"c{i}", set="company", tier=1, state="done")
        assert t.tier == 2, t.tier
        assert heard.count == 1 and heard.last == 2, (heard.count, heard.last)
    finally:
        os.environ.pop("ALTA_PROGRESSION", None)
        events.forget()
    print("ok switch off gives None, on gives a wired Tiers")


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for test in tests:
        test()
    events.forget()
    print(f"--- all {len(tests)} tier tests passed ---")


if __name__ == "__main__":
    main()
