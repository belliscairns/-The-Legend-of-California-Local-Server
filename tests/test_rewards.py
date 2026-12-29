"""Rewards (ds/world/rewards.py): paid once, nothing lost, by letter when the game does so. No game, no port."""
import os
import sys

from ds.world import events, rewards
from ds.world.purse import CURRENCY

CASH, COINS = CURRENCY["cash"], CURRENCY["coins"]
TABLE = {"challenge": {"first": {"reward": {"items": [["cloth", 10]], "money": {"cash": 5}}, "by_mail": False},
                       "posted": {"reward": {"items": [["jerky", 2]]}, "by_mail": True},
                       "empty": {"reward": {}, "by_mail": False}},
         "job": {"hunt": {"reward": {"money": {"coins": 30}}, "by_mail": True}}}


class Giver:
    def __init__(self, room=99):
        self.given, self.room = [], room

    def give(self, name, count=1.0):
        if name == "no_such_thing":
            raise ValueError("no such thing")
        if len(self.given) >= self.room:
            raise ValueError("the backpack is full")
        self.given.append((name, float(count)))
        return "Given"


class Purse:
    def __init__(self):
        self.amounts = {CASH: 0.0, COINS: 0.0}


class Chat:
    def __init__(self):
        self.lines = []


class Mail:
    def __init__(self):
        self.sent = []

    def send(self, sender, subject, reward, text=""):
        self.sent.append((sender, subject, reward))
        return len(self.sent)


def make(mail=None, room=99):
    events.forget()
    r = rewards.Rewards(Giver(room), Purse(), Chat(), mail=mail, table=TABLE)
    heard = []
    events.listen(lambda what, facts: heard.append(facts), "reward")
    events.listen(r.on_event, "challenge", "job")
    return r, heard


def test_items_money_and_recipes_arrive():
    r, heard = make()
    given = r.grant({"items": [["cloth", 10]], "money": {"cash": 5, "coins": 2}, "recipes": ["biscuits"]}, why="a test")
    assert r.giver.given == [("cloth", 10.0)] and r.purse.amounts == {CASH: 5.0, COINS: 2.0}
    assert r.known_recipes == {"biscuits"} and given["items"] == [["cloth", 10.0]] and given["recipes"] == ["biscuits"]
    assert len(heard) == 1 and heard[0]["way"] == "now" and heard[0]["source"] == "a test"
    assert r.chat.lines and "cloth" in r.chat.lines[0]


def test_by_mail_goes_to_the_mail_only():
    mail = Mail()
    r, heard = make(mail)
    events.tell("challenge", name="posted", set="company", tier=1, state="done")
    assert len(mail.sent) == 1 and mail.sent[0][2] == {"items": [["jerky", 2.0]]}
    assert not r.giver.given and not any(r.purse.amounts.values()) and heard[0]["way"] == "mail"


def test_by_mail_without_mail_is_handed_over():
    r, heard = make(None)
    events.tell("job", name="hunt", state="done")
    assert r.purse.amounts[COINS] == 30.0 and heard[0]["way"] == "now"


def test_nothing_is_paid_twice_also_after_loading():
    r, _ = make()
    for _ in range(3):
        events.tell("challenge", name="first", set="company", tier=1, state="done")
    assert r.giver.given == [("cloth", 10.0)] and r.purse.amounts[CASH] == 5.0
    saved = r.dump()
    n, _ = make()
    n.load(saved)
    events.tell("challenge", name="first", set="company", tier=1, state="done")
    assert not n.giver.given and n.purse.amounts[CASH] == 0.0 and n.paid == r.paid


def test_a_full_backpack_loses_nothing():
    r, _ = make(room=0)
    given = r.grant({"items": [["cloth", 10], ["jerky", 2]], "money": {"cash": 1}})
    assert "items" not in given and r.owed == [["cloth", 10.0], ["jerky", 2.0]] and r.purse.amounts[CASH] == 1.0
    saved = r.dump()
    n, _ = make()
    n.load(saved)
    assert n.owed == r.owed and n.settle() == 2 and n.giver.given == [("cloth", 10.0), ("jerky", 2.0)] and not n.owed


def test_unknown_names_and_states_do_nothing():
    r, heard = make()
    events.tell("challenge", name="nobody knows", set="company", tier=1, state="done")
    events.tell("challenge", name="empty", set="company", tier=1, state="done")
    events.tell("job", name="hunt", state="taken")
    assert not r.giver.given and not any(r.purse.amounts.values()) and not heard and not r.paid


def test_a_fault_never_raises():
    r, _ = make()
    for facts in (None, 5, {}, {"name": 7, "state": "done"}, {"name": "first"}):
        r.on_event("challenge", facts)
    r.on_event("challenge", {"name": "first", "state": "done", "extra": object()})
    assert rewards.clean({"money": {"cash": "x", "gems": 4}, "items": [["a"], ["b", -1], 7], "recipes": [3]}) == {}
    r.grant({"items": [["no_such_thing", 1]]})
    assert r.owed == [["no_such_thing", 1.0]]            # kept, not lost


def test_the_switch():
    events.forget()
    os.environ.pop("ALTA_REWARDS", None)
    assert rewards.from_env() is None and not events._listeners
    os.environ["ALTA_REWARDS"] = "1"
    try:
        assert isinstance(rewards.from_env(Giver(), Purse(), Chat()), rewards.Rewards) and len(events._listeners) == 1
    finally:
        os.environ.pop("ALTA_REWARDS", None)
        events.forget()


def test_the_real_table_reads():
    table = rewards.load_table()
    for kind in ("challenge", "job"):
        for name, row in table[kind].items():
            assert rewards.clean(row["reward"]) or row["reward"] == {}, (kind, name)


if __name__ == "__main__":
    failed = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print("ok  ", name)
            except Exception as ex:  # noqa: BLE001
                failed += 1
                print("FAIL", name, type(ex).__name__, ex)
    print("all rewards tests passed" if not failed else f"{failed} failed")
    sys.exit(1 if failed else 0)
