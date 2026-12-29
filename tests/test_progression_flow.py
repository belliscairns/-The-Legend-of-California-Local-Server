"""The progression modules of team B, wired together the way the server will wire them (23 December 2026).

    PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe tests/test_progression_flow.py

events -> rewards, tiers, mail -> the keeper: seven company challenges done, the rewards paid once, tier 2 told, the ranch
unlocked; a job done, its reward a letter, the letter taken, the things given; all of it written to a temporary folder and
read by a fresh set of objects, which pay nothing twice. Giver, purse and chat are stand-ins: no server, no port, no game.

A part whose module is not there yet prints SKIPPED with the reason and does not fail, so this file is of use before the
others are finished and complete after. What it holds the modules to is the contract of the team's plan, and four numbers READ
in the game's own files (STUI_ChallengeSet_Ranch_Tier1 to 4: 10 challenges of which 7 are needed, 17/14, 14/11, 14 and no
next tier; DR_RanchPanel state 33: the ranch from tier 2)."""
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

SWITCHES = ("ALTA_REWARDS", "ALTA_MAIL", "ALTA_PROGRESSION", "ALTA_SAVE")
DATA = Path(__file__).resolve().parents[1] / "data"
GAME_TIERS = {1: (10, 7), 2: (17, 14), 3: (14, 11), 4: (14, None)}     # READ, see the text above
CASH, COINS = 771, 849                                                   # purse.CURRENCY


class Skipped(Exception):
    pass


def module(name):
    """ds.world.<name>, or Skipped with the reason."""
    try:
        return importlib.import_module(f"ds.world.{name}")
    except ModuleNotFoundError as ex:
        if ex.name != f"ds.world.{name}":
            raise
        raise Skipped(f"ds/world/{name}.py is not written yet")


def table(name):
    path = DATA / name
    if not path.is_file():
        raise Skipped(f"data/{name} is not written yet")
    return json.loads(path.read_text(encoding="utf-8"))


# --- stand-ins for what the server has -----------------------------------------------------------------------------------
class Giver:
    """give.Giver: give(name, count) -> a sentence; try_give the same and never raises."""

    def __init__(self):
        self.given = []

    def give(self, name, count=1.0):
        self.given.append((str(name), float(count)))
        return f"Given: {count:g} {name}"

    try_give = give

    def total(self):
        out = {}
        for name, count in self.given:
            out[name] = out.get(name, 0.0) + count
        return out


class Purse:
    """purse.Purse: `amounts`, by the currency's number."""

    def __init__(self):
        self.amounts = {CASH: 0.0, COINS: 0.0}
        self.version = 0


class Chat:
    """Whatever the modules say to the player ends in `lines`."""

    def __init__(self):
        self.lines = []

    def say(self, text, *_, **__):
        self.lines.append(str(text))

    add = tell = line = write = say


class Ears:
    """Listens to what team B tells."""

    def __init__(self, events):
        self.heard = []
        events.listen(self, "tier", "reward", "mail")

    def __call__(self, what, facts):
        self.heard.append((what, dict(facts)))

    def of(self, what):
        return [facts for kind, facts in self.heard if kind == what]


def listening(events, thing, *kinds):
    """The object's on_event hears these kinds: registered here unless its own module did that already."""
    mine = [f for f, _ in events._listeners if getattr(f, "__self__", None) is thing]
    if not mine and hasattr(thing, "on_event"):
        events.listen(thing.on_event, *kinds)


class Set:
    """One whole set of the objects, as the server would make them, around its own stand-ins."""

    def __init__(self):
        events = self.events = module("events")
        events.forget()
        self.giver, self.purse, self.chat = Giver(), Purse(), Chat()
        self.ears = Ears(events)
        self.missing = {}                                # the part that is not written yet -> why
        self.mail = self._made("mail", lambda m: m.Mail(self.giver, self.purse, self.chat))
        self.rewards = self._made("rewards", lambda m: m.Rewards(self.giver, self.purse, self.chat, mail=self.mail))
        self.tiers = self._made("tiers", lambda m: m.Tiers())
        listening(events, self.rewards, "challenge", "job")
        listening(events, self.tiers, "challenge")

    def _made(self, name, make):
        try:
            return make(module(name))
        except Skipped as ex:
            self.missing[name] = str(ex)
            return None

    def need(self, *names):
        """Skipped unless all of these parts are there."""
        why = [self.missing[name] for name in names if name in self.missing]
        if why:
            self.events.forget()
            raise Skipped("; ".join(why))

    def parts(self):
        return {name: thing for name in ("rewards", "mail", "tiers") if (thing := getattr(self, name)) is not None}

    def paid(self):
        """Everything that has left the server's hands, to compare before and after."""
        return (dict(self.giver.total()), dict(self.purse.amounts), len(full(self.mail.waiting())) if self.mail else 0,
                len(self.ears.of("reward")), sorted(self.rewards.known_recipes) if self.rewards else [])

    def keeper(self, path):
        keeper = module("progress_save").ProgressKeeper(path)
        for name, thing in self.parts().items():
            keeper.add(name, thing.dump, thing.load)
        return keeper


def no_switches():
    for name in SWITCHES:
        os.environ.pop(name, None)


def company(tier):
    """The company challenges of one tier in the rewards table, by name."""
    rows = table("progression_rewards.json")["challenge"]
    return [name for name, row in rows.items()
            if row.get("set") == "company" and row.get("tier") == tier and "kind" not in row]   # "kind": a reward of the whole set


def seven():
    """Seven company challenges of tier 1: those of the table first (they may have a reward), and names of our own up to
    seven when the table lists only the ones that pay (in the game nine of the ten of tier 1 pay nothing by themselves)."""
    try:
        names = company(1)[:7]
    except Skipped:
        names = []
    return names + [f"flow_test_company_{n}" for n in range(7 - len(names))]


def a_reward(reward, where):
    assert isinstance(reward, dict) and set(reward) <= {"money", "items", "recipes"}, f"{where}: {reward!r}"
    money = reward.get("money", {})
    assert isinstance(money, dict) and set(money) <= {"cash", "coins"}, f"{where}: money {money!r}"
    assert all(isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 for v in money.values()), f"{where}: {money!r}"
    for item in reward.get("items", []):
        assert isinstance(item, (list, tuple)) and len(item) == 2 and isinstance(item[0], str) and item[0], f"{where}: {item!r}"
        assert isinstance(item[1], (int, float)) and not isinstance(item[1], bool) and item[1] > 0, f"{where}: {item!r}"
    assert all(isinstance(r, str) and r for r in reward.get("recipes", [])), f"{where}: recipes"


def empty(reward):
    return not (any(reward.get("money", {}).values()) or reward.get("items") or reward.get("recipes"))


def full(letters):
    """The letters that still hold something (a letter that was taken may stay in the box, empty)."""
    return [letter for letter in letters if not empty(letter["reward"])]


# --- the tests -----------------------------------------------------------------------------------------------------------
def test_everything_is_off_without_its_switch():
    no_switches()
    events = module("events")
    events.forget()
    made, skipped = {}, []
    for name, make in (("rewards", lambda m: m.from_env(Giver(), Purse(), Chat())),
                       ("mail", lambda m: m.from_env(Giver(), Purse(), Chat())),
                       ("tiers", lambda m: m.from_env()),
                       ("progress_save", lambda m: m.from_env())):
        try:
            made[name] = make(module(name))
        except Skipped as ex:
            skipped.append(str(ex))
    assert all(thing is None for thing in made.values()), f"made without a switch: {made}"
    assert not events._listeners, "a module listens although its switch is off"
    if skipped:
        raise Skipped(f"checked {sorted(made) or 'nothing'}; " + "; ".join(skipped))


def test_the_tier_table_is_the_games():
    tiers = {row["tier"]: row for row in table("company_tiers.json")["tiers"]}
    assert sorted(tiers) == [1, 2, 3, 4], sorted(tiers)
    for number, (challenges, needed) in GAME_TIERS.items():
        row = tiers[number]
        assert (row["challenges"], row["needed"]) == (challenges, needed), f"tier {number}: {row}"
        assert isinstance(row["name"], str) and isinstance(row["unlocks"], list), row
    assert "ranch" in tiers[2]["unlocks"] and "ranch" not in tiers[1]["unlocks"], "the ranch comes with tier 2"


def test_the_rewards_table_has_the_agreed_shape():
    rewards = table("progression_rewards.json")
    assert set(rewards) >= {"challenge", "job"}, sorted(rewards)
    for kind in ("challenge", "job"):
        for name, row in rewards[kind].items():
            where = f"{kind} {name}"
            assert isinstance(row.get("by_mail"), bool) and isinstance(row.get("source"), str) and row["source"], where
            a_reward(row.get("reward"), where)
            if kind == "challenge":
                assert row.get("set") in ("company", "personal") and row.get("tier") in (1, 2, 3, 4), where
    for number, (challenges, _) in GAME_TIERS.items():
        assert len(company(number)) <= challenges, f"tier {number}: {len(company(number))} company challenges, the game has {challenges}"


def test_seven_company_challenges_make_tier_two():
    no_switches()
    s = Set()
    s.need("tiers")
    events = s.events
    try:
        rows = table("progression_rewards.json")["challenge"]
    except Skipped:
        rows = {}
    first = seven()
    personal = next((name for name, row in rows.items() if row.get("set") == "personal"), "a personal one")
    assert s.tiers.tier == 1 and not s.tiers.unlocked("ranch") and not s.tiers.done
    events.tell("challenge", name=personal, set="personal", tier=1, state="done")
    assert not s.tiers.done and s.tiers.tier == 1, "a personal challenge does not count for the company"
    before = s.paid()
    for count, name in enumerate(first, 1):
        events.tell("challenge", name=name, set="company", tier=1, state="done")
        assert s.tiers.tier == (2 if count == 7 else 1), f"after {count} challenges the tier is {s.tiers.tier}"
    assert s.tiers.done == set(first) and s.tiers.unlocked("ranch")
    assert [facts.get("tier") for facts in s.ears.of("tier")] == [2], s.ears.of("tier")
    with_reward = [name for name in first if name in rows and not empty(rows[name]["reward"])]
    told = s.ears.of("reward")
    for facts in told:
        assert isinstance(facts.get("source"), str) and facts.get("way") in ("now", "mail"), facts
        a_reward(facts.get("reward"), "a reward that was told")
    if with_reward and s.rewards is not None:
        assert s.paid() != before, f"{with_reward} have a reward and nothing was handed out"
    once = s.paid()
    for name in first:                                   # told again: a challenge pays once, a tier is reached once
        events.tell("challenge", name=name, set="company", tier=1, state="done")
    assert s.paid() == once, "a challenge that is told twice pays twice"
    assert [facts.get("tier") for facts in s.ears.of("tier")] == [2] and s.tiers.tier == 2
    assert isinstance(s.tiers.status(), str) and s.tiers.status()
    events.forget()
    if s.missing or not rows:
        raise Skipped("the tier part passed; the paying was not checked: "
                      + "; ".join(list(s.missing.values()) + ([] if rows else ["data/progression_rewards.json is not written yet"])))


def test_a_job_pays_by_letter():
    no_switches()
    s = Set()
    s.need("mail", "rewards")
    events, jobs = s.events, table("progression_rewards.json")["job"]
    name = next((n for n, row in jobs.items() if not empty(row["reward"])), None)
    if name is None:
        raise Skipped("no job in data/progression_rewards.json has a reward")
    row = jobs[name]
    nothing = s.paid()
    events.tell("job", name=name, state="taken")
    assert s.paid() == nothing and not s.mail.waiting() and not s.giver.given, "taking a job pays nothing"
    events.tell("job", name=name, state="done")
    if not row["by_mail"]:
        assert s.giver.given or any(s.purse.amounts.values()) or s.rewards.known_recipes, "the job paid nothing"
        events.forget()
        raise Skipped(f"job {name} is marked by_mail false (the game mails every job reward, DR_JobManager 39 and 41): "
                      "the letter part was not run")
    letters = s.mail.waiting()
    assert len(letters) == 1 and not s.giver.given and not any(s.purse.amounts.values()), "a letter, and nothing in the hands yet"
    letter = letters[0]
    assert {"id", "sender", "subject", "reward", "text", "read"} <= set(letter), sorted(letter)
    a_reward(letter["reward"], "the letter")
    assert [f.get("state") for f in s.ears.of("mail")] == ["arrived"] and s.ears.of("mail")[0].get("id") == letter["id"]
    assert isinstance(s.mail.command("/mail"), str) and s.mail.command("hello") is None
    taken = s.mail.take(letter["id"])
    assert len(taken) == 1 and all(empty(left["reward"]) for left in s.mail.waiting()), "taken, and nothing is left in it"
    a_reward(taken[0], "what the letter handed out")
    want = {}
    for key, count in row["reward"].get("items", []):
        want[key] = want.get(key, 0.0) + count
    assert s.giver.total() == want, f"given {s.giver.total()}, the job pays {want}"
    money = row["reward"].get("money", {})
    assert (s.purse.amounts[CASH], s.purse.amounts[COINS]) == (money.get("cash", 0.0), money.get("coins", 0.0)), s.purse.amounts
    assert [f.get("state") for f in s.ears.of("mail")] == ["arrived", "taken"]
    once = s.paid()
    assert s.mail.take() == [] and s.mail.take(letter["id"]) == [] and s.paid() == once, "a letter is taken once"
    events.forget()


def test_saved_and_loaded_nothing_is_paid_twice():
    no_switches()
    s = Set()
    module("progress_save")
    if not s.parts():
        s.need("rewards", "mail", "tiers")
    events = s.events
    first = seven()
    for name in first:
        events.tell("challenge", name=name, set="company", tier=1, state="done")
    kept = None
    if s.mail is not None:
        kept = s.mail.send("The test", "A letter that waits", {"items": [["stone", 2]]}, "Kept over the restart.")
        assert isinstance(kept, int) and any(letter["id"] == kept for letter in s.mail.waiting())
        if s.rewards is None:
            assert not s.giver.given, "a letter that is sent gives nothing before it is taken"
    held = dict(s.giver.total())                         # what the first server handed out; the new one starts with empty hands
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "progress.json"
        s.keeper(path).save()
        assert path.is_file() and path.stat().st_size > 0, "the keeper wrote nothing"
        old = {name: thing.dump() for name, thing in s.parts().items()}
        json.dumps(old)                                  # what is dumped has to be plain data
        waiting = s.mail.waiting() if s.mail else []
        n = Set()                                        # a new server: new objects, empty hands
        assert n.tiers is None or n.tiers.tier == 1
        assert sorted(n.keeper(path).load()) == sorted(old), "not every part came back"
    assert {name: thing.dump() for name, thing in n.parts().items()} == old, "what was loaded is not what was saved"
    if n.tiers is not None:
        assert n.tiers.tier == 2 and n.tiers.done == set(first) and n.tiers.unlocked("ranch")
    if n.rewards is not None:
        assert sorted(n.rewards.known_recipes) == sorted(s.rewards.known_recipes)
    assert not n.giver.given and not any(n.purse.amounts.values()) and not n.ears.heard, "loading hands nothing out and tells nothing"
    before = n.paid()
    for name in first:                                   # the other swarm may tell them again after a restart
        n.events.tell("challenge", name=name, set="company", tier=1, state="done")
    assert n.paid() == before and not n.ears.of("tier"), "paid or advanced a second time after loading"
    if n.mail is not None:
        assert n.mail.waiting() == waiting and any(letter["id"] == kept for letter in full(waiting)), \
            "the letters that waited are not the same after loading"
        assert len(n.mail.take(kept)) == 1 and n.giver.total().get("stone") == 2.0, "the letter that waited is still to be taken"
    n.events.forget()
    del held
    if n.missing:
        raise Skipped(f"saved and loaded {sorted(old)}; not there yet: " + "; ".join(n.missing.values()))


if __name__ == "__main__":
    failed = skipped = 0
    for name, fn in list(globals().items()):
        if not name.startswith("test_"):
            continue
        try:
            fn()
            print("ok     ", name)
        except Skipped as ex:
            skipped += 1
            print("SKIPPED", name, "-", ex)
        except Exception as ex:  # noqa: BLE001 - every part is run, each failure is shown
            failed += 1
            print("FAILED ", name, "-", type(ex).__name__, ex)
        finally:
            no_switches()
    print(f"{failed} failed, {skipped} skipped")
    sys.exit(1 if failed else 0)
