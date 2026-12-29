"""Letters that carry a reward by post (ds/world/mail.py), with stand-ins for the backpack,
the purse and the chat.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_mail.py"""
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, mail as M  # noqa: E402
from ds.world.mail import Mail  # noqa: E402
from ds.world.purse import CURRENCY  # noqa: E402


class FakeGiver:
    """A backpack of `room` stacks. give() adds a stack or raises when it is full or the item
    is unknown, exactly as ds/world/give.py's give() is all-or-nothing per call."""

    def __init__(self, room=10, known=None):
        self.room = room
        self.known = known                               # None: everything is known
        self.given = []                                  # [(key, count)] actually put in

    def give(self, key, count):
        if self.known is not None and key not in self.known:
            raise ValueError(f"no such item {key}")
        if len(self.given) >= self.room:
            raise ValueError("the backpack has no room")
        self.given.append((key, count))
        return f"Given: {count:g} {key}"


class FakePurse:
    def __init__(self):
        self.amounts = {}

    def of(self, name):
        return self.amounts.get(CURRENCY[name], 0.0)


class FakeChat:
    def __init__(self):
        self.lines = []


REWARD = {"money": {"cash": 25, "coins": 100}, "items": [["potato", 4], ["stone", 2]],
          "recipes": ["pistol"]}


def fresh():
    events.forget()
    return Mail(FakeGiver(), FakePurse(), FakeChat())


def test_a_letter_arrives_is_listed_and_tells_an_event():
    heard = []
    events.forget()
    events.listen(lambda what, facts: heard.append((what, facts)), "mail")
    chat = FakeChat()
    post = Mail(FakeGiver(), FakePurse(), chat)
    number = post.send("Barney's Jobs", "Reward: deliver the crates", REWARD, "Thanks, partner.")
    assert number == 1
    waiting = post.waiting()
    assert len(waiting) == 1 and waiting[0]["sender"] == "Barney's Jobs"
    assert waiting[0]["reward"]["money"] == {"cash": 25.0, "coins": 100.0}
    assert chat.lines and "Barney's Jobs" in chat.lines[0]        # arrival line in the chat
    assert ("mail", {"state": "arrived", "id": 1}) in heard       # told the event list
    listing = post.command("/mail")
    assert "Reward: deliver the crates" in listing and "1." in listing
    events.forget()
    print("a letter arrives, is listed, puts a chat line and tells 'mail' arrived: OK")


def test_take_gives_items_and_money_once():
    heard = []
    events.forget()
    events.listen(lambda what, facts: heard.append((what, facts)), "mail")
    giver, purse = FakeGiver(), FakePurse()
    post = Mail(giver, purse, FakeChat())
    post.send("Company", "Payout", REWARD)
    handed = post.take(1)
    assert len(handed) == 1
    assert handed[0]["money"] == {"cash": 25.0, "coins": 100.0}
    assert sorted(handed[0]["items"]) == [["potato", 4.0], ["stone", 2.0]]
    assert handed[0]["recipes"] == ["pistol"]
    assert purse.of("cash") == 25.0 and purse.of("coins") == 100.0
    assert set(giver.given) == {("potato", 4.0), ("stone", 2.0)}
    assert ("mail", {"state": "taken", "id": 1}) in heard
    # Taking the same letter again hands out nothing and does not pay twice.
    assert post.take(1) == []
    assert purse.of("cash") == 25.0 and len(giver.given) == 2
    assert post.waiting()[0]["reward"] == {}              # the letter is empty now
    events.forget()
    print("take hands out items, money and recipes exactly once: OK")


def test_a_full_backpack_keeps_the_rest_attached():
    giver = FakeGiver(room=1)                             # room for a single stack
    post = Mail(giver, FakePurse(), FakeChat())
    post.send("Company", "Three things", {"items": [["potato", 1], ["stone", 1], ["wood", 1]]})
    handed = post.take(1)
    assert len(handed[0]["items"]) == 1                   # only one fit
    left = post.waiting()[0]["reward"]["items"]
    assert len(left) == 2                                 # nothing lost: two stacks stay attached
    # Make room and take again: the rest comes through.
    giver.room = 9
    handed2 = post.take(1)
    assert len(handed2[0]["items"]) == 2
    assert post.waiting()[0]["reward"] == {}
    assert len(giver.given) == 3                          # all three, none ever dropped
    print("a full backpack keeps the rest attached until there is room, nothing is lost: OK")


def test_an_unknown_item_is_never_lost():
    giver = FakeGiver(known={"potato"})                  # "mystery" is not a real item
    post = Mail(giver, FakePurse(), FakeChat())
    post.send("Company", "Odd box", {"items": [["potato", 1], ["mystery", 1]]})
    post.take(1)
    left = post.waiting()[0]["reward"]["items"]
    assert left == [["mystery", 1.0]]                     # the unknown stack stays attached
    assert giver.given == [("potato", 1.0)]
    print("an item the backpack refuses stays attached instead of vanishing: OK")


def test_take_all():
    giver, purse = FakeGiver(), FakePurse()
    post = Mail(giver, purse, FakeChat())
    post.send("A", "one", {"money": {"coins": 10}})
    post.send("B", "two", {"items": [["stone", 5]]})
    post.send("C", "three", {})                           # nothing attached
    handed = post.take(None)
    assert len(handed) == 2                               # the empty letter gives nothing
    assert purse.of("coins") == 10.0 and giver.given == [("stone", 5.0)]
    print("take all empties every letter that has something: OK")


def test_ids_survive_dump_and_load():
    post = fresh()
    post.send("A", "one", {"money": {"coins": 5}})
    post.send("B", "two", REWARD)
    post.take(1)                                          # read + emptied; its mark must survive
    saved = post.dump()
    again = Mail(FakeGiver(), FakePurse(), FakeChat())
    again.load(saved)
    assert [l["id"] for l in again.waiting()] == [1, 2]
    assert again.waiting()[0]["read"] is True and again.waiting()[0]["reward"] == {}
    assert again.waiting()[1]["reward"]["recipes"] == ["pistol"]
    # The next id keeps growing past what was restored.
    assert again.send("C", "three", {}) == 3
    print("ids, read marks and what is still attached survive dump and load: OK")


def test_one_stack_out_of_a_letter():
    """take_part (the game's own grid in the mail window, swarm 18): so many of one kind, the money and the recipes with the
    first; what was handed out is kept in `taken`, over a save too; a full backpack changes nothing."""
    heard = []
    events.forget()
    events.listen(lambda what, facts: heard.append((what, facts)), "mail")
    giver, purse = FakeGiver(), FakePurse()
    post = Mail(giver, purse, FakeChat())
    number = post.send("Company", "Box", {"money": {"cash": 25}, "items": [["potato", 4], ["stone", 2], ["potato", 1]],
                                          "recipes": ["pistol"]})
    letter = post.letters[0]
    handed = post.take_part(number, "potato", 3)
    assert handed == {"money": {"cash": 25.0}, "items": [["potato", 3.0]], "recipes": ["pistol"]}, handed
    assert giver.given == [("potato", 3.0)] and purse.of("cash") == 25.0
    assert letter.items == [["potato", 1.0], ["stone", 2.0], ["potato", 1.0]] and letter.taken == [["potato", 3.0]]
    assert not letter.money and not letter.recipes and letter.read and ("mail", {"state": "taken", "id": number}) in heard
    assert post.take_part(number, "potato", 2) == {"items": [["potato", 1.0], ["potato", 1.0]]}, "over two rows of the letter"
    assert letter.items == [["stone", 2.0]] and letter.taken == [["potato", 5.0]]
    assert post.take_part(number, "potato", 1) == {} and post.take_part(number, "cloth", 1) == {} and post.take_part(99, "stone", 1) == {}
    assert post.take_part(number, "stone", 0) == {} and letter.items == [["stone", 2.0]]
    again = Mail(FakeGiver(room=0), FakePurse(), FakeChat())
    again.load(post.dump())
    kept = again.letters[0]
    assert kept.taken == [["potato", 5.0]] and kept.items == [["stone", 2.0]], "what was taken is saved with the letter"
    assert again.take_part(number, "stone", 2) == {} and kept.items == [["stone", 2.0]] and kept.taken == [["potato", 5.0]], \
        "a full backpack: it stays in the letter"
    assert post.take(number) == [{"items": [["stone", 2.0]]}] and letter.taken == [["potato", 5.0], ["stone", 2.0]]
    post.send("Company", "Plain", {"items": [["stone", 1]]})
    assert "taken" not in post.letters[1].dump(), "a letter nothing was taken from is saved as before"
    events.forget()
    print("one stack out of a letter: its count, money and recipes with the first, kept in `taken` and saved: OK")


def test_command_answers():
    post = fresh()
    post.send("Barney", "Payout", {"money": {"coins": 100}})
    assert post.command("hello there") is None            # not a mail line
    assert post.command("/mail").startswith("Mail:")
    assert "100 coins" in post.command("/mail")
    assert post.command("/mail take 9") == "There is no letter 9."
    took = post.command("/mail take 1")
    assert took.startswith("Took") and "100 coins" in took
    assert post.command("/mail") == "No mail."            # read and empty: hidden
    assert post.command("/mail take") == "Nothing to take."
    assert "take 3" in post.command("/mail wobble")       # a hint for an odd sub-command
    print("the chat commands /mail and /mail take answer sensibly: OK")


def test_from_env_off_by_default():
    for value in ("", "0", "off"):
        os.environ["ALTA_MAIL"] = value
        assert M.from_env(FakeGiver(), FakePurse(), FakeChat()) is None
    os.environ["ALTA_MAIL"] = "1"
    try:
        assert isinstance(M.from_env(FakeGiver(), FakePurse(), FakeChat()), Mail)
    finally:
        os.environ.pop("ALTA_MAIL", None)
    print("from_env is None unless ALTA_MAIL is set: OK")


if __name__ == "__main__":
    logging.basicConfig(level=logging.ERROR)
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("all mail tests passed")
