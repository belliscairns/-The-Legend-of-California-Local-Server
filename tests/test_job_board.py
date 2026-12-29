"""The job board at every outpost (ds/world/job_board.py) and the game's job window at it (job_window.py), with the whole server and a
stand-in for the game. Standalone: python tests/test_job_board.py [part of a name]"""
import json
import math
import os
import subprocess
import sys

TREE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TREE)

from ds.world import events, hud_status, job_board as B, job_window as JW, producer, prompts, shop_pages, shop_window as W  # noqa: E402
from tests.test_everything import switches  # noqa: E402 - also sets the size of a message as run_everything.bat does
from tests.test_job_window import click_shot  # noqa: E402
from tests.test_move_player import up  # noqa: E402
from tests.test_rejoin import view_call  # noqa: E402
from tests.test_trade_play import F, Started  # noqa: E402

BASE = {**switches(), "ALTA_SPAWNS": "0", "ALTA_WILDLIFE": "0", "ALTA_ZONES": "1", "ALTA_BANDITS": "0", "ALTA_JOBS_SEED": "7",
        "ALTA_JOBS_TARGETS": "0", "ALTA_STAGECOACH": "0"}
BASE.pop("ALTA_SAVE", None)
ON = {**BASE, "ALTA_JOB_BOARDS": "1"}
WINDOW = {**ON, "ALTA_JOB_WINDOW": "accept"}


def is_there(g, at, seconds=0.5):
    g.game.call(*view_call(*up(at)))
    g.play(seconds=seconds)


def front(board, far=150.0):
    a = math.radians(board.yaw)
    return board.at[0] + far * math.cos(a), board.at[1] + far * math.sin(a), board.at[2] - 100.0


def go(g, kind="Outpost_General", seconds=2.0):
    """The player stands 1.5 m in front of this outpost's board and looks at it. -> the board"""
    w = g.server.world
    is_there(g, w.player.position, 0.5)
    board = next(b for b in w.job_boards.boards.values() if b.place.kind == kind)
    assert w.move_player(front(board))
    is_there(g, front(board), seconds)
    assert board.number in w.things, g.faults.lines
    return board


def press(g, board):
    """F through the server's own way for keys, with the look at the board."""
    s = g.server
    x, y = s.world.player.position[:2]
    yaw = math.degrees(math.atan2(board.at[1] - y, board.at[0] - x))
    s.commands.look(0.0, yaw)
    in_window = bool(s.panels.open)
    for keys in ([], [F], []):
        s.trade.feed_input(keys, yaw, in_window)
        s.progression.feed_input(keys, yaw, in_window)
    g.play(seconds=0.2)


def names(window):
    return [W.row_name(shown.row) for shown in window.rows]


def choose(g, text):
    """A right click on the row that begins so, as at a shopkeeper."""
    window = W.current(g.server.trade)
    g.play(seconds=1.0)
    n = next(k for k, name in enumerate(names(window)) if name.startswith(text))
    for click in (W.LEFT_CLICK, W.RIGHT_CLICK):
        window.click(3, W._parts["rows"][n], W.R_ROW, click)


def job_things(world):
    return sorted(n for n, t in world.things.items() if t.key.startswith("job_") and t.key != "job_board")


def clean(g):
    bad = [x for x in g.faults.lines if any(w in x for w in ("BOARD", "JOB", "SHOP", "failed", "ON SCREEN"))]
    assert not bad, bad


def first_visit(**env):
    """test_world_start._first_visit_bytes with everything of the start file on: (packets, a number for their bytes, one for the things).
    In a process of its own, with the clock of the wall standing and the weather's seed given, or two visits are never alike."""
    code = ("import json, sys, time; sys.path.insert(0, '.'); time.time = lambda: 1.7e9\n"
            "import tests.test_world_start as T\nT._first_visit_main(sys.argv[1])")
    env = {**{k: v for k, v in switches().items() if k not in ("ALTA_SAVE", "ALTA_JOIN_FADE")}, "ALTA_WEATHER_SEED": "3", **env}
    out = subprocess.run([sys.executable, "-c", code, json.dumps([False, env])], capture_output=True, text=True, timeout=110,
                         cwd=TREE, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "PYTHONHASHSEED": "0"})
    assert out.returncode == 0, out.stderr[-1500:]
    return tuple(out.stdout.split()[-3:])


def test_off_the_same_bytes():
    """Every packet of a first visit: the same with the switch off as without it, and the same with the game's window switched on as
    long as nobody presses F at a giver. (Compared with the tree before job_board.py by hand on 25 December 2026: the same.)"""
    off = first_visit()
    assert int(off[0]) > 200
    assert first_visit(ALTA_JOB_BOARDS="0") == off
    assert first_visit(ALTA_JOB_WINDOW="accept") == off, "nothing of the window goes out before it is opened"


def test_a_board_at_every_outpost():
    with Started(**ON) as g:
        s, w = g.server, g.server.world
        boards = w.job_boards.boards
        places = w.outposts.outposts()
        assert len(boards) == sum(p.kind != "Outpost_Fishing" for p in places) == 37, len(boards)
        assert w.outposts.source == "read"
        for b in boards.values():
            x, y, z, yaw = w.outposts.kinds[b.place.kind]["stands"]["job_board"]["at"]
            assert abs(math.dist(b.at[:2], b.place.at[:2]) - math.hypot(x, y)) < 1 and abs(b.at[2] - b.place.at[2] - z) < 1
        near = [b for b in boards.values() if math.dist(b.at[:2], w.player.position[:2]) <= B.SHOW]
        g.play(seconds=1.0)
        assert [t.key for t in w.things.values()].count("job_board") == len(near), "only what is near stands in the world"
        for kind in sorted({b.place.kind for b in boards.values()}):
            b = go(g, kind)
            assert s.jobs.near() == b.number and prompts.shown(w, b.number).kind == "board", kind
            s.trade.yaw = (b.yaw + 180 + 180) % 360 - 180
            assert s.trade.shops.near() is None, (kind, "no shopkeeper takes the key in front of the board")
            assert sum(t.key == "job_board" for t in w.things.values()) == sum(o.number is not None for o in boards.values())
        from ds.world.jobs import board_spawn
        print(f"   (a board in the world: {w.bits_of(board_spawn(b.at, b.yaw))} bits)")
        gone = b.number
        w.player.position = (b.at[0] + 2 * B.HIDE, *b.at[1:])
        w.job_boards.step(w.clock, *w.player.position[:2])
        assert b.number is None and gone not in w.things and gone not in s.jobs.boards
        clean(g)


def test_the_page():
    """Without the game's window: F, the list of the jobs, one is read, taken, and given up."""
    with Started(**ON) as g:
        s, w = g.server, g.server.world
        board, told = go(g), []
        s.jobs.rest_until, s.jobs.current = 0, None
        listen = lambda what, facts: told.append(facts["state"])  # noqa: E731
        events.listen(listen, "job")
        press(g, board)
        window = W.current(s.trade)
        assert window.open and window.page.title() == "Jobs", (g.faults.lines, list(s.panels.chat.lines))
        offers = s.jobs.offered(*window.page.giver())
        assert len(offers) == 3 and len(window.rows) == 3 and not any("shop" in n for n in names(window)), names(window)
        press(g, board)
        assert window.open, "the key again does nothing"
        choose(g, offers[1].title[:12])
        assert window.page.title() == offers[1].title and names(window)[0] == "Take this job", names(window)
        choose(g, "Take this job")
        assert s.jobs.current is offers[1] and told == ["taken"]
        assert any("New job accepted!" in t for t in hud_status._numbers), "the HUD says it: the chat is off for the owner"
        g.play(seconds=1.0)
        assert [n for n in names(window) if n.startswith("Give this job up")], names(window)
        choose(g, "Give this job up")
        choose(g, "Yes, give")
        assert s.jobs.current is None and told == ["taken", "abandoned"] and window.page.title() == "Jobs"
        s.panels._show(None)
        g.play(seconds=0.4)
        # walking away closes it, and far from the board F says nothing of it
        press(g, board)
        assert window.open
        at = w.player.position
        w.player.position = (at[0] + 1_500, *at[1:])
        g.play(seconds=1.0)
        assert not s.panels.open
        w.player.position = at
        g.say("/kill")
        press(g, board)
        assert not s.panels.open, "who is down opens nothing"
        clean(g)


def opened(g, board):
    """F at the board, and the game's window is there."""
    press(g, board)
    g.play(seconds=2.0)
    assert g.server.panels.open == JW.NAME and JW._now.is_open() and JW.MAIN in JW._parts, (JW._now.stage, g.faults.lines)
    return JW._now


def click(g, instance, node, event):
    JW.feed(click_shot(instance, node, event))
    g.play(seconds=0.2)


def test_the_window_accept_done_paid():
    with Started(**WINDOW) as g:
        s, w = g.server, g.server.world
        before = set(producer.ANNOUNCED)
        board = go(g)
        assert not JW._parts and not job_things(w) and not {n for n in producer.ANNOUNCED if 26500 <= n < 26600}, "nothing before F"
        t = opened(g, board)
        offers = [o.job for o in t.offers]
        assert len(offers) == 3 and t.giver == board.number and len(job_things(w)) == 3
        assert not W.current(s.trade).open, "the page stays away"
        click(g, JW._parts["rows"][0][1], JW.R_ROW, JW.CLICKED)
        assert t.chosen_offer().job is offers[1]
        click(g, JW._parts[JW.MAIN], JW.M_PANEL, JW.ACCEPT)
        job = s.jobs.current
        assert job is offers[1] and s.panels.open is None and not JW._parts
        g.play(seconds=2.0)
        assert not job_things(w) and {n for n in producer.ANNOUNCED if 26500 <= n < 26600} <= before, "the offers are gone"
        # with a job running the button asks first: nothing is given up at one click, and no other window comes
        t = opened(g, board)
        window, line = W.current(s.trade), t.server
        assert line is s
        click(g, JW._parts["rows"][0][0], JW.R_ROW, JW.CLICKED)
        click(g, JW._parts[JW.MAIN], JW.M_PANEL, JW.ACCEPT)
        assert s.jobs.current is job and s.panels.open == JW.NAME and not window.open
        s.panels._show(None)
        g.play(seconds=1.5)
        # the job runs; the last kill ends it and the pay is one letter
        letters, zones = len(s.mail.letters), s.jobs.zones()
        x, y = job.middle[:2]
        spot = next((x + a * 5_000, y + b * 5_000, 0.0) for a in range(-40, 41) for b in range(-40, 41)
                    if job.area is None or zones.at(x + a * 5_000, y + b * 5_000) == job.area)
        who = {"Outlander": "bandit_bow", "Critter": "doe"}[job.target]
        for _ in range(job.count + 2):
            events.tell("kill", who=who, kind="person" if job.target == "Outlander" else "animal", weapon="", head=False, tier=1, place=spot)
        assert s.jobs.current is None and s.jobs.resting()
        assert len(s.mail.letters) == letters + 1, "paid once, though two more fell"
        assert any("Job done" in t for t in hud_status._numbers)
        # a day of rest: the window has the jobs that are left, and takes none
        opened(g, board)
        assert not window.open and all(o.job.id != job.id for o in JW._now.offers)
        click(g, JW._parts[JW.MAIN], JW.M_PANEL, JW.ACCEPT)
        assert s.jobs.current is None and s.panels.open == JW.NAME
        clean(g)


def test_the_real_key_and_the_shopkeeper():
    """F in an input of the game. The board of the game's data looks north, the stand-in looks east: so one is put up that looks west."""
    with Started(**{**WINDOW, "ALTA_SPAWNS": "vendor_outpost+@650,2000,0"}) as g:
        s, w = g.server, g.server.world
        s.jobs.rest_until, s.jobs.current = 0, None
        is_there(g, w.player.position, 1.0)
        x, y, z = w.player.position
        number = s.jobs.add_board((x + 180.0, y, z + 100.0), 180.0)
        g.play(seconds=1.0)
        g.play(F, seconds=0.15), g.play(seconds=2.0)
        assert s.panels.open == JW.NAME and JW._now.giver == number, (s.trade.yaw, g.faults.lines)
        assert g.say("/job close") == "The job window is closed." and s.panels.open is None
        g.play(seconds=1.5)
        w.remove_thing(number)
        keeper = next(n for n in w.things if s.trade.shops.keeper(n) is not None)
        kx, ky, kz = w.things[keeper].place
        assert w.move_player((kx - 180.0, ky, kz))
        is_there(g, (kx - 180.0, ky, kz), 1.0)
        g.play(F, seconds=0.15), g.play(seconds=2.0)
        assert s.panels.open != JW.NAME and W.current(s.trade).open and JW._now.stage == "closed", "F at a shopkeeper is the shop"
        clean(g)


def test_little_room_is_never_the_shop():
    """Bug 42, run 20261226-232043: 9,054 bits were free, and the shop's window came with the jobs as its goods."""
    look = {**WINDOW, "ALTA_JOB_WINDOW": "real,track", "ALTA_JOB_PLACE": "1", "ALTA_WINDOW_PAGES": "1", "ALTA_SHOP_WINDOW": "sell"}
    for spare, jobs in ((9_054, 2), (5_000, 1), (4_000, 0), (300, None)):
        with Started(**look) as g:
            s, w = g.server, g.server.world
            board, window = go(g), W.current(g.server.trade)
            s.jobs.rest_until, s.jobs.current = 0, None
            s.jobs.offers.clear()
            room = w.room_bits
            w.room_bits = w.used_bits(wild=False) + spare
            press(g, board)
            g.play(seconds=5.0)
            assert not window.open and window.page is None, "never the shop's window"
            if jobs is None:
                assert s.panels.open is None and JW._now.stage == "closed" and not job_things(w)
            else:
                assert JW.NAME in s.panels.shown and len(JW._now.listed()) >= jobs, (
                    spare, len(JW._now.listed()), JW._now.less, JW._now.stage, s.panels.shown, w.room_bits - w.used_bits(wild=False))
                w.room_bits += room
                g.play(seconds=6.0)
                assert len(JW._now.listed()) == 3 and not JW._now.missing, "the others come when there is room"
            clean(g)


def test_f_pressed_again():
    """Bug 42 once more: a second F while the window was on its way, or right after it was closed, still brought the shop's window."""
    def shut(g):
        window = W.current(g.server.trade)
        assert not window.open and window.page is None, "never the shop's window"
    def fresh(g):
        g.server.jobs.rest_until, g.server.jobs.current = 0, None
        g.server.jobs.offers.clear()
    for words, spare in (("real,track", None), ("real,track", 9_054), ("window", None)):
        with Started(**{**WINDOW, "ALTA_JOB_WINDOW": words, "ALTA_WINDOW_PAGES": "1", "ALTA_SHOP_WINDOW": "sell"}) as g:
            s, w = g.server, g.server.world
            board, t = go(g), JW._now
            fresh(g)
            room = w.room_bits
            for wait in (0.1, 0.5, 0.8):                 # press() itself takes 0.2 s
                if spare:
                    w.room_bits = w.used_bits(wild=False) + spare
                press(g, board)
                g.play(seconds=wait)
                early = t.stage == "coming"
                press(g, board)
                shut(g)
                g.play(seconds=3.0)
                shut(g)
                assert s.panels.open == JW.NAME and t.is_open(), (words, spare, wait, t.stage, s.panels.shown)
                assert early or wait > 0.1 or words == "window", "the second F came while the window was on its way"
                s.panels._show(None)
                press(g, board)                          # at once: the window before is not even tidied up
                shut(g)
                g.play(seconds=4.0)
                shut(g)
                assert s.panels.open == JW.NAME and t.is_open(), "it opens again by itself"
                s.panels._show(None)
                w.room_bits = room
                g.play(seconds=2.0)
                assert not job_things(w) and not JW._parts and s.panels.open is None
            clean(g)
    with Started(**WINDOW) as g:                         # a fault of the window: the list in the chat, not another window
        board, said = go(g), []
        fresh(g)
        g.server.jobs.say = said.append

        def fault(*_):
            raise RuntimeError("a fault")
        JW._now.open_window = fault
        press(g, board)
        shut(g)
        assert g.server.panels.open is None and said and said[-1] == g.server.jobs.listing()


def test_the_jobs_go_last():
    """More room never brings fewer jobs: the map goes first, then the counter rows, then the tiles (job_window.LESS). With ALTA_WORLD_SHARE
    the things behind the tiles took twice what was reckoned, and a job had to stay out for them."""
    look = {**WINDOW, "ALTA_JOB_WINDOW": "real,track", "ALTA_JOB_PLACE": "1", "ALTA_WORLD_SHARE": "1"}
    with Started(**look) as g:
        s, w = g.server, g.server.world
        board, t = go(g), JW._now
        s.jobs.rest_until, s.jobs.current = 0, None
        s.jobs.offers.clear()
        room, before = w.room_bits, None

        def free():
            return w.room_bits - w.used_bits(wild=False)
        a = free()
        w.room_bits -= 1_000
        times = (a - free()) / 1_000                     # what one bit off the room really takes
        w.room_bits += 1_000
        for spare in range(12_000, 24_000, 1_000):
            w.room_bits = room
            w.room_bits -= math.ceil((free() - spare) / times)
            assert abs(free() - spare) < 2
            press(g, board)
            g.play(seconds=2.5)
            assert t.is_open() and len(t.listed()) == 3 and not t.missing, (spare, len(t.listed()), sorted(t.less))
            assert before is None or t.less <= before, "more room: more of the look"
            before = t.less
            s.panels._show(None)
            w.room_bits = room
            g.play(seconds=3.0)
        assert not before, "and at the end all of it"
        clean(g)


def test_jobs_here_at_a_shopkeeper():
    """The row in the shop (its tab Repair) opens the game's own window too."""
    with Started(**{**WINDOW, "ALTA_SPAWNS": "vendor_outpost+@180,0,0,180"}) as g:
        s = g.server
        s.jobs.rest_until, s.jobs.current = 0, None
        g.play(seconds=2.0)
        keeper = next(n for n in s.world.things if s.trade.shops.keeper(n) is not None)
        window = W.current(s.trade)
        window.show(keeper)
        line, = [row for row in shop_pages.shop_lines(window) if row.name == "Jobs here >"]
        line.go()
        assert not window.open
        g.play(seconds=2.5)
        assert s.panels.open == JW.NAME and JW._now.giver == keeper and JW._now.listed()
        click(g, JW._parts[JW.MAIN], JW.M_PANEL, JW.ACCEPT)
        assert s.jobs.current is not None
        g.play(seconds=1.5)
        window.show(keeper)
        next(row for row in shop_pages.shop_lines(window) if row.name == "Give up your job >").go()
        choose(g, "Yes, give")
        assert s.jobs.current is None and window.open and window.page is None
        clean(g)


def test_the_games_own_question():
    """ALTA_JOB_ASK=1: Accept with a job running brings the game's dialog; Yes takes the new job, No leaves all as it is."""
    from ds.world import ask_window as Q
    with Started(**WINDOW, ALTA_JOB_ASK="1") as g:
        s = g.server
        s.jobs.rest_until, s.jobs.current = 0, None
        s.jobs.offers.clear()
        board = go(g)
        t = opened(g, board)
        first = t.chosen_offer().job
        click(g, JW._parts[JW.MAIN], JW.M_PANEL, JW.ACCEPT)
        assert s.jobs.current is first
        g.play(seconds=1.5)
        for answer in (Q.CANCELLED, Q.OK):
            opened(g, board)
            click(g, JW._parts["rows"][0][1], JW.R_ROW, JW.CLICKED)
            other = JW._now.chosen_offer().job
            click(g, JW._parts[JW.MAIN], JW.M_PANEL, JW.ACCEPT)
            assert s.jobs.current is first is not other and Q.current().question == Q.GIVE_UP_JOB
            rows = {row[1]: row for row in Q.with_parts(JW.with_parts([(1, JW.HUD, {})], 3), 3)}
            assert rows[Q.ASK][2]["parent"] == rows[JW.MAIN][0] and rows[JW.MAIN][2]["branch_value"] & 0b11 == 0b11
            assert Q.feed_click(s.body_entity_id, Q.BOX_AT, Q.BOX_STATE, answer)
            assert s.jobs.current is (other if answer == Q.OK else first) and (s.panels.open == JW.NAME) == (answer != Q.OK)
            g.play(seconds=0.5), s.panels._show(None), g.play(seconds=1.5)
        clean(g)


def test_closing_it():
    with Started(**WINDOW) as g:
        s, w = g.server, g.server.world
        board = go(g)
        s.jobs.rest_until, s.jobs.current = 0, None      # the character of the test before is kept in this process
        # X, walking away, death
        t = opened(g, board)
        click(g, JW._parts[JW.PART], JW.P_FRAME, JW.X_BUTTON)
        assert s.panels.open is None and t.stage == "closed"
        g.play(seconds=1.5)
        assert not job_things(w)
        opened(g, board)
        at = w.player.position
        w.player.position = (at[0] + 1_500, *at[1:])
        g.play(seconds=2.0)
        assert s.panels.open is None and not job_things(w) and not JW._parts
        w.player.position = at
        opened(g, board)
        s.panels._show("inventory")                      # another window takes its place
        g.play(seconds=2.0)
        assert s.panels.open == "inventory" and not job_things(w) and not JW._parts
        s.panels._show(None)
        opened(g, board)
        g.say("/kill", 2.0)
        assert s.panels.open != JW.NAME and not job_things(w)
        press(g, board)
        assert s.panels.open != JW.NAME
        clean(g)


def test_rejoin_and_restart():
    """Out of the game with the window open and with a job; the same server, a kept world, and a server started again."""
    from tests.test_persistence import Clock, One
    from tests.test_world_start import KEPT
    more = {k: v for k, v in WINDOW.items() if k not in ("ALTA_SAVE", "ALTA_JOIN_FADE")}
    kept = dict(os.environ)

    def stand(v):
        v.play(v.world.player.position, 1.0)
        board = next(b for b in v.world.job_boards.boards.values() if b.place.kind == "Outpost_General")
        assert v.world.move_player(front(board))
        v.play(front(board), 3.0)
        assert board.number in v.world.things
        return board

    def f(v, board):
        x, y = v.world.player.position[:2]
        yaw = math.degrees(math.atan2(board.at[1] - y, board.at[0] - x))
        for keys in ([], [F], []):
            v.s.trade.feed_input(keys, yaw, False)
            v.s.progression.feed_input(keys, yaw, False)
        v.play(None, 2.5)
        assert v.s.panels.open == JW.NAME, (JW._now.stage, v.s.panels.open)

    def once(v):
        boards = [n for n, t in v.world.things.items() if t.key == "job_board"]
        assert len(boards) == len(set(boards)) == sum(b.number is not None for b in v.world.job_boards.boards.values())
        assert set(boards) == v.s.jobs.boards & set(v.world.things), "each is known as a giver"
        assert not JW._parts and v.s.panels.open is None
    try:
        for name, again, extra in (("plain", False, {"ALTA_WORLD_START": "0"}), ("world", False, KEPT), ("restart", True, {})):
            with Clock() as clock:
                v = One(f"board_{name}", clock, **{**more, **extra}).join()
                board = stand(v)
                f(v, board)
                assert len(job_things(v.world)) == 3
                v.leave()                                # the window is open
                if name == "world":                      # it goes on with nobody in: nothing of the window stays in it
                    assert not job_things(v.world) and JW._now.stage == "closed"
                v = One(f"board_{name}", clock, **{**more, **extra}) if again else v
                v.join(front(board), 4.0)
                once(v)
                assert not job_things(v.world) and not [n for n in producer.ANNOUNCED if 26500 <= n < 26600], "no offer is left over"
                board = stand(v)
                f(v, board)
                offers = [o.job for o in JW._now.offers]
                assert JW.feed(click_shot(JW._parts[JW.MAIN], JW.M_PANEL, JW.ACCEPT)) and v.s.jobs.current is offers[0]
                v.play(None, 2.0)
                v.leave()
                v = One(f"board_{name}", clock, **{**more, **extra}) if again else v
                v.join(front(board), 4.0)
                once(v)
                assert v.s.jobs.current is not None and v.s.jobs.current.title == offers[0].title, "the job is kept"
                f(v, stand(v))
                v.leave()
    finally:
        os.environ.clear()
        os.environ.update(kept)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (len(sys.argv) < 2 or sys.argv[1] in name):
            test()
            print("ok", name)
