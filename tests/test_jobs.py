"""Job boards (ds/world/jobs.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_jobs.py"""
import json
import logging
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, jobs as J, people, spawns as S  # noqa: E402
from tests.test_commands import START, at_work, game, step  # noqa: E402

SWITCHES = ("ALTA_JOBS", "ALTA_JOBS_SEED", "ALTA_JOBS_TIER", "ALTA_JOBS_MINUTES", "ALTA_JOBS_COOLDOWN", "ALTA_JOBS_TARGETS",
            "ALTA_JOBS_NIGHT", "ALTA_JOBS_BOARD")


class board_game:
    """A world with a shopkeeper 2.5 m in front of the player, the jobs, what the chat got and what events.py was told."""

    def __init__(self, seed=1, keeper=True, **env):
        self.seed, self.keeper, self.env = seed, keeper, {"ALTA_JOBS_TARGETS": "0", **env}

    def __enter__(self):
        self.work = at_work()
        self.work.__enter__()
        self.before = {k: os.environ.pop(k, None) for k in SWITCHES}
        os.environ.update(self.env)
        events.forget()
        self.ds, _ = game()
        self.world, self.said, self.told = self.ds.world, [], []
        if self.keeper:
            key = people.find("vendor_stable", S.RECIPES)
            self.vendor = self.world.add_thing(S.parse_spawns(f"{key}+@250,0,0", START)[0]).number
        self.jobs = J.Jobs(self.world, self.said.append, random.Random(self.seed))
        events.listen(self.jobs.listener, "kill", "tier")
        events.listen(lambda what, facts: self.told.append(facts), "job")
        return self

    def __exit__(self, *_):
        self.jobs.close()
        events.forget()
        for k in SWITCHES:
            os.environ.pop(k, None)
            if self.before[k] is not None:
                os.environ[k] = self.before[k]
        self.work.__exit__()

    def inside(self, job):
        """A place that lies in the job's area."""
        zones = self.jobs.zones()
        if zones is None or job.area is None:
            return (*job.middle, 0.0)
        spots = [job.middle] + [tuple(n[1:3]) for n in zones.areas[job.area].get("names", ())]
        spots += [(job.middle[0] + dx * 5_000, job.middle[1] + dy * 5_000) for dx in range(-40, 41) for dy in range(-40, 41)]
        return (*next(s for s in spots if zones.at(*s) == job.area), 0.0)

    def kill(self, job, who=None, **facts):
        who = who or {"Outlander": "bandit_bow", "Critter": "doe"}[job.target]
        events.tell("kill", who=who, kind="person" if job.target == "Outlander" else "animal", weapon="", head=False,
                    tier=job.tier, **{"place": self.inside(job), **facts})


def refused(do, *words):
    try:
        said = do()
    except J.Refused as ex:
        assert all(w in str(ex) for w in words), str(ex)
        return
    raise AssertionError(f"not refused: {said}")


def test_the_data():
    d = J.data()
    kinds, rules = d["kinds"], d["rules"]
    assert sorted(kinds) == ["bounty_area", "bounty_camp", "hunt", "hunt_night", "hunt_predators", "hunt_wolves"]
    assert (rules["jobs_per_tier"], rules["at_once"], rules["day_seconds"], rules["reward_mail_seconds"]) == (3, 1, 3600, 600)
    assert {k: v["least_tier"] for k, v in kinds.items()} == {"bounty_area": 1, "hunt": 1, "hunt_night": 1, "hunt_predators": 2,
                                                              "hunt_wolves": 2, "bounty_camp": 2}
    assert [t["type"] for t in kinds["bounty_area"]["targets"]] == ["Outlander", "Desperado", "Syndicate", "LegionSangre"]
    assert kinds["bounty_area"]["counts"] == [{"min": 3.0, "max": 6.0}] and kinds["hunt"]["counts"] == [{"min": 5.0, "max": 10.0}]
    assert kinds["hunt_wolves"]["night"] and kinds["hunt_night"]["night"] and not kinds["hunt"]["night"]
    assert [len(kinds[k]["texts"]) for k in sorted(kinds)] == [12, 12, 6, 5, 4, 3]
    assert all(v["party"] == "JobReward_All" and v["personal"] == "JobReward_Personal_All" for v in kinds.values())
    guids = json.loads(S.GUID_FILE.read_text())["guids"]
    assert all(v["guid"] in guids for v in kinds.values()) and d["board"]["guid"] in guids          # the game knows every one
    assert J.kinds_of("bandit_bow") == {"Outlander"} and J.kinds_of("bandit_sapistol_t2") == {"Desperado"}
    assert J.kinds_of("doe") == {"Critter"} and J.kinds_of("wolf_tier1") == {"Critter", "Predator", "Wolf"}
    assert J.kinds_of("barrel") == frozenset() and J.kinds_of("no such thing") == frozenset()
    assert (J.name_of_kind("Outlander", 1), J.name_of_kind("Wolf"), J.name_of_kind("LegionSangre")) == ("Outlander", "Wolves", "Legion Sangre")
    print("six kinds of job, their numbers and who counts as what: OK")


def test_curves_and_pay():
    c = J.data()["curves"]
    gold, kills, items = c["C_JobReward_TierScaling_Gold"], c["C_JobReward_KillScaling_Gold"], c["C_JobReward_TierScaling_Items"]
    assert [J.curve_at(gold, t) for t in (0, 1, 2, 3, 4, 9)] == [1.0, 1.0, 1.4, 2.0, 2.4, 2.4]
    assert [round(J.curve_at(kills, k), 3) for k in (0, 5, 4, 30, 99)] == [1.0, 1.4, 1.32, 2.0, 2.0]
    assert round(J.curve_at(items, 2.5), 3) == 1.25 and J.curve_at([], 3) == 1.0
    for tier, count in ((1, 4), (2, 6), (4, 18)):
        rng = random.Random(5)
        stats = {"JobNumKills": count, "PvP_Active": 0}
        party = [J.pay("JobReward_All", rng, tier, stats) for _ in range(40)]
        own = [J.pay("JobReward_Personal_All", rng, tier, stats) for _ in range(40)]
        times = J.curve_at(gold, tier) * J.curve_at(kills, count)
        assert all(p["coins_gold"] >= round(30 * times) for p in party), (tier, party[:3])           # 30 coins times both curves
        assert all(round(13 * times) <= p["currency_cash_dollars"] <= round(17 * times) for p in own), (tier, own[:3])
        assert all("pv_p_token" not in p and "pvp_token" not in p for p in own)                     # only in a PvP area
        assert any(len(p) > 1 for p in party) and any(len(p) > 1 for p in own) and not all(len(p) > 1 for p in own)
    assert J.shown({"currency_cash_dollars": 20}) == "$20" and J.shown({}) == "nothing"
    print("the pay grows with the tier and with the kills, as the game's curves say: OK")


def test_the_texts():
    words = {"ZoneName": "Klamath", "SubzoneName": "Trinidad", "PoiName": "camp near Trinidad", "KillCount": 2,
             "AgentType_one": "Wolf", "AgentType_other": "Wolves"}
    for key, kind in J.data()["kinds"].items():
        for t in kind["texts"]:
            for count in (1, 2):
                for part in (t["title"], t["text"]):
                    out = J.written(part, words, count)
                    assert out and "{" not in out and "|plural" not in out and "  " not in out, (key, out)
    wolves = J.data()["kinds"]["hunt_wolves"]["texts"][1]["title"]
    assert J.written(wolves, words, 1) == "Attack of the Wolf" and J.written(wolves, words, 2) == "Attack of the Wolves"
    print("every text of the game is filled in, one wolf or many: OK")


def test_off_means_off():
    with board_game() as g:
        events.forget()
        assert not J.wanted() and J.from_env(g.world) is None and J._live is None and not events._listeners
        os.environ["ALTA_JOBS"] = "1"
        chat = type("Chat", (), {"lines": []})()
        one = J.from_env(g.world, chat)
        assert one is not None and J._live is one and len(events._listeners) == 1 and not one.boards
        two = J.from_env(g.world, chat)
        assert J._live is two and one.closed and len(events._listeners) == 1                     # a new join: the old one is deaf
        two.close()
        assert not events._listeners and chat.lines == []
    print("without ALTA_JOBS there is nothing, and one join has one listener: OK")


def test_a_whole_job():
    with board_game() as g:
        j = g.jobs
        said = j.listing()
        lines = said.split("\n")
        assert lines[0].startswith("Job board: 3 job(s)") and len(lines) == 5 and "/job take 1" in lines[-1], said
        offers, = j.offers.values()
        assert all(o.tier == 1 and o.kind in ("bounty_area", "hunt", "hunt_night") and o.party.get("coins_gold", 0) >= 30
                   and o.personal.get("currency_cash_dollars", 0) >= 13 for o in offers), offers
        assert len({o.area for o in offers}) == 3 or j.zones() is None                            # three areas, as the game
        assert j.listing() == said and g.told == []                                              # the list stays for the day
        assert "tier 1" in j.command("1") and "no job" in j.command("")
        job = next((o for o in offers if o.target == "Outlander"), offers[0])
        n = offers.index(job) + 1
        took = j.command(f"take {n}")
        assert took.startswith(f"Job taken: {job.title}") and j.current is job
        assert [(t["state"], t["name"], t["reward"]) for t in g.told] == [("taken", job.title, job.reward)]
        assert job.reward["coins_gold"] == job.party["coins_gold"] and "<< yours" in j.listing()
        refused(lambda: j.command(f"take {n}"), "the job you have")
        g.kill(job, who="rabbit_base" if job.target == "Outlander" else "bandit_bow")            # the wrong kind
        g.kill(job, place=(START[0] + 9e6, START[1] + 9e6, 0.0))                                 # the right kind, far away
        assert job.done == 0 and g.said == []
        for _ in range(job.count - 1):
            g.kill(job)
        assert job.done == job.count - 1 and g.said[-1] == f"Job: {job.goal()}." and len(g.told) == 1
        g.kill(job)
        assert j.current is None and j.finished == 1 and g.said[-1].startswith(f"Job done: {job.title}.")
        done = g.told[-1]
        assert (done["state"], done["name"], done["tier"], done["reward"], done["done"]) == ("done", job.title, 1, job.reward, job.count)
        assert done["mail"]["seconds"] == 600 and done["mail"]["body"] == job.title and json.dumps(g.told)
        g.kill(job)
        assert len(g.told) == 2                                                                  # nothing more is counted
        other = 1 if n != 1 else 2
        refused(lambda: j.command(f"take {other}"), "after sunrise")
        assert "finished a job today" in j.listing() and "finished one today" in j.command("")
        step(g.world, 5)
        assert j.offers and j.resting()
        g.world.clock = j._next_sunrise() - 1.0
        step(g.world, 2)                                                                         # the sun comes up
        assert not j.offers and not j.resting() and "Sunrise" in g.said[-1] and "again" in g.said[-1], g.said[-3:]
        assert j.listing() != said and j.command(f"take {other}").startswith("Job taken")
    print("list, take, count, done, rest until sunrise, new list: OK")


def test_another_job_and_giving_up():
    with board_game(ALTA_JOBS_COOLDOWN="0") as g:
        j = g.jobs
        j.listing()
        j.command("take 1")
        refused(lambda: j.command("take 2"), "yes")
        assert j.command("take 2 yes").startswith("Job taken") and [t["state"] for t in g.told] == ["taken", "abandoned", "taken"]
        assert j.command("abandon").startswith("Job given up") and g.told[-1]["state"] == "abandoned" and j.current is None
        refused(lambda: j.command("abandon"), "no job")
        refused(lambda: j.command("take 9"), "1 to 3")
        refused(lambda: j.command("dance"), "/job list")
        job = j._pick("1")
        j.take(job)
        for _ in range(job.count):
            g.kill(job)
        assert not j.resting() and j.command("take 2").startswith("Job taken")                   # the switch: no rest
        assert "new list" in j.command("reset") and not j.offers
    print("one job at a time, the old one is given up only on a yes: OK")


def test_nobody_to_ask():
    with board_game(keeper=False) as g:
        j = g.jobs
        refused(j.listing, "no shopkeeper", "no job board")
        refused(lambda: j.command("take 1"), "no shopkeeper")
        assert "no job" in j.command("")
        j.feed_input([25], 0.0)
        assert g.said == []
    with board_game() as g:
        j = g.jobs
        j.feed_input([], 0.0), j.feed_input([25], 0.0)
        assert g.said == ["The shopkeeper has work for you: /job list"]                              # once; F is the shop's key there
        g.world.player.position = (START[0] - 900, START[1], START[2])
        refused(j.listing, "no shopkeeper")
    print("jobs are had at a shopkeeper or a board, not in the open: OK")


def test_a_higher_tier():
    with board_game() as g:
        j = g.jobs
        j.listing()
        events.tell("tier", tier=2)
        assert j.tier == 2
        if j.zones() is not None:
            said = j.listing()
            offers, = j.offers.values()
            assert [o.tier for o in offers] == [1, 1, 1, 2, 2, 2] and said.startswith("Job board: 6 job(s)"), said
            second = [o for o in offers if o.tier == 2]
            assert all(o.target != "Outlander" for o in second)
            assert all(o.target == "Desperado" for o in second if o.kind.startswith("bounty"))
            camps = [o for o in second if o.kind == "bounty_camp"]
            assert all(3 <= o.count <= 4 for o in camps)                                         # 12..18 times 0.25..0.27
        events.tell("tier", tier=9)
        assert j.tier == 4
    with board_game(seed=3) as g:
        g.jobs.tier = 4
        g.jobs.listing()
        offers, = g.jobs.offers.values()
        assert {o.tier for o in offers} <= {1, 2, 3, 4} and len(offers) <= 12
        assert all(o.target == "LegionSangre" for o in offers if o.tier == 4 and o.kind.startswith("bounty"))
    print("a higher tier adds its own three jobs, with that tier's bandits: OK")


def test_targets_are_there():
    with board_game(ALTA_JOBS_TARGETS="1") as g:
        j = g.jobs
        j.listing()
        job = next((o for o in j._pick("1") and next(iter(j.offers.values())) if o.target == "Outlander"), None)
        if job is None:
            print("no bounty on this board: targets not tested")
            return
        g.world.player.position = (START[0] + 9e6, START[1] + 9e6, START[2])                     # far from every area
        j.take(job)
        step(g.world, J.LOOK + 1)
        assert not j.mine                                                                        # he is not there yet
        x, y, _ = g.inside(job)
        g.world.player.position = (x, y, g.world.approximate_ground_height(x, y))
        before = len(g.world.things)
        step(g.world, J.LOOK * 5 + 1)
        if not j.mine:
            print("no ground for bandits in this area (the sea, or no height map): targets not tested")
            return
        assert 1 <= len(j.mine) <= J.GROUP and len(g.world.things) == before + len(j.mine)
        assert all(people.name_of(g.world.things[n].key) == "bandit_bow" for n in j.mine)        # tier 1: bows
        first = sorted(j.mine)[0]
        g.kill(job, number=first, place=(0.0, 0.0, 0.0))                                         # ours counts wherever it fell
        assert job.done == 1 and first not in j.mine
        j.abandon()
        many = len(g.world.things)
        step(g.world, J.LOOK * 6)
        assert len(g.world.things) == many                                                       # no job: nothing more comes
    print("where the job is, the server puts its bandits: OK")


def test_targets_stand_on_dry_land():
    """Two rabbits and a doe of a job stood on the sea floor (run 135852): the player was on the beach."""
    from ds.world import settlement_ground
    before = settlement_ground.ground

    class Beach:                                         # the sea is west of x = 0, a cliff north of y = 5000
        dry = True

        def usable(self, x, y):
            return self.dry and x > -300.0 and y < 5000.0

        def __call__(self, x, y):
            return x / 10.0
    beach = Beach()
    settlement_ground.ground = lambda *_: beach
    try:
        with board_game() as g:
            for seed in range(20):
                g.jobs.rng.seed(seed)
                made = g.jobs._put(("doe", "rabbit_base"), 3, (0.0, 0.0))
                assert len(made) == 3
                for n in made:
                    x, y, z = g.world.things[n].place
                    assert x > 0.0 and y < 5000.0 and abs(z - x / 10.0) < 0.1, (seed, x, y, z)
                    g.world.remove_thing(n)
            beach.dry, many = False, len(g.world.things)
            assert g.jobs._put(("doe",), 3, (0.0, 0.0)) == [] and len(g.world.things) == many      # no land at all: nobody
            settlement_ground.ground = lambda *_: None   # no height map: as before
            assert len(g.jobs._put(("doe",), 3, START[:2])) == 3
    finally:
        settlement_ground.ground = before
    print("a job's animals stand on dry land: OK")


def test_saving():
    with board_game() as g:
        j = g.jobs
        assert j.state()["current"] is None and json.dumps(j.state())
        j.listing()
        job = j._pick("2")
        j.take(job)
        g.kill(job)
        saved = json.loads(json.dumps(j.state()))
        new = J.Jobs(g.world, g.said.append, random.Random(9))
        new.restore(saved)
        assert new.current.title == job.title and new.current.done == 1 and new.current.middle == job.middle
        assert new.current.reward == job.reward and new.state() == saved and not new.resting()
        assert [o.title for o in next(iter(new.offers.values()))] == [o.title for o in next(iter(j.offers.values()))]
        assert next(iter(new.offers.values()))[1] is new.current and new.listing().count("<< yours") == 1
        j.close()
        events.listen(new.listener, "kill")
        for _ in range(job.count - 1):
            g.kill(job)
        assert new.current is None and g.told[-1]["state"] == "done" and new.state()["resting"]
        again = J.Jobs(g.world, None, random.Random(9))
        again.restore(json.loads(json.dumps(new.state())))
        assert again.resting() and again.finished == 1
        for bad in (None, {}, {"current": {"id": 1}}, {"offers": 5}, "x"):
            again.restore(bad)
        assert again.current is None
        new.close(), again.close()
    print("state() and restore() bring the job, its count and the lists back: OK")


def test_the_board_of_the_game():
    with board_game(keeper=False) as g:
        j, b = g.jobs, J.data()["board"]
        spawn = J.board_spawn((START[0] + 300, START[1], START[2]), 180.0)
        inst, = spawn.ds["instances"]
        assert inst["script"] == b["script_number"] == 2771 and inst["state"]["branch_value"] == 0
        assert inst["state"]["branch_bits"] == 4 and inst["state"]["var_members"] == 2 and sorted(inst["state"]["var_values"]) == [0, 1]
        assert spawn.ds["guid_index"] == json.loads(S.GUID_FILE.read_text())["guids"].index(b["guid"])
        number = j.add_board((START[0] + 300, START[1], START[2]), 180.0)
        step(g.world, 1)
        assert number in g.world.things and j.near() == number
        j.feed_input([], 0.0), j.feed_input([25], 0.0), j.feed_input([25], 0.0)
        assert g.said[0] == "Job board: press F, or /job list" and g.said[1].startswith("Job board: 3 job(s)") and len(g.said) == 6, g.said
    with board_game(keeper=False) as g:
        os.environ.update(ALTA_JOBS="1", ALTA_JOBS_BOARD="1")
        one = J.from_env(g.world)
        assert one is not None and len(one.boards) == 1
        one.close()
    print("layer B: the game's own job board is built from read numbers and answers F: OK")


# --- added by the reviewer (review-jobs-and-mail, 23 December 2026) ---------------------------------------------
def test_review_a_finished_job_is_gone():
    """READ DR_JobManager action 37: the finished job is destroyed. Here it stayed on the board and, with
    ALTA_JOBS_COOLDOWN=0, could be taken and told "done" (so paid) again and again."""
    with board_game(ALTA_JOBS_COOLDOWN="0") as g:
        j = g.jobs
        j.listing()
        job = j._pick("1")
        j.take(job)
        for _ in range(job.count):
            g.kill(job)
        offers, = j.offers.values()
        assert job.id not in [o.id for o in offers] and len(offers) == 2 and j.listing().startswith("Job board: 2 job(s)")
        saved = json.loads(json.dumps(j.state()))
        assert job.id not in [r["id"] for rows in saved["offers"].values() for r in rows]
        again = J.Jobs(g.world, None, random.Random(2))
        again.restore(saved)
        assert job.id not in [o.id for rows in again.offers.values() for o in rows]
        again.close()
        assert [t["state"] for t in g.told] == ["taken", "done"]
    print("review: a finished job hangs on no board and cannot be paid twice: OK")


def test_review_restore_tells_nothing_and_done_is_told_once():
    with board_game() as g:
        j = g.jobs
        j.listing()
        job = j._pick("1")
        j.take(job)
        for _ in range(job.count - 1):
            g.kill(job)
        saved = json.loads(json.dumps(j.state()))
        told = len(g.told)
        j.restore(saved), j.restore(saved)                                                       # a save read twice
        assert len(g.told) == told and j.current.done == job.count - 1 and j.finished == 0       # restore tells nobody
        g.kill(job), g.kill(job), g.kill(job)
        assert [t["state"] for t in g.told].count("done") == 1 and j.finished == 1 and j.current is None
        after = json.loads(json.dumps(j.state()))
        j.restore(after), j.restore(after)
        g.kill(job)
        assert [t["state"] for t in g.told].count("done") == 1 and j.finished == 1 and j.resting()
    print("review: restore() tells nothing, and one job is told done once: OK")


def test_review_facts_that_are_wrong():
    """A listener must never raise (events.py); what cannot be read is not counted, and the next good kill still is."""
    with board_game() as g:
        j = g.jobs
        j.listing()
        job = j._pick("1")
        j.take(job)
        who = {"Outlander": "bandit_bow", "Critter": "doe"}[job.target]
        for facts in ({}, {"who": None}, {"who": 5, "place": (1,)}, {"who": "no_such_thing", "place": g.inside(job)},
                      {"who": who, "place": (START[0] + 9e6, START[1] + 9e6)}, {"who": who, "number": [1], "place": (9e9, 9e9, 0)}):
            j.heard("kill", dict(facts))                                                         # straight, not through tell()
        j.heard("tier", {"tier": "x"}), j.heard("tier", {}), j.heard("tier", {"tier": None})
        assert job.done == 0 and j.tier == 1 and g.said == []
        j.heard("kill", {"who": who, "place": "xy"})                                             # no place: the player's own
        assert job.done == (1 if j._inside(job, *g.world.player.position[:2]) else 0)
        before = job.done
        g.kill(job)
        assert job.done == before + 1
    print("review: facts that are wrong are not counted and raise nothing: OK")


def test_review_numbers_checked_against_the_game_files():
    """What the reader does not print, read again by the reviewer out of the game's own files (the recipe
    DCR_JobBoard_Bounty_Poi, whose values are a UTF-16 text the reader skips, and the six curve assets)."""
    d = J.data()
    camp = d["kinds"]["bounty_camp"]
    assert camp["guid"] == "ade6fc03e7511647812ab597556972f0" and camp["script"] == "DR_JobBoard_Eliminate_Poi"
    assert [(c["tier"], c["min"], c["max"]) for c in camp["counts"]] == [(1, 12, 18), (2, 12, 18), (3, 12, 22), (4, 12, 22)]
    assert camp["count_times_by_size"] == {"Micro": [0.16, 0.11], "Small": [0.25, 0.27], "Large": [1.25, 1.25]}
    assert camp["poi_sizes"] == ["Micro", "Large"] and camp["least_tier"] == 2 and len(camp["texts"]) == 12
    assert camp["texts"][1] == {"title": "Help: {SubzoneName}", "text": "{AgentType_other} reported at the {PoiName}. Send help immediately."}
    assert d["curves"] == {
        "C_JobReward_TierScaling_Gold": [[1.0, 1.0, "step"], [2.0, 1.4, "step"], [3.0, 2.0, "step"], [4.0, 2.4, "step"]],
        "C_JobReward_KillScaling_Gold": [[0.0, 1.0, "linear"], [5.0, 1.4, "linear"], [30.0, 2.0, "step"]],
        "C_JobReward_TierScaling_Items": [[1.0, 1.0, "linear"], [4.0, 1.5, "linear"]],
        "C_JobReward_TierScaling_PvPTokens": [[1.0, 1.0, "step"], [2.0, 1.0, "step"], [3.0, 1.5, "step"], [4.0, 2.0, "step"]],
        "C_JobReward_KillScaling_PvPTokens": [[0.0, 1.0, "step"], [5.0, 1.4, "linear"], [30.0, 2.0, "step"]],
        "C_JobReward_TierScaling_RecipeDropRate": [[1.0, 1.0, "linear"], [2.0, 4.0, "step"]]}
    print("review: the camp job and the curves are as the game's files have them: OK")


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
