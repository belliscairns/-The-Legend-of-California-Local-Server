"""The treasure of a settlement (ds/world/treasure.py): played through in the whole server with the settings of run_everything.bat,
a refusal, a rejoin, the save file over a new start, and the switches off (the same bytes as the tree this copy began from).
No port is opened and no game is started. Standalone: python tests/test_treasure.py [part of a name]"""
import logging
import math
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ds.world import events, producer, red_message, sound, spawns, town_chests as C, treasure as T  # noqa: E402
from ds.unreal.bitio import BitReader  # noqa: E402
from tests.test_camps import clear, go, started as _started  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

ALL = {T.FIRST: "1", T.QUIET: "now", T.ALERT: "1", T.COUNT: "1"}      # QUIET has two steps: "now" is both of them
# few settings and every dice seeded: two runs send the same bytes (with all of run_everything.bat the wild animals differ)
SMALL = {"ALTA_OUTPOSTS": "1", "ALTA_TOWN_CHESTS": "1", "ALTA_CHALLENGES": "1", "ALTA_SPAWNS": "0", "ALTA_WILDLIFE": "0",
         "ALTA_TOWNSFOLK": "1", "ALTA_LOOT_SEED": "4", "ALTA_SOUNDS": "1", "ALTA_PROMPTS": "1", "ALTA_RED_MESSAGES": "1",
         "ALTA_RED_LINE": "own", "ALTA_HUD_STATUS": "banner", "ALTA_LOOT_WINDOW": "all", "ALTA_LOOT_SOUNDS": "1",
         "ALTA_SHOP_WINDOW": "buy", "ALTA_WINDOW_PAGES": "1", "ALTA_CHESTS_SHOWN": "12"}
MINE = range(22400, 22500)
OWN = (T.COUNT, T.QUIET, T.ALERT, T.FIRST)
SEEN = {T.COUNT: "1", T.QUIET: "now", T.ALERT: "1", T.FIRST: "1"}        # run_everything.bat since 25 December (note 17's runs)


def started(**more):
    """tests/test_camps.started, the whole server with the start file's settings, without this file's own switches unless `more`
    names them: the start file sets all four itself now, so "off" is no longer the start file as it stands."""
    more.setdefault("ALTA_LOOT_WINDOW", "all")           # a chest is looked into, not emptied at once: these tests ask what it holds
    g = _started(**more)
    for name in OWN:
        if name not in more:
            g.extra.pop(name, None)
    return g


def clean():
    """What a test before left in the modules: a number keeps its text for as long as a server runs."""
    for number in [n for n in producer.ANNOUNCED if n in MINE]:
        del producer.ANNOUNCED[number]
    for text in [t for t, n in red_message._numbers.items() if n in MINE]:
        del red_message._numbers[text]
    sound.MORE.pop(T.ALERT_SOUND, None)


def stronghold(g, size="small", tier=1):
    chests = g.server.world.town_chests
    return next(p for p in chests.places if chests.size[p.kind] == size and p.tier == tier)


def at_chest(g, place, sort="main", seconds=1.5):
    """The spot of this sort, with the player beside it."""
    w = g.server.world
    w.health.current = 100.0
    w.player_moved(tuple(place.at))
    g.play(seconds=4.0)
    spot = next(s for s in w.town_chests.spots[place.key] if s.sort == sort)
    w.player_moved((spot.at[0] + 180.0, spot.at[1], spot.at[2]))
    g.play(seconds=seconds)
    assert spot.number is not None, f"the {sort} chest of {place.name} is not in the game"
    return spot


def told(g, number):
    """What the game is told of the variables of 2405 on this chest."""
    rows = g.server.world.things[number].entity.ds_instances
    return next(row["state"].get("var_values") for row in rows if row["script"] == T.SCRIPT)


def lines(g):
    return [x.text for x in red_message._now.lines]


class Written:
    """What goes through spawns.encode_ds_data of script 2405 while this stands: the try-outs and the messages alike."""

    def __enter__(self):
        self.real, self.values = spawns.encode_ds_data, []

        def spy(instances, *a, **k):
            for inst in instances:
                if inst.get("script") == T.SCRIPT:
                    self.values.append((inst.get("state") or {}).get("var_values"))
            return self.real(instances, *a, **k)
        spawns.encode_ds_data = spy
        return self.values

    def __exit__(self, *exc):
        spawns.encode_ds_data = self.real


class Lines(logging.Handler):
    """The server's own log lines with [TREASURE] in them."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.lines = []

    def emit(self, record):
        if "[TREASURE]" in record.getMessage():
            self.lines.append(record.getMessage())

    def __enter__(self):
        self.level_before = logging.getLogger("ds").level
        logging.getLogger("ds").addHandler(self)
        logging.getLogger("ds").setLevel(logging.INFO)
        return self.lines

    def __exit__(self, *exc):
        logging.getLogger("ds").removeHandler(self)
        logging.getLogger("ds").setLevel(self.level_before)


def counted(entity):
    """How often its script data went out from now on."""
    real, sent = entity.ds_data, []

    def ds_data(frame):
        out = real(frame)
        if out is not None:
            sent.append(out.num_bits)
        return out
    entity.ds_data = ds_data
    return sent


# --- off ---------------------------------------------------------------------------------------------------------------
def test_off_nothing_is_there():
    clean()
    with started() as g:
        s, chests = g.server, g.server.world.town_chests
        assert getattr(chests, "treasure", None) is None
        assert not any(getattr(row[0], "__self__", None).__class__ is T.Treasure for row in events._listeners)
        spot = at_chest(g, stronghold(g))
        assert T.reach(spot) == 0.0 and T.lead(spot) == 0.0
        assert told(g, spot.number) is None
        assert "of its guards first" in spot.box.locked()
        s.loot.open(spot.number)
        g.play(seconds=0.5)
        assert lines(g) == ["Locked: defeat its guards first"], lines(g)
        clear(g, stronghold(g))
        s.loot.open(spot.number)
        g.play(seconds=1.0)
        assert spot.box.holds and told(g, spot.number) is None, "an opened chest is told as before"
        assert not any(n in MINE for n in producer.ANNOUNCED) and T.ALERT_SOUND not in sound.MORE
        assert not any(n in MINE for n in red_message._numbers.values())
        assert not s.world_errors and not g.faults.lines, g.faults.lines


SCENARIO = r'''
import hashlib, random, sys
random.seed(5)
from tests.test_trade_play import Started
from tests.test_camps import clear
if "stub" in sys.argv:                                   # as if ds/world/treasure.py were not there at all
    from ds.world import treasure
    treasure.reach = treasure.lead = lambda spot: 0.0
    treasure.shown = lambda *a: None
    treasure.join = lambda *a: None
with Started(**SETTINGS) as g:
    random.seed(5)
    s, w = g.server, g.server.world
    chests = w.town_chests
    place = next(p for p in chests.places if chests.size[p.kind] == "small" and p.tier == 1)
    w.player_moved(tuple(place.at)); g.play(seconds=4.0)
    spot = next(x for x in chests.spots[place.key] if x.sort == "main")
    w.player_moved((spot.at[0] + 180.0, spot.at[1], spot.at[2])); g.play(seconds=1.5)
    s.loot.open(spot.number); g.play(seconds=0.5)                       # refused: its guards stand
    killed = clear(g, place)
    s.loot.open(spot.number); g.play(seconds=1.0)                       # its window
    if "short" not in sys.argv:                                         # "short": the run ends with the opening
        w.player_moved((place.at[0] + 30000.0, place.at[1], place.at[2])); g.play(seconds=1.0)
        w.player_moved(tuple(place.at)); g.play(seconds=2.0)            # back: the same chest, with what was left in it
    sent = s.transport.sent
    assert killed >= 3 and spot.box is not None and spot.box.holds and s.loot.window is not None and not g.faults.lines
    print("BYTES", hashlib.sha256(b"".join(d for d, _ in sent)).hexdigest(), len(sent), sum(len(d) for d, _ in sent))
'''


def _bytes_of(root: Path, *words, **more) -> tuple:
    """The scenario in a process of its own, with the tree `root`. -> (hash of every datagram, how many, bytes)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}
    env.update(PYTHONPATH=str(root), PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", ALTA_WORLD_PACKETS="24")
    code = f"import sys\nsys.argv += {list(words)!r}\nSETTINGS = {dict(SMALL, **more)!r}\n" + SCENARIO
    done = subprocess.run([sys.executable, "-c", code], cwd=str(root), env=env, capture_output=True, text=True, timeout=90)
    row = next((line.split()[1:] for line in done.stdout.splitlines() if line.startswith("BYTES")), None)
    assert row, (done.stdout[-600:], done.stderr[-1200:])
    return row[0], int(row[1]), int(row[2])


def test_off_the_same_bytes_as_before():
    """A refusal, the guards shot, the window, away and back: every datagram is what it is without this module, and what the
    tree this copy began from sends (emulator_out/swarm12/base; where that folder is not there, only the first is compared)."""
    off = _bytes_of(ROOT)
    assert off == _bytes_of(ROOT, "stub"), "the hooks of treasure.py change something while its switches are off"
    assert off == _bytes_of(ROOT, **{T.FIRST: "0", T.QUIET: "0", T.ALERT: "0", T.COUNT: "0"}), "0 is not off"
    base = ROOT.parents[1] / "base"
    if (base / "ds").is_dir() and (base / "tests").is_dir():
        assert off == _bytes_of(base), "not the bytes of the tree this copy began from"
        print("    the same as base:", off)
    else:
        print("    no base tree here: compared with the module switched out only", off)
    on = _bytes_of(ROOT, **ALL)
    assert on != off and on[2] > off[2], "with the switches on something more is sent"
    print("    on:", on)


def test_quiet_1_sends_nothing_new_until_the_chest_comes_again():
    """The two steps of ALTA_TREASURE_QUIET apart, in bytes. =1: up to and with the opening every datagram is what it is with
    the switch off; only the chest that comes again differs. =now: the opening itself differs."""
    off, one, now = (_bytes_of(ROOT, "short", **{T.QUIET: word}) for word in ("0", "1", "now"))
    assert one == off, "ALTA_TREASURE_QUIET=1 sends something at the opening"
    assert now != off and now[1] >= off[1] and now[2] > off[2], "ALTA_TREASURE_QUIET=now sends nothing at the opening"
    back_off, back_one = _bytes_of(ROOT), _bytes_of(ROOT, **{T.QUIET: "1"})
    assert back_one != back_off and back_one[1] == back_off[1], "=1: the chest that comes again has the variable, no datagram more"
    print(f"    to the opening: off {off[2]} bytes, =1 the same, =now {now[2]}; away and back: off {back_off[2]}, =1 {back_one[2]}")


# --- FIRST ---------------------------------------------------------------------------------------------------------------
def crowded(chests, place):
    """A point 45 m from the Stronghold Chest with as many other chests nearer as can be. -> (the chest's spot, how many, point)."""
    spots = chests.spots[place.key]
    main = next(s for s in spots if s.sort == "main")
    best = (-1, None)
    for degrees in range(0, 360, 10):
        at = (main.at[0] + 4500.0 * math.cos(math.radians(degrees)), main.at[1] + 4500.0 * math.sin(math.radians(degrees)), main.at[2])
        nearer = sum(1 for s in spots if s is not main and math.dist(s.at, at) < 3900.0)
        best = max(best, (nearer, at))
    return main, best[0], best[1]


def test_the_treasure_comes_first_and_from_farther():
    seen = {}
    for word in ("", "1", "80"):
        with Started(**SMALL, **({T.FIRST: word} if word else {})) as g:
            w = g.server.world
            chests, place = w.town_chests, stronghold(g, "medium", 2)
            w.player_moved(tuple(place.at))
            g.play(seconds=4.0)
            main, nearer, point = crowded(chests, place)
            assert nearer >= 12, "this place has no crowded corner: take another one"
            w.player_moved(point)
            g.play(seconds=4.0)
            assert w.things[main.number].place == main.at if word else main.number is None
            shown = [s for s in chests.spots[place.key] if s.number is not None]
            assert len(shown) <= 12 and w.used_bits() <= w.room_bits
            rows = [main.number is not None]
            for far in (12000.0, 9000.0, 7000.0, 11000.0, 12000.0):      # comes at 100 m (80 m), goes after 115 m (95 m)
                w.player_moved((main.at[0] + far, main.at[1], main.at[2]))
                g.play(seconds=2.0)
                rows.append(main.number is not None)
            seen[word] = rows
            assert not g.server.world_errors and not g.faults.lines, g.faults.lines
    #                   45 m,  120 m, 90 m,  70 m,  110 m, 120 m
    assert seen[""] == [False, False, False, False, False, False], ("without the switch twelve nearer chests keep it out", seen)
    assert seen["1"] == [True, False, True, True, True, False], seen
    assert seen["80"] == [True, False, False, True, False, False], seen
    for word, most in (("1", 5000.0), ("on", 5000.0), ("80", 3000.0), ("51", 100.0), ("100", 5000.0), ("0", 0.0), ("", 0.0),
                       ("50", 0.0), ("101", 0.0), ("far", 0.0)):
        os.environ[T.FIRST] = word
        try:
            main = C.Spot("main", "main", C.MAIN, (0.0, 0.0, 0.0), 0.0, once=True)
            other = C.Spot("generic:1", "generic", None, (0.0, 0.0, 0.0), 0.0)
            assert T.reach(main) == most and T.reach(C.Spot("stash", "stash", C.STASH, (0.0, 0.0, 0.0), 0.0, once=True)) == most
            assert T.lead(main) == (T.LEAD if most else 0.0) and T.reach(other) == 0.0 and T.lead(other) == 0.0
        finally:
            del os.environ[T.FIRST]
    # it never reaches farther than the place itself is looked at (town_chests.step leaves a place out beyond this), for a
    # chest that lies within the place's radius; where the chests really lie is the next test
    for size, radius in C.RADIUS.items():
        assert C.SHOW + T.REACH + radius <= C.HIDE + 1.5 * radius + 3_000.0, size


def test_first_reaches_no_farther_than_its_place_is_looked_at():
    """Every stash and Stronghold Chest where it really stands. Not every one lies within the radius of its place: five
    stashes lie up to 24.6 m from a centre whose radius is 20 m (MEASURED by the checker). The full reach still fits, the
    narrowest by 0.4 m: there the stash goes 0.4 m after it came, not 15 m. A longer REACH must fail here."""
    with Started(**SMALL) as g:
        chests, rows = g.server.world.town_chests, []
        for place in chests.places:
            size = chests.size[place.kind]
            gate = C.HIDE + 1.5 * C.RADIUS[size] + 3_000.0           # town_chests.step: beyond it the place is not looked at
            for spot in chests.filled(place):
                if spot.sort in T.SORTS:
                    off = math.dist(spot.at[:2], place.at[:2])
                    rows.append((gate - (off + C.SHOW + T.REACH), off - C.RADIUS[size], place.name, spot.sort))
        rows.sort()
        outside = [row for row in rows if row[1] > 0.0]
        assert len(rows) > 300 and rows[0][0] >= 0.0, rows[:3]
        assert rows[0][0] < 100.0 and outside, "the narrowest is narrow: this test must be looked at when a number changes"
        print(f"    {len(rows)} stashes and Stronghold Chests; {len(outside)} lie outside the radius of their place, the "
              f"farthest by {max(row[1] for row in outside) / 100.0:.1f} m; the narrowest: the {rows[0][3]} of {rows[0][2]} "
              f"with {rows[0][0] / 100.0:.1f} m to spare")


def test_the_hidden_runs_say_what_the_note_says():
    """The hidden runs 2, 3 and 4 of the note, played here with the settings of run_everything.bat (ALTA_DISCOVER=1 gives the
    places the game's own names): the very lines of the server's log that the note tells the main session to look for."""
    import re
    from tests.test_camps import LAND
    clean()
    with Lines() as said, started(**dict(ALL, **{T.QUIET: "1"})) as g:
        s, w = g.server, g.server.world
        chests = w.town_chests
        assert "[TREASURE] on: an opened chest comes back silent; the unlock sound; the count on the HUD" in said, said
        g.play(seconds=5.0)                              # the default start: a stash is within the reach of FIRST at once
        assert math.dist(w.player.position, w.start_place()) < 100.0
        assert any(re.fullmatch(r"\[TREASURE\] the Hideout Stash of S\.S\. Pyrrhic Victory is in the game, 92 m away "
                                r"\(entity \d+\)", line) for line in said), said
        # run 2: /tp -277770 -131069
        go(g, -277770.0, -131069.0, 5.0)
        assert any(re.fullmatch(r"\[TREASURE\] the Stronghold Chest of Hacienda Montevino is in the game, 91 m away "
                                r"\(entity \d+\)", line) for line in said), said
        # runs 3 and 4: /tp -283851 -60459 910, F, /kill all, F, away, and the same /tp again
        beside = (-283851.0, -60459.0, 910.0)
        go(g, *beside[:2], 4.0, z=beside[2])
        place = next(p for p in chests.places if p.key == "Lighthouse@-282756,-58702")
        spot = next(x for x in chests.spots[place.key] if x.sort == "main")
        assert place.name == "Alcatraz Lighthouse" and spot.number is not None and chests.needs(place) == 3
        s.loot.open(spot.number)
        g.play(seconds=0.5)
        assert lines(g) == ["Defeat 3 more Outlanders"], lines(g)
        assert "bandit(s) killed" in g.say("/kill all", 2.0)
        assert "[TREASURE] the Stronghold Chest of Alcatraz Lighthouse is unlocked (3 of 3)" in said, said
        assert lines(g)[-1] == T.UNLOCKED
        s.loot.open(spot.number)
        g.play(seconds=1.0)
        assert spot.box.holds and not any("was opened" in line for line in said), "step one says and sends nothing at the opening"
        number = spot.number
        start = w.start_place()                          # /tp start: 288 m from the chest
        go(g, *start[:2], 3.0, z=start[2])
        assert math.dist(start, spot.at) > C.HIDE + T.REACH + 1_000.0 and spot.number is None and number not in w.things
        go(g, *beside[:2], 4.0, z=beside[2])             # the same /tp again: the chest comes anew, told as locked
        assert spot.number is not None and told(g, spot.number) == {T.IS_LOCKED: True}
        assert (f"[TREASURE] entity {spot.number} was opened before: the game is told it as locked with its first message, "
                "so it makes no sound and no fireflies") in said, said
        assert LAND(*beside[:2]) is not None and not s.world_errors
        assert not [x for x in g.faults.lines if "TREASURE" in x], g.faults.lines


# --- COUNT and ALERT: the refusal, the count, the unlock ------------------------------------------------------------------
def test_the_words():
    assert T.defeat(3, 1) == "Defeat 3 more Outlanders" and T.defeat(1, 1) == "Defeat 1 more Outlander"
    assert T.defeat(2, 2) == "Defeat 2 more Los Desperados" and T.defeat(1, 2) == "Defeat 1 more Los Desperado"
    assert T.defeat(5, 3) == "Defeat 5 more Syndicate" and T.defeat(30, 4) == "Defeat 30 more Legion Sangre"
    assert T.defeat(2, None) == T.defeat(2, 0) == "Defeat 2 more Outlanders" and T.defeat(2, 9) == "Defeat 2 more Legion Sangre"
    numbers = {}
    for tier, sizes in C.UNLOCK.items():
        for left in range(1, max(sizes.values()) + 1):
            number = T.text_number(left, tier)
            if number is not None:
                assert number not in numbers, (number, numbers[number], (left, tier))
                numbers[number] = (left, tier)
    assert set(numbers) == set(range(22401, 22499)), "every number of the range once"
    assert T.text_number(29, 4) is None and T.text_number(30, 4) is None and T.text_number(0, 1) is None and T.text_number(16, 1) is None
    assert T.UNLOCKED_NUMBER == 22499 and T.ALERT_NUMBER == 22400 and T.UNLOCKED_NUMBER not in numbers
    from ds.world import hud_status, red_texts
    for text in [T.UNLOCKED, *(T.defeat(left, tier) for left, tier in numbers.values())]:
        assert hud_status.plain(text) == text and len(text) <= hud_status.LETTERS, text
    line = "Stronghold Chest: " + "defeat 3 more Outlanders first"
    assert red_texts.words_for(line) is None, "the table's own words would come a second time"
    from ds.world import chat
    assert chat.hint_for(line) is None


def test_the_locked_chest_says_how_many_and_when_it_unlocks():
    clean()
    with started(**ALL) as g:
        s, w = g.server, g.server.world
        chests, place = w.town_chests, stronghold(g)
        made = chests.treasure
        assert isinstance(made, T.Treasure) and made.quiet and made.alert and made.count
        mine = [row for row in events._listeners if row[0] == made.listener]
        theirs = [row for row in events._listeners if row[0] == chests.listener]
        assert len(mine) == 1 and events._listeners.index(theirs[0]) < events._listeners.index(mine[0]), "the kill is counted first"
        spot = at_chest(g, place)
        need = chests.needs(place)
        assert need == 3
        theirs = sorted(n for n in red_message._numbers.values() if n not in MINE)
        s.loot.open(spot.number)                         # the refusal
        g.play(seconds=0.5)
        assert spot.box.holds is None and lines(g) == ["Defeat 3 more Outlanders"], lines(g)
        assert producer.ANNOUNCED[22403] == "Defeat 3 more Outlanders" and red_message._numbers["Defeat 3 more Outlanders"] == 22403
        cost = red_message.cost(red_message._now.lines)
        speaker_before = getattr(getattr(w, "_speaker", None), "told", 0)
        guards = [p for p in w.townsfolk.posts[place.key] if p.what == "guard" and p.number in w.things]
        assert len(guards) >= need
        for n, post in enumerate(guards[:need], 1):
            thing = w.things[post.number]
            thing.health = 0.0
            s.combat._die(thing, "front")
            g.play(seconds=0.4)
            assert chests.kills[place.key] == n
            if n < need:
                assert lines(g)[-1] == T.defeat(need - n, 1), lines(g)
                assert getattr(getattr(w, "_speaker", None), "told", 0) == speaker_before, "no unlock sound yet"
        assert lines(g)[-1] == T.UNLOCKED and producer.ANNOUNCED[22499] == T.UNLOCKED
        assert sound.MORE[T.ALERT_SOUND] == 22400 and isinstance(producer.ANNOUNCED.get(22400), int), "the sound is announced as an asset"
        assert w._speaker.told == speaker_before + 1, "the unlock sound, once"
        told_now = dict(red_message._now.told)
        for post in guards[need:]:                       # more guards: nothing more is said
            thing = w.things[post.number]
            thing.health = 0.0
            s.combat._die(thing, "front")
            g.play(seconds=0.4)
        assert red_message._now.told == told_now and w._speaker.told == speaker_before + 1
        s.loot.open(spot.number)                         # now it opens
        g.play(seconds=1.0)
        assert spot.box.holds and s.loot.window.number == spot.number
        assert sorted(n for n in red_message._numbers.values() if n not in MINE) == theirs, "none of the others' numbers is used up"
        print(f"    one line costs {cost} bits of every message while it stands (8.5 s), with its announced text; the things "
              f"of the world use {w.used_bits()} of {w.room_bits}")
        as_before = red_message.Line("Locked: defeat its guards first", "", 20049, 1, red_message.ONE_FIRST, 0.0)
        assert 20049 not in producer.ANNOUNCED
        producer.ANNOUNCED[20049] = as_before.text
        try:
            assert cost <= red_message.cost([as_before]), "no more than the line that stood there before"
        finally:
            del producer.ANNOUNCED[20049]
        assert w.used_bits() <= w.room_bits and not s.world_errors and not g.faults.lines, g.faults.lines


def test_the_start_file_sets_what_was_seen():
    """The start file's lines of this file are names it knows, with the values the hidden runs showed; and with the whole start
    file on, the last guard says the words once, plays the sound once and the chest opens."""
    clean()
    with _started() as g:
        mine = {k: v for k, v in g.extra.items() if k in OWN}
        assert all(SEEN[k] == v for k, v in mine.items()), (mine, "another value than the one that was seen: name its run here")
        if mine != SEEN:
            return
        s, w = g.server, g.server.world
        place = stronghold(g)
        spot = at_chest(g, place)
        s.loot.open(spot.number)
        g.play(seconds=0.5)
        assert lines(g) == ["Defeat 3 more Outlanders"], lines(g)
        clear(g, place)
        g.play(seconds=0.5)
        assert T.UNLOCKED in red_message._now.told
        s.loot.open(spot.number)
        g.play(seconds=1.0)
        assert spot.box.holds is not None and not s.world_errors and not g.faults.lines, g.faults.lines


def test_each_switch_alone():
    """COUNT without ALERT says the words and plays nothing; ALERT without COUNT plays and says nothing; neither touches a chest."""
    for name in (T.COUNT, T.ALERT):
        clean()
        with started(**{name: "1"}) as g:
            s, w = g.server, g.server.world
            chests, place = w.town_chests, stronghold(g)
            spot = at_chest(g, place)
            s.loot.open(spot.number)
            g.play(seconds=0.5)
            assert lines(g) == (["Defeat 3 more Outlanders"] if name == T.COUNT else ["Locked: defeat its guards first"]), lines(g)
            before = getattr(getattr(w, "_speaker", None), "told", 0)
            clear(g, place)
            g.play(seconds=0.5)
            said = T.UNLOCKED in red_message._now.told
            played = getattr(getattr(w, "_speaker", None), "told", 0) - before
            assert (said, played) == ((True, 0) if name == T.COUNT else (False, 1)), (name, said, played)
            s.loot.open(spot.number)
            g.play(seconds=1.0)
            assert spot.box.holds and told(g, spot.number) is None, "QUIET is another switch"
            assert T.reach(spot) == 0.0
            assert not s.world_errors and not g.faults.lines, g.faults.lines


def test_the_banner_takes_the_same_numbers():
    """Without ALTA_RED_LINE a text is the short banner of hud_status.py: the same words by the same numbers of this file."""
    from ds.world import hud_status
    clean()
    settings = {k: v for k, v in SMALL.items() if k != "ALTA_RED_LINE"}
    with Started(**settings, **{T.COUNT: "1"}) as g:
        s, w = g.server, g.server.world
        assert red_message._now.level == "" and hud_status._now is not None
        spot = at_chest(g, stronghold(g))
        s.loot.open(spot.number)
        g.play(seconds=0.5)
        text = "Defeat 3 more Outlanders"
        assert spot.box.holds is None and hud_status._now.active == 22403 and hud_status._numbers[text] == 22403
        assert producer.ANNOUNCED[22403] == text
        clear(g, stronghold(g))
        g.play(seconds=0.5)
        assert hud_status._now.active == 22499 and producer.ANNOUNCED[22499] == T.UNLOCKED, "the newest hint takes the place"
        assert not s.world_errors and not g.faults.lines, g.faults.lines
    for text in [t for t, n in hud_status._numbers.items() if n in MINE]:
        del hud_status._numbers[text]


# --- QUIET ---------------------------------------------------------------------------------------------------------------
def test_the_form_of_the_one_variable():
    """Member 14 of 15, a true/false value: 'Prim' and one bit, as the torch's and the glider's true/false variables (SEEN forms)."""
    from ds.world import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    shape = script_state.state_for(sim.ADIC_RECORDS[T.SCRIPT], producer.DS_SYNC_REMOTE)
    assert T.fits(shape) == "" and shape["branch_bits"] == 21 and shape["var_members"] == 15
    assert script_state.fitting_values(dict(shape, var_values={T.IS_LOCKED: True}), T.SCRIPT) == {T.IS_LOCKED: True}
    assert "not 15" in T.fits(dict(shape, var_members=14)) and "not true/false" in T.fits(
        dict(shape, var_kinds=[*shape["var_kinds"][:14], (4, script_state.NUMBER_KIND)]))
    p = producer.BitWriter()
    producer.write_variable_scope(p, shape["var_type"], 15, 0, {T.IS_LOCKED: True})
    r = BitReader(p.to_bytes(), p.num_bits)
    assert r.read_bit() == 1 and [producer._read_run(r) for _ in range(4)] == [0, 0, 0, 0]
    assert r.read_bits(32) == producer.TAG_DSTC and [r.read_bit() for _ in range(3)] == [1, 1, 1]
    assert shape["var_type"] < 256 and [r.read_bit(), r.read_bit()] == [0, 0] and r.read_bits(8) == shape["var_type"]
    assert producer._read_run(r) == 14 and r.read_bits(32) == producer.TAG_PRIM and r.read_bit() == 1
    assert producer._read_run(r) == 0 and r._pos == p.num_bits, "the last member: nothing after it"
    plain = producer.BitWriter()
    producer.write_variable_scope(plain, shape["var_type"], 15, 0, None)
    print(f"    the variable costs {p.num_bits - plain.num_bits} bits, in the one message that carries the chest's script data")


def test_the_words_of_quiet():
    for word, means in (("1", T.BACK), ("on", T.BACK), ("yes", T.BACK), ("now", T.NOW), (" NOW ", T.NOW), ("", ""), ("0", ""),
                        ("off", ""), ("2", ""), ("show", ""), ("back", "")):
        os.environ[T.QUIET] = word
        try:
            assert T.quiet() == means, (word, T.quiet())
        finally:
            del os.environ[T.QUIET]
    assert T.quiet() == ""
    clean()
    with Lines() as said, started(**{T.QUIET: "show"}) as g:           # a word that is none of them: off, and it is named
        chests = g.server.world.town_chests
        assert getattr(chests, "treasure", None) is None
        assert any("ALTA_TREASURE_QUIET='show' is none of 0, 1 or now" in line for line in said), said
        spot = at_chest(g, stronghold(g))
        clear(g, stronghold(g))
        g.server.loot.open(spot.number)
        g.play(seconds=1.0)
        assert spot.box.holds and told(g, spot.number) is None


def test_step_one_an_opened_one_comes_back_silent():
    """ALTA_TREASURE_QUIET=1: at the opening nothing is changed and nothing is sent; the chest that comes into the game again
    has the variable in its first message, tried out before it."""
    clean()
    with Lines() as said, started(**{T.QUIET: "1"}) as g:
        s, w = g.server, g.server.world
        chests, place = w.town_chests, stronghold(g)
        assert chests.treasure.quiet == T.BACK
        spot = at_chest(g, place)
        entity = w.things[spot.number].entity
        sent = counted(entity)
        s.loot.open(spot.number)                         # locked by its guards
        g.play(seconds=0.5)
        clear(g, place)
        g.play(seconds=0.5)
        with Written() as written:
            s.loot.open(spot.number)
            g.play(seconds=1.5)
            assert spot.box.holds and s.loot.window.number == spot.number, "its window is open, the things are still in it"
            assert told(g, spot.number) is None and sent == [] and written == [], "=1 does nothing at the opening"
        assert not any("was opened" in line for line in said), said
        # away and back: a new entity; the variable is tried out, then it is in the one message that brings the chest
        number = spot.number
        go(g, place.at[0] + 30_000.0, place.at[1], 1.0)
        assert spot.number is None and number not in w.things and spot.box.holds
        with Written() as written:
            spot = at_chest(g, place)
            g.play(seconds=1.0)
            assert spot.number != number and told(g, spot.number) == {T.IS_LOCKED: True}
            #  add_thing's try-out of the chest as it is made; this file's try-out, old and new; the message itself
            assert written == [None, None, {T.IS_LOCKED: True}, {T.IS_LOCKED: True}], written
        assert sum("was opened before: the game is told it as locked with its first message" in line for line in said) == 1, said
        assert T.hush(w, spot.number) and told(g, spot.number) == {T.IS_LOCKED: True}
        # the stash of a hideout the same way, and an ordinary chest not at all
        den = next(p for p in chests.places if chests.size[p.kind] == "micro" and p.tier == 1
                   and any(x.sort == "stash" for x in C.spots_of(p, "micro", chests.seed)))
        stash = at_chest(g, den, "stash")
        with Written() as written:
            s.loot.open(stash.number)
            g.play(seconds=1.0)
            assert written == []
        if stash.number is not None:                     # its window is open (else all of it went into the backpack: gone)
            assert told(g, stash.number) is None
            go(g, den.at[0] + 30_000.0, den.at[1], 1.0)
            stash = at_chest(g, den, "stash")
            assert told(g, stash.number) == {T.IS_LOCKED: True}
        plain = s.loot.add_box("chest_small", (stash.at[0] + 500.0, stash.at[1], stash.at[2]))
        assert not T.hush(w, plain), "an ordinary chest has no such script"
        assert not s.world_errors and not g.faults.lines, g.faults.lines


def test_step_two_an_opened_one_falls_silent_at_once():
    """ALTA_TREASURE_QUIET=now: step one, and at the first opening the chest's script data goes once more with the variable."""
    clean()
    with Lines() as said, started(**{T.QUIET: "now"}) as g:
        s, w = g.server, g.server.world
        chests, place = w.town_chests, stronghold(g)
        assert chests.treasure.quiet == T.NOW
        spot = at_chest(g, place)
        entity = w.things[spot.number].entity
        first = spawns.encode_ds_data(entity.ds_instances, producer.DS_SYNC_REMOTE, 0).num_bits
        sent = counted(entity)
        assert told(g, spot.number) is None
        s.loot.open(spot.number)                         # locked by its guards: that is not "opened", the sound stays
        g.play(seconds=0.5)
        assert told(g, spot.number) is None and sent == []
        clear(g, place)
        g.play(seconds=0.5)
        assert told(g, spot.number) is None and sent == [], "unlocked is not opened either"
        other = s.loot.add_box(C.MAIN, (spot.at[0] + 600.0, spot.at[1] + 600.0, spot.at[2]))      # another chest of the same recipe
        g.play(seconds=0.5)                              # its own first message has gone
        g.play(seconds=3.0)                              # the dead guards made room: the stones that lie about come into it
        used = w.used_bits()
        with Written() as written:
            s.loot.open(spot.number)
            g.play(seconds=1.0)
            #  this file's try-out, old and new; the message itself
            assert written == [None, {T.IS_LOCKED: True}, {T.IS_LOCKED: True}], written
        assert spot.box.holds and s.loot.window.number == spot.number, "its window is open, the things are still in it"
        assert told(g, spot.number) == {T.IS_LOCKED: True}
        with_it = spawns.encode_ds_data(entity.ds_instances, producer.DS_SYNC_REMOTE, 0).num_bits
        assert len(sent) == 1 and with_it - first == 33, (sent, first, with_it)
        assert told(g, other) is None, "the other chest keeps its sound"
        assert w.used_bits() == used and w.used_bits() <= w.room_bits
        g.play(seconds=1.0)
        assert len(sent) == 1, "its script data went once more, not in every message"
        assert T.hush(w, spot.number, again=True) and len(sent) == 1, "a second time changes nothing"
        assert sum("its script data goes once more and tells it as locked" in line for line in said) == 1, said
        scripts = [row["script"] for row in entity.ds_instances]
        print(f"    the chest's script data went once more: {sent[0]} bits in one message, 33 of them the variable; its scripts "
              f"are {scripts}")
        # away and back: the same chest with what was left in it, silent from its first message on (step one)
        number = spot.number
        go(g, place.at[0] + 30_000.0, place.at[1], 1.0)
        assert spot.number is None and number not in w.things and spot.box.holds
        spot = at_chest(g, place)
        assert spot.number != number and told(g, spot.number) == {T.IS_LOCKED: True}
        back = counted(w.things[spot.number].entity)
        s.loot.open(spot.number)                         # opened again: it is silent already, nothing goes once more
        g.play(seconds=1.0)
        assert back == [], back
        # the stash of a hideout, and an ordinary chest
        den = next(p for p in chests.places if chests.size[p.kind] == "micro" and p.tier == 1
                   and any(x.sort == "stash" for x in C.spots_of(p, "micro", chests.seed)))
        stash = at_chest(g, den, "stash")
        assert told(g, stash.number) is None
        s.loot.open(stash.number)
        g.play(seconds=1.0)
        if stash.number is not None:                     # its window is open (else all of it went into the backpack: gone)
            assert told(g, stash.number) == {T.IS_LOCKED: True}
        assert not T.hush(w, 999_999) and not T.hush(w, None)
        plain = s.loot.add_box("chest_small", (stash.at[0] + 500.0, stash.at[1], stash.at[2]))
        assert not T.hush(w, plain), "an ordinary chest has no such script"
        assert not s.world_errors and not g.faults.lines, g.faults.lines


def test_a_form_that_cannot_be_written_is_never_put_in_place():
    """The try-out: what would be wrong in a message shows before, the chest stays as it was and nothing goes once more."""
    from ds.world import script_state
    for word in ("1", "now"):
        clean()
        with started(**{T.QUIET: word}) as g:
            s, w = g.server, g.server.world
            chests, place = w.town_chests, stronghold(g)
            spot = at_chest(g, place)
            clear(g, place)
            s.loot.open(spot.number)
            g.play(seconds=1.0)
            assert spot.box.holds
            if word == "1":                              # step one acts when the chest comes again
                go(g, place.at[0] + 30_000.0, place.at[1], 1.0)
            entity = w.things[spot.number].entity if word == "now" else None
            if entity is not None:                       # step two has acted: take it back and let it fail a second time
                assert told(g, spot.number) == {T.IS_LOCKED: True}
                at = next(n for n, row in enumerate(entity.ds_instances) if row["script"] == T.SCRIPT)
                row = entity.ds_instances[at]
                entity.ds_instances[at] = dict(row, state={k: v for k, v in row["state"].items() if k != "var_values"})
            g.faults.lines.clear()
            real = script_state.fitting_values

            def without(state, script=None):             # as if the variable did not fit its member
                out = real(state, script)
                return {k: v for k, v in out.items() if k != T.IS_LOCKED} if script == T.SCRIPT and out else out
            script_state.fitting_values = without
            try:                                         # the variable would not be written: not put in place
                if word == "1":
                    spot = at_chest(g, place)
                    entity = w.things[spot.number].entity
                sent = counted(entity)
                assert not T.hush(w, spot.number, again=word == "now") and told(g, spot.number) is None
                g.play(seconds=0.5)
                assert sent == [] and any("is not in what would be sent" in line for line in g.faults.lines), g.faults.lines
            finally:
                script_state.fitting_values = real
            g.faults.lines.clear()
            form = entity.ds_form
            del entity.ds_form                           # how it is written is not known: not put in place
            try:
                assert not T.hush(w, spot.number, again=word == "now") and told(g, spot.number) is None and sent == []
                assert any(T.QUIET in line for line in g.faults.lines), g.faults.lines
            finally:
                entity.ds_form = form
            assert T.hush(w, spot.number) and told(g, spot.number) == {T.IS_LOCKED: True}, "and with all in order it is"
            assert not s.world_errors


def test_a_rejoin_keeps_it():
    """The world is kept (ALTA_WORLD_START=1, as run_everything.bat has it): the next join finds the chest silent, one listener,
    and nothing is said a second time."""
    from ds.world import progression
    clean()
    with started(**ALL) as g:
        s, w = g.server, g.server.world
        assert os.environ.get("ALTA_WORLD_START") == "1"
        chests, place = w.town_chests, stronghold(g)
        spot = at_chest(g, place)
        clear(g, place)
        g.play(seconds=0.5)
        assert T.UNLOCKED in red_message._now.told
        s.loot.open(spot.number)
        g.play(seconds=1.0)
        assert told(g, spot.number) == {T.IS_LOCKED: True}
        holds, kills, old = dict(spot.box.holds), dict(chests.kills), chests.treasure
        entity = w.things[spot.number].entity
        s.end_join()
        progression.from_env(s)                          # the next join
        assert w.town_chests is chests and chests.treasure is not old and chests.treasure.seen == kills
        assert sum(getattr(row[0], "__self__", None).__class__ is T.Treasure for row in events._listeners) == 1
        assert spot.box.holds == holds and chests.kills == kills, "nothing lost and nothing doubled"
        if spot.number in w.things:                      # the kept world still has it: the new game is told all of it again
            assert w.things[spot.number].entity is entity and told(g, spot.number) == {T.IS_LOCKED: True}
            sent = counted(entity)
            entity.ds_lost(True)
            g.play(seconds=0.5)
            assert len(sent) == 1
        said, played = dict(red_message._now.told), w._speaker.told
        events.tell("kill", who="bandit_bow", kind="person", place=place.at)
        g.play(seconds=0.3)
        assert chests.kills[place.key] == kills[place.key] + 1, "one listener of town_chests.py too"
        assert red_message._now.told == said and w._speaker.told == played, "not unlocked twice"
        assert not s.world_errors and not g.faults.lines, g.faults.lines


def test_a_second_game_joins_the_same_server():
    """A real second and third join (another game, the kept world), with step one of QUIET: the count goes on where it was,
    nothing is said twice, and the opened chest that still stands in the world goes to the next game silent."""
    from tests.test_camps import guards, kill
    from tests.test_rejoin import Game
    clean()
    with started(**dict(ALL, **{T.QUIET: "1"})) as g:
        s, w = g.server, g.server.world
        assert os.environ.get("ALTA_WORLD_START") == "1"
        chests, place = w.town_chests, stronghold(g)
        spot = at_chest(g, place)
        need = chests.needs(place)
        for post in [p for p in guards(w.townsfolk, place.key) if p.number in w.things][:need - 1]:
            kill(g, post.number)
            g.play(seconds=0.5)
        assert chests.kills[place.key] == need - 1 and lines(g)[-1] == T.defeat(1, 1), lines(g)
        old_red, old = red_message._now, chests.treasure
        g.game.leave()
        g.game = Game(s, 50002).join()                   # the second game
        g.play(seconds=3.0)
        assert s.world is w and w.town_chests is chests and chests.treasure is not old and red_message._now is not old_red
        assert sum(getattr(row[0], "__self__", None).__class__ is T.Treasure for row in events._listeners) == 1
        assert chests.kills[place.key] == need - 1 and chests.treasure.seen == chests.kills
        spot = at_chest(g, place)
        s.loot.open(spot.number)
        g.play(seconds=0.3)
        assert lines(g) == [T.defeat(1, 1)], lines(g)
        played = getattr(getattr(w, "_speaker", None), "told", 0)
        post = next(p for p in guards(w.townsfolk, place.key) if p.number in w.things)
        kill(g, post.number)
        g.play(seconds=0.5)
        assert chests.kills[place.key] == need and lines(g)[-1] == T.UNLOCKED and w._speaker.told == played + 1
        with Written() as written:
            s.loot.open(spot.number)
            g.play(seconds=1.0)
            assert spot.box.holds and told(g, spot.number) is None and written == [], "step one: nothing at the opening"
        holds, number = dict(spot.box.holds), spot.number
        with Written() as written:
            g.game.leave()
            g.game = Game(s, 50003).join()               # the third game: the chest still stands in the kept world
            g.play(seconds=3.0)
            spot = next(x for x in chests.spots[place.key] if x.sort == "main")
            assert spot.number == number, "the kept world kept it"
            #  this file's try-out, old and new, at the join; then all of it goes to the new game, once, told as locked
            assert written == [None, {T.IS_LOCKED: True}, {T.IS_LOCKED: True}], written
            spot = at_chest(g, place)
            assert told(g, spot.number) == {T.IS_LOCKED: True} and spot.box.holds == holds, "nothing lost and nothing doubled"
        said, played = dict(red_message._now.told), w._speaker.told
        events.tell("kill", who="bandit_bow", kind="person", place=place.at)
        g.play(seconds=0.5)
        assert chests.kills[place.key] == need + 1 and red_message._now.told == said and w._speaker.told == played, "not unlocked twice"
        assert not s.world_errors, s.world_errors
        assert not [x for x in g.faults.lines if "TREASURE" in x], g.faults.lines


def test_the_file_keeps_the_count_over_a_new_start_of_the_server():
    """The real save file with guards standing: two of three fall, the server is new, F asks for the one that is left, and the
    unlock comes once."""
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    clean()
    more = {**SMALL, **ALL, "ALTA_TRADE": "1"}

    def fell(v, place, how_many):
        posts = [p for p in v.world.townsfolk.posts.get(place.key, ()) if p.what == "guard" and p.number in v.world.things]
        assert len(posts) >= how_many, len(posts)
        for post in posts[:how_many]:
            thing = v.world.things[post.number]
            thing.health = 0.0
            v.s.combat._die(thing, "front")
            v.play(None, 0.5)

    with Clock() as clock, Lines() as said:
        v = One("treasure_count", clock, **more).join(seconds=4.0)
        chests = v.world.town_chests
        place = next(p for p in chests.places if chests.size[p.kind] == "small" and p.tier == 1)
        need = chests.needs(place)
        v.play(place.at, 4.0)
        spot = next(s for s in chests.spots[place.key] if s.sort == "main")
        v.play((spot.at[0] + 180.0, spot.at[1], spot.at[2]), 3.0)
        fell(v, place, need - 1)
        assert chests.kills[place.key] == need - 1 and [x.text for x in red_message._now.lines][-1] == T.defeat(1, 1)
        v.leave()
        w = One("treasure_count", clock, **more).join(seconds=4.0)
        again = w.world.town_chests
        assert again is not chests and again.kills.get(place.key) == need - 1 and again.treasure.seen == again.kills
        before = dict(red_message._now.told)
        events.tell("kill", who="bandit_bow", kind="person", place=(0.0, 0.0, 0.0))      # a death far from every place
        w.play(None, 0.5)
        assert red_message._now.told == before, "what the file brought is not news"
        w.play(place.at, 4.0)
        back = next(s for s in again.spots[place.key] if s.sort == "main")
        w.play((back.at[0] + 180.0, back.at[1], back.at[2]), 3.0)
        w.s.loot.open(back.number)
        w.play(None, 0.4)
        assert [x.text for x in red_message._now.lines] == [T.defeat(1, 1)], [x.text for x in red_message._now.lines]
        fell(w, place, 1)
        assert again.kills[place.key] == need and T.UNLOCKED in red_message._now.told
        fell(w, place, 1)
        w.s.loot.open(back.number)
        w.play(None, 1.0)
        assert back.box.holds, "and now it opens"
        w.leave()
        assert sum("is unlocked" in line for line in said) == 1, said


def test_the_file_keeps_it_over_a_new_start_of_the_server():
    """The real save file, two servers one after the other: what was left in the chest, and its silence, with each step of
    QUIET (no guard stands here: the count over a new start is the test above)."""
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    for word in ("now", "1"):
        clean()
        more = {**SMALL, **ALL, T.QUIET: word, "ALTA_PEOPLE": "0", "ALTA_TRADE": "1", "ALTA_TOWNSFOLK": "0"}
        with Clock() as clock:
            v = One("treasure_" + word, clock, **more).join(seconds=4.0)
            chests = v.world.town_chests
            place = next(p for p in chests.places if chests.size[p.kind] == "small" and p.tier == 1)
            v.play(place.at, 4.0)
            spot = next(s for s in chests.spots[place.key] if s.sort == "main")
            v.play((spot.at[0] + 180.0, spot.at[1], spot.at[2]), 2.0)
            assert spot.number is not None
            v.s.loot.open(spot.number)
            v.play(None, 1.0)
            if v.s.loot.window is None or v.s.loot.window.number != spot.number:
                v.leave()
                print("    this server shows no window here: nothing can be left in a chest, so nothing to keep")
                return
            rows = v.world.things[spot.number].entity.ds_instances
            first = next(r for r in rows if r["script"] == T.SCRIPT)["state"].get("var_values")
            assert spot.box.holds and first == ({T.IS_LOCKED: True} if word == "now" else None), (word, first)
            holds = dict(spot.box.holds)
            v.leave()
            w = One("treasure_" + word, clock, **more).join(seconds=4.0)
            again = w.world.town_chests
            assert again is not chests and again.treasure is not None
            w.play(place.at, 4.0)
            back = next(s for s in again.spots[place.key] if s.sort == "main")
            w.play((back.at[0] + 180.0, back.at[1], back.at[2]), 2.0)
            assert back.number is not None and back.box.holds == holds, "the same chest with the same things"
            rows = w.world.things[back.number].entity.ds_instances
            assert next(r for r in rows if r["script"] == T.SCRIPT)["state"]["var_values"] == {T.IS_LOCKED: True}, "silent from the start"
            w.leave()


def test_a_fault_never_stops_the_chest():
    """A broken part of this file leaves the chest as it was."""
    clean()
    with started(**ALL) as g:
        s, w = g.server, g.server.world
        chests, place = w.town_chests, stronghold(g)
        real, T.defeat = T.defeat, lambda *a: 1 / 0
        try:
            spot = at_chest(g, place)
            s.loot.open(spot.number)
            g.play(seconds=0.3)
            assert spot.box.holds is None and "of its guards first" in spot.box.locked()
        finally:
            T.defeat = real
        g.faults.lines.clear()
        real, T.fits = T.fits, lambda state: "another form"
        try:
            clear(g, place)
            s.loot.open(spot.number)
            g.play(seconds=1.0)
            assert spot.box.holds and told(g, spot.number) is None, "a form that is not the recorded one is not sent"
            assert any(T.QUIET in line for line in g.faults.lines)
        finally:
            T.fits = real
        assert not s.world_errors


if __name__ == "__main__":
    wanted = sys.argv[1:]
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test) and (not wanted or any(word in name for word in wanted)):
            test()
            print(f"{name}: OK")
