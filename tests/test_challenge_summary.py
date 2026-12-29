"""ds/world/challenge_summary.py: the Summary button of the Challenges window (L) and of the Company Progress window (J), and the tab that is kept."""
import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
sys.dont_write_bytecode = True

from ds.world import challenge_list as L, challenge_summary as M, company as Y, company_window as C  # noqa: E402
import test_challenge_list as T  # noqa: E402

ON = {L.SWITCH: "follow", "ALTA_WINDOWS": "challenges_personal", L.SWITCH + "_LATER": "0"}
if M.SWITCH not in T.NAMES:
    T.NAMES.append(M.SWITCH)
ENEMIES = "STUI_ChallengeSet_PlayerChallenges_Enemies"


def told(group, **looked):
    """The game's record: the group that is shown and {group: (set, is Summary shown)}."""
    per = {}
    for name, (chosen, summary) in looked.items():
        inner = {"SelectedSet": L._asset64(L.SETS[chosen]), "Summary": {"Name": "x", "Value": {"IsSelected": 1}} if summary else None}
        per[L._asset64(L.GROUP[name])] = {"Name": "x", "Value": inner}
    return {"Parameters": [{"Name": L.STATE_NAME, "Value": {"SelectedGroup": L._asset64(L.GROUP[group]), "PerGroup": per}}]}


def groups(p=None):
    """{group's number: (the set, is Summary shown, or None without the record)} of the record that goes out, and the group shown."""
    window, _, p = T.window_of(p)
    record = window["var_values"][L.PANEL_STATE]
    out = {}
    for number, box in record.values[L.I_PER_GROUP].values.items():
        page = box.value.values.get(L.G_SUMMARY)
        assert page is None or (page.type_id, page.members) == (185, 3)
        out[number] = box.value.values[L.G_SET].netid, None if page is None else page.values[L.SUM_SELECTED]
    return out, record.values[L.I_GROUP].netid, p, T._plain_bits(T._written(record))


def test_off_is_as_before():
    with T.switches(**ON):
        T.world_with()
        off = groups()
        assert off[0] == {1066: (1689, None), 1836: (1765, None)}
        L.feed(told("personal", personal=(ENEMIES, True)))
        L.feed(told("achievements", personal=(ENEMIES, True)))
        assert groups(off[2])[0] == off[0], "nothing is kept"
    for text in ("0", "off", "nonsense", ""):
        with T.switches(**ON, **{M.SWITCH: text}):
            T.world_with()
            assert M.words() == frozenset() and groups()[3] == off[3], "the same bits"


def test_the_button_has_its_record():
    with T.switches(**ON, **{M.SWITCH: "page"}):
        T.world_with()
        on = groups()
        assert on[0] == {1066: (1689, False), 1836: (1765, False)}
        # the click itself is not answered, and is not kept without `keep`
        assert not L.feed(told("personal", personal=(ENEMIES, True)))
        assert groups(on[2])[3] == on[3]


def test_the_tab_is_kept():
    changes = []
    with T.switches(**ON, **{M.SWITCH: "page,keep"}):
        T.world_with(lambda: changes.append(1))
        first = groups()
        p = first[2]
        assert not L.feed(told("personal", personal=(ENEMIES, True))) and not changes
        assert groups(p)[3] == first[3], "while the window is open its record stays: the search and the chosen row live"
        assert L.feed(told("achievements", personal=(ENEMIES, True))) and changes == [1]
        now = groups(p)
        assert now[0] == {1066: (1791, True), 1836: (1765, False)} and now[1] == 1836
        # another tab, the window shut and opened
        L.feed(told("achievements", personal=("STUI_ChallengeSet_PlayerChallenges_Weapons", False)))
        assert groups(p)[0][1066] == (1791, True)
        p.feed_input([35]), p.feed_input([])
        assert p.open is None
        assert groups(p)[0][1066] == (1779, False)
        # what cannot be read changes nothing, a new join begins anew
        for junk in ({}, {"Parameters": [{"Name": L.STATE_NAME, "Value": {"PerGroup": {1: None}}}]}):
            L.feed(junk)
        assert groups(p)[0][1066] == (1779, False)
        T.world_with()
        assert groups()[0] == first[0]


def test_the_company_window():
    import test_company_window as W
    def page(g):
        record = g.body(L.PANEL)[L.PANEL_STATE].values[L.I_PER_GROUP].values[Y.GROUP].value.values
        return record[L.G_SUMMARY].values[L.SUM_SELECTED] if L.G_SUMMARY in record else None
    with W.Company(**W.ON, **{M.SWITCH: "page"}) as g:
        g.j()
        assert page(g) is False and not C.feed(W.shot(0, summary=True))
        g.tap(W.J), g.tap(W.J), g.play(seconds=0.5)
        assert g.shown == [C.WINDOW] and page(g) is False
        g.fine()
    with W.Company(**W.ON, **{M.SWITCH: "page,keep"}) as g:
        g.j()
        assert not C.feed(W.shot(0, summary=True)) and page(g) is False
        g.server.panels._changed(), g.play(seconds=0.5)
        assert page(g) is False, "the record stays while the window is open"
        g.tap(W.J), g.tap(W.J), g.play(seconds=0.5)
        assert page(g) is True
        assert C.feed(W.shot(1))
        g.play(seconds=0.5)
        assert page(g) is False and g.tab() == W.SETS[1]
        g.fine()


# --- follow -------------------------------------------------------------------------------------------------------------
WEAPONS = "STUI_ChallengeSet_PlayerChallenges_Weapons"


def said_by(record):
    """The server's record (StructOf) as the game would have it: plain data in the form of input_decode."""
    boxed = lambda inner: {"Name": "x", "Value": inner}  # noqa: E731
    asset = lambda ref: L._asset64(ref.netid) if ref is not None else 0  # noqa: E731
    from ds.world import producer
    v, per = record.values, {}
    assert (record.type_id, record.members) == L.STATE_TYPE
    for group, box in v[L.I_PER_GROUP].values.items():
        assert (box.value.type_id, box.value.members) == L.PER_GROUP_TYPE
        one = box.value.values
        rows, page = one.get(M.G_PER_SET), one.get(L.G_SUMMARY)
        assert rows is None or all((b.value.type_id, b.value.members) == M.PER_SET_TYPE for b in rows.values.values())
        per[L._asset64(group)] = boxed({
            "ShowGrid": int(one.get(M.G_GRID, False)), "SelectedSet": asset(one[L.G_SET]),
            "PerSet": {L._asset64(n): boxed({"SelectedChallengeCriteria": asset(b.value.values[0])}) for n, b in (rows.values if rows else {}).items()},
            "Summary": page and boxed({"IsSelected": int(page.values[L.SUM_SELECTED]), "SelectedChallengeCriteria": asset(page.values.get(M.SUM_ROW)),
                                       "SubpageIndex": float(page.values.get(M.SUM_PAGE, 0.0))})})
    search, tracked = v.get(M.I_SEARCH), v.get(M.I_TRACKED)
    return {"SelectedGroup": asset(v[L.I_GROUP]), "PerGroup": per, "TrackedChallengeCriteria": [asset(a) for a in tracked.items] if tracked else [],
            "SearchString": producer.ANNOUNCED[search.number] if search else "", "GroupByChallengeSet": int(v.get(L.I_BY_SET, False))}


class Window:
    """A stand-in for the game's part of the window. READ Proxy5: State = the server's record whenever it is taken anew; no row chosen: the
    first one a frame later (action 59); every change of State is told (Exit to Server). MEASURED in run 181617: with Summary in it the record is
    taken anew at every message, and a telling lives until the server's messages reach its frame, `confirm` frames later.
    `answer`: so many frames after a telling the server's new record is there. `lose`: the messages of these frames never arrive."""

    def __init__(self, record, feed, confirm=8, answer=8, frame=1000):
        self.record, self.feed, self.confirm, self.answer = record, feed, confirm, answer
        self.frame, self.mine, self.fill_at, self.coming = frame, frame, None, []
        self.server = said_by(record())
        self.state = copy.deepcopy(self.server)
        self.sent = self.restarts = self.tells = 0
        self.look()

    @property
    def group(self):
        return self.state["PerGroup"][self.state["SelectedGroup"]]["Value"]

    def look(self):
        self.fill_at = self.frame + 1 if self.group["SelectedSet"] not in self.group["PerSet"] else None

    def tell(self):
        self.tells, self.mine = self.tells + 1, self.frame
        shot = {"Frame": {"Value": self.frame}, "Parameters": [{"Name": L.STATE_NAME, "Value": copy.deepcopy(self.state)}]}
        if self.feed(shot):
            self.sent += 1
            self.coming.append((self.frame + self.answer, said_by(self.record())))
        self.look()

    def click(self, summary=None, tab=None, **more):
        if summary is not None:
            self.group["Summary"]["Value"]["IsSelected"] = int(summary)
        if tab is not None:
            self.group["SelectedSet"] = L._asset64(L.SETS[tab])
        self.state.update(more)
        self.tell()

    def play(self, seconds):
        for _ in range(int(seconds * 60)):
            self.frame += 1
            while self.coming and self.coming[0][0] <= self.frame:
                self.server = self.coming.pop(0)[1]
            if self.frame % 2 == 0 and self.frame - self.mine >= self.confirm and self.state != self.server:
                self.state = copy.deepcopy(self.server)
                self.restarts += 1
                self.tell()
            if self.fill_at is not None and self.frame >= self.fill_at:
                self.group["PerSet"][self.group["SelectedSet"]] = {"Name": "x", "Value": {"SelectedChallengeCriteria": FIRST_ROW()}}
                self.tell()

    def looks(self):
        return self.group["SelectedSet"], bool(self.group["Summary"]["Value"]["IsSelected"])


def FIRST_ROW():
    return next(iter(M._challenges()))


def open_window(**how):
    T.world_with()
    p = T.window_of()[2]
    return Window(lambda: T.window_of(p)[0]["var_values"][L.PANEL_STATE], L.feed, **how)


def test_the_fault_of_run_181617():
    """With `page` alone the stand-in does what the game did: 6 to 10 frames after each telling the window begins anew."""
    with T.switches(**ON, **{M.SWITCH: "page"}):
        w = open_window()
        w.play(5.0)
        assert 25 <= w.restarts <= 45 and w.sent == 0, (w.restarts, w.sent)
        w.click(summary=True)
        w.play(0.5)
        assert not w.looks()[1], "the click is undone"


def test_the_record_follows_the_window():
    for how in ({}, {"confirm": 6, "answer": 10}, {"confirm": 10, "answer": 6}, {"confirm": 6, "answer": 19}):
        with T.switches(**ON, **{M.SWITCH: "follow"}):
            w = open_window(**how)
            first = w.looks()[0]
            for step, (click, want) in enumerate((({}, (first, False)), ({"summary": True}, (first, True)),
                                                  ({"summary": False, "tab": ENEMIES}, (L._asset64(L.SETS[ENEMIES]), False)),
                                                  ({"summary": True}, (L._asset64(L.SETS[ENEMIES]), True)),
                                                  ({"summary": False}, (L._asset64(L.SETS[ENEMIES]), False)),
                                                  ({"SearchString": "bear "}, (L._asset64(L.SETS[ENEMIES]), False)))):
                w.sent = 0
                if click:
                    w.click(**click)
                w.play(1.0)
                assert w.sent <= 2 and w.looks() == want and not w.coming, (how, step, w.sent, w.looks())
                w.sent = w.restarts = w.tells = 0
                before = copy.deepcopy(w.state)
                w.play(5.0)
                assert (w.sent, w.restarts, w.tells) == (0, 0, 0) and w.state == before == said_by(w.record()), (how, step)
            assert w.state["SearchString"] == "bear "


def test_a_slow_answer_comes_to_rest():
    """Half a second late: the window falls back a few times, and then stands still at one of the two choices."""
    with T.switches(**ON, **{M.SWITCH: "1"}):
        w = open_window(confirm=6, answer=33)
        w.play(4.0)
        w.answer = 8
        w.play(1.0)
        w.click(summary=True)
        w.play(1.0)
        w.sent = w.restarts = 0
        w.play(5.0)
        assert (w.sent, w.restarts) == (0, 0) and w.looks()[1]


def test_what_is_not_known_stays_out():
    with T.switches(**ON, **{M.SWITCH: "follow"}):
        w = open_window()
        w.play(1.0)
        before = copy.deepcopy(said_by(w.record()))
        group = w.state["SelectedGroup"]
        for change in ({"PerGroup": None}, {"SelectedGroup": 5}, {"PerGroup": {group: None}}, {"PerGroup": {group: {"Value": {"SelectedSet": 7}}}}):
            assert not L.feed({"Frame": {"Value": 5000}, "Parameters": [{"Name": L.STATE_NAME, "Value": {**w.state, **change}}]})
        assert said_by(w.record()) == before
        odd = copy.deepcopy(w.state)
        odd["PerGroup"][group]["Value"].update(PerSet={9: {"Value": {"SelectedChallengeCriteria": 9}}}, Summary={"Value": {
            "IsSelected": 1, "SelectedChallengeCriteria": 9, "SubpageIndex": float("nan")}})
        odd.update(SearchString="b\u00e4r", TrackedChallengeCriteria=[9, FIRST_ROW()])
        assert L.feed({"Frame": {"Value": 5000}, "Parameters": [{"Name": L.STATE_NAME, "Value": odd}]})
        got = said_by(w.record())
        assert got["PerGroup"][group]["Value"]["PerSet"] == {} and got["SearchString"] == "" and got["TrackedChallengeCriteria"] == [FIRST_ROW()]
        assert got["PerGroup"][group]["Value"]["Summary"]["Value"] == {"IsSelected": 1, "SelectedChallengeCriteria": 0, "SubpageIndex": 0.0}


def test_a_typed_text_has_its_number():
    from ds.world import producer
    with T.switches(**ON, **{M.SWITCH: "follow"}):
        w = open_window()
        for text in ("w", "wo", "wol", "wo"):
            w.click(SearchString=text)
            w.play(1.0)
            mine = {n: t for n, t in producer.ANNOUNCED.items() if n in M.TEXTS}
            assert list(mine.values()) == [text], "only the newest goes out with every message"
        assert M._texts["wo"] == min(mine)
        w.click(SearchString="")
        w.play(1.0)
        assert not [n for n in producer.ANNOUNCED if n in M.TEXTS]


def test_the_real_tellings():
    """The owner's private run 181617, when it is here: all it told in the window, in the order it came. One answer, not eighty."""
    import json
    path = os.path.join(os.environ.get("RUN_LOGS") or os.path.join(ROOT, "logs"), "respond-20261226-181617", "client_clicks.jsonl")
    if not os.path.exists(path):
        print("   (the run is not here: RUN_LOGS)")
        return
    numbers = lambda d: {int(k) if k.isdigit() else k: v for k, v in d.items()}  # noqa: E731
    with open(path, encoding="utf-8") as f:
        shots = [json.loads(line, object_hook=numbers) for line in f if L.STATE_NAME in line]
    with T.switches(**ON, **{M.SWITCH: "follow"}):
        w = open_window()
        answers = [s["Frame"]["Value"] for s in shots if L.feed(s)]
        print(f"   {len(shots)} messages with tellings, answered: {len(answers)}")
        assert len(shots) > 40 and len(answers) <= 10
        assert said_by(w.record())["PerGroup"]


def test_the_whole_server_sends_it_once():
    """L and J in the whole server: how often the body's scripts go out, over seconds, after a click on Summary and back on a tab."""
    import test_company_window as W
    with W.Company(9.0, **W.ON, **{M.SWITCH: "1"}) as g:
        rows, again = [], []
        parts = g._parts
        g._parts = lambda instances: rows.append(1) or parts(instances)
        for window, opens, feed in (("challenges_personal", lambda: g.s._command("/window challenges_personal"), L.feed), (C.WINDOW, g.j, C.feed)):
            opens()
            g.play(seconds=2.0)
            assert g.shown == [window]
            w = Window(lambda: g.body(L.PANEL)[L.PANEL_STATE], lambda shot: False)
            w.frame = 2000 if window == C.WINDOW else 1000

            def told():
                shot = {"Frame": {"Value": w.frame}, "Parameters": [{"Name": L.STATE_NAME, "Value": copy.deepcopy(w.state)}]}
                w.frame += 30
                return feed(shot)
            group = w.group
            group["PerSet"][group["SelectedSet"]] = {"Value": {"SelectedChallengeCriteria": FIRST_ROW()}}
            for summary in (None, True, False):
                if summary is not None:
                    group["Summary"]["Value"]["IsSelected"] = int(summary)
                rows.clear()
                assert told(), (window, summary, L.choice(), L._shown_group, M.words(), w.state)
                assert not told(), "the same again is no change"
                g.play(seconds=0.5)
                assert 1 <= len(rows) <= 2, len(rows)
                rows.clear()
                g.play(seconds=4.0)
                assert len(rows) <= 1, (len(rows), "nothing goes out again (1: the rest of the world may ask for it, as without the switch)")
                again.append(len(rows))
                one = said_by(g.body(L.PANEL)[L.PANEL_STATE])
                assert one["PerGroup"][w.state["SelectedGroup"]]["Value"]["Summary"]["Value"]["IsSelected"] == int(bool(summary)), (window, summary, L._now, L._now and L._now.__dict__.get("choice") and L._now.choice.now, one)
            g.s.panels._show(None)
            g.play(seconds=1.0)
        print("   the body's scripts in 4 s after each telling:", again)
        assert sum(again) <= 2
        g.fine()


if __name__ == "__main__":
    import logging
    logging.disable(logging.CRITICAL)
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not sys.argv[1:] or name in sys.argv[1:]):
            test()
            print("ok", name)
