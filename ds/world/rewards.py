"""Rewards: what a finished challenge or job pays, handed out once (ALTA_REWARDS=1; off without it).

Nothing here is sent to the game by itself. A reward reaches the player the three ways that were already SEEN working:
items into the backpack (give.Giver), money into the purse (purse.Purse, as shops.py does it) and a line in the chat.

READ (data/progression_rewards.json, made from the game's own challenge sets and job rewards by
emulator_out/swarm4/progression-b/3/make_progression_data.py; every row names its source):
  * which challenge and which job pays what, and that the game sends these rewards as a letter (by_mail);
  * a crafting recipe is paid as an item (a recipe scroll such as crafting_recipe_food_biscuits), not as a flag.
OURS:
  * without a mail object (ALTA_MAIL off) a mailed reward is handed over at once, so that nothing is lost;
  * what does not go into a full backpack stays OWED and is tried again at every later reward and at `settle()`;
  * `known_recipes`: recipes that a reward names under "recipes". The game's data has none of this form today.

A reward is a plain dict, every part optional:
    {"money": {"cash": 5.0, "coins": 30.0}, "items": [["cloth", 10]], "recipes": ["some_recipe"]}

A job of jobs.py brings its own pay with the event and gets it by letter; it has no row in the table.
It listens to events "challenge" (state "done") and "job" (state "done"), pays each name once (also after a restart: `paid`
is part of dump and load) and tells events "reward" (source, reward, way "now" or "mail")."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.rewards")

TABLE_FILE = Path(__file__).resolve().parents[2] / "data" / "progression_rewards.json"
MONEY_NAMES = ("cash", "coins")
SENDER = "The Company"                                   # OURS: the name on a letter that carries a reward


def _on(value: str) -> bool:
    return switches.is_on(value, other=True)


def clean(reward) -> dict:
    """A reward with only its good parts: positive money of a known kind, [key, count] items, recipe names."""
    out: dict = {}
    if not isinstance(reward, dict):
        return out
    money = {}
    for name, amount in (reward.get("money") or {}).items() if isinstance(reward.get("money"), dict) else ():
        try:
            if name in MONEY_NAMES and float(amount) > 0:
                money[name] = float(amount)
        except (TypeError, ValueError):
            continue
    items = []
    for row in reward.get("items") or ():
        try:
            key, count = row
            if isinstance(key, str) and key and float(count) > 0:
                items.append([key, float(count)])
        except (TypeError, ValueError):
            continue
    recipes = [key for key in reward.get("recipes") or () if isinstance(key, str) and key]
    if money:
        out["money"] = money
    if items:
        out["items"] = items
    if recipes:
        out["recipes"] = recipes
    return out


def load_table(path: Path | None = None) -> dict:
    """data/progression_rewards.json; empty when it is missing or damaged."""
    try:
        data = json.loads((path or TABLE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex:
        log.warning("[REWARD] no reward table: %s: %s", type(ex).__name__, ex)
        return {"challenge": {}, "job": {}}
    return {"challenge": data.get("challenge") or {}, "job": data.get("job") or {}}


class Rewards:
    def __init__(self, giver=None, purse=None, chat=None, mail=None, table=None) -> None:
        self.giver, self.purse, self.chat, self.mail = giver, purse, chat, mail
        self._table = table                              # None: read from the file at the first use
        self.known_recipes: set = set()
        self.paid: set = set()                           # "challenge:<name>" and "job:<name>" that were paid
        self.owed: list = []                             # [[item key, count]] that did not fit yet
        self.unknown: set = set()                        # items the giver refused for another reason than a full backpack
        self.owed_money: dict = {}                       # {"cash": 10.0}: money that could not be paid yet (no purse, a fault)

    # -- the table --
    def table(self) -> dict:
        if self._table is None:
            self._table = load_table()
        return self._table

    # -- paying --
    def grant(self, reward, why: str = "", by_mail: bool = False) -> dict:
        """Hand a reward out. -> what was really given now (a reward dict; empty when it went into a letter).
        With `by_mail` and a mail object the whole reward becomes one letter and nothing is given here."""
        reward = clean(reward)
        if not reward:
            return {}
        if by_mail and self.mail is not None:
            try:
                self.mail.send(SENDER, why or "A reward", reward)
            except Exception as ex:  # noqa: BLE001 - a letter that cannot be written must not lose the reward
                log.warning("[REWARD] the letter for %r failed (%s: %s): handed over at once", why, type(ex).__name__, ex)
            else:
                self._tell(why, reward, "mail")
                return {}
        given: dict = {}
        money = reward.get("money") or {}
        if money and self._pay(money):
            given["money"] = dict(money)
        elif money:                                      # FOUND 24 Dec: it was only logged and lost, the name already marked paid
            for name, amount in money.items():
                self.owed_money[name] = round(self.owed_money.get(name, 0.0) + float(amount), 2)
        for key in reward.get("recipes") or ():
            self.known_recipes.add(key)
            given.setdefault("recipes", []).append(key)
        self.settle()                                    # what was owed before comes first
        for key, count in reward.get("items") or ():
            if self._give(key, count):
                given.setdefault("items", []).append([key, count])
            else:
                self.owed.append([key, count])
        self._say(why, given, self.owed)
        self._tell(why, reward, "now")
        return given

    def settle(self) -> int:
        """Try again to hand over what did not fit. -> how many stacks went in."""
        still, went = [], 0
        if self.owed_money and self._pay(self.owed_money):
            self.owed_money = {}
        for key, count in self.owed:
            if self._give(key, count):
                went += 1
            else:
                still.append([key, count])
        self.owed = still
        return went

    def _pay(self, money: dict) -> bool:
        if self.purse is None:
            log.warning("[REWARD] no purse: %s is not paid", money)
            return False
        try:
            from .purse import CURRENCY
            rows = [(CURRENCY[name], amount) for name, amount in money.items()]      # a name nobody knows: before anything is paid
            for key, amount in rows:
                self.purse.amounts[key] = round(self.purse.amounts.get(key, 0.0) + float(amount), 2)
            return True
        except Exception as ex:  # noqa: BLE001
            log.warning("[REWARD] the money %s was not paid: %s: %s", money, type(ex).__name__, ex)
            return False

    def _give(self, key: str, count: float) -> bool:
        if self.giver is None:
            return False
        try:
            self.giver.give(key, count)
            self.unknown.discard(key)
            return True
        except Exception as ex:  # noqa: BLE001 - give() raises for a full backpack or a name it does not know
            from .mail import FULL
            (self.unknown.discard if FULL.search(str(ex)) else self.unknown.add)(key)
            log.info("[REWARD] %g %s is owed: %s", count, key, ex)
            return False

    def _say(self, why: str, given: dict, owed: list) -> None:
        lines = getattr(self.chat, "lines", None)
        if lines is None:
            return
        parts = [f"{amount:g} {name}" for name, amount in (given.get("money") or {}).items()]
        parts += [f"{count:g} {key}" for key, count in given.get("items") or ()]
        parts += [f"recipe {key}" for key in given.get("recipes") or ()]
        text = f"Reward{' for ' + why if why else ''}: " + (", ".join(parts) if parts else "nothing yet")
        keys = {key for key, _count in owed}
        if keys - self.unknown:
            text += ". The backpack is full: the rest is kept for you."
        if keys & self.unknown:
            text += f". This server cannot give {', '.join(sorted(keys & self.unknown))}: it is kept for you."
        lines.append(text)

    @staticmethod
    def _tell(why: str, reward: dict, way: str) -> None:
        try:
            from . import events
            events.tell("reward", source=str(why), reward=reward, way=way)
        except Exception as ex:  # noqa: BLE001
            log.warning("[REWARD] could not tell the reward: %s: %s", type(ex).__name__, ex)

    # -- listening --
    def on_event(self, what, facts) -> None:
        """A finished challenge or job pays what the table says, once. Never raises."""
        try:
            if what not in ("challenge", "job") or not isinstance(facts, dict) or facts.get("state") != "done":
                return
            name = facts.get("name")
            if not isinstance(name, str) or not name:
                return
            if what == "job" and facts.get("reward"):    # jobs.py rolled it and tells "done" once for each job: the title is
                self._pay_job(name, facts)               # no mark, for the same job is offered again on another day
                return
            mark = f"{what}:{name}"
            if mark in self.paid:
                return
            row = (self.table().get(what) or {}).get(name)
            if not isinstance(row, dict) or not clean(row.get("reward")):
                return
            self.paid.add(mark)                          # before paying: a fault half way must not pay twice
            self.grant(row["reward"], why=name, by_mail=bool(row.get("by_mail")))
        except Exception:  # noqa: BLE001 - a counting fault must not stop a shot or a craft
            log.exception("[REWARD] the reward for %r failed", facts)

    def _pay_job(self, title: str, facts: dict) -> None:
        """{"coins_gold": 40, "currency_cash_dollars": 13, "ammo_...": 5} -> one letter from the job board. OURS: it is there at
        once; the game's mail takes 600 s (READ)."""
        from .purse import MONEY_ITEMS
        reward: dict = {"money": {}, "items": []}
        for key, count in facts["reward"].items():
            if key in MONEY_ITEMS:
                name, worth = MONEY_ITEMS[key]
                reward["money"][name] = reward["money"].get(name, 0.0) + count * worth
            else:
                reward["items"].append([key, count])
        reward, letter = clean(reward), facts.get("mail") or {}
        if not reward:
            return
        if self.mail is not None:
            try:
                self.mail.send(letter.get("sender") or SENDER, letter.get("subject") or title, reward, text=title)
                self._tell(title, reward, "mail")
                return
            except Exception as ex:  # noqa: BLE001 - as in grant(): a letter that cannot be written must not lose the pay
                log.warning("[REWARD] the letter for the job %r failed (%s: %s): handed over at once", title, type(ex).__name__, ex)
        self.grant(reward, why=title)

    # -- saving --
    def dump(self) -> dict:
        return {"paid": sorted(self.paid), "recipes": sorted(self.known_recipes), "owed": [list(row) for row in self.owed],
                "owed_money": dict(self.owed_money)}

    def load(self, data) -> None:
        data = data if isinstance(data, dict) else {}
        self.paid = {str(mark) for mark in data.get("paid") or ()}
        self.known_recipes = {str(key) for key in data.get("recipes") or ()}
        self.owed = [row for row in (clean({"items": data.get("owed") or []}).get("items") or [])]
        self.owed_money = {}
        for name, amount in (data.get("owed_money") or {}).items():
            try:
                if str(name) in MONEY_NAMES and float(amount) > 0:
                    self.owed_money[str(name)] = round(float(amount), 2)
            except (TypeError, ValueError):
                log.warning("[REWARD] a saved owed amount was left out: %s %r", name, amount)


def from_env(giver=None, purse=None, chat=None, mail=None) -> Rewards | None:
    """Rewards that listen to finished challenges and jobs, or None without ALTA_REWARDS."""
    if not _on(switches.text("ALTA_REWARDS")):
        return None
    rewards = Rewards(giver, purse, chat, mail=mail)
    from . import events
    events.listen(rewards.on_event, "challenge", "job")
    return rewards
