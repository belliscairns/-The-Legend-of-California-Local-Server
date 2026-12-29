"""The HUD's banner and food bar (ds/world/hud_status.py, ALTA_HUD_STATUS). Offline: nothing here was seen in the game.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_hud_status.py"""
import heapq
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, hud_status as H, producer, script_state, sim  # noqa: E402
from ds.world.chaser import Chaser  # noqa: E402
from ds.world.inventory import ListOf, StructOf  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
READER = os.path.join(ROOT, "emulator_out", "swarm4", "game-side", "reader", "out")
TYPES = os.path.join(ROOT, "emulator_out", "ghidra", "out", "step6", "i1items")
NAMES = (H.SWITCH, H.TEST, H.SECONDS)
BODY = "12:c,225:0800000000000000,279:1000000000000000,34:50,9:0,365:0"
PLAYER = 3


class World:
    """As much of sim.Simulation as the module uses: a clock, plans, and the things of this join."""

    def __init__(self):
        self.clock, self.things, self._plans, self._n = 0.0, {}, [], 0

    def at(self, when, do):
        self._n += 1
        heapq.heappush(self._plans, (when, self._n, do))

    def step(self, dt):
        self.clock += dt
        while self._plans and self._plans[0][0] <= self.clock:
            heapq.heappop(self._plans)[2]()


class Panels:
    version = 0


class Server:
    def __init__(self):
        self.world, self.panels, self.gameplay = World(), Panels(), None


class switches:
    def __init__(self, status="", **more):
        self.now = {H.SWITCH: status, **{f"ALTA_HUD_STATUS_{k.upper()}": v for k, v in more.items()}}

    def __enter__(self):
        self.before = {k: os.environ.get(k) for k in NAMES}
        self.announced, self.numbers, self.joined = dict(producer.ANNOUNCED), dict(H._numbers), H._now
        for k in NAMES:
            os.environ.pop(k, None)
        os.environ.update({k: v for k, v in self.now.items() if v})
        events.forget()

    def __exit__(self, *_):
        events.forget()
        H._now = self.joined
        H._numbers.clear(); H._numbers.update(self.numbers)
        producer.ANNOUNCED.clear(); producer.ANNOUNCED.update(self.announced)
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def shape(netid):
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return script_state.state_for(sim.ADIC_RECORDS[netid], producer.DS_SYNC_SIMULATED)


def numbers(extra):
    return {int(item.partition(":")[0]): 3 + n for n, item in enumerate(extra.split(","))}


def written(netid, state, number=9):
    w = producer.encode_ds_payload([(number, netid, state)], producer.DS_SYNC_SIMULATED)
    return w.num_bits, w.to_bytes()


def reader(name):
    path = os.path.join(READER, name)
    return open(path, encoding="utf-8").read() if os.path.exists(path) else None


def test_the_numbers_are_the_games():
    """Every number of hud_status.py against the recorded layouts and (where the folders are there) the game's own print."""
    assert H.banner_fits() == "" and H.bars_fit() == "", (H.banner_fits(), H.bars_fit())
    message, hunger = shape(H.MESSAGE), shape(H.HUNGER)
    assert (message["branch_bits"], message["var_members"], message["var_type"]) == (5, 3, 17)
    assert tuple(message["var_kinds"][H.ACTIVE]) == (16, H.LIST_KIND)
    assert (hunger["branch_bits"], hunger["var_members"]) == (56, 24)
    assert hunger["start_values"] == {10: 10.0, 13: 1.0, 14: 15.0, 15: 15.0, 16: 45.0, 20: 120.0}, "HungerMax 45 and HungerLowMax 15 go by themselves"
    names = script_state.variable_names(sim.ADIC_RECORDS[H.HUNGER], 2)
    assert (names[H.HUNGER_CURRENT], names[H.STATUS_BARS], names[H.HUNGER_STATE]) == ("HungerCurrent", "StatusBars", "HungerState")
    assert script_state.variable_names(sim.ADIC_RECORDS[H.MESSAGE], 2)[H.ACTIVE] == "ActiveMessage"
    text = reader("DR_HudMessage.txt")
    if text is not None:
        assert "RootScript   NetId 1434" in text and "sim   2  ActiveMessage: RecordArray" in text
        assert "[1] Condition State  if ActiveMessage  {bit 1}" in text
        assert re.search(r"\[2\] Wait State .*\{bit 2\}", text) and "<- 2.WhileWaiting" in text
        assert "Message: ActiveMessage[0].Message" in text and "ParentSlot: AWS_BigMessage" in text
        hungry = reader("DR_Hunger.txt")
        assert "[21] Condition State  if Self().IHUD.HUDData.WidgetHandle  {bit 11}" in hungry
        assert re.search(r"\[22\] Named Child Widget State  \{bit 12\}", hungry) and "WidgetHandle -> StatusBars" in hungry
        assert 'WidgetName: "StatusBarFood"' in hungry and "fixed HungerStarting: Number = 30" in hungry
        assert "Script: DR_HudMessage:RootScript" in reader("DR_PlayerBody_HUD.txt")
        assert "#### STU_TimedMessage" in reader("all_STU.txt") and '  0: Message: ""\n  1: Duration: 0' in reader("all_STU.txt")
    for name in ("global_types.json", "global_types_2.json"):
        path = os.path.join(TYPES, name)
        if os.path.exists(path):
            types = json.load(open(path, encoding="utf-8"))
            same = [n for n, t in types.items() if [m[0] for m in t["members"]] == ["Message", "Duration"]]
            assert same == [str(H.TIMED_MESSAGE)], same
            members = types[str(H.TIMED_MESSAGE)]["members"]
            assert members[0][2] == script_state.TEXT_KIND and members[1][2] == script_state.NUMBER_KIND
    assert set(H.FIXED) | {H.POOL_FIRST, H.POOL_LAST} <= set(range(12700, 12750))
    assert all(len(t) <= H.LETTERS and H.plain(t) == t for t in H.FIXED.values())


def test_off_changes_nothing():
    for status in ("", "0", "off", "wait1"):
        with switches(status):
            assert H.chosen() - set(H.HELPERS) == set()
            assert H.body_scripts(BODY) == BODY
            server = Server()
            assert H.joined(server) is None and H._now is None
            events.tell("challenge", name="x", set="company", tier=1, state="done", title="Base Camp")
            events.tell("tier", tier=2)
            for netid in (H.MESSAGE, H.HUNGER, 279):
                assert H.live_state(netid, shape(netid), PLAYER, numbers(BODY + ",1434,625")) is None
            assert server.panels.version == 0 and not any(12700 <= n < 12750 for n in producer.ANNOUNCED)
            assert events._listeners == []


def test_the_scripts_go_on_the_body_only_with_their_step():
    with switches("banner"):
        assert H.body_scripts(BODY) == BODY + ",1434"
        assert H.body_scripts(BODY + ",1434") == BODY + ",1434"
        assert H.body_scripts("12:c,225") == "12:c,225", "not without the HUD script"
        assert H.body_scripts("") == ""
    with switches("bars"):
        assert H.body_scripts(BODY) == BODY + ",625"
    with switches("bars0"):
        assert H.body_scripts(BODY) == BODY + ",625", "the script alone"
        server = Server()
        H.joined(server)
        assert H.live_state(H.HUNGER, shape(H.HUNGER), PLAYER, numbers(BODY + ",625")) is None and server.panels.version == 0
    with switches("1"):
        assert H.chosen() == {"banner", "tier"} and H.body_scripts(BODY) == BODY + ",1434"
    with switches("gained,bars"):
        assert H.body_scripts(BODY) == BODY + ",1434,625"
    with switches("nonsense"):
        assert H.body_scripts(BODY) == BODY


def test_a_banner_comes_and_goes():
    with switches("1", seconds="6"):
        server = Server()
        now = H.joined(server)
        extra = H.body_scripts(BODY)
        where = numbers(extra)
        idle = H.live_state(H.MESSAGE, shape(H.MESSAGE), PLAYER, where)
        assert idle["branch_value"] == 0 and not idle["var_values"]
        assert written(H.MESSAGE, idle) == written(H.MESSAGE, shape(H.MESSAGE)), "with no banner the script is as recorded"
        events.tell("challenge", name="CRI_x", set="company", tier=1, state="done", title="Base Camp")
        assert server.panels.version == 1 and now.active is not None
        number = now.active
        assert producer.ANNOUNCED[number] == "Base Camp - Challenge Completed" and H.POOL_FIRST <= number <= H.POOL_LAST
        on = H.live_state(H.MESSAGE, idle, PLAYER, where)
        assert on["branch_value"] == H.ACTIVE_BIT, "the condition on, the wait not over"
        (message,) = on["var_values"][H.ACTIVE].items
        assert (message.type_id, message.members, message.store) == (716, 2, 1)
        assert message.values[H.TM_MESSAGE].number == number and message.values[H.TM_DURATION] == 6.0
        assert script_state.fitting_values(on, H.MESSAGE) == on["var_values"]
        bits, data = written(H.MESSAGE, on)
        assert bits > written(H.MESSAGE, idle)[0]
        want = ListOf(StructOf(716, 2, {0: producer.Text(number), 1: 6.0}))
        assert written(H.MESSAGE, dict(idle, branch_value=2, var_values={2: want})) == (bits, data)
        # a tier comes meanwhile: it waits
        events.tell("tier", tier=2)
        assert now.queue == [12702] and now.active == number and server.panels.version == 1
        server.world.step(5.9)
        assert now.active == number
        server.world.step(0.2)
        assert now.active is None and server.panels.version == 2
        off = H.live_state(H.MESSAGE, on, PLAYER, where)
        assert off["branch_value"] == 0 and H.ACTIVE not in off["var_values"], "set back from the state sent last"
        assert written(H.MESSAGE, off) == written(H.MESSAGE, idle)
        assert number not in producer.ANNOUNCED, "over and no state names it: it is not sent with every message any more"
        assert producer.ANNOUNCED[12702] == "Company Tier 2", "the one that waits stays announced"
        server.world.step(H.GAP + 0.1)
        assert now.active == 12702 and producer.ANNOUNCED[12702] == "Company Tier 2" and server.panels.version == 3
        server.world.step(7.0)
        assert now.active is None and not now.queue
        # the same challenge again keeps its number
        events.tell("challenge", name="CRI_x", set="company", tier=1, state="done", title="Base Camp")
        assert now.active == number and producer.ANNOUNCED[number] == "Base Camp - Challenge Completed", "announced again"
        again = H.live_state(H.MESSAGE, off, PLAYER, where)
        assert again["var_values"][H.ACTIVE].items[0].values[H.TM_MESSAGE].number == number


def test_a_hint_does_not_wait_for_the_hint_before_it():
    with switches("1", seconds="6"):
        now = H.joined(Server())
        assert H.hint("A bite!") and producer.ANNOUNCED[now.active] == "A bite!"
        first = now.active
        assert H.hint("A bite!") and now.active == first and not now.queue
        assert H.hint("It got away") and producer.ANNOUNCED[now.active] == "It got away" and not now.queue
        events.tell("tier", tier=2)
        assert H.hint("Locked") and now.active == 12702, "a real banner is not cut short"
        assert H.hint("Nothing is left here") and len(now.queue) == 1, "of the hints only the last one waits"
    assert H.hint("nobody is there") in (False, True)


def test_each_step_listens_only_to_its_own():
    with switches("tier"):
        now = H.joined(Server())
        events.tell("challenge", name="x", set="company", tier=1, state="done", title="Base Camp")
        events.tell("reward", source="x", reward={"money": {"coins": 100.0}}, way="now")
        assert now.active is None
        events.tell("tier", tier=9)
        events.tell("tier", tier="?")
        assert now.active is None
        events.tell("tier", tier=3)
        assert now.active == 12703
    with switches("gained"):
        now = H.joined(Server())
        events.tell("reward", source="x", reward={"money": {"coins": 100.0}, "items": [["rare_weapon_parts", 2]]}, way="now")
        assert producer.ANNOUNCED[now.active] == "Reward: 100 coins, 2 rare weapon parts"
        # a thing of the game's own list has its name there, not its key (SEEN 26 December: "5 meat rabbit")
        assert H.reward_text({"money": {"cash": 20.0}, "items": [["meat_rabbit", 5]]}) == "Reward: 20 cash, 5 Rabbit Meat"
        now.over()
        events.tell("reward", source="x", reward={}, way="mail")
        assert now.queue == [12705] or now.active == 12705
    with switches("banner,wait1"):
        server = Server()
        now = H.joined(server)
        now.say("hello")
        on = H.live_state(H.MESSAGE, shape(H.MESSAGE), PLAYER, numbers(BODY + ",1434"))
        assert on["branch_value"] == H.ACTIVE_BIT | H.WAIT_BIT


def test_the_numbers_run_out_safely():
    with switches("banner"):
        now = H.joined(Server())
        pool = [*range(H.POOL_FIRST, H.POOL_LAST + 1), *range(H.MORE_FIRST, H.MORE_LAST + 1)]
        for n in range(len(pool) + 10):
            assert now.say(f"text {n}", instead=12700)
            now.over()
            now.active = None
            now.queue.clear()
        used = {n for n in producer.ANNOUNCED if 12700 <= n < 12750 or n in pool}
        assert used == {*pool, 12700}, "then the plain text, never a second meaning"
        assert all(producer.ANNOUNCED[n] == f"text {k}" for k, n in enumerate(pool))
        assert now.say("one more") is False
        assert len(H.plain("x" * 100)) == H.LETTERS and H.plain("caf\u00e9") == "caf"
        # a number that means something else is never used
        producer.ANNOUNCED[12701] = "something else"
        assert now.say(H.FIXED[12701]) is False


def test_a_new_join_starts_again():
    with switches("1", test="8"):
        server = Server()
        first = H.joined(server)
        assert first.active is None
        server.world.step(8.1)
        assert first.active == 12706, "the test banner"
        second = H.joined(server)
        assert second is not first and len(events._listeners) == 1
        server.world.things = {}                         # sim.new_game: the join is over
        assert second.say("late") is False
        assert H.live_state(H.MESSAGE, shape(H.MESSAGE), PLAYER, numbers(BODY + ",1434"))["branch_value"] == 0


def test_the_food_bar():
    with switches("bars"):
        server = Server()
        now = H.joined(server)
        assert server.panels.version == 1, "the body's scripts were made before the join was known: they go again"
        extra = H.body_scripts(BODY)
        where = numbers(extra)
        state = H.live_state(H.HUNGER, shape(H.HUNGER), PLAYER, where)
        assert state["branch_value"] == 1 << 11, "only the condition 'the HUD is there'"
        values = state["var_values"]
        assert values[H.HUNGER_STATE] == 1.0 and values[H.HUNGER_CURRENT] == Chaser.still(1, 30.0)
        handle = values[H.STATUS_BARS]
        assert (handle.entity, handle.instance, handle.node) == (PLAYER, where[H.HUNGER], 22)
        assert script_state.fitting_values(state, H.HUNGER).keys() >= {3, 7, 18, 15, 16}, "and the start values with them"
        assert written(H.HUNGER, state)[0] > written(H.HUNGER, shape(H.HUNGER))[0]
        assert H.live_state(H.MESSAGE, shape(H.MESSAGE), PLAYER, where) is None, "no banner with bars alone"

        class Meter:
            current = 12.4

        class Survival:
            hunger = Meter()

        class Gameplay:
            survival = Survival()
        server.gameplay = Gameplay()
        before = server.panels.version
        server.world.step(5.1)
        assert server.panels.version == before + 1, "the hunger moved: the body's scripts go again"
        state = H.live_state(H.HUNGER, state, PLAYER, where)
        assert state["var_values"][H.HUNGER_STATE] == 2.0 and state["var_values"][H.HUNGER_CURRENT].start == 12.0
        server.world.step(5.1)
        assert server.panels.version == before + 1, "and not again while it stands"
        Meter.current = 0.0
        assert now.hunger() == (0, 3)
        Meter.current = 44.9
        assert now.hunger() == (45, 1)


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
    print("all passed")
