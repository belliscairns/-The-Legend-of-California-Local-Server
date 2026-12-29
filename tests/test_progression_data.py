"""Checks data/progression_rewards.json and data/company_tiers.json (team B, cc-3).

Both parse, hold the shared-contract shape, every reward item key exists in item_catalog.json,
every count is positive, and the four tiers are 1..4 in order. Run only this file, from
alta-local-server:
    PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe tests/test_progression_data.py
"""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


def item_keys():
    return set(load("item_catalog.json")["rows"].keys())


def check_reward(reward, keys, where):
    check(isinstance(reward, dict), f"{where}: reward is not a dict")
    money = reward.get("money", {})
    check(isinstance(money, dict), f"{where}: money is not a dict")
    for cur, amt in money.items():
        check(cur in ("cash", "coins"), f"{where}: money currency {cur!r}")
        check(isinstance(amt, (int, float)) and amt > 0, f"{where}: money {cur} not positive: {amt}")
    for pair in reward.get("items", []):
        check(isinstance(pair, list) and len(pair) == 2, f"{where}: item entry not [key, count]: {pair}")
        key, count = pair
        check(key in keys, f"{where}: item key {key!r} not in item_catalog.json")
        check(isinstance(count, (int, float)) and count > 0, f"{where}: item {key} count not positive: {count}")
    for rk in reward.get("recipes", []):
        check(isinstance(rk, str) and rk, f"{where}: recipe key not a non-empty string: {rk!r}")


def test_progression_rewards_shape():
    keys = item_keys()
    pr = load("progression_rewards.json")
    check("challenge" in pr and "job" in pr, "progression_rewards missing 'challenge'/'job'")
    check(isinstance(pr["challenge"], dict) and isinstance(pr["job"], dict), "challenge/job not dicts")
    check(pr["challenge"], "challenge map is empty")
    for name, e in pr["challenge"].items():
        where = f"challenge[{name}]"
        check(e.get("set") in ("company", "personal"), f"{where}: bad set {e.get('set')!r}")
        check(isinstance(e.get("tier"), int) and 1 <= e["tier"] <= 4, f"{where}: bad tier {e.get('tier')!r}")
        check(isinstance(e.get("by_mail"), bool), f"{where}: by_mail not bool")
        check(isinstance(e.get("source"), str) and e["source"], f"{where}: no source")
        check_reward(e.get("reward", {}), keys, where)
    for name, e in pr["job"].items():
        where = f"job[{name}]"
        check(e.get("set") in ("company", "personal"), f"{where}: bad set {e.get('set')!r}")
        check("tier" in e, f"{where}: no tier field")
        check(isinstance(e.get("by_mail"), bool), f"{where}: by_mail not bool")
        check(isinstance(e.get("source"), str) and e["source"], f"{where}: no source")
        check_reward(e.get("reward", {}), keys, where)
    print(f"progression_rewards: {len(pr['challenge'])} challenge, {len(pr['job'])} job - ok")


def test_company_tiers_shape():
    ct = load("company_tiers.json")
    check("tiers" in ct and isinstance(ct["tiers"], list), "company_tiers missing 'tiers' list")
    check(isinstance(ct.get("source"), str) and ct["source"], "company_tiers missing 'source'")
    tiers = ct["tiers"]
    check(len(tiers) == 4, f"expected 4 tiers, got {len(tiers)}")
    for i, t in enumerate(tiers, start=1):
        where = f"tier[{i}]"
        check(t.get("tier") == i, f"{where}: tiers not 1..4 in order (got {t.get('tier')})")
        check(isinstance(t.get("name"), str) and t["name"], f"{where}: no name")
        check(isinstance(t.get("challenges"), int) and t["challenges"] > 0, f"{where}: bad challenges count")
        needed = t.get("needed")
        check(needed is None or (isinstance(needed, int) and 0 < needed <= t["challenges"]),
              f"{where}: bad needed {needed!r}")
        check(isinstance(t.get("unlocks"), list), f"{where}: unlocks not a list")
        for u in t["unlocks"]:
            check(isinstance(u, str) and u, f"{where}: unlock not a non-empty string")
    check(sum(t["challenges"] for t in tiers) == 55, "company challenge total is not 55")
    print(f"company_tiers: {[t['challenges'] for t in tiers]} challenges, "
          f"needed {[t['needed'] for t in tiers]} - ok")


if __name__ == "__main__":
    test_progression_rewards_shape()
    test_company_tiers_shape()
    print("ALL PASS")
