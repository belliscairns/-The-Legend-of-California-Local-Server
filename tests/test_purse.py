"""Found money goes into the purse (ds/world/purse.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_purse.py"""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import item_catalog, purse as P  # noqa: E402
from tests.support import run, with_env  # noqa: E402

CASH, COINS = 771, 849


def test_the_four_money_items():
    rows = item_catalog.rows()
    money = {k for k, row in rows.items() if row.get("kind") == "money"}
    assert money == set(P.MONEY_ITEMS), money ^ set(P.MONEY_ITEMS)   # every money item of the catalog, and no other
    assert P.money_of("currency_cash_dollars") == ("cash", 1.0) and P.money_of("currency_cash_cents") == ("cash", 0.01)
    assert P.money_of("coins_gold") == ("coins", 1.0) and P.money_of("coins_silver") == ("coins", 0.01)      # Divisor 100
    assert P.money_of("stone") is None and P.money_of("gold_bar") is None
    assert all(name in P.CURRENCY for name, _ in P.MONEY_ITEMS.values())
    assert P.worth({"currency_cash_dollars": 3, "currency_cash_cents": 250, "coins_silver": 40, "stone": 9}) == {"cash": 5.5, "coins": 0.4}
    assert P.worth({"stone": 9}) == {} and P.money_text({"cash": 5.5, "coins": 0.4}) == "$5.50 and 0.40 coins"


def test_take_in():
    panels = SimpleNamespace(purse=P.Purse({"cash": 10.0}), version=7)
    assert P.take_in(panels, "currency_cash_cents", 150) == "$1.50 into the purse"
    assert panels.purse.amounts == {CASH: 11.5} and panels.version == 8
    assert P.take_in(panels, "coins_gold", 2) == "2.00 coins into the purse" and P.take_in(panels, "coins_silver", 50)
    assert panels.purse.amounts == {CASH: 11.5, COINS: 2.5} and panels.version == 10
    for nothing in (lambda: P.take_in(panels, "stone", 5), lambda: P.take_in(panels, "coins_gold", 0),
                    lambda: P.take_in(SimpleNamespace(purse=None, version=0), "coins_gold", 1),
                    lambda: P.take_in(None, "coins_gold", 1),
                    lambda: with_env(lambda: P.take_in(panels, "coins_gold", 1), ALTA_MONEY_ITEMS="slot")):
        assert nothing() is None                                     # the caller gives the thing, as before
    assert panels.purse.amounts == {CASH: 11.5, COINS: 2.5} and panels.version == 10
    assert not P.keeps_slots() and with_env(P.keeps_slots, ALTA_MONEY_ITEMS="slot")


def test_add_and_the_ledger():
    purse = P.Purse({"cash": 1.0})
    assert purse.add("cash", 0.005 + 0.25) == 1.25 or purse.amounts[CASH] in (1.25, 1.26)
    assert purse.add("coins", 3) == 3.0 and purse.add("coins", -5) == 0.0        # never below nothing
    before = P.Purse({"cash": 125.0, "coins": 20.0})
    after = P.Purse({"cash": 100.0})
    after.add("cash", 25.0), after.add("coins", 20.0)
    assert before.amounts == after.amounts                           # the same ledger whichever way the money came


def test_from_env_is_as_before():
    assert with_env(P.from_env, ALTA_MONEY="") is None
    made = with_env(P.from_env, ALTA_MONEY="cash*125,coins*20")
    assert made.amounts == {CASH: 125.0, COINS: 20.0}


if __name__ == "__main__":
    run(globals())
