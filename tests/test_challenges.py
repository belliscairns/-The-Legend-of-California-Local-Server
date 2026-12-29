"""The challenge tracker (ds/world/challenges.py) against the game's own table (data/challenges.json).

No server and no game: the events are told here, the way combat.py, crafting.py and the others are to tell them.
Standalone: `python tests/test_challenges.py`."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import challenges, events  # noqa: E402

AXE = "/Game/Alta/Gameplay/WorldObjects/Items/Tools/DCR_Tool_Axe_T1.DCR_Tool_Axe_T1"     # as weapons.Weapon.asset names it


class On:
    """A tracker with the switch on, its chat lines and the "challenge" events it told."""

    def __init__(self, **more):
        self.more = more

    def __enter__(self):
        self.kept = os.environ.get(challenges.SWITCH)
        os.environ[challenges.SWITCH] = "1"
        events.forget()
        self.lines, self.told = [], []
        events.listen(lambda what, facts: self.told.append(facts), "challenge")
        self.t = challenges.from_env(say=self.lines.append, **self.more)
        assert self.t is not None
        return self

    def __exit__(self, *_):
        events.forget()
        if self.kept is None:
            os.environ.pop(challenges.SWITCH, None)
        else:
            os.environ[challenges.SWITCH] = self.kept


def how_many(t, challenge, text):
    c = t.challenges[challenge]
    return t.progress(next(o for o in c.objectives if o.text == text))


def test_off_by_default():
    kept = os.environ.pop(challenges.SWITCH, None)
    try:
        events.forget()
        assert challenges.from_env(say=print) is None
        assert events._listeners == [], "nothing may listen with the switch off"
        assert challenges.state() == {} or challenges.current is not None      # a tracker of an earlier test is not this one's
    finally:
        if kept is not None:
            os.environ[challenges.SWITCH] = kept
    print("off without ALTA_CHALLENGES: no tracker, no listener: OK")


def test_the_table_is_the_games():
    """The outside note's numbers, against what the extraction READ."""
    with open(challenges.DATA / "challenges.json", encoding="utf-8") as f:
        d = json.load(f)
    company = [c for c in d["challenges"].values() if c["group"] == "company"]
    assert len(company) == 55 and sum(len(c["objectives"]) for c in company) == 288
    per_tier = {t: sum(1 for c in company if c["tier"] == t) for t in (1, 2, 3, 4)}
    assert per_tier == {1: 10, 2: 17, 3: 14, 4: 14}, per_tier
    with On() as g:
        assert [g.t.needed_for_next(t) for t in (1, 2, 3, 4)] == [7, 14, 11, None]
        assert len([c for c in g.t.challenges.values() if c.group == "personal"]) == 170
        assert g.t.set_rewards(1)[0]["reward"]["items"][0]["asset"] == "DCR_ProcessingStation_IndustrialFurnace"
    assert not d["not_read"] and not d["texts_missing"]
    print("55 company challenges, 288 objectives, 10/17/14/14, 7/14/11 to climb: as the game's files say: OK")


def test_kills_count_as_the_conditions_say():
    with On() as g:
        t = g.t
        events.tell("kill", who="barrel", kind="thing", weapon=AXE, head=False)                    # not an agent: never counted
        assert how_many(t, "CRI_Journal_Wood_T1", "Axe Eliminations") == 0
        events.tell("kill", who="bandit_bow", kind="person", weapon=AXE, head=True, tier=1)
        assert how_many(t, "CRI_Journal_Wood_T1", "Axe Eliminations") == 1
        assert how_many(t, "CRI_Journal_Mine_T1", "Pickaxe Eliminations") == 0                     # an axe is no pickaxe
        assert how_many(t, "CRI_Journal_EliminateWith_1", "Eliminate Outlanders") == 1
        assert how_many(t, "CRI_Journal_EliminateWith_1", "Headshot Kills") == 1
        assert how_many(t, "CRI_Journal_EliminateWith_1", "Eliminate Desperados") == 0
        events.tell("kill", who="bandit_carbine_t2", kind="person", weapon="", head=False)        # tier from the recipe itself
        assert how_many(t, "CRI_Journal_EliminateWith_1", "Eliminate Desperados") == 1
        assert how_many(t, "CRI_Journal_EliminateWith_1", "Eliminate Outlanders") == 1
        assert how_many(t, "CRI_Journal_EliminateWith_1", "Headshot Kills") == 1
        events.tell("kill", who="bandit_bow", kind="person", weapon="pickaxe", head=False, tier=1)   # the key the hands know
        assert how_many(t, "CRI_Journal_Mine_T1", "Pickaxe Eliminations") == 1
        assert how_many(t, "CRI_Journal_Wood_T1", "Axe Eliminations") == 1
        events.tell("kill", who="rabbit_base", kind="animal", weapon="spear", head=False)
        assert how_many(t, "CRI_Journal_KillAnimals_1", "Kill Rabbits") == 1
        assert how_many(t, "CRI_Journal_KillAnimals_1", "Kill Animals") == 1
        assert how_many(t, "CRI_Journal_KillAnimals_1", "Kill Foxes") == 0
        assert how_many(t, "CRI_Journal_EliminateWith_1", "Eliminate Outlanders") == 2             # a rabbit is no Outlander
        assert not g.told
    print("kills: weapon tags, the head, the tier of who died, the kind of animal; a broken thing is nothing: OK")


def test_a_challenge_is_said_and_told_once():
    with On() as g:
        t = g.t
        for item in ("workbench_cabin", "primitive_furnace", "storage_crate"):
            assert "CRI_Journal_TentPlaceables" not in t.done
            events.tell("place", item=t._key_of({"workbench_cabin": "DCR_Workbench_Cabin", "primitive_furnace": "DCR_ProcessingStation_PrimitiveFurnace",
                                                 "storage_crate": "DCR_StorageCrate"}[item]) or item)
        assert "CRI_Journal_TentPlaceables" in t.done, t.details("Base Camp")
        assert g.lines[-1] == "Challenge done: Base Camp (Tier 1)", g.lines
        assert [x for x in g.lines if x.startswith("Objective done")] == [
            "Objective done: Place a Makeshift Workbench (Base Camp)", "Objective done: Place a Primitive Furnace (Base Camp)",
            "Objective done: Place a Camp Storage (Base Camp)"], g.lines
        assert len(g.told) == 1
        said = g.told[0]
        assert (said["name"], said["set"], said["tier"], said["state"]) == ("CRI_Journal_TentPlaceables", "company", 1, "done")
        assert said["reward"]["mail"] == "STUI_MailCreationInfo_Chapter1CabinRewards" and said["reward"]["items"], said
        events.tell("place", item="DCR_Workbench_Cabin")                                         # more of the same: nothing new
        assert len(g.told) == 1 and len([x for x in g.lines if x.startswith("Challenge done")]) == 1
    print("three things put up: three objectives, one chat line, one \"challenge\" event with the game's reward: OK")


def test_stacks_trackers_and_what_cannot_be_counted():
    with On() as g:
        t = g.t
        events.tell("gather", item="timber_base", count=40, tool="axe_t1", source="tree")
        events.tell("craft", item="timber_base", count=10)
        events.tell("loot", item="timber_base", count=5.0, source="sack")
        assert how_many(t, "CRI_Journal_Wood_T1", "Obtain Wood") == 55
        events.tell("gather", item=t._key_of("DCR_Item_Iron_Ore"), count=30, tool="pickaxe_t1", source="rock")
        assert how_many(t, "CRI_Journal_Mine_T1", "Mine Iron Ore") == 30, "a threshold on a tracker reads the tracker"
        events.tell("gather", item=t._key_of("DCR_Item_Iron_Ore"), count=30, source="sack")       # not mined
        assert how_many(t, "CRI_Journal_Mine_T1", "Mine Iron Ore") == 30
        lumber = t.challenges["CRI_Journal_Wood_T1"]
        fell = next(o for o in lumber.objectives if o.text == "Fell trees")
        assert t.missing(fell) == "" and t.progress(fell) == 0   # gathering.py tells "fell" since the parts were joined
        events.tell("fell", thing="DCR_Tree_Oak_A", tool="axe_t1", id=7)
        events.tell("fell", thing="DCR_Tree_Oak_A", tool="axe_t1", id=7)                           # the same tree again
        assert t.progress(fell) == 1 and t.missing(fell) == "", "an event from outside events.py counts once somebody tells it"
        job = next(o for o in t.challenges["CRI_Journal_Discovery_1"].objectives if o.text == "Complete Jobs")
        events.tell("job", name="x", state="taken", reward={})
        assert t.progress(job) == 0
        events.tell("job", name="x", state="done", reward={})
        assert t.progress(job) == 1
        events.tell("discover", sort="outpost", name="Outpost A")
        events.tell("discover", sort="outpost", name="Outpost A")
        t.on_event("discover", {"what": "area", "name": "Somewhere"})     # as events.py writes it; tell() itself cannot pass "what"
        events.tell("discover", sort="outpost", name="Outpost B", kind="Outpost_General", tier=2, place=(0, 0, 0))   # as outposts.py tells it
        assert how_many(t, "CRI_Journal_Discovery_1", "Discover Outposts") == 2
        general = next(o for o in t.challenges["CRI_Achievement_OutpostDiscovery"].objectives if "General" in json.dumps(o.conditions))
        assert t.progress(general) == 1, "the game's own name of the outpost's kind and the tier of its area"
        mule = next(o for o in t.challenges["CRI_Journal_Discovery_1"].objectives if o.text == "Purchase a Mule")
        events.tell("buy", item="timber_base", count=1, price=1)
        assert t.progress(mule) == 0
        events.tell("buy", item="mule", count=1, price=25.0)                                       # as horses.py tells it
        assert t.progress(mule) == 1
        assert how_many(t, "CRI_Journal_Discovery_1", "Discover Outposts") == 2
        assert how_many(t, "CRI_Journal_Discovery_1", "Discover Subzones") == 1
        events.tell("kill", who="bandit_bow", kind="person", weapon=None, head=object(), tier="x", place="nowhere")   # nonsense
        events.tell("craft", item=None, count="many")
    print("stacks add up, a tracker feeds its thresholds, a tree counts once, nonsense is not counted and stops nothing: OK")


def test_the_commands():
    with On() as g:
        t = g.t
        text = t.listing()
        assert text.startswith("Tier 1 company challenges: 0 of 10 done, 7 open tier 2"), text
        assert " 1 [0/3] Base Camp" in text and len(text.split("\n")) >= 11, text      # "place" is told since the parts were joined: no star
        assert "nobody tells" not in t.details("Base Camp")
        events.tell("place", item="nothing the game knows")
        assert " 1 [0/3] Base Camp\n" in t.listing(), "an event that did arrive is not called missing any more"
        events.tell("tier", tier=2)
        assert t.tier == 2 and t.listing().startswith("Tier 2 company challenges: 0 of 17 done, 14 open tier 3")
        assert t.listing("1").startswith("Tier 1 company challenges: 0 of 10 done, 7 open tier 2 (you are in tier 2)")
        assert "Hunt: 0 of 42 done" in t.listing("personal") and "Critter Hunter I" in t.listing("personal hunt")
        events.tell("tier", tier=1)
        one = t.details("lumberjack")
        assert one.startswith("The Lumberjack (tier 1): 0 of 3 objectives") and "Obtain Wood 0/300" in one, one
        assert "cannot be counted yet" not in one, one          # felling is told since the parts were joined
        assert t.details("4").startswith("The Lumberjack"), t.details("4")
        assert "Gives:" in t.details("Base Camp")
        assert t.force("lumberjack 2") == "The Lumberjack: objective 2 completed."
        assert how_many(t, "CRI_Journal_Wood_T1", "Obtain Wood") == 300 and not g.told
        assert t.force("CRI_Journal_Mine_T1") == "The Prospector: done." and len(g.told) == 1
        assert t.force("The Prospector") == "The Prospector is done already." and len(g.told) == 1
        assert "[done] The Prospector" in t.listing()
        try:
            t.details("no such thing")
        except ValueError as ex:
            assert "no challenge" in str(ex)
        else:
            raise AssertionError("an unknown name must be refused")
    print("/challenges, /challenge and the test helper: OK")


def test_saving_and_coming_back():
    with On() as g:
        t = g.t
        events.tell("kill", who="bandit_bow", kind="person", weapon=AXE, head=False, tier=1, id=11)
        events.tell("discover", sort="outpost", name="Outpost A")
        t.force("Base Camp")
        events.tell("tier", tier=2)
        saved = json.loads(json.dumps(challenges.state()))          # what a save file would hold
        assert saved["tier"] == 2 and saved["done"] == ["CRI_Journal_TentPlaceables"] == saved["told"], saved
        assert len(g.told) == 1
    with On() as g:
        t = g.t
        challenges.restore(saved)
        assert t.tier == 2 and "CRI_Journal_TentPlaceables" in t.done
        assert how_many(t, "CRI_Journal_Wood_T1", "Axe Eliminations") == 1
        assert not g.told and not g.lines, "a restore says nothing and tells nothing"
        events.tell("place", item="DCR_Workbench_Cabin")
        events.tell("discover", sort="outpost", name="Outpost A")                                  # known before the save
        assert how_many(t, "CRI_Journal_Discovery_1", "Discover Outposts") == 1
        assert not g.told, "done before the save: never told again"
        assert challenges.state() == saved
        old = dict(saved, told=[], done=[])                         # a file that knows the counts only
        challenges.restore(old)
        assert "CRI_Journal_TentPlaceables" in t.done and not g.told
        challenges.restore({"counts": "broken"})                    # a damaged file stops nothing
        challenges.restore(None)
        assert t.tier == 1 and not t.done
    print("state() and restore(): the counts, the tier, what was done; nothing is told twice: OK")


def test_every_objective_has_a_feed():
    """Each trigger of the game's data has a row in FEEDS, and the note's table of what can be counted today."""
    with On() as g:
        t = g.t
        triggers = {o.trigger for o in t.objectives.values() if o.kind == "Trigger"}
        assert triggers <= set(challenges.FEEDS), triggers - set(challenges.FEEDS)
        for tier in (1, 2, 3, 4):
            rows = t.company(tier)
            can = [c for c in rows if t.countable(c)]
            objectives = [o for c in rows for o in c.objectives]
            print(f"  tier {tier}: {len(can)} of {len(rows)} challenges and "
                  f"{sum(1 for o in objectives if not t.missing(o))} of {len(objectives)} objectives can be counted with what is told today")
    print("every trigger in the data is fed by an event: OK")


BASE_CAMP = ("DCR_Workbench_Cabin", "DCR_ProcessingStation_PrimitiveFurnace", "DCR_StorageCrate")


def test_joining_again_leaves_one_tracker():
    """(review) The server makes its parts anew each time the player comes in (server._start_world_heartbeat), and
    events.py keeps its listeners for the whole process: the tracker of the first joining must not count and tell too."""
    with On() as g:
        first = g.t
        second = challenges.from_env(say=g.lines.append)            # the player left and came in again
        assert second is not first and challenges.current is second
        for item in BASE_CAMP:
            events.tell("place", item=item)
        assert [x for x in g.lines if x.startswith("Challenge done")] == ["Challenge done: Base Camp (Tier 1)"], g.lines
        assert len(g.told) == 1, "one \"challenge\" event, or the reward is asked for twice"
        assert "CRI_Journal_TentPlaceables" not in first.done, "the old tracker does not hear any more"
        os.environ.pop(challenges.SWITCH)                           # switched off: the old one stops as well
        assert challenges.from_env(say=g.lines.append) is None and challenges.current is None
        assert challenges.state() == {} and challenges.listing() == ""
        events.tell("place", item="DCR_Workbench_Cabin")
        assert len(g.told) == 1 and len(events._listeners) == 1     # only the test's own ear is left
    print("(review) joining again: one tracker, one chat line, one event; switched off, none: OK")


def test_stacks_with_an_id_and_a_listener_that_answers():
    """(review) An id on a "loot" must not swallow the second stack out of the same box; a listener of "challenge" that
    tells events itself, or fails, changes nothing."""
    with On() as g:
        t = g.t
        events.tell("loot", item="DCR_Timber_Base", count=3, source="chest", id=5)
        events.tell("loot", item="DCR_Timber_Base", count=2, source="chest", id=5)
        assert how_many(t, "CRI_Journal_Wood_T1", "Obtain Wood") == 5
        events.tell("open", thing="DCR_LootContainer_Chest_Small", id=5, zone_tier=1, zone="x")
        events.tell("open", thing="DCR_LootContainer_Chest_Small", id=5, zone_tier=1, zone="x")      # the same chest again
        assert how_many(t, "CRI_Journal_Loot_1", "Loot Small Chests") == 1

        def answers(what, facts):
            events.tell("place", item="DCR_StorageCrate")                                        # tells back while being told
            events.tell("loot", item="DCR_Timber_Base", count=1, source="mail")
            raise RuntimeError("a listener that fails")
        events.listen(answers, "challenge")
        for item in BASE_CAMP:
            events.tell("place", item=item)
        assert len(g.told) == 1 and len([x for x in g.lines if x.startswith("Challenge done")]) == 1, g.lines
        assert how_many(t, "CRI_Journal_Wood_T1", "Obtain Wood") == 6
        events.tell("kill", who="rabbit_base", kind="animal", weapon="spear", head=False)        # counting goes on
        assert how_many(t, "CRI_Journal_KillAnimals_1", "Kill Rabbits") == 1
    print("(review) stacks with an id add up, a chest counts once, a listener that tells back or fails: OK")


def test_a_bad_save_and_odd_words():
    """(review) A save with numbers that are none is taken as a whole or not at all; words that look like numbers."""
    with On() as g:
        t = g.t
        key = t.challenges["CRI_Journal_Wood_T1"].objectives[0].key
        events.tell("kill", who="bandit_bow", kind="person", weapon=AXE, head=False, tier=1)
        for bad in ({"tier": 3, "counts": {key: float("inf")}}, {"tier": float("nan")}, {"tier": 1e99, "done": [1], "seen": {key: 5}},
                    {"tier": True, "counts": {key: True, "no such": 4, key + "x": -1}}, [1], "x"):
            challenges.restore(bad)
            json.dumps(challenges.state(), allow_nan=False)
            assert 1 <= t.tier <= 4 and not t.counts and not t.done, (bad, t.tier, t.counts)
        assert not g.told and not g.lines
        saved = {"version": 1, "tier": 2, "counts": {key: 99}, "seen": {}, "done": [], "told": []}
        challenges.restore(saved)
        challenges.restore(saved)                                   # twice: the same, and still nothing is told
        assert challenges.state()["counts"] == {key: 99} and not g.told and not g.lines
        assert t.listing("\u00b2").startswith("Tier 2 company challenges")       # "²".isdigit() is true, int("²") fails
        for word in ("\u00b2", "lumberjack \u00b2", "99", ""):
            for ask in (t.details, t.force):
                try:
                    ask(word)
                except ValueError as ex:
                    assert "invalid literal" not in str(ex), ex
    print("(review) a bad save is not taken half, a restore twice tells nothing, odd numbers are refused in words: OK")


class Under:
    """The small line under the compass, held for a test: what challenges.py asks of red_message.py. `there`: this join has the line."""

    def __init__(self, there=True):
        self.there, self.said, self.soft = there, [], []

    def __enter__(self):
        from ds.world import red_message
        self.kept = red_message.lines, red_message.say
        red_message.lines = lambda: self.there
        red_message.say = lambda text, seconds=3.0, calm=False, soft=False: (self.said.append((text, calm)), self.soft.append(soft)) and True
        return self

    def __exit__(self, *_):
        from ds.world import red_message
        red_message.lines, red_message.say = self.kept


def test_how_far_a_kill_was_is_told_under_the_compass():
    """The owner's note 41 (26 December 2026), "30m kill bug deffo want 30 m". GUESS: he did not know how far the kill was. His start files switch
    the chat lines off, so the metres go under the compass: one line for a kill that counts for a goal of so many metres, or nearly did; none else."""
    import logging
    kept = os.environ.get("ALTA_HARVEST_FEST")
    os.environ["ALTA_HARVEST_FEST"] = "1"                # "Get a 30m Kill" is that event's
    logged = []
    hears = logging.Handler()
    hears.emit = lambda record: logged.append(record.getMessage())
    logging.getLogger("ds.challenges").addHandler(hears)
    level = logging.getLogger("ds.challenges").level
    logging.getLogger("ds.challenges").setLevel(logging.INFO)

    def kill(who, metres, weapon="rifle_lever_action"):
        events.tell("kill", who=who, kind="animal", weapon=weapon, head=False, distance=metres)      # journal.py gives the metres in a game
    try:
        with On() as g, Under() as under:
            t = g.t
            goal = next(c for c in t.challenges.values() if c.title == "Get a 30m Kill")
            kill("fox_base", 8.0), kill("fox_base", 19.9)
            assert not under.said, under.said
            kill("fox_base", 20.0), kill("fox_base", 29.9)
            assert under.said == [("Kill from 20 m: not far enough, it takes 30 m", True),
                                  ("Kill from 29 m: not far enough, it takes 30 m", True)], under.said     # never rounded up to 30
            assert goal.key not in t.done
            del under.said[:]
            kill("fox_base", 41.7)                       # the owner's fox: 41 to 42 m (MEASURED, run 20261226-232043)
            assert goal.key in t.done and under.said == [("Kill from 41 m", True)], under.said
            assert "Challenge done: Get a 30m Kill (event), from 41 m" in g.lines and "[CHALLENGE] Kill from 41 m" in logged
            kill("fox_base", 41.7), kill("fox_base", 25.0)
            assert len(under.said) == 1, ("the goal is reached: no line for the kills after it", under.said)
            # a goal of five kills: five lines, and none for the sixth
            del under.said[:]
            for _ in range(6):
                kill("crow", 60.5, "")
            assert under.said == [("Kill from 60 m", True)] * 5 and how_many(t, "CRI_Journal_Player_Animals_Birds_Mastery", "50m Killing Blows") == 6
            # 5 m or less: counted, and no line, or every blow with a knife would have one
            del under.said[:]
            kill("bear_base", 3.0, "shotgun_double_barrel")
            assert how_many(t, "CRI_Journal_Player_Animals_Bear_Mastery", "Point Blank Shotgun Kill") == 1 and not under.said, under.said
            # the nearest goal it missed is named; a kill that counts for two goals is one line
            kill("bear_base", 45.0)
            assert under.said == [("Kill from 45 m: not far enough, it takes 50 m", True)], under.said
            del under.said[:]
            kill("bear_base", 120.0)                     # Bear Mastery's 50 m with a rifle, and the lever rifle's own 100 m
            assert under.said == [("Kill from 120 m", True)], under.said
            assert how_many(t, "CRI_Journal_Player_Animals_Bear_Mastery", "50m Rifle Killing Blow") == 1
            assert how_many(t, "CRI_Journal_Player_Rifle_LeverAction_1", "100m Killing Blow") == 1
            del under.said[:]
            kill("bear_base", 45.0)
            assert not under.said, ("the 50 m are reached, and 45 m is not near the 100", under.said)
            events.tell("kill", who="barrel", kind="thing", weapon="rifle_lever_action", head=False, distance=120.0)
            events.tell("cast", tool="fishing_rod", distance=2900.0, spot=True)                  # a cast of the rod is no kill
            assert not under.said, under.said
            assert under.soft and all(under.soft), "every one of them gives way to what else is told at the kill (red_message.py)"
        with On() as g, Under(there=False) as under:     # without ALTA_RED_LINE=own: counted, in the log, and not made a big message
            del logged[:]
            kill("fox_base", 41.7)
            assert not under.said and "[CHALLENGE] Kill from 41 m" in logged and "Challenge done: Get a 30m Kill (event), from 41 m" in g.lines
    finally:
        logging.getLogger("ds.challenges").removeHandler(hears)
        logging.getLogger("ds.challenges").setLevel(level)
        if kept is None:
            os.environ.pop("ALTA_HARVEST_FEST", None)
        else:
            os.environ["ALTA_HARVEST_FEST"] = kept
    print("how far a kill was: one line for a kill that counts or nearly counts for a goal of metres, none else: OK")


def test_a_kill_from_too_near_is_told_only_until_the_first_from_far_enough():
    """The three masteries of a weapon read one count (READ data/challenges.json: 1, 5 and 10 kills from 30 m for the Taylor and Shaw revolver),
    so its goal was "not reached" until the tenth, and every kill of a gunfight from 20 to 30 m said "not far enough". It is said only while
    that count is 0. A kill that counts is told as before, until the last of the three has its kills."""
    kept = os.environ.get("ALTA_HARVEST_FEST")
    os.environ["ALTA_HARVEST_FEST"] = "1"                # "Get a 30m Kill" is that event's, as in the owner's files
    near = ("Kill from 25 m: not far enough, it takes 30 m", True)

    def kill(metres, weapon="pistol_single_action", who="bandit_bow", kind="person"):
        events.tell("kill", who=who, kind=kind, weapon=weapon, head=False, distance=metres)
    try:
        with On() as g, Under() as under:
            t = g.t
            tiers = [t.challenges[f"CRI_Journal_Player_Pistol_SingleAction_{n}"] for n in (1, 2, 3)]
            goals = [next(o for o in c.objectives if o.text.startswith("30m Killing Blow")) for c in tiers]
            assert [o.target for o in goals] == [1, 5, 10] and len({o.source for o in goals}) == 1, "one count, read by all three"
            for _ in range(3):
                kill(25.0)
            assert under.said == [near] * 3, ("before the first kill from far enough each one is told", under.said)
            del under.said[:]
            kill(41.0)
            assert under.said == [("Kill from 41 m", True)] and t.complete(goals[0]) and not t.complete(goals[1]), under.said
            del under.said[:]
            for n in range(20):
                kill(25.0)
            for n in range(200):                         # the reviewer's probe: these were 200 lines
                kill(20.0 + n % 10)
            assert not under.said, ("the revolver's goal has its first kill: no line for a kill from too near", under.said[:3])
            for _ in range(11):
                kill(35.0)
            assert under.said == [("Kill from 35 m", True)] * 9, ("a kill that counts is told until the third mastery's ten", under.said)
            assert t.complete(goals[2])
            del under.said[:]
            kill(25.0), kill(35.0)
            assert not under.said, under.said
            # another weapon's goal has no kill yet: its own first lines come, and stop the same way (5, 10 and 25 kills)
            kill(25.0, "pistol_double_action")
            assert under.said == [near], under.said
            kill(31.0, "pistol_double_action")
            assert under.said[1:] == [("Kill from 31 m", True)], under.said
            del under.said[:]
            for _ in range(20):
                kill(25.0, "pistol_double_action")
            assert not under.said, ("one of its five is there: no line for a kill from too near", under.said[:3])
            # a goal of several kills that is no mastery of a weapon: the same
            kill(40.0, "", "crow", "animal")
            assert under.said == [("Kill from 40 m: not far enough, it takes 50 m", True)], under.said
            kill(60.0, "", "crow", "animal")
            del under.said[:]
            kill(40.0, "", "crow", "animal")
            assert not under.said and how_many(t, "CRI_Journal_Player_Animals_Birds_Mastery", "50m Killing Blows") == 1, under.said
            saved = json.loads(json.dumps(t.state()))
        with On() as g, Under() as under:                # at the next join, with what was saved: still none
            g.t.restore(saved)
            kill(25.0), kill(25.0, "pistol_double_action"), kill(40.0, "", "crow", "animal")
            assert not under.said, under.said
            kill(31.0, "pistol_double_action")
            assert under.said == [("Kill from 31 m", True)], under.said
    finally:
        if kept is None:
            os.environ.pop("ALTA_HARVEST_FEST", None)
        else:
            os.environ["ALTA_HARVEST_FEST"] = kept
    print("a kill from too near: told only while the goal has no kill from far enough, the reviewer's 200 revolver kills give no line: OK")


def main():
    tests = [v for k, v in globals().items() if k.startswith("test_") and callable(v)]
    for test in tests:
        test()
    events.forget()
    print(f"--- all {len(tests)} challenge tests passed ---")


if __name__ == "__main__":
    main()
