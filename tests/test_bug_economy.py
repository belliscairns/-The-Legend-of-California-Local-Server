"""Checks from the bug hunt of 24 December 2026 (project-status/swarm-findings/team-d-2026-12-24/10-bugs-economy-progress.md).
Plain script: PYTHONPATH=. python tests/test_bug_economy.py. The faults of that note are repaired (25 December 2026): all must pass."""
from __future__ import annotations

import os
import sys
import traceback
from types import SimpleNamespace

from ds.world import mail, rewards, shops, tiers
from ds.world.purse import CURRENCY


class Purse:
    def __init__(self, **amounts) -> None:
        self.amounts = {CURRENCY[name]: float(n) for name, n in amounts.items()}

    def of(self, name: str) -> float:
        return self.amounts.get(CURRENCY[name], 0.0)


class Giver:
    """Takes `room` stacks; knows only the names in `known` (None: all)."""

    def __init__(self, room: int = 99, known=None) -> None:
        self.room, self.known, self.got = room, known, []

    def give(self, key, count):
        if self.known is not None and key not in self.known:
            raise KeyError(f"no item {key!r}")
        if len(self.got) >= self.room:
            raise RuntimeError("no room in the backpack")
        self.got.append((key, count))


def too_little_money_is_refused():
    purse = Purse(cash=5.0)
    fake = SimpleNamespace(trade=SimpleNamespace(purse=lambda: purse, changed=lambda: None))
    try:
        shops.Shops._pay(fake, 6.0, "cash")
    except shops.Refused:
        pass
    else:
        raise AssertionError("6 was paid out of 5")
    assert purse.of("cash") == 5.0, "a refused payment changed the purse"
    shops.Shops._pay(fake, 5.0, "cash")
    assert purse.of("cash") == 0.0


def letter_keeps_what_does_not_fit():
    purse, giver = Purse(), Giver(room=1)
    box = mail.Mail(giver, purse)
    box.send("Board", "Pay", {"money": {"cash": 7}, "items": [["stone", 2], ["wood", 3]]})
    box.take()
    assert purse.of("cash") == 7.0
    assert giver.got == [("stone", 2.0)]
    assert box.letters[0].items == [["wood", 3.0]], "the stack that did not fit is gone"
    box.take()
    assert purse.of("cash") == 7.0, "the money of one letter was paid twice"
    again = mail.Mail(Giver(), purse)                    # a rejoin: saved and loaded
    again.load(box.dump())
    again.take()
    assert again.giver.got == [("wood", 3.0)] and purse.of("cash") == 7.0


def letter_recipes_are_not_dropped():
    """Until 25 December _deliver cleared the recipes and nobody kept them."""
    box = mail.Mail(Giver(), Purse())
    box.send("Board", "A plan", {"recipes": ["crafting_recipe_x"]})
    said = box.command("/mail take")
    kept = bool(box.letters[0].recipes) or bool(getattr(box, "learned", None))
    assert kept, f"the recipe of the letter is nowhere after {said!r}"


def letter_recipes_reach_who_learns_them():
    box = mail.Mail(Giver(), Purse())
    box.send("Board", "A plan", {"recipes": ["crafting_recipe_x"]})
    box.take()                                           # nobody there to learn it: it waits, also over a save
    again, got = mail.Mail(Giver(), Purse()), []
    again.load(box.dump())
    again.teach = lambda keys: 1 / 0                # who learns fails: it still waits
    again.take()
    assert again.learned == ["crafting_recipe_x"]
    again.teach = got.append
    again.take(), again.take()
    assert got == [["crafting_recipe_x"]] and not again.learned, "learned once"
    assert "learned" not in again.dump(), "a save without any reads as before"


def a_mailed_recipe_is_learned_in_the_whole_server():
    from tests.test_trade_play import Started
    with Started(ALTA_MAIL="1", ALTA_REWARDS="1", ALTA_LEARN="1") as g:
        s = g.server
        key = next(k for k, r in s.learning.recipes().items() if s.learning.needs_scroll(k))
        assert s.learning.missing(key)
        s.mail.send("Board", "A plan", {"recipes": [key]})
        assert s.learning.missing(key), "not before the letter is taken"
        assert key.replace("_", " ") in g.say("/mail take").lower()            # the line says a thing's name, not its file
        assert not s.learning.missing(key) and not s.mail.learned


def unknown_item_is_not_called_full():
    """Until 25 December every fault of give() counted as a full backpack."""
    box = mail.Mail(Giver(known=("stone",)), Purse())
    box.send("Board", "Odd", {"items": [["no_such_item", 1]]})
    said = box.command("/mail take")
    assert "did not fit" not in said and "no_such_item" in said, said
    box = mail.Mail(Giver(room=1), Purse())
    box.send("Board", "Two", {"items": [["stone", 1], ["wood", 1]]})
    assert "did not fit" in box.command("/mail take") and "did not fit" in box.command("/mail take"), "a full backpack is still called full"
    chat = SimpleNamespace(lines=[])
    r = rewards.Rewards(Giver(known=("stone",)), Purse(), chat, table={})
    r.grant({"items": [["no_such_item", 1]]})
    assert "full" not in chat.lines[-1] and "no_such_item" in chat.lines[-1] and r.owed == [["no_such_item", 1.0]], chat.lines
    r = rewards.Rewards(Giver(room=0), Purse(), chat, table={})
    r.grant({"items": [["stone", 1]]})
    assert "The backpack is full" in chat.lines[-1], chat.lines


def owed_money_is_paid_whole_or_not_at_all():
    purse = Purse()
    r = rewards.Rewards(Giver(), purse, table={})
    r.load({"owed_money": {"cash": 5, "gems": 3}})       # a name nobody knows, in the file
    r.settle(), r.settle()
    assert purse.of("cash") == 5.0 and not r.owed_money, (purse.amounts, r.owed_money)
    assert not r._pay({"cash": 5.0, "gems": 3.0}) and purse.of("cash") == 5.0, "half of it was paid"


def a_horse_that_cannot_be_made_costs_nothing():
    from ds.world import horses
    world = SimpleNamespace(clock=0.0, things={}, player=SimpleNamespace(position=(0.0, 0.0, 0.0)))
    purse = Purse(cash=500.0)
    stable = horses.Stable(world, lambda: purse, make_spawn=lambda *_: None, rules=horses.load_rules(os.devnull))
    offer = SimpleNamespace(stats={"health": 1}, price=100.0, look="", traits=None)      # no list of traits: the animal cannot be made
    try:
        stable.buy("horse", offer)
    except TypeError:
        pass
    assert stable.animal is None and purse.of("cash") == 500.0, "the money is gone and there is no horse"


def _table():
    return {"challenge": {"C1": {"reward": {"money": {"cash": 10}}}}, "job": {}}


def challenge_is_paid_once():
    purse = Purse()
    r = rewards.Rewards(Giver(), purse, table=_table())
    done = {"name": "C1", "state": "done", "set": "company", "tier": 1}
    r.on_event("challenge", done)
    r.on_event("challenge", done)
    assert purse.of("cash") == 10.0
    again = rewards.Rewards(Giver(), purse, table=_table())          # a rejoin
    again.load(r.dump())
    again.on_event("challenge", done)
    assert purse.of("cash") == 10.0, "paid again after save and load"


def reward_money_without_purse_is_owed():
    """Until 24 December it was marked paid and the money only logged as not paid."""
    r = rewards.Rewards(Giver(), None, table=_table())
    done = {"name": "C1", "state": "done"}
    r.on_event("challenge", done)
    purse = Purse()
    r.purse = purse
    r.settle()
    r.on_event("challenge", done)
    assert purse.of("cash") == 10.0, "the reward's money is lost for good"


TIERS = {"tiers": [{"tier": 1, "needed": 2, "unlocks": []}, {"tier": 2, "needed": None, "unlocks": ["ranch"]}]}


def tier_needs_its_count():
    t = tiers.Tiers(TIERS)
    one = {"set": "company", "state": "done", "tier": 1, "name": "A"}
    t.on_event("challenge", one)
    t.on_event("challenge", one)                         # the same name twice counts once
    t.on_event("challenge", {**one, "name": "B", "set": "personal"})
    t.on_event("challenge", {**one, "name": "C", "tier": 2})         # a tier 2 challenge does not open tier 2
    assert t.tier == 1 and not t.unlocked("ranch"), t.status()
    t.on_event("challenge", {**one, "name": "D"})
    assert t.tier == 2 and t.unlocked("ranch")
    again = tiers.Tiers(TIERS)
    again.load(t.dump())
    assert again.tier == 2 and again.done == {"A", "C", "D"}


def loaded_tier_needs_its_count():
    """Until 25 December load() did not climb when the count was already there."""
    t = tiers.Tiers(TIERS)
    t.load({"tier": 1, "done": {"A": 1, "D": 1}})
    assert t.tier == 2, "two of two are done and the tier is still 1 after loading"
    t.load({"tier": 2, "done": {}})
    assert t.tier == 2, "a rank is never taken away"


CHECKS = [too_little_money_is_refused, letter_keeps_what_does_not_fit, letter_recipes_are_not_dropped,
          letter_recipes_reach_who_learns_them, a_mailed_recipe_is_learned_in_the_whole_server, unknown_item_is_not_called_full,
          owed_money_is_paid_whole_or_not_at_all, a_horse_that_cannot_be_made_costs_nothing, challenge_is_paid_once, reward_money_without_purse_is_owed,
          tier_needs_its_count, loaded_tier_needs_its_count]

if __name__ == "__main__":
    failed = 0
    for check in CHECKS:
        try:
            check()
            print("ok  ", check.__name__)
        except Exception:  # noqa: BLE001
            failed += 1
            print("FAIL", check.__name__)
            traceback.print_exc()
    print(f"{len(CHECKS) - failed} of {len(CHECKS)} passed")
    sys.exit(1 if failed else 0)
