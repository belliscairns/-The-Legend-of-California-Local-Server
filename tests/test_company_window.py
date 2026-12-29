"""The game's own Company Progress window with the body as the holder (ds/world/company_window.py: ALTA_COMPANY_WINDOW), in the whole
server with a stand-in game: the key J, the refusals, the tabs, the counts, a rejoin, no room, and the switch off. Nothing here was in a
game. `python tests/test_company_window.py [part of a name]`; `--bytes [NAME=value ...]` prints the check number of a visit."""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from ds.world import challenge_list as L, company as Y, company_window as C, events, producer, red_message  # noqa: E402
from tests.test_company_ranch import J, Land                                      # noqa: E402

KEY_L, ON, SETS = 35, {C.SWITCH: "1"}, [2637, 2653, 3126, 3182]


class Company(Land):
    def __init__(self, settle=1.0, **more):              # 9: until L's sets are named too, some seconds after the join
        super().__init__(**more)
        self.settle = settle

    def __enter__(self):
        super().__enter__()
        self.s, self.last, self.sizes, self._parts = self.server, [], [], C.with_parts
        C.with_parts = self._spy
        self.play(seconds=self.settle)
        return self

    def __exit__(self, *a):
        C.with_parts = self._parts
        super().__exit__(*a)

    def _spy(self, instances):
        out = self._parts(instances)
        self.last = out
        return out

    def body(self, script):
        """The script's state as it last went out on the body; None when it did not."""
        rows = [st for _at, net, st in self.last if net == script]
        assert len(rows) <= 1 or script not in (L.PANEL, L.MANAGER, 1858, 2, 1436), "one of each"
        return rows[0]["var_values"] if rows else None

    @property
    def shown(self):
        return list(self.s.panels.shown)

    def j(self, seconds=2.5):
        self.tap(J), self.play(seconds=seconds)

    def things(self):
        return [n for n in C.NUMBERS if n in self.s.world.producer.entities]

    def tab(self):
        """The set the window's record chooses."""
        record = self.body(L.PANEL)[L.PANEL_STATE]
        assert record.values[L.I_GROUP].netid == Y.GROUP
        return record.values[L.I_PER_GROUP].values[Y.GROUP].value.values[L.G_SET].netid


def listeners():
    return [f for f, _ in events._listeners if getattr(f, "__module__", "") == C.__name__]


def shot(at, summary=False, group=Y.GROUP):
    """A click on a tab (or on "Summary") as input_decode reads it."""
    inner = {"SelectedSet": L._asset64(SETS[at])}
    if summary:
        inner["Summary"] = {"Name": "STU_ChallengeManagerInterfaceState_Summary", "Value": {"IsSelected": 1}}
    number = L._asset64(group)
    return {"Parameters": [{"Name": L.STATE_NAME, "Value": {"SelectedGroup": number, "PerGroup": {
        number: {"Name": "STU_ChallengeManagerInterfaceState_PerGroup", "Value": inner}}}}]}


def test_off_is_nothing():
    with Company() as g:
        g.play(seconds=1.0)
        rows = [(1, L.PANEL, {}), (2, L.MANAGER, {})]
        made = {"var_values": {}}
        assert C._now is None and g._parts(rows) is rows and not C.feed(shot(1)) and C.live_state(L.PANEL, made, 3) is made
        assert not C.key(g.s.panels, C.WINDOW) and listeners() == []
        g.tap(J)
        assert g.window.open and not g.things() and C.WINDOW not in g.shown, "our page, as before"
        g.fine()


def test_the_layouts_fit():
    with Company(**ON) as g:
        assert C._now.why_not() == "", C._now.why_not()
        assert [L.SETS[n] for n in Y.SET_NAMES] == SETS and (Y.GROUP, Y.PARTY_PANEL) == (2526, 3274)
        assert all(n in L.table().sets for n in Y.SET_NAMES)


def test_the_first_step_keeps_our_page():
    with Company(9.0, **{C.SWITCH: "sets"}) as g:
        g.play(seconds=1.0)
        assert not g.things()
        g.j()
        assert g.window.open and C.WINDOW not in g.shown and g.things() == list(C.NUMBERS) and C._now.ready
        manager = g.body(L.MANAGER)
        assert set(SETS) < set(manager[L.WRAPPERS].values), "beside the sets of L"
        assert manager[L.PANEL_TYPE].netid != Y.PARTY_PANEL and Y.GROUP not in [a.netid for a in manager[L.GROUPS].items]
        g.fine()


def test_j_opens_the_games_window():
    with Company(9.0, **ON) as g:
        g.play(seconds=2.0)
        room = g.s.world.room_bits
        g.tap(J)
        assert g.shown == [] and not g.window.open and g.things() == list(C.NUMBERS), "first the sets, then the window"
        assert not g.body(L.MANAGER) or Y.PARTY_PANEL != g.body(L.MANAGER)[L.PANEL_TYPE].netid
        g.play(seconds=2.5)
        assert g.shown == [C.WINDOW] and not g.window.open
        manager, frame = g.body(L.MANAGER), g.body(L.PANEL)
        assert [a.netid for a in manager[L.GROUPS].items] == [Y.GROUP] and manager[L.PANEL_TYPE].netid == Y.PARTY_PANEL
        assert {k: v.value.entity_id for k, v in manager[L.WRAPPERS].values.items()} == dict(zip(SETS, C.NUMBERS))
        assert frame[L.PANEL_MANAGER].entity_id == g.s.body_entity_id and Y.PANEL_TITLE not in frame and g.tab() == SETS[0]
        tier = g.body(2)
        assert g.body(1858) == {} and g.body(1436) is None and tier[0].netid == tier[1].netid == Y.TIERS[1]
        assert room - g.s.world.room_bits == C._now.room == 4 * L.RECORD_ROOM + C.OPEN_BITS
        g.tap(J)
        g.play(seconds=0.5)
        assert g.shown == [] and g.body(L.MANAGER)[L.PANEL_TYPE].netid != Y.PARTY_PANEL, "the body says L's again"
        g.tap(J)
        g.play(seconds=0.3)
        assert g.shown == [C.WINDOW], "the second time at once"
        x, y, z = g.home
        g.s.world.player.position = (x + 3000, y, z)
        g.play(seconds=1.0)
        assert g.shown == [C.WINDOW], "it belongs to no place: walking does not close it"
        assert room - g.s.world.room_bits == C._now.room, "its room is taken once"
        g.fine()


def test_the_room_it_takes():
    """OPEN_BITS holds what the body says more while the window is open."""
    with Company(**ON) as g:
        entity, bits = g.s.world.producer.entities[g.s.body_entity_id], []
        inner = entity.ds_data

        def data(frame):
            made = inner(frame)
            if made is not None:
                bits.append(made.num_bits)
            return made
        entity.ds_data = data
        g.s.panels._changed()
        g.play(seconds=2.0)
        shut = bits[-1]
        g.j()
        assert g.shown == [C.WINDOW] and bits[-1] - shut < C.OPEN_BITS, (shut, bits[-1])
        sets = {n: one.data().num_bits for n, one in C._now.sets.items()}
        print("   the open window: %+d bits on the body; the sets: %s" % (bits[-1] - shut, list(sets.values())))
        most = g.s.WORLD_MESSAGE_BITS_MAX
        assert max(sets.values()) < most / 2 and bits[-1] < most
        prod = g.s.world.producer
        for one in C._now.sets.values():
            e = prod.entities[one.number]
            assert prod.build_record(e, prod.frame_index).num_bits + prod.RECORD_END_BITS <= L.RECORD_ROOM, "what it takes in every message"


def test_the_locks_without_learn_window():
    with Company(**ON, ALTA_LEARN_WINDOW="0") as g:
        g.play(seconds=1.0)
        assert g.body(1858) is None
        g.j()
        assert g.shown == [C.WINDOW] and g.body(1858) == {} and g.body(2)[1].netid == Y.TIERS[1]
        assert {at for at, net, _ in g.last if net in (1858, 2)} == set(C.ON_BODY.values())
        g.tap(J), g.play(seconds=0.5)
        assert g.body(1858) is None
        g.fine()


def test_a_tab_and_summary():
    with Company(**ON) as g:
        g.j()
        assert not C.feed(shot(0)) and C.feed(shot(2)), "the same tab is nothing new"
        g.play(seconds=0.5)
        assert g.tab() == SETS[2]
        assert not C.feed(shot(2, summary=True)), "Summary is the window's own: no answer"
        for junk in ({}, {"Parameters": None}, shot(1, group=1066), {"Parameters": [{"Name": L.STATE_NAME, "Value": {}}]}):
            assert not C.feed(junk)
        g.play(seconds=0.5)
        inner = g.body(L.PANEL)[L.PANEL_STATE].values[L.I_PER_GROUP].values[Y.GROUP].value.values
        assert L.G_SUMMARY not in inner and g.tab() == SETS[2]
        g.tap(J), g.tap(J), g.play(seconds=0.5)
        assert g.shown == [C.WINDOW] and g.tab() == SETS[2], "the tab is kept"
        C._now.heard("tier", {})
        assert C._now.selected() == Y.SET_NAMES[0], "a new tier shows its own tab"
        g.tap(J)
        assert not C.feed(shot(1)), "nobody clicks in a shut window"
        g.fine()
    with Company(**ON, ALTA_COMPANY_WINDOW_SUMMARY="1") as g:
        g.j()
        assert C.feed(shot(0, summary=True))
        g.play(seconds=0.5)
        summary = g.body(L.PANEL)[L.PANEL_STATE].values[L.I_PER_GROUP].values[Y.GROUP].value.values[L.G_SUMMARY]
        assert (summary.type_id, summary.members) == tuple(L.SUMMARY_TYPE) and summary.values == {L.SUM_SELECTED: True}
        g.fine()


def test_the_counts_move_while_it_is_open():
    with Company(**ON) as g:
        g.j()
        one = C._now.sets[Y.SET_NAMES[0]]
        assert sum(done for done, _ in one.told) == 0 and len(one.told) == 10
        g.finish(1, 2)
        g.play(seconds=1.5)
        assert sum(done for done, _ in one.told) == 2, "told while it is open"
        g.tap(J)
        g.finish(1, 4)
        g.play(seconds=2.0)
        assert sum(done for done, _ in one.told) == 2, "nobody looks: nothing goes out"
        g.tap(J)
        g.play(seconds=1.0)
        assert sum(done for done, _ in one.told) == 4
        g.finish(1, 7)
        g.play(seconds=1.5)
        assert C._now.tier() == 2 and g.body(2)[1].netid == Y.TIERS[2] and g.tab() == SETS[1], "the lock of tier 2 goes, its tab is shown"
        g.fine()


def test_from_one_window_to_the_other():
    with Company(9.0, **ON) as g:
        g.tap(KEY_L)
        g.play(seconds=2.0)
        assert g.shown == [C.PERSONAL]
        g.j(1.0)
        g.play(seconds=2.0)
        assert g.shown == [C.WINDOW], g.shown
        g.play(KEY_L, seconds=0.1)
        assert g.shown == [], "first the one shuts"
        g.play(seconds=0.6)
        assert g.shown == [C.PERSONAL] and g.body(L.MANAGER)[L.PANEL_TYPE].netid != Y.PARTY_PANEL
        assert g.body(L.PANEL)[L.PANEL_STATE].values[L.I_GROUP].netid != Y.GROUP
        assert Y.FRAME_KEPT not in next(st for _, net, st in g.last if net == L.PANEL)
        g.fine()


def test_never_both_in_one_message():
    """The game gives no input for a while, so no message of the body goes out: the other window waits until the shut one was told."""
    with Company(9.0, **ON) as g:
        g.j()
        told, keep = [], g._parts

        def spy(instances):
            told.append(tuple(g.s.panels.shown))
            return keep(instances)
        g._parts, real = spy, g.s.update_frame
        for key, other, first in ((KEY_L, C.PERSONAL, C.WINDOW), (J, C.WINDOW, C.PERSONAL), (KEY_L, C.PERSONAL, C.WINDOW)):
            assert g.shown == [first]
            told.clear()
            g.s.update_frame = lambda frame: None
            g.s.panels.toggle(C.PERSONAL if key == KEY_L else C.WINDOW)
            g.play(seconds=1.0)
            assert g.shown == [] and told == [], (g.shown, told)
            g.s.update_frame = real
            g.play(seconds=1.0)
            assert g.shown == [other] and told[0] == () and told[-1] == (other,), told
        # L right after the X of J
        g.s.panels.toggle(C.WINDOW), g.play(seconds=1.0)
        g.s.update_frame = lambda frame: None
        g.s.panels._show(None)
        g.s.panels.toggle(C.PERSONAL)
        g.play(seconds=1.0)
        assert g.shown == []
        g.s.update_frame = real
        g.play(seconds=1.0)
        assert g.shown == [C.PERSONAL]
        g.fine()


def test_j_again_before_it_is_there():
    """The window needs about 0.8 s. J again before that ended it without a window, a red line or a log line (the recheck of swarm 17:
    a second J 0.33, 0.53 or 0.73 s after the first). Now it changes nothing, as F at the job board; J on the open window closes it."""
    for little in (False, True):
        for pause in (0.0, 0.2, 0.4):                    # a tap is 0.33 s long: the second J comes 0.33, 0.53, 0.73 s after the first
            with Company(9.0, **ON) as g:
                g.play(seconds=12.0 if little else 2.0)
                world, said, real = g.s.world, [], red_message.say
                red_message.say = lambda text, *a: said.append(text) or True
                try:
                    if little:                           # the owner's room at bug 50: one set fits
                        world.room_bits = world.used_bits(wild=False) + 1_716
                    g.tap(J)
                    assert g.shown == [], "not there yet"
                    g.play(seconds=pause)
                    assert g.shown == [] and C._now.waiting, (little, pause)
                    g.tap(J)
                    g.play(seconds=3.0)
                    assert g.shown == [C.WINDOW] and not g.window.open and not said, (little, pause, g.shown, said)
                    assert len(g.things()) == (1 if little else 4)
                    g.tap(J)
                    g.play(seconds=0.5)
                    assert g.shown == [] and not g.window.open, "J on the open window closes it, as before"
                    g.play(seconds=3.0)
                    assert g.shown == [], "and it stays shut"
                    g.j(0.5)
                    assert g.shown == [C.WINDOW], "and opens again"
                    assert not [x for x in g.faults.lines if "[WILD]" not in x], g.faults.lines
                finally:
                    red_message.say = real
    with Company(**ON) as g:                             # many of them
        for _ in range(3):
            g.play(J, seconds=0.13), g.play(seconds=0.05)
        g.play(seconds=3.0)
        assert g.shown == [C.WINDOW]


def test_a_change_of_mind():
    with Company(**ON) as g:
        g.s.panels._show(None)
        g.tap(J)
        g.s.panels._show("map")
        g.play(seconds=3.0)
        assert g.shown == ["map"], "who opened something else since wants that"


def test_what_is_missing_brings_our_page():
    with Company(9.0, **ON, ALTA_CHALLENGE_LIST="0") as g:
        before = g.things()
        g.j()
        assert g.window.open and C.WINDOW not in g.shown and g.things() == before
        assert g.window.page.hint.startswith("Tier 1")


def test_no_room_never_brings_another_window():
    """Bug 50, run 20261226-232043: J brought the shop's window with nothing in it, because 1,716 bits were free and 2,260 were asked for."""
    title = "Test Rider's Company Progress"
    with Company(9.0, **ON, ALTA_COMPANY_WINDOW_TITLE="1") as g:
        g.play(seconds=12.0)                             # (something else takes 730 bits of room 20 s after a join)
        world = g.s.world
        room = world.room_bits
        world.room_bits = world.used_bits(wild=False) + 1_716
        g.j()
        assert g.shown == [C.WINDOW] and not g.window.open and len(g.things()) == 1, (g.shown, g.things())
        assert list(C._now.sets) == [C._now.selected()], "the company's own tier first"
        assert g.tab() == SETS[0] and Y.PANEL_TITLE not in g.body(L.PANEL)
        boxes = g.body(L.MANAGER)[L.WRAPPERS].values
        assert len(boxes) == 1
        world.room_bits += room                          # there is more while it is open
        g.play(seconds=4.0)
        assert g.shown == [C.WINDOW] and len(g.things()) == 4 and len(g.body(L.MANAGER)[L.WRAPPERS].values) == 4
        assert producer.ANNOUNCED[g.body(L.PANEL)[Y.PANEL_TITLE].number] == title
        taken = C._now.room
        assert taken == 4 * L.RECORD_ROOM + C.OPEN_BITS + 40 + 8 * len(title), "and booked once"
        assert not [x for x in g.faults.lines if "[WILD]" not in x], g.faults.lines


def test_not_even_one_set_waits():
    for why in ("room", "comes", "numbers", "never"):
        with Company(9.0, **ON) as g:
            g.play(seconds=12.0)
            world, said, real = g.s.world, [], red_message.say
            red_message.say = lambda text, *a: said.append(text) or True
            try:
                if why in ("room", "comes"):
                    kept, world.room_bits = world.room_bits, world.used_bits(wild=False) + 1000
                if why == "numbers":
                    world.producer.add_entity(producer.Entity(entity_id=C.NUMBERS[1], archetype="x", appear_frame=1 << 30))
                if why == "never":
                    C._now.seen = lambda one, frame: None    # the game never gets them
                room, before = world.room_bits, g.things()
                g.j()
                assert g.shown == [] and not g.window.open and not said, why
                if why == "comes":
                    world.room_bits = kept
                g.play(seconds=C.WAIT)
                assert not g.window.open, "never the page"
                if why == "comes":
                    assert g.shown == [C.WINDOW] and not said
                    continue
                assert g.shown == [] and said == [C.NOT_NOW if why == "numbers" else C.CROWDED], (why, said)
                last = [x for x in g.faults.lines if "it does not open after" in x]
                assert len(last) == 1 and {"numbers": "are not free", "room": "no room", "never": "did not get the sets"}[why] in last[0], last
                assert world.room_bits == room and [n for n in g.things() if not world.producer.entities[n].leaving] == before, why
            finally:
                red_message.say = real


def test_j_again_with_no_room():
    """Run 20261226-232043: J at 23:41:25 and again 2 s later. The second one ended the waiting, and nothing said so."""
    for comes in (False, True):
        with Company(9.0, **ON) as g:
            g.play(seconds=12.0)
            world, said, real = g.s.world, [], red_message.say
            red_message.say = lambda text, *a: said.append(text) or True
            try:
                kept, world.room_bits = world.room_bits, world.used_bits(wild=False) + 1000
                g.j(2.0)
                assert g.shown == [] and not said
                g.j(1.0)
                assert g.shown == [] and said == [C.CROWDED], "he is told at once"
                if comes:
                    world.room_bits = kept               # and it still opens when there is room
                g.play(seconds=C.WAIT)
                assert g.shown == ([C.WINDOW] if comes else []) and said == [C.CROWDED] and not g.window.open, (g.shown, said)
                if not comes:                            # a new J is a new wait
                    world.room_bits = kept
                    g.j()
                    assert g.shown == [C.WINDOW]
            finally:
                red_message.say = real


def test_a_fault_is_a_warning():
    with Company(9.0, **ON) as g:
        real = C.Window.put

        def put(_self):
            raise KeyError("a table")
        C.Window.put = put
        try:
            g.j(1.0)
        finally:
            C.Window.put = real
        assert len([x for x in g.faults.lines if "not yet: KeyError" in x]) == 1, g.faults.lines
        g.play(seconds=2.0)
        assert g.shown == [C.WINDOW], "and it is tried again"


def test_the_title():
    for n in [n for n in producer.ANNOUNCED if n in range(12750, 12800)]:
        del producer.ANNOUNCED[n]                        # of the test before
    with Company(**ON, ALTA_COMPANY_WINDOW_TITLE="1") as g:
        text = "Test Rider's Company Progress"
        assert not [n for n in range(12750, 12800) if n in producer.ANNOUNCED]
        g.j()
        number = g.body(L.PANEL)[Y.PANEL_TITLE].number
        assert g.shown == [C.WINDOW] and producer.ANNOUNCED[number] == text and number in range(12750, 12800)
        g.tap(KEY_L), g.play(seconds=1.0)
        assert g.shown == [C.PERSONAL] and Y.PANEL_TITLE not in g.body(L.PANEL), "not over L"
        g.fine()


def test_the_partys_first_j():
    """company.py: nothing of it goes out before the first J or ask(); ALTA_COMPANY_LATER brings the old way back."""
    def party(g):
        return [e for e in g.s.world.producer.entities.values() if e.archetype == "DR_Party"]
    with Company(ALTA_COMPANY="party") as g:
        g.play(seconds=3.0)
        assert not party(g) and Y._now.name not in producer.ANNOUNCED.values()
        assert Y.ask() and Y.ask()
        g.play(seconds=1.0)
        assert len(party(g)) == 1 and Y._now.name in producer.ANNOUNCED.values()
        g.tap(J), g.play(seconds=1.0)
        assert len(party(g)) == 1 and g.window.open, "once, and our page as before"
        g.fine()
    with Company(ALTA_COMPANY="party", ALTA_COMPANY_LATER="2") as g:
        g.play(seconds=2.0)
        assert len(party(g)) == 1
    with Company() as g:
        assert not Y.ask() and not Y.key(g.s.panels, C.WINDOW)


def test_beside_the_party():
    """ALTA_COMPANY: up to `party` both live beside each other; from `manager` on company.py has the window."""
    with Company(**ON, ALTA_COMPANY="party", ALTA_COMPANY_LOCKS="body") as g:
        g.play(seconds=2.0)
        assert Y._now.level == 1 and not [e for e in g.s.world.producer.entities.values() if e.archetype == "DR_Party"]
        g.j(3.0)
        assert g.shown == [C.WINDOW] and g.body(1436) is None and g.body(1858) == {}
        assert [e for e in g.s.world.producer.entities.values() if e.archetype == "DR_Party"], "the first J sent it"
        g.fine()
    with Company(**ON, ALTA_COMPANY="manager", ALTA_COMPANY_CHOICE="chosen") as g:
        g.j()
        assert not g.things() and g.shown == [C.WINDOW], "company.py's"
        g.play(seconds=2.0)
        frame = g.body(L.PANEL)
        party, = [n for n, e in g.s.world.producer.entities.items() if e.archetype == "DR_Party"]
        assert frame[L.PANEL_MANAGER].entity_id == party and frame[L.PANEL_STATE].values[L.I_GROUP].netid == Y.GROUP, "the party is asked"
        g.play(KEY_L, seconds=0.13), g.play(seconds=1.0)
        frame = g.body(L.PANEL)
        assert g.shown == [C.PERSONAL] and frame[L.PANEL_MANAGER].entity_id == g.s.body_entity_id
        assert frame[L.PANEL_STATE].values[L.I_GROUP].netid != Y.GROUP, "L has its own again"


def test_rejoin_and_save():
    from tests.test_world_save import ALL, new_process
    from tests.test_world_start import Clock, One
    from tests.test_everything import switches
    for restart in (False, True):
        with Clock() as clock:
            new_process()
            settings = {**switches(), **ALL, "ALTA_PROGRESSION": "1", "ALTA_CHALLENGES": "1", "ALTA_COMPANY_PAGE": "1", **ON}
            name = "company_window_" + str(restart)
            v = One(name, clock, **settings).join()
            v.play(None, 1.0)

            def press(name=C.WINDOW):
                assert v.s.panels.windows and C.key(v.s.panels, name)
                v.play(None, 3.0)
            press()
            assert v.s.panels.shown == [C.WINDOW] and C.feed(shot(1))
            v.play(None, 1.0)
            v.leave()                                    # with the window open
            if restart:
                new_process()
                v = One(name, clock, **settings)
            v.join()
            v.play(None, 2.0)
            first = C._now
            assert first is not None and not first.sets and C.WINDOW not in v.s.panels.shown
            assert not [n for n in C.NUMBERS if n in v.world.producer.entities], "nothing before the first J of this join"
            assert first.selected() == Y.SET_NAMES[1], "the tab is in the save"
            assert len(listeners()) == 1, "the join before listens no more"
            press()
            assert v.s.panels.shown == [C.WINDOW] and first.ready
            v.leave()
            new_process()


# --- the same bytes ----------------------------------------------------------------------------------------------------
def visit(settings, j):
    from tests.test_window_registry import _fixed_dice
    _fixed_dice()
    with Land(ALTA_WILDLIFE="0", **settings) as g:
        for button in (KEY_L, KEY_L, *((J, J) if j else ())):
            g.play(button, seconds=0.13), g.play(seconds=1.0)
        check = hashlib.sha256()
        for data, _ in g.server.transport.sent:
            check.update(len(data).to_bytes(4, "little") + data)
        print("BYTES", len(g.server.transport.sent), check.hexdigest()[:24])


def run(*words):
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}, "PYTHONPATH": ROOT, "PYTHONHASHSEED": "0",
           "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", "ALTA_WORLD_PACKETS": os.environ.get("ALTA_WORLD_PACKETS", "24")}
    out = subprocess.run([sys.executable, os.path.abspath(__file__), "--bytes", *words], cwd=ROOT, env=env, capture_output=True, timeout=90)
    said = [x for x in out.stdout.decode("utf-8", "replace").splitlines() if x.startswith("BYTES")]
    assert len(said) == 1, (out.stdout[-500:], out.stderr[-500:])
    return said[0]


def test_the_same_bytes():
    off = run()
    assert off == run("ALTA_COMPANY_WINDOW=1", "ALTA_COMPANY_WINDOW_TITLE=1"), "switched on and J not pressed: not one byte"
    assert run("j") == run("j", "ALTA_COMPANY_WINDOW=0") != run("j", "ALTA_COMPANY_WINDOW=1")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--bytes"]:
        visit(dict(w.split("=") for w in sys.argv[2:] if "=" in w), "j" in sys.argv[2:])
        sys.exit(0)
    for test in [f for n, f in list(globals().items()) if n.startswith("test_") and (len(sys.argv) < 2 or sys.argv[1] in n)]:
        test()
        print(f"{test.__name__}: OK", flush=True)
