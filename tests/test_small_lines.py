"""The owner's notes 32, 33, 47 (the huge text in the middle of the screen) and 56 (red lines again and again): run 20261226-232043.
Every message is the game's own small line under the compass, once. Offline. Run: PYTHONPATH=. python tests/test_small_lines.py [part of a name]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import banner_rules as R, hud_status, learning, producer, red_message as M, red_texts as T, sim, treasure, world_events  # noqa: E402
from tests.test_red_message import HUD_ON, Read, banner, fresh, rows  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

OWN = {"ALTA_RED_LINE": "own", "ALTA_RED_MESSAGES": "1", "ALTA_CALM_LINES": "1", "ALTA_BANNER_RULES": "1", **HUD_ON}
SMALL = {**OWN, "ALTA_SMALL_LINES": "1"}
STYLES = "/Game/Alta/UI/HUD/SystemMessage/STUI_ESystemMsgType_"


CRITICAL = (M.ERROR, R.POSITIVE, R.PARTY)                # EmphasizeDuplicates: they go in the other place


class Screen:
    """What the game mostly does with the lines, as measured in that run (sent.*.jsonl beside client_clicks.jsonl): a line is drawn when the
    server names a copy that has no widget. A widget goes after its time (8 seconds), or, WHILE THE SERVER NAMES IT, 0.3 s after another one
    came in the same place, and the game says OnRemove. One that the server names no more stays for its time all the same, and nothing
    pushes it: so it was for five lines of that run, and NOT for five others (red_message.py, WHAT IS DRAWN MOSTLY STAYS: three never said
    OnRemove, one said it 2.4 s after the server stopped naming it, one after 10 s). This stand-in plays the usual case only. So the times in
    the tests here are those of the usual case, and a run of the game in which an OnRemove comes early or not at all is no failure.
    `deaf`: the game's OnRemove does not reach the server."""

    def __init__(self, g, deaf: bool = False) -> None:
        self.g, self.deaf, self.shows, self.drawn, self.shots, self.big = g, deaf, {}, [], 0, set()
        self.stood = []                                  # (text, how many seconds) of what is gone

    def texts(self) -> list:
        return [text for _since, _ends, _place, text in self.shows.values()]

    def play(self, seconds: float) -> None:
        for _ in range(round(seconds / 0.1)):
            self.g.play(seconds=0.1)
            now = self.g.clock.now
            if hud_status._now.active is not None and hud_status._now._message_state(hud_status._shape(1434))["branch_value"] & hud_status.ACTIVE_BIT:
                self.big.add(banner())                   # on the wire in the big message
            named = {row[0] for row in M._now.parts(3)[1:]}              # what is on the wire
            for x in M._now.lines:
                if x.instance in named and x.instance not in self.shows:
                    self.shows[x.instance] = (now, now + (x.stay or 8.0), x.type() in CRITICAL, x.text)
                    self.drawn.append(x.text)
            for instance, (since, ends, place, text) in list(self.shows.items()):
                pushed = instance in named and any(p == place and i > instance and now - s >= 0.3 - 1e-6
                                                   for i, (s, _e, p, _t) in self.shows.items())
                if now >= ends - 1e-6 or pushed:
                    del self.shows[instance]
                    self.stood.append((text, round(now - since, 1)))
                    self.gone(instance)

    def gone(self, instance: int) -> None:
        if self.deaf:
            return
        self.shots += 1
        self.g.server._on_one_shots([{                   # as in that run's client_clicks.jsonl
            "Id": self.shots, "Frame": {"Value": self.g.server.input_seen}, "UserWidgetInputs": [
                {"NodeId": {"Data": {"EntityId": 3, "InstanceId": instance, "NodeIndex": 2}}, "PulseName": "OnRemove", "Parameters": []}],
            "ClientOnlyExitInputs": []}])


def types(g) -> list:
    """The type of each line on the wire, in the list of copies."""
    parts, back = rows(g)
    copies = Read(back[-1 - len(M._now.lines)]["custom_data"][M.EACH_STATE]).copies()
    return [sim.ADIC_RECORDS.index(asset) for _i, _w, asset, _one in copies]


def test_56_a_line_comes_once():
    """Two lines at once pushed each other out up to 18 times, and one alone came twice."""
    fresh()
    with Started(**OWN) as g:
        see = Screen(g)
        assert M.refused("the backpack has no room") and M.say("Items have been dropped")
        see.play(20.0)
        assert see.drawn == ["Your backpack is full", "Items have been dropped"], see.drawn
        assert M.say("Out of ammo")
        see.play(20.0)
        assert see.drawn[2:] == ["Out of ammo"] and not see.big, see.drawn
        assert not M._now.lines and not M._now.removed(1941), "an old word of the game's is nothing"
        assert not g.faults.lines, g.faults.lines


def test_56_a_line_alone_comes_once_though_the_answer_is_late():
    """The server names it no more before its time is over: nothing is left that the game could draw again."""
    fresh()
    with Started(**OWN) as g:
        see = Screen(g, deaf=True)
        assert M.say("Out of ammo")
        see.play(7.5)
        assert see.texts() == ["Out of ammo"] and [x.named for x in M._now.lines] == [False], "it stands there still, and the server knows"
        assert M.say("Out of ammo")
        see.play(12.0)
        assert see.stood == [("Out of ammo", 8.0)] and see.drawn == ["Out of ammo"] and not M._now.lines, (see.drawn, see.stood)
        assert not [n for n, t in producer.ANNOUNCED.items() if t == "Out of ammo"]
        assert not g.faults.lines, g.faults.lines


def test_56_the_same_again_is_no_new_line():
    fresh()
    with Started(**OWN) as g:
        see = Screen(g)
        for _ in range(4):                               # 23:51: "You are already at full health." four times in as many seconds
            assert M.heard("You are already at full health.")
            see.play(1.2)
        assert see.drawn == ["You are already at full health"], see.drawn
        see.play(8.0)
        assert M.heard("You are already at full health.")
        see.play(1.0)
        assert see.drawn == ["You are already at full health"] * 2, "it is told again when the first is gone"
        # who takes it out of `told` wants a new one (ammo_wheel.py, tool_wheel.py): the same choice again
        M._now.told.clear()
        assert M.say("You are already at full health")
        see.play(0.5)
        assert len(see.drawn) == 3 and see.texts() == ["You are already at full health"], "and never two of the same words"
        assert not g.faults.lines, g.faults.lines


def test_56_one_fault_is_one_line():
    fresh()
    with Started(**OWN) as g:
        see = Screen(g)
        assert M.say("Rugged Skinning Knife is broken: repair it")       # 23:51:12.920 and, at :13.225, the general one
        see.play(0.3)
        assert M.heard("Your knife_skinning_t2 is broken. /repair knife_skinning_t2")
        see.play(12.0)
        assert see.drawn == ["Rugged Skinning Knife is broken: repair it"], see.drawn
        assert M.heard("Your knife_skinning_t2 is broken. /repair knife_skinning_t2")
        see.play(1.0)
        assert see.drawn[1:] == ["What you were using is broken"], "used again later"
        see.play(10.0)
        del see.drawn[:]
        assert M.say("Rugged Skinning Knife is broken: repair it")       # equipment.py raises it: refused() knows the rule too
        see.play(0.3)
        assert M.refused("the knife_skinning_t2 is broken")
        see.play(10.0)
        assert see.drawn == ["Rugged Skinning Knife is broken: repair it"], see.drawn
        del see.drawn[:]
        M.refused("You carry no folded tent: make one first; your tent is folded now.")      # 23:41:10.160
        see.play(1.7)
        M.refused("You carry no folded tent: make one first.")                               # and 23:41:11.825
        see.play(1.0)
        assert see.drawn == ["You carry no folded tent: make one first"], see.drawn
        assert not g.faults.lines, g.faults.lines


def test_56_what_refuses_nothing_is_not_red():
    fresh()
    with Started(**OWN) as g:
        see = Screen(g)
        assert treasure._say("Defeat 3 more Outlanders", treasure.text_number(3, 1), calm=True) and types(g) == [R.POSITIVE], "after a kill"
        assert treasure._say("Defeat 3 more Outlanders", treasure.text_number(3, 1))
        see.play(1.1)
        assert treasure._say("Defeat 3 more Outlanders", treasure.text_number(3, 1)) and types(g)[-1] == M.ERROR, "at the chest it refuses"
        see.play(1.0)
        assert types(g) == [M.ERROR] and see.texts() == ["Defeat 3 more Outlanders"], "the calm one gave way to it"
        assert M.say("There is more in it: use Loot All") and types(g) == [M.ERROR, R.POSITIVE]
        os.environ.pop("ALTA_CALM_LINES")
        assert M.say("Defeat 2 more Outlanders", calm=True) and types(g)[-1] == M.ERROR, "as before without the switch"
        assert not g.faults.lines, g.faults.lines


def test_33_and_47_no_room_is_never_the_big_message():
    fresh()
    with Started(**OWN) as g:                            # without ALTA_WORLD_SHARE a line has what the things leave
        see, world = Screen(g), g.server.world
        room, world.room_bits = world.room_bits, world.used_bits() + 984         # the 984 bits of 23:38:07
        assert M.refused("12 wood is lost: the backpack has no slot")
        see.play(2.0)
        assert not see.drawn and not see.big, (see.drawn, see.big)
        world.room_bits = room
        see.play(1.0)
        assert see.drawn == ["Your backpack could not take all of it"], "it waited for room"
        see.play(10.0)
        world.room_bits = world.used_bits() + 984
        assert M.say("Items have been dropped")
        see.play(10.0)
        world.room_bits = room
        see.play(5.0)
        assert len(see.drawn) == 1 and not see.big and not M._now.waiting, "too late is not at all"
        assert not g.faults.lines, g.faults.lines


def test_33_and_47_what_waits_for_room_comes_in_its_order():
    fresh()
    said = []
    real, M.log.info = M.log.info, lambda text, *more: said.append(text % more)
    try:
        with Started(**OWN) as g:
            see, world = Screen(g), g.server.world
            room, world.room_bits = world.room_bits, world.used_bits() + 984
            assert M.say("Your backpack is full") and M.say("Items have been dropped")   # both in one moment
            see.play(1.0)
            world.room_bits = room
            assert M.say("Out of ammo")                  # there is room again, but the older ones come first
            see.play(2.0)
            assert see.drawn == ["Items have been dropped", "Out of ammo"] and see.texts() == ["Out of ammo"], see.drawn
            assert said.count("[RED] newer ones wait for room too, it is not shown: Your backpack is full") == 1, said
            see.play(10.0)
            world.room_bits = world.used_bits() + 984
            assert M.say("Your backpack is full") and M.say("Items have been dropped")
            world.room_bits = room
            see.play(10.0)
            assert see.drawn[2:] == ["Your backpack is full", "Items have been dropped"] and not see.big, see.drawn
            assert not g.faults.lines, g.faults.lines
    finally:
        M.log.info = real


def test_47_three_in_one_moment_the_log_tells_which_is_not_shown():
    """23:41:10.160 to .162: the backpack is full, things are dropped, and the tent's refusal. Two lines are named at once, so the first
    of three is dropped before the game hears of it. The log said "[RED] Your backpack is full" and nothing of the loss."""
    fresh()
    said = []
    real, M.log.info = M.log.info, lambda text, *more: said.append(text % more)
    lost = "[RED] a newer line took its place before it was sent, it is not shown: "
    try:
        with Started(ALTA_WORLD_SHARE="1", **OWN) as g:  # as the owner plays: there is room
            see = Screen(g)
            assert M.refused("the backpack has no room") and M.say("Items have been dropped")
            assert M.refused("You carry no folded tent: make one first; your tent is folded now.")
            see.play(1.0)
            assert see.drawn == ["Items have been dropped", "You carry no folded tent: make one first"], see.drawn
            assert [x for x in said if x.startswith(lost)] == [lost + "Your backpack is full"], said
            assert said.index("[RED] Your backpack is full") < said.index(lost + "Your backpack is full")
            # one after the other, each of them sent: the game takes the older one away itself, and nothing is lost
            see.play(12.0)
            del said[:], see.drawn[:]
            for text in ("Your backpack is full", "Items have been dropped", "Out of ammo"):
                assert M.say(text)
                see.play(0.5)
            assert see.drawn == ["Your backpack is full", "Items have been dropped", "Out of ammo"] and not [x for x in said if x.startswith(lost)], said
            assert not g.faults.lines, g.faults.lines
    finally:
        M.log.info = real
    # a hint of hud_status.py that is dropped the same way: its "[HUD] line on" is corrected too
    fresh()
    real, M.log.info = M.log.info, lambda text, *more: said.append(text % more)
    del said[:]
    try:
        with Started(ALTA_WORLD_SHARE="1", **SMALL) as g:
            see = Screen(g)
            assert hud_status.hint("Log dropped") and M.say("Items have been dropped") and M.say("Out of ammo")
            see.play(1.0)
            assert see.drawn == ["Items have been dropped", "Out of ammo"] and lost + "Log dropped" in said, (see.drawn, said)
            assert hud_status._now.active is None and not g.faults.lines, g.faults.lines
    finally:
        M.log.info = real


def test_47_the_things_around_take_nothing_from_a_line():
    fresh()
    with Started(ALTA_WORLD_SHARE="1", **OWN) as g:      # as the owner plays
        see, world = Screen(g), g.server.world
        assert world.producer.share
        world.room_bits = world.used_bits() + 984        # the 984 bits of 23:38:07
        assert world.room_bits > 6000, world.room_bits
        assert M.refused("the backpack has no room") and M.say("Items have been dropped")
        see.play(1.0)
        assert see.drawn == ["Your backpack is full", "Items have been dropped"] and not see.big, (see.drawn, see.big)
        last = [b for b in g.game.bunches() if b["channel"] == 3][-1]
        assert last["bits"] <= g.server.WORLD_MESSAGE_BITS_MAX
        assert not g.faults.lines, g.faults.lines


def test_32_the_types_are_the_games():
    wanted = {M.ERROR: "Error_PlayerInput", R.POSITIVE: "PositiveNotification", R.UNLOCK: "CustomizationUnlock", R.PARTY: "Notify_PartyInformation",
              R.WORLD: "WorldEvents", R.CHALLENGE: "JournalGoalChallengeComplete"}
    for number, name in wanted.items():
        assert sim.ADIC_RECORDS[number] == producer.ds_asset_id(f"{STYLES}{name}.STUI_ESystemMsgType_{name}"), name
    for text, kind in {"Learned: Iron Arrows": R.UNLOCK, learning.LEARNED: R.UNLOCK, "New job accepted! Wolves": R.PARTY, "Job done: Wolves": R.PARTY,
                       "Job given up: Wolves": R.PARTY, "Get a 30m Kill - Challenge Completed": R.CHALLENGE, "Challenge Completed": R.CHALLENGE,
                       "Log split into wood": R.POSITIVE, "F put up | R turn | E Q height | right click: stop": R.POSITIVE,
                       "It cannot stand there: U tells why": M.ERROR, "Injured: the next fall kills you at once": M.ERROR,
                       "It got away": M.ERROR, "Your backpack could not take all of it": M.ERROR, "Reward: 100 coins, 2 cloth": R.POSITIVE,
                       "Sled full  |  3/3": M.ERROR, "Company Tier 2": R.POSITIVE}.items():
        assert R.kind_of(text, 12710) == kind, (text, R.kind_of(text))
    assert R.kind_of("The Sangre Elite hold a stronghold: open your map", world_events.WORDS_FIRST) == R.WORLD


def test_78_learned_with_a_window_open_is_told_above_the_windows():
    """Note 78 of 28 December 2026: the place of a CustomizationUnlock line lies behind the open windows (READ: W_HUD's layout). While one is open
    the line has the type whose place is above them; with none open it is the game's own type, and refusals are as they were."""
    fresh()
    with Started(**SMALL) as g:
        see, now = Screen(g), hud_status._now
        g.server.panels.open = "inventory"
        assert now.say("Learned: Iron Arrows") and types(g) == [R.POSITIVE] and R.critical(R.POSITIVE)
        see.play(20.0)
        assert R.kind_of("Out of ammo") == M.ERROR and R.kind_of("Get a 30m Kill - Challenge Completed") == R.CHALLENGE
        g.server.panels.open = None
        assert now.say("Learned: Rifle") and types(g) == [R.UNLOCK]
        see.play(20.0)
        assert see.drawn == ["Learned: Iron Arrows", "Learned: Rifle"] and not see.big, see.drawn
        assert not g.faults.lines, g.faults.lines


def test_32_the_hints_are_small_lines():
    fresh()
    with Started(**SMALL) as g:
        see, now = Screen(g), hud_status._now
        assert now.say("Learned: Iron Arrows") and now.say("Get a 30m Kill - Challenge Completed")
        assert types(g) == [R.UNLOCK] and producer.ANNOUNCED[now.active] == "Learned: Iron Arrows"
        see.play(30.0)
        assert see.drawn == ["Learned: Iron Arrows", "Get a 30m Kill - Challenge Completed"], "one after the other, each once"
        assert not see.big and now.active is None and not M._now.lines, see.big
        assert not [n for n, t in producer.ANNOUNCED.items() if t in see.drawn], "no text stays announced"
        # a hint takes the place of the hint before it: that one is named on, or the game would leave both there
        assert hud_status.hint("Bandaging...")
        see.play(1.0)
        assert hud_status.hint("Log dropped")
        see.play(1.5)
        assert see.drawn[2:] == ["Bandaging...", "Log dropped"] and see.texts() == ["Log dropped"], see.texts()
        # what is over cannot be taken away: it is there for its time, and the next one pushes it out
        now.over()
        see.play(1.0)
        assert now.active is None and see.texts() == ["Log dropped"] == [x.text for x in M._now.lines] and M._now.lines[0].named
        assert "Log dropped" in producer.ANNOUNCED.values(), "a line that is named has its text"
        # a red line that comes takes its place; the hint does not come back, and the next one can come
        assert hud_status.hint("Bandaging...")
        see.play(1.0)
        assert M.say("Out of ammo")
        see.play(1.0)
        assert now.active is None and now.line is None and [x.text for x in M._now.lines] == ["Out of ammo"]
        assert hud_status.hint("Log dropped")
        see.play(20.0)
        assert see.drawn[4:] == ["Bandaging...", "Out of ammo", "Log dropped"] and not see.big, see.drawn
        # the same hint again when its owner was done with the first: it is said again, and one of them stands there
        assert hud_status.hint("Log dropped")
        see.play(1.0)
        now.over()
        assert hud_status.hint("Log dropped")
        see.play(1.0)
        assert see.drawn[7:] == ["Log dropped"] * 2 and see.texts() == ["Log dropped"], (see.drawn, see.texts())
        see.play(20.0)
        assert not M._now.lines and "Log dropped" not in producer.ANNOUNCED.values()
        del see.drawn[7:]
        # two files with the same words: one line
        assert M.say("You need a skinning knife") and hud_status.hint("You need a skinning knife")
        see.play(20.0)
        assert see.drawn[7:] == ["You need a skinning knife"] and now.active is None and not now.queue
        assert not g.faults.lines, g.faults.lines


KEYS = "F put up | R turn | E Q height | right click: stop"


def test_32_the_build_keys_stay_for_their_time():
    """ALTA_BANNER_RULES=keys took them off at once, as the big message. A line of the game's stays: 8 s, or as long as one reads them."""
    for more, stands in ({}, 8.0), ({"ALTA_LINE_TIMES": "1", "ALTA_HINT_RULES": "short"}, 4.0), ({"ALTA_LINE_TIMES": "1"}, 6.0):
        fresh()
        with Started(**SMALL, **more) as g:
            see = Screen(g)
            assert hud_status.hint(KEYS)
            see.play(1.0)
            R.gone(KEYS)
            assert hud_status._now.active is None
            see.play(0.5)
            assert see.texts() == [KEYS]
            see.play(15.0)
            assert see.stood == [(KEYS, stands)] and see.drawn == [KEYS] and not M._now.lines, (more, see.stood)
            assert not g.faults.lines, g.faults.lines


class ReadTimes(Read):
    """The game's reader of the list again, with the StyleOverride: TimeToShow."""

    def copies(self):
        out, instance = [], 0
        while self.bit():
            instance += self.small()
            assert self.bit() == 1
            self.noes = None
            assert self.ask() and self.ask() and self.ask()
            self.struct(681)
            assert self.ask()
            words = self.text(), self.text(), self.ask()
            assert not self.ask() and self.ask() and self.ask() and self.tag() == "DSAs"
            asset, stay = self.raw(32) | self.raw(32) << 32, None
            if self.ask():
                self.struct(684)
                assert not any(self.ask() for _ in range(3)) and self.ask() and self.tag() == "Optn"
                stay = self.number()
            one = self.number()
            assert not any(self.ask() for _ in range(4)) and self.ask()
            out.append((instance, words, asset, stay, one))
        return out

    def struct(self, number):
        assert self.ask() and self.ask() and self.tag() == "DStc"
        kind = [self.bit() for _ in range(3)], self.bit(), self.bit(), self.bit(), self.raw(16)
        assert kind[-1] == number, kind


def test_32_the_time_on_the_wire():
    fresh()
    with Started(ALTA_LINE_TIMES="1", ALTA_HINT_RULES="short", **SMALL) as g:
        assert M.say("Out of ammo") and hud_status.hint(KEYS)
        parts, back = rows(g)
        told = ReadTimes(back[-3]["custom_data"][M.EACH_STATE]).copies()
        assert told == [(1941, ("", "Out of ammo", False), sim.ADIC_RECORDS[M.ERROR], None, 1.0),
                        (1942, ("", KEYS, False), sim.ADIC_RECORDS[R.POSITIVE], 4.0, 2.0)], told
        g.play(seconds=1.0)
        assert not g.faults.lines, g.faults.lines


def test_32_a_hint_waits_for_room_too():
    fresh()
    with Started(**SMALL) as g:
        see, now, world = Screen(g), hud_status._now, g.server.world
        room, world.room_bits = world.room_bits, world.used_bits() + 984
        assert hud_status.hint("Bandaging...")
        see.play(2.0)
        assert not see.drawn and not see.big and now.active is None
        world.room_bits = room
        see.play(1.0)
        assert see.drawn == ["Bandaging..."]
        now.over()
        world.room_bits = world.used_bits() + 984
        assert now.say("Learned: Iron Arrows")
        see.play(10.0)
        world.room_bits = room
        see.play(2.0)
        assert see.drawn == ["Bandaging..."] and not now.queue and not now.waits and not see.big, "too late is not at all"
        assert now.say("Learned: Iron Arrows")
        see.play(1.0)
        assert see.drawn[1:] == ["Learned: Iron Arrows"]
        assert not g.faults.lines, g.faults.lines


def test_32_off_is_the_big_message_as_before():
    for more in (OWN, {**HUD_ON, "ALTA_SMALL_LINES": "1"}):          # without the switch, and without the line it needs
        fresh()
        with Started(**more) as g:
            see = Screen(g)
            assert not M.small() and hud_status.hint("Bandaging...") and banner() == "Bandaging..."
            see.play(1.0)
            assert see.big == {"Bandaging..."} and not see.drawn
            assert not g.faults.lines, g.faults.lines


def test_with_the_owners_switches(more={}):
    """run_server.bat's own files, with the new line: what stood in the middle of the screen in that run is under the compass, once."""
    from tests.test_new_start_file import FILES, LEAVE_OUT, sets
    env = {}
    for name in FILES:
        env.update(sets(name))
    for name in LEAVE_OUT:
        env.pop(name, None)
    fresh()
    with Started(**{**env, "ALTA_SMALL_LINES": "1", "ALTA_SAVE": "0", **more}) as g:
        g.play(seconds=12.0)
        see = Screen(g)
        see.play(15.0)                                   # what the join itself tells
        assert not see.big, see.big
        del see.drawn[:]
        g.server.panels.chat.lines.append("12 wood is lost: the backpack has no slot")
        see.play(12.0)
        assert hud_status._now.say("Learned: Iron Arrows")
        see.play(12.0)
        assert hud_status.hint("Log split into wood")
        see.play(12.0)
        told = ["Your backpack could not take all of it", "Learned: Iron Arrows", "Log split into wood"]
        assert [t for t in see.drawn if t in told] == told and not see.big, (see.drawn, see.big)
        assert not [line for line in g.faults.lines if "RED" in line or "HUD" in line or "listen" in line], g.faults.lines


def test_with_the_owners_switches_and_times():
    test_with_the_owners_switches({"ALTA_LINE_TIMES": "1"})


def test_41_the_metres_of_a_kill_give_way_to_a_line_of_the_same_moment():
    """challenges.py tells the metres as a line that gives way (soft). Two lines in one moment in one place: the older one flashed for 0.3 s
    (at a stronghold the metres, before the game's own count of the guards left). Now it is not shown at all, and the log says so."""
    metres, count, done = "Kill from 25 m: not far enough, it takes 30 m", "Defeat 2 more Outlanders", "Get a 30m Kill - Challenge Completed"
    lost = "[RED] a newer line took its place before it was sent, it is not shown: "
    fresh()
    said = []
    real, M.log.info = M.log.info, lambda text, *more: said.append(text % more)
    try:
        with Started(ALTA_WORLD_SHARE="1", **SMALL) as g:
            see = Screen(g)
            assert M.say(metres, calm=True, soft=True) and M.say(count, calm=True)
            see.play(10.0)
            assert see.drawn == [count] and see.stood == [(count, 8.0)], (see.drawn, see.stood)
            assert "[RED] " + metres in said and lost + metres in said, said
            # alone it is a line like every other
            see.play(2.0)
            del see.drawn[:], see.stood[:], said[:]
            assert M.say(metres, calm=True, soft=True)
            see.play(10.0)
            assert see.drawn == [metres] and see.stood == [(metres, 8.0)] and not [x for x in said if x.startswith(lost)], (see.stood, said)
            # once the game was told of it, it is pushed out by the next line as every line is: 0.3 s after that one came
            see.play(2.0)
            del see.drawn[:], see.stood[:], said[:]
            assert M.say(metres, calm=True, soft=True)
            see.play(0.5)
            assert M.say(count, calm=True)
            see.play(10.0)
            assert see.drawn == [metres, count] and see.stood == [(metres, 0.8), (count, 8.0)], (see.drawn, see.stood)
            assert not [x for x in said if x.startswith(lost)], said
            # a finished challenge's line stands in the other place: the metres do not give way to it, before it or after it
            for first in (True, False):
                see.play(2.0)
                del see.drawn[:], see.stood[:], said[:]
                if first:
                    assert M.say(metres, calm=True, soft=True) and hud_status._now.say(done)
                else:
                    assert hud_status._now.say(done) and M.say(metres, calm=True, soft=True)
                see.play(10.0)
                assert sorted(see.stood) == sorted([(metres, 8.0), (done, 8.0)]) and not [x for x in said if x.startswith(lost)], (see.stood, said)
                hud_status._now.over()
            # the challenge's line, the metres and the count in one moment, as at a stronghold: the metres go, the other two stay
            see.play(2.0)
            del see.drawn[:], see.stood[:], said[:]
            assert hud_status._now.say(done) and M.say(metres, calm=True, soft=True) and M.say(count, calm=True)
            see.play(10.0)
            assert sorted(see.stood) == sorted([(count, 8.0), (done, 8.0)]) and [x for x in said if x.startswith(lost)] == [lost + metres], (see.stood, said)
            hud_status._now.over()
            # two kills in one moment (dynamite): one line, the newer
            see.play(2.0)
            del see.drawn[:], see.stood[:], said[:]
            other = "Kill from 27 m: not far enough, it takes 30 m"
            assert M.say(metres, calm=True, soft=True) and M.say(other, calm=True, soft=True)
            see.play(10.0)
            assert see.drawn == [other] and see.stood == [(other, 8.0)], (see.drawn, see.stood)
            assert not see.big and not g.faults.lines, (see.big, g.faults.lines)
    finally:
        M.log.info = real


def owners_files() -> dict:
    """What run_server.bat's own start files set, later ones winning."""
    from tests.test_new_start_file import FILES, LEAVE_OUT, sets
    env = {}
    for name in FILES:
        env.update(sets(name))
    for name in LEAVE_OUT:
        env.pop(name, None)
    return env


def test_41_at_a_stronghold_the_games_count_stays_and_the_metres_do_not_flash():
    """With the owner's start files: a guard of a stronghold whose chest is still locked, killed from 25 m. The metres are told first and the
    game's own count ("Defeat 2 more Outlanders", treasure.py) after them, in the same place. The metres flashed for 0.3 s; now they are not
    shown, the count stays its 8 s, and the log has both."""
    import logging
    from ds.world import challenges
    env = owners_files()
    assert env.get("ALTA_TREASURE_COUNT") == "1" and env["ALTA_RED_LINE"] == "own", "what this test is about"
    logged = []
    hears = logging.Handler()
    hears.emit = lambda record: logged.append(record.getMessage())
    names = ("ds.challenges", "ds.red_message")
    levels = [logging.getLogger(n).level for n in names]
    for n in names:
        logging.getLogger(n).addHandler(hears), logging.getLogger(n).setLevel(logging.INFO)
    fresh()
    try:
        with Started(**{**env, "ALTA_SAVE": "0"}) as g:
            g.play(seconds=12.0)
            s, w = g.server, g.server.world
            chests = w.town_chests
            place = next(p for p in chests.places if chests.size[p.kind] == "small" and p.tier == 1)
            w.health.current = 100.0
            w.player_moved(tuple(place.at))
            g.play(seconds=4.0)
            see = Screen(g)
            see.play(12.0)
            t = challenges.current
            goal = next(c for c in t.challenges.values() if c.title == "Get a 30m Kill")
            t.done.discard(goal.key), t.told.discard(goal.key)       # a world that is kept from the test before has it done
            for o in goal.objectives:
                t.counts.pop(o.key, None), t.objectives_done.discard(o.key)
            guards = [p for p in w.townsfolk.posts[place.key] if p.what == "guard" and p.number in w.things]
            need = chests.needs(place)
            assert need >= 2 and len(guards) >= need, (need, len(guards))
            for n, post in enumerate(guards[:need]):
                thing = w.things[post.number]
                x, y, z = tuple(thing.place)[:3]
                w.health.current = 100.0
                w.player_moved((x + 2500.0, y, z))       # 25 m from him
                del see.drawn[:], see.stood[:], logged[:]
                thing.health = 0.0
                s.combat._die(thing, "front")
                see.play(10.0)
                left = need - n - 1
                count = "Stronghold Chest unlocked" if not left else f"Defeat {left} more Outlander{'s' if left > 1 else ''}"
                metres = "Kill from 25 m: not far enough, it takes 30 m"
                assert "[CHALLENGE] " + metres in logged, ("the metres were told", logged)
                assert "[RED] a newer line took its place before it was sent, it is not shown: " + metres in logged, logged
                assert not [text for text in see.drawn if text.startswith("Kill from")], ("no flash", see.drawn)
                assert (count, 8.0) in see.stood, (count, see.stood)
            assert not [line for line in g.faults.lines if "RED" in line or "HUD" in line or "CHALLENGE" in line], g.faults.lines
    finally:
        for n, level in zip(names, levels):
            logging.getLogger(n).removeHandler(hears), logging.getLogger(n).setLevel(level)


def test_41_with_the_owners_switches_the_metres_of_a_kill_are_under_the_compass():
    """The owner's note 41, "30m kill bug deffo want 30 m". GUESS: he did not know how far the kill was. The only thing that told it was a chat
    line, which his start files switch off (ALTA_CHAT_MESSAGES=0). With run_server.bat's own files the metres are a small line now, once."""
    from ds.world import challenges, events
    env = owners_files()
    assert env["ALTA_CHAT_MESSAGES"] == "0" and env["ALTA_RED_LINE"] == "own" and env["ALTA_JOURNAL"] == "1", "what this test is about"
    near, far, done = "Kill from 25 m: not far enough, it takes 30 m", "Kill from 41 m", "Get a 30m Kill - Challenge Completed"
    for more in ({}, {"ALTA_SMALL_LINES": "0"}):         # as his files are now, and as they were on the day of the note
        fresh()
        with Started(**{**env, "ALTA_SAVE": "0", **more}) as g:
            g.play(seconds=12.0)
            see = Screen(g)
            see.play(15.0)                               # what the join itself tells
            t, s = challenges.current, g.server
            goal = next(c for c in t.challenges.values() if c.title == "Get a 30m Kill")
            t.done.discard(goal.key), t.told.discard(goal.key)       # a world that is kept from the test before has it done
            for o in goal.objectives:
                t.counts.pop(o.key, None), t.objectives_done.discard(o.key)
            x, y, z = s.world.player.position

            def fox(metres):
                """As combat.py tells a kill; the metres are journal.py's, from where the player and the body are."""
                del see.drawn[:]
                events.tell("kill", who="fox_base", kind="animal", weapon="rifle_lever_action", head=False, place=(x + metres * 100.0, y, z), number=1)
                see.play(10.0)
                return [text for text in see.drawn if text in (near, far, done) or text.startswith("Kill from")]
            assert fox(8.0) == [], "a kill from near by is no line"
            assert fox(25.0) == [near]
            told = fox(41.7)                             # MEASURED in his run: the fox lay 41 to 42 m away
            assert sorted(told) == sorted([far] + ([done] if not more else [])), told
            assert (done in see.big) == bool(more), ("without the small lines the challenge is the big message, as it was", see.big)
            assert dict(see.stood)[far] == 8.0, ("it stays for its time: the challenge's own line is in the other place", see.stood)
            assert fox(41.7) == [] and fox(25.0) == [], "the goal is reached: no line for the kills after it"
            assert not list(s.panels.chat.lines), "and the chat box has nothing, as he wants it"
            assert not [line for line in g.faults.lines if "RED" in line or "HUD" in line or "CHALLENGE" in line], g.faults.lines


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (len(sys.argv) < 2 or sys.argv[1] in name):
            test()
            print("ok", name, flush=True)
