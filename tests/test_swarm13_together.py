"""Everything at once: every line of run_everything.bat and then every line of swarm13_switches.bat, in the whole server.

A stand-in game joins with a new character and plays through what the two files switch on; then the world is left, joined
again, saved, started again from the file, and the file goes from the one set of switches to the other and back.
The parts of swarm 13 were each tested alone: this file is about the seams between them. Offline: no port, no game.
Standalone: python tests/test_swarm13_together.py [part of a name]"""
import json
import logging
import math
import os
import re
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests import support  # noqa: E402
from tests.test_clicks import frame_number, message  # noqa: E402
from tests.test_rejoin import Clock, Game, new_server, view_call  # noqa: E402  (clears every ALTA_ setting)

from ds import normal_start  # noqa: E402
from ds.server import DSProtocol, world_packets  # noqa: E402
from ds.unreal import bunch  # noqa: E402
from ds.world import body_report, overflow, persistence, producer  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
OLD, NEW = HERE / "switches/base_switches.bat", HERE / "switches/swarm13_switches.bat"
FOLDER = Path(tempfile.mkdtemp(prefix="together-"))
EYE = body_report.EYE_PIVOT_ABOVE_BODY + body_report.EYE_ARM
FIRE, F, E, Q, T, Y, Z, P, U, L, J, M, TAB, DELETE, H, WHEEL, ESCAPE = 0, 25, 15, 16, 48, 51, 26, 47, 46, 35, 36, 28, 53, 54, 17, 13, 31
KEYS = {"F": F, "E": E, "Q": Q, "T": T, "Y": Y, "Z": Z, "P": P, "U": U, "L": L, "J": J, "M": M, "Tab": TAB, "Delete": DELETE, "H": H, "wheel": WHEEL}
PLAIN = -300_000.0, -130_800.0                           # level land where nothing stands
FINE = ("[PARTY] no frame", "nobody opens a door: ALTA_DOOR_FOLK")   # the stand-in game has no name; a word that waits for a switch of its own


def lines_of(path) -> dict:
    return dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', path.read_text(encoding="utf-8"), re.M))


def switches(new: bool = True) -> dict:
    return {**lines_of(OLD), **(lines_of(NEW) if new else {})}


DSProtocol.WORLD_MESSAGE_BITS_MAX = bunch.SPLIT_PIECE_BITS * world_packets(switches().get("ALTA_WORLD_PACKETS"))


class Warnings(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.lines = []

    def emit(self, record):
        line = record.getMessage()
        if record.exc_info and record.exc_info[1] is not None:
            line += f" / {type(record.exc_info[1]).__name__}: {record.exc_info[1]}"
        self.lines.append(line)


class Whole:
    """A server with its file, as ds/play.py starts it, and the game that is in it."""

    def __init__(self, name: str, clock, new: bool = True, **more) -> None:
        for k in [k for k in os.environ if k.startswith("ALTA_")]:
            del os.environ[k]
        self.path = str(FOLDER / f"{name}.json")
        os.environ.update({**switches(new), "ALTA_SAVE": self.path, "ALTA_SAVE_WORLD": "1", **more})
        normal_start.apply()
        producer.ANNOUNCED.clear()
        self.clock, self.port, self.yaw, self.pitch, self.throttle = clock, 50000, 0.0, 0.0, 0
        self.s = new_server()
        self.s.keeper = persistence.from_env(self.s)
        self.s.body_tracker.heights = self.s.world.heights = body_report.HeightMap(FOLDER / f"h{id(self)}.json")
        self.s.start_world_early()
        self.times, self.marks = [], []

    def join(self, seconds: float = 2.0):
        self.port += 1
        self.game = Game(self.s, self.port).join()
        self.body = tuple(self.s.world.player.position)
        self.play(seconds=seconds)
        return self

    def hands(self) -> None:
        """The stand-in's messages hold only buttons: where he looks and that he walks is put in here."""
        tracker = self.s.input_tracker
        if tracker is None or getattr(tracker, "with_hands", False):
            return
        real, tracker.with_hands = tracker.feed, True

        def feed(payload, bits):
            pkt, fresh, lines, err = real(payload, bits)
            for c in fresh:
                c["Input"].update(ThrottleX=self.throttle, RotationYaw=int(self.yaw * 65536 / 360),
                                  RotationPitch=int(self.pitch * 65536 / 360))
            return pkt, fresh, lines, err
        tracker.feed = feed

    def play(self, *buttons, seconds: float = 0.4, at=None, shots=()) -> None:
        s = self.s
        for n in range(max(1, round(seconds * 30))):
            self.clock.now += 1 / 30
            t = time.thread_time()
            if n % 8 == 0:                               # where his body is: it goes where the server puts it, or where he walks
                if s.body_tracker.jumping is not None and s.body_tracker.put_at is not None:
                    self.body = tuple(s.body_tracker.put_at)
                elif at is not None:
                    self.body = tuple(at)
                self.game.call(*view_call(self.body[0], self.body[1], self.body[2] + EYE))
            self.hands()
            self.game.say(*message(frame_number(s), buttons, list(shots) if n == 0 else []), channel=3, name="AltaNetwork", index=None,
                          reliable=False)
            u = time.thread_time()
            s.send_world_heartbeats()
            self.times.append((time.thread_time() - u, u - t))

    def tap(self, *buttons, after: float = 0.5) -> None:
        self.play(*buttons, seconds=0.1)
        self.play(seconds=after)

    def walk(self, x, y, speed: float = 425.0) -> None:
        from ds.world.terrain import land
        at = self.s.world.player.position
        far = math.dist(at[:2], (x, y))
        self.yaw, self.throttle = math.degrees(math.atan2(y - at[1], x - at[0])), 127
        steps = max(1, round(far / speed / 0.25))
        for n in range(1, steps + 1):
            px, py = at[0] + (x - at[0]) * n / steps, at[1] + (y - at[1]) * n / steps
            self.play(seconds=0.25, at=(px, py, land()(px, py)))
        self.throttle = 0

    def say(self, text: str, seconds: float = 0.4) -> str:
        said = self.s._command(text)
        self.play(seconds=seconds)
        return said

    def bag(self) -> dict:
        out = {}
        for _, key, n in self.s.world.bag.slots.values():
            out[key] = out.get(key, 0) + n
        return out

    def lasting(self) -> None:
        """A kept world takes out what a join made (Thing.join): nothing the player put up or that holds his things may be marked so."""
        w, boxes = self.s.world, getattr(self.s.loot, "boxes", {})
        his = [(t.key, n) for n, t in w.things.items() if getattr(t, "join", None) is not None
               and (n in self.s.trade.placing.up or getattr(boxes.get(n), "name", None) == overflow.NAME)]
        assert not his, f"gone when the game leaves, and with the next save for good: {his}"

    def leave(self, goodbye: bool = True) -> None:
        self.lasting()
        if goodbye:
            self.game.leave()
        self.written()

    def written(self) -> None:
        if self.s.keeper.thread:
            self.s.keeper.thread.join(5.0)

    def put(self, key: str, dx: float, dy: float) -> int:
        """A thing stands so far from the middle of PLAIN. -> its number"""
        from ds.world.placing import Pose
        from ds.world.terrain import land
        from ds.world.trade import Refused
        up, (x, y) = self.s.trade.placing.up, (PLAIN[0] + dx, PLAIN[1] + dy)
        before = set(up)
        for aside in (0, 130, 260, 390):                                # a stick or a chest of the world may lie there
            try:
                self.s.trade.placing.put_up(key, paid=True, pose=Pose((x, y + aside, land()(x, y + aside)), 0.0, False, 9e9))
                return next(n for n in up if n not in before)
            except Refused as ex:
                why = ex
        raise why

    def at(self, number: int, before: float = 120.0) -> None:
        """He stands in front of it and looks at it."""
        x, y, z = self.s.world.things[number].place
        self.play(seconds=1.0, at=(x - before, y, z))
        self.yaw = 0.0
        for self.pitch in (-20, -45, -60, 0, -75, 10):
            self.play(seconds=0.12)
            if self.s.trade.placing.near() == number or self.s.trade.shops.near() == number:
                return
        raise AssertionError(f"{self.s.world.things[number].key} is not what F is for")

    def rows(self) -> list:
        from ds.world import shop_window
        page = shop_window.current(self.s.trade).page
        return [row.name for row in page.lines()] if hasattr(page, "lines") else []

    def cost(self, what: str) -> tuple:
        """(mean, longest) of a step of the server since the last time asked, ms of the processor; also printed."""
        steps, w = [a for a, _b in self.times] or [0.0], self.s.world
        self.times.clear()
        out = 1000 * sum(steps) / len(steps), 1000 * max(steps)
        print(f"  {what}: a step takes {out[0]:.1f} ms, the longest {out[1]:.0f}; {len(w.things)} things, {w.used_bits()} of {w.room_bits} bits")
        return out

    @property
    def file(self) -> dict:
        return persistence.read(self.path)[1]


class Play:
    """A clock and the warnings for one test; at the end nothing may have failed."""

    def __enter__(self):
        from tests.test_world_save import new_process
        self.fresh, self.env = new_process, dict(os.environ)
        self.fresh()
        self.clock = Clock().__enter__()
        self.warned = Warnings()
        self.level = logging.getLogger("ds").level       # test_world_save.py silences the root: then no warning came here and clean() saw none
        logging.getLogger("ds").setLevel(logging.WARNING)
        logging.getLogger("ds").addHandler(self.warned)
        self.servers = []
        return self

    def server(self, name: str, new: bool = True, **more) -> Whole:
        self.fresh()
        self.servers.append(Whole(name, self.clock, new, **more))
        return self.servers[-1]

    def clean(self, *fine) -> None:
        bad = [line for line in self.warned.lines if not any(word in line for word in (*FINE, *fine))]
        assert not bad, bad[:6]
        for v in self.servers:
            assert not v.s.world_errors and not v.s.errors, (v.s.world_errors, v.s.errors)

    def __exit__(self, kind, *_):
        logging.getLogger("ds").removeHandler(self.warned)
        logging.getLogger("ds").setLevel(self.level)
        self.clock.__exit__()
        self.fresh()
        os.environ.clear()
        os.environ.update(self.env)


# --- the start files -------------------------------------------------------------------------------------------------------
def test_the_start_files():
    """What cmd.exe would trip over: a name nothing reads, the same line twice, a % or a missing quote, a path with a space."""
    from ds import switches as table
    old, new = lines_of(OLD), lines_of(NEW)
    known = {row[0] for row in table.SWITCHES}
    assert not (set(old) | set(new)) - known and not set(old) & set(new), "no line takes one of the other file back"
    for path in (OLD, NEW, HERE / "run_server.bat", HERE / "old tests/run_local_server.bat"):
        text = path.read_bytes().decode("ascii")                       # another letter is another one in the owner's code page
        for line in text.splitlines():
            assert line.count('"') % 2 == 0 or line.upper().lstrip().startswith("REM"), (path.name, line)
            assert not (line.upper().startswith("REM") and "%" in line), (path.name, line, "cmd reads %...% in a REM line too")
            assert not line.startswith("set ") or re.fullmatch(r'set "\w+=[^"%]*"', line) or "%errorlevel%" in line or "result" in line, line
        names = re.findall(r'^set "(ALTA_\w+)=', text, re.M)
        assert len(names) == len(set(names)), path.name
    assert not re.search(r"(?m)^(?!REM|set |$)", NEW.read_text().rstrip()), "only settings and words"
    start = (HERE / "run_server.bat").read_text()
    assert 'cd /d "%~dp0"' in start and "-m ds.play --no-game --seconds 0 %*" in start
    assert f'"data\\{persistence.FILE.name.split(".")[0]}*"' in start and persistence.FILE.parent == HERE / "data", "the file that is copied"
    assert start.index("swarm13_switches.bat") > start.index("base_switches.bat"), "after every line of the old file"
    assert start.index("copy /y") < start.index("base_switches.bat") < start.index("-m ds.play"), "the save is copied first"


# --- the join ----------------------------------------------------------------------------------------------------------------
def test_nobody_is_left_out():
    """Every part joins, at the first join, at the second, and in a new run, also with every line on that still has REM."""
    from ds.world import hooks
    rest = dict(re.findall(r'^REM set "(ALTA_\w+)=([^"]*)"', NEW.read_text(), re.M))
    assert len(rest) > 15
    for more in ({}, rest):
        with Play() as g:
            v = g.server(f"join{len(more)}", **more).join()
            s = v.s
            lists = {what: at.names() for what, at in (("use", s.item_moves.use), ("strike", s.combat.strike), ("swing", s.body_anim.on_blow))
                     if isinstance(at, hooks.Hooks)}
            assert {"letter boxes", "use_items", "carry_moves", "fishing"} <= set(lists["use"]), lists
            assert {"meal: unaware", "fight: more damage", "gear"} <= set(lists["strike"]) and {"gear", "fight: a swing"} <= set(lists["swing"]), lists
            v.leave()
            v.join()
            assert s.item_moves.use.names() == lists["use"] and s.combat.strike.names() == lists["strike"], "once, however many joins"
            v.leave()
            v = g.server(f"join{len(more)}", **more).join()
            v.leave()
            g.clean()


# --- walking and the cost ------------------------------------------------------------------------------------------------------
def test_a_kilometre_and_what_it_costs():
    took = {}
    for new in (False, True):
        with Play() as g:
            v = g.server(f"walk{new}", new).join()
            v.cost(f"{'all' if new else 'run_everything.bat'}, standing")
            x, y, _ = v.body
            v.walk(x, y - (100_000.0 if new else 50_000.0), 900.0)
            took[new] = v.cost("walking")
            w = v.s.world
            assert w.used_bits() <= w.thing_room and w.health.current > 0, (w.used_bits(), w.thing_room)
            g.clean()
    assert took[True][0] < 2 * took[False][0] + 5, took


# --- the keys ------------------------------------------------------------------------------------------------------------------
def test_every_key():
    """Each key on foot opens what is its own, and Esc closes it; what two parts say of one key is one red line."""
    from ds.world import red_message
    with Play() as g:
        v = g.server("keys").join()
        panels, seen = v.s.panels, {}
        for name, key in KEYS.items():
            v.tap(key)
            seen[name] = list(panels.shown)
            v.tap(ESCAPE)
            assert panels.open is None, (name, panels.shown)
            v.play(seconds=1.0)
        assert seen["U"] == seen["J"] == seen["Delete"] == ["shop"] and seen["M"] == ["map"] and seen["L"] == ["challenges_personal"], seen
        assert set(seen["Tab"]) == {"character", "inventory", "crafting"}, seen
        assert not any(seen[k] for k in ("F", "E", "Q", "T", "Y", "Z", "P", "H", "wheel")), seen
        v.s.world.health.current = 100.0
        v.play(seconds=10.0)
        v.tap(Q)
        said = [line.text for line in red_message._now.lines]
        assert len(said) == len({text.rstrip(".") for text in said}) == 1, said
        g.clean()


# --- a fight, the fall, waking up ---------------------------------------------------------------------------------------------
def test_a_fight_the_fall_and_the_next_day():
    with Play() as g:
        v = g.server("fight").join()
        s, w = v.s, v.s.world
        v.say("/testkit", 1.5)
        v.say("/tp %d %d" % PLAIN, 12.0)
        assert math.dist(w.player.position[:2], PLAIN) < 10
        v.say("/equip rifle_repeater", 1.0)
        for what in ("bandit_pistol_t2@1500", "wolf_tier1@1200,300", "bandit_carbine_t3@1800,-300"):
            assert v.say("/spawn " + what, 1.0).startswith("There is now"), what
        for _ in range(25):
            v.tap(FIRE)
            if w.health.down:
                break
        if not w.health.down:
            v.say("/damage 200", 0.5)
        assert w.health.down and w.health.downed.phase == "bleeding", w.health.current
        for key in (F, H, Y, Z, TAB, DELETE, U, Q, T, P):               # nothing of these is his while he lies there
            v.tap(key)
        s.panels._show(None)
        had = v.bag()
        v.play(seconds=35.0)
        for _ in range(8):
            if not w.health.down:
                break
            v.tap(F, after=2.0)
        assert not w.health.down and w.health.current > 0, w.health.downed.phase
        assert v.bag().get("shotgun_pump") == had.get("shotgun_pump"), (had, v.bag())
        v.cost("the fight and the fall")
        # gone in the middle of the next fight, without a goodbye
        v.say("/spawn bandit_pistol_t2@1500", 2.0)
        bag = v.bag()
        v.join()
        assert v.bag() == bag and w.health.current > 0, (bag, v.bag())
        v.leave()
        g.clean()


# --- a ranch, its stations, shopping, a horse, fishing --------------------------------------------------------------------
def test_a_ranch_a_shop_a_horse_and_a_fish():
    with Play() as g:
        v = g.server("ranch", ALTA_SPAWNS="vendor_outpost+@650,450,0|vendor_stable+@600,-450,0").join()
        s, w = v.s, v.s.world
        v.say("/money 5000")
        keeper = next(n for n in w.things if w.things[n].key == "outpost_vendor")
        v.at(keeper, 150.0)
        v.tap(F, after=1.0)
        assert s.panels.shown == ["shop"], s.panels.shown
        v.tap(ESCAPE)
        assert v.say("/buy 1", 1.0).startswith("Bought")
        v.say("/give stone 60"), v.say("/give timber_base 90"), v.say("/give lumber_base 60"), v.say("/give tough meat 4"), v.say("/give torch")
        stable = next(n for n in w.things if "stable" in w.things[n].key)
        v.at(stable, 150.0)
        assert "bought" not in v.say("/horse buy horse", 2.0), "READ, NeedStables: a horse only with Stables on one's own land"
        assert "bought a mule" in v.say("/horse buy mule", 2.0)
        v.say("/horse call", 6.0)
        v.tap(Y, after=0.8)
        assert s.panels.shown == ["shop"], "the page of the horse"
        v.tap(ESCAPE)
        v.tap(Z, after=2.0)
        assert s.riding.mounted and s.sitter.since is None, "Z beside the horse: it is the horse's alone"
        x, y, _ = v.body
        v.walk(x + 4000, y - 8000, 900.0)
        for key in (T, E, Q, H, WHEEL):
            v.tap(key)
        assert s.riding.mounted
        v.tap(Z, after=2.0)
        assert not s.riding.mounted
        v.say("/horse stay")
        v.say("/tp %d %d" % PLAIN, 12.0)
        v.play(seconds=1.0, at=(*PLAIN, v.body[2]))
        assert "is up" in v.say("/build ranch", 1.0)
        pages = {}
        for n, key in enumerate(("workbench", "processing_station_campfire", "processing_station_kiln", "furniture_bedroll", "land_claim_main_base",
                                 "carpenter_bench", "drafting_table", "shipping_bin", "weapon_mod_bench", "decoration_lighting_lantern_a")):
            thing = next(m for m, k in s.trade.placing.up.items() if k == key) if key == "land_claim_main_base" else v.put(key, -900 - 700 * (n % 5), -1800 + 900 * (n // 5))
            v.at(thing)
            v.tap(F, after=0.7)
            pages[key] = v.rows() if s.panels.open else None
            v.tap(ESCAPE)
            if key == "processing_station_campfire":                    # no horse near: Z is the fire's
                v.play(seconds=2.0)
                v.tap(Z, after=1.0)
                assert s.sitter.since is not None
                v.tap(Z)
        assert {"Make things here >", "Your gear >"} <= set(pages["workbench"]), pages["workbench"]
        assert all(pages[key] for key in pages if "lantern" not in key and "bedroll" not in key), pages
        assert pages["decoration_lighting_lantern_a"] is None, pages
        from ds.world import rest                        # the owner's note 70 of 28 December 2026: F at a bed claims it, no window opens
        assert pages["furniture_bedroll"] is None and [n for n, k in s.trade.placing.up.items() if k == "furniture_bedroll" and rest.now().mine(n)], pages
        assert "The lamp is out." in _reds(), "F at a lamp is the lamp's"
        said = v.say("/craft axe", 6.0)
        assert said.startswith("Making 1 Crude Axe") and v.bag().get("axe_t1") == 1, (said, v.bag())
        v.say("/give fishing_pole_t1", 1.5)
        held = v.say("/equip fishing_pole_t1", 1.0)
        said = v.say("/fish", 2.0)
        assert "Your line is in" in said, (held, said)
        v.tap(FIRE)
        v.cost("ranch, shop, horse")
        up, bag = sorted(s.trade.placing.up.values()), v.bag()
        v.leave()
        v = g.server("ranch").join()
        assert sorted(v.s.trade.placing.up.values()) == up and v.bag() == bag and v.s.gameplay.stable.animal.kind == "mule"
        v.leave()
        g.clean()


def _reds() -> list:
    from ds.world import red_message
    return list(red_message._now.told)


# --- a right click ------------------------------------------------------------------------------------------------------------
def test_a_right_click_is_answered_once():
    """What of two parts could answer goes to one, and nothing is used up twice."""
    with Play() as g:
        v = g.server("clicks").join()
        for item in ("letter_box_t1", "consumable_random_weapon_mod_rifle", "stone 5", "hat_t2", "bandage 2", "jerky 2"):
            v.say("/give " + item)
        bag = v.bag()
        for key in list(bag):
            before = v.bag()
            said = v.say("/use " + key, 4.0)
            now = v.bag()
            gone = {k: n - now.get(k, 0) for k, n in before.items() if now.get(k, 0) < n}
            assert not gone or gone == {key: 1.0} or set(gone) == {key} and "in the heal slot" in said, (key, gone, said)
            print("  ", key, "->", {k: n for k, n in now.items() if before.get(k, 0) != n}, "gone", gone)
        slot = next(n for n, row in v.s.world.bag.slots.items() if row[1] == "stone")
        assert v.bag()["stone"] == 5 and slot not in v.s.world.bag.locked, "a stone has no use: nothing happens (the owner's note 27; locks: test_item_menu.py)"
        assert not {k for k in bag if k.startswith("consumable")} & set(v.bag()), "the letter box and the random mod were opened"
        g.clean()


# --- the events, all of them ----------------------------------------------------------------------------------------------------
def test_all_events_a_leave_in_the_middle():
    from ds.world import world_events
    with Play() as g:
        v = g.server("events").join()
        s, w = v.s, v.s.world
        w.health.damage = lambda *a, **k: None
        v.say("/tp %d %d" % PLAIN, 8.0)
        assert "attacked" in v.say("/event defence", 3.0)
        v.say("/event stop")
        for word in ("wagon", "posse", "strongbox", "caches", "invasion"):
            assert not v.say("/event " + word, 2.0).startswith("Not done"), word
        hub = world_events.of(w)
        for word in ("wagon", "strongbox", "invasion"):
            event = next(e for e in hub.events if e.word == word)
            at = getattr(getattr(event, "place", None), "at", None) or event.middle
            v.say("/tp %d %d" % (at[0] + 1500, at[1]), 9.0)
            assert w.used_bits() <= w.thing_room, (word, w.used_bits())
            v.cost("at the " + word)
        running = {e.word for e in hub.events if e.phase}
        assert {"strongbox", "invasion"} <= running, running
        v.join()                                                        # no goodbye
        now = {e.word for e in hub.events if e.phase}
        assert now >= running - {"wagon"}, (running, now)
        v.leave()
        v = g.server("events").join()                                   # and the server is started again
        assert not v.say("/event").startswith("Not done")
        v.leave()
        g.clean()


# --- the owner goes back to the old file, and forward again ------------------------------------------------------------------
def _his(v) -> dict:
    s, g = v.s, v.s.gameplay
    waiting = [row["key"] for row in s.keeper.objects.pending.get("camp", ())]
    return {"bag": v.bag(), "up": Counter([*s.trade.placing.up.values(), *waiting]), "worn": {k: row[1] for k, row in g.equipment.worn.items()},
            "money": dict(s.panels.purse.amounts), "hands": dict(s.body_anim.slots),
            "horses": sorted([a.kind for a in ([g.stable.animal] if g.stable.animal else [])]),
            "box": sorted(row for b in v.file.get("world", {}).get("parts", {}).get("storage", {}).get("boxes", {}).values() for row in b.values())
            if os.path.exists(v.path) else []}


def test_back_to_the_old_switches_and_forward():
    """The file goes old, new, old, new; and new, old, new with what only the new switches make: more walls than the old file
    has room for, a kiln at work, two horses. Nothing is lost on the way."""
    for first, walls in ((False, 6), (True, 240)):
        with Play() as g:
            name = f"back{first}"
            stables = {"ALTA_SPAWNS": "vendor_stable+@600,-450,0"}
            if first:                                                    # a horse without Stables: this test is about what is kept
                stables["ALTA_HORSE_RULES"] = "traits,stats,health,medic,gatherer,level,several,tack"
            v = g.server(name, first, **stables).join()
            v.say("/money 900")
            v.at(next(n for n in v.s.world.things if "stable" in v.s.world.things[n].key), 150.0)
            there = v.s.gameplay.stable
            for what in ("horse", "mule") if first else ("horse",):
                assert "bought" in v.say("/horse buy " + what, 1.0)
            assert len(getattr(there, "others", ())) == int(first)
            v.say("/tp %d %d" % PLAIN, 12.0)
            for item in ("stone 50", "timber_base 120", "hat_t2", "pistol_single_action", "ammo_pistol_tier2 30", "jerky 2", "coat_t2"):
                v.say("/give " + item)
            v.play(seconds=1.0, at=(PLAIN[0] - 300, PLAIN[1] - 600, v.body[2]))
            assert "is up" in v.say("/build ranch", 1.0)
            v.put("furniture_bedroll", -900, 900), v.put("processing_station_campfire", -900, -900)
            box = v.put("storage_box_common_t1", -900, 1500)
            for n in range(walls):
                v.put("kit_piece_wall4m", 1200 + 400 * (n % 12), -1500 + 400 * (n // 12))
            v.at(box)
            assert v.say("/camp put stone 7").startswith("Put 7 Stone")
            v.say("/use hat_t2"), v.say("/equip pistol_single_action", 1.0)
            if first:
                kiln = v.put("processing_station_kiln", -900, -1800)
                v.at(kiln)
                assert "Charcoal" in v.say("/craft charcoal 3", 2.0)
            v.leave()
            v.join(1.0)                                                 # so that the box is in the file that is looked at
            was = _his(v)
            assert was["box"] == [["stone", 7.0]] and was["worn"]["hat"] == "hat_t2" and was["up"]["kit_piece_wall4m"] == walls, was
            v.leave()
            for new in (not first, first, not first):
                g.clock.now += 60.0
                v = g.server(name, new, **stables).join(3.0)
                now = _his(v)
                assert now == was, (new, {k: (was[k], now[k]) for k in was if was[k] != now[k]})
                v.play(seconds=2.0)
                v.cost(f"the file of {'all' if first else 'the old switches'} played with {'all' if new else 'the old switches'}")
                v.leave()
                parts = v.file
                if first:
                    machine, = parts["world"]["parts"]["station_work"]["machines"].values()
                    assert machine and "mule" in json.dumps(parts["progression"]["parts"]["horses"]) and "horse" in json.dumps(parts["progression"]["parts"]["horses"])
            g.clean("no room", "there is room for", "its helpers did not reach the game")            # 240 walls fill the messages of the old switches: that is said


def test_what_a_join_puts_up_for_the_player_stays():
    """What the save brings for the player while his game joins is his and the world's: a sack for things that found no place, and walls
    that slept (build_far). It is still there when the game has left (kept.World.end_join takes out what only a join made)."""
    with Play() as g:
        v = g.server("stays").join()
        overflow.of(v.s).waits.append(["stone", 3.0, None])             # no sack could be made for them, and he leaves
        v.leave()
        g.clock.now += 60.0
        v = g.server("stays").join()
        sacks = lambda: [b.holds for b in v.s.loot.boxes.values() if b.name == overflow.NAME]  # noqa: E731
        assert sacks() == [{"stone": 3.0}]
        v.say("/tp %d %d" % PLAIN, 12.0)
        v.play(seconds=1.0, at=(PLAIN[0], PLAIN[1], v.body[2]))
        walls = [v.put("kit_piece_wall4m", 400 * n, 600) for n in range(6)]
        up = v.s.trade.placing.up
        v.play(seconds=2.0, at=(PLAIN[0] + 20_000, PLAIN[1], v.body[2]))
        asleep = v.s.world._far_asleep
        assert set(walls) == set(asleep), "beyond 150 m all sleep"
        v.play(seconds=2.0, at=(PLAIN[0], PLAIN[1], v.body[2]))
        assert not asleep and not set(walls) & set(up), "near again each is a new thing"
        v.leave()
        v.join()
        assert _his(v)["up"]["kit_piece_wall4m"] == 6 and sacks() == [{"stone": 3.0}]
        v.leave()
        g.clean()


if __name__ == "__main__":
    support.run(globals())
