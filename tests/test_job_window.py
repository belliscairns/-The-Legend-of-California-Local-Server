"""The taken job on the game's own HUD (ds/world/job_window.py, ALTA_JOB_WINDOW). Offline: nothing here was seen in the game.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_job_window.py"""
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import job_window as W, panels, producer, script_state, sim, spawns, window_registry, windows  # noqa: E402
from ds.world.inventory import EntityRef  # noqa: E402
from tests.test_commands import step as step_unsent  # noqa: E402
from tests.test_jobs import board_game  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
READER = os.path.join(HERE, "..", "..", "emulator_out", "swarm4", "game-side", "reader")
NOTE = os.path.join(HERE, "..", "..", "project-status", "05-entity-sync", "ANNOUNCING_NUMBERS.md")
BODY = "12:c,225:0800000000000000,279:1000000000000000,34:50,9:0,365:0"


class window:
    """A world with a shopkeeper and the jobs (tests.test_jobs.board_game), ALTA_JOB_WINDOW as given, and the join made."""

    def __init__(self, switch="", **more):
        self.switch, self.more = switch, more

    def __enter__(self):
        self.before, self.joined = os.environ.pop(W.SWITCH, None), W._now
        self.texts, self.cards, self.announced = dict(W._texts), dict(W._cards), dict(producer.ANNOUNCED)
        W._texts.clear()
        W._cards.clear()
        W._parts.clear()
        if self.switch:
            os.environ[W.SWITCH] = self.switch
        self.game = board_game(**self.more)
        g = self.game.__enter__()
        g.changes = []
        if W.window_level():                             # the window needs the panels: they open and close it
            g.panels = panels.HudPanels()
            g.scripts = g.panels.body_scripts(BODY) if "job_window" in [part.name for part in window_registry.PARTS] \
                else W.body_scripts(BODY)
            numbers = [(3 + n, int(item.partition(":")[0]), shape(int(item.partition(":")[0])) or {})
                       for n, item in enumerate(g.scripts.split(","))]
            g.instances = W.with_copies(numbers)
            g.tracker = W.joined(g.world, g.jobs, g.panels._changed)
        else:
            g.tracker = W.joined(g.world, g.jobs, lambda: g.changes.append(g.world.clock))
        return g

    def __exit__(self, *_):
        if W._now is not None:
            W._now.close()
        self.game.__exit__()
        W._now = self.joined
        W._parts.clear()
        windows.WINDOWS.pop(W.NAME, None)
        panels.PANEL_ASSET.pop(W.NAME, None)
        W._texts.clear()
        W._texts.update(self.texts)
        W._cards.clear()
        W._cards.update(self.cards)
        producer.ANNOUNCED.clear()
        producer.ANNOUNCED.update(self.announced)
        os.environ.pop(W.SWITCH, None)
        if self.before is not None:
            os.environ[W.SWITCH] = self.before


def step(world, seconds):
    """As tests.test_commands.step, and after every step the job's things count as sent to the game with their script data
    (what producer._fit notes when a message goes out; no messages are built here)."""
    prod = world.producer
    for _ in range(round(seconds * 20)):
        world.step(0.05)
        for number, thing in world.things.items():
            if thing.key in W.RECIPES and number in prod.entities:
                prod._shown.add(number)
                prod._data_frame.setdefault(number, prod.frame_index)


def shape(netid, mode=producer.DS_SYNC_SIMULATED):
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return script_state.state_for(sim.ADIC_RECORDS[netid], mode)


def take(g, target=None):
    g.jobs.listing()
    offers, = g.jobs.offers.values()
    job = next((o for o in offers if o.target == target), offers[0])
    g.jobs.take(job)
    return job


def job_things(g):
    return [t for t in g.world.things.values() if t.key in W.RECIPES]


def test_the_numbers_are_the_games():
    """Every number of job_window.py, against the recorded layouts and (where the folder is there) the reader's text."""
    assert W.kinds_fit() == "", W.kinds_fit()
    tracker = shape(W.TRACKER)
    assert (tracker["var_members"], tracker["branch_bits"], tracker["var_type"]) == (2, 7, 5)
    assert tracker["var_kinds"][W.TRACKED_JOB] == shape(W.MAP_WINDOW)["var_kinds"][W.MAP_WINDOW_MEMBER] == (4, "14d394fa0")
    task, kill, root = (shape(n, producer.DS_SYNC_REMOTE) for n in (W.TASK, W.KILL, W.ROOT))
    assert (task["var_members"], task["branch_bits"]) == (8, 12) and W.TASK_BITS < 1 << task["branch_bits"]
    assert (kill["var_members"], kill["branch_bits"]) == (2, 5) and W.KILL_BITS < 1 << kill["branch_bits"]
    assert root["branch_bits"] == 9
    assert task["var_kinds"][W.TASK_TITLE] == task["var_kinds"][4] == (16, "14d447aa8"), "title and description are Strings"
    for key, (name, guid) in W.RECIPES.items():
        recipe = W._recipe(key)
        assert spawns.root_script_netid(recipe) == W.ROOT and recipe.guid == guid and spawns.guid_row(recipe)
        assert sim.name_to_netid(recipe.dcr) in (1682, 1991), "both recipes have a short number"
    with open(NOTE, encoding="utf-8") as f:
        note = f.read()
    rows = [line for line in note.splitlines() if any(str(n) in line for n in range(W.FIRST_NUMBER, W.FIRST_NUMBER + W.NUMBERS))]
    assert all("job_window" in line for line in rows), "a number of ours is taken by somebody else"
    if not os.path.isdir(READER):
        print("the numbers fit the recorded layouts (the reader's text is not here): OK")
        return

    def text(name):
        with open(os.path.join(READER, "out", name + ".txt"), encoding="utf-8") as f:
            return [" ".join(line.split()) for line in f]
    hud = text("DR_HUD_TrackingList")
    assert any(line.startswith("======== DR_HUD_TrackingList : RootScript NetId 1405") for line in hud)
    assert any(line.startswith("v4 rem - view - sim 1 TrackedJob: Entity") for line in hud)
    assert "Title: ^TrackedJob.ITask.Title" in hud and any("[3] Predicting Client Only {bit 5" in line for line in hud)
    task_text = text("DR_Component_Task")
    assert any(line.startswith("v7 rem 5 view 5 sim 7 TaskTitle: String") for line in task_text)
    assert any(line.startswith("v11 rem 6 view 6 sim 9 SelectedTier: Asset") for line in task_text)
    assert any(line.startswith("[0] Implement in State {bit 0}") for line in task_text)
    assert any(line.startswith("[6] Implement Out State {bit 3}") for line in task_text) and "Title: TaskTitle" in task_text
    kill_text = text("DR_Component_Task_Kill")
    assert any(line.startswith("v3 rem 0 view 0 sim 3 SelectedAgentType: Asset") for line in kill_text)
    assert any(line.startswith("v4 rem 1 view 1 sim 4 SelectedKillCount: Number") for line in kill_text)
    assert any(line.startswith("[2] Implement Out State {bit 2}") for line in kill_text)
    body_hud = text("DR_PlayerBody_HUD")
    at = body_hud.index("Recipe: DR_HUD_TrackingList")
    assert body_hud[at - 2].startswith("[11] Create Component State"), "the HUD script makes it on the body"
    assert any(line.startswith("======== DR_JobBoard_Eliminate_Subzone : RootScript NetId 1563")
               for line in text("DR_JobBoard_Eliminate_Subzone"))
    with open(os.path.join(READER, "index.tsv"), encoding="utf-8") as f:
        index = {row[0]: row[1] for row in (line.split("\t") for line in f) if len(row) > 1}
    assert {t: int(index[f"STUI_ETier_{t}"]) for t in W.TIERS} == W.TIERS
    assert {k: int(index[f"STUI_TAgentType_{k}"]) for k in W.TARGETS} == W.TARGETS
    assert index["STUI_TAgentType_Predator"] == index["STUI_TAgentType_Wolf"] == "", "these two have no number: left out"
    lib = text("DR_Lib_Jobs")
    assert "Out.Pulses[0].Data[0].Value: CancelJob_ClientRequest{Requester=Self, JobManager=Manager}" in lib
    print("every number is the game's: OK")


def test_off_changes_nothing():
    for off in ("", "0", "off", "nonsense"):
        with window(off) as g:
            assert g.tracker is None and W._now is None
            assert W.body_scripts(BODY) == BODY
            job = take(g)
            step(g.world, 3)
            assert not job_things(g) and producer.ANNOUNCED == {} and W._texts == {} and g.changes == []
            assert W.live_state(W.TRACKER, shape(W.TRACKER)) is None
            assert not W.feed(cancel_shot()) and g.jobs.current is job
    before = os.environ.pop(W.SWITCH, None)
    try:
        p = panels.HudPanels()
        assert str(W.TRACKER) not in p.body_scripts(BODY).split(","), "nothing of this file is on the body without the switch"
    finally:
        if before is not None:
            os.environ[W.SWITCH] = before
    print("off, nothing is sent: OK")


def test_the_words():
    assert W.chosen("") == W.chosen("0") == W.chosen("off") == frozenset()
    assert W.chosen("1") == W.chosen("track") == {"track"} and W.chosen("hud, entity") == {"hud", "entity"}
    assert W.on_body({"hud"}) and not W.in_world({"hud"}) and not W.named({"hud"})
    assert W.in_world({"entity"}) and not W.on_body({"entity"}) and not W.named({"entity"})
    for word in ("track", "count", "progress"):
        assert W.on_body({word}) and W.in_world({word}) and W.named({word})
    print("the words of the switch: OK")


def test_hud_alone():
    with window("hud") as g:
        assert W.body_scripts(BODY) == BODY + ",1405" and W.body_scripts(BODY + ",1405") == BODY + ",1405"
        assert W.body_scripts("12:c,34:50") == "12:c,34:50", "not without the HUD script"
        take(g)
        step(g.world, 3)
        assert not job_things(g) and producer.ANNOUNCED == {} and g.changes == []
        assert W.live_state(W.TRACKER, shape(W.TRACKER)) is None, "the script is there with nothing in it"
        empty = producer.encode_ds_payload([(9, W.TRACKER, shape(W.TRACKER))], producer.DS_SYNC_SIMULATED)
        assert empty.num_bits > 0
    print("hud: the script alone: OK")


def test_entity_alone():
    with window("entity") as g:
        assert W.body_scripts(BODY) == BODY
        job = take(g, "Outlander")
        step(g.world, 3)
        thing, = job_things(g)
        assert thing.key == ("job_bounty" if job.target in W.BANDITS else "job_hunt") and thing.health is None
        number = W._texts[W.plain(job.title)]
        assert W.FIRST_NUMBER <= number < W.FIRST_NUMBER + W.NUMBERS and producer.ANNOUNCED == {number: W.plain(job.title)}
        assert W.live_state(W.TRACKER, shape(W.TRACKER)) is None and g.changes == [], "nobody names it"
        ds = W.job_spawn(job, number, (0.0, 0.0, 0.0), g.tracker.words).ds
        root, task = ds["instances"]
        assert (root["script"], root["state"]["branch_value"], root["state"].get("var_values")) == (W.ROOT, 0, None)
        assert (task["script"], task["state"]["branch_value"]) == (W.TASK, 0b1001) and list(task["state"]["var_values"]) == [5]
        assert task["state"]["var_values"][5].number == number and ds["mode"] == producer.DS_SYNC_REMOTE
        assert all(i["interfaces"] == 4 and i["entry"] == 0 for i in ds["instances"]) and ds["guid_count"] > ds["guid_index"]
        assert script_state.fitting_values(task["state"], W.TASK) == task["state"]["var_values"], "the kinds fit"
        assert spawns.encode_ds_data(ds["instances"], ds["mode"], 0, ds["guid_index"], ds["guid_count"]).num_bits > 100
        g.jobs.abandon()
        step(g.world, 1)
        assert not job_things(g) and producer.ANNOUNCED == {}, "gone with the job, and its text is not announced any more"
        assert W._texts == {W.plain(job.title): number}, "the number stays the text's for this run"
    print("entity: the job is a thing, nobody names it: OK")


def test_track():
    with window("1") as g:
        state = shape(W.TRACKER)
        job = take(g)
        step(g.world, 0.7)
        thing, = job_things(g)
        assert W.live_state(W.TRACKER, state) is None and g.changes == [], "in the world first, named a second later"
        step(g.world, 1.5)
        made = W.live_state(W.TRACKER, state)
        assert made["var_values"] == {W.TRACKED_JOB: EntityRef(thing.number)} and made["branch_value"] == 0
        assert len(g.changes) == 1, "the body's scripts go out again once"
        assert W.live_state(W.TASK, shape(W.TASK)) is None and W.live_state(703, shape(703)) is None
        with_job = producer.encode_ds_payload([(9, W.TRACKER, made)], producer.DS_SYNC_SIMULATED)
        without = producer.encode_ds_payload([(9, W.TRACKER, state)], producer.DS_SYNC_SIMULATED)
        assert with_job.num_bits > without.num_bits
        assert script_state.fitting_values(made, W.TRACKER) == made["var_values"]
        step(g.world, 5)
        assert len(g.changes) == 1 and len(job_things(g)) == 1, "nothing more while the job stays as it is"
        # the job ends: first the name goes, the thing a second later
        g.jobs.abandon()
        step(g.world, 0.6)
        assert W.live_state(W.TRACKER, state) is None and len(g.changes) == 2 and job_things(g), "un-named, still there"
        step(g.world, 1.2)
        assert not job_things(g) and producer.ANNOUNCED == {}
        # a thing that was taken away behind our back is never named
        job = take(g)
        step(g.world, 2)
        assert W.live_state(W.TRACKER, state) is not None
        g.world.remove_thing(g.tracker.named.number)
        assert W.live_state(W.TRACKER, state) is None
        os.environ[W.SWITCH] = "0"
        assert W.live_state(W.TRACKER, state) is None and W.body_scripts(BODY) == BODY
    print("track: named after it is there, un-named before it goes: OK")


def test_not_named_before_it_was_sent():
    """A thing that waits for room in a message (producer._fit) is in the world but the game does not have it: no name."""
    with window("track") as g:
        state = shape(W.TRACKER)
        take(g)
        step_unsent(g.world, 12)
        thing, = job_things(g)
        assert thing.number not in g.world.producer._shown, "this test's steps send nothing"
        assert g.tracker.named is None and g.tracker.coming.told and W.live_state(W.TRACKER, state) is None and g.changes == []
        step(g.world, 0.5)
        assert W.live_state(W.TRACKER, state) is None, "sent now, named a second later"
        step(g.world, 1.2)
        assert W.live_state(W.TRACKER, state)["var_values"] == {W.TRACKED_JOB: EntityRef(thing.number)}
        # taken away behind our back: un-named, and put in the world again
        g.world.remove_thing(thing.number)
        step(g.world, 0.3)
        assert g.tracker.named is None and len(g.changes) == 2
        step(g.world, 2)
        assert g.tracker.named is not None and g.tracker.named.number in g.world.things and len(g.changes) == 3
    print("not named before the game was sent it: OK")


def test_a_finished_job():
    with window("track") as g:
        job = take(g, "Outlander")
        step(g.world, 2)
        assert W.live_state(W.TRACKER, shape(W.TRACKER)) is not None
        for _ in range(job.count):
            g.kill(job)
        assert g.jobs.current is None
        step(g.world, 2.5)
        assert W.live_state(W.TRACKER, shape(W.TRACKER)) is None and not job_things(g) and producer.ANNOUNCED == {}
    print("a finished job leaves the HUD: OK")


def test_count():
    with window("count") as g:
        job = take(g, "Outlander")
        step(g.world, 2)
        ds = W.job_spawn(job, 12500, (0.0, 0.0, 0.0), g.tracker.words).ds
        root, task, kill = ds["instances"]
        assert task["state"]["var_values"][W.TASK_TIER].netid == W.TIERS[job.tier]
        assert (kill["script"], kill["state"]["branch_value"]) == (W.KILL, 0b111)
        assert kill["state"]["var_values"][W.KILL_COUNT] == float(job.count)
        assert kill["state"]["var_values"][W.KILL_TYPE].netid == W.TARGETS[job.target]
        for inst in (task, kill):
            assert script_state.fitting_values(inst["state"], inst["script"]) == inst["state"]["var_values"]
        assert W.live_state(W.TRACKER, shape(W.TRACKER)) is not None
        wolf = type("J", (), {"target": "Wolf", "tier": 9, "count": 2, "title": "Wolves"})()
        kill = W.job_spawn(wolf, 12500, (0.0, 0.0, 0.0), {"count"}).ds["instances"][2]
        assert list(kill["state"]["var_values"]) == [W.KILL_COUNT], "a kind without a number is left out, not guessed"
    print("count: how many of whom, and the tier: OK")


def test_progress():
    with window("progress") as g:
        state = shape(W.TRACKER)
        job = take(g, "Outlander")
        step(g.world, 2)
        first = g.tracker.named
        assert producer.ANNOUNCED == {first.text: f"{W.plain(job.title)} (0/{job.count})"}
        g.kill(job)
        assert job.done == 1
        step(g.world, 0.7)
        assert len(job_things(g)) == 2 and W.live_state(W.TRACKER, state)["var_values"][W.TRACKED_JOB].entity_id == first.number
        step(g.world, 1.2)
        second = g.tracker.named
        assert second is not first and W.live_state(W.TRACKER, state)["var_values"][W.TRACKED_JOB].entity_id == second.number
        assert len(job_things(g)) == 2, "the old one goes only after the game has the new name"
        step(g.world, 1.5)
        assert [t.number for t in job_things(g)] == [second.number]
        assert producer.ANNOUNCED == {second.text: f"{W.plain(job.title)} (1/{job.count})"}
        # no number left: the plain title if it has one, else nothing; never a number that was not announced
        W._texts.update({f"filler {n}": 0 for n in range(W.NUMBERS)})
        g.kill(job)
        step(g.world, 3)
        assert g.tracker.named is second and g.tracker.failed is not None, "it keeps what it shows"
    with window("progress") as g:
        long = take(g)
        long.title = "x" * 200
        assert len(W.title_of(long, True)) <= W.LETTERS and W.title_of(long, True).endswith(f"(0/{long.count})")
        assert W.plain("Caf\u00e9  \x01 ") == "Caf" and W.number_of("") is None
    print("progress: the title counts, one thing at a time is named: OK")


def test_a_second_join():
    with window("track") as g:
        take(g)
        step(g.world, 2)
        old = g.tracker
        assert producer.ANNOUNCED
        g.world.new_game()
        assert W.live_state(W.TRACKER, shape(W.TRACKER)) is None, "the join before names nothing in the new world"
        new = W.joined(g.world, g.jobs, None)
        assert new is not old and producer.ANNOUNCED == {} and old.named is None
        step(g.world, 2.5)
        assert new.named is not None and new.there(new.named), "the job that was kept is shown again"
    print("leaving and joining again: OK")


def cancel_shot(body=3):
    from ds.world import window_actions as A
    inner = {"Name": "STU_CancelJob_ClientRequest", "Type": "8e731c5b331dc30e", "TypeStore": 0,
             "Value": {"Requester": body, "JobManager": 1}}
    leaving = {"Name": "_+DR_Lib_Jobs+RootScript_Proxy8+OutLink0", "Type": "e876cd9c9282e9b8", "TypeStore": 0,
               "Value": {"CancelJobRequest": inner}}
    assert A.exit_of(leaving) == W.CANCEL_EXIT and A.content(leaving)[0] == W.CANCEL_REQUEST
    return {"UserWidgetInputs": [], "ClientOnlyExitInputs": [{"SourceNodeId": {"Data": {"EntityId": 1, "InstanceId": 7, "NodeIndex": 14}},
                                                              "Data": leaving, "LinkIndex": 0}]}


def test_the_games_own_abandon():
    from ds.world import window_actions as A
    assert A.type_key("_+DR_Lib_Jobs+RootScript_Proxy8+OutLink0") == "e876cd9c9282e9b8"
    assert A.type_key("STU_CancelJob_ClientRequest") == "8e731c5b331dc30e"
    assert [m[0] for m in A.lookup("8e731c5b331dc30e")[1]] == ["Requester", "JobManager"]
    with window("track") as g:
        job = take(g)
        assert not W.feed(cancel_shot(body=77)) and g.jobs.current is job, "somebody else's request"
        assert not W.feed({"UserWidgetInputs": []}) and not W.feed({"ClientOnlyExitInputs": [{"Data": {"Name": "x"}}]})
        assert W.feed(cancel_shot()) and g.jobs.current is None and "Job given up" in g.said[-1]
        assert not W.feed(cancel_shot()) and "no job" in g.said[-1] and g.tracker.clicks == 3
    print("the game's own request to give a job up: OK")


def test_in_the_panels():
    """With the hooks of the note in ds/world/panels.py (since 24 December: declared in window_registry.py): the body carries
    1405 and its state names the job. Without them this test says so and checks the module's own functions the same way."""
    hooked = "job_window" in [part.name for part in window_registry.PARTS]
    with window("track") as g:
        p = panels.HudPanels()
        scripts = p.body_scripts(BODY)
        if hooked:
            assert scripts.split(",")[-1] == str(W.TRACKER), scripts
        else:
            scripts = W.body_scripts(scripts)
        numbers = {int(s.partition(":")[0]): 3 + n for n, s in enumerate(scripts.split(","))}
        take(g)
        step(g.world, 2)
        state = shape(W.TRACKER)
        made = (p.live_state(W.TRACKER, state, 3, numbers) if hooked else None) or W.live_state(W.TRACKER, state)
        assert made["var_values"][W.TRACKED_JOB] == EntityRef(g.tracker.named.number)
    print(f"in the panels ({'hooks are in' if hooked else 'hooks are NOT in yet: the module alone'}): OK")


# ---- the job giver's window (window, card, accept) ---------------------------------------------------------------
class Bits:
    """Reads a BitWriter back, the way the game's readers named in job_window.py do."""

    def __init__(self, w):
        self.r = producer.BitReader(w.to_bytes())
        self.left = w.num_bits

    def bit(self):
        self.left -= 1
        return self.r.read_bit()

    def bits(self, n):
        self.left -= n
        return self.r.read_bits(n)

    def small(self):                                     # 14602e0b0: `0`+4, `10`+8, `110`+32, `111` = 0
        if not self.bit():
            return self.bits(4)
        if not self.bit():
            return self.bits(8)
        return 0 if self.bit() else self.bits(32)

    def signed(self, widths):                            # 146f1e1b0 (8, 16, 32) and 146f1df60 (4, 8, 32)
        if not self.bit():
            width = widths[0]
        elif not self.bit():
            width = widths[1]
        elif self.bit():
            return 0
        else:
            width = widths[2]
        sign = self.bit()
        return -self.bits(width) if sign else self.bits(width)


def read_played(w, own):
    """jobswin/146f485c0.c, line by line: -> {entity: [(instance, the second number or -1)]}."""
    b, out, entity = Bits(w), {}, own
    for _ in range(b.small()):
        entity += b.signed((8, 16, 32))
        last, rows = 0, out.setdefault(entity, [])
        while b.bit():
            last += b.signed((4, 8, 32))
            rows.append((last, b.small() if b.bit() else -1))
    assert b.left == 0, "every bit of the note is read"
    return out


def press_f(g):
    g.jobs.feed_input(frozenset(), 0.0, False)
    g.jobs.feed_input(frozenset({25}), 0.0, False)
    g.jobs.feed_input(frozenset(), 0.0, False)


GIVER, PART, MAIN = W.INSTANCE, W.INSTANCE + 1, W.INSTANCE + 2
TIERS = [W.INSTANCE + 3 + 4 * n for n in range(4)]
ROWS = [[t + 1, t + 2, t + 3] for t in TIERS]


def body(g):
    """{instance: (script, state)} of the body as it goes out now (ds/server.py, wire_instances)."""
    rows = W.with_parts([(a, net, W.live_state(net, st, 3, {}) or st) for a, net, st in g.instances], 3)
    assert [a for a, _, _ in rows] == sorted({a for a, _, _ in rows})
    return {a: (net, st) for a, net, st in rows}


def now(g, number):
    """The state of the body's instance `number` as the game would be sent it now; None: it is not on the body."""
    return body(g).get(number, (None, None))[1]


def click_shot(instance, node, event, entity=3):
    return {"UserWidgetInputs": [{"NodeId": {"Data": {"EntityId": entity, "InstanceId": instance, "NodeIndex": node}},
                                  "PulseName": event, "Parameters": []}], "ClientOnlyExitInputs": []}


def whole_body(g):
    """All of the body's scripts as the one record the game is sent: every value of the window's scripts fits the recorded
    kind of its variable (a value that does not fit is left out by the writer), and the record can be written.
    (producer.decode_ds_data cannot read variable values back, so the notes are read back one by one in the tests.)"""
    live = [(a, net, st) for a, (net, st) in body(g).items()]
    for _, net, st in live:
        if net in (W.GIVER, W.PART, W.MAIN, W.TIER, W.ROW):
            fitting = script_state.fitting_values(st, net) or {}
            assert set(fitting) >= set(st.get("var_values") or {}), (net, st.get("var_values"))
            assert st.get("branch_value", 0) < 1 << st["branch_bits"]
            assert all(node < st["nodes"] for node in st.get("custom_data") or {})
    data = producer.encode_ds_data(live, producer.DS_SYNC_SIMULATED)
    return {a: {"state": st} for a, _, st in live}, data.num_bits


def test_the_windows_numbers():
    """Every number of the window against the recorded layouts, the dictionary and the reader's text."""
    assert W.window_fit("accept") == "", W.window_fit("accept")
    for netid, path in W.PART_NAMES.items():
        assert sim.ADIC_RECORDS[netid] == producer.ds_asset_id(path), netid
    assert W.window_level({"hud"}) == "" and W.window_level({"window", "bits"}) == "window"
    assert W.window_level({"card"}) == "card" and W.window_level({"accept", "window"}) == "accept"
    if not os.path.isdir(READER):
        print("the window's numbers fit the recorded layouts (the reader's text is not here): OK")
        return

    def text(name):
        with open(os.path.join(READER, "out", name + ".txt"), encoding="utf-8") as f:
            return [" ".join(line.split()) for line in f]
    giver, lib = text("DR_Component_JobGiver"), text("DR_Lib_Jobs")
    for line in ("======== DR_Component_JobGiver : RootScript NetId 2607 5 states, 9 actions, 12 branch bits (recorded in the game: 12)",
                 "v0 rem 0 view 0 sim 0 Interactors: EntityArray = empty used by [4]",
                 "v3 rem 2 view 2 sim 3 PanelEnum: Asset = none",
                 "[4] For Each Target State {bit 11, inside: part RootScript_Proxy0 NetId 4624} <- start",
                 "======== DR_Component_JobGiver : RootScript_Proxy0 NetId 4624 10 states, 2 actions, 21 branch bits (recorded in the game: 21)",
                 "v0 rem 0 view 0 sim 0 VisiblePanels: AssetArray = empty used by [0]",
                 "v1 rem - view - sim 1 JobList: EntityArray = empty used by [6, 8]",
                 "v2 rem 1 view 1 sim 2 panelsWidget: NodeHandle = default used by [4]",
                 "v3 rem - view - sim 3 panelWidget: NodeHandle = default used by [7]",
                 "v4 rem - view - sim 4 JobsWidget: NodeHandle = default used by [7]",
                 "v5 rem - view - sim 5 src: Entity = no entity used by [4, 5, 6]",
                 "[9] ProxyImplementInState (no source text) {bit 0}",
                 "[0] Condition State if VisiblePanels.Any(Val => Val == ^PanelEnum) {bit 1} <- outside:4 in RootScript.Proxy",
                 "[1] Invoke State {bits 2-13} <- 0.WhileActive",
                 "[4] Widget State {bit 16} <- 3.WhileActive",
                 'Title: Text("GameUI", "PanelHeader.Jobs")',
                 "[6] Invoke Procedure Entity State {bits 19-20} <- 5.Output"):
        assert line in giver, line
    for line in ("======== DR_Lib_Jobs : RootScript_Proxy0 NetId 3988 15 states, 3 actions, 22 branch bits (recorded in the game: 22)",
                 "v0 rem - view - sim 0 JobList: EntityArray = empty used by [2, 7, 8]",
                 "v2 rem 0 view 0 sim 1 MainWidget: NodeHandle = default used by [1, 12]",
                 "v4 rem 1 view 1 sim 2 Player: Entity = no entity used by [3, 5, 9, 14]",
                 "v7 rem 2 view 2 sim 3 SelectedJob: Entity = no entity used by [3, 4, 5, 6, 9, 10, 11, 12]",
                 "v8 rem - view - sim 4 JobGiver: Entity = no entity",
                 "[0] Procedure In {bits 4-5} <- outside:Define State Procedure.Proxy",
                 "[1] Procedure Out {bit 6} <- 0.WhileActive",
                 "[2] Condition State if JobList {bit 7} <- 0.Data",
                 "[3] Widget State {bit 8} <- 0.Data",
                 "[6] Invoke State {bits 11-13} <- 3.WhileActive",
                 "[7] Condition State if JobList {bit 14} <- 6.WhileActive",
                 "[8] For Each Value State {bit 15, inside: part RootScript_2_EachTier} <- 7.WhileTrue",
                 "[10] Condition State if SelectedJob {bit 19} <- 7.WhileTrue",
                 "[16] action Condition Action <- 3.ClickedAccept",
                 "======== DR_Lib_Jobs : RootScript_2_EachTier NetId none 3 states, 0 actions, 3 branch bits (recorded in the game: 3)",
                 "v0 rem - view - sim 0 GroupWidget: NodeHandle = default",
                 "v1 rem - view - sim 1 Tier: Asset = none used by [0, 1]",
                 "[0] Widget State {bit 1} <- outside:8 in RootScript_Proxy0.Proxy",
                 "[1] For Each Value State {bit 2, inside: part RootScript_3_EachJob} <- 0.WhileActive",
                 "======== DR_Lib_Jobs : RootScript_3_EachJob NetId none 3 states, 1 actions, 2 branch bits (recorded in the game: 2)",
                 "v0 rem - view - sim 0 Job: Entity = no entity used by [0, 2]",
                 "[0] Widget State {bit 1} <- 2.Proxy",
                 "[3] action Set Variable Action ^^SelectedJob = Job <- 0.OnLeftClicked"):
        assert line in lib, line
    task = text("DR_Component_Task")
    assert any(line.startswith("v6 rem 4 view 4 sim 6 TaskDescription: String") for line in task)
    assert any(line.startswith("v0 rem 0 view 0 sim 0 CriteriaStatus: Record = Criteria_Status") for line in task)
    with open(os.path.join(READER, "index.tsv"), encoding="utf-8") as f:
        index = {row[0]: row[1] for row in (line.split("\t") for line in f) if len(row) > 1}
    assert int(index["STUI_EJobs"]) == W.PANEL
    print("the window: every number is the game's: OK")


def test_the_notes():
    """The three notes a state leaves, read back the way the game's readers do."""
    assert read_played(W.played(3, {3: [9]}), 3) == {3: [(9, -1)]}
    assert read_played(W.played(3, {3: [17, 300], 5000: [1]}), 3) == {3: [(17, -1), (300, -1)], 5000: [(1, -1)]}
    assert read_played(W.played(70, {3: [9]}), 70) == {3: [(9, -1)]}, "an entity below the state's own"
    assert read_played(W.played(3, {}), 3) == {}
    assert W.played(3, {3: [9]}).num_bits == 5 + 3 + 1 + 6 + 1 + 1, "one entity, itself, one more, 0 sign 4 bits, no number, end"
    from ds.world import tip_widget
    one = [(20, W.TIERS[1]), (24, W.TIERS[2])]
    assert W.asset_copies(one).to_bytes() == tip_widget.asset_copies(one).to_bytes(), "the form that drew the tip box"
    from ds.world import mail_window
    two = [(21, 150), (22, 151), (23, 9000)]
    assert W.entity_copies(two).to_bytes() == mail_window.entity_copies(two).to_bytes(), "the same below 256"
    try:
        W.entity_copies([(5, 1), (4, 2)])
        raise AssertionError("instance numbers that go down are refused")
    except ValueError:
        pass
    print("the notes: played scripts, a copy per asset, a copy per entity: OK")


def test_off_no_window():
    for off in ("", "hud", "track,count"):
        with window(off):
            body = [(3 + n, int(i.partition(":")[0]), {}) for n, i in enumerate(BODY.split(","))]
            assert W.with_copies(body) is body and W.with_parts(body, 3) is body and W._parts == {}
            assert str(W.GIVER) not in W.body_scripts(BODY)
            assert W.live_state(W.GIVER, shape(W.GIVER)) is None and W.live_state(W.PART, dict(shape(W.PART), parent=4)) is None
            assert W.command("window") is None and not W.feed_input(frozenset({25}))
    print("without window, card or accept nothing of the window is on the body: OK")


def test_window_alone():
    with window("window") as g:
        # at the join and while it is shut: nothing at all of it, neither a script nor a text nor a thing
        assert W.body_scripts(BODY) == BODY and not {str(n) for n in (W.GIVER, W.PART, W.MAIN)} & {
            item.partition(":")[0] for item in g.scripts.split(",")}
        assert g.panels.with_copies(g.instances) is g.instances and W.with_parts(g.instances, 3) is g.instances
        closed, closed_bits = whole_body(g)
        assert max(closed) < W.INSTANCE and producer.ANNOUNCED == {}
        # F at the giver opens it
        before = g.panels.version
        press_f(g)
        assert g.tracker.stage == "open" and g.panels.open == W.NAME and g.panels.version == before + 1
        assert not job_things(g) and producer.ANNOUNCED == {}, "the frame alone needs no job in the world"
        at = body(g)
        assert [(n, at[n][0]) for n in sorted(at) if n >= W.INSTANCE] == [(GIVER, W.GIVER), (PART, W.PART)]
        root, part = now(g, GIVER), now(g, PART)
        assert root["branch_value"] == 0 and "custom_data" not in root and "parent" not in root
        assert root["var_values"][W.G_ENUM].netid == W.PANEL
        assert [e.entity_id for e in root["var_values"][W.G_INTERACTORS].items] == [3]
        assert part["parent"] == GIVER and part["branch_value"] == W.P_LINK | W.P_OPEN and "custom_data" not in part
        assert part["var_values"][W.P_PANEL_WIDGET].__dict__ == {"entity": 3, "instance": PART, "node": 4}
        assert part["var_values"][W.P_PANELS_WIDGET].__dict__ == {"entity": 3, "instance": 5, "node": 25}
        assert [a.netid for a in part["var_values"][W.P_VISIBLE].items] == [W.PANEL]
        assert part["var_values"][W.P_SRC].entity_id == 3, "the body, as in the shop window: the giver may go while it is named"
        hud = g.panels.live_state(279, shape(279), 3, {279: 5})
        assert [a.netid for a in hud["var_values"][panels.HUD_VISIBLE].items] == [W.PANEL] and hud["branch_value"] & 1
        opened, open_bits = whole_body(g)
        assert opened[PART]["state"]["parent"] == GIVER and 0 < open_bits - closed_bits < W.WINDOW_BITS
        # the X of the frame closes it, and all of it is gone from the body
        assert not W.feed(click_shot(PART, W.P_FRAME, "OnClosed", entity=77)), "of another entity: not ours"
        assert W.feed(click_shot(PART, W.P_FRAME, "OnClosed")) and g.panels.open is None and g.tracker.stage == "closed"
        assert W.with_parts(g.instances, 3) is g.instances and W._parts == {}
        # the chat
        assert g.jobs.command("window") == "The job window opens." and g.panels.open == W.NAME
        assert g.jobs.command("close") == "The job window is closed." and g.panels.open is None
        # who walks away has it closed
        step(g.world, 0.5)
        press_f(g)
        here = g.world.player.position
        g.world.player.position = (here[0] + 2000.0, *here[1:])
        step(g.world, 0.5)
        assert g.panels.open is None and g.tracker.stage == "closed"
        g.world.player.position = here
        step(g.world, 0.5)
        g.world.remove_thing(g.vendor)
        try:
            g.jobs.command("window")
            raise AssertionError("no giver near: refused")
        except ValueError:
            pass
        press_f(g)
        assert g.panels.open is None
    with window("window,bits") as g:
        press_f(g)
        assert now(g, GIVER)["branch_value"] == W.G_EACH_BIT
        assert now(g, PART)["branch_value"] == W.P_LINK | W.P_OPEN | W.P_PANEL_ON | W.P_FRAME_BIT
        whole_body(g)
    print("window: nothing before F, the frame while it is open, nothing after its X: OK")


def test_nonote():
    """The two played-scripts notes come with the word `note` only (`nonote` still takes them out) and change nothing else; and
    the copies of a "for each value" count their instance with 32 bits above 255 (146f1e930), as the tip box and the red lines."""
    from ds.world import tip_widget
    far = [(20, W.TIERS[1]), (300, W.TIERS[2]), (21063, W.TIERS[3])]
    assert W.asset_copies(far).to_bytes() == tip_widget.asset_copies(far).to_bytes()
    b = Bits(W.entity_copies([(21064, 150)]))
    assert b.bit() == 1 and b.signed((4, 8, 32)) == 21064
    assert W.chosen("window,note") == {"window", "note"} and W.window_level(W.chosen("nonote,note")) == ""
    with window("nonote"):
        assert W.body_scripts(BODY) == BODY and W._parts == {}, "the word alone puts nothing on the body"
    seen = {}
    for words in ("card", "card,note", "card,note,nonote"):
        with window(words) as g:
            press_f(g)
            step(g.world, 2)
            assert g.panels.open == W.NAME
            seen[words] = {n: (st["branch_value"], sorted(st["var_values"]), sorted(st.get("custom_data") or {}))
                           for n, (_, st) in body(g).items() if n >= W.INSTANCE}
            if words == "card,note":
                assert read_played(now(g, GIVER)["custom_data"][W.G_EACH], 3) == {3: [(PART, -1)]}
                assert read_played(now(g, PART)["custom_data"][W.P_CALL], 3) == {3: [(MAIN, -1)]}
            whole_body(g)
    assert seen["card"] == seen["card,note,nonote"] and seen["card"][GIVER][2] == seen["card"][PART][2] == []
    assert [k for k in seen["card"] if seen["card"][k] != seen["card,note"][k]] == [GIVER, PART]
    assert all(seen["card"][k][:2] == seen["card,note"][k][:2] for k in seen["card"])
    print("note: the two played-scripts notes come with the word only: OK")


def test_card():
    with window("card") as g:
        # F: the jobs come first, the window a second after the game has them
        press_f(g)
        offers, = g.jobs.offers.values()
        assert g.tracker.stage == "coming" and g.panels.open is None and len(job_things(g)) == len(offers) == 3
        assert W.with_parts(g.instances, 3) is g.instances, "nothing names them yet"
        assert all(o.job.tier == 1 for o in g.tracker.offers) and len(producer.ANNOUNCED) == 6, "three titles, three texts"
        assert all(W.CARD_FIRST <= n < W.CARD_FIRST + W.CARD_NUMBERS for n in producer.ANNOUNCED)
        assert all(len(t) <= W.CARD_LETTERS for t in producer.ANNOUNCED.values())
        assert sum(t.startswith("Pays ") for t in producer.ANNOUNCED.values()) == 3, "what it pays stands in the card"
        step(g.world, 0.5)
        assert g.tracker.stage == "coming", "not before a moment after the game was sent them"
        step(g.world, 1.5)
        assert g.tracker.stage == "open" and g.panels.open == W.NAME
        rows, things = ROWS[0], [o.number for o in g.tracker.offers]
        at = body(g)
        assert [(n, at[n][0], at[n][1].get("parent")) for n in sorted(at) if n >= W.INSTANCE] == [
            (GIVER, W.GIVER, None), (PART, W.PART, GIVER), (MAIN, W.MAIN, PART), (TIERS[0], W.TIER, MAIN),
            *((n, W.ROW, TIERS[0]) for n in rows)], "one group and its three rows, nothing that is empty"
        part, m = now(g, PART), now(g, MAIN)
        assert part["branch_value"] == W.P_LINK | W.P_OPEN | 0b1111 << 17, "both calls, with the link their panel hangs on"
        assert part["var_values"][W.P_JOBS_WIDGET].__dict__ == {"entity": 3, "instance": MAIN, "node": 3}
        assert m["branch_value"] == 0b11 << 4 | W.M_HAS | W.M_HAS_TOO | W.M_CHOSEN
        assert [e.entity_id for e in m["var_values"][W.M_JOBS].items] == things
        assert m["var_values"][W.M_SELECTED].entity_id == things[0] and m["var_values"][W.M_PLAYER].entity_id == 3
        assert m["var_values"][W.M_GIVER].entity_id == 3 and g.tracker.giver == g.vendor
        assert m["custom_data"][W.M_EACH_TIER].to_bytes() == W.asset_copies([(TIERS[0], W.TIERS[1])]).to_bytes()
        t = now(g, TIERS[0])
        assert t["branch_value"] == W.T_LINK and t["var_values"][W.T_TIER].netid == W.TIERS[1]
        assert t["custom_data"][W.T_EACH_JOB].to_bytes() == W.entity_copies(list(zip(rows, things))).to_bytes()
        assert [now(g, n)["var_values"][W.R_JOB].entity_id for n in rows] == things
        assert all(now(g, n)["branch_value"] == W.R_LINK for n in rows)
        assert [e.entity_id for e in part["var_values"][W.P_JOBS].items] == things
        back, size = whole_body(g)
        empty = producer.encode_ds_data(g.instances, producer.DS_SYNC_SIMULATED).num_bits
        assert size - empty < W.WINDOW_BITS + 3 * W.ROW_BITS
        print(f"   (the open window with three jobs: {size - empty} bits of script data)")
        # the job's thing says its title and its text
        spawn = W.job_spawn(offers[0], 12500, (0, 0, 0), frozenset(), description=12501)
        task = spawn.ds["instances"][1]["state"]
        assert sorted(task["var_values"]) == [W.TASK_DESCRIPTION, W.TASK_TITLE]
        assert script_state.fitting_values(task, W.TASK) == task["var_values"]
        # a click on the second row chooses it; a click on Accept only tells how to take it
        version = g.panels.version
        assert W.feed(click_shot(rows[1], W.R_ROW, W.CLICKED)) and g.panels.version == version + 1
        assert now(g, MAIN)["var_values"][W.M_SELECTED].entity_id == things[1]
        assert not W.feed(click_shot(rows[1], W.R_ROW, W.CLICKED, entity=77)), "of another entity: not ours"
        assert not W.feed(click_shot(ROWS[1][0], W.R_ROW, W.CLICKED)), "a row that is not there"
        assert not W.feed(click_shot(MAIN, W.M_PANEL, W.ACCEPT)) and g.jobs.current is None
        assert "/job take 2" in g.said[-1]
        # closing: the rows are gone at once, the things go a second later, their texts are told no longer
        assert g.jobs.command("close") == "The job window is closed."
        assert W.with_parts(g.instances, 3) is g.instances and len(job_things(g)) == 3
        step(g.world, 1.5)
        assert not job_things(g) and producer.ANNOUNCED == {} and g.tracker.offers == [] and g.tracker.leaving == []
        # again, and one job is taken away while it is open: its row goes
        press_f(g)
        step(g.world, 2)
        assert g.panels.open == W.NAME
        g.world.remove_thing(g.tracker.offers[1].number)
        step(g.world, 0.5)
        assert len(g.tracker.listed()) == 2 and now(g, rows[1]) is not None and now(g, rows[2]) is None
        whole_body(g)
    with window("card,bits") as g:
        press_f(g)
        step(g.world, 2)
        assert now(g, MAIN)["branch_value"] == (W.M_IN | W.M_HAS | W.M_HAS_TOO | W.M_CHOSEN | W.M_OUT | W.M_WIDGET_BIT
                                                 | W.M_MAP | W.M_EACH)
        assert now(g, TIERS[0])["branch_value"] == W.T_LINK | W.T_WIDGET_BIT | W.T_EACH
        assert now(g, ROWS[0][0])["branch_value"] == W.R_LINK | W.R_WIDGET_BIT
        whole_body(g)
    print("card: the offered jobs as things, the list, the chosen job, a click on a row: OK")


def test_little_room():
    """What does not fit is left out and comes later; no other window ever stands in for this one (bug 42)."""
    def nothing(g):
        assert g.tracker.stage == "closed" and g.panels.open is None and g.tracker.offers == [] and g.tracker.missing == []
        assert not job_things(g) and producer.ANNOUNCED == {} and W.with_parts(g.instances, 3) is g.instances
    with window("card") as g:                    # four groups of three: the last number is 21078
        g.jobs.tier = 4
        press_f(g)
        step(g.world, 3)
        n = len(g.tracker.offers)
        at = [k for k in body(g) if k >= W.INSTANCE]
        assert g.panels.open == W.NAME and len(at) == 3 + n + len({o.job.tier for o in g.tracker.offers}) and max(at) <= 21078
        assert g.tracker.offers[0].job.tier == max(o.job.tier for o in g.tracker.offers), "the highest tier first"
        size = whole_body(g)[1] - producer.encode_ds_data(g.instances, producer.DS_SYNC_SIMULATED).num_bits
        assert size < W.WINDOW_BITS + n * W.ROW_BITS
        print(f"   (the open window with {n} jobs of 4 tiers: {size} bits of script data)")
    def frame_alone(g):
        assert g.panels.open == W.NAME and [n for n in body(g) if n >= W.INSTANCE] == [GIVER, PART], "the frame JOBS, as `window` sends it"
        whole_body(g)
    with window("card") as g:                            # numbers left for one job and a half
        W._cards.update({f"text {n}": W.CARD_FIRST + n for n in range(W.CARD_NUMBERS + W.MORE_NUMBERS - 3)})
        press_f(g)
        step(g.world, 2)
        assert g.panels.open == W.NAME and len(g.tracker.listed()) == 1 and not g.tracker.missing
        assert max(producer.ANNOUNCED) < W.MORE_FIRST + W.MORE_NUMBERS
        whole_body(g)
    with window("card") as g:                            # room for one job; the others come when there is more
        full, g.world.room_bits = g.world.room_bits, g.world.used_bits() + 5200
        press_f(g)
        step(g.world, 3)
        assert g.panels.open == W.NAME and len(g.tracker.listed()) == 1 and len(g.tracker.missing) == 2, len(g.tracker.offers)
        first, _ = whole_body(g), g.tracker.close_window()
        press_f(g)                                       # again at once: it opens by itself when the one before is tidied up
        assert g.tracker.stage == "closed" and g.panels.open is None
        step(g.world, 4)
        assert g.panels.open == W.NAME and len(g.tracker.listed()) == 1
        g.world.room_bits = full
        step(g.world, 5)
        assert len(g.tracker.listed()) == 3 == len(job_things(g)) and not g.tracker.missing and len(ROWS[0]) == 3
        whole_body(g)
    with window("card") as g:                            # for the frame only
        g.world.room_bits = g.world.used_bits() + W.WINDOW_BITS + 100
        press_f(g)
        step(g.world, W.SHORT + 0.5)
        frame_alone(g)
        assert W.CROWDED in g.said[-1]
    with window("card") as g:                            # for nothing at all: it waits, then says so
        g.world.room_bits = g.world.used_bits() + 1000
        press_f(g)
        step(g.world, W.SHORT - 1)
        assert g.tracker.stage == "coming" and g.panels.open is None
        step(g.world, 2)
        nothing(g)
        assert W.CROWDED in g.said[-1]
    with window("card") as g:                            # no job today, and a day of rest
        g.jobs._list_for = lambda *a: []
        press_f(g)
        frame_alone(g)
        assert W.EMPTY in g.said[-1]
        g.tracker.close_window()
        step(g.world, 2)
        g.jobs.offers.clear()
        del g.jobs._list_for
        g.jobs.resting = lambda: True
        press_f(g)
        frame_alone(g)
        assert W.NO_MORE in g.said[-1] and not g.jobs.offers, "READ: no new list is made then"
    with window("card") as g:                            # room for it when it was reckoned, and a thing that cannot be made
        real, made = g.world.add_thing, []

        def add_thing(spawn, **more):
            made.append(1)
            if len(made) == 3:
                raise ValueError("there is no room for another thing")
            return real(spawn, **more)
        g.world.add_thing = add_thing
        press_f(g)
        step(g.world, 2)
        assert len(made) == 3 and g.panels.open == W.NAME and len(g.tracker.listed()) == 2, "the window without that one"
    with window("card") as g:                            # the game is never sent one of them
        press_f(g)
        g.world.remove_thing(g.tracker.offers[1].number)
        step(g.world, W.SLOW - 1)
        assert g.tracker.stage == "coming" and g.panels.open is None
        step(g.world, 2)
        assert g.panels.open == W.NAME and len(g.tracker.listed()) == 2
    with window("card") as g:                            # he walks away, or opens something else, before it is there
        press_f(g)
        g.panels._show("inventory")
        step(g.world, 1)
        assert g.tracker.stage == "closed" and g.panels.open == "inventory" and not job_things(g)
        g.panels._show(None)
        press_f(g)
        W._now.close()
        assert not job_things(g) and producer.ANNOUNCED == {}, "a leave with the window on its way"
    print("little room: fewer jobs, the frame alone, a red line; no number, no thing, not sent, another window, a leave: OK")


def test_accept():
    with window("accept,track") as g:
        rows = ROWS[0]
        assert W.body_scripts(BODY) == BODY + ",1405" and W.body_scripts("12:c,34:50") == "12:c,34:50", "the HUD's list, and nothing of the window"
        press_f(g)
        step(g.world, 2)
        assert W.MAIN in {net for net, _ in body(g).values()}, "the body went out with the window"
        assert g.panels.open == W.NAME
        assert W.feed(click_shot(rows[2], W.R_ROW, W.CLICKED))
        job = g.tracker.offers[2].job
        assert W.feed(click_shot(MAIN, W.M_PANEL, W.ACCEPT))
        assert g.jobs.current is job and g.panels.open is None and g.said[-1].startswith("Job taken:")
        assert g.told[-1]["state"] == "taken"
        step(g.world, 3)
        assert g.tracker.stage == "closed" and len(job_things(g)) == 1, "the offers went, the taken job is the HUD's thing"
        tracker = W.live_state(W.TRACKER, shape(W.TRACKER))
        assert tracker["var_values"][W.TRACKED_JOB] == EntityRef(g.tracker.named.number)
        # with a job running the button asks first: a second click means it, a double click does not
        press_f(g)
        step(g.world, 2)
        assert W.MAIN in {net for net, _ in body(g).values()}, "the body went out with the window"
        assert W.feed(click_shot(rows[0], W.R_ROW, W.CLICKED))
        other = g.tracker.offers[0].job
        for wait in (0.1, W.SURE + 1, 1.0):
            assert W.feed(click_shot(MAIN, W.M_PANEL, W.ACCEPT)) and g.jobs.current is job is not other and g.panels.open == W.NAME
            assert W.GIVE_UP in g.said[-1]
            step(g.world, wait)
        assert W.feed(click_shot(MAIN, W.M_PANEL, W.ACCEPT)) and g.jobs.current is other
        assert [t["state"] for t in g.told[-2:]] == ["abandoned", "taken"]
        # at once again: when the jobs of the window before are gone it opens by itself
        press_f(g)
        assert g.tracker.stage == "closed"
        step(g.world, 4)
        # the job you have: refused in the chat, the window stays
        assert W.MAIN in {net for net, _ in body(g).values()}, "the body went out with the window"
        assert not W.feed(click_shot(MAIN, W.M_PANEL, W.ACCEPT)) and g.panels.open == W.NAME
        assert "job you have" in g.said[-1]
        # sunrise while it is open: the job hangs there no more
        assert W.feed(click_shot(rows[1], W.R_ROW, W.CLICKED))
        g.jobs.offers.clear()
        assert not W.feed(click_shot(MAIN, W.M_PANEL, W.ACCEPT)) and g.jobs.current is other and "not offered any more" in g.said[-1]
    print("accept: the button takes the chosen job and closes the window; the HUD names it: OK")


def test_objective():
    with window("track,objective") as g:
        job = take(g, "Outlander")
        step(g.world, 2.5)
        thing, = job_things(g)
        text = W.objective_of(job)
        assert text.endswith(" Eliminated") and set(producer.ANNOUNCED.values()) == {W.plain(job.title), text}
        ds = W.job_spawn(job, 12500, (0, 0, 0), frozenset(), objective=12501).ds
        task = ds["instances"][1]["state"]
        status = task["var_values"][W.TASK_STATUS]
        assert (status.type_id, status.members, list(status.values)) == (W.STATUS, 7, [W.S_OBJECTIVES])
        row, = status.values[W.S_OBJECTIVES].items
        assert (row.type_id, row.members) == (W.OBJECTIVE, 8) and row.values[W.O_TOTAL] == float(job.count)
        assert row.values[W.O_TEXT].number == 12501 and row.values[W.O_HAVE] == 0.0
        assert script_state.fitting_values(task, W.TASK) == task["var_values"]
        assert spawns.encode_ds_data(ds["instances"], ds["mode"], 0, ds["guid_index"], ds["guid_count"]).num_bits > 200
        g.kill(job)
        step(g.world, 3)
        new, = job_things(g)
        assert new.number != thing.number and g.tracker.named.number == new.number, "a new count is a new thing"
        assert g.tracker.named.key[-1] == 1
    with window("track") as g:
        job = take(g)
        step(g.world, 2.5)
        assert len(g.tracker.named.key) == 2 and len(producer.ANNOUNCED) == 1, "without the word nothing is added"
    print("objective: the job's own counter record: OK")


class _Regions:
    """The map's regions, as map_places.Regions answers: one number for a place."""
    tiers, regions = {}, None

    def __init__(self):
        self.regions = self

    def at(self, x, y):
        return 1 + int(abs(x) + abs(y)) % 90


class _Life:
    def __init__(self):
        self.managers = [_Regions()]

    def __getattr__(self, name):                         # the world's other calls find nobody
        return lambda *a, **k: None


def test_the_real_look():
    """`real`: the pictures, the colour, the place, the counter row, the tiles and the map, each also alone."""
    from ds.world import inventory, spawns as S
    assert W.chosen("real") >= set(W.REAL) and W.window_level(W.chosen("real")) == "accept"
    for word, script, members in (("4333", W.OBJECTIVE_ROW, 1),):
        assert shape(script)["var_members"] == members and shape(script)["branch_bits"] == W.OBJECTIVE_ROW_BITS, word
    area = shape(W.AREA, producer.DS_SYNC_REMOTE)
    assert (area["var_members"], area["branch_bits"], area["var_kinds"][W.AREA_REGION]) == (W.AREA_MEMBERS, W.AREA_BIT_COUNT, (4, "14d447968"))
    with open(os.path.join(HERE, "..", "data", "decode_names.json"), encoding="utf-8") as f:
        import json
        names = json.load(f)["assets"]
    assert {name: number for name, number in W.ICONS.items()} == {names[str(n)]: n for n in W.ICONS.values()}
    assert (names[str(W.ITASK)], names[str(W.ZONE_LAYER)]) == ("ITF_ITask", "STUI_EMapLayer_ZoneAnnotations")
    with open(os.path.join(HERE, "..", "data", "recipe_interfaces.json"), encoding="utf-8") as f:
        rows = json.load(f)["interfaces"]
    for _, guid in W.RECIPES.values():
        assert int(rows[guid][W.ITASK_PLACE], 16) == sim.ADIC_RECORDS[W.ITASK], "ITF_ITask is the last of the recipe's interfaces"
    types = os.path.join(HERE, "..", "..", "emulator_out", "ghidra", "out", "step6", "i1items", "global_types.json")
    if os.path.isfile(types):
        with open(types, encoding="utf-8") as f:
            record = [m[0] for m in json.load(f)[str(W.ITASK_RECORD[0])]["members"]]
        assert len(record) == W.ITASK_RECORD[1] and (record[W.I_NIGHT], record[W.I_POSITION]) == ("RequireNighttime", "position")
    with window("real") as g:
        g.world.life = _Life()
        g.panels.windows = ["inventory", "map"]
        before = os.environ.get("ALTA_MAP")
        os.environ["ALTA_MAP"] = "1"
        room = g.world.room_bits
        try:
            press_f(g)
            assert g.tracker.stage == "coming" and g.tracker.items and not job_things(g), "first the pay's things"
            things = dict(g.tracker.items)
            assert all(n in g.world.producer.entities and n in W.ITEM_NUMBERS for n in things.values())
            step(g.world, 3)
            assert g.panels.shown == ["map", W.NAME] and g.panels.open == W.NAME and g.tracker.is_open()
            offers = g.tracker.offers
            for o in offers:
                ds = g.world.producer.entities[o.number].ds_instances
                state = {i["script"]: i for i in ds}
                values = state[W.TASK]["state"]["var_values"]
                assert values[W.TASK_ICON].netid == W.icon_of(o.job) and values[W.TASK_TIER].netid == W.TIERS[o.job.tier]
                assert script_state.fitting_values(state[W.TASK]["state"], W.TASK) == values
                (place, itf, record, own), = state[W.TASK]["own_interfaces"]
                assert (place, itf, record) == (3, 1398, (3410, 12)) and own[W.I_POSITION].place[:2] == tuple(o.job.middle[:2])
                assert (W.I_NIGHT in own) == o.job.night
                party, mine, left = W.tiles_of(o.job)
                stacks = values[W.TASK_REWARDS_PARTY].items
                assert len(stacks) == len(party) and {s.values[0].entity_id for s in stacks} <= set(things.values())
                assert len(values[W.TASK_REWARDS_PERSONAL].items) == len(mine)
                assert not left and "ays" not in W.card_text(o.job, g.tracker.words).split()[0]
                assert state[W.AREA]["state"]["var_values"][W.AREA_REGION] == _Regions().at(*o.job.middle[:2])
                assert bool(state[W.SEEN_BY]["state"]["var_values"]) == (o.job.id == g.tracker.selected), "one region is marked"
            assert len({o.job.middle for o in offers}) > 1, "each job has a place of its own"
            m = now(g, MAIN)
            assert sorted(m["custom_data"]) == [W.M_EACH_TIER, W.M_EACH_OBJECTIVE]
            row = now(g, W.INSTANCE + W.OBJECTIVE_AT)
            assert row["parent"] == MAIN and row["var_values"][0].type_id == W.OBJECTIVE and row["branch_value"] == W.O_ROW_LINK
            assert row["var_values"][0].values[W.O_TOTAL] == float(offers[0].job.count)
            empty = producer.encode_ds_data(g.instances, producer.DS_SYNC_SIMULATED).num_bits
            size = whole_body(g)[1] - empty
            assert size < W.WINDOW_BITS + 3 * W.ROW_BITS + W.OBJECTIVE_BITS
            print(f"   (the open window, real: {size} bits of script data)")
            # another job: its own row, its own region
            assert W.feed(click_shot(ROWS[0][1], W.R_ROW, W.CLICKED))
            assert now(g, W.INSTANCE + W.OBJECTIVE_AT) is None and now(g, W.INSTANCE + W.OBJECTIVE_AT + 1) is not None
            seen = [bool(next(i for i in g.world.producer.entities[o.number].ds_instances if i["script"] == W.SEEN_BY)["state"]["var_values"])
                    for o in offers]
            assert seen == [False, True, False]
            step(g.world, 1)
            # the button; the map goes with the window, then the jobs, then the pay's things
            job = offers[1].job
            assert W.feed(click_shot(MAIN, W.M_PANEL, W.ACCEPT)) and g.jobs.current is job and g.panels.shown == []
            step(g.world, 4)
            assert not job_things(g) and not any(n in g.world.producer.entities and not g.world.producer.entities[n].leaving for n in things.values())
            assert g.world.room_bits == room and g.tracker.items == {}
            # closed by its own X while the map stands there
            g.jobs.current = None
            press_f(g)
            step(g.world, 3)
            assert g.panels.shown == ["map", W.NAME]
            g.panels.close(W.NAME)
            step(g.world, 1)
            assert g.panels.shown == [], "the map came with it and goes with it"
        finally:
            os.environ.pop("ALTA_MAP")
            if before is not None:
                os.environ["ALTA_MAP"] = before
    # our value in the creation data has the form producer.write_creation gives (the crafting window's, SEEN), behind the other three
    w, one, rest = producer.BitWriter(), producer.BitWriter(), producer.BitWriter()
    own = {W.I_NIGHT: True}
    S.write_interfaces(w, 4, ((3, W.ITASK, W.ITASK_RECORD, own),))
    producer.write_creation(one, [(W.ITASK, W.ITASK_RECORD, own)])
    S.write_interfaces(rest, 4)
    bits = lambda b: "".join(str(b.to_bytes()[i // 8] >> i % 8 & 1) for i in range(b.num_bits))
    each = (len(bits(rest)) - 1) // 4
    assert bits(w) == bits(rest)[:3 * each] + bits(one)[:-1], "three unchanged ones, then ours, then the end"
    # each alone, and what is missing leaves the rest
    for words in ("card,icons", "card,place", "card,tiles", "card,objective", "card,map"):
        with window(words) as g:
            press_f(g)
            step(g.world, 3)
            assert g.panels.open == W.NAME and g.panels.shown == [W.NAME], (words, "no map without ALTA_MAP")
            whole_body(g)
    print("real: pictures, colour, distance, counter, tiles, map: OK")


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("all job window tests passed")
